"""The answers of get_skills and learn_skill, from one reading of the game each. The contract is research/mcp-design.md.

The game side (game/SkillReader.cs) reads the whole skill tree of every duplicant that is asked for, as the Skills screen shows it. This module validates a
request, chooses the skills and gives each duplicant a table. learn_skill passes one purchase on, and the game side decides about it.
"""
import base64
import re

from configuration import Refusal
import inspection
from inspection import wrong
from orders import plain

SCOPES = dict(all=('mastered', 'granted', 'available', 'locked'), mastered=('mastered', 'granted'), available=('available',), locked=('locked',))
FIELDS = ['skill', 'group', 'tier', 'prerequisites', 'benefits', 'morale_cost', 'interested', 'status', 'reason']
SELECTORS = dict(skills='skill', groups='group')
LONGEST = 200           # characters of a name

WHO = '`object_unavailable` for one that is unknown, dead, gone or cannot be seen, `not_duplicant`, or `bionic_not_supported`, because the skills of Bionic Duplicants are not covered yet'
DESCRIPTION = '\n\n'.join([
    'Shows the skills of duplicants, by their IDs from other tools, for example {"ids":[12,17],"groups":["Digging"]}. `ids` is always needed. Each duplicant is an entry in `duplicants` with `id`, `name`, unspent skill `points`, '
    '`morale`, `morale_required` and an own table `skills`.',
    'The table has the whole skill tree unless you choose. `skills` and `groups` take exact names. A skill that either of them names is included, once. `scope` then keeps only some of these: mastered (also granted ones, which the duplicant did not have to learn), available '
    '(can be learned right now) or locked (all others). Upper and lower case and spaces make no difference. A name that does not exist is an error. The table stays empty if nothing fits.',
    'Every row has the `skill`, its `group`, `tier` (0 is the first column of the Skills screen), `prerequisites` (skills that must be learned first), `benefits`, `morale_cost` (what it adds to `morale_required`, 0 if it is granted) and '
    '`interested` (true if the duplicant gets a morale bonus for skills of this group). `status` is mastered, granted, available or locked, and `reason` is what the game says about a locked one, or null. It gives one reason at a time: '
    'a trait before a missing prerequisite before missing points.',
    f'An ID without skills to show is a row in `errors`: {WHO}. The others are still returned. An invalid request returns only an error: `empty_targets`, `invalid_id`, `invalid_skill`, `invalid_group`, `invalid_scope` or `invalid_parameter`.'])
LEARN = '\n\n'.join([
    'Lets one duplicant learn one skill for one skill point, for example {"id":12,"skill":"Hard Digging"}. The answer is {"accepted":true,"points_remaining":1}. No tool undoes it. Prerequisites are not bought with it, so '
    'learn them first, each with its own call. A skill can also be learned if the duplicant needs more morale than it has afterwards. That causes stress, so compare `morale`, `morale_required` and `morale_cost` in get_skills.',
    f'After these errors nothing has changed: {WHO}. `invalid_skill` for an unknown name, `already_learned`, `prevented_by_trait`, `missing_prerequisite`, `insufficient_points`, `skill_unavailable` or `invalid_parameter`. '
    '`message` has the reason of the game.'])


def names(what):
    return dict(type='array', minItems=1, items=dict(type='string'), description=what)


TOOLS = [
    dict(name='get_skills', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['ids'], properties=dict(
        ids=dict(type='array', minItems=1, items=dict(type='integer', minimum=1), description='IDs of duplicants.'),
        skills=names('Skills, such as "Hard Digging".'), groups=names('Groups of skills, such as "Digging".'),
        scope=dict(type='string', enum=list(SCOPES), description='Which of these skills to return. Default all.')))),
    dict(name='learn_skill', description=LEARN, inputSchema=dict(type='object', additionalProperties=False, required=['id', 'skill'], properties=dict(
        id=dict(type='integer', minimum=1, description='The ID of a duplicant.'), skill=dict(type='string', description='The name of the skill.'))))]


def settle(name, given):
    """The arguments, complete. Nothing has been looked up yet."""
    if not isinstance(given, dict):
        raise wrong('invalid_parameter', 'The arguments must be an object.')
    unknown = sorted(set(given) - set(next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']))
    if unknown:
        raise wrong('invalid_parameter', f'Unknown parameter {unknown[0][:60]!r}.')
    if name == 'learn_skill':
        if type(given.get('id')) is not int:
            raise wrong('invalid_parameter', 'id must be the integer ID of one duplicant.')
        if not isinstance(given.get('skill'), str):
            raise wrong('invalid_parameter', 'skill must be the name of one skill.')
        if not given['skill'].strip() or len(given['skill']) > LONGEST:
            raise no(given['skill'], 'skills')
        return given
    ids = inspection.settle('inspect_dupe', {k: v for k, v in given.items() if k == 'ids'})['ids']
    for key in SELECTORS:
        if key in given and (not isinstance(given[key], list) or not given[key] or not all(isinstance(n, str) for n in given[key])):
            raise wrong('invalid_parameter', f'{key} must be a list with at least one name.')
    scope = given.get('scope', 'all')
    if not isinstance(scope, str) or scope not in SCOPES:
        raise wrong('invalid_scope', f'scope must be one of {", ".join(SCOPES)}.')
    return dict(ids=ids, scope=scope, selectors={key: given[key] for key in SELECTORS if key in given})


def no(name, what):
    return wrong(f'invalid_{SELECTORS[what]}', f'There is no {SELECTORS[what]} {name[:60]!r}.')


def call(name, wanted, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs."""
    keys = {number: key for key, number in known.items()}
    if name == 'get_skills':
        own = [keys[n] for n in wanted['ids'] if n in keys]
        line = f'get_skills|{",".join(own)}' if own else None
    elif wanted['id'] not in keys:
        raise wrong('object_unavailable')
    else:
        line = f'learn_skill|{keys[wanted["id"]]}|{base64.urlsafe_b64encode(wanted["skill"].encode("utf-8", "replace")).decode().rstrip("=")}'
    assert not line or re.fullmatch(r'(get_skills\|(o-?[0-9]+(g[0-9]+)?(:[a-z0-9:]*)?,?)+|learn_skill\|o-?[0-9]+(g[0-9]+)?(:[a-z0-9:]*)?\|[A-Za-z0-9_-]+)', line)
    return line


def render(wanted, seen, known):
    """seen: what the game side answered, or None if there was nothing to ask."""
    seen = seen or dict(duplicants=[], errors=[])
    chosen = {key: {plain(n): n for n in given} for key, given in wanted['selectors'].items()}
    if seen['duplicants']:              # without anybody there is no tree to look a name up in
        for key, column in SELECTORS.items():
            there = {plain(s[column]) for d in seen['duplicants'] for s in d['skills']}
            for short, name in chosen.get(key, {}).items():
                if short not in there:
                    raise no(name, key)

    def fits(s):
        return s['status'] in SCOPES[wanted['scope']] and (not chosen or any(plain(s[SELECTORS[key]]) in chosen[key] for key in chosen))
    found, why = {known[d['key']]: d for d in seen['duplicants']}, {known[e['key']]: e['error'] for e in seen['errors']}
    body = dict(duplicants=[dict(id=n, name=d['name'], points=d['points'], morale=whole(d['morale']), morale_required=whole(d['required']), skills=dict(fields=FIELDS, rows=[
        [*(s[k] for k in FIELDS[:5]), s['cost'], *(s[k] for k in FIELDS[6:])] for s in d['skills'] if fits(s)])) for n, d in ((n, found[n]) for n in wanted['ids'] if n in found)])
    errors = [[n, why.get(n, 'object_unavailable')] for n in wanted['ids'] if n not in found]
    if errors:
        body['errors'] = dict(fields=['id', 'error'], rows=errors)
    return body


def whole(value):
    return int(value) if value is not None and value == int(value) else value


def answer(wanted, seen):
    """What learn_skill says"""
    if 'error' in seen:
        if seen['error'] == 'invalid_skill':
            raise no(wanted['skill'], 'skills')
        raise Refusal({k: v for k, v in seen.items() if v is not None})
    return dict(accepted=seen['accepted'], points_remaining=seen['points'])
