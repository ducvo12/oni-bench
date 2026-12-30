"""find offline: the real server on game/FindReader.cs, Identity.cs and the readers of the other tools, compiled with the stand-ins of stub/, then the whole
runner. ONI is not touched.

This shows what each kind contains, that nothing behind the fog enters an answer, a count or an order, and which objects take an ID. That the installed game
has what the reader uses is checked by game/build.ps1 and game/contract.ps1. Real things need a live run.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from test_inspect import Things
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import find             # noqa: E402

OBJECTS = [k for k in find.KINDS if k not in ('element', 'stored')]
HALL = 'place=Hall,10,54,4,3'               # x 10–13, y 54–56


class Search(Things):
    def answer(self, line):
        name, world, *rest = line.split('|')
        if name not in ('find', 'get_map'):
            return super().answer(line)
        self.asked.append(line)
        file = f'{name.removeprefix("get_")}.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line if name == 'find' else ','.join([world, *rest]))), encoding='utf-8')
        return file

    def find(self, kind, *query, **given):
        """The rows as dicts"""
        bad, body = self.call('find', dict(kind=kind, **(dict(query=list(query)) if query else {}), **given))
        assert not bad and set(body) <= {'total', 'results', 'incomplete'}, body
        self.body = body
        if 'results' not in body:
            assert body['total'] == 0, body
            return []
        assert body['results']['fields'] == find.FIELDS[kind] and len(body['results']['rows']) == min(body['total'], given.get('limit', body['total'])), body
        return [dict(zip(find.FIELDS[kind], row, strict=True)) for row in body['results']['rows']]

    def types(self, kind, *query, **given):
        return [r['type'] for r in self.find(kind, *query, **given)]

    def no(self, given):
        bad, body = self.call('find', given)
        assert bad and set(body) == {'error'}, body
        return body['error']

    def view(self, **given):
        bad, body = self.call('get_map', dict(given, anchor='bottom_left', overlays=['rooms']))
        assert not bad, body


class FindTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, steps=()):
        s = Search(self.run_reader, *known, steps=('works', 'orders', *steps))
        self.addCleanup(s.room.cleanup)
        return s

    # ---- what each kind contains

    def test_every_kind(self):
        s = self.open(steps=['relic=Old Desk,20,54,2,1', 'vent=Volcano,24,54,3,2'])
        want = dict(
            debris=[dict(type='Copper Ore', x=17, y=34, kg=300, count=None), dict(type='Copper Ore', x=17, y=34, kg=.0123, count=None), dict(type='Hatchling Egg', x=18, y=34, kg=2, count=1)],
            building=[dict(type='Storage Bin', x=1, y=40, w=1, h=1), dict(type='Workbench', x=3, y=34, w=2, h=2), dict(type='Cot', x=20, y=11, w=2, h=2), dict(type='Heavi-Watt Joint Plate', x=9, y=34, w=1, h=1)],
            utility=[dict(type='Wire', x=20, y=13, w=1, h=1), dict(type='Liquid Bridge', x=20, y=15, w=3, h=1), dict(type='Conveyor Rail', x=7, y=34, w=1, h=1), dict(type='Heavi-Watt Joint Plate', x=9, y=34, w=1, h=1)],
            plant=[dict(type='Mealwood', x=20, y=20, w=1, h=2), dict(type='Buried Muckroot', x=21, y=20, w=1, h=1)],
            critter=[dict(type='Stone Hatch', name=None, x=22, y=22), dict(type='Hatch', name=None, x=15, y=34)],
            geyser=[dict(type='Volcano', x=24, y=54, w=3, h=2)], feature=[dict(type='Old Desk', x=20, y=54, w=2, h=1)], duplicant=[dict(type='Duplicant', name='Ada', x=22, y=20)])
        self.assertEqual(list(want), OBJECTS)
        seen = {}
        for kind, some in want.items():
            with self.subTest(kind):
                rows = s.find(kind)
                self.assertNotIn('incomplete', s.body)
                there = [{k: v for k, v in r.items() if k != 'id'} for r in rows]
                for row in some:
                    self.assertIn(row, there)
                self.assertEqual(s.find(kind), rows)
                seen[kind] = {r['id'] for r in rows}
                self.assertEqual(len(seen[kind]), len(rows), 'every object once')
                # The same IDs and places as in the inspection
                got = {r['id']: (r['x'], r['y']) for table in (s.dupe if kind == 'duplicant' else s.ids)(*seen[kind]).values() for r in table if 'id' in r and 'x' in r}
                self.assertEqual(got, {r['id']: (r['x'], r['y']) for r in rows})
        self.assertEqual({(a, b) for a in seen for b in seen if a < b and seen[a] & seen[b]}, {('building', 'utility')})
        self.assertEqual({r['type'] for r in s.find('building') if r['id'] in seen['utility']}, {'Heavi-Watt Joint Plate'}, 'a joint plate is both')
        self.assertFalse({'Liquid Pump', 'Insulated Tile', 'Metal Tile'} & set(s.types('building')), 'no orders')

    def test_elements(self):
        s = self.open(steps=['fill=5,55,3,1,Water,900.04', 'fill=6,55,1,1,Cuprite,1.23456'])
        rock = s.find('element', 'sandstone')
        # The floor without the Obsidian at (2, 8) and the tiles that somebody built. The planned one at (22, 10) is still rock.
        want = [(x, y) for y in range(10, -1, -1) for x in range(30) if (x, y) not in ((2, 8), (20, 10), (28, 10))]
        self.assertEqual([(r['x'], r['y']) for r in rock], want, 'one row per tile, in reading order')
        self.assertEqual((s.body['total'], {r['type'] for r in rock}), (len(want), {'Sandstone'}))
        self.assertEqual(s.find('element', 'WATER', 'copper ore', 'Obsidian', ' Water '), [
            dict(type='Water', x=5, y=55, kg=900), dict(type='Copper Ore', x=6, y=55, kg=1.2346), dict(type='Water', x=7, y=55, kg=900), dict(type='Obsidian', x=2, y=8, kg=1)])
        self.assertEqual(s.find('element', 'Vacuum'), [dict(type='Vacuum', x=2, y=50, kg=0)])
        self.assertEqual((s.find('element', 'Stone'), s.body), ([], dict(total=0)), 'part of a name')
        self.assertEqual(s.saved()['last'], 0, 'a tile has no ID')

    def test_stored(self):
        s = self.open()
        rows = s.find('stored')
        holder, = {r['building_id'] for r in rows if r['type'] == 'Meal Lice'}
        self.assertEqual(s.ids(holder)['buildings'][0]['type'], 'Storage Bin')
        mine = [r for r in rows if r['building_id'] == holder]
        self.assertEqual(mine, [dict(building_id=holder, type=t['type'], x=1, y=40, kg=t['kg'], count=t['count']) for t in s.ids(holder)['storage']], 'what the inspection says, in its order')
        self.assertEqual(len(mine), 32)
        self.assertEqual([(r['type'], r['kg'], r['count']) for r in rows if (r['x'], r['y']) == (3, 34)], [('Radbolts', None, 12)])
        self.assertEqual(s.find('stored', 'good 7', 'Good 30'), [r for r in mine if r['type'] in ('Good 7', 'Good 30')])
        self.assertEqual(s.find('stored', 'Storage Bin'), [], 'the name of the item')
        self.assertNotIn((11, 34), {(r['x'], r['y']) for r in rows}, 'what waits at a construction site is not in a building')
        self.assertEqual(s.find('debris', 'Good 7'), [], 'not loose')
        fresh = self.open()
        self.assertEqual({r['building_id'] for r in fresh.find('stored', x=1, y=40, limit=5)}, {1})
        self.assertEqual((fresh.body['total'], fresh.saved()['last']), (len(rows), 1))

    def test_unreadable_storage(self):
        s = self.open(steps=['spoil=Storage Bin'])
        rows = s.find('stored')
        self.assertTrue(rows and s.body['incomplete'])
        self.assertNotIn((1, 40), {(r['x'], r['y']) for r in rows})
        self.assertEqual(json.loads((s.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()[-1])['faults'], ['stored: InvalidOperationException'])

    # ---- names

    def test_names(self):
        s = self.open(steps=['title=Workbench,Größe "2" €'])
        both = s.find('building', 'workbench', 'COT')
        self.assertEqual({r['type'] for r in both}, {'Workbench', 'Cot'})
        self.assertEqual(s.find('building', 'Cot', 'cot', ' C o t ', 'Workbench', 'Nothing'), both, 'a repeated name adds nothing')
        self.assertEqual(s.find('building', 'GRÖSSE "2" €'), [r for r in both if r['type'] == 'Workbench'], 'the name that the player gave')
        self.assertEqual(s.types('building', 'Storage Bin'), ['Storage Bin'])
        self.assertEqual(s.types('building', 'StorageBin'), ['Storage Bin'])
        self.assertEqual((s.types('building', 'Storage'), s.types('building', 'Wire'), s.types('utility', 'Cot'), s.types('critter', 'Hatc.*')), ([], [], [], []))
        self.assertEqual([r['name'] for r in s.find('duplicant', 'ADA')], ['Ada'])
        bitey, = s.find('critter', 'bitey')
        self.assertIn(bitey, s.find('critter', bitey['type']))

    # ---- order

    def test_only_names_that_the_player_sees(self):
        """Things of the same name share it, and one without a name says so. The game's own key for a thing is in no answer."""
        s = self.open(steps=['piece=SecretOne,Twin Lamp,5,27,1,1,1', 'piece=SecretTwo,Twin Lamp,7,27,1,1,1', 'piece=SecretThree,,9,27,1,1,1'])
        both = s.find('building', 'twin  LAMP')
        self.assertEqual([(r['type'], r['x']) for r in both], [('Twin Lamp', 5), ('Twin Lamp', 7)])
        self.assertEqual(len({r['id'] for r in both}), 2)
        nameless, = s.find('building', 'unnamed')
        self.assertEqual((nameless['type'], nameless['x']), ('unnamed', 9))
        self.assertEqual(s.find('building', 'SecretThree') + s.find('building', 'SecretOne'), [])
        bad, board = s.call('get_map', dict(x=5, y=27, w=5, h=1, anchor='bottom_left', overlays=['structures', 'materials.metal']))
        self.assertFalse(bad, board)
        for text in json.dumps(board), json.dumps(s.ids(nameless['id'], both[0]['id'])), json.dumps(s.call('get_configure', dict(ids=[nameless['id']]))):
            self.assertNotIn('Secret', text)
            self.assertTrue('unnamed' in text or 'error' in text, text)

    def test_radiation_has_its_own_letter(self):
        s = self.open(steps=['menu=on', 'piece=Reflector,Radbolt Reflector,5,27,1,1,1', 'piece=Odd,Odd Thing,6,27,1,1,1'])
        bad, body = s.call('get_map', dict(x=5, y=27, w=2, h=1, anchor='bottom_left', overlays=['structures']))
        self.assertFalse(bad, body)
        board, = body['boards']
        self.assertEqual((board['grid'][1].split()[-1], board['legend']['Y'], board['legend']['Z']), ('YZ', 'radiation', 'uncategorized'))

    def test_reading_order(self):
        s = self.open(steps=[HALL, 'place=Hut,2,55,1,1', 'place=Mast,1,53,1,4', 'fog=1,56,1,1'])
        self.assertEqual(s.types('building', 'Hall', 'Hut', 'Mast'), ['Hall', 'Mast', 'Hut'], 'by the first visible tile, not by the bottom-left one')
        for kind in OBJECTS:
            rows = [r for r in s.find(kind) if r.get('w', 1) == r.get('h', 1) == 1]
            self.assertEqual(rows, sorted(rows, key=lambda r: (-r['y'], r['x'], r['id'])), kind)

    def test_nearest_tile_of_a_large_building(self):
        near = dict(x=16, y=55)
        steps = [HALL, 'place=Hut,20,55,1,1', 'place=Shed,5,55,1,1']
        s = self.open(steps=steps)
        rows = s.find('building', 'Hall', 'Hut', **near)
        self.assertEqual([[r[k] for k in ('type', 'x', 'y', 'w', 'h')] for r in rows], [['Hall', 10, 54, 4, 3], ['Hut', 20, 55, 1, 1]], '3 tiles to its edge, but 6 to its corner')
        self.assertEqual(s.types('building', 'Hall', 'Hut', x=17, y=55), ['Hut', 'Hall'])
        # A hidden edge does not count.
        dark = self.open(steps=[*steps, 'fog=12,54,2,3'])
        self.assertEqual(dark.types('building', 'Hall', 'Hut', **near), ['Hut', 'Hall'])
        self.assertEqual(dark.find('building', 'Hall')[0]['w'], 4, 'one visible tile gives the footprint, as in get_map')
        # Nor does an edge outside the view, if only the view is searched.
        self.assertEqual(s.types('building', 'Hall', 'Shed', x=8, y=55), ['Hall', 'Shed'])
        s.view(x=0, y=50, w=12, h=8)
        self.assertEqual(s.types('building', 'Hall', 'Hut', **near, viewport_only=True), ['Hall'])
        s.view(x=0, y=55, w=25, h=1)
        self.assertEqual(s.types('building', 'Hall', 'Hut', x=17, y=54, viewport_only=True), ['Hut', 'Hall'])
        s.view(x=0, y=50, w=11, h=5)
        rows = s.find('building', 'Hall', 'Hut', 'Shed', **near, viewport_only=True)
        self.assertEqual([(r['type'], r['x'], r['y'], r['w'], r['h']) for r in rows], [('Hall', 10, 54, 4, 3)], 'the whole footprint of what is partly in view')

    def test_a_tile_out_of_view_does_not_count(self):
        s = self.open(steps=[HALL, 'place=Hut,20,55,1,1', 'place=Post,8,56,1,1'])
        self.assertEqual(s.types('building', 'Hall', 'Post', x=11, y=59), ['Hall', 'Post'])
        s.view(x=0, y=50, w=30, h=6)            # without the top row of the hall
        self.assertEqual(s.types('building', 'Hall', 'Hut', x=17, y=57), ['Hut', 'Hall'])
        s.view(x=0, y=50, w=11, h=8)
        self.assertEqual(s.types('building', 'Hall', 'Post', x=7, y=54, viewport_only=True), ['Post', 'Hall'])
        self.assertEqual(s.types('building', 'Hall', 'Hut', x=17, y=54), ['Hut', 'Hall'])

    def test_ties(self):
        s = self.open(steps=['place=East,14,55,1,1', 'place=West,10,55,1,1', 'place=South,12,53,1,1', 'place=North,12,57,1,1', 'place=Far,12,59,1,1'])
        names = 'East', 'West', 'South', 'North', 'Far'
        self.assertEqual(s.types('building', *names, x=12, y=55), ['North', 'West', 'East', 'South', 'Far'], 'reading order')
        self.assertEqual(s.types('building', *names, x=12, y=55, limit=2), ['North', 'West'])
        self.assertEqual([(r['x'], r['y']) for r in s.find('element', 'Oxygen', x=12, y=55, limit=5)], [(12, 55), (12, 56), (11, 55), (13, 55), (12, 54)])

    def test_objects_on_one_tile(self):
        s = self.open(steps=['fresh=Heap,5,56,1', 'fresh=Heap,5,56,2', 'fresh=Heap,5,56,3'])
        first, = s.find('debris', 'Heap', limit=1)
        rows = s.find('debris', 'Heap')
        self.assertEqual([r['id'] for r in rows], [1, 2, 3], 'the lower ID first, and none is joined with another')
        self.assertEqual(rows[0], first)
        self.assertEqual(s.find('debris', 'Heap', x=5, y=50), rows)
        # An object that already has an ID comes before one without.
        s.server.save(dict(s.saved(), ids={k: v for k, v in s.saved()['ids'].items() if v == 3}))
        self.assertEqual(s.find('debris', 'Heap', limit=1), [rows[2]])
        self.assertEqual([r['id'] for r in s.find('debris', 'Heap')], [3, 4, 5])

    # ---- counts, limits and IDs

    def test_limits(self):
        everything = self.open().find('building')
        for given in dict(), dict(x=3, y=41):
            s = self.open()
            two = s.find('building', limit=2, **given)
            self.assertEqual((s.body['total'], [r['id'] for r in two], s.saved()['last'], len(s.saved()['ids'])), (len(everything), [1, 2], 2, 2), 'no ID for what the limit leaves out')
            self.assertEqual(len(s.find('building', limit=10 ** 6, **given)), len(everything))
            rows = s.find('building', **given)
            self.assertEqual((rows[:2], [r['id'] for r in rows]), (two, list(range(1, len(everything) + 1))))
        s = self.open()
        s.view(x=0, y=30, w=12, h=12)
        last = s.saved()['last']
        some = s.find('building', viewport_only=True)
        self.assertTrue(0 < len(some) < len(everything))
        self.assertEqual((s.body['total'], s.saved()['last']), (len(some), last + len(some)), 'nor for what is out of view')
        self.assertEqual(s.find('building', 'Nothing'), [])
        self.assertEqual(s.saved()['last'], last + len(some))

    def test_the_same_ids_as_the_map(self):
        s = self.open()
        bad, body = s.call('get_map', dict(x=0, y=8, w=30, h=45, anchor='bottom_left', overlays=['structures', 'entities']))
        self.assertFalse(bad, body)
        for board, table, kinds in ('structures', 'buildings', ('building', 'feature', 'geyser')), ('structures', 'plants', ('plant',)), ('entities', 'entities', ('critter', 'duplicant')):
            shown, = [[dict(zip(['type' if f == 'species' else f for f in b[table]['fields']], r, strict=True)) for r in b[table]['rows']] for b in body['boards'] if b['name'] == board]
            found = {(r['id'], r['type'], r['x'], r['y']) for k in kinds for r in s.find(k)}
            self.assertGreater(len(shown), 1)
            self.assertLessEqual({(r['id'], r['type'], r['x'], r['y']) for r in shown}, found, board)

    # ---- fog, views and worlds

    def test_fog(self):
        """The same answers and IDs, whatever is behind the fog. The reader itself never looks at a hidden cell or thing: the stand-ins would tell."""
        for given in {}, dict(x=40, y=40), dict(x=40, y=40, limit=3):
            s, other = self.open(), self.open()
            other.run = lambda _, *steps: self.run_reader('hidden', *steps)
            for kind in find.KINDS:
                query = ['Sandstone', 'Oxygen', 'Copper Ore'] if kind == 'element' else []
                rows = s.find(kind, *query, **given)
                self.assertEqual((other.find(kind, *query, **given), other.body), (rows, s.body), kind)
                self.assertTrue(all(r['x'] < 30 for r in rows), kind)
                self.assertNotRegex(json.dumps(rows), 'Hidden|Secret')
            self.assertEqual(*([v if k != 'ids' else sorted(v.values()) for k, v in t.saved().items()] for t in (s, other)))
        for kind in find.KINDS:
            self.assertEqual((s.find(kind, 'Hidden Bin', 'Secret Good', 'Hidden Good', 'Secret Vent'), s.body), ([], dict(total=0)))

    def test_revealed_later(self):
        s = self.open()
        self.assertEqual(s.find('stored', 'Secret Good'), [])
        s.then('reveal=40,40,1,1')
        self.assertEqual([(r['type'], r['x'], r['y'], r['kg']) for r in s.find('stored', 'Secret Good')], [('Secret Good', 40, 40, 7)])
        s.then('fog=1,40,1,1')
        self.assertEqual(s.find('stored', 'Good 7'), [])

    def test_buried_features(self):
        """The ground covers the buried part of a ruin, as on the map."""
        s = self.open(steps=['relic=Old Desk,20,53,2,2', 'relic=Buried Desk,24,53,1,1', 'fill=20,53,2,1,SandStone,1000', 'fill=24,53,1,1,SandStone,1000'])
        self.assertEqual(s.types('feature', 'Old Desk', 'Buried Desk'), ['Old Desk'])
        s.view(x=0, y=50, w=30, h=4)
        self.assertEqual(s.find('feature', 'Old Desk', viewport_only=True), [], 'only the buried part is in view')
        self.assertEqual(len(s.find('element', 'Sandstone', viewport_only=True)), 3)

    def test_the_view_stays(self):
        s = self.open()
        s.view(x=0, y=30, w=20, h=12)
        s.did()
        before = s.saved()
        for kind in find.KINDS:
            for given in dict(viewport_only=True), dict(viewport_only=False, x=5, y=5):
                s.find(kind, *(['Oxygen'] if kind == 'element' else []), **given)
        after = s.saved()
        self.assertEqual((s.did(), after), ([], dict(before, ids=after['ids'], last=after['last'])))
        self.assertEqual(len(s.find('element', 'Oxygen', viewport_only=True)), 20 * 12)
        s.server.save(dict(after, views={'1': dict(x=5, y=45, w=4, h=2, anchor='center')}))
        self.assertEqual([(r['x'], r['y']) for r in s.find('element', 'Oxygen', viewport_only=True)], [(x, y) for y in (45, 44) for x in range(3, 7)], 'the anchor counts')

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,60,21', 'discover=5@9', 'fresh=Heap,110,15,1', 'fresh=Heap,66,15,1', 'fresh=Heap,5,55,1'])
        self.assertEqual(s.no(dict(kind='debris', world=3)), 'World unavailable')
        s.then('discover=7@20')
        self.assertEqual([[r['x'] for r in s.find('debris', 'Heap', **given)] for given in ({}, dict(world=2), dict(world=3), dict(world=1))], [[5], [110], [66], [5]])
        self.assertEqual({r['x'] for r in s.find('element', 'Sandstone', world=2)}, set(range(104, 124)))
        self.assertIn('no saved view', s.no(dict(kind='debris', world=2, viewport_only=True)))
        self.assertEqual(s.no(dict(kind='debris', world=4, viewport_only=True)), 'World unavailable')
        s.view(world=2, x=104, y=0, w=20, h=5)
        self.assertEqual((s.find('debris', 'Heap', viewport_only=True), [r['x'] for r in s.find('debris', 'Heap')]), ([], [110]), 'the world that get_map shows')
        s.find('debris', world=1)
        self.assertEqual(s.saved()['world'], 2)
        s.then('leave=5')
        self.assertEqual({s.no(dict(kind='debris', **given)) for given in ({}, dict(world=2), dict(world=0), dict(world=-1), dict(world=9999), dict(world=10 ** 9))}, {'World unavailable'})

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open()
        before = s.saved()
        for given in (dict(), dict(kind='order'), dict(kind='Debris'), dict(kind=None), dict(kind=['debris']), dict(kind=1), dict(query=['Water']), dict(kind='element'), dict(kind='element', query=[]), []):
            self.assertNotEqual(s.no(given), 'The search is unavailable.', given)
        for given in (dict(query=[]), dict(query='Water'), dict(query=['']), dict(query=['  ']), dict(query=[1]), dict(query=['Water', None]), dict(query=None), dict(world='1'), dict(world=True), dict(world=None),
                      dict(world=1.0), dict(viewport_only=1), dict(viewport_only='true'), dict(viewport_only=None), dict(x=1), dict(y=1), dict(x=1, y=None), dict(x=1.0, y=1), dict(x=True, y=1), dict(x='1', y=1),
                      dict(x=10 ** 8, y=1), dict(limit=0), dict(limit=-1), dict(limit=True), dict(limit=2.0), dict(limit='2'), dict(limit=None), dict(page=2)):
            self.assertNotEqual(s.no(dict(kind='debris', **given)), 'The search is unavailable.', given)
        self.assertEqual(s.no(dict(kind='debris', x=1)), 'x and y must be given together: y is missing.')
        self.assertEqual((s.asked, s.saved()), ([], before), 'refused before anything is looked up')
        self.assertTrue(s.find('debris', x=-50, y=9999999), 'the point can be anywhere')

    def test_in_a_script(self):
        s = self.open()
        self.assertEqual(s.find('critter', 'Nothing'), [])
        ok, text = s.server.inner('find', dict(kind='critter', query=['Stone Hatch']))
        self.assertEqual((ok, json.loads(text)), (True, dict(total=1, results=dict(fields=['id', 'type', 'name', 'x', 'y'], rows=[[1, 'Stone Hatch', None, 22, 22]]))))
        ok, text = s.server.inner('find', dict(kind='critter', world=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='World unavailable')))
        self.assertEqual(s.find('critter', 'Stone Hatch')[0]['id'], 1, 'and the ID is saved')

    def test_tool_description(self):
        tools = {t['name']: t for t in self.open().server.session.tools}
        self.assertEqual(tools['find'], find.TOOL)
        self.assertNotIn('list_buildings', tools)
        schema = tools['find']['inputSchema']
        self.assertEqual((set(schema['properties']), schema['required'], schema['additionalProperties']), ({'kind', 'query', 'world', 'viewport_only', 'x', 'y', 'limit'}, ['kind'], False))
        self.assertEqual(schema['properties']['kind']['enum'], 'element debris building utility plant critter geyser feature duplicant stored'.split())
        for word in [*find.KINDS, 'inspect_id', 'incomplete', 'total', *(c for columns in find.FIELDS.values() for c in columns)]:
            self.assertIn(word, tools['find']['description'])

    def test_profiles(self):
        """Only map-v1 has it."""
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertTrue('find' in new['tools'] and 'find' in new['calls'] and 'find' in new['bridge'].split('+'))
        self.assertNotIn('list_buildings', new['tools'])
        self.assertNotIn('find', json.dumps([old[k] for k in ('tools', 'calls', 'bridge', 'uses') if k in old]))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_find_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'find', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['find'] * (len(find.KINDS) + 5) + ['run_script', 'submit'])
        *kinds, near, view, other, bad, wrong, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:-1])
        for kind, body in zip(find.KINDS, kinds, strict=True):
            self.assertTrue(body == dict(total=0) or body['results']['fields'] == find.FIELDS[kind] and len(body['results']['rows']) == body['total'], (kind, body))
        everything = kinds[find.KINDS.index('building')]
        self.assertTrue(everything['total'] > 1 and kinds[0]['total'])
        self.assertEqual((near['total'], len(near['results']['rows'])), (everything['total'], 1))
        self.assertLessEqual(view['total'], near['total'])
        self.assertEqual((other, bad), (dict(total=0), dict(error='World unavailable')))
        self.assertIn('missing', wrong['error'])
        self.assertEqual(script, [near['total'], near['results']['rows'][0], dict(error='World unavailable')])
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
