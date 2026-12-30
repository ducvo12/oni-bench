# MCP server

[ONI Bench](../../README.md) · [Python server](../../windows/bench-runner/agent/map_server.py) · [Tool manifest](../../windows/bench-runner/profiles/map-v1.json) · [Design record](../../research/mcp-design.md)

The Python server gives an agent a way to play *Oxygen Not Included* through text. Its central design problem is deciding how much of the colony to describe at once. A map shows where things are. A table identifies the objects on it. Inspection supplies details when the agent needs them.

## Reading a colony

The agent starts with an 80 × 60 viewport centered on the Printing Pod. By default, `get_map` returns five grids with the same coordinates. The agent can request smaller regions and select individual layers.

| Layer | What it shows |
| --- | --- |
| Structures | Terrain, plants and building footprints |
| Fluids | Liquids, gases and vacuum |
| Entities | Colonists and critters |
| Orders | Planned construction and other marked work |
| Debris | Loose items on the ground |

A single symbol can stand for several objects. If two colonists share a tile, the entities grid shows `*` and the accompanying table gives each colonist a separate ID at the same coordinates. The agent can pass either ID to `inspect_dupe`.

Unrevealed cells appear as `?`. The interface aims to preserve information the player can see, including totals displayed by the game. A resource total alone does not reveal the positions of hidden items. The [map renderer](../../windows/bench-runner/agent/map_boards.py) also supports overlays for temperature, power, plumbing and other systems.

## Placing a cot

This illustrative exchange uses the expanded `map-v1` profile. The original live pilot used a smaller set of tools.

1. The agent checks the floor and outstanding orders with `get_map`.

   ```json
   {"anchor":"bottom_left","x":98,"y":97,"w":8,"h":5,"overlays":["structures","orders"]}
   ```

2. It calls `build` with the bottom-left tile of the proposed cot.

   ```json
   {"type":"Cot","x":100,"y":98,"materials":["Sandstone"]}
   ```

   A successful response identifies the construction order.

   ```json
   {"accepted":true,"id":142,"materials":["Sandstone"]}
   ```

3. The agent ends its turn with `advance`, asking to wake when order 142 resolves or after 60 game seconds. Default emergency interrupts still apply.

   ```json
   {"seconds":60,"orders":{"any":[142]}}
   ```

4. On waking, it checks `get_events` for completion or cancellation. If the order is still pending, `get_orders` can show its current state. A completed cot receives its own object ID.

## Programming the agent's turn

The [44-tool profile](../../windows/bench-runner/profiles/map-v1.json) includes gameplay tools, Python execution and five workspace operations. Two tools help reduce repeated model calls.

- `batch` executes a list of calls in order. If one placement fails, earlier successful placements remain in the colony.
- `run_script` lets the agent process results before they enter model context. For example, a script could inspect all visible storage bins and return only those containing sandstone. Its game calls use the same validation and visibility checks as direct calls.

Scripts run in a [Windows sandbox](../../windows/bench-runner/agent/sandbox.py) with a workspace scoped to the run. Neither batches nor scripts can call `advance`. The agent must explicitly hand control back to the [runner](../headless/README.md) before time passes.

See the [implementation notes](../../windows/bench-runner/README.md) for individual tools, limits and known differences from the game. The expanded profile has only been tested offline.
