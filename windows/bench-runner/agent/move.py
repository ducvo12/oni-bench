"""The answer of move_to in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/MoveOrder.cs) finds duplicants and loose items by the rules of the map and gives them the tile as the player's Move To tool does. It returns how many
took it and why others did not. No order gets an ID here: get_orders and get_map give them when they show the orders.
"""
import dig
from map_boards import Refused
from orders import some

TARGETS = dict(dupe_ids='move_dupes', debris_ids='move_debris')
REASONS = dict(dupe_ids=['object_unavailable', 'not_duplicant', 'not_movable', 'incapacitated', 'unreachable'], debris_ids=['object_unavailable', 'not_movable', 'unreachable'])

DESCRIPTION = '\n\n'.join([
    'Sends duplicants to a tile, or has loose items brought there. `x` and `y` are that tile. Give either `dupe_ids` or `debris_ids`, never both. '
    '`world` is the world of the tile, or the one that get_map shows if you omit it. The tile must be revealed. The game stays paused and your map view plays no part.',
    '**Duplicants:** `dupe_ids` are IDs of duplicants, for example {"dupe_ids":[1,2,3],"x":105,"y":98}. This is the Move To of a duplicant. It takes no `priority` and is no order, so get_orders does not list it, and `cancel` and `set_priority` do not apply to it.',
    '**Loose items:** `debris_ids` are IDs of loose items, from get_map, find, inspect_cell or inspect_id, for example {"debris_ids":[42,57],"x":105,"y":98,"priority":7}. Each item gets an order move_to: a duplicant is to bring all of the stack to that tile. '
    'An item that has such an order to another tile gets a new one instead. Its sweep order is cancelled, and in the game that cancels those of the other items on its tile too. To bring items to a storage, use `sweep`.',
    '`priority` is only for loose items, 5 if you omit it. The game keeps one priority for each destination, so items that were ordered there before get it too.',
    'The answer has the number of duplicants or items that took the tile as their target, for example {"accepted":2}. That does not mean that they arrive. The others are ordered even if some fail, and `errors` has a row for each one that failed:\n'
    '- `object_unavailable`: there is no such duplicant or loose item that you can see.\n'
    '- `not_duplicant`: the ID in `dupe_ids` is that of something else.\n'
    '- `incapacitated`: the duplicant cannot move now.\n'
    '- `not_movable`: the game does not let the player move it.\n'
    '- `unreachable`: the game says so for this tile. A duplicant has no way there now. For an item the tile is solid or in another world.',
    'Whether somebody can get to an item and to its destination is not checked here. `inspect_id` shows it in the status of the order. Use `get_orders` for the orders of items, which are at their destination, and `cancel` and `set_priority` with their IDs. '
    '`incomplete` true means that something could not be read. An invalid request, an unavailable world, or a tile that is outside the world or not revealed returns an error and moves nothing.'])

TOOL = dict(name='move_to', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['x', 'y'], properties=dict(
    dupe_ids=some(dict(type='integer'), 'IDs of duplicants to send there.'),
    debris_ids=some(dict(type='integer'), 'IDs of loose items to bring there, instead of dupe_ids.'),
    x=dict(type='integer', description='The column of the destination.'), y=dict(type='integer', description='The row of the destination. y increases upward.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    priority=dict(dig.PRIORITY, description='Only with debris_ids. ' + dig.PRIORITY['description']))))


def settle(given):
    """dict(kind: dupe_ids or debris_ids, ids without repeats, world: that or None for the current one, x, y, priority: None for duplicants)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    kinds = [k for k in TARGETS if k in given]
    if len(kinds) != 1:
        raise Refused('Give either dupe_ids or debris_ids.' if not kinds else 'Give either dupe_ids or debris_ids, not both.')
    kind, = kinds
    ids = given[kind]
    if not isinstance(ids, list) or not ids or not all(type(n) is int for n in ids):
        raise Refused(f'{kind} must be a list with at least one integer.')
    if kind == 'dupe_ids' and 'priority' in given:
        raise Refused('priority does not go with dupe_ids.')
    if not {'x', 'y'} <= set(given):
        raise Refused('Give x and y, the destination.')
    world, x, y, *_, priority = dig.settle({k: v for k, v in given.items() if k != kind})
    return dict(kind=kind, ids=list(dict.fromkeys(ids)), world=world, x=x, y=y, priority=priority if kind == 'debris_ids' else None)


def call(wanted, world, known):
    """The numbered call to the game side. world is the current one, known the IDs of the run by key. The game checks the tile also if it cannot know any of the IDs."""
    keys = {number: key for key, number in known.items()}
    own = [keys[n] for n in wanted['ids'] if n in keys]
    _, world, x, y, *_ = dig.call(world if wanted['world'] is None else wanted['world'], wanted['x'], wanted['y'], wanted['x'], wanted['y'], 5).split('|')
    return '|'.join([TARGETS[wanted['kind']], world, x, y, ';'.join(own) or 'none', *([str(wanted['priority'])] if wanted['priority'] else [])])


def render(wanted, seen, known):
    if 'problem' in seen:
        raise Refused(f'The tile x {wanted["x"]}, y {wanted["y"]} is {dict(out_of_bounds="outside the world", unrevealed="not revealed")[seen["problem"]]}.')
    refused, accepted, reasons = dict(seen['refused']), seen['accepted'], REASONS[wanted['kind']]
    if type(accepted) is not int or accepted < 0 or not set(refused.values()) <= set(reasons):
        raise ValueError('the game side answered something else')
    keys = {number: key for key, number in known.items()}
    rows = [[n, reasons[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
    if len(rows) + accepted != len(wanted['ids']):
        raise ValueError('the game side left out a target')
    body = dict(accepted=accepted)
    if rows:
        body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
