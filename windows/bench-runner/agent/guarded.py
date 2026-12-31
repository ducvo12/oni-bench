"""The contestant of an attempt from the dashboard: that of judged.py with the account that the operator has chosen, and with a pause instead of an end when its included usage is up.

app/desk.py leaves account.json in the folder of the attempt, and BenchRunner.exe names that folder in ONI_BENCH_DESK. The agent program never hears of it, and nothing in it is secret:

    provider    codex or claude
    home        the folder in which that program keeps its sign-in, or null for its usual one. Only the program itself reads what is in there
    who, salt   a hash of the account that was checked, to notice another one
    threshold   pause when a usage window has reached this many percent. 100 is all of the included usage

A hold. When a window reaches the threshold or the provider refuses a request because the usage is up, nothing more is approved for the model, and the file hold in the session makes the
controller start no call and lets time stop inside an advance. hold.json beside account.json tells the dashboard. The operator answers with the file resume there, or stops the attempt.
Nobody else ends a hold, whatever the windows say. Before it ends, the account and its usage are looked at again, and unless everything is confirmed it stays. Then the approvals that have
waited are given, so what the model has asked for is done once. The clock of the attempt stands still meanwhile, and no history, log or result has a word about it.
"""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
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

    def show(self, why, looked=None):
        history.replace(self.desk / 'hold.json', json.dumps(dict(kind='allowance', why=why, since=self.since, looked=looked)))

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
    """What the log of the session leaves out: everything about the account and its usage"""
    text = json.dumps(message)
    return any(word in text for word in ('"account/', '"rateLimits"', '"rate_limits"', '"rate_limit', 'usageLimitExceeded', '"get_usage"', '"account"'))


class Guarded(judged.Judged):
    def __init__(self, folder, policy, *given):
        super().__init__(folder, *given)
        self.policy, self.span, self.later = policy, None, []

    # ---- the clock
    def elapsed(self, now):
        return now - self.began - scored.excluded(self.folder, until=now)

    def silent(self, now):
        return now - self.server.last - scored.excluded(self.folder, since=self.server.last, until=now)

    # ---- the hold
    def left(self, why):
        if self.span is None and not self.submitted:
            self.span = scored.begin(self.folder, 'allowance')
            history.replace(self.folder / 'hold', 'allowance')
            self.policy.since = round(time.time(), 1)
            self.policy.show(USED_UP if why.startswith('limit reached') else why)

    def exhausted(self, error):
        if error.get('codexErrorInfo') != 'usageLimitExceeded' and 'usage limit' not in (error.get('message') or '').lower():
            return False
        self.left(USED_UP)
        return True

    def look(self):
        if self.span is None:
            return
        if self.policy.asked():
            try:
                self.policy = replace(Policy.of(self.policy.desk), since=self.policy.since)           # the threshold may be another one now
                why = self.policy.problem(self.server)
            except (OSError, ValueError, KeyError, codex.Stop) as error:
                why = f'the usage could not be read: {error}'
            if why:
                return self.policy.show(why, round(time.time(), 1))
            self.limits.used_percent = self.policy.threshold
            self.server.pull('account/rateLimits/updated')          # older than what was just read
            self.go_on()

    def settle(self):
        """The clock goes on where it stood, as if there had been no hold."""
        n = scored.forget(self.folder, self.span)
        self.span = None
        self.began, self.at, self.server.last = self.began + n, self.at + n, time.monotonic()
        self.account()
        (self.policy.desk / 'hold.json').unlink(missing_ok=True)

    def go_on(self):
        self.settle()
        (self.folder / 'hold').unlink(missing_ok=True)
        later, self.later = self.later, []
        for asked in later:
            self._asked(*asked)

    def _asked(self, *asked):
        if self.span is not None and not self.submitted:
            self.later.append(asked)
        else:
            super()._asked(*asked)

    def _item(self, t, done, item):
        super()._item(t, done, item)
        call = self.calls.get(item.get('id'))
        if done and call:               # what the program has measured has the holds in it
            call['durationMs'] = round(1000 * (call['ended'] - call['started']))

    def summary(self):
        return {k: v for k, v in super().summary().items() if k != 'windowsAtTheEnd'}

    # ---- the session
    def run(self, cwd):
        try:
            super().run(cwd)
        finally:
            if self.span is not None:       # The end of the attempt comes from elsewhere. Nothing that has waited is carried out any more.
                self.settle()

    def play_on(self):
        """After a turn that ended because the usage was up: another one in the same conversation, once the operator has said so"""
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
