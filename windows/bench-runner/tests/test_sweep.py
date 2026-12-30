"""sweep of map-v1 offline: the real server on game/SweepOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in game (stub/Sweep.cs) marks items and refuses what the game would refuse. That the installed game does so is checked by game/contract.ps1. Real sweeps need
a live run.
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
import server           # noqa: E402
import sweep            # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether orders were placed.')
GONE, FIXED = sweep.REASONS


def done(marked=0, already=0, **errors):
    return dict(marked=marked, already_marked=already, **errors)


def lump(name, x, y, kind='Cuprite'):
    return f'lump={kind},{name},{x},{y}'


class Sweeps(Cancels):
    """World 1 of test_cancel.py. The items of these tests lie at x 0-14, y 25-30, where nothing else is."""

    def answer(self, line):
        if not line.startswith('sweep_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'sweep.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def sweep(self, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('sweep', dict(given, ids=list(ids)) if ids else given)
        assert not bad and list(body)[:2] == sweep.COUNTS and set(body) <= {*sweep.COUNTS, 'errors'}, body
        if 'errors' in body:
            assert ids and body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def marks(self, **given):
        """The sweeps where these tests put things: the name to the ID and the priority"""
        return {r['target']: (r['id'], r['priority']) for r in self.list(actions=['sweep'], **given) if 25 <= r['y'] <= 30}

    def levels(self):
        return {name: p for name, (_, p) in self.marks().items()}

    def at(self, x, y):
        """The IDs of the items there by name"""
        return {r['type']: r['id'] for r in self.cells((x, y), filters=['debris']).get('debris', [])}


class SweepTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Sweeps(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        field = [(x, y) for x in range(3, 9) for y in range(25, 31)]
        for given, xs, ys in (dict(x=5, y=27), (5, 5), (27, 27)), (dict(x=5, y=27, w=3, h=2), (5, 7), (27, 28)), (dict(x=5, y=27, w=-3, h=-2), (3, 5), (26, 27)), (dict(x=5, y=27, w=2, h=-3), (5, 6), (25, 27)), \
                (dict(x=5, y=27, w=-1, h=-1), (5, 5), (27, 27)), (dict(x=5, y=27, h=-2), (5, 5), (26, 27)):
            with self.subTest(given):
                s = self.open(steps=[lump(f'{x} {y}', x, y) for x, y in field])
                wanted = {f'{x} {y}' for x, y in field if xs[0] <= x <= xs[1] and ys[0] <= y <= ys[1]}
                self.assertEqual(s.sweep(**given), done(len(wanted)))
                self.assertEqual(set(s.marks()), wanted)

    def test_the_examples_of_the_design(self):
        wanted = sweep.settle({"x": 100, "y": 98, "w": 12, "h": 4, "priority": 7})
        self.assertEqual(wanted, dict(world=None, area=[100, 98, 111, 101], priority=7))
        self.assertEqual(sweep.call(wanted, 1, {}), 'sweep_area|1|100|98|111|101|7')
        wanted = sweep.settle({"ids": [42, 57, 83], "priority": 8})
        self.assertEqual(sweep.call(wanted, 1, dict(o1=42, o2=57, o3=83)), 'sweep_ids|o1;o2;o3|8')
        self.assertEqual(json.dumps(sweep.render(dict(area=[]), dict(marked=14, already_marked=3, refused=[], faults=[]), {}), separators=(',', ':')), '{"marked":14,"already_marked":3}')

    def test_nothing_selected(self):
        s = self.open(steps=[lump('Ore', 5, 27)])
        for given in dict(x=5, y=27, w=0), dict(x=5, y=27, h=0), dict(x=5, y=27, w=0, h=0), dict(x=0, y=0, w=0, h=HUGE), dict(x=6, y=27), dict(x=-1, y=27), dict(x=64, y=27, w=HUGE), dict(x=5, y=60, h=9), dict(x=HUGE, y=HUGE):
            self.assertEqual(s.sweep(**given), done(), given)
        self.assertEqual(s.marks(), {})

    def test_only_the_part_in_the_world(self):
        for given, wanted in (dict(x=-3, y=25, w=5, h=3), {'A', 'B'}), (dict(x=1, y=27, w=-HUGE, h=-3), {'A', 'B'}), (dict(x=HUGE, y=25, w=-2 * HUGE, h=6), {'A', 'B', 'C'}):
            with self.subTest(given):
                s = self.open(steps=[lump('A', 0, 25), lump('B', 1, 27), lump('C', 9, 27)])
                self.assertEqual(s.sweep(**given), done(len(wanted)))
                self.assertEqual(set(s.marks()), wanted)

    def test_a_pile(self):
        """Several items on one tile are marked and counted one by one, also of the same kind."""
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 5, 27, 'Sand'), lump('Other Ore', 5, 27), lump('Beside', 6, 27)])
        there = s.at(5, 27)
        self.assertEqual(len(set(there.values())), 3)
        self.assertEqual(s.sweep(there['Sand']), done(1), 'one of them alone')
        self.assertEqual(set(s.marks()), {'Sand'})
        self.assertEqual(s.sweep(x=5, y=27), done(2, 1))
        self.assertEqual(set(s.marks()), {'Ore', 'Sand', 'Other Ore'})
        self.assertEqual(len({n for n, _ in s.marks().values()}), 3)
        self.assertEqual(s.at(5, 27), there, 'the items keep their IDs')

    # ---- what can be swept

    def test_what_the_player_cannot_sweep(self):
        steps = [lump('Ore', 5, 27), *(lump(n, 6, 27) for n in ('Rover', 'Body', 'Falling', 'Refused')), 'rigid=Rover', 'minion=Body', 'unlisted=Falling', 'refuses=Refused']
        s = self.open(steps=steps)
        self.assertEqual(s.sweep(x=5, y=27, w=2), done(1), 'left out without a word')
        self.assertEqual(set(s.marks()), {'Ore'})
        ids = s.at(6, 27)
        self.assertEqual(len(ids), 4)
        self.assertEqual(s.sweep(*ids.values()), done(errors=dict.fromkeys(ids.values(), FIXED)))
        self.assertEqual(set(s.marks()), {'Ore'})

    def test_no_critters_and_duplicants(self):
        s = self.open(steps=[lump('Ore', 22, 22)])
        self.assertEqual(s.sweep(x=22, y=22), done(1), 'the Stone Hatch is there too')
        hatch, = s.cells((22, 22), filters=['critters'])['critters']
        self.assertEqual(s.sweep(hatch['id']), done(errors={hatch['id']: GONE}), 'no loose item')

    def test_buried_and_stored(self):
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 6, 27)])
        ids = {**s.at(5, 27), **s.at(6, 27)}
        s.then('buried=Ore', 'store=Sand')
        self.assertEqual(s.sweep(x=0, y=25, w=15, h=6), done())
        self.assertEqual(s.sweep(*ids.values()), done(errors=dict.fromkeys(ids.values(), GONE)), 'nobody sees them')

    def test_without_a_priority_of_its_own(self):
        """The tool asks whether an item has one. The ores of the colony have none here."""
        s = self.open()
        self.assertEqual(s.sweep(x=4, y=48, w=2, priority=9), done(2))
        self.assertEqual({(r['target'], r['priority']) for r in s.list(actions=['sweep']) if r['y'] == 48}, {('Ore Four', None), ('Ore Five', None)})

    # ---- IDs

    def test_mixed_ids(self):
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 6, 27), 'mark=sweep,Sand'])
        ore, sand = s.at(5, 27)['Ore'], s.at(6, 27)['Sand']
        order = s.marks()['Sand'][0]
        self.assertEqual(s.sweep(ore, 9999, sand, ore, order, -1, HUGE, 9999, priority=8), done(1, 1, errors={9999: GONE, order: GONE, -1: GONE, HUGE: GONE}), 'each once, and an order is no item')
        self.assertEqual(s.levels(), dict(Ore=8, Sand=8))
        self.assertEqual(s.sweep(9999), done(errors={9999: GONE}))
        self.assertEqual(s.sweep(ore, sand), done(0, 2))

    def test_an_item_that_is_gone(self):
        s = self.open(steps=[lump('Ore', 5, 27)])
        ore = s.at(5, 27)['Ore']
        s.then('swap=Ore,New Ore')
        self.assertEqual(s.sweep(ore), done(errors={ore: GONE}), 'also if a new one has its number')

    # ---- priority

    def test_priorities(self):
        for given, wanted in ({}, 5), (dict(priority=5), 5), (dict(priority=1), 1), (dict(priority=9), 9), (dict(priority='!'), '!'):
            s = self.open(steps=[lump('Ore', 5, 27)])
            self.assertEqual(s.sweep(x=5, y=27, **given), done(1))
            self.assertEqual(s.levels(), dict(Ore=wanted), 'not the 8 from before')

    def test_marked_items_get_the_priority(self):
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 6, 27)])
        self.assertEqual(s.sweep(x=5, y=27, priority=9), done(1))
        first = s.marks()['Ore']
        self.assertEqual(first[1], 9)
        self.assertEqual(s.sweep(x=5, y=27, w=2, priority='!'), done(1, 1))
        self.assertEqual(s.levels(), dict(Ore='!', Sand='!'))
        self.assertEqual(s.sweep(x=5, y=27), done(0, 1), 'a new priority is only in already_marked')
        self.assertEqual(s.levels(), dict(Ore=5, Sand='!'), 'without one it is 5 again')
        self.assertEqual(s.sweep(s.at(6, 27)['Sand']), done(0, 1))
        self.assertEqual(s.levels(), dict(Ore=5, Sand=5))
        self.assertEqual(s.marks()['Ore'][0], first[0], 'the same order')

    # ---- identity and cancel

    def test_orders(self):
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 5, 27, 'Sand'), lump('Clay', 6, 27)])
        items = {**s.at(5, 27), **s.at(6, 27)}
        state = s.server.state()
        self.assertEqual(s.sweep(x=5, y=27, w=2, priority=7), done(3))
        self.assertEqual(s.server.state(), state, 'no ID before somebody reads it')
        first = {name: n for name, (n, _) in s.marks().items()}
        self.assertEqual(len({*first.values(), *items.values()}), 6, 'orders and items have IDs of their own')
        got, = s.ids(first['Ore'])['orders']
        self.assertEqual((got['action'], got['target'], got['priority']), ('sweep', 'Ore', 7))
        self.assertEqual(s.cancel(first['Ore']), dict(cancelled=1, actions=dict(sweep=1)))
        self.assertEqual(set(s.marks()), {'Sand', 'Clay'}, 'the rest of the pile stays')
        self.assertTrue(s.gone(first['Ore']))
        self.assertEqual(s.cancel(x=5, y=27, w=2, actions=['sweep']), dict(cancelled=2, actions=dict(sweep=2)))
        self.assertEqual(s.sweep(x=5, y=27, w=2), done(3))
        again = {name: n for name, (n, _) in s.marks().items()}
        self.assertFalse({*again.values()} & {*first.values(), *items.values()}, 'new orders')
        self.assertEqual({**s.at(5, 27), **s.at(6, 27)}, items, 'the same items')
        self.assertEqual(s.levels(), dict.fromkeys(items, 5))

    # ---- the fog and the worlds

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [lump('Ore', 35, 27), lump('Sand', 36, 27), 'mark=sweep,Sand']:
            s = self.open(steps=steps)
            before = s.all()
            got.append([before, s.sweep(x=31, y=25, w=32, h=6, priority=9), s.sweep(x=0, y=25, w=64, h=6, priority=9), s.saved()['last']])
            self.assertEqual(got[-1][1:3], [done(), done()])
        self.assertEqual(*got)
        s.then('reveal=30,0,30,60')
        self.assertEqual(s.levels(), dict(Sand=8), 'nothing was marked there, and nothing got the priority')

    def test_an_item_that_is_hidden_again(self):
        s = self.open(steps=[lump('Ore', 5, 27)])
        ore = s.at(5, 27)['Ore']
        s.then('fog=5,27,1,1')
        self.assertEqual(s.sweep(ore), done(errors={ore: GONE}))
        self.assertEqual(s.sweep(x=5, y=27), done())
        s.then('reveal=5,27,1,1')
        self.assertEqual(s.marks(), {})

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,40', 'discover=5@9', lump('Ore', 5, 27), lump('Far', 110, 15), lump('Farther', 111, 15)])
        away, = s.ask('inspect_cell', cells=[[110, 15]], world=2, filters=['debris'])['debris']
        before = {k: v for k, v in s.saved().items() if k not in ('ids', 'last')}
        self.assertEqual(s.sweep(x=0, y=27, w=200, h=-1), done(1), 'only the world of the map')
        self.assertEqual(s.sweep(away['id'], s.at(5, 27)['Ore'], priority=8), done(1, 1), 'IDs lead to every world')
        self.assertEqual(s.sweep(x=111, y=15, world=2), done(1))
        self.assertEqual({(r['target'], r['priority']) for r in s.list(world=2) if r['action'] == 'sweep' and r['y'] == 15}, {('Far', 8), ('Farther', 5)})
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, before, 'the world and the view of the map stay')
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('sweep', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        steps = [lump(f'{x} {y}', x, y) for x in range(15) for y in range(25, 31)]
        quick, slow = self.open(steps=steps), self.open(steps=[*steps, 'slow=0.01'])
        self.assertEqual(quick.sweep(x=0, y=25, w=15, h=6), done(90))
        self.assertLess(quick.frames(), 3)
        self.assertEqual(slow.sweep(x=0, y=25, w=15, h=6), done(90))
        self.assertGreater(slow.frames(), 10)

    def test_faults(self):
        s = self.open(steps=[lump('Ore', 5, 27), 'blocked=not paused'])
        self.assertEqual(s.call('sweep', dict(x=5, y=27)), (True, FAILED))
        self.assertFalse(s.fault['began'])
        self.assertEqual(s.marks(), {})
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 6, 27), 'jams=1'])
        self.assertEqual(s.call('sweep', dict(x=5, y=27, w=2)), (True, FAILED))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=[lump('Ore', 5, 27)])
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1), dict(y=1), dict(w=2, h=2), dict(priority=5), dict(world=1), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, h=None),
                      dict(x=1, y=1, world='1'), dict(x=1, y=1, materials=['Copper Ore']), dict(x=1, y=1, filters=['debris']), dict(ids=[1], materials=['Copper Ore']),
                      dict(x=1, y=1, priority=0), dict(x=1, y=1, priority=10), dict(x=1, y=1, priority='5'), dict(x=1, y=1, priority=True), dict(x=1, y=1, priority=None),
                      dict(ids=[]), dict(ids=5), dict(ids=None), dict(ids=['5']), dict(ids=[1.0]), dict(ids=[True]), dict(ids=[1], priority=0), dict(ids=[1], priority='high'), dict(ids=[1], x=5, y=5), dict(ids=[1], w=1),
                      dict(ids=[1], world=1), dict(ids=[], x=5, y=5), dict(id=1), [], 'x'):
            bad, body = s.call('sweep', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        thing = re.search(r'const string Thing="(.*?)";', source)[1]

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"sweep\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+Thing\+@?"', lambda m: thing, text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        area, ids = form('sweep_area'), form('sweep_ids')
        for given in dict(x=0, y=0), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, priority='!'), dict(x=5, y=5, w=0, world=9999):
            self.assertRegex(sweep.call(sweep.settle(given), 1, {}), rf'\A{area}\Z')
        self.assertRegex(sweep.call(sweep.settle(dict(ids=[3, 1, 2, 9], priority=9)), 1, {'o123': 1, 'o-5g2:s77': 2, 'o9': 3}), rf'\A{ids}\Z')
        for line in 'sweep_area|1|1|1|1|1|', 'sweep_area|1|1|1|1|1', 'sweep_area|0|1|1|1|1|5', 'sweep_area|1|1|1|1|1|0', 'sweep_area|1|1|1|1|1|-|5', 'sweep_ids||5', 'sweep_ids|o1', 'sweep_ids|o1;|5', 'sweep_ids|o1|10':
            self.assertNotRegex(line, rf'\A({area}|{ids})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2]), dict(o1=1, o2=2)
        good = dict(marked=1, already_marked=0, refused=[['o2', FIXED]], faults=[])
        self.assertEqual(sweep.render(wanted, good, known), done(1, errors=dict(fields=['id', 'reason'], rows=[[2, FIXED]])))
        for change in dict(marked=2), dict(marked=-1), dict(refused=[]), dict(refused=[['o2', 'why']]), dict(already_marked=None):
            with self.assertRaises(ValueError):
                sweep.render(wanted, dict(good, **change), known)
        with self.assertRaises(ValueError):
            sweep.render(dict(area=[]), good, known)
        self.assertEqual(sweep.render(dict(area=[]), dict(good, refused=[], faults=['Ore: Exception']), {}), dict(done(1), incomplete=True))

    def test_in_a_script(self):
        s = self.open(steps=[lump('Ore', 5, 27), lump('Sand', 6, 27)])
        s.list()
        ok, text = s.server.inner('sweep', dict(x=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='Give x and y for a rectangle, or ids.')))
        bad, body = s.call('run_script', dict(code='''
first = sweep(x=5, y=27, w=2, priority=6)
again = sweep(x=5, y=27, w=2)
rows = [r for r in get_orders(actions=["sweep"], priorities=[5])["orders"]["rows"] if r[4] == 27]
stale = sweep(ids=[99999])
none = sweep(x=9, y=27)
gone = cancel(ids=[r[0] for r in rows])
raise ValueError([first["marked"], again["already_marked"], len(rows), stale["errors"]["rows"], none["marked"], gone["cancelled"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[2, 2, 2, [[99999, 'object_unavailable']], 0, 2]", dict(sweep=2, cancel=1)), 'the second gave them another priority')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'sweep']
        self.assertEqual(tool, sweep.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'ids', 'priority'}, False))
        self.assertEqual(tool['inputSchema']['properties']['priority'], dig.PRIORITY)
        for word in [*sweep.REASONS, *sweep.COUNTS, 'errors', 'incomplete', 'cancel', 'get_orders']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('sweep', new['tools'])
        self.assertLessEqual({'sweep_area', 'sweep_ids'}, set(new['calls']))
        self.assertIn('sweep', new['bridge'].split('+'))
        self.assertEqual(('sweep' in old['tools'], 'sweep_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('sweep', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_sweep_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'sweep', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['sweep'] * 6 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:7]]
        self.assertEqual(said[:4], [done(1), done(0, 1), done(errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])), dict(error='World unavailable')])
        self.assertTrue('either' in said[4]['error'] and 'materials' in said[5]['error'], said[4:6])
        self.assertEqual(said[6], [done(1), done(0, 1)])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('sweep_area|1|100|-1|103|210|!', log)


if __name__ == '__main__':
    unittest.main()
