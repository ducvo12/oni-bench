# ONI Bench

An exploratory benchmark for AI agents in Oxygen Not Included. The first goal is to learn how the design of an agent and the design of its evaluation interact. This is a proposed pilot. No trials have run.

## Start with a prediction

An agent reports that it fixed a colony's oxygen supply. Everyone is alive and the air is breathable. The oxygen diffuser is still offline. The agent opened a chamber full of oxygen.

Should it pass? For a rescue task, possibly. For a repair task, how long should we wait before we trust the fix? Decide what would count as evidence before seeing any agent scores.

## First task to try

Give the agent a paused colony with falling oxygen levels and a fixed amount of simulated time to intervene. Then disable its controls and let the colony run unattended. Tell the agent the goal, limits and scoring rule up front.

**Proposed outcome.** Every original duplicant survives. At each scheduled sample during the unattended period, a specified fraction of a fixed living area has breathable oxygen above a specified mass per tile. Grade from the simulator independently of what the agent reports. Accept any legal solution. A pass establishes recovery for that window only.

**Calibrate the grader on one development save.** Choose the area, thresholds, sampling interval and time windows with three scripted runs. Keep the full oxygen traces.

| Run | Expected result | What a surprise would tell us |
| --- | --- | --- |
| Do nothing | Fail | The colony may recover on its own. |
| Release a limited pocket of oxygen | Pass an early check, fail later | The test may end too early to detect depletion. |
| Restore a working oxygen supply | Pass | Check the deadline, room coverage and whether the repair took effect. |

Freeze the rule before testing fresh saves. Try to fool it by sealing off the monitored room. If that works, revisit how we measure exposure before comparing agents.

## First architecture experiment

**Does a structured plan help the same model recover more colonies than free-form notes?** A duplicant may take time to carry out an order. A model can mistake an accepted order for a completed repair. Predict which agent will detect a stalled order and what the action log would show.

- **Agent A** writes a short free-form note for its next turn.
- **Agent B** uses the same space for a subgoal, an expected observation and a fallback if progress stalls.

Both agents choose an action and update the note in one model call. Keep the model, observation format, tools, recent history, decision schedule and token limits identical. Clear memory between trials. Use a fresh copy of the same starting state for each arm. Alternate which arm goes first. Record actual tokens, runtime and invalid actions.

The **runner** owns resets and the clock. The **agent** sees observations and requests legal actions. The **grader** reads the full game trace. Keep editor commands, reset controls and hidden state out of the agent's tools.

After calibration, try five unseen saves with three repeats per arm. Report successes out of three for each arm on each save. Separate simulator failures from agent failures. Inspect disagreements for evidence of replanning. A difference estimates the effect of this note format on these tasks. It cannot establish general planning ability.

## Can we run it?

Try [OniMcp](https://github.com/LIghtJUNction/OniMods/blob/main/mods/OniMcp/README_EN.md) on a disposable save. Verify that we can read oxygen by tile, pause during inference, issue an ordinary order, observe its completion, advance a measured interval and restore the starting state three times. Record game and mod versions and clock drift. Manual reloads suffice for calibration. [ONI AI Control](https://github.com/sniperdown/ONI-AI-Control/blob/main/docs/VERIFIED.md) documents a disabled load endpoint. Neither bridge has been tested here on macOS.

## Read with a question in mind

1. [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) — Which facts belong in the action log, and which decide the score?
2. [Factorio Learning Environment](https://proceedings.nips.cc/paper_files/paper/2025/hash/75f3a62e55187bc3e5e5961fa2a46bcf-Abstract-Datasets_and_Benchmarks_Track.html) and [FactorioBench](https://github.com/olamlabs/factorio-bench) — How does switching from a game API to mouse and keyboard change the skills under test?
3. [AI Agents That Matter](https://arxiv.org/abs/2407.01502) — Could extra calls or tokens explain a performance gain?
