"""run_script: one Python script of the agent, held by sandbox.py. The contract is research/mcp-design.md.

    python -B scripting.py check        runs a small script without a game, to see whether this computer can isolate one

This side is the only thing that a script can talk to. It takes one question at a time from the process, treats it as untrusted, and passes a call of a tool on to the
server as if the agent had made it: the same checks, the same log, the same saved state. The calls that a script has made count, whatever happens to it later.
A script that runs too long is ended from here or by Windows, and with it everything that it started.
"""
import json
from pathlib import Path
import queue
import re
import struct
import sys
import tempfile
import threading
import time

import sandbox
import script_host
from configuration import Refusal
import workspace
from workspace import ANSWER, PATHS, QUOTA, wrong

CPU, MEMORY = 5, 256 << 20          # seconds and bytes for one script
IDLE, WHOLE = 20, 150               # real seconds: without a call and without an end, and in all. Codex waits at least 240 for an answer
HEAD, ARGUMENTS = 1 << 16, 4 << 20  # bytes of the parts of a question. The MCP server has the same limit for a line
OUTSIDE = ('advance', 'submit', 'run_script', 'batch')       # time, the end of the run and what makes calls itself are not for scripts
CHANGING = ('dig', 'build', 'cancel', 'deconstruct', 'set_priority', 'harvest', 'sweep', 'mop', 'move_to', 'build_cot', 'configure', 'set_research', 'learn_skill', 'set_chore_priority', 'set_schedule', 'choose_printable', 'write_file', 'edit_file', 'delete_file')
HOST = Path(__file__).with_name('script_host.py')
WHY = dict(
    script_error='The script failed.', result_not_json='The script returned something that is not JSON.', result_too_large=f'The result has more than {ANSWER} characters. Return less.',
    cpu_limit=f'The script used more than {CPU} seconds of CPU time.', memory_limit=f'The script needed more than {MEMORY >> 20} MB of memory.',
    time_limit=f'The script did nothing for {IDLE} seconds, or took more than {WHOLE} seconds in all.', script_crashed='The script ended without a result.')

TOOL = dict(name='run_script', description='\n\n'.join([
    'Runs a Python script of yours and returns only its result. A script can call the other tools many times, compute, decide and act, and none of that costs you tokens. The game stays paused. '
    'Give either `code` or `file`, a script in your workspace, and optionally `args`, an object that the script sees as `args`. For example, {"code":"return args[\'n\'] + 1","args":{"n":2}} returns 3, and '
    '{"file":"scripts/inventory.py","args":{"building_id":42}} runs a saved script.',
    'The script ends with `return` and any value that JSON can hold. Without it the result is null. What it prints is lost.',
    'The tools are functions with the same names and parameters, for example `bin = inspect_id(ids=[42])`. They return the decoded answer. A call that fails raises `ToolError`, whose `error` is '
    'the answer of the tool. The calls follow the same rules as yours and have the same effects: IDs are given, the view moves, and informational alerts that a script receives count as seen, even if the script does '
    f'not return them. Not available in scripts: {", ".join(OUTSIDE)}.',
    f'`open` reads and writes files of your workspace, and `import` finds your own modules there, which can use the tools too. {PATHS} The approved modules of Python are '
    f'{", ".join(script_host.APPROVED)}. There is no other access to files, no network and no other program. Nothing goes on after the script ends.',
    f'A script has {CPU} seconds of CPU time, {MEMORY >> 20} MB of memory and {WHOLE} seconds in all, and a result can have {ANSWER} characters.',
    'If a script fails, what it did until then stays done. The answer has `error`, a short `message`, for an exception its `type`, `file` and `line`, and in `completed` how many calls that change '
    'something had succeeded. Errors: ' + ', '.join(f'`{w}`' for w in WHY) + ', `sandbox_unavailable` if this computer cannot isolate a script, so that nothing has run, `run_ended`, `invalid_parameter`, and those of `read_file` for `file`.']),
    inputSchema=dict(type='object', additionalProperties=False, properties=dict(
        code=dict(type='string', description='The script itself.'), file=dict(type='string', description='A script in the workspace, instead of code.'),
        args=dict(type='object', description='What the script sees as args. Default: {}.'))))


class Broken(Exception):
    """The process said something that script_host.py never says."""


def settle(given):
    if not isinstance(given, dict):
        raise wrong('invalid_parameter', 'The arguments must be an object.')
    unknown = sorted(set(given) - {'code', 'file', 'args'})
    if unknown:
        raise wrong('invalid_parameter', f'Unknown parameter {unknown[0][:60]!r}.')
    if ('code' in given) == ('file' in given):
        raise wrong('invalid_parameter', 'Give either code or file.')
    for key in 'code', 'file':
        if type(given.get(key, '')) is not str:
            raise wrong('invalid_parameter', f'{key} must be a string.')
    if type(given.get('args', {})) is not dict:
        raise wrong('invalid_parameter', 'args must be an object.')
    return dict(code=given.get('code'), file=given.get('file'), args=given.get('args', {}))


def idle(name, answer):
    """Does the answer of a tool that changes something say that nothing changed? A dig can also mark plants or give a new priority, and a harvest that is switched off can cancel an uproot, which their numbers leave out. A sweep or a mop can give a new priority to what was marked."""
    if name == 'dig':
        return not any(n for k, n in json.loads(answer).items() if k not in ('unrevealed', 'insufficient_skill'))
    if name == 'harvest':
        body = json.loads(answer)
        return not body['changed'] and (body['harvest_when_ready'] or not body['unchanged'])
    if name in ('sweep', 'mop'):
        body = json.loads(answer)
        return not body['marked'] and not body['already_marked']
    # a technology that is completed already, a place that the game refuses, no new order or connection, nothing to cancel, or no other priority, level or schedule, or nobody who takes the target
    return answer.startswith((b'{"accepted":false', b'{"marked":0,', b'{"placed":0,"joined_existing":0,', b'{"cancelled":0,', b'{"changed":0,', b'{"accepted":0,'))


def decoded(data):
    """JSON from a script. No numbers whose length would keep this side busy, and nothing that is not JSON."""
    def whole(text):
        if len(text) > 400:
            raise ValueError('a number is too long')
        return int(text)

    def refuse(name):
        raise ValueError(f'{name} is not JSON')
    return json.loads(data.decode(), parse_int=whole, parse_constant=refuse)


def short(text):
    """A message for the model. A long piece of data in it, as Python quotes it, is left out."""
    text = re.sub(r"""'([^'\n]{41,})'|"([^"\n]{41,})\"""", '\'…\'', ' '.join(text.split()))
    return text if len(text) <= 300 else text[:299] + '…'


class Pipes:
    """The two pipes, each with a thread, because a stopped or hostile process must not stop this one."""

    def __init__(self, reader, writer):
        self.reader, self.writer, self.turns, self.told, self.asked = reader, writer, queue.Queue(), queue.Queue(), queue.Queue()
        self.threads = [threading.Thread(target=t, daemon=True) for t in (self.read, self.write)]
        for t in self.threads:
            t.start()

    def read(self):
        """One question for each turn, so that no more than one is in memory."""
        try:
            while self.turns.get():
                sizes = self.reader.read(8)
                if len(sizes) < 8:
                    break
                head, body = struct.unpack('>II', sizes)
                if head > HEAD or body > QUOTA + ARGUMENTS:
                    self.asked.put(Broken('a question is too long'))
                    continue
                head, body = self.reader.read(head), self.reader.read(body)
                try:
                    head = decoded(head)
                    self.asked.put((head, body) if type(head) is dict else Broken('no object'))
                except (ValueError, RecursionError) as error:
                    self.asked.put(Broken(repr(error)))
        except (OSError, ValueError):
            pass
        self.asked.put(None)

    def write(self):
        try:
            for data in iter(self.told.get, None):
                self.writer.write(data)
                self.writer.flush()
        except (OSError, ValueError):
            pass

    def tell(self, head, body=b''):
        """The next question may come."""
        head = json.dumps(head).encode()
        self.told.put(struct.pack('>II', len(head), len(body)) + head + body)
        self.turns.put(True)

    def close(self):
        """After the end of the process, when both threads have nothing to wait for."""
        self.told.put(None)
        self.turns.put(None)
        for t in self.threads:
            t.join(5)
        for f in self.reader, self.writer:
            try:
                f.close()
            except OSError:
                pass


class Script:
    """One call of run_script. call(name, arguments) makes a call of a tool: (did it work, the text of the answer). lost(): why the run cannot go on, or None."""

    def __init__(self, folder, files, tools, call, lost, lock=sandbox.Lock, host=HOST, outside=OUTSIDE):
        self.outside = outside
        self.folder, self.files, self.tools, self.call, self.lost = Path(folder), files, tools, call, lost
        self.name, self.lock, self.host = f'oni-bench-{self.folder.name}', lock, host
        self.completed, self.facts = {}, dict(calls={}, call_seconds=0, observed=0)
        self.waited = lambda: 0         # real seconds in calls that the time limit does not count

    def run(self, wanted):
        """The text of the result. Refusal for everything else, sandbox.Unavailable if nothing has run."""
        if wanted['file'] is not None and self.files.kind(wanted['file']) != 'file':
            self.files.read(wanted['file'])         # says what is wrong
        began, started = time.monotonic() - self.waited(), False
        try:
            program = sandbox.prepare(self.folder / 'runtime', self.name, self.host)
            with self.lock(self.name, MEMORY, CPU) as lock:
                pipes = Pipes(*lock.start(program, '-S', '-B', '-X', 'utf8', program.with_name('host.pyc')))
                try:
                    pipes.turns.put(True)
                    if self.next(lock, pipes, None) != (dict(ready=True), b''):
                        raise sandbox.Unavailable(f'Python did not start, exit {lock.ended()}')
                    lock.locked()
                    started = True
                    self.facts['start_seconds'] = round(time.monotonic() - began, 3)
                    return self.talk(lock, pipes, wanted)
                finally:
                    if started:
                        self.facts.update(cpu_seconds=round(lock.spent(), 3), peak_mb=round(lock.peak() / (1 << 20), 1), seconds=round(time.monotonic() - began - self.waited(), 3))
                    lock.kill()
                    pipes.close()
        except Refusal:
            raise
        except (OSError, ValueError, Broken, sandbox.Unavailable) as error:
            if started:                 # something may have been done
                self.facts['fault'] = repr(error)
                self.fail('script_crashed')
            raise sandbox.Unavailable(repr(error)) from error

    def fail(self, code, why=None, **more):
        raise Refusal(dict(error=code, message=why or WHY[code], **more, **(dict(completed=self.completed) if self.completed else {})))

    def next(self, lock, pipes, until):
        """The next question. None if the process ended."""
        idle = time.monotonic() + IDLE
        while True:
            try:
                got = pipes.asked.get(timeout=.02)
                if isinstance(got, Broken):
                    raise got
                return got
            except queue.Empty:
                pass
            now = time.monotonic()
            if until and lock.spent() > CPU:
                self.fail('cpu_limit')
            if now > idle or until and now > until:
                if until is None:
                    raise sandbox.Unavailable('Python took too long to start')
                self.fail('time_limit')
            if self.lost():
                self.fail('run_ended', 'The run has ended.')

    def talk(self, lock, pipes, wanted):
        until = time.monotonic() + WHOLE - self.waited()
        pipes.tell(dict(tools=self.tools), json.dumps(wanted).encode())
        while True:
            try:
                got = self.next(lock, pipes, until + self.waited())
            except Broken:
                self.fail('script_crashed')
            if got is None:
                code = self.over(lock)
                self.fail('cpu_limit' if code == 1816 or lock.spent() > CPU else 'memory_limit' if lock.peak() > .97 * MEMORY else 'script_crashed')
            head, body = got
            if lock.spent() > CPU:
                self.fail('cpu_limit')
            if head.get('done'):
                return self.result(body)
            if 'failed' in head:
                self.failed(head, body)
            if time.monotonic() > until + self.waited():
                self.fail('time_limit')
            try:
                answer = self.tool(head['call'], body) if 'call' in head else self.file(head, body)
            except (KeyError, TypeError):
                self.fail('script_crashed')
            pipes.tell(*answer)

    @staticmethod
    def over(lock):
        for _ in range(100):            # the pipe closes a moment before the process is gone
            if lock.ended() is not None:
                break
            time.sleep(.02)
        return lock.ended()

    def result(self, body):
        if len(body) > 4 * ANSWER or len(body.decode('utf-8', 'replace')) > ANSWER:
            self.fail('result_too_large')
        try:
            decoded(body)
            return body.decode()
        except (ValueError, RecursionError) as error:
            self.fail('result_not_json', f'{WHY["result_not_json"]} {short(str(error))}')

    def failed(self, head, body):
        code, text = head['failed'], short(body.decode('utf-8', 'replace'))
        if code not in ('script_error', 'result_not_json', 'memory_limit'):
            self.fail('script_crashed')
        if code == 'memory_limit':
            self.fail(code)
        if code == 'result_not_json':
            self.fail(code, f'{WHY[code]} {text}')
        file, line = head.get('file'), head.get('line')
        self.fail(code, text or WHY[code], type=short(str(head.get('type'))), file=short(file) if type(file) is str and file != '<script>' else None, line=line if type(line) is int else None)

    def tool(self, name, body):
        """A call of a tool for the script. What it returns goes to the script only."""
        if name not in self.tools or name in self.outside:
            return dict(ok=False), json.dumps(dict(error='not_available_in_scripts')).encode()
        try:
            if len(body) > ARGUMENTS:
                raise ValueError
            given = decoded(body)
        except (ValueError, RecursionError):
            return dict(ok=False), json.dumps(dict(error='invalid_parameter')).encode()
        began = time.monotonic() - self.waited()
        ok, text = self.call(name, given)
        text = text.encode()
        calls = self.facts['calls']
        calls[name] = calls.get(name, 0) + 1
        self.facts['call_seconds'] = round(self.facts['call_seconds'] + time.monotonic() - began - self.waited(), 3)
        self.facts['observed'] += len(text)
        if ok and name in CHANGING and not idle(name, text):
            self.completed[name] = self.completed.get(name, 0) + 1
        return dict(ok=ok), text

    def file(self, head, body):
        """open and import"""
        what, path = head['file'], head['path']
        if type(path) is not str:
            raise TypeError
        try:
            if what == 'read':
                return dict(ok=True), self.files.read(path)
            if what == 'kind':
                return dict(ok=True, kind=self.files.kind(path)), b''
            if what != 'write':
                raise KeyError(what)
            self.files.write(path, body)
            self.completed['write_file'] = self.completed.get('write_file', 0) + 1
            return dict(ok=True), b''
        except Refusal as error:
            return dict(ok=False, error=error.body['error'], message=error.body['message']), b''
        except OSError:
            return dict(ok=False, error='unavailable', message='The file is unavailable.'), b''


def check():
    """The shortest way through everything, with an answer that only a script that ran can give."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
        text = Script(room, workspace.Workspace(room), [], None, lambda: None).run(settle(dict(code='return sum(range(args["n"]))', args=dict(n=5))))
    if text != '10':
        raise sandbox.Unavailable(f'the script returned {text}')


if __name__ == '__main__':
    if sys.argv[1:] != ['check']:
        sys.exit(__doc__)
    try:
        check()
    except (sandbox.Unavailable, Refusal) as problem:
        print('UNAVAILABLE', problem)
        sys.exit(1)
    print('Scripts can run on this computer, isolated.')
