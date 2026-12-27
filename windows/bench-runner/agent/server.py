"""Stdio MCP server with the six game tools. Each call goes to BenchRunner.exe as a file and comes back as plain text.

    python -B server.py <session folder>

The model only sees the answers below. Reasons for an Error are in server.jsonl and calls.log, for the operator.
The protocol code is interface/oni_interface/server.py, used as it is.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'interface'))
from oni_interface.server import McpServer      # noqa: E402

WHERE = 'x counts cells from the left edge of the world and y counts cells up from the bottom.'


def tool(name, description, **numbers):
    return dict(name=name, description=description, inputSchema=dict(
        type='object', properties={k: dict(type='integer', minimum=low, maximum=high) for k, (low, high) in numbers.items()},
        required=list(numbers), additionalProperties=False))


CELL = dict(x=(0, 99999), y=(0, 99999))
TOOLS = [
    tool('get_sandstone', 'Returns the kilograms of sandstone that are available and not reserved.'),
    tool('get_cots', 'Returns the completed cots and the pending cot blueprints, each by its bottom left cell.'),
    tool('dig', f'Orders the dig of one cell. {WHERE} Returns Success if the order was placed, otherwise Error.', **CELL),
    tool('build_cot', f'Orders one sandstone cot. x and y name its bottom left cell. {WHERE} Returns Success if the blueprint was placed, '
         'otherwise Error.', **CELL),
    tool('wait', 'Runs the game for this many simulated seconds, then pauses it again. Returns the simulated seconds that remain. '
         'More than remains is an Error and runs nothing.', seconds=(1, 300)),
    tool('submit', 'Ends the run at once, as it is.')]


class Mailbox:
    def __init__(self, folder):
        self.folder, self.name = Path(folder), Path(folder).name
        if not re.fullmatch('[0-9a-f]{32}', self.name):
            raise ValueError('not a session folder')

    def fresh(self, name, seconds):
        try:
            return -1 <= time.time() - os.stat(self.folder / name).st_mtime < seconds
        except OSError:
            return False

    def problem(self):
        """Why the run cannot take calls any more, or None."""
        for name in 'stop', 'ended', 'host.error':
            if (self.folder / name).exists():
                return name
        return None if self.fresh('heartbeat', 8) else 'the controller is gone'

    def ask(self, line):
        """Codex can start this server more than once, so the next number comes from the folder."""
        n = 1 + sum(1 for _ in self.folder.glob('answer.[0-9]*') if _.suffix[1:].isdigit())
        new = self.folder / f'call.{n}.next'
        new.write_text(line, encoding='utf-8')
        os.rename(new, self.folder / f'call.{n}')       # fails if this call was already made
        while not self.problem() or (self.folder / f'answer.{n}').exists():
            try:
                return (self.folder / f'answer.{n}').read_text(encoding='utf-8-sig')
            except (FileNotFoundError, PermissionError):
                time.sleep(.02)
        raise OSError(self.problem())


class Server(McpServer):
    def __init__(self, folder):
        self.mail, self._info, self._stage = Mailbox(folder), dict(name='oni', version='1.0.0'), 'new'
        self.session = type('Tools', (), dict(tools=TOOLS))

    def _initialize(self, key, params):
        out = super()._initialize(key, params)
        if 'result' in out:
            out['result']['instructions'] = 'One paused Oxygen Not Included colony.'
        return out

    def handle(self, message):
        params = message.get('params') if isinstance(message, dict) and message.get('method') == 'tools/call' else None
        if not isinstance(params, dict) or self._stage != 'ready' or params.get('name') not in [t['name'] for t in TOOLS]:
            return super().handle(message)
        began, why = time.monotonic(), None
        name, given = params['name'], params.get('arguments') or {}
        try:
            shape = next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']
            if set(given) != set(shape) or not all(type(given[k]) is int and p['minimum'] <= given[k] <= p['maximum'] for k, p in shape.items()):
                raise ValueError('invalid arguments')
            why = 'already submitted' if (self.mail.folder / 'submitted').exists() else self.mail.problem()
            if why:
                raise ValueError(why)
            text = self.mail.ask('|'.join([name, *(str(given[k]) for k in shape)]))
        except (OSError, ValueError, TypeError) as error:
            text, why = 'Error', repr(error)
        with open(self.mail.folder / 'server.jsonl', 'a', encoding='utf-8') as log:
            log.write(json.dumps(dict(at=time.time(), tool=name, arguments=given, seconds=round(time.monotonic() - began, 3), answer=text, why=why)) + '\n')
        return self._result(message.get('id'), dict(content=[dict(type='text', text=text)], isError=False))


if __name__ == '__main__':
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr         # A stray print must not corrupt the protocol.
    try:
        Server(sys.argv[1]).serve(reader, writer)
    except BrokenPipeError:
        pass
