using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEngine;

// Orders buildings through ONI's own build menu and build tool: pick a button, pick a material, click a cell.
// ONI decides every outcome. This class never calls TryPlace, Build or Instantiate, and never repeats a click.
// It is a library with no mod entry point, so ONI cannot start it by itself. See README.md.
namespace NativePlacement {
    public sealed class Order {
        public string Building,Material;      // prefab ID, element ID or null for ONI's own choice
        public int X,Y;                       // ONI grid cell, y up. A 2x2 cot is ordered by its bottom left cell.
        public Order(string building,int x,int y,string material=null){Building=building;X=x;Y=y;Material=material;}
    }

    public enum Outcome {
        NotAttempted,   // no click was made and none will be
        NotSelected,    // the menu did not hand over a blueprint. Text holds ONI's own message, if it showed one
        Unknown,        // the cell is unrevealed, or a call failed and the result was not confirmed
        Unchanged,      // clicked, and no new blueprint appeared
        Placed,         // a new blueprint is visible. Not built yet
        Completed,      // the finished building is visible
        Absent          // the blueprint is gone and no new finished building is visible
    }

    public sealed class Result {
        public readonly Order Order;
        public Outcome Outcome;
        public string Material;               // what ONI used, once placed
        public string Text;                   // words ONI put on screen
        internal BuildingDef Def;
        internal GameObject Plan,Before,BuiltBefore;
        internal Result(Order order){Order=order;}
    }

    public sealed class NativeBuild {
        const string PlainLook="DEFAULT_FACADE";
        public readonly List<Result> Results=new List<Result>();
        public bool Done {get;private set;}
        public string Stopped {get;private set;}      // why the batch ended early. For the host, not the player
        public Exception Fault {get;private set;}     // for the host log only
        int next,resume=-1;
        float clock;
        enum Step {Start,Select,Click,Check}
        Step step=Step.Start;

        public NativeBuild(IEnumerable<Order> orders){foreach(var o in orders)Results.Add(new Result(o));}

        // PlanScreen refreshes 10 buildings per frame, and a new blueprint reserves its material one frame later.
        // One full sweep lets the menu show the current stock before the next order.
        static int Sweep {get{return (Assets.BuildingDefs.Count+9)/10+2;}}
        void Wait(int frames,Step then){resume=Time.frameCount+frames;step=then;}

        // Call once per frame on the main thread until it returns true.
        public bool Tick(){
            if(Done || Time.frameCount<resume)return Done;
            try{
                if(step==Step.Start){
                    string first=Blocked();
                    if(first!=null){End(first);return true;}
                    clock=GameClock.Instance.GetTime();
                    SelectTool.Instance.Activate();
                    Wait(Sweep,Step.Select);
                    return false;
                }
                string why=Blocked();
                if(why==null && GameClock.Instance.GetTime()!=clock)why="time moved";
                if(step==Step.Check){Confirm(Results[next]);next++;step=Step.Select;}
                if(why!=null){End(why);return true;}
                if(next==Results.Count){End(null);return true;}
                var r=Results[next];
                if(step==Step.Select){
                    if(!CanTry(r) || !Select(r)){next++;return false;}
                    Wait(1,Step.Click);
                }else{
                    // The menu may have changed since last frame. Click only with the blueprint that was asked for.
                    if(!Select(r)){next++;step=Step.Select;return false;}
                    r.Before=Plan(r);r.BuiltBefore=Built(r);
                    r.Outcome=Outcome.Unknown;            // until the result has been read back
                    Click(r);
                    Wait(Sweep,Step.Check);
                }
            }catch(Exception e){
                Fault=e;
                if(next<Results.Count)Results[next].Outcome=Outcome.Unknown;
                End("a game call failed");
            }
            return Done;
        }

        void End(string why){
            Stopped=why;Done=true;
            if(SelectTool.Instance==null)return;
            try{SelectTool.Instance.Activate();}      // as Escape: ONI closes the menu itself
            catch(Exception e){if(Fault==null)Fault=e;}
        }

        // Conditions under which this would not be ordinary, paused, survival play.
        static string Blocked(){
            if(PlanScreen.Instance==null || BuildTool.Instance==null || SelectTool.Instance==null ||
                PlayerController.Instance==null || Camera.main==null)return "build menu not available";
            if(DebugHandler.InstantBuildMode || Game.Instance.SandboxModeActive ||
                MaterialSelector.AllowInsufficientMaterialBuild())return "debug or sandbox building is on";
            if(!PropertyTextures.IsFogOfWarEnabled)return "fog of war is off";     // every cell would count as revealed
            if(!SpeedControlScreen.Instance.IsPaused)return "not paused";
            // False after a load until time has run. Zero stock would then look like a shortage.
            if(!ClusterManager.Instance.activeWorld.worldInventory.HasValidCount)return "stock not counted yet";
            return null;
        }

        static int Cell(Result r){return Grid.XYToCell(r.Order.X,r.Order.Y);}

        static bool Seen(Result r){
            if(r.Order.X<0 || r.Order.Y<0 || r.Order.X>=Grid.WidthInCells || r.Order.Y>=Grid.HeightInCells)return false;
            int cell=Cell(r);
            // The world test matters: ONI moves a click outside the current world to that world's edge.
            return Grid.IsValidCell(cell) && Grid.WorldIdx[cell]==ClusterManager.Instance.activeWorldId && Grid.IsVisible(cell);
        }

        static bool CanTry(Result r){
            if(!Seen(r)){r.Outcome=Outcome.Unknown;return false;}
            r.Def=Assets.GetBuildingDef(r.Order.Building);
            if(r.Def==null || r.Def.isUtility || !HasButton(r.Def)){
                r.Outcome=Outcome.NotSelected;return false;     // no such button, or a wire or pipe that needs a drag
            }
            return true;
        }

        // ONI empties its button list when the menu closes, so open the building's category before looking.
        static bool HasButton(BuildingDef def){
            var plan=PlanScreen.Instance;
            if(plan.activeCategoryBuildingToggles.ContainsKey(def))return true;
            foreach(var category in TUNING.BUILDINGS.PLANORDER)
                foreach(var item in category.buildingAndSubcategoryData)
                    if(item.Key==def.PrefabID){
                        plan.OpenCategoryByName(HashCache.Get().Get(category.category));
                        return plan.activeCategoryBuildingToggles.ContainsKey(def);
                    }
            return false;
        }

        static bool Select(Result r){
            var plan=PlanScreen.Instance;
            var info=plan.ProductInfoScreen;
            // Choosing the selected building again would switch it off, so only do it when needed.
            if(info.currentDef!=r.Def)plan.CopyBuildingOrder(r.Def,PlainLook);
            r.Outcome=Outcome.NotSelected;
            PlanBuildingToggle button;
            if(info.currentDef!=r.Def || !plan.activeCategoryBuildingToggles.TryGetValue(r.Def,out button) ||
                !button.gameObject.activeSelf)return false;     // the player sees no such button. Say nothing more
            if(PlayerController.Instance.ActiveTool!=BuildTool.Instance){
                r.Text=Plain(plan.GetTooltipForBuildable(r.Def));     // drawn at the cursor by PrebuildToolHoverTextCard
                return false;
            }
            if(r.Order.Material!=null && !Material(r,info.materialSelectionPanel))return false;
            return PlayerController.Instance.ActiveTool==BuildTool.Instance;
        }

        static bool Material(Result r,MaterialSelectionPanel panel){
            var want=new Tag(r.Order.Material);
            if(panel.CurrentSelectedElement==want)return true;
            // ONI hides undiscovered materials, and ignores clicks on ones it is short of.
            if(!DiscoveredResources.Instance.IsDiscovered(want) ||
                !MaterialSelector.GetValidMaterials(r.Def.CraftRecipe.Ingredients[0].tag).Contains(want))return false;
            panel.ForceSelectPrimaryTag(want);
            return panel.CurrentSelectedElement==want;
        }

        static void Click(Result r){
            var tool=BuildTool.Instance;
            var at=Grid.CellToPosCCC(Cell(r),Grid.SceneLayer.Building);
            // Press and release in one call. Between frames ONI would drag from here to the real mouse and build a line.
            try{tool.OnMouseMove(at);tool.OnLeftClickDown(at);}
            finally{
                try{tool.OnLeftClickUp(at);}
                finally{if(tool.Dragging)tool.CancelDragging();}
            }
        }

        static GameObject Find<T>(Result r) where T:Component {
            foreach(var layer in new[]{r.Def.ObjectLayer,r.Def.TileLayer,r.Def.ReplacementLayer}){
                if(layer==ObjectLayer.NumLayers)continue;
                var go=Grid.Objects[Cell(r),(int)layer];
                if(go==null || go.GetComponent<T>()==null)continue;
                var building=go.GetComponent<Building>();
                if(building!=null && building.Def==r.Def)return go;
            }
            return null;
        }
        static GameObject Plan(Result r){return Find<Constructable>(r);}
        static GameObject Built(Result r){return Find<BuildingComplete>(r);}

        static void Confirm(Result r){
            var now=Plan(r);
            if(now==null || now==r.Before){r.Outcome=Outcome.Unchanged;return;}
            r.Plan=now;r.Outcome=Outcome.Placed;
            r.Material=now.GetComponent<Constructable>().SelectedElementsTags[0].Name;
            Label(r);
        }

        // ONI accepts a cot in mid-air and then marks it with this icon and a notification.
        static void Label(Result r){
            var bad=Db.Get().BuildingStatusItems.InvalidBuildingLocation;
            r.Text=r.Plan.GetComponent<KSelectable>().HasStatusItem(bad)?Plain(bad.Name):null;
        }

        // Read placed orders again, for example after an advance. Changes nothing in the game.
        public void Observe(){
            foreach(var r in Results){
                if(r.Outcome!=Outcome.Placed && r.Outcome!=Outcome.Absent)continue;
                if(r.Plan!=null && Plan(r)==r.Plan){r.Outcome=Outcome.Placed;Label(r);continue;}
                var built=Built(r);
                r.Text=null;
                r.Outcome=built!=null && built!=r.BuiltBefore?Outcome.Completed:Outcome.Absent;
            }
        }

        static string Plain(string s){return String.IsNullOrEmpty(s)?null:Regex.Replace(s,"<[^>]+>","").Trim();}
    }
}
