import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, FiniteFloat

from orchestrator.core.system_controller import CommandRejected

Axis = Literal['X', 'Y', 'Z']
PositiveSpeed = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]

router = APIRouter()


class Command(BaseModel):
    action: Literal['authority', 'enable', 'disable', 'home', 'pp', 'jog', 'loader',
                    'stop', 'initialize', 'recover', 'source', 'pendant_setup', 'target_mode',
                    'restart_server', 'restart_server_recovery']
    enabled: bool | None = None
    direction: Literal['positive', 'negative'] | None = None
    loader_direction: Literal['initial', 'opposite'] | None = None
    loader_name: str | None = Field(default=None, min_length=1, max_length=80)
    positions: dict[Axis, FiniteFloat] | None = None
    profile_velocities: dict[Axis, PositiveSpeed] | None = None
    axes: list[Axis] | None = None
    pendant_mode: Literal['Single', 'Multi', 'Alignment', 'ParameterSync'] | None = None
    pendant_axis: Axis | None = None
    pendant_loader: str | None = Field(default=None, min_length=1, max_length=80)
    source: Literal['HMI', 'Pendant'] | None = None
    target_mode: Literal['DT', 'Sync'] | None = None
    hold: str | None = Field(default=None, min_length=1, max_length=80)


class HoldInput(BaseModel):
    hold: str = Field(min_length=1, max_length=80)
    pressed: bool


class ParameterEdit(BaseModel):
    value: float = Field(strict=True, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=24)


class SetupCommand(BaseModel):
    action: Literal['parameter_compare', 'parameter_apply', 'parameter_edit', 'parameter_save',
                    'pdo_compare', 'alignment']
    axis: Axis | None = None
    side: Literal['virtual', 'physical'] | None = None
    comparison_id: str | None = Field(default=None, min_length=1, max_length=32)
    revision: int | None = Field(default=None, strict=True, ge=0)
    parameters: dict[str, ParameterEdit] | None = None


class OmniverseControl(BaseModel):
    enabled: bool = Field(strict=True)


@router.post('/api/command')
async def command(payload: Command, request: Request):
    controller = request.app.state.controller
    try:
        if payload.action == 'source':
            if payload.source is None:
                raise CommandRejected('조작 소스를 지정하세요.')
            controller.change_source(payload.source)
        elif payload.action == 'target_mode':
            if payload.target_mode is None:
                raise CommandRejected('운전 대상을 지정하세요.')
            controller.change_target_mode(payload.target_mode)
        elif payload.action == 'pendant_setup':
            if payload.pendant_mode is None and payload.pendant_axis is None and payload.pendant_loader is None:
                raise CommandRejected('Pendant 설정을 지정하세요.')
            controller.change_pendant(payload.pendant_mode, payload.pendant_axis, payload.pendant_loader)
        else:
            fields = {
                'authority': ('enabled',), 'jog': ('direction', 'hold'), 'pp': ('positions',),
            }.get(payload.action, ())
            data = {name: getattr(payload, name) for name in fields}
            if any(value is None for value in data.values()):
                raise CommandRejected('명령의 필수 입력값을 지정하세요.')
            if payload.action == 'pp' and payload.profile_velocities is not None:
                data['profile_velocities'] = payload.profile_velocities
            if payload.action == 'loader':
                if payload.loader_direction is None:
                    raise CommandRejected('Loader 이동 방향을 지정하세요.')
                data['direction'] = payload.loader_direction
                data['loader_name'] = payload.loader_name
            controller.dispatch(payload.action, axes=payload.axes, **data)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


@router.post('/api/hold')
async def hold(payload: HoldInput, request: Request):
    try:
        request.app.state.controller.hold('HMI', payload.hold, payload.pressed)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


@router.post('/api/device-setup')
async def configure_devices(payload: SetupCommand, request: Request):
    try:
        fields = payload.model_dump(include={'comparison_id', 'revision', 'parameters'}, exclude_none=True)
        request.app.state.controller.configure_devices(payload.action, payload.axis, payload.side, **fields)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


@router.post('/api/omniverse')
async def control_omniverse(payload: OmniverseControl, request: Request):
    omniverse = request.app.state.omniverse
    if omniverse is None:
        return rejected('Omniverse UDP 목적지를 먼저 설정하세요.')
    await omniverse.set_enabled(payload.enabled)
    return {'accepted': True}


def rejected(error):
    return JSONResponse({'accepted': False, 'reason': str(error)}, status_code=409)


@router.websocket('/api/state')
async def state(websocket: WebSocket):
    await websocket.accept()
    settings = websocket.app.state

    async def publish():
        while True:
            snapshot = settings.controller.snapshot()
            snapshot['period_ms'] = settings.period * 1000
            snapshot['missed_frames'] = settings.missed_frames
            snapshot['omniverse'] = (settings.omniverse.snapshot() if settings.omniverse is not None
                                     else {'enabled': False, 'state': 'unconfigured'})
            await websocket.send_json(snapshot)
            await asyncio.sleep(settings.period)

    async def wait_disconnect():
        while True:
            if (await websocket.receive())['type'] == 'websocket.disconnect':
                return

    tasks = [asyncio.create_task(publish()), asyncio.create_task(wait_disconnect())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
