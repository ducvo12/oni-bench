"""get_buildable offline: the real server on game/BuildReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The menu is made up (stub/Menu.cs). This shows which entries come back, in which order, with which materials, ports and digits. That the reader takes
them from where the menu takes them is checked by game/contract.ps1. The real catalogue needs a live run.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from mapworld import World
from test_map import Session
from test_reader import build

import buildable        # noqa: E402  from agent/, which test_run added

# What a new colony has. In the plan the ladder comes before the printer, and the outlet before everything else.
START = [['Base', 'Wall Printer'], ['Base', 'Mini-Pod'], ['Base', 'Ladder'], ['Base', 'Tile'], ['Oxygen', 'Deodorizer'], ['Power', 'Battery'], ['Power', 'Coal Generator'], ['Power', 'Wire Bridge'],
         ['Power', 'Outlet'], ['Automation', 'Ribbon Bridge'], ['Automation', 'Ribbon Reader'], ['Automation', 'Selector']]
ORES = 'know=Metal,Aluminum,Cobaltite,Wolframite,IronOre,Cuprite'
GONE = dict(error='World unavailable')


class Catalogue(Session):
    """The made-up colony for the other tools, and the reader's program for get_buildable. It starts anew for each call and repeats the earlier steps."""

    def __init__(self, run, *steps):
        self.run, self.steps = run, ('menu=on', *steps)
        super().__init__(World())

    def answer(self, line):
        if not line.startswith('get_buildable|'):
            return super().answer(line)
        self.asked.append(line)
        code, lines = self.run('seen', *self.steps, line[4:])
        assert code == 0 and len(lines) == 2, lines
        self.reading = lines[1]
        file = f'buildable.{len(self.asked) + 1}'
        (self.folder / file).write_text(lines[1], encoding='utf-8')
        return file

    def ask(self, **given):
        """The tables of an answer"""
        result = self.raw('get_buildable', given)
        self.text = result['content'][0]['text']
        assert not result['isError'], (result, (self.folder / 'server.jsonl').read_text()[-600:])
        body = json.loads(self.text)
        full = given.get('details') or given.get('material_details')
        for name, table in body.items():
            assert table['rows'] and all(len(r) == len(table['fields']) for r in table['rows']), name
            assert table['fields'] == (buildable.TABLES[name] if full else buildable.LIST), name
        return body

    def list(self, **given):
        body = self.ask(**given)
        assert list(body) == ['buildings'] and body['buildings']['fields'] == ['category', 'type'], body
        return body['buildings']['rows']

    def table(self, name, *kinds, **given):
        """One table for some buildings, as dicts without the type"""
        body = self.ask(buildings=list(kinds), details=True, **given)
        return [{k: v for k, v in zip(body[name]['fields'], row) if k != 'type'} for row in body[name]['rows']] if name in body else None

    def no(self, given):
        result = self.raw('get_buildable', given)
        assert result['isError'], result
        return json.loads(result['content'][0]['text'])


class BuildableTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps):
        s = Catalogue(self.run_reader, *steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the menu

    def test_the_list(self):
        s = self.open()
        self.assertEqual(s.list(), START)
        self.assertEqual(s.list(details=False, material_details=False), START)
        self.assertEqual(s.asked, ['get_buildable|1|0'] * 2)

    def test_research(self):
        """Learned entries come at their place in the menu, and nothing before that tells of them."""
        s = self.open()
        before = s.list()
        s.steps += 'learn=Electrolyzer', 'learn=GlassTile', 'learn=Memory'
        after = s.list()
        self.assertEqual([r for r in after if r not in before], [['Base', 'Window Tile'], ['Oxygen', 'Electrolyzer'], ['Automation', 'Memory Toggle']])
        self.assertEqual([r for r in after if r in before], before)
        self.assertEqual(after[3:7], [['Base', 'Tile'], ['Base', 'Window Tile'], ['Oxygen', 'Deodorizer'], ['Oxygen', 'Electrolyzer']])
        s.steps += 'forget=Electrolyzer',
        self.assertNotIn(['Oxygen', 'Electrolyzer'], s.list(), 'nothing is remembered')

    def test_what_is_not_there(self):
        """Not unlocked, hidden, removed from the game and invented names give the same answer, with and without details, and the reading does not have them."""
        s = self.open()
        for name in 'Electrolyzer', 'Secret Tile', 'Old Tile', 'Rocket Platform', 'Basic Nosecone', 'Carbon Dioxide Engine', 'Invented':
            for more in {}, dict(details=True), dict(material_details=True), dict(categories=['Base']):
                self.assertEqual(s.no(dict(buildings=['Tile', name], **more)), dict(error=f'{name!r} is not a building in the construction menu now.'))
                self.assertNotIn(name, s.reading)
        for name in 'Rocketry', 'Radiation', 'Modules', 'Invented':
            self.assertEqual(s.no(dict(categories=[name])), dict(error=f'{name!r} is not a category in the construction menu now.'))
        s.ask(material_details=True)
        for text in s.text, s.reading:
            self.assertNotRegex(text, '(?i)electrolyzer|secret|old ?tile|nosecone|carbon|locked|research')

    def test_rocket_modules(self):
        """The engine is learned first, but without a platform there is no panel for it. The nosecones need no research."""
        s = self.open('learn=CO2Engine')
        self.assertEqual(s.list(), START)
        s.steps += 'learn=LaunchPad',
        self.assertEqual(s.list()[len(START):], [['Rocketry', 'Rocket Platform'], ['Modules', 'Carbon Dioxide Engine'], ['Modules', 'Solo Spacefarer Nosecone'], ['Modules', 'Basic Nosecone']])
        self.assertNotIn('Cartographic', s.reading, 'not unlocked')
        body = s.ask(categories=['modules'], details=True)
        self.assertEqual(body['rocket_modules']['rows'], [['Carbon Dioxide Engine', 'bottom', True, 3, 23, .03, 10], ['Solo Spacefarer Nosecone', 'top', True, 3, 0, 0, None],
                                                          ['Basic Nosecone', None, False, 2, 0, 0, None]])
        self.assertEqual([r[2] for r in body['buildings']['rows']], [None] * 3)
        self.assertEqual(body['buildings']['rows'][0][9], ['Must be built overlapping a RocketModule'])

    def test_dlc(self):
        s = self.open('learn=Reflector')
        self.assertIn(['Radiation', 'Radbolt Reflector'], s.list())
        s.steps += 'dlc=off',
        self.assertEqual(s.list(), [r for r in START if r[1] != 'Mini-Pod'])

    def test_sandbox(self):
        """The game itself unlocks everything then, but not what it hides or has removed."""
        s = self.open('sandbox=on')
        rows = s.list()
        self.assertEqual((len(rows), rows[-1]), (22, ['Modules', 'Cartographic Module']))
        self.assertNotIn('Secret', s.reading)
        self.assertEqual([r['material'] for r in s.table('materials', 'Ladder')], ['Sandstone', 'Granite'], 'also what is not discovered')

    # ---- filters

    def test_filters_add_up(self):
        s = self.open('learn=Electrolyzer')
        self.assertEqual(s.list(categories=['Oxygen']), [['Oxygen', 'Deodorizer'], ['Oxygen', 'Electrolyzer']])
        self.assertEqual(s.list(buildings=['Outlet', 'Ladder']), [['Base', 'Ladder'], ['Power', 'Outlet']], 'the order of the menu')
        both = s.list(categories=['Oxygen'], buildings=['Tile', 'Electrolyzer'])
        self.assertEqual(both, [['Base', 'Tile'], ['Oxygen', 'Deodorizer'], ['Oxygen', 'Electrolyzer']], 'once each')
        self.assertEqual(s.list(categories=['oxygen', 'Oxygen', 'OXYGEN'], buildings=['tile', 'Tile', 'electrolyzer']), both)
        self.assertEqual(s.list(buildings=['coal generator', 'Wire Bridge']), [['Power', 'Coal Generator'], ['Power', 'Wire Bridge']])
        self.assertEqual([r[:2] for r in s.ask(categories=['Oxygen'], buildings=['Tile'], details=True)['buildings']['rows']], both)
        self.assertEqual(s.no(dict(categories=['Tile'])), dict(error="'Tile' is not a category in the construction menu now."))
        self.assertEqual(s.no(dict(buildings=['Oxygen'])), dict(error="'Oxygen' is not a building in the construction menu now."))

    def test_invalid_requests(self):
        s = self.open()
        for given in ([1], 'all', dict(type='Tile'), dict(include_locked=True), dict(include_locked=False), dict(unlocked=True), dict(world='1'), dict(world=1.0), dict(world=True), dict(world=None),
                      dict(categories=[]), dict(categories='Base'), dict(categories=None), dict(buildings=[]), dict(buildings=[1]), dict(buildings='Tile'), dict(details=1), dict(details=None),
                      dict(material_details='yes'), dict(details=False, material_details=True), dict(world=0), dict(world=-1), dict(world=10000)):
            self.assertEqual(list(s.no(given)), ['error'], given)
        self.assertEqual(s.asked, [], 'refused before the game is asked')

    # ---- details

    def test_building(self):
        s = self.open('learn=Electrolyzer')
        self.assertEqual(s.table('buildings', 'Electrolyzer'), [dict(
            category='Oxygen', subcategory='Production', name='Electrolyzer', description='Makes Electrolyzer.', flavor='A Electrolyzer.', w=2, h=2, orientations=['neutral'],
            placement=['Must be built on solid ground'], power_use_w=120, power_generation_w=None, heat_dtu_per_s=1250, overheat_c=75, decor=-10, decor_radius=2)])
        self.assertEqual(s.table('details', 'Electrolyzer'), [dict(kind=k, inputs=i, text=t) for k, i, t in [
            ('requirement', None, 'Power: 120 W'), ('requirement', None, 'Duplicant operation'), ('requirement', 'Water', 'Water: 1 kg/s'), ('effect', None, 'Heat: +1.25 kDTU/s'),
            ('effect', 'Water', 'Oxygen: +888 g/s'), ('effect', 'Water', 'Hydrogen: +112 g/s'), ('building_type', None, 'Industrial Machinery')]])
        self.assertEqual([r['text'] for r in s.table('details', 'Deodorizer')], ['Sand: 133.3 g/s', 'Polluted Oxygen: 100 g/s', 'Oxygen: +90 g/s', 'Clay: +143.3 g/s'])
        self.assertIsNone(s.table('details', 'Ladder'), 'a table without rows is left out')

    def test_power_heat_and_rules(self):
        s = self.open()
        rows = {r['name']: r for r in s.table('buildings', 'Wall Printer', 'Mini-Pod', 'Battery', 'Coal Generator', 'Wire Bridge', 'Ladder')}
        self.assertEqual([rows['Coal Generator'][k] for k in ('power_use_w', 'power_generation_w', 'heat_dtu_per_s')], [None, 1200, None], 'the menu shows no cooling here')
        self.assertEqual([rows['Battery'][k] for k in ('power_generation_w', 'heat_dtu_per_s')], [None, 250])
        self.assertEqual((rows['Wall Printer']['placement'], rows['Wall Printer']['orientations']), (['Wall'], ['neutral', 'flipped_horizontally']))
        self.assertEqual(rows['Mini-Pod']['placement'], ['Cannot build inside rocket', 'Limit one per Planetoid'])
        self.assertEqual((rows['Ladder']['placement'], rows['Ladder']['subcategory'], rows['Wall Printer']['subcategory']), ([], 'Ladders', None))
        self.assertEqual(rows['Wire Bridge']['orientations'], ['neutral', 'rotated_90', 'rotated_180', 'rotated_270'])

    def test_ports(self):
        """Counted from the bottom-left tile, as the building stands before it is turned."""
        s = self.open(*('learn=' + n for n in ('Electrolyzer', 'Memory', 'Transformer', 'Reflector')))

        def ports(kind):
            return [tuple(p.values()) for p in s.table('ports', kind)]
        self.assertEqual(ports('Electrolyzer'), [('power', 'input', 1, 0, None, None), ('liquid', 'input', 0, 0, None, None), ('gas', 'output', 1, 1, None, None),
                                                 ('automation', 'input', 0, 1, False, 'Enable/Disable')])
        self.assertEqual(ports('Coal Generator'), [('power', 'output', 2, 0, None, None)], 'the origin is in the middle')
        self.assertEqual(ports('Battery'), [('power', 'bidirectional', 0, 0, None, None)])
        self.assertEqual(ports('Transformer'), [('power', 'input', 0, 1, None, None), ('power', 'output', 1, 0, None, None)])
        self.assertEqual(ports('Wire Bridge'), [('power', 'bidirectional', 0, 0, None, None), ('power', 'bidirectional', 2, 0, None, None)])
        self.assertEqual(ports('Ribbon Bridge'), [('automation', 'bidirectional', 0, 0, True, None), ('automation', 'bidirectional', 2, 0, True, None)])
        self.assertEqual(ports('Radbolt Reflector'), [('conveyor', 'input', 0, 0, None, None), ('radbolt', 'input', 0, 1, None, None), ('radbolt', 'output', 0, 1, None, None)])
        self.assertEqual(ports('Selector'), [('automation', 'input', 0, 0, False, None), ('automation', 'input', 0, 1, False, None), ('automation', 'input', 1, 0, False, 'Control'),
                                             ('automation', 'output', 2, 1, False, None)])
        # These start turned: the first orientation says so, and the ports are turned with it.
        self.assertEqual(ports('Memory Toggle'), [('automation', 'input', 0, 1, False, 'Set Port'), ('automation', 'input', 0, 0, False, 'Reset Port'), ('automation', 'output', 1, 1, False, 'Read Port')])
        self.assertEqual(ports('Ribbon Reader'), [('automation', 'input', 1, 0, True, 'Ribbon Input'), ('automation', 'output', 0, 0, False, 'Output')])
        self.assertEqual([r['orientations'][0] for r in s.table('buildings', 'Memory Toggle', 'Ribbon Reader')], ['rotated_180', 'rotated_90'])
        self.assertIsNone(s.table('ports', 'Tile'))

    # ---- materials

    def test_materials(self):
        """Every discovered choice in the order of the menu, with and without stock."""
        s = self.open(ORES, 'have=0,Cuprite,1234.6', 'have=0,IronOre,900', 'reserve=0,IronOre,200.7')
        self.assertEqual([tuple(r.values()) for r in s.table('materials', 'Battery')], [
            (1, 'Metal Ore', 'Wolframite', 200, 0, 'kg'), (1, 'Metal Ore', 'Copper Ore', 200, 1235, 'kg'), (1, 'Metal Ore', 'Iron Ore', 200, 699, 'kg'), (1, 'Metal Ore', 'Cobalt Ore', 200, 0, 'kg'),
            (1, 'Metal Ore', 'Aluminum Ore', 200, 0, 'kg')])
        self.assertEqual(s.list(), START, 'the same entries without enough of anything')

    def test_several_ingredients(self):
        s = self.open('know=Metal,Cuprite', 'know=BuildingFiber,Reed', 'have=0,Reed,3', 'have=0,Cuprite,1')
        self.assertEqual([tuple(r.values()) for r in s.table('materials', 'Mini-Pod')], [(1, 'Metal Ore', 'Copper Ore', 400, 1, 'kg'), (2, 'Fiber', 'Reed Fiber', 10, 3, 'units')])
        s.steps += 'learn=Transformer', 'know=BuildableRaw,Granite', 'learn=GlassTile'
        self.assertEqual([tuple(r.values()) for r in s.table('materials', 'Transformer')], [(1, 'Metal Ore or Raw Mineral', 'Copper Ore', 100, 1, 'kg'), (1, 'Metal Ore or Raw Mineral', 'Granite', 100, 0, 'kg')])
        self.assertEqual(s.table('materials', 'Window Tile')[0]['required'], .25)

    def test_undiscovered(self):
        s = self.open('know=Metal,Cuprite', 'have=0,IronOre,500')
        self.assertEqual([r['material'] for r in s.table('materials', 'Battery')], ['Copper Ore'])
        self.assertEqual([tuple(r.values()) for r in s.table('materials', 'Mini-Pod')][1], (2, 'Fiber', None, 10, None, 'units'))
        s.ask(material_details=True)
        for text in s.text, s.reading:
            self.assertNotRegex(text, 'Iron|Reed|Granite|Sandstone')

    def test_material_details(self):
        s = self.open(ORES, 'know=BuildingFiber,Reed', 'know=BuildableRaw,Granite')
        body = s.ask(buildings=['Mini-Pod'], material_details=True)
        self.assertEqual(list(body), ['buildings', 'materials', 'material_details', 'material_effects'])
        self.assertEqual(body['material_details']['rows'], [
            ['Wolframite', None, 15, .134, None, None], ['Copper Ore', 'Copper Ore is a conductive ore.', 4.5, .386, None, 10], ['Iron Ore', None, 4, .449, 0, None], ['Cobalt Ore', None, 4, .42, None, None],
            ['Aluminum Ore', None, 20.5, .91, None, None], ['Reed Fiber', None, None, None, None, 25]])
        self.assertIn(['Wolframite', 'High Thermal Conductivity'], body['material_effects']['rows'])
        self.assertIn(['Copper Ore', 'Decor: +10%'], body['material_effects']['rows'])
        self.assertNotIn('Granite', s.text, 'only what the chosen buildings can use')
        self.assertEqual(s.ask(buildings=['Ladder'], details=True, material_details=True)['material_details']['rows'], [['Granite', None, 3.39, .79, 15, 20]])
        self.assertNotIn('material_details', s.ask(buildings=['Ladder'], details=True))

    # ---- worlds, fog and state

    def test_worlds(self):
        there = ORES, 'have=0,Cuprite,1000', 'have=7,Cuprite,40', 'have=3,Cuprite,5'
        s = self.open(*there, 'discover=7@2')

        def held(**where):
            return next(r['available'] for r in s.table('materials', 'Battery', **where) if r['material'] == 'Copper Ore')
        self.assertEqual([held(), held(world=1), held(world=2)], [1005, 1005, 40], 'with the rocket that stands there, as in the menu')
        self.assertEqual(s.list(world=2), START, 'the entries are the same')
        self.assertEqual([s.no(dict(world=n)) for n in (3, 9999)], [GONE] * 2, 'another planetoid exists, but was not discovered')
        self.assertEqual([self.open(*there).no(dict(world=2, **more)) for more in ({}, dict(details=True), dict(buildings=['Invented']))], [GONE] * 3)
        s.server.save(dict(s.server.state(), world=2))
        self.assertEqual(held(), 40, 'the world of the map')
        s.steps += 'leave=7',
        self.assertEqual(s.no({}), GONE)
        self.assertEqual(held(world=1), 1005)

    def test_not_counted_yet(self):
        s = self.open(ORES, 'have=0,Cuprite,1000', 'uncounted=0')
        self.assertEqual({r['available'] for r in s.table('materials', 'Battery')}, {None})
        self.assertEqual(s.list(), START)

    def test_fog(self):
        """The menu does not depend on what is revealed, and no cell is read for it. The program fails if one is."""
        for depth in range(3):
            steps = 'menu=on', ORES, 'have=0,Cuprite,1000', f'buildable|1|{depth}'
            self.assertEqual(self.run_reader('seen', *steps)[1][1], self.run_reader('hidden', *steps)[1][1])

    def test_the_other_tools_keep_their_state(self):
        s = self.open('discover=7@2')
        s.ask()
        self.assertFalse((s.folder / 'map.state').exists(), 'nothing to save')
        s('oxygen', x=30, y=40, w=10, h=8)
        s.colony.alert('info', 'Research complete')
        before, view = s.saved(), s.view
        s.ask(world=2, material_details=True)
        s.no(dict(world=3))
        s.no(dict(buildings=['x']))
        self.assertEqual(s.saved(), before)
        s('oxygen')
        self.assertEqual(s.view, view)

    def test_a_reading_that_does_not_fit(self):
        s = self.open()
        for reading in dict(other=[]), dict(buildings=[dict(category='Base')]), dict(buildings=[dict(category='Base', type='Tile')]):
            (s.folder / 'buildable.9').write_text(json.dumps(reading))
            s.server.mail.ask = lambda line: 'buildable.9'
            self.assertEqual(s.no(dict(details=True)), dict(error='The construction menu is unavailable.'))

    def test_tool_description(self):
        s = self.open()
        tool = next(t for t in s.server.session.tools if t['name'] == 'get_buildable')
        self.assertIs(tool, buildable.TOOL)
        self.assertEqual(list(tool['inputSchema']['properties']), ['world', 'categories', 'buildings', 'details', 'material_details'])
        self.assertFalse(tool['inputSchema']['additionalProperties'])
        self.assertNotIn('maxItems', json.dumps(tool), 'no cap')
        self.assertNotIn('include_locked', json.dumps(tool))
        for name in buildable.TABLES:
            self.assertIn(f'`{name}`', tool['description'])


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_buildable_through_the_runner(self):
        """Rehearsal.exe with the profile, the real server and the real isolation of scripts. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'buildable', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_buildable'] * 5 + ['run_script', 'submit'])
        every, some, gone, bad, old, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:6])
        self.assertEqual((len(every['buildings']['rows']), every['buildings']['rows'][-1]), (91, ['Oxygen', 'Größe']))
        self.assertEqual([r[1] for r in some['buildings']['rows']], ['Tile3', 'Größe'])
        self.assertEqual(some['buildings']['rows'][0][4], 'Holds "|" €')
        self.assertEqual(some['material_details']['rows'][0], ['Copper Ore', None, 4.5, .386, None, 10])
        self.assertEqual(gone, GONE)
        self.assertEqual(bad, dict(error="'Steel Door' is not a building in the construction menu now."))
        self.assertEqual(old, dict(error="Unknown parameter 'include_locked'."))
        self.assertEqual(script, [['Größe'], {'Iron Ore': 0}, dict(error="'Steel Door' is not a building in the construction menu now.")])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('get_buildable|1|0|buildable.2', log)
        self.assertEqual([log.count(f'get_buildable|{n}|') for n in ('1|0', '2|2', '3|0', '1|1')], [3, 1, 1, 2])
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
