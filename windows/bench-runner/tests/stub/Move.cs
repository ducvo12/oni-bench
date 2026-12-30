// Stand-ins for test_move.py: what a duplicant and a loose item do when the player moves them, as traced in the installed game (game/contract.ps1). An item gets a
// mark, and its destination a marker with a list of the items. The marker can only be found on its tile after it has been spawned, in the next frame. Whoever moves
// something that the game would not move is told so here: the caller has to ask first.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed class Navigator:KMonoBehaviour {
    public readonly HashSet<int> Walled=new HashSet<int>();
    public bool Lost;
    public bool CanReach(int cell){return !Lost && !Walled.Contains(cell) && !Grid.Solid[cell] && Grid.WorldIdx[cell]==Grid.WorldIdx[gameObject.cell];}
}
public static class MoveToLocationMonitor {
    public sealed class Machine {public object satisfied=new object(),moving=new object();}
    public sealed class Instance {
        public Machine sm=new Machine();
        public GameObject who;public int targetCell;public bool Barred,Refuses;
        object now;
        public Instance(){now=sm.satisfied;}
        public bool HasInvalidTagsToMove(){return Barred;}
        public bool IsInsideState(object s){return now==s;}
        public void MoveToLocation(int cell){
            Program.Jam();
            if(Barred || !who.GetComponent<Navigator>().CanReach(cell))throw new InvalidOperationException("the caller did not look");
            var at=Grid.CellToXY(cell);
            Did.It("send "+who.name+" "+at.x+","+at.y);
            targetCell=cell;now=Refuses?sm.satisfied:sm.moving;
        }
    }
}
public sealed class CancellableMove:KMonoBehaviour {
    readonly List<Ref<Movable>> movables=new List<Ref<Movable>>();
    public List<Ref<Movable>> movingObjects{get{return movables;}}
    public void SetMovable(Movable m){if(!movables.Any(r=>r.Get()==m))movables.Add(new Ref<Movable>{it=m});}
    public void OnCancel(Movable only){
        Program.Jam();
        foreach(var r in movables.Where(r=>only==null || r.Get()==only).ToArray()){r.Get().ClearMove();movables.Remove(r);}
        if(movables.Count==0)Frames.In(0,gameObject,()=>Program.Unmark(gameObject));
    }
}
public sealed class Movable:Workable {
    public string needs;public bool Refuses;
    Storage proxy;
    public bool IsMarkedForMove{get;private set;}
    public Storage StorageProxy{get{return proxy?proxy:null;}}
    public bool HasTagRequiredToMove(){return needs==null || GetComponent<KPrefabID>().tags.Contains(needs);}
    public bool CanMoveTo(int cell){return !Grid.Solid[cell] && Grid.WorldIdx[cell]==Grid.WorldIdx[gameObject.cell];}
    public void MoveToLocation(int cell){
        Program.Jam();
        if(IsMarkedForMove || !HasTagRequiredToMove() || !CanMoveTo(cell))throw new InvalidOperationException("the caller did not look");
        var at=Grid.CellToXY(cell);
        Did.It("haul "+GetComponent<KSelectable>().shown+" "+at.x+","+at.y);
        if(Refuses)return;
        var there=Grid.Objects[cell,(int)ObjectLayer.MovePlacer];
        proxy=(there??Program.Marker(cell)).GetComponent<Storage>();
        MarkForMove();
    }
    void MarkForMove(){
        // the event of the cancel tool, which a sweep of the item hears, and takes the whole pile back
        if(GetComponent<KPrefabID>().tags.Contains("Garbage"))foreach(var c in UnityEngine.Object.World.Where(g=>g.cell==gameObject.cell).SelectMany(g=>g.parts.OfType<Clearable>()).ToArray())c.CancelClearing();
        IsMarkedForMove=true;
        var shown=GetComponent<KSelectable>();
        shown.group=shown.group??new StatusItemGroup();
        shown.group.all.Add(new StatusItemGroup.Entry{item=new StatusItem{Id="MarkedForMove"},text="Pending Move"});
        proxy.GetComponent<CancellableMove>().SetMovable(this);
        BenchRun.Identity.Relocated(this);                              // as Mod.cs does it
    }
    public void OnClickCancel(){Did.It("cancel haul "+GetComponent<KSelectable>().shown);if(StorageProxy)StorageProxy.GetComponent<CancellableMove>().OnCancel(this);}
    public void ClearMove(){BenchRun.Endings.Moved(this);IsMarkedForMove=false;proxy=null;GetComponent<KSelectable>().group.all.RemoveAll(e=>e.item.Id=="MarkedForMove");}
    // A duplicant takes a part of a marked stack, which gets the same destination.
    public void Split(Movable part){part.proxy=proxy;part.MarkForMove();}
}

// Steps for test_move.py. taken, slow, blocked and jams are those of the other tools:
//   walker=<name>,<x>,<y>           a duplicant who can be sent
//   ore=<type>,<name>,<x>,<y>       a loose item that can be moved and swept
//   ordinary=<name>                 what is there already can be moved
//   apart=<name>,<x>,<y>             the duplicant cannot get to that tile
//   down=<name>, up=<name>          is incapacitated, or no longer
//   barred=<name>, tied=<name>      the game has no button for the duplicant, or for the item
//   aloof=<name>                    does not take a target
//   haul=<item>,<x>,<y>             the player ordered it before
//   take=<item>,<new name>          somebody takes a part of the stack and carries it
//   spawn=<n>                       a new marker is there after so many frames
//   goals=<name>;<name>...          prints where these duplicants are sent
//   markers=on                      prints the markers: x, y, priority and items
public static partial class Program {
    static int spawn=1;
    public static GameObject Marker(int cell){
        var at=Grid.CellToXY(cell);
        var g=Thing("MovePickupablePlacer","Move marker",at.x,at.y,Box(1,1));
        g.GetComponent<KSelectable>().IsSelectable=false;
        g.Add(new Storage{showInUI=false});
        var move=g.Add(new CancellableMove{isSpawned=false});var rank=g.Add(new Prioritizable{idle=true});
        Frames.In(spawn,g,()=>{move.isSpawned=true;rank.idle=false;});
        return g;
    }
    public static void Unmark(GameObject g){if(UnityEngine.Object.World.Contains(g))Destroy(g);}
    static MoveToLocationMonitor.Instance Legs(string name){return Of(name).machines.OfType<MoveToLocationMonitor.Instance>().First();}
    static bool Moving(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("move_")){
            var order=new BenchRun.MoveOrder(worlds,reader,()=>spent+=slow,()=>blocked);
            string text=null;
            Frames.Next();                                              // the call comes a frame after whatever was before
            frames=0;
            Watch.On=Priorities=true;
            try{
                var steps=order.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}      // as Host.cs does it
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message,began=order.Began});}
            Watch.On=Priorities=false;
            Console.WriteLine(text);
            Frames.Next();                                              // the next call comes later
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "walker":
                Person(n[0],Int32.Parse(n[1]),Int32.Parse(n[2]));
                var who=Of(n[0]);who.name=n[0];who.Add(new Navigator());who.machines.Add(new MoveToLocationMonitor.Instance{who=who});break;
            case "ore":
                var ore=Loose(n[0],n[1],Int32.Parse(n[2]),Int32.Parse(n[3]),10);
                ore.Add(new Clearable());ore.Add(new Prioritizable{value=8,idle=true});ore.Add(new Movable());break;
            case "ordinary":Of(n[0]).Add(new Movable());break;
            case "apart":Of(n[0]).GetComponent<Navigator>().Walled.Add(Grid.XYToCell(Int32.Parse(n[1]),Int32.Parse(n[2])));break;
            case "down":Of(n[0]).GetComponent<KPrefabID>().tags.Add("Incapacitated");break;
            case "up":Of(n[0]).GetComponent<KPrefabID>().tags.Remove("Incapacitated");break;
            case "barred":Legs(n[0]).Barred=true;break;
            case "tied":Of(n[0]).GetComponent<Movable>().needs="Trussed";break;
            case "aloof":
                foreach(var m in Of(n[0]).parts.OfType<Movable>())m.Refuses=true;
                foreach(var m in Of(n[0]).machines.OfType<MoveToLocationMonitor.Instance>())m.Refuses=true;
                break;
            case "haul":Of(n[0]).GetComponent<Movable>().MoveToLocation(Grid.XYToCell(Int32.Parse(n[1]),Int32.Parse(n[2])));for(int i=0;i<=spawn;i++)Frames.Next();Did.All.Clear();break;
            case "take":
                var from=Of(n[0]);var part=Loose("Cuprite",n[1],0,0,1);
                part.cell=from.cell;part.footprint=new[]{from.cell};part.Add(new Movable());from.GetComponent<Movable>().Split(part.GetComponent<Movable>());
                part.GetComponent<KPrefabID>().tags.Add("Stored");part.GetComponent<Pickupable>().storage=part.GetComponent<Pickupable>();break;
            case "spawn":spawn=Int32.Parse(p[1]);break;
            case "goals":
                Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(p[1].Split(';').Select(Legs).Select(l=>l.IsInsideState(l.sm.moving)?new[]{Grid.CellToXY(l.targetCell).x,Grid.CellToXY(l.targetCell).y}:null)));break;
            case "markers":
                Frames.Next();
                Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(UnityEngine.Object.World.Where(g=>g.parts.OfType<CancellableMove>().Any()).Select(g=>{
                    var at=Grid.CellToXY(g.cell);var rank=g.GetComponent<Prioritizable>();
                    return new object[]{at.x,at.y,rank.top?(object)"!":rank.value,g.GetComponent<CancellableMove>().movingObjects.Select(r=>r.Get().GetComponent<KSelectable>().shown).ToArray()};
                })));break;
            default:return false;
        }
        return true;
    }
}
