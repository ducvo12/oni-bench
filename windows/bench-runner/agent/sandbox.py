"""Starts one Python process that Windows itself holds back, for run_script. Nothing here depends on what the Python code inside does.

- Its token is that of an app container without any capability, so Windows lets it reach no network, not even this computer. The token also has no user, no group and
  no privilege left, only the restricting null SID, so Windows refuses it every file, registry key, process and service that it asks for.
- It needs more than that to start. Its only thread borrows a read-only version of the user's token while it loads Python and the modules, and that one still belongs
  to the container, which reads only what Windows opens to all containers and the folder of prepare(). locked() takes it away from the outside, before the process gets any code.
- Its job allows one process, a fixed amount of memory and a fixed CPU time. It ends with the server, and everything in it.
- It inherits two pipes to this process and the null device, and an environment without anything of the user.

One thing Windows does not refuse is a list of the names of open pipes. script_host.py removes the functions for it, but opening one is refused in any case.
What was set is read back. If a step fails, Unavailable is raised and no code has run. Nothing is installed, and no account, profile or registry key is made.
"""
import ctypes
from ctypes import POINTER, byref, c_size_t, c_uint64, c_void_p, sizeof
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPWSTR, WORD
import importlib.util
import marshal
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

NO_PRIVILEGES, NOBODY, LOW = 1, 'S-1-0-0', 'S-1-16-4096'
SUSPENDED, DETACHED, UNICODE, EXTENDED = 4, 8, 0x400, 0x80000
HANDLES, MITIGATIONS, JOBS, CHILDREN = 0x20002, 0x20007, 0x2000D, 0x2000E
NO_WIN32K, NO_EXTENSIONS, NO_FONTS, NO_REMOTE_IMAGES, NO_LOW_IMAGES = 1 << 28, 1 << 32, 1 << 48, 1 << 52, 1 << 56
JOB_TIME, JOB_COUNT, JOB_MEMORY, JOB_ENDS, JOB_DIES = 0x2, 0x8, 0x100, 0x400, 0x2000       # one process's user time, processes, memory, no error box, kill on close


class Unavailable(Exception):
    """The isolation could not be set up. The reason is for the operator."""


class Startup(ctypes.Structure):
    _fields_ = [('cb', DWORD), ('reserved', LPWSTR), ('desktop', LPWSTR), ('title', LPWSTR), *((n, DWORD) for n in ('x', 'y', 'w', 'h', 'cw', 'ch', 'fill', 'flags')),
                ('show', WORD), ('cb2', WORD), ('reserved2', c_void_p), ('stdin', HANDLE), ('stdout', HANDLE), ('stderr', HANDLE), ('attributes', c_void_p)]


class Started(ctypes.Structure):
    _fields_ = [('process', HANDLE), ('thread', HANDLE), ('pid', DWORD), ('tid', DWORD)]


class Sid(ctypes.Structure):
    _fields_ = [('sid', c_void_p), ('attributes', DWORD)]


class Limits(ctypes.Structure):
    _fields_ = [('process_time', c_uint64), ('job_time', c_uint64), ('flags', DWORD), ('least', c_size_t), ('most', c_size_t), ('processes', DWORD), ('affinity', c_size_t),
                ('priority', DWORD), ('scheduling', DWORD), ('io', c_uint64 * 6), ('process_memory', c_size_t), ('job_memory', c_size_t), ('peak_process', c_size_t), ('peak_job', c_size_t)]


class Used(ctypes.Structure):
    _fields_ = [('user', c_uint64), ('kernel', c_uint64), ('period_user', c_uint64), ('period_kernel', c_uint64), ('faults', DWORD), ('total', DWORD), ('active', DWORD), ('ended', DWORD)]


kernel = ctypes.WinDLL('kernel32', use_last_error=True)
security = ctypes.WinDLL('advapi32', use_last_error=True)
profile, native = ctypes.WinDLL('userenv'), ctypes.WinDLL('ntdll')
for library, name, result, *given in [
        (kernel, 'CloseHandle', BOOL, HANDLE), (kernel, 'GetCurrentProcess', HANDLE), (kernel, 'LocalFree', c_void_p, c_void_p),
        (kernel, 'ReadProcessMemory', BOOL, HANDLE, c_void_p, c_void_p, c_size_t, c_void_p), (kernel, 'WriteProcessMemory', BOOL, HANDLE, c_void_p, c_void_p, c_size_t, c_void_p),
        (profile, 'DeriveAppContainerSidFromAppContainerName', ctypes.c_long, LPCWSTR, POINTER(c_void_p)), (security, 'FreeSid', c_void_p, c_void_p),
        (native, 'NtCreateLowBoxToken', ctypes.c_long, POINTER(HANDLE), HANDLE, DWORD, c_void_p, c_void_p, DWORD, c_void_p, DWORD, c_void_p),
        (native, 'NtQueryInformationProcess', ctypes.c_long, HANDLE, ctypes.c_int, c_void_p, DWORD, c_void_p),
        (kernel, 'CreateJobObjectW', HANDLE, c_void_p, LPCWSTR), (kernel, 'SetInformationJobObject', BOOL, HANDLE, ctypes.c_int, c_void_p, DWORD),
        (kernel, 'QueryInformationJobObject', BOOL, HANDLE, ctypes.c_int, c_void_p, DWORD, c_void_p), (kernel, 'IsProcessInJob', BOOL, HANDLE, HANDLE, POINTER(BOOL)),
        (kernel, 'TerminateJobObject', BOOL, HANDLE, DWORD), (kernel, 'ResumeThread', DWORD, HANDLE), (kernel, 'WaitForSingleObject', DWORD, HANDLE, DWORD),
        (kernel, 'GetExitCodeProcess', BOOL, HANDLE, POINTER(DWORD)), (kernel, 'InitializeProcThreadAttributeList', BOOL, c_void_p, DWORD, DWORD, POINTER(c_size_t)),
        (kernel, 'UpdateProcThreadAttribute', BOOL, c_void_p, DWORD, c_size_t, c_void_p, c_size_t, c_void_p, c_void_p), (kernel, 'DeleteProcThreadAttributeList', None, c_void_p),
        (security, 'OpenProcessToken', BOOL, HANDLE, DWORD, POINTER(HANDLE)), (security, 'OpenThreadToken', BOOL, HANDLE, DWORD, BOOL, POINTER(HANDLE)),
        (security, 'GetTokenInformation', BOOL, HANDLE, ctypes.c_int, c_void_p, DWORD, POINTER(DWORD)), (security, 'SetTokenInformation', BOOL, HANDLE, ctypes.c_int, c_void_p, DWORD),
        (security, 'CreateRestrictedToken', BOOL, HANDLE, DWORD, DWORD, c_void_p, DWORD, c_void_p, DWORD, c_void_p, POINTER(HANDLE)),
        (security, 'DuplicateTokenEx', BOOL, HANDLE, DWORD, c_void_p, ctypes.c_int, ctypes.c_int, POINTER(HANDLE)), (security, 'SetThreadToken', BOOL, POINTER(HANDLE), HANDLE),
        (security, 'ConvertStringSidToSidW', BOOL, LPCWSTR, POINTER(c_void_p)), (security, 'ConvertSidToStringSidW', BOOL, c_void_p, POINTER(LPWSTR)), (security, 'GetLengthSid', DWORD, c_void_p),
        (security, 'CreateProcessAsUserW', BOOL, HANDLE, LPCWSTR, LPWSTR, c_void_p, c_void_p, BOOL, DWORD, c_void_p, LPCWSTR, c_void_p, POINTER(Started))]:
    function = getattr(library, name)
    function.restype, function.argtypes = result, given


def need(ok, what):
    if not ok:
        raise Unavailable(f'{what}: Windows error {ctypes.get_last_error()}')
    return ok


def sid(text):
    out = c_void_p()
    need(security.ConvertStringSidToSidW(text, byref(out)), 'a security ID')
    return out


def text_of(which):
    out = LPWSTR()
    need(security.ConvertSidToStringSidW(which, byref(out)), 'a security ID')
    return out.value


def token_facts(token, kind):
    """[(security ID, attributes)] of a token: 1 its user, 2 its groups, 11 its restricting IDs. The buffer has to stay alive with them."""
    size = DWORD()
    security.GetTokenInformation(token, kind, None, 0, byref(size))
    room = ctypes.create_string_buffer(size.value or 1)
    need(size.value and security.GetTokenInformation(token, kind, room, size, byref(size)), 'the token')
    if kind == 1:
        return room, [Sid.from_buffer(room)]
    n = DWORD.from_buffer(room).value
    return room, list((Sid * n).from_buffer(room, Sid.sid.offset + sizeof(c_void_p))) if n else []


def container(name):
    """The security ID of an app container of this name. It is only computed. The caller frees it."""
    out = c_void_p()
    if profile.DeriveAppContainerSidFromAppContainerName(name, byref(out)):
        raise Unavailable('no container')
    return out


class Lock:
    """One process. Use it with `with`: at the end everything in it is gone, whatever happened."""

    mitigations = NO_WIN32K | NO_EXTENSIONS | NO_FONTS | NO_REMOTE_IMAGES | NO_LOW_IMAGES

    def __init__(self, name, memory, cpu_seconds):
        self.name, self.memory, self.cpu = name, memory, cpu_seconds
        self.handles, self.ours, self.job, self.base = [], [], None, 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.kill()
        for h in self.handles:
            kernel.CloseHandle(h)
        self.handles = []

    def keep(self, handle):
        self.handles.append(handle)
        return handle

    # ---- before anything runs
    def token(self, own, everything):
        """In the container. everything: with the user's rights, but no privilege. Otherwise with no rights at all."""
        room, user = token_facts(own, 1)
        other, groups = token_facts(own, 2)
        named = [Sid(s.sid, 0) for s in user + groups if not s.attributes & 0x20]           # 0x20: the integrity level, which is set below
        null, low, package, out, boxed = sid(NOBODY), sid(LOW), container(self.name), HANDLE(), HANDLE()
        try:
            off = [] if everything else named
            only = named if everything else [Sid(null, 0)]
            need(security.CreateRestrictedToken(own, NO_PRIVILEGES, len(off), (Sid * len(off))(*off), 0, None, len(only), (Sid * len(only))(*only), byref(out)), 'CreateRestrictedToken')
            self.keep(out)
            need(security.SetTokenInformation(out, 25, byref(Sid(low, 0x20)), sizeof(Sid) + security.GetLengthSid(low)), 'the integrity level')
            if native.NtCreateLowBoxToken(byref(boxed), out, 0xF01FF, None, package, 0, None, 0, None):
                raise Unavailable('NtCreateLowBoxToken')
            return self.keep(boxed)
        finally:
            kernel.LocalFree(null)
            kernel.LocalFree(low)
            security.FreeSid(package)

    def limit(self, user_seconds):
        """Limits of the job, set and read back."""
        want = Limits(process_time=int(user_seconds * 1e7), flags=JOB_TIME | JOB_COUNT | JOB_MEMORY | JOB_ENDS | JOB_DIES, processes=1, process_memory=self.memory)
        need(kernel.SetInformationJobObject(self.job, 9, byref(want), sizeof(want)), 'the job limits')
        got = self.limits()
        if any(getattr(got, k) != getattr(want, k) for k in ('process_time', 'flags', 'processes', 'process_memory')):
            raise Unavailable('the job has other limits')

    def limits(self):
        got = Limits()
        need(kernel.QueryInformationJobObject(self.job, 9, byref(got), sizeof(got), None), 'the job limits')
        return got

    def start(self, program, *arguments):
        """The two ends of the pipes, as binary files: what the process writes and what it reads."""
        own = HANDLE()
        need(security.OpenProcessToken(kernel.GetCurrentProcess(), 0x8B, byref(own)), 'OpenProcessToken')        # assign primary, duplicate, query, adjust default
        self.keep(own)
        locked, rights, borrowed = self.token(own, False), self.token(own, True), HANDLE()
        need(security.DuplicateTokenEx(rights, 0xF01FF, None, 2, 2, byref(borrowed)), 'DuplicateTokenEx')
        self.keep(borrowed)
        self.job = self.keep(HANDLE(need(kernel.CreateJobObjectW(None, None), 'CreateJobObject')))
        need(kernel.SetInformationJobObject(self.job, 4, byref(DWORD(0xFF)), 4), 'the user interface limits')
        self.limit(60)                                              # for loading. locked() sets the real one
        inner_in, outer_in = os.pipe()
        outer_out, inner_out = os.pipe()
        null = os.open(os.devnull, os.O_WRONLY)
        try:
            ends = [msvcrt.get_osfhandle(f) for f in (inner_in, inner_out, null)]
            for h in ends:
                os.set_handle_inheritable(h, True)
            self.launch(program, arguments, locked, borrowed, ends)
        except BaseException:
            os.close(outer_in)
            os.close(outer_out)
            raise
        finally:
            for f in inner_in, inner_out, null:
                os.close(f)
        return os.fdopen(outer_out, 'rb'), os.fdopen(outer_in, 'wb')

    def launch(self, program, arguments, locked, borrowed, ends):
        values = {HANDLES: (HANDLE * 3)(*ends), JOBS: (HANDLE * 1)(self.job), CHILDREN: DWORD(1),
                  MITIGATIONS: c_uint64(self.mitigations)}
        size = c_size_t()
        kernel.InitializeProcThreadAttributeList(None, len(values), 0, byref(size))
        room = ctypes.create_string_buffer(size.value)
        need(kernel.InitializeProcThreadAttributeList(room, len(values), 0, byref(size)), 'the start attributes')
        try:
            for key, value in values.items():
                need(kernel.UpdateProcThreadAttribute(room, 0, key, byref(value), sizeof(value), None, None), f'start attribute {key:x}')
            how, new = Startup(cb=sizeof(Startup), flags=0x100, stdin=ends[0], stdout=ends[1], stderr=ends[2], attributes=ctypes.addressof(room)), Started()
            root = os.environ.get('SystemRoot', r'C:\Windows')
            line = ctypes.create_unicode_buffer(' '.join(f'"{a}"' for a in (program, *arguments)))
            need(security.CreateProcessAsUserW(locked, str(program), line, None, None, True, SUSPENDED | DETACHED | UNICODE | EXTENDED,
                                               ctypes.create_unicode_buffer(f'PYTHONHASHSEED=0\0PYTHONHOME={Path(program).parent}\0SystemRoot={root}\0'), root, byref(how), byref(new)), 'CreateProcessAsUser')
        finally:
            kernel.DeleteProcThreadAttributeList(room)
        self.process, self.thread = self.keep(HANDLE(new.process)), self.keep(HANDLE(new.thread))
        inside = BOOL()
        need(kernel.IsProcessInJob(self.process, self.job, byref(inside)) and inside.value, 'the job of the new process')
        need(security.SetThreadToken(byref(self.thread), borrowed), 'SetThreadToken')
        self.one_loader()
        need(kernel.ResumeThread(self.thread) == 1, 'ResumeThread')

    def one_loader(self):
        """Windows loads the libraries of a program with several threads. The others would not have the borrowed token. So this sets LoaderThreads in the process
        parameters to 1, at its place in 64-bit Windows 10 and 11. If that were wrong the process could not start, and would have no more rights than now."""
        facts, at, threads = (c_void_p * 6)(), c_void_p(), DWORD()
        if sizeof(c_void_p) != 8 or native.NtQueryInformationProcess(self.process, 0, byref(facts), sizeof(facts), None):
            raise Unavailable('the process parameters')
        need(kernel.ReadProcessMemory(self.process, facts[1] + 0x20, byref(at), 8, None) and kernel.ReadProcessMemory(self.process, at.value + 0x40C, byref(threads), 4, None), 'the process parameters')
        if threads.value > 64:
            raise Unavailable('the process parameters are not as expected')
        need(kernel.WriteProcessMemory(self.process, at.value + 0x40C, byref(DWORD(1)), 4, None), 'the process parameters')

    # ---- when it has loaded, before it gets any code
    def locked(self):
        need(security.SetThreadToken(byref(self.thread), None), 'SetThreadToken')
        token = HANDLE()
        if security.OpenThreadToken(self.thread, 8, True, byref(token)):
            kernel.CloseHandle(token)
            raise Unavailable('the process kept the borrowed rights')
        need(ctypes.get_last_error() == 1008, 'the thread token')           # there is none
        need(security.OpenProcessToken(self.process, 8, byref(token)), 'the token of the process')
        try:
            user, groups, only = (token_facts(token, k) for k in (1, 2, 11))
            boxed, size = DWORD(), DWORD()
            need(security.GetTokenInformation(token, 29, byref(boxed), 4, byref(size)), 'the container')
            if not boxed.value or token_facts(token, 30)[1]:
                raise Unavailable('the process is not in an empty container')
            if not all(s.attributes & 0x10 for s in user[1] + [g for g in groups[1] if not g.attributes & 0x20]) or [text_of(s.sid) for s in only[1]] != [NOBODY]:
                raise Unavailable('the process has rights left')
        finally:
            kernel.CloseHandle(token)
        used = self.used()
        self.base = used.user + used.kernel
        self.limit(used.user / 1e7 + self.cpu)          # Windows ends the process at this user time by itself. spent() has the kernel time too

    # ---- while it runs
    def used(self):
        got = Used()
        need(kernel.QueryInformationJobObject(self.job, 1, byref(got), sizeof(got), None), 'the job usage')
        return got

    def spent(self):
        """CPU seconds since it was locked."""
        got = self.used()
        return (got.user + got.kernel - self.base) / 1e7

    def peak(self):
        """The most memory it had, in bytes."""
        return self.limits().peak_process

    def ended(self):
        """The exit code, or None while it runs."""
        if kernel.WaitForSingleObject(self.process, 0):
            return None
        code = DWORD()
        need(kernel.GetExitCodeProcess(self.process, byref(code)), 'the exit code')
        return code.value

    def kill(self):
        if self.job:
            kernel.TerminateJobObject(self.job, 1)


def prepare(folder, name, host):
    """Makes a copy of the needed parts of this Python that a container of this name can read too, and returns its python.exe. Beside it is host.pyc.

    host: the script for the process. It prints the files of all modules that it needs when it gets the word modules. The rest of the library is left out. Modules are stored compiled, without
    the path of this computer in them."""
    ready, new = folder / 'python.exe', folder.with_name(f'{folder.name}.{os.getpid()}')
    if ready.is_file():
        return ready
    base = Path(sys.base_prefix)            # the real program, not the starter of a virtual environment
    got = subprocess.run([str(base / 'python.exe'), '-I', '-S', '-B', str(host), 'modules'], capture_output=True, encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL)
    files = sorted({Path(f) for f in got.stdout.splitlines()})
    if got.returncode or not files:
        raise Unavailable(f'the modules are unknown: {got.stderr[-300:]}')
    package = container(name)
    try:
        who = text_of(package)
    finally:
        security.FreeSid(package)
    try:
        (new / 'Lib').mkdir(parents=True)
        root = Path(os.environ.get('SystemRoot', r'C:\Windows'))
        given = subprocess.run([str(root / 'System32/icacls.exe'), str(new), '/grant', f'*{who}:(OI)(CI)(RX)'], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        if given.returncode:
            raise Unavailable('the folder could not be opened to the container')
        def store(file, called, to):
            to.parent.mkdir(exist_ok=True, parents=True)
            to.write_bytes(importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(compile(file.read_bytes(), called, 'exec', dont_inherit=True)))
        store(Path(host), 'python/host.py', new / 'host.pyc')
        for file in [base / 'python.exe', *base.glob('python3*.dll'), *base.glob('vcruntime*.dll'), *files]:
            if file.suffix != '.py':
                shutil.copyfile(file, new / file.name if file.parent == base else new / 'Lib' / file.name)
                continue
            part = file.relative_to(base / 'Lib')
            store(file, f'python/{part.as_posix()}', (new / 'Lib' / part).with_suffix('.pyc'))
        for wait in [.1] * 30 + [0]:        # Windows can refuse this while a virus scanner still reads the new files.
            try:
                os.rename(new, folder)
                return ready
            except OSError:
                if ready.is_file():         # another server of this run was faster
                    return ready
                time.sleep(wait)
        raise Unavailable('the copy of Python could not be put in place')
    finally:
        shutil.rmtree(new, ignore_errors=True)
