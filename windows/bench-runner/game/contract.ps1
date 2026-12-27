# Checks the built helper and the game facts it relies on by reading IL. Runs no game code.
$cecil=[Reflection.Assembly]::LoadFrom("$m\0Harmony.dll").GetType('Mono.Cecil.AssemblyDefinition').GetMethod('ReadAssembly',[Type[]]@([string]))
function Read-Module($path){$cecil.Invoke($null,@((Resolve-Path -LiteralPath $path).Path)).MainModule}
$game=Read-Module "$m\Assembly-CSharp.dll"
$own=Read-Module "$PSScriptRoot\RunHelper.dll"
$bridgeModule=Read-Module (Join-Path $PSScriptRoot $bridge)
$bad=0
function Confirm-That($ok,$what){if($ok){"ok    $what"}else{$script:bad++;"FAIL  $what"}}
function Test-Fact($type,$name,$has,$not,$why){
    $il=@($game.GetType($type).Methods | Where-Object {$_.Name -eq $name -and $_.HasBody} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
    $missing=@($has | Where-Object {$x=$_;!($il | Where-Object {$_.Contains($x)})})
    $extra=@($not | Where-Object {$x=$_;$il | Where-Object {$_.Contains($x)}})
    Confirm-That ($il -and !$missing -and !$extra) "$type.$name  $why $missing $extra"
}
Confirm-That ("$($game.Mvid)" -eq '41e84cff-1b2c-485b-a1a3-f7235d6240d6') 'installed game is the build this was traced on'
Test-Fact BedConfig CreateBuildingDef @('CONSTRUCTION_MASS_KG::TIER3','RAW_MINERALS_OR_WOOD') @() 'a cot takes one amount of raw mineral or wood'
Test-Fact PlanScreen CopyBuildingOrder @('PlanScreen::OpenCategoryByName','PlanScreen::OnSelectBuilding') @() 'opens the category and presses the button'
Test-Fact PlanScreen OnSelectBuilding @('KScreen::Show','ProductInfoScreen::ConfigureScreen') @() 'shows the info screen before filling it'
Test-Fact ProductInfoScreen Awake @('stfld MaterialSelectionPanel ProductInfoScreen::materialSelectionPanel') @() 'makes the material panel when first shown'
Test-Fact ProductInfoScreen ActivateAppropriateTool @('PlanScreen::IsDefBuildable','MaterialSelectionPanel::AllSelectorsSelected') @() 'no blueprint without stock'
Test-Fact MaterialSelector TrySelectMaterial @('MaterialSelector::IsEnoughMass') @() 'ignores materials that are short'
Test-Fact DragTool AddDragPoint @('Grid::IsVisible','DragTool::OnDragTool') @() 'fog check on the clicked cell'
Test-Fact BuildTool TryBuild @('BuildingDef::TryPlace') @() 'placement'
Test-Fact GridCompositor Start @('Klei/PostFX/GridCompositor') @() 'uses the shader the helper looks for'
Test-Fact Constructable OnSpawn @('MaterialNeeds::UpdateNeed') @() 'material is reserved on start'
Test-Fact WorldInventory Update @('accessibleUpdateIndex') @() 'counts material by material'
Test-Fact WorldSelector OnWorldRowClicked @('WorldContainer::get_IsDiscovered','CameraController::ActiveWorldStarWipe') @() 'the player can look at a discovered world'
Test-Fact WorldSelector RefreshToggles @('WorldContainer::get_IsDiscovered','ClusterGridEntity::get_Name') @() 'its list has the discovered worlds by this name'
Test-Fact WorldSelector SpawnToggles @('ClusterManager::GetWorldIDsSorted') @('WorldContainer::get_IsModuleInterior') 'its list includes rocket interiors'
Test-Fact ClusterManager DestoryRocketInteriorWorld @('ClusterManager::UnregisterWorldContainer') @() 'a dismantled rocket leaves the list of worlds'
Test-Fact WorldContainer get_maximumBounds @('WorldContainer::worldOffset','WorldContainer::worldSize','WorldContainer::hiddenYOffset','ldc.i4.1') @() 'the last column and row, without rows still hidden'
# What get_status reports is what these screens show
Test-Fact GameUtil GetFormattedInt @('ldstr F0') @() 'whole numbers'
Test-Fact KleiFormatters.StandardPercentageFloatFormatter AppendValue @('ldstr ##0.#','ldstr ##0','ldc.r4 99.5','ldc.r4 0.1') @() 'percentages'
Test-Fact KleiFormatters.StandardFloatFormatter AppendValue @('ldstr #,###','ldstr #,##0.##','ldc.r4 10') @() 'whole from 10 on, else two decimals'
Test-Fact KleiFormatters.CaloriesFormatter AppendValue @('ldc.r4 1000','KleiFormatters.StandardFloatFormatter') @() 'kilocalories from 1000 calories on'
Test-Fact KleiFormatters.CyclesFormatter AppendValue @('ldc.r4 100','ldc.r4 600','ldstr F1','KleiFormatters.TimeFormatter') @() 'tenths of a cycle, then seconds'
Test-Fact KleiFormatters.TimeFormatter AppendValue @('conv.i4') @() 'whole seconds, cut off'
Test-Fact VitalsTableScreen get_value_stress_label @('Database.Amounts::Stress','AmountInstance::GetValueString') @() 'stress column'
Test-Fact AsPercentAmountDisplayer ToPercent @('ldc.r4 100','AmountInstance::GetMax') @() 'stress is a percentage of its maximum'
Test-Fact QualityOfLifeAttributeFormatter GetFormattedAttribute @('AttributeInstance::GetTotalDisplayValue') @() 'morale'
Test-Fact MeterScreen_Rations OnTooltip @('WorldContainer::get_worldInventory','CountAmount','GameUtil::GetFormattedCalories') @() 'food of a world'
Test-Fact MeterScreen RefreshMinions @('Components::LiveMinionIdentities') @() 'population'
Test-Fact SimpleInfoScreen OnSelectTarget @('KSelectable::GetStatusItemGroup','ldstr Main') @() 'statuses of the details panel, the main one first'
Test-Fact SimpleInfoScreen DoAddStatusItem @('StatusItem::showInHoverCardOnly') @() 'statuses that the panel leaves out'
Test-Fact NotificationScreen AddNotification @('NotificationScreen::notifications','Notification::get_titleText') @() 'the active notifications, one entry per title'
Test-Fact NotificationScreen OnClick @('Notification::get_clickFocus','ClusterUtil::GetMyWorldId') @() 'a click shows the world'
Test-Fact Notifier Add @('Notification::set_GameTime') @() 'adding a notification again gives it a new time'
Test-Fact ResearchButtonImageToggleState RefreshProgressBar @('TechInstance::GetTotalPercentageComplete') @() 'the only overall research progress'
Test-Fact MinionTodoSideScreen PopulateElements @('Schedule::GetCurrentScheduleBlock','ScheduleBlock::name') @() 'the current activity'
Test-Fact TelepadSideScreen Update @('Operational::get_IsOperational','GameFlowManager::IsGameOver','Immigration::get_ImmigrantsAvailable') @() 'when the Printing Pod shows its time'
Test-Fact TelepadSideScreen get_TimeRemainingString @('Telepad::GetTimeRemaining','ldstr F1','GameUtil::GetFormattedCycles') @() 'the time until the next print'
# What get_reports reports is what the Daily Reports screen shows
Test-Fact ReportScreen OnShow @('ReportManager::get_TodaysReport') @() 'opens with Today'
Test-Fact ReportScreen ShowReport @('ReportManager::FindReport') @() 'shows other cycles by their number'
Test-Fact ReportScreen Refresh @('ReportManager::ReportGroups','DailyReport::GetEntry','ReportEntry::accumulate','ReportGroup::reportIfZero','DailyReport::day') @() 'its lines and its title'
Test-Fact ReportManager FindReport @('ReportManager::dailyReports','ReportManager::todaysReport','DailyReport::day') @('newobj','GetNewNoteId') 'closed reports and Today'
Test-Fact ReportManager OnNightTime @('ReportManager::dailyReports','ReportManager::todaysReport','GameUtil::GetCurrentCycle','DailyReport::day') @('RemoveAt','RemoveRange','Clear()') 'closes Today at nightfall, opens the next cycle, and drops no report'
Test-Fact ReportScreenEntry SetMainEntry @('ReportEntry::contextEntries','ReportScreenEntryRow::SetLine') @() 'the unfolded lines have the same three columns'
Test-Fact ReportScreenEntryRow SetLine @('ReportEntry::get_Positive','ReportEntry::get_Negative','ReportEntry::get_Net','neg','ReportGroup::formatfn','ReportGroup::groupFormatfn','NoteCounter::get_PositiveCount','NoteCounter::get_NegativeCount','ReportEntry::contextEntries') @() 'the cells'
Test-Fact ReportScreenEntryRow OnNoteTooltip @('ReportEntry::CollectNotes','ReportEntry::Sort','GameObject::get_activeInHierarchy','GroupFormattingFn::Invoke','FormattingFn::Invoke') @() 'the hover texts'
Test-Fact ReportScreenEntryRow OnPositiveNoteTooltip @('ReportGroup::posNoteOrder') @() 'over Added'
Test-Fact ReportScreenEntryRow OnNegativeNoteTooltip @('ReportGroup::negNoteOrder') @() 'over Removed'
Test-Fact ReportManager/ReportEntry CollectNotes @('NoteStorage::CollectNotes') @('stfld') 'reads only'
Test-Fact ReportManager .ctor @('GameUtil::GetFormattedRoundedJoules') @() 'power in J or kJ'
# Every line that the screen can have, as <ReportType>:<name>. ReportReader.cs has the same types for the 15 metrics
$lines=@();$before='';$type=''
foreach($i in ($game.GetType('ReportManager').Methods | Where-Object {$_.Name -eq '.ctor'}).Body.Instructions){
    $code="$($i.OpCode)"
    if($before -eq 'dup' -and $code -match '^ldc\.i4'){$type=if($code -match '\d$' -and $code -notmatch 'i4$' -and $null -eq $i.Operand){$code -replace '.*\.',''}else{"$($i.Operand)"}}
    if("$($i.Operand)" -match 'ENDOFDAYREPORT/(\w+)::NAME$'){$lines+="${type}:$($Matches[1])"}
    $before=$code
}
Confirm-That (($lines -join ' ') -eq ('1:CALORIES_CREATED 2:STRESS_DELTA 5:DISEASE_ADDED 4:DISEASE_STATUS 3:LEVEL_UP 6:TOILET_INCIDENT 7:CHORE_STATUS 21:NUMBER_OF_DOMESTICATED_CRITTERS ' +
    '22:NUMBER_OF_WILD_CRITTERS 23:ROCKETS_IN_FLIGHT 10:WORK_TIME 11:TRAVEL_TIME 12:PERSONAL_TIME 13:IDLE_TIME 18:OXYGEN_CREATED 19:ENERGY_USAGE 20:ENERGY_WASTED ' +
    '16:CONTAMINATED_OXYGEN_TOILET 17:CONTAMINATED_OXYGEN_SUBLIMATION')) 'the lines of the Daily Reports and their order'
Confirm-That (@($game.GetType('SpeedControlScreen').Fields | Where-Object {$_.Name -eq 'pauseCount' -and "$($_.FieldType)" -eq 'System.Int32'}).Count -eq 1) 'SpeedControlScreen.pauseCount is a number'
Confirm-That (@($game.GetType('WorldInventory').Fields | Where-Object {$_.Name -eq 'Inventory' -and "$($_.FieldType)" -like 'System.Collections.Generic.Dictionary*'}).Count -eq 1) 'WorldInventory.Inventory is a dictionary'
Confirm-That (@($bridgeModule.GetType('Bench.Bridge').Fields | Where-Object {$_.Name -eq 'phase' -and $_.IsStatic -and "$($_.FieldType)" -eq 'System.String'}).Count -eq 1) 'the bridge has the static text field phase'
Confirm-That (@($own.Types | Where-Object {"$($_.BaseType)" -eq 'KMod.UserMod2'}).Count -eq 1) 'the helper has exactly one mod entry point'
$used=@($own.GetMemberReferences() | ForEach-Object {"$_"})
$forbidden=@($used | Where-Object {$_ -match 'BuildingDef::(TryPlace|TryReplaceTile|Build|Instantiate)\(|::KInstantiate|::Instantiate|SimMessages::|::PlaceDig|ObjectLayerIndexer::set_Item|SpeedControlScreen::(Pause|Unpause|SetSpeed|TogglePause)|SaveLoader::|LoadScreen::|::set_timeScale|::set_captureDeltaTime|MaterialNeeds::UpdateNeed|KPlayerPrefs::|DebugHandler::set_|::set_SandboxModeActive|::(SetActiveWorld|ActiveWorldStarWipe|TimelapseModeOverrideActiveWorld|SetDiscovered|LookAtSurface|RevealSurface|RevealHiddenY)\(|Grid::Reveal|Notifier::(Add|Remove)|Notification::(Clear|set_)|NotificationManager::|Messenger::|Research::(Set|Cancel)|Immigration::(End|set_)|ReportManager::(ReportValue|OnNightTime)|DailyReport::(GetEntry|AddData|\.ctor)|ReportEntry::(Add|\.ctor)|NoteStorage::|ReportScreen::'})
Confirm-That ($used.Count -gt 0 -and !$forbidden) "no direct placement, spawning, digging, pausing, saving, loading, revealing, switching worlds, dismissing notifications or changing reports ($($used.Count) member references) $forbidden"
$writes=@($own.Types | Where-Object {$_.Namespace -in 'BenchRun','CotPilot','DigPilot','NativePlacement'} | ForEach-Object {$_.Methods;$_.NestedTypes | ForEach-Object {$_.Methods}} | Where-Object {$_.HasBody} | ForEach-Object {$_.Body.Instructions} |
    Where-Object {"$($_.OpCode)" -match '^stfld|^stsfld' -and "$($_.Operand.DeclaringType.Scope)" -ne "$($own.Name)"} | ForEach-Object {"$($_.Operand)"} |
    Where-Object {$_ -ne 'System.Int32 HarmonyLib.HarmonyMethod::priority'})
Confirm-That (!$writes) "no game field is written $writes"
# Private fields that MapReader.cs reads to tell a reissued order from the old one, and the notifications for StatusReader.cs
foreach($f in 'NotificationScreen::notifications System.Collections.Generic.List`1<Notification>','Uprootable::chore Chore','Harvestable::chore Chore','Clearable::clearHandle HandleVector`1/Handle<System.Int32>'){
    $t,$n,$k=$f -split '::| '
    Confirm-That (@($game.GetType($t).Fields | Where-Object {$_.Name -eq $n -and !$_.IsPublic -and !$_.IsStatic -and "$($_.FieldType)" -eq $k}).Count -eq 1) "$t.$n is a private $k"
}
foreach($p in $pins.Keys){Confirm-That ((Get-FileHash $p).Hash -eq $pins[$p]) "$(Split-Path $p -Leaf) is the file that worked live"}
if($bad){throw "$bad contract checks failed"}
