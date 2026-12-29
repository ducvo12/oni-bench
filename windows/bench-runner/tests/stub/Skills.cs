// Stand-ins for test_skills.py: the skill tree and what a duplicant has learned, as traced in the installed game (game/contract.ps1).
using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;

public sealed class SkillPerk {public string Id,Name;public bool alwaysShowPerkName,dlc;public string buildings;}
public sealed class SkillPerks {
    public SkillPerk CanDigVeryFirm=new SkillPerk{Id="Hard Digging"},CanDigNearlyImpenetrable=new SkillPerk{Id="Superhard Digging"},CanDigSuperDuperHard=new SkillPerk{Id="Super-Duperhard Digging"},
        CanDigRadioactiveMaterials=new SkillPerk{Id="Hazmat Digging"};
}
namespace Database {
    public sealed class SkillGroup {public string Id,Name,choreGroupID;}
    public sealed class Skill {
        public string Id,Name,skillGroup,requiredDuplicantModel;
        public int tier;
        public bool deprecated,dlc;
        public List<SkillPerk> perks=new List<SkillPerk>();
        public List<string> priorSkills=new List<string>();
        public int GetMoraleExpectation(){return tier+1;}
    }
    public sealed class Personalities {public Personality Get(HashedString id){return new Personality{model=id.ToString()=="Robot"?GameTags.Minions.Models.Bionic:GameTags.Minions.Models.Standard};}}
}
public sealed class Personality {public Tag model;}
public sealed partial class Db {
    public ResourceSet<Database.Skill> Skills=new ResourceSet<Database.Skill>();
    public ResourceSet<Database.SkillGroup> SkillGroups=new ResourceSet<Database.SkillGroup>();
    public Database.Personalities Personalities=new Database.Personalities();
}
public static partial class GameUtil {
    public static string NamesOfBuildingsRequiringSkillPerk(string perk){return Db.Get().Skills.resources.SelectMany(s=>s.perks).First(p=>p.Id==perk).buildings;}
}
namespace STRINGS {public static partial class UI {public static class SKILLS_SCREEN {public static class ASSIGNMENT_REQUIREMENTS {public static class MASTERY {
    public static string PREVENTED_BY_TRAIT="This Duplicant possesses the <b>{0}</b> Trait\nand cannot learn this Skill",REQUIRES_PREVIOUS_SKILLS="    \u2022 Previous <b>Skills</b> needed",
        REQUIRES_MORE_SKILL_POINTS="Not enough Skill Points\n";
}}}}}
public sealed class MinionResume:KMonoBehaviour {
    public enum SkillMasteryConditions {SkillAptitude,StressWarning,UnableToLearn,NeedsSkillPoints,MissingPreviousSkill}
    public int AvailableSkillpoints=2;public Dictionary<string,bool> MasteryBySkillID=new Dictionary<string,bool>{{"Mining1",true},{"Mining2",false}};
    public Dictionary<HashedString,float> AptitudeBySkillGroup=new Dictionary<HashedString,float>();
    public readonly List<string> granted=new List<string>();
    public bool HasMasteredSkill(string id){bool has;return MasteryBySkillID.TryGetValue(id,out has) && has;}
    public bool HasBeenGrantedSkill(Database.Skill s){return granted.Contains(s.Id);}
    public bool HasSkillAptitude(Database.Skill s){float how;return AptitudeBySkillGroup.TryGetValue(new HashedString(s.skillGroup),out how) && how>0;}
    AttributeInstance Sum(Klei.AI.Attribute a){return a.Lookup(gameObject);}
    public SkillMasteryConditions[] GetSkillMasteryConditions(string id){
        var s=Db.Get().Skills.Get(id);var all=new List<SkillMasteryConditions>();Trait trait;
        if(HasSkillAptitude(s))all.Add(SkillMasteryConditions.SkillAptitude);
        if(Sum(Db.Get().Attributes.QualityOfLifeExpectation).total+s.GetMoraleExpectation()>Sum(Db.Get().Attributes.QualityOfLife).total)all.Add(SkillMasteryConditions.StressWarning);
        if(GetComponent<Traits>().IsChoreGroupDisabled(new HashedString(Db.Get().SkillGroups.Get(s.skillGroup).choreGroupID),out trait))all.Add(SkillMasteryConditions.UnableToLearn);
        if(AvailableSkillpoints<1)all.Add(SkillMasteryConditions.NeedsSkillPoints);
        if(!s.priorSkills.All(HasMasteredSkill))all.Add(SkillMasteryConditions.MissingPreviousSkill);
        return all.ToArray();
    }
    public bool CanMasterSkill(SkillMasteryConditions[] all){return !all.Any(c=>c>=SkillMasteryConditions.UnableToLearn);}
    public void MasterSkill(string id){
        Did.It("MasterSkill "+id);
        MasteryBySkillID[id]=true;AvailableSkillpoints--;
        Sum(Db.Get().Attributes.QualityOfLifeExpectation).total+=Db.Get().Skills.Get(id).GetMoraleExpectation();
    }
}
public static partial class Program {
    // perks: <name>[@<buildings with ; between>][!], where ! shows the name also with buildings
    static Database.Skill Teach(string id,string name,string group,int tier,string prior,params string[] perks){
        var s=new Database.Skill{Id=id,Name="<link=\"X\">"+name+"</link>",skillGroup=group,tier=tier};
        s.priorSkills.AddRange(prior.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries));
        foreach(var p in perks){
            var n=p.TrimEnd('!').Split('@');
            s.perks.Add(new SkillPerk{Id=id+n[0],Name=n[0],buildings=n.Length>1?String.Join("\n",n[1].Split(';').Select(b=>"<link=\"X\">    \u2022 "+b+"</link>").ToArray()):null,alwaysShowPerkName=p.EndsWith("!")});
        }
        return Db.Get().Skills.all[id]=s;
    }
    // Digging in a line, a second skill on its first tier, and Mechatronics, which needs skills of two groups. What the screen does not show: a skill that was taken out,
    // one of another DLC and one of the Bionic Duplicants, which share a name or a group with the others.
    static void Skills(){
        var db=Db.Get();
        db.Skills.all.Clear();db.SkillGroups.all.Clear();
        foreach(var g in new[]{"Mining:Digging:Dig","Technicals:Operating:MachineOperating","Art:Decorating:Art","Suits:Suit Wearing:"}){
            var n=g.Split(':');
            db.SkillGroups.all[n[0]]=new Database.SkillGroup{Id=n[0],Name="<b>"+n[1]+"</b>",choreGroupID=n[2]==""?null:n[2]};
        }
        Teach("Mining3","Super-Duperhard Digging","Mining",2,"Mining2","+2 Excavation");
        Teach("Mining1","Hard Digging","Mining",0,"","+2 Excavation","Granite Mining");
        Teach("Mining2","Superhard Digging","Mining",1,"Mining1","+2 Excavation","Obsidian Mining").perks.Add(new SkillPerk{Id="x",Name="Elsewhere",dlc=true});
        Teach("Secret1","Hard Digging","Mining",0,"","Old").deprecated=true;
        Teach("Secret2","Space Digging","Mining",0,"","New").dlc=true;
        Teach("Secret3","Bionic Digging","Mining",0,"","Chip").requiredDuplicantModel="Bionic";
        Teach("Technicals1","Improved Tinkering","Technicals",0,"","+2 Machinery");
        Teach("Mechatronics","Mechatronics Engineering","Technicals",2,"Technicals1 Mining2","Conveyors@Conveyor Loader;Auto-Sweeper","Repairs@Remote Worker Dock!").requiredDuplicantModel="Standard";
        Teach("Arting1","Art Fundamentals","Art",0,"","Can paint@Blank Canvas");
        Teach("Suits1","Suit Sustainability Training","Suits",1,"","Suit <b>Durability</b>");
        foreach(var who in Components.LiveMinionIdentities.Items.Select(m=>m.gameObject)){
            if(!who.GetComponent<Traits>())who.Add(new Traits());
            if(!who.GetComponent<MinionResume>())who.Add(new MinionResume{AvailableSkillpoints=0,MasteryBySkillID=new Dictionary<string,bool>()});
            var v=who.GetComponent<Vitals>();
            if(!v.sums.ContainsKey(db.Attributes.QualityOfLifeExpectation))v.Is(db.Attributes.QualityOfLifeExpectation,0);
            if(!v.sums.ContainsKey(db.Attributes.QualityOfLife))v.Is(db.Attributes.QualityOfLife,v.morale);
        }
    }
    static string Skilled(string name){return Db.Get().Skills.all.Values.First(s=>s.Name.Contains(">"+name+"<")).Id;}
    static BenchRun.SkillReader skilled;
    // skills=on makes the tree, and everyone alive can learn. unspent=<name>,<points>. mastered=<name>,<skill>. granted=<name>,<skill>. likes=<name>,<group ID>. trait=<name>,<trait>,<chore group>.
    // expects=<name>,<morale>. bionic=<name>. dead=<name>, who is still there. get_skills|<keys> and learn_skill|<key>|<name> are calls.
    static bool Learned(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("get_skills|") || q.StartsWith("learn_skill|")){
            skilled=skilled??new BenchRun.SkillReader(worlds,reader);
            Watch.On=true;
            string text=q[0]=='g'?skilled.Read(("s|"+q).Split('|')):BenchRun.SkillOrder.Give(skilled,("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        if(p[0]=="skills"){Skills();return true;}
        if(!new[]{"unspent","mastered","granted","likes","trait","expects","bionic","dead"}.Contains(p[0]))return false;
        var n=p[1].Split(',');
        var go=Of(n[0]);var resume=go.GetComponent<MinionResume>();
        switch(p[0]){
            case "unspent":resume.AvailableSkillpoints=Int32.Parse(n[1]);break;
            case "granted":resume.granted.Add(Skilled(n[1]));resume.MasteryBySkillID[Skilled(n[1])]=true;break;
            case "mastered":resume.MasteryBySkillID[Skilled(n[1])]=true;break;
            case "likes":resume.AptitudeBySkillGroup[new HashedString(n[1])]=1;break;
            case "trait":go.GetComponent<Traits>().TraitList.Add(new Trait{Name="<b>"+n[1]+"</b>",no=n[2]});break;
            case "expects":go.GetComponent<Vitals>().Is(Db.Get().Attributes.QualityOfLifeExpectation,F(n[1]));break;
            case "bionic":go.GetComponent<MinionIdentity>().personalityResourceId=new HashedString("Robot");break;
            case "dead":Components.LiveMinionIdentities.Items.Remove(go.GetComponent<MinionIdentity>());break;
        }
        return true;
    }
}
