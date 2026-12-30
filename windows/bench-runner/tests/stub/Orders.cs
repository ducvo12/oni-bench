// More stand-ins, for the orders that only game/OrderReader.cs and InspectReader.cs tell about, for what the game does with orders between two readings,
// and for game/FindReader.cs.
// Written for the tests, not taken from the game.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// One errand for every mark, as in the game
public abstract class Marked:Workable {
    protected abstract Chore Errand{get;set;}
    public void Mark(bool on){Errand=on?Errand??new Chore():null;}
}
public sealed class Disinfectable:Marked {void CancelDisinfection(){Mark(false);}Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}
public sealed class EmptyConduitWorkable:Marked {void CancelEmptying(){Mark(false);}Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}
public sealed class EmptySolidConduitWorkable:Marked {void CancelEmptying(){Mark(false);}Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}

// ---- buttons that leave an errand, which are only here for that
public struct ButtonMenuTextOverride {public LocString Text;public bool IsValid{get{return Text!=null;}}}
public sealed class Activatable:SideButton {
    Chore activateChore;ButtonMenuTextOverride textOverride;public bool IsActivated;public void Call(string label){textOverride.Text=text=label;}
    public override void OnSidescreenButtonPressed(){base.OnSidescreenButtonPressed();activateChore=activateChore==null?new Chore():null;text=activateChore!=null?"Cancel Activation":textOverride.IsValid?(string)textOverride.Text:"Activate";}
}
public sealed class FossilBits:SideButton {public bool MarkedForDig;public override void OnSidescreenButtonPressed(){MarkedForDig=!MarkedForDig;text=MarkedForDig?"Cancel Excavation":"Excavate Fossil";}}
public sealed class ExcavateButton:SideButton {bool now;public Func<bool> isMarkedForDig;public ExcavateButton(){isMarkedForDig=()=>now;}public override void OnSidescreenButtonPressed(){now=!now;text=now?"Cancel Excavation":"Excavate Site";}}
public static class POITechItemUnlocks {public sealed class Instance:SideButton {Chore unlockChore;public override void OnSidescreenButtonPressed(){unlockChore=unlockChore==null?new Chore():null;text=unlockChore==null?"Unlock":"Cancel";}}}
public static class MorbRoverMaker {
    public sealed class Flag {public bool Get(Instance s){return s.asked;}}
    public sealed class Machine {public Flag UncoverOrderRequested=new Flag();}
    public sealed class Instance:SideButton {public Machine sm=new Machine();public bool asked,HasBeenRevealed;public override void OnSidescreenButtonPressed(){asked=!asked;text=asked?"Cancel":"Restore Building";}}
}
namespace STRINGS {
    public static partial class UI {
        public static class USERMENUACTIONS {
            public static class EMPTYSTORAGE {public static readonly LocString NAME="Empty Storage";}
            public static class DUMP {public static readonly LocString NAME="Empty";}
            public static class EMPTYDESALINATOR {public static readonly LocString NAME="Empty Desalinator";}
            public static class CLEANTOILET {public static readonly LocString NAME="Clean Toilet";}
            public static class OPENPOI {public static readonly LocString NAME="<b>Rummage</b>";}
            public static class ACTIVATEBUILDING {public static readonly LocString ACTIVATE="Activate";}
            public static class OPEN_TECHUNLOCKS {public static readonly LocString NAME="Unlock";}
        }
        public static class UISIDESCREENS {public static class STUDYABLE_SIDE_SCREEN {public static readonly LocString SEND_BUTTON="ANALYZE";}}
    }
    public static class BUILDINGS {public static class PREFABS {public static class CRYOTANK {public static readonly LocString DEFROSTBUTTON="Defrost Friend";}}}
    public static class CODEX {public static class STORY_TRAITS {
        public static class FOSSILHUNT {public static class UISIDESCREENS {public static readonly LocString FOSSIL_BITS_EXCAVATE_BUTTON="Excavate Fossil",DIG_SITE_EXCAVATE_BUTTON="Excavate Site";}}
        public static class MORB_ROVER_MAKER {public static class UI_SIDESCREENS {public static readonly LocString REVEAL_BTN="Restore Building";}}
    }}
    public static class COLONY_ACHIEVEMENTS {public static class ACTIVATEGEOTHERMALPLANT {public static class BUTTONS {public static readonly LocString REPAIR_CONTROLLER_TITLE="Start";}}}
}

public static partial class Program {
    static int handles;
    // orders adds what these need, after panels and works or things.
    //   mark=<action>,<name>, unmark=<action>,<name>   the player's tools, also twice in a row
    //   handle=<n>                                     the next sweep gets this handle
    //   dig=<x>,<y>, undig=<x>,<y>, mop=<x>,<y>
    //   top=<name>                                     the yellow alert
    //   plan=<name>,<x>,<y>, built=<name>[,same]       a blueprint, and the finished building in its place, with same with the same instance ID
    //   swap=<name>,<new name>                         an object is destroyed, and an item at 2, 48 gets its instance ID
    //   suit=stored, suit=again                        a suit arrives, and the game itself asks for another one
    //   done=<name>                                    a duplicant has seen to every setting of it that waits
    //   automate=<name>                                automation asks a door for another state
    //   carried=<name>                                 a duplicant has carried out what a button of it asked for
    //   full=<name>                                    it needs to be emptied by itself
    //   ripe=<name>, harvest=<name>, spare=<name>      a plant gets ripe, the player orders its harvest, and forbids it
    //   grow=<name>,<new name>[,reuse]                 a baby is replaced by its adult, with reuse with the number of the last object that is gone
    // For find: place=<building>,<x>,<y>,<w>,<h>, relic= and vent= like it, fog=<x>,<y>,<w>,<h>, fill=<x>,<y>,<w>,<h>,<element>,<kg>, title=<thing>,<name>, spoil=<storage>
    static bool Placed(string q){
        var p=q.Split('=');
        if(p.Length!=2 || !new[]{"place","relic","vent","fog","fill","title","spoil"}.Contains(p[0]))return false;
        var n=p[1].Split(',');
        if(p[0]=="title"){Of(n[0]).GetComponent<KSelectable>().shown=n[1];return true;}
        if(p[0]=="spoil"){Of(n[0]).GetComponent<Storage>().spoiled=true;return true;}
        if(p[0]=="fog" || p[0]=="fill"){
            foreach(var o in Box(Int32.Parse(n[2]),Int32.Parse(n[3]))){
                int c=Grid.OffsetCell(Grid.XYToCell(Int32.Parse(n[0]),Int32.Parse(n[1])),o);
                if(p[0]=="fog"){Grid.Visible[c]=0;continue;}
                var e=ElementLoader.All[(SimHashes)Enum.Parse(typeof(SimHashes),n[4])];
                Grid.Element[c]=e;Grid.Mass[c]=F(n[5]);Grid.Solid[c]=!e.IsGas && !e.IsLiquid && !e.IsVacuum;
            }
            return true;
        }
        int x=Int32.Parse(n[1]),y=Int32.Parse(n[2]),w=Int32.Parse(n[3]),h=Int32.Parse(n[4]);
        if(p[0]=="place"){Build(n[0].Replace(" ",""),n[0],x,y,w,h,false,null);return true;}
        var g=Thing(p[0]=="vent"?"Geyser":"Relic",n[0],x,y,Box(w,h));
        g.Add(new OccupyArea{OccupiedCellsOffsets=Box(w,h),objectLayers=new[]{ObjectLayer.Building}});
        if(p[0]=="vent")g.Add(new Geyser());
        return true;
    }
    static bool Ordering(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q=="orders"){Orders();return true;}
        if(q.StartsWith("get_orders|")){
            Watch.On=true;
            string text=new BenchRun.OrderReader(worlds,reader).Read(("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        if(q.StartsWith("find|")){
            Watch.On=true;
            string text=new BenchRun.FindReader(worlds,reader).Read(("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        if(Placed(q))return true;
        var p=q.Split('=');
        if(p.Length!=2 || !new[]{"mark","unmark","handle","dig","undig","mop","top","plan","built","swap","suit","done","automate","carried","full","ripe","harvest","spare","grow"}.Contains(p[0]))return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "mark":case "unmark":Mark(n[0],Of(n[1]),p[0]=="mark");break;
            case "handle":handles=Int32.Parse(n[0])-1;break;
            case "dig":Thing("Digging","",Int32.Parse(n[0]),Int32.Parse(n[1]),Box(1,1)).Add(new Diggable());break;
            case "mop":Thing("Mopping","",Int32.Parse(n[0]),Int32.Parse(n[1]),Box(1,1)).Add(new Moppable());break;
            case "top":Of(n[0]).GetComponent<Prioritizable>().top=true;break;
            case "undig":foreach(var g in UnityEngine.Object.World.Where(g=>g.name=="Digging" && g.cell==Grid.XYToCell(Int32.Parse(n[0]),Int32.Parse(n[1]))).ToArray())Destroy(g);break;
            case "plan":Build(n[0].Replace(" ",""),n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),1,1,true,null);break;
            case "built":
                var plan=Of(n[0]);var at=Grid.CellToXY(plan.cell);
                Destroy(plan);
                var done=Build(n[0].Replace(" ",""),n[0],at.x,at.y,1,1,false,null);
                if(n.Length>1)done.Reuse(plan);
                break;
            case "swap":
                var old=Of(n[0]);
                Destroy(old);Loose("Cuprite",n[1],2,48,5).Reuse(old);break;
            case "suit":
                var dock=Of("Suit Dock").GetComponent<SuitLocker>();
                if(n[0]=="stored")dock.smi.sm.isWaitingForSuit.now=false;else dock.ConfigRequestSuit();
                break;
            case "done":
                var go=Of(n[0]);
                foreach(var b in go.parts.OfType<BuildingEnabledButton>())b.IsEnabled^=go.GetComponent<Toggleable>().IsToggleQueued(7);
                foreach(var t in go.parts.OfType<Toggleable>())for(int i=0;i<8;i++)if(t.IsToggleQueued(i))t.Flip(i);
                foreach(var v in go.parts.OfType<Valve>())if(v.QueuedMaxFlow>=0)v.Turn();
                foreach(var d in go.parts.OfType<Door>())d.Finish();
                foreach(var s in go.parts.OfType<LogicSwitch>())s.ToggleRequested=false;
                foreach(var t in go.machines.OfType<StorageTile.Instance>())t.Fill(t.TargetTag.Name);
                foreach(var r in go.parts.OfType<SingleEntityReceptacle>())r.GetActiveRequest=null;
                break;
            case "carried":Carried(Of(n[0]));break;
            case "full":
                foreach(var d in Of(n[0]).parts.OfType<Desalinator>())d.smi.now=d.smi.sm.fullWaitingForEmpty;
                foreach(var t in Of(n[0]).parts.OfType<Toilet>())t.smi.now=t.smi.sm.fullWaitingForClean;
                break;
            case "ripe":Of(n[0]).GetComponent<HarvestDesignatable>().Ripen();break;
            case "harvest":Of(n[0]).GetComponent<HarvestDesignatable>().Ask();break;
            case "spare":Of(n[0]).GetComponent<Harvestable>().ForceCancelHarvest(null);Of(n[0]).GetComponent<HarvestDesignatable>().SetHarvestWhenReady(false);break;
            case "grow":
                var baby=Of(n[0]);var here=Grid.CellToXY(baby.cell);
                var adult=Critter(n[1],here.x,here.y);
                if(n.Length>2)adult.Reuse(gone);
                BenchRun.Identity.Grew(baby,adult);             // Mod.cs calls it when the game names the adult to the baby
                Destroy(baby);gone=baby;
                break;
            case "automate":Of(n[0]).GetComponent<Door>().Automate(Door.ControlState.Locked);break;
        }
        return true;
    }
    static GameObject gone;
    static GameObject Critter(string name,int x,int y){
        var g=Thing("Hatch",name,x,y,Box(1,1));
        g.Add(new Pickupable());Components.Brains.Items.Add(g.Add(new CreatureBrain{species=new Tag("HatchSpecies")}));
        g.Add(new Capturable());g.Add(new FactionAlignment());g.Add(new Butcherable());g.Add(new Prioritizable{value=6});
        return g;
    }
    // What the game does with the errand at its end, which is not the same everywhere.
    static void Carried(GameObject go){
        foreach(var o in go.parts.OfType<Ordered>())o.asked=false;
        foreach(var l in go.parts.OfType<SetLocker>())l.Done();
        foreach(var c in go.parts.OfType<CryoTank>())c.Done();
        foreach(var s in go.parts.OfType<Studyable>())s.Studied=true;
        foreach(var a in go.parts.OfType<Activatable>())a.IsActivated=true;
        foreach(var f in go.parts.OfType<FossilBits>())f.MarkedForDig=false;
        go.parts.RemoveAll(c=>c is ExcavateButton);
        go.machines.RemoveAll(m=>m is POITechItemUnlocks.Instance);
        foreach(var m in go.machines.OfType<MorbRoverMaker.Instance>())m.HasBeenRevealed=true;
        foreach(var l in go.machines.OfType<GravitasLocker.Instance>()){l.IsOpen=!l.IsOpen;l.WorkOrderGiven=false;}
        foreach(var h in go.parts.OfType<GeothermalController>())h.State=GeothermalController.ProgressState.REPAIRED;
        foreach(var g in go.parts.OfType<GeneShuffler>())g.RechargeRequested=false;
        foreach(var b in go.parts.OfType<ObjectDispenser>())b.OnCancelDispense();
        foreach(var d in go.parts.OfType<Door>())d.Unseal();
        foreach(var p in go.parts.OfType<LaunchPad>())p.LandedRocket.CraftInterface.CancelLaunch();
    }
    static void Mark(string action,GameObject go,bool on){
        switch(action){
            case "deconstruct":go.GetComponent<Deconstructable>().chore=on?go.GetComponent<Deconstructable>().chore??new Chore():null;break;
            case "uproot":if(on && !go.GetComponent<Uprootable>().IsMarkedForUproot)go.GetComponent<Uprootable>().Mark(new Chore().id);else if(!on) go.GetComponent<Uprootable>().ForceCancelUproot(null);break;
            case "sweep":
                var tags=go.GetComponent<KPrefabID>().tags;
                if(on==tags.Contains("Garbage"))break;
                if(on){tags.Add("Garbage");Swept(go.GetComponent<Clearable>());}else{tags.Remove("Garbage");Unswept(go);}
                break;
            case "wrangle":go.GetComponent<Capturable>().asked=on;break;
            case "attack":go.GetComponent<FactionAlignment>().asked=on;break;
            case "disinfect":go.GetComponent<Disinfectable>().Mark(on);break;
            case "empty_pipe":foreach(var m in go.parts.OfType<Marked>().Where(m=>!(m is Disinfectable)))m.Mark(on);break;
            default:throw new ArgumentException(action);
        }
    }
    static void Orders(){
        foreach(var name in new[]{"Stone Hatch","Storage Bin","Door","Bed"}){
            var g=Of(name);
            if(name=="Stone Hatch"){g.Add(new Capturable());g.Add(new FactionAlignment());g.Add(new Prioritizable{value=8});}
            else g.Add(new Disinfectable());
        }
        var pipe=UnityEngine.Object.World.First(g=>g.parts.OfType<KSelectable>().First().shown=="Liquid Pipe" && g.parts.OfType<BuildingComplete>().Any());
        pipe.Add(new EmptyConduitWorkable());
        var rail=Build("SolidConduit","Long Rail",2,50,1,1,false,d=>d.ObjectLayer=ObjectLayer.SolidConduit);rail.Add(new KAnimGraphTileVisualizer());rail.Add(new EmptySolidConduitWorkable());
        foreach(var x in new[]{4,5})Loose("Cuprite",x==4?"Ore Four":"Ore Five",x,48,10).Add(new Clearable());
        var vent=Thing("GeothermalVent","Geothermal Vent",10,46,Box(2,2));
        vent.Add(new OccupyArea{OccupiedCellsOffsets=Box(2,2),objectLayers=new[]{ObjectLayer.Building}});vent.Add(new ToggleGeothermalVentConnection());vent.Add(new ConnectionManager());
        // Buttons that leave an errand, beside those of Works
        Func<string,int,GameObject> build=(name,x)=>Build(name.Replace(" ",""),name,x,58,1,1,false,null);
        build("Vat",1).Add(new Dumpable());build("Statue",2).Add(new Carvable());build("Beacon",3).Add(new Activatable{text="Activate"});
        var portal=build("Portal",4);portal.Add(new Activatable{text="Activate"}).Call("Open <b>Portal</b>");
        build("Fossil",5).Add(new FossilBits{text="Excavate Fossil"});build("Dig Site",6).Add(new ExcavateButton{text="Excavate Site"});
        build("Tech Portal",7).machines.Add(new POITechItemUnlocks.Instance{text="Unlock"});build("Rover Maker",8).machines.Add(new MorbRoverMaker.Instance{text="Restore Building"});
        var plant2=build("Heat Plant",12);var pump=plant2.Add(new GeothermalController());plant2.machines.Add(new GeothermalController.StatesInstance{text="Start",master=pump,starts=true});
        Critter("Hatchling",11,58);
        Of("New Vent").Add(new OccupyArea{OccupiedCellsOffsets=Box(1,1),objectLayers=new[]{ObjectLayer.Building}});
        foreach(var x in new[]{9,10}){
            var plant=Thing("BasicPlant",x==9?"Crop":"Other Crop",x,58,Box(1,1));plant.GetComponent<KPrefabID>().tags.Add("Plant");
            plant.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,1)});plant.Add(new Growing{grown=1});plant.Add(new Harvestable());plant.Add(new HarvestDesignatable());plant.Add(new Prioritizable{value=5});
        }
        // Two switches on one building, and everything behind the fog
        var both=Build("Machine","Machine",12,50,1,1,false,null);both.Add(new Toggleable());both.Add(new BuildingEnabledButton());both.Add(new Switch(both.GetComponent<Toggleable>()));
        both.GetComponent<Prioritizable>().value=7;
        var far=Build("Valve","Hidden Valve",42,50,1,1,false,null);far.Add(new Valve());far.Add(new ValveBase());far.GetComponent<Valve>().ChangeFlow(3);
        far.GetComponent<Deconstructable>().chore=new Chore();
        Build("Vat","Hidden Vat",43,52,1,1,false,null).Add(new Dumpable{asked=true});
        Thing("Digging","",43,50,Box(1,1)).Add(new Diggable());
        var spy=Thing("Hatch","Hidden Hatch",44,50,Box(1,1));spy.Add(new Pickupable());spy.Add(new CreatureBrain{species=new Tag("HatchSpecies")});spy.Add(new Capturable{asked=true});spy.Add(new FactionAlignment{asked=true});
        Components.Brains.Items.Add(spy.GetComponent<CreatureBrain>());
        Did.All.Clear();
    }
}
