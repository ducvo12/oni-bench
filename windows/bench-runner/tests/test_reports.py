"""get_reports offline: the server on made-up reports, then the whole runner with the stand-in game. ONI is not touched.

The stand-in answers as game/ReportReader.cs should. test_reader.py runs that file itself against stub game classes.
"""
import json
import re
import unittest

from mapworld import World, history
from test_map import DESIGN, Session
import test_run

import daily_reports    # noqa: E402  from agent/, which test_run added
from daily_reports import FIELDS, METRICS       # noqa: E402
import server           # noqa: E402

TOOL_38 = DESIGN[DESIGN.index('## Tool 38'):]
APPROVED = json.loads(re.search(r'```json\n(.*?)```', TOOL_38, re.S).group(1))
ZERO = [0, None]
GONE = dict(error='The reports are unavailable.')


def shown(value):
    """A cell of the contract as the game side gives it."""
    return [str(value[0]), value[1]]


class ReportsTest(unittest.TestCase):
    maxDiff = None

    def open(self, last=36):
        s = Session(World())
        self.addCleanup(s.room.cleanup)
        s.reports = history(last)
        return s

    def ask(self, s, **given):
        result = s.raw('get_reports', given)
        self.assertFalse(result['isError'], (result, (s.folder / 'server.jsonl').read_text()[-600:]))
        return json.loads(result['content'][0]['text'])

    def refused(self, s, given):
        result = s.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='get_reports', arguments=given)))['result']
        self.assertTrue(result['isError'], given)
        return json.loads(result['content'][0]['text'])

    @staticmethod
    def cycles(body):
        return [r['cycle'] for r in body['reports']]

    # ---- the contract's example and requests

    def test_approved_example(self):
        """The same answer, with one more column in the breakdown: under, null for these lines."""
        s = self.open()
        rows = APPROVED['reports'][0]['rows']
        s.reports.days[34] = {r['metric']: (*(shown(r[k]) for k in ('added', 'removed', 'net')), [
            [line[0], *map(shown, line[1:]), None] for line in r.get('expanded', dict(rows=[]))['rows']]) for r in rows}
        text = s.raw('get_reports', dict(cycles=[34], metrics=['errands', 'oxygen_generation', 'power_wasted'], expand=['oxygen_generation']))['content'][0]['text']
        self.assertEqual(FIELDS, rows[1]['expanded']['fields'] + ['under'])
        wanted = json.loads(json.dumps(APPROVED))
        wanted['reports'][0]['rows'][1]['expanded'] = dict(fields=FIELDS, rows=[line + [None] for line in rows[1]['expanded']['rows']])
        self.assertEqual(text, json.dumps(wanted, separators=(',', ':')), 'the same order and the same numbers, such as 0.0')

    def test_metrics_of_the_contract(self):
        listed = re.findall(r'^\d\. (?:Duplicant|Total Time|Base) Details — (.*)\.$', TOOL_38, re.M)
        self.assertEqual([n.strip().lower().replace(' ', '_') for part in listed for n in part.split(',')], METRICS)

    def test_today(self):
        s = self.open()
        body = self.ask(s)
        self.assertEqual((list(body), self.cycles(body)), (['reports'], [36]))
        self.assertEqual([r['metric'] for r in body['reports'][0]['rows']], METRICS)
        self.assertEqual({tuple(r) for r in body['reports'][0]['rows']}, {('metric', 'added', 'removed', 'net')}, 'a summary by default')
        self.assertEqual(body['reports'][0]['rows'][0], dict(metric='calorie_generation', added=ZERO, removed=ZERO, net=ZERO))
        self.assertEqual(s.asked, ['get_reports|today|' + ','.join(METRICS) + '|'])
        self.assertEqual(self.ask(s, cycles=[36]), body, 'also by its number')
        s.reports.today, s.reports.days[37] = 37, {}
        self.assertEqual(self.cycles(self.ask(s)), [37], 'after nightfall')
        self.assertEqual(self.ask(s, cycles=[36]), body)
        self.assertEqual(self.cycles(self.ask(self.open(1))), [1], 'from the first cycle')

    def test_history(self):
        s = self.open()
        body = self.ask(s, cycles=[30, 32, 34], expand=['errands'])
        self.assertEqual((list(body), self.cycles(body)), (['reports'], [30, 32, 34]))
        for report in body['reports']:
            self.assertEqual([r['metric'] for r in report['rows'] if 'expanded' in r], ['errands'])
            self.assertEqual(report['rows'][4]['added'], [report['cycle'] + 100, None], 'its own numbers')
        self.assertEqual(self.cycles(self.ask(s, cycles=[34, 2, 34, 36, 2])), [34, 2, 36], 'as asked, each once')

    def test_unavailable_cycles(self):
        s = self.open()
        del s.reports.days[31]
        body = self.ask(s, cycles=[30, 32, 50], expand=['errands'])
        self.assertEqual((self.cycles(body), body['unavailable_cycles']), ([30, 32], [50]))
        self.assertEqual(body['reports'], self.ask(s, cycles=[30, 32], expand=['errands'])['reports'])
        self.assertEqual(self.ask(s, cycles=[31, 37]), dict(reports=[], unavailable_cycles=[31, 37]), 'no other cycle instead')
        for odd in 0, -1, 10 ** 9, 10 ** 30:
            body = self.ask(s, cycles=[odd, 5, odd])
            self.assertEqual((self.cycles(body), body['unavailable_cycles']), ([5], [odd]))
            self.assertTrue(s.asked[-1].startswith('get_reports|5|'))

    def test_more_than_thirty_reports(self):
        s = self.open(120)
        for wanted in list(range(1, 121)), list(range(119, 0, -2)):
            body = self.ask(s, cycles=wanted, expand=['all'])
            self.assertEqual((list(body), self.cycles(body)), (['reports'], wanted))
            for report in body['reports']:
                c, rows = report['cycle'], {r['metric']: r for r in report['rows']}
                self.assertEqual(list(rows), METRICS)
                self.assertEqual(rows['errands']['expanded'], dict(fields=FIELDS, rows=[['Dig', [c + 100, None], [c, None], [100, None], None]]))
                self.assertEqual(rows['oxygen_generation']['expanded']['rows'][1:], [
                    ['Oxygen Diffuser', [c + .5, 'kg'], None, None, None], ['Breathing', None, [-500, 'g'], None, 'Ada']])
        self.assertEqual(len(self.ask(s, cycles=list(range(1, 1001)))['unavailable_cycles']), 880)

    def test_metrics_and_expansions(self):
        def rows(**given):
            return [(r['metric'], 'expanded' in r) for r in self.ask(s, **given)['reports'][0]['rows']]
        s = self.open()
        self.assertEqual(rows(metrics=['oxygen_generation'], expand=['calorie_generation', 'oxygen_generation']), [('oxygen_generation', True)], 'the check in the contract')
        self.assertEqual(s.asked[-1], 'get_reports|today|oxygen_generation|oxygen_generation')
        self.assertEqual(rows(metrics=['power_wasted', 'errands', 'power_wasted', 'stress_change']),
                         [('stress_change', False), ('errands', False), ('power_wasted', False)], 'the order of the game')
        self.assertEqual(rows(metrics=['errands'], expand=['idle_time']), [('errands', False)])
        for expand in ['all'], ['errands', 'all'], METRICS:
            self.assertEqual(rows(expand=expand), [(m, m in ('errands', 'oxygen_generation')) for m in METRICS], 'no table where the game has no breakdown')
        self.assertEqual(rows(expand=['errands', 'errands']), [(m, m == 'errands') for m in METRICS])
        self.assertEqual(rows(expand=[]), [(m, False) for m in METRICS])
        self.assertEqual(rows(metrics=['errands'], expand=['all']), [('errands', True)])

    # ---- errors and state

    def test_invalid_requests(self):
        s = self.open()
        for given in ([], 'today', dict(cycle=3), dict(world=1), dict(cycles=[]), dict(cycles=3), dict(cycles='3'), dict(cycles=['3']), dict(cycles=[3.0]), dict(cycles=[True]),
                      dict(cycles=[3, None]), dict(cycles=None), dict(cycles=[[3]]), dict(metrics=[]), dict(metrics='errands'), dict(metrics=['power']), dict(metrics=['Errands']),
                      dict(metrics=['all']), dict(metrics=[1]), dict(metrics=None), dict(expand='all'), dict(expand=['everything']), dict(expand=[['all']]), dict(expand=None),
                      dict(expand=True), dict(cycles=[3], metrics=['errands'], expand=['errands', 'x|y'])):
            self.assertEqual(list(self.refused(s, given)), ['error'], given)
        self.assertEqual(s.asked, [], 'refused before the game is asked')

    def test_a_reading_that_does_not_fit(self):
        """Nothing partial reaches the agent."""
        s = self.open()
        good, everything = s.reports.answer, ','.join(METRICS)
        for given, reading in (({}, dict(reports=[])), ({}, good('35,36', everything, '')), ({}, good('today', 'errands', '')), ({}, good('today', everything, 'errands')),
                               (dict(cycles=[36]), good('35', everything, '')), (dict(cycles=[36]), good('36,36', everything, ''))):
            s.reports.answer = lambda *a: reading
            self.assertEqual(self.refused(s, given), GONE)
        s.server.mail.ask = lambda line: 'Error'
        self.assertEqual(self.refused(s, {}), GONE)

    def test_the_other_tools_keep_their_state(self):
        s = self.open()
        self.ask(s, expand=['all'])
        self.assertFalse((s.folder / 'map.state').exists(), 'nothing to save')
        s('oxygen', x=30, y=40, w=10, h=8)
        s.colony.alert('info', 'Research complete')
        before, view = s.saved(), s.view
        self.ask(s, cycles=[1, 99], expand=['all'])
        self.refused(s, dict(cycles=[]))
        self.assertEqual(s.saved(), before)
        s('oxygen')
        self.assertEqual(s.view, view)
        self.assertIn('Research complete', s.raw('get_status')['content'][0]['text'], 'still pending')

    def test_tool_description(self):
        s = self.open()
        self.assertEqual([t['name'] for t in s.server.session.tools], ['advance' if t['name'] == 'wait' else t['name'] for t in server.TOOLS] + ['build', 'cancel', 'deconstruct', 'set_priority', 'harvest', 'sweep', 'mop', 'move_to', 'get_map', 'get_status', 'get_reports', 'get_resources', 'get_buildable', 'get_orders', 'find', 'get_research', 'set_research', 'get_skills', 'learn_skill', 'get_chore_priorities', 'set_chore_priority', 'get_schedules', 'set_schedule', 'get_printables', 'choose_printable', 'get_configure', 'configure', 'inspect_cell', 'inspect_id', 'inspect_dupe',
                                                                                                              'get_events', 'batch', 'run_script', 'read_file', 'write_file', 'edit_file', 'list_files', 'delete_file'])
        tool, = [t for t in s.server.session.tools if t['name'] == 'get_reports']
        self.assertIs(tool, daily_reports.TOOL)
        parts = tool['inputSchema']['properties']
        self.assertEqual((parts['metrics']['items']['enum'], parts['expand']['items']['enum']), (METRICS, ['all', *METRICS]))
        self.assertFalse(tool['inputSchema']['additionalProperties'])
        self.assertNotIn('maxItems', json.dumps(tool), 'no cap')
        for name in *METRICS, *FIELDS, 'unavailable_cycles', 'expanded':
            self.assertIn(name, tool['description'])


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_reports_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'reports', '--config', 'map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_reports'] * 5 + ['submit'])
        today, some, bad, every, none = (json.loads(c['result'][0]) for c in done['toolCalls'][:5])
        self.assertEqual(([r['cycle'] for r in today['reports']], list(today)), ([36], ['reports']))
        self.assertEqual([(r['cycle'], [(w['metric'], 'expanded' in w) for w in r['rows']]) for r in some['reports']],
                         [(c, [('errands', False), ('oxygen_generation', True)]) for c in (34, 2)])
        self.assertEqual(some['unavailable_cycles'], [40])
        self.assertIn('Unknown metric', bad['error'])
        self.assertEqual(([r['cycle'] for r in every['reports']], every['unavailable_cycles']), (list(range(1, 37)), [37, 38, 39, 40]))
        self.assertEqual({len(r['rows']) for r in every['reports']}, {15})
        self.assertEqual(none, dict(reports=[], unavailable_cycles=[99]))
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertIn('get_reports|today|' + ','.join(METRICS) + '||reports.2', log)
        self.assertIn('get_reports|34,2,40|errands,oxygen_generation|oxygen_generation|reports.3', log)
        self.assertEqual(log.count('get_reports|'), 4, 'the invalid request never became a call')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')
        # What the model really receives. Codex shortens long tool outputs.
        bodies = json.loads((self.folder / 'model.json').read_text())
        texts = [json.dumps(i['output'], ensure_ascii=False) for i in bodies[-1]['input'] if i['type'] == 'function_call_output']
        self.assertEqual(['truncated' in t for t in texts], [False] * len(texts), [len(t) for t in texts])
        self.assertGreater(len(texts[3]), 40000, 'longer than Codex passes on by default')


if __name__ == '__main__':
    unittest.main()
