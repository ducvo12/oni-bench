// Attended runner: one disposable copy of a save, a warm-up, then one session with the tools of a profile. See ../README.md.
// "check" reads files. "preflight" also looks at running processes and the approval. "attend" starts ONI through Steam.
// "attend rehearse" plays the profile's script. "attend trial" plays ../agent/contestant.py. Both use the same tools and limits.
// --config and --set choose the settings, see ../agent/config.py. Without them it is the five-cot run with baseline-v1.
// --operator <folder> is how the dashboard starts an attempt, see ../app/desk.py. Its approval covers one attempt and stands for the files that a person at the keyboard gives.
// An objective with an evaluation, such as First Night, ends with the first claim of ending.json. See Ending.cs. If the dashboard has started it, Watcher.cs takes pictures and saves.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Management;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using Bench;
using CotPilot;      // Facts

namespace BenchRun {
    static class Controller {
        static readonly string Here=AppDomain.CurrentDomain.BaseDirectory;
        static string At(string name){return Path.GetFullPath(Path.Combine(Here,name));}
        static readonly string Mods=Path.Combine(Outside.Klei,"mods"),Installed=Path.Combine(Mods,@"Local\BenchHeadless");
        static readonly string Staged=At("RunHelper.dll"),Helper=Path.Combine(Installed,"RunHelper.dll"),StopFile=Path.Combine(Outside.Pilot,"STOP");
        static string desk;                     // the folder of the attempt in the dashboard, or null for a run from the command line
        static string Receipt {get{return Path.Combine(desk??Outside.Pilot,"attempt.id");}}
        static bool Stopped {get{return File.Exists(StopFile) || desk!=null && File.Exists(Path.Combine(desk,"STOP"));}}

        static void Require(bool ok,string why){if(!ok)throw new InvalidOperationException(why);}
        static string Hash(string file){
            using(var h=SHA256.Create())using(var f=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite))return BitConverter.ToString(h.ComputeHash(f)).Replace("-","");
        }

        // ---- the chosen settings
        // What this build can do for a profile. A new call needs code here and in Host.cs, and then a new name for the set.
        const string Bridge="run-calls/1";
        const string Judging="+evaluate";          // after Reading, for an objective with an evaluation
        static readonly string[] Handled={"get_sandstone","get_cots","dig","build_cot","wait","submit"};
        const string Reading=Bridge+"+map+status+reports+resources+buildable+configure+inspect+orders+find+research+skills+printables+dig+build+cancel+deconstruct+priority+harvest+sweep+mop+chores+schedules+move+advance";
        const string Metric="(calorie_generation|stress_change|disease_status|attribute_increases|errands|domesticated_critters|wild_critters|rocket_missions_underway|work_time|travel_time|personal_time|idle_time|oxygen_generation|power_usage|power_wasted)";
        const string Point="(-1|[0-9]{1,7}),(-1|[0-9]{1,7})";
        const string Plan=@"[1-9][0-9]{0,3}\|[A-Za-z0-9_-]{1,2000}\|(-|[a-z0-9_]{1,30})\|[1-9!]\|(-|[A-Za-z0-9_-]{2,2000}(,[A-Za-z0-9_-]{2,2000}){0,9})\|";   // the choice in the construction menu
        const string Layer="(buildings|power_wires|liquid_pipes|gas_pipes|conveyors|automation|background)";
        const string Errands="(construction|digging|cleaning|duties)";
        const string Order="(build|dig|deconstruct|sweep|move_to|mop|harvest|uproot|wrangle|attack|disinfect|empty_pipe|configure)";
        const string Cycle="[1-9][0-9]{0,8}";
        const string Plans="o0:schedule:[1-9][0-9]{0,9}";                              // the key of a schedule
        const string Thing="o-?[0-9]{1,10}(g[0-9]{1,9})?(:[a-z0-9:]{0,24})?";      // the key of an object, or of an order on it
        const string Tile="-?[0-9]{1,8},-?[0-9]{1,8}",Filter="(environment|buildings|utilities|duplicants|critters|plants|debris|orders|room)";
        // Calls that the helper answers with a file of this name, and their exact form.
        static readonly Dictionary<string,string[]> Readings=new Dictionary<string,string[]>{
            {"get_map",new[]{"map.",@"\Aget_map\|[1-9][0-9]{0,3}\|(-?[0-9]{1,8}\|-?[0-9]{1,8}|~-?[0-9]{1,2}\|~-?[0-9]{1,2})\|([1-9]|[1-7][0-9]|80)\|([1-9]|[1-5][0-9]|60)\z"}},
            {"get_status",new[]{"colony.",@"\Aget_status\|(0|[1-9][0-9]{0,3})\|(time|population|worlds|duplicants|alerts|research|schedules|printing)(,(time|population|worlds|duplicants|alerts|research|schedules|printing))*\z"}},
            {"get_reports",new[]{"reports.",@"\Aget_reports\|(today|("+Cycle+"(,"+Cycle+@")*)?)\|"+Metric+"(,"+Metric+@")*\|("+Metric+"(,"+Metric+@")*)?\z"}},
            {"get_resources",new[]{"resources.",@"\Aget_resources\|[1-9][0-9]{0,3}\z"}},
            {"get_buildable",new[]{"buildable.",@"\Aget_buildable\|[1-9][0-9]{0,3}\|[0-2]\z"}},
            {"get_orders",new[]{"orders.",@"\Aget_orders\|[1-9][0-9]{0,3}\z"}},
            {"find",new[]{"find.",@"\Afind\|[1-9][0-9]{0,3}\|(element|debris|building|utility|plant|critter|geyser|feature|duplicant|stored)\z"}},
            {"get_research",new[]{"research.",@"\Aget_research\|all\z"}},
            {"set_research",new[]{"research.",@"\Aset_research\|[A-Za-z0-9_-]{1,2000}\z"}},
            {"get_skills",new[]{"skills.",@"\Aget_skills\|"+Thing+"(,"+Thing+@")*\z"}},
            {"learn_skill",new[]{"skills.",@"\Alearn_skill\|"+Thing+@"\|[A-Za-z0-9_-]{1,2000}\z"}},
            {"get_printables",new[]{"printables.",@"\Aget_printables\|all\z"}},
            {"choose_printable",new[]{"printables.",@"\Achoose_printable\|o0:offer:[0-9a-f]{8}:[1-9][0-9]{0,8}\|([1-9][0-9]{0,2}\|[1-9][0-9]{0,3}|reject\|0)\z"}},
            {"dig_area",new[]{"dig.",@"\Adig_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|[1-9!]\z"}},
            {"place",new[]{"place.",@"\Aplace\|"+Plan+Point+@"\z"}},
            {"drag",new[]{"place.",@"\Adrag\|"+Plan+Point+"(;"+Point+@")*\z"}},
            {"cancel_area",new[]{"cancel.",@"\Acancel_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|(-|"+Order+"(,"+Order+@")*)\z"}},
            {"deconstruct_area",new[]{"deconstruct.",@"\Adeconstruct_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|(-|"+Layer+"(,"+Layer+@")*)\|[1-9!]\z"}},
            {"deconstruct_ids",new[]{"deconstruct.",@"\Adeconstruct_ids\|"+Thing+"(;"+Thing+@")*\|[1-9!]\z"}},
            {"prioritize_area",new[]{"priority.",@"\Aprioritize_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|(-|"+Errands+"(,"+Errands+@")*)\|[1-9!]\z"}},
            {"prioritize_ids",new[]{"priority.",@"\Aprioritize_ids\|"+Thing+"(;"+Thing+@")*\|[1-9!]\z"}},
            {"harvest_area",new[]{"harvest.",@"\Aharvest_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|[01]\|[1-9!]\z"}},
            {"harvest_ids",new[]{"harvest.",@"\Aharvest_ids\|"+Thing+"(;"+Thing+@")*\|[01]\|[1-9!]\z"}},
            {"sweep_area",new[]{"sweep.",@"\Asweep_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|[1-9!]\z"}},
            {"sweep_ids",new[]{"sweep.",@"\Asweep_ids\|"+Thing+"(;"+Thing+@")*\|[1-9!]\z"}},
            {"move_dupes",new[]{"move.",@"\Amove_dupes\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){2}\|(none|"+Thing+"(;"+Thing+@")*)\z"}},
            {"move_debris",new[]{"move.",@"\Amove_debris\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){2}\|(none|"+Thing+"(;"+Thing+@")*)\|[1-9!]\z"}},
            {"mop_area",new[]{"mop.",@"\Amop_area\|[1-9][0-9]{0,3}(\|(-1|[0-9]{1,7})){4}\|[1-9!]\z"}},
            {"get_chore_priorities",new[]{"chores.",@"\Aget_chore_priorities\|(all|none|"+Thing+"(,"+Thing+@")*)\z"}},
            {"set_chore_priority",new[]{"chores.",@"\Aset_chore_priority\|(none|"+Thing+"(,"+Thing+@")*)\|[A-Za-z0-9_-]{1,2000}=[0-5](,[A-Za-z0-9_-]{1,2000}=[0-5])*\z"}},
            {"get_schedules",new[]{"schedules.",@"\Aget_schedules\|all\z"}},
            {"set_schedule",new[]{"schedules.",@"\Aset_schedule\|((create|edit\|"+Plans+@")\|(-|[A-Za-z0-9_-]{2,400})\|(-|([BWDS]{24}){1,100})\|[01-]|assign\|"+Plans+@"\|(none|"+Thing+"(,"+Thing+")*)|delete\\|"+Plans+@")\z"}},
            {"cancel_ids",new[]{"cancel.",@"\Acancel_ids\|"+Thing+"(;"+Thing+@")*\z"}},
            {"get_configure",new[]{"configure.",@"\Aget_configure\|"+Thing+@"\|[01]\z"}},
            {"configure",new[]{"configure.",@"\Aconfigure\|"+Thing+@"\|[A-Za-z0-9_-]{1,200000}\z"}},
            {"inspect_cell",new[]{"inspect.",@"\Ainspect_cell\|[1-9][0-9]{0,3}\|"+Tile+"(;"+Tile+@")*\|"+Filter+"(,"+Filter+@")*\z"}},
            {"inspect_id",new[]{"inspect.",@"\Ainspect_id\|"+Thing+"(,"+Thing+@")*\z"}},
            {"inspect_dupe",new[]{"inspect.",@"\Ainspect_dupe\|"+Thing+"(,"+Thing+@")*\z"}},
            {"advance",new[]{"advance.",@"\Aadvance\|[1-9][0-9]{0,5}\|[A-Za-z0-9_-]{1,200000}\z"}}};      // time runs, see AdvanceWatch.cs. The answer also has the time left
        sealed class Chosen {
            public string Text,Source,Pin,Rehearsal,Line;
            public string[] Calls;
            public int People,Speed,Budget;
            public double Wall;
            public bool Judged;                     // First Night. The rest is only for that
            public int Cots;
            // Reads what config.py printed, or the copy of it in a session folder.
            public Chosen(string text){
                Text=text;
                var all=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(text);
                var want=(Dictionary<string,object>)all["settings"];var profile=(Dictionary<string,object>)all["profile"];var save=(Dictionary<string,object>)all["save"];
                Source=At(@"..\..\"+(string)save["path"]);Pin=((string)save["sha256"]).ToUpperInvariant();People=(int)save["duplicants"];
                Speed=(int)want["speed"];Budget=(int)want["game_seconds"];Wall=60.0*(int)want["wall_minutes"];
                Rehearsal=(string)profile["rehearsal"];
                Calls=((System.Collections.ArrayList)profile["calls"]).Cast<string>().ToArray();
                object judge;
                if(Judged=all.TryGetValue("evaluation",out judge)){
                    var rules=(Dictionary<string,object>)judge;
                    Require((string)rules["evaluator"]=="barracks","INVALID this build has no evaluator "+rules["evaluator"]);
                    Cots=(int)rules["cots"];
                }
                bool more=(string)profile["bridge"]==Reading+(Judged?Judging:"");
                Require(more || !Judged && (string)profile["bridge"]==Bridge,"INVALID profile "+want["profile"]+" needs the bridge "+profile["bridge"]+". This build has "+Bridge+" and "+Reading);
                var no=Calls.Except(more?Handled.Concat(Readings.Keys):Handled).ToArray();
                Require(Calls.Length>0 && no.Length==0,"INVALID profile "+want["profile"]+" uses calls this build does not handle: "+String.Join(", ",no));
                Line="Config "+all["config"]+" | profile "+want["profile"]+" "+profile["version"]+" | objective "+want["objective"]+" | save "+want["save"]+", "+People+" duplicants | "
                    +want["model"]+" "+want["effort"]+" | web "+((bool)want["web"]?"on":"off")+" | "+Speed+"x, "+Budget+" game s | "+want["tokens"]+" tokens | "+want["wall_minutes"]
                    +" min | id "+((string)all["id"]).Substring(0,12);
            }
        }
        static Chosen Choose(string[] options){
            Require(options.All(o=>!o.Contains("\"") && !o.EndsWith("\\")),"INVALID quote or trailing backslash in an option");
            var how=new ProcessStartInfo("python","-B \""+At(@"..\agent\config.py")+"\" show"+String.Concat(options.Select(o=>" \""+o+"\"").ToArray()))
                {UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
            using(var p=Process.Start(how)){
                var error=p.StandardError.ReadToEndAsync();
                string text=p.StandardOutput.ReadToEnd();
                p.WaitForExit();
                Require(p.ExitCode==0,error.Result.Trim());
                return new Chosen(text);
            }
        }

        // ---- files on this computer
        static void Check(Chosen c){
            Require(Hash(c.Source)==c.Pin,"Input save changed");
            foreach(string f in new[]{"BenchHeadless.dll","mod.yaml","mod_info.yaml"})
                Require(Hash(Path.Combine(Installed,f))==Hash(At(@"..\..\headless\v0.6\BenchHeadless\"+f)),"Installed bridge is not v0.6: "+f);
            Require(Directory.GetFiles(Installed).Length==3,"Something else is beside the bridge");
            Require(Runner.CompanionEnabled(File.ReadAllText(Path.Combine(Mods,"mods.json"))),"Bridge not enabled");
            Require(File.Exists(Staged) && File.ReadAllText(At("expected.txt")).Split('|').Length==2,"Build first");
        }
        static bool Approved(){
            string given=desk==null?Outside.Approval:Path.Combine(desk,"approval.txt");
            return File.Exists(given) && Regex.IsMatch(File.ReadAllText(given),@"^[ \t]*APPROVED[ \t]*\r?$",RegexOptions.Multiline);
        }
        // Every blocker, not just the first.
        static List<string> Blockers(Chosen c){
            var no=new List<string>();
            try{Check(c);}catch(Exception e){no.Add(e.Message);}
            if(!Approved())no.Add("This attempt is not approved ("+(desk==null?"start-approval.txt":"dashboard")+")");
            if(Stopped)no.Add("STOP file present");
            if(File.Exists(Receipt))no.Add("Already attempted. attempt.id is moved away only with a new approval");
            foreach(string p in new[]{Outside.Game,"Stock","LadderHost","Probe","Terra","DigPilot","CotPilot"})
                foreach(var q in Process.GetProcessesByName(p))no.Add(p+" is running, PID "+q.Id);
            if(Process.GetProcessesByName("BenchRunner").Length>1)no.Add("Another BenchRunner is running");
            if(!Outside.SteamRunning())no.Add("Steam is not running");
            if(Outside.SteamBusy())no.Add("Steam reports a running game");
            return no;
        }

        // ---- backup and rollback. Names, sizes, times and hashes only. No save is opened for writing.
        static string[] Trees(){return new[]{"save_files","cloud_save_files"}.Select(d=>Path.Combine(Outside.Klei,d)).Where(Directory.Exists).ToArray();}
        static List<string> SaveList(){
            return Trees().SelectMany(t=>Directory.GetFiles(t,"*",SearchOption.AllDirectories)).Select(f=>new FileInfo(f))
                // Steam rewrites its own marker file at every launch, with the same content. Compare that one by content.
                .Select(f=>f.FullName+"|"+f.Length+"|"+(f.Name=="steam_autocloud.vdf"?Hash(f.FullName):f.LastWriteTimeUtc.Ticks.ToString())).OrderBy(x=>x,StringComparer.Ordinal).ToList();
        }
        static void Backup(Session s){
            string to=s.At("backup");Directory.CreateDirectory(to);
            foreach(string f in Directory.GetFiles(Installed).Concat(new[]{Path.Combine(Mods,"mods.json")})){
                string copy=Path.Combine(to,Path.GetFileName(f));
                File.Copy(f,copy,false);
                Require(Hash(copy)==Hash(f),"Backup differs: "+f);
            }
            File.WriteAllLines(s.At("saves.before"),SaveList().ToArray());
        }
        static void RemoveHelper(){
            if(!File.Exists(Helper))return;
            Require(Process.GetProcessesByName(Outside.Game).Length==0,"ONI is still running. Run 'BenchRunner.exe cleanup' after it closes");
            Require(Hash(Helper)==Hash(Staged),"The helper in the mod folder is not ours. Not removed");
            File.Delete(Helper);
        }
        static void Restored(Session s,Chosen c){
            RemoveHelper();Check(c);
            foreach(string f in Directory.GetFiles(Installed))Require(Hash(f)==Hash(Path.Combine(s.At("backup"),Path.GetFileName(f))),"Not restored: "+f);
            // ONI itself may rewrite mods.json. Report that, never overwrite it.
            Console.WriteLine("mods.json "+(Hash(Path.Combine(Mods,"mods.json"))==Hash(Path.Combine(s.At("backup"),"mods.json"))?"unchanged":"CHANGED by ONI. Compare with the copy in "+s.At("backup")));
            Require(File.ReadAllLines(s.At("saves.before")).SequenceEqual(SaveList()),"Something in ONI's save folders changed");
            Require(Hash(c.Source)==c.Pin && Hash(s.Input)==c.Pin,"An input save changed");
            Require(!File.Exists(s.Partial),"An unfinished save was left behind");
            Console.WriteLine("RESTORED. Helper removed. Bridge, source save, session copy and ONI's save folders are unchanged.");
        }

        // ---- the run
        static string Read(Session s,string name){
            for(int i=0;;i++)try{return s.Read(name);}catch(IOException){if(i>=6)throw;Thread.Sleep(2<<i);}
        }
        static Dictionary<string,string> Get(Session s,string name){return Facts.Parse(Read(s,name));}
        // An approval holds the session ID. For the order it also holds the place, so it cannot approve another one.
        static bool Gate(Session s,string step,string more=""){
            if(desk!=null && step!="review")return true;         // the notice about mods is for a person to read, also here
            string f="allow-"+step;
            return File.Exists(s.At(f)) && s.Fresh(f,30) && Read(s,f).Trim()==s.Id+more;
        }
        static double Number(string x){return Double.Parse(x,Session.Ci);}

        static Process Agent(Session s,string file){
            var how=new ProcessStartInfo("python",Outside.Agent(s,file)){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=At(@"..\agent")};
            if(desk!=null)how.EnvironmentVariables["ONI_BENCH_DESK"]=desk;      // the account for this attempt, see ../agent/guarded.py
            return Process.Start(how);
        }

        // For a file that another program can be reading at this moment.
        static void Rewrite(Session s,string name,string text){
            double until=Session.Now+1;             // Publish itself waits a little too, and the heartbeat must not stop for long
            while(true)try{s.Publish(name,text);return;}catch(Exception e){if(Session.Now>=until || !(e is IOException || e is UnauthorizedAccessException))throw;Thread.Sleep(10);}
        }
        // The measurements of an attempt with an evaluation, once its history is complete. It can be done again by hand.
        static void Results(Session s){
            try{
                var how=new ProcessStartInfo("python","-B \""+At(@"..\agent\results.py")+"\" \""+s.Folder+"\""){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
                using(var p=Process.Start(how)){
                    var error=p.StandardError.ReadToEndAsync();
                    Console.Write(p.StandardOutput.ReadToEnd());
                    p.WaitForExit();
                    if(p.ExitCode!=0)Console.WriteLine("No results: "+error.Result.Trim());
                }
            }catch(Exception e){Console.WriteLine("No results: "+e.Message);}
        }

        const double Patience=900;              // for a person to answer. The colony stays paused, and then the run ends by itself
        const int Warmup=15;                    // game seconds at 1x before every run, outside its budgets. ONI counts the stock only when time passes
        const int Longest=600;                  // game seconds the bridge accepts in one advance
        const double Overshoot=.75;             // most game time a wait may run past its target
        enum Step {Load,Settle,Warm,Warming,Map,Ready,Playing,Final,Saving,Close}
        static void Advance(Session s,int seconds,int speed){s.Send("advance "+seconds+" "+speed+" Standard");}
        static bool Arrived(string[] a,double amount,int seconds){return a[1]=="Target reached" && amount>=seconds-.001 && amount<=seconds+Overshoot;}
        static void Show(Dictionary<string,string> f,params string[] keys){
            foreach(string k in keys)if(f.ContainsKey(k))Console.WriteLine("  "+k+" "+f[k]);
        }
        static string Cots(string list){        // "id:Bed:x,y:SandStone;..." to [{"x":1,"y":2}]
            return "["+String.Join(",",list.Split(new[]{';'},StringSplitOptions.RemoveEmptyEntries).Select(c=>c.Split(':')).Where(c=>c[1]=="Bed")
                .Select(c=>c[2].Split(',')).Select(c=>"{\"x\":"+c[0]+",\"y\":"+c[1]+"}").ToArray())+"]";
        }
        static int Count(string list){return Regex.Matches(list,":Bed:").Count;}
        static void Log(Session s,string line){File.AppendAllText(s.At("calls.log"),DateTime.UtcNow.ToString("o")+"|"+line+Environment.NewLine);}

        static void Attend(string kind,Chosen c){
            Require(kind=="trial" || c.Rehearsal!=null,"INVALID this profile has no rehearsal script");
            var no=Blockers(c);
            Require(no.Count==0,"BLOCKED\n  "+String.Join("\n  ",no.ToArray()));
            var s=Session.Create(c.Source);
            File.WriteAllText(s.At("config.json"),c.Text);
            if(desk!=null){
                File.Move(Path.Combine(desk,"approval.txt"),Path.Combine(desk,"approval.used"));         // for this one attempt
                File.WriteAllText(Path.Combine(desk,"session"),s.Folder);
            }
            Process game=null,agent=null;
            var step=Step.Load;
            bool review=false,helper=false,loading=false,submitted=false;
            string prior="",hint="",still=null,ended=null,ask=null;
            double deadline=Session.Now+150,last=0,since=0,mark=-1,left=c.Budget,asked=0;
            int calls=0,ops=0,seconds=0;            // calls answered, orders sent to the helper, length of the running wait
            bool ordered=false;                     // the current call has an order out
            int armed=0;                            // the order that began the advance, once the helper watches it
            bool resting=false;                     // it has begun, and somebody holds the attempt. See agent/guarded.py
            var eye=desk!=null && c.Judged?new Watcher(s,desk):null;
            string due=null;                        // the picture that is to be taken next: woke or orders
            int gate=0;                             // before the time of an advance begins: 1 a picture, 2 a save, 3 the operator
            bool seen=false;                        // the last picture is taken
            double told=0;                          // when the last call was answered
            double ago=Session.Now;                 // when this loop was here before
            double want=0,passed=0;                   // how long that advance may be, and what has passed of it
            int people=c.People,before=people;      // duplicants alive. They differ until the bridge has counted one that the Printing Pod made
            Console.WriteLine("Session "+s.Folder);
            Action<string,string> answer=(text,detail)=>{
                Log(s,(calls+1)+"|"+ask+"|"+text+"|clock="+still+"|left="+Session.F(left)+"|ms="+(int)((Session.Now-asked)*1000)+"|"+detail);
                calls++;s.Publish("answer."+calls,text);
                if(eye!=null && due==null && text!="Error" && Regex.IsMatch(ask,@"\A(?!get_|inspect_|find\||advance\|)"))due="orders";
                ask=null;ordered=false;told=Session.Now;
            };
            // An attempt that goes on always has some time left, even if it is less than a tenth.
            Func<string> tenths=()=>Math.Max(c.Judged && !Ending.There(s.Folder)?.1:0,Math.Floor(left*10)/10).ToString("0.0",Session.Ci);
            // ---- only for an objective with an evaluation
            int turn=1;                             // the time between two advances in which time passed
            bool begun=false;                       // the time of the agent counts
            double loaded=0,opened=0;               // the clocks when the colony was there
            Action tell=()=>{if(c.Judged)Rewrite(s,"simulation.now",tenths()+"|"+turn);};
            Action<string,string,string> claim=(outcome,reason,detail)=>{
                try{if(Ending.Claim(s.Folder,outcome,reason,"controller",begun?(double?)(c.Budget-left):null,detail))Console.WriteLine("ENDED "+outcome+" "+reason+". "+detail);}
                catch(Exception e){Console.WriteLine("The end could not be written: "+e.Message);}
            };
            try{
                Require(Hash(s.Input)==c.Pin,"Copy differs");
                Backup(s);
                using(var w=new StreamWriter(new FileStream(Receipt,FileMode.CreateNew,FileAccess.Write)))w.WriteLine(s.Id);
                s.Publish("mute","1");s.Publish("bench-run",s.Id);s.Publish("kind",kind);
                File.Copy(Staged,Helper,false);helper=true;
                Require(Hash(Helper)==Hash(Staged),"Helper copy differs");
                s.Pulse();
                using(Process.Start(Outside.Launch(s))){}
                while(Session.Now<deadline){
                    Thread.Sleep(step==Step.Playing?30:150);
                    s.Pulse();
                    bool hold=step==Step.Playing && File.Exists(s.At("hold"));
                    if(hold || eye!=null && (eye.Busy || eye.Holding)){double pause=Session.Now-ago;deadline+=pause;asked+=pause;}       // no time passes for the attempt
                    ago=Session.Now;
                    Require(!Stopped && (step==Step.Close || !s.Cancelled),"Stopped by the operator");
                    if(File.Exists(s.At("host.error")))throw new Exception("Helper: "+Read(s,"host.error"));
                    if(game==null){
                        if(!File.Exists(s.At("attached")) || !File.Exists(s.At("host.id")))continue;
                        int pid=Int32.Parse(Read(s,"attached").Trim());
                        using(var w=new ManagementObject("Win32_Process.Handle='"+pid+"'")){
                            w.Get();
                            Require(Outside.Ours(s,w["ExecutablePath"] as string,w["CommandLine"] as string),"Wrong process");
                        }
                        game=Process.GetProcessById(pid);
                        Require(Read(s,"host.id")==File.ReadAllText(At("expected.txt")),"Loaded DLLs are not the staged ones");
                    }
                    if(!File.Exists(s.At("status")))continue;
                    var a=Runner.Parse(Read(s,"status"),game.Id);
                    string phase=a[0];double now=Session.Now;
                    if(phase!=prior || now-last>=10){Console.WriteLine(DateTime.UtcNow.ToString("o")+" "+phase+" "+a[1]+" game="+a[5]);last=now;prior=phase;}
                    if(phase=="Closed"){Require(step==Step.Close || step==Step.Saving && File.Exists(s.Output),"Unexpected stop");break;}
                    Require(!game.HasExited && phase!="Error" && phase!="Blocked","ONI stopped in "+phase+". "+a[1]);
                    Require(phase!="Saving" || step==Step.Saving,"Unexpected save");
                    if(c.Judged && step==Step.Playing && agent.HasExited && !Ending.There(s.Folder))claim("invalid","contestant_crashed","exit "+agent.ExitCode);
                    bool advancing=step==Step.Warming || step==Step.Playing && seconds>0;
                    if(phase=="Running")Require(advancing && s.Fresh("status",5),"Time ran without being asked, or the game fell silent");
                    string wait=null;
                    if(phase=="Ready" && step==Step.Load && !loading){
                        if(Gate(s,"load")){s.Send("load");loading=true;deadline=now+190;}else wait="load";
                    }else if(phase=="Review" && !review){
                        if(Gate(s,"review")){s.Send("ack-mods");review=true;deadline=now+60;}else wait="review";
                    }else if(phase=="Paused"){
                        double t=Number(a[5]);
                        bool stretch=step==Step.Playing && seconds>0 && armed>0;
                        if(c.Judged && (step==Step.Load || step==Step.Warming))people=before=Int32.Parse(a[7]);      // whoever lives in the colony, until the handoff
                        if(stretch && t!=mark)people=before=Int32.Parse(a[7]);         // a death is something to play on with
                        if(a[7]==people.ToString())before=people;
                        Require(a[13]=="paused" && Number(a[14])==0 && (a[7]==people.ToString() || a[7]==before.ToString()),"Not paused with "+people+" duplicants");
                        if(advancing && t==mark && !(stretch && File.Exists(s.At("host.state")) && Get(s,"host.state").Contains(new KeyValuePair<string,string>("advance","over"))))continue;      // the advance has not begun
                        if(still==null){still=a[5];since=now;}
                        Require(a[5]==still,"Clock moved");
                        // The helper's reading counts only at this clock, after the last order and with freshly counted stock.
                        Dictionary<string,string> f=File.Exists(s.At("host.state"))?Get(s,"host.state"):null;
                        bool sure=f!=null && f["why"]=="" && f["clock"]==a[5] && f["done"]==ops.ToString();
                        if(f!=null)Require(!f["why"].StartsWith("missing"),"DEPENDENCY "+f["why"]);
                        if(eye!=null && eye.Busy){
                            if(File.Exists(s.At("op."+ops+".done")))eye.Done(Get(s,"op."+ops+".done"));
                            else if(eye.Overdue)throw new TimeoutException("The helper does not answer the controller");
                            continue;
                        }
                        if(step==Step.Load){step=Step.Settle;since=opened=now;loaded=t;deadline=now+60;}
                        else if(step==Step.Settle && now-since>=5 && f!=null){step=Step.Warm;deadline=now+60;}
                        else if(step==Step.Warm){
                            if(Gate(s,"warm")){mark=t;still=null;Advance(s,Warmup,1);step=Step.Warming;deadline=now+45+Warmup;}else wait="warm";
                        }else if(step==Step.Warming){
                            Require(Arrived(a,t-mark,Warmup),"Warm-up ended wrongly: "+a[1]);
                            step=Step.Map;deadline=now+90;
                        }else if(step==Step.Map){
                            if(!sure)continue;
                            if(ops==0){ops=1;s.Publish("op.1",s.Id+(c.Calls.Intersect(Readings.Keys).Any()?"|map|1|0":"|map|0|0"));continue;}
                            if(c.Judged){
                                if(ops==1){ops=2;s.Publish("op.2",s.Id+"|evaluate|"+c.Budget+"|"+people+"|"+c.Cots);continue;}
                                string why=Get(s,"op.2.done")["outcome"];
                                if(why!="begun"){claim("invalid","start_check",why);throw new InvalidOperationException("This colony cannot be evaluated: "+why);}
                                if(eye!=null && ops==2){ops=3;eye.Snapshot(3,"start",turn,left,t);continue;}
                                s.Publish("initialization.json","{\"simulated_seconds\":"+Session.F(t-loaded)+",\"warmup_seconds\":"+Warmup+",\"clock\":"+Session.F(t)+",\"wall_seconds\":"+Session.F(now-opened)+"}");
                                begun=true;
                            }
                            Show(f,"clock","cost","free","total");Show(Get(s,"scout"),"space","dig","cot");
                            s.Publish("first.state",Read(s,"host.state"));
                            if(c.Judged && Ending.There(s.Folder)){         // at 0 seconds. There is nothing to ask the model
                                Console.WriteLine("The attempt is over at the start. The model is not asked");
                                tell();step=Step.Final;since=now;deadline=now+90;continue;
                            }
                            step=Step.Ready;deadline=now+60;
                        }else if(step==Step.Ready){
                            if(Gate(s,"run")){
                                tell();
                                agent=Agent(s,kind=="trial"?"contestant.py":At(@"..\..\"+c.Rehearsal));
                                step=Step.Playing;deadline=now+c.Wall+(c.Judged?180:60);          // contestant.py enforces the limit itself
                            }else wait="run";
                        }else if(step==Step.Playing){
                            // Whoever ends the attempt, the call that is being carried out still gets its answer, for the history, and nothing else begins.
                            bool ending=c.Judged && Ending.There(s.Folder);
                            if(ending && ask!=null && !ordered){answer("Error","the attempt is over");continue;}
                            if(ask==null){
                                if(submitted || ending || agent.HasExited){step=Step.Final;since=now;deadline=now+90;continue;}
                                if(eye!=null && sure && (due=="woke" || due=="orders" && now-told>.7 && now-eye.Last>2 && !File.Exists(s.At("call."+(calls+1))))){
                                    ops++;eye.Snapshot(ops,due,turn,left,t);due=null;continue;
                                }
                                if(due=="woke")continue;            // before anything else, so that it shows what the agent finds
                                string next="call."+(calls+1);
                                if(hold || !File.Exists(s.At(next)))continue;
                                ask=Read(s,next);asked=now;
                            }
                            var q=ask.Split('|');
                            if(!c.Calls.Contains(q[0])){answer("Error","not a call of this profile");continue;}
                            if(q[0]=="wait"){
                                if(seconds==0){
                                    int length=Int32.Parse(q[1]);
                                    if(length<1 || length>left || length>Longest){answer("Error","outside the time left, or too long for one wait");continue;}
                                    mark=t;still=null;seconds=length;Advance(s,length,c.Speed);
                                }else{
                                    double ran=t-mark;int length=seconds;seconds=0;left=Math.Max(0,left-ran);
                                    if(!Arrived(a,ran,length)){ended="a wait ended early or late: "+a[1]+" after "+Session.F(ran);answer("Error",ended);submitted=true;s.Publish("ended",ended);}
                                    else answer(tenths(),"ran="+Session.F(ran)+" over="+Session.F(ran-length));
                                }
                            }else if(q[0]=="submit"){submitted=true;ended="submitted";s.Publish("submitted","");answer("Submitted","");}
                            else if(!sure){if(now-Math.Max(asked,since)>40)throw new TimeoutException("The helper gave no reading: "+(f==null?"none":f["why"]));}
                            else if(q[0]=="get_sandstone")answer(Number(f["free"]).ToString("0.#",Session.Ci),"total="+f["total"]);
                            else if(q[0]=="get_cots")answer("{\"completed\":"+Cots(f["cots"])+",\"pending\":"+Cots(f["plans"])+"}","");
                            else if(q[0]=="advance"){
                                // The helper takes a snapshot, time runs in stretches until the helper stops it or the time is over, and then the helper writes down what has happened.
                                bool on=false;
                                if(gate>0){
                                    // The orders of the agent are given and it waits. Now the operator can see them and hold them, and there is a save before the first moment passes.
                                    bool over=Ending.There(s.Folder);
                                    if(gate==1 && !over){gate=2;due=null;ops++;eye.Snapshot(ops,"decided",turn,left,t);continue;}
                                    if(gate==2 && !over){gate=3;ops++;eye.Checkpoint(ops,turn,left,t,calls+1,ask);continue;}
                                    if(eye.Waits(turn,want,left,over))continue;
                                    gate=0;on=!over;
                                    if(over){ops++;s.Publish("op."+ops,s.Id+"|woke|"+armed);continue;}
                                }else if(resting){
                                    bool done=Ending.There(s.Folder);
                                    if(hold && !done)continue;
                                    resting=false;on=!done;
                                    if(done){ops++;s.Publish("op."+ops,s.Id+"|woke|"+armed);}
                                }else if(seconds>0){
                                    double ran=t-mark;seconds=0;passed+=ran;left=Math.Max(0,left-ran);tell();
                                    bool over=f.ContainsKey("advance") && f["advance"]=="over" || want-passed<=.001;
                                    if(!over && a[1]!="Target reached" && ran<1 && !(f.ContainsKey("advance") && f["advance"]=="held")){if(c.Judged)claim("invalid","infrastructure_failure","an advance ended early: "+a[1]);ended="an advance ended early: "+a[1]+" after "+Session.F(passed);answer("Error",ended);submitted=true;s.Publish("ended",ended);continue;}
                                    if(over){ops++;s.Publish("op."+ops,s.Id+"|woke|"+armed);}
                                    on=!over;
                                }else if(!ordered){
                                    if(!Regex.IsMatch(ask,Readings[q[0]][1])){answer("Error","invalid advance call");continue;}
                                    want=Math.Min(Int32.Parse(q[1]),left);passed=0;armed=0;
                                    ops++;ordered=true;s.Publish("op."+ops,s.Id+"|advance|"+want.ToString("R",Session.Ci)+"|"+q[2]);
                                }else if(File.Exists(s.At("op."+ops+".done"))){
                                    var result=Get(s,"op."+ops+".done");
                                    Require(result["clock.before"]==result["clock.after"],"Clock moved during a reading");
                                    on=armed==0 && result["ok"]=="yes" && result["outcome"]=="armed";
                                    if(on)armed=ops;
                                    // Time must not begin any more. The watch still has to be put down.
                                    if(on && eye!=null){gate=1;continue;}
                                    if(on && c.Judged && Ending.There(s.Folder)){on=false;ops++;s.Publish("op."+ops,s.Id+"|woke|"+armed);continue;}
                                    if(!on){
                                        // Before the answer, so whoever sees that finds it
                                        if(passed>0){turn++;tell();if(eye!=null)due="woke";}
                                        if(c.Judged){if(left<=0)claim("invalid","evaluator_failure","the time is over, and the game has not said so");}
                                        else if(armed>0 && left<.1){submitted=true;ended="the simulation budget ran out";s.Publish("expired","");}
                                        answer(result["ok"]=="yes"?Readings[q[0]][0]+(armed>0?armed:ops)+"|"+tenths():"Error",result["outcome"]+" ran="+Session.F(passed));
                                        armed=0;passed=0;
                                        Require(result["fault"]!="yes","The advance failed inside ONI: "+result["detail"]);
                                    }
                                }
                                if(on && hold){resting=true;on=false;}
                                if(on){mark=t;still=null;seconds=(int)Math.Min(Longest,Math.Ceiling(want-passed));Advance(s,seconds,c.Speed);}
                            }
                            else if(Readings.ContainsKey(q[0])){
                                if(!ordered){
                                    if(!Regex.IsMatch(ask,Readings[q[0]][1])){
                                        answer("Error","invalid "+q[0]+" call");continue;
                                    }
                                    if(q[0]=="choose_printable"){before=people;people++;}
                                    ops++;ordered=true;s.Publish("op."+ops,s.Id+"|"+ask);
                                }else if(File.Exists(s.At("op."+ops+".done"))){
                                    var result=Get(s,"op."+ops+".done");
                                    Require(result["clock.before"]==result["clock.after"],"Clock moved during a reading");
                                    if(q[0]=="choose_printable"){
                                        int alive=Int32.Parse(result["people"]);
                                        Require(alive==people || alive==before,"There are "+alive+" duplicants after a choice at the Printing Pod");
                                        people=alive;
                                    }
                                    answer(result["ok"]=="yes"?Readings[q[0]][0]+ops:"Error",result["outcome"]);
                                    Require(result["fault"]!="yes","Orders failed inside ONI: "+result["detail"]);
                                }
                            }
                            else if(!ordered){ops++;ordered=true;s.Publish("op."+ops,s.Id+"|"+(q[0]=="dig"?"dig":"build")+"|"+q[1]+"|"+q[2]);}
                            else{
                                var o=Get(s,"op."+ops+".done");
                                answer(o["ok"]=="yes"?"Success":"Error",o["outcome"]+" / "+o["detail"]);
                                Require(o["fault"]!="yes" && o["clock.before"]==o["clock.after"],"An order failed inside ONI: "+o["detail"]);
                            }
                        }else if(step==Step.Final && (agent==null || agent.HasExited || now-since>30)){
                            if(!sure)continue;
                            if(eye!=null && !seen){seen=true;ops++;eye.Snapshot(ops,"final",turn,left,t);continue;}
                            if(c.Judged)ended=Read(s,Ending.Name);
                            if(ended==null)ended="the contestant process ended with "+agent.ExitCode+" without submit";
                            string text="ended="+ended+"\ncompleted="+Count(f["cots"])+"\npending="+Count(f["plans"])+"\nsimulated="+Session.F(c.Budget-left)+"\ncalls="+calls+"\n"+Read(s,"host.state");
                            s.Publish("final.state",text);Console.WriteLine("FINAL\n  "+text.TrimEnd().Replace("\n","\n  "));
                            s.Send("save");step=Step.Saving;deadline=now+90;        // Bench-<id>.sav in the session folder, never in ONI's folders
                        }
                    }
                    if(wait!=null && wait!=hint){Console.WriteLine("WAITING for 'allow-"+wait+"' in the session folder");hint=wait;deadline=now+Patience;}
                }
                Require(prior=="Closed","Timed out in "+step);
            }catch(Exception e){
                // Before the stop file, so that everybody else finds an attempt that is over already.
                if(c.Judged){if(Stopped || s.Cancelled)claim("stopped","operator_abort",e.Message);else claim("invalid","infrastructure_failure",e.Message);}
                Console.WriteLine("STOPPED "+e.Message);
                File.WriteAllText(s.At("run.error"),e.ToString());
                throw;
            }finally{
                if(eye!=null)eye.Release();
                if(prior!="Closed" && !s.Cancelled)s.Publish("stop","stop");      // the contestant watches this file too
                if(agent!=null && !agent.WaitForExit(30000))Console.WriteLine("The contestant process "+agent.Id+" is still running");
                if(c.Judged)Results(s);
                if(helper){
                    bool gone=game!=null?game.WaitForExit(45000):Vanished();
                    // Never kill ONI here. If it is still open the helper stays until "cleanup".
                    Require(gone,"ONI is still open. Close it, then run 'BenchRunner.exe cleanup "+s.Id+"'");
                    Restored(s,c);
                }
            }
            Require(Read(s,"Player.log").Contains("Game.OnApplicationQuit()"),"ONI did not exit cleanly");
            Console.WriteLine("Output "+s.Output+" SHA-256 "+Hash(s.Output));
            if(agent!=null && agent.ExitCode!=0)Console.WriteLine("The "+kind+" script reported a problem, exit "+agent.ExitCode);
        }
        // Steam may still be starting ONI after a failed launch. Give it time to see the stop file and leave.
        static bool Vanished(){
            for(int i=0,quiet=0;i<300;i++){
                quiet=Process.GetProcessesByName(Outside.Game).Length==0?quiet+1:0;
                if(quiet>=100)return true;
                Thread.Sleep(300);
            }
            return false;
        }

        public static int Main(string[] args){
            try{
                string mode=args.Length>0?args[0]:"";
                if(mode=="cleanup" && args.Length==2){
                    var old=new Session(args[1]);
                    bool saved=File.Exists(old.At("config.json"));
                    if(!saved)Console.WriteLine("This session has no config.json, so it is from before configs. Using the default save");
                    Restored(old,saved?new Chosen(File.ReadAllText(old.At("config.json"))):Choose(new string[0]));return 0;
                }
                int fixedPart=mode=="attend"?2:1,at=Array.IndexOf(args,"--operator");
                if(at>=fixedPart){
                    Require(at+1<args.Length && Directory.Exists(args[at+1]),"--operator needs the folder of an attempt");
                    desk=Path.GetFullPath(args[at+1]);
                    args=args.Take(at).Concat(args.Skip(at+2)).ToArray();
                }
                Require(mode=="check" || mode=="preflight" || mode=="attend" && args.Length>1 && (args[1]=="rehearse" || args[1]=="trial"),
                    "Use check, preflight, attend rehearse or attend trial, each with optional --config <name>, --set key=value and --prompt <file>, or cleanup <session>");
                Chosen c;
                try{c=Choose(args.Skip(fixedPart).ToArray());}catch(InvalidOperationException e){Console.WriteLine(e.Message);return 2;}
                Console.WriteLine(c.Line);
                if(mode=="check"){Check(c);Console.WriteLine("Files match. ONI and Steam were not contacted.");return 0;}
                if(mode=="preflight"){
                    var no=Blockers(c);
                    Console.WriteLine(no.Count==0?"CLEAR":"BLOCKED\n  "+String.Join("\n  ",no.ToArray()));
                    return no.Count==0?0:2;
                }
                Attend(args[1],c);return 0;
            }catch(Exception e){Console.WriteLine(e.ToString());return 1;}
        }
    }
}
