"""The answer of get_resources, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/ResourceReader.cs) reads every row of the Resources screen for one world, in the order of the screen. This module validates a request,
chooses the rows and rounds the amounts as the screen does. A row has no ID and nothing is remembered, so a call leaves the state of the other tools alone.
"""
from decimal import Decimal

from map_boards import Refused, shown_mass, shown_plain
from orders import plain

FIELDS = ['category', 'type', 'available', 'unit']

DESCRIPTION = '\n\n'.join([
    'Shows the Resources panel of the game for one world: how much of every discovered resource is available. Omit all parameters for the whole panel of the world that get_map '
    'shows. Supply `world` for another viewable world. That does not change your map view.',
    'The answer is one table with the fields category, type, available and unit, in the order of the panel. A row with a null `type` is the category itself, with the total that '
    'the panel shows for it. It can differ from the sum of its rows: both are rounded, and '
    'what is reserved is usually taken off the resource only.',
    'Supply `categories` for those categories with all their resources, `resources` for single resources, or both for everything that either names. For example, '
    '{"categories":["Agriculture"],"resources":["Oxygen","Fertilizer"]} returns the Agriculture row and its resources, and Oxygen. No row is returned twice. Use the names of '
    'the panel. Upper and lower case and spaces make no difference. A name that is not in the panel, such as a resource that has not been discovered yet, makes the whole call an error.',
    '`available` is what lies around or is stored in this world and is not reserved for an errand. It is not what is in the ground, in the air or in a liquid pool: Oxygen counts '
    'only in canisters, so it can be 0 in a colony that breathes well. A discovered resource without stock is listed with 0. Materials are in kg with the precision of the '
    'panel, so 20.7 t is 20700 kg. Food is in kcal. Everything else is counted in units. `available` is null while the game has not counted the items of a world yet.',
    'An invalid request or an unavailable world returns an error. Reading the resources changes nothing.'])


def names(what):
    return dict(type='array', minItems=1, items=dict(type='string'), description=what)


TOOL = dict(name='get_resources', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the world that get_map shows.'),
    categories=names('Categories to return with all their resources, such as "Agriculture".'),
    resources=names('Single resources to return, such as "Oxygen".'))))


def settle(given):
    """(the world or None for the current one, the categories, the resources), or None for a filter that is not used"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {'world', 'categories', 'resources'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'world' in given and type(given['world']) is not int:
        raise Refused('world must be an integer.')
    for key in 'categories', 'resources':
        if key in given and (not isinstance(given[key], list) or not given[key] or not all(isinstance(n, str) for n in given[key])):
            raise Refused(f'{key} must be a list with at least one name.')
    return given.get('world'), given.get('categories'), given.get('resources')


def call(world):
    """The numbered call to the game side."""
    if not 1 <= world <= 9999:
        raise Refused('World unavailable')
    return f'get_resources|{world}'


def shown(amount, unit):
    """[the amount, its unit]. A mass in kg with the digits that the panel shows in t, kg, g, mg or µg."""
    if unit not in ('kg', 'cal', 'units'):
        raise ValueError('the reading has another unit')
    if amount is not None:
        amount = Decimal(repr(amount))
        amount = shown_mass(amount) if unit == 'kg' else shown_plain(amount / 1000 if unit == 'cal' else amount)
    return [amount, 'kcal' if unit == 'cal' else unit]


def render(categories, resources, seen):
    """The rows that a filter names, or all, in the order of the panel."""
    everything = categories is None and resources is None
    wanted = [{plain(n): n for n in chosen or []} for chosen in (categories, resources)]
    rows, there = [], (set(), set())
    for category, resource, amount, unit in seen['rows']:
        group, single = plain(category), plain(resource or '')
        there[0].add(group)
        if resource is not None:
            there[1].add(single)
        if everything or group in wanted[0] or resource is not None and single in wanted[1]:
            rows.append([category, resource, *shown(amount, unit)])
    for what, chosen, known in zip(('category', 'resource'), wanted, there):
        for name in chosen:
            if name not in known:       # the same words for one that does not exist and one that was not discovered yet
                raise Refused(f'{chosen[name][:60]!r} is not a {what} in the Resources panel.')
    return dict(resources=dict(fields=FIELDS, rows=rows))
