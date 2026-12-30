using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using UnityEngine;

// The Priorities screen for get_chore_priorities and set_chore_priority, without opening it: who has a row there, its columns in their order, and the levels, as
// TableScreen.RefreshRows, JobsTableScreen.OnActivate and JobsTableScreen.UpdateWidget have them, which contract.ps1 checks. Everything takes one frame.
//
// A level is what the player chose, from 0 (not allowed) to 5. A trait that rules out a kind of errand is something else: the screen shows no level there, and
// takes none. The screen also lists duplicants who are inside something, such as a rocket capsule, and lets nobody change those. Its row for new duplicants is
// not one of a duplicant, so it is left out, and so is the setting for proximity.
namespace BenchRun {
    internal sealed class ChoreReader {
        internal sealed class Row {public GameObject Go;public string Key,Name;public IPersonalPriorityManager Levels;public bool Stored;}
        readonly SkillReader people;
        public ChoreReader(SkillReader finder){people=finder;}

        // The columns. The screen also sorts them, but throws that away, and shows them in the order of the game's list.
        internal static ChoreGroup[] Columns(){return Db.Get().ChoreGroups.resources.Where(g=>g.userPrioritizable).ToArray();}
        internal static string Name(ChoreGroup g){return MapReader.Label(g.Name);}
        internal static List<Row> Rows(){
            var rows=new List<Row>();
            foreach(MinionIdentity who in Components.LiveMinionIdentities.Items)
                if(who)rows.Add(new Row{Go=who.gameObject,Key=MapReader.Key(who.gameObject),Name=MapReader.Label(who.GetProperName()),Levels=who.GetComponent<ChoreConsumer>()});
            foreach(MinionStorage store in Components.MinionStorages.Items)foreach(var info in store.GetStoredMinionInfo()){
                var who=info.serializedMinion==null?null:info.serializedMinion.Get<StoredMinionIdentity>();
                if(who)rows.Add(new Row{Go=who.gameObject,Key=MapReader.Key(who.gameObject),Name=MapReader.Label(who.GetProperName()),Levels=who,Stored=true});
            }
            return rows;
        }
        // Null if a trait rules it out, whatever level is kept behind that.
        internal static int? Level(Row row,ChoreGroup g){return row.Levels.IsChoreGroupDisabled(g)?(int?)null:Mathf.Clamp(row.Levels.GetPersonalPriority(g),0,5);}
        // Why nobody with a row has such a key
        internal Dictionary<string,string> Missing(IEnumerable<string> keys){
            var left=keys.ToArray();
            if(left.Length==0)return new Dictionary<string,string>();
            var found=people.Find(left);
            return left.ToDictionary(k=>k,k=>found.ContainsKey(k) && !found[k].Go.GetComponent<MinionIdentity>()?"not_duplicant":"object_unavailable");
        }

        // <session>|get_chore_priorities|<all, none or key,key...>. The rows are in the order in which the screen adds them.
        public string Read(string[] q){
            var asked=Keys(q[2]);
            var columns=Columns();
            var rows=Rows().Where(r=>q[2]=="all" || asked.Contains(r.Key)).ToArray();
            var errors=Missing(asked.Except(rows.Select(r=>r.Key))).Select(e=>new[]{e.Key,e.Value});
            return JsonConvert.SerializeObject(new{categories=columns.Select(Name),rows=rows.Select(r=>new{key=r.Key,name=r.Name,levels=columns.Select(g=>Level(r,g))}),errors});
        }
        internal static string[] Keys(string s){return s=="all" || s=="none"?new string[0]:s.Split(',').Distinct().ToArray();}
    }

    // set_chore_priority, and the only place where the level of a duplicant changes. It calls what a click on the screen calls.
    internal static class ChoreOrder {
        static string Plain(string s){return new string(s.Where(c=>!Char.IsWhiteSpace(c)).ToArray()).ToUpperInvariant();}

        // <session>|set_chore_priority|<none or key,key...>|<name as base64url of UTF-8>=<0 to 5>,...
        public static string Give(ChoreReader reader,string[] q){
            var columns=ChoreReader.Columns();
            var wanted=new Dictionary<ChoreGroup,int>();
            var unknown=new List<string>();
            foreach(string one in q[3].Split(',')){
                var p=one.Split('=');
                string name=Encoding.UTF8.GetString(Convert.FromBase64String(p[0].Replace('-','+').Replace('_','/')+new string('=',(4-p[0].Length%4)%4)));
                var group=columns.SingleOrDefault(g=>Plain(ChoreReader.Name(g))==Plain(name));
                if(group==null)unknown.Add(name);else wanted.Add(group,Int32.Parse(p[1]));
            }
            if(unknown.Count>0)return JsonConvert.SerializeObject(new{unknown,categories=columns.Select(ChoreReader.Name)});
            var asked=ChoreReader.Keys(q[2]);
            var rows=ChoreReader.Rows().ToDictionary(r=>r.Key);
            var missing=reader.Missing(asked.Where(k=>!rows.ContainsKey(k)));
            var errors=new List<string[]>();                            // [key, category or null, why]
            int changed=0,unchanged=0;
            foreach(string key in asked){
                ChoreReader.Row row;
                if(!rows.TryGetValue(key,out row)){errors.Add(new[]{key,null,missing[key]});continue;}
                if(row.Stored){errors.Add(new[]{key,null,"not_adjustable"});continue;}
                foreach(var group in columns.Where(wanted.ContainsKey)){
                    int? level=ChoreReader.Level(row,group);
                    if(level==null){errors.Add(new[]{key,ChoreReader.Name(group),"incapable"});continue;}
                    if(level==wanted[group]){unchanged++;continue;}
                    row.Levels.SetPersonalPriority(group,wanted[group]);
                    if(ChoreReader.Level(row,group)!=wanted[group])throw new InvalidOperationException("the game did not take the level");
                    changed++;
                }
            }
            return JsonConvert.SerializeObject(new{changed,unchanged,errors});
        }
    }
}
