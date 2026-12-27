"""game/MapReader.cs itself, compiled against the stand-in game classes of stub/Game.cs. The game's own files are only read: the JSON library is copied.

This shows what the reader does with visible and hidden things. It does not show that the real classes behave like the stand-ins.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_map import EVERY, rows, table
from test_run import HERE

import map_boards       # noqa: E402

GAME = Path(os.environ.get('ONI_GAME_DIR') or r'C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded')
JSON = GAME / 'OxygenNotIncluded_Data/Managed/Newtonsoft.Json.dll'
COMPILER = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
VIEW = dict(x=18, y=8, w=16, h=18, anchor='bottom_left')        # fog from x = 30 on


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        folder = Path(cls.room.name)
        shutil.copy(JSON, folder)
        made = subprocess.run([str(COMPILER), '/nologo', '/nowarn:0649,0169,0414', f'/out:{folder / "reader.exe"}', f'/r:{folder / JSON.name}', '/r:netstandard.dll',
                               str(HERE / 'stub/Game.cs'), str(HERE.parent / 'game/MapReader.cs')], capture_output=True, text=True)
        assert made.returncode == 0, made.stdout

        def run(colony, *views):
            done = subprocess.run([str(folder / 'reader.exe'), colony, *views], capture_output=True, encoding='utf-8')
            return done.returncode, done.stdout.splitlines()
        cls.run_reader = staticmethod(run)
        cls.code, cls.lines = run('seen', '18,8,16,18')
        cls.seen = json.loads(cls.lines[1])
        body, _ = map_boards.render(VIEW, EVERY, cls.seen, {}, 0)
        cls.boards = {b['name']: b for b in body['boards']}

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def test_hidden_things_are_never_read(self):
        self.assertEqual((self.code, self.lines[2:]), (0, []))
        views = '18,8,16,18', '29,8,3,18', '-3,-3,80,60', '40,0,20,20'
        (one, seen), (two, hidden) = self.run_reader('seen', *views), self.run_reader('hidden', *views)
        self.assertEqual((one, two), (0, 0), hidden[5:])

        def answers(lines):
            known, last, out = {}, 0, [lines[0]]
            for view, text in zip(views, lines[1:]):
                x, y, w, h = map(int, view.split(','))
                body, ids = map_boards.render(dict(x=x, y=y, w=w, h=h, anchor='bottom_left'), EVERY, json.loads(text), known, last)
                known, last = ids.known, ids.last
                out.append(json.dumps(body))
            return out
        self.assertEqual(answers(seen), answers(hidden))
        self.assertEqual(set(''.join(rows(json.loads(answers(seen)[4])['boards'][0]))), {'?'})

    def test_boards_from_the_reader(self):
        b = self.boards
        for name, board in b.items():
            self.assertEqual([line[12:] for line in rows(board)], ['????'] * 18, name)
        self.assertEqual([r[1:] for r in b['structures']['buildings']['rows']], [
            ['CoolSteamVent', 20, 23, 2, 2], ['CoolSteamVent', 28, 23, 2, 2], ['Battery', 20, 17, 1, 2], ['Battery', 28, 17, 1, 2],
            ['Cot', 20, 11, 2, 2], ['Cot', 28, 11, 2, 2], ['Tile', 20, 10, 1, 1], ['Tile', 28, 10, 1, 1]])
        self.assertEqual([r[1:] for r in b['structures']['plants']['rows']], [
            ['Mealwood', 20, 20, 1, 2, True], ['Mealwood', 28, 20, 1, 2, True], ['Buried Muckroot', 21, 20, 1, 1, True], ['Buried Muckroot', 29, 20, 1, 1, True]])
        self.assertEqual([r[1:] for r in b['entities']['entities']['rows']], [['Stone Hatch', None, 22, 22], ['Duplicant', 'Ada', 22, 20]])
        self.assertEqual(rows(b['entities'])[25 - 22][4], 'H')
        self.assertEqual(b['debris']['debris']['rows'], [[21, 22, 'Copper Ore', 600, None, None], [29, 22, 'Copper Ore', 600, None, None]])
        orders = [(r['action'], r['target'], r['x'], r['y'], r['w'], r['h']) for r in table(b['orders'], 'orders') if r['x'] < 24]
        self.assertEqual(orders, [('sweep', 'Copper Ore', 21, 22, 1, 1), ('harvest', 'Mealwood', 20, 20, 1, 2), ('uproot', 'Buried Muckroot', 21, 20, 1, 1),
                                  ('build', 'LiquidPump', 21, 17, 2, 2), ('deconstruct', 'Cot', 20, 11, 2, 2), ('build', 'InsulatedTile', 22, 10, 1, 1), ('dig', 'Sandstone', 22, 9, 1, 1)])
        self.assertEqual({rows(b['farming'])[25 - 20][2:4]}, {'7A'})
        self.assertEqual(rows(b['rooms'])[0][:4], '..B.')

    def test_utilities_at_the_fog(self):
        b = self.boards
        pipes = {r['x']: r['links'] for r in table(b['liquid.pipes'], 'segments')}
        self.assertEqual(pipes, {21: 'R', 29: ''}, 'the connection into the fog is absent')
        self.assertEqual([(r['x'], r['role'], r['other_x']) for r in table(b['liquid.pipes'], 'bridges')], [(20, 'input', 22), (22, 'output', 20), (28, 'input', None)])
        self.assertEqual([(r['x'], r['role']) for r in table(b['power.wires'], 'bridges')], [(20, 'link'), (22, 'link'), (28, 'link')])
        self.assertEqual([(r['x'], r['role']) for r in table(b['power.wires'], 'ports')], [(20, 'bidirectional'), (28, 'bidirectional')])
        self.assertEqual([(r['x'], r['y'], r['role']) for r in table(b['liquid.orders'], 'ports')], [(22, 18, 'output')])
        self.assertEqual([(r['x'], r['role']) for r in table(b['automation.orders'], 'ports')], [(21, 'input'), (29, 'input')])
        self.assertEqual({r['load_w'] for r in table(b['power.load'], 'circuits')}, {900})
        self.assertEqual(rows(b['power.load'])[25 - 13][2], 'S')
        for o in self.seen['objects']:
            if o['kind'] in ('building', 'order') and o['utility']:
                self.assertLessEqual(o['rect'][0] + o['rect'][2], 30, 'a clipped bridge')


if __name__ == '__main__':
    unittest.main()
