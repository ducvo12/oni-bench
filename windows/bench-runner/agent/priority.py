"""The answer of set_priority in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/PriorityOrder.cs) finds the objects by the rules of the map and sets their priority as the player's tool does. It counts each priority of the game
once, however many of the IDs lead to it, and says why single IDs failed.
"""
import dig
from map_boards import Refused
from orders import some

FILTERS = ['construction', 'digging', 'cleaning', 'duties']      # the menu of the game's tool, and PriorityOrder.cs
AREA = ['x', 'y', 'w', 'h', 'world', 'filters']
COUNTS = ['changed', 'unchanged']
REASONS = 'object_unavailable', 'not_prioritizable'

DESCRIPTION = '\n\n'.join([
    'Sets the priority of errands, chosen by a rectangle or by IDs. `priority` is required: 1–9, or "!" for Yellow Alert. Give either `x` and `y` or `ids`, never both.',
    '**The game keeps one priority for each object.** All errands there share it: running a machine, its deliveries and repair, and also its deconstruction. So an order and its building are one setting. A farm plot and its plant are one too. '
    'A blueprint, a tile to dig and a tile to mop have their own. The move_to orders for one destination share one. A blueprint passes a new priority on to the digs that it needs.',
    '**Rectangle:** it starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":10,"h":-3,"filters":["digging"],"priority":7} covers x 100–109 and y 96–98. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. An object is taken as a whole if any revealed tile of it is inside. What has no priority to set is skipped.',
    '`filters` are those of the game\'s priority tool. An object counts if it is in one of them. Without `filters` all count:\n'
    '- `construction`: blueprints, and buildings that are marked for deconstruction.\n'
    '- `digging`: tiles to dig.\n'
    '- `cleaning`: items to sweep, tiles to mop, and storage bins.\n'
    '- `duties`: everything else, such as machines, doors, farm plots, wild plants, critters to wrangle or attack, and destinations of move_to.\n'
    'For a finer choice, take the IDs from `get_orders`.',
    '**IDs:** `ids` are IDs of buildings and orders, also mixed, in any viewable worlds, for example {"ids":[42,57,83],"priority":8}. IDs of other objects with a priority work too. Do not add `x`, `y`, `w`, `h`, `world` or `filters`.',
    'The answer repeats `priority` and counts settings, not IDs:\n'
    '- `changed`: have the new priority now, and had another.\n'
    '- `unchanged`: had it already.\n'
    'With `ids` the others are set even if some fail, and `errors` has a row for each one that failed: `object_unavailable` if there is no such object or order that you can see now, `not_prioritizable` if the game has no priority to set there now, '
    'for example at a wall tile without an order, or for an order that nobody has to carry out.',
    'A setting stays with a building after its errands are done. Work that nobody can reach counts too, without a warning. The priorities of duplicants for kinds of errands are something else and do not change. '
    '`incomplete` true means that something could not be read, so an object may have been missed. An invalid request or an unavailable world returns an error and changes nothing.'])

TOOL = dict(name='set_priority', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['priority'], properties=dict(
    priority=dict(enum=[*range(1, 10), '!'], description='1–9, or "!" for Yellow Alert. There is no default here.'),
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    filters=some(dict(type='string', enum=FILTERS), 'Only what the game\'s priority tool has in one of these filters.'),
    ids=some(dict(type='integer'), 'IDs of buildings and orders, instead of a rectangle.'))))


def settle(given):
    """dict(priority, and ids without repeats, or world: that or None for the current one, area: left, bottom, right, top, and filters: a list or None)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {*AREA, 'ids', 'priority'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'priority' not in given:
        raise Refused('Give priority: 1–9 or "!".')
    if 'ids' in given:
        other = next((k for k in AREA if k in given), None)
        if other:
            raise Refused(f'Give either x and y or ids. {other} does not go with ids.')
        if not isinstance(given['ids'], list) or not given['ids'] or not all(type(n) is int for n in given['ids']):
            raise Refused('ids must be a list with at least one integer.')
        *_, priority = dig.settle(dict(x=0, y=0, priority=given['priority']))
        return dict(ids=list(dict.fromkeys(given['ids'])), priority=priority)
    if not {'x', 'y'} <= set(given):
        raise Refused('Give x and y for a rectangle, or ids.')
    world, *area, priority = dig.settle({k: v for k, v in given.items() if k != 'filters'})
    filters = given.get('filters')
    if 'filters' in given:
        if not isinstance(filters, list) or not filters:
            raise Refused('filters must be a list with at least one value.')
        if not all(isinstance(f, str) and f in FILTERS for f in filters):
            raise Refused(f'The filters are {", ".join(FILTERS)}.')
        filters = [f for f in FILTERS if f in filters]
    return dict(world=world, area=area, filters=filters, priority=priority)


def call(wanted, world, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. world is the current one, known the IDs of the run by key."""
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        own = [keys[n] for n in wanted['ids'] if n in keys]
        return f'prioritize_ids|{";".join(own)}|{wanted["priority"]}' if own else None
    line = dig.call(world if wanted['world'] is None else wanted['world'], *wanted['area'], wanted['priority'])
    where, _, priority = line.removeprefix('dig_area').rpartition('|')
    return f'prioritize_area{where}|{",".join(wanted["filters"] or ["-"])}|{priority}'


def render(wanted, seen, known):
    seen = seen or dict.fromkeys(COUNTS, 0) | dict(refused=[], faults=[])
    refused = dict(seen['refused'])
    if not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS) or not set(refused.values()) <= set(REASONS):
        raise ValueError('the game side answered something else')
    body = {k: seen[k] for k in COUNTS} | dict(priority=wanted['priority'])
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        rows = [[n, REASONS[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
        good = len(wanted['ids']) - len(rows)
        if not min(good, 1) <= body['changed'] + body['unchanged'] <= good:         # several IDs can lead to one setting
            raise ValueError('the game side left out an ID')
        if rows:
            body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
