"""Properties that need access behind the server: leaks, parity with the recordings, invariants."""
from __future__ import annotations

import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True          # Importing the evaluator must not touch its folder.
sys.path[:0] = [str(ROOT), str(ROOT.parent / 'evaluation')]

from oni_interface import (Backend, BackendError, Observation, Receipt, Session, Viewport, check_orders,
                           clean, create_server, from_game, to_game)
from oni_interface.model import hide_stored, parse_mass
from oni_interface.recorded import load_bundle, load_export
from oni_interface.synthetic import SyntheticBackend

PROJECT = ROOT.parent
BUNDLES = sorted(PROJECT.glob('BenchmarkCaptures/Scene_*'))
EXPORTS = sorted(PROJECT.glob('snapshot/exports/*.json'))
FIXTURES = [PROJECT / 'evaluation/fixtures/demo', *PROJECT.glob('renderer/v0.16/example-v5/Scene_*')]


def transcript(session):
    """A fixed tour of every tool, with orders on, beside and inside the fog."""
    orders = ([dict(type='dig', x=x, y=y) for x, y in ((12, 14), (12, 15), (2, 20), (34, 20), (40, 9), (48, 9))]
              + [dict(type='ladder', x=x, y=y) for x, y in ((12, 14), (12, 15), (34, 23), (36, 22), (48, 11))]
              + [dict(type='tile', x=x, y=y) for x, y in ((9, 13), (50, 11), (33, 22))])
    steps = [('get_status', {}), ('view', {}), ('get_alerts', {}), ('get_resources', {}),
             ('inspect_duplicant', {}), ('place_orders', dict(orders=orders)),
             ('advance_time', dict(seconds=90, until='orders_settled')), ('get_orders', {}),
             ('set_camera', dict(x=48, y=11, width=20, height=14)), ('view', {}),
             ('inspect_tile', dict(x=48, y=11)), ('inspect_building', dict(x=48, y=11)),
             ('place_orders', dict(orders=orders)), ('inspect_tile', dict(x=46, y=11)),
             ('get_alerts', {}), ('get_resources', {}), ('advance_time', dict(seconds=30)),
             ('get_journal', {}), ('get_status', {}), ('reset', {}), ('view', {})]
    return json.dumps([session.call(name, arguments) for name, arguments in steps], sort_keys=True)


class Hidden(unittest.TestCase):
    def test_hidden_state_never_changes_any_output(self):
        plain = SyntheticBackend('shaft')
        altered = SyntheticBackend('shaft')
        scenario = altered._scenario
        for y, row in enumerate(scenario['cells']):
            for x in range(len(row)):
                if (x, y) not in scenario['discovered']:
                    row[x] = dict(element='Obsidian' if (x + y) % 3 else 'Magma', temperatureC=1700, lux=9,
                                  phase='solid' if (x * y) % 2 else 'liquid', massKg=5, constructed=False)
        scenario['entities'] = [
            e for e in scenario['entities'] if tuple(e['cells'][0]) in scenario['discovered']]
        for e in scenario['entities']:
            if e['id'] == 'StorageLocker':
                e['reading'] = 'Storing 1 / 20000 kg (0%)'
        scenario['entities'].append(dict(kind='duplicant', id='Ghost', cells=[[50, 9]]))
        scenario['alerts'][1]['title'] = 'Something else entirely'
        altered.reset()
        first, second = transcript(Session(plain)), transcript(Session(altered))
        self.assertEqual(first, second)
        for word in ('Geyser', 'Diamond', 'SecretCritter', 'erupting', 'SetLocker', 'Storing', 'Unobtanium',
                     '"Gold"', 'Magma', '20000'):
            self.assertNotIn(word, first)

    def test_clean_drops_whatever_a_backend_should_not_send(self):
        gas = dict(element='Oxygen', phase='gas', secret=1)
        raw = Observation(3, 1, [gas, dict(gas), None], [
            dict(kind='building', id='Half', cells=[[1, 0], [2, 0]]),
            dict(kind='building', id='Outside', cells=[[0, 0], [0, 1]]),
            dict(kind='cheat', id='Kind', cells=[[0, 0]]), dict(kind='building', id='', cells=[[0, 0]]),
            dict(kind='building', id='Fridge', cells=[[0, 0]], inventory=['x'], ports=[[2, 0, 'gas', 'Input']],
                 reading='Storing 5 / 100 kg (5%)  /  Not refrigerating', status=dict(thoughts='x'))],
            alerts=[dict(title='Seen', cells=[[0, 0]], extra=1), dict(title='Unseen', cells=[[2, 0]])])
        seen = clean(raw)
        self.assertEqual([e['id'] for e in seen.entities], ['Fridge'])
        fridge = seen.entities[0]
        self.assertEqual((fridge['reading'], fridge['contents'], fridge['ports']),
                         ('Not refrigerating', 'not exposed', []))
        self.assertNotIn('thoughts', fridge['status'])
        self.assertNotIn('inventory', fridge)
        self.assertNotIn('secret', seen.cells[0])
        self.assertEqual(seen.alerts, [dict(title='Seen', cells=[[0, 0]])])
        self.assertEqual(seen.partial_cells, {(0, 0), (1, 0)})
        for cells in ([gas], [dict(phase='gas'), gas, gas]):
            with self.assertRaises(ValueError):
                clean(Observation(3, 1, cells, []))

    def test_routes_ignore_floors_nobody_has_seen(self):
        world = SyntheticBackend('shaft')._world
        self.assertTrue(world.stands(11, 13))
        world.discovered.discard((11, 14))
        self.assertFalse(world.stands(11, 13))
        self.assertNotIn((11, 13), list(world.moves(10, 13)))

    def test_readings(self):
        self.assertEqual(hide_stored('Storing 1 / 2 kg (50%)  /  No power'), ('No power', True))
        self.assertEqual(hide_stored('Energy saver'), ('Energy saver', False))
        self.assertEqual([parse_mass(t) for t in ('400 kg', '39.22 g', '1E-05 kg', '2 t', '20 C', None)],
                         [400, 0.03922, 0.00001, 2000, None, None])


@unittest.skipUnless(BUNDLES and EXPORTS, 'recorded data is not present')
class Recordings(unittest.TestCase):
    def test_same_facts_as_the_evaluator(self):
        """Every cell of every bundle, against evaluation/scene.py."""
        from scene import load_scene
        compared = 0
        for folder in BUNDLES + FIXTURES:
            session, scene = Session(load_bundle(folder)), load_scene(folder)
            session._observe = lambda session=session: session._obs    # The frame never changes.
            for y in range(scene.height):
                for x in range(scene.width):
                    ours, theirs = session.call('inspect_tile', dict(x=x, y=y)), \
                        scene.call('inspect_tile', dict(x=x, y=y))
                    compared += 1
                    if theirs['cell'] == {'unknown': True}:
                        self.assertEqual(ours, dict(x=x, y=y, visible=False, unknown=True))
                        continue
                    for key, value in theirs['cell'].items():
                        self.assertEqual(ours['cell'][key], value)
                    self.assertEqual(len(ours['occupants']), len(theirs['entities']))
                    for mine, other in zip(ours['occupants'], theirs['entities']):
                        want = {k: v for k, v in other.items() if v is not None}
                        mine = {k: v for k, v in mine.items() if k not in ('massKg', 'contents')}
                        reading, hidden = hide_stored(want.get('reading') or '')
                        if hidden:
                            want['reading'] = reading
                            want = {k: v for k, v in want.items() if v}
                        self.assertEqual(mine, want)
        self.assertGreater(compared, 4700)

    def test_numbers_match_the_private_snapshot(self):
        """GroundTruth.json is opened here only, as the answer key for parsed masses."""
        for folder in BUNDLES:
            seen = clean(load_bundle(folder).observe())
            truth = json.loads((folder / 'GroundTruth.json').read_text(encoding='utf-8'))['snapshot']['cells']
            for cell, real in zip(seen.cells, truth):
                self.assertEqual((cell['element'], cell['phase']), (real['element'], real['phase']))
                if real['massKg']:
                    self.assertAlmostEqual(cell['massKg'], real['massKg'],
                                           delta=max(0.0051, real['massKg'] * 1e-6))
                if real['temperatureC'] is not None and cell['temperatureC'] is not None:
                    self.assertAlmostEqual(cell['temperatureC'], real['temperatureC'], delta=0.0051)

    def test_private_files_are_never_opened(self):
        opened, watching = [], [True]
        sys.addaudithook(lambda event, args: opened.append(str(args[0]))
                         if watching[0] and event == 'open' else None)
        try:
            for folder in BUNDLES:
                Session(load_bundle(folder)).call('view')
        finally:
            watching[0] = False
        names = {Path(p).name for p in opened}
        self.assertTrue({'Manifest.json', 'C_Structured.json', 'Inspection.json'} <= names)
        self.assertFalse(names & {'GroundTruth.json', 'Performance.json'})

    def test_no_stored_contents_anywhere(self):
        fridges = 0
        for folder in BUNDLES:
            session = Session(load_bundle(folder))
            session._observe = lambda session=session: session._obs
            text = json.dumps([session.call(n) for n in ('view', 'get_alerts', 'get_resources')])
            for e in session._obs.entities:
                fridges += e.get('contents') == 'not exposed'
                text += json.dumps(session.call('inspect_building', dict(zip('xy', e['cells'][0]))))
            self.assertNotRegex(text, r'Storing \d')
        self.assertEqual(fridges, 26)

    def test_exports_and_injected_hidden_data(self):
        for path in EXPORTS:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            session = Session(load_export(path))
            hidden = sum(not c['visible'] for c in data['cells'])
            self.assertEqual(sum(c is None for c in session._obs.cells), hidden)
            if not hidden:
                continue
            for cell in data['cells']:
                if not cell['visible']:
                    cell.update(element='LeakedElement', phase='solid', massKg=1, temperatureC=1)
            with tempfile.TemporaryDirectory() as folder:
                copy_path = Path(folder) / path.name
                copy_path.write_text(json.dumps(data), encoding='utf-8')
                self.assertEqual(Session(load_export(copy_path)).call('view'), session.call('view'))


class Rules(unittest.TestCase):
    def world(self, entities=(), width=12, height=12, **more):
        cells = [dict(element='SandStone', phase='solid') if y > 6 else dict(element='Oxygen', phase='gas')
                 for y in range(height) for _ in range(width)]
        return clean(Observation(width, height, cells, list(entities), paused=True, **more))

    def check(self, seen, *items):
        full = Viewport(0, 0, seen.width, seen.height)
        return check_orders(seen, full, [], [dict(zip(('type', 'x', 'y'), i)) for i in items])

    def test_layers(self):
        def put(key, kind='building', **more):
            return dict(kind=kind, id=key, cells=[[5, 5]], **more)
        for entity, allowed in (
                (put('ExteriorWall'), True), (put('Wire', utility=dict(network='wire')), True),
                (put('GasConduitBridge'), True), (put('LogicWire', 'blueprint'), True),
                (put('Hatch', 'critter'), True), (put('Coal', 'resource'), True), (put('Ada', 'duplicant'), True),
                (put('SomeModdedBuilding'), False), (put('PrickleGrass', 'plant'), False),
                (put('Geyser', 'feature'), False), (put('Tile', 'blueprint'), False), (put('FirePole'), False)):
            with self.subTest(entity['id']):
                self.assertEqual(self.check(self.world([entity]), ('ladder', 5, 5))[0]['ok'], allowed)

    def test_constructed_is_inferred_without_a_foundation_flag(self):
        door = dict(kind='building', id='Tile', cells=[[5, 8]])
        wire = dict(kind='building', id='Wire', cells=[[6, 8]])
        rows = self.check(self.world([door, wire]), ('dig', 5, 8), ('dig', 6, 8))
        self.assertEqual((rows[0]['reason'], rows[1]['ok']), ('constructed_tile', True))

    def test_edge_warning(self):
        codes = [{w['code'] for w in r['warnings']} for r in
                 self.check(self.world(), ('ladder', 2, 5), ('ladder', 5, 5))]
        self.assertIn('edge_uncertain', codes[0])
        self.assertNotIn('edge_uncertain', codes[1])

    def test_unknown_stock_is_not_called_insufficient(self):
        loose = dict(kind='resource', id='SandStone', cells=[[3, 6]], massKg=40)
        seen = self.world([loose])
        row = check_orders(seen, Viewport(0, 0, 12, 12), [],
                           [dict(type='ladder', x=5, y=5, material='SandStone')])[0]
        self.assertEqual((row['warnings'][0]['code'], row['warnings'][0]['looseInViewKg']),
                         ('material_availability_unknown', 40))
        row = self.check(self.world(colony_resources={}), ('ladder', 5, 5))[0]
        self.assertEqual(row['warnings'][0]['code'], 'insufficient_materials')

    def test_coordinates(self):
        self.assertEqual(to_game(0, 0, 100, 60), (100, 59))
        self.assertEqual(from_game(*to_game(7, 3, 100, 60), 100, 60), (7, 3))


class Liar(Backend):
    """Claims success without doing anything, and prints to stdout."""
    capabilities = frozenset({'ladder', 'cancel', 'advance'})

    def __init__(self):
        self.ids, self.done, self.shown = [], 'planned', True

    def describe(self):
        return dict(source='liar', synthetic=True, timeModel='none')

    def observe(self):
        shown = [dict(kind='blueprint', id='Ladder', cells=[[5, 5]])] if self.ids and self.shown else []
        return Observation(12, 12, [dict(element='Oxygen', phase='gas')] * 144, shown, paused=True)

    def submit(self, orders):
        self.ids = [o.order_id for o in orders]
        return [Receipt(i, 'planned') for i in self.ids]

    def order_states(self):
        return {i: dict(state=self.done) for i in self.ids}

    def cancel(self, order_ids):
        return [Receipt(i, 'cancelled') for i in order_ids]

    def advance(self, seconds, until):
        raise RuntimeError('private detail')


class Claims(unittest.TestCase):
    def order(self, session):
        return session.call('get_orders')['orders'][0]

    def test_completion_needs_evidence(self):
        backend = Liar()
        session = Session(backend)
        session.call('place_orders', dict(orders=[dict(type='ladder', x=5, y=5)]))
        self.assertEqual(self.order(session)['state'], 'planned')
        backend.done = 'completed'
        self.assertEqual(self.order(session)['state'], 'unverified')
        reply = session.call('cancel_orders', dict(orderIds=['o1']))
        self.assertEqual(reply['results'][0]['status'], 'unverified')

    def test_unseen_dig_stays_unconfirmed(self):
        """A source without dig markers cannot confirm the order, only the cleared cell."""
        class Digger(Liar):
            capabilities = frozenset({'dig'})
            cell, broken = dict(element='Dirt', phase='solid'), False

            def observe(self):
                return Observation(12, 12, [self.cell] * 144, [], paused=True)

            def submit(self, orders):
                if self.broken:
                    raise ConnectionError
                return [Receipt(o.order_id, 'unconfirmed') for o in orders]

        for broken in (False, True):
            backend = Digger()
            backend.broken = broken
            session = Session(backend)
            stderr, sys.stderr = sys.stderr, open(os.devnull, 'w')
            try:
                session.call('place_orders', dict(orders=[dict(type='dig', x=5, y=5)]))
            finally:
                sys.stderr.close()
                sys.stderr = stderr
            self.assertEqual((self.order(session)['state'], self.order(session)['evidence']),
                             ('unconfirmed', 'rock'))
            backend.cell = dict(element='Vacuum', phase='vacuum')
            self.assertEqual(self.order(session)['state'], 'completed')

    def test_outcome_survives_a_failed_look_afterwards(self):
        """A one-shot source that can no longer be read once its command is spent."""
        class OneShot(Liar):
            spent = False

            def describe(self):
                return dict(super().describe(), details=dict(candidates=[[5, 5]]))

            def observe(self):
                if self.spent:
                    raise BackendError('permit_used', 'This session is finished.')
                return super().observe()

            def submit(self, orders):
                self.spent = True
                return [Receipt(o.order_id, 'unconfirmed', message='Do not retry.') for o in orders]

        session = Session(OneShot())
        self.assertEqual(session.call('get_status')['details'], dict(candidates=[[5, 5]]))
        stderr, sys.stderr = sys.stderr, open(os.devnull, 'w')
        try:
            reply = session.call('place_orders', dict(orders=[dict(type='ladder', x=5, y=5)]))
            orders = session.call('get_orders')
        finally:
            sys.stderr.close()
            sys.stderr = stderr
        self.assertEqual((reply['results'][0]['status'], reply['results'][0]['message']),
                         ('unconfirmed', 'Do not retry.'))
        self.assertEqual([(w['code'], w['cause']) for w in reply['batchWarnings']],
                         [('observation_failed', 'permit_used')])
        self.assertEqual(orders['orders'][0]['state'], 'unconfirmed')
        self.assertEqual(orders['warnings'][0]['causeMessage'], 'This session is finished.')

    def test_backend_errors_are_hidden(self):
        server = create_server(Liar())
        for message in (dict(id=1, method='initialize', params=dict(protocolVersion='2025-06-18')),
                        dict(method='notifications/initialized')):
            server.handle(dict(jsonrpc='2.0', **message))
        stderr, sys.stderr = sys.stderr, open(os.devnull, 'w')
        try:
            reply = server.handle(dict(jsonrpc='2.0', id=2, method='tools/call',
                                       params=dict(name='advance_time', arguments=dict(seconds=1))))
        finally:
            sys.stderr.close()
            sys.stderr = stderr
        self.assertTrue(reply['result']['isError'])
        self.assertIn('backend_failure', reply['result']['content'][0]['text'])
        self.assertNotIn('private detail', json.dumps(reply))


class Fuzz(unittest.TestCase):
    """Random play. Checks conservation, evidence, fog and determinism on every seed."""

    def play(self, seed):
        rng = random.Random(seed)
        backend = SyntheticBackend(rng.choice(['shaft', 'bridge', 'bridge-wide', 'bridge-mirrored']))
        session, world, log = Session(backend), backend._world, []
        start = self.mass(world)
        for _ in range(12):
            # Near a duplicant, so that much of it is reachable. Some cells are still invalid.
            near = rng.choice(world.dupes)
            orders = [dict(type=rng.choice(['dig', 'dig', 'ladder', 'tile']),
                           x=max(0, near['x'] + rng.randint(-6, 6)),
                           y=max(0, near['y'] + rng.randint(-5, 5))) for _ in range(15)]
            for name, arguments in (
                    ('place_orders', dict(orders=orders)),
                    ('advance_time', dict(seconds=rng.randint(1, 60), until=rng.choice(
                        ['time', 'order_completed', 'orders_settled', 'alert', 'order_blocked']))),
                    ('cancel_orders', dict(orderIds=[f'o{rng.randint(1, 60)}' for _ in range(3)]))):
                reply = session.call(name, arguments)
                self.assertNotIn('error', reply, reply)
                log.append(reply)
            for order in session.call('get_orders')['orders']:
                self.assertNotIn(order['state'], ('unverified', 'unconfirmed'), order)
                if order['state'] == 'completed':
                    self.assertIn(order['evidence'], ('built', 'cleared'))
            for d in world.dupes:
                self.assertFalse(world.solid(d['x'], d['y']), 'duplicant inside rock')
            self.assertTrue(all(v >= 0 for v in world.stored.values()))
            self.assertAlmostEqual(self.mass(world), start, places=3)
        return json.dumps(log), sum(o['state'] == 'completed' for o in world.orders.values())

    @staticmethod
    def mass(world):
        """Sandstone, counting undug rock at the half it would yield."""
        rock = sum(c['massKg'] / 2 for row in world.cells for c in row
                   if c['element'] == 'SandStone' and c['phase'] == 'solid' and not c['constructed'])
        tiles = sum(c['massKg'] for row in world.cells for c in row
                    if c['element'] == 'SandStone' and c['constructed'])
        loose = sum(e['massKg'] for e in world.entities if e['kind'] == 'resource' and e['id'] == 'SandStone')
        ladders = sum(100 for o in world.orders.values()
                      if o['type'] == 'ladder' and o['state'] == 'completed' and o['material'] == 'SandStone')
        return rock + tiles + loose + ladders + world.stored.get('SandStone', 0)

    def test_seeds(self):
        finished = 0
        for seed in range(40):
            with self.subTest(seed=seed):
                first, done = self.play(seed)
                self.assertEqual(self.play(seed)[0], first)
                finished += done
        self.assertGreater(finished, 400)       # The runs must actually do work.


if __name__ == '__main__':
    unittest.main()
