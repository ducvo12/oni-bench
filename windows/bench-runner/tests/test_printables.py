"""get_printables and choose_printable offline: the real server on game/PrintableReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is
not touched.

The stand-in screen (stub/Printables.cs) works as traced in the installed game: it rolls when it first opens, makes the cards at the end of that frame, keeps
them while it is closed, and pauses once more while it is open. That the installed game does so is checked by game/contract.ps1. Whether a frame ends at all
without graphics needs a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_inspect import Things
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import printables       # noqa: E402

COPPER = dict(id=2, type='care_package', item='Copper Ore', quantity=1000, unit='kg')


def dupe(number, name, **more):
    return dict(dict(id=number, type='dupe', name=name, interests=['Digging', 'Art'], attributes=dict(Athletics=-2.5, Creativity=0, Excavation=7), traits=['Mole Hands', 'Flatulent'],
                     stress_reaction='Ugly Crier', overjoyed_response='Super Productive'), **more)


def roll(n):
    return [dupe(1, f'Mia {n}'), COPPER, dupe(3, f'Rob {n}'), dupe(4, f'Zoe {n}')]


class Pod(Things):
    """The Printing Pod is ready. Ada has the ID 12."""

    def __init__(self, run, *steps, ready=True):
        super().__init__(run, steps=['goods=', *(['print=ready'] if ready else []), *steps])
        self.server.save(dict(self.server.state(), ids={self.keys['Ada']: 12}, last=12))

    def answer(self, line):
        if '_printable' not in line:
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        after = self.state()
        assert (after['pauses'], after['open']) == (1, False), 'closed, and paused as before'
        if 'fault' in seen:
            self.fault = seen['fault']
            return 'Error'
        file = f'printables.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def state(self):
        self.steps.append('state')
        code, lines = self.run('seen', *self.steps)
        self.steps.pop()
        assert code == 0, lines
        return json.loads(lines[-1])

    def did(self):
        made = super().did()
        self.steps.pop()
        return made

    def get(self):
        bad, body = self.call('get_printables', {})
        assert not bad, body
        return body

    def offer(self):
        body = self.get()
        assert list(body) == ['available', 'offer_id', 'options'] and body['available'] is True, body
        return body['offer_id'], body['options']

    def choose(self, offer, choice, **more):
        bad, body = self.call('choose_printable', dict(offer_id=offer, choice=choice, **more))
        assert not bad and body == dict(accepted=True, choice=choice), body

    def no(self, tool='choose_printable', **given):
        bad, body = self.call(tool, given)
        assert bad and set(body) <= {'error', 'message'}, body
        return body['error']


class PrintablesTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps, **more):
        s = Pod(self.run_reader, *steps, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- get_printables

    def test_not_ready(self):
        """The same time as in get_status, and nothing is rolled."""
        s = self.open(ready=False)
        for steps, left in ([], 1260), (['print=42'], 42), (['print=over'], None):
            s.then(*steps)
            self.assertEqual(s.get(), dict(available=False, next_in_seconds=left))
            printing = json.loads(self.run_reader('seen', *s.steps, '1:printing')[1][-1])['printing']
            self.assertEqual((printing['ready'], printing['remaining_seconds']), (False, left))
        self.assertEqual((s.did(), s.state()['rolls'], s.saved()['last']), ([], 0, 12))

    def test_no_working_pod(self):
        s = self.open('off=0')
        self.assertEqual(s.get(), dict(available=False, next_in_seconds=None))
        self.assertEqual(s.did(), [])
        s.then('on=0')
        n, cards = s.offer()
        s.then('off=0')
        self.assertEqual(s.get(), dict(available=False, next_in_seconds=None))
        self.assertEqual([s.no(offer_id=n, choice=c) for c in (1, 'reject')], ['no_printing_pod'] * 2)
        s.then('on=0')
        self.assertEqual(s.offer(), (n, cards), 'the same offer when it works again')

    def test_status_rolls_nothing(self):
        s = self.open()
        lines = self.run_reader('seen', *s.steps, '1:printing', 'did', 'get_printables|all', '1:printing', 'did')[1]
        self.assertEqual([json.loads(lines[-n]) for n in (4, 1)], [[], ['roll']])
        self.assertEqual(json.loads(lines[-5]), json.loads(lines[-2]))
        self.assertTrue(json.loads(lines[-2])['printing']['ready'])

    def test_the_cards(self):
        s = self.open()
        self.assertEqual(s.offer(), (13, roll(1)))
        s = self.open('cards=+FieldRation*5,Mia?,+CustomClothing*1*Royal,Rob!,+HatchEgg*3,+Mist*2.5,+Spice*2')
        self.assertEqual(s.offer()[1], [dict(id=1, type='care_package', item='Nutrient Bar', quantity=4000, unit='kcal'), dupe(2, 'Mia', stress_reaction=None, overjoyed_response=None),
                                        dict(id=3, type='care_package', item='Royal Outfit', quantity=1, unit='units'), dict(id=4, type='bionic_dupe', name='Rob'),
                                        dict(id=5, type='care_package', item='Hatchling Egg', quantity=3, unit='units'), dict(id=6, type='care_package', item='Mist', quantity=2.5, unit='kg'),
                                        dict(id=7, type='care_package', item='Spice', quantity=2, unit='units')])

    def test_the_same_offer_until_a_choice(self):
        """However often and however late it is read, and also after refused choices."""
        s = self.open()
        first = s.offer()
        s.no(offer_id=13, choice=9)
        s.then('now=9,12')
        self.assertEqual([s.offer() for _ in range(3)], [first] * 3)
        self.assertEqual((s.did(), s.state()['rolls'], s.saved()['last']), (['roll'], 1, 13))

    def test_the_next_offer(self):
        s = self.open()
        n, _ = s.offer()
        s.choose(n, 2)
        self.assertEqual((s.get(), s.state()['left']), (dict(available=False, next_in_seconds=1800), 1800))
        self.assertEqual(s.no(offer_id=n, choice=2), 'offer_expired')
        s.then('print=ready')
        self.assertEqual(s.no(offer_id=n, choice=2), 'offer_expired', 'also before the new one was read')
        self.assertEqual(s.state()['rolls'], 1, 'and that rolls nothing')
        self.assertEqual(s.offer(), (n + 1, roll(2)))
        self.assertEqual([s.no(offer_id=n, choice=c) for c in (2, 'reject')], ['offer_expired'] * 2)
        self.assertEqual(s.offer(), (n + 1, roll(2)))
        self.assertEqual(s.did(), ['roll', 'package Cuprite 1000 to 0', 'roll'])

    # ---- choose_printable

    def test_a_duplicant(self):
        s = self.open()
        s.choose(s.offer()[0], 3)
        self.assertEqual((s.did(), s.state()['people']), (['roll', 'duplicant Rob 1 to 0'], 2))

    def test_rejection(self):
        s = self.open()
        s.choose(s.offer()[0], 'reject')
        self.assertEqual((s.did(), s.state()['people'], s.state()['left']), (['roll', 'rejected'], 1, 1800))
        self.assertEqual(s.get()['available'], False)

    def test_the_cards_must_have_been_read(self):
        s = self.open()
        self.assertEqual([s.no(offer_id=n, choice=c) for n in (13, 12, 1, 0, -1) for c in (1, 'reject')], ['offer_not_retrieved'] * 10)
        # A reading that fails gives no ID, and get_status does not count
        s.then('stuck=on')
        self.assertEqual(s.no('get_printables'), 'The printables are unavailable.')
        self.assertEqual(s.no(offer_id=13, choice='reject'), 'offer_not_retrieved')
        self.assertEqual((s.did(), s.saved()['last']), (['roll'], 12))

    def test_invalid_calls(self):
        s = self.open()
        n, cards = s.offer()
        asked = len(s.asked)
        for given in ({}, dict(offer_id=n), dict(choice=1), dict(offer_id=str(n), choice=1), dict(offer_id=True, choice=1), dict(offer_id=None, choice=1), dict(offer_id=n, choice=1, world='1'),
                      dict(offer_id=n, choice=1, world=None), dict(offer_id=n, choice=1, pod=3), dict(offer_id=n, choice='reject', world=True)):
            self.assertEqual(s.no(**given), 'invalid_parameter', given)
        self.assertEqual(s.no('get_printables', world=1), 'invalid_parameter')
        for choice in 0, -1, 1000, 1.0, True, None, '1', 'Reject', 'none', [1], {}:
            self.assertEqual(s.no(offer_id=n, choice=choice), 'invalid_choice', choice)
        self.assertEqual(len(s.asked), asked, 'the game was not asked')
        self.assertEqual(s.no(offer_id=n, choice=5), 'invalid_choice')
        self.assertEqual(s.offer(), (n, cards))
        self.assertEqual(s.did(), ['roll'])

    def test_worlds(self):
        """Home by default, whatever the current world is. An invalid destination leaves the offer open."""
        s = self.open('pod=80,20')                  # it is the first in the game's list
        n, cards = s.offer()
        for world in 2, 99, 0, -1, 10000:
            self.assertEqual(s.no(offer_id=n, choice=2, world=world), 'world_unavailable', world)
        s.then('discover=7@3', 'discover=5@4')
        self.assertEqual(s.no(offer_id=n, choice=2, world=3), 'no_printing_pod')
        self.assertEqual((s.offer(), s.did()), ((n, cards), ['roll']))
        s.server.save(dict(s.server.state(), world=2))
        s.choose(n, 2)
        s.then('print=ready')
        s.choose(s.offer()[0], 1, world=2)
        s.then('print=ready')
        s.choose(s.offer()[0], 'reject', world=99)
        s.then('print=ready')
        n, cards = s.offer()
        s.then('off=0')
        self.assertEqual(s.no(offer_id=n, choice=2, world=2), 'no_printing_pod')
        s.choose(n, 2)
        self.assertEqual(s.did(), ['roll', 'package Cuprite 1000 to 0', 'roll', 'duplicant Mia 2 to 7', 'roll', 'rejected', 'roll', 'package Cuprite 1000 to 0'])

    def test_bionic(self):
        s = self.open('cards=Rob!,Mia')
        n, cards = s.offer()
        self.assertEqual(s.no(offer_id=n, choice=1), 'bionic_not_supported')
        self.assertEqual(s.offer(), (n, cards))
        s.choose(n, 2)
        self.assertEqual(s.did(), ['roll', 'duplicant Mia to 0'])

    def test_a_card_that_was_still_selected(self):
        for choice, made in (1, 'duplicant Mia 1 to 0'), (3, 'duplicant Rob 1 to 0'), ('reject', 'rejected'):
            s = self.open()
            n, _ = s.offer()
            s.then('residual=3')
            s.choose(n, choice)
            self.assertEqual(s.did(), ['roll', made])

    def test_load(self):
        """The game rolls anew after a load. The old ID is never taken for the new offer, although it is the first one again."""
        s = self.open()
        n, _ = s.offer()
        s.then('load=0000000b')
        self.assertEqual([s.no(offer_id=n, choice=c) for c in (1, 'reject')], ['offer_expired'] * 2)
        self.assertEqual(s.offer(), (n + 1, roll(2)))
        self.assertEqual(s.no(offer_id=n, choice=1), 'offer_expired')
        s.choose(n + 1, 1)
        self.assertEqual(s.did(), ['roll', 'roll', 'duplicant Mia 2 to 0'])

    def test_replaced_by_the_game(self):
        s = self.open()
        n, _ = s.offer()
        s.then('replace=on')
        self.assertEqual(s.no(offer_id=n, choice=1), 'offer_expired')
        self.assertEqual(s.offer(), (n + 1, roll(2)))
        self.assertEqual(s.did(), ['roll', 'roll'])

    # ---- faults

    def test_cards_that_are_never_made(self):
        """What a game without the end of a frame would do. Nothing is rolled here instead, and later calls do not show empty cards."""
        s = self.open('stuck=on')
        self.assertEqual(s.no('get_printables'), 'The printables are unavailable.')
        self.assertIn('WaitForEndOfFrame', s.fault)
        s.then('stuck=off')
        self.assertEqual(s.no('get_printables'), 'The printables are unavailable.')
        self.assertIn('not read when they were new', s.fault)
        self.assertEqual((s.did(), s.saved()['last']), (['roll'], 12))

    def test_no_screen(self):
        s = self.open('noscreen=')
        s.state = lambda: dict(pauses=1, open=False)
        self.assertEqual(s.no('get_printables'), 'The printables are unavailable.')
        self.assertIn('no screen', s.fault)

    def test_faults_of_a_choice(self):
        for how, why, made in ('select', 'something else', []), ('deliver', 'did not take', []):
            s = self.open()
            n, _ = s.offer()
            s.then(f'broken={how}')
            self.assertEqual(s.no(offer_id=n, choice=1), 'The printables are unavailable. It is unknown whether something was changed.')
            self.assertIn(why, s.fault)
            self.assertEqual(s.did(), ['roll', *made])

    # ---- with the other parts

    def test_the_forms_of_the_controller(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8-sig')
        get, choose = (re.search(rf'{{"{name}",new\[\]{{"printables\.",@"\\A(.*?)\\z"}}}}', source)[1] for name in ('get_printables', 'choose_printable'))
        self.assertTrue(re.fullmatch(get, printables.call('get_printables', {}, {})))
        known = {'o5': 3, 'o0:offer:00c0ffee:12': 4}
        for given in dict(choice=1), dict(choice=999, world=9999), dict(choice='reject'), dict(choice='reject', world=7):
            line = printables.call('choose_printable', printables.settle('choose_printable', dict(given, offer_id=4)), known)
            self.assertTrue(re.fullmatch(choose, line), line)
        for line in 'choose_printable|o5|1|1', 'choose_printable|o0:offer:00c0ffee:12|reject|1', 'choose_printable|o0:offer:00c0ffee:12|1|0', 'choose_printable|o0:offer:00c0ffee:12|0|1':
            self.assertFalse(re.fullmatch(choose, line), line)

    def test_an_offer_is_no_object(self):
        s = self.open()
        n, _ = s.offer()
        self.assertEqual(s.no('get_configure', id=n), 'object_unavailable')
        bad, body = s.call('inspect_id', dict(ids=[n]))
        self.assertEqual((bad, body['errors']['rows']), (False, [[n, 'object_unavailable']]))

    def test_in_a_script(self):
        """The same answers, and a script that drops the cards has still read them."""
        s = self.open()
        result = s.raw('run_script', dict(code='get_printables()\nreturn 1'))
        self.assertFalse(result['isError'], result)
        s.choose(13, 2)
        s.then('print=ready')
        result = s.raw('run_script', dict(code='''
offer = get_printables()
took = []
for given in (dict(offer_id=13, choice=1), dict(offer_id=offer['offer_id'], choice=9), dict(offer_id=offer['offer_id'], choice='reject')):
    try:
        took.append(choose_printable(**given))
    except ToolError as error:
        took.append(error.error)
return [offer['options'][0]['name'], took]
'''))
        self.assertFalse(result['isError'], result)
        name, (old, wrong, done) = json.loads(result['content'][0]['text'])
        self.assertEqual((name, done), ('Mia 2', dict(accepted=True, choice='reject')))
        self.assertIn('offer_expired', json.dumps(old))
        self.assertIn('invalid_choice', json.dumps(wrong))
        # What a script had done before it failed is told
        s = self.open()
        result = s.raw('run_script', dict(code="n = get_printables()['offer_id']\nchoose_printable(offer_id=n, choice=2)\nchoose_printable(offer_id=n, choice=2)"))
        self.assertTrue(result['isError'])
        self.assertEqual(json.loads(result['content'][0]['text'])['completed'], dict(choose_printable=1))

    def test_tools_and_profiles(self):
        tools = {t['name']: t for t in self.open().server.session.tools}
        self.assertEqual([tools[t['name']] for t in printables.TOOLS], printables.TOOLS)
        self.assertNotIn('reject_printables', tools)
        self.assertEqual((tools['get_printables']['inputSchema']['properties'], tools['choose_printable']['inputSchema']['required']), ({}, ['offer_id', 'choice']))
        for code in printables.SAID:
            self.assertIn(code, tools['choose_printable']['description'])
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        for name in 'get_printables', 'choose_printable':
            self.assertTrue(name in new['tools'] and name in new['calls'])
        self.assertIn('printables', new['bridge'].split('+'))
        self.assertNotIn('printable', json.dumps(old))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_printables_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins. The run goes on with one duplicant more."""
        done = self.attend('trial', 'printables', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertTrue(done['submitted'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['choose_printable', 'get_printables', 'get_printables', 'choose_printable', 'choose_printable', 'run_script', 'wait', 'get_sandstone', 'choose_printable', 'submit'])
        said = [c['result'][0] for c in done['toolCalls']]
        early, first, again, wrong, nowhere, script = map(json.loads, said[:6])
        self.assertEqual(early['error'], 'offer_not_retrieved')
        self.assertEqual(first, dict(available=True, offer_id=1, options=[
            dict(id=1, type='dupe', name='Größe "|" €', interests=['Food'], attributes=dict(Athletics=3), traits=['Mole Hands'], stress_reaction='Ugly Crier', overjoyed_response=None), COPPER]))
        self.assertEqual((again, wrong['error'], nowhere['error']), (first, 'invalid_choice', 'world_unavailable'))
        (bad, took, late), after = script
        self.assertIn('invalid_choice', json.dumps(bad))
        self.assertIn('offer_expired', json.dumps(late))
        self.assertEqual((took, after), (dict(accepted=True, choice=1), dict(available=False, next_in_seconds=1800)))
        self.assertEqual(json.loads(said[8])['error'], 'offer_expired')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'advance 30 3 Standard', 'save'])
        self.assertEqual((self.folder / 'status').read_text().split('|')[7], str(config.of_session(self.folder)['save']['duplicants'] + 1))

    def test_somebody_else_still_stops_the_run(self):
        """Only a choice may change the number of duplicants while the game is paused."""
        self.attend('trial', 'crowd', '--set', 'profile=map-v1')
        self.assertIn('STOPPED Not paused with', self.text)


if __name__ == '__main__':
    unittest.main()
