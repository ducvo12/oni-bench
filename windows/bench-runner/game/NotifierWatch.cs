using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Newtonsoft.Json;
using UnityEngine;

// Sees when an Automated Notifier triggers while time runs, and keeps what its options pause and zoom ask for. Mod.cs calls Before and After around
// LogicAlarm.OnLogicValueChanged, only in runs with the readings of map-v1.
//
// The game itself stops for pause, which ends the running stretch of the bridge like any other alert that stops the game. For zoom the game would move its
// camera, for a building on another world with a change of the active world, on which the runner depends. Mod.cs keeps that camera move out, because the
// agent has no camera. agent/notifiers.py turns a zoom into a change of the saved map view.
//
//   alarms         {"triggers":[...],"faults":[...]}, everything since the start of the run, written once time stands still.
//                  A trigger: n, clock, title, pause, zoom, and only for a building that the player can see: key, world, x, y
namespace BenchRun {
    internal sealed class NotifierWatch {
        static readonly FieldInfo on=MapReader.Field(typeof(LogicAlarm),"wasOn");
        readonly Worlds worlds;
        readonly Func<double> clock;
        readonly List<Dictionary<string,object>> triggers=new List<Dictionary<string,object>>();
        readonly List<LogicAlarm> alarms=new List<LogicAlarm>();    // of each trigger
        readonly List<string> faults=new List<string>();
        bool news;
        public bool Inside;                                         // the game is handling a signal of a notifier
        public int Count {get{return triggers.Count;}}
        public Dictionary<string,object> this[int n] {get{return triggers[n-1];}}
        public int Last(LogicAlarm alarm){return alarms.LastIndexOf(alarm)+1;}      // the number of its latest trigger, or 0
        public NotifierWatch(Worlds shared,Func<double> time){worlds=shared;clock=time;}

        public bool Before(LogicAlarm alarm){Inside=true;return (bool)on.GetValue(alarm);}
        // Nothing may go wrong in the game because of this, so a fault is only written down.
        public void After(LogicAlarm alarm,bool before){
            Inside=false;
            try{
                if(before || !(bool)on.GetValue(alarm))return;      // only the moment in which the signal turns green
                news=true;
                var t=new Dictionary<string,object>{{"n",triggers.Count+1},{"clock",clock()},{"title",MapReader.Clean(alarm.notificationName)},{"pause",alarm.pauseOnNotify},{"zoom",alarm.zoomOnNotify}};
                triggers.Add(t);alarms.Add(alarm);
                var go=alarm.gameObject;
                var all=worlds.All();
                if(!MapReader.Shown(go,all.Values))return;
                int cell=Grid.PosToCell(go);
                var at=Grid.CellToXY(cell);
                t["key"]=MapReader.Key(go);t["world"]=all.First(w=>w.Value.id==Grid.WorldIdx[cell]).Key;t["x"]=at.x;t["y"]=at.y;
            }catch(Exception e){news=true;faults.Add(e.GetType().Name);}
        }
        // The new content of the file, or null if nothing has happened since the last time.
        public string News(){
            if(!news)return null;
            news=false;
            return JsonConvert.SerializeObject(new{triggers,faults});
        }
    }
}
