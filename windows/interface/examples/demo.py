"""End-to-end offline demo. Every step goes through a real MCP client and server process.

Part 1 reads recorded captures and shows that orders on them stay plans.
Part 2 digs and builds a ladder shaft in a synthetic colony, then resets and replays it.

    python -B examples/demo.py            all recordings and the synthetic colony
    python -B examples/demo.py --quick    one recording and the synthetic colony
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from oni_interface.__main__ import replay
from oni_interface.client import ToolFailure, connect

PROJECT = ROOT.parent


def recordings():
    return (sorted(PROJECT.glob('BenchmarkCaptures/Scene_*')) +
            sorted(PROJECT.glob('snapshot/exports/*.json')) +
            sorted(PROJECT.glob('renderer/v0.16/example-v5/Scene_*')))


def digest(path):
    files = sorted(path.iterdir()) if path.is_dir() else [path]
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def expect(condition, text):
    if not condition:
        raise SystemExit(f'FAILED: {text}')
    print(f'    ok  {text}')


def pick_cells(view):
    """Choose cells using only what the view shows: two rock cells and two open ones."""
    left, top = view['viewport']['left'], view['viewport']['top']
    busy = set()
    for _, _, _, places in view['objects'] or []:
        for place in places:
            busy |= {tuple(place)} if isinstance(place[0], int) else set(map(tuple, place))
    rock, free = [], []
    for y, row in enumerate(view['rows'], top):
        for x, char in enumerate(row, left):
            if char != '?' and (x, y) not in busy:
                (rock if view['legend'][char][1] == 'solid' else free).append((x, y))
    return rock[:2], free[:2]


def recorded(path):
    before = digest(path)
    with connect('--recorded', path) as client:
        status, view = client.call('get_status'), client.call('view')
        print(f'\n{status["source"]}: {status["window"]}, {view["hiddenCells"]} hidden cells, '
              f'not recorded: {", ".join(status["notRecorded"]) or "nothing"}')
        people = client.call('inspect_duplicant')
        if people['known'] and people['duplicants']:
            print(f'    duplicants in view: {[(d["name"], d["cell"]) for d in people["duplicants"]]}')
        alerts = client.call('get_alerts')
        badges = Counter(b['badge'] for b in alerts['badgesInView'] or [])
        print(f'    badges in view: {dict(badges)}, notification list known: '
              f'{alerts["notifications"]["known"]}')
        rock, free = pick_cells(view)
        batch = ([dict(type='dig', x=x, y=y) for x, y in rock] +
                 [dict(type=t, x=x, y=y, material='SandStone') for t, (x, y) in zip(('ladder', 'tile'), free)])
        if not batch:
            expect(view['hiddenCells'] == status['window'][0] * status['window'][1],
                   'everything is hidden, so there is nothing to order')
            batch = [dict(type='dig', x=0, y=0)]
        placed = client.call('place_orders', orders=batch + batch[:1])
        reasons = Counter(r['reason'] for r in placed['results'] if r['status'] == 'skipped')
        warnings = Counter(w['code'] for r in placed['results'] for w in r.get('warnings', ()))
        print(f'    orders: {placed["summary"]}, skipped: {dict(reasons)}, warnings: {dict(warnings)}')
        try:
            client.call('advance_time', seconds=60)
            expect(False, 'a frozen frame must refuse to advance')
        except ToolFailure as error:
            expect(error.code == 'time_not_available', 'time cannot pass in a recording')
        orders = client.call('get_orders')
        expect(orders['counts'].get('completed', 0) == 0, 'no order is reported as completed')
        if orders['orders']:
            done = client.call('cancel_orders', orderIds=[o['orderId'] for o in orders['orders']])
            expect(done['counts'] == {'cancelled': len(orders['orders'])}, 'all plans cancelled')
        expect(client.call('reset')['revision'] == status['revision'], 'reset restores the recording')
    expect(digest(path) == before, 'source files are unchanged')


def synthetic():
    print('\nSynthetic shaft: connect the upper room to the lower one with a ladder at x = 12')
    with connect('--scenario', 'shaft') as client:
        start = client.call('get_status')['revision']
        client.call('set_camera', x=16, y=17, width=30, height=22)
        batch = []
        for y in range(14, 20):
            batch += [dict(type='dig', x=12, y=y), dict(type='ladder', x=12, y=y)]
        batch += [dict(type='ladder', x=12, y=y) for y in range(20, 24)]
        batch += [dict(type='tile', x=26, y=10, material='SandStone'),
                  dict(type='ladder', x=15, y=12),      # inside the Headquarters
                  dict(type='dig', x=16, y=14),         # a built tile
                  dict(type='dig', x=10, y=11),         # open air
                  dict(type='ladder', x=2, y=20)]       # fog
        placed = client.call('place_orders', orders=batch)
        print(f'    orders: {placed["summary"]}')
        for row in placed['results']:
            if row['status'] == 'skipped':
                print(f'      skipped {row["type"]} [{row["x"]},{row["y"]}]: {row["reason"]}')
        short = [w for r in placed['results'] for w in r.get('warnings', ())
                 if w['code'] == 'insufficient_materials']
        print(f'      {len(short)} orders warn about material. First: short {short[0]["shortKg"]} kg '
              f'of {short[0]["material"]}')
        extra = placed['results'][16]['orderId']
        client.call('cancel_orders', orderIds=[extra])
        print(f'    cancelled the tile order {extra}')
        expect(client.call('get_orders')['counts'] == {'planned': 16, 'cancelled': 1},
               '16 plans, nothing completed before time passes')
        step = client.call('advance_time', seconds=120, until='order_completed')
        print(f'    advanced {step["elapsedSeconds"]} s, stopped on {step["stopReason"]}: {step["orders"]}')
        while True:
            step = client.call('advance_time', seconds=120, until='orders_settled')
            print(f'    advanced {step["elapsedSeconds"]} s, stopped on {step["stopReason"]}: {step["orders"]}')
            if step['stopReason'] == 'orders_settled' or not step['elapsedSeconds']:
                break
        expect(step['orders'] == {'completed': 16, 'cancelled': 1}, 'all 16 orders completed')
        built = [client.call('inspect_building', x=12, y=y)['buildings'] for y in range(14, 24)]
        expect(all(b and b[0]['id'] == 'Ladder' and b[0]['kind'] == 'building' for b in built),
               'ten built ladders are visible in the shaft')
        final = client.call('get_status')['revision']
        journal = client.call('get_journal')['entries']
        expect(replay(client, journal) is None, f'replay of {len(journal)} calls matches every revision')
        expect(client.call('get_status')['revision'] == final, 'replay ends in the same state')
        expect(client.call('reset')['revision'] == start, 'reset restores the starting state')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument('--quick', action='store_true')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    found = recordings()
    if not found:
        print('No recordings found. Running the synthetic part only.')
    for path in found[:1] if args.quick else found:
        recorded(path)
    synthetic()
    print('\nDemo finished.')


if __name__ == '__main__':
    main()
