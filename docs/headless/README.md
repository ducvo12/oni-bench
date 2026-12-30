# Headless runner

[ONI Bench](../../README.md) · [Windows setup](../../windows/SETUP.md) · [Runner reference](../../windows/bench-runner/README.md) · [Headless bridge](../../windows/headless/v0.6/README.md)

The Windows runner controls a copy of a colony in the installed game. It separates **simulation time** from the time an agent spends thinking. A model can spend a minute deciding where to put a cot without costing the colony a minute of oxygen.

## One run, from launch to wake-up

1. **Prepare the session.** The runner checks the save, objective, tool profile and budgets. It records the resolved configuration and file hashes so the operator can identify what ran.
2. **Start ONI.** The [headless mod](../../windows/headless/v0.6/) runs with Unity's `-batchmode -nographics` flags. A local session directory carries commands and status between the controller and the game. The mod loads a copy of the input save.
3. **Pause for decisions.** The [MCP server](../mcp/README.md) accepts observations and orders. The [in-game helper](../../windows/bench-runner/game/Host.cs) reads game state and invokes native handlers. Placing a blueprint creates work for the colonists.
4. **Run the clock.** In the expanded profile, the agent calls `advance` to end its turn. The [watcher](../../windows/bench-runner/game/AdvanceWatch.cs) checks wake conditions after game updates. No agent scripts run during this interval.
5. **Return control.** When play pauses, the agent receives elapsed time, the current clock and the reasons it woke. It can read events from the most recent interval in which time passed.

For example, an agent might request 120 seconds and ask to wake when a cot is ready. If construction finishes after 35 seconds, the agent can inspect the colony then. If an emergency occurs first, the agent can respond while construction is still underway.

## What has been tested

| Version | Evidence |
| --- | --- |
| Original six-tool pilot | One attended headless trial completed five cots in 135 simulated seconds. |
| Configurable runner and expanded server | At commit `8ac7b87`, the offline suite reported 812 tests, 10 skipped for missing recordings and no failures. All 588 contract checks passed. |

The offline tests use stand-ins to exercise behavior. Contract checks verify assumptions about the installed game's code. Live testing still needs to establish how the game handles headless pop-ups, camera changes between worlds and the timing of interrupts.

## Choosing a profile

The default `baseline-v1` preserves the six-tool pilot interface. The configurable runner was introduced after that trial. The [expanded configuration](../../windows/bench-runner/configs/map-v1.json) pairs the 44-tool profile with a five-cot objective that uses `advance` in place of `wait`.

See [build and installation](../../windows/SETUP.md) for prerequisites and the [runner reference](../../windows/bench-runner/README.md) for preflight checks, run limits and session files.
