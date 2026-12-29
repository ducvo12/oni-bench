using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

// The buttons of one object that do something once, for the action of configure. Where the game builds a button itself, in the menu of the object or in
// the shared list of side buttons, this takes that button: its name, its hint, whether it is there and whether it can be pressed now. The other side
// screens have their conditions repeated here. contract.ps1 checks that every menu and side screen of the game is either used or in a list of the others.
//
// Not here: orders that have a tool of their own, duplicants, and buttons that only move the camera, open a window or need a place on the map.
namespace BenchRun {
    internal sealed class Act {
        public string Name,Note;
        public string Blocked;                                      // why the button is there but cannot be pressed now
        public System.Action Do;
        public Func<bool> Waits;                                    // after Do: does somebody still have to carry it out?
        public Dictionary<string,object> Describe(){
            var d=new Dictionary<string,object>();
            if(!String.IsNullOrEmpty(Note) && Note!=Blocked)d["note"]=Note;
            if(Blocked!=null)d["unavailable"]=Blocked;
            return d;
        }
    }

    internal sealed partial class Controls {
        List<Act> acts;
        // Read only when they are asked for. Inspection does not need them.
        public List<Act> Acts{get{
            if(acts!=null)return acts;
            acts=new List<Act>();
            foreach(var group in new System.Action[]{Menus,SideButtons,Resets,Occupants,Suit,Shuffler,Portal,Dispenser,Seal,Modules,Launches,Landings,Cargo})Safe(group.Method.Name,group);
            return acts;
        }}
        void Safe(string what,System.Action read){
            int had=acts.Count;
            try{read();}
            catch(Exception e){acts.RemoveRange(had,acts.Count-had);Fault(what,e);}
        }
        Act Once(string name,string note,System.Action what,Func<bool> waits=null,string blocked=null){
            string free=name;
            for(int n=2;acts.Any(a=>a.Name==free);n++)free=name+"_"+n;
            var act=new Act{Name=free,Note=note,Do=what,Waits=waits,Blocked=blocked};
            acts.Add(act);
            return act;
        }
        // "Empty Storage" becomes empty_storage
        static string Slug(string label){return Regex.Replace(Clean(label).ToLowerInvariant(),@"[^\p{L}\p{Nd}]+","_").Trim('_');}
        static string Hint(string s){return Regex.Replace(Clean(s),@"\s+"," ");}
        static bool Cancels(string label){return Slug(label).StartsWith("cancel",StringComparison.Ordinal);}
        const string Off="The game does not allow this now.";

        // ---- the menu of an object
        // The buttons that this part would add to the menu. The menu is as before afterwards.
        static List<KIconButtonMenu.ButtonInfo> Offers(System.Action refresh){
            var all=(List<KeyValuePair<KIconButtonMenu.ButtonInfo,float>>)Peek<UserMenu>(Game.Instance.userMenu,"buttons");
            int had=all.Count;
            try{refresh();return all.Skip(had).Select(b=>b.Key).ToList();}
            finally{all.RemoveRange(had,all.Count-had);}
        }
        // silent: the button goes away while a duplicant is on it, so nothing else tells that the order is open.
        void Offer(string what,System.Action refresh,bool silent=false){
            Safe(what,()=>{
                foreach(var b in Offers(refresh)){
                    if(b.onClick==null || Slug(b.text)=="")continue;
                    bool back=Cancels(b.text);
                    string hint=Hint(b.tooltipText);
                    Once(Slug(b.text),hint,()=>b.onClick(),()=>!back && (silent || Offers(refresh).Any(o=>Cancels(o.text))),b.isInteractable?null:hint==""?Off:hint);
                }
            });
        }
        void Menu<T>(bool silent=false) where T:class {
            var part=Part<T>();
            if(part!=null)Offer(typeof(T).Name,()=>Press<T>(part,"OnRefreshUserMenu",new object[]{null}),silent);
        }
        void Menus(){
            Menu<DropAllWorkable>();Menu<CargoBay>();Menu<CargoBayCluster>();Menu<Desalinator>(true);Menu<Toilet>(true);Menu<Dumpable>();Menu<Compostable>();
            Menu<Carvable>();Menu<Uprootable>();Menu<Capturable>();Menu<FactionAlignment>();Menu<Butcherable>();
            var hive=go.GetSMI<HiveHarvestMonitor.Instance>();
            if(hive!=null)Offer("HiveHarvestMonitor",hive.OnRefreshUserMenu);
        }

        // ---- side screens
        void SideButtons(){
            foreach(var button in go.GetAllSMI<ISidescreenButtonControl>().Concat(go.GetComponents<ISidescreenButtonControl>())){
                var b=button;
                if(b is SidescreenViewObjectButton || b is ClusterMapMeteorShower.Instance)continue;     // the camera, and a development tool
                Safe(b.GetType().Name,()=>{
                    if(!b.SidescreenEnabled())return;
                    bool free=b.SidescreenButtonInteractable();
                    if(!free && (b is Studyable || b is SetLocker))return;       // nothing is left to do. The game only writes that on the button
                    string label=b.SidescreenButtonText,hint=Hint(b.SidescreenButtonTooltip);
                    var tear=b as TemporalTearOpener.Instance;
                    if(tear!=null){
                        // The button asks for a confirmation first. This is what "yes" does.
                        Once("fire","Opens the Temporal Tear. A meteor shower follows.",()=>Press<TemporalTearOpener.Instance>(tear,"FireTemporalTearOpener",tear));
                        return;
                    }
                    var heat=b as GeothermalController.StatesInstance;
                    string no=free?null:hint==""?Off:hint;
                    if(heat!=null && heat.master.State==GeothermalController.ProgressState.AT_CAPACITY)no="This starts a film of the game that stops the clock. The run cannot do that.";
                    var locker=b as GravitasLocker.Instance;
                    bool back=locker!=null?locker.WorkOrderGiven:Cancels(label);
                    Once(Slug(label),hint,b.OnSidescreenButtonPressed,()=>!back && (b is CryoTank || (locker!=null?locker.WorkOrderGiven:b.SidescreenEnabled() && Cancels(b.SidescreenButtonText))),no);
                });
            }
        }
        void Resets(){
            var counter=Part<LogicCounter>();
            if(counter)Once("reset_counter","Start to count from 0 again.",counter.ResetCounter);
            var timer=Part<LogicTimerSensor>();
            if(timer)Once("reset_timer","Start the green duration again.",timer.ResetTimer);
            var valve=Part<LimitValve>();
            if(valve)Once("reset_amount","Count the amount that has passed from 0 again.",valve.ResetAmount);
            var turn=Part<MonumentPart>()?Part<Rotatable>():null;
            if(turn)Once("rotate","Turn this part of the monument.",()=>turn.Rotate());
        }
        void Occupants(){
            var pot=Part<SingleEntityReceptacle>();
            if(!pot || !pot.enabled || !pot.Occupant)return;
            var plant=pot.Occupant.GetComponent<Uprootable>();
            if(plant && plant.IsMarkedForUproot)Once("cancel_uproot","Keep the plant.",()=>plant.ForceCancelUproot(null));
            else if(pot is PlantablePlot)Once("uproot","A duplicant removes "+Called(pot.Occupant)+".",pot.OrderRemoveOccupant,()=>plant && plant.IsMarkedForUproot);
            else Once("remove","Take out "+Called(pot.Occupant)+".",pot.OrderRemoveOccupant);
        }
        void Suit(){
            var locker=Part<SuitLocker>();
            if(locker)Once("undock_suit","Drop the stored suit.",locker.DropSuit,null,locker.GetStoredOutfit()?null:"There is no suit here.");
        }
        void Shuffler(){
            var machine=Part<GeneShuffler>();
            if(!machine)return;
            if(machine.WorkComplete)Once("complete_neural_process","Release the duplicant with the new trait.",()=>machine.SetWorkTime(0));
            else if(machine.IsConsumed){
                bool asked=machine.RechargeRequested;
                Once(asked?"cancel_recharge":"recharge",asked?"":"Duplicants bring what it needs for another use.",()=>machine.RequestRecharge(!asked),()=>machine.RechargeRequested);
            }
        }
        void Portal(){
            var portal=Part<WarpPortal>();
            if(!portal)return;
            if(portal.ReadyToWarp)Once("teleport","Send the duplicant who waits inside.",portal.StartWarpSequence);
            if(portal.ReadyToWarp || portal.IsWorking)Once("cancel_teleport","Let the duplicant out and remove the assignment.",portal.CancelAssignment);
        }
        void Dispenser(){
            var box=Part<IDispenser>();
            if(box==null)return;
            if(box.HasOpenChore())Once("cancel_order","",box.OnCancelDispense);
            else Once("dispense_item","A duplicant takes out: "+Called(box.SelectedItem())+".",box.OnOrderDispense,box.HasOpenChore);
        }
        void Seal(){
            var door=Part<Door>();
            if(door && door.isSealed)Once("submit_bioscan","A duplicant unseals the door.",door.OrderUnseal,()=>door.isSealed);
        }

        // ---- rockets
        void Modules(){
            var module=Part<ReorderableBuilding>();
            if(!module)return;
            Once("swap_module_up","Swap this rocket module with the one above.",()=>module.SwapWithAbove(false),null,module.CanSwapUp(true)?null:"No module above may be swapped.");
            Once("swap_module_down","Swap this rocket module with the one below.",()=>module.SwapWithBelow(false),null,module.CanSwapDown(true)?null:"No module below may be swapped.");
        }
        void Launches(){
            var module=Part<RocketModuleCluster>();
            var pad=Part<LaunchPad>();
            if(!module && pad && pad.HasRocketWithCommandModule())module=pad.LandedRocket;
            if(!module || !module.CraftInterface)return;
            var craft=module.CraftInterface;
            if(!pad)pad=craft.CurrentPad;
            if(!pad)return;                                         // it flies
            string no=craft.HasTag(GameTags.RocketNotOnGround)?"The rocket is taking off or landing.":
                (pad.IsLogicInputConnected()?craft.CheckReadyForAutomatedLaunchCommand():craft.CheckPreppedForLaunch())?null:"The launch checklist is not complete.";
            if(craft.IsLaunchRequested()){Once("cancel_launch","",craft.CancelLaunch,null,no);return;}
            bool warned=craft.HasLaunchWarnings();
            const string note="The rocket launches when its crew and pilot are ready.";
            Once("launch",note,()=>craft.TriggerLaunch(false),craft.IsLaunchRequested,no??(warned?"The launch checklist has warnings. launch_despite_warnings ignores them.":null));
            if(warned)Once("launch_despite_warnings","The launch checklist has warnings. "+note,()=>craft.TriggerLaunch(false),craft.IsLaunchRequested,no);
        }
        void Landings(){
            var pad=Part<LaunchPad>();
            if(!pad)return;
            var here=pad.GetMyWorldLocation();
            foreach(var entity in ClusterGrid.Instance.GetEntitiesInRange(here,1)){
                var ship=entity as Clustercraft;
                if(!ship || ship.Status!=Clustercraft.CraftStatus.InFlight || ship.IsFlightInProgress() && ship.Destination!=here)continue;
                var aim=ship.ModuleInterface.GetClusterDestinationSelector();
                string name=Clean(ship.Name),why;
                bool can=ship.CanLandAtPad(pad,out why)!=Clustercraft.PadLandingStatus.CanNeverLand;
                if(aim.GetDestinationPad()==pad)Once("cancel_landing_of_"+Slug(name),name+" stays in orbit.",()=>aim.SetDestination(ship.Location),null,can?null:Hint(why));
                else Once("land_"+Slug(name),name+" lands on this platform.",()=>ship.LandAtPad(pad),()=>aim.GetDestinationPad()==pad,can?null:Hint(why));
            }
        }
        // The rocket itself is only on the star map and has no ID, so its buttons are on its control station, like its settings.
        void Cargo(){
            var station=Part<RocketControlStation>();
            var craft=station?World.GetComponent<Clustercraft>():null;
            if(!craft)return;
            foreach(var module in craft.ModuleInterface.ClusterModules.Select(m=>m.Get()).Where(m=>m)){
                var cargo=module.gameObject.GetSMI<IEmptyableCargo>();
                if(cargo==null)continue;
                // The other kind of module lets the player choose a landing place on the map of the world below.
                bool simple=cargo is OrbitalDeployCargoModule.StatesInstance;
                string what=Called(module.gameObject);
                Once("deploy_"+Slug(what),"Drop the cargo of "+what+" on the planetoid below.",cargo.EmptyCargo,null,!simple?"This needs a landing place, which cannot be chosen here.":cargo.CanEmptyCargo()?null:Off);
            }
            if(craft.HasTag(GameTags.RocketInSpace))Once("abandon_ship","Destroys the rocket in space.",()=>craft.ModuleInterface.Trigger(-1061799784,null));
        }
    }
}
