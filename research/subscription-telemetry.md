# Codex subscription telemetry for ONI Bench

**Use app-server for metered runs. Report tokens per run and calibrate subscription percentage only over a long, serial block.** Tokens can be attributed to a thread. The percentage is an account-wide whole number, so it cannot price one run, round or tool call.

Checked 24 December 2026 against `codex-cli 0.177.3` on this Mac: CLI help, generated protocol types, public docs and the public source at tag `rust-v0.177.3`. No inference ran and no account was read, so live behaviour and this account's plan, windows and credit state are unverified. Labels: **[D]** official docs, **[S]** local schema or CLI, **[C]** tagged source, **[I]** inference.

## What each surface gives

| Need | Source | Limit |
|---|---|---|
| Tokens per thread | `thread/tokenUsage/updated` → `total`, `last` [S] | `total` is cumulative. `last` can repeat |
| Tokens per model response | `rawResponse/completed` → `responseId`, `usage` [S] | Marked internal-only. Needs `experimentalRawEvents` at `thread/start` |
| Allowance | `account/rateLimits/read` → `usedPercent`, `windowDurationMins`, `resetsAt` [D] | Account-wide, integer |
| Simple run total | `codex exec --json` → `turn.completed.usage` [D] | No percentages. No usage on `turn.failed`, and no final event on interruption [C] |
| Account activity | `account/usage/read` [D] | Lifetime and daily totals, too coarse for runs. Optional `threadId` returns *estimated* credits when available [S] |

## Token accounting

- **Do not add the subset fields.** Cached and cache-write tokens are inside `inputTokens`. Reasoning is inside `outputTokens`. The source fixture has input 100 (cached 40, write 60), output 10 (reasoning 5), total 110 [C].
- **Run tokens = last `total` − `total` before the run.** Use a fresh thread so the baseline is zero. Resumed and forked threads restore earlier totals [C].
- **Never sum `last` over notifications.** Updates also fire when only rate limits change, repeating the old value [C]. `codex exec` usage also comes from the thread total, so summing it across `exec resume` calls double counts [C].
- **Treat a falling `total` as invalid.** On context overflow the client replaces it with the context-window size and zeroes the components [C]. Sum the per-response records instead.
- **Count child threads separately.** `exec --json` reports only the primary thread's usage [C]. Disable subagents, or collect every thread ID. `multi_agent` is currently enabled on this Mac.
- **Keep missing usage as null.** A dropped or interrupted response may have consumed allowance without reporting tokens [I].
- Mapping to `perception/studio/runner.py`: `input_tokens`=`inputTokens` (already inclusive, as `trials.py` expects), `cache_read_input_tokens`=`cachedInputTokens`, `cache_creation_input_tokens`=`cacheWriteInputTokens`, `reasoning_tokens`=`reasoningOutputTokens`.

## Rounds and tool calls

One turn can contain many model responses, and one response can request several tools.

- **Rounds:** count distinct `(threadId, responseId)` from `rawResponse/completed`. An incomplete response adds to the thread total without producing this event [C], so reconcile the sum against the `total` delta and report any gap.
- **Fallback:** count strict increases in `total.totalTokens`. Call this "usage-reporting updates", since a missed update merges rounds.
- **Tools:** count distinct item IDs from `item/completed` by type. Count ONI actions from the benchmark's own trace, because one tool call may carry a batch.
- **Not identifiable:** the token cost of an individual tool call. Its output enters the next round's input alongside history, and parallel results arrive together. Report tokens per round and tools per round. To estimate a tool's marginal cost, run paired trials with and without it.

The raw stream also carries full response items. Add `rawResponseItem/completed` to `optOutNotificationMethods` if they are not needed. Since the event is internal, pin the CLI version and fail clearly if it disappears.

## Calibrating percentage

**Rounding.** The app-server rounds `usedPercent` to an integer. The read endpoint's upstream value is already an integer, with an unknown rounding rule [C]. Use only `account/rateLimits/read` for endpoints, since pushed updates take a different path and are sparse. With one consistent rounding rule, a displayed change of `D` points means a true change strictly between `D−1` and `D+1` [I]:

- one point: anywhere from just above 0 to just below 2
- 10 points: about ±10%
- 20 points: about ±5%

A displayed change of zero means "under one point", not free.

**Procedure**

1. Fix the model, reasoning effort, speed, CLI version, prompt and image settings. Record any `model/rerouted` event and exclude that block.
2. Pause all other use of the account. ChatGPT and Codex [share one allowance](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits) on Pro, Business and Plus with shared usage [D]. **T3 Leads, delegates and the thread supervising the pilot count too if they use this account.**
3. Read limits, wait for an idle period, then read again. Any movement means contamination or reporting lag. A flat reading cannot rule out use below one point.
4. Run whole trials serially until the chosen window moves at least 10 points, subject to the stop rules. Read after every turn, then again after a settling delay.
5. Select the window by `limitId` and `windowDurationMins`. Do not assume `primary` means five hours. Never add percentages from different windows, because the same work counts in each.
6. Report `tokens / D` with the range `tokens/(D+1)` to `tokens/(D−1)`, plus the input, cached and output mix. For `n` similar trials, points per trial is `D/n ± 1/n`.

**Resets.** Discard a block if `resetsAt` changes, `usedPercent` falls, the plan or `limitId` changes, or a banked reset is used. Do not add usage across the boundary. Schedule each block to finish well before the reset.

**Weights.** Raw tokens are a poor common unit when cache mix varies. As a secondary measure, compute credit-equivalents from the [published rates](https://learn.chatgpt.com/docs/pricing). GPT‑6.2 Sol, for example, lists 50 input, 2.5 cached and 250 output credits per million. I found no statement that included allowance drains in those proportions, so label the figure an estimate. One block supports one scalar for its own workload, not separate input, cache and output weights.

## Concurrency

Parallel runs keep valid per-thread tokens but share the percentage. Calibrate serially, then use tokens for parallel comparisons. A parallel block can yield one pooled ratio if every thread is metered and nothing else runs. It cannot attribute points to individual runs. Cache hits may also differ from serial runs [I].

## Avoiding paid overage

**No local setting found here is a hard spending cap.** After an included limit, Codex can automatically use credits already held. Turning off automatic reload stops purchases only, and a balance can go negative under concurrent use ([credits guide](https://help.openai.com/en/articles/12642688)) [D]. An active turn may also [continue past the limit](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) [D].

Before the pilot, the user should confirm in Settings > Usage that the credit balance is zero, automatic reload is off, and banked resets are not permitted. If credits are held, rely on a conservative stop threshold and treat overage as possible.

Fail closed before each turn unless all of these hold:

- `account/read` reports type `chatgpt`. Remove `CODEX_API_KEY` and `OPENAI_API_KEY` from the child environment, since API keys bill separately.
- `ordinaryUsageAllowed` is `true`. Null means unknown.
- Every returned window is below the stop line. I suggest 80%, or lower if one trial could use the remainder.
- `credits` is present with `hasCredits: false` and `unlimited: false`. If it is null, require the user's manual confirmation.
- `rateLimitReachedType` is null and `spendControlReached` is not `true`.

During a turn, cap rounds, tokens and wall time, poll limits, and call `turn/interrupt` when a cap trips. Interruption limits further work but does not refund usage. Leave headroom for concurrent runs because each can pass the check before the others register.

Never call `account/rateLimitResetCredit/consume` or `account/sendAddCreditsNudgeEmail`. Do not add `forced_login_method` as a casual guard: a mismatch [logs the user out](https://learn.chatgpt.com/docs/auth) [D].

## Minimum record per run

CLI version, model, effort and speed. Thread, turn and response IDs. Starting and final `total`, per-response usage, tool item counts and ONI action counts. Timestamped limit snapshots before and after, with `limitId`, window, reset and credit state. Terminal status, concurrency level and known other account use. Omit email, account ID and auth data.

## Sources

[App-server docs](https://learn.chatgpt.com/docs/app-server) · [Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) · Source at the matching tag: [token totals and overflow](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/protocol/src/protocol.rs#L2676-L2715), [usage recording](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/core/src/session/mod.rs#L6143-L6447), [raw-event gate](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/app-server/src/request_processors/thread_lifecycle.rs#L570-L587), [percentage rounding](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/app-server-protocol/src/protocol/v2/account.rs#L934-L944), [exec usage](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/exec/src/event_processor_with_jsonl_output.rs#L125-L136), [token subset fixture](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/codex-api/src/sse/responses.rs#L911-L938)

Regenerate the schema with `codex app-server generate-ts --experimental --out <dir>` after any CLI update.
