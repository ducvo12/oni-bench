"""A page of the dashboard in the installed Edge without a window, with a profile of its own that is deleted afterwards. Only for tests. Nothing is downloaded."""
import base64
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

EDGE = next((p for p in (Path(os.environ.get(v, 'C:/none')) / 'Microsoft/Edge/Application/msedge.exe' for v in ('ProgramFiles(x86)', 'ProgramFiles')) if p.is_file()), None)


class Page:
    def __init__(self, url, width=1280, height=900):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.edge = subprocess.Popen([str(EDGE), '--headless=new', '--remote-debugging-port=0', f'--user-data-dir={self.folder.name}', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                                      '--disable-background-networking', '--disable-sync', '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', 'about:blank'],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            note, end = Path(self.folder.name) / 'DevToolsActivePort', time.monotonic() + 30
            while not (note.is_file() and note.read_text().count('\n')):
                if time.monotonic() > end:
                    raise TimeoutError('Edge did not start')
                time.sleep(.05)
            port = int(note.read_text().split()[0])
            tab = json.load(urlopen(Request(f'http://127.0.0.1:{port}/json/new?about:blank', method='PUT'), timeout=20))
            self.socket, self.number, self.said, self.requests = socket.create_connection(('127.0.0.1', port), 30), 0, [], []
            path = tab['webSocketDebuggerUrl'].split(str(port), 1)[1]
            self.socket.sendall((f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n'
                                 f'Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n\r\n').encode())
            self.file = self.socket.makefile('rb')
            while self.file.readline().strip():
                pass
            for what in 'Runtime', 'Log', 'Page', 'Network':
                self.ask(what + '.enable')
            self.size(width, height)
            self.go(url)
        except BaseException:
            self.close()
            raise

    def close(self):
        if hasattr(self, 'socket'):
            try:
                self.ask('Browser.close')
            except (OSError, ValueError):
                pass
            self.file.close()
            self.socket.close()
        try:
            self.edge.wait(5)
        except subprocess.TimeoutExpired:
            self.edge.kill()
        self.folder.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def read(self):
        """One message, put together from its frames"""
        whole = b''
        while True:
            head = self.file.read(2)
            if len(head) < 2:
                raise ConnectionError('Edge is gone')
            size = head[1] & 127
            size = struct.unpack('>H', self.file.read(2))[0] if size == 126 else struct.unpack('>Q', self.file.read(8))[0] if size == 127 else size
            data = self.file.read(size)
            if head[0] & 15 in (0, 1):
                whole += data
                if head[0] & 128:
                    return json.loads(whole)

    def ask(self, method, **params):
        self.number += 1
        data, mask = json.dumps(dict(id=self.number, method=method, params=params)).encode(), os.urandom(4)
        head = bytes([129, 128 | len(data)]) if len(data) < 126 else bytes([129, 254]) + struct.pack('>H', len(data)) if len(data) < 65536 else bytes([129, 255]) + struct.pack('>Q', len(data))
        self.socket.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        while True:
            got = self.read()
            if got.get('id') == self.number:
                if 'error' in got:
                    raise ValueError(f'{method}: {got["error"]["message"]}')
                return got['result']
            if got.get('method') == 'Runtime.exceptionThrown':
                self.said.append(json.dumps(got['params']['exceptionDetails'])[:600])
            if got.get('method') == 'Log.entryAdded' and got['params']['entry']['level'] == 'error':
                self.said.append(got['params']['entry']['text'] + ' ' + got['params']['entry'].get('url', ''))
            if got.get('method') == 'Network.requestWillBeSent':
                self.requests.append(got['params']['request']['url'])

    def go(self, url):
        self.ask('Page.navigate', url=url)
        self.until('document.readyState === "complete" && location.href !== "about:blank"')

    def run(self, code):
        """The value of an expression in the page. A promise is awaited."""
        got = self.ask('Runtime.evaluate', expression=code, awaitPromise=True, returnByValue=True, userGesture=True)
        if 'exceptionDetails' in got:
            raise ValueError(json.dumps(got['exceptionDetails'])[:800])
        return got['result'].get('value')

    def until(self, code, seconds=20):
        end = time.monotonic() + seconds
        while True:
            try:
                value = self.run(f'!!({code})')
            except ValueError:
                value = None            # between two pages
            if value:
                return value
            if time.monotonic() > end:
                raise TimeoutError(f'{code}\n{self.run("document.body.innerText")[:1500]}\n{self.said}')
            time.sleep(.05)

    def text(self, where='body'):
        return self.run(f'document.querySelector({json.dumps(where)}).innerText')

    def press(self, name, where='body'):
        """A click on the button or link with this text, once it is there and on"""
        self.until(f'''(() => {{ const b = [...document.querySelector({json.dumps(where)}).querySelectorAll("button, a, summary, label.check")].find(b => b.innerText.trim() === {json.dumps(name)} && !b.disabled);
            if (b) b.click(); return !!b; }})()''')

    def write(self, where, value):
        self.run(f'''(() => {{ const e = document.querySelector({json.dumps(where)}); e.value = {json.dumps(value)}; e.dispatchEvent(new Event("input", {{bubbles: true}})); e.dispatchEvent(new Event("change", {{bubbles: true}})); }})()''')

    def size(self, width, height, dark=False):
        self.ask('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)
        self.ask('Emulation.setEmulatedMedia', features=[dict(name='prefers-color-scheme', value='dark' if dark else 'light')])

    def shot(self, path, whole=True):
        Path(path).write_bytes(base64.b64decode(self.ask('Page.captureScreenshot', format='png', captureBeyondViewport=whole)['data']))
