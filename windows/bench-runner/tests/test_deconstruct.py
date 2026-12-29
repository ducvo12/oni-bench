"""deconstruct of map-v1 offline: the real server on game/DeconstructOrder.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

The stand-in game (stub/Deconstruct.cs) puts buildings on the filters of the installed one and refuses what the game would refuse. That these are the filters and
rules of the installed game is checked by game/contract.ps1. Real orders need a live run.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import test_run
from test_cancel import Cancels
from test_reader import build

import config           # noqa: E402  from agent/, which test_run added
import deconstruct      # noqa: E402
import server           # noqa: E402

HUGE = 10 ** 30
FAILED = dict(error='The game failed. It is unknown whether orders were placed.')
GONE, FIXED = deconstruct.REASONS
# One building on each layer of the game, the filter that takes it, and the layer's number there
LAYERS = [('Tile', 'buildings', 1), ('Gantry', 'buildings', 39), ('Drywall', 'background', 2), ('GasPipe', 'gas_pipes', 12), ('GasBridge', 'gas_pipes', 15), ('LiquidPipe', 'liquid_pipes', 16), ('LiquidBridge', 'liquid_pipes', 19),
          ('Rail', 'conveyors', 20), ('RailBridge', 'conveyors', 23), ('Cable', 'power_wires', 26), ('CableBridge', 'power_wires', 29), ('Gate', 'automation', 30), ('Ribbon', 'automation', 31), ('OilWell', None, 38)]


def done(marked=0, already=0, never=0, **errors):
    return dict(marked=marked, already_marked=already, not_deconstructable=never, **errors)


def piece(name, x, y, w=1, h=1, layer=1):
    return f'piece={name},{name},{x},{y},{w},{h},{layer}'


class Wrecks(Cancels):
    """World 1 of test_cancel.py. The buildings of these tests stand at x 0-14, y 25-30, where nothing else is."""

    def answer(self, line):
        if not line.startswith('deconstruct_'):
            return super().answer(line)
        self.asked.append(line)
        seen = self.step(line)
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        file = f'deconstruct.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(seen), encoding='utf-8')
        return file

    def wreck(self, *ids, **given):
        """The answer, with the errors as a dict"""
        bad, body = self.call('deconstruct', dict(given, ids=list(ids)) if ids else given)
        assert not bad and list(body)[:3] == deconstruct.COUNTS and set(body) <= {*deconstruct.COUNTS, 'errors'}, body
        if 'errors' in body:
            assert ids and body['errors']['fields'] == ['id', 'reason'] and body['errors']['rows'], body
            body['errors'] = dict(body['errors']['rows'])
        return body

    def orders(self, **given):
        """The deconstructions where these tests build: the place to the priority"""
        return {(r['x'], r['y']): r['priority'] for r in self.list(actions=['deconstruct'], **given) if 25 <= r['y'] <= 30}

    def at(self, x, y):
        """The ID of the finished building there"""
        one, = {r['id'] for r in self.cells((x, y), filters=['buildings'])['buildings']}
        return one


class DeconstructTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self, *known, **more):
        s = Wrecks(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- the rectangle

    def test_signed_rectangles(self):
        """The same tiles as with dig, whatever the signs."""
        field = [(x, y) for x in range(4, 9) for y in range(25, 31)]
        for given, xs, ys in (dict(x=6, y=27), (6, 6), (27, 27)), (dict(x=6, y=27, w=2, h=3), (6, 7), (27, 29)), (dict(x=6, y=27, w=-2, h=-2), (5, 6), (26, 27)), (dict(x=6, y=27, w=-1, h=2), (6, 6), (27, 28)), (dict(x=6, y=27, w=2, h=-2), (6, 7), (26, 27)):
            with self.subTest(given):
                s = self.open(steps=[piece('Tile', x, y) for x, y in field])
                tiles = {(x, y): 5 for x, y in field if xs[0] <= x <= xs[1] and ys[0] <= y <= ys[1]}
                self.assertEqual(s.wreck(**given), done(len(tiles)))
                self.assertEqual(s.orders(), tiles)

    def test_nothing_selected(self):
        s = self.open(steps=[piece('Tile', 5, 27)])
        before = s.all()
        for given in dict(x=5, y=27, w=0), dict(x=5, y=27, h=0), dict(x=5, y=27, w=0, h=HUGE), dict(x=-1, y=27), dict(x=64, y=27, w=HUGE), dict(x=5, y=60, h=9), dict(x=HUGE, y=HUGE), dict(x=-1, y=-1, w=-HUGE, h=-HUGE), dict(x=7, y=28, w=3, h=2):
            self.assertEqual(s.wreck(**given), done(), given)
        self.assertEqual(s.all(), before)

    def test_only_the_part_in_the_world(self):
        """No area cap either."""
        steps = [piece('Tile', 0, 27), piece('Tile', 1, 27), piece('Tile', 3, 27)]
        s = self.open(steps=steps)
        self.assertEqual(s.wreck(x=-3, y=27, w=5), done(2))
        self.assertEqual(s.orders(), {(0, 27): 5, (1, 27): 5})
        s = self.open(steps=steps)
        got = s.wreck(x=-HUGE, y=-HUGE, w=3 * HUGE, h=3 * HUGE)
        self.assertGreater(got['marked'], 10)
        self.assertGreater(got['already_marked'], 0, 'the cot of the colony')
        self.assertEqual(s.orders(), {(0, 27): 5, (1, 27): 5, (3, 27): 5})
        self.assertEqual(s.wreck(x=0, y=0, w=64, h=60), done(0, got['marked'] + got['already_marked'], got['not_deconstructable']), 'all of it once')

    def test_a_part_of_the_footprint(self):
        for given in dict(x=5, y=26), dict(x=7, y=27), dict(x=6, y=26, h=2), dict(x=0, y=25, w=15, h=6):
            with self.subTest(given):
                s = self.open(steps=[piece('Cot', 5, 26, 3, 2)])
                self.assertEqual(s.wreck(**given), done(1), 'once')
                row, = [r for r in s.list(actions=['deconstruct']) if r['y'] == 26]
                self.assertEqual([row[k] for k in ('target', 'x', 'y', 'w', 'h', 'priority')], ['Cot', 5, 26, 3, 2, 5])

    # ---- the filters

    def test_filters(self):
        """Each takes the layers that the tool of the game has for it. Tiles are among the buildings, and some things have no filter."""
        steps = [piece(name, n, 27, layer=layer) for n, (name, _, layer) in enumerate(LAYERS)]
        for name in deconstruct.FILTERS:
            with self.subTest(name):
                s = self.open(steps=steps)
                mine = {(n, 27) for n, of in enumerate(LAYERS) if of[1] == name}
                self.assertEqual(s.wreck(x=0, y=27, w=len(LAYERS), filters=[name]), done(len(mine)))
                self.assertEqual(set(s.orders()), mine)
        s = self.open(steps=steps)
        self.assertEqual(s.wreck(x=0, y=27, w=len(LAYERS), filters=deconstruct.FILTERS), done(len(LAYERS) - 1))
        self.assertEqual(s.wreck(x=0, y=27, w=len(LAYERS)), done(1, len(LAYERS) - 1), 'without filters also the rest')

    def test_filters_add_up(self):
        """On one tile"""
        steps = [piece(name, 5, 27, layer=layer) for name, _, layer in LAYERS if layer != 39]
        s = self.open(steps=steps)
        self.assertEqual(s.wreck(x=5, y=27, filters=['power_wires']), done(2))
        self.assertEqual(s.wreck(x=5, y=27, filters=['liquid_pipes', 'power_wires', 'power_wires']), done(2, 2))
        self.assertEqual(s.wreck(x=5, y=27, filters=['background', 'buildings']), done(2))
        self.assertEqual({r['target'] for r in s.list(actions=['deconstruct']) if r['y'] == 27}, {'Cable', 'CableBridge', 'LiquidPipe', 'LiquidBridge', 'Drywall', 'Tile'})
        self.assertEqual(s.wreck(x=5, y=27), done(len(steps) - 6, 6))

    def test_the_filter_names_match(self):
        source = (test_run.HERE.parent / 'game/DeconstructOrder.cs').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'\{"(\w+)",ToolParameterMenu\.FILTERLAYERS\.(\w+)\}', source),
                         [('buildings', 'BUILDINGS'), ('power_wires', 'WIRES'), ('liquid_pipes', 'LIQUIDCONDUIT'), ('gas_pipes', 'GASCONDUIT'), ('conveyors', 'SOLIDCONDUIT'), ('automation', 'LOGIC'), ('background', 'BACKWALL')])
        self.assertEqual(deconstruct.FILTERS, re.findall(r'\{"(\w+)",ToolParameterMenu', source))

    # ---- IDs

    def test_ids(self):
        s = self.open(steps=[piece('Cot', 5, 26, 3, 2), piece('Cable', 5, 26, layer=26), piece('Tile', 8, 26), piece('Tile', 9, 26)])
        cot, tile = s.at(7, 27), s.at(8, 26)
        cable, = {r['id'] for r in s.cells((5, 26), filters=['utilities'])['utilities']}
        self.assertEqual(s.wreck(cable, tile, cable, priority=7), done(2), 'also a wire, and each once')
        self.assertEqual({(r['target'], r['x'], r['priority']) for r in s.list(actions=['deconstruct']) if r['y'] == 26}, {('Cable', 5, 7), ('Tile', 8, 7)})
        self.assertEqual(s.wreck(tile, cot), done(1, 1))

    def test_mixed_ids(self):
        """Every one for itself, and the rows are in the order of the request."""
        s = self.open('Stone Hatch', steps=[piece('Cot', 5, 26, 2, 2), piece('Tile', 8, 26), piece('Tile', 9, 26), piece('Pod', 11, 26), 'plan=Shed,12,26', 'mark=deconstruct,Tile'])
        s.then('fixed=Pod')
        cot, tile, pod = s.at(5, 26), s.at(9, 26), s.at(11, 26)
        plan, = [r['id'] for r in s.list(actions=['build']) if r['x'] == 12]
        before = s.all()
        got = s.wreck(9999, pod, plan, cot, 1, cot, -4, HUGE, tile, 0)
        self.assertEqual(got, done(2, 0, 1, errors={9999: GONE, pod: FIXED, plan: GONE, 1: GONE, -4: GONE, HUGE: GONE, 0: GONE}))
        self.assertEqual(list(got['errors']), [9999, pod, plan, 1, -4, HUGE, 0])
        after = s.all()
        self.assertEqual({n: after[n] for n in before}, before, 'nothing else changed')
        self.assertEqual({(r['action'], r['x'], r['y']) for n, r in after.items() if n not in before}, {('deconstruct', 5, 26), ('deconstruct', 9, 26)})

    def test_an_order_is_no_building(self):
        """Also not the order for that building's own deconstruction."""
        s = self.open(steps=[piece('Tile', 5, 27)])
        self.assertEqual(s.wreck(x=5, y=27), done(1))
        order, = [r['id'] for r in s.list(actions=['deconstruct']) if r['y'] == 27]
        self.assertEqual(s.wreck(order), done(errors={order: GONE}))
        self.assertEqual(s.wreck(s.at(5, 27)), done(0, 1))

    def test_a_building_that_is_gone(self):
        s = self.open(steps=['plan=Shed,5,27'])
        plan, = [r['id'] for r in s.list(actions=['build']) if r['y'] == 27]
        s.then('built=Shed')
        shed = s.at(5, 27)
        self.assertEqual(s.wreck(plan, shed), done(1, errors={plan: GONE}), 'the blueprint became another object')
        self.assertEqual(s.wreck(77), done(errors={77: GONE}))
        self.assertEqual([line for line in s.asked if '77' in line], [], 'the game is not asked about an ID that was never given')

    # ---- blueprints and what cannot be taken down

    def test_blueprints_stay(self):
        s = self.open(steps=['plan=Shed,5,27', piece('Tile', 5, 27), 'plan=Hut,6,27'])
        before = s.all()
        self.assertEqual(s.wreck(x=5, y=27, w=2, priority=9), done(1))
        self.assertEqual({n: r for n, r in s.all().items() if n in before}, before, 'with their priority')
        self.assertEqual(s.wreck(x=6, y=27), done())

    def test_what_the_player_cannot_take_down(self):
        """Both pods, as the game has it, ruins without the part, and a building that is to be replaced"""
        s = self.open(steps=[piece('Headquarters', 1, 26, 4, 2), piece('ExobaseHeadquarters', 6, 26, 3, 2), piece('Ruin', 10, 26), piece('Old', 11, 26), piece('Tile', 12, 26), 'fixed=Headquarters', 'fixed=ExobaseHeadquarters', 'bare=Ruin', 'above=Old'])
        self.assertEqual(s.wreck(x=0, y=25, w=16, h=3, priority='!'), done(1, 0, 4))
        self.assertEqual(s.orders(), {(12, 26): '!'})
        ids = [s.at(x, 26) for x in (1, 6, 10, 11)]
        self.assertEqual(s.wreck(*ids), done(0, 0, 4, errors=dict.fromkeys(ids, FIXED)))
        self.assertEqual(s.orders(), {(12, 26): '!'})
        self.assertEqual(sorted(d for d in s.did() if d.startswith('deconstruct')), ['deconstruct Old', 'deconstruct Old', 'deconstruct Tile'], 'the game is only asked where the player has the button')

    def test_no_ruins(self):
        """Something that nobody built is no building, also if the tool of the game would take it."""
        s = self.open(steps=['wreck=Hanger,5,27'])
        self.assertEqual(s.wreck(x=5, y=27), done())

    # ---- priority and identity

    def test_priorities(self):
        for given, wanted in ({}, 5), (dict(priority=1), 1), (dict(priority=9), 9), (dict(priority='!'), '!'):
            s = self.open(steps=[piece('Tile', 5, 27)])
            self.assertEqual(s.wreck(x=5, y=27, **given), done(1))
            self.assertEqual(s.orders(), {(5, 27): wanted})
            self.assertEqual(s.wreck(x=5, y=27, w=2, priority=3), done(0, 1))
            self.assertEqual(s.wreck(s.at(5, 27), priority=3), done(0, 1))
            self.assertEqual(s.orders(), {(5, 27): wanted}, 'it keeps what it has')

    def test_identity(self):
        """Every order has its own ID, the building keeps its own, and an order that is given again is a new one."""
        s = self.open(steps=[piece('Tile', 5, 27), piece('Tile', 6, 27)])
        mine = s.at(5, 27)
        state = s.server.state()
        self.assertEqual(s.wreck(x=5, y=27, w=2), done(2))
        self.assertEqual(s.server.state(), state, 'no ID before somebody reads it')
        first, second = [r['id'] for r in s.list(actions=['deconstruct']) if r['y'] == 27]
        self.assertEqual(len({mine, first, second}), 3)
        self.assertEqual(s.cancel(first), dict(cancelled=1, actions=dict(deconstruct=1)))
        self.assertEqual(s.orders(), {(6, 27): 5})
        self.assertEqual(s.wreck(mine, priority=2), done(1))
        again, = [r['id'] for r in s.list(actions=['deconstruct']) if (r['x'], r['y']) == (5, 27)]
        self.assertGreater(again, second)
        self.assertTrue(s.gone(first))
        self.assertEqual(s.at(5, 27), mine)

    # ---- the fog and the worlds

    def test_the_fog_says_nothing(self):
        got = []
        for steps in [], [piece('Tile', 35, 27), piece('Cable', 36, 27, layer=26), piece('Pod', 37, 27), 'fixed=Pod']:
            s = self.open(steps=steps)
            before = s.all()
            got.append([before, s.wreck(x=31, y=25, w=32, h=6), s.wreck(x=0, y=25, w=64, h=6), s.saved()['last']])
            self.assertEqual(got[-1][1:3], [done(), done()])
        self.assertEqual(*got)
        s.then('reveal=30,0,30,60')
        self.assertEqual(s.orders(), {}, 'nothing was marked there')

    def test_a_building_that_reaches_into_the_fog(self):
        s = self.open(steps=[piece('Long', 28, 27, 4, 1)])
        self.assertEqual(s.wreck(x=30, y=27, w=2), done(), 'the hidden part does not count')
        self.assertEqual(s.wreck(x=29, y=27, w=3), done(1))

    def test_a_building_that_is_hidden_again(self):
        s = self.open(steps=[piece('Tile', 5, 27)])
        tile = s.at(5, 27)
        s.then('fog=5,27,1,1')
        self.assertEqual(s.wreck(tile), done(errors={tile: GONE}))
        s.then('reveal=5,27,1,1')
        self.assertEqual(s.orders(), {})

    def test_worlds(self):
        s = self.open(steps=['reveal=64,0,76,40', 'discover=5@9', piece('Tile', 5, 27), piece('Tile', 110, 15), piece('Tile', 111, 15)])
        away, = s.ask('inspect_cell', cells=[[110, 15]], world=2, filters=['buildings'])['buildings']
        self.assertEqual(s.wreck(x=0, y=27, w=200, h=-30, filters=['buildings'])['marked'] > 0, True)
        self.assertEqual([r for r in s.list(world=2) if r['action'] == 'deconstruct'], [], 'only the world of the map')
        self.assertEqual(s.wreck(away['id'], s.at(5, 27), priority=8), done(1, 1), 'IDs lead to every world')
        self.assertEqual(s.wreck(x=111, y=15, world=2), done(1))
        self.assertEqual({(r['x'], r['priority']) for r in s.list(world=2) if r['action'] == 'deconstruct'}, {(110, 8), (111, 5)})
        self.assertEqual(s.saved()['world'], 1)
        for bad in 0, 9, 10000, -1, HUGE:
            self.assertEqual(s.call('deconstruct', dict(x=1, y=3, world=bad)), (True, dict(error='World unavailable')), bad)

    # ---- how the game side works

    def test_long_calls_take_several_frames(self):
        steps = [piece('Tile', x, y) for x in range(15) for y in range(25, 31)]
        quick, slow = self.open(steps=steps), self.open(steps=[*steps, 'slow=0.01'])
        self.assertEqual(quick.wreck(x=0, y=25, w=15, h=6), done(90))
        self.assertLess(quick.frames(), 3)
        self.assertEqual(slow.wreck(x=0, y=25, w=15, h=6), done(90))
        self.assertGreater(slow.frames(), 10)

    def test_faults(self):
        for step in 'blocked=not paused', 'instant=on':
            s = self.open(steps=[piece('Tile', 5, 27), step])
            self.assertEqual(s.call('deconstruct', dict(x=5, y=27)), (True, FAILED))
            self.assertFalse(s.fault['began'])
            self.assertEqual(s.orders(), {})
        s = self.open(steps=[piece('Tile', 5, 27), piece('Tile', 6, 27), 'jams=1'])
        self.assertEqual(s.call('deconstruct', dict(x=5, y=27, w=2)), (True, FAILED))
        self.assertTrue(s.fault['began'], 'so Host.cs ends the run')

    # ---- the tool

    def test_invalid_requests(self):
        s = self.open(steps=[piece('Tile', 5, 27)])
        s.list()
        s.asked.clear()
        for given in ({}, dict(x=1), dict(y=1), dict(w=2, h=2), dict(filters=['buildings']), dict(priority=5), dict(world=1), dict(x='1', y=1), dict(x=1.0, y=1), dict(x=True, y=1), dict(x=1, y=1, w=1.5), dict(x=1, y=1, h=None),
                      dict(x=1, y=1, world='1'), dict(x=1, y=1, filters=[]), dict(x=1, y=1, filters='buildings'), dict(x=1, y=1, filters=['Buildings']), dict(x=1, y=1, filters=['buildings', 'plants']), dict(x=1, y=1, filters=None),
                      dict(x=1, y=1, filters=[1]), dict(x=1, y=1, filters=[['buildings']]), dict(x=1, y=1, priority=0), dict(x=1, y=1, priority=10), dict(x=1, y=1, priority='5'), dict(x=1, y=1, priority=True), dict(x=1, y=1, priority=None),
                      dict(ids=[]), dict(ids=5), dict(ids=None), dict(ids=['5']), dict(ids=[1.0]), dict(ids=[True]), dict(ids=[1], priority=0), dict(ids=[1], priority='high'), dict(ids=[1], x=5, y=5), dict(ids=[1], w=1), dict(ids=[1], world=1),
                      dict(ids=[1], filters=['buildings']), dict(ids=[], x=5, y=5), dict(x=1, y=1, type='Tile'), dict(id=1), [], 'x'):
            bad, body = s.call('deconstruct', given)
            self.assertTrue(bad, given)
            self.assertEqual(set(body), {'error'})
            self.assertNotEqual(body, FAILED, given)
        self.assertIn('Tiles are in buildings', s.call('deconstruct', dict(x=1, y=1, filters=['tiles']))[1]['error'])
        self.assertEqual(s.asked, [])

    def test_the_calls_are_what_the_controller_takes(self):
        source = (test_run.HERE.parent / 'game/Controller.cs').read_text(encoding='utf-8')
        parts = {n: re.search(rf'const string {n}="(.*?)";', source)[1] for n in ('Layer', 'Thing')}
        self.assertEqual(parts['Layer'], f'({"|".join(deconstruct.FILTERS[:4])}|conveyors|automation|background)')

        def form(name):
            text = re.search(rf'{{"{name}",new\[\]{{"deconstruct\.",(@".*?")}}}}', source)[1]
            return re.sub(r'"\+(\w+)\+@?"', lambda m: parts[m[1]], text)[2:-1].removeprefix(r'\A').removesuffix(r'\z')
        area, ids = form('deconstruct_area'), form('deconstruct_ids')
        for given in dict(x=0, y=0), dict(x=-HUGE, y=HUGE, w=3 * HUGE, h=-3 * HUGE, filters=deconstruct.FILTERS[::-1], priority='!'), dict(x=5, y=5, w=0, world=9999, filters=['background', 'background']):
            self.assertRegex(deconstruct.call(deconstruct.settle(given), 1, {}), rf'\A{area}\Z')
        self.assertEqual(deconstruct.call(deconstruct.settle({"x": 100, "y": 98, "w": 10, "h": 3, "filters": ["liquid_pipes", "power_wires"]}), 1, {}), 'deconstruct_area|1|100|98|109|100|power_wires,liquid_pipes|5')
        self.assertRegex(deconstruct.call(deconstruct.settle(dict(ids=[3, 1, 2, 9], priority=9)), 1, {'o123': 1, 'o-5g2:h:77': 2, 'o9': 3}), rf'\A{ids}\Z')
        for line in 'deconstruct_area|1|1|1|1|1||5', 'deconstruct_area|1|1|1|1|1|-', 'deconstruct_area|1|1|1|1|1|tiles|5', 'deconstruct_area|1|1|1|1|1|-|0', 'deconstruct_ids||5', 'deconstruct_ids|o1', 'deconstruct_ids|o1;|5', 'deconstruct_ids|o1|10':
            self.assertNotRegex(line, rf'\A({area}|{ids})\Z')

    def test_the_game_answers_something_else(self):
        wanted, known = dict(ids=[1, 2]), dict(o1=1, o2=2)
        good = dict(marked=1, already_marked=0, not_deconstructable=0, refused=[['o2', GONE]], faults=[])
        self.assertEqual(deconstruct.render(wanted, good, known), done(1, errors=dict(fields=['id', 'reason'], rows=[[2, GONE]])))
        for change in dict(marked=2), dict(marked=-1), dict(refused=[]), dict(refused=[['o2', FIXED]]), dict(refused=[['o2', 'why']]), dict(not_deconstructable=1):
            with self.assertRaises(ValueError):
                deconstruct.render(wanted, dict(good, **change), known)
        self.assertEqual(deconstruct.render(dict(area=[]), dict(good, refused=[], faults=['Doors: Exception']), {}), dict(done(1), incomplete=True))

    def test_in_a_script(self):
        s = self.open(steps=[piece('Tile', 5, 27), piece('Tile', 6, 27)])
        s.list()
        ok, text = s.server.inner('deconstruct', dict(x=5))
        self.assertEqual((ok, json.loads(text)), (False, dict(error='Give x and y for a rectangle, or ids.')))
        bad, body = s.call('run_script', dict(code='''
first = deconstruct(x=5, y=27, w=2, priority=6)
again = deconstruct(x=5, y=27, w=2)
stale = deconstruct(ids=[999])
gone = cancel(x=5, y=27, w=2, actions=["deconstruct"])
raise ValueError([first["marked"], again["already_marked"], stale["errors"]["rows"], gone["cancelled"]])'''))
        self.assertEqual((bad, body['message'], body['completed']), (True, "[2, 2, [[999, 'object_unavailable']], 2]", dict(deconstruct=1, cancel=1)), 'a call that marked nothing changed nothing')

    def test_tool_description(self):
        tool, = [t for t in self.open().server.session.tools if t['name'] == 'deconstruct']
        self.assertEqual(tool, deconstruct.TOOL)
        self.assertEqual((set(tool['inputSchema']['properties']), tool['inputSchema']['additionalProperties']), ({'x', 'y', 'w', 'h', 'world', 'filters', 'ids', 'priority'}, False))
        for word in [*deconstruct.REASONS, *deconstruct.FILTERS, *deconstruct.COUNTS, 'errors', 'incomplete', 'cancel']:
            self.assertIn(word, tool['description'])

    def test_profiles(self):
        new, old = (config.resolve('five-cots', dict(profile=p))['profile'] for p in ('map-v1', 'baseline-v1'))
        self.assertIn('deconstruct', new['tools'])
        self.assertLessEqual({'deconstruct_area', 'deconstruct_ids'}, set(new['calls']))
        self.assertIn('deconstruct', new['bridge'].split('+'))
        self.assertEqual(('deconstruct' in old['tools'], 'deconstruct_area' in old['calls'], old['bridge']), (False, False, 'run-calls/1'))
        self.assertNotIn('deconstruct', [t['name'] for t in server.TOOLS])


class RunnerTest(test_run.RunTest):
    test_trial = test_limits_and_early_ends = None      # these belong to test_run

    def test_deconstruct_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out = self.attend('trial', 'deconstruct', '--set', 'profile=map-v1')
        self.assertIsNone(out['stopped'], out['stopped'])
        self.assertEqual([c['tool'] for c in out['toolCalls']], ['deconstruct'] * 6 + ['run_script', 'wait', 'get_sandstone', 'submit'])
        said = [json.loads(c['result'][0]) for c in out['toolCalls'][:7]]
        self.assertEqual(said[:3], [done(1), done(0, 1), done(errors=dict(fields=['id', 'reason'], rows=[[9999, GONE]]))])
        self.assertEqual(said[3], dict(error='World unavailable'))
        self.assertTrue('either' in said[4]['error'] and 'no filter tiles' in said[5]['error'], said[4:6])
        self.assertEqual(said[6], [done(1), done(0, 1)])
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('deconstruct_area|1|100|-1|103|210|buildings,power_wires|!', log)


if __name__ == '__main__':
    unittest.main()
