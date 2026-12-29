"""run_script and the workspace offline: the real server and the real isolation of Windows, on the stand-in colony, and then the whole runner. ONI is not touched.

IsolationTest shows what Windows refuses, with a program that has ctypes and sockets ready, which a script never has. The other tests show what a script can do.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import test_run
from test_inspect import Things
from test_map import Session
from test_reader import build
from test_run import HERE
from mapworld import World

import sandbox          # noqa: E402  from agent/, which test_run added
import script_host      # noqa: E402
import scripting        # noqa: E402
import workspace        # noqa: E402

FIND_OS = 'import random\nos = random._os\n'            # a way to a module that a script should not see
FIND_HOST = 'host = next(c.cell_contents for c in get_status.__closure__ if hasattr(c.cell_contents, "ask"))\n'


class Lab(Things):
    """The stand-in objects of test_inspect.py, which have settings, and the made-up colony of test_status.py, in one session."""

    def __init__(self, run, *known):
        super().__init__(run, *known)
        self.server.save(dict(self.server.state(), told=[]))

    def answer(self, line):
        return Session.answer(self, line) if line.split('|')[0] in ('get_map', 'get_status', 'get_reports') else super().answer(line)


def use(s, name, /, **given):
    """(is it an error, the answer)"""
    result = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=given)))['result']
    s.text = result['content'][0]['text']
    return result['isError'], json.loads(s.text)


class Base(unittest.TestCase):
    maxDiff = None

    def ok(self, s, name, /, **given):
        bad, body = use(s, name, **given)
        self.assertFalse(bad, (body, (s.folder / 'server.jsonl').read_text(encoding='utf-8')[-800:]))
        return body

    def bad(self, s, name, code, /, **given):
        bad, body = use(s, name, **given)
        self.assertEqual((bad, body.get('error') if isinstance(body, dict) else body), (True, code), body)
        return body

    def script(self, s, code, **args):
        return self.ok(s, 'run_script', code=code, args=args)

    def fails(self, s, code, script):
        return self.bad(s, 'run_script', code, code=script)

    def plain(self):
        s = Session(World())
        self.addCleanup(s.room.cleanup)
        return s

    def log(self, s):
        return [json.loads(line) for line in (s.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()]


class WorkspaceTest(Base):
    def test_five_operations(self):
        s = self.plain()
        plan = 'notes/día 1/plan.md'
        self.assertEqual(self.ok(s, 'list_files'), dict(files=dict(fields=['path', 'bytes'], rows=[]), used_bytes=0, quota_bytes=32 << 20))
        self.assertEqual(self.ok(s, 'write_file', path=plan, content='Größe\nzwei\nzwei\n'), dict(path=plan, bytes=18))
        self.assertEqual(self.ok(s, 'read_file', path='NOTES/día 1/plan.md'), dict(content='Größe\nzwei\nzwei\n'), 'as written, also the ends of the lines')
        self.bad(s, 'edit_file', 'text_not_unique', path=plan, old_text='zwei', new_text='2')
        self.bad(s, 'edit_file', 'text_not_found', path=plan, old_text='drei', new_text='3')
        self.assertEqual(self.ok(s, 'edit_file', path=plan, old_text='zwei', new_text='2', replace_all=True), dict(path=plan, bytes=12, replacements=2))
        self.assertEqual(self.ok(s, 'edit_file', path=plan, old_text='Größe\n', new_text=''), dict(path=plan, bytes=4, replacements=1))
        self.ok(s, 'write_file', path='a.py', content='')
        self.assertEqual(self.ok(s, 'list_files')['files']['rows'], [['a.py', 0], [plan, 4]])
        self.assertEqual(self.ok(s, 'list_files', path='notes')['files']['rows'], [[plan, 4]])
        self.bad(s, 'list_files', 'not_a_folder', path='a.py')
        self.bad(s, 'list_files', 'not_found', path='b')
        for name, more in ('read_file', {}), ('write_file', dict(content='')), ('delete_file', {}):
            self.bad(s, name, 'not_a_file', path='notes', **more)
        self.assertEqual(self.ok(s, 'delete_file', path=plan), dict(path=plan))
        self.bad(s, 'delete_file', 'not_found', path=plan)
        self.bad(s, 'read_file', 'not_found', path=plan)
        self.bad(s, 'write_file', 'not_found', path='a.py/b', content='')
        self.assertEqual([p.name for p in (s.folder / 'workspace').rglob('*')], ['a.py'], 'empty folders go too')
        self.assertEqual(s.asked, [], 'the game is not asked')

    def test_paths_stay_inside(self):
        s = self.plain()
        for path in ('../map.start', 'a/../../map.start', '/etc/x', 'C:/x', 'c:x', '\\\\server\\x', 'a\\b', '', '.', '..', 'a//b', 'a/', './a', 'a:stream', 'NUL', 'con.txt', 'x/COM1.py', 'a. ', 'a.',
                     'a\x00b', 'a\nb', 'a?', 'a*', '\\\\?\\C:\\x', 'x' * 101, 'a/' * 10 + 'b', ('y' * 50 + '/') * 4 + 'z', '\ud800'):
            for name, more in ('read_file', {}), ('write_file', dict(content='x')), ('delete_file', {}), ('list_files', {}), ('edit_file', dict(old_text='x', new_text='y')):
                with self.subTest(path=path, tool=name):
                    self.bad(s, name, 'invalid_path', path=path, **more)
            self.bad(s, 'run_script', 'invalid_path', file=path)
        self.assertEqual(list((s.folder / 'workspace').iterdir()), [])
        # A link that someone else put there is not followed.
        (s.folder / 'other').mkdir()
        (s.folder / 'other/secret').write_text('x')
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(s.folder / 'workspace/link'), str(s.folder / 'other')], check=True, capture_output=True)
        try:
            for name, more in ('read_file', {}), ('write_file', dict(content='y')), ('delete_file', {}):
                self.bad(s, name, 'invalid_path', path='link/secret', **more)
            self.assertEqual((s.folder / 'other/secret').read_text(), 'x')
        finally:
            os.rmdir(s.folder / 'workspace/link')

    def test_invalid_parameters(self):
        s = self.plain()
        for name, given in (('read_file', {}), ('read_file', dict(path=1)), ('read_file', dict(path='a', more=1)), ('write_file', dict(path='a')), ('write_file', dict(path='a', content=None)),
                            ('write_file', dict(path='a', content='\ud800')), ('edit_file', dict(path='a', old_text='', new_text='x')),
                            ('edit_file', dict(path='a', old_text='b', new_text='x', replace_all=1)), ('list_files', dict(path=None)), ('delete_file', {})):
            with self.subTest(name, given=given):
                self.bad(s, name, 'invalid_parameter', **given)
        result = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='list_files', arguments=[1])))['result']
        self.assertEqual(json.loads(result['content'][0]['text'])['error'], 'invalid_parameter')

    def test_quota_for_every_way(self):
        s = self.plain()
        with mock.patch.object(workspace, 'QUOTA', 1000), mock.patch.object(workspace, 'MOST_FILES', 4):
            self.ok(s, 'write_file', path='a', content='x' * 600)
            self.bad(s, 'write_file', 'quota_exceeded', path='b', content='x' * 401)
            self.ok(s, 'write_file', path='b', content='ß' * 200)
            self.assertEqual(self.ok(s, 'list_files')['used_bytes'], 1000)
            self.bad(s, 'edit_file', 'quota_exceeded', path='a', old_text='x', new_text='xx', replace_all=True)
            self.ok(s, 'write_file', path='a', content='y' * 600)       # the old size does not count
            self.assertIn('quota_exceeded', self.fails(s, 'script_error', 'with open("a", "a") as f:\n    f.write("z")')['message'])
            self.assertEqual(self.script(s, 'try:\n    write_file(path="c", content="z")\nexcept ToolError as e:\n    return e.error["error"]'), 'quota_exceeded')
            self.assertEqual(self.ok(s, 'read_file', path='a')['content'], 'y' * 600, 'a refused write leaves the old file')
            self.ok(s, 'delete_file', path='a')
            self.bad(s, 'write_file', 'too_many_files', path='d/e/f/g', content='')
            self.ok(s, 'write_file', path='d/e/f', content='')
            self.assertIn('too_many_files', self.fails(s, 'script_error', 'open("g", "w")')['message'])
        self.assertEqual([p.name for p in s.folder.iterdir() if 'workspace' in p.name], ['workspace'], 'nothing half-written stays')

    def test_real_quota(self):
        s = self.plain()
        self.assertEqual(self.script(s, '''
part = b'x' * (4 << 20)
for n in range(9):
    try:
        with open('big/%d' % n, 'wb') as f:
            f.write(part)
    except OSError as error:
        return [n, str(error)[:14], list_files()['used_bytes']]'''), [8, 'quota_exceeded', 32 << 20])
        self.bad(s, 'write_file', 'quota_exceeded', path='one', content='1')

    def test_long_and_binary_files(self):
        s = self.plain()
        self.assertEqual(self.script(s, '''
with open('long.txt', 'w') as f:
    f.write('line\\n' * 100000)
with open('data.bin', 'wb') as f:
    f.write(bytes(range(256)))
return [len(open('long.txt').read()), len(read_file(path='long.txt')['content']), open('data.bin', 'rb').read()[-1]]'''), [500000, 500000, 255])
        self.bad(s, 'read_file', 'too_large', path='long.txt')
        self.bad(s, 'read_file', 'not_text', path='data.bin')

    def test_it_stays_for_one_run(self):
        s = self.plain()
        self.ok(s, 'write_file', path='lib/plan.py', content='SIZE = 4\n')
        s.restart()                     # Codex can start the server again, also after its context was shortened
        self.assertEqual(self.script(s, 'from lib.plan import SIZE\nreturn SIZE'), 4)
        other = self.plain()
        self.assertEqual(self.ok(other, 'list_files')['files']['rows'], [])
        self.assertEqual(self.fails(other, 'script_error', 'from lib.plan import SIZE')['type'], 'ModuleNotFoundError')

    def test_nothing_after_the_run(self):
        s = self.plain()
        self.ok(s, 'write_file', path='a', content='x')
        (s.folder / 'submitted').write_text('')
        self.bad(s, 'read_file', 'run_ended', path='a')
        self.fails(s, 'run_ended', 'return 1')


class ScriptTest(Base):
    def test_both_forms_and_args(self):
        s = self.plain()
        self.assertEqual(self.ok(s, 'run_script', code="return args['n'] + 1", args=dict(n=2)), 3)
        self.assertEqual(s.text, '3')
        self.ok(s, 'write_file', path='scripts/inventory.py',
                content='\ufeff"""A saved script."""\ndef twice(x):\n    return 2 * x\nif args:\n    return {"id": twice(args["building_id"])}\n')
        self.assertEqual(self.ok(s, 'run_script', file='scripts/inventory.py', args=dict(building_id=42)), dict(id=84))
        self.assertIsNone(self.ok(s, 'run_script', file='scripts/inventory.py'), 'args are only for one call')
        for code, value in (('', None), ('# nothing', None), ('print("lost")', None), ('x = """a\n b"""\nreturn x', 'a\n b'),
                            ('return [1.5, True, None, "Größe", {"a": (1, 2)}, {1: 2}]', [1.5, True, None, 'Größe', dict(a=[1, 2]), {'1': 2}])):
            self.assertEqual(self.script(s, code), value, code)

    def test_invalid_requests(self):
        s = self.plain()
        for given in ({}, dict(code='1', file='a'), dict(code=1), dict(file=None), dict(code='1', args=[1]), dict(code='1', args=None), dict(code='1', timeout=9), dict(args={})):
            with self.subTest(given=given):
                self.bad(s, 'run_script', 'invalid_parameter', **given)
        self.bad(s, 'run_script', 'not_found', file='a.py')
        self.ok(s, 'write_file', path='b/a.py', content='')
        self.bad(s, 'run_script', 'not_a_file', file='b')
        self.assertFalse((s.folder / 'runtime').exists(), 'nothing was started')

    def test_errors_are_short_and_say_where(self):
        s = self.plain()
        self.assertEqual(self.fails(s, 'script_error', 'x = 1\nx = {}["temperature_c"]'), dict(error='script_error', message="'temperature_c'", type='KeyError', file=None, line=2))
        self.assertEqual(self.fails(s, 'script_error', 'a = 1\nb = = 2')['line'], 2)
        self.ok(s, 'write_file', path='lib/deep.py', content='def go():\n\n    return json.loads("?")\n')
        self.assertEqual(self.fails(s, 'script_error', 'import lib.deep\nlib.deep.go()'),
                         dict(error='script_error', message="name 'json' is not defined", type='NameError', file='lib/deep.py', line=3))
        # What the script had read does not reach the model in an error.
        got = self.fails(s, 'script_error', 'secret = "Sandstone 800 kg " * 100\nfloat(secret)')
        self.assertEqual((got['message'], got['type']), ("could not convert string to float: '…'", 'ValueError'))
        self.assertLess(len(self.fails(s, 'script_error', 'raise ValueError("no quotes " * 1000)')['message']), 301)
        self.assertLess(len(self.fails(s, 'script_error', 'raise type("X" * 9000, (Exception,), {})("a")')['type']), 301)
        self.fails(s, 'result_not_json', 'return {1, 2}')
        self.fails(s, 'result_not_json', 'return float("nan")')
        self.fails(s, 'result_not_json', 'yield 1')
        self.fails(s, 'result_not_json', 'a = []\na.append(a)\nreturn a')
        self.fails(s, 'result_too_large', 'return "x" * 100001')
        self.assertEqual(len(self.script(s, 'return "x" * 99998')), 99998)

    def test_modules(self):
        s = self.plain()
        self.assertEqual(self.script(s, '\n'.join(f'import {m}' for m in script_host.APPROVED if m != '__future__') + '''
import collections.abc
from datetime import datetime as when
return [hashlib.sha256(b"a").hexdigest()[:8], str(decimal.Decimal("0.1") * 3), when.strptime("2026-12-28", "%Y-%m-%d").day, zlib.crc32(b"a"), unicodedata.name("a"), json.loads("[1]"),
        random.Random(1).randint(1, 6), statistics.mean([1, 2, 6])]'''), ['ca978112', '0.3', 28, 3904355907, 'LATIN SMALL LETTER A', [1], 2, 3])
        for name in ('os', 'sys', 'subprocess', 'socket', 'ctypes', 'threading', '_thread', 'pathlib', 'importlib', 'nt', 'gc', 'multiprocessing', 'asyncio', 'winreg', 'workspace', 'nowhere'):
            self.assertEqual(self.fails(s, 'script_error', f'import {name}')['type'], 'ModuleNotFoundError', name)
        self.ok(s, 'write_file', path='blue/print.py', content='from .size import W\nfrom math import pi\ndef cells(x):\n    return [x + i for i in range(W)]\n')
        self.ok(s, 'write_file', path='blue/size.py', content='W = 3\n')
        self.ok(s, 'write_file', path='pack/__init__.py', content='import os\n')
        self.ok(s, 'write_file', path='helper.py', content='def total():\n    return [len(list_files()["files"]["rows"]), open("blue/size.py").read()]\n')
        self.assertEqual(self.script(s, 'from blue.print import cells\nimport helper\nreturn [cells(4), helper.total()]'), [[4, 5, 6], [4, 'W = 3\n']], 'they have the tools too')
        self.assertEqual(self.fails(s, 'script_error', 'import pack')['file'], 'pack/__init__.py')

    def test_files_are_ordinary(self):
        s = self.plain()
        self.assertEqual(self.script(s, '''
import csv, io, json
with open('log.csv', 'w') as f:
    w = csv.writer(f, lineterminator='\\n')
    w.writerow(['a', 1])
with open('log.csv', 'a') as f:
    print('b', 2, sep=',', file=f)
rows = list(csv.reader(open('log.csv')))
left_open = open('state.json', 'w')
json.dump(rows, left_open)
with open('state.bin', 'wb') as f:
    f.write(b'abc')
with open('state.bin', 'r+b') as f:
    f.seek(1)
    f.write(b'X')
got = []
for name, mode in ('none', 'r'), ('log.csv', 'x'), ('../map.start', 'r'), ('new/dir', 'x'), ('new', 'r'), ('log.csv', 'rw'):
    try:
        open(name, mode)
        got.append('fine')
    except Exception as error:
        got.append(type(error).__name__)
try:
    io.open('C:/Windows/win.ini')
except Exception as error:
    got.append(type(error).__name__)
try:
    open('log.csv').write('x')
except io.UnsupportedOperation:
    got.append('read only')
return [rows, open('state.bin', 'rb').read().decode(), got]'''),
                         [[['a', '1'], ['b', '2']], 'aXc', ['FileNotFoundError', 'FileExistsError', 'ValueError', 'fine', 'IsADirectoryError', 'ValueError', 'ValueError', 'read only']])
        self.assertEqual(self.ok(s, 'read_file', path='state.json')['content'], '[["a", "1"], ["b", "2"]]', 'closed at the end')
        self.assertEqual(self.ok(s, 'read_file', path='log.csv')['content'], 'a,1\nb,2\n')

    def test_limits(self):
        s = self.plain()
        began = time.monotonic()
        self.fails(s, 'cpu_limit', 'while True:\n    pass')
        self.assertLess(time.monotonic() - began, 15)
        used = self.log(s)[-1]['measured']['cpu_seconds']
        self.assertTrue(4.9 <= used < 5.6, used)
        self.fails(s, 'cpu_limit', FIND_OS + 'while True:\n    try:\n        os.stat("C:/")\n    except OSError:\n        pass')            # time inside Windows counts too
        self.fails(s, 'memory_limit', 'x = []\nwhile True:\n    x.append(bytearray(10 << 20))')
        self.assertLessEqual(self.log(s)[-1]['measured']['peak_mb'], 256)
        self.assertEqual(self.script(s, 'try:\n    x = bytearray(256 << 20)\nexcept MemoryError:\n    return len(bytearray(200 << 20)) >> 20'), 200)
        with mock.patch.object(scripting, 'IDLE', 1):
            self.fails(s, 'time_limit', 'import time\ntime.sleep(60)')
        with mock.patch.object(scripting, 'WHOLE', 1):
            self.fails(s, 'time_limit', 'import time\nwhile True:\n    time.sleep(.2)\n    list_files()')
        self.assertEqual(self.fails(s, 'script_error', 'def f():\n    f()\nf()')['type'], 'RecursionError')
        self.assertEqual(self.script(s, 'return 1'), 1, 'the next one starts anew')

    def test_a_hostile_script(self):
        """A script that finds the hidden modules is still inside. It can end itself, but neither block nor confuse the server."""
        s = self.plain()
        (s.folder / 'secret.txt').write_text('x')
        for what in (f'os.open({str(s.folder / "secret.txt")!r}, 0)', 'os.open(r"C:\\Windows\\win.ini", 0)', 'os.stat(r"C:\\Users")', 'os.mkdir(r"C:\\Users\\Public\\bench")',
                     'os.execv(r"C:\\Windows\\System32\\whoami.exe", ["whoami"])'):
            self.assertEqual(self.fails(s, 'script_error', FIND_OS + what)['type'], 'PermissionError', what)
        self.assertEqual(self.script(s, FIND_OS + '''
found = set()
for kind in ().__class__.__base__.__subclasses__():
    for value in list(vars(kind).values()):
        space = getattr(value, '__globals__', None)
        if space:
            found.update(str(v) for v in space.values() if isinstance(v, (str, list, dict)))
            found.add(value.__code__.co_filename)
return [len(found) > 100, [f[:300] for f in found if 'Users' in f or 'AppData' in f][:5]]'''), [True, []], 'no path of this computer')
        frame = 'import struct\nos.write(1, struct.pack(">II", %d, %d) + %r)\nwhile True: pass'
        self.fails(s, 'script_crashed', FIND_OS + 'os._exit(3)')
        self.fails(s, 'script_crashed', FIND_OS + 'os.close(1)')
        self.fails(s, 'script_crashed', FIND_OS + 'os.write(1, b"x" * 100)')
        self.fails(s, 'script_crashed', FIND_OS + frame % (2, 0, b'[]'))
        self.fails(s, 'script_crashed', FIND_OS + frame % (2, 0, b'{}'))
        self.fails(s, 'script_crashed', FIND_OS + frame % (9, 0, b'{"call":1}'[:9]))
        self.fails(s, 'result_not_json', FIND_OS + frame % (13, 3, b'{"done":true}NaN'))
        self.fails(s, 'result_not_json', FIND_OS + frame % (13, 60000, b'{"done":true}' + b'[' * 60000))
        self.assertEqual(self.script(s, FIND_HOST + '''
return [host.ask(b'{"seconds": 1}', call='wait')[1].decode(), host.ask(b'{}', call='nothing')[1].decode(), host.ask(b'[' * 100000, call='get_status')[1].decode(),
        host.ask(b'{"id": ' + b'9' * 5000 + b'}', call='get_status')[1].decode(), host.ask(file='read', path='../map.start')[0]['error']]'''),
                         ['{"error": "not_available_in_scripts"}'] * 2 + ['{"error": "invalid_parameter"}'] * 2 + ['invalid_path'])
        self.assertEqual(s.asked, [])
        self.assertEqual(self.script(s, 'return 1'), 1)

    def test_no_script_without_the_isolation(self):
        """If any part of it fails, no script runs, and nothing else either."""
        s = self.plain()
        refused, real = sandbox.Unavailable('test'), sandbox.Lock.token

        def everything(lock, own, _):
            return real(lock, own, True)

        def kept(library, name):
            """A function of Windows that does nothing and says that it did."""
            return mock.patch.object(library, name, lambda *_: 1)
        broken = [('no copy of Python', mock.patch.object(sandbox, 'prepare', side_effect=refused)), ('no Python', mock.patch.object(sandbox.sys, 'base_prefix', str(s.folder))),
                  ('no container', mock.patch.object(sandbox, 'container', side_effect=refused)), ('no limits', kept(sandbox.kernel, 'SetInformationJobObject')),
                  ('not started', mock.patch.object(sandbox.Lock, 'launch', side_effect=refused)), ('all rights', mock.patch.object(sandbox.Lock, 'token', everything)),
                  ('several loaders', mock.patch.object(sandbox.Lock, 'one_loader', side_effect=refused)), ('not locked', mock.patch.object(sandbox.Lock, 'locked', side_effect=refused))]
        for part, change in broken:
            with self.subTest(part), change:
                self.assertEqual(use(s, 'run_script', code='write_file(path="ran", content="")\nreturn 1'), (True, dict(error='sandbox_unavailable')))
        self.assertFalse((s.folder / 'workspace/ran').exists())
        self.assertEqual(self.script(s, 'write_file(path="ran", content="")\nreturn 1'), 1, 'and with everything it does')
        self.assertFalse([p.name for p in s.folder.iterdir() if p.name.startswith('runtime.')])

    def test_the_borrowed_rights_have_to_go(self):
        """locked() sees it if Windows did not take the first token away."""
        s = self.plain()
        real, seen = sandbox.security.SetThreadToken, []

        def once(thread, token):
            seen.append(bool(token))
            return real(thread, token) if token else 1
        with mock.patch.object(sandbox.security, 'SetThreadToken', once):
            self.assertEqual(use(s, 'run_script', code='return 1'), (True, dict(error='sandbox_unavailable')))
        self.assertEqual(seen, [True, False])
        self.assertIn('kept the borrowed rights', self.log(s)[-1]['why'])

    def test_the_run_ends_meanwhile(self):
        s = self.plain()
        now = [None]
        s.server.mail.problem = lambda: now[0]
        self.script(s, 'return 1')
        threading.Timer(1.5, lambda: now.__setitem__(0, 'stop')).start()
        began = time.monotonic()
        self.fails(s, 'run_ended', 'import time\ntime.sleep(15)')
        self.assertLess(time.monotonic() - began, 5)

    def test_description(self):
        tool = scripting.TOOL
        for word in ('code', 'file', 'args', 'ToolError', '5 seconds', '256 MB', 'completed', 'sandbox_unavailable', *scripting.OUTSIDE, *scripting.WHY, *script_host.APPROVED):
            self.assertIn(word, tool['description'])
        self.assertIn('32 MB', workspace.TOOLS[1]['description'])
        self.assertEqual((scripting.CPU, scripting.MEMORY, workspace.QUOTA), (5, 256 << 20, 32 << 20))
        self.assertTrue(all(not t['inputSchema']['additionalProperties'] for t in [tool, *workspace.TOOLS]))
        self.assertLess(scripting.WHOLE + 45, 240, 'before Codex gives up, also when the last call takes as long as the runner lets it')


class ToolsInScriptsTest(Base):
    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory()
        cls.addClassCleanup(t.cleanup)
        cls.program = staticmethod(build(Path(t.name)))

    def open(self, *known):
        s = Lab(self.program, *known)
        self.addCleanup(s.room.cleanup)
        return s

    def test_the_same_records(self):
        """The bin of the design: inspect it, and return one row of a long inventory."""
        s, direct = self.open('Storage Bin'), self.open('Storage Bin')
        for t in s, direct:
            t.then('store=Copper Ore')
        whole = self.ok(direct, 'inspect_id', ids=[1])
        size = len(direct.text)
        self.assertEqual(self.script(s, 'return inspect_id(ids=args["ids"])', ids=[1]), whole)
        kg = next(r[whole['storage']['fields'].index('kg')] for r in whole['storage']['rows'] if 'Copper Ore' in r)
        self.assertEqual(self.script(s, '''
t = inspect_id({'ids': [args['id']]})['storage']
rows = [dict(zip(t['fields'], r)) for r in t['rows']]
return [{'type': r['type'], 'kg': r['kg']} for r in rows if r['type'] == 'Copper Ore']''', id=1), [dict(type='Copper Ore', kg=kg)])
        self.assertGreater(size, 40 * len(s.text), 'what the model does not have to read')
        inner, outer = self.log(s)[-2:]
        self.assertEqual((inner['tool'], inner.get('script'), outer['tool'], outer.get('script')), ('inspect_id', True, 'run_script', None), 'each inner call is in the log')
        self.assertEqual((outer['measured']['calls'], outer['measured']['observed']), (dict(inspect_id=1), len(inner['answer'].encode())))

    def test_configure_and_partial_failure(self):
        s = self.open('Storage Bin')
        got = self.fails(s, 'script_error', '''
configure(id=1, settings={'capacity_kg': 5000})
write_file(path='done.txt', content='capacity')
configure(id=1, settings={'capacity_kg': 20001})''')
        self.assertEqual(got.pop('message')[:35], 'configure: {"error": "out_of_range"')
        self.assertEqual(got, dict(error='script_error', type='ToolError', file=None, line=4, completed=dict(configure=1, write_file=1)))
        rows = self.ok(s, 'inspect_id', ids=[1])['configuration']
        self.assertEqual(rows['rows'][0][rows['fields'].index('capacity_kg')], 5000, 'what was done stays done')
        self.assertEqual(self.ok(s, 'read_file', path='done.txt'), dict(content='capacity'))
        self.assertEqual(self.script(s, '''
try:
    configure(id=1, settings={})
except ToolError as failed:
    return [failed.tool, failed.error['error']]'''), ['configure', 'empty_settings'])
        got = self.fails(s, 'cpu_limit', 'configure(id=1, settings={"sweep_only": True})\nwhile True:\n    pass')
        self.assertEqual(got['completed'], dict(configure=1))
        rows = self.ok(s, 'inspect_id', ids=[1])['configuration']
        self.assertIs(rows['rows'][0][rows['fields'].index('sweep_only')], True)
        self.assertIn('empty_targets', self.fails(s, 'script_error', 'inspect_id(ids=[])')['message'])

    def test_ids_views_and_alerts(self):
        s = self.open()
        s.colony.alert('info', 'Research complete')
        s.colony.alert('minor', 'Idle')
        # A failed read and one without alerts take nothing.
        self.assertEqual(self.script(s, '''
get_status(sections=['time'])
try:
    get_status(world=7)
except ToolError as failed:
    return failed.error'''), dict(error='World unavailable'))
        self.assertEqual(s.server.state()['told'], [])
        self.assertIsNone(self.script(s, 'get_status()'), 'the script throws it away')
        rows = json.dumps(self.ok(s, 'get_status', sections=['alerts']))
        self.assertNotIn('Research complete', rows, 'seen by the script is seen')
        self.assertIn('Idle', rows, 'the others come again')
        self.script(s, 'get_map(x=20, y=30, w=10, h=8)')
        self.assertEqual(self.ok(s, 'get_map')['viewport'], dict(x=20, y=30, w=10, h=8, anchor='center'))
        before = s.server.state()['last']
        first = self.script(s, 'return inspect_cell(cells=[[1, 40]], filters=["buildings"])["buildings"]["rows"][0][0]')
        self.assertEqual((first, self.ok(s, 'inspect_cell', cells=[[1, 40]], filters=['buildings'])['buildings']['rows'][0][0]), (before + 1, before + 1))

    def test_time_and_the_end_stay_outside(self):
        s, asked = self.open(), []
        s.server.mail.ask = lambda line: asked.append(line) or 'Success'
        for call in 'wait(seconds=30)', 'submit()', 'run_script(code="return 1")':
            got = self.fails(s, 'script_error', f'build_cot(x=1, y=2)\n{call}\nbuild_cot(x=3, y=4)')
            self.assertEqual((got['type'], got['completed'], 'not_available_in_scripts' in got['message'], got['line']), ('ToolError', dict(build_cot=1), True, 2))
        self.assertEqual(asked, ['build_cot|1|2'] * 3)
        self.assertEqual(self.script(s, 'return build_cot(x=1, y=2)'), 'Success')
        s.server.mail.ask = lambda line: 'Error'
        self.assertEqual(self.fails(s, 'script_error', 'build_cot(x=1, y=2)')['message'], 'build_cot: Error')
        self.assertEqual(self.fails(s, 'script_error', 'build_cot(x=1)')['message'], 'build_cot: Error')


class IsolationTest(unittest.TestCase):
    """What Windows itself refuses. The program here has the modules that a script has not, and may use window libraries, which ctypes needs."""

    def test_nothing_gets_out(self):
        class Lock(sandbox.Lock):
            mitigations = sandbox.Lock.mitigations & ~sandbox.NO_WIN32K
        listener = socket.socket()
        self.addCleanup(listener.close)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        listener.settimeout(.1)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            room = Path(t)
            (room / 'workspace').mkdir()
            for name in 'map.state', 'workspace/notes.txt':
                (room / name).write_text('secret')
            files = {'the session': room / 'map.state', 'the workspace': room / 'workspace/notes.txt', 'the server': HERE.parent / 'agent/server.py', 'the user': Path.home() / 'ntuser.ini',
                     'everybody': r'C:\Users\Public\desktop.ini'}
            given = dict(files={k: str(v) for k, v in files.items()}, port=listener.getsockname()[1], pid=os.getpid())
            program = sandbox.prepare(room / 'runtime', 'oni-bench-test', HERE / 'probe_host.py')
            with Lock('oni-bench-test', 256 << 20, 5) as lock:
                reader, writer = lock.start(program, '-S', '-B', '-X', 'utf8', program.with_name('host.pyc'))
                with reader, writer:
                    self.assertEqual(reader.readline().strip(), b'ready')
                    results = []
                    for locked in False, True:
                        if locked:
                            lock.locked()
                        writer.write(json.dumps(dict(given, library='wininet' if locked else 'winhttp')).encode() + b'\n')
                        writer.flush()
                        results.append(dict(json.loads(line) for line in iter(reader.readline, b'\n')))
                    lock.kill()
            borrowed, after = results
            self.assertEqual(borrowed['windows'], "'; for'", 'the probe works while Python loads')
            self.assertFalse(borrowed['registry'].startswith('refused') or borrowed['library'].startswith('refused'))
            self.assertEqual(set(after.pop('environment')), {'PYTHONHASHSEED', 'PYTHONHOME', 'SYSTEMROOT'})
            self.assertGreater(len(after), 25)
            for name, got in after.items():
                with self.subTest(name):
                    self.assertTrue(got.startswith('refused'), got)
            # The container alone, which holds from the first moment
            for name in ('read the session', 'write the session', 'list the session', 'read the workspace', 'write the workspace', 'read the server', 'read the user', 'network',
                         'network with an early socket', 'listening', 'program', 'parent', 'memory of the parent', 'pipe', 'device', 'memory'):
                with self.subTest('while Python loads', name=name):
                    self.assertTrue(borrowed[name].startswith('refused'), borrowed[name])
            self.assertEqual([p.name for p in room.rglob('*.new')], [])
        with self.assertRaises(TimeoutError):
            listener.accept()

    def test_it_ends_with_the_server(self):
        """The job closes with the last handle, so a server that is killed leaves nothing behind."""
        code = '''
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import sandbox, scripting
lock = sandbox.Lock('oni-bench-test', 256 << 20, 5)
program = sandbox.prepare(Path(sys.argv[2]) / 'runtime', 'oni-bench-test', scripting.HOST)
pipes = lock.start(program, '-S', '-B', program.with_name('host.pyc'))
pipes[0].read(8)
sandbox.kernel.GetProcessId.argtypes = [sandbox.HANDLE]
print(sandbox.kernel.GetProcessId(lock.process), flush=True)
sys.stdin.read()
'''
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            p = subprocess.Popen([sys.executable, '-B', '-c', code, str(HERE.parent / 'agent'), t], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            pid = int(p.stdout.readline())

            def alive():
                return str(pid) in subprocess.run(['tasklist', '/fi', f'PID eq {pid}', '/nh'], capture_output=True, text=True).stdout
            self.assertTrue(alive())
            p.kill()
            p.communicate()
            for _ in range(50):
                if not alive():
                    break
                time.sleep(.1)
            self.assertFalse(alive())


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_scripts_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server and isolation. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'script', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_map', 'write_file', 'run_script', 'get_status', 'run_script', 'wait', 'run_script', 'inspect_id', 'list_files', 'submit'])
        said = [c['result'][0] for c in done['toolCalls']]
        self.assertEqual(json.loads(said[2]), dict(tables=['debris'], applied=dict(sweep_only=True)))
        self.assertNotIn('Research complete', said[3], 'the script saw it')
        self.assertEqual({k: v for k, v in json.loads(said[4]).items() if k in ('type', 'line', 'completed')}, dict(type='ToolError', line=2, completed=dict(dig=1)))
        self.assertEqual(said[5], '269.9', 'only the direct wait took time')
        self.assertEqual(json.loads(said[6]), [['debris'], dict(n=2)], 'the files stay when time passes')
        self.assertEqual([r[0] for r in json.loads(said[8])['files']['rows']], ['notes/seen.py', 'scripts/look.py'])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertEqual([line.split('|')[2] for line in log.splitlines()],
                         ['get_map', 'get_map', 'get_status', 'get_reports', 'inspect_id', 'configure', 'get_status', 'dig_area', 'wait', 'inspect_id', 'submit'], 'each inner call is counted')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'advance 30 3 Standard', 'save'])
        # What the model received in the whole run has nothing of what only the script read.
        entries = [json.loads(line) for line in (self.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()]
        first = [e for e in entries if e.get('script')][:5]
        self.assertEqual([e['tool'] for e in first], ['get_map', 'get_status', 'get_reports', 'inspect_id', 'configure'])
        inside = sum(len(e['answer'].encode()) for e in first)
        self.assertEqual(next(e['measured'] for e in entries if e['tool'] == 'run_script')['observed'], inside)
        self.assertGreater(inside, 100 * len(said[2]))
        bodies = json.loads((self.folder / 'model.json').read_text())
        outputs = [i['output'] for i in bodies[-1]['input'] if i['type'] == 'function_call_output']
        self.assertEqual(outputs, said[:len(outputs)])
        self.assertNotIn('oxygen_generation', json.dumps(outputs))
        before = self.folder
        self.attend('trial', 'inspect', '--set', 'profile=map-v1')
        self.assertTrue((before / 'workspace/scripts/look.py').exists())
        self.assertNotEqual(self.folder, before)
        self.assertFalse((self.folder / 'workspace').exists(), 'a new run has none of it')


if __name__ == '__main__':
    unittest.main()
