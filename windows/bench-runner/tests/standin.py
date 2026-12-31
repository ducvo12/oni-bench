"""Stands in for ONI with the bridge and the helper, or runs the agent scripts, for the rehearsed BenchRunner.

    python standin.py game|scripted.py|contestant.py <session folder> <scenario>
"""
import base64
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'agent'), str(HERE)]
import ending           # noqa: E402
role, folder, scenario = Path(sys.argv[1]).name, Path(sys.argv[2]), sys.argv[3]
RUN = json.loads((folder / 'config.json').read_text(encoding='utf-8-sig'))
MAP = '\n'.join(['x0|100', 'ground|s|Sandstone', 'thing|Printing Pod|104|107|206|209',
                 *(f'row|{y}|' + ('ssss' + ('BBBB' if y < 210 else '....') + '......' + '??????' if y > 205 else '#' * 20) for y in range(210, 204, -1))])

STOCK = [['Agriculture', None, 20680.0, 'kg'], ['Agriculture', 'Fertilizer', 0.0, 'kg'], ['Agriculture', 'Größe', 20680.0, 'kg'], ['Breathable Gas', None, .50004, 'kg'],
         ['Breathable Gas', 'Oxygen', .50004, 'kg'], ['Raw Mineral', None, 0.0, 'kg'], *(['Raw Mineral', f'Rock {n}', 0.0, 'kg'] for n in range(116))]


def menu(depth):
    """The construction menu as game/BuildReader.cs gives it: 90 plain entries and one with everything."""
    names = [('Base', f'Tile{n}') for n in range(90)] + [('Oxygen', 'Größe')]
    if not depth:
        return dict(buildings=[dict(category=c, type=t) for c, t in names])
    entry = dict(group=None, flavor='', w=1, h=2, orientations=['neutral'], placement=[], uses=None, makes=None, heat=None, overheat=None, decor=None, radius=None, ingredients=[['Metal', 200.0]], ports=[], details=[],
                 module=None)
    entries = [dict(entry, category=c, type=t, name=t, description='Holds "|" €') for c, t in names]
    entries[-1].update(uses=120.0, ports=[['power', 'input', 0, 1, None, None]], details=[['requirement', 'Water', 'Water: 1 kg/s']])
    known = dict(description=None, conductivity=4.5, heat=.386, overheat=None, decor=.1, effects=['Decor: +10%'])
    return dict(buildings=entries, materials=dict(Metal=dict(name='Metal Ore', unit='kg', choices=[['Copper Ore', 20680.0, 'kg'], ['Iron Ore', 0.0, 'kg']])),
                known={'Copper Ore': known, 'Iron Ore': known} if depth > 1 else None)


def put(name, text):
    new = folder / (name + '.tmp')
    new.write_text(text, encoding='utf-8', newline='\n')
    for _ in range(200):
        try:
            return os.replace(new, folder / name)
        except PermissionError:
            time.sleep(.005)


def take(name):
    try:
        text = (folder / name).read_text(encoding='utf-8-sig')
        (folder / name).unlink()
        return text
    except (FileNotFoundError, PermissionError):
        return ''


def panel(verb, more):
    """A storage bin, enough for the way of a call through the runner. test_configure.py has the real rules."""
    if verb == 'get_configure':
        return dict(type='Storage Bin', settings=dict(sweep_only=dict(type='boolean')))
    request = json.loads(base64.urlsafe_b64decode(more + '=' * (-len(more) % 4)))
    if 'settings' not in request:
        return dict(applied={}, pending=request) if 'action' in request else dict(applied=dict(copy_from='\x01' + request['copy_from']), pending={})
    wanted = request['settings']
    return dict(error='out_of_range', setting='capacity_kg', min=0, max=20000) if 'capacity_kg' in wanted else dict(applied=wanted, pending={})


class Research:
    """Two technologies, enough for the way of a call through the runner. test_research.py has the real rules."""
    queue = []

    def answer(self, verb, asked):
        need = dict(Farming=[], Größe=['Farming'])
        if verb == 'get_research':
            return dict(current=self.queue[0] if self.queue else None, queue=self.queue, missing='Research Station' if self.queue else None, technologies=[
                dict(name=n, category='Food', tier=t, state='locked' if r else 'open', requires=r, unlocks=['Mealwood "|" €'], points=dict(basic=[20.0, 4.5])) for t, (n, r) in enumerate(need.items(), 1)])
        name = base64.urlsafe_b64decode(asked + '=' * (-len(asked) % 4)).decode()
        if name in need:
            self.queue = [*need[name], name]
        return dict(accepted=name in need or None)


class Skills:
    """Two skills for everybody, enough for the way of a call through the runner. test_skills.py has the real rules."""
    learned = {}

    def answer(self, verb, asked, name=''):
        need = dict(Farming=[], Größe=['Farming'])
        if verb == 'get_skills':
            return dict(errors=[], duplicants=[dict(key=key, name='Größe "|" €', points=1 - len(has), morale=4, required=len(has), skills=[
                dict(skill=n, group='Food', tier=t, prerequisites=r, benefits=['+2 "|" €'], cost=t + 1, interested=False, status='mastered' if n in has else 'locked' if has or r else 'available',
                     reason=None if n in has or not has and not r else 'No points') for t, (n, r) in enumerate(need.items())]) for key in asked.split(',') for has in [self.learned.get(key, [])]])
        name = base64.urlsafe_b64decode(name + '=' * (-len(name) % 4)).decode()
        has = self.learned.setdefault(asked, [])
        why = 'invalid_skill' if name not in need else 'already_learned' if name in has else 'insufficient_points' if has else None
        if why:
            return dict(error=why, message='No points' if why == 'insufficient_points' else None)
        has.append(name)
        return dict(accepted=True, points=0)


def move(verb, x, y, keys, level=None):
    """There is one duplicant who goes anywhere, and nothing that can be brought. test_move.py has the real rules."""
    if x < 0 or int(y) < 0:
        return dict(problem='out_of_bounds')
    keys = [] if keys == 'none' else keys.split(';')
    refused = [[k, 'object_unavailable'] for k in keys if verb == 'move_debris' or k != Chores.key]
    return dict(accepted=len(keys) - len(refused), refused=refused, faults=[])


class Chores:
    """One duplicant with two categories, enough for the way of a call through the runner. test_chores.py has the real rules."""
    key, names = 'o7777', ['Größe', 'Cooking']

    def __init__(self):
        self.levels = [3, 3]

    def answer(self, verb, who, levels=''):
        errors = [k for k in who.split(',') if k not in ('all', 'none', self.key)]
        if verb == 'get_chore_priorities':
            return dict(categories=self.names, rows=[dict(key=self.key, name='Größe "|" €', levels=self.levels)] if who == 'all' or self.key in who.split(',') else [], errors=[[k, 'not_duplicant'] for k in errors])
        wanted = {base64.urlsafe_b64decode(n + '=' * (-len(n) % 4)).decode(): int(v) for n, v in (p.split('=') for p in levels.split(','))}
        there = {n.casefold(): i for i, n in enumerate(self.names)}
        if any(n.casefold() not in there for n in wanted):
            return dict(unknown=[n for n in wanted if n.casefold() not in there], categories=self.names)
        old = list(self.levels)
        if self.key in who.split(','):
            for n, v in wanted.items():
                self.levels[there[n.casefold()]] = v
        changed = sum(a != b for a, b in zip(old, self.levels))
        return dict(changed=changed, unchanged=len(wanted) - changed if self.key in who.split(',') else 0, errors=[[k, None, 'not_duplicant'] for k in errors])


class Schedules:
    """The schedules with one duplicant, enough for the way of a call through the runner. test_schedules.py has the real rules."""
    def __init__(self):
        self.last, self.all = 1, {'o0:schedule:1': dict(name='Größe "|" €', blocks='BWWWWWWWWWWWWWWWWWWDDSSS', row=0, alarms=True, members=['o7777'])}

    def answer(self, verb, what, *more):
        if verb == 'get_schedules':
            return dict(block=5, legend=[['B', 'Bathtime'], ['W', 'Work'], ['D', 'Downtime'], ['S', 'Größe']], schedules=[dict(s, key=k) for k, s in self.all.items()])
        if what == 'create':
            self.last += 1
            key = f'o0:schedule:{self.last}'
            self.all[key] = dict(self.all['o0:schedule:1'], name='New Schedule', alarms=False, members=[])
            self.edit(key, *more)
            return dict(schedule=key)
        key, *more = more
        if key not in self.all:
            return dict(error='object_unavailable')
        if what == 'edit':
            changed = self.edit(key, *more)
            return dict(changed=changed, unchanged=3 - more.count('-') - changed)
        if what == 'delete':
            if len(self.all) == 1:
                return dict(error='last_schedule')
            members = self.all.pop(key)['members']
            first = next(iter(self.all))
            self.all[first]['members'] += members
            return dict(deleted=True, to=first, members=members)
        asked, own = more[0].split(','), self.all[key]['members']
        errors, there = [[k, 'not_duplicant'] for k in asked if k not in ('none', 'o7777')], 'o7777' in own
        if 'o7777' in asked and not there:
            for s in self.all.values():
                s['members'] = []
            self.all[key]['members'] = ['o7777']
        return dict(changed=int('o7777' in asked and not there), unchanged=int('o7777' in asked and there), errors=errors)

    def edit(self, key, name, blocks, alarms):
        new = dict(self.all[key])
        if name != '-':
            new['name'] = base64.urlsafe_b64decode(name + '=' * (-len(name) % 4)).decode()
        if blocks != '-':
            new['blocks'] = blocks
        if alarms != '-':
            new['alarms'] = alarms == '1'
        changed = sum(new[k] != self.all[key][k] for k in new)
        self.all[key] = new
        return changed


class Pod:
    """One offer with a duplicant and a package, enough for the way of a call through the runner. test_printables.py has the real rules."""
    key, printed = 'o0:offer:00c0ffee:1', 0

    def __init__(self):
        self.open = True

    def answer(self, verb, asked, choice=''):
        if verb == 'get_printables':
            self.printed += scenario == 'crowd'         # somebody who was not printed
            return dict(available=True, offer=self.key, options=[
                dict(type='dupe', name='Größe "|" €', interests=['Food'], attributes=[dict(name='Athletics', value=3.0)], traits=['Mole Hands'], stress='Ugly Crier', joy=None),
                dict(type='care_package', item='Copper Ore', quantity=1000.0, unit='kg')]) if self.open else dict(available=False, next=1800.0)
        if not self.open or asked != self.key:
            return dict(error='offer_expired')
        if choice not in ('1', '2', 'reject'):
            return dict(error='invalid_choice')
        self.open = False
        self.printed += choice == '1'
        return dict(accepted=True)


def area(digs, *ends):
    """The part of the map above in the rectangle, enough for the way of a call through the runner. test_dig.py has the real rules."""
    left, bottom, right, top = map(int, ends)
    cells = [(x, y) for x in range(100, 120) for y in range(205, 211) if left <= x <= right and bottom <= y <= top]
    kinds = {c: 'undiggable' if c[1] == 205 else 'already_marked' if c in digs else 'marked' if c[0] < 104 else 'unrevealed' if c[0] > 113 else 'not_solid' for c in cells}
    digs.update(c for c, kind in kinds.items() if kind == 'marked')
    seen = {k: list(kinds.values()).count(k) for k in ('marked', 'already_marked', 'not_solid', 'undiggable', 'occupied', 'unrevealed')}
    return dict(seen, insufficient_skill=sum(kind == 'marked' and c[0] == 100 for c, kind in kinds.items()))


def blueprint(plans, verb, kind, way, priority, materials, points):
    """Two types, once per place, enough for the way of a call through the runner. test_build.py has the real rules."""
    kind, *materials = (base64.urlsafe_b64decode(n + '=' * (-len(n) % 4)).decode() for n in [kind, *(materials.split(',') if materials != '-' else [])])
    if kind not in ('Cot', 'Tile'):
        return dict(error='type', more=None)
    path = [tuple(map(int, p.split(','))) for p in points.split(';')]
    if verb == 'drag':
        new = {(x, y) for a, b in zip(path, path[1:]) for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1)} - set(plans)
        plans += new
        return dict(placed=len(new), joined_existing=0, skipped=0, materials=(materials or ['Sandstone']) if new else [], warnings=[], reason=None, code=None, covers=[])
    if path[0] in plans:
        return dict(accepted=False, reason='Must be built in unoccupied space')
    plans.append(path[0])
    return dict(accepted=True, key=f'o{7000 + len(plans)}', materials=materials or ['Sandstone'], warnings=['Colony Lacks Skill'] if priority == '!' else [], covers=[])


def wreck(marks, verb, asked, *more):
    """Two finished buildings, enough for the way of a call through the runner. test_deconstruct.py has the real rules."""
    places = {(101, 206): 'o7101', (108, 206): 'o7102'}
    if verb == 'deconstruct_ids':
        chosen = [k for k in places.values() if k in asked.split(';')]
        refused = [[k, 'object_unavailable'] for k in asked.split(';') if k not in chosen]
    else:
        left, bottom, right, top = map(int, more[:4])
        chosen, refused = [k for (x, y), k in places.items() if left <= x <= right and bottom <= y <= top], []
    fresh = set(chosen) - marks
    marks |= fresh
    return dict(marked=len(fresh), already_marked=len(chosen) - len(fresh), not_deconstructable=0, refused=refused, faults=[])


def tidy(marks, verb, asked, *more):
    """Two loose items, enough for the way of a call through the runner. test_sweep.py has the real rules."""
    seen = wreck(marks, 'deconstruct_ids' if verb == 'sweep_ids' else verb, asked, *more)
    return {k: v for k, v in seen.items() if k != 'not_deconstructable'}


def wipe(mops, *ends):
    """One pool, enough for the way of a call through the runner. test_mop.py has the real rules."""
    left, bottom, right, top = map(int, ends)
    cells = [(x, y) for x in range(100, 106) for y in (206, 207) if left <= x <= right and bottom <= y <= top]
    kinds = ['no_floor' if y == 207 else 'too_deep' if x == 105 else 'already_marked' if (x, y) in mops else 'marked' for x, y in cells]
    mops.update(c for c, kind in zip(cells, kinds) if kind == 'marked')
    return {k: kinds.count(k) for k in ('marked', 'already_marked', 'too_deep', 'no_floor')}


def rank(levels, verb, asked, *more):
    """Two settings, one of which two IDs lead to. Enough for the way of a call through the runner. test_priority.py has the real rules."""
    places = {(101, 206): 'o7101', (108, 206): 'o7102'}
    if verb == 'prioritize_ids':
        chosen = [k for k in places.values() if k in asked.split(';')]
        refused = [[k, 'object_unavailable'] for k in asked.split(';') if k not in chosen]
    else:
        left, bottom, right, top = map(int, more[:4])
        chosen, refused = [k for (x, y), k in places.items() if left <= x <= right and bottom <= y <= top], []
    fresh = [k for k in chosen if levels.get(k, '5') != more[-1]]
    levels.update(dict.fromkeys(fresh, more[-1]))
    return dict(changed=len(fresh), unchanged=len(chosen) - len(fresh), refused=refused, faults=[])


def reap(crops, verb, asked, *more):
    """Two plants, of which the first is ripe. Enough for the way of a call through the runner. test_harvest.py has the real rules."""
    places = {(101, 206): 'o7201', (108, 206): 'o7202'}
    if verb == 'harvest_ids':
        chosen = [k for k in places.values() if k in asked.split(';')]
        refused = [[k, 'object_unavailable'] for k in asked.split(';') if k not in chosen]
    else:
        left, bottom, right, top = map(int, more[:4])
        chosen, refused = [k for (x, y), k in places.items() if left <= x <= right and bottom <= y <= top], []
    changed = 0
    for k in chosen:
        old = crops.get(k, ('1', '5'))
        crops[k] = tuple(more[-2:])
        changed += crops[k] != old
    return dict(changed=changed, unchanged=len(chosen) - changed, ready_now=int('o7201' in chosen), refused=refused, faults=[])


def withdraw(digs, plans, verb, asked, *more):
    """The digs and blueprints above, enough for the way of a call through the runner. test_cancel.py has the real rules."""
    if verb == 'cancel_ids':
        places = {f'o{7001 + n}': at for n, at in enumerate(plans) if at}
        gone = dict(dig=set(), build={places[k] for k in asked.split(';') if k in places})
        refused = [[k, 'object_unavailable'] for k in asked.split(';') if k not in places]
    else:
        left, bottom, right, top = map(int, more[:4])
        gone = {a: {at for at in of if at and left <= at[0] <= right and bottom <= at[1] <= top and (more[4] == '-' or a in more[4].split(','))} for a, of in (('dig', digs), ('build', plans))}
        refused = []
    digs -= gone['dig']
    plans[:] = [None if at in gone['build'] else at for at in plans]
    return dict(cancelled={a: len(of) for a, of in gone.items() if of}, refused=refused, faults=[])


def inspection(verb, asked, *more):
    """One table, enough for the way of a call through the runner. test_inspect.py has the real rules."""
    if verb == 'inspect_cell' and asked != '1':
        return {}
    if verb == 'inspect_cell':
        tables = dict(environment=[dict(zip('xy', map(int, c.split(','))), element='Oxygen', state='gas', kg=1.8, temperature_c=20.0, germ_type=None, germ_count=0, breathability='2', light_lux=0, decor=0.0)
                                   for c in more[0].split(';')])
    elif verb == 'inspect_id':
        tables = dict(debris=[dict(id='\x01' + key, type='Größe') for key in asked.split(',')])
    else:
        tables = dict(errors=[dict(id='\x01' + key, error='not_duplicant') for key in asked.split(',')])
    return dict(tables=tables, places=[], faults=[])


def snapshot(worlds, clock, digs, plans):
    """The colony for the operator, with the orders that the agent has given in the ways above"""
    from mapworld import picture
    at = lambda c: c[1] * 340 + c[0]
    given = [dict(kind='order', key=f'dig:{x},{y}', action='dig', type='Sandstone', priority=5, symbol=None, utility=False, net=None, at=[at((x, y))], rect=[x, y, 1, 1]) for x, y in sorted(digs)]
    given += [dict(kind='order', key=f'o{7001 + n}', action='build', type='Cot', priority=5, symbol='F', utility=False, net=None, at=[at((x + i, y + j)) for i in (0, 1) for j in (0, 1)], rect=[x, y, 2, 2])
              for n, (x, y) in enumerate(plans) if (x, y)]
    return picture([(int(n), name, worlds[n]) for n, name in (('1', 'Terra'), ('2', 'Star Hopper'))], clock, given)


def checkpoint(name, clock):
    """A save that says which one it is, enough for its way through the runner. test_watcher.py has the real rules."""
    data = f'the colony at {clock:.3f} '.encode() * 1000
    (folder / name).write_bytes(data)
    return dict(bytes=len(data), uncompressed=len(data), sha256=hashlib.sha256(data).hexdigest().upper(), cycle=0, duplicants=RUN['save']['duplicants'], clock=clock, seconds=dict(serialize=0, write=0, verify=0))


class Watch:
    """One advance, enough for its way through the runner. test_advance.py has the real rules. Somebody is always idle, and in two scenarios something happens after a while."""
    def __init__(self):
        self.on = self.over = self.held = False
        self.why = []

    def arm(self, clock, seconds, asked):
        """(the outcome, the text or None)"""
        asked = json.loads(base64.urlsafe_b64decode(asked + '=' * (-len(asked) % 4)))
        orders = asked['orders'] or {}
        if orders.get('keys'):
            return 'refused', json.dumps(dict(refused=[[k, 'object_unavailable'] for k in orders['keys']]))
        self.start, self.until, self.why, self.on, self.over = clock, clock + float(seconds), [], True, False
        if 'dupe_idle' in asked['events'] or orders:
            self.why = [dict(type='dupe_idle', dupes=[Chores.key])] if 'dupe_idle' in asked['events'] else [dict(type='orders_resolved', completed=[], cancelled=[])]
            return 'over', self.wake(clock)
        return 'armed', None

    def tick(self, clock):
        """Has time to stop?"""
        if scenario in ('wakes', 'death') and clock >= self.start + 20:
            self.why = [dict(type='alert', severity='critical', title='Größe "|" €', world=1, key='o7101')] if scenario == 'wakes' else [
                dict(type='duplicant_death', key=Chores.key, name='Größe', cause='Suffocation', world=1)]
        self.over = bool(self.why) or clock >= self.until
        return self.over

    def wake(self, clock):
        ran, self.on = clock - self.start, False
        rows = [dict(cycle=1, seconds=80, event='order_completed', world=1, key='o7001:x', details=dict(action='build'), made='o7999'),
                dict(cycle=1, seconds=80, event='alert_raised', world=None, key=None, details=dict(severity='critical', title='Größe "|" €'), made=None)] if ran else []
        return json.dumps(dict(elapsed=round(ran, 3), time=dict(cycle=1, seconds=int(clock), is_night=False), interrupts=self.why, triggers=[], rows=rows, faults=[]))


class Judge:
    """The evaluation of First Night, enough for its way through the runner. Every finished cot is in one Barracks. test_first_night.py has the real rules."""
    on = False

    def begin(self, clock, seconds, people, cots):
        if scenario == 'fn_orders':
            return 'there are 2 outstanding orders'
        self.on, self.start, self.limit, self.cots = True, clock, clock + int(seconds), int(cots)
        return 'begun'

    def tick(self, g):
        """Is it over? The cots are there after a minute, or in the last moment."""
        if not self.on:
            return False
        g['clock'] = min(g['clock'], self.limit)
        if ending.there(folder):
            return True
        if g['clock'] >= (self.limit if scenario == 'fn_exact' else self.start + 60):
            g.update(cots=[*dict.fromkeys(g['cots'] + g['blueprints'])], plans=[])
        end = ('failure', 'duplicant_death', 'Größe') if scenario == 'fn_death' and g['clock'] >= self.start + 100 else ('success', 'barracks_completed', 'cots') if len(g['cots']) >= self.cots \
            else ('failure', 'simulation_deadline', None) if g['clock'] >= self.limit else None
        if end:
            ending.claim(folder, *end[:2], 'game', end[2], round(g['clock'] - self.start, 3))
        return bool(end)


def game():
    judge = Judge()
    tree, school, will, shifts, pod, watch, blueprints, wrecks, swept, mops, levels, crops = Research(), Skills(), Chores(), Schedules(), Pod(), Watch(), [], set(), set(), set(), {}, {}
    g = dict(phase='Ready', note='Ready', clock=76.1, goal=0, done=0, stock=820.0, digs=set(), plans=[], cots=[], dug=0, blueprints=blueprints)

    def report():
        running = g['phase'] == 'Running'
        line = '|'.join([g['phase'], g['note'], str(os.getpid()), 'Null', '0', f'{g["clock"]:.6f}', '0', str(RUN['save']['duplicants'] + pod.printed), '0', '0', '1', '0', '0',
                         '-' if running else 'paused', '3.0' if running else '0.000000', '0', '0', '0', 'muted', 'Standard', '0', '0', '0'])
        put('status', line)

    def state():
        def cots(at):
            return ';'.join(f'{900 + i}:Bed:{x},{y}:SandStone' for i, (x, y) in enumerate(at))
        counted = g['clock'] > 76.1 or 'evaluation' in RUN         # First Night has no warm-up
        put('host.state', f'clock={g["clock"]:.6f}\nwhy={"" if counted else "stock not counted yet"}\ndone={g["done"]}\n' + (
            f'cost=200.000000\nfree={g["stock"] - 200 * len(g["plans"]):.6f}\ntotal={g["stock"]:.6f}\nplans={cots(g["plans"])}\ncots={cots(g["cots"])}\ndigs=\n' if counted else '') + (f'advance={"over" if watch.over else "held" if watch.held else "on"}\n' if watch.on else ''))

    (folder / 'Player.log').write_text('started\n')
    put('host.id', (HERE.parent / 'game/expected.txt').read_text(encoding='utf-8-sig'))
    put('attached', str(os.getpid()))
    ends = time.monotonic() + 100
    while g['phase'] != 'Closed' and time.monotonic() < ends:
        report()
        time.sleep(.05)
        command = take('command')
        if command:
            with open(folder / 'commands.log', 'a') as f:
                f.write(command + '\n')
        if (folder / 'stop').exists():
            g.update(phase='Closed', note='Stopped by controller')
        elif g['phase'] == 'Running':
            g['clock'] += 60 if scenario == 'stretches' else 10
            if scenario == 'dialog' and g['goal'] > 100 and g['goal'] - g['clock'] < 15:
                g.update(phase='Paused', note='Stopped early')
            elif judge.tick(g):
                watch.over = True
                g.update(phase='Paused', note='Stopped early')
            elif watch.on and g['clock'] < watch.until and (folder / 'hold').exists():
                watch.held = True
                g.update(phase='Paused', note='Stopped early')
            elif g['clock'] >= g['goal'] or watch.on and watch.tick(g['clock']):
                if scenario == 'death' and watch.on and watch.why:
                    pod.printed -= 1
                note = 'Target reached' if g['clock'] >= g['goal'] else 'Stopped early'
                g.update(phase='Paused', note=note, clock=g['clock'] if watch.on and watch.why else (min(g['goal'], watch.until) if watch.on else g['goal']) + .02)
                if watch.on:
                    watch.tick(g['clock'])
                if g['clock'] > 95 and not judge.on:
                    g['stock'] += 400 * len(g['digs']) - 200 * len(g['plans'])
                    g['cots'] += g['plans']
                    g['plans'], g['digs'] = [], set()
        elif command == 'load':
            g['phase'] = 'Paused'
        elif command.startswith('advance '):
            watch.held = False
            g.update(phase='Running', note='advance', goal=g['clock'] + int(command.split()[1]))
        elif command == 'save':
            put('Bench-%s.sav' % folder.name[:10], 'saved')
            g.update(phase='Closed', note='Saved copy')
        if g['phase'] == 'Paused':
            op = folder / f'op.{g["done"] + 1}'
            if op.exists():
                parts = op.read_text(encoding='utf-8-sig').split('|')
                _, verb, x, y, *more = parts + [''] * (4 - len(parts))
                at, ok = verb in ('dig', 'build', 'map') and (int(x), int(y)), True
                outcome = 'x'
                if verb == 'evaluate':
                    outcome = judge.begin(g['clock'], x, y, *more)
                    ok = judge.on
                elif verb == 'advance':
                    outcome, text = watch.arm(g['clock'], x, y)
                    if text:
                        put('advance' + op.suffix, text)
                elif verb == 'woke':
                    put('advance.' + x, watch.wake(g['clock']))
                elif verb == 'snapshot':
                    put('world' + op.suffix, json.dumps(snapshot(worlds, g['clock'], g['digs'], [p for p in blueprints if p])))
                elif verb == 'checkpoint':
                    time.sleep(.2)
                    if scenario == 'fn_no_save' and x.endswith('-2.sav'):
                        ok, outcome = False, 'checkpoint failed'
                    else:
                        put('checkpoint' + op.suffix, json.dumps(checkpoint(x, g['clock'])))
                elif verb == 'get_map':
                    put('map' + op.suffix, json.dumps(worlds[x].answer(y, *more) if x in worlds else {}))
                elif verb == 'get_status':
                    put('colony' + op.suffix, json.dumps(colony.answer(x, y)))
                elif verb == 'get_reports':
                    put('reports' + op.suffix, json.dumps(reports.answer(x, y, *more)))
                elif verb == 'get_resources':
                    put('resources' + op.suffix, json.dumps(dict(rows=STOCK) if x in worlds else {}))
                elif verb == 'get_buildable':
                    put('buildable' + op.suffix, json.dumps(menu(int(y)) if x in worlds else {}))
                elif verb == 'get_orders':
                    put('orders' + op.suffix, json.dumps(worlds[x].orders() if x in worlds else {}))
                elif verb == 'find':
                    put('find' + op.suffix, json.dumps(worlds[x].find(y) if x in worlds else {}))
                elif verb in ('get_research', 'set_research'):
                    put('research' + op.suffix, json.dumps(tree.answer(verb, x)))
                elif verb in ('get_skills', 'learn_skill'):
                    put('skills' + op.suffix, json.dumps(school.answer(verb, x, y)))
                elif verb in ('get_chore_priorities', 'set_chore_priority'):
                    put('chores' + op.suffix, json.dumps(will.answer(verb, x, y)))
                elif verb in ('get_schedules', 'set_schedule'):
                    put('schedules' + op.suffix, json.dumps(shifts.answer(verb, *parts[2:])))
                elif verb in ('get_printables', 'choose_printable'):
                    put('printables' + op.suffix, json.dumps(pod.answer(verb, x, y)))
                elif verb == 'dig_area':
                    put('dig' + op.suffix, json.dumps(area(g['digs'], y, *more[:3]) if x in worlds else {}))
                elif verb in ('place', 'drag'):
                    put('place' + op.suffix, json.dumps(blueprint(blueprints, verb, y, *more) if x in worlds else {}))
                elif verb in ('cancel_area', 'cancel_ids'):
                    put('cancel' + op.suffix, json.dumps(withdraw(g['digs'], blueprints, verb, x, y, *more) if verb == 'cancel_ids' or x in worlds else {}))
                elif verb in ('deconstruct_area', 'deconstruct_ids'):
                    put('deconstruct' + op.suffix, json.dumps(wreck(wrecks, verb, x, y, *more) if verb == 'deconstruct_ids' or x in worlds else {}))
                elif verb in ('prioritize_area', 'prioritize_ids'):
                    put('priority' + op.suffix, json.dumps(rank(levels, verb, x, y, *more) if verb == 'prioritize_ids' or x in worlds else {}))
                elif verb in ('harvest_area', 'harvest_ids'):
                    put('harvest' + op.suffix, json.dumps(reap(crops, verb, x, y, *more) if verb == 'harvest_ids' or x in worlds else {}))
                elif verb in ('sweep_area', 'sweep_ids'):
                    put('sweep' + op.suffix, json.dumps(tidy(swept, verb, x, y, *more) if verb == 'sweep_ids' or x in worlds else {}))
                elif verb in ('move_dupes', 'move_debris'):
                    put('move' + op.suffix, json.dumps(move(verb, int(y), *more) if x in worlds else {}))
                elif verb == 'mop_area':
                    put('mop' + op.suffix, json.dumps(wipe(mops, y, *more[:3]) if x in worlds else {}))
                elif verb in ('get_configure', 'configure'):
                    put('configure' + op.suffix, json.dumps(panel(verb, y)))
                elif verb.startswith('inspect_'):
                    put('inspect' + op.suffix, json.dumps(inspection(verb, x, y, *more) if verb == 'inspect_cell' else inspection(verb, x)))
                elif verb == 'map':
                    if x == '1':
                        from mapworld import Colony, World, history, worked
                        worlds = {'1': worked()[0], '2': World(300, 0, 40, 40)}
                        colony = Colony(worlds, {'1': ('Terra', 'planetoid', 14800.0), '2': ('Star Hopper', 'rocket', 0.0)})
                        for thing in worlds['1'].objects:
                            if thing.get('type') == 'Duplicant':
                                colony.person(thing['key'], thing['name'], 1)
                        colony.alert('info', 'Research complete')
                        reports = history(36)
                        put('map.start', worlds['1'].start())
                    put('map', MAP)
                    put('scout', 'space=5\nplaces=\ndig=103,206\ncot=108,206\n')
                elif verb == 'dig':
                    ok = at not in g['digs']
                    g['digs'].add(at)
                else:
                    ok = at not in g['plans'] + g['cots'] and g['stock'] - 200 * len(g['plans']) >= 200
                    g['plans'] += [at] * ok
                g['done'] += 1
                state()
                put(op.name + '.done', f'ok={"yes" if ok else "no"}\noutcome={outcome}\ndetail=\nfault=no\nclock.before={g["clock"]:.6f}\nclock.after={g["clock"]:.6f}\n'
                    + (f'people={RUN["save"]["duplicants"] + pod.printed}\n' if verb == 'choose_printable' else ''))
            state()
    report()
    with open(folder / 'Player.log', 'a') as f:
        f.write('Game.OnApplicationQuit()\n')


def operated(moves):
    """The way of a real attempt from the dashboard, with the account that was chosen there. Only the programs and the model are made up."""
    import claude
    import codex
    import config
    import judged
    import localmodel
    run = config.of_session(folder)
    own, model = (claude, localmodel.Messages(moves)) if run['settings'].get('agent') == 'claude' else (codex, localmodel.scripted(moves))
    os.environ['FAKE_MODEL_URL'] = model.url
    try:
        return judged.trial(folder, own.command(), run)
    finally:
        (folder / 'model.json').write_text(json.dumps([r['body'] for r in model.requests]))


def play():
    """The Codex program of test_run.py, a scripted local model, and the real server."""
    from test_run import MOVES, play_real
    if 'evaluation' in RUN:
        from test_first_night import MOVES
    if os.environ.get('ONI_BENCH_DESK'):
        return operated(MOVES[scenario])
    done, model = play_real(folder, MOVES[scenario])
    (folder / 'model.json').write_text(json.dumps([r['body'] for r in model.requests]))
    if 'evaluation' in RUN:
        return done['exit']
    return 0 if done['stopped'] is None and (done['submitted'] or done['expired']) else 1


if role == 'game':
    game()
elif role == 'scripted.py':
    import scripted
    sys.stdout = open(folder / 'scripted.log', 'w', encoding='utf-8')
    sys.exit(scripted.run(folder))
else:
    sys.exit(play())
