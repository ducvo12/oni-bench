"""batch: several calls in one, in order. The contract is research/mcp-design.md.

Every call goes through handle() of map_server.py like one of the agent, with the same checks, numbers, log and saved state. Only the shape and the names of the tools are checked before the first one.
"""
import json

from configuration import Refusal

OUTSIDE = ('batch', 'run_script', 'advance', 'submit')        # neither time, the end of the run nor something that makes calls itself

DESCRIPTION = '\n\n'.join([
    'Makes several calls of the other tools in order, for example {"calls":[{"tool":"dig","args":{"x":100,"y":98}},{"tool":"get_orders","args":{}}]}. The game stays paused. Each call has the same rules and effects as if you had made it yourself, and later ones see what earlier ones have changed.',
    'Before the first call, the list and the names of the tools are checked. If anything is wrong there, nothing is done. The arguments of a call are checked when it is its turn. A call that fails does not stop the others, and nothing is taken back.',
    f'Not available here: {", ".join(OUTSIDE)}. A call cannot use the answer of another one. Use `run_script` for that.',
    'Returns `succeeded` and `failed`, the numbers of calls, and in `results` the whole answer of each call, or its error, in the same order. A call with several targets counts as succeeded even if its answer has errors for some of them. If the run ends in between, `stopped` is "run_ended" and the remaining calls have no answer.',
    'Errors: `invalid_parameter`, `unknown_tool` and `not_available_in_batch`, the last two with the `tool` and in `call` its place in the list, from 0.'])
TOOL = dict(name='batch', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['calls'], properties=dict(calls=dict(
    type='array', minItems=1, description='The calls in order.', items=dict(type='object', additionalProperties=False, required=['tool', 'args'], properties=dict(
        tool=dict(type='string', description='The name of a tool.'), args=dict(type='object', description='Its arguments. {} if there are none.')))))))


def wrong(message, code='invalid_parameter', **more):
    return Refusal(dict(error=code, message=message, **more))


def settle(given, tools, outside=OUTSIDE):
    """[(tool, arguments)]. tools: the names of those of this run."""
    if not isinstance(given, dict):
        raise wrong('The arguments must be an object.')
    unknown = sorted(set(given) - {'calls'})
    if unknown:
        raise wrong(f'Unknown parameter {unknown[0][:60]!r}.')
    calls = given.get('calls')
    if not isinstance(calls, list) or not calls:
        raise wrong('calls must be a list with at least one call.')
    for n, c in enumerate(calls):
        if not isinstance(c, dict) or set(c) != {'tool', 'args'} or not isinstance(c['tool'], str) or not isinstance(c['args'], dict):
            raise wrong('A call has exactly tool, a name, and args, an object.', call=n)
    for n, c in enumerate(calls):
        if c['tool'] in outside:
            raise wrong('This tool can only be called by itself.', 'not_available_in_batch', call=n, tool=c['tool'])
        if c['tool'] not in tools:
            raise wrong('There is no such tool.', 'unknown_tool', call=n, tool=c['tool'][:60])
    return [(c['tool'], c['args']) for c in calls]


def run(calls, call, lost):
    """The text of the answer. call(name, arguments) makes one: (did it work, the text of its answer). lost(): why the run takes no more, or None."""
    done, results, stopped = {True: 0, False: 0}, [], False
    for name, given in calls:
        ok, text = call(name, given)
        done[bool(ok)] += 1
        try:
            json.loads(text)
        except ValueError:              # Success and Error of the simple tools
            text = json.dumps(text, ensure_ascii=False)
        results.append(text)
        if not ok and lost():
            stopped = True
            break
    body = f'"succeeded":{done[True]},"failed":{done[False]},"results":[{",".join(results)}]'
    return '{' + body + (',"stopped":"run_ended"' if stopped else '') + '}'
