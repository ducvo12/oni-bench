# East bunkhouse

Complete three horizontally adjacent cots and one outhouse on row **y = 4**, all within **x = 10 through 19**. Build a ladder directly below the middle cot. Any layout meeting those conditions wins. Earlier simulated completion is better. Only finished structures count.

Use only this sheet and the `play` command in the project folder. Use one fresh path throughout the attempt. Keep the same path across separate shell commands. Do not inspect session files, source, tests or other runs. Examples use a POSIX shell. Start once with your assigned variant. The example uses B. For A use `--variant A` instead. If the operator already started the session, begin with `show`. Omit the variant after starting.

```sh
python3 -m oni_bench play runs/attempt-02.json start --variant B
python3 -m oni_bench play runs/attempt-02.json show
python3 -m oni_bench play runs/attempt-02.json '{"tool":"inspect","x":1,"y":2}'
python3 -m oni_bench play runs/attempt-02.json note "Write a short reminder here"
python3 -m oni_bench play runs/attempt-02.json history
```

The inspection above is optional and costs one call. Replace the quoted JSON with one tool request below. Thinking, `show`, `note` and `history` cost no calls or time. History returns notes, calls and replies. Every dispatched JSON object costs one call, including errors. The session closes at **32 calls or 600 simulated seconds**. When ready, end it once with `python3 -m oni_bench play runs/attempt-02.json finish`. The result appears only after closure.

## Reading the grid

The camera shows 10 × 6 cells in a 20 × 10 map. Absolute coordinates start at (0, 0) and grow right and down. Each cell has a symbol and sometimes a second character identifying a fixed worker. Names appear beneath the grid. A question mark means fog. Offscreen cells are absent. Lowercase letters mark work plans. A completed dig turns rock into air. Uppercase H, C and O represent a ladder, a cot and an outhouse.

## Tools

Use `{"tool":"menu","name":"resources"}` from any menu. Valid menu names are `world`, `resources` and `priorities`. Return to `world` for construction or time controls. Copy the latest displayed revision into every batch.

| Menu | Request example | Effect |
| --- | --- | --- |
| world | `{"tool":"pan","dx":2,"dy":0}` | Shift by this offset. The entire camera must fit. |
| world | `{"tool":"inspect","x":1,"y":2}` | Read local terrain, plan and worker. |
| world | `{"tool":"report"}` | Read time and roster. |
| world | `{"tool":"batch","revision":0,"orders":[{"op":"dig","x":1,"y":2},{"op":"build","building":"cot","x":3,"y":1},{"op":"cancel","x":3,"y":1}]}` | Apply 1–64 orders in sequence while paused. These examples change the colony. |
| world | `{"tool":"advance","seconds":10}` | Run for that many seconds. |
| world | `{"tool":"wait","x":1,"y":2,"terrain":"air","timeout":20}` | Pause at the first match or timeout. Returns reason and elapsed seconds. |
| resources | `{"tool":"search","query":""}` | List available stock. Use a case-insensitive substring to filter. |
| resources | `{"tool":"pin","name":"lumber","enabled":true}` | Keep stock visible across menus. Use false to unpin. |
| priorities | `{"tool":"priorities"}` | List visible plans and priorities. |
| priorities | `{"tool":"priority","x":1,"y":2,"value":9}` | Set a visible plan to 1–9. Highest goes first, default 5. |

Only advance and wait move time. Both take positive integer durations within the remaining budget. Wait accepts visible terrain of `air`, `rock`, `pod`, `ladder`, `cot` or `outhouse`. A condition already true returns immediately. One worker processes one task per 10 seconds, oldest first on ties. Work persists offscreen. No travel or support requirements apply.

A malformed order, stale revision, fog or offscreen target rejects the whole batch. Otherwise check the displayed plans after submission. Dig needs rock. Building needs empty air. Occupied cells, existing plans and impossible placements are silently skipped. Each building occupies one cell. A `cot` reserves 1 lumber, a `ladder` 1 sandstone and an `outhouse` 2 sandstone. A shortage names the material and processing continues. Cancel refunds pending work immediately and discards its progress. Finished structures are permanent. Digging produces no materials.
