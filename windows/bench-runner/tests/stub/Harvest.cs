// Stand-ins for test_harvest.py. The setting of a plant is in Inspect.cs and its harvest in Game.cs, as traced in the installed game (game/contract.ps1).
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// Steps for test_harvest.py. taken, slow, blocked and jams are those of the other tools, ripe, harvest and spare those of test_orders.py:
//   crop=<name>,<x>,<y>,<h>      a wild plant that grows, with the setting on and the priority 5
//   weed=<name>,<x>,<y>          a plant without a harvest
//   trunk=<name>,<x>,<y>,<branch>...     a plant that has the setting without a harvest, and passes it on to these
//   reaped=<name>                somebody has harvested it, and it grows again
public static partial class Program {
    static bool harvests;
    public static void Reap(HarvestDesignatable plant){if(harvests){Jam();Did.It("setting "+plant.gameObject.name);}}
    static GameObject Plant(string name,int x,int y,int h){
        var g=Thing("BasicPlant",name,x,y,Box(1,h));g.GetComponent<KPrefabID>().tags.Add("Plant");
        g.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,h)});g.Add(new Prioritizable());g.Add(new Uprootable());
        return g;
    }
    static bool Reaping(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("harvest_")){
            var order=new BenchRun.HarvestOrder(worlds,reader,()=>spent+=slow,()=>blocked);
            string text=null;
            frames=0;
            Watch.On=harvests=true;
            try{
                var steps=order.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}      // as Host.cs does it
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message,began=order.Began});}
            Watch.On=harvests=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "crop":
                var crop=Plant(n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),Int32.Parse(n[3]));
                crop.Add(new Growing{grown=.5f});crop.Add(new Harvestable());crop.Add(new HarvestDesignatable());break;
            case "weed":Plant(n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),1);break;
            case "trunk":
                var trunk=Plant(n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),1).Add(new HarvestDesignatable());
                var branches=n.Skip(3).Select(b=>Of(b).GetComponent<HarvestDesignatable>()).ToArray();
                trunk.Passed=on=>{foreach(var b in branches)b.SetHarvestWhenReady(on);};break;
            case "reaped":Of(n[0]).GetComponent<Harvestable>().Reaped();break;
            default:return false;
        }
        return true;
    }
}
