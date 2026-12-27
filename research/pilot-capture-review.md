# Pilot capture review · December 23, 2026

Scenes 1, 2, 3, 4 and 6 arrived intact. Scene 5 was intentionally skipped. All five are distinct cycle 763 captures at 47 × 25 cells, 29 output pixels per tile and approximately 27 native pixels per tile. Each contained nine files. Studio accepted all five without collector warnings. The pairs yielded 56 draft questions before human review. No new ratings or model trials were recorded.

## Confirmed omissions in BenchRanch v0.15

Coordinates are local, zero-based from the upper left. Check against the native image at 1:1. The eight-character IDs are manifest prefixes.

| Scene | Native and filtered comparison | Evidence and next check |
| --- | --- | --- |
| 1 · 40db0d9a | Two blue lockers left of the ranch appear in A and disappear in B. | Likely two ruins props, each 1 × 2. No occupants were exported anywhere at x 11–12, y 6–7. |
| 4 · e9285542 | **Gold Volcano**, confirmed by Duc, beneath the steam turbine. | The visible body centers at (25,10). The likely root is one cell lower at (25,11). No feature row covers it. |
| 6 · 73b39c4d | All ten white bedroom sculptures disappear from B. | All ten are present in the snapshot, tool data and C. The filter explicitly excludes the statue category. |

Keep these scenes. Track each lost cue separately from the shared-target score. Avoid questions requiring the missing details in a test of mutually readable targets. Keep scenes 1, 3 and 6 together in any development and held-out split due to overlapping areas.

## How to find and verify them

The [private locator](../artifacts/pilot-review/locations.html) displays matching crops directly from the local synced PNGs. The boxes mark areas to examine, not measured collision bounds. At the exported 29 pixels per tile, cell (x,y) has center pixel (29x + 14, 29y + 14). Convert to game grid coordinates using (left + x, topExclusive − 1 − y).

- **1 · World 0.** Look just right of the red ladder, above the three TilePOI floor tiles, below the hanging fixture. The two lockers stand at x 11 and 12, y 6–7. Their lower centers are (333,217) and (362,217) in A. All four cells report oxygen with no object in the v4 snapshot or inspection. C has no matching placement. The wall and window props elsewhere in this crop do have rows. The Windows metadata distinguishes `SetLockerConfig` (IEntityConfig) from those building configs. The [ruins locker description](https://oxygennotincluded.wiki.gg/wiki/Locker) matches the size, and the [Gravitas entity data](https://oxygennotincluded.wiki.gg/zh/wiki/Module%3AData/GravitasEntities) lists `SetLocker`. The template cross-check below strongly supports this ID. A hover is optional for verifying the displayed name and whether Rummage is available.
- **4 · World 1.** In the small insulated steam chamber, follow the turbine's center intake down to the yellow cone, to the right of the sweeper. Local (25,10) is pixel (739,304), game (300,32). The inspected 3 × 3 body area, x 24–26 and y 9–11, contains steam throughout. Six rail segments and loose resources are recorded there, with no volcano. The five-cell Unobtanium base spans x 23–27 at y 12. The installed gold-volcano POI template positions the root one cell above the middle of that base, local (25,11), game (300,31). Two loose Gold records there total 46,341.15 kg. All five on the base total 47,798.24 kg. The [Gold Volcano](https://onidb.wiki/geysers/gold-volcano) identification is confirmed by Duc. The prefab ID `GeyserGeneric_molten_gold` and root are inferred from the template. No further hover is needed. The empty occupant list at the center does not establish the entity's actual occupied footprint.
- **6 · World 0.** Look between the beds. The first two statues occupy x 17 and 22 at y 4–6. The next two rows have x 15, 18, 21 and 24 at y 9–11 and 14–16. The snapshot, inspection and compact object placements match for all ten one-by-three buildings. Each of the 30 cells also has ExteriorWall, but the sculptures are absent even where no utility crosses them. No hover is needed.

All three crops have 1,175 visible cells. The corresponding native and filtered pairs share dimensions, align at the surrounding floors, ladders and buildings, and use successive frames. No fog or cropped edge explains the missing objects. All 40 manifest-listed file hashes across the five scenes were rechecked. The original captures remain unchanged.

## Source trace and smallest fixes

The read-only Windows check used the staged v0.15 source (`renderer/v0.15`). Installed and staged DLL hashes matched. Code paths below were inspected, not instrumented in the running game.

**Lockers and volcano.** Capture.cs line 37 (`renderer/v0.15/Capture.cs:37`) enumerates Building components. Living.cs lines 10–25 and 135–139 (`renderer/v0.15/Living.cs:135`) classifies other prefabs using Rules.cs lines 18–25 (`renderer/v0.15/Rules.cs:18`). Neither the ordinary ruins locker nor the natural geyser has an eligible category. A null kind continues before unreadable accounting. BenchmarkBundle.cs lines 46–54, 78 (`renderer/v0.15/BenchmarkBundle.cs:46`) derives inspection from admitted items and compact objects from non-utility inspection records. Consequently B, C and the shared tools all lose the feature even though A contains it. A zero missing count cannot prove complete coverage.

1. Introduce a narrow, versioned feature category for confirmed locker and geyser components. Check actual component names, object eligibility and occupied cells first. Preserve world, crop, full-footprint visibility, selection and containment checks. Never synthesize an entity from terrain, nearby gold, or a guessed rectangle.
2. Update Living.cs (`renderer/v0.15/Living.cs:35`), Entities.cs (`renderer/v0.15/Entities.cs:68`) and ScenePlan.cs (`renderer/v0.15/ScenePlan.cs:9`) together for multi-cell footprints, counters, scene admission and rendering. Keep such objects out of building-only queries. Distinguish limited diagnostic counters for visible unsupported objects from rendering failures.
3. Coordinate the new snapshot schema with [the validator](../renderer/snapshot.js#L9), [Studio's version check](../perception/studio/check.mjs#L12) and the Windows reader. Existing v4 only accepts seven kinds. Keep prior captures readable and add a fixture for full and partly hidden footprints before changing the exporter.

**Sculptures.** Model.cs line 54 (`renderer/v0.15/Model.cs:54`) maps Sculpture, MetalSculpture and IceSculpture to `statue`. ScenePlan.cs line 9 (`renderer/v0.15/ScenePlan.cs:9`) excludes buildings with a custom classification. NativeScene.cs line 51 (`renderer/v0.15/NativeScene.cs:51`) therefore never queues their native art. MapPaint.cs (`renderer/v0.15/MapPaint.cs:139`) has no statue drawing path. The separate Ranch view marker (`renderer/v0.15/Renderer.cs:328`) does not run in this filter. The omission occurs before drawing or missing-sprite accounting. No layer reorder is warranted.

Prefer allowing the statue class through the filter's native building path while retaining the Ranch marker. Test statue inclusion explicitly alongside existing custom tile and wall exclusions. If carving poses fail after admission, diagnose them independently.

**Acceptance after a Windows fix.** Check positive and negative fixtures for each kind, including a partly fogged object and a cut-off footprint. Verify an unchanged v4 replay. On fresh manually taken pairs, confirm two distinct locker records and sprites, one volcano record and sprite with the original sweeper, rails and deposits retained, and all ten carved statues at their recorded positions. Recheck A/B, C and tool responses. Match the prior local coordinates only if the camera is identical. No fix, installation or live test was performed during this investigation.

## Follow-up · construction and artwork are separate

Duc flagged the artist's second job. [Klei's update notes](https://kleiforums.com/forums/topic/168832-game-update-november-2025-quality-of-life-update-700348-700386/) distinguish incomplete and finished artwork for both sculpting blocks and canvases. A constructed building alone cannot establish that an artist finished it.

The [private scene 6 comparison](../artifacts/pilot-review/art-stages.html) shows two different finished paintings at x 5–7, y 9–10 and 14–15. Both survive filtering. Both have identical non-positional inspection data (`CanvasWide`, `Idle`). The ten sculptures have at least two poses in A, vanish in B and all have the ID `Sculpture` with no reading. C groups these into one row per building type. Neither the snapshot nor inspection nor C records the artwork stage or variant. Avoid scoring completion, quality or subject from those records.

The statue exclusion explains the disappearance regardless of stage. Test allowing statues through the native filter first, without changing v4. Check a plan, a built blank and two different finished artworks of the same type side by side. Repeat with canvases as a control. Require matching artwork and silhouettes in A and B, including the blank. The current pairs lack a verified blank control. If the art defaults to a block after admission, check whether the live object's animation pose reaches the draw call. Only add a tool reading if needed, with a player-visible source for completion and an explicit unknown when unavailable.

## Follow-up · prop coverage and visibility

The Windows source check matched scene 1 to `frag_lockers.yaml` with local coordinates (11 + template x, 6 − template y). I checked all nine predicted TilePOI tiles and four wire positions against inspection, including the three additional tiles at (14,3), (15,3) and (15,4). All match. The template predicts two `SetLocker` roots at (11,7) and (12,7) and a `PropLight` at (11,4), where only wire is recorded. The predicted loose rock at (13,7) is absent. Use templates for identification only. Never reconstruct missing objects from them.

The lower lab window matches the teleporter template's window, four Gravitas wall positions and eight of ten predicted TilePOI positions. The other two, (17,21) and (17,22), contain insulated tiles. The likely ceiling robot's predicted root at (14,25) falls outside rows 0–24. Exclude this from confirmed failures pending a fully framed example.

Before admitting a feature, verify its complete occupied area, drawing and selection eligibility on a fully visible example. Register the count key before incrementing it, accept verified multi-cell features, and include them in the filtered scene. Test artwork extending over rock, an exposed volcano, a partially buried one and a fogged non-root cell. If the visible name is generic, keep the ID generic. Exclude locker contents, unstudied timing, and any counts or logs of hidden objects.

**Compatibility probe.** The v4 validator rejects a new `feature` kind and an extra `artState` field. The Python inspection reader also rejects the extra field. In isolation, the [scene layer](../perception/studio/scene.py) accepted a synthetic two-cell feature in compact text and tile/region inspection, kept it out of building-only queries, and rejected fogged or out-of-bounds second cells. This leaves the end-to-end version and import work open.

**Alignment control.** Across all five bundles, I compared same-world, same-time overlaps in game coordinates. For scenes 1/3 all 299 terrain cells and 511 fully contained entity records matched. For 3/6 all 49 cells and 123 records matched. Entity comparison used kind, ID and sorted footprint with duplicate counts preserved. Partial footprints were excluded. A consistent omission in both crops would pass this check.
