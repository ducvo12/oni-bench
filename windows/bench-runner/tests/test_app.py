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
        self.folder = Path(t.name).resolve()
        self.desk = quiet(self.folder)

    def wrong(self, text, what, *given):
        with self.assertRaisesRegex(desk.Wrong, text):
            what(*given)

    def test_the_benchmark_and_its_official_values(self):
        night, = desk.benchmarks().values()
        self.assertEqual((night['id'], night['name'], night['tools']), ('first-night', 'First Night', 42))
        self.assertEqual(night['defaults'], dict(save='first-night', model='gpt-6.2-sol', effort='low', web=True, speed=3, game_seconds=599, tokens=200000, wall_minutes=30))
        self.assertTrue(night['prompt'].startswith('You are playing Oxygen Not Included'))
        got = self.desk.choices()
        self.assertEqual((got['problem'], got['models'][0]['id'], [s['id'] for s in got['saves']]), (None, 'gpt-6.2-sol', ['test1', 'first-night']))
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

    def test_this_computer_only(self):
        self.assertEqual(self.service.server_address[0], '127.0.0.1')


class Program:
    """service.py in a process of its own, as the tray starts it"""

    def __init__(self, test, scenario):
        self.data = test.room / 'Dashboard'
        env = dict(os.environ, RUN_REHEARSAL=str(test.room), RUN_STANDIN=str(HERE / 'standin.py'), RUN_SCENARIO=scenario)
        self.p = subprocess.Popen([sys.executable, '-B', str(HERE.parent / 'app/service.py'), '--data', str(self.data), '--runner', str(REHEARSAL)], env=env, stdin=subprocess.DEVNULL, creationflags=desk.QUIET)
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


if __name__ == '__main__':
    unittest.main()
