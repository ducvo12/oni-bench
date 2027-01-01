"""What the dashboard knows and does: settings, presets, attempts and notifications. service.py puts it on a local web page, and ONIBench.exe starts that.

Every attempt is played by game/BenchRunner.exe, the same program as on the command line, in a process of its own. It does not notice when a browser, the tray or this program goes away.
When this program comes back it finds the attempt by its process and goes on showing it.

Everything here is for the operator and stays on this computer, in ~/ONI-Bench/Dashboard:

    settings.json, presets.json, accounts.json, queue.json, remote.json
    attempts/<id>/attempt.json      what was asked for, and how far it is
                  prompt.txt        only for a prompt that the operator has changed
                  approval.txt      written when the operator approves the start, used up by BenchRunner.exe
                  account.json      the account for it, see agent/guarded.py. hold.json and resume are the pause when its included usage is up or its provider fails
                  inspect           manual or auto: does each advance wait for the operator? advance.json and continue are such a wait, see game/Watcher.cs
                  session           the folder of the run in ~/ONI-Bench/BenchRunnerLogs, written by BenchRunner.exe
                  runner.log, STOP

Deleting an attempt takes its folder here and that of the run. Nothing else ever deletes one.

The agent never sees any of it. Its own files are in the folder workspace of the session.

Attempts run one at a time. The queue starts the next one only after an ordinary end: success, failure, surrender or a budget that ran out. After a technical failure, a stop by the operator
or anything that keeps the next attempt from starting, it waits for the operator, and nothing is ever tried again by itself.
"""
from collections import deque, namedtuple
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'agent'))
import claude           # noqa: E402
import codex            # noqa: E402
import config           # noqa: E402
import contestant       # noqa: E402
import ending           # noqa: E402
import history          # noqa: E402
import saves            # noqa: E402
import accounts         # noqa: E402
import exports          # noqa: E402
import remote           # noqa: E402
import viewer           # noqa: E402

DATA = Path.home() / 'ONI-Bench/Dashboard'
RUNNER = HERE.parent / 'game/BenchRunner.exe'
SETS = 'save', 'agent', 'model', 'effort', 'web', 'speed', 'game_seconds', 'tokens', 'wall_minutes'      # what the form can change. The profile and the objective belong to the benchmark
EVENTS = dict(attempt_completed=True, queue_completed=True, technical_failure=True, usage_hold=True, waiting_advance=True, low_disk=True, milestone=False)       # and whether they are on at first
SETTINGS = dict(notifications=EVENTS, low_disk_gb=5)
QUIET = subprocess.CREATE_NO_WINDOW
PICKER, PICKING = [sys.executable, '-B', str(HERE / 'picker.py')], 240          # seconds. A browser gives up on an answer after five minutes
KINDS = dict(config.KEYS, agent=str)
PRIVATE = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b(?:sk|sess|rt)-[\w-]{12,}|\beyJ[\w.-]{20,}')      # mail addresses, keys and tokens, should a program ever print one
INSPECT = 'auto', 'manual'
TOGETHER = 8                # attempts that are compared or in one replay. There are as many colours
Download = namedtuple('Download', 'name kind data')
# After an end there is nothing to go on with: the programs keep no conversation, and what a save brings back has other numbers than the agent knows.
NO_RESUME = 'This attempt cannot be resumed. {} {}'
GONE = 'The conversation of the agent ended with its program, and nothing can prove that a loaded save would have the same objects, orders and alerts that it knew.'
WORDS = dict(barracks_completed='Barracks completed', duplicant_death='A duplicant died', simulation_deadline='The simulated time ran out', surrendered='The agent surrendered',
             budget_exceeded='A budget ran out', contestant_exit='The agent stopped by itself', start_check='The colony cannot be evaluated', evaluator_failure='The evaluation failed',
             contestant_crashed='The agent program crashed', infrastructure_failure='A technical failure', subscription_guard='The usage guard stopped it', operator_abort='Stopped by the operator')


class Wrong(Exception):
    """Something that the operator can read and correct"""


class Full(Wrong):
    """The included usage of the account is up."""


def need(ok, why):
    if not ok:
        raise Wrong(why)


# ---- processes and files

class Kernel:
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.OpenProcess.restype = wintypes.HANDLE
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    api.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
    api.CloseHandle.argtypes = [wintypes.HANDLE]


def since(pid):
    """When the process began, or None if it is gone. Windows gives the same number to others later, so the time belongs to it."""
    handle = Kernel.api.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        code, times = wintypes.DWORD(), [wintypes.FILETIME() for _ in range(4)]
        if not Kernel.api.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259 or not Kernel.api.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
    finally:
        Kernel.api.CloseHandle(handle)


def load(path, default=None):
    try:
        return json.loads(ending.text_of(Path(path)))
    except (OSError, ValueError):
        return default


def keep(path, value):
    history.replace(Path(path), json.dumps(value, indent=1, ensure_ascii=False))


def plain(text):
    """For the page: without the folders of this computer, which say who uses it, and without anything that looks like an account"""
    text = PRIVATE.sub('<private>', str(text))
    for folder, name in (str(config.PROJECT.parent), 'the project'), (str(Path.home()), '~'):
        for way in (folder, folder.replace('\\', '/'), folder.replace('\\', '\\\\')):
            text = re.sub(re.escape(way), lambda _: name, text, flags=re.I)
    return re.sub(r'''[a-z]:([\\/]+)users\1[^\\/\s"'<>|:*?]+''', '~', text, flags=re.I)              # as somebody else's


class Tail:
    """The lines of a history that is being written, read once each"""

    def __init__(self, folder):
        self.path, self.at, self.events = Path(folder) / 'history.jsonl', 0, []
        self.lock = threading.Lock()

    def read(self):
        with self.lock:
            try:
                with open(self.path, 'rb') as f:
                    f.seek(self.at)
                    data = f.read()
            except FileNotFoundError:
                return self.events
            whole = data.rfind(b'\n') + 1
            self.at += whole
            for line in data[:whole].splitlines():
                try:
                    self.events.append(json.loads(line))
                except ValueError:
                    pass                # a writer that was cut off. The next one began a new line
            return self.events


# ---- what there is to choose

def benchmarks():
    """The configs whose objective is evaluated by the runner. The other experiments stay on the command line."""
    out = {}
    for path in sorted((config.RUNNER / 'configs').glob('*.json')):
        want, _ = config.settings_of(path.stem, {})
        objective = config.RUNNER / 'objectives' / f'{want["objective"]}.txt'
        rules = load(objective.with_suffix('.json'))
        if rules:
            out[path.stem] = dict(id=path.stem, name=path.stem.replace('-', ' ').title(), defaults=dict({k: want[k] for k in SETS if k != 'agent'}, agent=want.get('agent', config.AGENTS[0])), profile=want['profile'], objective=want['objective'],
                                  prompt=config.load_objective(objective)[1].strip(), rules=rules, tools=len(config.load(config.RUNNER / 'profiles' / f'{want["profile"]}.json', 'profile')['tools']))
    return out


def models():
    """The models of the installed Codex with their efforts, from its own list and without a sign-in"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        got = subprocess.run([*codex.command(), 'debug', 'models'], capture_output=True, encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL, creationflags=QUIET,
                             env=dict(codex.clean_environment(), CODEX_HOME=home))
    return [dict(id=m['slug'], name=m.get('display_name') or m['slug'], efforts=[e['effort'] for e in m['supported_reasoning_levels']], web=bool(m.get('web_search_tool_type')))
            for m in json.loads(got.stdout)['models'] if m.get('visibility', 'list') == 'list']


ASKED = dict(codex=models, claude=claude.offered)


def start_saves():
    try:
        listed = config.load(config.save_list(config.RUNNER), 'save list')
    except config.Invalid:
        return []
    return [dict(id=name, duplicants=s.get('duplicants'), seed=s.get('seed')) for name, s in listed.items() if isinstance(s, dict)]


class Desk:
    def __init__(self, data=DATA, runner=RUNNER, environment=None):
        self.data, self.runner, self.environment = Path(data).resolve(), Path(runner), environment
        self.lock, self.tails, self.told, self.count = threading.RLock(), {}, deque(maxlen=200), 0
        self.kept, self.disk_low, self.stopping, self.child = {}, False, threading.Event(), None
        self.browsing = threading.Lock()            # one file window at a time
        self.sizes, self.gate, self.held, self.stages, self.told_wait = {}, threading.Lock(), {}, {}, None         # gate: one start at a time. The others are what the last look has seen of a running attempt
        (self.data / 'attempts').mkdir(parents=True, exist_ok=True)
        self.accounts, self.remote = accounts.Accounts(self.data, load, keep, need, plain), remote.Remote(self.data / 'remote.json', load, keep, need)
        self.settings = self.whole(load(self.data / 'settings.json', {}))
        self.attempts = {}
        for path in (self.data / 'attempts').glob('*/attempt.json'):
            a = load(path)
            if a and a.get('id') == path.parent.name:
                self.attempts[a['id']] = a
        self.queue = dict(dict(items=[], on=False, why=None, done=0), **load(self.data / 'queue.json', {}))
        self.queue['items'] = [key for key in self.queue['items'] if key in self.attempts and self.attempts[key]['state'] == 'ready']
        running = self.active()
        if self.queue['on'] and not (running and since(running['pid']) == running['since']):
            self.pause('ONI Bench was closed meanwhile.')

    # ---- settings and presets
    @staticmethod
    def whole(given):
        """Known settings only, with a default for what is missing"""
        out = json.loads(json.dumps(SETTINGS))
        for key, value in given.items() if isinstance(given, dict) else ():
            if key == 'notifications' and isinstance(value, dict):
                out[key].update({k: v for k, v in value.items() if k in EVENTS and type(v) is bool})
            elif key == 'low_disk_gb' and type(value) in (int, float) and 0 <= value <= 10000:
                out[key] = value
        return out

    def change_settings(self, given):
        need(isinstance(given, dict) and set(given) <= set(self.settings) and isinstance(given.get('notifications', {}), dict), 'There is no such setting.')
        with self.lock:
            merged = dict(self.settings, **given)
            merged['notifications'] = dict(self.settings['notifications'], **given.get('notifications', {}))
            new = self.whole(merged)
            need(new == merged, 'A setting has a value that is not allowed.')
            keep(self.data / 'settings.json', new)
            self.settings = new
        return new

    def presets(self):
        return load(self.data / 'presets.json', {})

    def save_preset(self, name, given):
        name, request = self.title(name, 'the preset'), self.request(given)
        with self.lock:
            keep(self.data / 'presets.json', {**self.presets(), name: request})
        return self.presets()

    def drop_preset(self, name):
        with self.lock:
            need(name in self.presets(), 'There is no such preset.')
            keep(self.data / 'presets.json', {k: v for k, v in self.presets().items() if k != name})
        return self.presets()

    # ---- notifications. In memory only, and nothing of them is ever part of a run
    def tell(self, event, title, text='', attempt=None):
        with self.lock:
            if not self.settings['notifications'].get(event, True):
                return
            self.count += 1
            self.told.append(dict(id=self.count, event=event, title=title, text=plain(text), attempt=attempt, at=round(time.time(), 1)))

    def notifications(self, after=0):
        with self.lock:
            return dict(last=self.count, items=[n for n in self.told if n['id'] > after])

    # ---- what an attempt is made of
    @staticmethod
    def title(name, what='the attempt'):
        need(isinstance(name, str) and 0 < len(name.strip()) <= 80 and name.isprintable(), f'Give {what} a name of up to 80 characters.')
        return name.strip()

    @staticmethod
    def request(given):
        """What the form asks for, in the only shape that is kept"""
        need(isinstance(given, dict) and set(given) <= {'benchmark', 'sets', 'prompt', 'account', 'inspect'}, 'This is not a configuration.')
        need(given.get('inspect', INSPECT[0]) in INSPECT, 'Choose whether an advance waits for you.')
        known = benchmarks()
        need(given.get('benchmark') in known, 'There is no such benchmark.')
        own = known[given['benchmark']]
        sets, prompt = given.get('sets') or {}, given.get('prompt')
        need(isinstance(sets, dict) and set(sets) <= set(SETS) and all(type(v) is KINDS[k] for k, v in sets.items()), 'A setting is missing or has the wrong kind of value.')
        need(prompt is None or isinstance(prompt, str) and len(prompt) <= config.PROMPT, f'The prompt can have up to {config.PROMPT} characters.')
        prompt = prompt.replace('\r\n', '\n').strip() if prompt else None
        sets = {**own['defaults'], **sets}
        account = given.get('account') or sets['agent']         # The usual sign-in of a program has its name
        need(sets['agent'] in accounts.PROVIDERS and isinstance(account, str), 'Choose Codex or Claude Code, and one of its accounts.')
        return dict(benchmark=given['benchmark'], sets=sets, prompt=None if prompt == own['prompt'] else prompt, account=account, inspect=given.get('inspect', INSPECT[0]))

    def options(self, request, folder):
        """The command line of BenchRunner.exe for this configuration"""
        out = ['--config', request['benchmark']]
        for key, value in request['sets'].items():
            if key == 'agent' and value == config.AGENTS[0]:
                continue                # as on the command line, where it goes without saying
            out += ['--set', f'{key}={value if type(value) is str else json.dumps(value)}']
        return out + (['--prompt', str(folder / 'prompt.txt')] if request['prompt'] else [])

    def check(self, given):
        """(the configuration, the run as config.py makes it, the prompt as the agent will get it). Asks Codex for its list of models, but no account and no game."""
        request = self.request(given)
        need(self.accounts.get(request['account'])['provider'] == request['sets']['agent'], 'The account belongs to another program than the agent.')
        try:
            run = config.resolve(request['benchmark'], dict(request['sets'], **(dict(prompt=request['prompt']) if request['prompt'] else {})))
        except config.Invalid as problem:
            raise Wrong(plain(problem)) from None
        except (OSError, subprocess.SubprocessError) as problem:
            raise Wrong('The program of the agent could not be asked for its models. ' + plain(problem)) from None
        return request, run, contestant.filled(run)

    def create(self, name, given):
        name, (request, run, text) = self.title(name), self.check(given)
        key = uuid.uuid4().hex[:12]
        folder = self.data / 'attempts' / key
        folder.mkdir()
        if request['prompt']:
            (folder / 'prompt.txt').write_text(request['prompt'], encoding='utf-8')
        a = dict(id=key, name=name, request=request, custom='prompt' in run, prompt=text, created=round(time.time(), 1), state='ready', session=None, pid=None, began=None, ended=None, problem=None)
        with self.lock:
            self.attempts[key] = a
            self.store(a)
        return a

    def folder(self, a):
        return self.data / 'attempts' / a['id']

    def store(self, a):
        keep(self.folder(a) / 'attempt.json', a)

    def get(self, key):
        need(key in self.attempts, 'There is no such attempt.')
        return self.attempts[key]

    def active(self):
        return next((a for a in self.attempts.values() if a['state'] == 'running'), None)

    # ---- BenchRunner.exe
    def ask(self, *words, timeout=120):
        """What it says, for the commands that end by themselves"""
        try:
            done = subprocess.run([str(self.runner), *words], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout, creationflags=QUIET,
                                  env=self.environment, cwd=self.data, encoding='utf-8', errors='replace')
        except (OSError, subprocess.SubprocessError) as error:
            raise Wrong('BenchRunner.exe could not be asked. Build it with game\\build.ps1. ' + plain(error)) from None
        return done.returncode, done.stdout

    @staticmethod
    def reason(text):
        """The sentence that matters in what BenchRunner.exe has printed"""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if 'BLOCKED' in lines:
            told = lines[lines.index('BLOCKED') + 1:]
            told = told[:next((n for n, line in enumerate(told) if line.startswith('at ')), len(told))]
        else:
            told = [line[8:] for line in lines if line.startswith('STOPPED ')][:1] or [line.partition('Exception: ')[2] for line in lines if 'Exception: ' in line][:1] or lines[-1:]
        return plain('. '.join(told))[:600]

    def preflight(self, key):
        """Everything that would stop the start, but for the approval that the operator is about to give"""
        a = self.get(key)
        need(not self.active(), 'Another attempt is running.')
        account = self.accounts.check(self.account(a))
        code, text = self.ask('preflight', *self.options(a['request'], self.folder(a)), '--operator', str(self.folder(a)))
        lines = [line.strip() for line in text.splitlines() if line.startswith('  ')]
        if code and not lines:
            lines = [self.reason(text)]
        problems = [plain(line) for line in lines if not line.startswith('This attempt is not approved')]
        why = account['checked']['problem']
        return dict(problems=problems + ([f'{account["name"]}: {why}'] if why else []), account=account)

    @staticmethod
    def account(a):
        return a['request'].get('account') or config.AGENTS[0]

    def prepare(self, a):
        """The last look before a start: the configuration as it is now, and the account. No attempt begins while its account is not confirmed or a usage window has reached the threshold."""
        _, _, text = self.check(a['request'])
        need(text == a['prompt'], 'The benchmark has changed since you made this attempt. Duplicate it.')
        account = self.accounts.check(self.account(a))
        why = account['checked']['problem']
        if why:
            raise Full(f'{account["name"]}: {why}') if account['checked']['full'] else Wrong(f'{account["name"]}: {why}')
        keep(self.folder(a) / 'account.json', self.accounts.policy(account['id']))

    def start(self, key, approve):
        """The operator has read what will happen. This is the approval of one live attempt."""
        need(approve is True, 'A live attempt needs your approval.')
        need(not self.queue['on'], 'The queue is running. Pause it, or add this attempt to it.')
        return self.go(key)

    def go(self, key, mine=False):
        need(mine or self.gate.acquire(blocking=False), 'Another attempt is starting.')
        try:
            a = self.get(key)
            need(a['state'] == 'ready', 'This attempt was started already.')
            need(not self.active(), 'Another attempt is running.')
            self.prepare(a)
            with self.lock:
                need(a['state'] == 'ready' and not self.active(), 'Another attempt is running.')
                need(not self.stopping.is_set(), 'The dashboard is closing.')
                self.launch(a)
                self.leave(key)
            return a
        finally:
            self.gate.release()

    def launch(self, a):
        folder = self.folder(a)
        (folder / 'inspect').write_text(a['request'].get('inspect', INSPECT[0]), encoding='ascii')
        (folder / 'approval.txt').write_text(f'Approved in the dashboard for attempt {a["id"]}, {time.strftime("%Y-%m-%d %H:%M:%S")}\nAPPROVED\n', encoding='utf-8')
        try:
            with open(folder / 'runner.log', 'ab') as log:
                p = subprocess.Popen([str(self.runner), 'attend', 'trial', *self.options(a['request'], folder), '--operator', str(folder)], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     creationflags=QUIET, env=self.environment, cwd=self.data)
        except OSError as error:
            (folder / 'approval.txt').unlink(missing_ok=True)
            raise Wrong('BenchRunner.exe could not be started. Build it with game\\build.ps1. ' + plain(error)) from None
        self.child = p              # kept, so that its number stays taken while this program runs
        a.update(state='running', pid=p.pid, since=since(p.pid), began=round(time.time(), 1), problem=None)
        self.store(a)

    def stop(self, key):
        a = self.get(key)
        need(a['state'] == 'running', 'This attempt is not running.')
        (self.folder(a) / 'STOP').write_text('stop', encoding='utf-8')
        return a

    def resume(self, key):
        """The operator wants a held attempt to go on. The contestant looks at the account again before it does, and stays where it is unless everything is confirmed."""
        with self.lock:
            a = self.get(key)
            hold = self.hold(a)
            need(a['state'] == 'running' and hold, 'This attempt is not on hold.')
            need(hold['kind'] != 'technical' or hold['resumable'], 'This attempt cannot go on safely: ' + (hold.get('differs') or 'it is still being checked') + '.')
            keep(self.folder(a) / 'account.json', dict(load(self.folder(a) / 'account.json'), threshold=self.accounts.get(self.account(a))['threshold']))      # and nothing else of it
            history.replace(self.folder(a) / 'resume', 'resume')
        return a

    def hold(self, a):
        found = load(self.folder(a) / 'hold.json') if a['state'] == 'running' else None
        return dict(found, why=plain(found['why']), resuming=(self.folder(a) / 'resume').exists()) if found else None

    # ---- the wait before an advance
    def inspect(self, key, mode):
        """From the next advance on, and at once for one that waits. It is a file, so nothing changes when the dashboard or a browser is gone."""
        need(mode in INSPECT, 'Choose whether an advance waits for you.')
        with self.lock:
            a = self.get(key)
            need(a['state'] == 'running', 'This attempt is not running.')
            history.replace(self.folder(a) / 'inspect', mode)
        return a

    def proceed(self, key):
        """This one advance begins. The next one waits again."""
        with self.lock:
            a = self.get(key)
            need(self.waiting(a), 'No advance is waiting.')
            history.replace(self.folder(a) / 'continue', 'continue')
        return a

    def mode(self, a):
        try:
            return ending.text_of(self.folder(a) / 'inspect').strip() if a['state'] == 'running' else a['request'].get('inspect', INSPECT[0])
        except OSError:
            return INSPECT[0]

    def waiting(self, a):
        found = load(self.folder(a) / 'advance.json') if a['state'] == 'running' else None
        return dict(found, going=(self.folder(a) / 'continue').exists()) if found else None

    def limit(self, key, threshold):
        """Another threshold for an account. An attempt that runs with it gets it when it is resumed, and any other one when it starts."""
        return self.accounts.limit(key, threshold)

    def drop_account(self, key):
        with self.lock:
            need(not any(a['state'] == 'running' and self.account(a) == key for a in self.attempts.values()), 'An attempt is running with this account.')
            return self.accounts.remove(key)

    # ---- after a technical failure
    def decide(self, key, what, approve=None):
        """restart: a new attempt with the same save and settings, a new conversation and an empty workspace. cancel: leave it at that."""
        with self.lock:
            a = self.get(key)
            if (self.hold(a) or {}).get('kind') == 'technical':         # It is still there, but it cannot or shall not go on.
                need(what == 'cancel' or approve is True, 'A live attempt needs your approval.')
                a['again'] = what == 'restart'
                self.store(a)
                return self.stop(key)
            need(a.get('decision') == 'open', 'There is nothing to decide.')
            need(not a.get('dirty'), 'Close Oxygen Not Included and clean up first.')
        if what == 'cancel':
            a['decision'] = 'cancelled'
        else:
            need(approve is True, 'A live attempt needs your approval.')
            need(not self.active(), 'Another attempt is running.')
            new = self.anew(a)
        self.store(a)
        return a if what == 'cancel' else self.go(new['id'])

    def anew(self, a):
        new = self.create(a['name'], a['request'])
        new['after'] = a['id']
        self.store(new)
        a.update(decision='restarted', next=new['id'])
        self.store(a)
        return new

    def replace(self, a):
        """In a thread of its own: the new attempt for one that the operator has given up during a technical failure"""
        try:
            self.go(self.anew(a)['id'])
        except Exception as problem:
            self.tell('technical_failure', f'{a["name"]} did not start again', plain(problem), a.get('next') or a['id'])

    # ---- the queue
    def keep_queue(self):
        keep(self.data / 'queue.json', self.queue)

    def pause(self, why):
        """No further attempt begins. The one that runs goes on."""
        with self.lock:
            self.queue.update(on=False, why=why)
            self.keep_queue()

    def enqueue(self, key, approve):
        need(approve is True, 'A live attempt needs your approval.')
        with self.lock:
            need(self.get(key)['state'] == 'ready', 'This attempt was started already.')
            need(key not in self.queue['items'], 'This attempt is in the queue already.')
            self.queue['items'].append(key)
            self.keep_queue()
        return self.lined()

    def leave(self, key):
        with self.lock:
            if key in self.queue['items']:
                self.queue['items'].remove(key)
                self.keep_queue()
        return self.lined()

    def move(self, key, to):
        with self.lock:
            items = self.queue['items']
            need(key in items and type(to) is int and 0 <= to < len(items), 'This attempt cannot go there.')
            items.insert(to, items.pop(items.index(key)))
            self.keep_queue()
        return self.lined()

    def run_queue(self, on):
        if not on:
            self.pause(None)
            return self.lined()
        with self.lock:
            need(self.queue['items'], 'The queue is empty.')
            need(not self.open(), 'Decide first what happens after the technical failure.')
            self.queue.update(on=True, why=None, done=0)
            self.keep_queue()
        return self.lined()

    def open(self):
        return next((a for a in self.attempts.values() if a.get('decision') == 'open'), None)

    def lined(self):
        with self.lock:
            return dict(on=self.queue['on'], why=self.queue['why'], items=[dict(id=key, name=self.attempts[key]['name']) for key in self.queue['items']], starting=self.gate.locked(), decision=(self.open() or {}).get('id'))

    def advance(self):
        """From the watch: the next attempt, in a thread of its own, because the look at its account takes a while"""
        if self.queue['on'] and self.queue['items'] and not self.active() and not self.stopping.is_set() and self.gate.acquire(blocking=False):
            threading.Thread(target=self.next, args=(self.queue['items'][0],), daemon=True).start()

    def next(self, key):
        try:
            self.go(key, mine=True)
        except Exception as problem:
            self.pause(f'{self.get(key)["name"]} did not start. {plain(problem)}')
            self.tell('usage_hold' if isinstance(problem, Full) else 'technical_failure', 'The queue is waiting', self.queue['why'], key)

    def acknowledge(self, key):
        """The operator has read ONI's notice about changed mods."""
        a = self.get(key)
        session = self.session(a)
        need(a['state'] == 'running' and session and self.phase(session)[0] == 'Review', 'There is no notice to acknowledge.')
        (session / 'allow-review').write_text(session.name, encoding='utf-8')
        return a

    def cleanup(self, key):
        """Takes the helper out of the mod folder after ONI had to be closed by hand"""
        a = self.get(key)
        need(a['state'] == 'over' and a.get('dirty') and a['session'], 'There is nothing to clean up.')
        need(not self.active(), 'Another attempt is running.')
        code, text = self.ask('cleanup', Path(a['session']).name)
        need(code == 0 and 'RESTORED' in text, 'The cleanup failed. ' + self.reason(text))
        with self.lock:
            a['dirty'] = False
            self.store(a)
        return a

    # ---- how far an attempt is
    def session(self, a):
        """The folder of the run, once BenchRunner.exe has made it"""
        if not a['session'] and a['state'] == 'running':
            try:
                a['session'] = ending.text_of(self.folder(a) / 'session').strip() or None
            except OSError:
                return None
        return Path(a['session']) if a['session'] else None

    @staticmethod
    def phase(session):
        """(what the bridge says it does, the clock of the game, duplicants alive), or empty before ONI has answered"""
        try:
            f = ending.text_of(session / 'status').split('|')
            return f[0], float(f[5]), int(f[7]) if f[7].isdigit() else None
        except (OSError, ValueError, IndexError):
            return '', None, None

    def tail(self, session):
        with self.lock:
            return self.tails.setdefault(str(session), Tail(session))

    def stage(self, a, session):
        """One line for a person"""
        if a['state'] != 'running':
            return 'Over' if a['state'] == 'over' else 'Waiting in the queue' if a['id'] in self.queue['items'] else 'Waiting for approval'
        if not session:
            return 'Checking the files'
        hold, phase = self.hold(a), self.phase(session)[0]
        if hold and not ending.there(session):
            return 'Looking at the account again' if hold['resuming'] else 'The provider has failed, waiting for you' if hold['kind'] == 'technical' else 'On hold, waiting for you'
        if ending.there(session):
            return 'Saving the final colony'
        if self.waiting(a):
            return 'Waiting for you before the advance'
        if not phase:
            return 'Waiting for Steam to start ONI'
        if phase in ('Boot', 'Menu', 'Ready', 'Loading', 'Probe'):
            return 'Loading the colony'
        if phase == 'Review':
            return 'ONI shows a notice about mods'
        agent = (session / 'accounts.json').exists()
        if phase == 'Running':
            return 'Simulating' if agent else 'Warming up the colony'
        return 'The agent is deciding' if agent else 'Preparing the attempt'

    def live(self, a):
        """What changes while an attempt runs, and what is left of it afterwards"""
        session = self.session(a)
        out = dict(id=a['id'], name=a['name'], state=a['state'], stage=self.stage(a, session), custom=a['custom'], created=a['created'], began=a['began'], ended=a['ended'], problem=a['problem'],
                   dirty=bool(a.get('dirty')), stopping=a['state'] == 'running' and (self.folder(a) / 'STOP').exists(), settings=a['request']['sets'], benchmark=a['request']['benchmark'],
                   outcome=a.get('outcome'), result=a.get('result'), budget=None, clock=None, duplicants=None, notice=None, account=self.named(a), hold=self.hold(a), queued=a['id'] in self.queue['items'],
                   decision=a.get('decision'), failed=a.get('failed'), next=a.get('next'), after=a.get('after'), resumable=None if a.get('decision') != 'open' else a.get('lost') or NO_RESUME.format(GONE, '').strip(),
                   inspect=self.mode(a), waiting=self.waiting(a))
        if a['state'] == 'running' and session and session.is_dir():
            phase, out['clock'], out['duplicants'] = self.phase(session)
            if phase == 'Review':
                try:
                    out['notice'] = ending.text_of(session / 'mod-notice.txt')
                except OSError:
                    pass
            try:
                out['budget'] = history.budget(session)
            except (OSError, ValueError, TypeError):
                pass                # not begun yet
        return out

    def named(self, a):
        return next((r['name'] for r in self.accounts.rows if r['id'] == self.account(a)), 'an account that was removed')

    def diagnostics(self, key):
        """The end of what BenchRunner.exe has printed, for the operator only"""
        try:
            text = (self.folder(self.get(key)) / 'runner.log').read_text(encoding='utf-8', errors='replace')
        except OSError:
            text = ''
        return dict(text=plain(text[-12000:]))

    def detail(self, key):
        with self.lock:
            a = self.get(key)
            out, session = dict(self.live(a), prompt=a['prompt'], request=a['request']), self.session(a)
        return dict(out, storage=viewer.storage(session) if session and session.is_dir() else None, checkpoints=viewer.checkpoints(session) if session else [])

    def viewer(self, key, mark=None):
        session = self.session(self.get(key))
        return viewer.shown(session, self.tail(session).read(), mark) if session and (session / 'config.json').is_file() else dict(mark='0-0', points=[], maps=[], views=[], ids={}, failed=0)

    def picture(self, key, name):
        session = self.session(self.get(key))
        data = viewer.picture(session, name) if session else None
        need(data, 'There is no such picture any more.')
        return data

    def activity(self, key, after=0, most=500):
        """The history from one line on. Answers can be long, so they come cut here and whole with entry()."""
        session = self.session(self.get(key))
        events = [e for e in self.tail(session).read() if e['seq'] > after][:most] if session else []
        return dict(events=[self.short(e) for e in events], more=len(events) == most)

    @staticmethod
    def short(event):
        def cut(value):
            if isinstance(value, str):
                return value if len(value) <= 600 else f'{value[:600]}… ({len(value)} characters)'
            if isinstance(value, dict):
                return {k: cut(v) for k, v in value.items()}
            return [cut(v) for v in value[:60]] + ([f'… {len(value)} in all'] if len(value) > 60 else []) if isinstance(value, list) else value
        return cut(event)

    def entry(self, key, seq):
        session = self.session(self.get(key))
        found = next((e for e in self.tail(session).read() if e['seq'] == seq), None) if session else None
        need(found, 'There is no such entry.')
        name = found.get('sha256')
        if isinstance(name, str) and re.fullmatch('[0-9a-f]{64}', name) and (session / 'history.files' / name).is_file():
            found = dict(found, text=(session / 'history.files' / name).read_bytes().decode('utf-8', 'replace'))
        return found

    # ---- the attempts that are kept, side by side and as files
    def past(self):
        """Every attempt with what it takes on the disk"""
        with self.lock:
            rows = [(a, self.session(a), dict(id=a['id'], name=a['name'], state=a['state'], custom=a['custom'], date=a['began'] or a['created'], benchmark=a['request']['benchmark'], objective=self.objective(a), outcome=a.get('outcome'),
                                              result=a.get('result'), keeps=self.keeps(a), **{k: a['request']['sets'][k] for k in ('agent', 'model', 'effort')})) for a in self.attempts.values()]
            disk = self.disk()
        for a, session, row in rows:
            size = self.sizes.get(a['id'])
            if size is None:
                size = sum(viewer.storage(folder)['all'] for folder in (session, self.folder(a)) if folder and folder.is_dir())
                if a['state'] == 'over':
                    self.sizes[a['id']] = size          # It does not change any more.
            row['storage'] = size
        return dict(attempts=[row for _, _, row in rows], disk=disk, words=WORDS)

    @staticmethod
    def objective(a):
        return a['request']['benchmark'].replace('-', ' ').title()

    def records(self, ids, least=1, most=200):
        """[(what is compared of it, its folder, its history)] of attempts that are over, in the order of ids"""
        ids = list(dict.fromkeys(ids.split(','))) if isinstance(ids, str) and ids else []
        need(least <= len(ids) <= most, f'Choose {least} to {most} attempts.')
        out = []
        for a in map(self.get, ids):
            need(a['state'] == 'over', f'{a["name"]} is not over yet.')
            session = self.session(a)
            session = session if session and (session / 'config.json').is_file() else None         # else it ended before there was anything
            events = list(self.tail(session).read()) if session else []
            out.append((exports.record(a, self.objective(a), session, events), session, events))
        return out

    def compare(self, ids):
        return dict(attempts=[r for r, _, _ in self.records(ids, 2, TOGETHER)], words=WORDS)

    def export(self, kind, ids, sight):
        need(kind in exports.FORMATS and sight in ('whole', 'revealed'), 'There is no such format.')
        return Download(*exports.make(kind, self.records(ids, most=TOGETHER if kind == 'replay' else 200), sight == 'whole', WORDS, [self.remote.settings.get('host'), *(self.remote.settings.get('users') or [])]))

    def keeps(self, a):
        """Why it cannot be deleted now, or None"""
        session = self.session(a)
        return ('It is running.' if a['state'] == 'running' else 'It is in the queue.' if a['id'] in self.queue['items'] else 'ONI was still open at the end. Clean up first.' if a.get('dirty') else
                'Decide first what happens after its technical failure.' if a.get('decision') == 'open' else 'Its folder is not one of the runner.' if session and not self.owned(session) else None)

    def owned(self, session):
        """Is this the folder of a run and nothing else? Only such a folder is ever deleted."""
        root = session.parent
        return bool(re.fullmatch('[0-9a-f]{32}', session.name)) and (root == contestant.SESSIONS or root.parent == self.data and bool(re.fullmatch('offline-[0-9a-f]{32}', root.name))) and (not session.exists() or session.resolve() == session)

    def delete(self, key, confirm):
        """Everything that an attempt has left on this computer. Only the operator asks for it, for one attempt at a time."""
        need(confirm == key, 'Deleting needs your confirmation.')
        with self.lock:
            a = self.get(key)
            why, session = self.keeps(a), self.session(a)
            need(not why, why)
            if session and session.exists():
                away = session.with_name(session.name + '.deleted')
                try:
                    session.rename(away)            # all of it or nothing: this fails if a file is open
                except OSError:
                    raise Wrong('A file of this attempt is open in another program. Nothing was deleted.') from None
                shutil.rmtree(away, ignore_errors=True)
            shutil.rmtree(self.folder(a), ignore_errors=True)
            need(not (self.folder(a) / 'attempt.json').exists(), 'Not all files could be deleted. Try it again.')
            del self.attempts[key]
            self.tails.pop(str(session), None)
            self.sizes.pop(key, None)
            for other in self.attempts.values():
                if key in (other.get('next'), other.get('after')):
                    other.update({k: None for k in ('next', 'after') if other.get(k) == key})
                    self.store(other)
        return dict(deleted=key)

    # ---- the watch
    def finish(self, a):
        """BenchRunner.exe is gone."""
        session = self.session(a)
        try:
            log = (self.folder(a) / 'runner.log').read_text(encoding='utf-8', errors='replace')
        except OSError:
            log = ''
        result, again = load(session / 'result.json') if session else None, a.pop('again', False)
        a.update(state='over', ended=round(time.time(), 1), pid=None, dirty=bool(session) and (session / 'backup').is_dir() and 'RESTORED' not in log)
        if result:
            a['outcome'] = dict(outcome=result['outcome'], reason=result['termination_reason'], detail=result['detail'])
            a['result'] = dict({k: result[k] for k in ('simulated_seconds', 'wall_seconds', 'model_replies')}, tokens=(result['tokens'] or {}).get('total'), calls=result['mcp_calls']['total'])
        else:                       # It never came to an attempt.
            a['outcome'] = dict(outcome='invalid', reason='infrastructure_failure', detail=None)
        if a['outcome']['outcome'] == 'invalid' and (self.folder(a) / 'STOP').exists() and (not result or self.reason(log).startswith('Stopped by the operator')):
            a['outcome'] = dict(outcome='stopped', reason='operator_abort', detail=None)         # before the agent had begun
        technical = a['outcome']['outcome'] == 'invalid'
        if technical:
            whole = [c for c in viewer.checkpoints(session) if c['whole']] if session else []
            kept = 'Whole saves from before an advance are kept for a look: ' + ', '.join(f'number {c["number"]} with {c["simulated_seconds_left"]:g} s left' for c in whole) + '.' if whole else ''
            a.update(problem=self.reason(log) or 'BenchRunner.exe ended without a word.', failed=self.stages.get(a['id']), decision='open', lost=NO_RESUME.format(GONE, kept).strip())
        for name in 'hold.json', 'resume', 'account.json', 'inspect', 'advance.json', 'continue':
            (self.folder(a) / name).unlink(missing_ok=True)
        self.store(a)
        if self.queue['on']:
            self.queue['done'] += 1
            if technical or a['outcome']['outcome'] == 'stopped':
                self.pause(f'{a["name"]} ended with a technical failure.' if technical else f'You stopped {a["name"]}.')
        if again and not technical:
            threading.Thread(target=self.replace, args=(a,), daemon=True).start()
        elif technical:
            self.tell('technical_failure', f'{a["name"]}: technical failure', a['problem'], a['id'])
        else:
            self.tell('attempt_completed', f'{a["name"]}: {a["outcome"]["outcome"]}', WORDS.get(a['outcome']['reason'], a['outcome']['reason']), a['id'])
        if self.queue['on'] and not self.queue['items']:
            done = self.queue['done']
            self.pause(None)
            self.tell('queue_completed', 'The queue is done', f'{done} attempt{"s" * (done != 1)} ended.')

    def milestones(self, a, session):
        """What the duplicants have built since the last look, if the operator wants to hear of it"""
        events = self.tail(session).read()
        for e in events[a.get('watched', 0):]:
            built = [r for r in e.get('happened', []) if r.get('event') == 'order_completed' and (r.get('details') or {}).get('action') == 'build'] if e['event'] == 'interval' else []
            if built:
                self.tell('milestone', f'{a["name"]}: {len(built)} construction{"s" * (len(built) > 1)} finished', '', a['id'])
        a['watched'] = len(events)

    def disk(self):
        free = shutil.disk_usage(self.data).free
        low = free < self.settings['low_disk_gb'] * 1e9
        if low and not self.disk_low:
            self.tell('low_disk', 'Low disk space', f'{free / 1e9:.1f} GB are left. Nothing is deleted by itself.')
        self.disk_low = low
        return dict(free=free, low=low)

    def tick(self):
        with self.lock:
            a = self.active()
            if a:
                session, there = self.session(a), since(a['pid']) == a['since']
                if session:
                    self.milestones(a, session)
                if there:
                    hold = self.hold(a)
                    if not (session and ending.there(session)):
                        self.stages[a['id']] = self.stage(a, session)
                    if hold and self.held.get(a['id']) != hold['since']:
                        if hold['kind'] == 'technical':
                            self.tell('technical_failure', f'{a["name"]}: the provider has failed', f'{hold["why"].rstrip(".")}. Nothing goes on until you decide.', a['id'])
                        else:
                            self.tell('usage_hold', f'{a["name"]} is on hold', f'{hold["why"][:1].upper()}{hold["why"][1:]}. Nothing goes on until you resume or cancel it.', a['id'])
                    self.held[a['id']] = hold and hold['since']
                    waits = self.waiting(a)
                    if waits and self.told_wait != (a['id'], waits['since']):
                        self.told_wait = a['id'], waits['since']
                        self.tell('waiting_advance', f'{a["name"]} waits for you', f'The agent wants {waits["seconds"]:g} simulated seconds. Its orders are given and no time passes.', a['id'])
                else:
                    self.finish(a)
            else:
                self.advance()
            self.disk()

    def watch(self):
        """The background thread"""
        while not self.stopping.wait(.5):
            try:
                self.tick()
            except Exception as error:          # one bad file must not end the watch
                print(time.strftime('%H:%M:%S'), repr(error), file=sys.stderr, flush=True)

    # ---- for the pages
    def overview(self):
        with self.lock:
            active = self.active()
            return dict(active=self.live(active) if active else None, attempts=[self.live(a) for a in sorted(self.attempts.values(), key=lambda a: -a['created'])[:200]], disk=self.disk(),
                        settings=self.settings, notified=self.count, accounts=self.accounts.all(), queue=self.lined())

    def choices(self, again=False):
        """Benchmarks, saves, presets, accounts and models. The models come from the installed programs, which are asked once."""
        def look(provider):
            try:
                self.kept[provider] = dict(models=ASKED[provider](), problem=None)
            except (codex.Stop, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                self.kept[provider] = dict(models=[], problem=f'The installed {accounts.PROVIDERS[provider]} did not list its models. {plain(error)}')
        asked = [threading.Thread(target=look, args=(p,)) for p in accounts.PROVIDERS if again or not self.kept.get(p, {}).get('models')]
        for t in asked:
            t.start()
        for t in asked:
            t.join()
        return dict(benchmarks=list(benchmarks().values()), saves=start_saves(), agents=[dict(self.kept[p], id=p, name=name) for p, name in accounts.PROVIDERS.items()], accounts=self.accounts.all(), presets=self.presets(), notifications=self.settings['notifications'],
                    ranges={k: list(v) for k, v in config.RANGES.items()}, longest=config.PROMPT, words=WORDS)

    def setup(self):
        """What has to be there before a live attempt, one by one. Starts nothing."""
        out = []

        def add(name, ok, text):
            out.append(dict(name=name, ok=ok, text=plain(text)))
        built = all((config.RUNNER / 'game' / n).is_file() for n in ('BenchRunner.exe', 'RunHelper.dll', 'expected.txt'))
        add('Runner', built, 'Built.' if built else 'Not built. Run game\\build.ps1.')
        named = [s['id'] for s in start_saves()]
        fit = [b['id'] for b in benchmarks().values() if b['defaults']['save'] in named]
        add('Start save', bool(fit), 'Registered: ' + ', '.join(named) + '.' if fit else 'Not registered. Make the colony in ONI, close the game and register the save below.')
        for provider, name in accounts.PROVIDERS.items():
            try:
                there = Path(accounts.PROGRAMS[provider].command()[-1]).is_file()
            except KeyError:
                there = False
            add(name, there, 'Installed. The page Accounts shows who is signed in.' if there else f'Not found. It is needed only for attempts with {name}. Install it and sign in on the page Accounts.')
        done = subprocess.run([sys.executable, '-B', str(config.RUNNER / 'agent/scripting.py'), 'check'], capture_output=True, encoding='utf-8', errors='replace', timeout=120, creationflags=QUIET, cwd=self.data)
        add('Script sandbox', done.returncode == 0, 'Works on this computer.' if done.returncode == 0 else (done.stdout + done.stderr).strip()[-300:])
        if fit and built:
            code, text = self.ask('check', '--config', fit[0])
            add('ONI and the headless mod', code == 0, 'The installed files match.' if code == 0 else self.reason(text))
        return out

    def browse(self):
        """The file that the operator chooses in a window of Windows on this computer, or None after Cancel. Registers nothing."""
        need(self.browsing.acquire(blocking=False), 'A window to choose a file is open already. Finish or cancel that one first.')
        try:
            p, end = subprocess.Popen(PICKER, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', creationflags=QUIET), time.monotonic() + PICKING
            while True:
                try:
                    said, problem = p.communicate(timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    if self.stopping.is_set() or time.monotonic() > end:
                        p.kill()
                        p.communicate()
                        raise Wrong('The window to choose a file was open for too long and has been closed. Try it again.') from None
            if p.returncode:
                print(problem, file=sys.stderr, flush=True)
                raise Wrong('The window to choose a file could not be opened. Enter the path by hand.')
            return dict(file=json.loads(said))
        finally:
            self.browsing.release()

    def register(self, given):
        need(isinstance(given, dict) and set(given) == {'name', 'file'} and all(isinstance(v, str) for v in given.values()), 'Give a name and a file.')
        try:
            saves.register(given['name'].strip(), given['file'].strip().strip('"'))
        except (config.Invalid, OSError) as problem:
            raise Wrong(plain(problem)) from None
        return start_saves()
