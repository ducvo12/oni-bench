using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame reading for the dashboard of the operator: every world that has been discovered, with what the fog still hides. The controller asks for it
// only while the colony is paused, packs it beside the run, and app/viewer.py shows it. No tool can ask for it, no answer has any of it, and nothing here gives
// a world, an object or an order a number that a tool would give later: see Worlds.Peek and Identity.Silent.
namespace BenchRun {
    internal sealed class WorldReader {
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly bool radiation=DlcManager.IsExpansion1Active() && DlcManager.FeatureRadiationEnabled();
        public WorldReader(Worlds shared){worlds=shared;maps=new MapReader(shared,true);}        // not the reader of the tools, which has the last reading of one

        // <session>|snapshot|<kind>. The columns of a world are its cells from the left, row by row from the bottom. An element of -1 is outside the world.
        public string Read(){
            Identity.Silent=true;
            try{
                var all=new StringBuilder("{\"width\":"+Grid.WidthInCells+",\"clock\":"+Exact(GameClock.Instance.GetTimeAsDouble())+",\"radiation\":"+(radiation?"true":"false")+",\"worlds\":[");
                bool more=false;
                maps.Begin();paint.Clear();
                foreach(var w in worlds.Peek()){
                    if(more)all.Append(',');
                    more=true;
                    World(all,w.Key,w.Value);
                }
                all.Append("],\"elements\":").Append(JsonConvert.SerializeObject(maps.Named)).Append(",\"colours\":").Append(JsonConvert.SerializeObject(paint)).Append(",\"faults\":").Append(JsonConvert.SerializeObject(maps.Faults)).Append('}');
                return all.ToString();
            }finally{Identity.Silent=false;}
        }
        // The game paints its pictures of liquids and gases with these. A solid has a drawing instead, which is not here.
        readonly Dictionary<string,string> paint=new Dictionary<string,string>();
        void Paint(Element e){
            if(!e.IsLiquid && !e.IsGas || e.substance==null)return;
            Color32 c=e.substance.uiColour;
            paint[e.id.ToString()]="#"+c.r.ToString("x2")+c.g.ToString("x2")+c.b.ToString("x2");
        }
        static string Exact(double v){return v.ToString("0.###",CultureInfo.InvariantCulture);}
        static string Short(float v){return Single.IsNaN(v) || Single.IsInfinity(v)?"0":v.ToString("G4",CultureInfo.InvariantCulture);}
        void World(StringBuilder all,int number,WorldContainer world){
            Measure(world);
            var elements=new Dictionary<Element,int>();var rooms=new Dictionary<string,int>();var germs=new Dictionary<string,int>();
            StringBuilder element=new StringBuilder(),kg=new StringBuilder(),warm=new StringBuilder(),light=new StringBuilder(),decor=new StringBuilder(),rays=new StringBuilder(),room=new StringBuilder(),
                germ=new StringBuilder(),seen=new StringBuilder(),air=new StringBuilder(),built=new StringBuilder();
            for(int y=bottom;y<=top;y++)for(int x=left;x<=right;x++){
                string comma=x==left && y==bottom?"":",";
                bool inside=MapReader.Inside(world,x,y);
                int c=inside?Grid.XYToCell(x,y):0,n=-1,r=-1;
                if(inside){
                    var e=Grid.Element[c];
                    if(!elements.TryGetValue(e,out n)){elements.Add(e,n=elements.Count);maps.Material(e);Paint(e);}
                    var cavity=Game.Instance.roomProber.GetCavityForCell(c);
                    if(cavity!=null && cavity.room!=null && cavity.room.roomType!=null){
                        string name=cavity.room.roomType.Id;
                        if(!rooms.TryGetValue(name,out r))rooms.Add(name,r=rooms.Count);
                    }
                    if(Grid.DiseaseCount[c]>0 && Grid.DiseaseIdx[c]!=255){
                        string kind=MapReader.Label(Db.Get().Diseases[Grid.DiseaseIdx[c]].Name);
                        int k;
                        if(!germs.TryGetValue(kind,out k))germs.Add(kind,k=germs.Count);
                        germ.Append(germ.Length==0?"":",").Append((y-bottom)*(right-left+1)+x-left).Append(',').Append(k).Append(',').Append(Grid.DiseaseCount[c]);
                    }
                }
                element.Append(comma).Append(n);room.Append(comma).Append(r);
                kg.Append(comma).Append(inside?Short(Grid.Mass[c]):"0");
                warm.Append(comma).Append(inside?Short((float)Math.Round(Grid.Temperature[c]-273.15,1)):"0");
                light.Append(comma).Append(inside?Grid.LightIntensity[c]:0);
                decor.Append(comma).Append(inside?(int)Math.Round(GameUtil.GetDecorAtCell(c)):0);
                if(radiation)rays.Append(comma).Append(inside?Short(Grid.Radiation[c]):"0");
                seen.Append(inside && Grid.Visible[c]!=0?'1':'0');
                built.Append(inside && Grid.Foundation[c]?'1':'0');
                air.Append(inside?MapReader.Air(Grid.Element[c],c):".");
            }
            List<string> shown,whole;
            maps.Pair(world,out shown,out whole);
            var same=new HashSet<string>(whole);
            var plain=new HashSet<string>(shown);
            all.Append("{\"number\":").Append(number).Append(",\"name\":").Append(JsonConvert.SerializeObject(MapReader.Label(world.GetComponent<ClusterGridEntity>().Name)))
                .Append(",\"x\":").Append(left).Append(",\"y\":").Append(bottom).Append(",\"w\":").Append(right-left+1).Append(",\"h\":").Append(top-bottom+1)
                .Append(",\"palette\":").Append(JsonConvert.SerializeObject(elements.OrderBy(e=>e.Value).Select(e=>e.Key.id.ToString())))
                .Append(",\"rooms\":").Append(JsonConvert.SerializeObject(rooms.OrderBy(k=>k.Value).Select(k=>k.Key))).Append(",\"germs\":").Append(JsonConvert.SerializeObject(germs.OrderBy(k=>k.Value).Select(k=>k.Key)))
                .Append(",\"seen\":\"").Append(seen).Append("\",\"built\":\"").Append(built).Append("\",\"air\":\"").Append(air)
                .Append("\",\"element\":[").Append(element).Append("],\"kg\":[").Append(kg).Append("],\"temperature\":[").Append(warm).Append("],\"light\":[").Append(light).Append("],\"decor\":[").Append(decor)
                .Append("],\"radiation\":[").Append(rays).Append("],\"room\":[").Append(room).Append("],\"germ\":[").Append(germ)
                // What the player sees, and what takes its place without the fog: gone are the places in the first list that then no longer hold.
                .Append("],\"objects\":[").Append(String.Join(",",shown.ToArray())).Append("],\"hidden\":[").Append(String.Join(",",whole.Where(o=>!plain.Contains(o)).ToArray()))
                .Append("],\"gone\":[").Append(String.Join(",",shown.Select((o,i)=>same.Contains(o)?-1:i).Where(i=>i>=0).Select(i=>i.ToString()).ToArray())).Append("]}");
        }
        int left,right,bottom,top;
        void Measure(WorldContainer world){
            var low=world.minimumBounds;var high=world.maximumBounds;
            left=(int)low.x;bottom=(int)low.y;right=(int)high.x;top=(int)high.y;
        }
    }
}
