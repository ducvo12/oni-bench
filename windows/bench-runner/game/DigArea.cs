using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Dig orders on one rectangle, for the dig of map-v1. A drag of the player's dig tool asks, for each cell of its box, whether the cell is revealed, and then has
// the dig action of the active tool set mark a plant there for uprooting and the tile for digging (DragTool.OnLeftClickUp, DigTool.OnDragTool,
// MarkCellDigAction). The order gets the priority of the drag, also one that was there already. An uproot keeps the priority of its plant. This does the same
// for the cells of the rectangle, without the mouse, because a real box only reaches the world that the game shows. Like the tool, nothing here says or marks
// anything about a cell that is not revealed.
//
// It takes several frames, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer. The game starts
// a new marker in the next frame, also while it is paused, and only then the marker shows whether somebody has the skill for it.
namespace BenchRun {
    internal sealed class DigArea {
        const double Slice=.05;                                         // seconds of work for one frame
        const int Patience=30;                                          // frames for the new markers to start
        const int Impenetrable=255;                                     // a marker on such a tile takes itself back when it starts, see Diggable.OnSpawn
        readonly Worlds worlds;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // an order may have been given
        // notReady: why the game takes no orders now, or null
        public DigArea(Worlds shared,Func<double> clock,Func<string> notReady){worlds=shared;now=clock;blocked=notReady;}

        // <session>|dig_area|<world>|<left>|<bottom>|<right>|<top>|<1 to 9 or !>, both ends included. It is empty if an end is before its start.
        public IEnumerator<string> Start(string[] q){
            Began=false;
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world){yield return "{}";yield break;}
            Vector2 low=world.minimumBounds,high=world.maximumBounds;
            long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
            var priority=q[7]=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(q[7]));
            int already=0,open=0,never=0,occupied=0,unrevealed=0;
            var placed=new List<Diggable>();
            Ready();
            double began=now();
            for(long y=top;y>=bottom;y--)for(long x=left;x<=right;x++){
                if(now()-began>Slice){yield return null;Ready();began=now();}
                if(!MapReader.Inside(world,(int)x,(int)y))continue;
                int cell=Grid.XYToCell((int)x,(int)y);
                if(!Grid.IsVisible(cell)){unrevealed++;continue;}
                Began=true;
                InterfaceTool.ActiveConfig.DigAction.Uproot(cell);
                if(Grid.Objects[cell,(int)ObjectLayer.DigPlacer]!=null){already++;Mark(cell,priority);}
                else if(!Grid.Solid[cell])open++;
                else if(Grid.Foundation[cell] || Grid.Element[cell].hardness==Impenetrable)never++;
                else if(Planned(cell))occupied++;
                else placed.Add(Mark(cell,priority));
            }
            for(int wait=0;wait<Patience && placed.Any(d=>d && !d.isSpawned);wait++){yield return null;Ready();}
            int gone=placed.RemoveAll(d=>!d);                           // the game took it back
            var marks=Db.Get().BuildingStatusItems;
            int? lacking=0;
            if(placed.Any(d=>!d.isSpawned))lacking=null;
            else lacking=placed.Select(d=>d.GetComponent<KSelectable>()).Count(s=>s.HasStatusItem(marks.ColonyLacksRequiredSkillPerk) || s.HasStatusItem(marks.ClusterColonyLacksRequiredSkillPerk));
            yield return JsonConvert.SerializeObject(new{marked=placed.Count,already_marked=already,not_solid=open,undiggable=never+gone,occupied,unrevealed,insufficient_skill=lacking});
        }

        // What must hold in every frame with orders. The filters are those of the dig tool: tiles and plants, but not the natural background behind open cells.
        void Ready(){
            string why=blocked();
            if(why==null && !DigTool.Instance.IsActiveLayer(ToolParameterMenu.FILTERLAYERS.TILES))why="the dig filter leaves out tiles";
            if(why==null && !DigTool.Instance.IsActiveLayer(ToolParameterMenu.FILTERLAYERS.UPROOTPLANTS))why="the dig filter leaves out plants";
            if(why==null && DigTool.Instance.IsActiveLayer(ToolParameterMenu.FILTERLAYERS.NATURALBACKWALL))why="the dig filter takes the background too";
            if(why!=null)throw new InvalidOperationException(why);
        }
        // As DigTool.PlaceDig, which gives no order where something is to be built.
        static bool Planned(int cell){
            for(int layer=0;layer<(int)ObjectLayer.NumLayers;layer++){
                var go=Grid.Objects[cell,layer];
                if(go!=null && go.GetComponent<Constructable>()!=null)return true;
            }
            return false;
        }
        // The tool goes the same way for an order that is there already, and gets that one back.
        static Diggable Mark(int cell,PrioritySetting priority){
            InterfaceTool.ActiveConfig.DigAction.Dig(cell,0);
            var go=Grid.Objects[cell,(int)ObjectLayer.DigPlacer];
            var dig=go==null?null:go.GetComponent<Diggable>();
            if(dig==null)throw new InvalidOperationException("the game gave no order for a tile that it should take");
            go.GetComponent<Prioritizable>().SetMasterPriority(priority);
            return dig;
        }
    }
}
