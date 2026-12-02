import math

from orchestrator.devices.device_manager import AXES, AxisTarget, finite_number, target_label


PAIRING_OBJECTS = (
    ('profile_velocity', 0x6081, 0, 'uint32', 'velocity'),
    ('profile_acceleration', 0x6083, 0, 'uint32', 'acceleration'),
    ('profile_deceleration', 0x6084, 0, 'uint32', 'deceleration'),
    ('negative_limit', 0x607D, 1, 'int32', 'position'),
    ('positive_limit', 0x607D, 2, 'int32', 'position'),
)
PAIRING_FIELDS = tuple(field[0] for field in PAIRING_OBJECTS)
# Convert drive user units to the millimetres or degrees used by the Motion Server API.
DRIVE_UNITS_PER_API_UNIT = {0x0100: 0.001, 0x1000: math.pi / 180, 0x4100: 1.0, 0xB400: 1 / 360}
ALIGNMENT_TOLERANCE_MM = 0.02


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

    async def parameters(self, target):
        status = await self.devices.axis_command('status', target)
        metadata = status.get('axis_metadata') or {}
        factor = DRIVE_UNITS_PER_API_UNIT.get(metadata.get('user_position_unit'))
        values, units = {}, []
        label = target_label(target.side, target.name)
        for field, index, subindex, data_type, kind in PAIRING_OBJECTS:
            unit = metadata.get(f'{kind}_unit')
            scale = metadata.get(f'{kind}_scale')
            if factor is None or not isinstance(unit, str) or not unit or not finite_number(scale) or scale <= 0:
                raise RuntimeError(f'{label} {field} 단위 확인 실패')
            # Status can contain cached PP settings that differ from the drive's current values.
            reply = await self.devices.axis_command(
                'param_read', target, index=index, subindex=subindex, data_type=data_type)
            value = reply.get('value')
            if type(value) is not int:
                raise RuntimeError(f'{label} 설정값 읽기 실패 (0x{index:04X}:{subindex:02X})')
            values[field] = value * (max(scale, 1e-12) / factor)
            units.append(unit)
        return values, units, status.get('motion_mode')

    async def parameter_comparison(self, name, source_side):
        target_side = 'virtual' if source_side == 'physical' else 'physical'
        source, target = self.target(name, source_side), self.target(name, target_side)
        source_values, units, _ = await self.parameters(source)
        target_values, target_units, mode = await self.parameters(target)
        if units != target_units:
            raise RuntimeError('실제·가상 축의 파라미터 단위가 일치하지 않습니다.')
        return {'axis': name, 'source_side': source_side, 'source': source_values, 'target': target_values,
                'units': dict(zip(PAIRING_FIELDS, units)), 'target_mode': mode}

    async def apply_parameters(self, comparison):
        name, side = comparison['axis'], comparison['source_side']
        current = await self.parameter_comparison(name, side)
        if current != comparison:
            raise ValueError('파라미터 값이 바뀌었습니다. 다시 비교한 뒤 적용하세요.')
        self.require_ready_targets(name)
        wanted, previous = current['source'], current['target']
        target = self.target(name, 'virtual' if side == 'physical' else 'physical')
        profile = {key: wanted[key] for key in PAIRING_FIELDS[:3]}
        limits = {key: wanted[key] for key in PAIRING_FIELDS[3:]}
        if (min(profile.values()) < 0 or limits['negative_limit'] > limits['positive_limit']):
            raise ValueError('원본 프로파일 또는 S/W Limit 값이 유효하지 않습니다.')
        profile_changed = any(previous[key] != value for key, value in profile.items())
        if profile_changed and current['target_mode'] == 'pv':
            raise ValueError('대상 축 PV 모드에서는 PP 프로파일 속도를 적용할 수 없습니다.')
        if profile_changed:
            await self.devices.axis_command('profile', target, **profile)
        if any(previous[key] != value for key, value in limits.items()):
            self.require_ready_targets(name)
            await self.devices.axis_command('software_position_limits', target, **limits)
        verified, _, _ = await self.parameters(target)
        if any(not math.isclose(verified[key], value, rel_tol=1e-9, abs_tol=1e-6)
               for key, value in wanted.items()):
            raise RuntimeError('대상 파라미터 읽기 결과가 원본 값과 일치하지 않습니다.')
        return current | {'target': verified}

    async def save_parameters(self, name, side):
        self.require_ready_targets(name, side)
        return await self.devices.axis_command('param_save', self.target(name, side))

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
