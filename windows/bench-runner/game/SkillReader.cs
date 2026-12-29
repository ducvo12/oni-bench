using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Database;
using Klei.AI;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame reading for get_skills: the skill trees of single duplicants as the Skills screen shows them, without opening it. Nothing is changed.
// The duplicants are found by the rules of inspect_dupe. The texts and the order of the reasons are those of the screen, which contract.ps1 checks.
namespace BenchRun {
    internal sealed class SkillReader {
        readonly Worlds worlds;
        readonly MapReader maps;
        public SkillReader(Worlds shared,MapReader reader){worlds=shared;maps=reader;}

        // <session>|get_skills|<key>,<key>...
        public string Read(string[] q){
            var duplicants=new List<object>();
            var errors=new List<object>();
            var benefits=new Dictionary<string,string[]>();                             // the same for everybody
            var asked=q[2].Split(',').Distinct().ToArray();
            var found=Find(asked);
            foreach(string key in asked){
                MinionResume resume;
                string error=Why(found,key,out resume);
                if(error!=null){errors.Add(new{key,error});continue;}
                duplicants.Add(new{key,name=InspectReader.Called(resume.gameObject),points=resume.AvailableSkillpoints,morale=Sum(resume,Db.Get().Attributes.QualityOfLife),
                    required=Sum(resume,Db.Get().Attributes.QualityOfLifeExpectation),skills=Tree().Select(s=>One(resume,s,benefits)).ToArray()});
            }
            return JsonConvert.SerializeObject(new{duplicants,errors});
        }

        // ---- the duplicants
        internal Dictionary<string,Found> Find(string[] keys){
            var own=new HashSet<string>(keys.Select(k=>k.Split(':')[0]));
            var found=new Dictionary<string,Found>();
            foreach(var f in maps.Look(worlds.All().Values,go=>own.Contains(MapReader.Key(go)),null))found[f.Key]=f;
            return found;
        }
        // Why this is nobody whose skills can be shown or learned, or null. The screen has only the living. Bionic Duplicants are not in the design yet.
        internal static string Why(Dictionary<string,Found> found,string key,out MinionResume resume){
            Found f;
            resume=null;
            if(!found.TryGetValue(key,out f))return "object_unavailable";
            var who=f.Kind=="entity"?f.Go.GetComponent<MinionIdentity>():null;
            if(!who)return "not_duplicant";
            if(!Components.LiveMinionIdentities.Items.Contains(who))return "object_unavailable";
            if(Db.Get().Personalities.Get(who.personalityResourceId).model!=GameTags.Minions.Models.Standard)return "bionic_not_supported";
            resume=f.Go.GetComponent<MinionResume>();
            return resume?null:"object_unavailable";
        }
        static object Sum(MinionResume resume,Klei.AI.Attribute what){
            var a=what.Lookup(resume.gameObject);
            return a==null?null:(object)StatusReader.Whole(a.GetTotalDisplayValue());
        }

        // ---- the skills
        // What the screen has for a duplicant who is not bionic, group by group and by tier.
        internal static IEnumerable<Skill> Tree(){
            var db=Db.Get();
            return db.SkillGroups.resources.SelectMany(g=>db.Skills.resources.Where(s=>s.skillGroup==g.Id && !s.deprecated && Game.IsCorrectDlcActiveForCurrentSave(s)
                && (s.requiredDuplicantModel==null || new Tag(s.requiredDuplicantModel)==GameTags.Minions.Models.Standard)).OrderBy(s=>s.tier));
        }
        internal static string Name(Skill skill){return MapReader.Clean(skill.Name);}
        static object One(MinionResume resume,Skill skill,Dictionary<string,string[]> benefits){
            string[] gives;
            if(!benefits.TryGetValue(skill.Id,out gives))benefits[skill.Id]=gives=Benefits(skill).ToArray();
            bool has=resume.HasMasteredSkill(skill.Id),granted=has && resume.HasBeenGrantedSkill(skill);
            string code,reason;
            bool can=Can(resume,skill,out code,out reason);
            return new{skill=Name(skill),group=MapReader.Clean(Db.Get().SkillGroups.Get(skill.skillGroup).Name),skill.tier,prerequisites=skill.priorSkills.Select(id=>Db.Get().Skills.TryGet(id)).Where(s=>s!=null).Select(Name),
                benefits=gives,cost=granted?0:skill.GetMoraleExpectation(),interested=resume.HasSkillAptitude(skill),status=granted?"granted":has?"mastered":can?"available":"locked",reason=has?null:reason};
        }
        // As SkillWidget.SkillPerksString: the buildings that a skill is for, or what else it does.
        static IEnumerable<string> Benefits(Skill skill){
            foreach(var perk in skill.perks){
                if(!Game.IsCorrectDlcActiveForCurrentSave(perk))continue;
                string buildings=GameUtil.NamesOfBuildingsRequiringSkillPerk(perk.Id);
                if(perk.alwaysShowPerkName || buildings==null)foreach(string line in InspectReader.Lines(perk.Name))yield return line;
                foreach(string line in InspectReader.Lines(buildings))yield return line;
            }
        }
        // As the click and SkillWidget.DuplicantSkillString: whether the game lets this duplicant learn it now, and the one reason that the screen gives.
        internal static bool Can(MinionResume resume,Skill skill,out string code,out string reason){
            code=reason=null;
            var all=resume.GetSkillMasteryConditions(skill.Id);
            if(resume.CanMasterSkill(all))return true;
            string text=null;
            if(all.Contains(MinionResume.SkillMasteryConditions.UnableToLearn)){
                Trait trait;
                code="prevented_by_trait";
                resume.GetComponent<Traits>().IsChoreGroupDisabled(new HashedString(Db.Get().SkillGroups.Get(skill.skillGroup).choreGroupID),out trait);
                text=String.Format(STRINGS.UI.SKILLS_SCREEN.ASSIGNMENT_REQUIREMENTS.MASTERY.PREVENTED_BY_TRAIT,trait==null?"":trait.Name);
            }else if(all.Contains(MinionResume.SkillMasteryConditions.MissingPreviousSkill)){
                code="missing_prerequisite";text=STRINGS.UI.SKILLS_SCREEN.ASSIGNMENT_REQUIREMENTS.MASTERY.REQUIRES_PREVIOUS_SKILLS;
            }else if(all.Contains(MinionResume.SkillMasteryConditions.NeedsSkillPoints)){
                code="insufficient_points";text=STRINGS.UI.SKILLS_SCREEN.ASSIGNMENT_REQUIREMENTS.MASTERY.REQUIRES_MORE_SKILL_POINTS;
            }else code="skill_unavailable";
            reason=text==null?null:String.Join(" ",InspectReader.Lines(text));
            return false;
        }
    }

    // learn_skill, and the only place where a duplicant learns something. It checks and calls what a click on a skill does.
    internal static class SkillOrder {
        static string Plain(string s){return Regex.Replace(s,@"\s","").ToUpperInvariant();}

        // <session>|learn_skill|<key>|<name as base64url of UTF-8>
        public static string Give(SkillReader reader,string[] q){
            MinionResume resume;
            string code=SkillReader.Why(reader.Find(new[]{q[2]}),q[2],out resume),reason=null;
            if(code!=null)return No(code,null);
            string name=Plain(Encoding.UTF8.GetString(Convert.FromBase64String(q[3].Replace('-','+').Replace('_','/')+new string('=',(4-q[3].Length%4)%4))));
            var skill=SkillReader.Tree().SingleOrDefault(s=>Plain(SkillReader.Name(s))==name);
            if(skill==null)return No("invalid_skill",null);
            if(resume.HasMasteredSkill(skill.Id))return No("already_learned",null);
            if(!SkillReader.Can(resume,skill,out code,out reason))return No(code,reason);
            resume.MasterSkill(skill.Id);
            if(!resume.HasMasteredSkill(skill.Id))throw new InvalidOperationException("not learned");
            return JsonConvert.SerializeObject(new{accepted=true,points=resume.AvailableSkillpoints});
        }
        static string No(string error,string message){return JsonConvert.SerializeObject(new{error,message});}
    }
}
