"""First Night offline: the evaluation in the game (game/Evaluation.cs with the stand-ins of stub/), the server and the driver of an attempt, its history and results, and then the whole runner
with a stand-in game, Codex and model. ONI, any account and the user's files are not touched.

Whether the installed game has its rooms and duplicants as the stand-ins do is checked by game/contract.ps1. Whether a real night ends like this needs a live run.
"""
import base64
import ctypes
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import zlib

import test_run
from test_run import HERE, SEARCH, call, codex, config, contestant
from test_reader import build

import advance          # noqa: E402  from agent/, which test_run added
import batch            # noqa: E402
import ending           # noqa: E402
import history          # noqa: E402
import judged           # noqa: E402
import map_server       # noqa: E402
import night_server     # noqa: E402
import results          # noqa: E402
import saves            # noqa: E402
import scripting        # noqa: E402

CONFIG = '--config', 'first-night'
SECRET = 'the private reasoning'
STOCK = dict(resources=dict(fields=['category', 'type', 'available', 'unit'], rows=[]))
PILOT = 'get_sandstone', 'get_cots', 'build_cot'
PROMPT = '''You are playing Oxygen Not Included, a colony survival simulation game.

Construct a valid Barracks containing at least three completed Cots within 599 simulated seconds. Cots that are already there count. All duplicants who are alive at the start must remain alive.

You have 599 simulated seconds, 200,000 model tokens and 30 minutes of real time.

The simulation is paused while you think. Use `advance` to progress time. The attempt ends automatically upon success, failure or budget exhaustion.

You have access to gameplay tools, a Python scripting environment, a persistent workspace for this attempt, and web search.

You may call `surrender` to voluntarily end your attempt.'''


def says(text):
    return dict(type='message', id='m', role='assistant', content=[dict(type='output_text', text=text)])


def cots(n):
    return [call('build', type='Cot', x=108 + 2 * i, y=206) for i in range(n)]


THINKS = dict(type='reasoning', id='r1', summary=[dict(type='summary_text', text='Looking around first')], content=[dict(type='reasoning_text', text=SECRET)])
CODE = '''with open('notes/plan.py', 'w') as f:
    f.write('COTS = 3')
import notes.plan as plan
try:
    surrender(reason='from a script')
except ToolError as error:
    return [plan.COTS, get_budget()['simulation_seconds_remaining'], error.error['error']]
'''
LAST = [[call('get_resources')]]         # The model must not be asked for this any more.
MOVES = dict(
    fn_success=[[THINKS, SEARCH, says('I will build three cots.'), call('get_budget')], [call('batch', calls=[dict(tool='build', args=dict(type='Cot', x=108, y=206)), dict(tool='surrender', args={})])],
                [call('batch', calls=[dict(tool='get_budget', args={}), dict(tool='write_file', args=dict(path='a.txt', content='Größe'))])], [call('run_script', code=CODE)], cots(3),
                [call('advance', seconds=30, interrupts=['dupe_idle'])], [call('advance', seconds=30, interrupts=[]), call('get_resources')], [call('advance', seconds=500, interrupts=[])], *LAST],
    fn_exact=[cots(3), [call('advance', seconds=10 ** 6, interrupts=[])], *LAST],
    fn_deadline=[cots(2), [call('advance', seconds=300, interrupts=[])], [call('advance', seconds=300, interrupts=[])], *LAST],
    fn_no_save=[cots(2), *([call('advance', seconds=200, interrupts=[])] for _ in range(3)), *LAST],
    fn_death=[cots(2), [call('advance', seconds=599, interrupts=['duplicant_death'])], *LAST],
    fn_surrender=[[call('surrender', reason=5)], [call('surrender', reason='No "stone" left.'), call('get_resources')], *LAST],
    fn_quits=[[says('I am done.')], *LAST], fn_tokens=[[call('get_budget')]] * 200, fn_orders=LAST, fn_stop=[[call('advance', seconds=599, interrupts=[])], *LAST])


# ---- the evaluation

class EvaluationTest(unittest.TestCase):
    maxDiff = None
    crew = 'person=Bo,21,20', 'person=Cy,22,20', 'dawn=on'         # with Ada
    three = 'bed=A,2,25', 'bed=B,4,25', 'bed=C,6,25'

    def night(self, *steps, before=(), given=(599, 3, 3), seconds=599, interrupts=(), ends=True):
        """(ending.json, what is in advance.<n>) of one advance in which these things happen. The last step lets the rest of the time run."""
        asked = advance.call(advance.settle(dict(seconds=seconds, interrupts=list(interrupts))), {})
        with tempfile.TemporaryDirectory() as t:
            code, lines = build()('seen', *self.crew, f'session={t}', *before, 'evaluate|' + '|'.join(map(str, given)), asked, *steps, 'run=2000', 'ended=', 'woke=', 'pauses=')
            self.assertEqual(code, 0, lines)
            began, armed, *self.more, end, seen, pauses = map(json.loads, lines[1:])
            self.assertEqual((began, armed, pauses, [p.name for p in Path(t).iterdir()]), (None, 'armed', [1, None], ['ending.json'] if ends else []))
        return end, seen

    def check(self, end, outcome, reason, seconds):
        self.assertEqual((end['outcome'], end['reason'], end['by'], end['simulated_seconds']), (outcome, reason, 'game', seconds))

    def test_success_ends_a_long_advance_at_once(self):
        end, seen = self.night('run=40', *self.three, 'room=N,Barracks,A,B,C')
        self.check(end, 'success', 'barracks_completed', 41)
        self.assertEqual((seen['elapsed'], seen['interrupts'], end['detail']), (41, [], 'cots at 2,25 4,25 6,25'))

    def test_only_one_barracks_counts_and_each_finished_cot_once(self):
        split = *self.three, 'bed=D,8,25', 'bed=Plan,10,25,planned', 'bed=E,12,25'
        for rooms in (['N,Barracks,A,B', 'S,Barracks,C,D'], ['N,Neutral,A,B,C'], ['N,Barracks,A,B,A,B'], ['N,Barracks,A,B,Plan'], ['N,Barracks'], []):
            with self.subTest(rooms):
                end, seen = self.night('run=10', *split, *(f'room={r}' for r in rooms))
                self.check(end, 'failure', 'simulation_deadline', 599)
                self.assertEqual(seen['elapsed'], 599)
        self.check(self.night('run=10', *split, 'room=N,Barracks,A,B', 'room=S,Barracks,C,D,Plan', 'run=10', 'room=S,gone', 'room=N,Barracks,A,B,C,D')[0], 'success', 'barracks_completed', 21)

    def test_the_last_moment_counts_and_nothing_after_it(self):
        late = *self.three, 'room=N,Barracks,A,B,C'
        self.check(self.night('run=598', *late)[0], 'success', 'barracks_completed', 599)
        self.check(self.night('run=599', *late)[0], 'failure', 'simulation_deadline', 599)
        end, seen = self.night(seconds=5000)
        self.check(end, 'failure', 'simulation_deadline', 599)
        self.assertEqual(seen['elapsed'], 599)

    def test_an_advance_that_ends_before_leaves_the_attempt_open(self):
        end, seen = self.night('run=100', seconds=100, ends=False)
        self.assertEqual((end, seen['elapsed']), (None, 100))

    def test_the_death_of_an_original(self):
        end, seen = self.night('run=10', 'dies=Bo,Suffocation', 'person=Bo II,20,20')
        self.check(end, 'failure', 'duplicant_death', 11)
        self.assertEqual((end['detail'], [r['event'] for r in seen['rows']]), ('Bo', ['duplicant_death']))
        # also if the same update would have been a success, and whoever has come instead
        self.check(self.night('run=10', *self.three, 'room=N,Barracks,A,B,C', 'person=Di,20,20', 'dies=Ada')[0], 'failure', 'duplicant_death', 11)
        # Somebody who was printed is not one of them.
        self.check(self.night('run=10', 'person=Di,20,20', 'run=10', 'dies=Di')[0], 'failure', 'simulation_deadline', 599)

    def test_an_original_inside_a_rocket_lives(self):
        self.check(self.night('run=10', 'stores=Bo', 'run=10', 'fetches=Bo')[0], 'failure', 'simulation_deadline', 599)
        self.check(self.night('run=10', 'stores=Bo', 'run=10', 'fetches=Bo', 'run=5', 'dies=Bo')[0], 'failure', 'duplicant_death', 26)

    def test_the_end_comes_before_what_wakes_the_agent(self):
        """The history has both. Nobody else gets the second."""
        end, seen = self.night('run=10', 'dies=Bo', 'idles=Ada', interrupts=['duplicant_death', 'dupe_idle'])
        self.check(end, 'failure', 'duplicant_death', 11)
        self.assertEqual(sorted(i['type'] for i in seen['interrupts']), ['dupe_idle', 'duplicant_death'])

    def test_what_cannot_be_judged_is_nobodys_failure(self):
        end, _ = self.night('run=10', 'vanishes=Bo')
        self.check(end, 'invalid', 'evaluator_failure', 11)
        self.assertIn('neither alive nor dead', end['detail'])

    def test_the_first_end_counts(self):
        end, seen = self.night('run=10', *self.three, 'claims=surrendered', 'room=N,Barracks,A,B,C', 'claims=budget_exceeded')
        self.assertEqual((end['reason'], self.more), ('surrendered', [True, False]))
        self.assertEqual(seen['elapsed'], 11, 'no more time for anybody')

    def test_the_colony_at_the_start(self):
        """Any colony can be a start: with orders, with more people, and also if it has what is wanted already"""
        def begin(*before, given='599|3|3'):
            """(null or why it cannot start, ending.json or null)"""
            with tempfile.TemporaryDirectory() as t:
                code, lines = build()('seen', *before, f'session={t}', f'evaluate|{given}', 'ended=')
                self.assertEqual(code, 0, lines)
                return tuple(map(json.loads, lines[-2:]))
        self.assertEqual(begin(*self.crew), (None, None))
        self.assertEqual(begin(*self.crew, *self.three), (None, None), 'cots, but no Barracks')
        self.assertEqual(begin(*self.crew, 'bed=Plan,10,25,planned'), (None, None), 'orders from before stay')
        self.assertEqual(begin('person=Di,23,20', *self.crew, given='599|4|3'), (None, None))
        self.assertEqual(begin(*self.crew, given='599|4|3'), ('there are 3 duplicants instead of 4', None))
        why, end = begin(*self.crew, *self.three, 'room=N,Barracks,A,B,C')
        self.assertIsNone(why)
        self.check(end, 'success', 'barracks_completed', 0)


# ---- the server, the driver and what they write

class Night:
    """A session folder of a First Night attempt that goes on, with a server whose calls to the game are answered here"""

    def __init__(self, test, left=599.0, used=1000):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        test.addCleanup(room.cleanup)
        self.folder = Path(room.name) / ('b' * 32)
        self.folder.mkdir()
        run = config.load(HERE.parent / 'configs/first-night.json', 'config')
        (self.folder / 'config.json').write_text(json.dumps(dict(config='first-night', id='x' * 64, settings=run, save=dict(seed='V-1', sha256='0' * 64), evaluation={})))
        (self.folder / 'map.start').write_text('{"x":25,"y":30,"radiation":true}')
        self.left, self.turn, self.asked, self.ends, self.used = left, 1, [], None, used
        self.tell()
        self.count()
        self.server = night_server.NightServer(self.folder)
        self.server._stage = 'ready'
        self.server.mail.ask = self.answer
        (self.folder / 'heartbeat').write_text('1')

    def tell(self):
        (self.folder / 'simulation.now').write_text(f'{self.left:.1f}|{self.turn}')

    def count(self, ago=100.5):
        (self.folder / 'accounts.json').write_text(json.dumps(dict(began=time.monotonic() - ago, at=time.time() - ago, wall_seconds=1800, tokens=200000, used=self.used)))

    def answer(self, line):
        """Like Controller.cs: time first, then the answer, unless the attempt ended meanwhile"""
        self.asked.append(line)
        if not line.startswith('advance|'):
            (self.folder / f'resources.{len(self.asked)}').write_text('{"rows":[]}')
            return f'resources.{len(self.asked)}'
        n, seconds = len(self.asked), min(float(line.split('|')[1]), self.left)
        zero = 'dupe_idle' in json.loads(base64.urlsafe_b64decode(line.split('|')[2] + '=='))['events']
        ran = 0 if zero else seconds
        self.left, self.turn = round(self.left - ran, 1), self.turn + (ran > 0)
        self.tell()
        (self.folder / f'advance.{n}').write_text(json.dumps(dict(elapsed=ran, time=dict(cycle=1, seconds=5, is_night=False), interrupts=[dict(type='dupe_idle', dupes=['o1'])] if zero else [], triggers=[], faults=[],
                                                              rows=[dict(cycle=1, seconds=4, event='order_completed', world=1, key='o7:x', details=dict(action='dig'), made=None)] if ran else [])))
        if self.ends:
            ending.claim(self.folder, *self.ends, 'game', None, 599 - self.left)
            raise OSError(self.server.mail.problem())
        return f'advance.{n}|{self.left:.1f}'

    def raw(self, name, /, **given):
        return self.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=given)))

    def __call__(self, name, /, **given):
        result = self.raw(name, **given)['result']
        text = result['content'][0]['text']
        try:
            return result['isError'], json.loads(text)
        except ValueError:
            return result['isError'], text

    def events(self, *kinds):
        good, broken = history.lines(self.folder)
        assert not broken
        return [e for e in good if not kinds or e['event'] in kinds]


class ServerTest(unittest.TestCase):
    maxDiff = None

    def test_the_tools(self):
        """map-v1 is as it was. First Night has surrender instead of submit, and get_budget."""
        ours, theirs = Night(self).server.session.tools, map_server.MapServer(Night(self).folder).session.tools
        self.assertEqual([t['name'] for t in ours], [t['name'].replace('submit', 'surrender') for t in theirs if t['name'] not in PILOT] + ['get_budget'])
        self.assertEqual((len(ours), {'get_resources', 'find', 'get_orders', 'build'} - {t['name'] for t in ours}), (42, set()))
        same = {t['name']: t for t in theirs}
        self.assertEqual({t['name'] for t in ours if same.get(t['name']) != t}, {'surrender', 'get_budget', 'advance', 'batch', 'run_script'})
        for gone in 'submit', *PILOT:
            self.assertNotIn(gone, json.dumps(ours))
        for tool in batch.TOOL, scripting.TOOL:
            self.assertIn('submit', tool['description'])
            self.assertIn(tool['description'].replace('submit', 'surrender'), [t['description'] for t in ours])
        self.assertTrue(next(t for t in ours if t['name'] == 'advance')['description'].startswith(advance.DESCRIPTION))

    def test_the_shortcuts_of_the_pilot_are_gone(self):
        """Not in the list, and whoever calls one gets the answer for a tool that does not exist. The game hears nothing."""
        s = Night(self)
        unknown = s.raw('no_such_tool')
        for name, given in ('get_sandstone', {}), ('get_cots', {}), ('build_cot', dict(x=108, y=206)):
            self.assertEqual(s.raw(name, **given), unknown)
            bad, body = s('batch', calls=[dict(tool='get_resources', args={}), dict(tool=name, args=given)])
            self.assertEqual((bad, body['error'], body['tool']), (True, 'unknown_tool', name))
            bad, body = s('run_script', code=f'return {name}(**{given})')
            self.assertTrue(bad)
            self.assertIn('NameError', json.dumps(body))
        self.assertEqual(s.asked, [])
        run = config.load(HERE.parent / 'profiles/first-night.json', 'profile')
        self.assertEqual((len(run['tools']), {*PILOT} & {*run['tools'], *run['calls']}), (42, set()), 'the controller refuses them too')
        for name in 'baseline-v1', 'map-v1':
            self.assertLessEqual({*PILOT}, {*config.load(HERE.parent / f'profiles/{name}.json', 'profile')['tools']})

    def test_get_budget_and_every_answer_of_advance_agree(self):
        s = Night(self, used=57650)
        self.assertEqual(s('get_budget'), (False, dict(simulation_seconds_remaining=599, tokens_remaining=142350, wall_seconds_remaining=1699)))
        for given, reason, left in ((dict(seconds=180), 'completed', 419), (dict(seconds=50, interrupts=['dupe_idle']), 'interrupted', 419), (dict(seconds=10), 'completed', 409)):
            bad, body = s('advance', **given)
            self.assertEqual((bad, body['reason'], body['remaining_seconds'], body['budget']['simulation_seconds_remaining']), (False, reason, left, left), body)
            self.assertEqual(s('get_budget')[1], body['budget'])
        s.used = 200500
        s.count(ago=1900)
        self.assertEqual(s('get_budget')[1], dict(simulation_seconds_remaining=409, tokens_remaining=0, wall_seconds_remaining=0))
        self.assertEqual(s('get_budget', now=True)[1]['error'], 'invalid_parameter')
        self.assertEqual([line.split('|')[0] for line in s.asked], ['advance'] * 3, 'the game is not asked for it')
        (s.folder / 'accounts.json').unlink()
        self.assertTrue(s('get_budget')[0])

    def test_surrender(self):
        s = Night(self, left=419.0)
        for wrong in dict(reason=5), dict(why='x'), dict(reason=None):
            self.assertEqual((s('surrender', **wrong)[1]['error'], ending.read(s.folder)), ('invalid_parameter', None))
        self.assertIsNone(s.raw('surrender', reason='Insufficient time remaining.'), 'there is no answer')
        end = ending.read(s.folder)
        self.assertEqual({k: end[k] for k in end if k != 'at'}, dict(outcome='failure', reason='surrendered', by='server', simulated_seconds=180, detail='Insufficient time remaining.'))
        for name, given in ('surrender', {}), ('get_budget', {}), ('get_resources', {}), ('advance', dict(seconds=5)), ('write_file', dict(path='a', content='b')), ('get_map', {}), ('nothing', {}):
            self.assertIsNone(s.raw(name, **given), name)
        self.assertEqual((s.asked, ending.read(s.folder)), ([], end))
        self.assertFalse((s.folder / 'workspace/a').exists())
        free = Night(self)
        self.assertIsNone(free.raw('surrender'))
        self.assertIsNone(ending.read(free.folder)['detail'])

    def test_surrender_is_a_call_of_its_own(self):
        s = Night(self)
        bad, body = s('batch', calls=[dict(tool='get_resources', args={}), dict(tool='write_file', args=dict(path='a', content='b')), dict(tool='surrender', args={})])
        self.assertEqual((bad, body['error']), (True, 'not_available_in_batch'))
        self.assertEqual((s.asked, (s.folder / 'workspace/a').exists()), ([], False), 'nothing was done before')
        self.assertEqual(s('run_script', code='try:\n    surrender()\nexcept ToolError as error:\n    return [error.error["error"], get_resources()]'), (False, ['not_available_in_scripts', STOCK]))
        self.assertEqual(s('batch', calls=[dict(tool='submit', args={})])[1]['error'], 'unknown_tool')
        self.assertIsNone(ending.read(s.folder))

    def test_the_end_during_an_advance_has_no_answer(self):
        for end in ('success', 'barracks_completed'), ('failure', 'simulation_deadline'):
            s = Night(self)
            s('write_file', path='a.txt', content='one')
            s.ends = end
            self.assertIsNone(s.raw('advance', seconds=599, interrupts=[]))
            self.assertIsNone(s.raw('get_budget'))
            self.assertEqual(ending.read(s.folder)['reason'], end[1])

    def test_the_end_stops_a_batch(self):
        s = Night(self)

        def ask(line):
            ending.claim(s.folder, 'failure', 'budget_exceeded', 'driver')
            return s.answer(line)
        s.server.mail.ask = ask
        self.assertIsNone(s.raw('batch', calls=[dict(tool='get_resources', args={}), dict(tool='write_file', args=dict(path='a', content='b')), dict(tool='get_orders', args={})]))
        self.assertEqual((len(s.asked), (s.folder / 'workspace/a').exists()), (1, False))

    def test_a_new_attempt_knows_nothing(self):
        s = Night(self)
        s('write_file', path='notes.txt', content='x')
        self.assertIn('notes.txt', json.dumps(s('list_files')[1]))
        self.assertNotIn('notes.txt', json.dumps(Night(self)('list_files')[1]))

    def test_the_history_of_calls(self):
        s = Night(self)
        s('run_script', code='open("s.py", "w").write("return get_budget()")\nreturn get_resources()', args=dict(n=1))
        s('run_script', file='s.py')
        s('batch', calls=[dict(tool='get_resources', args={}), dict(tool='delete_file', args=dict(path='s.py'))])
        s('advance', seconds=10)
        s('advance', seconds=0)
        events = s.events()
        self.assertEqual([e['seq'] for e in events], list(range(1, len(events) + 1)))
        calls = {e['seq']: e for e in events if e['event'] == 'tool_call'}
        self.assertEqual([(e['tool'], e['via'], e['within'] and calls[e['within']]['tool']) for e in calls.values()], [
            ('run_script', None, None), ('get_resources', 'script', 'run_script'), ('run_script', None, None), ('get_budget', 'script', 'run_script'),
            ('batch', None, None), ('get_resources', 'batch', 'batch'), ('delete_file', 'batch', 'batch'), ('advance', None, None), ('advance', None, None)])
        self.assertEqual(sorted(e['call'] for e in events if e['event'] == 'tool_result'), sorted(calls))
        first, second = [e for e in events if e['event'] == 'script']
        emptied, version = [e for e in events if e['event'] == 'file_version']      # open(..., 'w') empties it first
        self.assertEqual((emptied['path'], emptied['bytes']), ('s.py', 0))
        self.assertEqual((first['args'], first['file'], second['file'], version['path'], version['sha256']), (dict(n=1), None, 's.py', 's.py', second['sha256']))
        self.assertEqual((s.folder / 'history.files' / second['sha256']).read_text(), 'return get_budget()')
        self.assertEqual([set(e) >= {'cpu_seconds', 'seconds', 'calls'} for e in events if e['event'] == 'script_ended'], [True, True])
        part, = [e for e in events if e['event'] == 'interval']
        self.assertEqual((part['elapsed'], part['reason'], part['budget']['simulation_seconds_remaining'], [r['event'] for r in part['happened']], part['call'] in calls), (10, 'completed', 589, ['order_completed'], True))
        self.assertEqual([(e['turn'], e['simulated_seconds']) for e in events if e.get('tool') == 'advance' and e['event'] == 'tool_call'], [(1, 0), (2, 10)])
        self.assertTrue(all(100 <= e['wall_seconds'] < 160 for e in events))

    def test_lines_stay_whole(self):
        """Several writers at once, and one that was cut off"""
        s = Night(self)
        books = [history.History(s.folder, f'w{n}') for n in range(4)]
        threads = [threading.Thread(target=lambda b=b: [b.note('x', text='ü' * 2000) for _ in range(25)]) for b in books]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        with open(s.folder / 'history.jsonl', 'ab') as f:
            f.write(b'{"seq": 101, "ev')
        books[0].note('after')
        good, broken = history.lines(s.folder)
        numbers = [e['seq'] for e in good]
        self.assertEqual((len(good), numbers, len(set(numbers)), broken, good[-1]['event']), (101, sorted(numbers), 101, 1, 'after'))


class Codex:
    """The messages of an app server, as they come. A function does something in between."""

    def __init__(self, *messages):
        self.messages, self.sent, self.last = list(messages), [], time.monotonic()

    def request(self, method, params, timeout=30):
        self.sent.append(method)
        return dict(turn=dict(id='t'))

    def send(self, message):
        self.sent.append(message)

    def next(self, timeout):
        self.last = time.monotonic()
        while self.messages:
            m = self.messages.pop(0)
            if not callable(m):
                return time.monotonic(), m
            m()
            return None
        time.sleep(.02)


def tokens(n):
    return dict(method='thread/tokenUsage/updated', params=dict(tokenUsage=dict(total=dict(totalTokens=n, inputTokens=n - 100, cachedInputTokens=n // 2, outputTokens=100, reasoningOutputTokens=60))))


def item(kind, **more):
    return dict(method='item/completed', params=dict(item=dict(type=kind, id='i', **more)))


class Do:
    """Something that happens to the session between two messages"""

    def __init__(self, what):
        self.what = what


DONE = dict(method='turn/completed', params=dict(turn=dict(id='t', status='completed', durationMs=5, error=None)))
WON = Do(lambda s: ending.claim(s.folder, 'success', 'barracks_completed', 'game'))


class DriverTest(unittest.TestCase):
    maxDiff = None

    def play(self, *messages, wall=60, tokens=200000):
        s = Night(self)
        (s.folder / 'accounts.json').unlink()
        s.contest = judged.Judged(s.folder, Codex(*((lambda m=m: m.what(s)) if isinstance(m, Do) else m for m in messages)), codex.Limits(wall_s=wall, total_tokens=tokens),
                                  codex.Setup('m', 'low', True, 'oni', ('advance', 'surrender')), 'Play.', 'Base.', lambda: contestant.lost(s.folder))
        s.contest.began = time.monotonic()
        s.stop = None
        try:
            s.contest._turn('Play.')
            if not s.contest.submitted:
                ending.claim(s.folder, 'failure', 'contestant_exit', 'driver')
        except codex.Stop as stop:
            s.stop = stop.code
            s.contest.failed(stop.code, stop.detail)
        s.end = ending.read(s.folder)
        return s

    def test_the_budgets(self):
        s = self.play(tokens(5000), tokens(5000), tokens(9000), tokens(9999), tokens(10000), DONE, tokens=10000)
        self.assertEqual((s.stop, s.end['reason'], s.end['by']), ('token_limit', 'budget_exceeded', 'driver'))
        self.assertIn('tokens', s.end['detail'])
        self.assertEqual(history.budget(s.folder)['tokens_remaining'], 0)
        self.assertEqual([e['used']['totalTokens'] for e in s.events('model_reply')], [5000, 9000, 9999, 10000], 'cached input and reasoning are not added again')
        s = self.play(wall=.3)
        self.assertEqual((s.stop, s.end['outcome'], s.end['reason']), ('wall_limit', 'failure', 'budget_exceeded'))
        self.assertIn('wall time', s.end['detail'])

    def test_other_ends(self):
        full = dict(method='account/rateLimits/updated', params=dict(rateLimits=dict(primary=dict(usedPercent=50))))
        for messages, outcome, reason in (([DONE], 'failure', 'contestant_exit'), ([full], 'stopped', 'subscription_guard'), ([dict(method='account/updated', params={})], 'stopped', 'subscription_guard'),
                                          ([dict(method='error', params=dict(error=dict(message='stream lost')))], 'invalid', 'infrastructure_failure'),
                                          ([item('commandExecution')], 'invalid', 'infrastructure_failure'),
                                          ([Do(lambda s: (s.folder / 'stop').write_text('stop'))], 'stopped', 'operator_abort'),
                                          ([Do(lambda s: (s.folder / 'host.error').write_text('x'))], 'invalid', 'infrastructure_failure'),
                                          ([Do(lambda s: os.utime(s.folder / 'heartbeat', (1, 1)))], 'invalid', 'infrastructure_failure')):
            with self.subTest(reason=reason, messages=str(messages)[:80]):
                s = self.play(*messages)
                self.assertEqual((s.end['outcome'], s.end['reason'], s.end['by']), (outcome, reason, 'driver'))

    def test_an_end_from_elsewhere_stops_the_model_at_once(self):
        s = self.play(tokens(500), WON, item('agentMessage', text='Still here'), tokens(900), dict(DONE, params=dict(turn=dict(id='t', status='interrupted'))), item('agentMessage', text='Never'))
        self.assertEqual((s.stop, s.end['reason'], s.contest.server.sent), (None, 'barracks_completed', ['turn/start', 'turn/interrupt']))
        self.assertEqual((s.contest.usage.total['totalTokens'], s.contest.summary()['usageComplete']), (900, True))
        self.assertEqual([e['text'] for e in s.events('agent_message')], ['Still here'])
        s = self.play(tokens(500), item('agentMessage', text='x'), WON)
        self.assertFalse(s.contest.summary()['usageComplete'])

    def test_what_the_history_shows_of_the_model(self):
        s = self.play(item('reasoning', summary=['Short'], content=[SECRET]), item('reasoning', summary=[], content=[SECRET]), item('webSearch', query='cot', action=dict(type='search')), item('agentMessage', text='Hello'), tokens(500), DONE)
        self.assertEqual([e['event'] for e in s.events()], ['turn_started', 'reasoning_summary', 'web_search', 'agent_message', 'model_reply'])
        self.assertEqual((s.events()[0]['prompt'], s.events()[0]['budget']['tokens_remaining'], s.events()[2]['query']), ('Play.', 200000, 'cot'))
        self.assertNotIn(SECRET, (s.folder / 'history.jsonl').read_text(encoding='utf-8'))
        for message in item('reasoning', summary=['Short'], content=[SECRET], encryptedContent=SECRET), dict(method='item/reasoning/textDelta', params=dict(delta=SECRET)):
            self.assertNotIn(SECRET, json.dumps(codex.without_reasoning(message)))
        self.assertIn('Short', json.dumps(codex.without_reasoning(item('reasoning', summary=['Short'], content=[SECRET]))))

    def test_only_one_claim_counts(self):
        s = Night(self)
        won = []
        threads = [threading.Thread(target=lambda n=n: ending.claim(s.folder, 'failure', f'r{n}', 'driver') and won.append(n)) for n in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(won), 1)
        self.assertEqual((ending.read(s.folder)['reason'], [p.name for p in s.folder.glob('ending*')]), (f'r{won[0]}', ['ending.json']))

    def test_reading_never_keeps_the_game_from_writing(self):
        swap = ctypes.WinDLL('kernel32', use_last_error=True).ReplaceFileW           # what File.Replace of the bridge calls. os.replace is another one
        swap.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_uint32] + [ctypes.c_void_p] * 2
        with tempfile.TemporaryDirectory() as t:
            path, new = Path(t) / 'status', Path(t) / 'status.new'
            path.write_bytes('\ufeffPaused|ü\r\n'.encode())
            new.write_text('Running')
            with open(path):
                self.assertEqual((swap(str(path), str(new), None, 2, None, None), ctypes.get_last_error()), (0, 32), 'in use, as in the run that this ended')
            with ending.shared(path) as f:
                self.assertTrue(swap(str(path), str(new), None, 2, None, None), ctypes.get_last_error())
                self.assertEqual(f.read(), 'Paused|ü\n')
            self.assertEqual(ending.text_of(path), 'Running')
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                ending.text_of(path)


class ResultsTest(unittest.TestCase):
    maxDiff = None

    def test_a_run_that_was_cut_off(self):
        """Nobody has claimed an end, there is no summary, and one call has no answer."""
        s = Night(self)
        s('get_resources')
        s('advance', seconds=30)
        history.History(s.folder, 'server').note('tool_call', tool='advance', arguments={}, within=None, via=None)
        done = results.measure(s.folder)
        self.assertEqual((done['success'], done['outcome'], done['termination_reason'], done['simulated_seconds'], done['tokens']), (False, 'invalid', 'infrastructure_failure', 30, None))
        self.assertEqual(done['mcp_calls'], dict(total=3, by_the_agent=dict(advance=2, get_resources=1), by_scripts_and_batches={}))
        self.assertTrue(done['missing'])
        self.assertEqual([e['event'] for e in s.events()][-2:], ['unanswered', 'outcome'])
        n = len(s.events())
        self.assertEqual((results.measure(s.folder), len(s.events())), (done, n), 'it can be done again')
        self.assertNotIn('score', json.dumps(done))


class SavesTest(unittest.TestCase):
    def colony(self, people=3, seed='7'):
        """The bytes of a save, as far as agent/savefile.py reads it"""
        def text(t):
            return struct.pack('<i', len(t)) + t.encode()
        given = {'ClusterLayout': 'clusters/Test', **({'WorldgenSeed': seed} if seed else {})}
        listed = b''.join(map(text, [*given.values(), *given]))
        about = json.dumps(dict(numberOfDuplicants=people, clusterId='clusters/Test')).encode()
        return struct.pack('<IiIi', 1, len(about), 1, 1) + about + zlib.compress(b'\x05\0\0\0world' + bytes(50) + struct.pack('<ii', len(listed), len(given)) + listed)

    def test_registration(self):
        with tempfile.TemporaryDirectory(dir=HERE) as t:
            library, source, other, broken = Path(t) / 'library', Path(t) / 'My Colony.sav', Path(t) / 'Other.sav', Path(t) / 'Broken.sav'
            library.mkdir()
            source.write_bytes(self.colony())
            other.write_bytes(self.colony(12, None))
            broken.write_bytes(self.colony()[:-9])
            entry = saves.register('night-1', source, library)
            self.assertEqual(entry, json.loads((library / 'saves.json').read_text())['night-1'])
            self.assertEqual((entry['seed'], entry['duplicants'], (library / 'saves/night-1.sav').read_bytes()), ('7', 3, source.read_bytes()))
            for name, file in ('night-1', source), ('Night 1', source), ('b', Path(t)), ('b', Path(t) / 'x.sav'), ('b', broken):
                with self.subTest(name, file=file.name), self.assertRaises(config.Invalid):
                    saves.register(name, file, library)
            entry = saves.register('night-2', other, library)
            self.assertEqual((entry['duplicants'], 'seed' in entry), (12, False), 'a seed that is not in the save is unknown')
            self.assertEqual(sorted(p.name for p in (library / 'saves').iterdir()), ['night-1.sav', 'night-2.sav'], 'nothing of what was refused stays')
            self.assertEqual(list(json.loads((library / 'saves.json').read_text())), ['night-1', 'night-2'])
            self.assertEqual((library / 'saves/night-1.sav').read_bytes(), source.read_bytes())

    def test_no_save_is_in_git(self):
        for name in 'saves.json', 'saves/first-night.sav':
            self.assertEqual(subprocess.run(['git', 'check-ignore', '-q', name], cwd=HERE.parent).returncode, 0, name)


class NightConfigTest(unittest.TestCase):
    maxDiff = None

    def test_the_run(self):
        run = config.resolve('first-night')
        setup, limits, base = contestant.session_of(run)
        self.assertEqual((setup.model, setup.effort, setup.web, limits.wall_s, limits.total_tokens, limits.used_percent), ('gpt-6.2-sol', 'low', True, 1800, 200000, 50))
        self.assertEqual((run['settings']['speed'], run['settings']['game_seconds'], run['evaluation']), (3, 599, dict(evaluator='barracks', cots=3, web=True)))
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(contestant.prompt(Path(t), run).strip(), PROMPT)
        for hint in 'sandstone', 'evaluat', 'V-SNDST', 'submit':
            self.assertNotIn(hint, base + PROMPT)
        other = config.resolve('first-night', dict(game_seconds=300, tokens=50000, wall_minutes=5, model='gpt-6.3-astra', effort='high'))
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(contestant.prompt(Path(t), other).strip(), PROMPT.replace('599', '300').replace('200,000', '50,000').replace('30 minutes', '5 minutes'))

    def test_what_does_not_fit(self):
        for name, sets in (('first-night', dict(web=False)), ('first-night', dict(profile='map-v1')),
                           ('five-cots', dict(profile='first-night')), ('first-night', dict(objective='five-cots-advance'))):
            with self.subTest(sets), self.assertRaises(config.Invalid):
                config.resolve(name, sets)

    def test_any_registered_save_fits(self):
        self.assertNotIn('seed', config.resolve('first-night', dict(save='test1'))['save'], 'also one without a known seed')

    def test_the_others_know_nothing_of_it(self):
        for name in 'five-cots', 'map-v1':
            run = config.resolve(name)
            self.assertNotIn('evaluation', run)
            self.assertIn('submit', run['profile']['tools'])


# ---- everything together

class NightTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run
    gates = ['allow-load', 'allow-warm', 'allow-run']
    maxDiff = None

    def one(self, scenario, outcome, reason, replies, *options):
        """Plays it, and checks what every attempt has to leave behind"""
        done = self.attend('trial', scenario, *CONFIG, *options)
        self.result = json.loads((self.folder / 'result.json').read_text())
        self.assertEqual((self.result['outcome'], self.result['termination_reason']), (outcome, reason), self.text)
        self.assertEqual(self.result['success'], outcome == 'success')
        self.assertEqual(len(json.loads((self.folder / 'model.json').read_text())), replies, 'the model is asked nothing after the end')
        self.events, broken = history.lines(self.folder)
        self.assertEqual((broken, (self.folder / 'history.error').exists(), self.events[0]['event'], self.events[-1]['event'], self.events[-1]['ending']['reason']), (0, False, 'attempt', 'outcome', reason))
        answered = {e['call'] for e in self.events if e['event'] in ('tool_result', 'unanswered')}
        self.assertEqual({e['seq'] for e in self.events if e['event'] == 'tool_call'}, answered)
        for private in SECRET, 'usedPercent':
            self.assertNotIn(private, (self.folder / 'history.jsonl').read_text(encoding='utf-8'))
        self.assertNotIn(SECRET, (self.folder / 'codex/events.jsonl').read_text(encoding='utf-8'))
        self.assertTrue(list(self.folder.glob('Bench-*.sav')))
        return done

    def commands(self):
        return (self.folder / 'commands.log').read_text().split('\n')[:-1]

    def test_success(self):
        done = self.one('fn_success', 'success', 'barracks_completed', 8)
        self.assertEqual(self.commands(), ['load', 'advance 15 1 Standard', 'advance 30 3 Standard', 'advance 500 3 Standard', 'save'], 'one warm-up, and nothing after the end')
        answers = {}
        for e in self.events:
            if e['event'] == 'tool_call':
                answers[e['seq']] = [e['tool'], e['via'], None]
            elif e['event'] == 'tool_result' and not e.get('withheld'):
                try:
                    answers[e['call']][2] = json.loads(e['answer'])
                except ValueError:
                    answers[e['call']][2] = e['answer']
        said = [(tool, body) for tool, via, body in answers.values() if not via]
        self.assertEqual(said[0][1]['simulation_seconds_remaining'], 599)
        self.assertEqual(said[1][1]['error'], 'not_available_in_batch')
        self.assertEqual(said[3][1], [3, 599, 'not_available_in_scripts'])
        zero, slept = [b for t, b in said if t == 'advance' and b][:2]
        self.assertEqual((zero['elapsed'], zero['remaining_seconds'], zero['budget']['simulation_seconds_remaining']), (0, 599, 599))
        self.assertEqual(slept['remaining_seconds'], slept['budget']['simulation_seconds_remaining'])
        self.assertEqual(said[-1], ('advance', None), 'the last one has no answer')
        used = self.result['tokens']
        self.assertEqual(used['total'], used['input'] + used['output'])
        self.assertEqual(self.result['mcp_calls']['by_scripts_and_batches'], dict(get_budget=2, write_file=1))
        self.assertEqual((self.result['scripts']['executions'], self.result['web_searches'], round(self.result['initialization']['simulated_seconds']), self.result['save']['seed']), (1, 1, 15, 'V-SNDST-C-1-0-0-0'))
        self.assertLessEqual({'attempt', 'turn_started', 'reasoning_summary', 'web_search', 'agent_message', 'model_reply', 'tool_call', 'tool_result', 'script', 'script_ended', 'file_version', 'interval', 'outcome'},
                             {e['event'] for e in self.events})
        self.assertEqual([(e['turn'], e['reason']) for e in self.events if e['event'] == 'interval'], [(1, 'interrupted'), (2, 'completed'), (3, 'ended')])
        last, = [e for e in self.events if e['event'] == 'tool_result' and e.get('withheld')]
        self.assertEqual((last['tool'], last['answer'], last['cut_off'], [e['call'] for e in self.events if e['event'] == 'interval'][-1]), ('advance', None, True, last['call']))
        shown = (self.folder / 'model.json').read_text()
        for private in self.folder.name, 'ending.json', 'barracks_completed', 'V-SNDST':
            self.assertNotIn(private, shown)
        self.assertEqual(done['ending']['reason'], 'barracks_completed')
        first = self.folder
        self.one('fn_exact', 'success', 'barracks_completed', 2)
        self.assertEqual(self.result['simulated_seconds'], 599)
        self.assertNotEqual(self.folder, first)
        self.assertFalse((self.folder / 'workspace/a.txt').exists(), 'nothing of the attempt before')

    def test_failures(self):
        self.one('fn_deadline', 'failure', 'simulation_deadline', 3)
        self.assertEqual(self.result['simulated_seconds'], 599)
        self.one('fn_death', 'failure', 'duplicant_death', 2)
        self.assertLess(self.result['simulated_seconds'], 599)
        done = self.one('fn_surrender', 'failure', 'surrendered', 2)
        self.assertEqual((done['ending']['detail'], self.commands(), self.result['simulated_seconds']), ('No "stone" left.', ['load', 'advance 15 1 Standard', 'save'], 0))
        self.one('fn_quits', 'failure', 'contestant_exit', 1)

    def test_the_token_budget(self):
        self.attend('trial', 'fn_tokens', *CONFIG, '--set', 'tokens=5000')
        result = json.loads((self.folder / 'result.json').read_text())
        self.assertEqual((result['outcome'], result['termination_reason']), ('failure', 'budget_exceeded'), self.text)
        self.assertGreaterEqual(result['tokens']['total'], 5000)

    def test_a_colony_that_is_no_start(self):
        self.gates = ['allow-load', 'allow-warm']
        self.attend('trial', 'fn_orders', *CONFIG)
        result = json.loads((self.folder / 'result.json').read_text())
        self.assertEqual((result['outcome'], result['success'], result['tokens']), ('invalid', False, None))
        self.assertIn('outstanding orders', result['detail'])
        self.assertFalse((self.folder / 'model.json').exists())

    def test_the_operator_stops_it(self):
        over = threading.Event()

        def later():
            while not over.wait(.02):
                if any('advance 599' in p.read_text(errors='replace') for p in self.room.glob('offline-*/*/commands.log')):
                    return (self.room / 'pilot/STOP').write_text('x')
        thread = threading.Thread(target=later)
        thread.start()
        try:
            done = self.attend('trial', 'fn_stop', *CONFIG)
        finally:
            over.set()
            thread.join()
        result = json.loads((self.folder / 'result.json').read_text())
        self.assertEqual((result['outcome'], result['termination_reason'], result['success']), ('stopped', 'operator_abort', False), self.text)
        self.assertEqual(done['ending']['reason'], 'operator_abort')
        events, broken = history.lines(self.folder)
        self.assertEqual((broken, events[-1]['event'], len(json.loads((self.folder / 'model.json').read_text()))), (0, 'outcome', 1))


if __name__ == '__main__':
    unittest.main()
