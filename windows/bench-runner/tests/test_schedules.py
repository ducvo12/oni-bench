"""get_schedules and set_schedule offline: the real server on game/ScheduleReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in schedules (stub/Schedules.cs) behave as traced in the installed game, with a screen that keeps old rows until it is built again. That the rows, buttons and
rules are those of the Schedule screen is checked by game/contract.ps1. The real screen needs a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_inspect import Things
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import schedules        # noqa: E402
import server           # noqa: E402
from map_boards import Ids, Refused     # noqa: E402

GONE, NOBODY = schedules.REASONS
FAILED = dict(error='The schedules are unavailable. It is unknown whether something was changed.')
HUGE = 10 ** 30
STANDARD = 'B' + 'W' * 18 + 'DDSSS'
NIGHT = 'SSSSSS' + 'W' * 15 + 'DDB'
LEGEND = dict(B='Bathtime', W='Work', D='Downtime', S='Bedtime')


class Shifts(Things):
    """Ada (12) and Ben (17) in Default, and nobody in Night Shift. 3 is a building."""

    def __init__(self, run, *steps):
        super().__init__(run, steps=['person=Ben,12,34', *steps, 'planned=Default'])
        self.server.save(dict(self.server.state(), ids={self.keys[name]: n for name, n in dict(Ada=12, Ben=17, Refinery=3).items()}, last=17))

    def answer(self, line):
        if not re.match('get_schedules|set_schedule', line):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen['fault']
            return 'Error'
        file = f'schedules.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def get(self):
        """The schedules as lists by ID, without the ID. The rest is in self.body."""
        bad, body = self.call('get_schedules', {})
        assert not bad and list(body) == ['current_block', 'legend', 'schedules'] and body['legend'] == LEGEND and body['schedules']['fields'] == schedules.FIELDS, body
        self.body = body
        return {row[0]: row[1:] for row in body['schedules']['rows']}

    def set(self, action, id=None, **given):
        bad, body = self.call('set_schedule', dict(given, action=action, **({} if id is None else dict(schedule_id=id))))
        assert not bad, body
        return body

    def no(self, action, id=None, **given):
        bad, body = self.call('set_schedule', dict(given, action=action, **({} if id is None else dict(schedule_id=id))))
        assert bad, body
        return body

    def did(self):
        got = super().did()
        self.steps.pop()
        return got


class SchedulesTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps):
        s = Shifts(self.run_reader, *steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- get_schedules

    def test_everything_on_the_screen(self):
        s = self.open()
        before = {k: v for k, v in s.saved().items() if k not in ('ids', 'last')}
        self.assertEqual(s.get(), {18: ['Default', STANDARD, 0, True, [12, 17]], 19: ['Night Shift', NIGHT, 0, False, []]}, 'in the order of the screen, with the next IDs')
        self.assertEqual(s.body['current_block'], 5)
        self.assertEqual(list(s.body['legend']), list('BWDS'))
        self.assertEqual(s.get(), {18: ['Default', STANDARD, 0, True, [12, 17]], 19: ['Night Shift', NIGHT, 0, False, []]}, 'and the same IDs again')
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, before, 'the world and the view stay')
        self.assertEqual(s.did(), [], 'reading changes nothing')

    def test_the_first_and_the_last_block(self):
        for hour, now in (0, 'BS'), (5, 'WS'), (6, 'WW'), (23, 'SB'):
            s = self.open(f'hour={hour}')
            got = s.get()
            self.assertEqual((s.body['current_block'], ''.join(r[1][r[2] * 24 + hour] for r in got.values())), (hour, now))
            self.assertEqual([r['current_block'] for r in s.step('0:schedules')['schedules']], [LEGEND[c] for c in now], 'the same as in get_status')

    def test_several_rows(self):
        """Each schedule is at its own row"""
        s = self.open(f'shifts=Long,{"W" * 24}{"S" * 24}{"D" * 24},1,0')
        self.assertEqual(s.get()[20], ['Long', 'W' * 24 + 'S' * 24 + 'D' * 24, 1, False, []])
        self.assertEqual(s.step('0:schedules')['schedules'][2], dict(name='Long', current_block='Bedtime'))

    def test_who_follows(self):
        """Everybody whom the screen shows, wherever they are, and nobody whom it does not"""
        s = self.open('person=Zoe,40,20', 'capsule=Cleo')
        self.assertEqual(s.get()[18][4], [12, 17, 20, 21], 'schedules get their IDs first. One is in the fog, one in a capsule')
        self.assertEqual(s.set('assign', 19, dupe_ids=[20, 21, 12]), dict(changed=3, unchanged=0), 'and all of them can be moved')
        self.assertEqual((s.get()[18][4], s.get()[19][4]), ([17], [20, 21, 12]))
        s.then('gone=Zoe')
        self.assertEqual(s.get()[19][4], [21, 12])

    # ---- create

    def test_create(self):
        s = self.open()
        s.get()
        self.assertEqual(s.set('create', name='Night Shift', blocks='SSSWWWWWWWWWWWWWWWWDDDBW'), dict(schedule_id=20), 'the example of the design, with a name that is there already')
        self.assertEqual(s.get()[20], ['Night Shift', 'SSSWWWWWWWWWWWWWWWWDDDBW', 0, False, []])
        self.assertEqual(s.set('create'), dict(schedule_id=21))
        self.assertEqual(s.get()[21], ['New Schedule', STANDARD, 0, False, []], 'as after a click on Add New Schedule')
        self.assertEqual(s.set('create', name=' Größe "|" =,€ 😀 ', blocks='W' * 24 + '\n' + 's' * 24, shift_alarms=True), dict(schedule_id=22))
        self.assertEqual(s.get()[22], ['Größe "|" =,€ 😀', 'W' * 24 + 'S' * 24, 0, True, []])
        self.assertEqual((list(s.get()), s.get()[18]), ([18, 19, 20, 21, 22], ['Default', STANDARD, 0, True, [12, 17]]), 'the others stay')

    def test_create_before_anything_was_read(self):
        s = self.open()
        self.assertEqual(s.set('create', name='First'), dict(schedule_id=18))
        self.assertEqual(list(s.get()), [19, 20, 18], 'the order of the screen, not of the IDs')

    # ---- edit

    def test_edit_one_thing(self):
        for given, now in (dict(name='Evening Shift'), ['Evening Shift', STANDARD, 0, True]), (dict(shift_alarms=False), ['Default', STANDARD, 0, False]), (dict(blocks=NIGHT), ['Default', NIGHT, 0, True]):
            s = self.open()
            s.get()
            self.assertEqual(s.set('edit', 18, **given), dict(changed=1, unchanged=0))
            self.assertEqual(s.get(), {18: [*now, [12, 17]], 19: ['Night Shift', NIGHT, 0, False, []]}, 'the ID, the duplicants and everything else stay')
            self.assertEqual(s.set('edit', 18, **given), dict(changed=0, unchanged=1))

    def test_edit_all(self):
        s = self.open()
        s.get()
        self.assertEqual(s.set('edit', 18, name='Default', blocks=' '.join(NIGHT.lower()), shift_alarms=False), dict(changed=2, unchanged=1))
        self.assertEqual(s.get()[18], ['Default', NIGHT, 0, False, [12, 17]])
        painted = [d for d in s.did() if d.startswith('paint')]
        self.assertEqual(len(painted), sum(a != b for a, b in zip(STANDARD, NIGHT)), 'only what is different is painted')
        self.assertEqual(s.set('edit', 19, name='Default'), dict(changed=1, unchanged=0), 'two can have the same name')

    def test_first_and_last_letter(self):
        s = self.open()
        s.get()
        other = 'S' + STANDARD[1:-1] + 'B'
        self.assertEqual(s.set('edit', 18, blocks=other), dict(changed=1, unchanged=0))
        self.assertEqual((s.get()[18][1], [d for d in s.did() if d.startswith('paint')]), (other, ['paint Default 0 Sleep', 'paint Default 23 Hygene']))

    def test_more_and_fewer_rows(self):
        """The stand-in screen fails if it is not built again in between, as the one of the game does."""
        for row, rows, now in (2, 3, 2), (2, 2, 1), (2, 1, 0), (1, 2, 1), (0, 1, 0), (2, 5, 2):
            s = self.open(f'shifts=Long,{"W" * 72},{row},0')
            s.get()
            blocks = 'SB' * 12 * rows
            self.assertEqual(s.set('edit', 20, blocks=blocks), dict(changed=1, unchanged=0))
            self.assertEqual(s.get()[20], ['Long', blocks, now, False, []], (row, rows))
            self.assertEqual(s.set('edit', 20, blocks=blocks[:-1] + 'W', name='x'), dict(changed=2, unchanged=0))

    # ---- assign

    def test_assign(self):
        s = self.open()
        s.get()
        self.assertEqual(s.set('assign', 19, dupe_ids=[17, 17]), dict(changed=1, unchanged=0))
        self.assertEqual({k: v[4] for k, v in s.get().items()}, {18: [12], 19: [17]})
        self.assertEqual(s.set('assign', 19, dupe_ids=[12, 17, 12]), dict(changed=1, unchanged=1))
        self.assertEqual({k: v[4] for k, v in s.get().items()}, {18: [], 19: [17, 12]}, 'nobody is in two')
        self.assertEqual([d for d in s.did()], ['unassign Ben Default', 'assign Ben Night Shift', 'unassign Ada Default', 'assign Ada Night Shift'])
        self.assertEqual(s.dupe(12)['duplicants'][0]['schedule'], 'Night Shift')

    def test_mixed_outcomes(self):
        s = self.open('dead=Ben')
        s.get()
        self.assertEqual(s.set('assign', 19, dupe_ids=[9999, 17, 3, 12, 18, 9999, -1, HUGE]), dict(changed=1, unchanged=0, errors=dict(fields=['id', 'reason'], rows=[
            [9999, GONE], [17, GONE], [3, NOBODY], [18, GONE], [-1, GONE], [HUGE, GONE]])), 'each once, in the order of the request')
        self.assertEqual(s.get()[19][4], [12])
        self.assertEqual(s.set('assign', 18, dupe_ids=[9999]), dict(changed=0, unchanged=0, errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])))

    # ---- delete

    def test_delete_an_empty_one(self):
        s = self.open()
        s.get()
        self.assertEqual(s.set('delete', 19), dict(deleted=True))
        self.assertEqual(s.get(), {18: ['Default', STANDARD, 0, True, [12, 17]]})
        self.assertEqual(s.no('delete', 18), dict(error='last_schedule', message='The game keeps at least one schedule.'))
        self.assertEqual(s.get(), {18: ['Default', STANDARD, 0, True, [12, 17]]})

    def test_delete_one_with_duplicants(self):
        s = self.open(f'shifts=Third,{NIGHT},0,1')
        s.get()
        self.assertEqual(s.set('assign', 20, dupe_ids=[17]), dict(changed=1, unchanged=0))
        self.assertEqual(s.set('delete', 20), dict(deleted=True, moved_to=18, dupe_ids=[17]), 'to the first one')
        self.assertEqual(s.set('delete', 18), dict(deleted=True, moved_to=19, dupe_ids=[12, 17]), 'and if that is deleted, to the next')
        self.assertEqual(s.get(), {19: ['Night Shift', NIGHT, 0, False, [12, 17]]})

    def test_an_id_never_comes_back(self):
        s = self.open()
        s.get()
        s.set('delete', 19)
        self.assertEqual(s.set('create', name='Night Shift', blocks=NIGHT), dict(schedule_id=20))
        for action, given in ('edit', dict(name='x')), ('assign', dict(dupe_ids=[12])), ('delete', {}):
            self.assertEqual(s.no(action, 19, **given), dict(error='object_unavailable'))
        self.assertEqual(s.get(), {18: ['Default', STANDARD, 0, True, [12, 17]], 20: ['Night Shift', NIGHT, 0, False, []]})

    def test_a_new_id_for_whoever_moves(self):
        s = self.open('person=Zoe,14,34')
        self.assertEqual(s.set('create'), dict(schedule_id=18))
        state = s.server.state()
        key = next(k for k, v in state['ids'].items() if v == 18)
        s.server.save(dict(state, ids={**state['ids'], key[:len('o0:schedule:')] + str(int(key.rsplit(':', 1)[1]) + 1): 19}, last=19))
        self.assertEqual(s.set('delete', 19), dict(deleted=True, moved_to=20, dupe_ids=[12, 17, 21]))
        self.assertEqual({k: v[4] for k, v in s.get().items()}, {20: [12, 17, 21], 18: []})

    # ---- the tools

    def test_other_ids(self):
        s = self.open()
        s.get()
        for id, error in (3, 'not_schedule'), (12, 'not_schedule'), (9999, 'object_unavailable'), (-1, 'object_unavailable'), (HUGE, 'object_unavailable'):
            for action, given in ('edit', dict(name='x')), ('assign', dict(dupe_ids=[12])), ('delete', {}):
                self.assertEqual(s.no(action, id, **given), dict(error=error))
        self.assertEqual(s.dupe(18), dict(errors=[dict(id=18, error=GONE)]), 'and a schedule is nothing for the other tools')
        self.assertEqual(s.ask('inspect_id', ids=[18]), dict(errors=[dict(id=18, error=GONE)]))
        self.assertEqual(s.call('get_configure', dict(id=18))[1]['error'], GONE)

    def test_invalid_requests(self):
        s = self.open()
        s.get()
        asked = len(s.asked)
        edit, assign = dict(action='edit', schedule_id=18), dict(action='assign', schedule_id=19, dupe_ids=[12])
        for given in ({}, [], 'x', dict(schedule_id=18), dict(action='rename'), dict(action=None), dict(action=['edit']), edit, dict(action='edit', name='x'), dict(action='delete'), dict(action='assign', schedule_id=19), dict(action='assign', dupe_ids=[12]),
                      dict(action='create', schedule_id=18), dict(action='create', dupe_ids=[12]), dict(action='delete', schedule_id=19, name='x'), dict(assign, name='x'), dict(edit, name='x', dupe_ids=[12]), dict(edit, name='x', world=1),
                      *(dict(edit, name='x', schedule_id=n) for n in ('18', 18.0, True, None, [18])), *(dict(assign, dupe_ids=n) for n in ([], 12, None, ['12'], [12, True], [12.0], 'Ada')),
                      *(dict(edit, blocks=STANDARD, name=n) for n in ('', '  ', None, 5, 'a\nb', '<b>x</b>', 'x' * 65, '\ud800', 'a\x00')), *(dict(edit, name='x', shift_alarms=n) for n in (0, 1, 'true', None)),
                      *(dict(edit, name='x', blocks=b) for b in ('', ' ', STANDARD[1:], STANDARD + 'W', STANDARD * 101, 'X' + STANDARD[1:], '1' * 24, None, 24, list(STANDARD), STANDARD[:-1] + 'ß', STANDARD[:-1] + '|'))):
            bad, body = s.call('set_schedule', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        for given in dict(ids=[18]), dict(world=1), [], 'x':
            self.assertTrue(s.call('get_schedules', given)[0], given)
        self.assertEqual(len(s.asked), asked, 'the game is not asked')
        self.assertEqual(s.call('set_schedule', dict(edit, blocks=STANDARD[1:]))[1], dict(error='blocks has 23 letters. It needs 24, or a multiple of 24 for several rows.'))
        self.assertEqual(s.get()[18], ['Default', STANDARD, 0, True, [12, 17]])

    def test_the_largest(self):
        s = self.open()
        s.get()
        self.assertEqual(s.set('edit', 18, blocks='SB' * 1200, name='€' * 64), dict(changed=2, unchanged=0))
        self.assertEqual(s.get()[18][:2], ['€' * 64, 'SB' * 1200])

    def test_faults(self):
        for step in 'jams=0', 'stubborn=on':
            for given in dict(action='edit', schedule_id=18, blocks=NIGHT), dict(action='assign', schedule_id=19, dupe_ids=[12]), dict(action='delete', schedule_id=19):
                s = self.open(step)
                s.get()
                self.assertEqual(s.call('set_schedule', given), (True, FAILED), (step, given))
        s = self.open()
        s.get()
        self.assertEqual(s.set('edit', 18, name='darn'), dict(changed=1, unchanged=0))
        self.assertEqual(s.get()[18][0], '****', 'the word filter of the title, which needs no error')

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        parts = {name: re.search(rf'const string {name}="(.*?)";', source)[1] for name in ('Thing', 'Plans')}
        text = re.search(r'\{"set_schedule",new\[\]\{"schedules\.",(@".*?")\}\}', source)[1]
        for name, value in parts.items():
            text = re.sub(rf'"\+{name}\+(@?)"', lambda m: value, text)
        form = text[2:-1].replace(r'delete\\|', r'delete\|').removesuffix(r'\z') + r'\Z'
        self.assertIn(r'"schedules.",@"\Aget_schedules\|all\z"', source)
        known = {'o123': 1, 'o-5g2': 2, 'o0:schedule:77': 3}
        for given in (dict(action='create'), dict(action='create', name='€' * 64, blocks='BWDS' * 600, shift_alarms=False), dict(action='edit', schedule_id=3, name='x'), dict(action='edit', schedule_id=3, blocks='BWDS' * 6, shift_alarms=True),
                      dict(action='assign', schedule_id=3, dupe_ids=[1, 2, 9]), dict(action='assign', schedule_id=3, dupe_ids=[9]), dict(action='delete', schedule_id=3)):
            self.assertRegex(schedules.call('set_schedule', schedules.settle('set_schedule', given), known), form)
        for line in ('create', 'create|-|-', 'create|-|BWDS|-', f'create|-|{STANDARD}W|-', 'create|-|-|2', 'edit|-|-|-', 'edit|o123|-|-|-', 'edit|o0:schedule:0|-|-|-', 'delete', 'delete|o123', 'delete|o0:schedule:7|x', 'assign|o0:schedule:7|', 'assign|o0:schedule:7',
                     'assign|o0:schedule:7|all', 'rename|o0:schedule:7'):
            self.assertNotRegex('set_schedule|' + line, form)

    def test_the_game_answers_something_else(self):
        one = dict(key='o0:schedule:1', name='A', blocks=STANDARD, row=0, alarms=True, members=['o1'])
        good = dict(block=0, legend=[list(e) for e in LEGEND.items()], schedules=[one])
        schedules.render(good, Ids({}, 0))
        for change in dict(block=24), dict(block=None), dict(legend=[]), dict(schedules=[]), *(dict(schedules=[dict(one, **c)]) for c in (dict(blocks=''), dict(blocks='B' * 23), dict(blocks='X' * 24), dict(row=1), dict(row=-1), dict(alarms=1))):
            with self.assertRaises(ValueError) as caught:
                schedules.render(dict(good, **change), Ids({}, 0))
            self.assertNotIsInstance(caught.exception, Refused)
        known = Ids(dict(o1=1, o2=2, o3=3), 3)
        wanted, good = dict(action='assign', schedule_id=5, dupe_ids=[1, 2]), dict(changed=1, unchanged=0, errors=[['o2', NOBODY]])
        schedules.answer(wanted, good, known)
        for change in dict(changed=2), dict(changed=-1, unchanged=2), dict(changed=None), dict(errors=[]), dict(errors=[['o2', 'why']]), dict(errors=[['o3', NOBODY]]):
            with self.assertRaises((ValueError, TypeError)) as caught:
                schedules.answer(wanted, dict(good, **change), known)
            self.assertNotIsInstance(caught.exception, Refused)

    def test_in_a_script(self):
        s = self.open()
        bad, body = s.call('run_script', dict(code='''
table = get_schedules()
rows = [dict(zip(table["schedules"]["fields"], r)) for r in table["schedules"]["rows"]]
old, night = rows[0], rows[1]
new = set_schedule(action="create", name="Copy", blocks=old["blocks"])["schedule_id"]
counts = [set_schedule(action="assign", schedule_id=new, dupe_ids=old["dupe_ids"][:1] + [9999]), set_schedule(action="edit", schedule_id=new, name="Copy")]
gone = set_schedule(action="delete", schedule_id=night["schedule_id"])
try:
    set_schedule(action="edit", schedule_id=night["schedule_id"], name="x")
except ToolError as error:
    raise ValueError([new, counts, gone, error.error, [r[5] for r in get_schedules()["schedules"]["rows"]]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, str([20, [dict(changed=1, unchanged=0, errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]])), dict(changed=0, unchanged=1)], dict(deleted=True), dict(error=GONE), [[17], [12]]]),
                                                                     dict(set_schedule=3)), 'the edit changed nothing')

    def test_other_tools_say_the_same_as_before(self):
        s = self.open()
        self.assertEqual(s.step('0:schedules')['schedules'], [dict(name='Default', current_block='Work'), dict(name='Night Shift', current_block='Bedtime')])
        self.assertEqual([s.dupe(12)['duplicants'][0][k] for k in ('schedule', 'schedule_block')], ['Default', 'Work'])

    def test_tool_descriptions(self):
        get, change = (t for t in self.open().server.session.tools if 'schedule' in t['name'])
        self.assertEqual([get, change], schedules.TOOLS)
        self.assertEqual((get['inputSchema']['properties'], change['inputSchema']['required']), ({}, ['action']))
        self.assertEqual(set(change['inputSchema']['properties']), {'action', 'schedule_id', 'name', 'blocks', 'shift_alarms', 'dupe_ids'})
        for word in *schedules.REASONS, *schedules.ACTIONS, 'last_schedule', 'not_schedule':
            self.assertIn(f'`{word}`', change['description'])
        for t in get, change:
            for text in re.findall(r'"([BWDS]{20,})"', json.dumps(t).replace('\\"', '"')):
                self.assertEqual(len(text), 24, 'the examples are whole rows')

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        both = {'get_schedules', 'set_schedule'}
        self.assertTrue(both <= set(new['tools']) and both <= set(new['calls']) and 'schedules' in new['bridge'].split('+'))
        self.assertFalse(both & {*old['tools'], *old['calls'], *(t['name'] for t in server.TOOLS)})
        self.assertEqual(old['bridge'], 'run-calls/1')


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_schedules_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'schedules', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['get_schedules', 'get_map', *['set_schedule'] * 4, 'run_script', *['set_schedule'] * 2, 'get_schedules', 'wait', 'get_sandstone', 'submit'])
        first, _, made, moved, short, wrong, script, gone, last, end = (json.loads(c['result'][0]) for c in out['toolCalls'][:10])
        name, blocks = 'Größe "|" =,€', 'SSS' + 'W' * 21 + 'D' * 24
        self.assertEqual(first, dict(current_block=5, legend=dict(LEGEND, S='Größe'), schedules=dict(fields=schedules.FIELDS, rows=[[1, 'Größe "|" €', STANDARD, 0, True, [2]]])))
        self.assertEqual(made, dict(schedule_id=6), 'after three things on the map')
        self.assertEqual(moved, dict(changed=1, unchanged=0, errors=dict(fields=['id', 'reason'], rows=[[3, NOBODY], [9999, GONE]])))
        self.assertIn('3 letters', short['error'])
        self.assertEqual(wrong, dict(error='not_schedule'))
        rows, counts, error = script
        self.assertEqual(([list(r.values()) for r in rows], counts), ([[1, 'Größe "|" €', STANDARD, 0, True, []], [6, name, blocks, 0, True, [2]]], dict(changed=1, unchanged=1)))
        self.assertIn('dupe_ids', error['error'])
        self.assertEqual((gone, last['error']), (dict(deleted=True, moved_to=1, dupe_ids=[2]), 'last_schedule'))
        self.assertEqual(end, first)


if __name__ == '__main__':
    unittest.main()
