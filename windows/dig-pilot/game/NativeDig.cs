using System;
using System.Collections.Generic;
using System.Reflection;
using Klei.Input;
using UnityEngine;

// Orders one dig the way a player does: pick ONI's dig tool, press and release on one tile.
// ONI decides the outcome. Nothing here calls PlaceDig, SimMessages or Instantiate, and nothing is clicked twice.
namespace DigPilot {
    internal enum Outcome {
        Pending,
        Refused,        // no click was made
        Ordered,        // a new dig marker is on the tile. The tile has not been dug
        NotPlaced,      // clicked, and no new marker appeared
        Unknown         // a call failed after the click may have started
    }

    internal sealed class NativeDig {
        const BindingFlags Hidden=BindingFlags.Instance|BindingFlags.NonPublic;
        static readonly FieldInfo mode=typeof(DragTool).GetField("mode",Hidden),area=typeof(DragTool).GetField("areaVisualizer",Hidden);
        const int Box=1,Settle=8;       // frames for the new marker to start
        public readonly int X,Y;
        public Outcome Outcome {get;private set;}
        public string Reason {get;private set;}     // a fixed word for the player
        public string Detail {get;private set;}     // operator log only
        public GameObject Marker {get;private set;}
        readonly System.Action claim;                    // must throw if an order was already given
        enum Step {Start,Click,Check}
        Step step;
        int resume=-1,cell;
        double clock;

        public NativeDig(int x,int y,System.Action claimOnce){X=x;Y=y;claim=claimOnce;}
        public bool Done {get{return Outcome!=Outcome.Pending;}}

        // Call once per frame on the main thread until it returns true.
        public bool Tick(){
            if(Done || Time.frameCount<resume)return Done;
            bool clicked=step==Step.Check;
            try{
                string why=Blocked();
                if(step==Step.Start){
                    if(why!=null){End(Outcome.Refused,"game_not_ready",why);return true;}
                    why=Tile(X,Y,out cell);
                    if(why!=null){End(Outcome.Refused,why,null);return true;}
                    clock=GameClock.Instance.GetTimeAsDouble();
                    PlayerController.Instance.ActivateTool(DigTool.Instance);
                    resume=Time.frameCount+2;step=Step.Click;
                }else if(step==Step.Click){
                    // The world and the tool may have changed since the last frame. Look again, then click at once.
                    if(why==null)why=Armed();
                    if(why==null && GameClock.Instance.GetTimeAsDouble()!=clock)why="time moved";
                    if(why!=null){End(Outcome.Refused,"game_not_ready",why);return true;}
                    why=Tile(X,Y,out cell);
                    if(why!=null){End(Outcome.Refused,why,"changed before the click");return true;}
                    claim();
                    clicked=true;
                    Click();
                    resume=Time.frameCount+Settle;step=Step.Check;
                }else{
                    var now=Grid.Objects[cell,(int)ObjectLayer.DigPlacer];
                    var dig=now==null?null:now.GetComponent<Diggable>();
                    if(dig==null || !dig.WillDigTile())End(Outcome.NotPlaced,"not_placed",why);
                    else if(!Grid.Solid[cell])End(Outcome.Unknown,"outcome_unknown","the tile is gone");
                    else{Marker=now;End(Outcome.Ordered,null,why);}
                }
            }catch(Exception e){
                End(clicked?Outcome.Unknown:Outcome.Refused,clicked?"outcome_unknown":"game_not_ready",e.ToString());
            }
            return Done;
        }

        void End(Outcome o,string reason,string detail){
            Outcome=o;Reason=reason;Detail=detail;
            if(SelectTool.Instance==null || PlayerController.Instance==null)return;
            try{PlayerController.Instance.ActivateTool(SelectTool.Instance);}      // as Escape
            catch(Exception e){Detail+=" / tool not put away: "+e;}
        }

        void Click(){
            var tool=DigTool.Instance;
            var at=Grid.CellToPosCCC(cell,Grid.SceneLayer.Building);
            // Both in one call. Across frames ONI would stretch the box to the real mouse and mark many tiles.
            try{tool.OnLeftClickDown(at);}
            finally{
                try{tool.OnLeftClickUp(at);}
                finally{if(tool.Dragging)tool.CancelDragging();}
            }
        }

        // Why this tile takes no order, in words a player could find out by looking. Null if it does.
        // Hidden, outside the map and in another world all give the same answer.
        internal static string Tile(int x,int y,out int cell){
            cell=-1;
            if(x<0 || y<0 || x>=Grid.WidthInCells || y>=Grid.HeightInCells)return "not_revealed";
            cell=Grid.XYToCell(x,y);
            if(!Seen(cell))return "not_revealed";
            if(Grid.Objects[cell,(int)ObjectLayer.DigPlacer]!=null)return "already_marked";
            if(!Grid.Solid[cell])return "nothing_to_dig";
            if(Grid.Foundation[cell])return "built_tile";
            if(Grid.Element[cell].hardness==255)return "too_hard";
            return null;
        }
        internal static bool Seen(int cell){
            return Grid.IsValidCell(cell) && Grid.WorldIdx[cell]==ClusterManager.Instance.activeWorldId && Grid.Visible[cell]>0;
        }

        // Objects ONI's own code reaches when the dig tool is picked and clicked.
        static IEnumerable<string> Missing(){
            if(Camera.main==null)yield return "main camera";
            if(PlayerController.Instance==null)yield return "PlayerController";
            if(SelectTool.Instance==null)yield return "SelectTool";
            if(KScreenManager.Instance==null)yield return "KScreenManager";
            if(NameDisplayScreen.Instance==null)yield return "NameDisplayScreen";
            if(OverlayScreen.Instance==null)yield return "OverlayScreen";
            if(ToolMenu.Instance==null)yield return "ToolMenu";
            else{
                if(ToolMenu.Instance.toolParameterMenu==null)yield return "ToolParameterMenu";
                if(ToolMenu.Instance.PriorityScreen==null)yield return "PriorityScreen";
            }
            if(DigTool.Instance==null)yield return "DigTool";
            else if((UnityEngine.Object)area.GetValue(DigTool.Instance)==null)yield return "dig area box";       // without it a release does nothing
        }

        // Anything under which this would not be ordinary, paused, survival play.
        internal static string Blocked(){
            string gone=String.Join(", ",new List<string>(Missing()).ToArray());
            if(gone!="")return "missing: "+gone;
            if(DebugHandler.InstantBuildMode || Game.Instance.SandboxModeActive)return "debug or sandbox mode is on";
            if(!PropertyTextures.IsFogOfWarEnabled)return "fog of war is off";
            if(!SpeedControlScreen.Instance.IsPaused)return "not paused";
            if(!(InterfaceTool.ActiveConfig.DigAction is MarkCellDigAction))return "the dig tool would dig at once instead of marking";
            return null;
        }
        // Can only be read once the tool is in hand.
        static string Armed(){
            if(PlayerController.Instance.ActiveTool!=DigTool.Instance)return "the dig tool was put away";
            if((int)mode.GetValue(DigTool.Instance)!=Box)return "the dig tool is not in box mode";
            if(!DigTool.Instance.IsActiveLayer(ToolParameterMenu.FILTERLAYERS.TILES))return "the dig filter leaves out tiles";
            return null;
        }
    }
}
