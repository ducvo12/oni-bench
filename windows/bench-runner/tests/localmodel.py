"""A local Responses API for fakecodex.py or the real Codex program, and a local Messages API for fakeclaude.py or the real Claude Code. Nothing leaves this computer."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Quiet(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """A program that was stopped in the middle of an answer is nothing to tell."""


class Model:
    """A local Responses API. script(n, request body) returns the output items of reply n. refuse: answers with an error of the usage limit instead."""

    def __init__(self, script, extra=0):
        self.requests, self.extra, self.refuse, outer = [], extra, False, self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def do_GET(self):
                self.send_response(404)
                self.send_header('content-length', '0')
                self.end_headers()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['content-length'])))
                outer.requests.append(dict(path=self.path, authorization=self.headers.get('authorization'), body=body))
                if outer.refuse:
                    data = json.dumps(dict(error=dict(type='usage_limit_reached', message='The usage limit has been reached', plan_type='plus', resets_at=1900000000))).encode()
                    outer.requests.pop()
                    self.send_response(429)
                    self.send_header('content-type', 'application/json')
                    self.send_header('content-length', str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                n = len(outer.requests)
                events = [('response.created', dict(response=dict(id=f'r{n}')))]
                events += [('response.output_item.done', dict(output_index=i, item=item)) for i, item in enumerate(script(n, body))]
                events.append(('response.completed', dict(response=dict(id=f'r{n}', usage=dict(
                    input_tokens=1000 + n + outer.extra, input_tokens_details=dict(cached_tokens=600 * (n > 1)), output_tokens=50,
                    output_tokens_details=dict(reasoning_tokens=20), total_tokens=1050 + n + outer.extra)))))
                data = ''.join(f'event: {t}\ndata: {json.dumps(dict(type=t, **d))}\n\n' for t, d in events).encode()
                self.send_response(200)
                self.send_header('content-type', 'text/event-stream')
                self.send_header('content-length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self._server = Quiet(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self._server.server_address[1]}/v1'
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()

    def tools(self, n=0):
        """Names of every tool the model was shown."""
        def walk(tool, prefix=''):
            if tool.get('type') == 'namespace':
                for t in tool['tools']:
                    yield from walk(t, prefix + tool['name'] + '.')
            else:
                yield prefix + tool.get('name', tool['type'])
        body = self.requests[n]['body']
        groups = [i['tools'] for i in body['input'] if i['type'] == 'additional_tools'] + [body.get('tools') or []]
        return sorted(name for g in groups for t in g for name in walk(t))


def scripted(moves):
    """A model that makes one move after another, and goes on with the last one"""
    def script(n, body):
        return [dict(i, **({'id': f'c{n}{k}', 'call_id': f'c{n}{k}'} if i['type'] == 'function_call' else {})) for k, i in enumerate(moves[min(n, len(moves)) - 1])]
    return Model(script)


class Messages:
    """A local Messages API that makes the same moves, which are written as those of the Responses API. A search on the side gets a short text. refuse: answers with this error instead."""

    def __init__(self, moves, server='oni'):
        self.requests, self.others, self.refuse, self.moves, self.server, outer = [], [], None, moves, server, self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def plain(self, status, value):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header('content-type', 'application/json')
                self.send_header('content-length', str(len(data)))
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(data)

            def do_GET(self):
                outer.others.append(self.path)
                self.plain(404, {})
            do_HEAD = do_GET

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['content-length'])))
                if not self.path.startswith('/v1/messages') or 'count_tokens' in self.path:
                    outer.others.append(self.path)
                    return self.plain(404, {})
                outer.requests.append(dict(path=self.path, key=self.headers.get('x-api-key'), authorization=self.headers.get('authorization'), body=body))
                if outer.refuse:
                    return self.plain(outer.refuse, dict(type='error', error=dict(type='rate_limit_error', message='This is over the limit.')))
                self.send_response(200)
                self.send_header('content-type', 'text/event-stream')
                self.send_header('connection', 'close')
                self.end_headers()
                for kind, more in outer.events(len(outer.requests), body):
                    self.wfile.write(f'event: {kind}\ndata: {json.dumps(dict(type=kind, **more))}\n\n'.encode())
                    self.wfile.flush()
                    time.sleep(.005)
                self.close_connection = True
        self._server = Quiet(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self._server.server_address[1]}'
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()

    def blocks(self, n, body):
        if any(t.get('type', '').startswith('web_search') for t in body.get('tools') or []):
            return [dict(type='text', text='A cot needs 200 kg.')]
        done = sum(m['role'] == 'assistant' for m in body['messages'])
        out = []
        for k, item in enumerate(self.moves[min(done, len(self.moves) - 1)]):
            if item['type'] == 'function_call':
                out.append(dict(type='tool_use', id=f'toolu_{n}{k}', name=(item['namespace'] + '__' if item.get('namespace') else '') + item['name'], input=json.loads(item['arguments'])))
            elif item['type'] == 'web_search_call':
                out.append(dict(type='tool_use', id=f'toolu_{n}{k}', name='WebSearch', input=dict(query=item['action']['query'])))
            elif item['type'] == 'message':
                out.append(dict(type='text', text=item['content'][0]['text']))
        return out

    def events(self, n, body):
        blocks = self.blocks(n, body)
        yield 'message_start', dict(message=dict(id=f'msg_{n}', type='message', role='assistant', model=body['model'], content=[], stop_reason=None, stop_sequence=None,
                                                 usage=dict(input_tokens=100 + n, cache_creation_input_tokens=20, cache_read_input_tokens=300, output_tokens=1)))
        for i, b in enumerate(blocks):
            text = b['type'] == 'text'
            yield 'content_block_start', dict(index=i, content_block=dict(type='text', text='') if text else dict(b, input={}))
            yield 'content_block_delta', dict(index=i, delta=dict(type='text_delta', text=b['text']) if text else dict(type='input_json_delta', partial_json=json.dumps(b['input'])))
            yield 'content_block_stop', dict(index=i)
        yield 'message_delta', dict(delta=dict(stop_reason='tool_use' if any(b['type'] == 'tool_use' for b in blocks) else 'end_turn', stop_sequence=None), usage=dict(output_tokens=50))
        yield 'message_stop', {}
