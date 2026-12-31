"""The dashboard on another device of the operator, through Tailscale Serve. Off unless the operator turns it on.

This program goes on listening on 127.0.0.1 only. It opens no port and never runs Tailscale. The operator lets Tailscale Serve pass its address on, see SETUP.md. A request that has come that
way is answered only if all of this is true:

    it is for the name that the operator has entered, which only devices of the operator's tailnet can reach
    Tailscale says who sent it (Tailscale-User-Login), and that person is on the operator's list. Serve removes such a header from what others send, and requests over the public Funnel
    and from tagged devices have none
    it has the cookie of a device that was paired. For that the operator asks for a code on this computer, which holds for ten minutes, one device and five tries

Everything else gets one and the same refusal. remote.json has only hashes of the cookies. A paired device can watch, and start, stop and resume attempts. What belongs to this computer stays
here: accounts and sign-ins, start saves, these settings and closing the program.
"""
import hashlib
import re
import secrets
import time

COOKIE = '__Host-oni_bench_device'
PORT = 47650
LETTERS = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
LIVES, TRIES = 600, 5
PASSED = 'Tailscale-User-Login', 'Tailscale-Funnel-Request', 'X-Forwarded-For', 'X-Forwarded-Host', 'X-Forwarded-Proto'         # any of them: it has not begun on this computer
SETTINGS = dict(on=False, host='', users=[], port=PORT)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Remote:
    def __init__(self, file, load, keep, need):
        self.file, self.keep, self.need, self.code = file, keep, need, None
        kept = load(file, {})
        self.settings = dict(SETTINGS, **{k: kept[k] for k in SETTINGS if k in kept})
        self.devices = kept.get('devices', [])

    def store(self):
        self.keep(self.file, dict(self.settings, devices=self.devices))

    def shown(self):
        return dict(self.settings, devices=[{k: d[k] for k in ('id', 'name', 'user', 'at', 'seen')} for d in self.devices], pairing=bool(self.code and time.monotonic() < self.code['until']))

    def change(self, given):
        new = dict(self.settings, **given)
        self.need(set(new) == set(SETTINGS) and type(new['on']) is bool and type(new['port']) is int and 1024 <= new['port'] <= 65535, 'A value for the remote access is not allowed.')
        self.need(isinstance(new['host'], str) and isinstance(new['users'], list) and all(isinstance(u, str) for u in new['users']), 'A value for the remote access is not allowed.')
        new.update(host=new['host'].strip().lower().rstrip('.'), users=sorted({u.strip().lower() for u in new['users'] if u.strip()}))
        self.need(not new['host'] or re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net', new['host']), 'Enter the name of this computer in your tailnet, such as my-pc.tail1234.ts.net.')
        self.need(not new['on'] or new['host'] and new['users'], 'Enter the name of this computer in your tailnet and at least one login name first.')
        self.settings = new
        self.store()
        return self.shown()

    # ---- devices
    def pair(self):
        """A code for one device, on the page of this computer"""
        self.need(self.settings['on'], 'Turn the remote access on first.')
        text = ''.join(secrets.choice(LETTERS) for _ in range(8))
        self.code = dict(text=text, until=time.monotonic() + LIVES, tries=TRIES)
        return dict(code=f'{text[:4]}-{text[4:]}', seconds=LIVES)

    def join(self, given, name, user):
        """The cookie for a device that has sent the right code, or None"""
        code = self.code
        if not code or time.monotonic() > code['until'] or not isinstance(given, str):
            return None
        code['tries'] -= 1
        if code['tries'] < 1:
            self.code = None
        if not secrets.compare_digest(re.sub('[^A-Z0-9]', '', given.upper()).encode(), code['text'].encode()):
            return None
        self.code, token = None, secrets.token_urlsafe(32)
        shown = ''.join(c for c in name if c.isprintable()).strip()[:40] if isinstance(name, str) else ''
        self.devices.append(dict(id=secrets.token_hex(4), name=shown or 'A device', user=user, hash=digest(token), at=round(time.time()), seen=round(time.time())))
        self.store()
        return token

    def drop(self, key):
        self.devices = [d for d in self.devices if d['id'] != key]
        self.store()
        return self.shown()

    # ---- who asks
    @staticmethod
    def passed(headers):
        return any(headers.get(name) is not None for name in PASSED)

    def user(self, headers):
        """The login of a person on the list, for a request to the right name. None for everything else"""
        user = (headers.get('Tailscale-User-Login') or '').strip().lower()
        host = (headers.get('X-Forwarded-Host') or headers.get('Host') or '').strip().lower()
        ok = self.settings['on'] and headers.get('Tailscale-Funnel-Request') is None and host in (self.settings['host'], self.settings['host'] + ':443') and user in self.settings['users']
        return user if ok else None

    def device(self, token, user):
        """A paired device, which belongs to the person who has paired it"""
        found = next((d for d in self.devices if secrets.compare_digest(d['hash'], digest(token)) and d['user'] == user), None)
        if found and time.time() - found['seen'] > 3600:
            found['seen'] = round(time.time())
            self.store()
        return found
