"""One Auto Start owns all movement across Recipe boundaries."""
import asyncio

from orchestrator.devices.device_manager import AXES
from orchestrator.operations.recipe_manager import check_positions

Z = ('Z',)
LOADERS = ('Loader1', 'Loader2')
POSITION_TOLERANCE_MM = 0.02
PP_TARGET_REACHED = 1 << 10


async def parallel(*operations):
    # gather alone leaves the other branch running after the first error.
    tasks = [asyncio.create_task(operation) for operation in operations]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class AutoController:
    def __init__(self, system):
        self.system = system
        self.rows = [''] * 4
        self.row = 0
        self.repeat = False
        self.counts = [0] * 4
        self.phase = '대기'
        self.active = None
        self.point = None
        self.loader_phase = False
        self.loaded = None
        self.running = False

    def snapshot(self):
        return dict(rows=list(self.rows), row=self.row, repeat=self.repeat, counts=list(self.counts),
                    completed=sum(self.counts), phase=self.phase, active=self.active, point=self.point)

    def begin(self):
        self.phase = '시작 조건 확인'
        self.counts = [0] * 4
        self.active = self.point = None

    async def run(self, execution, setup, sequence, repeat):
        self.mode = execution.target_mode
        self.execution = execution
        self.devices = self.system.devices
        self.timeouts = self.system.motion_timeouts
        self.setup = setup
        try:
            limits = await self.devices.read_position_limits(self.mode)
            check_positions(limits, [setup, *(recipe for _, recipe in sequence)])
            self.system.check_auto_devices()
            await self.prepare()
            await self.return_home()
            while True:
                for index, recipe in sequence:
                    if self.active is not None:
                        await self.transition()
                    self.active = index
                    await self.enter(recipe)
                    await self.path(recipe)
                if not repeat:
                    break
            await self.return_home()
            self.counts[self.active] += 1
            self.running = False
            await self.servo_off(self.mode)
            self.phase = '정상 완료'
            self.system.pulse('complete')
        except TimeoutError as exc:
            raise RuntimeError(f'Auto {self.phase} 시간 초과') from exc
        finally:
            self.running = False
            self.loader_phase = False
            self.loaded = self.active = self.point = None

    async def prepare(self):
        self.phase = 'Servo On 확인'
        targets = tuple(t for t in self.devices.axis_targets(AXES, self.mode)
                        if not self.devices.axis_feedback[t.side][t.name].enabled)
        async with asyncio.timeout(self.timeouts.servo_on):
            if targets:
                await self.devices.command_axis_group('enable', targets)
            await self.wait(AXES, lambda states: all(a.enabled and not a.moving for a in states.values()))
        self.phase = 'PP 전환 확인'
        async with asyncio.timeout(self.timeouts.pp):
            await self.wait_idle(AXES)
            await self.system.manual.set_axis_mode(AXES, self.mode, 'pp')
            await self.wait(AXES, lambda states: all(
                a.enabled and a.idle and a.mode_display == 1 for a in states.values()))
        self.running = True
        self.guard()

    async def servo_off(self, mode):
        self.phase = 'Servo Off 확인'
        async with asyncio.timeout(self.system.motion_timeouts.servo_on):
            await self.system.devices.axis_group('disable', AXES, target_mode=mode)
            await self.system.wait_feedback(AXES, lambda states: all(
                not a.enabled and not a.moving for a in states.values()), target_mode=mode)

    async def wait(self, names, predicate):
        await self.system.wait_feedback(names, predicate, target_mode=self.mode)

    def arrived(self, names, motion):
        return all(a and not a.moving and abs(a.position - getattr(motion.position, name)) <= POSITION_TOLERANCE_MM
                   for (_, name), a in self.devices.axis_states(names, self.mode).items())

    async def wait_idle(self, names):
        def ready(states):
            return all(axis and axis.idle for axis in states.values())

        if not ready(self.devices.axis_states(names, self.mode)):
            await self.wait(names, ready)

    async def wait_pp(self, names, commanded, motion):
        # The server owns the standstill window and prior PP reservation.
        # Only axes actually commanded in this step need a target-reached bit.
        await self.wait(names, lambda states: all(
            axis.idle and abs(axis.position - getattr(motion.position, name)) <= POSITION_TOLERANCE_MM
            and (name not in commanded or axis.statusword & PP_TARGET_REACHED)
            for (_, name), axis in states.items()))

    def endpoint(self, name, direction):
        return all((state := self.devices.loaders.get(t)) and state.endpoint == direction and state.stopped
                   for t in self.devices.loader_targets(self.mode, (name,)))

    def issue(self):
        if not self.running:
            return None
        if any(not a or not a.enabled or a.mode_display != 1 or not a.statusword & 0x8000
               for a in self.devices.axis_states(AXES, self.mode).values()):
            return 'Auto 축 Servo On·PP·Homing 상태 이탈'
        if self.loader_phase and any(a.moving for a in self.devices.axis_states(Z, self.mode).values()):
            return 'Loader 동작 중 Z축 이동 감지'
        if self.loaded and not self.endpoint(self.loaded, 'opposite'):
            return f'{self.loaded} Load 끝단 이탈'
        return None

    def guard(self):
        if self.system.execution is not self.execution:
            raise asyncio.CancelledError
        if issue := self.issue():
            raise RuntimeError(issue)

    async def move(self, names, motion):
        self.guard()
        async with asyncio.timeout(self.timeouts.pp):
            await self.wait_idle(names)
            self.guard()
            pending = tuple(name for name in names if not self.arrived((name,), motion))
            if not pending:
                return
            targets = self.devices.axis_targets(pending, self.mode)
            await self.devices.command_axis_group(
                'move_abs', targets,
                positions=[getattr(motion.position, t.name) for t in targets],
                profile_velocities=[getattr(motion.speeds, t.name) for t in targets])
            await self.wait_pp(names, pending, motion)

    async def loader(self, name, direction):
        async with asyncio.timeout(self.timeouts.loader):
            commanded = []
            for target in self.devices.loader_targets(self.mode, (name,)):
                self.guard()
                if not self.loader_phase:
                    raise RuntimeError('Loader 동작 단계가 아닙니다.')
                state = self.devices.loaders[target]
                if state.endpoint == direction and state.stopped:
                    continue
                await self.devices.command_loader(direction, target=target)
                commanded.append(target)
            if commanded:
                await self.wait((), lambda _: all(self.devices.loaders[t].at_commanded_endpoint(direction)
                                                    for t in commanded))

    async def return_home(self):
        self.phase = '전체 초기 복귀'
        self.point = None
        self.loaded = None
        z_moving_home = not self.arrived(Z, self.setup)

        async def unload():
            if z_moving_home:
                async with asyncio.timeout(self.timeouts.pp):
                    await self.wait_pp(Z, Z, self.setup)
            self.loader_phase = True
            await parallel(*(self.loader(name, 'initial') for name in LOADERS))

        await parallel(self.move(AXES, self.setup), unload())
        self.guard()
        if not self.arrived(AXES, self.setup) or not all(self.endpoint(n, 'initial') for n in LOADERS):
            raise RuntimeError('전체 초기 복귀 미확인')
        self.loader_phase = False

    async def transition(self):
        # No axis move between the last Dwell and the next Recipe's Load.
        self.loader_phase = True
        self.guard()
        self.phase = '이전 Loader Unload'
        previous, self.loaded = self.loaded, None
        await self.loader(previous, 'initial')
        self.guard()
        if not self.endpoint(previous, 'initial'):
            raise RuntimeError(f'{previous} Unload 미확인')
        self.counts[self.active] += 1
        if self.setup.recipe_delay_s:
            self.phase = 'Recipe 간 대기'
            await asyncio.sleep(self.setup.recipe_delay_s)

    async def enter(self, recipe):
        self.loader_phase = True
        self.phase = 'Load 준비'
        async with asyncio.timeout(self.timeouts.pp):
            await self.wait_idle(AXES)
        self.guard()
        if not (self.endpoint(recipe.loader, 'initial') or self.endpoint(recipe.loader, 'opposite')):
            raise RuntimeError(f'{recipe.loader} 끝단 및 정지를 확인하세요.')
        self.phase = f'{recipe.loader} Load'
        await self.loader(recipe.loader, 'opposite')
        self.loaded = recipe.loader
        self.guard()
        self.loader_phase = False

    async def path(self, recipe):
        for i, point in enumerate(recipe.points[:recipe.count], 1):
            self.point = i
            self.phase = f'P{i} 이동'
            motion = point.motion(recipe.speeds)
            await self.move(AXES, motion)
            self.guard()
            if not self.arrived(AXES, motion):
                raise RuntimeError(f'P{i} 도달 미확인')
            self.phase = f'P{i} Dwell'
            await asyncio.sleep(point.dwell)
        self.point = None
