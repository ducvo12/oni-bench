"""The dig of map-v1 offline: the real server on game/DigArea.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in dig tool (stub/Dig.cs) works as traced in the installed game: it leaves the fog to its caller, and a new marker starts a frame later. That the
installed game does so is checked by game/contract.ps1. Real orders, and that a marker starts while the game is paused, need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_orders import Orders
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import dig              # noqa: E402
import server           # noqa: E402

NONE = dict.fromkeys(dig.COUNTS, 0)
HUGE = 10 ** 30


def counts(**some):
    return dict(NONE, **some)


class Digs(Orders):
    """World 1 is 64 x 60, revealed for x < 30, with sandstone below y = 11 and gas above, and has the ordered dig at 22, 9. World 2 stands at x = 104."""

    def __init__(self, run, *steps, colony='seen'):
        super().__init__(lambda _, *all_: run(colony, *all_), steps=steps)

    def answer(self, line):
        if not line.startswith('dig_area|'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'dig.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def dig(self, x, y, w=1, h=1, **more):
        bad, body = self.call('dig', dict(x=x, y=y, w=w, h=h, **more))
        assert not bad and list(body) == dig.COUNTS, body
        return body

    def digs(self, **given):
        return {(r['x'], r['y']): r['priority'] for r in self.list(actions=['dig'], **given)}

    def frames(self):
        got = self.step('dug')['frames']
        self.steps.pop()
        return got


class DigTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps, **more):
        s = Digs(self.run_reader, *steps, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The starting tile counts, whatever the signs."""
        for given, xs, ys in (dict(x=10, y=5), (10, 10), (5, 5)), (dict(x=10, y=5, w=3, h=2), (10, 12), (5, 6)), (dict(x=10, y=5, w=-3, h=2), (8, 10), (5, 6)), \
                (dict(x=10, y=5, w=2, h=-3), (10, 11), (3, 5)), (dict(x=10, y=5, w=-1, h=-1), (10, 10), (5, 5)), (dict(x=10, y=5, h=-2), (10, 10), (4, 5)):
            with self.subTest(given):
                s = self.open()
                before = s.digs()
                tiles = {(x, y) for x in range(xs[0], xs[1] + 1) for y in range(ys[0], ys[1] + 1)}
                self.assertEqual(s.dig(**given), counts(marked=len(tiles)))
                self.assertEqual(s.digs(), {**before, **dict.fromkeys(tiles, 5)})

    def test_the_example_of_the_design(self):
        _, left, bottom, right, top, priority = dig.settle(dict(x=100, y=98, w=-3, h=2, priority='!'))
        self.assertEqual((left, right, bottom, top, priority), (98, 100, 98, 99, '!'))

    def test_nothing_selected(self):
        s = self.open()
        before = s.digs()
        for given in dict(w=0), dict(h=0), dict(w=0, h=0), dict(w=0, h=-5), dict(w=9, h=0):
            for x, y in (10, 5), (0, 0), (63, 59), (-HUGE, HUGE), (HUGE, 5):
                self.assertEqual(s.dig(x, y, **given), NONE, (given, x, y))
        self.assertEqual(s.digs(), before)

    def test_only_the_part_in_the_world(self):
        """From each side, from outside, and with numbers that no computer word holds."""
        for given, tiles in ((-3, 1, 5, 2), 2 * 2), ((1, 5, -10, 1), 2), ((5, -4, 1, 6), 2), ((5, 1, 1, -9), 2), ((-2, -2, 4, 4), 4), ((-HUGE, 3, HUGE + 2, 1), 2), ((1, 1, -HUGE, -HUGE), 4):
            with self.subTest(given):
                s = self.open()
                self.assertEqual(s.dig(*given), counts(marked=tiles))
        s = self.open()
        self.assertEqual(s.dig(62, 58, 10, 10), counts(unrevealed=4), 'the upper right corner')
        self.assertEqual(s.dig(70, 70, -8, -12), counts(unrevealed=1), 'towards it from outside')
        self.assertEqual(s.dig(HUGE, HUGE, -HUGE + 60, -HUGE + 58), counts(unrevealed=3), 'also from far away')
        before = s.digs()
        for given in (-1, 5), (64, 5), (5, 60), (5, -1), (-5, -5, 5, 5), (64, 60, 9, 9), (-1, 5, -HUGE, 3), (64, 60, HUGE, HUGE), (HUGE, 5, HUGE, 1), (80, 5, 4, 4):
            self.assertEqual(s.dig(*given), NONE, given)
        self.assertEqual(s.digs(), before, 'the last is in another world, which is not the one that was asked for')

    def test_the_whole_world(self):
        """No cap. Every tile of the world is in one of the numbers, exactly once."""
        s, exact = self.open(), self.open()
        got = s.dig(-HUGE, -HUGE, 3 * HUGE, 3 * HUGE)
        self.assertEqual(sum(got[k] for k in dig.COUNTS[:-1]), 64 * 60)
        self.assertEqual(got['unrevealed'], 34 * 60)
        self.assertGreater(got['marked'], 300)
        self.assertEqual(exact.dig(0, 0, 64, 60), got)
        self.assertEqual(s.digs(), exact.digs())
        again = s.dig(63, 59, -64, -60)
        self.assertEqual(again, dict(got, marked=0, already_marked=got['already_marked'] + got['marked'], insufficient_skill=0))
        self.assertEqual(max(len(line) for line in s.asked), len('dig_area|1|-1|-1|1000000|1000000|5'), 'short, whatever was asked for')

    def test_other_worlds(self):
        s = self.open('discover=5', 'reveal=104,0,20,21', 'fill=104,0,20,3,SandStone,100')
        world = 2
        self.assertEqual(s.dig(0, 0, 400, 2, world=world), counts(marked=2 * 20))
        self.assertEqual(s.digs(world=world), {(x, y): 5 for x in range(104, 124) for y in range(2)})
        self.assertEqual(s.dig(1, 1), counts(marked=1), 'the map did not move')
        s.call('get_map', dict(world=world))
        self.assertEqual(s.dig(104, 2), counts(marked=1), 'the default is the world of the map')
        self.assertEqual(s.dig(1, 2), NONE)
        self.assertEqual(s.dig(1, 2, world=1), counts(marked=1))
        before = s.digs(world=1)
        for bad in 0, 3, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('dig', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)
        self.assertEqual(s.digs(world=1), before)

    # ---- what happens to a tile

    def test_mixed_outcomes(self):
        s = self.open('wall=2,4', 'neutronium=3,4', 'fill=4,4,1,1,Water,100', 'fill=5,4,1,1,Vacuum,0', 'fill=7,4,1,1,Obsidian,1000', 'plan=Bed,6,4', 'plan=Wire,8,40', 'dig=1,4', 'reveal=0,0,1,1')
        before = s.digs()
        got = s.dig(0, 4, 8, 1)
        self.assertEqual(got, dict(marked=2, already_marked=1, not_solid=2, undiggable=2, occupied=1, unrevealed=0, insufficient_skill=1))
        self.assertEqual(s.digs(), {**before, (0, 4): 5, (1, 4): 5, (7, 4): 5}, 'also the one that was there')
        self.assertEqual(s.dig(8, 40), counts(not_solid=1), 'a blueprint in the open is no ground')

    def test_existing_orders_get_the_priority(self):
        s = self.open()
        self.assertEqual(s.dig(10, 5, 2, priority=8), counts(marked=2))
        ids = {(r['x'], r['y']): r['id'] for r in s.list(actions=['dig'])}
        self.assertEqual(s.dig(9, 5, 4, priority='!'), counts(marked=2, already_marked=2))
        self.assertEqual(s.dig(9, 5, 4, priority=1), counts(already_marked=4))
        now = {(r['x'], r['y']): (r['id'], r['priority']) for r in s.list(actions=['dig'])}
        self.assertEqual([now[x, 5][1] for x in range(9, 13)], [1] * 4)
        self.assertEqual({at: now[at][0] for at in ids}, ids, 'the same orders')

    def test_leaving_out_the_priority_is_5(self):
        """Over orders of priority 9, new and old ones in one call, as a drag of the native tool and as an explicit 5"""
        got = []
        for given in {}, dict(priority=5):
            s = self.open()
            s.dig(10, 5, 2, 2, priority=9)
            before = {(r['x'], r['y']): r['id'] for r in s.list(actions=['dig'])}
            self.assertEqual(s.dig(10, 6, 3, -2, **given), counts(marked=2, already_marked=4))
            after = {(r['x'], r['y']): r['id'] for r in s.list(actions=['dig'])}
            self.assertEqual({at: after[at] for at in before}, before)
            self.assertEqual({at: p for at, p in s.digs().items() if at[0] < 15}, {(x, y): 5 for x in (10, 11, 12) for y in (5, 6)})
            ok, text = s.server.inner('dig', dict(x=10, y=5, priority=9))
            self.assertEqual((ok, json.loads(text), s.digs()[10, 5]), (True, counts(already_marked=1), 9))
            bad, body = s.call('run_script', dict(code=f'raise ValueError(dig(x=10, y=5, **{given})["already_marked"])'))
            self.assertEqual((bad, body['message'], body['completed'], s.digs()[10, 5]), (True, '1', dict(dig=1), 5), 'a script too')
            got.append([s.asked, s.digs()])
        self.assertEqual(*got)
        self.assertEqual(dig.TOOL['inputSchema']['properties']['priority']['default'], 5)

    def test_plants_are_uprooted(self):
        """As with the tool of the game: one mark for each plant, which keeps its own priority, and nothing about it in the numbers"""
        steps = ['crop=Bean,5,26,3', 'prio=Bean,7', 'crop=Reed,6,26,1', 'weed=Fern,7,26', 'crop=Rock,8,26,1', 'rooted=Rock', 'crop=Moss,9,26,1']
        s = self.open(*steps)
        self.assertEqual(s.list(actions=['uproot'], targets=['Bean', 'Reed', 'Fern', 'Rock', 'Moss']), [])
        self.assertEqual(s.dig(5, 27, priority='!'), counts(not_solid=1), 'one tile of it is enough')
        first, = s.list(actions=['uproot'], targets=['Bean'])
        self.assertEqual((first['x'], first['y'], first['h'], first['priority']), (5, 26, 3, 7))
        self.assertEqual(s.dig(5, 26, 4, 3), counts(not_solid=12))
        marked = {r['target']: r for r in s.list(actions=['uproot']) if r['target'] != 'Buried Muckroot'}
        self.assertEqual(set(marked), {'Bean', 'Reed', 'Fern'}, 'not what cannot be uprooted or is outside')
        self.assertEqual(marked['Bean'], first, 'the same order, with its priority')
        got = []
        for fogged in [], ['fog=5,26,1,3']:                             # hidden plants, and none at all
            s = self.open(*steps[:2] if fogged else (), *fogged, *([] if fogged else ['fog=5,26,1,3']))
            got.append([s.dig(5, 26, 1, 3), s.list(), s.saved()['last']])
        self.assertEqual(*got)
        s.then('reveal=5,26,1,3')
        self.assertEqual(s.list(actions=['uproot'], targets=['Bean']), [], 'and it was not marked')

    def test_priorities(self):
        s = self.open()
        for n, p in enumerate([*range(1, 10), '!']):
            s.dig(n, 0, priority=p)
            self.assertEqual(s.digs(priorities=[p])[n, 0], p)
        s.dig(20, 0)
        self.assertEqual(s.digs()[20, 0], 5, 'the default, not what the player chose last in the game')

    # ---- skills

    def test_skills(self):
        """A skill that somebody has is no warning."""
        for steps, lacking in ([], 3), (['able=149'], 3), (['able=150'], 0):
            s = self.open('fill=5,5,3,1,Obsidian,1000', *steps)
            self.assertEqual(s.dig(4, 5, 5), counts(marked=5, insufficient_skill=lacking), steps)
            self.assertEqual(len([at for at in s.digs() if at[1] == 5]), 5, 'the orders stay')
            self.assertEqual(s.dig(4, 5, 5), counts(already_marked=5), 'only for new ones')

    def test_the_status_comes_a_frame_later(self):
        s = self.open('fill=5,5,1,1,Obsidian,1000')
        self.assertEqual(s.dig(5, 5), counts(marked=1, insufficient_skill=1))
        self.assertEqual(s.frames(), 1)
        s.dig(5, 20)
        self.assertEqual(s.frames(), 0, 'nothing to wait for')

    def test_the_status_does_not_come(self):
        s = self.open('asleep=on')
        self.assertEqual(s.dig(5, 5, 2), counts(marked=2, insufficient_skill=None))
        self.assertEqual(s.frames(), 30)
        self.assertEqual(s.dig(5, 5), counts(already_marked=1), 'the order counts')

    # ---- the fog

    def test_the_fog_says_nothing(self):
        """Two worlds with the same revealed tiles. What is behind the fog differs in ground, buildings, blueprints and orders."""
        got = []
        for colony, steps in ('seen', []), ('hidden', ['wall=31,5', 'neutronium=32,5', 'fill=33,5,1,1,Water,9', 'fill=34,3,3,3,Obsidian,9', 'plan=Bed,38,5', 'dig=39,5', 'able=49']):
            s = self.open(*steps, colony=colony)
            before = [(r['x'], r['y']) for r in s.list()]
            got.append([before, s.dig(29, 5, 12), s.dig(63, 0, -40, 60, priority='!'), s.dig(35, 5), s.dig(45, 45, 5, 5), s.list(), s.ids(*[r['id'] for r in s.list(actions=['dig'])]), s.saved()['last']])
            self.assertEqual(got[-1][3], counts(unrevealed=1))
        self.assertEqual(*got)
        self.assertEqual(got[0][1], counts(marked=1, unrevealed=11))
        self.assertTrue(all(x < 30 for r in got[0][5] if r['action'] == 'dig' for x in [r['x']]))

    def test_no_order_behind_the_fog(self):
        """Also not later, when the tiles are revealed."""
        s = self.open()
        s.dig(28, 5, 6)
        s.then('reveal=30,0,10,20')
        self.assertEqual({at for at in s.digs() if at[1] == 5}, {(28, 5), (29, 5)})
        self.assertEqual(s.dig(28, 5, 6), counts(already_marked=2, marked=4))

    def test_no_ids(self):
        s = self.open()
        before = s.server.state()
        s.dig(0, 0, 30, 11)
        self.assertEqual(s.server.state(), before)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        """And the answer is the same."""
        quick, slow = self.open(), self.open('slow=0.001')
        self.assertEqual(quick.dig(0, 0, 64, 60), slow.dig(0, 0, 64, 60))
        self.assertEqual(quick.digs(), slow.digs())
        slow.steps.pop()
        self.assertGreater(slow.frames(), 50)

    def test_nothing_without_the_native_checks(self):
        for step in 'blocked=not paused', 'filter=-TILES', 'filter=NATURALBACKWALL':
            s = self.open(step)
            before = s.digs()
            self.assertEqual(s.call('dig', dict(x=5, y=5)), (True, dict(error='The game failed. It is unknown whether orders were placed.')), step)
            self.assertFalse(s.fault['began'])
            self.assertEqual(s.digs(), before)

    def test_a_fault_in_the_middle_is_reported(self):
        s = self.open('fails=2')
        self.assertEqual(s.call('dig', dict(x=5, y=5, w=4)), (True, dict(error='The game failed. It is unknown whether orders were placed.')))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open()
        for given in ({}, dict(x=1), dict(y=1), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=None, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, w=None), dict(x=1, y=1, h='2'), dict(x=1, y=1, h=False),
                      dict(x=1, y=1, world='1'), dict(x=1, y=1, world=True), dict(x=1, y=1, world=None), dict(x=1, y=1, cells=[[1, 1]]), dict(x=1, y=1, details=True), [], 'x',
                      *(dict(x=1, y=1, priority=p) for p in (0, 10, -1, 5.0, '5', '', '!!', None, True, [5], 'yellow'))):
            bad, body = s.call('dig', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        form = re.search(r'{"dig_area",new\[\]{"dig\.",@"\\A(.*?)\\z"}}', source)[1]
        for x, y, w, h, p in (0, 0, 1, 1, 5), (-HUGE, HUGE, HUGE, -HUGE, '!'), (HUGE, -HUGE, HUGE, 0, 9), (99, 98, -100, -99, 1), (0, 0, 0, 0, 1), (999999, 1000000, 5, 5, 1):
            line = dig.call(*[n or 1 for n in dig.settle(dict(x=x, y=y, w=w, h=h, priority=p))[:1]], *dig.settle(dict(x=x, y=y, w=w, h=h, priority=p))[1:])
            self.assertRegex(line, rf'\A{form}\Z')
        for line in 'dig_area|1|1|1|1|1|0', 'dig_area|1|1|1|1|5', 'dig_area|1|-2|1|1|1|5', 'dig_area|0|1|1|1|1|5', 'dig_area|1|1|1|1|10000000|5':
            self.assertNotRegex(line, rf'\A{form}\Z')

    def test_the_game_answers_something_else(self):
        for change in dict(marked=-1), dict(marked=None), dict(insufficient_skill=1), dict(insufficient_skill=-1), dict(cells=[]), dict(occupied=1.5):
            with self.assertRaises(ValueError):
                dig.render(dict(NONE, **change))

    def test_in_a_script(self):
        s = self.open('fill=5,5,1,1,Obsidian,1000')
        s.dig(5, 20)
        ok, text = s.server.inner('dig', dict(x=4, y=5, w=2, h=1, priority='!'))
        self.assertEqual((ok, json.loads(text)), (True, counts(marked=2, insufficient_skill=1)))
        ok, text = s.server.inner('dig', dict(x=4))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='y is missing. x and y are the starting tile.')))
        bad, body = s.call('run_script', dict(code='''
row = dict(y=6, h=-2)
got = [dig(x=x, w=2, **row)["marked"] for x in (1, 1, 10)]
dig(x=1, y=1, w=0)
found = [r for r in get_orders(actions=["dig"])["orders"]["rows"] if r[4] == 6]
raise ValueError([got, len(found)])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, '[[4, 0, 4], 4]', dict(dig=3)), 'the second one may have given them another priority, and the empty one did nothing')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'dig']
        self.assertEqual(tool, dig.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['required'], tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'priority'}, ['x', 'y'], False))
        for word in [*dig.COUNTS, 'get_orders', 'uprooting', 'cancel']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        """baseline-v1 keeps its own dig."""
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('dig', new['tools'])
        self.assertEqual(('dig_area' in new['calls'], 'dig' in new['calls'], 'dig' in new['bridge'].split('+')), (True, False, True))
        self.assertEqual(('dig_area' in old['calls'], 'dig' in old['calls'], old['bridge']), (False, True, 'run-calls/1'))
        self.assertEqual(next(t for t in server.TOOLS if t['name'] == 'dig')['inputSchema']['required'], ['x', 'y'])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_rehearsal(self):
        """The scripted rehearsal also works with the dig of this profile."""
        self.attend('rehearse', 'good', '--set', 'profile=map-v1')
        log = (self.folder / 'scripted.log').read_text(encoding='utf-8')
        self.assertNotIn('FAIL', log)
        self.assertIn("dig {'x': 103, 'y': 206} -> {\"marked\":1,", log)

    def test_dig_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'dig', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['dig'] * 5 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        first, more, none, world, bad, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:6])
        self.assertEqual(first, counts(marked=2))
        self.assertEqual(more, dict(marked=2, already_marked=2, not_solid=10, undiggable=20, occupied=0, unrevealed=6, insufficient_skill=1))
        self.assertEqual(none, NONE)
        self.assertEqual((world, 'x is missing' in bad['error']), (dict(error='World unavailable'), True))
        self.assertEqual(script, [1, 0])
        self.assertEqual([c['result'][0] for c in done['toolCalls'][6:]], ['269.9', str(820 + 400 * 5), 'Submitted'])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('dig_area|1|102|206|103|206|!', log)
        self.assertIn('dig_area|1|-1|205|1000000|206|5', log)


if __name__ == '__main__':
    unittest.main()
