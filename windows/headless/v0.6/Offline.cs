#if TEST
// The test executable has no Unity or ONI references. These doubles exercise the real
// bridge state machine. The Harmony test patches only synthetic methods in this process.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using Bench;
using UnityEngine;
namespace FMODUnity {
    static class RuntimeManager {
        public static bool IsInitialized;
        public static FMOD.Studio.System StudioSystem=new FMOD.Studio.System();
    }
}
namespace FMOD {
    enum RESULT {OK,Failed}
    namespace Studio {
        class System {
            public Bus root=new Bus();
            public RESULT getBus(string path,out Bus bus){bus=root;return path=="bus:/"?RESULT.OK:RESULT.Failed;}
        }
        class Bus {
            public bool muted;
            public int writes;
            public RESULT getMute(out bool value){value=muted;return RESULT.OK;}
            public RESULT setMute(bool value){writes++;muted=value;return RESULT.OK;}
        }
    }
}
class KMonoBehaviour {}
namespace KMod {class Manager{} public class UserMod2 {public virtual void OnLoad(HarmonyLib.Harmony h){}}}
namespace STRINGS.UI.FRONTEND.MOD_DIALOGS {
    static class SAVE_GAME_MODS_DIFFER {public const string TITLE="Changed mods",MESSAGE="Changes {0}";}
}
class ConfirmDialogScreen:Obj {
    public bool pause=true,active=true;
    public bool IsActive(){return active;}
    public void OnSelect_OK(){
        if(!active)throw new Exception("Already dismissed");
        active=false;SpeedControlScreen.Instance.Unpause(false);
    }
}
namespace UnityEngine {
    class Obj {public static implicit operator bool(Obj o){return o!=null;}}
    class GameObject:Obj {public void SetActive(bool a){} public T[] GetComponentsInChildren<T>(bool b){return new T[0];}}
    namespace Video {
        enum VideoRenderMode {APIOnly}
        class VideoPlayer {public bool enabled,playOnAwake;public object targetTexture;
            public VideoRenderMode renderMode;public GameObject gameObject=new GameObject();}
    }
    class Time {public static int frameCount;public static float timeScale,captureDeltaTime;}
    namespace Rendering {enum GraphicsDeviceType {Null,Direct3D11}}
    class SystemInfo {public static Rendering.GraphicsDeviceType graphicsDeviceType=Rendering.GraphicsDeviceType.Null;}
    class Camera {public static Action<Camera> onPreCull,onPostRender;}
    enum LogType {Exception,Assert}
    class Debug {public static void LogError(string s){}}
    class Application {
        public static bool isBatchMode=true;
        public static Action<string,string,LogType> logMessageReceived;
        public static int code=-1;
        public static void Quit(int c=0){code=c;}
    }
}
class MainMenu{} class Global{} class Timelapser{} class KPlayerPrefs{} class RetireColonyUtility{}
class LogicCircuitManager {}
class ReportManager {
    public static ReportManager Instance=new ReportManager();
    public enum ReportType {EnergyCreated,OxygenCreated,CaloriesCreated,WorkTime,IdleTime}
    public class Entry {public ReportType reportType;public float Positive,Negative;}
    public class DailyReport {
        public int day;
        public List<Entry> reportEntries=new List<Entry>();
    }
    public DailyReport TodaysReport=new DailyReport();
}
class Util{} class MRTLiquidInterception{} class MainMenuIntroShort{} class VirtualCursorOverlayFix{}
class GameClock:Obj {
    public static GameClock Instance=new GameClock();
    public double clock=1000;
    public double GetTimeAsDouble(){return clock;}
    public int GetCycle(){return (int)clock/600;}
}
class SpeedControlScreen:Obj {
    public static SpeedControlScreen Instance=new SpeedControlScreen();
    public int pauseCount=1;
    public float ultraSpeed=3;
    public bool IsPaused{get{return pauseCount>0;}}
    int speed;
    public void SetSpeed(int index){speed=index+1;}
    public void Pause(bool a,bool b){pauseCount++;Time.timeScale=0;}
    public void Unpause(bool a){pauseCount--;Time.timeScale=IsPaused?0:(speed==3?ultraSpeed:speed);}
}
class ClusterManager:Obj {public static ClusterManager Instance=new ClusterManager();public object activeWorld=new object();}
class CreatureBrain:Obj {}
class Battery:Obj {public double JoulesAvailable=123;}
class Registry<T> {public List<T> Items=new List<T>();}
class Components {
    public static List<int> LiveMinionIdentities=new List<int>(),Crops=new List<int>(),BuildingCompletes=new List<int>();
    public static Registry<Obj> Brains=new Registry<Obj>();
    public static Registry<Battery> Batteries=new Registry<Battery>();
}
class Game:Obj {
    public static Game Instance=new Game();
    public int Calls;
    public float Total;
    static readonly System.Threading.WaitHandle Done=new System.Threading.ManualResetEvent(true);
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    public void SimEveryTick(float dt){
        dt=Math.Min(dt,.2f);
        Calls++;Total+=dt;
        FakeJobs();
    }
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    public void FakeJobs(){if(!Done.WaitOne())throw new Exception("changed barrier result");}
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    public void FakePath(){System.Threading.Thread.SpinWait(100);}
    public bool CanSave(){return true;}
    public bool IsLoading(){return false;}
    public string requested;
    public void StartDelayedSave(string path,bool auto,bool update){
        if(auto||update)throw new Exception("Unwanted save flags");
        requested=path;
    }
}
class SaveGame {
    public struct Header{public int buildVersion;}
    public struct GameInfo{
        public Guid colonyGuid;public int numberOfCycles;
        public bool IsCompatableWithCurrentDlcConfiguration(out HashSet<string> a,out HashSet<string> b){a=b=null;return true;}
    }
}
class SaveLoader {
    public static SaveLoader Instance=new SaveLoader();
    public bool loadedFromSave=true;
    public static string GetActiveSaveFilePath(){return LoadScreen.path;}
    public static SaveGame.GameInfo LoadHeader(string f,out SaveGame.Header header){
        header=new SaveGame.Header{buildVersion=766861};
        return new SaveGame.GameInfo{numberOfCycles=1,colonyGuid=Guid.Empty};
    }
}
class LoadScreen {public static string path;public static void DoLoad(string p){path=p;}}
class Offline {
    const BindingFlags Flags=BindingFlags.Static|BindingFlags.NonPublic;
    static object Call(string n,params object[] args){return typeof(Bridge).GetMethod(n,Flags).Invoke(null,args);}
    static void Set(string n,object value){typeof(Bridge).GetField(n,Flags).SetValue(null,value);}
    static float Incoming(float dt){
        object[] args={dt,null};
        Call("CheckDelta",args);
        return (float)args[1];
    }
    static void Delta(float dt){
        float state=Incoming(dt);
        Call("AfterDelta",Game.Instance,state);
    }
    static void Ok(bool b,string msg){if(!b)throw new Exception(msg);}
    static void Reject(Action a){
        try{a();}catch(IOException){return;}catch(InvalidDataException){return;}
        throw new Exception("Expected rejection");
    }
    static Session s;
    static void Tick(){Set("lastPoll",-10d);Call("Poll");}
    static void Phase(string expected){
        var fields=Runner.Parse(s.Read("status"),System.Diagnostics.Process.GetCurrentProcess().Id);
        Ok(fields[0]==expected,"Expected "+expected+" got "+fields[0]+" "+fields[1]);
    }
    static void DumpFixture(){
        File.WriteAllText(s.At("stop"),"");Tick();Phase("Closed");
        Console.Write(s.Read("advances.csv"));Console.WriteLine("--events--");
        Console.Write(s.Read("events.log"));
    }
    static void Menu(bool probe){
        Bridge.S=s;Set("phase","Boot");Set("stopping",false);Application.code=-1;
        Call("Menu");Set("menuAt",Session.Now-3);Tick();Phase(probe?"Probe":"Ready");
    }
    static void Trial(string test){
        Directory.CreateDirectory(Session.Root);
        string fixture=Path.Combine(Session.Root,"source.sav"),text=new string('t',128);
        File.WriteAllText(fixture,text);
        s=Session.Create(test=="probe"?null:fixture);
        var psi=Runner.LaunchInfo(s);
        string game=Runner.GamePath;
        const string dispatch="-applaunch 457140 ";
        Ok(!psi.UseShellExecute && Path.GetFileName(psi.FileName)=="steam.exe" &&
            psi.Arguments.StartsWith(dispatch+"-batchmode -nographics") && !psi.Arguments.Contains(fixture),"launch options");
        string line="\""+game+"\" "+psi.Arguments.Substring(dispatch.Length);
        string[] gameArgs=Runner.SplitArgs(line);
        Ok(Runner.Matches(s,game,line),"Steam game process match");
        Ok(!Runner.Matches(s,psi.FileName,line) && !Runner.Matches(s,game,line.Replace(s.Id,Guid.NewGuid().ToString("N"))) &&
            !Runner.Matches(s,game,line.Replace("-batchmode","")) && !Runner.Matches(s,game,line.Replace("-nographics","")) &&
            !Runner.Matches(s,game,line+" -logfile C:\\other.log") &&
            !Runner.Matches(s,game,line.Replace("Player.log","Other.log")),"session mismatch");
        Reject(()=>Runner.Parse("Ready|note|5|Direct3D11|0|0|0|0|0|0|0|0|0|0|0|0|0|0|normal|Standard|0|0|0",5));
        Reject(()=>Runner.Parse("Ready|note|5|Null|0|0|0|0|0|0|0|0|0|0|0|0|0|0|normal|Standard|0|0|0",6));
        if(test=="device"){
            using(var ui=new Runner()){
                Ok(ui.Controls.Count>=17,"controls missing");
                var modes=(System.Windows.Forms.ComboBox)typeof(Runner).GetField("mode",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(ui);
                Ok(modes.Text=="Standard" && modes.Items.Count==3,"mode selector");
                modes.SelectedIndex=2;Ok(modes.Text=="Uncapped","fixed selection");
            }
            Ok(!Runner.CompanionEnabled("{\"mods\":[{\"staticID\":\"Duc.BenchHeadless\",\"enabled\":false}]}"),"disabled mod");
            Ok(Runner.CompanionEnabled("{\"mods\":[{\"staticID\":\"Duc.BenchHeadless\",\"enabledForDlc\":[\"EXPANSION1_ID\"]}]}"),"enabled mod");
            Reject(()=>Runner.CompanionEnabled("{\"mod_load_in_progress\":true,\"mods\":[]}"));
            SystemInfo.graphicsDeviceType=UnityEngine.Rendering.GraphicsDeviceType.Direct3D11;
            Application.isBatchMode=false;Bridge.Connect(null,gameArgs);Ok(Application.code<0,"normal launch modified");
            Application.isBatchMode=true;new Bridge().OnLoad(null);Ok(Application.code<0,"unrelated batch modified");
            Bridge.Connect(null,gameArgs);Phase("Error");return;
        }
        Menu(test=="probe");
        if(test=="audio"){
            var bus=FMODUnity.RuntimeManager.StudioSystem.root;
            FMODUnity.RuntimeManager.IsInitialized=true;
            Call("ConfigureAudio");Call("CheckAudio");
            Ok(bus.writes==0,"normal audio changed");
            File.WriteAllText(s.At("mute"),"1");Call("ConfigureAudio");
            FMODUnity.RuntimeManager.IsInitialized=false;
            Call("CheckAudio");Call("Report");
            Ok(bus.writes==0 && s.Read("status").Split('|')[18]=="unavailable","missing FMOD");
            FMODUnity.RuntimeManager.IsInitialized=true;
            Set("nextAudioCheck",0d);Tick();Call("CheckAudio");Call("Report");
            Ok(bus.writes==1 && bus.muted && s.Read("status").Split('|')[18]=="muted","headless mute");
            bus.muted=false;Call("CheckAudio");Ok(bus.muted && bus.writes==2,"reapply mute");return;
        }
        if(test=="probe"){
            s.Send("load");Tick();Phase("Probe");Ok(LoadScreen.path==null,"Probe loaded save");
            File.WriteAllText(s.At("stop"),"");Tick();Phase("Closed");return;
        }
        Ok(File.ReadAllText(s.Input)==text,"copy");
        Reject(()=>Session.CopyInput(fixture,s.Input));
        Reject(()=>s.CheckDestination(fixture,false,false));
        Reject(()=>s.CheckDestination(s.Partial,true,false));
        Reject(()=>s.CheckDestination(s.Partial,false,true));
        s.Send("load");Reject(()=>s.Send("save"));Tick();Phase("Loading");
        Ok(LoadScreen.path==s.Input && (bool)Call("CheckLoad",s.Input),"load copy");
        Call("AfterLoad",true);
        var dialog=new ConfirmDialogScreen();
        var speed=SpeedControlScreen.Instance;
        if(test=="notice" || test=="blocked" || test=="callback"){
            speed.Pause(false,false);
            Call("PauseTrace",speed,typeof(SpeedControlScreen).GetMethod("Pause"));
            Call("BeginNotice",test=="blocked"?"Other warning":"Changed mods","Changes {0}");
            Call("Popup",dialog,"Changes BenchSpeed and Bench Headless",test=="callback"?(Action)delegate{}:null,
                null,null,"Changed mods");
            Call("EndNotice");
        }
        for(int i=0;i<6;i++)Call("GameTick");
        if(test=="blocked" || test=="callback"){
            Phase("Blocked");
            foreach(string cmd in new[]{"ack-mods","advance 5 1","save"}){
                s.Send(cmd);Tick();Phase("Blocked");
            }
            Ok(speed.pauseCount==2 && dialog.active && Game.Instance.requested==null && Application.code<0,
                "Unrelated modal bypassed");
            File.WriteAllText(s.At("stop"),"");Tick();Phase("Closed");return;
        }
        if(test=="notice"){
            Phase("Review");
            Ok(s.Read("mod-notice.txt").Contains("BenchSpeed"),"missing notice");
            s.Send("advance 5 1");Tick();Phase("Review");
            s.Send("save");Tick();Phase("Review");
            Ok(speed.pauseCount==2 && dialog.active && Game.Instance.requested==null,"review bypassed");
            speed.Pause(false,false);
            s.Send("ack-mods");Tick();Phase("Blocked");Ok(dialog.active,"extra pause ignored");
            speed.Unpause(false);Tick();Phase("Review");
            s.Send("ack-mods");Tick();Phase("Paused");
            Ok(speed.pauseCount==1 && !dialog.active && Time.timeScale==0,"acknowledgement must leave game paused");
        }
        Phase("Paused");
        if(test=="sharing"){
            // Somebody reads the status without allowing that it is replaced
            Func<string,FileStream> hold=name=>new FileStream(s.At(name),FileMode.Open,FileAccess.Read,FileShare.ReadWrite);
            var reader=hold("status");double began=Session.Now;
            var leave=new System.Threading.Timer(x=>reader.Dispose(),null,80,System.Threading.Timeout.Infinite);
            Set("note","after the reader");Call("Report");
            Ok(Session.Now-began>.05 && s.Read("status").Contains("after the reader"),"did not wait for the reader");
            leave.Dispose();
            s.Send("advance 5 1");reader=hold("status");
            leave=new System.Threading.Timer(x=>reader.Dispose(),null,80,System.Threading.Timeout.Infinite);
            Tick();Phase("Running");leave.Dispose();
            s.Send("pause");Tick();Phase("Paused");
            // Any other failure is not tried again
            Directory.CreateDirectory(s.At("taken"));began=Session.Now;
            Reject(()=>s.Publish("taken","x"));Ok(Session.Now-began<.2,"tried another failure again");Directory.Delete(s.At("taken"));
            Ok(Application.code<0,"ended too early");
            // And a reader that stays still ends the session, soon
            began=Session.Now;
            using(hold("status")){Set("lastReport",-10d);Tick();}
            Ok(Session.Now-began>=.25 && Session.Now-began<2 && Application.code==1 && speed.IsPaused,"a file that stays in use");return;
        }
        s.Send("advance 5 1");File.SetLastWriteTimeUtc(s.At("command"),DateTime.UtcNow.AddSeconds(-20));
        Tick();Phase("Paused");
        foreach(string bad in new[]{"advance -1 3","advance 601 3","advance 1 9","advance 1 4","advance 1 11","advance 0 1","advance 60 2 extra"}){
            int a,b;string mode;Ok(!Session.Advance(bad,out a,out b,out mode),"bad command");
        }
        foreach(string bad in new[]{"advance 5 10 Uncapped","advance 5 1 unknown","advance 5 1 Standard extra"}){
            s.Send(bad);Tick();Phase("Paused");Ok(speed.IsPaused,"bad mode advanced");
        }
        if(test=="harmony"){
            var h=new HarmonyLib.Harmony("bench.synthetic.delta");
            var target=typeof(Game).GetMethod("SimEveryTick");
            h.Patch(target,new HarmonyLib.HarmonyMethod(typeof(Bridge),"CheckDelta"),
                new HarmonyLib.HarmonyMethod(typeof(Bridge),"AfterDelta"));
            Set("simulate",Delegate.CreateDelegate(typeof(Action<Game,float>),target));
            Timing.Patch(h,typeof(Game).GetMethod("FakeJobs"),"JobManager.Run",true);
            Timing.Patch(h,typeof(Game).GetMethod("FakePath"),"AsyncPathProber+WorkOrder.Execute",false);
            typeof(Timing).GetField("enabled",Flags).SetValue(null,true);
            s.Send("advance 5 10 Substepping");Tick();Phase("Running");
            var gameObject=Game.Instance;
            gameObject.SimEveryTick(.53f);
            var worker=new System.Threading.Thread(gameObject.FakePath);
            worker.Start();worker.Join();
            Ok(gameObject.Calls==3 && Math.Abs(gameObject.Total-.53f)<.00001,"original argument lost");
            using(var proc=System.Diagnostics.Process.GetCurrentProcess())Runner.SampleThreads(proc,s,1);
            s.Send("pause");Tick();Phase("Paused");
            var row=s.Read("status").Split('|');
            Ok(row[20]=="2" && row[21]=="0.330000" && row[17]=="0.000000","live patch recovery");
            var metrics=File.ReadAllLines(s.At("profile-1.csv"));
            Ok(metrics.Length==3 && metrics[1].Contains(",0,JobManager.Run,3,") &&
                metrics[2].Contains(",0,JobManager.WaitOne,3,"),"profile hooks");
            var main=metrics[1].Split(',')[1];
            var pathRow=File.ReadAllLines(s.At("paths-1.csv"))[1].Split(',');
            Ok(pathRow[1]!=main && pathRow[2]=="1","worker path timing");
            Ok(s.Read("threads.csv").Contains(","+main+","),"main thread sample");
            gameObject.SimEveryTick(.53f);
            Ok(gameObject.Calls==4,"paused replay");
            s.Send("advance 5 10 Standard");Tick();Phase("Running");
            gameObject.SimEveryTick(.53f);
            s.Send("pause");Tick();Phase("Paused");
            Ok(gameObject.Calls==5 && s.Read("profile-2.csv").Contains(",0,JobManager.Run,1,"),"profile reset");
            return;
        }
        if(test=="substeps" || test=="boundary" || test=="extraerror" || test=="subfixture"){
            int calls=0;
            Set("simulate",new Action<Game,float>((instance,dt)=>{
                if(test=="extraerror")throw new Exception("synthetic step fault");
                calls++;Ok(calls<=3 && dt>0 && dt<=.2f,"unbounded substep");
                float state=Incoming(dt);GameClock.Instance.clock+=dt;
                Call("AfterDelta",instance,state);
            }));
            s.Send("advance 5 10 Substepping");Tick();Phase("Running");
            if(test=="subfixture"){
                GameClock.Instance.clock+=4.81;
                Delta(.4f);
                Call("GameTick");Phase("Paused");DumpFixture();return;
            }
            if(test=="boundary")GameClock.Instance.clock+=4.81;
            Delta(.85f);
            if(test=="extraerror"){
                Phase("Error");Ok(speed.IsPaused && speed.ultraSpeed==3,"failed substep cleanup");return;
            }
            if(test=="boundary"){
                Call("GameTick");Phase("Paused");Ok(calls==1,"ran past target");return;
            }
            Delta(.325f);Delta(.1f);
            s.Send("pause");Tick();Phase("Paused");
            var values=s.Read("status").Split('|');
            Ok(calls==3 && values[20]=="3" && values[21]=="0.525000" && values[17]=="0.250000","excess accounting");
            s.Send("advance 5 10 Standard");Tick();Phase("Running");
            Delta(.85f);
            s.Send("pause");Tick();Phase("Paused");
            Ok(calls==3 && s.Read("status").Split('|')[17]=="0.650000","standard mode changed");return;
        }
        if(test.StartsWith("fixed")){
            Time.captureDeltaTime=.04f;
            var today=ReportManager.Instance.TodaysReport;
            var power=new ReportManager.Entry{reportType=ReportManager.ReportType.EnergyCreated,Positive=40,Negative=-3};
            today.reportEntries.Add(power);
            s.Send("advance 1 1 Uncapped");Tick();Phase("Running");
            Ok(Time.captureDeltaTime==.2f && Time.timeScale==1,"fixed interval not set");
            Delta(0f);Call("GameTick");
            if(test=="fixedcancel"){File.WriteAllText(s.At("stop"),"");Tick();Phase("Closed");}
            else if(test=="fixedmanual"){s.Send("pause");Tick();Phase("Paused");}
            else if(test=="fixedtimeout"){Set("deadline",Session.Now-1);Tick();Phase("Paused");}
            else if(test=="fixeddrift"){Delta(.1f);Call("GameTick");Phase("Error");}
            else if(test=="fixedclock"){Time.captureDeltaTime=.1f;Call("GameTick");Phase("Error");}
            else{
                power.Positive+=13;power.Negative-=4;
                var tomorrow=new ReportManager.DailyReport{day=1};
                tomorrow.reportEntries.Add(new ReportManager.Entry{reportType=ReportManager.ReportType.EnergyCreated,Positive=2});
                ReportManager.Instance.TodaysReport=tomorrow;
                for(int i=0;i<5;i++){
                    Delta(.2f);Call("Step",.2f);
                    Call("LogicTick",true);Call("LogicTick",false);Call("LogicTick",false);
                    GameClock.Instance.clock+=.2;Call("GameTick");
                }
                Phase("Paused");
                var a=File.ReadAllLines(s.At("advances.csv"))[1].Split(',');
                Ok(a[25]=="Uncapped" && a[28]=="10" && a[31]=="15.000000" && a[32]=="4.000000","daily rollover");
                if(test=="fixedfixture")DumpFixture();
            }
            Ok(Time.captureDeltaTime==.04f && speed.IsPaused,"capture interval leaked");return;
        }
        if(test=="rates" || test=="fixture"){
            Components.Brains.Items.Add(new CreatureBrain());Components.Batteries.Items.Add(new Battery());
            foreach(int rate in new[]{6,10,3,2,1}){
                s.Send("advance 600 "+rate);Tick();Phase("Running");
                Ok(Time.timeScale==rate && speed.ultraSpeed==Math.Max(3,rate),"rate mapping");
                Delta(.2f);Delta(.325f);Call("Step",0f);Call("Step",.2f);
                GameClock.Instance.clock+=600.02;Call("GameTick");Phase("Paused");
                Ok(speed.ultraSpeed==3 && speed.pauseCount==1 && Time.timeScale==0,"restore at target");
                string[] a=s.Read("status").Split('|');
                Ok(a[11]=="1" && a[12]=="1" && a[16]==rate.ToString() && a[17]=="0.125000","timing");
            }
            var rows=File.ReadAllLines(s.At("advances.csv"));
            Ok(rows.Length==6 && rows[2].Split(',').Length==38 && rows[2].StartsWith("2,Target reached,10,") &&
                rows[2].Contains(",0,1,0,0,123.000000,Standard,"),"advance metrics");
            if(test=="fixture")DumpFixture();
            return;
        }
        if(test=="cancel" || test=="drift" || test=="timeout" || test=="manual" || test=="nativepause"){
            speed.ultraSpeed=3.5f;
            s.Send("advance 60 10");Tick();Phase("Running");
            if(test=="cancel"){File.WriteAllText(s.At("stop"),"");Tick();Phase("Closed");}
            if(test=="drift"){Time.timeScale=6;Call("GameTick");Phase("Error");}
            if(test=="timeout"){Set("deadline",Session.Now-1);Tick();Phase("Paused");}
            if(test=="manual"){s.Send("pause");Tick();Phase("Paused");}
            if(test=="nativepause"){speed.Pause(false,false);Call("GameTick");Phase("Paused");}
            Ok(speed.ultraSpeed==3.5f && speed.pauseCount==1 && Time.timeScale==0,"failed restore");return;
        }
        s.Send("advance 600 3");Tick();Phase("Running");
        Ok(Time.timeScale==3,"speed");
        if(test=="heartbeat"||test=="camera"){
            if(test=="heartbeat")File.SetLastWriteTimeUtc(s.At("heartbeat"),DateTime.UtcNow.AddSeconds(-10));
            else Call("Count",new Camera());
            Tick();Phase("Error");Ok(SpeedControlScreen.Instance.IsPaused && Application.code==1,"fail safe");return;
        }
        s.Send("pause");Tick();Phase("Paused");
        s.Send("advance 5 1");Tick();Phase("Running");
        GameClock.Instance.clock+=5.01;Call("GameTick");Phase("Paused");
        Ok(SpeedControlScreen.Instance.pauseCount==1,"unbalanced pause");
        s.Send("save");Tick();Phase("Saving");Ok(Game.Instance.requested==s.Partial,"save path");
        Ok((bool)Call("CheckSave",s.Partial,false,false,null),"save guard");
        File.WriteAllText(s.Partial,text+"new");Call("AfterSave",s.Partial);Time.frameCount+=5;Tick();Phase("Closed");
        Ok(File.ReadAllText(s.Output)==text+"new" && File.ReadAllText(fixture)==text && Application.code==0,"output");
        Reject(()=>s.CheckDestination(s.Partial,false,false));
    }
    [STAThread]
    public static void Main(string[] args){
        AppDomain.CurrentDomain.AssemblyResolve+=delegate(object sender,ResolveEventArgs e){
            if(new AssemblyName(e.Name).Name=="0Harmony")
                return Assembly.LoadFrom(Path.Combine(Runner.GameFolder,@"OxygenNotIncluded_Data\Managed\0Harmony.dll"));
            return null;
        };
        try{Trial(args[0]);Console.WriteLine("PASS "+args[0]);}
        finally{
            if(s!=null && Directory.Exists(s.Folder)){
                foreach(var f in Directory.GetFiles(s.Folder))File.Delete(f);
                Directory.Delete(s.Folder);
            }
            File.Delete(Path.Combine(Session.Root,"source.sav"));Directory.Delete(Session.Root);
        }
    }
}
#endif
