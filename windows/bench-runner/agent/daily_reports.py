"""The answer of get_reports, from one reading of the game. The contract is research/mcp-design.md.

The game side (game/ReportReader.cs) gives every cell as the Daily Reports screen shows it, split into number and unit. This module validates a request
and lays the answer out. A report has no IDs, no world and nothing to remember, so a call leaves the state of the other tools alone.
"""
import re

from map_boards import Refused

METRICS = ['calorie_generation', 'stress_change', 'disease_status', 'attribute_increases', 'errands', 'domesticated_critters', 'wild_critters', 'rocket_missions_underway',
           'work_time', 'travel_time', 'personal_time', 'idle_time', 'oxygen_generation', 'power_usage', 'power_wasted']
FIELDS = ['source', 'added', 'removed', 'net', 'under']
LAST = 10 ** 9 - 1      # the game side takes no longer number. No game gets this far.

DESCRIPTION = '\n\n'.join([
    'Shows the Daily Reports of the colony. Omit all parameters for a summary of the report that is open as Today. The game closes a report at nightfall, not at the end '
    'of the cycle, and then opens the one of the next cycle as Today. So during the night Today has the number of the coming cycle.',
    'Supply `cycles` to receive the reports of those cycles, in any selection, for example {"cycles":[30,32,34]}. Every report is returned with its own `cycle`. Cycles '
    'without a report are listed in `unavailable_cycles` and do not affect the others. There is no limit on the number of cycles, so mind the length of the answer.',
    'A summary has 15 rows: ' + ', '.join(METRICS) + '. Supply `metrics` to receive only those. Each row has `added`, `removed` and `net` as [value, unit], with the digits, '
    'the sign and the unit that the game shows. The unit is null for plain counts. Cells of one row can have different units, such as J and kJ. For errands, added are '
    'the ones that were queued and removed the ones that were completed. The four time rows are the average share of a duplicant’s day.',
    'Supply `expand` to add the breakdown of these metrics in the same call, or ["all"] for every metric of the summary. A metric that is not in the summary is skipped. '
    '`expanded` is absent if the game shows no breakdown.',
    'A breakdown is a table with the fields source, added, removed, net and under. First come the lines that unfold in the menu, with all three values and `under` null. '
    'Then come the lines of the hover texts, which have either `added` or `removed`, there with the minus sign that the game shows, and `net` null. Their `under` names the '
    'unfolded line they belong to, or is null if they belong to the whole row. The same amount can be in more than one of these places, so do not add them up.',
    'An invalid request returns an error. Reading the reports changes nothing.'])

TOOL = dict(name='get_reports', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties=dict(
    cycles=dict(type='array', minItems=1, items=dict(type='integer'), description='The cycles to report on. Omit it for Today.'),
    metrics=dict(type='array', minItems=1, items=dict(type='string', enum=METRICS), description='The rows to return. Omit it for all 15.'),
    expand=dict(type='array', items=dict(type='string', enum=['all', *METRICS]), description='The rows to break down. Omit it for none.'))))


def names(given, key, allowed):
    wanted = given[key]
    if not isinstance(wanted, list) or not all(isinstance(m, str) for m in wanted):
        raise Refused(f'{key} must be a list of names.')
    for name in wanted:
        if name not in allowed:
            raise Refused(f'Unknown metric {name[:60]!r} in {key}. The metrics are {", ".join(METRICS)}.')
    return wanted


def settle(given):
    """(the cycles in the order of the request or None for Today, the metrics in the order of the game, the ones of them to expand)"""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    unknown = sorted(set(given) - {'cycles', 'metrics', 'expand'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    cycles = None
    if 'cycles' in given:
        cycles = given['cycles']
        if not isinstance(cycles, list) or not cycles or not all(type(c) is int for c in cycles):
            raise Refused('cycles must be a list with at least one integer.')
        cycles = list(dict.fromkeys(cycles))
    wanted = names(given, 'metrics', METRICS) if 'metrics' in given else METRICS
    if not wanted:
        raise Refused('metrics must be a list with at least one name.')
    expand = names(given, 'expand', ['all', *METRICS]) if 'expand' in given else []
    metrics = [m for m in METRICS if m in wanted]
    return cycles, metrics, [m for m in metrics if m in expand or 'all' in expand]


def call(cycles, metrics, expand):
    """The numbered call to the game side."""
    which = 'today' if cycles is None else ','.join(str(c) for c in cycles if 1 <= c <= LAST)
    line = f'get_reports|{which}|{",".join(metrics)}|{",".join(expand)}'
    assert re.fullmatch(r'get_reports\|(today|[0-9,]*)\|[a-z_,]+\|[a-z_,]*', line)
    return line


def cell(shown):
    """Whole numbers without a decimal point, unless the game shows one."""
    if shown is None:
        return None
    value, unit = shown
    return [float(value) if '.' in value else int(value), unit]


def render(cycles, metrics, expand, seen):
    found = {}
    for report in seen['reports']:
        rows = []
        for row in report['rows']:
            out = dict(metric=row['metric'], **{k: cell(row[k]) for k in ('added', 'removed', 'net')})
            if row['lines']:
                out['expanded'] = dict(fields=FIELDS, rows=[[source, cell(added), cell(removed), cell(net), under] for source, added, removed, net, under in row['lines']])
            rows.append(out)
        if [r['metric'] for r in rows] != metrics or any('expanded' in r and r['metric'] not in expand for r in rows):
            raise ValueError('the reading has other rows')
        found[report['cycle']] = dict(cycle=report['cycle'], rows=rows)
    if len(found) != len(seen['reports']) or (len(found) != 1 if cycles is None else not set(found) <= set(cycles)):
        raise ValueError('the reading has other cycles')
    body = dict(reports=list(found.values()) if cycles is None else [found[c] for c in cycles if c in found])
    gone = [c for c in cycles or [] if c not in found]
    return dict(body, unavailable_cycles=gone) if gone else body
