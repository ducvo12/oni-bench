"""The MCP server of the profile first-night: the tools of map_server.py with surrender instead of submit, get_budget, and the budget with every answer of advance.
The three shortcuts of the pilot are not there, neither for the agent nor for its scripts and batches: get_resources, find, get_orders and build do the same.

    python -B night_server.py <session folder>

Once the attempt is over (ending.json, see ending.py), no call is carried out any more, and what is still going on gets no answer, so that the model has nothing to go on with. The driver
interrupts it. Everything is written to the history of the operator (history.py): each call with its answer, those of scripts and batches under the call that made them, the versions of scripts
and files, and what happened while time ran.
"""
import json
import msvcrt
import os
import sys
import time

sys.dont_write_bytecode = True
import batch                    # noqa: E402
import ending                   # noqa: E402
import history                  # noqa: E402
import map_server               # noqa: E402
import scored                   # noqa: E402
import scripting                # noqa: E402
import server                   # noqa: E402
import workspace                # noqa: E402
from configuration import Refusal       # noqa: E402

SURRENDER = dict(name='surrender', description='\n\n'.join([
    'Ends your attempt at once, as unsuccessful. This cannot be undone, and there is no answer. It has to be a call of its own, not in `batch` or in a script. '
    'You can give a `reason`, for example {"reason":"Insufficient time remaining."}.', 'Error: `invalid_parameter`, and nothing ends.']),
    inputSchema=dict(type='object', additionalProperties=False, properties=dict(reason=dict(type='string', description='Why you give up. Optional.'))))
BUDGET = dict(name='get_budget', description='\n\n'.join([
    'Returns what is left of your budgets: `simulation_seconds_remaining`, `tokens_remaining` and `wall_seconds_remaining`, the last in seconds of real time. When any of them is used up, the attempt ends. '
    'No simulated time passes. Every answer of `advance` has the same in `budget`.',
    'Tokens are counted when the model has finished a reply, so the one that you are writing now is not included yet. Input counts again with every reply, with the descriptions and answers of tools, and output includes reasoning.']),
    inputSchema=dict(type='object', additionalProperties=False, properties={}))
PILOT = 'get_sandstone', 'get_cots', 'build_cot'
AFTER = '`budget` is what `get_budget` returns, at the end of this call. If the attempt ends while time runs, there is no answer.'


class Post(server.Mailbox):
    """The mailbox also measures how long the operator holds the attempt while a call waits for its answer."""
    waited, looked = 0, None

    def problem(self):
        now, before = time.monotonic(), self.looked
        self.looked = now if (self.folder / 'hold').exists() or scored.held(self.folder) else None
        if before is not None:
            self.waited += now - before
        return 'the attempt is over' if ending.there(self.folder) else super().problem()


def present(folder):
    """A file that this process has locked as long as it lives. So guarded.py notices when all tools are gone, before the agent does."""
    lock = os.open(os.path.join(folder, f'server.{os.getpid()}.lock'), os.O_RDWR | os.O_CREAT)
    msvcrt.locking(lock, msvcrt.LK_NBLCK, 1)
    return lock


class Files(workspace.Workspace):
    """The workspace, with every version of its files in the history"""

    def __init__(self, folder, log):
        self.log = log
        super().__init__(folder)

    def write(self, path, data):
        super().write(path, data)
        self.log.note('file_version', path=path, **self.log.keep(bytes(data)))

    def delete(self, path):
        super().delete(path)
        self.log.note('file_deleted', path=path)


class NightServer(map_server.MapServer):
    unavailable = dict(map_server.UNAVAILABLE, surrender='The attempt could not be ended.', get_budget='The budget is unavailable.')
    outside_batch, outside_scripts = (tuple('surrender' if t == 'submit' else t for t in names) for names in (batch.OUTSIDE, scripting.OUTSIDE))

    def __init__(self, folder):
        super().__init__(folder)
        self.mail, self._info = Post(folder), dict(name='oni', version='1.0.0')
        self.before = 0             # what the mailbox had waited when this call began
        self.calls = []             # the numbers of the calls that go on: one of the agent, and one of the script or batch in it
        try:
            self.log_book = history.History(folder, 'server')
        except (OSError, ValueError):       # No run yet, only a question which tools there are.
            self.log_book = None

        def changed(tool):
            if tool['name'] == 'submit':
                return SURRENDER
            if tool['name'] == 'advance':
                return dict(tool, description=f'{tool["description"]}\n\n{AFTER}')
            return dict(tool, description=tool['description'].replace('submit', 'surrender')) if tool['name'] in ('batch', 'run_script') else tool
        self.session.tools = [changed(t) for t in self.session.tools if t['name'] not in PILOT] + [BUDGET]       # every way of calling a tool looks here

    def waited(self):
        return self.mail.waited

    def log(self, name, given, text, why, began=None, **more):
        super().log(name, given, text, why, began + self.mail.waited - self.before if began else None, **more)

    def own_files(self):
        return Files(self.mail.folder, self.log_book)

    # ---- the tools
    def reading(self, name, given):
        if name not in ('surrender', 'get_budget'):
            return super().reading(name, given)
        try:
            allowed = dict(surrender={'reason'}, get_budget=set())[name]
            if not isinstance(given, dict) or set(given) - allowed or type(given.get('reason', '')) is not str:
                raise Refusal(dict(error='invalid_parameter', message='The only parameter is reason, a string.' if allowed else 'There are no parameters.'))
            self.still_on()
            if name == 'get_budget':
                return json.dumps(history.budget(self.mail.folder), separators=(',', ':')), None
            now = history.simulated(self.mail.folder)
            ending.claim(self.mail.folder, 'failure', 'surrendered', 'server', given.get('reason'), round(self.log_book.seconds - now[0], 1))
            return '{"surrendered":true}', None         # for the operator only, see handle
        except Refusal as error:
            return json.dumps(error.body, separators=(',', ':')), str(error)
        except Exception as error:
            return json.dumps(dict(error=self.unavailable[name])), repr(error)

    def advance(self, given):
        body, state = super().advance(given)
        body['budget'] = history.budget(self.mail.folder, body['remaining_seconds'])
        seen = json.loads(self.read(state['events'])) if body['elapsed'] > 0 else dict(rows=[], faults=[])
        self.log_book.note('interval', call=self.calls[-1], file=state['events'] if body['elapsed'] > 0 else None, **{k: body[k] for k in ('elapsed', 'reason', 'time', 'budget')},
                           interrupts=body.get('interrupts', []), happened=[dict(r, id=state['ids'].get(r['key']), made=state['ids'].get(r['made'])) for r in seen['rows']], faults=seen['faults'])
        return body, state

    def run_script(self, given):
        call, source = self.calls[-1], given if isinstance(given, dict) else {}
        code, file = source.get('code'), source.get('file')
        try:
            data = code.encode('utf-8', 'backslashreplace') if type(code) is str else self.own_files().read(file) if type(file) is str else None
        except (Refusal, OSError):
            data = None             # The call itself says what is wrong.
        if data is not None:
            self.log_book.note('script', call=call, file=file, args=source.get('args', {}), **self.log_book.keep(data))
        try:
            return super().run_script(given)
        finally:
            if self.facts:
                self.log_book.note('script_ended', call=call, **self.facts)

    # ---- every call
    def handle(self, message):
        params = message.get('params') if isinstance(message, dict) and message.get('method') == 'tools/call' else None
        if not isinstance(params, dict) or self._stage != 'ready' or 'id' not in message or self.log_book is None:
            return super().handle(message)
        within = self.calls[-1] if self.calls else None
        call = self.log_book.note('tool_call', tool=params.get('name'), arguments=params.get('arguments'), within=within, via='batch' if self.batched else 'script' if self.script else None)
        self.calls.append(call)
        if within is None:
            self.mail.looked = None
        before, self.before = self.before, self.mail.waited
        try:
            reply = super().handle(message)
        finally:
            self.calls.pop()
            self.before = before
        over = ending.there(self.mail.folder)
        result = reply.get('result') or dict(isError=True, content=[dict(text=json.dumps(reply.get('error')))])
        text, more = result['content'][0]['text'], dict(withheld=True) if over and within is None else {}
        failed = result['isError'] or text == 'Error'
        if over and failed:         # It says that the game failed, but the attempt was over. What happened until then is in the last interval.
            text, failed, more = None, None, dict(more, cut_off=True)
        self.log_book.note('tool_result', call=call, tool=params.get('name'), failed=failed, answer=text, **more)
        return None if over and within is None else reply


if __name__ == '__main__':
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr         # A stray print must not corrupt the protocol.
    try:
        own = present(sys.argv[1])
        NightServer(sys.argv[1]).serve(reader, writer)
    except BrokenPipeError:
        pass
