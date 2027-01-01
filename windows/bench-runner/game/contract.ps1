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
# What the inspection tools report is what these panels, statuses and overlays show
Test-Fact Diggable OnSolidChanged @('ldc.i4 255','ldc.i4 251','ldc.i4 200','ldc.i4 150','ldc.i4.s 50','SkillPerks::CanDigVeryFirm','SkillPerks::CanDigNearlyImpenetrable','SkillPerks::CanDigSuperDuperHard','SkillPerks::CanDigRadioactiveMaterials','SkillPerks::CanDigUnobtanium') @() 'the skill that a hardness needs'
Test-Fact DigToolHoverTextCard UpdateHoverElements @('GameUtil::GetHardnessString') @() 'hardness'
Test-Fact SelectToolHoverTextCard UpdateHoverElements @('GameUtil::GetDecorAtCell','Grid::Radiation') @() 'decor and radiation of a tile'
Test-Fact RoomType GetRoomEffectsString @('ROOMS/EFFECTS::HEADER','Effect::CreateTooltip') @() 'bonuses of a room, under a heading'
Test-Fact RoomType GetCriteriaString @('RoomType::get_primary_constraint','RoomType::get_additional_constraints','Constraint::name') @() 'its requirements'
Test-Fact SimpleInfoScreen RefreshStoragePanel @('IStorage::ShouldShowInUI') @() 'which contents a panel shows'
Test-Fact SimpleInfoScreen OnStorageCollapsibleRowExpanded @('IStorage::GetItems') @() 'and all of them'
Test-Fact AdditionalDetailsPanel RefreshDetailsPanel @('GameUtil::CollectAllDescriptors','PrimaryElement::get_Temperature','PrimaryElement::get_DiseaseCount') @() 'the details panel'
Test-Fact Geyser CollectDescriptors @('Studyable::get_Studied') @() 'a geyser tells more after its analysis'
Test-Fact ThresholdSwitchSideScreen UpdateLabels @('IThresholdSwitch::get_CurrentValue','IThresholdSwitch::Format') @() 'reading of a sensor'
Test-Fact ReachabilityMonitor/Instance .ctor @('UpdateReachability') @() 'reachability is known at once, also while paused'
Test-Fact Workable GetPercentComplete @('Workable::workTimeRemaining','Workable::workTime','ldc.r4 -1') @() 'progress of an errand'
Test-Fact MinionVitalsPanel GetInternalTemperatureLabel @('TemperatureVulnerable::get_TemperatureWarningLow','TemperatureVulnerable::get_TemperatureWarningHigh') @() 'needs of a plant'
Test-Fact MinionVitalsPanel GetAirPressureTooltip @('PressureVulnerable::GetExternalPressure') @() 'the pressure at a plant'
Test-Fact MinionVitalsPanel check_receptacle @('ReceptacleMonitor::HasOperationalReceptacle') @() 'its planter'
Test-Fact MinionVitalsPanel GetRadiationLabel @('PlantAttributes::MinRadiationThreshold','PlantAttributes::MaxRadiationThreshold') @() 'its radiation limits'
Test-Fact MinionVitalsPanel/AmountLine TryUpdate @('AmountInstance::hide') @() 'amounts that the panel leaves out'
Test-Fact Growing PercentOfCurrentHarvest @('Growing::maturity','AmountInstance::GetMax') @() 'growth'
Test-Fact MinionPersonalityPanel RefreshTraitsPanel @('Traits::TraitList','String::IsNullOrEmpty') @() 'traits with a name'
Test-Fact MinionPersonalityPanel RefreshEquipmentPanel @('MinionIdentity::GetEquipment','AssignableSlotInstance::IsAssigned') @() 'clothing and suits'
Test-Fact VitalsTableScreen on_tooltip_sicknesses @('SicknessInstance::get_ExposureInfo') @() 'where a disease comes from'
Test-Fact VitalsTableScreen get_value_sickness_label @('SicknessInstance::GetInfectedTimeRemaining') @() 'how long it lasts'
Test-Fact Butcherable CreateDrops @('Butcherable::drops') @() 'what a critter leaves behind'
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
# What get_resources reports is the column Available of the Resources screen
Test-Fact AllResourcesScreen SpawnRows @('GameTags::MaterialCategories','GameTags::CalorieCategories','GameTags::UnitCategories','ldc.i4.0','ldc.i4.1','ldc.i4.2','List`1<Tag>::Sort') @() 'its categories: mass, calories, units, then sorted'
Test-Fact 'AllResourcesScreen/<>c' '<SpawnRows>b__27_0' @('GameTagExtensions::ProperNameStripLink','String::CompareTo') @() 'by name'
Test-Fact AllResourcesScreen SpawnCategoryRow @('DiscoveredResources::GetDiscoveredResourcesFromTag','GameTagExtensions::ProperNameStripLink','AllResourcesScreen::resourceRows','::ContainsKey') @('Sort') 'a row for each discovery, in their order, once'
Test-Fact AllResourcesScreen EnableCategoriesByActiveChildren @('DiscoveredResources::GetDiscoveredResourcesFromTag','::get_Count') @() 'hides a category without a discovery'
Test-Fact AllResourcesScreen RefreshRows @('WorldInventory::GetAmount','WorldInventory::get_HasValidCount','ALLRESOURCESSCREEN::FIRST_FRAME_NO_DATA','ldstr 0.#','GameUtil::GetFormattedMass','GameUtil::GetFormattedCalories','GameUtil::GetFormattedUnits','::CountAmount(','RationTracker::CountAmountForItemWithID') @('StoredPrivate') 'the column'
Test-Fact WorldInventory GetAmount @('WorldInventory::GetTotalAmount','MaterialNeeds::GetAmount','sub','ldc.r4 0','Mathf::Max') @() 'without what is reserved'
Test-Fact WorldInventory Update @('Pickupable::get_TotalAmount','GameTags::StoredPrivate','WorldInventory::hasValidCount') @('Grid::Visible','Grid::Mass','Grid::Element') 'items of the world, not cells, whether revealed or not'
Test-Fact KleiFormatters.MassFormatter AppendValue @('ldc.r4 5E-06','ldc.r4 1E+09','Mathf::Floor','ldc.r4 0.005','ldc.r4 1000000','ldc.r4 5','ldc.r4 5000','ldc.r4 1000') @() 'units from micrograms to tonnes'
Test-Fact KleiFormatters.UnitsFormatter AppendValue @('KleiFormatters.StandardFloatFormatter') @() 'counts'
Confirm-That (@($game.GetType('AllResourcesScreen').Fields | Where-Object {$_.Name -eq 'resourceRows' -and !$_.IsPublic -and "$($_.FieldType)" -like 'System.Collections.Generic.Dictionary*'}).Count -eq 1) 'AllResourcesScreen.resourceRows is a dictionary'
# What get_buildable reports is the construction menu, its info panel and the panel for rocket modules
Test-Fact PlanScreen InitializeToggles @('TUNING.BUILDINGS::PLANORDER','Game::IsCorrectDlcActiveForCurrentSave','ldstr STRINGS.UI.BUILDCATEGORIES.','ldstr NAME') @() 'the categories and their names'
Test-Fact PlanScreen BuildButtonList @('PlanInfo::buildingAndSubcategoryData','BuildingDef::IsAvailable','BuildingDef::ShouldShowInBuildMenu','Game::IsCorrectDlcActiveForCurrentSave','ldstr default','PlanScreen::LAST_SUBCATEGORIES','PlanScreen::stableSubcategoryOrder') @() 'the entries and their order'
Test-Fact PlanBuildingToggle CheckResearch @('PlanScreen::TechRequirementsMet','stfld System.Boolean PlanBuildingToggle::researchComplete') @() 'what needs research'
Test-Fact PlanBuildingToggle StandardDisplayFilter @('PlanBuildingToggle::researchComplete') @('MaterialsMet','GetBuildableState','WorldInventory') 'has no button, unlike what lacks materials'
Test-Fact PlanScreen TechRequirementsMet @('DebugHandler::InstantBuildMode','Game::get_SandboxModeActive','TechItem::IsComplete') @() 'research or sandbox'
Test-Fact TechItem IsComplete @('Tech::IsComplete','TechItem::IsPOIUnlocked') @() 'learned or found'
Test-Fact MaterialSelector RefreshToggleContents @('DiscoveredResources::IsDiscovered','DebugHandler::InstantBuildMode','Game::get_SandboxModeActive','WorldInventory::GetAmount','MaterialSelector::SetWholeNumberText') @() 'the discovered materials and the stock of the shown world'
Test-Fact MaterialSelector SetWholeNumberText @('ldstr 0') @() 'as a whole number'
Test-Fact MaterialSelector ElementSorter @('Assets::TryGetPrefab','IHasSortOrder','ElementLoader::GetElement','Element::buildMenuSort','Element::idx','IHasSortOrder::get_sortOrder') @() 'their order'
Test-Fact MaterialSelector GetValidMaterials @('MaterialSelectionPanel::GetSplitMaterialCategoryTags','GameTags::MaterialBuildingElements') @() 'all that fit'
Test-Fact WorldInventory GetAmount @('ClusterUtil::GetAmountFromRelatedWorlds') @() 'on request with related worlds'
Test-Fact ClusterUtil GetAmountFromRelatedWorlds @('WorldContainer::get_ParentWorldId') @('activeWorld') 'which share a planetoid, whatever is shown'
Test-Fact ProductInfoScreen SetEffects @('BuildingDef::get_Effect','GameUtil::PartitionBuildingDescriptors','GameUtil::BuildPartitionedRequirements','GameUtil::BuildPartitionedEffects','ConstraintTags::AllTags','ProductInfoScreen::HiddenRoomConstrainTags') @() 'the description, requirements, effects and building types'
Test-Fact GameUtil PartitionBuildingDescriptors @('GameUtil::CollectAllDescriptors','ElementConverter::CollectDescriptors','IConverterByproduct::GetByproductDescriptors','IConverterByproduct::get_ByproductRate') @() 'lines of the building without those of its processes'
Test-Fact Building CollectRequirementDescriptors @('BuildingDef::RequiresPowerInput','IEnergyConsumer::get_WattsNeededWhenActive') @() 'the power it uses'
Test-Fact Building CollectEffectDescriptors @('BuildingDef::GeneratorWattageRating','GetComponent<Battery>','BuildingDef::ExhaustKilowattsWhenActive','BuildingDef::SelfHeatKilowattsWhenActive') @() 'the power it makes and its heat'
Test-Fact BuildingLoader CreateBuildingComplete @('BuildingDef::OverheatTemperature','stfld System.Single Overheatable::baseOverheatTemp') @() 'the prefab has the overheat temperature'
Test-Fact GameUtil CollectMaterialDescriptors @('Element::attributeModifiers','PrefabAttributeModifiers::descriptors','GameUtil::CollectSignificantMaterialPropertyDescriptors') @() 'effects of a material'
Test-Fact SelectModuleSideScreen SpawnButtons @('SelectModuleSideScreen::moduleButtonSortOrder','GetPrefabsWithComponent<RocketModuleCluster>') @() 'the rocket modules'
Test-Fact ResearchCompleted EvaluateCondition @('Db::TechItems','TechItem::IsComplete','Game::get_SandboxModeActive') @() 'follow research too'
$hidden=@($game.GetType('ProductInfoScreen').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.Operand)" -match 'ConstraintTags::(\w+)$'){$Matches[1]}} | Sort-Object)
$mine=@($own.GetType('BenchRun.BuildReader').Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.Operand)" -match 'ConstraintTags::(\w+)$'){$Matches[1]}} | Sort-Object)
Confirm-That ($hidden.Count -eq 10 -and "$hidden" -eq "$mine") "building types that the panel leaves out: $mine"
Confirm-That (@($game.GetType('PlanScreen').Fields | Where-Object {$_.Name -eq 'LAST_SUBCATEGORIES' -and $_.IsStatic -and "$($_.FieldType)" -eq 'System.String[]'}).Count -eq 1) 'PlanScreen.LAST_SUBCATEGORIES is a list of names'
$turned=@($game.Types | Where-Object {$_.Name -like '*Config'} | Where-Object {@($_.Methods | Where-Object {$_.HasBody} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.OpCode) $($_.Operand)" -like 'stfld*BuildingDef::InitialOrientation'}).Count} | ForEach-Object {$_.Name} | Sort-Object)
Confirm-That ("$turned" -eq 'HEPBridgeTileConfig LogicMemoryConfig LogicRibbonReaderConfig') "buildings that start turned: $turned"
Confirm-That (@($game.GetType('SpeedControlScreen').Fields | Where-Object {$_.Name -eq 'pauseCount' -and "$($_.FieldType)" -eq 'System.Int32'}).Count -eq 1) 'SpeedControlScreen.pauseCount is a number'
Confirm-That (@($game.GetType('WorldInventory').Fields | Where-Object {$_.Name -eq 'Inventory' -and "$($_.FieldType)" -like 'System.Collections.Generic.Dictionary*'}).Count -eq 1) 'WorldInventory.Inventory is a dictionary'
Confirm-That (@($bridgeModule.GetType('Bench.Bridge').Fields | Where-Object {$_.Name -eq 'phase' -and $_.IsStatic -and "$($_.FieldType)" -eq 'System.String'}).Count -eq 1) 'the bridge has the static text field phase'
Confirm-That (@($own.Types | Where-Object {"$($_.BaseType)" -eq 'KMod.UserMod2'}).Count -eq 1) 'the helper has exactly one mod entry point'
$used=@($own.GetMemberReferences() | ForEach-Object {"$_"})
$forbidden=@($used | Where-Object {$_ -match 'BuildingDef::(TryPlace|TryReplaceTile|Build|Instantiate)\(|::KInstantiate|::Instantiate|SimMessages::|::PlaceDig|ObjectLayerIndexer::set_Item|SpeedControlScreen::(SetSpeed|TogglePause)|SaveLoader::|LoadScreen::|::set_timeScale|::set_captureDeltaTime|MaterialNeeds::UpdateNeed|KPlayerPrefs::|DebugHandler::set_|::set_SandboxModeActive|::(ActiveWorldStarWipe|TimelapseModeOverrideActiveWorld|SetDiscovered|LookAtSurface|RevealSurface|RevealHiddenY)\(|Grid::Reveal|Notifier::(Add|Remove)|Notification::(Clear\(|set_)|NotificationManager::|Messenger::|Research::(Set(?!ActiveResearch\()|Cancel|Complete|GetOrAdd|Add)|ResearchScreen::(?!CancelResearch\()|Immigration::(End|set_)|ReportManager::(ReportValue|OnNightTime)|DailyReport::(GetEntry|AddData|\.ctor)|ReportEntry::(Add|\.ctor)|NoteStorage::|ReportScreen::' -and $_ -notmatch 'SaveLoader::(get_Instance|get_GameInfo|LoadHeader)\('})
Confirm-That ($used.Count -gt 0 -and !$forbidden) "no direct placement, spawning, digging, changing the speed, saving, loading, revealing, dismissing notifications or changing reports ($($used.Count) member references) $forbidden"
$writes=@($own.Types | Where-Object {$_.Namespace -in 'BenchRun','CotPilot','DigPilot','NativePlacement'} | ForEach-Object {$_.Methods;$_.NestedTypes | ForEach-Object {$_.Methods}} | Where-Object {$_.HasBody} | ForEach-Object {$_.Body.Instructions} |
    Where-Object {"$($_.OpCode)" -match '^stfld|^stsfld' -and "$($_.Operand.DeclaringType.Scope)" -ne "$($own.Name)"} | ForEach-Object {"$($_.Operand)"} |
    Where-Object {$_ -ne 'System.Int32 HarmonyLib.HarmonyMethod::priority'})
# configure and set_schedule write the fields that the game's own panels write directly, because there is no method for them. Nothing else in the helper writes a game field
$fields=[ordered]@{CritterSensorSideScreen='LogicCritterCountSensor::countCritters LogicCritterCountSensor::countEggs'
    TimerSideScreen='LogicTimerSensor::displayCyclesMode LogicTimerSensor::timeElapsedInCurrentState LogicTimerSensor::onDuration LogicTimerSensor::offDuration'
    TimeRangeSideScreen='LogicTimeOfDaySensor::startTime LogicTimeOfDaySensor::duration'
    CounterSideScreen='LogicCounter::maxCount LogicCounter::currentCount LogicCounter::advancedMode'
    AlarmSideScreen='LogicAlarm::notificationName LogicAlarm::notificationTooltip LogicAlarm::notificationType LogicAlarm::pauseOnNotify LogicAlarm::zoomOnNotify'
    RailGunSideScreen='RailGun::launchMass'
    IncubatorSideScreen='SingleEntityReceptacle::autoReplaceEntity'
    PixelPackSideScreen='PixelPack/ColorPair::activeColor PixelPack/ColorPair::standbyColor'
    ScheduleScreenEntry='Schedule::name Schedule::alarmActivated'}
$expected=@($fields.Values | ForEach-Object {$_ -split ' '} | Sort-Object)
Confirm-That (("$(@($writes | ForEach-Object {($_ -split ' ')[-1]} | Sort-Object -Unique))") -eq "$expected") "no other game field is written: $writes"
function Get-Nest($t){$t;foreach($n in $t.NestedTypes){Get-Nest $n}}
function Get-Code($types){foreach($t in $types){foreach($n in (Get-Nest $t)){foreach($x in $n.Methods){if($x.HasBody){foreach($i in $x.Body.Instructions){"$($i.OpCode) $($i.Operand)" -replace '^\S+ IL_[0-9a-f]+: ',''}}}}}}
$inside=@(Get-Code @($own.GetType('BenchRun.Controls')))
Confirm-That (@($own.Types | Where-Object {$_.Name -ne 'Controls' -and $_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '^stfld' -and $_ -match "$($expected -join '|')" -and ($t.Name -ne 'ScheduleOrder' -or $_ -notmatch ' Schedule::(name|alarmActivated)$')}}).Count -eq 0) 'and only by Controls.cs, those of a schedule by ScheduleReader.cs'
foreach($screen in $fields.Keys){
    $code=@(Get-Code @($game.GetType($screen)) | Where-Object {$_ -match '^stfld'})
    $missing=@($fields[$screen] -split ' ' | Where-Object {$f=$_;!($code | Where-Object {$_.EndsWith($f)})})
    Confirm-That (!$missing) "$screen writes the same fields $missing"
}
# Every panel of the game: with settings that Controls.cs has, with buttons that Actions.cs has, or without
$types=@($game.Types | ForEach-Object {Get-Nest $_});$parents=@{};foreach($t in $types){$parents["$($t.FullName)"]="$($t.BaseType)"}
$screens=@($types | Where-Object {$n="$($_.BaseType)";while($n -and $n -ne 'SideScreenContent'){$n=$parents[$n]};$n})
$covered='AccessControl ActiveRange Alarm ArtableSelection Assignable AssignPilotAndCrew Automatable CapacityControl CargoModule ClusterDestination ClusterLocationFilter CometDetector ComplexFabricator ConfigureConsumer Counter CritterSensor DoorToggle DualSlider FewOption Filter FlatTagFilter GeneticAnalysisStation GeoTuner HighEnergyParticleDirection Incubator IntSlider LimitValve LogicBitSelector LogicBroadcastChannel Lure MissileSelection ModuleFlightUtility Monument PixelPack Planter PlayerControlledToggle RailGun Receptacle RemoteWorkTerminal RocketRestriction SingleCheckbox SingleItemSelection SingleItemSelectionBase SingleSlider SpecialCargoBayCluster SuitLocker SummonCrew TemperatureSwitch ThresholdSwitch TimeRange Timer TreeFilterable TurboMode Valve' -split ' '
# Progress, lists and links to look at
$shown='BaseGameImpactorImperative CheckboxListGroup ClusterGridWorld CommandModule ConditionList HabitatModule HarvestModule MinionTodo NoConfig ProgressBar RelatedEntities Research RocketInteriorSection RoleStation Telescope Printerceptor' -split ' '
# Buttons that do something once. ButtonMenu has those of ISidescreenButtonControl
$once='ButtonMenu Dispenser GeneShuffler LaunchButton LaunchPad RocketModule SealedDoor SelfDestructButton WarpPortal' -split ' '
# Windows and films (ArtifactAnalysis LoreBearer TemporalTear), the choice of printables, screens of duplicants, the development tools, and TagFilter and NToggle, which nothing uses
$others='ArtifactAnalysis AutoPlumber Bionic LoreBearer MultiSlider NToggle Ownables TagFilter Telepad TemporalTear' -split ' '
$names=@($screens | ForEach-Object {$_.Name -replace 'Side[Ss]creen|Screen$',''} | Sort-Object)
$odd=@(Compare-Object $names @($covered+$shown+$once+$others | Sort-Object) | ForEach-Object {"$($_.SideIndicator)$($_.InputObject)"})
Confirm-That (!$odd) "every side screen is in Controls.cs, in Actions.cs or known to have neither ($($covered.Count), $($once.Count) and $($shown.Count+$others.Count)) $odd"
$menus=@($types | Where-Object {@($_.Methods | Where-Object {$_.HasBody} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.Operand)" -match 'UserMenu::AddButton'}).Count})
$switches='AutoDisinfectable BottleEmptier BuildingEnabledButton ComplexFabricator ConnectionManager DirectionControl FishFeeder LightColorMenu ManualDeliveryKG Repairable RocketUsageRestriction/StatesInstance SpiceGrinder/StatesInstance SuitMarker Switch Tinkerable TravelTubeEntrance' -split ' '
$buttons='Butcherable Capturable CargoBay CargoBayCluster Carvable Compostable Desalinator DropAllWorkable Dumpable FactionAlignment HiveHarvestMonitor/Instance Toilet Uprootable' -split ' '
# Orders with a tool of their own, copying, which copy_from does, duplicants, and SubstanceChunk, whose button never shows
$errands='CancellableMove Clearable Constructable CopyBuildingSettings Deconstructable Demolishable Diggable HarvestDesignatable Moppable Movable MoveToLocationMonitor/Instance Navigator SubstanceChunk SuitEquipper' -split ' '
$odd=@(Compare-Object @($menus | ForEach-Object {$_.FullName} | Sort-Object) @($switches+$buttons+$errands | Sort-Object) | ForEach-Object {"$($_.SideIndicator)$($_.InputObject)"})
Confirm-That (!$odd) "every menu button is in Controls.cs, in Actions.cs or known to be an order ($($switches.Count), $($buttons.Count) and $($errands.Count)) $odd"
$source=(@('Controls','Actions','Errands','CancelOrders','HarvestOrder','MopArea') | ForEach-Object {[IO.File]::ReadAllText("$PSScriptRoot\$_.cs")}) -join ''
$asked=@([regex]::Matches($source,'Menu<(\w+)>\((true)?\);') | ForEach-Object {$_.Groups[1].Value})
$odd=@(Compare-Object @($asked+'HiveHarvestMonitor/Instance' | Sort-Object) @($buttons | Sort-Object) | ForEach-Object {"$($_.SideIndicator)$($_.InputObject)"})
Confirm-That (!$odd) "Actions.cs asks these parts for their buttons $odd"
$odd=@($asked | Where-Object {$t=$_;$x=@($game.GetType($t).Methods | Where-Object {$_.Name -eq 'OnRefreshUserMenu'});$x.Count -ne 1 -or $x[0].Parameters.Count -ne 1 -or $x[0].IsStatic})
Confirm-That (!$odd) "each has one method for that, with one parameter $odd"
# Which objects have the shared controls. Names and units of the settings depend on them
function Test-Users($interface,$expected){
    $have=@($types | Where-Object {$t=$_;!$t.IsInterface -and @($t.Interfaces | Where-Object {"$($_.InterfaceType)" -eq $interface}).Count} | ForEach-Object {$_.FullName} | Where-Object {$_ -notmatch '^Dev'} | Sort-Object)
    Confirm-That ("$have" -eq "$(@($expected -split ' ' | Sort-Object))") "$interface is used by $have"
}
Test-Users IThresholdSwitch 'ConduitDiseaseSensor ConduitTemperatureSensor LogicCritterCountSensor LogicDiseaseSensor LogicHEPSensor LogicLightSensor LogicMassSensor LogicPressureSensor LogicRadiationSensor LogicTemperatureSensor LogicWattageSensor PressureSwitch TemperatureControlledSwitch'
Test-Users ISingleSliderControl 'HighEnergyParticleSpawner LogicGateBuffer LogicGateFilter ManualGenerator OilWellCap SpaceHeater Clinic EnergyGenerator HEPBattery/Instance'
Test-Users IActivationRangeTarget 'BatterySmart MassageTable StorageLockerSmart SmartReservoir'
Test-Users IUserControlledCapacity 'BaggableCritterCapacityTracker Bottler HijackedHeadquarters/Instance ObjectDispenser RationBox Refrigerator StorageLocker StorageTile/Instance HEPFuelTank CargoBayCluster FuelTank OxidizerTank'
Test-Users IPlayerControlledToggle 'CircuitSwitch LogicSwitch'
Test-Users ICheckboxControl 'FixedCapturePoint/AutoWrangleCapture ClusterTelescope/Instance'
Test-Users 'FewOptionSideScreen/IFewOptionSideScreen' 'IceMachine WaterCooler FoodRehydrator.DehydratedManager'
Test-Users IConfigurableConsumer 'SpiceGrinderWorkable'
Test-Users IMissileSelectionInterface 'MissileLauncher/Instance'
Test-Users ISidescreenButtonControl 'Activatable BuildingInternalConstructor/Instance ClusterMapMeteorShower/Instance CryoTank ExcavateButton FossilBits GeothermalController/StatesInstance GravitasLocker/Instance MinnowImperativePOIStates/Instance MorbRoverMaker/Instance POITechItemUnlocks/Instance SetLocker SidescreenViewObjectButton Studyable TemporalTearOpener/Instance'
Test-Users IDispenser 'PajamaDispenser'
Test-Users IEmptyableCargo 'JettisonableCargoModule/StatesInstance OrbitalDeployCargoModule/StatesInstance'
# The conditions that Actions.cs repeats, and what the buttons do
Test-Fact UserMenu AddButton @('UserMenu::buttons','ButtonInfo::onClick') @() 'where a part puts its menu buttons'
Test-Fact ButtonMenuSideScreen SetTarget @('GetAllSMI','GetComponents') @() 'takes the side buttons of all parts'
Test-Fact ButtonMenuSideScreen Refresh @('SidescreenButtonInteractable','OnSidescreenButtonPressed','get_SidescreenButtonText','get_SidescreenButtonTooltip') @() 'and shows them like this'
Test-Fact LaunchButtonSideScreen Refresh @('GameTags::RocketNotOnGround','LaunchPad::IsLogicInputConnected','CheckPreppedForLaunch','CheckReadyForAutomatedLaunchCommand','HasLaunchWarnings','IsLaunchRequested') @() 'when a rocket can launch'
Test-Fact LaunchButtonSideScreen TriggerLaunch @('HasLaunchWarnings','CraftModuleInterface::CancelLaunch','CraftModuleInterface::TriggerLaunch') @() 'warnings need a second click'
Test-Fact LaunchPadSideScreen RefreshWaitingToLandList @('ClusterGrid::GetEntitiesInRange','Clustercraft::get_Status','ldc.i4.2','Clustercraft::IsFlightInProgress','Clustercraft::get_Destination','Clustercraft::CanLandAtPad') @() 'which rockets can land'
Test-Fact RocketModuleSideScreen UpdateButtonStates @('ReorderableBuilding::CanSwapUp','ReorderableBuilding::CanSwapDown') @() 'when a module can move'
Test-Fact SelfDestructButtonSideScreen IsValidForTarget @('GameTags::RocketInSpace') @() 'a rocket in space can be given up'
Test-Fact SelfDestructButtonSideScreen TriggerDestruct @('ldc.i4 -1061799784') @() 'by this event'
Test-Fact WarpPortalSideScreen Refresh @('WarpPortal::get_ReadyToWarp','WarpPortal::get_IsWorking') @() 'the buttons of a teleporter'
Test-Fact GeneShufflerSideScreen OnButtonClick @('GeneShuffler::get_WorkComplete','Workable::SetWorkTime','GeneShuffler::IsConsumed','GeneShuffler::RequestRecharge') @() 'the button of a neural vacillator'
Test-Fact DispenserSideScreen Refresh @('IDispenser::HasOpenChore') @() 'order or cancel'
Test-Fact SealedDoorSideScreen Refresh @('Door::get_isSealed') @() 'a sealed door'
Test-Fact ReceptacleSideScreen UpdateState @('Uprootable::get_IsMarkedForUproot') @() 'removing a plant can be cancelled'
Test-Fact 'TemporalTearOpener/Instance' '<OnSidescreenButtonPressed>b__19_0' @('TemporalTearOpener/Instance::FireTemporalTearOpener') @() 'what the confirmation does'
Test-Fact 'GeothermalController/StatesInstance' 'ISidescreenButtonControl.OnSidescreenButtonPressed' @('GeothermalFirstEmissionSequence::Start') @() 'the last step is a film'
Test-Fact JettisonableCargoModule/StatesInstance EmptyCargo @('ChooseLanderLocation') @() 'needs a place on the map'
Test-Fact OrbitalDeployCargoModule/StatesInstance EmptyCargo @('DeployCargoPods') @() 'needs nothing else'
Test-Fact LoreBearer OnSidescreenButtonPressed @('LoreBearer::OnClickRead') @() 'opens a window'
Test-Fact Artable SetUserChosenTargetState @('Artable::SetDefault','stfld System.String Artable::userChosenTargetStage') @() 'the present work is gone at once'
# copy_from is one use of the player's tool
Test-Fact CopySettingsTool OnDragTool @('CopyBuildingSettings::ResolveLayer','CopyBuildingSettings::ResolveTarget') @() 'finds the target'
Test-Fact CopySettingsTool OnDragComplete @('CopyBuildingSettings::ApplyCopy') @() 'and copies'
Test-Fact CopyBuildingSettings ApplyCopy @('CopyBuildingSettings::copyGroupTag','KPrefabID::PrefabID','ldc.i4 -905833192') @() 'between objects of one kind or group'
# What NotifierWatch.cs relies on
Test-Fact LogicAlarm OnLogicValueChanged @('LogicAlarm::wasOn','LogicAlarm::PushNotification','LogicAlarm::pauseOnNotify','SpeedControlScreen::Pause','LogicAlarm::zoomOnNotify','GameUtil::FocusCameraOnWorld') @() 'the moment a notifier triggers, and its options'
Test-Fact GameUtil FocusCameraOnWorld @('CameraController::ActiveWorldStarWipe') @() 'the camera move can change the active world'
Confirm-That (@($game.GetType('GameUtil').Methods | Where-Object {$_.Name -eq 'FocusCameraOnWorld'}).Count -eq 1 -and @($game.GetType('LogicAlarm').Methods | Where-Object {$_.Name -eq 'OnLogicValueChanged'}).Count -eq 1) 'both exist once'
# What Controls.cs calls to change something is what these panels and menus call
# These belong to the panels too: the crew list, the looks, the recipe page, and the parts between a click and the setter
$more='AssignmentGroupControllerSideScreen','CosmeticsPanel','UserNameable','SelectedRecipeQueueScreen','SliderSet','FlatTagFilterable','TreeFilterable'
$native=New-Object 'System.Collections.Generic.HashSet[string]'
Get-Code @($screens+$menus+@($more | ForEach-Object {$game.GetType($_)})) | ForEach-Object {$null=$native.Add(($_ -replace '^\S+ ',''))}
$setters=@($inside | Where-Object {$_ -match '^callv?i?r?t? ' -and $_ -notmatch '(System\.|UnityEngine\.|BenchRun\.|Newtonsoft\.)\S*::' -and $_ -match '::(set_|Set|Apply|Request|Queue|Change|Assign|Unassign|Create|Cancel|Toggle|Update|Select|Config|Clear|On|Trigger|Order|Drop|Reset|Start|Swap|Rotate|Land|Empty|Force)'} | ForEach-Object {$_ -replace '^\S+ ',''} | Sort-Object -Unique)
$foreign=@($setters | Where-Object {!$native.Contains($_)})
Confirm-That ($setters.Count -gt 40 -and !$foreign) "the panels use the same $($setters.Count) setters $foreign"
# What find tells apart
Test-Fact GeyserGenericConfig CreateGeyser @('AddOrGet<Geyser>','OccupyArea::objectLayers') @() 'geysers, vents and volcanoes have a part of their own, on the building layer'
# What get_research and set_research rely on: the numbers and names of the research screen, and what a click on a technology calls
Test-Fact ResearchEntry SetTech @('ldfld System.String Resource::Name','Tech::unlockedItems','Game::IsCorrectDlcActiveForCurrentSave','Tech::costsByResearchTypeID') @() 'the name, the unlocks and the types that the screen shows'
Test-Fact ResearchEntry UpdateProgressBars @('Tech::IsComplete','TechInstance::progressInventory','ResearchPointInventory::PointsByTypeID','Tech::costsByResearchTypeID') @() 'the points of a technology, by type'
Test-Fact ResearchEntry OnResearchClicked @('ResearchScreen::CancelResearch','ldc.i4.1','Research::SetActiveResearch(Tech,System.Boolean)') @() 'a click selects a technology and replaces the queue'
Test-Fact ResearchScreen CancelResearch @('Research::GetResearchQueue','ResearchEntry::QueueStateChanged') @('stfld','Research::Set','Research::Cancel') 'only takes the marks of the queue away'
Test-Fact ResearchScreen OnSpawn @('ResearchScreen::OnActiveResearchChanged','stfld System.Collections.Generic.Dictionary`2<Tech,ResearchEntry> ResearchScreen::entryMap') @() 'marks the new queue by itself, and has no entries before it was opened'
Test-Fact ManagementMenu OnPrefabInit @('stfld ResearchScreen ManagementMenu::researchScreen','stsfld ManagementMenu ManagementMenu::Instance') @() 'has the screen'
Test-Fact Research SetActiveResearch @('Research::AddTechToQueue','::Clear()','::Sort(','stfld TechInstance Research::activeResearch') @() 'the game queues and sorts'
Test-Fact Research AddTechToQueue @('TechInstance::IsComplete','Tech::requiredTech','::Contains(') @() 'with every unfinished prerequisite, each once'
Test-Fact Research GetResearchQueue @('newobj System.Void System.Collections.Generic.List`1<TechInstance>::.ctor','Research::queuedTech') @() 'gives a copy'
Test-Fact Research Get @('Research::techs') @('::Add(') 'looks for a record without making one'
Test-Fact Tech IsComplete @('Research::Get(') @('GetOrAdd') 'neither does this'
Test-Fact Research GetMissingResearchBuildingName @('Research::activeResearch','Components::ResearchCenters','GetProperName') @() 'the building that the active one lacks'
Test-Fact BuildingDef PostProcess @('Def::get_Name','TechItems::AddTechItem') @() 'a building has the same name in the research tree and in the menu'
Test-Fact ResearchTypes .ctor @('ldstr basic','TYPES/ALPHA::NAME','ldstr advanced','TYPES/BETA::NAME','ldstr space','TYPES/GAMMA::NAME','ldstr nuclear','TYPES/DELTA::NAME','ldstr orbital','TYPES/ORBITAL::NAME') @() 'the types of research'
foreach($t in @(('ALPHA','Novice Research'),('BETA','Advanced Research'),('GAMMA','Interstellar Research'),('DELTA','Applied Sciences Research'),('ORBITAL','Data Analysis Research'))){Test-Fact "STRINGS.RESEARCH/TYPES/$($t[0])" .cctor @("ldstr $($t[1])") @() 'its name'}
$kinds=@($game.GetType('ResearchTypes').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.Operand)" -match 'ResearchType::\.ctor'})
Confirm-That ($kinds.Count -eq 5) 'there are no other types, and none is called Materials Study'
$techs=@($game.GetType('STRINGS.RESEARCH/TECHS').NestedTypes | ForEach-Object {$last='';foreach($i in ($_.Methods | Where-Object {$_.Name -eq '.cctor'}).Body.Instructions){if("$($i.OpCode)" -eq 'ldstr'){$last=$i.Operand};if("$($i.OpCode)" -eq 'stsfld' -and $i.Operand.Name -eq 'NAME'){($last -replace '<[^>]*>|\s','').ToUpperInvariant()}}})
Confirm-That ($techs.Count -gt 100 -and @($techs | Sort-Object -Unique).Count -eq $techs.Count) "the $($techs.Count) names of technologies differ also without spaces"
$select=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'Research::SetActiveResearch'} | ForEach-Object {$t.Name}})
Confirm-That ("$select" -eq 'ResearchOrder') "only set_research selects a technology $select"
# What get_skills and learn_skill rely on: the tree, the words and the reasons of the Skills screen, and what a click on a skill calls
Test-Fact SkillsScreen BuildMinions @('Components::LiveMinionIdentities') @() 'the living'
Test-Fact MinionIdentity OnDied @('Components::LiveMinionIdentities','::Remove(') @() 'the dead are not there'
Test-Fact SkillsScreen SelectedMinionModel @('MinionIdentity::get_personalityResourceId','Db::Personalities','Personality::model') @() 'who is bionic'
Test-Fact GameTags/Minions/Models .cctor @('ldstr Minion','ldstr BionicMinion') @() 'the two models'
Test-Fact SkillsScreen RefreshSkillWidgets @('SkillGroup>::resources','SkillsScreen::GetSkillsBySkillGroup','Skill::deprecated','Game::IsCorrectDlcActiveForCurrentSave','Skill::tier','Skill::requiredDuplicantModel') @() 'which skills are shown'
Test-Fact SkillWidget SkillPerksString @('Skill::perks','Game::IsCorrectDlcActiveForCurrentSave','GameUtil::NamesOfBuildingsRequiringSkillPerk','SkillPerk::get_alwaysShowPerkName','Resource::Name') @() 'the benefits'
Test-Fact SkillWidget DuplicantSkillString @('MinionResume::HasMasteredSkill','MinionResume::HasBeenGrantedSkill','MinionResume::GetSkillMasteryConditions','MinionResume::CanMasterSkill','SkillGroup::choreGroupID','Traits::IsChoreGroupDisabled(HashedString,Klei.AI.Trait&)','MASTERY::PREVENTED_BY_TRAIT','MASTERY::REQUIRES_PREVIOUS_SKILLS','MASTERY::REQUIRES_MORE_SKILL_POINTS') @() 'the reasons'
Test-Fact SkillWidget OnPointerClick @('MinionResume::GetSkillMasteryConditions','MinionResume::CanMasterSkill','MinionResume::HasMasteredSkill','MinionResume::MasterSkill') @() 'a click learns a skill'
$orders=@($game.GetType('MinionResume/SkillMasteryConditions').Fields | Where-Object {$_.HasConstant} | ForEach-Object {"$($_.Name)=$($_.Constant)"})
Confirm-That ("$orders" -eq 'SkillAptitude=0 StressWarning=1 UnableToLearn=2 NeedsSkillPoints=3 MissingPreviousSkill=4') "the conditions of a skill $orders"
$words=@(Get-Code @($game.GetType('SkillWidget')) | Where-Object {$_ -match 'MASTERY::(PREVENTED|REQUIRES)'} | ForEach-Object {$_ -replace '.*::',''})
Confirm-That ("$words" -eq 'PREVENTED_BY_TRAIT REQUIRES_PREVIOUS_SKILLS REQUIRES_MORE_SKILL_POINTS') "the screen gives the reasons in this order $words"
$blocks=@(($game.GetType('MinionResume/<>c').Methods | Where-Object {$_.Name -like '<CanMasterSkill>*'}).Body.Instructions | Where-Object {"$($_.OpCode)" -match '^ldc\.i4\.[2-4]$'} | ForEach-Object {"$($_.OpCode)"})
Confirm-That ("$blocks" -eq 'ldc.i4.2 ldc.i4.3 ldc.i4.4') "a trait, missing points and missing prerequisites stop it, and morale does not $blocks"
Test-Fact MinionResume MasterSkill @('MinionResume::MasteryBySkillID','MinionResume::ApplySkillPerksForSkill','MinionResume::UpdateExpectations','MinionResume::UpdateMorale') @('Skill::priorSkills','MinionResume::CanMasterSkill') 'learns one skill, and checks nothing by itself'
Test-Fact MinionResume GrantSkill @('MinionResume::GrantedSkillIDs','MinionResume::MasteryBySkillID') @() 'a granted skill counts as mastered too'
Test-Fact MinionResume UpdateExpectations @('MinionResume::HasBeenGrantedSkill','Skill::tier','Attributes::QualityOfLifeExpectation') @() 'a granted skill needs no morale'
Test-Fact Database.Skill GetMoraleExpectation @() @('call') 'the morale that a skill needs is fixed'
$teach=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'MinionResume::(MasterSkill|UnmasterSkill|GrantSkill|UngrantSkill|Force|Set|AddE|Restore|Create)'} | ForEach-Object {$t.Name+' '+($_ -replace '.*::|\(.*','')}})
Confirm-That ("$teach" -eq 'SkillOrder MasterSkill') "only learn_skill teaches, by the call of a click $teach"
# What get_printables and choose_printable rely on: the screen of the Printing Pod makes the cards once, keeps them, and a click there takes or rejects them
Test-Fact TelepadSideScreen '<OnSpawn>b__14_0' @('ImmigrantScreen::InitializeImmigrantScreen') @() 'the button of the pod opens the screen'
Test-Fact ImmigrantScreen InitializeImmigrantScreen @('ImmigrantScreen::instance','ImmigrantScreen::Initialize(Telepad)','ldc.i4.1','KScreen::Show') @() 'opens it for one pod'
Test-Fact ImmigrantScreen Initialize @('CharacterSelectionController::InitializeContainers','stfld Telepad ImmigrantScreen::telepad') @('Immigration::') 'and remembers that pod'
Test-Fact ImmigrantScreen OnSpawn @('ldc.i4.0','KScreen::Show') @() 'it starts closed'
$start=@($game.GetType('CharacterSelectionController').Methods | Where-Object {$_.Name -eq 'InitializeContainers'} | ForEach-Object {$_.Body.Instructions} | Where-Object {$_.Operand} | ForEach-Object {"$($_.Operand)" -replace '^.* ',''} | Select-Object -First 5) -join ' '
Confirm-That ($start -match '^CharacterSelectionController::DisableProceedButton\(\) CharacterSelectionController::containers .*::get_Count\(\)$') "opening it again with cards ends before the roll $start"
Test-Fact CharacterSelectionController InitializeContainers @('CustomGameSettingConfigs::CarePackages','Random::Range','Transform::SetSiblingIndex','CharacterSelectionController::containers') @('GenerateCharacter') 'how many cards of which kind, and packages in between'
foreach($card in 'CharacterContainer','CarePackageContainer'){
    $later=@($game.GetType($card).NestedTypes | Where-Object {$_.Name -like '<DelayedGeneration>*'} | ForEach-Object {$_.Methods} | Where-Object {$_.Name -eq 'MoveNext'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"}) -join ';'
    Confirm-That ($later -match 'SequenceUtil::get_WaitForEndOfFrame' -and $later -match "$($card)::GenerateCharacter") "$card makes its card at the end of the frame"
    Test-Fact $card OnSpawn @("$($card)::DelayedGeneration",'MonoBehaviour::StartCoroutine') @() 'once'
    Test-Fact $card SelectDeliverable @('CharacterSelectionController::AddDeliverable') @() 'what a click on a card does'
    Test-Fact $card DeselectDeliverable @('CharacterSelectionController::RemoveDeliverable') @() 'and a second click'
}
Test-Fact CharacterSelectionController AddDeliverable @('Debug::LogError','CharacterSelectionController::EnableProceedButton','CharacterSelectionController::selectableCount') @() 'only so many at once, then the button works'
Test-Fact CharacterContainer SetInfoText @('MinionStartingStats::Name','MinionStartingStats::Traits','MinionStartingStats::skillAptitudes','MinionStartingStats::stressTrait','MinionStartingStats::joyTrait','Klei.AI.Trait::GetName','Models::Bionic') @() 'what a duplicant shows'
$shown=@($game.GetType('CharacterContainer').NestedTypes | Where-Object {$_.Name -like '<SetAttributes>*'} | ForEach-Object {$_.Methods} | Where-Object {$_.Name -eq 'MoveNext'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"}) -join ';'
Confirm-That ($shown -match 'CharacterContainer::animController' -and $shown -match 'AttributeTable' -and $shown -match 'RemoveAll' -and $shown -match 'GetTotalValue' -and $shown -match 'current') 'its attributes come from the figure on the card, a frame later'
Test-Fact 'CharacterContainer/<>c' '<SetAttributes>b__84_1' @('Attribute::ShowInUI') @() 'and only these'
Test-Fact CarePackageContainer GetSpawnableName @('KSelectableExtensions::GetProperName','EquippableFacade::GetNameOverride','CarePackageInstanceData::facadeID') @() 'the name of a package'
Test-Fact CarePackageContainer GetSpawnableQuantityOnly @('ElementLoader::GetElement','GameUtil::GetFormattedMass','EdiblesManager::GetFoodInfo','FoodInfo::CaloriesPerUnit','GameUtil::GetFormattedCaloriesForItem','CarePackageInfo::quantity') @() 'its amount: mass, calories or number'
Test-Fact ImmigrantScreen OnProceed @('ImmigrantScreen::telepad','CharacterSelectionController::selectedDeliverables','Telepad::OnAcceptDelivery','KScreen::Show','::Clear()') @() 'takes the selected card at that pod and drops all cards'
Test-Fact ImmigrantScreen OnRejectionConfirmed @('ImmigrantScreen::ClearRejectedShuffleState','KScreen::Show') @() 'rejects after a second question'
Test-Fact ImmigrantScreen ClearRejectedShuffleState @('Telepad::RejectAll','::Clear()') @() 'and drops all cards'
Test-Fact Telepad OnAcceptDelivery @('Immigration::EndImmigration','ITelepadDeliverable::Deliver','Grid::PosToCell') @() 'delivers there and starts the wait'
Test-Fact Telepad RejectAll @('Immigration::EndImmigration') @() 'starts the wait too'
Test-Fact ImmigrantScreen Deactivate @('ldc.i4.0','KScreen::Show') @('::Clear()') 'closing keeps the cards'
Test-Fact KModalScreen OnShow @('SpeedControlScreen::Pause','SpeedControlScreen::Unpause') @() 'the screen pauses once more, and takes that back'
Test-Fact MinionStartingStats Deliver @('Assets::GetPrefab','GameObject::SetActive') @() 'makes the duplicant at once'
Test-Fact MinionIdentity OnSpawn @('Components::LiveMinionIdentities','::Add(') @() 'counts it when it starts'
foreach($f in 'CharacterSelectionController::containers System.Collections.Generic.List`1<ITelepadDeliverableContainer>','CharacterSelectionController::selectedDeliverables System.Collections.Generic.List`1<ITelepadDeliverable>','CharacterSelectionController::proceedButton KButton','CharacterContainer::animController KBatchedAnimController','ImmigrantScreen::rejectButton KButton','ImmigrantScreen::confirmRejectionBtn KButton'){
    $t,$n,$k=$f -split '::| '
    Confirm-That (@($game.GetType($t).Fields | Where-Object {$_.Name -eq $n -and !$_.IsPublic -and !$_.IsStatic -and "$($_.FieldType)" -eq $k}).Count -eq 1) "$t.$n is a private $k"
}
$pod=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '(ITelepadDeliverableContainer|KButton|KToggle|ImmigrantScreen|CharacterSelectionController|CharacterContainer|CarePackageContainer|Telepad|Immigration|MinionStartingStats|ITelepadDeliverable|CarePackageInfo|CarePackageInstanceData)::' -and $_ -match '^(callv?i?r?t?|newobj|stfld|ldftn) ' -and $_ -notmatch '::(get_|IsSelected|GetGameObject|GetTimeRemaining)' -and $_ -notmatch 'Predicate|Func`|Action`'} | ForEach-Object {$t.Name+' '+($_ -replace '^.*[ .](\w+::\w+)\(.*$','$1')}} | Sort-Object -Unique) -join ', '
Confirm-That ($pod -eq 'PrintableOrder ImmigrantScreen::InitializeImmigrantScreen, PrintableOrder ITelepadDeliverableContainer::DeselectDeliverable, PrintableOrder ITelepadDeliverableContainer::SelectDeliverable, PrintableOrder KButton::SignalClick, PrintableReader ImmigrantScreen::InitializeImmigrantScreen') "get_printables only opens and closes the screen, only choose_printable clicks there, and no card is made or changed here: $pod"
$shows=@($own.Types | Where-Object {$_.Namespace -in 'BenchRun','CotPilot','DigPilot','NativePlacement'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '::(SetActiveWorld|SetTargetPos\w*|SnapTo|SetFollowTarget|set_targetPos|SetPosition)\('} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($shows -eq 'BlueprintOrder ClusterManager::SetActiveWorld') "only build shows another world, and nothing moves the camera: $shows"
# What the dig of map-v1 relies on: a drag of the dig tool checks the fog for each cell and has the dig action mark it, and the marker itself shows a lack of skill
Test-Fact DragTool OnLeftClickUp @('DragTool::ClampPositionToWorld','Grid::IsValidCell','Grid::IsVisible','DragTool::OnDragTool') @('Grid::Solid','Grid::Element') 'a box only asks whether a cell is revealed'
Test-Fact Grid IsVisible @('Grid::Visible','PropertyTextures::get_IsFogOfWarEnabled') @() 'as the map does, while there is a fog'
Test-Fact DigTool OnDragTool @('FILTERLAYERS::UPROOTPLANTS','DigAction::Uproot','InterfaceTool::get_ActiveConfig','DigAction::Dig') @('Grid::') 'then marks plants if that filter is on, and the cell'
Test-Fact Klei.Input.MarkCellDigAction Dig @('DigTool::PlaceDig','PriorityScreen::GetLastSelectedPriority','Prioritizable::SetMasterPriority') @() 'one order, which then has the priority of the screen, also if it was there before'
Test-Fact Klei.Input.DigAction Uproot @('Grid::ObjectLayers','ldc.i4.1','ldc.i4.5','DigAction::EntityDig') @('Grid::Visible','Grid::IsVisible','Priorit') 'what stands on the layers of buildings and plants there, and the caller looks at the fog'
Test-Fact Klei.Input.MarkCellDigAction EntityDig @('IDigActionEntity::MarkForDig') @('Priorit') 'is marked'
Test-Fact Uprootable MarkForDig @('Uprootable::MarkForUproot') @('Priorit') 'which is an uproot for a plant'
Test-Fact Uprootable MarkForUproot @('Uprootable::canBeUprooted','ldfld Chore Uprootable::chore','stfld Chore Uprootable::chore','stfld System.Boolean Uprootable::isMarkedForUproot') @('Prioritizable') 'if that can be done, once, and with the priority that the plant has'
Test-Fact DigTool PlaceDig @('Diggable::SetDigTypeFlags') @('Diggable::OnCancel','DeleteObject') 'a tile that has an order keeps that one'
Test-Fact Diggable SetDigTypeFlags @('stfld System.Int32 Diggable::digTypeFlags') @('DeleteObject','Diggable::OnCancel') 'whatever is to be dug there'
Test-Fact DigTool PlaceDig @('FILTERLAYERS::TILES','FILTERLAYERS::NATURALBACKWALL','Grid::Solid','Grid::Foundation','BackwallManager::HasBackwall','GetComponent<Constructable>','ldc.i4.7','ldc.i4.s 45','DigPlacer') @('hardness','ClusterManager','Grid::Visible','Grid::IsVisible') 'natural solid tiles without a blueprint, in any world, and the caller looks at the fog'
Test-Fact DigTool GetDefaultFilters @('FILTERLAYERS::TILES','FILTERLAYERS::NATURALBACKWALL','FILTERLAYERS::UPROOTPLANTS') @('FILTERLAYERS::ALL') 'its filters'
Test-Fact FilteredDragTool OnPrefabInit @('FilteredDragTool::ResetFilter') @() 'which are there before anybody takes the tool'
Test-Fact Diggable OnSpawn @('Element::hardness','ldc.i4 255','Diggable::AllowImpenetrableCells','Diggable::OnCancel','Diggable::OnSolidChanged') @() 'a marker on an impenetrable tile takes itself back, any other finds its skill when it starts'
$impenetrable=@($game.GetType('Diggable').Methods | Where-Object {$_.Name -eq 'AllowImpenetrableCells'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode)"}) -join ' '
Confirm-That ($impenetrable -eq 'ldc.i4.0 ret') "nobody digs an impenetrable tile: $impenetrable"
Test-Fact Diggable OnSolidChanged @('stfld System.String Workable::requiredSkillPerk','Workable::UpdateStatusItem') @() 'and shows its status at once'
Test-Fact Workable UpdateStatusItem @('MinionResume::AnyMinionHasPerk','ClusterUtil::GetMyWorldId','BuildingStatusItems::ColonyLacksRequiredSkillPerk','BuildingStatusItems::ClusterColonyLacksRequiredSkillPerk','Workable::readyForSkillWorkStatusItem') @() 'which tells a missing skill from one that somebody in its world has'
Test-Fact Workable .ctor @('stfld System.Boolean Workable::shouldShowSkillPerkStatusItem') @('Workable::requireMinionToWork') 'always, also without duplicants'
$numbers=@('ObjectLayer::DigPlacer 7','ObjectLayer::MopPlacer 8','ObjectLayer::MovePlacer 44','ObjectLayer::NumLayers 45','PriorityScreen/PriorityClass::basic 0','PriorityScreen/PriorityClass::topPriority 3' | Where-Object {$t,$n,$v=$_ -split '::| ';"$(@($game.GetType($t).Fields | Where-Object {$_.Name -eq $n})[0].Constant)" -ne $v})
Confirm-That (!$numbers) "numbers of layers and priorities $numbers"
$marks=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'DigAction::|IDigActionEntity::|Prioritizable::(Set|Add|Remove)|PriorityScreen::(Set|Reset)|Diggable::(On|Set|Restart|Instantly|DoDig)|DigTool::(?!IsActive|get_|Instance)|BuildTool::(?!Instance|get_)|PlanScreen::(?!get_|TechReq|GetTooltip|GetBuildingPriority|activeCat)|MaterialSelector::(TrySelect|On|Auto)|Tool::(On(Left|Mouse|Drag)|CancelDragging)'} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($marks -eq 'BlueprintOrder BuildTool::SetToolOrientation, BlueprintOrder DragTool::CancelDragging, BlueprintOrder InterfaceTool::OnLeftClickDown, BlueprintOrder InterfaceTool::OnLeftClickUp, BlueprintOrder InterfaceTool::OnMouseMove, BlueprintOrder MaterialSelector::TrySelectMaterial, BlueprintOrder PlanScreen::CopyBuildingOrder, BlueprintOrder PlanScreen::OpenCategoryByName, BlueprintOrder PriorityScreen::SetScreenPriority, DeconstructOrder Prioritizable::SetMasterPriority, DigArea Klei.Input.DigAction::Dig, DigArea Klei.Input.DigAction::Uproot, DigArea Prioritizable::SetMasterPriority, HarvestOrder Prioritizable::SetMasterPriority, MopArea Prioritizable::SetMasterPriority, MoveOrder Prioritizable::SetMasterPriority, PriorityOrder Prioritizable::SetMasterPriority, SweepOrder Prioritizable::SetMasterPriority') "only dig marks tiles and plants, with the player's action, dig sets the priority of the digs in its area, deconstruct that of its own orders, mop that of the mops in its area, move_to that of its destination, and only set_priority, harvest and sweep that of what they are given. Only build uses the construction menu and its tools: $marks"
# What the build of map-v1 relies on: the construction menu chooses the default materials, hands over the tool, and the tool checks the place and gives the order
Test-Fact MaterialSelectionPanel AutoSelectAvailableMaterial @('MaterialSelector::AutoSelectAvailableMaterial') @() 'chooses for every ingredient'
Test-Fact ProductInfoScreen SetMaterials @('MaterialSelectionPanel::ConfigureScreen') @() 'when the menu shows a building'
Test-Fact MaterialSelector AutoSelectAvailableMaterialInternal @('MaterialSelectorSerializer::GetPreviousElement','ClusterManager::get_activeWorldId','MaterialSelector::selectorIndex','Recipe::Result','WorldInventory::GetAmount','MaterialSelector::get_ElementSorterComparison','MaterialSelector::OnSelectMaterial') @() 'the last choice for this building in this world while there is enough of it, else by the stock of the world'
Test-Fact MaterialSelector OnSelectMaterial @('MaterialSelectorSerializer::SetSelectedElement','MaterialSelector::selectMaterialActions') @() 'remembers each choice, and hands over the tool again'
Test-Fact MaterialSelector TrySelectMaterial @('MaterialSelector::IsEnoughMass','MaterialSelector::OnSelectMaterial') @() 'like a click on a material'
Confirm-That (@($game.GetType('MaterialSelectionPanel').Fields | Where-Object {$_.Name -eq 'materialSelectors' -and "$($_.FieldType)" -match 'List`1<MaterialSelector>' -and !$_.IsStatic}).Count -eq 1) 'MaterialSelectionPanel.materialSelectors has one list for each ingredient'
Test-Fact PlanScreen OnSelectBuilding @('PlanScreen::get_SelectedBuildingGameObject','PlanScreen::CloseRecipe') @() 'pressing the same button again lets go of the building'
Test-Fact PlanScreen IsDefBuildable @('PlanScreen::GetBuildableState','ldc.i4.3') @() 'whether it can be built'
Test-Fact PlanScreen GetTooltipForBuildable @('PlanScreen::GetBuildableState','PlanScreen::GetTooltipForRequirementsState') @() 'and why not, as the button says'
Test-Fact ProductInfoScreen ActivateAppropriateTool @('ProductInfoScreen::onElementsFullySelected','BuildTool::Deactivate','PrebuildTool::Activate','MaterialSelector::AllowInsufficientMaterialBuild') @() 'else there is no construction tool'
Test-Fact PlanScreen GetBuildingPriority @('MaterialSelectionPanel::get_PriorityScreen','PriorityScreen::GetLastSelectedPriority') @() 'the priority that stands in the menu'
Test-Fact BuildTool OnActivateTool @('stfld System.Int32 BuildTool::lastDragCell','BuildingDef::InitialOrientation','stfld Orientation BuildTool::buildingOrientation','stfld UnityEngine.GameObject InterfaceTool::visualizer') @() 'starts with the native direction'
Test-Fact BuildTool SetToolOrientation @('stfld Orientation BuildTool::buildingOrientation','Rotatable::SetOrientation') @() 'turns the blueprint'
Test-Fact BuildTool TryBuild @('BuildTool::buildingOrientation','BuildTool::selectedElements','BuildingDef::GetReplacementCandidate','BuildingDef::CanReplace','BuildingDef::TryReplaceTile','BuildTool::PostProcessBuild') @() 'a blueprint, or one that replaces what is there'
Test-Fact BuildTool PostProcessBuild @('PlanScreen::GetBuildingPriority','Prioritizable::SetMasterPriority') @() 'with the priority of the menu'
Test-Fact BuildingDef TryPlace @('BuildingDef::IsValidPlaceLocation') @('Grid::IsVisible','Grid::Visible') 'checks the place, but not the fog'
Test-Fact BuildToolHoverTextCard UpdateHoverElements @('BuildingDef::IsValidPlaceLocation') @() 'the card at the cursor says why not'
Test-Fact BuildToolHoverTextCard UpdateHoverElements @('ClusterManager::get_activeWorldId') @() 'in the world that the game shows'
$first=@($game.GetType('BuildToolHoverTextCard').Methods | Where-Object {$_.Name -eq 'UpdateHoverElements'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"} | Where-Object {$_ -match 'IsValidPlaceLocation|Grid::(IsVisible|Visible)'})[0]
Confirm-That ($first -match 'IsValidPlaceLocation') 'and says so whether anything there is revealed or not'
# ... and in another world, which build shows for that time
Test-Fact ClusterManager SetActiveWorld @('stfld System.Int32 ClusterManager::activeWorldIdx','ldc.i4 1983128072','KMonoBehaviour::Trigger') @('SpeedControlScreen','CameraController') 'shows a world and says so to everything'
Test-Fact UserNavigation OnSpawn @('ldc.i4 1983128072','UserNavigation::<OnSpawn>b__4_0') @() 'the camera hears it'
Test-Fact UserNavigation '<OnSpawn>b__4_0' @('UserNavigation::worldCameraPositions','CameraController::get_targetOrthographicSize','CameraController::SetTargetPosForWorldChange') @('SpeedControlScreen') 'and keeps its place and zoom for each world'
Test-Fact PlanScreen '<OnSpawn>b__87_1' @('PlanScreen::CloseRecipe') @() 'the menu lets go of its building'
Test-Fact MaterialSelector AutoSelectAvailableMaterialInternal @('ClusterManager::get_activeWorldId') @() 'and then uses the stock and the choices of that world'
Test-Fact WorldInventory Update @('Pickupable::get_cachedCell','Grid::WorldIdx','WorldInventory::accessibleUpdateIndex','ldc.i4.1') @('SpeedControlScreen','GameClock') 'which the game counts in every world, one material in each frame'
Test-Fact Constructable OnSpawn @('Constructable::rotatable','Constructable::MarkArea','Constructable::PlaceDiggables') @() 'the order stands on its tiles when it starts'
Test-Fact Constructable PlaceDiggables @('BuildingDef::IsValidBuildLocation','BuildingStatusItems::InvalidBuildingLocation','KSelectable::ToggleStatusItem') @() 'and then shows a missing support'
# ... and for a drag
Test-Fact PlanScreen OnRecipeElementsFullySelected @('BuildingDef::isKAnimTile','BuildingDef::isUtility','GetComponent<Wire>','WireBuildTool::Instance','UtilityBuildTool::Instance','BaseUtilityBuildTool::Activate','BuildTool::Activate') @() 'a line has a tool of its own'
Test-Fact DragTool OnLeftClickDown @('DragTool::AddDragPoint') @() 'the first tile'
Test-Fact DragTool OnMouseMove @('DragTool::AddDragPoints') @() 'and all to where the mouse is now'
Test-Fact DragTool AddDragPoint @('Grid::IsVisible','DragTool::OnDragTool') @() 'only tiles that are revealed'
Test-Fact BuildTool OnDragTool @('BuildTool::TryBuild') @('Grid::IsVisible') 'a drag does on each tile what a click does'
Test-Fact BuildTool PostProcessBuild @('BuildingDef::OnePerWorld','PlayerController::ActivateTool') @() 'and ends after the only one of its kind'
Test-Fact Constructable OnPrefabInit @('Constructable::rotatable','Constructable::MarkArea') @() 'what can be turned stands on its tiles only when it starts'
Test-Fact BaseUtilityBuildTool OnLeftClickDown @('Grid::IsVisible','BaseUtilityBuildTool::CheckValidPathPiece') @('BuildPath') 'a line is only drawn'
Test-Fact BaseUtilityBuildTool OnDragTool @('BaseUtilityBuildTool::CheckValidPathPiece','List`1<BaseUtilityBuildTool/PathNode>::RemoveAt','List`1<BaseUtilityBuildTool/PathNode>::Exists') @('BuildPath') 'going back takes the last tile away, and each tile is in it once'
Test-Fact BaseUtilityBuildTool OnLeftClickUp @('BaseUtilityBuildTool::BuildPath') @() 'and placed when the button is released'
Test-Fact BaseUtilityBuildTool BuildPath @('BaseUtilityBuildTool::ApplyPathToConduitSystem','BuildingDef::TileLayer','BuildingDef::TryPlace','IUtilityItem::UpdateConnections','BuildingDef::ReplacementLayer','PlanScreen::GetBuildingPriority','IUtilityItem::set_Connections') @() 'new lines, connections of those that are there, and replacements'
Test-Fact WireBuildTool ApplyPathToConduitSystem @('PathNode::valid','UtilityConnectionsExtensions::DirectionFromToCell','IUtilityNetworkMgr::AddConnection') @() 'connects neighbors in the path, not neighbors on the map'
Test-Fact UtilityBuildTool ApplyPathToConduitSystem @('PathNode::valid','UtilityConnectionsExtensions::DirectionFromToCell','IUtilityNetworkMgr::CanAddConnection','IUtilityNetworkMgr::AddConnection') @() 'the same for pipes, rails and tubes'
Test-Fact KAnimGraphTileVisualizer get_Connections @('KAnimGraphTileVisualizer::_connections') @() 'what a line is connected to'
Test-Fact Constructable get_SelectedElementsTags @('Constructable::selectedElementsTags') @() 'its materials'
# The words of the health panel, which inspect uses
foreach($pair in 'PERFECT None','ALRIGHT None','SCUFFED Minor','INJURED Moderate','CRITICAL Severe'){
    $n,$word=$pair -split ' '
    $il=@($game.GetType("STRINGS.MISC/STATUSITEMS/HEALTHSTATUS/$n").Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
    Confirm-That ($il -contains "ldstr $word") "injuries of the state $n are $word"
}
# What get_chore_priorities and set_chore_priority rely on: the rows, columns and levels of the Priorities screen, and what a click there calls
Test-Fact TableScreen RefreshRows @('Components::LiveMinionIdentities','Components::MinionStorages','MinionStorage::GetStoredMinionInfo','MinionStorage/Info::serializedMinion','Get<StoredMinionIdentity>','TableScreen::AddRow','TableScreen::AddDefaultRow') @('Grid::IsVisible') 'the rows: the living, then the stored'
Test-Fact JobsTableScreen OnActivate @('EntityModifierSet::ChoreGroups','ResourceSet`1<ChoreGroup>::resources','ChoreGroup::userPrioritizable','PrioritizationGroupTableColumn::.ctor') @() 'the columns'
$code=@($game.GetType('JobsTableScreen').Methods | Where-Object {$_.Name -eq 'OnActivate'} | ForEach-Object {$_.Body.Instructions})
$after=@(for($i=0;$i -lt $code.Count;$i++){if("$($code[$i].OpCode)" -eq 'call' -and "$($code[$i].Operand)" -match 'Enumerable::ThenBy<ChoreGroup'){"$($code[$i+1].OpCode)"}}) -join ' '
Confirm-That ($after -eq 'pop' -and @($code | Where-Object {"$($_.OpCode)" -eq 'call' -and "$($_.Operand)" -match 'Enumerable::'}).Count -eq 2) "the screen sorts them and does not use that: $after"
Test-Fact JobsTableScreen InitializeHeader @('Resource::Name') @() 'a column shows the name'
$code=@($game.GetType('Database.ChoreGroups').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions})
$groups=@(for($i=2;$i -lt $code.Count;$i++){if("$($code[$i].Operand)" -match 'ChoreGroups::Add\('){$j=$i;while("$($code[$j].OpCode)" -ne 'ldstr' -or "$($code[$j].Operand)" -like 'icon_*'){$j--};"$($code[$j].Operand)$(if("$($code[$i-1].OpCode)" -eq 'ldc.i4.0'){'-'})"}}) -join ' '
Confirm-That ($groups -eq 'Combat LifeSupport Toggle MedicalAid Rocketry Basekeeping Cook Art Research MachineOperating Farming Ranching Build Dig Hauling Storage Recreation-') "the categories in order, and the one that is not shown: $groups"
$scale=@($game.GetType('JobsTableScreen').Methods | Where-Object {$_.Name -eq 'get_priorityInfo'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.OpCode)" -match '^ldc\.i4\.(\d)$'){$matches[1]}elseif("$($_.OpCode) $($_.Operand)" -match '^ldsfld .*JOBSSCREEN/PRIORITY::(\w+)'){$matches[1]}}) -join ' '
Confirm-That ($scale -eq '0 DISABLED 1 VERYLOW 2 LOW 3 STANDARD 4 HIGH 5 VERYHIGH 5 VERYHIGH') "the levels and their words: $scale"
Test-Fact JobsTableScreen UpdateWidget @('IPersonalPriorityManager::IsChoreGroupDisabled','IPersonalPriorityManager::GetPersonalPriority','Mathf::Clamp') @() 'no level for a category that is ruled out'
Test-Fact JobsTableScreen ChangePersonalPriority @('IPersonalPriorityManager::IsChoreGroupDisabled','IPersonalPriorityManager::GetPersonalPriority','IPersonalPriorityManager::SetPersonalPriority') @('advancedPersonalPriorities') 'a click changes nothing there either'
Test-Fact JobsTableScreen GetPriorityManager @('Immigration::Instance','GetComponent<ChoreConsumer>','isinst StoredMinionIdentity') @() 'who keeps the levels'
Test-Fact ChoreConsumer IsChoreGroupDisabled @('Klei.AI.Traits::IsChoreGroupDisabled') @('userDisabledChoreGroups') 'only a trait rules a category out, and level 0 does not'
Test-Fact ChoreConsumer SetPersonalPriority @('Mathf::Clamp','ChoreConsumer::choreGroupPriorities','ChoreConsumer::UpdateChoreTypePriorities','ChoreConsumer::SetPermittedByUser') @('Prioritizable','advancedPersonalPriorities','IsChoreGroupDisabled') 'level 0 also forbids it, and the caller has to ask about traits'
$nothing=@($game.GetType('StoredMinionIdentity').Methods | Where-Object {$_.Name -eq 'SetPersonalPriority'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode)"} | Where-Object {$_ -ne 'nop'}) -join ' '
Confirm-That ($nothing -eq 'ret') "nothing changes for somebody who is stored: $nothing"
$levels=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '::(SetPersonalPriority|SetPermittedBy\w+|SetChoreGroupPriorities|ResetPersonalPriorities|ApplyDefaultPersonalPriorities)\(|::advancedPersonalPriorities'} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($levels -eq 'ChoreOrder IPersonalPriorityManager::SetPersonalPriority') "only set_chore_priority changes a level, and nothing touches the defaults or the proximity: $levels"
# What get_schedules and set_schedule rely on: the rows and buttons of the Schedule screen, and what each of them does
Test-Fact ScheduleScreen OnSpawn @('ScheduleManager::GetSchedules','ScheduleScreen::AddScheduleEntry','ScheduleManager::add_onSchedulesChanged') @('OrderBy','Sort') 'the schedules in the order of the game, and the screen is built again when they change'
Test-Fact ScheduleScreen OnSchedulesChanged @('ScheduleScreenEntry::Deregister','ScheduleScreen::AddScheduleEntry') @() 'all of it is built again'
Test-Fact ScheduleScreen OnAddScheduleClick @('ScheduleManager::AddDefaultSchedule') @() 'Add New Schedule'
$il=@($game.GetType('ScheduleScreen').Methods | Where-Object {$_.Name -eq 'OnAddScheduleClick'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode)"} | Where-Object {$_ -like 'ldc*'}) -join ' '
Confirm-That ($il -eq 'ldc.i4.0 ldc.i4.0') "without alarms, and with the name for a new one: $il"
Test-Fact ScheduleManager AddDefaultSchedule @('Database.ScheduleGroups::allGroups','SCHEDULESCREEN::SCHEDULE_NAME_NEW','ScheduleManager::AddSchedule') @() 'the default blocks'
Test-Fact ScheduleManager AddSchedule @('List`1<Schedule>::Add(','ScheduleManager::onSchedulesChanged') @('Insert') 'a new one comes last'
Test-Fact ScheduleScreenEntry RebuildMinionWidgets @('Schedule::GetAssigned','ScheduleMinionWidget::Setup') @('ClusterUtil','Grid::IsVisible') 'everybody in a schedule is shown, wherever they are'
Test-Fact ScheduleScreenEntry OnNameChanged @('stfld System.String Schedule::name') @('ScheduleManager') 'a new name, also one that another has'
Test-Fact EditableTitleBar OnEndEdit @('Localization::FilterDirtyWords','String::IsNullOrEmpty') @() 'what the title takes'
Test-Fact ScheduleScreenEntry OnAlarmClicked @('stfld System.Boolean Schedule::alarmActivated') @() 'the alarms'
Test-Fact Schedule Tick @('Schedule::alarmActivated','ScheduleGroup::get_alarm','ScheduleManager::PlayScheduleAlarm','stfld System.Int32 Schedule::progressTimetableIdx') @() 'an alarm between two activities, and the next row for the next cycle'
Test-Fact ScheduleScreenEntry PaintBlock @('ScheduleBlock::get_GroupId','Schedule::SetBlockGroup') @() 'one block'
Test-Fact Schedule SetBlockGroup @('Resource::Name','Resource::Id','ScheduleBlock::.ctor','Schedule::Changed') @() 'a painted block'
Test-Fact ScheduleScreenEntry OnScheduleChanged @('timetableRows','Schedule::GetBlock(') @('AddTimetableRow') 'the screen keeps its rows until it is built again'
Test-Fact ScheduleScreenEntry DuplicateTimetableRow @('ScheduleBlock::.ctor','Schedule::InsertTimetable') @() 'one more row'
Test-Fact Schedule AddTimetable @('List`1<ScheduleBlock>::AddRange') @('ScheduleScreen','Changed') 'rows at the end'
Test-Fact Schedule RemoveTimetable @('List`1<ScheduleBlock>::RemoveRange','stfld System.Int32 Schedule::progressTimetableIdx','ScheduleScreen::OnChangeCurrentTimetable') @('Schedule::Changed') 'a row goes, which needs the screen'
Test-Fact ScheduleManager OnAddDupe @('SCHEDULE_NAME_DEFAULT_BIONIC','Schedule::AddTimetable') @() 'the schedule for bionic duplicants has several rows'
Test-Fact ScheduleScreenEntry RemoveTimetableRow @('Schedule::RemoveTimetable') @() 'and the last one stays'
Test-Fact ScheduleMinionWidget ChangeAssignment @('ScheduleManager::GetSchedule(','Schedule::Unassign','Schedule::Assign') @() 'from one schedule to another'
Test-Fact ScheduleMinionWidget Setup @('MinionIdentity','StoredMinionIdentity','ScheduleMinionWidget::OnDropEntryClick') @() 'also for somebody inside something'
Test-Fact MinionStorage CopyMinion @('Schedule::Unassign','Schedule::Assign') @() 'who goes in or comes out keeps the schedule'
Test-Fact ScheduleManager DeleteSchedule @('List`1<Schedule>::get_Count','List`1<Schedule>::Remove(','List`1<Schedule>::get_Item','Schedule::Assign','ScheduleManager::onSchedulesChanged') @('Destroy') 'the last one stays, and the first that is left gets everybody'
$code=@($game.GetType('ScheduleManager').Methods | Where-Object {$_.Name -eq 'DeleteSchedule'} | ForEach-Object {$_.Body.Instructions})
$first=@(for($i=1;$i -lt $code.Count;$i++){if("$($code[$i].Operand)" -match 'List`1<Schedule>::get_Item'){"$($code[$i-1].OpCode)"}}) -join ' '
Confirm-That ($first -eq 'ldc.i4.0') "the first: $first"
Test-Fact ScheduleManager GetCurrentHour @('GameClock::GetCurrentCycleAsPercentage','Math::Min') @('Schedule::') 'the block of now is the same for all'
Test-Fact Schedule GetCurrentBlockIdx @('GameClock::GetCurrentCycleAsPercentage','Schedule::progressTimetableIdx') @() 'and each has its own row'
$paint=@($game.GetType('ScheduleScreenEntry').Methods | Where-Object {$_.Name -eq 'Setup'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.Operand)" -match 'ScheduleGroup Database\.ScheduleGroups::(\w+)'){$matches[1]}}) -join ' '
Confirm-That ($paint -eq 'Hygene Worktime Recreation Sleep') "what can be painted: $paint"
$groups=@($game.GetType('Database.ScheduleGroups').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.OpCode) $($_.Operand)" -match '^stfld ScheduleGroup \S+::(\w+)'){$matches[1]}}) -join ' '
Confirm-That ($groups -eq $paint) "there are no others: $groups"
foreach($pair in 'HYGENE Bathtime','WORKTIME Work','RECREATION Downtime','SLEEP Bedtime'){
    $n,$word=$pair -split ' '
    $il=@($game.GetType("STRINGS.UI/SCHEDULEGROUPS/$n").Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
    Confirm-That ($il -contains "ldstr $word") "the activity $n is $word"
}
$other=@($game.GetType('ScheduleScreenEntry').Methods | Where-Object {$_.HasBody -and $_.Name -notin 'OnResetClicked','OnDeleteClicked'} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.Operand)" -match '::(OnResetClicked|OnDeleteClicked|SetBlocksToGroupDefaults|optionsButton|alarmField$)' -and "$($_.OpCode)" -ne 'ldfld'})
Confirm-That (!$other) "nothing on the screen resets a schedule $other"
$field=@($game.GetType('ScheduleManager').Fields | Where-Object {$_.Name -eq 'onSchedulesChanged' -and $_.IsPrivate -and "$($_.FieldType)" -match '^System.Action`1<System.Collections.Generic.List`1<Schedule>>$'})
Confirm-That ($field.Count -eq 1) 'who hears of a change of the schedules'
$plans=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '^stfld \S+ Schedule(Block|Manager)?::|::(set_ProgressTimetableIdx|set_GroupId|SetBlockGroup|SetBlocksToGroupDefaults|InsertTimetable|AddTimetable|RemoveTimetable|ShiftTimetable|RotateBlocks|AddDefaultSchedule|AddSchedule|DuplicateSchedule|DeleteSchedule)\(|Schedule::(Assign|Unassign)\('} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($plans -eq 'ScheduleOrder Schedule::AddTimetable, ScheduleOrder Schedule::alarmActivated, ScheduleOrder Schedule::Assign, ScheduleOrder Schedule::name, ScheduleOrder Schedule::set_ProgressTimetableIdx, ScheduleOrder Schedule::SetBlockGroup, ScheduleOrder Schedule::Unassign, ScheduleOrder ScheduleManager::AddDefaultSchedule, ScheduleOrder ScheduleManager::DeleteSchedule') "only set_schedule changes a schedule: $plans"
# Reading must stay reading
$acts=@(Get-Code @('Identity','MapReader','InspectReader','OrderReader','FindReader','WorldReader','ResearchReader','SkillReader','ChoreReader','ScheduleReader','PrintableReader','BuildReader' | ForEach-Object {$own.GetType("BenchRun.$_")}) | Where-Object {$_ -match '^callv?i?r?t? ' -and $_ -notmatch '(System\.|UnityEngine\.|BenchRun\.|Newtonsoft\.)\S*::' -and $_ -match '::(set_|Set|Apply|Request|Queue|Change|Assign|Unassign|Create(?!Tooltip)|Cancel|Toggle|Update|Select|Config|Clear|On|Trigger|Add|Remove|Drop|Consume|Extract|Master|Grant|Ungrant|Unmaster|Force)'})
Confirm-That (!$acts) "the map, inspection, orders, find, the research, the skills and the build catalog call nothing that changes the game $acts"
Test-Fact Def GetUISprite @('UnityEngine.Color32 Substance::uiColour','Element::get_IsLiquid','Element::get_IsGas') @() 'the colour of the picture of a liquid or gas'
# Checkpoint.cs saves as SaveLoader does, without what that does for the player
Test-Fact SaveLoader Save @('KSerialization.Manager::Clear()','SaveLoader::Save(System.IO.BinaryWriter)','stfld System.Int32 SaveLoader::lastUncompressedSize','SaveGame::GetSaveHeader','Header::buildVersion','Header::headerSize','Header::headerVersion','Header::compression','Manager::SerializeDirectory','SaveLoader::CompressContents') @('Pause','GameClock::Tick') 'the order in which a save is written'
$write=@($game.GetType('SaveLoader').Methods | Where-Object {$_.Name -eq 'Save' -and $_.Parameters.Count -eq 3} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"})
$order=@('Manager::Clear()','SaveLoader::Save(System.IO.BinaryWriter)','SaveGame::GetSaveHeader','BinaryWriter::Write(System.UInt32)','BinaryWriter::Write(System.Int32)','BinaryWriter::Write(System.Byte[])','Manager::SerializeDirectory','SaveLoader::CompressContents' | ForEach-Object {$x=$_;0..($write.Count-1) | Where-Object {$write[$_].Contains($x)} | Select-Object -First 1})
Confirm-That ($order.Count -eq 8 -and "$order" -eq "$($order | Sort-Object)") "header, directory, contents: $order"
foreach($p in 'Save System.IO.BinaryWriter','CompressContents System.IO.BinaryWriter,System.Byte[],System.Int32','DecompressContents System.Byte[]'){
    $n,$k=$p -split ' '
    Confirm-That (@($game.GetType('SaveLoader').Methods | Where-Object {$_.Name -eq $n -and "$(($_.Parameters | ForEach-Object {$_.ParameterType}) -join ',')" -eq $k}).Count -eq 1) "SaveLoader.$n($k) is there once"
}
Test-Fact SaveLoader CompressContents @('Ionic.Zlib.ZlibStream') @() 'packs the contents'
Test-Fact SaveLoader DecompressContents @('ZlibStream::UncompressBuffer') @() 'and unpacks them, without a trace'
foreach($f in 'compressSaveData System.Boolean','lastUncompressedSize System.Int32'){$n,$k=$f -split ' ';Confirm-That (@($game.GetType('SaveLoader').Fields | Where-Object {$_.Name -eq $n -and !$_.IsPublic -and !$_.IsStatic -and "$($_.FieldType)" -eq $k}).Count -eq 1) "SaveLoader.$n is a private $k"}
Test-Fact SaveGame GetSaveHeader @('SaveGame/GameInfo::.ctor','ldc.i4 766861') @() 'the header of the installed build'
$saves=@(Get-Code @('Checkpoint' | ForEach-Object {$own.GetType("BenchRun.$_")}) | Where-Object {$_ -match '^callv?i?r?t? ' -and $_ -match '::(SetActiveSaveFilePath|SaveColonyPreview|SaveColonySummaryData|StartDelayedSave|Pause|Unpause|LoadScreen|Load)\('})
Confirm-That (!$saves) "a checkpoint changes nothing else $saves"
$from=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'SaveLoader|SaveGame|KSerialization'} | ForEach-Object {$t.Name}} | Sort-Object -Unique) -join ' '
Confirm-That ($from -eq 'Checkpoint') "nobody else has to do with saves: $from"
$who=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'Identity::set_Silent|Checkpoint::Save\('} | ForEach-Object {$t.Name}} | Sort-Object -Unique) -join ' '
Confirm-That ($who -eq 'Host WorldReader') "only the host saves, and only the snapshot is silent: $who"
# Private members that Controls.cs, Actions.cs and Errands.cs use by name
$count=0
$wrong=@(foreach($u in [regex]::Matches($source,'(Press|Peek|Owed)<([\w.]+)>\(\w[\w.]*,([^;]*?)\)')){
    $t=$game.GetType($u.Groups[2].Value.Replace('.','/'))
    if(!$t){if($u.Groups[2].Value -ne 'T'){$u.Value};continue}
    foreach($n in [regex]::Matches($u.Groups[3].Value,'"(\w+)"')){
        $count++;$where=if($u.Groups[1].Value -eq 'Press'){$t.Methods}else{$t.Fields}
        if(@($where | Where-Object {$_.Name -eq $n.Groups[1].Value}).Count -ne 1){"$($t.Name).$($n.Groups[1].Value)"}
    }
})
Confirm-That ($count -gt 25 -and !$wrong) "$count private members exist once $wrong"
# Who marks, asks and numbers. Identity.cs, Errands.cs and Mod.cs tell a reissued order from the old one by this, whatever happens between two readings
$watched='Chore::(nextId|set_id)|GlobalChoreProvider::RegisterClearable|FactionAlignment::targeted|SuitLocker::ConfigRequestSuit|StorageTile/Instance::SetTargetItem|GeoTuner/Instance::AssignFutureGeyser|Artable::SetUserChosenTargetState|HarvestDesignatable::SetHarvestWhenReady|Movable::MarkForMove|MoveToLocationMonitor/Def::invalidTagsForMoveTo|^stfld Chore Harvestable::chore|^663420073$|BabyMonitor/Instance::SpawnAdult|States::early|GeneShuffler::RequestRecharge|Door::OrderUnseal|CraftModuleInterface::TriggerLaunch'
$uses=@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody){foreach($i in $f.Body.Instructions){if($i.Operand -and ("$($i.Operand)" -match $watched -or "$($i.OpCode) $($i.Operand)" -match $watched)){[pscustomobject]@{By="$($t.FullName).$($f.Name)";What="$($i.OpCode) $($i.Operand)"}}}}}})
function Test-Users-Of($pattern,$expected,$why){
    $have=@($uses | Where-Object {$_.What -match $pattern} | ForEach-Object {$_.By} | Sort-Object -Unique)
    Confirm-That ("$have" -eq "$(@($expected -split ' ' | Sort-Object))") "$why`: $have"
}
Test-Users-Of '^(stsfld|ldsfld) System.Int32 Chore::nextId' 'Chore.GetNextChoreID' 'only this counts the errands'
Test-Users-Of 'Chore::set_id\(' 'StandardChoreBase..ctor' 'and an errand gets its number once'
Test-Users-Of 'GlobalChoreProvider::RegisterClearable' 'Clearable.MarkForClear' 'every new sweep mark goes through one call'
Test-Fact Clearable MarkForClear @('ldfld System.Boolean Clearable::isMarkedForClear','GlobalChoreProvider::RegisterClearable') @() 'which is made only for one that was not marked'
Test-Users-Of 'Movable::MarkForMove\(' 'Movable.MoveToLocation Movable.OnSplitFromChunk' 'who marks an item for another tile: the player, and whoever takes a part of a marked stack'
Test-Users-Of '^stfld System.Boolean FactionAlignment::targeted' 'FactionAlignment.SetPlayerTargeted' 'only this marks for an attack, or takes the mark away'
Test-Users-Of 'SuitLocker::ConfigRequestSuit' 'SuitLocker.UnequipFrom SuitLockerSideScreen.<SetTarget>b__11_0 SuitLockerSideScreen.<SetTarget>b__11_2' 'who asks for a suit'
Test-Users-Of 'StorageTile/Instance::SetTargetItem' 'SingleItemSelectionSideScreen.ItemRowClicked StorageTile/Instance.OnCopySettings StorageTile/Instance.PostParamsInitialized' 'who asks for a stored item'
Test-Users-Of 'GeoTuner/Instance::AssignFutureGeyser' 'GeoTuner/Instance.OnCopySettings GeoTuner/Instance.StartSM GeoTunerSideScreen/<>c__DisplayClass13_0.<SetRow>b__3' 'who asks for a geyser'
Test-Users-Of 'Artable::SetUserChosenTargetState' 'ArtableSelectionSideScreen.<OnSpawn>b__12_0' 'who asks for a work of art'
Confirm-That (@('GlobalChoreProvider.RegisterClearable','FactionAlignment.SetPlayerTargeted','SuitLocker.ConfigRequestSuit','Movable.MarkForMove' | Where-Object {$t,$n=$_ -split '\.';@($game.GetType($t).Methods | Where-Object {$_.Name -eq $n}).Count -ne 1}).Count -eq 0) 'the methods that Mod.cs watches for marks exist once'
# Which harvests the player orders. All other callers are plants and planters that follow the setting
Test-Users-Of 'HarvestDesignatable::SetHarvestWhenReady\(' 'Growing/States/<>c.<InitializeStates>b__5_17 Harvestable.OnCancel HarvestDesignatable.OnClickCancelHarvestWhenReady HarvestDesignatable.OnClickHarvestWhenReady HarvestDesignatable.SetInPlanterBox HarvestTool.OnDragTool PlantBranchGrower/Instance.UpdateAutoHarvestValue SeaTreeBranch/Instance.SetAutoHarvestInChainReaction SeaTreeBranch/Instance.SetupFromPreviousBranchInformation SeaTreeBranch/Instance.SetupRootInformation TransformingPlant.DoPlantTransform VineBranch/Instance.SetAutoHarvestInChainReaction VineBranch/Instance.SetupRootInformation' 'who sets the harvest of a plant'
Test-Fact HarvestDesignatable SetHarvestWhenReady @('HarvestDesignatable::harvestWhenReady','HarvestDesignatable::MarkForHarvest') @() 'marks a ripe plant at once'
Test-Fact Harvestable SetCanBeHarvested @('HarvestDesignatable::get_HarvestWhenReady','HarvestDesignatable::MarkForHarvest') @() 'and the game marks one that gets ripe'
Test-Fact Harvestable OnMarkedForHarvest @('ldfld Chore Harvestable::chore','stfld Chore Harvestable::chore') @() 'with one errand for both'
# How a baby critter hands over to the adult
Test-Users-Of 'ldc.i4 663420073$' 'BabyMonitor/Instance.SpawnAdult SpecialCargoBayClusterReceptacle.SubscribeToOccupant SpecialCargoBayClusterReceptacle.UnsubscribeFromOccupant' 'the event of growing up'
Test-Fact 'BabyMonitor/Instance' SpawnAdult @('BabyMonitor/Def::adultPrefab','Util::KInstantiate','ldc.i4 663420073','EventExtensions::Trigger','TracesExtesions::DeleteObject') @() 'names the adult to the baby and removes the baby'
Test-Users-Of 'BabyMonitor/Instance::SpawnAdult' 'GrowUpStates.SpawnAdult' 'only this makes an adult of a baby'
Test-Fact SpecialCargoBayClusterReceptacle SubscribeToOccupant @('ldc.i4 663420073','SpecialCargoBayClusterReceptacle::OnBabyInStorageGrows') @() 'the game itself relies on it for a critter in a rocket'
Confirm-That (@('HarvestTool.OnDragTool','HarvestDesignatable.OnClickHarvestWhenReady','HarvestDesignatable.SetHarvestWhenReady','BabyMonitor/Instance.SpawnAdult' | Where-Object {$t,$n=$_ -split '\.';@($game.GetType($t).Methods | Where-Object {$_.Name -eq $n}).Count -ne 1}).Count -eq 0) 'the methods that Mod.cs watches for harvests and growth exist once'
$first=Read-Module "$m\Assembly-CSharp-firstpass.dll"
$invoke=@($first.GetType('EventSystem/Entry').Methods | Where-Object {$_.Name -eq 'Invoke'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"}) -join ';'
Confirm-That ($invoke -match 'Entry::context;ldarg\.1 ;callvirt System\.Void System\.Action`2<System\.Object,System\.Object>::Invoke') 'a listener of an event gets its own context first and then the data'
$starts=@($first.GetType('KMonoBehaviour').Methods | Where-Object {$_.Name -eq 'Start'} | ForEach-Object {$_.Body.Instructions} | Where-Object {$_.Operand} | ForEach-Object {"$($_.Operand)" -replace '^\S+ ',''}) -join ' '
Confirm-That ($starts -match 'App::IsExiting' -and $starts -match 'KMonoBehaviour::Spawn\(\)' -and $starts -notmatch 'Time|Pause') "a new object starts with its first frame, whether the game is paused or not: $starts"
# Buttons whose errand Errands.cs reads as an order: the states that only the button leads to, and who asks
Test-Users-Of 'Desalinator/States::earlyEmpty' 'Desalinator.<OnRefreshUserMenu>b__16_0 Desalinator/States.InitializeStates' 'emptying a desalinator before it is full'
Test-Users-Of 'Toilet/States::earlyclean' 'Toilet.<OnRefreshUserMenu>b__28_0 Toilet/States.InitializeStates' 'cleaning a toilet before it is full'
Test-Users-Of 'GeneShuffler::RequestRecharge' 'GeneShuffler.Recharge GeneShufflerSideScreen.OnButtonClick' 'who asks for a recharge'
Test-Fact GeneShuffler Recharge @('ldc.i4.0','GeneShuffler::RequestRecharge') @('ldc.i4.1') 'the game only takes the request back'
Test-Users-Of 'Door::OrderUnseal' 'SealedDoorSideScreen.<OnSpawn>b__3_0' 'who asks to unseal a door'
Test-Fact Door OrderUnseal @('SealedStates::awaiting_unlock','StateMachine/Instance::GoTo') @() 'the state in which it waits'
Test-Users-Of 'CraftModuleInterface::TriggerLaunch' 'LaunchButtonSideScreen.TriggerLaunch LaunchPad.Sim1000ms' 'who asks for a launch: the button, or a signal'
Test-Fact LaunchPad Sim1000ms @('LaunchPad::IsLogicInputConnected') @() 'and a signal only with a wire'
Test-Fact Toggleable QueueToggle @('WorkChore`1<Toggleable>','Toggleable::targets','set_Item') @() 'every switch of a building has an errand of its own'
Test-Fact AttackTool MarkForAttack @('FactionAlignment::SetPlayerTargeted') @() 'the attack tool'
Test-Fact Capturable UpdateChore @('Capturable::markedForCapture','stfld Chore Capturable::chore','Chore::Cancel') @() 'one errand for every wrangle mark'
Test-Fact Disinfectable MarkForDisinfect @('Disinfectable::isMarkedForDisinfect','stfld Chore Disinfectable::chore') @() 'one errand for every disinfect mark'
Test-Fact EmptyConduitWorkable MarkForEmptying @('EmptyConduitWorkable::chore','EmptyConduitWorkable::CreateWorkChore') @() 'one errand for every pipe to empty'
Test-Fact EmptySolidConduitWorkable MarkForEmptying @('EmptySolidConduitWorkable::chore','EmptySolidConduitWorkable::CreateWorkChore') @() 'and for every rail'
# What the cancel of map-v1 relies on. The tool of the player sends one event to everything on a tile, and these listen to it. CancelOrders.cs calls the listener of the chosen order alone
Test-Fact CancelTool OnDragTool @('ldc.i4 2127324410','FilteredDragTool::IsActiveLayer','EventExtensions::Trigger','ldc.i4.s 45') @('Grid::IsVisible') 'one event for everything on a tile'
Test-Fact Cancellable OnCancel @('TracesExtesions::DeleteObject') @() 'a blueprint or a mop goes away'
Test-Fact CancellableDig OnCancel @('Boxed`1<System.Boolean>::value','CancellableDig::OnAnimationDone','EasingAnimations::PlayAnimation') @() 'a dig too, after an animation or at once if the event says so'
Test-Fact CancellableDig OnAnimationDone @('TracesExtesions::DeleteObject') @() 'in both ways'
Test-Fact WorldContainer CancelChores @('ldc.i4 2127324410','BoxedBools::True','EventExtensions::Trigger') @() 'the game sends it so itself'
Test-Fact Constructable OnCancel @('Constructable::ClearMaterialNeeds','Constructable::ClearPendingUproots') @() 'a blueprint gives its materials back and takes its own uproots with it'
Test-Fact Constructable ClearPendingUproots @('Constructable::pendingUproots','Uprootable::ForceCancelUproot') @() 'which are in this list'
Test-Fact Constructable OnCleanUp @('FetchList2::Cancel','Constructable::UnmarkArea','Building::get_PlacementCells','Diggable::GetDiggable','TracesExtesions::DeleteObject','Constructable::<OnCleanUp>g__TryAddUprootable|50_0','Uprootable::ForceCancelUproot') @('Constructable::pendingUproots') 'when it is gone, cancelled or done, so are its deliveries and every dig and uproot on its tiles, whoever ordered them'
Test-Fact Constructable PlaceDiggables @('GameScenePartitioner::digDestroyedLayer','Constructable::_OnSolidChangedOrDigDestroyed','Constructable::IsReplacementTile') @() 'it hears when a dig goes away alone'
Test-Fact 'Constructable/<>c__DisplayClass54_0' '<PlaceDiggables>b__0' @('Constructable::IsCellDigRequired','ldstr DigPlacer','HashSet`1<Uprootable>::Add') @() 'and orders it again'
Test-Fact Deconstructable OnCancel @('Deconstructable::CancelDeconstruction') @() 'the listener of a deconstruction'
Test-Fact Deconstructable CancelDeconstruction @('Chore::Cancel','stfld System.Boolean Deconstructable::isMarkedForDeconstruction','Reconstructable::CancelReconstructOrder') @('Deconstructable::OnCompleteWork','TracesExtesions::DeleteObject') 'also of one that is to be built again from something else'
Test-Fact Clearable OnCancel @('ObjectLayerListItem::get_nextItem','Clearable::CancelClearing') @() 'the listener of a sweep takes back the whole pile'
Test-Fact Clearable CancelClearing @('stfld System.Boolean Clearable::isMarkedForClear','GameTags::Garbage','GlobalChoreProvider::UnregisterClearable') @('ObjectLayerListItem') 'and this only one item'
Test-Fact Harvestable ForceCancelHarvest @('Harvestable::OnCancel') @() 'the listener of a harvest'
Test-Fact Harvestable OnCancel @('Chore::Cancel','HarvestDesignatable::SetHarvestWhenReady') @() 'which also turns the setting of the plant off'
Test-Fact Uprootable ForceCancelUproot @('Uprootable::OnCancel') @() 'the listener of an uproot'
Test-Fact Uprootable OnCancel @('Chore::Cancel','stfld System.Boolean Uprootable::isMarkedForUproot') @() 'takes it back'
Test-Fact Capturable MarkForCapture @('stfld System.Boolean Capturable::markedForCapture','Capturable::UpdateChore') @() 'marks for a wrangle, or takes the mark away'
Test-Fact Disinfectable CancelDisinfection @('Chore::Cancel','stfld System.Boolean Disinfectable::isMarkedForDisinfect') @() 'takes a disinfection back'
Test-Fact EmptyConduitWorkable CancelEmptying @('Chore::Cancel','stfld Chore EmptyConduitWorkable::chore') @() 'and the emptying of a pipe'
Test-Fact EmptySolidConduitWorkable CancelEmptying @('Chore::Cancel','stfld Chore EmptySolidConduitWorkable::chore') @() 'or a rail'
# The controls take back what waits if they are set to what holds now, or pressed again
Test-Fact Toggleable Toggle @('Toggleable::QueueToggle','Toggleable::CancelToggle') @() 'a switch that waits is taken back by the same button'
Test-Fact Toggleable CancelToggle @('Chore::Cancel') @() 'with its errand'
Test-Fact Door QueueStateChange @('Door::controlState','stfld Door/ControlState Door::requestedState','Chore::Cancel') @() 'the present state of a door'
Test-Fact Valve ChangeFlow @('ldstr desiredFlow == currentFlow','Chore::Cancel') @() 'the present flow of a valve'
Test-Fact SingleEntityReceptacle CancelActiveRequest @('ldstr User canceled','Chore::Cancel') @() 'a delivery'
Test-Fact 'GeoTuner/Instance' AssignFutureGeyser @('ldstr Future Geyser was set to current Geyser','GeoTuner/Instance::AbortSwitchGeyserChore') @() 'the present geyser of a tuner'
Test-Fact SuitLocker ConfigNoSuit @('SuitLocker/States::isWaitingForSuit') @() 'a suit'
# A button takes the errand back if its text begins with Cancel, and the game has such a text for each of these
foreach($label in 'UI/USERMENUACTIONS/EMPTYSTORAGE::NAME_OFF','UI/USERMENUACTIONS/DUMP::NAME_OFF','UI/USERMENUACTIONS/CANCELCARVE::NAME','UI/USERMENUACTIONS/OPENPOI::NAME_OFF','UI/USERMENUACTIONS/OPEN_TECHUNLOCKS::NAME_OFF','UI/USERMENUACTIONS/ACTIVATEBUILDING::ACTIVATE_CANCEL',
    'UI/UISIDESCREENS/STUDYABLE_SIDE_SCREEN::PENDING_BUTTON','UI/UISIDESCREENS/PRINTERCEPTORSIDESCREEN::ACTIVATE_TOILET_BUTTON_CANCEL','CODEX/STORY_TRAITS/LONELYMINION/KNOCK_KNOCK::CANCELTEXT','CODEX/STORY_TRAITS/FOSSILHUNT/UISIDESCREENS::FOSSIL_BITS_CANCEL_EXCAVATION_BUTTON',
    'CODEX/STORY_TRAITS/FOSSILHUNT/UISIDESCREENS::DIG_SITE_CANCEL_EXCAVATION_BUTTON','CODEX/STORY_TRAITS/MORB_ROVER_MAKER/UI_SIDESCREENS::CANCEL_REVEAL_BTN','COLONY_ACHIEVEMENTS/ACTIVATEGEOTHERMALPLANT/BUTTONS::CANCEL_REPAIR_CONTROLLER_TITLE'){
    $t,$n=$label -split '::'
    $il=@($game.GetType("STRINGS.$t").Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
    $at=[Array]::FindIndex([string[]]$il,[Predicate[string]]{param($x) $x -match "^stsfld LocString .*::$n$"})
    $text=if($at -gt 1){$il[$at-2]}else{''}
    Confirm-That ($text -match '^ldstr cancel') "$n takes it back: $text"
}
Test-Fact Butcherable OnRefreshUserMenu @('ldstr Meatify','ldstr Cancel Meatify') @() 'and this one has it in the code'
Test-Fact GravitasLocker/Instance OnSidescreenButtonPressed @('GravitasLocker/Instance') @() 'a Gravitas locker has one button for both'
Test-Fact DispenserSideScreen '<Refresh>b__7_0' @('IDispenser::OnCancelDispense') @() 'and a dispenser its own'
$takes=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '^callv?i?r?t? ' -and $_ -notmatch 'BenchRun\.' -and $_ -match '::(CancelDeconstruction|CancelClearing|ForceCancel\w+|OnCancel|MarkForCapture|SetPlayerTargeted|OnClickCancel|CancelChores|CancelReconstructOrder)\(|EventExtensions::Trigger|Chore::Cancel'} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($takes -eq 'CancelOrders CancellableMove::OnCancel, CancelOrders Capturable::MarkForCapture, CancelOrders Clearable::CancelClearing, CancelOrders Deconstructable::CancelDeconstruction, CancelOrders EventExtensions::Trigger, CancelOrders FactionAlignment::SetPlayerTargeted, CancelOrders Harvestable::ForceCancelHarvest, CancelOrders Uprootable::ForceCancelUproot, Controls Uprootable::ForceCancelUproot, MoveOrder Movable::OnClickCancel') "only cancel takes orders back, configure the removal of a planted plant and move_to the earlier destination of an item, and they only call what the game calls for that: $takes"
$sent=@(Get-Code @($own.GetType('BenchRun.CancelOrders')) | Where-Object {$_ -match '^ldc\.i4 '} | Sort-Object -Unique) -join ' '
Confirm-That ($sent -eq 'ldc.i4 2127324410') "and sends no other event: $sent"
# What the deconstruct of map-v1 relies on. The tool of the player sends one event to everything on a tile that its filter lets through, and only the part Deconstructable of a finished building
# queues a deconstruction then. The tool also gives its priority to everything there, and ruins hear the event as an order for their demolition. DeconstructOrder.cs does neither
Test-Fact DeconstructTool DeconstructCell @('FilteredDragTool::GetFilterLayerFromGameObject','FilteredDragTool::IsActiveLayer','ldc.i4 -790448070','EventExtensions::Trigger','PriorityScreen::GetLastSelectedPriority','Prioritizable::SetMasterPriority','ldc.i4.s 45') @('Grid::IsVisible','Deconstructable::','Constructable') 'one event for everything on a tile'
Test-Fact Deconstructable OnDeconstruct @('Deconstructable::allowDeconstruction','DebugHandler::InstantBuildMode','Deconstructable::QueueDeconstruction') @() 'a building that may be taken down queues it'
Test-Fact Deconstructable OnRefreshUserMenu @('Deconstructable::allowDeconstruction') @() 'and only then has the button'
Test-Fact Deconstructable QueueDeconstruction @('ldfld Chore Deconstructable::chore','BuildingDef::ReplacementLayer','stfld System.Boolean Deconstructable::isMarkedForDeconstruction','ChoreTypes::Deconstruct','stfld Chore Deconstructable::chore') @('allowDeconstruction','Navigator','::CanReach') 'once, unless a blueprint is to replace it, whether somebody can reach it or not'
Test-Fact Deconstructable IsMarkedForDeconstruction @('ldfld Chore Deconstructable::chore') @() 'which it says at once'
$hears=@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody){foreach($i in $f.Body.Instructions){if("$($i.Operand)" -eq '-790448070'){"$($t.FullName).$($f.Name)"}}}}}) | Sort-Object -Unique
Confirm-That ("$hears" -eq 'Deconstructable.OnSpawn DeconstructTool.DeconstructCell Demolishable.OnSpawn DevAutoPlumber.DoElectricalPlumbing DevAutoPlumber.PlaceSourceAndUtilityConduit RocketModuleSideScreen.ClickRemove') "no blueprint hears the event: $hears"
$parts=@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody){foreach($i in $f.Body.Instructions){if("$($i.Operand)" -match '::(AddOrGet|AddComponent)<Deconstructable>'){"$($t.FullName)"}}}}}) | Sort-Object -Unique
Confirm-That ("$parts" -eq 'BaseRoverConfig BuildingConfigManager EscapePodConfig FetchDroneConfig LonelyMinionMailbox PioneerLanderConfig PropClothesHanger PropDrySuitHanger ScoutLanderConfig') "or has the part, which only finished buildings and a few other things get: $parts"
Test-Fact BuildingConfigManager OnPrefabInit @('AddComponent<BuildingComplete>','AddComponent<Deconstructable>','AddComponent<Prioritizable>') @('AddComponent<Constructable>') 'the template of a finished building'
Test-Fact Telepad OnPrefabInit @('stfld System.Boolean Deconstructable::allowDeconstruction','ldc.i4.0') @() 'no pod can be taken down'
Confirm-That (@('HeadquartersConfig','ExobaseHeadquartersConfig' | Where-Object {!(Get-Code @($game.GetType($_)) | Where-Object {$_ -match 'AddOrGet<Telepad>'})}).Count -eq 0) 'neither the Printing Pod nor a Mini-Pod'
# Its filters. The tool has no list of its own, and that of all such tools has no tiles
Confirm-That (@($game.GetType('DeconstructTool').Methods | Where-Object {$_.Name -match 'Filter'}).Count -eq 0) 'the tool has the usual filters'
$menu=@($game.GetType('FilteredDragTool').Methods | Where-Object {$_.Name -eq 'GetDefaultFilters'} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.Operand)" -match 'FILTERLAYERS::(\w+)'} | ForEach-Object {"$($_.Operand)" -replace '.*::',''}) -join ' '
Confirm-That ($menu -eq 'ALL WIRES LIQUIDCONDUIT GASCONDUIT SOLIDCONDUIT BUILDINGS LOGIC BACKWALL') "its menu: $menu"
$words=@($game.GetType('ToolParameterMenu/FILTERLAYERS').Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | Where-Object {$_.Operand} | ForEach-Object {"$($_.Operand)" -replace '.*::',''}) -join ' '
Confirm-That ((' '+$words+' ').Contains(' BUILDINGS BUILDINGS ') -and !@('WIRES WIRES','LIQUIDPIPES LIQUIDCONDUIT','GASPIPES GASCONDUIT','SOLIDCONDUITS SOLIDCONDUIT','LOGIC LOGIC','BACKWALL BACKWALL' | Where-Object {!$words.Contains($_)})) 'with these words'
Test-Fact FilteredDragTool IsActiveLayer @('FILTERLAYERS::ALL','String::ToUpper','FilteredDragTool::IsFilterOn') @() 'which are compared with the layer in capitals'
Test-Fact FilteredDragTool GetFilterLayerFromObjectLayer @('ldstr Buildings','ldstr Wires','ldstr LiquidPipes','ldstr GasPipes','ldstr SolidConduits','ldstr Logic','ldstr BackWall','ldstr Tiles','ldstr Default') @() 'the layer of a building'
$own_layer=@(foreach($t in 'TileConfig','LadderConfig','GasPermeableMembraneConfig','InsulationTileConfig'){if(Get-Code @($game.GetType($t)) | Where-Object {$_ -match 'stfld ObjectLayer BuildingDef::ObjectLayer'}){$t}})
$usual=@($game.GetType('BuildingDef').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
Confirm-That (!$own_layer -and $usual[[Array]::IndexOf($usual,'stfld ObjectLayer BuildingDef::ObjectLayer')-1] -match '^ldc\.i4\.1') "tiles and ladders are on the layer of buildings $own_layer"
# What the set_priority of map-v1 relies on. The tool of the player goes over everything on a tile and gives its priority to what its filter lets through and what can have one.
# The panel of a selected object sets the same one. PriorityOrder.cs calls the same setter, once for each object
Test-Fact PrioritizeTool OnDragTool @('PriorityScreen::GetLastSelectedPriority','ldc.i4.s 45','ObjectLayerListItem::get_nextItem','GetComponent<MinionIdentity>','PrioritizeTool::TryPrioritizeGameObject') @('Grid::IsVisible') 'everything on a tile, also a whole pile, but no duplicant'
Test-Fact PrioritizeTool TryPrioritizeGameObject @('FilteredDragTool::GetFilterLayerFromGameObject','FilteredDragTool::IsActiveLayer','Prioritizable::showIcon','Prioritizable::IsPrioritizable','Prioritizable::SetMasterPriority') @('CanReach') 'what may have one'
Test-Fact UserMenuScreen RefreshPrioritizable @('Prioritizable::IsPrioritizable','Prioritizable::GetMasterPriority') @('showIcon') 'the panel shows it for everything that may have one'
Test-Fact UserMenuScreen OnPriorityClicked @('Prioritizable::SetMasterPriority') @() 'and sets the same'
Test-Fact Prioritizable IsPrioritizable @('ldfld System.Int32 Prioritizable::refCount','cgt') @() 'something there has a priority'
Test-Fact Prioritizable SetMasterPriority @('Object::Equals','stfld PrioritySetting Prioritizable::masterPrioritySetting','Prioritizable::onPriorityChanged','Prioritizable::RefreshTopPriorityOnWorld','Prioritizable::RefreshHighPriorityNotification') @() 'one setting for an object, and the yellow alert follows it in both directions'
$menu=@($game.GetType('PrioritizeTool').Methods | Where-Object {$_.Name -eq 'GetDefaultFilters'} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.Operand)" -match 'FILTERLAYERS::(\w+)'} | ForEach-Object {"$($_.Operand)" -replace '.*::',''}) -join ' '
Confirm-That ($menu -eq 'ALL CONSTRUCTION DIG CLEAN OPERATE') "the menu of the priority tool: $menu"
$called=@(foreach($n in 'CONSTRUCTION','DIG','CLEAN','OPERATE'){
    $il=@($game.GetType("STRINGS.UI/TOOLS/FILTERLAYERS/$n").Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
    $at=[Array]::FindIndex([string[]]$il,[Predicate[string]]{param($x) $x -match '^stsfld LocString .*::NAME$'})
    if($at -gt 1){$il[$at-2] -replace '^ldstr ',''}}) -join ' '
Confirm-That ($called -eq 'Construction Digging Cleaning Duties') "which says: $called"
Confirm-That (!@('CONSTRUCTION CONSTRUCTION','DIG DIG','CLEAN CLEAN','OPERATE OPERATE' | Where-Object {!(' '+$words+' ').Contains(" $_ ")})) 'their words are in capitals already'
$sorts=@($game.GetType('PrioritizeTool').Methods | Where-Object {$_.Name -eq 'GetFilterLayerFromGameObject'} | ForEach-Object {$_.Body.Instructions} | Where-Object {"$($_.OpCode)" -match '^(call|ldsfld)'} | ForEach-Object {"$($_.Operand)"} | Where-Object {$_ -match 'GetComponent<(\w+)>|FILTERLAYERS::(\w+)|::(IsMarked\w+)'} | ForEach-Object {$_ -replace '.*GetComponent<(\w+)>.*','$1' -replace '.*::(\w+).*','$1'}) -join ' '
Confirm-That ($sorts -eq 'Diggable Constructable Deconstructable Deconstructable IsMarkedForDeconstruction Clearable Moppable StorageLocker CONSTRUCTION DIG CLEAN OPERATE') "what is in each filter: $sorts"
# Priorities that belong together. The game keeps those of a farm plot and its plant equal, and the tool leaves out the plant. A blueprint passes its own on to its digs
Test-Fact PlantablePlot SyncPriority @('SingleEntityReceptacle::get_occupyingObject','Prioritizable::GetMasterPriority','Prioritizable::SetMasterPriority') @() 'the plot and its plant'
Test-Fact PlantablePlot OnSpawn @('PlantablePlot::SyncPriority') @() 'from the plot to the plant always'
Test-Fact PlantablePlot ConfigureOccupyingObject @('PlantablePlot::SyncPriority') @() 'from the plant to the plot since it was planted'
Test-Fact PlantablePlot RegisterWithPlant @('ReceptacleMonitor::SetReceptacle','ldc.i4 1309017699') @() 'the plant knows its plot'
Test-Fact ReceptacleMonitor GetReceptacle @('castclass PlantablePlot') @() 'and tells it'
Test-Fact Uprootable OnPlanterStorage @('stfld System.Boolean Prioritizable::showIcon') @() 'a plant in a plot shows no priority of its own'
Test-Fact Constructable OnPriorityChanged @('Building::RunOnArea') @() 'a blueprint'
Test-Fact 'Constructable/<>c__DisplayClass43_0' '<OnPriorityChanged>b__0' @('Diggable::GetDiggable','Prioritizable::SetMasterPriority') @() 'and its digs'
$icons=@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody){foreach($i in $f.Body.Instructions){if("$($i.OpCode) $($i.Operand)" -eq 'stfld System.Boolean Prioritizable::showIcon'){"$($t.Name).$($f.Name)"}}}}}) | Sort-Object -Unique
Confirm-That ("$icons" -eq 'MinionIdentity.OnSpawn Prioritizable..ctor Uprootable.OnPlanterStorage') "nothing else hides its priority: $icons"
# What the harvest of map-v1 relies on. The tool and the button of a plant switch one setting. The tool also gives its priority, and both send the event that cancels everything on a plant.
# HarvestOrder.cs presses the button and then gives the priority, as the tool does, in both directions
Test-Fact HarvestTool OnDragTool @('Components::HarvestDesignatables','OccupyArea::CheckIsOccupying','ldstr HARVEST_WHEN_READY','ldstr DO_NOT_HARVEST','HarvestDesignatable::SetHarvestWhenReady','ldc.i4 2127324410','PriorityScreen::GetLastSelectedPriority','Prioritizable::SetMasterPriority') @('Grid::IsVisible','ReceptacleMonitor','CanBeHarvested','CanReach') 'every plant with the setting, wild or not, ripe or not'
Test-Fact HarvestDesignatable OnRefreshUserMenu @('HarvestDesignatable::showUserMenuButtons','HARVEST_WHEN_READY::NAME') @('ReceptacleMonitor','CanBeHarvested') 'the button of a plant'
$drag=@($game.GetType('HarvestTool').Methods | Where-Object {$_.Name -eq 'OnDragTool'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"} | Where-Object {$_ -match 'GetComponent<Harvestable>|2127324410|::SetHarvestWhenReady|::SetMasterPriority'} | ForEach-Object {$_ -replace '.*GetComponent<(\w+)>.*','$1' -replace '\(.*','' -replace '.*::',''}) -join ' '
Confirm-That ($drag -eq 'SetHarvestWhenReady Harvestable 2127324410 SetHarvestWhenReady SetMasterPriority') "the tool gives the priority after both, and only cancels at a plant with a harvest of its own: $drag"
Test-Fact HarvestDesignatable OnClickHarvestWhenReady @('ldc.i4.1','HarvestDesignatable::SetHarvestWhenReady') @('Priorit') 'switches it on'
Test-Fact HarvestDesignatable OnClickCancelHarvestWhenReady @('ldc.i4 2127324410','KMonoBehaviour::Trigger','ldc.i4.0','HarvestDesignatable::SetHarvestWhenReady') @('Priorit') 'and off, after the event that cancels'
Test-Fact HarvestDesignatable OnClickCancelHarvestWhenReady @('GetComponent<Harvestable>') @() 'which a trunk without a harvest does not get'
Test-Fact Harvestable OnSpawn @('ldc.i4 2127324410','Harvestable::ForceCancelHarvestDelegate','Harvestable::OnCancelDelegate') @() 'which the harvest hears'
Test-Fact Uprootable OnSpawn @('ldc.i4 2127324410','Uprootable::ForceCancelUprootDelegate','Prioritizable::AddRef') @() 'and the uprooting too. Every plant that can be uprooted has a priority'
Test-Fact HarvestDesignatable OnCancel @('ret') @('stfld','call') 'the setting itself does nothing then'
Test-Fact HarvestDesignatable SetHarvestWhenReady @('stfld System.Boolean HarvestDesignatable::harvestWhenReady','HarvestDesignatable::CanBeHarvested') @('Priorit','Chore::Cancel','Harvestable::ForceCancelHarvest') 'the setting has nothing to do with the priority, and does not cancel a harvest that waits'
Test-Fact HarvestDesignatable MarkForHarvest @('HarvestDesignatable::CanBeHarvested','Harvestable::OnMarkedForHarvest') @('Priorit') 'only a ripe plant is ordered'
Test-Fact Harvestable HasChore @('ldfld Chore Harvestable::chore') @() 'a harvest waits'
Test-Fact Harvestable Harvest @('HarvestDesignatable::set_MarkedForHarvest','stfld Chore Harvestable::chore') @('HarvestDesignatable::SetHarvestWhenReady') 'the setting stays after a harvest'
$bare=@(foreach($t in $types){$code=@(Get-Code @($t));if(($code -match '::AddOrGet<HarvestDesignatable>') -and !($code -match '::AddOrGet<Prioritizable>|EntityTemplates::ExtendEntityToBasicPlant')){"$($t.Name)"}})
Confirm-That (!$bare) "every plant with the setting has a priority too $bare"
Confirm-That (@($types | Where-Object {"$($_.BaseType)" -eq 'HarvestDesignatable'}).Count -eq 0) 'and all have the same kind of setting'
Test-Fact PlantBranchGrower/Instance UpdateAutoHarvestValue @('PlantBranchGrower/Def::propagateHarvestDesignation','HarvestDesignatable::SetHarvestWhenReady') @('ForceCancelHarvest') 'a trunk passes its setting on to the branches, but takes no harvest back there'
# What the sweep of map-v1 relies on. SweepOrder.cs asks what the tool asks, marks each item once and then gives the priority, also to one that was marked
Test-Fact ClearTool OnDragTool @('Grid::Objects','ldc.i4.3','Pickupable::objectLayerListItem','ObjectLayerListItem::get_nextItem','GameTags::BaseMinion','Clearable::isClearable','Clearable::MarkForClear','PriorityScreen::GetLastSelectedPriority','Prioritizable::SetMasterPriority') @('Clearable::isMarkedForClear','Grid::IsVisible','GameTags::Garbage','CanReach','ClearableHasDestination') 'the tool marks every item of a pile, and asks neither for a storage nor for a way there'
$drag=@($game.GetType('ClearTool').Methods | Where-Object {$_.Name -eq 'OnDragTool'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.Operand)"} | Where-Object {$_ -match '::(HasTag|isClearable|MarkForClear|SetMasterPriority)'} | ForEach-Object {$_ -replace '\(.*','' -replace '.*::',''}) -join ' '
Confirm-That ($drag -eq 'HasTag isClearable MarkForClear SetMasterPriority') "in this order, and the priority whether it was marked before or not: $drag"
Test-Fact Clearable MarkForClear @('Clearable::isClearable','Pickupable::get_IsEntombed','GameTags::Stored','Prioritizable::AddRef','GameTags::Garbage','stfld System.Boolean Clearable::isMarkedForClear') @('DeleteObject','SetMasterPriority','Storage::Store') 'the mark is a tag on the same object, and nothing buried or stored gets one'
Test-Fact Clearable RefreshClearableStatus @('GlobalChoreProvider::ClearableHasDestination','MiscStatusItems::PendingClearNoStorage') @('Clearable::CancelClearing') 'without a storage it waits and says so'
Test-Fact Pickupable UpdateListeners @('ObjectLayerListItem::.ctor','stfld ObjectLayerListItem Pickupable::objectLayerListItem','ObjectLayerListItem::Clear') @() 'only loose items are in the list of a tile'
$whole=@(@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody -and @($f.Body.Instructions | Where-Object {"$($_.OpCode) $($_.Operand)" -eq 'stfld System.Boolean Clearable::isClearable'}).Count){"$($t.Name)"}}}) | Sort-Object -Unique) -join ' '
Confirm-That ($whole -eq 'BaseRoverConfig Clearable EntityTemplates FetchDroneConfig RemoteWorkerConfig SweepBotConfig') "critters and robots are the items that cannot be swept: $whole"
$sweeps=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'Clearable::(MarkForClear|On\w+)\('} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($sweeps -eq 'SweepOrder Clearable::MarkForClear') "only sweep marks items: $sweeps"
# What the mop of map-v1 relies on. MopArea.cs asks what the tool asks, in its order, and then lets the tool mark the cell. DragTool.OnLeftClickUp asks for the fog, see the dig above
Test-Fact MopTool OnDragTool @('DebugHandler::InstantBuildMode','Moppable::MopCell','ldc.i4.8','Grid::Solid','Element::get_IsLiquid','Grid::CellBelow','Grid::Mass','MopTool::maxMopAmt','MopTool::Placer','Util::KInstantiate','GameObject::SetActive','MOP::TOO_MUCH_LIQUID','MOP::NOT_ON_FLOOR','PriorityScreen::GetLastSelectedPriority','Prioritizable::SetMasterPriority') @('Grid::IsVisible','Grid::Foundation','CanReach','IsReachable') 'liquid on a solid tile, not too much, and it asks neither for the fog nor for a way there'
$code=@($game.GetType('MopTool').Methods | Where-Object {$_.Name -eq 'OnDragTool'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"})
$drag=@($code | Where-Object {$_ -notmatch '^br' -and $_ -match '^ceq|^cgt|^clt|^and|^or|::(get_IsLiquid|CellBelow|IsValidCell|maxMopAmt|TOO_MUCH_LIQUID|NOT_ON_FLOOR|SetMasterPriority)|::KInstantiate'} | ForEach-Object {(($_ -replace '\(.*','') -replace '.*::','').Trim()}) -join ' '
Confirm-That ($drag -eq 'IsValidCell IsValidCell get_IsLiquid CellBelow IsValidCell CellBelow maxMopAmt cgt.un ceq and KInstantiate TOO_MUCH_LIQUID NOT_ON_FLOOR SetMasterPriority') "exactly the limit still is an order, both conditions hold, and every order on the cell gets the priority: $drag"
$limit=@($game.GetType('MopTool').Methods | Where-Object {$_.Name -eq '.cctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {"$($_.OpCode) $($_.Operand)"}) -join ', '
Confirm-That ($limit -eq 'ldc.r4 150, stsfld System.Single MopTool::maxMopAmt, ret ') "the limit is the 150 kg that the description of mop says: $limit"
Confirm-That (@($types | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '^stsfld .*MopTool::maxMopAmt'}}).Count -eq 1) 'and nothing in the game changes it'
Test-Fact MopTool OnPrefabInit @('ldstr MopPlacer','Assets::GetPrefab','MopTool::Instance') @() 'the tool has its marker'
Test-Fact Moppable OnSpawn @('Moppable::IsThereLiquid','TracesExtesions::DeleteObject','ObjectLayerIndexer::set_Item','ChoreTypes::Mop') @() 'the marker starts with an errand, or goes away without liquid that can be mopped'
Test-Fact Moppable IsThereLiquid @('Element::get_IsLiquid','MopTool::maxMopAmt') @('Grid::Solid') 'and that is less than what the tool asks'
Test-Fact Moppable OnPrefabInit @('Prioritizable::AddRef') @() 'its priority counts'
Test-Fact MopPlacerConfig CreatePrefab @('AddOrGet<Moppable>','AddOrGet<Cancellable>','CommonPlacerConfig::CreatePrefab') @() 'cancel can take it back'
Test-Fact CommonPlacerConfig CreatePrefab @('AddOrGet<Prioritizable>') @() 'and it has a priority'
# What the move_to of map-v1 relies on. MoveOrder.cs asks what the tool asks, and then does what a click of it does
Test-Fact MoveToLocationTool CanMoveTo @('GetSMI<MoveToLocationMonitor/Instance>','Navigator::CanReach','Movable::CanMoveTo') @('Grid::IsVisible') 'a duplicant and an item are each asked in their own way, and nothing asks for the fog'
Test-Fact MoveToLocationTool SetMoveToLocation @('MoveToLocationMonitor/Instance::MoveToLocation','Movable::MoveToLocation') @('Prioritizable') 'and get the tile, without a priority'
Test-Fact MoveToLocationTool OnLeftClickDown @('MoveToLocationTool::CanMoveTo','MoveToLocationTool::SetMoveToLocation','ldstr Negative') @('Grid::IsVisible') 'a click does the one or the other'
Test-Fact MoveToLocationToolHoverTextCard UpdateHoverElements @('MoveToLocationTool::CanMoveTo','MOVETOLOCATION::UNREACHABLE') @() 'and the player sees at once if it is unreachable'
Test-Fact 'MoveToLocationMonitor/Instance' OnRefreshUserMenu @('MoveToLocationMonitor/Instance::HasInvalidTagsToMove','MOVETOLOCATION::NAME') @('Incapacitated') 'when a duplicant has the button'
Test-Users-Of 'MoveToLocationMonitor/Def::invalidTagsForMoveTo' 'FetchDroneConfig.CreatePrefab MoveToLocationMonitor/Def..ctor MoveToLocationMonitor/Instance.HasInvalidTagsToMove' 'who can lose it'
$goes=@($game.GetType('MoveToLocationMonitor/Instance').Methods | Where-Object {$_.Name -eq 'MoveToLocation'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.Operand)" -match 'MoveToLocationMonitor(/Instance)?::(targetCell|satisfied|moving)'){$matches[2]}}) -join ' '
Confirm-That ($goes -eq 'targetCell satisfied moving') "a target takes the place of the one before: $goes"
Test-Fact Navigator GetNavigationCost @('PathGrid::GetCost') @('UpdateProbe') 'the way is the one that the game knows now'
Test-Fact IncapacitationMonitor InitializeStates @('GameTags::Incapacitated') @() 'who cannot move has this tag'
Test-Fact Movable OnRefreshUserMenu @('GameTags::Stored','Movable::HasTagRequiredToMove','Movable::isMarkedForMove','PICKUPABLEMOVE::NAME','PICKUPABLEMOVE::NAME_OFF','Movable::OnClickMove','Movable::OnClickCancel') @() 'an item has one button, to move it or to cancel that'
Test-Fact Movable CanMoveTo @('Grid::IsSolidCell','Grid::IsWorldValidCell','ClusterUtil::IsMyParentWorld') @('IsReachable','CanReach') 'a tile for an item, whether somebody gets there or not'
Test-Fact Movable MoveToLocation @('Movable::CreateStorageProxy','Movable::MarkForMove') @('Movable::isMarkedForMove') 'a marker and a mark'
Test-Fact Movable CreateStorageProxy @('ldfld Ref`1<Storage> Movable::storageProxy','Grid::Objects','ldc.i4.s 44','MovePickupablePlacerConfig::ID','Util::KInstantiate') @('CanMoveTo') 'the marker of the item stays if it has one, else the one on the tile, else a new one'
Test-Fact Movable MarkForMove @('ldc.i4 2127324410','CancellableMove::SetMovable','GameTags::MarkedForMove','stfld System.Boolean Movable::isMarkedForMove') @('Prioritizable') 'the event of the cancel tool first, so a sweep of the item is over'
Test-Fact Movable OnSplitFromChunk @('Movable::isMarkedForMove','Movable::get_StorageProxy','Movable::MarkForMove') @() 'a part of a marked stack goes to the same tile'
Test-Fact Movable OnReachableChanged @('MiscStatusItems::MarkedForMove','MiscStatusItems::MoveStorageUnreachable','MinionGroupProber::IsReachable') @() 'the item says whether somebody gets to it and to the tile'
Test-Fact Movable OnClickCancel @('CancellableMove::OnCancel') @() 'the button to cancel'
Test-Fact CancellableMove OnCancel @('Movable::ClearMove','Chore::Cancel','Util::KDestroyGameObject') @() 'takes back one item, and the marker goes with the last one'
Test-Fact CancellableMove OnSpawn @('Prioritizable::AddRef','ldc.i4.s 44','ObjectLayerIndexer::set_Item') @() 'the marker is found on its tile, and its priority counts, once it is spawned'
Test-Fact CancellableMove SetMovable @('MovePickupableChore::.ctor','List`1<Ref`1<Movable>>::Add') @() 'one errand for all items of a marker'
Test-Fact MovePickupablePlacerConfig CreatePrefab @('CommonPlacerConfig::CreatePrefab','AddOrGet<CancellableMove>','AddOrGet<Storage>','AddOrGet<Prioritizable>') @() 'the marker'
Test-Fact MovePickupableChore .ctor @('PrimaryElement::get_Mass','MovePickupableChore/States::requestedamount') @() 'the whole stack is asked for, so the player has no smaller amount to choose'
foreach($maker in 'CreateBaseOreTemplates','CreateLooseEntity'){Test-Fact EntityTemplates $maker @('Movable>') @() 'loose items can be moved'}
$moves=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match '^callv?i?r?t? ' -and $_ -match ' (Movable::(?!get_|Can|Has)|MoveToLocationMonitor/Instance::(?!Has)|CancellableMove::(?!get_)|MoveToLocationTool::|Navigator::(?!CanReach))'} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($moves -eq 'CancelOrders CancellableMove::OnCancel, MoveOrder Movable::MoveToLocation, MoveOrder Movable::OnClickCancel, MoveOrder MoveToLocationMonitor/Instance::MoveToLocation') "only move_to moves anybody or anything: $moves"
# What advance of map-v1 relies on. Endings.cs learns from these methods how an order ends, and AdvanceWatch.cs stops time. Mono can put a short method that others call directly into their code,
# before Mod.cs gets to it, so all of these have at least 20 bytes or are virtual
$pausing=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'SpeedControlScreen::(Pause|Unpause)\('} | ForEach-Object {$t.Name+' '+($_ -replace '^\S+ \S+ |\(.*','')}} | Sort-Object -Unique) -join ', '
Confirm-That ($pausing -eq 'AdvanceWatch SpeedControlScreen::Pause, AdvanceWatch SpeedControlScreen::Unpause') "only advance stops time, and nothing starts it: $pausing"
$hooks='Constructable.FinishConstruction Constructable.OnCleanUp Cancellable.OnCancel CancellableDig.OnCancel Diggable.OnSolidChanged Diggable.OnWorkTick Moppable.TryDestroy StandardChoreBase.Succeed StandardChoreBase.Cancel Clearable.CancelClearing Clearable.OnAbsorb Movable.ClearMove Movable.OnCleanUp Workable.CompleteWork Research.CheckBuyResearch MinionIdentity.OnDied Game.Update' -split ' '
$odd=@($hooks | Where-Object {$h=$_;$t,$n=$h -split '\.';$x=@($game.GetType($t).Methods | Where-Object {$_.Name -eq $n});$x.Count -ne 1 -or !$x[0].HasBody -or $x[0].HasGenericParameters -or ($x[0].Body.CodeSize -lt 20 -and !$x[0].IsVirtual)})
Confirm-That (!$odd) "each of the $($hooks.Count) methods that Mod.cs watches for advance exists once and is long enough $odd"
$source=[IO.File]::ReadAllText("$PSScriptRoot\Mod.cs")
$mine=@([regex]::Matches($source,'hook\(typeof\((\w+)\),"(\w+)"') | ForEach-Object {$_.Groups[1].Value+'.'+$_.Groups[2].Value})+'Game.Update'
$odd=@(Compare-Object @($mine | Sort-Object) @($hooks+'BuildingDef.Build' | Sort-Object) | ForEach-Object {"$($_.SideIndicator)$($_.InputObject)"})
Confirm-That (!$odd) "and these are the ones it watches $odd"
$build=@($game.GetType('BuildingDef').Methods | Where-Object {$_.Name -eq 'Build' -and (@($_.Parameters | ForEach-Object {"$($_.ParameterType)"}) -join ' ') -eq 'System.Int32 Orientation Storage System.Collections.Generic.IList`1<Tag> System.Single System.String System.Boolean System.Single'})
Confirm-That ($build.Count -eq 1 -and "$($build[0].ReturnType)" -eq 'UnityEngine.GameObject') 'a blueprint becomes the building that this returns'
Test-Fact Constructable FinishConstruction @('Constructable::UnmarkArea','UnityEngine.GameObject BuildingDef::Build(System.Int32,Orientation,Storage,System.Collections.Generic.IList`1<Tag>,System.Single,System.String,System.Boolean,System.Single)') @() 'when it is finished'
Test-Fact Constructable OnCompleteWork @('Constructable::FinishConstruction') @() 'by a duplicant'
Test-Fact Cancellable OnCancel @('TracesExtesions::DeleteObject') @() 'cancelling takes a blueprint or a marker away'
$heirs=@($types | Where-Object {"$($_.BaseType)" -eq 'Cancellable'} | ForEach-Object {$_.Name} | Sort-Object) -join ' '
Confirm-That ($heirs -eq 'CancellableDig CancellableMove') "with two exceptions: $heirs"
Test-Fact CancellableDig OnCancel @('CancellableDig::DoCancelAnim','CancellableDig::OnAnimationDone') @() 'a dig goes with an animation'
Test-Fact Diggable OnWorkTick @('Diggable::DoDigTick','Diggable::WillDigTile','Diggable::WillDigBackwall','stfld System.Boolean Diggable::isDigComplete') @() 'a dig is complete when a duplicant has dug it out'
Test-Fact Diggable OnSolidChanged @('stfld System.Boolean Diggable::isDigComplete') @() 'or when the tile has gone in another way'
$ends=@(foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody -and @($f.Body.Instructions | Where-Object {"$($_.OpCode) $($_.Operand)" -match '^stfld System.Boolean Diggable::isDigComplete'}).Count){"$($t.Name).$($f.Name)"}}}) | Sort-Object -Unique
Confirm-That ("$ends" -eq 'Diggable.OnSolidChanged Diggable.OnWorkTick') "nothing else completes a dig: $ends"
Test-Fact Moppable TryDestroy @('TracesExtesions::DeleteObject') @() 'the marker of a mop goes when it has nothing to mop'
$heirs=@($types | Where-Object {$n="$($_.BaseType)";while($n -and $n -notmatch '^StandardChoreBase$'){$n=$parents[$n]};$n} | Where-Object {@($_.Methods | Where-Object {$_.Name -in 'Succeed','Cancel' -and $_.IsVirtual}).Count} | ForEach-Object {$_.FullName})
Confirm-That (!$heirs) "every errand succeeds and is cancelled in the same way $heirs"
Test-Fact StandardChoreBase Succeed @('StandardChoreBase::RemoveFromProvider','Chore::onComplete','StandardChoreBase::End') @() 'an errand is done'
Test-Fact StandardChoreBase Cancel @('StandardChoreBase::RemoveFromProvider','StandardChoreBase::End') @('Chore::onComplete') 'or taken back'
foreach($p in 'Deconstructable','Uprootable','Harvestable','Capturable','Disinfectable','EmptyConduitWorkable','EmptySolidConduitWorkable'){
    $makes=@(Get-Code @($game.GetType($p)) | Where-Object {$_ -match "^newobj .*WorkChore``1<$p>::\.ctor"})
    Confirm-That ($makes.Count -gt 0) "the errand of $p is a WorkChore of it"
}
Test-Fact Storage Store @('Transform::set_parent','ldc.i4 856640610','Pickupable::TryAbsorb') @() 'an item has the storage as its parent when it is told, or goes into what is there'
Test-Fact Clearable OnStore @('Clearable::CancelClearing') @() 'a swept item loses its mark when somebody picks it up'
Test-Fact Clearable CancelClearing @('stfld System.Boolean Clearable::isMarkedForClear') @() 'as it does when it is taken away'
Test-Fact Clearable OnAbsorb @('GetComponent<Clearable>','Clearable::isMarkedForClear','Clearable::MarkForClear') @() 'and a pile that takes another one in takes its mark over'
Test-Fact Movable ClearMove @('stfld System.Boolean Movable::isMarkedForMove','Movable::ClearStorageProxy') @() 'an item that is not to be moved any more'
Test-Fact Movable OnCleanUp @('Movable::isMarkedForMove','CancellableMove::RemoveMovable') @() 'or that is gone'
Test-Fact Workable CompleteWork @('Workable::OnCompleteWork') @() 'a duplicant has done something at an object'
Test-Fact Research CheckBuyResearch @('Research::activeResearch','TechInstance::Purchased') @() 'a technology is learned'
Test-Fact MinionIdentity OnDied @('Components/Cmps`1<MinionIdentity>::Remove') @() 'a duplicant has died'
Test-Fact DeathMonitor/Instance Kill @('DeathMonitor::death') @() 'of a cause that it knows by then'
Test-Fact Notification IsReady @('Notification::get_GameTime','Notification::get_Delay') @() 'a notification can come with a delay'
Test-Fact NotificationScreen Update @('NotificationScreen::pendingNotifications','Notification::IsReady','NotificationScreen::AddNotification','Notification::expires','NotificationScreen::lifetime') @() 'before the screen has it, and some go after a while'
Test-Fact NotificationScreen OnClick @('Notification::clearOnClick') @() 'or with a click'
# The titles of alerts in agent/advance.py are texts of the installed game, without links
$list=[regex]::Matches([IO.File]::ReadAllText("$PSScriptRoot\..\agent\advance.py"),'(?m)^    ([''"])(.+)\1: ''(STRINGS\.[\w.]+)'',$')
$texts=@{};$context=$null
foreach($line in [IO.File]::ReadLines((Join-Path $m '..\StreamingAssets\strings\strings_template.pot'))){
    if($line -match '^msgctxt "(.+)"'){$context=$Matches[1]}elseif($context -and $line -match '^msgid "(.*)"'){$texts[$context]=($Matches[1] -replace '\\"','"' -replace '<[^>]*>','').Trim();$context=$null}
}
$odd=@($list | Where-Object {$texts[$_.Groups[3].Value] -cne $_.Groups[2].Value} | ForEach-Object {$_.Groups[2].Value})
Confirm-That ($list.Count -eq 95 -and !$odd) "all $($list.Count) titles are texts of the game $odd"
$read=@{};foreach($t in $types){if($t.FullName -notmatch '^STRINGS'){foreach($f in $t.Methods){if($f.HasBody){foreach($i in $f.Body.Instructions){if("$($i.OpCode)" -eq 'ldsfld' -and "$($i.Operand)" -match '^LocString (STRINGS\.\S+)::(\w+)$'){$read[(($Matches[1] -replace '/','.')+'.'+$Matches[2])]=1}}}}}}
# Those of status items get their text by the name of the item
$items=@{};foreach($t in $types){foreach($f in $t.Methods){if($f.HasBody){$text=$null;$names=@();foreach($i in $f.Body.Instructions){$x="$($i.OpCode) $($i.Operand)";if($x -match '^ldstr (\w+)$'){$names+=$Matches[1]}elseif($x -match 'StatusItem::AddNotification\('){$names | ForEach-Object {$items[$_.ToUpperInvariant()]=1}}}}}}
# and those of illnesses by the name of the illness
$ill=@($game.GetType('Database.Sicknesses').Methods | Where-Object {$_.Name -eq '.ctor'} | ForEach-Object {$_.Body.Instructions} | ForEach-Object {if("$($_.OpCode) $($_.Operand)" -match '^newobj .*Klei\.AI\.(\w+)::'){$Matches[1].ToUpperInvariant()}})
Test-Fact Klei.AI.Sickness .ctor @('ldstr STRINGS.DUPLICANTS.DISEASES.','ldstr .NAME') @() 'the title of its alert'
$odd=@($list | ForEach-Object {$_.Groups[3].Value} | Where-Object {!$read[$_] -and !($_ -match '\.DISEASES\.(\w+)\.NAME$' -and $Matches[1] -in $ill) -and !($_ -match 'STATUSITEMS\.(\w+)\.NOTIFICATION' -and $items[$Matches[1]])})
Confirm-That (!$odd) "and the game uses each of them $odd"
# What Evaluation.cs relies on: the rooms that the game has found, what is in them, and the one object that a duplicant keeps
foreach($f in 'RoomProber::rooms System.Collections.Generic.List`1<Room>','Room::roomType RoomType','CavityInfo::buildings System.Collections.Generic.List`1<KPrefabID>','Database.RoomTypes::Barracks RoomType','MinionIdentity::assignableProxy Ref`1<MinionAssignablesProxy>','StoredMinionIdentity::assignableProxy Ref`1<MinionAssignablesProxy>','Game::roomProber RoomProber'){
    $t,$n,$k=$f -split '::| '
    Confirm-That (@($game.GetType($t).Fields | Where-Object {$_.Name -eq $n -and $_.IsPublic -and !$_.IsStatic -and "$($_.FieldType)" -eq $k}).Count -eq 1) "$t.$n is a public $k"
}
Test-Fact RoomProber Sim1000ms @('RoomProber::dirty','RoomProber::Refresh') @() 'the game looks at changed rooms once per second'
Test-Fact RoomProber CreateRoom @('List`1<Room>::Add','RoomTypes::GetRoomType','stfld RoomType Room::roomType') @() 'a room gets its type when it is found'
Test-Fact RoomProber ClearRoom @('List`1<Room>::Remove') @() 'and an old one is not in the list any more'
Test-Fact Room get_buildings @('CavityInfo::buildings') @() 'what is in it is what is in its cavity'
Test-Fact RoomProber/RefreshModule AddRoomContentsToCavities @('HashSet`1<RoomProber/RefreshModule/BuildingId>::Add','GameTags::RoomProberBuilding','CavityInfo::AddBuilding') @() 'each building once, however many tiles it has'
Test-Fact Database.RoomTypes .ctor @('ldstr Barracks','stfld RoomType Database.RoomTypes::Barracks') @() 'the barracks'
Confirm-That ("$(@($game.GetType('BedConfig').Fields | Where-Object {$_.Name -eq 'ID'} | ForEach-Object {$_.Constant}))" -ceq 'Bed') 'a cot has the ID Bed'
Test-Fact MinionStorage CopyMinion @('StoredMinionIdentity::assignableProxy','MinionAssignablesProxy::SetTarget') @() 'a duplicant keeps it inside a rocket'
Test-Fact MinionStorage DeserializeMinion @('MinionAssignablesProxy::SetTarget') @() 'and outside again'
Test-Fact MinionAssignablesProxy GetTargetGameObject @('MinionAssignablesProxy::get_target','get_gameObject') @() 'it leads to the duplicant'
Test-Fact DeathMonitor InitializeStates @('GameTags::Dead') @() 'the dead have a tag'
Test-Fact MinionIdentity OnSpawn @('GameTags::Dead','HasTag') @() 'by which the game tells them from the living'
Test-Fact WorldInventory Update @('stfld System.Boolean WorldInventory::hasValidCount') @('SpeedControlScreen','get_IsPaused','get_deltaTime') 'the stock is counted with every picture, so also before time has run'
$writes=@(Get-Code @('Evaluation','Ending' | ForEach-Object {$own.GetType("BenchRun.$_")}) | Where-Object {$_ -match '^(stfld|stsfld|call|callvirt) ' -and $_ -match '::(Refresh|UpdateRoom|Trigger|SetTarget|Pause|Unpause|Kill|Sim1000ms)\('})
Confirm-That (!$writes) "the evaluation only looks $writes"
$goals=@($own.Types | Where-Object {$_.Namespace -eq 'BenchRun'} | ForEach-Object {$t=$_;Get-Code @($t) | Where-Object {$_ -match 'Evaluation::Ended\('} | ForEach-Object {$t.Name}} | Sort-Object -Unique) -join ' '
Confirm-That ($goals -eq 'AdvanceWatch Evaluation') "and only at the start and after an update of the game: $goals"
# Private fields that MapReader.cs reads to tell a reissued order from the old one, the notifications for StatusReader.cs, and the signal for NotifierWatch.cs
foreach($f in 'NotificationScreen::notifications System.Collections.Generic.List`1<Notification>','NotificationScreen::pendingNotifications System.Collections.Generic.List`1<Notification>','Diggable::isDigComplete System.Boolean','Research::activeResearch TechInstance','Uprootable::chore Chore','Harvestable::chore Chore','Capturable::chore Chore','Disinfectable::chore Chore','EmptyConduitWorkable::chore Chore','EmptySolidConduitWorkable::chore Chore','LogicAlarm::wasOn System.Boolean'){
    $t,$n,$k=$f -split '::| '
    Confirm-That (@($game.GetType($t).Fields | Where-Object {$_.Name -eq $n -and !$_.IsPublic -and !$_.IsStatic -and "$($_.FieldType)" -eq $k}).Count -eq 1) "$t.$n is a private $k"
}
foreach($p in $pins.Keys){Confirm-That ((Get-FileHash $p).Hash -eq $pins[$p]) "$(Split-Path $p -Leaf) is the file that worked live"}
if($bad){throw "$bad contract checks failed"}
