// Stand-ins for test_advance.py: the pause of the game, the notifications with what tells how long they stay, deaths, and how the game ends its orders while time runs, as
// traced in the installed game (game/contract.ps1). What Mod.cs calls before and after the methods of the game is called here in the same order.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

public sealed class SpeedControlScreen {
    public static readonly SpeedControlScreen Instance=new SpeedControlScreen();
    int pauseCount=1;
    public bool IsPaused{get{return pauseCount>0;}}
    public void Pause(bool sound=true,bool crashed=false){pauseCount++;}
    public void Unpause(bool sound=true){pauseCount=Math.Max(0,pauseCount-1);}
    public int Depth{get{return pauseCount;}}
}
public sealed class Notifier:KMonoBehaviour {}
public sealed partial class Notification {
    public Notifier Notifier;public bool expires=true,clearOnClick,showDismissButton,late;
    public bool IsReady(){return !late;}
}
public sealed partial class NotificationScreen {List<Notification> pendingNotifications=new List<Notification>();public List<Notification> Waiting(){return pendingNotifications;}}
public sealed partial class Transform {public Transform parent;}
public partial class Chore {public GameObject gameObject;}
public sealed class WorkChore<T>:Chore {}
public sealed partial class Diggable {bool isDigComplete;public void Finish(){isDigComplete=true;}}
public sealed partial class Clearable {bool isMarkedForClear;public void Flag(bool on){isMarkedForClear=on;}}
public sealed class Death {public string Name;}
public static class DeathMonitor {
    public sealed class Parameter {public Death Get(Instance s){return s.death;}}
    public sealed class Machine {public Parameter death=new Parameter();}
    public sealed class Instance {public Machine sm=new Machine();public Death death;}
}
namespace STRINGS {
    public static class MISC {public static class NOTIFICATIONS {
        public static class RESEARCHCOMPLETE {public static readonly LocString NAME="Research Complete";}
        public static class DUPLICANTDIED {public static readonly LocString NAME="Duplicants have died";}
    }}
    public static class BUILDING {public static class STATUSITEMS {public static class NEWDUPLICANTSAVAILABLE {public static readonly LocString NOTIFICATION_NAME="New Printables are available";}}}
}

// Steps for test_advance.py. Things happen between two ticks while time runs, or between two calls:
//   advance|<seconds>|<request>     prints the outcome, "armed", or what is in the file advance.<n>
//   run=<n>                         up to n ticks of one second. Like the bridge, it lets time run and stops for the watch
//   tick=                           one tick in which the clock does not move
//   woke=                           prints the file
//   pauses=                         prints how often the game is paused, and what host.state says
//   halt=                           the game pauses by itself
//   breaks=<on or off>              the clock of the game fails
//   note=<title>,<type>,<object or ->[,<flags>]    a notification. Flags: lasting, click, button, pending, late, and notifier for one of an Automated Notifier
//   ends=<title>, ready=<title>     it is taken away, or moves to the screen
//   idles=<name>, busy=<name>       the status of a duplicant
//   builds=<name>[,fails]           the blueprint becomes a building with the name Finished <name>, or the building fails and nothing happens
//   dugup=<x>,<y>, dugout=<x>,<y>   the dig order there is done, or taken back by the game
//   dry=<x>,<y>                     the mop order there goes, whatever is on the tile
//   voided=<name>                   the cancel event for this object
//   chore=<name>,<component>,<done or off>     the errand of this component ends
//   lift=<name>[,early], unmarked=<name>    a duplicant picks a marked item up, early before the storage is known, or its mark is taken away
//   absorb=<item>,<item>            the first pile takes in the second
//   arrives=<name>, stray=<name>    an item to be moved is where it should go, or it does not go there any more
//   slain=<name>, let=<name>        the target of an attack is dead, or the attack is over
//   study=                          the present research is finished
//   dies=<name>[,<cause>]
//   alarm=<name>,<x>,<y>[,pause][,zoom]    an Automated Notifier, for signal=
//   works=<name>                    somebody has finished some work at it
public static partial class Program {
    static BenchRun.AdvanceWatch wake;
    static bool runs,clockless;
    // Nothing happens any more once the watch has stopped the game.
    static bool Halted(string q){return wake!=null && wake.Armed && wake.Over && !new[]{"woke=","pauses=","breaks=off","ended="}.Contains(q);}
    static double Time(){if(clockless)throw new InvalidOperationException("no clock");return GameClock.Instance.cycle*600+Math.Round(GameClock.Instance.seconds,2);}
    static BenchRun.NotifierWatch Alarms(BenchRun.Worlds worlds){return watch=watch??new BenchRun.NotifierWatch(worlds,()=>GameClock.Instance.cycle*600+Math.Round(GameClock.Instance.seconds));}
    static void Tick(float seconds){
        var clock=GameClock.Instance;
        clock.seconds+=seconds;if(clock.seconds>=600){clock.seconds-=600;clock.cycle++;}
        runs=true;wake.Tick();runs=false;
    }
    static Chore Errand(Component part,bool clear){
        foreach(var f in part.GetType().GetFields(BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public).Where(f=>f.FieldType==typeof(Chore))){
            var chore=(Chore)f.GetValue(part);
            if(chore==null)continue;
            if(clear){f.SetValue(part,null);return chore;}
            return chore;
        }
        throw new InvalidOperationException("no errand");
    }
    // The errands of the other stand-ins have no type and no object.
    static Chore Typed(Component part){
        var chore=Errand(part,false);
        if(chore.GetType()!=typeof(Chore) || !new[]{typeof(Deconstructable),typeof(Capturable),typeof(Disinfectable),typeof(EmptyConduitWorkable),typeof(EmptySolidConduitWorkable)}.Contains(part.GetType()))return chore;
        var real=(Chore)Activator.CreateInstance(typeof(WorkChore<>).MakeGenericType(part.GetType()));
        real.id=chore.id;real.gameObject=part.gameObject;
        return real;
    }
    static GameObject Marker<T>(string x,string y) where T:Component {
        return UnityEngine.Object.World.First(g=>g.cell==Grid.XYToCell(Int32.Parse(x),Int32.Parse(y)) && g.parts.OfType<T>().Any());
    }
    static bool Advancing(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        var speed=SpeedControlScreen.Instance;
        if(q.StartsWith("advance|")){
            wake=wake??new BenchRun.AdvanceWatch(worlds,reader,Alarms(worlds),Time,()=>runs,s=>s.Depth);
            string outcome;
            Watch.On=true;
            string text=wake.Arm(("s|"+q).Split('|'),out outcome);
            Watch.On=false;
            Console.WriteLine(text??"\""+outcome+"\"");
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        var screen=NotificationScreen.Instance;
        switch(p[0]){
            case "run":
                speed.Unpause();
                for(int i=0;i<Int32.Parse(n[0]) && !wake.Over && !(wake.State=="held" && speed.IsPaused);i++)Tick(1);
                if(!speed.IsPaused)speed.Pause();
                break;
            case "tick":speed.Unpause();Tick(0);if(!speed.IsPaused)speed.Pause();break;
            case "woke":
                try{Console.WriteLine(wake.Finish());}
                catch(InvalidOperationException e){Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message,armed=wake.Armed}));}
                break;
            case "pauses":Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new object[]{speed.Depth,wake==null?null:wake.State}));break;
            case "halt":speed.Unpause();speed.Pause();speed.Pause();GameClock.Instance.seconds+=1;runs=true;wake.Tick();runs=false;break;
            case "hold":bool hold=n[0]=="on";wake.Hold=()=>hold;break;
            case "breaks":clockless=n[0]=="on";break;
            case "note":
                var note=new Notification{titleText=n[0],Type=(NotificationType)Enum.Parse(typeof(NotificationType),n[1]),GameTime=(float)Time()};
                var at=n[2]=="-"?null:Of(n[2]);
                if(at)note.clickFocus=at.parts.OfType<Transform>().FirstOrDefault()??at.Add(new Transform());
                if(n.Contains("lasting"))note.expires=false;
                if(n.Contains("click"))note.clearOnClick=true;
                if(n.Contains("button"))note.showDismissButton=true;
                if(n.Contains("late"))note.late=true;
                if(n.Contains("notifier"))note.Notifier=at.Add(new Notifier());
                (n.Contains("pending") || note.late?screen.Waiting():screen.Shown()).Add(note);notes[n[0]]=note;
                break;
            case "ends":screen.Shown().Remove(notes[n[0]]);screen.Waiting().Remove(notes[n[0]]);break;
            case "ready":notes[n[0]].late=false;screen.Waiting().Remove(notes[n[0]]);screen.Shown().Add(notes[n[0]]);break;
            case "idles":Of(n[0]).GetComponent<KSelectable>().group.all.Add(new StatusItemGroup.Entry{item=new StatusItem{Id="Idle"},text="Idle"});break;
            case "busy":Of(n[0]).GetComponent<KSelectable>().group.all.RemoveAll(e=>e.item.Id=="Idle");break;
            case "builds":
                var plan=Of(n[0]).GetComponent<Constructable>();
                BenchRun.Endings.Building(plan);
                if(n.Length==1){
                    var here=Grid.CellToXY(plan.gameObject.cell);
                    var made=Build(n[0].Replace(" ",""),"Finished "+n[0],here.x,here.y,1,1,false,null);
                    BenchRun.Endings.Made(made);
                    BenchRun.Endings.Unplanned(plan);
                    foreach(var dig in UnityEngine.Object.World.Where(g=>g.cell==made.cell && g.parts.OfType<Diggable>().Any()).ToArray())Destroy(dig);
                    BenchRun.Endings.Built(plan,false);
                    Destroy(plan.gameObject);
                }else BenchRun.Endings.Built(plan,true);
                break;
            case "dugup":var up=Marker<Diggable>(n[0],n[1]);up.GetComponent<Diggable>().Finish();BenchRun.Endings.Dug(up.GetComponent<Diggable>());Destroy(up);break;
            case "dugout":var off=Marker<Diggable>(n[0],n[1]);BenchRun.Endings.Withdrawn(off.GetComponent<Diggable>());Destroy(off);break;
            case "dry":var wet=Marker<Moppable>(n[0],n[1]);BenchRun.Endings.Dried(wet.GetComponent<Moppable>());Destroy(wet);break;
            case "voided":BenchRun.Endings.Withdrawn(Of(n[0]).GetComponent<KSelectable>());Destroy(Of(n[0]));break;
            case "chore":
                var part=Of(n[0]).parts.First(c=>c.GetType().Name==n[1]);
                BenchRun.Endings.Concluded(Typed(part),n[2]=="done");
                Errand(part,true);
                break;
            case "lift":var item=Of(n[0]);if(n.Length>1){var hands=new GameObject{prefab=true};hands.Add(new Storage());item.transform.parent=hands.Add(new Transform());}else item.GetComponent<Pickupable>().storage=item.GetComponent<Pickupable>();item.GetComponent<Clearable>().CancelClearing();break;
            case "unmarked":Of(n[0]).GetComponent<Clearable>().CancelClearing();break;
            case "absorb":var other=Of(n[1]);BenchRun.Endings.Merged(Of(n[0]).GetComponent<Clearable>(),other.GetComponent<Pickupable>());Destroy(other);break;
            case "arrives":var load=Of(n[0]);load.cell=load.GetComponent<Movable>().StorageProxy.gameObject.cell;load.footprint=new[]{load.cell};load.GetComponent<Movable>().ClearMove();break;
            case "stray":Of(n[0]).GetComponent<Movable>().ClearMove();break;
            case "slain":Of(n[0]).GetComponent<KPrefabID>().tags.Add("Dead");Of(n[0]).GetComponent<FactionAlignment>().asked=false;break;
            case "let":Of(n[0]).GetComponent<FactionAlignment>().asked=false;break;
            case "study":var before=BenchRun.Endings.Studied(Research.Instance);Research.Instance.Finish();BenchRun.Endings.Studied(before);break;
            case "dies":
                var who=Of(n[0]);who.GetComponent<KPrefabID>().tags.Add("Dead");
                if(n.Length>1)who.machines.Add(new DeathMonitor.Instance{death=new Death{Name=n[1]}});
                BenchRun.Endings.Died(who.GetComponent<MinionIdentity>());
                Components.LiveMinionIdentities.Items.Remove(who.GetComponent<MinionIdentity>());
                break;
            case "alarm":Build("LogicAlarm",n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),1,1,false,null).Add(new LogicAlarm{notificationName=n[0],pauseOnNotify=n.Contains("pause"),zoomOnNotify=n.Contains("zoom")});break;
            case "works":BenchRun.Endings.Worked(Of(n[0]).parts.OfType<Workable>().First());break;
            default:return false;
        }
        return true;
    }
}
