"""The measurements of one attempt with an evaluation, from the files that it has left. BenchRunner.exe calls this at the end of every such run, also of one that was cut off.

    python -B results.py <session folder>

Writes result.json in the session folder and the end of history.jsonl. It can be called again: the history gets its end only once. Success is the result. The other numbers are given one
by one, without a score. What is not known is null and has a line in "missing". The part "operator" is not about the contestant and not for publication.
"""
from collections import Counter
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ending           # noqa: E402
import history          # noqa: E402
import scored           # noqa: E402

TOKENS = dict(input='inputTokens', cached_input='cachedInputTokens', cache_write_input='cacheWriteInputTokens', output='outputTokens', reasoning_output='reasoningOutputTokens')


def load(path):
    try:
        return json.loads(ending.text_of(path))
    except (OSError, ValueError):
        return None


def close(folder, events):
    """The end of the history: what happened in the last stretch of time, whose answer nobody got, and the outcome."""
    log, known = history.History(folder, 'results'), {e.get('file') for e in events}
    shown = {e['call'] for e in events if e['event'] == 'interval'}
    last = max((e['seq'] for e in events if e['event'] == 'tool_call' and e['tool'] == 'advance'), default=None)
    for path in sorted(folder.glob('advance.*'), key=lambda p: int(p.suffix[1:]) if p.suffix[1:].isdigit() else -1):
        seen = load(path) if path.name not in known and path.suffix[1:].isdigit() else None
        if seen and 'elapsed' in seen and seen['elapsed'] > 0:
            log.note('interval', call=None if last in shown else last, file=path.name, elapsed=seen['elapsed'], reason='ended', time=seen['time'], interrupts=seen['interrupts'], happened=seen['rows'], faults=seen['faults'])
    answered = {e['call'] for e in events if e['event'] == 'tool_result'}
    for e in events:
        if e['event'] == 'tool_call' and e['seq'] not in answered:
            log.note('unanswered', call=e['seq'], tool=e['tool'])
    try:
        state = ending.text_of(folder / 'final.state')
    except OSError:
        state = None
    end = ending.read(folder)
    log.note('outcome', ending=dict(end, detail=None) if end['outcome'] == 'invalid' else end, final_state=state)          # what went wrong on this computer is not a part of the attempt


def real(folder, end, count):
    """The real seconds that count, up to the end. The file of the end has the time of day, and at and began are the same moment on both clocks."""
    return round(max(0, history.elapsed(folder, count, end['at'] - count['at'] + count['began'])), 3)


def beside(folder, end, count):
    """What the dashboard has done meanwhile, for the operator: holds and saves, whose time does not count, and pictures, whose time does"""
    until = end['at'] - count['at'] + count['began'] if count else None
    out = dict(inspection_seconds=round(scored.excluded(folder, until=until, kind='inspection'), 3), checkpoint_seconds=round(scored.excluded(folder, until=until, kind='checkpoint'), 3),
               excluded_seconds=round(scored.excluded(folder, until=until), 3))
    saves, shots = (history.rows(folder / name) for name in ('checkpoints/log.jsonl', 'snapshots/index.jsonl'))
    good = [s for s in saves if s.get('ok')]
    out['checkpoints'] = dict(written=len(good), failed=len(saves) - len(good), bytes=sum(s['bytes'] for s in good), seconds=[s['seconds'] for s in good])
    out['snapshots'] = dict(kept=len(shots), failed=len(history.rows(folder / 'snapshots/log.jsonl')), bytes=sum(s['bytes'] for s in shots), seconds=round(sum(s['seconds']['read'] + s['seconds']['pack'] for s in shots), 3))
    return out


def measure(folder):
    run, end, events, broken = load(folder / 'config.json'), ending.read(folder), *history.lines(folder)
    missing = []
    if end is None:                 # Everybody who could have said something is gone.
        ending.claim(folder, 'invalid', 'infrastructure_failure', 'results', 'nobody has said why it ended')
        end = ending.read(folder)
    if not any(e['event'] == 'outcome' for e in events):
        close(folder, events)
        events, broken = history.lines(folder)
    summary, count, now, start = (load(folder / 'codex/summary.json') or {}), history.accounts(folder), history.simulated(folder), load(folder / 'initialization.json')

    def known(value, what):
        if value is None:
            missing.append(what)
        return value
    simulated = end['simulated_seconds']
    if simulated is None and now:
        simulated = round(run['settings']['game_seconds'] - now[0], 1)
    used = (summary.get('usage') or {}).get('cumulative')
    replies = [e for e in events if e['event'] == 'model_reply']
    used = used or (replies[-1]['used'] if replies else None)
    if used and not summary.get('usageComplete'):
        missing.append('the tokens of a reply were not reported')
    if used is None:
        missing.append('no tokens were reported')
    if broken:
        missing.append(f'{broken} broken lines in the history')
    if (folder / 'history.error').exists():
        missing.append('some lines of the history could not be written, see history.error')
    calls = {'by_the_agent': Counter(), 'by_scripts_and_batches': Counter()}
    for e in events:
        if e['event'] == 'tool_call':
            calls['by_the_agent' if e['within'] is None else 'by_scripts_and_batches'][str(e['tool'])] += 1
    scripts = [e for e in events if e['event'] == 'script_ended']
    account, final = load(folder / 'codex/account.json') or {}, summary.get('windowsAtTheEnd')
    result = dict(
        session=folder.name, config=run['config'], config_id=run['id'], settings=run['settings'], custom_prompt='prompt' in run, save={k: run['save'].get(k) for k in ('seed', 'sha256')},
        success=end['outcome'] == 'success', outcome=end['outcome'], termination_reason=end['reason'], detail=end['detail'], ended_by=end['by'],
        simulated_seconds=known(simulated, 'the simulated time: the attempt had not begun'),
        wall_seconds=known(real(folder, end, count) if count else None, 'the real time: the model was not asked'),
        tokens=dict(total=used['inputTokens'] + used['outputTokens'], **{k: used.get(v) for k, v in TOKENS.items()}) if used else None,
        model_replies=len(replies),
        mcp_calls=dict(total=sum(calls['by_the_agent'].values()), **{k: dict(sorted(v.items())) for k, v in calls.items()}),
        scripts=dict(executions=len(scripts), seconds=round(sum(e.get('seconds', 0) for e in scripts), 3), cpu_seconds=round(sum(e.get('cpu_seconds', 0) for e in scripts), 3),
                     seconds_in_tools=round(sum(e.get('call_seconds', 0) for e in scripts), 3)),
        web_searches=sum(e['event'] == 'web_search' for e in events),
        initialization=known(start, 'the initialization: the attempt had not begun'),
        missing=missing,
        operator=dict(stopped=summary.get('stopped')))
    if account or not summary or 'windowsAtTheEnd' in summary:          # The dashboard keeps nothing about its accounts, see guarded.py.
        result['operator'] = dict(subscription_windows=dict(used_percent_before=account.get('usedPercent'), last_reported=final, note='Whole percents of the plan, with everything else that used it. '
                                                            + ('' if final else 'Codex reported none during the attempt.')), **result['operator'])
    if (folder / scored.FOLDER).is_dir():
        result['operator'].update(beside(folder, end, count))
    (folder / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / 'config.json').is_file():
        sys.exit(__doc__)
    done = measure(Path(sys.argv[1]).resolve())
    print('RESULT', done['outcome'], done['termination_reason'], json.dumps({k: done[k] for k in ('simulated_seconds', 'wall_seconds')}), 'tokens', (done['tokens'] or {}).get('total'))
