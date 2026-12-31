"""Technical failures of an attempt from the dashboard: the pause when the service of a provider fails, what makes it safe to go on, and the loss of the tools, the game or the agent program.
With the stand-ins of test_app.py. ONI, accounts and models are not touched, and what a provider really says when it fails needs a live run."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import test_app         # sets the stand-ins and the paths
import test_run
from test_app import NIGHT, Program, SHOTS, browser, desk
import guarded          # noqa: E402  from agent/
import history          # noqa: E402
import night_server     # noqa: E402

say = test_app.DeskTest.say
MODELS = dict(codex='gpt-6.2-sol', claude='claude-sonnet-5-5')


class SameTest(unittest.TestCase):
    """When do the agent, the runner and the game agree? Only then an attempt goes on after a failure."""

    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)
        for name, text in {'status': 'Paused|a|b|c|d|120.5|e|3', 'host.state': 'clock=120.5\ndone=2\nwhy=\n', 'op.1.done': '', 'op.2.done': '', 'call.1': 'x', 'answer.1': 'x', 'answer.next': '', 'config.json': json.dumps(dict(settings={}))}.items():
            (self.folder / name).write_text(text)
        self.lines = [dict(seq=1, event='attempt'), self.asked(2), self.asked(3, within=2), self.told(3), self.told(2)]

    asked = staticmethod(lambda seq, within=None: dict(seq=seq, event='tool_call', tool='x', within=within))
    told = staticmethod(lambda call, **more: dict(seq=call + 10, event='tool_result', tool='x', call=call, **more))

    def why(self, approved=1, calls=(), turn=None):
        with mock.patch.object(history, 'lines', return_value=(self.lines, 0)):
            return guarded.Guarded.differs(mock.Mock(folder=self.folder, approved=approved, calls=dict(enumerate(calls)), turn=turn))

    def test_they_do(self):
        self.assertEqual(self.why(calls=[dict(tool='x', ended=1)]), '')

    def test_the_agent(self):
        self.assertIn('not ended its turn', self.why(turn='turn-1'))
        self.assertIn('asked for advance and has not got its answer', self.why(calls=[dict(tool='advance')]))
        self.assertIn('every call of the agent', self.why(approved=2), 'one has never reached the tools')
        self.lines.pop()
        self.assertIn('every call of the agent', self.why())
        self.lines.append(self.told(2, withheld=True))
        self.assertIn('every call of the agent', self.why())

    def test_the_runner(self):
        (self.folder / 'call.2').write_text('y')
        self.assertEqual(self.why(), 'the runner has not answered every call')

    def test_the_game(self):
        for name, text in ('status', 'Running|a|b|c|d|120.5|e|3'), ('status', 'Paused|a|b|c|d|121.0|e|3'), ('host.state', 'clock=120.5\ndone=1\n'), ('op.3.done', ''):
            before = (self.folder / name).read_text() if (self.folder / name).exists() else None
            (self.folder / name).write_text(text)
            self.assertEqual(self.why(), 'the game is not at rest', name)
            (self.folder / name).write_text(before) if before is not None else (self.folder / name).unlink()
        (self.folder / 'host.state').unlink()
        self.assertIn('does not say where it is', self.why())

    def test_the_server_of_the_tools(self):
        self.assertIsNone(guarded.tools_there(self.folder))
        own = night_server.present(self.folder)
        self.assertTrue(guarded.tools_there(self.folder))
        os.close(own)
        self.assertFalse(guarded.tools_there(self.folder), 'its lock is gone with it')

    def test_what_passes(self):
        """Only a failure of the service or of the way there. Not a refusal, a wrong request or anything about the account."""
        for info, does in (('serverOverloaded', True), ('internalServerError', True), ('server_error', True), ('overloaded', True), (dict(responseStreamDisconnected=dict(httpStatusCode=None)), True),
                           (dict(httpConnectionFailed=dict(httpStatusCode=503)), True), (dict(httpConnectionFailed=dict(httpStatusCode=429)), True), (dict(httpConnectionFailed=dict(httpStatusCode=401)), False),
                           (dict(responseTooManyFailedAttempts=dict(httpStatusCode=400)), False), ('usageLimitExceeded', False), ('unauthorized', False), ('badRequest', False), ('contextWindowExceeded', False), ('other', False), (None, False)):
            self.assertEqual(guarded.passing(dict(codexErrorInfo=info, message='x')), does, info)

    def test_what_the_log_leaves_out(self):
        for message in dict(method='error', params=dict(error=dict(codexErrorInfo='serverOverloaded'), willRetry=True)), dict(type='system', subtype='api_retry'), dict(type='result', is_error=True), dict(type='assistant', error='server_error'):
            self.assertTrue(guarded.secret(message), message)
        for message in dict(method='item/completed', params=dict(item=dict(type='agentMessage', text='I resume'))), dict(type='result', is_error=False), dict(type='assistant', message={}):
            self.assertFalse(guarded.secret(message), message)


class RecoveryTest(test_run.RunTest):
    """Whole attempts from the dashboard"""
    test_rehearsal = test_trial = test_limits_and_early_ends = None
    account, begin, where, of = (vars(test_app.PlayTest)[n] for n in ('account', 'begin', 'where', 'of'))

    def setUp(self):
        super().setUp()
        (self.room / 'pilot/start-approval.txt').unlink()

    def broken(self, p, provider, scenario='fn_success'):
        """(id, folder of the account, the attempt as it is once the provider has failed)"""
        there = desk.load(p.data / 'accounts.json', [])
        account, home = next(((a['id'], a['home']) for a in there if a['name'] == f'My {provider}'), None) or self.account(p, provider)
        key = self.begin(p, 'one', account=account, sets=dict(agent=provider, model=MODELS[provider]))
        p.until(key, lambda a: a['stage'] == 'Simulating')
        say(home, broken='serverOverloaded')
        return key, home, p.until(key, lambda a: a['hold'] and a['hold']['resumable'])

    def nothing(self, session, *more):
        """Neither the agent nor the benchmark has a word about it."""
        kept = ''.join(f.read_text(encoding='utf-8', errors='replace') for f in session.rglob('*') if f.is_file())
        for word in ('serverOverloaded', 'server_error', 'stream disconnected', 'API Error', 'technical', *more):
            self.assertNotIn(word, kept)

    def test_the_same_conversation_goes_on(self):
        for provider in MODELS:
            with self.subTest(provider):
                p = Program(self, 'fn_success')
                key, home, held = self.broken(p, provider)
                self.assertEqual((held['stage'], held['hold']['kind'], held['hold']['differs'], held['hold']['resuming']), ('The provider has failed, waiting for you', 'technical', None, False))
                self.assertNotIn('somebody', held['hold']['why'])
                second = p.ask('attempts', dict(name='two', request=NIGHT))['id']
                p.ask(f'attempts/{second}/start', dict(approve=True), 400)          # the held one is still the only one
                p.until(key, lambda a: p.ask('notifications')['items'])         # with the next look of the watch
                self.assertEqual([(n['event'], n['title']) for n in p.ask('notifications')['items']], [('technical_failure', 'one: the provider has failed')])
                p.kill()                    # The dashboard is lost as well. Nothing goes on, and nothing is tried again.
                time.sleep(2)
                p = Program(self, 'fn_success')
                then = p.ask('attempts/' + key)
                self.assertEqual((then['clock'], then['budget'], then['hold']['why']), (held['clock'], held['budget'], held['hold']['why']))

                # Resume looks at the account too.
                say(home, email='other@example.com')
                p.ask(f'attempts/{key}/resume', {})
                still = p.until(key, lambda a: a['hold']['looked'])
                self.assertEqual((still['hold']['kind'], still['hold']['account']), ('technical', 'it is not the account that was checked'))
                say(home)
                p.ask(f'attempts/{key}/resume', {})
                over = p.until(key, lambda a: a['state'] == 'over')
                self.assertEqual((over['outcome']['outcome'], over['decision'], over['hold']), ('success', None, None), over)
                session, events, _ = self.of(p, key)
                self.nothing(session, 'example.com')
                shown = json.loads((session / 'model.json').read_text(encoding='utf-8'))
                self.assertIn('Continue.', json.dumps(shown[-1]))
                calls = [e['tool'] for e in events if e['event'] == 'tool_call' and e['within'] is None]
                waited = [e for e in events if e['event'] == 'interval']
                self.assertEqual((calls.count('build'), len(waited), {e['call'] for e in waited}), (3, calls.count('advance'), {e['seq'] for e in events if e['event'] == 'tool_call' and e['tool'] == 'advance'}), 'nothing twice')
                result = json.loads((session / 'result.json').read_text())
                self.assertLess(result['wall_seconds'], time.time() - session.stat().st_ctime - 2)
                p.kill()

    def test_the_other_two_ways_out(self):
        p = Program(self, 'fn_success')
        key, home, held = self.broken(p, 'codex')
        p.ask(f'attempts/{key}/restart', {}, 400)
        say(home)
        p.ask(f'attempts/{key}/restart', dict(approve=True))
        over = p.until(key, lambda a: a['state'] == 'over' and a['next'])
        self.assertEqual((over['outcome']['outcome'], over['decision']), ('stopped', 'restarted'))
        new = p.until(over['next'], lambda a: a['state'] == 'over')
        self.assertEqual((new['name'], new['after'], new['outcome']['outcome']), ('one', key, 'success'))
        first, second = self.of(p, key)[0], self.of(p, new['id'])[0]
        self.assertNotEqual(first, second)
        self.nothing(first)
        asked = json.loads((second / 'model.json').read_text(encoding='utf-8'))
        self.assertNotIn('Continue.', json.dumps(asked), 'a new conversation')
        key, home, held = self.broken(p, 'codex')
        p.ask(f'attempts/{key}/cancel', {})
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['outcome']['reason'], over['decision'], over['next']), ('stopped', 'operator_abort', None, None))

    def programs(self, session, *words):
        """The processes of this session whose command line has all of the words"""
        found = json.loads(subprocess.run(['powershell', '-NoProfile', '-Command', 'ConvertTo-Json @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains(\'%s\') } | Select-Object ProcessId, CommandLine)' % session.name],
                                          capture_output=True, encoding='utf-8', errors='replace', check=True).stdout)
        return [f['ProcessId'] for f in found if all(w in f['CommandLine'] for w in words) and 'Get-CimInstance' not in f['CommandLine']]

    def lost(self, *words):
        """Ends one program of an attempt, and gives the attempt when it is over. Everything of that has to be gone, and the operator decides."""
        p = Program(self, 'fn_deadline')
        key, other = self.begin(p, 'one', inspect='manual'), p.ask('attempts', dict(name='two', request=NIGHT))['id']
        p.until(key, lambda a: a['waiting'])
        p.ask('queue/add', dict(id=other, approve=True))
        p.ask('queue', dict(on=True))
        p.ask(f'attempts/{key}/continue', {})
        p.until(key, lambda a: a['stage'] == 'Simulating' or a['waiting'] and a['waiting']['turn'] == 2)
        session = self.where(p, key)
        there = self.programs(session, *words)
        self.assertTrue(there)
        for pid in there:
            subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['decision'], over['hold'], over['waiting']), ('invalid', 'open', None, None), over)
        self.assertTrue(over['problem'])
        self.assertIn('cannot be resumed', over['resumable'])
        self.assertIn('Whole saves from before an advance are kept', over['resumable'])
        self.assertNotIn(str(Path.home()).lower(), json.dumps(over).lower().replace('\\\\', '\\'))
        time.sleep(1)
        line = p.ask('overview')['queue']
        self.assertEqual((line['on'], [i['id'] for i in line['items']], line['decision']), (False, [other], key), 'the queue waits')
        self.assertIn(('technical_failure', 'one: technical failure'), [(n['event'], n['title']) for n in p.ask('notifications')['items']])
        self.assertEqual(self.programs(session), [], 'nothing of it is left')
        result = json.loads((session / 'result.json').read_text())
        self.assertEqual((result['outcome'], result['success']), ('invalid', False))
        p.kill()
        return over

    def test_without_the_tools(self):
        self.lost('night_server.py')

    def test_without_the_game(self):
        self.lost('standin.py', '"game"')

    def test_without_the_agent(self):
        self.lost('fakecodex.py')

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_the_page(self):
        p = Program(self, 'fn_success')
        key, home, held = self.broken(p, 'codex')
        with browser.Page(f'http://127.0.0.1:{p.note["port"]}/open?key={p.note["key"]}&attempt={key}', 1500, 1000) as page:
            state = '["Resume", "Restart", "Cancel the attempt"].map(t => [...document.querySelectorAll("button")].find(b => b.innerText === t).disabled)'
            page.until('[...document.querySelectorAll("h2")].some(h => h.innerText === "The provider has failed")')
            self.assertEqual(page.run(state), [False, True, False])
            self.assertIn('stream disconnected before completion', page.text())
            self.assertNotIn('somebody', page.text())
            if SHOTS:
                page.shot(Path(SHOTS) / 'provider.png')
            page.press('For Restart: I approve one new live attempt with the same save and settings, a new conversation and an empty workspace')
            self.assertEqual(page.run(state), [False, False, False])
            say(home)
            page.press('Resume')
            page.until('document.querySelector("dl.figures")', 60)
            self.assertIn('Barracks completed', page.text())
            self.assertEqual(page.said, [])


if __name__ == '__main__':
    unittest.main()
