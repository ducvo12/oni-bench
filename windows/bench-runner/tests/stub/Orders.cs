// More stand-ins, for the orders that only game/OrderReader.cs and InspectReader.cs tell about, and for what the game does with orders between two readings.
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
public sealed class Disinfectable:Marked {Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}
public sealed class EmptyConduitWorkable:Marked {Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}
public sealed class EmptySolidConduitWorkable:Marked {Chore chore;protected override Chore Errand{get{return chore;}set{chore=value;}}}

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
    static bool Ordering(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q=="orders"){Orders();return true;}
        if(q.StartsWith("get_orders|")){
            Watch.On=true;
            string text=new BenchRun.OrderReader(worlds,reader).Read(("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2 || !new[]{"mark","unmark","handle","dig","undig","mop","top","plan","built","swap","suit","done","automate"}.Contains(p[0]))return false;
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
            case "automate":Of(n[0]).GetComponent<Door>().Automate(Door.ControlState.Locked);break;
        }
        return true;
    }
    static void Mark(string action,GameObject go,bool on){
        switch(action){
            case "deconstruct":go.GetComponent<Deconstructable>().chore=on?go.GetComponent<Deconstructable>().chore??new Chore():null;break;
            case "uproot":if(on && !go.GetComponent<Uprootable>().IsMarkedForUproot)go.GetComponent<Uprootable>().Mark(new Chore().id);else if(!on) go.GetComponent<Uprootable>().ForceCancelUproot(null);break;
            case "sweep":
                var tags=go.GetComponent<KPrefabID>().tags;
                if(on==tags.Contains("Garbage"))break;
                if(on){tags.Add("Garbage");go.GetComponent<Clearable>().Mark(++handles);}else tags.Remove("Garbage");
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
        // Two switches on one building, and everything behind the fog
        var both=Build("Machine","Machine",12,50,1,1,false,null);both.Add(new Toggleable());both.Add(new BuildingEnabledButton());both.Add(new Switch(both.GetComponent<Toggleable>()));
        both.GetComponent<Prioritizable>().value=7;
        var far=Build("Valve","Hidden Valve",42,50,1,1,false,null);far.Add(new Valve());far.Add(new ValveBase());far.GetComponent<Valve>().ChangeFlow(3);
        far.GetComponent<Deconstructable>().chore=new Chore();
        Thing("Digging","",43,50,Box(1,1)).Add(new Diggable());
        var spy=Thing("Hatch","Hidden Hatch",44,50,Box(1,1));spy.Add(new Pickupable());spy.Add(new CreatureBrain{species=new Tag("HatchSpecies")});spy.Add(new Capturable{asked=true});spy.Add(new FactionAlignment{asked=true});
        Components.Brains.Items.Add(spy.GetComponent<CreatureBrain>());
        Did.All.Clear();
    }
}
