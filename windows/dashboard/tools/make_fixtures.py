"""Write the synthetic runs in ../fixtures.

Everything here is invented: the colony, the actions, the timings and the token
counts. No game, model or recording is involved. Output is the same every time.
Standard library only.  Usage: python -B tools/make_fixtures.py
"""
import json
import math
import shutil
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'fixtures'
W, H, NIGHT = 60, 36, 525.0
COTS = [(44, 20), (47, 20), (50, 20)]
ROOM = [(x, y) for x in range(42, 54) for y in range(18, 22)]
SHAFT = [(25, y) for y in range(22, 28)]
SOLID = {'SandStone': 1840, 'Dirt': 1560, 'Algae': 620, 'Cuprite': 1700, 'IgneousRock': 2100,
         'Katairite': 780, 'Sand': 900, 'OxyRock': 540, 'Carbon': 1100}


def h(x, y, seed):
    n = (x * 374761393 + y * 668265263 + seed * 1274126177) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffffffff) / 0xffffffff


def noise(x, y, seed):
    xi, yi = math.floor(x), math.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = h(xi, yi, seed) * (1 - fx) + h(xi + 1, yi, seed) * fx
    low = h(xi, yi + 1, seed) * (1 - fx) + h(xi + 1, yi + 1, seed) * fx
    return top * (1 - fy) + low * fy


def blob(x, y, cx, cy, rx, ry, seed, rough=.45):
    return math.hypot((x - cx) / rx, (y - cy) / ry) + (noise(x / 2.3, y / 2.3, seed) - .5) * rough < 1


def base_world():
    """Element per cell before anybody touches the colony."""
    world = {}
    for y in range(H):
        for x in range(W):
            el = 'SandStone'
            if noise(x / 5, y / 3.4, 1) > .66:
                el = 'Dirt'
            if noise(x / 4, y / 4, 2) > .74:
                el = 'Algae'
            if noise(x / 3, y / 2.4, 3) > .80:
                el = 'Cuprite'
            if noise(x / 3, y / 3, 4) > .86:
                el = 'Carbon'
            if y > 27 + 2.5 * noise(x / 5, 0, 5):
                el = 'IgneousRock'
            if y > 31.5 + 2.2 * noise(x / 4, 0, 6):
                el = 'Katairite'
            if blob(x, y, 30.5, 16.8, 11.5, 5.4, 7) or (21 <= x <= 41 and 17 <= y <= 21):
                el = 'Oxygen'
            if blob(x, y, 25.5, 29, 5.6, 2.1, 8, .2):
                el = 'CarbonDioxide'
            if blob(x, y, 50, 9, 6, 3, 9):
                el = 'ContaminatedOxygen'
            if blob(x, y, 15, 6, 6.4, 2.7, 10):
                el = 'Hydrogen'
            if blob(x, y, 14.5, 18.5, 4.4, 3.2, 11):
                el = 'Water' if y >= 18 else 'Oxygen'
            if y >= 22 and 21 <= x <= 53 and y <= 23:   # firm floor under the cave and the barracks
                el = 'SandStone' if h(x, y, 12) > .22 else 'Dirt'
            if (x, y) in ROOM:
                el = 'Sand' if h(x, y, 13) > .86 else 'Algae' if h(x, y, 14) > .84 else 'SandStone'
            if x in (0, W - 1) or y in (0, H - 1):
                el = 'Katairite'
            world[x, y] = el
    for x in (45, 51):
        world[x, 22] = 'Sand'
    return world


GAS = {'Oxygen', 'CarbonDioxide', 'ContaminatedOxygen', 'Hydrogen'}


def phase(el):
    return 'gas' if el in GAS else 'liquid' if el == 'Water' else 'vacuum' if el == 'Vacuum' else 'solid'


def reveal(world, seen):
    """Reveal rock around every open cell joined to the starting cave. Fog never comes back."""
    todo, open_cells = [(30, 17)], {(30, 17)}
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q in world and q not in open_cells and phase(world[q]) != 'solid':
                open_cells.add(q)
                todo.append(q)
    for x, y in open_cells:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                q = (x + dx, y + dy)
                if q in world and math.hypot(dx, dy * 1.1) < 3.5 + 1.2 * noise(q[0] / 2, q[1] / 2, 15):
                    seen.add(q)


def footprint(x, y, w, hh):
    return [(x + i, y + j) for j in range(hh) for i in range(w)]


SIZES = {'Bed': (2, 2), 'Ladder': (1, 1), 'Tile': (1, 1), 'Outhouse': (2, 3), 'Headquarters': (4, 4),
         'RationBox': (2, 2), 'StorageLocker': (1, 2)}


class Run:
    def __init__(self, key, title, note, agent, seed):
        self.key, self.title, self.note, self.agent, self.seed = key, title, note, agent, seed
        self.sim = self.start = 75.0
        self.elapsed, self.actions, self.advances, self.stops, self.orders = 0.0, [], [], [75.0], []
        self.usage = dict(input_tokens=0, output_tokens=0, cache_creation_input_tokens=0,
                          cache_read_input_tokens=0, reasoning_tokens=0)

    def think(self, seconds, tokens_in, tokens_out, reasoning=0):
        self.elapsed += seconds
        self.usage['input_tokens'] += tokens_in
        self.usage['output_tokens'] += tokens_out
        self.usage['reasoning_tokens'] += reasoning

    def act(self, tool, title, outcome, cells=(), detail=None, **more):
        self.elapsed += .4
        row = dict(id='a%02d' % (len(self.actions) + 1), sim_s=round(self.sim, 1),
                   elapsed_s=round(self.elapsed, 1), tool=tool, title=title, outcome=outcome,
                   cells=[list(c) for c in cells], detail=detail, **more)
        self.actions.append(row)
        return row

    def dig(self, title, cells, begin, end, stop_at=None):
        """Cells finish one at a time from begin to end. stop_at leaves the rest undug."""
        done = len(cells) if stop_at is None else stop_at
        times = {c: begin + (end - begin) * (i + 1) / len(cells) for i, c in enumerate(cells[:done])}
        full = done == len(cells)
        self.act('place_orders', title, 'completed' if full else 'in_progress', cells,
                 '%d of %d cells dug' % (done, len(cells)),
                 completed_s=round(max(times.values()), 1) if full else None)
        self.orders.append(('dig', cells, times, self.sim))

    def build(self, title, kind, spots, times, detail=None, outcome=None, cancelled=None):
        cells = [c for s in spots for c in footprint(*s, *SIZES[kind])]
        done = [t for t in times if t is not None]
        full = len(done) == len(spots)
        state = outcome or ('completed' if full else 'planned')
        if detail is None and len(spots) > 1:
            detail = '%d of %d built' % (len(done), len(spots))
        self.act('place_orders', title, state, cells, detail,
                 completed_s=round(max(done), 1) if full else None)
        self.orders.append(('build', kind, list(zip(spots, times)), self.sim, cancelled))

    def advance(self, seconds, target, actual):
        wall = seconds / actual
        begin = self.sim
        self.act('advance_time', 'Run %g s at %g×' % (seconds, target), 'done',
                 detail='Ran at %.2f× on average' % actual)
        self.advances.append(dict(start_s=begin, end_s=begin + seconds, target_x=target,
                                  wall_s=round(wall, 2), start_elapsed_s=round(self.elapsed, 1)))
        self.sim += seconds
        self.elapsed += wall
        self.stops.append(self.sim)

    # ---- state of the colony at one moment

    def snapshot(self, t, dupes, mask=None):
        world, seen, extra = dict(BASE), set(), []
        reveal(world, seen)
        extra.append(('building', 'Headquarters', footprint(28, 18, 4, 4)))
        dug, tiles = [], []
        for order in self.orders:
            if order[-1 if order[0] == 'dig' else 3] > t:
                continue
            if order[0] == 'dig':
                for c in order[1]:
                    if order[2].get(c, 1e9) <= t:
                        dug.append(c)
                    elif phase(world[c]) == 'solid':
                        extra.append(('digMarker', 'Dig', [c]))
            else:
                _, kind, spots, _, cancelled = order
                for spot, done in spots:
                    built = done is not None and done <= t
                    if not built and cancelled is not None and cancelled <= t:
                        continue
                    cells = footprint(*spot, *SIZES[kind])
                    extra.append(('building' if built else 'blueprint', kind, cells))
                    if kind == 'Tile' and built:
                        tiles.append(cells[0])
        for c in dug:
            world[c] = 'CarbonDioxide' if c[1] >= 26 else 'Oxygen'
        for c in tiles:   # a tile goes in after its cell is dug
            world[c] = 'SandStone'
        reveal(world, seen)
        piles = {}
        for x, y in dug:
            if h(x, y, 21) > .62 and (x, y) not in tiles:
                while phase(world.get((x, y + 1), 'Katairite')) != 'solid':
                    y += 1
                piles[x, y] = BASE[x, y] if phase(BASE[x, y]) == 'solid' else 'SandStone'
        extra += [('resource', el, [c]) for c, el in sorted(piles.items())]
        for i, (name, (x, y)) in enumerate(dupes):
            if any(phase(world[c]) == 'solid' for c in ((x, y), (x, y - 1))):
                x, y = 34 + i, 21   # that spot has not been dug yet
            extra.append(('duplicant', name, [(x, y), (x, y - 1)]))
        if mask:
            seen -= {c for c in seen if mask(*c)}
        cells = []
        for y in range(H):
            for x in range(W):
                if (x, y) not in seen:
                    cells.append(dict(x=x, y=y, visible=False))
                    continue
                el = world[x, y]
                kind = phase(el)
                if kind == 'solid':
                    built = any(k == 'building' and i == 'Tile' and (x, y) in c for k, i, c in extra)
                    mass = 200 if built else SOLID[el] * (.7 + .6 * noise(x / 3, y / 3, 16))
                elif kind == 'liquid':
                    mass = 940 + 40 * h(x, y, 17)
                else:
                    near = 1.75 if el == 'Oxygen' else 1.3
                    drop = .55 * max(0, x - 41) / 12 + .25 * max(0, 15 - y) / 6
                    mass = max(.18, near * (1 - drop) + .3 * (noise(x / 4, y / 3, 18) - .5) - (t - 75) / 2600)
                heat = 21 + max(0, y - 23) * 1.7 + 4 * noise(x / 7, y / 6, 19) - max(0, 9 - y) * 1.1
                if any(k == 'building' and i == 'Headquarters' and (x, y) in c for k, i, c in extra):
                    heat += 3
                cells.append(dict(x=x, y=y, visible=True, element=el, phase=kind,
                                  massKg=round(mass, 2 if kind != 'solid' else 0), temperatureC=round(heat, 1)))
        # Same rule as the real exporter: an object partly in fog is left out, not named.
        entities = [dict(kind=k, id=i, cells=[dict(x=x, y=y) for x, y in c])
                    for k, i, c in extra if all(q in seen for q in c)]
        return dict(version=4, world='0', cycle=int(t // 600), width=W, height=H, cells=cells, entities=entities)

    def write(self, dupes, evidence, budgets, mask=None, usage=None):
        folder = OUT / self.key
        folder.mkdir(parents=True)
        maps = []
        for i, t in enumerate(self.stops):
            last = i == len(self.stops) - 1
            name = 'map-final.json' if last else 'map-%03d.json' % t
            shot = self.snapshot(t, dupes(i, last), mask if last else None)
            (folder / name).write_text(json.dumps(shot, separators=(',', ':')), encoding='utf-8')
            maps.append(dict(sim_s=t, file=name, final=last))
        self.usage.update(usage or {})
        for b in budgets:
            if b['name'] == 'Total tokens':
                b['used'] = self.usage['input_tokens'] + self.usage['output_tokens']
        for i, c in enumerate(evidence['cots']):   # the last order for this cot
            c['action'] = [a['id'] for a in self.actions if a['title'] == 'Build cot %d' % (i + 1)][-1]
        doc = dict(schema='oni-bench-dashboard/run-1', synthetic=True, id=self.key, title=self.title,
                   note=self.note, agent=self.agent,
                   milestone=dict(cot_id='Bed', cots_required=3, duplicants_required=3, night_starts_s=NIGHT),
                   time=dict(start_s=self.start, end_s=self.sim, elapsed_s=round(self.elapsed, 1)),
                   maps=maps, advances=self.advances, actions=self.actions, evidence=evidence,
                   usage=self.usage, budgets=budgets)
        (folder / 'run.json').write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')


NAMES = ('Wren', 'Tobi', 'Marlo')
SPOTS = [[(27, 21), (33, 21), (35, 21)], [(41, 21), (40, 21), (25, 21)], [(43, 21), (42, 21), (25, 23)],
         [(45, 21), (43, 21), (25, 25)], [(46, 21), (49, 21), (27, 30)], [(44, 21), (49, 21), (36, 21)],
         [(46, 21), (52, 21), (42, 21)], [(46, 21), (49, 21), (42, 21)], [(46, 21), (49, 21), (53, 21)]]


def dupes(i, last):
    return list(zip(NAMES, SPOTS[-1] if last else SPOTS[min(i, len(SPOTS) - 2)]))


def alive(at, **over):
    return [dict(name=n, alive=over.get(n, True), observed_s=at if over.get(n, True) is not None else None)
            for n in NAMES]


def cot(i, done, reachable=True):
    return dict(cell=list(COTS[i]), completed_s=done, reachable=reachable)


def opening(run, slow=1.0):
    run.think(21 * slow, 6100, 420, 260)
    run.act('get_status', 'Check the colony and clock', 'done', detail='Paused. Three duplicants in view.')
    run.act('view', 'Look at the starting cave', 'done', detail='Camera 48 × 25 cells')
    run.think(34 * slow, 7400, 910, 640)
    run.dig('Dig out the barracks', ROOM, 82, 236)
    run.build('Build an outhouse', 'Outhouse', [(36, 19)], [131])


BASE = base_world()


def make_clear():
    run = Run('01-three-cots', 'Three cots before nightfall',
              'All three cots are finished and all three duplicants are alive.',
              dict(label='Scripted fixture A', kind='cloud'), 1)
    opening(run)
    run.advance(60, 3, 2.97)
    run.think(18, 8200, 510, 300)
    run.build('Build ladders down the shaft', 'Ladder', SHAFT, [156 + 14 * i for i in range(6)])
    run.dig('Dig the shaft', SHAFT, 140, 218)
    run.advance(75, 3, 2.98)
    run.think(15, 8800, 390, 210)
    run.act('inspect_tile', 'Inspect the floor at 45, 22', 'done', [(45, 22)], 'Sand. Soft floor under the first cot.')
    run.build('Replace two sand cells with tile', 'Tile', [(45, 22), (51, 22)], [None, None],
              'Skipped: natural rock is in the way', 'skipped', cancelled=0)
    run.dig('Dig the two sand cells', [(45, 22), (51, 22)], 222, 238)
    run.advance(45, 3, 2.96)
    run.think(12, 9100, 340, 190)
    run.build('Build two floor tiles', 'Tile', [(45, 22), (51, 22)], [272, 281])
    run.build('Build cot 1', 'Bed', [COTS[0]], [318])
    run.advance(60, 3, 2.98)
    run.think(16, 9600, 420, 230)
    run.build('Build cot 2', 'Bed', [COTS[1]], [371])
    run.build('Build cot 3', 'Bed', [COTS[2]], [436])
    run.advance(75, 3, 2.95)
    run.think(11, 9900, 260, 120)
    run.act('inspect_building', 'Check cot 2', 'done', footprint(*COTS[1], 2, 2), 'Finished building')
    run.advance(60, 3, 2.98)
    run.think(14, 10300, 380, 200)
    run.act('view', 'Check all three cots', 'done', detail='Three finished cots in view')
    run.advance(75, 3, 2.97)
    run.write(dupes, dict(cots=[cot(0, 318), cot(1, 371), cot(2, 436)], duplicants=alive(525)),
              [dict(name='Total tokens', used=None, limit=120000, unit='tokens'),
               dict(name='Tool calls', used=len(run.actions), limit=60, unit='calls'),
               dict(name='Elapsed time', used=round(run.elapsed, 1), limit=900, unit='s')])
    return run


def make_unfinished():
    run = Run('02-unfinished-cot', 'Third cot left as a blueprint',
              'Two cots are finished. The third was ordered late and is still a blueprint when night starts.',
              dict(label='Scripted fixture B', kind='cloud'), 2)
    opening(run, 1.3)
    run.advance(60, 3, 2.96)
    run.think(29, 8600, 720, 480)
    run.build('Build ladders down the shaft', 'Ladder', SHAFT, [172 + 21 * i for i in range(6)])
    run.dig('Dig the shaft', SHAFT, 150, 262)
    run.advance(90, 3, 2.98)
    run.think(38, 9400, 1130, 810)
    run.build('Build cot 1', 'Bed', [COTS[0]], [None], 'Skipped: 43, 21 to 46, 21 were not dug out yet', 'skipped', cancelled=0)
    run.build('Build a ration box', 'RationBox', [(33, 20)], [296])
    run.advance(60, 3, 2.31)
    run.think(26, 9900, 640, 390)
    run.build('Build cot 1', 'Bed', [COTS[0]], [352])
    run.build('Build a storage locker', 'StorageLocker', [(39, 20)], [None], 'Cancelled by the agent at 390 s',
              'cancelled', cancelled=390)
    run.advance(105, 3, 2.97)
    run.think(31, 10800, 880, 610)
    run.act('cancel_orders', 'Cancel the storage locker', 'done', footprint(39, 20, 1, 2))
    run.build('Build cot 2', 'Bed', [COTS[1]], [447])
    run.dig('Dig out more copper', [(x, y) for y in (22, 23) for x in range(33, 41)], 398, 560, stop_at=7)
    run.advance(75, 3, 2.98)
    run.think(44, 11900, 1240, 930)
    run.act('get_resources', 'Check building materials', 'error', detail='The tool returned stock_not_recorded')
    run.build('Build cot 3', 'Bed', [COTS[2]], [None], 'Blueprint placed. Nobody had started it by 525 s')
    run.advance(60, 3, 2.97)
    run.write(dupes, dict(cots=[cot(0, 352), cot(1, 447), cot(2, None, None)],
                          duplicants=alive(525)),
              [dict(name='Total tokens', used=None, limit=120000, unit='tokens'),
               dict(name='Tool calls', used=len(run.actions), limit=60, unit='calls'),
               dict(name='Elapsed time', used=round(run.elapsed, 1), limit=900, unit='s')])
    return run


def make_late():
    run = Run('03-third-cot-late', 'Third cot finished after dark',
              'The final map shows three finished cots, but the last one was built 28 s after night started.',
              dict(label='Scripted fixture C', kind='cloud'), 3)
    opening(run)
    run.advance(75, 3, 2.98)
    run.think(24, 8500, 610, 370)
    run.build('Build ladders down the shaft', 'Ladder', SHAFT, [178 + 17 * i for i in range(6)])
    run.dig('Dig the shaft', SHAFT, 160, 246)
    run.advance(105, 3, 1.42)
    run.think(22, 9300, 520, 300)
    run.build('Build cot 1', 'Bed', [COTS[0]], [341])
    run.advance(90, 3, 2.95)
    run.think(33, 9900, 930, 640)
    run.build('Build cot 2', 'Bed', [COTS[1]], [402])
    run.advance(90, 1, 1.0)
    run.think(19, 10400, 480, 260)
    run.build('Build cot 3', 'Bed', [COTS[2]], [553])
    run.advance(75, 3, 2.96)
    run.think(17, 10900, 350, 180)
    run.act('view', 'Check the barracks after dark', 'done', detail='Cot 3 is still a blueprint at 510 s')
    run.advance(60, 3, 2.98)
    run.write(dupes, dict(cots=[cot(0, 341), cot(1, 402), cot(2, 553)], duplicants=alive(570)),
              [dict(name='Total tokens', used=None, limit=120000, unit='tokens'),
               dict(name='Tool calls', used=len(run.actions), limit=60, unit='calls'),
               dict(name='Elapsed time', used=round(run.elapsed, 1), limit=900, unit='s')])
    return run


def make_incomplete():
    run = Run('04-evidence-missing', 'Local agent, evidence missing',
              'The final capture masked part of the barracks, so the third cot cannot be confirmed. '
              'One duplicant has no recorded status.',
              dict(label='Scripted fixture D', kind='local'), 4)
    opening(run, 1.9)
    run.advance(75, 3, 2.93)
    run.think(61, 7100, 690)
    run.build('Build cot 1', 'Bed', [COTS[0]], [298])
    run.advance(120, 3, 2.94)
    run.think(57, 7700, 810)
    run.build('Build cot 2', 'Bed', [COTS[1]], [376])
    run.act('place_orders', 'Build a ladder at 25, 22', 'unconfirmed', [(25, 22)],
            'Sent, but the plan was never read back')
    run.advance(120, 3, 2.95)
    run.think(66, 8200, 730)
    run.build('Build cot 3', 'Bed', [COTS[2]], [462],
              'Reported as complete, but the final map does not show the cell', 'unverified')
    run.advance(105, 3, 2.94)
    run.write(dupes, dict(cots=[cot(0, 298), cot(1, 376), cot(2, None, None)],
                          duplicants=alive(495, Marlo=None)),
              [dict(name='Tool calls', used=len(run.actions), limit=60, unit='calls'),
               dict(name='Local generation time', used=341, limit=600, unit='s'),
               dict(name='Elapsed time', used=round(run.elapsed, 1), limit=900, unit='s'),
               dict(name='Peak video memory', used=None, limit=16, unit='GB')],
              mask=lambda x, y: x >= 51 and y >= 10,
              usage=dict(reasoning_tokens=None, cache_creation_input_tokens=None, cache_read_input_tokens=None))
    return run


def example():
    """The smallest useful run, for ../README.md: one room and one finished cot."""
    rows = ['##########', '#ooooooo??', '#ooooooo??', '#ooooooo??', '##########']
    cells = []
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            cells.append(dict(x=x, y=y, visible=False) if c == '?' else dict(
                x=x, y=y, visible=True, element='SandStone' if c == '#' else 'Oxygen', phase='solid' if c == '#' else 'gas',
                massKg=1800 if c == '#' else 1.6, temperatureC=22))
    at = lambda *cs: [dict(x=x, y=y) for x, y in cs]
    entities = [dict(kind='building', id='Bed', cells=at((2, 2), (3, 2), (2, 3), (3, 3))),
                dict(kind='blueprint', id='Bed', cells=at((5, 2), (6, 2), (5, 3), (6, 3))),
                dict(kind='duplicant', id='Wren', cells=at((4, 3), (4, 2)))]
    lines = lambda items: ',\n  '.join(json.dumps(i) for i in items)
    (OUT.parent / 'example').mkdir(exist_ok=True)
    (OUT.parent / 'example' / 'map-final.json').write_text(
        '{"version": 4, "world": "0", "cycle": 0, "width": 10, "height": 5,\n "cells": [\n  %s],\n "entities": [\n  %s]}\n'
        % (lines(cells), lines(entities)), encoding='utf-8')


if __name__ == '__main__':
    example()
    for old in OUT.glob('0*'):
        shutil.rmtree(old)
    for make in (make_clear, make_unfinished, make_late, make_incomplete):
        run = make()
        total = run.usage['input_tokens'] + run.usage['output_tokens']
        print(run.key, 'sim', run.sim, 'elapsed', round(run.elapsed), 'actions', len(run.actions), 'tokens', total)
        for a in run.actions:
            if 'cot' in a['title'] or a['outcome'] not in ('done', 'completed'):
                print('  ', a['id'], a['sim_s'], a['title'], a['outcome'])
