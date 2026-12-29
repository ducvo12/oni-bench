"""get_skills and learn_skill offline: the real server on game/SkillReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The tree is made up (stub/Skills.cs), and learning works as traced in the installed game. That the skills, words and reasons are those of the Skills screen and
that a click there calls the same method is checked by game/contract.ps1. The real tree needs a live run.
"""
import base64
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_inspect import Things
from test_reader import build

import skills           # noqa: E402  from agent/, which test_run added

FIELDS = ['skill', 'group', 'tier', 'prerequisites', 'benefits', 'morale_cost', 'interested', 'status', 'reason']
HARD, SUPER, DUPER, TINKER, MECH, ART, SUIT = TREE = ['Hard Digging', 'Superhard Digging', 'Super-Duperhard Digging', 'Improved Tinkering', 'Mechatronics Engineering', 'Art Fundamentals', 'Suit Sustainability Training']
POINTS, BEFORE, GONE = 'Not enough Skill Points', 'Previous Skills needed', 'object_unavailable'


class School(Things):
    """Ada (12) has two points and Hard Digging, and is interested in Digging. Ben (17) has no points and nothing learned."""

    def __init__(self, run, *steps):
        super().__init__(run, steps=['person=Ben,12,34', 'skills=on', *steps])
        self.keep(Ada=12, Ben=17, Refinery=3)

    def keep(self, **ids):
        self.server.save(dict(self.server.state(), ids={self.keys[name]: n for name, n in ids.items()}, last=max(ids.values())))

    def answer(self, line):
        if not re.match('get_skills|learn_skill', line):
            return super().answer(line)
        self.asked.append(line)
        file = f'skills.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line)), encoding='utf-8')
        return file

    def get(self, *ids, **given):
        """The duplicants by ID, each with its rows by name"""
        bad, body = self.call('get_skills', dict(given, ids=list(ids)))
        assert not bad and list(body)[0] == 'duplicants', body
        self.body, people = body, {}
        for d in body['duplicants']:
            assert list(d) == ['id', 'name', 'points', 'morale', 'morale_required', 'skills'] and d['skills']['fields'] == FIELDS, d
            rows = [dict(zip(FIELDS, row, strict=True)) for row in d['skills']['rows']]
            people[d['id']] = dict(d, skills={r['skill']: r for r in rows})
            assert len(people[d['id']]['skills']) == len(rows), 'each once'
        return people

    def names(self, *ids, **given):
        return [list(d['skills']) for d in self.get(*ids, **given).values()]

    def one(self, who, **given):
        return self.get(who, **given)[who]

    def learn(self, who, skill):
        bad, body = self.call('learn_skill', dict(id=who, skill=skill))
        assert not bad and list(body) == ['accepted', 'points_remaining'] and body['accepted'] is True, body
        return body['points_remaining']

    def no(self, tool, given):
        bad, body = self.call(tool, given)
        assert bad and set(body) <= {'error', 'message'}, body
        return body['error'], body.get('message')


class SkillsTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps):
        s = School(self.run_reader, *steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- get_skills

    def test_the_whole_tree_by_default(self):
        s = self.open()
        ada = s.one(12)
        self.assertEqual((ada['name'], ada['points'], ada['morale'], ada['morale_required']), ('Ada', 2, 7, 5))
        self.assertEqual([list(r.values()) for r in ada['skills'].values()], [
            [HARD, 'Digging', 0, [], ['+2 Excavation', 'Granite Mining'], 1, True, 'mastered', None],
            [SUPER, 'Digging', 1, [HARD], ['+2 Excavation', 'Obsidian Mining'], 2, True, 'available', None],              # and not what another DLC adds
            [DUPER, 'Digging', 2, [SUPER], ['+2 Excavation'], 3, True, 'locked', BEFORE],
            [TINKER, 'Operating', 0, [], ['+2 Machinery'], 1, False, 'available', None],
            [MECH, 'Operating', 2, [TINKER, SUPER], ['Conveyor Loader', 'Auto-Sweeper', 'Repairs', 'Remote Worker Dock'], 3, False, 'locked', BEFORE],
            [ART, 'Decorating', 0, [], ['Blank Canvas'], 1, False, 'available', None],
            [SUIT, 'Suit Wearing', 1, [], ['Suit Durability'], 2, False, 'available', None]])
        self.assertNotIn('errors', s.body)
        self.assertEqual(s.did(), [], 'reading teaches nothing')

    def test_what_the_screen_does_not_show(self):
        s = self.open()
        self.assertEqual(s.names(12, 17), [TREE, TREE])
        for hidden in 'Space Digging', 'Bionic Digging', 'Mining2', 'Technicals', 'Elsewhere':
            self.assertNotIn(hidden, json.dumps(s.body))
            self.assertEqual(s.no('get_skills', dict(ids=[12], skills=[hidden]))[0], 'invalid_skill')
            self.assertEqual(s.no('learn_skill', dict(id=12, skill=hidden))[0], 'invalid_skill')
        self.assertEqual(s.did(), [])

    def test_missing_and_empty_ids(self):
        s = self.open()
        for given, code in (({}, 'empty_targets'), (dict(ids=[]), 'empty_targets'), (dict(groups=['Digging']), 'empty_targets'), (dict(ids=None), 'invalid_id'), (dict(ids=12), 'invalid_id'),
                            (dict(ids=['12']), 'invalid_id'), (dict(ids=[12, True]), 'invalid_id'), (dict(ids=['Ada']), 'invalid_id'), (dict(ids=[12], include_tree=True), 'invalid_parameter'),
                            (dict(ids=[12], include_locked=True), 'invalid_parameter'), ([12], 'invalid_parameter'), (dict(ids=[12], skills=[]), 'invalid_parameter'), (dict(ids=[12], groups='Digging'), 'invalid_parameter'),
                            (dict(ids=[12], skills=[1]), 'invalid_parameter'), (dict(ids=[12], groups=None), 'invalid_parameter'), (dict(ids=[12], scope='granted'), 'invalid_scope'), (dict(ids=[12], scope=None), 'invalid_scope'),
                            (dict(ids=[12], scope=['all']), 'invalid_scope')):
            with self.subTest(given):
                self.assertEqual(s.no('get_skills', given)[0], code)
        self.assertEqual(s.asked, [], 'the game is not asked')

    def test_each_duplicant_has_its_own_values(self):
        s = self.open('likes=Ben,Art', 'unspent=Ben,1', 'trait=Ben,Yokel,Dig')
        both = s.get(17, 12, 17, groups=['Digging', 'Decorating'])
        self.assertEqual(list(both), [17, 12], 'in the order of the request, each once')
        ben, ada = both.values()
        self.assertEqual((ben['name'], ben['points'], ben['morale'], ben['morale_required']), ('Ben', 1, 7, 0))
        self.assertEqual({n: (r['interested'], r['status']) for n, r in ben['skills'].items()}, {HARD: (False, 'locked'), SUPER: (False, 'locked'), DUPER: (False, 'locked'), ART: (True, 'available')})
        self.assertEqual({n: (r['interested'], r['status']) for n, r in ada['skills'].items()}, {HARD: (True, 'mastered'), SUPER: (True, 'available'), DUPER: (True, 'locked'), ART: (False, 'available')})
        self.assertEqual({n: r['reason'] for n, r in ben['skills'].items()}, {**{n: 'This Duplicant possesses the Yokel Trait and cannot learn this Skill' for n in (HARD, SUPER, DUPER)}, ART: None})

    def test_no_points(self):
        """The tree stays visible, and the game names a missing prerequisite before missing points."""
        s = self.open()
        ben = s.one(17)
        self.assertEqual(ben['points'], 0)
        self.assertEqual({n: (r['status'], r['reason']) for n, r in ben['skills'].items()}, {
            HARD: ('locked', POINTS), SUPER: ('locked', BEFORE), DUPER: ('locked', BEFORE), TINKER: ('locked', POINTS), MECH: ('locked', BEFORE), ART: ('locked', POINTS), SUIT: ('locked', POINTS)})

    def test_selectors_add_up(self):
        s = self.open()
        for given, want in ((dict(groups=['Digging']), [HARD, SUPER, DUPER]), (dict(skills=[ART, HARD]), [HARD, ART]), (dict(skills=[SUPER, ' mechatronicsENGINEERING ', SUPER], groups=['digging', 'Suit Wearing']), [HARD, SUPER, DUPER, MECH, SUIT])):
            with self.subTest(given):
                self.assertEqual(s.names(12, 17, **given), [want, want])
        for given, code, word in ((dict(skills=[HARD, 'Digging']), 'invalid_skill', 'Digging'), (dict(groups=['Digging', 'Magic']), 'invalid_group', 'Magic'), (dict(groups=[HARD]), 'invalid_group', HARD), (dict(skills=['']), 'invalid_skill', "''"),
                                  (dict(scope='mastered', groups=['Magic']), 'invalid_group', 'Magic')):
            with self.subTest(given):
                error, message = s.no('get_skills', dict(given, ids=[12]))
                self.assertEqual(error, code)
                self.assertIn(word, message)

    def test_scopes_and_granted_skills(self):
        s = self.open(f'granted=Ada,{SUPER}', f'mastered=Ben,{ART}')
        want = dict(all=[TREE, TREE], mastered=[[HARD, SUPER], [ART]], available=[[DUPER, TINKER, ART, SUIT], []], locked=[[MECH], [n for n in TREE if n != ART]])
        for scope, names in want.items():
            with self.subTest(scope):
                self.assertEqual(s.names(12, 17, scope=scope), names)
        given = s.one(12, scope='mastered')['skills']
        self.assertEqual({n: (r['status'], r['morale_cost'], r['reason']) for n, r in given.items()}, {HARD: ('mastered', 1, None), SUPER: ('granted', 0, None)})
        self.assertEqual(s.names(12, 17, scope='available', groups=['Digging'], skills=[ART]), [[DUPER, ART], []])
        ben = s.one(17, scope='available')
        self.assertEqual((ben['name'], ben['points'], ben['morale'], ben['morale_required'], ben['skills']), ('Ben', 0, 7, 0, {}), 'the duplicant stays')

    def test_who_has_no_skills(self):
        """The others are still returned."""
        s = self.open('person=Cleo,14,34', 'person=Dot,16,34', 'skills=on', 'bionic=Dot', 'dead=Cleo')
        s.keep(Ada=12, Ben=17, Cleo=18, Dot=19, Refinery=3)
        self.assertEqual(list(s.get(3, 12, 18, 19, 9999, 0, -1)), [12])
        self.assertEqual(s.body['errors'], dict(fields=['id', 'error'], rows=[[3, 'not_duplicant'], [18, GONE], [19, 'bionic_not_supported'], [9999, GONE], [0, GONE], [-1, GONE]]))
        asked = len(s.asked)
        self.assertEqual(s.get(9999, groups=['Magic']), {})
        self.assertEqual((s.body, len(s.asked)), (dict(duplicants=[], errors=dict(fields=['id', 'error'], rows=[[9999, GONE]])), asked), 'an ID that was never given does not reach the game')
        for who, code in (3, 'not_duplicant'), (18, GONE), (19, 'bionic_not_supported'), (9999, GONE), (0, GONE):
            with self.subTest(who):
                self.assertEqual(s.no('learn_skill', dict(id=who, skill=ART)), (code, None))
        self.assertEqual(s.did(), [])

    def test_a_duplicant_out_of_sight(self):
        s = self.open()
        s.then('move=Ada,36,34')
        self.assertEqual(s.get(12), {})
        self.assertEqual(s.body['errors']['rows'], [[12, GONE]])
        self.assertEqual(s.no('learn_skill', dict(id=12, skill=SUPER)), (GONE, None))
        s.then('move=Ada,12,34')
        self.assertEqual(s.one(12)['name'], 'Ada')

    # ---- learn_skill

    def test_a_skipped_prerequisite(self):
        s = self.open()
        before = s.get(12, 17)
        self.assertEqual(s.no('learn_skill', dict(id=12, skill=DUPER)), ('missing_prerequisite', BEFORE))
        self.assertEqual(s.no('learn_skill', dict(id=12, skill=MECH)), ('missing_prerequisite', BEFORE))
        self.assertEqual((s.get(12, 17), s.did()), (before, []), 'nothing is bought on the way')

    def test_two_steps(self):
        s = self.open()
        self.assertEqual((s.learn(12, SUPER), s.learn(12, DUPER)), (1, 0))
        ada, ben = s.get(12, 17).values()
        self.assertEqual({n: r['status'] for n, r in ada['skills'].items()}, {**dict.fromkeys(TREE[:3], 'mastered'), **dict.fromkeys(TREE[3:], 'locked')})
        self.assertEqual((ada['points'], ada['morale'], ada['morale_required']), (0, 7, 10), 'more than the duplicant has, as the game permits')
        self.assertEqual((ben['points'], {r['status'] for r in ben['skills'].values()}), (0, {'locked'}))
        self.assertEqual(s.did(), ['MasterSkill Mining2', 'MasterSkill Mining3'])

    def test_a_failed_second_purchase(self):
        s = self.open('unspent=Ada,1')
        self.assertEqual(s.learn(12, ' superhardDIGGING'), 0)
        self.assertEqual(s.no('learn_skill', dict(id=12, skill=DUPER)), ('insufficient_points', POINTS))
        ada = s.one(12)
        self.assertEqual((ada['points'], ada['skills'][SUPER]['status'], ada['skills'][DUPER]['status'], ada['skills'][DUPER]['reason']), (0, 'mastered', 'locked', POINTS))
        self.assertEqual(s.did(), ['MasterSkill Mining2'])

    def test_refusals(self):
        s = self.open(f'granted=Ada,{TINKER}', 'trait=Ada,Yokel,Art')
        for skill, code, message in ((HARD, 'already_learned', None), (TINKER, 'already_learned', None), (ART, 'prevented_by_trait', 'This Duplicant possesses the Yokel Trait and cannot learn this Skill')):
            with self.subTest(skill):
                self.assertEqual(s.no('learn_skill', dict(id=12, skill=skill)), (code, message))
        self.assertEqual(s.no('learn_skill', dict(id=17, skill=HARD)), ('insufficient_points', POINTS))
        asked = len(s.asked)
        for given in ({}, [12], dict(id=12), dict(skill=SUPER), dict(id=[12], skill=SUPER), dict(id='12', skill=SUPER), dict(id=True, skill=SUPER), dict(id=12, skill=[SUPER]), dict(id=12, skill=None), dict(id=12, skill=SUPER, queue=[DUPER]),
                      dict(ids=[12], skill=SUPER)):
            with self.subTest(given):
                self.assertEqual(s.no('learn_skill', given)[0], 'invalid_parameter')
        for name in ' ', 'x' * 201:
            self.assertEqual(s.no('learn_skill', dict(id=12, skill=name))[0], 'invalid_skill')
        self.assertEqual(len(s.asked), asked, 'the game is not asked')
        for name in 'Digging', 'Superhard', 'Größe €', '\ud800', 'a|b', '=':
            with self.subTest(name):
                self.assertEqual(s.no('learn_skill', dict(id=12, skill=name))[0], 'invalid_skill')
        self.assertEqual(s.did(), [])

    def test_morale_never_stops_it(self):
        s = self.open('expects=Ada,40')
        self.assertEqual(s.one(12)['skills'][SUPER]['status'], 'available')
        self.assertEqual(s.learn(12, SUPER), 1)
        self.assertEqual(s.one(12)['morale_required'], 42)

    def test_calls_fit_the_controller(self):
        """Names that the agent invents are only passed on as letters and digits, and never longer than the controller takes."""
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        thing = re.search('const string Thing="(.*?)";', source)[1]
        reads, learns = (re.compile(r'\A' + name + r'\|' + thing + end) for name, end in (('get_skills', f'(,{thing})*' + r'\Z'), ('learn_skill', r'\|[A-Za-z0-9_-]{1,2000}\Z')))
        self.assertIn(r'\Aget_skills\|"+Thing+"(,"+Thing+@")*\z', source)
        self.assertIn(r'\Alearn_skill\|"+Thing+@"\|[A-Za-z0-9_-]{1,2000}\z', source)
        known = {'o5': 5, 'o-7g3': 7}
        self.assertRegex(skills.call('get_skills', skills.settle('get_skills', dict(ids=[7, 5, 9])), known), reads)
        for name in HARD, '€' * skills.LONGEST, '😀' * skills.LONGEST, 'a|b\r\n':
            line = skills.call('learn_skill', skills.settle('learn_skill', dict(id=7, skill=name)), known)
            self.assertRegex(line, learns)
            text = line.split('|')[2]
            self.assertEqual(base64.urlsafe_b64decode(text + '=' * (-len(text) % 4)).decode(), name)

    def test_an_error_in_the_game(self):
        """Nothing about the reason reaches the agent, and for a purchase it says that the outcome is unknown."""
        s = self.open()

        def broken(line):
            raise OSError('skills unavailable NullReferenceException')
        s.server.mail.ask = broken
        self.assertEqual(s.no('get_skills', dict(ids=[12])), ('The skills are unavailable.', None))
        self.assertEqual(s.no('learn_skill', dict(id=12, skill=SUPER)), ('The skills are unavailable. It is unknown whether something was changed.', None))

    # ---- with the other tools

    def test_the_same_as_inspect_dupe(self):
        s = self.open()
        for steps in [], [SUPER]:
            for skill in steps:
                s.learn(12, skill)
            ada = s.one(12, scope='mastered')
            shown, = s.dupe(12)['duplicants']
            self.assertEqual((shown['skill_points'], shown['skills'], shown['morale'], shown['required_morale']), (ada['points'], list(ada['skills']), ada['morale'], ada['morale_required']))
            self.assertEqual(shown['interests'], ['Digging'])

    def test_no_new_ids_and_no_saved_state(self):
        s = self.open()
        saved = (s.folder / 'map.state').read_bytes()
        s.get(12, 17)
        s.learn(12, SUPER)
        self.assertEqual((s.folder / 'map.state').read_bytes(), saved)

    def test_in_a_script(self):
        s = self.open()
        result = s.raw('run_script', dict(code='''
took = []
for name in ('Superhard Digging', 'Art Fundamentals', 'Super-Duperhard Digging'):
    try:
        took.append(learn_skill(id=12, skill=name)['points_remaining'])
    except ToolError as error:
        took.append(error.error)
people = get_skills(ids=[12, 17], scope='mastered')['duplicants']
return [took, {str(p['id']): [r[0] for r in p['skills']['rows']] for p in people}]
'''))
        self.assertFalse(result['isError'], result)
        took, learned = json.loads(result['content'][0]['text'])
        self.assertEqual(took[:2], [1, 0])
        self.assertIn('insufficient_points', json.dumps(took[2]))
        self.assertEqual(learned, {'12': [HARD, SUPER, ART], '17': []}, 'the earlier ones stay')
        # What a script had done before it failed is told, and a refused purchase did nothing
        s = self.open()
        result = s.raw('run_script', dict(code=f"learn_skill(id=12, skill='{SUPER}')\nget_skills(ids=[12])\nlearn_skill(id=12, skill='{SUPER}')"))
        self.assertTrue(result['isError'])
        self.assertEqual(json.loads(result['content'][0]['text'])['completed'], dict(learn_skill=1))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_skills_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'skills', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_map', 'get_skills', 'get_skills', 'learn_skill', 'learn_skill', 'learn_skill', 'get_skills', 'run_script', 'submit'])
        empty, first, wrong, taken, poor, magic, script = (json.loads(c['result'][0]) for c in done['toolCalls'][1:-1])
        self.assertEqual(empty, dict(error='empty_targets'))
        self.assertEqual(first, dict(duplicants=[dict(id=1, name='Größe "|" €', points=1, morale=4, morale_required=0, skills=dict(fields=FIELDS, rows=[
            ['Farming', 'Food', 0, [], ['+2 "|" €'], 1, False, 'available', None], ['Größe', 'Food', 1, ['Farming'], ['+2 "|" €'], 2, False, 'locked', 'No points']]))],
            errors=dict(fields=['id', 'error'], rows=[[9999, GONE]])))
        self.assertEqual((wrong['error'], taken), ('invalid_skill', dict(accepted=True, points_remaining=0)))           # the stand-in game takes names literally
        self.assertEqual(poor, dict(error='insufficient_points', message='No points'))
        self.assertEqual(magic['error'], 'invalid_group')
        self.assertEqual((script[0][0], [r[0] for r in script[1]]), (0, ['Farming']))
        self.assertIn('insufficient_points', json.dumps(script[0][1]))
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
