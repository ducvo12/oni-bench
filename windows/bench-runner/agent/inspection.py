"""inspect_cell, inspect_id and inspect_dupe: what the player can see about tiles, objects and duplicants. The contract is research/mcp-design.md.

The game side (game/InspectReader.cs) finds the targets, leaves out everything hidden or filtered and reads one record for each object. This module checks
the shape of a request before anything is looked up, gives the records their columns, rounds as the game does and turns the game's keys into short IDs.
"""
import re

from colony_status import FIELDS as STATUS, plain
from configuration import MARK, Refusal, named
from map_boards import FAR, Ids, OXYGEN, number, rounded, shown_kcal, shown_kilojoules, shown_mass, shown_plain, shown_watts

FILTERS = ['environment', 'buildings', 'utilities', 'duplicants', 'critters', 'plants', 'debris', 'orders', 'room']
GERMS = ['germ_type', 'germ_count']
PLACE = ['world', 'x', 'y']
BUILDING = ['id', 'type', 'name', *PLACE, 'w', 'h', 'orientation', 'materials', 'temperature_c', *GERMS, 'health', 'max_health', 'damage', 'enabled', 'operational',
            'active', 'priority', 'status', 'assigned_to', 'users']
# The columns of every table, in the order of an answer. The game side leaves out what does not apply, and that becomes null.
FIELDS = dict(
    environment=['x', 'y', 'element', 'state', 'kg', 'temperature_c', *GERMS, 'breathability', 'hardness', 'digging_skill', 'light_lux', 'decor', 'radiation_rads_per_cycle'],
    room=['x', 'y', 'type', 'size', 'bonuses', 'requirements'],
    buildings=BUILDING,
    utilities=[*BUILDING, 'net', 'links'],
    ports=['building_id', 'net', 'role', 'x', 'y', 'direction', 'connected'],
    signals=['building_id', 'role', 'x', 'y', 'channel', 'signal'],
    circuits=['building_id', 'state', 'used_w', 'capacity_w', 'potential_load_w', 'generated_w', 'potential_generation_w', 'stored_kj'],
    contents=['building_id', 'type', 'kg', 'count', 'temperature_c', *GERMS],
    power=['building_id', 'role', 'watts', 'rated_w', 'stored_kj', 'capacity_kj'],
    details=['building_id', 'kind', 'text'],
    storage=['building_id', 'type', 'kg', 'count', 'temperature_c', *GERMS, 'kcal', 'freshness', 'freshness_pct'],
    configuration=None,             # one column for each setting that occurs
    pending_configuration=None,
    recipes=['building_id', 'recipe', 'queued', 'progress_pct', 'ingredients', 'products', 'seconds'],
    orders=['id', 'action', 'target', *PLACE, 'w', 'h', 'orientation', 'priority', 'progress_pct', 'status', 'reachable', 'building_id', 'debris_id'],
    requested_changes=['order_id', 'setting', 'requested', 'current', 'unit'],
    materials=['order_id', 'material', 'requested_kg', 'delivered_kg'],
    plants=['id', 'type', *PLACE, 'w', 'h', 'species', 'variant', 'mutations', 'wild', 'growth_pct', 'growing', 'harvest_ready', 'auto_harvest', 'yield', 'wilting', 'wilting_causes',
            'temperature_c', *GERMS, 'status'],
    plant_conditions=['id', 'condition', 'met', 'value', 'min', 'max', 'unit', 'needs'],
    critters=['id', 'type', 'name', *PLACE, 'species', 'variant', 'stage', 'wild', 'wildness_pct', 'health', 'max_health', 'age_cycles', 'lifespan_cycles', 'happiness', 'calories_kcal',
              'max_calories_kcal', 'reproduction_pct', 'groomed', 'temperature_c', 'comfort_min_c', 'comfort_max_c', *GERMS, 'status'],
    egg_chances=['id', 'egg', 'chance_pct'],
    diet=['id', 'eats', 'kcal_per_kg', 'produces', 'conversion_pct'],
    products=['id', 'source', 'product', 'amount'],
    debris=['id', 'type', *PLACE, 'kg', 'count', 'temperature_c', *GERMS, 'kcal', 'freshness', 'freshness_pct', 'incubation_pct', 'viability_pct', 'status'],
    duplicants=STATUS['duplicants'],
    morale=['id', 'kind', 'source', 'value'],
    attributes=['id', 'attribute', 'level', 'value'],
    attribute_modifiers=['id', 'attribute', 'source', 'value'],
    effects=['id', 'effect', 'cause', 'remaining_cycles', 'modifiers'],
    health_conditions=['id', 'kind', 'condition', 'severity', 'cause', 'remaining_cycles'],
    equipment=['id', 'slot', 'item', 'durability_pct', 'oxygen_pct', 'fuel_pct', 'battery_pct'],
    vitals=['id', 'vital', 'value'])
PERSON = ['id', 'name', *PLACE, 'activity', 'status', 'chore', 'destination', 'destination_id', 'destination_x', 'destination_y', 'stress_pct', 'health', 'max_health', 'health_state',
          'calories_kcal', 'max_calories_kcal', 'breath_pct', 'bladder_pct', 'stamina_pct', 'body_temperature_c', 'morale', 'required_morale', 'skill_points', 'skills', 'interests',
          'traits', 'schedule', 'schedule_block']
CIRCUIT = dict(I='Inactive', A='Safe', S='Strained', X='Overloaded')
PLACED = 'environment', 'room'      # without an owner. They stay in the order of the request

COMMON = [
    'Returns only what the player can see now, in tables with `fields` and `rows`. A table without rows is absent, and an answer without anything is {}. A column that does not apply is null. '
    'Every distinct object has one row, however many of the targets it occupies. `incomplete` true means that some details could not be read.',
    'buildings also has geysers and ruins, utilities has wires, pipes, rails and their bridges. Tables with `building_id` belong to these two: ports, signals (ribbon `channel` 1–4), circuits '
    '(the numbers of the whole circuit), contents (what a pipe or rail carries here), power, details (the game’s own effects, requirements and sensor readings), storage (every stored stack), configuration (the '
    'values of the settings of `configure` that hold now), pending_configuration (the requested values of those that still wait, in most cases for a duplicant) and recipes (those in the queue). materials and requested_changes belong to an order by `order_id`. An order move_to is at its destination and names the item in `debris_id`. An order configure names its object in `building_id`, and requested_changes has what was asked for and what holds until then, or for an action done once the setting "action" with its name. All other tables use `id`: '
    'plant_conditions for plants, and egg_chances, diet, products, effects and vitals for critters.',
    'Stored stacks have no ID. A loose stack keeps its ID as long as the same stack exists, also when it moves, shrinks or takes in another one. The ID of anything that is gone is never used again. A critter that grows up keeps its ID. '
    '`reachable` is null if the game does not tell. duplicants has only the columns of `get_status`. Use `inspect_dupe` for more.']
FAILED = 'An unknown, destroyed or inaccessible ID is a row in errors with `object_unavailable`. The others are still returned.'
CELL = '\n\n'.join([
    'Shows everything about one tile or an explicit list of tiles, for example {"cells":[[100,98],[101,98]],"filters":["buildings","debris"]}. Give each tile as [x, y]. Omit `world` for the '
    'world that get_map shows. Tiles outside the current view are allowed, and the view does not change.',
    'The `filters` are ' + ', '.join(FILTERS) + '. Omit them for all nine. environment is the material of the tile itself with its readings, and room is the room that it is in, null outside '
    'a recognized room. Both have one row for each tile. Objects do not tell which of the tiles they were found on.',
    *COMMON,
    'A tile that cannot be read is a row in errors with `unrevealed` or `out_of_bounds`. The others are still returned. An invalid request returns only an error: `empty_targets`, `invalid_cell`, '
    '`invalid_filter`, `empty_filters`, `world_unavailable` or `invalid_parameter`.'])
ID = '\n\n'.join([
    'Shows everything about objects and orders by their IDs from other tools, for example {"ids":[42,57]}, in any world you can view. The records are the same as those of `inspect_cell`.',
    *COMMON, FAILED + ' An invalid request returns only an error: `empty_targets`, `invalid_id` or `invalid_parameter`.'])
DUPE = '\n\n'.join([
    'Shows duplicants in detail, by their IDs, for example {"ids":[1,2]}: condition, activity, the current chore and its visible destination, morale, skills, interests, traits and schedule.',
    'More tables with the same `id`: morale (what adds to the current and the required morale), attributes with their levels, attribute_modifiers, effects (`remaining_cycles` is null without an end), '
    'health_conditions, equipment (clothing and suits) and vitals (everything else the game measures). Tables have `fields` and `rows`. A table without rows is absent, and a column that does not apply is null. '
    '`incomplete` true means that some details could not be read.',
    FAILED + ' A visible object that is not a duplicant gives `not_duplicant`. An invalid request returns only an error: `empty_targets`, `invalid_id` or `invalid_parameter`.'])


def by_id(name, description, what):
    return dict(name=name, description=description, inputSchema=dict(type='object', additionalProperties=False, required=['ids'], properties=dict(
        ids=dict(type='array', minItems=1, items=dict(type='integer', minimum=1), description=what))))


TOOLS = [
    dict(name='inspect_cell', description=CELL, inputSchema=dict(type='object', additionalProperties=False, required=['cells'], properties=dict(
        cells=dict(type='array', minItems=1, items=dict(type='array', minItems=2, maxItems=2, items=dict(type='integer')), description='The tiles, each as [x, y].'),
        filters=dict(type='array', minItems=1, items=dict(type='string', enum=FILTERS), description='What to return. Omit for everything.'),
        world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for the current world.')))),
    by_id('inspect_id', ID, 'IDs of objects or orders.'), by_id('inspect_dupe', DUPE, 'IDs of duplicants.')]


def wrong(code, message=None):
    return Refusal(dict(error=code, **(dict(message=message) if message else {})))


def settle(name, given):
    """The arguments, complete and without repeats. Nothing has been looked up yet."""
    cells = name == 'inspect_cell'
    target = 'cells' if cells else 'ids'
    if not isinstance(given, dict):
        raise wrong('invalid_parameter', 'The arguments must be an object.')
    unknown = sorted(set(given) - {target, *(['filters', 'world'] if cells else [])})
    if unknown:
        raise wrong('invalid_parameter', f'Unknown parameter {unknown[0][:60]!r}.')
    targets, bad = given.get(target, []), 'invalid_cell' if cells else 'invalid_id'
    if targets == []:
        raise wrong('empty_targets')
    if not isinstance(targets, list):
        raise wrong(bad, f'{target} must be a list.')
    if not cells:
        if not all(type(n) is int for n in targets):
            raise wrong(bad, 'Every ID must be an integer.')
        return dict(ids=list(dict.fromkeys(targets)))
    if not all(isinstance(c, list) and len(c) == 2 and all(type(n) is int for n in c) for c in targets):
        raise wrong(bad, 'Every cell must be [x, y] with two integers.')
    filters = given.get('filters', FILTERS)
    if filters == []:
        raise wrong('empty_filters')
    if not isinstance(filters, list) or not all(isinstance(f, str) and f in FILTERS for f in filters):
        raise wrong('invalid_filter', f'The filters are {", ".join(FILTERS)}.')
    if type(given.get('world', 1)) is not int:
        raise wrong('invalid_parameter', 'world must be an integer.')
    if not 1 <= given.get('world', 1) <= 9999:
        raise wrong('world_unavailable')
    return dict(cells=list(dict.fromkeys(map(tuple, targets))), filters=[f for f in FILTERS if f in filters], world=given.get('world'))


def call(name, wanted, active, known):
    """The numbered call to the game side, or None if it cannot know any of the IDs. What is outside every world, or was never given to the agent, does not get there."""
    if name == 'inspect_cell':
        near = [c for c in wanted['cells'] if max(map(abs, c)) <= FAR] or [(-FAR, -FAR)]          # one that is outside, to learn about the world
        line = f'{name}|{wanted["world"] or active}|{";".join(f"{x},{y}" for x, y in near)}|{",".join(wanted["filters"])}'
        assert re.fullmatch(r'inspect_cell\|[0-9]{1,4}\|[0-9,;-]+\|[a-z,]+', line)
        return line
    keys = {number: key for key, number in known.items()}
    own = [keys[n] for n in wanted['ids'] if n in keys]
    line = f'{name}|{",".join(own)}'
    assert not own or re.fullmatch(r'inspect_(id|dupe)\|(o-?[0-9]+(g[0-9]+)?(:[a-z0-9:]*)?,?)+', line)
    return line if own else None


# ---- the answer

def degrees(value):
    return number(rounded(value, '0.1' if abs(value) >= .1 else '0.0001'))


def shown(field, value, unit=None):
    """A number with the digits of the game."""
    if type(value) not in (int, float):
        return value
    if field == 'kg' or field.endswith('_kg') or unit in ('kg', 'kg per cycle'):
        return shown_mass(value)
    if field.endswith('_c') or unit == '°C':
        return degrees(value)
    if field == 'watts' or field.endswith('_w'):
        return shown_watts(value)
    if field.endswith('_kj'):           # the game side gives joules
        return shown_kilojoules(value)
    if field.endswith('kcal'):
        return shown_kcal(value)
    if field == 'kcal_per_kg' or field.startswith('radiation') or unit == 'rads per cycle':
        return shown_plain(value)
    return number(rounded(value, '0.01')) if field == 'decor' else plain(value)


def record(name, row, ids):
    if name.endswith('configuration') or name == 'requested_changes':  # exactly the values that configure takes
        return {k: named(v, ids) for k, v in row.items()}
    if name == 'environment':
        row = dict(row, breathability=OXYGEN.get(row['breathability']))
    elif name == 'circuits':
        row = dict(row, state=CIRCUIT[row['state']])
    return {k: named(shown(k, v, row.get('unit')), ids) for k, v in row.items()}


def render(name, wanted, seen, known, last):
    """(the answer, the IDs after it). seen: what the game side answered, or None if there was nothing to ask."""
    ids, body = Ids(known, last), {}
    seen = seen or dict(tables={}, places=[])
    tables = dict(seen['tables'])
    strange = set(tables) - set(FIELDS) - {'errors'}
    if strange:
        raise ValueError(f'the game side answered something else: {strange}')
    ids.give(key for key, *_ in sorted(seen['places'], key=lambda p: (p[1], -p[3], p[2], len(p[0]), p[0])))      # new ones in reading order
    failed = tables.pop('errors', [])
    for table, fields in FIELDS.items():
        rows = [record(table, r, ids) for r in tables.get(table, [])]
        if not rows:
            continue
        if fields is None:
            fields = list(dict.fromkeys(['building_id', *(k for r in rows for k in r)]))
        elif table == 'duplicants' and name == 'inspect_dupe':
            fields = PERSON
        extra = {k for r in rows for k in r} - set(fields)
        if extra:
            raise ValueError(f'{table} has no column for {extra}')
        if table not in PLACED:
            rows.sort(key=lambda r: r[fields[0]])
        body[table] = dict(fields=fields, rows=[[r.get(f) for f in fields] for r in rows])
    if name == 'inspect_cell':
        why = {(r['x'], r['y']): r['error'] for r in failed}
        why.update({c: 'out_of_bounds' for c in wanted['cells'] if max(map(abs, c)) > FAR})
        errors, fields = [[*c, why[c]] for c in wanted['cells'] if c in why], ['x', 'y', 'error']
    else:
        keys = {number: key for key, number in known.items()}
        why = {r['id'].removeprefix(MARK): r['error'] for r in failed}
        errors = [[n, why.get(keys.get(n), 'object_unavailable')] for n in wanted['ids'] if n not in keys or keys[n] in why]
        fields = ['id', 'error']
    if errors:
        body['errors'] = dict(fields=fields, rows=errors)
    if seen.get('faults'):
        body['incomplete'] = True
    return body, ids
