"""Stands in for the Codex program in the offline tests: the few parts of `codex debug models` and `codex app-server` that agent/codex.py uses.

It starts the run's real MCP server, asks the scripted model of localmodel.py over 127.0.0.1, and reports back in the app-server's messages.
Its account is made up: it is signed in and has used little, unless a file fake.json in its Codex folder, or the file that FAKE_ACCOUNT names, says otherwise (see ACCOUNT). Such a file can
change while a session goes on. Without a provider in the settings it asks the model at FAKE_MODEL_URL. It was written from the messages agent/codex.py expects.
It cannot show that a given Codex version still sends them. For that, run the tests with ONI_BENCH_CODEX set to the real program.
"""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import urllib.request

MODELS = {'gpt-6.2-sol': ('low', 'medium', 'high'), 'gpt-6.1-terra': ('low', 'medium', 'high'), 'gpt-6.3-astra': ('low', 'medium', 'high')}
ACCOUNT = dict(email='somebody@example.com', plan='plus', used=7, week=11, credits=False, exhausted=False, minutes=300, broken=None)       # exhausted: the next request to the model is refused. broken: it fails, for this reason
DEFAULT_ANSWER_TOKENS = 10000       # Longer tool answers lose their middle unless tool_output_token_limit says otherwise.


def account():
    """What the file says now"""
    for path in Path(os.environ.get('CODEX_HOME') or 'none') / 'fake.json', Path(os.environ.get('FAKE_ACCOUNT') or 'none'):
        try:
            return dict(ACCOUNT, **json.loads(path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            pass
    return dict(ACCOUNT)


def limits(a):
    return dict(limitId='codex', planType=a['plan'], credits=dict(hasCredits=a['credits'], unlimited=False, balance=None), spendControlReached=False, rateLimitReachedType=None,
                primary=dict(usedPercent=a['used'], windowDurationMins=a['minutes'], resetsAt=1800000000), secondary=dict(usedPercent=a['week'], windowDurationMins=10080, resetsAt=1800500000))


class Tools:
    """The MCP server named in the settings."""

    def __init__(self, name, settings):
        self.name, self.n = name, 0
        own = f'mcp_servers.{name}.'
        self.p = subprocess.Popen([settings[own + 'command'], *settings[own + 'args']], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8')
        self.ask('initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='fakecodex', version='1'))
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.tools = [t for t in self.ask('tools/list')['tools'] if t['name'] in settings[own + 'enabled_tools']]

    def ask(self, method, **params):
        self.n += 1
        self.p.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.n, method=method, params=params)) + '\n')
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())['result']


class App:
    def __init__(self, settings):
        self.history = []
        self.settings, self.lines, self.lock, self.answers = settings, queue.Queue(), threading.Lock(), queue.Queue()
        name = next((k.split('.')[1] for k in settings if k.startswith('mcp_servers.') and k.endswith('.command')), None)
        self.tools = Tools(name, settings) if name else None
        self.stopped, self.total = threading.Event(), dict.fromkeys(('totalTokens', 'inputTokens', 'cachedInputTokens', 'cacheWriteInputTokens', 'outputTokens', 'reasoningOutputTokens'), 0)

    def send(self, **message):
        with self.lock:
            sys.stdout.write(json.dumps(message) + '\n')
            sys.stdout.flush()

    def note(self, method, **params):
        self.send(method=method, params=params)

    def serve(self):
        for line in sys.stdin:
            m = json.loads(line)
            if 'method' not in m:
                self.answers.put(m)
            elif 'id' in m:
                reply = getattr(self, 'on_' + m['method'].replace('/', '_'), None)
                if reply is None:
                    self.send(id=m['id'], error=dict(code=-32601, message='the stand-in has no ' + m['method']))
                else:
                    self.send(id=m['id'], result=reply(m['params']))
                    if m['method'] == 'turn/start':
                        threading.Thread(target=self.turn, args=(m['params'],), daemon=True).start()

    def on_initialize(self, p):
        threading.Thread(target=self.watch, daemon=True).start()
        if 'model_provider' not in self.settings:           # as an attempt runs, with its account
            self.note('account/updated', reason='workspaceRoutingReady', authMode='chatgpt', planType=account()['plan'])
        return {}

    def watch(self):
        """Tells changes of the usage without being asked"""
        before = account()
        while True:
            time.sleep(.1)
            now = account()
            if now != before:
                before = now
                self.note('account/rateLimits/updated', rateLimits=limits(now))

    def on_account_read(self, p):
        a = account()
        return dict(account=dict(type='chatgpt', email=a['email'], planType=a['plan'], workspaceName=None) if a['email'] else None, requiresOpenaiAuth=True)

    def on_account_rateLimits_read(self, p):
        a = account()
        return dict(rateLimits=limits(a), rateLimitsByLimitId=dict(codex=limits(a)), ordinaryUsageAllowed=not a['exhausted'])

    def on_config_read(self, p):
        return dict(config=dict(mcp_servers={}))

    def on_model_list(self, p):
        return dict(data=[dict(model=m, displayName=m, hidden=False, supportedReasoningEfforts=[dict(reasoningEffort=e) for e in efforts]) for m, efforts in MODELS.items()], nextCursor=None)

    def on_thread_start(self, p):
        self.thread = p
        return dict(thread=dict(id='thread-1', cliVersion='stand-in', ephemeral=p['ephemeral'], environments=[]), model=p['model'],
                    reasoningEffort=p['config']['model_reasoning_effort'], modelProvider=p['modelProvider'], serviceTier=None, instructionSources=[])

    def on_mcpServerStatus_list(self, p):
        return dict(data=[dict(name=self.tools.name, tools={t['name']: t for t in self.tools.tools})] if self.tools else [])

    def on_turn_start(self, p):
        return dict(turn=dict(id='turn-1'))

    def on_turn_interrupt(self, p):
        self.stopped.set()
        return {}

    def model(self, history):
        shown = [dict(type='namespace', name='mcp__' + self.tools.name, tools=[
            dict(type='function', name=t['name'], description=t['description'], parameters=t['inputSchema']) for t in self.tools.tools])] if self.tools else []
        if self.settings['web_search'] == 'live':
            shown.append(dict(type='web_search', external_web_access=True))
        body = dict(model=self.settings['model'], reasoning=dict(effort=self.settings['model_reasoning_effort']), instructions=self.thread['baseInstructions'],
                    tools=shown, input=history, stream=True)
        url = (self.settings['model_providers.%s.base_url' % self.settings['model_provider']] if 'model_provider' in self.settings else os.environ['FAKE_MODEL_URL']) + '/responses'
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {'content-type': 'application/json'}), timeout=30) as reply:
            events = [json.loads(line[6:]) for line in reply.read().decode().splitlines() if line.startswith('data: ')]
        return [e['item'] for e in events if e['type'] == 'response.output_item.done'], events[-1]['response']['usage']

    def call(self, item):
        """One tool call of the model, with the approval that agent/codex.py has to give. Returns what the model gets to see."""
        name = item['name']
        if not self.tools or item.get('namespace') != 'mcp__' + self.tools.name or name not in [t['name'] for t in self.tools.tools]:
            return 'unsupported call: ' + name
        given, began = json.loads(item['arguments']), time.monotonic()
        shown = dict(type='mcpToolCall', id=item['call_id'], server=self.tools.name, tool=name, arguments=given, status='inProgress', durationMs=None, error=None, result=None)
        self.note('item/started', item=shown)
        self.send(id='ask-' + item['call_id'], method='mcpServer/elicitation/request', params=dict(
            serverName=self.tools.name, threadId='thread-1', turnId='turn-1', mode='form', message='Allow this call?',
            _meta=dict(codex_approval_kind='mcp_tool_call', tool_name=name, tool_params=given)))
        if self.answers.get()['result']['action'] != 'accept':
            self.note('item/completed', item=dict(shown, status='failed', durationMs=0, error=dict(message='rejected')))
            return 'rejected'
        result = self.tools.ask('tools/call', name=name, arguments=given)
        self.note('item/completed', item=dict(shown, status='completed', durationMs=int(1000 * (time.monotonic() - began)), result=dict(content=result['content'])))
        text, most = result['content'][0]['text'], 4 * self.settings.get('tool_output_token_limit', DEFAULT_ANSWER_TOKENS)
        return text if len(text) <= most else f'{text[:most // 2]}…{(len(text) - most) // 4} tokens truncated…{text[-most // 2:]}'

    def turn(self, p):
        began = time.monotonic()
        history = self.history          # of the whole conversation
        history += [dict(type='message', role='user', content=[dict(type='input_text', text=i['text']) for i in p['input']])]
        while not self.stopped.is_set():
            if account()['exhausted']:
                error = dict(message="You've hit your usage limit.", codexErrorInfo='usageLimitExceeded', additionalDetails=None)
                self.note('error', error=error, willRetry=False, threadId='thread-1', turnId='turn-1')
                return self.note('turn/completed', threadId='thread-1', turn=dict(id='turn-1', status='failed', durationMs=1, error=error))
            if account()['broken']:
                error = dict(message='stream disconnected before completion, see C:\\Users\\somebody\\log', codexErrorInfo=account()['broken'], additionalDetails=None)
                self.note('error', error=error, willRetry=False, threadId='thread-1', turnId='turn-1')
                return self.note('turn/completed', threadId='thread-1', turn=dict(id='turn-1', status='failed', durationMs=1, error=error))
            items, used = self.model(history)
            history += items
            answers = []
            for item in items:
                if item['type'] == 'function_call':
                    answers.append(dict(type='function_call_output', call_id=item['call_id'], output=self.call(item)))
                elif item['type'] == 'web_search_call':
                    for step in 'item/started', 'item/completed':
                        self.note(step, item=dict(type='webSearch', id=item['id'], query=item['action']['query'], action=item['action']))
                elif item['type'] == 'reasoning':
                    self.note('item/completed', item=dict(type='reasoning', id=item['id'], summary=item['summary'], content=item['content']))
                elif item['type'] == 'message':
                    self.note('item/completed', item=dict(type='agentMessage', id=item['id'], text=item['content'][0]['text']))
            history += answers
            for key, n in dict(totalTokens=used['total_tokens'], inputTokens=used['input_tokens'], cachedInputTokens=used['input_tokens_details']['cached_tokens'],
                               outputTokens=used['output_tokens'], reasoningOutputTokens=used['output_tokens_details']['reasoning_tokens']).items():
                self.total[key] += n
            self.note('thread/tokenUsage/updated', threadId='thread-1', turnId='turn-1', tokenUsage=dict(total=dict(self.total)))
            if not answers:
                break
        self.note('turn/completed', threadId='thread-1', turn=dict(
            id='turn-1', status='interrupted' if self.stopped.is_set() else 'completed', durationMs=int(1000 * (time.monotonic() - began)), error=None))


def main(argv):
    if argv == ['debug', 'models']:
        print(json.dumps(dict(models=[dict(slug=m, supported_reasoning_levels=[dict(effort=e) for e in efforts], web_search_tool_type='text') for m, efforts in MODELS.items()])))
        return 0
    if argv[:1] != ['app-server']:
        return 2
    App(dict((k, json.loads(v)) for flag, (k, _, v) in ((f, a.partition('=')) for f, a in zip(argv[1::2], argv[2::2])) if flag == '-c')).serve()
    return 0


if __name__ == '__main__':
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
