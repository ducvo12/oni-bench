using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Linq;
using HarmonyLib;
using UnityEngine;
using UnityEngine.Video;

namespace Bench {
    public sealed class Bridge : KMod.UserMod2 {
        internal static Session S;
        static string active;
        static int callbacks;
        static bool loading,writing,loaded;
        static SaveGame.GameInfo source;
        static Harmony hooks;
        static string phase="Boot",note="";
        static double menuAt,deadline,lastPoll,lastReport,started,startGame,goal,wall,elapsed;
        static int frames,savedAt=-1,readyFrames,steps,clamps;
        static SpeedControlScreen accelerated;
        static float originalUltra;
        static int requested,trial;
        static double clipped,nextAudioCheck,cpuStart;
        const float Slice=.2f;
        static string engine=Session.Standard;
        static int extra,logicTicks,deltaSamples;
        static double recovered,inputSeconds;
        static bool nested,ownsCapture;
        static float priorCapture;
        static System.Action<Game,float> simulate;
        static bool quiet;
        static string audioState="normal",initial;
        static bool stopping;
        static string fault;
        static ConfirmDialogScreen notice;
        static bool inModNotice;
        static string noticeText;
        static readonly FieldInfo pauseCount=AccessTools.Field(typeof(SpeedControlScreen),"pauseCount");
        static int Depth(SpeedControlScreen speed){return (int)pauseCount.GetValue(speed);}
        // Only the informational save-mod notice can be reviewed in the controller.
        // Preserve ONI's own screen, pause ownership and OK handler.
        static void BeginNotice(string __0,string __1){
            inModNotice=phase=="Loading" && loading && !stopping &&
                __0==(string)STRINGS.UI.FRONTEND.MOD_DIALOGS.SAVE_GAME_MODS_DIFFER.TITLE &&
                __1==(string)STRINGS.UI.FRONTEND.MOD_DIALOGS.SAVE_GAME_MODS_DIFFER.MESSAGE;
        }
        static void EndNotice(){inModNotice=false;}
        static void Popup(ConfirmDialogScreen __instance,string __0,System.Action __1,System.Action __2,System.Action __4,string __5){
            if(!inModNotice || __1!=null || __2!=null || __4!=null || String.IsNullOrEmpty(__0) ||
                __5!=(string)STRINGS.UI.FRONTEND.MOD_DIALOGS.SAVE_GAME_MODS_DIFFER.TITLE)return;
            notice=__instance;
            noticeText=__5+Environment.NewLine+Environment.NewLine+__0;
        }
        static bool CanReview(SpeedControlScreen speed){
            return notice && notice.IsActive() && notice.pause && Depth(speed)==2;
        }
        static void DescribePause(SpeedControlScreen speed){
            int depth=Depth(speed);
            if(CanReview(speed)){
                S.Publish("mod-notice.txt",noticeText);
                phase="Review";note="ONI paused for a mod list change. Click Review mods to read the notice.";
            }else if(depth!=1 || (notice && notice.IsActive())){
                phase="Blocked";note="ONI has "+depth+" pause requests. See pauses.log. Stop without saving if this persists.";
            }else{
                phase="Paused";note="Colony paused. Awaiting an advance command.";
            }
        }
        static void PauseTrace(SpeedControlScreen __instance,MethodBase __originalMethod){
            if(!loading || stopping)return;
            try{
                File.AppendAllText(S.At("pauses.log"),System.DateTime.UtcNow.ToString("o")+" "+phase+" "+
                    __originalMethod.Name+" depth="+Depth(__instance)+Environment.NewLine+
                    new System.Diagnostics.StackTrace(1,false).ToString()+Environment.NewLine);
            }catch(IOException){}
        }
        static double Clock {get{return GameClock.Instance?GameClock.Instance.GetTimeAsDouble():0;}}
        static bool NullDevice {get{return Application.isBatchMode &&
            SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Null;}}
        static void Require(bool ok,string msg){if(!ok)throw new InvalidOperationException(msg);}
        static void Hook(Type type,string method,string before,string after=null,params Type[] args){
            var target=type.GetMethods(BindingFlags.Static|BindingFlags.Instance|BindingFlags.NonPublic|
                BindingFlags.Public|BindingFlags.DeclaredOnly).Single(m=>m.Name==method && !m.IsGenericMethod &&
                    (args.Length==0||m.GetParameters().Select(p=>p.ParameterType).SequenceEqual(args)));
            hooks.Patch(target,before==null?null:new HarmonyMethod(typeof(Bridge),before),
                after==null?null:new HarmonyMethod(typeof(Bridge),after));
        }
        static bool Skip(){return false;}
        static void VideoGuard(GameObject __0){
            if(!__0)return;
            foreach(var v in __0.GetComponentsInChildren<VideoPlayer>(true)){
                v.playOnAwake=false; v.enabled=false;
                v.targetTexture=null;
                v.renderMode=VideoRenderMode.APIOnly;
                if(v.gameObject!=__0)v.gameObject.SetActive(false);
            }
        }
        static bool ReadPath(ref string __result){
            if(!loading)return true;
            __result=active;return false;
        }
        static bool CheckLoad(string __0){
            if(!stopping && loading && !loaded && phase=="Loading" && __0==S.Input &&
                !S.Cancelled && S.Fresh("heartbeat",5))return true;
            Fail("Blocked unexpected colony load");return false;
        }
        static void AfterLoad(bool __result){
            if(!__result){Fail("ONI rejected the save copy");return;}
            loaded=true;
        }
        static bool CheckSave(string __0,bool __1,bool __2,ref string __result){
            try{
                Require(writing && phase=="Saving" && !stopping && !S.Cancelled && S.Fresh("heartbeat",5)
                    && SpeedControlScreen.Instance.IsPaused && callbacks==0 && fault==null,"Unrequested or unsafe save");
                S.CheckDestination(__0,__1,__2);
                writing=false;
                return true;
            }catch(Exception e){__result=null;Fail(e.Message);return false;}
        }
        static void AfterSave(string __result){
            if(stopping)return;
            if(phase!="Saving"||__result!=S.Partial){Fail("Native save failed");return;}
            savedAt=Time.frameCount;
        }
        static void Menu(){
            if(stopping)return;
            if(phase!="Boot"){Fail("Unexpected return to menu");return;}
            menuAt=Session.Now; phase="Menu"; note="Null graphics confirmed. Waiting for menu to settle.";
        }
        static void Count(Camera c){callbacks++;}
        static void Notice(string msg,string trace,LogType type){
            if(type==LogType.Exception || type==LogType.Assert)
                System.Threading.Interlocked.CompareExchange(ref fault,msg,null);
        }
        public override void OnLoad(Harmony harmony){
            Connect(harmony,Environment.GetCommandLineArgs());
        }
        internal static void Connect(Harmony harmony,string[] args){
            if(!Application.isBatchMode)return;
            S=Session.FromArgs(args);
            if(S==null)return;
            try{
                S.Validate();
                Require(S.Fresh("heartbeat",5)&&!S.Cancelled,"Missing controller");
                Require(NullDevice,"Graphics device is "+SystemInfo.graphicsDeviceType+" instead of Null");
                using(var claim=new FileStream(S.At("attached"),FileMode.CreateNew,FileAccess.Write,FileShare.Read))
                using(var writer=new StreamWriter(claim))writer.WriteLine(System.Diagnostics.Process.GetCurrentProcess().Id);
                hooks=harmony;
                ConfigureAudio();
                if(quiet)Hook(typeof(Global),"InitializeGlobalSound",null,"CheckAudio");
                Hook(typeof(SaveLoader),"Save","CheckSave","AfterSave",typeof(string),typeof(bool),typeof(bool));
                Hook(typeof(SaveLoader),"Load","CheckLoad","AfterLoad",typeof(string));
                Hook(typeof(SaveLoader),"SetActiveSaveFilePath","Skip");
                Hook(typeof(SaveLoader),"GetActiveSaveFilePath","ReadPath");
                Hook(typeof(MainMenu),"ResumeGame","Skip");
                Hook(typeof(GameClock),"DoAutoSave","Skip");
                Hook(typeof(RetireColonyUtility),"SaveColonySummaryData","Skip");
                Hook(typeof(KPlayerPrefs),"Save","Skip");
                Hook(typeof(VirtualCursorOverlayFix),"Awake","Skip");
                Hook(typeof(MainMenu),"SpawnVideoScreen","Skip");
                Hook(typeof(MainMenuIntroShort),"OnSpawn","Skip");
                Hook(typeof(MRTLiquidInterception),"Start","Skip");
                Hook(typeof(Util),"KInstantiateUI","VideoGuard",null,typeof(GameObject),typeof(GameObject),typeof(bool));
                foreach(string name in new[]{"SaveScreenshot","SaveColonyPreview","Update","OnNewDay","OnResize","RefreshRenderTextureSize"})
                    Hook(typeof(Timelapser),name,"Skip");
                Hook(typeof(MainMenu),"OnSpawn",null,"Menu");
                Hook(typeof(KMod.Manager),"NotifyDialog","BeginNotice","EndNotice");
                Hook(typeof(ConfirmDialogScreen),"PopupConfirmDialog",null,"Popup");
                Hook(typeof(SpeedControlScreen),"Pause",null,"PauseTrace");
                Hook(typeof(SpeedControlScreen),"Unpause",null,"PauseTrace");
                Hook(typeof(Global),"Update",null,"Poll");
                Hook(typeof(Game),"Update",null,"GameTick");
                Hook(typeof(Game),"UnsafeSim200ms",null,"Step");
                Hook(typeof(Game),"SimEveryTick","CheckDelta","AfterDelta",typeof(float));
                simulate=(System.Action<Game,float>)Delegate.CreateDelegate(typeof(System.Action<Game,float>),
                    AccessTools.Method(typeof(Game),"SimEveryTick",new[]{typeof(float)}));
                Hook(typeof(LogicCircuitManager),"PropagateSignals",null,"LogicTick",typeof(bool));
                if(File.Exists(S.At("profile")))Timing.Install(hooks);
                Camera.onPreCull+=Count;Camera.onPostRender+=Count;
                Application.logMessageReceived+=Notice;
                deadline=Session.Now+150;
                note="Bridge loaded. Waiting for main menu.";
                Report();
            }catch(Exception e){Fail(e.ToString());}
        }
        static void ConfigureAudio(){
            quiet=File.Exists(S.At("mute"));
            audioState=quiet?"pending":"normal";
        }
        // Only called after the Null graphics and controller checks. No saved volume settings.
        static void CheckAudio(){
            if(!quiet || stopping)return;
            nextAudioCheck=Session.Now+1;
            audioState="unavailable";
            try{
                if(!FMODUnity.RuntimeManager.IsInitialized)return;
                FMOD.Studio.Bus bus;
                bool muted;
                if(FMODUnity.RuntimeManager.StudioSystem.getBus("bus:/",out bus)!=FMOD.RESULT.OK ||
                    bus.getMute(out muted)!=FMOD.RESULT.OK)return;
                if(!muted && bus.setMute(true)!=FMOD.RESULT.OK)return;
                if(bus.getMute(out muted)==FMOD.RESULT.OK && muted)audioState="muted";
            }catch(Exception){audioState="unavailable";}
        }
        static void Step(float __0){if(phase=="Running" && __0>0)steps++;}
        static void LogicTick(bool __0){
            // ONI passes true on topology rebuilds and false for timed propagation.
            if(phase=="Running" && !__0)logicTicks++;
        }
        static void CheckDelta(float __0,out float __state){
            // ONI stores the clamped value back into dt. Harmony keeps __state per invocation.
            __state=__0;
            if(phase!="Running" || nested)return;
            inputSeconds+=__0;
            if(__0>Slice){clamps++;clipped+=(double)__0-Slice;}
            // The first frame may already have been sampled by Unity while paused.
            if(engine==Session.Uncapped && deltaSamples>0 &&
                !(Math.Abs(__0-Slice)<.0001f) && !SpeedControlScreen.Instance.IsPaused)
                System.Threading.Interlocked.CompareExchange(ref fault,"Unexpected fixed delta "+Session.F(__0),null);
            deltaSamples++;
        }
        static void AfterDelta(Game __instance,float __state){
            if(nested || phase!="Running" || engine!=Session.Substepping || __state<=Slice)return;
            // Leave the original ONI call and sub-tick loop intact. Only replay the excess.
            nested=true;
            try{
                double left=(double)__state-Slice;
                for(int i=0;i<2 && left>0.000001;i++){
                    var speed=SpeedControlScreen.Instance;
                    double now=Session.Now;
                    if(stopping || phase!="Running" || !speed || speed.IsPaused || fault!=null ||
                       callbacks!=0 || now>=deadline || now-lastPoll>=5 || Clock>=goal ||
                       Math.Abs(Time.timeScale-requested)>.001)break;
                    float dt=(float)Math.Min(left,Slice);
                    simulate(__instance,dt);
                    extra++;recovered+=dt;left-=dt;
                    clipped=Math.Max(0,clipped-dt);
                }
            }catch(Exception e){Fail(e.ToString());}
            finally{nested=false;}
        }
        static void Hold(){
            var speed=SpeedControlScreen.Instance;
            try{if(speed && !speed.IsPaused)speed.Pause(false,false);}
            finally{
                if(accelerated)accelerated.ultraSpeed=originalUltra;
                accelerated=null;
                if(ownsCapture){
                    Time.captureDeltaTime=priorCapture;
                    Require(Math.Abs(Time.captureDeltaTime-priorCapture)<.00001f,"Could not restore Unity clock");
                    ownsCapture=false;
                }
            }
        }
        static void Fail(string reason){
            if(stopping)return;
            stopping=true; phase="Error";note=reason;
            Timing.Cancel();
            try{Hold();}catch{}
            try{if(S!=null){S.Validate();Report();}}catch{}
            Debug.LogError("BenchHeadless: "+reason);
            Application.Quit(1);
        }
        static void Close(string message){
            Timing.Cancel();
            Hold();phase="Closed";note=message;
            Report();stopping=true;Application.Quit();
        }
        static void Report(){
            var now=Session.Now;
            double dt=phase=="Running"?now-started:wall;
            double progress=phase=="Running"?Clock-startGame:elapsed;
            string line=String.Join("|",new[]{
                phase,note.Replace('|',' ').Replace('\n',' ').Replace('\r',' '),
                System.Diagnostics.Process.GetCurrentProcess().Id.ToString(),SystemInfo.graphicsDeviceType.ToString(),
                callbacks.ToString(),Session.F(Clock),GameClock.Instance?GameClock.Instance.GetCycle().ToString():"-",
                GameClock.Instance?Components.LiveMinionIdentities.Count.ToString():"-",
                Session.F(dt),Session.F(progress),frames.ToString(),steps.ToString(),clamps.ToString(),
                SpeedControlScreen.Instance && SpeedControlScreen.Instance.IsPaused?"paused":"-",
                Session.F(Time.timeScale),Session.F(goal),requested.ToString(),Session.F(clipped),audioState,
                engine,extra.ToString(),Session.F(recovered),logicTicks.ToString()});
            S.Publish("status",line);
            File.AppendAllText(S.At("events.log"),System.DateTime.UtcNow.ToString("o")+"|"+line+Environment.NewLine);
            lastReport=now;
        }
        static void CheckStop(){
            Require(NullDevice && callbacks==0,"Unexpected graphics device or camera activity");
            Require(fault==null,"ONI exception: "+fault);
            Require(S.Fresh("heartbeat",5),"Controller heartbeat expired");
            if(S.Cancelled)Close("Stopped by controller");
        }
        static void Poll(){
            if(stopping)return;
            try{
                double now=Session.Now;
                if(now-lastPoll<.10)return;
                lastPoll=now;
                CheckStop();if(stopping)return;
                if(quiet && now>=nextAudioCheck)CheckAudio();
                if(phase=="Menu" && now-menuAt>=2){
                    phase=S.Read("mode")=="probe"?"Probe":"Ready";
                    note=phase=="Probe"?"Menu reached. No colony loaded.":"Ready to load the isolated copy.";
                    deadline=0;Report();
                }
                if(deadline>0 && now>deadline){
                    if(phase=="Running")PauseTrial("Wall time limit reached");
                    else throw new TimeoutException(phase+" timed out. Check Player.log.");
                }
                if(phase=="Saving" && savedAt>=0 && Time.frameCount-savedAt>=4){
                    SaveGame.Header header;
                    var info=SaveLoader.LoadHeader(S.Partial,out header);
                    Require(info.colonyGuid==source.colonyGuid && header.buildVersion==766861 &&
                        info.numberOfCycles>=source.numberOfCycles,"Output header mismatch");
                    S.Finish();Close("Saved "+Path.GetFileName(S.Output)+" (header checked).");return;
                }
                string cmd=S.Take();
                if(cmd!=null){Command(cmd);Report();}
                if(phase=="Blocked" && SpeedControlScreen.Instance && SpeedControlScreen.Instance.IsPaused){
                    if(Depth(SpeedControlScreen.Instance)==1 || CanReview(SpeedControlScreen.Instance)){
                        DescribePause(SpeedControlScreen.Instance);
                        if(phase!="Blocked")Report();
                    }
                }
                if(now-lastReport>=.5)Report();
            }catch(Exception e){Fail(e.ToString());}
        }
        static void Command(string cmd){
            if(phase=="Ready" && cmd=="load"){
                S.Validate();
                Require((File.GetAttributes(S.Input)&FileAttributes.ReparsePoint)==0,"Invalid input");
                SaveGame.Header header;
                source=SaveLoader.LoadHeader(S.Input,out header);
                Require(header.buildVersion>0 && header.buildVersion<=766861,"Invalid or newer save");
                HashSet<string> add,remove;
                Require(source.IsCompatableWithCurrentDlcConfiguration(out add,out remove),"DLC mismatch");
                phase="Loading";note="Loading Input.sav"; deadline=Session.Now+180;
                active=S.Input; loading=true;
                LoadScreen.DoLoad(active);return;
            }
            if(phase=="Running" && cmd=="pause"){PauseTrial("Paused by controller");return;}
            if(phase=="Review"){
                var screen=SpeedControlScreen.Instance;
                if(cmd!="ack-mods")return;
                if(!CanReview(screen) || S.Read("mod-notice.txt")!=noticeText){
                    DescribePause(screen);return;
                }
                var dialog=notice;
                dialog.OnSelect_OK();
                Hold();
                DescribePause(screen);
                return;
            }
            if(phase!="Paused"){note="Command ignored in "+phase;return;}
            var speed=SpeedControlScreen.Instance;
            Require(speed && speed.IsPaused && !Game.Instance.IsLoading(),"Colony is not paused");
            if(Depth(speed)!=1 || (notice && notice.IsActive())){DescribePause(speed);return;}
            if(cmd=="save"){
                Require(Game.Instance.CanSave(),"Game cannot save yet");
                S.CheckDestination(S.Partial,false,false);
                phase="Saving";note="Writing a new local save";deadline=Session.Now+60;writing=true;
                Game.Instance.StartDelayedSave(S.Partial,false,false);return;
            }
            int seconds,rate;string selected;
            if(!Session.Advance(cmd,out seconds,out rate,out selected)){note="Expired or invalid command";return;}
            engine=selected;
            if(engine==Session.Uncapped){
                priorCapture=Time.captureDeltaTime;
                ownsCapture=true;
                Time.captureDeltaTime=Slice;
                Require(Math.Abs(Time.captureDeltaTime-Slice)<.00001f,"Unity rejected fixed capture interval");
            }
            // ONI has three speed slots. The last multiplier lives only for this advance.
            if(rate>3){
                originalUltra=speed.ultraSpeed;
                accelerated=speed;
                speed.ultraSpeed=rate;
            }
            speed.SetSpeed(Math.Min(rate,3)-1);
            requested=rate;steps=frames=clamps=0;clipped=0;trial++;
            extra=logicTicks=deltaSamples=0;recovered=inputSeconds=0;
            startGame=Clock;goal=startGame+seconds;initial=Sample();
            BeginReports();
            Timing.Begin(S,trial);
            cpuStart=CpuSeconds();started=Session.Now;deadline=started+seconds*2+15;
            phase="Running";note=engine==Session.Uncapped?"Uncapped advance with fixed 0.2 s updates":engine+" advance at "+rate+"x";
            speed.Unpause(false);
            Require(!speed.IsPaused && Math.Abs(Time.timeScale-rate)<.001,"Unexpected game speed");
        }
        static double CpuSeconds(){
            try{
                using(var p=System.Diagnostics.Process.GetCurrentProcess())return p.TotalProcessorTime.TotalSeconds;
            }catch(Exception){return double.NaN;}
        }
        // Lightweight aggregate checks while paused, outside the measured interval.
        static string Sample(){
            try{
                int critters=0;double joules=0;
                foreach(var brain in Components.Brains.Items)if(brain is CreatureBrain)critters++;
                foreach(var battery in Components.Batteries.Items)if(battery)joules+=battery.JoulesAvailable;
                return String.Join(",",new[]{Components.LiveMinionIdentities.Count.ToString(),critters.ToString(),
                    Components.Crops.Count.ToString(),Components.BuildingCompletes.Count.ToString(),Session.F(joules)});
            }catch(Exception){return ",,,,";}
        }
        // Read existing top-level entries only. ONI's GetEntry can create missing entries.
        static ReportManager.DailyReport firstDay;
        static double[] before;
        static void Accumulate(ReportManager.DailyReport day,double[] sums){
            foreach(var e in day.reportEntries){
                switch(e.reportType){
                    case ReportManager.ReportType.EnergyCreated:
                        sums[0]+=e.Positive;sums[1]-=e.Negative;break;
                    case ReportManager.ReportType.OxygenCreated:sums[2]+=e.Positive;break;
                    case ReportManager.ReportType.CaloriesCreated:sums[3]+=e.Positive;break;
                    case ReportManager.ReportType.WorkTime:sums[4]+=e.Positive;break;
                    case ReportManager.ReportType.IdleTime:sums[5]+=e.Positive;break;
                }
            }
        }
        static void BeginReports(){
            try{
                firstDay=ReportManager.Instance.TodaysReport;
                before=new double[6];Accumulate(firstDay,before);
            }catch(Exception){firstDay=null;}
        }
        static string ReportChanges(){
            if(firstDay!=null)try{
                var totals=new double[6];
                var today=ReportManager.Instance.TodaysReport;
                Accumulate(firstDay,totals);
                if(today!=firstDay){
                    if(today.day!=firstDay.day+1)return ",,,,,";
                    Accumulate(today,totals);
                }
                for(int i=0;i<totals.Length;i++)totals[i]-=before[i];
                return String.Join(",",totals.Select(Session.F).ToArray());
            }catch(Exception){}
            return ",,,,,";
        }
        static void RecordTrial(string reason){
            double cpu=CpuSeconds()-cpuStart;
            string path=S.At("advances.csv");
            string header="trial,reason,target_x,audio,start_s,goal_s,end_s,game_s,wall_s,actual_x,cpu_s,updates,steps,clamps,clipped_s,"+
                "dupes_before,critters_before,crops_before,buildings_before,joules_before,"+
                "dupes_after,critters_after,crops_after,buildings_after,joules_after,"+
                "mode,extra_calls,recovered_s,logic_ticks,input_s,clock_gap_s,"+
                "energy_positive,energy_used,oxygen_created,calories_created,work_time,idle_time,profiled";
            string row=String.Join(",",new[]{trial.ToString(),reason,engine==Session.Uncapped?"":requested.ToString(),audioState,
                Session.F(startGame),Session.F(goal),Session.F(Clock),Session.F(elapsed),Session.F(wall),
                Session.F(wall>0?elapsed/wall:0),Session.F(cpu),frames.ToString(),steps.ToString(),clamps.ToString(),
                Session.F(clipped),initial,Sample(),engine,extra.ToString(),Session.F(recovered),logicTicks.ToString(),
                Session.F(inputSeconds),Session.F(inputSeconds-elapsed),ReportChanges(),Timing.Enabled?"yes":"no"});
            File.AppendAllText(path,(File.Exists(path)?"":header+Environment.NewLine)+row+Environment.NewLine);
        }
        static void PauseTrial(string why){
            Hold();wall=Session.Now-started;elapsed=Clock-startGame;
            Timing.End();
            phase="Paused";note=why;deadline=0;
            try{RecordTrial(why);}catch(IOException){note+=". Could not write advances.csv.";}
            if(engine==Session.Substepping && clamps>1 && extra==0)
                note+=". No recovery despite repeated clamps.";
            try{Timing.Save(S,trial,wall);}catch(Exception){note+=". Profile unavailable.";}
            Report();
        }
        static void GameTick(){
            if(stopping)return;
            try{
                var game=Game.Instance;var speed=SpeedControlScreen.Instance;
                if(phase=="Loading"){
                    if(!game || game.IsLoading() || !speed || !GameClock.Instance)return;
                    Hold();
                    if(!loaded || !ClusterManager.Instance || ClusterManager.Instance.activeWorld==null)return;
                    if(++readyFrames<5)return;
                    Require(SaveLoader.Instance.loadedFromSave && SaveLoader.GetActiveSaveFilePath()==S.Input,
                        "Unable to confirm copied colony");
                    deadline=0;DescribePause(speed);Report();
                }else if(phase=="Running"){
                    frames++;
                    Require(Session.Now-lastPoll<5 && callbacks==0 && fault==null,"Lost controller checks or engine fault "+fault);
                    Require(!ownsCapture || Math.Abs(Time.captureDeltaTime-Slice)<.00001f,"Unity capture interval changed");
                    Require(speed.IsPaused || Math.Abs(Time.timeScale-requested)<.001,"Speed changed during advance");
                    if(speed.IsPaused || Clock>=goal || Session.Now>=deadline)
                        PauseTrial(Clock>=goal?"Target reached":"Stopped early");
                }else if(phase=="Paused" || phase=="Saving" || phase=="Review" || phase=="Blocked")Hold();
            }catch(Exception e){Fail(e.ToString());}
        }
    }
}
