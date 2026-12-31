"""What the dashboard knows and does: settings, presets, attempts and notifications. service.py puts it on a local web page, and ONIBench.exe starts that.

Every attempt is played by game/BenchRunner.exe, the same program as on the command line, in a process of its own. It does not notice when a browser, the tray or this program goes away.
When this program comes back it finds the attempt by its process and goes on showing it.

Everything here is for the operator and stays on this computer, in ~/ONI-Bench/Dashboard:

    settings.json, presets.json
    attempts/<id>/attempt.json      what was asked for, and how far it is
                  prompt.txt        only for a prompt that the operator has changed
                  approval.txt      written when the operator approves the start, used up by BenchRunner.exe
                  session           the folder of the run in ~/ONI-Bench/BenchRunnerLogs, written by BenchRunner.exe
                  runner.log, STOP

The agent never sees any of it. Its own files are in the folder workspace of the session.
"""
from collections import deque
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
import codex            # noqa: E402
import config           # noqa: E402
import contestant       # noqa: E402
import ending           # noqa: E402
import history          # noqa: E402
import saves            # noqa: E402

DATA = Path.home() / 'ONI-Bench/Dashboard'
RUNNER = HERE.parent / 'game/BenchRunner.exe'
SETS = 'save', 'model', 'effort', 'web', 'speed', 'game_seconds', 'tokens', 'wall_minutes'      # what the form can change. The profile and the objective belong to the benchmark
EVENTS = dict(attempt_completed=True, queue_completed=True, technical_failure=True, usage_hold=True, waiting_advance=True, low_disk=True, milestone=False)       # and whether they are on at first
SETTINGS = dict(notifications=EVENTS, low_disk_gb=5)
QUIET = subprocess.CREATE_NO_WINDOW
WORDS = dict(barracks_completed='Barracks completed', duplicant_death='A duplicant died', simulation_deadline='The simulated time ran out', surrendered='The agent surrendered',
             budget_exceeded='A budget ran out', contestant_exit='The agent stopped by itself', start_check='The colony is not a valid start', evaluator_failure='The evaluation failed',
             contestant_crashed='The agent program crashed', infrastructure_failure='A technical failure', subscription_guard='The usage guard stopped it', operator_abort='Stopped by the operator')


class Wrong(Exception):
    """Something that the operator can read and correct"""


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
    """For the page: without the folders of this computer, which say who uses it"""
    text = str(text)
    for folder, name in (str(config.PROJECT.parent), 'the project'), (str(Path.home()), '~'):
        for way in (folder, folder.replace('\\', '/'), folder.replace('\\', '\\\\')):
            text = re.sub(re.escape(way), lambda _: name, text, flags=re.I)
    return text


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
            out[path.stem] = dict(id=path.stem, name=path.stem.replace('-', ' ').title(), defaults={k: want[k] for k in SETS}, profile=want['profile'], objective=want['objective'],
                                  prompt=config.load_objective(objective)[1].strip(), rules=rules, tools=len(config.load(config.RUNNER / 'profiles' / f'{want["profile"]}.json', 'profile')['tools']))
    return out


def models():
    """The models of the installed Codex with their efforts, from its own list and without a sign-in"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        got = subprocess.run([*codex.command(), 'debug', 'models'], capture_output=True, encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL, creationflags=QUIET,
                             env=dict(codex.clean_environment(), CODEX_HOME=home))
    return [dict(id=m['slug'], name=m.get('display_name') or m['slug'], efforts=[e['effort'] for e in m['supported_reasoning_levels']], web=bool(m.get('web_search_tool_type')))
            for m in json.loads(got.stdout)['models'] if m.get('visibility', 'list') == 'list']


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
        (self.data / 'attempts').mkdir(parents=True, exist_ok=True)
        self.settings = self.whole(load(self.data / 'settings.json', {}))
        self.attempts = {}
        for path in (self.data / 'attempts').glob('*/attempt.json'):
            a = load(path)
            if a and a.get('id') == path.parent.name:
                self.attempts[a['id']] = a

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
        need(isinstance(given, dict) and set(given) <= {'benchmark', 'sets', 'prompt'}, 'This is not a configuration.')
        known = benchmarks()
        need(given.get('benchmark') in known, 'There is no such benchmark.')
        own = known[given['benchmark']]
        sets, prompt = given.get('sets') or {}, given.get('prompt')
        need(isinstance(sets, dict) and set(sets) <= set(SETS) and all(type(v) is config.KEYS[k] for k, v in sets.items()), 'A setting is missing or has the wrong kind of value.')
        need(prompt is None or isinstance(prompt, str) and len(prompt) <= config.PROMPT, f'The prompt can have up to {config.PROMPT} characters.')
        prompt = prompt.replace('\r\n', '\n').strip() if prompt else None
        return dict(benchmark=given['benchmark'], sets={**own['defaults'], **sets}, prompt=None if prompt == own['prompt'] else prompt)

    def options(self, request, folder):
        """The command line of BenchRunner.exe for this configuration"""
        out = ['--config', request['benchmark']]
        for key, value in request['sets'].items():
            out += ['--set', f'{key}={value if type(value) is str else json.dumps(value)}']
        return out + (['--prompt', str(folder / 'prompt.txt')] if request['prompt'] else [])

    def check(self, given):
        """(the configuration, the run as config.py makes it, the prompt as the agent will get it). Asks Codex for its list of models, but no account and no game."""
        request = self.request(given)
        try:
            run = config.resolve(request['benchmark'], dict(request['sets'], **(dict(prompt=request['prompt']) if request['prompt'] else {})))
        except config.Invalid as problem:
            raise Wrong(plain(problem)) from None
        except (OSError, subprocess.SubprocessError) as problem:
            raise Wrong('Codex could not be asked for its models. ' + plain(problem)) from None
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
        code, text = self.ask('preflight', *self.options(a['request'], self.folder(a)), '--operator', str(self.folder(a)))
        lines = [line.strip() for line in text.splitlines() if line.startswith('  ')]
        if code and not lines:
            lines = [self.reason(text)]
        return [plain(line) for line in lines if not line.startswith('This attempt is not approved')]

    def start(self, key, approve):
        """The operator has read what will happen. This is the approval of one live attempt."""
        need(approve is True, 'A live attempt needs your approval.')
        with self.lock:
            a = self.get(key)
            need(a['state'] == 'ready', 'This attempt was started already.')
            need(not self.active(), 'Another attempt is running.')
            need(not self.stopping.is_set(), 'The dashboard is closing.')
            self.launch(a)
        return a

    def launch(self, a):
        folder = self.folder(a)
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
            return dict(ready='Waiting for approval', over='Over')[a['state']]
        if not session:
            return 'Checking the files'
        phase = self.phase(session)[0]
        if ending.there(session):
            return 'Saving the final colony'
        if not phase:
            return 'Waiting for Steam to start ONI'
        if phase in ('Boot', 'Menu', 'Ready', 'Loading', 'Probe'):
            return 'Loading the colony'
        if phase == 'Review':
            return 'ONI shows a notice about mods'
        if phase == 'Running':
            return 'Simulating'
        return 'The agent is deciding' if (session / 'accounts.json').exists() else 'Preparing the attempt'

    def live(self, a):
        """What changes while an attempt runs, and what is left of it afterwards"""
        session = self.session(a)
        out = dict(id=a['id'], name=a['name'], state=a['state'], stage=self.stage(a, session), custom=a['custom'], created=a['created'], began=a['began'], ended=a['ended'], problem=a['problem'],
                   dirty=bool(a.get('dirty')), stopping=a['state'] == 'running' and (self.folder(a) / 'STOP').exists(), settings=a['request']['sets'], benchmark=a['request']['benchmark'],
                   outcome=a.get('outcome'), result=a.get('result'), budget=None, clock=None, duplicants=None, notice=None)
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

    def detail(self, key):
        with self.lock:
            a = self.get(key)
            return dict(self.live(a), prompt=a['prompt'], request=a['request'])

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

    # ---- the watch
    def finish(self, a):
        """BenchRunner.exe is gone."""
        session = self.session(a)
        try:
            log = (self.folder(a) / 'runner.log').read_text(encoding='utf-8', errors='replace')
        except OSError:
            log = ''
        result = load(session / 'result.json') if session else None
        a.update(state='over', ended=round(time.time(), 1), pid=None, dirty=bool(session) and (session / 'backup').is_dir() and 'RESTORED' not in log)
        if result:
            a['outcome'] = dict(outcome=result['outcome'], reason=result['termination_reason'], detail=result['detail'])
            a['result'] = dict({k: result[k] for k in ('simulated_seconds', 'wall_seconds', 'model_replies')}, tokens=(result['tokens'] or {}).get('total'), calls=result['mcp_calls']['total'])
        else:                       # It never came to an attempt.
            a['outcome'] = dict(outcome='invalid', reason='infrastructure_failure', detail=None)
        technical = a['outcome']['outcome'] == 'invalid'
        if technical:
            a['problem'] = self.reason(log) or 'BenchRunner.exe ended without a word.'
        self.store(a)
        if technical:
            self.tell('technical_failure', f'{a["name"]}: technical failure', a['problem'], a['id'])
        else:
            self.tell('attempt_completed', f'{a["name"]}: {a["outcome"]["outcome"]}', WORDS.get(a['outcome']['reason'], a['outcome']['reason']), a['id'])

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
                if not there:
                    self.finish(a)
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
                        settings=self.settings, notified=self.count)

    def choices(self, again=False):
        """Benchmarks, saves, presets and models. The models come from Codex, which is asked once."""
        if again or not self.kept.get('models'):
            try:
                self.kept.update(models=models(), why=None)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                self.kept.update(models=[], why='The installed Codex did not list its models. ' + plain(error))
        return dict(benchmarks=list(benchmarks().values()), saves=start_saves(), models=self.kept['models'], problem=self.kept['why'], presets=self.presets(), notifications=self.settings['notifications'],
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
        try:
            there = Path(codex.command()[-1]).is_file()
        except KeyError:
            there = False
        add('Codex', there, 'Installed.' if there else 'Not found. Install Codex and sign in there. The dashboard never asks for a password.')
        done = subprocess.run([sys.executable, '-B', str(config.RUNNER / 'agent/scripting.py'), 'check'], capture_output=True, encoding='utf-8', errors='replace', timeout=120, creationflags=QUIET, cwd=self.data)
        add('Script sandbox', done.returncode == 0, 'Works on this computer.' if done.returncode == 0 else (done.stdout + done.stderr).strip()[-300:])
        if fit and built:
            code, text = self.ask('check', '--config', fit[0])
            add('ONI and the headless mod', code == 0, 'The installed files match.' if code == 0 else self.reason(text))
        return out

    def register(self, given):
        need(isinstance(given, dict) and set(given) == {'name', 'file', 'seed', 'duplicants'} and all(isinstance(given[k], str) for k in ('name', 'file', 'seed')) and type(given['duplicants']) is int,
             'Give a name, a file, the seed and the number of duplicants.')
        try:
            saves.register(given['name'].strip(), given['file'].strip().strip('"'), given['seed'].strip(), given['duplicants'])
        except (config.Invalid, OSError) as problem:
            raise Wrong(plain(problem)) from None
        return start_saves()
