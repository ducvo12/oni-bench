using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame reading for get_status. No game state is changed, and no notification is dismissed. Every number is what the game's own
// screens show, with their digits: the native formats are named at each one, and contract.ps1 checks them in the installed game.
//
// Status(), Alerts() and Schedules() are adapted from oni-ai-colony-agent (mod/Source/Api/ApiStatusReader.cs
// at 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0), Copyright (c) 2026 ONI AI Colony Agent contributors,
// MIT License. The full notice is in THIRD_PARTY_NOTICES.md beside this file.
namespace BenchRun {
    internal sealed class StatusReader {
        static readonly FieldInfo onScreen=MapReader.Field(typeof(NotificationScreen),"notifications");
        readonly Worlds worlds;
        public StatusReader(Worlds shared){worlds=shared;}

        // <session>|get_status|<world, or 0 for all>|<section>,<section>... Only these sections are read. The agent side has the tables and the IDs.
        public string Read(string[] q){
            int only=Int32.Parse(q[2]);
            var viewable=worlds.All();
            if(only!=0 && !viewable.ContainsKey(only))return "{}";
            var numbers=viewable.ToDictionary(p=>p.Value.id,p=>p.Key);          // the game's ID to ours
            var people=Components.LiveMinionIdentities.Items.Where(m=>m).ToArray();
            Func<int,bool> chosen=number=>only==0 || number==only;
            var answer=new Dictionary<string,object>();
            foreach(string section in q[3].Split(',')){
                object got;
                switch(section){
                    case "time":got=Clock();break;
                    case "population":got=people.Length;break;
                    case "worlds":got=viewable.Where(p=>chosen(p.Key)).Select(p=>Place(p.Key,p.Value,people)).ToArray();break;
                    case "duplicants":got=people.Where(m=>numbers.ContainsKey(m.GetMyWorldId()) && chosen(numbers[m.GetMyWorldId()]))
                        .Select(m=>Person(m.gameObject,numbers[m.GetMyWorldId()])).ToArray();break;
                    case "alerts":got=Alerts(numbers,chosen);break;
                    case "research":got=Project();break;
                    case "schedules":got=Schedules();break;
                    case "printing":got=Printing();break;
                    default:throw new FormatException();
                }
                answer.Add(section,got);
            }
            return JsonConvert.SerializeObject(answer);
        }

        // ---- numbers as shown
        internal static decimal Shown(float value,string format){
            return Decimal.Parse(value.ToString(format,CultureInfo.InvariantCulture),NumberStyles.Any,CultureInfo.InvariantCulture);
        }
        internal static decimal Whole(float value){return Shown(value,"F0");}                    // GameUtil.GetFormattedInt
        internal static decimal Percent(float value){                                          // StandardPercentageFloatFormatter: 100 only when it is reached
            float size=Math.Abs(value);
            if(size==0)return 0;
            if(size<.1f)return Shown(value,"G");
            return Shown(value>=99.5f && value<100?99:value,size<1?"##0.#":"##0");
        }
        static decimal Kcal(float calories){                                          // CaloriesFormatter: calories up to 1000, then kilocalories
            bool small=Math.Abs(calories)<1000;
            float shown=small?calories:calories/1000;
            decimal digits=shown==0?0:Shown(shown,Math.Abs(shown)<10?"#,##0.##":"#,###");     // StandardFloatFormatter
            return small?digits/1000:digits;
        }

        // ---- the sections
        internal static object Clock(){
            var clock=GameClock.Instance;
            return new{cycle=clock.GetCycle()+1,seconds=Math.Min(599,(int)clock.GetTimeSinceStartOfCycle()),is_night=clock.IsNighttime()};
        }
        static object Place(int number,WorldContainer w,MinionIdentity[] people){
            Vector2 low=w.minimumBounds,high=w.maximumBounds;
            var entity=w.GetComponent<ClusterGridEntity>();                         // where the game's world list takes the name from
            return new{id=number,name=MapReader.Clean(entity?entity.Name:w.GetProperName()),type=w.IsModuleInterior?"rocket":"planetoid",
                x_min=(int)low.x,x_max=(int)high.x,y_min=(int)low.y,y_max=(int)high.y,population=people.Count(m=>m.GetMyWorldId()==w.id),
                food_kcal=Kcal((long)WorldResourceAmountTracker<RationTracker>.Get().CountAmount(null,w.worldInventory,true))};      // the meter at the top
        }
        // The columns of the vitals screen. The key is the one of get_map.
        internal static object Person(GameObject go,int world){
            var db=Db.Get();
            var stress=db.Amounts.Stress.Lookup(go);
            var health=db.Amounts.HitPoints.Lookup(go);
            var morale=db.Attributes.QualityOfLife.Lookup(go);
            return new{key=MapReader.Key(go),name=MapReader.Clean(go.GetComponent<KSelectable>().GetName()),world,status=Status(go),
                stress_pct=stress==null?null:(decimal?)Percent(100*stress.value/stress.GetMax()),
                health=health==null?null:(decimal?)Whole(health.value),
                morale=morale==null?null:(decimal?)Whole(morale.GetTotalDisplayValue())};
        }
        // Every status in the details panel, in its order: the main one, then the others.
        internal static string[] Status(GameObject go,Func<StatusItemGroup.Entry,bool> which=null){
            var shown=go.GetComponent<KSelectable>();
            var group=shown?shown.GetStatusItemGroup():null;
            if(group==null)return new string[0];
            return Enumerable.Range(0,group.Count).Select(i=>group[i]).Where(e=>e.item!=null && !e.item.showInHoverCardOnly && (which==null || which(e)))
                .OrderBy(e=>e.category!=null && e.category.Id=="Main"?0:1).Select(e=>MapReader.Clean(e.GetName())).Where(name=>name!="").ToArray();
        }

        // Each occurrence on the screen has a number for the run, so that the agent side can leave out information it has already given.
        // The game can take a notification away and add the same object again. That is a new occurrence, with a new time.
        Dictionary<Notification,KeyValuePair<float,int>> occurrences=new Dictionary<Notification,KeyValuePair<float,int>>();
        int last;
        object[] Alerts(Dictionary<int,int> numbers,Func<int,bool> chosen){
            var active=((List<Notification>)onScreen.GetValue(NotificationScreen.Instance)).ToArray();
            var now=new Dictionary<Notification,KeyValuePair<float,int>>();
            foreach(var n in active){
                KeyValuePair<float,int> old;
                now[n]=occurrences.TryGetValue(n,out old) && old.Key==n.GameTime?old:new KeyValuePair<float,int>(n.GameTime,++last);
            }
            occurrences=now;
            var rows=new List<object>();
            foreach(var n in active){
                int? world=null;
                int number;
                // A click on the notification shows this place. If it is in no viewable world, only the notification itself is reported.
                if(n.clickFocus && numbers.TryGetValue(n.clickFocus.gameObject.GetMyWorldId(),out number))world=number;
                if(world.HasValue && !chosen(world.Value))continue;
                rows.Add(new{occurrence=now[n].Value,severity=Severity(n.Type),title=MapReader.Clean(n.titleText),world});
            }
            return rows.ToArray();
        }
        internal static string Severity(NotificationType type){
            switch(type){
                case NotificationType.DuplicantThreatening:return "critical";
                case NotificationType.Bad:return "bad";
                case NotificationType.BadMinor:return "minor";
            }
            return "info";                                                         // good news, messages, events and tips
        }
        // The game has no overall number, only the bar on the research button. This is that bar in percent.
        static object Project(){
            var project=Research.Instance.GetActiveResearch();
            return project==null?null:new{current=MapReader.Clean(project.tech.Name),progress_pct=Percent(100*project.GetTotalPercentageComplete())};
        }
        static object[] Schedules(){
            return ScheduleManager.Instance.GetSchedules().Select(s=>(object)new{name=MapReader.Clean(s.name),current_block=MapReader.Clean(s.GetCurrentScheduleBlock().name)}).ToArray();
        }
        // The Printing Pod shows its time in tenths of a cycle, and the last 100 seconds in whole seconds. It shows none when it is ready, off or gone.
        static object Printing(){return new{ready=Immigration.Instance.ImmigrantsAvailable,remaining_seconds=Cooldown()};}
        internal static decimal? Cooldown(){
            var pods=Immigration.Instance;
            var flow=GameFlowManager.Instance;
            bool counting=!pods.ImmigrantsAvailable && !(flow && flow.IsGameOver())
                && Components.Telepads.Items.Any(t=>t && t.GetComponent<Operational>() && t.GetComponent<Operational>().IsOperational);
            float left=pods.GetTimeRemaining();
            return !counting?null:(decimal?)(left>100?Shown(left/600,"F1")*600:(int)left);
        }
    }
}
