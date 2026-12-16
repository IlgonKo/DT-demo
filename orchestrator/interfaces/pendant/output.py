import logging
import re
from dataclasses import dataclass

from orchestrator.devices.device_manager import AXES


LOG = logging.getLogger(__name__)
MOTION_RUMBLE_DURATION_MS = 1000
MOTION_RUMBLE_REFRESH_SECONDS = 0.25
LIGHTBAR_RETRY_SECONDS = 0.1
# SDL 2 suppresses identical LED requests for five seconds.
LIGHTBAR_REFRESH_SECONDS = 5.1
LIGHT_STATES = {
    'fault': ('#FF0000', 500),
    'warning': ('#FFB400', 1000),
    'homing': ('#A03CFF', 1000),
    'teaching': ('#FF0080', 0),
    'auto_ready': ('#00FF00', 0),
    'auto_running': ('#00FF00', 1000),
    'moving': ('#0091DC', 0),
    'authority': ('#00B4B4', 0),
    'connected': ('#0050FF', 0),
    'off': ('#000000', 0),
}


@dataclass(frozen=True)
class OutputIntent:
    light: str = 'off'
    axis_fault: bool | None = None
    axis_moving: bool = False
    loader_moving: bool = False
    pulse: tuple | None = None


def output_intent(controller):
    devices = controller.devices
    connected = devices.motion.connected
    states = {}
    loader_moving = False
    if connected and devices.process_data_valid:
        states = {
            (side, name): axis for (side, name), axis in devices.axis_states(AXES, controller.target_mode).items()
            if name in devices.axis_mapping[side]
        }
        loader_targets = controller.include_reference_loader(devices.loader_targets(controller.target_mode))
        loader_moving = any(
            (loader := devices.loaders.get(target)) is not None and not loader.conflicting and not loader.stopped
            for target in loader_targets
        )
    known_axes = [axis for axis in states.values() if axis is not None]
    axis_fault = any(axis.fault for axis in known_axes)
    moving = any(axis.moving for axis in known_axes)
    auto = getattr(controller, 'pendant_mode', None) == 'Auto'
    if controller.state == 'Fault' or devices.server_fault or axis_fault:
        light = 'fault'
    elif connected and (devices.server_warning or any(axis.statusword & 0x0080 for axis in known_axes)):
        light = 'warning'
    elif connected and controller.execution and controller.execution.action == 'home':
        light = 'homing'
    elif connected and getattr(getattr(controller, 'production', None), 'teaching', False):
        light = 'teaching'
    elif connected and auto:
        light = 'auto_running' if controller.state == 'Running' else 'auto_ready'
    elif moving:
        light = 'moving'
    elif connected and devices.authority:
        light = 'authority'
    elif connected:
        light = 'connected'
    else:
        light = 'off'
    # Unknown feedback does not count as an axis Fault clearing.
    fault_known = axis_fault or bool(states and len(known_axes) == len(states))
    return OutputIntent(light, axis_fault if fault_known else None, moving and not auto,
                        loader_moving and not auto, getattr(controller, 'haptic_event', None))


def fraction(value, field):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f'{field} must be between 0 and 1')
    return value


def enabled(settings, field):
    value = settings.get('enabled', True)
    if not isinstance(value, bool):
        raise ValueError(f'{field}.enabled must be a boolean')
    return value


def rumble_strength(settings, name, low, high):
    return (fraction(settings.get('low_frequency', low), f'haptics.{name}.low_frequency'),
            fraction(settings.get('high_frequency', high), f'haptics.{name}.high_frequency'))


class PendantLightbar:
    def __init__(self, config):
        lightbar = config.get('lightbar', {})
        self.enabled = enabled(lightbar, 'lightbar')
        brightness = fraction(lightbar.get('brightness', 0.35), 'lightbar.brightness')
        states = lightbar.get('states', {})
        if set(states) - LIGHT_STATES.keys():
            raise ValueError('Unknown Pendant lightbar state')
        self.lights = {}
        for name, (default_color, default_period) in LIGHT_STATES.items():
            setting = states.get(name, {})
            color = setting.get('color', default_color)
            period = setting.get('blink_period_ms', default_period)
            if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                raise ValueError(f'lightbar.states.{name}.color must use #RRGGBB')
            if type(period) is not int or period < 0:
                raise ValueError(f'lightbar.states.{name}.blink_period_ms must be a nonnegative integer')
            rgb = tuple(round(int(color[index:index + 2], 16) * brightness) for index in (1, 3, 5))
            self.lights[name] = rgb, period / 1000
        self.state = None
        self.since = 0.0

    def color(self, state, now):
        if not self.enabled:
            return None
        if state != self.state:
            self.state, self.since = state, now
        color, period = self.lights[state]
        if state == 'off' or (period and (now - self.since) % period >= period / 2):
            return (0, 0, 0)
        return color


class PendantOutput:
    def __init__(self, config):
        haptics = config.get('haptics', {})
        self.haptics_enabled = enabled(haptics, 'haptics')
        alarm = haptics.get('alarm', {})
        duration = alarm.get('duration_ms', 2000)
        if type(duration) is not int or duration <= 0:
            raise ValueError('haptics.alarm.duration_ms must be a positive integer')
        self.rumble_effects = {
            'motion': (*rumble_strength(haptics.get('motion', {}), 'motion', 0.05, 0.10),
                       MOTION_RUMBLE_DURATION_MS),
            'loader': (*rumble_strength(haptics.get('loader', {}), 'loader', 0.30, 0.40),
                       MOTION_RUMBLE_DURATION_MS),
            'alarm': (*rumble_strength(alarm, 'alarm', 0.80, 1.00), duration),
        }
        self.previous_axis_fault = None
        self.failed_methods = set()
        self.applied_color = None
        self.light_refresh_at = 0.0
        self.light_retry_at = 0.0
        self.rumble_mode = 'off'
        self.rumble_refresh_at = 0.0
        self.alarm_until = 0.0

    def update(self, joystick, intent, now, *, light_color=None, allow_haptics=True):
        if not allow_haptics or joystick is None or intent.axis_fault is None:
            self.alarm_until = 0.0
        elif intent.axis_fault and self.previous_axis_fault is False:
            self.alarm_until = now + self.rumble_effects['alarm'][2] / 1000
            self.rumble_mode = None
        if intent.axis_fault is not None:
            self.previous_axis_fault = intent.axis_fault
        if joystick is None:
            return
        if (light_color is not None and now >= self.light_retry_at
                and (light_color != self.applied_color or now >= self.light_refresh_at)):
            if self.invoke(joystick, 'set_led', light_color):
                self.applied_color = light_color
                self.light_refresh_at = now + LIGHTBAR_REFRESH_SECONDS
                self.light_retry_at = 0.0
            else:
                self.light_retry_at = now + LIGHTBAR_RETRY_SECONDS
        if self.haptics_enabled:
            self.update_rumble(joystick, intent if allow_haptics else OutputIntent(), now)

    def update_rumble(self, joystick, intent, now):
        if now < self.alarm_until:
            mode = 'alarm'
        elif intent.pulse and self.play_pulse(joystick, intent.pulse, now):
            return
        elif intent.loader_moving:
            mode = 'loader'
        elif intent.axis_moving:
            mode = 'motion'
        else:
            mode = 'off'
        continuous = mode in ('motion', 'loader')
        if mode == self.rumble_mode and (not continuous or now < self.rumble_refresh_at):
            return
        if mode == 'off':
            self.invoke(joystick, 'stop_rumble')
        else:
            self.invoke(joystick, 'rumble', *self.rumble_effects[mode])
        if continuous:
            self.rumble_refresh_at = now + MOTION_RUMBLE_REFRESH_SECONDS
        self.rumble_mode = mode

    def play_pulse(self, joystick, pulse, now):
        name, started = pulse
        short = name in {'register', 'save'}
        duration = 150 if short else 300
        elapsed = (now - started) * 1000
        index, offset = divmod(elapsed, duration + 120)
        if index >= (2 if name in {'save', 'complete'} else 1):
            return False
        if offset < duration and self.rumble_mode != (pulse, index):
            effect = self.rumble_effects['motion' if short else 'loader']
            self.invoke(joystick, 'rumble', *effect[:2], duration)
            self.rumble_mode = (pulse, index)
        return True

    def clear(self, joystick, *, lightbar_enabled):
        if self.haptics_enabled:
            self.invoke(joystick, 'stop_rumble')
        if lightbar_enabled:
            self.invoke(joystick, 'set_led', (0, 0, 0))
        self.applied_color = None
        self.light_refresh_at = 0.0
        self.light_retry_at = 0.0
        self.alarm_until = 0.0
        self.rumble_mode = 'off'
        self.rumble_refresh_at = 0.0
        self.previous_axis_fault = None
        self.failed_methods.clear()

    def invoke(self, joystick, method, *args):
        try:
            if getattr(joystick, method)(*args) is not False:
                return True
            detail = 'unsupported by the connected controller'
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError, OverflowError) as error:
            detail = str(error)
        if method not in self.failed_methods:
            LOG.warning('Pendant %s: %s', method, detail)
            self.failed_methods.add(method)
        return False
