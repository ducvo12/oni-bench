# Does a simpler picture make an agent cheaper?

Literature and documentation review · December 23, 2026 · No model, game or timing run was performed for this note.

**Short answer.** Redrawing a scene at the same pixel size should not change its image-token count under the published Anthropic, OpenAI and DeepSeek rules. Gemini's current budget is chosen by a resolution setting. Simplification can only save image tokens *indirectly*, if the simpler drawing stays readable at a smaller size or lower setting. It could also cut reasoning, repeat looks or failed repairs. I found no study that measures that whole chain in a game. Treat it as a hypothesis.

Sources are primary papers, official documentation and project repositories, opened on the date above. Many papers are preprints. Items marked **derived** are arithmetic from the cited rules, not measurements.

## Six changes that are easy to confuse

| Change | Image tokens billed by a hosted API | What can be lost |
| --- | --- | --- |
| Redraw at fixed pixels | Same under size-based rules | Any state the new style omits, merges or misdraws |
| Resize | Falls in steps with patch count, unless the provider was already shrinking it | Small objects, thin lines, cell edges |
| Crop | Can fall if the crop uses fewer patches or tiles | Everything outside. May trigger another look |
| JPEG, WebP or smaller PNG | Same under size-based rules at fixed dimensions. Upload bytes can fall | Lossy artifacts or a color shift if profile information is stripped |
| Provider detail setting | Changes as documented for that model | Detail, outside the experimenter's direct control |
| Pruning inside the model | No discount unless the provider reports one | Whatever the selector drops |

Pruning papers mostly report compute or latency on models the authors host. Those gains do not transfer to an API invoice.

## What providers count today

The [pilot contract](../perception/CONTRACT.md) example is a 47 × 25 grid. At 32 pixels per tile it is 1504 × 800. At 16 it is 752 × 400. Image tokens only, ordinary image input, **derived**:

| Provider rule | 32 px/tile | 16 px/tile |
| --- | --- | --- |
| [Anthropic](https://platform.claude.com/docs/en/build-with-claude/vision): one token per 28 × 28 patch, rounded up per side. Both sizes fit both resolution tiers | 1,566 | 405 |
| [OpenAI](https://developers.openai.com/api/docs/guides/images-vision), `gpt-6-astra` or `gpt-5.6-*` at `high` or `original`: 32 × 32 patches × 1.2 | 1,410 | 375 |
| [Gemini 3 and 4](https://ai.google.dev/gemini-api/docs/media-resolution): approximate budget set by `media_resolution` | 1,120 default, 280 at `low` | Same settings, same budgets |
| [DeepSeek](https://api-docs.deepseek.com/guides/vision) `deepseek-flash`: based on dimensions after automatic resizing | At most 1,024. Exact count not derived | Not derived |

Details that can spoil a comparison:

- **OpenAI.** The sizing table does not list the newer `gpt-6.1` to `gpt-6.3` models, so do not assume the row above covers them. `low` fits the listed models' image within 512 × 512, which leaves about 11 pixels per tile here (**derived**). On `gpt-5.4`, `low` can cost *more* than `high`. A separate [`image.context_compression`](https://developers.openai.com/api/docs/guides/prompt-caching) setting for tool images defaults to `auto`. Fix it explicitly and log the effective value. I found no statement of how it affects billing.
- **Gemini.** The [image guide](https://ai.google.dev/gemini-api/docs/image-understanding) still describes 258-token tiles alongside the newer budgets. Trust the usage returned for the exact model.
- **Anthropic.** Oversized images are normally shrunk first, but oversized computer-use screenshots are rejected. [Coordinates refer to the resized image](https://platform.claude.com/docs/en/build-with-claude/vision-coordinates), so an unnoticed resize can look like a perception error.
- **All.** Model names, rules and prices change. Save the documentation date, model ID and raw usage record with every run.

## What the evidence supports

### Changing the drawing

**The closest precedent is mixed.** [GridProbe](https://arxiv.org/abs/2611.34152) asks models about identical Sokoban and maze boards drawn with flat or textured sprites. With grid lines present, switching from flat to textured changed localization by −6.7 to +1.7 points depending on the model. Adding a coordinate ruler added 12.5 to 71.7 points. On flat maze boards *without* grid lines GPT-6.1 located 43.3% of marked cells, and 88.8% with the ruler. Visible coordinates mattered more than sprite style, and hard-to-see boundaries are a plausible risk. Models often answered for a neighboring cell, on boards no larger than 12 × 12. In a 47 × 25 ONI view, a wrong answer may mean the model looked in the wrong place, not that it misread the tile. The pilot supplies center pixels, which may help but does not remove the ambiguity.

- [OCCAM](https://arxiv.org/abs/2504.03024) masks Atari backgrounds. Trained policies kept similar or better scores and resisted visual changes, but stayed sensitive to changed game rules. The best level of abstraction varied by task. These are small reinforcement-learning agents, not language models.
- [Visual prompt engineering for video models](https://arxiv.org/abs/2607.25537) points the other way. Making abstract scenes *more* realistic improved video-model reasoning.
- [See, Symbolize, Act](https://arxiv.org/abs/2603.11601) found accurate symbols added to a frame helped every tested model. Symbols the model extracted itself could hurt. In Atari, symbols without the frame did poorly.

### Resizing, cropping and compression

- [VTC-Bench](https://aclanthology.org/2026.acl-long.195/) found plain downsampling beat many pruning methods on common benchmarks, partly because many questions never needed the detail. Selective methods did better on some chart content. Include downsampling as a baseline to isolate the effect of redrawing.
- [VisionThink](https://arxiv.org/abs/2507.13348) reports that quarter-resolution images suffice for most general questions but not text-heavy ones. Its trained model asks for the full image when needed. Without a penalty it drifted to always asking.
- In See, Symbolize, Act, one model's object-detection F1 rose from 0.31 at 160 × 210 to 0.68 at 1280 × 720. Those frames were *enlarged* from the same source, so pixels per object mattered even with no new information.
- [Small-detail studies](https://arxiv.org/abs/2502.17422) show accuracy falls as the subject shrinks and that cropping can recover it. A crop also discards context, which matters when a fault lies off-screen.
- [VLM-RobustBench](https://arxiv.org/abs/2603.06148) found average losses below one point from its strongest JPEG setting on MMBench for the Qwen3-VL and InternVL3.5 families. Some resampling distortions cost up to 34. This does not certify JPEG for thin pipes or small icons. [Anthropic warns](https://platform.claude.com/docs/en/build-with-claude/vision) about lossy artifacts too.

### Pruning and wall time

- [AQuaUI](https://arxiv.org/abs/2605.19260) cut GUI image tokens by up to 29.5% with up to 13.2% speedup on a 32B model, keeping 99% of performance. Small models saw little gain, and on an older model the selection step made things slower.
- [STP-GUI](https://arxiv.org/abs/2610.20390) kept 21% of tokens and cut latency 31%, but retained only 77.7% of full performance.
- [PéPITE](https://arxiv.org/abs/2612.01720) found five of seven grounding models tolerated losing half their image tokens. Downscaling was a strong rival.

In AQuaUI and STP-GUI, time fell by a smaller share than tokens. PéPITE reports serving throughput instead. Hosted latency also includes upload, queueing, reasoning and output. [OpenAI's latency guide](https://developers.openai.com/api/docs/guides/latency-optimization) recommends fewer sequential requests as well as fewer input tokens.

### Reading a scene is not the same as playing well

[BALROG](https://arxiv.org/abs/2411.13543) reports that several models did worse when given images. [State Design Matters](https://arxiv.org/abs/2602.15858) found adding images was often unhelpful compared with text. In [MazeBench](https://arxiv.org/abs/2603.26839), models commonly transcribed the picture into a text grid, then searched it at a cost of thousands of tokens per maze. In GridProbe the two proprietary models were limited mainly by planning on Sokoban, so better perception there would not have fixed the main failure.

**This creates an awkward baseline.** If a simplified image is drawn from a structured snapshot, that snapshot could be sent as text. The image must beat a compact text grid holding the same facts, or the study must say it is deliberately testing visual play.

## Count the episode, not the picture

Cost per success = all spending on every attempt, including failures ÷ successful attempts. For each attempt include:

- **Money.** Uncached input, cache writes, cache reads, output including reasoning, tool fees and rendering compute. Resent history images count again on each call at the applicable rate. Never charge reasoning twice if it is already inside output.
- **Time.** Capture, export, redraw, encoding, upload, wait for first token, generation, tool work and retries. Report the median and slow tail. A paused game hides this delay from simulated time but not from the operator.
- **One-off work.** Building and checking the renderer. List it separately.

**Why small savings vanish, derived.** At [listed Claude Opus 5.6 prices](https://platform.claude.com/docs/en/about-claude/pricing) of $4 input, $20 output and $0.20 cache read per million tokens, going from 1,566 to 405 image tokens saves about $0.0046. Roughly 232 extra output tokens erase it. If the image would have been a cache read, about 12 do. If a small first view sometimes needs the full-size view as well, image tokens break even when that happens in 74% of cases, *before* counting the extra call's history and output. Changing the picture also breaks an exact cache match.

Published accounting shows the same trap. [Image Prompt Packaging](https://arxiv.org/abs/2604.02492) cut costs in many settings by moving text into images, yet Claude 3.5 cost *more* on several tasks. The authors point to longer responses in one of them.

## What long-horizon benchmarks already cover

| Project | Relevant finding or feature | Consequence for ONI Bench |
| --- | --- | --- |
| [Factorio Learning Environment](https://proceedings.nips.cc/paper_files/paper/2025/hash/75f3a62e55187bc3e5e5961fa2a46bcf-Abstract-Datasets_and_Benchmarks_Track.html) | Resource planning and technology growth. Agents checked individual machines but missed faulty overall topology | Diagnosis of connected systems is a known weakness, not a new topic |
| [FactorioBench](https://olamlabs.ai/research/factorio-bench) | Broken factories, root-cause repair, cold starts, unseen disruptions, paused thinking | The nearest precedent for recovery. Cite it prominently |
| [GameStation](https://arxiv.org/abs/2612.05164) | 130 tasks in nine games from screenshots and physical inputs. Harness changes moved both progress and output tokens | Hold the harness fixed. Its cost metric covers output tokens per action, not total cost |
| [ASIWorld](https://arxiv.org/abs/2610.14807) | Most agents eventually recovered from explicit errors, sometimes after many retries, but struggled when nothing prompted them | Score silent faults separately, plus recovery cost |
| [CivBench](https://arxiv.org/abs/2609.02459) | Agents under-checked available state and often missed their own near-term commitments. Outcomes were too noisy to rank models | Log what was inspected and whether plans were executed |
| [FM-Bench](https://arxiv.org/abs/2608.18423) | Total token use did not predict score over 20 simulated years | Efficiency needs matched success, not low spending alone |
| [Vending-Bench](https://arxiv.org/abs/2502.15840) | Large run-to-run variation, with derailments that rarely recovered | Repeat runs and publish failures |
| [RLE](https://github.com/AppSprout-dev/RLE) | A RimWorld colony benchmark comparing harnesses and models. Its current board has one run per row and says so | Colony simulation itself is not a novelty claim |

**What could be defensible.** Searches in English and one mixed Chinese query found ONI agent bridges such as [OniMcp](https://github.com/LIghtJUNction/OniMods) and [ClaudeInTheColony](https://github.com/replica882/ClaudeInTheColony), but no published ONI study of rendering, perception and episode cost. A careful claim would be:

> We compare paired renderings of the same verified ONI state and trace their effect from cell-level perception to the cost of diagnosing and repairing coupled life-support faults.

Its value would come from the full chain, held-out interventions and honest accounting. Do not claim the first colony benchmark, first flat-versus-textured test, first text-versus-image comparison or first game-repair benchmark. This search cannot prove priority.

## Experiments that could prove us wrong

Set margins, exclusions, stop rules and primary outcomes before collecting replies. Randomize order and use fresh sessions. The **scene** is the unit of evidence. Average repeated sessions and questions within it, then compare pairs across scenes. Many cells in one screenshot do not add independent scenes. Use pilot variation to choose the sample size. Report a paired interval by resampling whole scenes with both treatments kept together. Track invalid replies for each condition even when the scorer rejects a pair.

### 1. Same pixels, different drawing

Run the existing [perception contract](../perception/CONTRACT.md) unchanged. Both images share a pause, crop, scale and question list.

- **Prediction.** Billed image tokens match under size-based rules. Correct answers may rise, fall or stay equal.
- **Falsifies the accounting claim.** Matched requests repeatedly differ in image or total input tokens after settings, prompts and caching are checked.
- **Falsifies a perception benefit.** The interval across fresh scenes rules out the minimum useful gain. A wide interval is inconclusive.
- **Guard.** The scorer sees only targets readable in *both* views. Report native-only, simplified-only and neither beside it, as the [study design](design.md#separate-perception-from-planning) requires. A gain on the shared subset cannot establish that information was preserved.

### 2. Can the simpler drawing survive being smaller?

Cross native and simplified with 32 and 16 pixels per tile. Freeze one method for making the smaller images. An independent smaller capture and a downsampled image are different treatments.

- **Needed for a token-saving claim.** Simplified at 16 px is no worse than native at 32 px by the preset margin **and** better than native at 16 px. If native at 16 px does equally well, resizing earned the saving.
- **Falsifies it.** Simplified at 16 px misses the margin or fails to beat native at 16 px.
- **Tooling gap.** The current packer and scorer handle same-size pairs. They can compare the styles separately at each size. Cross-size analysis needs a separate comparison across those pairs. Do not relax the contract to force it through.

### 3. Rule out easier explanations

- Compare with a compact text grid containing the same visible facts. If text matches accuracy at lower total cost, prefer it unless vision is the research target.
- Test a coordinate ruler on both styles as its own factor. Never add it only to the simplified view.
- Ask the questions with no image to measure guessing. Keep fog, overlap and occlusion cases in a separate information-loss audit.
- Check that the redraw reveals nothing hidden in the native view, such as an occluded pipe.
- Keep PNG lossless here. Test JPEG later at fixed dimensions against bytes, upload time and accuracy.

### 4. Does it matter during play?

Only proceed if an earlier test justifies it. Use matched saves with an intermittent power fault or a supply bottleneck, as in the [study design](design.md#what-evidence-counts). Give both styles the same tools, memory, history rule, zoom access and budget. Score held-out predictions and verified repair separately.

- **Primary result.** Report success and total tokens per success, then wall time and cost per success. With zero successes, report the total consumed and leave the ratios undefined. Then report calls, zooms, output tokens, retries, wall time, resources used and simulated time to stable recovery.
- **Falsifies practical efficiency.** Success falls beyond the margin, or cost per success does not fall, even if image tokens do.
- **Useful null.** Perception improves but diagnosis does not. That suggests planning, memory or experimentation is the bottleneck.

Separate failures involving unreadable state, wrong cell, wrong identity, missed inspection, wrong cause, invalid order or failed physical outcome. A confident wrong answer and an `unknown` have different consequences, so keep them separate.

## Before spending anything

1. Check token arithmetic offline from image dimensions.
2. With approval to upload suitable images, use the [Anthropic](https://platform.claude.com/docs/en/build-with-claude/token-counting) and [OpenAI](https://developers.openai.com/api/docs/guides/token-counting) counting endpoints. Anthropic says counting is free but an estimate. Confirm OpenAI's terms first. Neither measures accuracy, output or latency.
3. Time capture, redraw and encoding locally. No such timing exists yet.
4. Run experiment 1 before building anything for experiments 2 or 4.

**Still unknown.** How often ONI targets stay readable at 16 px per tile, whether simplification changes reasoning length, how each provider's latency responds to these sizes, and whether any perception gain survives into play.
