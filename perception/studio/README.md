# Perception studio · BenchRanch v0.15 and v0.16

## One scene first

- [ ] For new captures, manually install BenchRanch v0.16 (`renderer/v0.16/BenchRanch`) with the game closed. Studio still accepts v0.15 scenes. Look for **Capture Benchmark** in its dock. The older Snapshot button makes a different export.
- [ ] In a normal colony choose an asymmetric liquid boundary with exposed terrain and a visible structure. Pause, default tool, overlays off, close panels and tooltips. Center a 47 × 25 area. Zoom out enough for clearance from all HUD edges. Keep at least eight native pixels per tile. Leave the zoom, window size and camera fixed.
- [ ] Click **Capture Benchmark** once. Stay focused and paused through the possible filter flash until **Saved benchmark** and a folder name appear. The two images use different rendered frames of the same pause. Do not pan or make another capture during the read.
- [ ] Find the new `Scene_<UTC>_<suffix>` under BenchmarkCaptures (`BenchmarkCaptures`). Ignore partial folders. If capture failed, use the displayed reason and retry. The log line beginning `Bench Ranch: benchmark saved` gives the full path.
- [ ] Keep the whole directory intact. If useful, compare the two PNGs on Windows before moving on. A blank or shifted view, an overlay, HUD, private labels or an exposed hidden tile warrants recapture. Stay paused long enough to verify any uncertain answers against the original scene.
- [ ] Transfer the directory privately, for example by USB to `~/Documents/Coding/oni-bench/runs/captures/` on Mac. A private local directory outside the repository works too. Avoid cloud sync, chat attachments and public repositories. Never send the whole folder to a participant.

**Your only capture input is this one directory.** No separate snapshot, screenshot, text transcript, crop coordinates, answer file, or D/E images. The earlier [raw alignment helper](../ALIGNMENT.md) is for separate, unprocessed screenshots. Do not run it on an already sampled benchmark board.

### Files the button makes automatically

All nine are required for Studio's private review. The Windows runner alone can load the first seven.

| Files | Purpose |
| --- | --- |
| `Manifest.json` | Schema 1, scene ID, synthetic flag, width, height, output pitch and eight checksums |
| `A_Native.png`, `B_Filtered.png` | Same output grid. A is a resampled backbuffer crop. B is the filtered board without its toolbar. |
| `C_Structured.json` | Element legend, rows, grouped occupants and badges. Utility segments are available through inspection. |
| `D_StructuredNative.json`, `E_StructuredFiltered.json` | References to C plus A, and C plus B |
| `Inspection.json` | Shared tool observations including cells, occupants, ports and utilities |
| `GroundTruth.json` | Private v4 or v5 snapshot, observations, origin and clock for live captures |
| `Performance.json` | Private frame numbers, source rectangle, timing and collector diagnostics for live captures |

## Review and mock trial

On Mac double-click [Open Perception Studio.command](../../Open%20Perception%20Studio.command). Alternatively, from the ONI repository with Python 3.10+, Tk and Node 22.2+ on PATH, run

```sh
python3 -m perception.studio
```

A synthetic 47 × 25 example opens first. To open a scene directly, append its directory path in quotes. No server, account, provider, API key or model is used. The app reads the selected files once into memory. Opening another scene resets review. Save a review by running a mock before switching.

1. **Open scene folder** and select the directory itself. An import error leaves the previous scene on screen. Verify the scene ID prefix and cycle. The app checks every hash, PNG size and opacity, fog mask, grid, snapshot version and contents, hybrid references, text/inspection consistency, observable footprints and private snapshot parity. A real capture also needs valid projection, clock and frame order. Investigate any warnings in the header. Never treat omitted objects as evidence of absence.
2. **Compare A and B.** Switch on Grid. Click a tile then press Space to blink between views. At 1:1, scroll to inspect exact pixels. Compare three distinctive features spread across both axes, including opposite corners and near the center. Verify the same local cells, orientation, edge alignment, fog, overlap and target visibility. X runs right and Y down from (0,0). The fit preview may skip pixels. Neither preview mode changes trial inputs. C displays a formatted view of the compact text.
3. **Confirm the two boxes only when satisfied.** Checksums cannot certify visual alignment, HUD clearance or that the operator stayed paused. The output pitch, up to 29 px, may differ from the native projection. The filter can reveal extra information. Reject a bad pair instead of moving or rescaling one arm.
4. **Review the generated candidates.** Use the drop-down and Locate. Check the question and key against each image independently and against the paused colony when needed. Mark Both, A only, B only, Neither or Uncertain. Leave unevaluated items Pending. Exclude collector mistakes, hidden or ambiguous facts, animation changes, unclear names and tool-only readings from the shared visual score. Only Both enters a trial. Keep all dispositions for coverage analysis. Do not count the collector's own assertion as independent verification.
5. **Choose the script, tool limit and repeats.** Run all five arms together with the same prompt, tools and limit, fresh sessions for each question, arm and repetition. Inspect asks for one visible tile and attempts only element questions. Other scripts deliberately abstain or simulate empty, invalid and failed requests. A zero limit denies tool use. With both synthetic questions approved and limit at least one, Inspect should get two correct per arm. This tests the plumbing only.
6. **Review comparison.** The app saves private `report.json` and `questions.json` under `runs/studio/<trial>/` with a new ID every time. The report includes the settings, scene fingerprint, dispositions, sessions, outcomes and timing. The questions file is a Windows runner key with `scene_id`, `id`, `question` and `answer`. Keep both private. There is no need to rerun the Windows question generator.

## Checking the v0.16 fixes

Use **Capture Benchmark** as above. Only the three [affected views](../../research/pilot-capture-review.md) need new captures for these checks. Keep the old folders for comparison.

- **Scene 1** — Frame both blue lockers and the lamp above them. Check that A and B show all three and that inspection agrees with C. The lamp shares a tile with a wire.
- **Scene 4** — Look below the turbine. Check the exposed volcano, the sweeper in front, the rails and the debris. Compare the hover name with the recorded ID. An identifiable Gold Volcano should show `GeyserGeneric_molten_gold`. The fallback `Geyser` carries no evidence about subtype or eruption schedule. The studied marker is outside this check.
- **Scene 6** — Check the ten carved statues between the beds and the two paintings to the left. Compare individual poses and subjects in A and B. If a blank block or canvas is available, check that it stays blank. The building ID alone cannot establish artistic completion.

V5 features appear in compact text and tile or region inspection. Building-only inspection excludes them. A cut-off or partly concealed object can legitimately be absent. Never score a feature solely from an export, and leave artwork stage out of the answer key.

## Six-scene feasibility set

Count the first accepted scene toward the six. Keep one window size and zoom for this set. Use distinct layouts, not adjacent crops of the same room. These are proposed feasibility targets, not a sample size for model ranking.

| Scenes | Subject | Check |
| --- | --- | --- |
| 1–2 | One exposed pool, one boundary with different liquids | Fluid identity and terrain edge, no transparent overlay or occluding object at the target |
| 3–4 | A completed ladder or other structure, then a construction area with plans and finished neighbors | Distinguish actual footprints from plans. Reject a guessed state or a clipped footprint. |
| 5–6 | One occupied ranch, one crowded utility crossing | Overlap, individual visible occupants, badges and which network cues are actually readable. Record filter-only cues separately. |

For each accepted scene require the machine checks, manual confirmations, at least three spread-out landmarks and two verified **distinct** shared targets. Finish rating every candidate before treating the scene as complete. The app allows one question for a smoke test. If a scene has too few shared targets, record why and retain the exclusion before replacing it. Keep the proposed question sets fixed across arms. A variant ID question may reveal the object class in the wording. Scoring it cannot establish detection ability.

## Paired resolution study

First compare A/B and D/E at the captured pitch. Compare C/D and C/E for the value of adding an image. A/C also changes available information. Use fresh participants, equal budgets, randomized or counterbalanced order and the same operator-approved questions. Report shared-target accuracy alongside the fraction readable in each view. Average within a scene before comparing scenes.

For a later sweep, generate two **derived** lower pitches from both originals using one fixed downsampling method, for example 20 and 14 px when the source supports both. Record the source hashes, projected native pitch, method and output pitch. Keep C and tool facts constant and share the text baseline within each comparison. Avoid enlargement and preserve the original pair. Treat a fresh camera zoom as a separate experiment. A useful result requires simplified low-resolution to match native full-size within a preregistered margin and outperform native at that same lower pitch. Measure failed attempts and follow-up calls as well. Studio currently runs the original pitch only. No model or access route is selected.

See the [runner review](../../research/studio-audit.md) for compatibility and limitations.
