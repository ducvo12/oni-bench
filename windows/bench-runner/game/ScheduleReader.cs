using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using Newtonsoft.Json;

// The Schedule screen for get_schedules and set_schedule, without opening it, as ScheduleScreen and ScheduleScreenEntry have it, which contract.ps1 checks. Everything
// takes one frame.
//
// A schedule has one or more rows of 24 blocks, which the game calls timetables. It follows one row a cycle and then goes on to the next, each schedule at its own
// row. The block of the day is the same for all. A schedule is no object of the world, so its key has a number from Identity.cs and stays the same for whatever is
// changed in it. Everybody in a schedule has a place on the screen, also duplicants inside something, such as a rocket capsule, whom the player may move as well.
namespace BenchRun {
    internal sealed class ScheduleReader {
        internal const int Day=24;
        // The four activities that the screen can paint, in its order, each with its letter
        internal static KeyValuePair<char,ScheduleGroup>[] Activities(){
            var all=Db.Get().ScheduleGroups;
            return new[]{One('B',all.Hygene),One('W',all.Worktime),One('D',all.Recreation),One('S',all.Sleep)};
        }
        static KeyValuePair<char,ScheduleGroup> One(char letter,ScheduleGroup g){return new KeyValuePair<char,ScheduleGroup>(letter,g);}
        internal static string Key(Schedule s){return "o0:schedule:"+Identity.Of(s);}
        internal static string Blocks(Schedule s){
            var letters=Activities().ToDictionary(a=>a.Value.Id,a=>a.Key);
            return new string(s.GetBlocks().Select(b=>letters[b.GroupId]).ToArray());
        }
        internal static string[] Members(Schedule s){return s.GetAssigned().Select(r=>r.Get()).Where(p=>p).Select(p=>MapReader.Key(p.gameObject)).ToArray();}

        // <session>|get_schedules|all
        public string Read(){
            var schedules=ScheduleManager.Instance.GetSchedules().Select(s=>new{key=Key(s),name=MapReader.Label(s.name),blocks=Blocks(s),row=s.ProgressTimetableIdx,alarms=s.alarmActivated,members=Members(s)}).ToArray();
            return JsonConvert.SerializeObject(new{block=ScheduleManager.GetCurrentHour(),legend=Activities().Select(a=>new[]{a.Key.ToString(),MapReader.Label(a.Value.Name)}),schedules});
        }
    }

    // set_schedule, and the only place that changes a schedule or who follows it. The agent side has checked the request, so all of it is known to be possible here
    // except for what only the game knows.
    internal static class ScheduleOrder {
        static readonly FieldInfo listeners=typeof(ScheduleManager).GetField("onSchedulesChanged",BindingFlags.Instance|BindingFlags.NonPublic);
        const string Same="-";

        // <session>|set_schedule|create|<name>|<blocks>|<1 or 0>       name: base64url of UTF-8. A - for the name, the blocks or the alarms is what the game has
        // <session>|set_schedule|edit|<schedule>|<name>|<blocks>|<1 or 0>
        // <session>|set_schedule|assign|<schedule>|<none or duplicant,duplicant...>
        // <session>|set_schedule|delete|<schedule>
        public static string Give(ChoreReader people,string[] q){
            var all=ScheduleManager.Instance.GetSchedules();
            if(q[2]=="create"){
                int before=all.Count;
                ScheduleManager.Instance.AddDefaultSchedule(false,false);
                if(all.Count!=before+1)throw new InvalidOperationException("the game made no schedule");
                var made=all[before];
                Edit(made,q[3],q[4],q[5]);
                return JsonConvert.SerializeObject(new{schedule=ScheduleReader.Key(made)});
            }
            var it=all.FirstOrDefault(s=>ScheduleReader.Key(s)==q[3]);
            if(it==null)return JsonConvert.SerializeObject(new{error="object_unavailable"});
            if(q[2]=="edit"){
                int changed=Edit(it,q[4],q[5],q[6]);
                return JsonConvert.SerializeObject(new{changed,unchanged=q.Skip(4).Count(p=>p!=Same)-changed});
            }
            return q[2]=="assign"?Assign(people,it,ChoreReader.Keys(q[4])):Delete(it);
        }

        // How many of the settings changed
        static int Edit(Schedule s,string name,string blocks,string alarms){
            int changed=0;
            if(name!=Same){
                // as the title does it with what the player typed
                string wanted=Localization.FilterDirtyWords(Encoding.UTF8.GetString(Convert.FromBase64String(name.Replace('-','+').Replace('_','/')+new string('=',(4-name.Length%4)%4))));
                if(String.IsNullOrEmpty(wanted))throw new InvalidOperationException("the game takes no such name");
                if(s.name!=wanted){s.name=wanted;changed++;}
            }
            if(alarms!=Same && s.alarmActivated!=(alarms=="1")){s.alarmActivated=alarms=="1";changed++;}
            if(blocks!=Same && ScheduleReader.Blocks(s)!=blocks){
                if(blocks.Length==0 || blocks.Length%ScheduleReader.Day!=0)throw new InvalidOperationException("no whole rows");
                Paint(s,blocks);
                if(ScheduleReader.Blocks(s)!=blocks)throw new InvalidOperationException("the game did not take the blocks");
                changed++;
            }
            // The screen exists also while it is closed, and only builds its rows, titles and buttons again if it is told so.
            var told=(Action<List<Schedule>>)listeners.GetValue(ScheduleManager.Instance);
            if(changed>0 && told!=null)told(ScheduleManager.Instance.GetSchedules());
            return changed;
        }
        // The common part is painted first, while the screen still has the same rows. Then rows come or go at the end. The game deletes a row through its screen, which
        // does what is done here: the current row stays, or if it is gone becomes the last one.
        static void Paint(Schedule s,string wanted){
            var groups=ScheduleReader.Activities().ToDictionary(a=>a.Key,a=>a.Value);
            var blocks=s.GetBlocks();
            int both=Math.Min(blocks.Count,wanted.Length);
            for(int i=0;i<both;i++)if(blocks[i].GroupId!=groups[wanted[i]].Id)s.SetBlockGroup(i,groups[wanted[i]]);
            if(wanted.Length>both)s.AddTimetable(wanted.Skip(both).Select(c=>new ScheduleBlock(groups[c].Name,groups[c].Id)).ToList());
            else if(blocks.Count>both){
                blocks.RemoveRange(both,blocks.Count-both);
                s.ProgressTimetableIdx=Math.Min(s.ProgressTimetableIdx,both/ScheduleReader.Day-1);
            }
        }

        // What ScheduleMinionWidget.ChangeAssignment does
        static string Assign(ChoreReader people,Schedule to,string[] asked){
            var rows=ChoreReader.Rows().ToDictionary(r=>r.Key);
            var missing=people.Missing(asked.Where(k=>!rows.ContainsKey(k)));
            int changed=0,unchanged=0;
            foreach(string key in asked.Where(rows.ContainsKey)){
                var who=rows[key].Go.GetComponent<Schedulable>();
                var from=ScheduleManager.Instance.GetSchedule(who);
                if(from==to){unchanged++;continue;}
                if(from!=null)from.Unassign(who);
                to.Assign(who);
                if(ScheduleManager.Instance.GetSchedule(who)!=to)throw new InvalidOperationException("the game did not assign the duplicant");
                changed++;
            }
            return JsonConvert.SerializeObject(new{changed,unchanged,errors=asked.Where(missing.ContainsKey).Select(k=>new[]{k,missing[k]})});
        }
        // The game keeps the last schedule, and gives everybody in a deleted one to the first that is left.
        static string Delete(Schedule s){
            var all=ScheduleManager.Instance.GetSchedules();
            if(all.Count==1)return JsonConvert.SerializeObject(new{error="last_schedule"});
            var members=ScheduleReader.Members(s);
            ScheduleManager.Instance.DeleteSchedule(s);
            if(all.Contains(s) || members.Except(ScheduleReader.Members(all[0])).Any())throw new InvalidOperationException("the game did not delete the schedule");
            return JsonConvert.SerializeObject(new{deleted=true,to=ScheduleReader.Key(all[0]),members});
        }
    }
}
