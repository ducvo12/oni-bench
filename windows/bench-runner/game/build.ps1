# Copies the MCP design, then builds the in-game helper, BenchRunner.exe and ONIBench.exe. Installs nothing, reads game files only, never starts Steam or ONI.
#   .\build.ps1            compile and check the contract with the installed game
#   .\build.ps1 -Check     also check the start save and the installed bridge, which SETUP.md sets up
param([switch]$Check)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
# ONI_GAME_DIR names the game folder if it is not Steam's default. See SETUP.md.
$m=Join-Path $(if($env:ONI_GAME_DIR){$env:ONI_GAME_DIR}else{'C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded'}) 'OxygenNotIncluded_Data\Managed'
if(!(Test-Path "$m\Assembly-CSharp.dll")){throw "ONI not found at $m. Set ONI_GAME_DIR, see SETUP.md"}
# ..\docs is generated. research\ at the top of the repository has the only files to edit. Fixed line endings give a run the same hashes on every computer.
$null=New-Item -ItemType Directory -Force ..\docs
foreach($f in 'mcp-design.md','materials.csv'){
    $source=Join-Path '..\..\..\research' $f
    if(!(Test-Path $source)){throw "research\$f not found. Build from a full checkout of the repository"}
    [IO.File]::WriteAllText((Join-Path (Resolve-Path ..\docs) $f),[IO.File]::ReadAllText((Resolve-Path $source)).Replace("`r`n","`n"))
}
$c="$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$base='..\..\headless\v0.6'
$bridge="$base\BenchHeadless\BenchHeadless.dll"
# Used exactly as they worked in the dig and cot pilots
$pins=[ordered]@{
    '..\..\dig-pilot\game\NativeDig.cs'='ED8360E2DAE4B22B20A7597E583BB9F5A33800C64E513A32AE86AC3D536347FD'
    '..\..\cot-pilot\game\Survey.cs'='B140321AFAF7A2ABD06142387ECC93D9221FF32EBE33D619AA73F78A4397CDFB'
    '..\..\cot-pilot\game\Facts.cs'='EAFD1573B83FFD64B07192AE4B5A40E1741EF280752EC41678D4B1F1B8B67818'
    '..\..\research\native-placement\NativeBuild.cs'='42B2976FA9826100EA322F1E878456C89BA17D89F54F1DE9E49802F155D1137B'}
$refs='mscorlib','System','System.Core','netstandard','Newtonsoft.Json','Assembly-CSharp','Assembly-CSharp-firstpass','UnityEngine','UnityEngine.CoreModule','UnityEngine.UI','UnityEngine.UIModule','0Harmony' | ForEach-Object {"/r:$m\$_.dll"}
$forms='System.Management','System.Windows.Forms','System.Drawing','System.Web.Extensions' | ForEach-Object {"/r:$_.dll"}
& $c /nologo /nostdlib /noconfig /optimize+ /warn:4 /warnaserror+ /nowarn:1701,1702 /target:library /out:RunHelper.dll @refs "/r:$bridge" Mod.cs Host.cs Identity.cs MapReader.cs StatusReader.cs InspectReader.cs OrderReader.cs FindReader.cs WorldReader.cs Checkpoint.cs ResearchReader.cs SkillReader.cs ChoreReader.cs ScheduleReader.cs PrintableReader.cs DigArea.cs BlueprintOrder.cs CancelOrders.cs DeconstructOrder.cs PriorityOrder.cs HarvestOrder.cs SweepOrder.cs MopArea.cs MoveOrder.cs ReportReader.cs ResourceReader.cs BuildReader.cs Configurator.cs Controls.cs Errands.cs Actions.cs NotifierWatch.cs AdvanceWatch.cs Endings.cs Ending.cs Evaluation.cs @($pins.Keys) "$base\Session.cs"
if($LASTEXITCODE){throw 'Helper build failed'}
. .\contract.ps1
[IO.File]::WriteAllText("$PSScriptRoot\expected.txt","$($own.Mvid)|$($bridgeModule.Mvid)")
$facts='..\..\cot-pilot\game\Facts.cs'
& $c /nologo /warn:4 /target:exe /main:BenchRun.Controller /out:BenchRunner.exe @forms Controller.cs Watcher.cs Ending.cs Outside.cs $facts "$base\Runner.cs" "$base\Session.cs"
if($LASTEXITCODE){throw 'Runner build failed'}
# The same runner for tests\test_run.py: temporary folders, stand-in game and Codex
& $c /nologo /warn:4 /define:TEST /target:exe /main:BenchRun.Controller /out:Rehearsal.exe @forms Controller.cs Watcher.cs Ending.cs Rehearsal.cs $facts "$base\Runner.cs" "$base\Session.cs"
if($LASTEXITCODE){throw 'Rehearsal build failed'}
# The icon in the notification area, beside the folder app that it starts
& $c /nologo /warn:4 /warnaserror+ /target:winexe /out:..\ONIBench.exe @forms ..\app\ONIBench.cs
if($LASTEXITCODE){throw 'Tray build failed'}
if($Check){
    & .\BenchRunner.exe check
    if($LASTEXITCODE){throw 'File check failed'}
}
"RunHelper.dll SHA-256 $((Get-FileHash RunHelper.dll).Hash)"
