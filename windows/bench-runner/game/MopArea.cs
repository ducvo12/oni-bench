using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Mop orders on one rectangle, for the mop of map-v1. A drag of the player's mop tool asks, for each cell of its box, whether the cell is revealed, and then marks
// it if it holds liquid, no more than the game lets a duplicant mop, on a solid tile (DragTool.OnLeftClickUp, MopTool.OnDragTool). The order gets the priority of
// the drag, also one that was there already. This asks the same for the cells of the rectangle and lets the tool itself mark the ones that pass, without the mouse,
// because a real box only reaches the world that the game shows. The order of these questions and the numbers that come of them are adapted from Mop in
// oni-ai-colony-agent (mod/Source/Api/ApiPlayTools.cs at 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0), Copyright (c) 2026 ONI AI Colony Agent contributors, MIT
// License. The full notice is in THIRD_PARTY_NOTICES.md beside this file.
//
// One thing differs from the tool. It looks at the tile below the liquid even if that is not revealed, so whether it marks tells what is there. Here such a cell gets
// no order and is in no number, whatever is below. Only if it holds too much liquid it is counted for that, because the player sees the mass.
//
// It takes several frames if there is a lot, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class MopArea {
        const double Slice=.05;                                         // seconds of work for one frame
        const int Patience=30;                                          // frames for the new markers to start
        readonly Worlds worlds;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // an order may have been given
        // notReady: why the game takes no orders now, or null
        public MopArea(Worlds shared,Func<double> clock,Func<string> notReady){worlds=shared;now=clock;blocked=notReady;}

        // <session>|mop_area|<world>|<left>|<bottom>|<right>|<top>|<1 to 9 or !>, both ends included. It is empty if an end is before its start.
        public IEnumerator<string> Start(string[] q){
            Began=false;
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world){yield return "{}";yield break;}
            Vector2 low=world.minimumBounds,high=world.maximumBounds;
            long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
            var priority=q[7]=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(q[7]));
            int already=0,deep=0,loose=0;
            var placed=new List<Moppable>();
            Ready();
            double began=now();
            for(long y=top;y>=bottom;y--)for(long x=left;x<=right;x++){
                if(now()-began>Slice){yield return null;Ready();began=now();}
                if(!MapReader.Inside(world,(int)x,(int)y))continue;
                int cell=Grid.XYToCell((int)x,(int)y),below=Grid.CellBelow(cell);
                if(!Grid.IsVisible(cell) || Grid.Solid[cell] || !Grid.Element[cell].IsLiquid)continue;
                var old=Grid.Objects[cell,(int)ObjectLayer.MopPlacer];
                bool edge=!Grid.IsValidCell(below),known=edge || Grid.IsVisible(below);
                if(old!=null){Began=true;Rank(old,priority);already++;}
                else if(known && (edge || !Grid.Solid[below]))loose++;  // this first, as the tool says it
                else if(Grid.Mass[cell]>MopTool.maxMopAmt)deep++;
                else if(known){Began=true;placed.Add(Mark(cell,priority));}
            }
            for(int wait=0;wait<Patience && placed.Any(m=>m && !m.isSpawned);wait++){yield return null;Ready();}
            // A marker takes itself back if there is no liquid for it when it starts. The game is paused, so there should be.
            yield return JsonConvert.SerializeObject(new{marked=placed.Count(m=>m),already_marked=already,too_deep=deep,no_floor=loose});
        }

        void Ready(){
            string why=blocked();
            if(why==null && DebugHandler.InstantBuildMode)why="the game would mop at once";
            if(why==null && MopTool.Instance==null)why="no mop tool";
            if(why!=null)throw new InvalidOperationException(why);
        }
        static void Rank(GameObject go,PrioritySetting priority){
            var rank=go.GetComponent<Prioritizable>();
            if(rank)rank.SetMasterPriority(priority);
        }
        // What the drag does with a cell. The tool gives the priority of its menu, and then the order gets that of the call.
        static Moppable Mark(int cell,PrioritySetting priority){
            Controls.Press<MopTool>(MopTool.Instance,"OnDragTool",cell,0);
            var go=Grid.Objects[cell,(int)ObjectLayer.MopPlacer];
            var mop=go==null?null:go.GetComponent<Moppable>();
            if(mop==null)throw new InvalidOperationException("the game gave no order for liquid that it should take");
            Rank(go,priority);
            return mop;
        }
    }
}
