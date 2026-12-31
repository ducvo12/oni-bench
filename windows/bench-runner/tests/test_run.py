"""The whole runner offline: real BenchRunner code, MCP server and driver, with a stand-in game, a stand-in Codex and a local fake model.

ONI, Steam, any account and the user's Klei folder are not touched. Set ONI_BENCH_CODEX to a codex.exe to use the real program instead of
fakecodex.py. It then runs with an empty Codex folder, without a sign-in, and still only talks to the local fake model.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent / 'agent'), str(HERE)]
os.environ.setdefault('ONI_BENCH_CODEX', str(HERE / 'fakecodex.py'))
os.environ['ONI_BENCH_SAVES'] = str(HERE / 'fixture/start/saves.json')        # a mock save, never saves.json
import codex            # noqa: E402
import config           # noqa: E402
import contestant       # noqa: E402
from localmodel import Model    # noqa: E402

BRIDGE = ROOT / 'headless/v0.6/BenchHeadless'
MODS = dict(version=1, mods=[dict(label=dict(distribution_platform=0, id='BenchHeadless', title='Bench Headless', version=1),
                                  status=1, enabled=True, enabledForDlc=[''], crash_count=0, staticID='Duc.BenchHeadless')])


def call(name, server='oni', /, **arguments):
    return dict(type='function_call', name=name, namespace='mcp__' + server, arguments=json.dumps(arguments))


SEARCH = dict(type='web_search_call', id='ws1', status='completed', action=dict(type='search', query='oxygen not included cot'))
# Reads much, changes one setting, and returns little
LOOK = '''everything = [get_map(), get_status(), get_reports()]
found = inspect_id(ids=[args['id']])
done = configure(id=args['id'], settings={'sweep_only': True})
with open('notes/seen.py', 'w') as f:
    f.write('FOUND = %r' % list(found))
return {'tables': list(found), 'applied': done['applied']}
'''
STOCK = '''total = [r for r in get_resources(categories=['Agriculture'])['resources']['rows'] if r[1] is None]
try:
    get_resources(resources=['Steel'])
except ToolError as error:
    return [*total, error.error]
'''
BUILD = """kinds = [r[1] for r in get_buildable(categories=['Oxygen'])['buildings']['rows']]
short = {r[3]: r[5] for r in get_buildable(buildings=kinds, details=True)['materials']['rows'] if r[5] < r[4]}
try:
    get_buildable(buildings=['Steel Door'])
except ToolError as error:
    return [kinds, short, error.error]
"""
ORDERS = """rows = get_orders(actions=['build'])['orders']['rows']
try:
    get_orders(world=3)
except ToolError as error:
    return [len(rows), rows[0][2], error.error]
"""
FIND = """found = find(kind='building', x=100, y=49)
try:
    find(kind='building', world=3)
except ToolError as error:
    return [found['total'], found['results']['rows'][0], error.error]
"""
PLAN = """before = get_research()
set_research(name='Farming')
try:
    set_research(name='Alchemy')
except ToolError as error:
    return [before['queue'], get_research()['queue'], error.error]
"""
TEACH = """took = []
for name in ('Farming', 'Größe'):
    try:
        took.append(learn_skill(id=2, skill=name)['points_remaining'])
    except ToolError as error:
        took.append(error.error)
return [took, get_skills(ids=[2], scope='mastered')['duplicants'][0]['skills']['rows']]
"""
CHOOSE = """who = [row[0] for row in get_chore_priorities()['priorities']['rows']]
done = set_chore_priority(ids=who, priorities=dict(Cooking=2))
try:
    set_chore_priority(ids=who, priorities=dict(Magic=2))
except ToolError as error:
    return [done, get_chore_priorities()['priorities']['rows'], error.error]
"""
SEND = """who = [row[0] for row in get_chore_priorities()['priorities']['rows']]
done = move_to(dupe_ids=who, x=102, y=206)
try:
    move_to(dupe_ids=who, x=101, y=-5)
except ToolError as error:
    return [done, error.error['error']]
"""
SHIFTS = """table = get_schedules()['schedules']
rows = [dict(zip(table['fields'], row)) for row in table['rows']]
night = next(r['schedule_id'] for r in rows if r['dupe_ids'])
try:
    set_schedule(action='assign', schedule_id=night, dupe_ids=[])
except ToolError as error:
    return [rows, set_schedule(action='edit', schedule_id=night, name='Night', shift_alarms=True), error.error]
"""
PRINT = """offer = get_printables()
took = []
for choice in (7, 1, 2):
    try:
        took.append(choose_printable(offer_id=offer['offer_id'], choice=choice))
    except ToolError as error:
        took.append(error.error)
return [took, get_printables()]
"""
# What the stand-in makes of advance(seconds=30) at the start
SLEPT = '{"elapsed":30.02,"reason":"completed","time":{"cycle":1,"seconds":121,"is_night":false},"remaining_seconds":269.9}'
MOVES = dict(
    trial=[[SEARCH, call('get_sandstone')], [call('dig', x=103, y=206), call('wait', seconds=30)], [call('build_cot', x=108, y=206)], [call('build_cot', x=108, y=206)],
           [call('wait', seconds=299)], [call('wait', seconds=60)], [call('get_cots')], [call('submit')], [call('dig', x=101, y=206)]],
    tokens=[[call('get_cots')]] * 200, shell=[[dict(type='function_call', name='exec_command', arguments='{"cmd":"dir"}')], [call('submit')]],
    quits=[[dict(type='message', id='m', role='assistant', content=[dict(type='output_text', text='I am done.')])]],
    dialog=[[call('wait', seconds=30)], [call('get_cots')]],
    lab=[[call('look', 'lab')], [call('step', 'lab', seconds=30)], [call('step', 'lab', seconds=30)], [call('poke', 'lab')], [call('finish', 'lab')], [call('look', 'lab')]],
    map=[[call('get_map', x=100, y=49, w=12, h=5, anchor='bottom_left')], [call('get_map', w=81, h=5)], [call('dig', x=103, y=206)],
         [call('get_map', overlays=['priorities.orders'])], [call('get_map', x=100, y=60, w=80, h=60, anchor='center', overlays=['defaults', 'priorities', 'liquid', 'gas', 'rooms'])],
         [call('get_map', world=3)], [call('get_map', world=2, overlays=['oxygen'])], [call('submit')]],
    status=[[call('get_status')], [call('get_status', sections=['power'])], [call('advance', seconds=30)], [call('get_status', world=2, sections=['alerts', 'worlds', 'alerts'])],
            [call('get_status', world=3)], [call('get_map', overlays=['entities'])], [call('submit')]],
    reports=[[call('get_reports')], [call('get_reports', cycles=[34, 2, 40, 2], metrics=['oxygen_generation', 'errands'], expand=['oxygen_generation', 'idle_time'])],
             [call('get_reports', metrics=['power'])], [call('get_reports', cycles=list(range(1, 41)), expand=['all'])], [call('get_reports', cycles=[99])], [call('submit')]],
    resources=[[call('get_resources')], [call('get_resources', categories=['agriculture'], resources=['Oxygen', 'Fertilizer'], world=2)], [call('get_resources', world=3)],
               [call('get_resources', resources=['Steel'])], [call('run_script', code=STOCK)], [call('submit')]],
    buildable=[[call('get_buildable')], [call('get_buildable', categories=['oxygen'], buildings=['Tile3', 'größe'], world=2, material_details=True)], [call('get_buildable', world=3)],
               [call('get_buildable', buildings=['Steel Door'], details=True)], [call('get_buildable', include_locked=True)], [call('run_script', code=BUILD)], [call('submit')]],
    orders=[[call('get_orders', actions=['build'], targets=['cot'])], [call('get_orders', priorities=[7, '!'])], [call('get_orders', world=2)], [call('get_orders', world=3)],
            [call('get_map', overlays=['orders'])], [call('run_script', code=ORDERS)], [call('submit')]],
    find=[*([call('find', kind=k, **(dict(query=['Oxygen']) if k == 'element' else {}))] for k in ('element', 'debris', 'building', 'utility', 'plant', 'critter', 'geyser', 'feature', 'duplicant', 'stored')),
          [call('find', kind='building', x=100, y=49, limit=1)], [call('find', kind='building', viewport_only=True)], [call('find', kind='critter', world=2)], [call('find', kind='critter', world=3)],
          [call('find', kind='debris', x=5)], [call('run_script', code=FIND)], [call('submit')]],
    research=[[call('get_research')], [call('set_research', name='größe')], [call('set_research', name='Größe')], [call('get_research')], [call('get_research', scope='open')], [call('get_research', branches=['Magic'])],
              [call('set_research')], [call('run_script', code=PLAN)], [call('submit')]],
    skills=[[call('get_map', overlays=['structures'])], [call('get_skills')], [call('get_skills', ids=[1, 9999])], [call('learn_skill', id=1, skill='größe')], [call('learn_skill', id=1, skill='Farming')],
            [call('learn_skill', id=1, skill='Größe')], [call('get_skills', ids=[1], groups=['Magic'])], [call('run_script', code=TEACH)], [call('submit')]],
    printables=[[call('choose_printable', offer_id=1, choice=1)], [call('get_printables')], [call('get_printables')], [call('choose_printable', offer_id=1, choice=3)], [call('choose_printable', offer_id=1, choice=2, world=0)],
                [call('run_script', code=PRINT)], [call('advance', seconds=30)], [call('get_sandstone')], [call('choose_printable', offer_id=1, choice='reject')], [call('submit')]],
    crowd=[[call('get_printables')], [call('get_printables')], [call('submit')]],
    dig=[[call('dig', x=103, y=206, w=-2, priority='!')], [call('dig', x=-10 ** 20, y=205, w=10 ** 21, h=2)], [call('dig', x=5, y=5, w=0)], [call('dig', x=1, y=1, world=3)], [call('dig', y=1)],
         [call('run_script', code='return [dig(x=100, y=210, h=-1)["marked"] for _ in range(2)]')], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    build=[[call('build', type='Cot', x=108, y=206)], [call('build', type='Cot', x=108, y=206)], [call('build', type='Tile', x=101, y=206, materials=['Granite'], orientation='rotated_90', priority='!')],
           [call('build', type='Cot', x=1, y=1, world=3)], [call('build', type='Größe', x=1, y=1)],
           [call('build', type='Tile', path=[[100, 208], [103, 208], [103, 209]], materials=['Granite'])], [call('run_script', code='return [build(type="Tile", x=x, y=207)["accepted"] for x in (100, 100)]')],
           [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    cancel=[[call('dig', x=103, y=206, w=-2)], [call('build', type='Cot', x=108, y=206)], [call('cancel', ids=[1, 1, 9999])], [call('cancel', ids=[1])], [call('cancel', x=100, y=210, w=4, h=-10 ** 20, actions=['sweep', 'dig'])],
            [call('cancel', x=1, y=1, world=3)], [call('cancel', x=1, y=1, ids=[1])], [call('run_script', code='dig(x=102, y=206)\nreturn [cancel(x=102, y=206, w=-1), cancel(x=102, y=206)]')],
            [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    deconstruct=[[call('deconstruct', x=101, y=206)], [call('deconstruct', x=100, y=210, w=4, h=-10 ** 20, filters=['power_wires', 'buildings'], priority='!')], [call('deconstruct', ids=[9999])], [call('deconstruct', x=1, y=1, world=3)],
                 [call('deconstruct', x=1, y=1, ids=[1])], [call('deconstruct', x=1, y=1, filters=['tiles'])], [call('run_script', code='return [deconstruct(x=108, y=206), deconstruct(x=108, y=206, h=3)]')],
                 [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    set_priority=[[call('set_priority', x=101, y=206, priority=7)], [call('set_priority', x=100, y=210, w=4, h=-10 ** 20, filters=['duties', 'construction'], priority='!')], [call('set_priority', x=101, y=206, priority='!')], [call('set_priority', ids=[9999], priority=8)],
                  [call('set_priority', x=1, y=1, world=3, priority=8)], [call('set_priority', x=1, y=1, ids=[1], priority=8)], [call('set_priority', x=1, y=1)],
                  [call('run_script', code='return [set_priority(x=108, y=206, priority=9), set_priority(x=108, y=206, h=3, priority=9)]')], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    sweep=[[call('sweep', x=101, y=206)], [call('sweep', x=100, y=210, w=4, h=-10 ** 20, priority='!')], [call('sweep', ids=[9999])], [call('sweep', x=1, y=1, world=3)],
           [call('sweep', x=1, y=1, ids=[1])], [call('sweep', x=1, y=1, materials=['Copper Ore'])], [call('run_script', code='return [sweep(x=108, y=206), sweep(x=108, y=206, h=3, priority=9)]')],
           [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    schedules=[[call('get_schedules')], [call('get_map', overlays=['structures'])], [call('set_schedule', action='create', name=' Größe "|" =,€ ', blocks='sss' + 'W' * 21 + ' ' + 'D' * 24, shift_alarms=True)],
               [call('set_schedule', action='assign', schedule_id=6, dupe_ids=[2, 3, 2, 9999])], [call('set_schedule', action='edit', schedule_id=6, blocks='SSS')], [call('set_schedule', action='edit', schedule_id=2, name='x')],
               [call('run_script', code=SHIFTS)], [call('set_schedule', action='delete', schedule_id=6)], [call('set_schedule', action='delete', schedule_id=1)], [call('get_schedules')], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    chores=[[call('get_chore_priorities')], [call('get_map', overlays=['structures'])], [call('set_chore_priority', ids=[2, 1, 1, 9999], priorities={'größe': 0, 'Cooking': 5})], [call('set_chore_priority', ids=[1], priorities={'Magic': 5})],
            [call('set_chore_priority', ids=[1], priorities={'Cooking': 6})], [call('get_chore_priorities', ids=[9999, 1])], [call('run_script', code=CHOOSE)], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    moves=[[call('get_chore_priorities')], [call('move_to', dupe_ids=[1, 9999, 1], x=101, y=206)], [call('move_to', debris_ids=[1], x=100, y=206, priority=7)], [call('move_to', dupe_ids=[1], x=101, y=-5)],
           [call('move_to', dupe_ids=[1], x=1, y=1, world=3)], [call('move_to', dupe_ids=[1], debris_ids=[1], x=1, y=1)], [call('move_to', dupe_ids=[1], x=1, y=1, priority=5)],
           [call('run_script', code=SEND)], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    mop=[[call('mop', x=103, y=206, w=-2, priority='!')], [call('mop', x=-10 ** 20, y=205, w=10 ** 21, h=3)], [call('mop', x=5, y=5, w=0)], [call('mop', x=1, y=1, world=3)], [call('mop', x=1)], [call('mop', ids=[1])],
         [call('run_script', code='return [mop(x=100, y=206)["marked"] for _ in range(2)]')], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    harvest=[[call('harvest', x=101, y=206)], [call('harvest', x=100, y=210, w=4, h=-10 ** 20, enable=False)], [call('harvest', x=101, y=206, w=8, priority='!')], [call('harvest', ids=[9999], enable=False)],
             [call('harvest', x=1, y=1, world=3)], [call('harvest', x=1, y=1, ids=[1])], [call('harvest', x=1, y=1, enable='no')],
             [call('run_script', code='return [harvest(x=108, y=206, enable=False, priority=9), harvest(x=108, y=206, h=3, enable=False)]')], [call('advance', seconds=30)], [call('get_sandstone')], [call('submit')]],
    configure=[[call('get_map', overlays=['structures'])], [call('get_configure', id=1)], [call('configure', id=1, settings=dict(sweep_only=True, name='Größe "|" €'))],
               [call('configure', id=1, settings=dict(capacity_kg=20001))], [call('configure', id=9999, settings=dict(sweep_only=True))],
               [call('configure', id=1, action='empty_storage')], [call('configure', id=1, copy_from=1)], [call('configure', id=1, action='empty_storage', copy_from=1)], [call('submit')]],
    inspect=[[call('get_map', overlays=['structures'])], [call('inspect_cell', cells=[[100, 49]], filters=['environment'])], [call('inspect_id', ids=[1])], [call('inspect_dupe', ids=[1])],
             [call('inspect_cell', cells=[[100 + n % 80, 40 + n // 80] for n in range(2000)])], [call('inspect_cell', cells=[[1, 1]], world=3)], [call('inspect_id', ids=[9999])], [call('submit')]],
    script=[[call('get_map', overlays=['structures'])], [call('write_file', path='scripts/look.py', content=LOOK)], [call('run_script', file='scripts/look.py', args=dict(id=1))],
            [call('get_status', sections=['alerts'])], [call('run_script', code='dig(x=103, y=206)\nadvance(seconds=30)')], [call('advance', seconds=30)],
            [call('run_script', code='import notes.seen as seen\nreturn [seen.FOUND, args]', args=dict(n=2))], [call('inspect_id', ids=[1])], [call('list_files')], [call('submit')]],
    night=[[call('get_events')], [call('advance', seconds=20, interrupts=['dupe_idle'])], [call('get_events')], [call('advance', seconds=30, orders=dict(any=[9999]))], [call('advance', seconds=0)], [call('advance', seconds=5, interrupts=['sleepy'])],
           [call('get_sandstone'), call('advance', seconds=30, interrupts=[]), call('dig', x=103, y=206), call('get_events')], [call('get_events')], [call('get_events', events=['order_completed'], actions=['build'])],
           [call('advance', seconds=1, orders='all')], [call('get_events', actions=['build'])], [call('wait', seconds=5)], [call('submit')]],
    batch=[[call('batch', calls=[dict(tool='dig', args=dict(x=103, y=206)), dict(tool='write_file', args=dict(path='a.txt', content='x')), dict(tool='advance', args=dict(seconds=5))])],
           [call('batch', calls=[dict(tool='dig', args=dict(x=103, y=206)), dict(tool='write_file', args=dict(path='notes/a.txt', content='Größe "|"')), dict(tool='get_map', args=dict(world=3)), dict(tool='build_cot', args=dict(x=1, y=1)),
                                 dict(tool='dig', args=dict(x=103, y=206)), dict(tool='read_file', args=dict(path='notes/a.txt')), dict(tool='get_sandstone', args={})])],
           [call('advance', seconds=30)], [call('list_files')], [call('submit')]],
    wakes=[[call('advance', seconds=100)], [call('advance', seconds=100, interrupts=[])], [call('advance', seconds=10 ** 6, interrupts=['info'])], [call('get_sandstone')], [call('submit')]],
    expires=[[call('advance', seconds=10 ** 6), call('get_sandstone')], [call('get_events')], [call('submit')]],
    death=[[call('advance', seconds=100)], [call('get_sandstone')], [call('advance', seconds=10, interrupts=[])], [call('submit')]],
    stretches=[[call('advance', seconds=1250)], [call('submit')]])


def play_real(folder, moves):
    """Never logs in: a throwaway Codex folder and a model on this computer. Everything else comes from the session's config.json."""
    home = Path(tempfile.mkdtemp())
    program, environment = codex.command(), dict(codex.clean_environment(), CODEX_HOME=str(home))
    run = config.of_session(folder)
    setup, limits, base = contestant.session_of(run)

    def script(n, body):
        return [dict(i, **({'id': f'c{n}{k}', 'call_id': f'c{n}{k}'} if i['type'] == 'function_call' else {})) for k, i in enumerate(moves[min(n, len(moves)) - 1])]
    model = Model(script, 9000 if moves is MOVES['tokens'] else 0)
    out = folder / 'codex'
    out.mkdir()
    raw = subprocess.run([*program, 'debug', 'models'], capture_output=True, encoding='utf-8', env=environment, stdin=subprocess.DEVNULL)
    (out / 'catalog.json').write_text(json.dumps(codex.one_model_catalog(json.loads(raw.stdout), setup)), encoding='utf-8')
    fake = {'model_provider': 'fake', 'model_providers.fake.name': 'fake', 'model_providers.fake.base_url': model.url,
            'model_providers.fake.wire_api': 'responses', 'model_providers.fake.requires_openai_auth': False}
    judged = 'evaluation' in run and __import__('judged')
    done = contestant.play((judged.begin if judged else contestant.prompt)(folder, run), setup, limits, base, program, out, folder, config.PROJECT / run['profile']['server'], (), environment, 'fake', fake,
                           **(judged.options(folder) if judged else {}))
    if judged:
        done['exit'] = judged.finish(folder, run, done)
    else:
        contestant.record(folder, run, done)
    model.close()
    return done, model


class RunTest(unittest.TestCase):
    gates = ['allow-load', 'allow-warm', 'allow-run']

    def setUp(self):
        """A temporary Klei folder with the bridge, a user save and an approval."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.room = Path(t.name).resolve()
        shutil.copytree(BRIDGE, self.room / 'klei/mods/Local/BenchHeadless')
        (self.room / 'klei/mods/mods.json').write_text(json.dumps(MODS))
        (self.room / 'klei/save_files').mkdir()
        (self.room / 'klei/save_files/colony.sav').write_text('mine')
        steam = self.room / 'klei/save_files/steam_autocloud.vdf'
        steam.write_text('steam')
        os.utime(steam, (1, 1))         # Steam rewrites it at launch.
        (self.room / 'pilot').mkdir()
        (self.room / 'pilot/start-approval.txt').write_text('Stand-in for the owner\nAPPROVED\n')

    def attend(self, kind, scenario, *options):
        (self.room / 'pilot/attempt.id').unlink(missing_ok=True)
        env = dict(os.environ, RUN_REHEARSAL=str(self.room), RUN_STANDIN=str(HERE / 'standin.py'), RUN_SCENARIO=scenario)
        p = subprocess.Popen([str(HERE.parent / 'game/Rehearsal.exe'), 'attend', kind, *options], cwd=self.room, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8')
        guard = threading.Timer(110, p.kill)
        guard.start()
        lines, asked = [], []
        for line in p.stdout:
            lines.append(line)
            if line.startswith('Session '):
                self.folder = Path(line[8:].strip())
            if line.startswith('WAITING'):
                asked.append(line.split("'")[1])
                (self.folder / asked[-1]).write_text(self.folder.name)
        p.stdout.close()
        p.wait()
        guard.cancel()
        self.text = ''.join(lines)
        self.assertIn('RESTORED', self.text)
        self.assertEqual(asked, self.gates)
        self.answers = [line.split('|') for line in (self.folder / 'calls.log').read_text(encoding='utf-8-sig').splitlines()] if (self.folder / 'calls.log').exists() else []
        summary = self.folder / 'codex/summary.json'
        return json.loads(summary.read_text()) if summary.exists() else None

    def test_rehearsal(self):
        self.attend('rehearse', 'good')
        log = (self.folder / 'scripted.log').read_text(encoding='utf-8')
        self.assertNotIn('FAIL', log)
        self.assertIn('ok    the cot was built', log)
        self.assertIn('completed=1', self.text)

    def test_trial(self):
        done = self.attend('trial', 'trial')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertTrue(done['submitted'])
        said = [(c['tool'], c['result'][0]) for c in done['toolCalls']]
        self.assertEqual(said, [('get_sandstone', '820'), ('dig', 'Success'), ('wait', '269.9'), ('build_cot', 'Success'), ('build_cot', 'Error'), ('wait', 'Error'),
                                ('wait', '209.9'), ('get_cots', '{"completed":[{"x":108,"y":206}],"pending":[]}'), ('submit', 'Submitted')])
        self.assertEqual(done['webSearches'][0]['query'], 'oxygen not included cot')
        used = done['usage']['cumulative']
        self.assertEqual(used['totalTokens'], used['inputTokens'] + used['outputTokens'])
        first = json.loads((self.folder / 'model.json').read_text())[0]
        names = sorted(t.get('name') or t['type'] for t in first['tools'])
        self.assertIn('web_search', names)
        self.assertEqual([t for t in first['tools'] if t['type'] == 'web_search'][0]['external_web_access'], True)
        for private in json.dumps(str(Path.home()))[1:-1], self.folder.name, 'BenchRunnerLogs', 'scout', '820':
            self.assertNotIn(private, json.dumps(first))
        self.assertIn('ended=submitted', self.text)

    def test_limits_and_early_ends(self):
        for scenario, code in ('tokens', 'token_limit'), ('dialog', 'game_lost'), ('quits', None), ('shell', None):
            with self.subTest(scenario):
                done = self.attend('trial', scenario)
                self.assertEqual((done['stopped'] or {}).get('code'), code, done['stopped'])
                self.assertIn('FINAL', self.text)
                self.assertTrue(list(self.folder.glob('Bench-*.sav')))
                self.assertEqual(done['submitted'], scenario == 'shell')


if __name__ == '__main__':
    unittest.main()
