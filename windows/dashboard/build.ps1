# Builds, tests and optionally redraws the review images. Uses only the compiler that ships with Windows.
#   .\build.ps1            compile and test
#   .\build.ps1 -Review    also write review\*.png
param([switch]$Review)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$net = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$out = Join-Path $here 'OniBenchDashboard.exe'
$refs = @("$net\System.dll", "$net\System.Core.dll", "$net\System.Xaml.dll", "$net\System.Xml.dll", "$net\System.Web.Extensions.dll",
    "$net\WPF\WindowsBase.dll", "$net\WPF\PresentationCore.dll", "$net\WPF\PresentationFramework.dll",
    "$net\WPF\UIAutomationProvider.dll", "$net\WPF\UIAutomationTypes.dll") | ForEach-Object { "/reference:$_" }
# Generated files, not in git: the icon and the synthetic runs
if (-not (Test-Path "$here\src\app.ico")) { & "$here\tools\make_icon.ps1" }
if (-not (Test-Path "$here\fixtures") -or -not (Test-Path "$here\example\map-final.json")) { python -B "$here\tools\make_fixtures.py"; if ($LASTEXITCODE) { throw 'Synthetic runs failed.' } }
$src = Get-ChildItem (Join-Path $here 'src') -Filter *.cs | ForEach-Object FullName
& "$net\csc.exe" /nologo /noconfig /target:winexe /platform:anycpu /optimize+ /warn:4 /warnaserror+ /codepage:65001 `
    "/out:$out" "/win32manifest:$here\src\app.manifest" "/win32icon:$here\src\app.ico" `
    "/resource:$here\src\Main.xaml,Main.xaml" "/resource:$here\src\app.ico,app.ico" $refs $src
if ($LASTEXITCODE) { throw 'Compile failed.' }

function Invoke-Quiet([string[]]$Arguments) {
    $p = Start-Process $out -ArgumentList $Arguments -PassThru -WindowStyle Hidden
    $p.PriorityClass = 'BelowNormal'
    if (-not $p.WaitForExit(180000)) { $p.Kill(); throw 'Timed out.' }
    $p.ExitCode
}
New-Item -ItemType Directory -Force (Join-Path $here 'review') | Out-Null
$code = Invoke-Quiet '--test'
Get-Content (Join-Path $here 'review\tests.txt') -Encoding UTF8
if ($code) { throw 'Tests failed.' }
if (Invoke-Quiet '--smoke') { throw 'The window did not open.' }
'The real window opened off screen without activation, drew and closed.'
if ($Review) { if (Invoke-Quiet '--review', "`"$here\review`"") { throw 'Review images failed.' }; 'Review images written.' }
