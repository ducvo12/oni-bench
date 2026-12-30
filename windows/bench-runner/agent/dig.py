"""The answer of dig in map-v1, from one call to the game. The contract is research/mcp-design.md. baseline-v1 keeps the dig of server.py.

The game side (game/DigArea.cs) clips the rectangle to the world and places the orders by the rules of the player's dig tool. It returns only counts. No order gets
an ID here: get_orders and get_map give them when they show the orders.
"""
from map_boards import Refused

COUNTS = ['marked', 'already_marked', 'not_solid', 'undiggable', 'occupied', 'unrevealed', 'insufficient_skill']
EDGE = 1000000          # further right and up than any world. All worlds are at 0 or more

# The convention that every order with a priority shares, in the words of the contract. set_priority alone needs an explicit one.
PRIORITY = dict(enum=[*range(1, 10), '!'], default=5, description='Accepts integers 1–9 or `"!"` for Yellow Alert. Omitting priority applies 5, overwriting existing priorities wherever the native action sets priority.')

DESCRIPTION = '\n\n'.join([
    'Orders the digging of all natural solid tiles in one rectangle, and the uprooting of the plants there, like a drag of the dig tool of the game. It starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":-3,"h":2,"priority":"!"} covers x 98–100 and y 98–99. If a length is 0, nothing is selected. There is no limit for the size, and your map view plays no part. Use several calls for other shapes, for example in a script.',
    'The rectangle can start or end outside the world. Only its part inside the world counts. `world` is a viewable world, or the one that get_map shows if you omit it. `priority` is that of the whole drag. Dig orders that are there already get it too, also the 5 that holds if you omit it.',
    'The answer only has numbers of tiles. Each tile of the world in the rectangle is in one of these:\n'
    '- `marked`: got a dig order now.\n'
    '- `already_marked`: had a dig order. It keeps its ID and gets the priority of this call.\n'
    '- `not_solid`: gas, liquid or vacuum.\n'
    '- `undiggable`: built tiles, and natural ones that nobody can dig, such as neutronium.\n'
    '- `occupied`: something is ordered to be built there, so the game takes no dig order.\n'
    '- `unrevealed`: not revealed yet, whatever is there. No order is placed.',
    '`insufficient_skill` says how many of the `marked` tiles no duplicant in that world has the skill for now. These orders stay and wait. It is null if the game does not show that yet. Orders that cannot be reached are placed too, without a warning.',
    'A plant that can be uprooted is marked for that if any revealed tile of it is in the rectangle. The numbers do not count this, and the order keeps the priority of the plant. `get_orders` lists it with the action uproot, and `cancel` takes it back. An invalid request or an unavailable world returns an error and places nothing. Use `get_orders` for the orders themselves.'])

TOOL = dict(name='dig', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['x', 'y'], properties=dict(
    x=dict(type='integer', description='The column of the starting tile.'), y=dict(type='integer', description='The row of the starting tile. y increases upward.'),
    w=dict(type='integer', description='Signed width with the starting tile: 3 is that tile and two to the right, -3 two to the left. Default 1.'),
    h=dict(type='integer', description='Signed height with the starting tile: positive goes up, negative down. Default 1.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    priority=PRIORITY)))


def span(start, length):
    """The first and the last of so many tiles from start on. The last is before the first if there are none."""
    return (start, start + length - 1) if length >= 0 else (start + length + 1, start)


def settle(given):
    """(the world or None for the current one, left, bottom, right, top, the priority)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    for key in 'xy':
        if key not in given:
            raise Refused(f'{key} is missing. x and y are the starting tile.')
    for key in 'x', 'y', 'w', 'h', 'world':
        if key in given and type(given[key]) is not int:
            raise Refused(f'{key} must be an integer.')
    priority = given.get('priority', 5)
    if priority != '!' and not (type(priority) is int and 1 <= priority <= 9):
        raise Refused('priority must be an integer from 1 to 9 or "!".')
    (left, right), (bottom, top) = span(given['x'], given.get('w', 1)), span(given['y'], given.get('h', 1))
    return given.get('world'), left, bottom, right, top, priority


def call(world, left, bottom, right, top, priority):
    """The numbered call to the game side. What is cut off here lies outside every world, so the numbers stay short, and the game does the clipping to the real bounds."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    return '|'.join(map(str, ['dig_area', world, *(max(-1, min(n, EDGE)) for n in (left, bottom, right, top)), priority]))


def render(seen):
    lacking = seen['insufficient_skill']
    if set(seen) != set(COUNTS) or not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS[:-1]) or not (lacking is None or type(lacking) is int and 0 <= lacking <= seen['marked']):
        raise ValueError('the game side answered something else')
    return {k: seen[k] for k in COUNTS}
