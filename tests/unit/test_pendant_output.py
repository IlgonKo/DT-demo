import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call

from orchestrator.core.system_controller import SystemController
from orchestrator.devices.device_manager import DeviceManager, LoaderMapping
from orchestrator.interfaces.pendant.output import OutputIntent, PendantLightbar, PendantOutput, output_intent


class PendantOutputIntentTest(unittest.TestCase):
    def setUp(self):
        self.devices = DeviceManager(
            {'X': 3, 'Y': 4, 'Z': 5}, physical_mapping={'X': 0, 'Y': 1, 'Z': 2},
            loader_pairs={'Loader1': {
                'physical': LoaderMapping('io0', 1, 2, 0, 1, 0, 1, True),
                'virtual': LoaderMapping('io1', 1, 2, 0, 1, 0, 1, True),
            }},
        )
        self.devices.motion = SimpleNamespace(connected=True)
        self.controller = SystemController(self.devices)
        self.controller.state = 'Ready'

    def feed(self, *, physical_x=0x27, virtual_x=0x27, valid=True, level='normal', authority=True,
             physical_loader=(True, False, False, False), virtual_loader=(True, False, False, False)):
        self.devices.update({
            'process_data_valid': valid,
            'server_health': {'initialized': True, 'diagnostic_level': level},
            'command_authority': {'owned_by_this_client': authority},
            'actual_positions': [0.0] * 6,
            'actual_velocities': [0.0] * 6,
            'statuswords': [physical_x, 0x23, 0x23, virtual_x, 0x23, 0x23],
            'io': {'devices': [
                {'id': io, 'modules': [{'slot': 1, 'inputs': {'digital': values[:2]}},
                                       {'slot': 2, 'outputs': {'digital': values[2:]}}]}
                for io, values in [('io0', physical_loader), ('io1', virtual_loader)]
            ]},
        })

    def test_output_priority_and_dt_sync_axis_scope(self):
        self.feed(physical_x=0x127)
        self.assertEqual(output_intent(self.controller), OutputIntent('authority', False, False))
        self.feed(physical_x=0x123, virtual_x=0x23)
        self.assertEqual(output_intent(self.controller), OutputIntent('authority', False, False))

        self.controller.target_mode = 'Sync'
        self.assertEqual(output_intent(self.controller), OutputIntent('moving', False, True))
        self.controller.execution = SimpleNamespace(action='home')
        self.assertEqual(output_intent(self.controller), OutputIntent('homing', False, True))
        self.feed(physical_x=0x127, level='alarm')
        self.assertEqual(output_intent(self.controller), OutputIntent('warning', False, True))
        self.feed(physical_x=0x1A7)
        self.assertEqual(output_intent(self.controller), OutputIntent('warning', False, True))
        self.feed(physical_x=0x127, virtual_x=0x08, level='alarm')
        self.assertEqual(output_intent(self.controller), OutputIntent('fault', True, True))

    def test_system_fault_uses_red_without_axis_alarm_and_invalid_feedback_stops_motion_vibration(self):
        self.feed(authority=False)
        self.assertEqual(output_intent(self.controller), OutputIntent('connected', False, False))
        self.controller.state = 'Fault'
        self.assertEqual(output_intent(self.controller), OutputIntent('fault', False, False))
        self.feed(virtual_x=0x127, valid=False)
        self.devices.motion.connected = False
        self.assertEqual(output_intent(self.controller), OutputIntent('fault'))

    def test_loader_motion_uses_valid_feedback_and_the_dt_sync_scope(self):
        moving = (False, False, True, False)
        self.feed(physical_loader=moving)
        self.assertFalse(output_intent(self.controller).loader_moving)
        self.controller.target_mode = 'Sync'
        self.assertTrue(output_intent(self.controller).loader_moving)
        self.controller.target_mode = 'DT'
        self.controller.setup.reference_loader = ('physical', 'Loader1')
        self.assertTrue(output_intent(self.controller).loader_moving)
        self.controller.setup.reference_loader = None

        self.feed(virtual_loader=(True, False, False, True))
        self.assertEqual(output_intent(self.controller), OutputIntent('authority', False, False, True))
        for idle_or_conflicting in ((False, True, False, True), (False, False, False, False),
                                    (True, True, True, False), (False, False, True, True)):
            with self.subTest(loader=idle_or_conflicting):
                self.feed(virtual_loader=idle_or_conflicting)
                self.assertFalse(output_intent(self.controller).loader_moving)
        self.feed(virtual_loader=moving, valid=False)
        self.assertFalse(output_intent(self.controller).loader_moving)


class PendantOutputTest(unittest.TestCase):
    def setUp(self):
        self.device = Mock()
        self.lightbar = PendantLightbar({})
        self.output = PendantOutput({})

    def test_standby_receives_the_same_fault_led_without_rumbling(self):
        standby, standby_output = Mock(), PendantOutput({})
        for now, intent in ((0, OutputIntent('moving', False, True)),
                            (0.1, OutputIntent('fault', True, True))):
            color = self.lightbar.color(intent.light, now)
            self.output.update(self.device, intent, now, light_color=color)
            standby_output.update(standby, intent, now, light_color=color, allow_haptics=False)
        self.assertEqual(standby.set_led.call_args_list, self.device.set_led.call_args_list)
        standby.rumble.assert_not_called()
        self.device.rumble.assert_called_with(0.80, 1.00, 2000)
        self.output.update(self.device, OutputIntent('fault', True, True), 0.2, allow_haptics=False)
        self.device.stop_rumble.assert_called_once_with()

    def test_one_axis_alarm_pulse_and_return_to_latest_motion(self):
        self.output.update(self.device, OutputIntent('authority', False, False), 0,
                           light_color=self.lightbar.color('authority', 0))
        self.device.set_led.assert_called_once_with((0, 63, 63))
        self.output.update(self.device, OutputIntent('moving', False, True), 0.1)
        self.output.update(self.device, OutputIntent('moving', False, True), 0.2)
        self.device.rumble.assert_called_once_with(0.05, 0.10, 1000)
        self.output.update(self.device, OutputIntent('fault', True, True), 0.3,
                           light_color=self.lightbar.color('fault', 0.3))
        self.device.set_led.assert_called_with((89, 0, 0))
        self.output.update(self.device, OutputIntent('fault', True, True), 0.6,
                           light_color=self.lightbar.color('fault', 0.6))
        self.device.set_led.assert_called_with((0, 0, 0))
        self.output.update(self.device, OutputIntent('fault', True, True), 2.4)
        self.output.update(self.device, OutputIntent('fault', True, False), 2.5)
        self.assertEqual(self.device.rumble.call_args_list, [
            call(0.05, 0.10, 1000), call(0.80, 1.00, 2000), call(0.05, 0.10, 1000),
        ])
        self.device.stop_rumble.assert_called_once_with()

    def test_axis_and_loader_rumble_remains_active_during_sustained_movement(self):
        for intent, strengths in (
            (OutputIntent('moving', False, True), (0.05, 0.10)),
            (OutputIntent('authority', False, False, True), (0.30, 0.40)),
        ):
            with self.subTest(intent=intent):
                device = Mock()
                output = PendantOutput({})
                expiration = 0.0
                now = 0.0

                def rumble(low, high, duration):
                    nonlocal expiration
                    self.assertEqual((low, high), strengths)
                    self.assertGreater(duration, 0)
                    expiration = now + duration / 1000

                device.rumble.side_effect = rumble
                for tick in range(501):
                    now = tick * 0.02
                    if tick:
                        self.assertLess(now, expiration)
                    output.update(device, intent, now)
                self.assertGreater(device.rumble.call_count, 10)
                self.assertLess(device.rumble.call_count, 50)
                output.update(device, OutputIntent('authority', False), 10.01)
                device.stop_rumble.assert_called_once_with()
                count = device.rumble.call_count
                output.update(device, OutputIntent('authority', False), 11.01)
                self.assertEqual(device.rumble.call_count, count)

    def test_feedback_loss_stops_rumble_and_does_not_replay_latched_fault(self):
        self.output.update(self.device, OutputIntent('authority', False, False), 0)
        self.output.update(self.device, OutputIntent('fault', True, False), 0.1)
        self.output.update(self.device, OutputIntent('fault'), 0.2)
        self.device.stop_rumble.assert_called_once_with()
        self.output.clear(self.device, lightbar_enabled=True)
        new_device = Mock()
        self.output.update(new_device, OutputIntent('fault', True, False), 0.3,
                           light_color=self.lightbar.color('fault', 0.3))
        new_device.set_led.assert_called_once_with((89, 0, 0))
        new_device.rumble.assert_not_called()

    def test_loader_rumble_overrides_axes_and_resumes_after_axis_fault_pulse(self):
        self.output.update(self.device, OutputIntent('moving', False, True), 0.1)
        self.output.update(self.device, OutputIntent('moving', False, True, True), 0.2)
        self.output.update(self.device, OutputIntent('moving', False, False, True), 0.3)
        self.output.update(self.device, OutputIntent('fault', True, True, True), 0.4)
        self.output.update(self.device, OutputIntent('fault', True, True, True), 2.5)
        self.output.update(self.device, OutputIntent('moving', False, True), 2.6)
        self.output.update(self.device, OutputIntent('authority', False, False), 2.7)
        self.assertEqual(self.device.rumble.call_args_list, [
            call(0.05, 0.10, 1000), call(0.30, 0.40, 1000), call(0.80, 1.00, 2000),
            call(0.30, 0.40, 1000), call(0.05, 0.10, 1000),
        ])
        self.device.stop_rumble.assert_called_once_with()

    def test_led_failure_does_not_block_rumble_or_shutdown(self):
        self.device.set_led.side_effect = RuntimeError('LED failed')
        with self.assertLogs('orchestrator.interfaces.pendant.output', 'WARNING') as logs:
            self.output.update(self.device, OutputIntent('moving', False, True), 0.1,
                               light_color=self.lightbar.color('moving', 0.1))
            self.output.clear(self.device, lightbar_enabled=True)
        self.assertEqual(len(logs.output), 1)
        self.device.rumble.assert_called_once_with(0.05, 0.10, 1000)
        self.device.stop_rumble.assert_called_once_with()
        self.device.set_led.assert_called_with((0, 0, 0))

    def test_config_accepts_overrides_and_rejects_invalid_values(self):
        config = {
            'lightbar': {'brightness': 0.5, 'states': {'authority': {'color': '#008080'}}},
            'haptics': {'enabled': False},
        }
        output = PendantOutput(config)
        output.update(self.device, OutputIntent('authority', False, True), 0,
                      light_color=PendantLightbar(config).color('authority', 0))
        self.device.set_led.assert_called_once_with((0, 64, 64))
        self.device.rumble.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'brightness'):
            PendantLightbar({'lightbar': {'brightness': 1.1}})

    def test_steady_color_is_retried_after_failure_and_refreshed_after_success(self):
        self.device.set_led.side_effect = [False, True, True]
        intent = OutputIntent('authority')
        color = self.lightbar.color(intent.light, 0)
        with self.assertLogs('orchestrator.interfaces.pendant.output', 'WARNING'):
            self.output.update(self.device, intent, 0, light_color=color)
        self.output.update(self.device, intent, 0.05, light_color=color)
        self.device.set_led.assert_called_once_with(color)
        self.output.update(self.device, intent, 0.2, light_color=color)
        self.output.update(self.device, intent, 1, light_color=color)
        self.assertEqual(self.device.set_led.call_count, 2)
        self.output.update(self.device, intent, 5.4, light_color=color)
        self.assertEqual(self.device.set_led.call_args_list, [call(color)] * 3)
