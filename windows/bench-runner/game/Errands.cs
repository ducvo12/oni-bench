using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

// The settings of one object that were asked for and still wait, as orders. An errand of the game is one order, also if it covers several settings.
// Every setting that waits belongs to one, except a door that automation is switching: nobody has ordered that.
namespace BenchRun {
    internal sealed class Errand {
        public string Key;
        public readonly List<Setting> Settings=new List<Setting>();
        public object Token;
        public bool Unaided{get{return Settings.All(s=>s.Unaided);}}
    }

    internal sealed partial class Controls {
        // Only the groups with settings that can wait.
        Controls(GameObject target){
            go=target;wanted=new JObject();
            Read(Storages,Switches,Flows,Doors,Suits,Receptacles,Choices,Crews,Menu,Looks);
        }
        // This also gives a new request its number and forgets one that is done. See Identity.Request.
        public static List<Errand> Pending(GameObject go,List<string> faults){
            var c=new Controls(go);
            var all=new List<Errand>();
            foreach(var s in c.All.Where(s=>s.Waits!=null))
                try{
                    object token=s.Waits()?s.Token():null;
                    string owner=MapReader.Key(s.Owner);
                    var same=token is Chore?all.FirstOrDefault(o=>o.Token==token):null;
                    if(same!=null){same.Settings.Add(s);continue;}
                    int number=Identity.Request(owner,s.Name,token);
                    if(number==0 || s.Owner!=go)continue;           // the crew is called by its cabin, whatever shows the button
                    var errand=new Errand{Key=owner+":c"+number,Token=token};
                    errand.Settings.Add(s);all.Add(errand);
                }catch(Exception e){c.Fault(s.Name,e);}
            faults.AddRange(c.Faults);
            return all;
        }
    }
}
