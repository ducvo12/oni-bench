# Blind perception pilot

Does changing the rendering help a participant identify the liquid or ladder at a specified cell? Compare the same questions on two images of one paused viewport. Everything runs locally with Node 22.2+ and built-in modules. No game, provider account or network is needed to run the demo.

## Run the synthetic check

From the repository root, choose a new output directory each time. The program refuses to overwrite an existing run.

```sh
mkdir -p runs
node perception/pilot.mjs demo runs/perception-demo
node perception/pilot.mjs score runs/perception-demo
```

Both commands print the same comparison with `synthetic: true`. Two sets of flat color swatches exercise the file pipeline. The scripted replies include a correct answer, a wrong answer and an abstention. The expected values are one both-correct, one simplified-only and one neither-correct. These numbers only check the scorer. The example contains no game images or participant observations.

## Prepare one real pair

For uncropped screenshots, follow the [offline alignment guide](ALIGNMENT.md) first. The helper prepares operator inputs. Only the **pack** step creates participant files. If the originals already match the grid exactly, continue here.

Pick candidate cells before comparing styles. Record legibility in each view independently. Keep counts for both, one or neither readable, plus separate alignment failures. The matched score covers only the intersection. See the [study design](../research/design.md#separate-perception-from-planning) for why the exclusions matter.

Keep the following four files in a private input directory such as `runs/capture-01/`.

1. **`snapshot.json`** is the [v4 or v5 export](../renderer/README.md#file-contract) from a paused scene. Record the world and cycle. Keep the simulation paused, camera fixed and zoom unchanged through both captures. The same cycle can contain different moments.
2. **`native.png`** and **`simplified.png`** are the two original views, cropped to exactly the exported grid. The exporter may use an inset. Align the first and last tile edges, then match distinctive landmarks near opposite corners and every target against the grid. Discard a pair if a moving object, occlusion, partial edge, camera shift or uncertain crop affects the comparison. Use the same scale and color space. Exclude the HUD, labels, pointers, selections, status text, filenames, overlays and private material from both images.
3. **`review.json`** records the operator's checks. Use the shape below, replacing every example value. Set each confirmation to true only after the check. Inspect the two images independently and verify the expected identity or state against the paused game. Retain questions clearly answerable in both views. Freeze the list before collecting responses.

```json
{
  "alignment": {
    "world": "0", "cycle": 763, "width": 47, "height": 25,
    "tilePx": 32, "samePause": true, "sameCrop": true
  },
  "cleanViews": true,
  "questions": [
    {"x": 2, "y": 6, "kind": "liquid", "expected": "polluted_water", "checkedBoth": true},
    {"x": 8, "y": 4, "kind": "ladder", "expected": "planned", "checkedBoth": true}
  ]
}
```

Coordinates start at (0,0) in the upper left, with x right and y down. This example would require two 1504 × 800 images. Each tile must occupy an integer square of pixels with no padding. Use static noninterlaced 8-bit RGB or fully opaque RGBA PNGs up to 32 MiB each, 4096 pixels per side and 8,847,360 pixels total. The program rejects identical pixel data, checks dimensions and header values, and decodes and re-encodes both images as RGB. It discards metadata including color profiles. It cannot detect a wrong same-size crop, swapped input names, a false attestation or text baked into pixels.

| Kind | Allowed answers | Required snapshot evidence |
| --- | --- | --- |
| `liquid` | `water`, `polluted_water`, `magma` | Visible, positive mass liquid with ID `Water`, `DirtyWater` or `Magma` and no reported occupant |
| `ladder` | `built`, `planned` | One visible single-cell `Ladder` recorded as a building or blueprint, with no other record there |

Reject fog, overlapping targets and ambiguous cases. An unreported entity may still be present. Never infer a missing ladder, an empty room or a missing animal from the export. The [snapshot validator](../renderer/snapshot.js) checks the whole grid. One failed question stops packaging so the operator can review the input.

## Collect replies without revealing the assignment

```sh
node perception/pilot.mjs pack runs/capture-01 runs/pair-01
```

The operator keeps the run directory. Each randomly named folder under `packets/` contains just `view.png` and `questions.txt`. The question files are byte-identical and specify both grid coordinates and center pixels. Copy **only those two files from one folder** into a clean isolated session per participant. Never give a participant a link to the run, the repository, shared history, both packets or any file from `private/`. File separation alone does not isolate an agent with access to the operator's disk. The image style itself may reveal the treatment.

Keep a read-only copy of exactly what each participant saw and the corresponding private key. The scorer checks the response IDs against the key. It cannot tell if someone changed the images or instructions after packaging.

Use one fresh participant per view and the same instructions, model configuration, tools and budget. Record the session-to-packet mapping before opening the key and check it against each original reply before scoring. The scorer cannot detect swapped reply bodies. Record distinct lowercase session codes and exclude participants with prior exposure to either view. The scorer catches duplicate codes within a pair. The operator must manage previous exposure across runs.

In `private/<packet-id>.txt`, keep the generated first line intact. Complete the participant line, then paste the reply. For example, the lines **after** the packet header might read

```text
participant session-17
q1 water
q2 unknown
```

Use one exact lowercase token per question. Only an explicit `unknown` counts as an abstention. Missing, duplicate, extra or invalid responses fail scoring. Keep the original responses and count such failures separately for each view. Do not silently drop failed pairs or correct answers by hand. Keep the private mapping in `private/key.json` unchanged.

```sh
node perception/pilot.mjs score runs/pair-01
```

## Read the comparison

Each side reports correct, wrong and unknown counts over the same total. `deltaCorrect` is simplified correct minus native correct. Matched items fall into `bothCorrect`, `nativeOnly`, `simplifiedOnly` or `neitherCorrect`. The last includes abstentions. Per-question outcomes distinguish errors from abstentions without exposing participants, answers or assignment IDs.

One pair is descriptive. The questions share a viewport, and different participants may differ in skill. Repeat with fresh sessions across independent scenes before drawing conclusions. This pilot measures only mutually readable, human-vetted targets. Keep a separate record of exclusions by reason so a loss of visibility in one view is never mistaken for an improvement.

Run the offline checks with `node --test tests/perception-*.test.mjs tests/snapshot.test.js`.
