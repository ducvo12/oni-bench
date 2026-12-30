"""The answer of mop in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/MopArea.cs) clips the rectangle to the world and has the player's mop tool place the orders. It returns only counts. No order gets an ID here:
get_orders and get_map give them when they show the orders.
"""
import dig

COUNTS = ['marked', 'already_marked', 'too_deep', 'no_floor']

DESCRIPTION = '\n\n'.join([
    'Orders the mopping of all shallow liquid in one rectangle, like a drag of the mop tool of the game. A duplicant then takes the liquid up into bottles. The rectangle starts at the tile `x`, `y`, and `w` and `h` are its signed width and height, both 1 if you omit them, as in `dig`. The starting tile counts, a positive length goes right or up and a negative one left or down. '
    'For example, {"x":100,"y":98,"w":12,"h":-2,"priority":7} covers x 100–111 and y 97–98. If a length is 0, nothing is selected. There is no limit for the size, only the part inside the world counts, and your map view plays no part. '
    '`world` is a viewable world, or the one that get_map shows if you omit it. All liquids are taken.',
    'The game takes an order for a tile with at most 150 kg of liquid directly above a solid tile, natural or built. `priority` is that of the whole drag, 5 if you omit it. Mop orders that are there already get it too, whatever they had.',
    'The answer has numbers of revealed tiles with liquid, all four also if they are 0, for example {"marked":8,"already_marked":2,"too_deep":3,"no_floor":1}:\n'
    '- `marked`: got a mop order now.\n'
    '- `already_marked`: had one. It keeps its ID and gets the priority of this call.\n'
    '- `too_deep`: more than 150 kg. No order is placed.\n'
    '- `no_floor`: no solid tile below, whatever the mass. No order is placed.',
    'A tile is in one of these at most. Gas, vacuum, solid tiles and unrevealed tiles are in none. Neither is shallow liquid above a tile that is not revealed yet: it gets no order, because the answer must not tell what is below.',
    'Orders that nobody can reach are placed too, without a warning. Use `get_orders` for the orders themselves and `cancel` to take them back. An invalid request or an unavailable world returns an error and places nothing.'])

TOOL = dict(name='mop', description=DESCRIPTION, inputSchema=dig.TOOL['inputSchema'])


def settle(given):
    """As for dig: (the world or None for the current one, left, bottom, right, top, the priority)"""
    return dig.settle(given)


def call(world, *area):
    """The numbered call to the game side"""
    return 'mop_area' + dig.call(world, *area).removeprefix('dig_area')


def render(seen):
    if set(seen) != set(COUNTS) or not all(type(seen[k]) is int and seen[k] >= 0 for k in COUNTS):
        raise ValueError('the game side answered something else')
    return {k: seen[k] for k in COUNTS}
