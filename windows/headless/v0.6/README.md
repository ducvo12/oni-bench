# Headless bridge 0.6

`BenchHeadless` is an ONI mod that lets a controller outside the game run a copied colony without a window: load, advance a set number of game seconds, pause, save
a copy, quit. `bench-runner` uses it for every run. `BenchRunner.exe` in this folder is a small window for trying the bridge by hand. It is not the
`bench-runner\game\BenchRunner.exe` that plays the benchmark.

Written for ONI U60-766861-S with Unity 6000.3.17f1. `Verify.ps1` stops the build if the installed game differs in anything the bridge hooks.

## Build

`powershell -ExecutionPolicy Bypass -File build.ps1` compiles both, checks 30 hook targets by reading the game's IL, and runs 26 offline tests with stand-ins for the
engine. It never starts ONI. `..\..\SETUP.md` covers installing the mod and the first probe.

## How it works

- The controller starts ONI through Steam with `-batchmode -nographics -logFile <session>\Player.log`. The bridge finds its session by that path and does nothing in an
  ordinary launch. It refuses a real graphics device and any camera activity.
- A session is a folder in `%USERPROFILE%\ONI-Bench\BenchRunnerLogs`. Small files carry a fixed list of commands and the status. There is no network listener, and no path or
  code crosses the boundary. The folder holds private game data, so keep it on the computer.
- Only `Input.sav`, a copy, is loaded. Saving goes to `Pending.sav`, and becomes `Bench-<id>.sav` after its header was checked. Autosaves, previews and
  preference writes are blocked in this process. Other mods and the engine's own writes are outside that guard.
- A heartbeat older than five seconds, an exception or an unexpected pause owner pauses the game and ends it. A `stop` file wins over queued commands. A stalled
  engine cannot obey either, and the hand controller then offers to close only the process it started.
- Another program can have `status` open at the moment it is replaced. Windows then refuses, and the bridge tries again for a quarter of a second. Any other failure ends the session at once.
- `Review` means that ONI shows its notice about different mods. Read it, then acknowledge.

## Timing

`Standard` uses the game's own speed slots. The benchmark uses it at 1x to 3x only. `Substepping` and `Uncapped`, and the 6x and 10x targets, are experiments that can change colony
behavior. An advance ends at the first finished game update that reaches the target, so it can run slightly over. The status reports the real clock.

## Provenance

Written for this project. [OniHarness's Linux report](https://github.com/LIghtJUNction/OniHarness/pull/3) and its
[graphics notes](https://github.com/LIghtJUNction/OniHarness/blob/HEAD/runtime/OniHarness.Runtime/HeadlessVisuals.cs) informed the guards for video, cursor and liquid startup.
