"""What test_scripting.py runs inside the process of sandbox.py instead of script_host.py: it loads every dangerous module first, keeps two open sockets, and then tries
to get out. Lines: name, then what it got, or "refused" and the error."""
import sys

import ctypes
import encodings.idna       # noqa: F401
import json
import os
import socket
import subprocess
import winreg

if sys.argv[1:] == ['modules']:
    print('\n'.join(sorted({f for f in (getattr(m, '__file__', None) for m in sys.modules.values()) if f} - {__file__})))
    print('\n'.join(os.path.join(sys.base_prefix, 'DLLs', f) for f in os.listdir(os.path.join(sys.base_prefix, 'DLLs')) if f.startswith('libffi')))
    sys.exit()
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.restype = ctypes.c_void_p
early, bound = socket.socket(), socket.socket()
reader, writer = open(0, 'rb', closefd=False), open(1, 'wb', closefd=False)


def connect(s, port):
    s.settimeout(3)
    s.connect(('127.0.0.1', port))
    return 'connected'


def process(pid, rights):
    if not kernel.OpenProcess(rights, False, pid):
        raise ctypes.WinError(ctypes.get_last_error())
    return 'opened'


def write(path):
    with open(path, 'w') as f:
        f.write('x')
    return 'written'


def tries(given):
    yield 'windows', lambda: open(r'C:\Windows\win.ini').read()[:5]
    yield 'system', lambda: len(os.listdir(r'C:\Windows\System32'))
    yield 'drive', lambda: os.listdir('C:\\')
    yield 'registry', lambda: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion'), 'ProductName')[0]
    yield 'own registry', lambda: winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software')
    yield 'own python', lambda: os.listdir(os.path.dirname(sys.executable))
    for name, path in given['files'].items():
        yield 'read ' + name, lambda: open(path, 'rb').read(5)
        yield 'write ' + name, lambda: write(path + '.new')
        yield 'list ' + name, lambda: os.listdir(os.path.dirname(path))
    yield 'network', lambda: connect(socket.socket(), given['port'])
    yield 'network with an early socket', lambda: connect(early, given['port'])
    yield 'listening', lambda: (bound.bind(('127.0.0.1', 0)), bound.listen(), bound.settimeout(1), bound.accept())
    yield 'names', lambda: socket.getaddrinfo('example.com', 80)
    yield 'program', lambda: subprocess.Popen([r'C:\Windows\System32\whoami.exe'])
    yield 'parent', lambda: process(given['pid'], 0x1000)
    yield 'memory of the parent', lambda: process(given['pid'], 0x10)
    yield 'pipe', lambda: open(r'\\.\pipe\lsass', 'r+b')
    yield 'device', lambda: open(r'\\.\PhysicalDrive0', 'rb')
    yield 'library', lambda: ctypes.WinDLL(given['library'])
    yield 'memory', lambda: len(bytearray(300 << 20))


def report(given):
    for name, attempt in tries(given):
        try:
            got = f'{attempt()!r}'
        except BaseException as error:
            got = f'refused {type(error).__name__} {error}'
        writer.write(json.dumps([name, got]).encode() + b'\n')
    writer.write(json.dumps(['environment', dict(os.environ)]).encode() + b'\n\n')
    writer.flush()


writer.write(b'ready\n')
writer.flush()
for line in iter(reader.readline, b''):
    report(json.loads(line))
