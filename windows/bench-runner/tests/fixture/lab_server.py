"""Test fixture, not a real profile. Other tool names on the runner's existing calls. poke asks for a call its profile does not declare."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'agent'))
import server       # noqa: E402

TOOLS = [server.tool('look', 'Returns a number.'), server.tool('step', 'Runs time.', seconds=(1, 100)), server.tool('poke', 'Never works.'),
         server.tool('finish', 'Ends the run.')]
CALLS = dict(look='get_sandstone', step='wait', poke='dig|1|1', finish='submit')


class Lab(server.Server):
    def __init__(self, folder):
        super().__init__(folder)
        self._info, self.session = dict(name='lab', version='0.1.0'), type('Tools', (), dict(tools=TOOLS))

    def _initialize(self, key, params):
        out = super()._initialize(key, params)
        out['result']['instructions'] = 'A test server.'
        return out

    def handle(self, message):
        if not isinstance(message, dict) or message.get('method') != 'tools/call' or message['params'].get('name') not in CALLS:
            return server.McpServer.handle(self, message)
        given = message['params'].get('arguments') or {}
        text = self.mail.ask('|'.join([CALLS[message['params']['name']], *map(str, given.values())]))
        return self._result(message.get('id'), dict(content=[dict(type='text', text=text)], isError=False))


if __name__ == '__main__':
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    Lab(sys.argv[1]).serve(reader, writer)
