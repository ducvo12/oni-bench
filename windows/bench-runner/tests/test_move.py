"""move_to of map-v1 offline: the real server on game/MoveOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in game (stub/Move.cs) gives duplicants a target and items a mark with a marker at the destination, as traced in the installed one, and refuses what the
caller should have asked first. That the installed game does so is checked by game/contract.ps1. Whether somebody arrives needs a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_priority import Ranks
from test_reader import build
from test_sweep import Sweeps

import config           # noqa: E402  from agent/, which test_run added
import dig              # noqa: E402
import move             # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether something was ordered.')
GONE, OTHER, FIXED, DOWN, AWAY = move.REASONS['dupe_ids']


def done(accepted=0, **errors):
    return dict(accepted=accepted, **errors)


def ore(name, x, y, kind='Cuprite'):
    return f'ore={kind},{name},{x},{y}'


def walker(name, x, y):
    return f'walker={name},{x},{y}'


class Moves(Sweeps, Ranks):
    """World 1 of test_cancel.py. What these tests put there stands or lies at x 0-14, y 25-30, where nothing else is."""

    def answer(self, line):
        if not line.startswith('move_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'move.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def move(self, kind, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('move_to', dict({f'{kind}_ids': list(ids)}, **given))
        assert not bad and list(body) in (['accepted'], ['accepted', 'errors']), body
        if 'errors' in body:
            assert body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def look_at(self, what):
        """What the stand-in has, which is no step of its own"""
        got = self.step(what)
        self.steps.pop()
        return got

    def goals(self, *names):
        return self.look_at('goals=' + ';'.join(names))

    def markers(self):
        """The tile of each marker to its priority and its items"""
        got = self.look_at('markers=on')
        assert len({(x, y) for x, y, *_ in got}) == len(got), got
        return {(x, y): (level, items) for x, y, level, items in got}

    def did(self):
        return self.look_at('did')

    def who(self, x, y):
        return {r['name']: r['id'] for r in self.cells((x, y), filters=['duplicants']).get('duplicants', [])}

    def hauls(self, **given):
        """The orders of items by the name of the item: the ID, the tile and the priority"""
        return {r['target']: (r['id'], r['x'], r['y'], r['priority']) for r in self.list(actions=['move_to'], **given)}


class MoveTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Moves(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- duplicants

    def test_the_examples_of_the_design(self):
        known = {f'o{n}': n for n in (1, 2, 3, 42, 57)}
        wanted = move.settle({"dupe_ids": [1, 2, 3], "x": 105, "y": 98})
        self.assertEqual(move.call(wanted, 1, known), 'move_dupes|1|105|98|o1;o2;o3')
        self.assertEqual(json.dumps(move.render(wanted, dict(accepted=2, refused=[['o3', 'unreachable']], faults=[]), known), separators=(',', ':')),
                         '{"accepted":2,"errors":{"fields":["id","reason"],"rows":[[3,"unreachable"]]}}')
        wanted = move.settle({"debris_ids": [42, 57], "x": 105, "y": 98, "priority": 7})
        self.assertEqual(move.call(wanted, 1, known), 'move_debris|1|105|98|o42;o57|7')
        self.assertEqual(move.call(move.settle(dict(debris_ids=[42], x=1, y=2, world=3)), 1, known), 'move_debris|3|1|2|o42|5')

    def test_duplicants(self):
        s = self.open(steps=[walker('Mae', 3, 25), walker('Bo', 4, 25), walker('Cy', 5, 25), 'apart=Bo,9,28'])
        ids = {**s.who(3, 25), **s.who(4, 25), **s.who(5, 25)}
        orders = s.all()
        before = s.saved()
        self.assertEqual(s.move('dupe', ids['Mae'], ids['Bo'], ids['Mae'], x=9, y=28), done(1, errors={ids['Bo']: AWAY}), 'each once, and the others go')
        self.assertEqual(s.goals('Mae', 'Bo', 'Cy'), [[9, 28], None, None])
        self.assertEqual(s.saved(), before, 'no ID, and the world and the view stay')
        self.assertEqual((s.all(), s.markers()), (orders, {}), 'no order')
        self.assertEqual(s.who(3, 25), dict(Mae=ids['Mae']), 'nobody has moved yet')

    def test_another_target(self):
        """The game puts a target in the place of the one before."""
        s = self.open(steps=[walker('Mae', 3, 25)])
        mae = s.who(3, 25)['Mae']
        for x in 9, 11, 11:
            self.assertEqual(s.move('dupe', mae, x=x, y=28), done(1))
            self.assertEqual(s.goals('Mae'), [[x, 28]])
        self.assertEqual([d for d in s.did() if 'Mae' in d], ['send Mae 9,28', 'send Mae 11,28', 'send Mae 11,28'])
        s.then('apart=Mae,12,28')
        self.assertEqual(s.move('dupe', mae, x=12, y=28), done(errors={mae: AWAY}))
        self.assertEqual(s.goals('Mae'), [[11, 28]], 'a refused one changes nothing')

    def test_who_cannot_be_sent(self):
        s = self.open(steps=[*(walker(n, 3, 25) for n in ('Mae', 'Bo', 'Cy', 'Di')), ore('Ore', 5, 27), 'down=Bo', 'barred=Cy'])
        ids, item = s.who(3, 25), s.at(5, 27)['Ore']
        hatch, = s.cells((22, 22), filters=['critters'])['critters']
        s.then('gone=Di')
        self.assertEqual(s.move('dupe', *ids.values(), item, hatch['id'], 9999, -1, x=9, y=28),
                         done(1, errors={ids['Bo']: DOWN, ids['Cy']: FIXED, ids['Di']: GONE, item: OTHER, hatch['id']: OTHER, 9999: GONE, -1: GONE}))
        self.assertEqual(s.goals('Mae', 'Bo', 'Cy'), [[9, 28], None, None])
        s.then('up=Bo')
        self.assertEqual(s.move('dupe', ids['Bo'], x=9, y=28), done(1))

    def test_a_solid_tile(self):
        s = self.open(steps=[walker('Mae', 3, 25), ore('Ore', 5, 27)])
        mae, item = s.who(3, 25)['Mae'], s.at(5, 27)['Ore']
        self.assertEqual(s.move('dupe', mae, x=9, y=5), done(errors={mae: AWAY}))
        self.assertEqual(s.move('debris', item, x=9, y=5), done(errors={item: AWAY}))
        self.assertEqual((s.goals('Mae'), s.markers()), ([None], {}), 'and no other tile instead')

    # ---- loose items

    def test_items(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 5, 27, 'Sand'), ore('Clay', 6, 27)])
        items = {**s.at(5, 27), **s.at(6, 27)}
        before = s.saved()
        self.assertEqual(s.move('debris', items['Ore'], items['Clay'], items['Ore'], x=9, y=28, priority=7), done(2))
        self.assertEqual(s.saved(), before, 'no ID before somebody reads an order')
        self.assertEqual(s.markers(), {(9, 28): (7, ['Ore', 'Clay'])}, 'one marker for both')
        got = s.hauls()
        self.assertEqual({n: r[1:] for n, r in got.items()}, dict(Ore=(9, 28, 7), Clay=(9, 28, 7)))
        self.assertEqual(len({*items.values(), *(r[0] for r in got.values())}), 5, 'orders and items have IDs of their own')
        self.assertEqual({**s.at(5, 27), **s.at(6, 27)}, items, 'they lie where they were')

    def test_priorities(self):
        for given, wanted in ({}, 5), (dict(priority=1), 1), (dict(priority=9), 9), (dict(priority='!'), '!'):
            s = self.open(steps=[ore('Ore', 5, 27)])
            self.assertEqual(s.move('debris', s.at(5, 27)['Ore'], x=9, y=28, **given), done(1))
            self.assertEqual(s.hauls()['Ore'][3], wanted)

    def test_a_destination_has_one_priority(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27), 'haul=Ore,9,28'])
        self.assertEqual(s.move('debris', s.at(6, 27)['Sand'], x=9, y=28, priority=8), done(1))
        self.assertEqual({n: r[3] for n, r in s.hauls().items()}, dict(Ore=8, Sand=8), 'also for what the player ordered before')

    def test_the_same_destination_again(self):
        s = self.open(steps=[ore('Ore', 5, 27)])
        item = s.at(5, 27)['Ore']
        s.move('debris', item, x=9, y=28, priority=7)
        first = s.hauls()['Ore']
        self.assertEqual(s.move('debris', item, x=9, y=28), done(1))
        self.assertEqual(s.hauls()['Ore'], (first[0], 9, 28, 5), 'the same order with the priority of this call')
        self.assertEqual([d for d in s.did() if 'haul' in d], ['haul Ore 9,28'])

    def test_another_destination(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27)])
        item, other = s.at(5, 27)['Ore'], s.at(6, 27)['Sand']
        s.move('debris', item, other, x=9, y=28, priority=7)
        first = s.hauls()
        self.assertEqual(s.move('debris', item, x=11, y=28, priority=3), done(1))
        got = s.hauls()
        self.assertEqual((got['Ore'][1:], got['Sand']), ((11, 28, 3), first['Sand']), 'the other one keeps its order')
        self.assertNotIn(got['Ore'][0], [first['Ore'][0], first['Sand'][0], item, other], 'a new order')
        self.assertTrue(s.gone(first['Ore'][0]))
        self.assertEqual(s.markers(), {(9, 28): (7, ['Sand']), (11, 28): (3, ['Ore'])})
        self.assertEqual(s.move('debris', item, x=11, y=5), done(errors={item: AWAY}))
        self.assertEqual(s.hauls(), got, 'a refused destination takes nothing back')
        self.assertEqual([d for d in s.did() if 'haul' in d], ['haul Ore 9,28', 'haul Sand 9,28', 'cancel haul Ore', 'haul Ore 11,28'])

    def test_what_cannot_be_brought(self):
        s = self.open(steps=[*(ore(n, 5, 27) for n in ('Ore', 'Tied', 'Buried', 'Kept')), 'lump=Cuprite,Fixed,5,27', walker('Mae', 3, 25), 'tied=Tied', 'haul=Ore,9,28'])
        ids, mae, order = s.at(5, 27), s.who(3, 25)['Mae'], s.hauls()['Ore'][0]
        hatch, = s.cells((22, 22), filters=['critters'])['critters']
        s.then('buried=Buried', 'store=Kept')
        self.assertEqual(s.move('debris', *ids.values(), mae, order, hatch['id'], 9999, HUGE, x=9, y=28),
                         done(1, errors={ids['Tied']: FIXED, ids['Fixed']: FIXED, ids['Buried']: GONE, ids['Kept']: GONE, mae: GONE, order: GONE, hatch['id']: GONE, 9999: GONE, HUGE: GONE}))
        self.assertEqual(set(s.hauls()), {'Ore'})

    def test_a_sweep_is_over(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 5, 27), ore('Clay', 6, 27)])
        self.assertEqual(s.sweep(x=5, y=27, w=2)['marked'], 3)
        self.assertEqual(s.move('debris', s.at(5, 27)['Ore'], x=9, y=28), done(1))
        self.assertEqual((set(s.marks()), set(s.hauls())), ({'Clay'}, {'Ore'}), 'as in the game, for the whole pile')

    def test_the_marker_takes_its_time(self):
        steps = [ore(f'Ore {n}', n, 27) for n in range(5)]
        for frames in 0, 1, 5:
            s = self.open(steps=[*steps, f'spawn={frames}'])
            self.assertEqual(s.move('debris', *(s.at(n, 27)[f'Ore {n}'] for n in range(5)), x=9, y=28, priority=6), done(5))
            self.assertEqual(s.markers(), {(9, 28): (6, [f'Ore {n}' for n in range(5)])}, 'never two')
        s = self.open(steps=[*steps, 'spawn=99'])
        self.assertEqual(s.call('move_to', dict(debris_ids=[s.at(0, 27)['Ore 0']], x=9, y=28)), (True, FAILED))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    def test_a_part_of_a_stack(self):
        """Who can carry only a part of a stack takes that away as another item. The order of the rest stays."""
        s = self.open(steps=[ore('Ore', 5, 27)])
        s.move('debris', s.at(5, 27)['Ore'], x=9, y=28)
        first = s.hauls()['Ore']
        s.then('take=Ore,Handful')
        got = s.hauls()
        self.assertEqual((got['Ore'], got['Handful'][1:]), (first, (9, 28, 5)))
        self.assertNotEqual(got['Handful'][0], first[0])
        row, = s.ids(got['Handful'][0])['orders']
        self.assertEqual(s.ids(row['debris_id']), dict(errors=[dict(id=row['debris_id'], error=GONE)]), 'it lies nowhere now')
        self.assertEqual(s.cancel(got['Handful'][0]), dict(cancelled=1, actions=dict(move_to=1)), 'the player can still take it back at the marker')
        self.assertEqual(s.hauls(), dict(Ore=first))

    # ---- the other tools

    def test_inspection_and_map(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27)])
        ids = {**s.at(5, 27), **s.at(6, 27)}
        s.move('debris', ids['Ore'], x=9, y=28, priority=7)
        order = s.hauls()['Ore'][0]
        row, = s.ids(order)['orders']
        self.assertEqual({k: row[k] for k in ('id', 'action', 'target', 'world', 'x', 'y', 'w', 'h', 'priority', 'status', 'debris_id', 'building_id')},
                         dict(id=order, action='move_to', target='Ore', world=1, x=9, y=28, w=1, h=1, priority=7, status=['Pending Move'], debris_id=ids['Ore'], building_id=None))
        self.assertEqual(s.cells((9, 28), filters=['orders'])['orders'], [row], 'it is at the destination')
        self.assertNotIn('orders', s.cells((5, 27)))
        self.assertEqual(set(s.cells((9, 28))) & {'debris', 'buildings', 'orders'}, {'orders'}, 'the marker is nothing else')

        def board():
            bad, body = s.call('get_map', dict(x=9, y=28, w=3, h=1, overlays=['orders', 'priorities.orders']))
            self.assertFalse(bad, body)
            return body['boards']
        first, levels = board()
        self.assertEqual(first['legend']['V'], 'move to')
        self.assertIn('7', levels['legend'])
        s.move('debris', ids['Sand'], x=9, y=28, priority=7)
        self.assertIn('*', board()[0]['legend'], 'several')
        self.assertEqual({r['target'] for r in s.list(actions=['move_to'], priorities=[7], targets=['sand'])}, {'Sand'})

    def test_cancel(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27), ore('Clay', 7, 27)])
        items = {**s.at(5, 27), **s.at(6, 27), **s.at(7, 27)}
        s.move('debris', *items.values(), x=9, y=28, priority=7)
        first = s.hauls()
        self.assertEqual(s.cancel(first['Ore'][0]), dict(cancelled=1, actions=dict(move_to=1)))
        self.assertEqual(s.hauls(), {n: first[n] for n in ('Sand', 'Clay')}, 'only this one')
        self.assertTrue(s.gone(first['Ore'][0]))
        self.assertEqual(s.cancel(x=5, y=27, w=3, actions=['move_to']), dict(cancelled=0, actions={}), 'an order is at its destination')
        self.assertEqual(s.cancel(x=9, y=28, actions=['sweep']), dict(cancelled=0, actions={}))
        self.assertEqual(s.cancel(x=9, y=28), dict(cancelled=2, actions=dict(move_to=2)))
        self.assertEqual((s.hauls(), s.markers()), ({}, {}))
        self.assertEqual(s.move('debris', *items.values(), x=9, y=28), done(3))
        again = s.hauls()
        self.assertFalse({r[0] for r in again.values()} & {*(r[0] for r in first.values()), *items.values()}, 'new orders')
        self.assertEqual({r[3] for r in again.values()}, {5}, 'and nothing left of the old priority')
        self.assertEqual({**s.at(5, 27), **s.at(6, 27), **s.at(7, 27)}, items, 'the same items')

    def test_ordered_again_while_another_item_waits(self):
        """The marker stays, so only the number of the mark tells the new order."""
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27)])
        item, other = s.at(5, 27)['Ore'], s.at(6, 27)['Sand']
        s.move('debris', item, other, x=9, y=28)
        first = s.hauls()
        s.cancel(first['Ore'][0])
        s.move('debris', item, x=9, y=28)
        got = s.hauls()
        self.assertEqual(got['Sand'], first['Sand'])
        self.assertGreater(got['Ore'][0], max(r[0] for r in first.values()))
        self.assertTrue(s.gone(first['Ore'][0]))

    def test_set_priority(self):
        s = self.open(steps=[ore('Ore', 5, 27), ore('Sand', 6, 27), ore('Clay', 7, 27)])
        ids = {**s.at(5, 27), **s.at(6, 27), **s.at(7, 27)}
        s.move('debris', ids['Ore'], ids['Sand'], x=9, y=28)
        s.move('debris', ids['Clay'], x=11, y=28)
        first = s.hauls()
        self.assertEqual(s.rank(8, first['Ore'][0], first['Sand'][0]), dict(changed=1, unchanged=0, priority=8), 'one setting')
        self.assertEqual({n: r[3] for n, r in s.hauls().items()}, dict(Ore=8, Sand=8, Clay=5))
        self.assertEqual(s.rank(3, x=9, y=28, w=3, filters=['cleaning', 'digging', 'construction']), dict(changed=0, unchanged=0, priority=3))
        self.assertEqual(s.rank(3, x=9, y=28, w=3, filters=['duties']), dict(changed=2, unchanged=0, priority=3))
        self.assertEqual({n: (r[0], r[3]) for n, r in s.hauls().items()}, {n: (r[0], 3) for n, r in first.items()}, 'the same orders')
        self.assertEqual(s.rank('!', ids['Ore']), dict(changed=0, unchanged=0, priority='!', errors={ids['Ore']: 'not_prioritizable'}), 'the item itself has none')

    # ---- the tile, the fog and the worlds

    def test_the_tile(self):
        s = self.open(steps=[walker('Mae', 3, 25), ore('Ore', 5, 27)])
        targets = dict(dupe_ids=[s.who(3, 25)['Mae']]), dict(debris_ids=[s.at(5, 27)['Ore']]), dict(dupe_ids=[9999])
        for given in targets:
            for x, y, why in (-1, 5, 'outside the world'), (64, 5, 'outside the world'), (5, 60, 'outside the world'), (HUGE, -HUGE, 'outside the world'), (40, 28, 'not revealed'), (30, 5, 'not revealed'):
                self.assertEqual(s.call('move_to', dict(given, x=x, y=y)), (True, dict(error=f'The tile x {x}, y {y} is {why}.')))
            for bad in 0, 9, 10000, -1, HUGE:
                self.assertEqual(s.call('move_to', dict(given, x=5, y=28, world=bad)), (True, dict(error='World unavailable')), bad)
        self.assertEqual((s.goals('Mae'), s.markers()), ([None], {}))

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [ore('Hidden', 35, 27), walker('Ned', 36, 27), 'haul=Hidden,37,27']:
            s = self.open(steps=steps)
            got.append([s.all(), s.call('move_to', dict(dupe_ids=[5], x=37, y=27)), s.call('move_to', dict(debris_ids=[5], x=37, y=27)), s.saved()['last']])
        self.assertEqual(*got)
        s.then('reveal=30,0,30,60')
        self.assertEqual(set(s.hauls()), {'Hidden'})

    def test_hidden_again(self):
        s = self.open(steps=[walker('Mae', 3, 25), ore('Ore', 5, 27)])
        mae, item = s.who(3, 25)['Mae'], s.at(5, 27)['Ore']
        s.then('fog=3,25,3,3')
        self.assertEqual(s.move('dupe', mae, x=9, y=28), done(errors={mae: GONE}))
        self.assertEqual(s.move('debris', item, x=9, y=28), done(errors={item: GONE}))

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,40', 'discover=5@9', ore('Ore', 5, 27), ore('Far', 110, 15), walker('Mae', 3, 25), walker('Zed', 111, 15)])
        far, = s.ask('inspect_cell', cells=[[110, 15]], world=2, filters=['debris'])['debris']
        zed, = s.ask('inspect_cell', cells=[[111, 15]], world=2, filters=['duplicants'])['duplicants']
        far, zed, item, mae = far['id'], zed['id'], s.at(5, 27)['Ore'], s.who(3, 25)['Mae']
        before = {k: v for k, v in s.saved().items() if k not in ('ids', 'last')}
        self.assertEqual(s.move('debris', item, far, x=112, y=16, world=2), done(1, errors={item: AWAY}))
        self.assertEqual(s.move('debris', item, far, x=9, y=28), done(1, errors={far: AWAY}))
        self.assertEqual(s.move('dupe', zed, mae, x=112, y=16, world=2), done(1, errors={mae: AWAY}))
        self.assertEqual(s.goals('Mae', 'Zed'), [None, [112, 16]])
        self.assertEqual((set(s.hauls()), set(s.hauls(world=2))), ({'Ore'}, {'Far'}))
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, before, 'the world and the view of the map stay')

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        steps = [walker(f'D{n}', n, 25) for n in range(15)]
        for s, few in (self.open(steps=steps), True), (self.open(steps=[*steps, 'slow=0.01']), False):
            self.assertEqual(s.move('dupe', *(s.who(n, 25)[f'D{n}'] for n in range(15)), x=9, y=28), done(15))
            self.assertEqual(s.frames() < 2, few)

    def test_faults(self):
        s = self.open(steps=[ore('Ore', 5, 27), 'blocked=not paused'])
        self.assertEqual(s.call('move_to', dict(debris_ids=[s.at(5, 27)['Ore']], x=9, y=28)), (True, FAILED))
        self.assertFalse(s.fault['began'])
        self.assertEqual(s.hauls(), {})
        for kind, step, where, name in ('dupe', walker('Mae', 3, 25), (3, 25), 'Mae'), ('debris', ore('Ore', 5, 27), (5, 27), 'Ore'):
            for trouble in 'jams=0', f'aloof={name}':
                s = self.open(steps=[step])
                one = (s.who if kind == 'dupe' else s.at)(*where)[name]
                s.then(trouble)
                self.assertEqual(s.call('move_to', {f'{kind}_ids': [one], 'x': 9, 'y': 28}), (True, FAILED), (kind, trouble))
                self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=[ore('Ore', 5, 27)])
        s.list()
        s.asked.clear()
        at = dict(x=1, y=1)
        for given in ({}, at, dict(dupe_ids=[1]), dict(dupe_ids=[1], x=1), dict(debris_ids=[1], y=1), dict(at, dupe_ids=[1], debris_ids=[2]), dict(at, dupe_ids=[1], debris_ids=[]), dict(at, dupe_ids=[]), dict(at, debris_ids=[]),
                      dict(at, dupe_ids=5), dict(at, dupe_ids=None), dict(at, dupe_ids=['5']), dict(at, debris_ids=[1.0]), dict(at, debris_ids=[True]), dict(at, ids=[1]), dict(at, dupe_ids=[1], priority=5),
                      dict(at, dupe_ids=[1], priority=None), dict(at, debris_ids=[1], priority=0), dict(at, debris_ids=[1], priority=10), dict(at, debris_ids=[1], priority='5'), dict(at, debris_ids=[1], priority=True),
                      dict(at, debris_ids=[1], priority=None), dict(dupe_ids=[1], x='1', y=1), dict(dupe_ids=[1], x=1.0, y=1), dict(dupe_ids=[1], x=1, y=None), dict(dupe_ids=[1], x=True, y=1),
                      dict(at, dupe_ids=[1], world='1'), dict(at, debris_ids=[1], kg=50), dict(at, debris_ids=[1], w=2), [], 'x'):
            bad, body = s.call('move_to', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        thing = re.search(r'const string Thing="(.*?)";', source)[1]

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"move\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+Thing\+@?"', lambda m: thing, text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        dupes, debris = form('move_dupes'), form('move_debris')
        known = {'o123': 1, 'o-5g2:s77': 2, 'o9': 3, 'o-4294967:v12': 4}
        for at in dict(x=0, y=0), dict(x=-HUGE, y=HUGE), dict(x=5, y=5, world=9999):
            for ids in [9], [3, 1, 2, 4, 9]:
                self.assertRegex(move.call(move.settle(dict(at, dupe_ids=ids)), 1, known), rf'\A{dupes}\Z')
                for level in 1, 9, '!':
                    self.assertRegex(move.call(move.settle(dict(at, debris_ids=ids, priority=level)), 1, known), rf'\A{debris}\Z')
        for line in ('move_dupes|1|1|1|', 'move_dupes|1|1|1|o1|5', 'move_dupes|0|1|1|o1', 'move_dupes|1|1|o1', 'move_dupes|1|1|1|o1;', 'move_dupes|1|1|1|none;o1', 'move_debris|1|1|1|o1', 'move_debris|1|1|1|o1|0',
                     'move_debris|1|1|1|o1|10', 'move_debris|1|-2|1|o1|5'):
            self.assertNotRegex(line, rf'\A({dupes}|{debris})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = move.settle(dict(debris_ids=[1, 2], x=1, y=1)), dict(o1=1, o2=2)
        good = dict(accepted=1, refused=[['o2', AWAY]], faults=[])
        self.assertEqual(move.render(wanted, good, known), done(1, errors=dict(fields=['id', 'reason'], rows=[[2, AWAY]])))
        for change in dict(accepted=2), dict(accepted=-1), dict(accepted=None), dict(refused=[]), dict(refused=[['o2', 'why']]), dict(refused=[['o2', DOWN]]):
            with self.assertRaises(ValueError):
                move.render(wanted, dict(good, **change), known)
        self.assertEqual(move.render(wanted, dict(accepted=2, refused=[], faults=['Ore: Exception']), known), dict(done(2), incomplete=True))

    def test_in_a_script(self):
        s = self.open(steps=[walker('Mae', 3, 25), ore('Ore', 5, 27)])
        ids = dict(mae=s.who(3, 25)['Mae'], ore=s.at(5, 27)['Ore'])
        ok, text = s.server.inner('move_to', dict(x=5, y=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='Give either dupe_ids or debris_ids.')))
        bad, body = s.call('run_script', dict(args=ids, code='''
sent = move_to(dupe_ids=[args["mae"]], x=9, y=28)
brought = move_to(debris_ids=[args["ore"]], x=9, y=28, priority=6)
stale = move_to(debris_ids=[99999], x=9, y=28)
rows = get_orders(actions=["move_to"], priorities=[6])["orders"]["rows"]
set_priority(ids=[rows[0][0]], priority=2)
level = get_orders(actions=["move_to"])["orders"]["rows"][0][-1]
gone = cancel(ids=[rows[0][0]])
try:
    move_to(dupe_ids=[args["mae"]], x=40, y=28)
except ToolError as error:
    why = error.error["error"]
raise ValueError([sent["accepted"], brought["accepted"], stale["errors"]["rows"], len(rows), level, gone["cancelled"], why])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[1, 1, [[99999, 'object_unavailable']], 1, 2, 1, 'The tile x 40, y 28 is not revealed.']", dict(move_to=2, set_priority=1, cancel=1)))

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'move_to']
        self.assertEqual(tool, move.TOOL)
        schema = tool['inputSchema']
        self.assertEqual((set(schema['properties']), schema['required'], schema['additionalProperties']), ({'dupe_ids', 'debris_ids', 'x', 'y', 'world', 'priority'}, ['x', 'y'], False))
        level = schema['properties']['priority']
        self.assertEqual((level['enum'], level['default']), (dig.PRIORITY['enum'], 5))
        self.assertIn(dig.PRIORITY['description'], level['description'])
        for word in [*sum(move.REASONS.values(), []), 'accepted', 'errors', 'incomplete', 'cancel', 'set_priority', 'get_orders', 'sweep']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('move_to', new['tools'])
        self.assertLessEqual({'move_dupes', 'move_debris'}, set(new['calls']))
        self.assertIn('move', new['bridge'].split('+'))
        self.assertEqual(('move_to' in old['tools'], 'move_dupes' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('move_to', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_moving_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'moves', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['get_chore_priorities'] + ['move_to'] * 6 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][1:8]]
        self.assertEqual(said[0], done(1, errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])))
        self.assertEqual(said[1], done(errors=dict(fields=['id', 'reason'], rows=[[1, GONE]])))
        self.assertEqual(said[2:4], [dict(error='The tile x 101, y -5 is outside the world.'), dict(error='World unavailable')])
        self.assertTrue('not both' in said[4]['error'] and 'priority' in said[5]['error'], said[4:6])
        self.assertEqual(said[6], [done(1), 'The tile x 101, y -5 is outside the world.'])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertTrue('move_dupes|1|101|206|o7777' in log and 'move_debris|1|100|206|o7777|7' in log, log)


if __name__ == '__main__':
    unittest.main()
