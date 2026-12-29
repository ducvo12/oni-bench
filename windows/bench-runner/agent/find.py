"""The answer of find, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/FindReader.cs) reads the things of one kind that the player can see in one world, by the rules of the map and with the keys that the
other tools use. This module validates a request, chooses by name and view, orders and counts, and only then gives short IDs to the rows that it returns.
So what a name, the view or the limit leaves out takes none, and nothing says that it is there except `total`.
"""
from map_boards import FAR, Ids, Refused, corner, shown_mass
from orders import plain

SIZED = ['id', 'type', 'x', 'y', 'w', 'h']
FIELDS = dict(element=['type', 'x', 'y', 'kg'], debris=['id', 'type', 'x', 'y', 'kg', 'count'], building=SIZED, utility=SIZED, plant=SIZED,
              critter=['id', 'type', 'name', 'x', 'y'], geyser=SIZED, feature=SIZED, duplicant=['id', 'type', 'name', 'x', 'y'],
              stored=['building_id', 'type', 'x', 'y', 'kg', 'count'])
KINDS = list(FIELDS)

DESCRIPTION = '\n\n'.join([
    'Lists the revealed things of one kind in one world, also those outside the view of get_map, with their coordinates. `kind` is required:',
    'element: what fills a tile, such as natural rock, a liquid or a gas, one row per tile. Needs `query`. Solid tiles that somebody built are not included. '
    'debris: loose items. building: finished buildings, so {"kind":"building"} lists them all. utility: finished wires, pipes, rails and their bridges. A joint plate is a building and a utility. '
    'plant, critter, duplicant. geyser: also vents and volcanoes. feature: ruins and other things of the world that nobody built. stored: what buildings hold, one row per stack.',
    '`query` lists exact names, for example {"kind":"element","query":["Water","Polluted Water"]}. A row matches if its type is one of them, or the name that the thing has in the game, such as that of a duplicant or a renamed building. '
    'Upper and lower case and spaces make no difference. Part of a name finds nothing. For stored it is the name of the item. Without `query` you get everything of the kind.',
    'The search covers the whole world that get_map shows, or the viewable world in `world`. `viewport_only` true restricts it to the saved view of that world. The view itself never changes.',
    'Rows go from top to bottom and left to right. Supply `x` and `y` together to get the nearest first instead: the straight-line distance from there to the nearest revealed tile of the thing within the search. '
    'That says nothing about paths. The point can be anywhere. `total` counts all matches, and `limit` returns only the first so many rows of them, for example {"kind":"debris","query":["Copper Ore"],"x":100,"y":80,"limit":3}.',
    'The columns are ' + '. '.join(f'{", ".join(k for k in KINDS if FIELDS[k] == columns)}: {", ".join(columns)}' for columns in dict.fromkeys(map(tuple, FIELDS.values())) for columns in [list(columns)]) + '. '
    '`x`, `y` is the bottom-left tile, also if another tile is the nearest one. `count` is for what the game counts, else null. A stack in a building has no ID of its own. Use its `building_id`, or the `id` of anything else, with `inspect_id` for details.',
    'Without a match the answer is {"total":0}. That says nothing about unrevealed tiles, which are never searched. Orders are in get_orders. `incomplete` true means that something could not be read and is missing. '
    'An invalid request or an unavailable world returns an error.'])


TOOL = dict(name='find', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['kind'], properties=dict(
    kind=dict(type='string', enum=KINDS),
    query=dict(type='array', minItems=1, items=dict(type='string'), description='Exact names, such as "Sandstone". Required for element.'),
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    viewport_only=dict(type='boolean', description='Only what is in the saved view of the world. Default false.'),
    x=dict(type='integer', minimum=-FAR, maximum=FAR, description='With y: sort by the distance from this point.'),
    y=dict(type='integer', minimum=-FAR, maximum=FAR, description='With x: sort by the distance from this point.'),
    limit=dict(type='integer', minimum=1, description='The most rows to return. Omit it for all.'))))


def settle(given):
    """The request with every parameter. world is None for the current one."""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    kind = given.get('kind')
    if not isinstance(kind, str) or kind not in KINDS:
        raise Refused(f'kind is required and must be one of {", ".join(KINDS)}.')
    if 'query' in given:
        query = given['query']
        if not isinstance(query, list) or not query or not all(isinstance(name, str) and name.strip() for name in query):
            raise Refused('query must be a list with at least one name.')
    elif kind == 'element':
        raise Refused('element needs query, a list of names such as ["Sandstone"].')
    if 'world' in given and type(given['world']) is not int:
        raise Refused('world must be an integer.')
    if type(given.get('viewport_only', False)) is not bool:
        raise Refused('viewport_only must be true or false.')
    if ('x' in given) != ('y' in given):
        raise Refused(f'x and y must be given together: {"y" if "x" in given else "x"} is missing.')
    for key in 'xy':
        if key in given and (type(given[key]) is not int or not -FAR <= given[key] <= FAR):
            raise Refused(f'{key} must be an integer from {-FAR} to {FAR}.')
    if 'limit' in given and (type(given['limit']) is not int or given['limit'] < 1):
        raise Refused('limit must be a positive integer.')
    return dict(kind=kind, names={plain(name) for name in given['query']} if 'query' in given else None, world=given.get('world'),
                viewport_only=given.get('viewport_only', False), origin=(given['x'], given['y']) if 'x' in given else None, limit=given.get('limit'))


def call(world, kind):
    """The numbered call to the game side."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    return f'find|{world}|{kind}'


def matches(wanted, seen):
    """(the revealed cells, the key or None, the columns after the ID) of everything that has one of the names"""
    kind, names = wanted['kind'], wanted['names']
    if kind == 'element':
        chosen = {n: name for n, name in enumerate(seen['names']) if plain(name) in names}
        for n, x, y, kg in seen['cells']:
            if n in chosen:
                yield [(x, y)], None, [chosen[n], x, y, shown_mass(kg)]
        return
    for o in seen['objects']:
        cells, (x, y, w, h) = list(zip(o['at'][::2], o['at'][1::2], strict=True)), o['rect']
        if kind == 'stored':
            for type_, kg, count in o['goods']:
                if names is None or plain(type_) in names:
                    yield cells, o['key'], [type_, x, y, None if kg is None else shown_mass(kg), count]
        elif names is None or plain(o['type']) in names or plain(o['name']) in names:
            yield cells, o['key'], [o['type'], *(
                [x, y, shown_mass(o['kg']), o['count']] if kind == 'debris' else
                [None if o['name'] == o['type'] else o['name'], x, y] if kind in ('critter', 'duplicant') else [x, y, w, h])]


def render(wanted, view, seen, known, last):
    """(the answer, the IDs after it). view: the saved viewport if only that counts, else None."""
    ids, found = Ids(known, last), []
    left, bottom = corner(view) if view else (0, 0)
    for cells, key, row in matches(wanted, seen):
        if view:
            cells = [(x, y) for x, y in cells if left <= x < left + view['w'] and bottom <= y < bottom + view['h']]
        if not cells:
            continue
        away = min((x - wanted['origin'][0]) ** 2 + (y - wanted['origin'][1]) ** 2 for x, y in cells) if wanted['origin'] else 0
        # Where the ID decides, an object that has none yet comes after the others, because it gets the next one.
        tie = (0,) if key is None else (known.get(key, last + 1), len(key), key)
        found.append(((away, *min((-y, x) for x, y in cells), *tie), key, row))
    found.sort(key=lambda f: f[0])
    body, found = dict(total=len(found)), found[:wanted['limit']]
    if wanted['kind'] != 'element':
        ids.give(key for _, key, _ in found)
        found = [(None, None, [ids.known[key], *row]) for _, key, row in found]
    if found:
        body['results'] = dict(fields=FIELDS[wanted['kind']], rows=[row for *_, row in found])
    if seen['faults']:
        body['incomplete'] = True
    return body, ids
