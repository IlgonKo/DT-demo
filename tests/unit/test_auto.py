import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from orchestrator.core.system_controller import CommandRejected, MotionTimeouts, SystemController
from orchestrator.devices.device_manager import DeviceManager
from orchestrator.interfaces.pendant.input import PendantInteraction
from orchestrator.interfaces.pendant.output import output_intent
from orchestrator.operations.recipe_manager import AutoSetup, Recipe, RecipeManager, validate


def xyz(x, y, z):
    return dict(X=x, Y=y, Z=z)


HOME = dict(position=xyz(0, 0, 0), speeds=xyz(5, 6, 7))


def recipe(name, loader, x=10):
    return dict(name=name, loader=loader, count=1, speeds=xyz(10, 20, 30),
                points=[dict(position=xyz(x, x+1, x+2), speeds={'Y': 9}),
                        dict(position=xyz(4, 5, 6))])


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
        self.assertFalse(self.moves)
        self.assertEqual(self.c.auto.phase, 'Loader1 Load')

    async def first(self):
        await self.wait_first_load()
        self.sensors()
        await self.until(lambda: self.moves)
        self.assertEqual(self.c.auto.phase, 'P1 이동')
        self.assertEqual(self.moves[0]['axes'], [3, 4, 5])
        self.assertEqual(self.moves[0]['positions'], [10, 11, 12])
        self.assertEqual(self.moves[0]['profile_velocities'], [10, 9, 30])

    async def start_transition(self):
        await self.first()
        self.finish_move()
        await self.until(lambda: ('io1', 0) in self.events)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.pos[3:], [10, 11, 12])

    async def test_load_before_grouped_xyz_across_boundary_and_final_return(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0.2)))
        self.start('B')
        await self.start_transition()
        self.assertNotIn(('io1', 3), self.events)
        start = asyncio.get_running_loop().time()
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'Recipe 간 대기')
        self.assertEqual(self.c.auto.active, 0)
        self.assertEqual(len(self.moves), 1)
        self.assertNotIn(('io1', 3), self.events)
        await self.until(lambda: ('io1', 3) in self.events)
        self.assertGreaterEqual(asyncio.get_running_loop().time() - start, .19)
        self.assertEqual(len(self.moves), 1)
        self.sensors()
        await self.until(lambda: len(self.moves) == 2)
        self.assertEqual(self.moves[-1]['positions'], [20, 21, 22])
        self.assertEqual(self.c.auto.counts, [1, 0, 0, 0])
        self.finish_move()
        await self.until(lambda: len(self.moves) == 3)
        self.assertEqual(self.moves[-1]['axes'], [3, 4, 5])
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
        self.assertEqual(self.c.auto.counts, [1, 0, 1, 0])
        self.assertEqual(self.c.auto.phase, '정상 완료')

    async def test_repeat_loads_selected_loader_while_other_remains_loaded(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.start(repeat=True)
        await self.wait_first_load()
        self.do['io1'][2:] = [False, True]
        self.sensors()
        await self.until(lambda: self.moves)
        self.assertEqual(self.di['io1'], [False, True, False, True])
        self.finish_move()
        await self.until(lambda: ('io1', 0) in self.events)
        self.sensors()
        await self.until(lambda: self.events.count(('io1', 1)) == 2)
        self.assertNotIn(('io1', 2), self.events)
        self.assertNotIn(('io1', 3), self.events)
        self.assertEqual(self.c.auto.counts[0], 1)
        self.assertIsNone(self.c.fault)

    async def test_sync_both_loaded_keeps_selected_monitoring_and_full_return(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.c.change_target_mode('Sync')
        self.start('B')
        await self.wait_first_load()
        self.sensors()
        await self.until(lambda: self.moves)
        for io in self.di:
            self.do[io][2:] = [False, True]
        self.sensors()
        await self.tick()
        self.assertIsNone(self.c.fault)
        self.finish_move()
        await self.until(lambda: ('io0', 0) in self.events)
        self.sensors()
        await self.until(lambda: len(self.moves) == 2)
        self.assertEqual(self.moves[-1]['positions'], [20, 21, 22] * 2)
        for io in self.di:
            self.assertNotIn((io, 3), self.events)  # Loader2 was already loaded
            self.assertNotIn((io, 2), self.events)
        self.finish_move()
        await self.until(lambda: len(self.moves) == 3)
        self.finish_move()
        await self.until(lambda: ('io0', 2) in self.events)
        self.sensors()
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.auto.phase, '정상 완료')
        for io in self.di:
            self.assertEqual(self.di[io], [True, False, True, False])

    async def test_nonselected_loader_sensor_conflict_still_stops_auto(self):
        self.start()
        await self.first()
        self.di['io1'][2:] = [True, True]
        self.feed()
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertIn('Loader2', self.c.fault)
        self.assertIn('stop', self.events)

    async def test_sync_both_sides_required_and_stop_cancels_next_load(self):
        self.c.change_target_mode('Sync')
        self.start('B')
        await self.wait_first_load()
        self.assertIn(('io0', 1), self.events)
        self.sensors('io1')
        await self.tick()
        self.assertFalse(self.moves)
        self.sensors('io0')
        await self.until(lambda: self.moves)
        self.assertEqual(self.moves[0]['axes'], [3, 4, 5, 0, 1, 2])
        self.assertEqual(self.moves[0]['positions'], [10, 11, 12] * 2)
        self.assertEqual(self.moves[0]['profile_velocities'], [10, 9, 30] * 2)
        self.finish_move([3, 4, 5, 0, 1])
        await self.tick()
        self.assertEqual(len(self.moves), 1)
        self.assertNotIn(('io1', 0), self.events)
        self.assertNotIn(('io0', 0), self.events)
        self.finish_move([2])
        await self.until(lambda: ('io0', 0) in self.events)
        self.assertEqual(self.pos, [10, 11, 12] * 2)
        self.sensors('io1')
        await self.tick()
        self.assertEqual(self.c.auto.phase, '이전 Loader Unload')
        self.c.dispatch('stop', source='HMI 2')
        self.sensors()
        await self.until(lambda: self.c.execution is None)
        self.assertEqual(self.c.auto.counts, [0]*4)
        self.assertNotIn(('io1', 3), self.events)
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

    async def test_repeat_same_loader_reloads_and_owner_loss_cancels(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.start(repeat=True)
        await self.start_transition()
        self.assertEqual(self.events.count(('io1', 1)), 1)
        self.sensors()
        await self.until(lambda: self.events.count(('io1', 1)) == 2)
        self.assertEqual(self.events.count('enable'), 1)
        self.assertEqual(len(self.moves), 1)
        self.sensors()
        # A one-point recipe already sits at P1 after reload.
        await self.until(lambda: self.events.count(('io1', 0)) == 2)
        self.c.disconnect_source('HMI')
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.auto.counts[0], 1)
        self.assertEqual(self.events[-1], 'disable')
        self.assertEqual(len(self.moves), 1)

    async def test_z_motion_during_load_blocks_p1(self):
        self.start()
        await self.wait_first_load()
        self.words[5] |= 0x0100
        self.feed()
        self.words[5] &= ~0x0100
        await self.until(lambda: self.c.execution is None)
        self.assertEqual(self.c.state, 'Fault')
        self.assertIn('Z축 이동', self.c.fault)
        self.assertFalse(self.moves)
        self.assertEqual(self.events[-1], 'disable')

    async def test_load_timeout_blocks_p1(self):
        self.c.motion_timeouts = MotionTimeouts(loader=.025)
        self.start()
        await self.wait_first_load()
        await self.until(lambda: self.c.state == 'Fault' and not self.c.execution)
        self.assertEqual(self.c.auto.counts[0], 0)
        self.assertFalse(self.moves)
        self.assertEqual(self.events[-1], 'disable')

    async def test_load_lost_while_waiting_for_p1_idle_blocks_all_axes(self):
        self.start()
        await self.wait_first_load()
        self.idle[5] = False
        self.sensors()
        await self.until(lambda: self.c.auto.phase == 'P1 이동')
        self.assertFalse(self.moves)
        self.di['io1'][1] = False
        self.idle[5] = True
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertFalse(self.moves)
        self.assertIn('stop', self.events)

    async def test_repeat_from_p2_groups_all_changed_axes_after_reload(self):
        self.store.save(validate(AutoSetup, dict(HOME, recipe_delay_s=0)))
        self.store.save(validate(Recipe, dict(recipe('A', 'Loader1'), count=2)))
        self.start(repeat=True)
        await self.first()
        self.finish_move()
        await self.until(lambda: len(self.moves) == 2)
        self.finish_move()
        await self.until(lambda: ('io1', 0) in self.events)
        self.assertEqual(self.pos[3:], [4, 5, 6])
        self.sensors()
        await self.until(lambda: self.events.count(('io1', 1)) == 2)
        self.assertEqual(len(self.moves), 2)
        self.sensors()
        await self.until(lambda: len(self.moves) == 3)
        self.assertEqual(self.moves[-1]['axes'], [3, 4, 5])
        self.assertEqual(self.moves[-1]['positions'], [10, 11, 12])

    async def test_sync_repeat_last_dwell_then_unload_without_axis_command(self):
        record = recipe('A', 'Loader1')
        record['points'][0]['dwell'] = .2
        self.store.save(validate(Recipe, record))
        self.c.change_target_mode('Sync')
        self.start(repeat=True)
        await self.wait_first_load()
        self.sensors()
        await self.until(lambda: self.moves)
        self.finish_move()
        await self.until(lambda: self.c.auto.phase == 'P1 Dwell')
        self.assertNotIn(('io1', 0), self.events)
        self.assertNotIn(('io0', 0), self.events)
        await self.until(lambda: ('io0', 0) in self.events)
        self.assertIn(('io1', 0), self.events)
        self.assertEqual(len(self.moves), 1)
        self.assertEqual(self.pos, [10, 11, 12] * 2)
        self.words[2] |= 0x0100
        self.feed()
        self.words[2] &= ~0x0100
        await self.until(lambda: not self.c.execution)
        self.assertEqual(self.c.state, 'Fault')
        self.assertIn('Z축 이동', self.c.fault)
        self.assertEqual(self.events.count(('io1', 1)), 1)
        self.assertEqual(self.c.auto.counts[0], 0)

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
        self.assertEqual(len(self.moves), 1)
        self.sensors()
        await self.until(lambda: len(self.moves) == 2)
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
        await self.tick()
        self.assertEqual(len(self.moves), 1)
        self.assertIn(('io0', 1), self.events)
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
        self.assertFalse(self.moves)
        self.assertEqual(self.events[-1], 'disable')
