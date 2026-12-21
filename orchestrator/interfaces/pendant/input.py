import asyncio
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic
from uuid import uuid4

from orchestrator.core.system_controller import PENDANT_MODES, PENDANT_SOURCES, CommandRejected
from orchestrator.devices.device_manager import AXES
from orchestrator.interfaces.pendant.identity import JoystickIdentity, normalize_id
from orchestrator.interfaces.pendant.output import PendantLightbar, PendantOutput, output_intent


PARAMETER_APPLY_HOLD = 1.0
SETUP_MODES = {'Alignment', 'ParameterSync'}
LOG = logging.getLogger(__name__)


def load_pendant_config():
    default_config = Path(__file__).with_name('config.json')
    return json.loads(Path(os.environ.get('DT_PENDANT_CONFIG', default_config)).read_text(encoding='utf-8'))


class PendantInput:
    def __init__(self, config=None):
        config = load_pendant_config() if config is None else config
        self.lightbar = PendantLightbar(config)
        self.outputs = {source: PendantOutput(config) for source in PENDANT_SOURCES}
        self.ids = {name: value for index, name in enumerate(PENDANT_SOURCES, 1)
                    if (value := normalize_id(os.environ.get(f'DT_PENDANT_{index}_ID', '')))}
        if len(set(self.ids.values())) != len(self.ids):
            raise ValueError('Pendant 1과 Pendant 2에는 서로 다른 장치 ID를 설정하세요.')
        self.single_id = ''
        self.seen_ids = set()
        self.joysticks = {}
        self.identity = None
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
    def open(self):
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS', '1')
        if self.lightbar.enabled or any(output.haptics_enabled for output in self.outputs.values()):
            os.environ.setdefault('SDL_JOYSTICK_HIDAPI_PS5_RUMBLE', '1')
        import pygame

        self.pygame = pygame
        pygame.display.init()
        pygame.joystick.init()
        try:
            self.identity = JoystickIdentity(pygame)
        except (AttributeError, OSError) as error:
            LOG.warning('Pendant ID를 읽을 수 없습니다. %s', error)

    def find_joysticks(self, removed):
        max_axis = max(self.trigger, self.jog[0], *(index for index, _ in self.axes))
        max_button = max(self.buttons.values())
        instances = {joystick.get_instance_id() for joystick in self.joysticks.values()}
        candidates = []
        for index in range(self.pygame.joystick.get_count()):
            try:
                candidate = self.pygame.joystick.Joystick(index)
                if (candidate.get_instance_id() in instances
                        or not any(name in candidate.get_name().lower()
                                   for name in ('dualsense', 'wireless controller', 'ps5'))
                        or max_axis >= candidate.get_numaxes() or max_button >= candidate.get_numbuttons()):
                    continue
                device_id = self.identity.read(candidate) if self.identity else ''
                if device_id and device_id not in self.seen_ids:
                    LOG.info('DualSense 장치 ID: %s', device_id)
                    self.seen_ids.add(device_id)
                candidates.append((device_id, candidate))
            except self.pygame.error:
                continue

        for name, device_id in self.ids.items():
            matches = [joystick for candidate_id, joystick in candidates if candidate_id == device_id]
            if name not in removed and name not in self.joysticks and len(matches) == 1:
                self.attach(name, matches[0])
        single = PENDANT_SOURCES[0]
        if not self.ids and not self.joysticks and single not in removed:
            matches = [(device_id, joystick) for device_id, joystick in candidates
                       if not self.single_id or self.single_id == device_id]
            if len(matches) == 1:
                self.single_id, joystick = matches[0]
                self.attach(single, joystick)

    def attach(self, name, joystick):
        self.joysticks[name] = joystick
        if self.identity:
            self.identity.set_player_index(joystick, PENDANT_SOURCES.index(name))

    def sample(self, joystick):
        return (
            tuple(joystick.get_axis(index) * sign for index, sign in self.axes),
            joystick.get_axis(self.jog[0]) * self.jog[1],
            joystick.get_axis(self.trigger) > self.trigger_threshold,
            {action for action, index in self.buttons.items() if joystick.get_button(index)},
        )

    def poll(self, operator, intent):
        pygame = self.pygame
        removed_ids = {event.instance_id for event in pygame.event.get() if event.type == pygame.JOYDEVICEREMOVED}
        removed = {name for name, joystick in self.joysticks.items() if joystick.get_instance_id() in removed_ids}
        for name in removed:
            self.detach(name)
        if len(self.joysticks) < (len(self.ids) or 1):
            self.find_joysticks(removed)
        now = monotonic()
        light_color = self.lightbar.color(intent.light, now)
        samples = {}
        for name, joystick in tuple(self.joysticks.items()):
            try:
                samples[name] = self.sample(joystick)
            except pygame.error:
                self.detach(name)
                continue
            self.outputs[name].update(joystick, intent, now, light_color=light_color,
                                      allow_haptics=name == operator)
        return samples

    def detach(self, name):
        joystick = self.joysticks.pop(name)
        self.outputs[name].clear(joystick, lightbar_enabled=self.lightbar.enabled)

    def close(self):
        if hasattr(self, 'pygame'):
            for name in tuple(self.joysticks):
                self.detach(name)
            self.pygame.quit()


def button_step(buttons, pressed, increase, decrease):
    if increase in pressed and decrease not in buttons:
        return 1
    if decrease in pressed and increase not in buttons:
        return -1
    return 0


def cycle_selection(choices, current, step):
    return choices[(choices.index(current) + step) % len(choices)]


def request_setup(controller, source, action, axis=None, side=None):
    try:
        controller.configure_devices(action, axis, side, source=source)
    except CommandRejected as error:
        controller.notice = str(error)


def set_pendant(controller, source, **fields):
    try:
        controller.change_pendant(source=source, **fields)
    except CommandRejected as error:
        controller.notice = str(error)


def parameter_buttons(controller, source, buttons, pressed, started, now):
    if buttons & {'select_left', 'select_right', 'parameter_direction'}:
        axis_step = button_step(buttons, pressed, 'select_right', 'select_left')
        fields = {}
        if axis_step:
            fields['parameter_axis'] = cycle_selection(AXES, controller.pendant_parameter_axis, axis_step)
        if 'parameter_direction' in pressed:
            fields['parameter_side'] = 'virtual' if controller.pendant_parameter_side == 'physical' else 'physical'
        if fields:
            set_pendant(controller, source, **fields)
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
    request_setup(controller, source, action, controller.pendant_parameter_axis, controller.pendant_parameter_side)
    return None


class PendantInteraction:
    def __init__(self, source):
        self.source = source
        self.active = self.armed = self.previous_trigger = False
        self.previous_neutral = False
        self.previous_buttons = None
        self.hold = None
        self.selection = None
        self.parameter_started = None
        self.operator_revision = None
        self.triangle = None

    def production_buttons(self, controller, buttons, pressed, auto):
        if controller.state != 'Ready' or controller.execution or 'stop' in buttons:
            self.triangle = None
            return
        production = controller.production
        plan = controller.auto

        def request(action, **fields):
            try:
                production.command(self.source, action, **fields)
            except (CommandRejected, ValueError) as error:
                controller.notice = str(error)

        if auto:
            step = button_step(buttons, pressed, 'speed_down', 'speed_up')
            horizontal = button_step(buttons, pressed, 'select_right', 'select_left')
            if step:
                request('select', row=(plan.row + step) % len(plan.rows))
            elif horizontal:
                choices = ['', *sorted(production.recipes.saved)]
                request('select', row=plan.row, name=cycle_selection(choices, plan.rows[plan.row], horizontal))
            elif 'parameter_direction' in pressed:
                request('repeat')
        elif 'parameter_direction' in pressed:
            if production.teaching:
                request('point', point=(production.point + 1) % 10)
            elif production.recipes.saved:
                choices = sorted(production.recipes.saved)
                production.selected = cycle_selection(choices, production.selected, 1)
        if buttons - {'homing'}:
            self.triangle = None
        elif 'homing' in pressed:
            self.triangle = monotonic(), production.teaching
        elif self.triangle:
            started, teaching = self.triangle
            if teaching != production.teaching:
                self.triangle = None
            elif monotonic() - started >= 1.0:
                self.triangle = None
                request('start' if auto else 'save' if teaching else 'teach', point=0)
            elif 'homing' not in buttons:
                self.triangle = None
                if teaching and not auto:
                    request('register')

    def dispatch(self, controller, action, **data):
        try:
            controller.dispatch(action, self.source, **data)
            return True
        except CommandRejected:
            return False

    def receive(self, controller, sample, operator_revision):
        sticks, jog, trigger, buttons = sample
        pressed = buttons if self.previous_buttons is None else buttons - self.previous_buttons
        stop = 'stop' in buttons
        selected = controller.source == self.source and operator_revision == controller.operator_revision
        if selected and self.operator_revision != controller.operator_revision:
            self.operator_revision = controller.operator_revision
            self.armed = False
            self.hold = None
            self.parameter_started = None
        connected = controller.devices.motion.connected
        current = (controller.pendant_mode, controller.pendant_axis)
        if current != self.selection:
            self.armed = False
            self.selection = current
            self.parameter_started = None
        mode = current[0]
        multi = mode == 'Multi'
        setup_mode = mode in SETUP_MODES
        axes = AXES if multi else (current[1],)
        raw = sticks if multi else (jog,)
        neutral = all(abs(value) < 0.2 for value in raw)
        all_sticks_neutral = all(abs(value) < 0.2 for value in (*sticks, jog))
        settled = all_sticks_neutral and not trigger and not self.previous_trigger
        if selected:
            controller.pendant_input_neutral = settled
        inputs = {name: scale_stick(value) for name, value in zip(axes, raw)}
        if multi and selected and connected and not stop and controller.state not in {'Init', 'Fault'}:
            controller.observe_pendant_pv_input(inputs)
        if not selected or not connected or not self.armed or stop or not self.active:
            self.triangle = None
        if 'stop' in pressed:
            self.dispatch(controller, 'stop')
        elif ('fault_reset' in pressed and self.previous_buttons is not None and not stop
              and selected and connected and controller.state in {'Fault', 'Ready'}
              and not trigger and not self.previous_trigger
              and all_sticks_neutral):
            self.dispatch(controller, 'recover')
        if not selected or not connected or controller.state in {'Init', 'Fault'}:
            if self.active or self.hold:
                controller.input_lost(self.source)
            self.armed = False
            self.hold = None
            self.parameter_started = None
        elif not self.active or not self.armed:
            self.armed = all_sticks_neutral and not trigger and not buttons
        elif 'mode_toggle' in pressed and not stop and settled:
            self.parameter_started = None
            next_mode = PENDANT_MODES[(PENDANT_MODES.index(mode) + 1) % len(PENDANT_MODES)]
            set_pendant(controller, self.source, mode=next_mode)
        elif mode == 'Auto':
            if hasattr(controller, 'production'):
                self.production_buttons(controller, buttons, pressed, True)
        elif setup_mode:
            if stop or not settled or controller.state != 'Ready':
                self.parameter_started = None
            elif mode == 'ParameterSync':
                self.parameter_started = parameter_buttons(controller, self.source, buttons, pressed,
                                                            self.parameter_started, monotonic())
            elif 'homing' in pressed:
                request_setup(controller, self.source, 'alignment')
        else:
            if multi and all_sticks_neutral and not stop and hasattr(controller, 'production'):
                self.production_buttons(controller, buttons, pressed, False)
            else:
                self.triangle = None
            # A confirmed neutral stop completes the PV execution and releases its hold.
            if multi and self.hold and controller.state == 'Ready' and (neutral or self.previous_neutral):
                self.hold = None
            if trigger != self.previous_trigger and not stop:
                self.dispatch(controller, 'enable' if trigger else 'disable', axes=axes)
                if not trigger:
                    self.hold = None
            if not stop:
                vertical_step = 0
                if controller.state == 'Ready' and neutral:
                    vertical_step = button_step(buttons, pressed, 'speed_up', 'speed_down')
                if not multi and settled and vertical_step:
                    set_pendant(controller, self.source, axis=cycle_selection(AXES, current[1], vertical_step))
                    # The Pendant changed axes with L2 released and all sticks neutral.
                    self.selection = (mode, controller.pendant_axis)
                elif not multi and settled and 'parameter_direction' in pressed:
                    # Cross changes the current mode's option.
                    self.dispatch(controller, 'jog_speed')
                elif 'homing' in pressed and not multi:
                    self.dispatch(controller, 'home', axes=axes)
                if controller.state == 'Ready' and neutral:
                    if multi and vertical_step:
                        set_pendant(controller, self.source, speed_step=vertical_step)
                    loader_step = button_step(buttons, pressed, 'select_right', 'select_left')
                    if loader_step and len(controller.devices.loader_names) > 1:
                        set_pendant(controller, self.source, loader=cycle_selection(
                            controller.devices.loader_names, controller.pendant_loader, loader_step,
                        ))
                loader_buttons = buttons & {'loader_initial', 'loader_opposite'}
                if neutral and len(loader_buttons) == 1 and not pressed & {'select_left', 'select_right'}:
                    button = next(iter(loader_buttons))
                    if button in pressed:
                        self.dispatch(controller, 'loader', direction=button.removeprefix('loader_'))
            if not trigger or stop or (neutral and not multi):
                if self.hold:
                    controller.input_lost(self.source)
                    self.hold = None
            elif self.hold:
                controller.hold(self.source, self.hold, True, inputs=inputs if multi else None)
            elif trigger and max(map(abs, raw)) > 0.35:
                candidate = uuid4().hex
                action = 'pv' if multi else 'jog'
                data = {'inputs': inputs} if multi else {
                    'direction': 'positive' if raw[0] > 0 else 'negative'
                }
                if self.dispatch(controller, action, axes=axes, hold=candidate, **data):
                    self.hold = candidate
        self.active = selected
        self.previous_trigger = trigger
        self.previous_neutral = neutral
        self.previous_buttons = buttons


async def read_pendant(controller, config=None):
    reader = PendantInput(config)
    loop = asyncio.get_running_loop()
    # SDL discovery and hotplug stay on one worker, off the TCP/lease loop.
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='dt-pendant')
    interactions = {}
    try:
        await loop.run_in_executor(worker, reader.open)
        while True:
            operator_revision = controller.operator_revision
            samples = await loop.run_in_executor(worker, reader.poll, controller.source, output_intent(controller))
            for source in interactions.keys() - samples.keys():
                controller.disconnect_source(source)
                del interactions[source]
            controller.pendant_connected = bool(samples)
            for source, sample in samples.items():
                if source not in interactions:
                    controller.connect_source(source)
                    interactions[source] = PendantInteraction(source)
                interactions[source].receive(controller, sample, operator_revision)
            await asyncio.sleep(0.02)
    finally:
        for source in interactions:
            controller.disconnect_source(source)
        controller.pendant_connected = False
        controller.pendant_input_neutral = False
        try:
            await loop.run_in_executor(worker, reader.close)
        finally:
            worker.shutdown(wait=False)


def scale_stick(value):
    magnitude = max(0.0, min(1.0, (abs(value) - 0.2) / 0.8))
    return magnitude if value >= 0 else -magnitude
