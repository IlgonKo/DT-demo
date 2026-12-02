import asyncio
import os
import unittest
from itertools import chain, repeat
from queue import Empty, Queue
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from orchestrator.interfaces.pendant.input import PendantInput, read_pendant
from orchestrator.interfaces.pendant.output import OutputIntent


class PendantMappingTest(unittest.TestCase):
    def test_default_profile_maps_pv_axes_and_keeps_horizontal_jog(self):
        with patch.dict(os.environ, {}, clear=True):
            reader = PendantInput()
        reader.pygame = SimpleNamespace(event=SimpleNamespace(get=lambda: []))
        reader.joystick = SimpleNamespace(
            get_axis={0: 0.4, 1: -0.8, 3: -0.5, 4: 0.7}.__getitem__,
            get_button=lambda index: index in {2, 15},
            set_led=Mock(return_value=True),
        )
        self.assertEqual(reader.poll(), ((0.8, 0.4, 0.5), 0.4, True, {'fault_reset', 'mode_toggle'}))


@patch('orchestrator.interfaces.pendant.input.output_intent', new=lambda _: OutputIntent())
class PendantReconnectTest(unittest.IsolatedAsyncioTestCase):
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

        reader = Mock(poll=Mock(side_effect=lambda: next(samples)))
        controller = SimpleNamespace(
            source='Pendant', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            dispatch=Mock(side_effect=dispatch), hold=Mock(), input_lost=Mock(),
        )
        with patch('orchestrator.interfaces.pendant.input.PendantInput', return_value=reader):
            task = asyncio.create_task(read_pendant(controller))
            try:
                await asyncio.wait_for(received_load.wait(), 2)
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant', axes=('X',)),
                    call('loader', 'Pendant', direction='initial'),
                    call('loader', 'Pendant', direction='opposite'),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_held_input_is_ignored_until_neutral_after_reconnect(self):
        samples = Queue()
        reader = Mock()

        def poll():
            try:
                return samples.get(timeout=0.1)
            except Empty:
                return None

        reader.poll.side_effect = poll
        controller = SimpleNamespace(
            source='Pendant', state='Ready', pendant_connected=False,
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
                controller.input_lost.assert_any_call('Pendant')

                samples.put(stick_held)
                await wait_for(lambda: controller.pendant_connected)
                self.assertEqual(len(jogs()), 1)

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
        reader = Mock(poll=Mock(side_effect=lambda: next(samples)))
        controller = SimpleNamespace(
            source='Pendant', state='Fault', pendant_connected=False,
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
                    call('stop', 'Pendant'), call('recover', 'Pendant'),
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
        ], repeat(toggle))
        received = asyncio.Event()
        reader = Mock(poll=Mock(side_effect=lambda: next(samples)))
        controller = SimpleNamespace(
            source='Pendant', state='Ready', pendant_connected=False,
            pendant_mode='Single', pendant_axis='X',
            devices=SimpleNamespace(motion=SimpleNamespace(connected=True)),
            dispatch=Mock(), hold=Mock(), input_lost=Mock(),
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
                    call(mode='Multi', source='Pendant'), call(mode='Single', source='Pendant'),
                ])
                self.assertEqual(controller.dispatch.call_args_list, [
                    call('enable', 'Pendant', axes=('X',)), call('disable', 'Pendant', axes=('X',)),
                ])
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
