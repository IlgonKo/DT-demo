"""Validated, immutable Auto inputs. File names never depend on operator-supplied paths."""
import os
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, ValidationError, model_validator

from orchestrator.devices.device_manager import AXES

Speed = Annotated[FiniteFloat, Field(gt=0)]


class Record(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, str_strip_whitespace=True)


class Position(Record):
    X: FiniteFloat
    Y: FiniteFloat
    Z: FiniteFloat


class Speeds(Record):
    X: Speed
    Y: Speed
    Z: Speed


class Overrides(Record):
    X: Speed | None = None
    Y: Speed | None = None
    Z: Speed | None = None


class AutoSetup(Record):
    position: Position
    speeds: Speeds
    recipe_delay_s: FiniteFloat = Field(default=1.0, ge=0, le=10, multiple_of=0.1)


class Point(Record):
    position: Position
    speeds: Overrides = Overrides()
    dwell: FiniteFloat = Field(default=0, ge=0)

    def motion(self, defaults):
        return AutoSetup(position=self.position, speeds=Speeds(**(
            defaults.model_dump() | self.speeds.model_dump(exclude_none=True)
        )))


class Recipe(Record):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default='', max_length=500)
    loader: Literal['Loader1', 'Loader2']
    count: int = Field(ge=1, le=10)
    speeds: Speeds
    points: tuple[Point | None, ...] = Field(min_length=1, max_length=10)

    @model_validator(mode='after')
    def check_points(self):
        if len(self.points) < self.count or None in self.points[:self.count]:
            raise ValueError('사용할 포인트의 좌표를 모두 등록하세요.')
        return self


def validate(model, data):
    if model is Recipe and isinstance(data, dict) and isinstance(data.get('points'), list):
        data = dict(data, points=tuple(data['points']))
    try:
        return model.model_validate(data)
    except ValidationError as error:
        detail = error.errors()[0]
        if detail['loc'] == ('recipe_delay_s',):
            raise ValueError('Recipe 간 대기시간은 0.0~10.0초 범위에서 0.1초 단위로 입력하세요.') from None
        location = '.'.join(map(str, detail['loc'])) or 'Recipe'
        raise ValueError(f'{location} · 좌표와 사용 점 수, 양수 속도 및 0 이상의 Dwell을 확인하세요.') from None


class RecipeManager:
    def __init__(self, root):
        self.root = Path(root)
        self.saved = {}
        self.setup = None
        self.errors = []
        for path in sorted(self.root.glob('*.json')):
            try:
                if path.name == 'setup.json':
                    self.setup = AutoSetup.model_validate_json(path.read_bytes())
                elif path.name.startswith('recipe-'):
                    recipe = Recipe.model_validate_json(path.read_bytes())
                    if self.path(recipe.name) != path:
                        raise ValueError
                    self.saved[recipe.name] = recipe
            except (ValueError, OSError):
                self.errors.append(f'{path.name} 읽기 실패')

    def path(self, name):
        return self.root / ('recipe-' + sha256(name.encode()).hexdigest() + '.json')

    def save(self, record):
        path = self.path(record.name) if isinstance(record, Recipe) else self.root / 'setup.json'
        temp = None
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.root, delete=False) as f:
                temp = Path(f.name)
                f.write(record.model_dump_json(indent=2).encode())
                f.flush()
                # Setgid data volumes keep files readable across both container identities.
                if os.name == 'posix' and self.root.stat().st_mode & 0o2000:
                    os.fchmod(f.fileno(), 0o640)
                os.fsync(f.fileno())
            temp.replace(path)
        except OSError:
            if temp:
                temp.unlink(missing_ok=True)
            raise ValueError('저장 실패 · 데이터 폴더의 쓰기 권한과 용량을 확인하세요.') from None
        if isinstance(record, Recipe):
            self.saved[record.name] = record
        else:
            self.setup = record

    def plan(self, rows):
        if not self.setup:
            raise ValueError('Device Setup에서 Auto Setup을 먼저 저장하세요.')
        sequence = tuple((i, self.saved[name]) for i, name in enumerate(rows) if name)
        if not sequence:
            raise ValueError('실행할 Recipe를 선택하세요.')
        return self.setup, sequence


def check_positions(limits, records):
    for record in records:
        points = ([(f'{record.name} P{i+1}', p.position) for i, p in enumerate(record.points) if p]
                  if isinstance(record, Recipe) else [('Auto Setup', record.position)])
        for label, position in points:
            for axis in AXES:
                for side, lo, hi in limits[axis]:
                    if not lo <= getattr(position, axis) <= hi:
                        raise ValueError(f'{label} · {side} {axis} S/W Limit 초과 ({lo} ~ {hi} mm)')
