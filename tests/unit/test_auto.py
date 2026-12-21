import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from orchestrator.core.system_controller import CommandRejected, MotionTimeouts, SystemController
from orchestrator.devices.device_manager import DeviceManager
from orchestrator.interfaces.hmi.api import ProductionCommand
from orchestrator.interfaces.pendant.input import PendantInteraction
from orchestrator.interfaces.pendant.output import output_intent
from orchestrator.operations.recipe_manager import AutoSetup, Recipe, RecipeManager, validate


def xyz(x, y, z):
    return dict(X=x, Y=y, Z=z)


def goals(one='Unload', two='Unload'):
    return dict(Loader1=one, Loader2=two)


HOME = dict(position=xyz(0, 0, 0), speeds=xyz(5, 6, 7), loaders=goals())


def recipe(name, loader, x=10):
    targets = goals()
    targets[loader] = 'Load'
    return dict(name=name, count=1, speeds=xyz(10, 20, 30),
                points=[dict(position=xyz(x, x+1, x+2), speeds={'Y': 9}, loaders=targets.copy()),
                        dict(position=xyz(4, 5, 6), loaders=targets.copy())])


class ProductionTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.devices = DeviceManager.from_config('config/mixed-device-manager.json')
        self.devices.motion = Mock(connected=True, request=self.request)
        self.c = SystemController(self.devices, data_dir=self.root,
                                  motion_timeouts=MotionTimeouts(pp=1, loader=1, servo_on=1))
        self.c.connect_source('HMI')
        self.c.set_operator('HMI')
        self.pos = [0] * 6
        self.words = [0x8023] * 6
        self.idle = [True] * 6
        self.di = {io: [True, False, True, False] for io in ('io0', 'io1')}
        self.do = {io: [False] * 4 for io in self.di}
        self.moves = []
        self.events = []
        self.feed()
        self.store = self.c.production.recipes
        self.store.save(validate(AutoSetup, HOME))
        self.store.save(validate(Recipe, recipe('A', 'Loader1')))
        self.store.save(validate(Recipe, recipe('B', 'Loader2', 20)))

    async def asyncTearDown(self):
        task = self.c.task
        self.c.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def feed(self, valid=True):
        self.c.receive_feedback({
            'server_health': {'initialized': True, 'runtime_state': 'normal'},
            'command_authority': {'owned_by_this_client': True}, 'process_data_valid': valid,
            'actual_positions': self.pos, 'actual_velocities': [0]*6, 'statuswords': self.words,
            'mode_displays': [1]*6,
            'motion_idle': self.idle,
            'io': {'devices': [{'id': io, 'modules': [
                {'slot': 1, 'inputs': {'digital': self.di[io]}},
                {'slot': 2, 'outputs': {'digital': self.do[io]}},
            ]} for io in self.di]},
        })

    async def request(self, cmd, **data):
        action = cmd.split('/')[-1]
        if action == 'status':
            return {'software_position_limits': [-100, 100]*6}
        if action == 'output_write':
            io = data['io']
            for write in data['writes']:
                channel = write['channel']
                self.do[io][channel] = write['value']
            self.events.append((io, channel if write['value'] else 'off'))
        else:
            self.events.append(action)
            if action == 'move_abs':
                self.moves.append(data)
                for axis in data['axes']:
                    self.words[axis] &= ~0x0400
            if action in ('enable', 'disable'):
                for i in data['axes']:
                    self.words[i] = 0x8027 if action == 'enable' else 0x8023
        return {}

    def finish_move(self, indices=None):
        move = self.moves[-1]
        for axis, position in zip(move['axes'], move['positions']):
            if indices is None or axis in indices:
                self.pos[axis] = position
                self.words[axis] |= 0x0400

    def sensors(self, *ios):
        for io in ios or self.di:
            for i in [0, 2]:
                if any(self.do[io][i:i+2]):
                    self.di[io][i:i+2] = self.do[io][i:i+2]

    async def until(self, condition):
        async with asyncio.timeout(2):
            while not condition():
                self.feed()
                if self.c.task and self.c.task.done() and not self.c.task.cancelled():
                    self.c.task.result()
                await asyncio.sleep(.002)

    async def tick(self):
        for _ in range(8):
            self.feed()
            await asyncio.sleep(0)

    def command(self, action, **data):
        return self.c.production.command('HMI', action, **data)

    def start(self, second='', repeat=False):
        self.command('mode', enabled=True)
        self.command('select', row=0, name='A')
        self.command('select', row=2, name=second)
        if repeat:
            self.command('repeat')
        self.command('start')

    async def wait_first_load(self):
        await self.until(lambda: ('io1', 1) in self.events)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.c.auto.phase, 'P1 이동')

    async def first(self):
        await self.wait_first_load()
        self.sensors()
        await self.tick()
        self.assertEqual(self.c.auto.phase, 'P1 이동')
        self.assertEqual(self.moves[0]['axes'], [3, 4, 5])
        self.assertEqual(self.moves[0]['positions'], [10, 11, 12])
        self.assertEqual(self.moves[0]['profile_velocities'], [10, 9, 30])

    async def start_transition(self):
        await self.first()
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.pos[3:], [10, 11, 12])
        self.assertNotIn(('io1', 0), self.events)

    async def test_hold_last_targets_during_delay_then_parallel_next_point_and_final_return(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0.2)))
        self.start('B')
        await self.first()
        start = asyncio.get_running_loop().time()
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.assertEqual(self.c.auto.counts, [1] + [0] * 19)
        self.assertEqual(self.di['io1'], [False, True, True, False])
        self.assertNotIn(('io1', 0), self.events)
        self.assertNotIn(('io1', 3), self.events)
        await self.until(lambda: ('io1', 3) in self.events)
        self.assertGreaterEqual(asyncio.get_running_loop().time() - start, .19)
        self.assertIn(('io1', 0), self.events)
        self.assertEqual(self.moves[1]['positions'], [20, 21, 22])
        self.finish_move()
        self.di['io1'][:2] = [True, False]
        await self.tick()
        self.assertEqual(len(self.moves), 2)
        self.sensors()
        await self.until(lambda: len(self.moves) == 3)
        self.assertEqual(self.moves[-1]['positions'], [0, 0, 0])
        self.finish_move([5])
        await self.until(lambda: ('io1', 2) in self.events)
        self.sensors()
        await self.tick()
        self.assertNotIn('disable', self.events)
        self.finish_move()
        await self.until(lambda: self.c.execution is None)
        self.assertEqual(self.c.state, 'Ready')
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(self.c.auto.counts, [1, 0, 1] + [0] * 17)
        self.assertEqual(self.c.auto.phase, '정상 완료')

    async def test_loader_only_change_then_unchanged_targets_skip_writes(self):
        data = dict(recipe('A', 'Loader1'), count=2)
        data['points'][1].update(position=xyz(10, 11, 12), loaders=goals('Load', 'Load'), dwell=5)
        self.store.save(validate(Recipe, data))
        self.start()
        await self.first()
        self.finish_move()
        await self.until(lambda: ('io1', 3) in self.events)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.events.count(('io1', 1)), 1)
        self.assertEqual(self.c.auto.phase, 'P2 이동')
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'P2 Dwell')
        self.assertEqual(self.di['io1'], [False, True, False, True])

    async def test_sync_both_loaded_in_setup_and_final_return(self):
        self.store.save(validate(AutoSetup, dict(HOME, loaders=goals('Load', 'Load'))))
        self.c.change_target_mode('Sync')
        self.start()
        await self.until(lambda: ('io0', 3) in self.events)
        self.assertFalse(self.moves)
        self.sensors('io1')
        await self.tick()
        self.assertFalse(self.moves)
        self.sensors('io0')
        await self.until(lambda: ('io0', 2) in self.events)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.c.auto.snapshot()['loader_goals'], goals('Load'))
        self.sensors()
        self.finish_move()
        await self.until(lambda: len(self.moves) == 2)
        self.finish_move()
        await self.until(lambda: self.events.count(('io0', 3)) == 2)
        self.sensors()
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.auto.phase, '정상 완료')
        for io in self.di:
            self.assertEqual(self.di[io], [False, True, False, True])
            self.assertEqual(self.events.count((io, 1)), 1)
            self.assertNotIn((io, 0), self.events)

    async def test_unchanged_loader_sensor_conflict_still_stops_auto(self):
        self.start()
        await self.first()
        self.di['io1'][2:] = [True, True]
        self.feed()
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertIn('Loader2', self.c.fault)
        self.assertIn('stop', self.events)

    async def test_sync_waits_for_both_axes_and_two_loader_pairs_before_dwell(self):
        data = recipe('A', 'Loader1')
        data['points'][0].update(loaders=goals('Load', 'Load'), dwell=5)
        self.store.save(validate(Recipe, data))
        self.c.change_target_mode('Sync')
        self.start('B')
        await self.until(lambda: ('io0', 3) in self.events)
        self.assertEqual(self.moves[0]['axes'], [3, 4, 5, 0, 1, 2])
        self.assertEqual(self.moves[0]['positions'], [10, 11, 12] * 2)
        self.assertEqual(self.moves[0]['profile_velocities'], [10, 9, 30] * 2)
        self.sensors('io1')
        self.finish_move([3, 4, 5, 0, 1])
        await self.tick()
        self.assertEqual(self.c.auto.phase, 'P1 이동')
        self.finish_move([2])
        self.di['io0'][:2] = [False, True]
        await self.tick()
        self.assertEqual(self.c.auto.phase, 'P1 이동')
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'P1 Dwell')
        self.c.dispatch('stop', source='HMI 2')
        await self.until(lambda: self.c.execution is None)
        self.assertEqual(self.c.auto.counts, [0]*20)
        self.assertEqual(len(self.moves), 1)
        self.assertLess(self.events.index('stop'), self.events.index('disable'))

    async def test_delay_default_legacy_file_validation_and_reload(self):
        (Path(self.root) / 'setup.json').write_text(self.store.setup.model_dump_json(exclude={'recipe_delay_s'}))
        self.assertEqual(RecipeManager(self.root).setup.recipe_delay_s, 1.0)
        for value in (None, -0.1, 0.15, 10.1, True, '1.0'):
            with self.assertRaisesRegex(ValueError, 'Recipe 간 대기시간'):
                self.command('save_setup', record=dict(HOME, recipe_delay_s=value))
        for value in (0, 2.3, 10):
            self.command('save_setup', record=dict(HOME, recipe_delay_s=value))
            await self.c.task
            self.assertEqual(RecipeManager(self.root).setup.recipe_delay_s, value)
            self.assertEqual(self.c.production.snapshot()['setup']['recipe_delay_s'], value)

    async def test_stop_during_repeat_delay_prevents_reload(self):
        self.start(repeat=True)
        await self.start_transition()
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.c.dispatch('stop')
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.auto.counts[0], 1)
        self.assertEqual(self.events.count(('io1', 1)), 1)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.events[-1], 'disable')

    async def test_z_motion_during_delay_blocks_both_next_commands(self):
        self.start('B')
        await self.start_transition()
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.words[5] |= 0x0100
        self.feed()
        self.words[5] &= ~0x0100
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertNotIn(('io1', 3), self.events)
        self.assertEqual(len(self.moves), 1)

    async def test_repeat_unchanged_targets_no_extra_commands_and_owner_loss_cancels(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.start(repeat=True)
        await self.first()
        self.finish_move()
        await self.until(lambda: self.c.auto.counts[0] >= 2)
        self.assertEqual(self.events.count(('io1', 1)), 1)
        self.assertNotIn(('io1', 0), self.events)
        self.assertEqual(self.events.count('enable'), 1)
        self.c.disconnect_source('HMI')
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(len(self.moves), 1)

    async def test_z_motion_during_point_allowed_but_not_during_dwell(self):
        data = recipe('A', 'Loader1')
        data['points'][0]['dwell'] = 5
        self.store.save(validate(Recipe, data))
        self.start()
        await self.wait_first_load()
        self.words[5] |= 0x0100
        await self.tick()
        self.assertIsNone(self.c.fault)
        self.words[5] &= ~0x0100
        self.sensors()
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'P1 Dwell')
        self.words[5] |= 0x0100
        self.feed()
        self.words[5] &= ~0x0100
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertEqual(self.events[-1], 'disable')

    async def test_load_timeout_stops_parallel_pp(self):
        self.c.motion_timeouts = MotionTimeouts(loader=.05)
        self.start()
        await self.wait_first_load()
        await self.until(lambda: self.c.state == 'Fault' and not self.c.execution)
        self.assertEqual(self.c.auto.counts[0], 0)
        self.assertEqual(len(self.moves), 1)
        self.assertIn('stop', self.events)
        self.assertEqual(self.events[-1], 'disable')

    async def test_load_lost_while_waiting_for_p1_idle_stops_group(self):
        self.start()
        await self.first()
        self.idle[5] = False
        self.di['io1'][1] = False
        self.feed()
        self.idle[5] = True
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertEqual(len(self.moves), 1)
        self.assertIn('stop', self.events)

    async def test_repeat_from_p2_groups_changed_axes_and_loader_on_return_to_p1(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        data = dict(recipe('A', 'Loader1'), count=2)
        data['points'][1]['loaders'] = goals()
        self.store.save(validate(Recipe, data))
        self.start(repeat=True)
        await self.first()
        self.finish_move()
        await self.until(lambda: ('io1', 0) in self.events)
        self.assertEqual(len(self.moves), 2)
        self.finish_move()
        await self.tick()
        self.assertEqual(len(self.moves), 2)
        self.sensors()
        await self.until(lambda: self.events.count(('io1', 1)) == 2)
        self.assertEqual(len(self.moves), 3)
        self.assertEqual(self.moves[-1]['positions'], [10, 11, 12])

    async def test_sync_holds_last_endpoints_during_dwell_and_delay(self):
        record = recipe('A', 'Loader1')
        record['points'][0]['dwell'] = .1
        self.store.save(validate(Recipe, record))
        self.c.change_target_mode('Sync')
        self.start(repeat=True)
        await self.wait_first_load()
        self.sensors()
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'P1 Dwell')
        self.assertNotIn(('io1', 0), self.events)
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.assertNotIn(('io0', 0), self.events)
        self.di['io0'][1] = False
        self.feed()
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertIn('Loader1', self.c.fault)
        self.assertEqual(self.c.auto.counts[0], 1)

    async def test_twenty_rows_executed_in_order_with_duplicate_recipes(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.command('mode', enabled=True)
        for i in range(20):
            cmd = ProductionCommand(action='select', row=i, name='AB'[i % 2])
            self.command(**cmd.model_dump(exclude_none=True))
        for row in (-1, 20, True):
            with self.assertRaises(ValueError):
                ProductionCommand(action='select', row=row)
            with self.assertRaises(ValueError):
                self.command('select', row=row, name='A')
        self.command('start')
        def completed():
            if self.moves:
                self.finish_move()
            self.sensors()
            return self.c.execution is None
        await self.until(completed)
        self.assertEqual(self.c.state, 'Ready')
        self.assertEqual([m['positions'][0] for m in self.moves], [10, 20]*10 + [0])
        self.assertEqual(self.c.auto.counts, [1]*20)
        self.assertEqual(self.c.auto.snapshot()['completed'], 20)

    async def test_read_legacy_targets_without_rewriting_and_reject_missing_new_goals(self):
        old = recipe('A', 'Loader1')
        for point in old['points']:
            del point['loaders']
        old['points'].append(None)
        old['loader'] = 'Loader2'
        path = self.store.path('A')
        path.write_text(json.dumps(old))
        setup = Path(self.root) / 'setup.json'
        setup.write_text(self.store.setup.model_dump_json(exclude={'loaders'}))
        previous = path.read_bytes(), setup.read_bytes()
        other = RecipeManager(self.root)
        self.assertFalse(other.errors)
        self.assertEqual(other.setup.loaders.model_dump(), goals())
        self.assertIsNone(other.saved['A'].points[-1])
        for point in other.saved['A'].points[:2]:
            self.assertEqual(point.loaders.model_dump(), goals('Unload', 'Load'))
        self.assertEqual(previous, (path.read_bytes(), setup.read_bytes()))
        other.save(other.saved['A'])
        self.assertNotIn('loader', json.loads(path.read_bytes()))
        for bad in ({'Loader1': 'Load'}, goals('Unknown'), None):
            data = recipe('C', 'Loader1')
            data['points'][0]['loaders'] = bad
            with self.assertRaisesRegex(ValueError, 'P1.*Loader2'):
                self.command('save', record=data)
            with self.assertRaisesRegex(ValueError, '초기 위치.*Loader2'):
                self.command('save_setup', record=dict(HOME, loaders=bad))

    async def test_capture_by_mode_and_reject_partial_registration(self):
        self.pos = [1, 2, 3, 4, 5, 6]
        self.di['io1'] = [False, True, True, False]
        self.di['io0'] = [True, False, False, True]
        self.feed()
        self.assertEqual(self.command('capture_setup'), dict(position=xyz(4,5,6), loaders=goals('Load')))
        self.c.change_target_mode('Sync')
        actual = dict(position=xyz(1,2,3), loaders=goals('Unload', 'Load'))
        self.assertEqual(self.command('capture_setup'), actual)
        data = recipe('C', 'Loader1')
        data['points'][0]['dwell'] = 2
        self.command('teach', record=data)
        self.command('register')
        point = self.c.production.draft['points'][0]
        self.assertEqual(point, dict(**actual, speeds={'Y':9}, dwell=2))
        self.pos[0] = 7
        self.di['io0'][2:] = [False, False]
        self.feed()
        for action in ('capture_setup', 'register'):
            with self.assertRaisesRegex(ValueError, 'Loader2'):
                self.command(action)
        self.assertEqual(self.c.production.draft['points'][0], dict(**actual, speeds={'Y':9}, dwell=2))

    async def test_save_reload_capture_invalid_positions_and_homing_gate(self):
        saved = RecipeManager(self.root)
        self.assertEqual(saved.saved['A'].points[1].position.Z, 6)
        self.assertEqual(saved.setup.position.X, 0)
        self.command('teach', record=recipe('C', 'Loader2'), point=1)
        self.pos[3] = -6
        self.feed()
        self.command('register')
        self.command('save')
        await self.c.task
        self.assertEqual(RecipeManager(self.root).saved['C'].points[1].position.X, -6)
        self.command('save', record=recipe('C', 'Loader2', 200))
        await self.c.task
        self.assertIn('Limit', self.c.notice)
        self.assertEqual(self.store.saved['C'].points[0].position.X, 10)
        self.words[5] = 0x23
        self.feed()
        with self.assertRaisesRegex(CommandRejected, 'Homing'):
            self.start()
        self.assertFalse(self.events)

    async def test_initial_return_and_two_points(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=10)))
        self.store.save(validate(Recipe, dict(recipe('A', 'Loader1'), count=2)))
        self.pos[3:] = [20, 20, 20]
        self.di['io1'][2:] = [False, True]
        self.feed()
        self.start()
        await self.until(lambda: self.moves)
        self.assertEqual(self.moves[-1]['axes'], [3, 4, 5])
        self.assertNotIn(('io1', 2), self.events)
        self.finish_move([5])
        await self.until(lambda: ('io1', 2) in self.events)
        self.sensors()
        await self.tick()
        self.assertEqual(len(self.moves), 1)
        self.finish_move()
        await self.until(lambda: ('io1', 1) in self.events)
        self.assertEqual(len(self.moves), 2)
        self.sensors()
        self.assertEqual(self.moves[-1]['positions'], [10, 11, 12])
        self.finish_move()
        await self.until(lambda: len(self.moves) == 3)
        self.assertEqual(self.moves[-1]['positions'], [4, 5, 6])
        self.assertEqual(self.moves[-1]['profile_velocities'], [10, 20, 30])
        self.c.dispatch('initialize')
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Ready')
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(sum(self.c.auto.counts), 0)

    async def test_sync_return_requires_idle_and_pp_target_before_p1_and_load(self):
        self.pos[3] = 20
        self.feed()
        self.c.change_target_mode('Sync')
        self.start()
        await self.until(lambda: self.moves)
        self.assertEqual(self.moves[0]['axes'], [3, 0])
        self.finish_move()

        async def blocked():
            await self.tick()
            self.assertEqual(len(self.moves), 1)
            self.assertNotIn(('io1', 1), self.events)
            self.assertNotIn(('io0', 1), self.events)

        self.idle[0] = False
        await blocked()
        await asyncio.sleep(.12)
        await blocked()
        self.idle[0], self.idle[3] = True, False
        await blocked()
        self.idle[3] = True
        self.words[0] &= ~0x0400
        await blocked()
        self.words[0] |= 0x0400
        self.words[3] |= 0x0100
        await blocked()
        self.words[3] &= ~0x0100
        self.pos[0] = 0.021
        await blocked()
        self.pos[0] = 0.020
        await self.until(lambda: ('io0', 1) in self.events)
        self.assertEqual(len(self.moves), 2)
        self.sensors()
        await self.until(lambda: len(self.moves) == 2)
        self.assertEqual(self.moves[1]['axes'], [3, 4, 5, 0, 1, 2])

    async def test_sync_p1_to_p2_waits_for_physical_x_after_b10(self):
        data = dict(recipe('A', 'Loader1'), count=2)
        data['points'][0]['position']['Z'] = 0
        self.store.save(validate(Recipe, data))
        self.c.change_target_mode('Sync')
        self.start()
        await self.wait_first_load()
        self.sensors()
        await self.until(lambda: self.moves)
        self.assertEqual(self.moves[0]['axes'], [3, 4, 0, 1])
        self.finish_move()
        self.idle[0] = False
        await self.tick()
        await asyncio.sleep(.12)
        await self.tick()
        self.assertEqual(len(self.moves), 1)
        self.idle[0] = True
        await self.until(lambda: len(self.moves) == 2)
        self.assertEqual(self.moves[1]['positions'], [4, 5, 6, 4, 5, 6])

    async def test_pp_idle_timeout_after_servo_on_does_not_start_load_or_move(self):
        self.c.motion_timeouts = MotionTimeouts(pp=.15)
        self.start()
        await self.until(lambda: 'enable' in self.events)
        self.idle[3] = False
        await self.until(lambda: self.c.state == 'Fault' and not self.c.execution)
        self.assertFalse(self.moves)
        self.assertNotIn(('io1', 1), self.events)
        self.assertIn('stop', self.events)
        self.assertEqual(self.events[-1], 'disable')

    async def test_missing_target_reached_times_out_without_unload_or_p1(self):
        self.c.motion_timeouts = MotionTimeouts(pp=.35)
        self.pos[5] = 20
        self.di['io1'][2:] = [False, True]
        self.feed()
        self.start()
        await self.until(lambda: self.moves)
        self.pos[5] = 0
        await self.until(lambda: self.c.state == 'Fault' and not self.c.execution)
        self.assertEqual(len(self.moves), 1)
        self.assertNotIn(('io1', 2), self.events)
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(sum(self.c.auto.counts), 0)

    async def test_no_auto_without_setup_or_operator_and_no_manual_during_auto(self):
        self.command('mode', enabled=True)
        with self.assertRaises(CommandRejected):
            self.c.production.command('HMI 2', 'repeat')
        with self.assertRaisesRegex(ValueError, 'Recipe'):
            self.command('start')
        self.command('select', row=0, name='A')
        self.store.setup = None
        with self.assertRaisesRegex(ValueError, 'Setup'):
            self.command('start')
        with self.assertRaises(CommandRejected):
            self.c.dispatch('enable')
        self.assertFalse(self.events)

    async def test_stop_during_dwell_prevents_next_point(self):
        record = recipe('A', 'Loader1')
        record['count'] = 2
        record['points'][0]['dwell'] = 5
        self.store.save(validate(Recipe, record))
        self.start()
        await self.first()
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'P1 Dwell')
        self.c.dispatch('stop')
        await self.until(lambda: not self.c.execution)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(sum(self.c.auto.counts), 0)

    async def test_pendant_teach_short_and_long_presses(self):
        c = self.c
        c.set_operator('Pendant 1')
        c.pendant_mode = 'Multi'
        c.production.selected = 'A'
        pad = PendantInteraction(c.source)

        def sample(*buttons):
            pad.receive(c, ((0, 0, 0), 0, False, set(buttons)), c.operator_revision)

        sample()
        with patch('orchestrator.interfaces.pendant.input.monotonic', side_effect=[0, 1, 2, 2.1, 3, 4.1]):
            sample('homing')
            sample('homing')
            sample('homing')
            self.assertTrue(c.production.teaching)
            self.assertEqual(output_intent(c).light, 'teaching')
            sample()
            sample('parameter_direction')
            sample()
            self.pos[3] = -7
            self.di['io1'] = [False, True, False, True]
            self.feed()
            sample('homing')
            sample()
            self.pos[3] = 2
            self.feed()
            sample('homing')
            sample('homing')
        await c.task
        self.assertFalse(c.production.teaching)
        self.assertEqual(output_intent(c).pulse[0], 'save')
        self.assertEqual(self.store.saved['A'].points[1].position.X, -7)
        self.assertEqual(self.store.saved['A'].points[1].loaders.model_dump(), goals('Load', 'Load'))

    async def test_mode_switch_uses_current_operator_and_preserves_manual_selection(self):
        c = self.c
        c.change_pendant('Multi')
        with self.assertRaises(CommandRejected):
            c.production.command('HMI 2', 'mode', enabled=True)
        self.command('mode', enabled=True)
        self.assertEqual((c.source, c.pendant_mode), ('HMI', 'Auto'))
        with self.assertRaises(CommandRejected):
            c.dispatch('enable')
        self.command('mode', enabled=False)
        self.assertEqual(c.pendant_mode, 'Multi')
        c.change_pendant('Single')
        self.command('mode', enabled=False)
        self.assertEqual(c.pendant_mode, 'Single')
        c.set_operator('Pendant 1')
        c.pendant_connected = True
        c.pendant_input_neutral = True
        c.change_pendant('ParameterSync', source=c.source)
        pad = PendantInteraction(c.source)

        def sample(*buttons):
            pad.receive(c, ((0, 0, 0), 0, False, set(buttons)), c.operator_revision)

        sample()
        sample('mode_toggle')
        self.assertEqual((c.source, c.pendant_mode), ('Pendant 1', 'Auto'))
        with self.assertRaises(CommandRejected):
            self.command('mode', enabled=False)
        sample()
        sample()
        sample('mode_toggle')
        self.assertEqual((c.source, c.pendant_mode), ('Pendant 1', 'Single'))
        self.assertFalse(self.events)
        c.state = 'Running'
        with self.assertRaises(CommandRejected):
            c.change_pendant('Auto', source=c.source)

    async def test_pendant_auto_controls_and_long_press_once(self):
        c = self.c
        c.set_operator('Pendant 1')
        c.pendant_mode = 'Auto'
        pad = PendantInteraction(c.source)

        def sample(*buttons):
            pad.receive(c, ((0,0,0), 0, False, set(buttons)), c.operator_revision)

        sample()
        sample('speed_up')
        self.assertEqual(c.auto.row, 19)
        sample()
        sample('speed_down')
        self.assertEqual(c.auto.row, 0)
        sample()
        sample('select_right')
        sample()
        sample('parameter_direction')
        self.assertTrue(c.auto.repeat)
        self.assertEqual(output_intent(c).light, 'auto_ready')
        sample()
        with patch('orchestrator.interfaces.pendant.input.monotonic', side_effect=[0, 1.1]):
            sample('homing')
            sample('homing')
            sample('homing')
        self.assertEqual(output_intent(c).light, 'auto_running')
        await self.wait_first_load()
        self.assertFalse(output_intent(c).loader_moving)
        sample('stop')
        self.sensors()
        await self.until(lambda: c.execution is None)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.events[-1], 'disable')
