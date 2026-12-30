using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Marks for loose items that somebody is to bring to a storage, for the sweep of map-v1. MapReader.Look finds the items by the rules of the map, so nothing here
// tells about the fog. What is asked of an item and then done to it is adapted from Sweep in oni-ai-colony-agent (mod/Source/Api/ApiPlayTools.cs at
// 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0), Copyright (c) 2026 ONI AI Colony Agent contributors, MIT License. The full notice is in THIRD_PARTY_NOTICES.md
// beside this file. It is also what the sweep tool of the player does with every item of a pile (ClearTool.OnDragTool). Items that are marked already get the
// priority of the call too, and keep their mark. Whether there is a storage for an item makes no difference: the game shows that at the item, and waits.
//
// It takes several frames if there is a lot, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class SweepOrder {
        const double Slice=.05;                                         // seconds of work for one frame
        const string Gone="object_unavailable",Fixed="not_sweepable";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // an order may have been given
        // notReady: why the game takes no orders now, or null
        public SweepOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        // <session>|sweep_area|<world>|<left>|<bottom>|<right>|<top>|<1 to 9 or !>, both ends included. It is empty if an end is before its start.
        // <session>|sweep_ids|<key>;<key>...|<1 to 9 or !>
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            string last=q[q.Length-1];
            var priority=last=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(last));
            var refused=new List<string[]>();                           // [key, why], only for keys
            var chosen=new List<Found>();
            var faults=new List<string>();
            bool byKey=q[1]=="sweep_ids";
            if(!byKey){
                var world=worlds.Find(Int32.Parse(q[2]));
                if(!world){yield return "{}";yield break;}
                Vector2 low=world.minimumBounds,high=world.maximumBounds;
                long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
                Func<int[],bool> inside=at=>at.Any(c=>{var p=Grid.CellToXY(c);return p.x>=left && p.x<=right && p.y>=bottom && p.y<=top;});
                if(left<=right && bottom<=top){
                    chosen=Items(new[]{world},null,inside).Where(f=>inside(f.At)).ToList();
                    faults.AddRange(maps.Faults);
                }
            }else{
                var keys=q[2].Split(';').Distinct().ToArray();
                var objects=new HashSet<string>(keys);
                var there=new Dictionary<string,Found>();
                foreach(var f in Items(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null))there[f.Key]=f;
                faults.AddRange(maps.Faults);
                foreach(var key in keys){
                    Found f;
                    if(there.TryGetValue(key,out f))chosen.Add(f);else refused.Add(new[]{key,Gone});
                }
            }
            int marked=0,already=0;
            double began=now();
            foreach(var f in chosen){
                if(now()-began>Slice){yield return null;Ready();began=now();}
                var item=f.Go?f.Go.GetComponent<Pickupable>():null;
                if(!item || !Sweepable(item)){if(byKey)refused.Add(new[]{f.Key,Fixed});continue;}
                bool before=Marked(item);
                Began=true;
                if(!before)item.Clearable.MarkForClear(false,false);
                if(!Marked(item)){if(byKey)refused.Add(new[]{f.Key,Fixed});continue;}       // the game did not take it
                var rank=f.Go.GetComponent<Prioritizable>();
                if(rank)rank.SetMasterPriority(priority);
                if(before)already++;else marked++;
            }
            yield return JsonConvert.SerializeObject(new{marked,already_marked=already,refused,faults});
        }

        void Ready(){
            string why=blocked();
            if(why!=null)throw new InvalidOperationException(why);
        }
        // What the tool asks. It goes through the list of the items on a tile, in which only loose ones are. Critters, robots and duplicants are items too for the game.
        static bool Sweepable(Pickupable item){return item.objectLayerListItem!=null && !item.KPrefabID.HasTag(GameTags.BaseMinion) && item.Clearable && item.Clearable.isClearable;}
        static bool Marked(Pickupable item){return item.KPrefabID.HasTag(GameTags.Garbage);}
        // Loose items, each once. What is stored, carried or buried is not among them, because the map does not show it either.
        IEnumerable<Found> Items(IEnumerable<WorldContainer> places,Func<GameObject,bool> only,Func<int[],bool> at){
            return maps.Look(places,only,at).Where(f=>f.Kind=="debris").GroupBy(f=>f.Go).Select(g=>g.First());
        }
    }
}
