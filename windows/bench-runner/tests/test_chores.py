"""get_chore_priorities and set_chore_priority offline: the real server on game/ChoreReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in duplicants (stub/Chores.cs) keep their levels as traced in the installed game. That the rows, columns and levels are those of the Priorities screen, and that a
click there calls the same method, is checked by game/contract.ps1. The real screen needs a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_inspect import Things
from test_orders import Orders
from test_reader import build

import chores           # noqa: E402  from agent/, which test_run added
import config           # noqa: E402
import server           # noqa: E402
from map_boards import Ids, Refused     # noqa: E402

NAMES = ['Attacking', 'Life Support', 'Toggling', 'Doctoring', 'Tidying', 'Cooking', 'Decorating', 'Researching', 'Operating', 'Farming', 'Ranching', 'Building', 'Digging', 'Supplying', 'Storing']
GONE, NOBODY, INSIDE, UNABLE = chores.REASONS
FAILED = dict(error='The priorities are unavailable. It is unknown whether something was changed.')
HUGE = 10 ** 30


class Crew(Things):
    """Ada (12) and Ben (17), who have level 3 for everything. 3 is a building."""

    def __init__(self, run, *steps):
        super().__init__(run, steps=['person=Ben,12,34', 'crew=on', *steps])
        self.server.save(dict(self.server.state(), ids={self.keys[name]: n for name, n in dict(Ada=12, Ben=17, Refinery=3).items()}, last=17))

    def answer(self, line):
        if not re.match('[gs]et_chore_priorit', line):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            return 'Error'
        file = f'chores.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def get(self, *ids):
        """The levels by ID and category. The errors are in self.errors."""
        bad, body = self.call('get_chore_priorities', dict(ids=list(ids)) if ids else {})
        assert not bad and list(body) in (['priorities'], ['priorities', 'errors']) and body['priorities']['fields'] == ['id', 'name', *NAMES], body
        self.names = {row[0]: row[1] for row in body['priorities']['rows']}
        self.errors = body.get('errors', {}).get('rows', [])
        assert 'errors' not in body or body['errors']['fields'] == ['id', 'reason'] and self.errors, body
        return {row[0]: dict(zip(NAMES, row[2:], strict=True)) for row in body['priorities']['rows']}

    def set(self, *ids, **levels):
        """(changed, unchanged, errors). Life_Support stands for Life Support."""
        bad, body = self.call('set_chore_priority', dict(ids=list(ids), priorities={k.replace('_', ' '): v for k, v in levels.items()}))
        assert not bad and list(body) in (['changed', 'unchanged'], ['changed', 'unchanged', 'errors']), body
        assert 'errors' not in body or body['errors']['fields'] == ['id', 'category', 'reason'] and body['errors']['rows'], body
        return body['changed'], body['unchanged'], body.get('errors', {}).get('rows', [])

    def did(self):
        got = super().did()
        self.steps.pop()
        return got


class CrewWithOrders(Crew, Orders):
    def __init__(self, run, *steps):
        Crew.__init__(self, run, *steps)


def levels(**other):
    return dict(dict.fromkeys(NAMES, 3), **{k.replace('_', ' '): v for k, v in other.items()})


class ChoresTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps):
        s = Crew(self.run_reader, *steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- get_chore_priorities

    def test_everybody(self):
        s = self.open('level=Ada,Dig,5', 'level=Ada,Cook,0', 'trait=Ben,Yokel,Cook', 'level=Ben,LifeSupport,1')
        self.assertEqual(s.get(), {12: levels(Digging=5, Cooking=0), 17: levels(Cooking=None, Life_Support=1)}, '0 is a choice, null a trait')
        self.assertEqual(s.names, {12: 'Ada', 17: 'Ben'})
        self.assertEqual((s.errors, s.did()), ([], []), 'reading changes nothing')

    def test_the_columns(self):
        """Those of the screen in its order, and not the one that it does not show"""
        bad, body = self.open().call('get_chore_priorities', {})
        self.assertEqual((bad, body['priorities']['fields']), (False, ['id', 'name', *NAMES]))
        self.assertNotIn('Relaxing', json.dumps(body))

    def test_new_ids(self):
        s = self.open('person=Cleo,13,34', 'crew=on')
        before = {k: v for k, v in s.saved().items() if k not in ('ids', 'last')}
        self.assertEqual(list(s.get()), [12, 17, 18], 'the shared IDs, and the next one')
        self.assertEqual(s.names[18], 'Cleo')
        self.assertEqual(s.dupe(18)['duplicants'][0]['name'], 'Cleo', 'the same ID everywhere')
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, before, 'the world and the view stay')

    def test_wherever_they_are(self):
        """The screen shows the whole colony, also somebody in the fog. Nothing else there can be told from what does not exist."""
        s = self.open('person=Zoe,40,20', 'crew=on')
        self.assertEqual((s.get(), s.names[18]), ({12: levels(), 17: levels(), 18: levels()}, 'Zoe'))
        self.assertEqual(s.set(18, Digging=5), (1, 0, []))
        self.assertEqual(s.get(18), {18: levels(Digging=5)})

    def test_some(self):
        s = self.open('dead=Ben')
        self.assertEqual(s.get(12), {12: levels()})
        self.assertEqual(s.get(17, 9999, 12, 3, 12, 9999, -1, HUGE), {12: levels()})
        self.assertEqual(s.errors, [[17, GONE], [9999, GONE], [3, NOBODY], [-1, GONE], [HUGE, GONE]], 'each once, and the dead have no row')
        self.assertEqual((s.get(9999), s.errors), ({}, [[9999, GONE]]))
        self.assertEqual(s.saved()['last'], 17)

    def test_somebody_in_a_capsule(self):
        """The screen shows the row and takes no change."""
        s = self.open('capsule=Cleo,Cook')
        got = s.get()
        self.assertEqual((list(got), s.names[18]), ([12, 17, 18], 'Cleo'))
        self.assertEqual(got[18], dict(dict.fromkeys(NAMES, 0), Digging=4, Cooking=None))
        self.assertEqual(s.get(18), {18: got[18]})
        self.assertEqual(s.set(18, 12, Digging=5, Cooking=1), (2, 0, [[18, None, INSIDE]]))
        self.assertEqual(s.get(), {12: levels(Digging=5, Cooking=1), 17: levels(), 18: got[18]})

    # ---- set_chore_priority

    def test_every_level(self):
        for level in range(6):
            s = self.open()
            self.assertEqual(s.set(12, Digging=level), (0, 1, []) if level == 3 else (1, 0, []))
            self.assertEqual(s.get(), {12: levels(Digging=level), 17: levels()}, 'nothing else changes')
            self.assertEqual(s.did(), [] if level == 3 else [f'level Ada Dig {level}'])

    def test_several(self):
        s = self.open('level=Ben,Dig,5')
        self.assertEqual(s.set(12, 17, 12, Digging=5, Building=4, Cooking=0), (5, 1, []), 'the example of the design, and nobody twice')
        self.assertEqual(s.get(), dict.fromkeys([12, 17], levels(Digging=5, Building=4, Cooking=0)))
        self.assertEqual(s.set(17, 12, Digging=5, Building=4, Cooking=0), (0, 6, []))
        self.assertEqual(s.set(12, 17, Cooking=3), (2, 0, []), 'what was not allowed can be allowed again')
        self.assertEqual(s.get()[12], levels(Digging=5, Building=4))

    def test_round_trip(self):
        """What the reader says can be given back."""
        s = self.open('level=Ada,Dig,5', 'level=Ada,Art,0', 'level=Ada,Storage,1', 'trait=Ada,Yokel,Cook')
        ada = s.get(12)[12]
        self.assertEqual(s.call('set_chore_priority', dict(ids=[17], priorities={k: v for k, v in ada.items() if v is not None})), (False, dict(changed=3, unchanged=11)))
        self.assertEqual(s.get(17)[17], dict(ada, Cooking=3))

    def test_incapable(self):
        """A trait is never overridden, also not by a level that the game keeps behind it."""
        s = self.open('trait=Ben,Yokel,Cook', 'level=Ben,Cook,5')
        for level, changed, same in (0, 3, 0), (3, 1, 2), (5, 1, 2):
            self.assertEqual(s.set(12, 17, Cooking=level, Digging=2), (changed, same, [[17, 'Cooking', UNABLE]]))
        self.assertEqual(s.get(), {12: levels(Cooking=5, Digging=2), 17: levels(Cooking=None, Digging=2)})
        self.assertFalse([d for d in s.did() if d.startswith('level Ben Cook')])

    def test_partial_failure(self):
        s = self.open('trait=Ben,Yokel,Cook', 'trait=Ben,Weak,Dig', 'level=Ada,Dig,5')
        self.assertEqual(s.set(9999, 17, 3, 12, cooking=1, digging=5, Building=4), (3, 1, [[9999, None, GONE], [17, 'Cooking', UNABLE], [17, 'Digging', UNABLE], [3, None, NOBODY]]))
        self.assertEqual(s.get(), {12: levels(Cooking=1, Digging=5, Building=4), 17: levels(Cooking=None, Digging=None, Building=4)})
        self.assertEqual(s.set(9999, Digging=1), (0, 0, [[9999, None, GONE]]))
        s.then('dead=Ben')
        self.assertEqual(s.set(17, Building=1), (0, 0, [[17, None, GONE]]))

    def test_names(self):
        """Case and spaces make no difference, as everywhere. An unknown name changes nothing."""
        s = self.open()
        self.assertEqual(s.set(12, **{'lifesupport': 1, ' DIG ging': 2}), (2, 0, []))
        self.assertEqual(s.get()[12], levels(Life_Support=1, Digging=2))
        for name in 'Dig', 'LifeSupport!', 'Relaxing', 'Rocketry', 'Größe "|" =,€':
            bad, body = s.call('set_chore_priority', dict(ids=[12], priorities={'Building': 5, name: 5}))
            self.assertTrue(bad)
            self.assertEqual(body, dict(error=f'There is no category {name!r}. The categories are {", ".join(NAMES)}.'))
            self.assertTrue(s.call('set_chore_priority', dict(ids=[9999], priorities={name: 5}))[0], 'also if nobody would get it')
        self.assertEqual(s.get()[12], levels(Life_Support=1, Digging=2))

    def test_orders_are_something_else(self):
        """The priorities of the orders stay, and an order is nobody."""
        s = CrewWithOrders(self.run_reader, 'works', 'orders')
        self.addCleanup(s.room.cleanup)
        before = s.list()
        self.assertTrue(before)
        self.assertEqual(s.set(12, 17, Digging=1, Building=5, Tidying=0), (6, 0, []))
        self.assertEqual(s.list(), before)
        order = next(r['id'] for r in before if r['action'] == 'dig')
        self.assertEqual(s.set(order, Digging=1), (0, 0, [[order, None, NOBODY]]))
        self.assertEqual((s.get(order), s.errors), ({}, [[order, NOBODY]]))

    def test_faults(self):
        for step in 'jams=1', 'deaf=on':
            s = self.open(step)
            self.assertEqual(s.call('set_chore_priority', dict(ids=[12, 17], priorities=dict(Digging=1))), (True, FAILED))

    # ---- the tools

    def test_invalid_requests(self):
        s = self.open()
        good = dict(ids=[12], priorities=dict(Digging=5))
        for given in ({}, dict(ids=[12]), dict(priorities=dict(Digging=5)), dict(good, ids=[]), dict(good, ids=12), dict(good, ids=None), dict(good, ids=['12']), dict(good, ids=[12, True]), dict(good, ids=[12.0]),
                      dict(good, priorities={}), dict(good, priorities=5), dict(good, priorities=None), dict(good, priorities=[['Digging', 5]]), dict(good, priority=5), dict(good, world=1), [], 'x',
                      *(dict(good, priorities=dict(Building=5, Digging=n)) for n in (-1, 6, '5', 5.0, True, None, '!', HUGE)),
                      dict(good, priorities=dict(Digging=5, digging=5)), dict(good, priorities={'Life Support': 1, 'LifeSupport': 2}), dict(good, priorities={'': 5}), dict(good, priorities={'x' * 201: 5})):
            bad, body = s.call('set_chore_priority', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        for given in dict(ids=[]), dict(ids=None), dict(ids=12), dict(ids=['Ada']), dict(ids=[True]), dict(world=1), [], 'x':
            bad, body = s.call('get_chore_priorities', given)
            self.assertEqual((bad, set(body)), (True, {'error'}), given)
        self.assertEqual(s.asked, [], 'the game is not asked')

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        thing = re.search(r'const string Thing="(.*?)";', source)[1]

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"chores\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+Thing\+@?"', lambda m: thing, text)[2:-1].removesuffix(r'\z') + r'\Z'
        reads, writes = form('get_chore_priorities'), form('set_chore_priority')
        known = {'o123': 1, 'o-5g2': 2, 'o7:s3': 3}
        for given in {}, dict(ids=[1, 2, 3]), dict(ids=[9]):
            self.assertRegex(chores.call('get_chore_priorities', chores.settle('get_chore_priorities', given), known), reads)
        for given in dict(ids=[1, 2, 3], priorities={n: i % 6 for i, n in enumerate(NAMES)}), dict(ids=[9], priorities={'Größe "|" =,€\ud800' + 'x' * 180: 0}):
            self.assertRegex(chores.call('set_chore_priority', chores.settle('set_chore_priority', given), known), writes)
        for line in 'get_chore_priorities|', 'get_chore_priorities|all,o1', 'get_chore_priorities|o1,':
            self.assertNotRegex(line, reads)
        for line in 'set_chore_priority|all|RGln=5', 'set_chore_priority|o1|RGln=6', 'set_chore_priority|o1|RGln', 'set_chore_priority|o1|=5', 'set_chore_priority|o1|', 'set_chore_priority||RGln=5', 'set_chore_priority|o1|RGln=5,':
            self.assertNotRegex(line, writes)

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2], priorities=[('A', 1), ('B', 2)]), dict(o1=1, o2=2, o3=3)
        good = dict(changed=1, unchanged=1, errors=[['o2', None, NOBODY]])
        self.assertEqual(chores.answer(wanted, good, known)['errors']['rows'], [[2, None, NOBODY]])
        for change in dict(changed=2), dict(changed=-1), dict(unchanged=None), dict(errors=[]), dict(errors=[['o2', 'A', UNABLE]]), dict(errors=[['o2', None, 'why']]), dict(errors=[['o3', None, NOBODY]]):
            with self.assertRaises(ValueError) as caught:
                chores.answer(wanted, dict(good, **change), known)
            self.assertNotIsInstance(caught.exception, Refused)
        good = dict(categories=['A', 'B'], rows=[dict(key='o1', name='Ada', levels=[1, None])], errors=[['o2', NOBODY]])
        chores.render(wanted, good, Ids(known, 3))
        for change in dict(categories=['A']), dict(categories=['A', 'a']), dict(rows=[]), dict(errors=[]), dict(rows=[dict(key='o1', name='Ada', levels=[1, 6])]):
            with self.assertRaises(ValueError):
                chores.render(wanted, dict(good, **change), Ids(known, 3))

    def test_in_a_script(self):
        s = self.open('trait=Ben,Yokel,Cook')
        bad, body = s.call('run_script', dict(code='''
table = get_chore_priorities()["priorities"]
dig = table["fields"].index("Digging")
who = [row[0] for row in table["rows"]]
done = set_chore_priority(ids=who, priorities={"Digging": 5, "Cooking": 0})
again = set_chore_priority(ids=who, priorities={"Digging": 5})
now = [row[dig] for row in get_chore_priorities(ids=who)["priorities"]["rows"]]
try:
    set_chore_priority(ids=who, priorities={"Digging": 6})
except ToolError as error:
    raise ValueError([done["changed"], done["errors"]["rows"], again["unchanged"], now, "0 to 5" in error.error["error"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[3, [[17, 'Cooking', 'incapable']], 2, [5, 5], True]", dict(set_chore_priority=1)), 'the second changed nothing')

    def test_tool_descriptions(self):
        get, change = (t for t in self.open().server.session.tools if 'chore' in t['name'])
        self.assertEqual([get, change], chores.TOOLS)
        self.assertEqual((set(get['inputSchema']['properties']), 'required' in get['inputSchema']), ({'ids'}, False))
        self.assertEqual((set(change['inputSchema']['properties']), change['inputSchema']['required']), ({'ids', 'priorities'}, ['ids', 'priorities']))
        for word in chores.REASONS:
            self.assertIn(word, change['description'])
        for t in get, change:
            self.assertIn('0 not allowed', t['description'])
            self.assertIn('priorities of', t['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        both = {'get_chore_priorities', 'set_chore_priority'}
        self.assertTrue(both <= set(new['tools']) and both <= set(new['calls']) and 'chores' in new['bridge'].split('+'))
        self.assertFalse(both & {*old['tools'], *old['calls'], *(t['name'] for t in server.TOOLS)})
        self.assertEqual(old['bridge'], 'run-calls/1')


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_chores_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'chores', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['get_chore_priorities', 'get_map', 'set_chore_priority', 'set_chore_priority', 'set_chore_priority', 'get_chore_priorities', 'run_script', 'wait', 'get_sandstone', 'submit'])
        first, _, done, unknown, wrong, some, script = (json.loads(c['result'][0]) for c in out['toolCalls'][:7])
        self.assertEqual(first, dict(priorities=dict(fields=['id', 'name', 'Größe', 'Cooking'], rows=[[1, 'Größe "|" €', 3, 3]])))
        self.assertEqual(done, dict(changed=2, unchanged=0, errors=dict(fields=['id', 'category', 'reason'], rows=[[2, None, NOBODY], [9999, None, GONE]])))
        self.assertEqual(unknown, dict(error="There is no category 'Magic'. The categories are Größe, Cooking."))
        self.assertIn('0 to 5', wrong['error'])
        self.assertEqual(some, dict(priorities=dict(first['priorities'], rows=[[1, 'Größe "|" €', 0, 5]]), errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])))
        self.assertEqual(script, [dict(changed=1, unchanged=0), [[1, 'Größe "|" €', 0, 2]], unknown])


if __name__ == '__main__':
    unittest.main()
