"""advance and get_events of map-v1 offline: the real server on game/AdvanceWatch.cs and Endings.cs, compiled with the stand-ins of stub/, then the whole runner. ONI is not touched.

In the stand-in game (stub/Advance.cs) time runs in ticks of one second, and the tests say what happens between them. It calls what Mod.cs calls, in the order that was traced in the
installed game. That the methods of the installed game are still like that is checked by game/contract.ps1. Whether a real night has these events needs a live run.
"""
import base64
import json
import unittest

import test_run
from test_move import Moves, ore, walker
from test_orders import MARKS
from test_reader import build

import advance          # noqa: E402  from agent/, which test_run added
import codex            # noqa: E402
import events           # noqa: E402

LEFT = 60_000
FAILED = dict(error='The game failed. It is unknown how much time has passed.')
RESEARCH = 'Research Complete'


class Nights(Moves):
    """World 1 of test_cancel.py. The first advance starts at second 125.9 of cycle 1."""
    left = LEFT

    def answer(self, line):
        if line.startswith('get_status|'):
            self.asked.append(line)
            _, world, sections = line.split('|')
            file = f'colony.{len(self.asked) + 1}'
            (self.folder / file).write_text(json.dumps(self.step(f'{world}:{sections}')), encoding='utf-8')
            return file
        if not line.startswith('advance|'):
            return super().answer(line)
        self.asked.append(line)
        number, seen = len(self.asked) + 1, self.step(line)
        if seen == 'armed':
            self.steps += self.night
            seen = self.step('woke=')
        if 'fault' in seen:
            self.fault = seen
            return 'Error'
        self.left = round(self.left - seen.get('elapsed', 0), 2)
        (self.folder / f'advance.{number}').write_text(json.dumps(seen), encoding='utf-8')
        return f'advance.{number}|{self.left}'

    def advance(self, seconds, *night, **given):
        """The answer. night: what happens, with run=<n> for the seconds between"""
        self.night = [*night, f'run={seconds}']
        bad, body = self.call('advance', dict(given, seconds=seconds))
        assert not bad and list(body)[:4] == ['elapsed', 'reason', 'time', 'remaining_seconds'], body
        assert list(body['time']) == ['cycle', 'seconds', 'is_night'] and body['remaining_seconds'] == self.left, body
        assert ('interrupts' in body) == (body['reason'] == 'interrupted') and body['reason'] in ('interrupted', 'completed') and body.get('interrupts') != [], body
        assert self.look_at('pauses=') == [1, None], 'paused once, and nothing is armed'
        self.body = body
        return body

    def woken(self, seconds, *night, **given):
        """(elapsed, the interrupts)"""
        body = self.advance(seconds, *night, **given)
        return body['elapsed'], body.get('interrupts', [])

    def refuses(self, **given):
        self.night = ['run=1']
        bad, body = self.call('advance', given)
        assert bad and body.pop('message', None), body
        return body

    def events(self, **given):
        """The rows without the time"""
        bad, body = self.call('get_events', given)
        assert not bad and set(body) <= {'events', 'incomplete'}, body
        self.incomplete = body.get('incomplete', False)
        if 'events' not in body:
            return []
        assert body['events']['fields'] == events.FIELDS and body['events']['rows'], body
        self.times = [(r[0], r[1]) for r in body['events']['rows']]
        return [tuple(r[2:]) for r in body['events']['rows']]

    def orders(self):
        """The orders by action and target, without the second set of things at 28 and 29"""
        return {(r['action'], r['target']): r['id'] for r in self.list() if r['x'] not in (28, 29)}

    def tile(self, action, x, y):
        one, = [r['id'] for r in self.list(actions=[action]) if (r['x'], r['y']) == (x, y)]
        return one


def alert(severity, title, world=None, key=None):
    return dict(type='alert', severity=severity, title=title, world=world, id=key)


def resolved(completed=(), cancelled=()):
    return [dict(type='orders_resolved', completed=[*completed], cancelled=[*cancelled])]


class AdvanceTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.run_reader = staticmethod(build())

    def open(self, *known, **more):
        s = Nights(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- time

    def test_a_quiet_time(self):
        s = self.open()
        self.assertEqual(s.advance(120), dict(elapsed=120, reason='completed', time=dict(cycle=1, seconds=245, is_night=False), remaining_seconds=LEFT - 120))
        self.assertEqual(s.advance(400)['time'], dict(cycle=2, seconds=45, is_night=False))
        self.assertEqual(s.advance(1)['remaining_seconds'], LEFT - 521)
        self.assertEqual(s.events(), [])

    def test_the_request_to_the_game(self):
        """No cap for one call but the size of a number. The controller cuts it to what remains."""
        def asked(**given):
            verb, seconds, text = advance.call(advance.settle(given), {'o7:b1': 42, 'o8': 57}).split('|')
            self.assertEqual(verb, 'advance')
            return int(seconds), json.loads(base64.urlsafe_b64decode(text + '=' * (-len(text) % 4)))
        base = dict(severities=['critical'], titles=[], events=['duplicant_death'], stress=None, orders=None)
        self.assertEqual(asked(seconds=120), (120, base))
        self.assertEqual(asked(seconds=10 ** 30), (999_999, base))
        self.assertEqual(asked(seconds=5, interrupts=[]), (5, dict(base, severities=[], events=[])))
        self.assertEqual(asked(seconds=5, interrupts=['bad', 'Building broken', 'bad', 'dupe_idle', 'info'], stress_above=0, orders=dict(any=[42, 9, 42])),
                         (5, dict(severities=['bad', 'info'], titles=['Building broken'], events=['dupe_idle'], stress=0, orders=dict(mode='any', keys=['o7:b1', 'none:9']))))
        self.assertEqual(asked(seconds=5, orders='all')[1]['orders'], dict(mode='everything'))
        self.assertEqual(asked(seconds=5, orders=dict(all=[57]))[1]['orders'], dict(mode='all', keys=['o8']))

    def test_wrong_requests(self):
        s = self.open(steps=['plan=Bench,5,25'])
        s.orders()
        s.advance(2, 'print=ready', interrupts=[])
        before, state, asked = s.events(), s.saved(), list(s.asked)
        for given in ({}, dict(seconds=0), dict(seconds=-5), dict(seconds=1.5), dict(seconds=2.0), dict(seconds='5'), dict(seconds=True), dict(seconds=None), dict(interrupts=[]), dict(seconds=5, until=3), dict(seconds=5, interrupts=None),
                      dict(seconds=5, interrupts='critical'), dict(seconds=5, interrupts=[5]), dict(seconds=5, stress_above=-1), dict(seconds=5, stress_above=100.1), dict(seconds=5, stress_above=None), dict(seconds=5, stress_above=True),
                      dict(seconds=5, stress_above='50'), dict(seconds=5, stress_above=float('nan')), *(dict(seconds=5, orders=o) for o in (None, [], {}, 'any', [1], dict(any=[]), dict(any=None), dict(any=[0]), dict(any=[-1]), dict(any=['1']), dict(any=[True]), dict(any=[1.0]),
                                                                                                                                               dict(any=[1], all=[1]), dict(some=[1]), dict(all='all')))):
            with self.subTest(given):
                self.assertEqual(s.refuses(**given), dict(error='invalid_parameter'))
        bad, body = s.call('advance', [])
        self.assertEqual((bad, body['error']), (True, 'invalid_parameter'))
        self.assertEqual((s.asked, s.saved()), (asked, state), 'nobody asked the game')
        self.assertEqual(s.events(), before)

    def test_wait_is_no_tool(self):
        """It is that of baseline-v1 only."""
        s = self.open()
        reply = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='wait', arguments=dict(seconds=5))))
        self.assertTrue('error' in reply or reply['result']['isError'], reply)
        names = [t['name'] for t in s.server.session.tools]
        self.assertEqual([n in names for n in ('wait', 'advance', 'get_events', 'batch')], [False, True, True, True])
        self.assertEqual(s.asked, [])

    # ---- which interrupts

    def test_omitted_and_empty_interrupts(self):
        """Critical alerts and deaths by default. A list takes their place, also an empty one."""
        night = ['run=2', 'note=Flooded,Bad,-', 'run=1', 'note=Starving,DuplicantThreatening,-,lasting', 'run=2', 'dies=Mae,Drowned', 'run=3', 'note=Dig,BadMinor,-', 'run=1', 'note=Joy,Good,-']
        for given, elapsed, what in (({}, 4, ['Starving']), (dict(interrupts=['critical', 'duplicant_death']), 4, ['Starving']), (dict(interrupts=[]), 60, []), (dict(interrupts=['bad']), 3, ['Flooded']),
                                     (dict(interrupts=['minor']), 9, ['Dig']), (dict(interrupts=['info']), 10, ['Joy']), (dict(interrupts=['duplicant_death']), 6, ['Mae']), (dict(interrupts=['info', 'minor', 'bad']), 3, ['Flooded'])):
            with self.subTest(given):
                s = self.open(steps=[walker('Mae', 3, 25)])
                got = s.woken(60, *night, **given)
                self.assertEqual((got[0], [i.get('title') or i['name'] for i in got[1]]), (elapsed, what))
                self.assertEqual(s.body['reason'], 'interrupted' if what else 'completed')

    def test_names(self):
        self.assertEqual(advance.settle(dict(seconds=1))['interrupts'], ['critical', 'duplicant_death'])
        self.assertEqual(advance.settle(dict(seconds=1, interrupts=[' CRITICAL', 'dupe_idle', 'building  broken']))['interrupts'], ['critical', 'dupe_idle', 'Building broken'])
        s = self.open()
        self.assertEqual(s.refuses(seconds=5, interrupts=['critical', 'sleepy', 'Building broke', 'sleepy', 'x' * 200]), dict(error='unknown_interrupts', interrupts=['sleepy', 'Building broke', 'x' * 80]))
        self.assertEqual(s.asked, [])
        for name in [*advance.SEVERITIES, *advance.EVENTS, *advance.ALERTS]:
            self.assertIn(name, advance.DESCRIPTION)

    def test_a_single_alert_by_title(self):
        title, other = 'Building broken', 'Building entombment'
        night = 'run=1', f'note={other},Bad,-', 'run=1', f'note=<b>{title}</b>,Bad,-'
        self.assertEqual(self.open().woken(30, *night, interrupts=[title]), (3, [alert('bad', title)]), 'without markup')
        self.assertEqual(self.open().woken(30, *night, interrupts=[title, 'bad', other, 'critical'])[0], 2)

    def test_everything_of_the_first_tick(self):
        """All that applies in the tick that ends it, each occurrence once, and no more ticks to look for others."""
        title = 'Building broken'
        s = self.open(steps=[walker('Mae', 3, 25), walker('Bo', 4, 25), 'vitals=Mae,10,90,1', 'vitals=Bo,10,90,1', 'plan=Bench,5,25', 'plan=Rack,6,25', 'alarm=Bell,8,27,pause'])
        bench, mae, bo = s.orders()['build', 'Bench'], s.who(3, 25)['Mae'], s.who(4, 25)['Bo']
        elapsed, got = s.woken(100, 'run=4', f'note={title},Bad,Bo', 'note=Flooded,Bad,-', 'idles=Bo', 'dies=Mae', 'builds=Bench', 'print=ready', 'vitals=Bo,70,90,1', 'signal=Bell,1', 'run=1', 'note=Late,Bad,-',
                               interrupts=['bad', title, 'dupe_idle', 'duplicant_death', 'printing_pod_available'], orders=dict(any=[bench]), stress_above=50)
        self.assertEqual(elapsed, 5)
        bell = s.cells((8, 27), filters=['buildings'])['buildings'][0]['id']
        self.assertCountEqual(got, [alert('bad', title, 1, bo), alert('bad', 'Flooded'), dict(type='dupe_idle', dupe_ids=[bo]), dict(type='duplicant_death', id=mae, name='Mae', cause=None, world=1), dict(type='printing_pod_available'),
                                    *resolved([bench]), dict(type='stress_above', dupes=[dict(id=bo, stress_pct=70)]), dict(type='automated_notifier', title='Bell', world=1, id=bell, x=8, y=27)])

    # ---- what holds already

    def test_what_holds_already(self):
        """At once, as often as it is asked for, and the last events stay."""
        s = self.open(steps=[walker('Mae', 3, 25)])
        s.advance(5, 'print=ready', interrupts=[])
        before = s.events()
        self.assertEqual(before, [('printing_pod_available', None, None, None)])
        s.then('note=Starving,DuplicantThreatening,Mae,lasting', 'idles=Mae')
        mae = s.who(3, 25)['Mae']
        for given, why in (({}, [alert('critical', 'Starving', 1, mae)]), (dict(interrupts=['dupe_idle']), [dict(type='dupe_idle', dupe_ids=[mae])]), (dict(interrupts=['printing_pod_available']), [dict(type='printing_pod_available')]),
                           (dict(interrupts=['critical', 'dupe_idle']), [alert('critical', 'Starving', 1, mae), dict(type='dupe_idle', dupe_ids=[mae])])):
            for _ in range(2):
                self.assertEqual(s.advance(50, **given), dict(elapsed=0, reason='interrupted', time=dict(cycle=1, seconds=130, is_night=False), remaining_seconds=LEFT - 5, interrupts=why))
        self.assertEqual(s.events(), before)
        self.assertEqual(s.woken(1, interrupts=[]), (1, []))
        self.assertEqual(s.events(), [], 'one quiet second replaces them')

    def test_what_happened_once_is_not_repeated(self):
        """Neither an alert that goes away by itself or with a click, nor a message."""
        s = self.open()
        for n, more in enumerate(('', ',lasting,click', ',lasting,button')):
            self.assertEqual(s.woken(9, 'run=1', f'note=Once {n},DuplicantThreatening,-{more}'), (2, [alert('critical', f'Once {n}')]))
        self.assertEqual(s.woken(9, 'run=1', 'note=Letter,Messages,-,lasting', interrupts=['info']), (2, [alert('info', 'Letter')]))
        self.assertEqual(s.woken(9, interrupts=['info', 'critical', 'duplicant_death']), (9, []))
        self.assertEqual(s.woken(9, 'run=2', 'again=Once 0,400'), (3, [alert('critical', 'Once 0')]), 'the game gives it again')

    def test_a_lasting_alert(self):
        s = self.open(steps=['note=Old,Bad,-,lasting'])
        self.assertEqual(s.woken(20, 'run=3', 'note=New,DuplicantThreatening,-,lasting', interrupts=['critical']), (4, [alert('critical', 'New')]))
        self.assertEqual(s.woken(20, interrupts=['critical'])[0], 0)
        self.assertEqual(s.woken(20, 'run=2', 'ends=New', interrupts=['duplicant_death'])[0], 20)
        self.assertEqual(s.events(), [('alert_cleared', None, None, dict(severity='critical', title='New'))])
        self.assertEqual(s.woken(20, interrupts=['critical'])[0], 20)

    def test_an_alert_on_its_way_to_the_screen(self):
        """One that is ready counts, also while the picture does not show it yet. One that waits for its delay does not."""
        s = self.open()
        self.assertEqual(s.woken(9, 'run=1', 'note=Soon,DuplicantThreatening,-,pending')[0], 2)
        self.assertEqual(s.woken(9, 'run=1', 'note=Later,DuplicantThreatening,-,late', 'run=3', 'ready=Later')[0], 5)
        self.assertEqual([r[3]['title'] for r in s.events()], ['Later'])

    # ---- duplicants

    def test_stress(self):
        """The same whole number as in get_status, and only more than asked for"""
        s = self.open(steps=[walker('Mae', 3, 25), walker('Bo', 4, 25), 'vitals=Mae,65,90,1', 'vitals=Bo,51.4,90,1'])
        mae, bo = s.who(3, 25)['Mae'], s.who(4, 25)['Bo']

        def high(*those):
            return [dict(type='stress_above', dupes=[dict(id=i, stress_pct=p) for i, p in those])]
        self.assertEqual(s.woken(9, stress_above=50), (0, high((mae, 65), (bo, 51))))
        self.assertEqual(s.woken(9, stress_above=51), (0, high((mae, 65))))
        self.assertEqual(s.woken(9, stress_above=64.5, interrupts=[]), (0, high((mae, 65))))
        self.assertEqual(s.woken(9, stress_above=65), (9, []), 'exactly as much is not above')
        self.assertEqual(s.woken(9, 'run=3', 'vitals=Bo,65.6,90,1', stress_above=65, interrupts=[]), (4, high((bo, 66))))
        self.assertEqual(s.woken(9), (9, []), 'only if asked for')

    def test_idle_and_dead(self):
        s = self.open(steps=[walker('Mae', 3, 25), walker('Bo', 4, 25)])
        mae, bo = s.who(3, 25)['Mae'], s.who(4, 25)['Bo']
        self.assertEqual(s.woken(9, 'run=2', 'idles=Mae', 'busy=Mae', 'run=2', 'idles=Bo', 'idles=Mae', interrupts=['dupe_idle']), (5, [dict(type='dupe_idle', dupe_ids=[mae, bo])]))
        s.then('busy=Mae', 'busy=Bo')
        self.assertEqual(s.woken(9, 'run=2', 'dies=Mae,<b>Suffocation</b>'), (3, [dict(type='duplicant_death', id=mae, name='Mae', cause='Suffocation', world=1)]))
        self.assertEqual(s.events(), [('duplicant_death', 1, mae, dict(name='Mae', cause='Suffocation'))])
        self.assertEqual(s.woken(9), (9, []), 'told once')
        self.assertEqual(s.woken(9, 'run=2', 'dies=Bo'), (3, [dict(type='duplicant_death', id=bo, name='Bo', cause=None, world=1)]))
        self.assertEqual(s.events(), [('duplicant_death', 1, bo, dict(name='Bo'))])

    def test_the_event_stands_for_the_alert(self):
        """The one with the name in it. If only the alert was asked for, that is what wakes."""
        self.assertIn(RESEARCH, advance.ALERTS)
        for given, kind in (['research_completed'], 'research_completed'), ([RESEARCH], 'alert'), (['info'], 'alert'), ([RESEARCH, 'research_completed', 'info'], 'research_completed'):
            with self.subTest(given):
                s = self.open(steps=['tech=Meal Preparation,.5'])
                got = s.woken(9, 'run=1', 'study=', f'note={RESEARCH},Good,-,click', interrupts=given)
                self.assertEqual((got[0], [i['type'] for i in got[1]]), (2, [kind]))
                self.assertEqual(s.events(), [('research_completed', None, None, dict(name='Meal Preparation'))])
        self.assertEqual(s.body['interrupts'], [dict(type='research_completed', name='Meal Preparation')])

    # ---- orders

    def test_any_and_all(self):
        steps = ['plan=Bench,5,25', 'plan=Rack,6,25', 'dig=7,5', 'dig=8,5']
        night = 'run=1', 'dugup=8,5', 'run=2', 'builds=Bench', 'run=1', 'dugout=7,5', 'run=1', 'builds=Rack'
        s = self.open(steps=steps)
        o = {(r['x'], r['y']): r['id'] for r in s.list()}
        bench, rack, seven, eight = (o[at] for at in ((5, 25), (6, 25), (7, 5), (8, 5)))
        self.assertEqual(s.woken(30, *night, interrupts=[], orders=dict(any=[bench, seven, bench])), (4, resolved([bench])))
        for ids, elapsed, why in ([rack, bench, eight, seven], 6, resolved([rack, bench, eight], [seven])), ([seven, bench], 5, resolved([bench], [seven])), ([eight], 2, resolved([eight])):
            with self.subTest(ids):
                s = self.open(steps=steps)
                s.list()
                self.assertEqual(s.woken(30, *night, interrupts=[], orders=dict(all=ids)), (elapsed, why))
        s = self.open(steps=steps)
        s.list()
        self.assertEqual(s.woken(4, *night, interrupts=[], orders=dict(all=[rack, bench])), (4, []), 'time was over before')
        self.assertEqual({r[2] for r in s.events()}, {eight, bench})

    def test_every_order(self):
        """Those that there are now, wherever the player can look, and not the later ones. If there is none, all are done."""
        s = self.open(steps=['fog=0,0,64,60', 'reveal=0,25,15,6', 'plan=Bench,5,25', 'plan=Rack,6,25', 'discover=7@1', 'reveal=70,10,5,5', 'plan=Far,72,12'])
        here = [r['id'] for r in s.list()]
        self.assertEqual(len(here), 2)
        elapsed, (got,) = s.woken(30, 'run=1', 'builds=Bench', 'run=1', 'plan=Later,7,25', 'builds=Rack', 'run=1', 'builds=Far', orders='all')
        self.assertEqual((elapsed, got['cancelled'], len(got['completed']), set(here) < set(got['completed'])), (4, [], 3, True))
        far, = set(got['completed']) - set(here)
        self.assertEqual([r[1:3] for r in s.events()], [(1, here[0]), (1, here[1]), (2, far)])
        self.assertEqual(s.woken(30, 'run=1', 'builds=Later', orders='all')[0], 2)
        for _ in range(2):
            self.assertEqual(s.advance(30, orders='all', interrupts=[]), dict(elapsed=0, reason='interrupted', time=dict(cycle=1, seconds=131, is_night=False), remaining_seconds=LEFT - 6, interrupts=resolved()))
        self.assertEqual(len(s.events()), 1, 'the events before stay')

    def test_hidden_orders_are_not_waited_for(self):
        s = self.open(steps=['fog=0,0,64,60', 'reveal=0,25,15,6', 'plan=Bench,5,25', 'plan=Secret,40,25'])
        bench, = [r['id'] for r in s.list()]
        self.assertEqual(s.woken(9, 'run=1', 'builds=Secret', 'run=1', 'builds=Bench', orders='all'), (3, resolved([bench])))
        self.assertEqual([r[2] for r in s.events()], [bench])
        self.assertFalse(s.incomplete, 'and nothing says that there was more')

    def test_an_order_that_only_disappears(self):
        s = self.open(steps=['plan=Bench,5,25', 'dig=7,5'])
        ids = [s.tile('build', 5, 25), s.tile('dig', 7, 5)]
        self.assertEqual(s.woken(20, 'run=2', 'gone=Bench', 'undig=7,5', interrupts=[], orders=dict(any=ids)), (20, []))
        self.assertEqual(s.events(), [])
        self.assertEqual(s.refuses(seconds=5, orders=dict(any=ids)), dict(error='invalid_orders', errors=dict(fields=['id', 'error'], rows=[[i, 'object_unavailable'] for i in ids])))

    def test_orders_that_cannot_be_waited_for(self):
        s = self.open('Door', steps=['plan=Bench,5,25', 'ripe=Crop', 'plan=Rack,6,25', 'plan=Secret,40,25'])
        bench, rack = s.tile('build', 5, 25), s.tile('build', 6, 25)
        s.advance(3, 'run=1', 'builds=Rack')
        before, state = s.events(), s.saved()
        for mode in 'any', 'all':
            self.assertEqual(s.refuses(seconds=5, orders={mode: [9999, bench, s.id['Door'], rack]}),
                             dict(error='invalid_orders', errors=dict(fields=['id', 'error'], rows=[[9999, 'object_unavailable'], [s.id['Door'], 'not_an_order'], [rack, 'object_unavailable']])), mode)
        self.assertEqual((s.saved(), s.events(), s.look_at('pauses=')), (state, before, [1, None]), 'nothing has changed')

    def test_an_order_that_gets_out_of_sight(self):
        s = self.open(steps=['plan=Bench,5,25'])
        bench = s.tile('build', 5, 25)
        s.then('fog=5,25,1,1')
        self.assertEqual(s.refuses(seconds=5, orders=dict(all=[bench]))['errors']['rows'], [[bench, 'object_unavailable']])

    def test_an_incomplete_list_of_orders(self):
        s = self.open()
        s.advance(2, 'print=ready', interrupts=[])
        before = s.events()
        answer, s.server.mail.ask = s.server.mail.ask, None

        def gap(line):
            (s.folder / 'advance.99').write_text(json.dumps(dict(incomplete=['Door'])))
            return 'advance.99|5'
        s.server.mail.ask = gap
        self.assertEqual(s.refuses(seconds=5, orders='all'), dict(error='orders_incomplete'))
        s.server.mail.ask = answer
        self.assertEqual(s.events(), before)

    def test_how_orders_end(self):
        """Every kind, done and taken back"""
        extra = [ore('Lump', 5, 27), ore('Brick', 6, 27), 'haul=Brick,9,28', 'plan=Bench,5,25', 'dig=7,5', 'mop=8,25', 'ripe=Crop', 'harvest=Crop', *(f'mark={a},{n}' for a, n in MARKS)]
        both = [('deconstruct', 'Door', 'Deconstructable'), ('uproot', 'Buried Muckroot', 'Uprootable'), ('harvest', 'Crop', 'Harvestable'), ('wrangle', 'Stone Hatch', 'Capturable'), ('disinfect', 'Door', 'Disinfectable'),
                ('empty_pipe', 'Liquid Pipe', 'EmptyConduitWorkable'), ('empty_pipe', 'Long Rail', 'EmptySolidConduitWorkable')]
        cases = [(action, name, f'chore={name},{part},{how}', how == 'done') for action, name, part in both for how in ('done', 'off')]
        cases += [('sweep', 'Ore Four', 'lift=Ore Four', True), ('sweep', 'Ore Four', 'lift=Ore Four,early', True), ('sweep', 'Ore Four', 'unmarked=Ore Four', False), ('move_to', 'Brick', 'arrives=Brick', True), ('move_to', 'Brick', 'stray=Brick', False),
                  ('attack', 'Stone Hatch', 'slain=Stone Hatch', True), ('attack', 'Stone Hatch', 'let=Stone Hatch', False), ('dig', (7, 5), 'dugup=7,5', True), ('dig', (7, 5), 'dugout=7,5', False), ('mop', (8, 25), 'dry=8,25', True),
                  ('build', 'Bench', 'builds=Bench', True), ('build', 'Bench', 'voided=Bench', False)]
        for action, target, step, done in cases:
            with self.subTest(step):
                s = self.open(steps=extra)
                mine, = [r['id'] for r in s.list(actions=[action]) if target in (r['target'], (r['x'], r['y'])) and r['x'] not in (28, 29)]
                self.assertEqual(s.woken(9, 'run=1', step, interrupts=[], orders=dict(any=[mine])), (2, resolved([mine] * done, [mine] * (not done))))
                (kind, world, key, details), *others = s.events()
                self.assertEqual((kind, world, key, details['action'], others), ('order_completed' if done else 'order_cancelled', 1, mine, action, []))
                self.assertEqual('result_id' in details, step == 'builds=Bench')

    def test_a_harvest_that_nobody_ordered(self):
        """The game harvests what is ripe by itself. That is no order."""
        s = self.open(steps=['ripe=Crop'])
        self.assertNotIn(('harvest', 'Crop'), s.orders())
        self.assertEqual(s.woken(9, 'run=1', 'chore=Crop,Harvestable,done', interrupts=[]), (9, []))
        self.assertEqual(s.events(), [])

    def test_a_mop_with_too_much_water(self):
        s = self.open(steps=['mop=8,25', 'wet=8,25,200'])
        mine = s.tile('mop', 8, 25)
        self.assertEqual(s.woken(9, 'run=1', 'dry=8,25', orders=dict(all=[mine])), (2, resolved(cancelled=[mine])))

    def test_a_finished_building(self):
        """The order has its ID from before, the building a new one, and the dig that it covers is cancelled."""
        s = self.open(steps=['plan=Bench,5,9', 'dig=5,9'])
        order, dig = s.tile('build', 5, 9), s.tile('dig', 5, 9)
        last = s.saved()['last']
        s.advance(5, 'run=1', 'builds=Bench', interrupts=[])
        self.assertEqual(s.saved()['last'], last, 'no IDs for what nobody has read')
        rows = s.events()
        self.assertEqual(rows, [('order_cancelled', 1, dig, dict(action='dig')), ('order_completed', 1, order, dict(action='build', result_id=last + 1))])
        self.assertEqual(s.times, [(1, 126)] * 2)
        self.assertEqual(s.cells((5, 9), filters=['buildings'])['buildings'][0]['id'], last + 1)
        self.assertEqual(s.events(ids=[last + 1]), rows[1:])

    def test_a_building_that_fails(self):
        s = self.open(steps=['plan=Bench,5,25'])
        self.assertEqual(s.woken(5, 'run=1', 'builds=Bench,fails', orders=dict(any=[s.tile('build', 5, 25)])), (5, []))
        self.assertEqual(s.events(), [])

    def test_piles_that_merge(self):
        """The sweep of a pile that another one takes in ends with that one."""
        s = self.open(steps=[ore('Lump', 5, 27), ore('Brick', 5, 27), 'mark=sweep,Lump', 'mark=sweep,Brick'])
        o = s.orders()
        lump, brick = o['sweep', 'Lump'], o['sweep', 'Brick']
        self.assertEqual(s.woken(9, 'run=1', 'absorb=Lump,Brick', 'run=1', 'lift=Lump', interrupts=[], orders=dict(all=[lump, brick])), (3, resolved([lump, brick])))
        s = self.open(steps=[ore('Brick', 5, 27), ore('Shard', 5, 27), 'mark=sweep,Brick'])
        self.assertEqual(s.woken(9, 'run=1', 'absorb=Shard,Brick', interrupts=[], orders=dict(all=[s.orders()['sweep', 'Brick']])), (9, []), 'nobody has carried it away')

    def test_requests_of_configure(self):
        """By the end of the errand, and where the game has only the value that was asked for, by that. One that is just gone says nothing."""
        s = self.open('Valve', 'Door', 'Storage Tile', 'Switch')
        for name, setting, value in ('Valve', 'flow_rate', 5000), ('Door', 'door_state', 'open'), ('Storage Tile', 'stored_item', 'Iron Ore'), ('Switch', 'switched_on', True):
            s.set(name, **{setting: value})
        o = {t: i for (a, t), i in s.orders().items() if a == 'configure'}
        valve, door, tile, switch = (o[n] for n in ('Valve', 'Door', 'Storage Tile', 'Switch'))
        night = 'run=1', 'chore=Valve,Valve,done', 'done=Valve', 'run=1', 'chore=Door,Door,off', 'run=1', 'done=Storage Tile', 'done=Switch'
        self.assertEqual(s.woken(9, *night, interrupts=[], orders=dict(all=[valve, door, tile])), (4, resolved([valve, tile], [door])))
        self.assertEqual([(r[0], r[2], r[3]) for r in s.events()], [('order_completed', valve, dict(action='configure')), ('order_cancelled', door, dict(action='configure')), ('order_completed', tile, dict(action='configure'))])
        self.assertEqual(s.refuses(seconds=5, orders=dict(any=[switch]))['errors']['rows'], [[switch, 'object_unavailable']])

    # ---- Automated Notifiers

    def test_a_notifier_that_pauses(self):
        """Always, also with [], and it is not repeated"""
        s = self.open(steps=['alarm=Bell,8,27,pause', 'alarm=Horn,9,27'])
        got = s.woken(9, 'run=1', 'signal=Horn,1', 'run=2', 'signal=Bell,1', interrupts=[])
        bell = s.cells((8, 27), filters=['buildings'])['buildings'][0]['id']
        self.assertEqual(got, (4, [dict(type='automated_notifier', title='Bell', world=1, id=bell, x=8, y=27)]))
        self.assertNotIn('viewport_changed', s.body)
        rows = s.events(events=['automated_notifier'])
        self.assertEqual([(r[1], r[3]) for r in rows], [(1, dict(title='Horn')), (1, dict(title='Bell'))])
        self.assertEqual(rows[1][2], bell)
        self.assertEqual(s.woken(9, interrupts=[]), (9, []), 'the signal stays green')
        self.assertEqual(s.woken(9, 'run=1', 'signal=Bell,0', 'run=1', 'signal=Bell,1', interrupts=[])[0], 3)

    def test_one_occurrence_of_a_notifier(self):
        """Its notification has a severity too. Both together are one interrupt and one event."""
        s = self.open(steps=['alarm=Bell,8,27,pause', 'alarm=Horn,9,27'])
        elapsed, got = s.woken(9, 'run=1', 'signal=Bell,1', 'note=Bell,Bad,Bell,notifier,lasting', interrupts=['bad'])
        self.assertEqual((elapsed, [i['type'] for i in got]), (2, ['automated_notifier']))
        self.assertEqual([r[0] for r in s.events()], ['automated_notifier'])
        elapsed, got = s.woken(9, 'run=1', 'signal=Horn,1', 'note=Horn,Bad,Horn,notifier,lasting', interrupts=['bad'])
        self.assertEqual((elapsed, [(i['type'], i['title']) for i in got]), (2, [('automated_notifier', 'Horn')]), 'without pause its severity can wake')
        self.assertEqual(s.woken(9, interrupts=['bad'])[0], 9)

    def test_zoom_without_pause(self):
        """Time goes on, and the next map shows the place."""
        s = self.open(steps=['alarm=Bell,8,27,zoom'])
        s.call('get_map', dict(x=20, y=20, w=10, h=8))
        body = s.advance(9, 'run=1', 'signal=Bell,1', interrupts=[])
        self.assertEqual({k: body[k] for k in [*body][-4:]}, dict(viewport_changed=True, world=1, x=8, y=27))
        self.assertEqual((body['elapsed'], body['reason']), (9, 'completed'))
        view = s.call('get_map', {})[1]['viewport']
        self.assertEqual((view['w'], view['h'], view['x'] <= 8 < view['x'] + view['w'], view['y'] <= 27 < view['y'] + view['h']), (10, 8, True, True), view)

    def test_zoom_to_another_world(self):
        """That becomes the world of get_map, and the view of the one before stays."""
        s = self.open(steps=['discover=7@1', 'reveal=66,5,20,20', 'alarm=Bell,8,27,zoom', 'alarm=Far,72,12,zoom,pause'])
        first = s.call('get_map', dict(x=5, y=25, w=12, h=6))[1]['viewport']
        body = s.advance(9, 'run=1', 'signal=Bell,1', 'signal=Far,1', interrupts=[])
        self.assertEqual((body['elapsed'], body['viewport_changed'], body['world'], body['x'], body['y'], body['other_viewports']), (2, True, 2, 72, 12, [dict(world=1, x=8, y=27)]))
        self.assertEqual([(i['title'], i['world'], i['x'], i['y']) for i in body['interrupts']], [('Far', 2, 72, 12)])
        view = s.call('get_map', {})[1]['viewport']
        self.assertTrue(s.asked[-1].startswith('get_map|2|'), s.asked[-1])
        self.assertTrue(view['x'] <= 72 < view['x'] + view['w'] and view['y'] <= 12 < view['y'] + view['h'], view)
        back = s.call('get_map', dict(world=1))[1]['viewport']
        self.assertEqual((back['w'], back['h']), (first['w'], first['h']))
        s = self.open(steps=['discover=7@1', 'reveal=66,5,20,20', 'alarm=Far,72,12,zoom'])
        first = s.call('get_map', dict(x=5, y=25, w=12, h=6))[1]['viewport']
        s.advance(9, 'run=1', 'signal=Far,1', interrupts=[])
        self.assertEqual(s.call('get_map', dict(world=1))[1]['viewport'], first)

    def test_a_hidden_notifier(self):
        """It stops the game too, but nobody learns where it is, and no view moves."""
        s = self.open(steps=['alarm=Bell,40,27,zoom,pause'])
        before = s.saved()
        got = s.woken(9, 'run=1', 'signal=Bell,1', interrupts=[])
        self.assertEqual(got, (2, [dict(type='automated_notifier', title='Bell', world=None, id=None, x=None, y=None)]))
        self.assertNotIn('viewport_changed', s.body)
        self.assertEqual({k: v for k, v in s.saved().items() if k != 'events'}, {k: v for k, v in before.items() if k != 'events'})
        self.assertEqual(s.events(), [('automated_notifier', None, None, dict(title='Bell'))])

    # ---- get_events

    def test_events_before_any_time_has_passed(self):
        self.assertEqual(self.open().events(), [])

    def test_reading_events(self):
        """In order, the same every time, and an ID only for what is returned"""
        s = self.open(steps=[walker('Mae', 3, 25), 'plan=Bench,5,25', 'dig=7,5', 'tech=Meal Preparation,.5'])
        bench, dig = s.tile('build', 5, 25), s.tile('dig', 7, 5)
        s.advance(500, 'run=1', 'note=Flooded,Bad,Door,lasting', 'run=1', 'builds=Bench', 'run=1', 'ends=Flooded', 'dugup=7,5', 'run=1', 'study=', 'run=1', 'print=ready', 'run=480', 'dies=Mae', interrupts=[])
        last = s.saved()['last']
        self.assertEqual(s.events(events=['research_completed']), [('research_completed', None, None, dict(name='Meal Preparation'))])
        self.assertEqual(s.events(world=1, actions=['dig']), [('order_completed', 1, dig, dict(action='dig'))])
        self.assertEqual(s.saved()['last'], last, 'the others have none yet')
        rows = s.events()
        door, made, mae = (n for n in range(last + 1, last + 4))
        self.assertEqual(rows, [('alert_raised', 1, door, dict(severity='bad', title='Flooded')), ('order_completed', 1, bench, dict(action='build', result_id=made)), ('order_completed', 1, dig, dict(action='dig')),
                                ('alert_cleared', 1, door, dict(severity='bad', title='Flooded')), ('research_completed', None, None, dict(name='Meal Preparation')), ('printing_pod_available', None, None, None),
                                ('duplicant_death', 1, mae, dict(name='Mae'))])
        self.assertEqual(s.times[-1], (2, 10))
        self.assertEqual(s.events(), rows)
        for given, some in ((dict(events=['alert_raised', 'alert_cleared']), [0, 3]), (dict(actions=['build', 'dig']), [1, 2]), (dict(actions=['build', 'dig'], events=['order_cancelled']), []), (dict(ids=[door, made]), [0, 1, 3]),
                            (dict(ids=[bench]), [1]), (dict(ids=[bench], actions=['dig']), []), (dict(world=1), [0, 1, 2, 3, 6]), (dict(ids=[9999]), []), (dict(events=['order_completed'], actions=['build', 'dig']), [1, 2])):
            self.assertEqual(s.events(**given), [rows[n] for n in some], given)
        self.assertEqual(s.saved()['last'], last + 3)
        s.advance(1, interrupts=[])
        self.assertEqual((s.events(), s.events(ids=[bench])), ([], []))
        self.assertEqual(s.cells((5, 25), filters=['buildings'])['buildings'][0]['id'], made, 'the IDs stay')

    def test_an_alert_that_comes_and_goes(self):
        """Both rows, also with nothing in between. The end of one that goes away by itself says nothing."""
        s = self.open()
        s.advance(20, 'run=1', 'note=Flooded,Bad,-,lasting', 'note=Once,Bad,-', 'run=1', 'ends=Flooded', 'ends=Once', interrupts=[])
        self.assertEqual([(r[0], r[3]['title']) for r in s.events()], [('alert_raised', 'Flooded'), ('alert_raised', 'Once'), ('alert_cleared', 'Flooded')])

    def test_what_is_in_the_fog(self):
        """With the visibility of that moment. Neither rows nor gaps in the numbers tell of it."""
        steps = ['plan=Bench,5,25']
        secret = ['plan=Secret,40,25', 'dig=41,25', 'plan=Shown,42,25']
        s, t = self.open(steps=steps), self.open(steps=steps + secret)
        night = ['run=1', 'builds=Bench', 'run=1']
        s.tile('build', 5, 25), t.tile('build', 5, 25)
        s.advance(9, *night, interrupts=[])
        t.advance(9, 'builds=Secret', 'note=Flooded,Bad,Finished Secret', *night, 'dugup=41,25', interrupts=[])
        rows = t.events()
        self.assertEqual([r for r in rows if r[0] != 'alert_raised'], s.events())
        self.assertEqual([r[1:3] for r in rows if r[0] == 'alert_raised'], [(1, None)], 'the alert itself is on the screen, its place is not')
        self.assertFalse(t.incomplete)
        t = self.open(steps=steps + secret)
        t.advance(9, 'run=1', 'reveal=42,25,1,1', 'builds=Shown', 'fog=42,25,1,1', interrupts=[])
        self.assertEqual([r[0] for r in t.events()], ['order_completed'], 'it was seen when it happened')

    def test_wrong_filters(self):
        s = self.open()
        s.advance(5, 'print=ready', interrupts=[])
        state = s.saved()
        for given in (dict(world='1'), dict(world=True), dict(events=[]), dict(events='all'), dict(events=['order_done']), dict(events=[5]), dict(actions=[]), dict(actions=['paint']), dict(ids=[]), dict(ids=[0]), dict(ids=['1']), dict(ids=[True]), dict(limit=5),
                      dict(events=None)):
            bad, body = s.call('get_events', given)
            self.assertEqual((bad, body['error']), (True, 'invalid_parameter'), given)
        bad, body = s.call('get_events', dict(world=2))
        self.assertTrue(bad and body['error'], 'the same as for any world that cannot be viewed')
        self.assertEqual(s.saved(), state)

    def test_when_something_may_be_missing(self):
        s = self.open()
        s.advance(5, 'print=ready', interrupts=[])
        file = s.folder / s.saved()['events']
        file.write_text(json.dumps(dict(json.loads(file.read_text()), faults=['build: NullReferenceException'])))
        self.assertEqual((len(s.events()), s.incomplete), (1, True))
        self.assertEqual(s.call('get_events', dict(events=['order_completed'])), (False, dict(incomplete=True)))

    # ---- the end of time

    def test_the_game_pauses_by_itself(self):
        """That is no failure. Afterwards it is paused only once."""
        s = self.open()
        self.assertEqual(s.woken(9, 'run=1', 'halt=', interrupts=[]), (2, [dict(type='game_paused')]))

    def test_a_hold(self):
        """Time stands still in the middle, paused once, and goes on where it was. The answer has not a word about it."""
        s = self.open()
        self.assertEqual(s.woken(9, 'run=2', 'hold=on', 'run=5', 'run=5', 'hold=off', 'run=3', interrupts=[]), (9, []), 'two and one seconds, then seven more')
        s.night = []
        s.steps += [advance.call(advance.settle(dict(seconds=9, interrupts=[])), {}), 'run=2', 'hold=on', 'run=5']
        self.assertEqual(s.look_at('pauses='), [1, 'held'])
        s.steps += ['hold=off', 'run=1']
        self.assertEqual(s.look_at('pauses='), [1, 'on'])

    def test_what_happens_at_a_hold(self):
        """An interrupt of the same tick ends the advance, and one after the hold too. The end of the time comes first as well."""
        s = self.open(steps=['alarm=Bell,8,27,pause'])
        self.assertEqual(s.woken(9, 'run=1', 'hold=on', 'signal=Bell,1', 'run=1', interrupts=[])[0], 2)
        s = self.open(steps=['alarm=Bell,8,27,pause'])
        self.assertEqual(s.woken(9, 'run=1', 'hold=on', 'run=1', 'hold=off', 'run=1', 'signal=Bell,1', interrupts=[])[0], 4)
        s = self.open()
        self.assertEqual(s.woken(3, 'run=2', 'hold=on', 'run=1', interrupts=[]), (3, []))

    def test_a_clock_that_fails(self):
        s = self.open()
        s.advance(3, 'print=ready', interrupts=[])
        before = s.events()
        s.night = ['run=2', 'breaks=on', 'run=5', 'breaks=off']
        self.assertEqual(s.call('advance', dict(seconds=20)), (True, FAILED))
        self.assertEqual((s.fault['armed'], s.look_at('pauses=')), (False, [1, None]))
        self.assertEqual(s.events(), before)
        self.assertEqual(s.woken(3)[0], 3, 'the next one works')

    def test_calls_that_came_before_the_end(self):
        """They belong to the turn before. Those after it are carried out."""
        s = self.open()

        class Line:
            at = None
        s.server.arrivals = Line
        Line.at = 1.0
        self.assertFalse(s.call('get_events', {})[0])
        s.advance(2)
        asked = len(s.asked)
        for name, given in ('get_events', {}), ('dig', dict(x=7, y=5)), ('write_file', dict(path='a', content='b')), ('advance', dict(seconds=5)), ('submit', {}), ('get_cots', {}), ('batch', dict(calls=[dict(tool='get_events', args={})])):
            bad, body = s.call(name, given)
            self.assertEqual((bad, body['error']), (True, 'turn_ended'), name)
        self.assertEqual(len(s.asked), asked)
        Line.at = s.server.woke + 1
        self.assertFalse(s.call('get_events', {})[0])


class ReplyTest(unittest.TestCase):
    """agent/codex.py: which calls belong to a reply that the model made before it knew what an advance has brought"""

    def play(self, *messages):
        said = []

        class Server:
            send = staticmethod(lambda m: said.append((m['id'], m['result']['action'])))
        setup = codex.Setup('m', 'low', False, 'oni', ('advance', 'dig'), alone=('advance',))
        contest = codex.Contest(Server, codex.Limits(wall_s=9, idle_s=9, total_tokens=10 ** 6), setup, '', '')
        contest.began, contest.thread, self.total = 0, 't', 0
        for n, m in enumerate(messages):
            if m in ('usage', 'same usage'):
                self.total += 10 * (m == 'usage')
                contest._message(n, dict(method='thread/tokenUsage/updated', params=dict(tokenUsage=dict(total=dict(totalTokens=self.total, inputTokens=self.total)))))
                continue
            tool, text = m if isinstance(m, tuple) else (m, '{"accepted":1}')
            contest._message(n, dict(id=n, method='mcpServer/elicitation/request', params=dict(serverName='oni', threadId='t', mode='form', _meta=dict(codex_approval_kind='mcp_tool_call', tool_name=tool, tool_params={}))))
            if said[-1] == (n, 'accept'):
                contest._message(n, dict(method='item/completed', params=dict(item=dict(type='mcpToolCall', id=f'c{n}', server='oni', tool=tool, arguments={}, status='completed', durationMs=1, error=None, result=dict(content=[dict(text=text)])))))
        self.declined = len(contest.declined)
        return [answer == 'accept' for _, answer in said]

    def test_calls_after_an_advance(self):
        awake = ('advance', '{"elapsed":5}')
        for calls, want in ((['dig', awake, 'dig', awake, 'usage', 'dig'], [1, 1, 0, 0, 1]), (['usage', 'dig', awake, 'dig', 'usage', 'dig', awake, 'usage', 'dig'], [1, 1, 0, 1, 1, 1]), ([awake, 'same usage', 'dig', 'usage', 'dig'], [1, 0, 1]),
                            ([('advance', '{"error":"invalid_orders"}'), 'dig'], [1, 1])):
            with self.subTest(calls):
                self.assertEqual(self.play(*calls), [bool(w) for w in want])
                self.assertEqual(self.declined, want.count(0))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def play(self, scenario, *more):
        out = self.attend('trial', scenario, '--config', 'map-v1', *more)
        self.assertIsNone(out['stopped'], out['stopped'])
        self.commands = (self.folder / 'commands.log').read_text().split('\n')[2:-2]        # without the load, the warm-up and the save
        return out, [json.loads(c['result'][0]) if c['result'] and c['result'][0][:1] in '{[' else c['result'] and c['result'][0] for c in out['toolCalls']]

    def test_a_night_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        out, said = self.play('night')
        tools = [c['tool'] for c in out['toolCalls']]
        self.assertEqual(said[0], {})
        now = said[1]['remaining_seconds']
        self.assertEqual({k: said[1][k] for k in ('elapsed', 'reason', 'interrupts')}, dict(elapsed=0, reason='interrupted', interrupts=[dict(type='dupe_idle', dupe_ids=[1])]))
        self.assertEqual((said[2], now), ({}, 300))
        self.assertEqual([s['error'] for s in said[3:6]], ['invalid_orders', 'invalid_parameter', 'unknown_interrupts'])
        self.assertEqual([(c['tool'], c['arguments']) for c in out['declined']], [('dig', dict(x=103, y=206)), ('get_events', {})], 'made before the model knew what the advance has brought')
        self.assertEqual((tools[7], said[7]), ('advance', json.loads(test_run.SLEPT)))
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertNotIn('dig_area', log)
        rows = [s['events']['rows'] for s in said if isinstance(s, dict) and 'events' in s]
        self.assertEqual([r[2] for r in rows[0]], ['order_completed', 'alert_raised'])
        self.assertEqual(rows[1:], [rows[0][:1]] * 2, 'an advance that returned at once leaves them')
        self.assertEqual(self.commands, ['advance 30 3 Standard'], 'time ran once')
        self.assertTrue(out['submitted'] and not out['expired'])

    def test_the_rehearsal_of_this_profile(self):
        """The scripted player of the baseline, with advance in the place of wait"""
        self.attend('rehearse', 'good', '--config', 'map-v1')
        log = (self.folder / 'scripted.log').read_text(encoding='utf-8')
        self.assertNotIn('FAIL', log)
        self.assertIn('ok    the cot was built', log)
        self.assertIn('completed=1', self.text)

    def test_a_batch_through_the_runner(self):
        out, said = self.play('batch')
        self.assertEqual({k: v for k, v in said[0].items() if k != 'message'}, dict(error='not_available_in_batch', call=2, tool='advance'))
        done = said[1]
        self.assertEqual((done['succeeded'], done['failed'], len(done['results']), list(done)), (6, 1, 7, ['succeeded', 'failed', 'results']))
        self.assertEqual((done['results'][0]['marked'], done['results'][4]['marked'], done['results'][3], done['results'][6]), (1, 0, 'Success', 620), 'the second dig finds the first, which the refused batch has not done')
        self.assertIn('error', done['results'][2])
        self.assertIn('Größe "|"', json.dumps(done['results'][5], ensure_ascii=False).replace('\\"', '"'))
        self.assertEqual([r[0] for r in said[3]['files']['rows']], ['notes/a.txt'])
        log = [line.split('|')[2] for line in (self.folder / 'calls.log').read_text(encoding='utf-8-sig').splitlines()]
        self.assertEqual(log, ['dig_area', 'get_map', 'build_cot', 'dig_area', 'get_sandstone', 'advance', 'submit'])

    def test_waking_and_the_end_of_time(self):
        out, said = self.play('wakes')
        self.assertEqual([(s['reason'], s.get('interrupts', [{}])[0].get('title')) for s in said[:1]], [('interrupted', 'Größe "|" €')])
        self.assertTrue(20 <= said[0]['elapsed'] < 31, said[0])
        self.assertTrue(said[0]['remaining_seconds'] < 281)
        out, said = self.play('expires')
        self.assertEqual((out['submitted'], out['expired'], [c['status'] for c in out['toolCalls']]), (False, True, ['completed', 'failed']), out['toolCalls'])
        self.assertEqual((said[0]['reason'], said[0]['remaining_seconds']), ('completed', 0))
        self.assertAlmostEqual(said[0]['elapsed'], 300, delta=.1)
        self.assertIn('ended=the simulation budget ran out', self.text)

    def test_a_death_and_long_stretches(self):
        """The run goes on with one duplicant less, and one advance can be longer than what the bridge can do at once."""
        out, said = self.play('death')
        self.assertEqual((said[0]['interrupts'][0]['type'], said[0]['interrupts'][0]['name'], said[1], said[2]['reason']), ('duplicant_death', 'Größe', '820', 'completed'))
        self.assertTrue(out['submitted'])
        out, said = self.play('stretches', '--set', 'game_seconds=1300')
        self.assertEqual((said[0]['reason'], round(said[0]['elapsed'])), ('completed', 1250))
        self.assertEqual([c.split()[1] for c in self.commands][:2], ['600', '600'])
        self.assertEqual(len([line for line in (self.folder / 'calls.log').read_text(encoding='utf-8-sig').splitlines() if '|advance|' in line]), 1, 'one call')


if __name__ == '__main__':
    unittest.main()
