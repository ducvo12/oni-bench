"""Plain data shared by the session, the checks and every backend.

Cells and entities use the shapes of Inspection.json (CaptureBundle-v1.md).
Coordinates are window cells: [0,0] top left, x right, y down.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CELL_FIELDS = ('element', 'phase', 'massKg', 'temperatureC', 'lux', 'constructed', 'reading')
ENTITY_FIELDS = ('kind', 'id', 'cells', 'reading', 'badge', 'ports', 'utility', 'transport',
                 'massKg', 'status', 'orderId')
DUPLICANT_STATUS = ('activity', 'stressPercent', 'caloriesKcal', 'healthPercent')
KINDS = ('building', 'blueprint', 'duplicant', 'critter', 'plant', 'egg', 'resource',
         'feature', 'digMarker')
ORDER_TYPES = ('dig', 'ladder', 'tile')

# The 200 kg tile matches all 480 Tile cells in the recorded bundles. The ladder
# mass is general game knowledge and is not confirmed by any recording.
BUILDS = {'ladder': {'id': 'Ladder', 'massKg': 100}, 'tile': {'id': 'Tile', 'massKg': 200}}
RAW_MINERALS = ('SandStone', 'Granite', 'IgneousRock', 'SedimentaryRock', 'MaficRock', 'Obsidian')


@dataclass(frozen=True)
class Viewport:
    left: int
    top: int
    width: int
    height: int

    def contains(self, x, y):
        return (self.left <= x < self.left + self.width and
                self.top <= y < self.top + self.height)

    def as_dict(self):
        return dict(left=self.left, top=self.top, width=self.width, height=self.height)


@dataclass(frozen=True)
class Order:
    order_id: str
    type: str
    x: int
    y: int
    material: str | None = None


@dataclass(frozen=True)
class Receipt:
    """What a backend did with one order: planned, unconfirmed, rejected or cancelled."""
    order_id: str
    status: str
    reason: str | None = None
    message: str | None = None


@dataclass
class Observation:
    """What a player could see now. None always means unknown, never empty."""
    width: int
    height: int
    cells: list                           # row-major, None = hidden
    entities: list | None                 # None = occupancy was not read
    paused: bool | None = None
    clock: dict | None = None             # {'seconds': n, 'cycle': n}, either may be absent
    colony_resources: dict | None = None  # element -> kg, as the resource panel shows
    alerts: list | None = None            # [{'title': str, 'cells': [[x, y], ...]}]
    not_recorded: tuple = ()              # entity kinds this source never captures
    partial_cells: frozenset = field(default=frozenset())  # filled by clean()

    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def cell(self, x, y):
        return self.cells[y * self.width + x] if self.inside(x, y) else None

    def at(self, x, y):
        return [e for e in self.entities or () if [x, y] in e['cells']]


def to_game(x, y, left, top_exclusive):
    """Window cell to ONI grid cell. ONI's y goes up (see renderer Format.cs)."""
    return left + x, top_exclusive - 1 - y


def from_game(gx, gy, left, top_exclusive):
    return gx - left, top_exclusive - 1 - gy


_UNITS = {'mg': 1e-6, 'g': 1e-3, 'kg': 1.0, 't': 1e3}


def parse_mass(text):
    match = re.fullmatch(r'(\d[\d.]*(?:[eE][-+]?\d+)?) (mg|g|kg|t)', text or '')
    return round(float(match[1]) * _UNITS[match[2]], 9) if match else None


def hide_stored(reading):
    """Remove the 'Storing n / n kg' part of a reading. Returns (reading, removed)."""
    # 'Storing 1 / 2 kg' uses single spaces around its slash. Parts use double.
    parts = reading.split('  /  ')
    kept = [p for p in parts if not re.match(r'\s*(storing|stored|contents?|contains)\b', p, re.I)]
    return '  /  '.join(kept) or None, len(kept) != len(parts)


def _text(value, limit=400):
    return value[:limit] if isinstance(value, str) and value.strip() else None


def _point(value):
    return (isinstance(value, (list, tuple)) and len(value) == 2 and
            all(type(n) is int for n in value))


def _clean_entity(source, points):
    item = {k: source[k] for k in ENTITY_FIELDS if source.get(k) is not None}
    item['id'], item['cells'] = _text(item['id']), points
    for key in ('reading', 'badge', 'transport'):
        if key in item and _text(item[key]) is None:
            del item[key]
        elif key in item:
            item[key] = _text(item[key])
    if 'reading' in item:
        item['reading'], hidden = hide_stored(item['reading'])
        if hidden:
            item['contents'] = 'not exposed'
        if item['reading'] is None:
            del item['reading']
    if 'ports' in item:
        item['ports'] = [list(p) for p in item['ports'] if list(p[:2]) in points]
    if 'utility' in item:
        item['utility'] = {k: item['utility'].get(k) for k in ('network', 'connections')}
    if 'status' in item:
        item['status'] = {k: item['status'].get(k) for k in DUPLICANT_STATUS}
    return item


def clean(raw):
    """Copy an observation, keeping only known fields of visible things.

    Every backend goes through this, so a careless one cannot leak. An entity that
    touches a hidden or outside cell is dropped whole, as in the capture contract.
    Its visible cells are only marked as having an unknown occupant.
    """
    if len(raw.cells) != raw.width * raw.height:
        raise ValueError('cell count does not match the window')
    cells = []
    for cell in raw.cells:
        if cell is not None and not (_text(cell.get('element')) and _text(cell.get('phase'))):
            raise ValueError('a visible cell needs element and phase')
        cells.append(None if cell is None else {k: cell.get(k) for k in CELL_FIELDS})

    def visible(point):
        x, y = point
        return 0 <= x < raw.width and 0 <= y < raw.height and cells[y * raw.width + x] is not None

    entities, partial = None, set()
    if raw.entities is not None:
        entities = []
        for source in raw.entities:
            points = source.get('cells') or []
            if (not points or not all(map(_point, points)) or source.get('kind') not in KINDS
                    or not _text(source.get('id'))):
                continue
            points = [list(p) for p in points]
            if all(map(visible, points)):
                entities.append(_clean_entity(source, points))
            else:
                partial.update(tuple(p) for p in points if visible(p))

    alerts = None
    if raw.alerts is not None:
        alerts = [dict(title=_text(a.get('title')), cells=[list(p) for p in a.get('cells') or []])
                  for a in raw.alerts if _text(a.get('title')) and
                  all(_point(p) and visible(p) for p in a.get('cells') or [])]
    stock = raw.colony_resources
    return Observation(raw.width, raw.height, cells, entities, raw.paused,
                       dict(raw.clock) if raw.clock else None,
                       None if stock is None else {k: stock[k] for k in sorted(stock)},
                       alerts, tuple(raw.not_recorded), frozenset(partial))
