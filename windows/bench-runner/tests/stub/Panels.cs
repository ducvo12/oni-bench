// More stand-ins, for game/Configurator.cs and Controls.cs. Written for the tests, not taken from the game.
// Everything that a panel can change writes a line to Did, so a test sees what was called and in which order.
using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

public static class Did {
    public static readonly List<string> All=new List<string>();
    public static void It(string what){All.Add(what);}
}
namespace UnityEngine {
    public struct Color32 {
        public byte r,g,b;
        public static implicit operator Color32(Color c){return new Color32{r=(byte)Math.Round(c.r*255),g=(byte)Math.Round(c.g*255),b=(byte)Math.Round(c.b*255)};}
    }
}
public partial struct Tag {
    public static readonly Tag Invalid=new Tag();
    public bool IsValid{get{return !String.IsNullOrEmpty(Name);}}
    public static implicit operator Tag(string s){return new Tag(s);}
}
public static class StubExtensions {
    public static Tag ToTag(this string s){return new Tag(s);}
    public static string ProperName(this Tag t){string n;return "<link=\"X\">"+(DiscoveredResources.Names.TryGetValue(t.Name??"",out n)?n:t.Name)+"</link>";}
    public static T GetSMI<T>(this GameObject go) where T:class {Watch.Part(go,typeof(T));return go.machines.OfType<T>().FirstOrDefault();}
    public static bool HasTag(this GameObject go,Tag t){var k=go.GetComponent<KPrefabID>();return k && k.HasTag(t);}
    public static bool HasTag(this Component c,Tag t){return c.gameObject.HasTag(t);}
    public static Tag PrefabID(this GameObject go){return go.GetComponent<KPrefabID>().PrefabID();}
    public static string GetProperName(this GameObject go){return go.GetComponent<KSelectable>().GetName();}
    public static void Trigger(this KMonoBehaviour c,int hash,object data=null){Did.It("trigger "+hash);}
    public static WorldContainer GetMyWorld(this GameObject go){return ClusterManager.Instance.WorldContainers.First(w=>w.id==go.GetMyWorldId());}
    public static AxialI GetMyWorldLocation(this KMonoBehaviour c){return new AxialI(0,0);}
}
public sealed class DiscoveredResources {
    public static readonly DiscoveredResources Instance=new DiscoveredResources();
    public static readonly Dictionary<string,string> Names=new Dictionary<string,string>{{"Cuprite","Copper Ore"},{"SandStone","Sandstone"},{"IronOre","Iron Ore"},{"BasicPlant","Mealwood"},{"BasicPlantSeed","Mealwood Seed"}};
    public readonly Dictionary<string,HashSet<Tag>> Known=new Dictionary<string,HashSet<Tag>>();
    public bool IsDiscovered(Tag t){return Known.ContainsKey(t.Name) || Known.Values.Any(v=>v.Contains(t));}
    public HashSet<Tag> GetDiscoveredResourcesFromTag(Tag t){return Known[t.Name];}
}

// ---- names, storage
public sealed class UserNameable:KMonoBehaviour {public void SetName(string n){gameObject.GetComponent<KSelectable>().shown=n;Did.It("name "+n);}}
public sealed class CommandModule:KMonoBehaviour {}
public sealed class LaunchConditionManager:KMonoBehaviour {}
public sealed class Spacecraft {public int id;public LaunchConditionManager launchConditions;public string GetRocketName(){return "Rocket";}public void SetRocketName(string n){Did.It("rocket "+n);}}
public sealed class SpacecraftManager {
    public static SpacecraftManager instance=new SpacecraftManager();
    public Spacecraft GetSpacecraftFromLaunchConditionManager(LaunchConditionManager m){return null;}
    public List<Spacecraft> GetSpacecraft(){return new List<Spacecraft>();}
}
public sealed class ClustercraftExteriorDoor:KMonoBehaviour {public WorldContainer GetTargetWorld(){return null;}}
public sealed class Storage:KMonoBehaviour,IStorage {
    public readonly List<GameObject> items=new List<GameObject>();
    public bool ShouldShowInUI(){return showInUI;}public List<GameObject> GetItems(){return items;}
    public float GetAmountAvailable(Tag t){return items.Where(i=>i.PrefabID()==t).Sum(i=>i.GetComponent<PrimaryElement>().Mass);}
    public bool showInUI=true,allowSettingOnlyFetchMarkedItems=true;public List<Tag> storageFilters=new List<Tag>();
    bool marked;
    public bool GetOnlyFetchMarkedItems(){return marked;}
    public void SetOnlyFetchMarkedItems(bool v){marked=v;Did.It("sweep only "+v);}
}
public sealed class TreeFilterable:KMonoBehaviour {
    public bool showUserMenu=true,dropIncorrectOnFilterChange=true;public HashSet<Tag> ForbiddenTags=new HashSet<Tag>(),AcceptedTags=new HashSet<Tag>();
    public Storage GetFilterStorage(){return gameObject.GetComponent<Storage>();}
    public void UpdateFilters(HashSet<Tag> t){AcceptedTags=t;Did.It("accepted "+String.Join(",",t.Select(o=>o.Name).OrderBy(n=>n,StringComparer.Ordinal).ToArray()));}
}
public sealed class FlatTagFilterable:KMonoBehaviour {
    public bool currentlyUserAssignable=true,displayOnlyDiscoveredTags=true;public List<Tag> tagOptions=new List<Tag>(),selectedTags=new List<Tag>();
    public void SelectTag(Tag t,bool on){}
}
public static class StorageTile {
    public static readonly Tag INVALID_TAG=new Tag("Invalid");
    public sealed class Instance {public Tag TargetTag;public bool IsPendingChange;public void SetTargetItem(Tag t){}}
}
public sealed class FoodStorage:KMonoBehaviour {public bool SpicedFoodOnly;}
public interface IUserControlledCapacity {float UserMaxCapacity{get;set;}float MinCapacity{get;}float MaxCapacity{get;}bool WholeValues{get;}LocString CapacityUnits{get;}bool ControlEnabled();}
public sealed class StorageLocker:KMonoBehaviour,IUserControlledCapacity {
    float most=20000;
    public float UserMaxCapacity{get{return most;}set{most=value;Did.It("capacity "+value);}}
    public float MinCapacity{get{return 0;}}public float MaxCapacity{get{return 20000;}}public bool WholeValues{get{return false;}}
    public LocString CapacityUnits{get{return GameUtil.GetCurrentMassUnit(false);}}
    public bool ControlEnabled(){return true;}
}

// ---- filters, deliveries
public sealed class Filterable:KMonoBehaviour {
    Tag now=GameTags.Void;public bool fails;
    public Tag SelectedTag{get{return now;}set{now=value;Did.It("filter "+value.Name);}}
    public Dictionary<Tag,HashSet<Tag>> GetTagOptions(){if(fails)throw new InvalidOperationException();return new Dictionary<Tag,HashSet<Tag>>{{"Gas",new HashSet<Tag>{"Oxygen",GameTags.Void}}};}
}
public sealed class ConduitElementSensor:KMonoBehaviour {}
public sealed class LogicElementSensor:KMonoBehaviour {}
public sealed class ElementFilter:KMonoBehaviour {}
public sealed class RocketConduitStorageAccess:KMonoBehaviour {}
public sealed class DevPump:KMonoBehaviour {}
public static class FewOptionSideScreen {
    public abstract class IFewOptionSideScreen:KMonoBehaviour {
        public struct Option {public Tag tag;public string labelText;}
        public abstract Option[] GetOptions();public abstract void OnOptionSelected(Option o);public abstract Tag GetSelectedOption();
    }
}
public sealed class Automatable:KMonoBehaviour {bool only=true;public bool GetAutomationOnly(){return only;}public void SetAutomationOnly(bool v){only=v;Did.It("automation only "+v);}}
public sealed class ManualDeliveryKG:KMonoBehaviour {public bool allowPause=true,IsPaused;void OnPause(){IsPaused=true;Did.It("pause");}void OnResume(){IsPaused=false;Did.It("resume");}}
public sealed class BottleEmptier:KMonoBehaviour {public bool allowManualPumpingStationFetching;void OnChangeAllowManualPumpingStationFetching(){}}
public sealed class TravelTubeEntrance:KMonoBehaviour {bool deliverAndUseWax=false;public void SetWaxUse(bool v){deliverAndUseWax=v;}}

// ---- automation
public interface IThresholdSwitch {float Threshold{get;set;}bool ActivateAboveThreshold{get;set;}float RangeMin{get;}float RangeMax{get;}float CurrentValue{get;}string Format(float v,bool units);}
public sealed class LogicTemperatureSensor:KMonoBehaviour,IThresholdSwitch {
    float at=280;bool above;
    public float Threshold{get{return at;}set{at=value;Did.It("threshold "+value.ToString("0.00"));}}
    public bool ActivateAboveThreshold{get{return above;}set{above=value;Did.It("above "+value);}}
    public float RangeMin{get{return 0;}}public float RangeMax{get{return 9999;}}
    public float CurrentValue{get{return 300;}}public string Format(float v,bool units){return (v-273.15f).ToString("0.0")+(units?" C":"");}
}
public interface IActivationRangeTarget {float ActivateValue{get;set;}float DeactivateValue{get;set;}float MinValue{get;}float MaxValue{get;}bool UseWholeNumbers{get;}string ActivateSliderLabelText{get;}string DeactivateSliderLabelText{get;}}
public sealed class BatterySmart:KMonoBehaviour,IActivationRangeTarget {
    float high=50,low=20;
    public float ActivateValue{get{return high;}set{high=value;Did.It("high "+value);if(high<low)Did.It("UPSIDE DOWN");}}
    public float DeactivateValue{get{return low;}set{low=value;Did.It("low "+value);if(high<low)Did.It("UPSIDE DOWN");}}
    public float MinValue{get{return 0;}}public float MaxValue{get{return 100;}}public bool UseWholeNumbers{get{return true;}}
    public string ActivateSliderLabelText{get{return "High";}}public string DeactivateSliderLabelText{get{return "Low";}}
}
public sealed class LogicCritterCountSensor:KMonoBehaviour {public bool countCritters,countEggs;}
public sealed class LogicTimerSensor:KMonoBehaviour {public float onDuration=10,offDuration=900,timeElapsedInCurrentState;public bool displayCyclesMode=true;}
public sealed class LogicTimeOfDaySensor:KMonoBehaviour {public float startTime,duration;}
public sealed class LogicCounter:KMonoBehaviour {
    public int maxCount=5,currentCount=4;public bool advancedMode;
    public void SetCounterState(){}public void UpdateLogicCircuit(){}public void UpdateVisualState(bool b){}
    public void UpdateMeter(){Did.It("counter "+currentCount+"/"+maxCount+" "+advancedMode);}
}
public sealed class LogicClusterLocationSensor:KMonoBehaviour {public bool ActiveInSpace;public void SetSpaceEnabled(bool v){}public bool CheckLocationSelected(AxialI a){return false;}public void SetLocationEnabled(AxialI a,bool v){}}
public interface ILogicRibbonBitSelector {int GetBitDepth();int GetBitSelection();void SetBitSelection(int i);void UpdateVisuals();}
public sealed class LogicRibbonReader:KMonoBehaviour,ILogicRibbonBitSelector {
    int bit;public bool fails;
    public int GetBitDepth(){return 4;}public int GetBitSelection(){return bit;}public void SetBitSelection(int i){if(fails)throw new InvalidOperationException();bit=i;Did.It("bit "+i);}public void UpdateVisuals(){}
}
public sealed class LogicBroadcaster:KMonoBehaviour {}
public sealed class LogicBroadcastReceiver:KMonoBehaviour {public LogicBroadcaster GetChannel(){return null;}public void SetChannel(LogicBroadcaster b){}public static bool CheckRange(GameObject a,GameObject b){return true;}}
public sealed class LogicAlarm:KMonoBehaviour {public string notificationName="",notificationTooltip="";public NotificationType notificationType=NotificationType.Neutral;public void UpdateNotification(bool b){Did.It("alarm "+notificationName+"/"+notificationTooltip+"/"+notificationType);}}
public interface IPlayerControlledToggle {bool ToggleRequested{get;set;}bool ToggledOn();}
public sealed class OperationalControlledSwitch:KMonoBehaviour {public bool wired;public bool IsLogicWired(){return wired;}}
public sealed class LogicSwitch:KMonoBehaviour,IPlayerControlledToggle {bool asked;public bool ToggleRequested{get{return asked;}set{asked=value;Did.It("toggle "+value);}}public bool ToggledOn(){return false;}}
public sealed class Toggleable:KMonoBehaviour {public readonly HashSet<int> queued=new HashSet<int>();public bool IsToggleQueued(int i){return queued.Contains(i);}public void Flip(int i){if(!queued.Remove(i))queued.Add(i);}}
public sealed class Switch:KMonoBehaviour {
    public bool manuallyControlled=true,IsSwitchedOn;Toggleable openSwitch;int openToggleIndex=0;
    void OnMinionToggle(){openSwitch=openSwitch??GetComponent<Toggleable>();openSwitch.Flip(openToggleIndex);}
}

// ---- sliders, flows, radbolts
public interface ISliderControl {string SliderUnits{get;}int SliderDecimalPlaces(int i);float GetSliderMin(int i);float GetSliderMax(int i);float GetSliderValue(int i);void SetSliderValue(float v,int i);}
public interface ISingleSliderControl:ISliderControl {}
public sealed class ManualGenerator:KMonoBehaviour,ISingleSliderControl {
    float at=50;
    public string SliderUnits{get{return "%";}}public int SliderDecimalPlaces(int i){return 0;}public float GetSliderMin(int i){return 0;}public float GetSliderMax(int i){return 100;}
    public float GetSliderValue(int i){return at;}public void SetSliderValue(float v,int i){at=v;Did.It("slider "+v);}
}
public interface ITurboModeControl {bool IsTurboModeAvailable{get;}bool IsTurboModeActive{get;}void SetTurboModeActive(bool v);}
public sealed class Valve:KMonoBehaviour {
    public float MaxFlow=10,DesiredFlow=10,QueuedMaxFlow=-1;public bool instant;
    public void ChangeFlow(float v){Did.It("flow "+v);if(instant || v==DesiredFlow){DesiredFlow=v;QueuedMaxFlow=-1;}else QueuedMaxFlow=v;}
}
public sealed class LimitValve:KMonoBehaviour {public bool displayUnitsInsteadOfMass;public float maxLimitKg=500,Limit;}
public enum EightDirection {Up,UpLeft,Left,DownLeft,Down,DownRight,Right,UpRight}
public static class EightDirectionUtil {public static EightDirection AngleToDirection(int a){return (EightDirection)(a/45);}}
public interface IHighEnergyParticleDirection {EightDirection Direction{get;set;}}
public sealed class HighEnergyParticleRedirector:KMonoBehaviour,IHighEnergyParticleDirection {public bool directionControllable=true;EightDirection to;public EightDirection Direction{get{return to;}set{to=value;Did.It("direction "+value);}}}
public sealed class HEPBridgeTileVisualizer:KMonoBehaviour,IHighEnergyParticleDirection {public EightDirection Direction{get;set;}}
public sealed class RailGun:KMonoBehaviour {public float MinLaunchMass=2,MaxLaunchMass=200,launchMass=200;}

// ---- doors, access, owners, suits
public sealed partial class Door {
    public enum ControlState {Auto,Opened,Locked}
    public bool isSealed,allowAutoControl=true;public ControlState CurrentState,RequestedState;
    public void QueueStateChange(ControlState s){RequestedState=RequestedState!=s?s:CurrentState;Did.It("door "+RequestedState);}
}
public sealed class Rotatable:KMonoBehaviour {public Orientation to;public Orientation GetOrientation(){return to;}}
public interface IAssignableIdentity {string GetProperName();}
public sealed class MinionAssignablesProxy:KMonoBehaviour,IAssignableIdentity {public GameObject target;public GameObject GetTargetGameObject(){return target;}}
public sealed class AssignmentGroup:IAssignableIdentity {public string id;public string GetProperName(){return id;}}
public sealed class AssignmentManager {public Dictionary<string,AssignmentGroup> assignment_groups=new Dictionary<string,AssignmentGroup>{{"public",new AssignmentGroup{id="public"}}};}
public static class RoomConstraints {public sealed class Constraint {public string name;public Func<KPrefabID,bool> building_criteria;}}
public sealed partial class RoomProber {public Room GetRoomOfGameObject(GameObject go){return null;}}
public sealed class AccessControl:KMonoBehaviour {
    public enum Permission {Both,GoLeft,GoRight,Neither}
    public bool controlEnabled=true;
    static string Who(MinionAssignablesProxy p){return p.target.GetComponent<KSelectable>().shown;}
    readonly Dictionary<string,Permission> saved=new Dictionary<string,Permission>(),usual=new Dictionary<string,Permission>();
    static Permission Of(Dictionary<string,Permission> d,string k){Permission p;return d.TryGetValue(k,out p)?p:Permission.Both;}
    public Permission GetDefaultPermission(Tag t){return Of(usual,t.Name);}
    public bool IsDefaultPermission(MinionAssignablesProxy m){return !saved.ContainsKey(Who(m));}public bool IsDefaultPermission(Tag t){return !saved.ContainsKey(t.Name);}
    public Permission GetSetPermission(MinionAssignablesProxy m){return Of(saved,Who(m));}public Permission GetSetPermission(Tag t){return Of(saved,t.Name);}
    public void SetDefaultPermission(Tag t,Permission p){usual[t.Name]=p;Did.It("default "+t.Name+" "+p);}
    public void SetPermission(MinionAssignablesProxy m,Permission p){saved[Who(m)]=p;Did.It("access "+Who(m)+" "+p);}
    public void SetPermission(Tag t,Permission p){saved[t.Name]=p;Did.It("access "+t.Name+" "+p);}
    public void ClearPermission(MinionAssignablesProxy m){saved.Remove(Who(m));Did.It("access "+Who(m)+" default");}
    public void ClearPermission(Tag t,Tag g){}
}
public sealed class Assignable:KMonoBehaviour {
    public bool canBePublic,CanBeAssigned=true;public IAssignableIdentity assignee;
    public bool CanAssignTo(IAssignableIdentity i){return true;}
    public void Assign(IAssignableIdentity i){assignee=i;Did.It("assign "+(i is MinionAssignablesProxy?((MinionAssignablesProxy)i).target.GetComponent<KSelectable>().shown:i.GetProperName()));}
    public void Unassign(){assignee=null;Did.It("unassign");}
}
public sealed class AssignmentGroupController:KMonoBehaviour {public bool CheckMinionIsMember(MinionAssignablesProxy p){return false;}public void SetMember(MinionAssignablesProxy p,bool on){}}
public sealed class SuitLocker:KMonoBehaviour {
    public sealed class Flag {public bool now;public bool Get(States s){return now;}}
    public sealed class Machine {public Flag isWaitingForSuit=new Flag();}
    public sealed class States {public Machine sm=new Machine();}
    public States smi=new States();public KPrefabID stored;
    public KPrefabID GetStoredOutfit(){return stored;}
    public void ConfigRequestSuit(){smi.sm.isWaitingForSuit.now=true;Did.It("suit wanted");}
    public void ConfigNoSuit(){smi.sm.isWaitingForSuit.now=false;Did.It("no suit");}
}
public sealed class SuitMarker:KMonoBehaviour {bool OnlyTraverseIfUnequipAvailable=false;void OnEnableTraverseIfUnequipAvailable(){OnlyTraverseIfUnequipAvailable=true;}void OnDisableTraverseIfUnequipAvailable(){OnlyTraverseIfUnequipAvailable=false;}}

// ---- production
public sealed class ComplexRecipe {
    public sealed class RecipeElement {public Tag material;public float amount;}
    public string id,shown,recipeCategoryID,requiredTech;public RecipeElement[] ingredients,results;public float time=40;public int consumedHEP,producedHEP;public bool RequiresAllIngredientsDiscovered,locked;
    public string GetUIName(bool b){return shown;}public bool RequiresTechUnlock(){return requiredTech!=null;}public bool IsRequiredTechOrPOIUnlocked(){return !locked;}
}
public sealed class ComplexFabricator:KMonoBehaviour {
    public static int MAX_QUEUE_SIZE=99,QUEUE_INFINITE=-1;
    public ComplexRecipe CurrentWorkingOrder;public float OrderProgress;public bool enabled=true,ForbidMutantSeeds;public ComplexRecipe[] list=new ComplexRecipe[0];
    readonly Dictionary<string,int> queue=new Dictionary<string,int>();
    public ComplexRecipe[] GetRecipes(){return list;}
    public int GetRecipeQueueCount(ComplexRecipe r){int n;return queue.TryGetValue(r.id,out n)?n:0;}
    public void SetRecipeQueueCount(ComplexRecipe r,int n){queue[r.id]=n;Did.It("recipe "+r.id+" "+n);}
    bool HasRecipiesWithSeeds(){return false;}
}
public static class SpiceGrinder {public sealed class StatesInstance {public bool AllowMutantSeeds;public void ToggleMutantSeedFetches(bool b){}}}
public static class FishFeeder {public sealed class Instance {public bool ForbidMutantSeeds;}}
public interface IConfigurableConsumerOption {Tag GetID();string GetName();}
public interface IConfigurableConsumer {IConfigurableConsumerOption[] GetSettingOptions();IConfigurableConsumerOption GetSelectedOption();void SetSelectedOption(IConfigurableConsumerOption o);}
public sealed class FetchChore {}
public class SingleEntityReceptacle:KMonoBehaviour {
    public enum ReceptacleDirection {Top,Side,Bottom}
    public bool enabled=true,autoReplaceEntity;public Rotatable rotatable;public ReceptacleDirection Direction;public GameObject Occupant;public FetchChore GetActiveRequest;
    public Tag requestedEntityTag,requestedEntityAdditionalFilterTag;public Tag[] possibleDepositObjectTags=new Tag[0];
    public bool IsValidEntity(GameObject go){return true;}
    public void CreateOrder(Tag t,Tag more){requestedEntityTag=t;GetActiveRequest=new FetchChore();Did.It("order "+t.Name);}
    public void CancelActiveRequest(){GetActiveRequest=null;Did.It("order cancelled");}
}
public sealed class PlantablePlot:SingleEntityReceptacle {public bool room=true,ValidPlant;public void SetPreview(Tag t,bool solid){ValidPlant=room && t.IsValid;Did.It("preview "+t.Name);}}
public sealed class EggIncubator:SingleEntityReceptacle {}
public sealed class SpecialCargoBayClusterReceptacle:SingleEntityReceptacle {}
public interface IHasSortOrder {}
public interface IReceptacleDirection {SingleEntityReceptacle.ReceptacleDirection Direction{get;}}
public sealed class PlantableSeed:KMonoBehaviour,IHasSortOrder,IReceptacleDirection {public Tag PlantID;public SingleEntityReceptacle.ReceptacleDirection Direction{get{return SingleEntityReceptacle.ReceptacleDirection.Top;}}}
public sealed class SeedProducer:KMonoBehaviour {public struct SeedInfo {public string seedId;}public SeedInfo seedInfo;}
public sealed class PlantSubSpeciesCatalog {
    public struct SubSpeciesInfo {public Tag ID;public string more;public string GetNameWithMutations(string s,bool a,bool b){return s+(more==null?"":" ("+(a?more:"Unidentified")+")");}public string GetMutationsNames(){return more;}}
    public static readonly PlantSubSpeciesCatalog Instance=new PlantSubSpeciesCatalog();
    public List<Tag> GetAllDiscoveredSpecies(){return new List<Tag>();}public List<SubSpeciesInfo> GetAllSubSpeciesForSpecies(Tag t){return new List<SubSpeciesInfo>();}public bool IsSubSpeciesIdentified(Tag t){return true;}
}
public static partial class Assets {
    public static readonly List<GameObject> Seeds=new List<GameObject>();
    public static List<GameObject> GetPrefabsWithTag(Tag t){return Seeds.Where(s=>s.HasTag(t)).ToList();}
}

// ---- choices
public static class GeneticAnalysisStation {public sealed class StatesInstance {public bool GetSeedForbidden(Tag t){return false;}public void SetSeedForbidden(Tag t,bool b){}}}
public sealed class CreatureLure:KMonoBehaviour {public List<Tag> baitTypes=new List<Tag>();public Tag activeBaitSetting;public void ChangeBaitSetting(Tag t){}}
public interface IMissileSelectionInterface {List<Tag> GetValidAmmunitionTags();bool AmmunitionIsAllowed(Tag t);void ChangeAmmunition(Tag t,bool on);void OnRowToggleClick();}
public static class MissileLauncherConfig {public static List<Tag> CosmicBlastShotTypes=new List<Tag>();}
public sealed class GameplayEventInstance {}
public sealed class GameplayEventManager {public static GameplayEventManager Instance=new GameplayEventManager();public GameplayEventInstance GetGameplayEventInstance(HashedString id,int world=-1){return null;}}
public sealed class Studyable:KMonoBehaviour {public bool Studied;}
public sealed class Geyser:KMonoBehaviour {}
public static class GeoTuner {public sealed class Instance {
    Geyser now,next;
    public Geyser GetFutureGeyser(){return next;}public Geyser GetAssignedGeyser(){return now;}public void AssignFutureGeyser(Geyser g){next=g;Did.It("geyser "+(g?g.gameObject.GetComponent<KSelectable>().shown:"none"));}
}}
public sealed class RemoteWorkerDock:KMonoBehaviour {}
public sealed class RemoteWorkTerminal:KMonoBehaviour {public RemoteWorkerDock FutureDock;}
public interface ICheckboxControl {string CheckboxTooltip{get;}bool GetCheckboxValue();void SetCheckboxValue(bool v);}
public static class FixedCapturePoint {public abstract class AutoWrangleCapture:ICheckboxControl {public string CheckboxTooltip{get{return "";}}public bool GetCheckboxValue(){return false;}public void SetCheckboxValue(bool v){}}}
public static class ClusterTelescope {public abstract class Instance:ICheckboxControl {public string CheckboxTooltip{get{return "";}}public bool GetCheckboxValue(){return false;}public void SetCheckboxValue(bool v){}}}

// ---- rockets
public struct AxialI {
    public static readonly AxialI INVALID=new AxialI(-1000,-1000);
    public readonly int R,Q;public AxialI(int r,int q){R=r;Q=q;}
    public static bool operator==(AxialI a,AxialI b){return a.R==b.R && a.Q==b.Q;}
    public static bool operator!=(AxialI a,AxialI b){return !(a==b);}
    public override bool Equals(object o){return o is AxialI && (AxialI)o==this;}
    public override int GetHashCode(){return R*1000+Q;}
}
public enum EntityLayer {Asteroid}
public partial class ClusterGridEntity {public AxialI Location;}
public class ClusterDestinationSelector:KMonoBehaviour {
    public bool assignable=true;public EntityLayer requiredEntityLayer;AxialI to=new AxialI(0,0);
    public AxialI GetDestination(){return to;}public bool IsAtDestination(){return to==new AxialI(0,0);}
    public void SetDestination(AxialI a){to=a;Did.It("destination q"+a.Q+" r"+a.R);}
}
public sealed class EntityClusterDestinationSelector:ClusterDestinationSelector {}
public sealed class RocketClusterDestinationSelector:ClusterDestinationSelector {public bool Repeat;public LaunchPad GetDestinationPad(){return null;}public void SetDestinationPad(LaunchPad p){}}
public sealed class ClusterGrid {
    public static readonly ClusterGrid Instance=new ClusterGrid();
    public Dictionary<AxialI,List<ClusterGridEntity>> cellContents=new Dictionary<AxialI,List<ClusterGridEntity>>();
    public bool IsValidCell(AxialI a){return cellContents.ContainsKey(a);}
    public List<ClusterGridEntity> GetVisibleEntitiesAtCell(AxialI a){return cellContents[a];}
    public ClusterGridEntity GetVisibleEntityOfLayerAtCell(AxialI a,EntityLayer l){return cellContents[a].FirstOrDefault();}
    public List<AxialI> GetPath(AxialI a,AxialI b,ClusterDestinationSelector s){return b.Q>5?null:new List<AxialI>();}          // no path through the fog
}
public sealed class Ref<T> {public T Get(){return default(T);}}
public sealed class CraftModuleInterface:KMonoBehaviour {
    public IList<Ref<RocketModuleCluster>> ClusterModules=new List<Ref<RocketModuleCluster>>();
    public PassengerRocketModule GetPassengerModule(){return null;}public RocketClusterDestinationSelector GetClusterDestinationSelector(){return null;}
}
public sealed class RocketModuleCluster:KMonoBehaviour {public CraftModuleInterface CraftInterface;}
public sealed class RoboPilotModule:KMonoBehaviour {}
public sealed class Tuple<A,B> {public A first;public B second;}
public sealed class PassengerRocketModule:KMonoBehaviour {
    public enum RequestCrewState {Release,Request}
    public RequestCrewState PassengersRequested;public void RequestCrewBoard(RequestCrewState s){}public int GetCrewCount(){return 0;}public Tuple<int,int> GetCrewBoardedFraction(){return null;}
}
public sealed class Clustercraft:KMonoBehaviour {
    public enum CraftStatus {Grounded,Launching}
    public enum PadLandingStatus {CanLandImmediately,CanNeverLand}
    public string Name="";public CraftStatus Status;public CraftModuleInterface ModuleInterface;public PadLandingStatus CanLandAtPad(LaunchPad p,out string why){why="";return PadLandingStatus.CanLandImmediately;}
}
public sealed class LaunchPad:KMonoBehaviour {public static List<LaunchPad> GetLaunchPadsForDestination(AxialI a){return new List<LaunchPad>();}}
public sealed class RocketControlStation:KMonoBehaviour {
    public sealed class Machine {public bool IsInFlight(StatesInstance s){return false;}public bool IsLaunching(StatesInstance s){return false;}}
    public sealed class StatesInstance {public Machine sm=new Machine();}
    public bool RestrictWhenGrounded;public bool IsLogicInputConnected(){return false;}
}
public static class RocketUsageRestriction {public sealed class StatesInstance {public bool isControlled=true;void OnChange(){isControlled=!isControlled;}}}
public interface IEmptyableCargo {bool CanAutoDeploy{get;}bool AutoDeploy{get;set;}bool ChooseDuplicant{get;}bool ModuleDeployed{get;}MinionIdentity ChosenDuplicant{get;set;}bool CanTargetClusterGridEntities{get;}}
public static class ClusterCometDetector {public sealed class Instance {
    public enum ClusterCometDetectorState {MeteorShower,BallisticObject,Rocket}
    public ClusterCometDetectorState GetDetectorState(){return 0;}public Clustercraft GetClustercraftTarget(){return null;}public void SetDetectorState(ClusterCometDetectorState s){}public void SetClustercraftTarget(Clustercraft c){}
}}
public static class CometDetector {public sealed class Instance {public LaunchConditionManager GetTargetCraft(){return null;}public void SetTargetCraft(LaunchConditionManager m){}}}

// ---- menu, looks
public sealed class BuildingEnabledButton:KMonoBehaviour {public bool IsEnabled=true;int ToggleIdx=7;void OnMenuToggle(){GetComponent<Toggleable>().Flip(ToggleIdx);Did.It("enable switch");}}
public sealed class ConnectionManager:KMonoBehaviour {public bool showButton,IsConnected,WaitingForToggle;void OnMenuToggle(){}}
public sealed class AutoDisinfectable:KMonoBehaviour {bool enableAutoDisinfect=true;void EnableAutoDisinfect(){enableAutoDisinfect=true;}void DisableAutoDisinfect(){enableAutoDisinfect=false;Did.It("no disinfecting");}}
public sealed class Repairable:KMonoBehaviour {
    public sealed class Machine {public object forbidden=new object();}
    public sealed class SMInstance {public Machine sm=new Machine();public object now=new object();public object GetCurrentState(){return now;}}
    public void CancelRepair(){}void AllowRepair(){}
}
public static class WorkableReactable {public enum AllowedDirection {Any,Left,Right}}
public sealed class DirectionControl:KMonoBehaviour {public WorkableReactable.AllowedDirection allowedDirection;void SetAllowedDirection(WorkableReactable.AllowedDirection d){allowedDirection=d;Did.It("walk "+d);}}
public sealed class RoomTracker:KMonoBehaviour {public bool IsInCorrectRoom(){return false;}}
public sealed class Tinkerable:KMonoBehaviour {RoomTracker roomTracker=null;bool userMenuAllowed=true;public string addedEffect;void OnClickToggleTinker(){userMenuAllowed=!userMenuAllowed;roomTracker=null;}}
public sealed class LightColorMenu:KMonoBehaviour {public struct LightColor {public string name;}public LightColor[] lightColors;int currentColor=0;void SetColor(int i){currentColor=i;}}
public sealed class Artable:KMonoBehaviour {public bool allowUserSelection;public string CurrentStage;public void SetDefault(){}public void SetUserChosenTargetState(string s){}}
public sealed class ResourceSet<T> {public readonly Dictionary<string,T> all=new Dictionary<string,T>();public T Get(string id){return TryGet(id);}public T TryGet(string id){T t;return all.TryGetValue(id,out t)?t:default(T);}public T TryGet(HashedString id){return TryGet(id.ToString());}}
namespace Database {
    public class PermitResource {public string Name,Id;public bool IsUnlocked(){return true;}}
    public sealed class StatusItemOfArt {public int StatusType;}
    public sealed class ArtableStage:PermitResource {public string id;public StatusItemOfArt statusItem;}
    public sealed class ArtableStages {public List<ArtableStage> GetPrefabStages(Tag t){return new List<ArtableStage>();}}
    public sealed class MonumentPartResource:PermitResource {public string State;}
    public sealed class MonumentParts {public List<MonumentPartResource> GetParts(int part){return new List<MonumentPartResource>();}}
    public sealed class BuildingFacadeResource:PermitResource {}
    public sealed class TechOf {public bool done;public bool ArePrerequisitesComplete(){return done;}}
    public sealed class Techs {public readonly TechOf one=new TechOf{done=true};public TechOf Get(string id){return one;}}
    public sealed class GameplayEvent {public HashedString IdHash;}
    public sealed class GameplayEvents {public GameplayEvent LargeImpactor=new GameplayEvent();}
}
public sealed partial class Db {
    public ResourceSet<Klei.AI.Effect> effects=new ResourceSet<Klei.AI.Effect>();public ResourceSet<Database.PermitResource> Permits=new ResourceSet<Database.PermitResource>();
    public Database.Techs Techs=new Database.Techs();public Database.GameplayEvents GameplayEvents=new Database.GameplayEvents();
    public static Database.ArtableStages GetArtableStages(){return new Database.ArtableStages();}
    public static Database.MonumentParts GetMonumentParts(){return new Database.MonumentParts();}
    public static ResourceSet<Database.BuildingFacadeResource> GetBuildingFacades(){return new ResourceSet<Database.BuildingFacadeResource>();}
}
public sealed class MonumentPart:KMonoBehaviour {public int part;string chosenState="";public void SetState(string s){chosenState=s;}}
public sealed class BuildingFacade:KMonoBehaviour {public bool IsOriginal=true;public string CurrentFacade;public void ApplyDefaultFacade(bool b){}public void ApplyBuildingFacade(Database.BuildingFacadeResource r,bool b){}}
public sealed class PixelPack:KMonoBehaviour {
    public struct ColorPair {public Color activeColor,standbyColor;}
    public List<ColorPair> colorSettings=new List<ColorPair>{new ColorPair{activeColor=new Color(1,0,0),standbyColor=new Color(0,0,0)}};
    public void UpdateColors(){Did.It("colors "+String.Join(" ",colorSettings.Select(c=>c.activeColor.r+c.activeColor.g*10+c.activeColor.b*100+"/"+(c.standbyColor.r+c.standbyColor.g*10+c.standbyColor.b*100)).ToArray()));}
}
public class SideScreenContent:KMonoBehaviour {}
public sealed class PixelPackSideScreen:SideScreenContent {List<Color> colorSwatch=new List<Color>{new Color(0,0,0),new Color(1,0,0),new Color(0,1,0),new Color(0,0,0)};}
public sealed class DetailsScreen {
    public sealed class SideScreenRef {public SideScreenContent screenPrefab;}
    public static readonly DetailsScreen Instance=new DetailsScreen();
    List<SideScreenRef> sideScreens=new List<SideScreenRef>{new SideScreenRef{screenPrefab=new SideScreenContent()},new SideScreenRef{screenPrefab=new PixelPackSideScreen()}};
}

// ---- more of the shared classes
public sealed partial class WorldContainer {
    public readonly Dictionary<string,float> stock=new Dictionary<string,float>();
    public float GetAmount(Tag t,bool related){float v;return stock.TryGetValue(t.Name,out v)?v:0;}
    public int GetCountWithAdditionalTag(Tag t,Tag more){return 0;}
}
public static partial class DlcManager {public static bool FeaturePlantMutationsEnabled(){return false;}}
public static partial class GameUtil {
    public enum TimeSlice {None}
    public static LocString GetCurrentMassUnit(bool small){return new LocString{text=small?"g":"kg"};}
    public static string GetFormattedByTag(Tag t,float v,TimeSlice s){return v+" kg";}
}
public sealed partial class Game {public AssignmentManager assignmentManager=new AssignmentManager();public static bool IsDlcActiveForCurrentSave(string id){return id=="EXPANSION1_ID";}}
public static partial class GameTags {
    public static readonly Tag Void=new Tag("Void"),Robot=new Tag("Robot"),NotRoomAssignable=new Tag("NotRoomAssignable"),DeadReactor=new Tag("DeadReactor");
    public static class Minions {public static class Models {public static readonly Tag Standard=new Tag("Standard"),Bionic=new Tag("Bionic");}}
    public static class Robots {public static class Models {public static readonly Tag FetchDrone=new Tag("FetchDrone"),ScoutRover=new Tag("ScoutRover"),MorbRover=new Tag("MorbRover");}}
}
public static partial class Components {
    public sealed class CmpsByWorld<T> {public List<T> Items=new List<T>();public List<T> GetItems(int world){return Items;}}
    public static readonly Cmps<MinionAssignablesProxy> MinionAssignablesProxy=new Cmps<MinionAssignablesProxy>();
    public static readonly Cmps<LogicBroadcaster> LogicBroadcasters=new Cmps<LogicBroadcaster>();
    public static readonly Cmps<Clustercraft> Clustercrafts=new Cmps<Clustercraft>();
    public static readonly CmpsByWorld<GeoTuner.Instance> GeoTuners=new CmpsByWorld<GeoTuner.Instance>();
    public static readonly CmpsByWorld<Geyser> Geysers=new CmpsByWorld<Geyser>();
    public static readonly CmpsByWorld<RemoteWorkerDock> RemoteWorkerDocks=new CmpsByWorld<RemoteWorkerDock>();
}
public sealed partial class BuildingDef {public List<string> AvailableFacades=new List<string>();}

// One building with each kind of control, in the revealed part, and a storage bin in the fog.
public static partial class Program {
    static ComplexRecipe Recipe(string id,string name,string from,string to,string tech=null,bool locked=false){
        return new ComplexRecipe{id=id,shown="<link=\"X\">"+name+"</link>",recipeCategoryID=name,requiredTech=tech,locked=locked,ingredients=new[]{new ComplexRecipe.RecipeElement{material=from,amount=100}},
            results=new[]{new ComplexRecipe.RecipeElement{material=to,amount=50}}};
    }
    static GameObject Bin(string name,int x){
        var g=Build("StorageLocker",name,x,40,1,1,false,null);
        g.Add(new Storage{storageFilters={"Metal","BuildableRaw","RefinedMetal"}});g.Add(new TreeFilterable{ForbiddenTags={"SandStone"}}).AcceptedTags.Add("Cuprite");
        g.Add(new StorageLocker());g.Add(new UserNameable());
        return g;
    }
    static void Panels(){
        var known=DiscoveredResources.Instance.Known;
        known["Metal"]=new HashSet<Tag>{"Cuprite","IronOre"};known["BuildableRaw"]=new HashSet<Tag>{"SandStone","Granite"};known["Seed"]=new HashSet<Tag>{"BasicPlantSeed","OtherSeed"};
        Func<string,int,GameObject> build=(name,x)=>Build(name.Replace(" ",""),name,x,42,1,1,false,null);
        Bin("Storage Bin",1);Bin("Hidden Bin",40);
        build("Valve",1).Add(new Valve());build("Fast Valve",2).Add(new Valve{instant=true});
        var door=build("Door",3);door.Add(new Door());door.Add(new AccessControl());door.Add(new Rotatable{to=Orientation.R90});
        build("Thermo Sensor",4).Add(new LogicTemperatureSensor());
        build("Smart Battery",5).Add(new BatterySmart());
        build("Timer",6).Add(new LogicTimerSensor());
        build("Switch",7).Add(new LogicSwitch());
        var wired=build("Wired Switch",8);wired.Add(new LogicSwitch());wired.Add(new OperationalControlledSwitch{wired=true});
        build("Refinery",9).Add(new ComplexFabricator{list=new[]{Recipe("a","Copper","Cuprite","Copper"),Recipe("b","Copper","SandStone","Copper"),Recipe("c","Copper","Unknownium","Copper"),
            Recipe("d","Iron","IronOre","Iron"),Recipe("e","Steel","IronOre","Steel","Smelting",true)}});
        build("Bed",10).Add(new Assignable());build("Public Bed",11).Add(new Assignable{canBePublic=true});
        build("Farm Tile",12).Add(new PlantablePlot{possibleDepositObjectTags=new Tag[]{"Seed"}});
        build("Small Farm Tile",13).Add(new PlantablePlot{possibleDepositObjectTags=new Tag[]{"Seed"},room=false});
        build("Full Farm Tile",14).Add(new PlantablePlot{possibleDepositObjectTags=new Tag[]{"Seed"},Occupant=new GameObject()});
        var wheel=build("Manual Generator",15);wheel.Add(new ManualGenerator());wheel.Add(new Toggleable());wheel.Add(new BuildingEnabledButton());wheel.Add(new AutoDisinfectable());
        build("Redirector",16).Add(new HighEnergyParticleRedirector());
        build("Notifier",17).Add(new LogicAlarm());
        build("Counter",18).Add(new LogicCounter());
        var filter=build("Gas Filter",19);filter.Add(new Filterable());filter.Add(new ElementFilter());
        var broken=build("Broken Filter",20);broken.Add(new Filterable{fails=true});broken.Add(new ElementFilter());broken.Add(new ManualDeliveryKG());
        var launcher=build("Launcher",21);launcher.Add(new RailGun());launcher.Add(new ClusterDestinationSelector());
        build("Suit Dock",22).Add(new SuitLocker());
        build("Pixel Pack",23).Add(new PixelPack());
        build("Geotuner",24).machines.Add(new GeoTuner.Instance());
        build("Ribbon Reader",25).Add(new LogicRibbonReader());
        var half=build("Broken Reader",28);half.Add(new UserNameable());half.Add(new LogicRibbonReader{fails=true});half.Add(new LogicAlarm());
        build("Critter Sensor",26).Add(new LogicCritterCountSensor());
        build("Loose Switch",27).machines.Add(new Repairable.SMInstance());UnityEngine.Object.World.Last().Add(new Repairable());
        foreach(var id in new[]{"BasicPlant","OtherPlant"}){
            var seed=new GameObject{prefab=true};seed.Add(new KPrefabID{id=id+"Seed",tags={"Seed"}});seed.Add(new KSelectable{shown=id+" Seed"});seed.Add(new PlantableSeed{PlantID=id});
            Assets.Seeds.Add(seed);
        }
        known["Seed"].Clear();known["Seed"].UnionWith(new Tag[]{"BasicPlantSeed","OtherPlantSeed"});
        ClusterManager.Instance.GetStartWorld().stock["BasicPlantSeed"]=3;
        foreach(var x in new[]{4,40}){
            var g=Thing("Geyser",x==4?"Steam Vent":"Secret Vent",x,46,Box(1,1));g.Add(new Geyser());g.Add(new Studyable{Studied=true});Components.Geysers.Items.Add(g.GetComponent<Geyser>());
        }
        foreach(var m in Components.LiveMinionIdentities.Items)Components.MinionAssignablesProxy.Items.Add(new GameObject{prefab=true}.Add(new MinionAssignablesProxy{target=m.gameObject}));
        for(int q=0;q<8;q++)ClusterGrid.Instance.cellContents[new AxialI(1,q)]=new List<ClusterGridEntity>();
        foreach(int q in new[]{2,7}){
            var e=new GameObject{prefab=true};e.Add(new KSelectable{shown="Planetoid "+q});ClusterGrid.Instance.cellContents[new AxialI(1,q)].Add(e.Add(new ClusterGridEntity{Location=new AxialI(1,q)}));
        }
    }
    static BenchRun.Configurator settings;
    // panels builds them, keys gives their keys by name, did what was called since the last time. get_configure|... and configure|... are calls
    static bool Configured(BenchRun.Worlds worlds,string q){
        if(q=="panels"){Panels();settings=new BenchRun.Configurator(worlds);return true;}
        if(q=="keys")Console.WriteLine(JsonConvert.SerializeObject(UnityEngine.Object.World.GroupBy(g=>g.GetComponent<KSelectable>().shown).Where(g=>g.Key!="").ToDictionary(g=>g.Key,g=>"o"+g.First().GetInstanceID())));
        else if(q=="did"){Console.WriteLine(JsonConvert.SerializeObject(Did.All));Did.All.Clear();}
        else if(q.StartsWith("gone=")){UnityEngine.Object.World.RemoveAll(g=>g.GetComponent<KSelectable>().shown==q.Substring(5));return true;}
        else if(q.StartsWith("get_configure|") || q.StartsWith("configure|")){
            Watch.On=true;
            string text=settings.Read(("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
        }else return false;
        return true;
    }
}
