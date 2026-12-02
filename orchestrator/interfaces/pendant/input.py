import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic
from uuid import uuid4

from orchestrator.core.system_controller import PENDANT_MODES, CommandRejected
from orchestrator.devices.device_manager import AXES
from orchestrator.interfaces.pendant.output import OutputIntent, PendantOutput, output_intent


PARAMETER_APPLY_HOLD = 1.0
SETUP_MODES = {'Alignment', 'ParameterSync'}


def load_pendant_config():
    default_config = Path(__file__).with_name('config.json')
    return json.loads(Path(os.environ.get('DT_PENDANT_CONFIG', default_config)).read_text(encoding='utf-8'))


class PendantInput:
    def __init__(self, config=None):
        config = load_pendant_config() if config is None else config
        self.output = PendantOutput(config)
        self.output_intent = OutputIntent()
        profiles = json.loads(Path(__file__).with_name('device_profiles.json').read_text(encoding='utf-8'))
        mapping = profiles['profiles'][config['device']['profile']]['mapping']
        actions = config['actions']
        enable = actions['enable']
        self.axes = tuple(
            (int(os.environ.get(f'DT_PENDANT_{env_key}', mapping['axes'][config['axes'][name]])),
             -1 if config['invert'].get(name) else 1)
            for name, env_key in (('x', 'STICK'), ('y', 'Y'), ('z', 'Z'))
        )
        jog = config.get('jog')
        self.jog = self.axes[0] if jog is None else (
            mapping['axes'][jog['axis']], -1 if jog.get('invert') else 1,
        )
        self.trigger = int(os.environ.get('DT_PENDANT_TRIGGER', mapping['triggers'][enable['control']]))
        self.trigger_threshold = enable['threshold']
        button_actions = {
            'homing': 'HOME', 'stop': 'STOP',
            'loader_initial': 'LOADER_INITIAL', 'loader_opposite': 'LOADER_OPPOSITE',
        }
        for name in ('fault_reset', 'mode_toggle', 'speed_up', 'speed_down',
                     'select_left', 'select_right', 'parameter_direction'):
            if name in actions:
                button_actions[name] = name.upper()
        self.buttons = {
            name: int(os.environ.get(f'DT_PENDANT_{env_key}', mapping['buttons'][actions[name]]))
            for name, env_key in button_actions.items()
        }
        axes = [index for index, _ in self.axes] + [self.trigger]
        if (min(*axes, self.jog[0], *self.buttons.values()) < 0 or self.jog[0] == self.trigger
                or len(set(axes)) != len(axes)
                or len(set(self.buttons.values())) != len(self.buttons)):
            raise ValueError('Pendant 축과 버튼에 서로 다른 유효한 SDL 인덱스가 필요합니다.')
        self.joystick = None
        self.instance_id = None

    def open(self):
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS', '1')
        if self.output.lightbar_enabled or self.output.haptics_enabled:
            os.environ.setdefault('SDL_JOYSTICK_HIDAPI_PS5_RUMBLE', '1')
        import pygame

        self.pygame = pygame
        pygame.display.init()
        pygame.joystick.init()

    def find_joystick(self):
        max_axis = max(self.trigger, self.jog[0], *(index for index, _ in self.axes))
        max_button = max(self.buttons.values())
        for index in range(self.pygame.joystick.get_count()):
            candidate = self.pygame.joystick.Joystick(index)
            if not any(name in candidate.get_name().lower()
                       for name in ('dualsense', 'wireless controller', 'ps5')):
                continue
            if max_axis < candidate.get_numaxes() and max_button < candidate.get_numbuttons():
                self.joystick = candidate
                self.instance_id = candidate.get_instance_id()
                return

    def poll(self):
        pygame = self.pygame
        removed = False
        for event in pygame.event.get():
            if event.type == pygame.JOYDEVICEREMOVED and event.instance_id == self.instance_id:
                self.detach()
                removed = True
        if removed:
            self.output.update(None, self.output_intent, monotonic())
            return None
        try:
            if self.joystick is None:
                self.find_joystick()
            if self.joystick is None:
                self.output.update(None, self.output_intent, monotonic())
                return None
            sample = (
                tuple(self.joystick.get_axis(index) * sign for index, sign in self.axes),
                self.joystick.get_axis(self.jog[0]) * self.jog[1],
                self.joystick.get_axis(self.trigger) > self.trigger_threshold,
                {action for action, index in self.buttons.items() if self.joystick.get_button(index)},
            )
        except pygame.error:
            self.detach()
            return None
        self.output.update(self.joystick, self.output_intent, monotonic())
        return sample

    def detach(self):
        if self.joystick is not None:
            self.output.clear(self.joystick)
        self.joystick = None
        self.instance_id = None

    def close(self):
        if hasattr(self, 'pygame'):
            self.detach()
            self.pygame.quit()


def button_step(buttons, pressed, increase, decrease):
    if increase in pressed and decrease not in buttons:
        return 1
    if decrease in pressed and increase not in buttons:
        return -1
    return 0


def cycle_selection(choices, current, step):
    return choices[(choices.index(current) + step) % len(choices)]


def request_setup(controller, action, axis=None, side=None):
    try:
        controller.configure_devices(action, axis, side, source='Pendant')
    except CommandRejected as error:
        controller.notice = str(error)


def set_pendant(controller, **fields):
    try:
        controller.change_pendant(source='Pendant', **fields)
    except CommandRejected as error:
        controller.notice = str(error)


def parameter_buttons(controller, buttons, pressed, started, now):
    if buttons & {'select_left', 'select_right', 'parameter_direction'}:
        axis_step = button_step(buttons, pressed, 'select_right', 'select_left')
        fields = {}
        if axis_step:
            fields['parameter_axis'] = cycle_selection(AXES, controller.pendant_parameter_axis, axis_step)
        if 'parameter_direction' in pressed:
            fields['parameter_side'] = 'virtual' if controller.pendant_parameter_side == 'physical' else 'physical'
        if fields:
            set_pendant(controller, **fields)
        return None
    if not controller.devices.authority:
        if 'homing' in pressed:
            controller.notice = 'Parameter Sync에 Motion Server 제어권이 필요합니다.'
        return None
    if 'homing' in pressed:
        return now
    if started is None:
        return None
    elapsed = now - started
    if 'homing' in buttons and elapsed < PARAMETER_APPLY_HOLD:
        return started
    action = 'parameter_apply' if elapsed >= PARAMETER_APPLY_HOLD else 'parameter_compare'
    request_setup(controller, action, controller.pendant_parameter_axis, controller.pendant_parameter_side)
    return None


async def read_pendant(controller, config=None):
    reader = PendantInput(config)
    loop = asyncio.get_running_loop()
    # SDL device discovery and hotplug can block. Keep it off the TCP/lease loop.
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='dt-pendant')
    active = armed = previous_trigger = False
    previous_buttons = None
    hold = None
    selection = None
    parameter_started = None

    def dispatch(action, **data):
        try:
            controller.dispatch(action, 'Pendant', **data)
            return True
        except CommandRejected:
            return False

    try:
        await loop.run_in_executor(worker, reader.open)
        while True:
            reader.output_intent = output_intent(controller)
            sample = await loop.run_in_executor(worker, reader.poll)
            controller.pendant_connected = sample is not None
            if sample is None:
                controller.input_lost('Pendant')
                controller.pendant_input_neutral = False
                active = armed = previous_trigger = False
                hold = None
                previous_buttons = None
                parameter_started = None
            else:
                sticks, jog, trigger, buttons = sample
                pressed = buttons if previous_buttons is None else buttons - previous_buttons
                stop = 'stop' in buttons
                selected = controller.source == 'Pendant'
                connected = controller.devices.motion.connected
                current = (controller.pendant_mode, controller.pendant_axis)
                if current != selection:
                    armed = False
                    selection = current
                    parameter_started = None
                mode = current[0]
                multi = mode == 'Multi'
                setup_mode = mode in SETUP_MODES
                axes = AXES if multi else (current[1],)
                raw = sticks if multi else (jog,)
                neutral = all(abs(value) < 0.2 for value in raw)
                all_sticks_neutral = all(abs(value) < 0.2 for value in (*sticks, jog))
                settled = all_sticks_neutral and not trigger and not previous_trigger
                controller.pendant_input_neutral = settled
                inputs = {name: scale_stick(value) for name, value in zip(axes, raw)}
                if multi and selected and connected and not stop and controller.state not in {'Init', 'Fault'}:
                    controller.observe_pendant_pv_input(inputs)
                if 'stop' in pressed:
                    dispatch('stop')
                elif ('fault_reset' in pressed and previous_buttons is not None and not stop
                      and selected and connected and controller.state == 'Fault' and not trigger and not previous_trigger
                      and all_sticks_neutral):
                    dispatch('recover')
                if not selected or not connected or controller.state in {'Init', 'Fault'}:
                    if active or hold:
                        controller.input_lost('Pendant')
                    armed = False
                    hold = None
                    parameter_started = None
                elif not active or not armed:
                    armed = (all_sticks_neutral if setup_mode else neutral) and not trigger and not buttons
                elif 'mode_toggle' in pressed and not stop and settled:
                    parameter_started = None
                    next_mode = PENDANT_MODES[(PENDANT_MODES.index(mode) + 1) % len(PENDANT_MODES)]
                    set_pendant(controller, mode=next_mode)
                elif setup_mode:
                    if stop or not settled or controller.state != 'Ready':
                        parameter_started = None
                    elif mode == 'ParameterSync':
                        parameter_started = parameter_buttons(controller, buttons, pressed, parameter_started,
                                                              monotonic())
                    elif 'homing' in pressed:
                        request_setup(controller, 'alignment')
                else:
                    if trigger != previous_trigger and not stop:
                        dispatch('enable' if trigger else 'disable', axes=axes)
                        if not trigger:
                            hold = None
                    if not stop:
                        vertical_step = 0
                        if controller.state == 'Ready' and neutral:
                            vertical_step = button_step(buttons, pressed, 'speed_up', 'speed_down')
                        if not multi and settled and vertical_step:
                            set_pendant(controller, axis=cycle_selection(AXES, current[1], vertical_step))
                            # The Pendant changed axes with L2 released and all sticks neutral.
                            selection = (mode, controller.pendant_axis)
                        elif 'homing' in pressed and not multi:
                            dispatch('home', axes=axes)
                        if controller.state == 'Ready' and neutral:
                            if multi and vertical_step:
                                set_pendant(controller, speed_step=vertical_step)
                            loader_step = button_step(buttons, pressed, 'select_right', 'select_left')
                            if loader_step and len(controller.devices.loader_names) > 1:
                                set_pendant(controller, loader=cycle_selection(
                                    controller.devices.loader_names, controller.pendant_loader, loader_step,
                                ))
                        loader_buttons = buttons & {'loader_initial', 'loader_opposite'}
                        if neutral and len(loader_buttons) == 1 and not pressed & {'select_left', 'select_right'}:
                            button = next(iter(loader_buttons))
                            if button in pressed:
                                dispatch('loader', direction=button.removeprefix('loader_'))
                    if neutral or not trigger or stop:
                        if hold:
                            controller.input_lost('Pendant')
                            hold = None
                    elif hold:
                        controller.hold('Pendant', hold, True, inputs=inputs if multi else None)
                    elif trigger and max(map(abs, raw)) > 0.35:
                        candidate = uuid4().hex
                        action = 'pv' if multi else 'jog'
                        data = {'inputs': inputs} if multi else {
                            'direction': 'positive' if raw[0] > 0 else 'negative'
                        }
                        if dispatch(action, axes=axes, hold=candidate, **data):
                            hold = candidate
                active = selected
                previous_trigger = trigger
                previous_buttons = buttons
            await asyncio.sleep(0.02)
    finally:
        controller.input_lost('Pendant')
        controller.pendant_connected = False
        controller.pendant_input_neutral = False
        try:
            await loop.run_in_executor(worker, reader.close)
        finally:
            worker.shutdown(wait=False)


def scale_stick(value):
    magnitude = max(0.0, min(1.0, (abs(value) - 0.2) / 0.8))
    return magnitude if value >= 0 else -magnitude
