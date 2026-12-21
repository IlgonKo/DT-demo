"""Shared Recipe editing, teaching and Auto selections for the System Controller."""
from copy import deepcopy

from orchestrator.devices.device_manager import AXES
from orchestrator.operations.manual_controller import Execution
from orchestrator.operations.recipe_manager import LOADERS, AutoSetup, Recipe, RecipeManager, check_positions, validate


class Production:
    def __init__(self, system, directory):
        self.system = system
        self.recipes = RecipeManager(directory)
        self.selected = next(iter(sorted(self.recipes.saved)), '')
        self.teaching = False
        self.point = 0
        self.draft = None
        self.revision = 0
        self.message = self.setup_message = ''

    def snapshot(self):
        store = self.recipes
        return self.system.auto.snapshot() | {
            'recipes': {key: store.saved[key].count for key in sorted(store.saved)},
            'setup': store.setup.model_dump() if store.setup else None,
            'errors': store.errors, 'selected': self.selected, 'teaching': self.teaching,
            'teach_point': self.point, 'draft': self.draft, 'revision': self.revision, 'message': self.message,
            'setup_message': self.setup_message,
        }

    def position(self):
        c = self.system
        mode = c.target_mode
        if (not c.devices.motion.connected or c.devices.mapping_issues(AXES, mode)
                or c.devices.feedback_issues(AXES, mode)
                or any(not a or a.moving or a.fault for a in c.devices.axis_states(AXES, mode).values())):
            raise ValueError('모든 대상 축의 유효한 정지 피드백을 확인하세요.')
        side = 'physical' if mode == 'Sync' else 'virtual'
        return {name: c.devices.axis_feedback[side][name].position for name in AXES}

    def capture(self):
        position = self.position()
        devices = self.system.devices
        mode = self.system.target_mode
        side = 'physical' if mode == 'Sync' else 'virtual'
        targets = devices.loader_targets(mode, LOADERS)
        issues = devices.mapping_issues((), mode, targets) or devices.feedback_issues((), mode, targets)
        if issues:
            raise ValueError(' · '.join(issues))
        loaders = {}
        for name in LOADERS:
            state = devices.loaders[side, name]
            if not state.stopped or state.endpoint is None:
                raise ValueError(f'{name} · 정지 및 Load/Unload 끝단을 확인하세요.')
            loaders[name] = 'Load' if state.endpoint == 'opposite' else 'Unload'
        return dict(position=position, loaders=loaders)

    def command(self, source, action, **data):
        c = self.system
        c.require_operator(source)
        c.require_ready()
        auto = c.auto
        store = self.recipes
        if action == 'mode':
            enabled = data.get('enabled')
            if type(enabled) is not bool:
                raise ValueError('운전 방식을 지정하세요.')
            if enabled != (c.pendant_mode == 'Auto'):
                c.change_pendant('Auto' if enabled else c.last_manual_mode, source=source)
            return
        if action in {'select', 'repeat', 'start'}:
            if c.pendant_mode != 'Auto':
                raise ValueError('Auto 모드에서 요청하세요.')
            if action == 'select':
                index = data.get('row')
                if type(index) is not int or not 0 <= index < len(auto.rows):
                    raise ValueError('실행 순서를 확인하세요.')
                name = data.get('name', auto.rows[index])
                if name != '' and name not in store.saved:
                    raise ValueError('실행 순서와 Recipe를 확인하세요.')
                auto.row = index
                auto.rows[index] = name
            elif action == 'repeat':
                auto.repeat = not auto.repeat
            else:
                setup, sequence = store.plan(auto.rows)
                c.check_auto_devices()
                auto.begin()
                c.state = 'Running'
                c.start(Execution('auto', source, axes=AXES, target_mode=c.target_mode),
                        dict(setup=setup, sequence=sequence, repeat=auto.repeat))
                c.pulse('start')
            return
        if c.pendant_mode == 'Auto':
            raise ValueError('Manual에서 설정하세요.')
        point = data.get('point', self.point)
        if type(point) is not int or not 0 <= point < 10:
            raise ValueError('P1~P10 중 선택하세요.')
        if action == 'capture_setup':
            return self.capture()
        if action == 'save_setup':
            record = validate(AutoSetup, data.get('record'))
        elif action == 'load':
            if self.teaching:
                raise ValueError('티칭을 먼저 종료하세요.')
            name = data.get('name', '')
            if name not in store.saved:
                raise ValueError('저장된 Recipe를 선택하세요.')
            self.selected = name
            return store.saved[name].model_dump(mode='json')
        elif action == 'teach':
            if self.teaching:
                raise ValueError('티칭이 이미 진행 중입니다.')
            self.position()
            if 'record' in data:
                draft = deepcopy(data['record'])
                if not isinstance(draft, dict) or not isinstance(draft.get('points'), list):
                    raise ValueError('Recipe를 확인하세요.')
                # Incomplete points are allowed until save, never at Auto Start.
                if not isinstance(draft.get('name'), str) or not draft['name'].strip() or len(draft['points']) > 10:
                    raise ValueError('Recipe 이름과 포인트를 확인하세요.')
                if any(p is not None and not isinstance(p, dict) for p in draft['points']):
                    raise ValueError('포인트를 확인하세요.')
            elif self.selected in store.saved:
                draft = store.saved[self.selected].model_dump(mode='json')
            else:
                raise ValueError('티칭할 Recipe를 선택하세요.')
            draft['points'].extend([None] * (10 - len(draft['points'])))
            self.draft, self.teaching, self.point = draft, True, point
            self.revision += 1
            self.message = '티칭 시작'
            c.pulse('teach')
            return
        elif action in {'point', 'register', 'end'}:
            if not self.teaching:
                raise ValueError('티칭을 먼저 시작하세요.')
            if action == 'point':
                self.point = point
            elif action == 'register':
                captured = self.capture()
                points = self.draft['points']
                points[self.point] = dict(points[self.point] or {}, **captured)
                self.revision += 1
                self.message = f'P{self.point + 1} 등록 완료 · 미저장'
                c.pulse('register')
            else:
                self.teaching = False
                self.message = '티칭 종료 · 미저장'
            return
        elif action == 'save':
            if self.teaching:
                self.position()
            record = validate(Recipe, self.draft if self.teaching else data.get('record'))
            if data.get('new') and record.name in store.saved:
                raise ValueError('같은 이름의 Recipe가 있습니다.')
        else:
            raise ValueError('Recipe 작업을 확인하세요.')
        if not c.devices.motion.connected or c.devices.mapping_issues(AXES, c.target_mode):
            raise ValueError('Motion Server 연결과 축 매핑을 확인하세요.')
        c.start(Execution('recipe_save', source, target_mode=c.target_mode), {'record': record})

    async def save(self, execution, record):
        c = self.system
        limits = await c.devices.read_position_limits(execution.target_mode)
        check_positions(limits, [record])
        if c.execution is not execution or c.state != 'Ready' or c.source != execution.source:
            raise ValueError('저장 중 조작권 또는 시스템 상태 변경')
        self.recipes.save(record)
        if isinstance(record, Recipe):
            self.selected = record.name
            if self.teaching:
                c.pulse('save')
                self.teaching = False
            self.draft = record.model_dump(mode='json')
            self.revision += 1
            self.message = f'{record.name} 저장 완료'
        else:
            c.notice = self.setup_message = 'Auto Setup 저장 완료'
            return
        c.notice = self.message
