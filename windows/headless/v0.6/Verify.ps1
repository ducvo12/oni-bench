# Read only managed metadata from the installed build. Don't load the engine.
$reader=[Reflection.Assembly]::LoadFrom("$m\0Harmony.dll").GetType('Mono.Cecil.AssemblyDefinition').GetMethod('ReadAssembly',[Type[]]@([string]))
$g=$reader.Invoke($null,@("$m\Assembly-CSharp.dll")).MainModule
$k=$reader.Invoke($null,@("$m\Assembly-CSharp-firstpass.dll")).MainModule
$b=$reader.Invoke($null,@("$PSScriptRoot\BenchHeadless\BenchHeadless.dll")).MainModule
$runner=$reader.Invoke($null,@("$PSScriptRoot\BenchRunner.exe")).MainModule
function Confirm-HookTarget([string]$owner,[string]$method,[string]$signature){
    $type=$g.GetType($owner)
    if(!$type){$type=$k.GetType($owner)}
    if(!$type){throw "Missing $owner"}
    $found=@($type.Methods | Where-Object {
        $_.Name -ceq $method -and !$_.HasGenericParameters -and
        (!$signature -or ($_.Parameters.ParameterType.FullName -join ',') -ceq $signature)
    })
    if($found.Count -ne 1 -or !$found[0].HasBody){throw "Changed hook $owner.$method ($signature)"}
    $found[0]
}
$matchesFound=[regex]::Matches([IO.File]::ReadAllText("$PSScriptRoot\Bridge.cs"),'Hook\(typeof\(([\w.]+)\),"(\w+)"')
foreach($hit in $matchesFound){
    $owner=$hit.Groups[1].Value
    $method=$hit.Groups[2].Value
    $sig=switch("$owner.$method"){
        'SaveLoader.Save' {'System.String,System.Boolean,System.Boolean'}
        'SaveLoader.Load' {'System.String'}
        'Util.KInstantiateUI' {'UnityEngine.GameObject,UnityEngine.GameObject,System.Boolean'}
        'KMod.Manager.NotifyDialog' {'System.String,System.String,UnityEngine.GameObject'}
        'ConfirmDialogScreen.PopupConfirmDialog' {'System.String,System.Action,System.Action,System.String,System.Action,System.String,System.String,System.String,UnityEngine.Sprite'}
        'SpeedControlScreen.Pause' {'System.Boolean,System.Boolean'}
        'SpeedControlScreen.Unpause' {'System.Boolean'}
        'LogicCircuitManager.PropagateSignals' {'System.Boolean'}
        default {''}
    }
    $target=Confirm-HookTarget $owner $method $sig
    if($method -in 'UnsafeSim200ms','SimEveryTick' -and $target.Parameters[0].ParameterType.FullName -ne 'System.Single'){throw 'Step signature changed'}
}
foreach($name in 'SaveScreenshot','SaveColonyPreview','Update','OnNewDay','OnResize','RefreshRenderTextureSize'){
    [void](Confirm-HookTarget Timelapser $name)
}
$load=Confirm-HookTarget LoadScreen DoLoad System.String
if($load.Body.Instructions.Operand -notcontains 766861){throw 'Unexpected ONI build'}
if($g.GetType('SpeedControlScreen').Fields.Name -notcontains 'pauseCount'){throw 'Pause state changed'}
$ultra=$g.GetType('SpeedControlScreen').Fields | Where-Object Name -eq ultraSpeed
if(!$ultra.IsPublic -or $ultra.FieldType.FullName -ne 'System.Single' -or
    (Confirm-HookTarget SpeedControlScreen OnChanged).Body.Instructions.Operand.Name -notcontains 'ultraSpeed'){
    throw 'Speed multiplier changed'
}
$sim=(Confirm-HookTarget Game SimEveryTick).Body.Instructions
if($sim[1].Operand -ne [single]0.2 -or $sim[2].Operand.Name -ne 'Min'){throw 'Simulation clamp changed'}
if($sim[3].OpCode.Name -notin 'starg.s','starg'){throw 'Recheck delta capture before clamp'}
$profile=[regex]::Matches([IO.File]::ReadAllText("$PSScriptRoot\Timing.cs"),'Probe\(h,"([\w+]+)","(\w+)"')
foreach($hit in $profile){
    $owner=$hit.Groups[1].Value.Replace('+','/')
    $method=$hit.Groups[2].Value
    $target=Confirm-HookTarget $owner $method
    if($target.ReturnType.FullName -ne 'System.Void'){throw "Unexpected profiler signature $owner.$method"}
}
$job=(Confirm-HookTarget JobManager Run).Body.Instructions
$barriers=@($job | Where-Object {$_.OpCode.Name -eq 'callvirt' -and $_.Operand.FullName -eq 'System.Boolean System.Threading.WaitHandle::WaitOne()'})
if($barriers.Count -ne 1){throw 'Recheck worker barrier'}
Write-Host "Verified $($profile.Count) timing targets and one JobManager barrier."
$ops=$b.GetType('Bench.Bridge').Methods.Body.Instructions.Operand
if($ops.Name -contains 'SetValue'){throw 'Pause state must remain read-only'}
$popup=$b.GetType('Bench.Bridge').Methods | Where-Object Name -eq Popup
if(($popup.Parameters.ParameterType.FullName -join ',') -ne 'ConfirmDialogScreen,System.String,System.Action,System.Action,System.Action,System.String'){
    throw 'Dialog callback types differ from ONI'
}
if($ops.Name -notcontains 'OnSelect_OK'){throw 'Native dialog acknowledgement missing'}
foreach($name in 'StartDelayedSave','LoadHeader','DoLoad','get_isBatchMode','get_graphicsDeviceType','Pause','Unpause'){
    if($ops.Name -notcontains $name){throw "Missing $name"}
}
foreach($name in 'set_deltaTime','set_timeScale','set_fixedDeltaTime','StepTheSim','set_targetFrameRate','set_vSyncCount','SetActiveSaveFilePath','Kill','Start'){
    if($ops.Name -contains $name){throw "Unexpected mod call $name"}
}
foreach($module in $b,$runner){
    foreach($r in $module.GetMemberReferences()){
        if($r.DeclaringType.FullName -match '^System.Net\.'){throw 'Unexpected networking reference'}
    }
}
if($ops.Name -notcontains 'set_captureDeltaTime' -or $ops.Name -notcontains 'get_captureDeltaTime'){throw 'Missing fixed capture clock'}
if($ops.Name -contains 'GetEntry'){throw 'Report sampling must be read-only'}
$logic=(Confirm-HookTarget LogicCircuitManager .cctor).Body.Instructions
if($logic[0].Operand -ne [single]0.1 -or $logic[1].Operand.Name -ne 'ClockTickInterval'){throw 'Logic interval changed'}
Write-Host "Verified $($matchesFound.Count+6) hook targets, speed slot, simulation cap, logic interval and capture clock. No direct timeScale or fixedDeltaTime writes."
