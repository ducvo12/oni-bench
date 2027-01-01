"""The dashboard: app/desk.py, app/service.py, the pages and ONIBench.exe, with the stand-in game and Codex of test_run.py. No sign-in, model, Steam or ONI.

With ONI_BENCH_SHOTS=<folder> the browser test leaves pictures of the pages there, to look at.
"""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'app'), str(HERE.parent / 'agent'), str(HERE)]
import test_run         # noqa: E402  sets the stand-ins
for name in 'codex', 'claude':            # never the installed ones here: they would find somebody's real sign-in
    os.environ['ONI_BENCH_' + name.upper()] = str(HERE / f'fake{name}.py')
import browser          # noqa: E402
import config           # noqa: E402
import desk             # noqa: E402
import history          # noqa: E402
import service          # noqa: E402

REHEARSAL, TRAY = HERE.parent / 'game/Rehearsal.exe', HERE.parent / 'ONIBench.exe'
SHOTS = os.environ.get('ONI_BENCH_SHOTS')
NIGHT = dict(benchmark='first-night', sets={}, prompt=None)


def quiet(folder):
    """A desk whose runner does not exist"""
    return desk.Desk(folder, Path(folder) / 'none.exe')


class DeskTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name).resolve() / 'Dashboard'
        self.desk = quiet(self.folder)

    def wrong(self, text, what, *given):
        with self.assertRaisesRegex(desk.Wrong, text):
            what(*given)

    def test_the_benchmark_and_its_official_values(self):
        night, = desk.benchmarks().values()
        self.assertEqual((night['id'], night['name'], night['tools']), ('first-night', 'First Night', 42))
        self.assertEqual(night['defaults'], dict(save='first-night', agent='codex', model='gpt-6.2-sol', effort='low', web=True, speed=3, game_seconds=599, tokens=200000, wall_minutes=30))
        self.assertTrue(night['prompt'].startswith('You are playing Oxygen Not Included'))
        got = self.desk.choices()
        self.assertEqual([(a['id'], a['problem'], a['models'][0]['id']) for a in got['agents']], [('codex', None, 'gpt-6.2-sol'), ('claude', None, 'claude-opus-5-5')])
        self.assertEqual([s['id'] for s in got['saves']], ['test1', 'first-night'])
        self.assertNotIn('path', json.dumps(got['saves']), 'no folders on the page')

    def test_settings(self):
        self.assertEqual({k for k, on in self.desk.settings['notifications'].items() if not on}, {'milestone'})
        new = self.desk.change_settings(dict(notifications=dict(milestone=True, low_disk=False)))
        self.assertTrue(new['notifications']['milestone'] and new['notifications']['attempt_completed'] and not new['notifications']['low_disk'])
        self.assertEqual(quiet(self.folder).settings, new, 'kept for the next start')
        for bad in dict(color=1), dict(notifications=dict(attempt_completed='yes')), dict(notifications=dict(other=True)), dict(low_disk_gb=-1), dict(low_disk_gb=True), dict(notifications=3):
            self.wrong('.', self.desk.change_settings, bad)
        self.assertEqual(self.desk.settings, new)
        (self.folder / 'settings.json').write_text('{"low_disk_gb": "x", "notifications": [')
        self.assertEqual(quiet(self.folder).settings, desk.SETTINGS, 'a broken file is as good as none')

    def test_presets(self):
        self.desk.save_preset(' Longer ', dict(NIGHT, sets=dict(speed=1), prompt='Build. You have {tokens} tokens.'))
        kept = quiet(self.folder).presets()['Longer']
        self.assertEqual((kept['sets']['speed'], kept['sets']['tokens'], kept['prompt']), (1, 200000, 'Build. You have {tokens} tokens.'))
        self.wrong('name', self.desk.save_preset, ' ', NIGHT)
        self.wrong('name', self.desk.save_preset, 'x' * 81, NIGHT)
        self.assertEqual(self.desk.drop_preset('Longer'), {})
        self.wrong('no such preset', self.desk.drop_preset, 'Longer')

    def test_what_a_configuration_can_be(self):
        official = desk.benchmarks()['first-night']['prompt']
        self.assertIsNone(self.desk.request(dict(NIGHT, prompt='\r\n' + official.replace('\n', '\r\n')))['prompt'], 'the official text is not a change')
        for bad in dict(benchmark='five-cots'), dict(NIGHT, sets=dict(profile='map-v1')), dict(NIGHT, sets=dict(speed='3')), dict(NIGHT, sets=dict(web=1)), dict(NIGHT, prompt=5), dict(NIGHT, other=1), []:
            self.wrong('.', self.desk.request, bad)
        for text, sets in ('web', dict(web=False)), ('speed', dict(speed=4)), ('game_seconds', dict(game_seconds=10 ** 7)), ('model', dict(model='gpt-none')), ('effort', dict(effort='most')):
            with self.subTest(sets):
                self.wrong(text, self.desk.create, 'x', dict(NIGHT, sets=sets))
        self.wrong('unknown', self.desk.create, 'x', dict(NIGHT, prompt='You have {hours} hours.'))
        self.assertEqual(self.desk.attempts, {})

    def test_a_custom_prompt_is_marked_and_kept(self):
        a = self.desk.create('Mine', dict(NIGHT, sets=dict(tokens=50000), prompt='Build three Cots with {tokens} tokens.'))
        self.assertTrue(a['custom'])
        self.assertEqual(a['prompt'], 'Build three Cots with 50,000 tokens.')
        folder = self.folder / 'attempts' / a['id']
        run = config.resolve(*config.options(self.desk.options(a['request'], folder))[1:])
        self.assertEqual((run['prompt'], run['evaluation']['cots'], run['settings']['tokens']), ('Build three Cots with {tokens} tokens.', 3, 50000))
        plain = self.desk.create('Official', NIGHT)
        self.assertFalse(plain['custom'] or (self.folder / 'attempts' / plain['id'] / 'prompt.txt').exists())
        self.assertNotIn('prompt', config.resolve('first-night', plain['request']['sets']))
        self.assertEqual({a['name'] for a in quiet(self.folder).overview()['attempts']}, {'Mine', 'Official'})

    def test_notifications(self):
        self.desk.tell('milestone', 'off at first')
        self.desk.tell('technical_failure', 'A failure', f'in {Path.home()}\\ONI-Bench and {str(Path.home()).replace(chr(92), "/")}/x')
        got = self.desk.notifications()
        self.assertEqual((got['last'], [n['text'] for n in got['items']]), (1, ['in ~\\ONI-Bench and ~/x']))
        self.assertEqual(self.desk.notifications(1)['items'], [])
        with mock.patch.object(desk.shutil, 'disk_usage', return_value=mock.Mock(free=3e9)):
            self.desk.disk(), self.desk.disk()
        self.assertEqual([n['event'] for n in self.desk.notifications(1)['items']], ['low_disk'], 'once, not at every look')
        self.desk.disk_low = False

    def test_only_an_approval_starts(self):
        a = self.desk.create('x', NIGHT)
        for given in None, False, 1, 'true':
            self.wrong('approval', self.desk.start, a['id'], given)
        self.wrong('could not be started', self.desk.start, a['id'], True)
        self.assertEqual((a['state'], (self.folder / 'attempts' / a['id'] / 'approval.txt').exists()), ('ready', False), 'and one that failed leaves no approval behind')
        self.wrong('not running', self.desk.stop, a['id'])
        self.wrong('no such attempt', self.desk.stop, 'f' * 12)

    def test_the_sentence_that_matters(self):
        for text, said in ('Config x\nBLOCKED\n  Steam does not run\n  STOP file present\n   at BenchRun.X()\n', 'Steam does not run. STOP file present'), ('a\nSTOPPED Timed out in Load\nRESTORED\n', 'Timed out in Load'), ('', ''):
            self.assertEqual(self.desk.reason(text), said)

    # ---- accounts
    def account(self, provider='codex', name='Work', **facts):
        a = self.desk.accounts.add(provider, name)
        home = Path(self.desk.accounts.get(a['id'])['home'])
        self.assertEqual(home.parent, self.desk.accounts.root / provider)
        self.say(home, **facts)
        return a['id'], home

    @staticmethod
    def say(home, **facts):
        (Path(home) / 'fake.json').write_text(json.dumps(facts))

    def test_accounts(self):
        d = self.desk.accounts
        self.assertEqual([(a['id'], a['usual'], a['threshold'], a['checked']) for a in d.all()], [('codex', True, 100, None), ('claude', True, 100, None)])
        for provider, plan in ('codex', 'plus'), ('claude', 'max'):
            with self.subTest(provider):
                key, home = self.account(provider, f'Work {provider}')
                got = d.check(key)
                self.assertEqual((got['checked']['problem'], got['checked']['plan'], [(w['name'], w['used']) for w in got['checked']['windows']], got['confirmed']), (None, plan, [('5 hours', 7), ('7 days', 11)], True))
                # Nobody else is used without a new confirmation.
                self.say(home, email='other@example.com')
                self.assertEqual((d.check(key)['checked']['problem'], d.check(key)['checked']['other']), (desk.accounts.OTHER, True))
                self.assertIsNone(d.check(key, confirm=True)['checked']['problem'])
                # The threshold holds for every window. 100 percent is allowed, more is not.
                self.say(home, email='other@example.com', week=60)
                d.limit(key, 60)
                got = d.check(key)['checked']
                self.assertEqual((got['problem'], got['full']), ('a usage window is at 60 percent', True))
                d.limit(key, 61)
                self.assertIsNone(d.check(key)['checked']['problem'])
                d.limit(key, 100)
                self.say(home, email='other@example.com', week=99.5)
                self.assertIsNone(d.check(key)['checked']['problem'])
                for bad in 0, 101, '50', None, True:
                    self.wrong('threshold', d.limit, key, bad)
                # Paid use that is possible or unknown, and no sign-in at all
                self.say(home, email='other@example.com', **(dict(credits=True) if provider == 'codex' else dict(extra=True)))
                self.assertIn('credits', d.check(key)['checked']['problem'])
                self.say(home, email=None)
                self.assertIn('not signed in', d.check(key)['checked']['problem'])
        self.say(home, email='other@example.com', key='ANTHROPIC_API_KEY')
        self.assertIn('not signed in with a Claude subscription', d.check(key)['checked']['problem'])
        self.say(home, email='other@example.com', unknown=True)
        self.assertIn('not reported', d.check(key)['checked']['problem'])
        kept = ''.join(f.read_text(encoding='utf-8') for f in self.folder.glob('*.json'))
        self.assertNotIn('example.com', kept + json.dumps(d.all()))
        self.assertNotIn(str(home), json.dumps(d.all()))
        self.wrong('name', d.add, 'codex', 'Work codex')
        self.wrong('Choose', d.add, 'other', 'x')
        self.assertIn('Accounts', d.remove(key)['folder'])
        self.assertTrue(home.is_dir(), 'the sign-in is not ours to delete')
        self.assertEqual(len(quiet(self.folder).accounts.rows), 3)
        self.wrong('usual', d.remove, 'codex')

    def test_a_program_that_does_not_answer(self):
        key, _ = self.account()
        with mock.patch.dict(os.environ, ONI_BENCH_CODEX=str(self.folder / 'none.exe')):
            got = self.desk.accounts.check(key)
        self.assertIn('did not say', got['checked']['problem'])
        self.assertFalse(got['confirmed'])

    def test_sign_in_is_that_of_the_program(self):
        for provider, words, variable in ('codex', 'fakecodex.py login', 'CODEX_HOME'), ('claude', 'fakeclaude.py auth login', 'CLAUDE_CONFIG_DIR'):
            key, home = self.account(provider, provider)
            with mock.patch.object(desk.accounts.subprocess, 'Popen') as popen, mock.patch.dict(os.environ, OPENAI_API_KEY='x', ANTHROPIC_API_KEY='x', CLAUDE_CODE_OAUTH_TOKEN='x'):
                self.desk.accounts.sign_in(key)
                self.wrong('usual', self.desk.accounts.sign_in, provider)
            (line,), how = popen.call_args
            self.assertIn(words, line)
            self.assertEqual((how['env'][variable], how['creationflags']), (str(home), subprocess.CREATE_NEW_CONSOLE))
            self.assertFalse({'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN'} & set(how['env']))

    def test_agent_and_account_of_an_attempt(self):
        key, _ = self.account('claude')
        want = dict(NIGHT, sets=dict(agent='claude', model='claude-sonnet-5-5', effort='xhigh'), account=key)
        a = self.desk.create('x', want)
        self.assertEqual(config.options(self.desk.options(a['request'], self.folder))[2]['agent'], 'claude')
        self.assertNotIn('agent=codex', ' '.join(self.desk.options(self.desk.create('y', NIGHT)['request'], self.folder)), 'the usual one goes without saying, as on the command line')
        self.assertEqual(self.desk.request(NIGHT)['account'], 'codex')
        self.assertEqual(self.desk.request(dict(NIGHT, sets=dict(agent='claude')))['account'], 'claude')
        self.wrong('another program', self.desk.create, 'x', dict(want, account='codex'))
        self.wrong('no such account', self.desk.create, 'x', dict(want, account='none'))
        self.wrong('effort', self.desk.create, 'x', dict(want, sets=dict(want['sets'], effort='extreme')))
        self.wrong('gpt-6.2-sol', self.desk.create, 'x', dict(want, sets=dict(agent='claude')))
        self.wrong('Choose', self.desk.request, dict(NIGHT, sets=dict(agent='other')))

    def test_no_start_with_a_used_up_account(self):
        key, home = self.account(week=100)
        a = self.desk.create('x', dict(NIGHT, account=key))
        with self.assertRaises(desk.Full):
            self.desk.start(a['id'], True)
        self.say(home, credits=True)
        with self.assertRaisesRegex(desk.Wrong, 'credits') as got:
            self.desk.start(a['id'], True)
        self.assertNotIsInstance(got.exception, desk.Full)
        self.assertEqual((a['state'], (self.desk.folder(a) / 'account.json').exists()), ('ready', False))
        self.say(home)
        self.wrong('could not be started', self.desk.start, a['id'], True)       # there is no runner in this test
        self.assertEqual({k: v for k, v in desk.load(self.desk.folder(a) / 'account.json').items() if k not in ('who', 'salt')}, dict(provider='codex', home=str(home), threshold=100))
        a['prompt'] += ' '
        self.wrong('has changed', self.desk.start, a['id'], True)

    def test_the_queue_by_itself(self):
        a, b, c = (self.desk.create(n, NIGHT)['id'] for n in 'abc')
        d = self.desk
        self.wrong('approval', d.enqueue, a, None)
        self.wrong('empty', d.run_queue, True)
        for key in a, b, c:
            d.enqueue(key, True)
        self.wrong('already', d.enqueue, a, True)
        self.assertEqual([i['name'] for i in d.move(c, 0)['items']], ['c', 'a', 'b'])
        self.wrong('cannot go', d.move, c, 3)
        self.assertEqual([i['name'] for i in d.leave(a)['items']], ['c', 'b'])
        self.assertEqual(d.stage(d.get(c), None), 'Waiting in the queue')
        d.run_queue(True)
        self.wrong('queue is running', d.start, a, True)
        again = quiet(self.folder)
        self.assertEqual(([i['name'] for i in again.lined()['items']], again.lined()['on'], again.lined()['why']), (['c', 'b'], False, 'ONI Bench was closed meanwhile.'), 'nothing starts by itself when the program comes back')
        # What keeps an attempt from starting stops the queue, and nothing is tried again.
        d.advance()
        for _ in range(200):
            if not d.queue['on']:
                break
            time.sleep(.1)
        d.advance()
        time.sleep(.2)
        self.assertRegex(d.lined()['why'], '^c did not start. BenchRunner.exe could not')
        self.assertEqual(([i['name'] for i in d.lined()['items']], [n['title'] for n in d.notifications()['items']]), (['c', 'b'], ['The queue is waiting']))

    def test_nothing_private_on_the_page(self):
        self.assertEqual(desk.plain('for some.body@mail.example.com with sk-abcdefghijklmnop1234 and eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.x'), 'for <private> with <private> and <private>')
        self.assertEqual(desk.plain('see C:\\Users\\some.body\\a.log, "c:\\\\users\\\\other\\\\b" and D:/Users/third/c'), 'see ~\\a.log, "~\\\\b" and ~/c')

    def test_a_process_is_more_than_its_number(self):
        p = subprocess.Popen([sys.executable, '-c', 'input()'], stdin=subprocess.PIPE)
        began = desk.since(p.pid)
        self.assertEqual(began, desk.since(p.pid))
        self.assertNotEqual(began, desk.since(os.getpid()))
        p.communicate(b'\n')
        self.assertIsNone(desk.since(p.pid))


class ServiceTest(unittest.TestCase):
    """Who gets an answer"""

    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.service = service.Service(quiet(t.name))
        self.thread = threading.Thread(target=self.service.run)
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.service.desk.stopping.set)
        self.host = f'127.0.0.1:{self.service.server_port}'

    def ask(self, path, method='GET', body=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.service.server_port, timeout=60)
        c.putrequest(method, path, skip_host=True)
        for k, v in dict(dict(Host=self.host), **({'Content-Length': str(len(body))} if body is not None else {}), **{k.replace('_', '-'): v for k, v in headers.items()}).items():
            c.putheader(k, v)
        c.endheaders(body)
        r = c.getresponse()
        out = r.status, r.read(), r.headers
        c.close()
        return out

    def test_only_with_the_key(self):
        own = dict(Cookie=f'{service.COOKIE}={self.service.key}')
        for path in '/', '/app.js', '/api/overview', '/api/choices', '/api/nothing':
            self.assertEqual(self.ask(path)[0], 401, path)
            self.assertEqual(self.ask(path, Cookie=f'{service.COOKIE}=wrong')[0], 401, path)
        self.assertEqual(self.ask('/open?key=wrong')[0], 403)
        status, _, headers = self.ask('/open?key=' + self.service.key)
        self.assertEqual((status, headers['Location']), (303, '/'))
        self.assertIn('HttpOnly; SameSite=Strict', headers['Set-Cookie'])
        self.assertEqual(self.ask(f'/open?key={self.service.key}&attempt=0123456789ab')[2]['Location'], '/#/attempt/0123456789ab')
        self.assertEqual(self.ask(f'/open?key={self.service.key}&attempt=//other.example')[2]['Location'], '/')
        status, page, headers = self.ask('/', **own)
        self.assertEqual((status, b'<title>ONI Bench</title>' in page), (200, True))
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        self.assertNotIn('unsafe', headers['Content-Security-Policy'])
        self.assertEqual(self.ask('/api/overview', Authorization='Bearer ' + self.service.key)[0], 200)
        self.assertNotIn(self.service.key.encode(), self.ask('/api/overview', **own)[1])

    def test_no_other_page_of_the_browser(self):
        own = {'Cookie': f'{service.COOKIE}={self.service.key}'}
        self.assertEqual(self.ask('/api/overview', **dict(own, Host='evil.example'))[0], 403, 'a name of somebody else for 127.0.0.1')
        body, right = b'{"low_disk_gb": 7}', {**own, 'X_ONI_Bench': '1', 'Origin': 'http://' + self.host}
        for bad in own, dict(right, Origin='https://evil.example'), dict(right, X_ONI_Bench='2'), dict(right, Cookie=''), dict(right, Host='evil.example'):
            self.assertEqual(self.ask('/api/settings', 'POST', body, **bad)[0], 403)
        self.assertEqual(self.service.desk.settings['low_disk_gb'], 5)
        self.assertEqual(self.ask('/api/settings', 'POST', body, **right)[0], 200)
        self.assertEqual(self.service.desk.settings['low_disk_gb'], 7)

    def test_what_cannot_be_done(self):
        right = {'Cookie': f'{service.COOKIE}={self.service.key}', 'X_ONI_Bench': '1'}
        for path in '/..%2fservice.py', '/../service.py', '/service.py', '/web/app.js', '/APP.JS', '/app.js/':
            self.assertEqual(self.ask(path, **right)[0], 404, path)
        for path, body, status in (('/api/settings', b'[]', 400), ('/api/settings', b'{', 400), ('/api/attempts', b'{}', 400), ('/api/overview', b'{}', 404), ('/api/attempts/0123456789ab/start', b'{"approve": true}', 400)):
            got = self.ask(path, 'POST', body, **right)
            self.assertEqual(got[0], status, path)
            self.assertIn('error', json.loads(got[1]))
        c = http.client.HTTPConnection('127.0.0.1', self.service.server_port, timeout=20)
        c.request('POST', '/api/settings', headers={**{k.replace('_', '-'): v for k, v in right.items()}, 'Content-Length': str(service.LARGEST + 1)})
        self.assertEqual(c.getresponse().status, 413)
        c.close()

    # ---- another device
    def far(self, **more):
        return dict(dict(Host='pc.tail1.ts.net', X_Forwarded_For='100.64.0.7', X_Forwarded_Proto='https', Tailscale_User_Login='Me@Example.com'), **more)

    def test_another_device(self):
        there, own = self.service.desk.remote, dict(Cookie=f'{service.COOKIE}={self.service.key}', Authorization='Bearer ' + self.service.key)
        for bad in dict(on=True), dict(host='example.com'), dict(port=80), dict(on=1), dict(users='me'), dict(other=1):
            with self.assertRaises(desk.Wrong):
                there.change(bad)
        for path in '/', '/pair.html', '/api/overview':
            self.assertEqual(self.ask(path, **self.far(), **own)[0], 403, 'off at first, and the key of this computer does not help')
        there.change(dict(on=True, host='PC.tail1.ts.net', users=['me@example.com']))
        for bad in dict(Tailscale_User_Login='other@example.com'), dict(Tailscale_User_Login=''), dict(Host='pc2.tail1.ts.net'), dict(X_Forwarded_Host='evil.example'), dict(Tailscale_Funnel_Request='?1'):
            self.assertEqual(self.ask('/', **self.far(**bad), **own)[0], 403, bad)
        self.assertEqual(self.ask('/api/overview', Host=self.host, X_Forwarded_For='1.2.3.4', **own)[0], 403, 'what was passed on is never this computer')
        status, page, _ = self.ask('/', **self.far())
        self.assertEqual((status, b'Pair this device' in page), (200, True))
        self.assertIn(b'Pair this device', self.ask('/app.js', **self.far(), **own)[1])
        self.assertEqual(self.ask('/api/overview', **self.far(), **own)[0], 401)

        # Pairing: one code, five tries, ten minutes, one device
        post = lambda path, body, **more: self.ask(path, 'POST', json.dumps(body).encode(), **{**self.far(), 'X_ONI_Bench': '1', 'Origin': 'https://pc.tail1.ts.net', **more})
        self.assertEqual(post('/pair', dict(code='AAAA-AAAA'))[0], 403, 'nobody has asked for a code')
        code = there.pair()['code']
        for _ in range(5):
            self.assertEqual(post('/pair', dict(code='AAAA-AAAA'))[0], 403)
        self.assertEqual(post('/pair', dict(code=code))[0], 403, 'too many tries')
        code = there.pair()['code']
        with mock.patch.object(service.remote.time, 'monotonic', return_value=time.monotonic() + 601):
            self.assertIsNone(there.join(code, 'x', 'me@example.com'))
        for bad in dict(Origin='https://evil.example'), dict(Origin='null'), dict(X_ONI_Bench=''), dict(Tailscale_User_Login='other@example.com'):
            self.assertEqual(post('/pair', dict(code=code), **bad)[0], 403)
        status, _, headers = post('/pair', dict(code=code.lower(), name='Phone\n<b>'))
        self.assertEqual(status, 200)
        for word in 'Secure', 'HttpOnly', 'SameSite=Strict', '__Host-':
            self.assertIn(word, headers['Set-Cookie'])
        self.assertEqual(post('/pair', dict(code=code))[0], 403, 'one device for each code')
        cookie = headers['Set-Cookie'].split(';')[0]
        kept = (self.service.desk.data / 'remote.json').read_text()
        self.assertNotIn(cookie.split('=', 1)[1], kept)

        # What a paired device can do and what it cannot
        status, answer, _ = self.ask('/api/overview', **self.far(Cookie=cookie))
        self.assertEqual((status, json.loads(answer)['here']), (200, False))
        self.assertEqual(self.ask('/api/overview', **self.far(Cookie=cookie, Tailscale_User_Login='other@example.com'))[0], 403)
        self.assertEqual(self.ask('/api/overview', Host=self.host, Cookie=cookie)[0], 401)
        self.assertEqual(self.ask('/api/remote', **self.far(Cookie=cookie))[0], 403)
        self.assertEqual(post('/api/settings', dict(low_disk_gb=9), Cookie=cookie)[0], 200)
        self.assertEqual(post('/api/settings', dict(low_disk_gb=9), Cookie=cookie, Origin='https://evil.example')[0], 403)
        with mock.patch.object(self.service.desk, 'browse') as browse:
            self.assertEqual(post('/api/saves/browse', {}, Cookie=cookie)[0], 403)
            browse.assert_not_called()
        for path in 'saves', 'accounts', 'accounts/codex/signin', 'accounts/codex/confirm', 'accounts/codex/threshold', 'accounts/codex/remove', 'remote', 'remote/pair', 'remote/drop', 'shutdown':
            self.assertEqual(post('/api/' + path, {}, Cookie=cookie)[0], 403, path)
        self.assertFalse(self.service.desk.stopping.is_set())
        there.drop(there.shown()['devices'][0]['id'])
        self.assertEqual(self.ask('/api/overview', **self.far(Cookie=cookie))[0], 401)

    def picks(self, code):
        """A stand-in for app/picker.py: no window in a test"""
        started = mock.patch.object(desk, 'PICKER', [sys.executable, '-B', '-c', code])
        started.start()
        self.addCleanup(started.stop)

    def test_the_file_window(self):
        own = dict(Cookie=f'{service.COOKIE}={self.service.key}', X_ONI_Bench='1')
        ask = lambda **more: (lambda got: (got[0], json.loads(got[1])))(self.ask('/api/saves/browse', 'POST', b'{}', **dict(own, **more)))
        with mock.patch.object(desk.saves, 'register') as register:
            path = 'C:\\Saves of \u00d6\u4e2d\\my colony.sav'
            self.picks(f'import json; print(json.dumps({path!r}))')
            self.assertEqual(ask(), (200, dict(file=path)))
            self.assertEqual(ask(Origin='https://evil.example')[0], 403)
            self.assertEqual(self.ask('/api/saves/browse', **own)[0], 404, 'a GET opens nothing')
            self.picks('print("null")')
            self.assertEqual(ask(), (200, dict(file=None)), 'Cancel')
            self.picks('raise SystemExit("no window")')
            with mock.patch('sys.stderr'):
                self.assertIn('by hand', ask()[1]['error'])
            self.picks('import time; time.sleep(60)')
            with mock.patch.object(desk, 'PICKING', 1.5):
                answers = []
                first = threading.Thread(target=lambda: answers.append(ask()))
                first.start()
                while not self.service.desk.browsing.locked():
                    time.sleep(.01)
                self.assertIn('open already', ask()[1]['error'])
                self.assertEqual(self.ask('/api/overview', **own)[0], 200, 'the dashboard goes on meanwhile')
                first.join(20)
            self.assertIn('too long', answers[0][1]['error'])
            self.assertFalse(self.service.desk.browsing.locked())
            register.assert_not_called()

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_browse_on_the_page(self):
        value = 'document.querySelector(".browse input").value'
        with mock.patch.object(desk.saves, 'register') as register, mock.patch.object(self.service.desk, 'setup', return_value=[]), \
                browser.Page(f'http://{self.host}/open?key={self.service.key}') as page:
            page.press('Settings')
            page.until('document.querySelector(".browse")')
            page.write('.browse input', 'C:\\by hand.sav')
            self.picks('print("null")')
            page.press('Browse\u2026')
            page.until('!document.querySelector(".browse button").disabled')
            self.assertEqual(page.run(value), 'C:\\by hand.sav', 'Cancel leaves it')
            self.picks(r"""print('"C:\\\\a folder\\\\my colony.sav"')""")
            page.press('Browse\u2026')
            page.until(value + '.includes("colony")')
            self.assertEqual(page.run(value), 'C:\\a folder\\my colony.sav')
            if SHOTS:
                page.shot(Path(SHOTS) / 'browse.png')
            page.size(420, 860)
            if SHOTS:
                page.shot(Path(SHOTS) / 'browse-narrow.png')
            self.assertLessEqual(page.run('document.documentElement.scrollWidth'), 420)
            self.assertEqual((register.call_count, page.said), (0, []))

    def test_this_computer_only(self):
        self.assertEqual(self.service.server_address[0], '127.0.0.1')


class Program:
    """service.py in a process of its own, as the tray starts it"""

    def __init__(self, test, scenario):
        self.data = test.room / 'Dashboard'
        env = dict(os.environ, RUN_REHEARSAL=str(test.room), RUN_STANDIN=str(HERE / 'standin.py'), RUN_SCENARIO=scenario)
        self.p = subprocess.Popen([sys.executable, '-B', str(HERE.parent / 'app/service.py'), '--data', str(self.data), '--runner', str(REHEARSAL)], env=env, stdin=subprocess.DEVNULL, creationflags=desk.QUIET)
        test.addCleanup(self.clear)
        test.addCleanup(self.kill)
        end = time.monotonic() + 20
        while True:
            self.note = desk.load(self.data / 'service.json')
            if self.note and self.note['pid'] == self.p.pid:
                break
            if time.monotonic() > end or self.p.poll() is not None:
                raise AssertionError('the service did not start')
            time.sleep(.05)

    def kill(self):
        self.p.kill()
        self.p.wait()

    def clear(self):
        """Ends what a test has left running. A hold would keep it for ever."""
        left = [a for a in map(desk.load, (self.data / 'attempts').glob('*/attempt.json')) if a and a['state'] == 'running' and desk.since(a['pid']) == a['since']]
        for a in left:
            (self.data / 'attempts' / a['id'] / 'STOP').write_text('stop')
        end = time.monotonic() + 60
        while time.monotonic() < end and any(desk.since(a['pid']) == a['since'] for a in left):
            time.sleep(.1)

    def ask(self, path, body=None, status=200):
        c = http.client.HTTPConnection('127.0.0.1', self.note['port'], timeout=120)
        c.request('GET' if body is None else 'POST', '/api/' + path, None if body is None else json.dumps(body), {'Authorization': 'Bearer ' + self.note['key'], 'X-ONI-Bench': '1'})
        r = c.getresponse()
        value = json.loads(r.read())
        c.close()
        if r.status != status:
            raise AssertionError(f'{path}: {r.status} {value}')
        return value

    def until(self, key, true, seconds=100):
        end = time.monotonic() + seconds
        while True:
            a = self.ask('attempts/' + key)
            if true(a):
                return a
            if time.monotonic() > end:
                raise AssertionError(f'{a}\n{(self.data / "attempts" / key / "runner.log").read_text(errors="replace")}')
            time.sleep(.1)


class PlayTest(test_run.RunTest):
    """Whole attempts from the dashboard"""
    test_rehearsal = test_trial = test_limits_and_early_ends = None

    def setUp(self):
        super().setUp()
        (self.room / 'pilot/start-approval.txt').unlink()           # the one of the command line has no part in this

    def test_from_the_form_to_the_result(self):
        p = Program(self, 'fn_success')
        a = p.ask('attempts', dict(name='Night one', request=NIGHT))
        self.assertEqual((a['state'], a['stage']), ('ready', 'Waiting for approval'))
        self.assertEqual(p.ask(f'attempts/{a["id"]}/preflight', {})['problems'], [])
        p.ask(f'attempts/{a["id"]}/start', {}, 400)
        self.assertEqual(p.ask(f'attempts/{a["id"]}/start', dict(approve=True))['state'], 'running')
        p.ask(f'attempts/{a["id"]}/start', dict(approve=True), 400)
        over = p.until(a['id'], lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['outcome']['reason'], over['dirty'], over['problem']), ('success', 'barracks_completed', False, None))
        result = over['result']
        self.assertGreater(min(result[k] for k in ('tokens', 'calls', 'model_replies', 'simulated_seconds', 'wall_seconds')), 0, result)
        told = p.ask('notifications')['items']
        self.assertEqual([(n['event'], n['title'], n['attempt']) for n in told], [('attempt_completed', 'Night one: success', a['id'])])

        # The activity is the history of the attempt.
        got = p.ask(f'attempts/{a["id"]}/activity')
        folder = p.data / 'attempts' / a['id']
        session = Path((folder / 'session').read_text(encoding='utf-8-sig'))
        whole, _ = history.lines(session)
        self.assertEqual([e['seq'] for e in got['events']], [e['seq'] for e in whole])
        self.assertEqual(p.ask(f'attempts/{a["id"]}/activity?after={whole[-2]["seq"]}')['events'], [whole[-1]])
        version = next(e for e in whole if e['event'] == 'file_version')
        self.assertIn('text', p.ask(f'attempts/{a["id"]}/activity/{version["seq"]}'))

        # The approval was for this one attempt. The name of the attempt, the dashboard and its folder are nowhere near the agent.
        self.assertFalse((folder / 'approval.txt').exists())
        self.assertIn('APPROVED', (folder / 'approval.used').read_text())
        again = subprocess.run([str(REHEARSAL), 'attend', 'trial', '--config', 'first-night', '--operator', str(folder)], cwd=p.data, capture_output=True, text=True,
                               env=dict(os.environ, RUN_REHEARSAL=str(self.room), RUN_STANDIN=str(HERE / 'standin.py'), RUN_SCENARIO='fn_success'))
        self.assertNotEqual(again.returncode, 0)
        self.assertIn('not approved (dashboard)', again.stdout + again.stderr)
        shown = (session / 'model.json').read_text(encoding='utf-8')
        for private in 'Night one', a['id'], 'Dashboard', p.note['key'], str(p.note['port']):
            self.assertNotIn(private, shown)
        self.assertNotIn(p.note['key'], ''.join(f.read_text(encoding='utf-8', errors='replace') for f in session.rglob('*') if f.is_file()))

    def test_an_attempt_outlives_the_program(self):
        p = Program(self, 'fn_stop')
        a = p.ask('attempts', dict(name='Long', request=dict(NIGHT, prompt='Just wait.')))
        p.ask(f'attempts/{a["id"]}/start', dict(approve=True))
        p.until(a['id'], lambda a: a['stage'] == 'Simulating')
        other = p.ask('attempts', dict(name='Other', request=NIGHT))
        p.ask(f'attempts/{other["id"]}/start', dict(approve=True), 400)
        second = subprocess.run([sys.executable, '-B', str(HERE.parent / 'app/service.py'), '--data', str(p.data)], capture_output=True, timeout=30)
        self.assertEqual(second.returncode, 3, 'one at a time')
        p.kill()

        p = Program(self, 'fn_stop')
        now = p.ask('attempts/' + a['id'])
        self.assertEqual((now['state'], now['custom'], now['prompt']), ('running', True, 'Just wait.'))
        self.assertTrue(0 < now['budget']['simulation_seconds_remaining'] <= 599)
        self.assertTrue(p.ask(f'attempts/{a["id"]}/stop', {})['stopping'])
        over = p.until(a['id'], lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['outcome']['reason'], over['dirty']), ('stopped', 'operator_abort', False))
        session = Path((p.data / 'attempts' / a['id'] / 'session').read_text(encoding='utf-8-sig'))
        result = json.loads((session / 'result.json').read_text())
        self.assertTrue(result['custom_prompt'])
        self.assertIn('Just wait.', (session / 'model.json').read_text(encoding='utf-8'))
        self.assertNotIn('valid Barracks', (session / 'model.json').read_text(encoding='utf-8'))

    def test_a_technical_failure(self):
        p = Program(self, 'fn_orders')
        a = p.ask('attempts', dict(name='Bad start', request=NIGHT))
        p.ask(f'attempts/{a["id"]}/start', dict(approve=True))
        over = p.until(a['id'], lambda a: a['state'] == 'over')
        self.assertEqual(over['outcome']['outcome'], 'invalid')
        told, = p.ask('notifications')['items']
        self.assertEqual((told['event'], told['title']), ('technical_failure', 'Bad start: technical failure'))
        self.assertNotIn(str(Path.home()).lower(), json.dumps(over).lower().replace('\\\\', '\\'))

    # ---- accounts, holds and the queue
    def account(self, p, provider='codex', **facts):
        key = p.ask('accounts', dict(provider=provider, name=f'My {provider}'))['id']
        home = Path(next(a['home'] for a in desk.load(p.data / 'accounts.json') if a['id'] == key))
        DeskTest.say(home, **facts)
        return key, home

    def begin(self, p, name='x', **request):
        a = p.ask('attempts', dict(name=name, request=dict(NIGHT, **request)))
        p.ask(f'attempts/{a["id"]}/start', dict(approve=True))
        return a['id']

    @staticmethod
    def where(p, key):
        return Path(p.data.joinpath('attempts', key, 'session').read_text(encoding='utf-8-sig'))

    def of(self, p, key):
        """(session, history, everything that is kept of the run as one text). Only for one that is over"""
        session = self.where(p, key)
        return session, history.lines(session)[0], ''.join(f.read_text(encoding='utf-8', errors='replace') for f in session.rglob('*') if f.is_file())

    def test_a_hold_inside_an_advance(self):
        p = Program(self, 'fn_deadline')
        account, home = self.account(p)
        p.ask(f'accounts/{account}/threshold', dict(threshold=80))
        key = self.begin(p, account=account)
        p.until(key, lambda a: a['stage'] == 'Simulating' and a['clock'] > 100)
        DeskTest.say(home, week=80)
        held = p.until(key, lambda a: a['hold'])
        self.assertEqual((held['hold']['why'], held['hold']['resuming'], held['hold']['looked']), ('a usage window is at 80 percent', False, None))
        time.sleep(1)
        first = p.until(key, lambda a: a['stage'] == 'On hold, waiting for you')
        p.kill()                    # Nothing depends on the dashboard, and it does not resume when it comes back.
        time.sleep(2)
        p = Program(self, 'fn_deadline')
        then = p.ask('attempts/' + key)
        self.assertEqual((then['clock'], then['budget'], then['stage']), (first['clock'], first['budget'], first['stage']), 'neither clock runs')
        self.assertGreater(then['budget']['simulation_seconds_remaining'], 0)

        # The usage window has begun anew, and still nothing happens. The operator's word is what counts, and only while the account is in order.
        DeskTest.say(home, week=1, email='other@example.com')
        time.sleep(1)
        self.assertEqual(p.ask('attempts/' + key)['stage'], 'On hold, waiting for you')
        p.ask(f'attempts/{key}/resume', {})
        still = p.until(key, lambda a: a['hold']['looked'])
        self.assertEqual((still['hold']['why'], still['clock']), ('it is not the account that was checked', first['clock']))
        DeskTest.say(home, week=79)
        p.ask(f'attempts/{key}/resume', {})
        p.until(key, lambda a: not a['hold'])
        p.ask(f'attempts/{key}/resume', {}, 400)
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['outcome']['reason'], over['hold']), ('failure', 'simulation_deadline', None))
        self.assertEqual([n['event'] for n in p.ask('notifications')['items']], ['usage_hold', 'attempt_completed'])

        session, events, everything = self.of(p, key)
        calls = [e['tool'] for e in events if e['event'] == 'tool_call']
        self.assertEqual(calls.count('advance'), 2, 'the call that was held is carried out once')
        waits = [e['elapsed'] for e in events if e['event'] == 'interval']
        self.assertAlmostEqual(sum(waits), 599, delta=.5)
        result = json.loads((session / 'result.json').read_text())
        real = time.time() - session.stat().st_ctime
        self.assertLess(result['wall_seconds'], real - 4)
        self.assertLess(result['turns'][0]['durationMs'] if 'turns' in result else 0, 1000 * (real - 4))
        self.nothing_of_the_account(session, events, everything)

    def nothing_of_the_account(self, session, events, everything):
        for word in 'example.com', 'Accounts\\', 'usedPercent', 'usageLimitExceeded', 'rateLimits', 'usage window', 'ONI_BENCH_DESK':
            self.assertNotIn(word, everything)
        self.assertFalse([f.name for f in session.rglob('*') if 'hold' in f.name.lower() or 'account.json' == f.name])
        self.assertNotRegex(json.dumps(events).lower(), 'on hold|allowance|subscription|resume')

    def test_a_refused_request_and_a_cancel(self):
        for provider, model in ('codex', 'gpt-6.2-sol'), ('claude', 'claude-sonnet-5-5'):
            with self.subTest(provider):
                p = Program(self, 'fn_success')
                account, home = self.account(p, provider)
                key = self.begin(p, account=account, sets=dict(agent=provider, model=model))
                p.until(key, lambda a: a['stage'] == 'Simulating')
                DeskTest.say(home, exhausted=True)
                held = p.until(key, lambda a: a['hold'])
                DeskTest.say(home)
                p.ask(f'attempts/{key}/resume', {})
                over = p.until(key, lambda a: a['state'] == 'over')
                self.assertEqual((held['hold']['kind'], over['outcome']['outcome']), ('allowance', 'success'), over)
                session, events, everything = self.of(p, key)
                self.nothing_of_the_account(session, events, everything)
                shown = json.loads((session / 'model.json').read_text(encoding='utf-8'))
                self.assertIn('Continue.', json.dumps(shown[-1]))
                self.assertGreater(len(json.dumps(shown[-1])), len(json.dumps(shown[-3])), 'the same conversation')
                p.kill()
        p = Program(self, 'fn_deadline')
        account, home = next((a['id'], home) for a in p.ask('overview')['accounts'] if a['provider'] == 'claude' and not a['usual'])
        key = self.begin(p, account=account, sets=dict(agent='claude', model='claude-opus-5-5'))
        p.until(key, lambda a: a['stage'] == 'Simulating')
        DeskTest.say(home, exhausted=True, used=100)
        p.until(key, lambda a: a['stage'] == 'On hold, waiting for you')
        p.ask(f'attempts/{key}/stop', {})
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['outcome']['reason'], over['decision']), ('stopped', 'operator_abort', None))

    def test_the_queue(self):
        p = Program(self, 'fn_success')
        account, home = self.account(p)
        keys = [p.ask('attempts', dict(name=n, request=dict(NIGHT, account=account)))['id'] for n in ('one', 'two', 'three')]
        for key in keys:
            p.ask('queue/add', dict(id=key, approve=True))
        self.assertFalse(p.ask('overview')['active'], 'not before the operator says so')
        p.ask('queue', dict(on=True))
        p.until(keys[0], lambda a: a['state'] == 'running')
        self.assertEqual([i['name'] for i in p.ask('overview')['queue']['items']], ['two', 'three'])
        p.until(keys[1], lambda a: a['state'] == 'running')
        self.assertEqual(p.ask('attempts/' + keys[0])['outcome']['outcome'], 'success')
        DeskTest.say(home, exhausted=True, used=100)
        p.until(keys[1], lambda a: a['stage'] == 'On hold, waiting for you')
        time.sleep(1.5)
        self.assertEqual(p.ask('attempts/' + keys[2])['stage'], 'Waiting in the queue', 'the hold is for all')
        DeskTest.say(home)
        p.ask(f'attempts/{keys[1]}/resume', {})
        p.until(keys[1], lambda a: a['stage'] != 'On hold, waiting for you' and not a['hold'])
        p.until(keys[2], lambda a: a['state'] == 'running')
        p.ask(f'attempts/{keys[2]}/stop', {})
        p.until(keys[2], lambda a: a['state'] == 'over')
        line = p.ask('overview')['queue']
        self.assertEqual((line['on'], line['why'], line['items']), (False, 'You stopped three.', []))
        last = p.ask('attempts', dict(name='four', request=dict(NIGHT, account=account)))['id']
        p.ask('queue/add', dict(id=last, approve=True))
        p.ask('queue', dict(on=True))
        p.until(last, lambda a: a['state'] == 'over')
        told = [(n['event'], n['title']) for n in p.ask('notifications')['items']]
        self.assertEqual(told[-2:], [('attempt_completed', 'four: success'), ('queue_completed', 'The queue is done')])
        self.assertEqual([e for e, _ in told], ['attempt_completed', 'usage_hold', 'attempt_completed', 'attempt_completed', 'attempt_completed', 'queue_completed'])

    def test_after_a_technical_failure(self):
        p = Program(self, 'fn_orders')
        first, second = (p.ask('attempts', dict(name=n, request=NIGHT))['id'] for n in ('one', 'two'))
        for key in first, second:
            p.ask('queue/add', dict(id=key, approve=True))
        p.ask('queue', dict(on=True))
        over = p.until(first, lambda a: a['state'] == 'over')
        self.assertEqual((over['decision'], over['outcome']['outcome']), ('open', 'invalid'))
        self.assertTrue(over['resumable'] and over['problem'])
        time.sleep(1.5)
        line = p.ask('overview')['queue']
        self.assertEqual((line['on'], line['why'], line['decision'], [i['id'] for i in line['items']]), (False, 'one ended with a technical failure.', first, [second]))
        p.ask('queue', dict(on=True), 400)
        p.ask(f'attempts/{first}/resume', {}, 400)
        p.ask(f'attempts/{first}/restart', {}, 400)
        self.assertIn('BenchRunner' if 'BenchRunner' in p.ask(f'attempts/{first}/diagnostics')['text'] else 'Session', p.ask(f'attempts/{first}/diagnostics')['text'])
        new = p.ask(f'attempts/{first}/restart', dict(approve=True))
        self.assertEqual((new['name'], new['after'], new['state'], p.ask('attempts/' + first)['next']), ('one', first, 'running', new['id']))
        self.assertNotEqual(new['id'], first)
        p.until(new['id'], lambda a: a['state'] == 'over')
        self.assertNotEqual(self.of(p, first)[0], self.of(p, new['id'])[0], 'a new session with a workspace of its own')
        self.assertEqual(p.ask(f'attempts/{new["id"]}/cancel', {})['decision'], 'cancelled')
        p.ask(f'attempts/{new["id"]}/cancel', {}, 400)
        p.ask('queue', dict(on=True))
        p.until(second, lambda a: a['state'] == 'over')
        _, events, _ = self.of(p, second)
        self.assertNotIn(p.ask('attempts/' + second)['problem'], json.dumps(events))

    @unittest.skipUnless(TRAY.is_file(), 'game/build.ps1 makes ONIBench.exe')
    def test_the_tray_program_finds_it(self):
        def tray(what, data):
            done = subprocess.run([str(TRAY), what, '--data', str(data)], capture_output=True, encoding='utf-8', timeout=30)
            return done.returncode, json.loads(done.stdout)
        p = Program(self, 'fn_stop')
        self.assertEqual(tray('--status', self.room), (1, None))
        code, state = tray('--status', p.data)
        self.assertEqual((code, state['status'], state['active']), (0, 'No attempt is running', None))
        self.assertEqual(tray('--quit', p.data), (0, dict(running=False)))
        self.assertEqual(p.p.wait(20), 0)
        self.assertFalse((p.data / 'service.json').exists())

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_the_pages(self):
        p = Program(self, 'fn_success')
        p.ask('setup')
        with browser.Page(f'http://127.0.0.1:{p.note["port"]}/open?key={p.note["key"]}') as page:
            def shot(name):
                if SHOTS:
                    page.shot(Path(SHOTS) / (name + '.png'))
            page.until('document.querySelector(".empty")')
            self.assertNotIn('key=', page.run('location.href'))
            shot('home-empty')
            page.press('New benchmark', '.empty')
            page.until('document.querySelector("form")')
            self.assertEqual(page.run('document.querySelectorAll(".changed:not([hidden])").length'), 0)
            self.assertTrue(page.run('document.querySelector("form input[type=checkbox]").disabled'), 'First Night needs web access')
            shot('new')
            page.write('textarea', page.run('document.querySelector("textarea").value') + '\n\nBe quick. <img src=x onerror=alert(1)>')
            page.write('aside input', 'Quick')
            page.press('Save as preset')
            page.until('[...document.querySelectorAll("aside option")].some(o => o.value === "Quick")')
            self.assertIn('custom experiment', page.text('form'))
            page.size(1280, 900, dark=True)
            shot('new-custom-dark')
            page.size(1280, 900)
            page.write('form input[maxlength]', 'Night <b>one</b>')
            page.press('Create attempt')
            page.until('document.querySelector(".note.good")')
            self.assertTrue(page.run('[...document.querySelectorAll("button")].find(b => b.innerText === "Start the live attempt").disabled'))
            shot('approve')
            page.press('I approve this one live attempt with the settings and the prompt below')
            page.press('Start the live attempt')
            page.until('document.querySelector(".activity > li") && document.querySelector(".budgets")', 60)
            shot('running')
            page.until('document.querySelector("dl.figures")', 60)
            page.until('document.querySelector(".toast")')
            self.assertIn('Barracks completed', page.text())
            self.assertIn('Night <b>one</b>', page.text('h1'))
            page.until('document.querySelector(".activity .e-outcome")')
            page.run('document.querySelector(".e-tool_call > .line").click()')
            page.until('document.querySelector(".activity pre:not([hidden])").textContent.includes("answer")')
            shot('over')
            page.press('Home')
            page.until('document.querySelector("table.runs")')
            self.assertIn('Success', page.text('table'))
            shot('home')
            page.size(1280, 900, dark=True)
            shot('home-dark')
            page.press('Settings')
            page.until('document.querySelectorAll(".setup .mark").length > 3 && document.querySelectorAll(".checks label").length === 7', 60)
            shot('settings-dark')
            page.size(420, 860)
            shot('settings-narrow')
            page.write('#theme', 'dark')
            self.assertEqual(page.run('getComputedStyle(document.body).backgroundColor'), 'rgb(20, 24, 27)', 'chosen, although the system is light')
            page.go(f'http://127.0.0.1:{p.note["port"]}/')
            self.assertEqual(page.run('document.documentElement.dataset.theme'), 'dark', 'remembered')
            self.assertEqual(page.run('document.querySelectorAll("img").length'), 0, 'a prompt is text')
            self.assertLessEqual(page.run('document.documentElement.scrollWidth'), 420)
            self.assertEqual(page.said, [])
            self.assertEqual({re.match(r'\w+://[^/]*', u)[0] for u in page.requests if not u.startswith('data:') and u != 'about:blank'}, {f'http://127.0.0.1:{p.note["port"]}'}, 'nothing from elsewhere')

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_the_pages_for_accounts_holds_and_failures(self):
        p = Program(self, 'fn_success')
        account, home = self.account(p, 'claude', used=34, week=62)
        self.account(p, 'codex', credits=True)
        with browser.Page(f'http://127.0.0.1:{p.note["port"]}/open?key={p.note["key"]}') as page:
            def shot(name):
                if SHOTS:
                    page.shot(Path(SHOTS) / (name + '.png'))
            page.press('Accounts')
            page.until('document.querySelectorAll("main .card").length === 5')
            page.run('document.querySelectorAll("main .card .buttons button").forEach(b => { if (b.innerText === "Check") b.click(); })')
            page.until('document.querySelectorAll(".windows").length === 4', 30)
            page.write('input[aria-label="Threshold for My claude"]', '80')
            page.run('document.querySelector(\'input[aria-label="Threshold for My claude"]\').dispatchEvent(new Event("change", {bubbles: true}))')
            page.run('document.activeElement.blur()')
            page.until('document.querySelector(".windows u")')
            self.assertIn('paid credits', page.text())
            shot('accounts')
            page.press('New benchmark')
            page.until('document.querySelector("form")')
            page.write('form fieldset:nth-of-type(2) select', 'claude')
            self.assertEqual(page.run('[...document.querySelectorAll("form fieldset:nth-of-type(2) select")].map(s => s.value)'), ['claude', 'claude', 'claude-opus-5-5', 'low'])
            page.write('form fieldset:nth-of-type(2) .field:nth-of-type(2) select', account)
            page.write('form input[maxlength]', 'Night with Claude')
            page.until('document.querySelector("form .windows")')
            shot('new-claude')
            page.press('Create attempt')
            page.until('document.querySelector(".note.good")', 60)
            shot('approve-claude')
            page.press('I approve this one live attempt with the settings and the prompt below')
            page.press('Add to the queue')
            page.until('[...document.querySelectorAll("h2")].some(h => h.innerText === "In the queue")')
            other = p.ask('attempts', dict(name='The next one', request=NIGHT))['id']
            p.ask('queue/add', dict(id=other, approve=True))
            page.press('Home')
            page.until('document.querySelectorAll(".queue li").length === 2')
            shot('queue')
            page.press('Start the queue')
            page.until('document.querySelector(".card.running")', 60)
            key = p.ask('overview')['active']['id']
            p.until(key, lambda a: a['stage'] == 'Simulating')
            DeskTest.say(home, exhausted=True, used=80)
            page.press('Open')
            page.until('[...document.querySelectorAll("h2")].some(h => h.innerText === "On hold")', 60)
            page.until('document.querySelector(".toast")')
            shot('hold')
            page.press('Resume')
            page.until('document.body.innerText.includes("Looked at again")', 30)
            page.size(1280, 900, dark=True)
            shot('hold-dark')
            page.press('Cancel the attempt')
            page.press('Stop the attempt')
            page.until('document.querySelector("dl.figures")', 60)
            page.press('Home')
            page.until('document.body.innerText.includes("You stopped Night with Claude.")')
            shot('queue-waiting-dark')
            page.press('Settings')
            page.until('document.querySelector(".devices")')
            p.ask('remote', dict(on=True, host='my-pc.tail1234.ts.net', users=['me@example.com']))
            page.run('[...document.querySelectorAll("button")].find(b => b.innerText === "Refresh").click()')
            page.until('document.querySelector("input[placeholder^=my-pc]").value')
            page.press('Pair a device')
            page.until('document.querySelector(".code")')
            page.run('document.querySelector(".code").scrollIntoView({block: "center"})')
            shot('remote-dark')
            page.until('document.querySelectorAll(".setup .mark").length > 3', 60)          # so that no program is left in the folder
            self.assertEqual(page.said, [])

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_the_page_after_a_technical_failure(self):
        p = Program(self, 'fn_orders')
        key = self.begin(p, 'Bad start')
        p.until(key, lambda a: a['state'] == 'over')
        with browser.Page(f'http://127.0.0.1:{p.note["port"]}/open?key={p.note["key"]}') as page:
            page.press('Decide what happens now')
            page.until('[...document.querySelectorAll("button")].some(b => b.innerText === "Restart")')
            self.assertEqual(page.run('["Resume", "Restart", "Cancel"].map(t => [...document.querySelectorAll("button")].find(b => b.innerText === t).disabled)'), [True, True, False])
            page.press('What BenchRunner printed')
            page.until('document.querySelector("details pre").innerText.length > 20')
            if SHOTS:
                page.shot(Path(SHOTS) / 'failure.png')
            page.press('Cancel')
            page.until('![...document.querySelectorAll("button")].some(b => b.innerText === "Restart")')
            self.assertEqual((p.ask('attempts/' + key)['decision'], page.said), ('cancelled', []))


if __name__ == '__main__':
    unittest.main()
