"""The contestant: one subscription session of Codex, or of Claude Code for a config with agent = claude, with the tools of the chosen profile.

    python -B contestant.py check              reads the account, plan limits and tools on offer. Asks the model nothing
    python -B contestant.py probe              one small real turn that searches the web. No game, no game tools. Uses the subscription
    python -B contestant.py prompt <session>   writes and prints the prompt for a session whose map is ready
    python -B contestant.py run <session>      started by BenchRunner.exe attend trial. Uses the subscription

check and probe are for Codex. They take --config and --set like BenchRunner.exe. prompt and run use the config.json in the session folder and nothing else.
"""
import dataclasses
import hashlib
from itertools import groupby
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import codex                                    # noqa: E402
import config                                   # noqa: E402
from codex import AppServer, Contest, Limits, Setup, Stop       # noqa: E402

ENDS = 'submitted', 'expired'               # files of the session: how a call of a tool can end the run as it should. Only an advance can use up the time
SESSIONS = Path.home() / 'ONI-Bench/BenchRunnerLogs'      # Session.Root in headless/v0.6/Session.cs


def session_of(run):
    """What to ask Codex for, the limits and the base instructions."""
    want, profile = run['settings'], run['profile']
    whole = 'advance' in profile['tools']       # one call can last for the whole game time, at worst at half the speed. That is how long the bridge waits for it
    quiet = max(240, (2 * want['game_seconds'] if whole else min(600, want['game_seconds'])) // want['speed'] + 60)      # real seconds the longest wait may keep Codex silent
    return (Setup(want['model'], want['effort'], want['web'], profile['server_name'], tuple(profile['tools']), quiet, ('advance',) * whole, profile.get('answer_tokens')),
            Limits(wall_s=want['wall_minutes'] * 60, idle_s=quiet, total_tokens=want['tokens']),
            ' '.join([profile['instructions']] + [profile['web_instructions']] * want['web']))


def lost(folder):
    """Why the run cannot go on, or None. BenchRunner keeps these files for every profile."""
    for name in 'stop', 'ended', 'host.error':
        if (folder / name).exists():
            return name
    try:
        return None if -1 <= time.time() - (folder / 'heartbeat').stat().st_mtime < 8 else 'the controller is gone'
    except OSError:
        return 'the controller is gone'


def map_text(raw):
    """The helper's map as rows of runs with exact x ranges, so that no columns have to be counted."""
    lines = [line.split('|') for line in raw.splitlines()]
    x0 = int(next(p[1] for p in lines if p[0] == 'x0'))
    rows = [(int(p[1]), p[2]) for p in lines if p[0] == 'row']
    used = set(''.join(r for _, r in rows))
    legend = [f'{p[1]} {p[2]}' for p in lines if p[0] == 'ground']
    legend += [t for c, t in (('#', '# built floor or wall tile'), ('.', '. open'), ('~', '~ liquid'), ('B', 'B object, listed below'), ('?', '? not revealed')) if c in used]

    def span(a, b):
        return str(a) if a == b else f'{a}-{b}'
    out = [f'The map covers x {x0} to {x0 + len(rows[0][1]) - 1} and y {rows[-1][0]} to {rows[0][0]}, from top to bottom. The world goes on beyond it. '
           'Loose items, creatures and duplicants are not drawn.', 'Legend: ' + ', '.join(legend) + '.', 'Objects and the cells they cover:']
    if '?' not in used:
        out.insert(1, 'Every cell in this area is revealed.')
    out += [f'- {name}: x {span(a, b)}, y {span(c, d)}' for _, name, a, b, c, d in (p for p in lines if p[0] == 'thing')]
    out.append('Rows, as y: symbol and x range')
    for y, row in rows:
        x, parts = x0, []
        for symbol, run in groupby(row):
            n = len(list(run))
            parts.append(f'{symbol}{span(x, x + n - 1)}')
            x += n
        out.append(f'{y}: ' + ' '.join(parts))
    return '\n'.join(out)


def filled(run):
    """The prompt with the budgets of the run, all but {map}, which only the game knows"""
    want, text = run['settings'], run.get('prompt') or config.load_objective(config.PROJECT / run['objective'])[1]
    for key in 'game_seconds', 'wall_minutes':
        text = text.replace('{%s}' % key, str(want[key]))
    return text.replace('{tokens}', f'{want["tokens"]:,}')


def prompt(folder, run):
    text = filled(run)
    if '{map}' in text:
        text = text.replace('{map}', map_text((folder / 'map').read_text(encoding='utf-8-sig')))
    whole, file = f'{session_of(run)[2]}\n\n{text}\n', folder / 'prompt.txt'
    if file.exists() and file.read_text(encoding='utf-8') != whole:
        raise config.Invalid('the session already has another prompt')
    file.write_text(whole, encoding='utf-8')
    return text


def inspect(program, folder, setup, limits, environment=None):
    """Everything that can be known without asking the model. Uses the user's settings as they are."""
    environment = environment or codex.clean_environment()
    catalog = subprocess.run([*program, 'debug', 'models'], capture_output=True, encoding='utf-8', cwd=folder, timeout=60,
                             env=environment, stdin=subprocess.DEVNULL)
    if catalog.returncode:
        raise Stop('model_unavailable', 'the Codex catalogue could not be read')
    entry = codex.one_model_catalog(json.loads(catalog.stdout), setup)
    server = AppServer([*program, *codex.arguments_for({'notify': []})], folder, folder / 'check.jsonl', environment)
    try:
        server.start()
        account, plan = codex.read_account(server)
        theirs = server.request('config/read', dict(includeLayers=False, cwd=str(folder)))['config']
        main = plan.get('rateLimits') or {}
        facts = dict(signIn=(account.get('account') or {}).get('type'), plan=(account.get('account') or {}).get('planType'),
                     includedUseAllowed=plan.get('ordinaryUsageAllowed'), credits=main.get('credits'),
                     usedPercent=[(main.get(w) or {}).get('usedPercent') for w in ('primary', 'secondary')],
                     model=codex.find_model(server, setup), otherMcpServers=sorted(theirs.get('mcp_servers') or {}))
        return entry, facts, codex.provider_problem(theirs) or codex.subscription_problem(account, plan, limits.used_percent)
    finally:
        server.close()


def play(text, setup, limits, base, command, out, game=None, tools=None, others=(), environment=None, provider='openai', settings=None, make=Contest, reasoning=True, secret=lambda message: False, connect=None, steady=None):
    """command starts the app server program. game is the session folder and tools the profile's server script, or None. make: Contest or judged.Judged. Never raises Stop.
    connect: makes another server than that of Codex from the command of the tools. steady: checks the account in it, instead of codex.steady_account."""
    room = out / 'empty'            # The session's working folder. Nothing is in it.
    room.mkdir()
    serve = [sys.executable, '-B', str(tools), str(game)] if game else None
    every = dict(codex.contest_settings(out / 'catalog.json', setup, serve, others), **(settings or {}))
    server = contest = stopped = None
    try:
        server = connect(serve) if connect else AppServer([*command, *codex.arguments_for(every)], room, out / 'events.jsonl', environment, setup.server, reasoning, secret)
        contest = make(server, limits, setup, text, base, lambda: lost(game) if game else None, lambda: bool(game) and any((game / n).exists() for n in ENDS), provider)
        server.start()
        if steady:
            steady(server)
        elif provider == 'openai':      # Again, in the very process that will use the plan.
            codex.steady_account(server, limits.used_percent)
        contest.run(room)
    except Stop as stop:
        if not (contest and contest.submitted):
            stopped = dict(code=stop.code, detail=stop.detail)
            if contest:
                contest.failed(stop.code, stop.detail)
            if contest and server.process.poll() is None:
                contest.interrupt()
    except (KeyError, TypeError, ValueError) as error:
        stopped = dict(code='codex_protocol', detail=repr(error))
    finally:
        if server:
            server.close()
    ends = {n: bool(contest and contest.submitted and (game / n).exists()) for n in ENDS}
    done = dict(stopped=stopped, **ends, limits=dataclasses.asdict(limits), **(contest.summary() if contest else {}))
    (out / 'summary.json').write_text(json.dumps(done, indent=2), encoding='utf-8')
    return done


def ready(program, out, setup, limits, environment=None):
    entry, facts, why = inspect(program, out, setup, limits, environment)
    (out / 'account.json').write_text(json.dumps(facts, indent=2), encoding='utf-8')
    if why:
        raise Stop('paid_state', why)
    (out / 'catalog.json').write_text(json.dumps(entry), encoding='utf-8')
    return [n for n in facts['otherMcpServers'] if n != setup.server], facts


def record(folder, run, done):
    """Ties the result to the exact settings and prompt."""
    done.update(config=run['config'], configId=run['id'], promptSha256=hashlib.sha256((folder / 'prompt.txt').read_bytes()).hexdigest())
    (folder / 'codex/summary.json').write_text(json.dumps(done, indent=2), encoding='utf-8')


def trial(folder, program):
    run = config.of_session(folder)
    if 'evaluation' in run:
        import judged
        return judged.trial(folder, program, run)
    (setup, limits, base), text, out = session_of(run), prompt(folder, run), folder / 'codex'
    out.mkdir()                     # Fails if a session was already played here. There is no second try.
    try:
        others, _ = ready(program, out, setup, limits)
        done = play(text, setup, limits, base, program, out, folder, config.PROJECT / run['profile']['server'], others)
    except Stop as stop:
        done = dict(stopped=dict(code=stop.code, detail=stop.detail), submitted=False, expired=False)
    record(folder, run, done)
    return 0 if done['stopped'] is None and any(done[n] for n in ENDS) else 1


def main(argv):
    rest, name, sets = config.options(argv)
    if len(argv) == 2 and rest == argv and rest[0] in ('prompt', 'run'):
        folder = SESSIONS / rest[1]
        if rest[0] == 'run':
            import claude
            return trial(folder, (claude if config.of_session(folder)['settings'].get('agent') == 'claude' else codex).command())
        print(prompt(folder, config.of_session(folder)))
        return 0
    if rest not in (['check'], ['probe']):
        raise config.Invalid('use check, probe, prompt <session> or run <session>')
    (setup, limits, _), program, probe = session_of(config.resolve(name, sets)), codex.command(), rest == ['probe']
    if probe and not setup.web:
        raise config.Invalid('probe searches the web, and this config has web off')
    out = HERE.parent / 'search-probe' if probe else Path(tempfile.mkdtemp(prefix='bench-'))
    out.mkdir(exist_ok=not probe)
    others, facts = ready(program, out, setup, limits)
    print(json.dumps(facts))
    if not probe:
        return 0
    done = play('Use web search once to find the build cost of a cot in Oxygen Not Included. Reply with one short sentence and the address of the page.',
                Setup(setup.model, setup.effort, True), Limits(wall_s=120, idle_s=60, total_tokens=60000), 'You can search the web.', program, out, others=others)
    print(json.dumps({k: done.get(k) for k in ('stopped', 'reported', 'webSearches', 'finalText')}, indent=2), done['usage']['cumulative'])
    return 0 if done['stopped'] is None and done['webSearches'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except config.Invalid as problem:
        print('INVALID', problem)
        sys.exit(2)
