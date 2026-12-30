"""harvest of map-v1 offline: the real server on game/HarvestOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in plants (stub/Inspect.cs, Game.cs and Harvest.cs) work as traced in the installed game: the setting orders the harvest of a ripe plant at once, does not take
a waiting one back by itself, has nothing to do with the priority, and passes from a trunk to its branches. The button that switches it off also cancels an uproot. game/contract.ps1 checks that the installed game does so.
Real harvests need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_deconstruct import piece
from test_priority import Ranks
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import harvest          # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether harvests were changed.')
GONE, FIXED = harvest.REASONS


def done(on=True, changed=0, unchanged=0, ready=0, **errors):
    return dict(changed=changed, unchanged=unchanged, ready_now=ready, harvest_when_ready=on, **errors)


def crop(name, x, y, h=1):
    return f'crop={name},{x},{y},{h}'


class Crops(Ranks):
    """World 1 of test_cancel.py. The plants of these tests stand at x 0-14, y 25-30, where nothing else is. They are wild and growing, with the setting on and the priority 5."""

    def answer(self, line):
        if not line.startswith('harvest_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'harvest.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def harvest(self, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('harvest', dict(given, ids=list(ids)) if ids else given)
        names = ['changed', 'unchanged', 'ready_now', 'harvest_when_ready']
        assert not bad and list(body)[:4] == names and set(body) <= {*names, 'errors'}, body
        if 'errors' in body:
            assert ids and body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def plant(self, x, y):
        one, = self.cells((x, y), filters=['plants'])['plants']
        return one['id']

    def shows(self, *plants):
        """What inspection says of each: is it ripe, and is it harvested then?"""
        return [(r['harvest_ready'], r['auto_harvest']) for n in plants for r in self.ids(n)['plants']]

    def harvests(self):
        """The harvests that somebody ordered: the plant to the priority. The Mealwood of the colony has one from the start."""
        return {r['target']: r['priority'] for r in self.list(actions=['harvest']) if r['target'] != 'Mealwood'}


class HarvestTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Crops(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        field = [(x, y) for x in range(4, 9) for y in range(25, 31)]
        for given, xs, ys in (dict(x=6, y=27), (6, 6), (27, 27)), (dict(x=6, y=27, w=2, h=3), (6, 7), (27, 29)), (dict(x=6, y=27, w=-2, h=-2), (5, 6), (26, 27)), (dict(x=6, y=27, w=-1, h=2), (6, 6), (27, 28)), (dict(x=6, y=27, w=2, h=-2), (6, 7), (26, 27)):
            with self.subTest(given):
                s = self.open(steps=[step for x, y in field for step in (crop(f'P{x}-{y}', x, y), f'ripe=P{x}-{y}')])
                tiles = {f'P{x}-{y}' for x, y in field if xs[0] <= x <= xs[1] and ys[0] <= y <= ys[1]}
                self.assertEqual(s.harvest(**given), done(True, 0, len(tiles), len(tiles)))
                self.assertEqual(set(s.harvests()), tiles)

    def test_nothing_selected(self):
        s = self.open(steps=[crop('Bean', 5, 27), 'ripe=Bean', piece('Kiln', 8, 27), 'weed=Fern,9,27'])
        bean = s.plant(5, 27)
        before = s.all()
        for given in dict(x=5, y=27, w=0), dict(x=5, y=27, h=0), dict(x=5, y=27, w=0, h=HUGE), dict(x=-1, y=27), dict(x=64, y=27, w=HUGE), dict(x=5, y=60, h=9), dict(x=HUGE, y=HUGE), dict(x=-1, y=-1, w=-HUGE, h=-HUGE), dict(x=7, y=28, w=3, h=-2):
            self.assertEqual(s.harvest(**given, enable=False, priority=9), done(False), given)
        self.assertEqual((s.all(), s.shows(bean), s.levels('Bean', 'Kiln', 'Fern')), (before, [(True, True)], [5, 5, 5]))

    def test_only_the_part_in_the_world(self):
        """No area cap either."""
        steps = [crop('A', 0, 27), crop('B', 1, 27), crop('C', 3, 27), 'ripe=B']
        s = self.open(steps=steps)
        self.assertEqual(s.harvest(x=-3, y=27, w=5, enable=False), done(False, 2, 0, 1))
        self.assertEqual(s.shows(*(s.plant(x, 27) for x in (0, 1, 3))), [(False, False), (True, False), (False, True)])
        s = self.open(steps=steps)
        got = s.harvest(x=-HUGE, y=-HUGE, w=3 * HUGE, h=3 * HUGE, enable=False)
        self.assertEqual(got, done(False, 6, 0, 1), 'with the three of the colony')
        self.assertEqual(s.harvest(x=0, y=0, w=64, h=60, enable=False), done(False, 0, 6, 1), 'all of it once')

    def test_a_part_of_the_plant(self):
        for given in dict(x=5, y=26), dict(x=5, y=28), dict(x=0, y=25, w=15, h=6):
            with self.subTest(given):
                s = self.open(steps=[crop('Bean', 5, 26, 3)])
                self.assertEqual(s.harvest(**given, enable=False), done(False, 1), 'once')

    # ---- ripe and growing

    def test_a_ripe_plant(self):
        """Its harvest is an order, and goes when the setting is switched off."""
        s = self.open(steps=[crop('Bean', 5, 27), 'spare=Bean', 'ripe=Bean'])
        bean = s.plant(5, 27)
        self.assertEqual((s.shows(bean), s.harvests()), ([(True, False)], {}))
        self.assertEqual(s.harvest(bean), done(True, 1, 0, 1))
        self.assertEqual((s.shows(bean), s.harvests()), ([(True, True)], dict(Bean=5)))
        first = s.order('harvest', 5, 27)
        self.assertEqual(s.harvest(bean), done(True, 0, 1, 1))
        self.assertEqual(s.order('harvest', 5, 27), first, 'the same errand')
        self.assertEqual(s.harvest(bean, enable=False), done(False, 1, 0, 1))
        self.assertEqual((s.shows(bean), s.harvests()), ([(True, False)], {}))
        self.assertTrue(s.gone(first))
        self.assertEqual(s.harvest(bean, enable=False), done(False, 0, 1, 1))
        self.assertEqual(s.harvest(x=5, y=27, enable=True), done(True, 1, 0, 1))
        self.assertGreater(s.order('harvest', 5, 27), first)

    def test_a_growing_plant(self):
        s = self.open(steps=[crop('Bean', 5, 27)])
        bean = s.plant(5, 27)
        self.assertEqual(s.harvest(bean, enable=False), done(False, 1))
        s.then('ripe=Bean')
        self.assertEqual((s.shows(bean), s.cells((5, 27), filters=['orders']).get('orders', [])), ([(True, False)], []), 'it is left alone')
        s.then('reaped=Bean')
        self.assertEqual(s.harvest(bean), done(True, 1))
        self.assertEqual((s.shows(bean), s.harvests()), ([(False, True)], {}), 'nothing to do yet')

    def test_ordered_and_automatic(self):
        """get_orders has what was ripe when it was asked for, not what the setting starts later, also not at the same plant."""
        s = self.open(steps=[crop('Bean', 5, 27), crop('Reed', 6, 27), 'ripe=Bean'])
        self.assertEqual(s.harvests(), {}, 'the game started this one')
        self.assertEqual(s.harvest(x=5, y=27, w=2), done(True, 0, 2, 1))
        self.assertEqual(s.harvests(), dict(Bean=5))
        s.then('ripe=Reed')
        self.assertEqual(s.harvests(), dict(Bean=5))
        there, = s.cells((6, 27), filters=['orders'])['orders']
        self.assertEqual((there['action'], there['target']), ('harvest', 'Reed'), 'inspection shows what is going on')
        s.then('reaped=Bean', 'ripe=Bean')
        self.assertEqual(s.harvests(), {}, 'the next harvest of the plant is automatic')
        self.assertEqual(s.shows(s.plant(5, 27), s.plant(6, 27)), [(True, True)] * 2)
        self.assertEqual(s.harvest(s.plant(6, 27), enable=False), done(False, 1, 0, 1), 'an automatic one is taken back too')
        self.assertNotIn('orders', [k for k, v in s.cells((6, 27), filters=['orders']).items() if v])

    def test_with_cancel(self):
        """cancel switches the setting off as well."""
        s = self.open(steps=[crop('Bean', 5, 27), 'ripe=Bean'])
        bean = s.plant(5, 27)
        s.harvest(bean)
        self.assertEqual(s.cancel(s.order('harvest', 5, 27)), dict(cancelled=1, actions=dict(harvest=1)))
        self.assertEqual(s.shows(bean), [(True, False)])
        self.assertEqual(s.harvest(bean, enable=False), done(False, 0, 1, 1))
        self.assertEqual(s.harvest(bean), done(True, 1, 0, 1))
        self.assertEqual(s.harvests(), dict(Bean=5))

    def test_uprooting(self):
        """Switching the harvest off cancels an uproot too, also if nothing else changes. Switching it on does not."""
        for ripe in 0, 1:
            for given in dict(x=5, y=27), dict(ids=True):
                s = self.open(steps=[crop('Bean', 5, 27), 'mark=uproot,Bean', crop('Reed', 6, 27), 'mark=uproot,Reed', *['ripe=Bean'] * ripe])
                if 'ids' in given:
                    given = dict(ids=[s.plant(5, 27)])
                order, other = s.order('uproot', 5, 27), s.order('uproot', 6, 27)
                self.assertEqual(s.ask('harvest', **given), done(True, 0, 1, ripe))
                self.assertEqual(s.order('uproot', 5, 27), order)
                self.assertEqual(s.ask('harvest', **given, enable=False), done(False, 1, 0, ripe))
                self.assertTrue(s.gone(order))
                self.assertEqual(s.order('uproot', 6, 27), other, 'only at the chosen plant')
                self.assertEqual(s.harvests(), {})
                s.then('mark=uproot,Bean')
                order = s.order('uproot', 5, 27)
                self.assertEqual(s.ask('harvest', **given, enable=False), done(False, 0, 1, ripe), 'neither the setting nor the priority')
                self.assertTrue(s.gone(order))

    def test_a_trunk_keeps_its_uproot(self):
        """As in the game, where only a plant with a harvest of its own hears of it"""
        s = self.open(steps=[crop('Left', 4, 27), 'mark=uproot,Left', 'trunk=Trunk,5,27,Left', 'mark=uproot,Trunk'])
        order = s.order('uproot', 5, 27)
        self.assertEqual(s.harvest(x=4, y=27, w=2, enable=False), done(False, 2))
        self.assertEqual([r['id'] for r in s.list(actions=['uproot']) if r['target'] in ('Left', 'Trunk')], [order])

    def test_a_trunk_and_its_branches(self):
        """They get the setting from it, but a harvest that waits there stays until the branch itself is asked for."""
        steps = [crop('Left', 4, 27), crop('Right', 6, 27), 'ripe=Right', 'trunk=Trunk,5,27,Left,Right']
        s = self.open(steps=steps)
        self.assertEqual(s.harvest(s.plant(5, 27), enable=False), done(False, 1), 'only what was asked for is counted')
        self.assertEqual(s.shows(s.plant(4, 27), s.plant(6, 27)), [(False, False), (True, False)])
        self.assertEqual(s.harvests(), dict(Right=5))
        self.assertEqual(s.harvest(s.plant(6, 27), enable=False), done(False, 1, 0, 1))
        self.assertEqual(s.harvests(), {})
        s = self.open(steps=steps)
        self.assertEqual(s.harvest(x=4, y=27, w=3, enable=False), done(False, 3, 0, 1), 'compared with what they had before the call')
        self.assertEqual(s.harvests(), {})
        self.assertEqual(s.harvest(x=4, y=27, w=3), done(True, 3, 0, 1))
        self.assertEqual(s.harvests(), dict(Right=5))

    # ---- the priority

    def test_leaving_out_the_priority_is_5(self):
        """In both directions, whatever the plant had, like an explicit 5, also in a script"""
        for level in 8, '!':
            for on in True, False:
                for before in True, False:
                    got = []
                    for given in {}, dict(priority=5):
                        s = self.open(steps=[crop('Bean', 5, 27), 'ripe=Bean', *([] if before else ['spare=Bean'])])
                        s.rank(level, s.plant(5, 27))
                        self.assertEqual(s.harvest(x=5, y=27, enable=on, **given), done(on, 1, 0, 1), 'the priority alone counts too')
                        self.assertEqual((s.levels('Bean'), s.harvests()), ([5], dict(Bean=5) if on else {}))
                        self.assertEqual(s.harvest(x=5, y=27, enable=on, **given), done(on, 0, 1, 1))
                        s.rank(level, s.plant(5, 27))
                        bad, body = s.call('run_script', dict(code=f'raise ValueError(harvest(x=5, y=27, enable={on}, **{given})["changed"])'))
                        self.assertEqual((bad, body['message'], body['completed'], s.levels('Bean')), (True, '1', dict(harvest=1), [5]))
                        got.append(s.asked)
                    self.assertEqual(*got)
        self.assertEqual(harvest.TOOL['inputSchema']['properties']['priority']['default'], 5)

    def test_a_farm_at_8(self):
        """A farm plot whose plant shares its priority, ripe or not. After a load the game only passes that of the plot on to the plant, and the tool of the game sets that of the plant."""
        for loaded in '', ',loaded':
            for ripe in [], ['ripe=Bean']:
                s = self.open(steps=[piece('Plot', 5, 26), crop('Bean', 5, 27, 2), 'prio=Plot,8', 'prio=Bean,8', f'potted=Plot,Bean{loaded}', *ripe])
                bean = s.plant(5, 27)
                for on in False, True, False, True:
                    self.assertEqual(s.harvest(bean, enable=on, priority=8), done(on, 1, 0, len(ripe)))
                    self.assertEqual(s.levels('Plot', 'Bean'), [8, 8])
                self.assertEqual(s.harvests(), dict(Bean=8) if ripe else {})
                for on in False, True:
                    self.assertEqual(s.harvest(bean, enable=on), done(on, 1, 0, len(ripe)))
                    self.assertEqual(s.levels('Plot', 'Bean'), [8 if loaded else 5, 5], 'if it is left out')
                    self.assertEqual(s.harvest(bean, enable=on, priority=7), done(on, 1, 0, len(ripe)))
                    self.assertEqual(s.levels('Plot', 'Bean'), [8 if loaded else 7, 7])
                    s.rank(8, s.at(5, 26))
                    s.harvest(bean, enable=on, priority=8)

    def test_a_new_priority_for_a_farm(self):
        s = self.open(steps=[piece('Plot', 5, 26), crop('Bean', 5, 27), 'potted=Plot,Bean'])
        self.assertEqual(s.harvest(x=5, y=27, priority=7), done(True, 1), 'the plant shows no priority of its own, but the harvest tool sets it')
        self.assertEqual(s.levels('Plot', 'Bean'), [7, 7])
        self.assertEqual(s.harvest(x=5, y=26, h=2, enable=False, priority='!'), done(False, 1))
        self.assertEqual(s.levels('Plot', 'Bean'), ['!', '!'])

    def test_what_counts_as_changed(self):
        """The setting, the priority, both or none. A plant counts once."""
        s = self.open(steps=[crop('Bean', 5, 27), crop('Reed', 6, 27), 'spare=Reed', crop('Pepper', 7, 27), 'prio=Pepper,7', crop('Lily', 8, 27), 'spare=Lily', 'prio=Lily,7', 'ripe=Lily'])
        row = dict(x=5, y=27, w=4)
        self.assertEqual(s.harvest(x=5, y=27, priority=5), done(True, 0, 1))
        self.assertEqual(s.harvest(x=5, y=27, priority=6), done(True, 1), 'only the priority')
        self.assertEqual(s.harvest(x=8, y=27, priority=7), done(True, 1, 0, 1), 'only the setting')
        self.assertEqual(s.harvest(x=6, y=27, priority=7), done(True, 1), 'both')
        self.assertEqual(s.harvest(**row, priority=7), done(True, 1, 3, 1))
        self.assertEqual(s.harvest(**row, priority=7), done(True, 0, 4, 1))
        self.assertEqual(s.harvest(**row, enable=False, priority=2), done(False, 4, 0, 1))
        self.assertEqual(s.levels('Bean', 'Reed', 'Pepper', 'Lily'), [2] * 4)
        self.assertEqual(s.harvest(**row, enable=False, priority=2), done(False, 0, 4, 1))
        self.assertEqual(s.harvest(**row, enable=False), done(False, 4, 0, 1), 'they get 5')

    def test_yellow_alert(self):
        """In both directions. The game stores a 1 with it."""
        s = self.open(steps=[crop('Bean', 5, 27)])
        for level in '!', 1, '!', 9:
            self.assertEqual(s.harvest(x=5, y=27, priority=level), done(True, 1))
            self.assertEqual(s.levels('Bean'), [level])
            self.assertEqual(s.harvest(x=5, y=27, priority=level), done(True, 0, 1))

    # ---- IDs

    def test_ids(self):
        """Every one for itself, and the rows are in the order of the request. Orders, farm plots and plants without a harvest are none."""
        s = self.open(steps=[crop('Bean', 5, 27), crop('Reed', 6, 27), 'ripe=Reed', 'weed=Fern,7,27', piece('Plot', 8, 27)])
        bean, reed, fern, plot = s.plant(5, 27), s.plant(6, 27), s.plant(7, 27), s.at(8, 27)
        s.harvest(reed)
        order = s.order('harvest', 6, 27)
        got = s.harvest(9999, plot, reed, fern, bean, reed, order, -4, HUGE, bean, 0, enable=False)
        self.assertEqual(got, done(False, 2, 0, 1, errors={9999: GONE, plot: FIXED, fern: FIXED, order: FIXED, -4: GONE, HUGE: GONE, 0: GONE}))
        self.assertEqual(list(got['errors']), [9999, plot, fern, order, -4, HUGE, 0])
        self.assertEqual(s.shows(bean, reed), [(False, False), (True, False)])
        self.assertEqual(s.harvest(order, reed), done(True, 1, 0, 1, errors={order: GONE}), 'that order was cancelled')
        self.assertEqual(s.harvest(77), done(errors={77: GONE}))
        self.assertEqual([line for line in s.asked if '77' in line], [], 'the game is not asked about an ID that was never given')

    # ---- the fog and the worlds

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [crop('Bean', 35, 27), 'ripe=Bean', crop('Reed', 36, 27, 2)]:
            s = self.open(steps=steps)
            before = s.all()
            got.append([before, s.harvest(x=31, y=25, w=32, h=6, enable=False, priority=9), s.harvest(x=0, y=25, w=64, h=6, enable=False), s.saved()['last']])
            self.assertEqual(got[-1][1:3], [done(False), done(False)])
        self.assertEqual(*got)
        s.then('reveal=30,0,30,60')
        self.assertEqual((s.shows(s.plant(35, 27), s.plant(36, 27)), s.levels('Bean', 'Reed')), ([(True, True), (False, True)], [5, 5]))

    def test_partly_hidden_and_hidden_again(self):
        s = self.open(steps=[crop('Bean', 5, 26, 3), 'fog=5,28,1,1'])
        bean = s.plant(5, 26)
        self.assertEqual(s.harvest(x=5, y=28, enable=False), done(False), 'the hidden part does not count')
        self.assertEqual(s.harvest(x=5, y=27, h=2, enable=False), done(False, 1))
        s.then('fog=5,26,1,2')
        self.assertEqual(s.harvest(bean), done(errors={bean: GONE}))
        s.then('reveal=5,26,1,3')
        self.assertEqual(s.shows(bean), [(False, False)])

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,40', 'discover=5@9', crop('Bean', 5, 27), crop('Far', 110, 15), crop('Farther', 111, 15)])
        far, farther = (r['id'] for x in (110, 111) for r in s.ask('inspect_cell', cells=[[x, 15]], world=2, filters=['plants'])['plants'])
        s.harvest(x=0, y=27, w=200, h=-30, enable=False)
        self.assertEqual(s.shows(s.plant(5, 27), far, farther), [(False, False), (False, True), (False, True)], 'only the world of the map')
        self.assertEqual(s.harvest(far, s.plant(5, 27), enable=False), done(False, 1, 1), 'IDs lead to every world')
        self.assertEqual(s.harvest(x=111, y=15, world=2, enable=False), done(False, 1))
        self.assertEqual(s.saved()['world'], 1)
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('harvest', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        steps = [crop(f'K{x}-{y}', x, y) for x in range(15) for y in range(25, 31)]
        quick, slow = self.open(steps=steps), self.open(steps=[*steps, 'slow=0.01'])
        self.assertEqual(quick.harvest(x=0, y=25, w=15, h=6, enable=False), done(False, 90))
        self.assertLess(quick.frames(), 3)
        self.assertEqual(slow.harvest(x=0, y=25, w=15, h=6, enable=False), done(False, 90))
        self.assertGreater(slow.frames(), 10)

    def test_faults(self):
        s = self.open(steps=[crop('Bean', 5, 27), 'blocked=not paused'])
        self.assertEqual(s.call('harvest', dict(x=5, y=27, enable=False)), (True, FAILED))
        self.assertFalse(s.fault['began'])
        self.assertEqual(s.shows(s.plant(5, 27)), [(False, True)])
        for on in False, True:
            s = self.open(steps=[crop('Bean', 5, 27), crop('Reed', 6, 27), *([] if not on else ['spare=Bean', 'spare=Reed']), 'jams=1'])
            self.assertEqual(s.call('harvest', dict(x=5, y=27, w=2, enable=on)), (True, FAILED))
            self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=[crop('Bean', 5, 27)])
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1), dict(y=1), dict(w=2, h=2), dict(world=1), dict(enable=True), dict(priority=5), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, h=None), dict(x=1, y=1, world='1'),
                      *(dict(where, enable=e) for where in (dict(x=1, y=1), dict(ids=[1])) for e in (0, 1, None, 'true', [])),
                      *(dict(where, priority=p) for where in (dict(x=1, y=1), dict(ids=[1])) for p in (0, 10, -1, '5', '-', 'high', True, None, 5.0)),
                      dict(ids=[]), dict(ids=5), dict(ids=None), dict(ids=['5']), dict(ids=[1.0]), dict(ids=[True]), dict(ids=[1], x=5, y=5), dict(ids=[1], w=1), dict(ids=[1], world=1), dict(ids=[], x=5, y=5), dict(x=1, y=1, filters=['duties']), dict(id=1), [], 'x'):
            bad, body = s.call('harvest', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        thing = re.search(r'const string Thing="(.*?)";', source)[1]

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"harvest\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+Thing\+@?"', lambda m: thing, text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        area, ids = form('harvest_area'), form('harvest_ids')
        for given in dict(x=0, y=0), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, enable=False, priority='!'), dict(x=5, y=5, w=0, world=9999, priority=9):
            self.assertRegex(harvest.call(harvest.settle(given), 1, {}), rf'\A{area}\Z')
        self.assertEqual(harvest.call(harvest.settle({"x": 100, "y": 98, "w": 10, "h": -3}), 1, {}), 'harvest_area|1|100|96|109|98|1|5')
        self.assertEqual(harvest.call(harvest.settle({"x": 100, "y": 98, "enable": False, "priority": 8}), 1, {}), 'harvest_area|1|100|98|100|98|0|8')
        known = {'o123': 1, 'o-5g2:h:77': 2, 'o9': 3}
        self.assertEqual(harvest.call(harvest.settle(dict(ids=[3, 1, 2, 9, 3])), 1, known), 'harvest_ids|o9;o123;o-5g2:h:77|1|5')
        for given in dict(ids=[3, 1, 2]), dict(ids=[1], enable=False, priority='!'):
            self.assertRegex(harvest.call(harvest.settle(given), 1, known), rf'\A{ids}\Z')
        for line in 'harvest_area|1|1|1|1|1|1', 'harvest_area|1|1|1|1|1|2|5', 'harvest_area|1|1|1|1|1|1|0', 'harvest_area|1|1|1|1|1|1|-', 'harvest_ids||1|5', 'harvest_ids|o1|5', 'harvest_ids|o1;|1|5', 'harvest_ids|o1|1|-', 'harvest_ids|o1|1|10':
            self.assertNotRegex(line, rf'\A({area}|{ids})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2], enable=True), dict(o1=1, o2=2)
        good = dict(changed=1, unchanged=0, ready_now=1, refused=[['o2', GONE]], faults=[])
        self.assertEqual(harvest.render(wanted, good, known), done(True, 1, 0, 1, errors=dict(fields=['id', 'reason'], rows=[[2, GONE]])))
        for change in dict(changed=2), dict(changed=0), dict(changed=-1), dict(changed=True), dict(ready_now=2), dict(refused=[]), dict(refused=[['o2', 'why']]):
            with self.assertRaises(ValueError):
                harvest.render(wanted, dict(good, **change), known)
        self.assertEqual(harvest.render(dict(area=[], enable=False), dict(good, refused=[], faults=['Doors: Exception']), {}), dict(done(False, 1, 0, 1), incomplete=True))

    def test_in_a_script(self):
        steps = [crop('Bean', 5, 27), crop('Reed', 6, 27), 'ripe=Reed']
        s = self.open(steps=steps)
        s.list()
        ok, text = s.server.inner('harvest', dict(x=5, y=27, enable='no'))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='enable must be true or false.')))
        bad, body = s.call('run_script', dict(code='''
off = harvest(x=5, y=27, w=2, enable=False)
again = harvest(x=5, y=27, w=2, enable=False)
stale = harvest(ids=[999])
on = harvest(x=5, y=27, w=2, priority=8)
raise ValueError([off, again["unchanged"], stale["errors"]["rows"], on["changed"], [o[-1] for o in get_orders(actions=["harvest"])["orders"]["rows"] if "Mealwood" not in o]])'''))
        self.assertEqual((bad, body['completed']), (True, dict(harvest=3)), 'the second one may have cancelled an uproot, and the one with the stale ID did nothing')
        self.assertEqual(body['message'], str([done(False, 2, 0, 1), 2, [[999, GONE]], 2, [8]]))
        direct = self.open(steps=steps)
        self.assertEqual(direct.harvest(x=5, y=27, w=2, enable=False), done(False, 2, 0, 1), 'as without a script')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'harvest']
        self.assertEqual(tool, harvest.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'ids', 'enable', 'priority'}, False))
        for word in [*harvest.REASONS, *harvest.COUNTS, 'harvest_when_ready', 'errors', 'incomplete', 'get_orders', 'auto_harvest']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('harvest', new['tools'])
        self.assertLessEqual({'harvest_area', 'harvest_ids'}, set(new['calls']))
        self.assertIn('harvest', new['bridge'].split('+'))
        self.assertEqual(('harvest' in old['tools'], 'harvest_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('harvest', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_harvest_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'harvest', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['harvest'] * 7 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:8]]
        self.assertEqual(said[:4], [done(True, 0, 1, 1), done(False, 1, 0, 1), done(True, 2, 0, 1), done(False, errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]]))])
        self.assertEqual(said[4], dict(error='World unavailable'))
        self.assertTrue('either' in said[5]['error'] and 'enable' in said[6]['error'], said[5:7])
        self.assertEqual(said[7], [done(False, 1), done(False, 1)], 'from 9 to 5')
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('harvest_area|1|100|-1|103|210|0|5', log)


if __name__ == '__main__':
    unittest.main()
