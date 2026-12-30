using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Takes back orders of the player, for the cancel of map-v1. MapReader.Look finds them by the rules of the map, so nothing here tells about the fog, and with the
// keys that every tool uses. The cancel tool of the player sends one event to everything on a tile, and every order of an object listens to it (CancelTool.OnDragTool).
// That would also take back orders that were not chosen, so each order gets what the game itself does for it on that event: the same method, or the event where
// nothing else can listen. What waits in a setting or behind a button is taken back with the control that the player has for that, see Errands.cs.
//
// It takes several frames, and Host.cs asks for the next step in each of them. A step gives null while the call goes on, and then the answer. A cancelled blueprint
// takes every dig and uproot under it with it, also those that were ordered before it, and is gone in the next frame. So blueprints come first. In the end everything is looked at again: only
// an order that is really gone counts.
namespace BenchRun {
    internal sealed class CancelOrders {
        const double Slice=.05;                                         // seconds of work for one frame
        const int Patience=30;                                          // frames for a cancelled marker or blueprint to go away
        const int Cancel=2127324410;                                    // the event of the cancel tool
        const string Gone="object_unavailable",Fixed="not_cancellable",Needed="needed_for_build";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // something may have been cancelled
        // notReady: why the game takes no orders now, or null
        public CancelOrders(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        // <session>|cancel_area|<world>|<left>|<bottom>|<right>|<top>|<actions or ->, both ends included. It is empty if an end is before its start.
        // <session>|cancel_ids|<key>;<key>...
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            var refused=new List<string[]>();                           // [key, why]
            var chosen=new List<Found>();
            var faults=new List<string>();
            if(q[1]=="cancel_area"){
                var world=worlds.Find(Int32.Parse(q[2]));
                if(!world){yield return "{}";yield break;}
                Vector2 low=world.minimumBounds,high=world.maximumBounds;
                long left=Math.Max(Int64.Parse(q[3]),(long)low.x),bottom=Math.Max(Int64.Parse(q[4]),(long)low.y),right=Math.Min(Int64.Parse(q[5]),(long)high.x),top=Math.Min(Int64.Parse(q[6]),(long)high.y);
                var actions=q[7]=="-"?null:new HashSet<string>(q[7].Split(','));
                Func<int[],bool> inside=at=>at.Any(c=>{var p=Grid.CellToXY(c);return p.x>=left && p.x<=right && p.y>=bottom && p.y<=top;});
                if(left<=right && bottom<=top){
                    // An order is cancelled as a whole if any revealed tile of it is inside.
                    chosen=Orders(new[]{world},null,inside).Where(f=>!f.Automatic && inside(f.At) && (actions==null || actions.Contains(f.Action))).ToList();
                    faults.AddRange(maps.Faults);
                }
            }else{
                var keys=q[2].Split(';').Distinct().ToArray();
                var objects=new HashSet<string>(keys.Select(k=>k.Split(':')[0]));
                var there=new Dictionary<string,Found>();
                foreach(var f in Orders(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null))there[f.Key]=f;
                faults.AddRange(maps.Faults);
                foreach(var key in keys){
                    Found f;
                    if(!there.TryGetValue(key,out f))refused.Add(new[]{key,Gone});
                    else if(f.Automatic)refused.Add(new[]{key,Fixed});  // a setting of the plant gives it, not an order
                    else chosen.Add(f);
                }
            }
            var blueprints=new HashSet<GameObject>(chosen.Where(f=>f.Action=="build").Select(f=>f.Go));
            var picked=new List<Found>();
            foreach(var f in chosen){
                string no=f.Errand!=null && !f.Errand.Undoable?Fixed:Ordered(f,blueprints)?Needed:null;
                if(no==null)picked.Add(f);else refused.Add(new[]{f.Key,no});
            }
            double began=now();
            foreach(bool planned in new[]{true,false}){
                var turn=picked.Where(f=>(f.Action=="build")==planned).ToList();
                if(!planned && blueprints.Count>0){                     // some may have gone with their blueprint
                    var left=Left(turn);
                    turn=turn.Where(f=>left.Contains(f.Key)).ToList();
                }
                foreach(var f in turn){
                    if(now()-began>Slice){yield return null;Ready();began=now();}
                    if(!f.Go)continue;
                    Began=true;
                    Take(f);
                }
                for(int wait=0;wait<Patience && turn.Any(f=>f.Go && (f.Action=="build" || f.Action=="dig" || f.Action=="mop"));wait++){yield return null;Ready();}
            }
            var stay=Left(picked);
            refused.AddRange(picked.Where(f=>stay.Contains(f.Key)).Select(f=>new[]{f.Key,Fixed}));
            var cancelled=picked.Where(f=>!stay.Contains(f.Key)).GroupBy(f=>f.Action).ToDictionary(g=>g.Key,g=>g.Count());
            yield return JsonConvert.SerializeObject(new{cancelled,refused,faults});
        }

        void Ready(){
            string why=blocked();
            if(why!=null)throw new InvalidOperationException(why);
        }
        IEnumerable<Found> Orders(IEnumerable<WorldContainer> places,Func<GameObject,bool> only,Func<int[],bool> at){return maps.Look(places,only,at).Where(f=>f.Kind=="order");}
        // The keys of those that are still ordered.
        HashSet<string> Left(List<Found> of){
            var alive=of.Where(f=>f.Go).ToList();
            var all=new HashSet<GameObject>(alive.Select(f=>f.Go));
            return new HashSet<string>(alive.Count==0?new string[0]:Orders(alive.Select(f=>f.World).Distinct().ToArray(),all.Contains,null).Select(f=>f.Key));
        }

        // Does a blueprint need this dig or uproot? The blueprint would order it again at once (Constructable.PlaceDiggables), so it can only be cancelled together with it.
        internal static bool Ordered(Found f,HashSet<GameObject> cancelled){
            if(f.Action!="dig" && f.Action!="uproot")return false;
            var plant=f.Action=="uproot"?f.Go.GetComponent<Uprootable>():null;
            foreach(int cell in f.At)for(int layer=0;layer<(int)ObjectLayer.NumLayers;layer++){
                var go=Grid.Objects[cell,layer];
                var plan=go==null?null:go.GetComponent<Constructable>();
                if(plan==null || cancelled.Contains(go))continue;
                if(plant!=null?((HashSet<Uprootable>)Controls.Peek<Constructable>(plan,"pendingUproots")).Contains(plant):!plan.IsReplacementTile && (bool)Controls.Press<Constructable>(plan,"IsCellDigRequired",cell))return true;
            }
            return false;
        }

        static void Take(Found f){
            var go=f.Go;
            switch(f.Action){
                case "build":case "mop":go.Trigger(Cancel,null);break;
                case "dig":go.Trigger(Cancel,(object)BoxedBools.True);break;    // at once, without the animation, as when a world is taken away
                case "deconstruct":go.GetComponent<Deconstructable>().CancelDeconstruction();break;
                case "sweep":go.GetComponent<Clearable>().CancelClearing();break;
                case "move_to":if(f.Item)go.GetComponent<CancellableMove>().OnCancel(f.Item);break;               // only this item. Others for the same tile stay
                case "harvest":go.GetComponent<Harvestable>().ForceCancelHarvest(null);break;        // the order is the setting of the plant, so this turns it off, as in the game
                case "uproot":go.GetComponent<Uprootable>().ForceCancelUproot(null);break;
                case "wrangle":go.GetComponent<Capturable>().MarkForCapture(false);break;
                case "attack":go.GetComponent<FactionAlignment>().SetPlayerTargeted(false);break;
                case "disinfect":
                    var dirty=go.GetComponent<Disinfectable>();
                    Controls.Press<Disinfectable>(dirty,"CancelDisinfection");
                    break;
                case "empty_pipe":
                    var pipe=go.GetComponent<EmptyConduitWorkable>();
                    var rail=go.GetComponent<EmptySolidConduitWorkable>();
                    if(pipe)Controls.Press<EmptyConduitWorkable>(pipe,"CancelEmptying");
                    if(rail)Controls.Press<EmptySolidConduitWorkable>(rail,"CancelEmptying");
                    break;
                case "configure":f.Errand.Undo();break;
                default:throw new InvalidOperationException("an unknown order "+f.Action);
            }
        }
    }
}
