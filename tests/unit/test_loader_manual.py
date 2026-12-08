import asyncio
import unittest
from unittest.mock import AsyncMock, Mock

from orchestrator.core.system_controller import CommandRejected, SystemController
from orchestrator.devices.device_manager import AXES, DeviceManager, LoaderMapping, LoaderState
from orchestrator.interfaces.motion_server.client import MotionRejected


class LoaderStateTest(unittest.TestCase):
    def test_stopped_requires_outputs_off_or_the_energized_end_position(self):
        for sensors, outputs, expected in (
            ((False, False), (False, False), True),
            ((True, False), (True, False), True),
            ((False, True), (False, True), True),
            ((False, False), (False, True), False),
            ((True, False), (False, True), False),
            ((False, True), (True, False), False),
            ((True, False), (True, True), False),
            ((True, True), (False, False), False),
        ):
            with self.subTest(sensors=sensors, outputs=outputs):
                self.assertEqual(LoaderState(*sensors, *outputs).stopped, expected)


class LoaderTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        task = self.controller.task
        self.controller.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, sensors=(True, False), coils=(False, False), valid=True, *, enabled=False):
        self.controller.receive_feedback({
            'process_data_valid': valid,
            'server_health': {'initialized': True},
            'command_authority': {'owned_by_this_client': True},
            'actual_positions': [0.0, 0.0, 0.0],
            'actual_velocities': [0.0, 0.0, 0.0],
            'statuswords': [0x27 if enabled else 0x23, 0x23, 0x23],
            'io': {'devices': [{'id': 'io0', 'modules': [
                {'slot': 1, 'inputs': {'digital': sensors}},
                {'slot': 2, 'outputs': {'digital': coils}},
            ]}]},
        })

    async def await_requests(self, count):
        async with asyncio.timeout(0.1):
            while self.devices.motion.request.await_count < count:
                await asyncio.sleep(0)


class LoaderManualTest(LoaderTestCase):
    def setUp(self):
        self.devices = DeviceManager(
            dict(zip(AXES, range(3))),
            loader_mapping=LoaderMapping('io0', 1, 2, 0, 1, 1, 0, True),
        )
        self.devices.motion = Mock(connected=True, request=AsyncMock())
        self.controller = SystemController(self.devices, stop_timeout=0.15)
        self.controller.connect_source('HMI')
        self.controller.set_operator('HMI')
        self.feed()

    async def test_restart_reports_valve_outputs_separately_from_loader_stop(self):
        self.feed(coils=(False, True))
        self.assertTrue(self.devices.loader.stopped)
        self.assertEqual(self.controller.snapshot()['diagnostics']['restart_blockers'],
                         ['가상 Loader 밸브 출력 OFF 필요'])

        self.feed(coils=())
        self.assertEqual(self.controller.snapshot()['diagnostics']['restart_blockers'],
                         ['가상 Loader I/O 피드백 미확인'])

        self.feed()
        self.assertEqual(self.controller.snapshot()['diagnostics']['restart_blockers'], [])

    async def test_loader_holds_direction_through_completion_and_changes_on_next_move(self):
        with self.assertRaises(CommandRejected):
            self.controller.dispatch('loader', 'Pendant', direction='opposite')
        self.controller.dispatch('loader', direction='opposite')
        await self.await_requests(1)
        request = self.devices.motion.request
        request.assert_awaited_once_with('system/io/output_write', io='io0', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': True},
        ])
        self.feed(sensors=(False, False), coils=(True, False))
        self.assertEqual(self.controller.state, 'Running')
        self.feed(sensors=(False, True))
        await asyncio.sleep(0)
        self.assertEqual(self.controller.state, 'Running')
        self.feed(sensors=(False, True), coils=(True, False))
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertTrue(self.devices.loader.opposite_output)
        self.assertEqual(request.await_count, 1)

        self.controller.dispatch('loader', direction='opposite')
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(request.await_count, 1)

        self.controller.dispatch('loader', direction='initial')
        await self.await_requests(2)
        request.assert_awaited_with('system/io/output_write', io='io0', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': True},
        ])
        self.feed(coils=(False, True))
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertTrue(self.devices.loader.initial_output)
        self.assertEqual(request.await_count, 2)

    async def test_common_stop_cancels_loader_and_waits_for_both_outputs_off(self):
        self.controller.dispatch('loader', direction='opposite')
        await self.await_requests(1)
        self.feed(sensors=(False, False), coils=(True, False))
        move = self.controller.task
        self.controller.dispatch('stop', 'Pendant')
        await self.await_requests(3)
        await asyncio.gather(move, return_exceptions=True)
        self.assertTrue(move.cancelled())
        self.devices.motion.request.assert_any_await('system/axes/stop', axes=[0, 1, 2])
        self.assertEqual(self.controller.loader_stop_confirmation, 'pending')
        self.feed(sensors=(False, False), coils=(True, False))
        await asyncio.sleep(0)
        self.assertEqual(self.controller.state, 'Running')
        self.feed(sensors=(False, False))
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.loader_stop_confirmation, 'confirmed')
        self.assertEqual(self.devices.motion.request.await_count, 3)

    async def test_stop_clears_held_output_at_an_endpoint(self):
        self.feed(coils=(False, True))
        self.controller.dispatch('stop')
        await self.await_requests(2)
        self.devices.motion.request.assert_any_await('system/io/output_write', io='io0', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': False},
        ])
        self.feed(coils=(False, True))
        await asyncio.sleep(0)
        self.assertEqual(self.controller.loader_stop_confirmation, 'pending')
        self.feed()
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.loader_stop_confirmation, 'confirmed')

    async def test_stop_times_out_but_fault_reset_allows_manual_end_position_recovery(self):
        self.feed(sensors=(False, False))
        self.assertEqual(self.controller.state, 'Ready')
        self.controller.dispatch('stop')
        await self.await_requests(2)
        self.feed(sensors=(False, False), coils=(True, False))
        await asyncio.wait_for(self.controller.task, 0.5)
        self.assertEqual(self.controller.state, 'Fault')
        self.assertEqual(self.controller.loader_stop_confirmation, 'unconfirmed')
        self.controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(sensors=(False, False))
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertIsNone(self.controller.fault)
        self.assertEqual(self.controller.loader_stop_confirmation, 'confirmed')

        self.controller.dispatch('enable')
        await self.await_requests(3)
        self.devices.motion.request.assert_awaited_with('system/axes/enable', axes=[0])
        self.feed(sensors=(False, False), enabled=True)
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')

        self.controller.dispatch('loader', direction='opposite')
        await self.await_requests(4)
        self.feed(sensors=(False, True), coils=(True, False), enabled=True)
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertEqual(self.controller.stop_unconfirmed, [])
        self.devices.motion.request.assert_awaited_with('system/io/output_write', io='io0', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 1, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 0, 'value': True},
        ])

    async def test_partial_io_response_identifies_both_outputs(self):
        self.devices.motion.request.side_effect = MotionRejected(
            'operation completed for some targets', code='PARTIAL_FAILURE', details={
                'succeeded': [{'io': 'io0', 'slot': 2, 'channel': 1}],
                'failed': [{
                    'target': {'io': 'io0', 'slot': 2, 'channel': 0},
                    'failure': {'message': 'write failed'},
                }],
            },
        )
        with self.assertRaisesRegex(MotionRejected, 'channel 1.*channel 0.*write failed'):
            await self.devices.command_loader('opposite')

    async def test_loader_completion_timeout_can_be_reset_with_both_outputs_off(self):
        self.controller.dispatch('loader', direction='opposite')
        move = self.controller.task
        await self.await_requests(1)
        self.feed(sensors=(False, False), coils=(True, False))
        self.assertEqual(self.controller.state, 'Running')
        await asyncio.wait_for(move, 6)
        await self.await_requests(3)
        self.feed(sensors=(False, False))
        await asyncio.wait_for(self.controller.task, 0.5)
        self.assertEqual(self.controller.state, 'Fault')
        self.assertIn('이동 완료 확인 시간 초과', self.controller.fault)

        self.controller.dispatch('recover')
        await asyncio.sleep(0)
        self.feed(sensors=(False, False))
        await asyncio.wait_for(self.controller.task, 0.1)
        self.assertEqual(self.controller.state, 'Ready')
        self.assertIsNone(self.controller.fault)


class TwoLoaderTest(LoaderTestCase):
    def setUp(self):
        self.devices = DeviceManager(dict(zip(AXES, range(3))), loader_pairs={
            'Loader1': {'virtual': LoaderMapping('io0', 1, 2, 0, 1, 1, 0, True)},
            'Loader2': {'virtual': LoaderMapping('io0', 1, 2, 2, 3, 3, 2, True)},
        })
        self.devices.motion = Mock(connected=True, request=AsyncMock())
        self.controller = SystemController(self.devices, stop_timeout=0.3)
        self.controller.connect_source('HMI')
        self.controller.connect_source('Pendant')
        self.controller.set_operator('HMI')
        self.feed()

    def feed(self, sensors=(True, False), coils=(False, False), valid=True, *,
             second_sensors=(True, False), second_coils=(False, False)):
        super().feed((*sensors, *second_sensors), (*coils, *second_coils), valid)

    async def test_setup_distinguishes_unmapped_side_and_valid_off_sensors(self):
        self.feed(second_sensors=(False, False))
        setup = self.controller.snapshot()['device_setup']
        loader2 = next(device for device in setup['devices'] if device['name'] == 'Loader2')
        self.assertEqual(loader2['virtual']['mapping']['initial_sensor'], 2)
        self.assertTrue(loader2['virtual']['feedback_valid'])
        self.assertTrue(loader2['virtual']['stopped'])
        self.assertIsNone(loader2['virtual']['fault'])
        self.assertIsNone(loader2['physical']['mapping'])
        self.assertIn('실제 Loader1 매핑 누락', setup['sync_blockers'])
        self.assertIn('실제 Loader2 매핑 누락', setup['sync_blockers'])
        self.assertNotIn('가상 Loader2 정지 미확인', setup['sync_blockers'])
        with self.assertRaises(CommandRejected) as error:
            self.controller.change_target_mode('Sync')
        self.assertEqual(str(error.exception), ', '.join(setup['sync_blockers']))
        self.devices.motion.request.assert_not_awaited()

    async def test_selected_pendant_loader_and_common_stop_address_all_outputs(self):
        self.controller.change_source('Pendant')
        self.controller.change_pendant(loader='Loader2', source='Pendant')
        self.controller.dispatch('loader', source='Pendant', direction='opposite')
        await self.await_requests(1)
        request = self.devices.motion.request
        request.assert_awaited_once_with('system/io/output_write', io='io0', writes=[
            {'slot': 2, 'kind': 'digital', 'channel': 3, 'value': False},
            {'slot': 2, 'kind': 'digital', 'channel': 2, 'value': True},
        ])
        self.feed(second_sensors=(False, True), second_coils=(True, False))
        await self.controller.task
        self.assertTrue(self.devices.loaders['virtual', 'Loader2'].opposite_output)
        self.assertTrue(self.devices.loaders['virtual', 'Loader1'].outputs_off)
        self.controller.dispatch('stop')
        await self.await_requests(4)
        writes = [entry.kwargs['writes'] for entry in request.await_args_list[1:]
                  if entry.args[0] == 'system/io/output_write']
        self.assertEqual({item['channel'] for group in writes for item in group}, {0, 1, 2, 3})
        self.assertTrue(all(not item['value'] for group in writes for item in group))
        self.feed(second_sensors=(False, False), second_coils=(True, False))
        async with asyncio.timeout(0.1):
            while self.controller.loader_stops['virtual', 'Loader1'] != 'confirmed':
                await asyncio.sleep(0)
        self.assertEqual(self.controller.loader_stops['virtual', 'Loader2'], 'pending')
        self.feed(second_sensors=(False, False))
        await self.controller.task
        self.assertEqual(self.controller.loader_stops['virtual', 'Loader2'], 'confirmed')
        self.assertEqual(self.controller.state, 'Ready')
