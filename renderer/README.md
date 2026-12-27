# Snapshot viewer · v1 through v5

Open [index.html](index.html) directly in a modern desktop browser. Keep the sibling scripts and stylesheet together. No web server, installation, game, account or connection is required. Open a local JSON file or drop it onto the viewer. Start with the built-in **illustrative generator room** to check the orientation and controls. It is a hand-authored v2 example with buildings, blueprints and duplicants. No game capture was used.

Drag the map to pan. Scroll to zoom around the pointer, or use the zoom buttons and Fit. Click a cell to inspect raw readings. With the map focused, arrow keys move the selection, 0 fits and Esc clears. **Materials** shows texture and gas tint. **Gas overlay** dims terrain and shows gas mass at higher zoom. Use the three v2 and v3 checkboxes to hide layers without changing inspection results. A dashed cyan outline marks unfinished work. A gold badge marks a duplicant's foot and shows a count for shared positions. The map layers wallpaper, utilities, buildings and blueprints, then highlights duplicants. Ambient gas and liquid tint the structures. The inspector lists every overlapping record and the original terrain readings.

Without a matching local icon, a neutral label marks each building or plan (B), feature (F), plant (P), critter (C), egg (E) or loose resource (R). Select any occupied cell for exact names and raw IDs, including stacked objects. The same letter covers all variants of a kind. Drywall, trim, selected decor, ladders, poles, tiles and utility routes retain their procedural styling. The drawing is clipped to reported cells, including irregular footprints. It cannot identify orientation, operating state or appearance. V1 markers remain diamonds.

Completed three-cell pipe and wire bridges appear as shallow arcs with the same width and color as their network. Horizontal spans bow up and vertical spans bow left. The arc marks a reported building footprint only. It adds no connections and indicates no flow direction. Plans, irregular bridge footprints and rail bridges retain the open frame.

Known material and structure IDs use English Database names in the viewer. The inspector keeps the original ID alongside translated names. Unknown IDs appear unchanged. Consumers can call `OniSnapshot.elementName(id)` and `OniSnapshot.entityName(entity)` for the same labels. The snapshot itself always retains raw IDs.

## Ranch demo

Choose **Ranch demo** for a synthetic v4 scene. Use the layer checkboxes to isolate critters, plants, eggs or loose stacks. The inspector keeps all occupants, including hidden layers. At **(11, 9)** a Hatch, Stone Hatch, egg and sandstone stack share one cell. At **(9, 4)** a Hatch overlaps the lower half of Mealwood. At **(3, 8)** switch to Power to follow the wire behind the Petroleum Generator. At **(12, 9)** a duplicant shares a cell with copper ore.

Plants use their full reported footprint. Critters, loose stacks, eggs and the gold duplicant badge share up to four slots per cell. Crowded cells show different kinds first and reserve the fourth slot for a +N marker. Select the cell to see every record. Positions within a cell are schematic. The number of stacks says nothing about their mass. Network focus hides the small items and critters to keep routes visible. Use **All** to bring them back.

### Local artwork

The viewer starts without local artwork. Under **Local icons**, choose PNG files that you own or have permission to use. The file name before the extension must exactly match the raw, case-sensitive prefab ID. For example, `Hatch.png` and `HatchHard.png` are independent. Use final colors and a transparent background. The viewer fits images to the bottom of the reported area without changing the aspect ratio. Check for **local PNG** in the inspector. Each PNG can be up to 1024×1024 pixels and 4 MiB.

Images remain in this tab across snapshot changes until cleared or reloaded. Loading another file for the same ID replaces that image. **Clear** restores the default labels and decor. Missing artwork never borrows a related prefab’s icon. The viewer reads no file paths from JSON, performs no sprite extraction and bundles no ONI art. Terrain, tiles, ladders, poles, background walls, plans, utility lines, bridges and duplicant badges stay procedural. See the [icon probe results and permission limits](../research/rendering-assets.md).

## Utility demo

Choose **Utility demo** for a synthetic v3 room. In **All**, wide green gas pipes, narrower blue liquid pipes and thin gold wires share the cell center. Conveyor rails run above and to the left of center, automation below and to the right. Positions are schematic. A crossing between two networks does not join them.

Select a **Network focus** button to see that network through terrain, buildings and solid tiles. Focus takes precedence over the Buildings checkbox, dims other layers and suppresses text on the grid. **All** returns to the ordinary view. Click a cell in any mode to inspect every record, raw ID and reading. The checkboxes and focus never modify the data.

| Check | Expected observation |
| --- | --- |
| Liquid at (8, 3) and (8, 4) | Two parallel east–west pipes with no link between rows. The gas pipe crosses north–south. |
| Liquid at (10, 3) and (10, 4) | A single vertical join connects the rows. The lower cell is a four-way junction. |
| Liquid at (14, 8) | Both edges of the pipe are visible behind the pole in All. |
| Liquid at (10, 10) | The tile hides the segment in All. Liquid focus reveals it. |
| Power at (18, 6) | A gold arc crosses the vertical wire. The middle segment still reports only north and south. |
| Gas at (22, 3) and (22, 4) | A hollow unconnected marker has unknown links. A filled isolated marker has zero reported links. |
| Power, gas, rail and automation | Switch focus to separate overlapping runs. All layers remain in the inspector. |

## File contract

One UTF-8 JSON object represents a single paused viewport. The exporter must remove hidden information before writing. Viewer validation checks structure, never whether the exporter actually measured a cell correctly.

```json
{
  "version": 2,
  "world": "0",
  "cycle": 1,
  "width": 2,
  "height": 1,
  "cells": [
    {"x": 0, "y": 0, "visible": true, "element": "Oxygen", "phase": "gas", "massKg": 1.2, "temperatureC": 22.5},
    {"x": 1, "y": 0, "visible": false}
  ],
  "entities": [
    {"kind":"building","id":"Ladder","cells":[{"x":0,"y":0}]},
    {"kind":"duplicant","id":"Ada","cells":[{"x":0,"y":0}]},
    {"kind":"duplicant","id":"Ada","cells":[{"x":0,"y":0}]}
  ]
}
```

- `version` is the number 1, 2, 3, 4 or 5. BenchSnapshot 1.5 produces v2, 1.6 produces v3 and 1.7 targets v4. `world` is a nonblank string. `cycle` is a nonnegative integer. `width` and `height` are positive integer cell counts.
- Local (0, 0) is the upper-left cell. **x increases right and y increases down.** Coordinates are integers in [0, width) and [0, height). Include every coordinate exactly once, in any order. No padding, cropping or assumptions about game coordinates.
- A hidden cell has exactly `x`, `y` and `visible: false`. Never attach other data, even nulls. A revealed cell requires `visible: true`, a nonempty raw game ID in `element`, and a `phase` of `gas`, `liquid`, `solid`, `vacuum` or `unknown`. Unrecognized element IDs remain inspectable.
- Both readings are required on revealed cells. `massKg` is a finite nonnegative number in kg or null. `temperatureC` is a finite number in °C or null. Null means unavailable. Zero is a reading. Vacuum, unknown phase and fog are distinct.
- **V2** requires an `entities` array. Each record contains exactly `kind`, `id` and a nonempty `cells` array. Each position has only integer `x` and `y`, unique within the record, inside the grid and visible. One invalid position rejects the file. Different records may overlap, share IDs or be identical. An empty array cannot establish absence.
- A `building` or `blueprint` carries a nonblank raw prefab ID. The exporter must omit the entire structure unless its full occupied footprint is known and visible inside the crop. The viewer checks every supplied position but cannot detect missing positions the exporter never sent.
- A `duplicant` carries a nonblank displayed name and exactly one foot cell. No head cell is added or queried.
- **V1** `entities` is optional and defaults to an empty array. The Windows v1 target leaves it empty. Each marker has exactly `x`, `y`, `kind` and `id`. Kind and ID are nonblank strings. A producer must verify the entire visible footprint before emitting a marker. The viewer can only check its anchor because v1 has no footprint geometry. Missing markers give no evidence about building or duplicant absence.
- Unexpected fields, invalid values, gaps, duplicates and fog violations invalidate the whole snapshot. Never put game paths, concealed state or diagnostic records in it. Keep actual exports outside the repository or in the ignored local artifacts directory.

## Version 3 connections

The v2 header, grid and entity rules still apply. Only a completed, single-cell utility segment can additionally have a `utility` object. For example, the left half of the [Windows v3 wire pair](../tests/windows-sample-v3.json) is

```json
{"kind":"building","id":"Wire","cells":[{"x":0,"y":0}],"utility":{"network":"wire","connections":"E"}}
```

- Both keys are required. The network must match the segment prefab. The supported values are `wire`, `liquid`, `gas`, `rail` and `automation`. The [prefab table](snapshot.js) lists supported IDs. Unknown IDs without utility data still display normally. Explicit utility metadata on unrecognized prefabs, bridges, blueprints, duplicants or multi-cell entities is rejected.
- `connections` is a subset of `NESW` in that order, with no repetitions. North subtracts one from y. Every reported direction needs a visible, in-bounds segment of the same network reporting the opposite direction. An asymmetric link rejects the file.
- An empty string means zero **in-view** links. Null means unknown. Missing metadata on a recognized segment, including v2, gives a position only. Adjacent segments never imply a link. The viewer cannot establish flow direction, contents, a bridge traversal, port behavior or connections outside the crop.

## Version 4 entities

All v3 rules still apply. Four additional kinds share the same exact `kind`, `id`, `cells` structure. Each ID is the original prefab ID, including any age or morph distinction. These records never carry `utility`, paths, hidden identifiers or sprite data.

| Kind | Reported cells |
| --- | --- |
| `plant` | The complete known visible footprint, with at least one cell. Omit the plant if part lies in fog or outside the crop. |
| `critter` | One visible representative cell per creature. |
| `egg` | One visible representative cell per loose egg record. |
| `resource` | One visible representative cell per loose resource stack. |

An anchor does not assert that adjacent cells are occupied. Two records can have the same kind, ID and coordinates. The viewer preserves each one. Never infer a plant from a farm tile or an egg from its parent. The validator cannot independently establish whether the producer missed an object, omitted part of a plant or included something inside storage.

### Windows capture

Use **Snapshot** in a paused colony with game overlays off. BenchSnapshot 1.7 checks the full scene because an overlay can suppress objects. The status below the button shows the result. Import the saved JSON and compare with a screenshot from the same paused view before moving the camera. Network focus in this viewer remains available after capture.

The Windows exporter intentionally skips stored, carried, equipped, wrangled, incubating, rail-bound, buried and dead objects. Its visibility checks use the reported cells and game object state. A building in front can still cover a sprite. A layer with zero records does not prove nothing is there. Check an exposed critter, an egg on the floor, a visible plant, a loose pile and a storage bin. Compare a second capture with a plant partly outside the inset crop. Count a potted plant, hanging plant or branch only if its full visible footprint is known.

## Version 5 features

V5 retains v4 and adds `feature` for visible objects such as ruin lockers, light fixtures and geysers. Each record has exactly `kind`, `id` and `cells`. The producer must know and verify the complete occupied footprint. Any reported fogged, repeated or out-of-bounds cell invalidates the snapshot. A generic `Geyser` stays generic even if nearby debris suggests a specific type.

The **Features** checkbox controls drawing. Selecting any covered cell still lists all occupants. The standalone viewer reads the snapshot object. To compare actual Windows artwork and inspect an entire nine-file bundle, open its directory in [Perception Studio](../perception/studio/README.md).

## Acceptance

For v5 the Windows synthetic example (`renderer/v0.16/windows-sample-v5.json`) has a lamp at (0,0), a locker sharing (0,3) with a duplicant, a Gold Volcano centered at (2,2) and a sculpture at (4,2). Verify the three features disappear when unchecked and remain inspectable.

The [Windows v4 example](../tests/windows-sample-v4.json) has a ladder, baby Stone Hatch, egg and two separate sand stacks at (0, 1). The plant spans (1, 0) and (1, 1). Column 2 is fog. These are synthetic inputs from the Windows serializer tests.

The v3 wire pair must show E at (0, 0), W at (1, 0) and fog at (2, 0). Load the [Windows v2 serializer sample](../tests/windows-sample-v2.json). Expect a ladder, two Ada entries and Oxygen at 1.2 kg and 22.5 °C on the left. Only fog should appear on the right. The [v1 sample](../tests/windows-sample-v1.json) has the same terrain without markers. Both are synthetic. In the built-in example, inspect (5, 6) for a ladder and two people, (8, 9) for a duplicant and the Printing Pod, and (20, 6) for a blueprint. In the generator room check hydrogen at (3, 2), water at (20, 12), vacuum at (22, 2), unknown phase at (23, 2) and fog at (0, 0). Compare the same coordinates after panning, zooming and changing overlays. Any missing reading should stay unavailable. This viewer cannot recover sprites, unreported links, animations, camera occlusion or unexported structures.

Run `node --test tests/snapshot.test.js` from the project root. To independently check another Windows serializer sample without copying it, run the following in the same folder.

```sh
node -e 'require("./renderer/snapshot.js"); const raw = require("node:fs").readFileSync(process.argv[1], "utf8"); const s = OniSnapshot.validate(JSON.parse(raw.replace(/^\uFEFF/, ""))); console.log(s.width, s.height, s.cells.length)' "$HOME/Atelier/outputs/oni-bench/windows-sample-v3.json"
```

A passing serializer example checks the interchange format. For a real export, pair it with the same paused screenshot and hover labels under the [manual verification procedure](../research/windows-snapshot.md#manual-acceptance-checks-if-cleared). See the [asset feasibility note](../research/rendering-assets.md) for why the viewer uses procedural graphics.
