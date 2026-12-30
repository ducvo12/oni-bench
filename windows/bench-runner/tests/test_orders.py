"""get_orders and the identity of orders offline: the real server on game/OrderReader.cs, Identity.cs and the readers of the other tools, compiled with the
stand-ins of stub/, then the whole runner. ONI is not touched.

This shows which orders come back, what a filter does, and that an ID never stands for something else, also when the game uses a number of its own again.
That the marks and errands of the installed game are where the reader looks is checked by game/contract.ps1. Real orders need a live run.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from test_inspect import GONE, Things
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import orders           # noqa: E402

FIELDS = ['id', 'action', 'target', 'x', 'y', 'w', 'h', 'priority']
MARKS = ('sweep', 'Ore Four'), ('uproot', 'Buried Muckroot'), ('wrangle', 'Stone Hatch'), ('attack', 'Stone Hatch'), ('disinfect', 'Door'), ('empty_pipe', 'Liquid Pipe'), ('empty_pipe', 'Long Rail'), \
    ('deconstruct', 'Door')
# What waits: the object, the setting, two values, and whether its errand has the priority of the object
WAITING = [('Machine', 'enabled', False, None, True), ('Machine', 'switched_on', True, None, True), ('Valve', 'flow_rate', 5000, 3000, True), ('Door', 'door_state', 'open', 'locked', True),
           ('Suit Dock', 'request_suit', True, None, True), ('Farm Tile', 'plant', 'BasicPlant', None, True), ('Geotuner', 'geyser', None, None, True), ('Storage Tile', 'stored_item', 'Iron Ore', None, True),
           ('Switch', 'switched_on', True, None, False), ('Geothermal Vent', 'connected', True, None, False)]
# Buttons that somebody still has to carry out, and what takes them back
BUTTONS = [('Gas Tank', 'empty_storage', 'cancel_empty'), ('Desalinator', 'empty_desalinator', None), ('Outhouse', 'clean_toilet', None), ('Vat', 'empty', 'cancel_empty'), ('Statue', 'carve', 'cancel_carve'),
           ('Hatchling', 'meatify', 'cancel_meatify'), ('Locker', 'rummage', 'cancel_rummage'), ('Cryotank', 'defrost_friend', None), ('New Vent', 'analyze', 'cancel_analysis'), ('Beacon', 'activate', 'cancel_activation'),
           ('Portal', 'open_portal', 'cancel_activation'), ('Fossil', 'excavate_fossil', 'cancel_excavation'), ('Dig Site', 'excavate_site', 'cancel_excavation'), ('Heat Plant', 'start', 'cancel_start'),
           ('Tech Portal', 'unlock', 'cancel'), ('Rover Maker', 'restore_building', 'cancel'), ('Gravitas Locker', 'open', 'open'), ('Vacillator', 'recharge', 'cancel_recharge'), ('Dispenser', 'dispense_item', 'cancel_order'),
           ('Sealed Door', 'submit_bioscan', None)]


class Orders(Things):
    """The stand-in colony with orders of every kind, and more of them in the fog"""

    def __init__(self, run, *known, steps=()):
        super().__init__(run, *known, steps=('works', 'orders', *steps))

    def answer(self, line):
        name, world, *rest = line.split('|')
        if name not in ('get_orders', 'get_map'):
            return super().answer(line)
        self.asked.append(line)
        file = f'{name[4:]}.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line if name == 'get_orders' else ','.join([world, *rest]))), encoding='utf-8')
        return file

    def list(self, **given):
        """The rows as dicts"""
        bad, body = self.call('get_orders', given)
        assert not bad and set(body) <= {'orders', 'incomplete'}, body
        self.body = body
        if 'orders' not in body:
            return []
        assert body['orders']['fields'] == FIELDS and body['orders']['rows'], body
        return [dict(zip(FIELDS, row, strict=True)) for row in body['orders']['rows']]

    def one(self, **given):
        """Without the second set of things at 28 and 29"""
        row, = [r for r in self.list(**given) if r['x'] not in (28, 29)]
        return row

    def act(self, name, action):
        bad, body = self.call('configure', dict(id=self.id[name], action=action))
        assert not bad and body.pop('id') == self.id[name], body
        return body

    def now(self, name, setting):
        return self.ids(self.id[name])['configuration'][0][setting]

    def no(self, given):
        bad, body = self.call('get_orders', given)
        assert bad and set(body) == {'error'}, body
        return body['error']

    def gone(self, *ids):
        """Do these stand for nothing any more, for every tool?"""
        return self.ids(*ids) == dict(errors=[dict(id=n, error=GONE) for n in ids]) \
            and all(self.call('get_configure', dict(id=n)) == self.call('configure', dict(id=n, settings=dict(enabled=True))) == (True, dict(error=GONE)) for n in ids)


class OrdersTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, steps=()):
        s = Orders(self.run_reader, *known, steps=steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- what is listed

    def test_every_action(self):
        s = self.open('Valve', steps=['mop=6,50', *(f'mark={a},{n}' for a, n in MARKS), 'ore=Cuprite,Brick,5,27', 'haul=Brick,9,28'])
        s.set('Valve', flow_rate=5000)
        rows = s.list()
        self.assertEqual({r['action'] for r in rows}, set(orders.ACTIONS))
        self.assertNotIn('incomplete', s.body)
        found = {(r['action'], r['target'], r['x'], r['y'], r['w'], r['h'], r['priority']) for r in rows}
        self.assertLessEqual({
            ('wrangle', 'Stone Hatch', 22, 22, 1, 1, 8), ('attack', 'Stone Hatch', 22, 22, 1, 1, 8), ('disinfect', 'Door', 3, 42, 1, 1, 5), ('deconstruct', 'Door', 3, 42, 1, 1, 5),
            ('empty_pipe', 'Liquid Pipe', 21, 13, 1, 1, 5), ('empty_pipe', 'Long Rail', 2, 50, 1, 1, 5), ('sweep', 'Ore Four', 4, 48, 1, 1, None), ('uproot', 'Buried Muckroot', 21, 20, 1, 1, None),
            ('build', 'Liquid Pump', 21, 17, 2, 2, 5), ('build', 'Liquid Pipe', 22, 13, 1, 1, 5), ('dig', 'Sandstone', 22, 9, 1, 1, None), ('deconstruct', 'Cot', 20, 11, 2, 2, 5)}, found)
        self.assertEqual(len(rows), len({r['id'] for r in rows}))
        self.assertEqual([r['id'] for r in rows], list(range(2, len(rows) + 2)), 'new IDs in reading order')
        self.assertEqual(s.list(), rows)
        # Every one by its ID, and by its tile
        for r in rows:
            got, = s.ids(r['id'])['orders']
            self.assertEqual({k: got[k] for k in FIELDS}, r)
            self.assertEqual(got['building_id'], 1 if r['action'] == 'configure' else None)
            self.assertEqual(s.call('get_configure', dict(id=r['id'])), (True, dict(error='not_configurable')), 'there, but without settings')
        there = s.cells((22, 22), (3, 42), filters=['orders'])['orders']
        self.assertEqual([{k: r[k] for k in FIELDS} for r in there], sorted((r for r in rows if (r['x'], r['y']) in ((22, 22), (3, 42))), key=lambda r: r['id']))
        self.assertEqual(s.cells((22, 22), filters=['critters'])['critters'][0]['type'], 'Stone Hatch')

    def test_the_same_ids_as_the_map(self):
        view = dict(x=0, y=8, w=30, h=45, anchor='bottom_left', overlays=['priorities.orders', 'orders'])
        for first in 'map', 'orders':
            s = self.open(steps=['mark=sweep,Ore Four'])
            if first == 'orders':
                s.list()
            bad, body = s.call('get_map', view)
            self.assertFalse(bad, body)
            shown = {tuple(r) for b in body['boards'] for r in b.get('orders', dict(rows=[]))['rows']}
            self.assertGreater(len(shown), 8)
            self.assertLessEqual(shown, {tuple(r.values()) for r in s.list()}, first)

    def test_fog(self):
        s = self.open(steps=['dig=35,45'])
        text = json.dumps(s.list())
        self.assertNotIn('Hidden', text)
        self.assertEqual([r for r in s.list() if r['x'] >= 30 or r['x'] + r['w'] > 31], [])
        same = self.open()
        same.run = lambda _, *steps: self.run_reader('hidden', *steps)
        self.assertEqual(same.list(), self.open().list(), 'the same IDs, whatever is behind the fog')
        self.assertEqual(sorted(s.saved()['ids'].values()), [r['id'] for r in s.list()], 'no ID for what is hidden')

    def test_nothing_is_changed(self):
        s = self.open(steps=[f'mark={a},{n}' for a, n in MARKS])
        s.did()
        before = s.saved()
        s.list(world=1, actions=['dig'])
        self.assertEqual((s.did(), s.saved()['views'], s.saved()['world']), ([], before['views'], 1))

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,21', 'discover=5@9', 'dig=66,3', 'dig=110,3', 'mark=sweep,Ore Four'])
        self.assertEqual(s.no(dict(world=3)), 'World unavailable')
        s.then('discover=7@20')
        five, = s.list(world=2)
        seven, = s.list(world=3)
        self.assertEqual([(r['action'], r['x']) for r in (five, seven)], [('dig', 110), ('dig', 66)])
        home = s.list()
        self.assertNotIn(110, [r['x'] for r in home])
        self.assertEqual(len({r['id'] for r in (five, seven, *home)}), len(home) + 2, 'one sequence for all worlds, apart from their own numbers')
        self.assertEqual({o['world'] for o in s.ids(five['id'], seven['id'])['orders']}, {2, 3})
        s.server.save(dict(s.saved(), world=2))
        self.assertEqual(s.list(), [five], 'the world that get_map shows')
        self.assertEqual(s.list(world=1), home)
        self.assertEqual(s.saved()['world'], 2)
        s.then('leave=5')
        self.assertEqual({s.no(given) for given in (dict(world=2), {}, dict(world=4), dict(world=9999), dict(world=10 ** 9), dict(world=0), dict(world=-1))}, {'World unavailable'})
        self.assertTrue(s.gone(five['id']))

    # ---- filters

    def test_filters(self):
        s = self.open(steps=[f'mark={a},{n}' for a, n in MARKS])
        hatch = s.list(actions=['attack', 'wrangle', 'attack'])
        self.assertEqual([r['id'] for r in hatch], [1, 2], 'what is filtered takes no ID')
        self.assertEqual(s.saved()['last'], 2)
        everything = s.list()

        def those(test):
            return [r for r in everything if test(r)]
        self.assertEqual(s.list(targets=['stonehatch']), hatch)
        self.assertEqual(s.list(targets=['Liquid Pipe', ' LIQUIDPUMP']), those(lambda r: r['target'] in ('Liquid Pipe', 'Liquid Pump')))
        self.assertEqual(s.list(priorities=[8]), hatch)
        self.assertEqual(s.list(priorities=[None]), those(lambda r: r['priority'] is None))
        self.assertEqual(s.list(priorities=[8, 5]), those(lambda r: r['priority'] in (5, 8)))
        both = s.list(actions=['deconstruct', 'disinfect'], targets=['door'], priorities=[5])
        self.assertEqual([r['action'] for r in both], [r['action'] for r in those(lambda r: r['target'] == 'Door')])
        self.assertEqual(s.list(actions=['dig'], targets=['Door']), [], 'every filter must match')
        self.assertEqual((s.body, s.list(targets=['Hidden Valve']), s.list(priorities=['!'])), ({}, [], []))
        self.assertEqual(s.saved()['last'], len(everything))
        s.then('top=Stone Hatch')
        self.assertEqual(s.list(priorities=['!']), [{**r, 'priority': '!'} for r in hatch], 'the yellow alert')
        self.assertEqual(s.list(priorities=[8]), [])

    def test_invalid_requests(self):
        s = self.open()
        before = s.saved()
        for given in (dict(actions=[]), dict(targets=[]), dict(priorities=[]), dict(actions='dig'), dict(actions=['Dig']), dict(actions=['repair']), dict(actions=[1]), dict(actions=[['dig']]), dict(actions=None),
                      dict(targets=[1]), dict(targets=['']), dict(targets='Tile'), dict(priorities=[0]), dict(priorities=[10]), dict(priorities=[True]), dict(priorities=[5.0]), dict(priorities=['5']),
                      dict(priorities=[[5]]), dict(priorities=5), dict(world='1'), dict(world=True), dict(world=1.0), dict(world=None), dict(filters=['dig']), dict(x=1), []):
            self.assertNotEqual(s.no(given), 'The orders are unavailable.', given)
        self.assertEqual((s.asked, s.saved()), ([], before), 'refused before anything is looked up')

    # ---- configuration

    def test_configuration_orders(self):
        """One order for every setting that waits. Its ID leads to the building and to what was asked for."""
        s = self.open(*dict.fromkeys(w[0] for w in WAITING), 'Steam Vent')
        for name, setting, value, _, errand in WAITING:
            with self.subTest(f'{name} {setting}'):
                before = {r['id'] for r in s.list(actions=['configure'])}
                value = s.id['Steam Vent'] if setting == 'geyser' else value
                self.assertEqual(s.set(name, **{setting: value}), dict(pending={setting: value}))
                new, = [r for r in s.list(actions=['configure']) if r['id'] not in before]
                got = s.ids(new['id'])
                self.assertEqual({k: got['orders'][0][k] for k in FIELDS}, new)
                self.assertEqual(got['orders'][0]['building_id'], s.id[name])
                self.assertEqual(new['priority'] is not None, errand)
                change, = got['requested_changes']
                self.assertEqual((change['order_id'], change['setting'], change['requested']), (new['id'], setting, value))
                self.assertNotEqual(change['current'], value)
                self.assertEqual(set(got), {'orders', 'requested_changes'})
                waits, = s.ids(s.id[name])['pending_configuration']
                self.assertEqual((waits['building_id'], waits[setting]), (s.id[name], value))
        rows = s.list(actions=['configure'])
        self.assertEqual((len(rows), len({r['id'] for r in rows})), (len(WAITING), len(WAITING)))
        # Exactly what the buildings say
        waits = {(p['building_id'], k) for p in s.ids(*dict.fromkeys(s.id[w[0]] for w in WAITING))['pending_configuration'] for k, v in p.items() if k != 'building_id' and v is not None}
        got = s.ids(*(r['id'] for r in rows))
        owner = {o['id']: o['building_id'] for o in got['orders']}
        self.assertEqual({o['world'] for o in got['orders']}, {1})
        self.assertLessEqual(waits, {(owner[c['order_id']], c['setting']) for c in got['requested_changes']})
        self.assertEqual({r['unit'] for r in got['requested_changes']}, {None, 'g/s'})

    def test_a_setting_at_once_is_no_order(self):
        s = self.open('Storage Bin', 'Fast Valve', 'Door')
        for name, given in ('Storage Bin', dict(capacity_kg=50)), ('Fast Valve', dict(flow_rate=5)), ('Door', dict(door_state='auto')):
            self.assertEqual(set(s.set(name, **given)), {'applied'})
        self.assertEqual(s.list(actions=['configure']), [])

    def test_automation_orders_nothing(self):
        s = self.open('Door', steps=['automate=Door'])
        self.assertEqual(s.ids(1)['pending_configuration'], [dict(building_id=1, door_state='locked')])
        self.assertEqual(s.list(targets=['Door']), [])

    def test_the_crew_is_called_once(self):
        """The cabin and the control station both have the button."""
        s = self.open('Command Capsule', 'Ada')
        s.set('Command Capsule', crew=[2])
        self.assertEqual(s.set('Command Capsule', summon_crew=True), dict(pending=dict(summon_crew=True)))
        call = s.one(actions=['configure'])
        self.assertEqual((call['target'], call['priority']), ('Command Capsule', None))
        self.assertEqual(s.ids(call['id'])['orders'][0]['building_id'], 1)
        s.then('that=boarded')
        self.assertEqual((s.list(actions=['configure']), s.gone(call['id'])), ([], True))

    def test_unreadable_controls(self):
        s = self.open()
        s.list()
        self.assertNotIn('incomplete', s.body, 'a fault in settings that never wait hides no order')
        body, _ = orders.render({}, dict(orders=[], faults=['Doors: Exception']), {}, 0)
        self.assertEqual(body, dict(incomplete=True))

    # ---- buttons

    def button(self, *known):
        s = self.open(*known)
        if 'Vacillator' in known:
            s.act('Vacillator', 'complete_neural_process')
        return s

    def test_button_orders(self):
        """A button that a duplicant still has to carry out is one order until it is done, whatever the game keeps about it."""
        for name, action, _ in BUTTONS:
            with self.subTest(f'{name} {action}'):
                s = self.button(name)
                self.assertEqual(s.list(actions=['configure']), [])
                self.assertEqual(s.act(name, action), dict(pending=dict(action=action)))
                row, = s.list(actions=['configure'])
                self.assertEqual((s.list(actions=['configure']), s.saved()['last']), ([row], row['id']), 'the same one')
                self.assertNotIn('incomplete', s.body)
                self.assertIsNotNone(row['priority']) if name != 'New Vent' else None
                got = s.ids(row['id'])
                self.assertEqual(set(got), {'orders', 'requested_changes'})
                self.assertEqual(({k: got['orders'][0][k] for k in FIELDS}, got['orders'][0]['building_id']), (row, 1))
                self.assertEqual(got['requested_changes'], [dict(order_id=row['id'], setting='action', requested=action, current=None, unit=None)])
                self.assertNotIn('action', json.dumps(s.ids(1).get('pending_configuration', [])), 'the settings of an object are only those that it has')
                self.assertEqual(s.call('get_configure', dict(id=row['id'])), (True, dict(error='not_configurable')))
                s.then(f'carried={name}')
                self.assertEqual((s.list(actions=['configure']), s.gone(row['id'])), ([], True))

    def test_buttons_pressed_again(self):
        """Taken back and pressed again, with and without a look between"""
        for look in True, False:
            for name, action, back in BUTTONS:
                if not back:
                    continue
                with self.subTest(f'{name} {action}', look=look):
                    s = self.button(name)
                    s.act(name, action)
                    first, = s.list(actions=['configure'])
                    self.assertEqual(s.act(name, back), dict(applied=dict(action=back)))
                    if look:
                        self.assertEqual(s.list(actions=['configure']), [])
                    s.act(name, action)
                    self.assertTrue(s.gone(first['id']), 'the old ID does not stand for the new request')
                    second, = s.list(actions=['configure'])
                    self.assertGreater(second['id'], first['id'])

    def test_buttons_carried_out_and_pressed_again(self):
        for name, action, _ in BUTTONS:
            if action in ('empty_storage', 'clean_toilet', 'empty_desalinator', 'recharge', 'dispense_item', 'open'):
                with self.subTest(action):
                    s = self.button(name)
                    s.act(name, action)
                    first, = s.list(actions=['configure'])
                    s.then(f'carried={name}')
                    s.act(name, 'open' if action == 'open' else action)
                    self.assertTrue(s.gone(first['id']))
                    again, = s.list(actions=['configure'])
                    self.assertGreater(again['id'], first['id'])
                    self.assertEqual(s.ids(again['id'])['requested_changes'][0]['requested'], 'close' if action == 'open' else action)

    def test_what_empties_itself_is_no_order(self):
        s = self.open(steps=['full=Desalinator', 'full=Outhouse'])
        self.assertEqual(s.list(actions=['configure']), [])

    def test_buttons_at_once_are_no_order(self):
        s = self.open('Beeta Hive', 'Counter')
        s.act('Beeta Hive', 'cancel_autoharvest')
        s.act('Beeta Hive', 'enable_autoharvest')
        s.act('Counter', 'reset_counter')
        self.assertEqual(s.list(actions=['configure']), [])

    def test_a_launch_is_ordered_once(self):
        """Every module and the platform have the button. The platform has the order, and a signal is none."""
        s = self.open('Command Capsule', 'Platform', steps=['that=ready'])
        s.act('Command Capsule', 'launch')
        row, = s.list(actions=['configure'])
        self.assertEqual((row['target'], row['priority'], s.ids(row['id'])['orders'][0]['building_id']), ('Platform', None, 2))
        s.act('Platform', 'cancel_launch')
        s.act('Command Capsule', 'launch')
        self.assertTrue(s.gone(row['id']))
        again, = s.list(actions=['configure'])
        self.assertGreater(again['id'], row['id'])
        s.then('that=wired')
        self.assertEqual((s.list(actions=['configure']), s.gone(again['id'])), ([], True))

    # ---- harvests

    def crop(self, s):
        return [r for r in s.list(actions=['harvest']) if r['target'] == 'Crop']

    def test_automatic_harvests(self):
        s = self.open(steps=['ripe=Crop', 'ripe=Other Crop'])
        self.assertEqual(self.crop(s), [], 'nobody ordered it')
        there, = s.cells((9, 58), filters=['orders'])['orders']
        self.assertEqual((there['action'], there['target']), ('harvest', 'Crop'), 'inspection and the map still show what is going on')
        s.then('harvest=Crop')
        row, = self.crop(s)
        self.assertEqual((row['id'], row['priority']), (there['id'], 5), 'the player has ordered the same errand')
        self.assertEqual({r['target'] for r in s.list(actions=['harvest'])} & {'Other Crop'}, set())
        s.then('spare=Crop')
        self.assertTrue(s.gone(row['id']))
        s.then('harvest=Crop')
        again, = self.crop(s)
        self.assertGreater(again['id'], row['id'])

    def test_a_harvest_before_it_is_ripe(self):
        """Only the setting changes then, and the game starts the harvest later."""
        s = self.open(steps=['spare=Crop', 'harvest=Crop'])
        self.assertEqual(self.crop(s), [])
        s.then('ripe=Crop')
        self.assertEqual(self.crop(s), [])

    def test_no_repair_orders(self):
        self.assertNotIn('repair', orders.ACTIONS)
        self.assertIn('no order for a single repair', orders.DESCRIPTION)

    # ---- the map

    def test_symbols_on_the_map(self):
        """The orders that any object can have, on the default board, and on those of the lines if they are on a line. Never from the fog."""
        s = self.open('Vat', steps=['mark=wrangle,Stone Hatch', 'mark=disinfect,Door', 'mark=attack,Hatchling', 'mark=empty_pipe,Liquid Pipe', 'mark=empty_pipe,Long Rail'])
        s.act('Vat', 'empty')

        def board(name, **view):
            bad, body = s.call('get_map', dict(anchor='bottom_left', overlays=[name], **view))
            self.assertFalse(bad, body)
            return body['boards'][0]

        def at(b, x, y, left):
            line, = [r for r in b['grid'] if r.split(' ')[0] == str(y)]
            return line.split(' ', 1)[1][x - left]
        seen = board('orders', x=0, y=10, w=50, h=50)
        for x, y, symbol, label in (22, 22, 'W', 'wrangle'), (3, 42, 'I', 'disinfect'), (11, 58, 'A', 'attack'), (1, 58, 'C', 'configure'):
            self.assertEqual((at(seen, x, y, 0), seen['legend'][symbol]), (symbol, label))
        rows = [dict(zip(FIELDS, r)) for r in seen['orders']['rows']]
        self.assertNotIn('empty_pipe', {r['action'] for r in rows}, 'lines have boards of their own')
        self.assertNotIn('Hidden', json.dumps(seen))
        self.assertEqual({r['x'] for r in rows if r['x'] >= 30}, set(), 'not the wrangle, attack and empty orders in the fog')
        for net, x, y in ('liquid', 21, 13), ('conveyor', 2, 50):
            lines = board(net + '.orders', x=0, y=10, w=50, h=50)
            self.assertEqual((at(lines, x, y, 0), lines['legend']['E']), ('E', 'empty pipe'))
            self.assertIn('empty_pipe', {r[1] for r in lines['orders']['rows']})
        s.then('mark=attack,Stone Hatch')
        both = board('orders', x=22, y=22, w=1, h=1)
        self.assertEqual((at(both, 22, 22, 22), sorted(r[1] for r in both['orders']['rows'])), ('*', ['attack', 'wrangle']))
        self.assertLessEqual({r['id'] for r in rows} | {r[0] for r in both['orders']['rows']}, {r['id'] for r in s.list()}, 'the IDs of get_orders')

    # ---- identity

    def test_a_critter_that_grows_up(self):
        """It keeps its ID, for every tool. Orders on the baby are over."""
        s = self.open('Hatchling', steps=['mark=wrangle,Hatchling', 'mark=attack,Hatchling'])
        young = [r for r in s.list() if (r['x'], r['y']) == (11, 58)]
        self.assertEqual(len(young), 2)
        s.then('grow=Hatchling,Big Hatch')
        critter, = s.ids(1)['critters']
        self.assertIn('Big Hatch', critter.values())
        self.assertEqual([c['id'] for c in s.cells((11, 58), filters=['critters'])['critters']], [1])
        self.assertTrue(s.gone(*(r['id'] for r in young)))
        self.assertEqual([r for r in s.list() if (r['x'], r['y']) == (11, 58)], [])
        s.then('mark=wrangle,Big Hatch')
        order, = [r for r in s.list() if (r['x'], r['y']) == (11, 58)]
        self.assertGreater(order['id'], max(r['id'] for r in young))
        bad, body = s.call('get_map', dict(x=11, y=58, w=1, h=1, overlays=['entities']))
        self.assertEqual([r[0] for r in body['boards'][0]['entities']['rows']], [1])
        s.restart()
        self.assertEqual(s.ids(1)['critters'], [critter])

    def test_growing_up_and_reused_numbers(self):
        """Neither the number of the baby nor that of the adult leads back to the critter once it is something else's."""
        s = self.open('Hatchling', 'Stone Hatch')
        s.then('grow=Hatchling,Big Hatch', 'grow=Stone Hatch,Bigger Hatch,reuse')
        self.assertEqual([c['id'] for c in s.ids(1, 2)['critters']], [1, 2], 'the second adult has the number that the first baby had')
        s.then('swap=Big Hatch,New Ore', 'swap=Bigger Hatch,Newer Ore')
        self.assertTrue(s.gone(1, 2))
        new = {d['type']: d['id'] for d in s.cells((2, 48), filters=['debris'])['debris']}
        self.assertGreater(min(new['New Ore'], new['Newer Ore']), 2)
        self.assertNotEqual(new['New Ore'], new['Newer Ore'])

    def test_reissued_orders(self):
        """Cancelled and given again, with and without a look between, and for a sweep with the same handle of the game."""
        for look in True, False:
            for action, name in MARKS:
                with self.subTest(f'{action} {name}', look=look):
                    s = self.open(steps=['handle=5', f'mark={action},{name}'])
                    pick = dict(actions=[action], targets=[name])
                    first = s.one(**pick)
                    self.assertEqual(s.one(**pick), first)
                    s.then(f'mark={action},{name}')
                    self.assertEqual(s.one(**pick), first, 'marking it again is no new order')
                    s.then(f'unmark={action},{name}')
                    if look:
                        self.assertEqual(([r for r in s.list(**pick) if r['x'] != 29], s.gone(first['id'])), ([], True))
                    s.then('handle=5', f'mark={action},{name}')
                    self.assertTrue(s.gone(first['id']), 'the old ID does not stand for the new order')
                    second = s.one(**pick)
                    self.assertEqual({**second, 'id': 0}, {**first, 'id': 0})
                    self.assertGreater(second['id'], first['id'])
                    self.assertEqual(s.ids(second['id'], first['id'])['errors'], [dict(id=first['id'], error=GONE)])

    def test_cancelled_configuration(self):
        """Asked for, taken back and asked for again, with and without a look between"""
        for look in True, False:
            for name, setting, value, _, _ in WAITING:
                with self.subTest(f'{name} {setting}', look=look):
                    s = self.open(name, 'Steam Vent')
                    value = 2 if setting == 'geyser' else value
                    old = s.now(name, setting)
                    s.set(name, **{setting: value})
                    first = s.one(actions=['configure'])
                    s.set(name, **{setting: value})
                    self.assertEqual(s.one(actions=['configure']), first, 'asking for the same again')
                    s.set(name, **{setting: old})
                    if look:
                        self.assertEqual(s.list(actions=['configure']), [])
                    s.set(name, **{setting: value})
                    self.assertTrue(s.gone(first['id']), 'the old ID does not stand for the new request')
                    self.assertGreater(s.one(actions=['configure'])['id'], first['id'])

    def test_finished_configuration(self):
        """Carried out, and then the way back is asked for"""
        for name, setting, value, _, _ in WAITING:
            if setting not in ('enabled', 'flow_rate', 'door_state'):
                continue
            with self.subTest(f'{name} {setting}'):
                s = self.open(name)
                old = s.now(name, setting)
                s.set(name, **{setting: value})
                first = s.one(actions=['configure'])
                s.then(f'done={name}')
                self.assertEqual(s.list(actions=['configure']), [])
                s.set(name, **{setting: old})
                self.assertTrue(s.gone(first['id']))
                self.assertGreater(s.one(actions=['configure'])['id'], first['id'])

    def test_changed_requests(self):
        """A valve keeps its errand when another flow is asked for. A door gets a new one."""
        s = self.open('Valve', 'Door')
        s.set('Valve', flow_rate=5000)
        s.set('Door', door_state='open')
        valve, door = s.one(targets=['Valve'], actions=['configure']), s.one(targets=['Door'])
        s.set('Valve', flow_rate=3000)
        s.set('Door', door_state='locked')
        self.assertEqual(s.one(targets=['Valve'], actions=['configure']), valve)
        self.assertEqual(s.ids(valve['id'])['requested_changes'], [dict(order_id=valve['id'], setting='flow_rate', requested=3000, current=10000, unit='g/s')])
        self.assertTrue(s.gone(door['id']))
        self.assertNotEqual(s.one(targets=['Door'])['id'], door['id'])

    def test_a_suit_that_the_game_asks_for_again(self):
        s = self.open('Suit Dock')
        s.set('Suit Dock', request_suit=True)
        first = s.one(actions=['configure'])
        s.then('suit=again')
        self.assertEqual(s.one(actions=['configure']), first)
        s.then('suit=stored', 'suit=again')         # both between two readings
        self.assertTrue(s.gone(first['id']))
        self.assertNotEqual(s.one(actions=['configure'])['id'], first['id'])

    def test_several_orders_on_one_target(self):
        s = self.open('Door', steps=['mark=deconstruct,Door', 'mark=disinfect,Door'])
        s.set('Door', door_state='open')
        rows = s.list(targets=['Door'])
        self.assertEqual({r['action'] for r in rows}, {'deconstruct', 'disinfect', 'configure'})
        self.assertEqual(len({r['id'] for r in rows} | {1}), 4, 'the door keeps its own')
        got = s.ids(1, *(r['id'] for r in rows))
        self.assertEqual(([b['id'] for b in got['buildings']], {o['id']: o['action'] for o in got['orders']}), ([1], {r['id']: r['action'] for r in rows}))
        s.then('unmark=disinfect,Door')
        self.assertEqual(s.list(targets=['Door']), [r for r in rows if r['action'] != 'disinfect'])

    def test_finished_buildings(self):
        """The blueprint, the building in its place and a new order on it all differ, also if Unity gives the building the number of the blueprint."""
        for same in '', ',same':
            with self.subTest(same=same):
                s = self.open(steps=['plan=Ladder,6,50'])
                plan = s.one(targets=['Ladder'])
                s.then('built=Ladder' + same)
                self.assertTrue(s.gone(plan['id']))
                self.assertEqual(s.list(targets=['Ladder']), [])
                ladder, = s.cells((6, 50), filters=['buildings'])['buildings']
                self.assertGreater(ladder['id'], plan['id'])
                s.then('mark=deconstruct,Ladder')
                order = s.one(targets=['Ladder'])
                self.assertEqual(len({plan['id'], ladder['id'], order['id']}), 3)
                self.assertEqual(s.ids(ladder['id'])['buildings'][0]['type'], 'Ladder')
                self.assertTrue(s.gone(plan['id']))

    def test_reused_instance_ids(self):
        """An object, and the orders on it, that Unity's number leads to something else afterwards"""
        s = self.open('Ore Four', 'Door', steps=['mark=sweep,Ore Four', 'mark=deconstruct,Door'])
        s.set('Door', door_state='open')
        old = s.list(targets=['Ore Four', 'Door'])
        self.assertEqual(len(old), 3)
        s.then('swap=Ore Four,New Ore', 'swap=Door,Newer Ore')
        self.assertTrue(s.gone(1, 2, *(r['id'] for r in old)))
        new = s.cells((2, 48), filters=['debris'])['debris']
        self.assertLessEqual({'New Ore', 'Newer Ore'}, {d['type'] for d in new})
        self.assertLess(max(r['id'] for r in old), min(d['id'] for d in new))
        self.assertRegex(' '.join(s.saved()['ids']), r'o\d+g2\b')
        first, = [d for d in new if d['type'] == 'New Ore']
        s.then('swap=New Ore,Third Ore')
        third, = [d for d in s.cells((2, 48), filters=['debris'])['debris'] if d['type'] == 'Third Ore']
        self.assertGreater(third['id'], max(d['id'] for d in new))
        self.assertTrue(s.gone(1, first['id']))

    def test_a_dig_order_again(self):
        s = self.open(steps=['dig=2,9'])

        def there():
            row, = [r for r in s.list(actions=['dig']) if r['x'] == 2]
            return row['id']
        first = there()
        s.then('undig=2,9', 'dig=2,9')
        self.assertGreater(there(), first)
        self.assertTrue(s.gone(first))

    def test_restart(self):
        """Another start of the server in the same run goes on with the IDs, and never gives an old one again."""
        s = self.open('Door', steps=[f'mark={a},{n}' for a, n in MARKS])
        s.set('Door', door_state='open')
        before = s.list()
        sweep, = [r for r in before if r['target'] == 'Ore Four']
        s.restart()
        self.assertEqual(s.list(), before)
        s.then('unmark=sweep,Ore Four')
        s.restart()
        s.then('handle=1', 'mark=sweep,Ore Four')
        self.assertTrue(s.gone(sweep['id']))
        again = s.one(targets=['Ore Four'])
        self.assertGreater(again['id'], max(r['id'] for r in before))
        s.restart()
        self.assertEqual(s.one(targets=['Ore Four']), again)

    def test_long_runs(self):
        """Every ID over many orders on the same things is used once."""
        s, given = self.open('Door'), []
        for n in range(6):
            s.then(*(f'mark={a},{t}' for a, t in MARKS))
            s.set('Door', door_state='locked' if n % 2 else 'open')
            now = [r for r in s.list() if r['x'] not in (28, 29)]
            now = [r for r in now if r['action'] == 'configure' or (r['action'], r['target'].replace(' ', '')) in {(a, t.replace(' ', '')) for a, t in MARKS}]
            self.assertEqual(len(now), 9)
            given += [r['id'] for r in now]
            s.then(*(f'unmark={a},{t}' for a, t in MARKS), 'done=Door')
        self.assertEqual((len(given), len(set(given))), (54, 54))
        self.assertTrue(s.gone(*given[-9:]))

    # ---- the tool

    def test_in_a_script(self):
        s = self.open(steps=['mark=attack,Stone Hatch'])
        self.assertEqual(s.list(actions=['wrangle']), [])
        ok, text = s.server.inner('get_orders', dict(actions=['attack']))
        self.assertEqual((ok, json.loads(text)), (True, dict(orders=dict(fields=FIELDS, rows=[[1, 'attack', 'Stone Hatch', 22, 22, 1, 1, 8]]))))
        ok, text = s.server.inner('get_orders', dict(world=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='World unavailable')))
        self.assertEqual(s.one(actions=['attack'])['id'], 1, 'and the ID is saved')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'get_orders']
        self.assertEqual(tool, orders.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['additionalProperties']), ({'world', 'actions', 'targets', 'priorities'}, False))
        self.assertNotIn('maxItems', json.dumps(tool), 'no cap')
        for word in [*orders.ACTIONS, 'inspect_id', 'incomplete']:
            self.assertIn(word, json.dumps(tool))

    def test_profiles(self):
        """Only map-v1 has it."""
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('get_orders', new['tools'])
        self.assertIn('get_orders', new['calls'])
        self.assertNotIn('orders', json.dumps([old[k] for k in ('tools', 'calls', 'bridge', 'uses') if k in old]))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_orders_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'orders', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_orders'] * 4 + ['get_map', 'run_script', 'submit'])
        first, some, other, bad, view, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:6])
        rows = first['orders']['rows']
        self.assertEqual((first['orders']['fields'], {tuple(r[1:3]) for r in rows}), (FIELDS, {('build', 'Cot')}))
        self.assertTrue(rows)
        self.assertEqual({r[7] for r in some['orders']['rows']}, {7})
        self.assertFalse({r[0] for r in some['orders']['rows']} & {r[0] for r in rows})
        self.assertEqual((other, bad), ({}, dict(error='World unavailable')))
        self.assertLessEqual({r[0] for r in rows}, {r[0] for b in view['boards'] for r in b.get('orders', dict(rows=[]))['rows']}, 'the map shows the same IDs')
        self.assertEqual(script, [len(rows) + 1, 'Cot', dict(error='World unavailable')])
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
