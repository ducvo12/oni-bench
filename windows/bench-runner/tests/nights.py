"""Made-up attempts of First Night that are over, with everything that a real one leaves for the Run Viewer: a small colony that changes, its pictures, the history and the result.

The files have the shape that game/Watcher.cs, agent/night_server.py and agent/judged.py write, and the answers of get_map are drawn by the real agent/map_boards.py. No game, account or model.
"""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'agent'), str(HERE)]
import config           # noqa: E402
import map_boards       # noqa: E402
import mapworld         # noqa: E402

HIDDEN = 'Hidden Geyser'        # is only in the fog


def colony():
    """96 by 64 cells: a base in sandstone with a pond, wires, pipes, a farm and a cold and a hot side. The rim is in the fog, with a geyser in it."""
    w = mapworld.World(0, 0, 96, 64)
    w.has_radiation = False
    for x, y in w.inside:
        d = math.hypot((x - 46) / 1.25, y - 30)
        wave = 3 * math.sin(x / 5) + 2 * math.cos(y / 4)
        rock = 'Granite' if y < 14 + wave / 2 else 'IronOre' if (x // 3 + y // 2) % 11 == 0 else 'Algae' if (x // 4 + y // 3) % 9 == 0 else 'Dirt' if y > 44 + wave else 'Cuprite' if (x // 3 * 7 + y // 2 * 5) % 23 == 0 else 'SandStone'
        if x > 72 + wave:
            rock = 'Ice' if (x + y) % 5 else 'Snow'
        w.set([(x, y)], element=rock, temperature=round(24 + (x - 46) * (-.8 if x > 60 else .12) + (30 if y < 8 else 0), 1), kg=1200 + (x * 37 + y * 91) % 600, light=0, decor=-5)
        if d > 26 + wave / 2:
            w.fog.add((x, y))
    room = mapworld.area(34, 28, 24, 5) + mapworld.area(34, 34, 24, 5)
    w.set(room, element='Oxygen', temperature=24.5, kg=1.8, decor=12)
    for x, y in room:
        w.set([(x, y)], light=1800 if abs(x - 46) < 5 else 200)
    w.set(mapworld.area(50, 28, 8, 1), element='CarbonDioxide', kg=1.9)
    w.set(mapworld.area(34, 28, 6, 1), element='Oxygen', air='2', kg=.9)
    w.set(mapworld.area(20, 18, 11, 5), element='Water', temperature=18.0, kg=1000)
    w.set(mapworld.area(20, 23, 11, 3), element='Oxygen', air='1', kg=.4, germ=None)
    w.set(mapworld.area(24, 18, 5, 2), germ=dict(symbol='F', name='Food Poisoning', count=5200))
    w.set(mapworld.area(34, 34, 9, 5), room='Barracks')
    w.set(mapworld.area(8, 52, 4, 3), element='Magma', temperature=1420.0, kg=1840)
    w.pod = 46, 30
    w.building('Printing Pod', 'X', mapworld.area(45, 28, 4, 4))
    for x in range(34, 58):
        w.building('Tile', 'T', [(x, 33)], element='SandStone', priority=5, solid=True, layer=9)
    w.building('Ladder', 'L', mapworld.area(44, 28, 1, 11), element='SandStone', priority=5)
    w.building('Manual Generator', 'P', mapworld.area(35, 28, 2, 2), element='Cuprite', priority=6)
    w.building('Oxygen Diffuser', 'O', mapworld.area(40, 28, 2, 2), element='Cuprite', priority=7)
    w.building('Storage Bin', 'S', mapworld.area(55, 34, 1, 2), element='SandStone', priority=5)
    for x in range(36, 42):
        w.segment('power', 'Wire', 'Wire', x, 28, (0 if x == 36 else 1) | (0 if x == 41 else 2))
    for x in range(31, 36):
        w.segment('liquid', 'LiquidConduit', 'Liquid Pipe', x, 25, (0 if x == 31 else 1) | (0 if x == 35 else 2), planned=x > 33)
    for x in 50, 52, 54:
        w.plant('Mealwood', 'BasicSingleHarvestPlant', mapworld.area(x, 28, 1, 2), wild=x == 54)
    w.people = [w.entity('Duplicant', n, x, 28) for n, x in (('Ada', 43), ('Bo', 47), ('Ren', 48))]
    w.entity('Hatch', None, 53, 34)
    w.debris('SandStone', 38, 28, 400.0)
    w.debris('Cuprite', 57, 28, 120.0)
    w.building(HIDDEN, 'Z', mapworld.area(80, 50, 4, 3))
    w.entity('Shine Bug', None, 84, 40)
    return w


class Night:
    """Writes one attempt, turn by turn"""

    def __init__(self, folder, **sets):
        self.folder, self.clock, self.wall, self.seq, self.n, self.turn = Path(folder), 0.0, 0.0, 0, 0, 1
        self.began, self.used, self.state, self.lines = time.time() - 4000, dict(inputTokens=0, outputTokens=0, cachedInputTokens=0, cacheWriteInputTokens=0, reasoningOutputTokens=0, totalTokens=0), dict(ids={}, last=0), []
        (self.folder / 'snapshots').mkdir(parents=True)
        want = {**config.load(HERE.parent / 'configs/first-night.json', 'config'), **sets}
        self.run = dict(config='first-night', id='c' * 64, settings=want, save=dict(seed='V-SNDST-1', sha256='0' * 64), evaluation=dict(cots=3), profile={}, objective='first-night')
        (self.folder / 'config.json').write_text(json.dumps(self.run))
        self.world, self.other, self.pictures = colony(), mapworld.World(120, 0, 24, 24), []
        self.other.set(mapworld.area(120, 0, 24, 6), element='Regolith')
        self.note('attempt', session=self.folder.name)
        self.picture('start')
        self.note('turn_started', prompt='You are playing Oxygen Not Included', model=want['model'], effort=want['effort'])

    def note(self, event, **facts):
        self.seq += 1
        line = dict(seq=self.seq, at=round(self.began + self.wall, 3), wall_seconds=round(self.wall, 3), simulated_seconds=round(self.clock, 1), turn=self.turn if event != 'attempt' else None, source='driver', event=event, **facts)
        self.lines.append(line)
        with open(self.folder / 'history.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(line, ensure_ascii=False) + '\n')
        return self.seq

    def picture(self, kind):
        self.n += 1
        raw = json.dumps(mapworld.picture([(1, 'Terra', self.world), (2, 'Star Hopper', self.other)], self.clock)).encode()
        data = gzip.compress(raw, 6, mtime=0)
        (self.folder / 'snapshots' / f'{self.n}.json.gz').write_bytes(data)
        with open(self.folder / 'snapshots/index.jsonl', 'a') as f:
            f.write(json.dumps(dict(n=self.n, kind=kind, file=f'{self.n}.json.gz', at=self.began + self.wall, turn=self.turn, simulated_seconds_left=round(self.run['settings']['game_seconds'] - self.clock, 1), clock=self.clock,
                                    raw=len(raw), bytes=len(data), seconds=dict(read=.2, pack=.05))) + '\n')

    def reply(self, tokens=3000, out=200, wall=8):
        self.wall += wall
        delta = dict(inputTokens=tokens, outputTokens=out, cachedInputTokens=tokens // 2, cacheWriteInputTokens=0, reasoningOutputTokens=out // 2, totalTokens=tokens + out)
        self.used = {k: self.used[k] + v for k, v in delta.items()}
        self.note('model_reply', tokens=delta, used=dict(self.used))

    def call(self, tool, arguments, answer, within=None, via=None, failed=False, inside=(), **more):
        n = self.note('tool_call', tool=tool, arguments=arguments, within=within, via=via)
        for deed in inside:
            deed(n)
        text = answer() if callable(answer) else answer
        self.wall += .2
        self.note('tool_result', call=n, tool=tool, failed=failed, answer=text if isinstance(text, str) else json.dumps(text, separators=(',', ':'), ensure_ascii=False), **more)
        return n

    def map(self, x, y, w=30, h=14, overlays=None, **more):
        view = dict(x=x, y=y, w=w, h=h, anchor='center')
        left, bottom = map_boards.corner(view)
        body, ids = map_boards.render(view, overlays or map_boards.DEFAULTS, self.world.snapshot(left, bottom, w, h), self.state['ids'], self.state['last'])
        self.state = dict(ids=ids.known, last=ids.last)
        return self.call('get_map', dict(x=x, y=y, w=w, h=h, **(dict(overlays=overlays) if overlays else {})), body, **more)

    def build(self, kind, x, y, w=2, h=2, symbol='F', **more):
        made = self.world.order('build', kind, mapworld.area(x, y, w, h), symbol=symbol)
        self.state['last'] += 1
        self.state['ids'][made['key']] = self.state['last']
        return self.call('build', dict(type=kind, x=x, y=y), dict(id=self.state['last'], materials=['Sandstone']), **more)

    def dig(self, x, y, w=1, h=1, **more):
        for c in mapworld.area(x, y, w, h):
            self.world.order('dig', 'Sandstone', [c])
        return self.call('dig', dict(x=x, y=y, w=w, h=h), dict(marked=w * h), **more)

    def advance(self, seconds, done=(), reason='deadline'):
        """done: what is finished meanwhile, by kind"""
        n = self.note('tool_call', tool='advance', arguments=dict(seconds=seconds), within=None, via=None)
        self.picture('decided')
        self.clock, self.wall, self.turn = round(self.clock + seconds, 1), self.wall + seconds / 3, self.turn + 1
        world = self.world
        for order in [o for o in world.objects if o['kind'] == 'order' and (o['type'] in done or o['action'] in done)]:
            world.objects.remove(order)
            if order['action'] == 'build':
                world.building(order['type'], order['symbol'], order['cells'], element='SandStone', priority=5)
            elif order['action'] == 'dig':
                world.set(order['cells'], element='Oxygen', kg=1.7, temperature=24.0)
        for person, step in zip(world.people, (1, 2, 3)):
            person['cells'] = [(37 + (person['cells'][0][0] * 3 + step * int(self.clock)) % 18, 28)]
        self.note('interval', call=n, elapsed=seconds, reason=reason, time=dict(cycle=1, seconds=int(self.clock)), interrupts=[], happened=[dict(event='order_completed')] * len(done), faults=[])
        self.note('tool_result', call=n, tool='advance', failed=False, answer=json.dumps(dict(elapsed=seconds, reason=reason, remaining_seconds=self.run['settings']['game_seconds'] - self.clock)))
        self.picture('woke')

    def end(self, outcome='success', reason='barracks_completed', detail=None):
        self.note('outcome', ending=dict(outcome=outcome, reason=reason, by='game', at=self.began + self.wall, simulated_seconds=self.clock, detail=detail), final_state='clock')
        self.picture('final')
        (self.folder / 'map.state').write_text(json.dumps(self.state))
        calls = [e for e in self.lines if e['event'] == 'tool_call']

        def count(inside):
            names = [e['tool'] for e in calls if (e['within'] is not None) == inside]
            return {n: names.count(n) for n in sorted(set(names))}
        self.result = dict(
            session=self.folder.name, config='first-night', config_id='c' * 64, settings=self.run['settings'], custom_prompt=False, save=self.run['save'], success=outcome == 'success', outcome=outcome, termination_reason=reason, detail=detail,
            ended_by='game', simulated_seconds=self.clock, wall_seconds=round(self.wall, 3), tokens=dict(total=self.used['inputTokens'] + self.used['outputTokens'], input=self.used['inputTokens'], cached_input=self.used['cachedInputTokens'],
                                                                                                    cache_write_input=0, output=self.used['outputTokens'], reasoning_output=self.used['reasoningOutputTokens']),
            model_replies=sum(e['event'] == 'model_reply' for e in self.lines), mcp_calls=dict(total=sum(count(False).values()), by_the_agent=count(False), by_scripts_and_batches=count(True)),
            scripts=dict(executions=count(False).get('run_script', 0), seconds=1.5, cpu_seconds=.8, seconds_in_tools=.4), web_searches=1, initialization=dict(simulated_seconds=15.02, wall_seconds=5), missing=[], operator=dict(stopped=None))
        (self.folder / 'result.json').write_text(json.dumps(self.result))
        (self.folder / 'ending.json').write_text(json.dumps(self.lines[-1]['ending']))
        return self


def played(folder, slower=0, **sets):
    """A whole attempt with everything in it that the viewer treats in a way of its own"""
    n = Night(folder, **sets)
    n.reply()
    n.note('reasoning_summary', summary=['Looking around first'])
    n.note('agent_message', text='I will look at the colony and then build three cots.')
    n.note('web_search', query='oxygen not included barracks size')
    n.call('get_status', {}, dict(population=3))
    n.map(46, 33)
    n.reply(9000)
    n.dig(30, 26, 3, 2)
    n.build('Cot', 35, 34)
    n.build('Cot', 37, 34)
    n.advance(60 + slower, done=('dig',))
    n.reply(12000)
    n.call('run_script', dict(code='return summary()'), dict(cots=2, free=[39, 41]), inside=[lambda at: n.map(46, 40, 20, 8, within=at, via='script'), lambda at: n.build('Cot', 39, 34, within=at, via='script')])
    n.call('build', dict(type='Cot', x=80, y=60), dict(error='placement_rejected', message='Not revealed'), failed=True)
    for x in 34, 36, 38, 40:
        n.call('inspect_cell', dict(cells=[[x, 34]]), dict(tables={}))
    n.advance(90 + slower, done=('Cot',))
    n.reply(15000, wall=20)
    n.map(40, 30, 24, 10, overlays=['temperature', 'orders'])
    n.call('batch', dict(calls=[]), lambda: '{"succeeded":2,"failed":0,"results":[%s,%s]}' % (n.lines[-3]['answer'], n.lines[-1]['answer']),
           inside=[lambda at: n.map(46, 30, 16, 8, overlays=['structures'], within=at, via='batch'), lambda at: n.call('get_budget', {}, dict(tokens_remaining=1), within=at, via='batch')])
    n.dig(58, 30, 2, 3)
    n.advance(120 + slower, done=('dig',))
    n.reply(9000)
    n.advance(30)
    return n


def register(data, night, name='Night', request=None, **facts):
    """The entry of the dashboard for it. data: the folder of the dashboard"""
    key = uuid.uuid4().hex[:12]
    folder = Path(data) / 'attempts' / key
    folder.mkdir(parents=True)
    r = night.result
    made = dict(id=key, name=name, request=request or dict(benchmark='first-night', sets={k: v for k, v in night.run['settings'].items() if k in ('save', 'model', 'effort', 'web', 'speed', 'game_seconds', 'tokens', 'wall_minutes')} | dict(agent=night.run['settings'].get('agent', 'codex')),
                                                               prompt=None, account=night.run['settings'].get('agent', 'codex'), inspect='auto'), custom=False, prompt='You are playing Oxygen Not Included', created=round(night.began, 1), state='over', session=str(night.folder), pid=None,
                began=night.began, ended=night.began + night.wall, problem=None, outcome=dict(outcome=r['outcome'], reason=r['termination_reason'], detail=r['detail']),
                result=dict({k: r[k] for k in ('simulated_seconds', 'wall_seconds', 'model_replies')}, tokens=r['tokens']['total'], calls=r['mcp_calls']['total']), dirty=False)
    made.update(facts)
    (folder / 'attempt.json').write_text(json.dumps(made))
    return key


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()
