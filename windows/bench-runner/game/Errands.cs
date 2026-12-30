using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

// What was asked of one object and still waits, as orders. An errand of the game is one order, also if it covers several settings. Every setting that
// waits belongs to one, except a door that automation is switching: nobody has ordered that. A button of Actions.cs that somebody still has to carry out
// is one too, as the setting "action" with the name that the button has in configure.
namespace BenchRun {
    internal sealed class Errand {
        public const string Action="action";
        public string Key;
        public readonly List<Setting> Settings=new List<Setting>();
        public object Token;
        public Func<object> Now;                                        // the token of the request that waits now, or null. Endings.cs asks for it while time runs
        public bool Unaided{get{return Settings.All(s=>s.Unaided);}}
        // Can the player take it back? A control that is there but cannot be used now does not help.
        public bool Undoable{get{return Settings.All(s=>s.Undo!=null && s.Blocked==null);}}
        public void Undo(){foreach(var s in Settings)if(s.Waits==null || s.Waits())s.Undo();}
    }

    internal sealed partial class Controls {
        // Only the groups with settings that can wait.
        Controls(GameObject target){
            go=target;wanted=new JObject();
            Read(Storages,Switches,Flows,Doors,Suits,Receptacles,Choices,Crews,Menu,Looks);
        }
        // This also gives a new request its number and forgets one that is done. See Identity.Request.
        public static List<Errand> Pending(GameObject go,List<string> faults){
            var c=new Controls(go);
            var all=new List<Errand>();
            foreach(var s in c.All.Where(s=>s.Waits!=null))
                try{
                    object token=s.Waits()?s.Token():null;
                    string owner=MapReader.Key(s.Owner);
                    var same=token is Chore?all.FirstOrDefault(o=>o.Token==token):null;
                    if(same!=null){same.Settings.Add(s);continue;}
                    int number=Identity.Request(owner,s.Name,token);
                    if(number==0 || s.Owner!=go)continue;           // the crew is called by its cabin, whatever shows the button
                    var errand=new Errand{Key=owner+":c"+number,Token=token,Now=()=>s.Waits()?s.Token():null};
                    errand.Settings.Add(s);all.Add(errand);
                }catch(Exception e){c.Fault(s.Name,e);}
            c.pressed=all;
            try{c.Pressed();}
            catch(Exception e){c.Fault("Pressed",e);}
            faults.AddRange(c.Faults);
            return all;
        }

        // ---- buttons that somebody still has to carry out
        List<Errand> pressed;
        // part is what has the button, token what the game has for the request, or null while there is none. See Identity.Request. back takes it back with the
        // button that the player has for that, and is left out where the game has none.
        void Owe<T>(T part,Func<T,object> token,Func<T,string> name,GameObject owner=null,bool unaided=false,Action<T> back=null) where T:class {
            if(part==null)return;
            string what=typeof(T).ToString();
            try{
                object now=token(part);
                var at=owner??go;
                string key=MapReader.Key(at);
                int number=Identity.Request(key,Errand.Action+" "+what,now);
                if(number==0 || at!=go)return;
                string action=Slug(name(part));
                var errand=new Errand{Key=key+":c"+number,Token=now,Now=()=>token(part)};
                errand.Settings.Add(new Setting{Name=Errand.Action,Get=()=>action,Current=()=>null,Owner=at,Unaided=unaided,Undo=back==null?(System.Action)null:()=>back(part)});
                pressed.Add(errand);
            }catch(Exception e){Fault(what,e);}
        }
        // The errand in a private field. contract.ps1 reads these names here.
        static object Owed<T>(T part,string field){
            var chore=(Chore)Peek<T>(part,field);
            return chore==null || chore.isComplete?null:chore;
        }
        // The button that takes the request back, in the menu or on the side. If it is not there or cannot be pressed now, nothing happens.
        static void Unmenu<T>(T part) where T:class {
            var button=Offers(()=>Press<T>(part,"OnRefreshUserMenu",new object[]{null})).FirstOrDefault(b=>b.onClick!=null && b.isInteractable && Cancels(b.text));
            if(button!=null)button.onClick();
        }
        // The one of a Gravitas locker switches between the request and none, whatever it says.
        static void Unpress(ISidescreenButtonControl button){
            if(button!=null && button.SidescreenEnabled() && button.SidescreenButtonInteractable() && (Cancels(button.SidescreenButtonText) || button is GravitasLocker.Instance))button.OnSidescreenButtonPressed();
        }
        static object When(bool asked){return asked?(object)true:null;}
        // Not here: buttons that act at once, orders with an action of their own in get_orders, buttons that switch something on for good (the harvest of a
        // hive, deliveries), and the landing of a rocket, which is a choice of its destination.
        void Pressed(){
            Owe(Part<DropAllWorkable>(),p=>Owed<DropAllWorkable>(p,"_chore"),p=>STRINGS.UI.USERMENUACTIONS.EMPTYSTORAGE.NAME,back:Unmenu);
            Owe(Part<Dumpable>(),p=>Owed<Dumpable>(p,"chore"),p=>STRINGS.UI.USERMENUACTIONS.DUMP.NAME,back:Unmenu);
            Owe(Part<Carvable>(),p=>Owed<Carvable>(p,"chore"),p=>(string)Peek<Carvable>(p,"buttonLabel"),back:Unmenu);
            Owe(Part<Butcherable>(),p=>Owed<Butcherable>(p,"chore"),p=>"Meatify",back:Unmenu);
            // These two empty themselves when they are full. Only the early states come from the button
            Owe(Part<Desalinator>(),p=>When(p.smi!=null && (p.smi.IsInsideState(p.smi.sm.earlyEmpty) || p.smi.IsInsideState(p.smi.sm.earlyWaitingForEmpty))),p=>STRINGS.UI.USERMENUACTIONS.EMPTYDESALINATOR.NAME);
            Owe(Part<Toilet>(),p=>When(p.smi!=null && (p.smi.IsInsideState(p.smi.sm.earlyclean) || p.smi.IsInsideState(p.smi.sm.earlyWaitingForClean))),p=>STRINGS.UI.USERMENUACTIONS.CLEANTOILET.NAME);
            // side buttons
            Owe(Part<SetLocker>(),p=>Owed<SetLocker>(p,"chore"),p=>STRINGS.UI.USERMENUACTIONS.OPENPOI.NAME,back:Unpress);
            Owe(Part<CryoTank>(),p=>Owed<CryoTank>(p,"chore"),p=>STRINGS.BUILDINGS.PREFABS.CRYOTANK.DEFROSTBUTTON);
            Owe(Part<Studyable>(),p=>p.Studied?null:Owed<Studyable>(p,"chore"),p=>STRINGS.UI.UISIDESCREENS.STUDYABLE_SIDE_SCREEN.SEND_BUTTON,back:Unpress);
            Owe(Part<Activatable>(),p=>p.IsActivated?null:Owed<Activatable>(p,"activateChore"),p=>{
                var own=(ButtonMenuTextOverride)Peek<Activatable>(p,"textOverride");
                return own.IsValid?own.Text:STRINGS.UI.USERMENUACTIONS.ACTIVATEBUILDING.ACTIVATE;
            },back:Unpress);
            Owe(Part<FossilBits>(),p=>When(p.MarkedForDig),p=>STRINGS.CODEX.STORY_TRAITS.FOSSILHUNT.UISIDESCREENS.FOSSIL_BITS_EXCAVATE_BUTTON,back:Unpress);
            Owe(Part<ExcavateButton>(),p=>When(p.isMarkedForDig!=null && p.isMarkedForDig()),p=>STRINGS.CODEX.STORY_TRAITS.FOSSILHUNT.UISIDESCREENS.DIG_SITE_EXCAVATE_BUTTON,back:Unpress);
            Owe(Part<GeothermalController>(),p=>When(p.State==GeothermalController.ProgressState.FETCHING_STEEL || p.State==GeothermalController.ProgressState.RECONNECTING_PIPES),
                p=>STRINGS.COLONY_ACHIEVEMENTS.ACTIVATEGEOTHERMALPLANT.BUTTONS.REPAIR_CONTROLLER_TITLE,back:p=>Unpress(go.GetSMI<GeothermalController.StatesInstance>()));
            Owe(go.GetSMI<POITechItemUnlocks.Instance>(),p=>Owed<POITechItemUnlocks.Instance>(p,"unlockChore"),p=>STRINGS.UI.USERMENUACTIONS.OPEN_TECHUNLOCKS.NAME,back:Unpress);
            Owe(go.GetSMI<MorbRoverMaker.Instance>(),p=>When(!p.HasBeenRevealed && p.sm.UncoverOrderRequested.Get(p)),p=>STRINGS.CODEX.STORY_TRAITS.MORB_ROVER_MAKER.UI_SIDESCREENS.REVEAL_BTN,back:Unpress);
            Owe(go.GetSMI<GravitasLocker.Instance>(),p=>p.WorkOrderGiven?(p.IsOpen?"close":"open"):null,p=>p.IsOpen?p.def.SideScreen_CloseButtonText:p.def.SideScreen_OpenButtonText,back:Unpress);
            // side screens, with the names of Actions.cs
            Owe(Part<GeneShuffler>(),p=>When(p.RechargeRequested),p=>"recharge",back:p=>p.RequestRecharge(false));
            Owe(Part<IDispenser>(),p=>When(p.HasOpenChore()),p=>"dispense_item",back:p=>p.OnCancelDispense());
            Owe(Part<Door>(),p=>{
                var inside=p.isSealed?(Door.Controller.Instance)Peek<Door>(p,"controller"):null;
                return When(inside!=null && inside.IsInsideState(inside.sm.Sealed.awaiting_unlock));
            },p=>"submit_bioscan");
            // A rocket waits for its crew. The platform has the order, whichever of its modules shows the button. A signal is not an order.
            var pad=Part<LaunchPad>();
            var module=Part<RocketModuleCluster>();
            var craft=pad && pad.LandedRocket?pad.LandedRocket.CraftInterface:module?module.CraftInterface:null;
            if(!pad && craft)pad=craft.CurrentPad;
            if(pad)Owe(pad,p=>When(craft && craft.IsLaunchRequested() && !p.IsLogicInputConnected()),p=>"launch",pad.gameObject,true,p=>{
                var button=Acts.FirstOrDefault(a=>a.Name=="cancel_launch" && a.Blocked==null);
                if(button!=null)button.Do();
            });
        }
    }
}
