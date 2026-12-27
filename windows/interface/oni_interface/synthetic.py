"""A small deterministic colony for offline tests. Not ONI's simulation.

Duplicants walk, climb, dig and build with fixed durations. Digging leaves vacuum and
half the mass as a loose stack, and uncovers nearby cells. Gas, heat, needs, priorities,
skills and schedules are not simulated. There is no randomness.
"""
from __future__ import annotations

import copy
from collections import deque

from .backend import Backend
from .model import BUILDS, ORDER_TYPES, Observation, Receipt
from .scenarios import SCENARIOS

TICKS = 5            # Ticks per game second.
STEP_TICKS = 2       # Moving one cell.
DIG_TICKS = 20
BUILD_TICKS = 15
REVEAL = 2           # Cells uncovered around a dug cell.
MAX_TICKS = 600 * TICKS


def _explore(world, start):
    """Every cell reachable from start: {cell: (steps, previous cell)}."""
    found, queue = {start: (0, None)}, deque([start])
    while queue:
        spot = queue.popleft()
        for nxt in world.moves(*spot):
            if nxt not in found:
                found[nxt] = (found[spot][0] + 1, spot)
                queue.append(nxt)
    return found


def _route(found, goals):
    """Cheapest (cost, path) to any goal, or None. goals maps cell -> extra cost."""
    reachable = [(found[g][0] + extra, g) for g, extra in goals.items() if g in found]
    if not reachable:
        return None
    cost, spot = min(reachable)
    path = []
    while found[spot][1] is not None:
        path.append(spot)
        spot = found[spot][1]
    return cost, path[::-1]


class World:
    """Full state, including hidden cells. Only SyntheticBackend.observe() may leave it."""

    def __init__(self, scenario):
        self.width, self.height = scenario['size']
        self.cells = copy.deepcopy(scenario['cells'])
        self.discovered = set(scenario['discovered'])
        self.entities = copy.deepcopy(scenario['entities'])
        self.ladders = {tuple(e['cells'][0]) for e in self.entities if e['id'] == 'Ladder'}
        self.stored = dict(scenario['stored'])        # element -> kg inside containers
        self.fixed_alerts = copy.deepcopy(scenario['alerts'])
        self.dupes = [dict(name=n, x=x, y=y, task=None, path=[], wait=0, work=0,
                           status=dict(scenario['vitals'])) for n, x, y in scenario['dupes']]
        self.orders, self.tick, self.dirty, self.events = {}, 0, True, []

    # ---- geometry

    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def solid(self, x, y):
        return not self.inside(x, y) or self.cells[y][x]['phase'] == 'solid'

    def rock(self, x, y):
        return self.solid(x, y) and not self.cells[y][x]['constructed']

    def ladder(self, x, y):
        return (x, y) in self.ladders

    def _open(self, x, y):
        return (x, y) in self.discovered and not self.solid(x, y)

    def supported(self, x, y):
        return self.solid(x, y + 1) or self.ladder(x, y) or self.ladder(x, y + 1)

    def stands(self, x, y):
        # The cell below must be discovered too, or a route would reveal what is hidden there.
        return (self._open(x, y) and self._open(x, y - 1) and (x, y + 1) in self.discovered
                and self.supported(x, y))

    def moves(self, x, y):
        for dx in (-1, 1):
            nx = x + dx
            if self.stands(nx, y):
                yield nx, y
            if self.stands(nx, y - 1) and self._open(x, y - 2):
                yield nx, y - 1
            if self.stands(nx, y + 1) and self._open(nx, y - 1):
                yield nx, y + 1
        if self.ladder(x, y) and self.stands(x, y - 1):
            yield x, y - 1
        if self.ladder(x, y + 1) and self.stands(x, y + 1):
            yield x, y + 1

    def _work_spots(self, order):
        """Standing cells that reach the target, with a penalty for undermining oneself."""
        tx, ty, spots = order['x'], order['y'], {}
        for sx in (tx - 1, tx, tx + 1):
            for sy in range(ty - 1, ty + 4):
                body = ((sx, sy), (sx, sy - 1))
                if not self.stands(sx, sy) or (order['type'] == 'tile' and (tx, ty) in body):
                    continue
                if any(self.solid(sx, y) for y in range(ty + 1, sy - 1)):
                    continue      # rock overhead is in the way
                digs_floor = (sx, sy + 1) == (tx, ty) and order['type'] == 'dig'
                spots[sx, sy] = 20 if digs_floor and not self.ladder(sx, sy) else 0
        return spots

    # ---- materials

    def _loose(self, element=None):
        return [e for e in self.entities if e['kind'] == 'resource' and element in (None, e['id'])
                and tuple(e['cells'][0]) in self.discovered]

    def stock(self):
        """What a resource panel shows: containers plus loose stacks already discovered."""
        totals = dict(self.stored)
        for e in self._loose():
            totals[e['id']] = totals.get(e['id'], 0) + e['massKg']
        return totals

    def _take(self, element, kg):
        for e in self._loose(element):
            used = min(kg, e['massKg'])
            e['massKg'] -= used
            kg -= used
            if e['massKg'] <= 0:
                self.entities.remove(e)
        if kg:
            self.stored[element] = self.stored.get(element, 0) - kg

    def _drop(self, element, kg, x, y):
        while not self.solid(x, y + 1) and self.inside(x, y + 1):
            y += 1
        for e in self._loose(element):
            if e['cells'] == [[x, y]]:
                e['massKg'] += kg
                return
        self.entities.append(dict(kind='resource', id=element, cells=[[x, y]], massKg=kg))

    def _settle(self):
        for e in [e for e in self.entities if e['kind'] == 'resource']:
            x, y = e['cells'][0]
            if not self.solid(x, y + 1):
                self.entities.remove(e)
                self._drop(e['id'], e['massKg'], x, y)

    # ---- orders

    def _event(self, kind, **facts):
        self.events.append(dict(atSeconds=self.tick / TICKS, type=kind, **facts))

    def active(self):
        return [o for o in self.orders.values() if o['state'] in ('planned', 'in_progress')]

    def _block(self, order, code, message):
        if (order['blocked'] or {}).get('code') != code:
            first = not any((o['blocked'] or {}).get('code') == code for o in self.active())
            order['blocked'] = dict(code=code, message=message)
            self._event('order_blocked', orderId=order['id'], orderType=order['type'],
                        cell=[order['x'], order['y']], code=code)
            if first and code == 'insufficient_materials':
                self._event('alert', title='Missing building materials', cell=[order['x'], order['y']])

    def _release(self, dupe):
        if dupe['task']:
            order = self.orders[dupe['task']]
            if order['state'] == 'in_progress':
                order['state'] = 'planned'
        dupe.update(task=None, path=[], work=0, wait=0)
        self.dirty = True

    def _assign(self):
        """Give open orders to idle duplicants, strictly in the order they were placed."""
        self.dirty = False
        idle = [d for d in self.dupes if not d['task'] and not d['path'] and self.supported(d['x'], d['y'])]
        maps = [_explore(self, (d['x'], d['y'])) for d in self.dupes]
        free = self.stock()
        for order in self.active():
            if order['state'] == 'in_progress' and order['type'] in BUILDS:
                free[order['material']] = free.get(order['material'], 0) - BUILDS[order['type']]['massKg']
        for order in self.active():
            if order['state'] == 'in_progress':
                continue
            here = [o for o in self.active() if (o['x'], o['y']) == (order['x'], order['y'])]
            if order['type'] in BUILDS:
                if any(o['type'] == 'dig' for o in here) and self.rock(order['x'], order['y']):
                    self._block(order, 'waiting_for_dig', 'A dig order at this cell comes first.')
                    continue
                need = BUILDS[order['type']]['massKg']
                if free.get(order['material'], 0) < need:
                    self._block(order, 'insufficient_materials',
                                f'Needs {need} kg of {order["material"]}.')
                    continue
            spots = self._work_spots(order)
            routes = [(r, i) for i, found in enumerate(maps) if (r := _route(found, spots))]
            if not routes:
                self._block(order, 'unreachable', 'No duplicant has a known path within reach.')
                continue
            order['blocked'] = None
            routes = [(r[0], i, r[1]) for r, i in routes if self.dupes[i] in idle]
            if not routes:
                continue
            _, i, path = min(routes)
            idle.remove(self.dupes[i])
            self.dupes[i].update(task=order['id'], path=path, work=0, wait=0)
            order['state'] = 'in_progress'
            if order['type'] in BUILDS:
                free[order['material']] -= BUILDS[order['type']]['massKg']

    def _clear(self, x, y):
        old = self.cells[y][x]
        self.cells[y][x] = dict(element='Vacuum', phase='vacuum', massKg=0, temperatureC=None,
                                lux=old['lux'], constructed=False)
        new = {(cx, cy) for cx in range(x - REVEAL, x + REVEAL + 1)
               for cy in range(y - REVEAL, y + REVEAL + 1) if self.inside(cx, cy)} - self.discovered
        self.discovered |= new
        if new:
            self._event('cells_revealed', count=len(new), cell=[x, y])
        self._settle()
        self._drop(old['element'], old['massKg'] / 2, x, y)

    def _step_aside(self, dupe, x, y):
        """Send a duplicant to the nearest spot that keeps its body out of a cell."""
        self._release(dupe)
        clear = {(sx, sy): 0 for sx in range(x - 6, x + 7) for sy in range(y - 6, y + 7)
                 if (x, y) not in ((sx, sy), (sx, sy - 1)) and self.stands(sx, sy)}
        route = _route(_explore(self, (dupe['x'], dupe['y'])), clear)
        if route:
            dupe['path'] = route[1]

    def _work(self, dupe):
        order = self.orders[dupe['task']]
        x, y = order['x'], order['y']
        dupe['work'] += 1
        if self.rock(x, y):
            if dupe['work'] >= DIG_TICKS:
                self._clear(x, y)
                dupe['work'] = 0
                if order['type'] == 'dig':
                    self._finish(dupe, order)
            return
        if order['type'] == 'dig':        # cleared by someone else
            self._finish(dupe, order)
            return
        if dupe['work'] < BUILD_TICKS:
            return
        if order['type'] == 'tile':
            inside = [d for d in self.dupes if (x, y) in ((d['x'], d['y']), (d['x'], d['y'] - 1))]
            for other in inside:
                if not other['path']:
                    self._step_aside(other, x, y)
            if inside:
                return
        need = BUILDS[order['type']]
        self._take(order['material'], need['massKg'])
        self.entities.append(dict(kind='building', id=need['id'], cells=[[x, y]]))
        if order['type'] == 'ladder':
            self.ladders.add((x, y))
        if order['type'] == 'tile':
            self.cells[y][x] = dict(element=order['material'], phase='solid', massKg=need['massKg'],
                                    temperatureC=20, lux=self.cells[y][x]['lux'], constructed=True)
            for e in [e for e in self.entities if e['kind'] == 'resource' and e['cells'] == [[x, y]]]:
                e['cells'] = [[x, y - 1]]     # pushed up out of the new tile
        self._finish(dupe, order)

    def _finish(self, dupe, order):
        self._release(dupe)
        order.update(state='completed', blocked=None)
        self._event('order_completed', orderId=order['id'], orderType=order['type'],
                    cell=[order['x'], order['y']])

    def step(self):
        self.tick += 1
        if self.dirty:
            self._assign()
        for dupe in self.dupes:
            x, y = dupe['x'], dupe['y']
            if not self.supported(x, y):
                dupe['y'] += 1
                self._release(dupe)
            elif dupe['path']:
                dupe['wait'] += 1
                if dupe['wait'] >= STEP_TICKS:
                    dupe['wait'] = 0
                    if dupe['path'][0] in self.moves(x, y):
                        dupe['x'], dupe['y'] = dupe['path'].pop(0)
                        self.dirty = self.dirty or not dupe['path'] and not dupe['task']
                    else:
                        self._release(dupe)
            elif dupe['task']:
                if (x, y) in self._work_spots(self.orders[dupe['task']]):
                    self._work(dupe)
                else:
                    self._release(dupe)


class SyntheticBackend(Backend):
    capabilities = frozenset(ORDER_TYPES) | {'cancel', 'advance', 'reset'}

    def __init__(self, name):
        if name not in SCENARIOS:
            raise ValueError(f'unknown scenario, choose from {", ".join(SCENARIOS)}')
        self._name, self._scenario = name, SCENARIOS[name]()
        self.reset()

    def describe(self):
        return dict(source=f'synthetic {self._name}', synthetic=True, camera=self._scenario['camera'],
                    timeModel='toy simulation, not ONI')

    def reset(self):
        self._world = World(self._scenario)

    def observe(self):
        w = self._world
        cells = [w.cells[y][x] if (x, y) in w.discovered else None
                 for y in range(w.height) for x in range(w.width)]
        entities = [dict(e, reading=f'{e["massKg"]:g} kg') if e['kind'] == 'resource' else e
                    for e in w.entities]
        for d in w.dupes:
            order = w.orders.get(d['task'])
            doing = 'Idle' if not order and not d['path'] else 'Moving' if not order else \
                f'{"Going to" if d["path"] else "Working on"} {order["id"]}'
            entities.append(dict(kind='duplicant', id=d['name'], cells=[[d['x'], d['y']]],
                                 status=dict(d['status'], activity=doing)))
        for o in w.active():
            entities.append(dict(kind='digMarker' if o['type'] == 'dig' else 'blueprint',
                                 id='Dig' if o['type'] == 'dig' else BUILDS[o['type']]['id'],
                                 cells=[[o['x'], o['y']]], orderId=o['id']))
        alerts = list(w.fixed_alerts)
        short = [[o['x'], o['y']] for o in w.active()
                 if (o['blocked'] or {}).get('code') == 'insufficient_materials']
        if short:
            alerts.append(dict(title='Missing building materials', cells=short))
        seconds = w.tick / TICKS
        return Observation(w.width, w.height, cells, entities, paused=True,
                           clock=dict(seconds=seconds, cycle=1 + int(seconds // 600)),
                           colony_resources=w.stock(), alerts=alerts)

    def submit(self, orders):
        for o in orders:
            self._world.orders[o.order_id] = dict(id=o.order_id, type=o.type, x=o.x, y=o.y,
                                                  material=o.material, state='planned', blocked=None)
        self._world.dirty = True
        return [Receipt(o.order_id, 'planned') for o in orders]

    def order_states(self):
        return {k: dict(state=o['state'], blocked=o['blocked']) for k, o in self._world.orders.items()}

    def cancel(self, order_ids):
        for key in order_ids:
            for dupe in self._world.dupes:
                if dupe['task'] == key:
                    self._world._release(dupe)
            self._world.orders[key].update(state='cancelled', blocked=None)
        self._world.dirty = True
        return [Receipt(key, 'cancelled') for key in order_ids]

    def advance(self, seconds, until):
        world, start = self._world, self._world.tick
        world.events = []

        def settled():
            active = world.active()
            return not active or (not world.dirty and all(o['blocked'] for o in active))

        reason = 'time'
        if until == 'orders_settled' and settled():
            reason = until
        while reason == 'time' and world.tick - start < min(seconds * TICKS, MAX_TICKS):
            seen = len(world.events)
            world.step()
            kinds = {e['type'] for e in world.events[seen:]}
            if until in kinds or (until == 'orders_settled' and settled()):
                reason = until
        return dict(elapsedSeconds=(world.tick - start) / TICKS, stopReason=reason, events=world.events)
