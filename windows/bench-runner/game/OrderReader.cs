using System;
using System.Linq;
using Newtonsoft.Json;

// Private, one-frame reading for get_orders: every order of one world that the player can see now, wherever it is. MapReader.Look finds them by the rules
// of the map and gives them the keys that every tool uses. Nothing is changed, and the view of the map plays no part. The agent side filters and numbers.
// A harvest that the game started by itself is work without an order, so it is left out.
namespace BenchRun {
    internal sealed class OrderReader {
        readonly Worlds worlds;
        readonly MapReader maps;
        public OrderReader(Worlds shared,MapReader reader){worlds=shared;maps=reader;}

        // <session>|get_orders|<world>. Rows are [key, action, target, x, y, w, h, priority, column and row of the first visible cell in reading order].
        public string Read(string[] q){
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return "{}";
            var orders=maps.Look(new[]{world},null,null).Where(f=>f.Kind=="order" && !f.Automatic).Select(f=>{
                var first=f.At.Select(c=>Grid.CellToXY(c)).OrderByDescending(p=>p.y).ThenBy(p=>p.x).First();
                return new object[]{f.Key,f.Action,f.Type,f.Rect[0],f.Rect[1],f.Rect[2],f.Rect[3],f.Priority,first.x,first.y};
            }).ToArray();
            return JsonConvert.SerializeObject(new{orders,faults=maps.Faults});
        }
    }
}
