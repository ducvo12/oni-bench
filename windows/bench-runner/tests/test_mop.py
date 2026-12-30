"""mop of map-v1 offline: the real server on game/MopArea.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in mop tool (stub/Mop.cs) refuses what the installed one refuses and leaves the fog to its caller. That the installed game does so is checked by
game/contract.ps1. Real orders, and that a marker starts while the game is paused, need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_cancel import Cancels
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import dig              # noqa: E402
import mop              # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether orders were placed.')


def counts(marked=0, already=0, deep=0, loose=0):
    return dict(marked=marked, already_marked=already, too_deep=deep, no_floor=loose)


def pool(x, y, w, h, kg, element='Water'):
    return f'fill={x},{y},{w},{h},{element},{kg}'


class Mops(Cancels):
    """World 1 of test_cancel.py. The pools of these tests lie at x 0-14, y 25-30, where only gas is, on floors of their own."""

    def answer(self, line):
        if not line.startswith('mop_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'mop.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def mop(self, x, y, w=1, h=1, **more):
        bad, body = self.call('mop', dict(x=x, y=y, w=w, h=h, **more))
        assert not bad and list(body) == mop.COUNTS, body
        return body

    def mops(self, **given):
        """The orders where these tests put things: the tile to the ID and the priority"""
        return {(r['x'], r['y']): (r['id'], r['priority']) for r in self.list(actions=['mop'], **given) if 25 <= r['y'] <= 30}

    def levels(self, **given):
        return {at: p for at, (_, p) in self.mops(**given).items()}


FLOOR = pool(0, 25, 15, 1, 1000, 'SandStone')


class MopTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps, **more):
        s = Mops(self.run_reader, steps=[FLOOR, *steps], **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        for given, xs in (dict(x=5, y=26), (5, 5)), (dict(x=5, y=26, w=3, h=2), (5, 7)), (dict(x=5, y=27, w=-3, h=-2), (3, 5)), (dict(x=5, y=26, w=2, h=-3), (5, 6)), (dict(x=5, y=26, w=-1, h=-1), (5, 5)):
            with self.subTest(given):
                s = self.open(pool(0, 26, 15, 1, 20))
                self.assertEqual(s.mop(**given), counts(xs[1] - xs[0] + 1))
                self.assertEqual(s.levels(), {(x, 26): 5 for x in range(xs[0], xs[1] + 1)})

    def test_nothing_selected(self):
        s = self.open(pool(0, 26, 15, 1, 20))
        for given in (5, 26, 0, 1), (5, 26, 1, 0), (0, 0, 0, HUGE), (-1, 26), (64, 26, HUGE, 1), (5, 60, 1, 9), (HUGE, HUGE), (-1, 26, -HUGE, 1):
            self.assertEqual(s.mop(*given), counts(), given)
        self.assertEqual(s.mops(), {})

    def test_only_the_part_in_the_world(self):
        for given, wanted in ((-3, 26, 5, 1), 2), ((1, 26, -HUGE, 1), 2), ((HUGE, 25, -2 * HUGE, 6), 15), ((0, -HUGE, 1, 2 * HUGE), 1):
            with self.subTest(given):
                self.assertEqual(self.open(pool(0, 26, 15, 1, 20)).mop(*given), counts(wanted))

    # ---- what can be mopped

    def test_the_limit(self):
        """Exactly 150 kg still is shallow."""
        for kg, deep in (.001, False), (149.99, False), (150, False), (150.01, True), (1000, True):
            with self.subTest(kg):
                s = self.open(f'wet=5,26,{kg}')
                self.assertEqual(s.mop(5, 26), counts(deep=1) if deep else counts(1))
                self.assertEqual(set(s.mops()), set() if deep else {(5, 26)})

    def test_the_floor(self):
        """Natural and built tiles are a floor, but not liquid, gas or vacuum. Without a floor the depth does not matter."""
        s = self.open(pool(0, 26, 15, 1, 20), pool(0, 27, 15, 1, 20), 'wall=5,25', pool(6, 25, 1, 1, 0, 'Vacuum'), pool(7, 25, 1, 1, 1, 'Oxygen'), 'wet=8,27,900', 'wet=9,26,900')
        self.assertEqual(s.mop(5, 26), counts(1), 'a built tile')
        self.assertEqual(s.mop(6, 26, 2), counts(loose=2))
        self.assertEqual(s.mop(4, 27, 5), counts(loose=5), 'liquid is no floor, and this goes before the depth')
        self.assertEqual(s.mop(9, 26), counts(deep=1))
        self.assertEqual(set(s.mops()), {(5, 26)})

    def test_the_lower_edge(self):
        """There is nothing below the map."""
        s = self.open('wet=5,0,20')
        self.assertEqual(s.mop(5, 0), counts(loose=1))

    def test_mixed_outcomes(self):
        """The example of the design has the same four numbers."""
        s = self.open(pool(0, 26, 10, 1, 20), 'wet=10,26,151', 'wet=11,26,200', 'wet=12,26,5000', 'wet=0,28,20')
        self.assertEqual(s.mop(0, 26, 2, priority=9), counts(2))
        self.assertEqual(s.mop(0, 25, 15, 6), dict(marked=8, already_marked=2, too_deep=3, no_floor=1), 'dry and solid tiles are in none')
        self.assertEqual(s.mop(0, 25, 15, 6), counts(0, 10, 3, 1))
        self.assertEqual(s.mop(0, 29, 15, 2), counts(), 'only gas')
        self.assertEqual(s.mop(0, 25, 15, 1), counts(), 'only the floor')

    def test_other_liquids(self):
        s = self.open(pool(5, 26, 1, 1, 20, 'Milk'), pool(6, 26, 1, 1, 20))
        self.assertEqual(s.mop(5, 26, 2), counts(2))

    def test_an_order_whose_tile_changed(self):
        s = self.open('wet=5,26,20', 'wet=6,26,20', 'wet=7,26,20')
        self.assertEqual(s.mop(5, 26, 3, priority=9), counts(3))
        s.then('wet=5,26,500', pool(6, 25, 1, 1, 1, 'Oxygen'), pool(7, 26, 1, 1, 1, 'Oxygen'))
        self.assertEqual(s.mop(5, 26, 3, priority=2), counts(0, 2), 'an order counts as one, whatever became of the tile, but a dry tile does not')
        self.assertEqual({at: p for at, p in s.levels().items() if at[0] < 7}, {(5, 26): 2, (6, 26): 2})

    # ---- priority

    def test_priorities(self):
        for given, wanted in ({}, 5), (dict(priority=5), 5), (dict(priority=1), 1), (dict(priority=9), 9), (dict(priority='!'), '!'):
            s = self.open('wet=5,26,20')
            self.assertEqual(s.mop(5, 26, **given), counts(1))
            self.assertEqual(s.levels(), {(5, 26): wanted}, 'not that of the menu')

    def test_existing_orders_get_the_priority(self):
        s = self.open(pool(5, 26, 3, 1, 20))
        self.assertEqual(s.mop(5, 26, 2, priority=9), counts(2))
        first = s.mops()
        self.assertEqual(s.mop(6, 26, 2, priority='!'), counts(1, 1))
        self.assertEqual(s.levels(), {(5, 26): 9, (6, 26): '!', (7, 26): '!'})
        self.assertEqual(s.mop(5, 26, 3), counts(0, 3))
        self.assertEqual(s.levels(), dict.fromkeys([(5, 26), (6, 26), (7, 26)], 5), 'without one it is 5 again')
        self.assertEqual({at: s.mops()[at][0] for at in first}, {at: n for at, (n, _) in first.items()}, 'the same orders')

    # ---- identity and cancel

    def test_orders(self):
        s = self.open(pool(5, 26, 3, 1, 20))
        state = s.server.state()
        self.assertEqual(s.mop(5, 26, 3, priority=7), counts(3))
        self.assertEqual(s.server.state(), state, 'no ID before somebody reads it')
        first = {at: n for at, (n, _) in s.mops().items()}
        self.assertEqual(len(set(first.values())), 3)
        got, = s.ids(first[5, 26])['orders']
        self.assertEqual((got['action'], got['priority']), ('mop', 7))
        self.assertEqual(s.cancel(first[5, 26]), dict(cancelled=1, actions=dict(mop=1)))
        self.assertEqual(set(s.mops()), {(6, 26), (7, 26)})
        self.assertTrue(s.gone(first[5, 26]))
        self.assertEqual(s.cancel(x=5, y=26, w=3, actions=['mop']), dict(cancelled=2, actions=dict(mop=2)))
        self.assertEqual(s.mops(), {})
        self.assertEqual(s.mop(5, 26, 3), counts(3), 'and again')
        again = {n for n, _ in s.mops().values()}
        self.assertFalse(again & set(first.values()), 'new orders')

    # ---- the fog and the worlds

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [pool(31, 25, 9, 1, 1000, 'SandStone'), pool(31, 26, 9, 1, 20), 'wet=33,26,900', pool(31, 28, 9, 1, 20), 'mop=32,26']:
            s = self.open(*steps)
            before = s.all()
            got.append([before, s.mop(31, 25, 32, 6, priority=9), s.mop(0, 25, 64, 6, priority=9), s.saved()['last']])
            self.assertEqual(got[-1][1:3], [counts(), counts()])
        self.assertEqual(*got)
        s.then('reveal=30,0,30,60')
        self.assertEqual(set(s.mops()), {(32, 26)}, 'nothing was marked there')

    def test_what_is_hidden_below(self):
        """The same answer and the same orders, whether there is a floor below or not"""
        got = []
        for below in pool(5, 25, 4, 1, 1000, 'SandStone'), pool(5, 25, 4, 1, 1, 'Oxygen'), pool(5, 25, 4, 1, 900):
            s = self.open(pool(4, 26, 5, 1, 20), below, 'wet=8,26,151', 'fog=5,25,4,1')
            got.append([s.mop(4, 25, 5, 2), s.levels(), s.saved()['last']])
        self.assertEqual(got[0][:2], [counts(1, deep=1), {(4, 26): 5}], 'the depth can be seen')
        self.assertEqual([got[0]] * 3, got)
        s.then('reveal=5,25,4,1')
        self.assertEqual(s.mop(4, 26, 5), counts(0, 1, 0, 4), 'now it can be seen')

    def test_an_order_above_a_hidden_tile(self):
        """It was there and can be seen, so it gets the priority."""
        got = []
        for below in pool(5, 25, 1, 1, 1000, 'SandStone'), pool(5, 25, 1, 1, 1, 'Oxygen'):
            s = self.open('wet=5,26,20')
            self.assertEqual(s.mop(5, 26, priority=9), counts(1))
            s.then(below, 'fog=5,25,1,1')
            got.append([s.mop(5, 26, priority=3), s.levels()])
        self.assertEqual(got, [[counts(0, 1), {(5, 26): 3}]] * 2)

    def test_worlds(self):
        s = self.open('wet=5,26,20', 'reveal=64,0,76,40', 'discover=5@9', pool(110, 25, 3, 1, 1000, 'SandStone'), pool(110, 15, 3, 1, 1000, 'SandStone'), pool(110, 16, 3, 1, 20))
        before = {k: v for k, v in s.saved().items() if k not in ('ids', 'last')}
        self.assertEqual(s.mop(0, 16, 200, 11), counts(1), 'only the world of the map')
        self.assertEqual(s.mop(0, 16, 200, world=2, priority=8), counts(3))
        self.assertEqual({(r['x'], r['y'], r['priority']) for r in s.list(world=2, actions=['mop'])}, {(x, 16, 8) for x in (110, 111, 112)})
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, before, 'the world and the view of the map stay')
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('mop', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        quick, slow = self.open(pool(0, 26, 15, 1, 20)), self.open(pool(0, 26, 15, 1, 20), 'slow=0.01')
        self.assertEqual(quick.mop(0, 25, 15, 6), counts(15))
        self.assertLess(quick.frames(), 4)
        self.assertEqual(slow.mop(0, 25, 15, 6), counts(15))
        self.assertGreater(slow.frames(), 10)

    def test_faults(self):
        for steps, began in (['blocked=not paused'], False), (['instant=on'], False), (['notool=on'], False), (['dud=on'], True), (['jams=1'], True):
            with self.subTest(steps):
                s = self.open('wet=5,26,20', 'wet=6,26,20', *steps)
                self.assertEqual(s.call('mop', dict(x=5, y=26, w=2)), (True, FAILED))
                self.assertEqual(s.fault['began'], began, 'then Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open('wet=5,26,20')
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1), dict(y=1), dict(w=2, h=2), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, h=None), dict(x=1, y=1, world='1'),
                      dict(x=1, y=1, materials=['Water']), dict(x=1, y=1, filters=['liquids']), dict(ids=[1]), dict(x=1, y=1, ids=[1]),
                      dict(x=1, y=1, priority=0), dict(x=1, y=1, priority=10), dict(x=1, y=1, priority='5'), dict(x=1, y=1, priority=True), dict(x=1, y=1, priority=None), [], 'x'):
            bad, body = s.call('mop', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        form = re.search(r'\{"mop_area",new\[\]\{"mop\.",@"\\A(.*?)\\z"\}\}', source)[1]
        for given in dict(x=0, y=0), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, priority='!'), dict(x=5, y=5, w=0, world=9999):
            world, *area = mop.settle(given)
            self.assertRegex(mop.call(world or 1, *area), rf'\A{form}\Z')
        self.assertEqual(mop.call(1, 100, 97, 111, 98, 7), 'mop_area|1|100|97|111|98|7')
        for line in 'mop_area|1|1|1|1|1|', 'mop_area|1|1|1|1|1', 'mop_area|0|1|1|1|1|5', 'mop_area|1|1|1|1|1|0', 'mop_area|1|1|1|1|1|-|5', 'mop_ids|o1|5':
            self.assertNotRegex(line, rf'\A{form}\Z')

    def test_the_game_answers_something_else(self):
        good = counts(8, 2, 3, 1)
        self.assertEqual(json.dumps(mop.render(good), separators=(',', ':')), '{"marked":8,"already_marked":2,"too_deep":3,"no_floor":1}')
        for bad in {}, dict(good, marked=-1), dict(good, too_deep=None), dict(good, no_floor=True), dict(good, unrevealed=1), {k: v for k, v in good.items() if k != 'no_floor'}:
            with self.assertRaises(ValueError):
                mop.render(bad)

    def test_in_a_script(self):
        s = self.open(pool(5, 26, 2, 1, 20), 'wet=9,26,900')
        s.list()
        ok, text = s.server.inner('mop', dict(x=5))
        self.assertEqual((ok, 'error' in json.loads(text)), (False, True))
        bad, body = s.call('run_script', dict(code='''
first = mop(x=5, y=26, w=2, priority=6)
again = mop(x=5, y=26, w=2)
rows = [r for r in get_orders(actions=["mop"], priorities=[5])["orders"]["rows"] if r[4] == 26]
deep = mop(x=9, y=26)
gone = cancel(ids=[r[0] for r in rows])
raise ValueError([first["marked"], again["already_marked"], len(rows), deep["too_deep"], gone["cancelled"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, '[2, 2, 2, 1, 2]', dict(mop=2, cancel=1)), 'the second gave them another priority, the third did nothing')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'mop']
        self.assertEqual(tool, mop.TOOL)
        schema = tool['inputSchema']
        self.assertEqual((set(schema['properties']), schema['required'], schema['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'priority'}, ['x', 'y'], False))
        self.assertEqual(schema['properties']['priority'], dig.PRIORITY)
        for word in [*mop.COUNTS, '150 kg', 'cancel', 'get_orders']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('mop', new['tools'])
        self.assertIn('mop_area', new['calls'])
        self.assertIn('mop', new['bridge'].split('+'))
        self.assertEqual(('mop' in old['tools'], 'mop_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('mop', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_mop_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'mop', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['mop'] * 6 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:7]]
        self.assertEqual(said[:4], [counts(2), counts(3, 2, 1, 6), counts(), dict(error='World unavailable')])
        self.assertTrue('y is missing' in said[4]['error'] and 'ids' in said[5]['error'], said[4:6])
        self.assertEqual(said[6], [0, 0])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('mop_area|1|102|206|103|206|!', log)


if __name__ == '__main__':
    unittest.main()
