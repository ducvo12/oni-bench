"""get_resources offline: the real server on game/ResourceReader.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

This shows which rows come back, in which order and with which digits. That the reader takes them from where the screen takes them is checked by
game/contract.ps1. The amounts of a real colony need a live run.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from mapworld import World
from test_map import Session
from test_reader import build

import resources        # noqa: E402  from agent/, which test_run added

# In the order of discovery. In the game's list of categories Agriculture comes after Breathable, and Other is there twice.
KNOWN = ('know=Metal,Cuprite,IronOre', 'know=BuildableRaw,SandStone,Granite', 'know=Breathable,Oxygen,PollutedOxygen', 'know=Agriculture,Phosphorite,Fertilizer', 'know=Edible,FieldRation,Mush',
         'know=Clothes,OxygenMask')
CATEGORIES = ['Agriculture', 'Breathable Gas', 'Clothing', 'Edible', 'Metal Ore', 'Raw Mineral']
GONE = dict(error='World unavailable')


class Stock(Session):
    """The made-up colony for the other tools, and the reader's program for get_resources. It starts anew for each call and repeats the earlier steps."""

    def __init__(self, run, *steps):
        self.run, self.steps = run, steps
        super().__init__(World())

    def answer(self, line):
        if not line.startswith('get_resources|'):
            return super().answer(line)
        self.asked.append(line)
        code, lines = self.run('seen', *self.steps, line[4:])
        assert code == 0 and len(lines) == 2, lines
        self.reading = lines[1]
        file = f'resources.{len(self.asked) + 1}'
        (self.folder / file).write_text(lines[1], encoding='utf-8')
        return file

    def ask(self, **given):
        """The rows of an answer"""
        result = self.raw('get_resources', given)
        self.text = result['content'][0]['text']
        assert not result['isError'], (result, (self.folder / 'server.jsonl').read_text()[-600:])
        body = json.loads(self.text)
        assert list(body) == ['resources'] and body['resources']['fields'] == ['category', 'type', 'available', 'unit'], body
        return body['resources']['rows']

    def no(self, given):
        result = self.raw('get_resources', given)
        assert result['isError'], result
        return json.loads(result['content'][0]['text'])


class ResourceTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *steps):
        s = Stock(self.run_reader, *steps)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the panel

    def test_the_whole_panel(self):
        s = self.open(*KNOWN, 'have=0,Phosphorite,20680', 'have=0,Agriculture,20680', 'have=0,OxygenMask,2', 'have=0,Clothes,2', 'eat=0,Mush,800000', 'have=0,Edible,1')
        self.assertEqual(s.ask(), [
            ['Agriculture', None, 20700, 'kg'], ['Agriculture', 'Phosphorite', 20700, 'kg'], ['Agriculture', 'Fertilizer', 0, 'kg'],
            ['Breathable Gas', None, 0, 'kg'], ['Breathable Gas', 'Oxygen', 0, 'kg'], ['Breathable Gas', 'PollutedOxygen', 0, 'kg'],
            ['Clothing', None, 2, 'units'], ['Clothing', 'Oxygen Mask', 2, 'units'],
            ['Edible', None, 800, 'kcal'], ['Edible', 'FieldRation', 0, 'kcal'], ['Edible', 'Mush', 800, 'kcal'],
            ['Metal Ore', None, 0, 'kg'], ['Metal Ore', 'Copper Ore', 0, 'kg'], ['Metal Ore', 'Iron Ore', 0, 'kg'],
            ['Raw Mineral', None, 0, 'kg'], ['Raw Mineral', 'Sandstone', 0, 'kg'], ['Raw Mineral', 'Granite', 0, 'kg']])
        self.assertIn('20700,', s.text, 'no decimal point')
        self.assertNotIn('20680', s.text)

    def test_a_category_has_its_own_number(self):
        """It is what the game says, not the sum of its rows."""
        s = self.open(*KNOWN, 'have=0,Cuprite,1.44', 'have=0,IronOre,1.44', 'have=0,Metal,2.88', 'have=0,BuildableRaw,77')
        rows = {(c, t): a for c, t, a, _ in s.ask()}
        self.assertEqual([rows['Metal Ore', t] for t in (None, 'Copper Ore', 'Iron Ore')], [2.88, 1.44, 1.44])
        self.assertEqual([rows['Raw Mineral', t] for t in (None, 'Sandstone', 'Granite')], [77, 0, 0])

    def test_reservations(self):
        s = self.open(*KNOWN, 'have=0,Cuprite,1000', 'have=0,IronOre,300', 'have=0,Metal,1300', 'reserve=0,Cuprite,400', 'reserve=0,IronOre,500')
        self.assertEqual(s.ask(categories=['Metal Ore']), [['Metal Ore', None, 1300, 'kg'], ['Metal Ore', 'Copper Ore', 600, 'kg'], ['Metal Ore', 'Iron Ore', 0, 'kg']],
                         'reserved for the material and not for the category, as in the game, and never below zero')

    def test_oxygen_only_counts_in_canisters(self):
        air = self.open(*KNOWN)
        self.assertEqual(air.ask(resources=['Oxygen']), [['Breathable Gas', 'Oxygen', 0, 'kg']], 'the stand-in colony is full of it')
        can = self.open(*KNOWN, 'have=0,Oxygen,50', 'have=0,Breathable,50')
        self.assertEqual(can.ask(resources=['Oxygen']), [['Breathable Gas', 'Oxygen', 50, 'kg']])

    def test_undiscovered_and_zero(self):
        s = self.open('know=Metal,Cuprite', 'know=Liquid', 'have=0,IronOre,500', 'have=0,Metal,500')
        self.assertEqual(s.ask(), [['Metal Ore', None, 500, 'kg'], ['Metal Ore', 'Copper Ore', 0, 'kg']], 'no row for what was not discovered, nor for a category without a resource')
        self.assertEqual({s.no(dict(resources=[n]))['error'].replace(n, '') for n in ('Iron Ore', 'Unobtainium')}, {"'' is not a resource in the Resources panel."},
                         'the answer does not tell whether it exists')
        self.assertEqual(self.open().ask(), [])

    def test_digits(self):
        """The screen's t, kg, g, mg and µg become kg."""
        for have, shown in (('20749', 20700), ('20750', 20800), ('5000', 5000), ('5049', 5000), ('4999.94', 4999.9), ('1234.56', 1234.6), ('5', 5), ('0.5', .5), ('0.50004', .5), ('0.4567891', .4568),
                            ('0.0049', .0049), ('0.00012345', .0001235), ('0.0000034567', .000003456), ('0', 0)):
            self.assertEqual(self.open(*KNOWN, f'have=0,Cuprite,{have}').ask(resources=['Copper Ore']), [['Metal Ore', 'Copper Ore', shown, 'kg']], have)
        for have, shown in ('3', 3), ('2.5', 2.5), ('1234', 1234):
            self.assertEqual(self.open(*KNOWN, f'have=0,OxygenMask,{have}').ask(resources=['Oxygen Mask']), [['Clothing', 'Oxygen Mask', shown, 'units']], have)
        for have, shown in ('14800400', 14800), ('9876', 9.88), ('999.4', 1), ('0', 0):
            self.assertEqual(self.open(*KNOWN, f'eat=0,Mush,{have}').ask(categories=['Edible']), [['Edible', None, shown, 'kcal'], ['Edible', 'FieldRation', 0, 'kcal'], ['Edible', 'Mush', shown, 'kcal']], have)

    def test_no_limit(self):
        many = [f'Rock{n}' for n in range(300)]
        rows = self.open('know=BuildableRaw,' + ','.join(many)).ask()
        self.assertEqual([t for _, t, *_ in rows], [None, *many])

    def test_order_of_the_screen(self):
        """Its rows were added one by one. The set of discoveries can have another order. A resource with two categories has one row."""
        s = self.open(*KNOWN, 'know=Other,Snow,Cuprite', 'screen=IronOre,Cuprite,Granite')
        self.assertEqual([t for _, t, *_ in s.ask(categories=['metal ore', 'raw mineral'])], [None, 'Iron Ore', 'Copper Ore', None, 'Granite', 'Sandstone'])
        rows = s.ask(categories=['Other'])
        self.assertEqual(rows[:2], [['Other', None, 0, 'kg'], ['Other', 'Snow', 0, 'kg']])
        self.assertEqual([t for _, t, *_ in s.ask()].count('Copper Ore'), 1)

    def test_not_counted_yet(self):
        s = self.open(*KNOWN, 'have=0,Cuprite,1000', 'uncounted=0')
        self.assertEqual(s.ask(categories=['Metal Ore', 'Edible']), [[c, t, None, u] for c, t, u in (
            ('Edible', None, 'kcal'), ('Edible', 'FieldRation', 'kcal'), ('Edible', 'Mush', 'kcal'), ('Metal Ore', None, 'kg'), ('Metal Ore', 'Copper Ore', 'kg'), ('Metal Ore', 'Iron Ore', 'kg'))])

    # ---- filters

    def test_filters_add_up(self):
        s = self.open(*KNOWN)

        def names(**given):
            return [(c, t) for c, t, *_ in s.ask(**given)]
        agriculture = [('Agriculture', None), ('Agriculture', 'Phosphorite'), ('Agriculture', 'Fertilizer')]
        self.assertEqual(names(categories=['Agriculture'], resources=['Oxygen', 'Fertilizer']), [*agriculture, ('Breathable Gas', 'Oxygen')], 'the example of the design')
        self.assertEqual(names(categories=['Agriculture']), agriculture)
        self.assertEqual(names(resources=['Oxygen', 'Fertilizer', 'oxygen ']), [('Agriculture', 'Fertilizer'), ('Breathable Gas', 'Oxygen')], 'in the order of the panel, without the categories')
        self.assertEqual(names(categories=['CLOTHING', 'Agriculture', 'Clothing']), [*agriculture, ('Clothing', None), ('Clothing', 'Oxygen Mask')])
        self.assertEqual(names(categories=CATEGORIES), names())
        for given, words in ((dict(categories=['Agriculture', 'Oxygen']), "'Oxygen' is not a category in the Resources panel."),
                             (dict(categories=['Agriculture'], resources=['Agriculture']), "'Agriculture' is not a resource in the Resources panel.")):
            self.assertEqual(s.no(given), dict(error=words), 'and nothing else')

    def test_invalid_requests(self):
        s = self.open()
        for given in ([1], 'all', dict(type='Oxygen'), dict(world='1'), dict(world=1.0), dict(world=True), dict(world=None), dict(categories=[]), dict(categories='Agriculture'), dict(categories=None),
                      dict(resources=[]), dict(resources=[1]), dict(resources=[['Oxygen']]), dict(resources='Oxygen'), dict(world=0), dict(world=-1), dict(world=10000)):
            self.assertEqual(list(s.no(given)), ['error'], given)
        self.assertEqual(s.asked, [], 'refused before the game is asked')

    # ---- worlds, fog and state

    def test_worlds(self):
        there = 'have=7,Cuprite,40', 'have=0,Cuprite,1000', 'have=3,Cuprite,5'
        s = self.open(*KNOWN, *there, 'discover=7@2')
        self.assertEqual([s.ask(resources=['Copper Ore'], **w)[0][2] for w in ({}, dict(world=1), dict(world=2))], [1000, 1000, 40])
        self.assertEqual([s.no(dict(world=n)) for n in (3, 9999)], [GONE] * 2, 'another planetoid exists, but was not discovered')
        self.assertEqual(self.open(*KNOWN, *there, 'discover=7@2', 'leave=7').no(dict(world=2)), GONE)
        self.assertEqual(self.open(*KNOWN, *there).no(dict(world=2)), GONE)
        s.server.save(dict(s.server.state(), world=2))
        self.assertEqual(s.ask(resources=['Copper Ore'])[0][2], 40, 'the world of the map')
        s.steps += 'leave=7',
        self.assertEqual(s.no({}), GONE)
        self.assertEqual(s.ask(world=1, resources=['Copper Ore'])[0][2], 1000)

    def test_fog(self):
        """The screen does not depend on what is revealed, and no cell is read for it. The program fails if one is."""
        steps = *KNOWN, 'have=0,Cuprite,1000', 'have=0,Metal,1000'
        self.assertEqual(self.open(*steps).ask(), self.open(*steps, 'reveal=30,0,20,40').ask())
        self.assertEqual(self.run_reader('seen', *steps, 'resources|1')[1][1], self.run_reader('hidden', *steps, 'resources|1')[1][1])

    def test_the_other_tools_keep_their_state(self):
        s = self.open(*KNOWN, 'discover=7@2')
        s.ask()
        self.assertFalse((s.folder / 'map.state').exists(), 'nothing to save')
        s('oxygen', x=30, y=40, w=10, h=8)
        s.colony.alert('info', 'Research complete')
        before, view = s.saved(), s.view
        s.ask(world=2)
        s.no(dict(world=3))
        s.no(dict(resources=['x']))
        self.assertEqual(s.saved(), before)
        s('oxygen')
        self.assertEqual(s.view, view)

    def test_a_reading_that_does_not_fit(self):
        s = self.open()
        for reading in dict(rows=[['Edible', None, 1, 'lb']]), dict(rows=[['Edible', None, 1]]), dict(other=[]):
            (s.folder / 'resources.9').write_text(json.dumps(reading))
            s.server.mail.ask = lambda line: 'resources.9'
            self.assertEqual(s.no({}), dict(error='The resources are unavailable.'))

    def test_tool_description(self):
        s = self.open()
        tool = next(t for t in s.server.session.tools if t['name'] == 'get_resources')
        self.assertIs(tool, resources.TOOL)
        self.assertEqual(list(tool['inputSchema']['properties']), ['world', 'categories', 'resources'])
        self.assertFalse(tool['inputSchema']['additionalProperties'])
        self.assertNotIn('maxItems', json.dumps(tool), 'no cap')
        for name in resources.FIELDS:
            self.assertIn(name, tool['description'])


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_resources_through_the_runner(self):
        """Rehearsal.exe with the profile, the real server and the real isolation of scripts. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'resources', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_resources'] * 4 + ['run_script', 'submit'])
        every, some, gone, bad, script = (json.loads(c['result'][0]) for c in done['toolCalls'][:5])
        self.assertEqual(len(every['resources']['rows']), 122, 'more than the 80 that another tool had')
        self.assertEqual(some['resources']['rows'], [['Agriculture', None, 20700, 'kg'], ['Agriculture', 'Fertilizer', 0, 'kg'], ['Agriculture', 'Größe', 20700, 'kg'], ['Breathable Gas', 'Oxygen', .5, 'kg']])
        self.assertEqual(gone, GONE)
        self.assertEqual(bad, dict(error="'Steel' is not a resource in the Resources panel."))
        self.assertEqual(script, [['Agriculture', None, 20700, 'kg'], dict(error="'Steel' is not a resource in the Resources panel.")])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('get_resources|1|resources.2', log)
        self.assertEqual([log.count(f'get_resources|{n}|') for n in (1, 2, 3)], [4, 1, 1])
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
