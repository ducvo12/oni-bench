using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using UnityEngine;

// One blueprint, or those of one drag, for the build of map-v1. It goes the way of the player: press the button in the construction menu, choose materials, direction
// and priority there, and click one tile or drag along a path with the tool that the menu then hands over. The game selects the default materials, checks the place,
// connects lines and gives the orders. This file calls nothing that places something by itself. NativeBuild.cs of the cot pilot does the same for one cot, and its
// clicks have worked live.
//
// The menu, its stock and its tool belong to the world that the game shows. For another one that the player can view, this shows it as the player would and goes
// back at the end, whatever happened. That does not let time run, and the game itself puts the camera back where it was in each world (UserNavigation).
// It takes many frames, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class BlueprintOrder {
        const string PlainLook="DEFAULT_FACADE";
        const int Recount=3000;                                         // frames for the game to count what is in another world, one material in each
        const int Patience=30;                                          // frames for a new blueprint to start
        const double Slice=.5;                                          // seconds of clicks for one frame. Between two frames the menu can take the tool away
        const BindingFlags Hidden=BindingFlags.Instance|BindingFlags.NonPublic;
        static readonly FieldInfo selectors=typeof(MaterialSelectionPanel).GetField("materialSelectors",Hidden);
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        readonly Func<WorldContainer,bool> counted;
        public bool Began {get;private set;}                            // an order may have been given
        WorldContainer world;BuildingDef def;Orientation turn;PrioritySetting priority;Tag[] wanted;
        DragTool tool;CellOffset[] cells;                               // all from the tile that the player points at
        PriorityScreen screen;PrioritySetting before;
        int? home;                                                      // the world to go back to
        string reason;
        // notReady: why the game takes no orders now, or null. stock: has the game counted everything in this world since the time stopped?
        public BlueprintOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady,Func<WorldContainer,bool> stock){
            worlds=shared;maps=reader;now=clock;blocked=notReady;counted=stock;
            if(selectors==null)throw new MissingFieldException("MaterialSelectionPanel","materialSelectors");
        }

        static string Plain(string s){return Regex.Replace(s,@"\s","").ToUpperInvariant();}
        static string Text(string s){return Encoding.UTF8.GetString(Convert.FromBase64String(s.Replace('-','+').Replace('_','/')+new string('=',(4-s.Length%4)%4)));}
        static string Line(string s){return Regex.Replace(MapReader.Clean(s),@"\s+"," ");}
        static string No(string error,object more=null){return JsonConvert.SerializeObject(new{error,more});}
        static string Refuse(string why){return JsonConvert.SerializeObject(new{accepted=false,reason=why});}
        // Between two updates of the menu, which looks at ten buildings per frame. An earlier order can have changed what there is to build with.
        static int Sweep {get{return (Assets.BuildingDefs.Count+9)/10+2;}}

        // <session>|place|<world>|<type>|<orientation or ->|<priority>|<materials with commas, or ->|<x>,<y>, or the same with drag and <x>,<y>;<x>,<y>;...
        // The names are base64url of UTF-8. For place, the point is the lower left tile of the building as it will stand. For drag, the points are where the mouse is.
        public IEnumerator<string> Start(string[] q){
            Began=false;reason=null;screen=null;
            world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return Say("{}");
            string bad=Settle(q);
            if(bad!=null)return Say(bad);
            cells=def.PlacementOffsets.Select(o=>Rotatable.GetRotatedCellOffset(o,turn)).ToArray();
            var points=q[7].Split(';').Select(p=>p.Split(',')).Select(p=>new CellOffset(Int32.Parse(p[0]),Int32.Parse(p[1]))).ToArray();
            return q[1]=="drag"?Drag(points):Place(points[0].x-cells.Min(c=>c.x),points[0].y-cells.Min(c=>c.y));
        }
        static IEnumerator<string> Say(string answer){yield return answer;}

        // x and y are the tile that the player would click.
        IEnumerator<string> Place(int x,int y){
            if(!Fits(x,y)){yield return No("outside");yield break;}
            if(!Revealed(x,y)){yield return JsonConvert.SerializeObject(new{accepted=false,hidden=true});yield break;}
            float clock=GameClock.Instance.GetTime();
            foreach(var step in Open(clock))yield return step;
            if(reason!=null){yield return Refuse(reason);yield break;}
            int cell=Grid.XYToCell(x,y);
            var old=Blueprint(cell);
            var at=At(cell);
            var earlier=Earlier(Area(x,y));
            string why;
            tool.OnMouseMove(at);
            bool fits=def.IsValidPlaceLocation(tool.visualizer,at,turn,out why);                    // what the card at the cursor says
            Press(new[]{cell});
            GameObject plan=null;
            for(int wait=0;wait<Patience;wait++){
                yield return null;Ready(clock);
                plan=Blueprint(cell);
                if(plan==old)plan=null;
                if(plan!=null?plan.GetComponent<Constructable>().isSpawned:!fits && wait>0)break;
            }
            if(plan==null){yield return Refuse(fits?null:Line(why));yield break;}
            Check(plan);
            yield return JsonConvert.SerializeObject(new{accepted=true,key=MapReader.Key(plan),materials=Materials(plan),warnings=Warnings(plan),covers=Covered(earlier,Area(x,y))});
        }

        // The tiles that the mouse passes, from point to point. The game asks for each of them whether it is revealed and then, for a building or a tile, does the same
        // as for a click on it (DragTool.AddDragPoint, BuildTool.OnDragTool). A line, such as a wire, is drawn first and placed and connected when the button is released.
        IEnumerator<string> Drag(CellOffset[] points){
            if(!points.All(p=>MapReader.Inside(world,p.x,p.y))){yield return No("path");yield break;}
            var path=new List<int>{Grid.XYToCell(points[0].x,points[0].y)};
            for(int i=1;i<points.Length;i++){
                int dx=Math.Sign(points[i].x-points[i-1].x),dy=Math.Sign(points[i].y-points[i-1].y);
                for(int x=points[i-1].x,y=points[i-1].y;x!=points[i].x || y!=points[i].y;)path.Add(Grid.XYToCell(x+=dx,y+=dy));
            }
            var all=path.Distinct().ToArray();
            var seen=new HashSet<int>(all.Where(c=>{var p=Grid.CellToXY(c);return Revealed(p.x,p.y);}));
            if(seen.Count==0){yield return Sum(0,0,all.Length,null,null,null,"hidden",null);yield break;}
            float clock=GameClock.Instance.GetTime();
            foreach(var step in Open(clock))yield return step;
            if(reason!=null){yield return Sum(0,0,all.Length,null,null,reason,null,null);yield break;}
            var earlier=Earlier(all.Select(c=>Grid.CellToXY(c)).Where(p=>Fits(p.x,p.y)).SelectMany(p=>Area(p.x,p.y)));

            var tried=new Dictionary<int,GameObject>();                 // where there can be a new blueprint now, with the one from before
            string first=null,code=null;                                // why the first tile got nothing
            int joined=0;
            var covered=new HashSet<int>();
            if(tool==BuildTool.Instance){
                double began=now();
                foreach(int cell in all){
                    if(now()-began>Slice){
                        yield return null;Ready(clock);began=now();
                        if(!Choose())break;
                    }
                    var p=Grid.CellToXY(cell);
                    string why=null;
                    if(!seen.Contains(cell)){if(first==null && code==null)code="hidden";continue;}
                    if(!Fits(p.x,p.y)){if(first==null && code==null)code="outside";continue;}
                    var area=Area(p.x,p.y);
                    // A building that can be turned only takes its tiles when it starts, a frame later. Until then the game would put the next one over it.
                    if(covered.Overlaps(area))continue;
                    var old=Blueprint(cell);
                    var at=At(cell);
                    tool.OnMouseMove(at);
                    bool fits=def.IsValidPlaceLocation(tool.visualizer,at,turn,out why);
                    Press(new[]{cell});
                    bool made=Blueprint(cell)!=old;
                    if(!fits && !made && def.ReplacementLayer!=ObjectLayer.NumLayers && def.PermittedRotations!=PermittedRotations.Unrotatable){
                        for(int wait=0;wait<2;wait++){yield return null;Ready(clock);}
                        made=Blueprint(cell)!=old;
                        if(!Choose()){if(made)tried[cell]=old;break;}
                    }
                    if(fits || made){tried[cell]=old;covered.UnionWith(area);}
                    else if(first==null && code==null)first=Line(why);
                    if(PlayerController.Instance.ActiveTool!=tool)break;                             // there can only be one in a world, and the game ends the drag
                }
            }else{
                var before=seen.ToDictionary(c=>c,Joints);
                foreach(int cell in seen)tried[cell]=Blueprint(cell);
                // The button is released before a tile that is not revealed, and pressed behind it. Else the game would join both sides around the corner.
                for(int i=0,end;i<path.Count;i=end+1){
                    for(end=i;end<path.Count && seen.Contains(path[end]);)end++;
                    if(end>i)Press(path.GetRange(i,end-i));
                }
                foreach(int cell in all){
                    if(!seen.Contains(cell)){if(first==null && code==null)code="hidden";continue;}
                    if(Blueprint(cell)!=tried[cell])continue;
                    tried.Remove(cell);
                    if(Joints(cell)!=before[cell])joined++;
                    else if(first==null && code==null){
                        string why;
                        if(!def.IsValidPlaceLocation(tool.visualizer,At(cell),turn,out why))first=Line(why);
                    }
                }
            }
            for(int wait=0;wait<Patience && tried.Any(t=>{var plan=Blueprint(t.Key);return plan==t.Value || !plan.GetComponent<Constructable>().isSpawned;});wait++){yield return null;Ready(clock);}
            covered.Clear();
            string[] used=null;
            var warnings=new List<string>();
            int placed=0;
            foreach(int cell in tried.Keys.Where(c=>Blueprint(c)!=tried[c])){
                var plan=Blueprint(cell);
                Check(plan);
                placed++;
                used=used??Materials(plan);
                var p=Grid.CellToXY(cell);
                covered.UnionWith(Area(p.x,p.y));
                warnings.AddRange(Warnings(plan).Except(warnings).ToArray());
            }
            bool nothing=placed+joined==0;
            yield return Sum(placed,joined,all.Count(c=>!covered.Contains(c))-joined,used,warnings,reason??(nothing?first:null),nothing && reason==null?code:null,Covered(earlier,covered));
        }
        // code: hidden or outside, for a reason that the game does not say
        static string Sum(int placed,int joined,int skipped,string[] materials,List<string> warnings,string why,string code,string[] covers){
            return JsonConvert.SerializeObject(new{placed,joined_existing=joined,skipped,materials=materials??new string[0],warnings=warnings??new List<string>(),reason=why,code,covers=covers??new string[0]});
        }

        static Vector3 At(int cell){return Grid.CellToPosCCC(cell,Grid.SceneLayer.Building);}
        // Whether the whole building would be inside the world, if the player points at this tile
        bool Fits(int x,int y){return cells.All(c=>MapReader.Inside(world,x+c.x,y+c.y));}
        int[] Area(int x,int y){return cells.Select(c=>Grid.XYToCell(x+c.x,y+c.y)).ToArray();}
        // The tool only asks whether the tile at the mouse is revealed. The rest of the building can be in the fog, and the answer is what the player gets there:
        // whether the game takes it, and if not, the words at the cursor. Nothing else is said about hidden tiles.
        bool Revealed(int x,int y){return MapReader.Inside(world,x,y) && Grid.IsVisible(Grid.XYToCell(x,y));}

        // The digs and uproots that the player sees and that no blueprint needs. A blueprint over one of them leaves it as it is, but takes it away when it is
        // cancelled or done (Constructable.OnCleanUp). What a new blueprint orders for itself is not among them.
        List<Found> Earlier(IEnumerable<int> area){
            var under=new HashSet<int>(area);var none=new HashSet<GameObject>();
            return Marks(null,at=>at.Any(under.Contains)).Where(f=>!CancelOrders.Ordered(f,none)).ToList();
        }
        IEnumerable<Found> Marks(Func<GameObject,bool> only,Func<int[],bool> at){return maps.Look(new[]{world},only,at).Where(f=>f.Kind=="order" && (f.Action=="dig" || f.Action=="uproot"));}
        // Those that are still ordered and have a tile that the player sees under the new blueprints
        string[] Covered(List<Found> earlier,ICollection<int> area){
            var under=earlier.Where(f=>f.Go && f.At.Any(area.Contains)).ToList();
            if(under.Count==0)return new string[0];
            var there=new HashSet<GameObject>(under.Select(f=>f.Go));
            var left=new HashSet<string>(Marks(there.Contains,null).Select(f=>f.Key));
            return under.Select(f=>f.Key).Where(left.Contains).ToArray();
        }

        // Press, move and release in one frame. Later the game would draw a line from here to the real mouse. The mouse is already at the first tile.
        void Press(IList<int> along){
            Began=true;
            try{
                tool.OnMouseMove(At(along[0]));
                tool.OnLeftClickDown(At(along[0]));
                foreach(int cell in along.Skip(1))tool.OnMouseMove(At(cell));
            }finally{
                try{tool.OnLeftClickUp(At(along[along.Count-1]));}
                finally{if(tool.Dragging)tool.CancelDragging();}
            }
        }
        // To which sides the line on this tile is connected, or null without a line. Its blueprint has this too.
        UtilityConnections? Joints(int cell){
            var go=Grid.Objects[cell,(int)def.TileLayer];
            var line=go==null?null:go.GetComponent<KAnimGraphTileVisualizer>();
            return line==null?(UtilityConnections?)null:line.Connections;
        }

        // A new blueprint must be as the menu stood
        void Check(GameObject plan){
            var order=plan.GetComponent<Constructable>();
            if(!order.isSpawned)throw new InvalidOperationException("the blueprint did not start");
            if(!order.SelectedElementsTags.SequenceEqual(wanted))throw new InvalidOperationException("the blueprint has other materials than the menu");
            var set=plan.GetComponent<Prioritizable>();
            if(set!=null && !Same(set.GetMasterPriority(),priority))throw new InvalidOperationException("the blueprint has another priority than the menu");
        }
        static string[] Materials(GameObject plan){return plan.GetComponent<Constructable>().SelectedElementsTags.Select(t=>MapReader.Called(t)).ToArray();}
        // The game shows these at the blueprint, also when it is partly in the fog, and so does inspect_id.
        static IEnumerable<string> Warnings(GameObject plan){
            var b=Db.Get().BuildingStatusItems;
            return StatusReader.Status(plan,e=>e.item==b.ColonyLacksRequiredSkillPerk || e.item==b.ClusterColonyLacksRequiredSkillPerk || e.item==b.InvalidBuildingLocation);
        }

        // Opens the menu and takes the tool. Afterwards reason says why it does not hand it over, and wanted has the materials, also those that the menu has chosen.
        IEnumerable<string> Open(float clock){
            Still(clock);
            int shown=ClusterManager.Instance.activeWorldId;
            if(world.id!=shown){
                for(int wait=0;!counted(world);wait++){
                    if(wait>Recount)throw new InvalidOperationException("the stock of the world is not counted");
                    yield return null;Still(clock);
                }
                home=shown;
                ClusterManager.Instance.SetActiveWorld(world.id);
                yield return null;
            }
            Ready(clock);
            SelectTool.Instance.Activate();
            for(int wait=Sweep;wait>0;wait--){yield return null;Ready(clock);}
            // Once more a frame later, when the preview at the cursor has started. Nothing is pressed twice.
            for(int n=0;n<2;n++){
                if(!Choose())yield break;
                if(n==0){yield return null;Ready(clock);}
            }
            wanted=PlanScreen.Instance.ProductInfoScreen.materialSelectionPanel.GetSelectedElementAsList.ToArray();
        }

        // What is wrong with the request, whatever the place, or null.
        string Settle(string[] q){
            string name=Plain(Text(q[3]));
            var found=BuildReader.Unlocked().Where(d=>Plain(MapReader.TypeName(d))==name).Distinct().ToArray();
            if(found.Length!=1)return No(found.Length==0?"type":"ambiguous");
            def=found[0];
            if(Category()==null)return No("module");
            var ways=BuildReader.Turns(def);
            int way=q[4]=="-"?0:ways.FindIndex(t=>InspectReader.Way(t)==q[4]);
            if(way<0)return No("orientation",ways.Select(InspectReader.Way));
            turn=ways[way];
            priority=q[5]=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(q[5]));
            // As PlanScreen.OnRecipeElementsFullySelected
            tool=!def.isKAnimTile || !def.isUtility?BuildTool.Instance:def.BuildingComplete.GetComponent<Wire>()!=null?(DragTool)WireBuildTool.Instance:UtilityBuildTool.Instance;
            wanted=null;
            if(q[6]=="-")return null;
            var names=q[6].Split(',').Select(Text).ToArray();
            var needs=def.CraftRecipe.Ingredients;
            if(names.Length!=needs.Count)return No("ingredients",needs.Count);
            wanted=new Tag[names.Length];
            for(int i=0;i<names.Length;i++){
                var fit=BuildReader.Choices(needs[i].tag).Where(t=>Plain(MapReader.Called(t))==Plain(names[i])).ToArray();
                if(fit.Length!=1)return No("material",i+1);
                wanted[i]=fit[0];
            }
            return null;
        }

        // What must hold in every frame, and what also must hold once the menu is on the right world.
        void Still(float clock){
            string why=blocked();
            if(why==null && GameClock.Instance.GetTime()!=clock)why="time moved";
            if(why!=null)throw new InvalidOperationException(why);
        }
        void Ready(float clock){
            Still(clock);
            string why=ClusterManager.Instance.activeWorldId!=world.id?"the game shows another world":null;
            if(why==null && (PlanScreen.Instance==null || tool==null || SelectTool.Instance==null || PlayerController.Instance==null || Camera.main==null))why="no construction menu";
            if(why==null && MaterialSelector.AllowInsufficientMaterialBuild())why="the game builds without materials";
            if(why==null && !ClusterManager.Instance.activeWorld.worldInventory.HasValidCount)why="stock not counted yet";
            if(why!=null)throw new InvalidOperationException(why);
        }

        string Category(){
            foreach(var plan in TUNING.BUILDINGS.PLANORDER)foreach(var item in plan.buildingAndSubcategoryData)
                if(item.Key==def.PrefabID)return HashCache.Get().Get(plan.category);
            return null;
        }

        // Makes the menu and its tool hold what was asked for. False, with the reason, if the menu does not hand over the tool or a material.
        bool Choose(){
            var plan=PlanScreen.Instance;var info=plan.ProductInfoScreen;
            // The list of buttons only has those of the open category. Pressing the button again would let go of the building.
            if(!plan.activeCategoryBuildingToggles.ContainsKey(def))plan.OpenCategoryByName(Category());
            PlanBuildingToggle button;
            if(!plan.activeCategoryBuildingToggles.TryGetValue(def,out button) || !button.gameObject.activeSelf)throw new InvalidOperationException("no button for "+def.PrefabID);
            if(info.currentDef!=def)plan.CopyBuildingOrder(def,PlainLook);
            if(info.currentDef!=def)throw new InvalidOperationException("the menu shows another building");
            var panel=info.materialSelectionPanel;
            if(screen==null){screen=panel.PriorityScreen;before=screen.GetLastSelectedPriority();}
            if(PlayerController.Instance.ActiveTool!=tool){reason=Line(plan.GetTooltipForBuildable(def));return false;}
            var lists=(List<MaterialSelector>)selectors.GetValue(panel);
            for(int i=0;wanted!=null && i<wanted.Length;i++){
                // The menu ignores a click on a material that it has too little of.
                if(lists[i].CurrentSelectedElement!=wanted[i])lists[i].TrySelectMaterial(wanted[i],def.CraftRecipe,false);
                if(lists[i].CurrentSelectedElement!=wanted[i]){reason="Not enough "+MapReader.Called(wanted[i]);return false;}
            }
            var turned=tool as BuildTool;                               // a line cannot be turned
            if(turned!=null && turned.GetBuildingOrientation!=turn)turned.SetToolOrientation(turn);  // after the materials, which hand over the tool anew
            screen.SetScreenPriority(priority,false);
            if(PlayerController.Instance.ActiveTool!=tool || turned!=null && turned.GetBuildingOrientation!=turn || !Same(plan.GetBuildingPriority(),priority))
                throw new InvalidOperationException("the construction tool did not take the choice");
            return true;
        }
        static bool Same(PrioritySetting a,PrioritySetting b){return a.priority_class==b.priority_class && a.priority_value==b.priority_value;}

        GameObject Blueprint(int cell){
            foreach(var layer in new[]{def.ObjectLayer,def.TileLayer,def.ReplacementLayer}){
                if(layer==ObjectLayer.NumLayers)continue;
                var go=Grid.Objects[cell,(int)layer];
                if(go==null || go.GetComponent<Constructable>()==null)continue;
                var building=go.GetComponent<Building>();
                if(building!=null && building.Def==def)return go;
            }
            return null;
        }

        // Puts the menu away and shows the world from before, whatever happened. build_cot takes the priority that stands there.
        public void Close(){
            try{
                if(screen!=null)screen.SetScreenPriority(before,false);
                screen=null;
                if(SelectTool.Instance!=null)SelectTool.Instance.Activate();
            }finally{
                int? back=home;home=null;
                if(back!=null)ClusterManager.Instance.SetActiveWorld(back.Value);
            }
        }
    }
}
