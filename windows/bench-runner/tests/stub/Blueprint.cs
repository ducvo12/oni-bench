// Stand-ins for test_build.py: the construction menu with its material lists and priority, and its tool, as traced in the installed game (game/contract.ps1). Like there,
// the menu only knows the world that the game shows and closes when that changes, looks at ten buildings per frame, remembers each choice of a material, ignores one that is short, and hands
// the tool over anew after each choice. The tool only asks whether the tile at the mouse is revealed, and looks at all others too. An order starts one frame later and then reserves its materials.
// It also orders the digs and uproots that it needs, and the digs that were there get its priority. Only then a building that can be turned stands on its tiles. A line is drawn while the button is down, and placed and connected when it is released.
using System;
using System.Collections.Generic;
using System.Linq;
using BenchRun;
using UnityEngine;

namespace UnityEngine {
    public struct Vector3 {public float x,y,z;}
    public sealed class Camera:Object {public static readonly Camera main=new Camera();}
}
public sealed partial class ClusterManager {
    public static int Shown;
    public static bool Asked;                                           // only build may ask what the game shows
    public WorldContainer activeWorld{get{if(!Asked)throw new InvalidOperationException("a reader asked for the world on the screen");return WorldContainers.First(w=>w.id==Shown);}}
    public int activeWorldId{get{return activeWorld.id;}}
    public static readonly List<int> Visits=new List<int>();
    public void SetActiveWorld(int id){
        if(!Asked || WorldContainers.All(w=>w.id!=id))throw new InvalidOperationException("no such world to show");
        Shown=id;Visits.Add(id);PlanScreen.Instance.Close();
    }
}
public static partial class Grid {
    public enum SceneLayer {Building=19}
    public static Vector3 CellToPosCCC(int c,SceneLayer layer){return new Vector3{x=c%WidthInCells+.5f,y=c/WidthInCells+.5f};}
    public static int PosToCell(Vector3 at){return XYToCell((int)at.x,(int)at.y);}
}
public static partial class Assets {public static List<BuildingDef> BuildingDefs{get{return Defs.Values.ToList();}}}
public sealed partial class BuildingDef {
    public bool isKAnimTile,isUtility,Replaceable,perk,OnePerWorld;public ObjectLayer TileLayer=ObjectLayer.NumLayers,ReplacementLayer=ObjectLayer.NumLayers;
    public int WidthInCells{get{return PlacementOffsets.Max(o=>o.x)-PlacementOffsets.Min(o=>o.x)+1;}}public int HeightInCells{get{return PlacementOffsets.Max(o=>o.y)+1;}}
    int[] At(int cell,Orientation turn,IEnumerable<CellOffset> which){return which.Select(o=>Grid.OffsetCell(cell,Rotatable.GetRotatedCellOffset(o,turn))).ToArray();}
    public int[] Area(int cell,Orientation turn){return At(cell,turn,PlacementOffsets);}
    public static T Native<T>(Func<T> look){bool on=Watch.On;Watch.On=false;try{return look();}finally{Watch.On=on;}}      // the game itself may look at everything
    // The game looks at hidden tiles too, but only answers a click on one that is revealed
    public bool IsValidPlaceLocation(GameObject preview,Vector3 at,Orientation turn,out string why){
        if(preview==null || !preview.activeSelf)throw new InvalidOperationException("no preview");
        int cell=Grid.PosToCell(at);
        why=Native(()=>{
            var wall=BuildLocationRule==BuildLocationRule.OnWall?Enumerable.Range(0,HeightInCells).Select(y=>Grid.OffsetCell(cell,new CellOffset(turn==Orientation.FlipH?WidthInCells/2+1:-(WidthInCells-1)/2-1,y))).ToArray():new int[0];
            if(Grid.Visible[cell]==0)throw new InvalidOperationException("the caller did not look");
            if(BuildLocationRule==BuildLocationRule.NotInTiles && Grid.Foundation[cell])return "Cannot be built in tiles";
            if(Area(cell,turn).Any(c=>Grid.Foundation[c] && !isUtility || Grid.Element[c].hardness==255 || new[]{ObjectLayer,TileLayer}.Any(l=>l!=ObjectLayer.NumLayers && Grid.Objects[c,(int)l]!=null)))return "Must be built in <b>unoccupied</b> space";
            return wall.Any(c=>!Grid.Solid[c])?"Must be built against a wall":null;
        });
        return why==null;
    }
    public bool Supported(int cell,Orientation turn){return BuildLocationRule!=BuildLocationRule.OnFloor || PlacementOffsets.Where(o=>o.y==0).All(o=>Grid.Solid[Grid.OffsetCell(cell,new CellOffset(o.x,-1))]);}
}

// ---- the menu
public sealed class PlanBuildingToggle:KMonoBehaviour {}
public sealed partial class PlanScreen {
    public static readonly PlanScreen Instance=new PlanScreen();
    enum State {Tech=1,Materials=2,Complete=3,Unique=5}
    public readonly ProductInfoScreen ProductInfoScreen=new ProductInfoScreen();
    public readonly Dictionary<BuildingDef,PlanBuildingToggle> activeCategoryBuildingToggles=new Dictionary<BuildingDef,PlanBuildingToggle>();
    readonly Dictionary<BuildingDef,State> states=new Dictionary<BuildingDef,State>();
    GameObject pressed;
    int next;
    static State Now(BuildingDef d){
        if(!TechRequirementsMet(Db.Get().TechItems.TryGet(d.PrefabID)))return State.Tech;
        if(d.BuildingComplete.GetComponent<KPrefabID>().tags.Contains("UniquePerWorld"))return State.Unique;
        return d.CraftRecipe.Ingredients.All(i=>MaterialSelector.GetValidMaterials(i.tag,false).Any(t=>MaterialSelector.Stock(t)>=i.amount))?State.Complete:State.Materials;
    }
    public void Update(){
        var all=Assets.BuildingDefs;
        if(states.Count==0)foreach(var d in all)states[d]=Now(d);
        for(int i=0;i<10;i++){
            var d=all[next++%all.Count];var now=Now(d);
            State old;
            if(states.TryGetValue(d,out old) && old==now)continue;
            states[d]=now;
            if(ProductInfoScreen.currentDef==d)ProductInfoScreen.Show(d);                             // everything is chosen again
        }
    }
    public bool IsDefBuildable(BuildingDef d){return states[d]==State.Complete;}
    public string GetTooltipForBuildable(BuildingDef d){
        switch(states[d]){case State.Complete:return "";case State.Tech:return "Requires research";case State.Unique:return STRINGS.UI.PRODUCTINFO_UNIQUE_PER_WORLD;}
        return "<b>Not enough resources</b>:\n    \u2022 "+String.Join("\n    \u2022 ",d.CraftRecipe.Ingredients.Select(i=>MapReader.Clean(i.tag.ProperName())+": "+i.amount).ToArray());
    }
    public PrioritySetting GetBuildingPriority(){return ProductInfoScreen.materialSelectionPanel.PriorityScreen.GetLastSelectedPriority();}
    public void OpenCategoryByName(string name){
        activeCategoryBuildingToggles.Clear();
        foreach(var pair in TUNING.BUILDINGS.PLANORDER.First(p=>p.category.ToString()==name).buildingAndSubcategoryData){
            var def=Assets.GetBuildingDef(pair.Key);
            if(def!=null && !activeCategoryBuildingToggles.ContainsKey(def)){PlanBuildingToggle b;if(!buttons.TryGetValue(def,out b))buttons[def]=b=new GameObject{prefab=true}.Add(new PlanBuildingToggle());activeCategoryBuildingToggles[def]=b;}
        }
    }
    readonly Dictionary<BuildingDef,PlanBuildingToggle> buttons=new Dictionary<BuildingDef,PlanBuildingToggle>();
    public void CopyBuildingOrder(BuildingDef def,string look){
        OpenCategoryByName(TUNING.BUILDINGS.PLANORDER.First(p=>p.buildingAndSubcategoryData.Any(e=>e.Key==def.PrefabID)).category.ToString());
        var button=activeCategoryBuildingToggles[def].gameObject;
        if(button==pressed){Close();SelectTool.Instance.Activate();return;}
        pressed=button;
        ProductInfoScreen.Show(def);
    }
    public void Close(){pressed=null;ProductInfoScreen.currentDef=null;activeCategoryBuildingToggles.Clear();}
}
public sealed class ProductInfoScreen:KMonoBehaviour {
    public BuildingDef currentDef;public MaterialSelectionPanel materialSelectionPanel;
    public void Show(BuildingDef def){
        currentDef=def;
        if(materialSelectionPanel==null)materialSelectionPanel=new MaterialSelectionPanel();
        materialSelectionPanel.Configure(def.CraftRecipe,()=>Tool(def));
    }
    void Tool(BuildingDef def){
        DragTool tool=!def.isKAnimTile || !def.isUtility?BuildTool.Instance:def.BuildingComplete.GetComponent<Wire>()!=null?(DragTool)WireBuildTool.Instance:UtilityBuildTool.Instance;
        DragTool.LeaveAll();
        if(PlanScreen.Instance.IsDefBuildable(def) && materialSelectionPanel.AllSelectorsSelected())tool.Activate(def,materialSelectionPanel.GetSelectedElementAsList);
        else PlayerController.Instance.ActiveTool=new InterfaceTool();  // the one that only says why
    }
}
public sealed partial class MaterialSelectionPanel {
    List<MaterialSelector> materialSelectors=new List<MaterialSelector>();
    public readonly PriorityScreen PriorityScreen=new PriorityScreen();
    public IList<Tag> GetSelectedElementAsList{get{return materialSelectors.Select(s=>s.CurrentSelectedElement).ToList();}}
    public bool AllSelectorsSelected(){return materialSelectors.All(s=>s.CurrentSelectedElement.Name!=null);}
    public void Configure(Recipe recipe,Action chosen){
        materialSelectors=recipe.Ingredients.Select((need,i)=>new MaterialSelector{need=need,index=i,recipe=recipe}).ToList();
        foreach(var s in materialSelectors)s.Auto();
        foreach(var s in materialSelectors)s.chosen=chosen;
        chosen();
    }
}
public sealed partial class MaterialSelector {
    public static readonly Dictionary<string,Tag> Memory=new Dictionary<string,Tag>();
    public static readonly List<string> Last=new List<string>();        // the game takes these only if nothing else is there in that amount
    public static bool Free;
    public Recipe.Ingredient need;public int index;public Recipe recipe;public Action chosen;
    public Tag CurrentSelectedElement;
    public static bool AllowInsufficientMaterialBuild(){return Free;}
    public static float Stock(Tag t){return ClusterManager.Instance.activeWorld.worldInventory.GetAmount(t,true);}
    string Key{get{return ClusterManager.Instance.activeWorldId+" "+index+" "+Assets.BuildingDefs.First(d=>d.CraftRecipe==recipe).PrefabID;}}
    public void Auto(){
        Tag old;
        if(Memory.TryGetValue(Key,out old) && Stock(old)>=need.amount){Take(old);return;}
        float most=-1;Tag best=new Tag();
        foreach(var t in GetValidMaterials(need.tag,false)){
            float v=Stock(t);
            if(v<need.amount)continue;
            if(Last.Contains(t.Name))v=need.amount;
            if(v>most){most=v;best=t;}
        }
        if(best.Name!=null)Take(best);
    }
    void Take(Tag t){CurrentSelectedElement=t;Memory[Key]=t;if(chosen!=null)chosen();}
    public void TrySelectMaterial(Tag t,Recipe r,bool focus){if(Stock(t)>=need.amount)Take(t);}
}
public sealed partial class PriorityScreen {
    PrioritySetting last=new PrioritySetting(PriorityClass.basic,5);
    public PrioritySetting GetLastSelectedPriority(){return last;}
    public void SetScreenPriority(PrioritySetting p,bool sound){if(sound)throw new InvalidOperationException("a sound");last=p;}
}

// ---- the tools
public sealed class PlayerController:KMonoBehaviour {public static readonly PlayerController Instance=new PlayerController();public InterfaceTool ActiveTool;}
public sealed class SelectTool:InterfaceTool {
    public static readonly SelectTool Instance=new SelectTool();
    public void Activate(){DragTool.LeaveAll();PlayerController.Instance.ActiveTool=this;PlanScreen.Instance.Close();}
}
public sealed class Wire:KMonoBehaviour {}
public abstract class DragTool:InterfaceTool {
    public static int Clicks;public static bool Never,Broken;
    public static Func<BuildingDef,int,Orientation,GameObject> New;
    protected BuildingDef def;protected IList<Tag> tags;protected Orientation turn;protected Vector3 at;
    public bool Dragging;
    public static void LeaveAll(){foreach(var t in new DragTool[]{BuildTool.Instance,WireBuildTool.Instance,UtilityBuildTool.Instance})t.Leave();}
    public virtual void Leave(){turn=Orientation.Neutral;visualizer=null;Dragging=false;}
    public void Activate(BuildingDef d,IList<Tag> chosen){
        def=d;tags=chosen;PlayerController.Instance.ActiveTool=this;
        turn=d.PermittedRotations==PermittedRotations.Unrotatable?Orientation.Neutral:d.InitialOrientation;
        var preview=visualizer=new GameObject{prefab=true,activeSelf=false};
        Frames.In(0,preview,()=>preview.activeSelf=true);
    }
    public void CancelDragging(){Dragging=false;}
    protected abstract void OnDragTool(int cell);
    void AddDragPoint(Vector3 p){int cell=Grid.PosToCell(p);if(Grid.IsVisible(cell))OnDragTool(cell);}
    public void OnMouseMove(Vector3 p){
        var from=at;at=p;
        if(!Dragging)return;
        float dx=p.x-from.x,dy=p.y-from.y;int steps=(int)(Math.Sqrt(dx*dx+dy*dy)/.25);
        for(int i=0;i<=steps && Dragging;i++)AddDragPoint(new Vector3{x=from.x+dx*i/Math.Max(1,steps),y=from.y+dy*i/Math.Max(1,steps)});
    }
    public virtual void OnLeftClickUp(Vector3 p){Dragging=false;}
    public virtual void OnLeftClickDown(Vector3 p){
        Clicks++;Dragging=true;
        if(p.x!=at.x || p.y!=at.y)throw new InvalidOperationException("the preview is elsewhere");
        if(Broken)throw new InvalidOperationException("the native tool failed");
        AddDragPoint(p);
    }
    protected GameObject Order(int cell,ObjectLayer layer){
        var g=New(def,cell,turn);var chosen=tags.ToArray();var d=def;var way=turn;
        g.footprint=d.Area(cell,way);
        g.GetComponent<Building>().layer=layer;g.GetComponent<Building>().turn=way;
        g.GetComponent<Prioritizable>().SetMasterPriority(PlanScreen.Instance.GetBuildingPriority());
        var order=g.GetComponent<Constructable>();
        order.SelectedElementsTags=chosen;order.isSpawned=false;
        order.Recipe=new Recipe{all=d.CraftRecipe.Ingredients.Select((n,i)=>new Recipe.Ingredient{tag=chosen[i],amount=n.amount}).ToArray()};
        if(d.OnePerWorld)SelectTool.Instance.Activate();
        if(Never)return g;
        Frames.In(0,order,()=>{
            order.isSpawned=true;
            Program.Clear(g);
            var kept=ClusterManager.Instance.activeWorld.reserved;
            foreach(var n in order.Recipe.all){float v;kept.TryGetValue(n.tag.Name,out v);kept[n.tag.Name]=v+n.amount;}
            var group=g.GetComponent<KSelectable>().group=new StatusItemGroup();var b=Db.Get().BuildingStatusItems;
            Action<StatusItem,string,string> say=(item,text,kind)=>group.all.Add(new StatusItemGroup.Entry{item=item,text=text,category=new StatusItemCategory{Id=kind}});
            say(new StatusItem{Id="Waiting"},"Under Construction","Main");
            if(d.perk)say(DlcManager.dlc?b.ClusterColonyLacksRequiredSkillPerk:b.ColonyLacksRequiredSkillPerk,"Colony Lacks <b>Mechatronics Engineering</b> Skill","Skill");
            if(BuildingDef.Native(()=>!d.Supported(cell,way)))say(b.InvalidBuildingLocation,"<b>Invalid</b> building location","Place");
        });
        return g;
    }
}
public sealed class BuildTool:DragTool {
    public static readonly BuildTool Instance=new BuildTool();
    int last=-1;
    public Orientation GetBuildingOrientation{get{return turn;}}
    public override void Leave(){base.Leave();last=-1;}
    public void SetToolOrientation(Orientation o){if(def.PermittedRotations!=PermittedRotations.Unrotatable){turn=o;last=-1;}}
    protected override void OnDragTool(int cell){
        if(cell==last)return;
        last=cell;
        string why;
        if(def.IsValidPlaceLocation(visualizer,Grid.CellToPosCCC(cell,Grid.SceneLayer.Building),turn,out why)){Order(cell,def.ObjectLayer);return;}
        // What is there can be replaced by another building of its kind, or by the same one of another material.
        var there=BuildingDef.Native(()=>def.Replaceable?Grid.Objects[cell,(int)def.ObjectLayer]:null);
        if(there==null || there.GetComponent<Constructable>()!=null || BuildingDef.Native(()=>Grid.Objects[cell,(int)def.ReplacementLayer])!=null)return;
        if(there.GetComponent<Building>().Def.PrefabID==def.PrefabID && there.GetComponent<Deconstructable>().constructionElements[0]==tags[0])return;
        Order(cell,def.ReplacementLayer);
    }
}
public abstract class BaseUtilityBuildTool:DragTool {
    struct Node {public int cell;public bool valid;}
    readonly List<Node> path=new List<Node>();
    GameObject There(int cell,ObjectLayer layer){return BuildingDef.Native(()=>Grid.Objects[cell,(int)layer]);}
    bool Valid(int cell){
        var there=There(cell,def.TileLayer);
        return (def.BuildLocationRule!=BuildLocationRule.NotInTiles || !BuildingDef.Native(()=>Grid.Foundation[cell])) && (there==null || there.GetComponent<KAnimGraphTileVisualizer>()!=null);
    }
    public override void OnLeftClickDown(Vector3 p){
        if(visualizer==null)return;
        path.Clear();
        int cell=Grid.PosToCell(p);
        if(Grid.IsVisible(cell))path.Add(new Node{cell=cell,valid=Valid(cell)});
        base.OnLeftClickDown(p);
    }
    protected override void OnDragTool(int cell){
        if(path.Count>0 && !path.Exists(n=>n.cell==cell)){
            Vector2I a=Grid.CellToXY(path[path.Count-1].cell),b=Grid.CellToXY(cell);
            if(Math.Abs(a.x-b.x)==1 && Math.Abs(a.y-b.y)==1 && Grid.IsVisible(Grid.XYToCell(a.x,b.y)))OnDragTool(Grid.XYToCell(a.x,b.y));
        }
        if(path.Count==0 || path[path.Count-1].cell==cell)return;
        if(path.Count>1 && path[path.Count-2].cell==cell)path.RemoveAt(path.Count-1);
        else if(!path.Exists(n=>n.cell==cell))path.Add(new Node{cell=cell,valid=Valid(cell)});
    }
    static UtilityConnections Way(int from,int to){return to==from-1?UtilityConnections.Left:to==from+1?UtilityConnections.Right:to==from+Grid.WidthInCells?UtilityConnections.Up:to==from-Grid.WidthInCells?UtilityConnections.Down:0;}
    public override void OnLeftClickUp(Vector3 p){
        if(visualizer==null)return;
        var joints=path.ToDictionary(n=>n.cell,n=>(UtilityConnections)0);
        for(int i=1;i<path.Count;i++)if(path[i-1].valid && path[i].valid){joints[path[i-1].cell]|=Way(path[i-1].cell,path[i].cell);joints[path[i].cell]|=Way(path[i].cell,path[i-1].cell);}
        foreach(var n in path){
            string why;
            var there=There(n.cell,def.TileLayer);
            if(there==null){
                if(def.IsValidPlaceLocation(visualizer,Grid.CellToPosCCC(n.cell,Grid.SceneLayer.Building),turn,out why))Order(n.cell,def.ObjectLayer).GetComponent<KAnimGraphTileVisualizer>().Connections=joints[n.cell];
                continue;
            }
            var line=there.GetComponent<KAnimGraphTileVisualizer>();
            if(line!=null)line.Connections|=joints[n.cell];
            var old=there.GetComponent<Deconstructable>();                                             // a blueprint has none
            if(old==null || There(n.cell,def.ReplacementLayer)!=null || old.constructionElements[0]==tags[0] && there.GetComponent<Building>().Def==def)continue;
            Order(n.cell,def.ReplacementLayer).GetComponent<KAnimGraphTileVisualizer>().Connections=line==null?0:line.Connections;
        }
        path.Clear();
        base.OnLeftClickUp(p);
    }
}
public sealed class WireBuildTool:BaseUtilityBuildTool {public static readonly WireBuildTool Instance=new WireBuildTool();}
public sealed class UtilityBuildTool:BaseUtilityBuildTool {public static readonly UtilityBuildTool Instance=new UtilityBuildTool();}

// Steps for test_build.py:
//   shows=<world>                          the world that the game shows
//   more=on                                two wires, a pipe, a farm tile and a cot, a press that stands on a floor and a shelf that can be flipped
//   line=<building>,<x>,<y>,<connections>,<material or ->   a line of these stands there, or its blueprint
//   twin=on                                a second Ladder
//   discard=<x>,<y>                        a blueprint is gone
//   lacks=<building>                       nobody has the skill for it
//   unique=<building>                      the world has one already
//   alone=<building>                       the game lets go of the tool after one of it
//   last=<material>                        the game takes it only if there is nothing else
//   never=on, crash=on, free=on            a blueprint that does not start, a tool that fails, a game that builds without materials
//   ticks=on                               the clock moves
//   late=on                                the game needs a frame for each tile of a drag
//   made=<name>,<material>                 what something that stands there is made of
//   joints=<x>,<y>                         what the line there, and one that is to replace it, are connected to: left 1, right 2, up 4, down 8
//   recount=<n>                            the game has only counted what is in other worlds after so many frames
//   erected=<x>,<y>                        the blueprint there is done
//   desk                                   what the menu is left with after the last call, which world the game shows, and those that it showed on the way
public static partial class Program {
    static bool ticks,late;
    static int waited,recount;
    static double tock;
    // As Constructable.PlaceDiggables
    public static void Clear(GameObject g){
        var plan=g.GetComponent<Constructable>();
        BuildingDef.Native(()=>{
            foreach(int c in g.Cells()){
                if(plan.Digs(c)){
                    var dig=Grid.Objects[c,(int)ObjectLayer.DigPlacer];var at=Grid.CellToXY(c);
                    if(dig==null)(dig=Thing("Digging","",at.x,at.y,Box(1,1))).Add(new Diggable());
                    (dig.GetComponent<Prioritizable>()??dig.Add(new Prioritizable())).SetMasterPriority(g.GetComponent<Prioritizable>().GetMasterPriority());
                }else if(g.GetComponent<Building>().Def.ObjectLayer==ObjectLayer.Building)
                    foreach(var u in UnityEngine.Object.World.Where(o=>o.Cells().Contains(c)).SelectMany(o=>o.parts.OfType<Uprootable>()).Where(u=>u.canBeUprooted)){if(!u.IsMarkedForUproot)u.Mark(new Chore().id);plan.Uproots.Add(u);}
            }
            return 0;
        });
    }
    static bool Placing(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q=="desk"){
            var panel=PlanScreen.Instance.ProductInfoScreen.materialSelectionPanel;var p=panel==null?new PrioritySetting(PriorityScreen.PriorityClass.basic,5):panel.PriorityScreen.GetLastSelectedPriority();
            Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{frames=waited,clicks=DragTool.Clicks,priority=p.priority_class==PriorityScreen.PriorityClass.topPriority?"!":p.priority_value.ToString(),
                select=PlayerController.Instance.ActiveTool==SelectTool.Instance,building=PlanScreen.Instance.ProductInfoScreen.currentDef!=null,shows=ClusterManager.Shown,visits=ClusterManager.Visits,dragging=BuildTool.Instance.Dragging || WireBuildTool.Instance.Dragging || UtilityBuildTool.Instance.Dragging}));
            return true;
        }
        if(q.StartsWith("joints=")){
            var p=q.Substring(7).Split(',');int c=Grid.XYToCell(Int32.Parse(p[0]),Int32.Parse(p[1]));
            Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(UnityEngine.Object.World.Where(g=>g.Cells().Contains(c) && g.GetComponent<KAnimGraphTileVisualizer>()!=null).Select(g=>(int)g.GetComponent<KAnimGraphTileVisualizer>().Connections)));
            return true;
        }
        if(q.StartsWith("place|") || q.StartsWith("drag|")){
            DragTool.New=(def,cell,turn)=>{
                var at=Grid.CellToXY(cell);
                var g=Build(def.PrefabID,MapReader.Clean(def.Name),at.x,at.y,1,1,true,null);
                g.GetComponent<Building>().Def=def;
                if(def.PermittedRotations!=PermittedRotations.Unrotatable)g.Add(new Rotatable{to=turn});
                if(def.isUtility)g.Add(new KAnimGraphTileVisualizer());
                return g;
            };
            var order=new BenchRun.BlueprintOrder(worlds,reader,()=>late?tock++:0,()=>blocked,w=>w.HasValidCount && waited>=recount);
            string text=null;
            waited=0;
            Watch.On=true;ClusterManager.Asked=true;ClusterManager.Visits.Clear();
            PlanScreen.Instance.Update();
            try{
                var steps=order.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;waited++;Frames.Next();PlanScreen.Instance.Update();if(ticks)GameClock.Instance.seconds++;}
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message,began=order.Began});}
            order.Close();
            Watch.On=false;ClusterManager.Asked=false;
            Console.WriteLine(text);
            return true;
        }
        var s=q.Split('=');
        if(s.Length!=2)return false;
        switch(s[0]){
            case "shows":ClusterManager.Shown=Int32.Parse(s[1]);return true;
            case "more":
                Plan("Pipes","Pipes",false,"Wire:default","HighWattageWire:default","LiquidConduit:default","FarmTile:default","Bed:default","Press:default","Shelf:default");
                Action<BuildingDef> wire=d=>{d.isKAnimTile=d.isUtility=true;d.ObjectLayer=ObjectLayer.Wire;d.TileLayer=ObjectLayer.WireTile;d.ReplacementLayer=ObjectLayer.ReplacementWire;d.BuildingComplete.Add(new Wire());};
                Def("Wire","Wire",1,1,"Metal:25",wire);
                Def("HighWattageWire","Heavy Wire",1,1,"Metal:100",d=>{wire(d);d.BuildLocationRule=BuildLocationRule.NotInTiles;});
                Def("LiquidConduit","Liquid Pipe",1,1,"BuildableRaw:100",d=>{d.isKAnimTile=d.isUtility=true;d.ObjectLayer=ObjectLayer.LiquidConduit;d.TileLayer=ObjectLayer.LiquidConduitTile;d.ReplacementLayer=ObjectLayer.ReplacementLiquidConduit;});
                Def("FarmTile","Farm Tile",1,1,"BuildableRaw:100",d=>{d.BuildLocationRule=BuildLocationRule.Tile;d.ObjectLayer=ObjectLayer.FoundationTile;d.ReplacementLayer=ObjectLayer.ReplacementTile;d.Replaceable=true;d.PermittedRotations=PermittedRotations.FlipV;});
                Def("Bed","Cot",2,2,"Metal:50",d=>{d.BuildLocationRule=BuildLocationRule.OnFloor;d.PermittedRotations=PermittedRotations.FlipH;});
                Def("Press","Press",3,2,"Metal:100",d=>d.BuildLocationRule=BuildLocationRule.OnFloor);
                Def("Shelf","Shelf",2,1,"Metal:10",d=>d.PermittedRotations=PermittedRotations.FlipH);
                return true;
            case "twin":Plan("Twins","Twins",false,"Twin:default");Def("Twin","Ladder",1,1,"Metal:1");return true;
            case "discard":Destroy(UnityEngine.Object.World.First(g=>g.cell==Grid.XYToCell(Int32.Parse(s[1].Split(',')[0]),Int32.Parse(s[1].Split(',')[1])) && g.parts.OfType<Constructable>().Any()));return true;
            case "lacks":Assets.Defs[s[1]].perk=true;return true;
            case "unique":Assets.Defs[s[1]].BuildingComplete.GetComponent<KPrefabID>().tags.Add("UniquePerWorld");return true;
            case "recount":recount=Int32.Parse(s[1]);return true;
            case "erected":var done=UnityEngine.Object.World.First(g=>g.cell==Grid.XYToCell(Int32.Parse(s[1].Split(',')[0]),Int32.Parse(s[1].Split(',')[1])) && g.parts.OfType<Constructable>().Any());Clean(done);Destroy(done);return true;
            case "last":MaterialSelector.Last.Add(s[1]);return true;
            case "alone":Assets.Defs[s[1]].OnePerWorld=true;return true;
            case "late":late=true;return true;
            case "line":
                var l=s[1].Split(',');bool plan=l[4]=="-";
                var made=Build(l[0],MapReader.Clean(Assets.Defs[l[0]].Name),Int32.Parse(l[1]),Int32.Parse(l[2]),1,1,plan,null);
                made.GetComponent<Building>().Def=Assets.Defs[l[0]];
                made.Add(new KAnimGraphTileVisualizer{Connections=(UtilityConnections)Int32.Parse(l[3])});
                if(!plan)made.GetComponent<Deconstructable>().constructionElements=new[]{new Tag(l[4])};
                return true;
            case "never":DragTool.Never=true;return true;
            case "crash":DragTool.Broken=true;return true;
            case "free":MaterialSelector.Free=true;return true;
            case "ticks":ticks=true;return true;
            case "made":var n=s[1].Split(',');Of(n[0]).GetComponent<Deconstructable>().constructionElements=new[]{new Tag(n[1])};return true;
        }
        return false;
    }
}
