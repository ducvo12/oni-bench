using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Deconstruction orders for finished buildings, for the deconstruct of map-v1. MapReader.Look finds the buildings by the rules of the map, so nothing here tells
// about the fog. The deconstruct tool of the player sends one event to everything on a tile that its filter lets through, and a finished building that may be taken
// down queues its deconstruction then (DeconstructTool.DeconstructCell, Deconstructable.OnDeconstruct). This does that for each building once. It leaves out
// what else the tool does there: it gives the new priority to blueprints and to buildings that were marked before, and orders the demolition of ruins.
//
// It takes several frames if there is a lot, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class DeconstructOrder {
        const double Slice=.05;                                         // seconds of work for one frame
        const string Gone="object_unavailable",Fixed="not_deconstructable";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // an order may have been given
        // notReady: why the game takes no orders now, or null
        public DeconstructOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        // The filters of the tool, by our names. Its menu has these and "All", which also takes the few buildings that no other filter has.
        static readonly Dictionary<string,string> filters=new Dictionary<string,string>{
            {"buildings",ToolParameterMenu.FILTERLAYERS.BUILDINGS},{"power_wires",ToolParameterMenu.FILTERLAYERS.WIRES},{"liquid_pipes",ToolParameterMenu.FILTERLAYERS.LIQUIDCONDUIT},
            {"gas_pipes",ToolParameterMenu.FILTERLAYERS.GASCONDUIT},{"conveyors",ToolParameterMenu.FILTERLAYERS.SOLIDCONDUIT},{"automation",ToolParameterMenu.FILTERLAYERS.LOGIC},
            {"background",ToolParameterMenu.FILTERLAYERS.BACKWALL}};

        // <session>|deconstruct_area|<world>|<left>|<bottom>|<right>|<top>|<filters or ->|<1 to 9 or !>, both ends included. It is empty if an end is before its start.
        // <session>|deconstruct_ids|<key>;<key>...|<1 to 9 or !>
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            string last=q[q.Length-1];
            var priority=last=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(last));
            var refused=new List<string[]>();                           // [key, why]
            var chosen=new List<Found>();
            var faults=new List<string>();
            if(q[1]=="deconstruct_area"){
                var world=worlds.Find(Int32.Parse(q[2]));
                if(!world){yield return "{}";yield break;}
                Vector2 low=world.minimumBounds,high=world.maximumBounds;
                long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
                var layers=q[7]=="-"?null:new HashSet<string>(q[7].Split(',').Select(f=>filters[f]));
                Func<int[],bool> inside=at=>at.Any(c=>{var p=Grid.CellToXY(c);return p.x>=left && p.x<=right && p.y>=bottom && p.y<=top;});
                if(left<=right && bottom<=top){
                    // A building is taken as a whole if any revealed tile of it is inside.
                    chosen=Buildings(new[]{world},null,inside).Where(f=>inside(f.At) && (layers==null || layers.Contains(DeconstructTool.Instance.GetFilterLayerFromGameObject(f.Go).ToUpper()))).ToList();
                    faults.AddRange(maps.Faults);
                }
            }else{
                var keys=q[2].Split(';').Distinct().ToArray();
                var objects=new HashSet<string>(keys);
                var there=new Dictionary<string,Found>();
                foreach(var f in Buildings(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null))there[f.Key]=f;
                faults.AddRange(maps.Faults);
                foreach(var key in keys){
                    Found f;
                    if(there.TryGetValue(key,out f))chosen.Add(f);else refused.Add(new[]{key,Gone});
                }
            }
            int marked=0,already=0,never=0;
            double began=now();
            foreach(var f in chosen){
                if(now()-began>Slice){yield return null;Ready();began=now();}
                var part=f.Go?f.Go.GetComponent<Deconstructable>():null;
                if(part && part.IsMarkedForDeconstruction()){already++;continue;}
                if(part && part.allowDeconstruction){
                    Began=true;
                    part.QueueDeconstruction(true);
                }
                // The game gives no order while a blueprint is to replace the building.
                if(!part || !part.IsMarkedForDeconstruction()){never++;refused.Add(new[]{f.Key,Fixed});continue;}
                f.Go.GetComponent<Prioritizable>().SetMasterPriority(priority);
                marked++;
            }
            yield return JsonConvert.SerializeObject(new{marked,already_marked=already,not_deconstructable=never,refused,faults});
        }

        void Ready(){
            string why=blocked();
            if(why==null && DebugHandler.InstantBuildMode)why="the game would take buildings down at once";
            if(why!=null)throw new InvalidOperationException(why);
        }
        // Only finished ones, each once. A ruin that is not a building has no order in get_orders, and a blueprint is an order itself.
        IEnumerable<Found> Buildings(IEnumerable<WorldContainer> places,Func<GameObject,bool> only,Func<int[],bool> at){
            return maps.Look(places,only,at).Where(f=>f.Kind=="building" && f.Go.GetComponent<BuildingComplete>()).GroupBy(f=>f.Go).Select(g=>g.First());
        }
    }
}
