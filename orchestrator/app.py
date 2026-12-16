import asyncio
import json
import math
import os
import re
from contextlib import asynccontextmanager
from itertools import count
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from orchestrator.core.system_controller import DEFAULT_MOTION_TIMEOUTS, MotionTimeouts, SystemController
from orchestrator.devices.device_manager import AXES, DeviceManager, LoaderMapping
from orchestrator.interfaces.hmi.api import router
from orchestrator.interfaces.motion_server.client import MotionServerInterface
from orchestrator.interfaces.omniverse.publisher import OmniverseInterface
from orchestrator.interfaces.pendant.input import load_pendant_config, read_pendant
from orchestrator.operations.manual_controller import DEFAULT_PV_LIMIT_SETTINGS, PvLimitSettings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / '.env'


def float_setting(name, default, *, allow_zero=False):
    requirement = 'non-negative' if allow_zero else 'positive'
    error = f'{name} must be {requirement} and finite'
    try:
        value = float(os.environ.get(name, default))
    except ValueError as exc:
        raise ValueError(error) from exc
    if not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        raise ValueError(error)
    return value


@asynccontextmanager
async def lifespan(app):
    load_dotenv(ENV_FILE, override=False, encoding='utf-8-sig')
    app.state.period = float(os.environ.get('DT_HMI_PERIOD_MS', '100')) / 1000
    app.state.missed_frames = int(os.environ.get('DT_HMI_MISSED_FRAMES', '5'))
    app.state.hmi_max_connections = int(os.environ.get('DT_HMI_MAX_CONNECTIONS', '2'))
    if app.state.hmi_max_connections < 1:
        raise ValueError('DT_HMI_MAX_CONNECTIONS must be at least 1')
    primary_hmi_id = os.environ.get('DT_HMI_PRIMARY_BROWSER_ID', '').strip().lower()
    if primary_hmi_id and not re.fullmatch(r'[0-9a-f]{64}', primary_hmi_id):
        raise ValueError('DT_HMI_PRIMARY_BROWSER_ID must be a 64-digit hexadecimal registration ID')
    app.state.hmi_sessions = {}
    app.state.hmi_numbers = count(2 if primary_hmi_id else 1)
    app.state.hmi_labels = {primary_hmi_id: 'HMI 1'} if primary_hmi_id else {}
    app.state.hmi_connections = {}
    app.state.omniverse_view_url = os.environ.get('DT_OMNIVERSE_VIEW_URL', '').strip() or None
    pv_speed = float_setting('DT_PV_SPEED_MM_S', 10.0)
    defaults = DEFAULT_PV_LIMIT_SETTINGS
    pv_limit_settings = PvLimitSettings(
        approach_speed=float_setting('DT_PV_APPROACH_SPEED_MM_S', defaults.approach_speed),
        approach_margin=float_setting('DT_PV_APPROACH_MARGIN_MM', defaults.approach_margin, allow_zero=True),
        stop_margin=float_setting('DT_PV_STOP_MARGIN_MM', defaults.stop_margin, allow_zero=True),
        reaction_seconds=float_setting('DT_PV_REACTION_SECONDS', defaults.reaction_seconds, allow_zero=True),
    )
    timeouts = DEFAULT_MOTION_TIMEOUTS
    motion_timeouts = MotionTimeouts(
        pp=float_setting('DT_PP_SECONDS', timeouts.pp),
        homing=float_setting('DT_HOMING_SECONDS', timeouts.homing),
        loader=float_setting('DT_LOADER_SECONDS', timeouts.loader),
        servo_on=float_setting('DT_SERVO_ON_SECONDS', timeouts.servo_on),
        alignment=float_setting('DT_STATE_ALIGNMENT_SECONDS', timeouts.alignment),
    )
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
        devices, data_dir=PROJECT_ROOT / 'auto-data', stop_timeout=float(os.environ.get('DT_STOP_SECONDS', '2')), pv_speed=pv_speed,
        init_timeout=float(os.environ.get('DT_INIT_SECONDS', '5')),
        restart_timeout=float_setting('DT_RESTART_SECONDS', 15.0),
        pv_limit_settings=pv_limit_settings, motion_timeouts=motion_timeouts,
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
app.include_router(router)
app.mount('/', StaticFiles(directory=PROJECT_ROOT / 'hmi', html=True))
