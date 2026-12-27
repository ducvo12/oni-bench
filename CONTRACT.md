# Offline pilot v2

This synthetic exercise tests whether an agent can inspect a local scene, issue orders, manage scarce material and control time. It uses no game installation, network or provider. The eventual full-game endpoint is Temporal Tear traversal by any route, with successful agent systems compared on simulated time.

## Running a fresh attempt

Give the player [PLAY.md](PLAY.md) and only the `play` interface. Use a new run name for every attempt and one writer per run. Keep the demo, fixture, tests and prior attempts out of the player context. The local CLI relies on cooperation. For a blinded study the operator must isolate file access and mediate calls.

```sh
python3 -m oni_bench play runs/attempt-02.json start --variant B
python3 -m oni_bench play runs/attempt-02.json show
python3 -m oni_bench play runs/attempt-02.json history
```

The example assigns B. Omit the variant flag for A. Older A recordings keep their original challenge ID. The runner stores the layout in the trace, so the variant flag is valid only at start. Keep the [operator answer key](research/bunkhouse-key.md) out of the player context.

Start once. The player sends one JSON tool object at a time and submits with `finish` or reaches a limit. Replay the closed run with `python3 -m oni_bench replay runs/attempt-02.json`. Save an optional local SVG with `--svg artifacts/final.svg`. A new session starts paused with empty history, stock of three lumber and three sandstone, and a fresh colony. Start refuses to overwrite a file.

**Two independent results**

- **Objective** checks the final simulated structures against the geometry in the player sheet. All required structures must have finished. They are permanent, so the last required completion gives the exact success time, even during a long advance or while offscreen. The result is available only at closure or final replay. Earlier replay frames show no objective.
- **Evidence** counts visible order outcomes. The evaluator infers new plans and cancellations from changes in visible markers. Repeated edits within one batch produce only their observable net effect. A pending order becomes unknown if time passes out of view. Seeing the physical result can confirm it later. A successful receipt, silent skip or mere absence of a marker cannot establish completion.

A player can meet the goal without having observed all the work. A player can also complete many orders in the wrong layout. Report both results alongside calls, simulated time and any independently measured usage. No aggregate research score is assigned.

## Separate scripted smoke test

From the project root with Python 3.10 or newer, run the following. On Windows substitute `py -3` for `python3`.

```sh
python3 -m oni_bench demo
python3 -m oni_bench replay artifacts/demo.json --step 7 --svg artifacts/away.svg
python3 -m oni_bench replay artifacts/demo.json --step 8
python3 -m oni_bench replay artifacts/demo.json --svg artifacts/end.svg
python3 -m oni_bench demo --max-calls 9 --output artifacts/short.json
python3 -m oni_bench compare artifacts/demo.json artifacts/short.json
python3 -m unittest discover -v
```

**Watch steps 7 and 8.** Both show second 10. At step 7 the camera is away. The dig could have finished but the grader lacks evidence. Step 8 returns to the ladder, revealing air where rock used to be. Only then does the grader credit the dig.

The script requests the roster, inspects the rock above the starter ladder and deliberately cancels its first dig as a negative control. It reissues the order, pans away, advances 10 seconds and pans back. It then queues a ladder extension, an outhouse and three cots in one batch. The short run ends with five pending plans. The full run advances to second 600 and shows six completed orders and one cancellation. This is a deterministic interface check. The plan uses known fixture coordinates and makes no claim about ONI survival or agent skill.

## Boundaries and reproduction

- The [player sheet](PLAY.md) defines the requests. The [environment](oni_bench/environment.py) prevalidates the entire batch before reading terrain. It then applies orders in order, reserving and refunding immediately. Only shortages on otherwise legal placements generate warnings, once per material. Successful pan, batch, advance, wait and priority changes increment revision once. Menu switches, pins, reads and errors leave revision unchanged.
- The [controls](oni_bench/controls.py) check menu access and visibility. Wait checks at time zero and after each simulated second including its deadline. No arbitrary predicates, trap warnings, native frames or hidden status queries are available. Visible tiles may be inspected even when a plan covers the terrain.
- The [policy loop](oni_bench/harness.py) passes a text grid and copies of the episode's call and reply history. Returning `None` ends the run. For custom time budgets it caps wait at remaining time and stops before an oversized advance. Interactive play rejects either oversized request with a charged error. Both paths default to 32 calls and 600 seconds.
- The [v2 trace](oni_bench/contract.py) stores the initial viewport, each dispatched call, reply and local view, stop reason and usage. Named fixtures retain their challenge ID in CLI and policy traces. Interactive sessions also have notes indexed by calls already made. No private map or completion table is serialized. Replay executes all calls from a fresh colony and verifies every reply and view, even when displaying an earlier step. Step 0 is the initial view. The CLI also checks session budgets. Notes, provenance and provider billing cannot be authenticated by replay. Token counts are zero for the demo and null for unmetered policies.
- Demo replaces its output file. Use new paths for recordings. Comparison locates field differences without replay and exits 0 for equal traces, 1 for differences and 2 for input errors. Regenerate earlier v1 demo traces before replaying with v2.
- The map and fog are fixed. Worker labels are static. A single queue processes ten-second tasks, with preemption by priority. No navigation, support, oxygen, temperature, stress, survival or technology simulation is present. Unlimited paused thinking and free notes are pilot choices. The trial does not validate game fidelity, provider usage, permissions or commercial viability.

Rebuild with `python3 -m compileall -fq oni_bench tests`, then run `python3 -m unittest discover -v`. The acceptance suite includes scripted solutions. Keep it separate from the fresh-agent trial.
