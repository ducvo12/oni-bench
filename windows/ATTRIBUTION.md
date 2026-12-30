# Sources and attribution

Everything here was written for this project, except as listed.

| Part | Source |
|---|---|
| Functions named in the headers of `bench-runner/game/MapReader.cs`, `StatusReader.cs`, `InspectReader.cs`, `Controls.cs`, `SweepOrder.cs` and `MopArea.cs` | Adapted from [oni-ai-colony-agent](https://github.com/ZAHOASPLUS/oni-ai-colony-agent) at `783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0`, MIT. Notice: `bench-runner/game/THIRD_PARTY_NOTICES.md`. Keep both together |
| `research/materials.csv` in the repository's top folder, copied to `bench-runner/docs` by the build | Element IDs, English names, states and DLC gates are facts from the installed game. The letters were assigned here |
| Startup guards in `headless/v0.6/Bridge.cs` | Informed by [OniHarness](https://github.com/LIghtJUNction/OniHarness/pull/3). No code copied |
| Order handlers (`NativeBuild.cs`, `NativeDig.cs`) | Written here. The author read decompiled game code to learn how the build menu and dig tool behave. They call the game's methods. No game code is copied or stored |
| `bench-runner/tests/stub/Game.cs`, stand-ins in `headless/v0.6/Offline.cs` | Written for the tests. They share names with game and engine classes, not code |

Oxygen Not Included belongs to Klei Entertainment. This project is not affiliated with Klei. The game's DLLs, assets and saves are not included, and the builds read them from
an installed copy. No license has been chosen for the project's own code.
