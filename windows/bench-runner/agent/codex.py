"""Runs one Codex session through `codex app-server` and stops it at the first thing that is not expected.

Nothing here knows about the game. contestant.py supplies the model, the prompt, the allowed tools and the game check.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

# ChatGPT plans with a fixed price and included Codex use. Usage-based, enterprise and unknown plans are refused.
# The plan alone is never enough: subscription_problem() also needs open usage windows and no paid credits.
PLANS = ('go', 'plus', 'pro', 'prolite', 'promax', 'team')
# Built-in abilities the contestant must not have. The one-model catalogue removes what these leave.
FEATURES_OFF = ('shell_tool unified_exec apps plugins remote_plugin hooks multi_agent multi_agent_v2 browser_use '
                'browser_use_external computer_use in_app_browser image_generation goals view_image sleep_tool tool_suggest '
                'memories skill_mcp_dependency_install workspace_dependencies code_mode_host unbounded_connection_retries '
                'fast_mode').split()
QUIET_ITEMS = ('userMessage', 'reasoning', 'agentMessage')
USAGE = ('totalTokens', 'inputTokens', 'cachedInputTokens', 'cacheWriteInputTokens', 'outputTokens', 'reasoningOutputTokens')
PRIVATE = ('email', 'userId', 'accountId', 'workspaceName', 'installationId', 'serverName', 'codexHome', 'userAgent')


class Stop(Exception):
    def __init__(self, code, detail=''):
        super().__init__(f'{code}: {detail}' if detail else code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Setup:
    """What one session asks for. server and tools stay empty for a session without game tools."""
    model: str
    effort: str
    web: bool
    server: str = ''
    tools: tuple = ()
    tool_timeout_s: int = 240
    alone: tuple = ()           # Tools after which the other calls of the same reply are declined, because the model made them before it knew the answer.
    answer_tokens: int = None   # Longest tool answer the model gets whole. None leaves it to Codex, which cuts out the middle of longer ones.


@dataclass
class Limits:
    wall_s: float = 900         # From the start of the turn.
    idle_s: float = 240         # Without any message from Codex. The longest wait takes about 100 s.
    total_tokens: int = 100000  # Cumulative input plus output. Cached and reasoning tokens are parts of these. Checked after each reply.
    used_percent: float = 50    # Of any subscription window. At 100 Codex could turn to paid credits.
    most = 95                   # What used_percent can be. See guarded.py for 100

    def __post_init__(self):
        if min(vars(self).values()) <= 0 or self.used_percent > self.most:
            raise ValueError(f'limits must be positive, and used_percent at most {self.most}')


def command():
    """What starts Codex. ONI_BENCH_CODEX names another program. The offline tests name a Python file, tests/fakecodex.py."""
    path = os.environ.get('ONI_BENCH_CODEX') or shutil.which('codex') or str(Path(os.environ['LOCALAPPDATA']) / 'Programs/OpenAI/Codex/bin/codex.exe')
    return [sys.executable, '-B', path] if path.endswith('.py') else [os.path.realpath(path)]


def clean_environment(source=None):
    """Without keys, tokens and settings that could change the account, provider or address Codex uses."""
    bad = ('OPENAI', 'CODEX', 'AZURE', 'ANTHROPIC', 'API_KEY', 'APIKEY', 'TOKEN', 'SECRET', 'PASSWORD', 'BASE_URL')
    return {k: v for k, v in (source or os.environ).items() if not any(b in k.upper() for b in bad)}


def environment(home=None):
    """home: the folder of another sign-in than the usual one"""
    return dict(clean_environment(), **(dict(CODEX_HOME=str(home)) if home else {}))


def one_model_catalog(catalog, setup):
    """Codex's own entry for the model, without its JavaScript tool, subagents, shell and patching.
    Built-in web search is only offered when the reduced request form (use_responses_lite) is off."""
    found = [m for m in catalog['models'] if m['slug'] == setup.model]
    if len(found) != 1 or setup.effort not in [r['effort'] for r in found[0]['supported_reasoning_levels']]:
        raise Stop('model_unavailable', f'{setup.model} with {setup.effort} effort is not in the Codex catalogue')
    if setup.web and not found[0].get('web_search_tool_type'):
        raise Stop('model_unavailable', f'{setup.model} has no built-in web search')
    return dict(models=[dict(found[0], tool_mode='direct', multi_agent_version=None, experimental_supported_tools=[],
                             shell_type='disabled', apply_patch_tool_type=None, supports_search_tool=False, upgrade=None,
                             use_responses_lite=False, web_search_tool_type='text')])


def arguments_for(settings, features_off=FEATURES_OFF):
    """Settings for this process only. Nothing is written to the user's Codex folder. JSON values are valid TOML."""
    out = ['app-server']
    for key, value in settings.items():
        out += ['-c', f'{key}={json.dumps(value)}']
    for feature in features_off:
        out += ['--disable', feature]
    return out


def contest_settings(catalog_file, setup, command=None, others=()):
    """others: MCP servers from the user's own settings, turned off for this process."""
    own = f'mcp_servers.{setup.server}.'
    game = {own + 'command': command[0], own + 'args': command[1:], own + 'enabled_tools': list(setup.tools),
            own + 'default_tools_approval_mode': 'prompt', own + 'startup_timeout_sec': 15, own + 'tool_timeout_sec': setup.tool_timeout_s} if command else {}
    return {
        'model': setup.model, 'model_reasoning_effort': setup.effort, 'model_catalog_json': str(catalog_file),
        'web_search': 'live' if setup.web else 'disabled', 'notify': [], 'project_doc_max_bytes': 0,
        'skills.bundled.enabled': False, 'skills.include_instructions': False,
        'include_permissions_instructions': False, 'include_apps_instructions': False,
        'include_environment_context': False, 'include_collaboration_mode_instructions': False,
        'tools.experimental_request_user_input.enabled': False, 'tools.update_plan.enabled': False,
        **({'tool_output_token_limit': setup.answer_tokens} if setup.answer_tokens else {}),
        **game, **{f'mcp_servers.{name}.enabled': False for name in others}}


def scrub(value, own):
    """own: the name of the run's MCP server, which is not private."""
    if isinstance(value, dict):
        return {k: '<private>' if k in PRIVATE and isinstance(v, str) and v != own else scrub(v, own) for k, v in value.items()}
    return [scrub(v, own) for v in value] if isinstance(value, list) else value


def without_reasoning(value):
    """A message for the log without the private reasoning of the model. What Codex offers as a summary stays."""
    if isinstance(value, dict):
        if value.get('type') == 'reasoning':
            return {k: v for k, v in value.items() if k in ('id', 'type', 'summary')}
        if value.get('method') == 'item/reasoning/textDelta':
            return dict(method=value['method'], params='<private>')
        return {k: without_reasoning(v) for k, v in value.items()}
    return [without_reasoning(v) for v in value] if isinstance(value, list) else value


class AppServer:
    """One child process speaking JSON lines. Requests go one at a time."""

    def __init__(self, command, cwd, log_path, environment=None, own='', reasoning=True, secret=lambda message: False):
        """reasoning: may the log have the reasoning of the model, if Codex sends it? secret: is this a message that the log must not have at all?"""
        self.own, self.reasoning, self.secret = own, reasoning, secret
        self.began = self.last = time.monotonic()
        self._id, self._waiting, self._lines = 0, [], queue.Queue()
        self.log = open(log_path, 'a', encoding='utf-8')
        self._errors = open(f'{log_path}.stderr', 'a', encoding='utf-8')
        try:
            self.process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._errors, cwd=cwd, text=True, encoding='utf-8',
                env=clean_environment() if environment is None else environment,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            self.log.close()
            self._errors.close()
            raise
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()

    def _pump(self):
        for line in self.process.stdout:
            self._lines.put((time.monotonic(), line))
        self._lines.put((time.monotonic(), None))

    def _record(self, way, message, at):
        if self.secret(message):
            return
        self.log.write(json.dumps(dict(t=round(at - self.began, 4), way=way, message=scrub(message if self.reasoning else without_reasoning(message), self.own))) + '\n')
        self.log.flush()

    def send(self, message):
        self._record('to', message, time.monotonic())
        try:
            self.process.stdin.write(json.dumps(message) + '\n')
            self.process.stdin.flush()
        except (OSError, ValueError):
            raise Stop('codex_disconnected') from None

    def receive(self, timeout):
        """The next message as (time, message), or None after timeout seconds."""
        try:
            at, line = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        if line is None:
            raise Stop('codex_disconnected')
        try:
            message = json.loads(line)
        except ValueError:
            raise Stop('codex_protocol', 'a line was not JSON') from None
        self._record('from', message, at)
        self.last = at
        return at, message

    def request(self, method, params, timeout=30):
        """The result. Anything else that arrives first is kept for next()."""
        self._id += 1
        self.send(dict(id=self._id, method=method, params=params))
        return self._answer(self._id, method, timeout)

    def _answer(self, key, method, timeout):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            got = self.receive(.2)
            if got is None:
                continue
            if got[1].get('id') == key and 'method' not in got[1]:
                if 'error' in got[1]:
                    raise Stop('codex_refused', f'{method}: {got[1]["error"].get("message")}')
                return got[1]['result']
            self._waiting.append(got)
        raise Stop('codex_timeout', method)

    def keep(self, got):
        self._waiting.append(got)

    def pull(self, method):
        """Takes the kept messages of one kind out of the queue."""
        found = [m for _, m in self._waiting if m.get('method') == method]
        self._waiting = [g for g in self._waiting if g[1].get('method') != method]
        return [m.get('params') or {} for m in found]

    def next(self, timeout):
        return self._waiting.pop(0) if self._waiting else self.receive(timeout)

    def start(self):
        self.request('initialize', dict(clientInfo=dict(name='oni-bench-runner', title=None, version='0.1.0'),
                                        capabilities=dict(experimentalApi=True, requestAttestation=False)))
        self.send(dict(method='initialized'))

    def close(self):
        """End of input asks Codex to leave. Only this child is ever terminated."""
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(10)
        self._pump_thread.join(5)
        self.process.stdout.close()
        self._errors.close()
        self.log.close()


# ---- the account

def window_problem(bucket, used_percent, complete=False):
    """Checks one rate-limit snapshot. Later updates are sparse, so only a full reading has to be complete."""
    if bucket.get('problem'):                   # from claude.py, which knows more than its windows
        return bucket['problem']
    if bucket.get('rateLimitReachedType'):
        return f'limit reached ({bucket["rateLimitReachedType"]})'
    if bucket.get('spendControlReached'):
        return 'spend control reached'
    windows = [w for w in (bucket.get('primary'), bucket.get('secondary')) if w]
    if complete and not windows:
        return 'no usage window reported'
    if any(w['usedPercent'] >= used_percent for w in windows):
        return f'a usage window is at {max(w["usedPercent"] for w in windows)} percent'
    credits = bucket.get('credits')
    if complete and credits is None:
        return 'paid credit state not reported'
    if credits and (credits.get('hasCredits') is not False or credits.get('unlimited') is not False):
        return 'the account has paid credits that Codex could spend'
    return None


def subscription_problem(account, reply, used_percent):
    """Why a turn could leave the plan's included use, or None. Anything not reported counts as a problem."""
    who = account.get('account') or {}
    if who.get('type') != 'chatgpt':
        return f'not signed in with ChatGPT ({who.get("type")})'
    if who.get('planType') not in PLANS:
        return f'plan {who.get("planType")} is not a known included-use plan'
    if reply.get('ordinaryUsageAllowed') is not True:
        return f'included use is not confirmed ({reply.get("ordinaryUsageAllowed")})'
    for bucket in (reply.get('rateLimits') or {}, (reply.get('rateLimitsByLimitId') or {}).get('codex')):
        why = None if bucket is None else window_problem(bucket, used_percent, complete=True)
        if why:
            return why
    return None


def read_account(server):
    return (server.request('account/read', dict(refreshToken=False)),
            server.request('account/rateLimits/read', dict(excludeResetCreditDetails=True)))


def settled(server, wait=5):
    """What Codex announces about its account, which it does once a short time after its start"""
    until, notices = time.monotonic() + wait, server.pull('account/updated')
    while not notices and time.monotonic() < until:
        got = server.receive(.1)
        if got:
            server.keep(got)
            notices = server.pull('account/updated')
    return notices


def steady_account(server, used_percent, wait=5):
    """Checks the plan in the process that will use it. Raises Stop unless the account is right and stays the same.

    Shortly after start Codex announces that its workspace is ready, as account/updated with the same sign-in and plan.
    That one is accepted here, before any turn, and everything is then read again. Later ones end the session.
    """
    def check():
        account, limits = read_account(server)
        why = subscription_problem(account, limits, used_percent)
        if why:
            raise Stop('paid_state', why)
        return account['account']
    who, notices = check(), settled(server, wait)
    for p in notices:
        if (p.get('reason'), p.get('authMode'), p.get('planType')) != ('workspaceRoutingReady', who['type'], who['planType']):
            raise Stop('account_changed', f'{p.get("reason")} {p.get("authMode")} {p.get("planType")}')
    if notices and check() != who:
        raise Stop('account_changed', 'another account after start')


def standing(server, used_percent):
    """What the dashboard may know of an account. who says only whether it is still the same one."""
    account = server.request('account/read', dict(refreshToken=False))
    if not account.get('account'):          # Then it has no usage to report either.
        return dict(who=None, plan=None, windows=[], problem='not signed in with ChatGPT', full=False)
    account, reply = read_account(server)
    who, main = account.get('account') or {}, reply.get('rateLimits') or {}
    buckets = [b for b in (main, (reply.get('rateLimitsByLimitId') or {}).get('codex')) if b]
    names = {300: '5 hours', 10080: '7 days'}
    windows = {}
    for bucket in buckets:
        for w in 'primary', 'secondary':
            if bucket.get(w):
                minutes = bucket[w].get('windowDurationMins')
                windows[names.get(minutes) or (f'{minutes} minutes' if minutes else w)] = dict(used=bucket[w]['usedPercent'], resets=bucket[w].get('resetsAt'))
    why = subscription_problem(account, reply, used_percent)
    return dict(who='|'.join(str(who.get(k)) for k in ('type', 'email', 'workspaceName')) if who else None, plan=who.get('planType'), windows=[dict(name=k, **v) for k, v in windows.items()], problem=why,
                full=any(w['used'] >= used_percent for w in windows.values()) or any(b.get('rateLimitReachedType') for b in buckets) or reply.get('ordinaryUsageAllowed') is False)


def look(home, used_percent):
    """standing of the account in one folder, in a process for that alone. Asks no model."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
        server = AppServer([*command(), *arguments_for({'notify': []})], room, Path(room) / 'look.jsonl', environment(home), secret=lambda message: True)
        try:
            server.start()
            settled(server)
            why = provider_problem(server.request('config/read', dict(includeLayers=False, cwd=room))['config'])
            now = standing(server, used_percent)
            return dict(now, problem=why or now['problem'])
        finally:
            server.close()


def find_model(server, setup):
    cursor = None
    while True:
        page = server.request('model/list', dict(cursor=cursor, limit=100, includeHidden=True))
        for m in page['data']:
            if m['model'] == setup.model:
                efforts = [e['reasoningEffort'] for e in m['supportedReasoningEfforts']]
                if setup.effort not in efforts:
                    raise Stop('model_unavailable', f'{setup.model} does not offer {setup.effort}')
                return dict(model=m['model'], name=m['displayName'], hidden=m['hidden'], efforts=efforts)
        cursor = page.get('nextCursor')
        if not cursor:
            raise Stop('model_unavailable', f'{setup.model} is not offered to this account')


def provider_problem(config):
    """The effective settings must leave Codex on its own provider, address and standard speed."""
    if config.get('openai_base_url') or (config.get('chatgpt_base_url') or 'https://chatgpt.com/').split('/')[2] != 'chatgpt.com':
        return 'the service address is changed'
    if config.get('model_provider') not in (None, 'openai'):
        return f'provider is {config["model_provider"]}'
    if config.get('service_tier') not in (None, 'default'):
        return f'service tier is {config["service_tier"]}'
    return None


# ---- usage

class Usage:
    """Codex reports running totals. Cached input is part of input, and reasoning output is part of output."""

    def __init__(self):
        self.total, self.replies = dict.fromkeys(USAGE, 0), []

    def add(self, at, report):
        now = {k: report['total'].get(k) or 0 for k in USAGE}
        delta = {k: now[k] - self.total[k] for k in USAGE}
        if min(delta.values()) < 0:
            raise Stop('usage_inconsistent', 'a running total went down')
        if now['cachedInputTokens'] > now['inputTokens'] or now['reasoningOutputTokens'] > now['outputTokens']:
            raise Stop('usage_inconsistent', 'a part is larger than its whole')
        if any(delta.values()):         # Codex can repeat a total. Only a change is a model reply.
            self.replies.append(dict(t=round(at, 3), **delta))
        self.total = now

    def over(self, limits):
        used = self.total['inputTokens'] + self.total['outputTokens']
        return f'{used} of {limits.total_tokens} tokens' if used >= limits.total_tokens else None


# ---- the session

class Contest:
    def __init__(self, server, limits, setup, prompt, base, watch=lambda: None, over=lambda: False, provider='openai'):
        """watch: why the game is no longer usable, or None. over: true once a tool call has ended the run."""
        self.server, self.limits, self.prompt, self.base = server, limits, prompt, base
        self.setup, self.watch, self.over, self.provider = setup, watch, over, provider
        self.searches, self.submitted = {}, None
        self.usage, self.calls, self.text, self.approved = Usage(), {}, [], 0
        self.closed, self.declined = False, []      # closed: a tool of setup.alone has answered, and the reply that called it can have more calls
        self.reported, self.thread, self.turn, self.turns, self.began, self.first = {}, None, None, [], None, None

    def run(self, cwd):
        reply = self.server.request('thread/start', dict(
            model=self.setup.model, modelProvider=self.provider, allowProviderModelFallback=False, cwd=str(cwd),
            approvalPolicy='on-request', approvalsReviewer='user', sandbox='read-only', ephemeral=True, environments=[],
            baseInstructions=self.base, config=dict(model_reasoning_effort=self.setup.effort)))
        thread = reply['thread']
        self.thread = thread['id']
        self.reported = dict(model=reply['model'], effort=reply['reasoningEffort'], provider=reply['modelProvider'],
                             serviceTier=reply['serviceTier'], codex=thread['cliVersion'], ephemeral=thread['ephemeral'])
        self._same_model(reply['model'], reply['reasoningEffort'], reply['serviceTier'])
        if reply['modelProvider'] != self.provider or not thread['ephemeral'] or reply['instructionSources'] \
                or thread.get('environments'):
            raise Stop('session_not_as_asked')
        # The tool list of this thread's own MCP connection, before the model is asked anything.
        listed = self.server.request('mcpServerStatus/list', dict(threadId=self.thread))
        tools = {s['name']: sorted(s['tools']) for s in listed['data'] if s['name'] == self.setup.server or s['tools']}
        if tools != ({self.setup.server: sorted(self.setup.tools)} if self.setup.tools else {}):
            raise Stop('unexpected_tools', str(tools))
        self.reported['mcpTools'] = tools
        self.began = time.monotonic()
        self._turn(self.prompt)

    def _same_model(self, model, effort, tier):
        if (model, effort) != (self.setup.model, self.setup.effort) or tier not in (None, 'default'):
            raise Stop('model_changed', f'{model} {effort} {tier}')

    def _turn(self, text):
        self.turn = self.server.request('turn/start', dict(
            threadId=self.thread, input=[dict(type='text', text=text, text_elements=[])], model=self.setup.model, effort=self.setup.effort,
            serviceTierForTurn='default'))['turn']['id']
        while True:
            now = time.monotonic()
            if self.elapsed(now) > self.limits.wall_s:
                raise Stop('wall_limit', f'{self.limits.wall_s} s')
            if self.silent(now) > self.limits.idle_s:
                raise Stop('idle_limit', f'{self.limits.idle_s} s')
            self.look()
            why = self.watch()
            if why:
                raise Stop('game_lost', why)
            got = self.server.next(.1)
            if got and self._message(*got):
                return
            if self._ended(now, got):
                return self.interrupt()

    # ---- what guarded.py does in another way
    def elapsed(self, now):
        return now - self.began

    def silent(self, now):
        return now - self.server.last

    def look(self):
        """Told all the time"""

    def left(self, why):
        """The plan's included use is up, or could be left."""
        raise Stop('paid_state', why)

    def exhausted(self, error):
        """Is this an error to wait after? The turn is over then."""
        return False

    def _ended(self, now, got):
        """Has a call ended the run? Its own usage report comes right after it, so give that a moment."""
        return self.submitted and (now - self.submitted > 2 or got and got[1].get('method') == 'thread/tokenUsage/updated')

    def failed(self, code, detail):
        """Told before the turn is interrupted because of a Stop."""

    def _message(self, at, m):
        """True at the end of the turn."""
        method, p, t = m.get('method'), m.get('params') or {}, at - self.began
        if 'id' in m and method:
            self._asked(m['id'], method, p)
        elif method == 'thread/tokenUsage/updated':
            replies = len(self.usage.replies)
            self.usage.add(t, p['tokenUsage'])
            if len(self.usage.replies) > replies:
                self.closed = False     # Every reply has one report, so the calls that follow are those of the next one.
            why = self.usage.over(self.limits)
            if why:
                raise Stop('token_limit', why)
        elif method == 'account/rateLimits/updated':
            why = window_problem(p['rateLimits'], self.limits.used_percent)
            if why:
                self.left(why)
        elif method in ('item/started', 'item/completed'):
            self._item(t, method == 'item/completed', p['item'])
        elif method == 'thread/settings/updated':
            s = p['threadSettings']
            self._same_model(s['model'], s['effort'], s['serviceTier'])
        elif method == 'model/rerouted':
            raise Stop('model_changed', f'{p.get("fromModel")} to {p.get("toModel")}')
        elif method in ('account/updated', 'account/login/completed'):
            raise Stop('account_changed', method)
        elif method in ('thread/compacted', 'thread/closed'):
            raise Stop('session_changed', method)
        elif method == 'error':         # Also when Codex would retry. A retry costs time and maybe usage.
            if not self.exhausted(p['error']):
                raise Stop('codex_error', p['error']['message'])
        elif method == 'mcpServer/startupStatus/updated' and p['status'] in ('failed', 'cancelled'):
            raise Stop('mcp_lost', str(p.get('error')))
        elif method == 'turn/completed':
            turn = p['turn']
            self.turns.append(dict(status=turn['status'], durationMs=turn['durationMs'], ended=round(t, 3)))
            self.turn = None
            if turn['status'] != 'completed' and not self.exhausted(turn.get('error') or {}):
                raise Stop('turn_failed', (turn.get('error') or {}).get('message') or turn['status'])
            return True
        return False

    def _asked(self, key, method, p):
        """Only calls of the game tools get a yes. The server and the game decide what a call may do."""
        if method == 'webSearch' and self.setup.web and not self.submitted:         # claude.py asks for each. Codex searches by itself
            return self.server.send(dict(id=key, result=dict(action='decline' if self.closed else 'accept')))
        meta, form = p.get('_meta') or {}, method == 'mcpServer/elicitation/request'
        yes = (form and p.get('serverName') == self.setup.server and p.get('threadId') == self.thread and p.get('mode') == 'form'
               and meta.get('codex_approval_kind') == 'mcp_tool_call' and meta.get('tool_name') in self.setup.tools and not self.submitted)
        late = bool(yes and self.closed)
        if late:
            yes = False
            self.declined.append(dict(tool=meta['tool_name'], arguments=meta.get('tool_params')))
        self.approved += yes
        if form:
            self.server.send(dict(id=key, result=dict(action='accept' if yes else 'decline', content={} if yes else None, _meta=None)))
        else:
            self.server.send(dict(id=key, error=dict(code=-32000, message='not allowed')))
        if not yes and not late and not self.submitted:
            raise Stop('unexpected_request', f'{method} {json.dumps(meta.get("tool_params"))}')

    def _item(self, t, done, item):
        kind = item['type']
        if self.first is None and kind != 'userMessage':
            self.first = round(t, 3)
        if kind == 'agentMessage':
            if done:
                self.text.append(item['text'])
        elif kind == 'mcpToolCall':
            if item['server'] != self.setup.server or item['tool'] not in self.setup.tools:
                raise Stop('unexpected_tool', f'{item["server"]}.{item["tool"]}')
            call = self.calls.setdefault(item['id'], dict(tool=item['tool'], arguments=item['arguments'], started=round(t, 3)))
            if done:
                call.update(ended=round(t, 3), status=item['status'], durationMs=item['durationMs'], error=item['error'],
                            result=[c.get('text') for c in (item['result'] or {}).get('content', [])])
                if item['tool'] in self.setup.alone and not item['error'] and not any((c or '').startswith('{"error"') for c in call['result']):
                    self.closed = True
                if not self.submitted and self.over():
                    self.submitted = time.monotonic()
        elif kind == 'webSearch' and self.setup.web:
            found = self.searches.setdefault(item['id'], dict(started=round(t, 3)))
            found.update(query=item.get('query'), action=item.get('action'), afterReplies=len(self.usage.replies))
            if done:
                found['ended'] = round(t, 3)
        elif kind not in QUIET_ITEMS:
            raise Stop('unexpected_tool', kind)

    def interrupt(self):
        """Best effort. The process is closed right after."""
        if self.turn:
            try:
                self.server.request('turn/interrupt', dict(threadId=self.thread, turnId=self.turn), 5)
            except Stop:
                pass

    def summary(self):
        return dict(
            reported=self.reported,
            usage=dict(cumulative=self.usage.total, perModelReply=self.usage.replies,
                       note='cachedInputTokens is part of inputTokens and reasoningOutputTokens is part of outputTokens. '
                            'Do not add them again.'),
            latency=dict(firstItem=self.first, seconds=round(time.monotonic() - self.began, 3) if self.began else None, turns=self.turns),
            webSearches=list(self.searches.values()), toolCalls=list(self.calls.values()), approved=self.approved, declined=self.declined, finalText=self.text[-1] if self.text else None)
