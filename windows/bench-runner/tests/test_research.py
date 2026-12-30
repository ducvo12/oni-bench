"""get_research and set_research offline: the real server on game/ResearchReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not
touched.

The tree is made up (stub/Research.cs) and the queue works as traced in the installed game. That the names and points are those of the research screen and
that a click there calls the same method is checked by game/contract.ps1. The real tree needs a live run.
"""
import base64
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from mapworld import World
from test_map import Session
from test_reader import build

import research         # noqa: E402  from agent/, which test_run added

FIELDS = ['name', 'category', 'tier', 'state', 'requires', 'unlocks', 'novice_required', 'novice_completed', 'advanced_required', 'advanced_completed',
          'applied_required', 'applied_completed']
TREE = ['Basic Farming', 'Ranching', 'Meal Preparation', 'Power Regulation', 'Advanced Research', 'Employment', 'Celestial Detection']    # branches from the top, then by tier and from the top
NEEDS = ['Advanced Research', 'Basic Farming', 'Meal Preparation', 'Employment']            # what Employment queues, by tier


class Lab(Session):
    """The made-up colony for the other tools, and the program of the stand-ins for research, status and menu. It starts anew for each call and repeats the
    earlier steps, also what set_research did."""

    def __init__(self, run, *steps, tree='spaced'):
        self.run, self.steps = run, ['menu=on', f'research={tree}', *steps]
        super().__init__(World())

    def then(self, *steps):
        self.steps += steps

    def step(self, what):
        self.steps.append(what)
        code, lines = self.run('seen', *self.steps)
        assert code == 0, lines
        return json.loads(lines[-1])

    def answer(self, line):
        name, *rest = line.split('|')
        self.asked.append(line)
        ask = dict(get_research=name, set_research=line, get_buildable=line[4:], get_status=':'.join(rest)).get(name)
        if ask is None:
            self.asked.pop()
            return super().answer(line)
        seen = self.step(ask)
        file = f'{dict(get_buildable="buildable", get_status="colony").get(name, "research")}.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def call(self, tool, given):
        result = self.raw(tool, given)
        return result['isError'], json.loads(result['content'][0]['text'])

    def get(self, **given):
        """The rows by name"""
        bad, body = self.call('get_research', given)
        assert not bad and list(body)[:3] == ['current', 'queue', 'missing_research_building'], body
        self.body = body
        table = body.get('technologies', dict(fields=FIELDS, rows=[]))
        assert 'technologies' not in body or table['rows'], 'an empty table is left out'
        assert table['fields'][:12] == FIELDS
        rows = [dict(zip(table['fields'], row, strict=True)) for row in table['rows']]
        assert len({r['name'] for r in rows}) == len(rows), 'each once'
        return {r['name']: r for r in rows}

    def set(self, name):
        bad, body = self.call('set_research', dict(name=name))
        assert not bad and list(body) == ['accepted'], body
        return body['accepted']

    def no(self, tool, given):
        bad, body = self.call(tool, given)
        assert bad and list(body) == ['error'], body
        return body['error']

    def did(self):
        return self.step('did')


def pairs(row):
    """The points of a row, without the types that it does not need"""
    kinds = [k.removesuffix('_required') for k in row if k.endswith('_required')]
    return {k: (row[f'{k}_required'], row[f'{k}_completed']) for k in kinds if (row[f'{k}_required'], row[f'{k}_completed']) != (None, None)}


class ResearchTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps, **more):
        s = Lab(self.run_reader, *steps, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- get_research

    def test_nothing_chosen(self):
        s = self.open()
        self.assertEqual(s.get(), {})
        self.assertEqual(s.body, dict(current=None, queue=[], missing_research_building=None))
        self.assertEqual((s.get(scope='current'), s.get(scope='completed')), ({}, {}))
        self.assertEqual(list(s.get(scope='all')), TREE)
        self.assertEqual((s.body['current'], s.body['queue']), (None, []))
        self.assertEqual(s.did(), [], 'reading selects nothing')

    def test_the_whole_table(self):
        s = self.open('learned=Basic Farming', 'points=Meal Preparation,basic,12.5', 'points=Employment,basic,7', 'points=Employment,advanced,39', 'points=Celestial Detection,orbital,2.25')
        rows = s.get(scope='all')
        self.assertEqual({n: (r['category'], r['tier'], r['state'], r['requires'], r['unlocks']) for n, r in rows.items()}, {
            'Basic Farming': ('Food', 1, 'completed', [], ['Electrolyzer']),
            'Ranching': ('Food', 2, 'open', ['Basic Farming'], ['Critter Feeder']),                       # and not what another DLC adds
            'Meal Preparation': ('Food', 2, 'open', ['Basic Farming'], ['Electric Grill', 'Refrigerator']),
            'Power Regulation': ('Power', 1, 'open', [], ['Transformer']),
            'Advanced Research': ('Colony Development', 1, 'open', [], ['Window Tile', 'Beach Chair']),
            'Employment': ('Colony Development', 3, 'locked', ['Advanced Research', 'Meal Preparation'], ['Printing Pod Upgrade']),
            'Celestial Detection': ('Colony Development', 4, 'locked', ['Employment'], ['Rocket Platform'])})
        self.assertEqual({n: pairs(r) for n, r in rows.items()}, {
            'Basic Farming': dict(novice=(20, 20)), 'Ranching': dict(novice=(30, 0)), 'Meal Preparation': dict(novice=(35, 12.5)), 'Power Regulation': dict(novice=(15, 0)),
            'Advanced Research': dict(novice=(20, 0)), 'Employment': dict(novice=(50, 7), advanced=(40, 39)),
            'Celestial Detection': dict(novice=(70, 0), advanced=(50, 0), applied=(30, 0), data_analysis=(12.5, 2.25))})
        self.assertNotIn('interstellar_required', rows['Employment'])
        self.assertEqual(s.body['technologies']['fields'], [*FIELDS, 'data_analysis_required', 'data_analysis_completed'])
        self.assertEqual((s.get(technologies=['Employment']) and s.body['technologies']['fields'][12:]), ['data_analysis_required', 'data_analysis_completed'], 'the same columns whatever is chosen')

    def test_types_of_the_base_game(self):
        """Its fourth type of research has a column of its own too, in every answer of that colony."""
        s = self.open(tree='base')
        far, = s.get(technologies=['Celestial Detection']).values()
        self.assertEqual(pairs(far), dict(novice=(70, 0), advanced=(50, 0), interstellar=(200, 0)))
        self.assertEqual(s.body['technologies']['fields'], [*FIELDS, 'interstellar_required', 'interstellar_completed'])
        s.get(technologies=['Ranching'])
        self.assertEqual(s.body['technologies']['fields'], [*FIELDS, 'interstellar_required', 'interstellar_completed'])

    def test_scopes(self):
        s = self.open('learned=Basic Farming')
        self.assertEqual(list(s.get(scope='open')), ['Ranching', 'Meal Preparation', 'Power Regulation', 'Advanced Research'])
        self.assertEqual(list(s.get(scope='locked')), ['Employment', 'Celestial Detection'])
        self.assertEqual(list(s.get(scope='completed')), ['Basic Farming'])
        self.assertTrue(s.set('Employment'))
        self.assertEqual({n: r['state'] for n, r in s.get().items()}, {'Advanced Research': 'open', 'Meal Preparation': 'open', 'Employment': 'locked'}, 'queued and still open or locked')
        self.assertEqual(list(s.get(scope='open')), ['Ranching', 'Meal Preparation', 'Power Regulation', 'Advanced Research'])

    def test_selectors_add_up(self):
        s = self.open()
        s.set('Meal Preparation')
        for given, want in (
                (dict(branches=['food']), ['Basic Farming', 'Ranching', 'Meal Preparation']), (dict(technologies=['  EMPLOYMENT', 'ranching']), ['Ranching', 'Employment']),
                (dict(unlocks=['RocketPlatform', 'Electrolyzer']), ['Basic Farming', 'Celestial Detection']),
                (dict(branches=['Power', 'Food'], technologies=['Ranching', 'Employment', 'Employment'], unlocks=['Electric Grill', 'Refrigerator', 'Beach Chair']),
                 ['Basic Farming', 'Ranching', 'Meal Preparation', 'Power Regulation', 'Advanced Research', 'Employment'])):
            with self.subTest(given):
                self.assertEqual(list(s.get(**given)), want)
                self.assertEqual((s.body['current'], s.body['queue'], s.body['missing_research_building']), ('Basic Farming', ['Basic Farming', 'Meal Preparation'], 'Research Station'))

    def test_a_scope_restricts_every_selector(self):
        s = self.open('learned=Basic Farming')
        s.set('Employment')
        some = dict(branches=['Food'], technologies=['Employment'], unlocks=['Beach Chair'])
        for scope, want in dict(all=['Basic Farming', 'Ranching', 'Meal Preparation', 'Advanced Research', 'Employment'], open=['Ranching', 'Meal Preparation', 'Advanced Research'], locked=['Employment'],
                                completed=['Basic Farming'], current=['Advanced Research', 'Meal Preparation', 'Employment']).items():
            self.assertEqual(list(s.get(scope=scope, **some)), want, scope)
        self.assertEqual(s.get(scope='completed', technologies=['Ranching']), {}, 'there, but not in this scope')
        self.assertEqual(len(s.body['queue']), 3)

    def test_missing_building(self):
        s = self.open()
        s.set('Employment')
        s.get()
        self.assertEqual(s.body['missing_research_building'], 'Research Station')
        s.then('station=basic')
        s.get()
        self.assertIsNone(s.body['missing_research_building'], 'the current one needs no more than that')
        s.then('finish=now', 'finish=now', 'finish=now')
        s.get()
        self.assertEqual((s.body['current'], s.body['missing_research_building']), ('Employment', 'Super Computer'))

    def test_invalid_reading(self):
        s = self.open()
        before = (s.folder / 'map.state').exists()
        for given in ([1], dict(scope='queued'), dict(scope=None), dict(scope=['all']), dict(names=['Ranching']), dict(branches=[]), dict(branches='Food'), dict(technologies=[1]), dict(unlocks=None), dict(world=1)):
            with self.subTest(given):
                s.no('get_research', given)
        self.assertEqual(s.asked, [], 'the game is not asked')
        for given, word in ((dict(branches=['Food', 'Magic']), 'Magic'), (dict(technologies=['Ranch']), 'Ranch'), (dict(unlocks=['Elsewhere']), 'Elsewhere'), (dict(technologies=['']), "''"),
                            (dict(technologies=['Food']), 'Food'), (dict(scope='completed', branches=['Food'], unlocks=['Ranching']), 'Ranching')):
            with self.subTest(given):
                self.assertIn(word, s.no('get_research', given))
        self.assertEqual((s.folder / 'map.state').exists(), before)

    # ---- set_research

    def test_a_locked_target_with_prerequisites(self):
        s = self.open()
        self.assertTrue(s.set('Employment'))
        rows = s.get()
        self.assertEqual((list(rows), s.body['current'], s.body['queue']), (NEEDS, 'Advanced Research', NEEDS))
        self.assertEqual([r['state'] for r in rows.values()], ['open', 'open', 'locked', 'locked'])
        s.then('finish=now')
        self.assertEqual((list(s.get()), s.body['current']), (NEEDS[1:], 'Basic Farming'))
        self.assertEqual(s.did(), ['SetActiveResearch Jobs True'], 'the game did the rest')

    def test_the_same_target_again(self):
        s = self.open()
        s.set('Employment')
        s.then('points=Advanced Research,basic,19')
        first = s.get(), s.body
        self.assertTrue(s.set('Employment'))
        self.assertEqual((s.get(), s.body), first)
        self.assertTrue(s.set('  advancedRESEARCH '), 'the active one alone')
        rows = s.get()
        self.assertEqual((s.body['queue'], pairs(rows['Advanced Research'])), (['Advanced Research'], dict(novice=(20, 19))))

    def test_another_target_replaces_the_queue_and_keeps_points(self):
        s = self.open()
        s.set('Meal Preparation')
        s.then('points=Basic Farming,basic,11')
        self.assertTrue(s.set('Power Regulation'))
        self.assertEqual(list(s.get()), ['Power Regulation'])
        self.assertEqual(pairs(s.get(technologies=['Basic Farming'])['Basic Farming']), dict(novice=(20, 11)))

    def test_completed_is_rejected(self):
        s = self.open('learned=Basic Farming')
        self.assertIs(s.set('Basic Farming'), False)
        s.get()
        self.assertEqual(s.body, dict(current=None, queue=[], missing_research_building=None))
        s.set('Employment')
        before = s.get(), s.body
        s.did()
        self.assertIs(s.set('basic farming'), False)
        self.assertEqual((s.get(), s.body), before)
        self.assertEqual(s.did(), [], 'the game was not asked to select anything')

    def test_marks_on_the_screen(self):
        """As with a click, the screen drops its marks first. Before it was opened it has none, and cannot do that."""
        for screen, more in ('made', []), ('opened', ['CancelResearch 0']):
            s = self.open(f'tree={screen}')
            self.assertTrue(s.set('Ranching'))
            self.assertEqual(s.did(), [*more, 'SetActiveResearch Ranch True'])
            s.then('learned=Basic Farming')
            self.assertIs(s.set('Basic Farming'), False)
            self.assertEqual(s.did(), [])

    def test_invalid_selection(self):
        s = self.open()
        s.set('Ranching')
        s.did()
        asked = len(s.asked)
        for given in ({}, [1], dict(name=None), dict(name=1), dict(name=['Ranching']), dict(name=' '), dict(name='Ranching', append=True), dict(technology='Ranching'), dict(name='x' * 201)):
            with self.subTest(given):
                s.no('set_research', given)
        self.assertEqual(len(s.asked), asked, 'the game is not asked')
        for name in 'Ranch', 'Food', 'Electrolyzer', 'Jobs', 'Ranching|x', 'Größe €', '\ud800', '=':
            with self.subTest(name):
                self.assertIn('is not a technology', s.no('set_research', dict(name=name)))
        s.get()
        self.assertEqual((s.body['queue'], s.did()), (['Basic Farming', 'Ranching'], []))

    def test_calls_fit_the_controller(self):
        """Names that the agent invents are only passed on as letters and digits, and never longer than the controller takes."""
        for name in 'Employment', '€' * research.LONGEST, '😀' * research.LONGEST, 'a|b\r\n':
            line = research.call('set_research', research.settle('set_research', dict(name=name)))
            self.assertRegex(line, r'\Aset_research\|[A-Za-z0-9_-]{1,2000}\Z')
            self.assertEqual(base64.urlsafe_b64decode(line[13:] + '=' * (-len(line[13:]) % 4)).decode(), name)

    def test_an_error_in_the_game(self):
        """Nothing about the reason reaches the agent, and for a selection it says that the outcome is unknown."""
        s = self.open()

        def broken(line):
            raise OSError('research unavailable NullReferenceException')
        s.server.mail.ask = broken
        self.assertEqual(s.no('get_research', {}), 'The research is unavailable.')
        self.assertEqual(s.no('set_research', dict(name='Ranching')), 'The research is unavailable. It is unknown whether something was changed.')
        with self.assertRaises(ValueError):
            research.points(dict(points=dict(magic=[1, 0])), research.TYPES)

    # ---- with the other tools

    def test_the_same_as_status_and_menu(self):
        s = self.open('station=basic')
        self.assertIsNone(s.call('get_status', dict(sections=['research']))[1]['research'])
        s.set('Meal Preparation')
        s.then('points=Basic Farming,basic,5')
        rows = s.get()
        self.assertEqual(s.call('get_status', dict(sections=['research']))[1]['research'], dict(current=s.body['current'], progress_pct=25))
        self.assertEqual(pairs(rows['Basic Farming']), dict(novice=(20, 5)))

        def menu():
            return {t for _, t in s.call('get_buildable', {})[1]['buildings']['rows']}
        there = menu()
        for name, steps in ('Basic Farming', ['finish=now']), ('Power Regulation', ['learned=Power Regulation']), ('Advanced Research', ['learned=Advanced Research']):
            new, *_ = s.get(technologies=[name])[name]['unlocks']
            self.assertNotIn(new, there)
            s.then(*steps)
            now = menu()
            self.assertEqual(now - there, {new}, name)
            self.assertEqual(s.get(unlocks=[*(now - there)])[name]['state'], 'completed', 'the type in the menu is a name here')
            there = now

    def test_no_ids_and_no_saved_state(self):
        s = self.open()
        s()
        saved = s.saved()
        s.set('Employment')
        s.get(scope='all')
        self.assertEqual(s.saved(), saved)

    def test_in_a_script(self):
        s = self.open('learned=Basic Farming')
        result = s.raw('run_script', dict(code='''
rows = get_research(scope='open', branches=['Food'])['technologies']['rows']
names = [r[0] for r in rows]
took = [set_research(name=n)['accepted'] for n in ('Employment', 'Basic Farming')]
try:
    set_research(name='Alchemy')
except ToolError as error:
    return [names, took, get_research()['queue'], error.error]
'''))
        self.assertFalse(result['isError'], result)
        names, took, queue, error = json.loads(result['content'][0]['text'])
        self.assertEqual((names, took, queue), (['Ranching', 'Meal Preparation'], [True, False], ['Advanced Research', 'Meal Preparation', 'Employment']))
        self.assertIn('Alchemy', json.dumps(error))
        # What a script had done before it failed is told, and a refused selection did nothing
        result = s.raw('run_script', dict(code="set_research(name='Ranching')\nset_research(name='Basic Farming')\nget_research()\n1 / 0"))
        self.assertTrue(result['isError'])
        self.assertEqual(json.loads(result['content'][0]['text'])['completed'], dict(set_research=1))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_research_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'research', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_research', 'set_research', 'set_research', 'get_research', 'get_research', 'get_research', 'set_research', 'run_script', 'submit'])
        idle, wrong, taken, queue, free, magic, empty, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:-1])
        self.assertEqual(idle, dict(current=None, queue=[], missing_research_building=None))
        self.assertIn('größe', wrong['error'])                      # the stand-in game takes names literally
        self.assertEqual(taken, dict(accepted=True))
        self.assertEqual((queue['current'], queue['queue'], queue['missing_research_building']), ('Farming', ['Farming', 'Größe'], 'Research Station'))
        self.assertEqual(queue['technologies'], dict(fields=FIELDS, rows=[
            ['Farming', 'Food', 1, 'open', [], ['Mealwood "|" €'], 20, 4.5, *[None] * 4], ['Größe', 'Food', 2, 'locked', ['Farming'], ['Mealwood "|" €'], 20, 4.5, *[None] * 4]]))
        self.assertEqual([r[0] for r in free['technologies']['rows']], ['Farming'])
        self.assertIn('Magic', magic['error'])
        self.assertIn('name', empty['error'])
        self.assertEqual(script[:2], [['Farming', 'Größe'], ['Farming']])
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
