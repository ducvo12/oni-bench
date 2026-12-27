"""A scripted agent that bridges a gap it has never seen, using only MCP tool results.

It is not told the floor height, gap position, gap width, stock or how much rock yields.
The same code runs on every bridge scenario. No model is involved.

    python -B examples/bridge_agent.py bridge-wide
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oni_interface.client import connect


class Screen:
    """Look up cells by window coordinates in one view result."""
    def __init__(self, view):
        self.view, self.box = view, view['viewport']

    def phase(self, x, y):
        col, row = x - self.box['left'], y - self.box['top']
        if not (0 <= col < self.box['width'] and 0 <= row < self.box['height']):
            return None
        char = self.view['rows'][row][col]
        return None if char == '?' else self.view['legend'][char][1]


def bridge_gap(client, log=print):
    """Plan, dig for material, build and check. Returns a summary."""
    status = client.call('get_status')
    width, height = status['window']
    client.call('set_camera', x=width // 2, y=height // 2, width=48, height=25)
    view = client.call('view')
    screen, (name, x0, feet) = Screen(view), view['duplicants'][0]
    floor = feet + 1

    # Walk out from the duplicant both ways, at foot height, until rock.
    row = {x0}
    for step in (-1, 1):
        x = x0 + step
        while screen.phase(x, feet) not in (None, 'solid'):
            row.add(x)
            x += step
    gap = [x for x in sorted(row, key=lambda x: abs(x - x0)) if screen.phase(x, floor) != 'solid']
    if not gap:
        raise RuntimeError('no gap found')
    side = 1 if gap[0] > x0 else -1
    wall = (min(row) if side > 0 else max(row)) - side
    log(f'{name} stands at [{x0},{feet}]. The floor is missing at x = {gap[0]}..{gap[-1]}.')

    cost = status['costsKg']['tile'] * len(gap)
    stock = client.call('get_resources')['colony']['kg']
    material = max(status['materials'], key=lambda m: stock.get(m, 0))
    log(f'The bridge needs {cost} kg. Stock has {stock.get(material, 0):g} kg of {material}.')

    # Dig the wall behind the duplicant, one cell at a time, until the stock covers the cost.
    dug, targets = [], [(wall - side * dx, feet - dy) for dx in range(3) for dy in range(3)]
    while client.call('get_resources')['colony']['kg'].get(material, 0) < cost:
        if not targets:
            raise RuntimeError('ran out of cells to dig')
        x, y = targets.pop(0)
        tile = client.call('inspect_tile', x=x, y=y)
        if not tile['visible'] or tile['cell']['element'] != material or tile['cell']['constructed']:
            continue
        placed = client.call('place_orders', orders=[dict(type='dig', x=x, y=y)])['results'][0]
        if placed['status'] != 'planned':
            continue
        client.call('advance_time', seconds=120, until='orders_settled')
        order = client.call('get_orders')['orders'][-1]
        if order['state'] == 'completed':
            dug.append([x, y])
        else:
            client.call('cancel_orders', orderIds=[order['orderId']])
    log(f'Dug {len(dug)} cells for material: {dug}')

    revision = client.call('get_status')['revision']
    batch = [dict(type='tile', x=x, y=floor, material=material) for x in gap]
    placed = client.call('place_orders', orders=batch, expectedRevision=revision)
    ids = {r.get('orderId') for r in placed['results']}
    log(f'Placed {placed["summary"]}, material warnings: '
        f'{sum("warnings" in r for r in placed["results"])}')
    client.call('advance_time', seconds=600, until='orders_settled')
    states = {o['orderId']: o['state'] for o in client.call('get_orders')['orders'] if o['orderId'] in ids}
    cells = [client.call('inspect_tile', x=x, y=floor)['cell'] for x in gap]
    done = (all(s == 'completed' for s in states.values()) and len(states) == len(gap) and
            all(c['constructed'] and c['element'] == material for c in cells))
    clock = client.call('get_status')['clock']['seconds']
    log(f'Bridge finished: {done}, after {clock} game seconds and {len(client.calls)} calls.')
    return dict(done=done, gap=gap, floor=floor, dug=len(dug), seconds=clock, calls=len(client.calls))


if __name__ == '__main__':
    with connect('--scenario', sys.argv[1] if len(sys.argv) > 1 else 'bridge') as mcp:
        sys.exit(0 if bridge_gap(mcp)['done'] else 1)
