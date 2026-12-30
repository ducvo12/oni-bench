using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Whether plants are harvested when they are ripe, for the harvest of map-v1. MapReader.Look finds the plants by the rules of the map, so nothing here tells about the fog.
// The harvest tool of the player and the button of a plant switch this setting (HarvestDesignatable). Switching it on orders the harvest of a ripe plant at once, and
// switching it off takes a waiting harvest back. Two things are left out here on purpose: the tool of the game also gives every plant the priority that was chosen last,
// and both send a plant the event that cancels everything, so they would take back that it is to be uprooted.
//
// It takes several frames if there is a lot, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class HarvestOrder {
        const double Slice=.05;                                         // seconds of work for one frame
        const string Gone="object_unavailable",Fixed="not_harvestable";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // something may have been changed
        // notReady: why the game takes no orders now, or null
        public HarvestOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        sealed class Plant {
            public HarvestDesignatable Setting;
            public Harvestable Fruit;                                   // null for a plant that only passes its setting on, such as the trunk of a tree
            public Prioritizable Rank;
            public bool Ripe,Switch,Raise;
        }

        // <session>|harvest_area|<world>|<left>|<bottom>|<right>|<top>|<1 for on, 0 for off>|<1 to 9, ! or ->, both ends included. It is empty if an end is before its start.
        // <session>|harvest_ids|<key>;<key>...|<1 or 0>|<1 to 9, ! or ->
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            string last=q[q.Length-1];
            bool on=q[q.Length-2]=="1",ranked=last!="-";
            var priority=last=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,ranked?Int32.Parse(last):5);
            var refused=new List<string[]>();                           // [key, why]
            var chosen=new List<GameObject>();
            var faults=new List<string>();
            if(q[1]=="harvest_area"){
                var world=worlds.Find(Int32.Parse(q[2]));
                if(!world){yield return "{}";yield break;}
                Vector2 low=world.minimumBounds,high=world.maximumBounds;
                long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
                Func<int[],bool> inside=at=>at.Any(c=>{var p=Grid.CellToXY(c);return p.x>=left && p.x<=right && p.y>=bottom && p.y<=top;});
                if(left<=right && bottom<=top){
                    // A plant is taken as a whole if any revealed tile of it is inside.
                    chosen=maps.Look(new[]{world},null,inside).Where(f=>f.Kind=="plant" && inside(f.At) && f.Go.GetComponent<HarvestDesignatable>()).Select(f=>f.Go).Distinct().ToList();
                    faults.AddRange(maps.Faults);
                }
            }else{
                var keys=q[2].Split(';').Distinct().ToArray();
                var objects=new HashSet<string>(keys.Select(k=>k.Split(':')[0]));
                var there=new Dictionary<string,Found>();
                foreach(var f in maps.Look(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null))there[f.Key]=f;
                faults.AddRange(maps.Faults);
                foreach(var key in keys){
                    Found f;
                    if(!there.TryGetValue(key,out f))refused.Add(new[]{key,Gone});
                    else if(f.Kind!="plant" || !f.Go.GetComponent<HarvestDesignatable>())refused.Add(new[]{key,Fixed});
                    else chosen.Add(f.Go);
                }
            }
            // All of them are compared before the first change, because a trunk passes its setting on to its branches.
            var plants=chosen.Select(go=>{
                var p=new Plant{Setting=go.GetComponent<HarvestDesignatable>(),Fruit=go.GetComponent<Harvestable>(),Rank=go.GetComponent<Prioritizable>()};
                if(ranked && !p.Rank)throw new InvalidOperationException("a plant without a priority");
                p.Ripe=p.Fruit && p.Fruit.CanBeHarvested;
                p.Switch=p.Setting.HarvestWhenReady!=on || !on && Waits(p);
                p.Raise=ranked && !Has(p.Rank,priority);
                return p;
            }).ToList();
            int changed=0;
            double began=now();
            foreach(var p in plants){
                if(p.Switch || p.Raise)changed++;
                if(!p.Switch && !p.Raise && !(on && p.Ripe))continue;
                if(now()-began>Slice){yield return null;Ready();began=now();}
                Began=true;
                // Also for a ripe plant that has the setting: its harvest then is one that somebody ordered. See Identity.Harvested.
                if(on && (p.Switch || p.Ripe))Controls.Press<HarvestDesignatable>(p.Setting,"OnClickHarvestWhenReady");
                if(!on && p.Switch){
                    if(p.Fruit)p.Fruit.ForceCancelHarvest(null);
                    p.Setting.SetHarvestWhenReady(false);
                }
                if(p.Raise)p.Rank.SetMasterPriority(priority);
                if(p.Setting.HarvestWhenReady!=on || !on && Waits(p) || ranked && !Has(p.Rank,priority))throw new InvalidOperationException("the game kept a setting");
            }
            yield return JsonConvert.SerializeObject(new{changed,unchanged=plants.Count-changed,ready_now=plants.Count(p=>p.Ripe),refused,faults});
        }

        void Ready(){
            string why=blocked();
            if(why!=null)throw new InvalidOperationException(why);
        }
        static bool Waits(Plant p){return p.Fruit && p.Fruit.HasChore();}
        static bool Has(Prioritizable part,PrioritySetting wanted){
            var p=part.GetMasterPriority();
            return p.priority_class==wanted.priority_class && p.priority_value==wanted.priority_value;
        }
    }
}
