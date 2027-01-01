"""The contestant of an attempt with an evaluation, such as First Night. contestant.py starts it when the run's config.json has one.

It is the session of contestant.py with three differences. The first claim of ending.json ends it, whoever makes that claim, and the turn is interrupted at once. It keeps accounts.json, from
which get_budget and advance tell the agent what is left. And it writes what Codex shows of the model into the history: messages, summaries of the reasoning, web searches and the use of
tokens. The reasoning itself is not kept anywhere.
"""
import functools
import hashlib
import json
import os
import time

import codex
import config
import contestant
import ending
import history

USAGE = 'thread/tokenUsage/updated'


class Judged(codex.Contest):
    def __init__(self, folder, *given):
        super().__init__(*given)
        self.folder, self.log, self.windows, self.stopping = folder, history.History(folder, 'driver'), None, False
        self.open = set()           # tool calls that the model has made and that have no answer yet
        self.unreported = False     # Did the last reply come without a report of its tokens?

    def account(self):
        used = self.usage.total['inputTokens'] + self.usage.total['outputTokens']
        history.replace(self.folder / 'accounts.json', json.dumps(dict(
            began=self.began, at=self.at, wall_seconds=self.limits.wall_s, tokens=self.limits.total_tokens, used=used, conversation=getattr(self.server, 'conversation', None) or self.thread)))

    def play_on(self):
        """What there is to do after the turn of the model, see guarded.py"""

    def run(self, cwd):
        super().run(cwd)
        self.play_on()
        if not self.submitted:
            ending.claim(self.folder, 'failure', 'contestant_exit', 'driver', 'the model ended its turn without surrender')

    def _turn(self, text):
        self.at = time.time() - (time.monotonic() - self.began)
        self.account()
        self.log.note('turn_started', prompt=text, instructions=self.base, model=self.setup.model, effort=self.setup.effort, budget=history.budget(self.folder))
        super()._turn(text)

    def _ended(self, now, got):
        if not self.submitted and ending.there(self.folder):
            self.interrupt()
            self.submitted = time.monotonic()       # from here on nothing is approved, and a last report of tokens has a moment to arrive
            return False
        return super()._ended(now, got)

    def interrupt(self):
        if not self.stopping:
            self.stopping = True
            super().interrupt()

    def failed(self, code, detail):
        ending.claim(self.folder, *(lambda outcome, reason, what: (outcome, reason, 'driver', what))(*ending.of_stop(code, detail)))

    def _message(self, at, m):
        method, p = m.get('method'), m.get('params') or {}
        if self.submitted and method == 'turn/completed':
            self.turns.append(dict(status=p['turn']['status'], durationMs=p['turn'].get('durationMs'), ended=round(at - self.began, 3)))
            return True
        replies, declined = len(self.usage.replies), len(self.declined)
        try:
            return super()._message(at, m)
        finally:                    # A Stop is about something that has happened too.
            if method == USAGE:
                self.account()
                if len(self.usage.replies) > replies:
                    self.unreported = False
                    self.log.note('model_reply', tokens={k: v for k, v in self.usage.replies[-1].items() if k != 't'}, used=self.usage.total)
            elif method == 'account/rateLimits/updated':
                self.windows = {w: (p.get('rateLimits') or {}).get(w) for w in ('primary', 'secondary')}
            elif method in ('item/started', 'item/completed'):
                self.unreported = True
                if method == 'item/completed':
                    self.tell(p['item'])
            for call in self.declined[declined:]:
                self.log.note('call_declined', tool=call['tool'], arguments=call['arguments'], why='made in the same reply as an advance, before its answer')

    def tell(self, item):
        kind = item.get('type')
        if kind == 'agentMessage':
            self.log.note('agent_message', text=item.get('text'))
        elif kind == 'reasoning' and item.get('summary'):
            self.log.note('reasoning_summary', summary=item['summary'])
        elif kind == 'webSearch':
            # Codex tells the query and what was opened. The results go to the model only, unless a later version has them here.
            self.log.note('web_search', **{k: v for k, v in item.items() if k not in ('type', 'id')})

    def summary(self):
        return dict(super().summary(), usageComplete=not self.unreported, windowsAtTheEnd=self.windows)


def options(folder):
    """What contestant.play needs besides that of an ordinary run"""
    return dict(make=functools.partial(Judged, folder), reasoning=False)


def finish(folder, run, done):
    """Whatever has happened, there is an end afterwards. The exit code says whether it counts."""
    if done['stopped']:
        outcome, reason, detail = ending.of_stop(**done['stopped'])
        ending.claim(folder, outcome, reason, 'driver', detail)
    done['ending'] = ending.read(folder) or dict(outcome='invalid', reason='infrastructure_failure', detail='nobody has said why it ended')
    (folder / 'hold').unlink(missing_ok=True)
    contestant.record(folder, run, done)
    return 0 if done['ending']['outcome'] in ending.JUDGED else 1


def begin(folder, run):
    """The prompt of a new attempt. Its first line in the history"""
    text = contestant.prompt(folder, run)
    history.History(folder, 'driver').note('attempt', session=folder.name, config=run['config'], config_id=run['id'], settings=run['settings'], save={k: run['save'].get(k) for k in ('seed', 'sha256')},
                                           evaluation=run['evaluation'], custom_prompt='prompt' in run, prompt_sha256=hashlib.sha256((folder / 'prompt.txt').read_bytes()).hexdigest())
    return text


def trial(folder, program, run):
    import guarded
    desk, out = os.environ.pop('ONI_BENCH_DESK', None), folder / 'codex'          # The agent program must not hear of the first.
    out.mkdir()                     # Fails if a session was already played here. There is no second try.
    text = begin(folder, run)
    try:
        setup, limits, base, more = guarded.prepare(folder, run, desk, program, out)
        done = contestant.play(text, setup, limits, base, program, out, folder, config.PROJECT / run['profile']['server'], **more)
    except codex.Stop as stop:
        done = dict(stopped=dict(code=stop.code, detail=stop.detail))
    except Exception as error:      # The controller only sees that this process is gone.
        ending.claim(folder, 'invalid', 'infrastructure_failure', 'driver', repr(error))
        raise
    return finish(folder, run, done)
