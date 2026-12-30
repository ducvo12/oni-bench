// Stand-ins for test_schedules.py, and for what the other tools show of a schedule: ScheduleManager, Schedule and the Schedule screen as traced in the installed game
// (game/contract.ps1). The screen exists while it is closed. It keeps the rows that it was built with, and fails like the game's if a schedule has fewer when it changes.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed class ScheduleGroup {public string Id,Name;public int defaultSegments;}
namespace Database {
    public sealed class ScheduleGroups {
        public ScheduleGroup Hygene=One("Hygene","Bathtime",1),Worktime=One("Worktime","Work",18),Recreation=One("Recreation","Downtime",2),Sleep=One("Sleep","Bedtime",3);
        public List<ScheduleGroup> allGroups;
        public ScheduleGroups(){allGroups=new List<ScheduleGroup>{Hygene,Worktime,Recreation,Sleep};}
        static ScheduleGroup One(string id,string name,int n){return new ScheduleGroup{Id=id,Name="<link=\"X\">"+name+"</link>",defaultSegments=n};}
    }
}
public sealed partial class Db {public Database.ScheduleGroups ScheduleGroups=new Database.ScheduleGroups();}
public static class Localization {public static string FilterDirtyWords(string s){return s.Replace("darn","****");}}
public sealed class ScheduleBlock {
    public string name,GroupId;
    public ScheduleBlock(string n,string g){name=n;GroupId=g;}
}
public sealed class Schedulable:KMonoBehaviour {public Schedule GetSchedule(){return ScheduleManager.Instance.GetSchedule(this)??ScheduleManager.Instance.GetSchedules()[0];}}
public sealed class Schedule {
    List<ScheduleBlock> blocks=new List<ScheduleBlock>();
    readonly List<Ref<Schedulable>> assigned=new List<Ref<Schedulable>>();
    public string name;
    public bool alarmActivated;
    public Action<Schedule> onChanged;
    public int ProgressTimetableIdx {get;set;}
    public Schedule(string n,bool alarm){name=n;alarmActivated=alarm;foreach(var g in Db.Get().ScheduleGroups.allGroups)for(int i=0;i<g.defaultSegments;i++)blocks.Add(new ScheduleBlock(g.Name,g.Id));}
    public ScheduleBlock GetCurrentScheduleBlock(){return blocks[ScheduleManager.GetCurrentHour()+24*ProgressTimetableIdx];}
    public List<ScheduleBlock> GetBlocks(){return blocks;}
    public List<Ref<Schedulable>> GetAssigned(){return assigned;}
    public void SetBlockGroup(int i,ScheduleGroup g){
        Program.Jam();
        if(i<0 || i>=blocks.Count)return;
        if(blocks[i].GroupId==g.Id)throw new InvalidOperationException("the screen paints no block twice");
        Did.It("paint "+name+" "+i+" "+g.Id);
        if(!Program.Stubborn)blocks[i]=new ScheduleBlock(g.Name,g.Id);
        Changed();
    }
    public void AddTimetable(List<ScheduleBlock> more){Program.Jam();if(more.Count%24!=0)throw new InvalidOperationException("no whole row");Did.It("rows "+name+" +"+more.Count/24);blocks.AddRange(more);}
    public bool IsAssigned(Schedulable who){return assigned.Any(r=>r.Get()==who);}
    public void Assign(Schedulable who){Program.Jam();Did.It("assign "+Program.Name(who)+" "+name);if(!IsAssigned(who) && !Program.Stubborn)assigned.Add(new Ref<Schedulable>{it=who});Changed();}
    public void Unassign(Schedulable who){Did.It("unassign "+Program.Name(who)+" "+name);assigned.RemoveAll(r=>r.Get()==who);Changed();}
    void Changed(){if(onChanged!=null)onChanged(this);}
}
public sealed class ScheduleManager {
    static readonly Dictionary<Schedule,string> shown=new Dictionary<Schedule,string>();
    public static readonly ScheduleManager Instance=new ScheduleManager();
    readonly List<Schedule> schedules=new List<Schedule>();
    Action<List<Schedule>> onSchedulesChanged;
    ScheduleManager(){
        schedules.Add(new Schedule("Default",true));
        schedules.Add(Program.Planned("Night Shift","SSSSSSWWWWWWWWWWWWWWWDDB",false));
        onSchedulesChanged=Screen;
        Screen(schedules);
    }
    // ScheduleScreen.OnSchedulesChanged and ScheduleScreenEntry.OnScheduleChanged
    static string Look(Schedule s){return s.name+" "+s.alarmActivated+" "+s.GetBlocks().Count;}
    static void Screen(List<Schedule> all){
        shown.Clear();
        foreach(var s in all){int rows=s.GetBlocks().Count;shown[s]=Look(s);s.onChanged=x=>{for(int i=0;i<rows;i++)x.GetBlocks()[i].GetType();};}
    }
    public static bool Stale{get{return shown.Count!=Instance.schedules.Count || shown.Any(e=>e.Value!=Look(e.Key));}}
    public List<Schedule> GetSchedules(){return schedules;}
    public Schedule GetSchedule(Schedulable who){return schedules.FirstOrDefault(s=>s.IsAssigned(who));}
    public static int GetCurrentHour(){return Math.Min((int)(GameClock.Instance.seconds/600*24),23);}
    public void AddDefaultSchedule(bool alarm,bool standard){
        Program.Jam();
        Did.It("create");
        schedules.Add(new Schedule(standard?"Default Standard Schedule":"New Schedule",alarm));
        onSchedulesChanged(schedules);
    }
    public void DeleteSchedule(Schedule s){
        Program.Jam();
        if(schedules.Count==1)throw new InvalidOperationException("the game does nothing here");
        Did.It("delete "+s.name);
        if(Program.Stubborn)return;
        schedules.Remove(s);
        foreach(var r in s.GetAssigned())schedules[0].Assign(r.Get());
        onSchedulesChanged(schedules);
    }
}

// Steps for test_schedules.py. capsule, dead and jams are those of the other tools:
//   planned=<name of a schedule>              everybody without a schedule is in this one, also those in a capsule
//   shifts=<name>,<blocks>,<current row>,<1 or 0>
//   hour=<0 to 23>
//   gone=<name>                               the object of a duplicant is destroyed, and the schedule still has the reference
//   only=<name>                               the other schedules are deleted
//   stubborn=on                               the game does not do what it is told
// After each answer the screen must show what is so.
public static partial class Program {
    public static bool Stubborn;
    static BenchRun.ScheduleReader schedules;
    static BenchRun.ChoreReader followers;
    public static string Name(Component c){return c.gameObject.parts.OfType<KSelectable>().First().shown;}
    public static Schedule Planned(string name,string blocks,bool alarm){
        var s=new Schedule(name,alarm);
        s.GetBlocks().Clear();
        s.GetBlocks().AddRange(blocks.Select(c=>Db.Get().ScheduleGroups.allGroups["BWDS".IndexOf(c)]).Select(g=>new ScheduleBlock(g.Name,g.Id)));
        return s;
    }
    static bool Scheduled(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        var all=ScheduleManager.Instance.GetSchedules();
        if(q=="get_schedules|all" || q.StartsWith("set_schedule|")){
            schedules=schedules??new BenchRun.ScheduleReader();
            followers=followers??new BenchRun.ChoreReader(new BenchRun.SkillReader(worlds,reader));
            string text;
            Watch.On=true;Watch.Listed=new[]{"KSelectable","ChoreConsumer","Schedulable"};
            try{
                text=q[0]=='g'?schedules.Read():BenchRun.ScheduleOrder.Give(followers,("s|"+q).Split('|'));
                if(ScheduleManager.Stale)throw new InvalidOperationException("the screen is stale");
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message});}
            Watch.On=false;Watch.Listed=new string[0];
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "planned":
                var into=all.First(s=>s.name==n[0]);
                foreach(var who in Components.LiveMinionIdentities.Items.Select(m=>m.gameObject).Concat(Components.MinionStorages.Items.SelectMany(m=>m.all).Where(i=>i.serializedMinion!=null).Select(i=>i.serializedMinion.it.gameObject)).ToArray()){
                    var plan=who.parts.OfType<Schedulable>().FirstOrDefault()??who.Add(new Schedulable());
                    if(ScheduleManager.Instance.GetSchedule(plan)==null)into.GetAssigned().Add(new Ref<Schedulable>{it=plan});
                }
                break;
            case "shifts":all.Add(Planned(n[0],n[1],n[3]=="1"));all[all.Count-1].ProgressTimetableIdx=Int32.Parse(n[2]);Told();break;
            case "hour":GameClock.Instance.seconds=(Int32.Parse(n[0])+.5f)*25;break;
            case "gone":var lost=Of(n[0]);Components.LiveMinionIdentities.Items.Remove(lost.GetComponent<MinionIdentity>());foreach(var c in lost.parts)c.destroyed=true;lost.destroyed=true;break;
            case "only":all.RemoveAll(s=>s.name!=n[0]);Told();break;
            case "stubborn":Stubborn=true;break;
            default:return false;
        }
        return true;
    }
    static void Told(){
        var f=typeof(ScheduleManager).GetField("onSchedulesChanged",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
        ((Action<List<Schedule>>)f.GetValue(ScheduleManager.Instance))(ScheduleManager.Instance.GetSchedules());
    }
}
