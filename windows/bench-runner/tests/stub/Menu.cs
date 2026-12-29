// Stand-ins for test_buildable.py: the construction menu, its info panel and the panel for rocket modules, as traced in the installed game (game/contract.ps1).
// The world that the game shows cannot be read by the reader. What places a building is in Blueprint.cs.
using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;
using UnityEngine;

public sealed class HashCache {static readonly HashCache it=new HashCache();public static HashCache Get(){return it;}public string Get(HashedString s){return s.ToString();}}
public static class DebugHandler {public static bool InstantBuildMode;}
public sealed partial class Game {public bool SandboxModeActive;}
public sealed partial class Db {public BuildingAttributes BuildingAttributes=new BuildingAttributes();}
public sealed class BuildingAttributes {public Klei.AI.Attribute OverheatTemperature=new Klei.AI.Attribute("Overheat"){Id="OverheatTemperature"},Decor=new Klei.AI.Attribute("Decor"){Id="Decor"};}
public sealed partial class PlanScreen {
    static readonly string[] LAST_SUBCATEGORIES={"ports"};
    public static bool TechRequirementsMet(TechItem t){return DebugHandler.InstantBuildMode || Game.Instance.SandboxModeActive || t==null || t.IsComplete();}
    public static int Last(){return LAST_SUBCATEGORIES.Length;}
}
namespace STRINGS {
    public static partial class UI {
        public static readonly LocString PRODUCTINFO_ROCKET_INTERIOR="Rocket interior only",PRODUCTINFO_ROCKET_NOT_INTERIOR="Cannot build inside rocket",PRODUCTINFO_UNIQUE_PER_WORLD="Limit one per <b>Planetoid</b>";
        public static class NEWBUILDCATEGORIES {public static class MODULE {public static readonly LocString BUILDMENUTITLE="Modules";}}
        public static class TOOLTIPS {
            public static readonly LocString HELP_BUILDLOCATION_FLOOR="Must be built on solid ground",HELP_BUILDLOCATION_SPACE="Space",HELP_BUILDLOCATION_CEILING="Must be built on the ceiling",
                HELP_BUILDLOCATION_WALL="Wall",HELP_BUILDLOCATION_CORNER="Corner",HELP_BUILDLOCATION_CORNER_FLOOR="Corner floor",HELP_BUILDLOCATION_BACK_WALL_REQUIRED="Back wall",
                HELP_BUILDLOCATION_NOT_IN_TILES="Not in tiles",HELP_BUILDLOCATION_HIGHWATT_NOT_IN_TILE="High",HELP_BUILDLOCATION_ATTACHPOINT="Must be built overlapping a {0}",
                HELP_BUILDLOCATION_FLOOR_OR_ATTACHPOINT="Floor or {0}",HELP_BUILDLOCATION_BELOWROCKETCEILING="Below",HELP_BUILDLOCATION_ONROCKETENVELOPE="Envelope";
        }
    }
}
public enum PermittedRotations {Unrotatable,R90,R360,FlipH,FlipV}
public enum BuildLocationRule {Anywhere,OnFloor,OnFloorOverSpace,OnCeiling,OnWall,InCorner,Tile,NotInTiles,Conduit,LogicBridge,WireBridge,HighWattBridgeTile,BuildingAttachPoint,OnFloorOrBuildingAttachPoint,
    OnFoundationRotatable,BelowRocketCeiling,OnRocketEnvelope,WallFloor,NoLiquidConduitAtOrigin,OnBackWall}
public sealed partial class BuildingDef {
    public string Effect="",Desc="";public bool Deprecated,ShowInBuildMenu=true,dlc,RequiresPowerInput;public Recipe CraftRecipe=new Recipe();public Orientation InitialOrientation;
    public PermittedRotations PermittedRotations;public BuildLocationRule BuildLocationRule;public Tag AttachmentSlotTag;public float ExhaustKilowattsWhenActive,SelfHeatKilowattsWhenActive,GeneratorWattageRating;
    public CellOffset HighEnergyParticleInputOffset,HighEnergyParticleOutputOffset;
    public CellOffset PowerInputOffset{get{return powerIn;}}public CellOffset PowerOutputOffset{get{return powerOut;}}
    public CellOffset UtilityInputOffset{get{return input;}}public CellOffset UtilityOutputOffset{get{return output;}}
    public bool IsAvailable(){return !Deprecated;}public bool ShouldShowInBuildMenu(){return ShowInBuildMenu;}
    public bool CheckRequiresHighEnergyParticleInput(){return Has("hep-in");}public bool CheckRequiresHighEnergyParticleOutput(){return Has("hep-out");}
}
public sealed partial class Rotatable {
    public static CellOffset GetRotatedCellOffset(CellOffset o,Orientation to){
        switch(to){
            case Orientation.R90:return new CellOffset(o.y,-o.x);case Orientation.R180:return new CellOffset(-o.x,-o.y);case Orientation.R270:return new CellOffset(-o.y,o.x);
            case Orientation.FlipH:return new CellOffset(-o.x,o.y);case Orientation.FlipV:return new CellOffset(o.x,-o.y);
        }
        return o;
    }
}
public sealed class DecorProvider:KMonoBehaviour {public float baseDecor,baseRadius;}
public sealed class Overheatable:KMonoBehaviour {public float baseOverheatTemp;}
public static partial class RoomConstraints {
    public static class ConstraintTags {
        public static readonly Tag KitchenRefrigerator="KitchenRefrigerator",FarmStationType="FarmStationType",LuxuryBedType="LuxuryBedType",MassageTable="MassageTable",MessTable="MessTable",
            NatureReserve="NatureReserve",Park="Park",SpiceStation="SpiceStation",DeStressingBuilding="DeStressingBuilding",MachineShopType="MachineShopType",IndustrialMachinery="IndustrialMachinery";
        public static readonly List<Tag> AllTags=new List<Tag>{Park,IndustrialMachinery};
        public static string GetRoomConstraintLabelText(Tag t){return "<b>Industrial Machinery</b>";}
    }
}
public static partial class GameTags {
    public static readonly Tag RocketInteriorBuilding="RocketInteriorBuilding",NotRocketInteriorBuilding="NotRocketInteriorBuilding",UniquePerWorld="UniquePerWorld",Telepad="Telepad";
}

// ---- rocket modules
public static class LaunchPadConfig {public const string ID="LaunchPad";}
public static class SelectModuleSideScreen {public static readonly List<string> moduleButtonSortOrder=new List<string>{"CO2Engine","HabitatModuleSmall","NoseconeBasic","ScannerModule","GoneModule"};}
public sealed class RocketModulePerformance {public float Burden,FuelKilogramPerDistance,EnginePower;}
public sealed partial class RocketModuleCluster {public RocketModulePerformance performanceStats=new RocketModulePerformance();}
public sealed class RocketEngineCluster:KMonoBehaviour {public int maxHeight;}
public class SelectModuleCondition {}
public sealed class ResearchCompleted:SelectModuleCondition {}
public sealed class LimitOneEngine:SelectModuleCondition {}
public sealed class LimitOneCommandModule:SelectModuleCondition {}
public sealed class LimitOneRoboPilotModule:SelectModuleCondition {}
public sealed class EngineOnBottom:SelectModuleCondition {}
public sealed class TopOnly:SelectModuleCondition {}
public sealed partial class ReorderableBuilding {public List<SelectModuleCondition> buildConditions=new List<SelectModuleCondition>{new ResearchCompleted()};}

// ---- the info panel
public sealed class Says:KMonoBehaviour {public Descriptor[] lines;}
public interface IConverterByproduct {Tag ByproductAssociatedInputTag{get;}float ByproductRate{get;}void GetByproductDescriptors(GameObject go,List<Descriptor> to);}
public sealed class Byproduct:IConverterByproduct {
    public Tag ByproductAssociatedInputTag{get{return "Filter";}}public float ByproductRate{get{return 1;}}
    public void GetByproductDescriptors(GameObject go,List<Descriptor> to){to.Add(new Descriptor{text="Clay: +143.3 g/s",type=Descriptor.DescriptorType.Effect});}
}
public sealed class ElementConverter:KMonoBehaviour {
    public struct ConsumedElement {public Tag Tag;public string Name{get{return Tag.ProperName();}}}
    public ConsumedElement[] consumedElements;public Descriptor[] lines;
    public void CollectDescriptors(GameObject go,List<Descriptor> to){to.AddRange(lines);}
}
public static class ByproductExtensions {public static T GetDefImplementingInterface<T>(this GameObject go) where T:class {return go.machines.OfType<T>().FirstOrDefault();}}

// ---- materials. Reed is no element, as in the game
namespace Klei.AI {
    public sealed partial class AttributeModifier {public string AttributeId;public float Value;public bool IsMultiplier;}
    public sealed class PrefabAttributeModifiers:KMonoBehaviour {public List<AttributeModifier> descriptors=new List<AttributeModifier>();}
}
public sealed partial class Element {public ushort idx;public int buildMenuSort;public float thermalConductivity,specificHeatCapacity;public List<AttributeModifier> attributeModifiers=new List<AttributeModifier>();}
public static partial class ElementLoader {
    public static readonly Dictionary<string,Element> Solids=new Dictionary<string,Element>();
    public static Element GetElement(Tag t){Element e;return Solids.TryGetValue(t.Name,out e)?e:null;}
}
public sealed class Sorting:KMonoBehaviour,IHasSortOrder {public int sortOrder{get;set;}}
public sealed partial class MaterialSelectionPanel {public static Tag[] GetSplitMaterialCategoryTags(Tag t){return t.Name.Split('&').Select(n=>new Tag(n)).ToArray();}}
public sealed partial class MaterialSelector {
    public static readonly Dictionary<string,string> Of=new Dictionary<string,string>{{"Metal","IronOre Cuprite Wolframite Cobaltite Aluminum"},{"BuildableRaw","Granite SandStone"},{"BuildingFiber","Reed"},{"Plastic","Plastic"}};
    public static List<Tag> GetValidMaterials(Tag t,bool omit){
        if(omit)throw new InvalidOperationException();
        return MaterialSelectionPanel.GetSplitMaterialCategoryTags(t).SelectMany(k=>Of[k.Name].Split(' ')).Select(n=>new Tag(n)).ToList();
    }
}
public static partial class GameUtil {
    public static void CollectMaterialDescriptors(Tag t,List<Descriptor> to){
        var e=ElementLoader.GetElement(t);
        foreach(var m in e!=null?e.attributeModifiers:Assets.TryGetPrefab(t).GetComponent<PrefabAttributeModifiers>().descriptors)
            to.Add(new Descriptor{text="<b>"+m.AttributeId+"</b>: "+m.GetFormattedString(),type=Descriptor.DescriptorType.Effect});
        if(e!=null && e.thermalConductivity>10)to.Add(new Descriptor{text="High Thermal Conductivity",type=Descriptor.DescriptorType.Effect});
    }
}
public static partial class Assets {
    public static readonly Dictionary<string,BuildingDef> Defs=new Dictionary<string,BuildingDef>();
    public static readonly Dictionary<string,GameObject> Goods=new Dictionary<string,GameObject>();
    public static BuildingDef GetBuildingDef(string id){BuildingDef d;return Defs.TryGetValue(id,out d)?d:null;}
    public static GameObject TryGetPrefab(Tag t){GameObject g;return Goods.TryGetValue(t.Name,out g)?g:null;}
    public static bool IsTagCountable(Tag t){return t.Name=="Reed" || t.Name=="BuildingFiber";}
}

public static partial class Program {
    // menu=on makes the made-up menu. learn, forget=<building>. sandbox=on. dlc=off.  buildable|<world>|<depth> is a reading.
    static bool noDlc;
    public static bool Without(object k){
        var plan=k as TUNING.BUILDINGS.Plan;var def=k as BuildingDef;var item=k as TechItem;var skill=k as Database.Skill;var perk=k as SkillPerk;
        return item!=null && item.dlc || skill!=null && skill.dlc || perk!=null && perk.dlc || noDlc && (plan!=null && plan.dlc || def!=null && def.dlc);
    }
    static Descriptor D(string text,Descriptor.DescriptorType type=Descriptor.DescriptorType.Effect){return new Descriptor{text=text,type=type};}
    static BuildingDef Def(string id,string name,int w,int h,string materials,Action<BuildingDef> set=null){
        int left=-(w-1)/2;                                              // the origin of a building is in the middle of its bottom row
        var def=new BuildingDef{PrefabID=id,Name="<link=\"X\">"+name+"</link>",Effect="Makes <b>"+name+"</b>.",Desc="A "+name+".",
            PlacementOffsets=Box(w,h).Select(o=>new CellOffset(o.x+left,o.y)).ToArray()};
        def.BuildingComplete.Add(new KPrefabID{id=id});
        foreach(var m in materials.Split(' ')){var p=m.Split(':');def.CraftRecipe.Ingredients.Add(new Recipe.Ingredient{tag=p[0],amount=F(p[1])});}
        if(set!=null)set(def);
        Assets.Defs.Add(id,def);
        return def;
    }
    static void Plan(string category,string name,bool dlc,params string[] entries){
        Strings.Menu["STRINGS.UI.BUILDCATEGORIES."+category.ToUpper()+".NAME"]="<link=\"X\">"+name+"</link>";
        TUNING.BUILDINGS.PLANORDER.Add(new TUNING.BUILDINGS.Plan{category=new HashedString(category),dlc=dlc,
            buildingAndSubcategoryData=entries.Select(e=>e.Split(':')).Select(e=>new KeyValuePair<string,string>(e[0],e[1])).ToList()});
    }
    static void Solid(string id,string name,int menu,int idx,int order,float conducts,float holds,params AttributeModifier[] more){
        DiscoveredResources.Names[id]=name;
        ElementLoader.Solids.Add(id,new Element{tag=id,name=name,state="Solid",idx=(ushort)idx,buildMenuSort=menu,thermalConductivity=conducts,specificHeatCapacity=holds,attributeModifiers=more.ToList()});
        Assets.Goods.Add(id,new GameObject{prefab=true});Assets.Goods[id].Add(new Sorting{sortOrder=order});
    }
    static Port1 At(int x,int y,LogicPortSpriteType kind,string name){return new Port1{p=new LogicPorts.Port{cellOffset=new CellOffset(x,y),spriteType=kind,description=name}};}
    struct Port1 {public LogicPorts.Port p;}
    static LogicPorts Signals(Port1[] inputs,params Port1[] outputs){return new LogicPorts{inputPortInfo=inputs.Select(i=>i.p).ToArray(),outputPortInfo=outputs.Length==0?null:outputs.Select(i=>i.p).ToArray()};}
    static void Menu(){
        TUNING.BUILDINGS.PLANORDER.Clear();
        foreach(var title in new[]{"tiles:Tiles and Drywall","ladders:<b>Ladders</b>","producers:Production","ports:Ports","wires:Wires"})
            Strings.Menu["STRINGS.UI.NEWBUILDCATEGORIES."+title.Split(':')[0].ToUpper()+".BUILDMENUTITLE"]=title.Split(':')[1];
        Strings.Menu["STRINGS.ELEMENTS.CUPRITE.BUILD_DESC"]="Copper Ore is a <b>conductive</b> ore.";
        // Order by the menu: Wolframite and Aluminum have their own places, the ores with the same one follow their element number.
        Solid("IronOre","Iron Ore",1,20,5,4,.449f,new AttributeModifier{AttributeId="OverheatTemperature",Value=0,text="0"});
        Solid("Cuprite","Copper Ore",1,10,5,4.5f,.386f,new AttributeModifier{AttributeId="Decor",Value=.1f,IsMultiplier=true,text="+10%"});
        Solid("Wolframite","Wolframite",2,5,1,15,.134f);
        Solid("Cobaltite","Cobalt Ore",1,30,5,4,.42f);
        Solid("Aluminum","Aluminum Ore",3,1,9,20.5f,.91f);
        Solid("Granite","Granite",1,41,1,3.39f,.79f,new AttributeModifier{AttributeId="Decor",Value=.2f,IsMultiplier=true,text="+20%"},new AttributeModifier{AttributeId="OverheatTemperature",Value=15,text="+15 °C"});
        Solid("SandStone","Sandstone",1,40,1,2.9f,.8f);
        Solid("Plastic","Plastic",1,60,1,.15f,1.92f);
        DiscoveredResources.Names["Reed"]="Reed Fiber";DiscoveredResources.Names["BuildingFiber"]="Fiber";
        DiscoveredResources.Names["Metal"]="Metal Ore";DiscoveredResources.Names["BuildableRaw"]="Raw Mineral";DiscoveredResources.Names["Filter"]="Filtration Medium";
        Assets.Goods.Add("Reed",new GameObject{prefab=true});
        Assets.Goods["Reed"].Add(new PrefabAttributeModifiers{descriptors={new AttributeModifier{AttributeId="Decor",Value=.25f,IsMultiplier=true,text="+25%"}}});
        Descriptor.DescriptorType need=Descriptor.DescriptorType.Requirement;

        Plan("Base","Base",false,"Ladder:ladders","Tile:tiles","Printer:default","GlassTile:tiles","OldTile:tiles","SecretTile:tiles","SmallPod:default");
        Def("Ladder","Ladder",1,1,"BuildableRaw:100");
        Def("Tile","Tile",1,1,"BuildableRaw:200",d=>{d.BuildLocationRule=BuildLocationRule.Tile;d.ObjectLayer=ObjectLayer.FoundationTile;d.ReplacementLayer=ObjectLayer.ReplacementTile;d.Replaceable=true;});
        Def("Printer","Wall Printer",1,2,"Metal:50",d=>{d.BuildLocationRule=BuildLocationRule.OnWall;d.PermittedRotations=PermittedRotations.FlipH;});
        Def("GlassTile","Window Tile",1,1,"BuildableRaw:0.25");
        Def("OldTile","Old Tile",1,1,"Metal:1",d=>d.Deprecated=true);Def("SecretTile","Secret Tile",1,1,"Metal:1",d=>d.ShowInBuildMenu=false);
        Def("SmallPod","Mini-Pod",3,3,"Metal:400 BuildingFiber:10",d=>{d.dlc=true;d.BuildingComplete.GetComponent<KPrefabID>().tags.Add("Telepad");d.BuildingComplete.GetComponent<KPrefabID>().tags.Add("NotRocketInteriorBuilding");});

        Plan("Oxygen","Oxygen",false,"Deodorizer:producers","Electrolyzer:producers");
        Def("Deodorizer","Deodorizer",1,1,"Metal:200",d=>{
            d.BuildingComplete.machines.Add(new Byproduct());
            d.BuildingComplete.Add(new ElementConverter{consumedElements=new[]{new ElementConverter.ConsumedElement{Tag="Filter"},new ElementConverter.ConsumedElement{Tag="ContaminatedOxygen"}},
                lines=new[]{D("Sand: 133.3 g/s",need),D("Polluted Oxygen: 100 g/s",need),D("Oxygen: +90 g/s")}});
            d.BuildingComplete.Add(new Says{lines=new[]{D("Sand: 133.3 g/s",need),D("Oxygen: +90 g/s")}});});
        Def("Electrolyzer","Electrolyzer",2,2,"Metal:200",d=>{
            d.BuildLocationRule=BuildLocationRule.OnFloor;d.RequiresPowerInput=true;d.needs="power-in liquid-in gas-out";d.powerIn=new CellOffset(1,0);d.input=new CellOffset(0,0);d.output=new CellOffset(1,1);
            d.ExhaustKilowattsWhenActive=.25f;d.SelfHeatKilowattsWhenActive=1.0049f;
            var go=d.BuildingComplete;go.GetComponent<KPrefabID>().tags.AddRange(new[]{"IndustrialMachinery","Park"});
            go.Add(new EnergyConsumer{WattsNeededWhenActive=120});go.Add(new DecorProvider{baseDecor=-10,baseRadius=2});go.Add(new Overheatable{baseOverheatTemp=348.15f});
            go.Add(Signals(new[]{At(0,1,LogicPortSpriteType.Input,"<b>Enable/Disable</b>")}));
            go.Add(new ElementConverter{consumedElements=new[]{new ElementConverter.ConsumedElement{Tag="Water"}},lines=new[]{D("Water: 1 kg/s",need),D("Oxygen: +888 g/s"),D("Hydrogen: +112 g/s")}});
            go.Add(new Says{lines=new[]{D("<b>Power</b>: 120 W",need),D("Water: 1 kg/s",need),D("\u2022 Duplicant operation",need),D("Oxygen: +888 g/s"),D("Heat: +1.25 kDTU/s"),
                D("Not in this panel",Descriptor.DescriptorType.Information),D("",need)}});});

        Plan("Power","Power",false,"Outlet:ports","Battery:producers","Generator:producers","WireBridge:wires","Transformer:producers");
        Def("Outlet","Outlet",1,1,"Metal:25",d=>d.BuildingComplete.Add(new Says{lines=new Descriptor[0]}));
        Def("Battery","Battery",1,2,"Metal:200",d=>{d.needs="power-out";d.GeneratorWattageRating=5;d.BuildingComplete.Add(new Battery());d.ExhaustKilowattsWhenActive=.2503f;});
        Def("Generator","Coal Generator",3,3,"Metal:800",d=>{d.needs="power-out";d.powerOut=new CellOffset(1,0);d.GeneratorWattageRating=1200;d.SelfHeatKilowattsWhenActive=-2;});
        Def("WireBridge","Wire Bridge",3,1,"Metal:25",d=>{d.PermittedRotations=PermittedRotations.R360;d.BuildingComplete.Add(new WireUtilityNetworkLink{link1=new CellOffset(-1,0),link2=new CellOffset(1,0)});});
        Def("Transformer","Transformer",2,2,"Metal&BuildableRaw:100",d=>{d.needs="power-in power-out";d.powerIn=new CellOffset(0,1);d.powerOut=new CellOffset(1,0);d.BuildingComplete.Add(new Battery());d.BuildingComplete.Add(new PowerTransformer());});

        Plan("Automation","Automation",false,"Memory:ports","Ribbon:wires","Reader:wires","Gate:wires");
        Def("Memory","Memory Toggle",2,2,"Metal:25",d=>{d.PermittedRotations=PermittedRotations.R360;d.InitialOrientation=Orientation.R90;
            d.BuildingComplete.Add(Signals(new[]{At(0,0,LogicPortSpriteType.Input,"Set Port"),At(1,0,LogicPortSpriteType.ResetUpdate,"Reset Port")},At(0,1,LogicPortSpriteType.Output,"Read Port")));});
        Def("Ribbon","Ribbon Bridge",3,1,"Metal:25",d=>{d.BuildingComplete.Add(new LogicUtilityNetworkLink{link1=new CellOffset(-1,0),link2=new CellOffset(1,0),bitDepth=LogicWire.BitDepth.FourBit});
            d.BuildingComplete.Add(Signals(new[]{At(-1,0,LogicPortSpriteType.RibbonInput,"x"),At(1,0,LogicPortSpriteType.RibbonInput,"x")}));});
        Def("Reader","Ribbon Reader",2,1,"Metal:25",d=>{d.PermittedRotations=PermittedRotations.R360;d.InitialOrientation=Orientation.R180;
            d.BuildingComplete.Add(Signals(new[]{At(0,0,LogicPortSpriteType.RibbonInput,"Ribbon Input")},At(1,0,LogicPortSpriteType.Output,"Output")));});
        Def("Gate","Selector",3,2,"Metal:25",d=>{d.PermittedRotations=PermittedRotations.R90;
            d.BuildingComplete.Add(new LogicGateBase{inputPortOffsets=new[]{new CellOffset(-1,0),new CellOffset(-1,1)},controlPortOffsets=new[]{new CellOffset(0,0)},outputPortOffsets=new[]{new CellOffset(1,1)}});});

        Plan("HEP","Radiation",true,"Reflector:producers");
        Def("Reflector","Radbolt Reflector",1,2,"Plastic:100",d=>{d.needs="hep-in hep-out solid-in";d.HighEnergyParticleInputOffset=new CellOffset(0,1);d.HighEnergyParticleOutputOffset=new CellOffset(0,1);});

        Plan("Rocketry","Rocketry",false,"LaunchPad:producers");
        Def("LaunchPad","Rocket Platform",7,2,"BuildableRaw:800",d=>{d.dlc=true;d.BuildLocationRule=BuildLocationRule.BelowRocketCeiling;});
        Action<BuildingDef> module=d=>{d.dlc=true;d.BuildLocationRule=BuildLocationRule.BuildingAttachPoint;d.AttachmentSlotTag="RocketModule";};
        Def("CO2Engine","Carbon Dioxide Engine",3,2,"Metal:200",d=>{module(d);d.BuildingComplete.Add(new RocketModuleCluster{performanceStats=new RocketModulePerformance{Burden=3,EnginePower=23,FuelKilogramPerDistance=1f/30}});
            d.BuildingComplete.Add(new RocketEngineCluster{maxHeight=10});d.BuildingComplete.Add(new ReorderableBuilding{buildConditions={new LimitOneEngine(),new EngineOnBottom()}});});
        Def("HabitatModuleSmall","Solo Spacefarer Nosecone",3,3,"Metal:200",d=>{module(d);d.BuildingComplete.Add(new RocketModuleCluster{performanceStats=new RocketModulePerformance{Burden=3}});
            d.BuildingComplete.Add(new ReorderableBuilding{buildConditions={new LimitOneCommandModule(),new TopOnly()}});});
        Def("NoseconeBasic","Basic Nosecone",5,2,"Metal:200 BuildableRaw:100",d=>{module(d);d.BuildingComplete.Add(new RocketModuleCluster{performanceStats=new RocketModulePerformance{Burden=2}});
            d.BuildingComplete.Add(new ReorderableBuilding());});
        Def("ScannerModule","Cartographic Module",3,3,"Metal:200",d=>{module(d);d.BuildingComplete.Add(new RocketModuleCluster());});
        foreach(var id in new[]{"GlassTile","Electrolyzer","Transformer","Memory","LaunchPad","CO2Engine","ScannerModule","Reflector"})Db.Get().TechItems.all.Add(id,new TechItem());
    }
    static bool Listed(BenchRun.Worlds worlds,string what){
        if(what.StartsWith("buildable|")){
            Watch.On=true;
            string text=new BenchRun.BuildReader(worlds).Read(("s|get_"+what).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=what.Split('=');
        switch(p[0]){
            case "menu":Menu();return true;
            case "learn":case "forget":Db.Get().TechItems.Get(p[1]).done=p[0]=="learn";return true;
            case "sandbox":Game.Instance.SandboxModeActive=true;return true;
            case "dlc":noDlc=true;return true;
        }
        return false;
    }
}
