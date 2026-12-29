using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Klei.AI;
using Newtonsoft.Json;
using UnityEngine;

// Private, one-frame reading for get_buildable: the entries of the construction menu, without opening it, and what the menu says about them. Nothing is
// changed. An entry that is not unlocked never leaves this file, so a filter on the agent side cannot tell it from one that does not exist.
// The menu shows the stock of the world that the player looks at. This reads the inventory of the asked world in the same way. The numbers are the
// ones that the menu gets, and the agent side rounds them as the menu does. contract.ps1 checks the installed game for all of this.
namespace BenchRun {
    internal sealed class BuildReader {
        sealed class Entry {public string Category,Group;public BuildingDef Def;}
        static readonly string[] last=Last();
        static string[] Last(){
            var f=typeof(PlanScreen).GetField("LAST_SUBCATEGORIES",BindingFlags.Static|BindingFlags.NonPublic);
            if(f==null)throw new MissingFieldException("PlanScreen","LAST_SUBCATEGORIES");
            return (string[])f.GetValue(null);
        }
        readonly Worlds worlds;
        public BuildReader(Worlds shared){worlds=shared;}
        static string Clean(string s){return MapReader.Clean(s);}
        // For BlueprintOrder.cs: what the catalog has now
        public static IEnumerable<BuildingDef> Unlocked(){return Menu().Select(e=>e.Def);}
        static T Part<T>(BuildingDef def) where T:class {return def.BuildingComplete?def.BuildingComplete.GetComponent<T>():null;}

        // <session>|get_buildable|<world>|<0 for the list, 1 with details, 2 also with the properties of the materials>
        public string Read(string[] q){
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return "{}";
            int depth=Int32.Parse(q[3]);
            var all=Menu();
            if(depth==0)return JsonConvert.SerializeObject(new{buildings=all.Select(e=>new{category=e.Category,type=MapReader.TypeName(e.Def)})});
            var materials=new Dictionary<string,object>();              // by the ingredient's tag: every building that asks for it has the same choices
            var known=new Dictionary<string,object>();                  // by the material's name
            foreach(var need in all.SelectMany(e=>e.Def.CraftRecipe.Ingredients)){
                if(materials.ContainsKey(need.tag.Name))continue;
                var choices=Choices(need.tag);
                materials.Add(need.tag.Name,new{name=String.Join(" or ",MaterialSelectionPanel.GetSplitMaterialCategoryTags(need.tag).Select(t=>Clean(t.ProperName())).ToArray()),
                    unit=Unit(need.tag),choices=choices.Select(t=>new object[]{Clean(t.ProperName()),Held(world,t),Unit(t)})});
                if(depth>1)foreach(var tag in choices)if(!known.ContainsKey(Clean(tag.ProperName())))known.Add(Clean(tag.ProperName()),Material(tag));
            }
            return JsonConvert.SerializeObject(new{buildings=all.Select(Details),materials,known=depth>1?known:null});
        }

        // ---- the menu
        // Its categories, and in each one the headings of the menu, which has "default" first and some last. Then the panel of a rocket for its modules.
        static List<Entry> Menu(){
            var order=new List<string>{"default"};
            foreach(var plan in TUNING.BUILDINGS.PLANORDER)foreach(var pair in plan.buildingAndSubcategoryData)
                if(!order.Contains(pair.Value) && !last.Contains(pair.Value))order.Add(pair.Value);
            order.AddRange(last);
            var all=new List<Entry>();
            foreach(var plan in TUNING.BUILDINGS.PLANORDER){
                if(!Game.IsCorrectDlcActiveForCurrentSave(plan))continue;
                string category=Clean(Strings.Get("STRINGS.UI.BUILDCATEGORIES."+HashCache.Get().Get(plan.category).ToUpper()+".NAME").String);
                foreach(var pair in plan.buildingAndSubcategoryData.OrderBy(p=>order.IndexOf(p.Value))){
                    var def=Assets.GetBuildingDef(pair.Key);
                    if(def==null || !def.ShouldShowInBuildMenu() || !Unlocked(def))continue;
                    StringEntry title;
                    bool titled=Strings.TryGet("STRINGS.UI.NEWBUILDCATEGORIES."+pair.Value.ToUpper()+".BUILDMENUTITLE",out title);
                    all.Add(new Entry{Category=category,Group=titled?Clean(title.String):null,Def=def});
                }
            }
            // The panel greys out what is not unlocked. It belongs to a Rocket Platform or a rocket on one, so without the platform there is none.
            if(!all.Any(e=>e.Def.PrefabID==LaunchPadConfig.ID))return all;
            foreach(string id in SelectModuleSideScreen.moduleButtonSortOrder){
                var def=Assets.GetBuildingDef(id);
                if(def!=null && Part<RocketModuleCluster>(def)!=null && Unlocked(def))
                    all.Add(new Entry{Category=Clean(STRINGS.UI.NEWBUILDCATEGORIES.MODULE.BUILDMENUTITLE),Def=def});
            }
            return all;
        }
        // Whether the button can be seen. A lack of material, a second Printing Pod or the inside of a rocket only make it grey.
        static bool Unlocked(BuildingDef def){
            return def.IsAvailable() && Game.IsCorrectDlcActiveForCurrentSave(def) && PlanScreen.TechRequirementsMet(Db.Get().TechItems.TryGet(def.PrefabID));
        }

        // ---- materials
        internal static List<Tag> Choices(Tag need){
            bool free=DebugHandler.InstantBuildMode || Game.Instance.SandboxModeActive;
            var all=MaterialSelector.GetValidMaterials(need,false).Where(t=>free || DiscoveredResources.Instance.IsDiscovered(t)).Distinct().ToList();
            all.Sort(Order);
            return all;
        }
        static int Order(Tag a,Tag b){
            var x=Sorted(a);var y=Sorted(b);
            if(x==null || y==null)return 0;
            var e=ElementLoader.GetElement(a);var f=ElementLoader.GetElement(b);
            return e!=null && f!=null && e.buildMenuSort==f.buildMenuSort?e.idx.CompareTo(f.idx):x.sortOrder.CompareTo(y.sortOrder);
        }
        static IHasSortOrder Sorted(Tag t){
            var go=Assets.TryGetPrefab(t);
            return go?go.GetComponent<IHasSortOrder>():null;
        }
        // The menu counts a planetoid together with the rockets on it. Null until the game has counted the world's items for the first time.
        static object Held(WorldContainer world,Tag t){return world.worldInventory.HasValidCount?(object)world.worldInventory.GetAmount(t,true):null;}
        static string Unit(Tag t){return Assets.IsTagCountable(t)?"units":"kg";}
        static object Material(Tag tag){
            var e=ElementLoader.GetElement(tag);
            var go=e==null?Assets.TryGetPrefab(tag):null;
            var more=go?go.GetComponent<PrefabAttributeModifiers>():null;
            var changes=e!=null?e.attributeModifiers:more?more.descriptors:new List<AttributeModifier>();
            var a=Db.Get().BuildingAttributes;
            var heat=changes.FirstOrDefault(m=>m.AttributeId==a.OverheatTemperature.Id && !m.IsMultiplier);
            var decor=changes.FirstOrDefault(m=>m.AttributeId==a.Decor.Id && m.IsMultiplier);
            var says=new List<Descriptor>();
            GameUtil.CollectMaterialDescriptors(tag,says);
            StringEntry text;
            return new{description=Strings.TryGet("STRINGS.ELEMENTS."+tag.Name.ToUpper()+".BUILD_DESC",out text)?Clean(text.String):null,
                conductivity=e==null?null:(object)e.thermalConductivity,heat=e==null?null:(object)e.specificHeatCapacity,
                overheat=heat==null?null:(object)heat.Value,decor=decor==null?null:(object)decor.Value,effects=says.Select(d=>Line(d.text)).Where(t=>t!="")};
        }

        // ---- one building
        static string Line(string s){return Clean(s).TrimStart('\u2022',' ');}
        static object Details(Entry entry){
            var def=entry.Def;
            var go=def.BuildingComplete;
            // A few signal buildings start turned. The size and the ports are for the way that a building is first placed.
            var turn=def.InitialOrientation;
            var cells=def.PlacementOffsets.Select(o=>Rotatable.GetRotatedCellOffset(o,turn)).ToArray();
            int left=cells.Min(c=>c.x),bottom=cells.Min(c=>c.y);
            var uses=def.RequiresPowerInput?Part<IEnergyConsumer>(def):null;
            float watts=uses==null?0:uses.WattsNeededWhenActive,heat=def.ExhaustKilowattsWhenActive+def.SelfHeatKilowattsWhenActive;
            bool warm=def.ExhaustKilowattsWhenActive>0 || def.SelfHeatKilowattsWhenActive>0;
            var limit=Part<Overheatable>(def);var pretty=Part<DecorProvider>(def);
            bool decor=pretty!=null && pretty.baseDecor!=0;
            return new{category=entry.Category,type=MapReader.TypeName(def),group=entry.Group,name=Clean(def.Name),description=Clean(def.Effect),flavor=Clean(def.Desc),
                w=cells.Max(c=>c.x)-left+1,h=cells.Max(c=>c.y)-bottom+1,orientations=Ways(def),placement=Rules(def).Select(Clean),
                uses=watts>0?(object)watts:null,makes=def.GeneratorWattageRating>0 && Part<Battery>(def)==null?(object)def.GeneratorWattageRating:null,
                heat=warm?(object)heat:null,overheat=limit!=null && limit.baseOverheatTemp!=0?(object)Math.Round(limit.baseOverheatTemp-273.15,4):null,
                decor=decor?(object)pretty.baseDecor:null,radius=decor?(object)pretty.baseRadius:null,
                ingredients=def.CraftRecipe.Ingredients.Select(i=>new object[]{i.tag.Name,i.amount}),ports=Ports(def,turn,left,bottom),details=Lines(go),module=Module(def)};
        }
        // How the building can be turned, starting with the way it is first placed.
        static string[] Ways(BuildingDef def){return Turns(def).Select(InspectReader.Way).ToArray();}
        internal static List<Orientation> Turns(BuildingDef def){
            var all=new List<Orientation>{Orientation.Neutral};
            switch(def.PermittedRotations){
                case PermittedRotations.R90:all.Add(Orientation.R90);break;
                case PermittedRotations.R360:all.AddRange(new[]{Orientation.R90,Orientation.R180,Orientation.R270});break;
                case PermittedRotations.FlipH:all.Add(Orientation.FlipH);break;
                case PermittedRotations.FlipV:all.Add(Orientation.FlipV);break;
            }
            int first=Math.Max(0,all.IndexOf(def.InitialOrientation));
            return all.Skip(first).Concat(all.Take(first)).ToList();
        }
        // In the words that the game has for a place that does not fit. None for what only has to be free.
        static IEnumerable<string> Rules(BuildingDef def){
            switch(def.BuildLocationRule){
                case BuildLocationRule.OnFloor:case BuildLocationRule.OnFoundationRotatable:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_FLOOR;break;
                case BuildLocationRule.OnFloorOverSpace:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_FLOOR;yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_SPACE;break;
                case BuildLocationRule.OnCeiling:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_CEILING;break;
                case BuildLocationRule.OnWall:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_WALL;break;
                case BuildLocationRule.InCorner:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_CORNER;break;
                case BuildLocationRule.WallFloor:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_CORNER_FLOOR;break;
                case BuildLocationRule.OnBackWall:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_BACK_WALL_REQUIRED;break;
                case BuildLocationRule.NotInTiles:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_NOT_IN_TILES;break;
                case BuildLocationRule.HighWattBridgeTile:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_HIGHWATT_NOT_IN_TILE;break;
                case BuildLocationRule.BuildingAttachPoint:yield return String.Format(STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_ATTACHPOINT,def.AttachmentSlotTag.Name);break;
                case BuildLocationRule.OnFloorOrBuildingAttachPoint:yield return String.Format(STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_FLOOR_OR_ATTACHPOINT,def.AttachmentSlotTag.Name);break;
                case BuildLocationRule.BelowRocketCeiling:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_BELOWROCKETCEILING;break;
                case BuildLocationRule.OnRocketEnvelope:yield return STRINGS.UI.TOOLTIPS.HELP_BUILDLOCATION_ONROCKETENVELOPE;break;
            }
            var id=Part<KPrefabID>(def);
            if(id.HasTag(GameTags.RocketInteriorBuilding))yield return STRINGS.UI.PRODUCTINFO_ROCKET_INTERIOR;
            if(id.HasTag(GameTags.NotRocketInteriorBuilding))yield return STRINGS.UI.PRODUCTINFO_ROCKET_NOT_INTERIOR;
            if(id.HasTag(GameTags.UniquePerWorld) || id.HasTag(GameTags.Telepad))yield return STRINGS.UI.PRODUCTINFO_UNIQUE_PER_WORLD;
        }

        // Rows are [net, role, x, y, ribbon or null, name or null]. MapReader.Ports has the same ports for a building that stands somewhere.
        static List<object[]> Ports(BuildingDef def,Orientation turn,int left,int bottom){
            var all=new List<object[]>();
            Action<string,string,CellOffset,object,string> port=(net,role,offset,ribbon,name)=>{
                var o=Rotatable.GetRotatedCellOffset(offset,turn);
                all.Add(new object[]{net,role,o.x-left,o.y-bottom,ribbon,name});
            };
            Action<string,string,CellOffset> plain=(net,role,offset)=>port(net,role,offset,null,null);
            if(Part<Battery>(def)!=null && Part<PowerTransformer>(def)==null)plain("power","bidirectional",def.PowerInputOffset);
            else{
                if(def.CheckRequiresPowerInput())plain("power","input",def.PowerInputOffset);
                if(def.CheckRequiresPowerOutput())plain("power","output",def.PowerOutputOffset);
            }
            if(def.CheckRequiresLiquidInput())plain("liquid","input",def.UtilityInputOffset);
            if(def.CheckRequiresLiquidOutput())plain("liquid","output",def.UtilityOutputOffset);
            if(def.CheckRequiresGasInput())plain("gas","input",def.UtilityInputOffset);
            if(def.CheckRequiresGasOutput())plain("gas","output",def.UtilityOutputOffset);
            if(def.CheckRequiresSolidInput())plain("conveyor","input",def.UtilityInputOffset);
            if(def.CheckRequiresSolidOutput())plain("conveyor","output",def.UtilityOutputOffset);
            var kinds=new[]{ConduitType.Liquid,ConduitType.Gas,ConduitType.Solid};
            var nets=new[]{"liquid","gas","conveyor"};
            for(int n=0;n<3;n++){
                foreach(var more in def.BuildingComplete.GetComponents<ISecondaryInput>())
                    if(more.HasSecondaryConduitType(kinds[n]))plain(nets[n],"input",more.GetSecondaryConduitOffset(kinds[n]));
                foreach(var more in def.BuildingComplete.GetComponents<ISecondaryOutput>())
                    if(more.HasSecondaryConduitType(kinds[n]))plain(nets[n],"output",more.GetSecondaryConduitOffset(kinds[n]));
            }
            if(def.CheckRequiresHighEnergyParticleInput())plain("radbolt","input",def.HighEnergyParticleInputOffset);
            if(def.CheckRequiresHighEnergyParticleOutput())plain("radbolt","output",def.HighEnergyParticleOutputOffset);
            // A bridge for wires or signals works both ways. The game also gives the ends of a signal bridge as inputs.
            var wires=Part<WireUtilityNetworkLink>(def);
            if(wires!=null)foreach(var end in new[]{wires.link1,wires.link2})plain("power","bidirectional",end);
            var signals=Part<LogicUtilityNetworkLink>(def);
            if(signals!=null)foreach(var end in new[]{signals.link1,signals.link2})port("automation","bidirectional",end,signals.bitDepth==LogicWire.BitDepth.FourBit,null);
            var logic=signals==null?Part<LogicPorts>(def):null;
            if(logic!=null){
                foreach(var p in logic.inputPortInfo??new LogicPorts.Port[0])port("automation","input",p.cellOffset,p.spriteType==LogicPortSpriteType.RibbonInput,Clean(p.description));
                foreach(var p in logic.outputPortInfo??new LogicPorts.Port[0])port("automation","output",p.cellOffset,p.spriteType==LogicPortSpriteType.RibbonOutput,Clean(p.description));
            }
            var gate=Part<LogicGateBase>(def);
            if(gate!=null){
                foreach(var o in gate.inputPortOffsets??new CellOffset[0])port("automation","input",o,false,null);
                foreach(var o in gate.controlPortOffsets??new CellOffset[0])port("automation","input",o,false,"Control");
                foreach(var o in gate.outputPortOffsets??new CellOffset[0])port("automation","output",o,false,null);
            }
            return all;
        }

        // The requirements, effects and building types of the info panel. Rows are [kind, inputs or null, text]. A building can turn several things into others
        // at the same time. inputs says to which of these processes a line belongs, with the names that the panel has above its effects.
        // This is GameUtil.PartitionBuildingDescriptors of the game, which this compiler cannot call.
        static List<object[]> Lines(GameObject go){
            var all=new List<object[]>();
            Action<Descriptor,string> add=(d,inputs)=>{
                string text=Line(d.text);
                if(text!="")all.Add(new object[]{d.type==Descriptor.DescriptorType.Requirement?"requirement":"effect",inputs,text});
            };
            var plain=new List<Descriptor>();
            GameUtil.CollectAllDescriptors(go,plain,false);
            var work=new List<KeyValuePair<string,List<Descriptor>>>();
            var more=go.GetDefImplementingInterface<IConverterByproduct>();
            foreach(var process in go.GetComponents<ElementConverter>()){
                if(process.consumedElements==null || process.consumedElements.Length==0)continue;
                var says=new List<Descriptor>();
                process.CollectDescriptors(go,says);
                plain.RemoveAll(d=>says.Any(o=>o.text==d.text));
                if(more!=null && more.ByproductRate>0 && process.consumedElements.Any(e=>e.Tag==more.ByproductAssociatedInputTag))more.GetByproductDescriptors(go,says);
                work.Add(new KeyValuePair<string,List<Descriptor>>(String.Join(", ",process.consumedElements.Select(e=>Clean(e.Name)).ToArray()),says));
            }
            foreach(bool need in new[]{true,false}){
                foreach(var d in plain)
                    if(need?d.type==Descriptor.DescriptorType.Requirement:d.type==Descriptor.DescriptorType.Effect || d.type==Descriptor.DescriptorType.DiseaseSource)add(d,null);
                foreach(var process in work)foreach(var d in process.Value)if(d.type==Descriptor.DescriptorType.Requirement==need)add(d,process.Key);
            }
            var id=go.GetComponent<KPrefabID>();
            foreach(var tag in RoomConstraints.ConstraintTags.AllTags)
                if(id.HasTag(tag) && !unsaid.Contains(tag))all.Add(new object[]{"building_type",null,Clean(RoomConstraints.ConstraintTags.GetRoomConstraintLabelText(tag))});
            return all;
        }
        // The panel leaves these building types out. Its own list belongs to the open panel.
        static readonly Tag[] unsaid={RoomConstraints.ConstraintTags.KitchenRefrigerator,RoomConstraints.ConstraintTags.FarmStationType,RoomConstraints.ConstraintTags.LuxuryBedType,
            RoomConstraints.ConstraintTags.MassageTable,RoomConstraints.ConstraintTags.MessTable,RoomConstraints.ConstraintTags.NatureReserve,RoomConstraints.ConstraintTags.Park,
            RoomConstraints.ConstraintTags.SpiceStation,RoomConstraints.ConstraintTags.DeStressingBuilding,RoomConstraints.ConstraintTags.MachineShopType};
        // What the tooltip of a rocket module says, without the numbers of the rocket that is open.
        static object Module(BuildingDef def){
            var part=Part<RocketModuleCluster>(def);
            if(part==null)return null;
            var order=Part<ReorderableBuilding>(def);
            var rules=order==null?new List<SelectModuleCondition>():order.buildConditions;
            var engine=Part<RocketEngineCluster>(def);
            var stats=part.performanceStats;
            return new{position=rules.Any(r=>r is EngineOnBottom)?"bottom":rules.Any(r=>r is TopOnly)?"top":null,
                single=rules.Any(r=>r is LimitOneEngine || r is LimitOneCommandModule || r is LimitOneRoboPilotModule),
                burden=stats.Burden,power=stats.EnginePower,fuel=stats.FuelKilogramPerDistance,height=engine==null?null:(object)engine.maxHeight};
        }
    }
}
