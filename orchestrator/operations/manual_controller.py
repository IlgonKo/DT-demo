import asyncio
from dataclasses import dataclass, field

from orchestrator.devices.device_manager import AXIS_MODE_DISPLAYS, SIDES, target_label
from orchestrator.interfaces.motion_server.client import MotionRejected


@dataclass
class Execution:
    action: str
    source: str
    hold: str | None = None
    expires_at: float = 0.0
    axes: tuple = ()
    jog_axis: str | None = None
    inputs: dict = field(default_factory=dict)
    loader_targets: tuple = ()
    target_mode: str = 'DT'
    stop_after: int | None = None
    pv_neutral_pending: bool = False
    auto_stop: bool = False


@dataclass(frozen=True)
class PvLimitSettings:
    approach_speed: float = 5.0
    approach_margin: float = 5.0
    stop_margin: float = 3.0
    reaction_seconds: float = 0.25

    def braking_distance(self, speed, deceleration):
        return speed * self.reaction_seconds + speed**2 / (2 * deceleration)


DEFAULT_PV_LIMIT_SETTINGS = PvLimitSettings()
DEFAULT_PP_SPEED_MM_S = 5.0
HOMING_MODE_DISPLAY = 6
OPERATING_MODE_DISPLAYS = frozenset((-3, 1, 3, 8))
HOMING_ERROR_MASK = 1 << 13
REFERENCED_MASK = 1 << 15
HOMING_START_RESPONSE_SECONDS = 3.0
HOMING_FIRST_CHECK_SECONDS = 2.0


@dataclass
class PvAxisLimitState:
    slow_direction: int = 0
    stop_direction: int = 0
    reversal_armed: bool = False
    stop_feedback_version: int = -1
    settings: PvLimitSettings = DEFAULT_PV_LIMIT_SETTINGS

    def observe_input(self, request, stopped):
        if not stopped or request * self.stop_direction > 0:
            self.reversal_armed = False
        elif request == 0:
            self.reversal_armed = True

    def velocity(self, request, feedback, limits, previous, *, stopped):
        if self.stop_direction:
            if not stopped or not self.reversal_armed or request * self.stop_direction >= 0:
                return 0.0
            self.stop_direction = 0
            self.reversal_armed = False
        if not request:
            return 0.0

        direction = 1 if request > 0 else -1
        if self.slow_direction != direction:
            self.slow_direction = 0
        edge = limits.upper if direction > 0 else limits.lower
        distance = (edge - feedback.position) * direction
        deceleration = limits.deceleration
        actual = max(0.0, direction * feedback.velocity)
        wanted = min(abs(request), limits.max_velocity)
        slow = min(self.settings.approach_speed, limits.max_velocity)
        starting = direction * previous <= 0
        stop_distance = self.settings.braking_distance(actual, deceleration)
        if starting:
            # A new command must have room to stop even if its first feedback still reports zero speed.
            stop_distance = max(stop_distance, self.settings.braking_distance(min(wanted, slow), deceleration))
        if distance <= stop_distance + self.settings.stop_margin:
            self.stop_direction = direction
            self.reversal_armed = False
            return 0.0

        speeding_up = wanted > direction * previous
        approach_speed = max(actual, wanted) if speeding_up else actual
        approach_distance = (self.settings.braking_distance(approach_speed, deceleration)
                             + self.settings.braking_distance(slow, deceleration))
        if distance <= approach_distance + self.settings.approach_margin:
            self.slow_direction = direction
        return direction * (min(wanted, slow) if self.slow_direction else wanted)


class ManualController:
    def __init__(self, devices, wait_feedback, jog_ack_timeout, pv_speed=10.0, *,
                 pv_limit_settings=DEFAULT_PV_LIMIT_SETTINGS, stop_timeout=2.0):
        self.devices = devices
        self.wait_feedback = wait_feedback
        self.jog_ack_timeout = jog_ack_timeout
        self.pv_speed = pv_speed
        self.pv_limit_settings = pv_limit_settings
        self.stop_timeout = stop_timeout
        self.pv_status = {}
        self.pv_limit_states = {}

    def pv_axis_stopped(self, mode, name):
        return self.devices.process_data_valid and all(
            (axis := self.devices.axis_feedback[side].get(name)) is not None and not axis.moving
            for side in SIDES[mode]
        )

    def observe_pv_input(self, mode, inputs):
        for name, request in inputs.items():
            limit = self.pv_limit_states.get((mode, name))
            if limit and limit.stop_direction:
                stopped = self.devices.version > limit.stop_feedback_version and self.pv_axis_stopped(mode, name)
                limit.observe_input(request, stopped)

    async def execute(self, execution, data):
        action = execution.action
        axes = execution.axes
        mode = execution.target_mode
        axis_command = self.devices.axis_command

        async def wait(predicate, names=axes):
            await self.wait_feedback(names, predicate, target_mode=mode)

        if action == 'authority':
            command = 'request' if data['enabled'] else 'release'
            await self.devices.motion.request(f'system/authority/{command}')
            await wait(lambda _: self.devices.authority == data['enabled'])
        elif action in {'enable', 'disable'}:
            await self.devices.axis_group(action, axes, target_mode=mode)
            await wait(lambda states: all(
                axis.enabled == (action == 'enable') and not axis.moving for axis in states.values()
            ))
        elif action == 'axis_mode':
            await self.set_axis_mode(axes, mode, data['axis_mode'])
        elif action == 'pp':
            positions = data['positions']
            speeds = data.get('profile_velocities')
            targets = self.devices.axis_targets(axes, mode)
            speed_fields = ({'profile_velocity': DEFAULT_PP_SPEED_MM_S} if speeds is None else
                            {'profile_velocities': [speeds[target.name] for target in targets]})
            await self.devices.command_axis_group(
                'move_abs', targets, positions=[positions[target.name] for target in targets],
                **speed_fields,
            )
            await wait(lambda states: all(
                axis.idle and abs(axis.position - positions[name]) <= 0.02
                for (_, name), axis in states.items()
            ))
        elif action == 'loader':
            direction = data['direction']
            targets = execution.loader_targets

            def at_endpoint(_):
                return all((loader := self.devices.loaders.get(target)) is not None
                           and loader.at_commanded_endpoint(direction) for target in targets)

            if at_endpoint({}):
                return
            accepted = []
            for target in targets:
                try:
                    await self.devices.command_loader(direction, target=target)
                except (MotionRejected, RuntimeError) as error:
                    if accepted:
                        raise type(error)(f'접수 · {", ".join(accepted)} / {error}') from error
                    raise
                accepted.append(target_label(*target))
            await wait(at_endpoint)
        elif action == 'home':
            # Motion Server exposes a single homing operation, so finish each target before starting the next.
            for target in self.devices.axis_targets(axes, mode):
                await self.home_axis(target, mode)
        elif action == 'jog':
            for target in self.devices.axis_targets(axes, mode):
                await axis_command('jog_start', target, direction=data['direction'], speed=data['jog_speed'],
                                   timeout=self.jog_ack_timeout)
            await asyncio.Future()
        elif action == 'pv':
            await self.run_pv(execution, data.get('pv_speed', self.pv_speed), data['pv_limits'])

    async def set_axis_mode(self, names, target_mode, requested, *, confirmation_timeout=None):
        display = AXIS_MODE_DISPLAYS[requested]
        states = self.devices.axis_states(names, target_mode)
        changing = tuple(target for target in self.devices.axis_targets(names, target_mode)
                         if (axis := states[target.side, target.name]) is None or axis.mode_display != display)
        if not changing:
            return

        after = self.devices.version
        await self.devices.set_modes(changing, requested)
        async with asyncio.timeout(confirmation_timeout):
            await self.wait_feedback(names, lambda axes: all(axis.mode_display == display for axis in axes.values()),
                                     after=after, target_mode=target_mode)

    async def home_axis(self, target, mode):
        # Sync Home is sequential. Recheck this axis after the other side finishes.
        if not self.devices.axis_feedback[target.side][target.name].idle:
            await self.wait_feedback((target.name,), lambda states: states[target.side, target.name].idle,
                                     target_mode=mode)
        await self.devices.axis_command('home', target,
                                        timeout=max(self.devices.command_timeout, HOMING_START_RESPONSE_SECONDS))
        await asyncio.sleep(HOMING_FIRST_CHECK_SECONDS)
        label = target_label(target.side, target.name)

        def homing_finished(states):
            axis = states[target.side, target.name]
            if axis.fault:
                raise RuntimeError(f'Homing 실패 · {label} 축 Fault')
            if axis.mode_display == HOMING_MODE_DISPLAY and axis.statusword & HOMING_ERROR_MASK:
                raise RuntimeError(f'Homing 실패 · {label} Homing Error')
            if axis.mode_display not in OPERATING_MODE_DISPLAYS or axis.moving:
                return False
            if not axis.statusword & REFERENCED_MASK:
                raise RuntimeError(f'Homing 실패 · {label} 원점 미확인')
            return True

        await self.wait_feedback((target.name,), homing_finished, target_mode=mode)

    async def run_pv(self, execution, pv_speed, limits):
        loop = asyncio.get_running_loop()
        names = execution.axes
        mode = execution.target_mode
        targets = self.devices.axis_targets(names, mode)
        reference_side = 'physical' if mode == 'Sync' else 'virtual'
        try:
            try:
                await self.set_axis_mode(names, mode, 'pv', confirmation_timeout=self.devices.command_timeout)
            except TimeoutError as error:
                raise RuntimeError('대상 축 PV 모드 전환 확인 시간 초과') from error

            limit_states = {
                name: self.pv_limit_states.setdefault((mode, name), PvAxisLimitState(settings=self.pv_limit_settings))
                for name in names
            }
            for limit_state in limit_states.values():
                limit_state.slow_direction = 0
            previous = dict.fromkeys(names, 0.0)
            version = self.devices.version
            neutral_deadline = None
            while True:
                states = self.devices.axis_states(names, mode)
                unconfirmed = [target_label(side, name) for (side, name), axis in states.items()
                               if axis is None or axis.mode_display != AXIS_MODE_DISPLAYS['pv']]
                if unconfirmed:
                    raise RuntimeError(f'{", ".join(unconfirmed)} 축 PV 모드 미확인')
                inputs = execution.inputs
                # Preserve a neutral transition even if a new input arrives between feedback samples.
                neutral = execution.pv_neutral_pending or not any(inputs.values())
                execution.pv_neutral_pending = False
                velocities = {}
                for name in names:
                    request = 0.0 if neutral else inputs[name] * pv_speed
                    limit = limits[name]
                    feedback = states[reference_side, name]
                    limit_state = limit_states[name]
                    previous_stop = limit_state.stop_direction
                    speed = limit_state.velocity(request, feedback, limit, previous[name],
                                                 stopped=self.pv_axis_stopped(mode, name))
                    if limit_state.stop_direction and limit_state.stop_direction != previous_stop:
                        limit_state.stop_feedback_version = version
                    velocities[name] = speed
                    self.pv_status[name] = {'requested': request, 'commanded': speed,
                                            'lower': limit.lower, 'upper': limit.upper}
                if velocities != previous:
                    await self.devices.command_axis_group(
                        'move_vel', targets, velocities=[velocities[target.name] for target in targets],
                        timeout=self.jog_ack_timeout,
                    )
                    previous = velocities
                if not neutral or any(execution.inputs.values()):
                    neutral_deadline = None
                elif neutral_deadline is None:
                    neutral_deadline = loop.time() + self.stop_timeout
                    version = self.devices.version
                elif loop.time() >= neutral_deadline:
                    raise RuntimeError('PV 중립 정지 확인 시간 초과')
                elif all(self.pv_axis_stopped(mode, name) for name in names):
                    return
                async with asyncio.timeout(0.5):
                    await self.wait_feedback(names, lambda _: True, after=version, target_mode=mode)
                version = self.devices.version
        finally:
            self.pv_status = {}
