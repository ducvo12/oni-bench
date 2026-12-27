# ONI Bench · Survival feasibility review

December 21, 2026 · Source review only. No local gameplay, agent trial or speed measurement.

**First milestone** — Demonstrate one repeatable dig, build and reset in a single graphical Mac colony at normal speed. Then measure whether faster settings preserve the outcomes. The same test applies to a future headless runner.

## What the five investigations imply

| Investigation | Evidence that affects the design | Consequence |
| --- | --- | --- |
| [Simulation architecture](simulation.md) | The cell solver alone omits duplicant decisions and building behavior. A published modded test improved rendering while the colony advanced more slowly. | Keep the full game. Measure simulated seconds per unpaused wall second and valid episodes per total hour. |
| [Headless gameplay](headless.md) | A short Linux test showed movement with graphics off. The matching Mac Moono test ended at load. | Establish a graphical reference. Require sustained work, checkpoint recovery and a measured benefit before switching. |
| [Agent interface](interface.md) | OniMcp can observe orders and issue plans. Its completion condition can also fire on cancellation. | Treat events as reasons to pause. Verify physical outcomes independently. Audit the information an agent can see. |
| [Acceleration](acceleration.md) | Timing and task selection can change with performance modifications. No supported speedup has been measured here. | Explicitly select 1×. Test stock 2× and 3× independently before debug speeds or mods. |
| [Parallel trials](parallelism.md) | Capacity and session isolation remain unmeasured. Workers can share ports, saves and settings. | Start with one instance. Analyze recorded traces in parallel. Additional live workers need independent state and demonstrated throughput. |

## First test on a disposable colony

Start manually. [Steam’s automation terms](https://store.steampowered.com/subscriber_agreement/#4) are broad. [Klei’s modding guidelines](https://kleiforums.com/forums/topic/116697-modding-guidelines/) also refer to the Steam agreement. We have not established whether the proposed external controller is permitted. Clarify that before connecting one. Offline benchmark design and analysis of recorded outcomes can proceed independently.

1. Prepare an untouched paused survival save with no pending jobs, available workers, reachable dirt and sufficient ladder material. Record game build, settings, clock, roster, stock and target cell. Use a fresh copy for each run.
2. Queue a dig, then cancel while paused. Require intact dirt and no pending order. This negative control must never score as a completed dig.
3. Reissue the dig. Advance at normal speed. Verify the cell cleared, then queue a ladder there. Confirm a worker finishes it, the blueprint disappears and material is consumed. Log actual time and pause reasons. A rejected or stalled order is distinct from a failed measurement.
4. Save and reopen a checkpoint. Verify the ladder persists. Restore a fresh starting copy and verify intact dirt, absent ladder, original clock and inventory. Repeat the test. Stop if state leaks between trials.

This checks the plumbing. To test speed, follow the [paired comparison protocol](acceleration.md) on colonies with heat, oxygen, automation and navigation workloads. Start with normal-speed repeats to establish natural variation. Investigate changed verdicts, missed events and inconsistent loads. An unusual in-game strategy deserves a normal-speed replay, including a control without the suspected trigger. Preserve it if it works through ordinary player actions. Withhold an accelerated result if it only works at that speed.

## Design preferences to preserve

- Allow paused inspection of player-visible menus, overlays and revealed tiles, plus external research. Record the sources available during the run. Distinguish documented strategies from evidence of independent discovery.
- Allow whole batches of legal player orders while paused. Duplicants still perform the work. The runner owns saves, privileged controls and the grader.
- Let the agent request elapsed time or a player-visible event. A one-second minimum for timed requests is a proposal. Measure overshoot before fixing the interval. Report completion, interruption, cancellation and timeout separately.

**Scoring update** — [Technological progression](design.md) is the gameplay objective. Unattended survival remains a possible diagnostic for distinguishing automation from stockpiling.
