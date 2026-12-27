using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Reflection.Emit;
using System.Runtime.InteropServices;
using System.Threading;
using System.Text;
using HarmonyLib;

namespace Bench {
    // Main-thread wall time. Track nested probes so the self column is additive.
    internal static class Timing {
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
        [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
        [DllImport("kernel32.dll")] static extern bool GetThreadTimes(IntPtr t,out long created,out long exit,out long kernel,out long user);
        static double Cpu(){
            long created,exit,kernel,user;
            return GetThreadTimes(GetCurrentThread(),out created,out exit,out kernel,out user)?
                (kernel+user)/10000000.0:double.NaN;
        }
        sealed class Counter {
            public readonly string Name;
            public long Calls,Inclusive,Self,Max;
            public Counter(string name){Name=name;}
        }
        struct Span {
            public Counter Counter;
            public long Start,Children;
        }
        static readonly Dictionary<MethodBase,Counter> Stats=new Dictionary<MethodBase,Counter>();
        static readonly Counter Waiting=new Counter("JobManager.WaitOne");
        static readonly Span[] Stack=new Span[64];
        static int depth,mainId,missed;
        static uint tid;
        static double cpuStart,cpu;
        static bool enabled;
        static volatile bool active;
        internal static bool Enabled {get{return enabled;}}
        // Keep async probe time separate. Multiple workers can run in parallel with the main loop.
        sealed class Worker {
            public uint Id;
            public int Trial;
            public long Calls,Ticks;
        }
        static readonly List<Worker> Workers=new List<Worker>();
        [ThreadStatic] static Worker local;
        static int currentTrial;
        static void PathStart(out long __state){
            __state=0;
            if(!active)return;
            if(local==null || local.Trial!=currentTrial){
                lock(Workers){
                    if(!active)return;
                    local=new Worker{Trial=currentTrial,Id=GetCurrentThreadId()};
                    Workers.Add(local);
                }
            }
            __state=Stopwatch.GetTimestamp();
        }
        static void PathEnd(long __state){
            if(__state==0 || !active || local==null || local.Trial!=currentTrial)return;
            long ticks=Stopwatch.GetTimestamp()-__state;
            lock(local){local.Ticks+=ticks;local.Calls++;}
        }
        internal static void Install(Harmony h){
            Probe(h,"Game","UnsafeSim200ms");
            Probe(h,"StateMachineUpdater","AdvanceOneSimSubTick");
            Probe(h,"Pathfinding","UpdateNavGrids");
            Probe(h,"Navigator","RunQuery");
            Probe(h,"Navigator","UpdateProbe");
            Probe(h,"AsyncPathProber+Manager","TickFrame");
            Probe(h,"AsyncPathProber+WorkOrder","Execute");
            Probe(h,"BrainScheduler","RenderEveryTick");
            Probe(h,"MinionBrain","UpdateBrain");
            Probe(h,"LogicCircuitManager","RenderEveryTick");
            Probe(h,"CircuitManager","Sim200msLast");
            Probe(h,"World","LateUpdate");
            Probe(h,"KBatchedAnimUpdater","LateUpdate");
            Probe(h,"KAnimBatchManager","Render");
            Probe(h,"ConduitFlowVisualizer","Render");
            Probe(h,"SolidConduitFlowVisualizer","Render");
            Probe(h,"StatusItemRenderer","RenderEveryTick");
            Probe(h,"Game","LateUpdate");
            Probe(h,"JobManager","Run");
            enabled=true;
        }
        static void Probe(Harmony h,string owner,string method){
            var type=typeof(Game).Assembly.GetType(owner) ?? typeof(KMonoBehaviour).Assembly.GetType(owner,true);
            var target=type.GetMethod(method,BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|
                BindingFlags.Instance|BindingFlags.DeclaredOnly);
            Patch(h,target,owner+"."+method,owner=="JobManager");
        }
        internal static void Patch(Harmony h,MethodInfo target,string name,bool jobs){
            if(name=="AsyncPathProber+WorkOrder.Execute"){
                h.Patch(target,new HarmonyMethod(typeof(Timing),"PathStart"),new HarmonyMethod(typeof(Timing),"PathEnd"));
                return;
            }
            Stats.Add(target,new Counter(name));
            h.Patch(target,new HarmonyMethod(typeof(Timing),"Before"),new HarmonyMethod(typeof(Timing),"After"),
                jobs?new HarmonyMethod(typeof(Timing),"ObserveWait"):null);
        }
        // Instrument exactly the verified parameterless job barrier. Keep its return,
        // labels and exception regions. Never patch WaitHandle globally.
        static IEnumerable<CodeInstruction> ObserveWait(IEnumerable<CodeInstruction> code){
            var wait=typeof(WaitHandle).GetMethod("WaitOne",Type.EmptyTypes);
            int sites=0;
            foreach(var op in code){
                if(op.opcode==OpCodes.Callvirt && wait.Equals(op.operand)){
                    sites++;
                    op.opcode=OpCodes.Call;
                    op.operand=AccessTools.Method(typeof(Timing),"WaitForWorkers");
                }
                yield return op;
            }
            if(sites!=1)throw new InvalidOperationException("Unexpected job barrier count "+sites);
        }
        static bool WaitForWorkers(WaitHandle signal){
            if(!OnMain())return signal.WaitOne();
            int token=Enter(Waiting);
            try{return signal.WaitOne();}
            finally{After(token);}
        }
        static bool OnMain(){return active && Thread.CurrentThread.ManagedThreadId==mainId;}
        static void Before(MethodBase __originalMethod,out int __state){
            __state=0;
            if(!OnMain())return;
            Counter c;
            if(Stats.TryGetValue(__originalMethod,out c))__state=Enter(c);
            else missed++;
        }
        static int Enter(Counter c){
            if(depth>=Stack.Length){missed++;return 0;}
            Stack[depth]=new Span{Counter=c,Start=Stopwatch.GetTimestamp()};
            return ++depth;
        }
        static void After(int __state){
            if(__state==0 || !active)return;
            long end=Stopwatch.GetTimestamp();
            if(depth!=__state){missed++;depth=0;return;}
            var f=Stack[--depth];
            long elapsed=end-f.Start;
            if(depth>0)Stack[depth-1].Children+=elapsed;
            var c=f.Counter;
            c.Calls++;c.Inclusive+=elapsed;c.Self+=elapsed-f.Children;
            if(elapsed>c.Max)c.Max=elapsed;
        }
        static IEnumerable<Counter> All(){
            foreach(var c in Stats.Values)yield return c;
            yield return Waiting;
        }
        internal static void Begin(Session s,int trial){
            if(!enabled)return;
            depth=missed=0;
            lock(Workers){Workers.Clear();currentTrial=trial;}
            foreach(var c in All())c.Calls=c.Inclusive=c.Self=c.Max=0;
            s.Publish("profiling",trial.ToString());
            mainId=Thread.CurrentThread.ManagedThreadId;
            tid=GetCurrentThreadId();
            cpuStart=Cpu();
            active=true;
        }
        internal static void Cancel(){active=false;}
        internal static void End(){
            if(!active)return;
            active=false;
            cpu=Cpu()-cpuStart;
            missed+=depth;
        }
        static string Seconds(long ticks){return Session.F(ticks/(double)Stopwatch.Frequency);}
        internal static void Save(Session s,int trial,double wall){
            if(!enabled)return;
            var b=new StringBuilder("trial,main_tid,wall_s,main_cpu_s,missed,section,calls,inclusive_s,self_s,max_s");
            b.AppendLine();
            string prefix=trial+","+tid+","+Session.F(wall)+","+Session.F(cpu)+","+missed+",";
            foreach(var c in All()){
                b.Append(prefix).Append(c.Name).Append(',').Append(c.Calls).Append(',')
                    .Append(Seconds(c.Inclusive)).Append(',').Append(Seconds(c.Self)).Append(',')
                    .AppendLine(Seconds(c.Max));
            }
            s.Publish("profile-"+trial+".csv",b.ToString());
            var data=new StringBuilder("trial,tid,completed_probes,elapsed_s");
            data.AppendLine();
            lock(Workers)foreach(var w in Workers){
                lock(w)data.Append(trial).Append(',').Append(w.Id).Append(',').Append(w.Calls).Append(',').AppendLine(Seconds(w.Ticks));
            }
            s.Publish("paths-"+trial+".csv",data.ToString());
        }
    }
}
