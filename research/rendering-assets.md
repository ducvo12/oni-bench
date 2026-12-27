# Would the installed artwork simplify the viewer?

**Keep v1 procedural.** Its main job is to verify the exported cells. The snapshot supplies an element ID, phase, two measurements and visibility. That is sufficient for a colored grid and an inspector. It lacks building footprints, orientation, visual state, layering, animation frames and duplicant appearance. A richer texture alone cannot supply these facts.

## Local evidence

A filename-only inventory of the installed Mac app found four loose PNG files, all in a strings directory, and no loose `.kanim`, `.atlas` or `.scml` files. The app includes Unity `.assets` and `.resS` files. This check establishes no direct folder of ready-to-use terrain and equipment sprites. It did not inspect package contents, run the game, read saves or extract, copy or redistribute artwork. Windows packaging may differ.

## What the integration would cost

| Approach | Required work | Remaining limitation |
| --- | --- | --- |
| Procedural grid | Map phases and known IDs to colors and patterns. Keep raw IDs inspectable. | A visual audit of the data only. |
| Local sprite atlas | Resolve game ID to art name by build and DLC, locate the matching atlas and symbol definitions, handle pivots, layers, scale and missing mappings. | The same ID can have several frames. V1 cannot select operating state or pose. |
| Game-side rendering | Depend on an installed, compatible game and runtime. Match camera, overlays, game version and rendering state. | Loses independent offline replay and cannot establish correctness of the structured export on its own. |

The [ONI modding animation reference](https://github.com/Cairath/Oxygen-Not-Included-Modding/wiki/Animations#kanim-format) describes a texture atlas, build data mapping symbols to frames, and separate animation data. Even the art name can differ from the displayed name. A browser would need a compatible reader or a separate local integration plus version testing. The viewer has neither dependency.

## V3 follow-up · can a player recognize a morph without a label?

Start with a manual, in-game comparison. [CritterInventory](https://github.com/peterhaneve/ONIMods/blob/d46d8d48a234659132e85e63cc01b4db33628aef/CritterInventory/NewResourceScreen/CritterResourceRowGroup.cs#L71-L90) uses `Def.GetUISprite(Tag)` and assigns both `image.first` to the UI sprite and `image.second` to its color. Passing a specific morph ID matters. A common family tag can discard the distinction before rendering. A successful call alone cannot establish visual recognition.

| Subject | Windows prefab ID | Display box at 14 / 29 / 42 pixels per cell |
| --- | --- | --- |
| [Hatch](https://aki-art.github.io/oni-ids/all_ids/critters/) | `Hatch` | 14² / 29² / 42² |
| [Stone Hatch](https://aki-art.github.io/oni-ids/all_ids/critters/) | `HatchHard` | 14² / 29² / 42² |
| [Mealwood](https://aki-art.github.io/oni-ids/all_ids/plants/) | `BasicSingleHarvestPlant` | 14×28 / 29×58 / 42×84 |
| [Petroleum Generator](https://www.nyxoo.com/wiki/oni/buildings/petroleumgenerator/) | `PetroleumGenerator` | 42×56 / 87×116 / 126×168 |

These are budgets in pixels, before aspect fitting and transparent padding. One cell per adult critter is a display choice. The [plant](https://www.nyxoo.com/wiki/oni/plants/basicsingleharvestplant/) and generator estimates use 1×2 and 3×4 cells. Real placements must use the exported footprint.

**Windows compile check.** BenchIconCheck 1.0.0 compiled with all four config ID constants. It calls `Assets.TryGetPrefab(new Tag(id))` then `Def.GetUISprite(prefab, "ui", false)`. The tag overload takes a facade ID as its second parameter. The separate probe assigns the returned sprite and tint to Unity UI images at scale factor 1, preserving aspect ratio. It reads the generator definition for dimensions and uses 3×4 as fallback. The offline layout test passed 500 shuffles covering all 24 orders on a 964×660 panel.

**Live Windows result, v1.1.** The two user-supplied screenshots show the same layout with names hidden and shown. All four lookups returned OK with white RGBA (1, 1, 1, 1). Hatch and Stone Hatch returned distinct sprites. The purple and blue-gray shells are part of the artwork. The generator's 3×4 footprint came from its building definition. The critter and plant boxes were set by the test.

**Visual assessment.** At 29 and 42 px per tile, the shell shapes are clear even side by side. At 14 px, the shell colors remain visible but the critter is easy to miss against the generator. In the overlap column the critter hides much of the plant stem. Keep both identities available in the inspector. Test on a colony background before choosing a minimum zoom. These screenshots establish successful lookup and display. No blind accuracy score was collected.

**Measured on Mac.** With a 48×25 capture fitted in Chrome at device scale 1, the chat layout with 8 px gutters produced a 712×400 canvas at 13.96 px per cell. The standalone capture in a 1440×1000 window yielded 1412×751 at 28.54. The 2074×1100 export yielded 42.00. Cell labels were off at all three scales. A game UI pixel and a browser CSS pixel may differ on a scaled display.

All 12 duplicant feet in this sample coincided with a foreground structure, including a dining table and doors. In 567 cells a foreground structure shared space with a utility or bridge, excluding wallpaper and trim. The capture had zero examples of the four target IDs. Its 48 hydroponic tiles tell us nothing about which plants were growing there.

### Manual acceptance

With ONI closed, replace the files inside the existing BenchIconCheck folder with v1.1. Keep BenchSnapshot separate. Start ONI, enable the mod and restart if enabling it for the first time. Load a colony. The cyan **Icon Check** button should appear above **Snapshot**. If absent, check the game log for `Bench Icon Check 1.1: patches loaded` and `Bench Icon Check: controls attached`. Seeing the mod name on the active list alone does not confirm the DLL ran.

Use a game window of at least 1160×660. Version 1.1 reserves space beside the panel for both buttons. Clear the active tool first because click handling is unverified. Pause and click **Icon Check**. Left Ctrl + Left Shift + F10 is optional. The check only displays results on screen. Take screenshots manually at native size. The three groups show separated, touching and overlapping icons. **Show names & results** displays the answer key and any lookup failures. **Shuffle** hides the answers again. Treat a visible placeholder as a lookup failure even if the diagnostic says OK.

The Windows v1.1 build passed offline checks for 500 shuffles, 40,131 window sizes and eight status cases. The screenshots cover the panel only. Button placement relative to other game UI and click interception remain unverified.

1. In a paused colony, compare the unlabeled icons at normal viewing distance. Before revealing the key, write down the identities left to right at each size. If the same layout repeats, only the first view is blind. Start small. Repeat after a shuffle to rule out a lucky Hatch guess.
2. After revealing, check the requested prefab, resolved sprite and RGBA tint for each target. A missing prefab or null sprite is a lookup failure. Identical sprite and tint for the two Hatches is a collision. Different pairs still need to be visually distinguishable. Verify the variants against the in-game panels.
3. Check a tight row and an overlap. Look for clipped horns or leaves, a stretched generator, a hidden second occupant and lost marks on the network underneath. Native UI icons can contain transparent margins. Preserve aspect ratio and clip to the reported cells. Recheck in the browser if a local integration becomes available.
4. If the Hatches are confused at a target scale, retain the schematic fallback or give the morph a distinct secondary mark at that scale. Treat a successful four-item check as a feasibility result. It does not validate recognition by benchmark agents or the rest of the catalog.

### Browser integration

The [v4 schema](../renderer/README.md#version-4-entities) adds critters, plants, eggs and loose resources to v3. It carries exact prefab IDs and visible anchors or footprints. Never infer occupancy from a farm tile. The inspector preserves co-located entities. A duplicant name is mutable and gives no reliable portrait ID. The viewer keeps the highlighted foot marker. The schema also lacks orientation, growth stage, operation, skin and animation state.

The [local icon picker](../renderer/README.md#local-artwork) uses the [browser File API](https://developer.mozilla.org/en-US/docs/Web/API/File_API/Using_files_from_web_applications) and Canvas 2D. A synthetic PNG verified ID matching, aspect fitting and reset in Chrome. This tests the browser path for artwork supplied with permission. There is no persistent cache or Unity connection. No native art was used in the browser test.

Keep the terrain, wallpaper, gas and liquid tint, utilities, plans and status marks procedural. Use native art selectively for recognized creatures, plants, furniture and buildings if it passes the blind comparison. A future local cache would need a namespace for the game build and content set, keyed by exact prefab ID with tint applied once. Drop stale entries on build or content changes. Ignore absent, invalid or unresolved entries and render the existing schematic. Never load asset paths supplied by a snapshot. Keep art outside repositories, JSON traces, shared HTML, PNG exports and distributions.

[Klei's player creation guidelines](https://support.klei.com/hc/en-us/articles/360029880791-Player-Creation-Guidelines) welcome personal tools and describe restrictions on commercial use. Their [mod guidelines](https://support.klei.com/hc/en-us/articles/27787028069012-General-Mod-and-UGC-Guidelines) discuss UI extensions and require permission for third-party art. The [ONI licence](https://store.steampowered.com/eula/457140_eula_0) grants personal use. I found no explicit guidance on exporting game artwork to a separate browser cache. Leave that feature off pending confirmation. In-game lookup can be tested without writing textures to disk.
