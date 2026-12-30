"""get_events: what happened during the last advance in which time passed. The contract is research/mcp-design.md.

The rows are in the file advance.<n> that the game side wrote at the end of that advance (game/AdvanceWatch.cs), with the visibility of the moment at which something happened. They stay
the same until time passes again. IDs are given only to what is returned.
"""
from configuration import Refusal
from map_boards import Ids
from orders import ACTIONS

EVENTS = ['order_completed', 'order_cancelled', 'research_completed', 'duplicant_death', 'printing_pod_available', 'alert_raised', 'alert_cleared', 'automated_notifier']
FIELDS = ['cycle', 'seconds', 'event', 'world', 'id', 'details']

DESCRIPTION = '\n\n'.join([
    'Lists what happened during the last `advance` in which time passed, from the first to the last event. An `advance` that returned at once with `elapsed` 0 leaves the list as it is. The next one that lets time pass replaces it, also if nothing happens. '
    'Earlier events are not kept anywhere, so save what you still need.',
    'All parameters are optional and choose rows. A row has to match every one that you supply, with any of its values: `world`, `events`, `actions` (those of `get_orders`) and `ids`, which are IDs of orders or objects, also of a building that was the result. For example, '
    '{"events":["order_completed"],"actions":["build","dig"]}.',
    'The answer is one table with `cycle`, `seconds` of the cycle, `event`, `world`, `id` and `details`. World and ID are null for what belongs to the whole colony or cannot be seen. {} means that nothing matches. The events:\n'
    '- order_completed, with the ID that the order had, its `action` and for a building `result_id`, the ID of the finished building\n'
    '- order_cancelled, for orders that the game took back by itself, with `action`\n'
    '- research_completed with `name`, and duplicant_death with `name` and `cause`\n'
    '- printing_pod_available, once when there is a new choice\n'
    '- alert_raised with `severity` and `title`, and alert_cleared for alerts that stay as long as what they are about. The ID is that of the object.\n'
    '- automated_notifier with `title`, when one was triggered',
    'What you order, cancel or set yourself is not listed, and neither is an order that disappears without being completed or cancelled. `incomplete` true means that something may be missing. Reading the events changes nothing, and alerts do not count as seen.'])


def some(items, what):
    return dict(type='array', minItems=1, items=items, description=what)


TOOL = dict(name='get_events', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it for all worlds and the colony.'),
    events=some(dict(type='string', enum=EVENTS), 'Only these events.'), actions=some(dict(type='string', enum=ACTIONS), 'Only orders with one of these actions.'),
    ids=some(dict(type='integer', minimum=1), 'Only events about these orders and objects.'))))


def wrong(message):
    return Refusal(dict(error='invalid_parameter', message=message))


def settle(given):
    """The filters that are used"""
    if not isinstance(given, dict):
        raise wrong('The arguments must be an object.')
    unknown = sorted(set(given) - {'world', 'events', 'actions', 'ids'})
    if unknown:
        raise wrong(f'Unknown parameter {unknown[0][:60]!r}.')
    if 'world' in given and type(given['world']) is not int:
        raise wrong('world must be an integer.')
    for key in 'events', 'actions', 'ids':
        if key in given and (not isinstance(given[key], list) or not given[key]):
            raise wrong(f'{key} must be a list with at least one value.')
    for key, allowed in ('events', EVENTS), ('actions', ACTIONS):
        if not all(isinstance(v, str) and v in allowed for v in given.get(key, [])):
            raise wrong(f'The {key} are {", ".join(allowed)}.')
    if not all(type(i) is int and i > 0 for i in given.get('ids', [])):
        raise wrong('ids must be positive integers.')
    return dict(given)


def render(wanted, seen, known, last):
    """(the answer, the IDs after it). seen: the content of advance.<n>, or None before the first one."""
    ids, rows = Ids(known, last), []
    for r in seen['rows'] if seen else []:
        if r['event'] not in EVENTS:
            raise ValueError('the game side answered something else')
        if 'world' in wanted and r['world'] != wanted['world'] or 'events' in wanted and r['event'] not in wanted['events'] or 'actions' in wanted and r['details'].get('action') not in wanted['actions'] \
                or 'ids' in wanted and not {known.get(r['key']), known.get(r['made'])} & set(wanted['ids']):
            continue
        ids.give([k for k in (r['key'], r['made']) if k is not None])
        details = {k: v for k, v in r['details'].items() if v is not None}
        if r['made'] is not None:
            details['result_id'] = ids.known[r['made']]
        rows.append([r['cycle'], r['seconds'], r['event'], r['world'], None if r['key'] is None else ids.known[r['key']], details or None])
    body = dict(events=dict(fields=FIELDS, rows=rows)) if rows else {}
    if seen and seen['faults']:
        body['incomplete'] = True
    return body, ids
