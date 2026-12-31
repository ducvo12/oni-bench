// ONIBench.exe: the icon in the notification area. Built by ../game/build.ps1. It installs nothing and needs no administrator.
// It starts the background program (service.py), opens the dashboard in the browser and shows the notifications on the desktop.
// Closing the browser, this program or the background program does not end an attempt. BenchRunner.exe plays it in a process of its own.
//   ONIBench.exe                 start, and open the dashboard
//   ONIBench.exe --quiet         start without the browser. This is what starting at sign-in does
//   ONIBench.exe --status        print the state of the background program and end. 0 if it runs
//   ONIBench.exe --quit          end the background program
//   --data <folder>              another folder for the files of the dashboard, for tests
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace OniBench {
    // The background program, as service.json in the data folder describes it
    sealed class Service {
        readonly string folder,script;
        internal Service(string folder){
            this.folder=folder;
            script=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,@"app\service.py");
        }
        Dictionary<string,object> Note(){
            try{
                using(var f=new FileStream(Path.Combine(folder,"service.json"),FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                using(var r=new StreamReader(f,Encoding.UTF8))return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(r.ReadToEnd());
            }catch(IOException){return null;}catch(UnauthorizedAccessException){return null;}catch(ArgumentException){return null;}
        }
        internal string Address {get{var n=Note();return n==null?null:"http://127.0.0.1:"+n["port"]+"/open?key="+n["key"];}}
        // null if nobody answers
        internal Dictionary<string,object> Ask(string path,bool change=false){
            var n=Note();
            if(n==null)return null;
            try{
                var ask=(HttpWebRequest)WebRequest.Create("http://127.0.0.1:"+n["port"]+"/api/"+path);
                ask.Proxy=null;ask.Timeout=ask.ReadWriteTimeout=5000;ask.KeepAlive=false;
                ask.Headers["Authorization"]="Bearer "+n["key"];
                if(change){ask.Method="POST";ask.ContentLength=0;ask.Headers["X-ONI-Bench"]="1";}
                using(var reply=ask.GetResponse())using(var r=new StreamReader(reply.GetResponseStream(),Encoding.UTF8))
                    return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(r.ReadToEnd());
            }catch(WebException){return null;}catch(IOException){return null;}catch(ArgumentException){return null;}
        }
        // Starts it unless it runs. A second one ends by itself, so two starts at a time do no harm.
        internal Dictionary<string,object> Start(){
            var state=Ask("tray");
            if(state!=null)return state;
            if(!File.Exists(script))throw new InvalidOperationException("app\\service.py is missing beside ONIBench.exe.");
            Directory.CreateDirectory(folder);
            Process p;
            // Its messages go to service.log. cmd is there only for that, because a pipe would end with this program.
            var how=new ProcessStartInfo(Environment.GetEnvironmentVariable("ComSpec"),"/d /s /c \"python -B \""+script+"\" --data \""+folder+"\" 2>> \""+Path.Combine(folder,"service.log")+"\"\""){
                UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=folder};
            try{p=Process.Start(how);}
            catch(System.ComponentModel.Win32Exception e){throw new InvalidOperationException("The background program could not be started. "+e.Message);}
            for(int i=0;i<150;i++){
                Thread.Sleep(100);
                state=Ask("tray");
                if(state!=null)return state;
                if(p.HasExited && p.ExitCode!=3)break;          // 3 is a second one
            }
            throw new InvalidOperationException("The background program did not start. Is Python installed? See service.log in "+folder);
        }
    }

    sealed class Tray : ApplicationContext {
        const string Run=@"Software\Microsoft\Windows\CurrentVersion\Run",Name="ONIBench";
        readonly Service service;
        readonly NotifyIcon icon;
        readonly ToolStripMenuItem line,login;
        readonly System.Windows.Forms.Timer clock=new System.Windows.Forms.Timer(){Interval=2000};
        readonly SynchronizationContext here;
        readonly EventWaitHandle again;
        int seen,lost;
        bool asking,closing;
        string target;                          // what a click on the last notification opens

        internal Tray(Service service,Dictionary<string,object> state,EventWaitHandle again){
            this.service=service;this.again=again;
            seen=Convert.ToInt32(state["last"]);
            var menu=new ContextMenuStrip();
            line=new ToolStripMenuItem((string)state["status"]){Enabled=false};
            login=new ToolStripMenuItem("Start at sign-in",null,delegate{AtSignIn=!AtSignIn;login.Checked=AtSignIn;}){Checked=AtSignIn};
            var open=new ToolStripMenuItem("Open dashboard",null,delegate{Open(null);});
            open.Font=new Font(open.Font,FontStyle.Bold);
            menu.Items.AddRange(new ToolStripItem[]{open,line,new ToolStripSeparator(),login,new ToolStripSeparator(),new ToolStripMenuItem("Exit",null,delegate{Leave();})});
            here=SynchronizationContext.Current??new WindowsFormsSynchronizationContext();
            icon=new NotifyIcon(){Icon=Picture(),ContextMenuStrip=menu,Visible=true};
            icon.MouseClick+=(o,e)=>{if(e.Button==MouseButtons.Left)Open(null);};
            icon.BalloonTipClicked+=delegate{Open(target);};
            Show(state);
            clock.Tick+=delegate{Look();};
            clock.Start();
        }
        static Icon Picture(){
            using(var b=new Bitmap(32,32)){
                using(var g=Graphics.FromImage(b))using(var pen=new Pen(Color.White,3f)){
                    g.SmoothingMode=SmoothingMode.AntiAlias;
                    using(var fill=new SolidBrush(Color.FromArgb(11,107,109)))g.FillRectangle(fill,1,1,30,30);
                    g.DrawLines(pen,new[]{new Point(7,24),new Point(7,11)});            // a cot, like the icon of the page
                    g.DrawLines(pen,new[]{new Point(7,19),new Point(25,19),new Point(25,24)});
                    g.DrawLines(pen,new[]{new Point(11,18),new Point(11,14),new Point(16,14),new Point(16,18)});
                }
                return Icon.FromHandle(b.GetHicon());
            }
        }
        // Only for this user, and only if the user has asked for it here
        static string Command {get{return "\""+Application.ExecutablePath+"\" --quiet";}}
        static bool AtSignIn {
            get{using(var k=Registry.CurrentUser.OpenSubKey(Run))return k!=null && String.Equals(k.GetValue(Name) as string,Command,StringComparison.OrdinalIgnoreCase);}
            set{using(var k=Registry.CurrentUser.CreateSubKey(Run)){if(value)k.SetValue(Name,Command);else k.DeleteValue(Name,false);}}
        }
        void Open(string attempt){
            string address=service.Address;
            if(address==null){Tell("ONI Bench","The background program does not run. Exit and start ONI Bench again.",ToolTipIcon.Error);return;}
            try{Process.Start(new ProcessStartInfo(address+(attempt==null?"":"&attempt="+attempt)){UseShellExecute=true});}
            catch(System.ComponentModel.Win32Exception e){Tell("The browser did not open",e.Message,ToolTipIcon.Error);}
        }
        void Tell(string title,string text,ToolTipIcon kind){icon.ShowBalloonTip(8000,title,String.IsNullOrEmpty(text)?" ":text.Length>250?text.Substring(0,250)+"…":text,kind);}
        void Show(Dictionary<string,object> state){
            line.Text=((string)state["status"]).Replace("&","&&");
            string tip="ONI Bench. "+(string)state["status"];
            icon.Text=tip.Length>63?tip.Substring(0,62)+"…":tip;
        }
        void Look(){
            if(again.WaitOne(0))Open(null);             // somebody started ONIBench.exe once more
            if(asking || closing)return;
            asking=true;
            ThreadPool.QueueUserWorkItem(delegate{
                var state=service.Ask("tray?after="+seen);
                here.Post(delegate{asking=false;if(!closing)Heard(state);},null);
            });
        }
        void Heard(Dictionary<string,object> state){
            if(state==null){
                if(++lost==5){line.Text="The background program does not answer";Tell("ONI Bench stopped","The background program ended. A running attempt goes on. Exit and start ONI Bench again to see it.",ToolTipIcon.Warning);}
                return;
            }
            if(lost>=5)seen=0;
            lost=0;
            Show(state);
            foreach(Dictionary<string,object> n in (System.Collections.IEnumerable)state["items"]){
                target=n["attempt"] as string;
                string kind=(string)n["event"];
                Tell((string)n["title"],(string)n["text"],kind=="technical_failure" || kind=="low_disk"?ToolTipIcon.Warning:ToolTipIcon.Info);
            }
            seen=Convert.ToInt32(state["last"]);
        }
        void Leave(){
            var state=service.Ask("tray");
            if(state!=null && state["active"]!=null && MessageBox.Show("The attempt goes on without ONI Bench, with all of its limits. You get no notifications until you start ONI Bench again.\n\nExit now?","ONI Bench",
                MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return;
            closing=true;
            clock.Stop();
            service.Ask("shutdown",true);
            icon.Visible=false;
            icon.Dispose();
            ExitThread();
        }
    }

    static class Program {
        static string Tag(string folder){
            using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(folder.ToLowerInvariant()))).Replace("-","").Substring(0,16);
        }
        [STAThread]
        static int Main(string[] args){
            string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),@"ONI-Bench\Dashboard"),mode=null;
            for(int i=0;i<args.Length;i++){
                if(args[i]=="--data" && i+1<args.Length)folder=args[++i];
                else if(mode==null && (args[i]=="--quiet" || args[i]=="--status" || args[i]=="--quit"))mode=args[i];
                else{MessageBox.Show("Unknown option "+args[i],"ONI Bench");return 2;}
            }
            folder=Path.GetFullPath(folder).TrimEnd('\\');
            var service=new Service(folder);
            if(mode=="--status" || mode=="--quit"){
                var state=service.Ask(mode=="--quit"?"shutdown":"tray",mode=="--quit");
                Console.WriteLine(new JavaScriptSerializer().Serialize(state));
                return state==null?1:0;
            }
            bool first;
            using(var again=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\ONIBench-"+Tag(folder),out first)){
                if(!first){                             // The one that runs opens the dashboard.
                    if(mode==null)again.Set();
                    return 0;
                }
                Application.EnableVisualStyles();
                try{
                    using(var tray=new Tray(service,service.Start(),again)){
                        if(mode==null)again.Set();
                        Application.Run(tray);
                    }
                    return 0;
                }catch(InvalidOperationException e){MessageBox.Show(e.Message,"ONI Bench",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
            }
        }
    }
}
