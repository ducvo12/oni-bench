// Stand-ins for test_cancel.py: what the game does when an order is cancelled, as traced in the installed game (game/contract.ps1). The event of the cancel tool
// reaches everything on an object. A cancelled blueprint or marker is only gone in the next frame. A blueprint takes all digs and uproots under it with it, also
// those that somebody ordered before, and orders the ones that it needs again if only they are cancelled.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public static class BoxedBools {public static readonly object True=true;}
public static class EventExtensions {
    public static void Trigger(this GameObject go,int hash,object data){
        if(hash!=2127324410)throw new InvalidOperationException("not the event of the cancel tool");
        BuildingDef.Native(()=>{Program.Cancelled(go,data);return 0;});
    }
}
public sealed partial class Constructable {
    public bool IsReplacementTile;
    public readonly HashSet<Uprootable> Uproots=new HashSet<Uprootable>();
    HashSet<Uprootable> pendingUproots;
    public Constructable(){pendingUproots=Uproots;}
    bool IsCellDigRequired(int cell){return Grid.Solid[cell] && !Grid.Foundation[cell];}
    public bool Digs(int cell){return !IsReplacementTile && IsCellDigRequired(cell);}
}

// Steps for test_cancel.py:
//   needs=<blueprint>,<plant>     the blueprint has ordered the uproot of the plant itself
//   over=<blueprint>              it replaces a tile, so it needs no dig
//   cling=on                      cancelled markers and blueprints do not go away
//   jams=<n>                      the game fails after so many more cancelled orders
//   locks=<name>                  the button of it cannot be pressed now
//   pile=<item>,<item>            the first one lies on the tile of the second
//   taken                         frames of the last call, and what the game was asked to do
public static partial class Program {
    static bool cling;
    static int jams=Int32.MaxValue;
    public static void Jam(){if(jams--<=0)throw new InvalidOperationException("the native cancel failed");}
    // What listens to the event of the cancel tool. An order that was not chosen must not get it.
    public static void Cancelled(GameObject go,object data){
        Jam();
        Did.It("cancel "+go.name);
        var plan=go.parts.OfType<Constructable>().FirstOrDefault();
        if(plan!=null){foreach(var u in plan.Uproots)u.ForceCancelUproot(null);plan.Uproots.Clear();}
        foreach(var d in go.parts.OfType<Deconstructable>())d.CancelDeconstruction();
        foreach(var u in go.parts.OfType<Uprootable>())u.ForceCancelUproot(null);
        foreach(var h in go.parts.OfType<Harvestable>())h.ForceCancelHarvest(null);
        if(go.parts.OfType<Pickupable>().Any())foreach(var c in UnityEngine.Object.World.Where(g=>g.cell==go.cell).SelectMany(g=>g.parts.OfType<Clearable>()).ToArray())c.CancelClearing();
        bool dig=go.parts.OfType<Diggable>().Any();
        if(cling || plan==null && !dig && !go.parts.OfType<Moppable>().Any())return;
        Frames.In(dig && !Equals(data,true)?2:0,go,()=>{
            if(!UnityEngine.Object.World.Contains(go))return;
            Destroy(go);
            if(plan!=null)Clean(go);
            else if(dig && UnityEngine.Object.World.Any(g=>g.Cells().Contains(go.cell) && g.parts.OfType<Constructable>().Any(c=>c.Digs(go.cell)))){
                var at=Grid.CellToXY(go.cell);
                Thing("Digging","",at.x,at.y,Box(1,1)).Add(new Diggable());
            }
        });
    }
    // As Constructable.OnCleanUp, also when it is done
    static void Clean(GameObject plan){
        foreach(var g in UnityEngine.Object.World.Where(g=>g.Cells().Any(plan.Cells().Contains)).ToArray()){
            if(g.parts.OfType<Diggable>().Any()){Destroy(g);continue;}
            foreach(var u in g.parts.OfType<Uprootable>())if(u.IsMarkedForUproot)u.ForceCancelUproot(null);
        }
    }
    static bool Taking(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q=="taken"){Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{frames}));return true;}
        if(q.StartsWith("cancel_")){
            var order=new BenchRun.CancelOrders(worlds,reader,()=>spent+=slow,()=>blocked);
            string text=null;
            frames=0;
            Watch.On=true;
            try{
                var steps=order.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}      // as Host.cs does it
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message,began=order.Began});}
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "needs":
                var plant=Of(n[1]).GetComponent<Uprootable>();
                if(!plant.IsMarkedForUproot)plant.Mark(new Chore().id);
                Of(n[0]).GetComponent<Constructable>().Uproots.Add(plant);
                break;
            case "over":Of(n[0]).GetComponent<Constructable>().IsReplacementTile=true;break;
            case "cling":cling=true;break;
            case "jams":jams=Int32.Parse(p[1]);break;
            case "pile":Of(n[0]).cell=Of(n[1]).cell;break;
            case "locks":
                foreach(var o in Of(n[0]).parts.OfType<Ordered>())o.free=false;
                foreach(var b in Of(n[0]).parts.OfType<SideButton>())b.free=false;
                break;
            default:return false;
        }
        return true;
    }
}
