"""A local Responses API for fakecodex.py or the real Codex program. Nothing leaves this computer."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Model:
    """A local Responses API. script(n, request body) returns the output items of reply n."""

    def __init__(self, script, extra=0):
        self.requests, self.extra, outer = [], extra, self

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
        self._server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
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
