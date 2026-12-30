using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

// Private, one-frame reading for inspect_cell, inspect_id and inspect_dupe. No game state is changed. MapReader.Look finds the objects by the rules of the
// map, so an object is described the same way for a cell and for its ID, and what the filters leave out is not read any further.
//
//   <session>|inspect_cell|<world>|<x>,<y>;<x>,<y>...|<filter>,<filter>...
//   <session>|inspect_id|<key>,<key>...
//   <session>|inspect_dupe|<key>,<key>...
//
// An answer has tables of records with named values. The agent side has the columns, rounds the numbers and turns keys into short IDs. An object in a
// table is Option.Mark and its key, as in Configurator.cs. No list is cut short.
//
// Looking at one cell through all object layers, and a room by its prober, follow oni-ai-colony-agent (mod/Source/Api/ApiInspectReader.cs and ApiLogic.cs
// at 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0), without its limits. Copyright (c) 2026 ONI AI Colony Agent contributors, MIT License. The full
// notice is in THIRD_PARTY_NOTICES.md beside this file.
namespace BenchRun {
    internal sealed class Row:Dictionary<string,object> {
        public Row(params object[] pairs){for(int i=0;i<pairs.Length;i+=2)this[(string)pairs[i]]=pairs[i+1];}
    }

    internal sealed class InspectReader {
        readonly Worlds worlds;
        readonly MapReader maps;
        readonly bool radiation=DlcManager.IsExpansion1Active() && DlcManager.FeatureRadiationEnabled();
        public InspectReader(Worlds shared,MapReader reader){worlds=shared;maps=reader;}

        Dictionary<string,List<Row>> tables;
        List<object[]> places;                                      // key, world, x and top row of every object in the answer, for the order of new IDs
        List<string> faults;                                        // for the operator: parts that could not be read
        Dictionary<int,int> numbers;                                // the game's ID of a viewable world to ours

        public string Read(string[] q){
            tables=new Dictionary<string,List<Row>>();places=new List<object[]>();faults=new List<string>();maps.Faults.Clear();
            var viewable=worlds.All();
            numbers=viewable.ToDictionary(p=>p.Value.id,p=>p.Key);
            if(q[1]=="inspect_cell"){
                WorldContainer world;
                if(!viewable.TryGetValue(Int32.Parse(q[2]),out world))return "{}";
                Cells(world,q[3],q[4].Split(','));
            }else Keys(q[2].Split(','),viewable.Values,q[1]=="inspect_dupe");
            // Errands that could not be read concern only a request for orders.
            if(q[1]=="inspect_cell"?q[4].Split(',').Contains("orders"):q[2].Contains(":"))faults.AddRange(maps.Faults);
            return JsonConvert.SerializeObject(new{tables,places,faults});
        }

        // ---- targets
        void Cells(WorldContainer world,string asked,string[] filters){
            var cells=new HashSet<int>();
            foreach(string pair in asked.Split(';')){
                var at=pair.Split(',').Select(Int32.Parse).ToArray();
                if(!MapReader.Inside(world,at[0],at[1])){Put("errors",new Row("x",at[0],"y",at[1],"error","out_of_bounds"));continue;}
                int cell=Grid.XYToCell(at[0],at[1]);
                if(Grid.Visible[cell]==0){Put("errors",new Row("x",at[0],"y",at[1],"error","unrevealed"));continue;}
                if(!cells.Add(cell))continue;
                if(filters.Contains("environment"))Try("environment",()=>Ground(cell,at[0],at[1]));
                if(filters.Contains("room"))Try("room",()=>Space(cell,at[0],at[1]));
            }
            if(cells.Count==0 || filters.All(f=>f=="environment" || f=="room"))return;
            foreach(var f in maps.Look(new[]{world},null,at=>at.Any(cells.Contains)))if(Groups(f).Any(filters.Contains))Show(f);
        }
        // The filters that an object belongs to, first the table that it is in. A joint plate is a tile and a line.
        static string[] Groups(Found f){
            switch(f.Kind){
                case "order":return new[]{"orders"};
                case "plant":return new[]{"plants"};
                case "debris":return new[]{"debris"};
                case "entity":return new[]{f.Go.GetComponent<MinionIdentity>()?"duplicants":"critters"};
            }
            return f.Utility?new[]{"utilities"}:f.Net==null?new[]{"buildings"}:new[]{"buildings","utilities"};
        }
        void Keys(string[] asked,IEnumerable<WorldContainer> viewable,bool detailed){
            var own=new HashSet<string>(asked.Select(k=>k.Split(':')[0]));
            var found=new Dictionary<string,Found>();
            foreach(var f in maps.Look(viewable,go=>own.Contains(MapReader.Key(go)),null))found[f.Key]=f;
            foreach(string key in asked.Distinct()){
                Found f;
                if(!found.TryGetValue(key,out f))Put("errors",new Row("id",Option.Mark+key,"error","object_unavailable"));
                else if(!detailed)Show(f);
                else if(f.Kind=="entity" && f.Go.GetComponent<MinionIdentity>())Try("duplicant",()=>{Person(f);Place(f);});
                else Put("errors",new Row("id",Option.Mark+key,"error","not_duplicant"));
            }
        }
        // An object that cannot be read at all has no row and takes no ID, but the others are still returned.
        void Show(Found f){Try(f.Kind,()=>{Record(f);Place(f);});}
        void Record(Found f){
            switch(Groups(f)[0]){
                case "orders":Order(f);break;
                case "plants":Plant(f);break;
                case "debris":Item(f);break;
                case "critters":Critter(f);break;
                case "duplicants":
                    var person=JObject.FromObject(StatusReader.Person(f.Go,numbers[f.World.id]));
                    var row=new Row();
                    foreach(var p in person)if(p.Key!="key")row[p.Key]=p.Value;
                    row["id"]=Id(f);
                    Put("duplicants",row);break;
                default:Building(f);break;
            }
        }

        // ---- tools
        void Put(string table,Row row){
            if(!tables.ContainsKey(table))tables[table]=new List<Row>();
            tables[table].Add(row);
        }
        void Place(Found f){places.Add(new object[]{f.Key,numbers[f.World.id],f.Rect[0],f.Rect[1]+f.Rect[3]-1});}
        // One part of a record. If it fails, the rest is still right, and the answer says that something is missing.
        void Try(string part,System.Action read){
            try{read();}
            catch(Exception e){faults.Add(part+": "+e.GetType().Name);}
        }
        static string Id(Found f){return Option.Mark+f.Key;}
        static string Clean(string s){return MapReader.Clean(s);}
        static string Called(Tag t){return MapReader.Called(t);}
        internal static string Called(GameObject go){return MapReader.Called(go);}
        internal static string[] Lines(string text){return (text??"").Split('\n').Select(l=>Clean(l).Trim(' ','\u2022')).Where(l=>l!="").ToArray();}
        static object Celsius(float kelvin){return kelvin>0 && kelvin<1e9f?(object)Math.Round(kelvin-273.15,4):null;}
        static object Limit(float v){return Math.Abs(v)<1e9f?(object)v:null;}               // the game uses a huge number for none
        static string Amount(Tag tag,float amount){return Clean(GameUtil.GetFormattedByTag(tag,amount,GameUtil.TimeSlice.None));}
        static object Share(AmountInstance a){return a==null || a.GetMax()<=0?null:(object)StatusReader.Percent(100*a.value/a.GetMax());}
        static object Cycles(float seconds){return StatusReader.Shown(seconds/600,"F1");}
        static void Germs(Row row,byte index,int count){
            bool any=count>0 && index!=255;
            row["germ_type"]=any?Clean(Db.Get().Diseases[index].Name):null;row["germ_count"]=any?count:0;
        }
        // Temperature and germs, as the panel shows them for everything made of one element.
        static void Matter(Row row,GameObject go){
            var pe=go.GetComponent<PrimaryElement>();
            if(!pe)return;
            row["temperature_c"]=Celsius(pe.Temperature);
            Germs(row,pe.DiseaseIdx,pe.DiseaseCount);
        }
        Row Main(Found f,bool wide){
            var row=new Row("id",Id(f),"type",f.Type,"world",numbers[f.World.id],"x",f.Rect[0],"y",f.Rect[1]);
            if(wide){row["w"]=f.Rect[2];row["h"]=f.Rect[3];}
            return row;
        }
        static string Turned(GameObject go){
            var turn=go.GetComponent<Rotatable>();
            return turn?Way(turn.GetOrientation()):null;
        }
        internal static string Way(Orientation turn){
            switch(turn){
                case Orientation.R90:return "rotated_90";
                case Orientation.R180:return "rotated_180";
                case Orientation.R270:return "rotated_270";
                case Orientation.FlipH:return "flipped_horizontally";
                case Orientation.FlipV:return "flipped_vertically";
            }
            return "neutral";
        }

        // ---- cells
        void Ground(int cell,int x,int y){
            Element e=Grid.Element[cell];
            bool natural=e.IsSolid && !Grid.Foundation[cell];           // a tile is a building, and nobody digs it
            var row=new Row("x",x,"y",y,"element",MapReader.Label(e.name),"state",e.IsVacuum?"vacuum":e.IsGas?"gas":e.IsLiquid?"liquid":"solid",
                "kg",e.IsVacuum?0:Grid.Mass[cell],"temperature_c",e.IsVacuum?null:Celsius(Grid.Temperature[cell]),"breathability",MapReader.Air(e,cell),
                "hardness",natural?Clean(GameUtil.GetHardnessString(e,false)):null,"digging_skill",natural?Skill(e.hardness):null,
                "light_lux",Grid.LightIntensity[cell],"decor",GameUtil.GetDecorAtCell(cell),"radiation_rads_per_cycle",radiation?(object)Grid.Radiation[cell]:null);
            Germs(row,Grid.DiseaseIdx[cell],Grid.DiseaseCount[cell]);
            Put("environment",row);
        }
        // As Diggable.OnSolidChanged decides who may dig.
        static object Skill(byte hardness){
            var perks=Db.Get().SkillPerks;
            if(hardness==255)return "impossible";
            var perk=hardness>=251?perks.CanDigRadioactiveMaterials:hardness>=200?perks.CanDigSuperDuperHard:hardness>=150?perks.CanDigNearlyImpenetrable:hardness>=50?perks.CanDigVeryFirm:null;
            return perk==null?null:String.Join(", ",Lines(GameUtil.NamesOfSkillsWithSkillPerk(perk.Id)));
        }
        void Space(int cell,int x,int y){
            var row=new Row("x",x,"y",y);
            var cavity=Game.Instance.roomProber.GetCavityForCell(cell);
            var room=cavity==null?null:cavity.room;
            if(room!=null && room.roomType!=null && room.roomType!=Db.Get().RoomTypes.Neutral){
                var type=room.roomType;
                row["type"]=Clean(type.Name);row["size"]=cavity.NumCells;
                row["bonuses"]=Lines(type.GetRoomEffectsString()).Skip(1).ToArray();                // without the heading
                row["requirements"]=new[]{type.primary_constraint}.Concat(type.additional_constraints??new RoomConstraints.Constraint[0])
                    .Where(c=>c!=null).Select(c=>Clean(c.name)).ToArray();
            }
            Put("room",row);
        }

        // ---- buildings, lines and features
        void Building(Found f){
            var go=f.Go;
            var row=Main(f,true);
            row["name"]=Called(go);row["orientation"]=Turned(go);row["priority"]=f.Priority;row["status"]=StatusReader.Status(go);
            Matter(row,go);
            var parts=go.GetComponent<Deconstructable>();
            var pe=go.GetComponent<PrimaryElement>();
            row["materials"]=parts && parts.constructionElements!=null && parts.constructionElements.Length>0?parts.constructionElements.Select(Called).ToArray():
                pe?new[]{MapReader.Label(pe.Element.name)}:null;
            Try("health",()=>{
                var hp=go.GetComponent<BuildingHP>();
                if(!hp)return;
                row["health"]=hp.HitPoints;row["max_health"]=hp.MaxHitPoints;
                string cause=hp.HitPoints<hp.MaxHitPoints?Clean(hp.GetDamageSourceInfo().source):"";
                if(cause!="")row["damage"]=cause;
            });
            Try("operation",()=>{
                var button=go.GetComponent<BuildingEnabledButton>();
                var works=go.GetComponent<Operational>();
                if(button)row["enabled"]=button.IsEnabled;
                if(works){row["operational"]=works.IsOperational;row["active"]=works.IsActive;}
            });
            Try("users",()=>{
                var owned=go.GetComponent<Assignable>();
                if(owned && owned.assignee!=null)row["assigned_to"]=Clean(owned.assignee.GetProperName());
                row["users"]=go.GetComponents<Workable>().Where(w=>w && w.worker).Select(w=>Called(w.worker.gameObject)).Distinct().ToArray();
            });
            if(f.Utility){row["net"]=f.Net;row["links"]=f.Links==null?null:new string("LRUD".Where((c,i)=>(f.Links.Value&(1<<i))!=0).ToArray());}
            Put(f.Utility?"utilities":"buildings",row);
            string id=Id(f);
            Try("ports",()=>Ports(f,id));
            if(f.Links!=null)Try("line",()=>Line(f,id));
            Try("power",()=>Power(go,id));
            Try("details",()=>Details(go,id));
            Try("storage",()=>Storage(go,id));
            Try("configuration",()=>Settings(go,id));
        }
        void Ports(Found f,string id){
            foreach(var p in f.Ports){
                var at=Grid.CellToXY(p.Cell);
                bool on;
                switch(p.Net){
                    case "power":on=Game.Instance.circuitManager.GetCircuitID(p.Cell)!=CircuitManager.INVALID_ID;break;
                    case "automation":on=Game.Instance.logicCircuitManager.GetNetworkForCell(p.Cell)!=null;break;
                    case "conveyor":on=Game.Instance.solidConduitFlow.HasConduit(p.Cell);break;
                    default:on=(p.Net=="gas"?Game.Instance.gasConduitFlow:Game.Instance.liquidConduitFlow).HasConduit(p.Cell);break;
                }
                Put("ports",new Row("building_id",id,"net",p.Net,"role",p.Role,"x",at.x,"y",at.y,"direction",p.Way==null?null:new[]{"right","up","left","down"}[p.Way.Value],"connected",on));
                if(p.Net=="automation" && p.Role!="link")PortSignal(f.Go,id,p,at);
            }
        }
        // What this port itself sends or gets. Only the wire knows it for the ports of a gate.
        void PortSignal(GameObject go,string id,Port p,Vector2I at){
            var logic=go.GetComponent<LogicPorts>();
            var b=go.GetComponent<Building>();
            bool sends=p.Role=="output",ribbon=false;
            var net=Game.Instance.logicCircuitManager.GetNetworkForCell(p.Cell);
            int? value=net==null?null:(int?)net.OutputValue;
            if(logic && b)foreach(var port in (sends?logic.outputPortInfo:logic.inputPortInfo)??new LogicPorts.Port[0]){
                if(Grid.OffsetCell(Grid.PosToCell(go),b.GetRotatedOffset(port.cellOffset))!=p.Cell)continue;
                ribbon=port.spriteType==LogicPortSpriteType.RibbonInput || port.spriteType==LogicPortSpriteType.RibbonOutput;
                value=sends?logic.GetOutputValue(port.id):logic.GetInputValue(port.id);
            }
            if(value!=null)Signals(id,p.Role,at,ribbon,value.Value);
        }
        void Signals(string id,string role,Vector2I at,bool ribbon,int value){
            for(int bit=0;bit<(ribbon?4:1);bit++)
                Put("signals",new Row("building_id",id,"role",role,"x",at.x,"y",at.y,"channel",ribbon?(int?)(bit+1):null,"signal",LogicCircuitNetwork.IsBitActive(bit,value)?"green":"red"));
        }
        // What the overlay shows at a wire, pipe or rail. Circuit numbers are those of the whole circuit, as in the map.
        void Line(Found f,string id){
            int cell=Grid.PosToCell(f.Go);
            if(f.Net=="power" || f.Net=="automation"){
                if(f.Reading==null)return;
                var r=JObject.FromObject(f.Reading);
                if(f.Net=="automation"){Signals(id,"wire",Grid.CellToXY(cell),(bool)r["ribbon"],(int)r["value"]);return;}
                Put("circuits",new Row("building_id",id,"state",r["state"],"used_w",r["used"],"capacity_w",r["safe"],"potential_load_w",r["needed"],"generated_w",r["generated"],
                    "potential_generation_w",r["potential"],"stored_kj",r["joules"]));
                return;
            }
            if(f.Net=="conveyor"){
                var rail=Game.Instance.solidConduitFlow;
                if(!rail.HasConduit(cell))return;
                var handle=rail.GetContents(cell).pickupableHandle;
                var item=handle.IsValid()?rail.GetPickupable(handle):null;
                if(item)Put("contents",Stack(item.gameObject,id));
                return;
            }
            var flow=f.Net=="gas"?Game.Instance.gasConduitFlow:Game.Instance.liquidConduitFlow;
            if(!flow.HasConduit(cell))return;
            var c=flow.GetContents(cell);
            if(c.mass<=0)return;
            var row=new Row("building_id",id,"type",MapReader.Label(ElementLoader.FindElementByHash(c.element).name),"kg",c.mass,"temperature_c",Celsius(c.temperature));
            Germs(row,c.diseaseIdx,c.diseaseCount);
            Put("contents",row);
        }
        // One stack inside something. It has no ID, because nothing can be done with it on its own.
        static Row Stack(GameObject go,string holder){
            string symbol;bool units;
            var pe=go.GetComponent<PrimaryElement>();
            var row=new Row("building_id",holder,"type",MapReader.Goods(go,out symbol,out units),"kg",pe.Mass);
            if(units)row["count"]=Mathf.RoundToInt(pe.Units);
            Matter(row,go);Food(row,go);
            return row;
        }
        static void Food(Row row,GameObject go){
            var food=go.GetComponent<Edible>();
            var rot=go.GetSMI<Rottable.Instance>();
            if(food)row["kcal"]=food.Calories/1000;
            if(rot!=null){row["freshness"]=Clean(rot.StateString());row["freshness_pct"]=StatusReader.Percent(100*rot.RotConstitutionPercentage);}
        }
        void Power(GameObject go,string id){
            var uses=go.GetComponent<IEnergyConsumer>();
            var makes=go.GetComponent<Generator>();
            var holds=go.GetComponent<Battery>();
            if(uses!=null)Put("power",new Row("building_id",id,"role","consumer","watts",uses.WattsUsed,"rated_w",uses.WattsNeededWhenActive));
            if(makes || holds){
                var row=new Row("building_id",id,"role",go.GetComponent<PowerTransformer>()?"transformer":makes?"generator":"battery");
                if(makes){row["watts"]=makes.IsProducingPower()?makes.WattageRating:0;row["rated_w"]=makes.WattageRating;}
                if(holds){row["stored_kj"]=holds.JoulesAvailable;row["capacity_kj"]=holds.Capacity;}
                Put("power",row);
            }
        }
        // The effects and requirements of the info panel in its own words. The game leaves out what an analysis has not unlocked yet.
        void Details(GameObject go,string id){
            var sensor=go.GetComponent<IThresholdSwitch>();
            if(sensor!=null)Put("details",new Row("building_id",id,"kind","reading","text",Clean(sensor.Format(sensor.CurrentValue,true))));
            var pot=go.GetComponent<SingleEntityReceptacle>();
            if(pot && pot.Occupant)Put("details",new Row("building_id",id,"kind","occupant","text",Called(pot.Occupant)));
            var all=new List<Descriptor>();
            GameUtil.CollectAllDescriptors(go,all,true);
            foreach(var d in all){
                string text=Clean(d.text);
                if(text!="")Put("details",new Row("building_id",id,"kind",d.type.ToString().ToLowerInvariant(),"text",text));
            }
        }
        // Every stack that the storage panel lists. Also for FindReader.cs.
        internal static IEnumerable<GameObject> Kept(GameObject go){
            foreach(var box in go.GetComponentsInChildren<IStorage>()){
                if(!box.ShouldShowInUI())continue;
                foreach(var item in box.GetItems()){
                    var pe=item?item.GetComponent<PrimaryElement>():null;
                    if(pe && pe.Mass>0)yield return item;
                }
            }
        }
        internal static int? Bolts(GameObject go){
            var bolts=go.GetComponent<HighEnergyParticleStorage>();
            return bolts && bolts.Particles>0?(int?)Mathf.FloorToInt(bolts.Particles):null;
        }
        void Storage(GameObject go,string id){
            foreach(var item in Kept(go))Put("storage",Stack(item,id));
            var bolts=Bolts(go);
            if(bolts!=null)Put("storage",new Row("building_id",id,"type","Radbolts","count",bolts));
        }
        // What holds now for the settings of get_configure, in the terms of configure, and in a second table what was asked for and still waits.
        void Settings(GameObject go,string id){
            var c=new Controls(go,new JObject());
            var row=new Row();
            var pending=new Row();
            foreach(var s in c.All)
                try{
                    if(s.Name=="recipes"){Recipes(go.GetComponent<ComplexFabricator>(),s,id);continue;}
                    var value=(s.Now??s.Get)();
                    if(s.Waits!=null && s.Waits()){pending[s.Name]=value;value=s.Current();}
                    row[s.Name]=value;
                    if(s.Unit!=null && !s.Name.EndsWith("_"+s.Unit) && !s.Name.EndsWith("_percent"))row[s.Name+"_unit"]=s.Unit;
                }catch(Exception e){row.Remove(s.Name);pending.Remove(s.Name);c.Fault(s.Name,e);}
            faults.AddRange(c.Faults);
            if(row.Count==0)return;
            row["building_id"]=id;
            Put("configuration",row);
            if(pending.Count==0)return;
            pending["building_id"]=id;
            Put("pending_configuration",pending);
        }
        void Recipes(ComplexFabricator fab,Setting recipes,string id){
            var now=fab.CurrentWorkingOrder;
            foreach(var o in recipes.Options()){
                var recipe=(ComplexRecipe)o.Value;
                int queued=fab.GetRecipeQueueCount(recipe);
                if(queued==0 && recipe!=now)continue;
                Put("recipes",new Row("building_id",id,"recipe",o.Name,"queued",queued==ComplexFabricator.QUEUE_INFINITE?(object)"forever":queued,
                    "progress_pct",recipe==now?(object)StatusReader.Percent(100*fab.OrderProgress):null,"ingredients",o.More["ingredients"],"products",o.More["products"],"seconds",o.More["seconds"]));
            }
        }

        // ---- orders
        // Parts of the names of the statuses that an order shows at its target, and what every errand can show there.
        static readonly Dictionary<string,string> showing=new Dictionary<string,string>{{"sweep","Clear"},{"move_to","MarkedForMove MoveStorageUnreachable"},{"harvest","Harvest"},{"uproot","Uproot"},{"deconstruct","Deconstruct"},
            {"wrangle","OrderCapture"},{"attack","OrderAttack"},{"disinfect","MarkedForDisinfection"},{"empty_pipe","EmptyLiquidConduit EmptyGasConduit EmptySolidConduit"},
            {"configure","PendingSwitchToggle PendingWork ValveRequest ChangeDoorControlState ChangeStorageTileTarget AwaitingSeedDelivery AwaitingEggDelivery NoAvailableSeed NoAvailableEgg"},
            {Errand.Action,"AwaitingEmptyBuilding PendingCarve AwaitingStudy DispenseRequested DesalinatorNeedsEmptying ToiletNeedsEmptying PendingWork"}};
        static readonly string[] blocking={"Unreachable","RequiredSkill","RequiresSkill"};
        void Order(Found f){
            var go=f.Go;
            bool own=f.Action=="build" || f.Action=="dig" || f.Action=="mop";
            var row=new Row("id",Id(f),"action",f.Action,"target",f.Type,"world",numbers[f.World.id],"x",f.Rect[0],"y",f.Rect[1],"w",f.Rect[2],"h",f.Rect[3],"priority",f.Priority);
            // An order on a thing shares its panel, so only what concerns the errand is taken.
            bool button=f.Errand!=null && f.Errand.Settings.All(s=>s.Name==Errand.Action);
            var words=own?null:showing[button?Errand.Action:f.Action].Split(' ').Concat(blocking).ToArray();
            row["status"]=StatusReader.Status(f.Item?f.Item.gameObject:go,own?(Func<StatusItemGroup.Entry,bool>)null:e=>words.Any(w=>e.item.Id.IndexOf(w,StringComparison.OrdinalIgnoreCase)>=0));
            if(f.Action=="build")row["orientation"]=Turned(go);
            Try("progress",()=>{
                Workable work=null;
                switch(f.Action){
                    case "build":work=go.GetComponent<Constructable>();break;
                    case "dig":work=go.GetComponent<Diggable>();break;
                    case "mop":work=go.GetComponent<Moppable>();break;
                    case "deconstruct":work=go.GetComponent<Deconstructable>();break;
                    case "harvest":work=go.GetComponent<Harvestable>();break;
                    case "uproot":work=go.GetComponent<Uprootable>();break;
                    case "wrangle":work=go.GetComponent<Capturable>();break;
                    case "disinfect":work=go.GetComponent<Disinfectable>();break;
                    case "empty_pipe":work=(Workable)go.GetComponent<EmptyConduitWorkable>()??go.GetComponent<EmptySolidConduitWorkable>();break;
                }
                if(!work)return;
                float done=work.GetPercentComplete();                   // -1 before the work begins, and not a number for work without an end
                if(!Single.IsNaN(done) && !Single.IsInfinity(done))row["progress_pct"]=StatusReader.Percent(100*Mathf.Clamp01(done));
            });
            // The game checks these for the errand itself. What it knows about a whole building says nothing about its deconstruction.
            var reach=own || f.Action=="sweep"?go.GetSMI<ReachabilityMonitor.Instance>():null;
            if(reach!=null)row["reachable"]=reach.sm.isReachable.Get(reach);
            if(f.Errand!=null)row["building_id"]=Option.Mark+MapReader.Key(go);
            if(f.Item)row["debris_id"]=Option.Mark+MapReader.Key(f.Item.gameObject);
            Put("orders",row);
            if(f.Errand!=null)foreach(var s in f.Errand.Settings)
                Try("requested_changes",()=>Put("requested_changes",new Row("order_id",Id(f),"setting",s.Name,"requested",(s.Now??s.Get)(),"current",s.Current(),"unit",s.Unit)));
            if(f.Action=="build")Try("materials",()=>{
                var plan=go.GetComponent<Constructable>();
                var box=go.GetComponent<Storage>();
                foreach(var need in plan.Recipe.GetAllIngredients(plan.SelectedElementsTags))
                    Put("materials",new Row("order_id",Id(f),"material",Called(need.tag),"requested_kg",need.amount,"delivered_kg",box?box.GetAmountAvailable(need.tag):0));
            });
        }

        // ---- plants
        void Plant(Found f){
            var go=f.Go;
            string id=Id(f);
            var row=Main(f,true);
            var kind=Assets.GetPrefab(go.GetComponent<KPrefabID>().PrefabID());
            string species=Clean(kind?kind.GetProperName():go.GetProperName());
            row["species"]=species;row["status"]=StatusReader.Status(go);
            Matter(row,go);
            var pot=go.GetComponent<ReceptacleMonitor>();
            row["wild"]=!pot || !pot.Replanted;
            Try("mutations",()=>{
                var mutant=go.GetComponent<MutantPlant>();
                if(!mutant)return;
                var sort=mutant.GetSubSpeciesInfo();
                row["variant"]=Clean(sort.GetNameWithMutations(species,mutant.IsIdentified,false));
                row["mutations"]=mutant.IsOriginal || !mutant.IsIdentified?new string[0]:Lines(sort.GetMutationsNames());
            });
            Try("growth",()=>{
                var grow=go.GetComponent<Growing>();
                var ripe=go.GetComponent<Harvestable>();
                var wish=go.GetComponent<HarvestDesignatable>();
                var crop=go.GetComponent<Crop>();
                if(grow){row["growth_pct"]=StatusReader.Percent(100*Mathf.Clamp01(grow.PercentOfCurrentHarvest()));row["growing"]=grow.IsGrowing();}
                if(ripe)row["harvest_ready"]=ripe.CanBeHarvested;
                if(wish)row["auto_harvest"]=wish.HarvestWhenReady;
                if(crop)row["yield"]=crop.InformationDescriptors(go).Select(d=>Clean(d.text)).Where(t=>t!="").ToArray();
            });
            Try("wilting",()=>{
                var wilt=go.GetComponent<WiltCondition>();
                if(!wilt)return;
                row["wilting"]=wilt.IsWilting();
                row["wilting_causes"]=Lines(wilt.WiltCausesString());            // also of one that is about to wilt
            });
            Put("plants",row);
            Try("conditions",()=>Conditions(go,id));
        }
        void Condition(string id,string name,bool? met,object value,object min,object max,string unit,object needs){
            Put("plant_conditions",new Row("id",id,"condition",name,"met",met,"value",value,"min",min,"max",max,"unit",unit,"needs",needs));
        }
        void Conditions(GameObject go,string id){
            var heat=go.GetComponent<TemperatureVulnerable>();
            var air=go.GetComponent<PressureVulnerable>();
            var light=go.GetComponent<IlluminationVulnerable>();
            var water=go.GetSMI<IrrigationMonitor.Instance>();
            var food=go.GetSMI<FertilizationMonitor.Instance>();
            var pot=go.GetComponent<ReceptacleMonitor>();
            var prey=go.GetInterfaceComponentOrSMI<IPlantConsumeEntities>();
            if(heat)Condition(id,"temperature",heat.IsNormal,Celsius(heat.InternalTemperature),Celsius(heat.TemperatureWarningLow),Celsius(heat.TemperatureWarningHigh),"\u00B0C",null);
            if(air && air.pressure_sensitive)Condition(id,"pressure",air.ExternalPressureState==PressureVulnerable.PressureState.Normal,air.GetExternalPressure(),air.pressureWarning_Low,Limit(air.pressureWarning_High),"kg",null);
            if(air && air.safe_atmospheres!=null && air.safe_atmospheres.Count>0)
                Condition(id,"atmosphere",air.testAreaElementSafe,air.currentAtmoElement==null?null:MapReader.Label(air.currentAtmoElement.name),null,null,null,air.safe_atmospheres.Select(e=>MapReader.Label(e.name)).OrderBy(n=>n,StringComparer.Ordinal).ToArray());
            if(light)Condition(id,"light",light.ShouldIlluminationUICheckboxBeChecked(),Grid.LightIntensity[Grid.PosToCell(go)],null,null,"lux",Lines(light.GetIlluminationUILabel()));
            float use=1;
            var scale=Db.Get().PlantAttributes.FertilizerUsageMod.Lookup(go);
            if(scale!=null)use=scale.GetTotalValue();
            bool wild=!pot || !pot.Replanted;                              // a wild plant takes nothing
            if(!wild && water!=null)Feed(id,"irrigation",water.def.consumedElements,use,water.GetCurrentState()!=water.sm.replanted.starved && !water.Starved());
            if(!wild && food!=null)Feed(id,"fertilization",food.def.consumedElements,use,food.sm.isFertilized.Get(food));
            if(radiation){
                var least=Db.Get().PlantAttributes.MinRadiationThreshold.Lookup(go);
                var most=Db.Get().PlantAttributes.MaxRadiationThreshold.Lookup(go);
                float now=Grid.Radiation[Grid.PosToCell(go)];
                if(least!=null || most!=null){
                    float low=least==null?0:least.GetTotalValue(),high=most==null?Single.MaxValue:most.GetTotalValue();
                    Condition(id,"radiation",now>=low && now<=high,now,low,Limit(high),"rads per cycle",null);
                }
            }
            if(!wild)Condition(id,"working_planter",pot.HasOperationalReceptacle(),null,null,null,null,null);
            if(prey!=null)Condition(id,"prey",prey.AreEntitiesConsumptionRequirementsSatisfied(),null,null,null,null,Lines(prey.GetRequirementText()));
        }
        void Feed(string id,string name,PlantElementAbsorber.ConsumeInfo[] all,float use,bool met){
            foreach(var c in all??new PlantElementAbsorber.ConsumeInfo[0])Condition(id,name,met,c.massConsumptionRate*use*600,null,null,"kg per cycle",new[]{Called(c.tag)});
        }

        // ---- critters
        void Critter(Found f){
            var go=f.Go;
            string id=Id(f);
            var db=Db.Get().Amounts;
            var row=Main(f,false);
            var family=go.GetComponent<CreatureBrain>();
            StringEntry group;
            row["name"]=Called(go);row["variant"]=f.Type;
            row["species"]=family && Strings.TryGet("STRINGS.CREATURES.FAMILY_PLURAL."+family.species.Name.ToUpperInvariant(),out group)?Clean(group.String):f.Type;
            row["stage"]=go.GetSMI<BabyMonitor.Instance>()!=null?"baby":"adult";
            row["status"]=StatusReader.Status(go,e=>e.category==null || e.category.Id!="Main");             // what it is doing now stays out
            Matter(row,go);
            var used=new List<Amount>{db.HitPoints,db.Age,db.Wildness,db.Calories,db.Fertility,db.CritterTemperature,db.Temperature};
            Try("condition",()=>{
                var health=db.HitPoints.Lookup(go);
                var age=db.Age.Lookup(go);
                var wild=go.GetSMI<WildnessMonitor.Instance>();
                var mood=Db.Get().CritterAttributes.Happiness.Lookup(go);
                var kcal=db.Calories.Lookup(go);
                var warm=go.GetSMI<CritterTemperatureMonitor.Instance>();
                var effects=go.GetComponent<Effects>();
                if(health!=null){row["health"]=StatusReader.Whole(health.value);row["max_health"]=StatusReader.Whole(health.GetMax());}
                if(age!=null){row["age_cycles"]=StatusReader.Shown(age.value,"F1");row["lifespan_cycles"]=StatusReader.Shown(age.GetMax(),"F1");}
                if(wild!=null){row["wild"]=wild.IsWild();row["wildness_pct"]=Share(db.Wildness.Lookup(go));}
                if(mood!=null)row["happiness"]=StatusReader.Shown(mood.GetTotalDisplayValue(),"0.#");
                if(kcal!=null){row["calories_kcal"]=kcal.value/1000;row["max_calories_kcal"]=kcal.GetMax()/1000;}
                row["reproduction_pct"]=Share(db.Fertility.Lookup(go));
                if(effects)row["groomed"]=effects.HasEffect("Ranched");
                if(warm!=null){
                    row["temperature_c"]=Celsius(warm.GetTemperatureInternal());
                    row["comfort_min_c"]=Celsius(warm.def.temperatureColdUncomfortable);row["comfort_max_c"]=Celsius(warm.def.temperatureHotUncomfortable);
                }
            });
            Put("critters",row);
            Try("egg_chances",()=>{
                var lays=go.GetSMI<FertilityMonitor.Instance>();
                if(lays!=null)foreach(var c in lays.breedingChances??new List<FertilityMonitor.BreedingChance>()){
                    var egg=Assets.GetPrefab(c.egg);
                    if(egg && Game.IsCorrectDlcActiveForCurrentSave(egg.GetComponent<KPrefabID>()))Put("egg_chances",new Row("id",id,"egg",Called(c.egg),"chance_pct",StatusReader.Percent(100*c.weight)));
                }
            });
            Try("diet",()=>{
                var eats=go.GetSMI<CreatureCalorieMonitor.Instance>();
                if(eats!=null)foreach(var d in eats.stomach.diet.infos)
                    Put("diet",new Row("id",id,"eats",d.consumedTags.Select(Called).Distinct().OrderBy(n=>n,StringComparer.Ordinal).ToArray(),"kcal_per_kg",d.caloriesPerKg/1000,
                        "produces",d.producedElement.IsValid?Called(d.producedElement):null,"conversion_pct",d.producedElement.IsValid?(object)StatusReader.Percent(100*d.producedConversionRate):null));
            });
            Try("products",()=>Products(go,id));
            Try("effects",()=>Influences(go,id));
            Try("vitals",()=>Vitals(go,id,used));
        }
        void Products(GameObject go,string id){
            Action<string,Tag,float> gives=(how,tag,amount)=>Put("products",new Row("id",id,"source",how,"product",Called(tag),"amount",Amount(tag,amount)));
            var wool=go.GetInterfaceComponentOrSMI<IShearable>();
            var milk=go.GetSMI<MilkProductionMonitor.Instance>();
            var molt=go.GetSMI<MoltDropperMonitor.Instance>();
            var meat=go.GetComponent<Butcherable>();
            if(wool!=null){var got=wool.GetItemDroppedOnShear();if(got!=null)gives("shearing",got.first,got.second);}
            if(milk!=null)gives("milking",ElementLoader.FindElementByHash(milk.GetMilkElement()).tag,milk.def.Capacity);
            if(molt!=null)gives("molting",new Tag(molt.def.onGrowDropID),molt.def.massToDrop);
            if(meat && meat.drops!=null)foreach(var d in meat.drops)gives("butchering",new Tag(d.Key),d.Value);
        }
        // The effects that the panel lists, with the text that says where one comes from.
        void Influences(GameObject go,string id){
            var group=go.GetComponent<KSelectable>().GetStatusItemGroup();
            if(group==null)return;
            for(int i=0;i<group.Count;i++){
                var e=group[i].data as EffectInstance;
                if(e==null)continue;
                Put("effects",new Row("id",id,"effect",Clean(e.effect.Name),"cause",Clean(e.effect.description),"remaining_cycles",e.effect.duration>0?Cycles(e.GetTimeRemaining()):null,
                    "modifiers",Lines(Effect.CreateTooltip(e.effect,false,"\n",false))));
            }
        }
        // Every other amount of the vitals panel, in its own words.
        void Vitals(GameObject go,string id,List<Amount> used){
            foreach(var a in go.GetAmounts().ModifierList)
                if(!a.hide && !used.Contains(a.amount))Put("vitals",new Row("id",id,"vital",Clean(a.amount.Name),"value",Clean(a.GetValueString())));
        }

        // ---- loose items
        void Item(Found f){
            var go=f.Go;
            string symbol;bool units;
            var pe=go.GetComponent<PrimaryElement>();
            var row=Main(f,false);
            MapReader.Goods(go,out symbol,out units);
            row["kg"]=pe.Mass;row["status"]=StatusReader.Status(go);
            if(units)row["count"]=Mathf.RoundToInt(pe.Units);
            Matter(row,go);Food(row,go);
            var egg=go.GetSMI<IncubationMonitor.Instance>();
            if(egg!=null){row["incubation_pct"]=Share(egg.incubation);row["viability_pct"]=Share(egg.viability);}
            Put("debris",row);
        }

        // ---- one duplicant in full
        // Where a chore leads now. A fetch belongs to the duplicant itself: first it leads to the item, or to what the item is in, then to where it is needed.
        static GameObject Aim(Chore chore){
            var fetch=chore as FetchAreaChore;
            if(fetch==null)return chore.target==null || chore.target.isNull?null:chore.target.gameObject;
            var item=fetch.IsDelivering?null:fetch.GetFetchTarget;
            if(item){
                int cell=Grid.PosToCell(item);
                if(!Grid.IsValidCell(cell) || Grid.Visible[cell]==0)return null;
                var pickup=item.GetComponent<Pickupable>();
                return pickup && pickup.storage?pickup.storage.gameObject:item;
            }
            return fetch.smi.deliveries.Where(d=>d.destination).Select(d=>d.destination.gameObject).FirstOrDefault();
        }
        // Behind "Injuries" in the panel, such as None, Minor, Moderate or Severe. The game's own words for these states are other ones.
        static string Injuries(Health health){
            StringEntry text;
            return Strings.TryGet("STRINGS.MISC.STATUSITEMS.HEALTHSTATUS."+health.State.ToString().ToUpperInvariant()+".NAME",out text)?Clean(text.String):null;
        }
        void Person(Found f){
            var go=f.Go;
            string id=Id(f);
            var db=Db.Get();
            var amounts=db.Amounts;
            var row=new Row("id",id,"name",Called(go),"world",numbers[f.World.id],"x",f.Rect[0],"y",f.Rect[1],"status",StatusReader.Status(go));
            row["activity"]=StatusReader.Status(go,e=>e.category!=null && e.category.Id=="Main").FirstOrDefault();
            var used=new List<Amount>{amounts.Stress,amounts.HitPoints,amounts.Calories,amounts.Breath,amounts.Bladder,amounts.Stamina,amounts.Temperature};
            Try("vitals",()=>{
                var health=amounts.HitPoints.Lookup(go);
                var kcal=amounts.Calories.Lookup(go);
                var warm=amounts.Temperature.Lookup(go);
                var state=go.GetComponent<Health>();
                if(health!=null){row["health"]=StatusReader.Whole(health.value);row["max_health"]=StatusReader.Whole(health.GetMax());}
                if(state)row["health_state"]=Injuries(state);
                if(kcal!=null){row["calories_kcal"]=kcal.value/1000;row["max_calories_kcal"]=kcal.GetMax()/1000;}
                row["stress_pct"]=Share(amounts.Stress.Lookup(go));row["breath_pct"]=Share(amounts.Breath.Lookup(go));
                row["bladder_pct"]=Share(amounts.Bladder.Lookup(go));row["stamina_pct"]=Share(amounts.Stamina.Lookup(go));
                if(warm!=null)row["body_temperature_c"]=Celsius(warm.value);
                Vitals(go,id,used);
            });
            Try("chore",()=>{
                var driver=go.GetComponent<ChoreDriver>();
                var chore=driver?driver.GetCurrentChore():null;
                if(chore==null)return;
                row["chore"]=Clean(GameUtil.GetChoreName(chore,null));
                var aim=Aim(chore);
                if(!aim || aim==go || !MapReader.Shown(aim,worlds.All().Values) || !aim.GetComponent<KPrefabID>())return;
                var at=Grid.CellToXY(Grid.PosToCell(aim));
                row["destination"]=Called(aim);row["destination_id"]=Option.Mark+MapReader.Key(aim);row["destination_x"]=at.x;row["destination_y"]=at.y;
            });
            Try("morale",()=>{
                foreach(var side in new[]{db.Attributes.QualityOfLife,db.Attributes.QualityOfLifeExpectation}){
                    var a=side.Lookup(go);
                    if(a==null)continue;
                    bool now=side==db.Attributes.QualityOfLife;
                    row[now?"morale":"required_morale"]=StatusReader.Whole(a.GetTotalDisplayValue());
                    for(int i=0;i<a.Modifiers.Count;i++)Put("morale",new Row("id",id,"kind",now?"current":"required","source",Clean(a.Modifiers[i].GetDescription()),"value",Clean(a.Modifiers[i].GetFormattedString())));
                }
            });
            Try("skills",()=>{
                var learned=go.GetComponent<MinionResume>();
                var traits=go.GetComponent<Traits>();
                if(traits)row["traits"]=traits.TraitList.Select(t=>Clean(t.Name)).Where(n=>n!="").ToArray();
                if(!learned)return;
                row["skill_points"]=learned.AvailableSkillpoints;
                row["skills"]=learned.MasteryBySkillID.Where(s=>s.Value).Select(s=>db.Skills.TryGet(s.Key)).Where(s=>s!=null).Select(s=>Clean(s.Name)).ToArray();
                row["interests"]=learned.AptitudeBySkillGroup.Where(s=>s.Value!=0).Select(s=>db.SkillGroups.TryGet(s.Key)).Where(s=>s!=null).Select(s=>Clean(s.Name)).ToArray();
            });
            Try("schedule",()=>{
                var plan=go.GetComponent<Schedulable>();
                var schedule=plan?plan.GetSchedule():null;
                if(schedule==null)return;
                row["schedule"]=Clean(schedule.name);row["schedule_block"]=Clean(schedule.GetCurrentScheduleBlock().name);
            });
            Put("duplicants",row);
            Try("attributes",()=>{
                var levels=go.GetComponent<AttributeLevels>();
                foreach(var a in go.GetAttributes().AttributeTable){
                    if(a.Attribute.ShowInUI!=Klei.AI.Attribute.Display.Skill)continue;
                    string name=Clean(a.Attribute.Name);
                    Put("attributes",new Row("id",id,"attribute",name,"level",levels?(int?)levels.GetLevel(a.Attribute):null,"value",StatusReader.Shown(a.GetTotalDisplayValue(),"0.#")));
                    for(int i=0;i<a.Modifiers.Count;i++)Put("attribute_modifiers",new Row("id",id,"attribute",name,"source",Clean(a.Modifiers[i].GetDescription()),"value",Clean(a.Modifiers[i].GetFormattedString())));
                }
            });
            Try("effects",()=>Influences(go,id));
            Try("health_conditions",()=>{
                foreach(var s in go.GetSicknesses().ModifierList)
                    Put("health_conditions",new Row("id",id,"kind",s.Sickness.sicknessType==Sickness.SicknessType.Injury?"injury":"disease","condition",Clean(s.Sickness.Name),
                        "severity",s.Sickness.severity.ToString().ToLowerInvariant(),"cause",Clean(s.ExposureInfo.sourceInfo),"remaining_cycles",Cycles(s.GetInfectedTimeRemaining())));
            });
            Try("equipment",()=>{
                foreach(var slot in go.GetComponent<MinionIdentity>().GetEquipment().Slots.OfType<EquipmentSlotInstance>()){
                    if(!slot.slot.showInUI || !slot.IsAssigned() || !slot.assignable)continue;
                    var worn=slot.assignable.gameObject;
                    var wear=worn.GetComponent<Durability>();
                    var air=worn.GetComponent<SuitTank>();
                    var fuel=worn.GetComponent<JetSuitTank>();
                    var charge=worn.GetComponent<LeadSuitTank>();
                    Put("equipment",new Row("id",id,"slot",Clean(slot.slot.Name),"item",Called(worn),"durability_pct",wear?(object)StatusReader.Percent(100*wear.GetDurability()):null,
                        "oxygen_pct",air?(object)StatusReader.Percent(100*air.PercentFull()):null,"fuel_pct",fuel?(object)StatusReader.Percent(100*fuel.PercentFull()):null,
                        "battery_pct",charge?(object)StatusReader.Percent(100*charge.PercentFull()):null));
                }
            });
        }
    }
}
