# BenchRunner: one colony copy, one session with the tools of a profile

`game\BenchRunner.exe attend rehearse` plays a fixed script. `attend trial` plays one Codex subscription session. Both use the same server, tools,
limits and controller, each on its own fresh copy of the save.

**Every run begins with the same warm-up**, whatever the config, the profile or the objective: exactly 15 game seconds at 1x after the save is loaded and before the agent gets the colony. ONI counts the stock only when time
passes. The warm-up is outside the simulated time, the real time and the tokens of the run, and there is no setting for it.

## Choosing an experiment

Without options it is the five-cot run that worked live on December 26, 2026: profile `baseline-v1` (six tools), test1, GPT-6.2 Sol low, web on, 3x after the
warm-up, 300 game seconds, 100000 tokens, 15 minutes. `--config` picks another file, `--set` changes single values. No rebuild is needed.

```powershell
cd windows\bench-runner
python -B agent\config.py list                                         # what there is
python -B agent\config.py show --set effort=high                       # the exact settings, tools and file hashes
game\BenchRunner.exe preflight                                         # the default. Starts nothing
game\BenchRunner.exe preflight --set web=false --set game_seconds=600
game\BenchRunner.exe attend trial --config my-run                      # configs\my-run.json. Starts ONI, needs the approvals below
```

`configs\map-v1.json` is the same run with the tools of `map-v1`, and `configs\first-night.json` is another task, see below. A new config needs only a file, for example `configs\my-run.json`: `{"based_on": "five-cots", "effort": "high", "tokens": 200000}`.

| Key | Values |
|---|---|
| `profile` | a file in `profiles/`: the MCP server, its exact tools, base instructions, and the bridge calls it uses |
| `objective` | a file in `objectives/`: the tools it needs, then the prompt with `{game_seconds}`, `{tokens}`, `{wall_minutes}`, `{map}`. With a file `<name>.json` beside it the game judges the attempt, see [First Night](#first-night) |
| `save` | a name in `saves.json`: path, SHA-256, duplicants, and the seed if it is known |
| `model`, `effort` | must be in the installed Codex. The account is asked when a run starts |
| `web` | `true` or `false` |
| `speed` | 1, 2 or 3 |
| `game_seconds`, `tokens`, `wall_minutes` | 1 to 1800, 1000 to 2000000, 1 to 120 |

`--prompt <text file>` replaces the prompt of an objective with an evaluation, with the same `{names}` for the budgets. The rules stay the same, `config.json` keeps the exact text, and the result
has `custom_prompt: true`.

Anything unknown, missing, out of range or not matching (tools, save, bridge, model) prints `INVALID` and stops before a session exists. Nothing is replaced by
a default. The session folder gets `config.json` with every value, version and file hash. The contestant uses only that file and refuses if anything changed.
The 50% usage-window guard, the subscription check and the approvals cannot be configured.

## The profile `map-v1`

The six tools of `baseline-v1`, all but `dig` and `wait` unchanged, a `dig` for whole rectangles, `advance` instead of `wait`, `get_events`, `batch`, `build`, `cancel`, `deconstruct`, `set_priority`, `harvest`, `sweep`, `mop`, `move_to`, and `get_map`, `get_status`, `get_reports`, `get_resources`, `get_buildable`, `get_orders`, `find`, `get_research`, `set_research`, `get_skills`, `learn_skill`, `get_chore_priorities`, `set_chore_priority`, `get_schedules`, `set_schedule`, `get_printables`, `choose_printable`, `get_configure`, `configure`, `inspect_cell`, `inspect_id`, `inspect_dupe`, `run_script` and five tools for files as designed in [`research/mcp-design.md`](../../research/mcp-design.md). Choose it with
`--config map-v1`, which also has the objective with `advance` in its text. `--set profile=map-v1` alone is `INVALID`, because the objective of the baseline needs `wait`. The default stays `baseline-v1` with its `wait`, unchanged. **It has only been tested offline. Its first live run should be watched, and compared with the screen.**

- `game/MapReader.cs` reads one rectangle inside ONI, only cells and objects the player can see. `game/StatusReader.cs` reads the sections of
  `get_status`. Both are partly adapted from an MIT project: `game/THIRD_PARTY_NOTICES.md`. `game/ReportReader.cs` reads the Daily Reports
  and `game/ResourceReader.cs` the Resources panel. `game/BuildReader.cs` reads the construction menu. `game/ResearchReader.cs` reads the research screen and selects a technology there. `game/SkillReader.cs` reads the Skills screen and teaches a skill there. `game/ChoreReader.cs` reads the Priorities screen and changes levels there. `game/ScheduleReader.cs` reads the Schedule screen and changes schedules there. `game/PrintableReader.cs` opens the screen of the Printing Pod, reads its cards and chooses one there. `game/DigArea.cs` places dig orders on a rectangle. `game/BlueprintOrder.cs` places blueprints with the construction menu. `game/CancelOrders.cs` takes orders back. `game/DeconstructOrder.cs` marks finished buildings for deconstruction. `game/PriorityOrder.cs` sets priorities. `game/HarvestOrder.cs` sets whether plants are harvested when they are ripe. `game/SweepOrder.cs` marks loose items for sweeping, and `game/MopArea.cs` places mop orders on a rectangle. Both are partly adapted from the same MIT project. `game/MoveOrder.cs` sends duplicants to a tile and has loose items brought there.
  `game/Controls.cs` lists the settings of one object with the setters of its panels, `game/Actions.cs` its buttons that do something once, and `game/Configurator.cs` checks and
  applies a request. `game/NotifierWatch.cs` notes when an Automated Notifier triggers. `game/AdvanceWatch.cs` takes the snapshot before an advance, looks at the conditions after every update of the game, stops it, and writes down the
  events. `game/Endings.cs` tells how orders end.
  `game/InspectReader.cs` reads the records of the three inspection tools, `game/OrderReader.cs` the orders of a world and `game/FindReader.cs` the things of one kind in a world. All find objects with the code of the map, so they see the same things.
  `game/Errands.cs` tells which settings and buttons still wait as an order, and `game/Identity.cs` gives every object and order the key behind its ID.
- `agent/map_boards.py` validates requests, keeps the short IDs and draws the 41 boards. `agent/colony_status.py` does the same for `get_status`,
  `agent/daily_reports.py` for `get_reports`, `agent/resources.py` for `get_resources`, `agent/buildable.py` for `get_buildable`, `agent/orders.py` for `get_orders`, `agent/find.py` for `find`, `agent/research.py` for the two research tools, `agent/skills.py` for the two skill tools, `agent/chores.py` for the two tools of the Priorities screen, `agent/schedules.py` for the two of the Schedule screen, `agent/printables.py` for the two tools of the Printing Pod, `agent/dig.py` for `dig`, `agent/build.py` for `build`, `agent/cancel.py` for `cancel`, `agent/deconstruct.py` for `deconstruct`, `agent/priority.py` for `set_priority`, `agent/harvest.py` for `harvest`, `agent/sweep.py` for `sweep`, `agent/mop.py` for `mop`, `agent/move.py` for `move_to`, `agent/configuration.py` for the two configuration tools and `agent/inspection.py` for the three inspection tools. `agent/map_server.py` is the server.
  `agent/advance.py` is for `advance`, with `agent/notifiers.py` for the views after a zoom, `agent/events.py` for `get_events` and `agent/batch.py` for `batch`.
- `world` picks a planetoid or a rocket interior by its number: 1 is home, others are numbered when they can first be viewed. `get_status` lists them. `Worlds` in
  `MapReader.cs` keeps the numbers for a run, for both tools.
- The current world, a viewport per world, the IDs and the information alerts given so far are in `map.state` in the session folder. Every raw reading stays there as
  `map.<n>`, `colony.<n>`, `reports.<n>`, `resources.<n>`, `buildable.<n>`, `orders.<n>`, `find.<n>`, `research.<n>`, `skills.<n>`, `chores.<n>`, `schedules.<n>`, `printables.<n>`, `dig.<n>`, `place.<n>`, `cancel.<n>`, `deconstruct.<n>`, `priority.<n>`, `harvest.<n>`, `sweep.<n>`, `mop.<n>`, `move.<n>`, `configure.<n>`, `inspect.<n>` or `advance.<n>`. `advance` can move the views and the current world, and notes the file with the events. `get_reports`, `get_resources`, `get_buildable`, the research and the skill tools change none of the rest. `get_orders`, `find`, `get_events`, configuration and inspection only add IDs for what they name, `get_chore_priorities` one for each duplicant, `get_schedules` one for each schedule and duplicant, `set_schedule` one for a new schedule, `get_printables` one for an offer, and `build` one for a single blueprint and for the orders in `canceled_with_blueprint`. `choose_printable`, `dig`, `cancel`, `deconstruct`, `set_priority`, `harvest`, `sweep`, `mop`, `move_to` and `set_chore_priority` change none of it.
  `alarms` has every trigger of an Automated Notifier.
- `get_status` gives numbers with the digits the game shows. `contract.ps1` checks the formats in the installed game. Three things to know:
  - The game shows no overall research percentage, only the bar on the research button. `progress_pct` is that bar.
  - The Printing Pod counts in tenths of a cycle until the last 100 seconds, so `remaining_seconds` moves in steps of 60 until then.
  - The severity `info` is every notification that is not a warning: good news, messages, events and tips. The game removes some by itself after a while. One that comes and goes during an
    `advance` is only in `get_events`.
- `get_reports` gives the cells of the Daily Reports screen, formatted by the game itself. `contract.ps1` checks how the installed game fills them. To know:
  - The game closes a report at nightfall (second 525) and opens the one of the next cycle. During the night Today therefore has the number of the coming cycle.
  - A breakdown has the lines that the arrow unfolds, then the hover texts. Its columns are the four of the design and a fifth, `under`: the unfolded line that a hover text
    belongs to, or null for the whole row. Hover lines have no `net`, and their `removed` keeps the minus sign that the game shows there.
  - All 15 rows are always there. The game hides Attribute Increases while it is zero. It also has four more lines, shown only when not zero, that the design does not
    list: Diseases Contracted, Restroom Accidents, Toilet Emissions and Sublimation. They are not returned.
  - Any number of cycles can be asked for at once. Only `answer_tokens` below limits the answer.
- **Names are those that the player reads**, with spaces and the game's own upper and lower case: "Storage Bin", "Copper Ore", "Carbon Dioxide", "Unbreathable". An input takes the same names and ignores case and spaces. What has no name in the
  game is `unnamed`. A key of the game is in no answer. A script or an analysis of runs before profile version 1.20.0 that compares names has to change: building types had no spaces (`StorageBin`), map legends were in small letters, circuits
  were `idle` and `active` (now `Inactive` and `Safe`), an injury was `scuffed` or worse (now `Minor`, `Moderate`, `Severe`), and `get_research` had the empty `materials_` columns.
- `get_resources` gives the rows and the column Available of the Resources panel, without opening it. `contract.ps1` checks how the installed game fills them. To know:
  - Available is what the game has counted in that world, without what is reserved. The game usually reserves a material, not its category, so a category can show more than its rows together. For food the
    panel does not subtract reservations.
  - The panel has a row for every resource that was ever discovered, also in another world, and also with 0. Folded categories, the search field and pinned rows make no difference here.
  - Items under the fog count, as on the panel. The answer has no places.
  - A name that is not in the panel is an error for the whole call. The words are the same for a resource that does not exist and one that was not discovered. Upper and lower case and spaces make no difference.
  - `available` is null where the panel shows "...": the game has not counted that world yet. That can last in a world where nothing has ever been lying around. The design does not mention it.
  - The unit is always `units` for counts, also for 1, and `kcal` for food. If the game is set to pounds, this still gives the digits of the metric display.
  - The game counts one kind of item per frame. The runner waits for a full count of the home world before each reading. A world with more kinds of items can be a moment behind, as on the panel.
- `get_buildable` gives what can be built now: the entries of the construction menu that have a button, in their order, without opening it. `contract.ps1` checks how the installed game fills the menu. To know:
  - An entry that still needs research is not in the reading at all. A name of one is refused with the same words as a name that does not exist. The sandbox and instant build unlock everything, as in the game.
  - Rocket modules are not in the construction menu but in the panel of a Rocket Platform. They come last, in the category `Modules`, which is what that panel calls itself, and only once the platform is unlocked.
  - `available` is the number of the construction menu. It has no reserved material and is rounded to whole kg. Unlike the Resources panel, this menu counts a planetoid together with the rockets that belong to it, so for these
    the number can be higher than the one of `get_resources`.
  - Only discovered materials are choices, as in the menu. An ingredient without any gives one row with `material` null.
  - w, h and the ports are for the way a building is first placed. Three start turned: the memory toggle, the ribbon reader and the radbolt joint plate. Their first orientation says so.
  - `details` has the texts of the info panel in the units that the player has set in the game. The columns of `buildings` and `material_details` always have the units in their names or in the description of the tool.
  - Each call reads the whole menu, with details also the texts of every entry. How long that takes in a real colony has not been measured.
- `get_orders` lists every visible order of a world, wherever the view of the map is. To know:
  - What a filter leaves out, and what is behind the fog, takes no ID.
  - Automatic harvests are left out. The game starts one for every ripe plant that is set to be harvested when ripe, which is so from the start, and it is the same errand that the player gets who orders the harvest of a ripe
    plant. So `Mod.cs` notes which errands the harvest tool and the button of the plant ask for. An order from before the run counts as automatic, because the save does not tell. The map and the inspection tools still show
    every harvest that is going on.
  - `configure` is a setting that waits, or a one-time action that somebody still has to carry out, such as `empty_storage`. It counts once, also if several objects show the button: a launch belongs to the platform. Settings that share one errand of the game share one order. Three need no duplicant and have `priority` null: a switch that changes by itself as soon as time runs, the call for a rocket
    crew, and a launch. A door that automation is switching is in `pending_configuration` but is no order, because nobody asked for it.
  - `inspect_id` of such an order has the ID of the building in `building_id`, and what was asked for in the table `requested_changes`. An action has the setting `action` there, with the name that it has in `configure`.
  - On the boards of `get_map` these orders are W wrangle, A attack, I disinfect, E empty pipe and C configure. The design leaves the letters open. One on a pipe, wire or rail is on the board of its orders and not on the
    default one.
  - Not listed: a single repair, for which the game has no order. Moving an item to another place and dismantling a ruin that is not a building, which are not in the design. A landing, which is a choice of the destination.
    Buttons that switch something on until further notice, such as `enable_autoharvest`. Emptying that a full toilet or desalinator starts by itself. Work without an order, such as deliveries.
  - `"incomplete":true` when a control could not be read, so that a `configure` order may be missing.
- `find` lists the visible things of one kind in a world, wherever the view of the map is. It never moves the view, and there is no separate list of buildings. To know:
  - The game side reads the whole kind, and `agent/find.py` chooses by name and view, sorts, counts and limits. Only the rows that are returned take IDs. `total` is the number before `limit`.
  - The order is that of the map: by the first visible tile, from the top down and from left to right. With `x` and `y` it is the squared distance to the nearest visible tile, and with `viewport_only` only tiles in the view count.
    `x`, `y`, `w`, `h` in the row are always those of the whole thing, as on the map.
  - A name matches the column `type`, or the name that the thing has in the game. Case and spaces are ignored, as everywhere where a name is given.
  - `element` has the solid tiles of the ground, liquids, gases and vacuum, without solid tiles that a building made. `geyser` is everything with the game's part Geyser, also vents and volcanoes. `feature` is the rest on the
    building layer that nobody built. A joint plate is a `building` and a `utility`, as for `inspect_cell`. An egg is `debris`.
  - `stored` has the stacks that the storage panel of a building lists, with the ID of the building and none of their own. What a duplicant carries, what a pipe holds and what waits at a construction site is not in it.
  - `viewport_only` is refused for a world that `get_map` has not shown yet, because it has no saved view.
  - `"incomplete":true` when the contents of a building or another thing could not be read.
  - Each call reads the whole world. How long that takes in a real colony has not been measured, and an answer such as every tile of Oxygen can be very long.
- `get_research` shows the queue and the research tree, and `set_research` selects a technology. Both use the names of the game as the only keys. To know:
  - There is a pair of columns for each type of research that the game shows: Novice (`basic`), Advanced (`advanced`) and Applied Sciences (`nuclear`, made at the building Materials Study Terminal). A colony whose technologies need
    the fourth type also gets a pair for Data Analysis (`orbital`, with Spaced Out) or Interstellar (`space`, without it). The filters make no difference to that. Which types each combination of DLCs has was not checked live.
  - Points are the two numbers under a technology on the research screen. For a completed one the screen shows the full cost as reached, also when the technology came without points.
  - Rows go by the queue for `current`, otherwise from branch to branch as on the screen, then by tier. An unknown name is an error even if the scope would leave it out. Case and spaces are ignored, as for `get_buildable`.
  - `unlocks` has the names of the screen. A building's name is its `type` in the other tools.
  - `set_research` calls what a click on a technology calls, so the game replaces the queue and adds the unfinished prerequisites. A click on a queued technology would take it out of the queue instead. The tool never does that:
    the same target again gives the same queue, and a queued prerequisite shortens the queue to what that one needs. A completed technology is refused before the game is asked.
  - The game greys out the research screen until the colony has a research building. The design has no such rule, so `set_research` works without one, and `missing_research_building` names it.
- **IDs** are one sequence of whole numbers for a run: objects and orders, every world and every tool. A number is given once and never again, also after the server starts anew. The agent side keeps them in `map.state` by a key from
  `game/Identity.cs`. To know:
  - The game's own numbers can come back: Unity may give the number of a destroyed object to a new one, and a sweep gets a handle that was used before. `Identity.cs` notices a second object with the same number, and takes the unique
    number of the errand for an order. A sweep, an attack and the request for a suit have none, so `Mod.cs` counts them where the game marks them, also between two readings. This is only so with the readings of `map-v1`.
  - An order has its own ID, apart from its target and from other orders on it. A blueprint is the order: the finished building is a new object. An order that is given again after a cancel is a new one. A valve that is asked for another
    flow keeps its errand, so also its ID. A door gets a new errand and a new ID.
    The same holds if the game itself ever replaces an errand: a new ID, never a shared one.
  - An ID that stands for nothing any more is `object_unavailable` in every tool, also if something new is in the same place. `not_configurable` is only for what is there: an order that still waits, or an object without settings.
  - A critter that grows up is a new object for the game, but keeps its ID. The game names the adult to the baby just before it removes the baby, and `Mod.cs` listens to that. Where the game does not say so, for example for an egg
    and what hatches from it, the new object has a new ID.
  - A run is one process of the game. Nothing here carries over to a second one.
- `get_skills` shows the skill trees of the duplicants in `ids`, and `learn_skill` lets one duplicant learn one skill. Skills and groups go by the names of the game. To know:
  - An ID without a skill tree is a row in `errors`, as in `inspect_dupe`, and the others are still returned. `errors` is left out if it is empty. A dead duplicant is `object_unavailable`, because the Skills screen has only the living.
  - **Bionic Duplicants are left out for now, as the design says.** Both tools answer `bionic_not_supported` for one, and skills that only they can learn are not in any tree.
  - `reason` is what the screen says about a skill that cannot be learned, one reason at a time: a trait, then a missing prerequisite, then missing points. So a duplicant without points can still show the prerequisite as the reason.
  - Interest and morale are not reasons. The screen warns when a duplicant would need more morale than it has, and lets it learn. `morale_cost` is what the skill adds to `morale_required`, and 0 for a granted one.
  - `granted` is a skill that the duplicant has without having learned it, for example from a trait. The scope `mastered` has these too.
  - `tier` is the number of the game, which starts at 0. Rows go by group as on the screen, then by tier.
  - `benefits` has the lines under a skill on the screen. For a skill that unlocks buildings these are the names of the buildings, as the game shows them.
  - An unknown name is an error even if the scope would leave it out. Case and spaces are ignored, as for `get_buildable`.
  - `learn_skill` checks and calls what a click on the skill does. It never buys a prerequisite, and a purchase that is refused leaves the earlier ones as they are.
- `get_chore_priorities` shows the Priorities screen, and `set_chore_priority` changes levels there. To know:
  - The columns are those of the screen in its order, with its names: 16 in Spaced Out, and 15 without it, because Rocketry is only there. `Relaxing` is a category of the game that the screen does not show.
  - The levels are the game's own: 0 Disallowed, 1 Very Low, 2 Low, 3 Standard, 4 High, 5 Very High. The tooltips of the screen show ten times as much. 0 is the choice of the player, and null a trait that rules the category out. The game keeps a
    level behind such a trait. It is not shown and cannot be set, as on the screen.
  - The rows are the living duplicants, also bionic ones, and then those who are inside something, such as a rocket capsule or a lander. The game does not let the player change those, so they are `not_adjustable`, which is not in the design. **Such a
    duplicant is another object for the game while inside, so it has another ID there**, and later perhaps a third one. The screen's row for new duplicants is left out, because it is nobody.
  - An ID of something else that can be seen is `not_duplicant`, as in the skill tools. A trait that rules a category out is `incapable`. In the errors of `set_chore_priority` the `category` is null if the failure is about the duplicant.
  - All names and levels are checked before the first change. An unknown category is an error with the list of the categories. Case and spaces are ignored.
  - Enable Proximity, Reset Priorities and the levels for new duplicants stay untouched, see `contract.ps1`. If proximity is on, new duplicants arrive with other levels than 3. The game does that.
- `get_schedules` shows the Schedule screen, and `set_schedule` changes schedules there. To know:
  - **In the installed game a schedule can have several rows of 24 blocks, and follows one row a cycle.** The game's own Default Bionic Schedule begins with three. The design knows only one row. `blocks` has all rows one after another, `current_row` is an additional column, and `current_block` is the block of the
    day from 0 to 23, which is the same for all schedules. With one row everything is as in the design.
  - The only other setting on the screen is Shift Alarms, here `shift_alarms`. The game sounds the alarm when work begins or ends, not at every change. The buttons to copy a schedule or a row, to rotate a row and to swap rows are covered by `blocks`. The
    code of the screen still has a reset to the default blocks, but no button calls it.
  - The letters are fixed (`B`, `W`, `D`, `S`), and their names come from the game. There are no other activities, see `contract.ps1`.
  - The key of a schedule is a number of its own, because it is no object of the world. It stays for every change, and a deleted one never comes back. Other tools answer `object_unavailable` or the like for such an ID.
  - `create` clicks Add New Schedule and then sets what was given, so without `name`, `blocks` or `shift_alarms` it is what a player gets: "New Schedule", the default blocks, no alarms. It begins at its first row. Names can be used twice.
  - `delete` is the game's own: everybody goes to the first schedule that is left, which is in the answer (`moved_to`, `dupe_ids`). The game does nothing for the last schedule, so that is `last_schedule`. An ID of something else is `not_schedule`.
  - A duplicant inside something, such as a rocket capsule, can be moved as on the screen. **Such a duplicant is another object for the game while inside, so it has another ID there**, as in `get_chore_priorities`.
  - The game deletes a row only through its open screen. `set_schedule` takes rows away as that does: the current row stays, or becomes the last one. Then it tells the screen to build itself again, because that keeps its old rows otherwise.
  - The screen may show a warning about activities without a block ("Scheduling Issues"). Whether the installed layout has that text cannot be seen in the code. It says nothing that `blocks` does not say, so it is not in the answer.
  - Names have at most 64 characters, as in `configure`, and a schedule at most 100 rows. The game has no limit for either in its code.
- `get_printables` shows the cards of the Printing Pod, and `choose_printable` takes one or rejects them all. To know:
  - **The cards are ONI's own.** The game rolls them when its selection screen first opens, and makes them at the end of that frame. So the first `get_printables` of an offer opens that screen, waits for
    all cards, reads them and closes it. **Whether the game does this without graphics has not been tried live.** If the cards do not come within 8 to 15 seconds, the tool answers `The printables are unavailable.`, `calls.log` says that
    the native cards were not generated, and the offer cannot be read any more in this run. Nothing is rolled instead.
  - Later calls return what was read, while the screen still has the very same cards. `get_status` never opens the screen.
  - The screen pauses the game once more while it is open. A call that does not end with the screen closed and the bridge's one pause left ends the run.
  - The offer gets its `offer_id` from the same numbers as objects and orders, and only when its cards are returned. So nobody can choose or reject without having asked for the cards. A script counts too.
    An offer from before a load, a choice or a replacement is `offer_expired`, and an ID that is no offer is `offer_not_retrieved`.
  - `choose_printable` opens the screen again for the pod that is to deliver, takes back what is still selected, selects the card, checks it and clicks the button of the game, or the two buttons of a rejection.
  - `attributes` has all values on the card, also 0. Traits and reactions go by their names, without the descriptions.
  - **Bionic Duplicants are left out for now, as the design says.** The card is there as `bionic_dupe` with its name, so the numbers of the others stay right, and choosing it is `bionic_not_supported`.
  - If the only Printing Pod does not work, the game does not open the screen. Then `available` is false and `next_in_seconds` null, even if `get_status` says ready.
  - The controller expects one duplicant more after such a choice. Any other change while the game is paused still ends the run.
- `dig` orders the digging of a rectangle with signed lengths and answers with counts. The call to the game is `dig_area`. `baseline-v1` keeps its `dig` for one cell. To know:
  - **It does for each tile what a drag of the player's dig tool does**, as traced in the installed game: it asks whether the tile is revealed and then has the game's own dig action mark it. A drag gives
    no order for unrevealed tiles, so there is none here either. They are only counted in `unrevealed`, and nothing else is read about them.
  - It does not move a real box, because that only reaches the world on the screen.
  - **An order that is there already gets the priority of the call**, also the 5 that holds without one. It keeps its ID and counts as `already_marked`.
  - **Plants are marked for uprooting**, as with the filters that the tool starts with. One revealed tile of a plant in the rectangle is enough. As with the tool, the order keeps the priority of the plant. The answer has no count for them:
    the design only proposes `uproot_marked`. `get_orders` shows them. The natural background behind open tiles stays, as with the tool's own default.
  - `undiggable` are built tiles and those with a hardness of 255. The game lets the tool mark the latter, and the marker takes itself back at once.
  - `insufficient_skill` counts the new orders on which the game itself shows that nobody in that world has the skill. A new order starts one frame after it was placed, also while the game is paused, and shows this from then on. If
    one has not started after 30 frames, the value is null.
  - The agent side cuts numbers down to what can matter, and the game side clips them to the world. A large rectangle is spread over several frames of about 50 ms. How long thousands of orders take in the real game has not been measured.
  - If the game fails after an order may have been placed, the run ends, as with the other orders.
- `build` places one blueprint at `x`, `y`, or those of a drag along `path`. The calls to the game are `place` and `drag`. `build_cot` of `baseline-v1` stays beside it, unchanged. To know:
  - **It works the construction menu and its tools**, as traced in the installed game: it presses the button of the building, chooses materials, direction and priority there, and clicks or drags with the tool that the menu hands over.
    So the default materials, the check of the place, replacements, connections and the order are the game's own. Nothing here chooses a material, a place or a way around something.
  - The default materials are what the menu selects: the last choice for this building in this world while there is enough of it, otherwise by the game's rule for the stock, which keeps a few materials for last. The menu remembers each
    choice, also one of `build`. A material that is named and short is refused, never replaced.
  - **It builds in every world that the player can view.** The menu, its stock and its tool belong to the world that the game shows. So for another one the helper shows that world while the game is paused, waits until the game has
    counted the stock there, builds, and shows the first one again, also after a refusal or a fault. If it cannot go back, the run ends. The game itself keeps the place and zoom of its camera for each world. The view of `get_map` is
    something of the agent side and does not change. `contract.ps1` checks that nothing else switches worlds. **This switch has not been tried live.**
  - **In the fog it does what the tool does by hand.** The tool only asks whether the tile at the mouse is revealed. The rest of the building can be hidden, and the reason of a refusal is the one on the card at the mouse, which can
    then come from a hidden tile. Nothing beyond that card is told: `canceled_with_blueprint` and the counts leave out what only the fog hides.
  - `canceled_with_blueprint` has the digs and uproots under the new blueprints that somebody ordered before, if the player can see them. They stay in force. The game removes what is left of them when the blueprint is cancelled or done, also an
    uproot under a wire or pipe. What the blueprint ordered for itself is not in it. A dig under a blueprint takes the priority of the blueprint, an uproot keeps its own.
  - `x`, `y` is the bottom-left tile of the building as it will stand. The points of `path` are where the mouse is, which is the tile that the game counts from. A drag starts there, so its spacing is that of a player.
  - A drag is a click on each tile for buildings and tiles, because that is what the tool does. All clicks of about half a second go into one frame, since the menu can take the tool away between two frames. That happens if the
    material has run out or if there can only be one of the building. The rest counts as `skipped` then, with a `reason` for the first case. Within one frame the game would put the next building over one that can be turned and has not
    started yet, so those tiles are left out here.
  - A line is drawn with the button down and placed when it is released, in one frame. The game connects neighbors in the path, not neighbors on the map. It takes the last tile away when the path goes back, and does not join a path that
    crosses itself. A drag that meets unrevealed tiles is released before them and pressed again behind them. In one piece the game would join both sides around a hidden corner, or do nothing if the first tile is hidden.
  - `joined_existing` counts tiles with a line, or its blueprint, whose connections changed. Those of a finished line change at once, without an order. `skipped` are the tiles of the path without a new blueprint or connection.
  - The game asks for the material when the tool is taken, not for each tile. So a drag can place more than the stock is for, and the rest waits.
  - Each call first waits until the menu has looked at all buildings again, about 50 frames. A script with very many calls of `build` can reach its 150 seconds. A drag is one call.
  - If the game fails after something may have been placed, the run ends, as with the other orders. Afterwards the menu is closed and has the priority from before.
- `cancel` takes back the orders in a rectangle, by the rules of `dig`, or those with the given IDs. The calls to the game are `cancel_area` and `cancel_ids`. To know:
  - **It cancels single orders, not tiles.** The cancel tool of the game sends one event to everything on a tile, and every order of an object listens to it. `CancelOrders.cs` calls what the listener of the chosen order calls, so a building
    can keep its deconstruction while its disinfection is cancelled, and a pile keeps the other sweeps. `contract.ps1` checks these calls in the installed game.
  - It finds orders with the code of `get_orders`, so it sees the same ones. An order in the fog is neither cancelled nor counted, and its ID says `object_unavailable`, like one that is gone.
  - Only orders that are gone afterwards count. A blueprint, a dig and a mop go away in the next frame, and the call waits for that, 30 frames at most.
  - **A dig or an uproot that a blueprint needs cannot be cancelled alone.** The blueprint would order it again at once. By ID the reason is `needed_for_build`, which is not in the design. With its blueprint it goes, also if somebody had
    ordered it before the blueprint, because the game removes every dig and uproot in the area of a cancelled blueprint. One that was not chosen itself is not counted then.
  - What waits in a setting is taken back with the same control: it is set to what holds now, or its button is pressed again. For a button in the menu or on the side it is the one that begins with Cancel. A setting that was applied stays.
  - **The game has no way back** for cleaning a toilet, emptying a desalinator, defrosting a friend, a bioscan and a chosen work of art. By ID the reason is `not_cancellable`, which is not in the design either.
  - A harvest is the setting of its plant in the game. Cancelling one turns the setting off, as in the game. Harvests that only come from the setting are not orders of the player and stay.
  - A dig goes away without the short animation, as when the game removes a world. The animation runs in real time.
  - If the game fails after something may have been cancelled, the run ends, as with the other orders.
- `deconstruct` marks the finished buildings in a rectangle, by the rules of `dig`, or those with the given IDs. The calls to the game are `deconstruct_area` and `deconstruct_ids`. To know:
  - **The filters are those of the installed game:** `buildings`, `power_wires`, `liquid_pipes`, `gas_pipes`, `conveyors`, `automation` and `background`. The design also proposed `tiles`, but the menu of the deconstruct tool has no such filter.
    Tiles and ladders are on the layer of buildings there. So `tiles` is an error that says so. The game itself tells the layer of each building, see `contract.ps1`.
  - A few buildings are on a layer that no filter has: the oil well, the reef generator and the drill of an underwater vent. As with "All" in the game, they are only taken without filters, or by ID.
  - **Blueprints are not touched.** The tool of the game does not mark them either, but it gives them the priority of the drag. This does not. **It also differs for a building that was marked before:** the tool gives it the new priority, and here it keeps its own, as the design says.
  - The tool of the game also orders the demolition of ruins and takes down a few things that are no buildings, such as landers and clothes hangers. Here a ruin that is a building counts as `not_deconstructable`, and the rest is left out,
    because `get_orders` does not know such orders.
  - The game decides what can be taken down. Neither the Printing Pod nor a Mini-Pod can. A building that a blueprint is going to replace gets no order, without a word from the game. It counts as `not_deconstructable` too.
  - A building has one priority in the game. The one of a new order also holds for its other errands.
  - With `ids`, `errors` also names those that are `not_deconstructable`. The ID of an order, of something else than a finished building, or of something hidden says `object_unavailable`.
  - If the game fails after something may have been marked, the run ends, as with the other orders.
- `set_priority` sets the priority of everything in a rectangle, by the rules of `dig`, or of the given IDs. The calls to the game are `prioritize_area` and `prioritize_ids`. To know:
  - **The filters are those of the installed game:** `construction`, `digging`, `cleaning` and `duties`, as its menu says ("Duties" are the general ones). The game itself sorts each object, see `contract.ps1`. A building that is marked for deconstruction is `construction`,
    a storage bin is `cleaning`, and wild plants, geysers, farm plots and critters are `duties`.
  - **The game keeps one priority for an object**, so all its orders are one setting, and `changed` and `unchanged` count it once. IDs of other objects that have one, such as a marked critter, work too.
  - A farm plot and its plant are counted as one. The game passes a new priority of the plot on to the plant, and that of the plant on to the plot. After a save was loaded it only does the first, until something is planted there again. This does what the game does and does not repair it.
    As with the tool of the game, a rectangle over the plant alone does not change it. The ID of its order does.
  - A blueprint passes a new priority on to the digs it needs. They only count if they were chosen too.
  - `not_prioritizable` is for an object where the game shows no priority now, such as a wall tile without an order, for a duplicant, and for an order without an errand, such as a switch that waits.
  - The preferences of duplicants for kinds of errands are another thing. Nothing here touches them.
  - If the game fails after something may have been changed, the run ends, as with the orders.
- `harvest` sets whether plants are harvested when they are ripe, in a rectangle by the rules of `dig` or by their IDs. The calls to the game are `harvest_area` and `harvest_ids`. To know:
  - It works on every plant that has the setting in the game, wild or farmed, ripe or not, and on trunks. Plants without a harvest are skipped, or `not_harvestable` with `ids`.
  - **As with the player's tool, every chosen plant gets the priority**, whether the setting is switched on or off or was so before. Without one in the request that is 5. A farm plot and its plant share one priority, as with `set_priority`, and only the plant is counted.
  - **Switching it off also takes back an uproot that waits at the plant**, as with the tool, which sends the event that cancels everything. The numbers do not tell. A trunk without a harvest of its own does not listen to that event for its uproot, so there it stays, as in the game.
  - Switching it on orders a ripe plant at once. `get_orders` lists that, also if the setting was on before and the harvest was an automatic one. That alone counts as `unchanged`. What gets ripe later is automatic, also at the same plant.
  - Switching it off cancels a waiting harvest. This counts as `changed`, also if only the harvest was left. So does a new priority alone.
  - A trunk passes the setting on to its branches, also to ones that were not chosen. The answer only counts the chosen ones. A harvest that waits at a branch stays until the branch is chosen.
  - `harvest_when_ready` in the answer is the setting that was asked for, `true` or `false`.
  - If the game fails after something may have been changed, the run ends, as with the orders.
- `sweep` marks loose items that a duplicant is to bring to a storage, in a rectangle by the rules of `dig` or by their IDs. The calls to the game are `sweep_area` and `sweep_ids`. To know:
  - **It does with each item what a drag of the player's sweep tool does**, see `contract.ps1`: it asks whether the item can be swept, marks it, and gives it the priority. An item that was marked keeps its order and its ID, gets the new
    priority, also the 5 that holds without one, and counts as `already_marked`.
  - What the tool asks and does with an item follows the `Sweep` of oni-ai-colony-agent, see `game/THIRD_PARTY_NOTICES.md`. Three things are different: only items that the player can see are looked at, marks from before are counted apart, and
    an item that the game does not mark is not counted.
  - The items are the debris of `get_map`. What is stored, carried or inside a solid tile is not among them, and its ID says `object_unavailable`, like that of an order.
  - Critters and robots cannot be swept. In a rectangle they are left out. For the ID of loose debris that the game does not let the player sweep, the reason is `not_sweepable`, which is not in the design.
  - The game chooses the storage. An item without one that takes it is marked too, and `inspect_id` with the ID of the order then shows what the game says about that.
  - Several items can lie on one tile. Each has an order of its own, and `cancel` takes back single ones. The player's cancel tool takes back the whole pile.
  - If the game fails after something may have been marked, the run ends, as with the other orders.
- `mop` orders the mopping of shallow liquid in a rectangle by the rules of `dig`. The call to the game is `mop_area`. To know:
  - **The player's mop tool marks each tile itself**, see `contract.ps1`. `game/MopArea.cs` asks before that what the tool asks: liquid, a solid tile below, and at most the 150 kg that the game has as its limit. Exactly 150 kg still is an order.
    It reads the limit from the game, and only the description names it. An order that was there keeps its ID, gets the new priority, also the 5 that holds without one, and counts as `already_marked`.
  - The questions and the numbers follow the `Mop` of oni-ai-colony-agent, see `game/THIRD_PARTY_NOTICES.md`. It knows no fog, leaves out orders from before, and copies what the tool does instead of using it.
  - Liquid that is too deep and has no floor either counts as `no_floor`, because the tool says that first.
  - **Shallow liquid above a tile that is not revealed gets no order and is in no number.** The player's tool looks below anyway, so there an order, or its refusal, would tell what is hidden. If it is too deep it counts as `too_deep`, which
    the player sees. This is stricter than the game: reveal the tile below first, then `mop` takes the liquid.
  - An order goes away by itself when the liquid is gone or gets too deep. The game does this.
  - If the game fails after something may have been marked, the run ends, as with the other orders.
- `move_to` is the Move To button of duplicants and of loose items. It takes one of the two kinds in a call. To know:
  - It asks the game the same as the tool behind the button does, and a target that this tool calls "Unreachable" is `unreachable`. For a duplicant that is the way on foot as the game knows it at that moment, which it does not work out
    again while paused. For an item the game only asks whether the tile is free and in the same world, not whether somebody can get there.
  - **A tile that is not revealed is an error for the whole call.** The game does not ask that. This is stricter, so that no answer tells about the fog.
  - The errand of a duplicant is no order: it has no ID and no priority, and `get_orders`, `cancel` and `set_priority` do not know it. The game keeps one target for each, and a new one takes the place of the last.
  - An incapacitated duplicant still has the button in the game, but cannot walk. The tool says `incapacitated`. `not_movable` is something without the button at that moment.
  - The game puts one marker on the destination, for all items that go there. Each item is an order of its own with its own ID, but the marker has the only priority: a call sets it for all of them, and so does `set_priority`.
  - The order is at the destination, where the marker is, and not where the item lies. The symbol on the map is `V`. The inspection of an order has the ID of the item as `debris_id`.
  - For an item that is marked already the game shows a button to cancel in place of Move To. For another destination the tool presses that first, so it is a new order. With the same destination the order stays and gets the priority of the call.
  - Whole stacks only: the game has no setting for an amount. Who can carry less takes a part, which is then an item and an order of its own. The rest keeps its order.
  - The game takes a sweep of the item back when it gets the mark, and with it the sweep of its whole pile. `sweep` and `move_to` stay two different orders.
  - Critters and robots that the game can move are not covered, only duplicants and loose items.
  - **Seen in the code of the installed game, not tried live:** if several items wait for one destination and one of them is cancelled before a duplicant has begun, the game ends the common errand and makes no new one for the others. They stay
    marked. The same happens to a player. The tool leaves this as it is.
  - A new marker needs a frame to appear, so the first item of a call waits for it. If it does not come within 30 frames, or the game fails after something may have been ordered, the run ends, as with the other orders.
- `dig`, `build`, `cancel`, `deconstruct`, `set_priority`, `harvest`, `sweep`, `mop`, `move_to`, `configure`, `set_research`, `learn_skill`, `set_chore_priority`, `set_schedule` and `choose_printable` are the only ones of the thirty-one tools for reading, orders and settings that change the game. The first `get_printables` of an offer also makes the game roll its cards. `get_configure` lists what it accepts for one object. To know:
  - It covers the side screens of buildings and the menu buttons that switch something: storage, filters, sensors and other automation, doors and access, owners, recipes, planting,
    suits, rockets, looks. `contract.ps1` compares `Controls.cs` and `Actions.cs` with the installed game: every side screen and menu button is either covered or in its list of the others, every
    setter is one that those panels call, and the 20 fields without a setter are the ones that the panels write.
  - A request has exactly one of `settings`, `action` and `copy_from`. Anything else is `invalid_request` before the game hears of it, and the game side has the same rule.
  - **Actions** are named after the game's own button, so `empty_storage` is "Empty Storage". The buttons of a menu and of the shared list of side buttons are taken from the game, with their
    conditions. The other side screens have their conditions repeated in `Actions.cs`. Where the game asks "are you sure", the action is the yes: `fire` and `abandon_ship`. A launch with warnings
    is an action of its own, `launch_despite_warnings`. After an action the object can offer another one, such as `cancel_empty`.
  - **Copying** is what the player's copy tool does to one target. Both objects must be visible, and the game decides whether they fit and what is copied, which can include the priority. The answer
    has the settings that are different afterwards. A priority is not a setting of these tools, so it is not in the answer.
  - Four errors are added to the design: `invalid_request`, `invalid_action`, `action_unavailable` and `copy_unavailable`.
  - **Left out on purpose:** Orders that have a tool of their own, such as digging, deconstructing, sweeping, harvesting, moving and the priority. The change of building material, which is a
    construction order. Adding, changing and removing rocket modules, for the same reason. Settings and buttons of duplicants. Buttons that move the camera or open a window, such as reading a
    lore entry. The final step of the geothermal pump and entering the Temporal Tear, because the game then shows a film and stops the clock. Cargo that needs a landing place on the map: listed, but
    `unavailable`. Development and sandbox controls. Without the DLC, launching a rocket, which only the star map can do. The rocket on the star map has no ID, so its settings and actions are on its
    modules, its platform and its control station.
  - Current values are not in the answer of `get_configure`. `inspect_cell` and `inspect_id` return them in `configuration`.
  - `pending` means that the native control still waits, mostly for a duplicant: valves, doors, enabling, switches, planting, geotuners, artwork, and actions that are errands. The design's example has a valve under `applied`,
    but in this game a duplicant turns it.
  - Two additions to the design: the error `not_fully_applied`, for a fault of the game after the first change, and `"incomplete":true` in `get_configure`, when a control could not be
    read. `faults` in `server.jsonl` names the reason for the operator.
  - An option is named as in the game. Options with the same name also have what tells them apart: the ingredients of a recipe, a place on the star map, otherwise a number that stays the same for the run. A name that the game leaves empty is `unnamed`. The game's own keys are never shown.
- `advance` lets time run, and `get_events` tells what has happened. To know:
  - **How it runs.** The controller gives the time to the bridge in stretches of up to 600 s. In between nobody is asked, and the agent sees one advance. `Mod.cs` calls `AdvanceWatch.cs` after every update of the game, before the bridge
    looks at the pause. So the first update in which a condition holds is the last one that runs, and everything that holds then is in `interrupts`. The first look is before any time has passed.
  - **One turn.** The server refuses it in `batch` and in scripts, and calls that reached the server before it was over get `turn_ended`. `agent/codex.py` declines the other calls of the same model reply that come after it. They are in `declined` in
    `codex/summary.json`. Calls before it in the same reply are carried out.
  - **The budget.** The time is cut to what is left. When less than .1 s remains, the answer still goes out and the session ends: the file `expired`, `"expired":true` in `codex/summary.json`, and no more calls. Whether that counts as a success or a loss is not decided.
    A dead duplicant does not end the run.
  - **Alerts.** A severity stands for the notifications that `get_status` lists with it. The single ones in the description are titles of the game that never change, checked by `contract.ps1`. A title with a name in it, tutorials, story traits and
    events can only be chosen by severity. An idle duplicant has no notification, so `dupe_idle` reads the status that the game shows for it. Lasting alerts are those that the game does not remove by itself and that no click removes. Only they wake at once, and only
    they have `alert_cleared`. An alert that is raised while the game is paused is no event of the next advance.
  - **`get_events` keeps the last advance in which time passed**, in `advance.<n>`. The visibility is that of the moment of the event. If the game shows an alert for something that has an event of its own, such as a finished research, only the event is there.
  - **How an order ends** comes from the methods of the game that end it for one reason. `contract.ps1` checks them. An order that is only gone has no outcome: it is not in `get_events`, and nobody is woken. Examples are an item to
    be swept that is eaten or melts, and a setting that the game changed in another way. A dig is completed as soon as its tile is no longer solid, whatever did that, because the game sees it so. A sweep is completed when a duplicant has picked the pile up. A pile that takes another one in ends its sweep too. A mop order on too much water is cancelled by the game itself.
    Some of the requests of `configure` that have no errand of their own cannot be told apart, such as a switch that changes by itself, and end without an outcome.
  - `game_paused` in `interrupts` is a pause of the game for a reason that is not known here, such as a message window. The window stays open, and the next `advance` can go on.
  - `faults` in `advance.<n>` names what went wrong while the events were noted, and gives `"incomplete":true`. If looking at the conditions fails, time stops and the run ends, because nobody can say what was missed.
- `batch` makes several calls in order. Each goes through the same code as one of the agent: `calls.log`, `server.jsonl` with `"batch":true` (without it for the simple tools of the baseline), IDs and view. In `results` an answer that is JSON is there as JSON, so the `820` of `get_sandstone` is a number.
  There is no limit on the number of calls. The answer is limited by `answer_tokens`, and the whole batch by the time that Codex waits for a tool, at least 240 s.
- **The options `pause` and `zoom` of the Automated Notifier**:
  - `pause` always ends an advance, whatever `interrupts` is.
  - `zoom` puts the notifier in the middle of the saved view of its world and makes that world the current one, for the next `get_map`. The answer of `advance` has the place, and `other_viewports` if notifiers of several worlds were triggered. A notifier that the player
    cannot see moves nothing. The game does not move its own camera, because that can change the active world, on which the runner depends. `Mod.cs` keeps this out, only with the readings of `map-v1`.
  - `NotifierWatch.cs` writes every trigger to `alarms`: number, time, both options at that moment, and the place if the player can see the building.
- The inspection tools only read. `contract.ps1` checks that `InspectReader.cs` calls nothing that changes the game. To know:
  - `inspect_cell` and `inspect_id` return the same record for the same object. An object on several of the tiles comes once. `errors` lists what could not be returned, and the rest is still there.
  - There is no limit on targets, statuses, stored stacks or loose stacks. `answer_tokens` below limits the answer, and the time for a large request has not been measured in the game.
  - `type` is the name of the kind, as in `get_map`, and `name` is the one of this very thing, such as that of a duplicant or a building with a name of its own.
  - Stored stacks have no ID. A loose stack has one for as long as the game keeps the same object. After a split or merge, the game decides which object that is.
  - `configuration` has the values that hold now, in the terms of `configure`. While a request waits, `pending_configuration` has the requested value under the same `building_id`. It goes away once the
    errand is done.
  - `incomplete` true means that a part could not be read. `faults` in `server.jsonl` names it for the operator.
  - `reachable` is null where the game does not check it for the errand itself, such as deconstruction.
  - Left out: natural backwalls, which the design does not mention, and what a critter is doing now, which it excludes.
- Radiation is only offered when the game has it.
- `run_script` runs a Python script of the agent, and `read_file`, `write_file`, `edit_file`, `list_files` and `delete_file` are for its workspace. To know:
  - `agent/scripting.py` is the server's side, `agent/script_host.py` the side in the script's process, `agent/sandbox.py` starts and limits that process and `agent/workspace.py` has the files.
  - **Windows holds the script back, not Python.** The process is in an app container without a network, its token has no rights, and its job allows one process, 256 MB and 5 CPU seconds. The limit
    on modules only makes for clear errors. `tests/test_scripting.py` tries to get out with `ctypes` and open sockets. If any part cannot be set up, the answer is `sandbox_unavailable` and nothing
    has run. `python -B agent\scripting.py check` tests this computer without a game.
  - Known gap: Windows lets the process list the names of the pipes on this computer, though not open one. Only `script_host.py` hides that, by removing the functions.
  - It needs no installation, account or administrator. The first script of a run copies about 10 MB of the installed Python to `runtime` in the session folder, readable for that run's container.
  - The process has no access to any file, also not to the workspace. `open` and `import` in a script ask the server, which checks every path and the 32 MB. So there is one set of rules for all ways.
  - A script calls the tools by the way of the agent's own calls: same checks, `calls.log`, IDs, view and alerts. `advance`, `submit`, `batch` and `run_script` are refused there, by the server.
  - Added to the design, because it asks for bounds without numbers: 20 real seconds without a call, 150 in all, 100000 characters for a result or a file that the model reads, 300 for an error message,
    and 10000 files and folders. Text of more than 40 characters that Python quotes in an error message is replaced by `…`.
  - The workspace is `workspace` in the session folder. It stays there after the run, and a new run has a new one.
  - `server.jsonl` has every call of a script with `"script":true`, and for the script itself `measured`: CPU and real seconds, peak memory, the time and number of its calls, and the bytes that only the
    script read. Model tokens are in `codex/summary.json`, for each reply of the model.
  - **Codex has no file tools of its own here.** Its sandbox limits where it may write, but lets it read the whole disk, so the shell and patch tools stay off. The five tools take their place.
- `answer_tokens` in a profile (optional, 200000 here) lets long answers reach the model whole. Without it Codex cuts the middle out of answers over about 10000
  tokens. All boards at 80 x 60 are about 220 kB, so mind the `tokens` limit of the run.

`docs/` is generated. The only copies to edit are `research/mcp-design.md` and `research/materials.csv` at the top of the repository. `game\build.ps1` copies them here, because
a run records the hash of every file it uses. Build again after a change there. A test fails if the copies are old.

## First Night

`--config first-night` is an attempt that the runner judges itself: one Barracks with at least three completed Cots within 599 simulated seconds, and everybody alive who was alive at the start. The specification
is `research/mcp-design.md`, "First Night phase one", except that any colony can be a start, see below. Nothing of it is active for other configs. **It has only been tested offline, with stand-ins for the game, Codex and the model.**

GPT-6.2 Sol low, web on, 3x, 599 simulated seconds, 200000 tokens and 30 minutes. `--set` changes these as usual and the prompt follows, but `web` has to stay on, because the prompt mentions it. The profile
`first-night` has 42 tools: those of `map-v1` without `get_sandstone`, `get_cots` and `build_cot`, which were shortcuts for the pilot, with `surrender` instead of `submit`, and with `get_budget`. The
three do not exist for the agent in any way, also not in `batch` or `run_script`. The rules are in `objectives/first-night.json`. The profile has no fixed script, so `attend rehearse` refuses it.

### The start save

Any colony can be a start: a new one, one with blueprints and other orders, or one in trouble. Close ONI and register the save. This makes a copy, never changes yours, and never replaces a name that exists:

```powershell
python -B agent\saves.py register first-night "C:\path\to\the colony.sav"
python -B agent\saves.py check first-night
```

Copy and entry stay on this computer (`saves/`, `saves.json`). Each attempt loads a fresh copy whose hash was checked, with a new conversation and an empty workspace. Orders that the colony
has stay as they are, and the agent finds them with `get_orders`. The originals are all duplicants who are alive at the handoff, also those inside a rocket. If the colony already has what is wanted, the attempt is a
`success` at 0 seconds and the model is never asked. Only if the game cannot tell the duplicants apart is the attempt `invalid` (`start_check`).

**The seed and the number of duplicants are read from the file** (`agent/savefile.py`). The seed is the number of the world in the settings that the save keeps. The whole coordinate that the game shows, such as
`V-SNDST-C-7-0-0-0`, is not in a save, because the game puts it together when it shows it. If the seed is not there for certain, the save is registered without one and shown as *seed unknown*. Entries from before keep what
was entered by hand. A file that is cut off or is not an ONI save is refused.

**The colony is judged from the end of the warm-up.** The 599 seconds and the real time begin after it, and the originals are whoever is alive then. Without it the game never counted the stock, and the run stopped with
`Timed out in Map` before the model was asked. How long the start took is in `initialization` of the result, only for the record. From a terminal it needs `allow-warm`. The dashboard gives that itself.

### How it ends

`game/Evaluation.cs` looks after every update of the simulation, also in the middle of a long `advance`, and stops the time itself. It reads the rooms that ONI has found, with ONI's own type, and counts the finished
Cots in one Barracks. The originals are known by the object that the game keeps for a duplicant's whole life. In one update a death comes before success, and success before the deadline. The first claim of
`ending.json` counts, whoever makes it. After that no call is carried out, the current one gets no answer, and the model is interrupted.

| `outcome` | `reason` |
|---|---|
| `success` | `barracks_completed` |
| `failure` | `duplicant_death`, `simulation_deadline`, `surrendered`, `budget_exceeded` (tokens or real time, see `detail`), `contestant_exit` (the model stopped by itself) |
| `invalid` | `start_check`, `evaluator_failure`, `contestant_crashed`, `infrastructure_failure` |
| `stopped` | `subscription_guard`, `operator_abort` (the file `STOP`) |

Only `success` and `failure` say something about the contestant. To know:

- ONI finds rooms again a moment after a building is finished, so success can be up to about a second after the last Cot. The evaluation uses what ONI has at that moment and does not force a search, also at 599 seconds.
- At 3x an update can be up to 0.2 s long, so the time can stop that much late. Such an update still counts as the deadline.
- A duplicant counts as dead when ONI says so, not while it is dying. One inside a rocket is alive.

### Budgets

`get_budget` and `budget` in every answer of `advance` have the same three numbers from the same source: the simulated time from the controller (`simulation.now`), tokens and real time from the driver (`accounts.json`).

- Tokens are input plus output as Codex reports them. Cached input is part of input and reasoning is part of output, so neither is added again.
- **They lag.** Codex reports after each reply of the model, so the current reply is not in the number that a tool returns, and a run can go past the limit by its last reply. If the last report did not arrive before
  the end, the result says so in `missing`.
- There is no limit on the number of calls, and the time of scripts is not charged, apart from the real time that it takes.

### What it leaves

All of this is in the session folder. The agent can only reach `workspace` in it. Keep it local: it has the save, the conversation and facts about the account.

- `result.json`: `success`, `outcome` and `termination_reason`, then simulated time, real time, tokens, calls by tool, scripts and initialization one by one, without a score. `missing` says what is not known. The part `operator`
  has the usage windows of the plan and is not for publication.
- `history.jsonl`: one line per event in order, written while it happens, so it can be followed live, and a run that is cut off keeps everything until then. `python -B agent\results.py <session folder>` completes such a run by hand.
  Each line has `seq`, `at`, `wall_seconds`, `simulated_seconds`, `turn` (the time between two advances in which time passed), `source` and `event`:

| `event` | Contents |
|---|---|
| `attempt`, `turn_started` | config, seed, hashes, prompt, budget |
| `agent_message`, `reasoning_summary`, `web_search`, `model_reply` | what Codex shows of the model, and the tokens of each reply |
| `tool_call`, `tool_result`, `call_declined` | every call and answer. `within` is the number of the batch or script call that made it. `withheld` marks an answer that the agent did not get, `cut_off` one that the end prevented |
| `script`, `script_ended`, `file_version`, `file_deleted` | the text is in `history.files\<sha256>`, up to 1 MB each |
| `interval` | one advance: elapsed time, why it ended, interrupts, budget, and in `happened` the events of the game with the IDs of the agent |
| `unanswered`, `outcome` | calls that were cut off, the end, and the final state |

- The private reasoning of the model is not kept, neither here nor in `codex/events.jsonl`. Codex gives the queries of web searches and the pages that were opened, but not the results.

## The dashboard

`ONIBench.exe` puts an icon in the notification area and opens a local web page in the browser. There an attempt of First Night is made, approved, watched and stopped. The other experiments and the
command line work as before. **The dashboard has only been tested offline, with the stand-ins.**

- **New benchmark** starts with the official values and marks everything that differs. A changed prompt makes the attempt a custom experiment. A preset keeps a whole configuration under a name.
- **Create attempt starts nothing.** The page of the attempt shows what would stop a start, the settings and the exact prompt. A live start needs the tick for this one attempt. It takes the place of
  `start-approval.txt`, `allow-load`, `allow-warm` and `allow-run`. ONI's notice about changed mods still waits for a person, on the same page.
- **The Run Viewer** shows the colony, what the agent has seen, everything it does, and the time line, see below. *Each advance* says whether time runs by itself or waits for you.
- **Stop** ends an attempt as `operator_abort`. It cannot be continued.
- **History** has every attempt that is kept, compares them and makes files of them for others, see below.
- **Accounts** and **the queue** have parts of their own below.
- **Settings** has the checks of `SETUP.md`, the start save, and the notifications. *Browse…* beside the file opens the usual window of Windows on this computer and only fills in the path; *Register* makes the copy. The notifications come up on the page and from the tray icon, and as notifications of the browser if you allow it. Gameplay milestones are off at first.
- **Exit** in the menu of the icon ends the icon and the background program. A running attempt goes on with all of its limits, and ONI Bench finds it again at the next start. The same holds for closing the browser.
- **Start at sign-in** in that menu is off at first. It is one entry of this user in the registry, `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\ONIBench`.

| Program | Task |
|---|---|
| `ONIBench.exe` (`app/ONIBench.cs`) | the icon, notifications on the desktop, start and end of the background program |
| `app/service.py` | the web server. Only on 127.0.0.1, with a key that is new at every start. The icon opens the page with it, so open the page from there |
| `app/desk.py` | settings, presets, attempts, the queue, notifications |
| `app/picker.py` | the window of Windows for choosing a start save |
| `app/viewer.py` | pictures of the colony, the maps that the agent has got, saves and storage, for the pages |
| `app/exports.py`, `app/private.py` | what is compared, the exported files, and what never goes into them |
| `app/accounts.py`, `app/remote.py` | which sign-ins there are, and who else than this computer gets an answer |
| `app/web/` | the pages. No libraries, nothing from the internet |
| `game/BenchRunner.exe` | plays each attempt in a process of its own, started with `attend trial --config ... --operator <folder of the attempt>` |

Everything of the dashboard is in `%USERPROFILE%\ONI-Bench\Dashboard`, the sessions stay in `BenchRunnerLogs`. The agent sees neither. If the page does not open, read `service.log` there.
`ONIBench.exe --status` prints the state, `--quit` ends the background program, `--quiet` starts without the browser.

### Agents and accounts

An attempt is played by the installed **Codex** or the installed **Claude Code**, with a model and an effort from the list of that program. Both run as they are installed and keep their own agent loop and sign-in.
`agent/codex.py` speaks to the app server of Codex, `agent/claude.py` to `claude -p` with JSON lines. On the command line, `--set agent=claude --set model=<id>` chooses Claude Code. It is only for objectives with an evaluation.

- **An account is a name for one sign-in.** The usual sign-ins of this computer are in the list from the start. *Add and sign in* makes a folder in `%USERPROFILE%\ONI-Bench\Accounts` (`CODEX_HOME` or `CLAUDE_CONFIG_DIR` of that
  program) and opens the program's own sign-in in a new window. That is how two accounts or workspaces of a provider are kept apart. ONI Bench never asks for a password and never opens those folders. It keeps a salted hash of who
  was signed in. If somebody else is signed in later, the account is not used until you confirm it.
- **Included usage only.** An attempt starts only if the program itself reports a subscription, every usage window, and that nothing can be charged. For Codex: no credits, and included use allowed. For Claude Code: a Claude
  subscription without an API key, and usage credits turned off (`extra_usage.is_enabled` is false). If something of this is missing, unknown or new, the account is not used. API keys in the environment are taken out.
- **Tools of the agent.** Only those of the profile, and web search. For Claude Code every built-in tool but `WebSearch`, and all customizations, skills, hooks, plugins, memories and other servers are off, the list of tools that it reports is
  compared before the first call, and every call is asked for. It runs in an empty folder with a neutral name, because it tells the model where it is. It has no `WebFetch`, which would fetch from this computer, while Codex can open pages in its search.
- **Threshold.** 100 percent of the included usage at first, for each account. You can lower it. Each window of the plan counts, with all other use of the account. It is checked before a start and at each report of the usage.

**A hold.** When a window reaches the threshold or the provider refuses a request, the game stops in the middle of whatever it does, nothing more is approved for the model, and the clock of the attempt stands still. You are told on the
page and on the desktop. **Nothing ends a hold but you**: not a new usage window, not a restart of this program. *Resume* looks at the same account again and goes on only if everything is confirmed. What the agent had asked for is then done, once.
After a request that was refused the conversation gets a new turn with the word `Continue.`, which both programs need. *Cancel* ends the attempt as `operator_abort`. No history, log or result has a word about a hold, and its time is
taken off once from the real time everywhere (`agent/scored.py`). `agent/guarded.py` does this. An attempt from the command line has no hold: it keeps the guard at 50 percent, which ends it.

### The queue

*Add to the queue* takes the same approval as a start. Attempts run one after the other, in your order. Before each, the configuration and the account are checked again.

- After a success, a failure, a surrender or a budget that ran out, the next one starts.
- After a technical failure, after *Stop*, and if an attempt cannot start, the queue waits. During a hold everything waits, also an attempt with another account. It never goes on by itself when ONI Bench was closed meanwhile.
- **After a technical failure** the attempt is `invalid` and does not count. Its page shows what failed, without folders and addresses, and the output of the runner. *Restart* makes a new attempt with the same save and settings, a new
  conversation and an empty workspace, and needs a new approval. *Cancel* leaves it. *Resume* is off when the attempt is over, see [When something fails](#when-something-fails).

### The Run Viewer

It is on the page of an attempt, while it runs and afterwards. It only shows files: nothing in it asks the game or the agent, and an attempt is played the same with or without it. Attempts from the command line have no pictures.

- **Colony View** draws the colony with simple shapes and the colours of the game's own liquids and gases. One overlay at a time has its legend below. Blueprints, orders and the yellow lines around what the calls of a turn point at can be
  turned off one by one. Drag or use the arrow keys to move, the wheel to zoom, and click a tile, or Shift with an arrow key, for everything in it. The place and the zoom stay when anything else changes. *Follow the agent* stays with its view.
  The newest picture is shown until you choose another moment. *Latest* goes back to that.
- **The fog is on.** A picture has the whole world, also what the player has not revealed. *Reveal the fog* shows it to you, darker, and never to the agent. Worlds that are not discovered yet are not in the pictures.
- **Agent View** is the last answer of `get_map` that the agent had got at the chosen moment, to the letter if you want. An answer that only a script has read, that failed or that the end withheld was not seen. It is never drawn anew.
- **Activity** has a line for each turn with its tokens. What a script or a batch has called is under it, and the same tool several times in a row is one line. What failed stays in sight. A click on a line has the whole call and answer,
  and both views go to its moment: the colony before the first order of the turn, or with its orders. What the line points at stays marked.
- **The time line** has two pictures for each turn, before the agent decides and after its orders are given, and one of the start and the end. While the agent decides, the picture is renewed after its orders.

`game/WorldReader.cs` reads all of it while the colony is paused, with the readers behind the tools, but without numbers for the agent, its view or its alerts. `game/Watcher.cs` keeps the pictures in `snapshots` of the session, packed. Reading
them is counted as real time of the attempt, because it happens while the agent thinks or waits. `result.json` has how long it took and the bytes, in `operator`. **How long it takes with a real colony is not known yet.**

### Before each advance

When the agent wants time to pass, its orders are given and it waits. In this order:

1. A picture after the decisions.
2. **A save to go back to**, without leaving the game. It counts only if the file unpacks to the very bytes that the game has written and its header is of this colony and moment. With it go copies of the settings, the budgets, the numbers of the agent
   and its workspace, each with its hash, and the call that waits. The two newest whole ones stay, in `checkpoints` of the session. If one fails, the others stay and the attempt goes on.
3. **You**, if *Each advance* is *Wait for me*. *Continue once* lets this one begin, *Continue and run by itself* all of them. Nothing else does, however long it takes and whoever is connected. You get a notification.

The time for 2 and 3 is not real time of the attempt. It is taken off once, also where holds overlap (`agent/scored.py`), and `result.json` has each in `operator`. The agent and the history have no word about it.

### When something fails

- **The service of the provider or the way there fails**, while the agent program, the runner and the game are still there: the attempt is held, and the clock stands still. *Resume* is on only if every call of the agent has got its answer and the
  game is at rest at the same operation as the runner. Then the account is looked at again, and the same conversation goes on with the word `Continue.` *Restart* and *Cancel* end this attempt as `operator_abort`. Nothing is sent or done twice.
- **The agent program, the server of the tools, the runner or the game is gone:** the attempt is over and `invalid`. A new agent program would not know the conversation, and nothing can prove yet that a loaded save has the same
  objects, orders and alerts that the agent has numbers for, so *Resume* is off. The saves are kept for a look. `Player.log` and the output of the runner say what happened.
- **The browser or ONI Bench is gone:** nothing happens. The attempt goes on, or stays held.

### Storage

The page of an attempt has the bytes that it takes, and **History** those of all of them and the free space. Nothing is ever deleted by itself, but for the third save from the end. ONI Bench warns when the disk has less free space than the limit in
**Settings**. *Delete* in **History** takes one attempt with its records, pictures, saves and workspace, after a question. It works only on the computer itself, and not while the attempt runs, waits in the queue, needs a decision or has to be cleaned up.

### History and Compare Runs

**History** can be searched, filtered and sorted. An attempt opens in the Run Viewer, and *Duplicate* begins a new one with the same configuration. Two to eight that are over can be compared:

- **Summary** has a column for each, first how it ended and why, then the measurements one by one, the calls by tool, and the configuration with everything that differs marked. There is no score. *Unavailable* is what was not measured, and never 0.
- **Performance** has the tokens and tool calls over real or simulated time, the simulation over real time, and the calls by tool. The arrow keys read a chart, and each has a table.
- **Replay** has the colonies side by side at one moment of simulated time. Each shows its last picture at or before that moment and says when it was taken, that there is none, or that the attempt has ended.

### Files for others

*Export* in **History** and in **Compare Runs**:

| Format | What it is |
|---|---|
| CSV | one row for each attempt. An empty cell was not measured |
| JSON | all measurements, and in order what the agent decided, called and got, with its scripts and files as text |
| Replay | one HTML file for up to eight attempts, with the map and its overlays, the time line, the activity, the charts and the comparison. It opens from the disk in a current browser without ONI, ONI Bench or the internet |

- **What a replay has of the colony** is your choice each time. *The full world* begins with the fog and can take it away, so **whoever has the file has all of the terrain in it**. *Only what was revealed* has for each picture just what the player could see at that moment.
  The elements, masses and objects of hidden cells are not in the file, no list has a name that only they have, and nothing changes in it if they are different.
- **No format has** credentials, accounts and their usage, folders of this computer, its name and yours, or private reasoning. `app/exports.py` names every field that goes in, and `app/private.py` goes through all of it, also through JSON inside of an answer, free text, scripts,
  names and keys. It knows secrets by their form and by the names around them, so it can take out too much, and **a secret that looks like an ordinary word stays in**. Look at a file before you give it away. A summary of reasoning that the provider shows is in it.
- What was recorded is shown as text and never run. The page of a replay allows only its own script and no address.

### From another device

Off at first, see [SETUP.md](../SETUP.md#7-the-dashboard-on-another-device). A request that Tailscale Serve passes on is answered only for the name you entered, for a login on your list, and from a device that was paired with a code from this computer.
Such a device can watch, start, stop, resume, compare and export. Accounts, sign-ins, start saves, deleting attempts, these settings and closing the program stay on the computer. This program listens on 127.0.0.1 only and never changes Tailscale.

## What needs game-side support first

- **Any new game action.** The controller handles `get_sandstone`, `get_cots`, `dig`, `build_cot`, `wait`, `submit` (`run-calls/1`), and `get_map`, `get_status`, `get_reports`, `get_resources`, `get_buildable`, `get_orders`, `find`, `get_research`, `set_research`, `get_skills`, `learn_skill`, `get_chore_priorities`, `set_chore_priority`, `get_schedules`, `set_schedule`, `get_printables`, `choose_printable`, `dig_area`, `place`, `drag`, `cancel_area`, `cancel_ids`, `deconstruct_area`, `deconstruct_ids`, `prioritize_area`, `prioritize_ids`, `harvest_area`, `harvest_ids`, `sweep_area`, `sweep_ids`, `mop_area`, `move_dupes`, `move_debris`, `advance`, `get_configure`, `configure`, `inspect_cell`, `inspect_id` and `inspect_dupe` for profiles with `run-calls/1+map+status+reports+resources+buildable+configure+inspect+orders+find+research+skills+printables+dig+build+cancel+deconstruct+priority+harvest+sweep+mop+chores+schedules+move+advance`. A profile can rename, combine
  or leave out these. Anything else needs code in `Host.cs` and `Controller.cs`, a rebuild and a live check. Such a profile is refused until then.
- Speeds above 3x, another length of the warm-up, map area or build material. One wait is at most 300 game seconds in `baseline-v1` and 600 in the bridge. `advance` has no limit but the time of the run.
- A new save has only been tried with mock files. The map is drawn around the Printing Pod with one fixed window size. Rehearse a new save first.
- `attend rehearse` needs a script in the profile. The one of `baseline-v1` and `map-v1` needs about 205 game seconds and a free dig and cot place.

## Files and approvals

- `game/` helper inside ONI (`Host.cs`) and the runner (`Controller.cs`). Orders go through the native handlers of the dig and cot pilots, unchanged,
  and settings through the setters of the native panels.
- `game/Watcher.cs`, `WorldReader.cs` and `Checkpoint.cs` make the pictures, the wait and the saves of attempts from the dashboard.
- `agent/config.py` the settings. `agent/server.py` the six tools. `agent/codex.py` and `contestant.py` the Codex session. `agent/claude.py` puts Claude Code in the place of Codex.
- `saves.json` the start saves on this computer. Not in git. `saves.example.json` shows its form.
- Approvals: `start-approval.txt` with a line `APPROVED`, then `allow-load`, `allow-review`, `allow-warm`, `allow-run` in the session folder, each holding the
  session ID. All are the owner's to give, never an agent's. `start-approval.txt` does not name a config, so read the `Config` line before `allow-load`. `allow-run` covers the session, the
  final save in the session folder and closing ONI. `attempt.id` blocks a second run.
- An attempt from the dashboard has its own `approval.txt`, `attempt.id` and `STOP` in its folder in `Dashboard\attempts`. The approval is used up by the start. The `STOP` here stops it too.
- Afterwards the session folder holds `config.json`, `prompt.txt`, `calls.log` (every call, clock, reason), `final.state`, `codex/summary.json`,
  `codex/events.jsonl` and `Bench-<id>.sav`. Create `STOP` here to stop. `BenchRunner.exe cleanup <session>` removes the helper if ONI had to be closed by hand.

Offline: `game\build.ps1`, then `python -B tests\run_all.py`, which runs all modules in `tests` and those of `..\interface`, several at a time (about 5 minutes with eight cores; whole attempts from the dashboard are the longest). `tests/keeper.cs` runs the
readers, compiled with the stand-ins of `tests/stub`, in one process with an application domain for each call, so nothing is left of an earlier one. They use a stand-in
game, stand-ins for Codex and Claude Code (`tests/fakecodex.py`, `tests/fakeclaude.py`) and a mock save. `..\SETUP.md` says how to repeat them with the real programs.
