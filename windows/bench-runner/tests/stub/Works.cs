// More stand-ins, for the actions, rockets and looks of game/Controls.cs and Actions.cs, for copying, and for game/NotifierWatch.cs. Written for the tests,
// not taken from the game. As in Panels.cs, whatever changes something writes a line to Did.
using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// ---- the menu of an object
public static class KIconButtonMenu {public sealed class ButtonInfo {public string text,tooltipText;public bool isInteractable=true;public System.Action onClick;}}
public sealed class UserMenu {
    List<KeyValuePair<KIconButtonMenu.ButtonInfo,float>> buttons=new List<KeyValuePair<KIconButtonMenu.ButtonInfo,float>>();
    public void AddButton(KIconButtonMenu.ButtonInfo b){buttons.Add(new KeyValuePair<KIconButtonMenu.ButtonInfo,float>(b,1));}
    public int Count{get{return buttons.Count;}}
}
public sealed partial class Game {public UserMenu userMenu=new UserMenu();}
public static class Menued {
    public static void Button(string text,string tip,System.Action click,bool free=true){
        Game.Instance.userMenu.AddButton(new KIconButtonMenu.ButtonInfo{text=text,tooltipText=tip,isInteractable=free,onClick=()=>{Did.It(text);if(click!=null)click();}});
    }
}
// Offers one order, and while that is open, to take it back. "": the button never changes. null: it is just gone.
public abstract class Ordered:Workable {
    bool now;public bool free=true,fails;public string why;
    public bool asked{get{return now;}set{bool before=now;now=value;Changed(before);}}
    protected virtual void Changed(bool before){}
    protected void Offer(string make,string back,string tip){
        if(fails)throw new InvalidOperationException();
        if(!asked)Menued.Button(make,why??tip,()=>{if(back!="")asked=true;},free);
        else if(back!=null)Menued.Button(back,"Take <b>back</b>\n the order",()=>asked=false,free);
    }
}
public sealed class DropAllWorkable:Ordered {Chore _chore;protected override void Changed(bool before){_chore=asked?_chore??new Chore():null;}void OnRefreshUserMenu(object o){Offer("Empty Storage","Cancel Empty","Drop <link=\"X\">everything</link>\n that is stored");}}
public sealed class CargoBay:Ordered {void OnRefreshUserMenu(object o){Offer("Empty Storage","","Drop it");}}
public sealed class CargoBayCluster:Ordered {void OnRefreshUserMenu(object o){Offer("Empty Storage","","Drop it");}}
public class Emptying {
    public sealed class Machine {public object earlyEmpty=1,earlyWaitingForEmpty=2,fullWaitingForEmpty=3,earlyclean=4,earlyWaitingForClean=5,fullWaitingForClean=6;}
    public Machine sm=new Machine();public object now;public bool IsInsideState(object s){return now==s;}
}
public sealed class Desalinator:Ordered {public Emptying smi=new Emptying();protected override void Changed(bool before){smi.now=asked?smi.sm.earlyWaitingForEmpty:null;}void OnRefreshUserMenu(object o){Offer("Empty Desalinator",null,"Remove the salt");}}
public sealed class Toilet:Ordered {public Emptying smi=new Emptying();protected override void Changed(bool before){smi.now=asked?smi.sm.earlyWaitingForClean:null;}void OnRefreshUserMenu(object o){Offer("Clean Toilet",null,"Clean it now");}}
public sealed class Dumpable:Ordered {Chore chore;protected override void Changed(bool before){chore=asked?chore??new Chore():null;}void OnRefreshUserMenu(object o){Offer("Empty","Cancel Empty","Pour it out");}}
public sealed class Compostable:Ordered {void OnRefreshUserMenu(object o){Offer("Compost","","Mark for compost");}}
public sealed class Carvable:Ordered {Chore chore;protected override void Changed(bool before){chore=asked?chore??new Chore():null;}string buttonLabel="Carve";void OnRefreshUserMenu(object o){Offer("Carve","Cancel Carve","Carve it");}}
public sealed class Capturable:Ordered {public void MarkForCapture(bool on){asked=on;}Chore chore;protected override void Changed(bool before){chore=asked?chore??new Chore():null;}void OnRefreshUserMenu(object o){Offer("Wrangle","Cancel Wrangle","Capture it");}}
// Mod.cs calls Targeted after every change
public sealed class FactionAlignment:Ordered {public void SetPlayerTargeted(bool on){asked=on;}public bool IsPlayerTargeted(){return asked;}protected override void Changed(bool before){BenchRun.Identity.Targeted(this,before);BenchRun.Endings.Spared(this,before);}void OnRefreshUserMenu(object o){Offer("Attack","Cancel Attack","Attack it");}}
public static class HiveHarvestMonitor {public sealed class Instance {bool auto=true;public void OnRefreshUserMenu(){Menued.Button(auto?"Cancel Autoharvest":"Enable Autoharvest","",()=>auto=!auto);}}}

// ---- side buttons
public interface ISidescreenButtonControl {string SidescreenButtonText{get;}string SidescreenButtonTooltip{get;}bool SidescreenEnabled();bool SidescreenButtonInteractable();void OnSidescreenButtonPressed();}
public abstract class SideButton:KMonoBehaviour,ISidescreenButtonControl {
    public string text="",tip="";public bool there=true,free=true;
    public string SidescreenButtonText{get{return text;}}public string SidescreenButtonTooltip{get{return tip;}}
    public bool SidescreenEnabled(){return there;}public bool SidescreenButtonInteractable(){return free;}
    public virtual void OnSidescreenButtonPressed(){Did.It("press "+text);}
}
public sealed class SidescreenViewObjectButton:SideButton {}
public sealed class SetLocker:SideButton {public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();chore=chore==null?new Chore():null;text=chore==null?"Rummage":"Cancel Rummage";}Chore chore;public void Done(){chore.isComplete=true;}}
public sealed class CryoTank:SideButton {public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();there=false;chore=new Chore();}Chore chore;public void Done(){chore=null;}}
public sealed class FailingButton:SideButton {public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();throw new InvalidOperationException();}}
public static class ClusterMapMeteorShower {public sealed class Instance:SideButton {}}
public static class GravitasLocker {public sealed class Def {public string SideScreen_OpenButtonText="Open",SideScreen_CloseButtonText="Close";}
    public sealed class Instance:SideButton {public Def def=new Def();public bool IsOpen,WorkOrderGiven;public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();WorkOrderGiven=!WorkOrderGiven;}}}
public static class TemporalTearOpener {public sealed class Instance:SideButton {void FireTemporalTearOpener(Instance smi){Did.It("fire "+ReferenceEquals(smi,this));}}}
public sealed class GeothermalController:KMonoBehaviour {
    public enum ProgressState {NOT_STARTED,FETCHING_STEEL,RECONNECTING_PIPES,NOTIFY_REPAIRED,REPAIRED,AT_CAPACITY,COMPLETE}
    public ProgressState State;
    public sealed class StatesInstance:SideButton {public GeothermalController master;public bool starts;public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();if(starts){bool on=master.State==ProgressState.NOT_STARTED;master.State=on?ProgressState.FETCHING_STEEL:ProgressState.NOT_STARTED;text=on?"Cancel Start":"Start";}}}
}

// ---- side screens with buttons of their own
public sealed class GeneShuffler:KMonoBehaviour {
    public bool WorkComplete,IsConsumed,RechargeRequested;
    public void SetWorkTime(float t){WorkComplete=false;IsConsumed=true;Did.It("work time "+t);}
    public void RequestRecharge(bool v){RechargeRequested=v;Did.It("recharge "+v);}
}
public sealed class WarpPortal:KMonoBehaviour {
    public bool ReadyToWarp=true,IsWorking;
    public void StartWarpSequence(){ReadyToWarp=false;IsWorking=true;Did.It("warp");}
    public void CancelAssignment(){ReadyToWarp=IsWorking=false;Did.It("no warp");}
}
public interface IDispenser {Tag SelectedItem();bool HasOpenChore();void OnOrderDispense();void OnCancelDispense();}
public sealed class ObjectDispenser:KMonoBehaviour,IDispenser {
    bool open;
    public Tag SelectedItem(){return "Cuprite";}public bool HasOpenChore(){return open;}
    public void OnOrderDispense(){open=true;Did.It("dispense");}public void OnCancelDispense(){open=false;Did.It("no dispense");}
}

// ---- copying: what the game's tool does, for the settings that the stand-ins have
public sealed class CopyBuildingSettings:KMonoBehaviour {
    public Tag copyGroupTag;public bool fails;
    public static ObjectLayer ResolveLayer(GameObject go){var b=go.GetComponent<BuildingComplete>();return b?b.Def.ObjectLayer:ObjectLayer.Building;}
    public static KPrefabID ResolveTarget(ObjectLayer layer,int cell){
        var at=UnityEngine.Object.World.FirstOrDefault(g=>g.parts.OfType<BuildingComplete>().Any(b=>b.Def.ObjectLayer==layer) && g.Cells().Contains(cell));
        return at?at.GetComponent<KPrefabID>():null;
    }
    public static bool ApplyCopy(KPrefabID to,GameObject from,KPrefabID id,CopyBuildingSettings set){
        var mine=to.GetComponent<CopyBuildingSettings>();
        if(!mine || (set.copyGroupTag.IsValid?set.copyGroupTag!=mine.copyGroupTag:to.PrefabID()!=id.PrefabID()))return false;
        Did.It("copy "+from.GetComponent<KSelectable>().shown+" to "+to.GetComponent<KSelectable>().shown);
        Both<TreeFilterable>(to,from,(a,b)=>a.UpdateFilters(new HashSet<Tag>(b.AcceptedTags)));
        Both<StorageLocker>(to,from,(a,b)=>a.UserMaxCapacity=b.UserMaxCapacity);
        if(mine.fails)throw new InvalidOperationException();
        Both<Storage>(to,from,(a,b)=>a.SetOnlyFetchMarkedItems(b.GetOnlyFetchMarkedItems()));
        Both<Valve>(to,from,(a,b)=>a.ChangeFlow(b.DesiredFlow));
        Both<Door>(to,from,(a,b)=>{if(a.RequestedState!=b.RequestedState)a.QueueStateChange(b.RequestedState);});
        Both<AccessControl>(to,from,(a,b)=>{
            var bot=GameTags.Robots.Models.MorbRover;
            if(b.IsDefaultPermission(bot))a.ClearPermission(bot,GameTags.Robot);else a.SetPermission(bot,b.GetSetPermission(bot));
        });
        return true;
    }
    static void Both<T>(KPrefabID to,GameObject from,Action<T,T> copy) where T:Component {T a=to.GetComponent<T>(),b=from.GetComponent<T>();if(a && b)copy(a,b);}
}

// ---- rockets and the star map. An object is at 0,0 unless it is a platform elsewhere
public struct AxialI {
    public static readonly AxialI INVALID=new AxialI(-1000,-1000);
    public readonly int R,Q;public AxialI(int r,int q){R=r;Q=q;}
    public static bool operator==(AxialI a,AxialI b){return a.R==b.R && a.Q==b.Q;}
    public static bool operator!=(AxialI a,AxialI b){return !(a==b);}
    public override bool Equals(object o){return o is AxialI && (AxialI)o==this;}
    public override int GetHashCode(){return R*1000+Q;}
}
public enum EntityLayer {Asteroid,Craft}
public partial class ClusterGridEntity {public AxialI Location;public EntityLayer Layer;}
public class ClusterDestinationSelector:KMonoBehaviour {
    public bool assignable=true;public EntityLayer requiredEntityLayer;protected AxialI to=new AxialI(0,0);
    public AxialI GetDestination(){return to;}public bool IsAtDestination(){return to==new AxialI(0,0);}
    public virtual void SetDestination(AxialI a){to=a;Did.It("destination q"+a.Q+" r"+a.R);}
}
public sealed class EntityClusterDestinationSelector:ClusterDestinationSelector {public EntityClusterDestinationSelector(){to=AxialI.INVALID;}}
public sealed class RocketClusterDestinationSelector:ClusterDestinationSelector {
    LaunchPad pad;bool again;
    public bool Repeat{get{return again;}set{again=value;Did.It("round trip "+value);}}
    public override void SetDestination(AxialI a){pad=null;base.SetDestination(a);}
    public LaunchPad GetDestinationPad(){return pad;}
    public void SetDestinationPad(LaunchPad p){to=p.at;pad=p;Did.It("pad "+p.gameObject.GetComponent<KSelectable>().shown);}
}
public sealed class ClusterGrid {
    public static readonly ClusterGrid Instance=new ClusterGrid();
    public Dictionary<AxialI,List<ClusterGridEntity>> cellContents=new Dictionary<AxialI,List<ClusterGridEntity>>();
    public bool IsValidCell(AxialI a){return cellContents.ContainsKey(a);}
    public List<ClusterGridEntity> GetVisibleEntitiesAtCell(AxialI a){return cellContents[a];}
    public ClusterGridEntity GetVisibleEntityOfLayerAtCell(AxialI a,EntityLayer l){return cellContents[a].FirstOrDefault(e=>e.Layer==l);}
    public List<ClusterGridEntity> GetEntitiesInRange(AxialI a,int range=1){return cellContents.Where(c=>Math.Abs(c.Key.R-a.R)+Math.Abs(c.Key.Q-a.Q)<=range).SelectMany(c=>c.Value).ToList();}
    public List<AxialI> GetPath(AxialI a,AxialI b,ClusterDestinationSelector s){return b.Q>5?null:new List<AxialI>();}          // no path through the fog
}
public sealed class Ref<T> {public T it;public T Get(){return it;}}
public sealed class CraftModuleInterface:KMonoBehaviour {
    public List<Ref<RocketModuleCluster>> modules=new List<Ref<RocketModuleCluster>>();public IList<Ref<RocketModuleCluster>> ClusterModules{get{return modules;}}
    public LaunchPad CurrentPad{get;set;}
    public bool ready,wired,warned,asked;
    public PassengerRocketModule GetPassengerModule(){return modules.Select(m=>m.it.GetComponent<PassengerRocketModule>()).FirstOrDefault(p=>p);}
    public RocketClusterDestinationSelector GetClusterDestinationSelector(){return GetComponent<RocketClusterDestinationSelector>();}
    public bool CheckPreppedForLaunch(){return ready;}public bool CheckReadyForAutomatedLaunchCommand(){return ready && wired;}
    public bool HasLaunchWarnings(){return warned;}public bool IsLaunchRequested(){return asked;}
    public void TriggerLaunch(bool automated){asked=true;Did.It("launch "+automated);}public void CancelLaunch(){asked=false;Did.It("no launch");}
}
public sealed partial class RocketModuleCluster:KMonoBehaviour {public CraftModuleInterface CraftInterface;}
public sealed partial class ReorderableBuilding:KMonoBehaviour {
    public bool up,down;public bool CanSwapUp(bool only){return up;}public bool CanSwapDown(bool only){return down;}
    public void SwapWithAbove(bool select){Did.It("swap up "+select);}public void SwapWithBelow(bool select){Did.It("swap down "+select);}
}
public sealed class RoboPilotModule:KMonoBehaviour {}
public sealed class Tuple<A,B> {public A first;public B second;}
public sealed class PassengerRocketModule:KMonoBehaviour {
    public enum RequestCrewState {Release,Request}
    public RequestCrewState PassengersRequested;public int aboard;
    public void RequestCrewBoard(RequestCrewState s){PassengersRequested=s;Did.It("crew "+s);}
    public int GetCrewCount(){return GetComponent<AssignmentGroupController>().members.Count;}
    public Tuple<int,int> GetCrewBoardedFraction(){return new Tuple<int,int>{first=aboard,second=GetCrewCount()};}
}
public sealed class AssignmentGroupController:KMonoBehaviour {
    public readonly HashSet<MinionAssignablesProxy> members=new HashSet<MinionAssignablesProxy>();
    public bool CheckMinionIsMember(MinionAssignablesProxy p){return members.Contains(p);}
    public void SetMember(MinionAssignablesProxy p,bool on){if(on)members.Add(p);else members.Remove(p);Did.It("member "+p.target.GetComponent<KSelectable>().shown+" "+on);}
}
public sealed class Clustercraft:ClusterGridEntity {
    public enum CraftStatus {Grounded,Launching,InFlight,Landing}
    public enum PadLandingStatus {CanLandImmediately,CanLandEventually,CanNeverLand}
    public CraftStatus Status;public CraftModuleInterface ModuleInterface{get{return GetComponent<CraftModuleInterface>();}}
    public AxialI Destination{get{return ModuleInterface.GetClusterDestinationSelector().GetDestination();}}
    public bool IsFlightInProgress(){return Destination!=Location;}
    public PadLandingStatus CanLandAtPad(LaunchPad p,out string why){why=p.full?"The <b>platform</b>\n is too low":"";return p.full?PadLandingStatus.CanNeverLand:PadLandingStatus.CanLandEventually;}
    public void LandAtPad(LaunchPad p){ModuleInterface.GetClusterDestinationSelector().SetDestinationPad(p);}
}
public sealed class LaunchPad:KMonoBehaviour {
    public static readonly List<LaunchPad> All=new List<LaunchPad>();
    public AxialI at;public bool full,wired;public RocketModuleCluster LandedRocket{get;set;}
    public static List<LaunchPad> GetLaunchPadsForDestination(AxialI a){return All.Where(p=>p.at==a).ToList();}
    public bool HasRocketWithCommandModule(){return LandedRocket;}public bool IsLogicInputConnected(){return wired;}
}
public sealed class RocketControlStation:KMonoBehaviour {
    public sealed class Machine {public bool IsInFlight(StatesInstance s){return s.flying;}public bool IsLaunching(StatesInstance s){return false;}}
    public sealed class StatesInstance {public bool flying;public Machine sm=new Machine();}
    bool strict;public bool wired;
    public bool RestrictWhenGrounded{get{return strict;}set{strict=value;Did.It("restrict "+value);}}public bool IsLogicInputConnected(){return wired;}
}
public static class RocketUsageRestriction {public sealed class StatesInstance {public bool isControlled=true;void OnChange(){isControlled=!isControlled;Did.It("controlled "+isControlled);}}}
public interface IEmptyableCargo {
    bool CanAutoDeploy{get;}bool AutoDeploy{get;set;}bool ChooseDuplicant{get;}bool ModuleDeployed{get;}MinionIdentity ChosenDuplicant{get;set;}bool CanTargetClusterGridEntities{get;}bool CanEmptyCargo();void EmptyCargo();
}
public abstract class Load:IEmptyableCargo {
    bool auto;MinionIdentity who;public string name="";public bool ready=true;
    public bool CanAutoDeploy{get;set;}public bool ChooseDuplicant{get;set;}public bool ModuleDeployed{get;set;}public bool CanTargetClusterGridEntities{get;set;}
    public bool AutoDeploy{get{return auto;}set{auto=value;Did.It(name+" auto "+value);}}
    public MinionIdentity ChosenDuplicant{get{return who;}set{who=value;Did.It(name+" takes "+(value?value.gameObject.GetComponent<KSelectable>().shown:"nobody"));}}
    public bool CanEmptyCargo(){return ready;}public void EmptyCargo(){ready=false;Did.It(name+" deployed");}
}
public static class OrbitalDeployCargoModule {public sealed class StatesInstance:Load {}}
public static class JettisonableCargoModule {public sealed class StatesInstance:Load {}}
public static class ClusterCometDetector {public sealed class Instance {
    public enum ClusterCometDetectorState {MeteorShower,BallisticObject,Rocket}
    ClusterCometDetectorState now;Clustercraft ship;
    public ClusterCometDetectorState GetDetectorState(){return now;}public Clustercraft GetClustercraftTarget(){return ship;}
    public void SetDetectorState(ClusterCometDetectorState s){now=s;Did.It("detect "+s);}public void SetClustercraftTarget(Clustercraft c){ship=c;Did.It("detect craft "+(c?c.Name:"none"));}
}}
public static class CometDetector {public sealed class Instance {
    LaunchConditionManager ship;public LaunchConditionManager GetTargetCraft(){return ship;}public void SetTargetCraft(LaunchConditionManager m){ship=m;Did.It("dish "+(m?"rocket":"meteors"));}
}}
public static partial class GameTags {public static readonly Tag RocketNotOnGround=new Tag("RocketNotOnGround"),RocketInSpace=new Tag("RocketInSpace");}

// ---- looks and spices
public sealed class Artable:KMonoBehaviour {
    string userChosenTargetStage="";
    public bool allowUserSelection=true;public string CurrentStage="Default";
    public void SetDefault(){CurrentStage="Default";Did.It("art cleared");}
    public void SetUserChosenTargetState(string s){SetDefault();userChosenTargetStage=s;Did.It("art "+s);}
    public void Finish(){CurrentStage=userChosenTargetStage;userChosenTargetStage=null;}
}
public sealed class ResourceSet<T> {
    public readonly Dictionary<string,T> all=new Dictionary<string,T>();
    public List<T> resources{get{return all.Values.ToList();}}
    public T Get(string id){return TryGet(id);}public T TryGet(string id){T t;return all.TryGetValue(id,out t)?t:default(T);}public T TryGet(HashedString id){return TryGet(id.ToString());}
}
namespace Database {
    public class PermitResource {public string Name,Id;public bool locked;public bool IsUnlocked(){return !locked;}}
    public sealed class StatusItemOfArt {public int StatusType;}
    public sealed class ArtableStage:PermitResource {public string id;public StatusItemOfArt statusItem;}
    public sealed class ArtableStages {
        static ArtableStage Of(string id,string name,int quality,bool closed=false){return new ArtableStage{id=id,Id=id,Name="<link=\"X\">"+name+"</link>",locked=closed,statusItem=new StatusItemOfArt{StatusType=quality}};}
        static readonly List<ArtableStage> all=new List<ArtableStage>{Of("Default","Blank",0),Of("Bad","Scribble",1),Of("Good1","Sunset",3),Of("Good2","Portrait",3),Of("Good3","Portrait",3),Of("Good4","Secret Smile",3,true)};
        public List<ArtableStage> GetPrefabStages(Tag t){return t.Name=="Canvas"?all.ToList():new List<ArtableStage>();}
    }
    public sealed class MonumentPartResource:PermitResource {public string State;}
    public sealed class MonumentParts {
        public List<MonumentPartResource> GetParts(int part){return new[]{"Hatch","Pip"}.Select(n=>new MonumentPartResource{Id="part_"+n+part,State="state_"+n,Name="<link=\"X\">"+n+(part==1?" Base":" Top")+"</link>"}).ToList();}
    }
    public sealed class BuildingFacadeResource:PermitResource {}
    public sealed class GameplayEvent {public HashedString IdHash;}
    public sealed class GameplayEvents {public GameplayEvent LargeImpactor=new GameplayEvent();}
}
public sealed partial class Db {
    public ResourceSet<Klei.AI.Effect> effects=new ResourceSet<Klei.AI.Effect>();public ResourceSet<Database.PermitResource> Permits=new ResourceSet<Database.PermitResource>();
    public Database.GameplayEvents GameplayEvents=new Database.GameplayEvents();
    static readonly ResourceSet<Database.BuildingFacadeResource> skins=new ResourceSet<Database.BuildingFacadeResource>();
    public void Skin(string id,string name,bool closed){var s=new Database.BuildingFacadeResource{Id=id,Name="<b>"+name+"</b>",locked=closed};skins.all[id]=s;Permits.all[id]=s;}
    public static Database.ArtableStages GetArtableStages(){return new Database.ArtableStages();}
    public static Database.MonumentParts GetMonumentParts(){return new Database.MonumentParts();}
    public static ResourceSet<Database.BuildingFacadeResource> GetBuildingFacades(){return skins;}
}
public sealed class MonumentPart:KMonoBehaviour {public int part=1;string chosenState="";public void SetState(string s){chosenState=s;Did.It("monument "+s);}}
public sealed class BuildingFacade:KMonoBehaviour {
    public string CurrentFacade;public bool IsOriginal{get{return CurrentFacade==null;}}
    public void ApplyDefaultFacade(bool b){CurrentFacade=null;Did.It("skin none "+b);}
    public void ApplyBuildingFacade(Database.BuildingFacadeResource r,bool b){CurrentFacade=r.Id;Did.It("skin "+r.Id+" "+b);}
}
public sealed class SpiceRack:KMonoBehaviour,IConfigurableConsumer {
    public sealed class Spice:IConfigurableConsumerOption {public string id,name;public Tag GetID(){return id;}public string GetName(){return name;}}
    readonly Spice[] all={new Spice{id="PRESERVING_SPICE",name="<link=\"X\">Freshener</link>"},new Spice{id="PILOTING_SPICE",name="Rocketeer Spice"}};IConfigurableConsumerOption now;
    public IConfigurableConsumerOption[] GetSettingOptions(){return all;}public IConfigurableConsumerOption GetSelectedOption(){return now;}
    public void SetSelectedOption(IConfigurableConsumerOption o){now=o;Did.It("spice "+o.GetID().Name);}
}

// One of each, in the revealed part, and a rocket: its modules and its platform at home, its control station in world 3
public static partial class Program {
    static Clustercraft Craft(string name,GameObject on){
        var ship=on.Add(new Clustercraft{Name=name,Layer=EntityLayer.Craft});
        on.Add(new KPrefabID{id="Clustercraft"});on.Add(new CraftModuleInterface());on.Add(new RocketClusterDestinationSelector());
        Components.Clustercrafts.Items.Add(ship);
        return ship;
    }
    static void Works(){
        Func<string,int,GameObject> build=(name,x)=>Build(name.Replace(" ",""),name,x,54,1,1,false,null);
        // menus
        build("Gas Tank",1).Add(new DropAllWorkable());build("Desalinator",2).Add(new Desalinator());build("Outhouse",3).Add(new Toilet());
        var pip=build("Pip",4);pip.Add(new Capturable());pip.Add(new FactionAlignment());pip.Add(new Butcherable{free=false,why="It must be\n <b>wrangled</b> first"});
        build("Beeta Hive",5).machines.Add(new HiveHarvestMonitor.Instance());build("Wild Plant",6).Add(new Uprootable());
        var half=build("Broken Tank",7);half.Add(new DropAllWorkable{fails=true});half.Add(new Toilet());
        // side buttons
        var locker=build("Locker",8);locker.Add(new SetLocker{text="Rummage",tip="Look <b>inside</b>"});locker.Add(new SidescreenViewObjectButton{text="View"});locker.machines.Add(new ClusterMapMeteorShower.Instance{text="Shower"});
        build("Emptied Locker",9).Add(new SetLocker{text="Rummage Complete",free=false});
        build("Cryotank",10).Add(new CryoTank{text="Defrost Friend"});build("Gravitas Locker",11).machines.Add(new GravitasLocker.Instance{text="Open"});
        build("Tear Opener",12).machines.Add(new TemporalTearOpener.Instance{text="Fire"});
        var heat=build("Heat Pump",13);var pump=heat.Add(new GeothermalController());heat.machines.Add(new GeothermalController.StatesInstance{text="Start",master=pump});
        var film=build("Hot Pump",14);var hot=film.Add(new GeothermalController{State=GeothermalController.ProgressState.AT_CAPACITY});film.machines.Add(new GeothermalController.StatesInstance{text="Start",master=hot});
        var buttons=build("Button Box",15);buttons.Add(new FailingButton{text="Explode"});buttons.Add(new FailingButton{text="Explode",free=false});buttons.Add(new FailingButton{text="Hidden",there=false});
        Thing("Geyser","New Vent",9,46,Box(1,1)).Add(new Studyable());
        // side screens
        build("Vacillator",16).Add(new GeneShuffler{WorkComplete=true});build("Teleporter",17).Add(new WarpPortal());build("Dispenser",18).Add(new ObjectDispenser());
        build("Sealed Door",19).Add(new Door{isSealed=true});build("Meter Valve",20).Add(new LimitValve());build("Quiet Counter",21).Add(new LogicCounter());
        Build("Aquarium","Aquarium",1,56,1,1,false,null).Add(new SpecialCargoBayClusterReceptacle{Occupant=Planted()}).Occupant.parts.RemoveAll(c=>c is Uprootable);
        Build("SuitDock","Full Dock",2,56,1,1,false,null).Add(new SuitLocker{stored=new KPrefabID()});
        // looks
        build("Canvas",22).Add(new Artable{CurrentStage="Good1"});
        var blank=build("Blank Canvas",23);blank.GetComponent<KPrefabID>().id="Canvas";blank.Add(new Artable());
        var part=build("Monument Base",24);part.Add(new MonumentPart());part.Add(new Rotatable());
        Db.Get().Skin("bed_star","Star Cot",false);Db.Get().Skin("bed_cake","Cake Cot",true);
        var bed=build("Fancy Bed",25);bed.Add(new BuildingFacade());bed.GetComponent<BuildingComplete>().Def.AvailableFacades.AddRange(new[]{"bed_star","bed_cake"});
        build("Spice Grinder",26).Add(new SpiceRack());
        var tile=build("Storage Tile",27);tile.Add(new Storage{storageFilters={"Metal"}});var kept=new StorageTile.Instance();kept.Fill("Cuprite");tile.machines.Add(kept);
        // the star map
        build("Star Telescope",28).machines.Add(new ClusterTelescope.Instance());
        var dish=build("Space Scanner",29);dish.machines.Add(new ClusterCometDetector.Instance());dish.machines.Add(new CometDetector.Instance());
        // copying
        foreach(var g in UnityEngine.Object.World.Where(g=>new[]{"Storage Bin","Hidden Bin","Valve","Door"}.Contains(g.GetComponent<KSelectable>().shown)))g.Add(new CopyBuildingSettings());
        var bin=Bin("Second Bin",2);bin.Add(new CopyBuildingSettings());bin.GetComponent<TreeFilterable>().AcceptedTags=new HashSet<Tag>{"IronOre"};
        Bin("Bad Bin",3).Add(new CopyBuildingSettings{fails=true});Bin("Plain Bin",4);
        Func<string,string,int,GameObject> twin=(id,name,x)=>{var g=Build(id,name,x,52,1,1,false,null);g.Add(new CopyBuildingSettings());return g;};
        var valve=twin("Valve","Second Valve",1);valve.Add(new Valve{DesiredFlow=4});valve.Add(new ValveBase{CurrentFlow=4});
        var open=twin("Door","Second Door",2);open.Add(new Door{RequestedState=Door.ControlState.Opened,CurrentState=Door.ControlState.Opened});open.Add(new AccessControl());open.Add(new Rotatable{to=Orientation.R90});
        Build("LogicAlarm","Hidden Notifier",41,42,1,1,false,null).Add(new LogicAlarm{pauseOnNotify=true,zoomOnNotify=true});
        // the rocket
        var inside=ClusterManager.Instance.WorldContainers.First(w=>w.id==3);inside.gameObject.parts.RemoveAll(c=>c is ClusterGridEntity);
        var ship=Craft("Hopper",inside.gameObject);var craft=ship.ModuleInterface;
        var pad=twin("LaunchPad","Platform",5).Add(new LaunchPad());LaunchPad.All.Add(pad);
        foreach(int x in new[]{6,7})LaunchPad.All.Add(twin("LaunchPad",x==6?"Far Platform":"Low Platform",x).Add(new LaunchPad{at=new AxialI(1,2),full=x==7}));
        int at=8;
        Func<string,string,RocketModuleCluster> module=(id,name)=>{
            var g=twin(id,name,at++);g.Add(new ReorderableBuilding{up=id!="Capsule",down=true});
            var m=g.Add(new RocketModuleCluster{CraftInterface=craft});craft.modules.Add(new Ref<RocketModuleCluster>{it=m});
            return m;
        };
        var cabin=module("Capsule","Command Capsule");cabin.gameObject.Add(new PassengerRocketModule());cabin.gameObject.Add(new AssignmentGroupController());
        module("CargoPod","Cargo Pod").gameObject.machines.Add(new OrbitalDeployCargoModule.StatesInstance{name="pod",CanAutoDeploy=true});
        module("Lander","Lander").gameObject.machines.Add(new JettisonableCargoModule.StatesInstance{name="lander",ChooseDuplicant=true,CanAutoDeploy=true});
        module("Lander","Lander").gameObject.machines.Add(new JettisonableCargoModule.StatesInstance{name="lander 2",ChooseDuplicant=true});
        var gun=module("Laser","Laser").gameObject;gun.machines.Add(new JettisonableCargoModule.StatesInstance{name="laser",CanTargetClusterGridEntities=true});gun.Add(new EntityClusterDestinationSelector());
        pad.LandedRocket=cabin;craft.CurrentPad=pad;
        var station=Build("RocketControlStation","Control Station",126,5,1,1,false,null);station.Add(new RocketControlStation());station.machines.Add(new RocketControlStation.StatesInstance());
        station.machines.Add(new RocketUsageRestriction.StatesInstance());
        // another one in the sky
        var sky=new GameObject{prefab=true};sky.Add(new KSelectable{shown="Comet"});
        var comet=Craft("Comet",sky);comet.Status=Clustercraft.CraftStatus.InFlight;comet.Location=new AxialI(0,1);sky.GetComponent<RocketClusterDestinationSelector>().SetDestination(comet.Location);
        ClusterGrid.Instance.cellContents[comet.Location]=new List<ClusterGridEntity>{comet};
        SpacecraftManager.instance.all.Add(new Spacecraft{id=1,launchConditions=new GameObject{prefab=true}.Add(new LaunchConditionManager())});
        Did.All.Clear();
    }
    static BenchRun.NotifierWatch watch;
    // works adds the above, after panels. that=<word> is something that happens to it, menu writes how many buttons are left in the shared menu, signal=<name>,<0 or 1> is a
    // signal at a notifier while time runs, and alarms writes what has been noted since the last time
    static bool Worked(BenchRun.Worlds worlds,string q){
        if(q=="works"){Works();return true;}
        if(q=="menu"){Console.WriteLine(Game.Instance.userMenu.Count);return true;}
        if(q=="alarms"){Console.WriteLine(watch==null?"null":watch.News()??"null");return true;}
        var p=q.Split('=');
        if(p.Length!=2)return false;
        if(p[0]=="signal"){
            watch=watch??new BenchRun.NotifierWatch(worlds,()=>GameClock.Instance.cycle*600+Math.Round(GameClock.Instance.seconds));
            var n=p[1].Split(',');var alarm=Of(n[0]).GetComponent<LogicAlarm>();
            Watch.On=true;
            bool before=watch.Before(alarm);
            if(!watch.Inside)throw new InvalidOperationException();
            alarm.Signal(n[1]=="1");
            watch.After(alarm,before);
            Watch.On=false;
            if(watch.Inside)throw new InvalidOperationException();
            return true;
        }
        if(p[0]!="that")return false;
        var craft=Components.Clustercrafts.Items.First().ModuleInterface;var cabin=craft.GetPassengerModule();
        switch(p[1]){
            case "ready":craft.ready=true;break;
            case "warned":craft.warned=true;break;
            case "wired":craft.CurrentPad.wired=true;Of("Control Station").GetComponent<RocketControlStation>().wired=true;break;
            case "automated":craft.wired=true;break;
            case "rising":craft.GetComponent<KPrefabID>().tags.Add("RocketNotOnGround");craft.GetComponent<Clustercraft>().Status=Clustercraft.CraftStatus.Launching;break;
            case "space":
                craft.GetComponent<KPrefabID>().tags=new List<string>{"RocketInSpace"};craft.asked=false;craft.CurrentPad.LandedRocket=null;craft.CurrentPad=null;
                craft.GetComponent<Clustercraft>().Status=Clustercraft.CraftStatus.InFlight;Of("Control Station").GetSMI<RocketControlStation.StatesInstance>().flying=true;break;
            case "boarded":cabin.aboard=cabin.GetCrewCount();break;
            case "deployed":((Load)craft.modules[2].it.gameObject.machines[0]).ModuleDeployed=true;break;
            case "painted":Of("Canvas").GetComponent<Artable>().Finish();break;
            case "base":DlcManager.dlc=false;break;
            case "turned":foreach(var v in UnityEngine.Object.World.SelectMany(g=>g.parts.OfType<Valve>()).Where(v=>v.QueuedMaxFlow>=0))v.Turn();break;
            case "opened":Of("Door").GetComponent<Door>().Finish();break;
            default:throw new ArgumentException(p[1]);
        }
        return true;
    }
}
