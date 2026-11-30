import asyncio
import math
from dataclasses import dataclass, field

from orchestrator.devices.device_manager import target_label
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


def pv_velocity(request, state, limits, speed, reaction=0.25, margin=0.25):
    if not request:
        return 0.0
    sign = math.copysign(1.0, request)
    edge = limits.upper if sign > 0 else limits.lower
    distance = max(0.0, (edge - state.position) * sign - margin)
    # v*t + v²/(2*a) <= available travel.
    deceleration = limits.deceleration
    safe_speed = 2 * distance / (
        math.sqrt(reaction**2 + 2 * distance / deceleration) + reaction
    )
    observed = max(0.0, sign * state.velocity)
    if observed * reaction + observed**2 / (2 * deceleration) > distance:
        return 0.0
    return sign * min(abs(request) * speed, limits.max_velocity, safe_speed)


class ManualController:
    def __init__(self, devices, wait_feedback, jog_ack_timeout, pv_speed=10.0):
        self.devices = devices
        self.wait_feedback = wait_feedback
        self.jog_ack_timeout = jog_ack_timeout
        self.pv_speed = pv_speed
        self.pv_status = {}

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
        elif action == 'pp':
            positions = data['positions']
            targets = self.devices.axis_targets(axes, mode)
            await self.devices.set_modes(targets, 'pp')
            await self.devices.command_axis_group(
                'move_abs', targets, positions=[positions[target.name] for target in targets],
                profile_velocity=5.0,
            )
            await wait(lambda states: all(
                not axis.moving and abs(axis.position - positions[name]) <= 0.02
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
                await axis_command('home', target)
                while True:
                    status = await axis_command('status', target)
                    homing = status.get('homing', {})
                    if homing.get('state') == 'complete':
                        break
                    if homing.get('state') not in {'running', 'starting'} and not homing.get('active'):
                        detail = homing.get('message') or 'Homing 완료를 확인하지 못함'
                        raise RuntimeError(f'{target_label(target.side, target.name)}: {detail}')
                    await asyncio.sleep(0.1)
                await self.wait_feedback(
                    (target.name,), lambda states: not states[target.side, target.name].moving,
                    target_mode=mode,
                )
        elif action == 'jog':
            for target in self.devices.axis_targets(axes, mode):
                await axis_command('jog_start', target, direction=data['direction'], speed='slow',
                                   timeout=self.jog_ack_timeout)
            await asyncio.Future()
        elif action == 'pv':
            await self.run_pv(execution)
        elif action == 'recover':
            targets = self.devices.axis_targets(axes, mode)
            faulted = tuple(target for target in targets
                            if self.devices.axis_feedback[target.side][target.name].fault)
            if faulted:
                await self.devices.command_axis_group('fault_reset', faulted)
            await wait(lambda states: not self.devices.server_fault and all(
                not axis.moving and not axis.fault for axis in states.values()
            ) and all((loader := self.devices.loaders.get(target)) is not None and not loader.conflicting
                      for target in execution.loader_targets))

    async def run_pv(self, execution):
        names = execution.axes
        mode = execution.target_mode
        targets = self.devices.axis_targets(names, mode)
        try:
            limits = await self.devices.read_pv_limits(names) if mode == 'DT' else {}
            await self.devices.set_modes(targets, 'pv')
            # A controlled PP stop can leave Halt set. Arm PV with neutral input before moving.
            await self.devices.command_axis_group(
                'move_vel', targets, velocities=[0.0] * len(targets), timeout=self.jog_ack_timeout,
            )
            previous = dict.fromkeys(names, 0.0)
            version = self.devices.version
            while True:
                async with asyncio.timeout(0.5):
                    await self.wait_feedback(names, lambda _: True, after=version, target_mode=mode)
                version = self.devices.version
                velocities = {}
                for name in names:
                    requested = execution.inputs[name] * self.pv_speed
                    speed = requested
                    status = {'requested': requested}
                    if mode == 'DT':
                        limit = limits[name]
                        speed = pv_velocity(execution.inputs[name], self.devices.axis_feedback['virtual'][name],
                                            limit, self.pv_speed)
                        status.update(lower=limit.lower, upper=limit.upper)
                    velocities[name] = speed
                    self.pv_status[name] = status | {'commanded': speed}
                if velocities != previous:
                    await self.devices.command_axis_group(
                        'move_vel', targets, velocities=[velocities[target.name] for target in targets],
                        timeout=self.jog_ack_timeout,
                    )
                    previous = velocities
        finally:
            self.pv_status = {}
