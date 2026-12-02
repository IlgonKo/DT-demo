import math
import struct
from dataclasses import dataclass, field

from orchestrator.devices.device_manager import AXES, AxisTarget, finite_number, target_label
from orchestrator.interfaces.motion_server.client import MotionRejected


PAIRING_OBJECTS = (
    ('positive_velocity_limit', 0x607F, 0, 'uint32', 'velocity', '정방향 최고속도'),
    ('negative_velocity_limit', 0x2183, 0x0C, 'float32', 'native_velocity', '역방향 최고속도'),
    ('profile_acceleration', 0x6083, 0, 'uint32', 'acceleration', 'PP 가속도'),
    ('profile_deceleration', 0x6084, 0, 'uint32', 'deceleration', 'PP 감속도'),
    ('negative_limit', 0x607D, 1, 'int32', 'position', 'S/W 하한'),
    ('positive_limit', 0x607D, 2, 'int32', 'position', 'S/W 상한'),
    ('jog_low_velocity', 0x2186, 2, 'float32', 'native_velocity', 'Jog Low 속도'),
    ('jog_high_velocity', 0x2186, 5, 'float32', 'native_velocity', 'Jog High 속도'),
)
VELOCITY_FIELDS = ('positive_velocity_limit', 'negative_velocity_limit')
PROFILE_FIELDS = ('profile_acceleration', 'profile_deceleration')
POSITION_FIELDS = ('negative_limit', 'positive_limit')
UINT32_MAX = (1 << 32) - 1
# Convert drive user units to the millimetres or degrees used by the Motion Server API.
DRIVE_UNITS_PER_API_UNIT = {0x0100: 0.001, 0x1000: math.pi / 180, 0x4100: 1.0, 0xB400: 1 / 360}
ALIGNMENT_TOLERANCE_MM = 0.02


@dataclass
class ParameterReadback:
    values: dict = field(default_factory=dict)
    units: dict = field(default_factory=dict)
    scales: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)


def encode_parameter(value, scale, data_type):
    raw = value / scale
    if data_type == 'float32':
        try:
            encoded = struct.unpack('<f', struct.pack('<f', raw))[0]
        except OverflowError as error:
            raise ValueError('대상 축 값 범위 초과') from error
        tolerance = 1e-7
    else:
        if not math.isfinite(raw):
            raise ValueError('대상 축 값 범위 초과')
        encoded = round(raw)
        lower, upper = (0, UINT32_MAX) if data_type == 'uint32' else (-(1 << 31), (1 << 31) - 1)
        if not lower <= encoded <= upper:
            raise ValueError('대상 축 값 범위 초과')
        tolerance = 1e-12
    if not math.isfinite(encoded) or not math.isclose(encoded * scale, value, rel_tol=tolerance):
        raise ValueError('대상 축의 해상도로 값을 표현할 수 없습니다.')
    return encoded


def unsigned_command_value(raw, scale):
    # The Motion Server truncates converted CiA 402 motion counts to integers.
    return math.nextafter(math.nextafter(raw * scale, math.inf), math.inf) if raw else 0.0


class DeviceSetupOperations:
    def __init__(self, devices, wait_feedback):
        self.devices = devices
        self.wait_feedback = wait_feedback
        self.reference_loader = None

    def issues(self, name, side=None, *, alignment=False):
        axes = AXES if alignment else (name,)
        sides = (side,) if side else ('physical', 'virtual')
        targets = [(target_side, target_name) for target_side in sides for target_name in axes]
        loaders = self.devices.loader_targets('Sync') if alignment else ()
        issues = [f'{target_label(*target)} 매핑 누락' for target in targets
                  if target[1] not in self.devices.axis_mapping[target[0]]]
        issues.extend(f'{target_label(*target)} 매핑 누락' for target in loaders
                      if target not in self.devices.loader_mappings)
        if issues:
            return issues
        if not self.devices.process_data_valid:
            return ['유효한 장치 피드백이 필요합니다.']
        for target_side, target_name in targets:
            axis = self.devices.axis_feedback[target_side].get(target_name)
            if axis is None or axis.moving or axis.fault:
                issues.append(f'{target_label(target_side, target_name)} 피드백·정지·Fault 상태를 확인하세요.')
        for target in loaders:
            loader = self.devices.loaders.get(target)
            if not loader or loader.conflicting or not self.devices.loader_mappings[target].endpoint_hold_verified:
                issues.append(f'{target_label(*target)} 피드백 또는 끝단 유지 조건 미확인')
            elif target[0] == 'physical' and not loader.stopped:
                issues.append(f'{target_label(*target)} 정지 미확인')
        return issues

    def target(self, name, side):
        return AxisTarget(side, name, self.devices.axis_mapping[side][name])

    def require_ready_targets(self, name, side=None, *, alignment=False):
        if not self.devices.motion.connected or not self.devices.authority:
            raise RuntimeError('Motion Server 연결과 제어권이 필요합니다.')
        if self.devices.server_fault:
            raise RuntimeError(self.devices.server_fault)
        issues = self.issues(name, side, alignment=alignment)
        if issues:
            raise RuntimeError(', '.join(issues))

    async def read_parameter(self, target, index, subindex, data_type):
        reply = await self.devices.axis_command(
            'param_read', target, index=index, subindex=subindex, data_type=data_type)
        value = reply.get('value')
        if not finite_number(value) or (data_type != 'float32' and type(value) is not int):
            raise ValueError('유효한 읽기 값이 없습니다.')
        return value

    async def parameters(self, target):
        result = ParameterReadback()
        label = target_label(target.side, target.name)
        try:
            status = await self.devices.axis_command('status', target)
        except (MotionRejected, RuntimeError, ValueError) as error:
            result.issues.append(f'{label} 단위 정보 조회 실패: {error}')
            return result
        metadata = status.get('axis_metadata') or {}
        factor = DRIVE_UNITS_PER_API_UNIT.get(metadata.get('user_position_unit'))
        for key, index, subindex, data_type, kind, field_label in PAIRING_OBJECTS:
            api_kind = 'velocity' if kind == 'native_velocity' else kind
            unit = metadata.get(f'{api_kind}_unit')
            scale = 1.0 if kind == 'native_velocity' else metadata.get(f'{kind}_scale')
            if factor is None or not isinstance(unit, str) or not unit or not finite_number(scale) or scale <= 0:
                result.issues.append(f'{label} {field_label} 단위 확인 실패')
                continue
            scale = max(scale, 1e-12) / factor
            try:
                raw = await self.read_parameter(target, index, subindex, data_type)
                value = raw * scale
                if not math.isfinite(value):
                    raise ValueError('환산한 값이 유효하지 않습니다.')
            except (MotionRejected, RuntimeError, ValueError) as error:
                result.issues.append(f'{label} {field_label} 읽기 실패 (0x{index:04X}:{subindex:02X}): {error}')
                continue
            result.values[key] = value
            result.units[key] = unit
            result.scales[key] = scale
        return result

    async def parameter_comparison(self, name, source_side):
        target_side = 'virtual' if source_side == 'physical' else 'physical'
        source, target = self.target(name, source_side), self.target(name, target_side)
        original, current = await self.parameters(source), await self.parameters(target)
        issues = original.issues + current.issues
        label = target_label(target_side, name)
        for key, _, _, data_type, _, field_label in PAIRING_OBJECTS:
            if key not in original.values or key not in current.values:
                continue
            if original.units[key] != current.units[key]:
                issues.append(f'{label} {field_label}: 원본과 대상의 단위가 다릅니다.')
                continue
            try:
                encode_parameter(original.values[key], current.scales[key], data_type)
            except ValueError as error:
                issues.append(f'{label} {field_label}: {error}')
        lower, upper = (original.values.get(key) for key in POSITION_FIELDS)
        if lower is not None and upper is not None and lower > upper:
            issues.append(f'{target_label(source_side, name)} S/W 하한이 상한보다 높습니다.')
        reverse_speed = original.values.get('negative_velocity_limit')
        if reverse_speed is not None and reverse_speed > 0:
            issues.append(f'{target_label(source_side, name)} 역방향 최고속도가 양수입니다.')
        for key, field_label in (('jog_low_velocity', 'Jog Low 속도'), ('jog_high_velocity', 'Jog High 속도')):
            if original.values.get(key, 0) < 0:
                issues.append(f'{target_label(source_side, name)} {field_label}가 음수입니다.')
        return {'axis': name, 'source_side': source_side, 'source': original.values, 'target': current.values,
                'source_units': original.units, 'target_units': current.units, 'target_scales': current.scales,
                'issues': issues}

    async def apply_parameters(self, comparison):
        name, side = comparison['axis'], comparison['source_side']
        current = await self.parameter_comparison(name, side)
        if current['issues']:
            raise ValueError(' · '.join(current['issues']))
        if current != comparison:
            raise ValueError('파라미터 값이 바뀌었습니다. 다시 비교한 뒤 적용하세요.')
        self.require_ready_targets(name)
        wanted, previous = current['source'], current['target']
        scales = current['target_scales']
        target = self.target(name, 'virtual' if side == 'physical' else 'physical')
        encoded = {key: encode_parameter(wanted[key], scales[key], data_type)
                   for key, _, _, data_type, _, _ in PAIRING_OBJECTS}
        changed = {key for key, raw in encoded.items() if raw * scales[key] != previous[key]}

        writes = []
        if changed.intersection(VELOCITY_FIELDS):
            limits = {
                'positive_velocity_limit': unsigned_command_value(
                    encoded['positive_velocity_limit'], scales['positive_velocity_limit']),
                'negative_velocity_limit': encoded['negative_velocity_limit'] * 1000 * scales['positive_velocity_limit'],
            }
            # The grouped Motion Server API rewrites these limits. Carry forward the target's live values.
            for key, index, scale in (('max_acceleration', 0x60C5, scales['profile_acceleration']),
                                      ('max_deceleration', 0x60C6, scales['profile_deceleration'])):
                try:
                    value = await self.read_parameter(target, index, 0, 'uint32')
                except (MotionRejected, RuntimeError, ValueError) as error:
                    raise ValueError(f'{target_label(target.side, name)} 기존 가감속 한계 확인 실패: {error}') from error
                limits[key] = unsigned_command_value(value, scale)
            writes.append(('motion_limits', limits))
        if changed.intersection(PROFILE_FIELDS):
            writes.append(('profile', {key: unsigned_command_value(encoded[key], scales[key])
                                       for key in PROFILE_FIELDS}))
        if changed.intersection(POSITION_FIELDS):
            writes.append(('software_position_limits', {key: encoded[key] * scales[key] for key in POSITION_FIELDS}))
        for key, index, subindex, data_type, _, _ in PAIRING_OBJECTS:
            if key in changed and index == 0x2186:
                writes.append(('param_write', dict(index=index, subindex=subindex, data_type=data_type,
                                                   value=encoded[key])))
        for command, fields in writes:
            self.require_ready_targets(name)
            await self.devices.axis_command(command, target, **fields)
        verified = await self.parameters(target)
        if verified.issues:
            raise RuntimeError(' · '.join(verified.issues))
        mismatches = [field_label for key, _, _, _, _, field_label in PAIRING_OBJECTS
                      if verified.units[key] != current['target_units'][key] or verified.scales[key] != scales[key]
                      or verified.values[key] != encoded[key] * scales[key]]
        if mismatches:
            raise RuntimeError(f'{target_label(target.side, name)} 적용 후 읽기 불일치: {", ".join(mismatches)}')
        return current | {'target': verified.values}

    async def save_parameters(self, name, side):
        self.require_ready_targets(name, side)
        reply = await self.devices.axis_command('param_save', self.target(name, side),
                                                timeout=max(12, self.devices.command_timeout))
        saved = reply.get('result')
        if not isinstance(saved, dict) or saved.get('status') != 0 or saved.get('return_code') != 0:
            raise RuntimeError(f'{target_label(side, name)} Parameter Save 완료 미확인: {saved}')
        return reply

    async def pdo_mapping(self, target):
        async def read(index, subindex, bits):
            reply = await self.devices.axis_command(
                'param_read', target, index=index, subindex=subindex, data_type=f'uint{bits}')
            value = reply.get('value')
            if type(value) is not int or not 0 <= value < 1 << bits:
                raise RuntimeError(f'PDO 읽기 실패: 0x{index:04X}:{subindex:02X}')
            return value

        result = {}
        for direction, assignment in (('RxPDO', 0x1C12), ('TxPDO', 0x1C13)):
            count = await read(assignment, 0, 8)
            if count > 16:
                raise ValueError(f'{direction} Assignment 개수가 지원 범위를 초과합니다.')
            entries = result[direction] = []
            for subindex in range(1, count + 1):
                pdo = await read(assignment, subindex, 16)
                size = await read(pdo, 0, 8)
                if size > 64:
                    raise ValueError(f'{direction} Mapping 항목 수가 지원 범위를 초과합니다.')
                words = [await read(pdo, item, 32) for item in range(1, size + 1)]
                entries.append({'assignment': f'0x{pdo:04X}', 'bits': sum(word & 0xFF for word in words),
                                'mapping': [f'0x{word >> 16:04X}:{(word >> 8) & 0xFF:02X} ({word & 0xFF} bit)'
                                            for word in words]})
        return result

    async def compare_pdo(self, name, side):
        target_side = 'virtual' if side == 'physical' else 'physical'
        return {'axis': name, 'source_side': side,
                'source': await self.pdo_mapping(self.target(name, side)),
                'target': await self.pdo_mapping(self.target(name, target_side))}

    async def align(self, progress, *, servo_off_after=False):
        self.require_ready_targets(None, alignment=True)
        targets = self.devices.axis_targets(AXES, 'DT')
        positions = {target.name: self.devices.axis_feedback['physical'][target.name].position
                     for target in targets}
        for target in targets:
            limits = await self.devices.axis_command('status', target)
            limits = limits.get('software_position_limits')
            if (not isinstance(limits, list) or len(limits) != 2 or not all(map(finite_number, limits))
                    or not limits[0] <= positions[target.name] <= limits[1]):
                raise ValueError(f'{target.name} 실제 위치가 가상 축 S/W Limit 범위에 있는지 확인하세요.')

        self.require_ready_targets(None, alignment=True)
        directions = {}
        for name in self.devices.loader_names:
            reference = ('physical', name)
            loader = self.devices.loaders[reference]
            if loader.endpoint:
                directions[name] = loader.endpoint
                continue
            self.reference_loader = reference
            progress(f'실제 {name} Unload 복귀')
            await self.devices.command_loader('initial', target=reference)
            await self.wait_feedback((), lambda _: (
                (sample := self.devices.loaders.get(reference)) is not None
                and sample.at_commanded_endpoint('initial')))
            self.reference_loader = None
            directions[name] = 'initial'

        moving_targets = tuple(target for target in targets
                               if abs(self.devices.axis_feedback['virtual'][target.name].position
                                      - positions[target.name]) > ALIGNMENT_TOLERANCE_MM)
        names = tuple(target.name for target in moving_targets)
        if moving_targets:
            progress('가상 축 Servo On 및 PP 정렬')
            await self.devices.command_axis_group('enable', moving_targets)
            await self.wait_feedback(names, lambda states: all(axis.enabled for axis in states.values()))
            await self.devices.set_modes(moving_targets, 'pp')
            await self.devices.command_axis_group('move_abs', moving_targets,
                                                  positions=[positions[name] for name in names], profile_velocity=5.0)
            await self.wait_feedback(names, lambda states: all(
                not axis.moving and abs(axis.position - positions[name]) <= ALIGNMENT_TOLERANCE_MM
                for (_, name), axis in states.items()))

        for name, direction in directions.items():
            virtual = ('virtual', name)
            if self.devices.loaders[virtual].endpoint != direction:
                progress(f'가상 {name} 끝단 정렬')
                await self.devices.command_loader(direction, target=virtual)
                await self.wait_feedback((), lambda _: (
                    (sample := self.devices.loaders.get(virtual)) is not None
                    and sample.at_commanded_endpoint(direction)))
        await self.wait_feedback(AXES, lambda states: all(
            not axis.moving and abs(axis.position - positions[name]) <= ALIGNMENT_TOLERANCE_MM
            for (_, name), axis in states.items()) and all(
                (sample := self.devices.loaders.get((side, name))) is not None
                and sample.endpoint == direction
                and (sample.outputs_off or sample.at_commanded_endpoint(direction))
                for name, direction in directions.items() for side in ('virtual', 'physical')),
            target_mode='Sync')
        if servo_off_after:
            enabled_targets = tuple(target for target in targets
                                    if self.devices.axis_feedback['virtual'][target.name].enabled)
            if enabled_targets:
                progress('가상 축 Servo Off 확인')
                await self.devices.command_axis_group('disable', enabled_targets)
                await self.wait_feedback(AXES, lambda states: all(
                    not axis.enabled and not axis.moving for axis in states.values()))
        return {'axis_positions': positions, 'loader_endpoints': directions}
