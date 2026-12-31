# ONI Bench for Windows

Runs an agent on a copy of an Oxygen Not Included colony, headless, with a small set of tools and fixed limits. Windows only: it uses the installed game, Steam and the C# compiler that
ships with Windows. Start with [SETUP.md](SETUP.md).

| Folder | Contents |
|---|---|
| `bench-runner/` | The runner. Default: the five-cot run with six tools (`baseline-v1`). Optional: `map-v1`, which has a `dig` for rectangles, `advance` instead of `wait`, and adds `get_events`, `batch`, `build`, `cancel`, `deconstruct`, `set_priority`, `harvest`, `sweep`, `mop`, `move_to`, `get_map`, `get_status`, `get_reports`, `get_resources`, `get_buildable`, `get_orders`, `find`, `get_research`, `set_research`, `get_skills`, `learn_skill`, `get_chore_priorities`, `set_chore_priority`, `get_schedules`, `set_schedule`, `get_printables`, `choose_printable`, `get_configure`, `configure`, `inspect_cell`, `inspect_id`, `inspect_dupe`, `run_script` and five tools for files. Also optional: [First Night](bench-runner/README.md#first-night), the same tools with an evaluation by the runner, and a [dashboard](bench-runner/README.md#the-dashboard) for it |
| `headless/v0.6/` | The ONI mod that runs the game without a window |
| `interface/` | The MCP protocol code that the tool servers use, and an offline synthetic colony |
| `dashboard/` | An earlier viewer for finished runs. A prototype with synthetic runs only |
| `cot-pilot/`, `dig-pilot/`, `research/native-placement/` | Four source files for orders through the game's own handlers. The build pins their hashes |

## What has been tried

- `baseline-v1` completed five cots in one live attended trial on December 26, 2026. One trial says nothing about repeatability.
- That trial used the code before selectable configs and `map-v1` were added. **The current code, including the baseline path, has only run offline.** The tests pin the baseline's
  prompt, tools and Codex settings to those of the trial. Rehearse it live before relying on it.
- `map-v1` has never run in the game. Watch its first live run and compare it with the screen.
- First Night has never run in the game either, and its start save still has to be made.
- The dashboard of `bench-runner` has only run offline, with stand-ins for the game, Codex, Claude Code and the model. No account was signed in for it, and no provider was asked. How long its pictures and saves take with a real colony is not known, and none of the saves has been loaded. Its exported files have been checked with made-up attempts that have secrets planted in them, not yet with a real one.
- The runner does not write the format of the older viewer in `dashboard/`.

Private and not included: saves, recordings, session logs, game files, built programs. See [ATTRIBUTION.md](ATTRIBUTION.md) for sources.
