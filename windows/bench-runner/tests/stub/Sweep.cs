// Stand-ins for test_sweep.py: what an item does when it is marked for sweeping, as traced in the installed game (game/contract.ps1). An item that cannot be swept
// is not looked after here: the caller has to ask first.
using System;
using System.Linq;
using UnityEngine;

public sealed class ObjectLayerListItem {}
public sealed partial class Pickupable {
    public ObjectLayerListItem objectLayerListItem=new ObjectLayerListItem();
    public Clearable Clearable{get{return GetComponent<Clearable>();}}
    public KPrefabID KPrefabID{get{return GetComponent<KPrefabID>();}}
}
public sealed partial class Clearable {
    public bool isClearable=true,Refuses;
    public void MarkForClear(bool restoringFromSave=false,bool allowWhenStored=false){
        Program.Jam();
        var item=GetComponent<Pickupable>();
        if(!isClearable || restoringFromSave || allowWhenStored || item.objectLayerListItem==null)throw new InvalidOperationException("the caller did not look");
        Did.It("sweep "+gameObject.name);
        if(item.KPrefabID.tags.Contains("Garbage") || item.IsEntombed || Refuses)return;
        item.KPrefabID.tags.Add("Garbage");
        Program.Swept(this);
    }
}

// Steps for test_sweep.py. taken, slow, blocked and jams are those of the other tools:
//   lump=<type>,<name>,<x>,<y>      a loose item that can be swept, with the priority 8 from before, which only counts while it is marked
//   rigid=<name>                    it cannot be swept, such as a robot
//   unlisted=<name>                 it is not in the list of the items on its tile
//   minion=<name>                   the game sees a duplicant in it
//   buried=<name>, refuses=<name>   it is inside a tile, or the game does not take the mark
public static partial class Program {
    // The game counts who needs the priority of an object
    public static void Swept(Clearable item){item.Flag(true);item.Mark(++handles);foreach(var p in item.gameObject.parts.OfType<Prioritizable>())p.idle=false;}
    public static void Unswept(GameObject go){foreach(var c in go.parts.OfType<Clearable>())c.Flag(false);foreach(var p in go.parts.OfType<Prioritizable>())p.idle=true;}
    static bool Sweeping(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("sweep_")){
            var order=new BenchRun.SweepOrder(worlds,reader,()=>spent+=slow,()=>blocked);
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
            case "lump":
                var lump=Loose(n[0],n[1],Int32.Parse(n[2]),Int32.Parse(n[3]),10);
                lump.Add(new Clearable());lump.Add(new Prioritizable{value=8,idle=true});break;
            case "rigid":Of(n[0]).GetComponent<Clearable>().isClearable=false;break;
            case "unlisted":Of(n[0]).GetComponent<Pickupable>().objectLayerListItem=null;break;
            case "minion":Of(n[0]).GetComponent<KPrefabID>().tags.Add("BaseMinion");break;
            case "buried":Of(n[0]).GetComponent<Pickupable>().IsEntombed=true;break;
            case "refuses":Of(n[0]).GetComponent<Clearable>().Refuses=true;break;
            default:return false;
        }
        return true;
    }
}
