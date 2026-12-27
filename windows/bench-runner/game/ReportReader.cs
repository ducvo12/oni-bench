using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Entry=ReportManager.ReportEntry;
using Kind=ReportManager.ReportType;

// Private, one-frame reading for get_reports: the Daily Reports screen, without opening it. No report is changed. Every cell is the text of the
// game's own formatter for that row, split into number and unit. contract.ps1 checks in the installed game that the screen works like this:
//   a line of the menu      Added is Positive, Removed is minus Negative, and Net is Net, each in the format of its row
//   the lines under it      the context entries, which the arrow in front of the line unfolds
//   a hover text            the notes above zero over Added, and below zero over Removed, there with their minus sign
namespace BenchRun {
    internal static class ReportReader {
        static readonly Dictionary<string,Kind> kinds=new Dictionary<string,Kind>{
            {"calorie_generation",Kind.CaloriesCreated},{"stress_change",Kind.StressDelta},{"disease_status",Kind.DiseaseStatus},{"attribute_increases",Kind.LevelUp},
            {"errands",Kind.ChoreStatus},{"domesticated_critters",Kind.DomesticatedCritters},{"wild_critters",Kind.WildCritters},{"rocket_missions_underway",Kind.RocketsInFlight},
            {"work_time",Kind.WorkTime},{"travel_time",Kind.TravelTime},{"personal_time",Kind.PersonalTime},{"idle_time",Kind.IdleTime},
            {"oxygen_generation",Kind.OxygenCreated},{"power_usage",Kind.EnergyCreated},{"power_wasted",Kind.EnergyWasted}};

        // <session>|get_reports|today, or <cycle>,<cycle>...|<metric>,<metric>...|<metrics to expand, or nothing>. Cycles without a report are left out.
        public static string Read(string[] q){
            var all=ReportManager.Instance;
            var chosen=q[2]=="today"?new[]{all.TodaysReport}:Names(q[2]).Select(n=>all.FindReport(Int32.Parse(n,CultureInfo.InvariantCulture))).Where(r=>r!=null).ToArray();
            var metrics=Names(q[3]);var expand=new HashSet<string>(Names(q[4]));
            return JsonConvert.SerializeObject(new{reports=chosen.Select(r=>new{cycle=r.day,rows=metrics.Select(m=>Row(m,r,all.ReportGroups[kinds[m]],expand.Contains(m))).ToArray()}).ToArray()});
        }
        static string[] Names(string list){return list.Split(new[]{','},StringSplitOptions.RemoveEmptyEntries);}

        static object Row(string metric,ReportManager.DailyReport report,ReportManager.ReportGroup look,bool expand){
            // Not DailyReport.GetEntry, which adds an entry that is missing. The screen shows a missing one as zeros.
            var e=report.reportEntries.FirstOrDefault(o=>o.reportType==kinds[metric]);
            var cells=e==null?new[]{Cell(look.formatfn(0)),Cell(look.formatfn(0)),Cell(look.formatfn(0))}:Cells(e,look);
            return new{metric,added=cells[0],removed=cells[1],net=cells[2],lines=e==null || !expand?new object[0]:Lines(e,look)};
        }
        // As ReportScreenEntryRow.SetLine. The time rows show a share per duplicant, and only in the menu itself.
        static object[][] Cells(Entry e,ReportManager.ReportGroup look){
            if(look.groupFormatfn==null || e.context!=null)return new[]{Cell(look.formatfn(e.Positive)),Cell(look.formatfn(-e.Negative)),Cell(look.formatfn(e.Net))};
            int under=e.contextEntries.Count,more=under>0?under:Notes(e,1,look).Count,less=under>0?under:Notes(e,-1,look).Count,both=under>0?under:more+less;
            return new[]{Cell(look.groupFormatfn(e.Positive,Math.Max(more,1))),Cell(look.groupFormatfn(-e.Negative,Math.Max(less,1))),Cell(look.groupFormatfn(e.Net,Math.Max(both,1)))};
        }
        // Rows of source, added, removed, net, under. First the lines that the arrow unfolds, then the hover texts of the line itself, then those of the unfolded lines.
        static object[] Lines(Entry e,ReportManager.ReportGroup look){
            var under=Enumerable.Range(0,e.contextEntries.Count).Select(i=>e.contextEntries[i]).ToArray();
            var rows=new List<object>();
            foreach(var u in under){var c=Cells(u,look);rows.Add(new object[]{MapReader.Clean(u.context),c[0],c[1],c[2],null});}
            // ReportScreenEntryRow.OnNoteTooltip shares the time out only where there is an arrow
            Func<float,string> share=look.formatfn.Invoke;
            if(look.groupFormatfn!=null && under.Length>0)share=v=>look.groupFormatfn(v,under.Length);
            Hover(rows,e,look,share,null);
            foreach(var u in under)Hover(rows,u,look,look.formatfn.Invoke,MapReader.Clean(u.context));
            return rows.ToArray();
        }
        static void Hover(List<object> rows,Entry e,ReportManager.ReportGroup look,Func<float,string> format,string under){
            foreach(var n in Notes(e,1,look))rows.Add(new object[]{MapReader.Clean(n.note),Cell(format(n.value)),null,null,under});
            foreach(var n in Notes(e,-1,look))rows.Add(new object[]{MapReader.Clean(n.note),null,Cell(format(n.value)),null,under});
        }
        static List<Entry.Note> Notes(Entry e,int sign,ReportManager.ReportGroup look){
            var notes=new List<Entry.Note>();
            e.CollectNotes(notes);
            notes=notes.Where(n=>sign>0?n.value>0:n.value<0).ToList();
            Entry.Sort(notes,sign>0?look.posNoteOrder:look.negNoteOrder);
            return notes;
        }

        // "-1,234.5 kg" as "-1234.5" and "kg", with every digit that is shown and no unit as null. The game formats with the language of the computer.
        static object[] Cell(string shown){
            var style=NumberFormatInfo.CurrentInfo;
            string text=MapReader.Clean(shown);
            var m=Regex.Match(text,"^(?:"+Regex.Escape(style.NegativeSign)+")?(?:[0-9]|"+Regex.Escape(style.NumberGroupSeparator)+"|"+Regex.Escape(style.NumberDecimalSeparator)+")+(?:E[-+]?[0-9]+)?");
            if(!m.Success)throw new FormatException("not a number: "+text);
            decimal value=Decimal.Parse(m.Value,NumberStyles.Float|NumberStyles.AllowThousands,style);
            if(value==0)value=Math.Abs(value);                                    // no minus zero
            string unit=text.Substring(m.Length).Trim();
            return new object[]{value.ToString(CultureInfo.InvariantCulture),unit==""?null:unit};
        }
    }
}
