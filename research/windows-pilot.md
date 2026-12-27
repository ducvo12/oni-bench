# Windows pilot · December 21

## What we ship

Keep the evaluator usable without a game install. Publish our scenario specifications, example synthetic observations, grader and version checks. For game-backed runs, each participant supplies their own licensed installation and generates a disposable local starting save. Keep game binaries, assets, saves, credentials and installation paths out of the public package. Record build, active DLC, mods, settings and a local starting save fingerprint for each comparison. Matching seeds alone cannot establish equal starting states.

## Development colony

Duc supplied world coordinate `V-SNDST-C-1072445064-0-1A-0` for the first Windows pilot. Keep this map in the development set. Record observations against the paused save, since the coordinate alone does not capture the starting state.

## First manual observations · Windows

Duc designated the paused state with one ladder at the left edge of the starting chamber as the baseline. Target the solid cell immediately above that ladder. Gossmann stands nearest on the left, Camille at the Printing Pod and Ren on the right. Errand Proximity is enabled. The coordinate alone does not identify this save. In this session the first manual save replaced the initial entry, so preserve a named checkpoint and verify it by reloading.

- Duc reported that reloading Test1 after digging a second tile and saving Test2 restored the visible earlier state.
- Gossmann dug the target in all three manual repeats. This shows repeatable worker selection for one order. No timing, whole-state or speed comparison was recorded.
- In a separate save, Duc observed visible partial excavation surviving reload. Exact remaining work was not measured. Do not use this partially dug checkpoint as the starting state.
- Proposed next check: from the same baseline, pause and enable digging only for Gossmann among the three workers. Queue two reachable, equally prioritized dig orders at different distances, farther first. Repeat from baseline with proximity on and off, keeping worker eligibility identical and verifying the setting on each load. Record which cell Gossmann starts first. A consistent change shows an effect on task choice. Identical choices are inconclusive about the setting's effect elsewhere.

## Original calibration protocol (separate from the single-tile repeats)

Use a separate colony. Follow the [dig, ladder and reset sequence](survival.md#first-test-on-a-disposable-colony) on Windows at 1×. Keep other construction idle and select an accessible target. Measure the same material before and after the build and check the actual tile, since inventory alone can change for unrelated reasons. Record any missing evidence as unknown.

1. Repeat the same sequence from the original paused state three times. Record the cancelled order separately from the completed dig.
2. For each run log unpaused real seconds, elapsed simulation seconds, total wall time including reset, and whether the physical outcome and restored state match. Keep failures.
3. Report simulated seconds per unpaused real second and valid trials per total hour. If a reset differs or the outcomes disagree, diagnose that before trying 2×. Three runs are a smoke test only.

Manual traces test the scoring logic. They cannot establish that an autonomous observer can capture facts reliably. The first research task after calibration is [oxygen recovery](../oxygen-recovery.md).

## Permission question (unsent)

[Steam Subscriber Agreement §4.C](https://store.steampowered.com/subscriber_agreement/#4) covers automated interaction. [Klei's ONI modding guidance](https://kleiforums.com/forums/topic/116697-modding-guidelines/) references the Steam terms. Resolve both before live autonomous runs.

> We're developing a research benchmark for single-player Oxygen Not Included. Each participant would supply a licensed copy. We would distribute only our own code and task descriptions. Is there an authorized way for a local mod to expose player-visible observations and accept normal game orders from an AI in disposable offline colonies? Would unattended repeated trials, publication of aggregate results, or paid research use require separate authorization? Which distribution or research build should we use?
