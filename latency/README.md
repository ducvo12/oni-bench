# ONI Bench · Standalone latency pilot

24 Dec 2026 · macOS · Codex CLI 0.177.3 · GPT-6.2 Sol Low requested · ChatGPT Plus. Four fresh ephemeral processes, one turn each. No ONI or T3 tools in the trial. Synthetic oxygen readings only. Each local request deliberately waits 100 ms to make overlap measurable.

| Trial in execution order | Process seconds | First request at | First start to last handler end | Peak overlapping | Uncached input | Cached input | Output |
|---|---:|---:|---:|---:|---:|---:|---:|
| Single sample | 5.711 | 4.044 | 0.111 | 1 | 5694 | 28294 | 67 |
| Ten samples in one request | 7.356 | 5.489 | 0.110 | 1 | 5790 | 45358 | 82 |
| Ten independent calls | 9.226 | 5.671 | 0.113 | 10 | 6037 | 45363 | 89 |
| Ten ticket-dependent calls | 11.350 | 5.320 | 4.186 | 1 | 2577 | 65849 | 190 |

All sums and request shapes validated. Requests 2–10 in the dependent case completed within 1.00 s combined after a 3.08 s gap following the first reply. A predictable loop can use returned values locally. There is no evidence for ten separate model decisions here. The control sent ten requests directly to a running server in 0.1115 s total including the delays.

The timer includes client startup, model work, transport and shutdown. Account probes run outside it. Server times use the same monotonic clock. No provider-side latency breakdown. One sample each, varying cache hits and fixed order preclude a reliable speed ranking. The batch and single tool schemas differ. No ONI actions, images or meaningful planning tested. Next compare repeated fresh and warm turns where the answer changes the plan.

Five-hour usage moved from 23% to 26% used, weekly from 32% to 33% during the four trials. Meters also moved between trials. Concurrent account use, rounding and update lag prevent attribution. No quota extrapolation. See [telemetry notes](../research/subscription-telemetry.md).

## Local checks from repository root

    python3 -m unittest discover -s latency
    python3 latency/control.py
    python3 latency/report.py runs/latency/*.json

The report expects local trial logs, excluded from version control. The control and tests run offline. The optional meter queries account status only. Each pilot invocation uses subscription inference. Choose one of single, batch, independent, chain. Save each result separately.

    python3 latency/meter.py
    mkdir -p runs/latency
    python3 latency/pilot.py batch > runs/latency/repeat-batch.json

Use a dedicated quiet window for calibration. Check automatic reload and any shared usage first. The pilot filters inherited credentials, ignores user config during exec, and requires Plus with room in both windows. After the pilot we replaced the forced login flag with read-only checks and added a zero-credit and ordinary-usage preflight. These safeguards cannot guarantee a hard spending cap. No paid API fallback is configured.

## Persistent session · 24 December 2026

Standalone Codex 0.177.3 app-server, GPT-6.2 Sol Low, Plus. One ephemeral thread made 20 decisions, then counted objects in the user's native scene 6. Two extra processes each performed one fresh control. User config MCP entries disabled for these processes. No API keys, T3 tools or live game. The inference provider receives the screenshot during the visual turn.

Every decision requested a pair of unique, newly randomized oxygen readings, with 100 ms delay per call. All 22 selected the lower tile correctly using one MCP call each. The first session's 20 decisions took 67.853 s of turn time. Fresh median 4.492 s (3 processes), warm median 3.208 s (19 turns from one thread), warm mean 3.335 s. Warm median handler duration 0.107 s. Warm range 2.668–4.741 s. Timers start before turn/start and stop on turn/completed. Setup including authentication and preflight was 1.19–1.69 s separately. Between-turn meter reads excluded. Small, sequential and repetitive sample, with shared provider caches even on fresh processes.

20 decisions accounted for 729,692 input tokens including 721,483 cached and 1,205 output tokens. Warm turns alone used 693,063 cached out of 696,040 input (99.57%). Per-turn input grew from 33,652 to 39,374. These are differences in cumulative token totals and may include multiple model requests. The screenshot turn counted three oval beds and two sculptures correctly in 2.403 s with 1,281 uncached input, 19,737 cached input and 7 output. No tool call. One hand-checked question gives no general accuracy estimate.

Displayed five-hour/weekly usage moved from 34/34% used to 36/35% immediately after the screenshot, 37/35% on recheck and 38/35% after controls. Shared usage, possible concurrent activity, reporting delay and rounding prevent calibration. No account isolation verified. No reset observed.

To repeat with the same scene, use a new path per invocation. This consumes subscription usage. The script expects Python 3.11+ on macOS and the specific scene 6 answer. It stops before further turns if the allowance guards fail. To reproduce the extra controls call session(out,1,baseline) twice with a shared empty baseline dictionary and a separate output file.

    python3 latency/warm.py runs/latency/repeat.jsonl ~/Atelier/outputs/Oni-Bench/6/A_Native.png
