using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Management;
using System.Runtime.InteropServices;

namespace Bench {
    internal sealed class Runner:Form {
        // Steam's default folders. ONI_GAME_DIR and ONI_STEAM_EXE name others, see SETUP.md.
        internal static readonly string GameFolder=Environment.GetEnvironmentVariable("ONI_GAME_DIR")??@"C:\Program Files (x86)\Steam\steamapps\common\OxygenNotIncluded";
        internal static readonly string GamePath=Path.Combine(GameFolder,"OxygenNotIncluded.exe");
        static readonly string SteamPath=Environment.GetEnvironmentVariable("ONI_STEAM_EXE")??@"C:\Program Files (x86)\Steam\steam.exe";
        readonly TextBox path=new TextBox{ReadOnly=true};
        readonly Label phase=new Label(),msg=new Label(),clock=new Label(),perf=new Label(),resources=new Label();
        readonly Button pick=new Button(),probe=new Button(),start=new Button(),load=new Button(),
            advance=new Button(),pause=new Button(),save=new Button(),stop=new Button(),logs=new Button();
        readonly NumericUpDown duration=new NumericUpDown{Minimum=1,Maximum=600,Value=5};
        readonly ComboBox speed=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList};
        readonly ComboBox mode=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList};
        readonly Label modeNote=new Label(),detail=new Label();
        readonly Label speedLabel=new Label();
        readonly CheckBox mute=new CheckBox{Checked=true};
        readonly CheckBox profile=new CheckBox{Checked=true};
        readonly Label timing=new Label();
        readonly Timer timer=new Timer{Interval=300};
        Session session;
        Form review;
        Process child;
        string state="";
        double began,cancelAt,lastCpu;
        bool pending,waiting;
        bool Live {get{return waiting || (child!=null && !child.HasExited);}}
        static readonly Color ink=Color.FromArgb(25,46,66);
        static readonly Color teal=Color.FromArgb(10,103,105);
        void Put(Control c,string label,int x,int y,int w,int h){
            c.SetBounds(x,y,w,h);c.Text=label;Controls.Add(c);
        }
        void ActionButton(Button b,string text,int x,int y,int w,Action a,Color color){
            Put(b,text,x,y,w,36);b.BackColor=color;b.ForeColor=Color.White;
            b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
            b.Click+=delegate{try{a();}catch(Exception e){Error(e);}Buttons();};
        }
        void Error(Exception e){msg.Text=e.Message;msg.ForeColor=Color.Firebrick;}
        internal Runner(){
            Text="BenchRunner    /    Steam headless trial   0.6";
            Font=new Font("Segoe UI",10);BackColor=Color.FromArgb(245,248,250);ForeColor=ink;
            StartPosition=FormStartPosition.CenterScreen; FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false; AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
            ClientSize=new Size(680,609);
            phase.Font=new Font(Font.FontFamily,15,FontStyle.Bold);phase.ForeColor=teal;
            Put(phase,"Ready to test",20,14,640,34);
            Put(msg,"Close ONI and keep Steam running. Try the menu probe first.",20,52,640,47);
            Put(path,"",20,110,502,28);
            ActionButton(pick,"Choose save",530,104,130,Pick,ink);
            ActionButton(probe,"Probe menu only",20,154,175,delegate{Launch(null);},ink);
            ActionButton(start,"Start with copy",204,154,171,delegate{Launch(path.Text);},teal);
            ActionButton(load,"Load copy",384,154,128,LoadOrReview,teal);
            ActionButton(logs,"Open logs",521,154,139,delegate{
                Process.Start("explorer.exe","\""+session.Folder+"\"");
            },ink);
            Put(clock,"No colony loaded",20,212,640,26);
            Put(perf,"Game clock and step counters appear here during a trial.",20,241,640,26);
            Put(resources,"",20,270,640,26);
            Put(timing,"",20,299,640,26);
            Put(detail,"",20,328,640,26);
            Put(new Label(),"Mode",20,369,57,25);
            mode.Items.AddRange(new object[]{Session.Standard,Session.Substepping,Session.Uncapped});
            Put(mode,Session.Standard,82,365,155,28);
            Put(modeNote,"",250,369,410,25);
            mode.SelectedIndexChanged+=delegate{Buttons();};
            mode.SelectedIndex=0;
            Put(new Label(),"Game seconds",20,416,116,25);Put(duration,"5",143,412,75,28);
            Put(speedLabel,"Speed",235,416,56,25);
            foreach(int rate in Session.Rates)speed.Items.Add(rate+"x");
            speed.SelectedIndex=0;Put(speed,"1x",292,412,75,28);
            ActionButton(advance,"Advance",384,407,128,delegate{
                int rate=mode.Text==Session.Uncapped?1:Session.Rates[speed.SelectedIndex];
                Send("advance "+((int)duration.Value).ToString(Session.Ci)+" "+rate.ToString(Session.Ci)+" "+mode.Text);
            },teal);
            ActionButton(pause,"Pause",521,407,139,delegate{Send("pause");},ink);
            Put(mute,"Mute headless audio",20,457,185,26);
            Put(profile,"Profile CPU and threads",212,457,220,26);
            Put(new Label(),"Stay at the controls.",461,461,199,25);
            Put(new Label(),"Experimental modes. Advance pauses at the target. Save writes a separate file.",20,500,640,26);
            ActionButton(save,"Save copy and exit",20,545,230,delegate{Send("save");},teal);
            ActionButton(stop,"Stop without saving",265,545,395,StopTrial,Color.FromArgb(148,51,36));
            FormClosing+=delegate(object sender,FormClosingEventArgs e){
                if(Live){e.Cancel=true;msg.Text="Stop the trial and wait for ONI to exit before closing.";}
            };
            timer.Tick+=delegate{try{RefreshTrial();}catch(Exception e){Error(e);}Buttons();};
            Buttons();timer.Start();
        }
        void LoadOrReview(){
            if(state=="Ready"){Send("load");return;}
            if(state!="Review")return;
            if(review!=null && !review.IsDisposed){review.Activate();return;}
            var owner=session;
            string contents=owner.Read("mod-notice.txt");
            var form=new Form{Text="ONI mod changes",StartPosition=FormStartPosition.CenterParent,
                ClientSize=new Size(540,310),Font=Font,MinimizeBox=false,MaximizeBox=false,
                FormBorderStyle=FormBorderStyle.FixedDialog};
            var label=new Label{Text="Review the game's notice. Acknowledging keeps the colony paused.",
                Left=15,Top=12,Width=510,Height=42};
            var body=new TextBox{Text=contents.Replace("\r\n","\n").Replace("\n","\r\n"),ReadOnly=true,
                Left=15,Top=53,Width=510,Height=191,Multiline=true,ScrollBars=ScrollBars.Vertical};
            var ok=new Button{Text="Acknowledge",Left=352,Top=259,Width=173,Height=35};
            var cancel=new Button{Text="Back",Left=15,Top=259,Width=100,Height=35};
            cancel.Click+=delegate{form.Close();};
            ok.Click+=delegate{
                try{
                    if(session==owner && state=="Review" && contents==owner.Read("mod-notice.txt"))
                        Send("ack-mods");
                }catch(Exception e){Error(e);}
                form.Close();
            };
            form.Controls.AddRange(new Control[]{label,body,cancel,ok});
            form.CancelButton=cancel;review=form;form.Show(this);
        }
        void Pick(){
            using(var d=new OpenFileDialog{Title="Choose a trusted ONI save to copy",Filter="ONI colony (*.sav)|*.sav",
                InitialDirectory=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
                    "Klei","OxygenNotIncluded"),RestoreDirectory=true}){
                if(d.ShowDialog(this)==DialogResult.OK)path.Text=d.FileName;
            }
        }
        void Buttons(){
            bool live=Live;
            profile.Enabled=mute.Enabled=pick.Enabled=probe.Enabled=!live;
            start.Enabled=!live && File.Exists(path.Text);
            logs.Enabled=session!=null;
            bool usable=live && !waiting && !pending && cancelAt==0;
            load.Text=state=="Review"?"Review mods":"Load copy";
            load.Enabled=usable && (state=="Ready" || state=="Review");
            if(review!=null && !review.IsDisposed && (!live || state!="Review" || cancelAt!=0))review.Close();
            duration.Enabled=mode.Enabled=advance.Enabled=save.Enabled=usable && state=="Paused";
            bool fixedStep=mode.Text==Session.Uncapped;
            speed.Enabled=mode.Enabled && !fixedStep;
            speedLabel.Visible=speed.Visible=!fixedStep;
            modeNote.Text=fixedStep?"Fixed 0.2 game seconds per update. No speed target.":
                mode.Text==Session.Substepping?"Recover excess time in up to two extra steps.":"ONI timing with the selected speed target.";
            pause.Enabled=usable && state=="Running";
            stop.Enabled=live && (cancelAt==0 || Session.Now-cancelAt>8);
            stop.Text=waiting?"Cancel pending launch":cancelAt==0?"Stop without saving":"Force close this trial";
        }
        internal static ProcessStartInfo LaunchInfo(Session s){
            return new ProcessStartInfo(SteamPath,"-applaunch 457140 -batchmode -nographics -logFile \""+s.At("Player.log")+"\""){
                UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(SteamPath),CreateNoWindow=true,
                WindowStyle=ProcessWindowStyle.Hidden};
        }
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
        static extern IntPtr CommandLineToArgvW(string line,out int count);
        [DllImport("kernel32.dll")]
        static extern IntPtr LocalFree(IntPtr block);
        internal static string[] SplitArgs(string line){
            int n;
            IntPtr block=CommandLineToArgvW(line,out n);
            if(block==IntPtr.Zero)throw new InvalidDataException("Cannot parse launch arguments.");
            try{
                var args=new string[n];
                for(int i=0;i<n;i++)args[i]=Marshal.PtrToStringUni(Marshal.ReadIntPtr(block,i*IntPtr.Size));
                return args;
            }finally{LocalFree(block);}
        }
        internal static bool Matches(Session s,string exe,string line){
            if(!String.Equals(exe,GamePath,StringComparison.OrdinalIgnoreCase)||String.IsNullOrEmpty(line))return false;
            var found=Session.FromArgs(SplitArgs(line));
            return found!=null && found.Id==s.Id;
        }
        bool OwnsGame(Process game){
            if(game==null || game.HasExited)return false;
            using(var row=new ManagementObject("Win32_Process.Handle='"+game.Id+"'")){
                row.Get();
                return Matches(session,row["ExecutablePath"] as string,row["CommandLine"] as string) && !game.HasExited;
            }
        }
        void FindGame(){
            foreach(var game in Process.GetProcessesByName("OxygenNotIncluded")){
                try{
                    if(OwnsGame(game)){
                        child=game;waiting=false;
                        phase.Text="ONI started by Steam";
                        msg.Text="Waiting for Bench Headless to confirm Null graphics.";
                        return;
                    }
                    msg.Text="Another ONI process has different launch arguments. It will not be controlled.";
                }finally{if(child!=game)game.Dispose();}
            }
        }
        public sealed class Manifest {public Entry[] mods {get;set;} public bool mod_load_in_progress {get;set;}}
        public sealed class Entry {
            public string staticID {get;set;}
            public bool enabled {get;set;}
            public string[] enabledForDlc {get;set;}
        }
        internal static bool CompanionEnabled(string data){
            var list=new JavaScriptSerializer().Deserialize<Manifest>(data);
            if(list!=null && list.mod_load_in_progress)
                throw new InvalidDataException("Interrupted mod load. Start ONI normally in Steam, reach the main menu, then quit normally and retry.");
            if(list!=null && list.mods!=null)
                foreach(var item in list.mods)
                    if(item!=null && item.staticID=="Duc.BenchHeadless" &&
                       (item.enabled || (item.enabledForDlc!=null && item.enabledForDlc.Length>0)))return true;
            return false;
        }
        static void Preflight(){
            string mods=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
                "Klei","OxygenNotIncluded","mods");
            string dll=Path.Combine(mods,"Local","BenchHeadless","BenchHeadless.dll");
            if(!File.Exists(dll))throw new IOException("Install the BenchHeadless folder under mods\\Local first.");
            string stage=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"BenchHeadless","BenchHeadless.dll");
            if(!File.Exists(stage)||!System.Linq.Enumerable.SequenceEqual(File.ReadAllBytes(stage),File.ReadAllBytes(dll)))
                throw new IOException("Installed companion differs from the staged DLL. Use the matching pair.");
            if(!CompanionEnabled(File.ReadAllText(Path.Combine(mods,"mods.json"))))
                throw new IOException("Enable Bench Headless in ONI for this DLC, restart normally, then close ONI.");
        }
        void Launch(string source){
            if(Live || Process.GetProcessesByName("OxygenNotIncluded").Length!=0)
                throw new InvalidOperationException("Close all ONI processes first.");
            if(Convert.ToInt32(Microsoft.Win32.Registry.GetValue(
                @"HKEY_CURRENT_USER\Software\Valve\Steam\Apps\457140","Running",0))!=0)
                throw new InvalidOperationException("Steam still shows ONI running. Wait for Play before starting another trial.");
            if(!File.Exists(GamePath))throw new FileNotFoundException("ONI missing at "+GamePath);
            if(Process.GetProcessesByName("steam").Length==0)throw new InvalidOperationException("Start Steam first.");
            Preflight();
            if(child!=null){child.Dispose();child=null;}
            session=Session.Create(source);began=Session.Now;cancelAt=0;state="";pending=false;lastCpu=0;
            if(mute.Checked)File.WriteAllText(session.At("mute"),"1");
            if(profile.Checked)File.WriteAllText(session.At("profile"),"1");
            // Dispose only the short-lived Steam request handle. It is never
            // the target of process monitoring, the stop button or Kill().
            using(Process request=Process.Start(LaunchInfo(session))){}
            waiting=true;
            phase.Text="Waiting for Steam";msg.ForeColor=ink;
            msg.Text="Waiting for Steam to launch ONI. Check Steam for an argument confirmation prompt.";
            clock.Text=perf.Text=resources.Text=timing.Text=detail.Text="";
        }
        void Send(string cmd){
            if(!Live||pending||cancelAt!=0)return;
            session.Send(cmd);pending=true;
        }
        void StopTrial(){
            if(!Live)return;
            if(waiting){
                File.WriteAllText(session.At("stop"),"stop");waiting=false;
                phase.Text="Launch cancelled";msg.Text="Cancel any pending Steam prompt too. Wait for Steam to show Play before retrying.";
                return;
            }
            if(cancelAt==0){
                File.WriteAllText(session.At("stop"),"stop");cancelAt=Session.Now;
                msg.Text="Stop requested. A save already being written may finish.";return;
            }
            if(Session.Now-cancelAt>8 && MessageBox.Show(this,
                "ONI has not exited. Force close only the process started by this trial? Pending output may be incomplete.",
                "Force close PID "+child.Id,MessageBoxButtons.YesNo,MessageBoxIcon.Warning)==DialogResult.Yes && Live)
            {
                if(!OwnsGame(child))throw new InvalidOperationException("Cannot verify trial identity. Force close refused.");
                child.Kill();
            }
        }
        internal static string[] Parse(string line,int pid){
            var a=line.Split('|');
            if(a.Length!=23||a[2]!=pid.ToString()||
               (a[0]!="Error" && (a[3]!="Null" || a[4]!="0")))
                throw new InvalidDataException("Process, graphics device or camera check failed.");
            return a;
        }
        // Sample only the attached game, outside Unity's main loop. A thread may exit mid-sample.
        internal static void SampleThreads(Process game,Session s,double now){
            int trial;
            if(!int.TryParse(s.Read("profiling"),out trial) || trial<1)return;
            var rows=new System.Text.StringBuilder();
            string path=s.At("threads.csv");
            if(!File.Exists(path))rows.AppendLine("trial,monotonic_s,tid,created_utc_ticks,cpu_s,state,wait_reason");
            foreach(ProcessThread t in game.Threads){
                try{
                    var state=t.ThreadState;
                    string wait=state==ThreadState.Wait?t.WaitReason.ToString():"";
                    rows.AppendLine(String.Join(",",new[]{trial.ToString(),Session.F(now),t.Id.ToString(),
                        t.StartTime.ToUniversalTime().Ticks.ToString(),Session.F(t.TotalProcessorTime.TotalSeconds),
                        state.ToString(),wait}));
                }catch(System.ComponentModel.Win32Exception){}catch(InvalidOperationException){}
                finally{t.Dispose();}
            }
            File.AppendAllText(path,rows.ToString());
        }
        void RefreshTrial(){
            if(waiting){
                if(Session.Now-began>120){StopTrial();return;}
                session.Pulse();FindGame();
            }
            if(child==null)return;
            bool alive=Live;
            if(alive && cancelAt==0)session.Pulse();
            string file=session.At("status");
            if(File.Exists(file)){
                var a=Parse(session.Read("status"),child.Id);
                state=a[0];pending=File.Exists(session.At("command"));
                phase.Text=state+"    /    GPU "+a[3]+"    /    Camera callbacks "+a[4];
                msg.ForeColor=state=="Error"?Color.Firebrick:ink;msg.Text=a[1];
                double wall=double.Parse(a[8],Session.Ci),sim=double.Parse(a[9],Session.Ci);
                clock.Text=String.Format("Cycle index {0}     |     Clock {1} s     |     Live dupes {2}     |     {3}",a[6],a[5],a[7],a[13]);
                perf.Text=String.Format("{0:0.00} game s in {1:0.00} wall s    |    Actual {2:0.00}x    |    Target {3}    |    Steps {4}",
                    sim,wall,wall>0?sim/wall:0,a[19]==Session.Uncapped?"none":a[16]=="0"?"-":a[16]+"x",a[11]);
                timing.Text=String.Format("Audio {0}    |    Updates {1}    |    Clamps {2}    |    Clipped {3:0.000} game s",
                    a[18],a[10],a[12],double.Parse(a[17],Session.Ci));
                detail.Text=a[16]=="0"?"":String.Format("{0}    |    Extra steps {1}    |    Recovered {2:0.000} s    |    Logic ticks {3}",
                    a[19],a[20],double.Parse(a[21],Session.Ci),a[22]);
                if(alive && !session.Fresh("status",15)){
                    pending=true;msg.Text="No recent status. Check Player.log. Stop remains available.";
                }
            }else if(File.Exists(session.At("Player.log")) && Session.Now-began>6 && LogContainsSafeMode()){
                msg.Text="ONI entered mod safe mode. Stop, then start ONI normally from Steam and quit at the menu.";
            }else if(Session.Now-began>45){
                msg.Text="No handshake. Check the mod, Steam and this session's Player.log. Stop remains available.";
            }
            if(!alive){
                if(state!="Closed" && state!="Error"){phase.Text="Exited without confirmation";msg.Text="Check Player.log and events.log. Do not use Pending.sav.";}
                else if(state=="Closed")phase.Text="ONI exited    /    "+(File.Exists(session.Output)?"Copy saved":"No output save");
                child.Dispose();child=null;cancelAt=0;
            }else{
                child.Refresh();
                if(Session.Now-lastCpu>=1){
                    lastCpu=Session.Now;
                    File.AppendAllText(session.At("process.csv"),String.Join(",",new[]{
                        DateTime.UtcNow.ToString("o"),Session.F(lastCpu-began),Session.F(child.TotalProcessorTime.TotalSeconds),
                        child.WorkingSet64.ToString(),state})+Environment.NewLine);
                    if(profile.Checked && state=="Running"){
                        try{SampleThreads(child,session,lastCpu-began);}
                        catch(Exception e){msg.Text="Thread sampling unavailable. "+e.Message;}
                    }
                }
                resources.Text=String.Format("PID {0}     |     RAM {1:N0} MiB     |     Process CPU {2:0.0} s total",child.Id,
                    child.WorkingSet64/1048576.0,child.TotalProcessorTime.TotalSeconds);
            }
        }
        bool LogContainsSafeMode(){
            try{return session.Read("Player.log").Contains("Entering mod safe mode");}
            catch(IOException){return false;}
        }
        [STAThread]
        static void Main(){
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool first;
            using(var gate=new System.Threading.Mutex(true,@"Local\Duc.BenchRunner.Steam",out first)){
                if(!first){MessageBox.Show("BenchRunner is already open.");return;}
                Application.Run(new Runner());
            }
        }
    }
}
