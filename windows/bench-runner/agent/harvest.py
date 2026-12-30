"""The answer of harvest in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/HarvestOrder.cs) finds the plants by the rules of the map and switches their setting as the button of a plant does. It returns only counts and why
single IDs failed. No order gets an ID here: get_orders and get_map give them when they show the orders.
"""
import dig
from map_boards import Refused
from orders import some

AREA = ['x', 'y', 'w', 'h', 'world']
COUNTS = ['changed', 'unchanged', 'ready_now']
REASONS = 'object_unavailable', 'not_harvestable'

DESCRIPTION = '\n\n'.join([
    'Sets whether plants are harvested when they are ripe, for wild and farmed plants, chosen by a rectangle or by their IDs. Give either `x` and `y` or `ids`, never both.',
    '`enable` is true if you omit it. Then a ripe plant gets a harvest order at once, and any other is harvested by itself whenever it gets ripe. With `enable` false a waiting harvest is cancelled and the plant is left alone when it is ripe. '
    'The setting stays until it is changed. An order to uproot the plant is something else and stays too.',
    '**Rectangle:** it starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":10,"h":-3} covers x 100–109 and y 96–98. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. A plant is taken as a whole if any revealed tile of it is inside. Everything else there is skipped, also plants without a harvest.',
    '**IDs:** `ids` are IDs of plants in any viewable worlds, from get_map, find, inspect_cell or inspect_id, for example {"ids":[42,57],"enable":false}. The ID of an order or a farm plot is no plant ID. Do not add `x`, `y`, `w`, `h` or `world`.',
    '`priority` is 1–9 or "!" for the yellow alert. **If you omit it, every plant keeps the priority it has**, also with `enable` false. A farm plot and its plant share one, so the plot\'s other errands get a new one too.',
    'The answer counts each plant once:\n'
    '- `changed`: its setting or its priority is another one now, or a waiting harvest was cancelled.\n'
    '- `unchanged`: all was already so.\n'
    '- `ready_now`: is ripe, whether something changed or not.\n'
    '`harvest_when_ready` is the setting that these plants have now, the same as `enable`. With `ids` the others are set even if some fail, and `errors` has a row for each one that failed: `object_unavailable` if there is no such object that you can see now, '
    '`not_harvestable` if it is no plant that can be harvested. These are in none of the counts.',
    '`get_orders` lists the harvest of a plant that was ripe when you called this. A plant that gets ripe later is harvested without an order there. `inspect_id` tells `harvest_ready` and `auto_harvest` of a plant. '
    'A trunk passes its setting on to its branches, but a harvest that already waits at a branch has to be cancelled there. Plants that nobody can reach are set too, without a warning. '
    '`incomplete` true means that something could not be read, so a plant may have been missed. An invalid request or an unavailable world returns an error and changes nothing.'])

TOOL = dict(name='harvest', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    ids=some(dict(type='integer'), 'IDs of plants, instead of a rectangle.'),
    enable=dict(type='boolean', description='Harvest when ripe. False cancels a waiting harvest and leaves the plants alone. Default true.'),
    priority=dict(enum=[*range(1, 10), '!'], description='1–9, or "!" for the yellow alert. Omit it to keep the priority of every plant.'))))


def settle(given):
    """dict(enable, priority or None, and ids without repeats, or world: that or None for the current one, and area: left, bottom, right, top)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {*AREA, 'ids', 'enable', 'priority'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    enable = given.get('enable', True)
    if type(enable) is not bool:
        raise Refused('enable must be true or false.')
    if 'ids' in given:
        other = next((k for k in AREA if k in given), None)
        if other:
            raise Refused(f'Give either x and y or ids. {other} does not go with ids.')
        if not isinstance(given['ids'], list) or not given['ids'] or not all(type(n) is int for n in given['ids']):
            raise Refused('ids must be a list with at least one integer.')
    elif not {'x', 'y'} <= set(given):
        raise Refused('Give x and y for a rectangle, or ids.')
    world, *area, priority = dig.settle(dict(dict(x=0, y=0), **{k: v for k, v in given.items() if k in (*AREA, 'priority')}))
    more = dict(enable=enable, priority=priority if 'priority' in given else None)
    return dict(more, ids=list(dict.fromkeys(given['ids']))) if 'ids' in given else dict(more, world=world, area=area)


def call(wanted, world, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. world is the current one, known the IDs of the run by key."""
    end = f'{int(wanted["enable"])}|{wanted["priority"] or "-"}'
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        own = [keys[n] for n in wanted['ids'] if n in keys]
        return f'harvest_ids|{";".join(own)}|{end}' if own else None
    line = dig.call(world if wanted['world'] is None else wanted['world'], *wanted['area'], 5)
    return f'harvest_area{line.removeprefix("dig_area").rpartition("|")[0]}|{end}'


def render(wanted, seen, known):
    seen = seen or dict.fromkeys(COUNTS, 0) | dict(refused=[], faults=[])
    refused = dict(seen['refused'])
    if not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS) or seen['ready_now'] > seen['changed'] + seen['unchanged'] or not set(refused.values()) <= set(REASONS):
        raise ValueError('the game side answered something else')
    body = {k: seen[k] for k in COUNTS} | dict(harvest_when_ready=wanted['enable'])
    if 'ids' in wanted:
        keys = {number: key for key, number in known.items()}
        rows = [[n, REASONS[0] if n not in keys else refused[keys[n]]] for n in wanted['ids'] if n not in keys or keys[n] in refused]
        if len(rows) + body['changed'] + body['unchanged'] != len(wanted['ids']):
            raise ValueError('the game side left out a plant')
        if rows:
            body['errors'] = dict(fields=['id', 'reason'], rows=rows)
    if seen['faults']:
        body['incomplete'] = True
    return body
