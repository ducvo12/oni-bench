# ONI Bench · Study design

## Agreed direction

- Study causal reasoning and autonomous experimentation. Use technological progress as the gameplay outcome, with separate measures for each capability.
- Compare frontier providers first. OpenAI, Anthropic and DeepSeek are candidates. A purpose-built ONI agent can come later.
- Prioritize token consumption when comparing equally successful runs. Track cycles to each milestone as a separate resource. Growth matters in context. A small colony on a harsh map may be a sound decision.
- Preserve paused inspection, external research, player-visible information, batches of ordinary orders and event-driven play as described in the [feasibility review](survival.md).

## Separate perception from planning

Start with the [blind perception pilot](../perception/CONTRACT.md). Choose candidate targets before looking at either rendering. Retain the counts of readable in both, native only, simplified only and neither. Keep targets excluded for uncertain alignment separate. Only the first group enters the existing matched scorer. A higher score on the intersection can conceal lost information elsewhere.

A smaller PNG can still use the same number of visual tokens. For example, the pilot guide's 47 × 25 grid at 32 pixels per tile is 1504 × 800. Under [Anthropic's documented patch calculation](https://platform.claude.com/docs/en/build-with-claude/vision#resolution-and-token-cost), either rendering at this size uses 54 × 29 = 1,566 visual tokens before any other prompt content. An independent 16-pixel-per-tile capture of that grid would use 27 × 15 = 405. These are estimates for ordinary image input within the stated resolution limits. A change of resolution is a separate experiment. Keep the crop helper lossless and require the same scale inside each pair.

If a rendering improves recognition, test whether it also reduces extra inspections or failed repairs at matched task success. Charge each screenshot, reply, retry and tool result to the episode, including failed attempts. Report capture-to-decision time alongside simulated time. See the [evidence and experiment design](visual-efficiency.md).

## Proposed first comparison

Give each model the same interface, memory allowance, event controls, search access and starting saves. This compares the models inside one common agent loop. Evaluating each provider's complete product would also measure differences in its built-in tools and memory. Choose which comparison to run before selecting versions or spending credits.

Start with fixed tools. Repeat with isolated, agent-written analysis programs that can read recorded observations and propose batches of orders. Each program stops before game time resumes. The agent still decides what experiment to run and what to do next. Count code-generation tokens, bound execution time, record tool output and reset files between episodes. A continuously running controller would be a separate condition because it could react indefinitely without another model call.

## What evidence counts?

| Question | Proposed evidence | Main pitfall |
| --- | --- | --- |
| Did technology advance? | Record the first verified use of each chosen technology, cycles elapsed and cumulative tokens. Include failures at the budget limit. | An unlock or unbuilt blueprint can exaggerate progress. |
| Did the agent identify a cause? | On matched scenarios with different underlying faults, score its predictions about an unseen intervention against actual outcomes. | The same broad fix can work on two different faults. |
| Did the agent experiment effectively? | Let it choose tests, then measure improvement in held-out predictions under a fixed test budget against an equally long reconsideration without new measurements. | Counting experiments rewards unnecessary or repetitive tests. Report initial accuracy too. |

For example, give two colonies the same symptom of declining oxygen. One has an intermittent power shortage, the other a supply bottleneck. Give the agent access to player-facing evidence, then let it choose whether and how to investigate. In separate copies, the evaluator tests interventions the agent has not already tried. Verify that the faults are distinguishable, that interventions produce different predictions and that unequal starting resources do not reveal the answer. Preserve unrestricted approaches in the progression run. Use these controlled cases for diagnosis.

## Decisions still open

1. Common model interface or complete provider products? Fixed tools, temporary programs or persistent controllers?
2. Which milestones count, what demonstrates useful operation and how should colony losses affect credit?
3. Which environments represent the intended challenge? Start from identical paused saves within each comparison. Vary resource access, thermal pressure and geography across saves. Reserve whole maps for evaluation. Repeat fixed orders on one save first to measure simulation variance separately from agent variance.
4. Define the token budget and stop rule. Record input, output, cached and reasoning usage as reported, avoiding double counting. Keep a separate cost log. [OpenAI](https://developers.openai.com/api/docs/guides/token-counting) and [Anthropic](https://platform.claude.com/docs/en/build-with-claude/token-counting) document model-specific accounting. An unreported quantity is unknown, never zero.
