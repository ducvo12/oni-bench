"""game/MapReader.cs, StatusReader.cs and ReportReader.cs themselves, compiled against the stand-in game classes of stub/. test_configure.py
and test_inspect.py use the same program. The game's own files are only read: the JSON library is copied.

This shows what the readers do with visible and hidden things. It does not show that the real classes behave like the stand-ins.
"""
import atexit
import base64
import functools
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_map import EVERY, rows, table
from test_run import HERE

from colony_status import SECTIONS      # noqa: E402
from daily_reports import METRICS       # noqa: E402
import map_boards       # noqa: E402

GAME = Path(os.environ.get('ONI_GAME_DIR') or r'C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded')
JSON = GAME / 'OxygenNotIncluded_Data/Managed/Newtonsoft.Json.dll'
COMPILER = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
KINDS = dict(Bad='bad', Good='info', BadMinor='minor', Neutral='info', Tutorial='info', Messages='info', DuplicantThreatening='critical', Event='info',
             MessageImportant='info', Custom='info')
VIEW = dict(x=18, y=8, w=16, h=18, anchor='bottom_left')        # fog from x = 30 on


class Reader:
    """The readers compiled with the stand-ins. A call is a new colony and the steps to do with it, and gives (exit code, lines)."""

    def __init__(self):
        self.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.folder = Path(self.room.name)
        self.keeper = None
        atexit.register(self.close)
        shutil.copy(JSON, self.folder)
        self.compile('reader.exe', f'/r:{self.folder / JSON.name}', '/r:netstandard.dll',
                     *(HERE / f'stub/{name}.cs' for name in ('Game', 'Panels', 'Inspect', 'Works', 'Stock', 'Menu', 'Orders', 'Research', 'Skills', 'Printables', 'Dig', 'Blueprint', 'Cancel', 'Deconstruct', 'Priority', 'Harvest', 'Sweep', 'Mop', 'Chores', 'Schedules', 'Move', 'Advance', 'FirstNight', 'Saves')),
                     *(HERE.parent / f'game/{name}.cs' for name in ('Identity', 'MapReader', 'StatusReader', 'InspectReader', 'OrderReader', 'FindReader', 'WorldReader', 'Checkpoint', 'ResearchReader', 'SkillReader', 'ChoreReader', 'ScheduleReader', 'PrintableReader', 'DigArea', 'BlueprintOrder', 'CancelOrders', 'DeconstructOrder', 'PriorityOrder', 'HarvestOrder', 'SweepOrder', 'MopArea', 'MoveOrder', 'ReportReader', 'ResourceReader', 'BuildReader', 'Configurator', 'Controls', 'Errands', 'Actions', 'NotifierWatch', 'AdvanceWatch', 'Endings', 'Ending', 'Evaluation')))
        self.compile('keeper.exe', HERE / 'keeper.cs')

    def compile(self, name, *given):
        made = subprocess.run([str(COMPILER), '/nologo', '/nowarn:0649,0169,0414', f'/out:{self.folder / name}', *map(str, given)], capture_output=True, text=True)
        assert made.returncode == 0, made.stdout

    def close(self):
        if self.keeper:
            self.keeper.communicate()       # it ends with its input
        self.room.cleanup()

    def alone(self, *given):
        """In a process of its own, which takes about ten times as long"""
        done = subprocess.run([str(self.folder / 'reader.exe'), *given], capture_output=True, encoding='utf-8')
        return done.returncode, done.stdout.splitlines()

    def __call__(self, *given):
        """The same in a process that stays, see keeper.cs. Nothing of an earlier call is left there."""
        if not self.keeper or self.keeper.poll() is not None:
            self.keeper = subprocess.Popen([str(self.folder / 'keeper.exe')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.keeper.stdin.write(b''.join(line + b'\n' for line in [b'%d' % len(given), *(base64.b64encode(g.encode()) for g in given)]))
        self.keeper.stdin.flush()
        text = b''
        while b'\0' not in text:
            line = self.keeper.stdout.readline()
            if not line:
                self.keeper.wait()          # and the next call starts a new one
                raise AssertionError(f'the readers ended at {given}')
            text += line
        text, code = text.split(b'\0')
        return int(code), text.decode('utf-8').splitlines()


@functools.lru_cache(None)
def build():
    """One Reader for all modules of this run"""
    return Reader()


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = build()
        cls.run_reader = staticmethod(run)
        cls.code, cls.lines = run('seen', '1,18,8,16,18')
        cls.seen = json.loads(cls.lines[1])
        body, _ = map_boards.render(VIEW, EVERY, cls.seen, {}, 0)
        cls.boards = {b['name']: b for b in body['boards']}

    def test_nothing_is_left_of_an_earlier_call(self):
        """The process that stays gives the same as one for each call, in any order, also after a failure and in another language."""
        view = '1,18,8,16,18'
        calls = [['seen', view], ['hidden', view], ['seen', 'panels', 'works', 'orders', 'mark=attack,Stone Hatch', 'get_orders|1', 'get_orders|1', view], ['seen', view, 'nonsense=1'], ['seen'],
                 ['seen', 'culture=de-DE', 'log=CaloriesCreated,14800400,Mealwood', 'reports|today|calorie_generation|'], ['seen', 'log=CaloriesCreated,14800400,Mealwood', 'reports|today|calorie_generation|'],
                 ['seen', 'discover=5@9', '0:worlds', 'person=Größe "|" €,21,20', '0:duplicants']]
        alone = [self.run_reader.alone(*c) for c in calls]
        self.assertEqual([code != 0 for code, _ in alone], [c[-1] == 'nonsense=1' for c in calls])
        for order in calls, calls[::-1], calls:
            for c in order:
                self.assertEqual(self.run_reader(*c), alone[calls.index(c)], c)

    def test_hidden_things_are_never_read(self):
        self.assertEqual((self.code, self.lines[2:]), (0, []))
        views = '1,18,8,16,18', '1,29,8,3,18', '1,-3,-3,80,60', '1,40,0,20,20'
        (one, seen), (two, hidden) = self.run_reader('seen', *views), self.run_reader('hidden', *views)
        self.assertEqual((one, two), (0, 0), hidden[5:])

        def answers(lines):
            known, last, out = {}, 0, [lines[0]]
            for view, text in zip(views, lines[1:]):
                _, x, y, w, h = map(int, view.split(','))
                body, ids = map_boards.render(dict(x=x, y=y, w=w, h=h, anchor='bottom_left'), EVERY, json.loads(text), known, last)
                known, last = ids.known, ids.last
                out.append(json.dumps(body))
            return out
        self.assertEqual(answers(seen), answers(hidden))
        self.assertEqual(set(''.join(rows(json.loads(answers(seen)[4])['boards'][0]))), {'?'})

    def test_boards_from_the_reader(self):
        b = self.boards
        for name, board in b.items():
            self.assertEqual([line[12:] for line in rows(board)], ['????'] * 18, name)
        self.assertEqual([r[1:] for r in b['structures']['buildings']['rows']], [
            ['Cool Steam Vent', 20, 23, 2, 2], ['Cool Steam Vent', 28, 23, 2, 2], ['Battery', 20, 17, 1, 2], ['Battery', 28, 17, 1, 2],
            ['Cot', 20, 11, 2, 2], ['Cot', 28, 11, 2, 2], ['Tile', 20, 10, 1, 1], ['Tile', 28, 10, 1, 1]])
        self.assertEqual([r[1:] for r in b['structures']['plants']['rows']], [
            ['Mealwood', 20, 20, 1, 2, True], ['Mealwood', 28, 20, 1, 2, True], ['Buried Muckroot', 21, 20, 1, 1, True], ['Buried Muckroot', 29, 20, 1, 1, True]])
        self.assertEqual([r[1:] for r in b['entities']['entities']['rows']], [['Stone Hatch', None, 22, 22], ['Duplicant', 'Ada', 22, 20]])
        self.assertEqual(rows(b['entities'])[25 - 22][4], 'H')
        self.assertEqual(b['debris']['debris']['rows'], [[21, 22, 'Copper Ore', 600, None, None], [29, 22, 'Copper Ore', 600, None, None]])
        orders = [(r['action'], r['target'], r['x'], r['y'], r['w'], r['h']) for r in table(b['orders'], 'orders') if r['x'] < 24]
        self.assertEqual(orders, [('sweep', 'Copper Ore', 21, 22, 1, 1), ('harvest', 'Mealwood', 20, 20, 1, 2), ('uproot', 'Buried Muckroot', 21, 20, 1, 1),
                                  ('build', 'Liquid Pump', 21, 17, 2, 2), ('deconstruct', 'Cot', 20, 11, 2, 2), ('build', 'Insulated Tile', 22, 10, 1, 1), ('dig', 'Sandstone', 22, 9, 1, 1)])
        self.assertEqual({rows(b['farming'])[25 - 20][2:4]}, {'7A'})
        self.assertEqual(rows(b['rooms'])[0][:4], '..B.')

    def test_utilities_at_the_fog(self):
        b = self.boards
        pipes = {r['x']: r['links'] for r in table(b['liquid.pipes'], 'segments')}
        self.assertEqual(pipes, {21: 'R', 29: ''}, 'the connection into the fog is absent')
        self.assertEqual([(r['x'], r['role'], r['other_x']) for r in table(b['liquid.pipes'], 'bridges')], [(20, 'input', 22), (22, 'output', 20), (28, 'input', None)])
        self.assertEqual([(r['x'], r['role']) for r in table(b['power.wires'], 'bridges')], [(20, 'link'), (22, 'link'), (28, 'link')])
        self.assertEqual([(r['x'], r['role']) for r in table(b['power.wires'], 'ports')], [(20, 'bidirectional'), (28, 'bidirectional')])
        self.assertEqual([(r['x'], r['y'], r['role']) for r in table(b['liquid.orders'], 'ports')], [(22, 18, 'output')])
        self.assertEqual([(r['x'], r['role']) for r in table(b['automation.orders'], 'ports')], [(21, 'input'), (29, 'input')])
        self.assertEqual({r['load_w'] for r in table(b['power.load'], 'circuits')}, {900})
        self.assertEqual(rows(b['power.load'])[25 - 13][2], 'S')
        for o in self.seen['objects']:
            if o['kind'] in ('building', 'order') and o['utility']:
                self.assertLessEqual(o['rect'][0] + o['rect'][2], 30, 'a clipped bridge')

    # ---- worlds. The numbers in the arguments of discover and so on are the game's own IDs, see stub/Game.cs

    def read(self, *steps):
        """The readings after the start, one for each step that is a view."""
        code, lines = self.run_reader('seen', *steps)
        self.assertEqual((code, len(lines) - 1), (0, sum('=' not in s for s in steps)), lines[-3:])
        return [json.loads(line) for line in lines[1:]]

    @staticmethod
    def strip(reading):
        """One character per cell: ~ outside, ? fog, . revealed"""
        return ''.join(c if isinstance(c, str) else '.' for c in reading['cells'])

    def test_world_numbers(self):
        at = '{},104,0,1,1'.format                  # a tile of planetoid 5
        near = '{},64,0,1,1'.format                 # a tile of planetoid 7
        one, two, none, three, again, gone, back = self.read(
            'reveal=64,0,76,21', at(2), 'discover=5@9', at(2), at(3), 'discover=7@2', near(3), 'rename=5', 'rename=7', at(2), 'leave=5', at(2), 'discover=5@20', at(2))
        self.assertEqual((one, none, gone), ({}, {}, {}), 'hidden, unused, and no longer viewable')
        self.assertEqual([self.strip(r) for r in (two, three, again, back)], ['.'] * 4)
        first, second = self.read('reveal=64,0,76,21', 'discover=5@9', 'discover=7@2', near(2), at(3))
        self.assertEqual((self.strip(first), self.strip(second)), ('.', '.'), 'both since the last reading: in the order of discovery')
        for number in 0, 2, 4, 9999:
            self.assertEqual(self.read('reveal=64,0,76,21', at(number)), [{}], 'the same answer whether it is hidden or does not exist')

    def test_rocket_interiors(self):
        """Numbered like planetoids, in the order in which they can first be viewed, and never again after the rocket is gone."""
        rocket = '{},124,0,1,1'.format
        first, second, later, gone, still = self.read(
            'reveal=64,0,76,21', 'board=3@1', 'discover=7@2', rocket(2), '3,64,0,1,1', 'discover=5@3', '4,104,0,1,1', 'scrap=3', rocket(2), '4,104,0,1,1')
        self.assertEqual([self.strip(r) for r in (first, second, later, still)], ['.'] * 4)
        self.assertEqual(gone, {})

    # ---- get_status

    def test_status_sections(self):
        got, = self.read('person=Meep,21,20', 'food=0,14800400', 'food=7,-1', 'alert=Idle,BadMinor,0', 'alert=Research complete,Messages,-', 'print=1230', '0:' + ','.join(SECTIONS))
        self.assertEqual(list(got), SECTIONS)
        self.assertEqual(got['time'], dict(cycle=1, seconds=125, is_night=False))
        self.assertEqual(got['population'], 2)
        self.assertEqual(got['worlds'], [dict(id=1, name='World 0', type='planetoid', x_min=0, x_max=63, y_min=0, y_max=59, population=2, food_kcal=14800)])
        self.assertEqual([(d['name'], d['world'], d['status'], d['stress_pct'], d['health'], d['morale']) for d in got['duplicants']],
                         [('Ada', 1, [], None, None, None), ('Meep', 1, ['Idle', 'Hungry', 'No category'], 12, 100, 7)])
        self.assertEqual([(a['severity'], a['title'], a['world']) for a in got['alerts']], [('minor', 'Idle', 1), ('info', 'Research complete', None)])
        self.assertIsNone(got['research'])
        self.assertEqual(got['schedules'], [dict(name='Default', current_block='Work'), dict(name='Night Shift', current_block='Bedtime')])
        self.assertEqual(got['printing'], dict(ready=False, remaining_seconds=1260), 'the game shows 2.1 cycles')
        for name in SECTIONS:
            one, = self.read('0:' + name)
            self.assertEqual(list(one), [name])

    def test_status_shares_ids_with_the_map(self):
        status, view = self.read('0:duplicants', '1,18,8,16,18')
        self.assertEqual([d['key'] for d in status['duplicants']], [o['key'] for o in view['objects'] if o.get('type') == 'Duplicant'])

    def test_status_worlds(self):
        steps = 'reveal=64,0,1,1', 'reveal=124,0,1,1', 'person=Kai,64,0', 'person=Lux,124,0', 'person=Hidden,104,0', 'alert=Here,Bad,0', 'alert=There,Bad,7', 'alert=Unseen,Bad,5', 'alert=All,Bad,-', 'board=3@4', 'discover=7@9'
        every, planet, rocket, unknown, hidden = self.read(*steps, '0:worlds,duplicants,alerts,population', '3:worlds,duplicants,alerts,population', '2:worlds,duplicants', '4:time', '9999:time')
        self.assertEqual([(w['id'], w['name'], w['type'], w['x_min'], w['x_max'], w['y_min'], w['y_max'], w['population']) for w in every['worlds']],
                         [(1, 'World 0', 'planetoid', 0, 63, 0, 59, 1), (2, 'World 3', 'rocket', 124, 131, 0, 20, 1), (3, 'World 7', 'planetoid', 64, 103, 0, 59, 1)])
        self.assertEqual([(d['name'], d['world']) for d in every['duplicants']], [('Ada', 1), ('Kai', 3), ('Lux', 2)], 'nobody in a hidden world')
        self.assertEqual([(a['title'], a['world']) for a in every['alerts']], [('Here', 1), ('There', 3), ('Unseen', None), ('All', None)])
        self.assertEqual(([w['id'] for w in planet['worlds']], [d['name'] for d in planet['duplicants']], [a['title'] for a in planet['alerts']]), ([3], ['Kai'], ['There', 'Unseen', 'All']))
        self.assertEqual((every['population'], planet['population']), (4, 4), 'the whole colony')
        self.assertEqual([d['name'] for d in rocket['duplicants']], ['Lux'])
        self.assertEqual((unknown, hidden), ({}, {}), 'the same answer whether it is hidden or does not exist')
        renamed, view = self.read(*steps, '0:worlds', 'rename=7', '3:worlds', '3,64,0,1,1')[1:]
        self.assertEqual((renamed['worlds'][0]['name'], self.strip(view)), ('Renamed', '.'))

    def test_status_first_use_numbers_worlds_like_the_map(self):
        one, two = self.read('discover=5@9', '0:worlds', 'discover=7@2', '0:worlds')
        self.assertEqual([(w['id'], w['name']) for w in two['worlds']], [(1, 'World 0'), (2, 'World 5'), (3, 'World 7')])
        gone, = self.read('board=3@1', 'discover=7@2', 'scrap=3', '0:worlds')
        self.assertEqual([w['id'] for w in gone['worlds']], [1, 2], 'gone before it was ever seen')

    def test_status_occurrences(self):
        def numbers(*steps):
            return [[a['occurrence'] for a in r['alerts']] for r in self.read(*steps)]
        look = '0:alerts'
        self.assertEqual(numbers('alert=A,Good,-', look, look, 'alert=A,Good,-', look), [[1], [1], [1, 2]])
        self.assertEqual(numbers('alert=A,Good,-', look, 'clear=A', look, 'again=A,0', look), [[1], [], [2]], 'the same object after it was gone')
        self.assertEqual(numbers('alert=A,Good,-', look, 'again=A,30', look), [[1], [2]], 'gone and back between two readings')
        kinds, = self.read(*(f'alert={n},{n},-' for n in KINDS), look)
        self.assertEqual({a['title']: a['severity'] for a in kinds['alerts']}, KINDS)

    def test_status_numbers_as_shown(self):
        def first(section, field, *steps):
            got, = self.read(*steps, '0:' + section)
            return got[section][0][field] if isinstance(got[section], list) else got[section][field]
        for raw, shown in ('0', 0), ('0.04', 0.04), ('0.44', 0.4), ('0.96', 1), ('12.4', 12), ('99.4', 99), ('99.7', 99), ('100', 100):
            self.assertEqual(self.read('person=Zed,22,20', f'vitals=Zed,{raw},84.4,-3', '0:duplicants')[0]['duplicants'][1]['stress_pct'], shown, raw)
            self.assertEqual(first('research', 'progress_pct', f'tech=Farming,{float(raw) / 100:.6f}'), shown, raw)
        zed = self.read('person=Zed,22,20', 'vitals=Zed,5,84.4,-3', '0:duplicants')[0]['duplicants'][1]
        self.assertEqual((zed['health'], zed['morale']), (84, -3))
        for calories, kcal in ('0', 0), ('512.7', 0.512), ('1234', 1.23), ('9996000', 9996), ('14800400', 14800):
            self.assertEqual(first('worlds', 'food_kcal', f'food=0,{calories}'), kcal, calories)
        for state, seconds in ('1500', 1500), ('1530', 1560), ('101', 120), ('100', 100), ('99.9', 99), ('0.4', 0), ('ready', None), ('off', None), ('over', None):
            self.assertEqual(self.read(f'print={state}', '0:printing')[0]['printing'], dict(ready=state == 'ready', remaining_seconds=seconds), state)
        self.assertEqual(first('research', 'current', 'tech=Farming,0.5'), 'Farming')
        for cycle, seconds, shown in (0, '599.99', (1, 599, True)), (1, '0', (2, 0, False)), (1, '600', (2, 599, True)):
            self.assertEqual(tuple(self.read(f'now={cycle},{seconds}', '0:time')[0]['time'].values()), shown)

    # ---- get_reports

    def report(self, *steps, which='today', metrics=METRICS, expand=()):
        got, = self.read(*steps, f'reports|{which}|{",".join(metrics)}|{",".join(expand)}')
        return got['reports']

    def test_reports_selection(self):
        logs = 'log=ChoreStatus,5,Dig', 'night=1', 'log=ChoreStatus,7,Dig', 'night=1', 'log=ChoreStatus,9,Dig'

        def errands(which, *steps):
            return [(r['cycle'], r['rows'][0]['added'][0]) for r in self.report(*steps, which=which, metrics=['errands'])]
        self.assertEqual([errands('today', *logs[:n]) for n in (1, 2, 5)], [[(1, '5')], [(2, '0')], [(3, '9')]], 'Today moves on at nightfall')
        self.assertEqual(errands('3,1,8', *logs), [(3, '9'), (1, '5')], 'Today by its number, a closed one, and one that does not exist')
        self.assertEqual(errands('', *logs), [])
        many = self.report('night=40', which=','.join(map(str, range(1, 42))), expand=METRICS)
        self.assertEqual([r['cycle'] for r in many], list(range(1, 42)))
        self.assertEqual({tuple(row['metric'] for row in r['rows']) for r in many}, {tuple(METRICS)})

    def test_reports_lines_and_hover_texts(self):
        logs = ('log=OxygenCreated,166.2,Oxygen Diffuser', 'log=OxygenCreated,100,Electrolyzer', 'log=OxygenCreated,-0.5,Breathing,Ada',
                'log=OxygenCreated,-60.2,Breathing,Bo', 'log=EnergyWasted,-7500,Battery', 'log=LevelUp,1,Digging')
        oxygen, power, level = self.report(*logs, metrics=['oxygen_generation', 'power_wasted', 'attribute_increases'], expand=['oxygen_generation', 'attribute_increases'])[0]['rows']
        self.assertEqual((oxygen['added'], oxygen['removed'], oxygen['net']), (['266.2', 'kg'], ['60.7', 'kg'], ['205.5', 'kg']))
        self.assertEqual(oxygen['lines'], [
            ['Ada', ['0', 'g'], ['500', 'g'], ['-500', 'g'], None], ['Bo', ['0', 'g'], ['60.2', 'kg'], ['-60.2', 'kg'], None],
            ['Oxygen Diffuser', ['166.2', 'kg'], None, None, None], ['Electrolyzer', ['100', 'kg'], None, None, None], ['Breathing', None, ['-60.7', 'kg'], None, None],
            ['Breathing', None, ['-500', 'g'], None, 'Ada'], ['Breathing', None, ['-60.2', 'kg'], None, 'Bo']])
        self.assertEqual((power['added'], power['removed'], power['net'], power['lines']), (['0.0', 'J'], ['7.5', 'kJ'], ['-7.5', 'kJ'], []), 'two units in a row, and not expanded')
        self.assertEqual((level['added'], level['lines']), (['1', None], [['Digging', ['1', None], None, None, None]]))

    def test_reports_shares_of_the_time(self):
        """Two duplicants with 300 and 60 of the 600 seconds: 30% on average in the menu, 50% and 10% below it."""
        logs = 'log=WorkTime,240,Digging,Ada', 'log=WorkTime,60,Building,Ada', 'log=WorkTime,60,Digging,Bo', 'log=IdleTime,60,Idle', 'log=IdleTime,180,Resting'
        work, idle = self.report(*logs, metrics=['work_time', 'idle_time'], expand=['work_time', 'idle_time'])[0]['rows']
        self.assertEqual((work['added'], work['removed'], work['net']), (['30', '%'], ['0', '%'], ['30', '%']))
        self.assertEqual([(source, added[0], under) for source, added, _, _, under in work['lines']], [
            ('Ada', '50', None), ('Bo', '10', None), ('Digging', '25', None), ('Building', '5', None), ('Digging', '40', 'Ada'), ('Building', '10', 'Ada'), ('Digging', '10', 'Bo')])
        self.assertEqual((idle['added'][0], [line[1][0] for line in idle['lines']]), ('20', ['30', '10']), 'without duplicants: shared by the notes, and those are whole')

    def test_reports_only_read(self):
        ask = 'reports|1,2|' + ','.join(METRICS) + '|' + ','.join(METRICS)
        before, _, after = self.read('log=StressDelta,-4.5,Sleep,Ada', 'night=1', ask, 'reports|today|errands|errands', ask)
        self.assertEqual(before, after)
        self.assertEqual({row[cell][0] for row in before['reports'][1]['rows'] for cell in ('added', 'removed', 'net')}, {'0', '0.0'}, 'zeros without a minus sign')

    def test_reports_in_another_language(self):
        """The game formats with the settings of Windows. The answer does not depend on them."""
        logs = 'log=CaloriesCreated,14800400,Mealwood', 'log=CaloriesCreated,-1234500,Eating'
        for culture in 'en-US', 'de-DE', 'fr-FR', 'sv-SE':
            row, = self.report(f'culture={culture}', *logs, metrics=['calorie_generation'])[0]['rows']
            self.assertEqual((row['added'], row['removed'], row['net']), (['14800.4', 'kcal'], ['1234.5', 'kcal'], ['13565.9', 'kcal']), culture)

    def test_only_the_chosen_world_is_read(self):
        everything = 'reveal=0,0,140,64'
        home, other = self.read(everything, 'discover=7', '1,60,29,8,2', '2,62,20,20,1')
        self.assertEqual(self.strip(home), '....~~~~' * 2)
        self.assertEqual([(o['key'], o['rect']) for o in home['objects']], [(home['objects'][0]['key'], [63, 30, 2, 2])])
        self.assertEqual(self.strip(other), '~~' + '.' * 18)
        self.assertEqual([o['rect'] for o in other['objects']], [[80, 20, 2, 2]])
        top, right = self.read(everything, 'discover=7', '2,64,58,1,6', '2,102,0,4,1')
        self.assertEqual((self.strip(top), self.strip(right)), ('~~~~..', '..~~'), 'the hidden rows and the next planetoid are outside')
        self.assertEqual(right['objects'], [])

    def test_first_view_from_revealed_cells_only(self):
        first = '2,~-1,~-1,3,3'
        for shown, middle in ('70,10,10,11', [75, 15]), ('70,10,11,10', [75, 15]), ('70,10,1,1', [70, 10]), ('64,0,40,64', [84, 30]):
            got, = self.read('discover=7', 'reveal=104,0,20,21', 'reveal=' + shown, first)     # the neighbor's cells do not count
            self.assertEqual(got['middle'], middle, shown)
            same, = self.read('discover=7', 'reveal=' + shown, f'2,{middle[0] - 1},{middle[1] - 1},3,3')
            self.assertEqual((same['cells'], same['middle']), (got['cells'], None))
        self.assertEqual(self.read('discover=7', first, '2,64,0,2,1'), [dict(unrevealed=True), dict(middle=None, cells=['?', '?'], elements={}, objects=[], faults=[])])
        self.assertEqual(self.read('reveal=64,0,40,20', first), [{}], 'not discovered: nothing about its revealed cells')


if __name__ == '__main__':
    unittest.main()
