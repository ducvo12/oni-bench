using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

// The game side of one advance of map-v1: the snapshot before it, the conditions that end it, and what happens in it, for advance and get_events. Endings.cs tells how
// the orders end. Nothing is decided by the agent side while time runs, and no notification is dismissed or opened.
//
//   <session>|advance|<seconds>|<request>   arms it while the game is paused. The outcome is "armed", "refused" or "over". The last two write advance.<n> at once
//   <session>|woke|<n>                       ends it once time stands still again, and writes advance.<n> for the advance of op.<n>
//
// The request is JSON in base64url: severities and titles of alerts, the special events by name, stress (a number or null) and orders: null, {"mode":"any" or "all",
// "keys":[...]} or {"mode":"everything"}. Between the two calls host.state has the line advance=on, or advance=over when time has to stay where it is.
//
// The bridge runs the game in stretches. Tick() comes after every update of the game and before the bridge looks at the pause, so the first tick in which a condition
// holds is the last one that runs. The agent sees one advance, however many stretches it took.
//
// In an attempt with an evaluation, that comes first: when the attempt is over, time stops whatever the agent wants to be woken for.
namespace BenchRun {
    internal sealed class AdvanceWatch {
        static readonly FieldInfo shown=MapReader.Field(typeof(NotificationScreen),"notifications"),waiting=MapReader.Field(typeof(NotificationScreen),"pendingNotifications");
        static readonly string[] specials={"dupe_idle","research_completed","printing_pod_available","duplicant_death"};
        const string Lost="object_unavailable",Other="not_an_order";
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly NotifierWatch notifiers;
        readonly Func<double> clock;
        readonly Func<bool> running;
        readonly Func<SpeedControlScreen,int> depth;
        public AdvanceWatch(Worlds shared,MapReader reader,NotifierWatch alarms,Func<double> time,Func<bool> runs,Func<SpeedControlScreen,int> pauses){
            worlds=shared;maps=reader;notifiers=alarms;clock=time;running=runs;depth=pauses;
        }

        public bool Armed {get;private set;}                        // from the snapshot until the answer, also while time still stands or stands again
        public bool Over {get;private set;}                         // time must not run any more
        public string State {get{return !Armed?null:Over?"over":held?"held":"on";}}
        public string Fault {get;private set;}                      // Tick itself failed, so nothing is known about the conditions
        public Evaluation Goal;                                     // of First Night, or null
        public Func<bool> Hold=()=>false;                           // does the operator or the driver want time to stand still? The advance goes on later, and nobody is told
        bool held;                                                  // it has stopped for that
        double from;                                                // when time began to run again
        double start,until;
        int first,seen;                                             // the triggers of notifiers before it, and those that are dealt with
        bool ready;                                                 // the offer of the Printing Pod
        readonly HashSet<string> severities=new HashSet<string>(),titles=new HashSet<string>(),events=new HashSet<string>();
        decimal? stress;
        string mode;
        readonly List<string> orders=new List<string>();            // those that an order condition waits for
        readonly List<object> rows=new List<object>();              // what get_events tells, in the order in which it happened
        readonly List<string> faults=new List<string>();            // something may be missing in rows
        readonly List<KeyValuePair<string,object>> reasons=new List<KeyValuePair<string,object>>();      // by occurrence, so none is there twice
        Dictionary<Notification,float> alerts=new Dictionary<Notification,float>();

        // ---- the snapshot

        // The text for advance.<n>, or null if time may run now.
        public string Arm(string[] q,out string outcome){
            var asked=JObject.Parse(Encoding.UTF8.GetString(Convert.FromBase64String(q[3].Replace('-','+').Replace('_','/')+new string('=',(4-q[3].Length%4)%4))));
            double seconds=Double.Parse(q[2],System.Globalization.CultureInfo.InvariantCulture);
            if(seconds<=0)throw new FormatException();
            Clear();
            foreach(var s in asked["severities"])severities.Add((string)s);
            foreach(var t in asked["titles"])titles.Add((string)t);
            foreach(var e in asked["events"]){if(!specials.Contains((string)e))throw new FormatException();events.Add((string)e);}
            stress=asked["stress"].Type==JTokenType.Null?null:(decimal?)asked["stress"];
            var there=maps.Look(worlds.All().Values,null,null).Where(f=>f.Kind=="order").ToList();
            var missing=maps.Faults.ToArray();
            if(asked["orders"].Type!=JTokenType.Null){
                mode=(string)asked["orders"]["mode"];
                if(mode=="everything"){
                    if(missing.Length>0){outcome="refused";return JsonConvert.SerializeObject(new{incomplete=missing});}
                    orders.AddRange(there.Where(f=>!f.Automatic).Select(f=>f.Key).Distinct());
                }else{
                    if(mode!="any" && mode!="all")throw new FormatException();
                    orders.AddRange(asked["orders"]["keys"].Select(k=>(string)k).Distinct());
                    var live=new HashSet<string>(there.Where(f=>!f.Automatic).Select(f=>f.Key));
                    var refused=orders.Where(k=>!live.Contains(k)).ToArray();
                    if(refused.Length>0){
                        // An object, or a harvest that the game gave by itself. What the player cannot see now is not told apart from what is gone.
                        var objects=new HashSet<string>(refused.Where(k=>k.IndexOf(':')<0));
                        var known=new HashSet<string>(objects.Count==0?new string[0]:maps.Look(worlds.All().Values,go=>objects.Contains(Identity.Of(go)),null).Select(f=>f.Key));
                        known.UnionWith(there.Where(f=>f.Automatic).Select(f=>f.Key));
                        outcome="refused";
                        return JsonConvert.SerializeObject(new{refused=refused.Select(k=>new[]{k,known.Contains(k)?Other:Lost}).ToArray()});
                    }
                }
            }
            start=clock();until=start+seconds;
            first=seen=notifiers.Count;ready=Immigration.Instance.ImmigrantsAvailable;
            foreach(var n in Active())alerts[n]=n.GameTime;
            Endings.Begin(this,there.Where(f=>f.Errand!=null).Select(f=>f.Errand));
            Armed=true;from=start;
            // What holds already ends it before a tick has run. What only happens once is not repeated.
            foreach(var n in alerts.Keys)if(Lasting(n) && Wanted(n))Alert(n);
            if(ready && events.Contains("printing_pod_available"))Because("pod",new{type="printing_pod_available"});
            Conditions();
            if(reasons.Count==0){outcome="armed";return null;}
            outcome="over";
            return Finish();
        }
        void Clear(){
            Endings.End();
            Armed=Over=held=false;Fault=null;mode=null;stress=null;
            severities.Clear();titles.Clear();events.Clear();orders.Clear();rows.Clear();faults.Clear();reasons.Clear();alerts=new Dictionary<Notification,float>();
        }

        // ---- while time runs

        public void Tick(){
            if(!Armed || Over || !running())return;
            var speed=SpeedControlScreen.Instance;
            if(held){
                if(speed.IsPaused)return;                           // the bridge has not seen it yet
                held=false;from=clock();
            }
            try{
                if(Goal!=null && Goal.Ended()){Last();Stop(speed);return;}
                Look();
                if(reasons.Count==0 && speed.IsPaused)Because("pause",new{type="game_paused"});
                if(reasons.Count==0 && clock()<until){
                    if(clock()>from && Hold()){Pause(speed);held=true;}
                    return;
                }
                Stop(speed);
            }catch(Exception e){
                Fault=e.GetType().Name+". "+e.Message;
                Stop(speed);
            }
        }
        // For the history of an attempt that is over. Whatever goes wrong here, the outcome stays.
        void Last(){
            try{Look();}
            catch(Exception e){Failed("end",e);}
        }
        // One pause and no more, which is what the bridge can take back.
        void Stop(SpeedControlScreen speed){Over=true;Pause(speed);}
        void Pause(SpeedControlScreen speed){
            if(!speed.IsPaused)speed.Pause(false,false);
            for(int i=0;i<20 && depth(speed)>1;i++)speed.Unpause(false);
        }
        // What is new since the last time
        void Look(){
            Endings.Poll();
            Notifiers();
            Notifications();
            bool now=Immigration.Instance.ImmigrantsAvailable;
            if(now && !ready){
                Row("printing_pod_available",null,null,new{});
                if(events.Contains("printing_pod_available"))Because("pod",new{type="printing_pod_available"});
            }
            ready=now;
            Conditions();
        }
        void Because(string occurrence,object what){
            int at=reasons.FindIndex(r=>r.Key==occurrence);
            var entry=new KeyValuePair<string,object>(occurrence,what);
            if(at<0)reasons.Add(entry);else reasons[at]=entry;
        }
        // The conditions that hold or not, whenever they are looked at
        void Conditions(){
            var people=events.Contains("dupe_idle") || stress!=null?Components.LiveMinionIdentities.Items.Where(m=>m && Number(m.gameObject)!=null).Select(m=>m.gameObject).ToArray():new GameObject[0];
            if(events.Contains("dupe_idle")){
                var idle=people.Where(Idle).Select(MapReader.Key).ToArray();
                if(idle.Length>0)Because("idle",new{type="dupe_idle",dupes=idle});
            }
            if(stress!=null){
                var high=people.Select(go=>new{key=MapReader.Key(go),stress_pct=Stress(go)}).Where(p=>p.stress_pct>stress).ToArray();
                if(high.Length>0)Because("stress",new{type="stress_above",dupes=high});
            }
            if(mode!=null){
                var ended=orders.Where(k=>Endings.Of(k)!=null).ToArray();
                if(mode=="any"?ended.Length>0:ended.Length==orders.Count)
                    Because("orders",new{type="orders_resolved",completed=ended.Where(k=>Endings.Of(k)==true).ToArray(),cancelled=ended.Where(k=>Endings.Of(k)==false).ToArray()});
            }
        }
        // As the game shows it for a duplicant
        static bool Idle(GameObject go){
            var group=go.GetComponent<KSelectable>().GetStatusItemGroup();
            return group!=null && Enumerable.Range(0,group.Count).Any(i=>group[i].item!=null && (group[i].item.Id=="Idle" || group[i].item.Id=="IdleInRockets"));
        }
        static decimal? Stress(GameObject go){
            var amount=Db.Get().Amounts.Stress.Lookup(go);
            return amount==null?null:(decimal?)StatusReader.Percent(100*amount.value/amount.GetMax());
        }

        // ---- alerts of the game
        static IEnumerable<Notification> Active(){
            var screen=NotificationScreen.Instance;
            // One that is ready moves to the screen with the next picture, which may come after the pause.
            return ((List<Notification>)shown.GetValue(screen)).Concat(((List<Notification>)waiting.GetValue(screen)).Where(n=>n.IsReady())).Distinct().ToArray();
        }
        static LogicAlarm Alarm(Notification n){return n.Notifier?n.Notifier.GetComponent<LogicAlarm>():null;}
        static bool Message(Notification n){return n.Type==NotificationType.Messages || n.Type==NotificationType.Event || n.Type==NotificationType.MessageImportant;}
        // Does it stay for as long as what it is about? The others are told once and go away by themselves or with a click.
        static bool Stays(Notification n){return !n.expires && !n.clearOnClick && !n.showDismissButton && !Message(n);}
        static bool Lasting(Notification n){return Stays(n) && !Alarm(n);}
        static string Title(Notification n){return MapReader.Clean(n.titleText);}
        bool Wanted(Notification n){return severities.Contains(StatusReader.Severity(n.Type)) || titles.Contains(Title(n));}
        // The event with more to tell stands for the notification. See research/mcp-design.md.
        static readonly Dictionary<string,Func<string>> twins=new Dictionary<string,Func<string>>{
            {"research_completed",()=>STRINGS.MISC.NOTIFICATIONS.RESEARCHCOMPLETE.NAME},{"duplicant_death",()=>STRINGS.MISC.NOTIFICATIONS.DUPLICANTDIED.NAME},
            {"printing_pod_available",()=>STRINGS.BUILDING.STATUSITEMS.NEWDUPLICANTSAVAILABLE.NOTIFICATION_NAME}};
        static string Twin(Notification n){string title=Title(n);return twins.Where(t=>MapReader.Clean(t.Value())==title).Select(t=>t.Key).FirstOrDefault();}
        void Notifications(){
            var now=new Dictionary<Notification,float>();
            foreach(var n in Active()){
                now[n]=n.GameTime;
                float before;
                if(alerts.TryGetValue(n,out before)){
                    if(before==n.GameTime)continue;
                    Cleared(n);                                     // the game took it away and added it again
                }
                if(Alarm(n)){
                    int number=notifiers.Last(Alarm(n));
                    if(number>first && Wanted(n))Because("notifier "+number,Trigger(number));
                    continue;
                }
                if(Twin(n)==null)Row("alert_raised",World(n),Focus(n),new{severity=StatusReader.Severity(n.Type),title=Title(n)});
                if(Wanted(n))Alert(n);
            }
            foreach(var n in alerts.Keys)if(!now.ContainsKey(n))Cleared(n);
            alerts=now;
        }
        void Cleared(Notification n){
            if(Lasting(n) && Twin(n)==null)Row("alert_cleared",World(n),Focus(n),new{severity=StatusReader.Severity(n.Type),title=Title(n)});
        }
        void Alert(Notification n){
            // The special event of the same occurrence says more. If it was asked for too, it ends the advance itself.
            string twin=Twin(n);
            if(twin!=null && events.Contains(twin))return;
            Because("alert "+System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(n)+" "+n.GameTime.ToString("R",System.Globalization.CultureInfo.InvariantCulture),
                new{type="alert",severity=StatusReader.Severity(n.Type),title=Title(n),world=World(n),key=Focus(n)});
        }
        int? World(Notification n){return n.clickFocus?Number(n.clickFocus.gameObject):null;}
        string Focus(Notification n){return n.clickFocus && MapReader.Shown(n.clickFocus.gameObject,worlds.All().Values)?MapReader.Key(n.clickFocus.gameObject):null;}

        // ---- Automated Notifiers
        void Notifiers(){
            for(;seen<notifiers.Count;seen++){
                var t=notifiers[seen+1];
                Row("automated_notifier",(int?)Of(t,"world"),(string)Of(t,"key"),new{title=t["title"]});
                if((bool)t["pause"])Because("notifier "+t["n"],Trigger(seen+1));
            }
        }
        object Trigger(int number){
            var t=notifiers[number];
            return new{type="automated_notifier",title=t["title"],world=Of(t,"world"),key=Of(t,"key"),x=Of(t,"x"),y=Of(t,"y")};
        }
        static object Of(Dictionary<string,object> t,string name){object v;return t.TryGetValue(name,out v)?v:null;}

        // ---- what Endings.cs tells
        public void Ended(string key,string action,GameObject at,bool completed,GameObject made){
            int? world=Seen(at);
            if(world==null)return;
            // A finished building is seen where its blueprint was.
            Row(completed?"order_completed":"order_cancelled",world,key,new{action},made?MapReader.Key(made):null);
        }
        public void Learned(string name){
            Row("research_completed",null,null,new{name});
            if(events.Contains("research_completed"))Because("research_completed "+name,new{type="research_completed",name});
        }
        public void Died(GameObject go,string cause){
            int? world=Number(go);
            string key=world==null?null:MapReader.Key(go),name=MapReader.Clean(go.GetComponent<KSelectable>().GetName());
            Row("duplicant_death",world,key,new{name,cause});
            if(events.Contains("duplicant_death"))Because("duplicant_death "+MapReader.Key(go),new{type="duplicant_death",key,name,cause,world});
        }
        public void Failed(string where,Exception e){string what=where+": "+e.GetType().Name;if(!faults.Contains(what))faults.Add(what);}

        // The number of the world that something is in, if the player can view it now.
        int? Number(GameObject go){
            int id=go.GetMyWorldId();
            foreach(var w in worlds.All())if(w.Value.id==id)return w.Key;
            return null;
        }
        // The same if any tile of it is revealed, also when it is about to go away or is being carried.
        int? Seen(GameObject go){
            int? world=Number(go);
            return world!=null && MapReader.Occupied(Grid.PosToCell(go),go.GetComponent<Building>(),go.GetComponent<OccupyArea>()).Any(c=>Grid.IsValidCell(c) && Grid.WorldIdx[c]==Grid.WorldIdx[Grid.PosToCell(go)] && Grid.Visible[c]!=0)?world:null;
        }
        void Row(string what,int? world,string key,object details,string made=null){
            var time=GameClock.Instance;
            rows.Add(new{cycle=time.GetCycle()+1,seconds=Math.Min(599,(int)time.GetTimeSinceStartOfCycle()),@event=what,world,key,details,made});
        }

        // ---- the end

        // Time stands still. What the last tick has left behind, such as digs under a finished building, is only there in the next frames, so everything is looked at once more.
        public string Finish(){
            if(Fault!=null){string why=Fault;Clear();throw new InvalidOperationException(why);}
            double now=clock();
            if(now>start){if(Goal!=null && Goal.Over)Last();else Look();}
            string text=JsonConvert.SerializeObject(new{elapsed=Math.Round(now-start,3),time=StatusReader.Clock(),interrupts=reasons.Select(r=>r.Value),
                triggers=Enumerable.Range(first+1,notifiers.Count-first).Select(n=>notifiers[n]),rows,faults});
            Clear();
            return text;
        }
    }
}
