"""Turns an experiment config into the exact settings of one run. Anything unknown, missing or unsuitable is an error, never a default.

    python -B config.py list
    python -B config.py show [--config <name or .json path>] [--set key=value ...] [--prompt <text file>]

Without --config it is configs/five-cots.json, with the profile baseline-v1. A config belongs to the library folder around it:
<library>/configs, profiles, objectives and saves.json. --prompt replaces the text of an objective with an evaluation, with the
same {names} for the budgets, and marks the run as a custom experiment. The evaluation stays the same. Nothing here contacts an account, a model, Steam or ONI.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUNNER, PROJECT = HERE.parent, HERE.parents[1]
VERSION, DEFAULT = '1.1.0', 'five-cots'
KEYS = dict(profile=str, objective=str, save=str, model=str, effort=str, web=bool, speed=int, game_seconds=int, tokens=int, wall_minutes=int)
AGENTS = 'codex', 'claude'   # a setting of its own, agent, that is there only if it is not the first
RANGES = dict(speed=(1, 3), game_seconds=(1, 1800), tokens=(1000, 2000000), wall_minutes=(1, 120))
PROFILE = dict(name=str, version=str, server_name=str, server=str, uses=list, tools=list, bridge=str, calls=list, instructions=str, web_instructions=str)
# Recorded with every run, and checked again when the contestant starts.
ALWAYS = ('bench-runner/agent/codex.py bench-runner/agent/contestant.py bench-runner/agent/config.py bench-runner/game/BenchRunner.exe '
          'bench-runner/game/RunHelper.dll bench-runner/game/expected.txt headless/v0.6/BenchHeadless/BenchHeadless.dll').split()
# An objective can have a file <name>.json beside its text. Then the game itself evaluates the attempt, and these are the rules. See game/Evaluation.cs and ending.py.
EVALUATION = dict(evaluator=str, duplicants=int, cots=int, warmup_seconds=int, web=bool)
JUDGED = [f'bench-runner/agent/{n}.py' for n in ('judged', 'ending', 'history', 'results', 'scored', 'guarded', 'claude')]
PROMPT = 20000              # characters of a prompt that the operator has written
NAME = '[a-z0-9][a-z0-9.-]{0,40}'


class Invalid(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Invalid(why)


def once(pairs):
    need(len(dict(pairs)) == len(pairs), 'a key is given twice')
    return dict(pairs)


def load(path, what):
    need(path.is_file(), f'{what} not found: {path.name}')
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=once)
    except ValueError as error:
        raise Invalid(f'{what} {path.name} is not valid JSON: {error}') from None
    need(isinstance(value, dict), f'{what} {path.name} must be an object')
    return value


def fields(value, types, what):
    need(isinstance(value, dict) and set(value) == set(types), f'{what}: unknown or missing {sorted(set(value) ^ set(types))}')
    for key, kind in types.items():
        need(type(value[key]) is kind, f'{what}: {key} must be {kind.__name__}')


def inside(path):
    path = path.resolve()
    need(PROJECT in path.parents, f'{path.name} is outside the project folder')
    need(path.is_file(), f'file not found: {path.name}')
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return path.relative_to(PROJECT).as_posix()


def options(argv):
    """Splits --config and --set from the other arguments."""
    rest, config, sets, words = [], None, {}, list(argv)
    while words:
        word = words.pop(0)
        if word not in ('--config', '--set', '--prompt'):
            rest.append(word)
            continue
        need(words, f'{word} needs a value')
        value = words.pop(0)
        if word == '--config':
            need(config is None, '--config was given twice')
            config = value
            continue
        if word == '--prompt':
            need('prompt' not in sets, '--prompt was given twice')
            sets['prompt'] = prompt_file(Path(value))
            continue
        key, equals, text = value.partition('=')
        need(equals and key in (*KEYS, 'agent') and key not in sets, f'--set {value}: use key=value, each key once. Keys: {", ".join(KEYS)}, agent')
        try:
            sets[key] = text if KEYS.get(key, str) is str else json.loads(text)
        except ValueError:
            raise Invalid(f'--set {value}: {key} must be {KEYS[key].__name__}') from None
    return rest, DEFAULT if config is None else config, sets


def tools_of(server):
    """Starts the profile's server without a run and asks which tools it really has. None if it does not answer."""
    ask = [dict(id=1, method='initialize', params=dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='config', version='1'))),
           dict(method='notifications/initialized'), dict(id=2, method='tools/list', params={})]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
        folder = Path(room) / ('0' * 32)
        folder.mkdir()
        try:
            got = subprocess.run([sys.executable, '-B', str(server), str(folder)], input=''.join(json.dumps(dict(jsonrpc='2.0', **m)) + '\n' for m in ask),
                                 capture_output=True, encoding='utf-8', timeout=20, cwd=room)
            return next(([t['name'] for t in m['result']['tools']] for m in map(json.loads, got.stdout.splitlines()) if m.get('id') == 2), None)
        except (subprocess.TimeoutExpired, ValueError, KeyError):
            return None


def check_model(want):
    """Against the list inside the installed Codex or Claude Code, from an empty folder without a sign-in. A run also asks the account."""
    import codex
    if want.get('agent') == 'claude':
        import claude
        try:
            return claude.check_model(codex.Setup(want['model'], want['effort'], want['web']))
        except (codex.Stop, OSError) as stop:
            raise Invalid(f'model: {getattr(stop, "detail", stop)}') from None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        got = subprocess.run([*codex.command(), 'debug', 'models'], capture_output=True, encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL,
                             env=dict(codex.clean_environment(), CODEX_HOME=home))
    try:
        codex.one_model_catalog(json.loads(got.stdout), codex.Setup(want['model'], want['effort'], want['web']))
    except codex.Stop as stop:
        raise Invalid(f'model: {stop.detail}') from None
    except (ValueError, KeyError):
        raise Invalid('model: the Codex catalogue could not be read') from None


def load_objective(path):
    """First line "needs: tool tool", then a line ---, then the prompt with {game_seconds}, {tokens}, {wall_minutes} and {map} where wanted."""
    head, line, text = path.read_text(encoding='utf-8-sig').partition('\n---\n')
    need(line and head.startswith('needs:') and '\n' not in head and text.strip(), f'objective {path.name} must start with "needs: ..." and a line ---')
    names_in(text, f'objective {path.name}')
    return head[6:].split(), text


def names_in(text, what):
    unknown = set(re.findall(r'\{(\w*)\}', text)) - {'game_seconds', 'tokens', 'wall_minutes', 'map'}
    need(not unknown, f'{what}: unknown {sorted(unknown)}')


def prompt_file(path):
    need(path.is_file() and path.stat().st_size <= 4 * PROMPT, f'the prompt file is missing or too long: {path.name}')
    try:
        return path.read_text(encoding='utf-8-sig')
    except ValueError:
        raise Invalid(f'the prompt file is not UTF-8: {path.name}') from None


def custom_prompt(asked, objective, rules):
    """The text of the operator, or None for the official one. Its numbers come from the settings, like those of the official text."""
    if asked is None:
        return None
    text = asked.replace('\r\n', '\n').strip()
    need(rules, 'only an objective with an evaluation can have another prompt')
    need(0 < len(text) <= PROMPT, f'the prompt must have 1 to {PROMPT} characters')
    names_in(text, 'the prompt')
    return None if text == load_objective(objective)[1].strip() else text


def evaluation_of(objective, want, profile, save):
    """(the rules, their file), or (None, None) for an objective that the operator judges"""
    path, name = objective.with_suffix('.json'), objective.stem
    ends = 'surrender' in profile['tools']
    if not path.is_file():
        need(not ends, f'profile {profile["name"]} is only for objectives with an evaluation')
        return None, None
    rules = load(path, 'evaluation')
    fields(rules, EVALUATION, f'evaluation {name}')
    need(rules['evaluator'] == 'barracks' and rules['cots'] > 0 and 0 <= rules['warmup_seconds'] <= 600, f'evaluation {name}: a value is out of range')
    need(ends, f'objective {name} needs a profile with surrender')
    need(want['web'] == rules['web'], f'objective {name} needs web = {json.dumps(rules["web"])}, because its text says so')
    need(save['duplicants'] == rules['duplicants'], f'objective {name} needs a save with {rules["duplicants"]} duplicants')
    need(save.get('seed'), f'objective {name} needs a save with its seed. Register it with agent/saves.py')
    return rules, path


def save_list(library):
    """saves.json is local and not in git, see saves.example.json. The offline tests name their own list for the default library."""
    return Path(library == RUNNER and os.environ.get('ONI_BENCH_SAVES') or library / 'saves.json')


def settings_of(config, sets):
    """The config with its based_on configs under it and --set over it, and the files it came from."""
    if config.endswith('.json'):
        path = inside(Path(config))
        need(path.parent.name == 'configs', 'a config file must be in the configs folder of a library')
    else:
        need(re.fullmatch(NAME, config), f'bad config name: {config}')
        path = RUNNER / 'configs' / f'{config}.json'
    asked, sources = dict(sets), []
    while True:
        raw = load(path, 'config')
        need(path not in sources, f'config {path.stem} is based on itself')
        sources.append(path)
        base = raw.pop('based_on', None)
        need(set(raw) <= {*KEYS, 'agent'}, f'config {path.stem}: unknown {sorted(set(raw) - set(KEYS))}')
        asked = {**raw, **asked}
        if base is None:
            break
        need(isinstance(base, str) and re.fullmatch(NAME, base), f'config {path.stem}: bad based_on')
        path = path.with_name(f'{base}.json')
    agent = asked.pop('agent', AGENTS[0])
    need(agent in AGENTS, f'agent must be one of {", ".join(AGENTS)}')
    fields(asked, KEYS, f'config {sources[0].stem}')
    for key, (low, high) in RANGES.items():
        need(low <= asked[key] <= high, f'{key} must be {low} to {high}, not {asked[key]}')
    for key in 'profile', 'objective', 'save':
        need(re.fullmatch(NAME, asked[key]), f'bad {key} name: {asked[key]}')
    return dict({k: asked[k] for k in KEYS}, **(dict(agent=agent) if agent != AGENTS[0] else {})), sources


def resolve(config=DEFAULT, sets=None):
    sets = dict(sets or {})
    asked = sets.pop('prompt', None)
    want, sources = settings_of(config, sets)
    library = sources[0].parent.parent

    file = library / 'profiles' / f'{want["profile"]}.json'
    profile = load(file, 'profile')
    rehearsal, answer = profile.pop('rehearsal', None), profile.pop('answer_tokens', None)
    need(answer is None or type(answer) is int and 1000 <= answer <= 1000000, f'profile {file.stem}: answer_tokens must be 1000 to 1000000')
    fields(profile, PROFILE, f'profile {file.stem}')
    need(profile['name'] == file.stem, f'profile {file.name} calls itself {profile["name"]}')
    need(re.fullmatch('[a-z][a-z0-9_]{0,20}', profile['server_name']), f'profile {file.stem}: bad server_name')
    server, uses = inside(library / profile['server']), [inside(library / str(u)) for u in profile['uses']]
    script = inside(library / str(rehearsal)) if rehearsal is not None else None
    tools, actual = profile['tools'], tools_of(server)
    need(tools and actual and all(isinstance(t, str) for t in tools) and sorted(tools) == sorted(actual),
         f'profile {file.stem} promises the tools {tools}, but its server offers {actual}')

    objective = inside(library / 'objectives' / f'{want["objective"]}.txt')
    lacking = sorted(set(load_objective(objective)[0]) - set(tools))
    need(not lacking, f'objective {want["objective"]} needs tools that profile {file.stem} does not have: {lacking}')

    saves = load(save_list(library), 'save list')
    need(want['save'] in saves, f'unknown save: {want["save"]}')
    save = saves[want['save']]
    fields(save, dict(path=str, sha256=str, duplicants=int, **({'seed': str} if isinstance(save, dict) and 'seed' in save else {})), f'save {want["save"]}')        # seed: see saves.py
    start = inside(PROJECT / save['path'])
    need(start.suffix == '.sav' and digest(start) == save['sha256'], f'save {want["save"]} is not the listed file')
    rules, judge = evaluation_of(objective, want, profile, save)
    need(rules or 'agent' not in want, 'only an objective with an evaluation can be played by another agent than Codex')
    text = custom_prompt(asked, objective, rules)
    check_model(want)

    files = [*sources, file, server, *uses, *([script] if script else []), objective, save_list(library).resolve(), *(inside(PROJECT / f) for f in ALWAYS), *([judge, *(inside(PROJECT / f) for f in JUDGED)] if rules else [])]
    out = dict(runner=VERSION, config=sources[0].stem, overrides=sets, settings=want,
               profile=dict(profile, server=relative(server), uses=[relative(u) for u in uses], rehearsal=relative(script) if script else None,
                            **(dict(answer_tokens=answer) if answer else {})),
               objective=relative(objective), save=save, **(dict(evaluation=rules) if rules else {}), **(dict(prompt=text) if text else {}), files={relative(f): digest(f) for f in files})
    return dict(out, id=identity(out))


def identity(run):
    return hashlib.sha256(json.dumps({k: v for k, v in run.items() if k != 'id'}, sort_keys=True).encode()).hexdigest()


def of_session(folder):
    """The settings this run was started with. Refuses if they or any file they name changed since."""
    run = load(Path(folder) / 'config.json', 'saved config of the session')
    need(run.get('id') == identity(run), 'the saved config of the session was changed')
    changed = [f for f, value in run['files'].items() if not (PROJECT / f).is_file() or digest(PROJECT / f) != value]
    need(not changed, f'changed since the run started: {changed}')
    return run


def main(argv):
    rest, config, sets = options(argv)
    if rest == ['list']:
        for kind in 'configs', 'profiles', 'objectives':
            print(f'{kind}:', *sorted(p.stem for p in (RUNNER / kind).iterdir()))
        print('saves:', *load(save_list(RUNNER), 'save list'))
        print('default config:', DEFAULT)
        return
    need(rest == ['show'], 'use list or show')
    print(json.dumps(resolve(config, sets), indent=2))


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Invalid as problem:
        print('INVALID', problem, file=sys.stderr)
        sys.exit(2)
