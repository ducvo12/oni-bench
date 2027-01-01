"""What the operator can see and do beside an attempt: the pictures of the colony, the saves before an advance and the wait before it (game/WorldReader.cs, Checkpoint.cs and Watcher.cs),
app/viewer.py and the Run Viewer. The first two are compiled with the stand-in game of stub/, and whole attempts run with the stand-ins of test_app.py. ONI, accounts and models are not touched.

How long the real game takes for a picture or a save, and whether it can load such a save, needs a live run.
"""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

import test_app         # sets the stand-ins and the paths
import test_run
from test_app import NIGHT, Program, SHOTS, browser, desk, history, service
from test_reader import build
import nights
import map_boards       # noqa: E402  from agent/
import scored           # noqa: E402
import viewer           # noqa: E402  from app/

VIEW = '1,18,8,16,18'


class SnapshotTest(unittest.TestCase):
    """The picture that the helper makes"""

    @classmethod
    def setUpClass(cls):
        cls.run_reader = staticmethod(build())

    def picture(self, how, *steps):
        code, lines = self.run_reader(how, *steps, 'snapshot=')
        self.assertEqual(code, 0, lines)
        return json.loads(lines[-1])

    def test_what_the_fog_hides_is_kept_apart(self):
        """The view with the fog is the same whatever the fog hides, and the whole world is there as well."""
        seen, hidden = self.picture('seen'), self.picture('hidden')
        one, two = seen['worlds'][0], hidden['worlds'][0]
        self.assertEqual((one['seen'], one['objects']), (two['seen'], two['objects']))
        for name in 'built', 'air', 'element', 'kg', 'temperature', 'light', 'decor', 'room':
            shown = [[v if s == '1' else None for v, s in zip(w[name], w['seen'])] for w in (one, two)]
            if name == 'element':
                shown = [[None if v is None or v < 0 else w['palette'][v] for v in cells] for w, cells in zip((one, two), shown)]
            self.assertEqual(*shown, name)
        self.assertNotEqual(one['hidden'], two['hidden'])
        self.assertIn('0', one['seen'])
        self.assertTrue(all(e >= 0 for e, s in zip(one['element'], one['seen']) if s == '0'), 'the terrain in the fog is there too')
        # What lies on both sides is there twice, once as the player sees it and once whole.
        bridge = [[o['rect'] for o in part if o['type'] == 'Wire Bridge' and o['kind'] == 'building' and o['rect'][0] == 28] for part in ([two['objects'][i] for i in two['gone']], two['hidden'])]
        self.assertEqual(bridge, [[[28, 16, 2, 1]], [[28, 16, 3, 1]]])

    def test_the_agent_notices_nothing(self):
        """No number, no view, no alert: every answer after a picture is what it would have been without it."""
        steps = VIEW, 'get_orders|1', 'get_orders|1', 'panels', 'get_orders|1', VIEW
        plain = self.run_reader('hidden', *steps)[1]
        with_pictures = self.run_reader('hidden', *[s for step in steps for s in ('snapshot=', step, 'snapshot=')])[1]
        self.assertEqual([line for line in with_pictures if not line.startswith('{"width"')], plain)
        first, second = [json.loads(line) for line in with_pictures if line.startswith('{"width"')][:2]
        self.assertEqual(first, second)


class CheckpointTest(unittest.TestCase):
    """A save counts only if it is proven to be whole."""

    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)
        self.run_reader = build()

    def save(self, *steps, name='one.sav'):
        return json.loads(self.run_reader('seen', *steps, f'save={self.folder / name}')[1][-1])

    def test_a_whole_one(self):
        kept, data = self.save(), (self.folder / 'one.sav').read_bytes()
        self.assertEqual((kept['bytes'], kept['sha256'], kept['duplicants'], kept['clock']), (len(data), hashlib.sha256(data).hexdigest().upper(), 1, 125.9))
        self.assertEqual(set(kept['seconds']), {'serialize', 'write', 'verify'})
        self.assertEqual(self.save()['fault'], 'The file is there already')
        self.assertEqual((self.folder / 'one.sav').read_bytes(), data)

    def test_everything_else(self):
        for wrong, why in dict(blocked='cannot be saved at this moment', fails='not enough space', corrupt='contents', cut='contents', other='another colony', ticks='clock has moved').items():
            with self.subTest(wrong):
                self.assertIn(why, self.save(f'wrong={wrong}')['fault'])
                self.assertEqual(list(self.folder.iterdir()), [], 'nothing stays that somebody could take for a save')


class ViewerTest(unittest.TestCase):
    """app/viewer.py with an attempt that is made up by nights.py"""

    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)

    def of(self, night):
        return history.lines(night.folder)[0]

    def test_the_time_line(self):
        n = nights.played(self.folder / 'a').end()
        events = self.of(n)
        points = viewer.points(n.folder, events)
        self.assertEqual([p['kind'] for p in points], ['start'] + ['decided', 'woke'] * 4 + ['final'])
        self.assertEqual([p['simulated_seconds'] for p in points], [0, 0, 60, 60, 150, 150, 270, 270, 300, 300])
        self.assertEqual([p['seq'] for p in points], sorted(p['seq'] for p in points))
        by = {e['seq']: e for e in events}
        for p in points:
            if p['kind'] == 'decided':          # everything that the agent has done in its turn, with the advance, and nothing later
                self.assertEqual((by[p['seq']]['tool'], by[p['seq']]['turn'], by[p['seq'] + 1]['event']), ('advance', p['turn'], 'interval'))
            elif p['kind'] == 'woke':           # the answer of the advance, and none of the next decisions
                self.assertEqual((by[p['seq']]['event'], by[p['seq']]['tool'], p['turn'] - 1), ('tool_result', 'advance', by[by[p['seq']]['call']]['turn']))
        self.assertEqual((points[0]['seq'], points[-1]['seq']), (0, events[-1]['seq']))

    def test_what_the_agent_has_seen(self):
        n = nights.played(self.folder / 'a').end()
        events = self.of(n)
        got, views = viewer.maps(events)
        by = {e['seq']: e for e in events}
        self.assertEqual([(m['turn'], m['w'], m['boards']) for m in got], [(1, 30, list(map_boards.DEFAULTS)), (3, 24, ['temperature', 'orders']), (3, 16, ['structures'])], 'not the one that only the script has read')
        self.assertEqual([v['w'] for v in views], [30, 20, 24, 16], 'but the view has moved with it')
        for m in got:
            self.assertEqual(json.loads(by[m['entry']]['answer'])['viewport']['w'], m['w'])
        self.assertGreater(got[2]['seq'], got[2]['entry'], 'an answer in a batch is seen with the batch')

    def test_no_map(self):
        n = nights.Night(self.folder / 'a')
        n.reply()
        n.advance(30)
        n.call('run_script', dict(code='get_map(x=1, y=1)'), 'nothing much', inside=[lambda at: n.map(46, 33, within=at, via='script')])
        n.call('get_map', dict(world=9), dict(error='world_not_found', message='x'), failed=True)
        n.advance(30)
        self.assertEqual(viewer.maps(self.of(n))[0], [])
        n.map(46, 33)
        n.lines[-1].update(withheld=True, answer=None)          # the attempt has ended with this call
        (n.folder / 'history.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in n.lines), encoding='utf-8')
        got, views = viewer.maps(self.of(n))
        self.assertEqual((got, len(views)), ([], 1))

    def test_a_script_that_returns_the_map(self):
        n = nights.Night(self.folder / 'a')
        for cut in False, True:
            n.call('run_script', dict(code='return get_map()'), lambda: n.lines[-1]['answer'][:200 if cut else None], inside=[lambda at: n.map(46, 33, within=at, via='script')])
        got, _ = viewer.maps(self.of(n))
        self.assertEqual(len(got), 1, 'a part of a map is not the map')

    def test_nothing_is_sent_twice(self):
        n = nights.played(self.folder / 'a').end()
        events = self.of(n)
        whole = viewer.shown(n.folder, events)
        self.assertEqual(viewer.shown(n.folder, events, whole['mark']), dict(mark=whole['mark']))
        self.assertEqual((len(whole['points']), len(whole['maps']), whole['failed']), (10, 3, 0))
        self.assertEqual(whole['ids'], n.state['ids'])
        self.assertNotIn(nights.HIDDEN, json.dumps(whole))
        self.assertIn(nights.HIDDEN, gzip.decompress(viewer.picture(n.folder, whole['points'][0]['file'])).decode())

    def test_only_pictures(self):
        n = nights.Night(self.folder / 'a')
        self.assertTrue(viewer.picture(n.folder, '1.json.gz'))
        for name in 'index.jsonl', '../config.json', '..\\config.json', '2.json.gz', '1.json.gz/', '0.json.gz', 'C:\\x.json.gz', '':
            self.assertIsNone(viewer.picture(n.folder, name), name)

    def test_saves_that_are_whole(self):
        session = self.folder
        for k in 1, 2, 3:
            own = session / 'checkpoints' / str(k)
            own.mkdir(parents=True)
            (own / 'colony.sav').write_bytes(b'colony' * k)
            (own / 'map.state').write_text('{}')
            if k < 3:                   # the last one was never finished
                (own / 'checkpoint.json').write_text(json.dumps(dict(number=k, at=1, turn=k, simulated_seconds_left=10.04, save=dict(bytes=6 * k, sha256=nights.digest(own / 'colony.sav')), files={'map.state': nights.digest(own / 'map.state')})))
        self.assertEqual([(c['number'], c['whole'], c['simulated_seconds_left']) for c in viewer.checkpoints(session)], [(2, True, 10.0), (1, True, 10.0)])
        (session / 'checkpoints/2/map.state').write_text('{ }')
        (session / 'checkpoints/1/colony.sav').write_bytes(b'colonx')
        self.assertEqual([c['whole'] for c in viewer.checkpoints(session)], [False, False])
        self.assertEqual({k: v for k, v in viewer.storage(session).items() if k in ('checkpoints', 'snapshots')}['snapshots'], 0)
        whole = sum(f.stat().st_size for f in session.rglob('*') if f.is_file())
        self.assertEqual(viewer.storage(session)['all'], whole)
        look = os.scandir

        def gone(path):             # a script ended between the look at its parent and the look at it
            if str(path).endswith('runtime.1'):
                raise FileNotFoundError(path)
            return look(path)
        (session / 'runtime.1').mkdir()
        (session / 'runtime.1/python.exe').write_bytes(b'x' * 1000)
        with mock.patch('os.scandir', gone):
            self.assertEqual(viewer.storage(session)['all'], whole)


class WatchedTest(test_run.RunTest):
    """Whole attempts from the dashboard"""
    test_rehearsal = test_trial = test_limits_and_early_ends = None
    begin, where, of = (vars(test_app.PlayTest)[n] for n in ('begin', 'where', 'of'))

    def setUp(self):
        super().setUp()
        (self.room / 'pilot/start-approval.txt').unlink()

    def nothing(self, session):
        """Not a word about it to the model, but for the descriptions of the tools, which are the same as ever, and none in the records"""
        asked = [{k: v for k, v in r.items() if k != 'tools'} for r in json.loads((session / 'model.json').read_text(encoding='utf-8'))]
        for text in json.dumps(asked), *((session / name).read_text(encoding='utf-8') for name in ('history.jsonl', 'server.jsonl')):
            self.assertNotRegex(text, r'(?i)snapshot|checkpoint|inspection|waiting_advance|on hold')
        self.assertNotRegex((session / 'codex/events.jsonl').read_text(encoding='utf-8'), r'checkpoint-|world\.\d|waiting_advance|on hold')

    def test_everything_beside_the_attempt(self):
        """A picture before and after the decisions of each turn, a save before each advance, and nothing of it where the agent or the benchmark looks"""
        p = Program(self, 'fn_success')
        key = self.begin(p)
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual(over['outcome']['outcome'], 'success')
        session, events, everything = self.of(p, key)
        got = p.ask(f'attempts/{key}/viewer')
        waits = [e for e in events if e['event'] == 'interval' and e['elapsed']]            # One was over at once, because somebody was idle already. No time was about to pass.
        self.assertEqual([p['kind'] for p in got['points']], ['start'] + ['decided', 'woke'] * (len(waits) - 1) + ['decided', 'final'], 'the advance that ended the attempt has no next turn')
        self.assertEqual([p['turn'] for p in got['points']][1:-1], [t for n in range(1, len(waits)) for t in (n, n + 1)] + [len(waits)])
        self.assertFalse(list((session / 'snapshots').glob('live*')), 'those of a pause that went on are gone')
        last = json.loads(gzip.decompress(viewer.picture(session, got['points'][-1]['file'])))
        self.assertEqual([w['number'] for w in last['worlds']], [1, 2])
        self.assertIn('0', last['worlds'][0]['seen'])
        before, after = ({o['key'] for o in json.loads(gzip.decompress(viewer.picture(session, x['file'])))['worlds'][0]['objects'] if o['kind'] == 'order'} for x in got['points'][:2])
        self.assertEqual(len(after - before), 3, 'the orders of the turn are in the picture after the decisions')

        # The positive ones among the calls of advance have a save. Only the two newest stay.
        self.assertEqual([p.name for p in sorted((session / 'checkpoints').iterdir())], sorted(['log.jsonl', *(str(n) for n in range(max(1, len(waits) - 1), len(waits) + 1))]))
        kept = over['checkpoints']
        self.assertEqual([(c['number'], c['whole'], c['turn']) for c in kept], [(n, True, n) for n in range(len(waits), max(0, len(waits) - 2), -1)])
        held = json.loads((session / 'checkpoints' / str(kept[0]['number']) / 'checkpoint.json').read_text(encoding='utf-8'))
        self.assertEqual((held['session'], held['pending']['request'].split('|')[0]), (session.name, 'advance'))
        self.assertAlmostEqual(held['clock'], held['save']['clock'], delta=.01)
        self.assertLessEqual({'config.json', 'prompt.txt', 'simulation.now', 'map.state', 'workspace/a.txt', 'workspace/notes/plan.py'}, set(held['files']))

        # Its time is not that of the agent, and is told apart.
        result = json.loads((session / 'result.json').read_text())
        told = result['operator']
        self.assertEqual((told['checkpoints']['written'], told['checkpoints']['failed'], told['snapshots']['kept'], told['snapshots']['failed'], told['inspection_seconds']), (len(waits), 0, len(got['points']), 0, 0))
        self.assertGreaterEqual(told['checkpoint_seconds'], .2 * len(waits))
        self.assertAlmostEqual(told['excluded_seconds'], told['checkpoint_seconds'], delta=.01)
        self.nothing(session)
        self.assertGreater(over['storage']['checkpoints'], 0)
        self.assertEqual(p.ask(f'attempts/{key}/viewer?mark={got["mark"]}'), dict(mark=got['mark']))

    def test_a_save_that_fails(self):
        p = Program(self, 'fn_no_save')
        key = self.begin(p)
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual(over['outcome']['reason'], 'simulation_deadline', 'the attempt goes on')
        session, _, _ = self.of(p, key)
        tries = history.rows(session / 'checkpoints/log.jsonl')
        self.assertEqual([t['ok'] for t in tries], [True, False, True])
        self.assertIn('checkpoint failed', tries[1]['why'])
        self.assertEqual([(c['number'], c['whole']) for c in over['checkpoints']], [(3, True), (1, True)], 'the earlier ones stay')
        told = json.loads((session / 'result.json').read_text())['operator']['checkpoints']
        self.assertEqual((told['written'], told['failed']), (2, 1))
        self.assertFalse(list(session.glob('checkpoint-*')))

    def test_the_operator_lets_each_advance_begin(self):
        """Held before time runs, for longer than anything waits by itself, with the dashboard gone meanwhile. One word is one advance, and the call that waits is carried out once."""
        p = Program(self, 'fn_deadline')
        key = self.begin(p, inspect='manual')
        first = p.until(key, lambda a: a['waiting'])
        self.assertEqual((first['stage'], first['waiting']['seconds'], first['waiting']['going'], first['inspect']), ('Waiting for you before the advance', 300, False, 'manual'))
        points = p.ask(f'attempts/{key}/viewer')['points']
        self.assertEqual((points[-1]['kind'], points[-1]['simulated_seconds'], p.ask('attempts/' + key)['checkpoints'][0]['whole']), ('decided', 0, True), 'the operator can see what was ordered, and the save is there')
        begun = p.until(key, lambda a: a['budget'])
        p.kill()
        time.sleep(3)
        p = Program(self, 'fn_deadline')
        then = p.ask('attempts/' + key)
        self.assertEqual((then['clock'], then['budget'], then['stage'], then['waiting']['since']), (first['clock'], begun['budget'], first['stage'], first['waiting']['since']))
        p.until(key, lambda a: p.ask('notifications')['items'])         # it tells again after it has come back
        p.ask(f'attempts/{key}/continue', {})
        second = p.until(key, lambda a: a['waiting'] and a['waiting']['turn'] == 2)
        self.assertEqual((second['waiting']['left'], second['waiting']['going']), (round(599 - 300, 1), False), 'the next one waits again')
        time.sleep(1)
        self.assertEqual(p.ask('attempts/' + key)['clock'], second['clock'])
        p.ask(f'attempts/{key}/inspect', dict(mode='sometimes'), 400)
        self.assertEqual(p.ask(f'attempts/{key}/inspect', dict(mode='auto'))['inspect'], 'auto')
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['reason'], over['waiting']), ('simulation_deadline', None))
        p.ask(f'attempts/{key}/continue', {}, 400)
        self.assertEqual([n['event'] for n in p.ask('notifications')['items']], ['waiting_advance', 'waiting_advance', 'attempt_completed'])
        session, events, everything = self.of(p, key)
        self.assertEqual([e['tool'] for e in events if e['event'] == 'tool_call'].count('advance'), 2)
        self.assertAlmostEqual(sum(e['elapsed'] for e in events if e['event'] == 'interval'), 599, delta=.5)
        result = json.loads((session / 'result.json').read_text())
        told = result['operator']
        self.assertGreater(told['inspection_seconds'], 4)
        self.assertAlmostEqual(told['excluded_seconds'], told['inspection_seconds'] + told['checkpoint_seconds'], delta=.1)
        self.assertLess(result['wall_seconds'], time.time() - session.stat().st_ctime - told['excluded_seconds'])
        self.nothing(session)

    def test_a_stop_while_it_waits(self):
        p = Program(self, 'fn_deadline')
        key = self.begin(p, inspect='manual')
        p.until(key, lambda a: a['waiting'])
        p.ask(f'attempts/{key}/stop', {})
        over = p.until(key, lambda a: a['state'] == 'over')
        self.assertEqual((over['outcome']['outcome'], over['waiting']), ('stopped', None))
        session, events, _ = self.of(p, key)
        self.assertFalse([e for e in events if e['event'] == 'interval' and e['elapsed']])
        self.assertFalse(any(last is None for _, _, last in scored.spans(session)))

    @unittest.skipUnless(browser.EDGE, 'Edge is not installed')
    def test_the_page_of_an_attempt_that_waits(self):
        p = Program(self, 'fn_deadline')
        key = self.begin(p, inspect='manual')
        p.until(key, lambda a: a['waiting'])
        with browser.Page(f'http://127.0.0.1:{p.note["port"]}/open?key={p.note["key"]}&attempt={key}') as page:
            page.size(1500, 1000)
            page.until('document.querySelector(".legend li") && [...document.querySelectorAll("button")].some(b => b.innerText === "Continue once")')
            self.assertIn('Turn 1, after the decisions', page.text('.timeline'))
            if SHOTS:
                page.shot(Path(SHOTS) / 'waiting.png')
            page.press('Continue once')
            page.until('document.querySelector(".timeline").innerText.includes("Turn 2, after the decisions")', 60)
            page.go(f'http://127.0.0.1:{p.note["port"]}/#/attempt/{key}')            # a browser that comes back
            page.press('Continue and run by itself')
            page.until('document.querySelector("dl.figures")', 60)
            page.until('document.querySelector(".timeline").innerText.includes("The end")')
            self.assertEqual(page.said, [])


@unittest.skipUnless(browser.EDGE, 'Edge is not installed')
class PageTest(unittest.TestCase):
    """The Run Viewer with a made-up attempt that is over"""

    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        data = Path(room.name) / 'Dashboard'
        data.mkdir()
        self.night = nights.played(Path(room.name) / ('a' * 32)).end()
        self.key = nights.register(data, self.night)
        self.service = service.Service(desk.Desk(data, data / 'none.exe'))
        threading.Thread(target=self.service.serve_forever, daemon=True).start()
        self.addCleanup(self.service.server_close)
        self.addCleanup(self.service.shutdown)
        self.page = browser.Page(f'http://127.0.0.1:{self.service.server_port}/open?key={self.service.key}&attempt={self.key}', 1500, 1000)
        self.addCleanup(self.page.close)
        self.page.until('document.querySelector(".legend li")')

    def shot(self, name):
        if SHOTS:
            self.page.shot(Path(SHOTS) / (name + '.png'))

    def turn(self, n):
        self.page.run(f'document.querySelectorAll(".turn .line")[{n - 1}].click()')
        self.page.until(f'document.querySelector(".timeline strong").innerText === "Turn {n}, after the decisions" && document.querySelector(".map").dataset.picture === "{2 * n}.json.gz"')

    def legend(self):
        return self.page.text('.key')

    def pixels(self):
        """What is on the map, as one number"""
        time.sleep(.15)
        self.page.until('(() => { const c = document.querySelector(".map canvas"); return c.getContext("2d").getImageData(c.width / 2, c.height / 2, 1, 1).data[3]; })()')         # the first drawing can take longer
        return self.page.run('(() => { const c = document.querySelector(".map canvas"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) n = (n * 31 + d[i] * 65536 + d[i + 1] * 256 + d[i + 2]) % 2147483647; return n; })()')

    def point(self, x, y, *kinds):
        """The pointer over a cell. The map has just been fitted."""
        self.page.run('''(() => { const c = document.querySelector(".map canvas"), r = c.getBoundingClientRect(); for (const t of %s) c.dispatchEvent(new PointerEvent(t, { clientX: r.left + r.width * %f, clientY: r.top + r.height * %f, pointerId: 1, bubbles: true })); })()'''
                      % (json.dumps(kinds or ['pointermove']), x, y))

    def test_the_colony(self):
        page = self.page
        self.assertEqual(page.text('.timeline strong'), 'The end')
        self.assertEqual(page.run('document.querySelector("aside.side").hidden'), False, 'the activity is open')
        self.turn(1)
        self.assertIn('Blueprint', self.legend())
        self.assertIn('dig', self.legend())
        whole = self.pixels()
        for name in 'Blueprints', 'Orders', 'Actions':              # each by itself
            page.press(name)
            self.assertNotEqual(self.pixels(), whole, name)
            page.press(name)
            self.assertEqual(self.pixels(), whole, name)
        # The camera stays as it is when the view, the overlay or the moment changes.
        page.run('document.querySelector("[aria-label=Larger]").click()')
        near = self.pixels()
        self.assertNotEqual(near, whole)
        page.press('Agent View')
        page.press('Colony View')
        self.assertEqual(self.pixels(), near)
        page.write('select[aria-label=Overlay]', 'temperature')
        self.assertIn('20 to 30', self.legend())
        self.assertNotIn('Sandstone', self.legend(), 'one overlay at a time')
        page.write('select[aria-label=Overlay]', '')
        self.assertEqual(self.pixels(), near)
        self.turn(2)
        self.turn(1)
        self.assertEqual(self.pixels(), near)
        page.press('Fit')
        self.assertEqual(self.pixels(), whole)
        page.write('select[aria-label=World]', '2')
        self.assertNotIn('Sandstone', self.legend())
        page.write('select[aria-label=World]', '1')
        self.assertEqual(self.pixels(), whole)
        self.assertEqual(page.said, [])

    def test_the_fog(self):
        """Not one word about what is hidden, until the operator asks for it"""
        page = self.page
        page.run('document.querySelector(".map canvas").focus()')

        def tiles():
            out = []
            for i in range(14):
                for j in range(9):
                    self.point((i + .5) / 14, (j + .5) / 9)
                    out.append(page.text('.tip'))
            return ' '.join(out)
        dark = tiles()
        self.assertIn('Not revealed', dark)
        for word in nights.HIDDEN, 'Shine Bug', 'Magma':
            self.assertNotIn(word, dark + self.legend())
        page.press('Reveal the fog')
        page.press('Fit')
        self.assertIn('hidden from the agent', self.legend())
        self.assertIn('Magma', self.legend())
        self.shot('viewer-revealed')
        self.assertIn(nights.HIDDEN, json.dumps(self.look(80, 50)))
        page.press('Reveal the fog')
        self.assertNotIn(nights.HIDDEN, page.text())
        self.assertIn('Not revealed', page.text('.about'))
        self.assertEqual(page.said, [])

    def look(self, x, y):
        """Chooses a tile with the keys, and gives what the page says about it"""
        page, last = self.page, None
        self.point(.5, .5, 'pointerdown', 'pointerup')
        for _ in range(200):
            now = tuple(map(int, re.search(r'Tile (\d+), (\d+)', page.text('.about')).groups()))
            if now == (x, y):
                return page.text('.about')
            assert now != last, now
            last = now
            key = 'ArrowRight' if now[0] < x else 'ArrowLeft' if now[0] > x else 'ArrowUp' if now[1] < y else 'ArrowDown'
            page.run(f'document.querySelector(".map canvas").dispatchEvent(new KeyboardEvent("keydown", {{ key: "{key}", shiftKey: true, bubbles: true }}))')

    def test_the_agent(self):
        page = self.page
        page.press('Agent View')
        page.until('document.querySelector(".agent .grid").innerText.length > 20')
        self.assertIn('in turn 3', page.text('.received'))
        self.turn(1)
        page.until('document.querySelector(".received").innerText.includes("in turn 1")')
        self.assertIn('x 31 to 60, y 26 to 39', page.text('.received'))
        answers = [e['answer'] for e in self.night.lines if e['event'] == 'tool_result' and e['tool'] == 'get_map']
        page.until('document.querySelector(".agent .grid").innerText.length > 20')
        self.assertEqual(page.run('document.querySelector(".agent .grid").textContent'), '\n'.join(json.loads(answers[0])['boards'][0]['grid']))
        page.press('Exact answer')
        self.assertEqual(page.run('document.querySelector(".agent .grid").textContent'), answers[0], 'to the letter')
        page.run('document.querySelector(".timeline [role=slider]").dispatchEvent(new KeyboardEvent("keydown", { key: "Home", bubbles: true }))')
        page.until('document.querySelector(".received").innerText === "No map requested yet"')
        self.assertEqual(page.run('document.querySelector(".agent .grid").textContent'), '')
        self.assertEqual(page.said, [])

    def click(self, turn, tool):
        """A click on the first line of a tool in a turn"""
        self.page.run('(() => { let turn = 0; for (const e of document.querySelectorAll(".activity li")) { if (e.matches(".turn")) turn = Number(e.querySelector("b").innerText.slice(5)); '
                      f'else if (turn === {turn} && e.querySelector(".line b").innerText === "{tool}") return e.querySelector(".line").click(); }} throw new Error("no such line"); }})()')

    def test_a_line_of_the_activity_shows_its_moment(self):
        """The colony as the agent had it then: before the first order of a turn, or with its orders"""
        page = self.page
        for turn, tool, file, name in ((1, 'get_status', 1, 'The start'), (1, 'dig', 2, 'Turn 1, after the decisions'), (1, 'advance', 2, 'Turn 1, after the decisions'), (2, 'run_script', 4, 'Turn 2, after the decisions'),
                                       (2, 'inspect_cell', 4, 'Turn 2, after the decisions'), (3, 'get_map', 5, 'Turn 3, before the decisions'), (3, 'batch', 5, 'Turn 3, before the decisions'), (3, 'dig', 6, 'Turn 3, after the decisions')):
            with self.subTest(turn=turn, tool=tool):
                self.click(turn, tool)
                page.until(f'document.querySelector(".timeline strong").innerText === "{name}" && document.querySelector(".map").dataset.picture === "{file}.json.gz"')
                self.assertEqual(page.run('[...document.querySelectorAll(".picked > .line b")].map(b => b.innerText)'), [tool])
                self.assertFalse(page.run('document.querySelector(".picked").classList.contains("later")'), 'the line itself has happened')
        self.shot('viewer-line')
        # The same picture, but each line has its own place on it, and it stays marked without the pointer.
        self.click(1, 'dig')
        page.until('document.querySelector(".map").dataset.picture === "2.json.gz"')
        dig = self.pixels()
        self.click(1, 'build')
        self.assertNotEqual(self.pixels(), dig)
        # What the agent had seen by then, and not what it had seen at the time of the picture
        page.press('Agent View')
        self.click(3, 'get_map')
        page.until('document.querySelector(".received").innerText.includes("in turn 3")')
        self.click(3, 'advance')
        self.click(1, 'get_status')
        page.until('document.querySelector(".received").innerText === "No map requested yet"')
        page.press('Latest')
        page.until('document.querySelector(".timeline strong").innerText === "The end" && !document.querySelector(".picked")')
        self.assertEqual(page.said, [])

    def test_the_newest_picture_is_followed_from_the_beginning(self):
        """The page of an attempt is open long before there is a picture"""
        page, folder = self.page, self.night.folder / 'snapshots'
        lines = (folder / 'index.jsonl').read_text().splitlines()

        def taken(*numbers):
            (folder / 'index.jsonl').write_text(''.join(lines[n - 1] + '\n' for n in numbers))

        def at(name, n):
            page.until(f'document.querySelector(".timeline strong").innerText === "{name}" && document.querySelector(".map").dataset.picture === "{n}.json.gz"')
        taken()
        page.run('location.reload()')
        page.until('document.querySelector(".viewer .empty") && !document.querySelector(".viewer .empty").hidden && document.querySelectorAll(".activity li.turn").length === 4')
        self.assertEqual(page.text('.timeline strong'), 'Nothing yet')
        taken(1)
        at('The start', 1)
        taken(1, 2)
        at('Turn 1, after the decisions', 2)
        # A picture that the operator has chosen stays. If it was one of a pause that went on, the next one of this pause takes its place.
        (folder / 'live.json').write_text(json.dumps({**json.loads(lines[2]), 'kind': 'orders'}))
        at('Turn 2, now', 3)
        for key in 'ArrowLeft', 'ArrowRight':
            page.run(f'document.querySelector(".timeline [role=slider]").dispatchEvent(new KeyboardEvent("keydown", {{ key: "{key}", bubbles: true }}))')
        at('Turn 2, now', 3)
        taken(1, 2, 4, 5)
        at('Turn 2, after the decisions', 4)
        page.press('Latest')
        at('Turn 3, before the decisions', 5)
        taken(*range(1, len(lines) + 1))
        at('The end', len(lines))
        self.assertEqual(page.said, [])

    def test_the_activity(self):
        page = self.page
        self.assertEqual(page.run('[...document.querySelectorAll(".activity > li.turn")].length'), 4)
        self.assertEqual(page.run('[...document.querySelectorAll(".activity > li:not(.again) > .line b")].filter(b => b.innerText === "inspect_cell").length'), 1)
        self.assertIn('× 4', page.text('.activity'))
        self.assertTrue(page.run('getComputedStyle(document.querySelector("li.again")).display === "none"'))
        page.run('document.querySelector(".times").click()')
        self.assertTrue(page.run('getComputedStyle(document.querySelector("li.again")).display !== "none"'))
        under = page.run('[...document.querySelectorAll(".activity ol li > .line b")].map(b => b.innerText)')
        self.assertEqual(under, ['get_map', 'build', 'get_map', 'get_budget'], 'what a script or a batch has called is under it')
        self.assertEqual(page.run('getComputedStyle(document.querySelector("li.failed")).display'), 'list-item')
        self.assertIn('placement_rejected', page.text('li.failed'))
        page.press('Hide the activity')
        self.assertTrue(page.run('document.querySelector("aside.side").hidden'))
        page.press('Show the activity')
        self.assertEqual(page.run('document.querySelectorAll("li.later").length'), 0)
        self.turn(1)
        self.assertGreater(page.run('document.querySelectorAll("li.later").length'), 5)
        page.press('Play')
        page.until('document.querySelector(".timeline strong").innerText === "The end"', 30)
        page.until('[...document.querySelectorAll(".timeline button")].some(b => b.innerText === "Play")')
        self.shot('viewer')
        page.size(420, 860)
        self.assertLessEqual(page.run('document.documentElement.scrollWidth'), 420)
        self.shot('viewer-narrow')
        self.assertEqual(page.said, [])


if __name__ == '__main__':
    unittest.main()
