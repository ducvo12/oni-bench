# Can ONI run the experiment?

December 21, 2026 · [Pilot protocol](README.md)

**Verdict.** Try the game on Mac with a disposable sandbox chamber first. The programming interfaces look sufficient for a small test. A reproducible run from placement to reset is unverified. The pilot can use a table of pre-recorded ONI traces, so automated gameplay is optional.

## Evidence on this Mac

Read-only inspection found a Steam installation with build ID 26935396, Unity 6000.3.17f1, and arm64 and x86-64 slices in the game executable and SimDLL. The game includes Assembly-CSharp.dll, 0Harmony.dll and UnityEngine.CoreModule.dll. No dotnet, mono, msbuild, csc or mcs command was on the shell path. A local source build would need a toolchain. Steam's build ID and the game's internal build number are separate identifiers.

No game launch, save load, mod installation, compiler setup or live trial was performed. Finding a library on disk establishes neither API compatibility nor repeatability.

## Candidate interfaces

### OniMcp for the full game

Reviewed [OniMcp 0.2.13 project file](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/OniMcp.csproj) and source at the same revision. It targets .NET Framework 4.8 with Jlib 0.3.10 or later. [Build settings](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/Directory.Build.props.example) describe the Mac assembly path. Keep our runner external and review the [upstream terms](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/LICENSING.md) before distributing any dependency.

| Step | Evidence from source | Verification still needed |
| --- | --- | --- |
| Place a design | [Sandbox operations](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/Tools/Impl/Core/SandboxControlTools.cs#L181-L263) accept material and starting temperature and can create finished buildings. | Verify actual tile type, orientation, material and starting state after placement. Discard partial writes. |
| Read sensors | [Cell inspection](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/Tools/Impl/Core/SandboxControlTools.cs#L426-L438) returns element, mass and temperature in kelvin. | Use protected material cells. A cell reading does not establish a building's internal temperature. Convert units once and sample while paused. |
| Run unattended | [Clock controls](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/Tools/Impl/Core/GameSpeedTools.cs#L63-L81) expose pause, resume and conditional advance with game-time and wall-time limits. | Log actual simulated seconds and why each advance stopped. A requested time step may drift or end early. |
| Reset | [Load handler](https://github.com/LIghtJUNction/OniMods/blob/97ec6d8a7a7656e42cec22afc7cdf9df744092a7/mods/OniMcp/Tools/Impl/Core/GameSaveTools.cs#L175-L220) starts a scene transition. The [validation record](https://github.com/LIghtJUNction/OniMods/blob/main/mods/OniMcp/README_EN.md#validation-scope) reports an earlier load initiation. | Confirm the expected world has finished loading and is paused. Match its initial state before every trial. |

Only the trusted runner needs sandbox controls. Give the agent a task description and accept a list of labels. Never forward arbitrary model commands to the mod or expose the answer table.

### Alternatives

- [OniHarness](https://github.com/LIghtJUNction/OniHarness) reports repeatable heat-transfer tests with the native solver. Its verified adapter targets Linux x64 and ONI build 744825. It uses explicit material fixtures with some physics disabled. A solid-cell test does not establish how a built insulated tile behaves in the full game. Keep this as a separate portability investigation.
- [ONI AI Control](https://github.com/sniperdown/ONI-AI-Control/blob/main/docs/VERIFIED.md) documents live controls but disables direct save loading after a crash. Manual resets remain possible. It is a weaker first choice for repeated automatic runs.

## First six runs

1. Save a fresh, paused sandbox chamber with no active work, fixed boundaries, known hot and cold regions, marked sensor material and four empty wall positions. Keep an untouched master and use disposable copies. Record internal game build, DLC, mods, grid, element masses, starting temperatures and simulation time.
2. Alternate the all-ordinary wall with one fixed two-upgrade wall, three independent loads each. Start from the same master every time. Verify the complete wall and sensor state before advancing. Avoid advancing time between individual placement operations.
3. At common simulation times, pause and record actual elapsed time, sensor ID, element, mass and temperature. Save placement failures, early stops, reload duration and wall time separately. Stop on state mismatches. Do not treat a failed reload as an agent mistake.
4. Compare the spread of the three repeats with the gap between designs. Look for a later sample where all three ordinary walls are hotter than all three upgraded walls by more than measurement uncertainty, and an earlier window when both remain safe. Check that the ordering survives a small shift in sampling time. Choose a threshold away from noisy boundaries.
5. If the traces overlap, inspect heat paths, placement temperatures, sampling and chamber geometry before adding models. If the game is stable but automatic reset fails, record traces with manual resets. If the first six runs are stable, test the other layouts and verify that the cheapest safe upgrade count can actually change.

**Exit condition.** A second run from the saved setup reproduces the same safe and unsafe classifications under the frozen rule. Only then use those traces as a grader. If the first six runs are slow, reduce the number of chambers or shorten the calibrated scenario before investing in full automation.
