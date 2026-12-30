// More stand-ins, for game/InspectReader.cs. Written for the tests, not taken from the game.
using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;
using Newtonsoft.Json;
using UnityEngine;

// ---- amounts and attributes. A thing has those that it was given
public sealed class Vitals:KMonoBehaviour {
    public float stress,health=100,morale;
    public readonly Dictionary<Amount,AmountInstance> more=new Dictionary<Amount,AmountInstance>();
    public readonly Dictionary<Klei.AI.Attribute,AttributeInstance> sums=new Dictionary<Klei.AI.Attribute,AttributeInstance>();
    public Vitals Has(Amount a,float value,float max,bool hide=false){more[a]=new AmountInstance{amount=a,value=value,max=max,hide=hide};return this;}
    public Vitals Is(Klei.AI.Attribute a,float total,params AttributeModifier[] why){
        var i=new AttributeInstance{total=total,Attribute=a};i.Modifiers.AddRange(why);sums[a]=i;return this;
    }
}
namespace Klei.AI {
    public sealed class AmountInstance {
        public Amount amount;public float value,max;public bool hide;
        public float GetMax(){return max;}public string GetValueString(){return "<b>"+value+" / "+max+"</b>";}
    }
    public sealed class Amount {
        public string Name;public Func<Vitals,AmountInstance> of;
        public Amount(string n){Name=n;}
        public AmountInstance Lookup(GameObject go){var v=go.GetComponent<Vitals>();AmountInstance a;return !v?null:of!=null?of(v):v.more.TryGetValue(this,out a)?a:null;}
    }
    public sealed partial class AttributeModifier {public string from,text;public string GetDescription(){return from;}public string GetFormattedString(){return text;}}
    public sealed class AttributeInstance {
        public float total;public Attribute Attribute;public List<AttributeModifier> Modifiers=new List<AttributeModifier>();
        public float GetTotalDisplayValue(){return total;}public float GetTotalValue(){return total;}
    }
    public sealed class Attribute {
        public enum Display {Normal,Skill,Expectation,General,Details,Never}
        public string Id,Name;public Display ShowInUI;public Func<Vitals,float> of;
        public Attribute(string n,Display d=Display.Never){Name=n;ShowInUI=d;}
        public AttributeInstance Lookup(GameObject go){
            var v=go.GetComponent<Vitals>();AttributeInstance a=null;
            if(!v)return null;
            v.sums.TryGetValue(this,out a);
            if(of!=null){a=a??new AttributeInstance{Attribute=this};a.total=of(v);}
            return a;
        }
    }
    public sealed class All<T> {public List<T> ModifierList=new List<T>(),AttributeTable=new List<T>();}
    public static class ModifiersExtensions {
        static Vitals Of(GameObject go){return go.GetComponent<Vitals>();}
        public static All<AmountInstance> GetAmounts(this GameObject go){return new All<AmountInstance>{ModifierList=Of(go)?Of(go).more.Values.ToList():new List<AmountInstance>()};}
        public static All<AttributeInstance> GetAttributes(this GameObject go){return new All<AttributeInstance>{AttributeTable=Of(go).sums.Values.ToList()};}
        public static All<SicknessInstance> GetSicknesses(this GameObject go){return new All<SicknessInstance>{ModifierList=go.GetComponents<Ill>().Select(i=>i.with).ToList()};}
    }
    public sealed class Sickness {
        public enum Severity {Benign,Minor,Major,Critical}
        public enum SicknessType {Pathogen,Ailment,Injury}
        public string Name;public Severity severity;public SicknessType sicknessType;
    }
    public struct SicknessExposureInfo {public string sourceInfo;}
    public sealed class SicknessInstance {public Sickness Sickness;public SicknessExposureInfo ExposureInfo;public float left;public float GetInfectedTimeRemaining(){return left;}}
    public sealed class Effect {public string Name,description,changes="";public float duration;public static string CreateTooltip(Effect e,bool time,string before,bool head){return e.changes==""?"":before+e.changes.Replace(";",before);}}
    public sealed class EffectInstance {public Effect effect;public float left;public float GetTimeRemaining(){return left;}}
    public sealed class Effects:KMonoBehaviour {public readonly HashSet<string> all=new HashSet<string>();public bool HasEffect(string id){return all.Contains(id);}}
    public sealed class Trait {public string Name,no;public string GetName(){return Name;}}
    public sealed class Traits:KMonoBehaviour {public List<Trait> TraitList=new List<Trait>();
        public bool IsChoreGroupDisabled(HashedString id,out Trait why){why=TraitList.FirstOrDefault(t=>t.no!=null && new HashedString(t.no)==id);return why!=null;}}
    public sealed class AttributeLevels:KMonoBehaviour {public int GetLevel(Attribute a){return a.Name.Length;}}
}
public sealed class Ill:KMonoBehaviour {public SicknessInstance with;}
public sealed class Amounts {
    public Amount Stress=new Amount("Stress"){of=v=>new AmountInstance{value=v.stress*2,max=200}},HitPoints=new Amount("Health"){of=v=>new AmountInstance{value=v.health,max=100}},
        Calories=new Amount("Calories"),Breath=new Amount("Breath"),Bladder=new Amount("Bladder"),Stamina=new Amount("Stamina"),Temperature=new Amount("Temperature"),Age=new Amount("Age"),
        Wildness=new Amount("Wildness"),Fertility=new Amount("Reproduction"),CritterTemperature=new Amount("Critter Temperature"),ScaleGrowth=new Amount("Scale Growth"),Toxicity=new Amount("Toxicity");
}
public sealed class Attributes {
    public Klei.AI.Attribute QualityOfLife=new Klei.AI.Attribute("Morale"){of=v=>v.morale},QualityOfLifeExpectation=new Klei.AI.Attribute("Morale Need"),
        Digging=new Klei.AI.Attribute("Excavation",Klei.AI.Attribute.Display.Skill),Secret=new Klei.AI.Attribute("Secret");
}
public sealed class PlantAttributes {public Klei.AI.Attribute FertilizerUsageMod=new Klei.AI.Attribute("Use"),MinRadiationThreshold=new Klei.AI.Attribute("Least"),MaxRadiationThreshold=new Klei.AI.Attribute("Most");}
public sealed class CritterAttributes {public Klei.AI.Attribute Happiness=new Klei.AI.Attribute("Happiness");}
public sealed partial class RoomType {
    public string Id,Name;public string[] effects;public RoomConstraints.Constraint primary_constraint;public RoomConstraints.Constraint[] additional_constraints;
    public string GetRoomEffectsString(){return effects==null?null:"<b>Effects:</b>"+String.Concat(effects.Select(e=>"\n    \u2022 "+e).ToArray());}
}
public sealed class RoomTypes {
    public RoomType Neutral=new RoomType{Id="Neutral",Name="Miscellaneous Room"},Barracks=new RoomType{Id="Barracks",Name="<link=\"X\">Barracks</link>",effects=new[]{"Sleep: +1 Morale"},
        primary_constraint=new RoomConstraints.Constraint{name="Bed"},additional_constraints=new[]{new RoomConstraints.Constraint{name="Minimum size: 12 Tiles"},new RoomConstraints.Constraint{name="Maximum size: 64 Tiles"}}};
}
public sealed partial class Db {
    public PlantAttributes PlantAttributes=new PlantAttributes();public CritterAttributes CritterAttributes=new CritterAttributes();public SkillPerks SkillPerks=new SkillPerks();public RoomTypes RoomTypes=new RoomTypes();
}

// ---- what the panels of things use
public interface IStorage {bool ShouldShowInUI();List<GameObject> GetItems();}
public sealed class HighEnergyParticleStorage:KMonoBehaviour {public float Particles;}
public interface IEnergyConsumer {float WattsUsed{get;}float WattsNeededWhenActive{get;}}
public sealed class EnergyConsumer:KMonoBehaviour,IEnergyConsumer {public float WattsUsed{get;set;}public float WattsNeededWhenActive{get;set;}}
public sealed class Generator:KMonoBehaviour {public bool on;public float WattageRating;public bool IsProducingPower(){return on;}}
public sealed class BuildingHP:KMonoBehaviour {
    public struct DamageSourceInfo {public string source;}
    public int HitPoints=100,MaxHitPoints=100;public string by;public DamageSourceInfo GetDamageSourceInfo(){return new DamageSourceInfo{source=by};}
}
public struct Descriptor {public enum DescriptorType {Requirement,Effect,Lifecycle,Information,DiseaseSource,Detail,Symptom}public string text;public DescriptorType type;}
public sealed class Described:KMonoBehaviour {public string[] lines;}
public static partial class GameUtil {
    public static void CollectAllDescriptors(GameObject go,List<Descriptor> to,bool simple){
        foreach(var s in go.GetComponents<Says>())to.AddRange(s.lines);
        foreach(var d in go.GetComponents<Described>())to.AddRange(d.lines.Select(l=>new Descriptor{text=l,type=Descriptor.DescriptorType.Effect}));
    }
    public static string GetHardnessString(Element e,bool color){return "Hard ("+e.hardness+")";}
    public static string NamesOfSkillsWithSkillPerk(string perk){return perk;}
    public static string GetChoreName(Chore c,object data){return "<b>Dig</b>";}
}
public static class ReachabilityMonitor {
    public sealed class Flag {public bool Get(Instance s){return s.can;}}
    public sealed class Machine {public Flag isReachable=new Flag();}
    public sealed class Instance {public bool can;public Machine sm=new Machine();}
}
public static class Rottable {public sealed class Instance {public string StateString(){return "Fresh";}public float RotConstitutionPercentage=.955f;}}
public static class IncubationMonitor {public sealed class Instance {public AmountInstance incubation=new AmountInstance{value=40,max=100},viability=new AmountInstance{value=90,max=100};}}

// ---- plants
public sealed class MutantPlant:KMonoBehaviour {
    public bool IsIdentified=true;public string more;public bool IsOriginal{get{return more==null;}}
    public PlantSubSpeciesCatalog.SubSpeciesInfo GetSubSpeciesInfo(){return new PlantSubSpeciesCatalog.SubSpeciesInfo{more=more};}
}
// Mod.cs calls Harvested after every SetHarvestWhenReady, and sets Harvesting during a click and the tool of the player
public sealed class HarvestDesignatable:KMonoBehaviour {
    public bool HarvestWhenReady=true;
    public Action<bool> Passed;                                         // what hears of the setting, such as the branches of a trunk
    public void SetHarvestWhenReady(bool on){
        var h=GetComponent<Harvestable>();
        Program.Reap(this);
        HarvestWhenReady=on;                                            // a waiting harvest stays if it is switched off. Only the button and the tool cancel it before
        if(on && h && h.CanBeHarvested)h.OnMarkedForHarvest();
        if(Passed!=null)Passed(on);
        BenchRun.Identity.Harvested(this,on);
    }
    void OnClickHarvestWhenReady(){BenchRun.Identity.Harvesting=true;try{SetHarvestWhenReady(true);}finally{BenchRun.Identity.Harvesting=false;}}
    // The event of the cancel tool, which everything on the plant hears, but only if it has a harvest of its own
    void OnClickCancelHarvestWhenReady(){
        BenchRun.Identity.Harvesting=true;
        try{
            var h=GetComponent<Harvestable>();var root=GetComponent<Uprootable>();
            if(h){h.ForceCancelHarvest(null);if(root && root.IsMarkedForUproot)root.ForceCancelUproot(null);}
            SetHarvestWhenReady(false);
        }finally{BenchRun.Identity.Harvesting=false;}
    }
    public void Ask(){OnClickHarvestWhenReady();}
    public void Ripen(){var h=GetComponent<Harvestable>();h.CanBeHarvested=true;if(HarvestWhenReady)h.OnMarkedForHarvest();}
}
public sealed class Crop:KMonoBehaviour {public List<Descriptor> InformationDescriptors(GameObject go){return new List<Descriptor>{new Descriptor{text="<b>Mealwood Seed</b>: 600 kcal"}};}}
public sealed class TemperatureVulnerable:KMonoBehaviour {public bool IsNormal=true;public float InternalTemperature=300,TemperatureWarningLow=283.15f,TemperatureWarningHigh=303.15f;}
public sealed class PressureVulnerable:KMonoBehaviour {
    public enum PressureState {LethalLow,WarningLow,Normal,WarningHigh,LethalHigh}
    public bool pressure_sensitive=true,testAreaElementSafe=true;public PressureState ExternalPressureState=PressureState.WarningLow;public float pressureWarning_Low=.15f,pressureWarning_High=Single.MaxValue;
    public HashSet<Element> safe_atmospheres=new HashSet<Element>();public Element currentAtmoElement;public float GetExternalPressure(){return .1234567f;}
}
public sealed class IlluminationVulnerable:KMonoBehaviour {public bool ShouldIlluminationUICheckboxBeChecked(){return false;}public string GetIlluminationUILabel(){return "Light: 200 Lux";}}
public sealed class PlantElementAbsorber {public struct ConsumeInfo {public Tag tag;public float massConsumptionRate;}}
public static class IrrigationMonitor {
    public sealed class Def {public PlantElementAbsorber.ConsumeInfo[] consumedElements;}
    public sealed class Pot {public object starved=new object();}
    public sealed class Machine {public Pot replanted=new Pot();}
    public sealed class Instance {public Def def;public Machine sm=new Machine();public bool dry;public object GetCurrentState(){return null;}public bool Starved(){return dry;}}
}
public static class FertilizationMonitor {
    public sealed class Flag {public bool Get(Instance s){return true;}}
    public sealed class Machine {public Flag isFertilized=new Flag();}
    public sealed class Instance {public IrrigationMonitor.Def def;public Machine sm=new Machine();}
}
public interface IPlantConsumeEntities {bool AreEntitiesConsumptionRequirementsSatisfied();string GetRequirementText();}

// ---- critters
public static class BabyMonitor {public sealed class Instance {}}
public static class WildnessMonitor {public sealed class Instance {public bool IsWild(){return false;}}}
public static class CritterTemperatureMonitor {
    public sealed class Def {public float temperatureColdUncomfortable=268.15f,temperatureHotUncomfortable=333.15f;}
    public sealed class Instance {public Def def=new Def();public float GetTemperatureInternal(){return 300.26f;}}
}
public static class FertilityMonitor {
    public sealed class BreedingChance {public Tag egg;public float weight;}
    public sealed class Instance {public List<BreedingChance> breedingChances;}
}
public sealed class Diet {public sealed class Info {public HashSet<Tag> consumedTags;public Tag producedElement;public float producedConversionRate,caloriesPerKg;}public Info[] infos;}
public static class CreatureCalorieMonitor {public sealed class Stomach {public Diet diet;}public sealed class Instance {public Stomach stomach;}}
public interface IShearable {Tuple<Tag,float> GetItemDroppedOnShear();}
public sealed class Wool:IShearable {public Tuple<Tag,float> GetItemDroppedOnShear(){return new Tuple<Tag,float>{first="Cuprite",second=2};}}
public static class MilkProductionMonitor {public sealed class Def {public float Capacity=50;}public sealed class Instance {public Def def=new Def();public SimHashes GetMilkElement(){return SimHashes.Milk;}}}
public static class MoltDropperMonitor {public sealed class Def {public string onGrowDropID="Cuprite";public float massToDrop=5;}public sealed class Instance {public Def def=new Def();}}
public sealed class Butcherable:Ordered {Chore chore;protected override void Changed(bool before){chore=asked?chore??new Chore():null;}void OnRefreshUserMenu(object o){Offer("Meatify","Cancel Meatify","Butcher this critter");}public Dictionary<string,float> drops=new Dictionary<string,float>{{"Meat",2}};}
public sealed partial class Game {public static bool IsCorrectDlcActiveForCurrentSave(object k){return !Program.Without(k);}}
public static class MoreExtensions {
    public static T GetInterfaceComponentOrSMI<T>(this GameObject go) where T:class {return (go.GetComponent<T>() as T)??go.GetSMI<T>();}
}

// ---- duplicants
public sealed class Health:KMonoBehaviour {public enum HealthState {Perfect,Alright,Scuffed,Injured,Critical,Incapacitated,Dead,Invincible}public HealthState State=HealthState.Scuffed;}
public sealed class ChoreTarget {public GameObject gameObject;public bool isNull{get{return !gameObject;}}}
public sealed class FetchAreaChore:Chore {
    public sealed class Delivery {public Storage destination;}
    public sealed class StatesInstance {public List<Delivery> deliveries=new List<Delivery>();}
    public StatesInstance smi=new StatesInstance();public bool IsDelivering;public GameObject GetFetchTarget;
}
public sealed class ChoreDriver:KMonoBehaviour {public Chore now;public Chore GetCurrentChore(){return now;}}
public sealed class Schedulable:KMonoBehaviour {public Schedule GetSchedule(){return ScheduleManager.Instance.all[0];}}
public sealed class AssignableSlot {public string Name;public bool showInUI=true;}
public class AssignableSlotInstance {public AssignableSlot slot;public Assignable assignable;public bool IsAssigned(){return assignable;}}
public sealed class EquipmentSlotInstance:AssignableSlotInstance {}
public sealed class Equipment {public List<AssignableSlotInstance> Slots=new List<AssignableSlotInstance>();}
public sealed class Durability:KMonoBehaviour {public float GetDurability(){return .624f;}}
public sealed class SuitTank:KMonoBehaviour {public float PercentFull(){return .5f;}}
public sealed class JetSuitTank:KMonoBehaviour {public float PercentFull(){return .25f;}}
public sealed class LeadSuitTank:KMonoBehaviour {public float PercentFull(){return .75f;}}

// One of everything that inspection tells about, in the revealed part, and some of it in the fog.
public static partial class Program {
    static GameObject Loose(string id,string name,int x,int y,float kg){
        var g=Thing(id,name,x,y,Box(1,1));g.Add(new Pickupable());g.GetComponent<PrimaryElement>().Mass=kg;
        return g;
    }
    static GameObject Kept(string id,string name,GameObject by,float kg){
        var g=Loose(id,name,Grid.CellToXY(by.cell).x,Grid.CellToXY(by.cell).y,kg);
        Store(g,by);
        return g;
    }
    static void Store(GameObject g,GameObject by){
        g.GetComponent<Pickupable>().storage=by.GetComponent<Storage>();g.GetComponent<KPrefabID>().tags.Add("Stored");
        by.GetComponent<Storage>().items.Add(g);
    }
    static GameObject Of(string name){return UnityEngine.Object.World.First(g=>g.parts.OfType<KSelectable>().First().shown==name);}
    static void Things(){
        var db=Db.Get();
        // A storage bin that has more than 20 kinds, with the game's order of the stacks, and one in the fog.
        for(int i=1;i<=31;i++)Kept("Good"+i,"Good "+i,Of("Storage Bin"),i);
        var food=Kept("Meal","Meal Lice",Of("Storage Bin"),2);food.Add(new Edible{Calories=1234567});food.machines.Add(new Rottable.Instance());
        food.GetComponent<PrimaryElement>().DiseaseIdx=0;food.GetComponent<PrimaryElement>().DiseaseCount=12;
        Kept("Gone","Empty Thing",Of("Storage Bin"),0);
        Kept("Secret","Secret Good",Of("Hidden Bin"),7);
        var bin=Of("Storage Bin");
        bin.GetComponent<Deconstructable>().constructionElements=new Tag[]{"Cuprite"};bin.Add(new BuildingHP{HitPoints=60,by="Flooding"});bin.Add(new Operational{IsActive=true});bin.Add(new BuildingEnabledButton());bin.Add(new Toggleable());
        bin.Add(new Described{lines=new[]{"<b>Decor</b>: -5",""}});bin.GetComponent<KSelectable>().group=new StatusItemGroup();
        for(int i=1;i<=15;i++)bin.GetComponent<KSelectable>().group.all.Add(new StatusItemGroup.Entry{item=new StatusItem{Id="S"+i},text="Status "+i});
        // Four tiles, a user, an owner in the fog
        var bench=Build("Bench","Workbench",3,34,2,2,false,d=>{d.needs="power-in";d.BuildingComplete.Add(new LogicPorts{inputPortInfo=new[]{new LogicPorts.Port{cellOffset=new CellOffset(1,0),spriteType=LogicPortSpriteType.RibbonInput}}});});
        bench.Add(new LogicPorts{inputPortInfo=new[]{new LogicPorts.Port{cellOffset=new CellOffset(1,0),spriteType=LogicPortSpriteType.RibbonInput}}});
        bench.Add(new EnergyConsumer{WattsUsed=60,WattsNeededWhenActive=120});bench.Add(new Workable{worker=Of("Ada").Add(new Worker())});
        bench.Add(new Assignable{assignee=Components.MinionAssignablesProxy.Items[0]});bench.Add(new HighEnergyParticleStorage{Particles=12.7f});
        Build("SolidConduit","Conveyor Rail",7,34,1,1,false,d=>d.ObjectLayer=ObjectLayer.SolidConduit).Add(new KAnimGraphTileVisualizer{Connections=(UtilityConnections)3});
        var cargo=Loose("Cuprite","Copper Ore",7,34,20);cargo.GetComponent<KPrefabID>().tags.Add("StoredPrivate");Game.Instance.solidConduitFlow.cargo[cargo.cell]=cargo.GetComponent<Pickupable>();
        var ribbon=Build("LogicRibbon","Automation Ribbon",8,34,1,1,false,d=>d.ObjectLayer=ObjectLayer.LogicWire);ribbon.Add(new KAnimGraphTileVisualizer());ribbon.Add(new LogicWire{MaxBitDepth=LogicWire.BitDepth.FourBit});
        Build("WireBridgeHighWattage","Heavi-Watt Joint Plate",9,34,1,1,false,d=>{d.IsFoundation=true;d.BuildingComplete.Add(new WireUtilityNetworkLink{link1=new CellOffset(-1,0),link2=new CellOffset(1,0)});});
        // A replacement: the old tile and the order for the new one on the same cell
        Build("Tile","Tile",11,34,1,1,false,d=>{d.IsFoundation=true;d.ObjectLayer=ObjectLayer.FoundationTile;});
        var plan=Build("MetalTile","Metal Tile",11,34,1,1,true,d=>{d.IsFoundation=true;d.ObjectLayer=ObjectLayer.FoundationTile;});
        var work=plan.GetComponent<Constructable>();work.percent=.254f;work.Recipe.all=new[]{new Recipe.Ingredient{tag="Cuprite",amount=100},new Recipe.Ingredient{tag="SandStone",amount=50}};
        plan.Add(new Storage());Kept("Cuprite","Copper Ore",plan,40);plan.machines.Add(new ReachabilityMonitor.Instance{can=true});
        plan.GetComponent<KSelectable>().group=new StatusItemGroup{all={new StatusItemGroup.Entry{item=new StatusItem{Id="Anything"},text="Waiting for Copper Ore"}}};
        Of("Cot").GetComponent<KSelectable>().group=new StatusItemGroup{all={new StatusItemGroup.Entry{item=new StatusItem{Id="PendingDeconstruction"},text="Deconstruction pending"},
            new StatusItemGroup.Entry{item=new StatusItem{Id="Comfort"},text="Comfortable"}}};
        // A planted, mutated Mealwood
        var plant=Thing("BasicSingleHarvestPlant","Wild Name",13,34,Box(1,2));
        plant.Add(new OccupyArea{OccupiedCellsOffsets=Box(1,2)});plant.Add(new Growing{grown=.4567f,growing=false});plant.Add(new ReceptacleMonitor{Replanted=true});plant.Add(new Harvestable());plant.Add(new HarvestDesignatable());plant.Add(new Prioritizable());
        plant.Add(new Crop());plant.Add(new MutantPlant{more="Bountiful"});plant.Add(new WiltCondition{wilting=true,causes="Too cold\n    \u2022 <b>No water</b>"});plant.Add(new TemperatureVulnerable());
        var air=plant.Add(new PressureVulnerable());air.safe_atmospheres.Add(ElementLoader.All[SimHashes.Oxygen]);air.currentAtmoElement=ElementLoader.All[SimHashes.Oxygen];plant.Add(new IlluminationVulnerable());
        plant.machines.Add(new IrrigationMonitor.Instance{dry=true,def=new IrrigationMonitor.Def{consumedElements=new[]{new PlantElementAbsorber.ConsumeInfo{tag="Water",massConsumptionRate=1/30f}}}});
        plant.machines.Add(new FertilizationMonitor.Instance{def=new IrrigationMonitor.Def{consumedElements=new[]{new PlantElementAbsorber.ConsumeInfo{tag="SandStone",massConsumptionRate=1/60f}}}});
        plant.Add(new Vitals().Is(db.PlantAttributes.FertilizerUsageMod,.5f).Is(db.PlantAttributes.MaxRadiationThreshold,2200));
        // A tame Hatch that has everything a critter can have, on the tile of another one
        var hatch=Thing("Hatch","Bitey",15,34,Box(1,1));hatch.Add(new Pickupable());hatch.Add(new CreatureBrain{species=new Tag("HatchSpecies")});Components.Brains.Items.Add(hatch.GetComponent<CreatureBrain>());
        hatch.Add(new Vitals{health=24.6f}.Has(db.Amounts.Age,12.34f,100).Has(db.Amounts.Wildness,0,100).Has(db.Amounts.Calories,350000,700000).Has(db.Amounts.Fertility,55.5f,100).Has(db.Amounts.ScaleGrowth,30,100)
            .Has(db.Amounts.Toxicity,1,100,true).Is(db.CritterAttributes.Happiness,4));
        var effects=hatch.Add(new Effects());effects.all.Add("Ranched");
        hatch.machines.AddRange(new object[]{new WildnessMonitor.Instance(),new CritterTemperatureMonitor.Instance(),new Wool(),new MilkProductionMonitor.Instance(),new MoltDropperMonitor.Instance(),
            new FertilityMonitor.Instance{breedingChances=new List<FertilityMonitor.BreedingChance>{new FertilityMonitor.BreedingChance{egg="HatchEgg",weight=.98f},new FertilityMonitor.BreedingChance{egg="HatchHardEgg",weight=.02f}}},
            new CreatureCalorieMonitor.Instance{stomach=new CreatureCalorieMonitor.Stomach{diet=new Diet{infos=new[]{new Diet.Info{consumedTags=new HashSet<Tag>{"SandStone","Cuprite"},producedElement="Coal",producedConversionRate=.5f,caloriesPerKg=5000}}}}}});
        hatch.Add(new Butcherable());
        hatch.GetComponent<KSelectable>().group=new StatusItemGroup{all={new StatusItemGroup.Entry{item=new StatusItem(),category=new StatusItemCategory{Id="Main"},text="Sleeping"},
            new StatusItemGroup.Entry{item=new StatusItem(),text="Groomed",data=new EffectInstance{left=300,effect=new Effect{Name="Groomed",description="A Duplicant <b>brushed</b> it",duration=600,changes="+5 Happiness;+1 Fun"}}}}};
        var second=Thing("Hatch","Hatch",15,34,Box(1,1));second.Add(new Pickupable());second.Add(new CreatureBrain{species=new Tag("HatchSpecies")});Components.Brains.Items.Add(second.GetComponent<CreatureBrain>());
        // Loose things: two stacks of the same kind on one tile, an egg, food
        var ore=Loose("Cuprite","Copper Ore",17,34,300);ore.Add(new Clearable()).Mark(4);ore.GetComponent<KPrefabID>().tags.Add("Garbage");ore.machines.Add(new ReachabilityMonitor.Instance());
        Loose("Cuprite","Copper Ore",17,34,.0123456f);
        var egg=Loose("HatchEgg","Hatchling Egg",18,34,2);egg.GetComponent<KPrefabID>().tags.Add("Egg");egg.machines.Add(new IncubationMonitor.Instance());
        Loose("Secret","Hidden Good",36,34,5);
        Grid.Element[Grid.XYToCell(2,8)]=ElementLoader.All[SimHashes.Obsidian];Grid.Foundation[Grid.XYToCell(20,10)]=true;
        var space=Grid.XYToCell(2,50);Grid.Element[space]=ElementLoader.All[SimHashes.Vacuum];Grid.Mass[space]=0;Grid.DiseaseCount[Grid.XYToCell(3,50)]=500;Grid.DiseaseIdx[Grid.XYToCell(3,50)]=1;
        // Ada in full
        var ada=Of("Ada");
        ada.Add(new Vitals{stress=12.4f,health=88.8f,morale=7}.Has(db.Amounts.Calories,2345678,4000000).Has(db.Amounts.Breath,60,75).Has(db.Amounts.Bladder,33.3f,100).Has(db.Amounts.Stamina,71,100)
            .Has(db.Amounts.Temperature,310.15f,1000).Has(db.Amounts.Toxicity,2,100).Is(db.Attributes.QualityOfLife,7,new AttributeModifier{from="<b>Mess Hall</b>",text="+3"},new AttributeModifier{from="Barracks",text="+4"})
            .Is(db.Attributes.QualityOfLifeExpectation,5,new AttributeModifier{from="Hard Digging",text="+1"}).Is(db.Attributes.Digging,9,new AttributeModifier{from="Mole Hands",text="+3"}).Is(db.Attributes.Secret,666));
        foreach(var c in new KMonoBehaviour[]{new Health(),new AttributeLevels(),new Schedulable(),new Effects(),new Ill{with=new SicknessInstance{left=900,Sickness=new Sickness{Name="Food Poisoning",severity=Sickness.Severity.Major},ExposureInfo=new SicknessExposureInfo{sourceInfo="Bad food"}}},
            new Ill{with=new SicknessInstance{left=60,Sickness=new Sickness{Name="Sore Back",severity=Sickness.Severity.Minor,sicknessType=Sickness.SicknessType.Injury}}}})ada.Add(c);
        ada.Add(new Traits()).TraitList.AddRange(new[]{new Trait{Name="Mole Hands"},new Trait{Name="Loud Sleeper"}});
        db.Skills.all["Mining1"]=new Database.Skill{Id="Mining1",Name="<b>Hard Digging</b>"};db.Skills.all["Mining2"]=new Database.Skill{Id="Mining2",Name="Superhard Digging"};
        db.SkillGroups.all["Mining"]=new Database.SkillGroup{Name="Digging"};db.SkillGroups.all["Art"]=new Database.SkillGroup{Name="Decorating"};
        var resume=ada.Add(new MinionResume());resume.AptitudeBySkillGroup[new HashedString("Mining")]=1;resume.AptitudeBySkillGroup[new HashedString("Art")]=0;
        ada.Add(new ChoreDriver{now=new Chore{id=5,target=new ChoreTarget{gameObject=bench}}});
        ada.GetComponent<KSelectable>().group=new StatusItemGroup{all={new StatusItemGroup.Entry{item=new StatusItem(),text="Hungry"},new StatusItemGroup.Entry{item=new StatusItem(),category=new StatusItemCategory{Id="Main"},text="Digging"},
            new StatusItemGroup.Entry{item=new StatusItem(),text="Full Belly",data=new EffectInstance{effect=new Effect{Name="Full Belly",description="Ate well"}}}}};
        var suit=new GameObject{prefab=true};suit.Add(new KSelectable{shown="Atmo Suit"});suit.Add(new Durability());suit.Add(new SuitTank());suit.Add(new JetSuitTank());suit.Add(new LeadSuitTank());
        var shirt=new GameObject{prefab=true};shirt.Add(new KSelectable{shown="Snazzy Suit"});
        ada.GetComponent<MinionIdentity>().equipment.Slots.AddRange(new AssignableSlotInstance[]{new EquipmentSlotInstance{slot=new AssignableSlot{Name="Suit"},assignable=suit.Add(new Assignable())},
            new EquipmentSlotInstance{slot=new AssignableSlot{Name="Clothing"},assignable=shirt.Add(new Assignable())},new EquipmentSlotInstance{slot=new AssignableSlot{Name="Tool"}},
            new EquipmentSlotInstance{slot=new AssignableSlot{Name="Internal",showInUI=false},assignable=shirt.GetComponent<Assignable>()}});
    }
    static BenchRun.InspectReader inspector;
    // things adds the above, after panels. aim=<name> sends Ada there, fetch=<name> to get that for the storage bin, deliver=<name> to bring it, and move=<name>,<x>,<y>, weigh=<name>,<kg>, store=<name>, drop=<name>, fresh=<name>,<x>,<y>,<kg>, queue=<recipe>,<n>, owner=<name>
    static bool Inspected(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q=="things"){Things();return true;}
        if(q.StartsWith("inspect_")){
            inspector=inspector??new BenchRun.InspectReader(worlds,reader);
            Watch.On=true;
            string text=inspector.Read(("s|"+q).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2 || !new[]{"aim","fetch","deliver","move","weigh","store","drop","fresh","queue","owner","break","ruin"}.Contains(p[0]))return false;
        var n=p[1].Split(',');
        if(p[0]=="fresh"){Loose("Cuprite",n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),F(n[3]));return true;}
        if(p[0]=="queue"){
            var fab=Of("Refinery").GetComponent<ComplexFabricator>();var r=fab.list.First(o=>o.id==n[0]);
            fab.SetRecipeQueueCount(r,Int32.Parse(n[1]));fab.CurrentWorkingOrder=r;fab.OrderProgress=.5f;Did.All.Clear();
            return true;
        }
        var go=Of(n[0]);
        switch(p[0]){
            case "fetch":case "deliver":
                Of("Ada").GetComponent<ChoreDriver>().now=new FetchAreaChore{id=6,GetFetchTarget=go,IsDelivering=p[0]=="deliver",smi={deliveries={new FetchAreaChore.Delivery{destination=Of("Storage Bin").GetComponent<Storage>()}}}};break;
            case "aim":Of("Ada").GetComponent<ChoreDriver>().now=new Chore{id=7,target=new ChoreTarget{gameObject=go}};break;
            case "move":go.cell=Grid.XYToCell(Int32.Parse(n[1]),Int32.Parse(n[2]));go.footprint=new int[0];break;
            case "weigh":go.GetComponent<PrimaryElement>().Mass=F(n[1]);break;
            case "store":Store(go,Of("Storage Bin"));break;
            case "drop":go.GetComponent<Pickupable>().storage=null;go.GetComponent<KPrefabID>().tags.Remove("Stored");Of("Storage Bin").GetComponent<Storage>().items.Remove(go);break;
            case "owner":Of("Bed").GetComponent<Assignable>().assignee=Components.MinionAssignablesProxy.Items.First(m=>m.target==go);break;
            case "ruin":go.GetComponent<KSelectable>().group=new StatusItemGroup{all={new StatusItemGroup.Entry{item=new StatusItem()}}};break;
            case "break":go.GetComponent<BuildingHP>().by=null;go.parts.RemoveAll(c=>c is BuildingHP);go.Add(new Bad());break;
        }
        return true;
    }
}
public sealed class Bad:KMonoBehaviour,IEnergyConsumer {public float WattsUsed{get{throw new InvalidOperationException();}}public float WattsNeededWhenActive{get{return 1;}}}
