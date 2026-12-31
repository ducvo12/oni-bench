"""A made-up colony that answers like game/MapReader.cs: only what is revealed and in view enters a snapshot. Used by standin.py and the tests.
Colony answers like game/StatusReader.cs, and Reports like game/ReportReader.cs."""
import csv
import json
from pathlib import Path

COLUMNS = 'Metal|Mineral|Filtration Medium|Consumable Ore|Organic|Cultivable Soil|Liquefiable|Gas|Liquid|Miscellaneous'.split('|')
with open(Path(__file__).resolve().parents[1] / 'docs/materials.csv', encoding='utf-8') as file:
    ELEMENTS = {r['element_id']: dict(name=r['english_name'], state=r['state'], filters=[n for n, c in enumerate(COLUMNS) if r[c]]) for r in csv.DictReader(file)}
ELEMENTS['Mystery'] = dict(name='Mystery Ore', state='Solid', filters=[0, 1])     # new elements without letters
ELEMENTS['Halfway'] = dict(name='Halfway Ore', state='Solid', filters=[1, 4])
CELL = dict(element='Oxygen', foundation=False, air='3', temperature=26.85, room=None, light=0, decor=0.0, radiation=0.0, germ=None)
STEPS = {1: (-1, 0), 2: (1, 0), 4: (0, 1), 8: (0, -1)}


def area(x, y, w=1, h=1):
    return [(x + i, y + j) for i in range(w) for j in range(h)]


def box(cells):
    xs, ys = [c[0] for c in cells], [c[1] for c in cells]
    return [min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1]


class World:
    def __init__(self, x=0, y=0, w=256, h=384):
        self.limits = dict(x_min=x, x_max=x + w - 1, y_min=y, y_max=y + h - 1)
        self.inside, self.cells, self.fog, self.objects, self.count = set(area(x, y, w, h)), {}, set(), [], 0
        self.pod, self.has_radiation = (x + w // 2, y + h // 2), False

    def set(self, cells, **values):
        for c in cells:
            self.cells[c] = {**self.cells.get(c, CELL), **values}
            if 'element' in values and 'air' not in values:
                self.cells[c]['air'] = '.' if ELEMENTS[values['element']]['state'] != 'Gas' else '3' if values['element'] == 'Oxygen' else '0'

    def add(self, kind, cells, key=None, **values):
        self.count += 1
        self.objects.append(dict(values, kind=kind, key=key or f'o{self.count}', cells=[tuple(c) for c in cells]))
        return self.objects[-1]

    def building(self, type, symbol, cells, **values):
        return self.add('building', cells, **{**dict(type=type, symbol=symbol, priority=None, utility=False, net=None, germ=None, element=None, backwall=False,
                                                     layer=1, solid=False, battery=None), **values})

    def order(self, action, type, cells, priority=5, symbol=None, utility=False, net=None, key=None):
        return self.add('order', cells, key, action=action, type=type, priority=priority, symbol=symbol, utility=utility, net=net)

    def plant(self, type, prefab, cells, wild=True, farm='5', germ=None):
        return self.add('plant', cells, type=type, prefab=prefab, wild=wild, farm=farm, germ=germ)

    def entity(self, type, name, x, y, germ=None):
        return self.add('entity', [(x, y)], type=type, name=name, initial=type[0], germ=germ)

    def debris(self, element, x, y, kg, symbol='', type=None, prefab=None, count=None, kcal=None, germ=None):
        return self.add('debris', [(x, y)], type=type or ELEMENTS[element]['name'], prefab=prefab or element, symbol=symbol, element=element, kg=kg,
                        count=count, kcal=kcal, germ=germ)

    def segment(self, net, prefab, type, x, y, links, planned=False, reading=None, priority=None):
        """A line with its building, or with its order."""
        s = self.add('segment', [(x, y)], net=net, prefab=prefab, type=type, links=links, planned=planned, reading=reading)
        if planned:
            self.order('build', type, [(x, y)], priority or 5, 'P', True, net, s['key'])
        else:
            self.building(type, 'P', [(x, y)], utility=True, net=net, key=s['key'], element='Copper', priority=priority)
        return s

    def bridge(self, net, type, first, second, way, planned=False):
        return self.add('bridge', [first, second], net=net, type=type, way=way, planned=planned)

    def port(self, owner, net, role, x, y, planned=False):
        return self.add('port', [(x, y)], owner['key'], type=owner['type'], net=net, role=role, planned=planned)

    def start(self):
        return json.dumps(dict(x=self.pod[0], y=self.pod[1], radiation=self.has_radiation))

    def answer(self, left, bottom, w, h):
        """For the text after get_map|<world>|. With ~ the corner counts from the middle of the revealed cells."""
        middle = None
        if left.startswith('~'):
            seen = [c for c in self.inside if c not in self.fog]
            if not seen:
                return dict(unrevealed=True)
            middle = [(min(c[n] for c in seen) + max(c[n] for c in seen) + 1) // 2 for n in (0, 1)]
            left, bottom = middle[0] + int(left[1:]), middle[1] + int(bottom[1:])
        return dict(self.snapshot(int(left), int(bottom), int(w), int(h)), middle=middle)

    def snapshot(self, left, bottom, w, h):
        cells, visible, used = [], {}, set()
        for i in range(w * h):
            c = left + i % w, bottom + h - 1 - i // w
            if c not in self.inside or c in self.fog:
                cells.append('~' if c not in self.inside else '?')
                continue
            visible[c] = i
            cells.append(dict(self.cells.get(c, CELL)))
            used.add(cells[-1]['element'])
        objects = self.records(visible, used)
        return dict(cells=cells, elements={e: ELEMENTS[e] for e in sorted(used)}, objects=objects)

    def records(self, visible, used):
        """The things that are in the cells of visible, {cell: its number in the answer}. Their materials go into used."""
        objects = []
        for o in self.objects:
            shown = [c for c in o['cells'] if c in visible]
            if not shown:
                continue
            out = {k: v for k, v in o.items() if k != 'cells'}
            if o['kind'] == 'bridge':
                ends = [visible.get(e) for e in o['cells']]
                roles = ('link', 'link') if o['net'] in ('power', 'automation') else ('input', 'output')
                objects += [dict(out, role=roles[n], cell=ends[n], pair=ends[1 - n]) for n in (0, 1) if ends[n] is not None]
                continue
            if o['kind'] in ('segment', 'port'):
                out['cell'] = visible[shown[0]]
                if o['kind'] == 'segment':
                    x, y = shown[0]
                    out['links'] = sum(n for n, (dx, dy) in STEPS.items() if o['links'] & n and (x + dx, y + dy) in visible)
                    used |= {(o['reading'] or {}).get('element')} - {None}
            else:
                out.update(at=sorted(visible[c] for c in shown), rect=box(shown if o.get('utility') else o['cells']))
                used |= {o.get('element')} - {None}
            objects.append(out)
        return objects

    def picture(self, number, name, width, used):
        """Like a world of game/WorldReader.cs, with what the fog hides. Its cells never change here, so their columns are made once."""
        x, y, w, h = self.limits['x_min'], self.limits['y_min'], self.limits['x_max'] - self.limits['x_min'] + 1, self.limits['y_max'] - self.limits['y_min'] + 1
        places = [(x + i % w, y + i // w) for i in range(w * h)]
        if not hasattr(self, 'columns'):
            cells = [self.cells.get(c, CELL) for c in places]
            lists = {k: list(dict.fromkeys(v for v in values if v is not None)) for k, values in dict(
                palette=(c['element'] for c in cells), rooms=(c['room'] for c in cells), germs=(c['germ'] and c['germ']['name'] for c in cells)).items()}
            germs = [(i, c['germ']) for i, c in enumerate(cells) if c['germ']]
            self.columns = dict(
                lists, element=[lists['palette'].index(c['element']) for c in cells], kg=[c.get('kg', 1840 if ELEMENTS[c['element']]['state'] == 'Solid' else 1.8) for c in cells],
                temperature=[round(c['temperature'], 1) for c in cells], light=[c['light'] for c in cells], decor=[round(c['decor']) for c in cells], radiation=[c['radiation'] for c in cells] if self.has_radiation else [],
                room=[-1 if c['room'] is None else lists['rooms'].index(c['room']) for c in cells], air=''.join(c['air'] for c in cells), germ=[n for i, g in germs for n in (i, lists['germs'].index(g['name']), g['count'])])
        used |= set(self.columns['palette'])
        built = {c for o in self.objects if o.get('solid') for c in o['cells']}
        whole = self.records({c: c[1] * width + c[0] for c in places}, used)
        shown = self.records({c: c[1] * width + c[0] for c in places if c not in self.fog}, set())
        return dict(self.columns, number=number, name=name, x=x, y=y, w=w, h=h, seen=''.join('01'[c not in self.fog] for c in places), built=''.join('01'[c in built] for c in places),
                    objects=shown, hidden=[o for o in whole if o not in shown], gone=[i for i, o in enumerate(shown) if o not in whole])

    def orders(self):
        """Like game/OrderReader.cs: every revealed order of the world, whatever is in view"""
        rows = []
        for o in self.objects:
            shown = [c for c in o['cells'] if c in self.inside and c not in self.fog]
            if o['kind'] == 'order' and shown:
                x, y = min(shown, key=lambda c: (-c[1], c[0]))
                rows.append([o['key'], o['action'], o['type'], *box(shown if o['utility'] else o['cells']), o['priority'], x, y])
        return dict(orders=rows, faults=[])

    def find(self, kind):
        """Like game/FindReader.cs: what is revealed of one kind, whatever is in view. Nothing here is stored in anything, and every tile has 1 kg."""
        there = {c for c in self.inside if c not in self.fog}
        if kind == 'element':
            built = {c for o in self.objects if o.get('solid') for c in o['cells']}
            at = {c: ELEMENTS[self.cells.get(c, CELL)['element']] for c in there}
            names = sorted({e['name'] for e in at.values()})
            return dict(names=names, faults=[], cells=[[names.index(e['name']), *c, 1.0] for c, e in at.items() if e['state'] != 'Solid' or c not in built])
        fits = dict(debris=lambda o: o['kind'] == 'debris', plant=lambda o: o['kind'] == 'plant', building=lambda o: o['kind'] == 'building' and not o['utility'],
                    utility=lambda o: o['kind'] == 'building' and o['net'], duplicant=lambda o: o['kind'] == 'entity' and o['type'] == 'Duplicant',
                    critter=lambda o: o['kind'] == 'entity' and o['type'] != 'Duplicant').get(kind, lambda o: False)
        return dict(faults=[], objects=[dict(key=o['key'], type=o['type'], name=o.get('name') or o['type'], rect=box(o['cells']), kg=o.get('kg'), count=o.get('count'), goods=None,
                                             at=[n for c in o['cells'] if c in there for n in c]) for o in self.objects if fits(o) and there & set(o['cells'])])


class Colony:
    """worlds: the viewable ones by number, as in Session.worlds of test_map.py. names: {number: (name, type, kcal)}"""

    def __init__(self, worlds, names):
        self.worlds, self.names, self.people, self.alerts, self.count = worlds, names, [], [], 0
        self.time, self.research = dict(cycle=1, seconds=125, is_night=False), None
        self.schedules, self.printing = [dict(name='Default', current_block='Work')], dict(ready=False, remaining_seconds=1200.0)

    def person(self, key, name, world, status=(), stress=0.0, health=100.0, morale=0.0):
        self.people.append(dict(key=key, name=name, world=world, status=list(status), stress_pct=stress, health=health, morale=morale))

    def alert(self, severity, title, world=None):
        self.count += 1
        self.alerts.append(dict(occurrence=self.count, severity=severity, title=title, world=world))
        return self.count

    def answer(self, number, sections):
        if number != '0' and number not in self.worlds:
            return {}

        def here(world):
            return str(world) in self.worlds and number in ('0', str(world))
        whole = dict(time=self.time, population=len(self.people), research=self.research, schedules=self.schedules, printing=self.printing,
                     duplicants=[p for p in self.people if here(p['world'])], alerts=[a for a in self.alerts if a['world'] is None or here(a['world'])],
                     worlds=[dict(self.worlds[n].limits, id=int(n), name=name, type=type, population=sum(p['world'] == int(n) for p in self.people), food_kcal=kcal)
                             for n, (name, type, kcal) in self.names.items() if here(n)])
        return {s: whole[s] for s in sections.split(',')}


class Reports:
    """days: {cycle: {metric: (added, removed, net, lines)}}, each cell as [text, unit]. today is the open report. Without an entry a row is zero."""

    def __init__(self, today=1):
        self.today, self.days = today, {today: {}}

    def answer(self, which, metrics, expand):
        """For the text after get_reports|"""
        cycles = [self.today] if which == 'today' else [int(c) for c in which.split(',') if c]

        def row(metric, entry):
            added, removed, net, lines = entry or (['0', None], ['0', None], ['0', None], [])
            return dict(metric=metric, added=added, removed=removed, net=net, lines=lines if metric in expand.split(',') else [])
        return dict(reports=[dict(cycle=c, rows=[row(m, self.days[c].get(m)) for m in metrics.split(',')]) for c in cycles if c in self.days])


def history(last):
    """Reports 1 to last, which is today. Every cycle has its own numbers, and errands and oxygen have a breakdown."""
    reports = Reports(last)
    for c in range(1, last + 1):
        reports.days[c] = dict(
            errands=([str(c + 100), None], [str(c), None], ['100', None], [['Dig', [str(c + 100), None], [str(c), None], ['100', None], None]]),
            oxygen_generation=([f'{c}.5', 'kg'], ['500', 'g'], [str(c), 'kg'], [
                ['Ada', ['0', 'g'], ['500', 'g'], ['-500', 'g'], None], ['Oxygen Diffuser', [f'{c}.5', 'kg'], None, None, None], ['Breathing', None, ['-500', 'g'], None, 'Ada']]))
    return reports


def picture(worlds, clock, more=()):
    """What game/WorldReader.cs writes. worlds: [(number, name, World)]. more: records of the first world that its World does not have"""
    width, used = max(w.limits['x_max'] for _, _, w in worlds) + 1, set()
    out = dict(width=width, clock=round(clock, 3), radiation=any(w.has_radiation for _, _, w in worlds), worlds=[w.picture(n, name, width, used) for n, name, w in worlds], elements={e: ELEMENTS[e] for e in sorted(used)}, faults=[])
    out['worlds'][0]['objects'] += more
    return out


def worked():
    """The worked First Night example of research/mcp-design.md, with the numeric IDs it uses."""
    world = World()
    world.pod = 106, 51
    world.fog = {(110, 53), (111, 53), (111, 52)}
    world.set(area(80, 40, 60, 10), element='SandStone')
    world.set([(110, 50), (111, 50)], element='CarbonDioxide')
    things = {
        12: world.building('Cot', 'F', area(103, 50, 2, 2), element='SandStone', priority=5),
        8: world.building('Tile', 'T', [(109, 49)], element='SandStone', priority=5, solid=True, layer=9),
        9: world.plant('Mealwood', 'BasicSingleHarvestPlant', area(101, 50, 1, 2)),
        1: world.entity('Duplicant', 'Ada', 102, 50), 3: world.entity('Duplicant', 'Ren', 102, 50), 2: world.entity('Duplicant', 'Bo', 109, 50),
        10: world.entity('Hatch', None, 110, 50),
        13: world.order('build', 'Cot', area(105, 50, 2, 2), symbol='F'), 14: world.order('build', 'Cot', area(107, 50, 2, 2), symbol='F'),
        15: world.order('build', 'Insulated Tile', [(109, 49)], 7, 'I')}
    for element, x, kg in ('SandStone', 102, 400.0), ('SandStone', 109, 150.0), ('Cuprite', 109, 50.0), ('SandStone', 109, 50.0):
        world.debris(element, x, 50, kg)
    return world, {thing['key']: number for number, thing in things.items()}
