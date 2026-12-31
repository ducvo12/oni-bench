"""The contestant of an attempt from the dashboard: that of judged.py with the account that the operator has chosen, and with a pause instead of an end when its included usage is up or the
service of its provider fails.

app/desk.py leaves account.json in the folder of the attempt, and BenchRunner.exe names that folder in ONI_BENCH_DESK. The agent program never hears of it, and nothing in it is secret:

    provider    codex or claude
    home        the folder in which that program keeps its sign-in, or null for its usual one. Only the program itself reads what is in there
    who, salt   a hash of the account that was checked, to notice another one
    threshold   pause when a usage window has reached this many percent. 100 is all of the included usage

A hold. When a window reaches the threshold or the provider refuses a request because the usage is up, nothing more is approved for the model, and the file hold in the session makes the
controller start no call and lets time stop inside an advance. hold.json beside account.json tells the dashboard. The operator answers with the file resume there, or stops the attempt.
Nobody else ends a hold, whatever the windows say. Before it ends, the account and its usage are looked at again, and unless everything is confirmed it stays. Then the approvals that have
waited are given, so what the model has asked for is done once. The clock of the attempt stands still meanwhile, and no history, log or result has a word about it.

A technical failure of the provider holds the attempt in the same way, as kind technical. Here hold.json also says whether it can go on: only if everything that the agent has asked for has got
its answer, and the agent, the runner and the game agree on what was done last (see Guarded.differs). Then the same conversation gets another turn. Nothing is ever asked for or carried out
a second time. What else can fail ends the attempt: a new agent program would not know the conversation, and a loaded save would not have the objects, orders and alerts that the agent has numbers of.
"""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import time

import claude
import codex
import contestant
import ending
import history
import judged
import scored

ON = 'Continue.'                # the least that a new turn needs, after a request that the provider has refused
LONGEST = 1_000_000           # seconds for one call of a tool, so that a hold inside an advance does not end it. The limits of this driver end what really hangs
USED_UP = 'the included usage has run out'
FAILED = {'serverOverloaded', 'internalServerError', 'httpConnectionFailed', 'responseStreamConnectionFailed', 'responseStreamDisconnected', 'responseTooManyFailedAttempts',      # Codex
          'server_error', 'overloaded'}         # Claude Code
GONE = 3                    # seconds without any server of the tools. The program of the agent may replace one


def mark(who, salt):
    return hashlib.sha256(f'{salt}|{who}'.encode()).hexdigest()


class Included(codex.Limits):
    most = 100                  # All of the included usage. It is used only while the account itself rules out paid use


@dataclass
class Policy:
    desk: Path
    provider: str
    home: str
    who: str
    salt: str
    threshold: float
    since: float = None

    @classmethod
    def of(cls, desk):
        given = json.loads(ending.text_of(Path(desk) / 'account.json'))
        return cls(Path(desk), *(given[k] for k in ('provider', 'home', 'who', 'salt', 'threshold')), since=round(time.time(), 1))

    @property
    def program(self):
        return dict(codex=codex, claude=claude)[self.provider]

    def judge(self, now):
        """Why this account cannot be used now, or None. Everything that is not confirmed is a reason."""
        if now['who'] is None or mark(now['who'], self.salt) != self.who:
            return 'it is not the account that was checked'
        return now['problem']

    def problem(self, server):
        return self.judge(self.program.standing(server, self.threshold))

    def again(self, server):
        """The same after a hold. Claude Code says only at its start who is signed in, so another one is asked as well."""
        return self.problem(server) or (self.judge(claude.look(self.home, self.threshold)) if self.provider == 'claude' else None)

    def show(self, why, looked=None, **more):
        history.replace(self.desk / 'hold.json', json.dumps(dict(dict(kind='allowance', why=why, since=self.since, looked=looked), **more)))

    def asked(self):
        """Has the operator said that it should go on? Each time counts once."""
        there = (self.desk / 'resume').exists()
        if there:
            (self.desk / 'resume').unlink()
        return there


def admit(folder, desk, look):
    """Before the first turn, when no clock runs yet: a hold like the later ones if the included usage was used up between the start and now. look: the account as it is"""
    policy, held, looked = Policy.of(desk), False, None
    while True:
        now = look(policy)
        why = policy.judge(now)
        if not why:
            break
        if not held and (not now['full'] or 'account' in why):
            raise codex.Stop('paid_state', why)
        history.replace(folder / 'hold', 'allowance')
        policy.show(why, looked)
        held = True
        while not policy.asked():
            lost = contestant.lost(folder)
            if lost:
                raise codex.Stop('game_lost', lost)
            time.sleep(.1)
        policy, looked = replace(Policy.of(desk), since=policy.since), round(time.time(), 1)
    for path in (folder / 'hold', policy.desk / 'hold.json') if held else ():
        path.unlink(missing_ok=True)


def secret(message):
    """What the log of the session leaves out: everything about the account and its usage, and the failures of the provider"""
    text = json.dumps(message)
    return any(word in text for word in ('"account/', '"rateLimits"', '"rate_limits"', '"rate_limit', 'codexErrorInfo', '"willRetry"', '"get_usage"', '"account"', '"api_retry"')) or \
        message.get('type') == 'result' and bool(message.get('is_error')) or message.get('type') == 'assistant' and bool(message.get('error'))


def passing(error):
    """Is this a failure of the service or of the way there, and nothing about the account, the request or the model?"""
    info = error.get('codexErrorInfo')
    kind, more = next(iter(info.items()), (None, None)) if isinstance(info, dict) else (info, None)
    status = more.get('httpStatusCode') if isinstance(more, dict) else None
    return kind in FAILED and (status is None or status >= 500 or status in (408, 429))


def tools_there(folder):
    """Does a server of the tools live? None if there was none yet. Each keeps a lock, see night_server.present."""
    files = list(folder.glob('server.*.lock'))
    for path in files:
        try:
            lock = os.open(path, os.O_RDWR)
        except OSError:
            return True
        try:
            msvcrt.locking(lock, msvcrt.LK_NBLCK, 1)
            msvcrt.locking(lock, msvcrt.LK_UNLCK, 1)
        except OSError:
            return True
        finally:
            os.close(lock)
    return False if files else None


class Guarded(judged.Judged):
    def __init__(self, folder, policy, *given):
        super().__init__(folder, *given)
        self.policy, self.span, self.later = policy, None, []
        self.trouble = self.agree = None        # what the provider has said, and why the attempt cannot go on after it, or ''
        self.checked, self.alive, self.lacking = 0, None, False
    # ---- the clock
    def elapsed(self, now):
        return now - self.began - scored.excluded(self.folder, until=now)

    def silent(self, now):
        return now - self.server.last - scored.excluded(self.folder, since=self.server.last, until=now)

    # ---- the hold
    def left(self, why):
        if self.span is None and not self.submitted:
            self.stand('allowance')
            self.policy.show(USED_UP if why.startswith('limit reached') else why)

    def stand(self, kind):
        self.span = scored.begin(self.folder, kind)
        history.replace(self.folder / 'hold', kind)
        self.policy.since = round(time.time(), 1)

    def exhausted(self, error):
        if error.get('codexErrorInfo') == 'usageLimitExceeded' or 'usage limit' in (error.get('message') or '').lower():
            self.left(USED_UP)
        elif not passing(error):
            return False
        elif self.span is None and not self.submitted:
            self.trouble, self.checked = str(error.get('message') or 'no message')[:500], 0
            self.lacking |= self.unreported             # a part of a reply that nobody has counted
            self.stand('technical')
        return True

    # ---- what is still there, and whether everybody agrees
    def differs(self):
        """Why it is not certain that the agent, the runner and the game are at the same place, or ''. Everything here is read, and nothing is asked for."""
        here = [e for e in history.lines(self.folder)[0] if e['event'] in ('tool_call', 'tool_result') and not (e['event'] == 'tool_call' and e['within'])]
        calls, answers = [e['seq'] for e in here if e['event'] == 'tool_call'], {e['call'] for e in here if e['event'] == 'tool_result' and not e.get('withheld')}
        waits = [c['tool'] for c in self.calls.values() if 'ended' not in c]
        if self.turn:
            return 'the agent program has not ended its turn yet'
        if waits:
            return f'the agent has asked for {waits[0]} and has not got its answer'
        if len(calls) != self.approved or not answers.issuperset(calls):
            return 'the tools have not answered every call of the agent'
        asked, given = ({p.suffix for p in self.folder.glob(f'{name}.*') if p.suffix[1:].isdigit()} for name in ('call', 'answer'))
        if asked != given:
            return 'the runner has not answered every call'
        try:
            status, state = ending.text_of(self.folder / 'status').split('|'), dict(line.split('=', 1) for line in ending.text_of(self.folder / 'host.state').splitlines() if '=' in line)
            done = max(int(p.name.split('.')[1]) for p in self.folder.glob('op.*.done'))
        except (OSError, ValueError, IndexError) as error:
            return f'the game does not say where it is ({type(error).__name__})'
        if status[0] != 'Paused' or state.get('clock') != status[5] or state.get('done') != str(done):
            return 'the game is not at rest'
        return ''

    def check(self):
        now = time.monotonic()
        if now - self.checked < 1.5:
            return
        self.checked = now
        there = tools_there(self.folder)
        if there is not False or self.alive is None:
            self.alive = now
        elif now - self.alive > GONE:
            raise codex.Stop('mcp_lost', 'the server of the tools is gone')
        if self.trouble and self.span is not None:
            differs = self.differs()
            if differs != self.agree:
                self.agree = differs
                self.tell_trouble()

    def tell_trouble(self, **more):
        self.policy.show(self.trouble, **dict(dict(kind='technical', resumable=self.agree == '', differs=self.agree or None), **more))

    def look(self):
        self.check()
        if self.span is None:
            return
        if self.policy.asked():
            if self.trouble:
                self.agree = self.differs()
                if self.agree:
                    return self.tell_trouble(looked=round(time.time(), 1))
            try:
                self.policy = replace(Policy.of(self.policy.desk), since=self.policy.since)           # the threshold may be another one now
                why = self.policy.again(self.server)
            except (OSError, ValueError, KeyError, codex.Stop) as error:
                why = f'the usage could not be read: {error}'
            if why:
                return self.tell_trouble(looked=round(time.time(), 1), account=why) if self.trouble else self.policy.show(why, round(time.time(), 1))
            self.limits.used_percent = self.policy.threshold
            self.server.pull('account/rateLimits/updated')          # older than what was just read
            self.go_on()

    def settle(self):
        """The clock goes on where it stood, as if there had been no hold."""
        n = scored.forget(self.folder, self.span)
        self.span = self.trouble = self.agree = None
        self.began, self.at, self.server.last = self.began + n, self.at + n, time.monotonic()
        self.account()
        (self.policy.desk / 'hold.json').unlink(missing_ok=True)

    def go_on(self):
        self.settle()
        (self.folder / 'hold').unlink(missing_ok=True)
        later, self.later = self.later, []
        for asked in later if self.turn else ():        # A turn that is over does not wait for anything any more.
            self._asked(*asked)

    def _asked(self, *asked):
        if self.span is not None and not self.submitted:
            self.later.append(asked)
        else:
            super()._asked(*asked)

    def _item(self, t, done, item):
        super()._item(t, done, item)
        call = self.calls.get(item.get('id'))
        if done and call and item.get('error') and tools_there(self.folder) is False:
            raise codex.Stop('mcp_lost', 'the server of the tools is gone')
        if done and call:               # what the program has measured has the holds in it
            call['durationMs'] = round(1000 * (call['ended'] - call['started']))

    def summary(self):
        done = {k: v for k, v in super().summary().items() if k != 'windowsAtTheEnd'}
        return dict(done, usageComplete=done['usageComplete'] and not self.lacking)

    # ---- the session
    def run(self, cwd):
        try:
            super().run(cwd)
        finally:
            if self.span is not None:       # The end of the attempt comes from elsewhere. Nothing that has waited is carried out any more.
                self.settle()

    def play_on(self):
        """After a turn that ended because the usage was up or the provider has failed: another one in the same conversation, once the operator has said so"""
        while self.turns and self.turns[-1]['status'] == 'failed' and not self.submitted:
            while self.span is not None and not self.submitted:
                self.look()
                why = self.watch()
                if why:
                    raise codex.Stop('game_lost', why)
                got = self.server.next(.1)
                if got:
                    self._message(*got)
                self._ended(time.monotonic(), got)
            if not self.submitted:
                self.turns.pop()
                codex.Contest._turn(self, ON)


def prepare(folder, run, desk, program, out):
    """(setup, limits, base instructions, what else contestant.play needs), after a look at the account. desk: the folder of the attempt in the dashboard, or None."""
    (setup, limits, base), agent = contestant.session_of(run), run['settings'].get('agent', 'codex')
    policy, own, more = Policy.of(desk) if desk else None, dict(codex=codex, claude=claude)[agent], judged.options(folder)
    home = policy and policy.home
    if policy:
        if policy.provider != agent:
            raise codex.Stop('paid_state', f'the account is not one of {agent}')
        setup, limits = replace(setup, tool_timeout_s=LONGEST), Included(**dict(asdict(limits), used_percent=policy.threshold))
        more.update(make=lambda *given: Guarded(folder, policy, *given), secret=secret)
        admit(folder, desk, lambda policy: own.look(home, policy.threshold))

    def steady(server):
        if policy:
            admit(folder, desk, lambda policy: own.standing(server, policy.threshold))
        own.steady_account(server, limits.used_percent)
        why = policy and policy.problem(server)
        if why:
            raise codex.Stop('paid_state', why)
    if agent == 'claude':
        claude.ready(program, out, setup, limits, home)
        return setup, limits, base, dict(more, steady=steady, provider=claude.REAL, connect=claude.connection(program, setup, base, out, secret, home=home))
    others, _ = contestant.ready(program, out, setup, limits, codex.environment(home))
    if policy:                      # Nothing about the account stays with the run.
        for path in out.glob('check.jsonl*'):
            path.unlink()
        (out / 'account.json').unlink()
    return setup, limits, base, dict(more, steady=steady, others=others, environment=codex.environment(home))
