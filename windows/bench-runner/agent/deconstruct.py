"""The answer of deconstruct in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/DeconstructOrder.cs) finds finished buildings by the rules of the map and marks them as the player's tool does. It returns only counts and why single
IDs failed. No order gets an ID here: get_orders and get_map give them when they show the orders.
"""
import dig
from map_boards import Refused
from orders import some

FILTERS = ['buildings', 'power_wires', 'liquid_pipes', 'gas_pipes', 'conveyors', 'automation', 'background']      # the menu of the game's tool, and DeconstructOrder.cs
AREA = ['x', 'y', 'w', 'h', 'world', 'filters']
COUNTS = ['marked', 'already_marked', 'not_deconstructable']
REASONS = 'object_unavailable', 'not_deconstructable'

DESCRIPTION = '\n\n'.join([
    'Orders the deconstruction of finished buildings, chosen by a rectangle or by their IDs. Give either `x` and `y` or `ids`, never both. Duplicants do the work later.',
    '**Rectangle:** it starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":10,"h":-3,"filters":["liquid_pipes","power_wires"]} covers x 100–109 and y 96–98. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. A building is ordered as a whole if any revealed tile of it is inside.',
    '`filters` are the layers of the game\'s deconstruction tool. A building counts if it is in one of them. Without `filters` all buildings count:\n'
    '- `buildings`: everything that has no layer of its own below, with tiles, ladders, doors, furniture, machines and transit tubes. Tiles have no filter of their own.\n'
    '- `power_wires`: wires and wire bridges. The bridges of Heavi-Watt Wire are in `buildings`.\n'
    '- `liquid_pipes` and `gas_pipes`: pipes and their bridges.\n'
    '- `conveyors`: conveyor rails and their bridges.\n'
    '- `automation`: automation wires, ribbons, their bridges and logic gates. Sensors and switches are in `buildings`.\n'
    '- `background`: drywall, tempshift plates and other buildings behind the rest.\n'
    'A few buildings that stand on something else, such as an oil well, are in none of these. Choose them by ID or without `filters`.',
    '**IDs:** `ids` are IDs of finished buildings, also of single wires and pipes, from get_map, find, inspect_cell or inspect_id, in any viewable worlds, for example {"ids":[42,57,83],"priority":7}. The ID of an order is no building ID. Do not add `x`, `y`, `w`, `h`, `world` or `filters`.',
    '`priority` is that of the new orders, 5 if you omit it. A building that is marked for deconstruction already keeps the priority it has. The game has one priority for a building, so its other errands get it too.',
    'The answer has numbers of buildings:\n'
    '- `marked`: got a deconstruction order now.\n'
    '- `already_marked`: had one. It stays as it is, with its priority.\n'
    '- `not_deconstructable`: the game does not let the player take it down now, for example the Printing Pod, a Mini-Pod or a ruin, or a building that a blueprint is going to replace.\n'
    'With `ids` the others are ordered even if some fail, and `errors` has a row for each one that failed, with `not_deconstructable` or `object_unavailable`: there is no such finished building that you can see.',
    'Blueprints stay as they are, also those that are partly built. Use `cancel` for them. Buildings that nobody can reach are ordered too, without a warning. Use `get_orders` for the orders themselves and `cancel` to take them back. '
    '`incomplete` true means that something could not be read, so a building may have been missed. An invalid request or an unavailable world returns an error and orders nothing.'])

TOOL = dict(name='deconstruct', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    filters=some(dict(type='string', enum=FILTERS), 'Only buildings in one of these layers.'),
    ids=some(dict(type='integer'), 'IDs of finished buildings, instead of a rectangle.'),
    priority=dict(dig.PRIORITY, description=dig.PRIORITY['description'] + ' Here that is each building that gets an order now. One that is marked already keeps its priority.'))))


def settle(given):
    """dict(priority, and ids without repeats, or world: that or None for the current one, area: left, bottom, right, top, and filters: a list or None)"""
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
    world, *area, priority = dig.settle({k: v for k, v in given.items() if k != 'filters'})
    filters = given.get('filters')
    if 'filters' in given:
        if not isinstance(filters, list) or not filters:
            raise Refused('filters must be a list with at least one value.')
        if 'tiles' in filters:
            raise Refused('The game has no filter tiles for deconstruction. Tiles are in buildings.')
        if not all(isinstance(f, str) and f in FILTERS for f in filters):
            raise Refused(f'The filters are {", ".join(FILTERS)}.')
        filters = [f for f in FILTERS if f in filters]
    return dict(world=world, area=area, filters=filters, priority=priority)


def call(wanted, world, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. world is the current one, known the IDs of the run by key."""
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        own = [keys[n] for n in wanted['ids'] if n in keys]
        return f'deconstruct_ids|{";".join(own)}|{wanted["priority"]}' if own else None
    line = dig.call(world if wanted['world'] is None else wanted['world'], *wanted['area'], wanted['priority'])
    where, _, priority = line.removeprefix('dig_area').rpartition('|')
    return f'deconstruct_area{where}|{",".join(wanted["filters"] or ["-"])}|{priority}'


def render(wanted, seen, known):
    seen = seen or dict.fromkeys(COUNTS, 0) | dict(refused=[], faults=[])
    refused = dict(seen['refused'])
    if not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS) or not set(refused.values()) <= set(REASONS) or list(refused.values()).count(REASONS[1]) != seen['not_deconstructable']:
        raise ValueError('the game side answered something else')
    body = {k: seen[k] for k in COUNTS}
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        rows = [[n, REASONS[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
        if len(rows) + body['marked'] + body['already_marked'] != len(wanted['ids']):
            raise ValueError('the game side left out a building')
        if rows:
            body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
