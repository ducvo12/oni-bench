using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Sends duplicants to a tile, or has loose items brought there, for the move_to of map-v1. MapReader.Look finds both by the rules of the map, so nothing here tells
// about the fog, and a tile that is not revealed is refused before anything is looked at. The player has one tool for both (MoveToLocationTool). It asks the target
// whether it can go to the tile, says "Unreachable" if not, and then tells it to. This asks and tells the same, and nothing else moves anybody.
//
// A duplicant gets an errand of its own at once, in place of an earlier one of this kind. The game shows no order for it. An item gets a mark, and the tile a marker,
// which all items for that tile share. The marker has the priority, and it is only there for the next item after it has been spawned, so items take some frames.
// An item that is marked already has a button to cancel instead of the one to move, so for another tile that is pressed first.
//
// Host.cs asks for the next step in each frame. A step gives null while the call goes on, and then the answer.
namespace BenchRun {
    internal sealed class MoveOrder {
        const double Slice=.05;                                         // seconds of work for one frame
        const int Patience=30;                                          // frames for a new marker to appear
        const string Gone="object_unavailable",Fixed="not_movable",Away="unreachable";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly Func<double> now;
        readonly Func<string> blocked;
        public bool Began {get;private set;}                            // something may have been ordered
        // notReady: why the game takes no orders now, or null
        public MoveOrder(Worlds shared,MapReader reader,Func<double> clock,Func<string> notReady){worlds=shared;maps=reader;now=clock;blocked=notReady;}

        // <session>|move_dupes|<world>|<x>|<y>|<none or key;key...>
        // <session>|move_debris|<world>|<x>|<y>|<none or key;key...>|<1 to 9 or !>
        public IEnumerator<string> Start(string[] q){
            Began=false;
            Ready();
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world){yield return "{}";yield break;}
            int x=Int32.Parse(q[3]),y=Int32.Parse(q[4]);
            if(!MapReader.Inside(world,x,y)){yield return No("out_of_bounds");yield break;}
            int cell=Grid.XYToCell(x,y);
            if(Grid.Visible[cell]==0){yield return No("unrevealed");yield break;}
            var refused=new List<string[]>();                           // [key, why]
            var keys=q[5]=="none"?new string[0]:q[5].Split(';').Distinct().ToArray();
            var objects=new HashSet<string>(keys.Select(k=>k.Split(':')[0]));
            var there=new Dictionary<string,Found>();
            if(keys.Length>0)foreach(var f in maps.Look(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null))there[f.Key]=f;
            var faults=keys.Length>0?maps.Faults.ToArray():new string[0];
            int accepted=0;
            GameObject marker=null;
            double began=now();
            foreach(string key in keys){
                if(now()-began>Slice){yield return null;Ready();began=now();}
                Found f;
                there.TryGetValue(key,out f);
                string no;
                if(q[1]=="move_dupes")no=Send(f,cell);
                else{
                    no=Haul(f,cell);
                    if(no==null){
                        marker=f.Go.GetComponent<Movable>().StorageProxy.gameObject;
                        // Two markers on one tile would be two orders for the game, so the next item waits for this one.
                        for(int wait=0;Grid.Objects[cell,(int)ObjectLayer.MovePlacer]!=marker;wait++){
                            if(wait==Patience)throw new InvalidOperationException("the marker did not appear");
                            yield return null;Ready();began=now();
                        }
                    }
                }
                if(no==null)accepted++;else refused.Add(new[]{key,no});
            }
            if(marker!=null)marker.GetComponent<Prioritizable>().SetMasterPriority(q[6]=="!"?new PrioritySetting(PriorityScreen.PriorityClass.topPriority,1):new PrioritySetting(PriorityScreen.PriorityClass.basic,Int32.Parse(q[6])));
            yield return JsonConvert.SerializeObject(new{accepted,refused,faults});
        }
        static string No(string problem){return JsonConvert.SerializeObject(new{problem});}
        void Ready(){
            string why=blocked();
            if(why!=null)throw new InvalidOperationException(why);
        }

        // Why this duplicant was not sent, or null. The way there is the one that the game knows now, as for the player.
        string Send(Found f,int cell){
            if(f==null)return Gone;
            var who=f.Kind=="entity"?f.Go.GetComponent<MinionIdentity>():null;
            if(!who)return "not_duplicant";
            if(!Components.LiveMinionIdentities.Items.Contains(who))return Gone;
            var legs=f.Go.GetComponent<Navigator>();
            var control=f.Go.GetSMI<MoveToLocationMonitor.Instance>();
            if(!legs || control==null || control.HasInvalidTagsToMove())return Fixed;               // there is no button
            if(f.Go.GetComponent<KPrefabID>().HasTag(GameTags.Incapacitated))return "incapacitated";
            if(!legs.CanReach(cell))return Away;
            Began=true;
            control.MoveToLocation(cell);
            if(control.targetCell!=cell || !control.IsInsideState(control.sm.moving))throw new InvalidOperationException("the game did not take the target");
            return null;
        }
        // Why nobody is to bring this item, or null
        string Haul(Found f,int cell){
            if(f==null || f.Kind!="debris")return Gone;
            var item=f.Go.GetComponent<Movable>();
            if(!item || !item.HasTagRequiredToMove())return Fixed;                                  // there is no button
            if(!item.CanMoveTo(cell))return Away;
            Began=true;
            if(item.IsMarkedForMove){
                if(item.StorageProxy && Grid.PosToCell(item.StorageProxy.gameObject)==cell)return null;
                item.OnClickCancel();
                if(item.IsMarkedForMove)throw new InvalidOperationException("the game kept the earlier target");
            }
            item.MoveToLocation(cell);
            if(!item.IsMarkedForMove || !item.StorageProxy || Grid.PosToCell(item.StorageProxy.gameObject)!=cell)throw new InvalidOperationException("the game did not take the target");
            return null;
        }
    }
}
