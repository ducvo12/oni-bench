using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// Reads what a player can see: open floor near the printing pod, and which cots are planned or built.
// The marks are read from Unity's objects, not from the grid cell and not from the adapter's own answer.
namespace CotPilot {
    internal static class Survey {
        internal const string Cot="Bed",Material="SandStone";
        const int Reach=12;

        internal static bool Seen(int x,int y){
            if(x<0 || y<0 || x>=Grid.WidthInCells || y>=Grid.HeightInCells)return false;
            int cell=Grid.XYToCell(x,y);
            return Grid.IsValidCell(cell) && Grid.WorldIdx[cell]==ClusterManager.Instance.activeWorldId && Grid.Visible[cell]>0;
        }
        static bool Floor(int x,int y){return Seen(x,y) && Grid.Solid[Grid.XYToCell(x,y)];}
        static bool Open(int x,int y){return Seen(x,y) && !Grid.Solid[Grid.XYToCell(x,y)];}

        // Why a cot with its bottom left cell here is not a clear, supported place in view, or null.
        internal static string Problem(int x,int y){
            for(int i=0;i<2;i++)for(int j=-1;j<2;j++)if(!Seen(x+i,y+j))return "part of it is not revealed";
            for(int i=0;i<2;i++)for(int j=0;j<2;j++){
                int cell=Grid.XYToCell(x+i,y+j);
                if(Grid.Solid[cell])return "there is solid ground in the way";
                if(Grid.Element[cell].IsLiquid)return "there is liquid there";
                for(int layer=0;layer<(int)ObjectLayer.NumLayers;layer++)
                    if(!Harmless((ObjectLayer)layer) && Grid.Objects[cell,layer]!=null)return "something is already there";
            }
            if(!Floor(x,y-1) || !Floor(x+1,y-1))return "there is no floor under it";
            return null;
        }
        // Things that move by themselves or are carried away, and wallpaper.
        static bool Harmless(ObjectLayer l){
            return l==ObjectLayer.Minion || l==ObjectLayer.Pickupables || l==ObjectLayer.Backwall || l==ObjectLayer.Critter;
        }

        // The nearest clear place on the pod's own floor that can be walked to on the level.
        internal static bool Pick(out int x,out int y){
            x=y=-1;
            foreach(var pod in Components.Telepads.Items){
                if(!pod)continue;
                var o=Grid.CellToXY(Grid.PosToCell(pod.gameObject));
                if(!Seen(o.x,o.y))continue;
                for(int d=1;d<=Reach;d++)foreach(int at in new[]{o.x+d,o.x-d})
                    if(Problem(at,o.y)==null && Walk(o.x,at,o.y)){x=at;y=o.y;return true;}
            }
            return false;
        }
        static bool Walk(int from,int to,int y){
            for(int x=from;x!=to;x+=Math.Sign(to-from))if(!Open(x,y) || !Floor(x,y-1))return false;
            return true;
        }

        internal static string Name(string element){
            var e=ElementLoader.FindElementByName(element);
            return System.Text.RegularExpressions.Regex.Replace(e.name,"<[^>]+>|[^A-Za-z0-9 -]","").Trim();
        }

        static string Line(Building b,string material){
            var at=Grid.CellToXY(Grid.PosToCell(b.gameObject));
            return b.gameObject.GetComponent<KPrefabID>().InstanceID+":"+b.Def.PrefabID+":"+at.x+","+at.y+":"+material;
        }
        static List<string> Sorted(IEnumerable<string> lines){return lines.OrderBy(l=>l,StringComparer.Ordinal).ToList();}
        // Every blueprint of any building.
        internal static List<string> Plans(){
            return Sorted(UnityEngine.Object.FindObjectsByType<Constructable>(FindObjectsSortMode.None)
                .Select(c=>{
                    var made=c.SelectedElementsTags;
                    return Line(c.gameObject.GetComponent<Building>(),made==null || made.Count==0?"":made[0].Name);
                }));
        }
        // Every finished cot.
        internal static List<string> Cots(){
            return Sorted(UnityEngine.Object.FindObjectsByType<BuildingComplete>(FindObjectsSortMode.None)
                .Where(b=>b.Def!=null && b.Def.PrefabID==Cot)
                .Select(b=>Line(b,b.gameObject.GetComponent<PrimaryElement>().Element.id.ToString())));
        }
    }
}
