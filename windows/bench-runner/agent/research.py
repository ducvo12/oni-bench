"""The answers of get_research and set_research, from one reading of the game each. The contract is research/mcp-design.md.

The game side (game/ResearchReader.cs) reads the whole research tree, which the player can see from the start, with the points of every technology and the
queue. This module validates a request, chooses the rows and gives every type of research its columns. Names are the only keys, so nothing here takes an ID
or is remembered.
"""
import base64
import re

from map_boards import Refused, number, rounded
from orders import plain

SCOPES = ['current', 'open', 'locked', 'completed', 'all']
SELECTORS = dict(branches='research branch', technologies='technology', unlocks='thing that a technology unlocks')
# The columns by the game's own keys for the types of research. The installed game has no type called Materials Study. Its Materials Study Terminal makes
# Applied Sciences Research, so the approved materials_ columns stay null. The two types that the approved table does not have get columns of their own
# after it, in a colony where a technology needs them, so that no cost is hidden or under a wrong name.
TYPES = dict(basic='novice', advanced='advanced', materials='materials', nuclear='applied')
MORE = dict(space='interstellar', orbital='data_analysis')
FIELDS = ['name', 'category', 'tier', 'state', 'requires', 'unlocks', *(f'{t}_{side}' for t in TYPES.values() for side in ('required', 'completed'))]
LONGEST = 200           # characters of a name

DESCRIPTION = '\n\n'.join([
    'Shows the research of the colony. Names are the keys everywhere: of technologies, prerequisites and the queue. There are no IDs. Upper and lower case and spaces make no difference in a request.',
    '`current` is the technology that is being researched or null, and `queue` lists everything that is queued in the order of the work, with the current one first. `missing_research_building` is a building that the '
    'current one needs and the colony does not have, or null. These three never depend on the filters.',
    '`technologies` has one row per technology: `name`, `category` (the research branch), `tier`, `state` (open, locked behind an unfinished prerequisite, or completed), `requires` (its direct prerequisites) and `unlocks`. '
    'A building is there by its name, such as "Manual Generator". Without the spaces that is its `type` in get_buildable.',
    'Then come the research points that it needs and has, as a pair of columns for each type of research: novice_, advanced_, materials_ and applied_, each with required and completed. A pair is null when the technology does not need '
    'that type. novice_ is Novice Research, advanced_ is Advanced Research and applied_ is Applied Sciences Research, which the Materials Study Terminal makes. This game has no type of its own for materials_, so that pair is always '
    'null. In a colony whose technologies need Data Analysis Research or Interstellar Research, there are also data_analysis_ or interstellar_ columns at the end.',
    'By default, the table has what is queued, in that order. `scope` changes that: open, locked, completed or all, from branch to branch and by tier. A technology in the queue is also open or locked, so current overlaps with these.',
    '`branches`, `technologies` and `unlocks` choose rows by exact names. A technology that any of them names is included, once. For example, {"branches":["Food"],"unlocks":["Electrolyzer"]}. With any of them the whole tree is searched, '
    'unless you also set `scope`, which then restricts all of them. An unknown name makes the whole call an error. The table is left out when it has no rows.',
    'Choose what to research with set_research.'])

SET = '\n\n'.join([
    'Chooses the technology to research, by its name from get_research, for example {"name":"Basic Farming"}. The game queues it with all its unfinished prerequisites. This replaces the queue. Points that a technology already has stay.',
    'The answer is {"accepted":true}, or {"accepted":false} for a technology that is already completed, which changes nothing. A locked technology is accepted. See the new queue with get_research. An unknown name is an error.'])


def names(what):
    return dict(type='array', minItems=1, items=dict(type='string'), description=what)


TOOLS = [
    dict(name='get_research', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
        scope=dict(type='string', enum=SCOPES, description='Which technologies the table can have. Default current, or all with any other parameter.'),
        branches=names('Research branches, such as "Food".'),
        technologies=names('Technologies, such as "Basic Farming".'),
        unlocks=names('Things that a technology unlocks, such as "Electrolyzer".')))),
    dict(name='set_research', description=SET, inputSchema=dict(type='object', additionalProperties=False, required=['name'], properties=dict(
        name=dict(type='string', description='The name of the technology.'))))]


def settle(name, given):
    """The scope and the selectors that are used, or the name."""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if name == 'set_research':
        if not isinstance(given.get('name'), str) or not given['name'].strip():
            raise Refused('name is required and must be the name of a technology.')
        if len(given['name']) > LONGEST:
            raise no(given['name'], 'technologies')
        return given['name']
    for key in SELECTORS:
        if key in given and (not isinstance(given[key], list) or not given[key] or not all(isinstance(n, str) for n in given[key])):
            raise Refused(f'{key} must be a list with at least one name.')
    wanted = {key: given[key] for key in SELECTORS if key in given}
    scope = given.get('scope', 'all' if wanted else 'current')
    if not isinstance(scope, str) or scope not in SCOPES:
        raise Refused(f'scope must be one of {", ".join(SCOPES)}.')
    return scope, wanted


def no(name, what):
    return Refused(f'{name[:60]!r} is not a {SELECTORS[what]}.')


def call(name, wanted):
    """The numbered call to the game side."""
    if name == 'get_research':
        return 'get_research|all'
    line = 'set_research|' + base64.urlsafe_b64encode(wanted.encode('utf-8', 'replace')).decode().rstrip('=')
    assert re.fullmatch(r'set_research\|[A-Za-z0-9_-]+', line)
    return line


def points(tech, columns):
    """Required and completed for every type that has columns. A type that is not known here is a fault, not a missing cost."""
    if set(tech['points']) - set(columns):
        raise ValueError('a type of research without columns')
    return [None if type_ not in tech['points'] else number(rounded(tech['points'][type_][side], '0.01')) for type_ in columns for side in (0, 1)]


def render(wanted, seen):
    scope, selectors = wanted
    everything = seen['technologies']
    if scope == 'current':
        by_name = {t['name']: t for t in everything}
        rows = [by_name[name] for name in seen['queue']]
    else:
        rows = [t for t in everything if scope in ('all', t['state'])]
    if selectors:
        has = dict(branches=lambda t: {plain(t['category'])}, technologies=lambda t: {plain(t['name'])}, unlocks=lambda t: {plain(u) for u in t['unlocks']})
        for key, chosen in selectors.items():
            there = set().union(*map(has[key], everything))
            for name in chosen:
                if plain(name) not in there:
                    raise no(name, key)
        chosen = {key: set(map(plain, wanted)) for key, wanted in selectors.items()}
        rows = [t for t in rows if any(chosen[key] & has[key](t) for key in chosen)]
    more = {k: v for k, v in MORE.items() if any(k in t['points'] for t in everything)}
    body = dict(current=seen['current'], queue=seen['queue'], missing_research_building=seen['missing'])
    if rows:
        body['technologies'] = dict(fields=[*FIELDS, *(f'{t}_{side}' for t in more.values() for side in ('required', 'completed'))], rows=[
            [*(t[k] for k in FIELDS[:6]), *points(t, [*TYPES, *more])] for t in rows])
    return body


def answer(name, seen):
    """What set_research says"""
    if seen['accepted'] is None:
        raise no(name, 'technologies')
    return dict(accepted=seen['accepted'])
