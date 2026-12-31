"""The history of one attempt with an evaluation, for the operator: history.jsonl in the session folder, one JSON object per line, in the order in which it happened.

Every line has seq, at (seconds since 1970), wall_seconds and simulated_seconds since the attempt began (null before that, and without the real time that does not count, see scored.py), turn (the time between two advances in which time passed is one
turn, so an advance begins in one and its answer belongs to the next), source (driver, server or results) and event. The rest depends on the event. See ../README.md.

The driver, the server of the tools and results.py all write here. A lock file keeps the lines whole and gives them their numbers. A run that is cut off leaves everything up to that
moment. The agent cannot reach any of it: its files are in the folder workspace, and nothing here is part of an answer.

The clocks and the budget are here too, because the history, get_budget and advance have to agree. simulation.now comes from the controller, which alone counts the simulated time.
accounts.json comes from the driver, which alone sees the tokens and began the real time.
"""
from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import time

from ending import text_of
import scored

LARGEST = 1 << 20           # bytes of one version of a file that is kept. Of larger ones only the hash and the size are known
PLACE = 1000                # of the byte in the lock file that is locked. The number of the last line is at its start


@contextmanager
def locked(folder):
    f = os.fdopen(os.open(Path(folder) / 'history.lock', os.O_RDWR | os.O_CREAT | os.O_BINARY), 'r+b', buffering=0)
    with f:
        until = time.monotonic() + 10
        while True:
            f.seek(PLACE)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() > until:
                    raise
                time.sleep(.003)
        try:
            yield f
        finally:
            f.seek(PLACE)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def simulated(folder):
    """(the seconds that are left, the number of the turn), or None before the handoff"""
    try:
        left, turn = text_of(Path(folder) / 'simulation.now').split('|')
        return float(left), int(turn)
    except FileNotFoundError:
        return None


def accounts(folder):
    """What the driver has counted: began (time.monotonic(), the same for all processes), at, wall_seconds, tokens and used. None before the first turn."""
    try:
        return json.loads(text_of(Path(folder) / 'accounts.json'))
    except FileNotFoundError:
        return None


def replace(path, text):
    new = path.with_name(f'{path.name}.{os.getpid()}')
    new.write_text(text, encoding='utf-8')
    for wait in [.01] * 100 + [0]:
        try:
            return os.replace(new, path)
        except PermissionError:
            time.sleep(wait)
    raise OSError(f'{path.name} could not be written')


def elapsed(folder, count, until=None):
    """The real seconds of the attempt that count"""
    until = time.monotonic() if until is None else until
    return until - count['began'] - scored.excluded(folder, until=until)


def budget(folder, left=None):
    """What get_budget says. left: the seconds that the controller has just given with an answer, or None to ask for them."""
    count = accounts(folder)
    if left is None:
        left = simulated(folder)[0]
    return dict(simulation_seconds_remaining=int(left) if left == int(left) else left, tokens_remaining=max(0, count['tokens'] - count['used']),
                wall_seconds_remaining=max(0, int(count['wall_seconds'] - elapsed(folder, count))))


class History:
    def __init__(self, folder, source):
        self.folder, self.source = Path(folder), source
        self.seconds = json.loads(text_of(self.folder / 'config.json'))['settings']['game_seconds']

    def note(self, event, **facts):
        """The number of the new line. None if it could not be written, which history.error says."""
        try:
            now, count = simulated(self.folder), accounts(self.folder)
            with locked(self.folder) as lock:
                lock.seek(0)
                seq = int(lock.read(20) or 0) + 1
                line = dict(seq=seq, at=round(time.time(), 3), wall_seconds=round(elapsed(self.folder, count), 3) if count else None,
                            simulated_seconds=round(self.seconds - now[0], 1) if now else None, turn=now[1] if now else None, source=self.source, event=event, **facts)
                data = json.dumps(line, ensure_ascii=False).encode('utf-8', 'backslashreplace') + b'\n'
                lock.seek(0)
                lock.write(b'%020d' % seq)              # first, so that no number is given twice
                with open(self.folder / 'history.jsonl', 'a+b') as f:
                    if f.tell():
                        f.seek(-1, os.SEEK_END)
                        if f.read(1) != b'\n':          # somebody was cut off in the middle of a line
                            data = b'\n' + data
                    f.write(data)
            return seq
        except (OSError, ValueError) as error:
            try:
                with open(self.folder / 'history.error', 'a', encoding='utf-8') as f:
                    f.write(f'{time.time():.3f} {self.source} {event}: {error!r}\n')
            except OSError:
                pass

    def keep(self, data):
        """One version of a script or file, by its hash. The same text is stored once."""
        name, kept = hashlib.sha256(data).hexdigest(), len(data) <= LARGEST
        if kept:
            try:
                (self.folder / 'history.files').mkdir(exist_ok=True)
                with open(self.folder / 'history.files' / name, 'xb') as f:
                    f.write(data)
            except FileExistsError:
                pass
            except OSError:
                kept = False
        return dict(sha256=name, bytes=len(data), kept=kept)


def lines(folder):
    """(the events, how many lines are broken)"""
    return read(Path(folder) / 'history.jsonl')


def rows(path):
    """The lines of another such file, without broken ones"""
    return read(path)[0]


def read(path):
    try:
        with open(path, 'rb') as f:
            raw = [line for line in f if line.strip()]
    except FileNotFoundError:
        return [], 0
    good = []
    for line in raw:
        try:
            good.append(json.loads(line))
        except ValueError:
            pass
    return good, len(raw) - len(good)
