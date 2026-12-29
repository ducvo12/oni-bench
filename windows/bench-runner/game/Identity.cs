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
//
// The numbers from here are one sequence, so an order never gets one that was used before. Everything is of one game process, like the run. Mod.cs calls
// Swept, Targeted and Awaited from the only methods of the game that mark something, also between two readings. contract.ps1 checks that they are.
namespace BenchRun {
    internal static class Identity {
        sealed class Holder {public GameObject Go;public int Turn=1;}
        static readonly Dictionary<int,Holder> holders=new Dictionary<int,Holder>();
        // The reference stays after the object is destroyed, so a second one with the same number is noticed.
        public static string Of(GameObject go){
            int id=go.GetInstanceID();
            Holder h;
            if(!holders.TryGetValue(id,out h))holders.Add(id,h=new Holder{Go=go});
            else if(!System.Object.ReferenceEquals(h.Go,go) && !h.Go){h.Go=go;h.Turn++;}
            return "o"+id+(h.Turn==1?"":"g"+h.Turn);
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
        public static void Targeted(FactionAlignment target,bool before){if(!before && target.IsPlayerTargeted())Renew(target);}
        public static bool Awaits(SuitLocker dock){return dock.smi!=null && dock.smi.sm.isWaitingForSuit.Get(dock.smi);}
        public static void Awaited(SuitLocker dock,bool before){if(!before)Renew(dock);}

        // ---- changes that wait at one control of an object
        sealed class Wait {public object Token;public int Number;}
        static readonly Dictionary<string,Wait> waits=new Dictionary<string,Wait>();
        // Token is what the game has for this request: its errand, or else the requested value. Null while nothing waits. Another token is another request.
        // Where it is only a value, the control is looked at before and after every change that the agent makes. Nobody else asks for one.
        public static int Request(string owner,string control,object token){
            string key=owner+"|"+control;
            Wait w;
            if(token==null){waits.Remove(key);return 0;}
            if(!waits.TryGetValue(key,out w) || !w.Token.Equals(token))waits[key]=w=new Wait{Token=token,Number=++numbers};
            return w.Number;
        }
    }
}
