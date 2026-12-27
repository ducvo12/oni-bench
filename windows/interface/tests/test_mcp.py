"""Tests through a real MCP client and a separate server process."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'examples')]

from bridge_agent import bridge_gap
from oni_interface.__main__ import replay
from oni_interface.client import McpClient, McpError, ToolFailure, connect

PROJECT = ROOT.parent
BUNDLES = sorted(PROJECT.glob('BenchmarkCaptures/Scene_*'))
EXPORTS = {p.stem[:8]: p for p in PROJECT.glob('snapshot/exports/*.json')}
STUB = [sys.executable, '-B', str(ROOT / 'examples' / 'ladder_adapter_stub.py')]


def dig(x, y):
    return dict(type='dig', x=x, y=y)


def ladder(x, y, **more):
    return dict(type='ladder', x=x, y=y, **more)


def tile(x, y, **more):
    return dict(type='tile', x=x, y=y, **more)


class Case(unittest.TestCase):
    def open(self, *source, **options):
        client = connect(*source, **options)
        self.addCleanup(client.close)
        return client.__enter__()

    def fails(self, code, client, name, /, **arguments):
        with self.assertRaises(ToolFailure) as caught:
            client.call(name, **arguments)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.body

    def place(self, client, *orders, **more):
        return client.call('place_orders', orders=list(orders), **more)['results']

    def reasons(self, rows):
        return [r.get('reason', r['status']) for r in rows]


class Protocol(Case):
    def raw(self):
        client = connect('--scenario', 'shaft')
        self.addCleanup(client.close)
        return client

    def test_versions(self):
        for asked, given in (('2025-11-25', '2025-11-25'), ('2025-06-18', '2025-06-18'),
                             ('2024-11-05', '2024-11-05'), ('1999-01-01', '2025-11-25')):
            info = self.open('--scenario', 'shaft', version=asked).info
            self.assertEqual(info['protocolVersion'], given)
            self.assertEqual(info['capabilities'], {'tools': {}})

    def test_order_of_initialization(self):
        client = self.raw()
        for method in ('tools/list', 'tools/call'):
            with self.assertRaises(McpError) as caught:
                client.request(method, dict(name='view'))
            self.assertEqual(caught.exception.code, -32600)
        self.assertEqual(client.request('ping'), {})
        hello = dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='t', version='0'))
        client.request('initialize', hello)
        with self.assertRaises(McpError):
            client.request('tools/list')         # initialized has not been sent
        client.notify('notifications/initialized')
        self.assertEqual(len(client.tools()), 15)
        with self.assertRaises(McpError):
            client.request('initialize', hello)

    def test_bad_messages_do_not_stop_the_server(self):
        client = self.open('--scenario', 'shaft')
        for data, code in ((b'{oops\n', -32700), (b'\xff\xfe\n', -32700), (b'[' * 100000 + b'\n', -32700),
                           (b'[{"jsonrpc":"2.0","id":1,"method":"ping"}]\n', -32600),
                           (b'{"id":1,"method":"ping"}\n', -32600),
                           (b'{"jsonrpc":"2.0","id":null,"method":"ping"}\n', -32600),
                           (b'{"jsonrpc":"2.0","id":7}\n', -32600),
                           (b'{"jsonrpc":"2.0","id":7,"method":"tools/list","params":[]}\n', -32602),
                           (b'"' + b'x' * (4 * 1024 * 1024 + 5) + b'"\n', -32600)):
            client.send_raw(data)
            self.assertEqual(client.receive()['error']['code'], code, data[:40])
        client.send_raw(b'\n{"jsonrpc":"2.0","method":"notifications/unknown"}\n'
                        b'{"jsonrpc":"2.0","id":99,"result":{}}\n')
        self.assertEqual(client.request('ping'), {})       # nothing was sent for those three
        for method, params, code in (('nope', {}, -32601), ('tools/call', dict(name='rm'), -32602),
                                     ('tools/call', dict(name=['view']), -32602),
                                     ('tools/list', dict(cursor='x'), -32602)):
            with self.assertRaises(McpError) as caught:
                client.request(method, params)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(client.close(), 0)

    def test_invalid_arguments_change_nothing(self):
        client = self.open('--scenario', 'shaft')
        before = client.call('get_status')['revision']
        good = dig(12, 14)
        for name, arguments in (
                ('inspect_tile', dict(x=1)), ('inspect_tile', dict(x=1.5, y=1)),
                ('inspect_tile', dict(x=True, y=1)), ('inspect_tile', dict(x='1', y=1)),
                ('inspect_tile', dict(x=-1, y=1)), ('inspect_tile', dict(x=1, y=1, file='GroundTruth.json')),
                ('view', dict(network='../x')), ('place_orders', dict(orders=[])),
                ('place_orders', dict(orders=[good, dict(type='nuke', x=1, y=1)])),
                ('place_orders', dict(orders=[good, dict(type='dig', x=1)])),
                ('place_orders', dict(orders=[good] * 201)), ('place_orders', dict(orders=good)),
                ('advance_time', dict(seconds=0)), ('advance_time', dict(seconds=601)),
                ('advance_time', {}), ('advance_time', dict(seconds=5, until='win')),
                ('cancel_orders', dict(orderIds=[])), ('set_camera', dict(x=5, y=5, width=99))):
            with self.subTest(name=name, arguments=str(arguments)[:60]):
                self.fails('invalid_arguments', client, name, **arguments)
        self.assertEqual(client.call('get_orders')['orders'], [])
        self.assertEqual(client.call('get_status')['revision'], before)

    def test_schemas_are_closed(self):
        for spec in self.open('--scenario', 'shaft').tools():
            self.assertFalse(spec['inputSchema']['additionalProperties'], spec['name'])
            self.assertEqual(spec['inputSchema']['type'], 'object')
            self.assertGreater(len(spec['description']), 20)


class Camera(Case):
    def test_view_limits_and_edges(self):
        client = self.open('--scenario', 'shaft')
        self.fails('outside_viewport', client, 'inspect_tile', x=55, y=10)
        self.fails('outside_window', client, 'inspect_tile', x=60, y=10)
        self.fails('outside_window', client, 'set_camera', x=60, y=10)
        moved = client.call('set_camera', x=59, y=33, width=10, height=8)
        self.assertEqual(moved, dict(viewport=dict(left=50, top=26, width=10, height=8), centered=False))
        view = client.call('view')
        self.assertEqual([len(r) for r in view['rows']], [10] * 8)
        self.assertEqual(view['hiddenCells'], 80)
        self.assertEqual(self.reasons(self.place(client, dig(12, 14))), ['outside_viewport'])
        self.assertTrue(client.call('set_camera', x=20, y=16)['centered'])
        self.fails('outside_viewport', client, 'inspect_building', x=14, y=10)

    def test_clipped_building(self):
        client = self.open('--scenario', 'shaft')
        client.call('set_camera', x=12, y=12, width=5, height=5)       # shows x 10..14
        found = client.call('inspect_building', x=14, y=12)['buildings'][0]
        self.assertEqual(found['id'], 'Headquarters')
        self.assertTrue(found['clippedByView'])
        self.assertEqual({x for x, _ in found['cells']}, {14})
        self.assertEqual([d['name'] for d in client.call('inspect_duplicant')['duplicants']], ['Ada'])
        self.fails('not_in_view', client, 'inspect_duplicant', name='Bo')
        self.fails('not_in_view', client, 'inspect_duplicant', name='Nobody')

    def test_symbols_stay_the_same(self):
        client = self.open('--scenario', 'shaft')
        first = client.call('view')['legend']
        client.call('set_camera', x=30, y=14, width=6, height=6)
        for symbol, value in client.call('view')['legend'].items():
            self.assertEqual(first[symbol], value)

    def test_network(self):
        client = self.open('--scenario', 'shaft')
        wire = client.call('view', network='wire')['network']
        self.assertEqual(len(wire['segments']), 7)
        self.assertEqual(wire['ports'], [['OxygenDiffuser', 22, 13, 'wire', 'Input']])
        self.assertEqual(client.call('view', network='gas')['network']['segments'], [])


class Orders(Case):
    def test_every_skip_reason(self):
        client = self.open('--scenario', 'shaft')
        rows = self.place(
            client, dig(12, 14), dig(12, 14), dig(10, 11), dig(14, 14), dig(2, 20), dig(70, 5), dig(55, 20),
            ladder(15, 12), ladder(16, 14), ladder(34, 23), ladder(25, 13), tile(10, 13, material='Diamond'),
            dict(dig(12, 15), material='Granite'), tile(11, 13), ladder(11, 13), ladder(14, 14))
        self.assertEqual(self.reasons(rows), [
            'planned', 'already_planned', 'nothing_to_dig', 'constructed_tile', 'unknown_cell',
            'outside_window', 'outside_viewport', 'occupied', 'occupied', 'occupancy_unknown', 'occupied',
            'invalid_material', 'invalid_material', 'planned', 'conflicts_with_order', 'occupied'])
        self.assertEqual([r['index'] for r in rows], list(range(16)))
        self.assertEqual(client.call('get_orders')['counts'], {'planned': 2})
        client.call('set_camera', x=10, y=30)
        # The floor of the world is hidden, so not even its element is given away.
        self.assertEqual(self.reasons(self.place(client, dig(10, 32))), ['unknown_cell'])

    def test_plans_are_not_completion(self):
        client = self.open('--scenario', 'shaft')
        reply = client.call('place_orders', orders=[ladder(12, 13)])
        self.assertEqual(reply['summary'], {'planned': 1})
        self.assertIn('plans', reply['note'])
        for _ in range(3):         # looking and pausing never makes progress
            client.call('view')
            client.call('pause')
        order = client.call('get_orders')['orders'][0]
        self.assertEqual((order['state'], order['evidence']), ('planned', 'blueprint'))
        found = client.call('inspect_building', x=12, y=13)['buildings']
        self.assertEqual([(b['kind'], b['id']) for b in found], [('blueprint', 'Ladder')])
        client.call('advance_time', seconds=30)
        order = client.call('get_orders', state='completed')['orders'][0]
        self.assertEqual(order['evidence'], 'built')
        found = client.call('inspect_building', x=12, y=13)['buildings']
        self.assertEqual([(b['kind'], b['id']) for b in found], [('building', 'Ladder')])
        self.assertEqual(self.reasons(self.place(client, ladder(12, 13), tile(12, 13))),
                         ['already_built', 'occupied'])

    def test_dry_run_and_stale_revision(self):
        client = self.open('--scenario', 'shaft')
        before = client.call('get_status')['revision']
        reply = client.call('place_orders', orders=[dig(12, 14), dig(12, 14)], dryRun=True)
        self.assertEqual(reply['summary'], {'valid': 1, 'skipped': 1})
        self.assertNotIn('orderId', reply['results'][0])
        self.assertEqual(client.call('get_status')['revision'], before)
        self.assertEqual(client.call('get_journal')['total'], 0)
        client.call('place_orders', orders=[dig(12, 14)], expectedRevision=before)
        body = self.fails('stale_revision', client, 'place_orders', orders=[dig(12, 15)],
                          expectedRevision=before)
        self.assertEqual(body['revision'], client.call('get_status')['revision'])
        self.assertEqual(client.call('get_orders')['counts'], {'planned': 1})

    def test_building_in_rock(self):
        client = self.open('--scenario', 'shaft')
        alone, = self.place(client, ladder(12, 14))
        self.assertEqual([w['code'] for w in alone['warnings']], ['needs_excavation'])
        both = self.place(client, dig(10, 14), ladder(10, 14))
        self.assertNotIn('warnings', both[1])
        client.call('advance_time', seconds=60, until='orders_settled')
        self.assertEqual(client.call('get_orders')['counts'], {'completed': 3})

    def test_cancel(self):
        client = self.open('--scenario', 'shaft')
        a, b, c = [r['orderId'] for r in self.place(client, dig(12, 14), ladder(12, 14), ladder(9, 13))]
        rows = client.call('cancel_orders', orderIds=[a, a, 'o99'])['results']
        self.assertEqual([(r['orderId'], r['status'], r.get('reason')) for r in rows],
                         [(a, 'cancelled', None), ('o99', 'skipped', 'unknown_order')])
        client.call('advance_time', seconds=1)                    # someone starts on b or c
        self.assertEqual(client.call('get_orders', state='in_progress')['counts']['in_progress'], 2)
        client.call('cancel_orders', orderIds=[c])
        client.call('advance_time', seconds=60, until='orders_settled')
        states = {o['orderId']: o['state'] for o in client.call('get_orders')['orders']}
        self.assertEqual(states, {a: 'cancelled', b: 'completed', c: 'cancelled'})
        self.assertEqual(client.call('inspect_building', x=9, y=13)['buildings'], [])
        rows = client.call('cancel_orders', orderIds=[b, c])['results']
        self.assertEqual([r['reason'] for r in rows], ['already_completed', 'already_cancelled'])
        self.assertEqual(self.reasons(self.place(client, ladder(9, 13))), ['planned'])

    def test_materials(self):
        client = self.open('--scenario', 'shaft')
        rows = self.place(client, *[tile(x, 13, material='SandStone') for x in (10, 11, 12)],
                          ladder(13, 13, material='Granite'))
        self.assertNotIn('warnings', rows[1])
        short = rows[2]['warnings'][0]
        self.assertEqual((short['code'], short['availableKg'], short['heldByEarlierOrdersKg'],
                          short['shortKg']), ('insufficient_materials', 500, 400, 100))
        self.assertEqual(rows[3]['warnings'][0]['shortKg'], 100)
        end = client.call('advance_time', seconds=200, until='orders_settled')
        self.assertEqual(end['orders'], {'completed': 2, 'planned': 2})
        alerts = client.call('get_alerts')
        self.assertEqual({o['blocked']['code'] for o in alerts['blockedOrders']}, {'insufficient_materials'})
        self.assertIn('Missing building materials', [a['title'] for a in alerts['notifications']['items']])
        self.assertEqual(client.call('get_resources')['colony']['kg']['SandStone'], 100)
        # Digging one sandstone cell yields enough to unblock the third tile only.
        self.place(client, dig(8, 14))
        client.call('advance_time', seconds=200, until='orders_settled')
        states = {o['material']: o['state'] for o in client.call('get_orders')['orders'] if o.get('material')}
        self.assertEqual(states, {'SandStone': 'completed', 'Granite': 'planned'})
        self.assertEqual(client.call('get_resources')['colony']['kg']['SandStone'], 100 + 500 - 200)

    def test_default_material_never_picks_an_absent_one(self):
        client = self.open('--scenario', 'shaft')
        rows = self.place(client, *[ladder(x, 13) for x in range(8, 14)], ladder(18, 13), ladder(18, 12))
        self.assertEqual({r['material'] for r in rows}, {'SandStone'})
        self.assertEqual(sum('warnings' in r for r in rows), 3)

    def test_unreachable_stays_planned(self):
        client = self.open('--scenario', 'shaft')
        self.place(client, ladder(10, 22))         # the lower room has no way in
        end = client.call('advance_time', seconds=600, until='orders_settled')
        self.assertLess(end['elapsedSeconds'], 1)
        order = client.call('get_orders')['orders'][0]
        self.assertEqual((order['state'], order['blocked']['code']), ('planned', 'unreachable'))


class Time(Case):
    def test_advance_and_events(self):
        client = self.open('--scenario', 'shaft')
        still = client.call('advance_time', seconds=600, until='orders_settled')
        self.assertEqual((still['elapsedSeconds'], still['stopReason']), (0, 'orders_settled'))
        self.assertEqual(client.call('advance_time', seconds=7)['clock']['seconds'], 7)
        self.place(client, dig(12, 14), ladder(12, 14))
        first = client.call('advance_time', seconds=600, until='order_completed')
        self.assertEqual(first['stopReason'], 'order_completed')
        self.assertEqual(first['events'][-1]['type'], 'order_completed')
        self.assertTrue(first['paused'])
        self.assertEqual(first['orders'], {'completed': 1, 'planned': 1})
        self.assertEqual(client.call('pause'), dict(paused=True, clock=first['clock']))

    def test_one_long_run_equals_many_short_ones(self):
        ends = []
        for pieces in ([60], [1] * 60, [7, 13, 40]):
            client = self.open('--scenario', 'shaft')
            self.place(client, dig(12, 14), ladder(12, 14), tile(9, 13), dig(27, 13))
            for seconds in pieces:
                client.call('advance_time', seconds=seconds)
            ends.append(client.call('get_status')['revision'])
        self.assertEqual(len(set(ends)), 1)

    def test_reset_and_replay(self):
        client = self.open('--scenario', 'shaft')
        start = client.call('view')
        client.call('set_camera', x=12, y=14, width=20, height=20)
        ids = [r['orderId'] for r in self.place(client, dig(12, 14), dig(11, 14), ladder(12, 14), dig(2, 2))
               if 'orderId' in r]
        client.call('cancel_orders', orderIds=ids[1:2])
        client.call('advance_time', seconds=33)
        client.call('pause')
        end, journal = client.call('get_status')['revision'], client.call('get_journal')
        self.assertEqual([e['tool'] for e in journal['entries']],
                         ['set_camera', 'place_orders', 'cancel_orders', 'advance_time', 'pause'])
        self.assertEqual(client.call('get_journal', fromSeq=4)['entries'], journal['entries'][3:])
        other = self.open('--scenario', 'shaft')                 # a different process
        self.assertIsNone(replay(other, journal['entries']))
        self.assertEqual(other.call('get_status')['revision'], end)
        changed = json.loads(json.dumps(journal['entries']))
        changed[3]['arguments']['seconds'] = 32
        self.assertEqual(replay(other, changed)['seq'], 4)
        client.call('reset')
        self.assertEqual(client.call('view'), start)
        self.assertEqual(client.call('get_orders')['orders'], [])
        self.assertEqual(client.call('get_journal')['total'], 0)
        self.assertEqual(client.call('get_status')['episode'], 2)

    def test_replay_command(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'journal.json')
            run = [sys.executable, '-B', str(ROOT / 'run.py')]
            steps = ['place_orders {"orders":[{"type":"dig","x":12,"y":14}]}', 'advance_time {"seconds":9}']
            done = subprocess.run(run + ['call', '--scenario', 'shaft', '--journal', path, *steps],
                                  capture_output=True, cwd=folder)
            self.assertEqual(done.returncode, 0, done.stderr)
            done = subprocess.run(run + ['replay', '--scenario', 'shaft', path], capture_output=True)
            self.assertEqual((done.returncode, json.loads(done.stdout)['match']), (0, True))
            done = subprocess.run(run + ['replay', '--scenario', 'bridge', path], capture_output=True)
            self.assertEqual((done.returncode, json.loads(done.stdout)['match']), (1, False))


@unittest.skipUnless(BUNDLES and EXPORTS, 'recorded data is not present')
class Recorded(Case):
    def test_orders_stay_plans(self):
        folder = BUNDLES[0]
        files = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        client = self.open('--recorded', folder)
        start = client.call('get_status')
        self.assertEqual((start['synthetic'], start['paused'], start['clock']), (False, True, {'known': False}))
        view = client.call('view')
        rock = next((x, y) for y, row in enumerate(view['rows']) for x, c in enumerate(row)
                    if view['legend'][c][0] == 'Katairite')
        row, = self.place(client, dig(*rock))
        self.assertEqual((row['status'], row['warnings'][0]['code']), ('planned', 'dig_skill_unknown'))
        self.fails('time_not_available', client, 'advance_time', seconds=5)
        self.assertEqual(client.call('get_orders')['orders'][0]['state'], 'planned')
        client.call('reset')
        self.assertEqual(client.call('get_status')['revision'], start['revision'])
        self.assertEqual({p: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}, files)

    def test_unknown_is_reported_as_unknown(self):
        client = self.open('--recorded', BUNDLES[2])
        self.assertEqual(client.call('get_resources')['colony'], {'known': False})
        self.assertEqual(client.call('get_alerts')['notifications'], {'known': False})
        people = client.call('inspect_duplicant')['duplicants']
        self.assertEqual(len(people), 10)
        self.assertIsNone(people[0]['stressPercent'])
        self.assertIsNone(people[0]['activity'])

    def test_recorded_blueprint_and_neutronium(self):
        client = self.open('--recorded', BUNDLES[3])
        rows = self.place(client, dig(23, 12), ladder(23, 12), tile(14, 1), ladder(16, 5), dig(19, 0))
        self.assertEqual(self.reasons(rows),
                         ['undiggable', 'undiggable', 'occupied', 'occupied', 'constructed_tile'])
        found = client.call('inspect_building', x=14, y=1)['buildings'][0]
        self.assertEqual((found['kind'], found['id']), ('blueprint', 'InsulationTile'))
        client.call('reset')

    def test_terrain_only_export(self):
        client = self.open('--recorded', EXPORTS['46cae37b'])
        view = client.call('view')
        self.assertEqual((view['hiddenCells'], view['objects'], view['duplicants']), (276, None, None))
        self.assertEqual(client.call('inspect_tile', x=0, y=0),
                         dict(x=0, y=0, visible=False, unknown=True))
        self.assertIsNone(client.call('inspect_building', x=15, y=8)['buildings'])
        self.assertEqual(client.call('inspect_duplicant'), dict(known=False, duplicants=None))
        self.assertIsNone(client.call('get_resources')['looseInView'])
        rows = self.place(client, dig(0, 0), dig(20, 3), ladder(15, 8))
        self.assertEqual(self.reasons(rows), ['unknown_cell', 'occupancy_unknown', 'occupancy_unknown'])

    def test_bad_sources_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / BUNDLES[0].name
            bad.mkdir()
            for name in ('Manifest.json', 'C_Structured.json', 'Inspection.json'):
                (bad / name).write_bytes((BUNDLES[0] / name).read_bytes())
            self.assertEqual(self.open('--recorded', bad).call('get_status')['window'], [47, 25])
            text = (bad / 'Inspection.json').read_bytes()
            (bad / 'Inspection.json').write_bytes(text.replace(b'Oxygen', b'Vacuum', 1))
            broken = Path(folder) / 'broken.json'
            broken.write_text('{"version": 9}')
            for path in (bad, broken, Path(folder) / 'missing.json'):
                with self.assertRaises(ConnectionError) as caught:
                    self.open('--recorded', path, stderr=subprocess.DEVNULL)
                self.assertIn('exit code 2', str(caught.exception))


class Adapter(Case):
    def stub(self, mode, **options):
        client = McpClient(STUB + [mode], **options)
        self.addCleanup(client.close)
        return client.__enter__()

    def test_ladder_is_planned_only_when_seen(self):
        client = self.stub('ok')
        self.assertEqual(client.call('get_status')['capabilities'], ['ladder'])
        rows = self.place(client, ladder(5, 5), ladder(3, 5), ladder(11, 5), dig(5, 6), tile(5, 5), ladder(5, 5))
        self.assertEqual(self.reasons(rows), ['planned', 'already_built', 'unknown_cell', 'not_supported',
                                              'not_supported', 'already_planned'])
        self.assertEqual(client.call('get_orders')['orders'][0]['evidence'], 'blueprint')
        for name, arguments in (('advance_time', dict(seconds=1)), ('reset', {}),
                                ('cancel_orders', dict(orderIds=['o1']))):
            with self.assertRaises(ToolFailure):
                client.call(name, **arguments)
        self.assertEqual(client.call('get_orders')['counts'], {'planned': 1})

    def test_silent_and_refused(self):
        client = self.stub('silent')
        self.assertEqual(self.reasons(self.place(client, ladder(5, 5))), ['unconfirmed'])
        self.assertEqual(client.call('get_orders')['orders'][0]['evidence'], 'absent')
        self.assertEqual(self.reasons(self.place(client, ladder(5, 5))), ['already_planned'])  # no resend
        client = self.stub('refuse')
        self.assertEqual(self.reasons(self.place(client, ladder(5, 5))), ['game_refused'])
        self.assertEqual(client.call('get_orders')['orders'], [])

    def test_crash_is_not_retried_or_hidden(self):
        client = self.stub('crash', stderr=subprocess.DEVNULL)
        reply = client.call('place_orders', orders=[ladder(5, 5), ladder(6, 5)])
        self.assertEqual(reply['batchWarnings'][0]['code'], 'dispatch_failed')
        self.assertNotIn('pipe closed', json.dumps(reply))
        self.assertEqual([r['status'] for r in reply['results']], ['planned', 'unconfirmed'])

    def test_unpaused_game_gets_no_orders(self):
        client = self.stub('running')
        self.fails('not_paused', client, 'place_orders', orders=[ladder(5, 5)])
        self.assertEqual(client.call('pause')['paused'], False)


class IndependentTask(Case):
    def test_bridge_every_layout(self):
        for name, width in (('bridge', 5), ('bridge-wide', 8), ('bridge-mirrored', 6)):
            with self.subTest(name):
                client = self.open('--scenario', name)
                result = bridge_gap(client, log=lambda _: None)
                self.assertTrue(result['done'])
                self.assertEqual(len(result['gap']), width)
                self.assertGreater(result['dug'], 0)
                journal = client.call('get_journal')['entries']
                self.assertIsNone(replay(client, journal))


if __name__ == '__main__':
    unittest.main()
