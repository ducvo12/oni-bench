# Offline agent interface

A local MCP server that lets an agent look at an ONI colony and plan digging,
ladders and tiles. It runs on recorded captures or on a small synthetic colony.
It never starts, reads or changes the game, and it uses no network, model or API key.

Python 3.10 or newer, standard library only. Nothing to install. The benchmark recordings are private and not in
this repository, so the parts that read them have nothing to show here.

## Try it

PowerShell, from any folder:

```powershell
cd windows\interface
python -B examples\demo.py                      # all recordings, then dig and build a shaft
python -B examples\bridge_agent.py bridge-wide  # a scripted agent solves an unseen layout
python -B -m unittest discover -s tests         # about 30 seconds. Tests that need recordings are skipped
```

Call tools yourself, one per line. Pipe them in, because Windows PowerShell removes
the quotes from JSON passed as an argument:

```powershell
'get_status', 'view', 'inspect_tile {"x":20,"y":13}' | python -B run.py call --scenario shaft --pretty
'view {"network":"liquid"}' | python -B run.py call --recorded C:\path\to\Scene_folder
```

Save a run and repeat it in a new process:

```powershell
'place_orders {"orders":[{"type":"dig","x":12,"y":14}]}', 'advance_time {"seconds":9}' |
  python -B run.py call --scenario shaft --journal $env:TEMP\journal.json
python -B run.py replay --scenario shaft $env:TEMP\journal.json
```

To use it from an MCP client, register this stdio command. Pick one source:

```json
{"mcpServers": {"oni-offline": {"command": "python",
  "args": ["-B", "C:\\path\\to\\windows\\interface\\run.py", "serve", "--scenario", "shaft"]}}}
```

## Sources

| Source | What it is | Time |
| --- | --- | --- |
| `--recorded <Scene_ folder>` | A benchmark capture. Reads only Manifest, C_Structured and Inspection, and checks their hashes | Frozen. Orders stay plans |
| `--recorded <export.json>` | A snapshot export, versions 1 to 5 | Frozen. Orders stay plans |
| `--scenario shaft` | Synthetic colony with fog, two rooms and short materials | Toy simulation |
| `--scenario bridge`, `bridge-wide`, `bridge-mirrored` | A gap to cross without enough material in stock | Toy simulation |

## Tools

| Tool | Use |
| --- | --- |
| `get_status` | Source, clock, camera, limits and what the source does not record |
| `set_camera` | Center the view, up to 48 by 25 cells |
| `view` | Rows of element symbols, objects, duplicants and orders. Optional network |
| `inspect_tile`, `inspect_building`, `inspect_duplicant` | Details for things in view |
| `get_resources`, `get_alerts` | Stock and notifications where known, loose stacks and badges in view |
| `place_orders` | An ordered batch of up to 200, with `dryRun` and `expectedRevision` |
| `get_orders`, `cancel_orders` | Order states, and cancelling open orders |
| `pause`, `advance_time` | Time runs only for the seconds asked, or until an event |
| `reset`, `get_journal` | Start over, and list the calls needed to repeat a run |

`[x, y]` starts at the top left of the observed window with y down. It does not
change when the camera moves.

## What the results mean

**Unknown is not empty.** Hidden cells are `?` or `unknown`. Facts a source does not
record are `null` or `known: false`. An object partly in fog is not named. Its visible
cells report `occupantsKnown: false` and take no orders.

**Plans are not results.**

| State | Meaning |
| --- | --- |
| `planned` | The plan exists. `blocked` says why nobody can work on it |
| `in_progress` | A duplicant has taken it |
| `completed` | The built object or cleared rock was observed |
| `unconfirmed` | It was sent, but the plan was not seen |
| `unverified` | The source claims an outcome that the observation does not support |
| `cancelled` | The plan was removed |

**Skipped and warned.** A bad cell is skipped with a reason, and the rest of the batch
goes ahead. A malformed call is refused whole. A shortage gives `insufficient_materials`
with the missing kilograms, and the plan is still placed, as in the game. If stock was
not recorded the warning is `material_availability_unknown` instead.

**Contents are not shown.** Readings such as "Storing 40 / 100 kg" are removed. Pipe
packets stay, because the player sees them in an overlay.

## Limits

- The simulation is a toy. Durations, reach and movement are invented. Gas, heat, needs,
  skills, schedules and priorities are missing. Do not compare its times with ONI.
- The placement rules cover layers, solid rock, neutronium and overlaps. They have not
  been checked against the game. Buildings the rules do not know count as blocking.
- The 200 kg tile cost matches all 480 tiles in the recordings. The 100 kg ladder cost
  is from general knowledge.
- Captures leave out buildings that are cut off by fog or the crop edge. Orders within
  four cells of an unknown cell carry `edge_uncertain`.
- Real fog appears only in the three version 1 exports, which hold terrain and no
  objects. Fog combined with objects is tested on synthetic data.
- The bridge layouts and the agent that solves them have the same author. They show the
  tools are sufficient, not how a model would perform.
- A full view can be large. The biggest here is 78 KB, with the liquid network listed.
  A smaller camera reduces it.
- One client per process. State is in memory and ends with the process.
- No MCP SDK is installed here, so the client in the tests is this project's own. Its
  traffic was checked once against the official SDK's schemas. No third-party client
  has connected.

## Files

| Path | Contents |
| --- | --- |
| `oni_interface/` | Server, session, placement rules, sources, simulation and client |
| `examples/` | Demo, scripted agent and a ladder-only adapter stub |
| `tests/` | `test_mcp.py` goes through the client. `test_core.py` checks leaks, parity and invariants |
| [ADAPTER.md](ADAPTER.md) | The hook for a separate backend |
