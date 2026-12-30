"""get_map offline: the server and the boards on a made-up colony, then the whole runner with the stand-in game. ONI is not touched.

The stand-in answers as game/MapReader.cs should. test_reader.py runs that file itself against stub game classes.
"""
from decimal import Decimal
import json
from pathlib import Path
import re
import tempfile
import unicodedata
import unittest

import mapworld
from mapworld import Colony, Reports, World, area
import test_run
from test_run import HERE, config

import map_boards       # noqa: E402  from agent/, which test_run added
import map_server       # noqa: E402
import server           # noqa: E402

RESEARCH = HERE.parents[2] / 'research'
DESIGN = (RESEARCH / 'mcp-design.md').read_text(encoding='utf-8')
WORKED = json.loads(re.search(r'### Worked First Night example.*?```json\n(.*?)```', DESIGN, re.S).group(1))
# The rest of the document asks for the names of the game as the player reads them. The legends of this example still have small letters.
for i, symbol in (1, 'o'), (1, 'c'), (3, 'i'):
    legend = WORKED['boards'][i]['legend']
    legend[symbol] = dict(o='Oxygen', c='Carbon Dioxide', i='planned Insulated Tile')[symbol]
EVERY = map_boards.boards_available(True)


class Session:
    """A session folder, and servers on it whose calls the made-up colony answers."""

    def __init__(self, world, ids=None):
        self.world, self.worlds, self.asked = world, {'1': world}, []       # worlds: the ones that can be viewed, by number
        self.colony = Colony(self.worlds, {'1': ('Terra', 'planetoid', 14800.0)})
        self.reports = Reports()
        self.room = tempfile.TemporaryDirectory()
        self.folder = Path(self.room.name) / ('a' * 32)
        self.folder.mkdir()
        (self.folder / 'map.start').write_text(world.start())
        if ids:
            x, y = world.pod
            (self.folder / 'map.state').write_text(json.dumps(dict(
                world=1, views={'1': dict(x=x, y=y, w=80, h=60, anchor='center')}, ids=ids, last=max(ids.values()))))
        self.restart()

    def restart(self):
        self.server = map_server.MapServer(self.folder)
        self.server._stage = 'ready'
        self.server.mail.problem = lambda: None
        self.server.mail.ask = self.answer

    def answer(self, line):
        self.asked.append(line)
        name, number, *rest = line.split('|')
        file, source = dict(get_map=('map', self.worlds.get(number)), get_status=('colony', self.colony), get_reports=('reports', self.reports))[name]
        file += f'.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(source.answer(*[number] * (name != 'get_map'), *rest) if source else {}))
        return file

    def raw(self, name='get_map', given=None):
        return self.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=given or {})))['result']

    def __call__(self, *overlays, **given):
        result = self.raw(given=dict(given, overlays=list(overlays)) if overlays else given)
        assert not result['isError'], (result, (self.folder / 'server.jsonl').read_text()[-600:])
        self.text = result['content'][0]['text']
        body = json.loads(self.text)
        self.view = body['viewport']
        return {b['name']: b for b in body['boards']}

    def refused(self, **given):
        result = self.raw(given=given)
        assert result['isError'], result
        return json.loads(result['content'][0]['text'])

    def saved(self):
        return (self.folder / 'map.state').read_bytes()


def rows(board):
    """The grid without the ruler and the Y labels."""
    margin = re.match(r' *-?\d+ ', board['grid'][1]).end()
    return [line[margin:] for line in board['grid'][1:]]


def table(board, name):
    return [dict(zip(board[name]['fields'], row)) for row in board[name]['rows']] if name in board else []


class MapTest(unittest.TestCase):
    maxDiff = None

    def open(self, world, ids=None):
        s = Session(world, ids)
        self.addCleanup(s.room.cleanup)
        return s

    def small(self, w=6, h=4):
        """A session on an empty 6 x 4 view whose lower left corner is (10, 20)."""
        world = World()
        s = self.open(world)
        s('oxygen', x=10, y=20, w=w, h=h, anchor='bottom_left')
        return world, s

    # ---- the contract's examples

    def test_worked_example(self):
        s = self.open(*mapworld.worked())
        s(x=100, y=49, w=12, h=5, anchor='bottom_left')
        got = json.loads(s.text)
        self.assertEqual(got, WORKED)
        for board, wanted in zip(got['boards'], WORKED['boards']):
            self.assertEqual(list(board), list(wanted), 'grid, legend and tables in this order')

    def test_rulers(self):
        twenty = map_boards.ruled(['.' * 20] * 4, 100, 98)
        self.assertEqual((twenty[0], twenty[3]), ('    100       110    119', ' 99 ' + '.' * 20))
        for left, w, ruler in (100, 3, '100–102'), (100, 1, '100'), (8, 4, '8 11'), (-5, 12, '-5   0     6'), (99, 7, '99  105'), (100, 6, '100–105'):
            self.assertEqual(map_boards.ruled(['.' * w], left, 0)[0], '  ' + ruler)
        wide = map_boards.ruled(['.' * 80], 60, 0)[0]
        self.assertEqual(len(wide), 82)
        found = [(int(m.group()), 60 + m.start() - 2) for m in re.finditer(r'\d+', wide)]
        self.assertEqual([n for n, _ in found], [60, 70, 80, 90, 100, 110, 120, 130, 139])
        self.assertEqual([n for n, at in found if n != at], [139], 'only the last label ends at its column')
        self.assertEqual([line[:4] for line in map_boards.ruled(['..'] * 3, 0, 99)], ['    ', '101 ', '100 ', ' 99 '])

    def test_viewport_rules(self):
        world = World()
        world.pod = 100, 100
        s = self.open(world)

        def bounds(**given):
            grid = s('oxygen', **given)['oxygen']['grid']
            self.assertEqual(set(s.view), {'x', 'y', 'w', 'h', 'anchor'})
            left, bottom, w, h = map(int, s.asked[-1].split('|')[2:])
            self.assertEqual((int(grid[1].split()[0]), int(grid[-1].split()[0]), len(grid)), (bottom + h - 1, bottom, h + 1))
            self.assertEqual((s.view['w'], s.view['h'], len(rows(dict(grid=grid))[0])), (w, h, w))
            return left, left + w - 1, bottom, bottom + h - 1
        self.assertEqual(bounds(), (60, 139, 70, 129))
        self.assertEqual(bounds(w=20, h=20), (90, 109, 90, 109))
        self.assertEqual(bounds(), (90, 109, 90, 109))
        bounds(w=9, h=9)
        self.assertEqual(bounds(w=80, h=60), (60, 139, 70, 129))
        self.assertEqual(bounds(anchor='bottom_left'), (100, 179, 100, 159))
        self.assertEqual(bounds(), (100, 179, 100, 159))
        self.assertEqual(bounds(w=40, h=30), (100, 139, 100, 129))
        self.assertEqual(bounds(anchor='center'), (80, 119, 85, 114))
        self.assertIn('h is missing', s.refused(anchor='bottom_left', w=40)['error'])
        self.assertEqual(bounds(), (80, 119, 85, 114))
        bounds(x=150, y=100)
        self.assertEqual(s.view, dict(x=150, y=100, w=40, h=30, anchor='center'))

    def test_failures_change_nothing(self):
        s = self.open(*mapworld.worked())
        s(x=105, y=51, w=10, h=10)
        whole = s()
        saved, asked = s.saved(), len(s.asked)
        cases = [
            (dict(x=150), 'y is missing'), (dict(y=100), 'x is missing'), (dict(w=40), 'h is missing'), (dict(h=30), 'w is missing'),
            (dict(x=20, y=20, w=5), 'h is missing'), (dict(x=20, w=5, h=5), 'y is missing'), (dict(w=81, h=10), 'w must be an integer from 1 to 80'),
            (dict(w=10, h=61), 'h must be an integer from 1 to 60'), (dict(w=0, h=1), 'w must be'), (dict(x=1.5, y=2), 'x must be'), (dict(x=True, y=2), 'x must be'),
            (dict(anchor='top'), 'anchor must be'), (dict(overlays=[]), 'at least one'), (dict(overlays='oxygen'), 'must be a list'),
            (dict(x=20, y=20, overlays=['priorities', 'unknown']), "'unknown'"), (dict(overlays=['materials']), 'materials.metal'),
            (dict(overlays=['materials.all']), "'materials.all'"), (dict(overlays=['radiation']), "'radiation'"), (dict(overlays=[['x']]), 'available selector'),
            (dict(world=2, y=1), 'x is missing'),
            *((dict(world=wrong), 'world must be an integer') for wrong in (True, False, '1', 'Home', 1.0, None, [1])), (dict(include=[]), "Unknown parameter 'include'")]
        for given, why in cases:
            with self.subTest(given):
                error = s.refused(**given)
                self.assertEqual(list(error), ['error'])
                self.assertIn(why, error['error'])
                self.assertEqual(s.saved(), saved)
        self.assertEqual(len(s.asked), asked, 'an invalid request never reaches the game')
        s.server.mail.ask = lambda line: 'Error'
        self.assertEqual(s.refused(x=1, y=1), dict(error='The map is unavailable.'))
        s.restart()
        self.assertEqual(s(), whole)
        saved = s.saved()
        s.world.debris('SandStone', 105, 50, 'not a mass', type='secret')
        self.assertEqual(s.refused(x=106, y=51), dict(error='The map is unavailable.'), 'a fault inside a board')
        self.assertEqual(s.saved(), saved)

    def test_selection_order(self):
        def names(*overlays):
            return map_boards.choose(list(overlays), EVERY)
        power = ['power.wires', 'power.orders', 'power.load']
        self.assertEqual(names('defaults', 'structures', 'power', 'power.load'), [*map_boards.DEFAULTS, *power])
        self.assertEqual(names('power.load', 'power', 'power.load'), ['power.load', 'power.wires', 'power.orders'])
        self.assertEqual(names('temperature', 'power'), ['temperature', *power])
        self.assertEqual((len(EVERY), len(set(EVERY))), (41, 41))
        s = self.open(*mapworld.worked())
        self.assertEqual(list(s()), map_boards.DEFAULTS)
        got = s('structures', 'rooms', 'entities', 'structures')
        self.assertEqual(list(got), ['structures', 'rooms', 'entities'])
        self.assertEqual(list(got['structures']), ['name', 'grid', 'legend', 'buildings', 'plants'])
        self.assertEqual(list(got['rooms']), ['name', 'grid', 'legend'])

    def test_availability(self):
        """What is described, what the schema allows and what dispatch accepts are the same set."""
        for radiation in False, True:
            world = World()
            world.has_radiation = radiation
            s = self.open(world)
            tools = {t['name']: t for t in s.server.session.tools}
            self.assertEqual(list(tools), config.resolve('map-v1')['profile']['tools'])
            text, schema = tools['get_map']['description'], tools['get_map']['inputSchema']['properties']
            listed = schema['overlays']['items']['enum']
            self.assertEqual('radiation' in listed, radiation)
            self.assertEqual(schema['world']['type'], 'integer')
            self.assertIn('`world`', text)
            for absent in '`inspect`', *['radiation'] * (not radiation):
                self.assertNotIn(absent, text)
            for quoted in re.findall(r'"([a-z_]+(?:\.[a-z_]+)?)"', text):
                self.assertIn(quoted, [*listed, 'x', 'y', 'w', 'h', 'anchor', 'center', 'bottom_left'])
            for name in listed:
                s(name, w=3, h=2)
        fewer = [b for b in EVERY if not b.startswith('power')]
        self.assertNotIn('power', map_boards.selectors(fewer))
        self.assertNotIn('power', map_server.describe(fewer).lower())
        for overlays in ['power.load'], ['priorities', 'power']:
            self.assertRaises(map_boards.Refused, map_boards.choose, overlays, fewer)
        self.assertEqual(map_boards.choose(['priorities'], fewer), ['priorities.buildings', 'priorities.orders'])

    def test_every_board_at_full_size(self):
        world, _ = mapworld.worked()
        world.has_radiation = True
        s = self.open(world)
        got = s(*EVERY)
        self.assertEqual(list(got), EVERY)

        def fog(board):
            return [[c == '?' for c in line] for line in rows(board)]
        for name, board in got.items():
            grid = rows(board)
            self.assertEqual((len(grid), {len(line) for line in grid}), (60, {80}), name)
            self.assertEqual(board['grid'][0], got['structures']['grid'][0])
            self.assertEqual(fog(board), fog(got['structures']), name)
            self.assertEqual(set(''.join(grid)), set(board['legend']), name)
            for key in set(board) - {'name', 'grid', 'legend'}:
                self.assertEqual({len(r) for r in board[key]['rows']}, {len(board[key]['fields'])}, (name, key))
        for name in EVERY:
            self.assertEqual(s(name)[name], got[name], 'alone or together, now or later: the same board')

    def test_world_edges(self):
        s = self.open(World(10, 20, 100, 50))
        s.world.fog = s.world.inside
        for board in s(x=8, y=20, w=4, h=2, anchor='bottom_left').values():
            self.assertEqual((rows(board), board['legend']), (['~~??'] * 2, {'~': 'outside the world', '?': 'fog'}))
        for overlays, given in ((), dict(x=110, y=20)), ((), {}), (['temperature'], {}):
            for board in s(*overlays, **given).values():
                self.assertEqual((rows(board), board['legend']), (['~~~~'] * 2, {'~': 'outside the world'}))
            self.assertEqual(s.view, dict(x=110, y=20, w=4, h=2, anchor='bottom_left'))

    # ---- worlds

    def two(self):
        """Home and a second planetoid whose revealed cells are x = 320-359 and y = 90-110."""
        s = self.open(*mapworld.worked())
        other = s.worlds['2'] = World(300, 0, 200, 180)
        other.fog = other.inside - set(area(320, 90, 40, 21))
        return s, other

    def test_first_view(self):
        s, other = self.two()
        first = s()
        self.assertEqual((s.view, s.asked), (dict(x=106, y=51, w=80, h=60, anchor='center'), ['get_map|1|66|21|80|60']))
        got = s(world=2)
        self.assertEqual((list(json.loads(s.text)), s.view), (['viewport', 'boards'], dict(x=340, y=100, w=80, h=60, anchor='center')))
        self.assertEqual(got['structures']['grid'][0].split()[0], '300')
        self.assertEqual((len(rows(got['structures'])), rows(got['structures'])[29]), (60, '?' * 20 + '.' * 40 + '?' * 20))
        self.assertEqual((s(), s.view['x']), (got, 340), 'the current world is now 2')
        self.assertEqual(s(world=1), first)

    def test_middle_of_the_revealed_cells(self):
        """The whole numbers of the contract's example, and a half on either axis goes up."""
        for x, y, w, h, middle in (20, 90, 40, 21, (40, 100)), (20, 90, 41, 20, (40, 100)), (7, 5, 1, 1, (7, 5)), (7, 5, 2, 2, (8, 6)):
            s = self.open(World())
            s.worlds['2'] = World()
            s.worlds['2'].fog = s.worlds['2'].inside - {(x, y), (x + w - 1, y + h - 1)}
            s(world=2)
            self.assertEqual((s.view['x'], s.view['y']), middle)

    def test_overrides_on_a_first_view(self):
        for given, view, asked in (
                (dict(w=10, h=10), (340, 100, 10, 10, 'center'), '~-5|~-5|10|10'), (dict(anchor='bottom_left'), (340, 100, 80, 60, 'bottom_left'), '~0|~0|80|60'),
                (dict(x=305, y=7), (305, 7, 80, 60, 'center'), '265|-23|80|60'), (dict(x=305, y=7, w=4, h=2, anchor='bottom_left'), (305, 7, 4, 2, 'bottom_left'), '305|7|4|2')):
            with self.subTest(given):
                s, _ = self.two()
                s(world=2, **given)
                self.assertEqual((s.view, s.asked), (dict(zip(('x', 'y', 'w', 'h', 'anchor'), view)), ['get_map|2|' + asked]))

    def test_switching_worlds(self):
        s, other = self.two()
        one, two = dict(x=100, y=49, w=10, h=10, anchor='bottom_left'), dict(x=330, y=95, w=30, h=20, anchor='center')
        s(**one)
        s('oxygen', world=2, **two)
        for given, view in ((), two), (dict(world=1), one), ((), one), (dict(world=2), two), (dict(world=1), one):
            s('temperature', 'liquid', **dict(given))
            self.assertEqual(s.view, view)
            s.restart()                     # Codex can start the server again in the middle of a run
        s('oxygen', world=2, anchor='bottom_left')
        self.assertEqual(s.view, dict(two, anchor='bottom_left'), 'the saved coordinates as a corner')
        s(world=1)
        self.assertEqual(s.view, one)
        other.fog = set()
        s(world=2)
        self.assertEqual(s.view, dict(two, anchor='bottom_left'))

    def test_a_saved_view_is_never_centered_again(self):
        s, other = self.two()
        s(world=2)
        s(world=1)
        s.restart()
        other.fog = set()
        got = s('oxygen', world=2)
        self.assertEqual((s.view['x'], s.view['y']), (340, 100))
        self.assertNotIn('?', got['oxygen']['legend'])

    def test_unavailable_worlds(self):
        """Hidden and unknown planetoids give the same bytes, before and after either view, and change nothing."""
        s, other = self.two()
        s(world=2, w=12, h=6)
        s('oxygen', world=1, x=100, y=49, w=10, h=10, anchor='bottom_left')
        saved, errors = s.saved(), set()
        for world in 3, 4, 9999, 10000, 10 ** 30, 0, -1:
            for given in {}, dict(x=1000, y=1000), dict(x=1, y=1, w=5, h=5, anchor='center', overlays=['oxygen']):
                errors.add(json.dumps(s.raw(given=dict(given, world=world))))
                self.assertEqual(s.saved(), saved)
        self.assertEqual(errors, {json.dumps(dict(content=[dict(type='text', text='{"error": "World unavailable"}')], isError=True))})
        for given in dict(world=2, w=81, h=5), dict(world=2, overlays=['nothing']), dict(world=2, x=1):
            s.refused(**given)
            self.assertEqual(s.saved(), saved)
        s.server.mail.ask = lambda line: 'Error'
        self.assertEqual(s.refused(world=2), dict(error='The map is unavailable.'))
        s.restart()
        s('light')
        self.assertEqual(s.view, dict(x=100, y=49, w=10, h=10, anchor='bottom_left'))
        s(world=2)
        self.assertEqual(s.view, dict(x=340, y=100, w=12, h=6, anchor='center'))
        del s.worlds['2']
        saved = s.saved()
        self.assertEqual((s.refused(), s.refused(world=2)), (dict(error='World unavailable'),) * 2, 'it was the current one')
        self.assertEqual(s.saved(), saved)

    def test_a_world_with_nothing_revealed(self):
        s, other = self.two()
        other.fog = other.inside
        s(w=5, h=5)
        saved = s.saved()
        for given in {}, dict(w=4, h=4), dict(anchor='bottom_left'):
            self.assertIn('Supply x and y', s.refused(world=2, **given)['error'])
            self.assertEqual(s.saved(), saved)
        self.assertEqual(rows(s('oxygen', world=2, x=299, y=0, w=3, h=1, anchor='bottom_left')['oxygen']), ['~??'])

    def test_ids_across_worlds(self):
        """Object IDs are counted over all worlds and have nothing to do with world numbers."""
        s = self.open(World())
        other = s.worlds['2'] = World(300, 0, 60, 60)
        s.world.entity('Hatch', None, 128, 192)
        other.entity('Pacu', None, 330, 30)['key'] = 'p1'
        self.assertEqual([r['id'] for n in (1, 2, 1, 2) for r in table(s('entities', world=n)['entities'], 'entities')], [1, 2, 1, 2])

    # ---- fog, footprints and IDs

    def test_hidden_things_change_nothing(self):
        """Two colonies that look the same to the player give the same bytes on every board, whatever is behind the fog."""
        wire = dict(state='A', used=60, needed=120, safe=1000, generated=60, potential=600, joules=0)

        def session(hidden):
            world, _ = mapworld.worked()
            world.has_radiation = True
            world.fog |= set(area(112, 40, 30, 30))
            for x in 110, 111:
                world.segment('power', 'Wire', 'Wire', x, 51, 3, reading=wire)
            if hidden:              # First in the list, so a leaking ID or order would show.
                seen, world.objects = world.objects, []
                germ = dict(symbol='X', name='Secret', count=9)
                secret = world.building('Secret', 'X', area(113, 50, 2, 2), element='Halfway', priority=9, germ=germ, solid=True)
                world.port(secret, 'power', 'output', 113, 50)
                world.plant('Secret', 'Secret', [(112, 52)])
                world.entity('Secret', 'Secret', 112, 50)
                world.order('dig', 'Secret', [(112, 51)])
                world.debris('Mystery', 112, 50, 9.0)
                world.bridge('liquid', 'Secret', (112, 50), (114, 50), 0)
                world.segment('power', 'Wire', 'Secret', 112, 51, 3, reading=wire)
                world.objects += seen
                world.set(area(112, 50, 9, 9), element='Mystery', temperature=900.0, room='Kitchen', light=7, decor=50.0, radiation=99.0, germ=germ)
            return self.open(world)
        one, two = session(False), session(True)
        for given in dict(x=100, y=49, w=12, h=5, anchor='bottom_left'), dict(x=100, y=45, w=30, h=12), dict(x=106, y=51, w=80, h=60, anchor='center'):
            for overlays in (), EVERY:
                one(*overlays, **given)
                two(*overlays, **given)
                self.assertEqual(one.text, two.text)
        self.assertNotIn('Secret', two.text)

    def test_footprints(self):
        for board, name, letter in ('structures', 'buildings', 'F'), ('orders', 'orders', 'f'):
            world, s = self.small()
            if board == 'structures':
                world.building('Cot', 'F', area(12, 21, 2, 2))
            else:
                world.order('build', 'Cot', area(12, 21, 2, 2), symbol='F')
            self.assertEqual(rows(s(board)[board]), ['......', f'..{letter * 2}..', f'..{letter * 2}..', '......'])
            world.fog = {(12, 21), (13, 21), (12, 22)}
            got = s(board)[board]
            self.assertEqual(rows(got), ['......', f'..?{letter}..', '..??..', '......'])
            row = table(got, name)[0]
            self.assertEqual((row['x'], row['y'], row['w'], row['h']), (12, 21, 2, 2))
            self.assertEqual(table(s(board, x=13, y=22, w=2, h=2)[board], name), [row], 'only the corner in view')
            self.assertNotIn(name, s(board, x=14, y=22)[board])
            world.fog |= {(13, 22)}
            self.assertNotIn(name, s(board, x=10, y=20, w=6, h=4)[board])
            world.fog = set()
            self.assertEqual(table(s(board)[board], name), [row], 'the same ID again')

    def test_plant_tip(self):
        world, s = self.small()
        world.plant('Mealwood', 'BasicSingleHarvestPlant', area(100, 50, 1, 3))
        got = s('structures', 'farming', x=99, y=52, w=3, h=3)
        self.assertEqual(rows(got['structures']), ['...', '...', '.m.'])
        self.assertEqual(got['structures']['plants']['rows'], [[1, 'Mealwood', 100, 50, 1, 3, True]])
        self.assertEqual(rows(got['farming']), ['...', '...', '.5.'])
        self.assertNotIn('plants', s('structures', x=99, y=53)['structures'])
        world.fog = {(100, 52)}
        self.assertNotIn('plants', s('structures', x=99, y=52)['structures'])

    def test_edge_of_a_wide_view(self):
        world, s = self.small()
        world.building('Cot', 'F', area(139, 50, 2, 2))
        for x, cells, records in (60, 2, [[1, 'Cot', 139, 50, 2, 2]]), (140, 2, [[1, 'Cot', 139, 50, 2, 2]]), (141, 0, None):
            board = s('structures', x=x, y=20, w=80, h=60)['structures']
            self.assertEqual([len(line) for line in rows(board)], [80] * 60)
            self.assertEqual((''.join(rows(board)).count('F'), board.get('buildings', {}).get('rows')), (cells, records))

    def test_ids(self):
        world, s = self.small()
        world.entity('Hatch', None, 90, 90)
        first, ada = world.entity('Hatch', None, 12, 21), world.entity('Duplicant', 'Ada', 14, 20)

        def ids(name='entities', **given):
            return [r['id'] for r in table(s(name, **given)[name], name)]
        self.assertEqual(ids(), [1, 2])
        self.assertEqual(ids(x=90, y=90), [3])
        s.restart()                         # Codex can start the server again in the middle of a run
        self.assertEqual(ids(x=10, y=20), [1, 2])
        ada['cells'] = [(10, 23)]
        self.assertEqual(ids(), [2, 1], 'it moved to the top row')
        world.objects.remove(first)
        world.entity('Hatch', None, 12, 21)
        self.assertEqual(ids(), [2, 4], 'never the ID of a gone one')
        for again, number in ('o9:s1', 5), ('o9:s1', 5), ('o9:s2', 6):
            world.order('sweep', 'Sand', [(11, 21)], key=again)
            self.assertEqual(ids('orders'), [number])
            world.objects.pop()
        world.order('dig', 'Sand', [(12, 21)])
        s('structures', 'entities')
        self.assertEqual(json.loads(s.saved())['last'], 6, 'records of boards nobody asked for take no ID')

    def test_record_order(self):
        world = World()
        for number, x, y in (12, 8, 10), (3, 8, 10), (25, 5, 10), (1, 4, 9):
            world.entity('Hatch', None, x, y)
            world.objects[-1]['key'] = f'e{number}'
        cot = world.building('Cot', 'F', area(7, 9, 2, 2))
        world.building('Tile', 'T', [(9, 10)])
        world.fog = {(7, 10), (7, 9)}
        s = self.open(world, {'e12': 12, 'e3': 3, 'e25': 25, 'e1': 1, cot['key']: 40})
        got = s('entities', 'structures', x=4, y=9, w=6, h=2, anchor='bottom_left')
        self.assertEqual([r['id'] for r in table(got['entities'], 'entities')], [25, 3, 12, 1])
        self.assertEqual([r[:4] for r in got['structures']['buildings']['rows']], [[40, 'Cot', 7, 9], [41, 'Tile', 9, 10]])

    # ---- the boards

    def test_entities_that_share_a_letter(self):
        world, s = self.small()
        world.entity('Hatch', None, 10, 20)
        self.assertEqual(s('entities')['entities']['legend']['H'], 'Hatch')
        world.entity('Stone Hatch', None, 11, 20)['initial'] = 'H'
        world.entity('Duplicant', 'Ada', 12, 20)
        self.assertEqual(s('entities')['entities']['legend'], {'.': 'empty', 'H': 'critter', 'D': 'duplicant'})
        world.entity('Drecko', None, 13, 20)
        got = s('entities')['entities']
        self.assertEqual((rows(got)[3], got['legend']['D']), ('HHDD..', 'duplicant or critter'))
        self.assertEqual([r['type'] for r in table(got, 'entities')], ['Hatch', 'Stone Hatch', 'Duplicant', 'Drecko'])
        world.entity('Pacu', None, 13, 20)
        got = s('entities')['entities']
        self.assertEqual((rows(got)[3], got['legend']), ('HHD*..', {'.': 'empty', 'H': 'critter', 'D': 'duplicant', '*': 'multiple entities'}))

    def test_debris_totals(self):
        world, s = self.small()
        world.debris('SandStone', 10, 20, 9000.25)
        world.debris('SandStone', 10, 20, 1000.0)
        for n in 5, 7:
            world.debris('Creature', 11, 20, float(n), 'S', 'Mealwood Seed', 'BasicSingleHarvestPlantSeed', count=n)
        world.debris('Creature', 12, 20, 1.5, 'F', 'Meal Lice', 'BasicPlantFood', kcal=900.0)
        world.debris('Water', 13, 20, 0.2504, 'B', 'Water', 'Water/Water')
        world.debris('SandStone', 14, 20, 1.0)
        world.debris('Granite', 14, 20, 1.0)
        got = s('debris')['debris']
        self.assertEqual(rows(got)[3], '2SFB*.')
        self.assertEqual(got['debris']['rows'], [
            [10, 20, 'Sandstone', 10000, None, None], [11, 20, 'Mealwood Seed', 12, 12, None], [12, 20, 'Meal Lice', 1.5, None, 900],
            [13, 20, 'Water', 0.2504, None, None], [14, 20, 'Granite', 1, None, None], [14, 20, 'Sandstone', 1, None, None]])

    def test_numbers_as_shown(self):
        for kg, shown in (('0.25', 0.25), ('0.25004', 0.25), ('12345', 12300), ('4999.96', 5000), ('400.04', 400), ('0.0012345', 0.0012345), ('0.0000012', 0.0000012), ('0', 0)):
            self.assertEqual(map_boards.shown_mass(Decimal(kg)), shown, kg)
        self.assertEqual([map_boards.shown_watts(w) for w in (0, 60.005, 999.999, 1234.0)], [0, 60.01, 1000, 1230])
        self.assertEqual([map_boards.shown_kilojoules(j) for j in (0, 950.04, 12345.0, 2345678.0)], [0, 0.95, 12.3, 2300])
        self.assertEqual([map_boards.shown_kcal(Decimal(k)) for k in ('1234.5', '9.876', '0.0004')], [1235, 9.88, 0.0004])

    def test_one_reading_per_cell(self):
        world = World()
        world.has_radiation = True
        s = self.open(world)
        for board, field, values, want in (
                ('temperature', 'temperature', [-100.1, -100, -20.06, -20, 0, 10, 19.96, 30, 40, 75, 100, 200, 500, 1000], '01123455789ABC'.replace('55', '56')),
                ('light', 'light', [0, 1, 99, 100, 500, 1000, 2000, 5000, 10000, 20000, 50000, 99999, 100000], '011234567899A'),
                ('decor', 'decor', [0.4, 1.0, -1.0, 29.6, 60.0, 90.0, 120.0, -30.0, -120.0], '0AaBCDEbe'),
                ('radiation', 'radiation', [0, 0.004, 0.2, 24.4, 24.6, 50, 100, 200, 500, 1000, 2000, 5000, 10000], '001123456789A'),
                ('oxygen', 'air', list('3210.'), '3210.'),
                ('rooms', 'room', ['Barracks', 'Private Bedroom', 'Neutral', None, 'MachineShop', 'Farm', 'NewRoom'], 'BP..TF@')):
            with self.subTest(board):
                for n, value in enumerate(values):
                    world.set([(10 + n, 20)], **{field: value})
                got = s(board, x=10, y=20, w=len(values), h=1, anchor='bottom_left')[board]
                self.assertEqual(rows(got), [want])
                self.assertEqual(set(got['legend']), set(want))
        world.set([(10, 20)], element='Vacuum')
        self.assertEqual(rows(s('temperature')['temperature'])[0][0], '.')

    def test_structures(self):
        world, s = self.small()
        for n, e in enumerate(['Cuprite', 'SandStone', 'Halfway', 'Glass', 'Unobtanium', 'Sulfur']):
            world.set([(10 + n, 20)], element=e)
        world.building('Drywall', 'U', [(10, 21), (11, 21)], backwall=True)
        world.plant('Mealwood', 'BasicSingleHarvestPlant', [(11, 21)])
        world.plant('Newcomer', 'NewPlant', [(12, 21)])
        world.segment('liquid', 'LiquidConduit', 'Liquid Pipe', 13, 21, 0)
        got = s('structures')['structures']
        self.assertEqual(rows(got)[2:], ['Um@...', '122998'])
        self.assertEqual([r['type'] for r in table(got, 'buildings')], ['Drywall'], 'pipes have their own boards')

    def test_fluids(self):
        world, s = self.small()
        for n, e in enumerate(['CopperGas', 'Milk', 'MoltenCopper', 'Vacuum', 'SandStone', 'DirtyWater']):
            world.set([(10 + n, 20)], element=e)
        got = s('fluids')['fluids']
        self.assertEqual(rows(got)[3], 'mXR_.P')
        self.assertEqual(got['fluids']['rows'], [[10, 20, 'Copper Gas'], [11, 20, 'Brackene'], [12, 20, 'Molten Copper']])

    def test_materials(self):
        world, s = self.small()
        world.building('Generator', 'P', [(10, 20)], element='Cuprite')
        world.debris('Cuprite', 10, 20, 5.0)
        world.set([(11, 20), (14, 20)], element='Mystery')
        world.set([(12, 20)], element='CopperGas')
        world.set([(13, 20)], element='SandStone')
        world.building('Tile', 'T', [(13, 20)], element='SandStone', solid=True)
        world.debris('Cuprite', 14, 20, 5.0)
        letters = map_boards.MATERIALS
        metal, mineral, gas = s('materials.metal', 'materials.mineral', 'materials.gas').values()
        self.assertEqual(rows(metal)[3], '*@1.*.')
        self.assertEqual(metal['materials']['rows'], [
            [10, 20, 'building', 'Copper Ore'], [10, 20, 'debris', 'Copper Ore'], [11, 20, 'terrain', 'Mystery Ore'], [14, 20, 'terrain', 'Mystery Ore'], [14, 20, 'debris', 'Copper Ore']], 'names, as get_resources and find have them')
        self.assertNotIn('Cuprite', json.dumps(metal))
        self.assertEqual(rows(mineral)[3], f'.@.{letters["mineral"]["SandStone"]}@.', 'a tile and its solid cell are one source')
        self.assertEqual(rows(gas)[3][2], letters['gas']['CopperGas'])
        self.assertEqual(metal['legend']['1'], 'Copper Gas')
        world.fog = {(11, 20), (14, 20)}
        text = json.dumps(s('materials.metal'))
        self.assertNotIn('@', text)
        self.assertNotIn('Mystery', text)

    def test_germs(self):
        world, s = self.small()
        slime = dict(symbol='S', name='Slimelung', count=12345)
        world.set([(10, 20), (11, 20)], germ=slime)
        world.building('Outhouse', 'W', [(11, 20)], germ=dict(symbol='F', name='Food Poisoning', count=999))
        world.set([(12, 20)], germ=dict(symbol='X', name='New Germs', count=10 ** 10))
        for count in 600, 400:
            world.debris('SandStone', 13, 20, 1.0, germ=dict(slime, count=count))
        types, density = s('germs').values()
        self.assertEqual((rows(types)[3], rows(density)[3]), ('S*XS..', '5*94..'))
        self.assertEqual(types['germs']['rows'], [
            [11, 20, 'gas', None, 'Slimelung', 12345], [11, 20, 'building', 1, 'Food Poisoning', 999], [12, 20, 'gas', None, 'New Germs', 10 ** 10]])
        self.assertEqual(density['germs']['rows'], types['germs']['rows'][:2])

    def test_priorities(self):
        world, s = self.small()
        world.order('build', 'Tile', [(10, 20)], 5, 'T')
        world.segment('liquid', 'LiquidConduit', 'Liquid Pipe', 10, 20, 0, planned=True, priority=7)
        world.segment('power', 'Wire', 'Wire', 10, 20, 0, planned=True, priority=9)
        world.order('dig', 'Sandstone', [(11, 20)], '!')
        world.building('Cot', 'F', [(12, 20)], priority=3)
        got = s('priorities.orders')['priorities.orders']
        self.assertEqual(rows(got)[3], '*!....')
        self.assertEqual([(r['target'], r['priority']) for r in table(got, 'orders')], [('Tile', 5), ('Liquid Pipe', 7), ('Wire', 9)])
        self.assertEqual(rows(s('orders')['orders'])[3], 'tX....')
        self.assertEqual(rows(s('priorities.buildings')['priorities.buildings'])[3], '..3...')

    def test_lines(self):
        """Corners, crossings and ends, bridges with one or both ends in view, ports with and without a line."""
        world, s = self.small()
        water = dict(element='Water')
        world.segment('liquid', 'LiquidConduit', 'Liquid Pipe', 10, 21, 2, reading=water)
        world.segment('liquid', 'LiquidConduit', 'Liquid Pipe', 11, 21, 11, reading=water)
        world.segment('liquid', 'InsulatedLiquidConduit', 'Insulated Liquid Pipe', 12, 21, 1)
        world.segment('liquid', 'LiquidConduit', 'Liquid Pipe', 11, 20, 4, reading=dict(element='Milk'))
        world.segment('liquid', 'LiquidConduitRadiant', 'Radiant Liquid Pipe', 14, 21, 0)
        pump = world.building('Liquid Pump', 'W', area(14, 20, 2, 2))
        world.port(pump, 'liquid', 'output', 14, 21)
        world.port(pump, 'liquid', 'input', 15, 20)
        world.port(pump, 'power', 'input', 14, 20)
        world.bridge('liquid', 'Liquid Bridge', (12, 23), (14, 23), 0)
        got = s('liquid')
        pipes = got['liquid.pipes']
        self.assertEqual(rows(pipes), ['..▷.▶.', '......', '╶┬╸.●.', '.╵...○'])
        self.assertEqual((pipes['legend']['┬'], pipes['legend']['╸']), ('Liquid Pipe', 'Insulated Liquid Pipe'))
        self.assertEqual([(r['x'], r['links']) for r in table(pipes, 'segments')], [(10, 'R'), (11, 'LRD'), (12, 'L'), (14, ''), (11, 'U')])
        self.assertEqual([(r['role'], r['other_x']) for r in table(pipes, 'bridges')], [('input', 14), ('output', 12)])
        self.assertEqual([(r['role'], r['segment'] is None) for r in table(pipes, 'ports')], [('output', False), ('input', True)])
        self.assertEqual(rows(got['liquid.contents'])[2:], ['WW_._.', '.X....'])
        self.assertEqual(got['liquid.contents']['fluids']['rows'], [[11, 20, 'Brackene']])
        half = s('liquid.pipes', w=4, h=4)['liquid.pipes']
        self.assertEqual((rows(half)[0], [r['other_x'] for r in table(half, 'bridges')]), ('..▷.', [None]), 'the end out of view stays unknown')
        self.assertEqual(rows(s('liquid.pipes', w=2, h=4)['liquid.pipes'])[2], '╶┐', 'a line ends where the view ends')

    def test_utility_orders(self):
        world, s = self.small()
        world.segment('power', 'Wire', 'Wire', 10, 20, 2, planned=True)
        world.segment('power', 'WireRefined', 'Conductive Wire', 11, 20, 1, planned=True)
        old = world.segment('power', 'Wire', 'Wire', 11, 20, 0)
        world.order('deconstruct', 'Wire', [(11, 20)], utility=True, net='power', key=old['key'] + ':d1')
        lamp = world.order('build', 'Lamp', [(13, 20)], symbol='F')
        world.port(lamp, 'power', 'input', 13, 20, planned=True)
        world.port(lamp, 'power', 'input', 10, 20, planned=True)
        got = s('power.orders', 'power.wires')
        board = got['power.orders']
        self.assertEqual(rows(board)[3], '○*.○..')
        self.assertEqual([r['action'] for r in table(board, 'orders')], ['build', 'build', 'deconstruct'])
        ids = {r['x']: r['id'] for r in table(board, 'segments')}
        self.assertEqual([r['segment'] for r in table(board, 'ports')], [ids[10], None])
        self.assertEqual({r['id'] for r in table(board, 'orders') if r['action'] == 'build'}, set(ids.values()), 'a planned line has the ID of its order')
        self.assertEqual(rows(got['power.wires'])[3], '.•....')
        self.assertNotIn('Wire', json.dumps(s('orders')))

    def test_orders_on_what_is_there(self):
        world, s = self.small()
        for x, action in enumerate(('wrangle', 'attack', 'disinfect', 'empty_pipe', 'configure'), 10):
            world.order(action, 'Thing', [(x, 20)])
        world.order('configure', 'Wide', area(13, 21, 2, 1), None)
        world.order('configure', 'Wide', area(14, 21, 2, 1), None)
        board = s('orders')['orders']
        self.assertEqual((rows(board)[2:4]), ['...C*C', 'WAIEC.'])
        self.assertEqual(board['legend'], {'.': 'no order', 'W': 'wrangle', 'A': 'attack', 'I': 'disinfect', 'E': 'empty pipe', 'C': 'configure', '*': 'multiple orders'})
        self.assertEqual([r['action'] for r in table(board, 'orders')], ['configure'] * 2 + ['wrangle', 'attack', 'disinfect', 'empty_pipe', 'configure'])
        # On a line they are on the board of its orders
        for x, action in (10, 'empty_pipe'), (11, 'disinfect'), (12, 'configure'), (13, 'empty_pipe'), (13, 'disinfect'):
            world.order(action, 'Gas Pipe', [(x, 22)], utility=True, net='gas')
        got = s('gas.orders', 'orders', 'priorities.orders')
        self.assertEqual((rows(got['gas.orders'])[1], rows(got['orders'])[1]), ('EIC*..', '......'))
        self.assertEqual(got['gas.orders']['legend'], {'.': 'none', 'E': 'empty pipe', 'I': 'disinfect', 'C': 'configure', '*': 'multiple, see the tables'})
        self.assertEqual(rows(got['priorities.orders'])[1], '555*..')

    def test_power_load(self):
        world, s = self.small()
        reading = dict(state='A', used=1200.4, needed=2400, safe=1000, generated=1200, potential=1600, joules=12345.0)
        for x, links in (10, 2), (11, 3), (12, 3), (13, 3), (14, 1):
            world.segment('power', 'Wire', 'Wire', x, 20, links, reading=reading)
        world.segment('power', 'Wire', 'Wire', 10, 22, 0, reading=dict(reading, state='X'))
        world.segment('power', 'Wire', 'Wire', 12, 22, 0, reading=dict(reading, state='S'))
        world.segment('power', 'Wire', 'Wire', 15, 23, 0)
        world.building('Battery', 'P', [(15, 22)], battery=dict(joules=9950.0, capacity=10000))
        world.fog = {(12, 20)}
        got = s('power.load')['power.load']
        self.assertEqual(rows(got), ['.....I', 'X.S...', '......', 'AA?AA.'])
        groups = {}
        for r in table(got, 'segments'):
            groups.setdefault(r['circuit'], []).append((r['x'], r['y']))
        self.assertEqual(sorted(groups.values()), [[(10, 20), (11, 20)], [(10, 22)], [(12, 22)], [(13, 20), (14, 20)], [(15, 23)]], 'nothing joins across the fog')
        numbers = [list(r.values())[1:] for r in table(got, 'circuits')]
        self.assertEqual((numbers[0], numbers[-1]), ([None] * 6, [1200, 2400, 1000, 1200, 1600, 12.3]))
        self.assertEqual([(r['stored_kj'], r['capacity_kj']) for r in table(got, 'batteries')], [(10, 10)])
        world.bridge('power', 'Wire Bridge', (10, 22), (12, 22), 0)
        self.assertEqual(len(table(s('power.load')['power.load'], 'circuits')), 4, 'a bridge with both ends in view joins')
        self.assertEqual(rows(s('power.wires')['power.wires'])[1], '◆.◆...')

    def test_rails_and_signals(self):
        world, s = self.small()
        world.segment('conveyor', 'SolidConduit', 'Conveyor Rail', 10, 20, 0, reading=dict(symbol='r', type='Copper Ore'))
        world.segment('conveyor', 'SolidConduit', 'Conveyor Rail', 11, 20, 0)
        for x, ribbon, value in (10, False, 1), (11, False, 0), (12, True, 11):
            world.segment('automation', 'LogicRibbon' if ribbon else 'LogicWire', 'Line', x, 21, 0, reading=dict(ribbon=ribbon, value=value))
        got = s('conveyor.contents', 'automation.signals')
        self.assertEqual(rows(got['conveyor.contents'])[3], 'r_....')
        self.assertEqual(got['conveyor.contents']['items']['rows'], [[10, 20, 'Copper Ore']])
        self.assertEqual(rows(got['automation.signals'])[2], 'GRB...')
        self.assertEqual(got['automation.signals']['legend']['B'], 'ribbon 1011, bit 1 rightmost')

    def test_line_glyphs(self):
        """Every combination of sides has a glyph with exactly those arms."""
        arms = dict(LEFT=1, RIGHT=2, UP=4, DOWN=8, HORIZONTAL=3, VERTICAL=12)
        for tables in map_boards.LINES.values():
            for lines, _ in tables.values():
                self.assertEqual(sorted(lines), list(range(16)))
                for sides, glyph in lines.items():
                    if sides:
                        self.assertEqual(sum(n for word, n in arms.items() if word in unicodedata.name(glyph).split()), sides, glyph)

    # ---- the other tools and the dictionary

    def test_the_simple_tools_are_unchanged(self):
        """All but dig and advance, which have tests of their own."""
        s = self.open(World())
        self.assertEqual([t for t in s.server.session.tools[:6] if t['name'] not in ('dig', 'advance')], [t for t in server.TOOLS if t['name'] not in ('dig', 'wait')])
        s.server.mail.ask = lambda line: 'got ' + line
        self.assertEqual(s.raw('build_cot', dict(x=3, y=4)), dict(content=[dict(type='text', text='got build_cot|3|4')], isError=False))
        self.assertEqual(s.raw('build_cot', dict(x=3))['content'][0]['text'], 'Error')
        unknown = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='inspect', arguments={})))
        self.assertIn('error', unknown)

    def test_generated_copies(self):
        """bench-runner/docs is made by game/build.ps1. research/ has the only files to edit, so build again after a change there."""
        for name in 'mcp-design.md', 'materials.csv':
            self.assertEqual((HERE.parent / 'docs' / name).read_bytes(), (RESEARCH / name).read_bytes().replace(b'\r\n', b'\n'), name)

    def test_dictionary(self):
        counts = dict(metal=54, mineral=17, filtration_medium=2, consumable_ore=12, organic=14, cultivable_soil=4, liquefiable=21, gas=29, liquid=50, miscellaneous=7)
        self.assertEqual({c: len(m) for c, m in map_boards.MATERIALS.items()}, counts)
        for letters in map_boards.MATERIALS.values():
            self.assertEqual(len(set(letters.values())), len(letters))
        for ids in map_boards.GAS_IDS, map_boards.LIQUID_IDS:
            self.assertLessEqual(set(ids), set(mapworld.ELEMENTS))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_profile_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'map', '--config', 'map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        said = [(c['tool'], c['result'][0]) for c in done['toolCalls']]
        self.assertEqual([name for name, _ in said], ['get_map', 'get_map', 'dig', 'get_map', 'get_map', 'get_map', 'get_map', 'submit'])
        first = json.loads(said[0][1])
        self.assertEqual([b['grid'] for b in first['boards']], [b['grid'] for b in WORKED['boards']])
        self.assertIn('w must be', json.loads(said[1][1])['error'])
        self.assertEqual(json.loads(said[2][1])['marked'], 1)
        self.assertEqual(json.loads(said[3][1])['viewport'], first['viewport'])
        self.assertEqual(json.loads(said[5][1]), dict(error='World unavailable'))
        other = json.loads(said[6][1])
        self.assertEqual((other['viewport'], [b['name'] for b in other['boards']]), (dict(x=320, y=20, w=80, h=60, anchor='center'), ['oxygen']))
        self.assertEqual(said[7][1], 'Submitted')
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('get_map|1|100|49|12|5', log)
        self.assertIn('get_map|2|~-40|~-30|80|60', log)
        self.assertEqual(log.count('get_map|'), 5, 'the invalid request never became a call')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'])
        bodies = json.loads((self.folder / 'model.json').read_text())
        names = json.dumps(bodies[0]['tools'])
        for name in 'get_map', 'materials.metal', 'power.load':
            self.assertIn(name, names)
        # What the model really receives of each answer. Codex shortens long tool outputs.
        texts = [json.dumps(i['output'], ensure_ascii=False) for i in bodies[-1]['input'] if i['type'] == 'function_call_output']
        self.assertEqual(['truncated' in t for t in texts], [False] * len(texts), [len(t) for t in texts])
        self.assertGreater(len(texts[4]), 60000, 'longer than Codex passes on by default')
        json.loads(said[4][1])


if __name__ == '__main__':
    unittest.main()
