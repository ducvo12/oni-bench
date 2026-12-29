"""The answers of get_printables and choose_printable, from one call to the game each. The contract is research/mcp-design.md.

The game side (game/PrintableReader.cs) has ONI roll the cards on its own screen and keeps an offer apart from every other one by a key. An offer gets its ID
here, only when its cards are returned. So an ID that is known also proves that the contestant has asked for the cards.
"""
import re

from inspection import wrong
from configuration import Refusal

KEY = r'o0:offer:[0-9a-f]{8}:[1-9][0-9]{0,8}'
SAID = dict(offer_not_retrieved='This is not the ID of an offer that get_printables has returned in this run. Call it first.', offer_expired='This offer is over. Call get_printables for the current one.',
            invalid_choice='choice must be the number of a card of this offer or "reject".', bionic_not_supported='Bionic Duplicants cannot be chosen yet. Choose another card or reject the offer.',
            world_unavailable='There is no viewable world with this ID.', no_printing_pod='No working Printing Pod is there. The offer is still open.')

DESCRIPTION = '\n\n'.join([
    'Shows what the Printing Pod offers now. There is one offer for the whole colony. Without one the answer is {"available":false,"next_in_seconds":1200}, with the time until the next offer as `get_status` has it, or null if no Printing Pod works.',
    'With one the answer has `available` true, `offer_id` and the cards in `options`, from left to right. The cards stay the same until you choose or reject, however often you ask. Each has an `id`, which counts from 1 and is only the number of the card, and a `type`:',
    '- dupe: a duplicant with its `name`, `interests`, `attributes`, `traits`, `stress_reaction` and `overjoyed_response`.\n'
    '- care_package: an `item` with its `quantity` and `unit` (kg, kcal or units).\n'
    '- bionic_dupe: a Bionic Duplicant, only with its `name`. It cannot be chosen yet.',
    'Use `choose_printable` to take one card or to reject them all. An offer does not run out.'])
CHOOSE = '\n\n'.join([
    'Takes one card of the current offer of the Printing Pod, for example {"offer_id":42,"choice":2}, or rejects the whole offer with {"offer_id":42,"choice":"reject"}. `offer_id` is from `get_printables`, which you must have called for this offer. '
    'The answer is {"accepted":true,"choice":2}. No tool undoes it, and the other cards are gone. The next offer comes 1800 seconds later, also after a rejection.',
    'The Printing Pod of `world` delivers, or that of your home world (1) if you omit it, whatever you look at. A rejection needs no `world`. A duplicant is there at once. A care package opens when time passes.',
    'After these errors the offer is still open: `invalid_choice`, `bionic_not_supported`, `world_unavailable` and `no_printing_pod` (no Printing Pod works there). `offer_not_retrieved` is an ID that is not from `get_printables`, and `offer_expired` one of an offer that is over. '
    'Neither changes the current offer. `invalid_parameter` is an invalid request.'])

TOOLS = [
    dict(name='get_printables', description=DESCRIPTION, inputSchema=dict(type='object', additionalProperties=False, properties={})),
    dict(name='choose_printable', description=CHOOSE, inputSchema=dict(type='object', additionalProperties=False, required=['offer_id', 'choice'], properties=dict(
        offer_id=dict(type='integer', minimum=1, description='The ID of the offer, from get_printables.'),
        choice=dict(anyOf=[dict(type='integer', minimum=1), dict(type='string', enum=['reject'])], description='The id of a card, or "reject" for none.'),
        world=dict(type='integer', minimum=1, description='The world to deliver to, by its ID from get_status. Default 1, the home world.'))))]


def no(code):
    return wrong(code, SAID[code])


def settle(name, given):
    """The arguments, complete. Nothing has been looked up yet."""
    if not isinstance(given, dict):
        raise wrong('invalid_parameter', 'The arguments must be an object.')
    unknown = sorted(set(given) - set(next(t for t in TOOLS if t['name'] == name)['inputSchema']['properties']))
    if unknown:
        raise wrong('invalid_parameter', f'Unknown parameter {unknown[0][:60]!r}.')
    if name == 'get_printables':
        return given
    if type(given.get('offer_id')) is not int:
        raise wrong('invalid_parameter', 'offer_id must be the integer ID of an offer, from get_printables.')
    if 'choice' not in given:
        raise wrong('invalid_parameter', 'choice is missing.')
    if type(given.get('world', 1)) is not int:
        raise wrong('invalid_parameter', 'world must be an integer ID from get_status.')
    return dict(given, world=given.get('world', 1))


def call(name, wanted, known):
    """The numbered call to the game side"""
    if name == 'get_printables':
        return 'get_printables|all'
    key = next((key for key, number in known.items() if number == wanted['offer_id']), '')
    if not re.fullmatch(KEY, key):
        raise no('offer_not_retrieved')
    choice = wanted['choice']
    if choice == 'reject':
        return f'choose_printable|{key}|reject|0'
    if type(choice) is not int or not 1 <= choice <= 999:
        raise no('invalid_choice')
    if not 1 <= wanted['world'] <= 9999:
        raise no('world_unavailable')
    return f'choose_printable|{key}|{choice}|{wanted["world"]}'


def plain(value):
    return int(value) if value is not None and value == int(value) else value


def render(seen, ids):
    """The answer of get_printables. A new offer gets its number here."""
    if not seen['available']:
        return dict(available=False, next_in_seconds=plain(seen['next']))
    options = []
    for number, card in enumerate(seen['options'], 1):
        shown = dict(id=number, type=card['type'])
        if card['type'] == 'care_package':
            shown.update(item=card['item'], quantity=plain(card['quantity']), unit=card['unit'])
        else:
            shown['name'] = card['name']
        if card['type'] == 'dupe':
            shown.update(interests=card['interests'], attributes={a['name']: plain(a['value']) for a in card['attributes']}, traits=card['traits'], stress_reaction=card['stress'], overjoyed_response=card['joy'])
        options.append(shown)
    ids.give([seen['offer']])
    return dict(available=True, offer_id=ids.known[seen['offer']], options=options)


def answer(wanted, seen):
    """What choose_printable says"""
    if 'error' in seen:
        raise no(seen['error']) if seen['error'] in SAID else Refusal(seen)
    return dict(accepted=seen['accepted'], choice=wanted['choice'])
