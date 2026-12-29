"""The answer of get_buildable, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/BuildReader.cs) reads every unlocked entry of the construction menu, in its order. This module validates a request, chooses the
entries and rounds the numbers as the menu does. What is not unlocked is not in the reading. Nothing is remembered, so a call leaves the state of the
other tools alone.
"""
from decimal import Decimal

from map_boards import Refused, number, rounded, shown_mass, shown_plain, shown_watts

LIST = ['category', 'type']
TABLES = dict(
    buildings=[*LIST, 'subcategory', 'name', 'description', 'flavor', 'w', 'h', 'orientations', 'placement', 'power_use_w', 'power_generation_w', 'heat_dtu_per_s', 'overheat_c', 'decor',
               'decor_radius'],
    details=['type', 'kind', 'inputs', 'text'],
    ports=['type', 'net', 'role', 'x', 'y', 'ribbon', 'name'],
    materials=['type', 'ingredient', 'needs', 'material', 'required', 'available', 'unit'],
    rocket_modules=['type', 'position', 'one_per_rocket', 'burden', 'engine_power', 'fuel_kg_per_distance', 'max_rocket_height'],
    material_details=['material', 'description', 'thermal_conductivity', 'specific_heat_capacity', 'overheat_change_c', 'decor_change_pct'],
    material_effects=['material', 'text'])

DESCRIPTION = '\n\n'.join([
    'Shows what can be built now: the unlocked entries of the construction menu, and the unlocked rocket modules in the category Modules once a Rocket Platform is unlocked. An entry '
    'stays in the list when its materials are missing. What still needs research is not listed. Omit all parameters for a table with the category and type of every entry, in the order of the menu.',
    'Supply `categories` for whole categories, `buildings` for single types, or both for everything that either names. For example, {"categories":["Oxygen"],"buildings":["Cot","Wire"]}. No entry is '
    'returned twice. `type` is the name that get_map and the inspection tools use. Upper and lower case and spaces make no difference. A name that is not in the menu now makes the whole '
    'call an error.',
    'With "details":true you also receive what the menu says about each entry, in these tables. Every table names the `type` that a row belongs to, and one without rows is left out. The whole menu with '
    'details is long, so choose entries.',
    '`buildings`: subcategory, name, description, size, `orientations`, `placement` rules in the words of the game, power, heat, overheat temperature, decor and its radius. The first orientation is the one '
    'that the building has when you place it without turning it, and w, h and the ports are for that one. null means that the menu shows nothing there.',
    '`details`: the lines of the info panel. `kind` is requirement (such as power, inputs with their rates or duplicant operation), effect (such as outputs with their rates) or building_type (for rooms). '
    '`inputs` names the process that a line belongs to, by what goes into it, or null.',
    '`ports`: where a pipe, wire, rail or signal connects. x and y count tiles from the bottom-left tile of the building, so {x:0, y:0} is that tile. `net` is power, liquid, gas, conveyor, automation or radbolt, `role` is '
    'input, output or bidirectional, and `ribbon` tells for automation whether the port takes an automation ribbon.',
    '`materials`: every discovered material that can be chosen, also without stock. A building with several ingredients needs one choice for each `ingredient` number. `needs` names what is asked for. `required` and `available` are in '
    'kg, or in units for what the game counts. `material` and `available` are null when nothing suitable was discovered yet. `available` is what the construction menu shows for the world: whole numbers without what is reserved, and a '
    'planetoid counts together with the rockets on it. get_resources counts each world alone. `available` is also null while the game has not counted the items of a world yet.',
    '`rocket_modules`: where a module goes in the rocket and what it adds to it.',
    'Add "material_details":true, which includes the details, for the properties of the materials in the table `material_details`: thermal conductivity in DTU/(m·s)/°C, specific heat capacity in DTU/g/°C and what a '
    'building made of it gains in overheat temperature and decor, and in `material_effects` the lines that the menu shows for them.',
    'Set `world` to another viewable world for its stock. Omit it for the world that get_map shows. This does not change your map view. The entries are the same for every world. This tool neither looks for a place '
    'nor checks one. An invalid request or an unavailable world returns an error.'])


def names(what):
    return dict(type='array', minItems=1, items=dict(type='string'), description=what)


TOOL = dict(name='get_buildable', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status, for its stock. Omit it for the world that get_map shows.'),
    categories=names('Categories of the construction menu to return, such as "Oxygen".'),
    buildings=names('Single building types to return, such as "Cot".'),
    details=dict(type='boolean', description='Also return what the menu says about each entry, its ports and its materials.'),
    material_details=dict(type='boolean', description='Also return the properties of the materials. Includes details.'))))


def settle(given):
    """(the world or None for the current one, the categories, the buildings, 0 for the list, 1 with details or 2 also with material details). None is a filter that is not used."""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'world' in given and type(given['world']) is not int:
        raise Refused('world must be an integer.')
    for key in 'categories', 'buildings':
        if key in given and (not isinstance(given[key], list) or not given[key] or not all(isinstance(n, str) for n in given[key])):
            raise Refused(f'{key} must be a list with at least one name.')
    for key in 'details', 'material_details':
        if type(given.get(key, False)) is not bool:
            raise Refused(f'{key} must be true or false.')
    if given.get('material_details') and given.get('details') is False:
        raise Refused('material_details includes details. Omit details or set it to true.')
    return given.get('world'), given.get('categories'), given.get('buildings'), 2 if given.get('material_details') else 1 if given.get('details') else 0


def call(world, depth):
    """The numbered call to the game side."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    return f'get_buildable|{world}|{depth}'


def plain(name):
    return ''.join(name.split()).casefold()


def choose(categories, buildings, entries):
    """The entries that a filter names, or all, in the order of the menu."""
    wanted = [{plain(n): n for n in chosen or []} for chosen in (categories, buildings)]
    there = [{plain(e[key]) for e in entries} for key in LIST]
    for what, chosen, known in zip(('category', 'building'), wanted, there):
        for name in chosen:
            if name not in known:       # the same words for one that does not exist and one that is not unlocked
                raise Refused(f'{chosen[name][:60]!r} is not a {what} in the construction menu now.')
    return entries if categories is None and buildings is None else [e for e in entries if plain(e['category']) in wanted[0] or plain(e['type']) in wanted[1]]


def step(value, digits='0.01'):
    return None if value is None else number(rounded(value, digits))


def counted(amount, unit):
    """What a building needs. A mass has the digits that the menu shows in kg or g."""
    if unit not in ('kg', 'units'):
        raise ValueError('the reading has another unit')
    amount = Decimal(repr(amount))
    return shown_mass(amount) if unit == 'kg' else shown_plain(amount)


def building(e):
    heat = None if e['heat'] is None else Decimal(repr(e['heat'])) * 1000       # shown in DTU, or in kDTU with two decimals
    return [e['category'], e['type'], e['group'], e['name'], e['description'], e['flavor'], e['w'], e['h'], e['orientations'], e['placement'],
            *(None if e[k] is None else shown_watts(e[k]) for k in ('uses', 'makes')), step(heat, '1' if heat is not None and abs(heat) <= 1000 else '10'), step(e['overheat'], '0.1'),
            step(e['decor']), step(e['radius'])]


def render(categories, buildings, depth, seen):
    chosen = choose(categories, buildings, seen['buildings'])
    if not depth:
        return dict(buildings=dict(fields=LIST, rows=[[e['category'], e['type']] for e in chosen])) if chosen else {}
    tables, used = {name: [] for name in TABLES}, {}
    for e in chosen:
        kind = e['type']
        tables['buildings'].append(building(e))
        tables['details'] += [[kind, *line] for line in e['details']]
        tables['ports'] += [[kind, *port] for port in e['ports']]
        for n, (tag, required) in enumerate(e['ingredients'], 1):
            need = seen['materials'][tag]
            for material, available, unit in need['choices'] or [[None, None, need['unit']]]:
                tables['materials'].append([kind, n, need['name'], material, counted(required, unit), step(available, '1'), unit])
                if material is not None:
                    used[material] = True
        if e['module'] is not None:
            m = e['module']
            tables['rocket_modules'].append([kind, m['position'], m['single'], step(m['burden']), step(m['power']), step(m['fuel']), m['height']])
    if depth > 1:
        for name in used:
            m = seen['known'][name]
            tables['material_details'].append([name, m['description'], step(m['conductivity'], '0.001'), step(m['heat'], '0.001'), step(m['overheat'], '0.1'),
                                               None if m['decor'] is None else step(Decimal(repr(m['decor'])) * 100)])
            tables['material_effects'] += [[name, text] for text in m['effects']]
    return {name: dict(fields=TABLES[name], rows=rows) for name, rows in tables.items() if rows}
