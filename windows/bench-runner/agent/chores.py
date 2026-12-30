"""The answers of get_chore_priorities and set_chore_priority, from one call to the game each. The contract is research/mcp-design.md.

The game side (game/ChoreReader.cs) reads the rows and columns of the Priorities screen and changes single levels as a click there does. It also knows the names of the
categories, so it is asked even if no ID can lead to anybody. The levels have nothing to do with the priorities of orders.
"""
import base64

from map_boards import Refused
from orders import plain, some

LONGEST = 200           # characters of a name
LEVELS = range(6)
REASONS = 'object_unavailable', 'not_duplicant', 'not_adjustable', 'incapable'

SCALE = '0 not allowed, 1 very low, 2 low, 3 standard, 4 high, 5 very high'
WHO = '`object_unavailable`: unknown, dead, gone or cannot be seen, `not_duplicant`'
DESCRIPTION = '\n\n'.join([
    'Shows how willing each duplicant is to do each kind of errand, as the Priorities screen of the game does, for the whole colony or only for `ids`. An abbreviated answer: '
    '{"priorities":{"fields":["id","name","Digging","Cooking"],"rows":[[42,"Meep",5,0],[57,"Ada",3,null]]}}.',
    f'After `id` and `name` there is a column for every category of the screen, in its order. The levels are {SCALE}. 0 is the choice of the player and can be changed. null means that a trait makes the duplicant incapable of these errands, which nothing here can change. '
    'A duplicant looks for errands in the categories with a higher level first, and only then at the priorities of the orders (1–9 and "!"), which are something else and which `set_priority` changes.',
    f'The rows are in the order of the screen without sorting. A duplicant inside something, such as a rocket capsule, has a row too, with an own ID while it is there. With `ids`, those without a row are in `errors`: {WHO}. Use `set_chore_priority` to change levels. '
    'This moves no view and takes no game time.'])
CHANGE = '\n\n'.join([
    'Sets how willing duplicants are to do kinds of errands, for example {"ids":[42,57],"priorities":{"Digging":5,"Building":4,"Cooking":0}}. Every duplicant in `ids` gets all these levels. Categories that you leave out stay as they are.',
    f'The names are the columns of `get_chore_priorities`. Upper and lower case and spaces make no difference. The levels are {SCALE}. They are not the priorities of orders: "!" and 6–9 do not exist here, there is no default, and no order changes.',
    'The answer counts pairs of a duplicant and a category, for example {"changed":5,"unchanged":1}. Those in `unchanged` had the level already. If something fails, the rest is changed anyway, and `errors` has a row for each failure. `category` is null if it is about the duplicant and so about all its categories:\n'
    f'- {WHO}: this ID leads to no duplicant.\n'
    '- `not_adjustable`: the duplicant is inside something, such as a rocket capsule, and the game changes nothing until it is out.\n'
    '- `incapable`: a trait rules out this category. Also 0 is refused then.',
    'An invalid request or an unknown category returns an error and changes nothing. A duplicant can finish the errand that it has begun before the levels count. This moves no view and takes no game time.'])

TOOLS = [
    dict(name='get_chore_priorities', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
        ids=some(dict(type='integer'), 'IDs of duplicants. Omit it for everybody.')))),
    dict(name='set_chore_priority', description=CHANGE, inputSchema=dict(type='object', additionalProperties=False, required=['ids', 'priorities'], properties=dict(
        ids=some(dict(type='integer'), 'IDs of duplicants.'),
        priorities=dict(type='object', minProperties=1, additionalProperties=dict(type='integer', minimum=0, maximum=5), description=f'Levels by category, such as {{"Digging":5}}: {SCALE}.'))))]


def settle(name, given):
    """dict(ids: without repeats or None for all, and for set_chore_priority priorities: a list of name and level)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    change = name == 'set_chore_priority'
    if (change or 'ids' in given) and (not isinstance(given.get('ids'), list) or not given['ids'] or not all(type(n) is int for n in given['ids'])):
        raise Refused('ids must be a list with at least one integer.')
    wanted = dict(ids=list(dict.fromkeys(given['ids'])) if 'ids' in given else None)
    if not change:
        return wanted
    levels = given.get('priorities')
    if not isinstance(levels, dict) or not levels:
        raise Refused('priorities must be an object with at least one category, for example {"Digging":5}.')
    seen = {}
    for category, level in levels.items():
        short = plain(category)
        if not short or len(category) > LONGEST:
            raise Refused(f'There is no category {category[:60]!r}.')
        if short in seen:
            raise Refused(f'{category!r} and {seen[short]!r} are the same category.')
        seen[short] = category
        if type(level) is not int or level not in LEVELS:
            raise Refused(f'The level of {category!r} must be an integer from 0 to 5.')
    return dict(wanted, priorities=list(levels.items()))


def call(name, wanted, known):
    """The numbered call to the game side"""
    keys = {number: key for key, number in known.items()}
    who = 'all' if wanted['ids'] is None else ','.join(keys[n] for n in wanted['ids'] if n in keys) or 'none'
    if name == 'get_chore_priorities':
        return f'{name}|{who}'
    return f'{name}|{who}|' + ','.join(f'{base64.urlsafe_b64encode(c.encode("utf-8", "replace")).decode().rstrip("=")}={level}' for c, level in wanted['priorities'])


def failures(wanted, known, found, width):
    """The errors by ID, in the order of the request. found: the lists of the game side, each with its key first, width: how many other values a row has."""
    numbers = {}
    for key, *why in found:
        numbers.setdefault(known[key], []).append(why)
    there = set(known.values())
    rows = [[n, *why] for n in wanted['ids'] or [] for why in (numbers.get(n, []) if n in there else [[None] * (width - 1) + [REASONS[0]]])]
    if not set(numbers) <= set(wanted['ids'] or []) or not all(len(r) == width + 1 and r[-1] in REASONS for r in rows):
        raise ValueError('the game side answered something else')
    return rows


def render(wanted, seen, ids):
    """ids: map_boards.Ids. Everybody in the answer gets a number."""
    people, categories = seen['rows'], seen['categories']
    if not all(len(p['levels']) == len(categories) and all(v is None or type(v) is int and v in LEVELS for v in p['levels']) for p in people) or len(set(map(plain, categories))) != len(categories):
        raise ValueError('the game side answered something else')
    errors = failures(wanted, ids.known, seen['errors'], 1)
    if wanted['ids'] is not None and len(people) + len(errors) != len(wanted['ids']):
        raise ValueError('the game side left out somebody')
    ids.give(p['key'] for p in people)
    body = dict(priorities=dict(fields=['id', 'name', *categories], rows=[[ids[p], p['name'], *p['levels']] for p in people]))
    if errors:
        body['errors'] = dict(fields=['id', 'reason'], rows=errors)
    return body


def answer(wanted, seen, known):
    """What set_chore_priority says"""
    if 'unknown' in seen:
        raise Refused(f'There is no category {seen["unknown"][0][:60]!r}. The categories are {", ".join(seen["categories"])}.')
    errors = failures(wanted, known, seen['errors'], 2)
    each = len(wanted['priorities'])
    if not all(type(seen[k]) is int and seen[k] >= 0 for k in ('changed', 'unchanged')) or seen['changed'] + seen['unchanged'] + sum(1 if e[1] else each for e in errors) != each * len(wanted['ids']):
        raise ValueError('the game side left out something')
    body = dict(changed=seen['changed'], unchanged=seen['unchanged'])
    if errors:
        body['errors'] = dict(fields=['id', 'category', 'reason'], rows=errors)
    return body
