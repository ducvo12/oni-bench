"""The one clock of an attempt: how much real time counts for the agent.

While the operator or the runner holds an attempt, its time does not count. Each such interval is a file in the folder clock of the session, <kind>.<any name>, written by whoever holds:
its first moment and, once it is over, its last one, both on time.monotonic(), which is the same clock for all processes on Windows (GetTickCount64). What does not count is the union of
the intervals, so those that overlap are taken off once. The limit of the driver, get_budget, advance, the history and the results all ask here.

    allowance     waits for the operator because of the subscription's usage. Its file is gone afterwards and the beginning of the attempt moves instead, so nothing is left of it
    technical     waits for the operator after a technical failure. Nothing is left of it either
    inspection    waits for the operator before an advance
    checkpoint    the runner saves the colony and looks whether the save is whole

The last two are written by game/Watcher.cs. They stay, so that the results can say how long each took.
"""
from pathlib import Path
import time
import uuid

FOLDER = 'clock'
_over = {}                  # An interval that has its end never changes, and a long attempt has hundreds of them.


def begin(folder, kind, at=None):
    """The file of a new interval"""
    own = Path(folder) / FOLDER
    own.mkdir(exist_ok=True)
    path = own / f'{kind}.{uuid.uuid4().hex}'
    path.write_text(f'{time.monotonic() if at is None else at:.3f}', encoding='ascii')
    return path


def end(path, at=None):
    with open(path, 'a', encoding='ascii') as f:
        f.write(f' {time.monotonic() if at is None else at:.3f}')


def spans(folder):
    """[(kind, first moment, last moment or None)]"""
    out = []
    for path in (Path(folder) / FOLDER).glob('*.*'):
        span = _over.get(path)
        if span is None:
            try:
                first, *last = map(float, path.read_text(encoding='ascii').split())
            except (OSError, ValueError):
                continue            # being written or gone at this moment
            span = path.name.partition('.')[0], first, last[0] if last else None
            if last:
                _over[path] = span
        out.append(span)
    return out


def excluded(folder, since=None, until=None, kind=None):
    """Seconds between two moments that do not count. kind: only this one, with everything that overlaps it"""
    until, total, reached = time.monotonic() if until is None else until, 0, since
    for first, last in sorted((first, until if last is None else min(last, until)) for k, first, last in spans(folder) if kind in (None, k)):
        first = first if reached is None else max(first, reached)
        if last > first:
            total, reached = total + last - first, last
    return total


def held(folder):
    """Does an interval go on?"""
    return any(last is None for _, _, last in spans(folder))


def forget(folder, path):
    """Takes an interval away for good. Returns by how many seconds the beginning of the attempt has to move, so that the clock stays where it is."""
    until = time.monotonic()
    before = excluded(folder, until=until)
    path.unlink()
    return before - excluded(folder, until=until)
