"""The accounts that attempts can use, each a name of the operator for one sign-in of Codex or Claude Code.

Both programs keep a sign-in in a folder: the usual one of the computer, or one of its own in ~/ONI-Bench/Accounts/<provider>/<name>. That is how several accounts or workspaces of the same
provider are kept apart. Signing in happens in the program itself, in a console window of its own. This program never asks for a password, never opens those folders, and never sees a token.

accounts.json in the data folder has for each account

    id, provider, name, home        home is null for the usual sign-in
    threshold                       in percent of the included usage, for every window of the plan, counted by the provider with everything else that the account is used for
    who, salt                       a hash of who was signed in when the operator last confirmed it. Another one is never used without a new confirmation
    checked                         what the last look has found: plan, windows, and why the account cannot be used now

A look asks the program for its account and its usage. No model is asked, so it costs nothing.
"""
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time
import uuid

import claude
import codex
import guarded

PROVIDERS = dict(codex='Codex', claude='Claude Code')
PROGRAMS = dict(codex=codex, claude=claude)
LOGIN = dict(codex=['login'], claude=['auth', 'login'])
OTHER = 'somebody else is signed in than when you confirmed this account'


class Accounts:
    def __init__(self, data, load, keep, need, plain):
        self.file, self.root, self.load, self.keep, self.need, self.plain = data / 'accounts.json', data.parent / 'Accounts', load, keep, need, plain
        self.lock, self.looks = threading.RLock(), {}
        self.rows = [r for r in load(self.file, []) if isinstance(r, dict) and r.get('provider') in PROVIDERS]
        for provider, name in PROVIDERS.items():        # The usual sign-ins are always there, whether or not somebody uses them.
            if not any(r['id'] == provider for r in self.rows):
                self.rows.insert(list(PROVIDERS).index(provider), self.row(provider, provider, f'{name}, usual sign-in', None))

    @staticmethod
    def row(key, provider, name, home):
        return dict(id=key, provider=provider, name=name, home=home, threshold=100, salt=secrets.token_hex(16), who=None, checked=None)

    def store(self):
        self.keep(self.file, self.rows)

    def get(self, key):
        found = next((r for r in self.rows if r['id'] == key), None)
        self.need(found, 'There is no such account.')
        return found

    def shown(self, row):
        """For the pages: no folder, and nothing that says who it is"""
        return dict({k: row[k] for k in ('id', 'provider', 'name', 'threshold', 'checked')}, program=PROVIDERS[row['provider']], usual=row['home'] is None, confirmed=row['who'] is not None)

    def all(self):
        with self.lock:
            return [self.shown(r) for r in self.rows]

    # ---- by the operator
    def add(self, provider, name):
        self.need(provider in PROVIDERS, 'Choose Codex or Claude Code.')
        with self.lock:
            self.need(name not in [r['name'] for r in self.rows], 'Another account has this name already.')
            key = uuid.uuid4().hex[:8]
            home = self.root / provider / f'{re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "account"}-{key}'
            home.mkdir(parents=True)
            self.rows.append(self.row(key, provider, name, str(home)))
            self.store()
            return self.shown(self.rows[-1])

    def remove(self, key):
        """Only from the list. The folder with the sign-in belongs to the provider's program, and the operator deletes it."""
        with self.lock:
            row = self.get(key)
            self.need(row['home'], 'The usual sign-in stays in the list. Attempts use it only if you choose it.')
            self.rows.remove(row)
            self.store()
        return dict(folder=self.plain(row['home']))

    def limit(self, key, threshold):
        self.need(type(threshold) in (int, float) and 1 <= threshold <= 100, 'The threshold must be 1 to 100 percent of the included usage.')
        with self.lock:
            row = self.get(key)
            row['threshold'] = threshold
            self.store()
            return self.shown(row)

    def sign_in(self, key):
        """Opens the program's own sign-in in a new window. Whoever reads this program learns nothing of what happens there."""
        row = self.get(key)
        self.need(row['home'], f'The usual sign-in belongs to your own work. Change it in {PROVIDERS[row["provider"]]} itself, or add an account here.')
        program, words = PROGRAMS[row['provider']], subprocess.list2cmdline
        Path(row['home']).mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(f'"{os.environ.get("COMSPEC", "cmd.exe")}" /d /s /c "{words([*program.command(), *LOGIN[row["provider"]]])} & pause"', env=program.environment(row['home']), cwd=row['home'],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError as error:
            self.need(False, f'{PROVIDERS[row["provider"]]} could not be started. {self.plain(error)}')
        return self.shown(row)

    # ---- a look
    def check(self, key, confirm=False):
        """Asks the provider's program. confirm: the operator says that whoever is signed in now is the right one. The first look confirms by itself."""
        with self.lock:
            row = dict(self.get(key))
            one = self.looks.setdefault(key, threading.Lock())
        with one:                       # two programs at once would only get in each other's way
            try:
                now = PROGRAMS[row['provider']].look(row['home'], row['threshold'])
            except (codex.Stop, OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
                now = dict(who=None, plan=None, windows=[], full=False, problem=f'{PROVIDERS[row["provider"]]} did not say what is needed: {error}')
        with self.lock:
            row, who = self.get(key), now['who'] and guarded.mark(now['who'], self.get(key)['salt'])
            if who and (confirm or row['who'] is None):
                row['who'] = who
            other = bool(who) and who != row['who']
            row['checked'] = dict(at=round(time.time(), 1), problem=OTHER if other else now['problem'] and self.plain(now['problem']), other=other, full=now['full'], plan=now['plan'], windows=now['windows'])
            self.store()
            return self.shown(row)

    def policy(self, key):
        """What the contestant needs of it, see agent/guarded.py"""
        return {k: self.get(key)[k] for k in ('provider', 'home', 'who', 'salt', 'threshold')}
