"""cancel of map-v1 offline: the real server on game/CancelOrders.cs and Errands.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in game (stub/Cancel.cs) works as traced in the installed one: the event of the cancel tool reaches every order of an object, a cancelled blueprint is gone
a frame later, and it orders its digs again if only they are cancelled. That the installed game does so is checked by game/contract.ps1. Real orders need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_orders import BUTTONS, MARKS, Orders, WAITING
from test_reader import build

import cancel           # noqa: E402  from agent/, which test_run added
import config           # noqa: E402
import orders           # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
NONE = dict(cancelled=0, actions={})
FAILED = dict(error='The game failed. It is unknown whether something was cancelled.')
GONE, FIXED, NEEDED = cancel.REASONS


def done(**actions):
    return dict(cancelled=sum(actions.values()), actions=actions)


class Cancels(Orders):
    """World 1 is 64 x 60, revealed for x < 30, with sandstone below y = 11 and gas above. World 2 stands at x = 104."""

    def __init__(self, run, *known, steps=(), colony='seen'):
        super().__init__(lambda _, *all_: run(colony, *all_), *known, steps=steps)

    def answer(self, line):
        if not line.startswith('cancel_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'cancel.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def cancel(self, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('cancel', dict(ids=list(ids)) if ids else given)
        assert not bad and list(body) in (['cancelled', 'actions'], ['cancelled', 'actions', 'errors']) and body['cancelled'] == sum(body['actions'].values()), body
        if 'errors' in body:
            assert ids and body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def all(self, **given):
        return {r['id']: r for r in self.list(**given)}

    def digs(self):
        return {(r['x'], r['y']) for r in self.list(actions=['dig'])}

    def frames(self):
        got = self.step('taken')['frames']
        self.steps.pop()
        return got


class CancelTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Cancels(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    def left(self, s, before, *ids):
        """Exactly these are gone. The others are as they were, with their IDs."""
        self.assertEqual(s.all(), {n: r for n, r in before.items() if n not in ids})
        self.assertTrue(not ids or s.gone(*ids))

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        field = [(x, y) for x in range(7, 14) for y in range(2, 9)]
        for given, xs, ys in (dict(x=10, y=5), (10, 10), (5, 5)), (dict(x=10, y=5, w=3, h=2), (10, 12), (5, 6)), (dict(x=10, y=5, w=-3, h=-2), (8, 10), (4, 5)), (dict(x=10, y=5, w=2, h=-3), (10, 11), (3, 5)), \
                (dict(x=10, y=5, w=-1, h=-1), (10, 10), (5, 5)), (dict(x=10, y=5, h=-2), (10, 10), (4, 5)):
            with self.subTest(given):
                s = self.open(steps=[f'dig={x},{y}' for x, y in field])
                before = s.digs()
                tiles = {(x, y) for x, y in field if xs[0] <= x <= xs[1] and ys[0] <= y <= ys[1]}
                self.assertEqual(s.cancel(**given), done(dig=len(tiles)))
                self.assertEqual(s.digs(), before - tiles)

    def test_the_example_of_the_design(self):
        wanted = cancel.settle({"x": 100, "y": 98, "w": -3, "h": -2, "actions": ["sweep", "dig"]})
        self.assertEqual(wanted, dict(world=None, area=[98, 97, 100, 98], actions=['dig', 'sweep']))
        self.assertEqual(cancel.call(wanted, 1, {}), 'cancel_area|1|98|97|100|98|dig,sweep')

    def test_nothing_selected(self):
        s = self.open()
        before = s.all()
        for given in dict(x=22, y=9, w=0), dict(x=22, y=9, h=0), dict(x=22, y=9, w=0, h=0), dict(x=0, y=0, w=0, h=HUGE), dict(x=5, y=55), dict(x=-1, y=5), dict(x=64, y=5, w=HUGE), dict(x=5, y=60, h=9), \
                dict(x=-1, y=59, w=-HUGE, h=-HUGE), dict(x=HUGE, y=HUGE), dict(x=22, y=9, actions=['mop']):
            self.assertEqual(s.cancel(**given), NONE, given)
        self.left(s, before)

    def test_only_the_part_in_the_world(self):
        for given, tiles in (dict(x=-3, y=1, w=5, h=2), {(0, 1), (1, 2)}), (dict(x=1, y=2, w=-HUGE, h=-HUGE), {(0, 1), (1, 2)}), (dict(x=HUGE, y=HUGE, w=-2 * HUGE, h=-2 * HUGE), None), (dict(x=-HUGE, y=-HUGE, w=3 * HUGE, h=3 * HUGE), None):
            with self.subTest(given):
                s = self.open(steps=['dig=0,1', 'dig=1,2', 'dig=9,9'])
                before = s.digs()
                self.assertEqual(s.cancel(**given, actions=['dig'])['actions'], dict(dig=len(tiles or before)))
                self.assertEqual(s.digs(), before - tiles if tiles else set())

    def test_everything(self):
        """No area cap, all actions, and each order once."""
        s = self.open('Valve', 'Door', steps=['mop=6,50', *(f'mark={a},{n}' for a, n in MARKS), 'ripe=Crop', 'harvest=Crop', 'ore=Cuprite,Brick,5,27', 'haul=Brick,9,28'])
        s.set('Valve', flow_rate=5000)
        rows = s.list()
        self.assertEqual({r['action'] for r in rows}, set(orders.ACTIONS))
        got = s.cancel(x=0, y=0, w=64, h=60)
        self.assertEqual(got, done(**{a: n for a in orders.ACTIONS for n in [sum(r['action'] == a for r in rows)] if n}))
        self.assertEqual(list(got['actions']), orders.ACTIONS)
        self.assertEqual(s.list(), [])
        self.assertTrue(s.gone(*(r['id'] for r in rows)))
        self.assertEqual(s.cancel(x=0, y=0, w=64, h=60), NONE)

    def test_a_part_of_the_footprint(self):
        """Any tile takes the whole order, and several take it once."""
        for given in dict(x=21, y=17), dict(x=22, y=18), dict(x=21, y=18, w=2), dict(x=20, y=16, w=4, h=4):
            with self.subTest(given):
                s = self.open()
                before = s.all()
                pump, = [n for n, r in before.items() if r['target'] == 'Liquid Pump' and r['x'] == 21]
                self.assertEqual((before[pump]['w'], before[pump]['h']), (2, 2))
                self.assertEqual(s.cancel(**given, actions=['build']), done(build=1))
                self.left(s, before, pump)

    def test_a_deconstruction(self):
        s = self.open()
        before = s.all()
        cot, = [n for n, r in before.items() if r['action'] == 'deconstruct' and r['x'] == 20]
        self.assertEqual(s.cancel(x=21, y=12), done(deconstruct=1))
        self.left(s, before, cot)
        self.assertEqual(len(s.cells((20, 11), filters=['buildings'])['buildings']), 1, 'the building stays')

    # ---- what else is there

    def test_other_orders_on_the_same_thing(self):
        """The game's own event would take all of them back."""
        for action in 'disinfect', 'deconstruct', 'configure':
            with self.subTest(action):
                s = self.open('Door', steps=['mark=disinfect,Door', 'mark=deconstruct,Door'])
                s.set('Door', door_state='open')
                before = s.all()
                here = {r['action']: n for n, r in before.items() if r['target'] == 'Door'}
                self.assertEqual(set(here), {'disinfect', 'deconstruct', 'configure'})
                self.assertEqual(s.cancel(x=3, y=42, actions=[action]), done(**{action: 1}))
                self.left(s, before, here.pop(action))
                other, last = here.values()
                self.assertEqual(s.cancel(other)['cancelled'], 1)
                self.assertIn(last, s.all())

    def test_overlapping_utilities(self):
        """A pipe to empty, a wire, a dig and a mop on one tile"""
        s = self.open(steps=['mark=empty_pipe,Liquid Pipe', 'dig=21,13', 'plan=Wire,21,13', 'mop=21,13'])
        before = s.all()
        here = {r['action']: n for n, r in before.items() if (r['x'], r['y'], r['w']) == (21, 13, 1)}
        self.assertEqual(set(here), {'empty_pipe', 'dig', 'build', 'mop'})
        self.assertEqual(s.cancel(x=21, y=13, actions=['empty_pipe', 'mop']), done(mop=1, empty_pipe=1))
        self.left(s, before, here['empty_pipe'], here['mop'])
        self.assertEqual(s.cancel(here['dig']), done(dig=1), 'there is no ground, so the wire does not need it')

    def test_stacked_items(self):
        """The game's event would take the sweep of every item on the tile back."""
        s = self.open(steps=['pile=Ore Five,Ore Four', 'mark=sweep,Ore Four', 'mark=sweep,Ore Five'])
        before = s.all()
        sweep, other = [n for n, r in before.items() if (r['action'], r['x'], r['y']) == ('sweep', 4, 48)]
        self.assertEqual(s.cancel(sweep), done(sweep=1))
        self.left(s, before, sweep)
        self.assertEqual(s.cancel(x=4, y=48), done(sweep=1))
        self.left(s, before, sweep, other)

    def test_two_settings_of_one_building(self):
        s = self.open('Machine')
        s.set('Machine', enabled=False, switched_on=True)
        rows = s.all(actions=['configure'])
        one, other = rows
        self.assertEqual(s.cancel(one), done(configure=1))
        self.assertEqual(set(s.all(actions=['configure'])), {other})
        self.assertEqual(s.cancel(x=12, y=50, actions=['configure']), done(configure=1))
        self.assertEqual((s.now('Machine', 'enabled'), s.now('Machine', 'switched_on')), (True, False))

    # ---- IDs

    def test_every_action_by_id(self):
        """Only that order goes, and a new one gets a new ID."""
        for action, name in MARKS:
            with self.subTest(f'{action} {name}'):
                s = self.open(steps=[f'mark={a},{n}' for a, n in MARKS])
                before = s.all()
                mine, = [n for n, r in before.items() if (r['action'], r['target'].replace(' ', '')) == (action, name.replace(' ', '')) and r['x'] < 28]
                self.assertEqual(s.cancel(mine), done(**{action: 1}))
                self.left(s, before, mine)
                self.assertEqual(s.cancel(mine), dict(NONE, errors={mine: GONE}))
                s.then(f'mark={action},{name}')
                new, = set(s.all()) - set(before)
                self.assertGreater(new, max(before))
                self.assertEqual({**s.all()[new], 'id': mine}, before[mine])
                self.assertEqual(s.cancel(mine), dict(NONE, errors={mine: GONE}), 'the old ID does not take the new order back')
                self.assertEqual(s.cancel(new), done(**{action: 1}))

    def test_blueprints_digs_and_mops_by_id(self):
        s = self.open(steps=['mop=6,50', 'dig=5,5'])
        before = s.all()
        ids = [next(n for n, r in before.items() if (r['action'], r['x'], r['y']) == want) for want in (('mop', 6, 50), ('dig', 5, 5), ('build', 21, 17))]
        self.assertEqual(s.cancel(*ids), done(build=1, dig=1, mop=1))
        self.left(s, before, *ids)
        s.then('dig=5,5')
        again, = [r for r in s.list(actions=['dig']) if (r['x'], r['y']) == (5, 5)]
        self.assertGreater(again['id'], max(before))

    def test_mixed_valid_and_stale(self):
        """Every one for itself, repeats count once, and the rows are in the order of the request."""
        s = self.open('Door', 'Stone Hatch', steps=['dig=5,5', 'dig=6,5', 'dig=7,5', 'mark=deconstruct,Door', 'mark=attack,Stone Hatch'])
        ids = {(r['action'], r['x'], r['y']): r['id'] for r in s.list()}
        a, b, c = (ids['dig', x, 5] for x in (5, 6, 7))
        s.then('undig=6,5')
        before = s.all()
        got = s.cancel(9999, a, b, a, 1, b, c, 2, -4, HUGE, 0)
        self.assertEqual(got, dict(done(dig=2), errors={9999: GONE, b: GONE, 1: GONE, 2: GONE, -4: GONE, HUGE: GONE, 0: GONE}))
        self.assertEqual(list(got['errors']), [9999, b, 1, 2, -4, HUGE, 0])
        self.left(s, before, a, c)

    def test_an_object_is_no_order(self):
        """Not its own orders, and not the building that a blueprint became."""
        s = self.open('Door', 'Bed', steps=['mark=deconstruct,Door', 'plan=Shed,5,30'])
        before = s.all()
        plan, = [n for n, r in before.items() if r['target'] == 'Shed']
        self.assertEqual(s.cancel(1, 2), dict(NONE, errors={1: GONE, 2: GONE}))
        self.left(s, before)
        s.then('built=Shed,same')
        shed, = s.cells((5, 30), filters=['buildings'])['buildings']
        self.assertEqual(s.cancel(plan, shed['id']), dict(NONE, errors={plan: GONE, shed['id']: GONE}))
        self.assertEqual(s.cells((5, 30), filters=['buildings'])['buildings'], [shed], 'nothing is taken down')

    def test_ids_that_the_game_cannot_know(self):
        s = self.open()
        self.assertEqual(s.cancel(77, 78), dict(NONE, errors={77: GONE, 78: GONE}))
        self.assertEqual(s.asked, [])

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,21', 'discover=5@9', 'dig=66,3', 'dig=110,3', 'dig=111,3', 'dig=5,3'])
        self.assertEqual(s.call('cancel', dict(x=0, y=0, w=99, h=99, world=3)), (True, dict(error='World unavailable')))
        s.then('discover=7@20')
        away = [r['id'] for r in s.list(world=2)]
        third, = s.list(world=3)
        home = s.all(world=1)
        self.assertEqual(s.cancel(x=0, y=0, w=200, h=4), done(dig=1), 'only the world of the map')
        self.assertEqual((len(s.list(world=2)), len(s.list(world=3)), s.saved()['world']), (2, 1, 1))
        self.assertEqual(s.cancel(x=0, y=0, w=111, h=4, world=2), done(dig=1), 'and the map did not move')
        self.assertEqual(s.saved()['world'], 1)
        more = next(n for n, r in home.items() if r['action'] == 'build')
        self.assertEqual(s.cancel(away[1], third['id'], more, away[0]), dict(done(build=1, dig=2), errors={away[0]: GONE}), 'IDs lead to every world')
        s.server.save(dict(s.saved(), world=2))
        s.then('dig=112,3')
        self.assertEqual(s.cancel(x=112, y=3), done(dig=1), 'the default is the world of the map')
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('cancel', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)

    def test_a_world_that_is_gone(self):
        s = self.open(steps=['reveal=104,0,20,21', 'discover=5@9', 'dig=110,3', 'dig=5,3'])
        five, = s.list(world=2)
        here, = [r for r in s.list(actions=['dig']) if r['x'] == 5]
        s.then('leave=5')
        self.assertEqual(s.cancel(five['id'], here['id']), dict(done(dig=1), errors={five['id']: GONE}))

    # ---- what waits in a setting

    def test_settings_go_back(self):
        """To what holds now. Asked again, it is a new order."""
        for by_id in True, False:
            for name, setting, value, _, _ in WAITING:
                with self.subTest(f'{name} {setting}', by_id=by_id):
                    s = self.open(name, 'Steam Vent')
                    value = 2 if setting == 'geyser' else value
                    old = s.now(name, setting)
                    s.set(name, **{setting: value})
                    first = s.one(actions=['configure'])
                    before = s.all()
                    got = s.cancel(first['id']) if by_id else s.cancel(x=first['x'], y=first['y'], actions=['configure'])
                    self.assertEqual(got, done(configure=1))
                    self.assertEqual(s.now(name, setting), old)
                    self.assertNotIn('pending_configuration', s.ids(1))
                    self.left(s, before, first['id'])
                    s.set(name, **{setting: value})
                    self.assertGreater(s.one(actions=['configure'])['id'], first['id'])

    def test_applied_settings_stay(self):
        s = self.open('Valve', 'Door', 'Storage Bin')
        s.set('Storage Bin', capacity_kg=50)
        s.set('Valve', flow_rate=5000)
        s.set('Door', door_state='open')
        s.then('done=Valve', 'done=Door')
        s.set('Valve', flow_rate=3000)
        self.assertEqual(s.cancel(x=0, y=0, w=64, h=60, actions=['configure']), done(configure=1))
        self.assertEqual((s.now('Valve', 'flow_rate'), s.now('Door', 'door_state'), s.now('Storage Bin', 'capacity_kg')), (5000, 'open', 50))

    def test_automation_is_no_order(self):
        s = self.open('Door', steps=['automate=Door'])
        self.assertEqual(s.cancel(x=3, y=42), NONE)
        self.assertEqual(s.ids(1)['pending_configuration'], [dict(building_id=1, door_state='locked')])

    def test_the_crew(self):
        s = self.open('Command Capsule', 'Ada')
        s.set('Command Capsule', crew=[2])
        s.set('Command Capsule', summon_crew=True)
        call = s.one(actions=['configure'])
        self.assertEqual(s.cancel(call['id']), done(configure=1))
        self.assertEqual((s.now('Command Capsule', 'summon_crew'), s.now('Command Capsule', 'crew')), (False, [2]))

    def button(self, *known, **more):
        s = self.open(*known, **more)
        if 'Vacillator' in known:
            s.act('Vacillator', 'complete_neural_process')
        return s

    def test_buttons(self):
        """With the button that the player has for it, or not at all."""
        for name, action, back in BUTTONS:
            with self.subTest(f'{name} {action}'):
                s = self.button(name)
                s.act(name, action)
                row, = s.list(actions=['configure'])
                area = dict(x=row['x'], y=row['y'], actions=['configure'])
                if not back:
                    self.assertEqual(s.cancel(row['id']), dict(NONE, errors={row['id']: FIXED}))
                    self.assertEqual(s.cancel(**area), NONE, 'it does not count')
                    self.assertEqual(s.list(actions=['configure']), [row], 'and is still there')
                    continue
                self.assertEqual(s.cancel(row['id']), done(configure=1))
                self.assertTrue(s.gone(row['id']))
                s.act(name, action)
                again, = s.list(actions=['configure'])
                self.assertGreater(again['id'], row['id'])
                self.assertEqual(s.cancel(**area), done(configure=1))
                self.assertEqual(s.list(actions=['configure']), [])

    def test_a_button_that_cannot_be_pressed(self):
        for name, action in ('Gas Tank', 'empty_storage'), ('Beacon', 'activate'):
            s = self.button(name)
            s.act(name, action)
            row, = s.list(actions=['configure'])
            s.then(f'locks={name}')
            self.assertEqual(s.cancel(row['id']), dict(NONE, errors={row['id']: FIXED}))
            self.assertEqual(s.list(actions=['configure']), [row])

    def test_a_launch(self):
        s = self.open('Command Capsule', 'Platform', steps=['that=ready'])
        s.act('Command Capsule', 'launch')
        row, = s.list(actions=['configure'])
        self.assertEqual(s.cancel(row['id']), done(configure=1))
        self.assertEqual(s.list(actions=['configure']), [])
        s.act('Platform', 'launch')
        self.assertGreater(s.one(actions=['configure'])['id'], row['id'])

    # ---- harvests

    def test_harvests(self):
        """Only those that somebody ordered. The setting that the order made goes with it, as in the game."""
        s = self.open(steps=['ripe=Crop', 'ripe=Other Crop', 'harvest=Crop'])
        rows = {r['target']: r['id'] for r in s.cells((9, 58), (10, 58), filters=['orders'])['orders']}
        other, mine = rows.pop('Other Crop'), rows['Crop']
        self.assertEqual(s.cancel(other), dict(NONE, errors={other: FIXED}), 'that is the setting of the plant')
        self.assertEqual(s.cancel(x=9, y=58, w=2, actions=['harvest']), done(harvest=1))
        self.assertEqual([r['id'] for r in s.cells((9, 58), (10, 58), filters=['orders'])['orders']], [other])
        self.assertTrue(s.gone(mine))
        s.then('harvest=Crop')
        again, = [r for r in s.list(actions=['harvest']) if r['target'] == 'Crop']
        self.assertGreater(again['id'], mine)

    # ---- blueprints and what they need

    def test_a_dig_for_a_blueprint(self):
        """Alone it would come back at once. With the blueprint it goes."""
        for whole in 'both', 'blueprint', 'area':
            with self.subTest(whole):
                s = self.open(steps=['plan=Shed,5,5', 'dig=5,5', 'dig=6,5'])
                before = s.all()
                ids = {(r['action'], r['x']): n for n, r in before.items() if r['y'] == 5}
                dig, plan, other = ids['dig', 5], ids['build', 5], ids['dig', 6]
                self.assertEqual(s.cancel(dig, other), dict(done(dig=1), errors={dig: NEEDED}))
                self.assertEqual(s.cancel(x=5, y=5, actions=['dig']), NONE)
                self.left(s, before, other)
                if whole == 'blueprint':
                    self.assertEqual(s.cancel(plan), done(build=1), 'what else goes was not asked for')
                else:
                    self.assertEqual(s.cancel(dig, plan) if whole == 'both' else s.cancel(x=5, y=5), done(build=1, dig=1))
                self.left(s, before, dig, plan, other)

    def test_a_dig_that_the_blueprint_does_not_need(self):
        s = self.open(steps=['plan=Shed,5,5', 'dig=5,5', 'over=Shed'])
        self.assertEqual(s.cancel(x=5, y=5, actions=['dig']), done(dig=1))

    def test_an_uproot_for_a_blueprint(self):
        s = self.open(steps=['plan=Shed,21,20', 'needs=Shed,Buried Muckroot'])
        before = s.all()
        ids = {r['action']: n for n, r in before.items() if (r['x'], r['y']) == (21, 20)}
        self.assertEqual(s.cancel(ids['uproot']), dict(NONE, errors={ids['uproot']: NEEDED}))
        self.left(s, before)
        self.assertEqual(s.cancel(ids['uproot'], ids['build']), done(build=1, uproot=1))
        self.left(s, before, ids['build'], ids['uproot'])
        s = self.open(steps=['plan=Shed,21,20', 'mark=uproot,Buried Muckroot'])
        uproot, = [r['id'] for r in s.list(actions=['uproot']) if r['x'] == 21]
        self.assertEqual(s.cancel(uproot), done(uproot=1), 'an order of its own')

    # ---- the fog

    def test_the_fog_says_nothing(self):
        got = []
        for colony, steps in ('seen', []), ('hidden', ['dig=35,45', 'dig=36,5', 'plan=Shed,38,5']):
            s = self.open(colony=colony, steps=steps)
            before = s.all()
            got.append([before, s.cancel(x=32, y=0, w=32, h=60), s.cancel(x=0, y=0, w=64, h=60), s.list(), s.saved()['last']])
            self.assertEqual(got[-1][1], NONE)
        self.assertEqual(*got)

    def test_hidden_orders_stay(self):
        s = self.open(steps=['dig=35,45', 'dig=29,5', 'dig=30,5'])
        self.assertEqual(s.cancel(x=0, y=0, w=64, h=60, actions=['dig', 'wrangle', 'attack'])['actions'], dict(dig=2), 'those at 29, 5 and 22, 9')
        s.then('reveal=30,0,30,60')
        self.assertLessEqual({(35, 45), (30, 5), (43, 50)}, s.digs())
        self.assertLessEqual({'wrangle', 'attack'}, {r['action'] for r in s.list()})

    def test_an_order_that_is_hidden_again(self):
        s = self.open(steps=['dig=5,5'])
        dig, = [r['id'] for r in s.list(actions=['dig']) if r['x'] == 5]
        s.then('fog=5,5,1,1')
        self.assertEqual(s.cancel(dig), dict(NONE, errors={dig: GONE}))
        s.then('reveal=5,5,1,1')
        self.assertEqual(s.cancel(dig), done(dig=1), 'it was not touched')

    def test_only_the_revealed_part_is_hit(self):
        """The second colony reaches one or two columns into the fog."""
        s = self.open()
        pump, = [r for r in s.list(actions=['build']) if r['target'] == 'Liquid Pump' and r['x'] == 29]
        self.assertEqual(s.cancel(x=30, y=17, w=5, h=2), NONE)
        self.assertEqual(s.cancel(x=29, y=17, w=5, actions=['build']), done(build=1))
        self.assertTrue(s.gone(pump['id']))

    # ---- how the game side works

    def test_no_new_ids(self):
        s = self.open(steps=['dig=5,5'])
        before = s.server.state()
        self.assertEqual(s.cancel(x=5, y=5), done(dig=1))
        self.assertEqual(s.server.state(), before)

    def test_only_what_is_needed_is_called(self):
        s = self.open('Vat', steps=['mark=uproot,Buried Muckroot'])
        s.act('Vat', 'empty')
        s.did()
        s.cancel(x=1, y=58)
        s.cancel(x=21, y=20)
        self.assertEqual(s.did(), ['Cancel Empty', 'cancel uproot'], 'not the event that everything hears')

    def test_long_calls_take_several_frames(self):
        steps = [f'dig={x},{y}' for x in range(20) for y in range(9)]
        quick, slow = self.open(steps=steps), self.open(steps=[*steps, 'slow=0.01'])
        self.assertEqual(quick.cancel(x=0, y=0, w=20, h=9), done(dig=180))
        self.assertLess(quick.frames(), 3)
        self.assertEqual(slow.cancel(x=0, y=0, w=20, h=9), done(dig=180))
        self.assertGreater(slow.frames(), 20)

    def test_only_what_is_really_gone_counts(self):
        s = self.open(steps=['dig=5,5', 'cling=on', 'mark=sweep,Ore Four'])
        dig, = [r['id'] for r in s.list(actions=['dig']) if r['x'] == 5]
        sweep, = [r['id'] for r in s.list(actions=['sweep']) if r['x'] == 4]
        self.assertEqual(s.cancel(dig, sweep), dict(done(sweep=1), errors={dig: FIXED}))
        self.assertGreaterEqual(s.frames(), 30)
        self.assertEqual(s.cancel(x=5, y=5), NONE)

    def test_faults(self):
        s = self.open(steps=['blocked=not paused'])
        before = s.all()
        self.assertEqual(s.call('cancel', dict(x=22, y=9)), (True, FAILED))
        self.assertFalse(s.fault['began'])
        self.left(s, before)
        s = self.open(steps=['dig=5,5', 'dig=6,5', 'jams=1'])
        self.assertEqual(s.call('cancel', dict(x=5, y=5, w=2)), (True, FAILED))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=['dig=5,5'])
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1), dict(y=1), dict(w=2, h=2), dict(actions=['dig']), dict(world=1), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, h=None), dict(x=1, y=1, w=True),
                      dict(x=1, y=1, world='1'), dict(x=1, y=1, world=True), dict(x=1, y=1, actions=[]), dict(x=1, y=1, actions='dig'), dict(x=1, y=1, actions=['Dig']), dict(x=1, y=1, actions=['dig', 'repair']), dict(x=1, y=1, actions=None),
                      dict(x=1, y=1, actions=[1]), dict(x=1, y=1, actions=[['dig']]), dict(ids=[]), dict(ids=5), dict(ids=None), dict(ids=['5']), dict(ids=[1.0]), dict(ids=[True]), dict(ids=[1, None]), dict(ids=[1], x=5, y=5), dict(ids=[1], x=5),
                      dict(ids=[1], world=1), dict(ids=[1], actions=['dig']), dict(ids=[1], w=1), dict(ids=[], x=5, y=5), dict(x=1, y=1, priority=5), dict(x=1, y=1, targets=['Tile']), dict(id=1), [], 'x'):
            bad, body = s.call('cancel', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        parts = {n: re.search(rf'const string {n}="(.*?)";', source)[1] for n in ('Order', 'Thing')}
        self.assertEqual(parts['Order'], f'({"|".join(orders.ACTIONS)})')

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"cancel\.",(@".*?")}}}}', source)[1]
            return ''.join(parts.get(p) or re.fullmatch('@?"(.*)"', p)[1] for p in text.split('+') if p not in ('"', '')) if False else re.sub(r'"\+(\w+)\+@?"', lambda m: parts[m[1]], text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        area, ids = form('cancel_area'), form('cancel_ids')
        for given in dict(x=0, y=0), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, actions=orders.ACTIONS[::-1]), dict(x=5, y=5, w=0, world=9999, actions=['empty_pipe', 'empty_pipe']):
            self.assertRegex(cancel.call(cancel.settle(given), 1, {}), rf'\A{area}\Z')
        known = {'o123': 1, 'o-5g2:h:77': 2, 'o9:c12': 3}
        self.assertRegex(cancel.call(cancel.settle(dict(ids=[3, 1, 2, 9])), 1, known), rf'\A{ids}\Z')
        for line in 'cancel_area|1|1|1|1|1|', 'cancel_area|1|1|1|1|1', 'cancel_area|1|1|1|1|1|repair', 'cancel_area|1|1|1|1|1|dig,', 'cancel_ids|', 'cancel_ids|o1;', 'cancel_ids|1':
            self.assertNotRegex(line, rf'\A({area}|{ids})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2]), dict(o1=1, o2=2)
        good = dict(cancelled=dict(dig=1), refused=[['o2', GONE]], faults=[])
        self.assertEqual(cancel.render(wanted, good, known), dict(done(dig=1), errors=dict(fields=['id', 'reason'], rows=[[2, GONE]])))
        for change in dict(cancelled=dict(dig=0)), dict(cancelled=dict(repair=1)), dict(cancelled=dict(dig=2)), dict(refused=[]), dict(refused=[['o2', 'why']]):
            with self.assertRaises(ValueError):
                cancel.render(wanted, dict(good, **change), known)
        self.assertEqual(cancel.render(dict(area=[]), dict(good, cancelled={}, faults=['Doors: Exception']), {}), dict(NONE, incomplete=True))

    def test_in_a_script(self):
        s = self.open(steps=['dig=5,5', 'dig=6,5'])
        s.list()
        ok, text = s.server.inner('cancel', dict(x=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='Give x and y for a rectangle, or ids.')))
        bad, body = s.call('run_script', dict(code='''
rows = get_orders(actions=["dig"])["orders"]["rows"]
mine = [r[0] for r in rows if r[4] == 5]
first = cancel(ids=[mine[0], 999])
rest = cancel(x=5, y=5, w=2)
none = cancel(x=5, y=5, w=2)
raise ValueError([first["errors"]["rows"], first["cancelled"], rest["actions"], none["cancelled"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[[[999, 'object_unavailable']], 1, {'dig': 1}, 0]", dict(cancel=2)), 'a call that cancelled nothing changed nothing')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'cancel']
        self.assertEqual(tool, cancel.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'actions', 'ids'}, False))
        for word in [*cancel.REASONS, *orders.ACTIONS, 'errors', 'cancelled', 'incomplete']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('cancel', new['tools'])
        self.assertLessEqual({'cancel_area', 'cancel_ids'}, set(new['calls']))
        self.assertIn('cancel', new['bridge'].split('+'))
        self.assertEqual(('cancel' in old['tools'], 'cancel_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('cancel', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_cancel_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'cancel', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['dig', 'build', *['cancel'] * 5, 'run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:8]]
        self.assertEqual((said[0]['marked'], said[1]['id']), (2, 1))
        self.assertEqual(said[2], dict(done(build=1), errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])))
        self.assertEqual(said[3], dict(NONE, errors=dict(fields=['id', 'reason'], rows=[[1, GONE]])))
        self.assertEqual(said[4], done(dig=2))
        self.assertEqual((said[5], 'either' in said[6]['error']), (dict(error='World unavailable'), True))
        self.assertEqual(said[7], [done(dig=1), NONE])
        self.assertEqual([c['result'][0] for c in out['toolCalls'][8:]], ['269.9', '820', 'Submitted'], 'nothing was dug')
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('cancel_ids|o7001', log)
        self.assertIn('cancel_area|1|100|-1|103|210|dig,sweep', log)


if __name__ == '__main__':
    unittest.main()
