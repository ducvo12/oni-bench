"""Example of a ladder-only adapter over the shared server. The game here is fake.

A real adapter would replace FakeGame with its own reads and commands, and keep the rest.
FakeGame uses ONI's grid, where y goes up. The adapter converts to window cells.

    python -B examples/ladder_adapter_stub.py [ok | silent | refuse | crash | running]

ok       the blueprint appears and can be read back
silent   the command is accepted but nothing appears
refuse   the game says no
crash    the connection drops after the first order of a batch is placed
running  the game is not paused, so no order may be sent
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oni_interface import Backend, Observation, Receipt, from_game, run_stdio, to_game

LEFT, TOP_EXCLUSIVE, WIDTH, HEIGHT = 100, 60, 12, 8       # The observed window in grid cells.


class FakeGame:
    def __init__(self, mode):
        self.mode, self.blueprints, self.commands = mode, [], 0

    def cell(self, gx, gy):
        if gx >= 110:
            return None                    # fog
        return ('SandStone', 'solid') if gy < 54 else ('Oxygen', 'gas')

    def place_ladder(self, gx, gy):
        self.commands += 1
        if self.mode == 'crash' and self.commands > 1:
            raise ConnectionError('pipe closed')
        if self.mode == 'refuse':
            return False
        if self.mode != 'silent':
            self.blueprints.append((gx, gy))
        return True


class LadderBackend(Backend):
    capabilities = frozenset({'ladder'})

    def __init__(self, game):
        self.game = game

    def describe(self):
        return dict(source='ladder adapter stub', synthetic=True, timeModel='none')

    def observe(self):
        cells = []
        for y in range(HEIGHT):
            for x in range(WIDTH):
                found = self.game.cell(*to_game(x, y, LEFT, TOP_EXCLUSIVE))
                cells.append(found and dict(element=found[0], phase=found[1]))
        entities = [dict(kind='building', id='Ladder', cells=[list(from_game(103, 54, LEFT, TOP_EXCLUSIVE))])]
        entities += [dict(kind='blueprint', id='Ladder', reading='Planned construction',
                          cells=[list(from_game(gx, gy, LEFT, TOP_EXCLUSIVE))])
                     for gx, gy in self.game.blueprints]
        return Observation(WIDTH, HEIGHT, cells, entities, paused=self.game.mode != 'running')

    def submit(self, orders):
        receipts = []
        for order in orders:
            cell = to_game(order.x, order.y, LEFT, TOP_EXCLUSIVE)
            if self.game.place_ladder(*cell):
                # The session upgrades this to planned once observe() shows the blueprint.
                receipts.append(Receipt(order.order_id, 'unconfirmed'))
            else:
                receipts.append(Receipt(order.order_id, 'rejected', 'game_refused',
                                        'The game did not accept a ladder here.'))
        return receipts


if __name__ == '__main__':
    run_stdio(LadderBackend(FakeGame(sys.argv[1] if len(sys.argv) > 1 else 'ok')))
