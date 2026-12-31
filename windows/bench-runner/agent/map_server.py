"""The MCP server of the profile map-v1: the tools of server.py, all but dig and wait unchanged, a dig for rectangles, build, cancel, deconstruct, set_priority, harvest, sweep, mop, move_to, advance instead of wait, get_events, batch, get_map, get_status, get_reports, get_resources, get_buildable,
get_orders, find, get_research, set_research, get_skills, learn_skill, get_chore_priorities, set_chore_priority, get_schedules, set_schedule, get_printables, choose_printable, get_configure, configure, inspect_cell, inspect_id, inspect_dupe, run_script and the five tools for the files of the workspace.

    python -B map_server.py <session folder>

The readings, dig, build, cancel, deconstruct, set_priority, harvest, sweep, mop, move_to, configure, set_research, learn_skill, set_chore_priority, set_schedule and choose_printable ask the game for one answer each through the same numbered calls. Only the last fifteen change something there, and the first get_printables of an offer makes the game roll its cards. The current world, a viewport per
world, the run's short IDs and the information alerts given so far are in map.state in the session folder, because Codex can start this server more than once. They change only when a call succeeds,
and never with get_reports, get_resources, get_buildable, the research or the skill tools. get_orders, find, build and the configuration and inspection tools only use the IDs and the current world, and give new IDs to the objects and orders that they name. get_chore_priorities gives IDs to duplicants, the two schedule tools to them and to schedules, get_printables one to an offer, and dig, cancel, deconstruct, set_priority, harvest, sweep, mop, move_to, set_chore_priority and choose_printable change none of this.
The game side gives worlds their numbers (Worlds in game/MapReader.cs).
advance lets time run. It can move the view, gives IDs like a reading, and keeps in map.state where get_events finds what happened. Calls that came before its answer are not carried out after it.
A call that a script or batch makes goes through handle() like one of the agent, so it has the same checks, numbers, log and saved state. Only its answer goes to the script, or into the one of batch.
"""
import functools
import json
import os
import queue
from pathlib import Path
import re
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import advance          # noqa: E402
import batch            # noqa: E402
import build            # noqa: E402
import buildable        # noqa: E402
import cancel           # noqa: E402
import chores           # noqa: E402
import deconstruct      # noqa: E402
import colony_status    # noqa: E402
import configuration    # noqa: E402
import daily_reports    # noqa: E402
import dig              # noqa: E402
import events           # noqa: E402
import find             # noqa: E402
import harvest          # noqa: E402
import inspection       # noqa: E402
import map_boards       # noqa: E402
import mop              # noqa: E402
import move             # noqa: E402
import orders           # noqa: E402
import priority         # noqa: E402
import printables       # noqa: E402
import research         # noqa: E402
import resources        # noqa: E402
import sandbox          # noqa: E402
import schedules        # noqa: E402
import scripting        # noqa: E402
import server           # noqa: E402
from oni_interface.server import MAX_LINE, McpServer         # noqa: E402
import skills           # noqa: E402
import sweep            # noqa: E402
import workspace        # noqa: E402

# The reason goes to server.jsonl, not to the agent.
UNAVAILABLE = dict(get_map='The map is unavailable.', get_status='The status is unavailable.', get_reports='The reports are unavailable.',
                   get_resources='The resources are unavailable.', get_buildable='The construction menu is unavailable.', get_orders='The orders are unavailable.', find='The search is unavailable.',
                   get_research='The research is unavailable.', set_research='The research is unavailable. It is unknown whether something was changed.',
                   get_skills='The skills are unavailable.', learn_skill='The skills are unavailable. It is unknown whether something was changed.',
                   get_chore_priorities='The priorities are unavailable.', set_chore_priority='The priorities are unavailable. It is unknown whether something was changed.',
                   get_schedules='The schedules are unavailable.', set_schedule='The schedules are unavailable. It is unknown whether something was changed.',
                   get_printables='The printables are unavailable.', choose_printable='The printables are unavailable. It is unknown whether something was changed.',
                   dig='The game failed. It is unknown whether orders were placed.',
                   build='The game failed. It is unknown whether something was placed.',
                   cancel='The game failed. It is unknown whether something was cancelled.', deconstruct='The game failed. It is unknown whether orders were placed.',
                   set_priority='The game failed. It is unknown whether priorities were changed.', harvest='The game failed. It is unknown whether harvests were changed.', sweep='The game failed. It is unknown whether orders were placed.', mop='The game failed. It is unknown whether orders were placed.',
                   move_to='The game failed. It is unknown whether something was ordered.',
                   get_configure='The settings are unavailable.', configure='The settings are unavailable. It is unknown whether something was changed.',
                   **{t['name']: 'The inspection is unavailable.' for t in inspection.TOOLS},
                   advance='The game failed. It is unknown how much time has passed.', get_events='The events are unavailable.', batch='The game failed. It is unknown what was done.',
                   run_script='sandbox_unavailable', **{t['name']: 'The workspace is unavailable.' for t in workspace.TOOLS})
FILES = [t['name'] for t in workspace.TOOLS]


def describe(available):
    """The wording of research/mcp-design.md, without what this run does not have."""
    groups = [g for g in map_boards.GROUPS if set(map_boards.GROUPS[g]) <= set(available)]
    text = [
        'Shows the colony as character grids. You start each run with an 80 × 60 view centered on the Printing Pod. You can request smaller views. The maximum '
        'width is 80 tiles and the maximum height is 60 tiles. Set `world` to an integer ID from `get_status` to switch worlds. Home is always 1. Omit `world` to '
        'stay on the current world. Your first view of another planetoid or a rocket interior defaults to 80 × 60 centered on the bounding rectangle of its '
        'revealed cells. Each world remembers its own coordinates, dimensions and anchor. Calling get_map() or requesting overlays without changing the viewport '
        'reuses that world’s saved rectangle. Selecting an unavailable world returns an error and keeps your current view.',
        'Supply `x` and `y` together to move, `w` and `h` together to resize, or both pairs to do both. Omitted viewport settings keep their previous values. '
        'The initial anchor is "center". Set "anchor":"bottom_left" to use the saved or supplied coordinates as the lower-left corner. The anchor stays in '
        'effect until you change it.',
        'For example, if your view is centered on (100, 100), get_map({"anchor":"bottom_left"}) moves the lower-left corner to (100, 100). Then '
        'get_map({"w":20,"h":20}) keeps that corner and shows x = 100–119 and y = 100–119.',
        'Each successful call returns the current x, y, w, h and anchor once for all boards. Every board labels both X endpoints, intervening multiples of 10 '
        'where space permits, and every Y row. X increases rightward and Y increases upward. The first row has the highest Y. An 80 × 60 view centered at '
        '(100, 100) covers x = 60–139 and y = 70–129 inclusive.',
        'Use `get_status` for world size and coordinate limits. Outside the world, cells show ~. Inside the world, unrevealed cells show ?. A view entirely outside the world returns only ~ cells and becomes your '
        'current viewport.',
        'Seeing one occupied tile of a building, plant or construction order gives you its full bottom-left coordinates and dimensions, even if the footprint '
        'extends outside the viewport or into fog. A plant’s tip is enough even if its root is out of view. Boards keep the requested dimensions and '
        'unrevealed cells still show ?. The Rooms overlay shows only room types and their legend. Use `inspect_cell` on a tile for room details.',
        'Omit `overlays` to receive the five default boards. If you supply `overlays`, you receive only the boards and groups listed for that call. Request any '
        'combination of "structures", "fluids", "entities", "orders" and "debris" individually or alongside other overlays. Use "defaults" as shorthand for all five.',
        'Every requested board includes its grid and legend. If a record table for that board is absent, there are no matching visible records. Nonempty tables '
        'keep a fixed column order and use null for inapplicable values. Spatial records follow the grid from top to bottom and left to right, with ties ordered by ID.',
        'If supplied, `overlays` must contain at least one selector and every selector must be valid. You can request all supported boards in one call. Repeated '
        'selectors and overlapping groups are allowed. Each board appears once, in order of first occurrence after expanding groups. Invalid requests return an '
        'error without any boards or changes to your saved view.',
        'Use `inspect_cell` for detailed measurements at one tile or an explicit list of tiles.',
        'The orders board shows a planned building by the lowercase letter of its category. The other orders are X dig, D deconstruct, S sweep, V move to (at the destination of a loose item), M mop, H harvest, U uproot, W wrangle, A attack, '
        'I disinfect, E empty pipe, C configure (a setting or an action of `configure` that still waits) and * for several.',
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
        world=dict(type='integer', minimum=1, description='The ID of a viewable world, from get_status. Omit it to stay on the current world.'),
        x=whole(-far, far, 'With y: the anchor point'), y=whole(-far, far, 'With x: the anchor point'),
        w=whole(1, map_boards.MAX_W, 'With h: width in tiles'), h=whole(1, map_boards.MAX_H, 'With w: height in tiles'),
        anchor=dict(type='string', enum=['center', 'bottom_left']),
        overlays=dict(type='array', minItems=1, items=dict(type='string', enum=map_boards.selectors(available)),
                      description='Boards to return. Omit for the five defaults.'))))


class Arrivals:
    """The lines of a binary reader with the moment at which each one came, also while the server is busy with another call."""

    def __init__(self, reader):
        self.lines, self.at = queue.Queue(), None           # at: when the last line that was returned had come
        threading.Thread(target=self.pump, args=[reader], daemon=True).start()

    def pump(self, reader):
        line = True
        while line:
            try:
                line = reader.readline(MAX_LINE + 1)
            except (OSError, ValueError):
                line = b''
            self.lines.put((time.monotonic(), line))

    def readline(self, most=None):
        self.at, line = self.lines.get()
        return line


class MapServer(server.Server):
    unavailable, outside_batch, outside_scripts = UNAVAILABLE, batch.OUTSIDE, scripting.OUTSIDE        # night_server.py has others

    def __init__(self, folder):
        super().__init__(folder)
        self._info = dict(name='oni', version='1.26.0')
        try:
            self.start = json.loads(self.read('map.start'))
        except (OSError, ValueError):       # No run yet, only a question which tools there are.
            self.start = {}
        self.available = map_boards.boards_available(self.start.get('radiation') is True)
        self.session = type('Tools', (), dict(tools=[*(dict(dig=dig.TOOL, wait=advance.TOOL).get(t['name'], t) for t in server.TOOLS), build.TOOL, cancel.TOOL, deconstruct.TOOL, priority.TOOL, harvest.TOOL, sweep.TOOL, mop.TOOL, move.TOOL, tool(self.available), colony_status.TOOL, daily_reports.TOOL, resources.TOOL, buildable.TOOL, orders.TOOL, find.TOOL, *research.TOOLS, *skills.TOOLS, *chores.TOOLS, *schedules.TOOLS, *printables.TOOLS, *configuration.TOOLS,
                                                      *inspection.TOOLS, events.TOOL, batch.TOOL, scripting.TOOL, *workspace.TOOLS]))
        self.faults, self.script = None, None         # script: the workspace and the measured facts of the script that runs now
        self.batched, self.arrivals, self.woke = False, None, None     # a call of batch runs now, the lines that came in, and when the last advance was over

    def read(self, name):
        for wait in [.02] * 50 + [0]:       # Windows can refuse a file while the other side replaces it.
            try:
                return (self.mail.folder / name).read_text(encoding='utf-8-sig')
            except PermissionError:
                time.sleep(wait)
        raise OSError(f'{name} could not be read')

    def state(self):
        """The current world, the saved viewports, the IDs and the information given so far."""
        try:
            return json.loads(self.read('map.state'))
        except FileNotFoundError:
            if type(self.start.get('x')) is not int or type(self.start.get('y')) is not int:
                raise OSError('no starting point in map.start') from None
            return dict(world=1, views={'1': dict(x=self.start['x'], y=self.start['y'], w=80, h=60, anchor='center')}, ids={}, last=0, told=[])

    def save(self, state):
        new = self.mail.folder / f'map.state.{os.getpid()}'
        new.write_text(json.dumps(state), encoding='utf-8')
        for wait in [.02] * 50 + [0]:
            try:
                return os.replace(new, self.mail.folder / 'map.state')
            except PermissionError:
                time.sleep(wait)
        raise OSError('map.state could not be saved')

    def lost(self):
        """Why the run takes no calls, or None."""
        return next((why for name, why in (('submitted', 'already submitted'), ('expired', 'the time is over')) if (self.mail.folder / name).exists()), None) or self.mail.problem()

    def still_on(self):
        if self.lost():
            raise configuration.Refusal(dict(error='run_ended', message='The run has ended.'))

    def ask(self, line, name):
        """The game's reading for this call. Empty for a world that cannot be viewed, whatever the reason."""
        why = self.lost()
        if why:
            raise OSError(why)
        answer = self.mail.ask(line)
        if not re.fullmatch(name + r'\.[0-9]+', answer):
            raise OSError('the game gave no reading')
        seen = json.loads(self.read(answer))
        if not seen:
            raise map_boards.Refused('World unavailable')
        return seen

    def snapshot(self, world, view):
        """(the reading, the viewport with its coordinates). A first view is asked for relative to the middle of the revealed cells."""
        if not 1 <= world <= 9999:
            raise map_boards.Refused('World unavailable')
        first = view['x'] is None
        left, bottom = map_boards.corner(dict(view, x=0, y=0) if first else view)
        seen = self.ask(f'get_map|{world}|{"~" * first}{left}|{"~" * first}{bottom}|{view["w"]}|{view["h"]}', 'map')
        if seen.get('unrevealed'):
            raise map_boards.Refused('Nothing is revealed in this world yet. Supply x and y to choose a view.')
        return seen, dict(view, **dict(zip('xy', seen['middle']))) if first else view

    def get_map(self, given):
        """(the answer, the state after it)"""
        state = self.state()
        world, view, boards = map_boards.settle(state['world'], state['views'], given, self.available)
        seen, view = self.snapshot(world, view)
        self.faults = seen.get('faults')
        body, ids = map_boards.render(view, boards, seen, state['ids'], state['last'])
        return body, dict(state, world=world, views={**state['views'], str(world): view}, ids=ids.known, last=ids.last)

    def get_status(self, given):
        world, sections = colony_status.settle(given)
        state = self.state()
        seen = self.ask(colony_status.call(world, sections), 'colony')
        body, ids, told = colony_status.render(sections, seen, state['world'], state['ids'], state['last'], state['told'])
        return body, dict(state, ids=ids.known, last=ids.last, told=told)

    def get_reports(self, given):
        wanted = daily_reports.settle(given)
        return daily_reports.render(*wanted, self.ask(daily_reports.call(*wanted), 'reports')), None

    def get_resources(self, given):
        world, categories, single = resources.settle(given)
        line = resources.call(self.state()['world'] if world is None else world)
        return resources.render(categories, single, self.ask(line, 'resources')), None

    def get_buildable(self, given):
        world, categories, single, depth = buildable.settle(given)
        line = buildable.call(self.state()['world'] if world is None else world, depth)
        return buildable.render(categories, single, depth, self.ask(line, 'buildable')), None

    def get_orders(self, given):
        world, filters = orders.settle(given)
        state = self.state()
        seen = self.ask(orders.call(state['world'] if world is None else world), 'orders')
        self.faults = seen['faults']
        body, ids = orders.render(filters, seen, state['ids'], state['last'])
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def find(self, given):
        wanted = find.settle(given)
        state = self.state()
        world = state['world'] if wanted['world'] is None else wanted['world']
        seen = self.ask(find.call(world, wanted['kind']), 'find')
        self.faults = seen['faults']
        view = state['views'].get(str(world)) if wanted['viewport_only'] else None
        if wanted['viewport_only'] and view is None:
            raise map_boards.Refused('This world has no saved view yet. Call get_map for it first, or leave out viewport_only.')
        body, ids = find.render(wanted, view, seen, state['ids'], state['last'])
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def get_research(self, given):
        wanted = research.settle('get_research', given)
        return research.render(wanted, self.ask(research.call('get_research', wanted), 'research')), None

    def set_research(self, given):
        name = research.settle('set_research', given)
        return research.answer(name, self.ask(research.call('set_research', name), 'research')), None

    def get_skills(self, given):
        wanted, known = skills.settle('get_skills', given), self.state()['ids']
        line = skills.call('get_skills', wanted, known)
        return skills.render(wanted, self.ask(line, 'skills') if line else None, known), None

    def learn_skill(self, given):
        wanted = skills.settle('learn_skill', given)
        return skills.answer(wanted, self.ask(skills.call('learn_skill', wanted, self.state()['ids']), 'skills')), None

    def get_chore_priorities(self, given):
        wanted, state = chores.settle('get_chore_priorities', given), self.state()
        ids = map_boards.Ids(state['ids'], state['last'])
        body = chores.render(wanted, self.ask(chores.call('get_chore_priorities', wanted, state['ids']), 'chores'), ids)
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def set_chore_priority(self, given):
        wanted, known = chores.settle('set_chore_priority', given), self.state()['ids']
        return chores.answer(wanted, self.ask(chores.call('set_chore_priority', wanted, known), 'chores'), known), None

    def get_schedules(self, given):
        wanted, state = schedules.settle('get_schedules', given), self.state()
        ids = map_boards.Ids(state['ids'], state['last'])
        body = schedules.render(self.ask(schedules.call('get_schedules', wanted, state['ids']), 'schedules'), ids)
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def set_schedule(self, given):
        wanted, state = schedules.settle('set_schedule', given), self.state()
        ids = map_boards.Ids(state['ids'], state['last'])
        body = schedules.answer(wanted, self.ask(schedules.call('set_schedule', wanted, state['ids']), 'schedules'), ids)
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def get_printables(self, given):
        printables.settle('get_printables', given)
        state = self.state()
        ids = map_boards.Ids(state['ids'], state['last'])
        body = printables.render(self.ask(printables.call('get_printables', given, state['ids']), 'printables'), ids)
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def choose_printable(self, given):
        wanted = printables.settle('choose_printable', given)
        return printables.answer(wanted, self.ask(printables.call('choose_printable', wanted, self.state()['ids']), 'printables')), None

    def dig(self, given):
        world, *area = dig.settle(given)
        return dig.render(self.ask(dig.call(self.state()['world'] if world is None else world, *area), 'dig')), None

    def build(self, given):
        wanted = build.settle(given)
        state = self.state()
        ids = map_boards.Ids(state['ids'], state['last'])
        body = build.render(wanted, self.ask(build.call(state['world'] if wanted['world'] is None else wanted['world'], wanted), 'place'), ids)
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def deconstruct(self, given):
        wanted = deconstruct.settle(given)
        state = self.state()
        line = deconstruct.call(wanted, state['world'], state['ids'])
        if not line:
            self.still_on()
        seen = self.ask(line, 'deconstruct') if line else None
        self.faults = seen and seen['faults']
        return deconstruct.render(wanted, seen, state['ids']), None

    def set_priority(self, given):
        wanted = priority.settle(given)
        state = self.state()
        line = priority.call(wanted, state['world'], state['ids'])
        if not line:
            self.still_on()
        seen = self.ask(line, 'priority') if line else None
        self.faults = seen and seen['faults']
        return priority.render(wanted, seen, state['ids']), None

    def harvest(self, given):
        wanted = harvest.settle(given)
        state = self.state()
        line = harvest.call(wanted, state['world'], state['ids'])
        if not line:
            self.still_on()
        seen = self.ask(line, 'harvest') if line else None
        self.faults = seen and seen['faults']
        return harvest.render(wanted, seen, state['ids']), None

    def sweep(self, given):
        wanted = sweep.settle(given)
        state = self.state()
        line = sweep.call(wanted, state['world'], state['ids'])
        if not line:
            self.still_on()
        seen = self.ask(line, 'sweep') if line else None
        self.faults = seen and seen['faults']
        return sweep.render(wanted, seen, state['ids']), None

    def mop(self, given):
        world, *area = mop.settle(given)
        return mop.render(self.ask(mop.call(self.state()['world'] if world is None else world, *area), 'mop')), None

    def move_to(self, given):
        wanted = move.settle(given)
        state = self.state()
        seen = self.ask(move.call(wanted, state['world'], state['ids']), 'move')
        self.faults = seen.get('faults')
        return move.render(wanted, seen, state['ids']), None

    def cancel(self, given):
        wanted = cancel.settle(given)
        state = self.state()
        line = cancel.call(wanted, state['world'], state['ids'])
        if not line:
            self.still_on()
        seen = self.ask(line, 'cancel') if line else None
        self.faults = seen and seen['faults']
        return cancel.render(wanted, seen, state['ids']), None

    def advance(self, given):
        wanted = advance.settle(given)
        state = self.state()
        why = self.lost()
        if why:
            raise OSError(why)
        file, bar, left = self.mail.ask(advance.call(wanted, state['ids'])).partition('|')
        if not bar or not re.fullmatch(r'advance\.[0-9]+', file):
            raise OSError('the game gave no answer')
        seen = json.loads(self.read(file))
        problem = advance.refused(wanted, seen, state['ids'])
        if problem:
            raise problem
        self.faults = seen['faults']
        return advance.render(seen, file, float(left), state)

    def get_events(self, given):
        wanted = events.settle(given)
        state = self.state()
        if 'world' in wanted:
            self.ask(colony_status.call(wanted['world'], ['time']), 'colony')           # can it be viewed?
        else:
            self.still_on()
        body, ids = events.render(wanted, json.loads(self.read(state['events'])) if state.get('events') else None, state['ids'], state['last'])
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def batch(self, given):
        """The text of the answer"""
        calls = batch.settle(given, [t['name'] for t in self.session.tools], self.outside_batch)
        self.still_on()
        self.batched = True
        try:
            return batch.run(calls, self.inner, self.lost)
        finally:
            self.batched = False

    def configure(self, name, given):
        """get_configure and configure"""
        wanted = configuration.settle(name, given)
        state = self.state()
        seen = self.ask(configuration.call(name, wanted, state['ids']), 'configure')
        self.faults = seen.pop('faults', None)
        body, ids = configuration.render(wanted['id'], seen, state['ids'], state['last'])
        state = dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None
        if 'error' in body:
            if state is not None:       # what was changed before the game failed can name new objects
                self.save(state)
            raise configuration.Refusal(body)
        if self.faults:
            body['incomplete'] = True
        return body, state

    def inspect(self, name, given):
        """inspect_cell, inspect_id and inspect_dupe"""
        wanted = inspection.settle(name, given)
        state = self.state()
        line = inspection.call(name, wanted, state['world'], state['ids'])
        try:
            seen = self.ask(line, 'inspect') if line else None
        except map_boards.Refused:
            raise configuration.Refusal(dict(error='world_unavailable')) from None
        self.faults = seen and seen['faults']
        body, ids = inspection.render(name, wanted, seen, state['ids'], state['last'])
        return body, dict(state, ids=ids.known, last=ids.last) if ids.last != state['last'] else None

    def own_files(self):
        return workspace.Workspace(self.mail.folder)

    def files(self, name, given):
        """The five tools of the workspace"""
        given = workspace.settle(name, given)
        self.still_on()
        body = getattr(self.script[0] if self.script else self.own_files(), name)(**given)
        if not self.script and name in ('read_file', 'list_files') and len(json.dumps(body, ensure_ascii=False)) > workspace.ANSWER:
            raise workspace.wrong('too_large', f'The answer would have more than {workspace.ANSWER} characters. Use a script.')
        return body, None

    def run_script(self, given):
        """The text of the result, which is JSON already"""
        wanted = scripting.settle(given)
        self.still_on()
        script = scripting.Script(self.mail.folder, self.own_files(), [t['name'] for t in self.session.tools], self.inner, self.lost, outside=self.outside_scripts)
        script.waited = self.waited
        self.script = script.files, script.facts
        try:
            return script.run(wanted)
        finally:
            self.script = None
            self.facts = script.facts

    def waited(self):
        """Real seconds that the operator has held calls back. None in an ordinary run"""
        return 0

    def inner(self, name, given):
        """A call that a script or batch makes: (did it work, the text of the answer). The same way as one of the agent, except that Error is all that the five simple tools say."""
        facts, faults = self.facts, self.faults
        result = self.handle(dict(jsonrpc='2.0', id='script', method='tools/call', params=dict(name=name, arguments=given)))['result']
        self.facts, self.faults = facts, faults
        text = result['content'][0]['text']
        return not result['isError'] and text != 'Error', text

    def reading(self, name, given):
        """(answer, None) or ({'error': ...}, reason for the operator). Nothing is saved before the whole answer exists."""
        try:
            if name in ('run_script', 'batch'):
                return getattr(self, name)(given), None
            body, state = dict(get_map=self.get_map, get_status=self.get_status, get_reports=self.get_reports, get_resources=self.get_resources,
                               get_buildable=self.get_buildable, get_orders=self.get_orders, find=self.find, get_research=self.get_research, set_research=self.set_research, get_skills=self.get_skills, learn_skill=self.learn_skill, get_chore_priorities=self.get_chore_priorities, set_chore_priority=self.set_chore_priority, get_schedules=self.get_schedules, set_schedule=self.set_schedule, get_printables=self.get_printables, choose_printable=self.choose_printable, dig=self.dig, build=self.build, cancel=self.cancel, deconstruct=self.deconstruct, set_priority=self.set_priority, harvest=self.harvest, sweep=self.sweep, mop=self.mop, move_to=self.move_to, advance=self.advance, get_events=self.get_events,
                               **{t['name']: functools.partial(self.configure, t['name']) for t in configuration.TOOLS},
                               **{t['name']: functools.partial(self.inspect, t['name']) for t in inspection.TOOLS},
                               **{n: functools.partial(self.files, n) for n in FILES})[name](given)
            text = json.dumps(body, ensure_ascii=False, separators=(',', ':'))
            if state is not None:
                self.save(state)
            return text, None
        except configuration.Refusal as error:
            return json.dumps(error.body, ensure_ascii=False, separators=(',', ':')), str(error)
        except map_boards.Refused as error:
            return json.dumps(dict(error=str(error)), ensure_ascii=False), str(error)
        except Exception as error:          # A fault here must neither end the server nor tell the agent about hidden things.
            return json.dumps(dict(error=self.unavailable[name])), repr(error)

    def handle(self, message):
        params = message.get('params') if isinstance(message, dict) and message.get('method') == 'tools/call' else None
        if not isinstance(params, dict) or self._stage != 'ready' or 'id' not in message or params.get('name') not in [t['name'] for t in self.session.tools]:
            return McpServer.handle(self, message)          # also for wait, which only baseline-v1 has
        if self.woke is not None and self.arrivals and self.arrivals.at < self.woke:
            return self.late(message['id'], params)
        if params['name'] not in self.unavailable:
            if not (self.mail.folder / 'expired').exists():
                return super().handle(message)
            self.log(params['name'], params.get('arguments'), 'Error', 'the time is over')
            return self._result(message['id'], dict(content=[dict(type='text', text='Error')], isError=False))
        began, name, given = time.monotonic(), params['name'], params.get('arguments')
        given = {} if given is None else given
        self.faults = self.facts = None
        text, why = self.reading(name, given)
        if name == 'advance' and why is None:
            self.woke = time.monotonic()
        self.log(name, given, text, why, began, **(dict(faults=self.faults) if self.faults else {}), **(dict(measured=self.facts) if self.facts else {}),
                 **(dict(script=True) if self.script else {}), **(dict(batch=True) if self.batched else {}))
        return self._result(message['id'], dict(content=[dict(type='text', text=text)], isError=why is not None))

    def log(self, name, given, text, why, began=None, **more):
        """One line for the operator. Files are cut short, also in a batch, whose calls have lines of their own except for the simple tools of server.py, which say nothing of the batch."""
        def short(tool, args):
            return {k: v if type(v) is not str or len(v) <= 200 else f'{v[:200]}… {len(v)} characters' for k, v in args.items()} if tool in FILES and isinstance(args, dict) else args
        kept = short(name, given)
        if name == 'batch' and why is None:
            kept = dict(calls=[dict(c, args=short(c['tool'], c['args'])) for c in given['calls']])
        with open(self.mail.folder / 'server.jsonl', 'a', encoding='utf-8') as log:
            log.write(json.dumps(dict(at=time.time(), tool=name, arguments=kept, seconds=round(time.monotonic() - began, 3) if began else 0, answer=text[:2000] if name in FILES or name == 'batch' else text, why=why, **more)) + '\n')

    def late(self, key, params):
        """A call that was made before the agent knew what the advance has brought. It belongs to the turn that is over."""
        text = json.dumps(dict(error='turn_ended', message='This call was made before `advance` was over, so it was not carried out.'))
        self.log(params['name'], params.get('arguments'), text, 'made before the end of an advance')
        return self._result(key, dict(content=[dict(type='text', text=text)], isError=True))

    def serve(self, reader, writer):
        self.arrivals = Arrivals(reader)
        super().serve(self.arrivals, writer)


if __name__ == '__main__':
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr         # A stray print must not corrupt the protocol.
    try:
        MapServer(sys.argv[1]).serve(reader, writer)
    except BrokenPipeError:
        pass
