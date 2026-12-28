"""get_configure and configure: the settings of one object. The contract is research/mcp-design.md.

The game side (game/Configurator.cs and Controls.cs) knows the settings, checks a request against the object as it is now and changes nothing unless all
of it is valid. This module checks the shape of a call and translates between the run's short IDs and the game's keys, in both directions.
"""
import base64
import json
import re

from map_boards import Ids, Refused

MARK = '\x01'               # the game side puts this before the key of an object
LONGEST = 100_000           # of a coded request. The longest real one is a storage bin with every material, about 6000
HUGE = 10 ** 15             # more than any limit of the game, and still exact on the other side

DISCOVER = '\n\n'.join([
    'Lists the settings of one object that you can change now, such as the accepted materials of a storage bin, a threshold of a sensor, a door or a recipe queue. It is optional. '
    'If you already know a setting, call `configure` directly. Supply the `id` that another tool returned.',
    'Returns `id`, the object `type` and `settings`, an object with the writable names. Each has a `type`: boolean, integer, number, text, choice, list, map or location, with `unit`, '
    '`min` and `max` where they apply. Small fixed sets of values are in `choices`. `nullable` means that null is a value too, and `or` names a word that is allowed instead of a number.',
    'Set `include_options` to true to also receive `options` for the other choices, lists and maps: every material, recipe, duplicant or place that can be chosen now. These lists can be long. An '
    'option is a name, or an object with `name`, for some with `id`, and with what the game shows about it. An option with `available` false cannot be chosen now.',
    'A setting with `unavailable` exists but is blocked, for the given reason. `incomplete` true means that some controls of this object could not be read. The current values are '
    'not included: `inspect_id` returns them. Reading the settings changes nothing.',
    'Errors: `object_unavailable` for an ID that is unknown, gone or cannot be seen, and `not_configurable` for an object without settings.'])

CHANGE = '\n\n'.join([
    'Changes settings of one object, for example {"id":42,"settings":{"capacity_kg":5000,"sweep_only":true}}. The names, limits and options are those of `get_configure`. Settings that you '
    'omit stay as they are.',
    'Give a choice by its name, and an object or duplicant by its integer ID. A list replaces the whole previous selection, for example {"accepted":["Copper Ore","Sandstone"]}. A map changes only the '
    'entries that you give, for example {"recipes":{"Copper":5,"Steel":"forever"}} or {"access":{"12":"neither"}}. A location is {"q":3,"r":-1}.',
    'All settings of a call are checked together before the first one is changed. If one is invalid, nothing changes.',
    'Returns `id`, `applied` with the settings that have changed at once, and `pending` with those that still wait, in most cases for a duplicant to carry out an errand. Either is absent if it is empty. '
    'Asking for a value that is already set is fine.',
    'Errors name the affected `setting` and the limits: `object_unavailable`, `not_configurable`, `empty_settings`, `invalid_setting` for an unknown name, `invalid_value`, `out_of_range`, '
    '`conflicting_settings`, and `setting_unavailable` for a control or an option that cannot be used now. After `not_fully_applied` the game failed in the middle. Only what is listed '
    'under `applied` and `pending` has certainly changed.'])

ID = dict(type='integer', minimum=1, description='The ID of an object, from another tool.')
TOOLS = [
    dict(name='get_configure', description=DISCOVER, inputSchema=dict(type='object', additionalProperties=False, required=['id'], properties=dict(
        id=ID, include_options=dict(type='boolean', description='Also list every option. Default: false.')))),
    dict(name='configure', description=CHANGE, inputSchema=dict(type='object', additionalProperties=False, required=['id', 'settings'], properties=dict(
        id=ID, settings=dict(type='object', description='The new values by the names of get_configure.'))))]


class Refusal(Refused):
    """An error with its details for the agent."""

    def __init__(self, body):
        super().__init__(' '.join(str(body[k]) for k in ('error', 'setting', 'message') if k in body))
        self.body = body


def settle(name, given):
    """The arguments, complete. Whether the settings exist and fit is up to the game side."""
    other = 'settings' if name == 'configure' else 'include_options'
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {'id', other})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if type(given.get('id')) is not int:
        raise Refused('id must be an integer.')
    if name == 'configure':
        if not isinstance(given.get('settings'), dict):
            raise Refused('settings must be an object.')
        return dict(id=given['id'], settings={k: sound(v, k) for k, v in given['settings'].items()})
    if type(given.get('include_options', False)) is not bool:
        raise Refused('include_options must be true or false.')
    return dict(id=given['id'], include_options=given.get('include_options', False))


def sound(value, setting):
    """The same value with numbers that the game side can read. Whatever is cut here is out of every range."""
    if isinstance(value, dict):
        return {k: sound(v, setting) for k, v in value.items()}
    if isinstance(value, list):
        return [sound(v, setting) for v in value]
    if type(value) in (int, float):
        if value != value:
            raise Refusal(dict(error='invalid_value', setting=setting[:60], message='Expected a number.'))
        if abs(value) > HUGE:
            return HUGE if value > 0 else -HUGE
    return value


def mentioned(value):
    """Everything in a request that can be an ID: integers, and the names in maps."""
    if isinstance(value, dict):
        for name, inner in value.items():
            if re.fullmatch('[1-9][0-9]{0,8}', name):
                yield int(name)
            yield from mentioned(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from mentioned(inner)
    elif type(value) is int:
        yield value


def call(name, wanted, known):
    """The numbered call to the game side. An ID that was never given to the agent does not get there."""
    keys = {number: key for key, number in known.items()}
    if wanted['id'] not in keys:
        raise Refusal(dict(error='object_unavailable'))
    if name == 'get_configure':
        more = str(int(wanted['include_options']))
    else:
        ids = {str(n): keys[n] for value in wanted['settings'].values() for n in mentioned(value) if n in keys}
        more = base64.urlsafe_b64encode(json.dumps(dict(settings=wanted['settings'], ids=ids)).encode()).decode().rstrip('=')
        if len(more) > LONGEST:
            raise Refused('The settings are too long for one call.')
    line = f'{name}|{keys[wanted["id"]]}|{more}'
    assert re.fullmatch(r'(get_configure|configure)\|o-?[0-9]+(:[a-z0-9:]*)?\|[A-Za-z0-9_-]+', line)
    return line


def named(value, ids, name=False):
    """The same value with short IDs for the keys of the game side. name: it is a name in an object, which JSON allows only as text."""
    if isinstance(value, dict):
        return {named(k, ids, True): named(v, ids) for k, v in value.items()}
    if isinstance(value, list):
        return [named(v, ids) for v in value]
    if isinstance(value, str) and value.startswith(MARK):
        ids.give([value[1:]])
        n = ids.known[value[1:]]
        return str(n) if name else n
    return value


def render(number, seen, known, last):
    """(the answer or the error of the game side, the IDs after it)"""
    ids = Ids(known, last)
    body = {k: named(v, ids) for k, v in seen.items() if k not in ('applied', 'pending') or v}
    if 'error' in body:
        return body, ids
    if not ('settings' in body and 'type' in body or set(body) and set(body) <= {'applied', 'pending'}):
        raise ValueError('the game side answered something else')
    return dict(id=number, **body), ids
