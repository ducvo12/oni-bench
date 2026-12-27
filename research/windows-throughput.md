# Windows 7800X3D · Can stock 2× finish the same work sooner?

**Unmeasured on the target.** A [player’s 7800X3D report](https://kleiforums.com/klei-bug-tracker/oni_so/frequent-freezes-r45139/) describes stalls roughly every ten seconds on one problematic save. It supplies neither paired clock rates nor matched outcomes. Keep stalls in elapsed time. The [Windows pilot](windows-pilot.md) establishes worker choice in three repeats only.

## Public measurement path

1. OniHarness reads [GameClock.Instance.GetTime() into simulationSeconds and replaces status.json](https://github.com/LIghtJUNction/OniHarness/blob/659fd9b45a9c5775a4b24b4595e9a00776679f5f/runtime/OniHarness.Runtime/Mod.cs#L227-L270). Its [camera callback](https://github.com/LIghtJUNction/OniHarness/blob/659fd9b45a9c5775a4b24b4595e9a00776679f5f/runtime/OniHarness.Runtime/Mod.cs#L123-L134) counts every callback but increments rendered frames once per distinct Unity frame. Neither counts advancing simulation steps.
2. The [smoke runner](https://github.com/LIghtJUNction/OniHarness/blob/659fd9b45a9c5775a4b24b4595e9a00776679f5f/scripts/runtime.py#L289-L329) confirms resume, takes monotonic timestamps, verifies a fresh paused sample and subtracts the initial clock. In action.json use `simulationSecondsAdvanced / timings.runningWallSeconds`. Top-level `wallSeconds` is the requested duration. The measured interval starts after resume confirmation and ends before pause takes effect, so clock progress during those calls can inflate short estimates. This is a clock observation, with no guarantee every chore ran correctly.

**Windows boundary.** The [published run](https://github.com/LIghtJUNction/OniHarness/blob/659fd9b45a9c5775a4b24b4595e9a00776679f5f/docs/verification/performance-loop.json) identifies Linux x64 and a modded development save. The [launcher](https://github.com/LIghtJUNction/OniHarness/blob/659fd9b45a9c5775a4b24b4595e9a00776679f5f/scripts/runtime.py#L130-L148) depends on a Linux process check. I found no equivalent Windows demonstration combining Null graphics, no window, advancing clock, completed work and independent reload. Keep one foreground graphical session. A separate log filename leaves the [save, preferences and sync risks](parallelism.md#establish-independence-before-timing) unresolved. Use disposable local copies outside cloud sync, verify the loaded colony and autosave destination, and preserve the master hash.

## What can be recovered locally

- [Klei’s Windows guide](https://support.klei.com/hc/en-us/articles/360052993772-Oxygen-Not-Included-DLCs-Logs-and-Useful-Information-for-Bug-Reports) says to preserve Player.log before relaunch. Check retained startup and error lines for build, graphics backend, mod loads and exceptions where present. The two JSON records above require prior instrumentation. File timestamps cannot separate play, pauses and loading.
- Hash an owned checkpoint now. On manual reload inspect cycle, roster, ladder, target condition and pending orders. Recheck proximity and worker permissions each time. A later save can show excavation but cannot identify the digger or reconstruct elapsed wall time. No Windows files were examined here.

## Minimal manual decision

Run two pairs in opposite order (1× then 2×, then 2× then 1×). Each time reload the verified paused one-ladder baseline, never the partial dig. Hold build, DLC, mods, camera, autosave policy, proximity on and original worker eligibility fixed. While paused queue only the solid tile immediately above the left ladder. Confirm speed, resume and record locally with a visible elapsed timer. Note first worker, completion, order clearance and any interruptions from resume onward.

Time **the first visible cycle-number change after resume to the next change**. This gives one complete cycle regardless of starting phase. Record seconds per cycle, including freezes, and total load-to-finish time separately. Compare worker, dug cell, cleared order, live roster and survival alerts at the same ending boundary. The dig may precede the timed cycle. Score it separately. Keep failed attempts and invalidate timing on pauses or missed boundaries.

Advance to a busy-save test only if both controls agree, all four outcomes match and the slowest 2× cycle beats the fastest 1× beyond recording uncertainty. Report both paired time ratios. Otherwise retain 1× and inspect the first divergence. This screens a starter colony only. Use the [longer fidelity protocol](acceleration.md#compare-repeated-play) before grading survival.
