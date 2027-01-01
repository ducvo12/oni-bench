"""Attempts side by side, and as files for others: CSV with a row for each, JSON with the measurements and everything that happened in order, and one HTML file that shows the replay without ONI, ONI Bench,
a server or the internet.

record() is what the pages compare. A file has less than that: only the fields that are named here, and all of it goes through private.py. The history, the pictures and the names are treated the same
way. Nothing is taken over just because it is there, so a field that a later version adds stays out until somebody puts it on a list.

A replay has the pictures of the colony in one of two ways:

    whole       with what the fog hides. The page begins with the fog and can take it away, so whoever has the file has everything in it
    revealed    what the player could see at the moment of each picture. Nothing else is in the file: no element, mass or object of a hidden cell, no name in a list that only such a cell has, and
                no number of bytes that would tell of them. It does not matter whether it was revealed later
"""
import base64
import csv
import datetime
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

import config
import history
import private
import viewer

WEB = Path(__file__).resolve().parent / 'web'
VERSION = 1
MODULES = 'ui', 'budgets', 'map', 'viewer', 'charts', 'compare', 'replay'          # in this order: each uses only those before it
SETTINGS = 'save', 'agent', 'model', 'effort', 'web', 'speed', 'game_seconds', 'tokens', 'wall_minutes', 'profile'
EVENTS = dict(          # what a file has of each line of the history, besides ALWAYS
    attempt=('custom_prompt', 'evaluation'), turn_started=('prompt', 'instructions', 'model', 'effort', 'budget'), agent_message=('text',), reasoning_summary=('summary',), web_search=('query', 'action'),
    model_reply=('tokens', 'used'), tool_call=('tool', 'arguments', 'within', 'via'), tool_result=('call', 'tool', 'failed', 'answer', 'withheld', 'cut_off'), call_declined=('tool', 'arguments', 'why'),
    script=('call', 'file', 'args', 'text'), script_ended=('call', 'seconds', 'cpu_seconds', 'call_seconds', 'calls'), file_version=('path', 'bytes', 'text'), file_deleted=('path',),
    interval=('call', 'elapsed', 'reason', 'time', 'budget', 'interrupts', 'happened'), unanswered=('call', 'tool'), outcome=('ending',))
ALWAYS = 'seq', 'event', 'at', 'turn', 'wall_seconds', 'simulated_seconds'
ENDING = 'outcome', 'reason', 'simulated_seconds', 'detail'
COUNTS = ('simulated_seconds', 'wall_seconds', 'tokens_total', 'tokens_input', 'tokens_cached_input', 'tokens_output', 'tokens_reasoning_output', 'model_replies', 'mcp_calls', 'mcp_calls_by_scripts_and_batches',
          'script_executions', 'script_seconds', 'web_searches')
BESIDE = 'inspection_seconds', 'checkpoint_seconds', 'checkpoints_written', 'checkpoints_failed', 'snapshots_kept', 'snapshot_seconds'


# ---- one attempt

def measures(result):
    """The measurements one by one. What was not measured is None, never 0."""
    r = result or {}
    tokens, calls, scripts, beside = r.get('tokens') or {}, r.get('mcp_calls') or {}, r.get('scripts') or {}, r.get('operator') or {}
    by = [calls.get(k) for k in ('by_the_agent', 'by_scripts_and_batches')]
    saves, shots = beside.get('checkpoints') or {}, beside.get('snapshots') or {}
    out = dict(simulated_seconds=r.get('simulated_seconds'), wall_seconds=r.get('wall_seconds'), tokens_total=tokens.get('total'), **{f'tokens_{k}': tokens.get(k) for k in ('input', 'cached_input', 'output', 'reasoning_output')},
               model_replies=r.get('model_replies'), mcp_calls=calls.get('total'), mcp_calls_by_scripts_and_batches=sum(by[1].values()) if by[1] is not None else None,
               script_executions=scripts.get('executions'), script_seconds=scripts.get('seconds'), web_searches=r.get('web_searches'),
               inspection_seconds=beside.get('inspection_seconds'), checkpoint_seconds=beside.get('checkpoint_seconds'), checkpoints_written=saves.get('written'), checkpoints_failed=saves.get('failed'),
               snapshots_kept=shots.get('kept'), snapshot_seconds=shots.get('seconds'))
    return out, by[0], by[1]


def series(events):
    """[real seconds, simulated seconds, tokens, calls of the agent] at every moment when one of them has changed"""
    out, tokens, calls = [], 0, 0
    for e in events:
        if e['event'] == 'model_reply':
            tokens = e['used']['inputTokens'] + e['used']['outputTokens']
        elif e['event'] == 'tool_call' and e['within'] is None:
            calls += 1
        if type(e.get('wall_seconds')) not in (int, float) or type(e.get('simulated_seconds')) not in (int, float):
            continue
        now = [round(max(0, e['wall_seconds']), 1), max(0, e['simulated_seconds']), tokens, calls]
        if not out or now[1:] != out[-1][1:]:
            out.append(now)
        elif len(out) > 1 and out[-2][1:] == now[1:]:
            out[-1] = now
        else:
            out.append(now)             # a flat part has a beginning and an end
    return out


def record(a, benchmark, session, events):
    """Everything that is compared. For the operator's own pages, so nothing is taken out."""
    result, run = viewer.load(session / 'result.json') if session else None, viewer.load(session / 'config.json') if session else None
    settings = {'agent': config.AGENTS[0], **a['request']['sets'], **((run or {}).get('settings') or {})}
    numbers, agent, inner = measures(result)
    over = a.get('outcome') or {}
    return dict(id=a['id'], name=a['name'], benchmark=benchmark, objective=(run or {}).get('objective') or a['request']['benchmark'], state=a['state'], date=a['began'] or a['created'],
                outcome=over.get('outcome'), reason=over.get('reason'), detail=over.get('detail') if over.get('outcome') in ('success', 'failure') else None,
                settings={k: settings.get(k) for k in SETTINGS}, seed=((run or {}).get('save') or {}).get('seed'), save_sha256=((run or {}).get('save') or {}).get('sha256'), custom=a['custom'], prompt=a['prompt'],
                metrics=numbers, calls=agent, inner_calls=inner, missing=(result or {}).get('missing', []), series=series(events))


def told(session, events):
    """The history with the fields that a file may have, and with the text of scripts and files"""
    out = []
    for e in events:
        fields = EVENTS.get(e['event'])
        if fields is None:
            continue
        name = e.get('sha256')
        if 'text' in fields and isinstance(name, str) and re.fullmatch('[0-9a-f]{64}', name):
            try:
                e = dict(e, text=(session / 'history.files' / name).read_bytes().decode('utf-8', 'replace'))
            except OSError:
                pass                    # too long to be kept
        if e['event'] == 'reasoning_summary':           # what the provider shows, and nothing else that might stand beside it
            e = dict(e, summary=[s if isinstance(s, str) else s.get('text', '') for s in e.get('summary') or [] if isinstance(s, (str, dict))])
        if e['event'] == 'outcome':
            end = e.get('ending') or {}
            e = dict(e, ending={k: end.get(k) for k in ENDING if k != 'detail' or end.get('outcome') in ('success', 'failure')})
        out.append({k: e[k] for k in (*ALWAYS, *fields) if k in e})
    return out


# ---- the pictures

def revealed(picture):
    """The same picture as if nothing had ever been behind the fog. Changes it."""
    used, painted = set(), set()
    for w in picture['worlds']:
        seen = w['seen']

        def lists(values, names):
            """The names that a visible cell has, and the new place of each. In the order of the visible cells, because the old order tells of the others."""
            left = list(dict.fromkeys(v for v, s in zip(values, seen) if s == '1' and v >= 0))
            place = {old: new for new, old in enumerate(left)}
            return [names[n] for n in left], place
        palette, place = lists(w['element'], w['palette'])
        rooms, room = lists(w['room'], w['rooms'])
        w.update(palette=palette, rooms=rooms, element=[(place[v] if s == '1' else -2) if v >= 0 else -1 for v, s in zip(w['element'], seen)], room=[room.get(v, -1) if s == '1' else -1 for v, s in zip(w['room'], seen)])          # -2 is a cell in the fog
        for name in 'kg', 'temperature', 'light', 'decor', 'radiation':
            w[name] = [v if s == '1' else 0 for v, s in zip(w[name], seen)]
        for name, none in ('built', '0'), ('air', '.'):
            w[name] = ''.join(v if s == '1' else none for v, s in zip(w[name], seen))
        germ = [w['germ'][n:n + 3] for n in range(0, len(w['germ']), 3) if seen[w['germ'][n]] == '1']
        kinds = list(dict.fromkeys(g[1] for g in germ))
        w.update(germs=[w['germs'][k] for k in kinds], germ=[v for g in germ for v in (g[0], kinds.index(g[1]), g[2])], hidden=[], gone=[])
        used.update(palette)
        painted.update(o['element'] for o in w['objects'] if o.get('element'))
    for name in 'elements', 'colours':
        picture[name] = {k: v for k, v in sorted((picture.get(name) or {}).items()) if k in used | painted}
    return picture


def pictures(session, points, whole, clean):
    """({file: packed picture}, the keys of everything that is in them)"""
    out, keys = {}, set()
    for p in points:
        data = viewer.picture(session, p['file'])
        if not data:
            continue
        picture = json.loads(gzip.decompress(data))
        picture = {k: picture[k] for k in ('width', 'clock', 'radiation', 'worlds', 'elements', 'colours') if k in picture}         # what the reader could not read is not for others
        if not whole:
            revealed(picture)
        for w in picture['worlds']:
            w['name'] = clean(w['name'])
            for o in w['objects'] + w['hidden']:
                keys.add(o['key'])
                for name in 'name', 'type':
                    if o.get(name):
                        o[name] = clean(o[name])
        out[p['file']] = gzip.compress(json.dumps(picture, separators=(',', ':'), ensure_ascii=False).encode('utf-8', 'backslashreplace'), 6, mtime=0)
    return out, keys


# ---- the files

def public(records, clean):
    return [clean({k: v for k, v in r.items() if k != 'state'}) for r in records]


def cell(value):
    """A program for tables takes a text that begins like this for a formula."""
    return '' if value is None else ("'" + value if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r') else value)


def as_csv(records):
    """records: as public() has them"""
    tools = sorted({t for r in records for t in r['calls'] or {}})
    out = io.StringIO()
    table = csv.writer(out, lineterminator='\r\n')
    table.writerow(['attempt', 'name', 'date_utc', 'benchmark', 'objective', 'outcome', 'termination_reason', 'detail', *SETTINGS, 'seed', 'custom_prompt', 'prompt_sha256', *COUNTS, *BESIDE, *(f'calls_{t}' for t in tools), 'missing'])
    for r in records:
        when = datetime.datetime.fromtimestamp(r['date'], datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        table.writerow(map(cell, [r['id'], r['name'], when, r['benchmark'], r['objective'], r['outcome'], r['reason'], r['detail'], *(r['settings'][k] for k in SETTINGS), r['seed'] or 'unknown', r['custom'], digest(r['prompt']),
                                  *(r['metrics'][k] for k in COUNTS + BESIDE), *(None if r['calls'] is None else r['calls'].get(t, 0) for t in tools), '; '.join(r['missing'])]))
    return b'\xef\xbb\xbf' + out.getvalue().encode('utf-8', 'backslashreplace')            # with the mark that spreadsheets need for UTF-8


def digest(text):
    return hashlib.sha256(text.encode('utf-8', 'backslashreplace')).hexdigest()


def as_json(attempts, clean):
    """attempts: [(record, session, events)]"""
    records = public([r for r, _, _ in attempts], clean)
    whole = dict(format='oni-bench', version=VERSION, note='Tokens are input plus output. Cached input is a part of input, and reasoning a part of output. wall_seconds is without holds and saves of the operator.',
                 attempts=[dict({k: v for k, v in r.items() if k != 'series'}, prompt_sha256=digest(r['prompt']), history=clean(told(session, events))) for r, (_, session, events) in zip(records, attempts)])
    return json.dumps(whole, indent=1, ensure_ascii=False).encode('utf-8', 'backslashreplace')


def script():
    """The modules of the pages as one script without import, so that a file from a disk can have it"""
    out = []
    for name in MODULES:
        text, given = (WEB / f'{name}.js').read_text(encoding='utf-8'), []

        def taken(found):
            names = [n.strip() for n in found[1].split(',') if n.strip()]
            return f'const {{ {", ".join(" : ".join(n.split(" as ")) for n in names)} }} = {found[2]}_js;'

        def made(found):
            given.append(found[3])
            return f'{found[1] or ""}{found[2]} {found[3]}'
        text = re.sub(r"(?m)^import \{([^}]*)\} from '\./(\w+)\.js';", taken, text)
        text = re.sub(r'(?m)^export (async )?(const|function|class) (\w+)', made, text)
        if re.search(r'(?m)^\s*(import|export)\b', text) or '</script' in text.lower() or '<!--' in text:
            raise ValueError(f'{name}.js cannot be put into a file')
        out.append(f'const {name}_js = (() => {{\n{text}\nreturn {{ {", ".join(given)} }};\n}})();')
    return "'use strict';\n(() => {\n" + '\n'.join(out) + '\n})();'


PAGE = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{script_hash}'; style-src 'sha256-{style_hash}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ONI Bench replay</title>
<style>{style}</style>
</head>
<body>
<header id="top"><span class="brand">ONI Bench replay</span><nav id="nav" aria-label="Attempts"></nav><label class="theme">Theme <select id="theme"><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label></header>
<main id="page" class="wide" tabindex="-1"><noscript>This replay needs JavaScript, which is in this file. Nothing is loaded from anywhere.</noscript></main>
<div id="toasts" role="status" aria-live="polite"></div>
{data}
<script>{script}</script>
</body>
</html>
'''


def packed(data):
    return base64.b64encode(data).decode()


def as_replay(attempts, whole, words, clean):
    """One file. The data is packed and in base64, so nothing in it can be taken for a part of the page, and the page itself allows only its own script and no address at all."""
    records, blocks, index = public([r for r, _, _ in attempts], clean), [], []
    for r, (_, session, events) in zip(records, attempts):
        points = viewer.points(session, events) if session else []
        shots, keys = pictures(session, points, whole, clean)
        got, views = viewer.maps(events)
        place = {}
        for name, data in shots.items():
            place[name] = f'p{len(blocks)}'
            blocks.append((place[name], data))
        index.append(dict(r, history=clean(told(session, events)), points=[dict({k: p[k] for k in ('n', 'kind', 'turn', 'clock', 'simulated_seconds', 'seq')}, file=place[p['file']]) for p in points if p['file'] in place],
                          maps=got, views=views, ids={k: n for k, n in viewer.numbers(session).items() if k in keys} if session else {}))
    index = dict(format='oni-bench-replay', version=VERSION, whole=whole, words=words, attempts=index)
    blocks.insert(0, ('index', gzip.compress(json.dumps(index, separators=(',', ':'), ensure_ascii=False).encode('utf-8', 'backslashreplace'), 6, mtime=0)))
    style, code = (WEB / 'app.css').read_text(encoding='utf-8').replace('\r\n', '\n'), script().replace('\r\n', '\n')
    hashes = [packed(hashlib.sha256(t.encode()).digest()) for t in (style, code)]
    data = '\n'.join(f'<script type="application/octet-stream" id="{name}">{packed(block)}</script>' for name, block in blocks)
    parts = dict(style=style, script=code, style_hash=hashes[0], script_hash=hashes[1], data=data)
    return re.sub(r'\{(' + '|'.join(parts) + r')\}', lambda found: parts[found[1]], PAGE).encode()


FORMATS = dict(csv='text/csv; charset=utf-8', json='application/json; charset=utf-8', replay='text/html; charset=utf-8')


def make(kind, attempts, whole, words, names=()):
    """(name of the file, its type, its bytes). names: more words that nobody else may see"""
    clean = private.Cleaner(names)
    data = as_csv(public([r for r, _, _ in attempts], clean)) if kind == 'csv' else as_json(attempts, clean) if kind == 'json' else as_replay(attempts, whole, words, clean)
    when = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    return f'oni-bench-{when}{"-revealed" if kind == "replay" and not whole else ""}.{"html" if kind == "replay" else kind}', FORMATS[kind], data
