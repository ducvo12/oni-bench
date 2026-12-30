"""One-time actions, copying, rockets, the star map, looks and the Automated Notifier, offline: the real server on game/Actions.cs, Controls.cs, Configurator.cs,
InspectReader.cs and NotifierWatch.cs, compiled with the stand-ins of stub/.

This shows which buttons are offered, which method is called when, and what the answers say. That the buttons, conditions and methods are those of the game's own
panels is checked by game/contract.ps1. Neither shows what the game does with them, or how a duplicant carries them out.
"""
import base64
import json
from pathlib import Path
import tempfile
import unittest

import test_run         # noqa: F401  adds agent/ to the path
from test_configure import GONE, Panels
from test_inspect import Things
from test_reader import build

import notifiers        # noqa: E402  from agent/, which test_run added

WORKS = 'works', 'board=3@1', 'reveal=124,0,8,20'       # the control station is inside the rocket


class Works(Panels):
    def __init__(self, run):
        super().__init__(run, *WORKS)

    def act(self, name, action):
        bad, body = self.call('configure', dict(id=self.id[name], action=action))
        assert not bad and body.pop('id') == self.id[name], body
        return body

    def copy(self, name, source):
        bad, body = self.call('configure', dict(id=self.id[name], copy_from=self.id[source]))
        assert not bad and body.pop('id') == self.id[name], body
        return body

    def fails(self, name, /, **given):
        bad, body = self.call('configure', dict(id=self.id[name], **given))
        assert bad, body
        return body

    def actions(self, name):
        return self.look(name).get('actions', {})

    def then(self, *events):
        self.steps += events


class ActionsTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.run_reader = staticmethod(build(Path(cls.room.name)))

    @classmethod
    def tearDownClass(cls):
        cls.room.cleanup()

    def open(self):
        s = Works(self.run_reader)
        self.addCleanup(s.room.cleanup)
        return s

    def inspect(self, *known, steps=()):
        s = Things(self.run_reader, *known, steps=[*WORKS, *steps])
        self.addCleanup(s.room.cleanup)
        return s

    def pending(self, name):
        return dict(pending=dict(action=name))

    def done(self, name):
        return dict(applied=dict(action=name))

    # ---- exactly one of settings, action, copy_from

    def test_exactly_one_operation(self):
        s = self.open()
        one = dict(settings=dict(sweep_only=True), action='empty_storage', copy_from=s.id['Second Bin'])
        for names in (), ('settings', 'action'), ('settings', 'copy_from'), ('action', 'copy_from'), tuple(one):
            body = s.fails('Storage Bin', **{n: one[n] for n in names})
            self.assertEqual(body, dict(error='invalid_request', message='Give exactly one of settings, action and copy_from.'), names)
        self.assertEqual(s.fails('Storage Bin', settings=None, action='empty_storage')['error'], 'invalid_request', 'null is given too')
        for given in dict(action=None), dict(action=5), dict(copy_from='57'), dict(copy_from=True), dict(copy_from=1.0), dict(copy_from=None), dict(copy_from=[1]):
            self.assertEqual(list(s.fails('Storage Bin', **given)), ['error'], given)
        self.assertEqual(s.asked, [], 'refused before the game hears of it')
        # The game side has the same rule.
        for given in {}, dict(settings={}, ids={}, action='x'), dict(action='x', copy_from='o1'):
            coded = base64.urlsafe_b64encode(json.dumps(given).encode()).decode().rstrip('=')
            self.assertEqual(s.step(f'configure|{s.keys["Storage Bin"]}|{coded}'), dict(error='invalid_request'))
        self.assertEqual(s.did(), [])

    # ---- actions

    def test_buttons_of_the_menu(self):
        s = self.open()
        self.assertEqual(s.look('Gas Tank'), dict(id=s.id['Gas Tank'], type='Gas Tank', settings={}, actions=dict(empty_storage=dict(note='Drop everything that is stored'))))
        self.assertEqual(s.did(), [], 'looking presses nothing')
        self.assertEqual(s.act('Gas Tank', 'empty_storage'), self.pending('empty_storage'))
        self.assertEqual(s.actions('Gas Tank'), dict(cancel_empty=dict(note='Take back the order')))
        self.assertEqual(s.fails('Gas Tank', action='empty_storage'), dict(error='invalid_action', action='empty_storage', available=['cancel_empty']), 'it is ordered already')
        self.assertEqual(s.act('Gas Tank', 'cancel_empty'), self.done('cancel_empty'))
        self.assertEqual(s.did(), ['Empty Storage', 'Cancel Empty'])
        for name, action, button in ('Desalinator', 'empty_desalinator', 'Empty Desalinator'), ('Outhouse', 'clean_toilet', 'Clean Toilet'):
            self.assertEqual(s.act(name, action), self.pending(action))
            self.assertEqual(s.did(), [button])
            self.assertEqual(s.fails(name, action=action), dict(error='not_configurable'), 'the button is gone while somebody is on it')
        self.assertEqual(s.act('Wild Plant', 'uproot'), self.pending('uproot'))
        self.assertEqual(list(s.actions('Wild Plant')), ['cancel_uproot'])
        self.assertEqual(s.act('Beeta Hive', 'cancel_autoharvest'), self.done('cancel_autoharvest'))
        self.assertEqual(s.act('Beeta Hive', 'enable_autoharvest'), self.pending('enable_autoharvest'))
        self.assertEqual(s.step('menu'), 0, 'the menu that the game shows has no more buttons than before')

    def test_an_action_that_is_not_allowed_now(self):
        s = self.open()
        why = 'It must be wrangled first'
        self.assertEqual(s.actions('Pip'), dict(wrangle=dict(note='Capture it'), attack=dict(note='Attack it'), meatify=dict(unavailable=why)))
        self.assertEqual(s.fails('Pip', action='meatify'), dict(error='action_unavailable', action='meatify', message=why))
        self.assertEqual(s.fails('Hot Pump', action='start')['error'], 'action_unavailable', 'the game would show a film and stop the clock')
        self.assertEqual(s.fails('Button Box', action='explode_2')['error'], 'action_unavailable')
        self.assertEqual(s.did(), [])
        self.assertEqual([s.act('Pip', 'wrangle'), s.act('Pip', 'attack')], [self.pending('wrangle'), self.pending('attack')])
        self.assertEqual(s.did(), ['Wrangle', 'Attack'])

    def test_side_buttons(self):
        s = self.open()
        self.assertEqual(s.actions('Locker'), dict(rummage=dict(note='Look inside')), 'not the camera and not the development tool')
        self.assertEqual(s.act('Locker', 'rummage'), self.pending('rummage'))
        self.assertEqual(s.act('Locker', 'cancel_rummage'), self.done('cancel_rummage'))
        self.assertEqual(s.call('get_configure', dict(id=s.id['Emptied Locker'])), (True, dict(error='not_configurable')))
        self.assertEqual(s.act('New Vent', 'analyze'), self.pending('analyze'))
        self.assertEqual(s.act('New Vent', 'cancel_analysis'), self.done('cancel_analysis'))
        self.assertEqual(s.act('Cryotank', 'defrost_friend'), self.pending('defrost_friend'))
        self.assertEqual(s.act('Gravitas Locker', 'open'), self.pending('open'))
        self.assertEqual(s.act('Gravitas Locker', 'open'), self.done('open'), 'the same button takes the order back')
        self.assertEqual(s.act('Heat Pump', 'start'), self.done('start'))
        self.assertEqual(s.did(), ['press Rummage', 'press Cancel Rummage', 'study True', 'study False', 'press Defrost Friend', 'press Open', 'press Open', 'press Start'])
        self.assertEqual(s.act('Tear Opener', 'fire'), self.done('fire'))
        self.assertEqual(s.did(), ['fire True'], 'without the question in between')

    def test_side_screens(self):
        s = self.open()
        self.assertEqual(s.act('Vacillator', 'complete_neural_process'), self.done('complete_neural_process'))
        self.assertEqual(s.act('Vacillator', 'recharge'), self.pending('recharge'))
        self.assertEqual(s.act('Vacillator', 'cancel_recharge'), self.done('cancel_recharge'))
        self.assertEqual(s.act('Teleporter', 'teleport'), self.done('teleport'))
        self.assertEqual(list(s.actions('Teleporter')), ['cancel_teleport'])
        self.assertEqual(s.act('Teleporter', 'cancel_teleport'), self.done('cancel_teleport'))
        self.assertEqual(s.act('Dispenser', 'dispense_item'), self.pending('dispense_item'))
        self.assertEqual(s.act('Dispenser', 'cancel_order'), self.done('cancel_order'))
        self.assertEqual(s.act('Sealed Door', 'submit_bioscan'), self.pending('submit_bioscan'))
        self.assertEqual(s.did(), ['work time 0', 'recharge True', 'recharge False', 'warp', 'no warp', 'dispense', 'no dispense', 'unseal'])
        self.assertEqual([s.act('Counter', 'reset_counter'), s.act('Timer', 'reset_timer'), s.act('Meter Valve', 'reset_amount'), s.act('Monument Base', 'rotate')],
                         [self.done('reset_counter'), self.done('reset_timer'), self.done('reset_amount'), self.done('rotate')])
        self.assertEqual(s.did(), ['counter reset', 'timer reset', 'amount reset', 'rotate R90'])
        self.assertEqual(s.fails('Suit Dock', action='undock_suit'), dict(error='action_unavailable', action='undock_suit', message='There is no suit here.'))
        self.assertEqual(s.act('Full Dock', 'undock_suit'), self.done('undock_suit'))
        self.assertEqual(s.did(), ['drop suit'])

    def test_what_stands_in_a_receptacle(self):
        s = self.open()
        self.assertEqual(s.actions('Farm Tile'), {})
        self.assertEqual(s.actions('Full Farm Tile'), dict(uproot=dict(note='A duplicant removes Mealwood.')))
        self.assertEqual(s.act('Full Farm Tile', 'uproot'), self.pending('uproot'))
        self.assertEqual(s.act('Full Farm Tile', 'cancel_uproot'), self.done('cancel_uproot'))
        self.assertEqual(s.act('Aquarium', 'remove'), self.done('remove'))
        self.assertEqual(s.actions('Aquarium'), {})
        self.assertEqual(s.did(), ['remove occupant', 'cancel uproot', 'remove occupant'])

    def test_actions_of_objects_without_any(self):
        s = self.open()
        self.assertNotIn('actions', s.look('Storage Bin'))
        self.assertEqual(s.fails('Storage Bin', action='empty_storage'), dict(error='invalid_action', action='empty_storage', available=[]))
        self.assertEqual(len(s.fails('Storage Bin', action='x' * 500)['action']), 60)
        for name in 'Hidden Bin', 'Secret Vent':
            self.assertEqual(s.fails(name, action='analyze'), GONE, 'in the fog')
        for name in 'Tile', 'Ada', 'Steam Vent':
            self.assertEqual(s.fails(name, action='analyze'), dict(error='not_configurable'))
        self.assertEqual(s.fails('Gas Tank', settings=dict(empty_storage=True)), dict(error='not_configurable'), 'an action is not a setting')
        self.assertEqual(s.did(), [])

    def test_an_action_that_fails(self):
        s = self.open()
        body = s.fails('Button Box', action='explode')
        self.assertIn('unknown how much', body.pop('message'))
        self.assertEqual(body, dict(error='not_fully_applied', action='explode'))
        self.assertEqual(s.did(), ['press Explode'])
        log = [json.loads(line) for line in (s.folder / 'server.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(log[-1]['faults'], ['explode: InvalidOperationException'], 'for the operator')

    def test_a_button_that_cannot_be_read(self):
        s = self.open()
        body = s.look('Broken Tank')
        self.assertEqual((list(body['actions']), body['incomplete']), (['clean_toilet'], True))
        self.assertNotIn('Exception', json.dumps(body))
        self.assertEqual(s.fails('Broken Tank', action='empty_storage'), dict(error='action_unavailable', action='empty_storage', message='Some controls of this object could not be read.'))
        self.assertEqual(s.act('Broken Tank', 'clean_toilet'), self.pending('clean_toilet'), 'the others still work')
        self.assertEqual(s.step('menu'), 0)

    # ---- copying

    def test_copying(self):
        s = self.open()
        self.assertEqual(s.set('Storage Bin', capacity_kg=5000), dict(applied=dict(capacity_kg=5000)))
        s.did()
        source = s.id['Storage Bin']
        self.assertEqual(s.copy('Second Bin', 'Storage Bin'), dict(applied=dict(accepted=['Copper Ore'], capacity_kg=5000, copy_from=source)), 'only what is different now')
        self.assertEqual(s.did()[0], 'copy Storage Bin to Second Bin')
        self.assertEqual(s.copy('Second Bin', 'Storage Bin'), dict(applied=dict(copy_from=source)))
        self.assertEqual(s.copy('Valve', 'Second Valve'), dict(applied=dict(copy_from=s.id['Second Valve']), pending=dict(flow_rate=4000)))
        s.set('Second Door', access=dict(MorbRover='down'))
        door = s.id['Second Door']
        self.assertEqual(s.copy('Door', 'Second Door'), dict(applied=dict(access=dict(MorbRover='down'), copy_from=door), pending=dict(door_state='open')))
        s.set('Second Door', access=dict(MorbRover='default'))
        self.assertEqual(s.copy('Door', 'Second Door'), dict(applied=dict(access=dict(MorbRover='default'), copy_from=door)), 'and an exception that is gone')

    def test_copying_that_the_game_would_not_do(self):
        s = self.open()
        for target, source in ('Valve', 'Storage Bin'), ('Second Bin', 'Plain Bin'), ('Plain Bin', 'Second Bin'), ('Second Bin', 'Ada'), ('Second Bin', 'Second Bin'), ('Cot', 'Second Bin'):
            body = s.fails(target, copy_from=s.id[source])
            body.pop('message', None)
            self.assertEqual(body, dict(error='copy_unavailable', copy_from=s.id[source]), (target, source))
        self.assertEqual(s.fails('Second Bin', copy_from=s.id['Hidden Bin']), dict(error='object_unavailable', copy_from=s.id['Hidden Bin']), 'the source is in the fog')
        self.assertEqual(s.fails('Hidden Bin', copy_from=s.id['Second Bin']), GONE, 'the target is')
        self.assertEqual(s.fails('Ada', copy_from=s.id['Second Bin']), dict(error='not_configurable'))
        asked = len(s.asked)
        for number in 0, -1, 9999, 10 ** 30:
            self.assertEqual(s.fails('Second Bin', copy_from=number), dict(error='object_unavailable', copy_from=number))
        self.assertEqual(len(s.asked), asked, 'the game side only hears about IDs that were given out')
        self.assertEqual(s.did(), [])
        s.then('gone=Storage Bin')
        self.assertEqual(s.fails('Second Bin', copy_from=s.id['Storage Bin']), dict(error='object_unavailable', copy_from=s.id['Storage Bin']), 'gone since the last call')

    def test_copying_that_fails(self):
        s = self.open()
        body = s.fails('Bad Bin', copy_from=s.id['Second Bin'])
        self.assertIn('others may have been', body.pop('message'))
        self.assertEqual(body, dict(error='not_fully_applied', copy_from=s.id['Second Bin'], applied=dict(accepted=['Iron Ore'])))

    # ---- what holds and what was asked for

    def test_effective_and_pending_values(self):
        """Both inspection tools, from the request until the errand is done."""
        s = self.inspect('Valve', 'Door', 'Storage Tile', 'Canvas', 'Full Dock')
        for number, settings in (1, dict(flow_rate=2500)), (2, dict(door_state='locked')), (3, dict(stored_item='Iron Ore')), (4, dict(artwork='Portrait (1)')):
            self.assertEqual(s.call('configure', dict(id=number, settings=settings)), (False, dict(id=number, pending=settings)))

        def both():
            by_id = s.ids(1, 2, 3, 4)
            self.assertEqual(s.cells((1, 42), (3, 42), (27, 54), (22, 54), filters=['buildings']), by_id)
            pending = {name: [{k: v for k, v in r.items() if v is not None} for r in by_id.get(name, [])] for name in ('configuration', 'pending_configuration')}
            return [{r.pop('building_id'): r for r in rows} for rows in pending.values()]
        now, wanted = both()
        self.assertEqual((now[1]['flow_rate'], now[1]['flow_rate_unit'], now[2]['door_state'], now[3]['stored_item']), (10000, 'g/s', 'auto', 'Copper Ore'))
        self.assertEqual(now[4], {}, 'the old picture is gone, and there is no new one')
        self.assertEqual(wanted, {1: dict(flow_rate=2500), 2: dict(door_state='locked'), 3: dict(stored_item='Iron Ore'), 4: dict(artwork='Portrait (1)')})
        s.then('that=turned', 'that=opened', 'that=painted')
        now, wanted = both()
        self.assertEqual((now[1]['flow_rate'], now[2]['door_state'], now[4]), (2500, 'locked', dict(artwork='Portrait (1)')))
        self.assertEqual(wanted, {3: dict(stored_item='Iron Ore')}, 'what is done is not pending any more')

    # ---- rockets and the star map

    def test_rocket_destination(self):
        s = self.open()
        for name in 'Command Capsule', 'Control Station':
            found = s.look(name, True)['settings']
            self.assertEqual(found['destination']['options'], [dict(name='Comet', q=1, r=0), dict(name='Planetoid 2', q=2, r=1)], 'not itself, and nothing behind the fog')
            self.assertEqual(s.fails(name, settings=dict(landing_pad=s.id['Platform'])), dict(error='setting_unavailable', setting='landing_pad', message='The rocket has no destination.'))
        far = s.id['Far Platform']
        for wrong in dict(q=7, r=1), dict(q=9, r=9), 'Planetoid 2':
            self.assertEqual(s.no('Control Station', destination=wrong)['error'], 'invalid_value', wrong)
        self.assertEqual(s.did(), [])
        self.assertEqual(s.set('Control Station', destination=dict(q=3, r=1)), dict(applied=dict(destination=dict(q=3, r=1))))
        self.assertEqual(s.no('Control Station', landing_pad=far)['message'], 'There is no rocket platform at the destination.')
        self.assertEqual(s.set('Command Capsule', destination=dict(q=2, r=1), round_trip=True), dict(applied=dict(destination=dict(q=2, r=1), round_trip=True)))
        self.assertEqual(s.fails('Control Station', settings=dict(destination=dict(q=2, r=1), landing_pad=far))['error'], 'conflicting_settings', 'the platforms depend on it')
        pads = s.look('Command Capsule', True)['settings']['landing_pad']
        self.assertEqual(pads['options'], [dict(id=far, name='Far Platform'), dict(id=s.id['Low Platform'], name='Low Platform', available=False)])
        self.assertEqual(s.no('Command Capsule', landing_pad=s.id['Low Platform'])['error'], 'setting_unavailable')
        self.assertEqual(s.no('Command Capsule', landing_pad=s.id['Platform'])['error'], 'invalid_value', 'it is somewhere else')
        self.assertEqual(s.set('Command Capsule', landing_pad=far), dict(applied=dict(landing_pad=far)))
        self.assertEqual(s.set('Command Capsule', destination=None), dict(applied=dict(destination=dict(q=0, r=0))))
        self.assertEqual(s.did(), ['destination q3 r1', 'destination q2 r1', 'round trip True', 'pad Far Platform', 'destination q0 r0'])
        s.then('that=rising')
        self.assertNotIn('destination', s.look('Control Station')['settings'], 'not while it takes off')

    def test_crew(self):
        s = self.open()
        ada = s.id['Ada']
        self.assertEqual(s.no('Command Capsule', summon_crew=True)['message'], 'The rocket has no crew.')
        self.assertEqual(s.set('Command Capsule', crew=[ada]), dict(applied=dict(crew=[ada])))
        self.assertEqual(s.set('Control Station', crew=[ada]), dict(applied=dict(crew=[ada])))
        self.assertEqual(s.set('Command Capsule', summon_crew=True), dict(pending=dict(summon_crew=True)))
        s.then('that=boarded')
        self.assertEqual(s.set('Command Capsule', summon_crew=True), dict(applied=dict(summon_crew=True)))
        self.assertEqual(s.set('Command Capsule', summon_crew=False), dict(applied=dict(summon_crew=False)))
        self.assertEqual(s.set('Command Capsule', crew=[]), dict(applied=dict(crew=[])))
        self.assertEqual(s.did(), ['member Ada True', 'crew Request', 'crew Request', 'crew Release', 'member Ada False'])
        s.then('that=space')
        self.assertNotIn('crew', s.look('Control Station')['settings'], 'nobody boards in flight')

    def test_launch(self):
        s = self.open()
        unready = 'The launch checklist is not complete.'
        for name in 'Platform', 'Command Capsule', 'Cargo Pod':
            self.assertEqual(s.fails(name, action='launch'), dict(error='action_unavailable', action='launch', message=unready), name)
        self.assertNotIn('launch', s.actions('Far Platform'))
        s.then('that=ready')
        self.assertEqual(s.act('Platform', 'launch'), self.pending('launch'))
        self.assertNotIn('launch', s.actions('Command Capsule'))
        self.assertEqual(s.act('Command Capsule', 'cancel_launch'), self.done('cancel_launch'))
        s.then('that=warned')
        self.assertIn('launch_despite_warnings', s.fails('Platform', action='launch')['message'])
        self.assertEqual(s.act('Platform', 'launch_despite_warnings'), self.pending('launch_despite_warnings'))
        self.assertEqual(s.act('Platform', 'cancel_launch'), self.done('cancel_launch'))
        s.then('that=wired')
        self.assertEqual(s.fails('Platform', action='launch_despite_warnings')['message'], unready, 'with automation on the platform more is checked')
        s.then('that=automated')
        self.assertEqual(s.act('Platform', 'launch_despite_warnings'), self.pending('launch_despite_warnings'))
        self.assertEqual(s.did(), ['launch False', 'no launch', 'launch False', 'no launch', 'launch False'])
        s.then('that=rising')
        self.assertEqual(s.fails('Platform', action='cancel_launch')['message'], 'The rocket is taking off or landing.')
        s.then('that=space')
        self.assertNotIn('launch', s.actions('Command Capsule'), 'there is no platform under it')

    def test_landing(self):
        s = self.open()
        self.assertEqual(s.fails('Low Platform', action='land_comet'), dict(error='action_unavailable', action='land_comet', message='The platform is too low'))
        self.assertEqual(s.act('Platform', 'land_comet'), self.pending('land_comet'))
        self.assertEqual(s.act('Platform', 'cancel_landing_of_comet'), self.done('cancel_landing_of_comet'))
        self.assertEqual(s.did(), ['pad Platform', 'destination q1 r0'], 'it stays where it is')
        self.assertIn('land_comet', s.actions('Platform'))

    def test_rocket_modules(self):
        s = self.open()
        self.assertEqual(s.fails('Command Capsule', action='swap_module_up'), dict(error='action_unavailable', action='swap_module_up', message='No module above may be swapped.'))
        self.assertEqual([s.act('Cargo Pod', 'swap_module_up'), s.act('Command Capsule', 'swap_module_down')], [self.done('swap_module_up'), self.done('swap_module_down')])
        self.assertEqual(s.did(), ['swap up False', 'swap down False'])

    def test_cargo(self):
        s = self.open()
        ada = s.id['Ada']
        self.assertEqual(s.set('Control Station', auto_deploy={'Cargo Pod': True}), dict(applied=dict(auto_deploy={'Cargo Pod': True})))
        self.assertEqual(s.no('Control Station', auto_deploy={'Lander (3)': True})['error'], 'invalid_value', 'this one cannot')
        self.assertEqual(s.no('Control Station', passenger={'Lander (2)': ada, 'Lander (3)': ada})['error'], 'conflicting_settings')
        self.assertEqual(s.set('Control Station', passenger={'Lander (2)': ada}), dict(applied=dict(passenger={'Lander (2)': ada})))
        self.assertEqual(s.no('Control Station', passenger={'Lander (3)': ada})['error'], 'setting_unavailable', 'she goes with the other one')
        s.then('that=deployed')
        self.assertEqual(s.no('Control Station', passenger={'Lander (2)': None})['error'], 'setting_unavailable', 'it has landed')
        self.assertEqual(s.set('Control Station', cargo_target=dict(q=2, r=1)), dict(applied=dict(cargo_target=dict(q=2, r=1))))
        self.assertEqual(s.no('Control Station', cargo_target=dict(q=3, r=1))['error'], 'invalid_value', 'nothing to aim at')
        self.assertEqual(s.set('Control Station', cargo_target=None), dict(applied=dict(cargo_target=None)))
        self.assertEqual(s.did(), ['pod auto True', 'lander takes Ada', 'destination q2 r1', 'destination q-1000 r-1000'])
        found = s.actions('Control Station')
        self.assertNotIn('abandon_ship', found, 'it is on the ground')
        self.assertEqual({n: a['unavailable'] for n, a in found.items() if 'unavailable' in a},
                         dict.fromkeys(['deploy_lander', 'deploy_lander_2', 'deploy_laser'], 'This needs a landing place, which cannot be chosen here.'))
        self.assertEqual(s.act('Control Station', 'deploy_cargo_pod'), self.done('deploy_cargo_pod'))
        self.assertEqual(s.fails('Control Station', action='deploy_cargo_pod')['error'], 'action_unavailable', 'it is empty')
        s.then('that=space')
        self.assertEqual(s.act('Control Station', 'abandon_ship'), self.done('abandon_ship'))
        self.assertEqual(s.did(), ['pod deployed', 'trigger -1061799784'])

    def test_restrictions(self):
        s = self.open()
        self.assertEqual(s.set('Control Station', restrict_when_grounded=True, rocket_controlled=False), dict(applied=dict(restrict_when_grounded=True, rocket_controlled=False)))
        self.assertEqual(s.set('Control Station', rocket_controlled=False), dict(applied=dict(rocket_controlled=False)))
        self.assertEqual(s.did(), ['restrict True', 'controlled False'])
        s.then('that=wired')
        self.assertEqual(s.no('Control Station', restrict_when_grounded=False)['message'], 'Automation controls this.')

    def test_telescope_and_scanner(self):
        s = self.open()
        self.assertEqual(s.set('Star Telescope', identify_meteors=True), dict(applied=dict(identify_meteors=True)))
        self.assertEqual(s.look('Space Scanner', True)['settings']['detect']['options'], ['meteors', 'ballistic_objects', 'Comet', 'Hopper'])
        for what in 'Hopper', 'ballistic_objects', 'meteors':
            self.assertEqual(s.set('Space Scanner', detect=what), dict(applied=dict(detect=what)))
        self.assertEqual(s.no('Space Scanner', detect='Rocket')['error'], 'invalid_value')
        self.assertEqual(s.did(), ['telescope True', 'detect Rocket', 'detect craft Hopper', 'detect BallisticObject', 'detect craft none', 'detect MeteorShower', 'detect craft none'])
        s.then('that=base')
        self.assertEqual(s.look('Space Scanner', True)['settings']['detect']['options'], ['meteors', 'Rocket'], 'without the DLC')
        self.assertEqual([s.set('Space Scanner', detect=what)['applied'] for what in ('Rocket', 'meteors')], [dict(detect='Rocket'), dict(detect='meteors')])
        self.assertEqual(s.did(), ['dish rocket', 'dish meteors'])

    def test_rocket_in_inspection(self):
        s = self.inspect('Control Station', 'Command Capsule', 'Ada')
        s.call('configure', dict(id=2, settings=dict(crew=[3], destination=dict(q=2, r=1))))
        self.assertEqual(s.call('configure', dict(id=2, settings=dict(summon_crew=True))), (False, dict(id=2, pending=dict(summon_crew=True))))
        got = s.ids(1, 2)
        rows = {r['building_id']: r for r in got['configuration']}
        for row in rows.values():
            self.assertEqual((row['destination'], row['crew'], row['summon_crew'], row['landing_pad']), (dict(q=2, r=1), [3], False, None))
        self.assertEqual((rows[1]['auto_deploy'], rows[1]['passenger']), ({'Cargo Pod': False, 'Lander (2)': False}, {'Lander (2)': None, 'Lander (3)': None}))
        self.assertEqual(got['pending_configuration'], [dict(building_id=1, summon_crew=True), dict(building_id=2, summon_crew=True)])

    # ---- looks and spices

    def test_artwork(self):
        s = self.open()
        self.assertEqual(s.look('Canvas', True)['settings']['artwork']['options'], ['Portrait (1)', 'Portrait (2)', 'Sunset'], 'of the same quality, and not locked')
        self.assertEqual(s.call('get_configure', dict(id=s.id['Blank Canvas'])), (True, dict(error='not_configurable')))
        for wrong in 'Scribble', 'Secret Smile', 'Blank', 'Portrait', 'Good2', 'Portrait (Good2)', 'Portrait (3)':
            self.assertEqual(s.no('Canvas', artwork=wrong)['error'], 'invalid_value', wrong)
        self.assertEqual(s.did(), [])
        self.assertEqual(s.set('Canvas', artwork='portrait(2)'), dict(pending=dict(artwork='Portrait (2)')))
        self.assertEqual(s.did(), ['art cleared', 'art Good3'])
        self.assertEqual(s.no('Canvas', artwork=None), dict(error='setting_unavailable', setting='artwork', message='A duplicant still has to make the chosen work.'))
        s.then('that=painted')
        self.assertEqual(s.set('Canvas', artwork=None), dict(applied=dict(artwork=None)))
        self.assertEqual(s.did(), ['art cleared'])

    def test_skin_monument_and_spice(self):
        s = self.open()
        self.assertEqual(s.look('Fancy Bed', True)['settings']['skin']['options'], ['Star Cot'], 'only those that are owned')
        self.assertEqual(s.no('Fancy Bed', skin='Cake Cot')['error'], 'invalid_value')
        self.assertEqual([s.set('Fancy Bed', skin=v) for v in ('Star Cot', None)], [dict(applied=dict(skin='Star Cot')), dict(applied=dict(skin=None))])
        self.assertEqual(s.set('Monument Base', monument_part='Pip Base'), dict(applied=dict(monument_part='Pip Base')))
        self.assertEqual(s.no('Monument Base', monument_part='Pip Top')['error'], 'invalid_value')
        self.assertEqual(s.look('Spice Grinder', True)['settings']['spice']['options'], ['Freshener', 'Rocketeer Spice'])
        self.assertEqual(s.set('Spice Grinder', spice='rocketeer spice'), dict(applied=dict(spice='Rocketeer Spice')))
        self.assertEqual(s.no('Spice Grinder', spice=None)['error'], 'invalid_value')
        self.assertEqual(s.did(), ['skin bed_star True', 'skin none True', 'monument part_Pip1', 'spice PILOTING_SPICE'])

    def test_looks_in_inspection(self):
        s = self.inspect('Fancy Bed', 'Monument Base', 'Spice Grinder', 'Canvas')
        s.call('configure', dict(id=1, settings=dict(skin='Star Cot')))
        s.call('configure', dict(id=2, settings=dict(monument_part='Hatch Base')))
        s.call('configure', dict(id=3, settings=dict(spice='Freshener')))
        rows = {r.pop('building_id'): {k: v for k, v in r.items() if v is not None} for r in s.ids(1, 2, 3, 4)['configuration']}
        self.assertEqual(rows, {1: dict(skin='Star Cot'), 2: dict(monument_part='Hatch Base'), 3: dict(spice='Freshener'), 4: dict(artwork='Sunset')})
        self.assertNotIn('pending_configuration', s.body)

    # ---- the Automated Notifier

    def test_pause_and_zoom_are_settings(self):
        s = self.open()
        found = s.look('Notifier')['settings']
        self.assertEqual((found['pause']['type'], found['zoom']['type']), ('boolean', 'boolean'))
        self.assertEqual(s.set('Notifier', notification_name='Low power', pause=True, zoom=True), dict(applied=dict(notification_name='Low power', pause=True, zoom=True)))
        self.assertEqual(s.set('Notifier', pause=False), dict(applied=dict(pause=False)))
        self.assertEqual(s.did(), ['alarm Low power//Neutral', 'alarm Low power//Neutral/pause', 'alarm Low power//Neutral/pause/zoom', 'alarm Low power//Neutral/zoom'])
        self.assertEqual(s.no('Notifier', pause='yes')['error'], 'invalid_value')

    def test_when_a_notifier_triggers(self):
        s = self.open()
        self.assertIsNone(s.step('alarms'))
        s.set('Notifier', zoom=True)
        s.then('signal=Notifier,0', 'signal=Notifier,1', 'signal=Notifier,1')
        first = dict(n=1, clock=126, pause=False, zoom=True, key=s.keys['Notifier'], world=1, x=17, y=42)
        self.assertEqual(s.step('alarms'), dict(triggers=[first], faults=[]), 'only when the signal turns green')
        self.assertIsNone(s.step('alarms'), 'nothing new')
        s.set('Notifier', pause=True, zoom=False)
        s.then('now=1,30', 'signal=Notifier,0', 'signal=Notifier,1')
        self.assertEqual(s.step('alarms')['triggers'], [first, dict(first, n=2, clock=630, pause=True, zoom=False)], 'with the options of that moment')
        s.then('gone=nobody', 'signal=Broken Reader,1')
        self.assertEqual(len(s.step('alarms')['triggers']), 3)

    def test_a_hidden_notifier_tells_no_place(self):
        code, lines = self.run_reader('seen', 'panels', 'works', 'signal=Hidden Notifier,1', 'alarms')
        self.assertEqual(code, 0, lines)
        self.assertEqual(json.loads(lines[-1])['triggers'], [dict(n=1, clock=126, pause=True, zoom=True)])


class NotifiersTest(unittest.TestCase):
    """agent/notifiers.py: what a trigger means for the saved views. `advance` will use it."""

    def trigger(self, n=1, pause=False, zoom=True, world=1, x=50, y=60):
        t = dict(n=n, clock=5, pause=pause, zoom=zoom)
        return t if world is None else dict(t, key=f'o{n}', world=world, x=x, y=y)

    def test_new_ones_and_interrupts(self):
        text = json.dumps(dict(triggers=[self.trigger(1, pause=True), self.trigger(2), self.trigger(3)], faults=[]))
        self.assertEqual([t['n'] for t in notifiers.new(text, 1)], [2, 3])
        self.assertEqual(notifiers.new(text, 3), [])
        self.assertFalse(notifiers.interrupts(notifiers.new(text, 1)), 'zoom alone wakes nobody')
        self.assertTrue(notifiers.interrupts(notifiers.new(text, 0)))
        self.assertFalse(notifiers.interrupts([]))

    def test_zoom_moves_the_view_of_its_world(self):
        view = dict(x=10, y=10, w=40, h=20, anchor='center')
        state = dict(world=1, views={'1': view, '2': dict(view, anchor='bottom_left')}, ids={'o9': 1}, last=1)
        before = json.dumps(state)
        after, told = notifiers.zoomed(state, [self.trigger()])
        self.assertEqual(after, dict(state, views=dict(state['views'], **{'1': dict(view, x=50, y=60)})), 'the size stays, and so does everything else')
        self.assertEqual(told, [dict(world=1, notifier='o1', view=dict(view, x=50, y=60))])
        self.assertEqual(json.dumps(state), before, 'the saved state is not touched here')
        after, told = notifiers.zoomed(state, [self.trigger(world=2)])
        self.assertEqual(after['views']['2'], dict(x=30, y=50, w=40, h=20, anchor='bottom_left'), 'in the middle, whatever the anchor')
        self.assertEqual((after['world'], after['views']['1']), (1, view), 'the other world and the choice of the current one stay')
        after, told = notifiers.zoomed(state, [self.trigger(world=7)])
        self.assertEqual((after['views']['7']['x'], after['views']['7']['y'], len(told)), (50, 60, 1), 'a world without a view gets one')
        after, told = notifiers.zoomed(state, [self.trigger(1, x=1), self.trigger(2, x=2), self.trigger(3, world=2)])
        self.assertEqual((after['views']['1']['x'], [t['notifier'] for t in told]), (2, ['o2', 'o3']), 'the last one of each world')

    def test_no_zoom_no_change(self):
        state = dict(world=1, views={'1': dict(x=50, y=60, w=40, h=20, anchor='center')}, ids={}, last=0)
        for triggers in [], [self.trigger(zoom=False, pause=True)], [self.trigger(world=None)], [self.trigger()]:
            after, told = notifiers.zoomed(state, triggers)
            self.assertIs(after, state)
            self.assertEqual(told, [])


if __name__ == '__main__':
    unittest.main()
