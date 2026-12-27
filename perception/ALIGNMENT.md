# Align two raw screenshots

Cut the exported grid out of two full screenshots of one paused scene and produce an input directory for the [perception pilot](CONTRACT.md). It runs offline with Node 22.2+ and built-in modules. It copies whole pixels and never resizes. You supply the measurements. The program checks them against the v4 or v5 snapshot and each other.

```sh
mkdir -p runs
node perception/align.mjs runs/raw-01 runs/capture-01
# inspect both crops and complete runs/capture-01/review.json by hand
node perception/pilot.mjs pack runs/capture-01 runs/pair-01
```

Run the synthetic checks with `node --test tests/perception-align.test.mjs`.

## Input

Put four files in a private directory such as `runs/raw-01/`. Use `snapshot.json` for the v4 or v5 export, `native-raw.png` and `simplified-raw.png` for the images and `align.json` for the measurements. The PNGs may have different sizes and grid positions, but the tile size must be equal. Each must be noninterlaced 8-bit RGB or opaque RGBA, up to 32 MiB, 4096 pixels per side and 8,847,360 pixels in total. A 5120-pixel-wide screenshot is refused.

This example is a 4 × 3 grid at 64 pixels per tile. Replace every value with your own reading.

```json
{
  "world": "0", "cycle": 763, "width": 4, "height": 3,
  "samePause": true,
  "native": {
    "crop": {"x": 77, "y": 71, "width": 256, "height": 192},
    "landmarks": [
      {"cell": {"x": 0, "y": 0}, "pixel": {"x": 109, "y": 103}, "element": "Water"},
      {"cell": {"x": 3, "y": 0}, "pixel": {"x": 301, "y": 103}, "element": "Magma"},
      {"cell": {"x": 1, "y": 1}, "pixel": {"x": 173, "y": 167}, "element": "Magma"},
      {"cell": {"x": 0, "y": 2}, "pixel": {"x": 109, "y": 231}, "element": "DirtyWater"},
      {"cell": {"x": 3, "y": 2}, "pixel": {"x": 301, "y": 231}, "element": "Water"}
    ],
    "landmarksIdentified": true,
    "obstructions": [{"x": 0, "y": 0, "width": 403, "height": 6}],
    "obstructionsListed": true
  },
  "simplified": {
    "anchors": [
      {"grid": {"x": 0, "y": 0}, "pixel": {"x": 95, "y": 90}},
      {"grid": {"x": 4, "y": 3}, "pixel": {"x": 351, "y": 282}}
    ],
    "landmarks": [
      {"cell": {"x": 0, "y": 0}, "pixel": {"x": 127, "y": 122}, "element": "Water"},
      {"cell": {"x": 3, "y": 0}, "pixel": {"x": 319, "y": 122}, "element": "Magma"},
      {"cell": {"x": 1, "y": 1}, "pixel": {"x": 191, "y": 186}, "element": "Magma"},
      {"cell": {"x": 0, "y": 2}, "pixel": {"x": 127, "y": 250}, "element": "DirtyWater"},
      {"cell": {"x": 3, "y": 2}, "pixel": {"x": 319, "y": 250}, "element": "Water"}
    ],
    "landmarksIdentified": true,
    "obstructions": [],
    "obstructionsListed": true
  }
}
```

All pixels count from (0,0) at the top left of the **raw** PNG. Extra or missing fields are errors, including notes.

- **`crop`** is the exact grid rectangle when you know it from capture metadata. Otherwise give **`anchors`**, two crossings of grid lines. Grid (0,0) is the outer top-left corner and (width,height) the outer bottom-right. The anchor pixel is the first pixel right of and below the crossing. Use crossings as far apart as possible, at least half the grid in both directions. Supply one or the other per view.
- **`landmarks`** are at least three cells you recognize in that image, spanning at least half the grid. Read the exact center pixel of each cell independently from the raw image. For even tile sizes use the lower right of the four center pixels, e.g. offset (32,32) from the top left of a 64-pixel tile. Discard the pair if the edges are unclear. Each `element` is the raw ID of what you **see** there. Use exposed solid or liquid terrain with no reported object on it. Together they must rule out all eight one-cell shifts, so choose boundaries between materials. Each shift needs a contrasting neighbor inside the grid with a known phase, visible terrain and no reported object. An error names the direction still open.
- **`obstructions`** are rectangles around every HUD panel, tooltip, pointer, label or other cover in the raw image. An empty list means you looked and found none.
- The confirmations must be literally `true`. If you are unsure of one, recapture or discard the pair.

## Output

The new directory contains `snapshot.json`, `native.png`, `simplified.png` and `review.json`. In `review.json` the measured alignment is filled in, `samePause`, `sameCrop` and `cleanViews` are `false`, and there are no questions. The pilot refuses it until a person completes it under the [pilot contract](CONTRACT.md#prepare-one-real-pair). Your input confirmations are never copied into those approvals.

The directory is readable only by you on macOS and Linux. On Windows it inherits the parent folder's permissions. Existing directories are never overwritten. Inside this repository, output is allowed only under the ignored `runs/` and `artifacts/`. Outside it, you choose the location, so keep it out of other repositories and synced folders. PNG metadata, trailing data and everything outside the crop are dropped. The raw screenshots stay where you put them.

## What is refused

- a crop outside the screenshot, a fractional tile, or different horizontal and vertical scales
- different tile sizes in the two views, since resizing would alter cues
- a landmark even one pixel away from its specified center, or one whose element disagrees with the snapshot
- landmarks that would still fit after moving one cell in any direction, including single-row and repetitive scenes
- landmarks in fog, in gas or under a reported object
- a listed obstruction that overlaps the crop by even one pixel
- a header mismatch, missing or uncertain confirmation, invalid snapshot, unsupported PNG, differences in `iCCP`, `cICP`, `sRGB`, `gAMA` or `cHRM` chunks, or identical crops

Nothing is written when a check fails.

## What only you can do

You keep the game paused and the camera still, read every pixel position, recognize every landmark and list every obstruction. Read each image separately. Do not calculate landmark pixels from the crop or copy them between views, because then they prove nothing.

The program does not interpret the picture. It cannot detect

- the same systematic error in both crop and landmark measurements. Check all four edges of both crops at high zoom.
- an obstruction, moving object, selection or text you did not list
- landmarks invented, copied or read from the snapshot instead of the image
- a different moment within the same cycle, a changed overlay, or swapped file names
- an earlier resize, lossy compression or color change.

Use the same capture settings and sRGB for both views. The helper compares color tags byte for byte and strips them without converting pixel values. Check both outputs for color changes. A matching set of measurements cannot certify the subject or timing of a picture.
