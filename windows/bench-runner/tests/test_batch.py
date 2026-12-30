"""batch of map-v1 offline: the real server with the stand-in colony of test_advance.py. The whole runner with a batch is in test_advance.py too. ONI is not touched."""
import json
import unittest

from test_advance import Nights
from test_move import ore, walker
from test_reader import build

import batch            # noqa: E402  from agent/, which test_run added
import map_server       # noqa: E402
import scripting        # noqa: E402

LAST = dict(tool='get_orders', args={})


def one(tool, /, **args):
    return dict(tool=tool, args=args)


class Batches(Nights):
    def answer(self, line):
        if not line.startswith('dig_area|'):
            return super().answer(line)
        self.asked.append(line)
        file = f'dig.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line)), encoding='utf-8')
        return file


class BatchTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.run_reader = staticmethod(build())

    def open(self, *known, **more):
        s = Batches(self.run_reader, *known, **more)
        self.addCleanup(s.room.cleanup)
        return s

    def batch(self, s, *calls):
        bad, body = s.call('batch', dict(calls=[*calls]))
        self.assertFalse(bad, body)
        self.assertEqual(list(body)[:3], ['succeeded', 'failed', 'results'])
        self.assertEqual(body['succeeded'] + body['failed'], len(body['results']))
        return body

    def refused(self, s, given):
        asked, state, files = list(s.asked), (s.folder / 'map.state').read_bytes(), sorted(s.folder.rglob('*'))
        bad, body = s.call('batch', given)
        self.assertTrue(bad and body.pop('message'), body)
        self.assertEqual((s.asked, (s.folder / 'map.state').read_bytes()), (asked, state), 'nothing was done')
        self.assertEqual([f for f in sorted(s.folder.rglob('*')) if f.name != 'server.jsonl'], [f for f in files if f.name != 'server.jsonl'])
        return body

    def test_the_example_of_the_design(self):
        """The second call sees what the first one ordered, and both answers are those of the same direct calls."""
        s, t = self.open(), self.open()
        got = self.batch(s, one('dig', x=7, y=5), LAST)
        direct = [t.call('dig', dict(x=7, y=5))[1], t.call('get_orders', {})[1]]
        self.assertEqual((got['succeeded'], got['failed'], got['results']), (2, 0, direct))
        self.assertIn([7, 5], [r[3:5] for r in got['results'][1]['orders']['rows']])
        self.assertEqual((s.saved(), s.asked), (t.saved(), t.asked))

    def test_a_tool_that_is_not_allowed(self):
        """Also at the end. Nothing before it is done."""
        s = self.open()
        writes = one('write_file', path='a.txt', content='x'), one('dig', x=7, y=5)
        for name in batch.OUTSIDE:
            self.assertEqual(self.refused(s, dict(calls=[*writes, one(name)])), dict(error='not_available_in_batch', call=2, tool=name))
        self.assertEqual(self.refused(s, dict(calls=[*writes, one('batch', calls=[LAST])]))['error'], 'not_available_in_batch')
        for name in 'wait', 'nothing', 'Dig', '', 'configure ', 'exec':
            self.assertEqual(self.refused(s, dict(calls=[*writes, one(name)])), dict(error='unknown_tool', call=2, tool=name))
        self.assertEqual(self.refused(s, dict(calls=[one('advance', seconds=1), *writes]))['call'], 0)
        self.assertEqual(self.batch(s, one('list_files'))['results'][0].get('files', {}).get('rows', []), [])
        self.assertNotIn((7, 5), s.digs())

    def test_wrong_requests(self):
        s = self.open()
        good = one('dig', x=7, y=5)
        for given in ({}, dict(calls=[]), dict(calls=None), dict(calls=good), dict(calls=[good], stop_on_error=True), dict(calls=[good, dict(tool='dig')]), dict(calls=[good, dict(args={})]), dict(calls=[good, dict(tool=5, args={})]),
                      dict(calls=[good, dict(tool='dig', args=[])]), dict(calls=[good, dict(tool='dig', args=None)]), dict(calls=[good, dict(good, id=1)]), dict(calls=[good, 'dig'])):
            with self.subTest(given):
                self.assertEqual(self.refused(s, given)['error'], 'invalid_parameter')

    def test_a_failure_in_the_middle(self):
        """Its arguments are checked at its turn. What comes before and after it stays."""
        s = self.open()
        got = self.batch(s, one('dig', x=7, y=5), one('dig', y=5), one('dig', x=8, y=5), one('set_research', name='Alchemy'), one('get_orders', world=9), one('dig', x=9, y=5))
        self.assertEqual((got['succeeded'], got['failed']), (3, 3))
        self.assertEqual([('error' in r) for r in got['results']], [False, True, False, True, True, False])
        self.assertLessEqual({(7, 5), (8, 5), (9, 5)}, s.digs())

    def test_failures_of_some_targets(self):
        """They stay in the answer of the call, which has worked."""
        s = self.open(steps=[ore('Lump', 5, 27)])
        lump = s.at(5, 27)['Lump']
        got = self.batch(s, one('sweep', ids=[lump, 9999]))
        self.assertEqual((got['succeeded'], got['failed'], len(got['results'][0]['errors']['rows'])), (1, 0, 1))

    def test_files_and_the_game(self):
        """The same workspace and rules as without it"""
        s = self.open(steps=[walker('Mae', 3, 25)])
        got = self.batch(s, one('write_file', path='notes/a.txt', content='Größe "|"\n'), one('dig', x=7, y=5), one('read_file', path='notes/a.txt'), one('edit_file', path='notes/a.txt', old_text='Größe', new_text='Tiefe'),
                         one('read_file', path='notes/a.txt'), one('write_file', path='../b.txt', content='x'), one('write_file', path='big', content='x' * 33_600_000), one('get_map', x=5, y=25, w=6, h=4), one('get_map'),
                         one('delete_file', path='notes/a.txt'), one('list_files'))
        self.assertEqual([n for n, r in enumerate(got['results']) if 'error' in r], [5, 6])
        self.assertIn('Größe', json.dumps(got['results'][2], ensure_ascii=False))
        self.assertIn('Tiefe', json.dumps(got['results'][4], ensure_ascii=False))
        self.assertEqual(got['results'][8]['viewport'], got['results'][7]['viewport'], 'the view of the one before')
        self.assertEqual(got['results'][8]['viewport'], s.call('get_map', {})[1]['viewport'])
        self.assertEqual([s.call('write_file', dict(path=p, content=c))[1]['error'] for p, c in (('../b.txt', 'x'), ('big', 'x' * 33_600_000))], [r['error'] for r in got['results'][5:7]])
        log = [json.loads(line) for line in (s.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()]
        inner = [e for e in log if e.get('batch')]
        self.assertEqual([e['tool'] for e in inner], ['write_file', 'dig', 'read_file', 'edit_file', 'read_file', 'write_file', 'write_file', 'get_map', 'get_map', 'delete_file', 'list_files'], 'a line for each')
        self.assertLess(max(len(json.dumps(e['arguments'])) for e in log), 20_000, 'long files are cut short there')

    def test_no_cap_on_the_number(self):
        s = self.open()
        got = self.batch(s, *[one('write_file', path=f'f{n % 5}.txt', content=str(n)) for n in range(300)])
        self.assertEqual((got['succeeded'], len(got['results'])), (300, 300))

    def test_the_run_ends_in_between(self):
        """Nothing is tried after that, and the answer says so."""
        s = self.open()
        answer = s.server.mail.ask

        def ends(line):
            if line.startswith('dig_area') and '|8|' in line:
                s.server.mail.problem = lambda: 'the runner is gone'
                return 'Error'
            return answer(line)
        s.server.mail.ask = ends
        bad, got = s.call('batch', dict(calls=[one('dig', x=7, y=5), one('dig', x=8, y=5), one('dig', x=9, y=5), one('write_file', path='a', content='b')]))
        self.assertFalse(bad)
        self.assertEqual((got['succeeded'], got['failed'], len(got['results']), got['stopped']), (1, 1, 2, 'run_ended'))
        self.assertTrue(s.call('batch', dict(calls=[LAST]))[0], 'and later none')

    def test_who_can_call_it(self):
        self.assertIn('batch', scripting.OUTSIDE)
        self.assertEqual(set(scripting.OUTSIDE), set(batch.OUTSIDE))
        tools = [t['name'] for t in self.open().server.session.tools]
        self.assertEqual(len(tools), len(set(tools)))
        for name in batch.OUTSIDE:
            self.assertIn(name, tools)
            self.assertIn(f'`{name}`' if name == 'run_script' else name, batch.DESCRIPTION)
        self.assertIn('batch', map_server.UNAVAILABLE)


if __name__ == '__main__':
    unittest.main()
