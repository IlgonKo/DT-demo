import asyncio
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
        self.feed()

    async def asyncTearDown(self):
        task = self.controller.task
        self.controller.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, *, virtual_x=0, physical_x=10, enabled=False,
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
            'actual_velocities': [0] * 6, 'statuswords': [0x27 if enabled else 0x23] + [0x23] * 5,
            'io': {'devices': stations},
        })

    async def wait_for_command(self, command, **fields):
        async with asyncio.timeout(0.2):
            while not any(call.args[0] == command and fields.items() <= call.kwargs.items()
                          for call in self.devices.motion.request.await_args_list):
                await asyncio.sleep(0.001)

    async def test_parameter_apply_requires_preview_and_checks_target_readback(self):
        records = {
            0: {'profile_settings': [2, 3, 4, 0], 'software_position_limits': [-20, 20]},
            3: {'profile_settings': [5, 6, 7, 0], 'software_position_limits': [-10, 10]},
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
                return {'profile_settings': [0, 0, 0, 0], 'software_position_limits': [0, 0],
                        'motion_mode': 'pp', 'axis_metadata': metadata}
            if command == 'system/axis/param_read':
                index, subindex = fields['index'], fields['subindex']
                if index == 0x607D:
                    self.assertEqual(fields['data_type'], 'int32')
                    return {'value': round(axis_record['software_position_limits'][subindex - 1] * 1000)}
                self.assertEqual(fields['data_type'], 'uint32')
                return {'value': round(axis_record['profile_settings'][(0x6081, 0x6083, 0x6084).index(index)])}
            if command == 'system/axis/profile':
                axis_record['profile_settings'] = [fields[field] for field in (
                    'profile_velocity', 'profile_acceleration', 'profile_deceleration')] + [0]
            if command == 'system/axis/software_position_limits':
                axis_record['software_position_limits'] = [fields['negative_limit'], fields['positive_limit']]
            return {}

        self.devices.motion.request.side_effect = request
        with self.assertRaises(CommandRejected):
            self.controller.configure_devices('parameter_apply', 'X', 'physical')
        self.controller.configure_devices('parameter_compare', 'X', 'physical')
        await self.controller.task
        preview = self.controller.setup_operation['result']
        self.assertEqual(preview['source']['profile_velocity'], 5)
        self.assertEqual(preview['target']['profile_velocity'], 2)
        self.assertAlmostEqual(preview['source']['negative_limit'], -10)
        self.assertAlmostEqual(preview['target']['negative_limit'], -20)
        self.controller.configure_devices('parameter_apply', 'X', 'physical')
        await self.controller.task
        self.assertEqual(records[0], records[3])
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.devices.motion.request.assert_any_await(
            'system/axis/profile', axis=0, profile_velocity=5, profile_acceleration=6, profile_deceleration=7)
        self.controller.configure_devices('parameter_save', 'X', 'virtual')
        await self.controller.task
        self.devices.motion.request.assert_awaited_with('system/axis/param_save', axis=0)

    async def test_pdo_comparison_reads_assignment_and_ordered_mapping(self):
        def read(command, axis, index, subindex, **fields):
            self.assertEqual(command, 'system/axis/param_read')
            values = {(0x1C12, 0): 1, (0x1C12, 1): 0x1600, (0x1C13, 0): 0,
                      (0x1600, 0): 2, (0x1600, 1): 0x60400010, (0x1600, 2): 0x607A0020}
            return {'value': values[index, subindex]}

        self.devices.motion.request.side_effect = read
        self.controller.configure_devices('pdo_compare', 'X', 'physical')
        await self.controller.task
        result = self.controller.setup_operation['result']
        self.assertEqual(result['source'], result['target'])
        self.assertEqual(result['source']['RxPDO'], [{
            'assignment': '0x1600', 'bits': 48, 'mapping': ['0x6040:00 (16 bit)', '0x607A:00 (32 bit)'],
        }])

    async def test_pendant_parameter_apply_requires_preview_for_current_axis_and_direction(self):
        self.controller.change_source('Pendant')
        self.controller.pendant_connected = True
        with self.assertRaisesRegex(CommandRejected, 'L2를 놓고'):
            self.controller.change_pendant(mode='ParameterSync')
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
        self.assertEqual(self.controller.snapshot()['device_setup']['parameter_preview'], compare('X', 'physical'))
        self.controller.change_pendant(parameter_axis='Y', parameter_side='virtual', source='Pendant')
        self.assertIsNone(self.controller.snapshot()['device_setup']['parameter_preview'])
        with self.assertRaisesRegex(CommandRejected, '먼저 비교'):
            self.controller.configure_devices('parameter_apply', 'Y', 'virtual', source='Pendant')
        self.controller.configure_devices('parameter_compare', 'Y', 'virtual', source='Pendant')
        await self.controller.task
        self.controller.configure_devices('parameter_apply', 'Y', 'virtual', source='Pendant')
        await self.controller.task
        self.controller.setup.apply_parameters.assert_awaited_once_with(compare('Y', 'virtual'))

    async def test_alignment_enables_and_moves_only_virtual_axes(self):
        self.devices.motion.request.return_value = {'software_position_limits': [-50, 50]}
        self.feed(reference_sensors=(False, False), reference_coils=(True, False))
        with self.assertRaisesRegex(CommandRejected, '실제 Loader1 정지 미확인'):
            self.controller.configure_devices('alignment')
        self.devices.motion.request.assert_not_awaited()

        self.feed(reference_coils=(True, False))
        self.controller.configure_devices('alignment')
        await self.wait_for_command('system/axes/enable', axes=[0])
        self.feed(enabled=True, reference_coils=(True, False))
        await self.wait_for_command('system/axes/move_abs', axes=[0], positions=[10])
        self.feed(virtual_x=10, enabled=True, reference_coils=(True, False))
        await asyncio.sleep(0.01)
        self.feed(virtual_x=10, enabled=True, reference_coils=(True, False))
        await asyncio.wait_for(self.controller.task, 0.3)
        self.assertEqual(self.controller.setup_operation['phase'], 'complete')
        self.assertEqual(self.controller.target_mode, 'DT')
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
