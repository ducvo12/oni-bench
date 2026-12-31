"""Runs one session of the installed Claude Code (`claude -p` with JSON lines) and speaks for it like the app server of codex.py, so that the rest of the driver is the same for both.

The program is used as it is installed and signs in by itself. This module sends it the prompt, answers whether a tool may be used, and reads what it reports. It never sees a token.

    Tools       Only the MCP server of the run and, if the run has web access, WebSearch. Every built-in tool, customization, plugin, hook, skill and other server is off. What the program
                then says it has is compared before the first answer of the model counts, and every single call is asked for here. WebFetch stays off: it would fetch from this computer.
    Usage       Tokens are those of each reply of the model as the service reports them. A web search is a request of its own, whose tokens are added with the next reply.
    Paid use    The program reads the plan's windows and says whether usage credits can pay (extra_usage.is_enabled). Only a plain "no" is good enough, together with a sign-in with a
                Claude subscription and without any API key. Whatever is missing or new is a reason not to run.

Checked offline with Claude Code 2.1.353, see tests/test_claude.py. The interface is that of the Claude Agent SDK for TypeScript, as documented at code.claude.com/docs/en/agent-sdk.
"""
from collections import deque
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

import codex
from codex import Stop

REAL = 'anthropic'
SEARCH = 'WebSearch'
EFFORTS = 'low', 'medium', 'high', 'xhigh', 'max'
WINDOWS = dict(session='5 hours', weekly_all='7 days', weekly_scoped='7 days')
LOOKS = 60, 5               # seconds between two looks at the usage, and how many of them in a row can fail
ANSWER_CHARACTERS = 500000
# Only for the process of this session. Nothing is retried, replaced or done on the side without the driver noticing.
SETTINGS = dict(DISABLE_AUTOUPDATER='1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1', ENABLE_TOOL_SEARCH='false', DISABLE_COMPACT='1', DISABLE_AUTO_COMPACT='1', MCP_TOOL_TIMEOUT='2000000000',
                CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT='0', MAX_MCP_OUTPUT_TOKENS=str(ANSWER_CHARACTERS), CLAUDE_CODE_MAX_RETRIES='0', CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK='1', CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK='1',
                CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK='1', CLAUDE_CODE_DISABLE_BACKGROUND_TASKS='1')
PRIVATE = 'email', 'organization', 'signature'


def command():
    """What starts Claude Code. ONI_BENCH_CLAUDE names another program, for the offline tests a Python file, tests/fakeclaude.py."""
    path = os.environ.get('ONI_BENCH_CLAUDE') or shutil.which('claude') or str(Path.home() / '.local/bin/claude.exe')
    return [sys.executable, '-B', path] if path.endswith('.py') else [os.path.realpath(path)]


def environment(home=None, source=None):
    """Without anything that could choose another account, service or way of paying"""
    return dict({k: v for k, v in codex.clean_environment(source).items() if 'CLAUDE' not in k.upper()}, **SETTINGS, **(dict(CLAUDE_CONFIG_DIR=str(home)) if home else {}))


def arguments_for(setup, serve=None, base='', keep=False):
    servers = {setup.server: dict(type='stdio', command=serve[0], args=serve[1:])} if serve else {}
    return ['-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--include-partial-messages', '--restricted', '--setting-sources', '', '--strict-mcp-config',
            '--mcp-config', json.dumps(dict(mcpServers=servers)), '--tools', SEARCH if setup.web else '', '--disable-slash-commands', '--permission-prompt-tool', 'stdio', '--permission-mode', 'default',
            *([] if keep else ['--no-session-persistence']), '--model', setup.model, *(['--effort', setup.effort] if setup.effort in EFFORTS else []), *(['--system-prompt', base] if base else [])]


class Room:
    """An empty folder whose name says nothing. Claude Code tells the model where it runs, and the session folder has the name of the user and of the run in it."""

    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix='game-', dir=os.environ.get('PUBLIC') or os.environ['SystemDrive'] + '\\Users\\Public'))

    def close(self):
        for _ in range(100):            # until the last program that ran in it is gone
            shutil.rmtree(self.path, ignore_errors=True)
            if not self.path.exists():
                break
            time.sleep(.05)


def used(models):
    """The totals of the program's own ledger, also with requests that were made on the side"""
    def total(key):
        return sum(m.get(key) or 0 for m in models.values())
    fresh, read, written = total('inputTokens'), total('cacheReadInputTokens'), total('cacheCreationInputTokens')
    return dict(inputTokens=fresh + read + written, cachedInputTokens=read, cacheWriteInputTokens=written, outputTokens=total('outputTokens'), reasoningOutputTokens=total('thinkingTokens'))


class Server(codex.AppServer):
    """Claude Code behind the methods and messages of codex.AppServer that codex.Contest uses"""

    def __init__(self, program, setup, base, serve, log_path, home=None, given=None, reasoning=False, secret=lambda message: False, provider=REAL):
        self.setup, self.provider, self.room = setup, provider, Room()
        self.ready, self.hello, self.version = deque(), {}, None
        self.reply, self.main = None, dict.fromkeys(codex.USAGE, 0)          # the reply that comes in, and the tokens of those that are whole
        self.side, self.told, self.thought = dict.fromkeys(codex.USAGE, 0), None, False
        self.asked, self.active, self.uses = deque(), None, {}              # permissions to be asked for, the call that goes on, and what was asked with each number
        self.error, self.turns, self.checked = None, 0, False
        self.looked, self.failures, self.stale = time.monotonic(), 0, False
        try:
            super().__init__([*program, *arguments_for(setup, serve, base)], self.room.path, log_path, dict(environment(home), **(given or {})), setup.server, reasoning, secret)
        except OSError:
            self.room.close()
            raise

    def close(self):
        super().close()
        self.room.close()

    def _record(self, way, message, at):
        if not self.secret(message):
            super()._record(way, without_private(message), at)

    # ---- to the program
    def control(self, subtype, timeout=30, **more):
        self._id += 1
        key = f'c{self._id}'
        super().send(dict(type='control_request', request_id=key, request=dict(subtype=subtype, **more)))
        return self._answer(key, subtype, timeout) if timeout else key

    def send(self, message):
        """The answers of codex.Contest to what this class asks it"""
        key = message.get('id')
        if key not in self.uses:
            return super().send(message)
        use, yes = self.uses[key], (message.get('result') or {}).get('action') == 'accept'
        if yes:
            self.active = use['id']
            self.ready.append((time.monotonic(), dict(method='item/started', params=dict(item=self.search(use) if use['name'] == SEARCH else self.call(use)))))
        self.permit(key, use, yes)

    def permit(self, key, use, yes, why='This call was not carried out. It was made in the same reply as another one that ended the turn, before its answer was known.'):
        super().send(dict(type='control_response', response=dict(subtype='success', request_id=key, response=dict(behavior='allow', updatedInput=use['input']) if yes else dict(behavior='deny', message=why))))

    def request(self, method, params, timeout=30):
        return getattr(self, 'do_' + method.replace('/', '_'))(params, timeout)

    def do_initialize(self, params, timeout):
        self.hello = self.control('initialize', timeout)
        self.version = self.hello.get('claude_code_version')
        return self.hello

    def start(self):
        self.do_initialize(None, 60)

    def do_thread_start(self, params, timeout):
        return dict(thread=dict(id='claude', cliVersion=self.version, ephemeral=True), model=self.setup.model, reasoningEffort=self.setup.effort, modelProvider=self.provider, serviceTier=None, instructionSources=[])

    def do_mcpServerStatus_list(self, params, timeout):
        until = time.monotonic() + timeout
        while True:
            servers = self.control('mcp_status')['mcpServers']
            if len(servers) >= bool(self.setup.tools) and all(s['status'] != 'pending' for s in servers) or time.monotonic() > until:        # empty until it has begun
                break
            time.sleep(.2)
        return dict(data=[dict(name=s['name'], tools={t['name']: t for t in s.get('tools') or []}) for s in servers])

    def do_turn_start(self, params, timeout):
        self.turns += 1
        self.error = None
        super().send(dict(type='user', message=dict(role='user', content=[dict(type='text', text=i['text']) for i in params['input']]), parent_tool_use_id=None, session_id=''))
        return dict(turn=dict(id=f't{self.turns}'))

    def do_turn_interrupt(self, params, timeout):
        return self.control('interrupt', timeout)

    # ---- from the program
    def receive(self, timeout):
        """The next message in the words of the app server"""
        if self.ready:
            return self.ready.popleft()
        got = super().receive(timeout)
        if got:
            for message in self.translate(got[1]):
                self.ready.append((got[0], message))
        self.permissions()
        return self.ready.popleft() if self.ready else None

    def next(self, timeout):
        """While the session goes on, the usage is looked at now and then."""
        if self.turns and self.provider == REAL and (self.stale and not self.active or time.monotonic() - self.looked > LOOKS[0]):
            self.stale, self.looked = False, time.monotonic()
            self.uses[self.control('get_usage', None, skip_behaviors=True)] = None
        return super().next(timeout)

    def permissions(self):
        """One at a time, and only once the reply that asks is whole and its tokens are counted."""
        while self.asked and self.reply is None and self.active is None and not any('id' in m and 'method' in m for _, m in self.ready):
            key, use = self.asked.popleft()
            self.uses[key] = use
            own = f'mcp__{self.setup.server}__'
            if use['name'] == SEARCH and self.setup.web:
                self.ready.append((time.monotonic(), dict(id=key, method='webSearch', params=dict(item=self.search(use)))))
            elif self.setup.server and use['name'].startswith(own):
                self.ready.append((time.monotonic(), dict(id=key, method='mcpServer/elicitation/request', params=dict(
                    serverName=self.setup.server, threadId='claude', mode='form', message='', _meta=dict(codex_approval_kind='mcp_tool_call', tool_name=use['name'][len(own):], tool_params=use['input'])))))
            else:
                self.ready.append((time.monotonic(), dict(id=key, method='claude/can_use_tool', params=dict(_meta=dict(tool_params=dict(tool=use['name'], input=use['input']))))))

    def call(self, use, **more):
        return dict(dict(type='mcpToolCall', id=use['id'], server=self.setup.server, tool=use['name'].rpartition('__')[2], arguments=use['input'], status='inProgress', durationMs=None, error=None, result=None), **more)

    def search(self, use, **more):
        return dict(type='webSearch', id=use['id'], query=use['input'].get('query'), action=dict(type='search', query=use['input'].get('query')), **more)

    def translate(self, m):
        kind = m.get('type')
        what = getattr(self, 'on_' + str(kind), None)
        return [] if what is None or m.get('parent_tool_use_id') else list(what(m) or [])

    def on_control_response(self, m):
        r = m['response']
        key, bad = r['request_id'], r['subtype'] == 'error'
        if key in self.uses and self.uses[key] is None:         # get_usage of next(), which nobody waits for
            del self.uses[key]
            yield from self.usage({} if bad else r.get('response') or {})
        else:
            yield dict(id=key, error=dict(message=r.get('error'))) if bad else dict(id=key, result=r.get('response') or {})

    def on_control_request(self, m):
        r = m['request']
        if r.get('subtype') == 'can_use_tool':
            self.asked.append((m['request_id'], dict(id=r['tool_use_id'], name=r['tool_name'], input=r.get('input') or {})))
        else:
            yield dict(id=m['request_id'], method=f'claude/{r.get("subtype")}', params={})

    def on_system(self, m):
        if m.get('subtype') == 'init':
            self.conversation = m.get('session_id')
            want = sorted([f'mcp__{self.setup.server}__{t}' for t in self.setup.tools] + [SEARCH] * self.setup.web)
            if sorted(m['tools']) != want:
                raise Stop('unexpected_tools', str(sorted(set(m['tools']) ^ set(want))))
            servers = [(s['name'], s['status']) for s in m['mcp_servers']]
            if servers != ([(self.setup.server, 'connected')] if self.setup.tools else []):
                raise Stop('mcp_lost', str(servers))
            if m.get('permissionMode') != 'default' or m.get('skills') or m.get('slash_commands') or m.get('fast_mode_state') != 'off':
                raise Stop('session_not_as_asked', str({k: m.get(k) for k in ('permissionMode', 'skills', 'slash_commands', 'fast_mode_state')}))
            if self.provider == REAL and m.get('apiKeySource') != 'none':
                raise Stop('paid_state', f'the program uses a key ({m.get("apiKeySource")})')
            self.checked = True
            yield self.model(m['model'])
        elif m.get('subtype') == 'compact_boundary':
            yield dict(method='thread/compacted', params={})

    def model(self, name):
        return dict(method='thread/settings/updated', params=dict(threadSettings=dict(model=name, effort=self.setup.effort, serviceTier=None)))

    def on_stream_event(self, m):
        e = m['event']
        if e['type'] == 'message_start':
            yield from self.whole()
            if not self.checked:
                raise Stop('session_not_as_asked', 'the program did not say which tools it has')
            self.reply = dict(e['message'].get('usage') or {})
            yield self.model(e['message']['model'])
        elif e['type'] == 'message_delta' and self.reply is not None:
            self.reply.update({k: v for k, v in (e.get('usage') or {}).items() if v is not None})
        elif e['type'] == 'message_stop':
            yield from self.whole()

    def whole(self):
        """The reply is over. Its tokens count."""
        if self.reply is None:
            return
        r, self.reply = self.reply, None
        fresh, read, written = (r.get(k) or 0 for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
        thought = (r.get('output_tokens_details') or {}).get('thinking_tokens')
        self.thought |= thought is not None
        for key, n in dict(inputTokens=fresh + read + written, cachedInputTokens=read, cacheWriteInputTokens=written, outputTokens=r.get('output_tokens') or 0, reasoningOutputTokens=thought or 0).items():
            self.main[key] += n
        yield self.count()

    def count(self):
        total = {k: self.main[k] + self.side[k] for k in codex.USAGE}
        total['totalTokens'] = total['inputTokens'] + total['outputTokens']
        self.told = total
        return dict(method='thread/tokenUsage/updated', params=dict(threadId='claude', turnId=f't{self.turns}', tokenUsage=dict(total=total)))

    def ledger(self, models):
        """What the program has counted beyond the replies of the conversation"""
        if models and self.reply is None:
            seen = used(models)
            self.thought |= any('thinkingTokens' in m for m in models.values())
            self.side = {k: max(self.side[k], seen.get(k, 0) - self.main[k]) for k in codex.USAGE}

    def on_assistant(self, m):
        self.error = m.get('error') or self.error
        for part in m['message'].get('content') or []:
            if part['type'] == 'text' and part['text'] and not m.get('error'):
                yield dict(method='item/completed', params=dict(item=dict(type='agentMessage', id=m.get('uuid'), text=part['text'])))
            elif part['type'] == 'thinking' and part.get('thinking'):       # The service gives a summary of it or nothing.
                yield dict(method='item/completed', params=dict(item=dict(type='reasoning', id=m.get('uuid'), summary=[part['thinking']])))

    def on_user(self, m):
        parts = m['message'].get('content')
        for part in parts if isinstance(parts, list) else []:
            use = next((u for u in self.uses.values() if u and u['id'] == part.get('tool_use_id')), None) if part.get('type') == 'tool_result' else None
            if use is None or use['id'] != self.active:
                continue                # one that was not permitted
            self.active = None
            content = part.get('content')
            text = content if isinstance(content, str) else ''.join(c.get('text') or '' for c in content or [])
            if use['name'] == SEARCH:
                self.stale = True
                yield dict(method='item/completed', params=dict(item=self.search(use, results=text)))
            elif part.get('is_error') and not text.startswith('{'):         # The server of the game answers in JSON, so this is from the program.
                raise Stop('mcp_lost', text[:300])
            else:
                yield dict(method='item/completed', params=dict(item=self.call(use, status='completed', result=dict(content=[dict(type='text', text=text)]))))

    def on_rate_limit_event(self, m):
        info = m.get('rate_limit_info') or {}
        self.stale = True
        if info.get('overageEnabled') or info.get('isUsingOverage'):
            yield bucket(problem=PAID)
        elif info.get('status') == 'rejected':
            yield bucket(rateLimitReachedType='rejected')

    def usage(self, answer):
        self.ledger((answer.get('session') or {}).get('model_usage'))
        windows, why = plan(answer)
        self.failures = self.failures + 1 if why == UNKNOWN else 0
        if why and (why != UNKNOWN or self.failures >= LOOKS[1]):
            yield bucket(problem=why)
        elif windows:
            yield bucket(primary=dict(usedPercent=max(w['used'] for w in windows)))

    def on_result(self, m):
        yield from self.whole()
        self.ledger(m.get('modelUsage'))
        if self.told and any(self.main[k] + self.side[k] != self.told[k] for k in codex.USAGE if k != 'totalTokens'):
            yield self.count()
        bad = m.get('is_error') or m.get('subtype') != 'success'
        status = 'interrupted' if m.get('terminal_reason') in ('aborted_streaming', 'aborted_tools') else 'failed' if bad else 'completed'
        limit = self.error == 'rate_limit' or m.get('api_error_status') == 429
        yield dict(method='turn/completed', params=dict(threadId='claude', turn=dict(id=f't{self.turns}', status=status, durationMs=m.get('duration_ms'), error=dict(
            message=str(m.get('result') or m.get('errors') or m.get('subtype'))[:500], codexErrorInfo='usageLimitExceeded' if limit else self.fault(m)) if bad else None)))

    def fault(self, m):
        """The kind of a failure. The service gives a status, and without one the way to it can be broken."""
        status, self.error, was = m.get('api_error_status'), None, self.error
        if status is not None:
            return 'server_error' if status >= 500 or status == 408 else was
        return 'server_error' if was in (None, 'unknown') and re.search(r'connection|network|socket|timed? ?out', str(m.get('result')), re.I) else was


def without_private(value):
    if isinstance(value, dict):
        return {k: '<private>' if k in PRIVATE and v else without_private(v) for k, v in value.items()}
    return [without_private(v) for v in value] if isinstance(value, list) else value


# ---- the account

PAID = 'usage credits could pay for this account'
UNKNOWN = 'the usage was not reported'


def bucket(**facts):
    """In the shape of the usage reports of Codex, which codex.window_problem reads"""
    return dict(method='account/rateLimits/updated', params=dict(rateLimits=facts))


def plan(answer):
    """(the usage windows, why it is not certain that nothing but included usage is spent, or None) of an answer to get_usage"""
    limits = answer.get('rate_limits')
    rows = limits.get('limits') if isinstance(limits, dict) else None
    if not answer.get('rate_limits_available', True) or not isinstance(rows, list) or not rows:
        return [], UNKNOWN
    windows = {}
    for row in rows:
        if type(row.get('percent')) not in (int, float):
            return [], UNKNOWN
        scope = ((row.get('scope') or {}).get('model') or (row.get('scope') or {}).get('surface') or {}).get('display_name')
        name = WINDOWS.get(row.get('kind'), str(row.get('kind')).replace('_', ' ')) + (f', {scope}' if scope else '')
        windows[name] = dict(name=name, used=row['percent'], resets=row.get('resets_at'))
    extra = limits.get('extra_usage')
    if not isinstance(extra, dict) or 'is_enabled' not in extra:
        return [*windows.values()], 'it was not reported whether usage credits could pay'
    return [*windows.values()], None if extra['is_enabled'] is False else PAID


def standing(server, used_percent):
    """As codex.standing"""
    who, answer = server.hello.get('account') or {}, server.control('get_usage', skip_behaviors=True)
    name, (windows, why) = who.get('subscriptionType') or answer.get('subscription_type'), plan(answer)
    most = max((w['used'] for w in windows), default=0)
    if not who.get('email'):
        why = 'not signed in with a Claude subscription'
    elif who.get('apiProvider') != 'firstParty' or who.get('apiKeySource') not in (None, 'none') or not name:
        why = f'not signed in with a Claude subscription ({who.get("apiProvider")}, {who.get("apiKeySource")}, {name})'
    elif not why and most >= used_percent:
        why = f'a usage window is at {most:g} percent'
    return dict(who='|'.join(str(who.get(k)) for k in ('email', 'organization')) if who.get('email') else None, plan=name, windows=windows, problem=why, full=bool(windows) and most >= used_percent)


def look(home, used_percent):
    """As codex.look"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
        server = Server(command(), codex.Setup('sonnet', 'low', False), '', None, Path(room) / 'look.jsonl', home, secret=lambda message: True)
        try:
            server.start()
            return standing(server, used_percent)
        finally:
            server.close()


def steady_account(server, used_percent):
    now = standing(server, used_percent)
    if now['problem']:
        raise Stop('paid_state', now['problem'])


def models_of(hello):
    """The models that this account is offered, by the names that stay the same. The entry default is one of the others."""
    out = {}
    for m in sorted(hello.get('models') or [], key=lambda m: m['value'] == 'default'):
        name = m.get('resolvedModel') or m['value']
        shown = (m.get('description') or '').partition(' \N{MIDDLE DOT} ')[0].strip()          # such as Sonnet 5.5
        out.setdefault(name, dict(id=name, name=shown if m['value'] != 'default' and 0 < len(shown) < 40 else name, efforts=[e for e in m.get('supportedEffortLevels') or [] if e in EFFORTS] or ['default'], web=True))
    return [*out.values()]


def offered(home=None):
    """Asks the program alone: without a sign-in, a request to a model or the usual folder unless home names one"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
        server = Server(command(), codex.Setup('sonnet', 'low', False), '', None, Path(room) / 'check.jsonl', home or room, secret=lambda message: True)
        try:
            server.start()
            return models_of(server.hello)
        finally:
            server.close()


def check_model(setup, home=None):
    found = [m for m in offered(home) if m['id'] == setup.model]
    if not found or setup.effort not in found[0]['efforts']:
        raise Stop('model_unavailable', f'{setup.model} with {setup.effort} effort is not offered by the installed Claude Code')


def ready(program, out, setup, limits, home=None):
    """Everything that can be known without asking the model. What contestant.ready does for Codex"""
    server = Server(program, setup, '', None, out / 'check.jsonl', home, secret=lambda message: True)
    try:
        server.start()
        if setup.model not in [m['id'] for m in models_of(server.hello)]:
            raise Stop('model_unavailable', f'{setup.model} is not offered to this account')
        steady_account(server, limits.used_percent)
    finally:
        server.close()


def connection(program, setup, base, out, secret, reasoning=False, home=None, given=None, provider=REAL):
    """For contestant.play. given: more environment, for the offline tests"""
    return lambda serve: Server(program, setup, base, serve, out / 'events.jsonl', home, given, reasoning, secret, provider)
