"""A strict MCP stdio client for tests, the demo and replay.

It starts the server as a separate process and talks to it only through the pipe. It
shares no code with the server, and rejects anything on stdout that is not a well-formed reply.
"""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class McpError(Exception):
    """A JSON-RPC error response."""
    def __init__(self, error):
        super().__init__(f'{error["code"]}: {error["message"]}')
        self.code = error['code']


class ToolFailure(Exception):
    """A tool result with isError set."""
    def __init__(self, error):
        super().__init__(f'{error["code"]}: {error["message"]}')
        self.code, self.body = error['code'], error


class McpClient:
    def __init__(self, command, version='2025-06-18', timeout=60, trace=None, stderr=None):
        self._timeout, self._trace = timeout, trace
        self._next, self.calls = 0, []        # calls: (tool, seconds, response bytes)
        self._process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=stderr)
        self._lines = queue.Queue()
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self._version = version
        self.info = None

    def _pump(self):
        for line in self._process.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def __enter__(self):
        try:
            self.info = self.request('initialize', dict(
                protocolVersion=self._version, capabilities={},
                clientInfo=dict(name='oni-interface-client', version='0.1.0')))
            self.notify('notifications/initialized')
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        """Close stdin so the server can leave by itself. Returns its exit code."""
        try:
            self._process.stdin.close()
        except OSError:
            pass
        if self._process.poll() is None:
            try:
                self._process.wait(10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        self._reader.join(10)
        self._process.stdout.close()
        return self._process.returncode

    def send_raw(self, data):
        self._process.stdin.write(data)
        self._process.stdin.flush()

    def _send(self, message):
        if self._trace is not None:
            self._trace.append(('send', message))
        self.send_raw(json.dumps(message, ensure_ascii=False).encode() + b'\n')

    def receive(self):
        """The next message, checked for framing and JSON-RPC shape."""
        try:
            line = self._lines.get(timeout=self._timeout)
        except queue.Empty:
            raise TimeoutError('no reply from the server') from None
        if line is None:
            raise ConnectionError(f'server closed, exit code {self._process.wait()}')
        if not line.endswith(b'\n') or b'\r' in line:
            raise ValueError('bad line ending on stdout')
        message = json.loads(line.decode('utf-8'))
        if message.get('jsonrpc') != '2.0' or ('result' in message) == ('error' in message):
            raise ValueError('not a JSON-RPC response')
        self.last_bytes = len(line)
        if self._trace is not None:
            self._trace.append(('receive', message))
        return message

    def notify(self, method, params=None):
        self._send(dict(jsonrpc='2.0', method=method, **({'params': params} if params else {})))

    def request(self, method, params=None):
        self._next += 1
        self._send(dict(jsonrpc='2.0', id=self._next, method=method, params=params or {}))
        reply = self.receive()
        if reply.get('id') != self._next:
            raise ValueError('reply id does not match')
        if 'error' in reply:
            raise McpError(reply['error'])
        return reply['result']

    def tools(self):
        return self.request('tools/list')['tools']

    def call(self, name, /, **arguments):      # A tool may have its own name argument.
        started = time.perf_counter()
        result = self.request('tools/call', dict(name=name, arguments=arguments))
        self.calls.append((name, time.perf_counter() - started, self.last_bytes))
        if [c['type'] for c in result['content']] != ['text']:
            raise ValueError('expected one text item')
        body = json.loads(result['content'][0]['text'])
        if result.get('isError'):
            raise ToolFailure(body['error'])
        return body


def connect(*source, **options):
    """Client for this package's own server, for example connect('--scenario', 'shaft')."""
    return McpClient([sys.executable, '-B', '-m', 'oni_interface', 'serve', *map(str, source)], **options)
