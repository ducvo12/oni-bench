"""The driver of Claude Code: agent/claude.py behind judged.py, with tests/fakeclaude.py and the local model. No sign-in, no request to anybody.

With ONI_BENCH_REAL_CLAUDE=1 the installed program takes the place of the stand-in, from an empty config folder and with a key that means nothing, in front of the same local model.
"""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

import test_run
from test_run import HERE, SEARCH, call, codex
from test_first_night import says

import claude           # noqa: E402
import ending           # noqa: E402
import localmodel       # noqa: E402

REAL = os.environ.get('ONI_BENCH_REAL_CLAUDE') == '1'
TOOL = """import json, sys, time
for line in sys.stdin:
    m = json.loads(line)
    if 'id' not in m:
        continue
    names = 'advance', 'dig', 'fails'
    r = dict(initialize=lambda: dict(protocolVersion=m['params']['protocolVersion'], capabilities=dict(tools={}), serverInfo=dict(name='oni', version='1')), **{
        'tools/list': lambda: dict(tools=[dict(name=n, description='Does ' + n, inputSchema=dict(type='object', properties=dict(n=dict(type='integer')))) for n in names]),
        'tools/call': lambda: dict(isError=m['params']['name'] == 'fails', content=[dict(type='text', text=json.dumps(dict(error='no') if m['params']['name'] == 'fails' else dict(did=m['params']['name'])))])}).get(m['method'], dict)()
    print(json.dumps(dict(jsonrpc='2.0', id=m['id'], result=r)), flush=True)
"""


class ClaudeTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.room = Path(t.name)
        self.home = self.room / 'home'
        (self.home / 'skills/own').mkdir(parents=True)
        (self.home / 'agents').mkdir()
        # What the operator has set up for work must not reach a contestant.
        (self.home / 'CLAUDE.md').write_text('OWNNOTE: answer in rhymes.')
        (self.home / 'skills/own/SKILL.md').write_text('---\nname: own\ndescription: OWNNOTE skill\n---\nOWNNOTE')
        (self.home / 'agents/own.md').write_text('---\nname: own\ndescription: OWNNOTE agent\n---\nOWNNOTE')
        hook = dict(hooks=[dict(type='command', command=f'echo OWNNOTE > "{(self.room / "hooked").as_posix()}"')])
        (self.home / 'settings.json').write_text(json.dumps(dict(model='claude-haiku-5-5', outputStyle='Explanatory', env=dict(OWN='OWNNOTE'), hooks=dict(UserPromptSubmit=[hook], SessionStart=[hook], PreToolUse=[hook]))))
        (self.home / '.claude.json').write_text(json.dumps(dict(mcpServers=dict(own=dict(type='stdio', command='python', args=['-c', 'pass'])))))
        (self.room / 'server.py').write_text(TOOL)

    def session(self, *moves, tools=('advance', 'dig', 'fails'), web=True, tokens=100000, refuse=None, **fake):
        """The contest after its end, and why it was stopped or None"""
        self.model = localmodel.Messages(moves)
        self.model.refuse = refuse
        self.addCleanup(self.model.close)
        (self.home / 'fake.json').write_text(json.dumps(fake))
        setup = codex.Setup('claude-sonnet-5-5', 'low', web, 'oni', tuple(tools), 240, ('advance',))
        given = dict(ANTHROPIC_BASE_URL=self.model.url, ANTHROPIC_API_KEY='nothing', FAKE_MODEL_URL=self.model.url)
        log = self.room / 'events.jsonl'
        server = claude.Server(PROGRAM, setup, 'You play.', [test_run.sys.executable, '-B', str(self.room / 'server.py')], log, self.home, given, provider='fake')
        contest, stop = codex.Contest(server, codex.Limits(60, 30, tokens), setup, 'Play now.', 'You play.', provider='fake'), None
        try:
            server.start()
            contest.run(self.room)
        except codex.Stop as why:
            stop = why
            contest.interrupt()
        finally:
            server.close()
        self.log = log.read_text(encoding='utf-8')
        self.assertFalse(server.room.path.exists())
        return contest, stop

    def main_requests(self):
        return [r['body'] for r in self.model.requests if not any(t.get('type', '').startswith('web_search') for t in r['body'].get('tools') or [])]

    def test_a_session(self):
        contest, stop = self.session([says('First.'), call('dig', n=1)], [call('advance', n=3), call('dig', n=2)], [call('fails')], [SEARCH], [says('Done.')])
        self.assertIsNone(stop)
        self.assertEqual([(c['tool'], c['arguments'], c['status'], c['result']) for c in contest.calls.values()],
                         [('dig', dict(n=1), 'completed', ['{"did": "dig"}']), ('advance', dict(n=3), 'completed', ['{"did": "advance"}']), ('fails', {}, 'completed', ['{"error": "no"}'])])
        self.assertEqual([(d['tool'], d['arguments']) for d in contest.declined], [('dig', dict(n=2))], 'made before the answer of advance was known')
        self.assertEqual((contest.text, contest.turns[0]['status']), (['First.', 'Done.'], 'completed'))
        self.assertEqual([(s['query'], 'ended' in s) for s in contest.searches.values()], [('oxygen not included cot', True)])

        # What the model is shown: the tools of the game, the search and nothing else, and nothing about this computer or the run.
        for body in self.main_requests():
            self.assertEqual(sorted(t['name'] for t in body['tools']), ['WebSearch', 'mcp__oni__advance', 'mcp__oni__dig', 'mcp__oni__fails'])
            text = json.dumps(body)
            for private in Path.home().name, str(self.room.name), 'fake.json', 'CLAUDE.md', 'OWNNOTE':
                self.assertNotIn(private, text)
        self.assertFalse((self.room / 'hooked').exists())
        self.assertIn('You play.', json.dumps(self.main_requests()[0]['system']))
        self.assertEqual(self.main_requests()[0]['output_config']['effort'], 'low')

        # Every token of every request counts once: 5 of the conversation and the one of the search.
        n = len(self.model.requests)
        self.assertEqual(n, 6)
        total = contest.usage.total
        self.assertEqual((total['inputTokens'], total['cachedInputTokens'], total['cacheWriteInputTokens'], total['outputTokens']), (420 * n + n * (n + 1) // 2, 300 * n, 20 * n, 50 * n))
        self.assertEqual(total['totalTokens'], total['inputTokens'] + total['outputTokens'])

    def test_no_web(self):
        contest, stop = self.session([call('dig')], [says('Done.')], web=False)
        self.assertIsNone(stop)
        self.assertEqual(sorted(t['name'] for t in self.main_requests()[0]['tools']), ['mcp__oni__advance', 'mcp__oni__dig', 'mcp__oni__fails'])

    def test_the_token_budget_stops_before_the_next_call(self):
        contest, stop = self.session([call('dig')], [call('dig')], [call('dig')], [says('Done.')], tokens=900)
        self.assertEqual((stop.code, len(contest.calls), len(self.model.requests)), ('token_limit', 1, 2))

    def test_tools_that_are_not_expected(self):
        contest, stop = self.session([says('Done.')], tools=('advance', 'dig'))
        self.assertEqual(stop.code, 'unexpected_tools')
        self.assertEqual(self.model.requests, [], 'before the model is asked')

    def test_a_refused_request(self):
        contest, stop = self.session([says('Done.')], refuse=429)
        self.assertEqual(stop.code, 'turn_failed' if REAL else 'paid_state')
        self.assertEqual(len(self.model.requests), 1, 'nothing is tried again')

    @unittest.skipIf(REAL, 'only the stand-in can have them')
    def test_a_tool_that_appears(self):
        contest, stop = self.session([says('Done.')], more_tools=['Bash'])
        self.assertEqual((stop.code, stop.detail), ('unexpected_tools', "['Bash']"))

    # ---- the account

    def standing(self, threshold=100, **fake):
        (self.home / 'fake.json').write_text(json.dumps(fake))
        server = claude.Server(FAKE, codex.Setup('claude-sonnet-5-5', 'low', False), '', None, self.room / 'check.jsonl', self.home)
        try:
            server.start()
            return claude.standing(server, threshold)
        finally:
            server.close()

    def test_what_makes_an_account_fit(self):
        good = self.standing()
        self.assertEqual((good['problem'], good['full'], good['plan'], good['windows']), (None, False, 'max', [dict(name='5 hours', used=7, resets='2027-01-01T00:00:00Z'), dict(name='7 days', used=11, resets=None)]))
        self.assertIsNone(self.standing(used=99)['problem'])
        for fake, why, full in (dict(used=100), '100 percent', True), (dict(week=100), '100 percent', True), (dict(extra=True), 'credits could pay', False), (dict(extra=None), 'credits could pay', False), (dict(unknown=True), 'not reported', False), \
                (dict(email=None), 'not signed in', False), (dict(key='ANTHROPIC_API_KEY'), 'not signed in with a Claude subscription', False), (dict(plan=None), 'not signed in with', False):
            with self.subTest(fake):
                got = self.standing(**fake)
                self.assertIn(why, got['problem'])
                self.assertEqual(got['full'], full)
        self.assertIn('80 percent', self.standing(threshold=75, used=80)['problem'])

    def test_what_the_program_may_leave_out(self):
        row = dict(kind='session', percent=5, resets_at=None)
        for answer in {}, dict(rate_limits=None), dict(rate_limits=dict(limits=None)), dict(rate_limits=dict(limits=[])), dict(rate_limits=dict(limits=[dict(row, percent=None)], extra_usage=dict(is_enabled=False))), \
                dict(rate_limits=dict(limits=[row])), dict(rate_limits=dict(limits=[row], extra_usage=None)), dict(rate_limits=dict(limits=[row], extra_usage={})), dict(rate_limits=dict(limits=[row], extra_usage=dict(is_enabled=False)), rate_limits_available=False):
            self.assertTrue(claude.plan(answer)[1], answer)
        self.assertEqual(claude.plan(dict(rate_limits=dict(limits=[row, dict(row, kind='weekly_scoped', scope=dict(model=dict(display_name='Opus')))], extra_usage=dict(is_enabled=False)))),
                         ([dict(name='5 hours', used=5, resets=None), dict(name='7 days, Opus', used=5, resets=None)], None))

    def test_the_environment(self):
        env = claude.environment('home', dict(PATH='p', ANTHROPIC_API_KEY='k', CLAUDE_CODE_OAUTH_TOKEN='t', CLAUDE_CODE_USE_BEDROCK='1', CLAUDECODE='1', OPENAI_API_KEY='k', ANTHROPIC_BASE_URL='u'))
        self.assertEqual({k: v for k, v in env.items() if k not in claude.SETTINGS}, dict(PATH='p', CLAUDE_CONFIG_DIR='home'))

    def test_the_models(self):
        self.assertEqual([(m['id'], m['name']) for m in claude.offered()], [('claude-opus-5-5', 'Opus 5.5'), ('claude-sonnet-5-5', 'Sonnet 5.5'), ('claude-haiku-5-5', 'Haiku 5.5')])
        with self.assertRaises(codex.Stop):
            claude.check_model(codex.Setup('claude-none', 'low', True))
        with self.assertRaises(codex.Stop):
            claude.check_model(codex.Setup('claude-opus-5-5', 'huge', True))


FAKE = [test_run.sys.executable, '-B', str(HERE / 'fakeclaude.py')]
os.environ['ONI_BENCH_CLAUDE'] = FAKE[-1]
PROGRAM = [str(Path.home() / '.local/bin/claude.exe')] if REAL else FAKE

if __name__ == '__main__':
    unittest.main()
