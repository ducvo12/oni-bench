"""Time that does not count: agent/scored.py, and what the servers and scripts make of a hold. Whole attempts with holds are in test_app.py. ONI, accounts and models are not touched."""
import json
import tempfile
import threading
import time
from pathlib import Path
import unittest
from unittest import mock

from test_first_night import Night
import guarded          # noqa: E402  from agent/, which test_run added
import history          # noqa: E402
import scored           # noqa: E402
import scripting        # noqa: E402


class ClockTest(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)

    def span(self, kind, first, last=None):
        path = scored.begin(self.folder, kind, first)
        if last is not None:
            scored.end(path, last)
        return path

    def test_the_union(self):
        """Holds that overlap, touch, lie in one another or still go on are taken off once."""
        self.assertEqual((scored.excluded(self.folder), scored.held(self.folder)), (0, False))
        self.span('inspection', 10, 20)
        self.span('checkpoint', 15, 25)
        self.span('allowance', 12, 14)
        self.span('checkpoint', 25, 30)
        self.assertEqual(scored.excluded(self.folder, until=100), 20)
        self.assertEqual([scored.excluded(self.folder, until=100, kind=k) for k in ('inspection', 'checkpoint', 'technical')], [10, 15, 0])
        self.assertEqual([scored.excluded(self.folder, since=a, until=b) for a, b in ((0, 5), (0, 12), (18, 22), (28, 100), (30, 100))], [0, 2, 4, 2, 0])
        self.span('technical', 90)
        self.assertEqual((scored.excluded(self.folder, until=100), scored.held(self.folder)), (30, True))

    def test_a_pause_that_is_forgotten(self):
        """Its file goes and the beginning moves, so the clock stays, also with another hold beside it."""
        now = time.monotonic()
        self.span('inspection', now - 50, now - 30)
        pause = self.span('allowance', now - 40, now - 10)
        def clock(began):
            return time.monotonic() - began - scored.excluded(self.folder)
        before = clock(now - 100)
        moved = scored.forget(self.folder, pause)
        self.assertAlmostEqual(moved, 20, delta=.1)
        self.assertAlmostEqual(clock(now - 100 + moved), before, delta=.1)
        self.assertEqual([k for k, _, _ in scored.spans(self.folder)], ['inspection'])

    def test_the_limits_of_the_driver(self):
        """An hour in front of an advance is neither real time of the agent nor a program that has gone silent."""
        now = time.monotonic()
        driver = mock.Mock(folder=self.folder, began=now - 4000, server=mock.Mock(last=now - 3700))
        self.span('inspection', now - 3650, now - 50)
        self.span('checkpoint', now - 3660, now - 3640)
        self.assertAlmostEqual(guarded.Guarded.elapsed(driver, now), 390, delta=.01)
        self.assertAlmostEqual(guarded.Guarded.silent(driver, now), 90, delta=.01)
        self.span('technical', now - 20)
        self.assertAlmostEqual(guarded.Guarded.elapsed(driver, now), 370, delta=.01)

    def test_everybody_reads_the_same_clock(self):
        s = Night(self)
        s.count(ago=1000)
        now = time.monotonic()
        for kind, first, last in ('inspection', 900, 700), ('checkpoint', 750, 600), ('allowance', 10, None):
            path = scored.begin(s.folder, kind, now - first)
            if last:
                scored.end(path, now - last)
        self.assertAlmostEqual(history.budget(s.folder)['wall_seconds_remaining'], 1800 - (1000 - 300 - 10), delta=2)
        self.assertEqual(s('get_budget')[1]['wall_seconds_remaining'], history.budget(s.folder)['wall_seconds_remaining'])
        self.assertAlmostEqual(s.events()[-1]['wall_seconds'], 690, delta=2)


class CallTest(unittest.TestCase):
    """A call that has to wait while the attempt is held"""

    def held(self, seconds):
        s = Night(self)
        del s.server.mail.ask           # the real mailbox, with somebody who answers it late

        def game():
            call = s.folder / 'call.1'
            while not call.exists():
                time.sleep(.01)
            (s.folder / 'hold').write_text('x')
            for _ in range(int(seconds * 10)):
                time.sleep(.1)
                (s.folder / 'heartbeat').write_text('1')
            (s.folder / 'hold').unlink()
            (s.folder / 'resources.1').write_text('{"rows":[]}')
            (s.folder / 'answer.next').write_text('resources.1')
            (s.folder / 'answer.next').rename(s.folder / 'answer.1')
        thread = threading.Thread(target=game)
        thread.start()
        self.addCleanup(thread.join)
        return s

    def test_a_script_does_not_run_out_of_time(self):
        s = self.held(3)
        with mock.patch.object(scripting, 'WHOLE', 2):
            bad, body = s('run_script', code='get_resources()\nreturn 1')
        self.assertEqual((bad, body), (False, 1))
        ended = next(e for e in s.events() if e['event'] == 'script_ended')
        self.assertLess(ended['seconds'], 2)
        self.assertLess(ended['call_seconds'], 1)
        self.assertNotIn('hold', (s.folder / 'history.jsonl').read_text(encoding='utf-8'))

    def test_a_call_does_not_look_slow(self):
        s = self.held(2)
        self.assertFalse(s('get_resources')[0])
        kept = json.loads((s.folder / 'server.jsonl').read_text(encoding='utf-8'))
        self.assertLess(kept['seconds'], 1)


if __name__ == '__main__':
    unittest.main()
