# ONI Bench run review (prototype)

A local Windows program for looking through a finished run without opening ONI.
It reads files and nothing else. It never contacts the game, Steam, a model or a network.

**All the runs that come with it are synthetic.** The colonies, timings and token counts are
invented, and a yellow bar says so on every screen.

## Start it

Build it once (below), then double-click `OniBenchDashboard.exe`. Nothing to install, no admin rights. It needs
.NET Framework 4.8, which Windows 11 includes.

To open your own run, use **Open run**, drop a file or folder on the window, or run:

```powershell
.\OniBenchDashboard.exe C:\path\to\run-folder
```

## The four synthetic runs

| Run | Result | What it shows |
| --- | --- | --- |
| Three cots before nightfall | Met | Three finished cots, three duplicants alive |
| Third cot left as a blueprint | Not met | The program opens on this one. Two cots and a plan |
| Third cot finished after dark | Not met | The final map shows three finished cots, but one came 28 s late |
| Local agent, evidence missing | Can't be confirmed | A hidden cot, an unrecorded duplicant, unreported usage |

## Controls

| | |
| --- | --- |
| Zoom, pan | Mouse wheel, drag. Or `+`, `-`, `Shift`+arrows. `0` fits the colony. The overview is clickable |
| Tiles | Point to read, click to keep, arrows to move |
| Layers | `1` materials, `2` gas, `3` temperature, `G` grid |
| Time | `Space` plays, `[` and `]` step through the recorded maps. Click the timeline to jump |
| Actions | Click one to outline its tiles. **Not completed** lists what didn't finish |
| Other | `M` hides the side panels, `Esc` clears, `Ctrl`+`O` opens |

Zoomed in on gas or temperature, each tile shows its value.

## What the result means

The left panel lines up the recorded evidence with the final map. It is a display check,
**not an official score**, and its definition of "usable" is provisional:

- the final map shows a finished building, not a blueprint
- it was finished by nightfall (525 s unless the run says otherwise)
- every cell under it is solid
- the run recorded it as reachable

Each duplicant must be recorded alive at nightfall, or at the end of the run if that is earlier.
Missing evidence gives "Can't be confirmed", never a pass or a fail.

## Data format

A run is a folder with `run.json` and its maps. [example](example/run.json) is the
smallest useful one. Only `schema` and one final map are required. Leave out what you
don't have, or use `null`. The screen then says "Not recorded" and never shows it as zero.

| Field | Contents |
| --- | --- |
| `schema` | `oni-bench-dashboard/run-1` |
| `synthetic` | `true` shows the yellow bar. `false` hides it. Missing shows a warning |
| `maps` | `sim_s`, `file` (a name in the same folder) and `final`. Exactly one is final. Earlier maps are optional and feed the timeline |
| `advances` | `start_s`, `end_s`, `wall_s`, `target_x`, as in the runner's `advances.csv`. Speed is `(end_s - start_s) / wall_s` |
| `actions` | `id`, `sim_s`, `elapsed_s`, `tool`, `title`, `outcome`, `detail`, `completed_s`, `cells` as `[x, y]` |
| `evidence.cots` | `cell` (any cell of the cot), `completed_s`, `reachable`, `action` |
| `evidence.duplicants` | `name`, `alive`, `observed_s`, and `died_s` if dead |
| `usage` | Token counts. `src/Model.cs` has the names |
| `budgets` | `name`, `used`, `limit`, `unit`. Any limit, cloud or local |
| `milestone`, `time`, `agent` | Goal numbers, run clock and a label |

`outcome` uses the order states from `interface/README.md`: `completed`, `in_progress`, `planned`,
`unconfirmed`, `unverified`, `cancelled`, plus `skipped`, `done` and `error`.

Times ending in `_s` are seconds. `sim_s`, `start_s`, `end_s`, `completed_s`, `observed_s` and `died_s` are
on the game clock. `elapsed_s` and `wall_s` are real time.

Maps are **BenchSnapshot exports, unchanged** (versions 1 to 5), with `[0, 0]` at the top left.
You can also open an export on its own. Hidden cells lose their contents on load, and an
object partly in a hidden cell is not named, as in the exporter.

## Build and check

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Review
```

This uses the C# compiler that ships with Windows. It builds the program, runs the tests and redraws
`review\*.png`. No window appears. The first build also draws `src\app.ico` and writes the synthetic runs to `fixtures\` and the map of `example\`,
which needs Python. To write them again: `python -B tools\make_fixtures.py`.

## Limits

- No real run has been loaded, because no run in this format exists yet.
- Nobody has used it by hand yet. Tests send wheel and key events and call the click, pan and zoom code directly.
  Dragging, the file picker, file drop and animation still need a person.
- Checked at 1600 × 940 and 1120 × 680, at 100% scaling.
- Between recorded maps nothing is filled in. The timeline jumps from one to the next.
- The final map decides whether a cot exists. A cot built in time and later removed would count as missing.
- Cots, pods, ladders, tiles and a few others have artwork. Other buildings show as plain boxes,
  and pipes and wires as small squares.
- Runs you open are forgotten when you close the program. There is no side-by-side comparison.

[INTEGRATION.md](INTEGRATION.md) covers connecting it to real runs.