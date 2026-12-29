using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame reading for find: the things of one kind that the player can see now in one world, wherever they are. MapReader.Look finds them by
// the rules of the map and gives them the keys that every tool uses. Nothing is changed, and the view of the map plays no part. The names, the view, the
// distance, the limit and the numbers are for the agent side, which gets the revealed cells of every object for that and no other cell.
namespace BenchRun {
    internal sealed class FindReader {
        readonly Worlds worlds;
        readonly MapReader maps;
        public FindReader(Worlds shared,MapReader reader){worlds=shared;maps=reader;}

        // <session>|find|<world>|<kind>
        public string Read(string[] q){
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return "{}";
            var all=maps.Look(new[]{world},null,null);
            return q[3]=="element"?Ground(world,all):Objects(q[3],all);
        }
        // What fills the revealed cells, without the solid cells that a building made. Rows are [place in names, x, y, kg].
        static string Ground(WorldContainer world,List<Found> all){
            var built=new HashSet<int>(all.Where(f=>f.Solid).SelectMany(f=>f.At));
            var names=new List<string>();
            var place=new Dictionary<Element,int>();
            var cells=new List<object[]>();
            Vector2 low=world.minimumBounds,high=world.maximumBounds;
            for(int y=(int)high.y;y>=(int)low.y;y--)for(int x=(int)low.x;x<=(int)high.x;x++){
                if(!MapReader.Inside(world,x,y))continue;
                int cell=Grid.XYToCell(x,y),n;
                if(Grid.Visible[cell]==0)continue;
                var e=Grid.Element[cell];
                if(built.Contains(cell) && !e.IsGas && !e.IsLiquid && !e.IsVacuum)continue;
                if(!place.TryGetValue(e,out n)){place[e]=n=names.Count;names.Add(MapReader.Clean(e.name));}
                cells.Add(new object[]{n,x,y,Grid.Mass[cell]});
            }
            return JsonConvert.SerializeObject(new{names,cells,faults=new string[0]});
        }
        // at: column and row of every revealed cell that it is on, one after the other. goods: [type, kg, count] of what is stored in it.
        static string Objects(string kind,List<Found> all){
            var faults=new List<string>();
            var objects=new List<object>();
            foreach(var f in all.Where(f=>Is(f,kind)))try{
                float? kg=null;int? count=null;
                List<object[]> goods=null;
                if(kind=="debris")Weigh(f.Go,out kg,out count);
                if(kind=="stored"){
                    goods=new List<object[]>();
                    foreach(var item in InspectReader.Kept(f.Go)){
                        string symbol;bool units;
                        Weigh(item,out kg,out count);
                        goods.Add(new object[]{MapReader.Goods(item,out symbol,out units),kg,count});
                    }
                    int? bolts=InspectReader.Bolts(f.Go);
                    if(bolts!=null)goods.Add(new object[]{"Radbolts",null,bolts});
                    if(goods.Count==0)continue;
                }
                objects.Add(new{key=f.Key,type=f.Type,name=InspectReader.Called(f.Go),rect=f.Rect,kg,count,goods,
                    at=f.At.Select(c=>Grid.CellToXY(c)).SelectMany(p=>new[]{p.x,p.y})});
            }catch(Exception e){faults.Add(kind+": "+e.GetType().Name);}                       // the others are still right, and the answer says that something is missing
            return JsonConvert.SerializeObject(new{objects,faults});
        }
        static bool Is(Found f,string kind){
            switch(kind){
                case "debris":case "plant":return f.Kind==kind;
                case "duplicant":return f.Kind=="entity" && f.Go.GetComponent<MinionIdentity>();
                case "critter":return f.Kind=="entity" && !f.Go.GetComponent<MinionIdentity>();
            }
            if(f.Kind!="building")return false;
            bool built=f.Go.GetComponent<Building>();
            switch(kind){
                case "stored":return true;
                case "utility":return f.Net!=null;                  // a joint plate is a tile and a line, as for inspect_cell
                case "building":return built && !f.Utility;
                case "geyser":return !built && f.Go.GetComponent<Geyser>();
                case "feature":return !built && !f.Go.GetComponent<Geyser>();
            }
            throw new FormatException();
        }
        static void Weigh(GameObject item,out float? kg,out int? count){
            string symbol;bool units;
            var pe=item.GetComponent<PrimaryElement>();
            MapReader.Goods(item,out symbol,out units);
            kg=pe.Mass;count=units?(int?)Mathf.RoundToInt(pe.Units):null;
        }
    }
}
