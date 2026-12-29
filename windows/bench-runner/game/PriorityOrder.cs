using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// The priorities of errands, for the set_priority of map-v1. MapReader.Look finds the objects by the rules of the map, so nothing here tells about the fog.
// The game keeps one priority for an object, in its part Prioritizable, and all errands there share it: a building's own, its deconstruction, its repair. The priority tool
// of the player and the panel of a selected object both set that one (PrioritizeTool.TryPrioritizeGameObject, UserMenuScreen.OnPriorityClicked). This does it once for
// each. The priorities that a duplicant has for kinds of errands are something else and stay.
//
// It takes several frames if there is a lot, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class PriorityOrder {
        const double Slice=.05;                                         // seconds of work for one frame
        const string Gone="object_unavailable",Fixed="not_prioritizable";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // a priority may have been changed
        // notReady: why the game takes no orders now, or null
        public PriorityOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        // The filters of the tool, by the words of its menu. "All" there is the same as all of them.
        static readonly Dictionary<string,string> filters=new Dictionary<string,string>{
            {"construction",ToolParameterMenu.FILTERLAYERS.CONSTRUCTION},{"digging",ToolParameterMenu.FILTERLAYERS.DIG},{"cleaning",ToolParameterMenu.FILTERLAYERS.CLEAN},{"duties",ToolParameterMenu.FILTERLAYERS.OPERATE}};

        // What one priority of the player is made of: the part of an object, or those of a farm plot and of its plant, which the game keeps equal.
        sealed class Setting {
            public readonly List<Prioritizable> Parts=new List<Prioritizable>();
            public bool Differs;
        }

        // <session>|prioritize_area|<world>|<left>|<bottom>|<right>|<top>|<filters or ->|<1 to 9 or !>, both ends included. It is empty if an end is before its start.
        // <session>|prioritize_ids|<key>;<key>...|<1 to 9 or !>
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            string last=q[q.Length-1];
            var priority=last=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(last));
            var refused=new List<string[]>();                           // [key, why]
            var parts=new List<Prioritizable>();
            var faults=new List<string>();
            if(q[1]=="prioritize_area"){
                var world=worlds.Find(Int32.Parse(q[2]));
                if(!world){yield return "{}";yield break;}
                Vector2 low=world.minimumBounds,high=world.maximumBounds;
                long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
                var layers=q[7]=="-"?null:new HashSet<string>(q[7].Split(',').Select(f=>filters[f]));
                Func<int[],bool> inside=at=>at.Any(c=>{var p=Grid.CellToXY(c);return p.x>=left && p.x<=right && p.y>=bottom && p.y<=top;});
                if(left<=right && bottom<=top){
                    // An object is taken as a whole if any revealed tile of it is inside. The tool leaves out what shows no priority of its own, such as the plant in a farm plot.
                    foreach(var go in maps.Look(new[]{world},null,inside).Where(f=>inside(f.At)).Select(f=>f.Go).Distinct()){
                        var part=Part(go);
                        if(part && part.showIcon && (layers==null || layers.Contains(PrioritizeTool.Instance.GetFilterLayerFromGameObject(go))))parts.Add(part);
                    }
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
                    if(!there.TryGetValue(key,out f)){refused.Add(new[]{key,Gone});continue;}
                    // An order that nobody has to carry out has no priority, even if its object has one.
                    var part=f.Errand!=null && f.Errand.Unaided?null:Part(f.Go);
                    if(part)parts.Add(part);else refused.Add(new[]{key,Fixed});
                }
            }
            // All of them are compared before the first change, because the game passes some priorities on: a blueprint gives its own to the digs it needs.
            var settings=new Dictionary<Prioritizable,Setting>();
            foreach(var part in parts.Distinct()){
                Setting s;
                var main=Shared(part);
                if(!settings.TryGetValue(main,out s))settings[main]=s=new Setting();
                s.Parts.Add(part);
                s.Differs|=!Has(part,priority);
            }
            int changed=0,unchanged=0;
            double began=now();
            foreach(var s in settings.Values){
                if(!s.Differs){unchanged++;continue;}
                if(now()-began>Slice){yield return null;Ready();began=now();}
                foreach(var part in s.Parts.Where(p=>!Has(p,priority))){
                    Began=true;
                    part.SetMasterPriority(priority);
                }
                if(!s.Parts.All(p=>Has(p,priority)))throw new InvalidOperationException("the game kept a priority");
                changed++;
            }
            yield return JsonConvert.SerializeObject(new{changed,unchanged,refused,faults});
        }

        void Ready(){
            string why=blocked();
            if(why!=null)throw new InvalidOperationException(why);
        }
        static bool Has(Prioritizable part,PrioritySetting wanted){
            var p=part.GetMasterPriority();
            return p.priority_class==wanted.priority_class && p.priority_value==wanted.priority_value;
        }
        // The priority that the player can set there, or null. A duplicant is never meant.
        static Prioritizable Part(GameObject go){
            var part=go && !go.GetComponent<MinionIdentity>()?go.GetComponent<Prioritizable>():null;
            return part && part.IsPrioritizable()?part:null;
        }
        // A plant in a farm plot and the plot have one priority (PlantablePlot.SyncPriority).
        static Prioritizable Shared(Prioritizable part){
            var pot=part.GetComponent<ReceptacleMonitor>();
            var plot=pot && pot.Replanted?pot.GetReceptacle():null;
            var main=plot?plot.GetComponent<Prioritizable>():null;
            return main?main:part;
        }
    }
}
