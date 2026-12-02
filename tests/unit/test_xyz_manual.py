import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, call

from orchestrator.devices.device_manager import AxisLimits, AxisState, DeviceManager
from orchestrator.operations.manual_controller import Execution, ManualController, PvAxisLimitState


class PvLimitTest(unittest.TestCase):
    limits = AxisLimits(-100.0, 100.0, 80.0, 1000.0)

    def test_slows_at_both_limits_and_holds_the_cap_after_feedback_speed_falls(self):
        for direction in (1, -1):
            with self.subTest(direction=direction):
                limit = PvAxisLimitState()
                cases = [
                    (79.9, 50, 50, 50, 50),
                    (80.0, 50, 50, 50, 5),
                    (81.0, 5, 50, 5, 5),
                    (82.0, 5, 2, 5, 2),
                    (83.0, 2, 50, 2, 5),
                ]
                for position, actual, request, previous, expected in cases:
                    feedback = AxisState(direction * position, direction * actual, 0x100)
                    self.assertEqual(limit.velocity(direction * request, feedback, self.limits,
                                                    direction * previous, stopped=False), direction * expected)

    def test_new_request_near_limit_never_starts_at_full_speed(self):
        for position, expected in ((79.9, 50), (80.0, 5), (95.8, 0)):
            with self.subTest(position=position):
                self.assertEqual(PvAxisLimitState().velocity(50, AxisState(position, 0, 0),
                                                             self.limits, 0, stopped=True), expected)

    def test_stop_takes_priority_and_waits_for_new_reverse_after_neutral(self):
        limit = PvAxisLimitState()
        moving = AxisState(84, 50, 0x100)
        self.assertEqual(limit.velocity(50, moving, self.limits, 50, stopped=False), 0)
        limit.observe_input(0, stopped=False)
        stopped = AxisState(95.8, 0, 0)
        self.assertEqual(limit.velocity(50, stopped, self.limits, 0, stopped=True), 0)
        self.assertEqual(limit.velocity(-50, stopped, self.limits, 0, stopped=True), 0)
        limit.observe_input(0, stopped=True)
        limit.observe_input(50, stopped=True)
        self.assertEqual(limit.velocity(-50, stopped, self.limits, 0, stopped=True), 0)
        limit.observe_input(0, stopped=True)
        self.assertEqual(limit.velocity(-50, stopped, self.limits, 0, stopped=True), -50)


class AxisGroupTest(unittest.IsolatedAsyncioTestCase):
    async def test_common_stop_includes_all_mapped_axes(self):
        devices = DeviceManager({'X': 4, 'Y': 2, 'Z': 5})
        devices.motion = Mock(request=AsyncMock())
        await devices.stop(('X', 'Y', 'Z'))
        devices.motion.request.assert_awaited_once_with('system/axes/stop', axes=[4, 2, 5])

    async def test_pp_waits_for_every_selected_axis(self):
        devices = DeviceManager({'X': 1, 'Y': 0, 'Z': 2})
        devices.motion = Mock(request=AsyncMock())
        wait_for_feedback = AsyncMock()
        manual = ManualController(devices, wait_for_feedback, 0.5)
        await manual.execute(Execution('pp', 'HMI', axes=('X', 'Z')),
                             {'positions': {'X': 5, 'Z': 7}})
        devices.motion.request.assert_awaited_with(
            'system/axes/move_abs', axes=[1, 2], positions=[5, 7], profile_velocity=5.0)
        names, complete = wait_for_feedback.await_args.args
        self.assertEqual(names, ('X', 'Z'))
        self.assertFalse(complete({('virtual', 'X'): AxisState(5, 0, 0),
                                   ('virtual', 'Z'): AxisState(7, 1, 0x100)}))
        self.assertTrue(complete({('virtual', 'X'): AxisState(5, 0, 0),
                                  ('virtual', 'Z'): AxisState(7, 0, 0)}))


class SyncPvTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.devices = DeviceManager({'X': 0}, pv_bounds={'X': [-2, 2]}, physical_mapping={'X': 1})
        metadata = {'pv_allowed': True, 'velocity_unit': 'mm/s', 'user_position_unit': 0x0100,
                    'deceleration_scale': 0.0001}
        self.status = {'axis_metadata': [metadata, metadata],
                       'software_position_limits': [-1, 1, -20, 20],
                       'profile_settings': [0, 0, 1000, 0, 0, 0, 0, 0],
                       'motion_limits': [5, -5, 1000, 1000, 5, -5, 1000, 1000]}
        self.execution = Execution('pv', 'Pendant', axes=('X',), inputs={'X': 1}, target_mode='Sync')

    async def test_sync_uses_physical_limits_and_feedback_and_sends_same_speed_to_both_axes(self):
        async def reply(command, **fields):
            if command == 'system/axes/status':
                return self.status
            if command == 'system/axis/param_read':
                return {'value': 1000}
            return {}

        self.devices.motion = Mock(request=AsyncMock(side_effect=reply))
        samples = iter([
            (-15, 0, 1, False),
            (-10, 50, 1, True),
            (9, 5, 1, True),
            (16, 5, 1, True),
            (16, 0, 0, True),
            (16, 0, -1, True),
        ])

        async def wait_feedback(names, predicate, *, after, target_mode):
            self.assertEqual(target_mode, 'Sync')
            sample = next(samples, None)
            if sample is None:
                raise asyncio.CancelledError
            position, velocity, direction, virtual_moving = sample
            self.devices.update({'process_data_valid': True, 'server_health': {'initialized': True},
                                 'actual_positions': [0.95, position], 'actual_velocities': [0, velocity],
                                 'statuswords': [0x127 if virtual_moving else 0x27, 0x127 if velocity else 0x27]})
            manual.observe_pv_input('Sync', {'X': direction})
            self.execution.inputs['X'] = direction

        manual = ManualController(self.devices, wait_feedback, 0.5)
        with self.assertRaises(asyncio.CancelledError):
            await manual.run_pv(self.execution, 50)
        self.assertEqual(manual.pv_limit_states['Sync', 'X'].stop_direction, 1)

        samples = iter([
            (16, 0, -1, False),
            (16, 0, 0, False),
            (16, 0, -1, False),
        ])
        with self.assertRaises(asyncio.CancelledError):
            await manual.run_pv(self.execution, 50)

        calls = self.devices.motion.request.await_args_list
        self.assertEqual(calls[:2], [call('system/axes/status'),
                                    call('system/axis/param_read', axis=1, index=0x6084,
                                         subindex=0, data_type='uint32')])
        commands = [entry.kwargs for entry in calls if entry.args[0] == 'system/axes/move_vel']
        self.assertTrue(all(command['axes'] == [0, 1] for command in commands))
        speeds = [command['velocities'] for command in commands]
        self.assertEqual(speeds, [[0, 0], [50, 50], [5, 5], [0, 0], [0, 0], [-50, -50]])

    async def test_sync_does_not_send_velocity_with_unconfirmed_physical_deceleration(self):
        self.devices.motion = Mock(request=AsyncMock(side_effect=[self.status, {'value': 0}]))
        manual = ManualController(self.devices, AsyncMock(), 0.5)

        with self.assertRaisesRegex(RuntimeError, '실제 X.*감속값'):
            await manual.run_pv(self.execution, 50)

        self.assertEqual(self.devices.motion.request.await_count, 2)
