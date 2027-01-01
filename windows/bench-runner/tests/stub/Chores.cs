// Stand-ins for test_chores.py: the columns and rows of the Priorities screen and what keeps the levels, as traced in the installed game (game/contract.ps1). The game
// keeps a level behind a trait that rules it out, takes any level there, and ignores a change for somebody who is stored.
using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;
using UnityEngine;

public sealed class ChoreGroup {public string Id,Name;public bool userPrioritizable;}
public interface IPersonalPriorityManager {int GetPersonalPriority(ChoreGroup g);void SetPersonalPriority(ChoreGroup g,int level);bool IsChoreGroupDisabled(ChoreGroup g);}
public sealed class ChoreConsumer:KMonoBehaviour,IPersonalPriorityManager {
    public readonly Dictionary<string,int> levels=new Dictionary<string,int>();
    public int GetPersonalPriority(ChoreGroup g){int n;return levels.TryGetValue(g.Id,out n)?n:3;}
    public void SetPersonalPriority(ChoreGroup g,int level){
        Program.Jam();
        if(IsChoreGroupDisabled(g) || level<0 || level>5 || !g.userPrioritizable)throw new InvalidOperationException("the caller did not look");
        Did.It("level "+gameObject.GetComponent<KSelectable>().shown+" "+g.Id+" "+level);
        if(!Program.Deaf)levels[g.Id]=level;
    }
    public bool IsChoreGroupDisabled(ChoreGroup g){Trait why;var t=GetComponent<Traits>();return t!=null && t.IsChoreGroupDisabled(new HashedString(g.Id),out why);}
}
public sealed class StoredMinionIdentity:KMonoBehaviour,IPersonalPriorityManager {
    public Ref<MinionAssignablesProxy> assignableProxy=new Ref<MinionAssignablesProxy>();public string storedName,no;public readonly Dictionary<string,int> levels=new Dictionary<string,int>();
    public string GetProperName(){return storedName;}
    public int GetPersonalPriority(ChoreGroup g){int n;return levels.TryGetValue(g.Id,out n)?n:0;}
    public void SetPersonalPriority(ChoreGroup g,int level){throw new InvalidOperationException("the game does nothing here");}
    public bool IsChoreGroupDisabled(ChoreGroup g){return g.Id==no;}
}
public sealed class MinionStorage:KMonoBehaviour {
    public struct Info {public KRef serializedMinion;}
    public sealed class KRef {public StoredMinionIdentity it;public T Get<T>() where T:class {return it as T;}}
    public List<Info> all=new List<Info>();
    public List<Info> GetStoredMinionInfo(){return all;}
}
public static partial class Components {public static readonly Cmps<MinionStorage> MinionStorages=new Cmps<MinionStorage>();}
public sealed partial class Db {public ChoreGroups ChoreGroups=new ChoreGroups();}
public sealed class ChoreGroups {
    public List<ChoreGroup> resources=("Combat:Attacking LifeSupport:Life_Support Toggle:Toggling MedicalAid:Doctoring Basekeeping:Tidying Cook:Cooking Art:Decorating Research:Researching MachineOperating:Operating "
        +"Farming:Farming Ranching:Ranching Build:Building Dig:Digging Hauling:Supplying Storage:Storing Recreation:Relaxing").Split(' ').Select(s=>s.Split(':'))
        .Select(n=>new ChoreGroup{Id=n[0],Name="<link=\"X\">"+n[1].Replace('_',' ')+"</link>",userPrioritizable=n[0]!="Recreation"}).ToList();
}

// Steps for test_chores.py. trait, dead and jams are those of the other tools:
//   crew=on                         everybody alive has levels and traits
//   level=<name>,<group ID>,<n>     the level that the game keeps
//   capsule=<name>[,<group ID>]     somebody inside a rocket, with a trait against that group
//   deaf=on                         the game does not take a level
public static partial class Program {
    public static bool Deaf;
    static BenchRun.ChoreReader chores;
    static bool Choosing(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("get_chore_priorities|") || q.StartsWith("set_chore_priority|")){
            chores=chores??new BenchRun.ChoreReader(new BenchRun.SkillReader(worlds,reader));
            string text;
            Watch.On=true;Watch.Listed=new[]{"KSelectable","ChoreConsumer","Traits"};
            try{text=q[0]=='g'?chores.Read(("s|"+q).Split('|')):BenchRun.ChoreOrder.Give(chores,("s|"+q).Split('|'));}
            catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message});}
            Watch.On=false;Watch.Listed=new string[0];
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "crew":foreach(var who in Components.LiveMinionIdentities.Items.Select(m=>m.gameObject)){if(!who.GetComponent<ChoreConsumer>())who.Add(new ChoreConsumer());if(!who.GetComponent<Traits>())who.Add(new Traits());}break;
            case "level":Of(n[0]).GetComponent<ChoreConsumer>().levels[n[1]]=Int32.Parse(n[2]);break;
            case "capsule":
                var inside=Thing("StoredMinion",n[0],0,59,Box(1,1)).Add(new StoredMinionIdentity{storedName=n[0],no=n.Length>1?n[1]:null});
                inside.levels["Dig"]=4;
                var store=new GameObject{prefab=true}.Add(new MinionStorage());
                store.all.Add(new MinionStorage.Info());
                store.all.Add(new MinionStorage.Info{serializedMinion=new MinionStorage.KRef{it=inside}});
                Components.MinionStorages.Items.Add(store);
                break;
            case "deaf":Deaf=true;break;
            default:return false;
        }
        return true;
    }
}
