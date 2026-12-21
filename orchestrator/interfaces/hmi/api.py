import asyncio
import re
from hashlib import sha256
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, FiniteFloat

from orchestrator.core.system_controller import PENDANT_SOURCES, CommandRejected
from orchestrator.devices.device_manager import AXES
from orchestrator.operations.auto_controller import AUTO_ROWS

Axis = Literal['X', 'Y', 'Z']
PositiveSpeed = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]

router = APIRouter()
COMMON_COMMANDS = {'stop', 'disable_all', 'initialize', 'recover', 'restart_server_recovery'}
HMI_CONNECTION_REPLACED = 4001


class Command(BaseModel):
    action: Literal['authority', 'enable', 'disable', 'disable_all', 'home', 'axis_mode', 'pp', 'jog', 'jog_speed', 'loader',
                    'stop', 'initialize', 'recover', 'source', 'pendant_setup', 'target_mode',
                    'restart_server', 'restart_server_recovery']
    enabled: bool | None = None
    direction: Literal['positive', 'negative'] | None = None
    jog_speed: Literal['slow', 'fast'] | None = None
    axis_mode: Literal['pp', 'pv'] | None = None
    loader_direction: Literal['initial', 'opposite'] | None = None
    loader_name: str | None = Field(default=None, min_length=1, max_length=80)
    positions: dict[Axis, FiniteFloat] | None = None
    profile_velocities: dict[Axis, PositiveSpeed] | None = None
    axes: list[Axis] | None = None
    pendant_mode: Literal['Single', 'Multi', 'Alignment', 'ParameterSync', 'Auto'] | None = None
    pendant_axis: Axis | None = None
    pendant_loader: str | None = Field(default=None, min_length=1, max_length=80)
    source: str | None = Field(default=None, min_length=1, max_length=40)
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
                    'pdo_compare', 'alignment', 'sync_stop']
    axis: Axis | None = None
    loader_name: str | None = Field(default=None, min_length=1, max_length=80)
    side: Literal['virtual', 'physical'] | None = None
    comparison_id: str | None = Field(default=None, min_length=1, max_length=32)
    revision: int | None = Field(default=None, strict=True, ge=0)
    parameters: dict[str, ParameterEdit] | None = None


class OmniverseControl(BaseModel):
    enabled: bool = Field(strict=True)


def hmi_source(request):
    token = request.headers.get('X-DT-HMI-Session')
    source = request.app.state.hmi_sessions.get(token)
    if source is None:
        raise CommandRejected('HMI 상태 연결을 확인하세요.')
    return source


@router.post('/api/command')
async def command(payload: Command, request: Request):
    controller = request.app.state.controller
    try:
        if payload.action in COMMON_COMMANDS:
            source = request.app.state.hmi_sessions.get(request.headers.get('X-DT-HMI-Session'), 'HMI')
        else:
            source = hmi_source(request)
            if payload.action not in {'source', 'authority'}:
                controller.require_operator(source)
        if payload.action == 'source':
            if payload.source is None:
                raise CommandRejected('조작 소스를 지정하세요.')
            if payload.source != source and payload.source not in PENDANT_SOURCES:
                raise CommandRejected('이 화면에서는 내 HMI 또는 연결된 Pendant만 선택할 수 있습니다.')
            controller.change_source(payload.source)
        elif payload.action == 'target_mode':
            if payload.target_mode is None:
                raise CommandRejected('운전 대상을 지정하세요.')
            controller.change_target_mode(payload.target_mode)
        elif payload.action == 'pendant_setup':
            if payload.pendant_mode is None and payload.pendant_axis is None and payload.pendant_loader is None:
                raise CommandRejected('Pendant 설정을 지정하세요.')
            controller.change_pendant(payload.pendant_mode, payload.pendant_axis, payload.pendant_loader,
                                      source=source)
        elif payload.action == 'disable_all':
            controller.stop(source, 'disable', AXES)
        else:
            fields = {
                'authority': ('enabled',), 'jog': ('direction', 'hold'),
                'axis_mode': ('axis_mode',), 'pp': ('positions',),
            }.get(payload.action, ())
            data = {name: getattr(payload, name) for name in fields}
            if any(value is None for value in data.values()):
                raise CommandRejected('명령의 필수 입력값을 지정하세요.')
            if payload.action == 'pp' and payload.profile_velocities is not None:
                data['profile_velocities'] = payload.profile_velocities
            if payload.action == 'jog_speed':
                data['jog_speed'] = payload.jog_speed
            if payload.action == 'loader':
                if payload.loader_direction is None:
                    raise CommandRejected('Loader 이동 방향을 지정하세요.')
                data['direction'] = payload.loader_direction
                data['loader_name'] = payload.loader_name
            controller.dispatch(payload.action, source=source, axes=payload.axes, **data)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


@router.post('/api/hold')
async def hold(payload: HoldInput, request: Request):
    try:
        source = hmi_source(request)
        request.app.state.controller.require_operator(source)
        request.app.state.controller.hold(source, payload.hold, payload.pressed)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


class ProductionCommand(BaseModel):
    action: Literal['mode', 'select', 'repeat', 'start', 'capture_setup', 'save_setup', 'load',
                    'teach', 'point', 'register', 'end', 'save']
    enabled: bool | None = None
    name: str | None = None
    row: int | None = Field(default=None, ge=0, lt=AUTO_ROWS, strict=True)
    point: int | None = Field(default=None, ge=0, le=9)
    record: dict | None = None
    new: bool = False


@router.post('/api/production')
async def production(payload: ProductionCommand, request: Request):
    try:
        result = request.app.state.controller.production.command(
            hmi_source(request), **payload.model_dump(exclude_none=True))
    except (CommandRejected, ValueError) as error:
        return rejected(error)
    return {'accepted': True, 'result': result}


@router.post('/api/device-setup')
async def configure_devices(payload: SetupCommand, request: Request):
    try:
        fields = payload.model_dump(include={'comparison_id', 'revision', 'parameters', 'loader_name'}, exclude_none=True)
        request.app.state.controller.configure_devices(payload.action, payload.axis, payload.side,
                                                       source=hmi_source(request), **fields)
    except CommandRejected as error:
        return rejected(error)
    return {'accepted': True}


@router.post('/api/omniverse')
async def control_omniverse(payload: OmniverseControl, request: Request):
    try:
        request.app.state.controller.require_operator(hmi_source(request))
    except CommandRejected as error:
        return rejected(error)
    omniverse = request.app.state.omniverse
    if omniverse is None:
        return rejected('Omniverse UDP 목적지를 먼저 설정하세요.')
    await omniverse.set_enabled(payload.enabled)
    return {'accepted': True}


def rejected(error):
    return JSONResponse({'accepted': False, 'reason': str(error)}, status_code=409)


@router.websocket('/api/state')
async def state(websocket: WebSocket):
    settings = websocket.app.state
    browser_cookie = websocket.cookies.get('dt_hmi_browser', '')
    registration_id = (sha256(browser_cookie.encode('ascii')).hexdigest()
                       if re.fullmatch(r'[0-9a-f]{32}', browser_cookie) else '')

    await websocket.accept()
    source = settings.hmi_labels.get(registration_id)
    previous = settings.hmi_connections.get(source)
    if previous is None and len(settings.hmi_connections) >= settings.hmi_max_connections:
        await websocket.close(code=1008, reason='HMI 동시 연결 한도에 도달했습니다.')
        return

    if source is None:
        source = f'HMI {next(settings.hmi_numbers)}'
        if registration_id:
            settings.hmi_labels[registration_id] = source
    token = uuid4().hex
    replaced = asyncio.Event()
    connection = (token, replaced)
    if previous is not None:
        previous_token, previous_replaced = previous
        del settings.hmi_sessions[previous_token]
        settings.controller.disconnect_source(source)
        previous_replaced.set()
    settings.hmi_connections[source] = connection
    settings.hmi_sessions[token] = source
    settings.controller.connect_source(source)

    async def publish():
        while True:
            snapshot = settings.controller.snapshot()
            snapshot['period_ms'] = settings.period * 1000
            snapshot['missed_frames'] = settings.missed_frames
            snapshot['hmi_session'] = {'source': source, 'token': token, 'registration_id': registration_id}
            snapshot['omniverse_view_url'] = settings.omniverse_view_url
            snapshot['omniverse'] = (settings.omniverse.snapshot() if settings.omniverse is not None
                                     else {'enabled': False, 'state': 'unconfigured'})
            await websocket.send_json(snapshot)
            await asyncio.sleep(settings.period)

    async def wait_disconnect():
        while True:
            if (await websocket.receive())['type'] == 'websocket.disconnect':
                return

    tasks = [asyncio.create_task(publish()), asyncio.create_task(wait_disconnect()),
             asyncio.create_task(replaced.wait())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        if settings.hmi_connections.get(source) is connection:
            del settings.hmi_connections[source]
            del settings.hmi_sessions[token]
            settings.controller.disconnect_source(source)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    if replaced.is_set():
        try:
            await websocket.close(code=HMI_CONNECTION_REPLACED, reason='같은 브라우저의 새 연결로 전환했습니다.')
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
