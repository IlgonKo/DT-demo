import asyncio
import unittest
from unittest.mock import AsyncMock, Mock

from orchestrator.core.system_controller import CommandRejected, SystemController
from orchestrator.devices.device_manager import DeviceManager
from orchestrator.interfaces.motion_server.client import MotionRejected


class SyncRoutingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.devices = DeviceManager(
            {'X1': 2, 'Y': 0, 'Z': 1}, physical_mapping={'X1': 5, 'Y': 3, 'Z': 4},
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

    def feed(self, *, positions=None, statuswords=None, valid=True):
        self.controller.receive_feedback({
            'process_data_valid': valid,
            'server_health': {'initialized': True},
            'command_authority': {'owned_by_this_client': True},
            'actual_positions': [0] * 6 if positions is None else positions,
            'actual_velocities': [0] * 6,
            'statuswords': [0x27] * 6 if statuswords is None else statuswords,
        })

    async def wait_for_request(self, command):
        async with asyncio.timeout(0.5):
            while not any(call.args[0] == command
                          for call in self.devices.motion.request.await_args_list):
                await asyncio.sleep(0.001)

    async def test_sync_requires_fresh_stopped_feedback_for_each_side(self):
        self.feed(statuswords=[0x27] * 5 + [0x127])
        with self.assertRaisesRegex(CommandRejected, '실제 X1 정지 미확인'):
            self.controller.change_target_mode('Sync')
        self.feed(positions=[0] * 5 + [None])
        with self.assertRaisesRegex(CommandRejected, '실제 X1 필수 피드백'):
            self.controller.change_target_mode('Sync')
        self.assertEqual(self.controller.target_mode, 'DT')
        self.devices.motion.request.assert_not_awaited()

    async def test_pp_uses_same_targets_and_waits_for_both_sides(self):
        self.controller.change_target_mode('Sync')
        self.controller.dispatch('pp', positions={'X1': 5, 'Z': 7})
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
        self.assertIn('실제 X1 필수 피드백', self.controller.fault)

    async def test_sync_pv_sends_the_same_requested_speed_and_stops_after_rejection(self):
        async def request(command, **fields):
            if command == 'system/axes/move_vel' and any(fields['velocities']):
                raise MotionRejected('axis 5 velocity limit exceeded')
            return {}

        self.devices.motion.request.side_effect = request
        self.controller.change_target_mode('Sync')
        self.controller.change_source('Pendant')
        self.controller.dispatch('pv', 'Pendant', inputs={'X1': 1, 'Y': -0.5, 'Z': 0})
        await self.wait_for_request('system/axes/move_vel')
        self.devices.motion.request.assert_awaited_with(
            'system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[0] * 6,
        )
        self.feed()
        await self.wait_for_request('system/axes/stop')
        self.devices.motion.request.assert_any_await(
            'system/axes/move_vel', axes=[2, 0, 1, 5, 3, 4], velocities=[10, -5, 0, 10, -5, 0],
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
