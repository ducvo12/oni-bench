// Stand-ins for test_mop.py: what the mop tool does with one cell, as traced in the installed game (game/contract.ps1). Like there, the tool trusts its caller with the
// fog, asks for the floor before the depth, gives an order the priority of its menu, and a new marker starts one frame later.
using System;
using System.Linq;
using UnityEngine;

public sealed class MopTool {
    public static MopTool Instance=new MopTool();
    public static float maxMopAmt=150;
    void OnDragTool(int cell,int distance){
        Program.Jam();
        if(DebugHandler.InstantBuildMode)throw new InvalidOperationException("the caller did not look for the instant mode");
        int below=Grid.CellBelow(cell);
        if(Grid.Visible[cell]==0 || Grid.IsValidCell(below) && Grid.Visible[below]==0)throw new InvalidOperationException("the caller did not look at the fog");
        if(Grid.Solid[cell] || !Grid.Element[cell].IsLiquid || Grid.Objects[cell,(int)ObjectLayer.MopPlacer]!=null)throw new InvalidOperationException("nothing for this tool");
        if(!Grid.IsValidCell(below) || !Grid.Solid[below] || Grid.Mass[cell]>maxMopAmt)throw new InvalidOperationException("the tool would refuse");
        Did.It("mop "+cell);
        if(Program.Dud)return;
        Program.Puddle(cell);
    }
}

// Steps for test_mop.py. slow, blocked, jams and instant are those of the other tools:
//   dud=on             the tool gives no order
//   notool=on          there is no mop tool
//   wet=<x>,<y>,<kg>   water there, whatever was there before
public static partial class Program {
    public static bool Dud;
    public static void Puddle(int cell){
        var at=Grid.CellToXY(cell);
        var g=Thing("Mopping","",at.x,at.y,Box(1,1));
        g.Add(new Prioritizable{value=3});                              // what the player chose last in the priority screen
        var marker=g.Add(new Moppable{isSpawned=false});
        Frames.In(0,marker,()=>marker.isSpawned=true);
    }
    static bool Mopping(BenchRun.Worlds worlds,string q){
        if(q.StartsWith("mop_area|")){
            var area=new BenchRun.MopArea(worlds,()=>spent+=slow,()=>blocked);
            string text=null;
            frames=0;
            Watch.On=true;
            try{
                var steps=area.Start(("s|"+q).Split('|'));
                for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;frames++;Frames.Next();}      // as Host.cs does it
            }catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message,began=area.Began});}
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "dud":Dud=true;break;
            case "notool":MopTool.Instance=null;break;
            case "wet":
                int c=Grid.XYToCell(Int32.Parse(n[0]),Int32.Parse(n[1]));
                Grid.Element[c]=ElementLoader.All[SimHashes.Water];Grid.Mass[c]=F(n[2]);Grid.Solid[c]=false;
                break;
            default:return false;
        }
        return true;
    }
}
