// Stand-ins for the game classes that game/MapReader.cs, StatusReader.cs and ReportReader.cs use (those for Configurator.cs and Controls.cs are in Panels.cs, more for InspectReader.cs in Inspect.cs), so that these files themselves can run offline. Written for the tests, not taken from the game.
// Reading a hidden cell, or a component of an object without a visible cell, is written to Watch.Leaks.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

public static class Watch {
    public static readonly List<string> Leaks=new List<string>();
    public static bool On;
    static readonly string[] placing={"Building","OccupyArea"};          // enough to find where an object is
    // A screen of the whole colony shows every duplicant, wherever they are. These parts of them may be read while a tool reads or changes such a screen.
    public static string[] Listed=new string[0];
    public static void Cell(int c,string what){if(On && Grid.Visible[c]==0)Leaks.Add(what+" of hidden cell "+c);}
    public static void Part(GameObject go,Type t){
        if(!On || go.prefab || placing.Contains(t.Name) || Listed.Contains(t.Name) && go.parts.Any(p=>p is MinionIdentity || p is StoredMinionIdentity) || go.Cells().Any(c=>Grid.Visible[c]!=0))return;
        Leaks.Add(t.Name+" of hidden "+go.name);
    }
}
public sealed class Cells<T> {
    readonly T[] all=new T[Grid.WidthInCells*Grid.HeightInCells];
    readonly string what;
    public Cells(string name){what=name;}
    public T this[int c]{get{if(what!=null)Watch.Cell(c,what);return all[c];}set{all[c]=value;}}
}
namespace UnityEngine {
    public enum FindObjectsSortMode {None}
    public struct Color {public float r,g,b,a;public Color(float x,float y,float z){r=x;g=y;b=z;a=1;}}
    public struct Vector2 {public float x,y;public Vector2(float a,float b){x=a;y=b;}}
    public static class Mathf {
        public static float Max(float a,float b){return Math.Max(a,b);}
        public static int Clamp(int v,int a,int b){return Math.Min(b,Math.Max(a,v));}
        public static float Clamp01(float v){return Math.Min(1,Math.Max(0,v));}
        public static int FloorToInt(float v){return (int)Math.Floor(v);}
        public static int RoundToInt(float v){return (int)Math.Round(v);}
    }
    public class Object {
        static int last;
        int id=++last;
        public bool destroyed;                                      // a reference to it is false, as in Unity
        public string name="";
        public static readonly List<GameObject> World=new List<GameObject>();
        public int GetInstanceID(){return id;}
        public void Reuse(Object old){id=old.id;}
        public static implicit operator bool(Object o){return !ReferenceEquals(o,null) && !o.destroyed;}
        public static T[] FindObjectsByType<T>(FindObjectsSortMode m) where T:Component {
            return World.SelectMany(g=>g.parts.OfType<T>()).ToArray();
        }
    }
    public sealed class GameObject:Object {
        public bool activeSelf=true;
        public readonly Transform transform=new Transform();
        public readonly List<object> machines=new List<object>();
        public readonly List<Component> parts=new List<Component>();
        public int cell;
        public bool prefab;
        public int[] footprint=new int[0];
        public IEnumerable<int> Cells(){return footprint.Length==0?new[]{cell}:footprint;}
        public T Add<T>(T part) where T:Component {part.gameObject=this;parts.Add(part);return part;}
        public T GetComponent<T>(){Watch.Part(this,typeof(T));return parts.OfType<T>().FirstOrDefault();}
        public T[] GetComponents<T>(){Watch.Part(this,typeof(T));return parts.OfType<T>().ToArray();}
        public T[] GetComponentsInChildren<T>(){return GetComponents<T>();}
    }
    public class Component:Object {
        public GameObject gameObject;
        public Transform transform{get{return gameObject.transform;}}
        public string GetProperName(){return "unused";}
        public T GetComponent<T>(){return gameObject.GetComponent<T>();}
    }
}
public class KMonoBehaviour:Component {public bool isSpawned=true;}
public sealed partial class Transform:Component {}
public struct Vector2I {public int x,y;}
public struct CellOffset {public int x,y;public CellOffset(int a,int b){x=a;y=b;}}
public partial struct Tag {
    public string Name;
    public Tag(string n){Name=n;}
    public static bool operator==(Tag a,Tag b){return a.Name==b.Name;}
    public static bool operator!=(Tag a,Tag b){return a.Name!=b.Name;}
    public override bool Equals(object o){return o is Tag && (Tag)o==this;}
    public override int GetHashCode(){return Name.GetHashCode();}
}
public struct HashedString {
    string s;
    public HashedString(string n){s=n;}public override string ToString(){return s;}
    public static bool operator==(HashedString a,HashedString b){return a.s==b.s;}
    public static bool operator!=(HashedString a,HashedString b){return a.s!=b.s;}
    public override bool Equals(object o){return o is HashedString && (HashedString)o==this;}
    public override int GetHashCode(){return s==null?0:s.GetHashCode();}
}
public sealed class LocString {public string text;public static implicit operator LocString(string s){return new LocString{text=s};}public static implicit operator string(LocString s){return s.text;}}
public sealed class StringEntry {public string String;}
public static class Strings {
    public static readonly Dictionary<string,string> Menu=new Dictionary<string,string>();
    public static StringEntry Get(string key){return new StringEntry{String=Menu[key]};}
    public static bool TryGet(string key,out StringEntry e){const string hurt="STRINGS.MISC.STATUSITEMS.HEALTHSTATUS.";e=Menu.ContainsKey(key)?Get(key):key==hurt+"SCUFFED.NAME"?new StringEntry{String="Minor"}:key==hurt+"PERFECT.NAME"?new StringEntry{String="None"}:key.EndsWith(".HATCHSPECIES")?new StringEntry{String="<link=\"HATCH\">Hatches</link>"}:null;return e!=null;}
}
namespace STRINGS {public static partial class UI {public static class OVERLAYS {public static class OXYGEN {
    public static readonly LocString LEGEND1="1",LEGEND2="2",LEGEND3="3",LEGEND4="4";}}}}
namespace TUNING {
    public static class POWER {public const float FLOAT_FUDGE_FACTOR=0.5f;}
    public static class BUILDINGS {
        public sealed class Plan {public bool dlc;public HashedString category;public List<KeyValuePair<string,string>> buildingAndSubcategoryData=new List<KeyValuePair<string,string>>();}
        public static readonly List<Plan> PLANORDER=new List<Plan>();
        public static void Menu(string category,params string[] ids){
            PLANORDER.Add(new Plan{category=new HashedString(category),buildingAndSubcategoryData=ids.Select(i=>new KeyValuePair<string,string>(i,"")).ToList()});
        }
    }
}
public enum SimHashes {Oxygen,Vacuum,SandStone,Cuprite,Water,Obsidian,Milk,Creature,Polypropylene,HardPolypropylene}
public sealed class Substance {public Color32 uiColour;}
public sealed partial class Element {
    public SimHashes id;public byte hardness;public string name;public bool IsSolid{get{return state=="Solid";}}public Tag tag,materialCategory;public string state;public string[] tags=new string[0];public Substance substance;
    public bool IsVacuum{get{return state=="Vacuum";}}
    public bool IsGas{get{return state=="Gas";}}
    public bool IsLiquid{get{return state=="Liquid";}}
    public bool HasTag(Tag t){return tags.Contains(t.Name);}
}
public static partial class ElementLoader {
    public static readonly Dictionary<SimHashes,Element> All=new Dictionary<SimHashes,Element>();
    public static void Add(SimHashes id,string name,string state,string category){
        All[id]=new Element{id=id,name="<link=\"X\">"+name+"</link>",state=state,tag=new Tag(id.ToString()),materialCategory=new Tag(category)};
    }
    public static Element FindElementByHash(SimHashes id){return All[id];}
}
public static partial class Grid {
    public static readonly int WidthInCells=140,HeightInCells=64;
    public static readonly Cells<byte> Visible=new Cells<byte>(null);
    public static readonly Cells<byte> WorldIdx=new Cells<byte>(null);
    public static readonly Cells<Element> Element=new Cells<Element>("Element");
    public static readonly Cells<float> Mass=new Cells<float>("Mass"),Temperature=new Cells<float>("Temperature"),Radiation=new Cells<float>("Radiation");
    public static readonly Cells<int> LightIntensity=new Cells<int>("Light"),DiseaseCount=new Cells<int>("DiseaseCount");
    public static readonly Cells<byte> DiseaseIdx=new Cells<byte>("DiseaseIdx");
    public static readonly Cells<bool> Foundation=new Cells<bool>("Foundation"),Solid=new Cells<bool>("Solid");
    public static int XYToCell(int x,int y){return x+y*WidthInCells;}
    public static Vector2I CellToXY(int c){return new Vector2I{x=c%WidthInCells,y=c/WidthInCells};}
    public static bool IsValidCell(int c){return c>=0 && c<WidthInCells*HeightInCells;}
    public static int PosToCell(GameObject go){return go.cell;}
    public static int OffsetCell(int c,CellOffset o){return c+o.x+o.y*WidthInCells;}
    public static int CellLeft(int c){return c-1;}
    public static int CellRight(int c){return c+1;}
    public static int CellAbove(int c){return c+WidthInCells;}
    public static int CellBelow(int c){return c-WidthInCells;}
}
public sealed partial class WorldContainer:KMonoBehaviour {
    public int id;public float food;public WorldContainer worldInventory{get{return this;}}public bool IsDiscovered,IsModuleInterior;public float DiscoveryTimestamp;public Vector2 minimumBounds,maximumBounds;
}
// activeWorld is in Blueprint.cs: the reader must not depend on what the game shows.
public sealed partial class ClusterManager {
    public static readonly ClusterManager Instance=new ClusterManager();
    public List<WorldContainer> WorldContainers=new List<WorldContainer>();
    public WorldContainer GetStartWorld(){return WorldContainers.First(w=>w.id==0);}
}
public partial class ClusterGridEntity:KMonoBehaviour {public string Name;}
public static partial class ClusterUtil {
    static int World(GameObject go){int w=Grid.WorldIdx[go.cell];return w==255?-1:w;}
    public static int GetMyWorldId(this GameObject go){return World(go);}
    public static int GetMyWorldId(this KMonoBehaviour part){return World(part.gameObject);}
}
public static partial class DlcManager {public static bool dlc=true;public static bool IsExpansion1Active(){return dlc;}public static bool FeatureRadiationEnabled(){return true;}}
public static partial class GameUtil {
    public static GameObject GetTelepad(int world){return UnityEngine.Object.World.First(g=>g.name=="Headquarters");}
    public static void GetBreathableLegend(Element e,float mass,out Color c,out LocString l){c=new Color();l=e.id==SimHashes.Oxygen?STRINGS.UI.OVERLAYS.OXYGEN.LEGEND1:STRINGS.UI.OVERLAYS.OXYGEN.LEGEND4;}
    public static float GetDecorAtCell(int c){Watch.Cell(c,"decor");return 12.4f;}
}
public sealed partial class Room:IAssignableIdentity {public RoomType roomType;public string GetProperName(){return roomType.Id;}}
public sealed partial class CavityInfo {public Room room;public int NumCells=48;}
public sealed partial class RoomProber {public CavityInfo GetCavityForCell(int c){Watch.Cell(c,"room");return c%Grid.WidthInCells==20?new CavityInfo{room=new Room{roomType=Db.Get().RoomTypes.Barracks}}:null;}}
public sealed class Disease {public string Name;}
public sealed class Diseases {
    public Disease FoodGerms=new Disease{Name="Food Poisoning"},SlimeGerms=new Disease{Name="Slimelung"},PollenGerms=new Disease(),ZombieSpores=new Disease(),RadiationPoisoning=new Disease();
    public Disease this[int i]{get{return i==0?FoodGerms:SlimeGerms;}}
}
public sealed partial class Db {static readonly Db db=new Db();public static Db Get(){return db;}public Diseases Diseases=new Diseases();public Amounts Amounts=new Amounts();public Attributes Attributes=new Attributes();}
public sealed class GameClock {
    public static readonly GameClock Instance=new GameClock();
    public int cycle;public float seconds=125.9f;
    public int GetCycle(){return cycle;}
    public float GetTimeSinceStartOfCycle(){return seconds;}
    public float GetTime(){return cycle*600+seconds;}
    public double GetTimeAsDouble(){return cycle*600+Math.Round(seconds,3);}
    public bool IsNighttime(){return seconds>=525;}
}
public class WorldResourceAmountTracker<T> where T:WorldResourceAmountTracker<T>,new() {
    static readonly T it=new T();
    public static T Get(){return it;}
    public float CountAmount(Dictionary<string,float> by,WorldContainer inventory,bool reachable){return reachable?inventory.food:-1;}
}
public sealed class StatusItemCategory {public string Id;}
public sealed class StatusItem {public string Id="";public bool showInHoverCardOnly;}
public sealed class StatusItemGroup {
    public struct Entry {public object data;public StatusItem item;public StatusItemCategory category;public string text;public string GetName(){if(text==null)throw new InvalidOperationException();return text;}}
    public List<Entry> all=new List<Entry>();
    public int Count{get{return all.Count;}}
    public Entry this[int i]{get{return all[i];}}
}
public enum NotificationType {Bad=1,Good,BadMinor,Neutral,Tutorial,Messages,DuplicantThreatening,Event,MessageImportant,Custom}
public sealed partial class Notification {public NotificationType Type;public string titleText;public Transform clickFocus;public float GameTime;}
public sealed partial class NotificationScreen {
    public static readonly NotificationScreen Instance=new NotificationScreen();
    List<Notification> notifications=new List<Notification>();
    public List<Notification> Shown(){return notifications;}
}
public sealed partial class Immigration {public static readonly Immigration Instance=new Immigration();public bool ImmigrantsAvailable;public float left=1230;public float GetTimeRemaining(){return left;}}
public sealed class GameFlowManager:UnityEngine.Object {public static readonly GameFlowManager Instance=new GameFlowManager();public bool over;public bool IsGameOver(){return over;}}
public sealed class Operational:KMonoBehaviour {public bool IsOperational=true,IsActive;}
public sealed class Telepad:KMonoBehaviour {}
public enum ObjectLayer {Building=1,Backwall=2,DigPlacer=7,MopPlacer=8,FoundationTile=9,ReplacementTile=11,GasConduit=12,LiquidConduit=16,LiquidConduitTile=17,ReplacementLiquidConduit=18,LiquidConduitConnection=19,SolidConduit=20,Wire=26,WireTile=27,ReplacementWire=28,WireConnectors=29,LogicGate=30,LogicWire=31,AttachableBuilding=38,MovePlacer=44,NumLayers=45}
public enum ConduitType {None,Gas,Liquid,Solid}
public enum Orientation {Neutral,R90,R180,R270,NumRotations,FlipH,FlipV}
public interface ISecondaryInput {bool HasSecondaryConduitType(ConduitType t);CellOffset GetSecondaryConduitOffset(ConduitType t);}
public interface ISecondaryOutput {bool HasSecondaryConduitType(ConduitType t);CellOffset GetSecondaryConduitOffset(ConduitType t);}
public sealed partial class BuildingDef {
    public string PrefabID,Name;public bool IsFoundation;public ObjectLayer ObjectLayer=ObjectLayer.Building;
    public CellOffset[] PlacementOffsets;public GameObject BuildingComplete=new GameObject{prefab=true};
    public string needs="";public CellOffset input,output,powerIn,powerOut;
    bool Has(string s){return needs.Split(' ').Contains(s);}
    public bool CheckRequiresPowerInput(){return Has("power-in");}
    public bool CheckRequiresPowerOutput(){return Has("power-out");}
    public bool CheckRequiresLiquidInput(){return Has("liquid-in");}
    public bool CheckRequiresLiquidOutput(){return Has("liquid-out");}
    public bool CheckRequiresGasInput(){return Has("gas-in");}
    public bool CheckRequiresGasOutput(){return Has("gas-out");}
    public bool CheckRequiresSolidInput(){return Has("solid-in");}
    public bool CheckRequiresSolidOutput(){return Has("solid-out");}
}
public class Building:KMonoBehaviour {
    public BuildingDef Def;
    public ObjectLayer? layer;public Orientation turn;
    public Orientation Orientation{get{return turn;}}
    public CellOffset GetRotatedOffset(CellOffset o){return Rotatable.GetRotatedCellOffset(o,turn);}
    int At(CellOffset o){return Grid.OffsetCell(gameObject.cell,o);}
    public int GetUtilityInputCell(){return At(Def.input);}
    public int GetUtilityOutputCell(){return At(Def.output);}
    public int GetPowerInputCell(){return At(Def.powerIn);}
    public int GetPowerOutputCell(){return At(Def.powerOut);}
}
public sealed class BuildingComplete:Building {}
public sealed class BuildingUnderConstruction:Building {}
public class Workable:KMonoBehaviour {public Worker worker;public float percent=-1;public virtual float GetPercentComplete(){return percent;}}
public sealed class Worker:KMonoBehaviour {}
public sealed class Recipe {
    public readonly List<Ingredient> Ingredients=new List<Ingredient>();
    public sealed class Ingredient {public Tag tag;public float amount;}
    public Ingredient[] all=new Ingredient[0];public Ingredient[] GetAllIngredients(IList<Tag> t){return all;}
}
public sealed partial class Constructable:Workable {public Recipe Recipe=new Recipe();public IList<Tag> SelectedElementsTags=new Tag[0];}
public sealed partial class Door:KMonoBehaviour {}
public sealed class SimCellOccupier:KMonoBehaviour {}
public partial class Chore {static int next=1000;public int id=++next;public ChoreTarget target;public bool isComplete;}
public sealed partial class Deconstructable:Workable {public Tag[] constructionElements;public Chore chore;public bool IsMarkedForDeconstruction(){return chore!=null;}public void CancelDeconstruction(){Program.Jam();chore=null;}}
public sealed class Uprootable:Workable {
    void OnRefreshUserMenu(object o){if(chore==null)Menued.Button("Uproot","Remove this plant",()=>Mark(1));else Menued.Button("Cancel Uproot","",()=>chore=null);}
    public void ForceCancelUproot(object o){chore=null;Did.It("cancel uproot");}
    public bool canBeUprooted=true;
    Chore chore;public void Mark(int id){chore=new WorkChore<Uprootable>{id=id,gameObject=gameObject};}public bool IsMarkedForUproot{get{return chore!=null;}}}
public sealed class Harvestable:Workable {Chore chore;public void Mark(int id){chore=new WorkChore<Harvestable>{id=id,gameObject=gameObject};}public void OnMarkedForHarvest(){chore=chore??new WorkChore<Harvestable>{gameObject=gameObject};}public void Reaped(){chore=null;CanBeHarvested=false;}public void ForceCancelHarvest(object o){if(chore==null)return;chore=null;var d=GetComponent<HarvestDesignatable>();if(d)d.SetHarvestWhenReady(false);}public bool HasChore(){return chore!=null;}public bool CanBeHarvested;}
public struct HandleVector<T> {public struct Handle {public int index;public bool IsValid(){return index!=0;}}}
// Mod.cs calls Swept after the game has registered the item. The handle is the game's own and can come back.
public sealed partial class Clearable:KMonoBehaviour {HandleVector<int>.Handle clearHandle;public void Mark(int n){clearHandle=new HandleVector<int>.Handle{index=n};BenchRun.Identity.Swept(this);}public void CancelClearing(){BenchRun.Endings.Swept(this);if(GetComponent<KPrefabID>().tags.Remove("Garbage"))Program.Unswept(gameObject);}}
public class UtilityNetworkLink:KMonoBehaviour {public CellOffset link1,link2;public void GetCells(int cell,Orientation o,out int a,out int b){a=Grid.OffsetCell(cell,link1);b=Grid.OffsetCell(cell,link2);}}
public sealed class WireUtilityNetworkLink:UtilityNetworkLink {}
public sealed class LogicUtilityNetworkLink:UtilityNetworkLink {public LogicWire.BitDepth bitDepth;}
public sealed class ConduitBridge:KMonoBehaviour {public ConduitType type;}
public sealed class SolidConduitBridge:KMonoBehaviour {}
[Flags] public enum UtilityConnections {Left=1,Right=2,Up=4,Down=8}
public sealed class KAnimGraphTileVisualizer:KMonoBehaviour {public UtilityConnections Connections;}
public sealed class Battery:KMonoBehaviour {public float JoulesAvailable,Capacity;}
public sealed class PowerTransformer:KMonoBehaviour {}
public sealed class LogicWire:KMonoBehaviour {public enum BitDepth {OneBit,FourBit}public BitDepth MaxBitDepth;}
public enum LogicPortSpriteType {Input,Output,ResetUpdate,ControlInput,RibbonInput,RibbonOutput}
public sealed class LogicPorts:KMonoBehaviour {
    public struct Port {public CellOffset cellOffset;public HashedString id;public LogicPortSpriteType spriteType;public string description;}public Port[] inputPortInfo,outputPortInfo;
    public int GetInputValue(HashedString id){return 5;}public int GetOutputValue(HashedString id){return 0;}
}
public class LogicGateBase:KMonoBehaviour {public CellOffset[] inputPortOffsets,outputPortOffsets,controlPortOffsets;}
public sealed class LogicCircuitNetwork {public int OutputValue;public bool IsBitActive(int b){return IsBitActive(b,OutputValue);}public static bool IsBitActive(int b,int v){return (v>>b&1)!=0;}}
public sealed class LogicCircuitManager {public LogicCircuitNetwork GetNetworkForCell(int c){Watch.Cell(c,"signal");return new LogicCircuitNetwork{OutputValue=1};}}
public sealed class CircuitManager {
    public const ushort INVALID_ID=65535;
    public ushort GetCircuitID(int c){Watch.Cell(c,"circuit");return 3;}
    public float GetWattsUsedByCircuit(ushort i){return 900;}
    public float GetWattsNeededWhenActive(ushort i){return 1200;}
    public float GetMaxSafeWattageForCircuit(ushort i){return 1000;}
    public float GetWattsGeneratedByCircuit(ushort i){return 600;}
    public float GetPotentialWattsGeneratedByCircuit(ushort i){return 600;}
    public float GetJoulesAvailableOnCircuit(ushort i){return 5000;}
}
public sealed class ConduitFlow {
    public struct ConduitContents {public SimHashes element;public float mass,temperature;public byte diseaseIdx;public int diseaseCount;}
    public bool HasConduit(int c){Watch.Cell(c,"pipe");return true;}
    public ConduitContents GetContents(int c){Watch.Cell(c,"contents");return new ConduitContents{element=SimHashes.Water,mass=c%2,temperature=293.17f,diseaseIdx=1,diseaseCount=c%2*77};}
}
public sealed class SolidConduitFlow {
    public struct ConduitContents {public HandleVector<int>.Handle pickupableHandle;}
    public bool HasConduit(int c){return true;}
    public ConduitContents GetContents(int c){Watch.Cell(c,"rail");return new ConduitContents{pickupableHandle=new HandleVector<int>.Handle{index=cargo.ContainsKey(c)?c:0}};}
    public readonly Dictionary<int,Pickupable> cargo=new Dictionary<int,Pickupable>();
    public Pickupable GetPickupable(HandleVector<int>.Handle h){return cargo[h.index];}
}
public sealed partial class Game {
    public static readonly Game Instance=new Game();
    public RoomProber roomProber=new RoomProber();public CircuitManager circuitManager=new CircuitManager();public LogicCircuitManager logicCircuitManager=new LogicCircuitManager();
    public ConduitFlow gasConduitFlow=new ConduitFlow(),liquidConduitFlow=new ConduitFlow();public SolidConduitFlow solidConduitFlow=new SolidConduitFlow();
}
public static partial class GameTags {
    public static readonly Tag Egg=new Tag("Egg"),Seed=new Tag("Seed"),Clothes=new Tag("Clothes"),Suit=new Tag("Suit"),IndustrialProduct=new Tag("IndustrialProduct"),
        IndustrialIngredient=new Tag("IndustrialIngredient"),ManufacturedMaterial=new Tag("ManufacturedMaterial"),TechComponents=new Tag("TechComponents"),
        MedicalSupplies=new Tag("MedicalSupplies"),Medicine=new Tag("Medicine"),Dead=new Tag("Dead"),Stored=new Tag("Stored"),StoredPrivate=new Tag("StoredPrivate"),
        Plant=new Tag("Plant"),Garbage=new Tag("Garbage"),BaseMinion=new Tag("BaseMinion"),Incapacitated=new Tag("Incapacitated");
    public static readonly Tag[] DisplayAsUnits={Seed,Egg};
}
public sealed class KPrefabID:KMonoBehaviour {
    public string id="";public List<string> tags=new List<string>();
    public Tag PrefabID(){return new Tag(id);}
    public bool HasTag(Tag t){return tags.Contains(t.Name);}
    // As in the installed game: all things of one type are equal.
    public override bool Equals(object o){var other=o as KPrefabID;return other && other.id==id;}
    public override int GetHashCode(){return id.GetHashCode();}
}
public static partial class Assets {public static GameObject GetPrefab(Tag t){var g=new GameObject{prefab=true};g.Add(new KSelectable{shown=t.Name=="HatchHard"?"Stone Hatch":t.Name});return g;}}
public sealed class KSelectable:KMonoBehaviour {public string shown="";public bool IsSelectable=true;public StatusItemGroup group;public StatusItemGroup GetStatusItemGroup(){return group;}public List<StatusItem> shows=new List<StatusItem>();public bool HasStatusItem(StatusItem s){return shows.Contains(s);}public string GetName(){return "<link=\"X\">"+shown+"</link>";}}
public sealed class PrimaryElement:KMonoBehaviour {
    public SimHashes ElementID;public float Mass=1,Units=1,Temperature=300;public byte DiseaseIdx=255;public int DiseaseCount;
    public Element Element{get{return ElementLoader.All[ElementID];}}
}
public struct PrioritySetting {public PriorityScreen.PriorityClass priority_class;public int priority_value;public PrioritySetting(PriorityScreen.PriorityClass c,int v){priority_class=c;priority_value=v;}}
public sealed partial class Prioritizable:KMonoBehaviour {
    public int value=5;public bool top;
    public bool idle;public bool IsPrioritizable(){return !idle;}
    public bool IsTopPriority(){return top;}
    public void SetMasterPriority(PrioritySetting s){
        if(s.Equals(GetMasterPriority()))return;
        Changing();value=s.priority_value;top=s.priority_class==PriorityScreen.PriorityClass.topPriority;
        if(onPriorityChanged!=null)onPriorityChanged(s);
    }
    public PrioritySetting GetMasterPriority(){return new PrioritySetting(top?PriorityScreen.PriorityClass.topPriority:PriorityScreen.PriorityClass.basic,value);}
}
public sealed class WiltCondition:KMonoBehaviour {public bool wilting;public bool IsWilting(){return wilting;}public string causes="";public string WiltCausesString(){return causes;}}
public sealed class Growing:KMonoBehaviour {
    public float grown;public bool growing=true;
    public bool IsGrown(){return grown>=1;}
    public bool IsGrowing(){return growing;}
    public float PercentOfCurrentHarvest(){return grown;}
}
public sealed class ReceptacleMonitor:KMonoBehaviour {public bool Replanted,working=true;public bool HasOperationalReceptacle(){return working;}public PlantablePlot Plot;public PlantablePlot GetReceptacle(){return Plot;}}
public sealed class Edible:KMonoBehaviour {public float Calories;}
public sealed class Equippable:KMonoBehaviour {}
public sealed partial class Pickupable:KMonoBehaviour {public Component storage;public bool IsEntombed;}
public sealed partial class Diggable:Workable {}
public sealed class Moppable:Workable {}
public sealed class OccupyArea:KMonoBehaviour {public ObjectLayer[] objectLayers;public CellOffset[] OccupiedCellsOffsets;}
public sealed partial class MinionIdentity:KMonoBehaviour {public string GetProperName(){return GetComponent<KSelectable>().GetName();}public Equipment equipment=new Equipment();public Equipment GetEquipment(){return equipment;}public HashedString personalityResourceId=new HashedString("Ada");}
public class Brain:KMonoBehaviour {}
public sealed class CreatureBrain:Brain {public Tag species;}
public static partial class Components {
    public sealed class Cmps<T> {public List<T> Items=new List<T>();public List<T> GetWorldItems(int world,bool more){return Items;}}
    public static readonly Cmps<MinionIdentity> LiveMinionIdentities=new Cmps<MinionIdentity>();
    public static readonly Cmps<Brain> Brains=new Cmps<Brain>();
    public static readonly Cmps<Telepad> Telepads=new Cmps<Telepad>();
}

// The Daily Reports. An entry adds up as in the game: a value with a context counts for the whole line and for its context.
public sealed class ReportManager {
    public delegate string FormattingFn(float v);
    public delegate string GroupFormattingFn(float v,float n);
    public enum ReportType {DuplicantHeader,CaloriesCreated,StressDelta,LevelUp,DiseaseStatus,DiseaseAdded,ToiletIncident,ChoreStatus,TimeSpentHeader,TimeSpent,WorkTime,TravelTime,PersonalTime,IdleTime,
        BaseHeader,ContaminatedOxygenFlatulence,ContaminatedOxygenToilet,ContaminatedOxygenSublimation,OxygenCreated,EnergyCreated,EnergyWasted,DomesticatedCritters,WildCritters,RocketsInFlight}
    public sealed class ReportGroup {public FormattingFn formatfn;public GroupFormattingFn groupFormatfn;public ReportEntry.Order posNoteOrder=ReportEntry.Order.Descending,negNoteOrder=ReportEntry.Order.Descending;}
    public sealed class ReportEntry {
        public enum Order {Unordered,Ascending,Descending}
        public struct Note {public string note;public float value;public Note(string n,float v){note=n;value=v;}}
        public ReportType reportType;public string context;public List<ReportEntry> contextEntries=new List<ReportEntry>();
        readonly List<Note> notes=new List<Note>();
        public float Positive,Negative;public float Net{get{return Positive+Negative;}}
        public void Count(float v,string note){
            if(v>0)Positive+=v;else Negative+=v;
            int i=notes.FindIndex(n=>n.note==note);
            if(i<0)notes.Add(new Note(note,v));else notes[i]=new Note(note,notes[i].value+v);
        }
        public void CollectNotes(List<Note> to){to.AddRange(notes);}
        public static void Sort(List<Note> list,Order o){if(o!=Order.Unordered)list.Sort((a,b)=>o==Order.Ascending?a.value.CompareTo(b.value):b.value.CompareTo(a.value));}
    }
    public sealed class DailyReport {public int day;public List<ReportEntry> reportEntries=new List<ReportEntry>();}
    public static readonly ReportManager Instance=new ReportManager();
    readonly List<DailyReport> closed=new List<DailyReport>();
    DailyReport open=new DailyReport{day=1};
    public DailyReport TodaysReport{get{return open;}}
    public DailyReport FindReport(int day){return closed.Concat(new[]{open}).FirstOrDefault(r=>r.day==day);}
    public void Night(){closed.Add(open);open=new DailyReport{day=open.day+1};}
    public void Log(ReportType type,float v,string note,string context){
        var e=open.reportEntries.FirstOrDefault(o=>o.reportType==type);
        if(e==null)open.reportEntries.Add(e=new ReportEntry{reportType=type});
        e.Count(v,note);
        if(context==null)return;
        var c=e.contextEntries.FirstOrDefault(o=>o.context==context);
        if(c==null)e.contextEntries.Add(c=new ReportEntry{reportType=type,context=context});
        c.Count(v,note);
    }
    static string Scaled(float v,string small,string big){return Math.Abs(v)>=1000?(v/1000).ToString("#,##0.#")+" "+big:v.ToString(small=="J"?"0.0":"0.#")+" "+small;}
    static string Percent(float v){return v.ToString("0.#")+"%";}
    public readonly Dictionary<ReportType,ReportGroup> ReportGroups=new Dictionary<ReportType,ReportGroup>();
    ReportManager(){
        foreach(ReportType t in Enum.GetValues(typeof(ReportType)))ReportGroups[t]=new ReportGroup{formatfn=v=>v.ToString()};
        ReportGroups[ReportType.CaloriesCreated].formatfn=v=>(v/1000).ToString("#,##0.#")+" kcal";
        ReportGroups[ReportType.StressDelta].formatfn=Percent;
        ReportGroups[ReportType.OxygenCreated].formatfn=v=>Scaled(v*1000,"g","kg");
        ReportGroups[ReportType.EnergyCreated].formatfn=ReportGroups[ReportType.EnergyWasted].formatfn=v=>Scaled(v,"J","kJ");
        foreach(var t in new[]{ReportType.WorkTime,ReportType.TravelTime,ReportType.PersonalTime,ReportType.IdleTime}){
            ReportGroups[t].formatfn=v=>Percent(v/600*100);ReportGroups[t].groupFormatfn=(v,n)=>Percent(v/n/600*100);
        }
    }
}

// The colony: a strip of floor with one of most things. "hidden" adds other things behind the fog, which starts at x=30.
// To its right, without a gap, a planetoid (7, whose top four rows the game still hides), a small one (5) and the inside of a rocket (3).
public static partial class Program {
    static void World(int id,int left,int right,int top,int hidden){
        var w=new WorldContainer{id=id,IsDiscovered=id==0,minimumBounds=new Vector2(left,0),maximumBounds=new Vector2(right,top-hidden)};
        new GameObject{prefab=true}.Add(w);w.gameObject.Add(new ClusterGridEntity{Name="<link=\"X\">World "+id+"</link>"});
        ClusterManager.Instance.WorldContainers.Insert(0,w);                // home is not the first in the list
        for(int x=left;x<=right;x++)for(int y=0;y<=top;y++)Grid.WorldIdx[Grid.XYToCell(x,y)]=(byte)id;
    }
    // Things that happen between two readings: discover=<world>@<cycle>, rename=<world>, board=<world>@<cycle>, leave=<world>, scrap=<world>,
    // reveal=<x>,<y>,<w>,<h>, person=<name>,<x>,<y>, food=<world>,<calories>, alert=<title>,<type>,<world or ->, clear=<title>, again=<title>,<time>,
    // now=<cycle>,<seconds>, tech=<name>,<part>, print=<seconds or ready or off or over>, vitals=<name>,<stress>,<health>,<morale>
    static readonly Dictionary<string,Notification> notes=new Dictionary<string,Notification>();
    static float F(string s){return Single.Parse(s,System.Globalization.CultureInfo.InvariantCulture);}
    static void Person(string name,int x,int y){
        var g=Thing("Minion",name,x,y,Box(1,1));
        g.Add(new Vitals{stress=12.4f,health=99.6f,morale=7});
        var group=g.GetComponent<KSelectable>().group=new StatusItemGroup();
        foreach(var e in new[]{"Metabolism|Hungry","Main|<b>Idle</b>","|No category"}){
            var p=e.Split('|');
            group.all.Add(new StatusItemGroup.Entry{item=new StatusItem{Id=p[1]},category=p[0]==""?null:new StatusItemCategory{Id=p[0]},text=p[1]});
        }
        group.all.Add(new StatusItemGroup.Entry{item=new StatusItem{showInHoverCardOnly=true},text="Hover only"});
        Components.LiveMinionIdentities.Items.Add(g.Add(new MinionIdentity()));
    }
    static bool StatusEvent(string what,string[] n){
        var screen=NotificationScreen.Instance.Shown();
        switch(what){
            case "person":Person(n[0],Int32.Parse(n[1]),Int32.Parse(n[2]));return true;
            case "food":ClusterManager.Instance.WorldContainers.First(o=>o.id==Int32.Parse(n[0])).food=F(n[1]);return true;
            case "alert":
                var note=new Notification{titleText=n[0],Type=(NotificationType)Enum.Parse(typeof(NotificationType),n[1])};
                if(n[2]!="-"){
                    var w=ClusterManager.Instance.WorldContainers.First(o=>o.id==Int32.Parse(n[2]));
                    note.clickFocus=new GameObject{prefab=true,cell=Grid.XYToCell((int)w.minimumBounds.x,0)}.Add(new Transform());
                }
                screen.Add(note);notes[n[0]]=note;return true;
            case "clear":screen.RemoveAll(o=>o.titleText==n[0]);return true;
            case "again":screen.Remove(notes[n[0]]);notes[n[0]].GameTime=F(n[1]);screen.Add(notes[n[0]]);return true;
            case "now":GameClock.Instance.cycle=Int32.Parse(n[0]);GameClock.Instance.seconds=F(n[1]);return true;
            case "tech":Research.Instance.active=new TechInstance{tech=new Tech{Name="<link=\"X\">"+n[0]+"</link>"},part=F(n[1])};return true;
            case "print":
                Immigration.Instance.ImmigrantsAvailable=n[0]=="ready";GameFlowManager.Instance.over=n[0]=="over";
                Components.Telepads.Items[0].GetComponent<Operational>().IsOperational=n[0]!="off";
                if(Char.IsDigit(n[0][0]))Immigration.Instance.left=F(n[0]);
                return true;
            case "vitals":
                var v=Components.LiveMinionIdentities.Items.Select(m=>m.gameObject).First(g=>g.GetComponent<KSelectable>().shown==n[0]).GetComponent<Vitals>();
                v.stress=F(n[1]);v.health=F(n[2]);v.morale=F(n[3]);return true;
        }
        return false;
    }
    // log=<report type>,<value>,<note>[,<context>] in the open report, night=<how many>, culture=<name>
    static bool ReportEvent(string what,string[] n){
        switch(what){
            case "log":ReportManager.Instance.Log((ReportManager.ReportType)Enum.Parse(typeof(ReportManager.ReportType),n[0]),F(n[1]),n[2],n.Length>3?n[3]:null);return true;
            case "night":for(int i=0;i<Int32.Parse(n[0]);i++)ReportManager.Instance.Night();return true;
            case "culture":System.Threading.Thread.CurrentThread.CurrentCulture=new System.Globalization.CultureInfo(n[0]);return true;
        }
        return false;
    }
    static bool Happens(string what){
        var p=what.Split('=');
        if(p.Length==1)return false;
        var n=p[1].Split(',','@');
        if(p[0]=="reveal"){
            for(int x=0;x<Int32.Parse(n[2]);x++)for(int y=0;y<Int32.Parse(n[3]);y++)Grid.Visible[Grid.XYToCell(Int32.Parse(n[0])+x,Int32.Parse(n[1])+y)]=255;
            return true;
        }
        if(StatusEvent(p[0],n) || ReportEvent(p[0],n))return true;
        var w=ClusterManager.Instance.WorldContainers.First(o=>o.id==Int32.Parse(n[0]));
        if(p[0]=="rename")w.GetComponent<ClusterGridEntity>().Name="Renamed";
        else if(p[0]=="leave")w.IsDiscovered=false;
        else if(p[0]=="scrap")ClusterManager.Instance.WorldContainers.Remove(w);
        else{w.IsDiscovered=true;w.IsModuleInterior=p[0]=="board";if(n.Length>1)w.DiscoveryTimestamp=Single.Parse(n[1]);}
        return true;
    }
    static readonly CellOffset one=new CellOffset(0,0);
    static CellOffset[] Box(int w,int h){return Enumerable.Range(0,w*h).Select(i=>new CellOffset(i%w,i/w)).ToArray();}
    static GameObject Thing(string id,string name,int x,int y,CellOffset[] shape){
        var g=new GameObject{name=id,cell=Grid.XYToCell(x,y)};
        g.footprint=shape.Select(o=>Grid.OffsetCell(g.cell,o)).ToArray();
        g.Add(new KPrefabID{id=id});g.Add(new KSelectable{shown=name});g.Add(new PrimaryElement{ElementID=SimHashes.Cuprite});
        UnityEngine.Object.World.Add(g);
        return g;
    }
    static GameObject Build(string id,string name,int x,int y,int w,int h,bool planned,Action<BuildingDef> set){
        var def=new BuildingDef{PrefabID=id,Name="<link=\"X\">"+name+"</link>",PlacementOffsets=Box(w,h)};
        if(set!=null)set(def);
        var g=Thing(id,name,x,y,def.PlacementOffsets);
        g.Add(new Prioritizable());
        if(planned){g.Add(new BuildingUnderConstruction{Def=def});g.Add(new Constructable());}
        else{g.Add(new BuildingComplete{Def=def});g.Add(new Deconstructable());}
        return g;
    }
    static void Colony(int at,bool rest){
        Build("Tile","Tile",at,10,1,1,false,d=>{d.IsFoundation=true;d.ObjectLayer=ObjectLayer.FoundationTile;});
        Build("Bed","Cot",at,11,2,2,false,null).GetComponent<Deconstructable>().chore=new Chore{id=70};
        Build("InsulationTile","Insulated Tile",at+2,10,1,1,true,d=>{d.IsFoundation=true;d.ObjectLayer=ObjectLayer.FoundationTile;});
        Build("Wire","Wire",at,13,1,1,false,d=>d.ObjectLayer=ObjectLayer.Wire).Add(new KAnimGraphTileVisualizer{Connections=(UtilityConnections)3});
        Build("LiquidConduit","Liquid Pipe",at+1,13,1,1,false,d=>d.ObjectLayer=ObjectLayer.LiquidConduit).Add(new KAnimGraphTileVisualizer{Connections=(UtilityConnections)2});
        Build("LiquidConduit","Liquid Pipe",at+2,13,1,1,true,d=>d.ObjectLayer=ObjectLayer.LiquidConduit).Add(new KAnimGraphTileVisualizer{Connections=(UtilityConnections)1});
        Build("LiquidConduitBridge","Liquid Bridge",at,15,3,1,false,d=>{d.ObjectLayer=ObjectLayer.LiquidConduitConnection;d.input=one;d.output=new CellOffset(2,0);
            d.BuildingComplete.Add(new ConduitBridge{type=ConduitType.Liquid});});
        Build("WireBridge","Wire Bridge",at,16,3,1,false,d=>{d.ObjectLayer=ObjectLayer.WireConnectors;d.BuildingComplete.Add(new WireUtilityNetworkLink{link1=one,link2=new CellOffset(2,0)});});
        Build("Battery","Battery",at,17,1,2,false,d=>{d.needs="power-in";d.BuildingComplete.Add(new Battery());}).Add(new Battery{JoulesAvailable=100,Capacity=10000});
        Build("LiquidPump","Liquid Pump",at+1,17,2,2,true,d=>{d.needs="power-in liquid-out";d.output=new CellOffset(1,1);
            d.BuildingComplete.Add(new LogicPorts{inputPortInfo=new[]{new LogicPorts.Port()}});});
        var plant=Thing("BasicSingleHarvestPlant","Mealwood",at,20,Box(1,2));
        plant.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,2)});plant.Add(new Growing{grown=.75f});plant.Add(new ReceptacleMonitor());plant.Add(new Harvestable()).Mark(80);
        var root=Thing("BasicForagePlantPlanted","Buried Muckroot",at+1,20,Box(1,1));                    // without the Plant tag, as in the game
        root.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,1)});root.Add(new Uprootable()).Mark(81);
        var geyser=Thing("Geyser","Cool Steam Vent",at,23,Box(2,2));
        geyser.Add(new OccupyArea{OccupiedCellsOffsets=Box(2,2),objectLayers=new[]{ObjectLayer.Building}});
        Thing("Digging","",at+2,9,Box(1,1)).Add(new Diggable());
        foreach(var kg in new[]{400f,200f}){
            var pile=Thing("Cuprite","Copper Ore",at+1,22,Box(1,1));
            pile.Add(new Pickupable());pile.Add(new Clearable()).Mark(9);
            var pe=pile.GetComponent<PrimaryElement>();pe.Mass=kg;pe.DiseaseIdx=1;pe.DiseaseCount=50;
            if(kg==200){pile.GetComponent<KPrefabID>().tags.Add("Garbage");pile.GetComponent<Clearable>().Flag(true);}
        }
        if(!rest)return;
        var hatch=Thing("HatchHard","Stone Hatch",at+2,22,Box(1,1));
        hatch.Add(new Pickupable());hatch.Add(new CreatureBrain{species=new Tag("HatchSpecies")});Components.Brains.Items.Add(hatch.GetComponent<CreatureBrain>());
        var ada=Thing("Minion","Ada",at+2,20,Box(1,2));
        ada.Add(new Pickupable());Components.LiveMinionIdentities.Items.Add(ada.Add(new MinionIdentity()));
    }
    public static int Main(string[] a){
        // .NET fills static fields at some time before they are used, and some of them hold objects. All at once, so that every run gives an object the same number.
        foreach(var type in typeof(Program).Assembly.GetTypes())if(!type.ContainsGenericParameters)System.Runtime.CompilerServices.RuntimeHelpers.RunClassConstructor(type.TypeHandle);
        foreach(var e in new[]{"Oxygen|Oxygen|Gas|Breathable","SandStone|Sandstone|Solid|BuildableRaw","Cuprite|Copper Ore|Solid|Metal","Water|Water|Liquid|Liquid","Obsidian|Obsidian|Solid|BuildableRaw","Vacuum|Vacuum|Vacuum|","Milk|Brackene|Liquid|Liquid"}){
            var p=e.Split('|');ElementLoader.Add((SimHashes)Enum.Parse(typeof(SimHashes),p[0]),p[1],p[2],p[3]);
        }
        ElementLoader.All[SimHashes.SandStone].hardness=10;ElementLoader.All[SimHashes.Obsidian].hardness=150;
        TUNING.BUILDINGS.Menu("Base","Tile","InsulationTile");TUNING.BUILDINGS.Menu("Furniture","Bed");
        TUNING.BUILDINGS.Menu("Power","Battery","Wire","WireBridge");TUNING.BUILDINGS.Menu("Plumbing","LiquidPump","LiquidConduit","LiquidConduitBridge");
        for(int c=0;c<Grid.WidthInCells*Grid.HeightInCells;c++){
            var at=Grid.CellToXY(c);bool floor=at.y<11,secret=a[0]=="hidden" && at.x>=30 && at.x<64;
            Grid.Element[c]=ElementLoader.All[floor || secret?SimHashes.SandStone:SimHashes.Oxygen];
            Grid.Solid[c]=floor || secret;Grid.Mass[c]=1;Grid.Temperature[c]=secret?900:300;Grid.DiseaseIdx[c]=255;
            Grid.Visible[c]=(byte)(at.x<30?255:0);Grid.WorldIdx[c]=255;
        }
        World(0,0,63,59,0);World(7,64,103,63,4);World(5,104,123,20,0);World(3,124,131,20,0);
        var pod=Thing("Headquarters","Printing Pod",25,30,Box(1,1));
        pod.Add(new Operational());Components.Telepads.Items.Add(pod.Add(new Telepad()));
        Colony(20,true);
        Colony(28,false);                                                 // reaches one or two columns into the fog
        if(a[0]=="hidden")Colony(32,true);
        Build("Bed","Cot",63,30,2,2,false,null);                          // at home, but as wide as if it reached into the next planetoid
        Build("Bed","Cot",80,20,2,2,false,null);
        Thing("Cuprite","Copper Ore",110,5,Box(1,1)).Add(new Pickupable());
        var worlds=new BenchRun.Worlds();
        var reader=new BenchRun.MapReader(worlds);var colony=new BenchRun.StatusReader(worlds);
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        string start=reader.Start();
        Console.WriteLine(start);
        foreach(var q in a.Skip(1)){
            if(Halted(q) || Saving(worlds,q) || Judging(worlds,reader,q) || Ordering(worlds,reader,q) || Inspected(worlds,reader,q) || Configured(worlds,reader,q) || Worked(worlds,q) || Stocked(worlds,q) || Listed(worlds,q) || Researched(q) || Learned(worlds,reader,q) || Choosing(worlds,reader,q) || Scheduled(worlds,reader,q) || Printed(worlds,q) || Dug(worlds,q) || Placing(worlds,reader,q) || Taking(worlds,reader,q) || Removing(worlds,reader,q) || Ranking(worlds,reader,q) || Reaping(worlds,reader,q) || Sweeping(worlds,reader,q) || Moving(worlds,reader,q) || Advancing(worlds,reader,q) || Mopping(worlds,q) || Happens(q))continue;
            // <world>,<left>,<bottom>,<width>,<height> is a map, <world>:<sections> a status, and reports|<cycles>|<metrics>|<expand> the Daily Reports
            Watch.On=true;
            string text=q.StartsWith("reports|")?BenchRun.ReportReader.Read(("s|get_"+q).Split('|')):q.Contains(':')?colony.Read(("s|get_status|"+q.Replace(':','|')).Split('|')):reader.Read(("s|get_map|"+q.Replace(',','|')).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
        }
        foreach(var leak in Watch.Leaks.Distinct())Console.WriteLine("LEAK "+leak);
        return Watch.Leaks.Count==0?0:3;
    }
}
