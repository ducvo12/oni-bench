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
                host=new Host(s,()=>(string)phase.GetValue(null),(w,a)=>Watch(harmony,w,a));
                harmony.Patch(AccessTools.Method(typeof(Global),"Update"),null,
                    new HarmonyMethod(typeof(RunMod),"AfterFrame"){priority=Priority.Last});
                s.Publish("host.id",typeof(RunMod).Module.ModuleVersionId+"|"+typeof(Bridge).Module.ModuleVersionId);
            }catch(Exception e){host=null;s.Publish("host.error",e.ToString());}
        }
        static void AfterFrame(){if(host!=null)host.Frame();}

        // Only for runs with the readings of map-v1. The first two are for the options of an Automated Notifier, those up to BeforeAdult for Identity.cs, and the rest for
        // advance: Endings.cs, and the tick after which AdvanceWatch.cs can stop the game.
        const int GrownUp=663420073;                                // the event of a baby critter that names its adult
        static NotifierWatch notifiers;
        static AdvanceWatch advance;
        static void Watch(Harmony harmony,NotifierWatch watch,AdvanceWatch ticks){
            notifiers=watch;advance=ticks;
            harmony.Patch(AccessTools.Method(typeof(LogicAlarm),"OnLogicValueChanged"),new HarmonyMethod(typeof(RunMod),"BeforeSignal"),null,null,new HarmonyMethod(typeof(RunMod),"AfterSignal"));
            harmony.Patch(AccessTools.Method(typeof(GameUtil),"FocusCameraOnWorld"),new HarmonyMethod(typeof(RunMod),"BeforeCamera"));
            harmony.Patch(AccessTools.Method(typeof(GlobalChoreProvider),"RegisterClearable"),null,new HarmonyMethod(typeof(RunMod),"AfterSweep"));
            harmony.Patch(AccessTools.Method(typeof(Movable),"MarkForMove"),null,new HarmonyMethod(typeof(RunMod),"AfterMove"));
            harmony.Patch(AccessTools.Method(typeof(FactionAlignment),"SetPlayerTargeted"),new HarmonyMethod(typeof(RunMod),"BeforeTarget"),new HarmonyMethod(typeof(RunMod),"AfterTarget"));
            harmony.Patch(AccessTools.Method(typeof(SuitLocker),"ConfigRequestSuit"),new HarmonyMethod(typeof(RunMod),"BeforeSuit"),new HarmonyMethod(typeof(RunMod),"AfterSuit"));
            foreach(var ask in new[]{AccessTools.Method(typeof(HarvestTool),"OnDragTool"),AccessTools.Method(typeof(HarvestDesignatable),"OnClickHarvestWhenReady")})
                harmony.Patch(ask,new HarmonyMethod(typeof(RunMod),"BeforeHarvest"),null,null,new HarmonyMethod(typeof(RunMod),"EndHarvest"));
            harmony.Patch(AccessTools.Method(typeof(HarvestDesignatable),"SetHarvestWhenReady"),null,new HarmonyMethod(typeof(RunMod),"AfterHarvest"));
            harmony.Patch(AccessTools.Method(typeof(BabyMonitor.Instance),"SpawnAdult"),new HarmonyMethod(typeof(RunMod),"BeforeAdult"));
            Action<Type,string,string,string,string,Type[]> hook=(type,method,before,after,last,with)=>harmony.Patch(AccessTools.DeclaredMethod(type,method,with),
                before==null?null:new HarmonyMethod(typeof(RunMod),before),after==null?null:new HarmonyMethod(typeof(RunMod),after),null,last==null?null:new HarmonyMethod(typeof(RunMod),last));
            hook(typeof(Constructable),"FinishConstruction","BeforeBuilt",null,"EndBuilt",null);
            hook(typeof(BuildingDef),"Build",null,"AfterMade",null,new[]{typeof(int),typeof(Orientation),typeof(Storage),typeof(System.Collections.Generic.IList<Tag>),typeof(float),typeof(string),typeof(bool),typeof(float)});
            hook(typeof(Constructable),"OnCleanUp","BeforeUnplanned",null,null,null);
            hook(typeof(Cancellable),"OnCancel","BeforeCancel",null,null,null);
            hook(typeof(CancellableDig),"OnCancel","BeforeCancel",null,null,null);
            hook(typeof(Diggable),"OnSolidChanged",null,"AfterDig",null,null);
            hook(typeof(Diggable),"OnWorkTick",null,"AfterDig",null,null);
            hook(typeof(Moppable),"TryDestroy","BeforeDry",null,null,null);
            hook(typeof(StandardChoreBase),"Succeed","BeforeSucceed",null,null,null);
            hook(typeof(StandardChoreBase),"Cancel","BeforeGiveUp",null,null,null);
            hook(typeof(Clearable),"CancelClearing","BeforeUnswept",null,null,null);
            hook(typeof(Clearable),"OnAbsorb",null,"AfterAbsorb",null,null);
            hook(typeof(Movable),"ClearMove","BeforeMoved",null,null,null);
            hook(typeof(Movable),"OnCleanUp","BeforeMoved",null,null,null);
            hook(typeof(Workable),"CompleteWork","BeforeWorked",null,null,null);
            hook(typeof(Research),"CheckBuyResearch","BeforeStudied","AfterStudied",null,null);
            hook(typeof(MinionIdentity),"OnDied","BeforeDied",null,null,null);
            harmony.Patch(AccessTools.DeclaredMethod(typeof(Game),"Update"),null,new HarmonyMethod(typeof(RunMod),"AfterTick"){priority=Priority.First});      // before the bridge looks at the pause
        }
        static void BeforeSignal(LogicAlarm __instance,out bool __state){__state=notifiers.Before(__instance);}
        static void AfterSignal(LogicAlarm __instance,bool __state){notifiers.After(__instance,__state);}      // also after an exception
        static bool BeforeCamera(){return !notifiers.Inside;}
        static void AfterSweep(Clearable __0){Identity.Swept(__0);}
        static void AfterMove(Movable __instance){Identity.Relocated(__instance);}
        static void BeforeTarget(FactionAlignment __instance,out bool __state){__state=__instance.IsPlayerTargeted();}
        static void AfterTarget(FactionAlignment __instance,bool __state){Identity.Targeted(__instance,__state);Endings.Spared(__instance,__state);}
        static void BeforeSuit(SuitLocker __instance,out bool __state){__state=Identity.Awaits(__instance);}
        static void AfterSuit(SuitLocker __instance,bool __state){Identity.Awaited(__instance,__state);}
        static void BeforeHarvest(){Identity.Harvesting=true;}
        static void EndHarvest(){Identity.Harvesting=false;}        // also after an exception
        static void AfterHarvest(HarvestDesignatable __instance,bool __0){Identity.Harvested(__instance,__0);}
        static void BeforeBuilt(Constructable __instance){Endings.Building(__instance);}
        static void AfterMade(GameObject __result){Endings.Made(__result);}
        static void EndBuilt(Constructable __instance,Exception __exception){Endings.Built(__instance,__exception!=null);}
        static void BeforeUnplanned(Constructable __instance){Endings.Unplanned(__instance);}
        static void BeforeCancel(KMonoBehaviour __instance){Endings.Withdrawn(__instance);}
        static void AfterDig(Diggable __instance){Endings.Dug(__instance);}
        static void BeforeDry(Moppable __instance){Endings.Dried(__instance);}
        static void BeforeSucceed(StandardChoreBase __instance){Endings.Concluded(__instance,true);}
        static void BeforeGiveUp(StandardChoreBase __instance){Endings.Concluded(__instance,false);}
        static void BeforeUnswept(Clearable __instance){Endings.Swept(__instance);}
        static void AfterAbsorb(Clearable __instance,object __0){Endings.Merged(__instance,__0);}
        static void BeforeMoved(Movable __instance){Endings.Moved(__instance);}
        static void BeforeWorked(Workable __instance){Endings.Worked(__instance);}
        static void BeforeStudied(Research __instance,out TechInstance __state){__state=Endings.Studied(__instance);}
        static void AfterStudied(TechInstance __state){Endings.Studied(__state);}
        static void BeforeDied(MinionIdentity __instance){Endings.Died(__instance);}
        static void AfterTick(){advance.Tick();}
        static void BeforeAdult(BabyMonitor.Instance __instance){
            var baby=__instance.gameObject;
            baby.Subscribe(GrownUp,(context,adult)=>Identity.Grew(baby,adult as GameObject),null);
        }
    }
}
