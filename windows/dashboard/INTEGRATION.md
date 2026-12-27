# Connecting real runs

Not built here: MCP, the evaluator, sign-in and runner control. The only connection is a folder of
files, described in [README.md](README.md#data-format). Whoever writes that folder needs nothing from this program.

## What already lines up

| Dashboard field | Existing source | Gap |
| --- | --- | --- |
| `maps[].file` | BenchSnapshot export, or `GroundTruth.json` → `snapshot` in a scene bundle | Copy the file next to `run.json`. A scene's own `GroundTruth.json` won't open directly |
| `maps[].sim_s` | `timeSeconds` in `GroundTruth.json` | Plain exports hold only the cycle number |
| `advances` | `start_s`, `end_s`, `wall_s`, `target_x` in `advances.csv` | Rename nothing. Skip the warmup row if it isn't part of the run |
| `actions[].outcome` | Order states from `interface/` | Add a title, the cells and both clocks |
| `usage` | `USAGE_FIELDS` from the evaluation providers | Sum over requests. Keep `null` if any request didn't report |
| `evidence.cots[].completed_s` | Nothing yet | The runner counts builds but not when each finished |
| `evidence.cots[].reachable` | Nothing yet | Needs a check inside the game |
| `evidence.duplicants` | Names are in the snapshot | Alive or dead, with a time, is not exported |

The last three rows are what a real milestone check is waiting for.

## Decisions for the evaluator's owner

1. **What "usable" means.** This program uses finished, in time, on solid floor and reachable. It
   does not check assignment, or whether the cot is flooded, entombed or disabled.
2. **When night starts.** 525 s is my assumption: 600 s cycles with the last eighth as night. Confirm it in the game.
3. **Which map settles it.** A snapshot at nightfall would be better evidence than one at the end of the run.

Once an evaluator exists, its verdict should replace `Evaluation.Of` in `src/Model.cs`, or be shown beside it.
Until then the screen says that this is not an official score.

## Rules worth keeping

- Write `run.json` last. A folder without it is ignored.
- Set `synthetic` to `false` only for data that came from the game.
- Never turn a missing number into 0, or a plan into a result.
- Use one map window for the whole run. Actions and evidence use the map's `[x, y]`.
- Snapshot exports can hold more than an agent was shown. This is a viewer for people, so don't feed its files to a model.

## Code

| File | Contents |
| --- | --- |
| `src/Model.cs` | Loading, checks on the data, the milestone display check |
| `src/Terrain.cs`, `src/Sprites.cs` | Map artwork, all drawn in code |
| `src/MapView.cs`, `src/Timeline.cs` | The interactive map and the timeline |
| `src/MainView.cs`, `src/Main.xaml` | The screen |
| `src/Review.cs` | Tests and off-screen screenshots |