"""Read-only recorded captures: benchmark bundles and snapshot exports.

A recording is one paused frame. Orders placed here are plans kept in memory, and
time never passes. Source files are only ever opened for reading.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .backend import Backend, BackendError
from .model import BUILDS, ORDER_TYPES, Observation, Receipt, parse_mass

MAX_FILE = 32 * 1024 * 1024
MAX_SIDE = 128
# Which entity kinds each snapshot export version leaves out. Version 1 has terrain only.
MISSING_KINDS = {2: ('critter', 'plant', 'egg', 'resource', 'feature'),
                 3: ('critter', 'plant', 'egg', 'resource', 'feature'),
                 4: ('feature',), 5: ()}


def _require(value, reason):
    if not value:
        raise ValueError(reason)


def _read(path):
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_FILE,
             f'missing or invalid {path.name}')
    return path.read_bytes()


def _json(blob):
    return json.loads(blob.decode('utf-8-sig'))


def _size(meta):
    w, h = meta['width'], meta['height']
    _require(all(type(n) is int and 0 < n <= MAX_SIDE for n in (w, h)), 'invalid geometry')
    return w, h


def _number(value):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def _bundle_cell(cell):
    """Split a reading such as 'SandStone   foundation   400 kg   89.34 C   0 lux'."""
    parts = cell['reading'].split('   ')
    masses = [m for m in map(parse_mass, parts) if m is not None]
    degrees = [p[:-2] for p in parts if p.endswith(' C')]
    try:
        temperature = _number(float(degrees[0])) if degrees else None
    except ValueError:
        temperature = None
    return dict(element=cell['element'], phase=cell['phase'], massKg=masses[0] if masses else None,
                temperatureC=temperature, lux=cell['lux'], constructed='foundation' in parts,
                reading=cell['reading'])


def load_bundle(folder):
    """Load a Scene_ directory. Opens only the files every benchmark arm may see.

    GroundTruth.json and Performance.json are private and are never opened.
    """
    folder = Path(folder)
    _require(not folder.name.startswith('.partial-'), 'incomplete scene')
    meta = _json(_read(folder / 'Manifest.json'))
    _require(meta.get('schema') == 1 and type(meta.get('synthetic')) is bool, 'unsupported scene')
    w, h = _size(meta)
    data = {}
    for name in ('C_Structured.json', 'Inspection.json'):
        blob = _read(folder / name)
        _require(hashlib.sha256(blob).hexdigest() == meta['sha256'][name], f'file mismatch {name}')
        data[name] = _json(blob)
    overview, detail = data['C_Structured.json'], data['Inspection.json']
    _require(len(detail['cells']) == w * h and len(overview['rows']) == h, 'wrong table length')
    for i, cell in enumerate(detail['cells']):
        char = overview['rows'][i // w][i % w]
        _require(char == '?' if cell is None else overview['legend'].get(char) == cell['element'],
                 'overview and inspection disagree')
    entities = []
    for entity in detail['entities']:
        entity = dict(entity)
        if entity['kind'] in ('resource', 'egg'):
            entity['massKg'] = parse_mass(entity.get('reading'))
        entities.append(entity)
    # Features exist only in newer exporters, and the public files do not say which one ran.
    missing = () if any(e['kind'] == 'feature' for e in entities) else ('feature',)
    seen = Observation(w, h, [c and _bundle_cell(c) for c in detail['cells']], entities,
                       paused=True, not_recorded=missing)
    return RecordedBackend(seen, 'recorded bundle ' + str(meta['sceneId'])[:8], meta['synthetic'])


def load_export(path):
    """Load one snapshot export JSON, versions 1 to 5."""
    path = Path(path)
    data = _json(_read(path))
    version = data.get('version')
    _require(version in (1, *MISSING_KINDS), 'unsupported snapshot version')
    w, h = _size(data)
    _require(len(data['cells']) == w * h, 'wrong table length')
    cells = []
    for i, cell in enumerate(data['cells']):
        _require((cell['x'], cell['y']) == (i % w, i // w), 'cells out of order')
        cells.append(dict(element=cell['element'], phase=cell['phase'], massKg=_number(cell['massKg']),
                          temperatureC=_number(cell['temperatureC']))
                     if cell['visible'] is True else None)
    entities = None if version == 1 else [
        dict(e, cells=[[p['x'], p['y']] for p in e['cells']]) for e in data['entities']]
    seen = Observation(w, h, cells, entities, paused=True, clock=dict(cycle=data['cycle']),
                       not_recorded=MISSING_KINDS.get(version, ()))
    return RecordedBackend(seen, f'recorded export {path.stem[:8]}', False)


def load_recorded(path):
    return load_bundle(path) if Path(path).is_dir() else load_export(path)


class RecordedBackend(Backend):
    capabilities = frozenset(ORDER_TYPES) | {'cancel', 'reset'}

    def __init__(self, observation, source, synthetic):
        self._frame, self._source, self._synthetic = observation, source, synthetic
        self._plans = {}

    def describe(self):
        return dict(source=self._source, synthetic=self._synthetic,
                    timeModel='frozen frame, orders stay plans')

    def observe(self):
        frame = self._frame
        plans = [dict(kind='digMarker' if o.type == 'dig' else 'blueprint', orderId=o.order_id,
                      id='Dig' if o.type == 'dig' else BUILDS[o.type]['id'], cells=[[o.x, o.y]],
                      reading='Planned in this session, not part of the recording')
                 for o in self._plans.values()]
        entities = None if frame.entities is None else frame.entities + plans
        return Observation(frame.width, frame.height, frame.cells, entities, frame.paused, frame.clock,
                           frame.colony_resources, frame.alerts, frame.not_recorded)

    def submit(self, orders):
        self._plans.update((o.order_id, o) for o in orders)
        return [Receipt(o.order_id, 'planned') for o in orders]

    def cancel(self, order_ids):
        return [Receipt(key, 'cancelled') if self._plans.pop(key, None) else
                Receipt(key, 'rejected', 'unknown_order') for key in order_ids]

    def advance(self, seconds, until):
        raise BackendError('time_not_available', 'This is a frozen frame.')

    def reset(self):
        self._plans.clear()
