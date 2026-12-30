"""build of map-v1 offline: the real server on game/BlueprintOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in construction menu (stub/Blueprint.cs) works as traced in the installed game: it chooses and remembers materials, hands over the tool, and the tool looks at
the place. That the installed game does so is checked by game/contract.ps1. Real blueprints, and that the menu works without a screen, need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_buildable import ORES
from test_orders import Orders
from test_reader import build as compiled

import build            # noqa: E402  from agent/, which test_run added
import config           # noqa: E402
from map_boards import Ids      # noqa: E402
import server           # noqa: E402

STOCK = [ORES, 'know=BuildableRaw,Granite,SandStone', 'know=BuildingFiber,Reed', 'have=0,Granite,900', 'have=0,SandStone,5000', 'have=0,Cuprite,3000', 'have=0,IronOre,2000', 'have=0,Wolframite,40', 'have=0,Reed,25']
FAILED = dict(error='The game failed. It is unknown whether something was placed.')
HIDDEN = dict(accepted=False, reason=build.HIDDEN)
TAKEN = dict(accepted=False, reason='Must be built in unoccupied space')
SPACE = 'Must be built in unoccupied space'
OTHER = 'is not a building in the construction menu now.'


class Builds(Orders):
    """World 1 is 64 x 60, revealed for x < 30, with sandstone below y = 11 and gas above. World 2 stands at x = 104. The menu is the one of stub/Menu.cs."""

    def __init__(self, run, *steps, colony='seen', stock=STOCK):
        super().__init__(lambda _, *all_: run(colony, *all_), steps=('menu=on', *stock, *steps))
        self.old = {r['id'] for r in self.list(actions=['build'])}      # the blueprints of the colony itself
        self.asked.clear()

    def answer(self, line):
        name = {'place': 'place', 'drag': 'place', 'get_buildable': 'buildable', 'dig_area': 'dig', 'cancel_ids': 'cancel', 'cancel_area': 'cancel'}.get(line.split('|')[0])
        if not name:
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line[4:] if name == 'buildable' else line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'{name}.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def build(self, kind, x, y, **more):
        bad, body = self.call('build', dict(type=kind, x=x, y=y, **more))
        assert not bad and type(body['accepted']) is bool, body
        assert list(body)[:3] == ['accepted', 'id', 'materials'] and set(body) <= {'accepted', 'id', 'materials', 'canceled_with_blueprint', 'warnings'} if body['accepted'] else list(body) == ['accepted', 'reason'] and body['reason'], body
        return body

    def drag(self, kind, *path, **more):
        """placed, joined_existing, skipped, and all of the answer"""
        bad, body = self.call('build', dict(type=kind, path=[list(p) for p in path], **more))
        assert not bad and list(body)[:4] == ['placed', 'joined_existing', 'skipped', 'materials'] and set(body) <= {'placed', 'joined_existing', 'skipped', 'materials', 'canceled_with_blueprint', 'warnings', 'reason'}, body
        assert bool(body['placed']) == bool(body['materials']), body
        return (*list(body.values())[:3], body)

    def joints(self, x, y):
        """What the lines on a tile are connected to: left 1, right 2, up 4, down 8"""
        got = self.step(f'joints={x},{y}')
        self.steps.pop()
        return got

    def tiles(self, **given):
        """The lower left tiles of the new blueprints"""
        return sorted(p[1:3] for p in self.plans(**given).values())

    def refused(self, kind, x=None, y=None, **more):
        """The error, after which nothing was clicked"""
        clicks = self.desk()['clicks']
        bad, body = self.call('build', dict(dict(x=x, y=y) if 'path' not in more else {}, type=kind, **more))
        assert bad and set(body) == {'error'}, body
        assert self.desk()['clicks'] == clicks
        return body['error']

    def order(self, action, x, y):
        """The ID of that order at this tile, or None"""
        return next((r['id'] for r in self.list(actions=[action]) if r['x'] <= x < r['x'] + r['w'] and r['y'] <= y < r['y'] + r['h']), None)

    def dig(self, x, y, **more):
        bad, body = self.call('dig', dict(x=x, y=y, **more))
        assert not bad and body['marked'], body
        return self.order('dig', x, y)

    def plans(self, **given):
        """The new blueprints by ID"""
        return {r['id']: (r['target'], r['x'], r['y'], r['w'], r['h'], r['priority']) for r in self.list(actions=['build'], **given) if r['id'] not in self.old}

    def desk(self):
        got = self.step('desk')
        self.steps.pop()
        return got


class BuildTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(compiled(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps, **more):
        s = Builds(self.run_reader, *steps, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- materials

    def test_the_default_is_the_choice_of_the_menu(self):
        s = self.open()
        self.assertEqual(s.build('Ladder', 5, 30)['materials'], ['Sandstone'], 'the most of it')
        self.assertEqual(s.build('Battery', 6, 30)['materials'], ['Copper Ore'])
        s = self.open('last=SandStone', 'last=Cuprite')
        self.assertEqual(s.build('Ladder', 5, 30)['materials'], ['Granite'], 'the game keeps some materials for last, so this is no question of the largest stock')
        self.assertEqual(s.build('Battery', 6, 30)['materials'], ['Iron Ore'])
        s = self.open('last=SandStone', 'have=0,Granite,99')
        self.assertEqual(s.build('Ladder', 5, 30)['materials'], ['Sandstone'], 'but takes them if nothing else is enough')

    def test_the_menu_remembers(self):
        """For each building and world, also a choice that the menu made. While there is enough."""
        s = self.open()
        self.assertEqual(s.build('Ladder', 5, 30, materials=['Granite'])['materials'], ['Granite'])
        self.assertEqual(s.build('Ladder', 6, 30)['materials'], ['Granite'])
        self.assertEqual(s.build('Tile', 7, 30)['materials'], ['Sandstone'], 'another building')
        s.then('have=0,Granite,250')
        self.assertEqual(s.build('Ladder', 8, 30)['materials'], ['Sandstone'], 'two ladders have reserved 200 kg')
        s.then('have=0,Granite,9000')
        self.assertEqual(s.build('Ladder', 9, 30)['materials'], ['Sandstone'], 'and that is remembered now')

    def test_explicit_materials(self):
        s = self.open()
        for x, name, real in (5, 'Granite', 'Granite'), (6, 'sand STONE', 'Sandstone'), (7, 'Granite', 'Granite'):
            self.assertEqual(s.build('Ladder', x, 30, materials=[name])['materials'], [real])

    def test_several_ingredients(self):
        s = self.open()
        self.assertEqual(s.build('Mini-Pod', 3, 30)['materials'], ['Copper Ore', 'Reed Fiber'])
        self.assertEqual(s.build('Mini-Pod', 7, 30, materials=['Iron Ore', 'Reed Fiber'])['materials'], ['Iron Ore', 'Reed Fiber'], 'in the order of the ingredients')
        s = self.open()
        for given, says in ((['Iron Ore'], 'materials must have 2 names'), (['Reed Fiber', 'Iron Ore'], "'Reed Fiber' cannot be chosen for ingredient 1."), (['Iron Ore', 'Copper Ore'], "'Copper Ore' cannot be chosen for ingredient 2."),
                            (['Iron Ore', 'Reed Fiber', 'Iron Ore'], 'materials must have 2 names'), (['Iron Ore'] * 11, 'No building has so many')):
            self.assertIn(says, s.refused('Mini-Pod', 3, 30, materials=given))

    def test_invalid_materials(self):
        s = self.open()
        self.assertIn('materials must have 1 name for this type', s.refused('Ladder', 5, 30, materials=['Granite', 'Granite']))
        for name in 'Copper Ore', 'BuildableRaw', 'Raw Mineral', 'Nonsense', '', ' ', 'x' * 5000, 'a|b,c', 'ü€\n':
            self.assertEqual(s.refused('Ladder', 5, 30, materials=[name]), f'{name[:60]!r} cannot be chosen for ingredient 1. get_buildable shows the materials with "details":true.')
        s = self.open(stock=['know=Metal,Cuprite', 'have=0,Cuprite,900', 'have=0,Cobaltite,900'])
        self.assertIn("'Cobalt Ore' cannot be chosen", s.refused('Battery', 5, 30, materials=['Cobalt Ore']), 'not discovered, so the same words as for one that does not exist')

    def test_missing_stock(self):
        """Never another material than the one asked for, and no order that the menu would not give."""
        s = self.open()
        self.assertEqual(s.build('Battery', 5, 30, materials=['Wolframite']), dict(accepted=False, reason='Not enough Wolframite'))
        self.assertEqual(s.build('Coal Generator', 5, 30, materials=['Aluminum Ore']), dict(accepted=False, reason='Not enough Aluminum Ore'))
        self.assertEqual((s.plans(), s.desk()['clicks']), ({}, 0))
        self.assertEqual(s.build('Battery', 5, 30)['materials'], ['Copper Ore'], 'the refused one is not remembered')
        s = self.open('have=0,Reed,9')
        short = dict(accepted=False, reason='Not enough resources: \u2022 Metal Ore: 400 \u2022 Fiber: 10')
        self.assertEqual(s.build('Mini-Pod', 5, 30), short)
        self.assertEqual(s.build('Mini-Pod', 5, 30, materials=['Iron Ore', 'Reed Fiber']), short, 'as the button says')
        self.assertEqual((s.plans(), s.desk()['clicks']), ({}, 0))

    def test_the_menu_is_up_to_date(self):
        """It looks at a building only now and then, so what an earlier call or the colony changed must be seen first."""
        s = self.open(stock=[*STOCK[:3], 'have=0,Granite,350'])
        self.assertEqual([s.build('Ladder', x, 30)['accepted'] for x in range(5, 9)], [True, True, True, False], 'each order reserves 100 kg')
        s.then('have=0,Granite,1000')
        self.assertTrue(s.build('Ladder', 9, 30)['accepted'])
        s.then('unique=Ladder')
        self.assertEqual(s.build('Ladder', 10, 30), dict(accepted=False, reason='Limit one per Planetoid'))

    # ---- the place

    def test_the_bottom_left_tile(self):
        """Of the building as it stands, for every way to turn it, whatever tile the game counts from."""
        for kind, way, w, h in (('Coal Generator', None, 3, 3), ('Battery', None, 1, 2), ('Wire Bridge', None, 3, 1), ('Wire Bridge', 'neutral', 3, 1), ('Wire Bridge', 'rotated_90', 1, 3), ('Wire Bridge', 'rotated_180', 3, 1),
                                ('Wire Bridge', 'rotated_270', 1, 3), ('Selector', None, 3, 2), ('Selector', 'rotated_90', 2, 3), ('Ribbon Reader', None, 2, 1), ('Ribbon Reader', 'neutral', 2, 1), ('Ribbon Reader', 'rotated_90', 1, 2),
                                ('Ribbon Reader', 'rotated_180', 2, 1), ('Ribbon Reader', 'rotated_270', 1, 2), ('Shelf', 'flipped_horizontally', 2, 1), ('Memory Toggle', None, 2, 2), ('Memory Toggle', 'rotated_270', 2, 2)):
            with self.subTest(kind=kind, way=way):
                s = self.open('more=on', 'learn=Memory')
                got = s.build(kind, 10, 30, **dict(orientation=way) if way else {})
                self.assertEqual(s.plans(), {got['id']: (kind, 10, 30, w, h, 5)})

    def test_the_native_direction_is_the_default(self):
        s = self.open()
        for n, (kind, first, other) in enumerate((('Ribbon Reader', 'rotated_180', 'neutral'), ('Wire Bridge', 'neutral', 'rotated_270'))):
            for m, (given, way) in enumerate(((None, first), (first, first), (other, other), (None, first))):
                got = s.build(kind, 3 + 4 * m, 30 + 15 * n, **dict(orientation=given) if given else {})
                self.assertIn(f'"{way}"', json.dumps(s.ids(got['id'])), (kind, given))
            seen = s.call('get_buildable', dict(buildings=[kind], details=True))[1]['buildings']
            self.assertEqual(dict(zip(seen['fields'], seen['rows'][0]))['orientations'][0], first)

    def test_invalid_orientations(self):
        s = self.open()
        self.assertEqual(s.refused('Ladder', 5, 30, orientation='rotated_90'), 'This type cannot be turned. Leave out orientation.')
        self.assertEqual(s.refused('Selector', 5, 30, orientation='rotated_180'), 'orientation must be one of neutral, rotated_90 for this type.')
        self.assertTrue(s.build('Ladder', 5, 30, orientation='neutral')['accepted'])

    def test_world_edges(self):
        s = self.open('reveal=0,0,64,60')
        out = 'The building would not be wholly inside the world.'
        for kind, x, y in ('Coal Generator', -1, 30), ('Coal Generator', 62, 30), ('Coal Generator', 10, 58), ('Coal Generator', 10, -1), ('Ladder', 64, 30), ('Ladder', 10, 60), ('Ladder', 104, 5), ('Ladder', 10 ** 30, 5), \
                ('Ladder', 5, -10 ** 30), ('Coal Generator', 63, 59):
            self.assertEqual(s.refused(kind, x, y), out, (kind, x, y))
        self.assertEqual(s.refused('Wire Bridge', 63, 58, orientation='rotated_90'), out, 'only when turned')
        for kind, x, y, more in ('Coal Generator', 0, 25, {}), ('Coal Generator', 61, 57, {}), ('Wire Bridge', 63, 52, dict(orientation='rotated_90')), ('Wire Bridge', 61, 50, {}), ('Ladder', 0, 0, {}), ('Ladder', 63, 0, {}):
            self.assertTrue(s.build(kind, x, y, **more)['accepted'], (kind, x, y))

    def test_the_native_rules_for_the_place(self):
        s = self.open('neutronium=5,30', 'wall=7,30', 'wall=11,31', 'wall=11,32')
        self.assertTrue(s.build('Coal Generator', 5, 4)['accepted'], 'in natural tiles, which are dug first')
        self.assertEqual([s.build('Ladder', x, 30) for x in (5, 7)], [TAKEN] * 2)
        wall = dict(accepted=False, reason='Must be built against a wall')
        self.assertEqual(s.build('Wall Printer', 10, 31), wall, 'its wall is to the left')
        self.assertEqual(s.build('Wall Printer', 10, 32, orientation='flipped_horizontally'), wall, 'the wall has to be as high')
        self.assertTrue(s.build('Wall Printer', 10, 31, orientation='flipped_horizontally')['accepted'])
        self.assertTrue(s.build('Wall Printer', 12, 31)['accepted'])

    def test_warnings(self):
        s = self.open('more=on', 'lacks=Battery')
        self.assertEqual(s.build('Press', 5, 30)['warnings'], ['Invalid building location'], 'without its floor, which the game allows')
        self.assertNotIn('warnings', s.build('Press', 5, 11), 'on the ground')
        self.assertEqual(s.build('Battery', 10, 30)['warnings'], ['Colony Lacks Mechatronics Engineering Skill'])
        s.then('lacks=Press')
        self.assertEqual(s.build('Press', 13, 30)['warnings'], ['Colony Lacks Mechatronics Engineering Skill', 'Invalid building location'])

    def test_duplicates(self):
        s = self.open()
        first = s.build('Coal Generator', 5, 30)
        for kind, x, y in ('Coal Generator', 5, 30), ('Coal Generator', 7, 32), ('Battery', 6, 31):
            self.assertEqual(s.build(kind, x, y, priority=9), TAKEN)
        self.assertEqual(s.plans(), {first['id']: ('Coal Generator', 5, 30, 3, 3, 5)}, 'the first order stays as it is')

    def test_replacement(self):
        """The old tile stays until the new one is built, and has its own ID."""
        s = self.open('made=Tile,SandStone')
        tile, = s.call('find', dict(kind='building', names=['Tile'], x=20, y=10, limit=1))[1].get('results', dict(rows=[[None]]))['rows']
        self.assertEqual(s.build('Tile', 20, 10, materials=['Sandstone']), TAKEN, 'the same tile again')
        got = s.build('Tile', 20, 10, materials=['Granite'], priority=7)
        self.assertEqual(got['materials'], ['Granite'])
        self.assertEqual(s.plans(), {got['id']: ('Tile', 20, 10, 1, 1, 7)})
        self.assertNotEqual(got['id'], tile[0])
        self.assertEqual(s.build('Tile', 20, 10, materials=['Granite']), TAKEN, 'one replacement at a time')
        self.assertEqual(s.plans(), {got['id']: ('Tile', 20, 10, 1, 1, 7)})

    # ---- a drag

    def test_invalid_paths(self):
        s = self.open('reveal=0,0,64,60')
        for path in [], None, 5, 'x', {}, [5, 30], [[5]], [[5, 30, 1]], [[5, 30], []], [[5, 30], [5.0, 31]], [[True, 30]], [['5', 30]], [[5, None]], [dict(x=5, y=30)]:
            self.assertEqual(s.refused('Tile', path=path), 'path must be a list with at least one [x,y] pair of integers.', path)
        self.assertEqual(s.refused('Tile', path=[[5, 30], [8, 30], [9, 31]]), 'path must go straight: point 3 is neither in the row nor in the column of the point before.')
        for given in dict(x=5, y=30), dict(x=5), dict(y=None):
            self.assertEqual(s.call('build', dict(type='Tile', path=[[5, 30]], **given)), (True, dict(error='Give either x and y or path, not both.')))
        self.assertEqual(s.call('build', dict(type='Tile')), (True, dict(error='Give x and y, or path.')))
        self.assertEqual(s.call('build', dict(path=[[5, 30]])), (True, dict(error='type is missing.')))
        self.assertEqual(s.asked, [])
        for path in [[5, 30], [64, 30]], [[5, 30], [-1, 30], [5, 30]], [[5, 60]], [[5, 30], [5, 10 ** 30]], [[-10 ** 30, 3]], [[5, 30], [104, 30]]:
            self.assertEqual(s.refused('Tile', path=path), 'The path leaves the world.', path)
        placed, _, skipped, _ = s.drag('Ladder', (63, 59), (63, 24), (0, 24))
        self.assertEqual((placed + skipped, {(63, 59), (0, 24)} <= set(s.tiles())), (99, True), 'the edges are inside')

    def test_a_row_of_tiles_and_of_farm_tiles(self):
        """Farm tiles can be flipped, so the game has them on the grid only a frame later."""
        for kind, name, more in ('Tile', 'Tile', {}), ('Farm Tile', 'Farm Tile', {}), ('Farm Tile', 'Farm Tile', dict(orientation='flipped_vertically')):
            for path in [(3, 30), (19, 30)], [(19, 30), (3, 30)], [(3, 30), (4, 30), (4, 30), (19, 30)]:
                s = self.open('more=on')
                self.assertEqual(s.drag(kind, *path, priority=7, **more)[3], dict(placed=17, joined_existing=0, skipped=0, materials=['Sandstone']))
                self.assertEqual(sorted(s.plans().values()), [(name, x, 30, 1, 1, 7) for x in range(3, 20)])
        self.assertEqual({'"flipped_vertically"' in json.dumps(s.ids(i)) for i in s.plans()}, {True}, 'the last one, for the whole drag')

    def test_the_spacing_of_larger_buildings(self):
        for kind, path, more, placed, at in (
                ('Cot', [(3, 30), (19, 30)], {}, 9, [(x, 30) for x in range(3, 20, 2)]), ('Cot', [(19, 30), (3, 30)], {}, 9, [(x, 30) for x in range(3, 20, 2)]),
                ('Cot', [(5, 30), (5, 37)], {}, 4, [(5, y) for y in range(30, 37, 2)]), ('Cot', [(3, 30), (8, 30), (8, 33)], {}, 4, [(3, 30), (5, 30), (7, 30), (8, 32)]),
                ('Press', [(3, 46), (11, 46)], {}, 3, [(2, 46), (5, 46), (8, 46)]),
                ('Wire Bridge', [(4, 46), (12, 46)], {}, 3, [(3, 46), (6, 46), (9, 46)]), ('Wire Bridge', [(4, 46), (12, 46)], dict(orientation='rotated_90'), 9, [(x, 45) for x in range(4, 13)]),
                ('Wire Bridge', [(4, 46), (4, 54)], dict(orientation='rotated_90'), 3, [(4, 45), (4, 48), (4, 51)]),
                ('Selector', [(5, 46), (5, 51)], dict(orientation='rotated_90'), 2, [(5, 45), (5, 48)]), ('Ribbon Reader', [(10, 46), (15, 46)], {}, 3, [(9, 46), (11, 46), (13, 46)]), ('Cot', [(7, 30)], {}, 1, [(7, 30)])):
            with self.subTest(kind=kind, path=path):
                s = self.open('more=on')
                got = s.drag(kind, *path, **more)
                tiles = s.tiles()
                boxes = {(x + i, y + j) for _, x, y, w, h, _ in s.plans().values() for i in range(w) for j in range(h)}
                line = {(x, y) for a, b in zip(path, path[1:] or path) for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1)}
                self.assertEqual((tiles, got[:2], got[2]), (sorted(at), (placed, 0), len(line - boxes)))

    def test_turns_and_revisits(self):
        s = self.open('more=on')
        self.assertEqual(s.drag('Tile', (3, 30), (6, 30), (6, 33))[:3], (7, 0, 0), 'the corner is one tile')
        self.assertEqual(s.tiles(), [(3, 30), (4, 30), (5, 30), (6, 30), (6, 31), (6, 32), (6, 33)])
        self.assertEqual(s.drag('Tile', (10, 30), (12, 30), (8, 30), (10, 30), (10, 29))[:3], (6, 0, 0), 'each tile counts once')
        self.assertEqual(s.drag('Ladder', (15, 30), (15, 30))[:3], (1, 0, 0))
        self.assertEqual(s.drag('Ladder', (16, 30), (16, 31))[:3], (2, 0, 0))
        self.assertEqual(s.drag('Tile', (3, 30), (6, 30), (6, 33))[3], dict(placed=0, joined_existing=0, skipped=7, materials=[], reason=SPACE))

    def test_obstacles_are_left_out(self):
        s = self.open('more=on', 'wall=7,30', 'neutronium=9,30')
        self.assertEqual(s.drag('Tile', (5, 30), (10, 30))[3], dict(placed=4, joined_existing=0, skipped=2, materials=['Sandstone']))
        self.assertEqual(s.tiles(), [(5, 30), (6, 30), (8, 30), (10, 30)])
        s = self.open('more=on', 'wall=8,30')
        self.assertEqual((s.drag('Cot', (5, 30), (12, 30))[:3], s.tiles()), ((3, 0, 2), [(5, 30), (9, 30), (11, 30)]))
        s = self.open('made=Tile,SandStone')
        self.assertEqual(s.drag('Tile', (20, 10), materials=['Granite'])[:3], (1, 0, 0), 'the one that stands there is replaced')
        self.assertEqual(s.drag('Tile', (20, 10), materials=['Granite'])[:3], (0, 0, 1))

    def test_a_line(self):
        s = self.open('more=on', 'reveal=0,0,64,60')
        self.assertEqual(s.drag('Wire', (40, 38), (50, 38), (50, 45), materials=['Copper Ore'], priority=4)[3], dict(placed=18, joined_existing=0, skipped=0, materials=['Copper Ore']), 'the example of the contract')
        self.assertEqual(sorted(s.plans().values()), sorted([('Wire', x, 38, 1, 1, 4) for x in range(40, 51)] + [('Wire', 50, y, 1, 1, 4) for y in range(39, 46)]))
        self.assertEqual([s.joints(*c) for c in ((40, 38), (45, 38), (50, 38), (50, 40), (50, 45))], [[2], [3], [5], [12], [8]])
        self.assertEqual(s.drag('Wire', (40, 39), (49, 39))[:3], (10, 0, 0), 'right beside it')
        self.assertEqual([s.joints(*c) for c in ((40, 38), (45, 38), (45, 39), (49, 39), (50, 39))], [[2], [3], [3], [1], [12]], 'and not joined')
        self.assertEqual(s.drag('Liquid Pipe', (45, 36), (45, 41))[:3], (6, 0, 0), 'another kind of line does not mind')
        self.assertEqual(sorted(s.joints(45, 38)), [3, 12])

    def test_joining_what_is_there(self):
        s = self.open('more=on', 'line=Wire,10,29,4,Cuprite', 'line=Wire,10,30,12,Cuprite', 'line=Wire,10,31,8,-')
        self.assertEqual(s.drag('Wire', (8, 30), (12, 30), materials=['Copper Ore'])[3], dict(placed=4, joined_existing=1, skipped=0, materials=['Copper Ore']))
        self.assertEqual((s.joints(10, 30), s.joints(9, 30), s.joints(10, 29)), ([15], [3], [4]))
        self.assertEqual(s.drag('Wire', (8, 30), (12, 30), materials=['Copper Ore'])[3], dict(placed=0, joined_existing=0, skipped=5, materials=[], reason=SPACE), 'all of that is there now')
        self.assertEqual(s.drag('Wire', (10, 31), (13, 31), materials=['Copper Ore'])[:3], (3, 1, 0), 'from the end of a blueprint')
        self.assertEqual(s.drag('Wire', (12, 30), (12, 31))[3], dict(placed=0, joined_existing=2, skipped=0, materials=[]), 'two lines that lay side by side')
        self.assertEqual((s.joints(12, 30), s.joints(12, 31)), ([5], [11]))
        self.assertEqual(s.drag('Wire', (9, 30), (9, 28), (7, 28), materials=['Copper Ore'])[:3], (4, 1, 0), 'a branch')
        self.assertEqual(s.drag('Wire', (8, 30))[:3], (0, 0, 1), 'one tile connects nothing')

    def test_replacing_lines(self):
        s = self.open('more=on', 'line=Wire,10,30,12,IronOre', 'line=Wire,11,30,0,-', 'line=Wire,12,30,0,Cuprite')
        self.assertEqual(s.drag('Wire', (9, 30), (13, 30), materials=['Copper Ore'])[3], dict(placed=3, joined_existing=2, skipped=0, materials=['Copper Ore']))
        self.assertEqual((s.tiles(), s.joints(10, 30), s.joints(12, 30)), ([(9, 30), (10, 30), (13, 30)], [15, 15], [3]))
        self.assertEqual(s.drag('Heavy Wire', (12, 30), (14, 30), materials=['Copper Ore'])[:3], (2, 1, 0), 'another type over a finished wire, and a blueprint is only joined')

    def test_lines_and_obstacles(self):
        s = self.open('more=on', 'wall=7,30')
        self.assertEqual(s.drag('Wire', (5, 30), (9, 30))[:3], (5, 0, 0))
        self.assertEqual(s.joints(7, 30), [3])
        s = self.open('more=on', 'wall=7,30')
        self.assertEqual(s.drag('Heavy Wire', (5, 30), (9, 30))[:3], (4, 0, 1), 'which cannot be in tiles')
        self.assertEqual([s.joints(x, 30) for x in range(5, 10)], [[2], [1], [], [2], [1]])
        self.assertEqual(s.drag('Heavy Wire', (7, 30))[3], dict(placed=0, joined_existing=0, skipped=1, materials=[], reason='Cannot be built in tiles'))

    def test_a_line_over_itself(self):
        """As in the game: going back takes the last tiles away, and a crossing is not joined."""
        s = self.open('more=on')
        self.assertEqual(s.drag('Wire', (5, 30), (10, 30), (7, 30))[:3], (3, 0, 3))
        self.assertEqual((s.tiles(), s.joints(7, 30)), ([(5, 30), (6, 30), (7, 30)], [1]))
        self.assertEqual(s.drag('Wire', (15, 30), (18, 30), (18, 32), (16, 32), (16, 29))[:3], (10, 0, 0))
        self.assertEqual((s.joints(16, 30), s.joints(16, 31), s.joints(16, 29)), ([3], [4], [0]))
        self.assertEqual(s.drag('Wire', (16, 31), (16, 29))[:3], (0, 3, 0), 'so a second call does it')
        self.assertEqual(s.joints(16, 30), [15])

    def test_a_drag_in_the_fog(self):
        """The same revealed tiles, and different things behind the fog"""
        got = []
        for colony, steps in ('seen', []), ('hidden', ['wall=30,30', 'wall=31,33', 'neutronium=31,20', 'line=Wire,30,36,3,Cuprite', 'line=Wire,31,36,3,-', 'fill=30,29,3,1,Obsidian,9']):
            s = self.open('more=on', *steps, colony=colony)
            got.append([s.drag(k, *p)[3] for k, *p in (('Tile', (26, 30), (34, 30)), ('Tile', (34, 33), (26, 33)), ('Wire', (26, 36), (34, 36)), ('Wire', (34, 39), (26, 39)), ('Cot', (24, 47), (33, 47)), ('Cot', (29, 45)),
                                                       ('Tile', (31, 20), (35, 20)), ('Wire', (30, 36), (31, 36)))] + [s.plans(), s.saved()['last'], [s.joints(29, y) for y in (36, 39)]])
        self.assertEqual(*got)
        self.assertEqual([(b['placed'], b['joined_existing'], b['skipped']) for b in got[0][:8]], [(4, 0, 5), (4, 0, 5), (4, 0, 5), (4, 0, 5), (3, 0, 4), (1, 0, 0), (0, 0, 5), (0, 0, 2)])
        self.assertEqual([b.get('reason') for b in got[0][:8]], [None] * 6 + [build.HIDDEN] * 2, 'the last Cot reaches into the fog')
        self.assertEqual(got[0][-1], [[1], [1]])

    def test_a_hidden_corner(self):
        """The game would join both sides on a tile beside the path."""
        s = self.open('more=on', 'fog=10,30,1,1')
        self.assertEqual(s.drag('Wire', (5, 30), (10, 30), (10, 35))[:3], (10, 0, 1))
        self.assertNotIn((9, 31), s.tiles())
        self.assertEqual((s.joints(9, 30), s.joints(10, 31)), ([1], [4]))

    def test_a_hidden_path_is_not_tried(self):
        s = self.open('more=on')
        self.assertEqual(s.drag('Tile', (40, 30), (45, 30))[3], dict(placed=0, joined_existing=0, skipped=6, materials=[], reason=build.HIDDEN))
        self.assertEqual((s.desk()['clicks'], s.desk()['frames']), (0, 0))

    def test_the_materials_of_a_drag(self):
        s = self.open('more=on')
        self.assertEqual(s.build('Ladder', 3, 46, materials=['Granite'])['materials'], ['Granite'])
        self.assertEqual(s.drag('Ladder', (3, 30), (3, 32))[3]['materials'], ['Granite'], 'the choice of the menu, as for one')
        self.assertEqual(s.drag('Wire', (5, 30), (9, 30), materials=['iron ore'])[3]['materials'], ['Iron Ore'])
        self.assertEqual(s.drag('Wire', (5, 32), (9, 32))[3]['materials'], ['Iron Ore'])
        self.assertIn("'Granite' cannot be chosen", s.refused('Wire', path=[[5, 34]], materials=['Granite']))
        self.assertEqual(s.drag('Battery', (5, 34), (7, 34), materials=['Wolframite'])[3], dict(placed=0, joined_existing=0, skipped=3, materials=[], reason='Not enough Wolframite'))

    def test_a_drag_beyond_the_stock(self):
        """The game asks for the materials when the tool is taken, not for each tile. It never takes others."""
        for kind in 'Ladder', 'Farm Tile', 'Liquid Pipe':
            s = self.open('more=on', stock=[*STOCK[:3], 'have=0,Granite,350', 'have=0,SandStone,9000'])
            self.assertEqual(s.drag(kind, (3, 30), (19, 30), materials=['Granite'])[3], dict(placed=17, joined_existing=0, skipped=0, materials=['Granite']))
            self.assertEqual(s.drag(kind, (3, 33), (19, 33), materials=['Granite'])[3], dict(placed=0, joined_existing=0, skipped=17, materials=[], reason='Not enough Granite'))
        s = self.open('more=on', 'late=on', stock=[*STOCK[:3], 'have=0,Granite,350'])
        placed, joined, skipped, body = s.drag('Ladder', (3, 25), (3, 59), materials=['Granite'])
        self.assertTrue(3 <= placed < 35 and placed + skipped == 35, body)
        self.assertIn('Not enough resources', body['reason'], 'a drag that takes long ends when the menu sees it')
        s = self.open('more=on', 'late=on', stock=[*STOCK[:3], 'have=0,Granite,350', 'have=0,SandStone,9000'])
        placed, joined, skipped, body = s.drag('Ladder', (3, 25), (3, 59), materials=['Granite'])
        self.assertEqual((body['materials'], placed + skipped), (['Granite'], 35), 'although the menu would choose sandstone now')

    def test_a_long_drag(self):
        """Over many frames it is the same as in one."""
        for kind, n in ('Tile', 20), ('Farm Tile', 20), ('Cot', 10), ('Wire Bridge', 7):
            got = []
            for steps in [], ['late=on']:
                s = self.open('more=on', *steps)
                got.append((s.drag(kind, (4, 30), (23, 30), orientation='neutral')[3], s.plans()))
            self.assertEqual(*got)
            self.assertEqual(got[0][0]['placed'], n)

    def test_the_edges_and_the_only_one(self):
        s = self.open('more=on', 'reveal=0,0,64,60')
        self.assertEqual(s.drag('Cot', (60, 34), (63, 34))[:3], (2, 0, 0))
        self.assertEqual(s.drag('Cot', (59, 37), (63, 37))[:3], (2, 0, 1), 'there is no room for half of one')
        self.assertEqual(s.drag('Cot', (5, 59), (8, 59))[3], dict(placed=0, joined_existing=0, skipped=4, materials=[], reason=build.OUTSIDE))
        s = self.open('more=on', 'alone=Press')
        self.assertEqual((s.drag('Press', (5, 30), (15, 30))[:3], s.tiles()), ((1, 0, 9), [(4, 30)]), 'the game lets go of the tool')

    def test_the_warnings_of_a_drag(self):
        s = self.open('more=on', 'lacks=Bed')
        self.assertEqual(s.drag('Cot', (3, 30), (8, 30))[3]['warnings'], ['Colony Lacks Mechatronics Engineering Skill', 'Invalid building location'], 'each once')

    def test_a_drag_puts_the_menu_away(self):
        for steps, kind in ([], 'Cot'), ([], 'Wire'), (['crash=on'], 'Wire'), (['crash=on'], 'Tile'):
            s = self.open('more=on', *steps)
            bad, body = s.call('build', dict(type=kind, path=[[5, 30], [9, 30]], priority='!'))
            self.assertEqual((bad, body == FAILED), (bool(steps), bool(steps)))
            desk = s.desk()
            self.assertEqual((desk['select'], desk['building'], desk['dragging'], desk['priority']), (True, False, False, '5'))
        for kind in 'Wire', 'Tile':
            s = self.open('more=on', 'never=on')
            self.assertEqual(s.call('build', dict(type=kind, path=[[5, 30], [9, 30]])), (True, FAILED), kind)
            self.assertTrue(s.fault['began'])
        for step in 'blocked=not paused', 'free=on', 'uncounted=0', 'ticks=on':
            s = self.open('more=on', step)
            self.assertEqual(s.call('build', dict(type='Wire', path=[[5, 30], [9, 30]])), (True, FAILED), step)
            self.assertFalse(s.fault['began'])

    def test_a_drag_gives_no_id(self):
        s = self.open('more=on')
        before = s.server.state()
        s.drag('Wire', (5, 30), (9, 30))
        self.assertEqual(s.server.state(), before)
        self.assertEqual(len(s.plans()), 5, 'get_orders does')

    # ---- the fog

    def test_the_fog_says_nothing(self):
        """Two worlds with the same revealed tiles, where the game answers the player the same. What is behind the fog differs in ground, buildings, plants, digs and blueprints, also under the new ones."""
        got = []
        for colony, steps in ('seen', []), ('hidden', ['neutronium=31,20', 'plan=Bed,38,25', 'fill=30,49,2,5,Obsidian,9', 'dig=30,50', 'dig=30,51', 'crop=Bean,30,52,1', 'mark=uproot,Bean', 'wall=30,35', 'wall=30,30', 'wall=30,31']):
            s = self.open('more=on', *steps, colony=colony)
            got.append([s.build('Ladder', 30, 30), s.build('Ladder', 31, 20), s.build('Ladder', 38, 25), s.build('Ladder', 45, 5, materials=['Granite']),
                        s.build('Coal Generator', 28, 50), s.build('Cot', 29, 45), s.build('Ladder', 29, 35), s.build('Press', 24, 30)])
            ids = [r['id'] for r in got[-1] if r['accepted']]
            got[-1] += [s.plans(), s.list(), s.ids(*ids), s.call('get_map', dict(x=25, y=30, w=15, h=30, overlays=['structures', 'orders', 'priorities'])), s.call('cancel', dict(ids=ids)), s.list(), s.saved()['last']]
        self.assertEqual(*got)
        self.assertEqual(got[0][:4], [HIDDEN] * 4)
        self.assertEqual([(r['accepted'], 'canceled_with_blueprint' in r) for r in got[0][4:8]], [(True, False)] * 4, 'the first two reach into the fog')

    def test_the_answer_of_the_game_at_the_fog(self):
        """If only the tile at the mouse is revealed, the player still sees whether the place is taken and what the card there says, and nothing more."""
        wall, space = 'Must be built against a wall', SPACE
        for steps, ok, why in ([], True, None), (['wall=30,50'], False, space), (['neutronium=30,52'], False, space), (['plan=Bed,30,51'], False, space):
            s = self.open(*steps)
            got = s.build('Coal Generator', 28, 50)
            self.assertEqual((got['accepted'], got.get('reason')), (ok, why), steps)
            self.assertEqual((s.desk()['clicks'], len(s.plans())), (1, int(ok)), 'the game has looked at a click')
            if not ok:
                self.assertEqual(set(got), {'accepted', 'reason'}, 'not where or what')
        for steps, ok in ([], False), (['wall=30,30', 'wall=30,31'], True):
            got = self.open(*steps).build('Wall Printer', 29, 30, orientation='flipped_horizontally')
            self.assertEqual((got['accepted'], got.get('reason')), (ok, None if ok else wall))
        for steps, warned in ([], True), (['fill=27,29,5,1,Obsidian,9'], False):
            got = self.open('more=on', *steps).build('Press', 28, 30)
            self.assertEqual((got['accepted'], got.get('warnings')), (True, ['Invalid building location'] if warned else None), 'the game shows it at the blueprint')

    def test_only_the_tile_at_the_mouse_must_be_revealed(self):
        """It is the one that the game turns the building around, not the lower left one that was asked for."""
        for shown, ok in ((6, 30), True), ((5, 30), False), ((7, 32), False):
            s = self.open('fog=5,30,3,3', f'reveal={shown[0]},{shown[1]},1,1')
            got = s.build('Coal Generator', 5, 30)
            self.assertEqual(got['accepted'], ok, shown)
            if not ok:
                self.assertEqual((got, s.desk()['clicks']), (HIDDEN, 0))

    def test_a_hidden_place_is_not_tried(self):
        s = self.open()
        self.assertIn("'Nonsense'", s.refused('Nonsense', 45, 5))
        self.assertIn('cannot be chosen', s.refused('Ladder', 45, 5, materials=['Nonsense']))
        self.assertEqual(s.build('Coal Generator', 45, 5, materials=['Wolframite']), HIDDEN)
        self.assertEqual((s.desk()['clicks'], s.desk()['frames']), (0, 0), 'the game was not even asked')
        s.then('reveal=45,5,3,3')
        self.assertTrue(s.build('Coal Generator', 45, 5)['accepted'])
        self.assertEqual(len(s.plans()), 1)

    # ---- types and worlds

    def test_types(self):
        s = self.open('more=on')
        self.assertTrue(s.build('coal GENERATOR', 5, 30)['accepted'], 'as in get_buildable')
        for name in 'Memory Toggle', 'Window Tile', 'Secret Tile', 'Old Tile', 'Nonsense', 'Tile|1', '', '  ', 'ü€', 'x' * 9000:
            self.assertEqual(s.refused(name, 5, 35), f'{name[:60]!r} {OTHER}', 'locked, hidden or unknown')
            self.assertEqual(s.call('get_buildable', dict(buildings=[name])), (True, dict(error=f'{name[:60]!r} {OTHER}')))
        self.assertTrue(s.build('Wire', 5, 35)['accepted'], 'a line of one tile')
        s.then('learn=Memory', 'twin=on')
        self.assertTrue(s.build('Memory Toggle', 5, 35)['accepted'])
        self.assertIn('Several buildings', s.refused('Ladder', 5, 40))
        self.assertIn('Rocket Platform', self.open('learn=LaunchPad').refused('Basic Nosecone', 5, 30))

    def test_worlds(self):
        """Whatever world the game shows. It shows the other one meanwhile, and then the first again."""
        steps = 'discover=5', 'reveal=104,0,20,21', 'have=5,SandStone,300', 'have=5,Granite,200'
        for shown in 0, 5:
            s = self.open(*steps, f'shows={shown}')
            here = s.call('get_map', dict(x=9, y=28, w=9, h=7))[1]
            for bad in 0, 3, 99, 10 ** 9, -1:
                self.assertEqual(s.refused('Ladder', 5, 30, world=bad), 'World unavailable')
            self.assertEqual([s.build('Ladder', x, 10, world=2, materials=['Granite'])['accepted'] for x in (110, 111)], [True, True])
            visits = [5, 0] if shown == 0 else []
            self.assertEqual((s.desk()['shows'], s.desk()['visits']), (shown, visits))
            self.assertEqual(s.build('Ladder', 112, 10, world=2, materials=['Granite']), dict(accepted=False, reason='Not enough Granite'), 'the stock of that world')
            self.assertEqual((s.desk()['shows'], s.desk()['visits']), (shown, visits))
            self.assertEqual(s.build('Ladder', 5, 30)['materials'], ['Sandstone'], 'the default is the world of the map')
            self.assertEqual((s.desk()['shows'], s.desk()['visits']), (shown, [0, 5] if shown == 5 else []))
            self.assertEqual({p[1:3] for p in s.plans(world=2).values()}, {(110, 10), (111, 10)})
            self.assertEqual(s.server.state()['world'], 1)
            after = s.call('get_map', {})[1]
            self.assertEqual([after[k] for k in ('world', 'x', 'y', 'w', 'h', 'anchor') if k in after], [here[k] for k in ('world', 'x', 'y', 'w', 'h', 'anchor') if k in here], 'the view did not move')
            s.call('get_map', dict(world=2))
            self.assertEqual(s.build('Ladder', 113, 10)['materials'], ['Sandstone'])

    def test_a_path_in_another_world(self):
        s = self.open('more=on', 'discover=5', 'reveal=104,0,20,21', 'have=5,Cuprite,3000', 'have=5,SandStone,3000', 'recount=60')
        self.assertEqual(s.drag('Wire', (106, 15), (110, 15), (110, 18), world=2)[:3], (8, 0, 0))
        self.assertGreater(s.desk()['frames'], 60, 'after the game has counted what is there')
        self.assertEqual(s.drag('Tile', (106, 13), (110, 13), world=2, materials=['Sandstone'], priority=8)[:3], (5, 0, 0))
        desk = s.desk()
        self.assertEqual((desk['shows'], desk['visits'], desk['priority'], desk['select'], desk['building']), (0, [5, 0], '5', True, False))
        self.assertEqual(s.drag('Wire', (5, 40), (7, 40))[:3], (3, 0, 0))
        self.assertLess(s.desk()['frames'], 40, 'the world on the screen is counted already')
        self.assertIn('leaves the world', s.refused('Wire', path=[[103, 15], [106, 15]], world=2))
        self.assertEqual(s.desk()['visits'], [], 'nothing to look at')

    def test_the_world_is_back_whatever_happens(self):
        for steps, given, began in ((['crash=on'], {}, True), (['never=on'], {}, True), (['ticks=on'], {}, False), (['uncounted=5'], {}, False), (['recount=5000'], {}, False), (['free=on'], {}, False), (['crash=on'], dict(path=[[106, 15], [110, 15]]), True)):
            s = self.open('more=on', 'discover=5', 'reveal=104,0,20,21', 'have=5,Cuprite,3000', *steps)
            here = s.call('get_map', dict(x=9, y=28, w=9, h=7))[1]
            self.assertEqual(s.call('build', dict(given or dict(x=106, y=15), type='Wire', world=2, priority='!')), (True, FAILED), steps)
            desk = s.desk()
            self.assertEqual((s.fault['began'], desk['shows'], desk['visits'] in ([], [5, 0]), desk['select'], desk['building'], desk['priority']), (began, 0, True, True, False, '5'), steps)
            self.assertEqual(s.call('get_map', {})[1]['grid' if 'grid' in here else 'boards'], here['grid' if 'grid' in here else 'boards'])
        s = self.open('more=on', 'discover=5', 'reveal=104,0,20,21')
        self.assertEqual(s.build('Wire', 106, 15, world=2), dict(accepted=False, reason='Not enough resources: • Metal Ore: 25'))
        self.assertEqual((s.desk()['shows'], s.desk()['visits']), (0, [5, 0]))

    # ---- what goes away with a blueprint

    def test_canceled_with_blueprint(self):
        s = self.open()
        dig = s.dig(5, 8, priority=9)
        got = s.build('Ladder', 5, 8)
        self.assertEqual(got, dict(accepted=True, id=got['id'], materials=['Sandstone'], canceled_with_blueprint=[dig]))
        self.assertEqual(s.order('dig', 5, 8), dig, 'it stays in force')
        self.assertNotIn('errors', s.ids(dig))
        self.assertEqual(s.call('cancel', dict(ids=[got['id']])), (False, dict(cancelled=1, actions=dict(build=1))), 'only what was chosen is counted')
        self.assertTrue(s.gone(dig))
        dig = s.dig(5, 8)
        self.assertEqual(s.build('Ladder', 5, 8)['canceled_with_blueprint'], [dig])
        s.then('erected=5,8')
        self.assertTrue(s.gone(dig), 'also when it is done')

    def test_uproots_go_too(self):
        s = self.open('crop=Bean,5,30,2', 'mark=uproot,Bean', 'crop=Reed,6,30,1')
        root = s.order('uproot', 5, 30)
        first = s.build('Ladder', 5, 30)
        self.assertEqual(first['canceled_with_blueprint'], [root])
        self.assertNotIn('canceled_with_blueprint', s.build('Ladder', 6, 30), 'the blueprint orders this one itself')
        self.assertIsNotNone(s.order('uproot', 6, 30))
        self.assertNotIn('canceled_with_blueprint', s.build('Ladder', 5, 31), 'the first blueprint needs it already')
        s.call('cancel', dict(ids=[first['id']]))
        self.assertTrue(s.gone(root))

    def test_what_is_listed(self):
        """Each order once, and only those that the player sees, that nobody else needs and that are under what was placed"""
        s = self.open('more=on')
        digs = [s.dig(x, 8) for x in (6, 8, 11)]
        self.assertEqual(s.drag('Ladder', (5, 8), (9, 8), (9, 7), (8, 7), (8, 8))[3], dict(placed=7, joined_existing=0, skipped=0, materials=['Sandstone'], canceled_with_blueprint=digs[:2]))
        self.assertNotIn('canceled_with_blueprint', s.drag('Ladder', (5, 8), (9, 8))[3], 'nothing was placed')
        self.assertNotIn('canceled_with_blueprint', s.drag('Wire', (5, 8), (9, 8))[3], 'the ladders need them now')
        big = [s.dig(x, y) for x, y in ((14, 6), (15, 7), (16, 7))]
        self.assertEqual(s.build('Cot', 14, 6)['canceled_with_blueprint'], big[:2])
        self.assertEqual(s.drag('Wire', (16, 7), (17, 7))[3]['canceled_with_blueprint'], big[2:], 'under a wire too')
        self.assertEqual(s.build('Cot', 16, 6)['accepted'], True)
        s = self.open('fog=5,8,1,1', 'dig=5,8', 'dig=5,9')
        got = s.build('Battery', 5, 8)
        self.assertEqual(got, HIDDEN)
        s = self.open('dig=5,8', 'dig=5,9', 'fog=5,9,1,1')
        got = s.build('Battery', 5, 8)
        self.assertEqual(got['canceled_with_blueprint'], [s.order('dig', 5, 8)], 'not the hidden one')

    # ---- names

    def test_a_name_works_everywhere(self):
        """What one tool answers is taken by the others, and neither case nor spaces matter."""
        s = self.open()
        bad, menu = s.call('get_buildable', dict(buildings=['coalGENERATOR']))
        shown, = [r[menu['buildings']['fields'].index('type')] for r in menu['buildings']['rows']]
        self.assertEqual((bad, shown), (False, 'Coal Generator'))
        for n, name in enumerate((shown, 'coalgenerator', ' COAL  Generator ')):
            got = s.build(name, 2 + 5 * n, 30, materials=['copperORE'])
            self.assertTrue(got['accepted'], got)
            self.assertEqual(got['materials'], ['Copper Ore'])
            self.assertEqual(s.plans(targets=[name])[got['id']][0], shown)

    # ---- the order

    def test_priorities(self):
        s = self.open()
        for n, p in enumerate([*range(1, 10), '!']):
            got = s.build('Ladder', n + 1, 30, priority=p)
            self.assertEqual(s.plans(priorities=[p])[got['id']][5], p)
        got = s.build('Ladder', 15, 30)
        self.assertEqual(s.plans()[got['id']][5], 5, 'the default, not the one before')
        given = s.build('Ladder', 16, 30, priority=5)
        s.drag('Ladder', (17, 30), (18, 30))
        self.assertEqual({p[5] for p in s.plans().values() if p[1] >= 15}, {5}, 'as an explicit 5')
        self.assertEqual(s.plans()[given['id']][5], 5)
        self.assertEqual(s.desk()['priority'], '5', 'what stood in the menu is back')

    def test_the_id_is_that_of_the_order(self):
        s = self.open()
        known = s.server.state()['last']
        got = s.build('Battery', 5, 30)
        self.assertEqual(got, dict(accepted=True, id=known + 1, materials=['Copper Ore']))
        self.assertEqual(s.plans(), {got['id']: ('Battery', 5, 30, 1, 2, 5)})
        self.assertNotIn('errors', s.ids(got['id']))
        self.assertIn(f'[{got["id"]}, ', json.dumps(s.call('get_map', dict(x=5, y=30, w=5, h=5, overlays=['orders']))[1]))
        before = s.server.state()
        s.build('Battery', 5, 30)
        self.assertEqual(s.server.state(), before, 'a refusal gives no ID')
        s.then('discard=5,30')
        self.assertTrue(s.gone(got['id']), 'the ID never stands for something else')

    def test_the_menu_is_put_away(self):
        for steps, given in ([], {}), ([], dict(materials=['Wolframite'])), (['neutronium=5,30'], {}), (['crash=on'], {}), (['unique=Battery'], {}):
            s = self.open(*steps)
            s.call('build', dict(type='Battery', x=5, y=30, priority='!', **given))
            desk = s.desk()
            self.assertEqual((desk['select'], desk['building'], desk['dragging'], desk['priority']), (True, False, False, '5'), (steps, given))
            self.assertLess(desk['frames'], 40)

    def test_nothing_without_the_native_checks(self):
        for step in 'blocked=not paused', 'free=on', 'uncounted=0', 'ticks=on':
            s = self.open(step)
            self.assertEqual(s.call('build', dict(type='Ladder', x=5, y=30)), (True, FAILED), step)
            self.assertFalse(s.fault['began'])
            self.assertEqual((s.desk()['clicks'], s.desk()['select']), (0, True))

    def test_a_fault_after_the_click_is_reported(self):
        for step in 'crash=on', 'never=on':
            s = self.open(step)
            self.assertEqual(s.call('build', dict(type='Ladder', x=5, y=30)), (True, FAILED), step)
            self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s, good = self.open(), dict(type='Ladder', x=5, y=30)
        for given in ({}, [], 'x', dict(type='Ladder', x=1), dict(type='Ladder', y=1), dict(x=1, y=1), *(dict(good, **{k: v}) for k, values in dict(
                type=(None, 5, ['Ladder']), x=('1', 1.0, True, None), y=('1', 2.5, False, None), world=('1', True, None, 1.0), materials=([], 'Granite', None, [1], [None], {}, ['Granite', 1]),
                orientation=('', None, 'left', 5, ['neutral'], 'R90'), priority=(0, 10, 5.0, '5', '', None, True, [5]), facade=('x',), path=([[1, 1]], None), w=(3,)).items() for v in values)):
            bad, body = s.call('build', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        point, plan = (re.search(rf'const string {name}=@?"(.*?)";', source)[1] for name in ('Point', 'Plan'))
        one, more = rf'\Aplace\|{plan}{point}\Z', rf'\Adrag\|{plan}{point}(;{point})*\Z'
        self.assertIn(r'{"place",new[]{"place.",@"\Aplace\|"+Plan+Point+@"\z"}}', source)
        self.assertIn(r'{"drag",new[]{"place.",@"\Adrag\|"+Plan+Point+"(;"+Point+@")*\z"}}', source)
        for given in (dict(), dict(priority='!'), dict(materials=['Granite']), dict(materials=['€' * 200] * 10), dict(type='x'), dict(type='€' * 200), *(dict(orientation=w) for w in build.WAYS)):
            for place in dict(x=100, y=98), dict(x=10 ** 30, y=-10 ** 30):
                self.assertRegex(build.call(1, build.settle({**dict(type='Cot'), **place, **given})), one)
            for path in [[1, 1]], [[1, 1], [10 ** 30, 1], [10 ** 30, -5]], [[n % 2, 7] for n in range(9000)]:
                self.assertRegex(build.call(1, build.settle({**dict(type='Cot', path=path), **given})), more)
        self.assertEqual(build.call(3, build.settle(dict(type='Cot', x=100, y=98))), 'place|3|Q290|-|5|-|100,98')
        self.assertEqual(build.call(3, build.settle(dict(type='Cot', path=[[1, 2], [1, 2], [1, 5], [1, 2]]))), 'drag|3|Q290|-|5|-|1,2;1,5;1,2')
        for line in ('place|1|Q290|-|0|-|1,1', 'place|0|Q290|-|5|-|1,1', 'place|1||-|5|-|1,1', 'place|1|Q290|-|5|-|-2,1', 'place|1|Q290|-|5||1,1', 'place|1|Q290|-|5|a,|1,1', 'place|1|Q290|-|5|-|1,1|1',
                     'place|1|Q 90|-|5|-|1,1', 'place|1|Q290|-|5|-|1,1;1,2', 'place|1|Q290|-|5|-|1'):
            self.assertNotRegex(line, one)
        for line in 'drag|1|Q290|-|5|-|', 'drag|1|Q290|-|5|-|1,1;', 'drag|1|Q290|-|5|-|1,1;1', 'drag|1|Q290|-|5|-|1,1,1':
            self.assertNotRegex(line, more)

    def test_the_game_answers_something_else(self):
        wanted = build.settle(dict(type='Cot', x=1, y=1))
        for seen in dict(accepted=True, key='o1', materials=[], warnings=[], covers=[]), dict(accepted=True, key='o1', materials=[None], warnings=[], covers=[]), dict(accepted=True, key='o1', materials=['Granite'], warnings=[]), dict(accepted=True, key='o1', materials=['Granite'], warnings=[], covers=[5]), dict(error='nonsense', more=None), dict(accepted=True), {}:
            with self.assertRaises((ValueError, KeyError)):
                build.render(wanted, seen, Ids({}, 0))
        self.assertEqual(build.render(wanted, dict(accepted=False, reason=None), Ids({}, 0)), dict(accepted=False, reason=build.UNCLEAR))
        path, good = build.settle(dict(type='Cot', path=[[1, 1]])), dict(placed=1, joined_existing=0, skipped=0, materials=['Granite'], warnings=[], reason=None, code=None, covers=[])
        self.assertEqual(build.render(path, good, Ids({}, 0)), dict(placed=1, joined_existing=0, skipped=0, materials=['Granite']))
        self.assertEqual(build.render(path, dict(good, covers=['o9', 'o3', 'o9']), Ids({'o3': 4}, 7))['canceled_with_blueprint'], [4, 8], 'one that had no ID gets one')
        self.assertEqual(build.render(path, dict(good, placed=0, skipped=1, materials=[]), Ids({}, 0))['reason'], build.UNCLEAR)
        for wrong in dict(placed=None), dict(placed=-1), dict(skipped=True), dict(materials=[]), dict(materials=[None]), dict(code='nonsense'), dict(covers=[None]):
            with self.assertRaises((ValueError, KeyError)):
                build.render(path, dict(good, **wrong), Ids({}, 0))

    def test_in_a_script(self):
        s = self.open()
        self.assertTrue(json.loads(s.server.inner('build', dict(type='Ladder', x=3, y=30))[1])['accepted'])
        ok, text = s.server.inner('build', dict(type='Ladder', x=3))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='y is missing.')))
        bad, body = s.call('run_script', dict(code='''
made = [build(type="Ladder", x=x, y=31, materials=["Granite"], priority=7) for x in (3, 4, 4)]
rows = get_orders(actions=["build"], priorities=[7])["orders"]["rows"]
raise ValueError([[m["accepted"] for m in made], [m["id"] for m in made[:2]] == sorted(r[0] for r in rows)])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, '[[True, True, False], True]', dict(build=2)), 'a place that the game refuses changed nothing')
        s = self.open('more=on')
        bad, body = s.call('run_script', dict(code='''
way = [[5, 30], [9, 30], [9, 33]]
first = build(type="Wire", path=way, priority=8)
again = build(type="Wire", path=way)
branch = build(type="Wire", path=[[7, 30], [7, 32]])
rows = get_orders(actions=["build"], priorities=[8])["orders"]["rows"]
raise ValueError([[r["placed"], r["joined_existing"], r["skipped"]] for r in (first, again, branch)] + [len(rows)])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, '[[8, 0, 0], [0, 0, 8], [2, 1, 0], 8]', dict(build=2)), 'and neither did the same drag again')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'build']
        self.assertEqual(tool, build.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['required'], tool['inputSchema']['additionalProperties']),
                         ({'type', 'x', 'y', 'path', 'materials', 'orientation', 'priority', 'world'}, ['type'], False))
        self.assertFalse([t for t in self.open().server.session.tools if t['name'] == 'build_path'])
        for word in 'get_buildable', 'get_orders', 'bottom-left', 'warnings', '{"type":"Cot","x":100,"y":98}', '"path":[[100,98],[110,98],[110,105]]', 'joined_existing', 'canceled_with_blueprint':
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        """baseline-v1 has no build, and both keep build_cot."""
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertEqual(('build' in new['tools'], 'build_cot' in new['tools'], {'place', 'drag'} <= set(new['calls']), 'build' in new['bridge'].split('+')), (True, True, True, True))
        self.assertEqual(('build' in old['tools'], 'build_cot' in old['tools'], bool({'place', 'drag'} & set(old['calls'])), old['bridge']), (False, True, False, 'run-calls/1'))
        self.assertNotIn('build', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_build_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'build', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['build'] * 6 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        first, again, tile, world, bad, line, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:7])
        self.assertEqual((first['accepted'], first['materials'], list(first)), (True, ['Sandstone'], ['accepted', 'id', 'materials']))
        self.assertEqual(again, TAKEN)
        self.assertEqual((tile['id'] > first['id'], tile['materials'], tile['warnings']), (True, ['Granite'], ['Colony Lacks Skill']))
        self.assertEqual((world, bad), (dict(error='World unavailable'), dict(error="'Größe' " + OTHER)))
        self.assertEqual(line, dict(placed=5, joined_existing=0, skipped=0, materials=['Granite']))
        self.assertEqual(script, [True, False])
        self.assertEqual(done['toolCalls'][-1]['result'][0], 'Submitted')
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('place|1|Q290|-|5|-|108,206', log)
        self.assertIn('place|1|VGlsZQ|rotated_90|!|R3Jhbml0ZQ|101,206', log)
        self.assertIn('drag|1|VGlsZQ|-|5|R3Jhbml0ZQ|100,208;103,208;103,209', log)


if __name__ == '__main__':
    unittest.main()
