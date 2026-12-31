"""The background program of the dashboard: a small web server on this computer only, around desk.py.

    python -B service.py [--data <folder>] [--port <n>] [--runner <BenchRunner.exe>]

ONIBench.exe starts it without a window and finds it again through service.json in the data folder, which has the port and a key. It listens on 127.0.0.1 and nowhere else. Every request needs
the key: once in the address that the tray opens, and from then on as a cookie. Requests that change something also need a header that no other web page can send. So neither another site in the
same browser nor another computer can use it.

It goes on without a browser. When it ends, a running attempt goes on too, and the next start finds it again.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import msvcrt
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import desk             # noqa: E402

WEB = HERE / 'web'
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml'}
COOKIE, LARGEST = 'oni_bench', 1 << 20
POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
ID = '([0-9a-f]{12})'


class Handler(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version = 'HTTP/1.1', 'ONIBench', ''
    timeout = 60

    def log_message(self, *_):
        pass

    # ---- who asks
    def hosted(self):
        """Is the address the one that this server has? A page of somebody else can point its own name to 127.0.0.1."""
        return self.headers.get('Host', '') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

    def known(self):
        for part in self.headers.get('Cookie', '').split(';'):
            name, _, value = part.strip().partition('=')
            if name == COOKIE and secrets.compare_digest(value.encode(), self.server.key.encode()):
                return True
        given = self.headers.get('Authorization', '')           # the tray
        return given.startswith('Bearer ') and secrets.compare_digest(given[7:].encode(), self.server.key.encode())

    # ---- answers
    def send(self, status, body=b'', kind='application/json', **headers):
        self.send_response(status)
        for name, value in {'Content-Type': kind, 'Content-Length': str(len(body)), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                            'Content-Security-Policy': POLICY, **{k.replace('_', '-'): v for k, v in headers.items()}}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def say(self, value, status=200):
        self.send(status, json.dumps(value, ensure_ascii=False).encode('utf-8', 'backslashreplace'))

    def file(self, name):
        path = WEB / name
        if not re.fullmatch(r'[a-z]+\.(html|js|css|svg)', name) or not path.is_file():
            return self.say(dict(error='There is no such page.'), 404)
        self.send(200, path.read_bytes(), TYPES[path.suffix])

    # ---- requests
    def do_GET(self):
        url = urlsplit(self.path)
        given = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self.hosted():
            return self.say(dict(error='Wrong address.'), 403)
        if url.path == '/open':             # from the tray. The key does not stay in the address
            if not secrets.compare_digest(given.get('key', '').encode(), self.server.key.encode()):
                return self.send(403, b'This link is no longer valid. Open the dashboard from the tray icon.', 'text/plain; charset=utf-8')
            attempt = given.get('attempt', '')
            return self.send(303, Location='/' + (f'#/attempt/{attempt}' if re.fullmatch(ID, attempt) else ''), Set_Cookie=f'{COOKIE}={self.server.key}; HttpOnly; SameSite=Strict; Path=/')
        if not self.known():
            return self.send(401, b'Open the dashboard from the ONI Bench icon in the notification area.', 'text/plain; charset=utf-8')
        if not url.path.startswith('/api/'):
            return self.file(url.path[1:] or 'index.html')
        self.carry_out(GET, url.path[5:], given)

    def do_POST(self):
        url, length = urlsplit(self.path), self.headers.get('Content-Length', '')
        body = self.rfile.read(int(length)) if length.isdigit() and int(length) <= LARGEST else None
        if body is None:
            self.close_connection = True
            return self.say(dict(error='Too much at once.'), 413)
        origin = self.headers.get('Origin')
        if not self.hosted() or not self.known() or self.headers.get('X-ONI-Bench') != '1' or origin and urlsplit(origin).netloc != self.headers.get('Host'):
            return self.say(dict(error='Not allowed.'), 403)
        try:
            given = json.loads(body or b'{}')
        except ValueError:
            given = None
        if not isinstance(given, dict):
            return self.say(dict(error='The request must be a JSON object.'), 400)
        self.carry_out(POST, url.path[5:] if url.path.startswith('/api/') else '', given)

    def carry_out(self, routes, path, given):
        for pattern, what in routes:
            found = re.fullmatch(pattern, path)
            if found:
                try:
                    return self.say(what(self.server.desk, given, *found.groups()))
                except desk.Wrong as problem:
                    return self.say(dict(error=str(problem)), 400)
                except (KeyError, TypeError, ValueError) as problem:
                    print(time.strftime('%H:%M:%S'), path, repr(problem), file=sys.stderr, flush=True)
                    return self.say(dict(error='The request could not be carried out.'), 400)
        self.say(dict(error='There is no such request.'), 404)


def number(given, key):
    return int(given.get(key, '0'))


def checked(d, given):
    request, run, text = d.check(given)
    return dict(custom='prompt' in run, prompt=text, id=run['id'][:12])


GET = [
    ('overview', lambda d, g: d.overview()),
    ('choices', lambda d, g: d.choices('again' in g)),
    ('setup', lambda d, g: d.setup()),
    ('notifications', lambda d, g: d.notifications(number(g, 'after'))),
    ('tray', lambda d, g: tray(d, number(g, 'after'))),
    (f'attempts/{ID}', lambda d, g, key: d.detail(key)),
    (f'attempts/{ID}/activity', lambda d, g, key: d.activity(key, number(g, 'after'))),
    (f'attempts/{ID}/activity/([0-9]+)', lambda d, g, key, seq: d.entry(key, int(seq))),
]
POST = [
    ('check', lambda d, g: checked(d, g)),
    ('settings', lambda d, g: d.change_settings(g)),
    ('presets', lambda d, g: d.save_preset(g['name'], g['request'])),
    ('presets/delete', lambda d, g: d.drop_preset(g['name'])),
    ('saves', lambda d, g: d.register(g)),
    ('attempts', lambda d, g: d.live(d.create(g['name'], g['request']))),
    (f'attempts/{ID}/preflight', lambda d, g, key: dict(problems=d.preflight(key))),
    (f'attempts/{ID}/start', lambda d, g, key: d.live(d.start(key, g.get('approve')))),
    (f'attempts/{ID}/stop', lambda d, g, key: d.live(d.stop(key))),
    (f'attempts/{ID}/acknowledge', lambda d, g, key: d.live(d.acknowledge(key))),
    (f'attempts/{ID}/cleanup', lambda d, g, key: d.live(d.cleanup(key))),
    ('shutdown', lambda d, g: shutdown(d)),
]


def tray(d, after):
    """One small answer for ONIBench.exe: the line of its icon and the new notifications"""
    active = d.active()
    return dict(d.notifications(after), status=f'{active["name"]}: {d.stage(active, d.session(active))}' if active else 'No attempt is running', active=active['id'] if active else None)


def shutdown(d):
    """The tray is closing. A running attempt does not need this program, but nobody would hear of its end."""
    d.stopping.set()
    return dict(running=d.active() is not None)


class Service(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, False

    def __init__(self, d, port=0):
        super().__init__(('127.0.0.1', port), Handler)
        self.desk, self.key = d, secrets.token_urlsafe(32)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)

    def run(self):
        """Until somebody asks for the end"""
        for work in self.desk.watch, self.serve_forever:
            threading.Thread(target=work, daemon=True).start()
        self.desk.stopping.wait()
        time.sleep(.3)              # the answer to that request
        self.shutdown()
        self.server_close()


def main(argv):
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument('--data', type=Path, default=desk.DATA)
    options.add_argument('--port', type=int, default=0, help='default: any free one')
    options.add_argument('--runner', type=Path, default=desk.RUNNER)
    given = options.parse_args(argv)
    given.data.mkdir(parents=True, exist_ok=True)
    only = os.open(given.data / 'service.lock', os.O_RDWR | os.O_CREAT)
    try:
        msvcrt.locking(only, msvcrt.LK_NBLCK, 1)
    except OSError:
        print('The dashboard is running already.', file=sys.stderr)
        return 3
    service, note = Service(desk.Desk(given.data, given.runner), given.port), given.data / 'service.json'
    desk.keep(note, dict(port=service.server_port, key=service.key, pid=os.getpid()))
    try:
        service.run()
    finally:
        note.unlink(missing_ok=True)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
