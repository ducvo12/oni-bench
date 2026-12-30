"""The answer of build in map-v1, from one call to the game. The contract is research/mcp-design.md.

The game side (game/BlueprintOrder.cs) works the construction menu like a player and clicks one tile or drags along a path. It chooses the materials if none are named,
checks the place by the rules of the game and returns the blueprint, or why there is none, and for a path how many there are. This module checks the request and gives
a single blueprint the ID that get_orders uses.
"""
import base64

import dig
from map_boards import Refused

EDGE = 1000000          # further right and up than any world. All worlds are at 0 or more
MOST = 10               # more ingredients than any building has
WAYS = ['neutral', 'rotated_90', 'rotated_180', 'rotated_270', 'flipped_horizontally', 'flipped_vertically']
HIDDEN = 'The tile where the tool of the game would click is not revealed.'
OUTSIDE = 'The building would not be wholly inside the world.'
UNCLEAR = 'The game gave no blueprint and no reason.'

DESCRIPTION = '\n\n'.join([
    'Orders buildings, tiles, ladders, wires, pipes and the like: it places blueprints that duplicants then build. `type` is a name from get_buildable. Give either `x` and `y` for one blueprint, or `path` for a drag.',
    '`x`, `y` is the bottom-left tile of the building as it will stand, also when it is turned. For example, {"type":"Cot","x":100,"y":98} can return {"accepted":true,"id":142,"materials":["Sandstone"]}. '
    '`id` is the ID of the construction order in get_orders, get_map and the inspection tools. The finished building gets another ID. Use `configure` to change the priority later.',
    '`path` is a list of [x,y] points for a drag with the mouse held down. It goes straight from each point to the next, never diagonally. A drag places what fits on each tile that the mouse passes: tiles and '
    'ladders without gaps, and larger buildings one after another where the next is clear of the last. For these the mouse is at the tile that the game counts from, in the middle of the bottom row of an unturned '
    'building (left of the middle if the width is even), not at the bottom-left tile. Obstacles are left out, never gone around.',
    'Wires, pipes, rails and other lines are connected along the path, also to lines that are there already where the path crosses, starts or ends on one. Lines that only lie side by side are not joined. '
    'Within one drag, as in the game, going back over the last tiles takes them away again, and a path that crosses itself is not joined there: use a second call for a branch or a loop. For example, '
    '{"type":"Wire","path":[[100,98],[110,98],[110,105]],"materials":["Copper Ore"],"priority":5} can return {"placed":18,"joined_existing":0,"skipped":0,"materials":["Copper Ore"]}.',
    '`placed` counts the new blueprints, `joined_existing` the tiles where the drag connected a line that was there already, and `skipped` the other tiles of the path that no new blueprint covers: occupied, '
    'without room for a whole building, unrevealed or unchanged. get_orders has the IDs. If nothing was placed or joined, `reason` says why for the first such tile.',
    '`materials` names one material for each ingredient, in the order of the `ingredient` numbers that get_buildable shows with "details":true, for example ["Copper Ore","Reed Fiber"]. It also shows what is in '
    'stock. If you omit `materials`, the construction menu chooses as for a player: what you chose last for this building in this world if there is enough of it, otherwise by its own rule for the stock. '
    'A material that you name is never replaced by another. The answer always has the materials of the blueprints. There must be enough for one blueprint. A drag goes on beyond that, and the rest waits for material.',
    '`orientation` is one that get_buildable lists for the type. The default is the first one there. `priority` is 5 if you omit it, and the digs that a blueprint needs follow it. Both, and the materials, hold for a whole drag.',
    'The game decides about each place as for a player: free tiles, walls, what can be replaced, stock and research. A tile or a wire, for example, can replace one of another material, and the old one stays until '
    'then. If the game refuses, the answer is {"accepted":false,"reason":...} and nothing is placed. As by hand, only the tile that the game counts from must be revealed: the rest of a building can be in the fog, and then the reason of a refusal can come from there too.',
    'Some blueprints wait although the game accepts them: nobody can reach them, natural tiles have to be dug first, or a floor is missing. `warnings` is only there if the game shows one of these on a '
    'blueprint: that no duplicant has the skill for it, or that its place is invalid as it is now.',
    '`canceled_with_blueprint` lists earlier orders to dig or uproot that the new blueprints cover and that you gave for themselves, by ID. It is only there if there are any. They stay in force, but whatever is still left of them goes away when the blueprint on them is '
    'cancelled or done. For example, {"accepted":true,"id":142,"materials":["Sandstone"],"canceled_with_blueprint":[42]}. The digs and uproots that a blueprint orders for itself are not listed.',
    'Rocket modules are not placed with this tool. `world` is any viewable world, or the one that get_map shows if you omit it. Its own rules and stock count, and your map view does not change. An invalid request, a type that is not unlocked, a path '
    'that leaves the world or an unavailable world returns an error and places nothing.'])

TOOL = dict(name='build', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['type'], properties=dict(
    type=dict(type='string', description='A building type from get_buildable, such as "Cot".'),
    x=dict(type='integer', description='The column of the bottom-left tile of the building as it will stand. Not with path.'), y=dict(type='integer', description='The row of that tile. y increases upward.'),
    path=dict(type='array', minItems=1, items=dict(type='array', minItems=2, maxItems=2, items=dict(type='integer')),
              description='Instead of x and y: the [x,y] points of a drag, each in the same row or column as the one before.'),
    materials=dict(type='array', minItems=1, items=dict(type='string'), description='One material for each ingredient, in order. Omit it for the choice of the construction menu.'),
    orientation=dict(enum=WAYS, description='One of the orientations that get_buildable lists for the type. Default: the first.'),
    priority=dig.PRIORITY,
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'))))


def settle(given):
    """The request with None for what is left out"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'path' in given and ('x' in given or 'y' in given):
        raise Refused('Give either x and y or path, not both.')
    for key in ('type',) if 'path' in given else ('type', 'x', 'y'):
        if key not in given:
            raise Refused(f'{key} is missing.' if key == 'type' or 'x' in given or 'y' in given else 'Give x and y, or path.')
    for key in 'x', 'y', 'world':
        if key in given and type(given[key]) is not int:
            raise Refused(f'{key} must be an integer.')
    if 'path' in given:
        check(given['path'])
    if not isinstance(given['type'], str):
        raise Refused('type must be a string.')
    materials = given.get('materials')
    if 'materials' in given and (not isinstance(materials, list) or not materials or not all(isinstance(m, str) for m in materials)):
        raise Refused('materials must be a list with one name for each ingredient.')
    if 'orientation' in given and given['orientation'] not in WAYS:
        raise Refused(f'orientation must be one of {", ".join(WAYS)}.')
    priority = given.get('priority', 5)
    if priority != '!' and not (type(priority) is int and 1 <= priority <= 9):
        raise Refused('priority must be an integer from 1 to 9 or "!".')
    if not usable(given['type']):
        raise no_type(given['type'])
    if materials and len(materials) > MOST:
        raise Refused('No building has so many ingredients.')
    for n, material in enumerate(materials or [], 1):
        if not usable(material):
            raise no_material(material, n)
    return dict(type=given['type'], x=given.get('x'), y=given.get('y'), path=given.get('path'), materials=materials, orientation=given.get('orientation'), priority=priority, world=given.get('world'))


def check(path):
    if not isinstance(path, list) or not path or not all(isinstance(p, list) and len(p) == 2 and all(type(n) is int for n in p) for p in path):
        raise Refused('path must be a list with at least one [x,y] pair of integers.')
    for n, (a, b) in enumerate(zip(path, path[1:]), 2):
        if a[0] != b[0] and a[1] != b[1]:
            raise Refused(f'path must go straight: point {n} is neither in the row nor in the column of the point before.')


def usable(name):
    """Can this be a name at all? What is not is unknown."""
    return bool(name.strip()) and len(name) <= 200


def no_type(name):
    return Refused(f'{name[:60]!r} is not a building in the construction menu now.')         # as in get_buildable, locked or not


def no_material(name, n):
    return Refused(f'{name[:60]!r} cannot be chosen for ingredient {n}. get_buildable shows the materials with "details":true.')


def packed(name):
    return base64.urlsafe_b64encode(name.encode('utf-8', 'replace')).decode().rstrip('=')


def call(world, wanted):
    """The numbered call to the game side. Coordinates that are cut off here lie outside every world anyway."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    path = wanted['path']
    points = [[wanted['x'], wanted['y']]] if path is None else [p for n, p in enumerate(path) if not n or p != path[n - 1]]
    return '|'.join(map(str, ['place' if path is None else 'drag', world, packed(wanted['type']), wanted['orientation'] or '-', wanted['priority'], ','.join(map(packed, wanted['materials'] or [])) or '-',
                              ';'.join(','.join(str(max(-1, min(n, EDGE))) for n in p) for p in points)]))


def refusal(wanted, error, more):
    if error == 'type':
        return no_type(wanted['type'])
    if error == 'material':
        return no_material(wanted['materials'][more - 1], more)
    if error == 'orientation':
        return Refused(f'orientation must be one of {", ".join(more)} for this type.' if len(more) > 1 else 'This type cannot be turned. Leave out orientation.')
    if error == 'ingredients':
        return Refused(f'materials must have {more} {"name" if more == 1 else "names"} for this type, one for each ingredient.')
    return Refused(dict(
        ambiguous='Several buildings in the construction menu have this name.',
        module='Rocket modules are not in the construction menu. They are added at a Rocket Platform.',
        outside=OUTSIDE,
        path='The path leaves the world.')[error])


def covered(seen, ids):
    """What a blueprint takes with it later, for the answer. Orders that nobody has asked for yet get their IDs here."""
    if not all(isinstance(key, str) for key in seen['covers']):
        raise ValueError('the game side answered something else')
    ids.give(seen['covers'])
    return dict(canceled_with_blueprint=sorted({ids.known[key] for key in seen['covers']})) if seen['covers'] else {}


def drawn(seen, ids):
    """The summary of a drag"""
    counts = {k: seen[k] for k in ('placed', 'joined_existing', 'skipped')}
    if not all(type(n) is int and n >= 0 for n in counts.values()) or not all(isinstance(m, str) for m in seen['materials']) or bool(seen['materials']) != (counts['placed'] > 0):
        raise ValueError('the game side answered something else')
    body = dict(counts, materials=seen['materials'], **covered(seen, ids))
    if seen['warnings']:
        body['warnings'] = seen['warnings']
    why = dict(hidden=HIDDEN, outside=OUTSIDE)[seen['code']] if seen['code'] else seen['reason']
    if why or not counts['placed'] + counts['joined_existing']:
        body['reason'] = why or UNCLEAR
    return body


def render(wanted, seen, ids):
    """seen: what the game side answered. ids gets the new order of a single blueprint and what canceled_with_blueprint names."""
    if 'error' in seen:
        raise refusal(wanted, seen['error'], seen['more'])
    if wanted['path'] is not None:
        return drawn(seen, ids)
    if not seen['accepted']:
        return dict(accepted=False, reason=HIDDEN if seen.get('hidden') else seen['reason'] or UNCLEAR)
    if not seen['materials'] or not all(isinstance(m, str) for m in seen['materials']):
        raise ValueError('the game side answered something else')
    ids.give([seen['key']])
    body = dict(accepted=True, id=ids[seen], materials=seen['materials'], **covered(seen, ids))
    if seen['warnings']:
        body['warnings'] = seen['warnings']
    return body
