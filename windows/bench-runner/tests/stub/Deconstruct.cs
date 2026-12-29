// Stand-ins for test_deconstruct.py: the filter of the deconstruct tool and what a building does when it is to be taken down, as traced in the installed game
// (game/contract.ps1). A building that the player may not take down is not looked after here: the caller has to ask first.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed class DeconstructTool {
    public static readonly DeconstructTool Instance=new DeconstructTool();
    static readonly Dictionary<int,string> layers=new Dictionary<int,string>{{1,"Buildings"},{39,"Buildings"},{2,"BackWall"},{9,"Tiles"},{12,"GasPipes"},{15,"GasPipes"},{16,"LiquidPipes"},{19,"LiquidPipes"},
        {20,"SolidConduits"},{23,"SolidConduits"},{26,"Wires"},{29,"Wires"},{30,"Logic"},{31,"Logic"}};
    public string GetFilterLayerFromGameObject(GameObject go){
        string layer;
        var b=go.parts.OfType<Building>().First();
        return layers.TryGetValue((int)(b.layer??b.Def.ObjectLayer),out layer)?layer:"Default";
    }
}
public sealed partial class Deconstructable {
    public bool allowDeconstruction=true,replaced;
    public void QueueDeconstruction(bool userTriggered){
        Program.Jam();
        if(!userTriggered || !allowDeconstruction || chore!=null)throw new InvalidOperationException("the caller did not look");
        Did.It("deconstruct "+gameObject.name);
        if(!replaced)chore=new Chore();
    }
}

// Steps for test_deconstruct.py. taken, slow, blocked and jams are those of the other tools:
//   piece=<type>,<name>,<x>,<y>,<w>,<h>,<layer>     a finished building in this layer of the game
//   fixed=<name>                                    the player may not take it down
//   bare=<name>                                     it cannot be taken down at all
//   above=<name>                                    a blueprint is going to replace it
//   wreck=<name>,<x>,<y>                            no building, but it has the same part
//   instant=on                                      the game builds and takes down at once
public static partial class Program {
    static bool Removing(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("deconstruct_")){
            var order=new BenchRun.DeconstructOrder(worlds,reader,()=>spent+=slow,()=>blocked);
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
            case "piece":Build(n[0],n[1],Int32.Parse(n[2]),Int32.Parse(n[3]),Int32.Parse(n[4]),Int32.Parse(n[5]),false,d=>{d.ObjectLayer=(ObjectLayer)Int32.Parse(n[6]);d.IsFoundation=n[0].EndsWith("Tile");});break;
            case "fixed":Of(n[0]).GetComponent<Deconstructable>().allowDeconstruction=false;break;
            case "bare":Of(n[0]).parts.RemoveAll(c=>c is Deconstructable);break;
            case "above":Of(n[0]).GetComponent<Deconstructable>().replaced=true;break;
            case "wreck":
                var ruin=Thing("PropHanger",n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),Box(1,1));
                ruin.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,1),objectLayers=new[]{ObjectLayer.Building}});ruin.Add(new Deconstructable());ruin.Add(new Prioritizable());break;
            case "instant":DebugHandler.InstantBuildMode=true;break;
            default:return false;
        }
        return true;
    }
}
