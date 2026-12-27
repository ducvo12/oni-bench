// Stand-ins for the game classes that game/MapReader.cs uses, so that file itself can run offline. Written for the tests, not taken from the game.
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
    public static void Cell(int c,string what){if(On && Grid.Visible[c]==0)Leaks.Add(what+" of hidden cell "+c);}
    public static void Part(GameObject go,Type t){
        if(!On || go.prefab || placing.Contains(t.Name) || go.Cells().Any(c=>Grid.Visible[c]!=0))return;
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
    public struct Color {}
    public struct Vector2 {public float x,y;public Vector2(float a,float b){x=a;y=b;}}
    public static class Mathf {
        public static float Max(float a,float b){return Math.Max(a,b);}
        public static int Clamp(int v,int a,int b){return Math.Min(b,Math.Max(a,v));}
        public static int FloorToInt(float v){return (int)Math.Floor(v);}
        public static int RoundToInt(float v){return (int)Math.Round(v);}
    }
    public class Object {
        static int last;
        readonly int id=++last;
        public string name="";
        public static readonly List<GameObject> World=new List<GameObject>();
        public int GetInstanceID(){return id;}
        public static implicit operator bool(Object o){return !ReferenceEquals(o,null);}
        public static T[] FindObjectsByType<T>(FindObjectsSortMode m) where T:Component {
            return World.SelectMany(g=>g.parts.OfType<T>()).ToArray();
        }
    }
    public sealed class GameObject:Object {
        public readonly List<Component> parts=new List<Component>();
        public int cell;
        public bool prefab;
        public int[] footprint=new int[0];
        public IEnumerable<int> Cells(){return footprint.Length==0?new[]{cell}:footprint;}
        public T Add<T>(T part) where T:Component {part.gameObject=this;parts.Add(part);return part;}
        public T GetComponent<T>(){Watch.Part(this,typeof(T));return parts.OfType<T>().FirstOrDefault();}
        public T[] GetComponents<T>(){Watch.Part(this,typeof(T));return parts.OfType<T>().ToArray();}
    }
    public class Component:Object {
        public GameObject gameObject;
        public T GetComponent<T>(){return gameObject.GetComponent<T>();}
    }
}
public class KMonoBehaviour:Component {}
public struct Vector2I {public int x,y;}
public struct CellOffset {public int x,y;public CellOffset(int a,int b){x=a;y=b;}}
public struct Tag {
    public string Name;
    public Tag(string n){Name=n;}
    public static bool operator==(Tag a,Tag b){return a.Name==b.Name;}
    public static bool operator!=(Tag a,Tag b){return a.Name!=b.Name;}
    public override bool Equals(object o){return o is Tag && (Tag)o==this;}
    public override int GetHashCode(){return Name.GetHashCode();}
}
public struct HashedString {
    string s;
    public HashedString(string n){s=n;}
    public static bool operator==(HashedString a,HashedString b){return a.s==b.s;}
    public static bool operator!=(HashedString a,HashedString b){return a.s!=b.s;}
    public override bool Equals(object o){return false;}
    public override int GetHashCode(){return 0;}
}
public sealed class LocString {public string text;public static implicit operator LocString(string s){return new LocString{text=s};}}
public sealed class StringEntry {public string String;}
public static class Strings {
    public static bool TryGet(string key,out StringEntry e){e=key.EndsWith(".HATCHSPECIES")?new StringEntry{String="<link=\"HATCH\">Hatches</link>"}:null;return e!=null;}
}
namespace STRINGS {public static class UI {public static class OVERLAYS {public static class OXYGEN {
    public static readonly LocString LEGEND1="1",LEGEND2="2",LEGEND3="3",LEGEND4="4";}}}}
namespace TUNING {
    public static class POWER {public const float FLOAT_FUDGE_FACTOR=0.5f;}
    public static class BUILDINGS {
        public sealed class Plan {public HashedString category;public List<KeyValuePair<string,string>> buildingAndSubcategoryData=new List<KeyValuePair<string,string>>();}
        public static readonly List<Plan> PLANORDER=new List<Plan>();
        public static void Menu(string category,params string[] ids){
            PLANORDER.Add(new Plan{category=new HashedString(category),buildingAndSubcategoryData=ids.Select(i=>new KeyValuePair<string,string>(i,"")).ToList()});
        }
    }
}
public enum SimHashes {Oxygen,Vacuum,SandStone,Cuprite,Water,Creature,Polypropylene,HardPolypropylene}
public sealed class Element {
    public SimHashes id;public string name;public Tag tag,materialCategory;public string state;public string[] tags=new string[0];
    public bool IsVacuum{get{return state=="Vacuum";}}
    public bool IsGas{get{return state=="Gas";}}
    public bool IsLiquid{get{return state=="Liquid";}}
    public bool HasTag(Tag t){return tags.Contains(t.Name);}
}
public static class ElementLoader {
    public static readonly Dictionary<SimHashes,Element> All=new Dictionary<SimHashes,Element>();
    public static void Add(SimHashes id,string name,string state,string category){
        All[id]=new Element{id=id,name="<link=\"X\">"+name+"</link>",state=state,tag=new Tag(id.ToString()),materialCategory=new Tag(category)};
    }
    public static Element FindElementByHash(SimHashes id){return All[id];}
}
public static class Grid {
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
public sealed class WorldContainer:KMonoBehaviour {
    public int id;public string worldName="";public bool IsDiscovered,IsModuleInterior;public float DiscoveryTimestamp;public Vector2 minimumBounds,maximumBounds;
}
// Without activeWorld: the reader must not depend on what the game shows.
public sealed class ClusterManager {
    public static readonly ClusterManager Instance=new ClusterManager();
    public List<WorldContainer> WorldContainers=new List<WorldContainer>();
    public WorldContainer GetStartWorld(){return WorldContainers.First(w=>w.id==0);}
}
public static class DlcManager {public static bool IsExpansion1Active(){return true;}public static bool FeatureRadiationEnabled(){return true;}}
public static class GameUtil {
    public static GameObject GetTelepad(int world){return UnityEngine.Object.World.First(g=>g.name=="Headquarters");}
    public static void GetBreathableLegend(Element e,float mass,out Color c,out LocString l){c=new Color();l=e.id==SimHashes.Oxygen?STRINGS.UI.OVERLAYS.OXYGEN.LEGEND1:STRINGS.UI.OVERLAYS.OXYGEN.LEGEND4;}
    public static float GetDecorAtCell(int c){Watch.Cell(c,"decor");return 12.4f;}
}
public sealed class RoomType {public string Id;}
public sealed class Room {public RoomType roomType;}
public sealed class CavityInfo {public Room room;}
public sealed class RoomProber {public CavityInfo GetCavityForCell(int c){Watch.Cell(c,"room");return c%Grid.WidthInCells==20?new CavityInfo{room=new Room{roomType=new RoomType{Id="Barracks"}}}:null;}}
public sealed class Disease {public string Name;}
public sealed class Diseases {
    public Disease FoodGerms=new Disease{Name="Food Poisoning"},SlimeGerms=new Disease{Name="Slimelung"},PollenGerms=new Disease(),ZombieSpores=new Disease(),RadiationPoisoning=new Disease();
    public Disease this[int i]{get{return i==0?FoodGerms:SlimeGerms;}}
}
public sealed class Db {static readonly Db db=new Db();public static Db Get(){return db;}public Diseases Diseases=new Diseases();}
public enum ObjectLayer {Building=1,Backwall=2,FoundationTile=9,GasConduit=12,LiquidConduit=16,LiquidConduitConnection=19,SolidConduit=20,Wire=26,WireConnectors=29,LogicGate=30,LogicWire=31}
public enum ConduitType {None,Gas,Liquid,Solid}
public enum Orientation {Neutral}
public interface ISecondaryInput {bool HasSecondaryConduitType(ConduitType t);CellOffset GetSecondaryConduitOffset(ConduitType t);}
public interface ISecondaryOutput {bool HasSecondaryConduitType(ConduitType t);CellOffset GetSecondaryConduitOffset(ConduitType t);}
public sealed class BuildingDef {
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
    public Orientation Orientation{get{return Orientation.Neutral;}}
    public CellOffset GetRotatedOffset(CellOffset o){return o;}
    int At(CellOffset o){return Grid.OffsetCell(gameObject.cell,o);}
    public int GetUtilityInputCell(){return At(Def.input);}
    public int GetUtilityOutputCell(){return At(Def.output);}
    public int GetPowerInputCell(){return At(Def.powerIn);}
    public int GetPowerOutputCell(){return At(Def.powerOut);}
}
public sealed class BuildingComplete:Building {}
public sealed class BuildingUnderConstruction:Building {}
public sealed class Constructable:KMonoBehaviour {}
public sealed class Door:KMonoBehaviour {}
public sealed class SimCellOccupier:KMonoBehaviour {}
public class Chore {public int id;}
public sealed class Deconstructable:KMonoBehaviour {public Chore chore;public bool IsMarkedForDeconstruction(){return chore!=null;}}
public sealed class Uprootable:KMonoBehaviour {Chore chore;public void Mark(int id){chore=new Chore{id=id};}public bool IsMarkedForUproot{get{return chore!=null;}}}
public sealed class Harvestable:KMonoBehaviour {Chore chore;public void Mark(int id){chore=new Chore{id=id};}public bool HasChore(){return chore!=null;}public bool CanBeHarvested;}
public struct HandleVector<T> {public struct Handle {public int index;public bool IsValid(){return index!=0;}}}
public sealed class Clearable:KMonoBehaviour {HandleVector<int>.Handle clearHandle;public void Mark(int n){clearHandle=new HandleVector<int>.Handle{index=n};}public int Now(){return clearHandle.index;}}
public class UtilityNetworkLink:KMonoBehaviour {public CellOffset link1,link2;public void GetCells(int cell,Orientation o,out int a,out int b){a=Grid.OffsetCell(cell,link1);b=Grid.OffsetCell(cell,link2);}}
public sealed class WireUtilityNetworkLink:UtilityNetworkLink {}
public sealed class LogicUtilityNetworkLink:UtilityNetworkLink {}
public sealed class ConduitBridge:KMonoBehaviour {public ConduitType type;}
public sealed class SolidConduitBridge:KMonoBehaviour {}
public sealed class KAnimGraphTileVisualizer:KMonoBehaviour {public int Connections;}
public sealed class Battery:KMonoBehaviour {public float JoulesAvailable,Capacity;}
public sealed class PowerTransformer:KMonoBehaviour {}
public sealed class LogicWire:KMonoBehaviour {public enum BitDepth {OneBit,FourBit}public BitDepth MaxBitDepth;}
public sealed class LogicPorts:KMonoBehaviour {public struct Port {public CellOffset cellOffset;}public Port[] inputPortInfo,outputPortInfo;}
public class LogicGateBase:KMonoBehaviour {public CellOffset[] inputPortOffsets,outputPortOffsets,controlPortOffsets;}
public sealed class LogicCircuitNetwork {public int OutputValue;public bool IsBitActive(int b){return (OutputValue>>b&1)!=0;}}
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
    public struct ConduitContents {public SimHashes element;public float mass;}
    public bool HasConduit(int c){Watch.Cell(c,"pipe");return true;}
    public ConduitContents GetContents(int c){Watch.Cell(c,"contents");return new ConduitContents{element=SimHashes.Water,mass=c%2};}
}
public sealed class SolidConduitFlow {
    public struct ConduitContents {public HandleVector<int>.Handle pickupableHandle;}
    public bool HasConduit(int c){return true;}
    public ConduitContents GetContents(int c){Watch.Cell(c,"rail");return new ConduitContents();}
    public Pickupable GetPickupable(HandleVector<int>.Handle h){return null;}
}
public sealed class Game {
    public static readonly Game Instance=new Game();
    public RoomProber roomProber=new RoomProber();public CircuitManager circuitManager=new CircuitManager();public LogicCircuitManager logicCircuitManager=new LogicCircuitManager();
    public ConduitFlow gasConduitFlow=new ConduitFlow(),liquidConduitFlow=new ConduitFlow();public SolidConduitFlow solidConduitFlow=new SolidConduitFlow();
}
public static class GameTags {
    public static readonly Tag Egg=new Tag("Egg"),Seed=new Tag("Seed"),Clothes=new Tag("Clothes"),Suit=new Tag("Suit"),IndustrialProduct=new Tag("IndustrialProduct"),
        IndustrialIngredient=new Tag("IndustrialIngredient"),ManufacturedMaterial=new Tag("ManufacturedMaterial"),TechComponents=new Tag("TechComponents"),
        MedicalSupplies=new Tag("MedicalSupplies"),Medicine=new Tag("Medicine"),Dead=new Tag("Dead"),Stored=new Tag("Stored"),StoredPrivate=new Tag("StoredPrivate"),
        Plant=new Tag("Plant"),Garbage=new Tag("Garbage");
    public static readonly Tag[] DisplayAsUnits={Seed,Egg};
}
public sealed class KPrefabID:KMonoBehaviour {
    public string id="";public List<string> tags=new List<string>();
    public Tag PrefabID(){return new Tag(id);}
    public bool HasTag(Tag t){return tags.Contains(t.Name);}
}
public static class Assets {public static GameObject GetPrefab(Tag t){var g=new GameObject{prefab=true};g.Add(new KSelectable{shown=t.Name=="HatchHard"?"Stone Hatch":t.Name});return g;}}
public sealed class KSelectable:KMonoBehaviour {public string shown="";public bool IsSelectable=true;public string GetName(){return "<link=\"X\">"+shown+"</link>";}}
public sealed class PrimaryElement:KMonoBehaviour {
    public SimHashes ElementID;public float Mass=1,Units=1;public byte DiseaseIdx=255;public int DiseaseCount;
    public Element Element{get{return ElementLoader.All[ElementID];}}
}
public sealed class PrioritySetting {public int priority_value;}
public sealed class Prioritizable:KMonoBehaviour {
    public int value=5;public bool top;
    public bool IsPrioritizable(){return true;}
    public bool IsTopPriority(){return top;}
    public PrioritySetting GetMasterPriority(){return new PrioritySetting{priority_value=value};}
}
public sealed class WiltCondition:KMonoBehaviour {public bool wilting;public bool IsWilting(){return wilting;}}
public sealed class Growing:KMonoBehaviour {
    public float grown;public bool growing=true;
    public bool IsGrown(){return grown>=1;}
    public bool IsGrowing(){return growing;}
    public float PercentOfCurrentHarvest(){return grown;}
}
public sealed class ReceptacleMonitor:KMonoBehaviour {public bool Replanted;}
public sealed class Edible:KMonoBehaviour {public float Calories;}
public sealed class Equippable:KMonoBehaviour {}
public sealed class Pickupable:KMonoBehaviour {public UnityEngine.Object storage;public bool IsEntombed;}
public sealed class Diggable:KMonoBehaviour {}
public sealed class Moppable:KMonoBehaviour {}
public sealed class OccupyArea:KMonoBehaviour {public ObjectLayer[] objectLayers;public CellOffset[] OccupiedCellsOffsets;}
public sealed class MinionIdentity:KMonoBehaviour {}
public class Brain:KMonoBehaviour {}
public sealed class CreatureBrain:Brain {public Tag species;}
public static class Components {
    public sealed class Cmps<T> {public List<T> Items=new List<T>();}
    public static readonly Cmps<MinionIdentity> LiveMinionIdentities=new Cmps<MinionIdentity>();
    public static readonly Cmps<Brain> Brains=new Cmps<Brain>();
}

// The colony: a strip of floor with one of most things. "hidden" adds other things behind the fog, which starts at x=30.
// To its right, without a gap, a planetoid (7, whose top four rows the game still hides), a small one (5) and the inside of a rocket (3).
public static class Program {
    static void World(int id,int left,int right,int top,int hidden){
        var w=new WorldContainer{id=id,IsDiscovered=id==0,minimumBounds=new Vector2(left,0),maximumBounds=new Vector2(right,top-hidden)};
        ClusterManager.Instance.WorldContainers.Insert(0,w);                // home is not the first in the list
        for(int x=left;x<=right;x++)for(int y=0;y<=top;y++)Grid.WorldIdx[Grid.XYToCell(x,y)]=(byte)id;
    }
    // Things that happen between two readings: discover=<world>@<cycle>, rename=<world>, board=<world>, leave=<world>, reveal=<x>,<y>,<w>,<h>
    static bool Happens(string what){
        var p=what.Split('=');
        if(p.Length==1)return false;
        var n=p[1].Split(',','@');
        if(p[0]=="reveal"){
            for(int x=0;x<Int32.Parse(n[2]);x++)for(int y=0;y<Int32.Parse(n[3]);y++)Grid.Visible[Grid.XYToCell(Int32.Parse(n[0])+x,Int32.Parse(n[1])+y)]=255;
            return true;
        }
        var w=ClusterManager.Instance.WorldContainers.First(o=>o.id==Int32.Parse(n[0]));
        if(p[0]=="rename")w.worldName=w.name="Renamed";
        else if(p[0]=="leave")w.IsDiscovered=false;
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
        Build("Wire","Wire",at,13,1,1,false,d=>d.ObjectLayer=ObjectLayer.Wire).Add(new KAnimGraphTileVisualizer{Connections=3});
        Build("LiquidConduit","Liquid Pipe",at+1,13,1,1,false,d=>d.ObjectLayer=ObjectLayer.LiquidConduit).Add(new KAnimGraphTileVisualizer{Connections=2});
        Build("LiquidConduit","Liquid Pipe",at+2,13,1,1,true,d=>d.ObjectLayer=ObjectLayer.LiquidConduit).Add(new KAnimGraphTileVisualizer{Connections=1});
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
            if(kg==200)pile.GetComponent<KPrefabID>().tags.Add("Garbage");
        }
        if(!rest)return;
        var hatch=Thing("HatchHard","Stone Hatch",at+2,22,Box(1,1));
        hatch.Add(new Pickupable());hatch.Add(new CreatureBrain{species=new Tag("HatchSpecies")});Components.Brains.Items.Add(hatch.GetComponent<CreatureBrain>());
        var ada=Thing("Minion","Ada",at+2,20,Box(1,2));
        ada.Add(new Pickupable());Components.LiveMinionIdentities.Items.Add(ada.Add(new MinionIdentity()));
    }
    public static int Main(string[] a){
        foreach(var e in new[]{"Oxygen|Oxygen|Gas|Breathable","SandStone|Sandstone|Solid|BuildableRaw","Cuprite|Copper Ore|Solid|Metal","Water|Water|Liquid|Liquid"}){
            var p=e.Split('|');ElementLoader.Add((SimHashes)Enum.Parse(typeof(SimHashes),p[0]),p[1],p[2],p[3]);
        }
        TUNING.BUILDINGS.Menu("Base","Tile","InsulationTile");TUNING.BUILDINGS.Menu("Furniture","Bed");
        TUNING.BUILDINGS.Menu("Power","Battery","Wire","WireBridge");TUNING.BUILDINGS.Menu("Plumbing","LiquidPump","LiquidConduit","LiquidConduitBridge");
        for(int c=0;c<Grid.WidthInCells*Grid.HeightInCells;c++){
            var at=Grid.CellToXY(c);bool floor=at.y<11,secret=a[0]=="hidden" && at.x>=30 && at.x<64;
            Grid.Element[c]=ElementLoader.All[floor || secret?SimHashes.SandStone:SimHashes.Oxygen];
            Grid.Solid[c]=floor || secret;Grid.Mass[c]=1;Grid.Temperature[c]=secret?900:300;Grid.DiseaseIdx[c]=255;
            Grid.Visible[c]=(byte)(at.x<30?255:0);Grid.WorldIdx[c]=255;
        }
        World(0,0,63,59,0);World(7,64,103,63,4);World(5,104,123,20,0);World(3,124,131,20,0);
        Thing("Headquarters","Printing Pod",25,30,Box(1,1));
        Colony(20,true);
        Colony(28,false);                                                 // reaches one or two columns into the fog
        if(a[0]=="hidden")Colony(32,true);
        Build("Bed","Cot",63,30,2,2,false,null);                          // at home, but as wide as if it reached into the next planetoid
        Build("Bed","Cot",80,20,2,2,false,null);
        Thing("Cuprite","Copper Ore",110,5,Box(1,1)).Add(new Pickupable());
        var reader=new BenchRun.MapReader();
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        string start=reader.Start();
        Console.WriteLine(start);
        foreach(var q in a.Skip(1)){
            if(Happens(q))continue;
            Watch.On=true;string text=reader.Read(("s|get_map|"+q.Replace(',','|')).Split('|'));Watch.On=false;
            Console.WriteLine(text);
        }
        foreach(var leak in Watch.Leaks.Distinct())Console.WriteLine("LEAK "+leak);
        return Watch.Leaks.Count==0?0:3;
    }
}
