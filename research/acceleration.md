# How fast can a survival colony run without changing the result?

**Keep stock 1× as the referee.** Try stock 2× and 3× first, with the full colony, native simulation and ordinary survival rules running. Qualify each speed separately. I found no published comparison establishing equivalent survival behavior on this Mac across speeds. This is a proposed test. No game was launched.

## What the evidence supports

The [community timing reference](https://oxygennotincluded.wiki.gg/wiki/Cycles#Timings) lists 600 simulated seconds per cycle, stock 1×/2×/3× and debug super speed at 10×. Ideal wall times are 600, 300, 200 and 60 seconds respectively. These are targets. [OniMcp’s speed interface](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/Tools/Impl/Core/GameSpeedTools.cs#L34-L75) exposes three running levels and defaults conditional advances to level 3. Explicitly request and verify 1× for controls.

- **Frame rate can mislead.** [Klei’s performance report](https://kleiforums.com/forums/topic/173883-performance-improvement-progress/) measures frame-time variability. In [CycleTrim’s November 2026 measurements](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/docs/cycletrim-async-simulation-20261110.md#L3-L55), full-map 3× rendering rose from 7.04 to 15.24 FPS while simulation throughput fell from 1.40 to 1.27 game seconds per wall second. Short samples, paging, differing warmups and a replacement solver limit generalization.
- **Performance mods can affect decisions.** [Fast Track’s optional patch](https://github.com/peterhaneve/ONIMods/blob/d46d8d48a234659132e85e63cc01b4db33628aef/FastTrack/PathPatches/AsyncPathPatches.cs#L23-L44) can defer chore selection pending reachability updates. [One player in 2022](https://kleiforums.com/forums/topic/138444-beta-fast-track-performance-mod-for-oxygen-not-included/page/3/#findComment-1568604) timed 100 game seconds at speed 3 in 81 seconds without Fast Track and 41 with it. That single colony provides no repeat spread or outcome comparison.
- **Higher multipliers remain experimental.** [Customizable Speed’s author](https://steamcommunity.com/sharedfiles/filedetails/?id=2002421412) warns about possible critter production changes and bugs around 15× without quantifying risk. This establishes no safe cutoff. [Klei fixed a frame-dependent timer sensor in 2020](https://kleiforums.com/forums/topic/117890-game-update-408314/). Test pulse timing again before attributing a present discrepancy to that historical bug.

## Compare repeated play

1. Choose paused survival saves representing early oxygen scarcity, a busy colony with pumps and automation, and a mature heat-stressed base. Include a known failing strategy alongside a viable one. Pin save hash, internal build, architecture, DLC, difficulty, camera, autosaves and observation method. Verify clock, population, inventories and orders after each independent reload from an untouched master.
2. Run five stock 1× repeats per scenario for three cycles. Replay identical player orders at fixed game times, pausing at the same boundaries. Let Duplicants choose their work. Then randomize order within five fresh pairs of 1× and candidate runs. For debug or a single mod, first compare its enabled 1× against stock 1× to isolate configuration effects.
3. Log actual game-clock change divided by monotonic unpaused wall time, including stalls. Also report valid episodes per total hour including reloads, pauses and failures. Record FPS separately. Sample every ten game seconds and capture transitions as they happen. The linked clock percentage rounds to 0.1% of a cycle (0.6 seconds), too coarse for short pulses.

Compare temperatures and phase crossings, gas and liquid mass by region, pipe deliveries and backflow, sensor edges through actuator response, reachability after door changes, travel and chore completion times. Reconcile opening stocks plus production and imports less consumption, losses and exports against closing oxygen, water, calories and fuel. Track starvation, suffocation, deaths, their timing and the final survival verdict.

## Decide and investigate

Before comparing speeds, select critical event sequences and a few run summaries such as peak crop temperature, minimum oxygen reserve and pump response delay. Set acceptable errors from gameplay thresholds, keeping them smaller than the distance to a verdict change. Use the full traces for diagnosis. If 1× verdicts disagree or normal variation exceeds those tolerances, suspend grading and recalibrate.

Stop on mismatched loads, missed inputs, missing telemetry or 30 unpaused wall seconds without progress. Record infrastructure failures separately. Count genuine collapse as an outcome.

Suspend acceleration on any verdict change, broken critical sequence or paired difference outside tolerance. For each summary, also flag a median paired shift larger than the median absolute difference between independent 1× runs plus measurement resolution. Investigate flags before adoption. Require all five pairs per scenario to pass, with faster end-to-end completion in at least four and median time savings of at least 20%. Repeat over the intended grading horizon. These proposed screening rules cannot exclude rare effects.

For a surprise, preserve the trace and locate the first divergence. Replay from the original pre-intervention master five times at stock 1× and five at candidate speed. Remove the suspected trigger in matched controls. If the causal sequence recurs at 1× and disappears without the trigger, retain it as legitimate gameplay. If confined to acceleration or unresolved, withhold accelerated scoring and adjudicate at 1×.
