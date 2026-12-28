"""Runs inside the process of sandbox.py, for one run_script call. scripting.py is the other side.

It loads the approved modules, reports that it is ready, and gets the script only after Windows took its rights away. From then on it can only talk to scripting.py
through two pipes: every game tool and every file of the workspace is a question there. So nothing in this file has to be safe. What it hides from a script, such as
the other modules, only makes for clear errors.
"""
import sys

sys.modules['_hashlib'] = None          # OpenSSL. The hashes that Python has built in are enough.

import ast                              # noqa: E402
import builtins                         # noqa: E402
import importlib.abc                    # noqa: E402
import importlib.machinery              # noqa: E402
import io                               # noqa: E402
import json                             # noqa: E402
import struct                           # noqa: E402

APPROVED = ('__future__ abc array base64 binascii bisect calendar cmath collections contextlib copy csv dataclasses datetime decimal difflib enum fractions functools graphlib '
            'hashlib heapq io itertools json math numbers operator pprint random re statistics string struct textwrap time types typing unicodedata zlib').split()
LATER = 'collections.abc encodings.utf_8 encodings.utf_8_sig encodings.ascii encodings.latin_1 encodings.cp1252 encodings.utf_16 _strptime linecache'.split()      # what these load only when used
QUIETLY = '_strptime codecs copyreg encodings linecache locale warnings'.split()        # Python itself imports these on behalf of a script


def load():
    for name in APPROVED + LATER:
        __import__(name)


class ToolError(Exception):
    """A call of a tool that failed. `error` is what the tool answered, for example {"error": "object_unavailable"}."""

    def __init__(self, tool, error):
        super().__init__(f'{tool}: {error if isinstance(error, str) else json.dumps(error, ensure_ascii=False)}')
        self.tool, self.error = tool, error


class Host:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.open_files, self.space = [], dict(builtins.__dict__)

    # ---- the pipes: two lengths, a JSON object and raw bytes
    def send(self, body=b'', /, **head):
        head = json.dumps(head).encode()
        self.writer.write(struct.pack('>II', len(head), len(body)) + head + body)
        self.writer.flush()

    def receive(self):
        head, body = struct.unpack('>II', self.reader.read(8))
        return json.loads(self.reader.read(head)), self.reader.read(body)

    def ask(self, body=b'', /, **head):
        self.send(body, **head)
        return self.receive()

    # ---- what a script sees
    def tool(self, name):
        def run(given=None, /, **more):
            head, body = self.ask(json.dumps(dict(given or {}, **more), allow_nan=False).encode(), call=name)
            body = body.decode()
            try:
                body = json.loads(body)
            except ValueError:
                pass                    # Success and Error are plain words
            if not head['ok']:
                raise ToolError(name, body)
            return body
        run.__name__ = run.__qualname__ = name
        return run

    def file(self, body=b'', /, **head):
        head, body = self.ask(body, **head)
        if not head['ok']:
            kind = dict(not_found=FileNotFoundError, invalid_path=ValueError, not_a_file=IsADirectoryError).get(head['error'], OSError)
            raise kind(f'{head["error"]}: {head["message"]}')
        return head, body

    def open(self, file, mode='r', buffering=-1, encoding=None, errors=None, newline=None, closefd=True, opener=None):
        """The built-in open for files of the workspace. A written file is stored when it is closed or flushed."""
        kinds = set(mode)
        if len(kinds) != len(mode) or kinds - set('rwaxbt+') or len(kinds & set('rwax')) != 1 or {'b', 't'} <= kinds:
            raise ValueError(f'invalid mode: {mode!r}')
        raw = Stored(self, str(file), kinds)
        if raw.writable():
            self.open_files.append(raw)
            newline = '\n' if newline is None else newline           # as it is given, not as Windows has it
        if 'b' in kinds:
            return raw
        text = io.TextIOWrapper(raw, encoding or 'utf-8', errors, newline, write_through=True)
        text.mode = mode
        return text

    def import_(self, name, scope=None, local=None, wanted=(), level=0):
        root = name.partition('.')[0]
        known = sys.modules.get(root)
        if not level and root not in APPROVED and not (known and root in QUIETLY):
            if not getattr(known, '__workspace__', False) and (known or root in sys.builtin_module_names or not self.finder.find_spec(root)):
                raise ModuleNotFoundError(f'{root} is neither an approved module nor a file of the workspace', name=root)
        return builtins.__import__(name, scope, local, wanted, level)

    # ---- one script
    def run(self):
        self.send(ready=True)
        head, body = self.receive()
        given = json.loads(body)
        self.finder = Finder(self)
        clean(self.finder)
        self.space.update({name: self.tool(name) for name in head['tools']}, open=self.open, print=quiet, __import__=self.import_, ToolError=ToolError)
        for name in 'input', 'breakpoint', 'exit', 'quit', 'help', 'copyright', 'credits', 'license':
            self.space.pop(name, None)
        io.open = self.open
        name = given['file'] or '<script>'
        try:
            code = given['code']
            if code is None:
                code = self.file(file='read', path=name)[1].decode('utf-8-sig')
            tree = ast.parse(code, name)
            # The body of a function, so that it can return. Line numbers stay those of the script.
            frame = ast.parse('def script(args): pass', name)
            frame.body[0].body = tree.body or frame.body[0].body
            scope = dict(__builtins__=self.space, __name__='__main__', __file__=given['file'])
            exec(compile(frame, name, 'exec', dont_inherit=True), scope)
            result = scope['script'](given['args'])
            for raw in list(self.open_files):
                raw.close()
            try:
                result = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
            except (TypeError, ValueError, RecursionError) as error:
                return self.send(str(error).encode('utf-8', 'replace')[:4000], failed='result_not_json')
            self.send(result, done=True)
        except MemoryError:
            self.open_files = result = None
            self.send(failed='memory_limit')
        except BaseException as error:
            self.report(error)

    def report(self, error):
        file = line = None
        if isinstance(error, SyntaxError):
            file, line = error.filename, error.lineno
            text = error.msg
        else:
            text, at = str(error), error.__traceback__
            while at:
                if at.tb_frame.f_globals.get('__builtins__') is self.space:
                    file, line = at.tb_frame.f_code.co_filename, at.tb_lineno
                at = at.tb_next
        self.send(text[:4000].encode('utf-8', 'replace'), failed='script_error', type=type(error).__name__[:100], file=file, line=line)


class Stored(io.BytesIO):
    """An open file. It holds the whole content, and the other side has the real one."""

    def __init__(self, host, path, kinds):
        self.dirty, self.name, self.host, self.kinds = False, path, host, kinds
        old = b''
        if 'w' not in kinds:
            head, old = host.ask(file='read', path=path)
            if head['ok'] and 'x' in kinds:
                raise FileExistsError(path)
            if not head['ok'] and not (head['error'] == 'not_found' and kinds & {'a', 'x'}):
                old = host.file(file='read', path=path)[1]
        super().__init__(old)
        if 'a' in kinds:
            self.seek(0, 2)
        if kinds & {'w', 'x'}:
            self.dirty = True
            self.flush()

    def readable(self):
        return 'r' in self.kinds or '+' in self.kinds

    def writable(self):
        return bool(self.kinds & set('wax+'))

    def read(self, *n):
        if not self.readable():
            raise io.UnsupportedOperation('not readable')
        return super().read(*n)

    def write(self, data):
        if not self.writable():
            raise io.UnsupportedOperation('not writable')
        if 'a' in self.kinds:
            self.seek(0, 2)
        self.dirty = True
        return super().write(data)

    def truncate(self, size=None):
        if not self.writable():
            raise io.UnsupportedOperation('not writable')
        self.dirty = True
        return super().truncate(size)

    def flush(self):
        if self.dirty:
            self.dirty = False          # also after a refusal: the script gets it once
            self.host.file(self.getvalue(), file='write', path=self.name)

    def close(self):
        if not self.closed:
            try:
                self.flush()
            finally:
                super().close()
                if self in self.host.open_files:
                    self.host.open_files.remove(self)


class Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Modules and packages that the agent wrote. A folder is a package, with or without __init__.py."""

    def __init__(self, host):
        self.host = host

    def find_spec(self, name, path=None, target=None):
        place = name.replace('.', '/')
        for file, package in (place + '/__init__.py', True), (place + '.py', False), (place, True):
            head, _ = self.host.ask(file='kind', path=file)
            if head['ok'] and head['kind'] == ('folder' if file == place else 'file'):
                return importlib.machinery.ModuleSpec(name, self, origin=None if file == place else file, is_package=package)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.__workspace__, file = True, module.__spec__.origin
        module.__dict__['__builtins__'] = self.host.space
        if file:
            exec(compile(self.host.file(file='read', path=file)[1].decode('utf-8-sig'), file, 'exec', dont_inherit=True), module.__dict__)


def quiet(*values, sep=' ', end='\n', file=None, flush=False):
    """print. Without a file the text goes nowhere: only what a script returns is seen."""
    if file is not None:
        file.write((' ' if sep is None else sep).join(map(str, values)) + ('\n' if end is None else end))


def clean(finder):
    """Paths of this computer, and functions that only lead to errors here. Windows refuses their use anyway, apart from the names of its pipes."""
    sys.meta_path[:] = [importlib.machinery.BuiltinImporter, importlib.machinery.FrozenImporter, finder]
    sys.path[:], sys.argv[:] = [], ['']
    sys.path_importer_cache.clear()
    sys.path_hooks.clear()
    for name in 'executable', '_base_executable', 'prefix', 'base_prefix', 'exec_prefix', 'base_exec_prefix', '_home', '_stdlib_dir':
        if hasattr(sys, name):
            setattr(sys, name, '')
    sys.orig_argv = []
    for module in filter(None, list(sys.modules.values())):
        space = getattr(module, '__dict__', {})
        for name in '__file__', '__cached__', '__loader__', '__spec__':
            if name in space:
                space[name] = None
        if '__path__' in space:
            space['__path__'] = []
        for name in 'listdir', 'scandir', 'walk', 'environ', 'environb':
            if module.__name__ in ('nt', 'os') and name in space:
                del space[name]
    sys.stdin = sys.stdout = sys.stderr = sys.__stdin__ = sys.__stdout__ = sys.__stderr__ = None


if __name__ == '__main__':
    load()
    if sys.argv[1:] == ['modules']:
        own = {m: getattr(sys.modules[m], '__file__', None) for m in sys.modules if m != '__main__'}
        print('\n'.join(sorted({f for f in own.values() if f})))
    else:
        Host(open(0, 'rb', closefd=False), open(1, 'wb', closefd=False)).run()        # their own, because clean() closes the usual ones
