"""The background program of the dashboard: a small web server on this computer only, around desk.py.

    python -B service.py [--data <folder>] [--port <n>] [--runner <BenchRunner.exe>]

ONIBench.exe starts it without a window and finds it again through service.json in the data folder, which has the port and a key. It listens on 127.0.0.1 and nowhere else. Every request needs
the key: once in the address that the tray opens, and from then on as a cookie. Requests that change something also need a header that no other web page can send. So neither another site in the
same browser nor another computer can use it. Requests that Tailscale Serve passes on have rules of their own, see remote.py.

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
import remote           # noqa: E402

WEB = HERE / 'web'
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml'}
COOKIE, LARGEST = 'oni_bench', 1 << 20
POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
ID, SHORT = '([0-9a-f]{12})', '([a-z0-9]{1,20})'
BEFORE = 'pair.html', 'pair.js', 'theme.js', 'app.css', 'icon.svg'            # what a device sees that is not paired yet


class Handler(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version = 'HTTP/1.1', 'ONIBench', ''
    timeout = 60

    def log_message(self, *_):
        pass

    # ---- who asks
    def hosted(self):
        """Is the address the one that this server has? A page of somebody else can point its own name to 127.0.0.1."""
        return self.headers.get('Host', '') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

    def cookie(self, wanted):
        for part in self.headers.get('Cookie', '').split(';'):
            name, _, value = part.strip().partition('=')
            if name == wanted:
                return value
        return ''

    def known(self):
        if secrets.compare_digest(self.cookie(COOKIE).encode(), self.server.key.encode()):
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
        if isinstance(value, desk.Download):
            return self.send(status, value.data, value.kind, Content_Disposition=f'attachment; filename="{value.name}"')
        if isinstance(value, bytes):            # a picture, which is packed already
            return self.send(status, value, Content_Encoding='gzip')
        self.send(status, json.dumps(value, ensure_ascii=False).encode('utf-8', 'backslashreplace'))

    def file(self, name):
        path = WEB / name
        if not re.fullmatch(r'[a-z]+\.(html|js|css|svg)', name) or not path.is_file():
            return self.say(dict(error='There is no such page.'), 404)
        self.send(200, path.read_bytes(), TYPES[path.suffix])

    # ---- requests of another device
    def away(self):
        """(who it is, whether the device is paired) for a request that Tailscale Serve has passed on"""
        there = self.server.desk.remote
        user = there.user(self.headers)
        return user, bool(user) and there.device(self.cookie(remote.COOKIE), user) is not None

    def get_away(self, url, given):
        user, paired = self.away()
        if not user:
            return self.say(dict(error='Not allowed.'), 403)
        if paired:
            return self.carry_out(GET, url.path[5:], given, here=False) if url.path.startswith('/api/') else self.file(url.path[1:] or 'index.html')
        if url.path.startswith('/api/'):
            return self.say(dict(error='This device is not paired.'), 401)
        self.file(url.path[1:] if url.path[1:] in BEFORE else 'pair.html')

    def post_away(self, url, given):
        user, paired = self.away()
        there = self.server.desk.remote
        if not user or self.headers.get('X-ONI-Bench') != '1' or self.headers.get('Origin') != 'https://' + there.settings['host']:
            return self.say(dict(error='Not allowed.'), 403)
        if url.path == '/pair':
            with self.server.desk.lock:
                token = there.join(given.get('code'), given.get('name'), user)
            if not token:
                return self.say(dict(error='This code is wrong or no longer valid. Ask for a new one in the settings on the computer itself.'), 403)
            return self.send(200, b'{}', Set_Cookie=f'{remote.COOKIE}={token}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000')
        if not paired:
            return self.say(dict(error='This device is not paired.'), 401)
        self.carry_out(POST, url.path[5:] if url.path.startswith('/api/') else '', given, here=False)

    # ---- requests
    def do_GET(self):
        url = urlsplit(self.path)
        given = {k: v[0] for k, v in parse_qs(url.query).items()}
        if remote.Remote.passed(self.headers):
            return self.get_away(url, given)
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
        origin, away = self.headers.get('Origin'), remote.Remote.passed(self.headers)
        if not away and (not self.hosted() or not self.known() or self.headers.get('X-ONI-Bench') != '1' or origin and urlsplit(origin).netloc != self.headers.get('Host')):
            return self.say(dict(error='Not allowed.'), 403)
        try:
            given = json.loads(body or b'{}')
        except ValueError:
            given = None
        if not isinstance(given, dict):
            return self.say(dict(error='The request must be a JSON object.'), 400)
        if away:
            return self.post_away(url, given)
        self.carry_out(POST, url.path[5:] if url.path.startswith('/api/') else '', given)

    def carry_out(self, routes, path, given, here=True):
        for pattern, what, *only in routes:
            found = re.fullmatch(pattern, path)
            if found:
                if only and not here:
                    return self.say(dict(error='This can only be done on the computer itself.'), 403)
                try:
                    value = what(self.server.desk, given, *found.groups())
                    return self.say(dict(value, here=here) if path == 'overview' else value)
                except desk.Wrong as problem:
                    return self.say(dict(error=str(problem)), 400)
                except (KeyError, TypeError, ValueError) as problem:
                    print(time.strftime('%H:%M:%S'), path, repr(problem), file=sys.stderr, flush=True)
                    return self.say(dict(error='The request could not be carried out.'), 400)
                except ConnectionError:                 # the page is gone
                    raise
                except OSError as problem:              # a file that is gone or in use. Never a connection without an answer
                    print(time.strftime('%H:%M:%S'), path, repr(problem), file=sys.stderr, flush=True)
                    return self.say(dict(error='A file could not be read or written. Try it again.'), 500)
        self.say(dict(error='There is no such request.'), 404)


def number(given, key):
    return int(given.get(key, '0'))


def checked(d, given):
    request, run, text = d.check(given)
    return dict(custom='prompt' in run, prompt=text, id=run['id'][:12])


HERE_ONLY = True              # not from another device
GET = [
    ('overview', lambda d, g: d.overview()),
    ('choices', lambda d, g: d.choices('again' in g)),
    ('setup', lambda d, g: d.setup()),
    ('notifications', lambda d, g: d.notifications(number(g, 'after'))),
    ('history', lambda d, g: d.past()),
    ('compare', lambda d, g: d.compare(g.get('ids'))),
    ('export', lambda d, g: d.export(g.get('format'), g.get('ids'), g.get('sight', 'whole'))),
    ('tray', lambda d, g: tray(d, number(g, 'after'))),
    ('remote', lambda d, g: dict(d.remote.shown(), listening=d.port), HERE_ONLY),
    (f'attempts/{ID}', lambda d, g, key: d.detail(key)),
    (f'attempts/{ID}/viewer', lambda d, g, key: d.viewer(key, g.get('mark'))),
    (f'attempts/{ID}/snapshots/([a-z0-9.]+)', lambda d, g, key, name: d.picture(key, name)),
    (f'attempts/{ID}/diagnostics', lambda d, g, key: d.diagnostics(key)),
    (f'attempts/{ID}/activity', lambda d, g, key: d.activity(key, number(g, 'after'))),
    (f'attempts/{ID}/activity/([0-9]+)', lambda d, g, key, seq: d.entry(key, int(seq))),
]
POST = [
    ('check', lambda d, g: checked(d, g)),
    ('settings', lambda d, g: d.change_settings(g)),
    ('presets', lambda d, g: d.save_preset(g['name'], g['request'])),
    ('presets/delete', lambda d, g: d.drop_preset(g['name'])),
    ('saves', lambda d, g: d.register(g), HERE_ONLY),
    ('saves/browse', lambda d, g: d.browse(), HERE_ONLY),
    ('accounts', lambda d, g: d.accounts.add(g['provider'], d.title(g['name'], 'the account')), HERE_ONLY),
    (f'accounts/{SHORT}/check', lambda d, g, key: d.accounts.check(key)),
    (f'accounts/{SHORT}/confirm', lambda d, g, key: d.accounts.check(key, confirm=True), HERE_ONLY),
    (f'accounts/{SHORT}/signin', lambda d, g, key: d.accounts.sign_in(key), HERE_ONLY),
    (f'accounts/{SHORT}/threshold', lambda d, g, key: d.limit(key, g['threshold']), HERE_ONLY),
    (f'accounts/{SHORT}/remove', lambda d, g, key: d.drop_account(key), HERE_ONLY),
    ('remote', lambda d, g: d.remote.change(g), HERE_ONLY),
    ('remote/pair', lambda d, g: d.remote.pair(), HERE_ONLY),
    ('remote/drop', lambda d, g: d.remote.drop(g['id']), HERE_ONLY),
    ('queue', lambda d, g: d.run_queue(g['on'] is True)),
    ('queue/add', lambda d, g: d.enqueue(g['id'], g.get('approve'))),
    ('queue/remove', lambda d, g: d.leave(g['id'])),
    ('queue/move', lambda d, g: d.move(g['id'], g['to'])),
    ('attempts', lambda d, g: d.live(d.create(g['name'], g['request']))),
    (f'attempts/{ID}/preflight', lambda d, g, key: d.preflight(key)),
    (f'attempts/{ID}/start', lambda d, g, key: d.live(d.start(key, g.get('approve')))),
    (f'attempts/{ID}/stop', lambda d, g, key: d.live(d.stop(key))),
    (f'attempts/{ID}/inspect', lambda d, g, key: d.live(d.inspect(key, g['mode']))),
    (f'attempts/{ID}/continue', lambda d, g, key: d.live(d.proceed(key))),
    (f'attempts/{ID}/resume', lambda d, g, key: d.live(d.resume(key))),
    (f'attempts/{ID}/restart', lambda d, g, key: d.live(d.decide(key, 'restart', g.get('approve')))),
    (f'attempts/{ID}/cancel', lambda d, g, key: d.live(d.decide(key, 'cancel'))),
    (f'attempts/{ID}/acknowledge', lambda d, g, key: d.live(d.acknowledge(key))),
    (f'attempts/{ID}/cleanup', lambda d, g, key: d.live(d.cleanup(key))),
    (f'attempts/{ID}/delete', lambda d, g, key: d.delete(key, g.get('confirm')), HERE_ONLY),
    ('shutdown', lambda d, g: shutdown(d), HERE_ONLY),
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
        self.desk, self.key, d.port = d, secrets.token_urlsafe(32), self.server_port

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
    options.add_argument('--port', type=int, help='default: any free one, or that of the remote access if it is on')
    options.add_argument('--runner', type=Path, default=desk.RUNNER)
    given = options.parse_args(argv)
    given.data.mkdir(parents=True, exist_ok=True)
    only = os.open(given.data / 'service.lock', os.O_RDWR | os.O_CREAT)
    try:
        msvcrt.locking(only, msvcrt.LK_NBLCK, 1)
    except OSError:
        print('The dashboard is running already.', file=sys.stderr)
        return 3
    d, note = desk.Desk(given.data, given.runner), given.data / 'service.json'
    port = given.port if given.port is not None else d.remote.settings['port'] if d.remote.settings['on'] else 0
    try:
        service = Service(d, port)
    except OSError:             # Somebody else has it. The dashboard is more important than the other devices.
        service = Service(d)
        d.tell('technical_failure', 'No remote access', f'Another program uses port {port}. Choose another one in the settings.')
    desk.keep(note, dict(port=service.server_port, key=service.key, pid=os.getpid()))
    try:
        service.run()
    finally:
        note.unlink(missing_ok=True)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
