"""Configs offline: the default is the baseline of the first five-cot trial, a different profile leaves nothing behind, and bad choices start nothing."""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_run
from test_run import HERE, codex, config, contestant
import server           # noqa: E402  from agent/, which test_run added

LAB = str(HERE / 'fixture/configs/lab.json')


MAP = 'x0|100\nground|s|Sandstone\nthing|Printing Pod|104|107|206|209\n' + '\n'.join(f'row|{y}|{"s" * 20}' for y in range(210, 204, -1))
SIX = ('get_sandstone', 'get_cots', 'dig', 'build_cot', 'wait', 'submit')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class ConfigTest(unittest.TestCase):
    def test_default_is_the_baseline(self):
        """The values and texts of the first live trial. A change here makes later runs incomparable with it."""
        run = config.resolve()
        setup, limits, base = contestant.session_of(run)
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'map').write_text(MAP)
            contestant.prompt(Path(t), run)
            self.assertEqual(hashlib.sha256((Path(t) / 'prompt.txt').read_text(encoding='utf-8').encode()).hexdigest(), '5245e52a75f004591fabf768b437cfa5f90f5e19ec1dd93189564b480dd417fd')
        self.assertEqual((setup.model, setup.effort, setup.server, setup.tools), ('gpt-6.2-sol', 'low', 'oni', SIX))
        self.assertEqual(dataclasses.asdict(limits), dict(wall_s=900, idle_s=240, total_tokens=100000, used_percent=50))
        self.assertEqual(digest(codex.contest_settings('c', setup, ['p', 's'], ['x'])), 'f4254892121c0d9e04d0b290f1aebadedcb2030b6c29f33333be5911fc934d46')
        self.assertEqual(digest(server.TOOLS), 'd4434ca430b30397efad96954ee7bce85f8828b05f7c73abed20f8dace12e11b')
        self.assertEqual((run['settings']['speed'], run['settings']['game_seconds'], run['save']['duplicants']), (3, 300, 3))

    def test_the_same_run_with_the_other_profile(self):
        """map-v1 has no wait, so it comes with the text for advance. Everything else is that of the baseline."""
        ours, base = config.resolve('map-v1'), config.resolve()
        self.assertEqual({k: v for k, v in ours['settings'].items() if v != base['settings'][k]}, dict(profile='map-v1', objective='five-cots-advance'))
        texts = [(HERE.parent / f'objectives/{n}.txt').read_text(encoding='utf-8') for n in ('five-cots', 'five-cots-advance')]
        self.assertEqual(texts[0].replace('wait submit', 'advance submit').replace('while wait runs. All waits', 'while advance runs. All advances'), texts[1])
        setup, limits, _ = contestant.session_of(ours)
        self.assertEqual((setup.alone, setup.tool_timeout_s, limits.idle_s), (('advance',), 260, 260), 'an advance can take the whole time at once')
        self.assertEqual(contestant.session_of(base)[0].alone, ())
        self.assertTrue({'advance', 'get_events', 'batch'} <= set(setup.tools) and 'wait' not in setup.tools)
        with self.assertRaises(config.Invalid):
            config.resolve('five-cots', dict(profile='map-v1'))

    def test_overrides(self):
        run = config.resolve('five-cots', dict(model='gpt-6.3-astra', effort='high', web=False, speed=1, game_seconds=900, tokens=5000, wall_minutes=30))
        setup, limits, base = contestant.session_of(run)
        self.assertEqual((setup.model, setup.effort, setup.web, limits.wall_s, limits.total_tokens), ('gpt-6.3-astra', 'high', False, 1800, 5000))
        self.assertEqual(setup.tool_timeout_s, 660)     # one 600 s wait at 1x, and a minute
        self.assertNotIn('web', base)
        self.assertEqual(codex.contest_settings('c', setup)['web_search'], 'disabled')
        self.assertNotEqual(run['id'], config.resolve()['id'])
        slow = config.resolve(str(HERE / 'fixture/configs/lab-slow.json'))
        self.assertEqual((slow['settings']['speed'], slow['settings']['game_seconds']), (1, 40))

    def test_invalid_choices_start_nothing(self):
        """Through the runner itself, which must stop before it makes a session."""
        with tempfile.TemporaryDirectory(dir=HERE) as t:
            bad = Path(t)           # as deep in the project as the fixture, whose paths are relative
            shutil.copytree(HERE / 'fixture', bad, dirs_exist_ok=True)
            for name, change in dict(extra=dict(sped=2), none=dict(based_on='gone'), loop=dict(based_on='loop')).items():
                (bad / f'configs/{name}.json').write_text(json.dumps(dict(json.loads(Path(LAB).read_text()), **change)))
            (bad / 'configs/part.json').write_text('{"speed": 2}')
            profile = json.loads((bad / 'profiles/lab.json').read_text())
            for name, change in dict(lies=dict(tools=['look', 'finish']), newer=dict(bridge='run-calls/2'), more=dict(calls=['wait', 'build_bed'])).items():
                (bad / f'profiles/{name}.json').write_text(json.dumps(dict(profile, name=name, **change)))
            (bad / 'saves.json').write_text(json.dumps(dict(json.loads((bad / 'saves.json').read_text()), other=dict(
                path='bench-runner/tests/fixture/mock.sav', sha256='0' * 64, duplicants=5))))
            here = str(bad / 'configs/lab.json')
            cases = [
                (['--config', 'nope'], 'config not found'), (['--config', ''], 'bad config name'), (['--config', '../configs/five-cots'], 'bad config name'),
                (['--set', 'speed=6'], 'speed must be 1 to 3'), (['--set', 'speed=fast'], 'speed must be int'), (['--set', 'web=1'], 'web must be bool'),
                (['--set', 'sped=2'], 'use key=value'), (['--set', 'speed=2', '--set', 'speed=3'], 'each key once'), (['--set'], 'needs a value'),
                (['--set', 'game_seconds=0'], 'game_seconds must be'), (['--set', 'profile=lab'], 'profile not found'), (['--set', 'save=mock'], 'unknown save'),
                (['--set', 'model=gpt-0'], 'gpt-0 with low effort is not'), (['--set', 'effort=extreme'], 'extreme effort is not'), (['extra'], 'use list or show'),
                (['--config', str(bad / 'configs/extra.json')], "unknown ['sped']"), (['--config', str(bad / 'configs/none.json')], 'config not found'),
                (['--config', str(bad / 'configs/loop.json')], 'based on itself'), (['--config', str(bad / 'configs/part.json')], 'unknown or missing'),
                (['--config', here, '--set', 'profile=lies'], 'promises the tools'), (['--config', here, '--set', 'profile=newer'], 'This build has run-calls/1'),
                (['--config', here, '--set', 'profile=more'], 'does not handle: build_bed'), (['--config', here, '--set', 'save=other'], 'not the listed file')]
            env = dict(os.environ, RUN_REHEARSAL=t)
            for options, why in cases:
                with self.subTest(options):
                    p = subprocess.run([str(HERE.parent / 'game/Rehearsal.exe'), 'attend', 'trial', *options], cwd=t, env=env, capture_output=True, encoding='utf-8')
                    self.assertEqual(p.returncode, 2, p.stdout)
                    self.assertTrue(p.stdout.startswith('INVALID'), p.stdout)
                    self.assertIn(why, p.stdout)
            p = subprocess.run([str(HERE.parent / 'game/Rehearsal.exe'), 'attend', 'rehearse', '--config', LAB], cwd=t, env=env, capture_output=True, encoding='utf-8')
            self.assertIn('no rehearsal script', p.stdout)
            self.assertEqual(list(Path(t).glob('offline-*')), [])      # where the test build puts its sessions

    def test_a_changed_file_or_config_stops_the_contestant(self):
        with tempfile.TemporaryDirectory() as t:
            saved, run = Path(t) / 'config.json', config.resolve()
            run['settings']['tokens'] = 1
            saved.write_text(json.dumps(run))
            self.assertRaisesRegex(config.Invalid, 'was changed', config.of_session, t)
            run['files']['bench-runner/agent/server.py'] = '0' * 64
            saved.write_text(json.dumps(dict(run, id=config.identity(run))))
            self.assertRaisesRegex(config.Invalid, 'changed since', config.of_session, t)


class SwitchTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def one(self, scenario, *options):
        done = self.attend('trial', scenario, *options)
        first = json.loads((self.folder / 'model.json').read_text())[0]
        for item in first['input']:
            item.pop('id', None)        # random
        self.assertIsNone(done['stopped'], done['stopped'])
        return done, dict(
            config=json.loads((self.folder / 'config.json').read_text(encoding='utf-8-sig')), prompt=(self.folder / 'prompt.txt').read_bytes(),
            asked=[first.get(k) for k in ('model', 'reasoning', 'instructions', 'tools', 'input')], commands=(self.folder / 'commands.log').read_text().split('\n')[:-1],
            said=[(c['tool'], c['result'][0]) for c in done['toolCalls']], limits=done['limits'], input=(self.folder / 'Input.sav').read_bytes())

    def test_baseline_other_baseline(self):
        built = [HERE.parent / 'game' / n for n in ('Rehearsal.exe', 'BenchRunner.exe', 'RunHelper.dll')]
        hashes = [config.digest(f) for f in built]
        _, before = self.one('trial')
        done, lab = self.one('lab', '--config', LAB, '--set', 'tokens=60000')
        _, after = self.one('trial')
        self.assertEqual([config.digest(f) for f in built], hashes)
        for part in before:
            self.assertTrue(before[part] == after[part], part)
        self.assertEqual(before['commands'], ['load', 'advance 15 1 Standard', 'advance 30 3 Standard', 'advance 60 3 Standard', 'save'])

        self.assertEqual(lab['commands'], ['load', 'advance 15 1 Standard', 'advance 30 2 Standard', 'save'])
        self.assertEqual(lab['said'], [('look', '820'), ('step', '9.9'), ('step', 'Error'), ('poke', 'Error'), ('finish', 'Submitted')])
        self.assertEqual((lab['asked'][0], lab['asked'][1]['effort']), ('gpt-6.1-terra', 'medium'))
        shown = json.dumps(lab['asked'])
        self.assertIn('You are testing the lab server.', shown)
        for foreign in 'get_sandstone', 'build_cot', 'web_search', 'mcp__oni', 'Oxygen':
            self.assertNotIn(foreign, shown)
            self.assertIn(foreign, json.dumps(before['asked']))
        self.assertEqual(lab['prompt'].decode().split(), 'You are testing the lab server. Look once, then finish. You have 40 game seconds and 5 minutes.'.split())
        self.assertEqual((lab['limits']['wall_s'], lab['limits']['total_tokens']), (300, 60000))
        self.assertEqual(lab['input'], (HERE / 'fixture/mock.sav').read_bytes())
        self.assertEqual(lab['config']['overrides'], dict(tokens=60000))
        self.assertEqual(done['configId'], lab['config']['id'])
        self.assertEqual(done['promptSha256'], config.digest(self.lab_folder / 'prompt.txt'))
        self.assertIn('not a call of this profile', (self.lab_folder / 'calls.log').read_text(encoding='utf-8-sig'))

    def attend(self, kind, scenario, *options):
        done = super().attend(kind, scenario, *options)
        if scenario == 'lab':
            self.lab_folder = self.folder
        return done


if __name__ == '__main__':
    unittest.main()
