import asyncio
import math
from dataclasses import asdict, dataclass
from time import monotonic
from uuid import uuid4

from orchestrator.core.production import Production
from orchestrator.devices.device_manager import (
    AXES, AXIS_MODE_DISPLAYS, JOG_STOP_RESPONSE_TIMEOUT_SECONDS, SIDES, finite_number, target_label,
)
from orchestrator.devices.setup_operations import PARAMETER_KEYS, DeviceSetupOperations, StaleParameterComparison
from orchestrator.interfaces.motion_server.client import MotionRejected
from orchestrator.operations.auto_controller import AutoController, LOADERS
from orchestrator.operations.recipe_manager import AutoSetup
from orchestrator.operations.manual_controller import (
    DEFAULT_PP_SPEED_MM_S, DEFAULT_PV_LIMIT_SETTINGS, Execution, ManualController,
)

MOTION_ACTIONS = {'home', 'pp', 'jog', 'pv', 'loader'}
AXIS_MOTION_ACTIONS = MOTION_ACTIONS - {'loader'}
OPERATING_ACTIONS = MOTION_ACTIONS | {'enable', 'axis_mode', 'alignment', 'auto'}
PARAMETER_WRITES = {'parameter_apply', 'parameter_edit'}
SETUP_ACTIONS = PARAMETER_WRITES | {'parameter_compare', 'parameter_save', 'pdo_compare', 'alignment', 'sync_stop'}
SERVER_RESTART_ACTIONS = {'restart_server', 'restart_server_recovery'}
PENDANT_MODES = ('Single', 'Multi', 'Alignment', 'ParameterSync', 'Auto')
PENDANT_SOURCES = ('Pendant 1', 'Pendant 2')


def is_pendant(source):
    return bool(source and source.startswith('Pendant'))


class CommandRejected(Exception):
    pass


@dataclass(frozen=True)
class MotionTimeouts:
    pp: float = 30.0
    homing: float = 30.0
    loader: float = 5.0
    servo_on: float = 5.0
    alignment: float = 120.0


DEFAULT_MOTION_TIMEOUTS = MotionTimeouts()


class SystemController:
    def __init__(self, devices, stop_timeout=2.0, hold_timeout=0.5, pv_speed=10.0,
                 init_timeout=5.0, restart_timeout=15.0, speed_scales=(0.05, 0.1, 0.25, 0.5, 1.0),
                 speed_scale_default=0.1, *, pv_limit_settings=DEFAULT_PV_LIMIT_SETTINGS,
                 motion_timeouts=DEFAULT_MOTION_TIMEOUTS, data_dir='auto-data'):
        if not math.isfinite(init_timeout) or init_timeout <= 0:
            raise ValueError('DT_INIT_SECONDS must be positive and finite')
        self.devices = devices
        self.stop_timeout = stop_timeout
        self.motion_timeouts = motion_timeouts
        self.init_timeout = init_timeout
        if not math.isfinite(restart_timeout) or restart_timeout <= 0:
            raise ValueError('DT_RESTART_SECONDS must be positive and finite')
        self.restart_timeout = restart_timeout
        self.restart_status = None
        self.hold_timeout = hold_timeout
        self.manual = ManualController(devices, self.wait_feedback, hold_timeout, pv_speed,
                                       pv_limit_settings=pv_limit_settings, stop_timeout=stop_timeout)
        self.pv_limits = None
        self.setup = DeviceSetupOperations(devices, self.wait_feedback)
        self.setup_operation = None
        self.parameter_preview = None
        self.state = 'Init'
        self.target_mode = 'DT'
        self.source = None
        self.operator_revision = 0
        self.connected_sources = {}
        self.jog_speeds = dict.fromkeys(AXES, 'slow')
        self.pendant_mode = self.last_manual_mode = 'Single'
        self.auto = AutoController(self)
        self.production = Production(self, data_dir)
        self.haptic_event = None
        self.pendant_axis = AXES[0]
        self.pendant_loader = devices.default_loader
        self.pendant_parameter_axis = AXES[0]
        self.pendant_parameter_side = 'physical'
        self.pendant_input_neutral = False
        if (not isinstance(speed_scales, (list, tuple)) or not speed_scales
                or not all(type(scale) in (int, float) and 0 < scale <= 1 for scale in speed_scales)
                or list(speed_scales) != sorted(set(speed_scales))
                or type(speed_scale_default) not in (int, float) or speed_scale_default not in speed_scales):
            raise ValueError('Pendant 속도 단계는 0보다 크고 1 이하인 오름차순 값이며 시작 배율을 포함해야 합니다.')
        self.speed_scales = tuple(speed_scales)
        self.speed_index = self.speed_scales.index(speed_scale_default)
        self.fault = None
        self.notice = None
        self.execution = None
        self.task = None
        self.update = asyncio.Event()
        self.pendant_connected = False
        self.loader_stops = {}
        self.stop_unconfirmed = []

    def pulse(self, event):
        if is_pendant(self.source):
            self.haptic_event = (event, monotonic())

    def check_auto_devices(self):
        if not self.devices.motion.connected or not self.devices.authority:
            raise CommandRejected('Motion Server 연결과 제어권이 필요합니다.')
        mode = self.target_mode
        issues = self.mode_readiness_issues(mode, confirm_loader_stop=True)
        if set(self.devices.loader_names) != set(LOADERS) or any(
                not self.devices.loader_mappings[t].endpoint_hold_verified
                for t in self.devices.loader_targets(mode) if t in self.devices.loader_mappings):
            issues.append('Loader1·2 매핑 및 끝단 유지 검증 필요')
        for (side, name), axis in self.devices.axis_states(AXES, mode).items():
            if axis and not axis.statusword & 0x8000:
                issues.append(f'{target_label(side, name)} Homing 필요')
        if issues:
            raise CommandRejected(', '.join(issues))
        self.require_idle(self.devices.axis_states(AXES, mode))

    @staticmethod
    def require_idle(states):
        blocked = []
        for (side, name), axis in states.items():
            if not axis.idle:
                cause = 'motion_idle 미확인' if axis.motion_idle is None else '새 지령 대기 중'
                blocked.append(f'{target_label(side, name)} {cause}')
        if blocked:
            raise CommandRejected(', '.join(blocked))

    @property
    def loader_stop_confirmation(self):
        return self.loader_stops.get(('virtual', self.devices.default_loader))

    def mode_readiness_issues(self, mode, *, confirm_loader_stop=False):
        loaders = self.devices.loader_targets(mode)
        issues = self.devices.mapping_issues(AXES, mode, loaders)
        issues += self.devices.feedback_issues(AXES, mode, loaders)
        issues += [f'{target_label(side, name)} {"Fault" if axis.fault else "정지 미확인"}'
                   for (side, name), axis in self.devices.axis_states(AXES, mode).items()
                   if axis is not None and (axis.fault or axis.moving)]
        if confirm_loader_stop:
            for target in loaders:
                loader = self.devices.loaders.get(target)
                if loader is None:
                    continue
                if loader.conflicting:
                    issues.append(f'{target_label(*target)} 센서 또는 밸브 출력 동시 ON')
                elif not loader.stopped:
                    issues.append(f'{target_label(*target)} 정지 미확인')
        return issues

    def sync_blockers(self):
        reasons = []
        if self.state != 'Ready' or self.execution:
            reasons.append('Sync 전환은 Ready 상태에서 요청할 수 있습니다.')
        if not self.devices.motion.connected:
            reasons.append('Motion Server 연결 없음')
        elif self.devices.server_fault:
            reasons.append(self.devices.server_fault)
        reasons.extend(self.mode_readiness_issues('Sync', confirm_loader_stop=True))
        return reasons

    def sync_stop_targets(self):
        if self.target_mode != 'DT' or not self.devices.process_data_valid:
            return []
        axes = self.devices.axis_feedback['physical']
        targets = [{'kind': 'axis', 'name': name} for name in AXES
                   if (axis := axes.get(name)) is not None and axis.moving and not axis.fault]
        targets.extend({'kind': 'loader', 'name': name} for name in self.devices.loader_names
                       if (loader := self.devices.loaders.get(('physical', name))) is not None
                       and not loader.stopped and not loader.outputs_off)
        return targets

    def receive_feedback(self, payload):
        self.devices.update(payload)
        if self.pv_limits is not None and (
            not self.devices.process_data_valid or not self.devices.authority or self.devices.server_fault
            or any(axis is None or not axis.enabled for axis in
                   self.devices.axis_states(AXES, self.target_mode).values())
        ):
            self.pv_limits = None
        self.signal_feedback()
        if self.execution and self.execution.action in SERVER_RESTART_ACTIONS | {'initialize'}:
            return
        aligning = self.execution and self.execution.action == 'alignment'
        mode = 'Sync' if aligning else self.target_mode
        loaders = self.devices.loader_targets(mode)
        axes = self.devices.axis_states(AXES, mode)
        faulted = self.devices.mapped_fault_axes(self.devices.drive_fault_indices())
        conflicts = [target_label(*target) for target in loaders
                     if (loader := self.devices.loaders.get(target)) and loader.conflicting]
        issues = self.devices.feedback_issues(AXES, mode, loaders)
        executing = self.execution and self.execution.action in OPERATING_ACTIONS
        fault = ', '.join(issues) if executing and issues else self.devices.server_fault
        if not fault and self.devices.restart_recovery_needed:
            fault = 'Motion Server 버스 단절 또는 초기화 실패'
        if not fault and faulted:
            fault = '축 Fault: ' + ', '.join(target_label(axis.side, axis.name) for axis in faulted)
        if not fault and aligning and any(axis and axis.moving for (side, _), axis in axes.items()
                                          if side == 'physical'):
            fault = 'State Alignment 중 실제 기준 축이 이동했습니다.'
        if not fault and executing and self.execution.action == 'auto':
            fault = self.auto.issue()
        if not fault and conflicts:
            fault = f'{", ".join(conflicts)} 양단 센서 또는 밸브 출력 동시 ON'
        if fault:
            if not self.fault:
                self.fault = fault
            self.state = 'Fault'
            if executing:
                self.stop_after_fault()
            elif self.execution and self.execution.action in SETUP_ACTIONS:
                self.cancel()
        elif (self.execution and self.execution.source != 'System'
              and (executing or self.execution.action in SETUP_ACTIONS | {'stop', 'disable'})
              and not self.devices.authority):
            self.disconnected_execution()
            self.fault = self.fault or '운전 중 Motion Server 제어권 상실'
            self.state = 'Fault'
        elif self.state == 'Init' and not self.mode_readiness_issues(mode):
            self.state = 'Ready'

    def signal_feedback(self):
        event, self.update = self.update, asyncio.Event()
        event.set()

    def disconnected(self, reason):
        self.devices.disconnect()
        self.parameter_preview = None
        self.pv_limits = None
        self.signal_feedback()
        if self.execution and self.execution.action in SERVER_RESTART_ACTIONS | {'initialize'}:
            return
        if self.state != 'Init':
            self.disconnected_execution()
            self.state = 'Fault'
            self.fault = f'Motion Server 연결 단절 · {reason}'

    def disconnected_execution(self):
        execution = self.cancel()
        if execution and execution.action in OPERATING_ACTIONS | {'stop', 'disable'}:
            names = execution.axes if execution.action in {'stop', 'disable'} else AXES
            loaders = self.include_reference_loader(self.devices.loader_targets(execution.target_mode))
            self.stop_unconfirmed = [
                target_label(side, name) for side in SIDES[execution.target_mode] for name in names
            ] + [target_label(*target) for target in loaders]
            for target in loaders:
                self.loader_stops[target] = 'unconfirmed'

    async def wait_feedback(self, names, predicate, after=None, *, target_mode='DT'):
        baseline = self.devices.version if after is None else after
        while True:
            axes = self.devices.axis_states(names, target_mode)
            if self.devices.version > baseline and all(axes.values()):
                if predicate(axes):
                    return
            await self.update.wait()

    def cancel(self):
        if self.task and self.task is not asyncio.current_task():
            self.task.cancel()
        previous, self.execution = self.execution, None
        if previous and previous.action == 'auto':
            self.auto.phase = '실패' if self.fault else '중단'
        if previous and previous.action in SETUP_ACTIONS:
            if self.setup_operation['phase'] == 'running':
                detail = self.fault or '설정 작업이 중단됐습니다.'
                if previous.action == 'sync_stop':
                    detail = f"{self.setup_operation['target']} 정지 미확인 · {detail}"
                self.setup_operation = self.setup_operation | {'phase': 'failed', 'detail': detail}
            if previous.action in PARAMETER_WRITES:
                self.parameter_preview = None
                self.fault = self.fault or '중단된 Parameter Pairing의 적용 상태를 확인하세요.'
                self.state = 'Fault'
        return previous

    def require_ready(self):
        if self.state != 'Ready' or self.execution:
            raise CommandRejected('Ready 상태에서 조작 설정을 변경할 수 있습니다.')

    def connect_source(self, source):
        self.connected_sources.setdefault(source, object())

    def disconnect_source(self, source):
        self.connected_sources.pop(source, None)
        if self.source == source:
            self.set_operator(None)
            self.input_lost(source)

    def set_operator(self, source):
        self.source = source
        self.haptic_event = None
        self.operator_revision += 1
        self.pendant_input_neutral = False
        self.pv_limits = None

    def require_operator(self, source):
        if source is None or source != self.source:
            raise CommandRejected('다른 조작 소스가 선택되어 있습니다. 조작권을 확인하세요.')

    def change_source(self, source):
        self.require_ready()
        connection = self.connected_sources.get(source)
        if connection is None:
            raise CommandRejected('연결된 조작 장치를 선택하세요.')
        if source == self.source:
            return
        if not self.devices.motion.connected:
            raise CommandRejected('Motion Server 연결이 필요합니다.')
        mode = self.target_mode
        issues = self.mode_readiness_issues(mode, confirm_loader_stop=True)
        if issues:
            raise CommandRejected('운전 대상의 정지와 정상 상태를 확인하세요. ' + ', '.join(dict.fromkeys(issues)))
        states = self.devices.axis_states(AXES, mode)
        if all(not axis.enabled for axis in states.values()):
            self.set_operator(source)
            return
        if not self.devices.authority:
            raise CommandRejected('조작 소스 변경 전 Servo Off에 Motion Server 제어권이 필요합니다.')
        self.state = 'Running'
        self.start(Execution('disable', 'System', axes=AXES, target_mode=mode),
                   {'next_source': source, 'next_connection': connection})

    def change_target_mode(self, mode):
        if mode not in SIDES:
            raise CommandRejected('유효한 운전 대상을 지정하세요.')
        if mode == self.target_mode:
            self.require_ready()
            return
        if mode == 'Sync':
            issues = self.sync_blockers()
        else:
            self.require_ready()
            issues = self.mode_readiness_issues(mode)
            if not self.devices.motion.connected or self.devices.server_fault:
                issues.append('Motion Server 연결과 정상 상태 확인 필요')
        if issues:
            raise CommandRejected(', '.join(dict.fromkeys(issues)))
        self.target_mode = mode
        self.pv_limits = None

    def change_pendant(self, mode=None, axis=None, loader=None, *, source='HMI',
                       speed_step=None, parameter_axis=None, parameter_side=None):
        self.require_ready()
        self.require_operator(source)
        if mode is not None and mode not in PENDANT_MODES:
            raise CommandRejected('유효한 Pendant 모드를 선택하세요.')
        if mode is not None and mode != self.pendant_mode:
            if is_pendant(self.source) and self.pendant_connected and not self.pendant_input_neutral:
                raise CommandRejected('L2를 놓고 조작 스틱을 중립에 두세요.')
            if is_pendant(source):
                issues = self.mode_readiness_issues(self.target_mode)
                if issues:
                    raise CommandRejected(', '.join(issues))
        if loader is not None and loader not in self.devices.loader_names:
            raise CommandRejected('유효한 Loader를 선택하세요.')
        if speed_step is not None and (self.pendant_mode != 'Multi' or speed_step not in (-1, 1)):
            raise CommandRejected('다축 PV에서 속도 단계를 변경할 수 있습니다.')
        if parameter_axis is not None or parameter_side is not None:
            if (self.pendant_mode != 'ParameterSync'
                    or (parameter_axis is not None and parameter_axis not in AXES)
                    or (parameter_side is not None and parameter_side not in SIDES['Sync'])):
                raise CommandRejected('Parameter Sync의 대상 축과 복사 방향을 확인하세요.')
            if parameter_axis is not None and parameter_axis != self.pendant_parameter_axis:
                self.pendant_parameter_axis = parameter_axis
                self.parameter_preview = None
            if parameter_side is not None and parameter_side != self.pendant_parameter_side:
                self.pendant_parameter_side = parameter_side
                self.parameter_preview = None
        if mode is not None and mode != self.pendant_mode:
            if self.production.teaching and mode == 'Auto':
                raise CommandRejected('티칭을 먼저 종료하세요.')
            if mode == 'Auto':
                self.last_manual_mode = self.pendant_mode
            self.pendant_mode = mode
            self.pv_limits = None
        if axis is not None:
            self.pendant_axis = axis
        if loader is not None:
            self.pendant_loader = loader
        if speed_step is not None:
            self.speed_index = max(0, min(self.speed_index + speed_step, len(self.speed_scales) - 1))

    def configure_devices(self, action, axis=None, side=None, *, source='HMI', comparison_id=None,
                          revision=None, parameters=None, loader_name=None):
        self.require_ready()
        self.require_operator(source)
        if not self.devices.motion.connected or not self.devices.authority:
            raise CommandRejected('Device Setup 작업에 Motion Server 연결과 제어권이 필요합니다.')
        if action == 'alignment' and self.pendant_mode == 'Auto':
            raise CommandRejected('Manual에서 State Alignment를 실행하세요.')
        if is_pendant(source):
            allowed = ((self.pendant_mode == 'Alignment' and action == 'alignment')
                       or (self.pendant_mode == 'ParameterSync'
                           and action in {'parameter_compare', 'parameter_apply'}
                           and (axis, side) == (self.pendant_parameter_axis, self.pendant_parameter_side)))
            if not self.pendant_input_neutral or not allowed:
                raise CommandRejected('Pendant 모드와 대상, L2 해제 및 스틱 중립을 확인하세요.')
        if action == 'sync_stop':
            self.start_sync_stop(source, axis, loader_name)
            return
        if (action not in SETUP_ACTIONS or (action != 'alignment' and axis not in AXES)
                or (action not in {'alignment', 'pdo_compare'} and side not in SIDES['Sync'])):
            raise CommandRejected('Device Setup 작업과 대상 축 또는 방향을 지정하세요.')
        issues = self.setup.issues(axis, side if action in {'parameter_save', 'parameter_edit'} else None,
                                   alignment=action == 'alignment')
        if issues:
            raise CommandRejected(', '.join(issues))
        preview = self.parameter_preview
        if action in PARAMETER_WRITES:
            if (not preview or preview['axis'] != axis
                    or (action == 'parameter_apply' and preview['source_side'] != side)):
                raise CommandRejected('같은 축의 최신 파라미터를 먼저 비교하세요.')
            if not is_pendant(source) and (comparison_id != preview['comparison_id']
                                    or revision != sum(preview['revisions'].values())):
                raise CommandRejected('비교 결과가 바뀌었습니다. 최신 값을 확인한 뒤 다시 요청하세요.')
            if action == 'parameter_apply' and preview.get('issues'):
                raise CommandRejected('복사할 수 없는 항목이 있습니다. 비교 결과를 확인하세요.')
            if action == 'parameter_edit':
                column = 'source' if side == preview['source_side'] else 'target'
                if preview[column].keys() != PARAMETER_KEYS or not parameters or parameters.keys() != PARAMETER_KEYS:
                    raise CommandRejected('선택한 축의 파라미터 8개와 각 단위를 확인하세요.')
        if action == 'parameter_compare':
            self.parameter_preview = None
        self.setup_operation = {'action': action, 'phase': 'running', 'detail': '장치 상태 확인 중'}
        self.state = 'Running'
        self.start(Execution(action, source, target_mode=self.target_mode),
                   {'axis': axis, 'side': side, 'preview': preview, 'parameters': parameters})

    def start_sync_stop(self, source, axis, loader_name):
        if (axis is None) == (loader_name is None):
            raise CommandRejected('정지할 실제 축 또는 Loader 한 대를 지정하세요.')
        target = {'kind': 'axis', 'name': axis} if axis is not None else {'kind': 'loader', 'name': loader_name}
        if target not in self.sync_stop_targets():
            raise CommandRejected('DT에서 정지 확인이 필요한 실제 장치와 유효한 피드백을 확인하세요.')
        name = target['name']
        label = f'실제 {name}축' if axis is not None else target_label('physical', name)
        self.setup_operation = {'action': 'sync_stop', 'target': label, 'phase': 'running',
                                'detail': f'{label} 정지 확인 중'}
        self.state = 'Running'
        self.start(Execution('sync_stop', source, target_mode=self.target_mode,
                             axes=(axis,) if axis is not None else (),
                             loader_targets=(('physical', loader_name),) if loader_name is not None else ()),
                   {'axis': axis, 'side': 'physical'})

    def include_reference_loader(self, loaders):
        reference = self.setup.reference_loader
        return (*loaders, reference) if reference and reference not in loaders else loaders

    def dispatch(self, action, source='HMI', axes=None, **data):
        if self.pendant_mode == 'Auto' and action in MOTION_ACTIONS | {'enable', 'axis_mode', 'jog_speed'}:
            raise CommandRejected('Auto에서는 수동 조작을 사용할 수 없습니다.')
        if action == 'jog_speed':
            self.change_jog_speed(axes, data.get('jog_speed'), source=source)
            return
        if (is_pendant(source) and self.pendant_mode in {'Alignment', 'ParameterSync'}
                and action in MOTION_ACTIONS | {'enable'}):
            raise CommandRejected('현재 Pendant 모드에서는 수동 이동과 Servo On이 차단됩니다.')
        if action == 'initialize':
            self.initialize(source)
            return
        if action in SERVER_RESTART_ACTIONS:
            if action == 'restart_server':
                self.require_operator(source)
            issues = self.restart_blockers(recovery=(action == 'restart_server_recovery'))
            if issues:
                raise CommandRejected(', '.join(issues))
            self.start(Execution(action, source, target_mode=self.target_mode), {})
            return
        if action == 'pp':
            axes = tuple(data['positions'])
            speeds = data.get('profile_velocities')
            if speeds is not None and (not isinstance(speeds, dict) or speeds.keys() != data['positions'].keys()
                                       or any(not finite_number(speed) or speed <= 0 for speed in speeds.values())):
                raise CommandRejected('선택한 모든 축의 PP 속도를 0보다 큰 값으로 입력하세요.')
        if action == 'axis_mode' and (not axes or data.get('axis_mode') not in AXIS_MODE_DISPLAYS
                                      or is_pendant(source)):
            raise CommandRejected('HMI에서 축과 PP 또는 PV 모드를 지정하세요.')
        if action in {'stop', 'recover', 'pv'}:
            axes = AXES
        mode = self.target_mode
        if axes is None:
            axes = AXES[:1]
        axes = () if action in {'loader', 'authority'} else tuple(axes)
        if ((not axes and action not in {'loader', 'authority'}) or len(set(axes)) != len(axes)
                or any(name not in AXES for name in axes)
                or (action in {'home', 'jog', 'axis_mode'} and len(axes) != 1)):
            raise CommandRejected('유효한 축을 선택하세요.')
        if action in {'stop', 'disable'}:
            if action == 'disable':
                self.require_operator(source)
            self.stop(source, action, axes)
            return
        if not self.devices.motion.connected:
            raise CommandRejected('Motion Server 연결이 필요합니다.')
        if self.execution:
            raise CommandRejected('다른 동작이 실행 중입니다.')
        if action == 'recover' and self.state == 'Ready':
            if not self.devices.process_data_valid:
                raise CommandRejected('Warning 해제에 유효한 장치 피드백이 필요합니다.')
            if not self.devices.authority:
                raise CommandRejected('축 Warning 해제에 제어권이 필요합니다.')
            if not self.devices.stopped_warning_axes():
                raise CommandRejected('정지 상태에서 해제할 축 Warning을 확인하세요.')
            self.start(Execution('warning_reset', source, target_mode=mode), {})
            return
        loaders = ()
        if action == 'loader':
            name = data.get('loader_name')
            if name is None:
                name = self.pendant_loader if is_pendant(source) else self.devices.default_loader
            if name not in self.devices.loader_names:
                raise CommandRejected('유효한 Loader를 선택하세요.')
            loaders = self.devices.loader_targets(mode, (name,))
        elif action == 'recover':
            loaders = self.include_reference_loader(self.devices.loader_targets(mode))
        states = self.devices.axis_states(axes, mode)
        if action not in {'authority', 'recover'}:
            issues = self.devices.mapping_issues(axes, mode, loaders)
            if not issues:
                issues = self.devices.feedback_issues(axes, mode, loaders)
            if issues:
                raise CommandRejected(', '.join(issues))
        if action == 'recover':
            if self.state != 'Fault':
                raise CommandRejected('Fault 상태에서 복구할 수 있습니다.')
            if not self.devices.process_data_valid:
                raise CommandRejected('Fault 해제에 유효한 장치 피드백이 필요합니다.')
            if not self.devices.authority and self.devices.mapped_fault_axes(self.devices.drive_fault_indices()):
                raise CommandRejected('축 Fault 해제에 제어권이 필요합니다.')
        elif action == 'authority':
            if self.state not in {'Ready', 'Fault'}:
                raise CommandRejected('현재 상태에서 제어권을 변경할 수 없습니다.')
        elif self.state != 'Ready' or source is None or source != self.source or not self.devices.authority:
            raise CommandRejected('Ready 상태, 선택된 조작 소스 및 제어권을 확인하세요.')
        if action in AXIS_MOTION_ACTIONS and any(not axis.enabled for axis in states.values()):
            raise CommandRejected('대상 축의 Servo를 모두 켜세요.')
        if action in {'axis_mode', 'pp'} and any(axis.moving for axis in states.values()):
            raise CommandRejected('대상 축의 정지를 확인하세요.')
        if action in {'pp', 'jog', 'home'}:
            self.require_idle(states)
        elif action in {'axis_mode', 'pv'}:
            # Already in PV, move_vel is a setpoint update, not a new mode request.
            display = AXIS_MODE_DISPLAYS['pv' if action == 'pv' else data['axis_mode']]
            self.require_idle({key: axis for key, axis in states.items() if axis.mode_display != display})
        if action == 'pp':
            wrong_mode = [target_label(side, name) for (side, name), axis in states.items()
                          if axis.mode_display != AXIS_MODE_DISPLAYS['pp']]
            if wrong_mode:
                raise CommandRejected(f'{", ".join(wrong_mode)} 축의 PP 모드를 확인하세요.')
        if action == 'axis_mode' and all(
            axis.mode_display == AXIS_MODE_DISPLAYS[data['axis_mode']] for axis in states.values()
        ):
            return
        if action == 'loader':
            for target in loaders:
                label = target_label(*target)
                if self.devices.loaders[target].conflicting:
                    raise CommandRejected(f'{label} 양단 센서 또는 밸브 출력 동시 ON')
                if not self.devices.loader_mappings[target].endpoint_hold_verified:
                    raise CommandRejected(f'{label}의 양쪽 끝단 유지 동작을 먼저 검증하세요.')
            if data.get('direction') not in {'initial', 'opposite'}:
                raise CommandRejected('Loader 이동 방향을 지정하세요.')
            for target in loaders:
                self.loader_stops.pop(target, None)
        inputs = data.get('inputs', {})
        if action == 'pv':
            if not is_pendant(source) or not valid_pv_inputs(inputs, axes):
                raise CommandRejected('올바른 Pendant PV 입력이 필요합니다.')
            if self.pv_limits is None:
                self.notice = '다축 PV 준비가 필요합니다. L2를 놓고 다시 눌러 Servo On 하세요.'
                raise CommandRejected(self.notice)
            data['pv_speed'] = self.manual.pv_speed * self.speed_scales[self.speed_index]
            data['pv_limits'] = self.pv_limits
        elif action == 'jog':
            data['jog_speed'] = self.jog_speeds[axes[0]]
        execution = Execution(action, source, hold=data.get('hold'), axes=axes,
                              jog_axis=axes[0] if action == 'jog' else None, inputs=inputs,
                              target_mode=mode, loader_targets=loaders)
        if execution.hold:
            execution.expires_at = asyncio.get_running_loop().time() + self.hold_timeout
        if action in MOTION_ACTIONS | {'axis_mode'}:
            self.state = 'Running'
        self.start(execution, data)

    def change_jog_speed(self, axes, speed, *, source):
        self.require_ready()
        self.require_operator(source)
        if is_pendant(source):
            if self.pendant_mode != 'Single' or not self.pendant_connected or not self.pendant_input_neutral:
                raise CommandRejected('단축 Jog에서 L2를 놓고 스틱을 중립에 두세요.')
            axis = self.pendant_axis
        else:
            if not axes or len(axes) != 1 or axes[0] not in AXES:
                raise CommandRejected('Jog 속도를 설정할 축을 하나 선택하세요.')
            axis = axes[0]
        if speed is None:
            speed = 'fast' if self.jog_speeds[axis] == 'slow' else 'slow'
        if speed not in ('slow', 'fast'):
            raise CommandRejected('Jog Low 또는 Jog High를 지정하세요.')
        self.jog_speeds[axis] = speed

    def mapped_axes(self, axes, mode):
        return tuple(name for name in axes if all(name in self.devices.axis_mapping[side]
                                                 for side in SIDES[mode]))

    def initialize(self, source):
        if self.execution and self.execution.action in SERVER_RESTART_ACTIONS:
            raise CommandRejected('Motion Server 재시작이 진행 중입니다.')
        if self.execution and self.execution.action == 'initialize':
            return
        previous = self.cancel()
        auto_stop = bool(previous and (previous.action == 'auto' or previous.auto_stop))
        mode = self.target_mode
        axes = self.mapped_axes(AXES, mode)
        loaders = self.include_reference_loader(tuple(
            target for target in self.devices.loader_targets(mode) if target in self.devices.loader_mappings))
        jog_axis = previous.jog_axis if previous and previous.jog_axis in axes else None
        self.start(Execution('initialize', source, axes=axes, jog_axis=jog_axis, auto_stop=auto_stop,
                             target_mode=mode, loader_targets=loaders), {})

    def stop(self, source, action='stop', axes=AXES, common=True, *, restore_jog_mode=True):
        if self.execution and self.execution.action in SERVER_RESTART_ACTIONS:
            raise CommandRejected('Motion Server 재시작이 진행 중입니다.')
        if not self.devices.motion.connected or (source != 'System' and not self.devices.authority):
            raise CommandRejected('정지 요청에 Motion Server 연결과 제어권이 필요합니다.')
        current = self.execution
        auto_stop = current and (current.action == 'auto' or current.auto_stop)
        if auto_stop:
            action, axes, common = 'stop', AXES, True
        mode = self.target_mode
        axes = self.mapped_axes(axes, mode)
        loaders = ()
        if common and action == 'stop':
            loaders = tuple(target for target in self.devices.loader_targets(mode)
                            if target in self.devices.loader_mappings)
        elif current and current.action in {'loader', 'stop', 'disable'}:
            loaders = current.loader_targets
        elif current and current.action == 'alignment':
            axes = self.mapped_axes(AXES, mode)
            loaders = self.devices.loader_targets(mode)
        loaders = self.include_reference_loader(loaders)
        if not axes and not loaders:
            raise CommandRejected('정지할 장치 매핑이 없습니다.')
        if (current and current.action == action and set(axes) <= set(current.axes)
                and set(loaders) <= set(current.loader_targets)):
            return
        old = self.cancel()
        if old and action == 'disable' and old.action in MOTION_ACTIONS:
            axes = tuple(dict.fromkeys((*axes, *old.axes)))
        if self.state != 'Fault':
            self.state = 'Running'
        for target in loaders:
            self.loader_stops[target] = 'pending'
        self.stop_unconfirmed = []
        jog_axis = old.jog_axis if restore_jog_mode and old and old.jog_axis in axes else None
        self.start(Execution(action, source, axes=axes, jog_axis=jog_axis, auto_stop=bool(auto_stop),
                             target_mode=mode, loader_targets=loaders), {})

    def stop_after_fault(self, *, restore_jog_mode=True):
        try:
            self.stop('System', restore_jog_mode=restore_jog_mode)
        except CommandRejected:
            self.disconnected_execution()

    def start(self, execution, data):
        self.notice = None
        if execution.action in SERVER_RESTART_ACTIONS | PARAMETER_WRITES | {
            'enable', 'disable', 'initialize', 'recover', 'warning_reset',
        }:
            self.pv_limits = None
        self.execution = execution
        now = asyncio.get_running_loop().time()
        timeouts = self.motion_timeouts
        duration = {
            'stop': self.stop_timeout, 'disable': self.stop_timeout,
            'pp': timeouts.pp, 'home': timeouts.homing, 'loader': timeouts.loader, 'enable': timeouts.servo_on,
            'jog': None, 'pv': None, 'initialize': None, 'auto': None,
        }.get(execution.action, 5.0)
        self.task = asyncio.create_task(
            self.execute(execution, data, None if duration is None else now + duration)
        )

    async def execute(self, execution, data, deadline):
        action = execution.action
        if action == 'recipe_save':
            try:
                await self.production.save(execution, data['record'])
            except (ValueError, RuntimeError, MotionRejected, OSError) as error:
                self.notice = str(error) or '저장 실패 · 위치 한계 확인 시간 초과'
                if isinstance(data['record'], AutoSetup):
                    self.production.setup_message = self.notice
                else:
                    self.production.message = self.notice
            finally:
                if self.execution is execution:
                    self.execution = None
            return
        if action in SETUP_ACTIONS:
            await self.execute_setup(execution, data)
            return
        if action in SERVER_RESTART_ACTIONS:
            try:
                await self.run_server_restart(execution.target_mode, recovery=(action == 'restart_server_recovery'))
            finally:
                if self.execution is execution:
                    self.execution = None
            return
        try:
            async with asyncio.timeout_at(None if action in {'recover', 'warning_reset'} else deadline):
                if action == 'auto':
                    await self.auto.run(execution, **data)
                elif action == 'initialize':
                    await self.run_initialization(execution)
                elif action in {'stop', 'disable'}:
                    await self.execute_stop(execution)
                elif action == 'recover':
                    await self.run_recovery(execution, deadline)
                elif action == 'warning_reset':
                    await self.run_warning_reset(deadline)
                else:
                    await self.execute_axes_or_manual(execution, data)
            if execution.auto_stop and action == 'stop':
                await self.auto.servo_off(execution.target_mode)
                self.auto.phase = '실패' if self.fault else '중단 완료'
        except asyncio.CancelledError:
            raise
        except MotionRejected as error:
            self.notice = f'{self.notice} · {error}' if action == 'recover' and self.notice else str(error)
            if action in {'stop', 'disable'}:
                self.record_stop_fault(execution, str(error))
            elif action in {'pp', 'pv', 'loader', 'auto'} or (
                    execution.target_mode == 'Sync' and action in OPERATING_ACTIONS):
                self.fault = str(error)
                self.state = 'Fault'
                self.stop_after_fault(restore_jog_mode=action != 'jog')
            elif self.state != 'Fault':
                self.state = 'Ready'
        except (ConnectionError, ValueError, RuntimeError, TimeoutError, CommandRejected) as error:
            self.state = 'Fault'
            detail = str(error) or '피드백 또는 응답 시간 초과'
            if action in {'stop', 'disable'}:
                self.record_stop_fault(execution, detail)
            else:
                if action == 'loader':
                    _, name = execution.loader_targets[0]
                    detail = f'{name} 이동: {str(error) or "이동 완료 확인 시간 초과"}'
                elif action == 'home' and isinstance(error, TimeoutError):
                    detail = 'Homing 실패 · 완료 확인 시간 초과'
                self.fault = detail
                if action in OPERATING_ACTIONS:
                    self.stop_after_fault(restore_jog_mode=action != 'jog')
        else:
            if action in {'recover', 'initialize'}:
                self.fault = None
            if action == 'initialize':
                self.stop_unconfirmed = []
                for target in execution.loader_targets:
                    if self.loader_stops.get(target) == 'unconfirmed':
                        self.loader_stops[target] = 'confirmed'
                reference = self.setup.reference_loader
                if reference and self.devices.loader_outputs_off(reference):
                    self.setup.reference_loader = None
            if action == 'loader':
                completed = {target_label(*target) for target in execution.loader_targets}
                self.stop_unconfirmed = [label for label in self.stop_unconfirmed if label not in completed]
            if not self.fault and self.execution is execution and 'next_source' in data:
                source = data['next_source']
                if self.connected_sources.get(source) is not data['next_connection']:
                    self.notice = '조작권을 받을 장치의 연결이 끊겼습니다.'
                elif issues := self.mode_readiness_issues(execution.target_mode, confirm_loader_stop=True):
                    self.notice = ', '.join(issues)
                else:
                    self.set_operator(source)
            self.state = 'Fault' if self.fault else 'Ready'
        finally:
            if self.execution is execution:
                self.execution = None

    async def execute_setup(self, execution, data):
        action = execution.action
        name, side = data['axis'], data['side']

        def progress(detail):
            self.setup_operation = self.setup_operation | {'detail': detail}

        result = None
        timeout = {'alignment': self.motion_timeouts.alignment, 'sync_stop': self.stop_timeout}.get(action, 20)
        try:
            async with asyncio.timeout(timeout):
                if action == 'sync_stop':
                    await self.execute_sync_stop(execution)
                elif action == 'parameter_compare':
                    progress('원본과 대상 파라미터 읽는 중')
                    result = await self.setup.parameter_comparison(name, side)
                    self.parameter_preview = result | {'comparison_id': uuid4().hex,
                                                       'revisions': dict.fromkeys(SIDES['Sync'], 0)}
                    if result.get('issues'):
                        self.setup_operation = self.setup_operation | {
                            'phase': 'failed', 'detail': '일부 항목 복사 불가 · 비교 결과 확인', 'result': result,
                        }
                        return
                elif action in PARAMETER_WRITES:
                    progress('대상 적용 및 읽기 확인 중')
                    preview = data['preview']
                    if action == 'parameter_edit':
                        target_side = side
                        result = await self.setup.apply_edited_parameters(preview, side, data['parameters'])
                    else:
                        target_side = 'virtual' if side == 'physical' else 'physical'
                        result = await self.setup.apply_parameters(preview)
                    if is_pendant(execution.source):
                        self.parameter_preview = None
                    else:
                        revisions = preview['revisions'] | {target_side: preview['revisions'][target_side] + 1}
                        self.parameter_preview = result | {'comparison_id': preview['comparison_id'],
                                                           'revisions': revisions}
                elif action == 'parameter_save':
                    progress(f'{target_label(side, name)} 저장 중')
                    await self.setup.save_parameters(name, side)
                elif action == 'pdo_compare':
                    progress('PDO Assignment와 Mapping 읽는 중')
                    result = await self.setup.compare_pdo(name)
                else:
                    result = await self.setup.align(progress)
        except (ConnectionError, MotionRejected, ValueError, RuntimeError, TimeoutError) as error:
            detail = str(error) or '작업 확인 시간 초과'
            if action == 'sync_stop':
                detail = f"{self.setup_operation['target']} 정지 미확인 · {str(error) or '정지 확인 시간 초과'}"
            self.setup_operation = self.setup_operation | {'phase': 'failed', 'detail': detail}
            if action in PARAMETER_WRITES and (not isinstance(error, ValueError)
                                               or isinstance(error, StaleParameterComparison)):
                self.parameter_preview = None
            if action == 'alignment' or (action in PARAMETER_WRITES and not isinstance(error, ValueError)):
                self.fault = detail
                self.state = 'Fault'
                if action == 'alignment':
                    self.stop_after_fault()
        else:
            messages = {
                'parameter_compare': '파라미터 비교 완료',
                'parameter_apply': '파라미터 적용 및 읽기 확인 완료',
                'parameter_edit': f'{target_label(side, name)} 수정값 적용 및 읽기 확인 완료' if side else '',
                'parameter_save': f'{target_label(side, name)} Parameter Save 완료' if side else '',
                'pdo_compare': 'PDO Assignment·Mapping 비교 완료',
                'alignment': 'State Alignment 완료',
                'sync_stop': f"{self.setup_operation.get('target', '')} 정지 확인",
            }
            self.setup_operation = self.setup_operation | {'phase': 'complete', 'result': result,
                                                           'detail': messages[action]}
        finally:
            if self.execution is execution:
                self.execution = None
                self.state = 'Fault' if self.fault else 'Ready'

    def restart_blockers(self, *, recovery=False):
        if self.execution or self.state not in {'Ready', 'Fault'}:
            return ['현재 작업이 끝난 뒤 재시작할 수 있습니다.']
        if not self.devices.motion.connected:
            return ['Motion Server 연결이 필요합니다.']
        if not self.devices.authority:
            return ['Motion Server 제어권을 먼저 획득하세요.']
        if recovery:
            return [] if self.devices.restart_recovery_needed else ['복구 재시작이 필요한 서버 상태가 아닙니다.']
        return self.devices.restart_issues(servo_off=True, allow_drive_fault=True)

    async def service_request(self, command):
        async with asyncio.timeout(self.devices.command_timeout):
            return await self.devices.motion.request(command)

    async def restart_readiness_issues(self, mode, *, recovery):
        motion = self.devices.motion
        generation = motion.connection_generation
        server = await self.service_request('system/server/status')
        if not motion.connected or motion.connection_generation != generation:
            raise ConnectionError('상태 확인 중 Motion Server 연결이 변경됐습니다.')
        bus = await self.service_request('system/bus/status')
        if not motion.connected or motion.connection_generation != generation:
            raise ConnectionError('상태 확인 중 Motion Server 연결이 변경됐습니다.')
        if server.get('initialized') is not True or server.get('runtime_state') != 'normal':
            raise RuntimeError('Motion Server 초기화 또는 정상 상태 미확인')
        if bus.get('connected') is not True or bus.get('wkc_ok') is not True:
            raise RuntimeError('정상 EtherCAT 버스 상태 미확인')
        issues = self.devices.restart_issues(bus, servo_off=recovery)
        issues += self.mode_readiness_issues(mode, confirm_loader_stop=True)
        if self.devices.server_runtime != 'normal':
            issues.append('피드백의 정상 서버 상태 미확인')
        if self.devices.authority:
            issues.append('이전 제어권 해제 미확인')
        if self.devices.server_fault:
            issues.append(self.devices.server_fault)
        return list(dict.fromkeys(issues))

    async def run_server_restart(self, mode, *, recovery=False):
        motion = self.devices.motion
        generation = motion.connection_generation
        detail = 'Motion Server의 버스 장애 상태 확인' if recovery else '전체 버스 축과 Loader의 정지 상태 확인'
        self.restart_status = {'phase': 'checking', 'detail': detail}
        errors = (MotionRejected, OSError, RuntimeError, ValueError, TimeoutError)
        try:
            bus = await self.service_request('system/bus/status')
            if motion.connection_generation != generation or not self.devices.authority:
                raise RuntimeError('Motion Server 연결 또는 제어권이 변경됐습니다.')
            issues = (self.devices.restart_recovery_issues(bus) if recovery
                      else self.devices.restart_issues(bus, servo_off=True, allow_drive_fault=True))
            if issues:
                raise RuntimeError(', '.join(issues))
        except errors as error:
            if not motion.connected or motion.connection_generation != generation:
                self.state = 'Fault'
                self.fault = 'Motion Server 연결 단절'
            self.restart_status = {'phase': 'failed', 'detail': str(error) or '재시작 전 버스 확인 시간 초과'}
            return

        self.state = 'Init'
        self.restart_status = {'phase': 'requesting', 'detail': 'Motion Server 재시작 요청 중'}
        try:
            await self.service_request('system/server/restart')
            self.restart_status = {
                'phase': 'reconnecting',
                'detail': f'재시작 접수 · {self.restart_timeout:g}초 후 상태 확인',
            }
            await asyncio.sleep(self.restart_timeout)
            if not motion.connected or motion.connection_generation <= generation:
                raise ConnectionError('새 Motion Server 연결 미확인')
            self.restart_status = {'phase': 'verifying', 'detail': '서버·버스·장치 피드백 확인 중'}
            issues = await self.restart_readiness_issues(mode, recovery=recovery)
        except errors as error:
            detail = str(error) or 'Motion Server 응답 시간 초과'
            self.fault = f'Motion Server 재시작 확인 실패 · {detail}'
            self.state = 'Fault'
            self.restart_status = {'phase': 'failed', 'detail': self.fault}
            return

        if issues:
            self.fault = ', '.join(issues)
            self.state = 'Fault'
        else:
            self.fault = None
            self.stop_unconfirmed = []
            self.state = 'Ready'
        self.restart_status = {'phase': 'complete', 'detail': '재시작 완료'}

    async def execute_stop(self, execution):
        execution.stop_after = self.devices.version
        results = await asyncio.gather(
            self.execute_axes_or_manual(execution, {}),
            *(self.stop_loader(target) for target in execution.loader_targets),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, Exception):
                raise result

    def initialization_issues(self, mode):
        if not self.devices.motion.connected:
            return ['Motion Server 연결 없음']
        if self.devices.server_fault:
            return [self.devices.server_fault]
        issues = self.mode_readiness_issues(mode)
        issues.extend(f'{target_label(*target)} 정지 미확인'
                      for target in self.devices.loader_targets(mode)
                      if self.devices.loaders.get(target) is not None and not self.devices.loader_outputs_off(target))
        return issues

    async def run_initialization(self, execution):
        stop_issue = None
        if self.devices.motion.connected and self.devices.authority:
            self.notice = '초기화 전 정지 확인 중'
            for target in execution.loader_targets:
                self.loader_stops[target] = 'pending'
            try:
                async with asyncio.timeout(self.stop_timeout):
                    await self.execute_stop(execution)
            except (MotionRejected, ConnectionError, ValueError, RuntimeError, TimeoutError) as error:
                stop_issue = str(error) or '정지 확인 시간 초과'
        else:
            stop_issue = 'Motion Server 연결 또는 제어권 없음'
        if stop_issue:
            self.record_stop_fault(execution, stop_issue)
            if execution.auto_stop:
                raise RuntimeError(f'Auto 정지 미확인 · {stop_issue}')
        if execution.auto_stop:
            await self.auto.servo_off(execution.target_mode)
            self.auto.phase = '중단 완료'
        self.state = 'Init'
        self.notice = f'초기화 중 · 정지 요청 확인 필요 ({stop_issue})' if stop_issue else '초기화 중'
        try:
            async with asyncio.timeout(self.init_timeout):
                await self.wait_feedback((), lambda _: not self.initialization_issues(execution.target_mode))
        except TimeoutError as error:
            issues = self.initialization_issues(execution.target_mode)
            reason = ', '.join(issues) or '새 피드백 확인 시간 초과'
            if stop_issue:
                reason += f' · 초기화 전 정지 ({stop_issue})'
            raise RuntimeError(f'초기화 실패 · {reason}') from error
        self.notice = f'초기화 완료 · 새 피드백으로 정지 확인 (초기 정지 요청: {stop_issue})' if stop_issue else '초기화 완료'

    async def execute_axes_or_manual(self, execution, data):
        if execution.action in {'stop', 'initialize'}:
            if execution.axes:
                jog_timeout = min(JOG_STOP_RESPONSE_TIMEOUT_SECONDS, self.stop_timeout / 2)
                await self.devices.stop(execution.axes, execution.jog_axis,
                                        target_mode=execution.target_mode, jog_timeout=jog_timeout)
                await self.wait_feedback(execution.axes, lambda states: all(
                    not axis.moving for axis in states.values()
                ), target_mode=execution.target_mode)
        elif (execution.action == 'enable' and is_pendant(execution.source)
              and self.pendant_mode == 'Multi' and execution.axes == AXES):
            limits = await self.devices.read_pv_limits(execution.axes, execution.target_mode)
            await self.manual.execute(execution, data)
            self.pv_limits = limits
        else:
            await self.manual.execute(execution, data)

    async def run_warning_reset(self, deadline):
        if self.state != 'Ready' or not self.devices.process_data_valid or not self.devices.authority:
            raise MotionRejected('Warning 해제에 Ready 상태, 유효한 피드백 및 제어권이 필요합니다.')
        targets = self.devices.stopped_warning_axes()
        if not targets:
            raise MotionRejected('정지 상태에서 해제할 축 Warning을 확인하세요.')
        labels = ', '.join(target_label(target.side, target.name) for target in targets)

        def warnings_cleared(_):
            return all(
                (axis := self.devices.axis_feedback[target.side].get(target.name)) is not None
                and not axis.warning and not axis.fault and not axis.moving for target in targets
            )

        try:
            async with asyncio.timeout_at(deadline):
                await self.devices.command_axis_group('fault_reset', targets)
                await self.wait_feedback((), warnings_cleared)
        except TimeoutError as error:
            raise MotionRejected(f'Warning 해제 미확인 {labels}') from error
        self.notice = f'Warning 해제 확인 {labels}'

    async def run_recovery(self, execution, deadline):
        def target_state(target):
            return self.devices.axis_feedback[target.side].get(target.name)

        def stopped_without_fault(axis):
            return axis is not None and not axis.moving and not axis.fault

        def axes_recovered(_):
            operating = self.devices.axis_states(execution.axes, execution.target_mode)
            return (self.devices.process_data_valid
                    and all(stopped_without_fault(axis) for axis in operating.values() if axis is not None)
                    and all(stopped_without_fault(target_state(target)) for target in selected))

        targets = ()
        remaining = None
        after = None
        try:
            async with asyncio.timeout_at(deadline):
                indices = await self.devices.read_drive_fault_indices()
                targets = self.devices.mapped_fault_axes(indices)
                if not self.devices.process_data_valid:
                    raise RuntimeError('Fault 해제에 유효한 장치 피드백이 필요합니다.')
                selected = tuple(target for target in targets if target_state(target) is not None)
                if selected and not self.devices.authority:
                    raise RuntimeError('축 Fault 해제에 제어권이 필요합니다.')
                after = self.devices.version
                warning_targets = self.devices.stopped_warning_axes() if self.devices.authority else ()
                reset_targets = tuple(dict.fromkeys((*selected, *warning_targets)))
                if reset_targets:
                    await self.devices.command_axis_group('fault_reset', reset_targets)
                    after = self.devices.version
                await self.wait_feedback((), axes_recovered, after=after, target_mode=execution.target_mode)
                remaining = await self.devices.read_drive_fault_indices()
                if remaining:
                    mapped = {axis.index: target_label(axis.side, axis.name)
                              for axis in self.devices.mapped_fault_axes(remaining)}
                    unresolved = ', '.join(mapped.get(index, f'Axis Index {index}') for index in sorted(remaining))
                    raise RuntimeError(f'축 Fault 해제 미확인: {unresolved}')
                missing = [target_label(target.side, target.name) for target in targets
                           if not stopped_without_fault(target_state(target))]
                if missing:
                    raise RuntimeError('축 Fault 해제 또는 정지 미확인: ' + ', '.join(missing))
                self.confirm_recovery_readiness(execution)
        except TimeoutError as error:
            if after is not None and self.devices.version > after and self.devices.process_data_valid:
                try:
                    remaining = await self.devices.read_drive_fault_indices()
                except (ConnectionError, MotionRejected, RuntimeError, TimeoutError, ValueError):
                    pass
            raise RuntimeError('Fault 해제 후 정지·준비 상태 확인 시간 초과') from error
        finally:
            if self.execution is execution and targets and after is not None:
                fresh = self.devices.process_data_valid and self.devices.version > after
                pending = self.devices.drive_fault_indices() if remaining is None else remaining
                diagnostics_checked = remaining is not None or not self.devices.server_fault
                cleared, unconfirmed = [], []
                for target in targets:
                    cleared_target = (fresh and diagnostics_checked and target.index not in pending
                                      and stopped_without_fault(target_state(target)))
                    (cleared if cleared_target else unconfirmed).append(target_label(target.side, target.name))
                parts = []
                if cleared:
                    parts.append('Fault 해제 확인 ' + ', '.join(cleared))
                if unconfirmed:
                    parts.append('Fault 해제 미확인 ' + ', '.join(unconfirmed))
                self.notice = ' · '.join(parts)

    def confirm_recovery_readiness(self, execution):
        mode, loaders = execution.target_mode, execution.loader_targets
        issues = self.devices.mapping_issues(execution.axes, mode, loaders)
        issues += self.devices.feedback_issues(execution.axes, mode, loaders)
        issues.extend(f'{target_label(side, name)} 정지 또는 Fault 해제 미확인'
                      for (side, name), axis in self.devices.axis_states(execution.axes, mode).items()
                      if axis is not None and (axis.moving or axis.fault))
        if self.devices.server_fault:
            issues.append(self.devices.server_fault)
        unconfirmed = []
        for target in loaders:
            label = target_label(*target)
            loader = self.devices.loaders.get(target)
            if self.loader_stops.get(target) == 'unconfirmed':
                if self.devices.loader_outputs_off(target):
                    self.loader_stops[target] = 'confirmed'
                    if self.setup.reference_loader == target:
                        self.setup.reference_loader = None
                else:
                    unconfirmed.append(label)
                    if loader is not None and not loader.conflicting and not loader.outputs_off:
                        issues.append(f'{label} 밸브 출력 OFF를 확인하세요.')
            if loader and loader.conflicting:
                issues.append(f'{label} 양단 센서 또는 밸브 출력 동시 ON')
        self.stop_unconfirmed = unconfirmed
        if issues:
            raise RuntimeError(', '.join(dict.fromkeys(issues)))

    async def execute_sync_stop(self, execution):
        if execution.loader_targets:
            await self.stop_loader(execution.loader_targets[0])
            return
        name = execution.axes[0]
        await self.devices.stop_physical_axis(name)

        def stopped(_):
            axis = self.devices.axis_feedback['physical'].get(name)
            return axis is not None and not axis.moving and not axis.fault

        await self.wait_feedback((), stopped)

    async def stop_loader(self, target):
        await self.devices.command_loader(target=target)
        await self.wait_feedback((), lambda _: self.devices.loader_outputs_off(target))
        self.loader_stops[target] = 'confirmed'
        if self.setup.reference_loader == target:
            self.setup.reference_loader = None

    def record_stop_fault(self, execution, detail):
        fresh = execution.stop_after is not None and self.devices.version > execution.stop_after
        self.stop_unconfirmed = [
            target_label(side, name)
            for (side, name), axis in self.devices.axis_states(execution.axes, execution.target_mode).items()
            if not fresh or axis is None or axis.moving or (execution.action == 'disable' and axis.enabled)
        ]
        for target in execution.loader_targets:
            if fresh and self.devices.loader_outputs_off(target):
                self.loader_stops[target] = 'confirmed'
            elif self.loader_stops.get(target) != 'confirmed':
                self.loader_stops[target] = 'unconfirmed'
                self.stop_unconfirmed.append(target_label(*target))
        target_detail = f' · 정지 미확인 {", ".join(self.stop_unconfirmed)}' if self.stop_unconfirmed else ''
        stop_issue = f'정지 요청 실패 ({detail}){target_detail}'
        self.fault = f'{self.fault} · {stop_issue}' if self.fault else stop_issue
        self.state = 'Fault'

    def observe_pendant_pv_input(self, inputs):
        self.manual.observe_pv_input(self.target_mode, inputs)

    def hold(self, source, key, pressed, inputs=None):
        execution = self.execution
        if not execution or execution.hold != key or execution.source != source:
            return
        now = asyncio.get_running_loop().time()
        if pressed and now < execution.expires_at:
            if execution.action == 'pv':
                if not valid_pv_inputs(inputs, execution.axes):
                    self.input_lost(source)
                    return
                if not any(inputs.values()) and any(execution.inputs.values()):
                    execution.pv_neutral_pending = True
                execution.inputs = inputs
            execution.expires_at = now + self.hold_timeout
        else:
            self.input_lost(source)

    def input_lost(self, source):
        if self.execution and self.execution.action == 'auto' and self.execution.source == source:
            self.stop_after_fault()
            return
        if self.execution and self.execution.hold and self.execution.source == source:
            try:
                self.stop(source, axes=self.execution.axes, common=False)
            except CommandRejected as error:
                self.cancel()
                self.state = 'Fault'
                self.fault = f'정지 미확인: {error}'

    async def monitor_hold(self):
        while True:
            execution = self.execution
            if execution and execution.hold:
                if asyncio.get_running_loop().time() >= execution.expires_at:
                    self.input_lost(execution.source)
            await asyncio.sleep(0.05)

    def snapshot(self):
        def axes_snapshot(side):
            return {name: asdict(axis) | {'enabled': axis.enabled, 'moving': axis.moving}
                    if (axis := self.devices.axis_feedback[side].get(name)) else None for name in AXES}

        def loader_snapshot(target):
            mapping = self.devices.loader_mappings.get(target)
            if not mapping:
                return None
            loader = self.devices.loaders.get(target)
            return {
                'feedback': asdict(loader) | {'endpoint': loader.endpoint, 'conflicting': loader.conflicting}
                if loader else None,
                'stop_confirmation': self.loader_stops.get(target),
                'endpoint_hold_verified': mapping.endpoint_hold_verified,
            }

        loaders = {
            name: {side: loader_snapshot((side, name)) for side in SIDES['Sync']}
            for name in self.devices.loader_names
        }
        default = loaders.get(self.devices.default_loader, {})
        return {
            'state': self.state, 'target_mode': self.target_mode, 'operation_mode': 'Auto' if self.pendant_mode == 'Auto' else 'Manual',
            'source': self.source, 'connected': self.devices.motion.connected,
            'hmi_sources': [source for source in self.connected_sources if source.startswith('HMI ')],
            'pendant_sources': {source: source in self.connected_sources for source in PENDANT_SOURCES},
            'authority': self.devices.authority, 'fault': self.fault,
            'warning_reset_available': (self.state == 'Ready' and self.devices.authority
                                        and bool(self.devices.stopped_warning_axes())),
            'notice': self.notice, 'activity': self.execution.action if self.execution else None,
            'pendant_connected': self.pendant_connected,
            'pendant_input_neutral': self.pendant_input_neutral,
            'process_data_valid': self.devices.process_data_valid,
            'virtual': axes_snapshot('virtual'),
            'physical': axes_snapshot('physical') if self.devices.axis_mapping['physical'] else {},
            'loaders': loaders,
            'loader': default.get('virtual'),
            'physical_loader': default.get('physical'),
            'device_setup': {
                'devices': self.devices.setup_devices(), 'sync_blockers': self.sync_blockers(),
                'sync_stop_targets': self.sync_stop_targets(),
                'operation': self.setup_operation,
                'parameter_preview': self.parameter_preview,
                'alignment_blockers': self.setup.issues(None, alignment=True),
                'axis_blockers': {name: {
                    'pair': self.setup.issues(name),
                    **{side: self.setup.issues(name, side) for side in SIDES['Sync']},
                } for name in AXES},
            },
            'diagnostics': {
                'server_initialized': self.devices.server_initialized,
                'runtime_state': self.devices.server_runtime,
                'servo_on_indices': [
                    index for index, word in enumerate(self.devices.bus_statuswords)
                    if type(word) is int and word & 0x006F == 0x0027
                ],
                'restart_recovery': self.devices.restart_recovery_needed,
                'restart_blockers': self.restart_blockers(recovery=self.devices.restart_recovery_needed),
                'restart': self.restart_status,
            },
            'stop_unconfirmed': list(self.stop_unconfirmed),
            'pp_default_speed_mm_s': DEFAULT_PP_SPEED_MM_S,
            'jog_speeds': dict(self.jog_speeds),
            'pendant_mode': self.pendant_mode, 'pendant_axis': self.pendant_axis,
            'pendant_loader': self.pendant_loader,
            'pendant_parameter_axis': self.pendant_parameter_axis,
            'pendant_parameter_side': self.pendant_parameter_side,
            'pendant_pv_scale': self.speed_scales[self.speed_index],
            'pendant_pv_max_speed': self.manual.pv_speed * self.speed_scales[self.speed_index],
            'pv': self.manual.pv_status,
            'auto': self.production.snapshot(),
        }


def valid_pv_inputs(inputs, axes):
    return bool(inputs) and set(inputs) == set(axes) and all(
        math.isfinite(value) and -1 <= value <= 1 for value in inputs.values()
    )
