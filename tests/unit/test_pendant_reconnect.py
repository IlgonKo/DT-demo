import asyncio
import os
import unittest
from itertools import chain, count, repeat
from queue import Empty, Queue
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from orchestrator.interfaces.pendant.input import PendantInput, read_pendant
from orchestrator.interfaces.pendant.output import OutputIntent


def input_controller(**fields):
    return SimpleNamespace(connect_source=Mock(), disconnect_source=Mock(), operator_revision=0, **fields)


def sample_reader(samples):
    def poll(*_):
        sample = next(samples)
        return {'Pendant 1': sample} if sample is not None else {}
    return Mock(poll=Mock(side_effect=poll))


class PendantMappingTest(unittest.TestCase):
    def test_two_identical_devices_keep_their_registered_slots(self):
        config = {'DT_PENDANT_1_ID': 'aa:00', 'DT_PENDANT_2_ID': 'bb:00'}
        with patch.dict(os.environ, config, clear=True):
            reader = PendantInput()

        def joystick(instance, device_id):
            return Mock(get_name=Mock(return_value='DualSense Wireless Controller'),
                        get_numaxes=Mock(return_value=6), get_numbuttons=Mock(return_value=17),
                        get_instance_id=Mock(return_value=instance), get_axis=Mock(return_value=0),
                        get_button=Mock(return_value=False), serial=device_id)

        first, second = joystick(10, 'aa00'), joystick(20, 'bb00')
        candidates = [second, first]
        set_player_index = Mock()
        reader.identity = SimpleNamespace(read=lambda device: device.serial, set_player_index=set_player_index)
        reader.pygame = SimpleNamespace(JOYDEVICEREMOVED=1, error=RuntimeError,
                                       event=Mock(), joystick=Mock())
        reader.pygame.event.get.return_value = []
        reader.pygame.joystick.get_count.side_effect = lambda: len(candidates)
        reader.pygame.joystick.Joystick.side_effect = lambda index: candidates[index]
        fault = OutputIntent('fault', True)
        with patch('orchestrator.interfaces.pendant.input.monotonic', return_value=10.0):
            self.assertEqual(set(reader.poll('Pendant 1', fault)), {'Pendant 1', 'Pendant 2'})
        self.assertIs(reader.joysticks['Pendant 1'], first)
        self.assertIs(reader.joysticks['Pendant 2'], second)
        self.assertEqual(set_player_index.call_args_list, [call(first, 0), call(second, 1)])
        first.set_led.assert_called_once_with((89, 0, 0))
        second.set_led.assert_called_once_with((89, 0, 0))

        reconnected = joystick(30, 'bb00')
        candidates[:] = [first, reconnected]
        reader.pygame.event.get.return_value = [SimpleNamespace(type=1, instance_id=20)]
        with patch('orchestrator.interfaces.pendant.input.monotonic', return_value=10.15):
            self.assertEqual(set(reader.poll('Pendant 1', fault)), {'Pendant 1'})
        reader.pygame.event.get.return_value = []
        with patch('orchestrator.interfaces.pendant.input.monotonic', return_value=10.30):
            self.assertEqual(set(reader.poll('Pendant 1', fault)), {'Pendant 1', 'Pendant 2'})
        self.assertIs(reader.joysticks['Pendant 2'], reconnected)
        self.assertEqual(set_player_index.call_args_list, [call(first, 0), call(second, 1), call(reconnected, 1)])
        first.set_led.assert_called_with((0, 0, 0))
        reconnected.set_led.assert_called_once_with((0, 0, 0))
        with patch('orchestrator.interfaces.pendant.input.monotonic', return_value=10.55):
            reader.poll('Pendant 2', fault)
        first.set_led.assert_called_with((89, 0, 0))
        self.assertEqual(reconnected.set_led.call_args_list, first.set_led.call_args_list[1:])

    def test_default_profile_maps_pv_axes_and_keeps_horizontal_jog(self):
        with patch.dict(os.environ, {}, clear=True):
            reader = PendantInput()
        reader.pygame = SimpleNamespace(event=SimpleNamespace(get=lambda: []))
        reader.joystick = SimpleNamespace(
            get_axis={0: 0.4, 1: -0.8, 3: -0.5, 4: 0.7}.__getitem__,
            get_button=lambda index: index in {0, 2, 11, 12, 13, 14, 15},
            set_led=Mock(return_value=True),
        )
        self.assertEqual(reader.sample(reader.joystick), ((-0.8, 0.4, -0.5), 0.4, True, {
            'parameter_direction', 'fault_reset', 'speed_up', 'speed_down', 'select_left', 'select_right',
            'mode_toggle',
        }))


@patch('orchestrator.interfaces.pendant.input.output_intent', new=lambda _: OutputIntent())
class PendantReconnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_cross_switches_jog_speed_once_with_l2_released_and_sticks_neutral(self):
        neutral = (0.0, 0.0, 0.0)
        blank = (neutral, 0.0, False, set())
        cross = (neutral, 0.0, False, {'parameter_direction'})
        samples = chain([
            blank, (neutral, 0.0, True, {'parameter_direction'}),
            blank, blank, (neutral, 0.5, False, {'parameter_direction'}), blank,
            cross, cross, blank, cross,
        ], repeat(blank))
        changed = asyncio.Event()
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            hold=Mock(), input_lost=Mock(),
        )

        def dispatch(action, source, **fields):
            if action == 'jog_speed' and controller.dispatch.call_args_list.count(call('jog_speed', 'Pendant 1')) == 2:
                changed.set()

        controller.dispatch = Mock(side_effect=dispatch)
        reader = sample_reader(samples)
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(changed.wait(), 2)
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant 1', axes=('X',)), call('disable', 'Pendant 1', axes=('X',)),
                    call('jog_speed', 'Pendant 1'), call('jog_speed', 'Pendant 1'),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_loader_buttons_work_with_l2_held_and_sticks_neutral(self):
        neutral = (0.0, 0.0, 0.0)
        samples = chain([
            (neutral, 0.0, False, set()),
            (neutral, 0.0, True, set()),
            (neutral, 0.0, True, {'loader_initial', 'loader_opposite'}),
            (neutral, 0.0, True, set()),
            (neutral, 0.0, True, {'loader_initial'}),
            (neutral, 0.0, True, {'loader_initial'}),
            (neutral, 0.0, True, set()),
        ], repeat((neutral, 0.0, True, {'loader_opposite'})))
        received_load = asyncio.Event()

        def dispatch(action, source, **fields):
            if action == 'loader' and fields['direction'] == 'opposite':
                received_load.set()

        reader = sample_reader(samples)
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            dispatch=Mock(side_effect=dispatch), hold=Mock(), input_lost=Mock(),
        )
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received_load.wait(), 2)
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant 1', axes=('X',)),
                    call('loader', 'Pendant 1', direction='initial'),
                    call('loader', 'Pendant 1', direction='opposite'),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_held_input_is_ignored_until_neutral_after_reconnect(self):
        samples = Queue()
        reader = Mock()

        def poll(*_):
            try:
                sample = samples.get(timeout=0.1)
            except Empty:
                return {}
            return {'Pendant 1': sample} if sample else {}

        reader.poll.side_effect = poll
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            dispatch=Mock(), hold=Mock(), input_lost=Mock(),
        )

        async def wait_for(condition):
            async with asyncio.timeout(2):
                while not condition():
                    await asyncio.sleep(0.005)

        def jogs():
            return [call for call in controller.dispatch.call_args_list
                    if call.args[0] == 'jog']

        neutral = ((0.0, 0.0, 0.0), 0.0, False, set())
        trigger = ((0.0, 0.0, 0.0), 0.0, True, set())
        stick_held = ((0.0, 0.8, 0.0), 0.8, True, set())

        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                for sample in (neutral, trigger, stick_held):
                    samples.put(sample)
                await wait_for(lambda: len(jogs()) == 1)
                samples.put(None)
                await wait_for(lambda: not controller.pendant_connected)
                controller.disconnect_source.assert_called_once_with('Pendant 1')
                controller.source = None

                samples.put(stick_held)
                await wait_for(lambda: controller.pendant_connected)
                self.assertEqual(len(jogs()), 1)
                controller.source = 'Pendant 1'
                controller.operator_revision += 1

                for sample in (neutral, trigger, stick_held):
                    samples.put(sample)
                await wait_for(lambda: len(jogs()) == 2)
                self.assertNotEqual(jogs()[0].kwargs['hold'], jogs()[1].kwargs['hold'])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_fault_reset_requires_new_input_and_gives_stop_priority(self):
        neutral = ((0.0, 0.0, 0.0), 0.0, False, set())
        reset = ((0.0, 0.0, 0.0), 0.0, False, {'fault_reset'})
        samples = chain([
            neutral, None, reset, reset, neutral,
            ((0.0, 0.0, 0.0), 0.0, True, {'fault_reset'}),
            neutral, neutral,
            ((0.0, 0.0, 0.0), 0.0, False, {'fault_reset', 'stop'}),
            neutral, reset,
        ], repeat(reset))
        received = asyncio.Event()
        reader = sample_reader(samples)
        controller = input_controller(
            source='Pendant 1', state='Fault', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            dispatch=Mock(side_effect=lambda action, _: received.set() if action == 'recover' else None),
            hold=Mock(), input_lost=Mock(),
        )
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('stop', 'Pendant 1'), call('recover', 'Pendant 1'),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_touchpad_toggles_only_after_l2_is_released_and_sticks_are_neutral(self):
        neutral = ((0.0, 0.0, 0.0), 0.0, False, set())
        toggle = ((0.0, 0.0, 0.0), 0.0, False, {'mode_toggle'})
        samples = chain([
            neutral,
            ((0.0, 0.0, 0.0), 0.0, True, {'mode_toggle'}),
            neutral,
            ((0.6, 0.0, 0.0), 0.0, False, {'mode_toggle'}),
            neutral, toggle, toggle, neutral, neutral, toggle,
            neutral, neutral, toggle, neutral, neutral, toggle, neutral, neutral, toggle,
        ], repeat(toggle))
        received = asyncio.Event()
        reader = sample_reader(samples)
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True), authority=True),
            dispatch=Mock(), hold=Mock(), input_lost=Mock(), observe_pendant_pv_input=Mock(),
        )

        def set_mode(*, mode, source):
            controller.pendant_mode = mode
            if mode == 'Single':
                received.set()

        controller.change_pendant = Mock(side_effect=set_mode)
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(controller.change_pendant.call_args_list, [
                    call(mode='Multi', source='Pendant 1'), call(mode='Alignment', source='Pendant 1'),
                    call(mode='ParameterSync', source='Pendant 1'), call(mode='Auto', source='Pendant 1'),
                    call(mode='Single', source='Pendant 1'),
                ])
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant 1', axes=('X',)), call('disable', 'Pendant 1', axes=('X',)),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_single_dpad_cycles_axis_and_loader_then_jogs_only_on_new_input(self):
        def sample(*buttons, trigger=False, jog=0.0, sticks=(0.0, 0.0, 0.0)):
            return sticks, jog, trigger, set(buttons)

        neutral = sample()
        samples = chain([
            neutral,
            sample('speed_up', trigger=True), sample('speed_up'), neutral,
            sample('speed_down', sticks=(0.6, 0.0, 0.0)), neutral,
            sample('speed_up', 'speed_down'), neutral,
            sample('speed_down'), sample('speed_down'), neutral,
            sample('speed_up'), neutral, sample('speed_up'), neutral,
            sample('select_left'), sample('select_left'), neutral,
            sample('select_right'), neutral,
            sample('speed_up'), neutral, sample(trigger=True),
        ], repeat(sample('speed_up', trigger=True, jog=0.8)))
        received = asyncio.Event()
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X', pendant_loader='Loader1',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True), loader_names=('Loader1', 'Loader2')),
            dispatch=Mock(side_effect=lambda action, _, **fields: received.set() if action == 'jog' else None),
            hold=Mock(), input_lost=Mock(),
        )

        def change_pendant(*, source, **fields):
            for key, value in fields.items():
                setattr(controller, 'pendant_' + key, value)

        controller.change_pendant = Mock(side_effect=change_pendant)
        reader = sample_reader(samples)
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(controller.change_pendant.call_args_list, [
                    call(axis='Z', source='Pendant 1'), call(axis='X', source='Pendant 1'),
                    call(axis='Y', source='Pendant 1'), call(loader='Loader2', source='Pendant 1'),
                    call(loader='Loader1', source='Pendant 1'), call(axis='Z', source='Pendant 1'),
                ])
                self.assertEqual(controller.dispatch.call_args_list[:-1], [
                    call('enable', 'Pendant 1', axes=('X',)), call('disable', 'Pendant 1', axes=('X',)),
                    call('enable', 'Pendant 1', axes=('Z',)),
                ])
                self.assertEqual(controller.dispatch.call_args.args, ('jog', 'Pendant 1'))
                self.assertEqual(controller.dispatch.call_args.kwargs['axes'], ('Z',))
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_multi_dpad_changes_speed_and_cycles_loader_on_fresh_neutral_input(self):
        def sample(*buttons, sticks=(0.0, 0.0, 0.0)):
            return sticks, 0.0, True, set(buttons)

        neutral = ((0.0, 0.0, 0.0), 0.0, False, set())
        samples = chain([
            neutral, sample(), sample('speed_up', 'speed_down'), sample(),
            sample('speed_up'), sample('speed_up'), sample(),
            sample('speed_down', sticks=(0.25, 0.0, 0.0)), sample(),
            sample('speed_down'), sample(), sample('select_left', 'select_right'), sample(),
            sample('select_right'), sample('select_right'), sample(),
            sample('select_right'), sample(), sample('select_left', 'loader_opposite'),
            sample('loader_opposite'), sample(),
        ], repeat(sample('loader_opposite')))
        received = asyncio.Event()

        def dispatch(action, _, **fields):
            if action == 'loader':
                self.assertEqual(controller.pendant_loader, 'Loader2')
                received.set()

        reader = sample_reader(samples)
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Multi', pendant_axis='X', pendant_loader='Loader1',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True), loader_names=('Loader1', 'Loader2')),
            dispatch=Mock(side_effect=dispatch), hold=Mock(), input_lost=Mock(), change_pendant=Mock(),
            observe_pendant_pv_input=Mock(),
        )

        def change_pendant(*, source, loader=None, speed_step=None):
            if loader is not None:
                controller.pendant_loader = loader

        controller.change_pendant.side_effect = change_pendant
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(controller.change_pendant.call_args_list, [
                    call(speed_step=1, source='Pendant 1'), call(speed_step=-1, source='Pendant 1'),
                    call(loader='Loader2', source='Pendant 1'), call(loader='Loader1', source='Pendant 1'),
                    call(loader='Loader2', source='Pendant 1'),
                ])
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant 1', axes=('X', 'Y', 'Z')), call('loader', 'Pendant 1', direction='opposite'),
                ])
                controller.observe_pendant_pv_input.assert_any_call({'X': 0.0, 'Y': 0.0, 'Z': 0.0})
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_setup_buttons_only_request_settings_in_their_modes(self):
        neutral = ((0.0, 0.0, 0.0), 0.0, False, set())
        trigger = ((0.0, 0.0, 0.0), 0.0, True, set())
        triangle = ((0.0, 0.0, 0.0), 0.0, False, {'homing'})
        toggle = ((0.0, 0.0, 0.0), 0.0, False, {'mode_toggle'})
        select = ((0.0, 0.0, 0.0), 0.0, False, {'select_right', 'parameter_direction'})
        samples = chain([
            neutral, trigger, neutral, neutral, triangle, triangle, neutral, toggle, neutral, neutral,
            select, neutral, triangle, neutral, triangle, *repeat(triangle, 15),
        ], repeat(neutral))
        received = asyncio.Event()
        controller = input_controller(
            source='Pendant 1', state='Ready', pendant_connected=False,
            pendant_mode='Alignment', pendant_axis='X',
            pendant_parameter_axis='X', pendant_parameter_side='physical',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True), authority=True),
            dispatch=Mock(), hold=Mock(), input_lost=Mock(),
        )

        def set_pendant(*, source, **fields):
            for key, value in fields.items():
                setattr(controller, 'pendant_' + key, value)

        def configure(action, axis, side, *, source):
            if action == 'parameter_apply':
                received.set()

        controller.change_pendant = Mock(side_effect=set_pendant)
        controller.configure_devices = Mock(side_effect=configure)
        reader = sample_reader(samples)
        clock = count(step=0.1)
        with (patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader),
              patch('orchestrator.interfaces.pendant.input.monotonic', side_effect=lambda: next(clock))):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(controller.configure_devices.call_args_list, [
                    call('alignment', None, None, source='Pendant 1'),
                    call('parameter_compare', 'Y', 'virtual', source='Pendant 1'),
                    call('parameter_apply', 'Y', 'virtual', source='Pendant 1'),
                ])
                controller.dispatch.assert_not_called()
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
