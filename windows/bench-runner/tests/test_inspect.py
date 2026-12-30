"""inspect_cell, inspect_id and inspect_dupe offline: the real server on game/InspectReader.cs, compiled with the stand-ins of stub/, then the whole runner.

This shows what is found, left out and refused, and how it is written. That the names and formats are those of the game's own panels is checked by
game/contract.ps1 as far as it can be. The readings of a real colony need a live run.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from test_configure import Panels
from test_reader import build

import inspection       # noqa: E402  from agent/, which test_run added

ALL = inspection.FILTERS
GONE = 'object_unavailable'


class Things(Panels):
    """The stand-in colony with one of everything. No object has an ID before the first call, unless it is named."""

    def __init__(self, run, *known, steps=()):
        super().__init__(run)
        self.steps += ['things', *steps]
        self.keys = self.step('keys')
        self.steps.pop()
        state = dict(self.server.state(), ids={self.keys[name]: n for n, name in enumerate(known, 1)}, last=len(known))
        self.server.save(state)
        self.id = {name: n for n, name in enumerate(known, 1)}

    def answer(self, line):
        if not line.startswith('inspect_'):
            return super().answer(line)
        self.asked.append(line)
        file = f'inspect.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line)), encoding='utf-8')
        return file

    def then(self, *events):
        self.steps += events

    def ask(self, tool, /, **given):
        """The tables of an answer as lists of records."""
        bad, body = self.call(tool, given)
        assert not bad, body
        self.body = body
        return {name: [dict(zip(t['fields'], row, strict=True)) for row in t['rows']] if isinstance(t, dict) else t for name, t in body.items()}

    def cells(self, *cells, **given):
        return self.ask('inspect_cell', cells=[list(c) for c in cells], **given)

    def ids(self, *ids):
        return self.ask('inspect_id', ids=list(ids))

    def dupe(self, *ids):
        return self.ask('inspect_dupe', ids=list(ids))

    def error(self, tool, given):
        bad, body = self.call(tool, given)
        assert bad and set(body) <= {'error', 'message'}, body
        return body['error']


class InspectTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, steps=()):
        s = Things(self.run_reader, *known, steps=steps)
        self.addCleanup(s.room.cleanup)
        return s

    def have(self, record, **values):
        self.assertEqual({k: record[k] for k in values}, values)

    # ---- targets

    def test_cell_and_id_give_the_same(self):
        """Every kind of object, first by its tiles and then by the IDs from there."""
        s = self.open()
        places = [(1, 40), (3, 34), (4, 35), (7, 34), (8, 34), (9, 34), (11, 34), (13, 35), (15, 34), (17, 34), (18, 34), (20, 11), (20, 13), (21, 13), (20, 15), (22, 20), (20, 23), (9, 42), (24, 42)]
        for filters in *([name] for name in ALL if name not in ('environment', 'room')), ALL[1:-1]:
            with self.subTest(filters):
                first = s.cells(*places, filters=filters)
                ids = [r['id'] for name in ('buildings', 'utilities', 'duplicants', 'critters', 'plants', 'debris', 'orders') for r in first.get(name, [])]
                self.assertEqual(len(ids), len(set(ids)))
                before = s.saved()
                self.assertEqual(s.ids(*ids), first)
                self.assertEqual(s.ids(*reversed(ids)), first, 'whatever the order of the request')
                self.assertEqual(s.saved(), before, 'no new IDs')
        self.assertLessEqual({'ports', 'signals', 'circuits', 'contents', 'power', 'details', 'storage', 'configuration', 'materials', 'plant_conditions', 'egg_chances', 'diet', 'products', 'effects', 'vitals'}, set(first))

    def test_each_object_once(self):
        s = self.open()
        got = s.cells((3, 34), (4, 34), (3, 35), (4, 35), (3, 34), filters=['buildings', 'buildings'])
        self.assertEqual([r['type'] for r in got['buildings']], ['Workbench'])
        self.have(got['buildings'][0], x=3, y=34, w=2, h=2, world=1)
        self.assertEqual([r['type'] for r in got['storage']], ['Radbolts'])
        self.assertEqual(len(got['configuration']), 1)
        ground = s.cells((3, 34), (4, 34), (3, 34))['environment']
        self.assertEqual([(r['x'], r['y']) for r in ground], [(3, 34), (4, 34)])
        number = got['buildings'][0]['id']
        self.assertEqual(s.ids(number, number, number), got)
        self.assertEqual(s.asked[-1].count('o'), 1)

    def test_filters(self):
        s = self.open()
        got = s.cells((15, 34), (17, 34), (22, 20), filters=['debris'])
        self.assertEqual((set(got), s.saved()['last']), ({'debris'}, 2), 'what is filtered takes no ID')
        self.assertEqual(set(s.cells((15, 34), filters=['room', 'environment'])), {'environment', 'room'})
        everything = s.cells((22, 20))
        self.assertEqual(everything, s.cells((22, 20), filters=ALL))
        self.assertEqual(list(everything['duplicants'][0]), ['id', 'name', 'world', 'status', 'stress_pct', 'health', 'morale'])
        self.assertEqual(s.cells((2, 45), filters=ALL[1:-1]), {}, 'nothing there')
        plate = s.cells((9, 34), filters=['buildings'])
        self.assertEqual(plate, s.cells((9, 34), filters=['utilities']), 'a joint plate is both')
        self.assertEqual([r['type'] for r in plate['buildings']], ['Heavi-Watt Joint Plate'])

    def test_fog(self):
        s = self.open('Hidden Bin', 'Hidden Good', 'Secret Good', 'Good 3', 'Secret Vent')
        wall = [(x, y) for x in range(28, 45) for y in range(9, 26)] + [(36, 34), (40, 40), (40, 46)]
        got = s.cells(*wall)
        self.assertEqual({(e['x'], e['y'], e['error']) for e in got['errors']}, {(x, y, 'unrevealed') for x, y in wall if x >= 30})
        self.assertEqual({r['x'] for r in got['environment']}, {28, 29})
        self.assertNotRegex(json.dumps(got), 'Hidden|Secret')
        for bridge in got['utilities']:
            self.assertLessEqual(bridge['x'] + bridge['w'], 30, 'a clipped bridge')
        self.assertEqual({p['x'] for p in got['ports']} - {28, 29}, set())
        self.assertEqual([u['links'] for u in got['utilities'] if u['type'] == 'Liquid Pipe'], [''], 'the connection into the fog is absent')
        cot = got['buildings'][[b['type'] for b in got['buildings']].index('Cot')]
        self.have(cot, x=28, w=2)
        gone = s.ids(1, 2, 3, 4, 5)
        self.assertEqual(gone, dict(errors=[dict(id=n, error=GONE) for n in range(1, 6)]), 'hidden, or kept in something')
        # The same colony with other things behind the fog
        same = Things(self.run_reader)
        self.addCleanup(same.room.cleanup)
        same.run = lambda _, *steps: self.run_reader('hidden', *steps)
        places = [(x, y) for x in range(28, 34) for y in range(9, 26)]
        one, two = self.open().cells(*places), same.cells(*places)
        self.assertEqual(one, two)

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,21', 'discover=5@9', 'discover=7@2'])
        self.assertEqual([(r['type'], r['world']) for r in s.cells((80, 20), world=2)['buildings']], [('Cot', 2)])
        self.assertEqual([(r['type'], r['world']) for r in s.cells((110, 5), world=3)['debris']], [('Copper Ore', 3)])
        self.assertEqual(s.cells((80, 20))['errors'], [dict(x=80, y=20, error='out_of_bounds')], 'the current world is still home')
        self.assertEqual([(b['type'], b['world']) for b in s.ids(1, 2)['buildings']], [('Cot', 2)])
        self.assertEqual([d['world'] for d in s.ids(1, 2)['debris']], [3])
        s.server.save(dict(s.saved(), world=2))
        self.assertEqual([r['type'] for r in s.cells((80, 20))['buildings']], ['Cot'], 'now it is the other one')
        s.then('leave=5')
        self.assertEqual(s.ids(1, 2)['errors'], [dict(id=2, error=GONE)])
        for world in 3, 4, 9999, 10 ** 9, 0, -1:
            self.assertEqual(s.error('inspect_cell', dict(cells=[[80, 20]], world=world)), 'world_unavailable', world)
        self.assertEqual(s.saved()['world'], 2)
        self.assertEqual(s.saved()['views'], self.open().saved()['views'])

    # ---- requests

    def test_invalid_requests(self):
        """The whole request is refused before anything is looked up."""
        s = self.open('Storage Bin')
        before = s.saved()
        cell = [1, 40]
        for given, code in [
                ({}, 'empty_targets'), (dict(cells=[]), 'empty_targets'), (dict(cells=None), 'invalid_cell'), (dict(cells=cell), 'invalid_cell'), (dict(cells=[cell, [1]]), 'invalid_cell'),
                (dict(cells=[[1, 40, 2]]), 'invalid_cell'), (dict(cells=[[1.0, 40]]), 'invalid_cell'), (dict(cells=[[True, 40]]), 'invalid_cell'), (dict(cells=[dict(x=1, y=40)]), 'invalid_cell'),
                (dict(cells=['1,40']), 'invalid_cell'), (dict(cells=[cell], filters=[]), 'empty_filters'), (dict(cells=[cell], filters=['storage']), 'invalid_filter'),
                (dict(cells=[cell], filters=['buildings', 'configuration']), 'invalid_filter'), (dict(cells=[cell], filters='buildings'), 'invalid_filter'),
                (dict(cells=[cell], filters=[['buildings']]), 'invalid_filter'), (dict(cells=[cell], world='1'), 'invalid_parameter'), (dict(cells=[cell], world=True), 'invalid_parameter'),
                (dict(cells=[cell], world=None), 'invalid_parameter'), (dict(cells=[cell], radius=2), 'invalid_parameter'), (dict(cells=[cell], ids=[1]), 'invalid_parameter')]:
            self.assertEqual(s.error('inspect_cell', given), code, given)
        for tool in 'inspect_id', 'inspect_dupe':
            for given, code in [({}, 'empty_targets'), (dict(ids=[]), 'empty_targets'), (dict(ids=1), 'invalid_id'), (dict(ids=['1']), 'invalid_id'), (dict(ids=[1, 1.0]), 'invalid_id'),
                                (dict(ids=[True]), 'invalid_id'), (dict(ids=[None]), 'invalid_id'), (dict(ids=[1], filters=['buildings']), 'invalid_parameter'), (dict(ids=[1], world=1), 'invalid_parameter')]:
                self.assertEqual(s.error(tool, given), code, (tool, given))
        self.assertEqual((s.asked, s.saved()), ([], before))

    def test_mixed_targets(self):
        s = self.open('Storage Bin', 'Ada', 'Hidden Bin', 'Cot')
        far = 10 ** 30
        got = s.cells((99999999, 5), (1, 40), (50, 40), (-1, 3), (1, 40), (-1, 3), (far, -far), (5, 63), filters=['buildings'])
        self.assertEqual([b['type'] for b in got['buildings']], ['Storage Bin'])
        self.assertEqual(got['errors'], [dict(x=x, y=y, error=e) for x, y, e in ((99999999, 5, 'out_of_bounds'), (50, 40, 'unrevealed'), (-1, 3, 'out_of_bounds'), (far, -far, 'out_of_bounds'), (5, 63, 'out_of_bounds'))])
        self.assertEqual(s.cells((far, 1)), dict(errors=[dict(x=far, y=1, error='out_of_bounds')]))
        got = s.ids(77, 1, 3, 0, -5, far, 3)
        self.assertEqual((len(got['buildings']), got['errors']), (1, [dict(id=n, error=GONE) for n in (77, 3, 0, -5, far)]))
        self.assertNotIn('77', s.asked[-1])
        got = s.dupe(3, 1, 2, 77, 4)
        self.assertEqual([d['name'] for d in got['duplicants']], ['Ada'])
        self.assertEqual(got['errors'], [dict(id=3, error=GONE), dict(id=1, error='not_duplicant'), dict(id=77, error=GONE), dict(id=4, error='not_duplicant')], 'hidden comes first')
        asked = len(s.asked)
        self.assertEqual(s.dupe(77), dict(errors=[dict(id=77, error=GONE)]))
        self.assertEqual(len(s.asked), asked, 'an ID that was never given is not asked for')
        self.assertEqual(s.saved()['last'], 5, 'only the place that Ada is going to')
        self.assertEqual(list(s.body), ['errors'])

    # ---- IDs over time

    def test_stacks(self):
        """The same object keeps its ID when it shrinks, takes in another one, moves or comes back. A gone or new one never gets an old ID."""
        s = self.open(steps=['fresh=Pile A,2,45,300', 'fresh=Pile B,2,45,200'])
        both = s.cells((2, 45), filters=['debris'])['debris']
        self.assertEqual([(d['id'], d['type'], d['kg']) for d in both], [(1, 'Pile A', 300), (2, 'Pile B', 200)], 'two stacks as the game has them')
        s.then('weigh=Pile A,120')
        self.assertEqual([d['kg'] for d in s.ids(1, 2)['debris']], [120, 200])
        s.then('weigh=Pile A,320', 'gone=Pile B')
        merged = s.ids(1, 2)
        self.assertEqual(([(d['id'], d['kg']) for d in merged['debris']], merged['errors']), ([(1, 320)], [dict(id=2, error=GONE)]))
        s.then('move=Pile A,4,45')
        self.have(s.ids(1)['debris'][0], id=1, x=4, y=45)
        self.assertNotIn('debris', s.cells((2, 45)))
        s.then('store=Pile A')
        self.assertEqual(s.ids(1), dict(errors=[dict(id=1, error=GONE)]), 'stored, it has no record of its own')
        kept = s.cells((1, 40), filters=['buildings'])
        self.assertIn('Pile A', [i['type'] for i in kept['storage']])
        last = s.saved()['last']
        s.then('drop=Pile A', 'fresh=Pile C,4,45,20')
        self.assertEqual([(d['id'], d['type']) for d in s.cells((4, 45), filters=['debris'])['debris']], [(1, 'Pile A'), (last + 1, 'Pile C')])
        self.assertEqual(s.ids(2)['errors'], [dict(id=2, error=GONE)], 'retired')

    def test_new_ids_in_reading_order(self):
        s = self.open()
        got = s.cells((1, 40), (13, 34), (15, 34), (3, 34), (22, 20))
        self.assertEqual({r['type'] if 'type' in r else r['name']: r['id'] for t in ('buildings', 'plants', 'duplicants') for r in got[t]} | {c['name']: c['id'] for c in got['critters']},
                         {'Storage Bin': 1, 'Workbench': 2, 'Wild Name': 3, 'Bitey': 4, 'Hatch': 5, 'Ada': 6} )

    # ---- records

    def test_tiles(self):
        s = self.open()
        got = s.cells((2, 8), (3, 8), (20, 10), (2, 50), (3, 50), (20, 45), filters=['environment', 'room'])
        rock, sand, tile, space, air, _ = got['environment']
        self.assertEqual(rock, dict(x=2, y=8, element='Obsidian', state='solid', kg=1, temperature_c=26.9, germ_type=None, germ_count=0, breathability=None, hardness='Hard (150)',
                                    digging_skill='Superhard Digging', light_lux=0, decor=12.4, radiation_rads_per_cycle=0))
        self.have(sand, hardness='Hard (10)', digging_skill=None)
        self.have(tile, element='Sandstone', hardness=None)
        self.have(space, element='Vacuum', state='vacuum', kg=0, temperature_c=None, breathability=None)
        self.have(air, element='Oxygen', state='gas', breathability='Very Breathable', germ_type='Slimelung', germ_count=500)
        nowhere = dict(type=None, size=None, bonuses=None, requirements=None)
        self.assertEqual(got['room'][3], dict(x=2, y=50, **nowhere))
        room = dict(type='Barracks', size=48, bonuses=['Sleep: +1 Morale'], requirements=['Bed', 'Minimum size: 12 Tiles', 'Maximum size: 64 Tiles'])
        self.assertEqual([got['room'][n] for n in (2, 5)], [dict(x=20, y=10, **room), dict(x=20, y=45, **room)], 'repeated for each tile')

    def test_building(self):
        s = self.open('Storage Bin', steps=['store=Copper Ore'])
        got = s.ids(1)
        bin_ = got['buildings'][0]
        self.have(bin_, id=1, type='Storage Bin', name='Storage Bin', world=1, x=1, y=40, w=1, h=1, materials=['Copper Ore'], temperature_c=26.9, health=60, max_health=100, damage='Flooding',
                  enabled=True, operational=True, active=True, priority=5, assigned_to=None, users=[])
        self.assertEqual(bin_['status'], [f'Status {n}' for n in range(1, 16)], 'all of them')
        self.assertEqual([i['type'] for i in got['storage']], [f'Good {n}' for n in range(1, 32)] + ['Meal Lice', 'Copper Ore'], 'every stack, but nothing without mass')
        self.have(got['storage'][31], building_id=1, kg=2, count=None, germ_type='Food Poisoning', germ_count=12, kcal=1235, freshness='Fresh', freshness_pct=96)
        self.assertEqual(got['configuration'], [dict(building_id=1, name='Storage Bin', accepted=['Copper Ore'], sweep_only=False, capacity_kg=20000, enabled=True)])
        self.assertEqual(got['details'], [dict(building_id=1, kind='effect', text='Decor: -5')])
        self.assertNotIn('incomplete', got)

    def test_users_power_and_ports(self):
        s = self.open()
        got = s.cells((3, 34), filters=['buildings'])
        self.have(got['buildings'][0], assigned_to='unused', users=['Ada'])
        self.assertEqual(got['power'], [dict(building_id=1, role='consumer', watts=60, rated_w=120, stored_kj=None, capacity_kj=None)])
        self.assertEqual([(p['net'], p['role'], p['x'], p['y'], p['connected']) for p in got['ports']], [('power', 'input', 3, 34, True), ('automation', 'input', 4, 34, True)])
        self.assertEqual([(c['channel'], c['signal']) for c in got['signals']], [(1, 'green'), (2, 'red'), (3, 'green'), (4, 'red')])
        self.assertEqual(got['storage'][0]['count'], 12)
        battery = s.cells((20, 17), filters=['buildings'])['power'][0]
        self.have(battery, role='battery', stored_kj=.1, capacity_kj=10)
        s.then('break=Storage Bin')
        broken = s.cells((1, 40), filters=['buildings'])
        self.assertEqual((broken['incomplete'], len(broken['storage']), 'power' in broken), (True, 32, False), 'one part fails, the others are there')
        self.assertEqual(json.loads((s.folder / 'server.jsonl').read_text().splitlines()[-1])['faults'], ['power: InvalidOperationException'], 'the reason is for the operator')
        s = self.open()
        s.then('ruin=Workbench')
        got = s.cells((3, 34), (1, 40), filters=['buildings'])
        self.assertEqual((got['incomplete'], [b['name'] for b in got['buildings']]), (True, ['Storage Bin']), 'one that cannot be read at all does not hide the others')
        self.assertEqual((s.saved()['last'], 'ports' in got), (1, False), 'and takes no ID')

    def test_configuration_is_what_configure_takes(self):
        s = self.open('Door', 'Valve', 'Refinery', 'Bed', 'Farm Tile', 'Thermo Sensor', 'Broken Reader', 'Ada')
        s.call('configure', dict(id=1, settings=dict(door_state='open', default_access=dict(robots='neither'), access={'8': 'up', 'MorbRover': 'down'})))
        s.call('configure', dict(id=2, settings=dict(flow_rate=500)))
        s.call('configure', dict(id=4, settings=dict(owner=8)))
        s.call('configure', dict(id=5, settings=dict(plant='BasicPlant')))
        got = s.ids(1, 2, 4, 5, 6)
        rows = {r['building_id']: {k: v for k, v in r.items() if v is not None} for r in got['configuration']}
        self.have(rows[1], default_access=dict(duplicants='both', robots='neither'), access={'8': 'up', 'MorbRover': 'down'}, door_state='auto')
        self.have(rows[2], flow_rate=10000, flow_rate_unit='g/s')
        self.have(rows[4], owner=8)
        self.assertNotIn('plant', rows[5], 'nothing grows there yet')
        self.assertEqual([{k: v for k, v in r.items() if v is not None} for r in got['pending_configuration']],
                         [dict(building_id=1, door_state='open'), dict(building_id=2, flow_rate=500), dict(building_id=5, plant='BasicPlant')])
        self.have(rows[6], threshold=6.85, threshold_unit='°C', activate='below')
        self.assertIn(dict(building_id=6, kind='reading', text='26.9 C'), got['details'])
        self.assertEqual(list(got['configuration'][0])[0], 'building_id')
        self.assertEqual(s.saved()['last'], 8)
        self.assertNotIn('recipes', got)
        s.then('queue=a,-1', 'queue=d,0')
        got = s.ids(3)
        self.assertEqual(got['recipes'], [
            dict(building_id=3, recipe='Copper (Copper Ore)', queued='forever', progress_pct=None, ingredients=['100 kg Copper Ore'], products=['50 kg Copper'], seconds=40),
            dict(building_id=3, recipe='Iron', queued=0, progress_pct=50, ingredients=['100 kg Iron Ore'], products=['50 kg Iron'], seconds=40)])
        self.assertNotIn('recipes', got.get('configuration', [{}])[0])

    def test_lines(self):
        s = self.open()
        got = s.cells((20, 13), (21, 13), (7, 34), (8, 34), (20, 15), filters=['utilities'])
        self.assertEqual([(u['type'], u['net'], u['links']) for u in got['utilities']],
                         [('Conveyor Rail', 'conveyor', 'LR'), ('Automation Ribbon', 'automation', ''), ('Liquid Bridge', 'liquid', None), ('Wire', 'power', 'LR'), ('Liquid Pipe', 'liquid', 'R')])
        rail, ribbon, bridge, wire, pipe = (u['id'] for u in got['utilities'])
        self.assertEqual(got['contents'], [
            dict(building_id=rail, type='Copper Ore', kg=20, count=None, temperature_c=26.9, germ_type=None, germ_count=0),
            dict(building_id=pipe, type='Water', kg=1, count=None, temperature_c=20, germ_type='Slimelung', germ_count=77)])
        self.assertEqual([(c['building_id'], c['channel'], c['signal']) for c in got['signals']], [(ribbon, 1, 'green'), (ribbon, 2, 'red'), (ribbon, 3, 'red'), (ribbon, 4, 'red')])
        self.assertEqual(got['circuits'], [dict(building_id=wire, state='Strained', used_w=900, capacity_w=1000, potential_load_w=1200, generated_w=600, potential_generation_w=600, stored_kj=5)])
        self.assertEqual([(p['building_id'], p['role'], p['x'], p['direction']) for p in got['ports']], [(bridge, 'input', 20, 'right'), (bridge, 'output', 22, 'right')])

    def test_orders(self):
        s = self.open()
        got = s.cells((11, 34), filters=['buildings', 'orders'])
        self.assertEqual([b['type'] for b in got['buildings']], ['Tile'], 'the old tile and its replacement are two things')
        order = got['orders'][0]
        self.assertEqual({k: order[k] for k in order if k != 'id'}, dict(action='build', target='Metal Tile', world=1, x=11, y=34, w=1, h=1, orientation=None, priority=5, progress_pct=25,
                                                                         status=['Waiting for Copper Ore'], reachable=True, building_id=None, debris_id=None))
        self.assertNotEqual(order['id'], got['buildings'][0]['id'])
        self.assertEqual(got['materials'], [dict(order_id=order['id'], material='Copper Ore', requested_kg=100, delivered_kg=40), dict(order_id=order['id'], material='Sandstone', requested_kg=50, delivered_kg=0)])
        got = s.cells((20, 11), (17, 34), (22, 9), (20, 20), filters=['orders'])['orders']
        self.assertEqual({o['action']: (o['target'], o['status'], o['reachable'], o['progress_pct']) for o in got}, dict(
            deconstruct=('Cot', ['Deconstruction pending'], None, 0), sweep=('Copper Ore', [], False, None), dig=('Sandstone', [], None, 0), harvest=('Mealwood', [], None, 0)))
        sweep = next(o['id'] for o in got if o['action'] == 'sweep')
        self.assertEqual(set(s.ids(sweep)), {'orders'}, 'the order, not the stack')

    def test_plant(self):
        s = self.open('Wild Name')
        got = s.ids(1)
        self.assertEqual(got['plants'], [dict(
            id=1, type='Wild Name', world=1, x=13, y=34, w=1, h=2, species='BasicSingleHarvestPlant', variant='BasicSingleHarvestPlant (Bountiful)', mutations=['Bountiful'], wild=False, growth_pct=46,
            growing=False, harvest_ready=False, auto_harvest=True, wilting=True, wilting_causes=['Too cold', 'No water'], temperature_c=26.9, germ_type=None, germ_count=0, status=[],
            **{'yield': ['Mealwood Seed: 600 kcal']})])
        self.assertEqual([[c[k] for k in ('condition', 'met', 'value', 'min', 'max', 'unit', 'needs')] for c in got['plant_conditions']], [
            ['temperature', True, 26.9, 10, 30, '°C', None], ['pressure', False, .1235, .15, None, 'kg', None], ['atmosphere', True, 'Oxygen', None, None, None, ['Oxygen']],
            ['light', False, 0, None, None, 'lux', ['Light: 200 Lux']], ['irrigation', False, 10, None, None, 'kg per cycle', ['Water']],
            ['fertilization', True, 5, None, None, 'kg per cycle', ['Sandstone']], ['radiation', True, 0, 0, 2200, 'rads per cycle', None], ['working_planter', True, None, None, None, None, None]])
        wild = s.cells((20, 20), filters=['plants'])
        self.have(wild['plants'][0], wild=True, growth_pct=75, wilting=None, mutations=None)
        self.assertNotIn('plant_conditions', wild)

    def test_critter(self):
        s = self.open('Bitey')
        got = s.cells((15, 34), filters=['critters'])
        self.assertEqual([c['name'] for c in got['critters']], ['Bitey', 'Hatch'], 'two on one tile')
        got = s.ids(1)
        self.assertEqual(got['critters'], [dict(
            id=1, type='Hatch', name='Bitey', world=1, x=15, y=34, species='Hatches', variant='Hatch', stage='adult', wild=False, wildness_pct=0, health=25, max_health=100, age_cycles=12.3,
            lifespan_cycles=100, happiness=4, calories_kcal=350, max_calories_kcal=700, reproduction_pct=56, groomed=True, temperature_c=27.1, comfort_min_c=-5, comfort_max_c=60, germ_type=None, germ_count=0,
            status=['Groomed'])], 'not that it sleeps')
        self.assertNotIn('Sleeping', json.dumps(got))
        self.assertEqual([(e['egg'], e['chance_pct']) for e in got['egg_chances']], [('HatchEgg', 98), ('HatchHardEgg', 2)])
        self.assertEqual(got['diet'], [dict(id=1, eats=['Copper Ore', 'Sandstone'], kcal_per_kg=5, produces='Coal', conversion_pct=50)])
        self.assertEqual([(p['source'], p['product'], p['amount']) for p in got['products']], [('shearing', 'Copper Ore', '2 kg'), ('milking', 'Milk', '50 kg'), ('molting', 'Copper Ore', '5 kg'), ('butchering', 'Meat', '2 kg')])
        self.assertEqual(got['effects'], [dict(id=1, effect='Groomed', cause='A Duplicant brushed it', remaining_cycles=.5, modifiers=['+5 Happiness', '+1 Fun'])])
        self.assertEqual(got['vitals'], [dict(id=1, vital='Scale Growth', value='30 / 100')], 'the rest of the panel')

    def test_debris(self):
        s = self.open()
        ore, dust, egg = s.cells((17, 34), (18, 34), filters=['debris'])['debris']
        self.assertEqual(ore, dict(id=1, type='Copper Ore', world=1, x=17, y=34, kg=300, count=None, temperature_c=26.9, germ_type=None, germ_count=0, kcal=None, freshness=None, freshness_pct=None,
                                   incubation_pct=None, viability_pct=None, status=[]))
        self.assertEqual(dust['kg'], .0123)
        self.have(egg, type='Hatchling Egg', count=1, incubation_pct=40, viability_pct=90)

    def test_duplicant(self):
        s = self.open('Ada', 'Workbench')
        got = s.dupe(1)
        self.assertEqual(got['duplicants'], [dict(
            id=1, name='Ada', world=1, x=22, y=20, activity='Digging', status=['Digging', 'Hungry', 'Full Belly'], chore='Dig', destination='Workbench', destination_id=2, destination_x=3, destination_y=34,
            stress_pct=12, health=89, max_health=100, health_state='Minor', calories_kcal=2346, max_calories_kcal=4000, breath_pct=80, bladder_pct=33, stamina_pct=71, body_temperature_c=37, morale=7,
            required_morale=5, skill_points=2, skills=['Hard Digging'], interests=['Digging'], traits=['Mole Hands', 'Loud Sleeper'], schedule='Default', schedule_block='Work')])
        self.assertEqual([(m['kind'], m['source'], m['value']) for m in got['morale']], [('current', 'Mess Hall', '+3'), ('current', 'Barracks', '+4'), ('required', 'Hard Digging', '+1')])
        self.assertEqual(got['attributes'], [dict(id=1, attribute='Excavation', level=10, value=9)], 'not the internal one')
        self.assertEqual(got['attribute_modifiers'], [dict(id=1, attribute='Excavation', source='Mole Hands', value='+3')])
        self.assertEqual(got['effects'], [dict(id=1, effect='Full Belly', cause='Ate well', remaining_cycles=None, modifiers=[])])
        self.assertEqual([[c[k] for k in ('kind', 'condition', 'severity', 'cause', 'remaining_cycles')] for c in got['health_conditions']],
                         [['disease', 'Food Poisoning', 'major', 'Bad food', 1.5], ['injury', 'Sore Back', 'minor', '', .1]])
        self.assertEqual(got['equipment'], [dict(id=1, slot='Suit', item='Atmo Suit', durability_pct=62, oxygen_pct=50, fuel_pct=25, battery_pct=75),
                                            dict(id=1, slot='Clothing', item='Snazzy Suit', durability_pct=None, oxygen_pct=None, fuel_pct=None, battery_pct=None)])
        self.assertEqual(got['vitals'], [dict(id=1, vital='Toxicity', value='2 / 100')])
        self.assertNotIn('666', json.dumps(got))
        for step, place in ('fetch=Hatchling Egg', 'Hatchling Egg'), ('fetch=Good 3', 'Storage Bin'), ('deliver=Hatchling Egg', 'Storage Bin'), ('fetch=Secret Good', None), ('fetch=Hidden Good', None):
            s.then(step)
            self.have(s.dupe(1)['duplicants'][0], destination=place)
        last = s.saved()['last']
        s.then('aim=Hidden Bin')
        lost = s.dupe(1)
        self.have(lost['duplicants'][0], chore='Dig', destination=None, destination_id=None, destination_x=None, destination_y=None)
        self.assertEqual((s.saved()['last'], 'Hidden' in json.dumps(lost)), (last, False))
        self.assertEqual(list(s.ids(1)), ['duplicants'])
        self.assertEqual(s.body['duplicants']['fields'], ['id', 'name', 'world', 'status', 'stress_pct', 'health', 'morale'])

    def test_nothing_is_changed(self):
        s = self.open()
        s.did()
        s.cells(*((x, y) for x in range(30) for y in range(8, 48)))
        self.assertEqual(s.did(), [])

    def test_tool_descriptions(self):
        tools = [t for t in self.open().server.session.tools if t['name'].startswith('inspect_')]
        self.assertEqual(tools, inspection.TOOLS)
        cell, by_id, dupe = tools
        self.assertEqual(cell['inputSchema']['properties']['filters']['items']['enum'], ALL)
        self.assertNotIn('filters', by_id['inputSchema']['properties'])
        for tool in tools:
            self.assertFalse(tool['inputSchema']['additionalProperties'])
            self.assertNotRegex(json.dumps(tool['inputSchema']['properties']), r'"maxItems": (?!2\b)', 'no cap')
        for code in 'unrevealed', 'out_of_bounds', 'empty_targets', 'invalid_cell', 'invalid_filter', 'empty_filters', 'world_unavailable', 'invalid_parameter':
            self.assertIn(code, cell['description'])
        for tool, more in (by_id, 'inspect_dupe'), (dupe, 'not_duplicant'):
            for code in 'object_unavailable', 'empty_targets', 'invalid_id', 'invalid_parameter', more:
                self.assertIn(code, tool['description'])
        for table in inspection.FIELDS:
            self.assertTrue(any(table in t['description'] for t in tools), table)


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_inspect_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'inspect', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_map', 'inspect_cell', 'inspect_id', 'inspect_dupe', 'inspect_cell', 'inspect_cell', 'inspect_id', 'submit'])
        _, cell, by_id, dupe, large, bad, gone = (json.loads(c['result'][0]) for c in done['toolCalls'][:7])
        self.assertEqual(cell, dict(environment=dict(fields=inspection.FIELDS['environment'], rows=[[100, 49, 'Oxygen', 'gas', 1.8, 20, None, 0, 'Breathable', None, None, 0, 0, None]])))
        self.assertEqual(by_id['debris']['rows'][0][:2], [1, 'Größe'])
        self.assertEqual(dupe['errors']['rows'], [[1, 'not_duplicant']])
        self.assertEqual(len(large['environment']['rows']), 2000, 'no limit on the way')
        self.assertEqual(bad, dict(error='world_unavailable'))
        self.assertEqual(gone, dict(errors=dict(fields=['id', 'error'], rows=[[9999, GONE]])))
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertEqual((log.count('inspect_cell|'), log.count('inspect_id|'), log.count('inspect_dupe|')), (3, 1, 1), 'the unknown ID never became a call')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
