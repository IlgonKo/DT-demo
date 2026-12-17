import asyncio
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

from orchestrator.app import lifespan
from orchestrator.core.system_controller import MotionTimeouts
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
        devices.motion.request.assert_awaited_once_with(
            'system/axes/move_abs', axes=[1, 2], positions=[5, 7], profile_velocity=5.0)
        names, complete = wait_for_feedback.await_args.args
        self.assertEqual(names, ('X', 'Z'))
        self.assertFalse(complete({('virtual', 'X'): AxisState(5, 0, 0),
                                   ('virtual', 'Z'): AxisState(7, 1, 0x100)}))
        self.assertFalse(complete({('virtual', 'X'): AxisState(5, 0, 0, motion_idle=True),
                                   ('virtual', 'Z'): AxisState(7, 0, 0, motion_idle=False)}))
        self.assertTrue(complete({('virtual', 'X'): AxisState(5, 0, 0, motion_idle=True),
                                  ('virtual', 'Z'): AxisState(7, 0, 0, motion_idle=True)}))

    async def test_pv_sends_zero_when_one_axis_returns_to_neutral(self):
        devices = DeviceManager({'X': 0, 'Y': 1})
        devices.motion = Mock(request=AsyncMock())
        limits = {
            name: AxisLimits(-100, 100, 80, 1000) for name in ('X', 'Y')
        }
        execution = Execution('pv', 'Pendant', axes=('X', 'Y'), inputs={'X': 1, 'Y': 0.5})
        feedback = {'process_data_valid': True, 'server_health': {'initialized': True},
                    'actual_positions': [0, 0], 'actual_velocities': [0, 0],
                    'statuswords': [0x27, 0x27], 'mode_displays': [3, 3]}
        devices.update(feedback)

        async def wait_feedback(*args, **kwargs):
            if not execution.inputs['X']:
                raise asyncio.CancelledError
            execution.inputs = {'X': 0, 'Y': 0.5}
            devices.update(feedback)

        manual = ManualController(devices, wait_feedback, 0.5)
        with self.assertRaises(asyncio.CancelledError):
            await manual.run_pv(execution, 10, limits)

        self.assertEqual(devices.motion.request.await_args_list, [
            call('system/axes/move_vel', axes=[0, 1], velocities=[10, 5]),
            call('system/axes/move_vel', axes=[0, 1], velocities=[0, 5]),
        ])


class StartupSettingsTest(unittest.IsolatedAsyncioTestCase):
    async def test_startup_settings_reach_the_pv_setpoints(self):
        app = SimpleNamespace(state=SimpleNamespace())
        with TemporaryDirectory() as directory, patch.dict(
            os.environ, {'DT_PV_APPROACH_SPEED_MM_S': '7'}, clear=True
        ), patch(
            'orchestrator.app.MotionServerInterface.run', new_callable=AsyncMock
        ), patch(
            'orchestrator.app.ENV_FILE', Path(directory) / '.env'
        ) as env_file:
            env_file.write_text(
                'DT_MOTION_HOST=127.0.0.1\nDT_MOTION_PORT=15005\n'
                'DT_PV_APPROACH_SPEED_MM_S=4\nDT_PV_APPROACH_MARGIN_MM=2\n'
                'DT_PV_STOP_MARGIN_MM=1\nDT_PV_REACTION_SECONDS=0.1\n'
                'DT_HMI_PERIOD_MS=80\nDT_HMI_MISSED_FRAMES=4\n',
                encoding='utf-8-sig',
            )
            async with lifespan(app):
                controller = app.state.controller
                self.assertEqual(controller.motion_timeouts, MotionTimeouts(30, 30, 5, 5, 120))
                self.assertEqual(controller.restart_timeout, 15)
                manual = controller.manual
                devices = manual.devices
                self.assertEqual((devices.motion.host, devices.motion.port), ('127.0.0.1', 15005))
                self.assertEqual((app.state.period, app.state.missed_frames), (0.08, 4))
                limits = {'X': AxisLimits(-100, 100, 80, 1000)}
                devices.motion.request = AsyncMock()
                samples = iter(((0, 0), (85, 50), (91.1, 50), (98.4, 7)))

                async def wait_feedback(*args, **kwargs):
                    sample = next(samples, None)
                    if sample is None:
                        raise asyncio.CancelledError
                    position, velocity = sample
                    devices.update({'process_data_valid': True, 'server_health': {'initialized': True},
                                    'actual_positions': [position], 'actual_velocities': [velocity],
                                    'statuswords': [0x127 if velocity else 0x27], 'mode_displays': [3]})

                await wait_feedback()
                manual.wait_feedback = wait_feedback
                with self.assertRaises(asyncio.CancelledError):
                    await manual.run_pv(Execution('pv', 'Pendant', axes=('X',), inputs={'X': 1}), 50, limits)
                speeds = [entry.kwargs['velocities'] for entry in devices.motion.request.await_args_list
                          if entry.args[0] == 'system/axes/move_vel']
                self.assertEqual(speeds, [[50], [7], [0]])

    async def test_motion_timeouts_from_env_are_applied_to_the_individual_operations(self):
        app = SimpleNamespace(state=SimpleNamespace())
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True), patch(
            'orchestrator.app.MotionServerInterface.run', new_callable=AsyncMock
        ), patch('orchestrator.app.ENV_FILE', Path(directory) / '.env') as env_file:
            env_file.write_text(
                'DT_MOTION_HOST=127.0.0.1\nDT_PP_SECONDS=41.5\nDT_HOMING_SECONDS=52\n'
                'DT_LOADER_SECONDS=6.5\nDT_SERVO_ON_SECONDS=7\nDT_STATE_ALIGNMENT_SECONDS=135\n'
                'DT_RESTART_SECONDS=45\n',
                encoding='utf-8',
            )
            async with lifespan(app):
                controller = app.state.controller
                self.assertEqual(controller.restart_timeout, 45)
                controller.execute_axes_or_manual = AsyncMock()
                loop = asyncio.get_running_loop()
                for action, expected in (('pp', 41.5), ('home', 52), ('loader', 6.5), ('enable', 7)):
                    with self.subTest(action=action), patch.object(asyncio, 'timeout_at',
                                                                  wraps=asyncio.timeout_at) as timeout_at:
                        started_at = loop.time()
                        controller.start(Execution(action, 'HMI'), {})
                        await controller.task
                        timeout_at.assert_called_once()
                        deadline = timeout_at.call_args.args[0]
                        self.assertGreaterEqual(deadline, started_at + expected)
                        self.assertLessEqual(deadline, loop.time() + expected)
                controller.setup.align = AsyncMock(return_value={})
                controller.setup_operation = {'action': 'alignment', 'phase': 'running'}
                with patch.object(asyncio, 'timeout', wraps=asyncio.timeout) as timeout:
                    controller.start(Execution('alignment', 'HMI'), {'axis': None, 'side': None})
                    await controller.task
                    timeout.assert_called_once_with(135)
                self.assertEqual(controller.setup_operation['phase'], 'complete')

    async def test_startup_rejects_invalid_settings(self):
        app = SimpleNamespace(state=SimpleNamespace())
        with TemporaryDirectory() as directory, patch('orchestrator.app.ENV_FILE', Path(directory) / '.env'):
            for name, value in (('DT_PV_APPROACH_SPEED_MM_S', '0'), ('DT_PV_APPROACH_MARGIN_MM', '-1'),
                                ('DT_PV_STOP_MARGIN_MM', 'nan'), ('DT_PV_REACTION_SECONDS', 'bad'),
                                ('DT_PP_SECONDS', '0'), ('DT_HOMING_SECONDS', 'nan'), ('DT_LOADER_SECONDS', '-1'),
                                ('DT_SERVO_ON_SECONDS', 'inf'), ('DT_STATE_ALIGNMENT_SECONDS', 'bad')):
                with self.subTest(name=name), patch.dict(os.environ, {name: value}, clear=True):
                    with self.assertRaisesRegex(ValueError, name):
                        async with lifespan(app):
                            self.fail('Invalid configuration was accepted')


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
                                 'statuswords': [0x127 if virtual_moving else 0x27, 0x127 if velocity else 0x27],
                                 'mode_displays': [3, 3]})
            manual.observe_pv_input('Sync', {'X': direction})
            self.execution.inputs['X'] = direction

        limits = await self.devices.read_pv_limits(('X',), 'Sync')
        manual = ManualController(self.devices, wait_feedback, 0.5)
        await wait_feedback(('X',), lambda _: True, after=self.devices.version, target_mode='Sync')
        with self.assertRaises(asyncio.CancelledError):
            await manual.run_pv(self.execution, 50, limits)
        self.assertEqual(manual.pv_limit_states['Sync', 'X'].stop_direction, 1)

        samples = iter([
            (16, 0, -1, False),
            (16, 0, 0, False),
            (16, 0, -1, False),
        ])
        with self.assertRaises(asyncio.CancelledError):
            await manual.run_pv(self.execution, 50, limits)

        calls = self.devices.motion.request.await_args_list
        self.assertEqual(calls[:2], [call('system/axes/status'),
                                    call('system/axis/param_read', axis=1, index=0x6084,
                                         subindex=0, data_type='uint32')])
        commands = [entry.kwargs for entry in calls if entry.args[0] == 'system/axes/move_vel']
        self.assertTrue(all(command['axes'] == [0, 1] for command in commands))
        speeds = [command['velocities'] for command in commands]
        self.assertEqual(speeds, [[50, 50], [5, 5], [0, 0], [-50, -50]])

    async def test_sync_does_not_send_velocity_with_unconfirmed_physical_deceleration(self):
        self.devices.motion = Mock(request=AsyncMock(side_effect=[self.status, {'value': 0}]))

        with self.assertRaisesRegex(RuntimeError, '실제 X.*감속값'):
            await self.devices.read_pv_limits(('X',), 'Sync')

        self.assertEqual(self.devices.motion.request.await_count, 2)

    async def test_sync_checks_virtual_axis_pv_support_before_sending_velocity(self):
        metadata = self.status['axis_metadata']
        status = self.status | {'axis_metadata': [metadata[0] | {'pv_allowed': False}, metadata[1]]}
        self.devices.motion = Mock(request=AsyncMock(return_value=status))

        with self.assertRaisesRegex(RuntimeError, '가상 X.*PV 지원'):
            await self.devices.read_pv_limits(('X',), 'Sync')

        self.devices.motion.request.assert_awaited_once_with('system/axes/status')
