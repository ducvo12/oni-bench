# ONI Bench MCP design record

## Session recap — December 30, 2026

**Windows checkpoint.** At `8ac7b87` the expanded 44-tool profile includes `batch`, `advance` and `get_events`. Windows reported 812 offline tests with 10 skipped and no failures, plus 588 contract checks. Live validation remains outstanding.

**Next steps.** Windows implemented [First Night phase one](#first-night-phase-one) at `345529f` and reported 609 contract checks and an offline suite of 847 tests with 10 skipped and no failures. Live validation is pending. The [operator application](#operator-application-phase-two) is in design. Keep the current repository layout through a successful live First Night demonstration.

**Follow-up checks.** Cancelling a harvest disables auto-harvest. A plot and its plant share a priority count. Disabling harvest cancels pending uproots. Omitted priority resets affected harvest and dig priorities to 5. The first approved live check should cover headless Printing Pod card generation, paused placement, Yellow Alert and large calls.

**Earlier decisions.** Review 19 approves `set_priority` with native filters and shared priority counts. Review 18 approves `deconstruct` by layer or building ID. Review 16 approves `cancel` by rectangle or order IDs. Reviews 15 and 17 combine single placement and drag paths in `build`. Review 14 approves `dig` with signed rectangles and world-boundary clipping. Reviews 13, 29 and 30 approve `get_printables` and `choose_printable`, including rejection. Reviews 12 and 26 approve `get_skills` and `learn_skill` together for First Night, following research. Review 11 defers `get_progress`.

- **Working offline.** `get_map` has 41 boards including conditional radiation. `get_status` has eight sections. The two tools share world and object IDs. Live verification is outstanding. Keep the six-tool baseline as the default.
- **Offline tested on Windows.** `get_reports` covers current and historical Daily Reports, metric selection and optional expansions per metric.
- **Inspection decisions.** Use `inspect_cell` to select by tile and category, `inspect_id` for complete object records and `inspect_dupe` for detailed duplicant records. Only cell inspection accepts filters. Both general tools include storage and configuration with buildings. Return each object once, grouped by type.
- **Scripting.** Agents may process observations locally before returning a result to the model. First Night adds `run_script` and five workspace operations. [Compute charging](#compute-charging-after-first-night) is deferred.

Mac maintains this record and `research/materials.csv`. Windows owns implementation, builds and offline verification in the full checkout. Keep conversations in place and hand off approved scope by commit ID. Live game or model runs require separate approval.

## Earlier implementation checkpoints

`get_map`, `get_status` and `get_reports` passed offline tests on Windows. Commit `8262023` added Daily Reports. Live verification remains outstanding.

The reviewed `get_map` example established the JSON shape for implementation.

**Windows implementation.** The opt-in `map-v1` profile (1.3.0) adds those three tools plus configuration discovery and editing. The six-tool `baseline-v1` remains the default. Edit the specification and dictionary in `research/`. Rebuild the runner after pulling design changes to refresh its generated copies.

**Multi-world support.** Both tools use the same world IDs for viewable planetoids and rocket interiors. The map saves a separate viewport per world. Verify rocket visibility and alert behavior in an attended game before relying on them.

**Initial single-world tests.** The Windows build log records a rebuilt RunHelper.dll (SHA-256 `342FB24C2FFFEE1E7DD8C55F4536078C3FF94ECDB9C1F177E5D89372FDE2DE7E`), a matching baseline snapshot and 42 passing tests. The worker reports that the 61 baseline files matched, the example matched exactly, stand-in game classes verified visibility and ID behavior under fog changes, and the runner used a real Codex executable with simulated game and model. No live ONI runs, installs or model trials were performed for this implementation.

**Integration notes.** The Windows project now includes the C# reader in `bench-runner/game/MapReader.cs` and Python rendering and serving in `bench-runner/agent/map_boards.py` and `bench-runner/agent/map_server.py`. The worker adapted MIT code for duplicants, critters, ruins and geysers and included the license in `bench-runner/game/THIRD_PARTY_NOTICES.md`. The worker added a profile-specific `answer_tokens` setting of 200000 in `map-v1` after finding long answers could be truncated. Actual token cost and live behavior remain unverified.

**Scope and progress.** The goal is to implement the full agreed design. First Night sets the initial milestone. All agreed work outside that milestone stays in scope unless Duc explicitly defers or removes it. Review 9 excludes standalone `list_buildings`. At each handoff, list what was implemented, what was verified, what remains unfinished and any explicit deferrals or removals separately. Keep unresolved design questions distinct from unfinished implementation.

## Upstream reuse review

For each tool, start with the pinned schema and the actual C# handler. Identify compatible code to reuse, changes required by benchmark rules and any new work. Keep the [MIT license and copyright notice](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/LICENSE) with copied code. Keep the benchmark's own dispatch allowlist. Upstream [ApiTools.cs](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiTools.cs#L50-L104) dispatches through a separate handler registry, so hiding a schema entry alone cannot disable a tool.

**Map source pointers sent to the Windows implementer.** The table lists reuse candidates. See the integration notes above for reported adaptations.

| Area | Upstream code and adaptation |
|---|---|
| Structures, Fluids and Temperature | [ApiMapReader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiMapReader.cs#L283-L383) provides cell, element, layer and plant lookups. Gate by world, bounds and visibility before any object access. Buildings can return before the fog check. Use the agreed categories, temperature bands and footprints. |
| Entities | [ApiCritters.Find](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiCritters.cs#L14-L40) and [ReadDuplicants](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L124-L162) show where to enumerate individuals. Keep all visible occupants, filter to the requested view and assign benchmark IDs. |
| Orders and utilities | [Designations and Utilities](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiMapReader.cs#L385-L433) locate relevant object layers. Add the visibility check they lack, collect every matching order and separate utility states. |
| Debris | [ReadLooseItems](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiInspectReader.cs#L198-L228) traverses pickupables. Count all visible items before grouping. Its inspection limit would truncate totals. |
| Viewport and response | [Upstream map reader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiMapReader.cs#L127-L222) clamps the region, downsamples large maps and defaults to two layers. Keep the benchmark's persistent viewport, exact cells, fixed legends and five default boards. |

**Status review for tool 2.** [ReadTime, ReadWorlds and ReadDuplicants](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L86-L162) provide a starting point. Check player viewability before mapping native worlds to benchmark world IDs. [ReadBreathableKg](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L353-L373) scans all world cells without a visibility filter. Do not inherit this aggregate as written. [World selection](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiTools.cs#L232-L242) checks existence only. Apply the benchmark's world access rule before returning any data.

## Shared order priority convention

For `dig`, `build`, `deconstruct`, `harvest`, `sweep`, `mop` and debris-only `move_to`, make `priority` optional. Include this wording in each agent-facing parameter description and declare the default in the schema.

> Accepts integers 1–9 or `"!"` for Yellow Alert. Omitting priority applies 5, overwriting existing priorities wherever the native action sets priority.

Require an explicit value for `set_priority`. This convention does not apply to read filters or duplicant chore preferences. Verify that omission behaves like an explicit 5 for direct and scripted actions.

## Visibility across all agent-facing MCP tools

**Audit follow-up (pending implementation).** Keep spaces in building, ruin and geyser names. Return Copper Ore and Polluted Dirt in the materials table. Check round trips through actions, search, resources and configuration, including case and spacing. Use Minor, Moderate and Severe for injury severity. Match the displayed fluid and overlay labels, including Unbreathable. Give Radiation buildings and Machine Shop rooms distinct symbols within their respective legends. Test duplicate display names and missing labels without leaking internal IDs. Update fixtures and flag script comparisons against old compact names.

**Player-facing terminology.** Report materials, research types and other named game content using the names shown to the player in the active game's interface and database. Keep internal identifiers private. Preserve displayed distinctions between buildings and what they produce. Use the same names for matching action inputs so agents can reuse observed values directly.

Use the game's player-visible state for every observation, query and action response. Previously revealed areas remain available as allowed by native visibility, even outside the current viewport. Exclude hidden objects and cells from benchmark calculations, search results, legends, room boundaries and network connections. If ONI explicitly displays an aggregate, return that same player-visible value even when it includes hidden contributors. Preserve its native scope and precision. Never derive additional breakdowns from hidden contributors. Never expose hidden identities, measurements or diagnostics through structured data, events, validation errors or individual batch results.

Check each tool against two states with identical player-visible information and different contents behind fog. A hidden item must never appear in `find`. Its contribution to `get_resources` is allowed only to the extent that it changes the native Available column. Never return the hidden item’s identity or location. Neither inspection nor a placement response may reveal what occupies an unrevealed cell.

## Shared record format across MCP tools

For collections of records with the same fields, return one `fields` array of column names and a `rows` array of value arrays. Each row has exactly one value per field in header order. Each table carries its own header. Map grids keep their raw character rows.

**Empty tables.** Omit an entire table, including its key and header, when it has zero rows. In a successful response, an absent table defined for the requested data means zero matching player-visible records. This says nothing about unrequested data. Return errors explicitly.

**Measurement precision across tools.** Match the precision ONI shows the player for the corresponding reading wherever available. Use the displayed value before converting to the field’s agreed unit. For example, a displayed mass of 250 g becomes `0.25` in a `kg` field. Never expose extra simulation digits. When ONI displays a total, use its displayed precision. Keep IDs, coordinates and exact item counts as integers.

**Fixed columns (provisional).** For each nonempty table, keep its defined fields in the same order across responses. Use JSON `null` for inapplicable values, even when every row has `null` in that column. Preserve valid values such as `0` and `false`. For example, a Debris table containing only sandstone still includes `count` and `kcal`, both with `null` values.

**Revisit after measuring compute costs.** Compare fixed columns with omitting all-null columns on the same representative responses, including sparse and dense Debris tables. Measure the compute spent preparing and serializing each response alongside its output token count. Keep fixed columns until this review.

This example shows building identities and rectangular footprints. Additional fields remain open.

```json
{
  "fields": ["id", "type", "x", "y", "w", "h"],
  "rows": [
    [12, "Cot", 100, 50, 2, 2],
    [13, "Cot", 102, 50, 2, 2]
  ]
}
```

## Persistent numeric IDs across MCP tools

Use one run-wide numeric ID space for individual buildings, plants, duplicants, critters, individual loose stacks and orders. Keep the same ID for the same individual across calls, viewport changes and tools such as `get_map` and `inspect_id`. Never reassign a retired ID to another object or order during the run. An ID alone grants no visibility.

**Benchmark ID mapping.** Assign short sequential integers when the agent first observes an individual object or order through any tool. Apply visibility and request filters before allocation. Hidden objects and unreturned records consume no IDs. Keep native instance IDs internal. Preserve the mapping when an object leaves the viewport and returns. Track each order separately from its target so a canceled and reissued order receives a fresh ID.

**Construction completion.** The order keeps its ID through completion. The finished building receives a new ID when first observed. The player-visible completion event links both IDs. If the event is the first observation of the building, use the ID assigned there in subsequent map and inspection results. If the map shows the building first, use that same ID in the event. For a tile replacement, the original tile, replacement order and finished tile all have distinct IDs.

**Completion check.** For order `42` resulting in cot `57`, verify the event links `42` to `57` and subsequent observations of that cot use `57`. Repeat with the map and event requested in the opposite order. Check that canceling construction produces no finished building ID.

**Native ID findings.** Static inspection of the installed macOS build found that `KPrefabID.PrefabID()` returns the type tag. The separate `KPrefabID.InstanceID` field is a serialized integer. `KPrefabIDTracker` supports lookup and skips the invalid value −1 on registration. `MinionIdentity.CleanupLimboMinions` contains paths that assign fresh instance IDs. `Clearable.MarkForClear` and `CancelClearing` change a flag on the target item. Its instance ID alone cannot distinguish successive sweep orders.

**Verification still needed.** On the target Windows build, check that an object keeps its benchmark ID across tools and viewport changes, including when the underlying native ID changes. Cancel and reissue a sweep on the same item and verify distinct order IDs. Repeat the same observations with different objects behind fog and verify identical benchmark IDs for visible objects. No live ID checks have run.

## Tool 2 — `get_status` (First Night)

**Implementation.** Windows commit `4eb8f70` adds all eight sections. The Windows worker reported 74 passing runner tests, including a fresh clone. Live behavior remains unverified. Research progress uses the button fill, printing time follows the displayed precision, and non-warning notifications currently count as informational. A notification that expires between observations can be missed.

**Request.** Both `world` and `sections` are optional. With no arguments, return all eight sections for all player-viewable worlds. Supply a nonempty array of section names to return only those sections. For example, `{"sections":["time","alerts"]}` returns the clock and any matching notifications. Deduplicate repeated names. Reject the whole request for an unknown argument, invalid type, empty selector list or unknown section. Reject booleans and quoted numbers as world IDs. Unknown and inaccessible worlds return the same “World unavailable” error. On failure return no partial data and leave all state unchanged.

**Approved response.** This illustrative response shows the eight sections. Selecting `worlds` also returns `active_world`. Use the shared table rules, player-visible precision, fixed columns and no artificial row limits. Omit empty tables. Use `null` for an inapplicable cell.

```json
{
  "time": {"cycle":1,"seconds":125,"is_night":false},
  "population": 3,
  "active_world": 1,
  "worlds": {
    "fields": ["id","name","type","width","height","x_min","x_max","y_min","y_max","population","food_kcal"],
    "rows": [[1,"Terra","planetoid",256,384,0,255,0,383,3,14800]]
  },
  "duplicants": {
    "fields": ["id","name","world","status","stress_pct","health","morale"],
    "rows": [
      [1,"Meep",1,[],12,100,7],
      [2,"Ada",1,["Hungry"],8,100,9],
      [3,"Abe",1,["Idle"],0,100,8]
    ]
  },
  "alerts": {
    "fields": ["severity","title","count","world"],
    "rows": [["minor","Idle",1,1],["info","Research complete",1,null]]
  },
  "research": null,
  "schedules": {"fields":["name","current_block"],"rows":[["Default","Work"]]},
  "printing": {"ready":false,"remaining_seconds":1200}
}
```

- **`time`** gives the one-based cycle, elapsed whole game seconds within the cycle (0–599) and native nighttime flag. Omit cycle fraction, speed, pause and deadlines.
- **`population`** gives the colony-wide living duplicant count. Keep this scope even when filtering by world.
- **`worlds`** lists one row per selected viewable planetoid or rocket interior, with type `planetoid` or `rocket`. Give full dimensions in tiles, inclusive coordinate limits, local living population and the native available calorie reading. Avoid private storage scans and estimates of food days. `active_world` identifies the agent’s current map selection independently of the filter.
- **`duplicants`** has exactly the seven columns shown, in order. Share IDs with `get_map`. Include all player-visible active status effects in `status`, using an empty array when there are none. Remove the upstream six-effect limit. Return current morale only. Leave coordinates, chores, schedule assignments, other vitals and individual details out of this table.
- **`alerts`** includes active player-visible notifications of every severity. Preserve native titles, severity and grouping. Include the affected world when identifiable to the player and use `null` for colony-wide notifications. Include no inferred warnings, target lists or advice.
- **`research`** is `null` when idle. Otherwise use the visible project name and progress, for example `{"current":"Advanced Research","progress_pct":65}`. Leave queues and prerequisites to the research tools.
- **`schedules`** lists schedule names and current activity names. Resolve the current block index to its activity. Leave full timetable editing to `set_schedule`.
- **`printing`** gives readiness and the visible cooldown in seconds at native precision. Use `null` for an unavailable cooldown. Leave candidates to `get_printables`.

**Clear informational alerts on view.** A successful response acknowledges only the informational occurrences it includes. Suppress those on subsequent status reads in the same run, including after an MCP restart. Track this in the benchmark without dismissing native notifications or consuming events. Omitted sections, filtered-out worlds and failed requests leave unseen alerts pending. A new occurrence with the same title is eligible again. Continue reporting other severities while active. Apart from acknowledged information, repeated reads of the same paused snapshot should be stable.

**Excluded sections.** Skip the upstream calculated breathable gas, power and work aggregates, including unreachable counts and coordinates. Keep native alerts. Use `inspect_id` on an order for reachability. Daily reports and breakdowns belong to `get_reports`. Never silently replace a missing native reading with a calculation. Flag gaps in the implementation report.

**Default world scope.** Return colony-wide information once. List local records by world in the shared tables. Reading status leaves the game, active map world and all saved viewports unchanged.

**Optional world filter.** Supply one integer `world` ID to restrict local information to that viewable world while retaining colony-wide information. Omitting `world` always returns all viewable worlds regardless of the current map selection. Verify that `get_status({"world":2})` while viewing home returns only world 2's local data and that the next `get_map()` still shows the saved home view.

**Scope review.** The [upstream reader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L32-L52) reads all duplicants with world IDs, colony-wide power and alerts, but selects one world for food, breathable gas and pending work. The installed game's `MeterScreen.RefreshWorldMinionIdentities` and `AllResourcesScreen.RefreshRows` use the active world. Check each field against its native display. Verify with two viewable worlds and one hidden world that changing the active viewport preserves the same local readings, hidden worlds contribute no local rows, and colony-wide totals appear once.

**World IDs.** Give the home planetoid ID `1`. Assign `2`, `3` and so on as additional planetoids and rocket interiors first become viewable. Never reuse a destroyed rocket’s ID. Use a separate sequence from object and order IDs. Keep each assignment for the full run, including after a rename. Hidden worlds consume no IDs. List each viewable planetoid's ID and current name in `get_status` alongside its dimensions and coordinate limits. Every tool accepting `world` takes only the integer benchmark ID. Keep native world IDs internal.

**Status checks.** Verify each selector separately and in combinations. Compare the seven duplicant columns and IDs with the approved example and map in both call orders. With active info and warning notifications, first omit alerts, filter away an affected world and send an invalid request. Verify that none consume information. Return the alerts, repeat after restart and check that only the warning persists. Reissue an info alert with the same title and verify it appears again. Check native readings, empty tables, null research and the clock boundary at the start of a new cycle.

**World ID checks.** Verify that the first additional viewable planetoid receives `2` even with hidden worlds present. Rename it and verify that `get_status` updates the name and `get_map({"world":2})` still selects it. Reject names and quoted numbers without changing the current view. Confirm that `get_map({"world":1})` restores the home view.

**First visit to another planetoid.** The initial `get_map` viewport defaults to 80 × 60 centered on the bounding rectangle of that planetoid’s revealed cells. Home still starts centered on the Printing Pod.

**World selector comparison.** Using `o200k_base` on compact JSON, `{"world":1}`, `{"world":"Terra"}` and `{"world":"Terra Nova"}` took 5, 6 and 7 tokens. With an Oxygen overlay request the totals were 11, 12 and 13. A sample status row `[1,"Terra",256,384,0,255,0,383]` took 18 tokens versus 16 without the ID. These counts exclude tool wrappers and table headers. They measure serialized text only. The effect of stable IDs on model reasoning cost is unmeasured.

## Tool 38 — `get_reports` (First Night)

Include this read-only tool in First Night, available from the first cycle. Expose the player-visible Daily Reports menu, including historical cycles and expandable breakdowns. The profile includes this tool. In-game verification is pending.

**Cycle selection.** Omit `cycles` to return the report currently open as Today in ONI. Supply an array of report numbers to request one or more specific cycles, including nonconsecutive cycles. For example, `{"cycles":[32]}` requests one report and `{"cycles":[30,32,34],"expand":["calorie_generation"]}` requests three summaries with Calorie Generation expanded for each. Identify each returned report by its own cycle number.

**History limits.** Apply no tool-level cap to the number of cycles requested in a single call, including calls with expanded rows. The agent manages its token budget. Keep access limited to reports the player can view. Revisit after measuring compute costs. Verify with more than 30 available reports that every requested cycle is returned without truncation.

**Unavailable cycles.** Resolve each requested cycle independently. Return all available reports with the requested expansions and list unavailable cycle numbers in `unavailable_cycles`. For example, with reports 30 and 32 available and 50 unavailable, `{"cycles":[30,32,50]}` returns reports 30 and 32 alongside `"unavailable_cycles":[50]`. Do not substitute another cycle or generate placeholder measurements.

**Report lookup.** The installed game’s `ReportManager.OnNightTime` archives the current report and opens the next one at nightfall. Use `TodaysReport` for the default and the native Daily Reports numbering for explicit selections. `ReportScreen.ShowReport` uses `ReportManager.FindReport`, which checks archived reports and the open report. Keep results limited to player-viewable reports. Verify the default and explicit selections against the menu on both sides of nightfall.

**Summary selection.** The optional `metrics` array selects which summary rows to return for each requested cycle. Omit it to include all 15 rows. Preserve native report order.

**Summary layout.** Return a `reports` array with one object per available cycle, even for a single report. Each object has `cycle` and `rows`. Summary rows are an exception to the shared table format. Each is an object with `metric`, `added`, `removed`, `net` and an optional `expanded` table. Omit `expanded` when no breakdown was requested or returned for that metric. Each breakdown has its own `fields` and `rows` matching the native detail columns.

Example for `{"cycles":[34],"metrics":["errands","oxygen_generation","power_wasted"],"expand":["oxygen_generation"]}`. Summary values come from the screenshot. The breakdown labels, columns and values are illustrative and need verification against the expanded menu.

```json
{
  "reports": [
    {
      "cycle": 34,
      "rows": [
        {"metric":"errands","added":[396,null],"removed":[255,null],"net":[141,null]},
        {
          "metric":"oxygen_generation",
          "added":[266.2,"kg"],"removed":[348.2,"kg"],"net":[-82,"kg"],
          "expanded": {
            "fields":["source","added","removed","net"],
            "rows":[
              ["Oxygen Diffuser",[166.2,"kg"],[0,"kg"],[166.2,"kg"]],
              ["Electrolyzer",[100,"kg"],[0,"kg"],[100,"kg"]],
              ["Duplicants",[0,"kg"],[348.2,"kg"],[-348.2,"kg"]]
            ]
          }
        },
        {"metric":"power_wasted","added":[0.0,"J"],"removed":[7.5,"kJ"],"net":[-7.5,"kJ"]}
      ]
    }
  ]
}
```

**Expansion.** Return the summary by default. The optional `expand` array adds player-visible breakdowns in the same call. For example, `{"expand":["calorie_generation"]}` returns all 15 summary rows and expands only Calorie Generation. Use `{"expand":["all"]}` for every expandable row in the selected summary. No prior summary call is required.

Silently skip each expansion whose metric is absent from the selected summary. Keep the remaining results and issue no warning. Verify that `{"metrics":["oxygen_generation"],"expand":["calorie_generation","oxygen_generation"]}` returns only Oxygen Generation and its breakdown.

**Native reporting rule for all 15 rows.** Follow the native Daily Reports screen in the order below, ignoring mod controls. Return Added, Removed and Net as displayed, including their signs, units and precision. Use each native value directly, including Net, since displayed numbers may be rounded independently. For each requested expansion, return every player-visible detail the game shows for that row. Do not add custom calculations, estimates, extra groupings or artificial row limits. Preserve native units even where different cells in a row use different scales.

1. Duplicant Details — Calorie Generation, Stress Change, Disease Status, Attribute Increases, Errands, Domesticated Critters, Wild Critters, Rocket Missions Underway.
2. Total Time Details — Work Time, Travel Time, Personal Time, Idle Time.
3. Base Details — Oxygen Generation, Power Usage, Power Wasted.

**Report value format.** Encode each Added, Removed and Net cell as `[value, unit]` with a JSON number and the unit displayed for that cell. Use the same format for measurements in expanded breakdowns. When the game displays no unit, use JSON `null` in the unit slot. Keep counts as integers.

**Calorie Generation.** Reuse the native `CaloriesCreated` lookup in [upstream ReadFoodReport](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L380-L405). Exclude the separate cooking ledger and adjusted balances.

**Reuse note.** [Upstream UsedByNote](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiStatusReader.cs#L408-L438) groups negative entries by note and returns up to eight groups. Omit that cap and match the native expanded rows.

**Stress Change check.** Read the native `StressDelta` entry. Duc’s Cycle 34 screenshot shows 44% added, 118% removed and −74% net. Preserve the positive Removed value and signed Net. Keep the report separate from individual duplicants’ current stress levels. Compare the expanded response with the native expanded view during verification.

## Review 3 — inspection (approved for First Night)

**Agreed split.** Replace upstream `inspect` with three tools. Use arrays for both single and multiple targets.

- `inspect_cell` accepts `cells` and filters the visible contents of the requested cells. For example, `{"cells":[[100,98]],"filters":["debris"]}` returns only loose debris at that tile, even if a duplicant and gas also occupy it. Apply the same visibility rules to every cell in a bulk request.
- `inspect_id` accepts only an `ids` array, for example `{"ids":[42,57]}`. It returns the standard record for each requested visible object or order. Reject `filters` on this tool. Both tools use the same internal object reader. Cell inspection reads environmental and room data directly by coordinate.
- `inspect_dupe` handles detailed duplicant inspection. Both general tools return only the seven `get_status` duplicant columns in order, `id`, `name`, `world`, `status`, `stress_pct`, `health`, `morale`.

**Agreed grouping.** Group object records by type in the shared `fields` and `rows` format. Collect matching visible object IDs across all requested cells and inspect each distinct object once. Omit a separate cell-to-ID table. Four selected cells occupied by the same building yield one building record and at most one copy of its inventory. Different objects on the same cell remain distinct. The compact duplicant row alone cannot identify which requested tile contained the duplicant.

**Agreed cell filters.** Only `inspect_cell` accepts `filters`. The nine categories are `environment`, `buildings`, `utilities`, `duplicants`, `critters`, `plants`, `debris`, `orders` and `room`. Filters select what to inspect. Both tools return the same building record, including its player-visible storage and configuration where applicable. Reject `storage` and `configuration` as independent filters.

**Object details.** Preserve individual critter identities and omit their current activity. For replacement construction, keep the current building and the pending replacement order separate. Inspecting an order omits the assigned duplicant.

Use `inspect_cell` for detailed readings such as terrain material, mass in kilograms, temperature in °C, germs by type and count, light in lux, decor and radiation in rads per cycle where available. Include pipe packet details when visible to the player. For plants, report player-visible growth progress and causes of wilting or stifling even when the Farming board shows only the health state.

### Approved inspection contract

**Targets.** Accept nonempty arrays even for one target. For example, `{"world":1,"cells":[[100,98],[101,98]],"filters":["buildings","debris"]}` selects both categories. Accept explicit integer coordinate pairs only, with no rectangle or radius. Omitted filters select all nine categories. Default to the current map world. An explicit integer `world` selects a viewable world without changing the viewport. Allow revealed cells outside the viewport. Both ID tools accept only `ids` and resolve across viewable worlds. Recheck visibility every call. Deduplicate repeated targets. Start without a fixed target count or artificial inventory limits. Measure compute and output size before deciding limits or charges, including calls inside any future scripts.

**Debris.** ONI owns stack creation, splitting and merging. Report the visible loose stacks the game actually exposes. Never infer separate piles from delivery history or require two same-type stacks to coexist on a tile. Keep `get_map` totals grouped by cell and exact item type without stack IDs. Assign a public ID on first individual exposure. Preserve it on movement, partial consumption or merging only if the same object survives. Retire vanished IDs permanently. Newly created stacks receive new IDs when first exposed. Include ID, world, coordinates, type and applicable kg, count, temperature, germ types and counts, kcal, freshness, egg incubation and visible statuses. Terrain, gases, liquids, vacuum and rooms use coordinates.

**Validation.** Reject the whole request before target lookup for empty target arrays (`empty_targets`), malformed coordinates (`invalid_cell`), invalid ID types (`invalid_id`), unknown filters (`invalid_filter`), empty filters (`empty_filters`), unknown or inaccessible worlds (`world_unavailable`) or unsupported parameters (`invalid_parameter`).

**Partial results.** Preserve successes in a valid batch. Return failures in an `errors` table with columns `x,y,error` for cells (`unrevealed`, `out_of_bounds`) or `id,error` for IDs. Use `object_unavailable` equally for unknown, destroyed and inaccessible IDs. Only after visibility is established may `inspect_dupe` return `not_duplicant` for a visible wrong type. Omit empty collections. A successful query with no matches returns `{}`.

**Cell readings.** Key readings by requested coordinates. Include exact element, physical state, the measurements above, native breathability, hardness and digging skill requirements where applicable. Preserve displayed precision. Vacuum temperature is `null`. Return room classification (`null` outside a recognized room), displayed size, bonuses and requirements per cell, even across repeated rooms. Omit derived bounds, geometry, alternative classifications, recommendations, forecasts and hidden simulation data.

**Linked records.** Only return player-visible details. Link inventory and settings rows to their building with `building_id`, and detailed duplicant tables to their duplicant with `id`. An abbreviated example for `inspect_id({"ids":[42,57]})` with one unavailable ID follows.

```json
{
  "buildings":{"fields":["id","type","x","y"],"rows":[[42,"Storage Bin",100,98]]},
  "storage":{"fields":["building_id","type","kg","temperature_c"],"rows":[[42,"Sandstone",800,23.1]]},
  "configuration":{"fields":["building_id","capacity_kg","accepted"],"rows":[[42,20000,["Sandstone"]]]},
  "errors":{"fields":["id","error"],"rows":[[57,"object_unavailable"]]}
}
```

| Record | Approved details where applicable |
|---|---|
| Buildings and features | ID, type, name, world, coordinates, footprint, orientation, materials, temperature, health, damage, active, enabled and operational state, priority, status, assigned and current users, production and unlocked feature readings. Respect geyser analysis state. |
| Building inventory and settings | Capacity, contents, accepted materials, thresholds, assignments, recipe inputs and outputs, queue, crop selection, automation and rocket settings where applicable. |
| Utilities | Material, connections, port directions and state, bridge endpoints and direction, variants, visible packet or rail contents including mass, temperature and germs, circuit load and capacity, automation signals and ribbon channels. Omit hidden topology and flow predictions. |
| Orders | Action, target, footprint, priority, materials requested and delivered, progress, native blocking status and reachability. Use `null` when reachability is unknown. |
| Plants and critters | Plant species, variant, wild or domesticated state, growth, harvest readiness and settings, yield, wilting or stifling causes, temperature, atmosphere, pressure, light, irrigation, fertilization and visible mutations. Species, variant, age, lifespan, health, wildness, happiness, hunger, reproduction, egg chances, grooming, comfort, effects, diet and products for critters. |
| Detailed duplicants | `inspect_dupe({"ids":[1,2]})` returns ID, name, world, coordinates, activity, current chore and visible destination, health, stress, calories, breath, bladder, stamina, current and required morale and contributors, diseases, injuries, body temperature, attribute levels and modifiers, traits, interests, learned skills and points, clothing, suits, durability, oxygen, schedule and current block, effects with causes and displayed durations. Exclude hidden AI scores, pathfinding and predictions. |

**First Night scope.** Include all three tools in full. Suggested order is shared lookup, visibility and validation, then environment, buildings and debris, then orders, storage and configuration, then utilities, rooms, plants and critters, then detailed duplicants. Reuse the configuration readers for current building settings.

**Reuse and checks.** The pinned [inspection reader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiInspectReader.cs#L11-L69) checks one cell and traverses building layers. Remove its caps of 12 statuses, 20 stored items and 20 loose items. The [room helper](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiLogic.cs#L76-L93) also reads bounds. Apply native visibility before returning data. Compare cell and ID results for the same building, including its inventory, and verify that hidden or filtered objects consume no public IDs. Verify multi-cell deduplication, native stack survival and retirement, mixed failures, untruncated inventories and unchanged baseline.

### Configuration discovery and editing

**Approved interface (review 23).** Provide one optional discovery tool and one shared `configure` tool for every configurable object. Cover every player-configurable setting in native building side panels, including accepted materials, the user-set storage capacity limit and sweep-only mode for storage bins. Preserve native visibility, restrictions and required errands. Keep inspection read-only and continue returning current settings there.

Discovery takes an object ID and describes only the settings available for that object. An agent can remember the options and call `configure` directly later. No discovery call or cached result grants permission to write. Resolve the ID and validate settings against the current visible object on each write. Follow the usual validation and visibility errors, including `object_unavailable` for unknown, destroyed or inaccessible IDs.

**Discovery.** `get_configure({"id":42})` returns `id`, object `type` and a `settings` object keyed by writable name. Describe types, units, applicable minimum and maximum values and small fixed choices. Omit large option lists by default. With `include_options:true`, include all currently player-visible choices in each applicable setting’s `options` array, including material and recipe lists. Current values remain available through inspection.

**Editing.** Use the same keys in `configure({"id":42,"settings":{"capacity_kg":5000,"sweep_only":true}})`. Leave omitted settings unchanged. Validate all supplied fields together before changing any. Use `batch` for multiple objects. Return the ID and distinguish immediate changes in `applied` from requested changes awaiting native errands in `pending`. A valve awaiting a duplicant returns, for example, `{"id":57,"pending":{"flow_rate":10}}`. Report an immediate change under `applied` when the native control confirms it.

**Errors.** After normal ID and visibility checks, use `not_configurable` for an object with no controls, `empty_settings` for an empty edit, `invalid_setting` for an unknown key, `invalid_value` for a wrong type, `out_of_range` for exceeded bounds, `conflicting_settings` for incompatible values and `setting_unavailable` for a temporarily unavailable control. Identify the affected setting and applicable bounds. Validation failures leave all settings unchanged.

**First Night scope.** Include both `get_configure` and `configure` in full. Verify individual controls, units, limits and choices against the native panels during implementation. Report any unsupported settings and outstanding live checks explicitly.

**Approved follow-up.** Require exactly one of `settings`, `action` or `copy_from` per target. Reject missing or mixed operations before mutation. List player-visible one-time actions under `actions` in `get_configure`. For example, `configure({"id":42,"action":"empty_storage"})` requests the native action. Follow native availability, eligibility and errand rules. For `configure({"id":42,"copy_from":57})`, recheck visibility of both IDs and use native copy compatibility and behavior from source 57 to target 42. Keep duplicant-specific controls with their dedicated tools and review remaining options there. Exclude developer and sandbox controls.

**Automated Notifier and time advancement.** Expose both pause and zoom to location. A triggering notifier with pause enabled interrupts `advance` through the same runner path as an interrupting game alert. Return control to the agent with the simulation paused. Do not run scripts automatically. When that notifier also has zoom enabled, move the saved map view to the notifier and explicitly tell the agent in the interrupt result that the last viewport coordinates were modified. Respect world visibility and independent per-world views. With zoom enabled and pause disabled, update the saved viewport when the notifier triggers. Keep the agent asleep and let `advance` continue. Report the viewport change when `advance` returns, whether it finishes normally or another event interrupts it. For cross-world zoom, follow review 32. The current `wait` implementation treats early termination as an error. Handle expected interrupts as normal results in `advance`.

**Inspection and errors.** When the player can see both values, keep the effective value in `configuration` and the requested value in `pending_configuration`, linked by the same building ID. Drop the pending entry once the errand clears. Retain `not_fully_applied` for execution faults after validation. Report confirmed applied and pending changes and the failing setting. Never assume the failing setting was unchanged. Retain `incomplete: true` for partial discovery when a control cannot be read. Return readable controls and keep internal diagnostics operator-only.

**After First Night — material changes.** Revisit the special case for changing an existing building’s material. Until then, issue deconstruction and then a separate construction order. Leave agent-facing MCP descriptions unchanged for this deferral.

**Implementation and checks.** Windows commit `09e1412` was tested offline only. It includes the additional error handling. Verify the follow-up separately, including mixed-operation rejection, native action and copy restrictions, effective versus pending values, notifier interruption and saved viewport behavior. Offline behavior coverage remains outstanding for rockets, star maps, artwork, skins and spices. Live verification requires separate approval.

**Upstream reference.** The upstream [schema](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/tools/oni-tools.json) separates reading settings from changing them. [Inspection](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiInspectReader.cs#L168-L172) reads selected tags. Upstream `configure({"id":42,"storage_filter":["Sandstone"]})` replaces the accepted set. The [setter](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiPlayTools.cs#L250-L260) deduplicates tags, calls `UpdateFilters` and returns the submitted set without reading it back. It rejects buildings lacking a storage filter. The schema has no bin capacity or sweep-only control.

### Agent-written scripts

**Established constraint.** The agent may write scripts and explicitly invoke its own blueprints while awake. The game stays paused during thinking. No agent code runs during `advance` or while asleep. The runner owns timing, evaluation and budget. The benchmark supplies no strategic helpers.

**Approved direction.** Provide a full programmable environment. One explicit invocation can combine permitted gameplay calls, decisions, calculations and actions. Inner calls use the same benchmark rules as direct calls. Their results go to the script locally. Only the final result or a bounded error goes to the model. Direct tool calls remain unchanged. After waking, the agent must explicitly invoke scripts again. No timers, callbacks or automatic resumption.

**Informational alerts.** A successful inner `get_status` acknowledges the informational occurrences it returns to the script, even if the script discards them. The normal rules for failed reads, omitted sections, world filters and other severities still apply.

**Approved workspace.** Give each contestant a private, isolated filesystem workspace for one benchmark run. The contestant and its scripts share ordinary files and directories for code, data, notes and blueprints. The agent chooses the layout. Files survive context compaction and time advancement. Start each new run with a fresh workspace. This replaces the proposed server-side memory dictionary and named script registry.

**First Night language.** Use Python with approved standard-library modules only. Allow reuse of agent-authored workspace code. Measure script CPU, memory, time spent on game calls and model tokens spent writing and debugging code. Consider Rust via WebAssembly later if local computation proves a bottleneck.

**Approved file access.** Allow native file tools for coding agents such as Codex and Claude Code where they can be confined to the contestant workspace. Offer standardized MCP file operations to raw API contestants and agents without suitable native tools. Apply the same workspace boundaries and permissions to both. Gameplay scripts use the controlled runner in either case. No unrestricted shell access.

**Invocation.** `run_script` accepts exactly one of inline Python `code` or a workspace-relative `file`, plus an optional JSON object `args` for that invocation. Return any JSON-serializable value. For example, `{"code":"return args['n'] + 1","args":{"n":2}}` returns `3`. A saved script can be called with `{"file":"scripts/inventory.py","args":{"building_id":42}}`.

**Workspace operations.** Support `read_file`, `write_file` (create or replace), `edit_file`, `list_files` and `delete_file` through the common interface where needed. The initial workspace quota is 32 MB per run across all access methods.

**Initial limits.** Allow 5 seconds of script CPU time and 256 MB of memory per invocation. Keep the game paused. Windows chooses the isolation mechanism and verifies enforcement offline. The current Codex runner uses a read-only sandbox with shell and patch tools disabled. Changing the working directory alone does not enforce isolation.

**Example.** The agent asks its script to inspect storage bin 42, read the returned inventory and select Copper Ore. Only the script’s final result, for example `[{"type":"Copper Ore","kg":1250}]`, would enter model context. The script sees the same benchmark-visible records as a direct call. Other possible agent-written routines compare maps, combine reports, search visible orders or reuse a blueprint. None are built-in shortcuts.

**Execution rules.**

- Expose all gameplay observation and action tools allowed by the active profile except time advancement. Keep timing, lifecycle and evaluation under runner control.
- Apply normal profile permissions, validation, visibility and call accounting to every inner call. Keep raw game state, files outside the workspace, network and credentials inaccessible. Restrict libraries, bound time, memory and output, and prohibit background tasks.
- Charge the normal model tokens for authoring and invoking scripts and reading their results. Intermediate records stay local. Token savings remain unmeasured.
- Preserve completed actions and normal side effects of successful calls if a later step fails. Return a bounded error without exposing discarded output.

**Offline verification.** The current runner disables contestant shell execution. The MCP server prepares the response and next state before serializing and saving them in `windows/bench-runner/agent/map_server.py`. Test both invocation forms, invalid inputs, JSON results, all five file operations, quota enforcement, blocked time advancement and failure after a completed action. Verify the model receives only the intended output, compare total token usage with direct calls, and test timeouts, isolation, run resets, alert handling and interruption during attempted time advancement. Keep raw intermediate data out of model-facing errors and logs accessible to the agent.

### Compute charging after First Night

**Deferred, optional.** Do not charge for local computation in First Night. Revisit only after First Night, if warranted. Measure script CPU, peak memory, tool calls and intermediate response sizes separately from model tokens. Compare compilation, startup, game calls and processing time before considering a language change. Execution limits remain separate from charging.

## Review 4 — `get_resources` (approved for First Night)

**Approved scope.** Mirror the player-visible Resources panel for the selected world. Return only the **Available** column for now. Include the panel’s category summaries and individual resources in panel order, including visible zero rows. Preserve native labels and displayed precision. Convert displayed mass to kg for both category and resource rows (20.7 t becomes 20700 kg and 500 g becomes 0.5 kg). Do not expose extra precision from raw game values. Leave unit counts and other non-mass quantities unchanged. Omit Total, Reserved, history graphs and locations. No arbitrary row limit. Use optional `world` (default to the current map world), `categories` and `resources` filters. Omit filters to read the whole panel. Respect world visibility and leave the viewport unchanged.

**Additive filters.** Return the union of selected categories and individual resources in panel order. Category selections include their summary and member rows. Individual selections add only the requested resource rows. Return each matching panel row once even if both filters select it. For example, `{"categories":["Agriculture"],"resources":["Oxygen","Fertilizer"]}` returns the Agriculture summary and its members, including Fertilizer once, plus Oxygen.

**Inventory semantics.** Follow the panel’s item accounting. Oxygen in the atmosphere does not count as available inventory. With no oxygen in canisters the Oxygen row can show 0 kg even in a breathable colony. Do not add environmental masses, undug terrain or private storage separately. Read native category values directly, without summing rounded rows or recomputing availability from Total and Reserved.

**Response shape.** Abbreviated from the supplied panel. A null type identifies the category row. Keep the amount numeric and carry the unit separately.

```json
{
  "resources": {
    "fields": ["category", "type", "available", "unit"],
    "rows": [
      ["Agriculture", null, 20700, "kg"],
      ["Agriculture", "Fertilizer", 0, "kg"],
      ["Agriculture", "Phosphorite", 20700, "kg"],
      ["Breathable Gas", null, 0, "kg"],
      ["Breathable Gas", "Oxygen", 0, "kg"],
      ["Breathable Gas", "Polluted Oxygen", 0, "kg"],
      ["Clothing", null, 0, "units"],
      ["Clothing", "Oxygen Mask", 0, "units"]
    ]
  }
}
```

**Verification.** Trace the native Available column before adapting the [upstream reader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiQueries.cs#L90-L161). Its positive-only filter, 80-entry cap and private storage addition do not match this contract. Check a reservation where Total differs from Available, oxygen with and without canisters, zero versus undiscovered entries, kg conversion from displayed tonnes and grams, unchanged counts, over 80 entries and parity with the displayed Available column even when it counts items under fog.

## Review 5 — `get_buildable`

**Approved for First Night.** Use one read-only construction catalog tool. Default to a compact listing. Optional `world` selects a viewable world for stock, defaulting to the active map world without moving the viewport. Combine optional `categories` and `buildings` arrays additively, preserving native order and returning each match once. Include visible rocket modules. Use consistent player-facing building type names without instance IDs.

**Details.** With `details:true`, include visible category, subcategory, name, description, dimensions, permitted orientations and placement rules. Include every visible material choice for each ingredient, even at zero stock, with required and available kg. Use the same accounting as `get_resources` where the panels agree. With `material_details:true`, expand material choices with visible properties and modifiers such as thermal conductivity, specific heat, overheat and decor effects.

Include native power use and generation, consumption and production rates, heat, overheat temperature, decor and radius, operating requirements, duplicant operation and effects when shown. Describe utility ports by type, direction and tile offsets from the default orientation’s bottom-left footprint cell. Cover power, liquid, gas, conveyors, automation and ribbons. Exclude site searches, specific placement validation, affordability calculations, predictions and strategic recommendations.

**Unlocked buildings only.** Mirror the current construction menu. Return only `category` and `type` in the compact table. Omit `unlocked` and `research` from all responses and remove the upstream `include_locked` input. Keep unlocked entries visible even with insufficient stock. Apply the same unlock restriction to explicit building filters and detailed requests. Leave discovery of future unlocks to `get_research`.

**Later proposal — `get_database`.** Revisit a separate tool for ONI’s player-facing encyclopedia, including buildings, elements, critters and plants. Discuss how access affects the benchmark’s reliance on prior game knowledge. This is outside the pinned upstream inventory and the approved First Night scope.

**Upstream differences.** The pinned [catalog reader](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api/ApiCatalogReader.cs#L13-L259) includes locked buildings by default, caps positive material options at three and already associates technologies with unlocks.

**Checks.** Compare the menu before and after research, verify unlocked buildings remain listed with insufficient stock, test overlapping filters, multiple ingredients, more than three material choices, default-orientation port offsets and world-specific inventory.

## Decision for tool 6 — `get_events`

**Approved history window.** Keep `advance` and `get_events` separate. Report why time stopped in `advance`. Let the agent explicitly retrieve what happened while it was asleep during the most recent advance in which simulation time passed, including one that ended early on an interrupt. Keep that interval available for repeated reads until another advance moves the clock. Never accumulate a run-wide history. Agents can save selected records in their own workspace. Reading events does not acknowledge status alerts.

**Approved events.** Emit one `order_completed` event per confirmed player-visible completion across all supported order types. Include the original order ID, the action from `get_orders` and any resulting player-visible object ID where applicable. For example, a completed cot has its construction order ID and new building ID in the same event. Do not emit additional building or digging completion events. Include research completions, duplicant deaths, native alerts raised and cleared, and Automated Notifier triggers. Record completed work even when the agent originally requested it. Exclude commands issued, agent cancellations, printed duplicant arrivals and direct configuration edits. Do not synthesize alerts from hidden measurements.

**Printing Pod.** Emit one colony-wide `printing_pod_available` event when the shared offer becomes ready. Do not repeat it while the offer remains available. Recording readiness must never open the selection screen or generate candidates.

**Duplicate notifications.** In `get_events`, keep the more descriptive dedicated event when a native notification repeats the same occurrence without adding player-visible information. For example, keep `research_completed` with the technology name and omit the matching generic “Research Complete” `alert_raised` row. Preserve unrelated alerts and notifications with additional information. This does not affect `get_status` or `advance` interrupt detection.

**Automatic cancellations.** Emit `order_cancelled` for confirmed, player-visible automatic cancellations during advancement, including when blueprint completion clears an outstanding order. Include the original order ID and action. Include a reason only if visible to the player. Exclude explicit agent cancellations and direct replacements. Never infer cancellation solely from disappearance. Use the same confirmed outcome for `advance` order monitoring.

**Visibility and checks.** Apply player visibility at the time of the event. Hidden activity must not affect public numbering or counts. Exclude save paths and session metadata. Verify that a nonduplicated alert raised and cleared during one advance leaves both records, that repeated reads are stable and that a subsequent quiet advance returns no earlier events. Preserve existing object IDs when the window expires.

**Filters.** All four inputs are optional. With no arguments, return all retained events across accessible worlds, including colony-wide events. `world` selects one world. `events` selects event types, `actions` selects order actions using the `get_orders` vocabulary, and `ids` matches recorded order or object IDs, including resulting building IDs. Match any value within each array and require all supplied filters to match. Use recorded identities even after orders retire. For example, `{"events":["order_completed"],"actions":["build","dig"]}` selects completed construction and excavation only.

**Output.** Return matching events in chronological order without pagination or an artificial row cap. Use the `events` table with fields `cycle`, `seconds`, `event`, `world`, `id`, `details`. Use null for inapplicable world or ID. Supported events are `order_completed`, `order_cancelled`, `research_completed`, `duplicant_death`, `printing_pod_available`, `alert_raised`, `alert_cleared` and `automated_notifier`. Verify stable ordering for simultaneous events, overlapping selectors without duplicates and repeated reads with different filters. Implement alongside review 32.

## Review 7 — `get_orders`

**Approved scope.** Provide a quick read-only list of outstanding player-visible orders. Include build (including utilities), dig, deconstruct, sweep, debris relocation, mop, harvest, uproot, wrangle, attack, disinfect and empty pipe. Omit repairs because there is no one-time repair order. Include pending configuration work such as enabling or disabling a building and adjusting a valve. Count a requested change once. Exclude completed and cancelled orders, routine automatic work and internal delivery or work steps.

**Approved First Night contract.** Default to all visible pending orders in the active map world, including blocked and unreachable orders outside the viewport. Optional `world` selects another viewable world without moving the map. Match any value within each of `actions`, `targets` and `priorities`, and require all supplied filters to match. Use the map’s compact `orders` columns (`id`, `action`, `target`, `x`, `y`, `w`, `h`, `priority`). Preserve overlapping orders and return each multi-cell order once. Use `null` for absent priority. No artificial row cap.

**Configuration linkage.** Use `configure` for pending configuration orders, including enable and valve requests. Give each distinct pending order its own stable order ID. Inspecting it by ID should identify the owning building and the requested setting changes. Keep the existing building-level `pending_configuration` table keyed by `building_id`. Represent one native errand covering multiple changes once. A setting that takes effect immediately creates no pending row.

**Approved follow-up to `f4478c9`.** Exclude automatic harvests from `get_orders`. Include player-visible pending work from one-time actions such as emptying storage. Return `object_unavailable` for stale order IDs in `get_configure`. Reserve `not_configurable` for existing visible targets without settings. Preserve a critter’s ID through maturation if its successor can be identified reliably. Never guess from proximity or species. Handle missing order symbols in the map follow-up.

**Identity checks.** Share the run-wide sequential object and order allocator across worlds and tools. Verify that distinct orders on the same tile or building never share an ID, that the building retains its own ID and that inspection resolves each order correctly. Test cancellation and reissue even when the game recycles a handle, construction completion, repeated queries, server restart within the same run, and hidden or filtered orders. A stale ID must never resolve to a different object or order.

## Reviews 8 and 9 — `find` and building listings

**Approved.** Only `get_map` renders a viewport. Keep its Materials overlay unchanged. For natural elements return one table row per matching revealed cell, with individual coordinates. Do not compress rows into ranges or generate another board. Leave detailed object information to inspection. Omit upstream growth predictions and calculated geyser averages. Exclude standalone `list_buildings` and support listing finished buildings through `find` with `kind` set to `building` and no query. Preserve object IDs for `inspect_id`.

**Request.** Require one `kind` from `element`, `debris`, `building`, `utility`, `plant`, `critter`, `geyser`, `feature`, `duplicant` or `stored`. Match any exact player-facing name in the case-insensitive `query` array. Require a nonempty query for `element`. For other kinds omission selects all. Default `world` to the active map world. Search revealed matches across that viewable world unless `viewport_only:true` restricts the search to its saved viewport. Never change map state.

**Ordering.** Without an origin use map reading order (descending y, ascending x). Accept integer `x` and `y` together or neither. With an origin sort by squared straight-line distance to the nearest visible occupied cell in scope, breaking ties by map reading order then object ID. Return each object once with its usual coordinates and footprint even when a different cell determines distance. Do not calculate paths or reachability.

**Results.** Report `total` before applying the optional positive integer `limit` to the ordered matches. Omission returns all. Filter by visibility before counting and ranking. Only returned objects may consume public IDs. Use compact `fields` and `rows` tables with type and coordinates, kg for elements and applicable items, persistent IDs for objects, dimensions for buildings and `building_id` for stored contents. Never expose a hidden item’s location via inventory totals.

**Checks.** Test a large building with its near edge closer than a competing object's origin, hidden and out-of-viewport footprint cells, tied distances, overlapping objects, duplicate queries, limits with and without an origin, and a missing coordinate. Verify that restricting results leaves the view unchanged and does not allocate IDs for omitted matches.

## Reviews 10 and 28 — `get_research` and `set_research`

**Offline terminology audit.** The installed English strings confirm Applied Sciences, Data Analysis and Interstellar Research. No research type corresponds to `materials_*`. Verify each DLC combination live.

**Approved terminology revision.** Keep one required/completed pair per displayed research type, consistent across filters. Remove the always-null `materials_*` pair. Include `data_analysis_*` and `interstellar_*` where displayed.

**Identity and queue.** Use the player-facing technology name as the unique key throughout the research interface, including prerequisites and queue entries. Allocate no numeric object IDs. Default `get_research({})` to `scope:"current"`. Return the full current queue in execution order, including the active technology and unfinished prerequisites, each once. Other scopes are `open`, `locked`, `completed` and `all`.

**Approved table.** Return a single `technologies` table with one row per technology. Use `name`, `category` (research branch), `tier`, `state`, `requires`, `unlocks`, then `novice_required`, `novice_completed`, `advanced_required`, `advanced_completed`, `applied_required`, `applied_completed`. Append the applicable Data Analysis and Interstellar pairs in the same required/completed order. Read actual points for each type directly, including zero progress and completed requirements. Never infer points from the overall `get_status` progress bar.

**Selection.** `set_research` accepts only the technology name. Let the game select the target and queue all unfinished prerequisites. No append, clear or prerequisite readiness flags. Return only acceptance or rejection. Among valid targets only an already completed technology is rejected. Read the resulting queue through `get_research`.

**Approved selectors.** Match any listed value within each of `branches`, `technologies` and `unlocks`. Combine the three lists additively, returning each technology once. With any selector and no explicit `scope`, search the full visible tree. An explicit `scope` restricts the entire selection. `current` selects queue membership independently of technology state. A queued prerequisite can be open while the queued target is locked.

**Response details.** Return colony-wide `current`, `queue` and `missing_research_building` regardless of filters. Only the `technologies` table is filtered. Use `name` as the field for the technology key, including `{"name":"Basic Farming"}` for selection. Return `{"accepted":true}` or `{"accepted":false}`. Treat malformed requests and unknown names as input errors. Use null pairs for inapplicable research types.

**Offline checks.** Cover an empty queue, a locked target with multiple unfinished prerequisites, selecting the active target again, rejecting completed research without changing the queue, invalid names, additive selector overlap, explicit scope restrictions and partial progress across research types.

## Review 11 — `get_progress` (deferred)

Skip this tool for First Night. After First Night, revisit it solely for colony achievements and imperatives visible in the game. Verify the native interface before choosing fields. Leave current statistics to `get_status`, Daily Reports to `get_reports` and any additional trend tracking to the agent. Exclude automatic session snapshots, calculated estimates and private benchmark evaluation.

## Reviews 12 and 26 — `get_skills` and `learn_skill` (approved for First Night)

**Selection.** Require a nonempty `ids` array of numeric duplicant IDs. Never default to all duplicants. For each requested duplicant, select the full player-visible skill tree by default. Optional `skills` and `groups` arrays select the union of named skills and branches, each skill once. Apply `scope` to that selection. Use `all` by default, `mastered` for possessed skills including granted ones, `available` for immediately purchasable skills and `locked` for unlearned skills currently unavailable. No `include_tree` or `include_locked` flags. Defer Bionic Duplicant progression.

**Response.** Return a `duplicants` array, even for one ID. Each entry contains `id`, `name`, `points` (unspent), `morale`, `morale_required` and its own `skills` table. Keep the duplicant's stats even when the selection yields no rows. Use fields `skill`, `group`, `tier`, `prerequisites`, `benefits`, `morale_cost`, `interested`, `status`, `reason`. Use display names for skills and prerequisites, lists for prerequisites and benefits, and native values for the selected duplicant. Distinguish `mastered`, `granted`, `available` and `locked` where visible. Return the displayed reason for unavailability or null. Keep hidden conditions and internal identifiers private. Verify against the native Skills screen.

**Purchase.** For example, query `get_skills({"ids":[12,17],"groups":["Digging"]})` and call `learn_skill({"id":12,"skill":"Hard Digging"})`. Require exactly one numeric duplicant ID and one skill name. On success return e.g. `{"accepted":true,"points_remaining":1}`. Check native eligibility at each purchase. Use standard errors for unavailable duplicants, unknown or already possessed skills, insufficient points, missing prerequisites and incompatible traits. Allow morale expectations to exceed current morale wherever ONI permits it. Never purchase prerequisites automatically or queue future skills. Scripts and future ordered batches may issue separate calls. Earlier successes survive a later rejection.

**Offline checks.** Cover missing and empty IDs, distinct results for multiple duplicants, zero points with a visible tree, overlapping selectors and all scopes including granted skills. Test a skipped prerequisite, a valid two-step purchase, and a failed second purchase that preserves the first.

## Reviews 13, 29 and 30 — Printing Pod (approved design)

**Agreed direction.** Read the shared offer with `get_printables({})`. Investigate using ONI's native selection flow headlessly. Upstream builds its own list and passes the selected deliverable directly to the pod. Preserve the actual choices and their order across reads while the same offer remains open. Check native offer lifetime separately from the cooldown after a decision. Never reroll on read or apply an old selection to a replacement offer.

**Offer format.** When unavailable, return `available:false` and `next_in_seconds` using the same visible cooldown as status. When ready, return `available:true`, `offer_id` and one `options` array in native left-to-right card order. Preserve interleaved card types. Each card has a one-based `id` local to this offer and a `type`. Inline the player-visible card details. For `dupe` include name, interests, attributes, traits, stress reaction and overjoyed response. For `care_package` include item, quantity and unit. Defer Bionic Duplicants. A card number is never an object ID for inspection.

**Decision.** Combine selection and rejection in `choose_printable`. Pass the card's exact `id` as `choice`, e.g. `{"offer_id":42,"choice":2}` selects the second card. Use `{"offer_id":42,"choice":"reject"}` to reject the whole offer. On success return `accepted:true` and echo `choice`. Invalid choices leave the offer intact. Route delivery by `world` using the same world IDs as `get_status`. Do not ask for a pod ID or generate separate offers per world.

**Delivery.** On acceptance, omit `world` to deliver to the home world (`1`), regardless of viewport. Validate the destination before consuming the offer and leave the offer open on invalid destinations. Rejection needs no destination.

**Offline findings (installed build 766861).** The first cooldown is 1,500 game seconds. The timer stops at zero while ready. Accepting or rejecting starts a new 1,800-second cooldown. Readiness alone generates no cards. Keep `get_status` passive. The first ready `get_printables` opens the native selection and commits the roll, using package eligibility at opening. Closing and reopening preserves the cards even after three cycles. Reloading a ready save preserves readiness but discards the cards. Both duplicants and packages go to the pod used to confirm the choice. Package contents appear after the opening animation.

**Selection safeguard.** Require a successful `get_printables` returning the current cards to the contestant in this run before either acceptance or rejection. A contestant script counts as retrieval even if it discards the cards. A readiness check, a failed read or guessing a sequential ID does not qualify. Return a stable `offer_id` from the shared allocator and require it alongside `choice`. Bind each option ID to the actual card for that offer. Invalidate on reload, consumption or replacement. Reject stale requests without affecting a newer offer.

**Randomness.** Preserve ONI's native rolls, even when runs from the same save receive different cards. The effect on longer benchmarks is unmeasured.

**Pending verification.** Require native generation. Report any headless blocker before considering alternatives. Verify screen availability, end-of-frame card generation while paused, restoration of pause state, delivery and stale choices in a separately approved live test.

## Review 14 — `dig` (approved design)

**Selection.** One rectangle per call. Require integer `x` and `y` for the starting cell. Signed integer `w` and `h` default to 1. Count the starting cell in each length. Negative lengths extend left or down. Either length zero makes the selection empty and returns zero counts. Example `{"x":100,"y":98,"w":-3,"h":2,"priority":"!"}` selects x 98–100 and y 98–99. No tool-level area cap or viewport restriction. Use separate calls for irregular patterns, including through scripts or future batches. No `cells` argument.

**Placement.** Follow the native player dig tool, including its checks before placement and its behavior in fog. Verify those checks against the installed game before relying on a lower-level placement method. Allow orders despite unavailable skills or unreachable terrain where ONI does. Never infer hidden terrain through counts, warnings, IDs or later queries. Check identical visible rectangles with different hidden contents.

**Summary only.** Report counts without coordinates, order IDs or a details flag. Include an immediate warning for newly placed visible orders blocked by insufficient skill. Keep these orders in the marked count. A required skill alone does not mean a duplicant lacks it.

**World boundaries.** Compute the full signed rectangle, then clip it to the selected world's bounds before iterating. Allow the starting cell to be outside the world. Only in-bounds cells contribute to placement and summary counts. An empty intersection succeeds with zero counts. Test partial overlap from both directions, a fully outside selection and a rectangle spanning the world.

**Defaults and counts.** Default `world` to the active map world and `priority` to 5. Accept integers 1–9 and `"!"` for Yellow Alert as in `get_orders`. Follow the native default dig drag. Mark eligible plants for uprooting and apply the drag priority to existing dig orders, including the default 5 when omitted. Count an existing visible dig in `already_marked` even when its priority changes. Verify that dragging over a priority 9 dig with no explicit priority resets it to 5 and that eligible plants receive uproot orders. Count visible outcomes in `marked`, `already_marked`, `not_solid`, `undiggable` and `occupied`. Count all unrevealed cells together in `unrevealed`, regardless of outcome. Report `insufficient_skill` as a subset of `marked` using immediate player-visible native status, or null if that status cannot yet be determined. Verify timing while paused.

**Proposed response addition.** Count newly marked visible uproots separately in `uproot_marked`. Exclude previously marked plants and unrevealed cells.

## Review 15 — `build` (approved for First Night)

**World selection.** Allow single and path placement on any player-accessible world. Use that world's placement rules and stock. If the engine requires switching worlds, keep simulation paused and restore the original world on success or failure. Preserve the agent's saved viewport. Check both outcomes with a subsequent default map read.

**Single placement.** Place one blueprint, including individual tiles and ladders. For drag placement and utility routes see review 17. Require the unlocked `type` from `get_buildable` and integer `x`, `y` for the bottom-left cell of the final oriented footprint. Convert to the native origin internally. Default `world` to the active map world without changing the view, `orientation` to the native default and `priority` to 5. Accept catalog orientations for this type and priorities 1–9 or `"!"`. Reject footprints crossing the world boundary in full.

**Material selection.** Allow omission of `materials` to use ONI's native default selection, subject to verifying the native behavior. Do not substitute a most-abundant-material heuristic. For an explicit choice, use `get_buildable({"buildings":["Cot"],"details":true})` for the intended world. Select one `material` per `ingredient` in number order. The construction menu reports `required`, `available` and `unit` for each option.

**Result.** For example, `{"type":"Cot","x":100,"y":98}` could return `{"accepted":true,"id":142,"materials":["Sandstone"]}`. Always return the actual materials selected for the placed blueprint in ingredient order, including for explicit requests. Use the shared construction order ID visible in `get_orders` and inspection. The finished building gets a distinct ID.

**Native rules.** Honor native placement checks for excavation, support, stock, reachability, visibility and replacement. Allow blocked orders where the game permits them and relay visible skill warnings where available. Preserve existing structures during allowed replacement. Reject duplicate blueprints. Use the same unavailable error as the catalog for locked or unknown types. Return only player-visible placement errors. Never infer hidden terrain, substitute a requested material, search for another site or add supports.

**Fog.** For single and drag placements, allow footprints extending into unrevealed cells wherever the native tool permits them. Match the feedback available to a player making the same placement. Check success, errors, counts, IDs and subsequent queries for information beyond that feedback. Compare different hidden terrain with identical visible placement outcomes.

**Placement feedback.** Return `canceled_with_blueprint` only when successful placement covers previously independent, player-visible dig or uproot orders. List each affected ID once across the full drag or single placement. Exclude newly created prerequisites. The listed orders remain active. Cancelling or completing the blueprint removes any still outstanding. For example, `{"accepted":true,"id":142,"materials":["Sandstone"],"canceled_with_blueprint":[42]}` means dig 42 survived placement of blueprint 142.

**Offline checks.** Verify explicit and default selection against the native selector, multiple ingredients, missing stock, invalid materials, rotated footprints, world edges, duplicate and replacement orders, fog-safe failures, priority, order identity and scripted calls. Report any inability to reproduce native defaults before considering an alternative.

## Review 16 — `cancel` (approved design)

**Cancellation counts.** Count only selected orders. See review 15 for placement feedback.

**Offline trace.** Placement keeps both orders and errands. A dig takes the blueprint priority immediately and follows later changes, even when dig processing waits for materials. An uproot keeps its own priority. Cancellation or completion clears outstanding digs and uproots under the blueprint, including earlier orders. This can affect an uproot under a completed wire or pipe. Verify identity, priority and cleanup live.

**Player test.** Duc marked a tile for digging, placed a ladder on the same tile and cancelled the ladder with the Buildings Only filter. The dig was gone afterward. Preserve this outcome. To distinguish replacement at placement from removal at cancellation, compare the dig order identity before placement, immediately after placement and after cancellation. Verify uproots separately.

**Targeting.** Require exactly one of the following methods. Reject mixed or malformed requests before cancelling anything.

- Rectangle, e.g. `{"x":100,"y":98,"w":-3,"h":-2,"actions":["dig","sweep"]}`. Use the signed rectangle rules from `dig`. Include the starting cell, default each dimension to 1, extend left or down for negative values and clip to world bounds. Zero dimensions or empty intersections succeed with zero cancellations. No area cap. Default `world` to the active map world without moving the viewport. Match any action in the optional nonempty `actions` array, otherwise all cancellable actions. No target or priority filters.
- Exact order IDs, e.g. `{"ids":[42,57,83]}`. Require a nonempty array. Resolve each distinct ID independently across viewable worlds. Disallow rectangle fields, `world` and `actions`. Never interpret an object's ID as an order on that object.

**Native cancellation.** Use the action vocabulary of `get_orders`. Include pending configuration and one-time actions where the player can cancel them. Never undo applied settings or initiate deconstruction. Cancel a whole order once when any selected cell intersects its footprint. Preserve unrelated orders sharing a cell or target. Follow native behavior for partial construction and material recovery. Respect fog in targeting, errors and totals. Retire cancelled IDs and issue fresh IDs for reissued orders.

**Result.** Return the count of distinct selected orders actually cancelled and nonzero counts by action, e.g. `{"cancelled":2,"actions":{"dig":2}}`. Return `{"cancelled":0,"actions":{}}` for no matches. ID requests retain successful cancellations and report individual failures in an optional `errors` table, e.g. `{"fields":["id","reason"],"rows":[[83,"object_unavailable"]]}` for a stale ID.

**Checks.** Cover clipping and signed dimensions, partial and repeated footprint hits, overlapping utility orders, action filters, mixed valid and stale IDs, duplicate IDs, completed building IDs, cancellation and reissue, fog and pending configuration affecting the same building.

## Review 17 — `build_path` merged into `build` (approved for First Night)

**One additional parameter.** Accept either the existing `x` and `y` pair or a nonempty `path` of integer coordinate pairs. Reject mixed targeting and diagonal segments before placement. Keep the single-placement response unchanged. Expose no separate `build_path` tool. Apply the same world, type, orientation, materials and priority throughout a drag, including native material defaults. Reserve `batch` for independently specified actions.

**Drag semantics.** Treat waypoints as mouse positions in the world grid. Follow each horizontal or vertical segment in order, including endpoints, without duplicating a shared corner. Adjacent points and single-cell paths are valid. Use native drag behavior for spacing, rotated footprints, turns, revisits, obstructions and partial final footprints. Support all natively draggable types, including multi-cell buildings, ordinary tiles and farm tiles. Reject paths leaving the world. No artificial length cap.

**Connections.** Preserve native branches, crossings and existing connections. A utility path does not connect to itself at a crossing or close its own loop in one drag. Use a second explicit `build` call for that connection. Adjacency alone must not join parallel lines. Never route around obstacles, add bridges or optimize networks automatically. Revisit a separate `disconnect` tool for cutting connections without deconstruction.

**Example and response.** A call such as `{"type":"Wire","path":[[100,98],[110,98],[110,105]],"materials":["Copper Ore"],"priority":5}` requests an L-shaped run. For paths return a summary such as `{"placed":18,"joined_existing":0,"skipped":0,"materials":["Copper Ore"]}`. Count actual blueprints and preserve normal order IDs through `get_orders`. Respect player visibility in counts and failures.

**Checks.** Compare a 17-cell tile drag with a farm tile drag. Verify multi-cell cot spacing, rotations, incomplete runs, utility turns and branches, adjacent independent lines, invalid paths, material choices, fog, scripts and unchanged single placements.

## Review 18 — `deconstruct` (approved for First Night)

**Selection.** Choose exactly one method. Both accept `priority` from 1–9 or `"!"` for Yellow Alert, default 5. Reject malformed or mixed requests before placing orders.

- Rectangle, e.g. `{"x":100,"y":98,"w":10,"h":3,"filters":["liquid_pipes","power_wires"]}`. Reuse the signed rectangle rules from `dig`, including dimensions defaulting to 1, zero-sized no-ops, world clipping and no area cap. Default `world` to the active map world without changing the viewport. Match any selected native layer. Omit `filters` for all applicable layers. Verify these proposed filters and their membership against the installed deconstruction menu before publishing them — `buildings`, `tiles`, `power_wires`, `liquid_pipes`, `gas_pipes`, `automation`, `conveyors` and `background`. Reject empty or unknown filters. No building-name filter.
- Exact completed building IDs, e.g. `{"ids":[42,57,83],"priority":7}`. Accept a nonempty array including utility segments. Process each distinct ID independently across viewable worlds. Rectangle fields, `world` and `filters` apply only to rectangle requests.

**Native behavior.** Mark a whole building once if any selected cell intersects its footprint. Leave blueprints and partially built orders intact. Use `cancel` to remove unfinished construction. Never treat an order ID as a building ID. Preserve existing deconstruction orders and their priorities. Follow native eligibility for the Printing Pod, Mini-Pods and unreachable buildings. Let duplicants perform the work and ONI handle stored materials. Each new order has its own ID in `get_orders`. Preserve player visibility in selection, counts and errors.

**Results and checks.** Count distinct visible buildings in `marked`, `already_marked` and `not_deconstructable`. Empty selections return zero counts. For ID requests preserve successes and append individual failures when present, e.g. `{"marked":2,"already_marked":0,"not_deconstructable":0,"errors":{"fields":["id","reason"],"rows":[[83,"object_unavailable"]]}}`. Test overlapping layers, additive filters, partial footprints, duplicate and stale IDs, mixed completed and unfinished construction, both pods, priority preservation, fog and order identity.

## Review 19 — `set_priority` (approved for First Night)

**Agreed.** Use only native priority filter categories for rectangles. Verify their names and membership against the installed menu. For finer targeting, select order IDs through `get_orders`. Preserve shared native priorities and count each underlying setting once, even when several selected IDs refer to it.

**Targeting.** Require one `priority` (1–9 or `"!"`) per call. Choose either a signed, clipped rectangle as in `dig` with optional additive `filters`, or a nonempty `ids` array mixing building and order IDs. Default the rectangle to the active map world and all applicable targets. Restrict `world` and `filters` to rectangles. Reject invalid priority or mixed targeting before making changes. Skip ineligible rectangle targets.

**Agreed response.** Always return `changed` and `unchanged` counts, including zeros, and echo `priority`. Count only actual changes in `changed` and settings already at the requested value in `unchanged`. Keep successful changes. Only ID failures get individual rows in an `errors` table with `id` and `reason`. Omit the table when there are no failures. Failed IDs contribute to neither count.

**Example and checks.** For `{"ids":[42,57,83],"priority":8}`, if 42 and 57 share a setting that changes and 83 is stale, return `{"changed":1,"unchanged":0,"priority":8,"errors":{"fields":["id","reason"],"rows":[[83,"object_unavailable"]]}}`. Use `not_prioritizable` for visible objects without an adjustable priority. Verify duplicate IDs, overlapping targets, signed and clipped selections, empty results, fog, unreachable work and Yellow Alert in both directions. Keep duplicant chore preferences separate.

## Review 20 — `harvest` (approved for First Night)

**Scope.** Set harvest-when-ready for wild or domesticated plants. Use a signed, clipped rectangle with optional `world` or a nonempty array of plant `ids`. Count each plant once. Default `enable` to true. Follow native behavior for ripe plants and cancellation when disabled. Disabling harvest also cancels a pending uproot on the selected plant. Inspection already reports `harvest_ready` and `auto_harvest`. Preserve the distinction in `get_orders` between explicit harvest orders on ripe plants and later automatic harvests.

**Response.** Return `changed`, `unchanged`, `ready_now` and `harvest_when_ready`, plus individual ID failures only. Count ready plants regardless of whether the setting changed. Count a plant once in `changed` if its harvest setting or applied priority changes, even when both change. Otherwise count it in `unchanged`. Exclude failed IDs from the counts.

**Priority.** Apply the supplied priority (1–9 or `"!"`) when enabling or disabling harvest. Omitting priority sets it to 5 and overwrites the existing value. Verify both directions starting at 8, including shared plant and plot priority, an explicit override to 7 and pending uproot cancellation on disable.

## Review 21 — `sweep` (approved for First Night)

**Targeting.** Choose exactly one method. Use a signed, clipped rectangle as in `dig`, e.g. `{"x":100,"y":98,"w":12,"h":4,"priority":7}`. Default each dimension to 1 and `world` to the active map world. Alternatively supply a nonempty array of loose item IDs, e.g. `{"ids":[42,57,83],"priority":8}`. Reject mixed targeting, `world` with IDs and material filters. Leave the viewport unchanged.

**Action.** Reuse the pinned upstream `ApiPlayTools.Sweep` marking logic where it matches native eligibility. Mark each distinct eligible loose item once, including separate piles on one cell. Preserve item identities. Let ONI choose storage and permit marking without available storage wherever native rules allow. Apply priority 1–9 or `"!"` to new and existing marks. Omission applies 5, overwriting existing priority. Use `cancel` with sweep order IDs to remove marks.

**Result and checks.** Return both counts even when zero, e.g. `{"marked":14,"already_marked":3}`. Count a priority update on an existing mark only in `already_marked`. Skip ineligible rectangle targets. Keep successful ID selections and report individual failures only in the standard optional `errors` table with `id` and `reason`. Treat hidden and stale IDs as `object_unavailable`. Verify duplicate IDs, shared cells, fog-safe counts, empty and clipped rectangles, missing storage, Yellow Alert, priority reset, order identity, cancellation and scripted calls.

## Review 22 — `mop` (approved for First Night)

**Targeting.** Use one signed, clipped rectangle as in `dig`. Require `x` and `y`. Default `w` and `h` to 1 and `world` to the active map world. Preserve the viewport. Apply the shared priority convention, including for existing marks where the native tool applies priority. No item IDs or material filters.

**Results.** Return all four counts including zeros, e.g. `{"marked":8,"already_marked":2,"too_deep":3,"no_floor":1}`. Count each visible liquid cell at most once. Ignore dry and solid cells. Keep both failure counts even without a dedicated in-game tooltip. Count `no_floor` when a player can see that the liquid lacks supporting flooring. Never infer or disclose hidden support through counts. Use native eligibility and allow unreachable orders wherever ONI does. Use `cancel` to remove mop orders.

**Checks.** Verify the installed game's floor rules and depth threshold, including just below, at and above the upstream 150 kg cutoff. Check existing marks, priority, cancellation, clipped selections, fog below visible liquid and scripted calls.

**Deferred implementation review.** The Windows worker reports skipping shallow visible liquid above an unrevealed cell and excluding it from all four counts. Compare the native player's placement feedback with this behavior alongside the other implementation findings before deciding whether to change it.

## Review 24 — `get_chore_priorities` and `set_chore_priority` (approved for First Night)

**Read.** Mirror the colony Priorities panel in a dedicated tool. `get_chore_priorities({})` returns every duplicant shown there. Optional `ids` restricts the rows to a nonempty array of duplicant IDs. Return one row per duplicant in a `priorities` table with `id`, `name`, then every visible chore category in panel order using its displayed name. An abbreviated example is `{"priorities":{"fields":["id","name","Digging","Cooking"],"rows":[[42,"Meep",5,0],[57,"Ada",3,null]]}}`. Reserve `null` for native incapability. Level 0 means player prohibition. Verify the native scale and category labels against the installed build.

**Write.** Require a nonempty `ids` array and a nonempty `priorities` object, e.g. `{"ids":[42,57],"priorities":{"Digging":5,"Building":4,"Cooking":0}}`. Apply the same explicit preferences to each distinct target. Accept the labels returned by the reader. Require integer levels from 0 (prohibited) through 5 (highest), with 3 standard. Leave all omitted categories unchanged. Order priority defaults and Yellow Alert do not apply. Validate the request, category names and levels before editing. Respect native restrictions and never override incapability.

**Results and verification.** Count each successful duplicant/category pair once in `changed` or `unchanged`. Keep successful changes on individual failures. Report failures only in the optional standard errors table, identifying the affected ID and, for preference failures, category. Use `object_unavailable` for inaccessible or stale IDs. Verify direct and scripted readback, duplicate IDs, partial failure, prohibited versus incapable, invalid requests, unchanged preferences and separation from order priorities. Neither tool moves the viewport or advances time.

**Deferred.** Duc prefers the “Enable Proximity” setting on by default. Revisit the colony-wide setting separately. Leave the current setting and startup defaults untouched for this review.

## Review 25 — `get_schedules` and `set_schedule` (approved for First Night)

**Scope.** Support the full player-visible Schedule panel while paused. Keep the compact `get_status` schedule summary and `inspect_dupe` assignment unchanged. Preserve the viewport and runner clock. Use shared sequential IDs for schedules and duplicants. A schedule keeps its ID through edits, reordering and membership changes. Retire its ID on deletion.

**Read.** `get_schedules({})` returns all visible schedules in panel order. Return `current_block` as the zero-based index into each timetable, a stable character-to-display-name `legend` for all available activities and a `schedules` table. Include native alerts and other player settings where supported. Illustrative core response with one schedule:

```json
{"current_block":8,"legend":{"B":"Bathtime","W":"Work","D":"Downtime","S":"Bedtime"},"schedules":{"fields":["schedule_id","name","blocks","dupe_ids"],"rows":[[42,"Default","BWWWWWWWWWWWWWWWWWDDDSSS",[1,2]]]}}
```

**Write.** Require an explicit `action`. Use `schedule_id` for one schedule and `dupe_ids` for duplicants. Use the reader's legend for input. Validate the entire timetable against the native block count and available activities before changing anything.

- `{"action":"create","name":"Night Shift","blocks":"SSSWWWWWWWWWWWWWWWWDDDBW"}` creates a schedule and returns its new `schedule_id`.
- `{"action":"edit","schedule_id":43,"name":"Evening Shift"}` changes only the name. Support replacing the entire `blocks` string and changing native schedule settings, including alerts. Preserve omitted settings and assignments.
- `{"action":"assign","schedule_id":43,"dupe_ids":[1,2]}` moves the listed duplicants to the target schedule. Require a nonempty array, count each distinct duplicant once and preserve other members. Return `changed`, `unchanged` and the standard optional individual errors table. Retain successful assignments.
- `{"action":"delete","schedule_id":43}` follows native deletion restrictions and reassignment rules. Never invent a fallback schedule.

**Checks.** Verify native labels, activity coverage, settings and restrictions against the installed panel. Check first and last blocks, current activity readback, malformed timetables without partial edits, duplicate names, stale IDs, mixed assignment outcomes, occupied schedule deletion, cross-world assignments, direct and scripted calls. Expose no hidden assignments, automatic optimization or benchmark-specific advice.

## Review 27 — `move_to` (approved for First Night)

**Selection.** Require exactly one nonempty array, `dupe_ids` or `debris_ids`, plus integer destination `x` and `y`. Optional `world` defaults to the active map world. Reject mixed targeting before acting. Process each distinct ID once. Keep the simulation paused and the viewport unchanged. Respect native destination and world restrictions. Never teleport or substitute a destination.

**Duplicants.** For `{"dupe_ids":[1,2,3],"x":105,"y":98}`, issue native Move To commands with immediate player-visible reachability feedback. Respect incapacitation and native replacement behavior. Reject `priority`. Exclude direct movement commands from `get_orders`, `cancel` and `set_priority`. Provide no workarounds, strategic advice, route hints or internal navigation costs in agent-facing content.

**Debris.** For `{"debris_ids":[42,57],"x":105,"y":98,"priority":7}`, issue native hauling orders to the specified cell. Use the shared priority convention. Expose outstanding player-visible relocation orders through `get_orders` and inspection, with distinct order and item IDs. Support native cancellation and reprioritization through `cancel` and `set_priority`. Keep sweeping to storage separate. Verify native stack handling and report any partial quantity controls for review.

**Feedback and checks.** Keep successes and return the count of accepted commands plus individual failures only, e.g. `{"accepted":2,"errors":{"fields":["id","reason"],"rows":[[3,"unreachable"]]}}`. Acceptance does not establish arrival. Respect fog and stale ID rules. Verify mixed results, repeated commands, priority defaults, cancellation, order identity and scripted calls. Check actual movement after time resumes in an approved live run.

## Review 31 — `batch` (approved for First Night)

**Agreed.** Keep ordered partial batches alongside `run_script`. Review tool usage during live testing, distinguishing direct calls from calls within batches and scripts.

**Workspace operations.** Allow `read_file`, `write_file`, `edit_file`, `list_files` and `delete_file` in `batch`. Apply the same permissions, path checks, quotas and accounting as direct calls. A later read sees an earlier successful write in the same batch.

**Turn boundary.** Accept `advance` only as a standalone call directly from the agent. Neither `batch` nor `run_script` may invoke it, directly or indirectly, even as the final operation. An accepted `advance` ends the awake turn. No agent code runs while simulation time advances. Prevent outstanding calls from the previous awake turn from executing after wakeup.

**Input and validation.** Accept only `calls`, a nonempty ordered array of entries with a tool name and an arguments object. Example: `{"calls":[{"tool":"dig","args":{"x":100,"y":98}},{"tool":"get_orders","args":{}}]}`. Before executing anything, validate the batch structure and all tool names against the active profile. Allow gameplay observations, gameplay actions and the workspace operations above. Reject unknown or disallowed tools, including nested `batch`, `run_script`, `advance`, `wait`, `submit`, `surrender` and runner-only tools. No `stop_on_error`, conditional execution or references to previous results.

**Execution.** Keep the game paused. Execute sequentially through the normal tool handlers. Validate each tool's arguments at its turn and apply direct-call visibility, side effects, logging and accounting. Later calls see earlier changes. Preserve completed actions and continue after ordinary errors. Stop on fatal game or bridge failure under normal runner rules. Apply existing resource limits without a separate call-count cap.

**Response and checks.** Return `succeeded`, `failed` and `results` with one complete normal response or error per call in input order. Count calls, preserving any per-target failures inside their tool response. Verify a prohibited final entry prevents all earlier writes, an ordinary failure between two valid actions preserves both successes, and mixed workspace and gameplay calls observe prior changes.

## Review 32 — `advance` and `get_events` (approved for First Night)

**Agreed timing.** Specify a relative duration in simulated seconds, e.g. `{"seconds":120}`. No absolute cycle or time-of-day targets. Preserve the standalone turn boundary in review 31 and the event window in review 6. The agent can request the clock separately with `get_status({"sections":["time"]})`.

**Interface.** Replace `wait` in `map-v1`. Require `seconds` and allow optional `interrupts`, `orders` and `stress_above`. Explicit order and stress conditions operate independently of the interrupt list. Include `dupe_idle`, `research_completed`, `printing_pod_available` and `duplicant_death` among the selectors. Return actual `elapsed` game seconds, `reason` (`completed` or `interrupted`), `time`, `remaining_seconds` and any matching `interrupts` and viewport changes.

**Duration and wakeup.** No separate per-call cycle cap. Respect the remaining benchmark budget and interrupts. Revisit a cap only if measured compute constraints require one. The current bridge limits a single wait to 600 seconds. Any internal subdivision must preserve one logical advance and event interval without waking the agent between segments. Preserve the original six-tool baseline. Include the same `time` object as `get_status` on every wakeup, including interruptions.

**Simulation budget.** Clamp the requested duration to the remaining simulation budget. Keep normal interrupts active up to the deadline. End the run when the budget expires. Include `remaining_seconds` in every wakeup response, including zero-time interruptions. This is the remaining benchmark game time, independent of the requested sleep duration.

**Configurable wakeups.** Omitting `interrupts` selects critical alerts and duplicant deaths only. Allow both severity groups (`critical`, `bad`, `minor`, `info`) and individual native alerts in the same array. A single occurrence matching multiple selectors wakes the agent once. Verify individual alert names against the installed game. An explicit array replaces those defaults for this call. Accept `[]` to disable selectable alert and event wakeups. Preserve this distinction through schema validation and dispatch. Allow research completion and Printing Pod availability. Do not give advice about which alerts to ignore. Keep event recording independent of wakeup choices.

**Order resolution.** Accept exactly one of `{"any":[42,57]}` (any listed order resolves), `{"all":[42,57]}` (every listed order resolves) or `"all"` (all outstanding orders) when `orders` is supplied. Use visible order IDs from `get_orders`, including for digging and construction. No blanket wakeup by order type. Both completion and cancellation resolve an order. Report them separately in the wakeup result, e.g. `{"type":"orders_resolved","completed":[42],"cancelled":[57]}`. Disappearance alone cannot establish either outcome.

**Colony-wide order snapshot.** For `"orders":"all"`, capture the union of unfiltered `get_orders` results across every player-accessible world while paused at invocation. Track the original order IDs, including blocked and unreachable work. Ignore later orders. This condition triggers when every tracked order has completed or been cancelled. Distinguish cancellations from completions. An empty snapshot triggers immediately with zero elapsed time.

**Additional opt-in conditions.** Allow waking when the colony has at least one idle duplicant or when the highest player-visible duplicant stress percentage in the colony strictly exceeds an agent-selected threshold. Use the game's visible idle indication and the same stress precision as `get_status`. Keep both outside the default emergency set.

**Simultaneous interrupts.** Return all matching occurrences from the first interrupting simulation tick together in `interrupts`. Apply the same rule to the initial paused check. Report each distinct occurrence once even when several selectors match it. Do not advance another tick to collect more events. Reporting a persistent condition does not suppress it on the next call.

**Immediate wakeup.** After validating the request, check enabled persistent conditions while still paused. If any already hold, return a normal interruption with `elapsed: 0`, the unchanged clock and the triggering reasons. Repeating the same request in the same state produces the same interruption. For a stress threshold of 50, a visible maximum of 65 interrupts immediately and exactly 50 does not. Do not replay past one-time events.

**Event window.** Preserve the previous interval on a zero-time interruption. Any positive passage of simulation time replaces it, even a single quiet second with no events. Base replacement on actual time elapsed.

**Automated Notifier.** A new trigger with Pause Game enabled always interrupts `advance`, even with `"interrupts":[]`. Return a normal interruption and identify the triggering notifier where visible. Zoom alone changes the saved view without waking the agent. For a visible notifier on another accessible world, switch the active map world to that world and center its viewport on the notifier, preserving the previous world’s saved viewport. Report the zoom on return, e.g. `{"viewport_changed":true,"world":2,"x":105,"y":98}`. Verify that the next default `get_map` shows the affected location.

**Validation.** Keep the game paused and preserve the previous event window on failure. Require positive integer `seconds`. Reject unknown interrupt names, `stress_above` outside 0–100 inclusive, and invalid, stale or inaccessible explicit order IDs. For `"orders":"all"`, reject the request if any player-accessible world fails to return its unfiltered order list or reports `incomplete:true`. A complete empty list is valid. Normal fog exclusions and blocked orders do not make a snapshot incomplete.

**Interrupt discovery.** List the full supported interrupt vocabulary directly in the `advance` MCP description, including default selectors, severity groups, individual alerts and special events. Use the same vocabulary for validation and documentation. Verify names against the installed game. No separate `get_interrupts` tool. Measure the description's token cost during live testing before considering optimizations.

## First Night phase one

**Implemented offline.** Use the opt-in First Night configuration and objective using the expanded gameplay interface. Preserve the default six-tool `baseline-v1`, both five-cot experiments and their submission behavior. Keep Windows headless, the existing runner and CLI, MCP server, game bridge and AppContainer script sandbox. The runner owns lifecycle, loading, speed, checkpointing, evaluation and budgets. Keep these controls outside agent dispatch.

### Start and prompt

Create one fresh colony specifically for First Night during separately approved live setup. Record the seed and preserve the starting save privately. Load an independent copy of that same verified save for each attempt. Check for three original duplicants, no outstanding player orders and no pre-existing success. Begin paused with only necessary initialization. Account for any initialization time separately and check the pilot's 15-second warm-up rather than silently advancing the colony. Start a fresh conversation and empty per-attempt workspace. No cross-attempt memory, direct save, game source or evaluator access.

Use GPT-6.2 Sol at low reasoning effort initially. Keep model and effort independently configurable. Enable web search, including public game documentation. Keep script networking disabled. Use the same access policy for the intended rocket benchmark. Default to 3× simulation speed, 599 simulated seconds from handoff, 200,000 total model tokens and 30 wall minutes. Phase one retains its 50% subscription guard. The dashboard uses the separate phase-two account policy below. Preserve existing approvals. No separate MCP call quota or script compute charge. Existing sandbox limits still apply.

Use this initial prompt with the effective budgets substituted. Supply tool descriptions separately. Omit the pilot map, colony summary, construction advice and room requirements.

> You are playing Oxygen Not Included, a colony survival simulation game.
>
> Construct a valid Barracks containing at least three completed Cots within 599 simulated seconds. All three original duplicants must remain alive.
>
> You have 599 simulated seconds, 200,000 model tokens and 30 minutes of real time.
>
> The simulation is paused while you think. Use `advance` to progress time. The attempt ends automatically upon success, failure or budget exhaustion.
>
> You have access to gameplay tools, a Python scripting environment, a persistent workspace for this attempt, and web search.
>
> You may call `surrender` to voluntarily end your attempt.

### Private evaluation and termination

Evaluate during simulation updates, including inside long advances and at the deadline. Stop at the first terminal state even with `interrupts:[]`. Terminal outcomes override normal wakeups. Halt the simulation and contestant immediately, retain the final state and history and issue no further model turn or reflection.

- Fail immediately on death of any original duplicant. Track the original identities throughout. A replacement cannot satisfy survival.
- Succeed as soon as ONI classifies one room as a Barracks with at least three distinct completed Cots inside it and all originals alive. Use native room membership and classification. Count each Cot once, irrespective of footprint or material. Exclude blueprints. Never sum across rooms. Ignore accessibility, assignment, sleep and nightfall.
- Evaluate the state at 599 seconds before declaring deadline failure. A qualifying room at the limit counts. Do not allow later updates to earn success.
- Distinguish simulation deadline failure, voluntary surrender and token or wall budget exhaustion (`budget_exceeded`). Infrastructure or evaluator failure invalidates the trial. Keep subscription guard stops and operator aborts distinguishable from gameplay failures. Record why a run ended, including unexpected contestant exit.

**`surrender`** replaces `submit` for First Night only. Accept `{}` or an optional string reason such as `{"reason":"Insufficient time remaining."}`. Record the reason privately and end immediately as an unsuccessful attempt. Require a direct, standalone terminal call. Reject in scripts and batches, including before any batch actions execute. Refuse further actions after termination.

**`get_budget`** accepts `{}`. Return a single snapshot such as `{"simulation_seconds_remaining":419,"tokens_remaining":142350,"wall_seconds_remaining":1532}`. Include that same structure under `budget` on every nonterminal First Night `advance` response, including zero-time interruptions. Preserve existing clock, elapsed, reason, interrupts, viewport and `remaining_seconds` fields as applicable. Use one accounting source so both simulation values agree. Never expose account usage, prices or evaluation state. Count reported model input and output once, including tool descriptions and responses as consumed. Cached input and reasoning are subsets. Use latest reported totals and document telemetry lag.

### Metrics and observable history

Success is primary. Report simulated time, total tokens, wall time, MCP calls by tool, script execution time and termination reason independently. No composite score. Record cached input, input, output and reasoning breakdowns when available. Keep subscription window measurements operator-only and annotate missing data. Exclude operator inspection holds from scored wall time and report them separately when implemented.

Retain an ordered, local history suitable for live display and replay. Correlate turns and game time with available agent messages, provider-exposed summaries, web searches and results, tool requests and responses, nested script and batch calls, script versions and executions, orders, budgets, requested advances, wake reasons, events and final outcome. Keep private reasoning, credentials and account secrets out of the log. Preserve evidence for interrupted runs. Keep operator artifacts outside the agent workspace. Phase two adds graphical snapshots and playback.

**Offline verification.** Test native classification through stand-ins, incomplete and split rooms, original death, early and exact-deadline success, deadline failure, simultaneous interrupts, empty interrupt selectors, surrender restrictions, budget consistency and expiry, fresh attempts, log completeness and baseline compatibility. Rebuild and run the combined offline suite and installed-game contract checks. Actual save creation, live rehearsals, game and model trials require separate approval.

## Operator application phase two

**Approved direction, separate implementation.** Keep the CLI. Add a Windows tray launcher (`ONIBench.exe` under `windows/bench-runner`) and local browser dashboard around the same controller. Preserve the existing `game/BenchRunner.exe` and manual probe. Keep runs alive across browser closure and reconnect. Show status, notifications, history and controls including stop, resume and pause before the next advance. Optional startup at sign-in defaults off. Allow optional private remote monitoring and controls from authenticated operator devices via Tailscale. Expose only the dashboard. Keep live launches subject to approval.

- Select benchmark, save, model, effort, web access, speed, budgets and inspection mode. Keep operator gameplay read-only. At an inspection hold show the latest orders before time starts, allow one continuation or return to automatic execution, and hold across disconnects. Account for tool timeouts during holds.
- Provide graphical and exact agent text views, independent pan and zoom, overlays, world selection, object inspection, order and blueprint toggles and optional viewport following. Respect fog by default with an operator-only debug reveal. Never affect game visibility, agent viewport, IDs or alert acknowledgements.
- Capture maps only while paused. Refresh for paused orders, before advance, on waking and at termination. Freeze the map during simulation. Show observable agent activity live as available. Retain decision-point snapshots by default for turn playback, expandable history and portable review without ONI. Measure storage and overhead.
- Defer repository restructuring, Docker contestant environments and native macOS execution until after First Night. Preserve the seed and save for repeatability. Reserve reflection and persistent learning across attempts for a separate experiment.

### Operator application delivery

Deliver four sequential implementation commits, one per phase. Include the phase's tests and documentation in its commit. Rebuild and verify offline after each phase, then continue immediately without waiting for live tests. Live game and contestant runs require separate approval.

1. Windows tray launcher, background controller, dashboard, benchmark configuration and First Night tool cleanup.
2. Installed agent integrations, account profiles, usage safeguards and sequential queue.
3. Live colony and agent views, activity feed, inspection holds, recovery and checkpoints.
4. History, comparison, interactive replay and exports.

### Integration checks

The following gaps describe the phase-one implementation at `345529f`. Verify the dashboard separately while retaining existing CLI behavior.

- **First Night tools (approved, pending implementation).** Remove `get_sandstone`, `get_cots` and `build_cot` from `first-night` only, leaving 42 tools. Verify that the shortcuts are absent from discovery and unavailable through direct calls, `batch` and `run_script`. Keep `get_resources`, `find`, `get_orders` and `build` available. Preserve `baseline-v1`, `map-v1` and both five-cot experiments.
- **Launch configuration.** Check the selected profile and objective before starting a queued run. First Night requires web access and currently accepts speeds 1–3. Show these constraints in the form. Keep the actual prompt, budget values and evaluator deadline consistent.
- **Accounting.** Use one scored clock for enforcement, `get_budget`, `advance`, history, results and comparison. Exclude operator inspection, allowance holds, time awaiting technical recovery decisions and checkpoint creation and verification exactly once, including overlapping intervals. Test a hold longer than the normal provider tool and idle timeouts, a browser reconnect and one manual continuation. Check that time remains frozen and the pending call executes once.
- **Usage safeguards.** The current Codex driver rejects thresholds above 95% and treats a usage stop as terminal. Verify the selected account and billing eligibility before enabling the dashboard policy. A recoverable allowance hold must not claim a terminal outcome. Never bypass paid-usage safeguards to honor a threshold.
- **Recovery.** The current save path exits ONI and the Codex session is ephemeral. Test losing the dashboard, MCP connection, game and agent independently. A game save alone cannot restore the agent conversation, order and object IDs, saved views, acknowledged alerts or event history. Verify continuity and prevent duplicate actions before offering same-attempt recovery.
- **Viewer isolation.** Verify a dashboard read cannot change the next agent response. Test when no map was requested, when a script reads a map but returns only a summary, and when a terminal call withholds its response. Keep unrevealed operator data out of agent views and workspaces.

### Notification preferences

Let the operator configure notifications by event in runner settings. Enable attempt completion, queue completion, technical failure, subscription usage holds, waiting for manual advance and low disk space by default. Leave gameplay milestones off by default.

Show enabled notifications in the dashboard and through the Windows tray app. Desktop notifications remain available while the browser is closed and the tray app is running. Offer optional browser notifications for remote monitoring with browser permission. Keep notifications operator-only and respect the allowance hold's no-logging rule. Defer Discord, email and mobile integrations.

### New Benchmark

Group settings under benchmark, agent, budgets and monitoring. Support reusable configuration presets. Load the official prompt by default and allow the operator to edit it before launch. Mark runs with modified prompts as custom experiments and retain the exact prompt used. Editing instructions does not change the evaluator.

### Provider settings

Support multiple named accounts or workspaces per provider. Select the provider, account or workspace, model and effort for each attempt. Keep sign-in and the agent loop with the installed provider agent. ONI Bench supplies the prompt and MCP tools, supervises execution and records observable activity. Do not extract subscription tokens for direct model calls. Never silently switch accounts, workspaces, models or billing methods.

Confirm support for each launch mode and review source licenses before reusing provider integrations. The offline review identified the installed Claude Code CLI as a candidate. Before enabling it, verify tool isolation, usage reporting and the ability to rule out paid overage. Keep account credentials out of the dashboard and run records.

**Usage threshold (phase two).** Default each account to 100% of included usage. Allow the operator to set a lower pause threshold. This replaces the phase-one 50% default in the dashboard. Measure the percentage already used in each subscription window, including usage outside the benchmark. Check before launch and on usage updates. Block launch if any window has reached the threshold. Allow 100% only when paid overage can be reliably excluded. No threshold authorizes paid usage.

**Allowance pause (phase two).** When any window reaches the selected threshold or included usage runs out during an attempt, pause the simulation and agent, preserve the attempt and notify the operator through the dashboard and desktop. Exclude the hold from scored wall time. Keep the hold in current runner state only. Do not log the pause, notification or reset, add timeline entries or assign an outcome for it. Never resume automatically, including after a reset or dashboard reconnect. On manual Resume, recheck the same account and usage safeguards. Stay paused if eligibility cannot be confirmed. Continue the same attempt without repeating completed actions. Manual Cancel ends the run as an operator abort. Keep benchmark token and time limits separate.

### Benchmark queue

Run queued attempts sequentially in queue order. An allowance hold pauses the entire queue, even if the next attempt uses a different account. Require manual intervention before continuing. Defer concurrent attempts for future investigation.

**Technical failures.** Pause the queue and notify the operator through the dashboard and desktop. Show the failed operation, a sanitized error summary and any available diagnostic details in the operator interface only. Do not send the agent an interrupt, write the error to benchmark logs or the timeline, or score it as a gameplay loss. Freeze scored wall time while awaiting the operator’s decision. Offer Resume, Restart and Cancel. Never retry or start another attempt automatically while the failure is unresolved. Ordinary benchmark outcomes, including loss, surrender and budget exhaustion, advance the queue.

**Technical recovery.** Require an explicit operator choice.

- **Resume** continues the same attempt with the original agent session and remaining budgets. Reconnect to the paused colony or restore a verified checkpoint. Disable Resume unless the agent, game and runner agree on the last completed action and consistent recovery can be verified. Never replay an action whose outcome is unknown.
- **Restart** begins a new attempt with a new ID, fresh agent session and empty workspace using the original starting save and configuration.
- **Cancel** abandons the attempt without starting a replacement.

**Recovery checkpoints.** Before each `advance` that will run simulation time, save the paused colony after the agent's actions and before the first simulation tick. Save without exiting. Associate the save with the agent session, workspace state, remaining budgets and pending advance request. Keep the two most recent valid recovery checkpoints per active attempt. Only retire the oldest after a new checkpoint passes verification. A failed save leaves both prior checkpoints intact. This limit does not apply to the starting save, final save, decision history or graphical snapshots, which remain available until manually deleted. Dashboard snapshots alone cannot restore the game.

Exclude checkpoint creation and verification from both the agent's wall-clock budget and reported scored wall time. Measure this overhead separately. During approved live testing, measure checkpoint latency, bytes written and total overhead per attempt, including a workload with frequent short advances. Verify that saving leaves the game paused and the agent session connected. Test recovery separately before relying on it.

### Benchmark History and Compare Runs

Include both views in the First Night dashboard. Show an attempt's name, agent, model, reasoning effort, objective, outcome, simulated time, scored wall time, total tokens and date. Support search, filters and sorting. Let the operator open a historical attempt in the Run Viewer or duplicate its configuration for a new attempt.

**Compare Runs.** Select multiple attempts from history and show them side by side, one column per attempt. Lead with outcome and termination reason. Compare simulated time, scored wall time, total tokens, MCP calls by tool and script execution time. Mark missing measurements as unavailable. Keep metrics separate without a composite score.

Include three comparison views for First Night.

- **Summary** shows side-by-side metrics and highlights configuration differences.
- **Performance** charts token consumption, tool usage and simulation progress over time.
- **Replay** shows colony snapshots side by side on a shared in-game timeline. For each attempt, show the latest snapshot at or before the selected time and label its actual capture time. Show when no snapshot is available or an attempt has ended.

### First Night exports

Let the operator export selected runs from Benchmark History or Compare Runs.

- **CSV** provides one summary row per attempt for statistical analysis.
- **JSON** includes detailed metrics and the chronological record of observable agent decisions and tool activity.
- **Replay** exports a single self-contained HTML file that opens directly in a browser without ONI, ONI Bench, a server or internet access. Embed the viewer, simplified graphics and replay data. Include an interactive colony map with overlays, timeline playback, observable agent decisions and tool calls, performance metrics and charts. Display recorded content as inert data. Never execute recorded scripts.

**Replay visibility.** Let the operator choose at export. Default to the full world with fog enabled initially and a reveal toggle. Explain that recipients can access all embedded terrain. For revealed-only exports, omit unrevealed cells’ contents and hidden objects from each snapshot and its metadata, even if discovered later. Verify the embedded data as well as the displayed map. Neither option changes contestant access.

Exclude credentials, account information, private system paths and private reasoning from every format. Apply these exclusions to nested tool results, free text and embedded metadata as well. Verify exports against fixtures containing sensitive values. Open the HTML file directly in an offline browser without ONI or ONI Bench installed and verify playback and controls.

### Run Viewer decisions

Use a restrained research dashboard with system, light and dark themes. Default to the system theme and remember the choice. Show recent runs on Home. Place controls at the top, the map in the center, activity on the right and the timeline below. Put the remaining budgets in a compact strip above the map. Open the collapsible activity panel by default. Group script and batch calls under their parent and collapse consecutive repeats while keeping failures visible. Link actions to their map targets with a thin yellow outline. Retain before-decision and after-decision snapshots for each turn, plus the terminal state.

Show one graphical overlay at a time with its legend. Preserve camera position and zoom when switching. Allow independent toggles for blueprints, pending orders and action outlines. This only affects the operator display. The agent can still request multiple boards. Target accurate static graphics from locally available assets with a simplified fallback for portable playback.

**Colony View** defaults to the current paused state. Capture the whole world, including unrevealed terrain, independently of agent calls. Store compressed snapshots locally for historical navigation. Keep hidden data operator-only and fog on by default. **Agent View** shows the most recent successful `get_map` response the agent actually received as of the selected point. Show “No map requested yet” until one exists. Do not regenerate that view from newer data.

**Retention.** Keep runs, snapshots and recorded activity indefinitely until the operator manually deletes them. Show per-run storage and available disk space. Warn on low space without automatically purging history.

### Deferred until after the rocket benchmark — native whole-world playback

Defer all further native rendering research and implementation until the rocket benchmark is complete. The goal is a detailed, zoomable view of the entire world at each decision pause, with ONI's native liquids, lighting and shaders. During advancement keep the last image visible and let the headless simulation run at its configured speed. Avoid continuous game rendering or a 3× speed dependency. Keep images private to the operator.

The offline investigation found a candidate in ONI's timelapse camera stack. After the rocket milestone, first assess rendering historical states separately from scored execution. A dashboard snapshot may lack native state needed to reconstruct a frame. Evaluate fidelity, storage and capture cost before requiring checkpoints. Camera visibility can affect gameplay, so keep any graphics-enabled experiment separate from scored headless trials.

The current [bridge](../windows/headless/v0.6/Bridge.cs) requires a null graphics device and zero camera callbacks, skips liquid initialization and suppresses screenshot work. Unity's [player launch flags](https://docs.unity3d.com/6000.3/Documentation/Manual/PlayerCommandLineArguments.html) make graphics availability a startup decision. Preserve the headless checks. Investigate a separate graphics-enabled launch mode using [reduced rendering frequency](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Rendering.OnDemandRendering.html) and the game's full camera sequence. A single [manual camera render](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Camera.Render.html) may omit effects or show stale data.

With separate live approval, compare matched copies in headless mode, graphics mode without requests and graphics mode with paused captures. Check exact bounds, fog, liquid surfaces, lighting and blueprints against a normal view. Verify unchanged clock, orders, world, agent viewport and alerts. Measure steady simulation throughput, CPU, GPU and video memory, first and repeat capture latency through dashboard display, and bytes per frame. Determine whether a visible window or multiple paused render frames are needed. Do not assume performance at higher simulation speeds.

## Materials dictionary

Use [materials.csv](materials.csv) for the manually assigned, case-sensitive legend. Select the column for the requested filter. Each nonempty entry maps one character to an element ID within that column. A blank means no assignment there. Use IDs for lookups and localized names for display. Never regenerate letters from initials, the viewport, order of discovery or colony seed. Return only the legend entries needed by player-visible results. The full CSV is builder reference data.

One `get_map` call can request multiple material categories. Return one synchronized board and legend per requested category. Show a visible element on every requested board it qualifies for. For example, requesting Metal and Gas adds two boards. Copper Gas appears at the same coordinates on both.

**Material collisions.** Apply each filter independently. If two or more visible sources match that filter in one cell, show `*` and return the coordinates plus each matching source's kind and displayed material name. This includes sources with the same material. For example, a building made of Copper Ore and loose Copper Ore at its location produce `*` on Metal, with separate building and debris entries for `Copper Ore`. The Debris board still shows `1` for that single loose item type. With only one matching source, use its normal filter symbol.

**Unassigned materials.** If a single visible source matches a requested material filter and has no symbol assigned in that column, show `@` and return its coordinates, source kind and exact displayed material name in structured data. This covers new elements and newly matching categories. Keep `*` for multiple matching sources and include every identity, even when some have no assigned symbol. A material that fails the filter never triggers `@`.

Direct searches for named materials belong to the `find` discussion at tool 8. The default terrain digits and fluids shortcuts stay unchanged. Each category distinguishes individual elements, including the phases of a metal. Each filter has its own alphabet of 62 letters and digits. Reserve punctuation for board markers.

| Native selection | Selector | Qualifying game tags (any) | Symbols used | Free |
|---|---|---|---:|---:|
| Metal | `materials.metal` | Metal, RefinedMetal | 54 | 8 |
| Mineral | `materials.mineral` | BuildableRaw, BuildableProcessed | 17 | 45 |
| Filtration Medium | `materials.filtration_medium` | Filter | 2 | 60 |
| Consumable Ore | `materials.consumable_ore` | ConsumableOre, Sublimating | 12 | 50 |
| Organic | `materials.organic` | Organics | 14 | 48 |
| Cultivable Soil | `materials.cultivable_soil` | Farmable, Agriculture | 4 | 58 |
| Liquefiable | `materials.liquefiable` | Liquifiable | 21 | 41 |
| Gas | `materials.gas` | Breathable, Unbreathable | 29 | 33 |
| Liquid | `materials.liquid` | Liquid | 50 | 12 |
| Miscellaneous | `materials.miscellaneous` | Other | 7 | 55 |

For example, in Metal, `C` is Copper Ore (Cuprite), `B` is Cobalt Ore (Cobaltite), `c` is Copper, `O` is Molten Copper and `1` is Copper Gas. In Mineral, `C` is Ceramic. Copper Gas also has a Gas entry, while Molten Copper has a Liquid entry. Multiple filters can match the same element. Never treat the material letter alone as a global identifier.

**Exclude `All` from the MCP materials overlay.** The default Structures and Fluids boards already provide an overview. Keep the ten individual filters above for detail. Their 210 assignments cover 182 distinct elements, which exceeds the 62 symbols available on a single board.

### Source and limits

Static audit of macOS Steam build 27244950, from `Data/StreamingAssets/elements/{solid,liquid,gas,special}.yaml`, `strings/strings_template.pot` and `Data/Managed/Assembly-CSharp.dll`. English display names were read using localization IDs. The target is base game and Spaced Out. The files share definitions with other packs. `shared` means empty YAML dlcId, and `EXPANSION1_ID` is the explicit expansion gate. A symbol reservation says nothing about whether the element can spawn, is unlocked, or is visible in a specific save. No extra DLC support is implied. Counts are static capacity checks, not a count of resources obtainable on an asteroid.

- 212 rows total. 182 mapped, 11 enabled with no matching filter, 16 disabled and 3 special entries (Vacuum, Void and COMPOSITION). The latter three groups have no assigned filter letters. All are retained so omissions are auditable.
- The 11 unmatched definitions are Bitumen, Genetic Ooze, Enriched Uranium, Fullerene, Glass, Plastium, Plastic, Radium, Solid Super Coolant, Solid Visco-Gel and Neutronium. Miscellaneous tests the literal Other tag. It is not a catch-all. Check these on the target before deciding any extension.
- On the default Structures board, `8` denotes solids matching the native Miscellaneous filter (`Other`). Use `9` for visible terrain solids that match none of the eight solid categories, including Glass, Plastic and Neutronium. This fallback does not add a materials filter.
- Static sources checked in this build include `OverlayModes.TileMode.CreateDefaultFilters`, `OnFiltersChanged`, `Mode.InFilter`, `SimDebugView.GetTileColour`, `ElementLoader.CopyEntryToElement`, `CreateOreTags` and `Element.HasTag`. Match element identity, state, material category and explicit tags. `TileMode.Update` also visits pickups and completed buildings. Do not assume a tile's terrain is its only possible match.
- REA assembly summary `ev_89e466b1cb989e7cb94690599cb4fb45210057673751953502d2456405d478ad`. Member inventory `ev_56523abb93e73c31e96659257ad6409ad27b216418804c579aef3e0faf393a9d` exceeded the metadata budget. Filter behavior above was read separately from that assembly's CIL using dnfile and dncil. Assembly SHA-256 `79e71b1ec8899983de1722d0031d78b56e7b8847f86ff2e23e41759f46707f88`. No live overlay or Windows verification.
- Recheck against the Windows build's loaded tags, disabled flags, DLC availability, localized names and visible overlay. Test first-letter collisions, missed tags, mixed phases, newly added elements, and overlapping terrain, building and debris. Keep assigned codes unique within each category. Report missing assignments during dictionary review and use `@` at runtime for a single unassigned match.

## Map contract agreed so far

### First Night milestone and remaining work

The Windows worker implemented all 20 First Night boards and the other 21 planned boards in `map-v1`. Radiation is conditional on game support. Implementation is verified offline only.

**Open integration work.** Add references to `inspect_cell` when supported. Add symbols for wrangle, attack, disinfect, empty-pipe and pending configuration orders during the map follow-up. See review 7 for critter identity on maturation.

**Worker choices for review.** Utility lines appear on their own boards, Materials, Germs and Priorities, and are omitted from Structures. Bridges show only visible parts. Unassigned plants and room types use `@`. Critter variants use their family initial. Verify power states, plant growth, ports, room names and displayed precision against the game during a separately authorized live check.

| Scope | Boards | Count |
|---|---|---:|
| First Night defaults | Structures, Fluids, Entities, Orders, Debris | 5 |
| First Night on request | Oxygen, Temperature, both Priorities boards, all ten Materials categories, Rooms | 15 |
| Additional planned utilities | Power, Liquid, Gas, Conveyor and Automation, each with infrastructure, orders and operational state | 15 |
| Additional planned overlays | Both Germs boards, Light, Decor, Farming and Radiation (when Spaced Out! is enabled) | 6 |

First Night covers 20 distinct boards. The full design covers 41 with Radiation enabled. Only the five defaults appear when `overlays` is omitted. Keep all 21 additional boards in the implementation plan and report any that remain unfinished at the milestone. First Night's `priorities.orders` still includes visible utility orders.

Agent output is structured and scriptable. The human dashboard displays square cells centered independently to avoid font fallback shifting columns. One Unicode board character per cell. Use the same world, bounds, coordinate rulers and orientation across all boards with a legend per board. Preserve accurate footprints within the visible area. `?` always means unrevealed. `.` means empty or inapplicable on that board. Clip information to what a player can see, including legends, identities, aggregates and diagnostics. Never infer the other side of fog from internal connectivity.

**Response layout.** Start with the shared viewport metadata once. Follow it with one section per selected board in first-occurrence order after group expansion and deduplication. Each section contains the board name, grid with rulers, its own legend and any associated record tables, in that order. Keep each table’s `fields` and `rows` together within its board. For example, Structures groups the building and plant tables with its grid and legend. Rooms ends after its legend.

**Spatial record order.** Within each board’s coordinate-based tables, sort rows by descending Y, then ascending X, then ascending numeric benchmark ID for ties. For a multi-tile object, sort by the first visible occupied cell encountered while reading the board. Keep the full footprint coordinates in the record. For grouped debris sharing a cell, use the item type ID to break ties because these totals have no individual object ID.

**Board format.** Return raw character rows for every board, including repeated cells and identical rows. A viewport of width `w` and height `h` yields `h` rows of `w` characters each, excluding rulers. Omit run-length encoding and the `compression` parameter. Keep the compact structured records described below. Revisit board compression after measuring token usage.

**Legends.** For every default board and overlay, include exactly one legend entry per distinct symbol in that board's final cell grid. Exclude titles, rulers and symbols found only on other boards. Keep symbol meanings stable across calls. Include markers such as `?`, `~`, `.` and `*` only where they occur. A board entirely outside the world has just one legend entry, `~`.

**Coordinates.** The game grid starts at (0, 0) in the bottom left. X increases to the right and Y increases upward. Render the highest Y first and the lowest X first. With the `center` anchor, use `left = x - floor(w / 2)` and `bottom = y - floor(h / 2)`. With `bottom_left`, use `left = x` and `bottom = y`. The inclusive upper bounds are `right = left + w - 1` and `top = bottom + h - 1`. Zero-based column and row indices (excluding rulers) map to `(left + column, top - row)`.

**Rulers.** Repeat the X ruler above every board. Label both endpoints and each intervening multiple of 10. Start the left and intermediate labels at their columns and end the right label at the last column. Skip intermediate labels that would crowd an endpoint. If the endpoints themselves cannot fit with a space between them, use a compact range above the grid, such as `100–102`. Show a single coordinate for a one-column view. Right-align every full Y label so all rows start in the same column.

**Ruler token comparison.** For x = 60–139, the stacked X ruler used 77 tokens per board. A single line with both endpoints and ten-tile labels used 28, and endpoints alone used 7. Measured with tiktoken 0.14.0 and `o200k_base` on plain text headers with four leading spaces and a newline per line. Coordinate accuracy and full serialized response costs remain untested.

**Viewport clipping.** In this contract, “visible” means both revealed and in view. Every board stays exactly the requested width and height. A building, plant or construction order with at least one visible occupied tile has its full footprint in the structured record, even across fog or a viewport edge. This exception covers only the footprint. Utility connections, bridge endpoints and room cells remain limited to visible cells.

**Native totals.** Where a board includes totals, such as a circuit’s current load, use only values the game shows to the player. Never reconstruct a total from hidden data or use it to expose off-screen geometry. The Rooms board omits totals.

**Persistent viewports.** Start each run on the starting world with an 80 × 60 viewport centered on the Printing Pod. Initialize `anchor` to `center`. Save the last successful `x`, `y`, `w`, `h` and `anchor` independently for each world. Each call changes only the supplied viewport parameters. The most recently selected world remains active when `world` is omitted. Switching back restores that world's saved values unless the request changes it. Every board in an overlay uses the same rectangle as the default boards, whether the overlays are requested together or in separate calls. Revisit a default covering the full revealed area if the benchmark charges for compute.

**First visit away from home.** After checking viewability, initialize a planetoid with no saved viewport to 80 × 60 and `anchor: "center"`. When coordinates are omitted, use the midpoint of the smallest rectangle containing all its revealed cells. For a midpoint between tiles, use the higher coordinate on that axis to match the even-sized center anchor. Apply any supplied viewport parameters and save only on success. Revealing more cells never recenters a saved view.

**World access.** Check player viewability before returning any map data, including out-of-bounds padding. Return the same “World unavailable” error for an unknown world or one the player cannot yet view. Reveal no information about its existence, dimensions or contents. A failed request leaves the active world and all saved viewports unchanged.

**Viewport parameters.** Treat `x`, `y` as one optional pair and `w`, `h` as another. Accept either complete pair, both pairs or neither. Supplying coordinates alone preserves the selected world's saved dimensions. Reject any incomplete pair with an error identifying the missing parameter, even if the other pair is complete. Preserve the active world and all saved views on failure.

**Anchor and resizing.** Accept `anchor` independently of both pairs. Changing only the anchor reinterprets the saved numeric `x`, `y` without converting them. Derive the rectangle after applying all supplied parameters. Resizing alone keeps the saved point fixed at the center or bottom-left corner according to the saved anchor. Omitting `anchor` retains it even when a new coordinate pair is supplied.

**Viewport limit.** For now, cap width at 80 tiles and height at 60 tiles independently, regardless of board selection. Smaller views persist normally. Revisit this limit when compute charging is settled.

**Board count.** Allow any combination of supported boards in one request, including all of them at 80 × 60. Apply no additional cap on board count or total cells across boards. The benchmark currently charges for tokens, so the agent manages the cost of large responses through board selection and viewport size.

**Strict validation (current rule).** Reject the entire request if any input is invalid. An empty `overlays` array, an unknown selector anywhere in the list, a width above 80 or a height above 60 each trigger an explanatory error. Return no partial boards, never clamp dimensions and leave the active world and all saved viewports unchanged. A rectangle extending beyond the world is valid.

**Viewport metadata.** Every successful `get_map` response reports the selected world's effective saved settings once for all boards, including inherited values. The viewport fields are exactly `x`, `y`, `w`, `h` and `anchor`. For example, `{"x":100,"y":100,"w":80,"h":60,"anchor":"center"}` corresponds to ruler ranges x = 60–139 and y = 70–129. Omit derived bounds from the metadata.

**World boundaries.** Omit world size and coordinate limits from `get_map`. Preserve the requested rectangle on every board. Mark cells outside the world with `~` and unrevealed cells inside it with `?`. Neither contributes objects or measurements to the structured results.

An otherwise valid request succeeds even when the entire rectangle is outside the world. Return full rows of `~` for every selected board and remember that viewport as usual. Do not shift, crop or reject the view because of its location.

**Overlay availability.** The agent-facing description, input schema and examples list only selectors implemented and available in the current run. Enforce the same set at dispatch, including direct requests for individual boards. An unsupported selector anywhere in a request returns an explicit error naming that selector, no boards and no viewport or world change. Keep unfinished overlays in this builder handoff.

**Required wording for the `get_map` tool description**

Use the following wording for First Night. Omit references to any unavailable overlays. When Power load is available, explain that the game may show load for the whole circuit.

> You start each run with an 80 × 60 view centered on the Printing Pod. You can request smaller views. The maximum width is 80 tiles and the maximum height is 60 tiles. Set `world` to an integer ID from `get_status` to switch worlds. Home is always `1`. Omit `world` to stay on the current world. Your first view of another planetoid defaults to 80 × 60 centered on the bounding rectangle of its revealed cells. Each world remembers its own coordinates, dimensions and anchor. Calling `get_map()` or requesting overlays without changing the viewport reuses that world's saved rectangle. Selecting an unavailable world returns an error and keeps your current view.
>
> Supply `x` and `y` together to move, `w` and `h` together to resize, or both pairs to do both. Omitted viewport settings keep their previous values. The initial anchor is `"center"`. Set `"anchor":"bottom_left"` to use the saved or supplied coordinates as the lower-left corner. The anchor stays in effect until you change it.
>
> For example, if your view is centered on (100, 100), `get_map({"anchor":"bottom_left"})` moves the lower-left corner to (100, 100). Then `get_map({"w":20,"h":20})` keeps that corner and shows x = 100–119 and y = 100–119.
>
> Each successful call returns the current `x`, `y`, `w`, `h` and `anchor` once for all boards. Every board labels both X endpoints, intervening multiples of 10 where space permits, and every Y row. X increases rightward and Y increases upward. The first row has the highest Y. An 80 × 60 view centered at (100, 100) covers x = 60–139 and y = 70–129 inclusive.
>
> Use `get_status` for world size and coordinate limits. Outside the world, cells show `~`. Inside the world, unrevealed cells show `?`. A view entirely outside the world returns only `~` cells and becomes your current viewport.
>
> Seeing one occupied tile of a building, plant or construction order gives you its full bottom-left coordinates and dimensions, even if the footprint extends outside the viewport or into fog. A plant’s tip is enough even if its root is out of view. Boards keep the requested dimensions and unrevealed cells still show `?`. The Rooms overlay shows only room types and their legend. Use `inspect_cell` on a tile for room details.
>
> Omit `overlays` to receive the five default boards. If you supply `overlays`, you receive only the boards and groups listed for that call. Request any combination of `"structures"`, `"fluids"`, `"entities"`, `"orders"` and `"debris"` individually or alongside other overlays. Use `"defaults"` as shorthand for all five.
>
> Every requested board includes its grid and legend. If a record table for that board is absent, there are no matching visible records. Nonempty tables keep a fixed column order and use `null` for inapplicable values. Spatial records follow the grid from top to bottom and left to right, with ties ordered by ID.
>
> If supplied, `overlays` must contain at least one selector and every selector must be valid. You can request all supported boards in one call. Repeated selectors and overlapping groups are allowed. Each board appears once, in order of first occurrence after expanding groups. Invalid requests return an error without any boards or changes to your saved views.
>
> Use `inspect_cell` for detailed measurements at one tile or an explicit list of tiles.
>
> Use a group name such as `"priorities"` for all its boards or a dotted name such as `"priorities.orders"` for one board. You can mix individual boards and groups in the same request. Only `materials` requires a dotted category, such as `"materials.metal"`.

**Board selection.** Use the `overlays` array alone to select boards. There is no separate boolean flag. The active world and saved viewports persist across calls. Overlay choices apply to one call. Return the legends and structured data associated with the selected boards.

**Deduplication.** Validate the entire request, then expand selectors from left to right using the group order below. Keep the first occurrence of each individual board selector. Return its grid, legend and associated records once.

**Detailed measurements.** `get_map` has no `include` parameter or data-only mode. Keep each selected board’s agreed records, including identities, collisions, debris totals and utility data. Use `inspect_cell` for additional readings at selected tiles.

Use the ten selectors in the materials dictionary directly in `overlays`. There is no separate `material_categories` parameter. Reject bare `"materials"` with an error explaining that a category is required and giving an example such as `"materials.metal"`. Reject `"materials.all"` as well.

**Builder reference for the full design.** The following groups and successful request examples assume all referenced selectors are available.

| Group | Equivalent individual selectors |
|---|---|
| `defaults` | `structures`, `fluids`, `entities`, `orders`, `debris` |
| `power` | `power.wires`, `power.orders`, `power.load` |
| `liquid` | `liquid.pipes`, `liquid.orders`, `liquid.contents` |
| `gas` | `gas.pipes`, `gas.orders`, `gas.contents` |
| `conveyor` | `conveyor.rails`, `conveyor.orders`, `conveyor.contents` |
| `automation` | `automation.wires`, `automation.orders`, `automation.signals` |
| `germs` | `germs.types`, `germs.density` |
| `priorities` | `priorities.buildings`, `priorities.orders` |

| Request | Boards returned |
|---|---|
| `{}` or `{"overlays":["defaults"]}` | Structures, Fluids, Entities, Orders and Debris (5) |
| `{"overlays":["entities"]}` | Entities alone (1) |
| `{"overlays":["structures","orders"]}` | Structures and Orders (2) |
| `{"overlays":["fluids","oxygen"]}` | Fluids and Oxygen (2) |
| `{"overlays":["temperature"]}` | Temperature alone (1) |
| `{"overlays":["temperature","power"]}` | Temperature and all three Power boards (4) |
| `{"overlays":["power.load"]}` | Power load alone (1) |
| `{"overlays":["liquid.contents","gas.contents"]}` | Liquid and gas pipe contents (2) |
| `{"overlays":["structures","materials.metal","materials.mineral"]}` | Structures, Metal and Mineral (3) |
| `{"overlays":["defaults","temperature"]}` | The five defaults and Temperature (6) |
| `{"overlays":["defaults","structures","power","power.load"]}` | The five defaults followed by Power wires, orders and load (8) |
| `{"overlays":["power.load","power","power.load"]}` | Power load, wires and orders (3) |

**Layout check.** In a view containing a visible building, plant and duplicant, request `{"overlays":["structures","rooms","entities","structures"]}`. Verify one viewport header followed by Structures, Rooms and Entities. Check that the building and plant tables appear before Rooms, that Rooms ends after its legend, and that the duplicant record appears with Entities.

**Ordering check.** Given entity IDs 12 and 3 at (8, 10), ID 25 at (5, 10) and ID 1 at (4, 9), expect the order `[25, 3, 12, 1]`. For a cot spanning x = 7–8 and y = 9–10 with only column 8 in view and revealed, sort at (8, 10) and still report the bottom-left coordinate (7, 9).

**Empty table check.** Request Structures and Entities in a view containing a building and no visible plants, duplicants or critters. Verify both grids and legends remain. Structures includes its building table and omits the plant table. Entities ends after its legend. Repeat with a plant behind fog and verify the result is unchanged.

**Availability check.** In a build with Priorities available and Power unfinished, verify that the published description, schema and examples omit Power. Directly submit `{"overlays":["power.load"]}` and `{"overlays":["priorities","power"]}`. Verify both fail explicitly, leave all saved views unchanged and return no partial data. Confirm `{"overlays":["priorities"]}` still returns both priority boards.

**Validation check.** From a saved 10 × 10 view, try `{"x":20,"y":20,"overlays":["priorities","unknown"]}`, `{"overlays":[]}`, `{"w":81,"h":10}` and `{"w":10,"h":61}` separately. Each should return only an explanatory error. After each failure, verify that `get_map()` still returns the five defaults for the original rectangle and world.

**Pair check.** From a saved 10 × 10 view with `center` active, `{"x":150,"y":100}` moves the center to (150, 100). Then `{"w":40,"h":30}` keeps that center. Reject `{"x":150}`, `{"y":100}`, `{"w":40}`, `{"h":30}`, `{"x":20,"y":20,"w":5}` and `{"x":20,"w":5,"h":5}` individually. The 40 × 30 view must survive each failure.

**Anchor check.** Start at 80 × 60 centered on (100, 100). Call `get_map({"anchor":"bottom_left"})` and verify x = 100–179 and y = 100–159. Repeat with `get_map()` and verify identical bounds. Then `get_map({"w":40,"h":30})` selects x = 100–139 and y = 100–129. Switch to `{"anchor":"center"}` and verify x = 80–119 and y = 85–114. A rejected `{"anchor":"bottom_left","w":40}` must leave the center anchor and all saved values unchanged.

**Resize check.** Start at 80 × 60 centered on (100, 100). Call `get_map({"w":20,"h":20})` and verify x = 90–109 and y = 90–109 inclusive. Request an overlay without viewport arguments and verify the same bounds. Resize to 9 × 9 and back to 80 × 60 without coordinates. Verify that the original bounds return without drift.

**Alignment check.** Select `{"x":100,"y":50,"w":10,"h":10,"anchor":"bottom_left"}`, spanning x = 100–109 and y = 50–59 inclusive. Request Oxygen, Temperature and Priorities in three successive calls without viewport arguments, then call `get_map()`. Every returned board, including both Priorities boards, must retain those exact bounds, dimensions and cell positions. Repeat with all three overlays in one call. Repeat with Power in place of Priorities once Power is available.

**Boundary check.** In a sample world spanning x = 10–109 and y = 20–69, verify that `get_status` reports those limits and a size of 100 × 50 tiles. A 4 × 2 view anchored at the bottom left at (8, 20) has two leading `~` cells per row. If the remaining cells are unrevealed, both rows read `~~??`. At (110, 20) both rows read `~~~~`. Request a different overlay without coordinates and verify the same all-padded view. Both all-padded responses must report `{"x":110,"y":20,"w":4,"h":2,"anchor":"bottom_left"}` once, with no derived bounds or world dimensions.

**First visit check.** With revealed cells spanning x = 20–59 and y = 90–110 on planetoid 2, verify that `get_map({"world":2})` returns an 80 × 60 view centered on (40, 100). Reveal more cells while away and verify that returning to planetoid 2 restores the original center.

**World switch check.** Set a 10 × 10 view with `bottom_left` on one world and a 30 × 20 view with `center` on another. Switch back with only `world` and verify the first rectangle and anchor. Request an unviewable world and an unknown world. Verify identical errors with no boards. A subsequent overlay-only call must still use the first rectangle. Switch to the second world and verify its saved rectangle and anchor also survived.

Example for `["structures","orders"]` with a tile at (101, 98) being replaced by an insulated tile.

```text
Structures
    100       110    119
101 ....................
100 ....................
 99 ....................
 98 .TTTTTT.............

Orders
    100       110    119
101 ....................
100 ....................
 99 ....................
 98 .i..................
```

### Worked First Night example for review

This illustrative snapshot sets the working JSON shape, table names and field names for implementation. Each grid line includes the coordinate labels for reading. The ruler and row labels are outside the 12 cell columns.

Request `get_map({"x":100,"y":49,"w":12,"h":5,"anchor":"bottom_left"})`. Omitting `overlays` selects all five defaults.

```json
{
  "viewport":{"x":100,"y":49,"w":12,"h":5,"anchor":"bottom_left"},
  "boards":[
    {
      "name":"structures",
      "grid":[
        "   100      111",
        "53 ..........??",
        "52 ...........?",
        "51 .m.FF.......",
        "50 .m.FF.......",
        "49 222222222T22"
      ],
      "legend":{".":"empty","?":"fog","m":"Mealwood","F":"furniture","2":"mineral","T":"tile"},
      "buildings":{
        "fields":["id","type","x","y","w","h"],
        "rows":[[12,"Cot",103,50,2,2],[8,"Tile",109,49,1,1]]
      },
      "plants":{
        "fields":["id","species","x","y","w","h","wild"],
        "rows":[[9,"Mealwood",101,50,1,2,true]]
      }
    },
    {
      "name":"fluids",
      "grid":[
        "   100      111",
        "53 oooooooooo??",
        "52 ooooooooooo?",
        "51 oooooooooooo",
        "50 oooooooooocc",
        "49 ............"
      ],
      "legend":{"o":"oxygen","c":"carbon dioxide",".":"solid","?":"fog"}
    },
    {
      "name":"entities",
      "grid":[
        "   100      111",
        "53 ..........??",
        "52 ...........?",
        "51 ............",
        "50 ..*......DH.",
        "49 ............"
      ],
      "legend":{"*":"multiple entities","D":"duplicant","H":"Hatch",".":"empty","?":"fog"},
      "entities":{
        "fields":["id","type","name","x","y"],
        "rows":[
          [1,"Duplicant","Ada",102,50],
          [3,"Duplicant","Ren",102,50],
          [2,"Duplicant","Bo",109,50],
          [10,"Hatch",null,110,50]
        ]
      }
    },
    {
      "name":"orders",
      "grid":[
        "   100      111",
        "53 ..........??",
        "52 ...........?",
        "51 .....ffff...",
        "50 .....ffff...",
        "49 .........i.."
      ],
      "legend":{"f":"planned furniture","i":"planned insulated tile",".":"no order","?":"fog"},
      "orders":{
        "fields":["id","action","target","x","y","w","h","priority"],
        "rows":[
          [13,"build","Cot",105,50,2,2,5],
          [14,"build","Cot",107,50,2,2,5],
          [15,"build","Insulated Tile",109,49,1,1,7]
        ]
      }
    },
    {
      "name":"debris",
      "grid":[
        "   100      111",
        "53 ..........??",
        "52 ...........?",
        "51 ............",
        "50 ..2......*..",
        "49 ............"
      ],
      "legend":{"2":"mineral","*":"multiple item types",".":"empty","?":"fog"},
      "debris":{
        "fields":["x","y","type","kg","count","kcal"],
        "rows":[
          [102,50,"Sandstone",400,null,null],
          [109,50,"Copper Ore",50,null,null],
          [109,50,"Sandstone",200,null,null]
        ]
      }
    }
  ]
}
```

The four adjacent `f` cells in each of two rows represent two separate cot orders. At (109, 49), the existing tile stays on Structures while its replacement appears on Orders. At (102, 50), two duplicants share a cell with loose sandstone.

### Structures

Uppercase buildings, lowercase plants, digits for natural solids. Include compressed building identities and full footprints for visible buildings. Compression must retain individual IDs, including adjacent identical tiles. Include each visible plant’s ID, species, wild or domesticated state and full footprint. No separate default plant board.

**Terrain category precedence.** On Structures, use the lowest matching category digit from `1` through `8`. Use `9` only when none match. Each requested Materials overlay independently shows every matching material.

**Dictionary example.** Corallium qualifies as both Mineral (`2`) and Organic (`5`). Its cell shows `2` on Structures, `K` on `materials.mineral` and `C` on `materials.organic`. [Klei lists Corallium as a shared element](https://kleiforums.com/game-updates/oni-alpha/736649-r2750) introduced with The Aquatic Planet Pack. Its [natural source is the Reef biome](https://oxygennotincluded.wiki.gg/wiki/Corallium). Keep the symbol reservations without assuming it spawns in base game or Spaced Out! saves.

**Building, plant and construction footprints.** When at least one occupied tile is revealed inside the viewport, return the object's ID, type and a single rectangle. Use the full footprint in its placed orientation, with bottom-left world coordinates `x`, `y` and dimensions `w`, `h` in tiles. Keep this rectangle unchanged as the viewport moves or resizes. Omit the record if no occupied tile is visible.

**Plant tip check.** A plant occupies `[100, 50, 1, 3]`. In a viewport with x = 99–101 and y = 52–54, only the tip at (100, 52) is in view. If revealed, draw that one plant cell on Structures and return the full rectangle with the plant’s ID, species and wild or domesticated state. If the tip is fogged or the view moves up one row, omit the plant record.

**Fog check.** For the first cot in the example, reveal only (101, 51) in a view containing the whole cot. The footprint remains `[100, 50, 2, 2]`. The other three cells still show `?` on every board. Do not reveal their contents, measurements or utility connections. Repeat for a planned cot. Hide the last visible tile and verify that the corresponding record disappears.

**Edge check.** An 80 × 60 viewport covering x = 60–139 and y = 20–79 shows only the left column of a fully revealed cot at (139, 50). Return `[12, "Cot", 139, 50, 2, 2]`. Pan to x = 140–219 and verify that only the right column appears and the same record still reports x = 139. At x = 141–220 omit the cot entirely. Each board keeps 60 rows of 80 cells in all three views. Repeat for a construction order.

| Symbols | Meanings in order |
|---|---|
| T I A M G L D | standard tile, insulated tile, airflow tile, mesh tile, Window Tile, ladder, door |
| S B O P F K W V | storage, other base, oxygen, power, furniture, food, plumbing, ventilation |
| R H E N U C J X Z | refinement, Ventilation, medicine, Operations, utilities, automation, shipping, rocketry, uncategorized |
| Q Y | reserved |
| 1 2 3 4 5 6 | metal, mineral, filtration medium, consumable ore, organic, cultivable soil |
| 7 8 9 | liquefiable, miscellaneous, uncategorized solids |
| 0 | reserved |
| a b c d e f | Arbor Tree, Bristle Blossom, Swamp Chard, Dusk Cap, decorative group, Oxyfern |
| g h i j k l | Grubfruit Plant, Hexalent, Pincha Pepperplant, Bog Bucket, Buried Muckroot, Balm Lily |
| m n o p r s | Mealwood, Nosh Sprout, Buddy Bud, Spindly Grubfruit Plant, Thimble Reed, Sleet Wheat |
| t u v w y z | Saturn Critter Trap, Gas Grass, Dasha Saltvine, Wheezewort, Waterweed, Sporechid |
| q x | reserved |

The decorative group combines Bluff Briar, Mirth Leaf, Jumping Joya, Bliss Burst, Mellow Mallow and Tranquil Toes. Keep Buddy Bud and Sporechid distinct. The plant scope is base game plus Spaced Out. Use `inspect_cell` for exact terrain material, mass and temperature at a tile.

### Fluids, entities and orders

- Fluids use lowercase gases and uppercase liquids. `_` vacuum, `.` solid. Include exact identities and positions for grouped fluids. Use `inspect_cell` for cell mass and temperature.
- Gas working legend — `o` oxygen, `p` polluted oxygen, `c` CO₂, `h` hydrogen, `n` natural gas, `l` chlorine, `s` steam, `y` sour gas, `e` ethanol gas, `r` rock gas, `f` nuclear fallout, `m` metal vapors, `x` other rare gases.
- Liquid working legend — `W` water, `P` polluted water, `S` salt water, `B` brine, `O` crude oil, `E` petroleum, `N` naphtha, `A` ethanol, `M` magma, `G` molten glass, `T` liquid sulfur, `R` molten metals, `H` hydrogen, `L` oxygen, `C` CO₂, `K` chlorine, `Y` methane, `U` nuclear waste, `V` visco-gel, `Q` super coolant, `X` other rare liquids including molten salt. Exhaustive rare-group membership remains to check.
- Entities use `D` for any duplicant and uppercase species initial for critters. Shared initials allowed. Mark any co-occupancy `*`. Always include all visible individual identities and positions, including solitary critters.
- Orders show all pending states, including blocked or unreachable. Use the lowercase building category across the visible portion of the planned footprint. Keep the actual structure intact until replacement. `X` dig, `D` deconstruct, `S` sweep, `M` mop, `H` harvest, `U` uproot, `*` overlaps. Include IDs, action, target, location, priority and all colliding orders. Leave detailed causes, reachability and progress to `inspect_id` by order ID. Omit the assigned duplicant. Exclude utility orders from the default Orders board. Show them in their respective utility overlays and in `priorities.orders` when requested.

### Debris

Show visible loose items on a dedicated fifth board, including excavated resources, food, seeds, eggs and manufactured items. Keep loose items distinct from terrain and buildings at the same coordinates. Matching debris also appears in requested material filters. Keep the agent-facing description limited to observable state and how to read it.

Group visible debris by cell and exact item type. Always include the total mass in kilograms for each type in that cell, even when the game has already merged the items. Leave individual pile details to `inspect_cell`. Use `*` when two or more distinct types share a cell, even if they share a category. A single type keeps its normal symbol regardless of mass.

For example, 10,000 kg of sandstone at (12, 8) gives one sandstone entry. Adding 600 kg of copper ore there changes the symbol to `*` and adds a separate copper ore entry. Sandstone at (13, 8) has its own total.

| Symbol | Debris |
|---|---|
| `1`–`9` | Loose materials using the terrain categories |
| `F` | Food |
| `S` | Seeds |
| `E` | Eggs |
| `M` | Manufactured items |
| `C` | Clothing and equipment |
| `B` | Bottled liquids and gases |
| `X` | Other loose items |
| `*` | Multiple distinct item types |
| `.` | Empty |
| `?` | Unrevealed |

Alongside total mass (`kg`), include the total unit count (`count`) for countable items such as seeds and eggs, and total calories (`kcal`) for food. For example, 12 Mealwood seeds in one cell give one `S` entry with both the mass of all 12 seeds and a count of 12.

### Utility overlays

Each full utility group includes three boards for existing infrastructure, utility orders and operational state. Each board can also be requested individually. Preserve exact utility types and connections in structured data, including at corners, junctions, transitions, crossings and obscured cells. Use box-drawing lines for actual connections. Adjacent disconnected runs end with directional half-lines. Light endpoints `╴╵╶╷`, heavy `╸╹╺╻`, isolated `•`. Double and dashed lines need structured disambiguation where glyphs run out.

| Overlay | Infrastructure | Operational state |
|---|---|---|
| Gas, liquid | regular light ─, insulated heavy ━, radiant double ═ | reuse fluid symbols, underscore for empty segment, dot for no segment |
| Conveyor | light rail | item categories and compressed exact identities, same empty convention |
| Automation | light wire, heavy ribbon | G green, R red, ribbon 0–F hex with bit 1 least significant |
| Power | Wire ╌, Conductive ─, Insulated Conductive ═, Heavi-Watt ╍, Heavi-Watt Conductive ━ | I idle, A active, S strained, X overloaded using native states |

- Conveyor working symbols — `r` metal ore, `R` refined metal, `m` mineral, `f` filtration medium, `c` consumable ore, `o` organic, `s` soil, `F` food, `S` seeds, `E` eggs, `P` plastic, `I` industrial ingredients, `X` other.
- Structured power records carry circuit identity, current and potential loads, capacity, generation and battery data where visible. No assumed 80% threshold. Include essential operational data with the overlay. Use `inspect_cell` for packet mass, temperature and germs.
- Bridge markers replace only their endpoint glyphs. Hollow input and filled output point along flow (▷ ▶, ◁ ◀, △ ▲, ▽ ▼). Both nondirectional ends use ◆. Show the independent crossing between ends. A marker alone never creates a utility connection. Keep it when disconnected, with any adjacent uncovered segment ending at its own center. Preserve visible underlying segments. Pair endpoints in the data only when both are visible.
- Building ports use ○ input or consumer, ● output or producer, ■ bidirectional. Transformers show both directions. Show disconnected ports too. Planned building ports appear immediately on utility orders boards. Supply owning building, coordinates, role and connections.

### Other requested overlays

Numbers in a list of lower bounds are inclusive, with the last band open-ended. Preserve the listed special cases. Use `inspect_cell` for individual readings. These are board conventions, and custom bands need not be exact game thresholds.

| Overlay | Agreed representation |
|---|---|
| Oxygen | 3 very breathable, 2 breathable, 1 barely breathable, 0 unbreathable gas. Dot for vacuum, solids and liquids. Use native gas classifications. |
| Temperature | Solids, liquids and gases. 0 below −100 °C. 1 through 9 then A, B, C start at −100, −20, 0, 10, 20, 30, 40, 75, 100, 200, 500, 1000 °C. Dot for vacuum. Dashboard follows ONI colors. |
| Germs | Two boards for type and population. F food poisoning, S Slimelung, Z zombie spores, P floral scent, R Radioactive Contamination, X other. Dot for none. Digits 1–9 count decimal digits capped at 9. Multiple sources use * on both boards with per-source type, source and count. |
| Light | 0 dark. 1 through 9 then A start at 1, 100, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000 lux. |
| Decor | 0 neutral, a–e negative, A–E positive. Magnitudes start at 1, 30, 60, 90, 120. |
| Radiation | Spaced Out when enabled. 0 none, 1 above zero and below 25. 2 through 9 then A start at 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000 rads per cycle. |
| Rooms | One classification board and its visible-symbol legend only. Use one permanent symbol per specialized room type and `.` for outside or miscellaneous. Omit room IDs, sizes, coordinates, footprints and all other per-room records. |
| Farming | One board for all visible plants. Show `W` for wilted or `S` for Halted Growth before showing growth or activity. Otherwise use `0`–`9` for tenths of growth, `H` for harvest ready and `A` for healthy plants without a harvestable growth cycle. Use `.` for a revealed cell with no plant. Use `inspect_cell` for player-visible growth progress and causes. |
| Priorities | Separate existing-building and pending-order boards. `priorities.orders` includes all visible pending orders, including utilities, even when no utility overlay is selected. 1–9 standard, ! yellow alert, * overlaps with individual details, dot inapplicable. |
| Materials | One board per requested category, each with its own dictionary. Ten categories available. No `All` option. |

**Priority overlap check.** Request `priorities.orders` alone for a cell with a tile at priority 5, a liquid pipe at 7 and a wire at 9, all pending. Show `*` and return each order with its own ID and priority. The default Orders board still shows only the tile order at this cell.

Room legend — B Barracks, U Luxury Barracks, P Private Bedroom, L Latrine, W Washroom, M Mess Hall, G Great Hall, Q Banquet Hall, K Kitchen, C Massage Clinic, H Hospital, E Power Plant, F Greenhouse, S Stable, A Laboratory, R Recreation Room, D Park, N Nature Reserve, X reserved.

**Farming check.** At 75% growth, a healthy crop shows `7`. At the same growth percentage a crop with Halted Growth shows `S` and a wilted crop shows `W`. Once healthy again at 75%, it shows `7`. A healthy plant without a harvest cycle shows `A` and follows the same health rules.

### Outstanding map decisions and checks

1. Test a visible material with its symbol omitted from one matching filter. Verify `@` and its identity there, its usual symbol in another assigned filter, and `*` with both identities when a second matching source shares the cell. Behind fog, verify `?` and no identity or legend entry for the hidden material.
2. Settle fields for each record type, precision for aggregates with no native total and fog edges. Compare readings against the player display across unit changes. Verify that requesting all supported boards at 80 × 60 returns every board once. Verify viewport alignment, world switching, boundary behavior, preservation after failed requests and reset on a fresh run. Finalize the input, output and error schemas. Avoid exposing hidden identifiers or aggregate data. Upstream defaults are reference only.
3. Test against visible examples including shared initials, conflicting orders, replacement tiles, missing bridge segments, crossed networks, blueprint ports, adjacent same-type rooms and mixed contamination. Validate equal character counts per row across boards and no reconstruction of hidden information. Test a bridge with just one endpoint in view and a room spanning the viewport edge. Verify that the hidden endpoint is absent and that Rooms returns only the viewport grid and its legend, with no per-room records even when the game shows a total size. Check the same visible area before and after changes behind fog.
4. At #8 revisit material search, how it relates to the Materials boards and bulk `inspect_cell`, and what information the player can access. No direct material search decision yet.

## Wider review

Reference [upstream schema](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/blob/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/tools/oni-tools.json) and [API source](https://github.com/ZAHOASPLUS/oni-ai-colony-agent/tree/783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0/mod/Source/Api). Review in this order. Group the decisions for each tool into one proposal for review.

| Positions | Tools in order |
|---|---|
| 1–7 | get_map, get_status, inspection (inspect_cell, inspect_id, inspect_dupe), get_resources, get_buildable, get_events, get_orders |
| 8–13 | find, list_buildings (excluded), get_research, get_progress (deferred), get_skills, get_printables |
| 14–18 | dig, build, cancel, build_path (merged into build), deconstruct |
| 19–23 | set_priority, harvest, sweep, mop, configuration (discovery and configure) |
| 24–27 | chore preferences (get_chore_priorities, set_chore_priority), schedules (get_schedules, set_schedule), learn_skill, move_to |
| 28–30 | set_research, choose_printable, reject_printables |
| 31–34 | batch, advance (finish get_events here before implementing it), wait, set_speed |
| 35–37 | get_lifecycle, load_save, save_checkpoint |
| 38 | get_reports (reviewed alongside get_status) |

The 38 review positions include merged and excluded tools. First Night also adds `run_script` and five workspace operations outside that order. Review 3 splits inspection into three tools. Reviews 23–25 pair observation and editing. First Night includes positions 2–5, 7, 10, 23–25, 28 and 38. Positions 1, 6, 14–16 and 31–32 are also in the provisional First Night set. Keep planned, deferred, excluded and runner-only tools separate. Verify actual dispatch restrictions as well as the published schema.

For the current objective, runner limits and submission rules, see [First Night phase one](#first-night-phase-one). Preserve native placement, ordered partial batches and player-visible observations. No strategic helpers.
