# Setup

All commands are for PowerShell in this folder. If scripts are blocked, put `powershell -ExecutionPolicy Bypass -File` before them.

## 1. Requirements

- Windows 10 or 11 with .NET Framework 4.8 (its `csc.exe` compiles everything) and Python 3.10 or newer as `python`. No packages.
- Oxygen Not Included through Steam, build U60-766861-S. The builds read the game's DLLs and stop if a method they rely on is different.
- For live trials only: the Codex program, signed in with a ChatGPT plan that includes Codex use. The runner refuses paid credits, API keys and unknown plans.
- Optional, for First Night with Claude: the Claude Code program (checked with 2.1.353), signed in with a Claude subscription whose usage credits are turned off.

Optional environment variables, for example `setx ONI_GAME_DIR "D:\SteamLibrary\steamapps\common\OxygenNotIncluded"` and then a new window:

| Variable | Default |
|---|---|
| `ONI_GAME_DIR` | `C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded` |
| `ONI_STEAM_EXE` | `C:\Program Files (x86)\Steam\steam.exe` |
| `ONI_BENCH_CODEX` | `codex` on the path, else the Codex app's own copy. Leave it unset for live trials |
| `ONI_BENCH_CLAUDE` | `claude` on the path, else `%USERPROFILE%\.local\bin\claude.exe`. The same |

## 2. Build, in this order

```powershell
headless\v0.6\build.ps1          # the mod, and its offline tests
bench-runner\game\build.ps1      # the runner and ONIBench.exe. Needs the mod from the first step
dashboard\build.ps1              # the viewer and its tests
```

Nothing is installed and ONI is not started. Every build of the mod is a new file, so build the runner again after it, and repeat step 4.

## 3. Offline tests

```powershell
python -B bench-runner\tests\run_all.py       # 1 to 2 minutes with eight processor cores, and the runner built before
```

This runs every module of `bench-runner\tests` and the tests of `interface`, up to eight at a time, and ends with `ALL OK` or the output of what failed. With names, such as
`run_all.py test_map interface`, it runs only those. `python -B -m unittest test_map` in `bench-runner\tests` works as well.

They use a temporary Klei folder, a mock save, a stand-in game and a stand-in Codex. No account, model or game is contacted. To repeat them with the real Codex
program, set `$env:ONI_BENCH_CODEX` to its `codex.exe`. It then gets an empty settings folder, no sign-in, and a fake model on this computer.
`$env:ONI_BENCH_REAL_CLAUDE=1` does the same for the installed Claude Code in `bench-runner\tests\test_claude.py`.

## 4. Install the mod

1. Close ONI. Copy the three files of `headless\v0.6\BenchHeadless` to `Documents\Klei\OxygenNotIncluded\mods\Local\BenchHeadless`. Nothing else may be in that folder.
2. Start ONI normally, enable **Bench Headless**, let it restart, and quit from the main menu.
3. Open `headless\v0.6\BenchRunner.exe` and press **Probe menu only**. It should show `Probe / GPU Null / Camera callbacks 0`. Press **Stop without saving**.

Its ID is `Duc.BenchHeadless`, also in earlier builds of it. Replace an earlier copy, do not install both.

## 5. Name a start save

Copy an expendable save to `bench-runner\saves\test1.sav`. Copy `saves.example.json` to `saves.json` beside it and fill in the hash and the number of duplicants:

```powershell
(Get-FileHash bench-runner\saves\test1.sav).Hash.ToLower()
```

Both are ignored by git. The five-cot task expects sandstone within reach of the Printing Pod and room for cots. The colony of the first trial is private,
so results on another save are not comparable with it. Then `bench-runner\game\build.ps1 -Check` confirms the save and the installed mod.

First Night needs a colony of its own, registered once. Any colony can be a start: [bench-runner/README.md](bench-runner/README.md#first-night).

## 6. A live run

First Night: start `bench-runner\ONIBench.exe` and follow **Settings**, then **New benchmark**, see [the dashboard](bench-runner/README.md#the-dashboard). Everything can also be done here:

```powershell
bench-runner\game\BenchRunner.exe preflight            # lists everything that blocks a run. Starts nothing
bench-runner\game\BenchRunner.exe attend rehearse      # a fixed script, no model
bench-runner\game\BenchRunner.exe attend trial         # one Codex session, uses the plan
```

A person has to attend. `start-approval.txt` in `bench-runner` needs a line `APPROVED`. Each step then waits for a file in the session folder, as
[bench-runner/README.md](bench-runner/README.md) explains. Rehearse first. `--config map-v1` has `advance` instead of `wait` and adds `get_events`, `batch`, `build`, `cancel`, `deconstruct`, `set_priority`, `harvest`, `sweep`, `mop`, `move_to`, `get_map`, `get_status`, `get_reports`, `get_resources`,
`get_buildable`, `get_orders`, `find`, `get_research`, `set_research`, `get_skills`, `learn_skill`, `get_chore_priorities`, `set_chore_priority`, `get_schedules`, `set_schedule`, `get_printables`, `choose_printable`, `get_configure`, `configure`, `inspect_cell`, `inspect_id`, `inspect_dupe`, `run_script` and five tools for files.
Its scripts need 64-bit Windows and the normal Python from python.org, not the one from the Microsoft Store. `python -B bench-runner\agent\scripting.py check` says whether they can run.

Sessions are in `%USERPROFILE%\ONI-Bench\BenchRunnerLogs`. They hold saves, the full conversation and account facts such as the plan. Never commit them.

## 7. The dashboard on another device

Optional, and off at first. It needs [Tailscale](https://tailscale.com) on this computer and on the other device, with HTTPS certificates turned on for the tailnet. ONI Bench opens no port and runs none of this for you.

1. In **Settings, Remote access**, enter the name of this computer in the tailnet (`<name>.<tailnet>.ts.net`) and the login names that may use it, turn it on and save. Then exit ONI Bench and start it again. It now uses the port shown there.
2. Let Tailscale Serve pass on that port, for your tailnet only: `tailscale serve --bg http://127.0.0.1:47650`. Never use `tailscale funnel`. ONI Bench refuses requests that have come over it.
3. Choose **Pair a device**, open `https://<name>.<tailnet>.ts.net` on the other device and enter the code. It is good for ten minutes, five tries and one device.

`tailscale serve reset` ends it, and *Remove* beside a device locks that one out. Notifications of the browser on the other device need its permission and an open page.
