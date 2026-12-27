"""get_status offline: the server on a made-up colony, then the whole runner with the stand-in game. ONI is not touched.

The stand-in answers as game/StatusReader.cs should. test_reader.py runs that file itself against stub game classes.
"""
import json
import re
import unittest

import mapworld
from mapworld import World
from test_map import DESIGN, Session, table
import test_run

import colony_status    # noqa: E402  from agent/, which test_run added
import map_server       # noqa: E402

APPROVED = json.loads(re.search(r'\*\*Approved response\.\*\*.*?```json\n(.*?)```', DESIGN, re.S).group(1))
GONE = dict(error='World unavailable')


class StatusTest(unittest.TestCase):
    maxDiff = None

    def open(self, people=True):
        """Home with three duplicants, and world 2, a rocket."""
        s = Session(World())
        self.addCleanup(s.room.cleanup)
        s.worlds['2'] = World(300, 10, 32, 30)
        s.colony.names['2'] = ('Star Hopper', 'rocket', 0.0)
        if people:
            for i, name in enumerate(['Meep', 'Ada', 'Abe']):
                s.colony.person(s.world.entity('Duplicant', name, 100 + i, 50)['key'], name, 1)
        return s

    def status(self, s, **given):
        result = s.raw('get_status', given)
        self.assertFalse(result['isError'], (result, (s.folder / 'server.jsonl').read_text()[-600:]))
        return json.loads(result['content'][0]['text'])

    def refused(self, s, given):
        result = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='get_status', arguments=given)))['result']
        self.assertTrue(result['isError'], given)
        return json.loads(result['content'][0]['text'])

    def titles(self, s, **given):
        return [(r['title'], r['count']) for r in table(self.status(s, **given), 'alerts')]

    # ---- the contract's example and requests

    def approved(self):
        s = self.open(people=False)
        del s.worlds['2'], s.colony.names['2']
        for key, name, status, stress, morale in ('a', 'Meep', [], 12.0, 7.0), ('b', 'Ada', ['Hungry'], 8.0, 9.0), ('c', 'Abe', ['Idle'], 0.0, 8.0):
            s.colony.person(key, name, 1, status, stress, 100.0, morale)
        s.colony.alert('minor', 'Idle', 1)
        s.colony.alert('info', 'Research complete')
        return s

    def test_approved_response(self):
        s = self.approved()
        text = s.raw('get_status')['content'][0]['text']
        self.assertEqual(text, json.dumps(APPROVED, separators=(',', ':')), 'the same order and the same numbers')
        for name, fields in colony_status.FIELDS.items():
            self.assertEqual(fields, APPROVED[name]['fields'])

    def test_sections(self):
        parts = dict({k: [k] for k in APPROVED}, active_world=['worlds'])
        for name in colony_status.SECTIONS:
            s = self.approved()
            self.assertEqual(self.status(s, sections=[name]), {k: v for k, v in APPROVED.items() if parts[k] == [name]}, name)
            self.assertEqual(s.asked, [f'get_status|0|{name}'], 'nothing else is read')
        s = self.approved()
        some = self.status(s, sections=['alerts', 'time', 'alerts', 'population', 'time'])
        self.assertEqual(some, {k: APPROVED[k] for k in ('time', 'population', 'alerts')})
        self.assertEqual(s.asked, ['get_status|0|time,population,alerts'])
        self.assertEqual(self.status(self.approved(), sections=colony_status.SECTIONS), APPROVED)

    def test_invalid_requests_change_nothing(self):
        s = self.open()
        s(world=2)
        s.colony.alert('info', 'Research complete')
        before, asked = s.saved(), len(s.asked)
        for given in ([], 'time', dict(wrld=1), dict(sections=[]), dict(sections='time'), dict(sections=['time', 'power']), dict(sections=['Time']), dict(sections=[1]),
                      dict(sections=[['time']]), dict(sections=None), dict(sections={'time': 1}), dict(world=True), dict(world='1'), dict(world='Terra'), dict(world=1.0),
                      dict(world=None), dict(world=[1]), dict(world=1, sections=['time', 'x']), dict(world='1', sections=['time'])):
            self.assertEqual(list(self.refused(s, given)), ['error'], given)
        self.assertEqual(len(s.asked), asked, 'refused before the game is asked')
        for world in 0, -1, 3, 4, 9999, 10 ** 12:
            self.assertEqual(self.refused(s, dict(world=world)), GONE, world)
            self.assertEqual(self.refused(s, dict(world=world, sections=['time'])), GONE, 'also for colony-wide sections')
        s.server.mail.ask = lambda line: 'Error'
        self.assertEqual(self.refused(s, {}), dict(error='The status is unavailable.'))
        s.restart()
        self.assertEqual(s.saved(), before)
        self.assertEqual(self.titles(s), [('Research complete', 1)], 'still pending')

    def test_tool_description(self):
        s = self.open()
        tool, = [t for t in s.server.session.tools if t['name'] == 'get_status']
        self.assertEqual(tool['inputSchema']['properties']['sections']['items']['enum'], colony_status.SECTIONS)
        self.assertFalse(tool['inputSchema']['additionalProperties'])
        self.assertNotIn('inspect', tool['description'])
        self.assertNotIn('get_reports', tool['description'])
        for name in *colony_status.SECTIONS, 'active_world':
            self.assertIn(name, tool['description'])

    # ---- worlds, IDs and the map

    def test_world_filter(self):
        s = self.open()
        s.colony.person('k', 'Kai', 2)
        for severity, title, world in ('bad', 'Here', 1), ('bad', 'There', 2), ('bad', 'Everywhere', None):
            s.colony.alert(severity, title, world)
        home = s('oxygen', x=30, y=40, w=10, h=8)
        view, saved = s.view, json.loads(s.saved())
        every, one, two = self.status(s), self.status(s, world=1), self.status(s, world=2)
        self.assertEqual([r['id'] for r in table(every, 'worlds')], [1, 2])
        self.assertEqual(table(two, 'worlds'), [dict(id=2, name='Star Hopper', type='rocket', width=32, height=30, x_min=300, x_max=331, y_min=10, y_max=39, population=1, food_kcal=0)])
        self.assertEqual([r['name'] for r in table(two, 'duplicants')], ['Kai'])
        self.assertEqual([[r['title'] for r in table(b, 'alerts')] for b in (every, one, two)], [['Here', 'There', 'Everywhere'], ['Here', 'Everywhere'], ['There', 'Everywhere']])
        for name in 'time', 'population', 'research', 'schedules', 'printing', 'active_world':
            self.assertEqual((one[name], two[name]), (every[name], every[name]), name)
        self.assertEqual((two['population'], two['active_world']), (4, 1))
        self.assertEqual(s('oxygen'), home)
        self.assertEqual(s.view, view)
        after = json.loads(s.saved())
        self.assertEqual((after['world'], after['views']), (saved['world'], saved['views']), 'no viewport for world 2')
        s(world=2)
        self.assertEqual([self.status(s, **g)['active_world'] for g in ({}, dict(world=1), dict(world=2))], [2, 2, 2])
        self.assertEqual([r['id'] for r in table(self.status(s), 'worlds')], [1, 2], 'all worlds, whatever the map shows')

    def test_boundary_and_rename(self):
        s = Session(World(10, 20, 100, 50))
        self.addCleanup(s.room.cleanup)
        row, = table(self.status(s), 'worlds')
        self.assertEqual([row[k] for k in ('width', 'height', 'x_min', 'x_max', 'y_min', 'y_max')], [100, 50, 10, 109, 20, 69])
        s.colony.names['1'] = ('Nova', 'planetoid', 0.5)
        row, = table(self.status(s), 'worlds')
        self.assertEqual((row['id'], row['name'], row['food_kcal']), (1, 'Nova', 0.5))
        s('oxygen', world=1)

    def test_a_world_that_is_gone(self):
        s = self.open()
        s(world=2)
        gone = s.worlds.pop('2')
        self.assertEqual(self.refused(s, dict(world=2)), GONE)
        got = self.status(s)
        self.assertEqual((got['active_world'], [r['id'] for r in table(got, 'worlds')]), (2, [1]))
        s.worlds['3'], s.colony.names['3'] = gone, ('Next', 'rocket', 0.0)
        self.assertEqual([r['id'] for r in table(self.status(s), 'worlds')], [1, 3])

    def test_ids_are_shared_with_the_map(self):
        def on_map(s):
            return {r['name']: r['id'] for r in table(s('entities', x=101, y=50, w=8, h=4)['entities'], 'entities')}

        def in_status(s, **given):
            return {r['name']: r['id'] for r in table(self.status(s, **given), 'duplicants')}
        first = self.open()
        ids = in_status(first)
        self.assertEqual(ids, dict(Meep=1, Ada=2, Abe=3))
        self.assertEqual(on_map(first), ids)
        second = self.open()
        second.world.building('Cot', 'F', [(100, 51)])
        second('structures', x=101, y=50, w=8, h=4)
        ids = on_map(second)
        self.assertEqual(sorted(ids.values()), [2, 3, 4])
        second.restart()
        self.assertEqual(in_status(second), ids)
        third = self.open()
        third.colony.person('k', 'Kai', 2)
        self.status(third, sections=['time', 'worlds', 'population'])
        self.assertEqual(in_status(third, world=2), dict(Kai=1), 'only returned duplicants take a number')
        self.assertEqual(in_status(third), dict(Kai=1, Meep=2, Ada=3, Abe=4))
        third.colony.people.reverse()
        self.assertEqual([r['id'] for r in table(self.status(third), 'duplicants')], [1, 2, 3, 4])

    # ---- alerts

    def test_information_is_given_once(self):
        s = self.open()
        s.colony.alert('info', 'Research complete', 1)
        s.colony.alert('minor', 'Idle', 1)
        everything = [('Research complete', 1), ('Idle', 1)]
        self.status(s, sections=['time', 'worlds'])
        self.assertEqual(self.titles(s, world=2), [])
        self.refused(s, dict(sections=['alerts', 'x']))
        self.refused(s, dict(world=9))
        s.server.save = lambda state: 1 / 0
        self.refused(s, {})
        s.restart()
        self.assertEqual(self.titles(s), everything, 'nothing before has used it up')
        self.assertEqual(self.titles(s), [('Idle', 1)])
        s.restart()
        self.assertEqual(self.titles(s), [('Idle', 1)])
        s('oxygen', world=2)
        s('oxygen', world=1)
        self.assertEqual(self.titles(s), [('Idle', 1)], 'kept by get_map')
        s.colony.alert('info', 'Research complete', 1)
        self.assertEqual(self.titles(s), [('Idle', 1), ('Research complete', 1)], 'only the new one is counted')
        first, second = self.status(s), self.status(s)
        self.assertEqual(first, second, 'stable from then on')

    def test_grouping(self):
        s = self.open()
        for severity, title, world in ('bad', 'Idle', 1), ('bad', 'Idle', 2), ('bad', 'Idle', 1), ('info', 'Idle', 1), ('critical', 'Attack', None):
            s.colony.alert(severity, title, world)
        self.assertEqual(self.status(s)['alerts'], dict(fields=['severity', 'title', 'count', 'world'], rows=[
            ['bad', 'Idle', 2, 1], ['bad', 'Idle', 1, 2], ['info', 'Idle', 1, 1], ['critical', 'Attack', 1, None]]))

    # ---- values

    def test_empty_and_null(self):
        s = self.open(people=False)
        s.colony.schedules = []
        got = self.status(s)
        self.assertEqual(list(got), ['time', 'population', 'active_world', 'worlds', 'research', 'printing'])
        self.assertEqual((got['population'], got['research']), (0, None))
        s.colony.person('b', 'Rusty', 1, stress=None)
        s.colony.research, s.colony.printing = dict(current='Farming', progress_pct=65.0), dict(ready=True, remaining_seconds=None)
        s.colony.time = dict(cycle=2, seconds=0, is_night=False)
        got = self.status(s)
        self.assertEqual(got['duplicants']['rows'], [[1, 'Rusty', 1, [], None, 100, 0]])
        self.assertEqual((got['research'], got['printing'], got['time']), (dict(current='Farming', progress_pct=65), dict(ready=True, remaining_seconds=None), s.colony.time))

    def test_state_is_not_needed(self):
        """The first call of a run, before get_map, and a server without a run."""
        s = self.open()
        self.status(s)
        s()
        self.assertEqual(s.view, dict(x=s.world.pod[0], y=s.world.pod[1], w=80, h=60, anchor='center'))
        self.assertIn('get_status', map_server.describe(['power.wires']))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_status_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'status', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        said = [(c['tool'], c['result'][0]) for c in done['toolCalls']]
        self.assertEqual([name for name, _ in said], ['get_status', 'get_status', 'wait', 'get_status', 'get_status', 'get_map', 'submit'])
        first, second, other = (json.loads(said[i][1]) for i in (0, 1, 3))
        self.assertEqual(list(first), ['time', 'population', 'active_world', 'worlds', 'duplicants', 'alerts', 'research', 'schedules', 'printing'])
        self.assertIn('Unknown section', second['error'])
        self.assertEqual((list(other), [r['type'] for r in table(other, 'worlds')]), (['active_world', 'worlds'], ['rocket']), 'the information was given before')
        self.assertEqual(json.loads(said[4][1]), GONE)
        there = {r['name']: r['id'] for r in table(json.loads(said[5][1])['boards'][0], 'entities') if r['name']}
        self.assertEqual({r['name']: r['id'] for r in table(first, 'duplicants')}, there)
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('get_status|0|' + ','.join(colony_status.SECTIONS) + '|colony.2', log)
        self.assertIn('get_status|2|worlds,alerts|colony.', log)


if __name__ == '__main__':
    unittest.main()
