"""The answer of get_status, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/StatusReader.cs) has already left out everything the player cannot see and gives every number as the game shows it. This module
validates a request, assigns the run's short IDs to the duplicants it returns, and leaves out information that an earlier answer has already given.
"""
from collections import Counter
import re

from map_boards import Ids, Refused, number

SECTIONS = ['time', 'population', 'worlds', 'duplicants', 'alerts', 'research', 'schedules', 'printing']
FIELDS = dict(
    worlds=['id', 'name', 'type', 'width', 'height', 'x_min', 'x_max', 'y_min', 'y_max', 'population', 'food_kcal'],
    duplicants=['id', 'name', 'world', 'status', 'stress_pct', 'health', 'morale'],
    alerts=['severity', 'title', 'count', 'world'],
    schedules=['name', 'current_block'])

DESCRIPTION = '\n\n'.join([
    'Shows the colony at a glance. Omit both parameters to receive all eight sections for all viewable worlds. Supply `sections` to receive only those. Supply '
    '`world` to restrict worlds, duplicants and local alerts to one world. Colony-wide information is always included: time, population, research, schedules, '
    'printing and alerts without a world.',
    'The sections are time (cycle, whole seconds since it began, 0–599, and whether it is night), population (all living duplicants), worlds, duplicants, '
    'alerts, research (the current project and its progress, or null when idle), schedules (what each one is doing now) and printing (whether the Printing Pod '
    'is ready, and the seconds until it is, as the game shows them, or null).',
    'worlds lists every planetoid and rocket interior you can view, with its size in tiles, inclusive coordinate limits, living duplicants and available food. '
    'Its `id` is what `world` means in every tool. Home is always 1 and an ID never changes or returns. `active_world` is the world that get_map shows, whatever '
    'you ask for here.',
    'duplicants uses the same IDs as get_map. `status` lists everything the game shows about a duplicant’s current state.',
    'alerts groups the game’s notifications by title, severity and world. The severities are critical, bad, minor and info. `world` is null if the notification '
    'does not point to a viewable world. An info alert is returned once: a later call leaves it out until it occurs again. The others stay as long as they are active.',
    'Tables have `fields` and `rows`. A requested table that is absent has no rows. An invalid request or an unavailable world returns an error and changes '
    'nothing. Reading the status never changes the colony or your saved map views.'])

TOOL = dict(name='get_status', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    world=dict(type='integer', minimum=1, description='The ID of one viewable world. Omit it for all.'),
    sections=dict(type='array', minItems=1, items=dict(type='string', enum=SECTIONS), description='What to return. Omit for everything.'))))


def settle(given):
    """The world, or None for all, and the sections in their fixed order. Changes nothing."""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {'world', 'sections'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'world' in given and type(given['world']) is not int:
        raise Refused('world must be an integer.')
    wanted = given.get('sections', SECTIONS)
    if not isinstance(wanted, list) or not wanted or not all(isinstance(s, str) for s in wanted):
        raise Refused('sections must be a list with at least one name.')
    for name in wanted:
        if name not in SECTIONS:
            raise Refused(f'Unknown section {name[:60]!r}. The sections are {", ".join(SECTIONS)}.')
    return given.get('world'), [s for s in SECTIONS if s in wanted]


def table(name, records):
    return {name: dict(fields=FIELDS[name], rows=[[r[f] for f in FIELDS[name]] for r in records])} if records else {}


def plain(value):
    """Whole numbers without a decimal point."""
    return number(repr(value)) if isinstance(value, float) else value


def render(sections, seen, active, known, after, given):
    """(the answer, the ID table that goes with it, the information given so far). active: the world get_map shows. given: earlier information."""
    ids, given, body = Ids(known, after), set(given), {}
    if set(seen) != set(sections):
        raise ValueError('the reading has other sections')
    for name in sections:
        got = seen[name]
        if name == 'worlds':
            body['active_world'] = active
            body.update(table(name, [dict(w, width=w['x_max'] - w['x_min'] + 1, height=w['y_max'] - w['y_min'] + 1, food_kcal=plain(w['food_kcal'])) for w in got]))
        elif name == 'duplicants':
            ids.give(d['key'] for d in got)
            people = [dict({k: plain(v) for k, v in d.items()}, id=ids[d]) for d in got]
            body.update(table(name, sorted(people, key=lambda d: d['id'])))
        elif name == 'alerts':
            fresh = [a for a in got if a['severity'] != 'info' or a['occurrence'] not in given]
            count = Counter((a['severity'], a['title'], a['world']) for a in fresh)       # keeps the order on the screen
            body.update(table(name, [dict(severity=s, title=t, count=n, world=w) for (s, t, w), n in count.items()]))
            given |= {a['occurrence'] for a in fresh if a['severity'] == 'info'}
        elif name == 'schedules':
            body.update(table(name, got))
        else:
            body[name] = {k: plain(v) for k, v in got.items()} if isinstance(got, dict) else got
    return body, ids, sorted(given)


def call(world, sections):
    """The numbered call to the game side."""
    if world is not None and not 1 <= world <= 9999:
        raise Refused('World unavailable')
    line = f'get_status|{world or 0}|{",".join(sections)}'
    assert re.fullmatch(r'get_status\|[0-9]{1,4}\|[a-z,]+', line)
    return line
