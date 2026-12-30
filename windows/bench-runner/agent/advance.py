"""advance: time runs until it is over or until something happens that the agent asked for. The contract is research/mcp-design.md.

The game side (game/AdvanceWatch.cs and Endings.cs) takes a snapshot, watches the conditions after every update of the game and stops time itself. The controller only gives it the
time, in stretches of up to 600 s that the agent does not notice. This module checks a request, translates between the run's short IDs and the game's keys, and makes the answer.
What happened meanwhile stays in the file advance.<n>. See events.py.
"""
import base64
import json

from configuration import Refusal
from map_boards import Ids
import notifiers

SEVERITIES = ['critical', 'bad', 'minor', 'info']
EVENTS = ['dupe_idle', 'research_completed', 'printing_pod_available', 'duplicant_death']
DEFAULT = ['critical', 'duplicant_death']
MOST = 999_999              # seconds that the controller takes. More than any budget
# The titles of the game's notifications that are always the same, and the names of the texts. game/contract.ps1 checks both against the installed game. Those with a name in the
# title, tutorials, story traits and events can only be chosen by severity.
ALERTS = {
    'ALERT - Surface Breach': 'STRINGS.MISC.NOTIFICATIONS.DISCOVERED_SPACE.NAME',
    'Allergic Reaction': 'STRINGS.DUPLICANTS.DISEASES.ALLERGIES.NAME',
    'Artifact found': 'STRINGS.MISC.NOTIFICATIONS.LARGE_IMPACTOR_KEEPSAKE.NAME',
    'Attribute increase': 'STRINGS.MISC.NOTIFICATIONS.LEVELUP.NAME',
    'Banshee Wailing': 'STRINGS.DUPLICANTS.MODIFIERS.BANSHEE_WAILING.NOTIFICATION_NAME',
    'Bionic Duplicant Incapacitated': 'STRINGS.DUPLICANTS.STATUSITEMS.BIONICOFFLINEINCAPACITATED.NOTIFICATION_NAME',
    'Building broken': 'STRINGS.MISC.NOTIFICATIONS.BROKENMACHINE.NAME',
    'Building Damage: Duplicant Tantrum': 'STRINGS.BUILDING.STATUSITEMS.ANGERDAMAGE.NOTIFICATION',
    'Building entombment': 'STRINGS.BUILDING.STATUSITEMS.ENTOMBED.NOTIFICATION_NAME',
    'Building has overlapping ports': 'STRINGS.BUILDING.STATUSITEMS.INVALIDPORTOVERLAP.NOTIFICATION_NAME',
    'Building lacks resources': 'STRINGS.BUILDING.STATUSITEMS.MATERIALSUNAVAILABLE.NOTIFICATION_NAME',
    'Building melted': 'STRINGS.MISC.NOTIFICATIONS.BUILDING_MELTED.NAME',
    'Buried object discovered': 'STRINGS.MISC.STATUSITEMS.BURIEDITEM.NOTIFICATION',
    'Ceiling Collapse!': 'STRINGS.MISC.NOTIFICATIONS.TILECOLLAPSE.NAME',
    'Circuit Overloaded': 'STRINGS.MISC.NOTIFICATIONS.CIRCUIT_OVERLOADED.NAME',
    'Colony Achievement earned': 'STRINGS.MISC.NOTIFICATIONS.COLONY_ACHIEVEMENT_EARNED.NAME',
    'Colony Lost': 'STRINGS.MISC.NOTIFICATIONS.COLONYLOST.NAME',
    'Colony requires a food source': 'STRINGS.MISC.NOTIFICATIONS.NEEDFOOD.NAME',
    'Combat!': 'STRINGS.DUPLICANTS.STATUSITEMS.FIGHTING.NOTIFICATION_NAME',
    'Critical Power Level': 'STRINGS.DUPLICANTS.STATUSITEMS.BIONICCRITICALBATTERY.NOTIFICATION_NAME',
    'Critter Starvation': 'STRINGS.CREATURES.STATUSITEMS.STARVING.NOTIFICATION_NAME',
    'Daily calorie limit reached': 'STRINGS.DUPLICANTS.STATUSITEMS.DAILYRATIONLIMITREACHED.NOTIFICATION_NAME',
    'Damage: Overheated': 'STRINGS.MISC.NOTIFICATIONS.BUILDINGOVERHEATED.NAME',
    'DEMOLIOR': 'STRINGS.MISC.NOTIFICATIONS.INCOMINGPREHISTORICASTEROIDNOTIFICATION.NAME',
    'Dowsing Complete: Geyser Discovered': 'STRINGS.DUPLICANTS.STATUSITEMS.BIONICEXPLORERBOOSTER.NOTIFICATION_NAME',
    'Duplicant Crash Landed!': 'STRINGS.MISC.NOTIFICATIONS.DUPLICANT_CRASH_LANDED.NAME',
    'Duplicant warp ready': 'STRINGS.MISC.NOTIFICATIONS.WARP_PORTAL_DUPE_READY.NAME',
    'Duplicants have died': 'STRINGS.MISC.NOTIFICATIONS.DUPLICANTDIED.NAME',
    'Entombed': 'STRINGS.DUPLICANTS.STATUSITEMS.ENTOMBEDCHORE.NOTIFICATION_NAME',
    'Expelled gunk': 'STRINGS.DUPLICANTS.STATUSITEMS.STRESSFULLYEMPTYINGOIL.NOTIFICATION_NAME',
    'Fleeing!': 'STRINGS.DUPLICANTS.STATUSITEMS.FLEEING.NOTIFICATION_NAME',
    'Flight Path Obstructed': 'STRINGS.MISC.NOTIFICATIONS.BADROCKETPATH.NAME',
    'Flooding': 'STRINGS.BUILDING.STATUSITEMS.FLOODED.NOTIFICATION_NAME',
    'Food has decayed': 'STRINGS.MISC.NOTIFICATIONS.FOODROT.NAME',
    'Food Poisoning': 'STRINGS.DUPLICANTS.DISEASES.FOODSICKNESS.NAME',
    'Frostbite': 'STRINGS.CREATURES.STATUSITEMS.SCOLDING.NOTIFICATION_NAME',
    'Genes Shuffled': 'STRINGS.MISC.NOTIFICATIONS.GENESHUFFLER.NAME',
    'Geyser triggered': 'STRINGS.MISC.NOTIFICATIONS.LARGE_IMPACTOR_GEYSER_ERUPTION.NAME',
    'High stress': 'STRINGS.DUPLICANTS.STATUSITEMS.STRESSED.NOTIFICATION_NAME',
    'Incapacitated': 'STRINGS.DUPLICANTS.STATUSITEMS.INCAPACITATED.NOTIFICATION_NAME',
    'Insufficient Oxygen generation': 'STRINGS.MISC.NOTIFICATIONS.INSUFFICIENTOXYGENLASTCYCLE.NAME',
    'Invalid construction location': 'STRINGS.MISC.NOTIFICATIONS.INVALIDCONSTRUCTIONLOCATION.NAME',
    'Lashing out': 'STRINGS.DUPLICANTS.STATUSITEMS.LASHINGOUT.NOTIFICATION_NAME',
    'Logic Circuit Overloaded': 'STRINGS.MISC.NOTIFICATIONS.LOGIC_CIRCUIT_OVERLOADED.NAME',
    'Low Immunity': 'STRINGS.DUPLICANTS.STATUSITEMS.LOWIMMUNITY.NOTIFICATION_NAME',
    'Low Oxygen area entered': 'STRINGS.DUPLICANTS.STATUSITEMS.LOWOXYGEN.NOTIFICATION_NAME',
    'Made a mess': 'STRINGS.DUPLICANTS.STATUSITEMS.STRESSFULLYEMPTYINGBLADDER.NOTIFICATION_NAME',
    'Missing Research Station': 'STRINGS.RESEARCH.MESSAGING.MISSING_RESEARCH_STATION',
    'Nervous breakdown': 'STRINGS.DUPLICANTS.STATUSITEMS.NERVOUSBREAKDOWN.NOTIFICATION_NAME',
    'New Automation Port': 'STRINGS.MISC.NOTIFICATIONS.NEW_AUTOMATION_WARNING.NAME',
    'New Mutant Seed Discovered': 'STRINGS.MISC.NOTIFICATIONS.NEWMUTANTSEED.NAME',
    'New Planetoid detected': 'STRINGS.MISC.NOTIFICATIONS.WORLDDETECTED.NAME',
    'New Printables are available': 'STRINGS.BUILDING.STATUSITEMS.NEWDUPLICANTSAVAILABLE.NOTIFICATION_NAME',
    'No Docks available': 'STRINGS.MISC.NOTIFICATIONS.SUIT_DROPPED.NAME',
    'No Outhouse built': 'STRINGS.MISC.NOTIFICATIONS.NEEDTOILET.NAME',
    'No Outhouses built': 'STRINGS.DUPLICANTS.STATUSITEMS.NOTOILETS.NOTIFICATION_NAME',
    'No Oxygen Generator built': 'STRINGS.MISC.NOTIFICATIONS.NO_OXYGEN_GENERATOR.NAME',
    'No Research Focus or Starmap destination selected': 'STRINGS.BUILDING.STATUSITEMS.NORESEARCHORDESTINATIONSELECTED.NOTIFICATION_NAME',
    'No Research Focus selected': 'STRINGS.BUILDING.STATUSITEMS.NORESEARCHSELECTED.NOTIFICATION_NAME',
    'No Researchers assigned': 'STRINGS.RESEARCH.MESSAGING.NO_RESEARCHER_SKILL',
    'No Sick Bay built': 'STRINGS.MISC.NOTIFICATIONS.NO_MEDICAL_COTS.NAME',
    'No Wash Basin built': 'STRINGS.MISC.NOTIFICATIONS.HYGENE_NEEDED.NAME',
    'Plants have died': 'STRINGS.CREATURES.STATUSITEMS.PLANTDEATH.NOTIFICATION',
    'Portal Unlocked!': 'STRINGS.MISC.NOTIFICATIONS.POIRESEARCHUNLOCKCOMPLETE.NAME',
    'Printables have been reabsorbed': 'STRINGS.MISC.NOTIFICATIONS.DUPLICANTABSORBED.NAME',
    'Radiation vomiting': 'STRINGS.DUPLICANTS.STATUSITEMS.RADIATIONVOMITING.NOTIFICATION_NAME',
    'Radioactive Contaminants': 'STRINGS.DUPLICANTS.DISEASES.RADIATIONSICKNESS.NAME',
    'Reactor Meltdown': 'STRINGS.MISC.NOTIFICATIONS.REACTORMELTDOWN.NAME',
    'Red Alert': 'STRINGS.MISC.NOTIFICATIONS.REDALERT.NAME',
    'Research Center idle': 'STRINGS.BUILDING.STATUSITEMS.NOAPPLICABLERESEARCHSELECTED.NOTIFICATION_NAME',
    'Research Complete': 'STRINGS.MISC.NOTIFICATIONS.RESEARCHCOMPLETE.NAME',
    'Research Discovered': 'STRINGS.MISC.NOTIFICATIONS.BIONICRESEARCHUNLOCK.NAME',
    'Scalding': 'STRINGS.CREATURES.STATUSITEMS.SCALDING.NOTIFICATION_NAME',
    'Seed Analysis Complete': 'STRINGS.MISC.NOTIFICATIONS.GENETICANALYSISCOMPLETE.NAME',
    'Severely injured': 'STRINGS.DUPLICANTS.STATUSITEMS.SEVEREWOUNDS.NOTIFICATION_NAME',
    'Skills reset': 'STRINGS.MISC.NOTIFICATIONS.RESETSKILL.NAME',
    'Slimelung': 'STRINGS.DUPLICANTS.DISEASES.SLIMESICKNESS.NAME',
    'Space mission complete': 'STRINGS.BUILDING.STATUSITEMS.SPACECRAFTREADYTOLAND.NOTIFICATION',
    'Starvation': 'STRINGS.DUPLICANTS.STATUSITEMS.STARVING.NOTIFICATION_NAME',
    'Stress vomiting': 'STRINGS.DUPLICANTS.STATUSITEMS.STRESSVOMITING.NOTIFICATION_NAME',
    'Stress Zapping': 'STRINGS.DUPLICANTS.MODIFIERS.STRESSSHOCKER.NOTIFICATION_NAME',
    'Suffocated': 'STRINGS.DUPLICANTS.STATUSITEMS.SUFFOCATINGINCAPACITATED.NOTIFICATION_NAME',
    'Suffocating': 'STRINGS.DUPLICANTS.STATUSITEMS.SUFFOCATING.NOTIFICATION_NAME',
    'Sunburn': 'STRINGS.DUPLICANTS.DISEASES.SUNBURNSICKNESS.NAME',
    'Telescope idle': 'STRINGS.BUILDING.STATUSITEMS.NOAPPLICABLEANALYSISSELECTED.NOTIFICATION_NAME',
    'Temporal Tear Opener fully charged': 'STRINGS.BUILDING.STATUSITEMS.TEMPORAL_TEAR_OPENER_READY.NOTIFICATION',
    'Toilet out of order': 'STRINGS.DUPLICANTS.STATUSITEMS.NOUSABLETOILETS.NOTIFICATION_NAME',
    'Unpermitted food': 'STRINGS.DUPLICANTS.STATUSITEMS.RATIONSNOTPERMITTED.NOTIFICATION_NAME',
    'Unreachable bed': 'STRINGS.DUPLICANTS.STATUSITEMS.BEDUNREACHABLE.NOTIFICATION_NAME',
    'Unreachable food': 'STRINGS.DUPLICANTS.STATUSITEMS.RATIONSUNREACHABLE.NOTIFICATION_NAME',
    'Unreachable quarantine': 'STRINGS.DUPLICANTS.STATUSITEMS.QUARANTINEAREAUNREACHABLE.NOTIFICATION_NAME',
    'Unreachable toilet': 'STRINGS.DUPLICANTS.STATUSITEMS.TOILETUNREACHABLE.NOTIFICATION_NAME',
    'Unrefrigerated Food': 'STRINGS.MISC.NOTIFICATIONS.UNREFRIGERATEDFOOD.NAME',
    'Yellow Alert': 'STRINGS.BUILDING.STATUSITEMS.TOP_PRIORITY_CHORE.NOTIFICATION_NAME',
    'Zombie Spores': 'STRINGS.DUPLICANTS.DISEASES.ZOMBIESICKNESS.NAME',
}
CHOICES = {''.join(n.split()).casefold(): n for n in [*SEVERITIES, *EVENTS, *ALERTS]}

DESCRIPTION = '\n\n'.join([
    'Runs the game for `seconds` simulated seconds, then pauses it again. It can stop earlier, at the first moment at which something happens or holds that you chose to be woken for. There is no limit per call, except that it never runs longer than the time that '
    'remains. When that is used up, the run ends.',
    'This ends your turn at the colony: you can neither see nor do anything until it returns. It has to be a call of its own, not in `batch` or in a script, and other calls that you make in the same reply after it are not carried out.',
    '`interrupts` lists what wakes you. ' + f'Omit it for {" and ".join(f"`{d}`" for d in DEFAULT)}. A list replaces these defaults for this call, and [] switches them off. It can mix:\n'
    f'- severities of alerts: {", ".join(SEVERITIES)}. Each stands for every alert with it in `get_status`, also for those that are not listed here because their title has a name in it.\n'
    '- events: dupe_idle (at least one duplicant has nothing to do), research_completed, printing_pod_available, duplicant_death.\n'
    f'- single alerts by title: {"; ".join(ALERTS)}.',
    '`orders` wakes you when orders are resolved, which means completed or cancelled: {"any":[42,57]} for the first of these, {"all":[42,57]} for the last of them, and "all" for every order that there is now in any world that you can view, also blocked ones. '
    'The IDs are those of `get_orders`. Orders that are given or arise later do not count. An order that disappears in another way, for example because its target is gone, is not resolved.',
    '`stress_above` wakes you when the stress of any duplicant is higher than this percentage.',
    '`orders` and `stress_above` work whatever `interrupts` is. If something that lasts holds already, such as an active alert, an idle duplicant or orders that are all done, the call returns at once with `elapsed` 0. What only happens once is not repeated. '
    'An Automated Notifier with the option to pause always wakes you.',
    'Returns `elapsed`, the seconds that have passed, `reason` (`completed` or `interrupted`), the `time` as in `get_status`, `remaining_seconds` of the run, and in `interrupts` everything that applied at the moment at which the game stopped, each with a `type`: `alert` with severity, title, world and the id '
    'of the object, `dupe_idle` with dupe_ids, `stress_above` with dupes, `research_completed` with name, `printing_pod_available`, `duplicant_death` with id, name, cause and world, `orders_resolved` with the IDs in completed and cancelled, `automated_notifier` with title, world, id, x and y, and '
    '`game_paused` if the game stopped for a reason of its own. What cannot be seen is null.',
    'If an Automated Notifier with the option to zoom was triggered, `viewport_changed` is true, `world`, `x` and `y` are its tile, and the next `get_map` shows that world with the notifier in the middle. If this happened in several worlds, the last one is shown and `other_viewports` has the others.',
    'Errors change nothing, and no time passes: `invalid_parameter`, `unknown_interrupts` with the names, `invalid_orders` with `errors`, a row for each ID with `object_unavailable` or `not_an_order`, and `orders_incomplete` if "all" was asked for and some orders could not be read. '
    'What happened in detail is in `get_events`.'])
IDS = dict(type='array', minItems=1, items=dict(type='integer', minimum=1))
TOOL = dict(name='advance', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, required=['seconds'], properties=dict(
    seconds=dict(type='integer', minimum=1, description='Simulated seconds. A cycle has 600.'),
    interrupts=dict(type='array', items=dict(type='string'), description=f'Severities, events and titles of alerts. Default: {json.dumps(DEFAULT)}.'),
    orders=dict(anyOf=[dict(type='string', enum=['all']), dict(type='object', additionalProperties=False, required=['any'], properties=dict(any=IDS)),
                       dict(type='object', additionalProperties=False, required=['all'], properties=dict(all=IDS))], description='{"any":[IDs]}, {"all":[IDs]} or "all".'),
    stress_above=dict(type='number', minimum=0, maximum=100, description='Percent.'))))


def wrong(message, code='invalid_parameter', **more):
    return Refusal(dict(error=code, message=message, **more))


def settle(given):
    """The request with every default filled in: seconds, interrupts, orders (None or (mode, IDs)) and stress_above (or None)."""
    if not isinstance(given, dict):
        raise wrong('The arguments must be an object.')
    unknown = sorted(set(given) - set(TOOL['inputSchema']['properties']))
    if unknown:
        raise wrong(f'Unknown parameter {unknown[0][:60]!r}.')
    if type(given.get('seconds')) is not int or given['seconds'] < 1:
        raise wrong('seconds must be a positive integer.')
    names = given.get('interrupts', DEFAULT)            # [] is not the same as nothing
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise wrong('interrupts must be a list of names.')
    bad = [n[:80] for n in names if ''.join(n.split()).casefold() not in CHOICES]
    if bad:
        raise wrong('These are neither severities nor events nor titles of alerts.', 'unknown_interrupts', interrupts=list(dict.fromkeys(bad)))
    orders = None
    if 'orders' in given:
        asked = given['orders']
        if asked == 'all':
            orders = 'everything', []
        elif isinstance(asked, dict) and len(asked) == 1 and set(asked) <= {'any', 'all'}:
            (mode, ids), = asked.items()
            if not isinstance(ids, list) or not ids or not all(type(i) is int and i > 0 for i in ids):
                raise wrong(f'orders.{mode} must be a list with at least one ID.')
            orders = mode, list(dict.fromkeys(ids))
        else:
            raise wrong('orders must be {"any":[IDs]}, {"all":[IDs]} or "all".')
    stress = given.get('stress_above')
    if 'stress_above' in given and (type(stress) not in (int, float) or not 0 <= stress <= 100):
        raise wrong('stress_above must be a number from 0 to 100.')
    return dict(seconds=given['seconds'], interrupts=list(dict.fromkeys(CHOICES[''.join(n.split()).casefold()] for n in names)), orders=orders, stress_above=stress)


def call(wanted, known):
    """The numbered call to the game side. An ID that nobody was given goes there too, as an order that is not there, so that one answer has all that is wrong."""
    keys, orders = {i: k for k, i in known.items()}, None
    if wanted['orders']:
        mode, ids = wanted['orders']
        orders = dict(mode=mode) if mode == 'everything' else dict(mode=mode, keys=[keys.get(i, f'none:{i}') for i in ids])
    names = wanted['interrupts']
    request = dict(severities=[n for n in names if n in SEVERITIES], titles=[n for n in names if n in ALERTS], events=[n for n in names if n in EVENTS], stress=wanted['stress_above'], orders=orders)
    return f'advance|{min(wanted["seconds"], MOST)}|' + base64.urlsafe_b64encode(json.dumps(request).encode()).decode().rstrip('=')


def refused(wanted, seen, known):
    """What the game side says before time runs, as an error, or None"""
    if 'incomplete' in seen:
        return wrong('Some orders could not be read, so nobody knows when all are done.', 'orders_incomplete')
    if 'refused' in seen:
        why = dict(seen['refused'])
        rows = [[i, why[k]] for i in wanted['orders'][1] for k in [next((k for k, n in known.items() if n == i), f'none:{i}')] if k in why]
        return wrong('No time has passed.', 'invalid_orders', errors=dict(fields=['id', 'error'], rows=rows))


def entry(seen, ids):
    """One interrupt, with IDs instead of keys"""
    def number(key):
        if key is None:
            return None
        ids.give([key])
        return ids.known[key]
    kind, seen = seen['type'], dict(seen)
    if 'key' in seen:
        seen['id'] = number(seen.pop('key'))
    if kind == 'dupe_idle':
        return dict(type=kind, dupe_ids=[number(k) for k in seen['dupes']])
    if kind == 'stress_above':
        return dict(type=kind, dupes=[dict(id=number(d['key']), stress_pct=d['stress_pct']) for d in seen['dupes']])
    if kind == 'orders_resolved':
        return dict(type=kind, completed=[number(k) for k in seen['completed']], cancelled=[number(k) for k in seen['cancelled']])
    fields = dict(alert=['severity', 'title', 'world', 'id'], research_completed=['name'], printing_pod_available=[], duplicant_death=['id', 'name', 'cause', 'world'],
                  automated_notifier=['title', 'world', 'id', 'x', 'y'], game_paused=[])[kind]
    return dict(type=kind, **{f: seen[f] for f in fields})


def render(seen, file, left, state):
    """(the answer, the state after it). file: where get_events finds this advance."""
    ids = Ids(state['ids'], state['last'])
    time = seen['time']
    body = dict(elapsed=round(seen['elapsed'], 2), reason='interrupted' if seen['interrupts'] else 'completed', time=dict(cycle=time['cycle'], seconds=time['seconds'], is_night=time['is_night']), remaining_seconds=left)
    if seen['interrupts']:
        body['interrupts'] = [entry(i, ids) for i in seen['interrupts']]
    state, moved = notifiers.zoomed(dict(state, ids=ids.known, last=ids.last), seen['triggers'])
    if moved:
        *others, last = [dict(world=m['world'], x=m['x'], y=m['y']) for m in moved]
        body.update(viewport_changed=True, **last, **(dict(other_viewports=others) if others else {}))
    return body, dict(state, events=file) if seen['elapsed'] > 0 else state
