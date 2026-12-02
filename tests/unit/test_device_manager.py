import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock

from orchestrator.core.system_controller import CommandRejected, SystemController
from orchestrator.devices.device_manager import DeviceManager
from orchestrator.interfaces.motion_server.client import MotionRejected
from orchestrator.operations.manual_controller import Execution


class AxisConfigurationTest(unittest.TestCase):
    def test_legacy_axis_key_and_pv_bounds_use_canonical_name(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            path.write_text(json.dumps({
                'axes': {'X1': {'virtual': 0, 'physical': 3}, 'Y': {'virtual': 1}, 'Z': {'virtual': 2}},
                'pv_bounds_mm': {'X1': [-5, 10]},
            }), encoding='utf-8')
            devices = DeviceManager.from_config(path)

        self.assertEqual(devices.axis_mapping['virtual'], {'X': 0, 'Y': 1, 'Z': 2})
        self.assertEqual(devices.axis_mapping['physical'], {'X': 3})
        self.assertEqual(devices.pv_bounds, {'X': [-5, 10]})

    def test_duplicate_legacy_and_canonical_axis_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'X 축 설정이 중복됩니다'):
            DeviceManager({'X': 0, 'X1': 1})


class SyncRoutingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.devices = DeviceManager(
            {'X': 2, 'Y': 0, 'Z': 1}, physical_mapping={'X': 5, 'Y': 3, 'Z': 4},
            command_timeout=0.05,
        )
        self.devices.motion = Mock(connected=True, request=AsyncMock())
        self.controller = SystemController(self.devices, stop_timeout=1.0)
        self.feed()

    async def asyncTearDown(self):
        task = self.controller.task
        self.controller.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, *, positions=None, statuswords=None, valid=True, authority=True, server_fault=None):
        health = {'initialized': True, 'runtime_state': 'normal'}
        if server_fault:
            health |= {'diagnostic_level': 'fault', 'representative_diagnostic': {'title': server_fault}}
        self.controller.receive_feedback({
            'process_data_valid': valid,
            'server_health': health,
            'command_authority': {'owned_by_this_client': authority},
            'actual_positions': [0] * 6 if positions is None else positions,
            'actual_velocities': [0] * 6,
            'statuswords': [0x27] * 6 if statuswords is None else statuswords,
        })

    async def wait_for_request(self, command):
        async with asyncio.timeout(0.5):
            while not any(call.args[0] == command
                          for call in self.devices.motion.request.await_args_list):
                await asyncio.sleep(0.001)

    async def test_dt_fault_reset_reaches_real_axis_and_preserves_dt_routing(self):
        self.feed(statuswords=[0x23] * 5 + [0x08])
        self.assertEqual(self.controller.state, 'Fault')
        self.controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.devices.motion.request.assert_awaited_once_with('system/axes/fault_reset', axes=[5])
        self.assertFalse(self.controller.task.done())

        self.feed(statuswords=[0x23] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.target_mode, 'DT')
        self.assertIn('Fault 해제 확인 실제 X', self.controller.snapshot()['notice'])
        self.controller.dispatch('enable', axes=('X',))
        await self.wait_for_request('system/axes/enable')
        self.devices.motion.request.assert_awaited_with('system/axes/enable', axes=[2])

    async def test_sync_fault_reset_includes_axis_with_latched_diagnostic_and_resets_only_faulted_axes(self):
        metadata = {'code': 'AXIS_DRIVE_FAULT', 'level': 'fault'}

        async def reply(command, **fields):
            if command == 'system/server/status':
                return {'diagnostic_status': {'statuses': [
                    {'definition': metadata, 'source': {'type': 'axis', 'index': 5}},
                    {'definition': {'code': 'AXIS_DRIVE_WARNING', 'level': 'alarm'},
                     'source': {'type': 'axis', 'index': 4}},
                    {'definition': {'code': 'BUS_PROCESS_DATA_INCOMPLETE', 'level': 'fault'},
                     'source': {'type': 'bus', 'index': 1}},
                ]}}
            return {}

        self.devices.motion.request.side_effect = reply
        self.controller.change_target_mode('Sync')
        self.feed(statuswords=[0x08] + [0x23] * 5, server_fault='Axis drive fault')
        self.controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.devices.motion.request.assert_awaited_with('system/axes/fault_reset', axes=[0, 5])
        self.feed(statuswords=[0x23] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.target_mode, 'Sync')
        self.assertIn('Fault 해제 확인 가상 Y, 실제 X', self.controller.notice)

    async def test_fault_reset_preserves_fault_and_distinguishes_a_partial_clear(self):
        self.feed(statuswords=[0x08] + [0x23] * 4 + [0x08])
        execution = Execution('recover', 'HMI', axes=('X', 'Y', 'Z'))
        self.controller.execution = execution
        deadline = asyncio.get_running_loop().time() + 0.2
        self.controller.task = asyncio.create_task(self.controller.execute(execution, {}, deadline))
        await self.wait_for_request('system/axes/fault_reset')
        self.feed(statuswords=[0x23] * 5 + [0x08])
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('Fault 해제 확인 가상 Y', self.controller.notice)
        self.assertIn('Fault 해제 미확인 실제 X', self.controller.notice)

    async def test_fault_reset_requires_authority_and_valid_feedback_for_the_target(self):
        words = [0x23] * 5 + [0x08]
        self.feed(statuswords=words, authority=False)
        with self.assertRaisesRegex(CommandRejected, '제어권'):
            self.controller.dispatch('recover')
        self.feed(statuswords=words, valid=False)
        with self.assertRaisesRegex(CommandRejected, '유효한 장치 피드백'):
            self.controller.dispatch('recover')

        self.feed(statuswords=words, positions=[0] * 5)
        self.controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(statuswords=words, positions=[0] * 5)
        await self.controller.task
        self.devices.motion.request.assert_not_awaited()
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('Fault 해제 미확인 실제 X', self.controller.notice)

    async def test_sync_requires_fresh_stopped_feedback_for_each_side(self):
        self.feed(statuswords=[0x27] * 5 + [0x127])
        with self.assertRaisesRegex(CommandRejected, '실제 X 정지 미확인'):
            self.controller.change_target_mode('Sync')
        self.feed(positions=[0] * 5 + [None])
        with self.assertRaisesRegex(CommandRejected, '실제 X 필수 피드백'):
            self.controller.change_target_mode('Sync')
        self.assertEqual(self.controller.target_mode, 'DT')
        self.devices.motion.request.assert_not_awaited()

    async def test_source_change_waits_for_servo_off_on_both_sync_sides(self):
        controller = self.controller
        controller.change_target_mode('Sync')
        controller.change_source('Pendant')
        await self.wait_for_request('system/axes/disable')
        self.devices.motion.request.assert_awaited_once_with('system/axes/disable', axes=[2, 0, 1, 5, 3, 4])
        self.feed(statuswords=[0x23, 0x23, 0x23, 0x23, 0x23, 0x27])
        await asyncio.sleep(0)
        self.assertEqual(controller.source, 'HMI')
        self.assertEqual(controller.state, 'Running')
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.source, 'Pendant')
        self.assertEqual(controller.state, 'Ready')

    async def test_source_change_keeps_old_source_when_servo_off_fails(self):
        controller = self.controller
        self.feed(statuswords=[0x23] * 6)
        controller.change_source('Pendant')
        self.feed()
        self.devices.motion.request.side_effect = MotionRejected('Servo Off 거절')
        controller.change_source('HMI')
        await controller.task
        self.devices.motion.request.assert_awaited_once_with('system/axes/disable', axes=[2, 0, 1])
        self.assertEqual(controller.source, 'Pendant')
        self.assertEqual(controller.state, 'Fault')
        self.assertIn('Servo Off 거절', controller.fault)

    async def test_source_change_without_authority_requires_axes_already_off(self):
        controller = self.controller
        self.feed(authority=False)
        with self.assertRaisesRegex(CommandRejected, '제어권이 필요합니다'):
            controller.change_source('Pendant')
        self.assertEqual(controller.source, 'HMI')
        self.feed(statuswords=[0x23] * 6, authority=False)
        controller.change_source('Pendant')
        self.assertEqual(controller.source, 'Pendant')
        self.devices.motion.request.assert_not_awaited()

    async def test_pp_uses_same_targets_and_waits_for_both_sides(self):
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('pp', positions={'X': 5, 'Z': 7})
        await self.wait_for_request('system/axes/move_abs')
        self.devices.motion.request.assert_awaited_with(
            'system/axes/move_abs', axes=[2, 1, 5, 4], positions=[5, 7, 5, 7], profile_velocity=5.0,
        )
        self.feed(positions=[0, 7, 5, 0, 0, 0])
        self.assertEqual(self.controller.state, 'Running')
        self.feed(positions=[0, 7, 5, 0, 7, 5])
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')

    async def test_missing_physical_feedback_stops_the_full_sync_group(self):
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('pp', positions={'Z': 1})
        await self.wait_for_request('system/axes/move_abs')
        self.feed(statuswords=[0x27] * 5 + [None])
        await self.wait_for_request('system/axes/stop')
        self.devices.motion.request.assert_awaited_with('system/axes/stop', axes=[2, 0, 1, 5, 3, 4])
        self.feed()
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('실제 X 필수 피드백', self.controller.fault)

    async def test_pendant_servo_routes_and_confirms_dt_virtual_axes_and_sync_pairs(self):
        off = [0x23] * 6
        self.feed(statuswords=off)
        self.controller.change_source('Pendant')
        for mode, pendant_mode, axes, indices in (
            ('DT', 'Single', ('X',), [2]),
            ('Sync', 'Single', ('X',), [2, 5]),
            ('Sync', 'Multi', ('X', 'Y', 'Z'), [2, 0, 1, 5, 3, 4]),
        ):
            with self.subTest(mode=mode, pendant_mode=pendant_mode):
                self.controller.change_target_mode(mode)
                self.controller.change_pendant(mode=pendant_mode, source='Pendant')
                self.devices.motion.request.reset_mock()
                self.controller.dispatch('enable', 'Pendant', axes=axes)
                await self.wait_for_request('system/axes/enable')
                self.devices.motion.request.assert_awaited_once_with('system/axes/enable', axes=indices)
                self.feed(statuswords=[0x27 if index in indices else 0x23 for index in range(6)])
                await self.controller.task

                self.controller.dispatch('disable', 'Pendant', axes=axes)
                await self.wait_for_request('system/axes/disable')
                self.devices.motion.request.assert_awaited_with('system/axes/disable', axes=indices)
                self.feed(statuswords=[0x27 if index == indices[0] else 0x23 for index in range(6)])
                await asyncio.sleep(0)
                self.assertEqual(self.controller.state, 'Running')
                self.feed(statuswords=off)
                await self.controller.task
                self.assertEqual(self.controller.state, 'Ready')

    async def test_sync_pv_sends_the_same_requested_speed_and_stops_after_rejection(self):
        async def request(command, **fields):
            if command == 'system/axes/status':
                metadata = {'pv_allowed': True, 'velocity_unit': 'mm/s', 'user_position_unit': 0x0100,
                            'deceleration_scale': 0.001}
                return {'axis_metadata': [metadata] * 6, 'software_position_limits': [-100, 100] * 6}
            if command == 'system/axis/param_read':
                return {'value': 1000}
            if command == 'system/axes/move_vel' and any(fields['velocities']):
                raise MotionRejected('axis 5 velocity limit exceeded')
            return {}

        self.devices.motion.request.side_effect = request
        self.controller.change_target_mode('Sync')
        self.feed(statuswords=[0x23] * 6)
        self.controller.change_source('Pendant')
        self.controller.change_pendant(mode='Multi', source='Pendant')
        self.assertEqual(self.controller.snapshot()['pendant_pv_max_speed'], 1)
        self.controller.change_pendant(speed_step=1, source='Pendant')
        self.assertEqual(self.controller.snapshot()['pendant_pv_max_speed'], 2.5)
        self.controller.dispatch('enable', 'Pendant', axes=('X', 'Y', 'Z'))
        await self.wait_for_request('system/axes/enable')
        self.feed()
        await self.controller.task
        self.controller.dispatch('pv', 'Pendant', inputs={'X': 1, 'Y': -0.5, 'Z': 0})
        await self.wait_for_request('system/axes/move_vel')
        self.devices.motion.request.assert_awaited_with(
            'system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[0] * 6,
        )
        self.feed()
        await self.wait_for_request('system/axes/stop')
        self.devices.motion.request.assert_any_await(
            'system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[2.5, -1.25, 0, 2.5, -1.25, 0],
        )
        self.feed()
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('axis 5 velocity limit exceeded', self.controller.fault)

    async def test_no_ack_stops_without_retry_and_keeps_sync_after_reconnect(self):
        async def request(command, **fields):
            if command == 'system/axes/move_abs':
                await asyncio.Future()
            return {}

        self.devices.motion.request.side_effect = request
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('pp', positions={'Y': 1})
        await self.wait_for_request('system/axes/stop')
        self.feed()
        await self.controller.task
        command_calls = self.devices.motion.request.await_args_list
        self.assertEqual(sum(call.args[0] == 'system/axes/move_abs' for call in command_calls), 1)
        self.assertIn('지령 접수 여부 미확인', self.controller.fault)
        self.controller.disconnected('Motion Server 연결 종료')
        self.assertFalse(self.devices.authority)
        self.assertFalse(self.devices.axis_feedback['physical'])
        self.feed()
        self.assertEqual(self.controller.target_mode, 'Sync')
        self.assertEqual(self.controller.state, 'Fault')

    async def test_sync_tcp_loss_requires_recovery_authority_and_new_move(self):
        controller = self.controller
        controller.change_target_mode('Sync')
        controller.dispatch('pp', positions={'X': 8})
        await self.wait_for_request('system/axes/move_abs')
        previous = controller.task
        self.devices.motion.connected = False
        controller.disconnected('소켓 종료')
        await asyncio.gather(previous, return_exceptions=True)
        self.assertTrue(previous.cancelled())
        self.assertEqual(controller.state, 'Fault')
        self.assertFalse(self.devices.authority)
        self.assertIn('실제 X', controller.stop_unconfirmed)

        self.devices.motion.connected = True
        self.feed(authority=False, statuswords=[0x23] * 6)
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.target_mode, 'Sync')
        with self.assertRaises(CommandRejected):
            controller.dispatch('pp', positions={'X': 3})
        controller.dispatch('authority', enabled=True)
        await self.wait_for_request('system/authority/request')
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        with self.assertRaisesRegex(CommandRejected, 'Servo'):
            controller.dispatch('pp', positions={'X': 3})
        controller.dispatch('enable', axes=['X'])
        await self.wait_for_request('system/axes/enable')
        self.feed(statuswords=[0x23, 0x23, 0x27, 0x23, 0x23, 0x27])
        await controller.task
        request = self.devices.motion.request
        self.assertEqual([call.kwargs['positions'] for call in request.await_args_list
                          if call.args[0] == 'system/axes/move_abs'], [[8, 8]])

        request.reset_mock()
        controller.dispatch('pp', positions={'X': 3})
        await self.wait_for_request('system/axes/move_abs')
        request.assert_awaited_with('system/axes/move_abs', axes=[2, 5], positions=[3, 3],
                                    profile_velocity=5.0)
        self.feed(positions=[0, 0, 3, 0, 0, 3])
        await controller.task
        self.assertEqual(controller.state, 'Ready')

    async def test_initialize_cancels_running_execution_once_and_waits_for_fresh_feedback(self):
        controller = self.controller
        controller.change_target_mode('Sync')
        controller.dispatch('pp', positions={'X': 8})
        await self.wait_for_request('system/axes/move_abs')
        previous = controller.task
        controller.dispatch('initialize')
        initial_work = controller.task
        controller.dispatch('initialize')
        self.assertIs(controller.task, initial_work)
        await self.wait_for_request('system/axes/stop')
        await asyncio.gather(previous, return_exceptions=True)
        self.assertTrue(previous.cancelled())
        self.feed(statuswords=[0x23] * 6)
        async with asyncio.timeout(0.5):
            while controller.state != 'Init':
                await asyncio.sleep(0.001)
        self.assertFalse(initial_work.done())
        self.feed(statuswords=[0x23] * 6)
        await initial_work
        self.assertEqual(controller.target_mode, 'Sync')
        self.assertEqual(controller.state, 'Ready')

    async def test_initialize_without_connection_requires_recovery_feedback(self):
        controller = self.controller
        self.devices.motion.connected = False
        controller.disconnected('소켓 종료')
        controller.dispatch('initialize')
        await asyncio.sleep(0)
        self.assertEqual(controller.state, 'Init')
        self.assertFalse(self.devices.authority)
        self.devices.motion.connected = True
        self.feed(authority=False, statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.devices.motion.request.assert_not_awaited()

    async def test_initialize_with_unavailable_stop_and_no_feedback_faults(self):
        controller = self.controller
        controller.init_timeout = 0.02
        self.devices.motion.connected = False
        controller.disconnected('소켓 종료')
        controller.dispatch('initialize')
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertIn('초기화 실패', controller.fault)
        self.assertTrue(controller.stop_unconfirmed)

    async def test_restart_checks_servo_off_for_unmapped_bus_axes(self):
        self.feed(statuswords=[0x23] * 6 + [0x27])
        self.assertEqual(self.controller.state, 'Ready')
        with self.assertRaisesRegex(CommandRejected, 'Axis Index 6 Servo On'):
            self.controller.dispatch('restart_server')
        self.devices.motion.request.assert_not_awaited()

    async def test_planned_restart_verifies_new_session_and_keeps_target_mode(self):
        controller = self.controller
        motion = self.devices.motion
        motion.connection_generation = 1
        bus = {'connected': True, 'wkc_ok': True, 'axis_count': 6, 'statuswords': [0x23] * 6}
        async def request(command, **fields):
            if command == 'system/bus/status':
                return bus
            if command == 'system/server/status':
                return {'initialized': True, 'runtime_state': 'normal'}
            return {}

        motion.request.side_effect = request
        self.feed(statuswords=[0x23] * 6)
        controller.change_target_mode('Sync')
        controller.dispatch('restart_server')
        await self.wait_for_request('system/server/restart')
        motion.connected = False
        controller.disconnected('TCP 종료')
        self.assertEqual(controller.state, 'Init')
        with self.assertRaises(CommandRejected):
            controller.dispatch('authority', enabled=True)
        motion.connected = True
        motion.connection_generation = 2
        self.feed(statuswords=[0x23] * 6, authority=False)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.assertEqual(controller.restart_status['phase'], 'complete')
        self.assertEqual(controller.target_mode, 'Sync')
        self.assertFalse(self.devices.authority)
        self.assertEqual([call.args[0] for call in motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart', 'system/server/status', 'system/bus/status',
        ])

    async def test_planned_restart_with_no_new_connection_faults(self):
        controller = self.controller
        controller.restart_timeout = 0.03
        self.devices.motion.connection_generation = 1
        self.devices.motion.request.return_value = {
            'connected': True, 'wkc_ok': True, 'axis_count': 6, 'statuswords': [0x23] * 6,
        }
        self.feed(statuswords=[0x23] * 6)
        controller.dispatch('restart_server')
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.restart_status['phase'], 'failed')
