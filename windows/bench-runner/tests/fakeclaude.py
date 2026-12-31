"""Stands in for Claude Code in the offline tests: the few parts of `claude -p` with JSON lines that agent/claude.py uses, as 2.1.353 was seen to send them.

It starts the run's real MCP server and asks the scripted model of localmodel.Messages over 127.0.0.1. Its account is made up, see ACCOUNT: a file fake.json in its config folder, or the file
that FAKE_ACCOUNT names, can say otherwise, also while a session goes on. It cannot show that a given version still behaves like this. For that, run test_claude.py with
ONI_BENCH_REAL_CLAUDE=1, which puts the installed program in front of the same local model, without a sign-in.
"""
import json
import os
from pathlib import Path
import queue
import sys
import threading
import urllib.error
import urllib.request
import uuid

import fakecodex

MODELS = {'claude-opus-5-5': 'Opus 5.5', 'claude-sonnet-5-5': 'Sonnet 5.5', 'claude-haiku-5-5': 'Haiku 5.5'}
EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max']
ACCOUNT = dict(email='somebody@example.com', organization='Somebody', plan='max', key='none', used=7, week=11, extra=False, exhausted=False, unknown=False, broken=None, more_tools=[])


def account():
    for path in Path(os.environ.get('CLAUDE_CONFIG_DIR') or 'none') / 'fake.json', Path(os.environ.get('FAKE_ACCOUNT') or 'none'):
        try:
            return dict(ACCOUNT, **json.loads(path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            pass
    return dict(ACCOUNT)


class App:
    def __init__(self, given):
        self.given, self.lock, self.answers, self.history = given, threading.Lock(), queue.Queue(), []
        servers = json.loads(given['--mcp-config'])['mcpServers']
        self.tools = None
        if servers:
            (name, s), = servers.items()
            own = f'mcp_servers.{name}.'
            self.tools = fakecodex.Tools(name, {own + 'command': s['command'], own + 'args': s['args'], own + 'enabled_tools': Every()})
        self.search, self.stopped, self.used = given['--tools'] == 'WebSearch', threading.Event(), dict(inputTokens=0, outputTokens=0, cacheReadInputTokens=0, cacheCreationInputTokens=0, thinkingTokens=0)

    def send(self, **message):
        with self.lock:
            sys.stdout.write(json.dumps(message) + '\n')
            sys.stdout.flush()

    def serve(self):
        for line in sys.stdin:
            m = json.loads(line)
            if m['type'] == 'control_response':
                self.answers.put(m['response'])
            elif m['type'] == 'control_request':
                got = self.control(m['request'])
                self.send(type='control_response', response=dict(subtype='success', request_id=m['request_id'], response=got) if got is not None else dict(subtype='error', request_id=m['request_id'], error='unknown'))
            elif m['type'] == 'user':
                self.history.append(dict(role='user', content=m['message']['content']))
                threading.Thread(target=self.turn, daemon=True).start()

    def control(self, r):
        a = account()
        if r['subtype'] == 'initialize':
            who = dict(tokenSource='claude.ai', apiKeySource=a['key'], apiProvider='firstParty', **(dict(email=a['email'], organization=a['organization'], subscriptionType=a['plan']) if a['email'] else {}))
            return dict(account=who, claude_code_version='stand-in', fast_mode_state='off', models=[dict(value='default', resolvedModel='claude-opus-5-5', displayName='Default (recommended)', description='Use the default model', supportedEffortLevels=EFFORTS),
                        *(dict(value=m.split('-')[1], resolvedModel=m, displayName=n.split()[0], description=n + ' · For tests', supportedEffortLevels=EFFORTS) for m, n in MODELS.items())])
        if r['subtype'] == 'mcp_status':
            return dict(mcpServers=[dict(name=self.tools.name, status='connected', tools=[dict(name=t['name']) for t in self.tools.tools])] if self.tools else [])
        if r['subtype'] == 'get_usage':
            limits = None if a['unknown'] or not a['email'] else dict(limits=[dict(kind='session', group='session', percent=a['used'], resets_at='2027-01-01T00:00:00Z', severity='normal', is_active=True),
                                                                              dict(kind='weekly_all', group='weekly', percent=a['week'], resets_at=None, severity='normal', is_active=False)],
                                                                      extra_usage=dict(is_enabled=a['extra'], monthly_limit=None, used_credits=None, utilization=None))
            return dict(session=dict(total_cost_usd=0, model_usage={self.given['--model']: self.used}), subscription_type=a['plan'], rate_limits_available=limits is not None, rate_limits=limits)
        if r['subtype'] == 'interrupt':
            self.stopped.set()
            return {}
        return None

    def ask(self, body):
        """The events of one reply. None if the service refuses."""
        try:
            with urllib.request.urlopen(urllib.request.Request(os.environ['FAKE_MODEL_URL'] + '/v1/messages', json.dumps(body).encode(), {'content-type': 'application/json'}), timeout=30) as reply:
                events = [json.loads(line[6:]) for line in reply.read().decode().splitlines() if line.startswith('data: ')]
        except urllib.error.HTTPError:
            return None
        first, last = events[0]['message']['usage'], next(e for e in events if e['type'] == 'message_delta')['usage']
        for key, n in dict(inputTokens=first['input_tokens'], cacheReadInputTokens=first['cache_read_input_tokens'], cacheCreationInputTokens=first['cache_creation_input_tokens'], outputTokens=last['output_tokens']).items():
            self.used[key] += n
        return events

    def turn(self):
        shown = [f'mcp__{self.tools.name}__{t["name"]}' for t in self.tools.tools] if self.tools else []
        self.send(type='system', subtype='init', tools=[*['WebSearch'] * self.search, *shown, *account()['more_tools']], mcp_servers=[dict(name=self.tools.name, status='connected')] if self.tools else [], model=self.given['--model'],
                  permissionMode='default', slash_commands=[], skills=[], apiKeySource=account()['key'], fast_mode_state='off')
        ended = dict(subtype='success', is_error=False, terminal_reason='completed', api_error_status=None, result='')
        while not self.stopped.is_set():
            if account()['broken']:
                self.send(type='assistant', error='server_error', uuid=str(uuid.uuid4()), parent_tool_use_id=None, message=dict(content=[dict(type='text', text='API Error: 529')]))
                ended.update(is_error=True, api_error_status=529, result='API Error: 529')
                break
            events = None if account()['exhausted'] else self.ask(dict(
                model=self.given['--model'], stream=True, system=self.given.get('--system-prompt'), messages=self.history, output_config=dict(effort=self.given.get('--effort')),
                tools=[*[dict(name='WebSearch', input_schema={})] * self.search, *(dict(name=n, description=t['description'], input_schema=t['inputSchema']) for n, t in zip(shown, self.tools.tools if self.tools else []))]))
            if events is None:
                self.send(type='rate_limit_event', rate_limit_info=dict(status='rejected', resetsAt=1800000000))
                self.send(type='assistant', error='rate_limit', uuid=str(uuid.uuid4()), parent_tool_use_id=None, message=dict(content=[dict(type='text', text="You've hit your limit")]))
                ended.update(is_error=True, api_error_status=429, result="You've hit your limit")
                break
            blocks, asked = [], []
            for e in events:
                if e['type'] == 'content_block_start':
                    blocks.append(dict(e['content_block']))
                elif e['type'] == 'content_block_delta':
                    d = e['delta']
                    blocks[-1].update(dict(text=d['text']) if 'text' in d else dict(input=json.loads(d['partial_json'])))
                elif e['type'] == 'content_block_stop':
                    self.send(type='assistant', uuid=str(uuid.uuid4()), parent_tool_use_id=None, message=dict(role='assistant', content=[blocks[-1]]))
                    if blocks[-1]['type'] == 'tool_use':
                        asked.append(blocks[-1])
                        if len(asked) == 1:             # The first is asked for while the reply still comes in.
                            self.permission(asked[0])
                self.send(type='stream_event', event=e, parent_tool_use_id=None)
            self.history.append(dict(role='assistant', content=blocks))
            results = []
            for n, use in enumerate(asked):
                if n:
                    self.permission(use)
                results.append(self.result(use))
                self.send(type='user', parent_tool_use_id=None, message=dict(role='user', content=[results[-1]]))
            if not asked:
                break
            self.history.append(dict(role='user', content=results))
        if self.stopped.is_set():
            ended.update(is_error=True, subtype='error_during_execution', terminal_reason='aborted_tools')
        self.send(type='result', duration_ms=5, num_turns=1, modelUsage={self.given['--model']: self.used}, **ended)

    def permission(self, use):
        self.send(type='control_request', request_id=str(uuid.uuid4()), request=dict(subtype='can_use_tool', tool_name=use['name'], input=use['input'], tool_use_id=use['id']))

    def result(self, use):
        answer = self.answers.get()['response']
        if answer['behavior'] != 'allow':
            return dict(type='tool_result', tool_use_id=use['id'], is_error=True, content=answer['message'])
        if use['name'] == 'WebSearch':
            found = self.ask(dict(model=self.given['--model'], stream=True, messages=[dict(role='user', content='Search ' + use['input']['query'])], tools=[dict(type='web_search_20250305', name='web_search')]))
            return dict(type='tool_result', tool_use_id=use['id'], content='Results: ' + next(e for e in found if e['type'] == 'content_block_delta')['delta']['text'])
        got = self.tools.ask('tools/call', name=use['name'].rpartition('__')[2], arguments=use['input'])
        text = got['content'][0]['text']
        return dict(type='tool_result', tool_use_id=use['id'], is_error=True, content=text) if got.get('isError') else dict(type='tool_result', tool_use_id=use['id'], content=[dict(type='text', text=text)])


class Every:
    def __contains__(self, name):
        return True


def main(argv):
    if argv[:2] == ['auth', 'status']:
        print(json.dumps(dict(loggedIn=bool(account()['email']))))
        return 0
    given = {a: b for a, b in zip(argv, argv[1:] + ['']) if a.startswith('--')}
    if '-p' not in argv or given.get('--input-format') != 'stream-json' or given.get('--permission-prompt-tool') != 'stdio':
        return 2
    App(given).serve()
    return 0


if __name__ == '__main__':
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
