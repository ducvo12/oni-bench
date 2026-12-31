using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame observation for map-v1. No game state is changed. Only visible
// indices enter the snapshot. A full bounding box is the sole clipping exception.
//
// Entities() and Feature() are adapted from oni-ai-colony-agent (mod/Source/Api/ApiCritters.cs, ApiStatusReader.cs,
// ApiInspectReader.cs at 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0), Copyright (c) 2026 ONI AI Colony Agent contributors,
// MIT License. The full notice is in THIRD_PARTY_NOTICES.md beside this file.
namespace BenchRun {
    // The benchmark's numbers for planetoids and rocket interiors, the same for every tool of a run. Home is 1. Another one gets the next number
    // when it is first seen to be viewable and keeps it, also after it is gone. The game's own IDs stay here, and a hidden world never takes a number.
    internal sealed class Worlds {
        readonly List<WorldContainer> known=new List<WorldContainer>{ClusterManager.Instance.GetStartWorld()};
        // As in the game's list of worlds to look at, which has rocket interiors too. A dismantled rocket leaves WorldContainers at once.
        static bool Viewable(WorldContainer w){return w && w.IsDiscovered && ClusterManager.Instance.WorldContainers.Contains(w);}
        // Every world that the player can view now, by number.
        public SortedDictionary<int,WorldContainer> All(){
            known.AddRange(ClusterManager.Instance.WorldContainers.Where(w=>Viewable(w) && !known.Contains(w))
                .OrderBy(w=>w.DiscoveryTimestamp).ThenBy(w=>w.id).ToArray());
            var all=new SortedDictionary<int,WorldContainer>();
            for(int i=0;i<known.Count;i++)if(Viewable(known[i]))all.Add(i+1,known[i]);
            return all;
        }
        // The same for the operator's snapshot: with the numbers that All would give now, but without giving them.
        public List<KeyValuePair<int,WorldContainer>> Peek(){
            return known.Concat(ClusterManager.Instance.WorldContainers.Where(w=>Viewable(w) && !known.Contains(w)).OrderBy(w=>w.DiscoveryTimestamp).ThenBy(w=>w.id))
                .Select((w,i)=>new KeyValuePair<int,WorldContainer>(i+1,w)).Where(p=>Viewable(p.Value)).ToList();
        }
        // The world with this number if the player can view it now, else null, whatever the reason.
        public WorldContainer Find(int number){
            WorldContainer w;
            return All().TryGetValue(number,out w)?w:null;
        }
    }

    // One thing that Observe or Entity found, for InspectReader.cs, OrderReader.cs and FindReader.cs: a building, a plant and so on, or an order on it with a key of its own.
    internal sealed class Found {
        public GameObject Go;
        public WorldContainer World;
        public string Kind,Key,Type,Action,Net;                     // Kind as in the map: building, order, plant, debris or entity
        public int[] Rect;
        public object Priority,Reading;                             // Reading: what a wire, pipe or rail carries
        public int[] At;                                            // the revealed cells that it is on
        public Errand Errand;                                       // of the order configure
        public Movable Item;                                        // of the order move_to. Go is the marker at the destination, which has the priority
        public bool Automatic;                                      // an errand that the game gave by itself, which nobody ordered
        public bool Utility,Solid;                                  // Solid: its tiles are filled by the building, not by the ground
        public int? Links;
        public readonly List<Port> Ports=new List<Port>();
    }
    internal sealed class Port {public string Net,Role;public int Cell;public int? Way;}

    internal sealed class MapReader {
        readonly Worlds worlds;
        public MapReader(Worlds shared,bool operators=false){worlds=shared;whole=operators;}
        readonly bool whole;                                        // Only for WorldReader.cs: through is on while it reads what the fog hides
        bool through;
        public Dictionary<string,object> Named {get{return elements;}}
        public void Begin(){if(!whole)throw new InvalidOperationException();elements.Clear();Faults.Clear();}
        // Every record of a world twice, as JSON and with cells of the grid: as the player sees it, and with everything that is there.
        public void Pair(WorldContainer place,out List<string> shown,out List<string> all){
            if(!whole)throw new InvalidOperationException();
            var things=new Things();
            world=place;
            try{
                found=new List<Found>();objects.Clear();
                Scan(things);
                shown=objects.Select(o=>JsonConvert.SerializeObject(o)).ToList();
                through=true;found.Clear();objects.Clear();
                Scan(things);
                all=objects.Select(o=>JsonConvert.SerializeObject(o)).ToList();
            }finally{through=false;found=null;objects.Clear();}
        }
        WorldContainer world;                                       // the one being read. The game's active world is never changed
        readonly bool radiation=DlcManager.IsExpansion1Active() && DlcManager.FeatureRadiationEnabled();
        static readonly FieldInfo uprootChore=Field(typeof(Uprootable),"chore"),
            captureChore=Field(typeof(Capturable),"chore"),disinfectChore=Field(typeof(Disinfectable),"chore"),
            pipeChore=Field(typeof(EmptyConduitWorkable),"chore"),railChore=Field(typeof(EmptySolidConduitWorkable),"chore");
        internal static readonly FieldInfo harvestChore=Field(typeof(Harvestable),"chore");
        internal static FieldInfo Field(Type type,string name){
            var f=type.GetField(name,BindingFlags.Instance|BindingFlags.NonPublic);
            if(f==null)throw new MissingFieldException(type.Name,name);
            return f;
        }
        public string Start(){
            world=worlds.Find(1);
            var pod=world?GameUtil.GetTelepad(world.id):null;
            if(!pod)return "{}";
            var p=Grid.CellToXY(Grid.PosToCell(pod));
            return JsonConvert.SerializeObject(new{x=p.x,y=p.y,radiation});
        }
        // Inside the limits of the world being read. Rows that the game still hides above it are outside.
        bool Inside(int x,int y){return Inside(world,x,y);}
        internal static bool Inside(WorldContainer world,int x,int y){
            Vector2 low=world.minimumBounds,high=world.maximumBounds;
            if(x<(int)low.x || y<(int)low.y || x>(int)high.x || y>(int)high.y)return false;
            int c=Grid.XYToCell(x,y);
            return Grid.IsValidCell(c) && Grid.WorldIdx[c]==world.id;
        }
        // The middle of the smallest rectangle around the revealed cells, the higher tile if it falls between two. Null if none is revealed.
        int[] Middle(){
            Vector2 low=world.minimumBounds,high=world.maximumBounds;
            int left=Int32.MaxValue,bottom=Int32.MaxValue,right=-1,top=-1;
            for(int y=(int)low.y;y<=(int)high.y;y++)for(int x=(int)low.x;x<=(int)high.x;x++){
                if(!Inside(x,y) || Grid.Visible[Grid.XYToCell(x,y)]==0)continue;
                left=Math.Min(left,x);right=Math.Max(right,x);bottom=Math.Min(bottom,y);top=y;
            }
            return top<0?null:new[]{(left+right+1)/2,(bottom+top+1)/2};
        }

        // Same order as the ten columns of materials.csv. Membership is native,
        // independent of whether this version of the dictionary has a character.
        static readonly string[] categories={"Metal RefinedMetal","BuildableRaw BuildableProcessed","Filter",
            "ConsumableOre Sublimating","Organics","Farmable Agriculture","Liquifiable","Breathable Unbreathable","Liquid","Other"};
        readonly Dictionary<string,object> elements=new Dictionary<string,object>();
        internal string Material(Element e){
            string id=e.id.ToString();
            if(!elements.ContainsKey(id)){
                string state=e.IsVacuum?"Vacuum":e.IsGas?"Gas":e.IsLiquid?"Liquid":"Solid";
                var filters=new List<int>();
                for(int i=0;i<categories.Length;i++){
                    if(categories[i].Split(' ').Any(t=>state==t || e.materialCategory==new Tag(t) || e.HasTag(new Tag(t))))
                        filters.Add(i);
                }
                elements.Add(id,new{name=Label(e.name),state,filters});
            }
            return id;
        }
        internal static string Key(GameObject go){return Identity.Of(go);}            // the same for every tool. It becomes a short ID on the agent side
        internal static string Clean(string s){return Regex.Replace(s??"","<[^>]*>","").Trim();}
        // What the player reads, for every name in an answer. The game's own name for something never stands in for one that it does not show.
        internal static string Label(string shown){string name=Clean(shown);return name==""?"unnamed":name;}
        internal static string Called(Tag t){return Label(t.ProperName());}
        internal static string Called(GameObject go){
            var shown=go.GetComponent<KSelectable>();
            return Label(shown?shown.GetName():null);
        }
        internal static string Air(Element e,int cell){
            if(!e.IsGas || e.IsVacuum)return ".";
            Color color;LocString label;
            GameUtil.GetBreathableLegend(e,Grid.Mass[cell],out color,out label);
            if(System.Object.ReferenceEquals(label,STRINGS.UI.OVERLAYS.OXYGEN.LEGEND1))return "3";
            if(System.Object.ReferenceEquals(label,STRINGS.UI.OVERLAYS.OXYGEN.LEGEND2))return "2";
            if(System.Object.ReferenceEquals(label,STRINGS.UI.OVERLAYS.OXYGEN.LEGEND3))return "1";
            return "0";
        }
        static object Germ(byte index,int count){
            if(count<=0 || index==255)return null;
            var db=Db.Get().Diseases;
            var d=db[index];
            string symbol=d==db.FoodGerms?"F":d==db.SlimeGerms?"S":d==db.ZombieSpores?"Z":
                d==db.PollenGerms?"P":d==db.RadiationPoisoning?"R":"X";
            return new{symbol,name=Label(d.Name),count};
        }
        readonly Dictionary<int,int> visible=new Dictionary<int,int>();
        readonly List<object> objects=new List<object>();
        List<Found> found;                                          // only during Look
        Func<int[],bool> near;
        public readonly List<string> Faults=new List<string>();     // of the last reading: controls that could not be read, so an order may be missing
        // The revealed cells of the view, or during Look of the whole world. index is the place in the view, or the cell itself.
        bool See(int cell,out int index){
            index=cell;
            if(found==null)return visible.TryGetValue(cell,out index);
            if(!Grid.IsValidCell(cell) || !through && Grid.Visible[cell]==0)return false;
            var p=Grid.CellToXY(cell);
            return Inside(p.x,p.y);
        }
        bool Seen(int cell){int i;return See(cell,out i);}
        int Index(int cell){int i;return See(cell,out i)?i:-1;}
        // For InspectReader.cs: things by the rules of the map, but with the revealed part of their whole world as the view. So what is said about one does
        // not depend on how it was asked for. only picks objects, at picks by the revealed cells they are on. Null takes all.
        public List<Found> Look(IEnumerable<WorldContainer> places,Func<GameObject,bool> only,Func<int[],bool> at){
            var all=new List<Found>();
            found=all;near=at;objects.Clear();elements.Clear();Faults.Clear();
            try{
                var things=new Things();
                if(only!=null)things.Keep(only);
                foreach(var place in places){world=place;Scan(things);}
            }finally{found=null;near=null;objects.Clear();elements.Clear();}
            return all;
        }
        Found Note(GameObject go,string kind,string key,string type,int[] rect,int[] at,object priority){
            var f=new Found{Go=go,World=world,Kind=kind,Key=key,Type=type,Rect=rect,At=at,Priority=priority};
            if(found!=null)found.Add(f);
            return f;
        }
        // <session>|get_map|<world>|<left>|<bottom>|<width>|<height>. With ~ before left and bottom they count from Middle().
        public string Read(string[] q){
            world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return "{}";
            bool first=q[3].StartsWith("~");
            int left=Int32.Parse(q[3].TrimStart('~')),bottom=Int32.Parse(q[4].TrimStart('~')),w=Int32.Parse(q[5]),h=Int32.Parse(q[6]);
            if(w<1 || w>80 || h<1 || h>60)throw new FormatException();
            int[] middle=null;
            if(first){
                middle=Middle();
                if(middle==null)return "{\"unrevealed\":true}";
                left+=middle[0];bottom+=middle[1];
            }
            visible.Clear();objects.Clear();elements.Clear();Faults.Clear();
            var cells=new object[w*h];
            for(int i=0;i<cells.Length;i++){
                int x=left+i%w,y=bottom+h-1-i/w;
                if(!Inside(x,y)){cells[i]="~";continue;}
                int c=Grid.XYToCell(x,y);
                if(Grid.Visible[c]==0){cells[i]="?";continue;}
                visible.Add(c,i);
                Element e=Grid.Element[c];
                var cavity=Game.Instance.roomProber.GetCavityForCell(c);
                string room=cavity==null || cavity.room==null || cavity.room.roomType==null?null:cavity.room.roomType.Id;
                cells[i]=new{element=Material(e),foundation=Grid.Foundation[c],air=Air(e,c),
                    temperature=Math.Round(Grid.Temperature[c]-273.15,4),room,light=Grid.LightIntensity[c],
                    decor=GameUtil.GetDecorAtCell(c),radiation=radiation?Grid.Radiation[c]:0,
                    germ=Germ(Grid.DiseaseIdx[c],Grid.DiseaseCount[c])};
            }
            if(visible.Count!=0)Scan(new Things());
            return JsonConvert.SerializeObject(new{middle,cells,elements,objects,faults=Faults});
        }

        // ---- buildings
        static T Part<T>(BuildingDef def) where T:class {        // From the finished building, so a blueprint is described the same way.
            return def.BuildingComplete?def.BuildingComplete.GetComponent<T>():null;
        }
        static string Category(BuildingDef def){
            string id=def.PrefabID;
            switch(id){
                case "InsulationTile":return "I";
                case "GasPermeableMembrane":return "A";
                case "MeshTile":return "M";
                case "GlassTile":return "G";
                case "Bed":return "F";
                case "Headquarters":case "ExobaseHeadquarters":return "B";
            }
            if(Part<Door>(def)!=null)return "D";
            if(id.StartsWith("Ladder"))return "L";
            string[] names={"Base","Oxygen","Power","Furniture","Food","Farm","Plumbing","HVAC","Refining",
                "Medical","Medicine","Equipment","Utilities","Automation","Conveyance","Rocketry","HEP"};
            string plan=null;
            foreach(var menu in TUNING.BUILDINGS.PLANORDER){
                if(!menu.buildingAndSubcategoryData.Any(pair=>pair.Key==id))continue;
                for(int j=0;j<names.Length;j++)if(menu.category==new HashedString(names[j]))plan=names[j];
                if(plan!=null)break;
            }
            if(def.IsFoundation && (plan==null || plan=="Base" || plan=="Utilities"))return "T";
            if(id.StartsWith("Storage") || id.EndsWith("Reservoir"))return "S";
            if(plan=="HVAC" && id.StartsWith("Gas"))return "V";
            return plan==null?"Z":"BOPFKKWHREENUCJXY"[Array.IndexOf(names,plan)].ToString();
        }
        internal static string TypeName(BuildingDef def){return Label(def.Name);}
        static string Net(BuildingDef def){
            switch(def.ObjectLayer){
                case ObjectLayer.Wire:return "power";
                case ObjectLayer.LogicWire:return "automation";
                case ObjectLayer.LiquidConduit:return "liquid";
                case ObjectLayer.GasConduit:return "gas";
                case ObjectLayer.SolidConduit:return "conveyor";
            }
            return null;
        }
        // The two ends of a bridge. Wires and signals have no direction.
        static string Bridge(Building b,int cell,out int from,out int to){
            from=to=-1;
            var pipe=Part<ConduitBridge>(b.Def);
            bool rail=Part<SolidConduitBridge>(b.Def)!=null;
            if(pipe!=null || rail){
                from=b.GetUtilityInputCell();to=b.GetUtilityOutputCell();
                return rail?"conveyor":pipe.type==ConduitType.Gas?"gas":"liquid";
            }
            UtilityNetworkLink link=Part<WireUtilityNetworkLink>(b.Def);
            string net="power";
            if(link==null){link=Part<LogicUtilityNetworkLink>(b.Def);net="automation";}
            if(link==null)return null;
            link.GetCells(cell,b.Orientation,out from,out to);
            return net;
        }
        static int Direction(int from,int to){                   // 0 right, 1 up, 2 left, 3 down
            var a=Grid.CellToXY(from);var b=Grid.CellToXY(to);
            return b.x>a.x?0:b.x<a.x?2:b.y>a.y?1:3;
        }
        void Ports(Found f,Building b,int cell,string key,string type,bool planned){
            var def=b.Def;
            Action<string,string,int> port=(net,role,at)=>{
                int i;
                if(!See(at,out i))return;
                objects.Add(new{kind="port",key,type,net,role,cell=i,planned});
                f.Ports.Add(new Port{Net=net,Role=role,Cell=at});
            };
            Func<CellOffset,int> place=o=>Grid.OffsetCell(cell,b.GetRotatedOffset(o));
            bool battery=Part<Battery>(def)!=null && Part<PowerTransformer>(def)==null;
            if(battery)port("power","bidirectional",b.GetPowerInputCell());
            else{
                if(def.CheckRequiresPowerInput())port("power","input",b.GetPowerInputCell());
                if(def.CheckRequiresPowerOutput())port("power","output",b.GetPowerOutputCell());
            }
            if(def.CheckRequiresLiquidInput())port("liquid","input",b.GetUtilityInputCell());
            if(def.CheckRequiresLiquidOutput())port("liquid","output",b.GetUtilityOutputCell());
            if(def.CheckRequiresGasInput())port("gas","input",b.GetUtilityInputCell());
            if(def.CheckRequiresGasOutput())port("gas","output",b.GetUtilityOutputCell());
            if(def.CheckRequiresSolidInput())port("conveyor","input",b.GetUtilityInputCell());
            if(def.CheckRequiresSolidOutput())port("conveyor","output",b.GetUtilityOutputCell());
            if(!def.BuildingComplete)return;
            var kinds=new[]{ConduitType.Liquid,ConduitType.Gas,ConduitType.Solid};
            var nets=new[]{"liquid","gas","conveyor"};
            for(int n=0;n<3;n++){
                foreach(var more in def.BuildingComplete.GetComponents<ISecondaryInput>())
                    if(more.HasSecondaryConduitType(kinds[n]))port(nets[n],"input",place(more.GetSecondaryConduitOffset(kinds[n])));
                foreach(var more in def.BuildingComplete.GetComponents<ISecondaryOutput>())
                    if(more.HasSecondaryConduitType(kinds[n]))port(nets[n],"output",place(more.GetSecondaryConduitOffset(kinds[n])));
            }
            var logic=Part<LogicPorts>(def);
            if(logic!=null){
                foreach(var p in logic.inputPortInfo??new LogicPorts.Port[0])port("automation","input",place(p.cellOffset));
                foreach(var p in logic.outputPortInfo??new LogicPorts.Port[0])port("automation","output",place(p.cellOffset));
            }
            var gate=Part<LogicGateBase>(def);
            if(gate!=null){
                foreach(var o in gate.inputPortOffsets??new CellOffset[0])port("automation","input",place(o));
                foreach(var o in gate.controlPortOffsets??new CellOffset[0])port("automation","input",place(o));
                foreach(var o in gate.outputPortOffsets??new CellOffset[0])port("automation","output",place(o));
            }
        }
        static readonly int[] sides={1,2,4,8};                     // UtilityConnections: left, right, up, down
        void Segment(Found f,Building b,int cell,string key,string type,string net,bool planned){
            var line=b.GetComponent<KAnimGraphTileVisualizer>();
            int links=0,has=line?(int)line.Connections:0;
            var to=new[]{Grid.CellLeft(cell),Grid.CellRight(cell),Grid.CellAbove(cell),Grid.CellBelow(cell)};
            for(int i=0;i<4;i++)if((has&sides[i])!=0 && Seen(to[i]))links|=sides[i];     // never across fog or the view's edge
            object reading=null;
            if(!planned)reading=net=="power"?Circuit(cell):net=="automation"?Signal(b,cell):Contents(net,cell);
            objects.Add(new{kind="segment",key,type,prefab=b.Def.PrefabID,net,cell=Index(cell),links,planned,reading});
            f.Links=links;f.Reading=reading;
        }
        // The whole-circuit numbers of the game's own energy panel.
        static object Circuit(int cell){
            var m=Game.Instance.circuitManager;
            ushort id=m.GetCircuitID(cell);
            if(id==CircuitManager.INVALID_ID)return null;
            float used=m.GetWattsUsedByCircuit(id),safe=m.GetMaxSafeWattageForCircuit(id),needed=m.GetWattsNeededWhenActive(id),
                slack=TUNING.POWER.FLOAT_FUDGE_FACTOR;
            string state=used<=0?"I":used>safe+slack?"X":needed>safe+slack && safe>0 && used/safe>=0.75f?"S":"A";
            return new{state,used=Mathf.Max(0,used),needed,safe,generated=m.GetWattsGeneratedByCircuit(id),
                potential=m.GetPotentialWattsGeneratedByCircuit(id),joules=m.GetJoulesAvailableOnCircuit(id)};
        }
        static object Signal(Building b,int cell){
            var wire=b.GetComponent<LogicWire>();
            bool ribbon=wire && wire.MaxBitDepth==LogicWire.BitDepth.FourBit;
            var net=Game.Instance.logicCircuitManager.GetNetworkForCell(cell);
            return new{ribbon,value=net==null?0:ribbon?net.OutputValue&15:net.IsBitActive(0)?1:0};
        }
        object Contents(string net,int cell){
            if(net=="conveyor"){
                var rail=Game.Instance.solidConduitFlow;
                if(!rail.HasConduit(cell))return null;
                var handle=rail.GetContents(cell).pickupableHandle;
                var item=handle.IsValid()?rail.GetPickupable(handle):null;
                if(!item)return null;
                var k=item.GetComponent<KPrefabID>();
                var pe=item.GetComponent<PrimaryElement>();
                return new{symbol=Cargo(k,pe),type=Called(item.gameObject)};       // InspectReader.cs reads the item itself
            }
            var flow=net=="gas"?Game.Instance.gasConduitFlow:Game.Instance.liquidConduitFlow;
            if(!flow.HasConduit(cell))return null;
            var c=flow.GetContents(cell);
            return c.mass>0?new{element=Material(ElementLoader.FindElementByHash(c.element))}:null;
        }
        static string Cargo(KPrefabID k,PrimaryElement pe){
            if(k.HasTag(GameTags.Egg))return "E";
            if(k.HasTag(GameTags.Seed))return "S";
            if(k.GetComponent<Edible>())return "F";
            if(k.PrefabID()==pe.Element.tag){
                Func<string,bool> tagged=names=>names.Split(' ').Any(t=>pe.Element.materialCategory==new Tag(t) || pe.Element.HasTag(new Tag(t)));
                if(pe.ElementID==SimHashes.Polypropylene || pe.ElementID==SimHashes.HardPolypropylene)return "P";
                if(tagged("RefinedMetal"))return "R";
                string[] symbols={"r","m","f","c","o","s"};
                for(int i=0;i<symbols.Length;i++)if(tagged(categories[i]))return symbols[i];
            }
            return k.HasTag(GameTags.IndustrialIngredient)?"I":"X";
        }

        // ---- other records
        static object Priority(GameObject go){
            var p=go.GetComponent<Prioritizable>();
            if(!p || !p.IsPrioritizable())return null;
            if(p.IsTopPriority())return "!";
            int v=p.GetMasterPriority().priority_value;
            return v>=1 && v<=9?(object)v:null;
        }
        static string Farm(GameObject go){
            var wilt=go.GetComponent<WiltCondition>();
            if(wilt && wilt.IsWilting())return "W";
            var ripe=go.GetComponent<Harvestable>();
            if(ripe && ripe.CanBeHarvested)return "H";
            var grow=go.GetComponent<Growing>();
            if(!grow || grow.IsGrown())return "A";                // grown without a harvest, such as an Arbor Tree's trunk
            if(!grow.IsGrowing())return "S";
            return Mathf.Clamp(Mathf.FloorToInt(10*grow.PercentOfCurrentHarvest()),0,9).ToString();
        }
        static string Debris(KPrefabID k,PrimaryElement pe,Edible food){
            if(k.HasTag(GameTags.Egg))return "E";
            if(k.HasTag(GameTags.Seed))return "S";
            if(food)return "F";
            if(k.HasTag(GameTags.Clothes) || k.HasTag(GameTags.Suit) || k.GetComponent<Equippable>())return "C";
            if(pe.Element.IsGas || pe.Element.IsLiquid)return "B";
            if(k.PrefabID()==pe.Element.tag)return "";             // a plain material: Python uses its terrain digit
            return new[]{GameTags.IndustrialProduct,GameTags.IndustrialIngredient,GameTags.ManufacturedMaterial,GameTags.TechComponents,
                GameTags.MedicalSupplies,GameTags.Medicine}.Any(t=>k.HasTag(t))?"M":"X";
        }
        // The name of an item, its symbol, and whether it is counted. The same for a loose one and for one in a building.
        internal static string Goods(GameObject go,out string symbol,out bool units){
            var k=go.GetComponent<KPrefabID>();
            var pe=go.GetComponent<PrimaryElement>();
            symbol=Debris(k,pe,go.GetComponent<Edible>());
            units=symbol=="S" || symbol=="E" || GameTags.DisplayAsUnits.Any(t=>k.HasTag(t));
            return symbol=="B"?Label(pe.Element.name):Called(go);
        }
        // The key of an order that is one errand of the game. The game never uses the number of an errand twice, so a reissued order has another key. Null
        // without an errand: then nothing is ordered.
        static string Chosen(string key,FieldInfo field,object owner){
            var chore=(Chore)field.GetValue(owner);
            return chore==null?null:key+chore.id;
        }
        // The orders that any finished object can have, whatever it is.
        void Others(GameObject go,string key,string type,int[] rect,int[] at,bool utility=false,string net=null){
            object own=Priority(go);
            Func<string,string,object,Found> add=(action,token,priority)=>{
                objects.Add(new{kind="order",key=token,action,type,rect,at,priority,utility,net,symbol=(string)null});
                var f=Note(go,"order",token,type,rect,at,priority);
                f.Action=action;
                return f;
            };
            Action<string,string> order=(action,token)=>{if(token!=null)add(action,token,own);};
            var wild=go.GetComponent<Capturable>();
            var enemy=go.GetComponent<FactionAlignment>();
            var dirty=go.GetComponent<Disinfectable>();
            var pipe=go.GetComponent<EmptyConduitWorkable>();
            var rail=go.GetComponent<EmptySolidConduitWorkable>();
            if(wild)order("wrangle",Chosen(key+":w",captureChore,wild));
            if(enemy && enemy.IsPlayerTargeted())order("attack",key+":a"+Identity.Of(enemy));
            if(dirty)order("disinfect",Chosen(key+":i",disinfectChore,dirty));
            if(pipe)order("empty_pipe",Chosen(key+":e",pipeChore,pipe));
            if(rail)order("empty_pipe",Chosen(key+":e",railChore,rail));
            foreach(var e in Controls.Pending(go,Faults))add("configure",e.Key,e.Unaided?null:own).Errand=e;
        }
        static IEnumerable<T> All<T>() where T:Component {
            return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
        }

        // Grid.Objects alone loses stacked pickups and co-occupying entities.
        sealed class Things {
            public readonly HashSet<GameObject> Living=Entities(),Fixed=new HashSet<GameObject>(),Loose=new HashSet<GameObject>(All<Pickupable>().Select(p=>p.gameObject));
            public Things(){
                foreach(var b in All<Building>())Fixed.Add(b.gameObject);
                foreach(var a in All<OccupyArea>())Fixed.Add(a.gameObject);
                foreach(var d in All<Diggable>())Fixed.Add(d.gameObject);
                foreach(var m in All<Moppable>())Fixed.Add(m.gameObject);
                foreach(var m in All<CancellableMove>())Fixed.Add(m.gameObject);
                Fixed.ExceptWith(Living);Fixed.ExceptWith(Loose);Loose.ExceptWith(Living);
            }
            public void Keep(Func<GameObject,bool> only){foreach(var all in new[]{Living,Fixed,Loose})all.RemoveWhere(go=>!only(go));}
        }
        void Scan(Things things){
            foreach(var go in things.Living)Entity(go);
            foreach(var go in things.Fixed)Observe(go,false);
            foreach(var go in things.Loose)Observe(go,true);
        }
        static HashSet<GameObject> Entities(){
            var found=new HashSet<GameObject>();
            foreach(MinionIdentity identity in Components.LiveMinionIdentities.Items)if(identity!=null)found.Add(identity.gameObject);
            foreach(Brain brain in Components.Brains.Items)if(brain!=null && brain is CreatureBrain)found.Add(brain.gameObject);
            return found;
        }
        static bool Hidden(GameObject go){
            var s=go.GetComponent<KSelectable>();
            return s && !s.IsSelectable;                            // such as a geyser the player hasn't dug out
        }
        static object Germs(PrimaryElement pe){return pe?Germ(pe.DiseaseIdx,pe.DiseaseCount):null;}
        void Entity(GameObject go){
            int cell=Grid.PosToCell(go),i;
            if(!See(cell,out i) || near!=null && !near(new[]{cell}))return;
            var k=go.GetComponent<KPrefabID>();
            if(!k || k.HasTag(GameTags.Dead) || k.HasTag(GameTags.Stored) || k.HasTag(GameTags.StoredPrivate) || Hidden(go))return;
            string name=Called(go),type="Duplicant",initial="D";
            if(!go.GetComponent<MinionIdentity>()){
                var kind=Assets.GetPrefab(k.PrefabID());
                type=kind && kind.GetComponent<KSelectable>()?Called(kind):name;
                StringEntry family;                                 // Every morph and baby shares its family's letter.
                string full=Strings.TryGet("STRINGS.CREATURES.FAMILY_PLURAL."+go.GetComponent<CreatureBrain>().species.Name.ToUpperInvariant(),out family)?Clean(family.String):type;
                initial=full.Where(Char.IsLetter).Select(c=>Char.ToUpperInvariant(c).ToString()).FirstOrDefault()??"X";
                if(name==type)name=null;
            }
            var p=Grid.CellToXY(cell);
            objects.Add(new{kind="entity",key=Key(go),type,name,initial,at=new[]{i},rect=new[]{p.x,p.y,1,1},germ=Germs(go.GetComponent<PrimaryElement>())});
            Note(go,"entity",Key(go),type,new[]{p.x,p.y,1,1},new[]{i},null);
            Others(go,Key(go),type,new[]{p.x,p.y,1,1},new[]{i});
        }
        // Ruins, geysers and other things on the building layer without a Building component.
        static bool Feature(OccupyArea area){
            return area && area.objectLayers!=null && area.objectLayers.Contains(ObjectLayer.Building);
        }
        internal static int[] Occupied(int cell,Building b,OccupyArea area){
            int[] all=b && b.Def!=null?b.Def.PlacementOffsets.Select(o=>Grid.OffsetCell(cell,b.GetRotatedOffset(o))).ToArray():
                area && area.OccupiedCellsOffsets!=null?area.OccupiedCellsOffsets.Select(o=>Grid.OffsetCell(cell,o)).ToArray():null;
            return all==null || all.Length==0?new[]{cell}:all;
        }
        // Can the player see and select this object now, in one of these worlds? The rules of Observe, for the tools that take an ID.
        internal static bool Shown(GameObject go,IEnumerable<WorldContainer> viewable){
            int cell=Grid.PosToCell(go);
            if(!Grid.IsValidCell(cell) || !viewable.Any(w=>w.id==Grid.WorldIdx[cell]))return false;
            var b=go.GetComponent<Building>();
            var area=go.GetComponent<OccupyArea>();
            var at=Occupied(cell,b,area).Where(c=>Grid.IsValidCell(c) && Grid.WorldIdx[c]==Grid.WorldIdx[cell] && Grid.Visible[c]!=0).ToArray();
            if(at.Length==0 || Hidden(go) && !go.GetComponent<Diggable>() && !go.GetComponent<Moppable>())return false;
            var k=go.GetComponent<KPrefabID>();
            var pickup=go.GetComponent<Pickupable>();
            if((pickup && (pickup.storage || pickup.IsEntombed)) || (k && (k.HasTag(GameTags.Stored) || k.HasTag(GameTags.StoredPrivate))))return false;
            return b || !Feature(area) || at.Any(c=>!Grid.Solid[c]);
        }
        void Observe(GameObject go,bool item){
            // Position and footprint decide first. Nothing else is read for an object without a visible cell.
            int cell=Grid.PosToCell(go);
            if(!Grid.IsValidCell(cell) || Grid.WorldIdx[cell]!=world.id)return;
            var b=go.GetComponent<Building>();
            var area=go.GetComponent<OccupyArea>();
            bool built=b && b.Def!=null;
            int[] occupied=item?new[]{cell}:Occupied(cell,b,area);
            int[] at=occupied.Where(Seen).Select(Index).Distinct().OrderBy(i=>i).ToArray();
            if(at.Length==0 || near!=null && !near(at))return;

            var k=go.GetComponent<KPrefabID>();
            var pickup=item?go.GetComponent<Pickupable>():null;
            if((pickup && (pickup.storage || pickup.IsEntombed)) || (k && (k.HasTag(GameTags.Stored) || k.HasTag(GameTags.StoredPrivate))))return;
            var dig=go.GetComponent<Diggable>();
            var mop=go.GetComponent<Moppable>();
            var haul=item?null:go.GetComponent<CancellableMove>();
            if(!dig && !mop && !haul && Hidden(go) && !(through && Feature(area)))return;
            var receptacle=go.GetComponent<ReceptacleMonitor>();
            var uproot=go.GetComponent<Uprootable>();
            // Several wild plants lack the Plant tag, such as the Buried Muckroot and the Wheezewort.
            bool plant=!built && !pickup && k && (k.HasTag(GameTags.Plant) || receptacle || uproot);
            string key=Key(go),net=null;
            var pe=go.GetComponent<PrimaryElement>();
            object germ=Germs(pe),priority=Priority(go);
            Func<IEnumerable<int>,int[]> box=cells=>{
                var points=cells.Select(c=>Grid.CellToXY(c)).ToArray();
                int x=points.Min(p=>p.x),y=points.Min(p=>p.y);
                return new[]{x,y,points.Max(p=>p.x)-x+1,points.Max(p=>p.y)-y+1};
            };
            var rect=box(occupied);
            bool utility=false;
            string type=Called(go),symbol=null;
            Func<string,string,Found> order=(action,token)=>{
                if(token==null)return null;
                objects.Add(new{kind="order",key=token,action,type,rect,at,priority,utility,net,symbol});
                var f=Note(go,"order",token,type,rect,at,priority);
                f.Action=action;
                return f;
            };

            if(built){
                bool planned=go.GetComponent<Constructable>(),done=go.GetComponent<BuildingComplete>();
                if(!planned && !done)return;                         // a cursor preview
                type=TypeName(b.Def);symbol=Category(b.Def);
                string line=Net(b.Def);
                int from=-1,to=-1;
                string bridge=line==null?Bridge(b,cell,out from,out to):null;
                net=line??bridge;
                utility=net!=null && !b.Def.IsFoundation;             // A joint plate is also a tile.
                if(utility)rect=box(occupied.Where(Seen));   // A hidden bridge end stays hidden.
                bool solid=b.Def.IsFoundation || Part<Door>(b.Def)!=null || Part<SimCellOccupier>(b.Def)!=null;
                if(done)objects.Add(new{kind="building",key,type,symbol,rect,at,priority,utility,net,germ,element=pe?Material(pe.Element):null,
                    backwall=b.Def.ObjectLayer==ObjectLayer.Backwall,layer=(int)b.Def.ObjectLayer,
                    solid,battery=done?Stored(go):null});
                else order("build",key);
                var f=done?Note(go,"building",key,type,rect,at,priority):new Found();
                f.Utility=utility;f.Net=net;f.Solid=solid;
                if(line!=null)Segment(f,b,cell,key,type,line,planned);
                else if(bridge!=null){
                    bool flows=bridge!="power" && bridge!="automation";
                    int i,j;
                    bool first=See(from,out i),second=See(to,out j);
                    if(first)objects.Add(new{kind="bridge",key,type,net,role=flows?"input":"link",cell=i,pair=second?(int?)j:null,way=Direction(from,to),planned});
                    if(second)objects.Add(new{kind="bridge",key,type,net,role=flows?"output":"link",cell=j,pair=first?(int?)i:null,way=Direction(from,to),planned});
                    if(first)f.Ports.Add(new Port{Net=net,Role=flows?"input":"link",Cell=from,Way=Direction(from,to)});
                    if(second)f.Ports.Add(new Port{Net=net,Role=flows?"output":"link",Cell=to,Way=Direction(from,to)});
                }else Ports(f,b,cell,key,type,planned);
                var d=go.GetComponent<Deconstructable>();
                if(done && d && d.IsMarkedForDeconstruction())order("deconstruct",d.chore==null?null:key+":d"+d.chore.id);
                if(!done)return;
            }else if(plant){
                objects.Add(new{kind="plant",key,type,prefab=k.PrefabID().Name,rect,at,wild=!receptacle || !receptacle.Replanted,farm=Farm(go),germ});
                Note(go,"plant",key,type,rect,at,priority);
                var h=go.GetComponent<Harvestable>();
                if(uproot && uproot.IsMarkedForUproot)order("uproot",Chosen(key+":u:",uprootChore,uproot));
                var harvest=h && h.HasChore()?order("harvest",Chosen(key+":h:",harvestChore,h)):null;
                if(harvest!=null)harvest.Automatic=Identity.Automatic(h);
            }else if(dig || mop){
                type=Label(Grid.Element[cell].name);
                order(dig?"dig":"mop",key);
                return;
            }else if(haul){
                // One order for each item that is to come here, as the panel of the marker lists them, also while somebody carries it.
                foreach(var there in haul.movingObjects){
                    var moved=there==null?null:there.Get();
                    if(!moved)continue;
                    string kind;
                    bool counted;
                    type=Goods(moved.gameObject,out kind,out counted);
                    order("move_to",key+":v"+Identity.Of(moved)).Item=moved;
                }
                return;
            }else if(pickup){
                if(!pe || !k || pe.Mass<=0)return;
                var food=go.GetComponent<Edible>();
                string prefab=k.PrefabID().Name,element=Material(pe.Element);
                bool units;
                type=Goods(go,out symbol,out units);
                if(symbol=="B")prefab+="/"+element;
                Note(go,"debris",key,type,rect,at,priority);
                objects.Add(new{kind="debris",key,type,prefab,symbol,rect,at,element,kg=pe.Mass,
                    count=units?(int?)Mathf.RoundToInt(pe.Units):null,kcal=food?(float?)(food.Calories/1000):null,germ});
                var sweep=go.GetComponent<Clearable>();
                if(sweep && k.HasTag(GameTags.Garbage))order("sweep",key+":s"+Identity.Of(sweep));
            }else if(Feature(area)){
                // The ground covers its buried part, so only open cells show it.
                at=occupied.Where(c=>Seen(c) && (through || !Grid.Solid[c])).Select(Index).Distinct().OrderBy(i=>i).ToArray();
                if(at.Length==0 || near!=null && !near(at))return;
                Note(go,"building",key,type,rect,at,priority);
                objects.Add(new{kind="building",key,type,symbol="Z",rect,at,priority,utility,net,germ,element=(string)null,
                    backwall=false,layer=(int)ObjectLayer.Building,solid=false,battery=(object)null});
            }
            Others(go,key,type,rect,at,utility,net);
        }
        static object Stored(GameObject go){
            var battery=go.GetComponent<Battery>();
            return battery && !go.GetComponent<PowerTransformer>()?new{joules=battery.JoulesAvailable,capacity=battery.Capacity}:null;
        }
    }
}
