"""What a run has left, as the pages show it: the pictures of the colony, what the agent has seen of it, and the saves before each advance.

Nothing here asks the game or the agent for anything. The pictures come from game/Watcher.cs, which takes them beside the tools, and everything else is read from the files of the session.
A picture has more than the agent can know, also what the fog hides. It never leaves the operator's side.

Colony View shows a picture. Agent View shows the last answer of get_map that the agent has got by the selected point, exactly as it got it. An answer that only a script has read, that failed or
that was withheld at the end was never seen by the agent, so it does not count. Neither is ever made again from newer data.
"""
import hashlib
import json
import os
from pathlib import Path
import re

import ending
import history
import map_boards

PICTURE = r'(?:live\.)?[1-9][0-9]{0,6}\.json\.gz'


def load(path):
    try:
        return json.loads(ending.text_of(Path(path)))
    except (OSError, ValueError):
        return None


# ---- the timeline

def points(session, events):
    """The pictures in order, with the last event that belongs before each. The controller and the servers write at the same time, so the turns decide and not the clock."""
    call, before, answered = {}, {}, {}
    for e in events:
        turn = e.get('turn')
        if turn is None:
            continue
        before[turn] = e['seq']
        if e['event'] == 'tool_call':
            call[e['seq']] = turn
        elif e['event'] in ('tool_result', 'interval') and call.get(e['call'], turn) < turn:
            answered[turn] = e['seq']           # of the advance that led to this turn
    reached, most = {}, 0
    for turn in range(max(before, default=0) + 1):
        most = max(most, before.get(turn, 0))
        reached[turn] = most
    whole, last = load(session / 'config.json')['settings']['game_seconds'], events[-1]['seq'] if events else 0

    def bound(p):
        t = p['turn']
        if p['kind'] == 'start':
            return 0
        if p['kind'] == 'woke':
            return max(answered.get(t, 0), reached.get(t - 1, 0))
        return reached.get(t, last) if p['kind'] == 'decided' else last
    rows, live = history.rows(session / 'snapshots/index.jsonl'), load(session / 'snapshots/live.json')
    if live and (not rows or live['n'] > rows[-1]['n']):
        rows.append(live)
    return [dict({k: p[k] for k in ('n', 'kind', 'file', 'at', 'turn', 'clock', 'bytes')}, simulated_seconds=round(max(0, whole - p['simulated_seconds_left']), 1), seq=bound(p)) for p in rows]


def picture(session, name):
    """The packed bytes of one picture, or None"""
    path = session / 'snapshots' / name
    if not re.fullmatch(PICTURE, name):
        return None
    try:
        return path.read_bytes()
    except OSError:                 # A picture of a pause that goes on is replaced by the next one.
        return None


# ---- what the agent has seen

def maps(events):
    """(the answers of get_map that the agent has got itself, every view that the tools have had). Each view: seq, world and the cells it covers."""
    calls, results, got, views, world = {}, {}, [], [], 1
    for e in events:
        if e['event'] == 'tool_call':
            calls[e['seq']] = e
        elif e['event'] == 'tool_result':
            results[e['call']] = e
    for e in events:
        if e['event'] != 'tool_result' or e['tool'] not in ('get_map', 'advance') or e['failed'] or e.get('withheld') or e.get('cut_off') or e['call'] not in calls:
            continue
        asked = calls[e['call']]
        try:
            body = json.loads(e['answer'])
        except (TypeError, ValueError):
            continue
        if e['tool'] == 'advance':
            if body.get('viewport_changed'):
                world, old = body['world'], next((v for v in reversed(views) if v['world'] == body['world']), None)
                w, h = (old['w'], old['h']) if old else (map_boards.MAX_W, map_boards.MAX_H)
                views.append(dict(seq=e['seq'], world=world, x=body['x'] - w // 2, y=body['y'] - h // 2, w=w, h=h))
            continue
        if 'viewport' not in body:
            continue
        given = asked['arguments'] if isinstance(asked['arguments'], dict) else {}
        world, view = given.get('world', world), body['viewport']
        left, bottom = map_boards.corner(view)
        views.append(dict(seq=e['seq'], world=world, x=left, y=bottom, w=view['w'], h=view['h']))
        outer = e
        while outer and calls[outer['call']]['within'] is not None:
            outer = results.get(calls[outer['call']]['within'])
        # In a batch or a script: only if this very answer is in what the agent has got.
        if outer is e or outer and not outer['failed'] and not outer.get('withheld') and not outer.get('cut_off') and e['answer'] in (outer['answer'] or ''):
            got.append(dict(views[-1], seq=outer['seq'], entry=e['seq'], call=asked['seq'], turn=asked['turn'], simulated_seconds=asked['simulated_seconds'], boards=[b['name'] for b in body['boards']]))
    return got, views


def numbers(session):
    """{key of an object or order: the number that the agent knows it by}. Whatever the agent was never told of is not in here."""
    return (load(session / 'map.state') or {}).get('ids', {})


def shown(session, events, mark=None):
    """All of it for the page. mark: what the page had the last time, so that nothing is sent twice"""
    pictures = points(session, events)
    now = f'{pictures[-1]["n"] if pictures else 0}-{events[-1]["seq"] if events else 0}'
    if mark == now:
        return dict(mark=now)
    got, views = maps(events)
    return dict(mark=now, points=pictures, maps=got, views=views, ids=numbers(session), failed=len(history.rows(session / 'snapshots/log.jsonl')))


# ---- the saves before an advance, and what everything takes

def checkpoints(session):
    """The newest first. Whole says whether every file of it is what was saved."""
    out = []
    for folder in sorted((p for p in (session / 'checkpoints').glob('*') if p.name.isdigit()), key=lambda p: -int(p.name)):
        kept = load(folder / 'checkpoint.json')
        if kept:                    # else it was never finished
            whole = digest(folder / 'colony.sav') == kept['save']['sha256'] and all(digest(folder / name) == value for name, value in kept['files'].items())
            out.append(dict(number=kept['number'], at=kept['at'], turn=kept['turn'], simulated_seconds_left=round(kept['simulated_seconds_left'], 1), bytes=kept['save']['bytes'], whole=whole))
    return out


def digest(path):
    try:
        with open(path, 'rb') as f:
            whole = hashlib.sha256()
            for part in iter(lambda: f.read(1 << 20), b''):
                whole.update(part)
            return whole.hexdigest().upper()
    except OSError:
        return None


def storage(session):
    """Bytes of the run on the disk"""
    out = dict(snapshots=0, checkpoints=0, saves=0, records=0)
    for folder, _, names in os.walk(session):           # goes past a folder that is gone meanwhile, as that of a script is when it ends
        top = Path(folder).relative_to(session).parts[:1]
        for name in names:
            try:
                out[top[0] if top and top[0] in ('snapshots', 'checkpoints') else 'saves' if name.endswith('.sav') else 'records'] += os.stat(os.path.join(folder, name)).st_size
            except OSError:
                pass                # gone at this moment
    return dict(out, all=sum(out.values()))
