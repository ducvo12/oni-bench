$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
# ONI_GAME_DIR names the game folder if it is not Steam's default. See SETUP.md.
$m=Join-Path $(if($env:ONI_GAME_DIR){$env:ONI_GAME_DIR}else{'C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded'}) 'OxygenNotIncluded_Data\Managed'
if(!(Test-Path "$m\Assembly-CSharp.dll")){throw "ONI not found at $m. Set ONI_GAME_DIR, see SETUP.md"}
$c="$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$refs='mscorlib','System','System.Core','netstandard','Assembly-CSharp','Assembly-CSharp-firstpass','UnityEngine','UnityEngine.CoreModule','UnityEngine.InputLegacyModule','UnityEngine.IMGUIModule','UnityEngine.TextRenderingModule','UnityEngine.UI','0Harmony','Newtonsoft.Json','UnityEngine.UIModule','UnityEngine.UIElementsModule','UnityEngine.TextCoreTextEngineModule','UnityEngine.VideoModule' | ForEach-Object {"/r:$m\$_.dll"}
& $c /nologo /nostdlib /noconfig /target:library /out:BenchHeadless\BenchHeadless.dll "/r:$m\FMODUnity.dll" @refs Session.cs Bridge.cs Timing.cs
if($LASTEXITCODE){exit 1}
& $c /nologo /target:winexe /out:BenchRunner.exe /r:System.Management.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll Runner.cs Session.cs
if($LASTEXITCODE){exit 1}
. .\Verify.ps1
& $c /nologo /target:exe /define:TEST /main:Offline /out:Offline.exe "/r:$m\0Harmony.dll" /r:System.Management.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll Runner.cs Session.cs Bridge.cs Timing.cs Offline.cs
if($LASTEXITCODE){exit 1}
foreach($test in "device","probe","clock","heartbeat","camera","notice","blocked","callback","rates","cancel","drift","timeout","manual","nativepause","audio","sharing",
    "substeps","boundary","extraerror","fixed","fixedmanual","fixeddrift","fixedclock","fixedcancel","fixedtimeout","harmony"){
    & .\Offline.exe $test
    if($LASTEXITCODE){throw "Test failed $test"}
}
