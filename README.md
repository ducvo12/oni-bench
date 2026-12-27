# ONI Bench

An independent research project on how agents plan and adapt in Oxygen Not Included. Unaffiliated with Klei Entertainment or Valve.

## Start here

- For a local experiment without ONI, follow the [offline construction pilot](CONTRACT.md).
- For the agent interface, see the [MCP design record](research/mcp-design.md) and [material dictionary](research/materials.csv). The design includes tools still under development.
- Start with the [Windows runner and dashboard](windows/README.md), [build instructions](windows/SETUP.md) and [source credits](windows/ATTRIBUTION.md). The default six-tool profile is preserved alongside the opt-in `map-v1` profile. The configurable runner has only been tested offline.
- The Windows pilot requires a separately installed game. Game files, colonies, raw captures and account settings stay local. Historical notes refer to earlier experiments and local artifacts.

## Offline tools

**[Review a BenchRanch v0.15 or v0.16 capture](perception/studio/README.md)** in the local five-arm studio. On Mac double-click [Open Perception Studio.command](Open%20Perception%20Studio.command) or run `python3 -m perception.studio`. Start with one complete Scene folder. Built-in trials use local scripts only. See the [Windows runner audit](research/studio-audit.md).

**Try the [blind perception pilot](perception/CONTRACT.md)** with Node 22.2+ and no additional packages. Run `mkdir -p runs` and then `node perception/pilot.mjs demo runs/perception-demo` for a synthetic pair and scripted answers. For raw screenshots, start with the [offline crop helper](perception/ALIGNMENT.md). The operator guide covers human verification and scoring. Before interpreting results, read the [visual efficiency review](research/visual-efficiency.md) and [offline audit](research/offline-audit.md).

**Inspect a paused snapshot** by opening the [local viewer](renderer/index.html) in a browser. Choose **Ranch demo** for plants, critters, eggs and loose items or **Utility demo** for connected pipes and wires. The [v1 through v5 formats and checks](renderer/README.md) describe the Windows interchange contract.

**Windows mod controls** — In a loaded colony, pause and click **Snapshot** to save a JSON file. The optional [Icon Check](research/rendering-assets.md#manual-acceptance) shows a visual comparison on screen and saves no file. The two mods can be enabled together.

Give each manual mod action a visible button. Keep its entry point on screen in the colony, explain when pausing is required, and show success or failure beside the action. Keyboard shortcuts are optional. Check button placement with the other mods enabled.

**Play the offline construction pilot** with `python3 -m oni_bench play runs/practice.json start` from this folder. Give a fresh player only the [player sheet](PLAY.md) and access to the play command. The [operator guide](CONTRACT.md) covers grading, replay, tests and a separate scripted demo. Python 3.10+ with the standard library is sufficient.

**Long-term goal** — Compare agent systems on reaching and traversing the Temporal Tear by any route. Report success first and rank successful attempts by simulated time on matched starts. Report token usage separately as the primary inference efficiency measure. Track technological progress, population and environment difficulty for context.

**Research focus** — Causal reasoning and autonomous experimentation in Oxygen Not Included. The synthetic pilot checks the interface and grader. It supplies no evidence yet about those capabilities, survival performance or provider rankings.

See the [study design and open decisions](research/design.md) and [survival feasibility review](research/survival.md). The [Windows pilot](research/windows-pilot.md) records the first manual gameplay observations. In a separate headless Windows demonstration, one agent completed five cots in 135 simulated seconds. This single run establishes feasibility only.

## Windows research · December 22

- [One paused viewport](research/windows-snapshot.md) — A source review and manual verification plan for a local, read-only JSON export. No mod has been installed or tested here.
- [Throughput and fidelity](research/windows-throughput.md) — Three digs repeated the same worker choice. The proposed four-run comparison measures a complete cycle separately from the dig.
- [Player interface and permissions](research/windows-contract.md) — Check that hidden cells stay hidden even in action responses. A cancelled order and a completed dig must lead to different outcomes. The proposed 64-cell test limit applies only to the fixture.
- [Oxygen experiment and viability](research/oxygen-viability.md) — First test whether choosing a diagnostic improves forecasts for untried repairs. Compare with inspecting the starting state alone. If a visible warning already gives away the fault, keep that case for interface testing and find a harder pair.

The offline tests use original synthetic records. [Klei’s general mod guidance](https://support.klei.com/hc/en-us/articles/27787028069012-General-Mod-and-UGC-Guidelines) incorporates Steam rules. Permission for unattended play and commercial deployment remains unresolved.

## Earlier proposal · Insulation calibration

Keep the small, exhaustively scored chamber below as a possible check of the measurement tools. It has too few design choices for the open-ended benchmark.

December 21, 2026 · Proposed pilot, no game trials or model scores yet.

**When does a cheap engineering solution last long enough?** Give an agent the same thermal problem twice, once with a short deadline and once with a long one. Can it save material when that is safe, and spend more when a delayed failure makes that necessary?

Start with single submissions. Once the grader works, test whether one simulator report improves a revision beyond what the same model achieves by reconsidering on its own. The [research review](research.md) explains the evidence behind each choice. The [feasibility notes](feasibility.md) separate source inspection from the first experiment we still need to run.

## Why this question

Consider a player deciding how much of an oxygen plant to build today. A partial solution might buy enough time to solve a more urgent problem. Giving full credit only for the standard build would punish good judgment. Giving credit for any design still working at the first check would reward some doomed ones.

We can capture that tradeoff in a much smaller problem where we can check every legal answer. This measures **adapting a design to a stated time horizon**. A single submission could succeed through a heuristic. Claims about planning, risk preferences or an internal world model would require more evidence.

## A first task small enough to audit

Build a sealed test chamber in ONI sandbox. A warm region threatens a protected region. Four labeled wall positions can each take an ordinary or insulated tile. Fill every position, using at most two insulated tiles. All other cells, materials, initial temperatures and masses are fixed by the task. There are 11 possible layouts, including zero upgrades. Count upgrades as the task's cost unit. This is a simplified budget, not an estimate of the colony's full construction cost.

> Keep every marked sensor at or below the temperature limit at each scheduled check through the stated deadline. Among designs that do so, use the fewest insulated tiles. Submit the labels you would upgrade, or an empty list for none.

Give the model the grid, cell properties, allowed parts and behavior notes, sensor locations, temperature limit, schedule, horizon and output format. It sees no saves, tools, search results or prior attempts. The runner places the tiles. No changes are allowed once the clock starts.

**Example for discussion, entirely hypothetical.** A one-upgrade wall works through the short deadline but overheats later. A two-upgrade wall lasts through both. If no cheaper wall works, one is optimal for the short task and two for the long one. Now change the initial heat load so one upgrade lasts through both. An agent that always spends more when it sees a longer deadline should lose credit on the second pair.

### Establish the answer before scoring a model

1. On development chambers, try the [six-run feasibility check](feasibility.md). Choose deadlines, sampling cadence, acceptable clock drift, temperature tolerance and limit from those traces. No fixed cycle count is justified yet.
2. Run all 11 layouts through the long deadline. Read both horizons from the same trace. Record the hottest protected sensor at every scheduled check. Reject missing samples, changed sensor contents or mismatched initial states as run failures.
3. For each horizon, find the fewest upgrades among safe layouts. Accept every tied optimum. Confirm a short-deadline failure never becomes a long-deadline pass under this cumulative rule. Recheck borderline cases. Exclude unstable or unsolvable chambers before collecting model answers.
4. Freeze the problem rules and hold out whole new chambers. Include cases where the minimum changes and cases where it stays fixed. Check that the geometry makes placement matter, such as equally expensive layouts with different outcomes. If that never happens, redesign the chamber.
5. Keep the private table of traces separate from model inputs. If replay is stable, grade against this table and spot-check it with fresh ONI runs. This makes the small pilot possible even with manual resets.

## What we measure

**Primary outcome per brief** — a legal, safe design using the minimum number of upgrades. Report successful briefs out of all assigned briefs. Separately show illegal answers, overheating, safe but wasteful answers and optimal ones. Treat game or runner errors as unresolved trials to rerun. Never silently drop them.

**Horizon diagnostic** — how often both answers for the same chamber are optimal. Show results for changing and unchanged requirements separately. Compare with always using the same layout, a rule that spends more at the longer deadline, and uniform random choice over the 11 layouts. Compute the random baseline exactly from the table. Select any tuned baseline on development data only.

**Forecast diagnostic** — in fresh contexts, give everyone the same preselected reference layout per chamber. Ask for the maximum protected temperature reached through each horizon before revealing any results. Report mean absolute error in °C by horizon against a simple prediction that the starting temperature stays unchanged. This separates forecasting from choosing an easy design. Later, ask for predictions about the model's own committed design as a separate exercise.

## Agent architecture and experiment order

| Condition | Information available | What it tells us |
| --- | --- | --- |
| A · Single submission | Task only | Initial design quality |
| R · Blind revision | Same task and original answer, one more call | Value of reconsidering |
| B · Feedback revision | Same as R plus a standard report from the first run | Additional value of simulator evidence |

Run A first. Fork its exact context into isolated R and B calls. Both receive identical legality feedback, both may keep the initial design, and both must commit to one final answer. For legal designs, B sees only early sensor readings through a fixed cutoff before the short deadline. Withhold the remaining trajectory and all alternative layouts. For invalid designs, neither receives readings. Report the full comparison and the subset with legal initial designs separately.

Match model version, sampling settings, tool access, call count and output limits between R and B. Randomize branch order. Record input and output tokens, latency and simulation work. Score the last commitment, including regressions. **B versus R** estimates the effect of access to this report. **B versus A** combines the report with an extra attempt. Rereading a reported measurement does not qualify as a forecast.

### Pilot scale and decision

Start with two development chambers and four held-out chambers, two of each horizon pattern. Eight held-out briefs require eight initial calls, 16 revision calls and four separate reference forecasts if one call predicts both horizons. The full table requires 66 long traces across six chambers before repeats. Measure the wall time for one trace before committing to that workload.

Show all eight paired outcomes, wins, losses and ties, and the difference in success rates. Treat each chamber as a group. Four handpicked groups can expose a broken grader or a useful failure pattern. They cannot establish a model ranking or a reliable population effect. Fix any task defects on development data and use fresh held-out chambers after consequential changes.

**Continue** if measurement is repeatable, some cheap designs fail late, the simple rules leave room for improvement, and early readings contain useful information about later outcomes. Otherwise revise the task before scaling. If the pilot works, expand to freer sandbox builds and unseen heat loads.

## Deferred questions

- **Risk** needs uncertainty and an explicit cost of failure. A later intervention task could vary the probability of a severe heat load and the penalty for overheating while holding layout options fixed. Score expected loss across possible loads, including the cost of unnecessary protection.
- **Autonomous recovery** adds work queues, incomplete orders and live decisions. The [earlier oxygen recovery concept](oxygen-recovery.md) remains an alternative for studying plan tracking after the sandbox experiment.
