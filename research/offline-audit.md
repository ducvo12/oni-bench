# Offline benchmark and perception pilot audit

December 23, 2026 · Independent, read-only. Synthetic inputs only. No recorded run was opened, no participant or model was tested.

**Verdict.** No hidden-state leak was found in the simulator or snapshot validator, and the scoring arithmetic is correct. Fix items 1 and 2 before the next construction attempt, and items 3 and 4 before collecting perception replies. Items 5 to 8 limit what a result can claim.

| # | Severity | Type | Finding |
| --- | --- | --- | --- |
| 1 | High | Reproduced bug | Overlapping `play` calls return free answers and can corrupt the session |
| 2 | High | Reproduced bug in the player sheet | The example path is an existing run, so `show` or `history` can reveal its play |
| 3 | Medium | Reproduced gap | A reply filed under the wrong packet silently reverses the result |
| 4 | Medium | Design limitation, reproduced | A malformed reply blocks scoring of both arms |
| 5 | Medium | Design limitation, reproduced | The questions never test detection, and guessing can score 100% |
| 6 | Medium | Design limitation, reproduced | Variant B is announced to the player and does not isolate adaptation |
| 7 | Medium | Reproduced gap | Policy traces omit their limits, and the CLI omits their objective |
| 8 | Medium | Design limitation, partly documented | Target selection, stimulus identity and code version are not recorded |
| 9 | Low | Documented limitation, reproduced | `pack` accepts different color metadata on the two views |

"Gap" means the code accepts something that makes a result misleading, without breaking a written promise.

## Findings

### 1. Overlapping calls lose steps or corrupt the session

**Evidence.** `play` in `oni_bench/challenge.py` reads the trace (line 62), applies the call (80), then truncates and rewrites the file (87–88). There is no lock or change check.

Eight simultaneous `inspect` commands were launched in each of five trials:

| Trial | Successful replies | Calls charged | File afterwards |
| --- | --- | --- | --- |
| 1 | 8 | 6 | Verifies |
| 2 | 8 | 5 | Verifies |
| 3 | 7 | 6 | Verifies |
| 4 | 2 | Unreadable | Invalid JSON, permanently |
| 5 | 8 | 6 | Verifies |

Counts vary by run. Reproduction A below is deterministic.

**Impact.** The player keeps information that the 32-call budget, history and replay never show. `CONTRACT.md` line 7 asks the operator for one writer, but `PLAY.md` never tells the player to avoid parallel calls. Agents that issue parallel tool calls can trigger this innocently.

**Fix.** Hold an exclusive lock across read, call and write, and replace the file atomically. Also add "send one command at a time" to `PLAY.md`.

**Regression check.** Start two overlapping calls. Require either two recorded steps or one explicit refusal with one recorded step. Separately, fail a write midway and require the previous trace to survive.

### 2. The player sheet points at an existing run

**Evidence.** `PLAY.md` lines 8–12 use `runs/attempt-02.json`, and that file exists in this workspace. Line 5 tells a player to begin with `show` if the session was already started. `CONTRACT.md` lines 10–12 and 17 use the same path. The file was not opened, so its contents are unknown.

With a synthetic closed run at the example path, `start` was refused, `show` printed the final layout and objective, and `history` returned every winning call.

**Impact.** Following the sheet literally can expose an earlier solution. If the earlier run is still open, the new player's calls are appended to it.

**Fix.** Use an obvious placeholder such as `runs/YOUR-RUN.json`, and have the operator supply the actual path.

**Regression check.** Assert that no literal run path appears in `PLAY.md`. A check that the path does not exist would pass on a clean checkout and miss the problem.

### 3. Misfiled replies reverse the comparison

**Evidence.** `pack` in `perception/pilot.mjs` writes the packet ID only to the folder name and private template. Neither `questions.txt` nor the reply contains it. `readSubmission` (lines 106–119) can therefore check only the template's own header.

One synthetic pair scored `deltaCorrect: 2`. Swapping the two pasted replies, including their session codes, scored `-2` with no warning.

**Impact.** A single operator slip changes the direction of the result and cannot be detected later.

**Fix.** Show the random packet ID to the participant and require it in the reply. It does not reveal the condition. The questions would then be identical apart from that line, so the current byte-identity test needs a matching update. Alternatively, record the session-to-packet assignment before collection and check it when scoring.

**Regression check.** Swap two otherwise valid replies and require scoring to fail.

### 4. Format failures disappear from the data

**Evidence.** `readSubmission` and `checkSubmissions` (`perception/score.mjs` lines 43–59) throw on a missing answer, an unlisted token or a blank line between answers. All three were reproduced. Each voided both participants' replies.

This strictness is documented and safely avoids guessing. The bias comes from what happens next. If an operator only tallies scored pairs, format failures disappear and a condition that produces more of them can look better than it is. Hand-cleaning replies would introduce operator judgment.

**Fix.** Keep the strict parser. Before collecting data, set a rule for invalid replies, such as counting each unusable item as `invalid` over the full question total. Report assigned, scored and invalid sessions by condition. Ignoring blank lines is safe.

**Regression check.** Omit one answer on one side. Require the denominator to stay unchanged, that item to be `invalid`, and the other replies to remain scored.

### 5. The questions do not measure detection

**Evidence.** `fact` and `questionsFor` in `perception/pilot.mjs` (lines 13–56) accept only positive targets. The ladder prompt reads "Is the ladder built or planned?", which tells the participant a ladder is there. Asking for an `absent` ladder is rejected.

The key also stores no question kind or chance rate. In a synthetic scene where all three answers were water, always replying `water` scored 3/3 on both sides without using the image.

**Impact.** The pilot measures how well participants classify a target they already know is present. It cannot support the broader wording in `perception/CONTRACT.md` line 3, "identify the liquid or ladder". A rendering that makes players see nonexistent ladders would not be penalized. Guessing succeeds half the time on ladders and a third of the time on liquids.

**Fix.** Narrow the claim now. Balance answers within each kind, and report results by kind beside the best constant-answer score. Add absence questions only with independent human confirmation, because the export cannot prove absence.

**Regression check.** Score a constant responder on a balanced key and require it to match the reported constant-answer baseline.

### 6. Variant B announces itself

**Evidence.** `PLAY.md` line 5 tells the player about variants A and B, and the `start` command names the assigned one. The CLI help calls the option "starting layout". The player therefore knows that the layout is an experimental variable before looking at it.

One fixed layout, with cots at x = 14–16, succeeded at 60 seconds on both A and B. The [answer key](bunkhouse-key.md) already warns that a lone B success does not show adaptation.

**Impact.** B can catch a player that repeats A's known solution. It cannot separate noticing the rock from choosing a layout that never touches it. With 60 seconds of work needed, successful completion times also have little room to differ.

**Fix.** Have the operator start every session, and remove variant names from the player sheet. Treat B as an interface check. For an adaptation claim, first establish the player's plan and then block a cell that plan uses.

**Regression check.** Require identical player instructions across variants. Run fixed layouts at every legal position on both variants and record which ones succeed without adaptation.

**Integration check.** I enumerated 56 fixed plans using the five calls in `tests/test_variant.py`. I varied the left cot from x = 10 through 17 and the outhouse from x = 10 through 19, excluding the three cot cells. Six plans won on A and two on B. Both B winners also won on A. Their (left cot, outhouse) positions were (14, 17) and (15, 14). This only covers the tested pattern.

### 7. Policy traces lose their limits and objective

**Evidence.**

- `run` in `oni_bench/harness.py` (lines 53–60) saves neither `max_calls` nor `max_seconds`. A 100-call trace replayed as "Replay verified" with nothing marking it as a nonstandard budget.
- The CLI prints an objective only when the trace has `notes` (`oni_bench/__main__.py` line 77). A policy that won B at 60 seconds showed no objective, although `CONTRACT.md` line 21 promises one at final replay.
- `run` ends the episode on an oversized advance (lines 40–42). It recorded `max_seconds` at time 0 with no calls. The same request through `play` cost one call and the session continued. The contract documents this difference, but the trace does not record the rejected request.

**Impact.** Policy and interactive results are not directly comparable, and different budgets can be mixed unknowingly.

**Fix.** Save both limits and verify them on replay. Print the objective for any closed challenge trace. Give the oversized-request stop its own reason and record the request.

**Regression check.** Reject a trace whose calls or time exceed its saved limits. Require the CLI to print success at 60 seconds for the winning policy trace.

### 8. Important provenance is missing

- **Target selection.** `pack` accepts only targets marked readable in both views. It stores no candidate pool or exclusions. This hides any case where one rendering loses information, often the difference of most interest. The contract now asks for separate counts, but the score output cannot show whether they were kept.
- **Stimulus identity.** `key.json` holds no image, question or snapshot hashes. After packaging, both arms were given the same image and one question file was rewritten. The pair still scored normally. The contract documents this limit.
- **Code version.** Traces store a schema name only, and this repository has no commits. Replay detects changes that alter a recorded reply or view. It cannot identify a changed goal, player sheet or evaluator.

**Fix.** Save hashes of the packet files, snapshot and review in the private key, and check the packet hashes when scoring. Include candidate and exclusion counts beside the score. Commit the code before collecting data, and record the revision and player-sheet hash with each run.

**Regression check.** Change one byte in either packet file and require scoring to fail. Require every candidate to be counted exactly once as readable in both, one or neither view, or as an alignment failure.

### 9. Color metadata differences are accepted

`preparePair` in `perception/images.mjs` accepted a native image tagged with a different gamma from its partner, then discarded the tag. The stored colors stay the same, but their intended appearance may not. The contract tells the operator to match color spaces, so this is a safeguard rather than a broken promise.

**Fix and check.** Reject a pair when color-related chunks (`iCCP`, `cICP`, `sRGB`, `gAMA`, `cHRM`) differ. Test one tagged and one untagged image.

**Integration check.** The new [alignment command](../perception/ALIGNMENT.md) rejects differing color chunks before cropping. This finding still applies to pre-cropped inputs sent directly to `pack`.

## What held up

- **Simulator visibility.** In 3,000 random episodes, two colonies differed in one unseen or fogged cell. Across 50,052 compared calls, replies and views never differed before that cell became visible. The same test caught a deliberately planted leak 764 times.
- **Evidence grading.** Across 2,684 recorded orders in those episodes, no `completed` or `pending` result contradicted the simulator. `cancelled` and `unknown` results were not checked this way.
- **Snapshot fog.** The validator rejected hidden readings, all seven entity kinds in fog, a plant crossing into fog and a wire leading into fog. This does not test the Windows exporter.
- **Participant packets.** Image metadata and trailing data were removed. The questions contained no condition or answer. The rendering style can still reveal the condition.
- **Scoring arithmetic.** Totals, paired outcomes and direction were correct when replies were filed correctly.
- **Existing checks.** All 39 Python and 61 Node tests passed in an isolated copy, with Python 3.14.5 and Node 26.3.0. The documented minimum versions were not tested.

The random-episode script was temporary and is not included. Adding a version of it to the test suite would preserve the visibility check.

Player access to source, answer keys and saved traces remains an operator responsibility, as the contract states. This audit did not test isolation.

## Reproduce locally

Run from the repository root. Both scripts write only to temporary folders.

**A. Lost call and exposed run** (findings 1, 2 and 7)

```sh
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import json, tempfile
from pathlib import Path
import oni_bench.challenge as c
from oni_bench.environment import fixture
from oni_bench.harness import run

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "race.json"
    c.play(path, "start")
    verify = c.verify_session
    def interleave(trace):
        state = verify(trace)       # The first call has read the file.
        c.verify_session = verify
        assert '"ok": true' in c.play(path, '{"tool":"inspect","x":2,"y":2}')
        return state
    c.verify_session = interleave
    assert '"ok": true' in c.play(path, '{"tool":"inspect","x":1,"y":2}')
    trace = json.loads(path.read_text())
    verify(trace)
    print("two replies, calls charged:", trace["usage"]["calls"])

    path = Path(folder) / "reused.json"
    c.play(path, "start", variant="B")
    build = lambda kind, x, y=4: dict(op="build", building=kind, x=x, y=y)
    for call in [
        dict(tool="pan", dx=10, dy=0),
        dict(tool="batch", revision=1, orders=[dict(op="dig", x=15, y=5),
             *(build("cot", x) for x in (14, 15, 16)), build("outhouse", 17)]),
        dict(tool="advance", seconds=10),
        dict(tool="batch", revision=3, orders=[build("ladder", 15, 5)]),
        dict(tool="advance", seconds=50),
    ]:
        c.play(path, json.dumps(call))
    c.play(path, "finish")
    print("next player sees:", c.play(path, "show").splitlines()[-1])
    print("winning calls in history:", len(json.loads(c.play(path, "history"))["calls"]))

trace = run(fixture("east-bunkhouse"), lambda view, memory: dict(tool="report"), max_calls=100)
print("policy calls:", trace["usage"]["calls"], "saved fields:", sorted(trace))
PY
```

Expected: one call charged, success at 60 with five calls in the history, then 100 policy calls with no saved limit.

**B. Reversed, altered, guessed and discarded comparisons** (findings 3, 4, 5 and 8)

```sh
node --input-type=module - <<'JS'
import {copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
const load = file => import(pathToFileURL(resolve("perception", file)));
const {main} = await load("pilot.mjs");
const {syntheticPair, readImage, encode} = await load("images.mjs");
const dir = mkdtempSync(join(tmpdir(), "oni-audit-"));
try {
  const setup = (name, answers) => {
    const input = join(dir, name), run = join(dir, name + "-run"), pair = syntheticPair();
    const ids = {water: "Water", polluted_water: "DirtyWater", magma: "Magma"};
    const indices = answers.map(a => pair.snapshot.cells.findIndex(c => c.element === ids[a]));
    pair.snapshot.cells = indices.map((i, x) => ({...pair.snapshot.cells[i], x}));
    mkdirSync(input);
    writeFileSync(join(input, "snapshot.json"), JSON.stringify(pair.snapshot));
    for (const view of ["native", "simplified"]) {
      const {rgb, width, height} = readImage(pair[view]);
      const tile = pair.alignment.tilePx * 3;
      const out = Buffer.alloc(rgb.length);
      for (let row = 0; row < rgb.length; row += width * 3) {
        indices.forEach((i, x) => rgb.copy(out, row + x * tile, row + i * tile, row + (i+1) * tile));
      }
      writeFileSync(join(input, view + ".png"), encode(out, width, height));
    }
    writeFileSync(join(input, "review.json"), JSON.stringify({alignment: pair.alignment, cleanViews: true,
      questions: answers.map((expected, x) => ({x, y: 0, kind: "liquid", expected, checkedBoth: true}))}));
    main(["pack", input, run]);
    const {packets} = JSON.parse(readFileSync(join(run, "private", "key.json"))).key;
    const id = view => packets.find(p => p.condition === view).id;
    return {run, id, score: (native, simplified, codes = ["s1", "s2"]) => {
      [["native", native], ["simplified", simplified]].forEach(([view, reply], i) =>
        writeFileSync(join(run, "private", id(view) + ".txt"),
          [`packet ${id(view)}`, "participant " + codes[i], ...reply.map((a, n) => `q${n + 1} ${a}`)].join("\n")));
      try { return JSON.parse(main(["score", run])).deltaCorrect; } catch (error) { return error.message; }
    }};
  };
  const truth = ["water", "polluted_water", "magma"], poor = ["water", "unknown", "unknown"];
  const a = setup("mixed", truth);
  console.log("filed correctly:", a.score(poor, truth), "swapped:", a.score(truth, poor, ["s2", "s1"]));
  console.log("one answer missing:", a.score(truth.slice(0, 2), truth));
  const view = name => join(a.run, "packets", a.id(name), "view.png");
  copyFileSync(view("native"), view("simplified"));
  console.log("same image in both arms still scores:", a.score(truth, truth));
  const same = Array(3).fill("water"), b = setup("constant", same);
  b.score(same, same);
  console.log("constant answer:", JSON.parse(main(["score", b.run])).native);
} finally { rmSync(dir, {recursive: true, force: true}); }
JS
```

Expected: `2` then `-2`, a rejected pair, a normal score of `0` after the image change, then 3 of 3 correct for the constant answer.

## Scope

Reviewed `oni_bench/`, `CONTRACT.md`, `PLAY.md`, `renderer/snapshot.js`, `perception/CONTRACT.md` and `perception/{pilot,score,images}.mjs`. The alignment helper, viewer and Windows exporter were excluded.

`perception/images.mjs` and `perception/CONTRACT.md` changed during the audit. The perception reproductions gave the same results before and after. Line numbers refer to the versions below, by SHA-1 prefix.

| File | SHA-1 |
| --- | --- |
| `oni_bench/challenge.py` | `aae95ed7` |
| `oni_bench/harness.py` | `9b0e70ad` |
| `oni_bench/__main__.py` | `3f868581` |
| `oni_bench/environment.py` | `d0998749` |
| `oni_bench/evaluation.py` | `6dcde686` |
| `PLAY.md` | `8972b833` |
| `CONTRACT.md` | `8cb7e352` |
| `renderer/snapshot.js` | `3fca5fe8` |
| `perception/pilot.mjs` | `7bf0ff11` |
| `perception/score.mjs` | `c4fd4c95` |
| `perception/images.mjs` | `f9850e40`, then `c713debe` |
| `perception/CONTRACT.md` | `85ed8c85`, then `1874640a` |
