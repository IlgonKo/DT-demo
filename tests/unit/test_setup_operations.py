import asyncio
import struct
import unittest
from unittest.mock import AsyncMock, Mock

from orchestrator.core.system_controller import CommandRejected, SystemController
from orchestrator.devices.device_manager import AXES, DeviceManager, LoaderMapping


class DeviceSetupTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.devices = DeviceManager(
            dict(zip(AXES, range(3))), physical_mapping=dict(zip(AXES, range(3, 6))),
            loader_pairs={'Loader1': {
                side: LoaderMapping(io, 1, 2, 0, 1, 0, 1, True)
                for side, io in [('physical', 'real'), ('virtual', 'virtual')]
            }},
        )
        self.devices.motion = Mock(connected=True, request=AsyncMock())
        self.controller = SystemController(self.devices, stop_timeout=0.2)
        self.controller.connect_source('HMI')
        self.controller.connect_source('Pendant')
        self.controller.set_operator('HMI')
        self.feed()

    async def asyncTearDown(self):
        task = self.controller.task
        self.controller.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, *, virtual_x=0, physical_x=10, enabled=False, physical_word=0x23, virtual_x_mode=1, idle=True,
             reference_sensors=(True, False), reference_coils=(False, False), virtual_coils=(False, False)):
        stations = []
        for io, sensors, coils in [('virtual', (True, False), virtual_coils),
                                   ('real', reference_sensors, reference_coils)]:
            stations.append({'id': io, 'modules': [
                {'slot': 1, 'inputs': {'digital': sensors}},
                {'slot': 2, 'outputs': {'digital': coils}},
            ]})
        self.controller.receive_feedback({
            'process_data_valid': True,
            'server_health': {'initialized': True, 'runtime_state': 'normal'},
            'command_authority': {'owned_by_this_client': True},
            'actual_positions': [virtual_x, 0, 0, physical_x, 0, 0],
            'actual_velocities': [0] * 6,
            'statuswords': [0x27 if enabled else 0x23, 0x23, 0x23, physical_word, 0x23, 0x23],
            'mode_displays': [virtual_x_mode, 1, 1, 1, 1, 1],
            'motion_idle': [idle] + [True] * 5,
            'io': {'devices': stations},
        })

    async def wait_for_command(self, command, **fields):
        async with asyncio.timeout(0.2):
            while not any(call.args[0] == command and fields.items() <= call.kwargs.items()
                          for call in self.devices.motion.request.await_args_list):
                await asyncio.sleep(0.001)

    def mock_parameter_devices(self):
        def float32(value):
            return struct.unpack('<f', struct.pack('<f', value))[0]

        records = {
            0: {(0x607F, 0): 200, (0x2183, 12): float32(-0.2),
                (0x6083, 0): 300, (0x6084, 0): 400, (0x607D, 1): -20000, (0x607D, 2): 20000,
                (0x2186, 2): float32(0.010), (0x2186, 5): float32(0.020),
                (0x60C5, 0): 2300, (0x60C6, 0): 2400, (0x6081, 0): 2},
            3: {(0x607F, 0): 4294967295, (0x2183, 12): float32(-0.25),
                (0x6083, 0): 780, (0x6084, 0): 700, (0x607D, 1): -10000, (0x607D, 2): 10000,
                (0x2186, 2): float32(0.0156), (0x2186, 5): float32(0.0312),
                (0x60C5, 0): 5300, (0x60C6, 0): 5400, (0x6081, 0): 5},
        }
        metadata = {
            'user_position_unit': 0x0100,
            'position_unit': 'mm', 'position_scale': 1e-6,
            'velocity_unit': 'mm/s', 'velocity_scale': 0.001,
            'acceleration_unit': 'mm/s^2', 'acceleration_scale': 0.001,
            'deceleration_unit': 'mm/s^2', 'deceleration_scale': 0.001,
        }

        async def request(command, axis, **fields):
            axis_record = records[axis]
            if command == 'system/axis/status':
                return {'motion_mode': 'pv' if axis == 0 else 'pp', 'axis_metadata': metadata}
            if command == 'system/axis/param_read':
                index, subindex = fields['index'], fields['subindex']
                self.assertNotEqual(index, 0x6081)
                data_type = {0x607D: 'int32', 0x2183: 'float32', 0x2186: 'float32'}.get(index, 'uint32')
                self.assertEqual(fields['data_type'], data_type)
                if (index, subindex) not in axis_record:
                    raise RuntimeError('SDO object does not exist')
                return {'value': axis_record[index, subindex]}
            if command == 'system/axis/motion_limits':
                axis_record[0x607F, 0] = int(fields['positive_velocity_limit'] * 0.001 / 0.001)
                axis_record[0x2183, 12] = float32(fields['negative_velocity_limit'] / 1000)
                axis_record[0x60C5, 0] = int(fields['max_acceleration'])
                axis_record[0x60C6, 0] = int(fields['max_deceleration'])
            elif command == 'system/axis/profile':
                self.assertEqual(set(fields), {'profile_acceleration', 'profile_deceleration'})
                axis_record[0x6083, 0] = int(fields['profile_acceleration'] * 0.001 / 0.001)
                axis_record[0x6084, 0] = int(fields['profile_deceleration'] * 0.001 / 0.001)
            elif command == 'system/axis/software_position_limits':
                axis_record[0x607D, 1] = round(fields['negative_limit'] * 1000)
                axis_record[0x607D, 2] = round(fields['positive_limit'] * 1000)
            elif command == 'system/axis/param_write':
                self.assertEqual(fields['index'], 0x2186)
                self.assertEqual(fields['data_type'], 'float32')
                axis_record[fields['index'], fields['subindex']] = float32(fields['value'])
            elif command == 'system/axis/param_save':
                return {'axis': axis, 'result': {'status': 0, 'return_code': 0, 'return_value': 0}}
            else:
                self.fail(f'Unexpected Motion Server command: {command}')
            return {}

        self.devices.motion.request.side_effect = request
        return records

    def comparison_fields(self):
        preview = self.controller.parameter_preview
        return {'comparison_id': preview['comparison_id'], 'revision': sum(preview['revisions'].values())}

    def edited_values(self, side, **edits):
        preview = self.controller.parameter_preview
        column = 'source' if side == preview['source_side'] else 'target'
        return {key: {'value': edits.get(key, value), 'unit': preview[column + '_units'][key]}
                for key, value in preview[column].items()}

    async def test_eight_parameter_sync_preserves_target_pp_speed_and_applies_in_pp_and_pv(self):
        for side, source, target in (('physical', 3, 0), ('virtual', 0, 3)):
            with self.subTest(source=side):
                records = self.mock_parameter_devices()
                source_before, target_before = records[source].copy(), records[target].copy()
                with self.assertRaises(CommandRejected):
                    self.controller.configure_devices('parameter_apply', 'X', side)
                self.controller.configure_devices('parameter_compare', 'X', side)
                await self.controller.task
                preview = self.controller.setup_operation['result']
                self.assertEqual(len(preview['source']), 8)
                self.assertAlmostEqual(preview['source']['jog_low_velocity'], source_before[0x2186, 2] * 1000)
                self.assertEqual(preview['issues'], [])
                self.controller.configure_devices('parameter_apply', 'X', side, **self.comparison_fields())
                await self.controller.task
                self.assertEqual(self.controller.setup_operation['phase'], 'complete', self.controller.setup_operation)
                self.assertEqual(records[source], source_before)
                preserved = {(0x6081, 0), (0x60C5, 0), (0x60C6, 0)}
                for key, value in records[target].items():
                    self.assertEqual(value, target_before[key] if key in preserved else source_before[key])

    async def test_missing_jog_parameter_blocks_copy_and_edit_of_the_incomplete_side(self):
        records = self.mock_parameter_devices()
        del records[0][0x2186, 5]
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        operation = self.controller.setup_operation
        self.assertEqual(operation['phase'], 'failed')
        self.assertIn('가상 X Jog High 속도', operation['result']['issues'][0])
        self.assertEqual(len(operation['result']['target']), 7)
        self.assertEqual(len(self.controller.parameter_preview['target']), 7)
        self.assertEqual(self.controller.state, 'Ready')
        with self.assertRaises(CommandRejected):
            self.controller.configure_devices('parameter_apply', 'X', 'physical', **self.comparison_fields())
        with self.assertRaises(CommandRejected):
            self.controller.configure_devices('parameter_edit', 'X', 'virtual',
                                              parameters=self.edited_values('virtual'), **self.comparison_fields())
        self.assertTrue(all(call.args[0] in {'system/axis/status', 'system/axis/param_read'}
                            for call in self.devices.motion.request.await_args_list))

    async def test_changed_values_after_preview_block_writes(self):
        records = self.mock_parameter_devices()
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        records[3][0x6083, 0] += 1
        self.controller.configure_devices('parameter_apply', 'X', 'physical', **self.comparison_fields())
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertIn('재비교', self.controller.setup_operation['detail'])
        self.assertTrue(all(call.args[0] in {'system/axis/status', 'system/axis/param_read'}
                            for call in self.devices.motion.request.await_args_list))

    async def test_parameter_save_requires_confirmed_device_result(self):
        self.mock_parameter_devices()
        self.controller.configure_devices('parameter_save', 'X', 'virtual')
        await self.controller.task
        self.devices.motion.request.assert_awaited_with('system/axis/param_save', axis=0)
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.devices.motion.request.side_effect = None
        self.devices.motion.request.return_value = {'axis': 0, 'result': {'status': 0, 'return_code': 15}}
        self.controller.configure_devices('parameter_save', 'X', 'virtual')
        await self.controller.task
        self.assertEqual(self.controller.setup_operation['phase'], 'failed')

    async def test_parameter_apply_reports_readback_mismatch(self):
        records = self.mock_parameter_devices()
        request = self.devices.motion.request.side_effect

        async def ignore_jog_high(command, axis, **fields):
            if command == 'system/axis/param_write' and fields.get('subindex') == 5:
                return {}
            return await request(command, axis, **fields)

        self.devices.motion.request.side_effect = ignore_jog_high
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        self.controller.configure_devices('parameter_apply', 'X', 'physical', **self.comparison_fields())
        await self.controller.task
        self.assertNotEqual(records[0][0x2186, 5], records[3][0x2186, 5])
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('적용 후 읽기 불일치: Jog High 속도', self.controller.setup_operation['detail'])

    async def test_pdo_comparison_reads_assignment_and_ordered_mapping(self):
        def read(command, axis, index, subindex, **fields):
            self.assertEqual(command, 'system/axis/param_read')
            values = {(0x1C12, 0): 1, (0x1C12, 1): 0x1600, (0x1C13, 0): 0,
                      (0x1600, 0): 2, (0x1600, 1): 0x60400010, (0x1600, 2): 0x607A0020}
            return {'value': values[index, subindex]}

        self.devices.motion.request.side_effect = read
        self.controller.configure_devices('pdo_compare', 'X')
        await self.controller.task
        result = self.controller.setup_operation['result']
        self.assertEqual(result['physical'], result['virtual'])
        self.assertEqual(result['matches'], {'RxPDO': True, 'TxPDO': True})
        self.assertEqual(result['physical']['RxPDO'], [{
            'assignment': '0x1600', 'bits': 48, 'mapping': ['0x6040:00 (16 bit)', '0x607A:00 (32 bit)'],
        }])

        def reordered(command, axis, index, subindex, **fields):
            if axis == 3 and index == 0x1600 and subindex in (1, 2):
                subindex = 3 - subindex
            return read(command, axis, index, subindex, **fields)

        self.devices.motion.request.side_effect = reordered
        self.controller.configure_devices('pdo_compare', 'X')
        await self.controller.task
        result = self.controller.setup_operation['result']
        self.assertEqual(result['physical']['RxPDO'][0]['bits'], result['virtual']['RxPDO'][0]['bits'])
        self.assertEqual(result['matches'], {'RxPDO': False, 'TxPDO': True})

    async def test_pendant_parameter_apply_requires_preview_for_current_axis_and_direction(self):
        self.controller.change_source('Pendant')
        self.controller.pendant_connected = True
        with self.assertRaisesRegex(CommandRejected, 'L2를 놓고'):
            self.controller.change_pendant(mode='ParameterSync', source='Pendant')
        self.controller.pendant_input_neutral = True
        self.controller.change_pendant(mode='ParameterSync', source='Pendant')
        with self.assertRaisesRegex(CommandRejected, '수동 이동과 Servo On'):
            self.controller.dispatch('enable', 'Pendant')
        with self.assertRaisesRegex(CommandRejected, 'Pendant 모드'):
            self.controller.configure_devices('alignment', source='Pendant')
        with self.assertRaisesRegex(CommandRejected, '먼저 비교'):
            self.controller.configure_devices('parameter_apply', 'X', 'physical', source='Pendant')

        def compare(axis, side):
            return {'axis': axis, 'source_side': side}

        self.controller.setup.parameter_comparison = AsyncMock(side_effect=compare)
        self.controller.setup.apply_parameters = AsyncMock()
        self.controller.configure_devices('parameter_compare', 'X', 'physical', source='Pendant')
        await self.controller.task
        preview = self.controller.snapshot()['device_setup']['parameter_preview']
        self.assertEqual((preview['axis'], preview['source_side']), ('X', 'physical'))
        self.controller.change_pendant(parameter_axis='Y', parameter_side='virtual', source='Pendant')
        self.assertIsNone(self.controller.snapshot()['device_setup']['parameter_preview'])
        with self.assertRaisesRegex(CommandRejected, '먼저 비교'):
            self.controller.configure_devices('parameter_apply', 'Y', 'virtual', source='Pendant')
        self.controller.configure_devices('parameter_compare', 'Y', 'virtual', source='Pendant')
        await self.controller.task
        preview = self.controller.parameter_preview
        self.controller.configure_devices('parameter_apply', 'Y', 'virtual', source='Pendant')
        await self.controller.task
        self.controller.setup.apply_parameters.assert_awaited_once_with(preview)

    async def test_direct_edit_uses_only_the_selected_side_and_refreshes_its_readback(self):
        records = self.mock_parameter_devices()
        self.controller.configure_devices('parameter_compare', 'X', 'virtual')
        await self.controller.task
        virtual = self.edited_values('virtual', jog_low_velocity=11)
        self.devices.motion.request.reset_mock()
        for side, index in (('physical', 3), ('virtual', 0)):
            other_index = 3 if index == 0 else 0
            other_before, selected_before = records[other_index].copy(), records[index].copy()
            values = virtual if side == 'virtual' else self.edited_values(
                side, positive_velocity_limit=400, profile_acceleration=500, negative_limit=-8)
            self.controller.configure_devices('parameter_edit', 'X', side, parameters=values,
                                              **self.comparison_fields())
            await self.controller.task
            self.assertEqual(self.controller.setup_operation['phase'], 'complete', self.controller.setup_operation)
            self.assertEqual(records[other_index], other_before)
            for key in ((0x6081, 0), (0x60C5, 0), (0x60C6, 0)):
                self.assertEqual(records[index][key], selected_before[key])
            self.assertNotIn('system/axis/param_save', [entry.args[0]
                             for entry in self.devices.motion.request.await_args_list])
        preview = self.controller.parameter_preview
        self.assertEqual(preview['revisions'], {'physical': 1, 'virtual': 1})
        self.assertAlmostEqual(preview['source']['jog_low_velocity'], 11, places=5)
        self.assertEqual(preview['target']['profile_acceleration'], 500)

    async def test_direct_edit_rejects_stale_comparison_id_revision_and_changed_drive_value(self):
        records = self.mock_parameter_devices()
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        old = self.comparison_fields()
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        current = self.comparison_fields()
        values = self.edited_values('virtual', profile_acceleration=500)
        for fields in (old, current | {'revision': 1}):
            with self.assertRaisesRegex(CommandRejected, '비교 결과가 바뀌었습니다'):
                self.controller.configure_devices('parameter_edit', 'X', 'virtual', parameters=values, **fields)
        records[0][0x6083, 0] += 1
        self.devices.motion.request.reset_mock()
        self.controller.configure_devices('parameter_edit', 'X', 'virtual', parameters=values, **current)
        await self.controller.task
        self.assertIsNone(self.controller.parameter_preview)
        self.assertIn('재비교', self.controller.setup_operation['detail'])
        self.assertTrue(all(entry.args[0] in {'system/axis/status', 'system/axis/param_read'}
                            for entry in self.devices.motion.request.await_args_list))

    async def test_direct_edit_validates_all_values_before_any_write(self):
        self.mock_parameter_devices()
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        invalid = [
            self.edited_values('virtual', profile_acceleration=-20),
            self.edited_values('virtual', positive_velocity_limit=4294967296),
            self.edited_values('virtual', negative_limit=-0.0005),
            self.edited_values('virtual', negative_limit=21),
            self.edited_values('virtual') | {'jog_low_velocity': {'value': 11, 'unit': 'm/s'}},
        ]
        for values in invalid:
            self.controller.configure_devices('parameter_edit', 'X', 'virtual', parameters=values,
                                              **self.comparison_fields())
            await self.controller.task
            self.assertEqual(self.controller.setup_operation['phase'], 'failed')
            self.assertEqual(self.controller.state, 'Ready')
        self.assertTrue(all(entry.args[0] in {'system/axis/status', 'system/axis/param_read'}
                            for entry in self.devices.motion.request.await_args_list))

    async def test_direct_edit_readback_failure_invalidates_preview_without_retry_or_save(self):
        records = self.mock_parameter_devices()
        reply = self.devices.motion.request.side_effect

        async def reply_without_jog_update(command, axis, **fields):
            if command == 'system/axis/param_write':
                return {}
            return await reply(command, axis, **fields)

        self.devices.motion.request.side_effect = reply_without_jog_update
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        values = self.edited_values('virtual', profile_acceleration=500, jog_high_velocity=25)
        self.controller.configure_devices('parameter_edit', 'X', 'virtual', parameters=values,
                                          **self.comparison_fields())
        await self.controller.task
        self.assertEqual(records[0][0x6083, 0], 500)
        self.assertAlmostEqual(records[0][0x2186, 5], 0.020)
        self.assertIsNone(self.controller.parameter_preview)
        self.assertEqual(self.controller.setup_operation['phase'], 'failed')
        commands = [entry.args[0] for entry in self.devices.motion.request.await_args_list]
        self.assertEqual(commands.count('system/axis/param_write'), 1)
        self.assertNotIn('system/axis/param_save', commands)

    async def test_sync_entry_stops_only_selected_physical_devices_and_waits_for_feedback(self):
        self.feed(physical_word=0x127, reference_sensors=(False, False), reference_coils=(True, False))
        setup = self.controller.snapshot()['device_setup']
        self.assertEqual(setup['sync_stop_targets'], [{'kind': 'axis', 'name': 'X'},
                                                       {'kind': 'loader', 'name': 'Loader1'}])
        with self.assertRaisesRegex(CommandRejected, '실제 X 정지 미확인'):
            self.controller.change_target_mode('Sync')

        self.controller.configure_devices('sync_stop', loader_name='Loader1')
        await self.wait_for_command('system/io/output_write', io='real')
        self.devices.motion.request.assert_awaited_once_with('system/io/output_write', io='real', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': False},
        ])
        self.assertEqual(self.controller.setup_operation['phase'], 'running')
        self.feed(physical_word=0x127, reference_sensors=(True, False), reference_coils=(True, False))
        await asyncio.sleep(0)
        self.assertEqual(self.controller.setup_operation['phase'], 'running')
        self.feed(physical_word=0x127, reference_sensors=(False, False))
        await self.controller.task
        self.assertEqual(self.controller.setup_operation['detail'], '실제 Loader1 정지 확인')
        self.assertEqual(self.controller.sync_blockers(), ['실제 X 정지 미확인'])

        self.devices.motion.request.reset_mock()
        self.controller.configure_devices('sync_stop', 'X')
        await self.wait_for_command('system/axes/stop', axes=[3])
        self.devices.motion.request.assert_awaited_once_with('system/axes/stop', axes=[3])
        self.assertEqual(self.controller.setup_operation['phase'], 'running')
        self.feed(physical_word=0x27, reference_sensors=(False, False))
        await self.controller.task
        self.assertEqual(self.controller.setup_operation['detail'], '실제 X축 정지 확인')
        self.assertEqual(self.controller.sync_blockers(), [])
        self.assertEqual(self.controller.target_mode, 'DT')
        self.controller.change_target_mode('Sync')
        self.assertEqual(self.controller.target_mode, 'Sync')

    async def test_sync_entry_rejects_ineligible_stops_without_sending_a_command(self):
        self.feed(physical_word=0x127, reference_coils=())
        with self.assertRaisesRegex(CommandRejected, '유효한 피드백'):
            self.controller.configure_devices('sync_stop', loader_name='Loader1')
        with self.assertRaisesRegex(CommandRejected, '한 대'):
            self.controller.configure_devices('sync_stop', 'X', loader_name='Loader1')
        with self.assertRaisesRegex(CommandRejected, '조작권'):
            self.controller.configure_devices('sync_stop', 'X', source='HMI 2')
        self.devices.authority = False
        with self.assertRaisesRegex(CommandRejected, '제어권'):
            self.controller.configure_devices('sync_stop', 'X')
        self.controller.target_mode = 'Sync'
        self.devices.authority = True
        with self.assertRaisesRegex(CommandRejected, 'DT에서'):
            self.controller.configure_devices('sync_stop', 'X')
        self.devices.motion.request.assert_not_awaited()

    async def test_sync_entry_reports_timeout_and_accepts_another_explicit_stop(self):
        self.controller.stop_timeout = 0.05
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        self.controller.configure_devices('sync_stop', loader_name='Loader1')
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.setup_operation['phase'], 'failed')
        self.assertEqual(self.controller.setup_operation['detail'], '실제 Loader1 정지 미확인 · 정지 확인 시간 초과')
        self.assertEqual(self.controller.sync_blockers(), ['실제 Loader1 정지 미확인'])
        self.assertEqual(self.devices.motion.request.await_count, 1)

        self.controller.configure_devices('sync_stop', loader_name='Loader1')
        await asyncio.sleep(0)
        self.feed(reference_sensors=(False, False))
        await self.controller.task
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.assertEqual(self.devices.motion.request.await_count, 2)

    async def test_alignment_enables_and_moves_only_virtual_axes(self):
        self.devices.motion.request.return_value = {'software_position_limits': [-50, 50]}
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        with self.assertRaisesRegex(CommandRejected, '실제 Loader1 정지 미확인'):
            self.controller.configure_devices('alignment')
        self.devices.motion.request.assert_not_awaited()

        self.feed(reference_coils=(True, False))
        self.controller.configure_devices('alignment')
        await self.wait_for_command('system/axes/enable', axes=[0])
        self.feed(enabled=True, virtual_x_mode=3, reference_coils=(True, False))
        await self.wait_for_command('system/axis/mode', axis=0, mode='pp')
        moving = asyncio.Event()
        request = self.devices.motion.request

        async def reply(command, **fields):
            if command == 'system/axes/move_abs':
                moving.set()
            return {'software_position_limits': [-50, 50]}

        request.side_effect = reply
        self.feed(enabled=True, virtual_x_mode=3, reference_coils=(True, False))
        await asyncio.sleep(0.11)
        self.assertFalse(moving.is_set())
        self.feed(enabled=True, idle=False, reference_coils=(True, False))
        await asyncio.sleep(0.01)
        self.feed(enabled=True, idle=False, reference_coils=(True, False))
        await asyncio.sleep(0.1)
        self.assertFalse(moving.is_set())
        self.feed(enabled=True, reference_coils=(True, False))
        await self.wait_for_command('system/axes/move_abs', axes=[0], positions=[10])
        self.feed(virtual_x=10, enabled=True, reference_coils=(True, False))
        await asyncio.sleep(0.01)
        self.feed(virtual_x=10, enabled=True, physical_word=0x27, reference_coils=(True, False))
        await self.wait_for_command('system/axes/disable', axes=[0])
        self.assertEqual(self.controller.setup_operation['phase'], 'running')
        self.feed(virtual_x=10, physical_word=0x27, reference_coils=(True, False))
        await asyncio.wait_for(self.controller.task, 0.3)
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.assertEqual(self.controller.target_mode, 'DT')
        self.assertTrue(self.controller.snapshot()['physical']['X']['enabled'])
        self.assertFalse(any(call.args[0] == 'system/io/output_write'
                             for call in self.devices.motion.request.await_args_list))

    async def test_pendant_alignment_finishes_only_after_virtual_servo_off_feedback(self):
        self.devices.motion.request.return_value = {'software_position_limits': [-50, 50]}
        self.controller.change_source('Pendant')
        self.controller.pendant_input_neutral = True
        self.controller.change_pendant(mode='Alignment', source='Pendant')
        self.controller.configure_devices('alignment', source='Pendant')

        await self.wait_for_command('system/axes/enable', axes=[0])
        self.feed(enabled=True)
        await self.wait_for_command('system/axis/mode', axis=0, mode='pp')
        self.feed(enabled=True)
        await asyncio.sleep(0.11)
        self.feed(enabled=True)
        await self.wait_for_command('system/axes/move_abs', axes=[0], positions=[10])
        self.feed(virtual_x=10, enabled=True)
        await asyncio.sleep(0.01)
        self.feed(virtual_x=10, enabled=True)
        await self.wait_for_command('system/axes/disable', axes=[0])
        self.feed(virtual_x=10, enabled=True)
        await asyncio.sleep(0)
        self.assertEqual(self.controller.setup_operation['phase'], 'running')

        self.feed(virtual_x=10, enabled=False)
        await asyncio.wait_for(self.controller.task, 0.3)
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.assertEqual(self.controller.state, 'Ready')
        self.assertFalse(self.controller.snapshot()['virtual']['X']['enabled'])

    async def test_stop_includes_actual_loader_moved_during_dt_alignment(self):
        self.feed(reference_sensors=(False, False))
        self.devices.motion.request.return_value = {'software_position_limits': [-50, 50]}
        self.controller.configure_devices('alignment')
        await self.wait_for_command('system/io/output_write', io='real')
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        self.controller.dispatch('stop')
        await self.wait_for_command('system/io/output_write', io='real', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': False},
        ])
        self.feed()
        await asyncio.wait_for(self.controller.task, 0.3)
        self.assertEqual(self.controller.setup_operation['phase'], 'failed')
        self.assertEqual(self.controller.loader_stops['physical', 'Loader1'], 'confirmed')
        self.devices.motion.request.assert_any_await('system/axes/stop', axes=[0, 1, 2])

    async def test_sync_fault_reset_uses_loader_outputs_and_preserves_normal_routing(self):
        self.feed(reference_sensors=(False, False))
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('stop')
        await self.wait_for_command('system/io/output_write', io='real')
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')

        self.devices.motion.request.reset_mock()
        self.controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('실제 Loader1 밸브 출력 OFF', self.controller.fault)
        self.devices.motion.request.assert_not_awaited()

        self.controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(reference_sensors=(False, False))
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertIsNone(self.controller.fault)
        self.assertEqual(self.controller.stop_unconfirmed, [])
        self.controller.dispatch('loader', loader_name='Loader1', direction='initial')
        await self.wait_for_command('system/io/output_write', io='real')
        self.feed(reference_coils=(True, False), virtual_coils=(True, False))
        await self.controller.task
        self.assertEqual([call.kwargs['io'] for call in self.devices.motion.request.await_args_list],
                         ['virtual', 'real'])
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.target_mode, 'Sync')
        self.assertEqual(self.controller.stop_unconfirmed, [])

    async def test_sync_accepts_held_outputs_when_both_sides_confirm_target_endpoint(self):
        self.feed(reference_sensors=(False, False), reference_coils=(True, False),
                  virtual_coils=(True, False))
        loader = self.devices.setup_devices()[-1]
        self.assertTrue(loader['virtual']['stopped'])
        self.assertFalse(loader['physical']['stopped'])
        with self.assertRaisesRegex(CommandRejected, '실제 Loader1 정지 미확인'):
            self.controller.change_target_mode('Sync')

        self.feed(reference_coils=(True, False), virtual_coils=(True, False))
        self.assertTrue(all(self.devices.setup_devices()[-1][side]['stopped']
                            for side in ('physical', 'virtual')))
        self.controller.change_target_mode('Sync')
        self.assertEqual(self.controller.target_mode, 'Sync')
        self.devices.motion.request.assert_not_awaited()
