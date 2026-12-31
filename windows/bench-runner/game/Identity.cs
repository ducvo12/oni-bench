using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using UnityEngine;

// Tells apart everything that can get an ID, for all tools. The game's own numbers are not enough: Unity may give the number of a destroyed object to a
// new one, the handle of a sweep comes back after a while, and an attack has nothing at all. The agent side turns a key into a short ID and keeps that for
// the run, so a key must never come back for something else.
//
//   o123           an object by its Unity instance ID. o123g2 is the second object that has had that number, and so on
//   o123:s7        an order on it. The letter is the kind. The number is that of the game's errand, which is unique, or one from here
//   o0:schedule:7  a schedule, with a number from here. No object has the number 0
//
// The numbers from here are one sequence, so an order never gets one that was used before. Everything is of one game process, like the run. Mod.cs calls
// Swept, Relocated, Targeted, Awaited, Harvested and Grew from the only methods of the game that do these things, also between two readings. contract.ps1 checks that
// they are.
namespace BenchRun {
    internal static class Identity {
        sealed class Holder {public GameObject Go;public int Turn=1;public string Was;}         // Was: the key that it has from before it grew up
        static readonly Dictionary<int,Holder> holders=new Dictionary<int,Holder>();
        // While the operator's snapshot is taken: everything gets the key that a tool would give it now, but nothing is remembered. So no later answer is another one.
        public static bool Silent {set{silent=value;ahead=0;}}
        static bool silent;
        static int ahead;
        // The reference stays after the object is destroyed, so a second one with the same number is noticed.
        public static string Of(GameObject go){
            int id=go.GetInstanceID();
            Holder h;
            if(silent){
                if(!holders.TryGetValue(id,out h))return "o"+id;
                return System.Object.ReferenceEquals(h.Go,go) || h.Go?h.Was??"o"+id+(h.Turn==1?"":"g"+h.Turn):"o"+id+"g"+(h.Turn+1);
            }
            if(!holders.TryGetValue(id,out h))holders.Add(id,h=new Holder{Go=go});
            else if(!System.Object.ReferenceEquals(h.Go,go) && !h.Go){h.Go=go;h.Turn++;h.Was=null;}
            return h.Was??"o"+id+(h.Turn==1?"":"g"+h.Turn);
        }
        // A baby critter that grows up is replaced by another object, and the game hands that one over itself. So the adult is known for certain and keeps
        // the baby's key. What is left of the baby until the frame ends gets another one.
        public static void Grew(GameObject baby,GameObject adult){
            if(!baby || !adult || baby==adult)return;
            string key=Of(baby);
            Of(adult);
            holders[adult.GetInstanceID()].Was=key;
            var left=holders[baby.GetInstanceID()];
            left.Turn++;left.Was=null;
        }

        // ---- marks that the game keeps only as a flag
        static int numbers;
        sealed class Mark {public int Number;}
        static readonly ConditionalWeakTable<Component,Mark> marks=new ConditionalWeakTable<Component,Mark>();
        static void Renew(Component c){marks.GetValue(c,k=>new Mark()).Number=++numbers;}
        // The number of the present mark. 0 for one from before the run, and no later one gets that.
        public static int Of(Component c){
            Mark m;
            return marks.TryGetValue(c,out m)?m.Number:0;
        }
        public static void Swept(Clearable item){if(item)Renew(item);}                              // it is called only for a new mark
        public static void Relocated(Movable item){if(item)Renew(item);}                            // also for a piece that is taken from a marked stack
        public static int Of(Movable item){Mark m;return silent && !marks.TryGetValue(item,out m)?numbers+ ++ahead:Marked(item);}
        static int Marked(Movable item){return marks.GetValue(item,k=>new Mark{Number=++numbers}).Number;}  // never 0, because a marker can have several from before the run
        public static void Targeted(FactionAlignment target,bool before){if(!before && target.IsPlayerTargeted())Renew(target);}
        public static bool Awaits(SuitLocker dock){return dock.smi!=null && dock.smi.sm.isWaitingForSuit.Get(dock.smi);}
        public static void Awaited(SuitLocker dock,bool before){if(!before)Renew(dock);}

        // ---- harvests
        // The game gives a ripe plant an errand by itself, and the same one if the player asks. Only the player's own calls set Harvesting while they run.
        public static bool Harvesting;
        static readonly ConditionalWeakTable<Chore,object> asked=new ConditionalWeakTable<Chore,object>();
        public static void Harvested(HarvestDesignatable plant,bool on){
            var ripe=Harvesting && on && plant?plant.GetComponent<Harvestable>():null;
            var chore=ripe?(Chore)MapReader.harvestChore.GetValue(ripe):null;
            if(chore!=null)asked.GetValue(chore,k=>k);
        }
        // Did the player order this errand, or does it come from the setting to harvest whatever is ripe? One from before the run counts as that.
        public static bool Automatic(Harvestable ripe){
            var chore=(Chore)MapReader.harvestChore.GetValue(ripe);
            return chore!=null && Automatic(ripe.GetComponent<HarvestDesignatable>(),chore);
        }
        public static bool Automatic(HarvestDesignatable set,Chore chore){
            object it;
            return set && set.HarvestWhenReady && !asked.TryGetValue(chore,out it);
        }

        // ---- schedules, which are no objects of the world
        static readonly ConditionalWeakTable<Schedule,Mark> plans=new ConditionalWeakTable<Schedule,Mark>();
        public static int Of(Schedule s){return plans.GetValue(s,k=>new Mark{Number=++numbers}).Number;}

        // ---- changes that wait at one control of an object
        sealed class Wait {public object Token;public int Number;}
        static readonly Dictionary<string,Wait> waits=new Dictionary<string,Wait>();
        // Token is what the game has for this request: its errand, or else the requested value. Null while nothing waits. Another token is another request.
        // Where it is only a value, the control is looked at before and after every change that the agent makes. Nobody else asks for one.
        public static int Request(string owner,string control,object token){
            string key=owner+"|"+control;
            Wait w;
            if(silent)return token==null?0:waits.TryGetValue(key,out w) && w.Token.Equals(token)?w.Number:numbers+ ++ahead;
            if(token==null){waits.Remove(key);return 0;}
            if(!waits.TryGetValue(key,out w) || !w.Token.Equals(token))waits[key]=w=new Wait{Token=token,Number=++numbers};
            return w.Number;
        }
    }
}
