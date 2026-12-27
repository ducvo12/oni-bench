"""The MCP server of the profile map-v1: the six tools of server.py, unchanged, and get_map.

    python -B map_server.py <session folder>

get_map asks the game for one rectangle through the same numbered calls. The current world, a viewport per world and the run's short IDs are in
map.state in the session folder, because Codex can start this server more than once. They change only when a call succeeds. The game side gives
planetoids their numbers (Worlds in game/MapReader.cs).
"""
import json
import os
from pathlib import Path
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_boards       # noqa: E402
import server           # noqa: E402

UNAVAILABLE = 'The map is unavailable.'     # The reason goes to server.jsonl, not to the agent.


def describe(available):
    """The wording of research/mcp-design.md, without what this run does not have: get_status and inspect."""
    groups = [g for g in map_boards.GROUPS if set(map_boards.GROUPS[g]) <= set(available)]
    text = [
        'Shows the colony as character grids. You start each run with an 80 × 60 view centered on the Printing Pod. You can request smaller views. The maximum '
        'width is 80 tiles and the maximum height is 60 tiles. Use `world` to switch to a viewable world, or omit it to stay on the current world. You start on '
        'world 1. Other planetoids are numbered 2, 3 and so on when you can first view them and keep their numbers for the whole run. Each world remembers its own '
        'coordinates, dimensions and anchor. The first view of another world is 80 × 60 and centered on the middle of its revealed area. Calling get_map() or '
        'requesting overlays without changing the viewport reuses that world’s saved rectangle. Selecting an unavailable world returns an error and keeps your '
        'current view.',
        'Supply `x` and `y` together to move, `w` and `h` together to resize, or both pairs to do both. Omitted viewport settings keep their previous values. '
        'The initial anchor is "center". Set "anchor":"bottom_left" to use the saved or supplied coordinates as the lower-left corner. The anchor stays in '
        'effect until you change it.',
        'For example, if your view is centered on (100, 100), get_map({"anchor":"bottom_left"}) moves the lower-left corner to (100, 100). Then '
        'get_map({"w":20,"h":20}) keeps that corner and shows x = 100–119 and y = 100–119.',
        'Each successful call returns the current x, y, w, h and anchor once for all boards. Every board labels both X endpoints, intervening multiples of 10 '
        'where space permits, and every Y row. X increases rightward and Y increases upward. The first row has the highest Y. An 80 × 60 view centered at '
        '(100, 100) covers x = 60–139 and y = 70–129 inclusive.',
        'Outside the world, cells show ~. Inside the world, unrevealed cells show ?. A view entirely outside the world returns only ~ cells and becomes your '
        'current viewport.',
        'Seeing one occupied tile of a building, plant or construction order gives you its full bottom-left coordinates and dimensions, even if the footprint '
        'extends outside the viewport or into fog. A plant’s tip is enough even if its root is out of view. Boards keep the requested dimensions and '
        'unrevealed cells still show ?. The Rooms overlay shows only room types and their legend.',
        'Omit `overlays` to receive the five default boards. If you supply `overlays`, you receive only the boards and groups listed for that call. Request any '
        'combination of "structures", "fluids", "entities", "orders" and "debris" individually or alongside other overlays. Use "defaults" as shorthand for all five.',
        'Every requested board includes its grid and legend. If a record table for that board is absent, there are no matching visible records. Nonempty tables '
        'keep a fixed column order and use null for inapplicable values. Spatial records follow the grid from top to bottom and left to right, with ties ordered by ID.',
        'If supplied, `overlays` must contain at least one selector and every selector must be valid. You can request all supported boards in one call. Repeated '
        'selectors and overlapping groups are allowed. Each board appears once, in order of first occurrence after expanding groups. Invalid requests return an '
        'error without any boards or changes to your saved view.',
        'Use a group name such as "priorities" for all its boards or a dotted name such as "priorities.orders" for one board. You can mix individual boards and '
        'groups in the same request. Only materials requires a dotted category, such as "materials.metal".',
        'Groups: ' + '. '.join(f'{g} = {", ".join(map_boards.GROUPS[g])}' for g in groups) + '.']
    if 'power.wires' in available:
        text.append('Pipes, wires and rails and their orders are only on their own boards and in priorities.orders. In their tables, `links` lists the connected '
                    'sides (L, R, U, D) within the visible cells, and a port’s `segment` is the line at its cell or null.')
    if 'power.load' in available:
        text.append('Power load groups wires by their visible connections and shows the game’s numbers for the whole circuit, which can include parts you do not see.')
    return '\n\n'.join(text)


def tool(available):
    def whole(low, high, what):
        return dict(type='integer', minimum=low, maximum=high, description=what)
    far = map_boards.FAR
    return dict(name='get_map', description=describe(available), inputSchema=dict(type='object', additionalProperties=False, properties=dict(
        world=dict(type='integer', minimum=1, description='The number of a viewable world. Omit it to stay on the current world.'),
        x=whole(-far, far, 'With y: the anchor point'), y=whole(-far, far, 'With x: the anchor point'),
        w=whole(1, map_boards.MAX_W, 'With h: width in tiles'), h=whole(1, map_boards.MAX_H, 'With w: height in tiles'),
        anchor=dict(type='string', enum=['center', 'bottom_left']),
        overlays=dict(type='array', minItems=1, items=dict(type='string', enum=map_boards.selectors(available)),
                      description='Boards to return. Omit for the five defaults.'))))


class MapServer(server.Server):
    def __init__(self, folder):
        super().__init__(folder)
        self._info = dict(name='oni', version='1.1.0')
        try:
            self.start = json.loads(self.read('map.start'))
        except (OSError, ValueError):       # No run yet, only a question which tools there are.
            self.start = {}
        self.available = map_boards.boards_available(self.start.get('radiation') is True)
        self.session = type('Tools', (), dict(tools=[*server.TOOLS, tool(self.available)]))

    def read(self, name):
        for wait in [.02] * 50 + [0]:       # Windows can refuse a file while the other side replaces it.
            try:
                return (self.mail.folder / name).read_text(encoding='utf-8-sig')
            except PermissionError:
                time.sleep(wait)
        raise OSError(f'{name} could not be read')

    def state(self):
        """The current world, the saved viewports and the IDs given so far."""
        try:
            return json.loads(self.read('map.state'))
        except FileNotFoundError:
            if type(self.start.get('x')) is not int or type(self.start.get('y')) is not int:
                raise OSError('no starting point in map.start') from None
            return dict(world=1, views={'1': dict(x=self.start['x'], y=self.start['y'], w=80, h=60, anchor='center')}, ids={}, last=0)

    def save(self, state):
        new = self.mail.folder / f'map.state.{os.getpid()}'
        new.write_text(json.dumps(state), encoding='utf-8')
        for wait in [.02] * 50 + [0]:
            try:
                return os.replace(new, self.mail.folder / 'map.state')
            except PermissionError:
                time.sleep(wait)
        raise OSError('map.state could not be saved')

    def snapshot(self, world, view):
        """(the reading, the viewport with its coordinates). A first view is asked for relative to the middle of the revealed cells."""
        why = 'already submitted' if (self.mail.folder / 'submitted').exists() else self.mail.problem()
        if why:
            raise OSError(why)
        if not 1 <= world <= 9999:
            raise map_boards.Refused('World unavailable')
        first = view['x'] is None
        left, bottom = map_boards.corner(dict(view, x=0, y=0) if first else view)
        answer = self.mail.ask(f'get_map|{world}|{"~" * first}{left}|{"~" * first}{bottom}|{view["w"]}|{view["h"]}')
        if not re.fullmatch(r'map\.[0-9]+', answer):
            raise OSError('the game gave no map')
        seen = json.loads(self.read(answer))
        if not seen:
            raise map_boards.Refused('World unavailable')
        if seen.get('unrevealed'):
            raise map_boards.Refused('Nothing is revealed in this world yet. Supply x and y to choose a view.')
        return seen, dict(view, **dict(zip('xy', seen['middle']))) if first else view

    def get_map(self, given):
        """(answer, None) or ({'error': ...}, reason for the operator). Nothing is saved before the whole answer exists."""
        try:
            state = self.state()
            world, view, boards = map_boards.settle(state['world'], state['views'], given, self.available)
            seen, view = self.snapshot(world, view)
            body, ids = map_boards.render(view, boards, seen, state['ids'], state['last'])
            text = json.dumps(body, ensure_ascii=False, separators=(',', ':'))
            self.save(dict(world=world, views={**state['views'], str(world): view}, ids=ids.known, last=ids.last))
            return text, None
        except map_boards.Refused as error:
            return json.dumps(dict(error=str(error)), ensure_ascii=False), str(error)
        except Exception as error:          # A fault here must neither end the server nor tell the agent about hidden things.
            return json.dumps(dict(error=UNAVAILABLE)), repr(error)

    def handle(self, message):
        params = message.get('params') if isinstance(message, dict) and message.get('method') == 'tools/call' else None
        if not isinstance(params, dict) or self._stage != 'ready' or params.get('name') != 'get_map' or 'id' not in message:
            return super().handle(message)
        began, given = time.monotonic(), params.get('arguments')
        given = {} if given is None else given
        text, why = self.get_map(given)
        with open(self.mail.folder / 'server.jsonl', 'a', encoding='utf-8') as log:
            log.write(json.dumps(dict(at=time.time(), tool='get_map', arguments=given, seconds=round(time.monotonic() - began, 3), answer=text, why=why)) + '\n')
        return self._result(message['id'], dict(content=[dict(type='text', text=text)], isError=why is not None))


if __name__ == '__main__':
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr         # A stray print must not corrupt the protocol.
    try:
        MapServer(sys.argv[1]).serve(reader, writer)
    except BrokenPipeError:
        pass
