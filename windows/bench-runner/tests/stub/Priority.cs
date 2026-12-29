// Stand-ins for test_priority.py: the filters of the priority tool and how a priority passes from one object to another, as traced in the installed game
// (game/contract.ps1).
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed partial class Prioritizable {
    public bool showIcon=true;
    public Action<PrioritySetting> onPriorityChanged;
    void Changing(){if(Program.Priorities){Program.Jam();Did.It("priority "+gameObject.name);}}
}
public sealed class PrioritizeTool {
    public static readonly PrioritizeTool Instance=new PrioritizeTool();
    static bool Has<T>(GameObject go){return go.parts.OfType<T>().Any();}
    public string GetFilterLayerFromGameObject(GameObject go){
        if(Has<Constructable>(go) || go.parts.OfType<Deconstructable>().Any(d=>d.IsMarkedForDeconstruction()))return ToolParameterMenu.FILTERLAYERS.CONSTRUCTION;
        if(Has<Diggable>(go))return ToolParameterMenu.FILTERLAYERS.DIG;
        return Has<Clearable>(go) || Has<Moppable>(go) || Has<StorageLocker>(go)?ToolParameterMenu.FILTERLAYERS.CLEAN:ToolParameterMenu.FILTERLAYERS.OPERATE;
    }
}

// Steps for test_priority.py. taken, slow, blocked and jams are those of the other tools:
//   prio=<name>,<value>          gives it a priority that can be set
//   idle=<name>                  it has the part, but nothing to do that has a priority
//   bin=<name>                   it is a storage bin
//   potted=<plot>,<plant>        the plant grows in the plot, so the game keeps their priorities equal. With ,loaded as after a load: then only the plot passes its own on
//   heir=<blueprint>             the blueprint passes its priority on to the digs on its tiles
//   pit=<x>,<y>                  a tile to dig, with a priority
//   levels=<name>;<name>...      prints the priorities of these objects
public static partial class Program {
    public static bool Priorities;
    static bool Ranking(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("prioritize_")){
            var order=new BenchRun.PriorityOrder(worlds,reader,()=>spent+=slow,()=>blocked);
            string text=null;
            frames=0;
            Watch.On=Priorities=true;
            try{
                var steps=order.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}      // as Host.cs does it
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message,began=order.Began});}
            Watch.On=Priorities=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "prio":
                var own=Of(n[0]).GetComponent<Prioritizable>();
                if(!own)Of(n[0]).Add(own=new Prioritizable());
                own.value=Int32.Parse(n[1]);break;
            case "idle":Of(n[0]).GetComponent<Prioritizable>().idle=true;break;
            case "bin":Of(n[0]).Add(new StorageLocker());break;
            case "potted":
                GameObject plot=Of(n[0]),plant=Of(n[1]);
                var pot=new PlantablePlot{Occupant=plant};
                plot.Add(pot);
                if(!plant.GetComponent<ReceptacleMonitor>())plant.Add(new ReceptacleMonitor());
                plant.GetComponent<ReceptacleMonitor>().Replanted=true;plant.GetComponent<ReceptacleMonitor>().Plot=pot;
                Prioritizable a=plot.GetComponent<Prioritizable>(),b=plant.GetComponent<Prioritizable>();
                b.showIcon=false;
                a.onPriorityChanged+=s=>b.SetMasterPriority(s);
                if(n.Length<3){b.value=a.value;b.onPriorityChanged+=s=>a.SetMasterPriority(s);}
                break;
            case "heir":
                var plan=Of(n[0]);
                plan.GetComponent<Prioritizable>().onPriorityChanged+=s=>{foreach(var g in UnityEngine.Object.World.Where(g=>g.parts.OfType<Diggable>().Any() && plan.footprint.Contains(g.cell)).ToArray())g.GetComponent<Prioritizable>().SetMasterPriority(s);};break;
            case "pit":var pit=Thing("Digging","",Int32.Parse(n[0]),Int32.Parse(n[1]),Box(1,1));pit.Add(new Diggable());pit.Add(new Prioritizable());break;
            case "levels":
                Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(p[1].Split(';').Select(Of).Select(g=>g.GetComponent<Prioritizable>()).Select(x=>x.top?(object)"!":x.value)));break;
            default:return false;
        }
        return true;
    }
}
