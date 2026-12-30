"""The answer of cancel in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/CancelOrders.cs) finds the orders by the rules of the map, takes each one back as the game itself does, and looks at them again. It returns how many
are really gone, by action, and why others are not. No order gets an ID here.
"""
import dig
from map_boards import Refused
from orders import ACTIONS, some

AREA = ['x', 'y', 'w', 'h', 'world', 'actions']
REASONS = 'object_unavailable', 'not_cancellable', 'needed_for_build'

DESCRIPTION = '\n\n'.join([
    'Cancels orders, chosen by a rectangle or by their IDs. Give either `x` and `y` or `ids`, never both.',
    '**Rectangle:** it starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":-3,"h":-2,"actions":["dig","sweep"]} covers x 98–100 and y 97–98. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. '
    f'`actions` leaves only orders with one of these actions. Without it every order in the rectangle is cancelled. The actions are those of get_orders: {", ".join(ACTIONS)}. An order over several tiles is cancelled as a whole if any revealed tile of it is inside. A move_to order is at its destination, not at the item.',
    '**IDs:** `ids` are IDs of orders from get_orders, get_map, inspect_cell, inspect_id or build, in any viewable worlds, for example {"ids":[42,57,83]}. The ID of a building or another object is no order ID, and its orders stay. Do not add other parameters.',
    'The answer has the number of chosen orders `cancelled` and that of each action, for example {"cancelled":2,"actions":{"dig":2}}. {"cancelled":0,"actions":{}} means that nothing was cancelled. With `ids` the others are cancelled even if some fail, and `errors` has a row for each one that failed:\n'
    '- `object_unavailable`: there is no such order now. It is done, cancelled already, or not an order.\n'
    '- `not_cancellable`: the game has no way to take it back now, for example cleaning a toilet, defrosting a friend or a chosen work of art. This is also the reason for a harvest that the plant\'s own setting started.\n'
    '- `needed_for_build`: a blueprint needs this dig or uproot and would order it again. Cancel the blueprint, or both.\n'
    'With a rectangle such orders are only not counted, and get_orders still lists them.',
    'Other orders on the same tile or thing stay, with one exception: cancelling a blueprint clears all digs and uproots that still wait under it, also those that were ordered before it, and so does completing it. They are not in the numbers unless you chose them too. Materials that were already delivered to a blueprint drop. A configure order goes back to what holds now: settings that were applied already are not undone, and nothing is deconstructed. '
    'A cancelled harvest also turns off that the plant is harvested when it is ripe, as in the game. A cancelled order loses its ID, and a new order gets a new one. `incomplete` true means that some controls could not be read, so an order may have been missed. '
    'An invalid request or an unavailable world returns an error and cancels nothing.'])

TOOL = dict(name='cancel', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    actions=some(dict(type='string', enum=ACTIONS), 'Only orders with one of these actions.'),
    ids=some(dict(type='integer'), 'IDs of orders, instead of a rectangle.'))))


def settle(given):
    """dict(ids) without repeats, or dict(world: that or None for the current one, area: left, bottom, right, top, actions: a list or None)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {*AREA, 'ids'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'ids' in given:
        if len(given) > 1:
            raise Refused(f'Give either x and y or ids. {next(k for k in AREA if k in given)} does not go with ids.')
        if not isinstance(given['ids'], list) or not given['ids'] or not all(type(n) is int for n in given['ids']):
            raise Refused('ids must be a list with at least one integer.')
        return dict(ids=list(dict.fromkeys(given['ids'])))
    if not {'x', 'y'} <= set(given):
        raise Refused('Give x and y for a rectangle, or ids.')
    world, *area, _ = dig.settle({k: v for k, v in given.items() if k != 'actions'})
    actions = given.get('actions')
    if 'actions' in given:
        if not isinstance(actions, list) or not actions:
            raise Refused('actions must be a list with at least one value.')
        if not all(isinstance(a, str) and a in ACTIONS for a in actions):
            raise Refused(f'The actions are {", ".join(ACTIONS)}.')
        actions = [a for a in ACTIONS if a in actions]
    return dict(world=world, area=area, actions=actions)


def call(wanted, world, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. world is the current one, known the IDs of the run by key."""
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        own = [keys[n] for n in wanted['ids'] if n in keys]
        return f'cancel_ids|{";".join(own)}' if own else None
    line = dig.call(world if wanted['world'] is None else wanted['world'], *wanted['area'], 5)
    return f'cancel_area{line.removeprefix("dig_area").rpartition("|")[0]}|{",".join(wanted["actions"] or ["-"])}'


def render(wanted, seen, known):
    seen = seen or dict(cancelled={}, refused=[], faults=[])
    done, refused = seen['cancelled'], dict(seen['refused'])
    if not (set(done) <= set(ACTIONS) and all(type(n) is int and n > 0 for n in done.values()) and set(refused.values()) <= set(REASONS)):
        raise ValueError('the game side answered something else')
    body = dict(cancelled=sum(done.values()), actions={a: done[a] for a in ACTIONS if a in done})
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        rows = [[n, REASONS[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
        if len(rows) + body['cancelled'] != len(wanted['ids']):
            raise ValueError('the game side left out an order')
        if rows:
            body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
