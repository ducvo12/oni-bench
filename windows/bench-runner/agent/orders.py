"""The answer of get_orders, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/OrderReader.cs) reads every order of one world that the player can see, by the rules of the map and with the keys that the other tools
use. This module validates a request, chooses the rows and only then gives short IDs to those it returns, so what a filter leaves out takes none.
"""
from map_boards import Ids, ORDER, Refused

ACTIONS = ['build', 'dig', 'deconstruct', 'sweep', 'move_to', 'mop', 'harvest', 'uproot', 'wrangle', 'attack', 'disinfect', 'empty_pipe', 'configure']
PRIORITIES = [*range(1, 10), '!', None]

DESCRIPTION = '\n\n'.join([
    'Lists the orders of one world that are still to be done, also those outside the view of get_map and those that are blocked or cannot be reached. Omit all parameters for every order in the world that get_map shows. '
    'Supply `world` for another viewable world. That does not change your map view.',
    f'`actions`, `targets` and `priorities` choose orders. A row matches if it has any of the values of each filter that you supply, for example {{"actions":["dig","sweep"],"priorities":[8,9]}}. The actions are {", ".join(ACTIONS)}. '
    '`targets` are the names in the column target, such as "Sandstone" or "Tile". Upper and lower case and spaces make no difference. A target without an order gives no row. A priority is 1–9, "!" for Yellow Alert or null for an order without one.',
    'The answer is one table with the columns of the orders in get_map: `id`, `action`, `target`, the bottom-left tile `x`, `y`, the size `w`, `h` and `priority`. Rows go from top to bottom and left to right. Several orders on one '
    'thing have a row and an ID each, and an order over several tiles has one row. {} means that no order matches.',
    'An order has an ID of its own, never that of its target. A finished building gets a new one, and so does an order that you give again after it was cancelled. Use `inspect_id` for the status, progress, materials and reachability.',
    'move_to is a loose item that is to be brought to another tile. Its target is the item, and `x`, `y` is the destination. The orders for one destination share one priority.',
    'configure is something that was asked for with a control of the object and that still waits, in most cases for a duplicant: a setting, such as that of a door or a valve, or an action done once, such as empty_storage. '
    '`inspect_id` tells the object and what was asked for. In requested_changes an action has the setting "action". What applies at once is no order.',
    'Not listed: work that goes on without an order, such as deliveries, repairs, automatic disinfecting and the harvests that the game starts by itself when a plant is ripe. The game has no order for a single repair. `incomplete` true means that some controls could not be read, so an order may '
    'be missing. An invalid request or an unavailable world returns an error. Reading the orders changes nothing.'])


def some(items, what):
    return dict(type='array', minItems=1, items=items, description=what)


TOOL = dict(name='get_orders', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    actions=some(dict(type='string', enum=ACTIONS), 'Only orders with one of these actions.'),
    targets=some(dict(type='string'), 'Only orders on one of these targets, such as "Sandstone".'),
    priorities=some(dict(enum=PRIORITIES), 'Only orders with one of these priorities: 1–9, "!" or null.'))))


def plain(name):
    return ''.join(name.split()).casefold()


def settle(given):
    """(the world or None for the current one, the filters that are used)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {'world', 'actions', 'targets', 'priorities'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'world' in given and type(given['world']) is not int:
        raise Refused('world must be an integer.')
    filters = {key: given[key] for key in ('actions', 'targets', 'priorities') if key in given}
    for key, values in filters.items():
        if not isinstance(values, list) or not values:
            raise Refused(f'{key} must be a list with at least one value.')
    if not all(isinstance(a, str) and a in ACTIONS for a in filters.get('actions', [])):
        raise Refused(f'The actions are {", ".join(ACTIONS)}.')
    if not all(isinstance(t, str) and t.strip() for t in filters.get('targets', [])):
        raise Refused('targets must be names.')
    if not all(p is None or p == '!' or type(p) is int and 1 <= p <= 9 for p in filters.get('priorities', [])):
        raise Refused('A priority is an integer from 1 to 9, "!" or null.')
    return given.get('world'), filters


def call(world):
    """The numbered call to the game side."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    return f'get_orders|{world}'


def render(filters, seen, known, last):
    """(the answer, the IDs after it)"""
    ids, targets, rows = Ids(known, last), {plain(t) for t in filters.get('targets', [])}, []
    for key, action, target, x, y, w, h, priority, left, top in seen['orders']:
        if action not in ACTIONS or priority not in PRIORITIES:
            raise ValueError('the game side answered something else')
        if action in filters.get('actions', ACTIONS) and (not targets or plain(target) in targets) and priority in filters.get('priorities', PRIORITIES):
            rows.append(((-top, left), key, [action, target, x, y, w, h, priority]))
    ids.give(key for _, key, _ in sorted(rows, key=lambda r: (r[0], len(r[1]), r[1])))         # new ones in reading order, as in get_map
    rows = [[ids.known[key], *row] for _, key, row in sorted(rows, key=lambda r: (r[0], ids.known[r[1]]))]
    body = dict(orders=dict(fields=ORDER, rows=rows)) if rows else {}
    if seen['faults']:
        body['incomplete'] = True
    return body, ids
