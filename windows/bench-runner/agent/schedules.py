"""The answers of get_schedules and set_schedule, from one call to the game each. The contract is research/mcp-design.md.

The game side (game/ScheduleReader.cs) reads the Schedule screen and changes what the player changes there. The letters of the activities are the same here and there, and
their names come from the game. A schedule has a key like every object, so it gets a number of the same sequence and keeps it until it is deleted.
"""
import base64

from configuration import Refusal
from map_boards import Refused
from orders import some

DAY, MOST = 24, 100         # blocks in a row, and rows in a schedule. The game has no limit for the rows
LONGEST = 64                # characters of a name, as in configure
LETTERS = 'BWDS'            # as in game/ScheduleReader.cs
FIELDS = ['schedule_id', 'name', 'blocks', 'current_row', 'shift_alarms', 'dupe_ids']
SETTINGS = 'name', 'blocks', 'shift_alarms'
ACTIONS = dict(create=((), SETTINGS), edit=(('schedule_id',), SETTINGS), assign=(('schedule_id', 'dupe_ids'), ()), delete=(('schedule_id',), ()))      # what each needs, and what it may have
REASONS = 'object_unavailable', 'not_duplicant'
OWN = 'o0:schedule:'

DESCRIPTION = '\n\n'.join([
    'Shows all schedules in the order of the Schedule screen of the game. A schedule tells its duplicants what to do in each of the 24 blocks of a cycle. An example: '
    '{"current_block":8,"legend":{"B":"Bathtime","W":"Work","D":"Downtime","S":"Bedtime"},"schedules":{"fields":["schedule_id","name","blocks","current_row","shift_alarms","dupe_ids"],"rows":[[42,"Default Standard Schedule","BWWWWWWWWWWWWWWWWWDDDSSS",0,true,[1,2]]]}}.',
    '- `current_block`: the block of now, 0–23. It is the same in every schedule.\n'
    '- `legend`: the letters in `blocks`, which are always the same.\n'
    '- `blocks`: one letter for each block. A schedule can have several rows of 24 blocks, one after another in this string. It follows one row a cycle, then the next, and after the last the first again.\n'
    '- `current_row`: the row of this cycle, from 0. So what the duplicants of a schedule should do now is the letter at `current_row` * 24 + `current_block`.\n'
    '- `shift_alarms`: whether the game shows a notification when work begins or ends in this schedule.\n'
    '- `dupe_ids`: who follows it. A duplicant inside something, such as a rocket capsule, is there too, with an own ID while it is there.',
    'A `schedule_id` stays the same until the schedule is deleted. Use `set_schedule` for changes. This moves no view and takes no game time.'])
CHANGE = '\n\n'.join([
    'Changes one schedule, as the Schedule screen of the game does. `action` is one of:',
    '- `create`: a new schedule without duplicants, for example {"action":"create","name":"Night Shift","blocks":"SSSWWWWWWWWWWWWWWWWDDDBW"}. It returns {"schedule_id":43}. What you leave out is as after a click on Add New Schedule: the name "New Schedule", '
    'the default blocks of the game and no shift alarms.\n'
    '- `edit`: changes `name`, `blocks` or `shift_alarms` of `schedule_id`, for example {"action":"edit","schedule_id":43,"name":"Evening Shift"}. What you leave out stays, and so do its duplicants. It returns how many of the given settings changed, for example {"changed":1,"unchanged":0}.\n'
    '- `assign`: moves `dupe_ids` to `schedule_id`, for example {"action":"assign","schedule_id":43,"dupe_ids":[1,2]}. Everybody is in one schedule, so they leave the other one. Those who are there already stay. It returns {"changed":2,"unchanged":0}. If somebody cannot be moved, '
    'the others are moved anyway, and `errors` has a row for each failure: `object_unavailable` (unknown, dead, gone or cannot be seen) or `not_duplicant`.\n'
    '- `delete`: deletes `schedule_id`. The game moves its duplicants to the first schedule that is left, for example {"deleted":true,"moved_to":42,"dupe_ids":[1,2]}. The last schedule cannot be deleted (`last_schedule`).',
    f'`blocks` always replaces the whole timetable. It has 24 letters of the `legend` of `get_schedules`, or 24 for each of several rows: {LETTERS[0]} Bathtime, {LETTERS[1]} Work, {LETTERS[2]} Downtime, {LETTERS[3]} Bedtime. Spaces and lower case make no difference. With fewer rows than before, '
    'the current row stays if it is still there, and else becomes the last one. Two schedules can have the same name.',
    'An invalid request returns an error and changes nothing, and so does an ID that leads to no schedule (`object_unavailable`, `not_schedule`). This moves no view and takes no game time.'])

TOOLS = [
    dict(name='get_schedules', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties={})),
    dict(name='set_schedule', description=CHANGE, inputSchema=dict(type='object', additionalProperties=False, required=['action'], properties=dict(
        action=dict(type='string', enum=list(ACTIONS), description='What to do.'),
        schedule_id=dict(type='integer', description='The schedule, for all actions but `create`.'),
        name=dict(type='string', minLength=1, maxLength=LONGEST, description='The name, for `create` and `edit`: one line without < or >.'),
        blocks=dict(type='string', description='The whole timetable, for `create` and `edit`: 24 letters, or a multiple of 24 for several rows, such as "BWWWWWWWWWWWWWWWWWDDDSSS".'),
        shift_alarms=dict(type='boolean', description='Whether the game notifies when work begins or ends, for `create` and `edit`.'),
        dupe_ids=some(dict(type='integer'), 'IDs of duplicants, for `assign`.'))))]


def settle(name, given):
    """The request with clean blocks and name, and with dupe_ids without repeats"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - set(next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']))
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    if name == 'get_schedules':
        return {}
    action = given.get('action')
    if not isinstance(action, str) or action not in ACTIONS:
        raise Refused(f'action must be one of {", ".join(ACTIONS)}.')
    needs, may = ACTIONS[action]
    for key in needs:
        if key not in given:
            raise Refused(f'{action} needs {key}.')
    for key in given:
        if key not in ('action', *needs, *may):
            raise Refused(f'{action} takes no {key}.')
    if action == 'edit' and not set(given) & set(SETTINGS):
        raise Refused(f'edit needs at least one of {", ".join(SETTINGS)}.')
    if 'schedule_id' in given and type(given['schedule_id']) is not int:
        raise Refused('schedule_id must be an integer.')
    wanted = dict(given)
    if 'dupe_ids' in given:
        if not isinstance(given['dupe_ids'], list) or not given['dupe_ids'] or not all(type(n) is int for n in given['dupe_ids']):
            raise Refused('dupe_ids must be a list with at least one integer.')
        wanted['dupe_ids'] = list(dict.fromkeys(given['dupe_ids']))
    if 'shift_alarms' in given and type(given['shift_alarms']) is not bool:
        raise Refused('shift_alarms must be true or false.')
    if 'name' in given:
        text = given['name'].strip() if isinstance(given['name'], str) else ''
        if not text or any(c in '<>' or ord(c) < 32 or 127 <= ord(c) < 160 or 0xD800 <= ord(c) < 0xE000 for c in text):
            raise Refused('name must be one line of text without < or >.')
        if len(text) > LONGEST:
            raise Refused(f'name must have at most {LONGEST} characters.')
        wanted['name'] = text
    if 'blocks' in given:
        wanted['blocks'] = timetable(given['blocks'])
    return wanted


def timetable(given):
    if not isinstance(given, str):
        raise Refused(f'blocks must be a string of the letters {", ".join(LETTERS)}.')
    text = ''.join(given.split()).upper()
    wrong = next((c for c in text if c not in LETTERS), None)
    if wrong:
        raise Refused(f'blocks has {wrong!r}. The letters are {", ".join(LETTERS)}, see the legend of get_schedules.')
    if not text or len(text) % DAY:
        raise Refused(f'blocks has {len(text)} letters. It needs {DAY}, or a multiple of {DAY} for several rows.')
    if len(text) > DAY * MOST:
        raise Refused(f'blocks must have at most {MOST} rows.')
    return text


def call(name, wanted, known):
    """The numbered call to the game side"""
    if name == 'get_schedules':
        return 'get_schedules|all'
    keys, action = {number: key for key, number in known.items()}, wanted['action']
    line = f'set_schedule|{action}'
    if 'schedule_id' in wanted:
        key = keys.get(wanted['schedule_id'])
        if key is None:
            raise Refusal(dict(error='object_unavailable'))
        if not key.startswith(OWN):
            raise Refusal(dict(error='not_schedule'))
        line += f'|{key}'
    if action in ('create', 'edit'):
        text = base64.urlsafe_b64encode(wanted['name'].encode()).decode().rstrip('=') if 'name' in wanted else '-'
        line += f'|{text}|{wanted.get("blocks", "-")}|{int(wanted["shift_alarms"]) if "shift_alarms" in wanted else "-"}'
    if action == 'assign':
        line += '|' + (','.join(keys[n] for n in wanted['dupe_ids'] if n in keys) or 'none')
    return line


def render(seen, ids):
    """ids: map_boards.Ids. The schedules get their numbers first, then the duplicants."""
    block, legend, rows = seen['block'], dict(seen['legend']), seen['schedules']
    if type(block) is not int or not 0 <= block < DAY or ''.join(legend) != LETTERS or not rows or not all(
            s['blocks'] and len(s['blocks']) % DAY == 0 and set(s['blocks']) <= set(LETTERS) and 0 <= s['row'] < len(s['blocks']) // DAY and type(s['alarms']) is bool for s in rows):
        raise ValueError('the game side answered something else')
    ids.give(s['key'] for s in rows)
    ids.give(key for s in rows for key in s['members'])
    return dict(current_block=block, legend=legend, schedules=dict(fields=FIELDS, rows=[[ids[s], s['name'], s['blocks'], s['row'], s['alarms'], [ids.known[k] for k in s['members']]] for s in rows]))


def answer(wanted, seen, ids):
    """What set_schedule says. A new schedule gets a number, and so does whoever the game moved."""
    action = wanted['action']
    if seen.get('error') in ('object_unavailable', 'last_schedule'):
        raise Refusal(dict(error=seen['error'], **(dict(message='The game keeps at least one schedule.') if seen['error'] == 'last_schedule' else {})))
    if action == 'create':
        ids.give([seen['schedule']])
        return dict(schedule_id=ids.known[seen['schedule']])
    if action == 'delete':
        if seen['deleted'] is not True:
            raise ValueError('the game side answered something else')
        if not seen['members']:
            return dict(deleted=True)
        ids.give([seen['to'], *seen['members']])
        return dict(deleted=True, moved_to=ids.known[seen['to']], dupe_ids=[ids.known[k] for k in seen['members']])
    errors, body = [], dict(changed=seen['changed'], unchanged=seen['unchanged'])
    if action == 'assign':
        why, there = {ids.known[k]: reason for k, reason in seen['errors']}, set(ids.known.values())
        errors = [[n, why.get(n, REASONS[0])] for n in wanted['dupe_ids'] if n in why or n not in there]
        if not set(why) <= set(wanted['dupe_ids']) or not set(why.values()) <= set(REASONS):
            raise ValueError('the game side answered something else')
    if not all(type(v) is int and v >= 0 for v in body.values()) or sum(body.values()) + len(errors) != len(wanted['dupe_ids'] if action == 'assign' else set(wanted) & set(SETTINGS)):
        raise ValueError('the game side left out something')
    if errors:
        body['errors'] = dict(fields=['id', 'reason'], rows=errors)
    return body
