// Stand-ins for test_dig.py: the dig tool, its filters and what its action does with one cell, as traced in the installed game (game/contract.ps1). Like there,
// the action trusts its caller with the fog, and a new marker starts one frame later. Then it takes itself back on an impenetrable tile, or shows that nobody
// has the skill for it. A tile with a marker keeps that one, and it gets the priority of the screen too.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public static class ToolParameterMenu {public static class FILTERLAYERS {public static readonly string BUILDINGS="BUILDINGS",WIRES="WIRES",LIQUIDCONDUIT="LIQUIDPIPES",GASCONDUIT="GASPIPES",SOLIDCONDUIT="SOLIDCONDUITS",LOGIC="LOGIC",BACKWALL="BACKWALL",TILES="TILES",NATURALBACKWALL="NATURALBACKWALL",UPROOTPLANTS="UPROOTPLANTS",CONSTRUCTION="CONSTRUCTION",DIG="DIG",CLEAN="CLEAN",OPERATE="OPERATE";}}
public sealed partial class PriorityScreen {public enum PriorityClass {idle=-1,basic,high,personalNeeds,topPriority,compulsory}}
public sealed class DigTool {
    public static readonly DigTool Instance=new DigTool();
    public List<string> On=new List<string>{"TILES","UPROOTPLANTS"};
    public bool IsActiveLayer(string layer){return On.Contains(layer);}
}
public class InterfaceTool:KMonoBehaviour {public GameObject visualizer;public static readonly Klei.Input.InterfaceToolConfig ActiveConfig=new Klei.Input.InterfaceToolConfig();}
public static partial class Grid {
    public static bool IsVisible(int c){return Visible[c]>0;}
    public static readonly ObjectLayerIndexer Objects=new ObjectLayerIndexer();
    public sealed class ObjectLayerIndexer {
        static bool On(GameObject g,int layer){
            if(layer==(int)ObjectLayer.DigPlacer)return g.parts.OfType<Diggable>().Any();
            if(layer==(int)ObjectLayer.MopPlacer)return g.parts.OfType<Moppable>().Any();
            if(layer==(int)ObjectLayer.MovePlacer)return g.parts.OfType<CancellableMove>().Any(m=>m.isSpawned);
            return g.parts.OfType<Building>().Any(b=>(int)(b.layer??b.Def.ObjectLayer)==layer || (b.layer??b.Def.ObjectLayer)==b.Def.ObjectLayer && b.Def.TileLayer!=ObjectLayer.NumLayers && (int)b.Def.TileLayer==layer) && !g.parts.OfType<Constructable>().Any(c=>!c.isSpawned && g.parts.OfType<Rotatable>().Any());      // one that can be turned is there when it starts
        }
        public GameObject this[int c,int layer]{get{Watch.Cell(c,"objects");return UnityEngine.Object.World.FirstOrDefault(g=>g.Cells().Contains(c) && On(g,layer));}}
    }
}
namespace Database {public sealed class BuildingStatusItems {public StatusItem ColonyLacksRequiredSkillPerk=new StatusItem{Id="Colony"},ClusterColonyLacksRequiredSkillPerk=new StatusItem{Id="Cluster"},DigRequiresSkillPerk=new StatusItem{Id="Ready"},InvalidBuildingLocation=new StatusItem{Id="Place"};}}
public sealed partial class Db {public Database.BuildingStatusItems BuildingStatusItems=new Database.BuildingStatusItems();}
namespace Klei.Input {
    public sealed class InterfaceToolConfig {public readonly DigAction DigAction=new DigAction();}
    public sealed class DigAction {
        public static int Fails=Int32.MaxValue,Able=49;                 // after so many orders, and the hardest tile that somebody can dig
        public static bool Asleep;                                      // new markers never start
        public static Func<GameObject> New;
        // A plant is behind a building on the same tile
        public void Uproot(int cell){
            if(Grid.Visible[cell]==0)throw new InvalidOperationException("the caller did not look");
            var there=BuildingDef.Native(()=>Grid.Objects[cell,(int)ObjectLayer.Building]??UnityEngine.Object.World.FirstOrDefault(g=>g.parts.OfType<Uprootable>().Any() && g.Cells().Contains(cell)));
            var plant=there==null?null:there.GetComponent<Uprootable>();
            if(plant!=null && plant.canBeUprooted && !plant.IsMarkedForUproot)plant.Mark(new Chore().id);
        }
        public void Dig(int cell,int distance){
            if(Fails--<=0)throw new InvalidOperationException("the native tool failed");
            if(Grid.Visible[cell]==0)throw new InvalidOperationException("the caller did not look");
            var old=Grid.Objects[cell,(int)ObjectLayer.DigPlacer];
            if(old!=null){(old.GetComponent<Prioritizable>()??old.Add(new Prioritizable())).SetMasterPriority(new PrioritySetting(PriorityScreen.PriorityClass.basic,3));return;}
            if(!Grid.Solid[cell] || Grid.Foundation[cell] || Grid.Element[cell].hardness==255)throw new InvalidOperationException("not for this tool");
            var g=New();
            g.cell=cell;g.footprint=new[]{cell};
            g.Add(new Prioritizable{value=3});                          // what the player chose last in the priority screen
            var marker=g.Add(new Diggable{isSpawned=false});
            if(Asleep)return;
            Frames.In(0,marker,()=>{
                marker.isSpawned=true;
                byte hard=Grid.Element[cell].hardness;
                var b=Db.Get().BuildingStatusItems;
                if(hard>=50)g.GetComponent<KSelectable>().shows.Add(hard<=Able?b.DigRequiresSkillPerk:DlcManager.dlc?b.ClusterColonyLacksRequiredSkillPerk:b.ColonyLacksRequiredSkillPerk);
            });
        }
    }
}

// Steps for test_dig.py:
//   able=<hardness>      the hardest tile that a duplicant has the skill for
//   asleep=on            new markers do not start
//   blocked=<why>        the game takes no orders
//   filter=<name>        the dig tool also takes this, or with - before it no longer
//   fails=<n>            the native tool fails after so many more orders
//   slow=<seconds>       how long it takes to look at the clock
//   ground=<x>,<y>,<element>, wall=<x>,<y>, neutronium=<x>,<y>
//   rooted=<name>        a plant that cannot be uprooted
//   dug                  frames and orders of the last call
public static partial class Program {
    static string blocked;
    static double slow,spent;
    static int frames;
    static bool Dug(BenchRun.Worlds worlds,string q){
        if(q=="dug"){Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{frames}));return true;}
        if(q.StartsWith("dig_area|")){
            Klei.Input.DigAction.New=()=>Thing("Digging","",0,0,Box(1,1));
            var area=new BenchRun.DigArea(worlds,()=>spent+=slow,()=>blocked);
            var steps=area.Start(("s|"+q).Split('|'));
            string text=null;
            frames=0;
            Watch.On=true;
            try{for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}}      // as Host.cs does it
            catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message,began=area.Began});}
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "able":Klei.Input.DigAction.Able=Int32.Parse(p[1]);break;
            case "asleep":Klei.Input.DigAction.Asleep=true;break;
            case "blocked":blocked=p[1];break;
            case "filter":if(p[1][0]=='-')DigTool.Instance.On.Remove(p[1].Substring(1));else DigTool.Instance.On.Add(p[1]);break;
            case "fails":Klei.Input.DigAction.Fails=Int32.Parse(p[1]);break;
            case "slow":slow=F(p[1]);break;
            case "rooted":Of(p[1]).GetComponent<Uprootable>().canBeUprooted=false;break;
            case "wall":case "neutronium":
                int c=Grid.XYToCell(Int32.Parse(n[0]),Int32.Parse(n[1]));
                Grid.Solid[c]=true;Grid.Foundation[c]=p[0]=="wall";
                Grid.Element[c]=p[0]=="wall"?ElementLoader.All[SimHashes.SandStone]:new Element{id=SimHashes.Obsidian,name="Neutronium",state="Solid",hardness=255,tag=new Tag("Unobtanium"),materialCategory=new Tag("Special")};
                break;
            default:return false;
        }
        return true;
    }
}
