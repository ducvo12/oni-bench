"""The answer of sweep in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/SweepOrder.cs) finds loose items by the rules of the map and marks them as the player's tool does. It returns only counts and why single IDs failed.
No order gets an ID here: get_orders and get_map give them when they show the orders.
"""
import dig
from map_boards import Refused
from orders import some

AREA = ['x', 'y', 'w', 'h', 'world']
COUNTS = ['marked', 'already_marked']
REASONS = 'object_unavailable', 'not_sweepable'

DESCRIPTION = '\n\n'.join([
    'Marks loose items for sweeping, chosen by a rectangle or by their IDs: a duplicant is to bring them to a storage later. Give either `x` and `y` or `ids`, never both.',
    '**Rectangle:** it starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":12,"h":4,"priority":7} covers x 100–111 and y 98–101. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. All items there are marked, whatever the material, also several on one tile. What cannot be swept, such as a critter, is left out.',
    '**IDs:** `ids` are IDs of loose items, from get_map, find, inspect_cell or inspect_id, in any viewable worlds, for example {"ids":[42,57,83],"priority":8}. The ID of an order is no item ID. Do not add `x`, `y`, `w`, `h` or `world`.',
    '`priority` is that of all chosen items, 5 if you omit it. Items that are marked already get it too, whatever they had.',
    'The answer has numbers of items, for example {"marked":14,"already_marked":3}:\n'
    '- `marked`: got a sweep order now.\n'
    '- `already_marked`: had one. It keeps its ID and gets the priority of this call.\n'
    'With `ids` the others are marked even if some fail, and `errors` has a row for each one that failed, with `not_sweepable`: the game does not let the player sweep it, or `object_unavailable`: there is no such loose item that you can see.',
    'The game chooses the storage. Items without a storage that takes them, and those that nobody can reach, are marked too, without a warning. Use `get_orders` for the orders themselves and `cancel` with their IDs to take them back. '
    '`incomplete` true means that something could not be read, so an item may have been missed. An invalid request or an unavailable world returns an error and orders nothing.'])

TOOL = dict(name='sweep', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    ids=some(dict(type='integer'), 'IDs of loose items, instead of a rectangle.'),
    priority=dig.PRIORITY)))


def settle(given):
    """dict(priority, and ids without repeats, or world: that or None for the current one, and area: left, bottom, right, top)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {*AREA, 'ids', 'priority'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'ids' in given:
        other = next((k for k in AREA if k in given), None)
        if other:
            raise Refused(f'Give either x and y or ids. {other} does not go with ids.')
        if not isinstance(given['ids'], list) or not given['ids'] or not all(type(n) is int for n in given['ids']):
            raise Refused('ids must be a list with at least one integer.')
        *_, priority = dig.settle(dict(x=0, y=0, **{k: v for k, v in given.items() if k == 'priority'}))
        return dict(ids=list(dict.fromkeys(given['ids'])), priority=priority)
    if not {'x', 'y'} <= set(given):
        raise Refused('Give x and y for a rectangle, or ids.')
    world, *area, priority = dig.settle(given)
    return dict(world=world, area=area, priority=priority)


def call(wanted, world, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. world is the current one, known the IDs of the run by key."""
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        own = [keys[n] for n in wanted['ids'] if n in keys]
        return f'sweep_ids|{";".join(own)}|{wanted["priority"]}' if own else None
    line = dig.call(world if wanted['world'] is None else wanted['world'], *wanted['area'], wanted['priority'])
    return 'sweep_area' + line.removeprefix('dig_area')


def render(wanted, seen, known):
    seen = seen or dict.fromkeys(COUNTS, 0) | dict(refused=[], faults=[])
    refused = dict(seen['refused'])
    if not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS) or not set(refused.values()) <= set(REASONS) or refused and 'ids' not in wanted:
        raise ValueError('the game side answered something else')
    body = {k: seen[k] for k in COUNTS}
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        rows = [[n, REASONS[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
        if len(rows) + body['marked'] + body['already_marked'] != len(wanted['ids']):
            raise ValueError('the game side left out an item')
        if rows:
            body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
