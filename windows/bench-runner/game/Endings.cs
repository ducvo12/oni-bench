using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

// How orders end while time runs: completed or cancelled, never just gone. Mod.cs calls these before or after the methods of the game that end an order for one certain
// reason, and contract.ps1 checks that they still do. AdvanceWatch.cs waits for these outcomes and writes them down. Nothing here changes the game.
//
// An order that goes away in another way, such as the sweep of an item that melts, has no outcome. Nobody is told that it was completed or cancelled then.
namespace BenchRun {
    internal static class Endings {
        static readonly FieldInfo dug=MapReader.Field(typeof(Diggable),"isDigComplete"),swept=MapReader.Field(typeof(Clearable),"isMarkedForClear"),
            research=MapReader.Field(typeof(Research),"activeResearch");
        static AdvanceWatch watch;                                  // of the advance that goes on, or null
        static readonly Dictionary<string,bool> outcomes=new Dictionary<string,bool>();                  // by the key of the order: was it completed? The first one counts
        static readonly Dictionary<string,List<string>> merged=new Dictionary<string,List<string>>();    // sweeps of piles that are now part of another pile
        static readonly List<Pair> asked=new List<Pair>();          // orders configure that were there before
        static readonly HashSet<GameObject> worked=new HashSet<GameObject>();       // their objects at which somebody has finished some work
        sealed class Pair {public Errand Errand;public GameObject At;public object[] Wanted;}

        public static void Begin(AdvanceWatch now,IEnumerable<Errand> errands){
            End();
            watch=now;
            foreach(var e in errands)asked.Add(new Pair{Errand=e,At=e.Settings[0].Owner,Wanted=e.Token is Chore || e.Settings[0].Name==Errand.Action?null:e.Settings.Select(s=>s.Get()).ToArray()});
        }
        public static void End(){watch=null;outcomes.Clear();merged.Clear();asked.Clear();worked.Clear();making=null;made=null;}
        // true: completed, false: cancelled, null: neither is known
        public static bool? Of(string key){bool done;return outcomes.TryGetValue(key,out done)?(bool?)done:null;}

        // Nothing may go wrong in the game because of this. A fault makes the list of events incomplete.
        static void Safe(string where,System.Action what){
            if(watch==null)return;
            try{what();}
            catch(Exception e){watch.Failed(where,e);}
        }
        static void Ended(string key,string action,GameObject at,bool completed,GameObject result=null){
            if(outcomes.ContainsKey(key))return;
            outcomes.Add(key,completed);
            watch.Ended(key,action,at,completed,result);
            List<string> parts;
            if(merged.TryGetValue(key,out parts))foreach(var part in parts)Ended(part,action,at,completed);
        }

        // ---- blueprints
        static Constructable making;
        static GameObject made;
        public static void Building(Constructable plan){making=plan;made=null;}
        public static void Made(GameObject building){if(making!=null && made==null)made=building;}      // the first one, because the game can build more on it at once
        public static void Built(Constructable plan,bool failed){
            var result=made;
            making=null;made=null;
            if(!failed && result)Safe("build",()=>Ended(MapReader.Key(plan.gameObject),"build",plan.gameObject,true,result));
        }
        // It takes the digs under it with it, whoever ordered them. The uproots end with their errands.
        public static void Unplanned(Constructable plan){
            Safe("build",()=>{
                var b=plan.GetComponent<Building>();
                foreach(int cell in MapReader.Occupied(Grid.PosToCell(plan.gameObject),b,null)){
                    var there=Grid.IsValidCell(cell)?Grid.Objects[cell,(int)ObjectLayer.DigPlacer]:null;
                    var dig=there?there.GetComponent<Diggable>():null;
                    if(dig && !(bool)dug.GetValue(dig))Ended(MapReader.Key(there),"dig",there,false);
                }
            });
        }
        // The event of the cancel tool, which the game also sends by itself
        public static void Withdrawn(Component part){
            Safe("cancel",()=>{
                var go=part.gameObject;
                if(go.GetComponent<Constructable>())Ended(MapReader.Key(go),"build",go,false);
                else if(go.GetComponent<Diggable>())Ended(MapReader.Key(go),"dig",go,false);
                else if(go.GetComponent<Moppable>())Ended(MapReader.Key(go),"mop",go,false);
            });
        }

        // ---- markers
        public static void Dug(Diggable dig){Safe("dig",()=>{if((bool)dug.GetValue(dig))Ended(MapReader.Key(dig.gameObject),"dig",dig.gameObject,true);});}
        // The marker goes when there is nothing left to mop, but also when there is too much for it.
        public static void Dried(Moppable mop){
            Safe("mop",()=>{
                if(!mop)return;
                int cell=Grid.PosToCell(mop.gameObject);
                Ended(MapReader.Key(mop.gameObject),"mop",mop.gameObject,!Grid.Element[cell].IsLiquid);
            });
        }

        // ---- errands
        static readonly Dictionary<Type,string[]> kinds=new Dictionary<Type,string[]>{{typeof(Deconstructable),new[]{"deconstruct",":d"}},{typeof(Uprootable),new[]{"uproot",":u:"}},
            {typeof(Harvestable),new[]{"harvest",":h:"}},{typeof(Capturable),new[]{"wrangle",":w"}},{typeof(Disinfectable),new[]{"disinfect",":i"}},
            {typeof(EmptyConduitWorkable),new[]{"empty_pipe",":e"}},{typeof(EmptySolidConduitWorkable),new[]{"empty_pipe",":e"}}};
        public static void Concluded(Chore chore,bool completed){
            Safe("errand",()=>{
                foreach(var p in asked)if(ReferenceEquals(p.Errand.Token,chore))Ended(p.Errand.Key,"configure",p.At,completed);
                var type=chore.GetType();
                string[] kind;
                if(!type.IsGenericType || type.GetGenericTypeDefinition()!=typeof(WorkChore<>) || !kinds.TryGetValue(type.GetGenericArguments()[0],out kind))return;
                var go=chore.gameObject;
                if(!go || kind[0]=="harvest" && Identity.Automatic(go.GetComponent<HarvestDesignatable>(),chore))return;
                Ended(MapReader.Key(go)+kind[1]+chore.id,kind[0],go,completed);
            });
        }

        // ---- loose items
        static string Sweep(Clearable item){return MapReader.Key(item.gameObject)+":s"+Identity.Of(item);}
        // Has somebody picked it up, or is it in a storage? The game gives it the new parent before it tells anybody, and the storage a moment later.
        static bool Held(Clearable item){
            var p=item.GetComponent<Pickupable>();
            var parent=item.transform.parent;
            return p && p.storage || parent && parent.GetComponent<Storage>();
        }
        // It loses its mark because it was picked up, or the mark was taken away.
        public static void Swept(Clearable item){Safe("sweep",()=>{if((bool)swept.GetValue(item))Ended(Sweep(item),"sweep",item.gameObject,Held(item));});}
        // A pile that another one takes in passes its mark on, or is carried away together with it.
        public static void Merged(Clearable item,object other){
            Safe("sweep",()=>{
                var part=other as Component;
                var lost=part?part.GetComponent<Clearable>():null;
                if(!lost || !(bool)swept.GetValue(lost))return;
                if(!(bool)swept.GetValue(item)){
                    if(Held(item))Ended(Sweep(lost),"sweep",lost.gameObject,true);
                    return;
                }
                List<string> parts;
                string key=Sweep(item);
                if(!merged.TryGetValue(key,out parts))merged.Add(key,parts=new List<string>());
                parts.Add(Sweep(lost));
            });
        }
        // An item without its mark is at its destination, or it does not go there any more.
        public static void Moved(Movable item){
            Safe("move_to",()=>{
                var marker=item.IsMarkedForMove?item.StorageProxy:null;
                if(marker)Ended(MapReader.Key(marker.gameObject)+":v"+Identity.Of(item),"move_to",marker.gameObject,Grid.PosToCell(item.gameObject)==Grid.PosToCell(marker.gameObject));
            });
        }

        // ---- attacks
        public static void Spared(FactionAlignment target,bool before){
            Safe("attack",()=>{
                if(!before || target.IsPlayerTargeted())return;
                var k=target.GetComponent<KPrefabID>();
                Ended(MapReader.Key(target.gameObject)+":a"+Identity.Of((Component)target),"attack",target.gameObject,k && k.HasTag(GameTags.Dead));
            });
        }

        // ---- requests of configure without an errand of their own
        public static void Worked(Workable place){Safe("configure",()=>{if(asked.Count>0)worked.Add(place.gameObject);});}
        public static void Poll(){
            for(int i=asked.Count-1;i>=0;i--){
                var p=asked[i];
                try{
                    if(!p.At){asked.RemoveAt(i);continue;}
                    if(p.Errand.Token is Chore)continue;            // see Concluded
                    object now=p.Errand.Now();
                    if(now!=null && now.Equals(p.Errand.Token))continue;
                    asked.RemoveAt(i);
                    // What was asked for holds now, or somebody has done it. Everything else says nothing about the reason.
                    if(p.Wanted!=null?p.Errand.Settings.Select((s,n)=>Same(s.Get(),p.Wanted[n])).All(same=>same):worked.Contains(p.At))Ended(p.Errand.Key,"configure",p.At,true);
                }catch(Exception e){asked.Remove(p);watch.Failed("configure",e);}
            }
        }
        static bool Same(object a,object b){return a==null?b==null:a.Equals(b);}

        // ---- research and deaths
        public static TechInstance Studied(Research all){
            var now=watch==null?null:(TechInstance)research.GetValue(all);
            return now==null || now.IsComplete()?null:now;
        }
        public static void Studied(TechInstance before){Safe("research",()=>{if(before!=null && before.IsComplete())watch.Learned(MapReader.Clean(before.tech.Name));});}
        public static void Died(MinionIdentity who){
            Safe("death",()=>{
                var state=who.gameObject.GetSMI<DeathMonitor.Instance>();
                var death=state==null?null:state.sm.death.Get(state);
                watch.Died(who.gameObject,death==null?null:MapReader.Clean(death.Name));
            });
        }
    }
}
