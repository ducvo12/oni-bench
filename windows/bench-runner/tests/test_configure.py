"""get_configure and configure offline: the real server on game/Configurator.cs and Controls.cs, compiled with the stand-ins of stub/, then the whole runner.

This shows the rules for a request, the names and units, and which setter is called when. That the setters and limits are those of the game's own panels is
checked by game/contract.ps1. Neither shows what the game does with a new setting once time runs.
"""
import json
from pathlib import Path
import tempfile
import unittest

import test_run
from test_map import Session
from test_reader import build
from mapworld import worked

import configuration    # noqa: E402  from agent/, which test_run added

GONE = dict(error='object_unavailable')


class Panels(Session):
    """A session whose object IDs come from the stand-in colony. The program starts anew for each call and repeats the earlier ones."""

    def __init__(self, run, *more):
        self.run, self.steps = run, ['panels', *more]
        self.keys = json.loads(run('seen', *self.steps, 'keys')[1][1])
        super().__init__(worked()[0], {key: n for n, key in enumerate(self.keys.values(), 1)})
        self.id = {name: n for n, name in enumerate(self.keys, 1)}

    def step(self, what):
        self.steps.append(what)
        code, lines = self.run('seen', *self.steps)
        assert code == 0, lines
        return json.loads(lines[-1])

    def answer(self, line):
        self.asked.append(line)
        file = f'configure.{len(self.asked) + 1}'
        (self.folder / file).write_text(json.dumps(self.step(line)), encoding='utf-8')
        return file

    def did(self):
        return self.step('did')

    def saved(self):
        return json.loads((self.folder / 'map.state').read_text())

    def call(self, tool, given):
        result = self.server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=tool, arguments=given)))['result']
        return result['isError'], json.loads(result['content'][0]['text'])

    def look(self, name, options=False):
        bad, body = self.call('get_configure', dict(id=self.id[name], **(dict(include_options=True) if options else {})))
        assert not bad and body['id'] == self.id[name], body
        return body

    def set(self, name, /, **settings):
        bad, body = self.call('configure', dict(id=self.id[name], settings=settings))
        assert not bad and body.pop('id') == self.id[name], body
        return body

    def no(self, name, /, **settings):
        bad, body = self.call('configure', dict(id=self.id[name], settings=settings))
        assert bad, body
        return body


class ConfigureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self):
        s = Panels(self.run_reader)
        self.addCleanup(s.room.cleanup)
        return s

    # ---- storage

    def test_storage_bin(self):
        s = self.open()
        short, long = s.look('Storage Bin'), s.look('Storage Bin', True)
        self.assertEqual(short['type'], 'Storage Bin')
        self.assertEqual(list(short['settings']), ['name', 'accepted', 'sweep_only', 'capacity_kg'])
        self.assertEqual(short['settings']['capacity_kg'], dict(type='number', unit='kg', min=0, max=20000, note='The storage limit that the player sets.'))
        self.assertEqual(short['settings']['sweep_only']['type'], 'boolean')
        self.assertNotIn('options', json.dumps(short))
        self.assertEqual(long['settings']['accepted'].pop('options'), ['Copper Ore', 'Granite', 'Iron Ore'], 'discovered, and not forbidden for this one')
        self.assertEqual(long, short)
        self.assertEqual(s.did(), [], 'reading changes nothing')
        self.assertEqual(s.set('Storage Bin', capacity_kg=5000, sweep_only=True), dict(applied=dict(sweep_only=True, capacity_kg=5000)))
        self.assertEqual(s.did(), ['sweep only True', 'capacity 5000'], 'the accepted materials and the name were not touched')
        self.assertEqual(s.set('Storage Bin', accepted=['iron ore', 'Granite', 'Iron Ore']), dict(applied=dict(accepted=['Granite', 'Iron Ore'])))
        self.assertEqual(s.did(), ['accepted Granite,IronOre'], 'a new set, without Copper Ore')
        self.assertEqual(s.set('Storage Bin', accepted=[]), dict(applied=dict(accepted=[])))
        self.assertEqual(s.set('Storage Bin', name='  Ore  '), dict(applied=dict(name='Ore')))

    # ---- errors

    def test_nothing_changes_unless_everything_is_valid(self):
        s = self.open()
        good = dict(sweep_only=True, capacity_kg=100)
        above = dict(error='out_of_range', setting='capacity_kg', min=0, max=20000, unit='kg')

        def wrong(setting, **more):
            return dict(error='invalid_value', setting=setting, **more)
        for bad, error in (
                (dict(capacity=5), dict(error='invalid_setting', setting='capacity', available=['name', 'accepted', 'sweep_only', 'capacity_kg'])),
                (dict(capacity_kg=20001), above), (dict(capacity_kg=-.5), above), (dict(capacity_kg=10 ** 400), above), (dict(capacity_kg=float('inf')), above),
                (dict(capacity_kg='5000'), wrong('capacity_kg')), (dict(capacity_kg=True), wrong('capacity_kg')), (dict(capacity_kg=None), wrong('capacity_kg')),
                (dict(capacity_kg=float('nan')), wrong('capacity_kg')), (dict(sweep_only=1), wrong('sweep_only')), (dict(accepted='Copper Ore'), wrong('accepted')),
                (dict(accepted=['Copper Ore', 'Sandstone']), wrong('accepted', value='"Sandstone"')), (dict(accepted=['Unknownium']), wrong('accepted', value='"Unknownium"')),
                (dict(accepted=[[]]), wrong('accepted', value='[]')), (dict(name=''), wrong('name')), (dict(name='<b>x</b>'), wrong('name')),
                (dict(name='x' * 65), dict(error='out_of_range', setting='name', max_length=64))):
            for settings in dict(good, **bad), dict(bad, **{k: v for k, v in good.items() if k not in bad}):
                body = s.no('Storage Bin', **settings)
                body.pop('message', None)
                self.assertEqual(body, error, bad)
        self.assertEqual(s.no('Storage Bin'), dict(error='empty_settings'))
        self.assertEqual(s.did(), [])
        self.assertEqual(s.set('Storage Bin', **good), dict(applied=good))

    def test_objects_that_cannot_be_configured(self):
        s = self.open()
        for name in 'Hidden Bin', 'Secret Vent':
            self.assertEqual(s.no(name, sweep_only=True), GONE, 'in the fog')
        self.assertEqual(s.call('get_configure', dict(id=s.id['Hidden Bin'], include_options=True)), (True, GONE))
        for name in 'Tile', 'Copper Ore', 'Ada', 'Stone Hatch', 'Steam Vent':
            self.assertEqual(s.no(name, sweep_only=True), dict(error='not_configurable'))
            self.assertEqual(s.no(name), dict(error='not_configurable'), 'before the empty settings')
        asked = len(s.asked)
        for number in 0, -1, 9999, 10 ** 30:
            self.assertEqual(s.call('configure', dict(id=number, settings=dict(sweep_only=True))), (True, GONE))
        self.assertEqual(len(s.asked), asked, 'the game side only hears about IDs that were given out')
        s.set('Storage Bin', sweep_only=True)
        s.steps.append('gone=Storage Bin')
        self.assertEqual(s.no('Storage Bin', sweep_only=False), GONE, 'gone since the last call')
        state = s.saved()
        state['ids'].update({s.keys['Cot'] + ':d70': 900, s.keys['Cot'] + ':d69': 901, 'o999:d70': 902})
        (s.folder / 'map.state').write_text(json.dumps(state))
        self.assertEqual(s.call('get_configure', dict(id=900)), (True, dict(error='not_configurable')), 'an order')
        for number in 901, 902:
            for tool, more in ('get_configure', {}), ('configure', dict(settings=dict(enabled=True))), ('configure', dict(action='x')):
                self.assertEqual(s.call(tool, dict(id=number, **more)), (True, GONE), 'an order that is gone, whether its target is there or not')

    def test_invalid_arguments(self):
        s = self.open()
        for tool, given in (('get_configure', {}), ('get_configure', dict(id='1')), ('get_configure', dict(id=1.0)), ('get_configure', dict(id=True)), ('get_configure', dict(id=1, settings={})),
                            ('get_configure', dict(id=1, include_options=1)), ('get_configure', []), ('configure', dict(id=1, settings=[])),
                            ('configure', dict(id=1, settings=None)), ('configure', dict(id=1, settings={}, include_options=True)), ('configure', dict(id=1, settings=dict(name='x' * 100000)))):
            bad, body = s.call(tool, given)
            self.assertEqual((bad, list(body)), (True, ['error']), given)
        self.assertEqual(s.asked, [])

    def test_a_control_that_fails(self):
        s = self.open()
        self.assertNotIn('incomplete', s.look('Broken Filter'))
        body = s.look('Broken Filter', True)
        self.assertEqual((list(body['settings']), body['incomplete']), (['manual_delivery'], True))
        self.assertNotIn('Exception', json.dumps(body))
        log = [json.loads(line) for line in (s.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(log[-1]['faults'], ['filter: InvalidOperationException'], 'for the operator')
        self.assertEqual(s.no('Broken Filter', filter='Oxygen', manual_delivery=False), dict(error='setting_unavailable', setting='filter', message='This control could not be read.'))
        self.assertEqual(s.did(), [])
        self.assertEqual(s.set('Broken Filter', manual_delivery=False), dict(applied=dict(manual_delivery=False)), 'the others still work')
        s.did()
        body = s.no('Broken Reader', name='New', bit=2, notification_name='Low power')
        self.assertEqual((body['error'], body['setting'], body['applied']), ('not_fully_applied', 'bit', dict(name='New')))
        self.assertEqual(s.did(), ['name New'], 'it stops at the failure')
        s.server.mail.ask = lambda line: 'Error'
        self.assertIn('unknown whether', s.no('Storage Bin', sweep_only=True)['error'])

    # ---- values that wait for a duplicant

    def test_applied_and_pending(self):
        s = self.open()
        self.assertEqual(s.look('Valve')['settings']['flow_rate'], dict(type='integer', unit='g/s', min=0, max=10000, note='A duplicant turns the valve.'))
        self.assertEqual(s.set('Valve', flow_rate=2500), dict(pending=dict(flow_rate=2500)))
        self.assertEqual(s.set('Fast Valve', flow_rate=2500), dict(applied=dict(flow_rate=2500)))
        self.assertEqual(s.did(), ['flow 2.5', 'flow 2.5'])
        self.assertEqual(s.set('Door', door_state='locked'), dict(pending=dict(door_state='locked')))
        self.assertEqual(s.set('Door', door_state='locked'), dict(pending=dict(door_state='locked')), 'asking twice does not take it back')
        self.assertEqual(s.set('Door', door_state='auto'), dict(applied=dict(door_state='auto')), 'back before anybody came')
        self.assertEqual(s.did(), ['door Locked', 'door Auto'])
        self.assertEqual(s.set('Manual Generator', enabled=False, refill_percent=80, auto_disinfect=False),
                         dict(applied=dict(refill_percent=80, auto_disinfect=False), pending=dict(enabled=False)))
        self.assertEqual(s.did(), ['slider 80', 'enable switch', 'no disinfecting'])
        self.assertEqual(s.set('Manual Generator', enabled=False), dict(pending=dict(enabled=False)))
        self.assertEqual(s.set('Manual Generator', enabled=True), dict(applied=dict(enabled=True)))
        self.assertEqual(s.did(), ['enable switch'])
        self.assertEqual(s.set('Switch', switched_on=True), dict(pending=dict(switched_on=True)))
        self.assertEqual(s.look('Wired Switch')['settings']['switched_on']['unavailable'], 'Automation controls this switch.')
        self.assertEqual(s.no('Wired Switch', switched_on=True), dict(error='setting_unavailable', setting='switched_on', message='Automation controls this switch.'))
        self.assertEqual(s.set('Suit Dock', request_suit=True), dict(pending=dict(request_suit=True)))
        self.assertEqual(s.set('Suit Dock', request_suit=False), dict(applied=dict(request_suit=False)))

    def test_farm_tile(self):
        s = self.open()
        self.assertEqual(s.look('Farm Tile', True)['settings']['plant']['options'], [dict(name='BasicPlant', in_stock=3), dict(name='OtherPlant', in_stock=0, available=False)])
        self.assertEqual(s.set('Farm Tile', plant='BasicPlant'), dict(pending=dict(plant='BasicPlant')))
        self.assertEqual([d for d in s.did() if 'preview' not in d], ['order BasicPlantSeed'])
        self.assertEqual(s.set('Farm Tile', plant='BasicPlant'), dict(pending=dict(plant='BasicPlant')))
        self.assertEqual(s.did(), [], 'already on its way')
        self.assertEqual(s.set('Farm Tile', plant=None), dict(applied=dict(plant=None)))
        self.assertEqual(s.did(), ['order cancelled'])
        for name, plant in ('Farm Tile', 'OtherPlant'), ('Small Farm Tile', 'BasicPlant'), ('Full Farm Tile', 'BasicPlant'):
            self.assertEqual(s.no(name, plant=plant)['error'], 'setting_unavailable', name)
        self.assertEqual([d for d in s.did() if 'preview' not in d], [])

    # ---- limits that depend on each other

    def test_thresholds(self):
        s = self.open()
        found = s.look('Thermo Sensor')['settings']
        self.assertEqual(found['threshold'], dict(type='number', unit='°C', min=-273.15, max=9725.85))
        self.assertEqual(found['activate']['choices'], ['above', 'below'])
        self.assertEqual(s.set('Thermo Sensor', threshold=26.85, activate='above'), dict(applied=dict(threshold=26.85, activate='above')))
        self.assertEqual(s.did(), ['threshold 300.00', 'above True'])
        self.assertEqual(s.no('Thermo Sensor', threshold=-274)['min'], -273.15)
        self.assertEqual(s.no('Thermo Sensor', activate='higher')['choices'], ['above', 'below'])
        # 50 and 20 before
        self.assertEqual(s.no('Smart Battery', low_threshold=60), dict(error='conflicting_settings', setting='low_threshold', message='low_threshold would be above high_threshold.',
                                                                      low_threshold=60, high_threshold=50))
        self.assertEqual(s.no('Smart Battery', high_threshold=30, low_threshold=40)['error'], 'conflicting_settings')
        self.assertEqual(s.no('Smart Battery', high_threshold=30.5)['error'], 'invalid_value')
        self.assertEqual(s.did(), [])
        for high, low in (90, 70), (10, 5), (95, 95):
            self.assertEqual(s.set('Smart Battery', low_threshold=low, high_threshold=high), dict(applied=dict(high_threshold=high, low_threshold=low)))
            self.assertNotIn('UPSIDE DOWN', s.did())

    def test_timer(self):
        s = self.open()
        self.assertEqual({k: v.get('unit') for k, v in s.look('Timer')['settings'].items()}, dict(duration_unit=None, green_duration='cycles', red_duration='cycles'))
        body = s.no('Timer', duration_unit='seconds')
        self.assertEqual((body['error'], body['setting'], body['max'], body['unit']), ('conflicting_settings', 'duration_unit', 600, 's'))
        self.assertEqual(s.no('Timer', green_duration=11)['max'], 10)
        self.assertEqual(s.no('Timer', duration_unit='seconds', green_duration=5, red_duration=601)['max'], 600)
        self.assertEqual(s.set('Timer', duration_unit='seconds', red_duration=30), dict(applied=dict(duration_unit='seconds', red_duration=30)))
        self.assertEqual(s.set('Timer', green_duration=600), dict(applied=dict(green_duration=600)), 'the new unit stays')
        self.assertEqual(s.set('Timer', duration_unit='cycles', green_duration=1.5)['applied']['green_duration'], 1.5)

    # ---- recipes, duplicants, places

    def test_recipes(self):
        s = self.open()
        found = s.look('Refinery', True)['settings']['recipes']
        self.assertEqual({o['name']: o.get('available', True) for o in found['options']}, {'Copper (Copper Ore)': True, 'Copper (Sandstone)': True, 'Iron': True, 'Steel': False})
        self.assertEqual(found['options'][0], dict(name='Copper (Copper Ore)', ingredients=['100 kg Copper Ore'], products=['50 kg Copper'], seconds=40))
        self.assertEqual(found['values'], {'type': 'integer', 'min': 0, 'max': 99, 'or': 'forever'})
        self.assertNotIn('Unknownium', json.dumps(found), 'not discovered')
        self.assertEqual(s.set('Refinery', recipes={'Iron': 5, 'copper (sandstone)': 'forever'}), dict(applied=dict(recipes={'Iron': 5, 'Copper (Sandstone)': 'forever'})))
        self.assertEqual(s.did(), ['recipe d 5', 'recipe b -1'])
        for bad, error in (({'Iron': 100}, 'out_of_range'), ({'Iron': 'always'}, 'invalid_value'), ({'Iron': 1, 'Copper': 1}, 'invalid_value'), ({}, 'invalid_value'),
                           ({'Iron': 1, 'Steel': 1}, 'setting_unavailable'), ({'Iron': 1, 'Copper (Unknownium)': 1}, 'invalid_value')):
            self.assertEqual(s.no('Refinery', recipes=bad)['error'], error, bad)
        self.assertEqual(s.did(), [])

    def test_duplicants_have_their_shared_ids(self):
        s = self.open()
        ada, cot = s.id['Ada'], s.id['Cot']
        self.assertEqual(s.look('Bed', True)['settings']['owner']['options'], [dict(id=ada, name='Ada')])
        self.assertEqual([o if isinstance(o, str) else o['name'] for o in s.look('Public Bed', True)['settings']['owner']['options']], ['public', 'Ada'])
        self.assertEqual(s.set('Bed', owner=ada), dict(applied=dict(owner=ada)))
        self.assertEqual(s.set('Public Bed', owner='public'), dict(applied=dict(owner='public')))
        self.assertEqual(s.set('Bed', owner=None), dict(applied=dict(owner=None)))
        for wrong in cot, 9999, 'Ada', True, [ada]:
            self.assertEqual(s.no('Bed', owner=wrong)['error'], 'invalid_value', wrong)
        self.assertEqual([d for d in s.did() if d != 'unassign'], ['assign Ada', 'assign public'])
        found = s.look('Door', True)['settings']['access']
        self.assertEqual(found['options'], [dict(id=ada, name='Ada'), 'MorbRover', 'ScoutRover'])
        self.assertEqual(found['values']['choices'], ['both', 'up', 'down', 'neither', 'default'], 'the door lies on its side')
        self.assertEqual(s.set('Door', access={str(ada): 'neither', 'ScoutRover': 'up'}, default_access=dict(duplicants='down')),
                         dict(applied=dict(default_access=dict(duplicants='down'), access={str(ada): 'neither', 'ScoutRover': 'up'})))
        self.assertEqual(s.did(), ['default Standard GoRight', 'access Ada Neither', 'access ScoutRover GoLeft'])
        self.assertEqual(s.no('Door', access={'9999': 'both'})['error'], 'invalid_value')

    def test_new_objects_get_new_ids(self):
        """An object that no tool has named yet is numbered when it is first returned, and only then."""
        s = self.open()
        state = s.saved()
        last, key = state['last'], s.keys['Ada']
        del state['ids'][key]
        (s.folder / 'map.state').write_text(json.dumps(state))
        s.look('Bed')
        self.assertEqual(s.saved(), state, 'nothing was named')
        self.assertEqual(s.look('Bed', True)['settings']['owner']['options'], [dict(id=last + 1, name='Ada')])
        self.assertEqual((s.saved()['ids'][key], s.saved()['last']), (last + 1, last + 1))
        self.assertEqual(s.set('Bed', owner=last + 1), dict(applied=dict(owner=last + 1)))
        self.assertEqual({k: v for k, v in s.saved().items() if k not in ('ids', 'last')}, {k: v for k, v in state.items() if k not in ('ids', 'last')}, 'views and alerts stay')

    def test_geysers_and_places(self):
        s = self.open()
        vent = s.id['Steam Vent']
        self.assertEqual(s.look('Geotuner', True)['settings']['geyser']['options'], [dict(id=vent, name='Steam Vent')], 'not the one in the fog')
        self.assertEqual(s.set('Geotuner', geyser=vent), dict(pending=dict(geyser=vent)))
        self.assertEqual(s.no('Geotuner', geyser=s.id['Secret Vent'])['error'], 'invalid_value')
        found = s.look('Launcher', True)['settings']['destination']
        self.assertEqual((found['type'], found['options']), ('location', [dict(name='Planetoid 2', q=2, r=1)]))
        s.did()
        self.assertEqual(s.set('Launcher', destination=dict(q=2, r=1), launch_mass_kg=50), dict(applied=dict(launch_mass_kg=50, destination=dict(q=2, r=1))))
        self.assertEqual(s.did(), ['trigger 161772031', 'destination q2 r1'])
        for wrong in dict(q=7, r=1), dict(q=50, r=50), dict(q=1), dict(q=1.5, r=1), dict(q=10 ** 40, r=1), [2, 1], 'Planetoid 2':
            self.assertEqual(s.no('Launcher', destination=wrong)['error'], 'invalid_value', wrong)

    def test_automation_and_looks(self):
        s = self.open()
        self.assertEqual(s.set('Ribbon Reader', bit=4), dict(applied=dict(bit=4)))
        self.assertEqual(s.set('Counter', count=3, advanced_mode=True), dict(applied=dict(count=3, advanced_mode=True)))
        self.assertEqual(s.did(), ['bit 3', 'counter 3/3 False', 'counter 3/3 True'])
        self.assertEqual(s.set('Notifier', notification_name='Low power', notification_type='bad'), dict(applied=dict(notification_name='Low power', notification_type='bad')))
        self.assertEqual(list(s.look('Notifier')['settings']), ['notification_name', 'notification_text', 'notification_type', 'pause', 'zoom'])
        self.assertEqual(s.set('Redirector', radbolt_direction='down_left'), dict(applied=dict(radbolt_direction='down_left')))
        self.assertEqual(s.set('Critter Sensor', count_eggs=True), dict(applied=dict(count_eggs=True)))
        self.assertEqual(s.set('Gas Filter', filter='Oxygen'), dict(applied=dict(filter='Oxygen')))
        self.assertEqual(s.set('Gas Filter', filter=None), dict(applied=dict(filter=None)))
        self.assertEqual(s.look('Pixel Pack', True)['settings']['active_color_1']['options'], ['#000000', '#FF0000', '#00FF00'])
        s.did()
        self.assertEqual(s.set('Pixel Pack', active_color_1='#00ff00'), dict(applied=dict(active_color_1='#00FF00')))
        self.assertEqual(s.did(), ['colors 10/0'])

    def test_tool_descriptions(self):
        s = self.open()
        look, change = (t for t in s.server.session.tools if t['name'] in ('get_configure', 'configure'))
        self.assertEqual([look, change], configuration.TOOLS)
        for code in 'object_unavailable', 'not_configurable':
            self.assertIn(code, look['description'])
        for code in ('object_unavailable', 'not_configurable', 'empty_settings', 'invalid_setting', 'invalid_value', 'out_of_range', 'conflicting_settings', 'setting_unavailable',
                     'not_fully_applied', 'applied', 'pending', 'invalid_request', 'invalid_action', 'action_unavailable', 'copy_unavailable', 'settings', 'action', 'copy_from'):
            self.assertIn(f'`{code}`', change['description'])
        self.assertIn('`actions`', look['description'])
        self.assertEqual((change['inputSchema']['required'], list(change['inputSchema']['properties'])), (['id'], ['id', 'settings', 'action', 'copy_from']))


class RunnerTest(test_run.RunTest):
    test_rehearsal = test_trial = test_limits_and_early_ends = None     # these belong to test_run

    def test_configure_through_the_runner(self):
        """Rehearsal.exe with the profile, and the real server. The game, Codex and the model are stand-ins."""
        done = self.attend('trial', 'configure', '--set', 'profile=map-v1')
        self.assertIsNone(done['stopped'], done['stopped'])
        self.assertEqual([c['tool'] for c in done['toolCalls']], ['get_map', 'get_configure', *['configure'] * 6, 'submit'])
        _, look, good, bad, gone, act, copy, both = (json.loads(c['result'][0]) for c in done['toolCalls'][:8])
        self.assertEqual(look, dict(id=1, type='Storage Bin', settings=dict(sweep_only=dict(type='boolean'))))
        self.assertEqual(good, dict(id=1, applied=dict(sweep_only=True, name='Größe "|" €')))
        self.assertEqual(bad, dict(error='out_of_range', setting='capacity_kg', min=0, max=20000))
        self.assertEqual(gone, GONE)
        self.assertEqual((act, copy, both['error']), (dict(id=1, pending=dict(action='empty_storage')), dict(id=1, applied=dict(copy_from=1)), 'invalid_request'))
        log = (self.folder / 'calls.log').read_text(encoding='utf-8-sig')
        self.assertEqual((log.count('get_configure|'), log.count('|configure|') + log.count('\nconfigure|')), (1, 4), 'the unknown ID and the mixed request never became a call')
        self.assertEqual((self.folder / 'commands.log').read_text().split('\n')[:-1], ['load', 'advance 15 1 Standard', 'save'], 'no time passes')


if __name__ == '__main__':
    unittest.main()
