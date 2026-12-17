import asyncio
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, call, patch

from orchestrator.core.system_controller import CommandRejected, SystemController
from orchestrator.devices.device_manager import AxisLimits, DeviceManager
from orchestrator.interfaces.motion_server.client import MotionRejected
from orchestrator.interfaces.pendant.input import PendantInteraction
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
        self.controller.connect_source('HMI')
        self.controller.connect_source('Pendant')
        self.controller.set_operator('HMI')
        self.feed()

    async def asyncTearDown(self):
        task = self.controller.task
        self.controller.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, *, positions=None, statuswords=None, mode_displays=None, valid=True, authority=True,
             server_fault=None, runtime_state='normal', idle=(True,) * 6):
        health = {'initialized': runtime_state != 'initialization_error', 'runtime_state': runtime_state}
        if server_fault:
            health |= {'diagnostic_level': 'fault', 'representative_diagnostic': {'title': server_fault}}
        self.controller.receive_feedback({
            'process_data_valid': valid,
            'server_health': health,
            'command_authority': {'owned_by_this_client': authority},
            'actual_positions': [0] * 6 if positions is None else positions,
            'actual_velocities': [0] * 6,
            'statuswords': [0x27] * 6 if statuswords is None else statuswords,
            **({'motion_idle': idle} if idle is not None else {}),
            'mode_displays': [1] * 6 if mode_displays is None else mode_displays,
        })

    async def wait_for_request(self, command):
        async with asyncio.timeout(0.5):
            while not any(call.args[0] == command
                          for call in self.devices.motion.request.await_args_list):
                await asyncio.sleep(0.001)

    async def test_jog_speed_is_shared_and_forwarded_to_the_active_mode_targets(self):
        controller = self.controller
        server = self.devices.motion.request
        self.assertEqual(controller.snapshot()['jog_speeds'], {'X': 'slow', 'Y': 'slow', 'Z': 'slow'})
        with self.assertRaisesRegex(CommandRejected, '축을 하나'):
            controller.dispatch('jog_speed')
        controller.dispatch('jog_speed', axes=['X'])
        self.assertEqual(controller.snapshot()['jog_speeds'], {'X': 'fast', 'Y': 'slow', 'Z': 'slow'})
        controller.dispatch('jog', axes=['Y'], direction='positive', hold='low')
        await self.wait_for_request('system/axis/jog_start')
        server.assert_awaited_once_with('system/axis/jog_start', axis=0, direction='positive', speed='slow')
        with self.assertRaisesRegex(CommandRejected, 'Ready'):
            controller.dispatch('jog_speed', axes=['X'])

        controller.hold('HMI', 'low', False)
        await self.wait_for_request('system/axis/jog_stop')
        async with asyncio.timeout(0.5):
            while not controller.task.done():
                self.feed()
                await asyncio.sleep(0.001)
        self.assertEqual(controller.state, 'Ready')

        self.feed(statuswords=[0x23] * 6)
        controller.change_target_mode('Sync')
        controller.change_source('Pendant')
        controller.pendant_connected = True
        with self.assertRaisesRegex(CommandRejected, '스틱을 중립'):
            controller.dispatch('jog_speed', 'Pendant')
        with self.assertRaisesRegex(CommandRejected, '다른 조작 소스'):
            controller.dispatch('jog_speed', axes=['X'])
        controller.pendant_input_neutral = True
        controller.change_pendant(axis='Y', source='Pendant')
        controller.dispatch('jog_speed', 'Pendant')
        self.assertEqual(controller.snapshot()['jog_speeds'], {'X': 'fast', 'Y': 'fast', 'Z': 'slow'})
        controller.dispatch('jog_speed', 'Pendant')
        self.assertEqual(controller.snapshot()['jog_speeds'], {'X': 'fast', 'Y': 'slow', 'Z': 'slow'})
        controller.change_pendant(axis='X', source='Pendant')
        self.feed()

        server.reset_mock()
        controller.dispatch('jog', 'Pendant', axes=['X'], direction='negative', hold='high')
        async with asyncio.timeout(0.5):
            while server.await_count < 2:
                await asyncio.sleep(0.001)
        server.assert_has_awaits([
            call('system/axis/jog_start', axis=2, direction='negative', speed='fast'),
            call('system/axis/jog_start', axis=5, direction='negative', speed='fast'),
        ])

    async def test_sync_partial_jog_start_rejection_stops_all_axes_once(self):
        controller = self.controller
        self.feed(statuswords=[0x23] * 6)
        controller.change_target_mode('Sync')
        self.feed()

        async def reply(command, **fields):
            if fields.get('axis') == 4 and command in ('system/axis/jog_start', 'system/axis/jog_stop'):
                raise MotionRejected('Jog 기동 거절' if command.endswith('start') else 'Jog 정지 거절')
            return {}

        server = self.devices.motion.request
        server.side_effect = reply
        controller.dispatch('jog', axes=['Z'], direction='positive', hold='held')
        await self.wait_for_request('system/axes/stop')
        async with asyncio.timeout(0.5):
            while not controller.task.done():
                self.feed()
                await asyncio.sleep(0.001)

        self.assertEqual(server.await_args_list, [
            call('system/axis/jog_start', axis=1, direction='positive', speed='slow'),
            call('system/axis/jog_start', axis=4, direction='positive', speed='slow'),
            call('system/axes/stop', axes=[2, 0, 1, 5, 3, 4]),
        ])
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.fault, '실제 Z: Jog 기동 거절')

    async def test_dt_fault_reset_reaches_real_axis_and_preserves_dt_routing(self):
        self.feed(statuswords=[0x23] * 5 + [0x08])
        self.assertEqual(self.controller.state, 'Fault')
        self.controller.set_operator(None)
        self.controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.devices.motion.request.assert_awaited_once_with('system/axes/fault_reset', axes=[5])
        self.assertFalse(self.controller.task.done())

        self.feed(statuswords=[0x23] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.target_mode, 'DT')
        self.assertIn('Fault 해제 확인 실제 X', self.controller.snapshot()['notice'])
        with self.assertRaises(CommandRejected):
            self.controller.dispatch('enable', axes=('X',))
        self.controller.change_source('HMI')
        self.controller.dispatch('enable', axes=('X',))
        await self.wait_for_request('system/axes/enable')
        self.devices.motion.request.assert_awaited_with('system/axes/enable', axes=[2])

    async def test_ready_warning_reset_reaches_only_real_z_in_dt_mode(self):
        self.feed(statuswords=[0x23] * 4 + [0xA7, 0x23])
        self.controller.set_operator(None)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertTrue(self.controller.snapshot()['warning_reset_available'])

        self.controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.devices.motion.request.assert_awaited_once_with('system/axes/fault_reset', axes=[4])
        self.assertFalse(self.controller.task.done())
        self.feed(statuswords=[0x23] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertFalse(self.controller.snapshot()['warning_reset_available'])
        self.assertEqual(self.controller.notice, 'Warning 해제 확인 실제 Z')

    async def test_ready_warning_reset_rejects_moving_or_unavailable_targets(self):
        for feedback in ({'statuswords': [0x23] * 6},
                         {'statuswords': [0x23] * 5 + [0x1A7]},
                         {'statuswords': [0x23] * 5 + [0xA7], 'positions': [0] * 5},
                         {'statuswords': [0x23] * 5 + [0xA7], 'authority': False}):
            with self.subTest(feedback=feedback):
                self.feed(**feedback)
                self.assertFalse(self.controller.snapshot()['warning_reset_available'])
                with self.assertRaises(CommandRejected):
                    self.controller.dispatch('recover')
        self.devices.motion.request.assert_not_awaited()

    async def test_warning_still_present_after_reset_does_not_create_a_fault(self):
        words = [0x23] * 4 + [0xA7, 0x23]
        self.feed(statuswords=words)
        execution = Execution('warning_reset', 'Pendant')
        self.controller.execution = execution
        deadline = asyncio.get_running_loop().time() + 0.15
        self.controller.task = asyncio.create_task(self.controller.execute(execution, {}, deadline))
        await self.wait_for_request('system/axes/fault_reset')
        self.feed(statuswords=words)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.assertIsNone(self.controller.fault)
        self.assertEqual(self.controller.notice, 'Warning 해제 미확인 실제 Z')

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

    async def test_fault_reset_also_sends_to_stopped_warning_axes(self):
        self.feed(statuswords=[0x08, 0x1A7, 0x23, 0x23, 0xA7, 0x23])
        self.assertEqual(self.controller.state, 'Fault')
        self.controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.devices.motion.request.assert_awaited_once_with('system/axes/fault_reset', axes=[0, 4])
        self.feed(statuswords=[0x23] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')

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

    async def test_disconnected_target_cannot_receive_in_progress_handoff_after_reconnecting(self):
        controller = self.controller
        controller.connect_source('HMI 2')
        controller.change_source('HMI 2')
        await self.wait_for_request('system/axes/disable')
        controller.disconnect_source('HMI 2')
        controller.connect_source('HMI 2')
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.source, 'HMI')
        self.assertIn('연결이 끊겼습니다', controller.notice)

    async def test_disconnect_stops_only_the_hmi_that_owns_the_held_jog(self):
        controller = self.controller
        for source in ('HMI 1', 'HMI 2', 'Pendant 1'):
            controller.connect_source(source)
        controller.set_operator('HMI 1')
        controller.dispatch('jog', source='HMI 1', axes=('X',), direction='positive', hold='held')
        await self.wait_for_request('system/axis/jog_start')
        controller.disconnect_source('HMI 2')
        controller.disconnect_source('Pendant 1')
        self.assertEqual(controller.source, 'HMI 1')
        self.assertEqual(controller.execution.action, 'jog')
        controller.disconnect_source('HMI 1')
        self.assertIsNone(controller.source)
        await self.wait_for_request('system/axis/jog_stop')
        async with asyncio.timeout(0.5):
            while not controller.task.done():
                self.feed()
                await asyncio.sleep(0.001)
        await controller.task
        self.assertEqual(controller.state, 'Ready')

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

    def track_homing_feedback_wait(self):
        checking = asyncio.Queue()
        original = self.controller.manual.wait_feedback

        async def wait(*args, **kwargs):
            checking.put_nowait(asyncio.get_running_loop().time())
            await original(*args, **kwargs)

        self.controller.manual.wait_feedback = wait
        return checking

    async def test_home_waits_after_start_ack_and_requires_fresh_mode_feedback(self):
        motion = self.devices.motion
        controller = self.controller
        checking = self.track_homing_feedback_wait()
        acknowledged = None

        async def request(command, **fields):
            nonlocal acknowledged
            await asyncio.sleep(0.02)
            acknowledged = asyncio.get_running_loop().time()
            return {}

        motion.request.side_effect = request
        with patch('orchestrator.operations.manual_controller.HOMING_FIRST_CHECK_SECONDS', 0.05):
            controller.dispatch('home', axes=('X',))
            await self.wait_for_request('system/axis/home')
            self.feed(statuswords=[0x27] * 6, mode_displays=[1] * 6)
            started = await asyncio.wait_for(checking.get(), 0.5)

        self.assertGreaterEqual(started - acknowledged, 0.05)
        self.assertEqual(controller.state, 'Running')
        for mode, word in ((None, 0x8027), (0, 0x8027), (1, 0x8127)):
            self.feed(statuswords=[0x27, 0x27, word, 0x27, 0x27, 0x27],
                      mode_displays=[1, 1, mode, 1, 1, 1])
            await asyncio.sleep(0)
            self.assertEqual(controller.state, 'Running')
        self.feed(statuswords=[0x27, 0x27, 0x8027, 0x27, 0x27, 0x27], mode_displays=[1] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        motion.request.assert_awaited_once_with('system/axis/home', axis=2)

    async def test_sync_home_waits_for_normal_mode_then_fails_if_actual_axis_is_unreferenced(self):
        motion = self.devices.motion
        controller = self.controller
        checking = self.track_homing_feedback_wait()
        controller.change_target_mode('Sync')
        with patch('orchestrator.operations.manual_controller.HOMING_FIRST_CHECK_SECONDS', 0):
            controller.dispatch('home', axes=('X',))
            await asyncio.wait_for(checking.get(), 0.5)
            self.feed(statuswords=[0x27, 0x27, 0x9427, 0x27, 0x27, 0x27],
                      mode_displays=[1, 1, 6, 3, 3, 3])
            await asyncio.sleep(0)
            motion.request.assert_awaited_once_with('system/axis/home', axis=2)
            self.feed(statuswords=[0x27, 0x27, 0x8027, 0x27, 0x27, 0x27],
                      mode_displays=[1, 1, 1, 3, 3, 3])
            await asyncio.wait_for(checking.get(), 0.5)
            self.feed(mode_displays=[1, 1, 1, 3, 3, 3])

        await self.wait_for_request('system/axes/stop')
        self.feed()
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.fault, 'Homing 실패 · 실제 X 원점 미확인')
        self.assertEqual(motion.request.await_args_list, [
            call('system/axis/home', axis=2), call('system/axis/home', axis=5),
            call('system/axes/stop', axes=[2, 0, 1, 5, 3, 4]),
        ])

    async def test_home_reports_homing_mode_error_even_if_the_axis_is_referenced(self):
        controller = self.controller
        checking = self.track_homing_feedback_wait()
        with patch('orchestrator.operations.manual_controller.HOMING_FIRST_CHECK_SECONDS', 0):
            controller.dispatch('home', axes=('X',))
            await asyncio.wait_for(checking.get(), 0.5)
            self.feed(statuswords=[0x27, 0x27, 0xA027, 0x27, 0x27, 0x27],
                      mode_displays=[1, 1, 6, 1, 1, 1])

        await self.wait_for_request('system/axes/stop')
        self.feed()
        await controller.task
        self.assertEqual(controller.fault, 'Homing 실패 · 가상 X Homing Error')
        self.assertEqual(self.devices.motion.request.await_args_list, [
            call('system/axis/home', axis=2), call('system/axes/stop', axes=[2, 0, 1]),
        ])

    async def test_homing_feedback_timeout_uses_the_existing_common_stop(self):
        controller = self.controller
        checking = self.track_homing_feedback_wait()
        controller.motion_timeouts = replace(controller.motion_timeouts, homing=0.12)
        with patch('orchestrator.operations.manual_controller.HOMING_FIRST_CHECK_SECONDS', 0):
            controller.dispatch('home', axes=('X',))
            await asyncio.wait_for(checking.get(), 0.5)
            self.feed(mode_displays=[1, 1, 6, 1, 1, 1])
            await self.wait_for_request('system/axes/stop')

        self.feed()
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.fault, 'Homing 실패 · 완료 확인 시간 초과')
        self.assertEqual(self.devices.motion.request.await_args_list, [
            call('system/axis/home', axis=2), call('system/axes/stop', axes=[2, 0, 1]),
        ])

    async def test_stop_during_homing_delay_cancels_the_next_sync_axis(self):
        controller = self.controller
        motion = self.devices.motion
        controller.change_target_mode('Sync')
        controller.dispatch('home', axes=('X',))
        await self.wait_for_request('system/axis/home')
        controller.dispatch('stop')
        await self.wait_for_request('system/axes/stop')
        self.feed(statuswords=[0x8027] * 6, mode_displays=[1] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.assertEqual(motion.request.await_args_list, [
            call('system/axis/home', axis=2), call('system/axes/stop', axes=[2, 0, 1, 5, 3, 4]),
        ])

    async def test_motion_idle_maps_by_index_and_rejects_sync_as_a_group(self):
        self.controller.change_target_mode('Sync')
        self.feed(idle=[True] * 5 + [False])
        snapshot = self.controller.snapshot()
        self.assertIs(snapshot['virtual']['X']['motion_idle'], True)
        self.assertIs(snapshot['physical']['X']['motion_idle'], False)
        self.assertIs(snapshot['physical']['Y']['motion_idle'], True)
        for action, args in [('pp', {'positions': {'X': 1, 'Y': 2}}), ('jog', {'direction': 'positive'}),
                             ('home', {}), ('axis_mode', {'axes': ('X',), 'axis_mode': 'pv'})]:
            with self.assertRaisesRegex(CommandRejected, '실제 X'):
                self.controller.dispatch(action, **args)
        self.devices.motion.request.assert_not_awaited()
        self.controller.dispatch('pp', positions={'Y': 1})
        await self.wait_for_request('system/axes/move_abs')
        self.assertEqual(self.devices.motion.request.await_args.kwargs['axes'], [0, 3])

    async def test_missing_or_malformed_idle_never_reuses_true_or_blocks_stop(self):
        for idle in (None, [], [True] * 5, [True] * 7, [True, True, 1, True, True, True]):
            self.feed()
            self.feed(idle=idle)
            self.assertIsNone(self.controller.snapshot()['virtual']['X']['motion_idle'])
            with self.assertRaisesRegex(CommandRejected, 'motion_idle'):
                self.controller.dispatch('pp', positions={'X': 1})
        self.devices.motion.request.assert_not_awaited()
        self.controller.dispatch('stop')
        await self.wait_for_request('system/axes/stop')
        self.feed(idle=[False] * 6)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')
        self.feed(valid=False)
        self.assertIsNone(self.controller.snapshot()['virtual']['X'])

    async def test_pp_uses_same_targets_and_waits_for_both_sides(self):
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('pp', positions={'X': 5, 'Z': 7})
        await self.wait_for_request('system/axes/move_abs')
        self.devices.motion.request.assert_awaited_with(
            'system/axes/move_abs', axes=[2, 1, 5, 4], positions=[5, 7, 5, 7], profile_velocity=5.0,
        )
        self.feed(positions=[0, 7, 5, 0, 0, 0])
        self.assertEqual(self.controller.state, 'Running')
        self.feed(positions=[0, 7, 5, 0, 7, 5], idle=[True] * 5 + [False])
        await asyncio.sleep(0)
        self.assertEqual(self.controller.state, 'Running')
        self.feed(positions=[0, 7, 5, 0, 7, 5])
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')

    async def test_axis_mode_waits_for_both_sync_sides_and_pp_sends_only_move_abs(self):
        self.controller.change_target_mode('Sync')
        self.feed(mode_displays=[3] * 6)
        server = self.devices.motion.request
        self.controller.dispatch('axis_mode', axes=['X'], axis_mode='pp')
        await self.wait_for_request('system/axis/mode')
        self.assertEqual(server.await_args_list, [call('system/axis/mode', axis=2, mode='pp'),
                                                 call('system/axis/mode', axis=5, mode='pp')])
        displays = [3, 3, 1, 3, 3, 3]
        self.feed(mode_displays=displays)
        await asyncio.sleep(0)
        self.assertEqual(self.controller.state, 'Running')
        displays[5] = 1
        self.feed(mode_displays=displays)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')

        server.reset_mock()
        self.controller.dispatch('axis_mode', axes=['X'], axis_mode='pp')
        self.controller.dispatch('pp', positions={'X': 5})
        await self.wait_for_request('system/axes/move_abs')
        server.assert_awaited_once_with('system/axes/move_abs', axes=[2, 5], positions=[5, 5], profile_velocity=5.0)
        self.feed(positions=[0, 0, 5, 0, 0, 5], mode_displays=displays)
        await self.controller.task
        self.assertEqual(self.controller.state, 'Ready')

    async def test_pp_rejects_mixed_modes_and_axis_mode_only_switches_the_other_side(self):
        self.controller.change_target_mode('Sync')
        self.feed(mode_displays=[1, 1, 1, 1, 1, 3])
        server = self.devices.motion.request
        with self.assertRaisesRegex(CommandRejected, '실제 X 축의 PP 모드'):
            self.controller.dispatch('pp', positions={'X': 5})
        server.assert_not_awaited()

        self.controller.dispatch('axis_mode', axes=['X'], axis_mode='pp')
        await self.wait_for_request('system/axis/mode')
        server.assert_awaited_once_with('system/axis/mode', axis=5, mode='pp')
        self.feed()
        await self.controller.task

    async def test_pp_speeds_follow_the_same_axis_order_as_positions_in_dt_and_sync(self):
        positions = {'Z': 7, 'X': 5}
        speeds = {'X': 3.5, 'Z': 10}
        for mode, indices, expected_positions, expected_speeds in (
            ('DT', [1, 2], [7, 5], [10, 3.5]),
            ('Sync', [1, 2, 4, 5], [7, 5, 7, 5], [10, 3.5, 10, 3.5]),
        ):
            with self.subTest(mode=mode):
                self.devices.motion.request.reset_mock()
                self.controller.change_target_mode(mode)
                self.controller.dispatch('pp', positions=positions, profile_velocities=speeds)
                await self.wait_for_request('system/axes/move_abs')
                self.devices.motion.request.assert_awaited_with(
                    'system/axes/move_abs', axes=indices, positions=expected_positions,
                    profile_velocities=expected_speeds,
                )
                self.feed(positions=[0, 7, 5, 0, 7, 5])
                await self.controller.task
                self.assertEqual(self.controller.state, 'Ready')

    async def test_pp_rejects_invalid_speed_or_mismatched_axes_before_motion(self):
        for speeds in ({}, {'Y': 5}, {'X': 5, 'Y': 3}, {'X': 0}, {'X': -5}, {'X': float('inf')}):
            with self.subTest(speeds=speeds), self.assertRaisesRegex(CommandRejected, 'PP 속도'):
                self.controller.dispatch('pp', positions={'X': 5}, profile_velocities=speeds)
        self.devices.motion.request.assert_not_awaited()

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
        prepare = self.devices.read_pv_limits = AsyncMock(return_value={})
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
                prepare.reset_mock()
                self.devices.motion.request.reset_mock()
                self.controller.dispatch('enable', 'Pendant', axes=axes)
                await self.wait_for_request('system/axes/enable')
                self.devices.motion.request.assert_awaited_once_with('system/axes/enable', axes=indices)
                if pendant_mode == 'Multi':
                    prepare.assert_awaited_once_with(axes, mode)
                else:
                    prepare.assert_not_awaited()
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

    async def test_failed_pv_preparation_blocks_servo_on(self):
        self.feed(statuswords=[0x23] * 6)
        self.controller.change_source('Pendant')
        self.controller.change_pendant(mode='Multi', source='Pendant')
        self.devices.read_pv_limits = AsyncMock(side_effect=RuntimeError('PV 감속값 미확인'))

        self.controller.dispatch('enable', 'Pendant', axes=('X', 'Y', 'Z'))
        await self.wait_for_request('system/axes/stop')
        self.feed(statuswords=[0x23] * 6)
        await self.controller.task

        self.assertNotIn('system/axes/enable', [entry.args[0] for entry in self.devices.motion.request.await_args_list])
        self.assertIsNone(self.controller.pv_limits)
        self.assertEqual(self.controller.state, 'Fault')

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
        self.feed(mode_displays=[3] * 6)
        await self.controller.task
        self.devices.motion.request.reset_mock()
        self.controller.dispatch('pv', 'Pendant', inputs={'X': 1, 'Y': -0.5, 'Z': 0})
        await self.wait_for_request('system/axes/stop')
        self.assertNotIn('system/axis/mode', [request.args[0] for request in self.devices.motion.request.await_args_list])
        velocity_requests = [request for request in self.devices.motion.request.await_args_list
                             if request.args[0] == 'system/axes/move_vel']
        self.assertEqual(velocity_requests, [call(
            'system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[2.5, -1.25, 0, 2.5, -1.25, 0],
        )])
        self.feed()
        await self.controller.task
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('axis 5 velocity limit exceeded', self.controller.fault)

    async def test_pendant_pv_switches_only_non_pv_targets_and_waits_for_all(self):
        controller = self.controller
        server = self.devices.motion.request
        self.devices.command_timeout = 0.25
        self.feed(statuswords=[0x23] * 6)
        controller.change_target_mode('Sync')
        controller.change_source('Pendant')
        controller.change_pendant(mode='Multi', source='Pendant')
        controller.pv_limits = dict.fromkeys(('X', 'Y', 'Z'), AxisLimits(-100, 100, 80, 1000))
        self.feed(mode_displays=[3, 3, 1, 3, 1, 3], idle=[True] * 4 + [False, True])
        with self.assertRaisesRegex(CommandRejected, '실제 Z'):
            controller.dispatch('pv', 'Pendant', inputs={'X': 1, 'Y': 0, 'Z': 0})
        server.assert_not_awaited()
        self.feed(mode_displays=[3, 3, 1, 3, 1, 3], idle=[False, False, True, False, True, False])

        async def strict_server(command, **fields):
            if command == 'system/axes/move_vel' and any(
                axis.mode_display != 3 for axis in self.devices.axis_states(('X', 'Y', 'Z'), 'Sync').values()
            ):
                raise MotionRejected('PV mode required')
            return {}

        server.side_effect = strict_server
        controller.dispatch('pv', 'Pendant', inputs={'X': 1, 'Y': 0, 'Z': 0})
        await self.wait_for_request('system/axis/mode')
        transitions = [call('system/axis/mode', axis=2, mode='pv'), call('system/axis/mode', axis=4, mode='pv')]
        self.assertEqual(server.await_args_list, transitions)
        self.feed(mode_displays=[3, 3, 3, 3, 1, 3])
        await asyncio.sleep(0)
        self.assertEqual(server.await_args_list, transitions)
        self.feed(mode_displays=[3] * 6)
        await self.wait_for_request('system/axes/move_vel')
        self.assertEqual(server.await_args_list, transitions + [
            call('system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[1, 0, 0, 1, 0, 0]),
        ])

    async def test_pendant_pv_stops_without_velocity_if_mode_cannot_be_confirmed(self):
        controller = self.controller
        server = self.devices.motion.request
        self.devices.command_timeout = 0.08
        self.feed(statuswords=[0x23] * 6)
        controller.change_source('Pendant')
        controller.change_pendant(mode='Multi', source='Pendant')
        self.feed(mode_displays=[3, 1, 3, 1, 1, 1])
        controller.pv_limits = dict.fromkeys(('X', 'Y', 'Z'), AxisLimits(-100, 100, 80, 1000))

        controller.dispatch('pv', 'Pendant', inputs={'X': 1, 'Y': 0, 'Z': 0})
        await self.wait_for_request('system/axes/stop')
        self.assertEqual(server.await_args_list, [
            call('system/axis/mode', axis=1, mode='pv'), call('system/axes/stop', axes=[2, 0, 1]),
        ])
        self.feed(mode_displays=[3, 1, 3, 1, 1, 1])
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertIn('PV 모드 전환 확인 시간 초과', controller.fault)

    async def test_pendant_pv_prepares_once_at_servo_on_and_handles_neutral_within_the_same_execution(self):
        async def request(command, **fields):
            if command == 'system/axes/status':
                metadata = {'pv_allowed': True, 'velocity_unit': 'mm/s', 'user_position_unit': 0x0100,
                            'deceleration_scale': 0.001}
                return {'axis_metadata': [metadata] * 6, 'software_position_limits': [-100, 100] * 6}
            if command == 'system/axis/param_read':
                return {'value': 1000}
            return {}

        server = self.devices.motion.request
        server.side_effect = request
        controller = self.controller
        controller.change_target_mode('Sync')
        self.feed(statuswords=[0x23] * 6)
        controller.change_source('Pendant')
        controller.change_pendant(mode='Multi', source='Pendant')
        pendant = PendantInteraction('Pendant')

        def sample(sticks=(0.0, 0.0, 0.0), *, trigger=True):
            pendant.receive(controller, (sticks, 0.0, trigger, set()), controller.operator_revision)

        def velocities():
            return [entry.kwargs['velocities'] for entry in server.await_args_list
                    if entry.args[0] == 'system/axes/move_vel']

        async def wait_for_velocities(count):
            async with asyncio.timeout(0.5):
                while len(velocities()) < count:
                    await asyncio.sleep(0.001)

        sample(trigger=False)
        sample()
        await self.wait_for_request('system/axes/enable')
        preparation_requests = [
            call('system/axes/status'),
            *(call('system/axis/param_read', axis=axis, index=0x6084, subindex=0, data_type='uint32')
              for axis in (5, 3, 4)),
            call('system/axes/enable', axes=[2, 0, 1, 5, 3, 4]),
        ]
        self.assertEqual(server.await_args_list, preparation_requests)
        pv_displays = [3] * 6
        self.feed(mode_displays=pv_displays)
        await controller.task
        server.reset_mock()

        sample((1.0, 0.0, 0.0))
        await wait_for_velocities(1)
        execution = controller.execution
        moving = [0x127] * 6

        sample()
        sample((0.0, 1.0, 0.0))
        self.feed(statuswords=moving, mode_displays=pv_displays, idle=[False] * 6)
        await wait_for_velocities(2)
        self.feed(statuswords=moving, mode_displays=pv_displays, idle=[False] * 6)
        await wait_for_velocities(3)
        self.assertIs(controller.execution, execution)

        sample()
        self.feed(statuswords=moving, mode_displays=pv_displays)
        await wait_for_velocities(4)
        self.feed(statuswords=moving, mode_displays=pv_displays)
        await asyncio.sleep(0)
        self.assertIs(controller.execution, execution)
        self.assertEqual(controller.state, 'Running')
        self.feed(mode_displays=pv_displays)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.assertEqual(velocities(), [[1, 0, 0, 1, 0, 0], [0] * 6, [0, 1, 0, 0, 1, 0], [0] * 6])
        self.assertNotIn('system/axes/stop', [entry.args[0] for entry in server.await_args_list])

        sample((0.0, 0.0, 1.0))
        self.assertIsNot(controller.execution, execution)
        self.assertEqual(controller.execution.action, 'pv')
        await wait_for_velocities(5)
        self.assertTrue(all(entry.args[0] == 'system/axes/move_vel' for entry in server.await_args_list))
        sample(trigger=False)
        await self.wait_for_request('system/axes/disable')
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.assertIsNone(controller.pv_limits)

        server.reset_mock()
        sample()
        await self.wait_for_request('system/axes/enable')
        self.assertEqual(server.await_args_list, preparation_requests)
        self.feed()
        await controller.task
        self.assertIsNotNone(controller.pv_limits)
        self.feed(authority=False)
        self.assertIsNone(controller.pv_limits)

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

    async def test_planned_restart_waits_then_checks_the_new_session_once(self):
        controller = self.controller
        controller.restart_timeout = 0.05
        motion = self.devices.motion
        motion.connection_generation = 1
        bus = {'connected': True, 'wkc_ok': True, 'axis_count': 6, 'statuswords': [0x23] * 6}
        loop = asyncio.get_running_loop()
        request_times = []

        async def request(command, **fields):
            request_times.append(loop.time())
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
        self.feed(statuswords=[0x08] * 3 + [0x23] * 3, authority=False, server_fault='Axis drive fault')
        self.assertEqual(controller.restart_status['phase'], 'reconnecting')
        self.assertEqual(motion.request.await_count, 2)
        self.feed(statuswords=[0x23] * 6, authority=False)
        await controller.task
        self.assertGreaterEqual(request_times[2] - request_times[1], controller.restart_timeout)
        self.assertEqual(controller.state, 'Ready')
        self.assertEqual(controller.restart_status, {'phase': 'complete', 'detail': '재시작 완료'})
        self.assertEqual(controller.target_mode, 'Sync')
        self.assertFalse(self.devices.authority)
        self.assertEqual([call.args[0] for call in motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart', 'system/server/status', 'system/bus/status',
        ])

    async def test_restarted_server_and_bus_can_be_healthy_while_axes_remain_faulted(self):
        controller = self.controller
        motion = self.devices.motion
        controller.restart_timeout = 0.05
        motion.connection_generation = 1

        async def request(command, **fields):
            if command == 'system/bus/status':
                return {'connected': True, 'wkc_ok': True, 'axis_count': 6,
                        'statuswords': list(self.devices.bus_statuswords)}
            if command == 'system/server/status':
                return {'initialized': True, 'runtime_state': 'normal'}
            return {}

        motion.request.side_effect = request
        self.feed(statuswords=[0x23] * 6)
        controller.change_target_mode('Sync')
        controller.dispatch('restart_server')
        await self.wait_for_request('system/server/restart')
        controller.disconnected('TCP 종료')
        motion.connection_generation = 2
        faulted_words = [0x08] * 3 + [0x23] * 3
        self.feed(statuswords=faulted_words, authority=False, server_fault='Axis drive fault')
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.target_mode, 'Sync')
        self.assertFalse(self.devices.authority)
        self.assertEqual(controller.restart_status, {'phase': 'complete', 'detail': '재시작 완료'})
        self.assertIn('Axis Index 0 Fault', controller.fault)
        self.assertIn('Axis drive fault', controller.fault)
        self.assertEqual([call.args[0] for call in motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart', 'system/server/status', 'system/bus/status',
        ])

        self.feed(statuswords=faulted_words)
        controller.dispatch('recover')
        await self.wait_for_request('system/axes/fault_reset')
        self.assertEqual(motion.request.await_args.args, ('system/axes/fault_reset',))
        self.assertCountEqual(motion.request.await_args.kwargs['axes'], [0, 1, 2])
        self.feed(statuswords=[0x23] * 6)
        await controller.task
        self.assertEqual(controller.state, 'Ready')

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
        self.assertIn('새 Motion Server 연결 미확인', controller.fault)
        self.assertEqual([call.args[0] for call in self.devices.motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart',
        ])

    async def test_restart_fails_if_bus_has_not_recovered(self):
        controller = self.controller
        controller.restart_timeout = 0.05
        motion = self.devices.motion
        motion.connection_generation = 1

        async def request(command, **fields):
            if command == 'system/bus/status':
                return {'connected': True, 'wkc_ok': motion.connection_generation == 1,
                        'axis_count': 6, 'statuswords': [0x23] * 6}
            if command == 'system/server/status':
                return {'initialized': True, 'runtime_state': 'normal'}
            return {}

        motion.request.side_effect = request
        self.feed(statuswords=[0x23] * 6)
        controller.dispatch('restart_server')
        await self.wait_for_request('system/server/restart')
        controller.disconnected('TCP 종료')
        motion.connection_generation = 2
        self.feed(valid=False, authority=False)
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.restart_status['phase'], 'failed')
        self.assertIn('정상 EtherCAT 버스 상태 미확인', controller.fault)
        self.assertEqual([call.args[0] for call in motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart', 'system/server/status', 'system/bus/status',
        ])

    async def test_recovery_restart_sends_without_bus_feedback_and_waits_for_a_safe_new_session(self):
        controller = self.controller
        controller.restart_timeout = 0.05
        motion = self.devices.motion
        motion.connection_generation = 1
        controller.change_target_mode('Sync')
        self.feed(valid=False, runtime_state='bus_disconnected', authority=False)
        self.assertEqual(controller.state, 'Fault')
        self.assertTrue(controller.snapshot()['diagnostics']['restart_recovery'])
        with self.assertRaisesRegex(CommandRejected, '제어권'):
            controller.dispatch('restart_server_recovery')
        self.feed(valid=False, runtime_state='bus_disconnected')
        with self.assertRaisesRegex(CommandRejected, '유효한 버스 피드백'):
            controller.dispatch('restart_server')
        self.assertEqual(controller.snapshot()['diagnostics']['restart_blockers'], [])

        async def request(command, **fields):
            if command == 'system/bus/status':
                if motion.connection_generation == 1:
                    return {'connected': False, 'runtime_state': 'bus_disconnected'}
                return {'connected': True, 'wkc_ok': True, 'axis_count': 6, 'statuswords': [0x23] * 6}
            if command == 'system/server/status':
                return {'initialized': True, 'runtime_state': 'normal'}
            return {}

        motion.request.side_effect = request
        controller.set_operator(None)
        controller.dispatch('restart_server_recovery')
        await self.wait_for_request('system/server/restart')
        self.assertEqual(controller.state, 'Init')
        with self.assertRaises(CommandRejected):
            controller.dispatch('initialize')
        motion.connected = False
        controller.disconnected('TCP 종료')
        motion.connected = True
        motion.connection_generation = 2
        self.feed(statuswords=[0x23] * 6, authority=False)
        await controller.task
        self.assertEqual(controller.state, 'Ready')
        self.assertEqual(controller.restart_status, {'phase': 'complete', 'detail': '재시작 완료'})
        self.assertEqual(controller.target_mode, 'Sync')
        self.assertFalse(self.devices.authority)
        self.assertEqual([entry.args[0] for entry in motion.request.await_args_list], [
            'system/bus/status', 'system/server/restart', 'system/server/status', 'system/bus/status',
        ])

    async def test_recovery_restart_rechecks_bus_and_rejects_unconfirmed_fault(self):
        controller = self.controller
        with self.assertRaisesRegex(CommandRejected, '복구 재시작'):
            controller.dispatch('restart_server_recovery')
        self.feed(valid=False)
        with self.assertRaisesRegex(CommandRejected, '복구 재시작'):
            controller.dispatch('restart_server_recovery')
        self.feed(valid=False, runtime_state='bus_disconnected')
        self.devices.motion.request.return_value = {'connected': True, 'runtime_state': 'normal'}
        controller.dispatch('restart_server_recovery')
        await controller.task
        self.devices.motion.request.assert_awaited_once_with('system/bus/status')
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.restart_status['phase'], 'failed')

    async def test_recovery_restart_keeps_fault_if_servo_is_on_after_initialization(self):
        controller = self.controller
        motion = self.devices.motion
        controller.restart_timeout = 0.05
        motion.connection_generation = 1
        self.feed(valid=False, runtime_state='initialization_error')
        words = [0x23] * 5 + [0x27]

        async def request(command, **fields):
            if command == 'system/bus/status':
                if motion.connection_generation == 1:
                    return {'connected': False, 'runtime_state': 'initialization_error'}
                return {'connected': True, 'wkc_ok': True, 'axis_count': 6, 'statuswords': words}
            if command == 'system/server/status':
                return {'initialized': True, 'runtime_state': 'normal'}
            return {}

        motion.request.side_effect = request
        controller.dispatch('restart_server_recovery')
        await self.wait_for_request('system/server/restart')
        motion.connection_generation = 2
        self.feed(statuswords=words, authority=False)
        await controller.task
        self.assertEqual(controller.state, 'Fault')
        self.assertEqual(controller.restart_status, {'phase': 'complete', 'detail': '재시작 완료'})
        self.assertIn('Axis Index 5 Servo On', controller.fault)
        with self.assertRaises(CommandRejected):
            controller.dispatch('pp', positions={'X': 1})
