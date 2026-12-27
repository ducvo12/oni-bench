# What ONI Bench could measure

Research review · December 21, 2026 · [Pilot protocol](README.md) · [Game interface evidence](feasibility.md)

**The most useful distinction is between two clocks.** A model can spend many turns repairing a design for a short simulation, or make one decision that has to work far into the future. The first varies opportunities to experiment. The second varies how long the solution must hold up. Change one clock at a time.

This is a targeted review of primary papers, project reports and public source, including preprints whose findings may change. Searches covered English and Chinese ONI projects, game environments, physics design tasks, forecasting, agent evaluation and simulator control. I found ONI interfaces and test infrastructure but no public study matching this exact protocol. That search cannot establish priority. All reported results below belong to the cited authors.

## 1. Game benchmarks and the agent interface

**What does the model actually have to do?** An interface can add an unintended test of mouse control, code generation or spatial transcription.

- The NeurIPS 2025 [Factorio Learning Environment](https://proceedings.nips.cc/paper_files/paper/2025/hash/75f3a62e55187bc3e5e5961fa2a46bcf-Abstract-Datasets_and_Benchmarks_Track.html) pairs open play with 33 bounded tasks. Its [agent interface](https://github.com/JackHopkins/factorio-learning-environment) lets agents act programmatically. Bounded tasks make it easier to locate a failure than a single survival score would.
- [FactorioBench](https://github.com/olamlabs/factorio-bench) uses the game interface and evaluates a frozen handoff under unseen disruptions. The [project report](https://olamlabs.ai/research/factorio-bench) describes pausing during agent deliberation. Borrow the independent replay principle. Mouse control and internet research would complicate the first ONI comparison.
- [BesiegeField](https://arxiv.org/html/2510.14980v3) already asks language agents to produce executable machine designs and revise them using physical feedback. [SciCrafter](https://arxiv.org/abs/2604.24697) uses timed Minecraft circuits to investigate where discovery and application break down. Both suggest decomposing failure, from choosing the wrong mechanism to executing a promising one incorrectly.

**Decision.** Give the model a small list of editable positions. A trusted runner translates the answer into the game. This sacrifices open-ended invention in exchange for a complete answer key. A later free-build track should report placement errors separately.

## 2. Engineering and scientific design

**The nearest precedents change the novelty claim.** Building an artifact, simulating it and letting a model revise it is established work.

- [PolyBridgeBench](https://arxiv.org/abs/2609.21493) is the closest game analogue. Across 189 levels, a valid bridge graph could still fail under motion. The authors report that every model improved within three calls, yet the best recovery after a physics failure under the strict budget was 22%. Correcting an illegal graph and repairing a collapsed bridge explain different kinds of improvement.
- [SciDesignBench](https://arxiv.org/abs/2603.12724) spans 520 tasks across 14 domains. Different models led single submissions and 20-turn refinement on the shared tasks. Separate initial quality from iterative performance even if both use the same simulator.
- [CADAgentBench](https://arxiv.org/abs/2612.06015) reports designs that passed visible checks and failed unseen loads. [PhysDesignBench](https://arxiv.org/abs/2611.40007) grades physical validity separately from task performance. For ONI, publish the success rule, show only early observations during revision and reserve later behavior for grading. Changing the heat load as well would introduce a second question about generalization.

**Decision.** Start with the cheapest design that meets a stated requirement. Maximizing retained heat and maximizing useful power exported are distinct objectives. Combining them without specifying their relative value would make a winner hard to defend.

## 3. Forecasting, temporal reasoning and risk

**What evidence could distinguish foresight from a good default?**

[ByteSized32](https://aclanthology.org/2024.acl-short.1/) asks models to predict state changes in text games. [ArchEval](https://arxiv.org/abs/2607.03601) separates predicting performance, optimizing with feedback and producing an artifact. [World Reasoning Arena](https://arxiv.org/abs/2603.25887) likewise distinguishes forecasting from using predictions to choose actions. The environments differ, but the distinction transfers.

A winning layout alone tells us little about how it was chosen. Ask for forecasts on the **same reference layout** in a separate session. A model picking its own easy-to-predict design changes the problem. Asking for a forecast before it submits could also change the design itself.

| Observed pattern | Possible explanation | Next check |
| --- | --- | --- |
| Good design, poor forecast | A robust rule happened to work | Swap heat sources and test matched cases where the best placement changes |
| Good forecast, poor design | It predicts well but struggles to search or interpret cost | Give two candidate layouts and ask it to choose |
| More spending at every longer deadline | It follows a simple verbal cue | Include chambers where the cheapest safe design stays the same |
| Higher revision score after a report | Extra deliberation alone may help | Compare with an equally long blind revision |

These are competing explanations. A performance pattern does not reveal an agent's internal reasoning.

**Risk is a separate axis.** [Answer, Refuse, or Guess?](https://arxiv.org/abs/2503.01332) varies the payoff for actions while holding questions fixed. Borrow that logic later. State the probability of a heat spike and the cost of failure, then evaluate decisions over both possible outcomes. A risky choice that happened to work once tells us little about whether it was worth taking. A deterministic chamber measures engineering margin under a deadline.

## 4. Evaluation design and uncertainty

[Is Self-Repair a Silver Bullet?](https://arxiv.org/abs/2306.09896) found that some code-repair gains disappeared when cost was taken into account. [AI Agents That Matter](https://arxiv.org/abs/2407.01502) documents the problems with comparing agent accuracy alone. Even with generous AI access, extra attempts must be controlled to interpret a result.

Use a shared first submission, then two independent continuations. Both get one revision. Only one gets physical observations. The model may keep its original answer. Report regressions as well as improvements. Selecting the best answer retrospectively would give the evaluator a decision the agent never made.

The [Agentic Benchmark Checklist](https://arxiv.org/abs/2507.02825) motivates testing the grader against known successes and misleading shortcuts. For ONI, try an empty upgrade list on an easy case, a late failure, a duplicate label, a sensor emptied of material and a trace missing its last sample. The first can be optimal. The second is unsafe. The third is invalid. The last two indicate a broken experiment if the model can only choose upgrades.

[Miller's evaluation statistics guide](https://arxiv.org/abs/2411.00640) recommends pairing comparisons and accounting for related questions. The unit of variation here is a chamber. Two horizons, repeated model samples and hundreds of temperature readings from it are still evidence about one chamber. Publish the individual results first. Use observed variation across fresh chambers to plan the size of any later study.

## 5. ONI simulation and control

[OniMcp](https://github.com/LIghtJUNction/OniMods/blob/main/mods/OniMcp/README_EN.md) has a plausible full-game path. [OniHarness](https://github.com/LIghtJUNction/OniHarness) provides a more limited, version-specific native solver path. See the [source audit and calibration protocol](feasibility.md) for why the distinction matters on this Mac.

## Reading order

Start with the PolyBridgeBench breakdown of legal designs versus working ones. Then inspect ArchEval's separation of prediction and optimization. Finish with Miller's sections on pairing and clusters. After each, try to name one way a poor design could receive a misleadingly high score in our proposed experiment.
