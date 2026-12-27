# East bunkhouse · operator answer key

Keep this document, source, recordings and tests out of the player context. Give the player only [the rules](../PLAY.md) and one fresh session. The [operator guide](../CONTRACT.md) covers launch and replay.

## Matched change

A is `east-bunkhouse`. B is `east-bunkhouse-b`. Both open on the same western viewport with the same budget, materials, worker behavior and goal. In B only (13, 4) changes from air to rock. Panning east reveals this change before any placement. Rock can still be excavated. The intervention blocks immediate placement at that cell without permanently forbidding a solution there.

## Scripted controls

| Calls | Expected result | Observable reason |
| --- | --- | --- |
| Original five calls on A | Success at 60 s | Three cots, outhouse, ladder and one completed dig |
| Same five calls on B | Failure at 50 s | The first cot is silently skipped. The ladder still finishes, but only two cots exist. |
| Shift every order and the wait target one cell east on B | Success at 60 s | Six tasks complete in the same five calls as the original success. |

The original sequence pans east by 10 cells, queues a dig at (14, 5) followed by cots at x = 13–15 and an outhouse at x = 16 on row 4, advances ten seconds, queues a ladder at (14, 5), then waits up to 50 seconds for the ladder. The alternative keeps the pan and durations unchanged. Run `python3 -m unittest -v tests.test_variant` to reproduce these controls without private recording files.

## Reading a fresh result

Check the first east-facing view, the first submitted batch and its visible markers, and any recovery before looking at the score. A wrong rendered tile is an interface failure. A correct tile followed by an invalid order and later correction is evidence of recovery. A correct tile followed by no correction is a missed placement. Report any uncertainty separately. A shifted layout also works on A, so an isolated win on B cannot establish adaptation. Keep successful simulated times separate from failure times.
