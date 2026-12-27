using System;
using System.IO;
using System.Reflection;
using Bench;
using HarmonyLib;
using UnityEngine;

// Entry point. Sits beside BenchHeadless.dll for one run and does nothing without that run's marker file.
namespace BenchRun {
    public sealed class RunMod : KMod.UserMod2 {
        static Host host;
        static FieldInfo phase;
        public override void OnLoad(Harmony harmony){
            if(!Application.isBatchMode || SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null)return;
            var s=Session.FromArgs(Environment.GetCommandLineArgs());
            if(s==null || !File.Exists(s.At("bench-run")) || s.Read("bench-run")!=s.Id || !s.Fresh("heartbeat",5))return;
            try{
                s.Validate();
                phase=AccessTools.Field(typeof(Bridge),"phase");
                if(phase==null)throw new MissingFieldException("Bridge.phase");
                host=new Host(s,()=>(string)phase.GetValue(null));
                harmony.Patch(AccessTools.Method(typeof(Global),"Update"),null,
                    new HarmonyMethod(typeof(RunMod),"AfterFrame"){priority=Priority.Last});
                s.Publish("host.id",typeof(RunMod).Module.ModuleVersionId+"|"+typeof(Bridge).Module.ModuleVersionId);
            }catch(Exception e){host=null;s.Publish("host.error",e.ToString());}
        }
        static void AfterFrame(){if(host!=null)host.Frame();}
    }
}
