using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;

// Private, one-frame reading for get_research: the technologies of the research screen with their points, and the queue. It is the same for every world,
// and the screen shows all of it from the start. Nothing is opened or changed. contract.ps1 checks the installed game for where the numbers come from.
namespace BenchRun {
    internal sealed class ResearchReader {
        internal static string Name(Tech tech){return MapReader.Clean(tech.Name);}

        // <session>|get_research|all
        public string Read(){
            var research=Research.Instance;
            var active=research.GetActiveResearch();
            var queue=research.GetResearchQueue().Select(t=>t.tech).ToList();             // in the order of the work, the active one first
            if(active!=null && !queue.Contains(active.tech))queue.Insert(0,active.tech);
            string missing=active==null?null:research.GetMissingResearchBuildingName();    // the game's method needs an active one
            return JsonConvert.SerializeObject(new{current=active==null?null:Name(active.tech),queue=queue.Select(Name),
                missing=String.IsNullOrEmpty(missing)?null:MapReader.Clean(missing),technologies=Tree().Select(One)});
        }
        // Branch by branch from the top of the screen, and from left to right in each. The game itself sorts its own list differently from time to time.
        static IEnumerable<Tech> Tree(){
            var titles=Db.Get().TechTreeTitles;
            return Db.Get().Techs.resources.OrderByDescending(t=>titles.Get(t.category).center.y).ThenBy(t=>t.tier).ThenByDescending(t=>t.center.y).ThenBy(t=>Name(t),StringComparer.Ordinal);
        }
        // points: by the game's type of research, [required, completed] as the screen shows them, without the types that the technology does not need.
        static object One(Tech tech){
            var got=Research.Instance.Get(tech);                                           // null before the game needed a record of it
            bool done=tech.IsComplete();
            var points=new Dictionary<string,float[]>();
            foreach(var cost in tech.costsByResearchTypeID){
                if(cost.Value<=0)continue;
                float have=0;
                if(done)have=cost.Value;
                else if(got!=null)got.progressInventory.PointsByTypeID.TryGetValue(cost.Key,out have);
                points.Add(cost.Key,new[]{cost.Value,have});
            }
            return new{name=Name(tech),category=MapReader.Clean(Db.Get().TechTreeTitles.Get(tech.category).Name),tech.tier,state=done?"completed":tech.ArePrerequisitesComplete()?"open":"locked",
                requires=tech.requiredTech.Select(Name),unlocks=tech.unlockedItems.Where(i=>Game.IsCorrectDlcActiveForCurrentSave(i)).Select(i=>MapReader.Clean(i.Name)),points};
        }
    }

    // set_research, and the only place that changes the research. It calls what a click on a technology calls: the screen drops the marks of the old queue,
    // if it was ever opened, and the game makes the new queue with the prerequisites.
    internal static class ResearchOrder {
        static readonly FieldInfo screen=Field(typeof(ManagementMenu),"researchScreen"),entries=Field(typeof(ResearchScreen),"entryMap");
        static FieldInfo Field(Type t,string name){
            var f=t.GetField(name,BindingFlags.Instance|BindingFlags.NonPublic);
            if(f==null)throw new MissingFieldException(t.Name,name);
            return f;
        }
        static string Plain(string s){return Regex.Replace(s,@"\s","").ToUpperInvariant();}

        // <session>|set_research|<name as base64url of UTF-8>. accepted: null when no technology has this name
        public static string Give(string[] q){
            string name=Plain(Encoding.UTF8.GetString(Convert.FromBase64String(q[2].Replace('-','+').Replace('_','/')+new string('=',(4-q[2].Length%4)%4))));
            var tech=Db.Get().Techs.resources.SingleOrDefault(t=>Plain(ResearchReader.Name(t))==name);
            bool? accepted=tech==null?(bool?)null:!tech.IsComplete();
            if(accepted==true){
                var shown=ManagementMenu.Instance?(ResearchScreen)screen.GetValue(ManagementMenu.Instance):null;
                if(shown && entries.GetValue(shown)!=null)shown.CancelResearch();
                Research.Instance.SetActiveResearch(tech,true);
            }
            return JsonConvert.SerializeObject(new{accepted});
        }
    }
}
