# Backend hook for a separate adapter

For the ladder-pilot work, or any future live adapter. Nothing in `interface/`
talks to the game. An adapter lives outside this folder, implements a small
`Backend`, and hands it to the same server the offline sources use. Validation,
skipping, warnings, fog filtering, order tracking and the MCP protocol are then
shared.

## Smallest ladder adapter

Two methods are enough: `observe` and `submit`.

```python
import sys
sys.path.insert(0, r"C:\path\to\windows\interface")
from oni_interface import Backend, Observation, Receipt, run_stdio

class LadderBackend(Backend):
    capabilities = frozenset({"ladder"})      # dig and tile are then refused

    def describe(self):
        return {"source": "ladder-pilot", "synthetic": False, "timeModel": "none",
                "details": {"candidates": [[25, 11]]}}      # optional, shown by get_status

    def observe(self):
        # Same cell and entity shapes as Inspection.json. None means hidden.
        return Observation(width=47, height=25, cells=cells, entities=entities, paused=True)

    def submit(self, orders):
        # Each order passed every check. Return one Receipt per order.
        return [Receipt(o.order_id, "unconfirmed", message="sent, not yet seen") for o in orders]

run_stdio(LadderBackend())
```

`examples/ladder_adapter_stub.py` is a complete runnable version with a fake
game behind it. The tests drive it through the MCP client.

To skip MCP and call the same path from Python:

```python
from oni_interface import Session
result = Session(LadderBackend()).call("place_orders", {"orders": [{"type": "ladder", "x": 5, "y": 7}]})
```

To run only the checks, with no backend and no dispatch:

```python
from oni_interface import check_orders, clean, Viewport
decisions = check_orders(clean(observation), Viewport(0, 0, 47, 25), [], [{"type": "ladder", "x": 5, "y": 7}])
```

## Backend methods

| Method | Needed | Default |
| --- | --- | --- |
| `describe()` | yes | |
| `observe()` | yes | |
| `submit(orders)` | yes | |
| `order_states()` | no | `{}`. The session then derives every state from `observe()` |
| `cancel(order_ids)` | no | refused unless `"cancel"` is in `capabilities` |
| `pause()` | no | reports `observe().paused`, changes nothing |
| `advance(seconds, until)` | no | refused unless `"advance"` is in `capabilities` |
| `reset()` | no | refused unless `"reset"` is in `capabilities` |
| `close()` | no | does nothing |

Fields of `describe()` other than those above, `camera` and `details` are ignored.
There is no separate describe tool.

Raise `BackendError(code, message)` for an expected failure. The caller sees both. Any other exception from a backend is reported as
`backend_failure` without its text, and the details go to stderr.

`Order` has `order_id`, `type` (`dig`, `ladder`, `tile`), `x`, `y` and
`material` (an element name or `None`, in which case the adapter chooses).

## Receipts

| Status | Use it when |
| --- | --- |
| `planned` | the backend has read back the blueprint or dig marker at that cell |
| `unconfirmed` | the command was sent, but nothing has been read back |
| `rejected` | nothing was placed. Add `reason` and `message` |

There is no `completed` receipt. The session reports `completed` only after an
observation shows a built ladder or tile, or a cell without natural rock. A
backend that claims completion without that evidence gets `unverified`.

A receipt's `message` is shown to the caller next to the order.

If `submit` raises, the session cannot know what was placed. It records the whole
batch as `unconfirmed` and does not retry. So when a guard fails before anything is
sent, return `rejected` receipts instead of raising. The caller then knows that
nothing was placed.

If `observe` fails right after `submit`, the receipts are still returned, with an
`observation_failed` warning. `get_orders` keeps answering with the last known states.
This suits a one-shot source that cannot be read once its command is used.

## Coordinates

`[x, y]` starts at the top left of the observed window, x right, y down. ONI's y goes up. With the window's `left` and
`topExclusive`:

```python
from oni_interface import to_game, from_game
gx, gy = to_game(x, y, left, top_exclusive)      # gx = left + x, gy = topExclusive - 1 - y
```

Keep the window fixed for a whole session. Order cells are stored in window
coordinates, so a moved window would point them at the wrong cells.

## Rules an adapter can rely on

- Orders arrive only if the cell is in the window, in the viewport and visible,
  its occupancy is known, and nothing on the building layer is in the way.
- Orders are refused with `not_paused` unless `Observation.paused` is `True`.
  `None` is refused too.
- Set `entities=None` if occupancy was not read. Ladders are then skipped with
  `occupancy_unknown`. An empty list means the area was read and is empty.
- Leave `colony_resources` and `alerts` as `None` when not read. The tools report
  them as unknown. If only one material was read, `{"Granite": 500}` turns on the
  shortage warning for it, but other minerals then count as zero.
- The built-in costs are 100 kg for a ladder and 200 kg for a tile. If the game
  reports another cost, the warning can be wrong. The adapter must check for itself.
- The session drops entities that touch a hidden cell, keeps only known fields
  and removes stored contents from readings. Adapters should still not send them.
- stdout belongs to the protocol. `run_stdio` points `print` at stderr.
- Reachability and duplicant skills are never checked for an adapter.
