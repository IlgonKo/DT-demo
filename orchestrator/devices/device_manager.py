import asyncio
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from time import time_ns
from types import MappingProxyType

from orchestrator.interfaces.motion_server.client import MotionRejected

AXES = ('X', 'Y', 'Z')
AXIS_MODE_DISPLAYS = MappingProxyType({'pp': 1, 'pv': 3})
SIDES = {'DT': ('virtual',), 'Sync': ('virtual', 'physical')}
SIDE_LABELS = {'virtual': '가상', 'physical': '실제'}
RESTART_RECOVERY_STATES = {'bus_disconnected', 'initialization_error'}
JOG_STOP_RESPONSE_TIMEOUT_SECONDS = 0.7


@dataclass(frozen=True)
class AxisTarget:
    side: str
    name: str
    index: int


def target_label(side, name):
    return f'{SIDE_LABELS[side]} {name}'


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def canonical_axis_keys(values):
    values = dict(values)
    if 'X1' in values and 'X' in values:
        raise ValueError('X 축 설정이 중복됩니다.')
    return {'X' if name == 'X1' else name: value for name, value in values.items()}


@dataclass(frozen=True)
class AxisState:
    position: float
    velocity: float
    statusword: int
    mode_display: int | None = None
    motion_idle: bool | None = None

    @property
    def idle(self):
        return self.motion_idle is True and not self.moving

    @property
    def moving(self):
        return bool(self.statusword & 0x0100)

    @property
    def enabled(self):
        return self.statusword & 0x006F == 0x0027

    @property
    def fault(self):
        return bool(self.statusword & 0x0008)

    @property
    def warning(self):
        return bool(self.statusword & 0x0080)


@dataclass(frozen=True)
class AxisLimits:
    lower: float
    upper: float
    max_velocity: float
    deceleration: float


@dataclass(frozen=True)
class LoaderMapping:
    io: str
    input_slot: int
    output_slot: int
    initial_sensor: int
    opposite_sensor: int
    initial_output: int
    opposite_output: int
    endpoint_hold_verified: bool = False

    def __post_init__(self):
        slots = (self.input_slot, self.output_slot)
        channels = (self.initial_sensor, self.opposite_sensor, self.initial_output, self.opposite_output)
        if (not isinstance(self.io, str) or not self.io.strip()
                or any(type(slot) is not int or slot < 1 for slot in slots)
                or any(type(channel) is not int or channel < 0 for channel in channels)
                or self.initial_sensor == self.opposite_sensor
                or self.initial_output == self.opposite_output
                or type(self.endpoint_hold_verified) is not bool):
            raise ValueError('잘못된 Loader I/O 설정')

    @property
    def signals(self):
        return {
            (self.io, self.input_slot, 'DI', self.initial_sensor),
            (self.io, self.input_slot, 'DI', self.opposite_sensor),
            (self.io, self.output_slot, 'DO', self.initial_output),
            (self.io, self.output_slot, 'DO', self.opposite_output),
        }


@dataclass(frozen=True)
class LoaderState:
    initial_sensor: bool
    opposite_sensor: bool
    initial_output: bool
    opposite_output: bool

    @property
    def endpoint(self):
        if self.initial_sensor == self.opposite_sensor:
            return None
        return 'initial' if self.initial_sensor else 'opposite'

    def at_commanded_endpoint(self, direction):
        if self.endpoint != direction:
            return False
        if direction == 'initial':
            return self.initial_output and not self.opposite_output
        return self.opposite_output and not self.initial_output

    @property
    def outputs_off(self):
        return not (self.initial_output or self.opposite_output)

    @property
    def conflicting(self):
        return ((self.initial_sensor and self.opposite_sensor)
                or (self.initial_output and self.opposite_output))

    @property
    def stopped(self):
        if self.conflicting:
            return False
        endpoint = self.endpoint
        return self.outputs_off or (endpoint is not None and self.at_commanded_endpoint(endpoint))


class DeviceManager:
    def __init__(self, mapping, pv_bounds=None, loader_mapping=None, *,
                 physical_mapping=None, physical_loader=None, loader_pairs=None, command_timeout=2.0):
        mappings = {'virtual': canonical_axis_keys(mapping), 'physical': canonical_axis_keys(physical_mapping or {})}
        indices = [index for axes in mappings.values() for index in axes.values()]
        if (any(set(axes) - set(AXES) for axes in mappings.values())
                or any(type(index) is not int or index < 0 for index in indices)
                or len(set(indices)) != len(indices)):
            raise ValueError('실제·가상 축에는 서로 다른 0 이상의 Axis Index가 필요합니다.')
        if loader_pairs is None:
            loader_pairs = ({'Loader': {'virtual': loader_mapping, 'physical': physical_loader}}
                            if loader_mapping or physical_loader else {})
        loader_targets = {
            (side, name): address for name, pair in loader_pairs.items()
            for side, address in pair.items() if address is not None
        }
        signals = set()
        for (side, name), address in loader_targets.items():
            if signals & address.signals:
                raise ValueError(f'{target_label(side, name)} I/O 신호가 다른 Loader와 중복됩니다.')
            signals.update(address.signals)
        if not finite_number(command_timeout) or command_timeout <= 0:
            raise ValueError('Motion Server 응답 제한 시간은 양수여야 합니다.')
        self.command_timeout = command_timeout
        self.axis_mapping = MappingProxyType({
            side: MappingProxyType(axes) for side, axes in mappings.items()
        })
        self.loader_names = tuple(loader_pairs)
        self.default_loader = self.loader_names[0] if self.loader_names else None
        self.loader_mappings = MappingProxyType(loader_targets)
        self.pv_bounds = canonical_axis_keys(pv_bounds or {})
        for name, bounds in self.pv_bounds.items():
            if (name not in AXES or not isinstance(bounds, (list, tuple))
                    or len(bounds) != 2 or not all(map(finite_number, bounds))
                    or bounds[0] >= bounds[1]):
                raise ValueError('잘못된 PV 작업 범위')
        self.motion = None
        self.version = 0
        self.authority = False
        self.server_fault = None
        self.clear_feedback()

    @classmethod
    def from_config(cls, path, *, command_timeout=2.0):
        config = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(config, dict) or not isinstance(config.get('axes'), dict):
            raise ValueError('Device Manager 설정에 축 매핑을 지정하세요.')
        axes = canonical_axis_keys(config['axes'])
        if 'loaders' in config and 'loader' in config:
            raise ValueError('Loader 설정은 loaders 또는 기존 loader 중 하나만 지정하세요.')
        loaders = config.get('loaders', {'Loader': config['loader']} if 'loader' in config else {})
        sides = SIDES['Sync']
        if (not isinstance(loaders, dict)
                or any(not name.strip() or name in (*AXES, 'X1') or len(name) > 80
                       or not isinstance(pair, dict) or set(pair) - set(sides)
                       or any(value is not None and not isinstance(value, dict) for value in pair.values())
                       for name, pair in loaders.items())
                or any(name not in AXES or not isinstance(row, dict) or set(row) - set(sides)
                       for name, row in axes.items())):
            raise ValueError('Device Manager 설정의 논리 이름 또는 실제·가상 구분을 확인하세요.')
        mappings = {
            side: {name: row[side] for name, row in axes.items() if row.get(side) is not None}
            for side in sides
        }
        pairs = {
            name: {side: LoaderMapping(**entry) for side, entry in pair.items() if entry is not None}
            for name, pair in loaders.items()
        }
        return cls(mappings['virtual'], config.get('pv_bounds_mm'),
                   physical_mapping=mappings['physical'], loader_pairs=pairs,
                   command_timeout=command_timeout)

    @property
    def loader(self):
        return self.loaders.get(('virtual', self.default_loader))

    def loader_targets(self, mode, names=None):
        names = self.loader_names if names is None else names
        return tuple((side, name) for name in names for side in SIDES[mode])

    def clear_feedback(self):
        self.process_data_valid = False
        self.feedback_received_ns = None
        self.server_initialized = False
        self.server_runtime = None
        self.server_warning = False
        self.bus_statuswords = ()
        self.axis_feedback = MappingProxyType({side: MappingProxyType({}) for side in SIDES['Sync']})
        self.loaders = MappingProxyType({})

    def update(self, feedback):
        received_ns = time_ns()
        self.version += 1
        self.authority = object_field(feedback, 'command_authority').get('owned_by_this_client') is True
        health = object_field(feedback, 'server_health')
        diagnostic = object_field(health, 'representative_diagnostic')
        self.server_fault = (
            (diagnostic.get('title') or 'Motion Server Fault')
            if health.get('diagnostic_level') == 'fault' else None
        )
        self.clear_feedback()
        self.server_initialized = health.get('initialized') is True
        self.server_runtime = health.get('runtime_state')
        self.server_warning = health.get('diagnostic_level') == 'alarm'
        if feedback.get('process_data_valid') is not True or not self.server_initialized:
            return
        self.process_data_valid = True
        self.feedback_received_ns = received_ns
        arrays = [sequence_field(feedback, name) for name in
                  ('actual_positions', 'actual_velocities', 'statuswords')]
        self.bus_statuswords = tuple(arrays[2])
        mode_displays = sequence_field(feedback, 'mode_displays')
        idle = sequence_field(feedback, 'motion_idle')
        if len(idle) != len(self.bus_statuswords):
            idle = ()
        by_side = {}
        for side, mapping in self.axis_mapping.items():
            axes = {}
            for name, index in mapping.items():
                if all(index < len(values) for values in arrays):
                    position, velocity, statusword = (values[index] for values in arrays)
                    if (finite_number(position) and finite_number(velocity)
                            and type(statusword) is int and 0 <= statusword <= 0xFFFF):
                        displayed = mode_displays[index] if index < len(mode_displays) else None
                        ready = idle[index] if idle else None
                        axes[name] = AxisState(position, velocity, statusword,
                                               mode_display=displayed if type(displayed) is int else None,
                                               motion_idle=ready if type(ready) is bool else None)
            by_side[side] = MappingProxyType(axes)
        self.axis_feedback = MappingProxyType(by_side)
        self.loaders = MappingProxyType({
            target: self.read_loader(feedback, mapping)
            for target, mapping in self.loader_mappings.items()
        })

    @staticmethod
    def read_loader(feedback, mapping):
        devices = sequence_field(object_field(feedback, 'io'), 'devices')
        station = next((device for device in devices
                        if isinstance(device, dict) and device.get('id') == mapping.io), {})
        modules = {module.get('slot'): module for module in sequence_field(station, 'modules')
                   if isinstance(module, dict) and type(module.get('slot')) is int}
        inputs = sequence_field(object_field(modules.get(mapping.input_slot, {}), 'inputs'), 'digital')
        outputs = sequence_field(object_field(modules.get(mapping.output_slot, {}), 'outputs'), 'digital')
        try:
            values = (inputs[mapping.initial_sensor], inputs[mapping.opposite_sensor],
                      outputs[mapping.initial_output], outputs[mapping.opposite_output])
        except IndexError:
            return None
        if all(type(value) is bool for value in values):
            return LoaderState(*values)
        return None

    def axis_states(self, names, mode):
        return {(side, name): self.axis_feedback[side].get(name)
                for side in SIDES[mode] for name in names}

    def mapped_fault_axes(self, fault_indices):
        return tuple(AxisTarget(side, name, index)
                     for side, mapping in self.axis_mapping.items()
                     for name, index in mapping.items() if index in fault_indices)

    def drive_fault_indices(self):
        return {index for index, word in enumerate(self.bus_statuswords)
                if type(word) is int and 0 <= word <= 0xFFFF and word & 0x0008}

    def stopped_warning_axes(self):
        return tuple(AxisTarget(side, name, index)
                     for side, mapping in self.axis_mapping.items()
                     for name, index in mapping.items()
                     if (axis := self.axis_feedback[side].get(name)) is not None
                     and axis.warning and not axis.moving and not axis.fault)

    async def read_drive_fault_indices(self):
        if not self.server_fault:
            return self.drive_fault_indices()
        async with asyncio.timeout(self.command_timeout):
            report = await self.motion.request('system/server/status')
        statuses = object_field(report, 'diagnostic_status').get('statuses')
        if not isinstance(statuses, list):
            raise RuntimeError('Motion Server 축 Fault 진단을 확인할 수 없습니다.')
        latched = set()
        for entry in statuses:
            if not isinstance(entry, dict):
                continue
            definition = object_field(entry, 'definition')
            source = object_field(entry, 'source')
            index = source.get('index')
            if (definition.get('code') == 'AXIS_DRIVE_FAULT' and definition.get('level') == 'fault'
                    and source.get('type') == 'axis' and type(index) is int):
                latched.add(index)
        return self.drive_fault_indices() | latched

    def setup_devices(self):
        devices = []
        for name in AXES:
            row = {'name': name, 'kind': 'axis'}
            for side in SIDES['Sync']:
                index = self.axis_mapping[side].get(name)
                axis = self.axis_feedback[side].get(name)
                row[side] = {
                    'mapping': {'axis_index': index} if index is not None else None,
                    'feedback_valid': axis is not None,
                    'stopped': not axis.moving if axis is not None else None,
                    'motion_idle': axis.motion_idle if axis is not None else None,
                    'fault': '축 Fault' if axis and axis.fault else None,
                }
            devices.append(row)
        for name in self.loader_names:
            row = {'name': name, 'kind': 'loader'}
            for side in SIDES['Sync']:
                target = (side, name)
                mapping, loader = self.loader_mappings.get(target), self.loaders.get(target)
                row[side] = {
                    'mapping': asdict(mapping) if mapping else None,
                    'feedback_valid': loader is not None,
                    'stopped': loader.stopped if loader else None,
                    'endpoint': loader.endpoint if loader else None,
                    'fault': '센서 또는 밸브 출력 동시 ON' if loader and loader.conflicting else None,
                }
            devices.append(row)
        return devices

    def mapping_issues(self, names, mode, loader_targets=()):
        return [f'{target_label(side, name)} 매핑 누락'
                for side in SIDES[mode] for name in names if name not in self.axis_mapping[side]] + [
            f'{target_label(*target)} 매핑 누락'
            for target in loader_targets if target not in self.loader_mappings
        ]

    def feedback_issues(self, names, mode, loader_targets=()):
        if not self.process_data_valid:
            return ['Motion Server 프로세스 데이터 무효']
        missing = [
            target_label(side, name) for (side, name), axis in self.axis_states(names, mode).items()
            if axis is None and name in self.axis_mapping[side]
        ]
        missing.extend(target_label(*target) for target in loader_targets
                       if target in self.loader_mappings and self.loaders.get(target) is None)
        return [f'{name} 필수 피드백 누락 또는 무효' for name in missing]

    def loader_outputs_off(self, target):
        loader = self.loaders.get(target)
        return loader is not None and loader.outputs_off

    @property
    def restart_recovery_needed(self):
        return not self.process_data_valid and self.server_runtime in RESTART_RECOVERY_STATES

    def restart_recovery_issues(self, bus):
        if not (self.restart_recovery_needed and bus.get('connected') is False
                and bus.get('runtime_state') in RESTART_RECOVERY_STATES):
            return ['버스 단절 또는 초기화 실패 상태가 확인되지 않습니다. 현재 상태에서 다시 선택하세요.']
        return []

    def restart_issues(self, bus=None, *, servo_off=False, allow_drive_fault=False):
        if not self.process_data_valid:
            return ['유효한 버스 피드백이 필요합니다.']
        words = self.bus_statuswords
        if bus is not None:
            words = sequence_field(bus, 'statuswords')
            if (bus.get('connected') is not True or bus.get('wkc_ok') is not True
                    or bus.get('axis_count') != len(words) or len(words) != len(self.bus_statuswords)):
                return ['정상 EtherCAT 버스와 전체 축 피드백을 확인하세요.']
        if not words or any(type(word) is not int or not 0 <= word <= 0xFFFF for word in words):
            return ['전체 버스 축의 유효한 Statusword가 필요합니다.']
        issues = []
        for index, word in enumerate(words):
            axis = AxisState(0, 0, word)
            if axis.moving:
                issues.append(f'Axis Index {index} 정지 미확인')
            if servo_off and axis.enabled:
                issues.append(f'Axis Index {index} Servo On')
            if not allow_drive_fault and axis.fault:
                issues.append(f'Axis Index {index} Fault')
        for target in self.loader_mappings:
            loader = self.loaders.get(target)
            if loader is None:
                issues.append(f'{target_label(*target)} I/O 피드백 미확인')
            elif not loader.outputs_off:
                issues.append(f'{target_label(*target)} 밸브 출력 OFF 필요')
        return issues

    async def command_loader(self, direction=None, *, target=None):
        target = ('virtual', self.default_loader) if target is None else target
        mapping = self.loader_mappings[target]
        # Write the inactive coil first when handing off direction.
        outputs = [('initial', mapping.initial_output), ('opposite', mapping.opposite_output)]
        outputs.sort(key=lambda output: output[0] == direction)
        await self.request_targets('system/io/output_write', {mapping.io: target_label(*target)},
                                   io=mapping.io, writes=[
            {'slot': mapping.output_slot, 'kind': 'digital', 'channel': channel,
             'value': name == direction}
            for name, channel in outputs
        ])

    def disconnect(self):
        self.version += 1
        self.clear_feedback()
        self.authority = False
        self.server_fault = None

    async def stop_physical_axis(self, name):
        target = AxisTarget('physical', name, self.axis_mapping['physical'][name])
        await self.command_axis_group('stop', (target,))

    async def stop(self, names, jog_axis=None, *, target_mode='DT',
                   jog_timeout=JOG_STOP_RESPONSE_TIMEOUT_SECONDS):
        names = tuple(names)
        if jog_axis is None:
            await self.axis_group('stop', names, target_mode=target_mode)
            return
        remaining = tuple(name for name in names if name != jog_axis)

        async def stop_jog():
            targets = self.axis_targets((jog_axis,), target_mode)
            results = await asyncio.gather(*(
                self.request_targets('system/axis/jog_stop', {target.index: target_label(target.side, target.name)},
                                     axis=target.index, timeout=jog_timeout)
                for target in targets
            ), return_exceptions=True)
            for result in results:
                if isinstance(result, Exception):
                    await self.axis_group('stop', (jog_axis,), target_mode=target_mode)
                    raise result

        operations = [stop_jog()]
        if remaining:
            operations.append(self.axis_group('stop', remaining, target_mode=target_mode))
        results = await asyncio.gather(*operations, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                raise result

    def axis_targets(self, names, mode):
        return tuple(AxisTarget(side, name, self.axis_mapping[side][name])
                     for side in SIDES[mode] for name in names)

    async def request_targets(self, command, labels, *, timeout=None, **fields):
        try:
            async with asyncio.timeout(self.command_timeout if timeout is None else timeout):
                return await self.motion.request(command, **fields)
        except MotionRejected as error:
            details = error.details
            if error.code == 'PARTIAL_FAILURE' and isinstance(details, dict):
                def describe(target):
                    if isinstance(target, dict):
                        io = target['io']
                        return f'{labels.get(io, io)} (slot {target["slot"]}, channel {target.get("channel", "–")})'
                    return labels.get(target, str(target))

                succeeded = [describe(item) for item in details.get('succeeded', [])]
                failed = [
                    f'{describe(item["target"])} ({item["failure"]["message"]})'
                    for item in details.get('failed', [])
                ]
                if succeeded and failed:
                    raise MotionRejected(f'일부 접수 · {", ".join(succeeded)} / 거절 · {", ".join(failed)}') from error
            raise MotionRejected(f'{", ".join(labels.values())}: {error}') from error
        except (TimeoutError, ConnectionError, ValueError) as error:
            reason = str(error) or '응답 제한 시간 초과'
            raise RuntimeError(f'{", ".join(labels.values())} 지령 접수 여부 미확인 ({reason})') from error

    async def axis_command(self, command, target, **fields):
        return await self.request_targets(
            f'system/axis/{command}', {target.index: target_label(target.side, target.name)},
            axis=target.index, **fields,
        )

    async def axis_group(self, command, names, *, target_mode, **fields):
        targets = self.axis_targets(names, target_mode)
        return await self.command_axis_group(command, targets, **fields)

    async def command_axis_group(self, command, targets, **fields):
        labels = {target.index: target_label(target.side, target.name) for target in targets}
        return await self.request_targets(f'system/axes/{command}', labels, axes=list(labels), **fields)

    async def set_modes(self, targets, mode):
        for target in targets:
            await self.axis_command('mode', target, mode=mode)

    async def read_position_limits(self, mode):
        async with asyncio.timeout(self.command_timeout):
            status = await self.motion.request('system/axes/status')
        values = sequence_field(status, 'software_position_limits')
        limits = {name: [] for name in AXES}
        for target in self.axis_targets(AXES, mode):
            start = target.index * 2
            bounds = values[start:start + 2]
            if len(bounds) != 2 or not all(map(finite_number, bounds)) or bounds[0] >= bounds[1]:
                raise RuntimeError(f'{target_label(target.side, target.name)} S/W Limit 미확인')
            limits[target.name].append((SIDE_LABELS[target.side], *bounds))
        return limits

    async def read_pv_limits(self, names, target_mode):
        async with asyncio.timeout(self.command_timeout):
            status = await self.motion.request('system/axes/status')
        axis_metadata = sequence_field(status, 'axis_metadata')
        for target in self.axis_targets(names, target_mode):
            metadata = axis_metadata[target.index] if target.index < len(axis_metadata) else None
            if (not isinstance(metadata, dict) or not metadata.get('pv_allowed')
                    or metadata.get('velocity_unit') != 'mm/s'):
                raise RuntimeError(f'{target_label(target.side, target.name)} PV 지원 또는 속도 단위 미확인')

        side = 'physical' if target_mode == 'Sync' else 'virtual'
        limits = {}
        for name in names:
            try:
                index = self.axis_mapping[side][name]
                metadata = axis_metadata[index]
                lower, upper = status['software_position_limits'][index * 2:index * 2 + 2]
                if not all(map(finite_number, (lower, upper))):
                    raise ValueError
                if side == 'physical':
                    # Motion Server status can omit profile settings on real drives in PV.
                    scale = metadata.get('deceleration_scale')
                    if metadata.get('user_position_unit') != 0x0100 or not finite_number(scale) or scale <= 0:
                        raise ValueError
                    reply = await self.axis_command('param_read', AxisTarget(side, name, index),
                                                    index=0x6084, subindex=0, data_type='uint32')
                    value = reply.get('value')
                    if type(value) is not int or not 0 < value < 2**32:
                        raise ValueError
                    deceleration = value * (max(scale, 1e-12) / 0.001)
                    # Sync sends one distance-limited setpoint to both drives. Each drive keeps its own speed limit.
                    max_velocity = math.inf
                else:
                    max_velocity = status['motion_limits'][index * 4]
                    deceleration = status['profile_settings'][index * 4 + 2]
                    configured_lower, configured_upper = self.pv_bounds.get(name, (lower, upper))
                    lower, upper = max(lower, configured_lower), min(upper, configured_upper)
                    if not finite_number(max_velocity) or max_velocity <= 0:
                        raise ValueError
                if lower >= upper or not finite_number(deceleration) or deceleration <= 0:
                    raise ValueError
            except (TypeError, ValueError, KeyError, IndexError, MotionRejected, RuntimeError) as exc:
                reason = f' ({exc})' if isinstance(exc, (MotionRejected, RuntimeError)) else ''
                raise RuntimeError(f'{target_label(side, name)} PV 위치 한계 또는 감속값 미확인{reason}') from exc
            limits[name] = AxisLimits(lower, upper, max_velocity, deceleration)
        return limits


def object_field(parent, key):
    value = parent.get(key)
    return value if isinstance(value, dict) else {}


def sequence_field(parent, key):
    value = parent.get(key)
    return value if isinstance(value, (list, tuple)) else ()
