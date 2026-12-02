import asyncio
import json
import math
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from orchestrator.core.system_controller import SystemController
from orchestrator.devices.device_manager import AXES, DeviceManager, LoaderMapping
from orchestrator.interfaces.hmi.api import router
from orchestrator.interfaces.motion_server.client import MotionServerInterface
from orchestrator.interfaces.omniverse.publisher import OmniverseInterface
from orchestrator.interfaces.pendant.input import load_pendant_config, read_pendant


@asynccontextmanager
async def lifespan(app):
    pv_speed = float(os.environ.get('DT_PV_SPEED_MM_S', '10'))
    if not math.isfinite(pv_speed) or pv_speed <= 0:
        raise ValueError('DT_PV_SPEED_MM_S must be positive and finite')
    command_timeout = float(os.environ.get('DT_MOTION_COMMAND_TIMEOUT', '2'))
    device_config = os.environ.get('DT_DEVICE_CONFIG')
    if device_config:
        devices = DeviceManager.from_config(device_config, command_timeout=command_timeout)
    else:
        mapping = {name: int(os.environ.get(f'DT_{name}_AXIS', index))
                   for index, name in enumerate(AXES)}
        if 'DT_X_AXIS' not in os.environ and 'DT_X1_AXIS' in os.environ:
            mapping['X'] = int(os.environ['DT_X1_AXIS'])
        loader_config = os.environ.get('DT_LOADER_CONFIG')
        loader_mapping = (LoaderMapping(**json.loads(Path(loader_config).read_text(encoding='utf-8')))
                          if loader_config else None)
        devices = DeviceManager(mapping, json.loads(os.environ.get('DT_PV_BOUNDS_MM', '{}')),
                                loader_mapping, command_timeout=command_timeout)
    pendant_config = load_pendant_config() if os.environ.get('DT_PENDANT') == '1' else None
    speed_settings = {key: pendant_config[key] for key in ('speed_scales', 'speed_scale_default')
                      if pendant_config and key in pendant_config}
    controller = SystemController(
        devices, stop_timeout=float(os.environ.get('DT_STOP_SECONDS', '2')), pv_speed=pv_speed,
        init_timeout=float(os.environ.get('DT_INIT_SECONDS', '5')),
        restart_timeout=float(os.environ.get('DT_RESTART_SECONDS', '15')),
        **speed_settings,
    )
    devices.motion = MotionServerInterface(
        os.environ['DT_MOTION_HOST'],
        int(os.environ.get('DT_MOTION_PORT', '15000')),
        float(os.environ.get('DT_MOTION_HEARTBEAT_TIMEOUT', '0.5')),
        controller.receive_feedback,
        controller.disconnected,
    )
    app.state.controller = controller
    omniverse_host = os.environ.get('DT_OMNIVERSE_HOST')
    omniverse_port = os.environ.get('DT_OMNIVERSE_PORT')
    if bool(omniverse_host) != bool(omniverse_port):
        raise ValueError('DT_OMNIVERSE_HOST and DT_OMNIVERSE_PORT must be set together')
    omniverse = (OmniverseInterface(devices, omniverse_host, int(omniverse_port),
                                   float(os.environ.get('DT_OMNIVERSE_PERIOD_MS', '50')))
                 if omniverse_host else None)
    app.state.omniverse = omniverse
    tasks = [asyncio.create_task(devices.motion.run()),
             asyncio.create_task(controller.monitor_hold())]
    if omniverse:
        await omniverse.set_enabled(True)
    if pendant_config is not None:
        tasks.append(asyncio.create_task(read_pendant(controller, pendant_config)))
    try:
        yield
    finally:
        controller.cancel()
        for task in tasks:
            task.cancel()
        if omniverse:
            await omniverse.set_enabled(False)
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan)
app.state.period = float(os.environ.get('DT_HMI_PERIOD_MS', '100')) / 1000
app.state.missed_frames = int(os.environ.get('DT_HMI_MISSED_FRAMES', '5'))
app.include_router(router)
app.mount('/', StaticFiles(directory=Path(__file__).resolve().parents[1] / 'hmi', html=True))
