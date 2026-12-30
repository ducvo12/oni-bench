"""set_priority of map-v1 offline: the real server on game/PriorityOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in game (stub/Priority.cs) sorts things into the filters of the installed one and passes priorities on as that does: from a farm plot to its plant and from a
blueprint to its digs. That the installed game does so is checked by game/contract.ps1. Real changes need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_deconstruct import piece, Wrecks
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import priority         # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether priorities were changed.')
GONE, FIXED = priority.REASONS


def done(level, changed=0, unchanged=0, **errors):
    return dict(changed=changed, unchanged=unchanged, priority=level, **errors)


class Ranks(Wrecks):
    """World 1 of test_cancel.py. The things of these tests stand at x 0-14, y 25-30, where nothing else is. All of them start with the priority 5."""

    def answer(self, line):
        if not line.startswith('prioritize_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'priority.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def rank(self, level, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('set_priority', dict(given, priority=level, **(dict(ids=list(ids)) if ids else {})))
        assert not bad and list(body)[:3] == ['changed', 'unchanged', 'priority'] and set(body) <= {'changed', 'unchanged', 'priority', 'errors'}, body
        if 'errors' in body:
            assert ids and body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def levels(self, *names):
        got = self.step('levels=' + ';'.join(names))
        self.steps.pop()
        return got

    def order(self, action, x, y):
        one, = [r['id'] for r in self.list(actions=[action]) if r['x'] <= x < r['x'] + r['w'] and r['y'] <= y < r['y'] + r['h']]
        return one


class PriorityTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Ranks(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        field = [(x, y) for x in range(4, 9) for y in range(25, 31)]
        for given, xs, ys in (dict(x=6, y=27), (6, 6), (27, 27)), (dict(x=6, y=27, w=2, h=3), (6, 7), (27, 29)), (dict(x=6, y=27, w=-2, h=-2), (5, 6), (26, 27)), (dict(x=6, y=27, w=-1, h=2), (6, 6), (27, 28)), (dict(x=6, y=27, w=2, h=-2), (6, 7), (26, 27)):
            with self.subTest(given):
                s = self.open(steps=[f'plan=P{x}-{y},{x},{y}' for x, y in field])
                tiles = {(x, y): 8 if xs[0] <= x <= xs[1] and ys[0] <= y <= ys[1] else 5 for x, y in field}
                self.assertEqual(s.rank(8, **given), done(8, list(tiles.values()).count(8)))
                self.assertEqual({(r['x'], r['y']): r['priority'] for r in s.list(actions=['build']) if 25 <= r['y'] <= 30}, tiles)

    def test_nothing_selected(self):
        s = self.open(steps=['plan=Shed,5,27'])
        before = s.all()
        for given in dict(x=5, y=27, w=0), dict(x=5, y=27, h=0), dict(x=5, y=27, w=0, h=HUGE), dict(x=-1, y=27), dict(x=64, y=27, w=HUGE), dict(x=5, y=60, h=9), dict(x=HUGE, y=HUGE), dict(x=-1, y=-1, w=-HUGE, h=-HUGE), dict(x=7, y=28, w=3, h=2), \
                dict(x=5, y=27, filters=['digging']):
            self.assertEqual(s.rank('!', **given), done('!'), given)
        self.assertEqual(s.all(), before)

    def test_only_the_part_in_the_world(self):
        """No area cap either."""
        steps = ['plan=A,0,27', 'plan=B,1,27', 'plan=C,3,27']
        s = self.open(steps=steps)
        self.assertEqual(s.rank(2, x=-3, y=27, w=5), done(2, 2))
        self.assertEqual(s.levels('A', 'B', 'C'), [2, 2, 5])
        s = self.open(steps=steps)
        got = s.rank(2, x=-HUGE, y=-HUGE, w=3 * HUGE, h=3 * HUGE)
        self.assertGreater(got['changed'], 10)
        self.assertEqual(s.levels('A', 'B', 'C'), [2, 2, 2])
        self.assertEqual(s.rank(2, x=0, y=0, w=64, h=60), done(2, 0, got['changed'] + got['unchanged']), 'all of it once')
        self.assertEqual({r['priority'] for r in s.list()} - {None}, {2})

    def test_a_part_of_the_footprint(self):
        for given in dict(x=5, y=26), dict(x=7, y=27), dict(x=0, y=25, w=15, h=6):
            with self.subTest(given):
                s = self.open(steps=[piece('Cot', 5, 26, 3, 2)])
                self.assertEqual(s.rank(7, **given), done(7, 1), 'once')
                self.assertEqual(s.rank(7, **given), done(7, 0, 1))

    def test_what_has_no_priority_is_skipped(self):
        s = self.open(steps=[piece('Wall', 5, 27), piece('Kiln', 6, 27), 'idle=Wall', 'wreck=Hanger,7,27', 'idle=Hanger'])
        self.assertEqual(s.rank(7, x=5, y=27, w=3), done(7, 1))
        self.assertEqual(s.levels('Wall', 'Kiln', 'Hanger'), [5, 7, 5])

    # ---- the filters

    FIELD = ['plan=Shed,1,27', piece('Old', 2, 27), 'mark=deconstruct,Old', 'pit=3,27', piece('Bin', 4, 27), 'bin=Bin', piece('Kiln', 5, 27), piece('Bin Two', 6, 27), 'bin=Bin Two', 'mark=deconstruct,Bin Two']

    def test_filters(self):
        """Each takes what the tool of the game takes. What is to be taken down is construction, whatever it is."""
        for names, taken in ((['construction'], {1, 2, 6}), (['digging'], {3}), (['cleaning'], {4}), (['duties'], {5}), (['duties', 'digging', 'duties'], {3, 5}), (priority.FILTERS, set(range(1, 7))), (None, set(range(1, 7)))):
            with self.subTest(names):
                s = self.open(steps=self.FIELD)
                more = dict(filters=names) if names else {}
                self.assertEqual(s.rank(9, x=0, y=27, w=9, **more), done(9, len(taken)))
                got = s.levels('Shed', 'Old', 'Bin', 'Kiln', 'Bin Two')
                self.assertEqual({n for n, level in zip((1, 2, 4, 5, 6), got) if level == 9}, taken - {3})
                self.assertEqual({r['priority'] for r in s.list(actions=['dig']) if r['y'] == 27}, {9 if 3 in taken else 5})

    def test_cleaning_and_living(self):
        """Sweeping and mopping are cleaning. Plants and critters are duties."""
        s = self.open(steps=['mark=sweep,Ore Four', 'prio=Ore Four,5', 'mark=wrangle,Stone Hatch', 'mark=uproot,Buried Muckroot', 'prio=Buried Muckroot,4'])
        self.assertEqual(s.rank(3, x=4, y=48, filters=['duties', 'digging', 'construction']), done(3))
        self.assertEqual(s.rank(3, x=4, y=48, filters=['cleaning']), done(3, 1))
        for name, x, y in ('Stone Hatch', 22, 22), ('Buried Muckroot', 21, 20):
            self.assertEqual(s.rank(3, x=x, y=y, filters=['cleaning', 'digging', 'construction']), done(3), name)
            self.assertEqual(s.rank(3, x=x, y=y, filters=['duties']), done(3, 1), name)
        self.assertEqual(s.levels('Ore Four', 'Stone Hatch', 'Buried Muckroot'), [3, 3, 3])

    def test_the_filter_names_match(self):
        source = (test_run.HERE.parent / 'game/PriorityOrder.cs').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'\{"(\w+)",ToolParameterMenu\.FILTERLAYERS\.(\w+)\}', source), [('construction', 'CONSTRUCTION'), ('digging', 'DIG'), ('cleaning', 'CLEAN'), ('duties', 'OPERATE')])
        self.assertEqual(priority.FILTERS, re.findall(r'\{"(\w+)",ToolParameterMenu', source))

    # ---- one priority for several things

    def test_the_example_of_the_design(self):
        """Two IDs of one setting, and one that is stale"""
        s = self.open(steps=[piece('Kiln', 5, 27), 'mark=deconstruct,Kiln', 'plan=Shed,8,27'])
        kiln, order, plan = s.at(5, 27), s.order('deconstruct', 5, 27), s.order('build', 8, 27)
        s.then('built=Shed')
        bad, body = s.call('set_priority', dict(ids=[kiln, order, plan], priority=8))
        self.assertEqual((bad, body), (False, dict(changed=1, unchanged=0, priority=8, errors=dict(fields=['id', 'reason'], rows=[[plan, GONE]]))))
        self.assertEqual(s.rank(8, order), done(8, 0, 1))
        self.assertEqual(s.rank(8, x=5, y=27), done(8, 0, 1))
        self.assertEqual([r['priority'] for r in s.list(actions=['deconstruct']) if r['y'] == 27], [8])

    def test_ids(self):
        s = self.open(steps=[piece('Kiln', 5, 27), 'plan=Shed,6,27', 'mark=wrangle,Stone Hatch', 'mark=attack,Stone Hatch'])
        kiln, plan = s.at(5, 27), s.order('build', 6, 27)
        both = [r['id'] for r in s.list(targets=['Stone Hatch'])]
        self.assertEqual(len(both), 2)
        before = s.all()
        self.assertEqual(s.rank(3, kiln, plan, *both, plan, kiln), done(3, 3), 'the two orders for the critter are one')
        self.assertEqual(s.levels('Kiln', 'Shed', 'Stone Hatch'), [3, 3, 3])
        self.assertEqual(s.all(), {n: dict(r, priority=3) if n in (plan, *both) else r for n, r in before.items()}, 'with the same IDs, and nothing else changed')
        self.assertEqual(s.rank(4, plan), done(4, 1))
        self.assertEqual(s.rank(4, kiln, plan, both[0]), done(4, 2, 1))

    def test_mixed_ids(self):
        """Every one for itself, and the rows are in the order of the request."""
        s = self.open('Stone Hatch', steps=[piece('Kiln', 5, 27), piece('Wall', 6, 27), 'plan=Shed,7,27', 'idle=Wall'])
        kiln, wall, plan = s.at(5, 27), s.at(6, 27), s.order('build', 7, 27)
        got = s.rank('!', 9999, wall, plan, kiln, wall, -4, HUGE, kiln, 0)
        self.assertEqual(got, done('!', 2, errors={9999: GONE, wall: FIXED, -4: GONE, HUGE: GONE, 0: GONE}))
        self.assertEqual(list(got['errors']), [9999, wall, -4, HUGE, 0])
        self.assertEqual(s.levels('Kiln', 'Shed', 'Wall'), ['!', '!', 5])
        self.assertEqual(s.rank(5, 77), done(5, errors={77: GONE}))
        self.assertEqual([line for line in s.asked if '77' in line], [], 'the game is not asked about an ID that was never given')

    def test_an_order_without_an_errand(self):
        """The switch waits, but nobody has to go there. The priority belongs to the errands of its building."""
        s = self.open('Switch')
        s.set('Switch', switched_on=True)
        order, = [r for r in s.list(actions=['configure']) if r['target'] == 'Switch']
        self.assertIsNone(order['priority'])
        before = s.levels('Switch')
        self.assertEqual(s.rank(8, order['id']), done(8, errors={order['id']: FIXED}))
        self.assertEqual(s.levels('Switch'), before)

    def test_no_duplicants(self):
        """The game gives them such a part too, for the errands of others on them."""
        s = self.open('Ada', steps=['prio=Ada,5'])
        self.assertEqual(s.rank(8, 1), done(8, errors={1: FIXED}))
        s.rank(8, x=0, y=0, w=64, h=60)
        self.assertEqual(s.levels('Ada'), [5])

    def test_a_farm_plot_and_its_plant(self):
        steps = [piece('Plot', 21, 19), 'prio=Buried Muckroot,5', 'mark=uproot,Buried Muckroot']
        s = self.open(steps=[*steps, 'potted=Plot,Buried Muckroot'])
        plot, plant = s.at(21, 19), s.order('uproot', 21, 20)
        self.assertEqual(s.rank(7, plot, plant), done(7, 1), 'one setting')
        self.assertEqual(s.levels('Plot', 'Buried Muckroot'), [7, 7])
        self.assertEqual(s.rank(2, plant), done(2, 1))
        self.assertEqual(s.levels('Plot', 'Buried Muckroot'), [2, 2])
        self.assertEqual(s.rank(6, x=21, y=20), done(6), 'the tool of the game leaves out the plant')
        self.assertEqual(s.rank(6, x=21, y=20, h=-2), done(6, 1))
        self.assertEqual(s.levels('Plot', 'Buried Muckroot'), [6, 6])

        s = self.open(steps=[*steps, 'prio=Buried Muckroot,8', 'potted=Plot,Buried Muckroot,loaded'])
        plot, plant = s.at(21, 19), s.order('uproot', 21, 20)
        self.assertEqual(s.rank(5, plot, plant), done(5, 1), 'only the plant had another one')
        self.assertEqual(s.levels('Plot', 'Buried Muckroot'), [5, 5])
        self.assertEqual(s.rank(5, plant, plot), done(5, 0, 1))

    def test_a_blueprint_and_its_digs(self):
        """They have a priority each. The blueprint passes its own on, and a dig still counts as changed if it was chosen too."""
        s = self.open(steps=['plan=Shed,5,27', 'pit=5,27', 'heir=Shed'])
        dig, plan = s.order('dig', 5, 27), s.order('build', 5, 27)

        def both():
            return [r['priority'] for n in (plan, dig) for r in s.list() if r['id'] == n]
        self.assertEqual(s.rank(7, plan, dig), done(7, 2))
        self.assertEqual(s.rank(8, x=5, y=27), done(8, 2))
        self.assertEqual(s.rank(3, plan), done(3, 1), 'only what was asked for is counted')
        self.assertEqual(both(), [3, 3])
        self.assertEqual(s.rank(9, x=5, y=27, filters=['digging']), done(9, 1))
        self.assertEqual(both(), [3, 9])

    # ---- the yellow alert

    def test_yellow_alert(self):
        s = self.open(steps=[piece('Kiln', 5, 27), piece('Forge', 6, 27)])
        kiln, forge = s.at(5, 27), s.at(6, 27)
        self.assertEqual(s.rank('!', kiln), done('!', 1))
        self.assertEqual(s.levels('Kiln', 'Forge'), ['!', 5])
        self.assertEqual(s.rank('!', x=5, y=27, w=2), done('!', 1, 1))
        self.assertEqual(s.rank(1, kiln), done(1, 1), 'the game stores a 1 with the alert, but it is another priority')
        self.assertEqual(s.rank('!', kiln), done('!', 1))
        self.assertEqual(s.rank(9, kiln, forge), done(9, 2))
        self.assertEqual(s.levels('Kiln', 'Forge'), [9, 9])

    # ---- the fog and the worlds

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [piece('Kiln', 35, 27), 'plan=Shed,36,27', 'pit=37,27']:
            s = self.open(steps=steps)
            before = s.all()
            got.append([before, s.rank(9, x=31, y=25, w=32, h=6), s.rank(9, x=0, y=25, w=64, h=6), s.saved()['last']])
            self.assertEqual(got[-1][1:3], [done(9), done(9)])
        self.assertEqual(*got)
        self.assertEqual(s.levels('Kiln', 'Shed'), [5, 5])

    def test_something_that_reaches_into_the_fog(self):
        s = self.open(steps=[piece('Long', 28, 27, 4, 1)])
        self.assertEqual(s.rank(9, x=30, y=27, w=2), done(9), 'the hidden part does not count')
        self.assertEqual(s.rank(9, x=29, y=27, w=3), done(9, 1))

    def test_hidden_again(self):
        s = self.open(steps=[piece('Kiln', 5, 27)])
        kiln = s.at(5, 27)
        s.then('fog=5,27,1,1')
        self.assertEqual(s.rank(9, kiln), done(9, errors={kiln: GONE}))
        self.assertEqual(s.levels('Kiln'), [5])

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,40', 'discover=5@9', piece('Kiln', 5, 27), piece('Far', 110, 15), piece('Farther', 111, 15)])
        away, = s.ask('inspect_cell', cells=[[110, 15]], world=2, filters=['buildings'])['buildings']
        s.rank(2, x=0, y=27, w=200, h=-30)
        self.assertEqual(s.levels('Kiln', 'Far', 'Farther'), [2, 5, 5], 'only the world of the map')
        self.assertEqual(s.rank(8, away['id'], s.at(5, 27)), done(8, 2), 'IDs lead to every world')
        self.assertEqual(s.rank(4, x=111, y=15, world=2), done(4, 1))
        self.assertEqual(s.levels('Kiln', 'Far', 'Farther'), [8, 8, 4])
        self.assertEqual(s.saved()['world'], 1)
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('set_priority', dict(x=1, y=3, world=bad, priority=5)), (True, dict(error='World unavailable')), bad)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        steps = [piece(f'K{x}-{y}', x, y) for x in range(15) for y in range(25, 31)]
        quick, slow = self.open(steps=steps), self.open(steps=[*steps, 'slow=0.01'])
        self.assertEqual(quick.rank(6, x=0, y=25, w=15, h=6), done(6, 90))
        self.assertLess(quick.frames(), 3)
        self.assertEqual(slow.rank(6, x=0, y=25, w=15, h=6), done(6, 90))
        self.assertGreater(slow.frames(), 10)

    def test_faults(self):
        s = self.open(steps=[piece('Kiln', 5, 27), 'blocked=not paused'])
        self.assertEqual(s.call('set_priority', dict(x=5, y=27, priority=6)), (True, FAILED))
        self.assertFalse(s.fault['began'])
        self.assertEqual(s.levels('Kiln'), [5])
        s = self.open(steps=[piece('Kiln', 5, 27), piece('Forge', 6, 27), 'jams=1'])
        self.assertEqual(s.call('set_priority', dict(x=5, y=27, w=2, priority=6)), (True, FAILED))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=[piece('Kiln', 5, 27)])
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1, y=1), dict(ids=[1]), dict(priority=5), dict(x=1, priority=5), dict(w=2, h=2, priority=5), dict(filters=['duties'], priority=5), dict(world=1, priority=5), dict(x='1', y=1, priority=5), dict(x=True, y=1, priority=5),
                      dict(x=1, y=1, w=1.5, priority=5), dict(x=1, y=1, h=None, priority=5), dict(x=1, y=1, world='1', priority=5), dict(x=1, y=1, filters=[], priority=5), dict(x=1, y=1, filters='duties', priority=5),
                      dict(x=1, y=1, filters=['Duties'], priority=5), dict(x=1, y=1, filters=['duties', 'all'], priority=5), dict(x=1, y=1, filters=None, priority=5), dict(x=1, y=1, filters=[['duties']], priority=5),
                      *(dict(where, priority=p) for where in (dict(x=1, y=1), dict(ids=[1])) for p in (0, 10, -1, '5', '!!', 'high', True, None, 5.0, [5])),
                      dict(ids=[], priority=5), dict(ids=5, priority=5), dict(ids=None, priority=5), dict(ids=['5'], priority=5), dict(ids=[1.0], priority=5), dict(ids=[True], priority=5), dict(ids=[1], x=5, y=5, priority=5), dict(ids=[1], w=1, priority=5),
                      dict(ids=[1], world=1, priority=5), dict(ids=[1], filters=['duties'], priority=5), dict(x=1, y=1, type='Kiln', priority=5), dict(id=1, priority=5), [], 'x'):
            bad, body = s.call('set_priority', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        parts = {n: re.search(rf'const string {n}="(.*?)";', source)[1] for n in ('Errands', 'Thing')}
        self.assertEqual(parts['Errands'], f'({"|".join(priority.FILTERS)})')

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"priority\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+(\w+)\+@?"', lambda m: parts[m[1]], text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        area, ids = form('prioritize_area'), form('prioritize_ids')
        for given in dict(x=0, y=0, priority=1), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, filters=priority.FILTERS[::-1], priority='!'), dict(x=5, y=5, w=0, world=9999, filters=['duties', 'duties'], priority=9):
            self.assertRegex(priority.call(priority.settle(given), 1, {}), rf'\A{area}\Z')
        self.assertEqual(priority.call(priority.settle({"x": 100, "y": 98, "w": 10, "h": -3, "filters": ["digging"], "priority": 7}), 1, {}), 'prioritize_area|1|100|96|109|98|digging|7')
        self.assertRegex(priority.call(priority.settle(dict(ids=[3, 1, 2, 9], priority=9)), 1, {'o123': 1, 'o-5g2:h:77': 2, 'o9': 3}), rf'\A{ids}\Z')
        for line in 'prioritize_area|1|1|1|1|1||5', 'prioritize_area|1|1|1|1|1|-', 'prioritize_area|1|1|1|1|1|all|5', 'prioritize_area|1|1|1|1|1|-|0', 'prioritize_ids||5', 'prioritize_ids|o1', 'prioritize_ids|o1;|5', 'prioritize_ids|o1|10':
            self.assertNotRegex(line, rf'\A({area}|{ids})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2, 3], priority=7), dict(o1=1, o2=2, o3=3)
        good = dict(changed=1, unchanged=0, refused=[['o2', GONE]], faults=[])
        self.assertEqual(priority.render(wanted, good, known), done(7, 1, errors=dict(fields=['id', 'reason'], rows=[[2, GONE]])))
        for change in dict(changed=3), dict(changed=0), dict(changed=-1), dict(changed=True), dict(refused=[['o2', 'why']]), dict(refused=[['o1', FIXED], ['o2', FIXED], ['o3', GONE]]):
            with self.assertRaises(ValueError):
                priority.render(wanted, dict(good, **change), known)
        self.assertEqual(priority.render(dict(area=[], priority='!'), dict(good, refused=[], faults=['Doors: Exception']), {}), dict(done('!', 1), incomplete=True))

    def test_in_a_script(self):
        s = self.open(steps=[piece('Kiln', 5, 27), piece('Forge', 6, 27)])
        s.list()
        ok, text = s.server.inner('set_priority', dict(x=5, y=27))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='Give priority: 1–9 or "!".')))
        bad, body = s.call('run_script', dict(code='''
first = set_priority(x=5, y=27, w=2, priority=6)
again = set_priority(x=5, y=27, w=2, priority=6)
stale = set_priority(ids=[999], priority=6)
alert = set_priority(x=5, y=27, priority="!")
raise ValueError([first["changed"], again["unchanged"], stale["errors"]["rows"], alert["priority"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[2, 2, [[999, 'object_unavailable']], '!']", dict(set_priority=2)), 'a call that changed nothing is not counted')

    def test_one_convention_for_all(self):
        """The orders with a priority share its words and its default, in the schema too. Here it must be given."""
        said = 'Accepts integers 1–9 or `"!"` for Yellow Alert. Omitting priority applies 5, overwriting existing priorities wherever the native action sets priority.'
        self.assertIn(said, (test_run.ROOT.parent / 'research/mcp-design.md').read_text(encoding='utf-8'))
        tools = {t['name']: t['inputSchema'] for t in self.open().server.session.tools}
        for name in 'dig', 'build', 'deconstruct', 'harvest', 'sweep', 'mop':
            field = tools[name]['properties']['priority']
            self.assertEqual((field['enum'], field['default'], field['description'][:len(said)]), ([*range(1, 10), '!'], 5, said), name)
            self.assertNotIn('priority', tools[name].get('required', []), name)
        self.assertNotIn('default', tools['set_priority']['properties']['priority'])
        self.assertIn('priority', tools['set_priority']['required'])

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'set_priority']
        self.assertEqual(tool, priority.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['required'], tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'filters', 'ids', 'priority'}, ['priority'], False))
        for word in [*priority.REASONS, *priority.FILTERS, *priority.COUNTS, 'errors', 'incomplete', 'get_orders']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('set_priority', new['tools'])
        self.assertLessEqual({'prioritize_area', 'prioritize_ids'}, set(new['calls']))
        self.assertIn('priority', new['bridge'].split('+'))
        self.assertEqual(('set_priority' in old['tools'], 'prioritize_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('set_priority', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_set_priority_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'set_priority', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['set_priority'] * 7 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:8]]
        self.assertEqual(said[:4], [done(7, 1), done('!', 1), done('!', 0, 1), done(8, errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]]))])
        self.assertEqual(said[4], dict(error='World unavailable'))
        self.assertTrue('either' in said[5]['error'] and 'priority' in said[6]['error'], said[5:7])
        self.assertEqual(said[7], [done(9, 1), done(9, 0, 1)])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('prioritize_area|1|100|-1|103|210|construction,duties|!', log)


if __name__ == '__main__':
    unittest.main()
