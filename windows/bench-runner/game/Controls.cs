using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Newtonsoft.Json.Linq;
using UnityEngine;

// The settings of one object: what its side screens and its menu buttons let the player set now. Every entry has the condition, the bounds and the
// options of the native control, and uses the same setter. contract.ps1 checks those in the installed game, and also that every side screen of the
// game is here, in Actions.cs, which has the buttons that do something once, or in the lists of the others.
//
// The setter of accepted follows configure in oni-ai-colony-agent (mod/Source/Api/ApiPlayTools.cs at 783f83e6ab45e87d6d46d70d00e4c47b3b5dbfd0):
// the given set replaces the accepted one through UpdateFilters. Copyright (c) 2026 ONI AI Colony Agent contributors, MIT License. The full notice is
// in THIRD_PARTY_NOTICES.md beside this file.
namespace BenchRun {
    internal sealed partial class Controls {
        public readonly List<Setting> All=new List<Setting>();
        public readonly List<string> Faults=new List<string>();     // for the operator: groups that could not be read
        public readonly List<Action<Dictionary<string,object>>> Checks=new List<Action<Dictionary<string,object>>>();       // of all given values together
        readonly GameObject go;
        readonly JObject wanted;
        const double Zero=273.15;                                   // the game counts in kelvin

        public Controls(GameObject target,JObject request){
            go=target;wanted=request;
            // Also the order in which settings are applied.
            Read(Names,Storages,Filters,Deliveries,Thresholds,Sensors,Signals,Switches,Sliders,Flows,Radbolts,Doors,Access,Owners,Suits,Recipes,
                Receptacles,Choices,Targets,Flights,Crews,Restrictions,Menu,Looks);
        }
        void Read(params System.Action[] groups){
            foreach(var group in groups){
                int had=All.Count,checks=Checks.Count;
                try{group();}
                catch(Exception e){
                    All.RemoveRange(had,All.Count-had);Checks.RemoveRange(checks,Checks.Count-checks);
                    Fault(group.Method.Name,e);
                }
            }
        }
        public void Fault(string where,Exception e){Faults.Add(where+": "+Cause(e));}
        // Press wraps what a button throws.
        public static string Cause(Exception e){return (e is TargetInvocationException?e.InnerException??e:e).GetType().Name;}

        // ---- tools
        T Part<T>() where T:class {
            var c=go.GetComponent<T>();
            return c is UnityEngine.Object && !(c as UnityEngine.Object)?null:c;
        }
        T Either<T>() where T:class {return Part<T>()??go.GetSMI<T>();}
        WorldContainer World{get{return go.GetMyWorld();}}
        const BindingFlags Own=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly;
        // The button of a menu. T declares the method, contract.ps1 reads these names here.
        internal static object Press<T>(T o,string method,params object[] with){
            var m=typeof(T).GetMethod(method,Own);
            if(m==null)throw new MissingMethodException(typeof(T).Name,method);
            return m.Invoke(o,with);
        }
        internal static object Peek<T>(T o,string field){
            var f=typeof(T).GetField(field,Own);
            if(f==null)throw new MissingFieldException(typeof(T).Name,field);
            return f.GetValue(o);
        }
        // The errand of one switch of a building. Each has its own.
        static Chore Toggling(Toggleable switches,int index){return ((List<KeyValuePair<IToggleHandler,Chore>>)Peek<Toggleable>(switches,"targets"))[index].Value;}
        static double D(float v){return Math.Abs(v)<1e20f?(double)(decimal)v:v;}       // 0.1 stays 0.1
        static string Clean(string s){return MapReader.Clean(s);}
        static string Called(Tag t){return MapReader.Called(t);}
        static string Called(GameObject o){return MapReader.Label(o.GetProperName());}
        static bool Known(Tag t){return DiscoveredResources.Instance.IsDiscovered(t);}

        Setting Add(string name,string kind,Func<object> get,Action<object> set,string note=null){
            var s=new Setting{Name=name,Kind=kind,Get=get,Set=set,Note=note,Owner=go};
            All.Add(s);
            return s;
        }
        Setting Flag(string name,Func<bool> get,Action<bool> set,string note=null){return Add(name,"boolean",()=>get(),v=>set((bool)v),note);}
        Setting Number(string name,string unit,double min,double max,bool whole,Func<double> get,Action<double> set,string note=null){
            var s=Add(name,whole?"integer":"number",()=>Setting.Tidy(Math.Round(get(),3)),v=>set((double)v),note);
            s.Unit=unit;s.Min=min;s.Max=max;
            return s;
        }
        Setting Words(string name,int most,Func<string> get,Action<string> set,string note=null){
            var s=Add(name,"text",()=>get(),v=>set((string)v),note);
            s.Longest=most;
            return s;
        }
        // A few positions that are always the same.
        Setting Lever<T>(string name,string[] names,T[] values,Func<T> get,Action<T> set,string note=null){
            var options=names.Select((n,i)=>new Option{Name=n,Value=values[i]}).ToList();
            var s=Add(name,"choice",()=>{int i=Array.IndexOf(values,get());return i<0?null:names[i];},v=>set((T)((Option)v).Value),note);
            s.Options=()=>options;s.Fixed=true;
            return s;
        }
        Setting Pick(string name,Func<List<Option>> options,Func<object> get,Action<Option> set,bool clear,string note=null){
            var s=Add(name,"choice",get,v=>set((Option)v),note);
            s.Options=options;s.Clear=clear;
            return s;
        }
        // The given options replace the chosen ones.
        Setting Several(string name,Func<List<Option>> options,Func<object> get,Action<List<Option>> set,string note=null){
            var s=Add(name,"list",get,v=>set((List<Option>)v),note);
            s.Options=options;
            return s;
        }
        // Only the given options change.
        Setting Table(string name,Func<List<Option>> options,Setting each,Action<Option,object> set,string note=null){
            var s=Add(name,"map",null,v=>{foreach(var e in (Dictionary<Option,object>)v)set(e.Key,e.Value);},note);
            s.Options=options;s.Each=each;
            return s;
        }

        // Names that differ, in the order of the alphabet. Things with the same name are told apart by a number that each keeps for the run, never by the game's
        // own ID. shown: id is something that the player sees, such as a place on the star map, and stands there instead of the number.
        static readonly Dictionary<string,List<string>> twins=new Dictionary<string,List<string>>(StringComparer.OrdinalIgnoreCase);
        static int Number(string name,string id){
            List<string> known;
            if(!twins.TryGetValue(name,out known))twins.Add(name,known=new List<string>());
            if(!known.Contains(id))known.Add(id);
            return known.IndexOf(id)+1;
        }
        static List<Option> Named<T>(IEnumerable<T> all,Func<T,string> name,Func<T,string> id,Action<Option,T> more=null,bool shown=false){
            return all.GroupBy(v=>MapReader.Label(name(v)),StringComparer.OrdinalIgnoreCase).SelectMany(g=>g.OrderBy(id,StringComparer.Ordinal).Select(v=>{
                var o=new Option{Name=g.Skip(1).Any()?g.Key+" ("+(shown?id(v):Number(g.Key,id(v)).ToString())+")":g.Key,Value=v};
                if(more!=null)more(o,v);
                return o;
            })).OrderBy(o=>o.Name,StringComparer.OrdinalIgnoreCase).ToList();
        }
        // The name under which one of them can be chosen.
        static string NameOf<T>(IEnumerable<Option> all,Func<T,bool> right){return all.Where(o=>right((T)o.Value)).Select(o=>o.Name).FirstOrDefault();}
        static List<Option> Tags(IEnumerable<Tag> all){return Named(all.Distinct(),Called,t=>t.Name);}
        static string[] Told(IEnumerable<Tag> chosen){return chosen.Select(t=>Called(t)).OrderBy(n=>n,StringComparer.OrdinalIgnoreCase).ToArray();}
        static object Told(Tag chosen){return chosen.IsValid && chosen!=GameTags.Void?Called(chosen):null;}
        static Option Thing(Component c){return Thing(c.gameObject,c);}
        static Option Thing(GameObject o,object value){return new Option{Name=Called(o),Key=MapReader.Key(o),Value=value};}
        static object Told(Component c){return c?Option.Mark+MapReader.Key(c.gameObject):null;}
        static IEnumerable<Tag> Discovered(IEnumerable<Tag> categories){
            return (categories??new Tag[0]).Where(Known).SelectMany(t=>DiscoveredResources.Instance.GetDiscoveredResourcesFromTag(t)).Distinct();
        }
        static IEnumerable<MinionAssignablesProxy> People(){
            return Components.MinionAssignablesProxy.Items.Where(p=>p && p.GetTargetGameObject() && !p.GetTargetGameObject().HasTag(GameTags.Dead) && !p.HasTag(GameTags.Dead));
        }
        static List<Option> Persons(){return People().Select(p=>Thing(p.GetTargetGameObject(),p)).ToList();}
        static object Person(MinionAssignablesProxy p){return Option.Mark+MapReader.Key(p.GetTargetGameObject());}

        // ---- names
        void Names(){
            var named=Part<UserNameable>();
            var command=Part<CommandModule>();
            var door=Part<ClustercraftExteriorDoor>();
            const int most=64;
            if(named)Words("name",most,()=>Clean(go.GetProperName()),named.SetName);
            else if(command && !DlcManager.IsExpansion1Active()){
                var craft=SpacecraftManager.instance.GetSpacecraftFromLaunchConditionManager(go.GetComponent<LaunchConditionManager>());
                if(craft!=null)Words("name",most,()=>Clean(craft.GetRocketName()),craft.SetRocketName,"Name of the rocket.");
            }else if(door && door.GetTargetWorld()){
                var rocket=door.GetTargetWorld().GetComponent<UserNameable>();
                if(rocket)Words("name",most,()=>Called(rocket.gameObject),rocket.SetName,"Name of the rocket.");
            }
        }

        // ---- storage
        void Storages(){
            var tree=Part<TreeFilterable>();
            var flat=Part<FlatTagFilterable>();
            var storage=Part<Storage>();
            var tile=go.GetSMI<StorageTile.Instance>();
            if(tree && !flat && tree.showUserMenu && (!storage || storage.showInUI) && tile==null && tree.GetFilterStorage()){
                var bin=tree.GetFilterStorage();
                Several("accepted",()=>Tags(Discovered(bin.storageFilters).Where(t=>!tree.ForbiddenTags.Contains(t))),()=>Told(tree.AcceptedTags),
                    chosen=>tree.UpdateFilters(new HashSet<Tag>(chosen.Select(o=>(Tag)o.Value))),
                    "The list replaces everything that was accepted. [] accepts nothing."+(tree.dropIncorrectOnFilterChange?" Stored items that are no longer accepted are dropped.":""));
                if(bin.allowSettingOnlyFetchMarkedItems)Flag("sweep_only",bin.GetOnlyFetchMarkedItems,bin.SetOnlyFetchMarkedItems,"Only store items that are marked for sweeping.");
                var food=bin.GetComponent<FoodStorage>();
                if(food)Flag("spiced_only",()=>food.SpicedFoodOnly,v=>food.SpicedFoodOnly=v);
            }
            if(flat && flat.currentlyUserAssignable)
                Several("accepted",()=>Tags(flat.tagOptions.Where(t=>!flat.displayOnlyDiscoveredTags || Known(t))),()=>Told(flat.selectedTags),chosen=>{
                    foreach(var t in flat.tagOptions.ToArray())flat.SelectTag(t,chosen.Any(o=>(Tag)o.Value==t));
                },"The list replaces everything that was accepted.");
            if(tile!=null)
                Pick("stored_item",()=>Tags(Discovered(go.GetComponent<Storage>().storageFilters)),()=>Told(tile.TargetTag),o=>tile.SetTargetItem(o==null?StorageTile.INVALID_TAG:(Tag)o.Value),true,
                    "The one item to store. null for none. A duplicant changes it.").Later(()=>tile.IsPendingChange,()=>Told((Tag)Press<StorageTile.Instance>(tile,"GetTreeFilterableCurrentTag")),
                        ()=>"item "+tile.TargetTag.Name,()=>tile.SetTargetItem((Tag)Press<StorageTile.Instance>(tile,"GetTreeFilterableCurrentTag")));
            var limit=Either<IUserControlledCapacity>();
            if(limit!=null && limit.ControlEnabled()){
                string unit=Clean((string)limit.CapacityUnits);
                bool mass=unit==Clean((string)GameUtil.GetCurrentMassUnit(false));
                Number(mass?"capacity_kg":"capacity",mass?"kg":unit.ToLowerInvariant(),D(limit.MinCapacity),D(limit.MaxCapacity),limit.WholeValues,()=>D(limit.UserMaxCapacity),v=>limit.UserMaxCapacity=(float)v,
                    "The storage limit that the player sets.");
            }
        }
        void Filters(){
            var filter=Part<Filterable>();
            if(filter && (Part<ConduitElementSensor>() || Part<LogicElementSensor>() || Part<ElementFilter>() || Part<RocketConduitStorageAccess>() || Part<DevPump>()))
                Pick("filter",()=>Tags(filter.GetTagOptions().Values.SelectMany(t=>t).Where(t=>t!=GameTags.Void)),()=>Told(filter.SelectedTag),o=>filter.SelectedTag=o==null?GameTags.Void:(Tag)o.Value,true,
                    "The one material to filter or sense. null for none.");
            var few=Part<FewOptionSideScreen.IFewOptionSideScreen>();
            if(few!=null){
                string kind=few.GetType().Name;
                Func<FewOptionSideScreen.IFewOptionSideScreen.Option,string> name=o=>Clean(o.labelText)==""?Called(o.tag):Clean(o.labelText);
                Func<List<Option>> offered=()=>Named(few.GetOptions(),name,o=>o.tag.Name);
                Pick(kind=="IceMachine"?"product":kind=="WaterCooler"?"beverage":kind=="DehydratedManager"?"food":"option",offered,
                    ()=>NameOf<FewOptionSideScreen.IFewOptionSideScreen.Option>(offered(),o=>o.tag==few.GetSelectedOption()),o=>few.OnOptionSelected((FewOptionSideScreen.IFewOptionSideScreen.Option)o.Value),false);
            }
        }
        void Deliveries(){
            var automatic=Part<Automatable>();
            if(automatic)Flag("allow_manual_use",()=>!automatic.GetAutomationOnly(),v=>automatic.SetAutomationOnly(!v),"false: only automation may load and unload it.");
            var delivery=go.GetComponents<ManualDeliveryKG>().FirstOrDefault(d=>d.allowPause);
            if(delivery)Flag("manual_delivery",()=>!delivery.IsPaused,v=>{if(v==delivery.IsPaused)Press<ManualDeliveryKG>(delivery,v?"OnResume":"OnPause");},"Duplicants may deliver materials to it.");
            var emptier=Part<BottleEmptier>();
            if(emptier)Flag("pump_delivery",()=>emptier.allowManualPumpingStationFetching,v=>{if(v!=emptier.allowManualPumpingStationFetching)Press<BottleEmptier>(emptier,"OnChangeAllowManualPumpingStationFetching");},
                "Duplicants may fill bottles for it at pumps.");
            var tube=Part<TravelTubeEntrance>();
            if(tube)Flag("use_wax",()=>(bool)Peek<TravelTubeEntrance>(tube,"deliverAndUseWax"),tube.SetWaxUse);
        }

        // ---- automation
        void Thresholds(){
            var t=Part<IThresholdSwitch>();
            if(t!=null){
                string kind=t.GetType().Name;
                bool heat=kind.Contains("Temperature");
                string unit=heat?"\u00B0C":kind.Contains("Disease")?"germs":kind.Contains("Critter")?"critters":kind.Contains("HEP")?"radbolts":kind.Contains("Light")?"lux":
                    kind.Contains("Radiation")?"rads":kind.Contains("Wattage")?"W":"kg";
                double zero=heat?Zero:0;
                Number("threshold",unit,Math.Round(D(t.RangeMin)-zero,3),Math.Round(D(t.RangeMax)-zero,3),unit=="germs" || unit=="critters" || unit=="radbolts",
                    ()=>D(t.Threshold)-zero,v=>t.Threshold=(float)(v+zero));
                Lever("activate",new[]{"above","below"},new[]{true,false},()=>t.ActivateAboveThreshold,v=>t.ActivateAboveThreshold=v,"Send a green signal above or below the threshold.");
            }
            var range=Part<IActivationRangeTarget>();
            if(range!=null){
                double min=D(range.MinValue),max=D(range.MaxValue);
                var high=Number("high_threshold","%",min,max,range.UseWholeNumbers,()=>D(range.ActivateValue),v=>range.ActivateValue=(float)v,Clean(range.ActivateSliderLabelText)+". Not below low_threshold.");
                var low=Number("low_threshold","%",min,max,range.UseWholeNumbers,()=>D(range.DeactivateValue),v=>range.DeactivateValue=(float)v,Clean(range.DeactivateSliderLabelText)+". Not above high_threshold.");
                Checks.Add(given=>{
                    object v;
                    double up=given.TryGetValue(high.Name,out v)?(double)v:D(range.ActivateValue),down=given.TryGetValue(low.Name,out v)?(double)v:D(range.DeactivateValue);
                    if(up<down)throw new Refusal("conflicting_settings",given.ContainsKey(low.Name)?low.Name:high.Name,"low_threshold would be above high_threshold.")
                        .With("low_threshold",Setting.Tidy(down)).With("high_threshold",Setting.Tidy(up));
                    // The range must not be upside down between the two setters either.
                    if(up<D(range.DeactivateValue)){All.Remove(low);All.Insert(All.IndexOf(high),low);}
                });
            }
        }
        void Sensors(){
            var critters=Part<LogicCritterCountSensor>();
            if(critters){
                Flag("count_critters",()=>critters.countCritters,v=>critters.countCritters=v);
                Flag("count_eggs",()=>critters.countEggs,v=>critters.countEggs=v);
            }
            var timer=Part<LogicTimerSensor>();
            if(timer){
                // The unit that holds after this request decides the limits, as the button of the panel does.
                var asked=wanted["duration_unit"];
                bool cycles=asked!=null && asked.Type==JTokenType.String?(string)asked=="cycles":timer.displayCyclesMode;
                double unit=cycles?600:1,most=cycles?10:600;
                string name=cycles?"cycles":"s";
                Lever("duration_unit",new[]{"seconds","cycles"},new[]{false,true},()=>timer.displayCyclesMode,v=>timer.displayCyclesMode=v,
                    "The unit and the limit of both durations: 600 seconds or 10 cycles. A cycle has 600 seconds.");
                System.Action settle=()=>{if(timer.onDuration+timer.offDuration==0)timer.timeElapsedInCurrentState=0;};
                Number("green_duration",name,0,most,false,()=>D(timer.onDuration)/unit,v=>{timer.onDuration=(float)(v*unit);settle();}).Digits=cycles?2:1;
                Number("red_duration",name,0,most,false,()=>D(timer.offDuration)/unit,v=>{timer.offDuration=(float)(v*unit);settle();}).Digits=cycles?2:1;
                Checks.Add(given=>{
                    if(!given.ContainsKey("duration_unit"))return;
                    foreach(var d in new[]{"green_duration","red_duration"})
                        if(!given.ContainsKey(d) && (d=="green_duration"?timer.onDuration:timer.offDuration)>most*unit+.001)
                            throw new Refusal("conflicting_settings","duration_unit",d+" is above the limit of this unit. Set it in the same request.").With("max",Setting.Tidy(most)).With("unit",name);
                });
            }
            var day=Part<LogicTimeOfDaySensor>();
            if(day){
                Number("start_percent","% of a cycle",0,100,false,()=>D(day.startTime)*100,v=>day.startTime=(float)(v/100),"When the green signal starts.");
                Number("duration_percent","% of a cycle",0,100,false,()=>D(day.duration)*100,v=>day.duration=(float)(v/100),"How long the green signal lasts.");
            }
            var counter=Part<LogicCounter>();
            if(counter){
                System.Action settle=()=>{counter.SetCounterState();counter.UpdateLogicCircuit();counter.UpdateVisualState(true);counter.UpdateMeter();};
                Number("count","signals",1,10,true,()=>counter.maxCount,v=>{
                    counter.maxCount=(int)v;
                    if(counter.currentCount>counter.maxCount)counter.currentCount=counter.maxCount;
                    settle();
                },"Green signals until it sends its own.");
                Flag("advanced_mode",()=>counter.advancedMode,v=>{counter.advancedMode=v;settle();},"Send a short pulse at every full count instead of a steady signal.");
            }
            var place=Part<LogicClusterLocationSensor>();
            if(place){
                Flag("active_in_space",()=>place.ActiveInSpace,place.SetSpaceEnabled);
                Func<List<Option>> worlds=()=>Named(ClusterManager.Instance.WorldContainers.Where(w=>w.IsDiscovered && !w.IsModuleInterior),w=>Called(w.gameObject),w=>w.id.ToString());
                Func<Option,AxialI> at=o=>((WorldContainer)o.Value).GetMyWorldLocation();
                Several("active_at",worlds,()=>worlds().Where(o=>place.CheckLocationSelected(at(o))).Select(o=>o.Name).ToArray(),chosen=>{
                    foreach(var o in worlds())place.SetLocationEnabled(at(o),chosen.Any(c=>c.Name==o.Name));
                },"Planetoids at which it sends a green signal. The list replaces the chosen ones.");
            }
        }
        void Signals(){
            var bits=Part<ILogicRibbonBitSelector>();
            if(bits!=null)Number("bit",null,1,bits.GetBitDepth(),true,()=>bits.GetBitSelection()+1,v=>{bits.SetBitSelection((int)v-1);bits.UpdateVisuals();},"The wire of the ribbon.");
            var receiver=Part<LogicBroadcastReceiver>();
            if(receiver)Pick("channel",()=>Components.LogicBroadcasters.Items.Where(b=>b).Select(b=>{
                var o=Thing(b);
                o.More=new Dictionary<string,object>{{"in_range",LogicBroadcastReceiver.CheckRange(go,b.gameObject)}};
                return o;
            }).ToList(),()=>Told(receiver.GetChannel()),o=>receiver.SetChannel((LogicBroadcaster)o.Value),false,"The broadcaster to listen to.");
            var alarm=Part<LogicAlarm>();
            if(alarm){
                Words("notification_name",64,()=>alarm.notificationName,v=>{alarm.notificationName=v;alarm.UpdateNotification(true);});
                Words("notification_text",256,()=>alarm.notificationTooltip,v=>{alarm.notificationTooltip=v;alarm.UpdateNotification(true);});
                Lever("notification_type",new[]{"bad","neutral","threatening"},new[]{NotificationType.Bad,NotificationType.Neutral,NotificationType.DuplicantThreatening},
                    ()=>alarm.notificationType,v=>{alarm.notificationType=v;alarm.UpdateNotification(true);});
                // NotifierWatch.cs sees when it triggers and keeps the game's own camera out of it.
                Flag("pause",()=>alarm.pauseOnNotify,v=>{alarm.pauseOnNotify=v;alarm.UpdateNotification(true);},"Stop the game when it triggers. `wait` cannot go on after such a stop: the run ends.");
                Flag("zoom",()=>alarm.zoomOnNotify,v=>{alarm.zoomOnNotify=v;alarm.UpdateNotification(true);},"Move the map view to this building when it triggers. `wait` does not do that yet.");
            }
        }
        void Switches(){
            var hand=Part<IPlayerControlledToggle>();
            var any=Part<Switch>();
            var wired=Part<OperationalControlledSwitch>();
            if(hand!=null){
                var s=Flag("switched_on",()=>hand.ToggledOn()!=hand.ToggleRequested,v=>hand.ToggleRequested=hand.ToggledOn()!=v,"It switches as soon as time runs. No duplicant is needed.");
                s.Later(()=>hand.ToggleRequested,()=>hand.ToggledOn(),()=>"asked",()=>hand.ToggleRequested=false);s.Unaided=true;
                if(wired && wired.IsLogicWired())s.Blocked="Automation controls this switch.";
            }else if(any && any.manuallyControlled){
                Func<bool> queued=()=>((Toggleable)Peek<Switch>(any,"openSwitch")).IsToggleQueued((int)Peek<Switch>(any,"openToggleIndex"));
                Flag("switched_on",()=>any.IsSwitchedOn!=queued(),v=>{if(v!=(any.IsSwitchedOn!=queued()))Press<Switch>(any,"OnMinionToggle");},"A duplicant switches it.").Later(queued,()=>any.IsSwitchedOn,
                    ()=>Toggling((Toggleable)Peek<Switch>(any,"openSwitch"),(int)Peek<Switch>(any,"openToggleIndex")),()=>Press<Switch>(any,"OnMinionToggle"));
            }
        }

        // ---- sliders
        static readonly Dictionary<string,string[]> sliders=new Dictionary<string,string[]>{
            {"ManualGenerator",new[]{"refill_percent","%","Duplicants run it when the batteries fall below this charge."}},
            {"EnergyGenerator",new[]{"refill_percent","%","Duplicants deliver fuel when the batteries fall below this charge."}},
            {"OilWellCap",new[]{"depressurize_percent","%","Duplicants release the pressure above this level."}},
            {"Clinic",new[]{"severity_percent","%","Only duplicants with a health problem at least this severe are treated."}},
            {"SpaceHeater",new[]{"power_watts","W",null}},
            {"HighEnergyParticleSpawner",new[]{"radbolt_threshold","radbolts",null}},{"HEPBattery+Instance",new[]{"radbolt_threshold","radbolts",null}},
            {"LogicGateBuffer",new[]{"delay_seconds","s",null}},{"LogicGateFilter",new[]{"delay_seconds","s",null}}};
        static readonly string[] sliderless={"HydrogenGenerator","MethaneGenerator","PetroleumGenerator","DevGenerator"};
        void Sliders(){
            var s=Either<ISingleSliderControl>();
            var id=go.GetComponent<KPrefabID>();
            if(s!=null && !sliderless.Contains(id.PrefabID().Name) && !id.HasTag(GameTags.DeadReactor) && s.GetSliderMin(0)!=s.GetSliderMax(0)){
                string[] known;
                if(!sliders.TryGetValue(s.GetType().FullName,out known))known=new[]{"slider",Clean(s.SliderUnits),null};
                int digits=s.SliderDecimalPlaces(0);
                Number(known[0],known[1],D(s.GetSliderMin(0)),D(s.GetSliderMax(0)),digits==0,()=>D(s.GetSliderValue(0)),v=>s.SetSliderValue((float)v,0),known[2]).Digits=digits;
            }
            var turbo=Either<ITurboModeControl>();
            if(turbo!=null && turbo.IsTurboModeAvailable)Flag("turbo_mode",()=>turbo.IsTurboModeActive,turbo.SetTurboModeActive);
        }
        void Flows(){
            var valve=Part<Valve>();
            if(valve)Number("flow_rate","g/s",0,D(valve.MaxFlow)*1000,true,()=>D(valve.QueuedMaxFlow>=0?valve.QueuedMaxFlow:valve.DesiredFlow)*1000,v=>valve.ChangeFlow((float)(v/1000)),"A duplicant turns the valve.")
                .Later(()=>valve.QueuedMaxFlow>=0,()=>Setting.Tidy(Math.Round(D(valve.GetComponent<ValveBase>().CurrentFlow)*1000,3)),()=>Peek<Valve>(valve,"chore"),()=>valve.ChangeFlow(valve.GetComponent<ValveBase>().CurrentFlow));
            var limit=Part<LimitValve>();
            if(limit)Number("limit",limit.displayUnitsInsteadOfMass?"units":"kg",0,D(limit.maxLimitKg),limit.displayUnitsInsteadOfMass,()=>D(limit.Limit),v=>limit.Limit=(float)v,"The valve closes after this amount.");
        }
        void Radbolts(){
            var aim=Part<IHighEnergyParticleDirection>();
            var turn=aim as HighEnergyParticleRedirector;
            if(aim!=null && (turn==null || turn.directionControllable) && !(aim is HEPBridgeTileVisualizer)){
                var names=new[]{"up","up_left","left","down_left","down","down_right","right","up_right"};
                Lever("radbolt_direction",names,names.Select((n,i)=>EightDirectionUtil.AngleToDirection(i*45)).ToArray(),()=>aim.Direction,v=>aim.Direction=v);
            }
            var gun=Part<RailGun>();
            if(gun)Number("launch_mass_kg","kg",D(gun.MinLaunchMass),D(gun.MaxLaunchMass),false,()=>D(gun.launchMass),v=>{gun.launchMass=(float)v;gun.Trigger(161772031,null);},"Payload mass that starts a launch.");
        }

        // ---- doors, access, owners
        void Doors(){
            var door=Part<Door>();
            if(!door || door.isSealed || go.HasTag("POIDoorInternal".ToTag()))return;
            var names=new List<string>{"open","auto","locked"};
            var states=new List<Door.ControlState>{Door.ControlState.Opened,Door.ControlState.Auto,Door.ControlState.Locked};
            if(!door.allowAutoControl){names.RemoveAt(1);states.RemoveAt(1);}
            // Asking for the state that is already asked for would take the request back.
            Lever("door_state",names.ToArray(),states.ToArray(),()=>door.RequestedState,v=>{if(door.RequestedState!=v)door.QueueStateChange(v);},"A duplicant changes the door.")
                .Later(()=>door.RequestedState!=door.CurrentState,()=>{int i=states.IndexOf(door.CurrentState);return i<0?null:names[i];},()=>Peek<Door>(door,"changeStateChore"),()=>door.QueueStateChange(door.CurrentState));
        }
        void Access(){
            var access=Part<AccessControl>();
            if(!access || !access.controlEnabled)return;
            var turn=Part<Rotatable>();
            bool lying=turn && turn.GetOrientation()!=Orientation.Neutral;
            var names=new[]{"both",lying?"up":"left",lying?"down":"right","neither"};
            var values=new[]{AccessControl.Permission.Both,AccessControl.Permission.GoLeft,AccessControl.Permission.GoRight,AccessControl.Permission.Neither};
            Func<string[],Setting> ways=more=>{
                var all=names.Select((n,i)=>new Option{Name=n,Value=values[i]}).Concat(more.Select(n=>new Option{Name=n})).ToList();
                return new Setting{Kind="choice",Fixed=true,Options=()=>all};
            };
            bool bionic=Game.IsDlcActiveForCurrentSave("DLC3_ID");
            var groups=new List<Option>{new Option{Name="duplicants",Value=GameTags.Minions.Models.Standard}};
            if(bionic)groups.Add(new Option{Name="bionic_duplicants",Value=GameTags.Minions.Models.Bionic});
            groups.Add(new Option{Name="robots",Value=GameTags.Robot});
            var usual=Table("default_access",()=>groups,ways(new string[0]),(who,v)=>access.SetDefaultPermission((Tag)who.Value,(AccessControl.Permission)((Option)v).Value),
                "Which way a group may pass. Groups that are not given stay as they are.");
            usual.Fixed=true;
            Func<AccessControl.Permission,string> told=p=>names[Array.IndexOf(values,p)];
            usual.Now=()=>groups.ToDictionary(g=>g.Name,g=>(object)told(access.GetDefaultPermission((Tag)g.Value)));
            Func<List<Option>> everybody=()=>{
                var robots=new List<Tag>();
                if(bionic)robots.Add(GameTags.Robots.Models.FetchDrone);
                if(Game.IsDlcActiveForCurrentSave("EXPANSION1_ID"))robots.Add(GameTags.Robots.Models.ScoutRover);
                robots.Add(GameTags.Robots.Models.MorbRover);
                return Persons().Concat(Tags(robots)).ToList();
            };
            Table("access",everybody,ways(new[]{"default"}),(who,v)=>{
                var way=((Option)v).Value;
                var person=who.Value as MinionAssignablesProxy;
                if(person){
                    if(way==null)access.ClearPermission(person);
                    else access.SetPermission(person,(AccessControl.Permission)way);
                }else{
                    access.ClearPermission((Tag)who.Value,GameTags.Robot);
                    if(way!=null)access.SetPermission((Tag)who.Value,(AccessControl.Permission)way);
                }
            },"Exceptions, by duplicant ID or name of a robot. \"default\" removes one. Those that are not given stay as they are.").Now=()=>everybody().Select(o=>{
                var person=o.Value as MinionAssignablesProxy;
                bool plain=person?access.IsDefaultPermission(person):access.IsDefaultPermission((Tag)o.Value);
                return new{o.Told,way=plain?null:told(person?access.GetSetPermission(person):access.GetSetPermission((Tag)o.Value))};
            }).Where(o=>o.way!=null).ToDictionary(o=>o.Told,o=>(object)o.way);
        }
        void Owners(){
            var bed=Part<Assignable>();
            if(!bed || !bed.CanBeAssigned || Part<AssignmentGroupController>())return;
            Pick("owner",()=>{
                var all=new List<Option>();
                var room=Part<Equippable>() || go.HasTag(GameTags.NotRoomAssignable)?null:Game.Instance.roomProber.GetRoomOfGameObject(go);
                if(room!=null && room.roomType.primary_constraint!=null && !room.roomType.primary_constraint.building_criteria(go.GetComponent<KPrefabID>()))all.Add(new Option{Name="room",Value=room});
                if(bed.canBePublic)all.Add(new Option{Name="public",Value=Game.Instance.assignmentManager.assignment_groups["public"]});
                foreach(var o in Persons()){o.Blocked=!bed.CanAssignTo((MinionAssignablesProxy)o.Value);all.Add(o);}
                return all;
            },()=>{
                var who=bed.assignee as MinionAssignablesProxy;
                var group=bed.assignee as AssignmentGroup;
                return bed.assignee==null?null:who?Person(who):bed.assignee is Room?"room":group!=null && group.id=="public"?"public":Clean(bed.assignee.GetProperName());
            },o=>{
                bed.Unassign();
                if(o!=null)bed.Assign((IAssignableIdentity)o.Value);
            },true,"A duplicant ID, or \"public\" or \"room\" where listed. null for nobody"+(bed.canBePublic?", which makes it public.":"."));
        }
        void Suits(){
            var locker=Part<SuitLocker>();
            if(locker){
                Func<bool> waiting=()=>locker.smi.sm.isWaitingForSuit.Get(locker.smi);
                var s=Flag("request_suit",waiting,v=>{if(v)locker.ConfigRequestSuit();else locker.ConfigNoSuit();},"true asks duplicants for a suit. false keeps the dock empty.");
                s.Later(waiting,()=>false,()=>"suit "+Identity.Of(locker),locker.ConfigNoSuit);
                if(locker.GetStoredOutfit())s.Blocked="A suit is stored here.";
            }
            var marker=Part<SuitMarker>();
            if(marker)Flag("only_with_free_dock",()=>(bool)Peek<SuitMarker>(marker,"OnlyTraverseIfUnequipAvailable"),v=>{
                if(v)Press<SuitMarker>(marker,"OnEnableTraverseIfUnequipAvailable");else Press<SuitMarker>(marker,"OnDisableTraverseIfUnequipAvailable");
            },"Duplicants in suits may only pass if a dock is free.");
        }

        // ---- production
        void Recipes(){
            var fab=Part<ComplexFabricator>();
            if(fab && fab.enabled){
                var all=fab.GetRecipes();
                Func<ComplexRecipe,string> made=r=>Clean(r.GetUIName(false));
                Func<ComplexRecipe,bool> found=r=>r.ingredients.All(i=>Known(i.material)),open=r=>!r.RequiresTechUnlock() || r.IsRequiredTechOrPOIUnlocked();
                // As ComplexFabricatorSideScreen.Initialize decides about a row, which has one recipe for each material.
                Func<ComplexRecipe[],bool> row=g=>{
                    var first=g[0];
                    if(first.RequiresTechUnlock())return (open(first) || Db.Get().Techs.Get(first.requiredTech).ArePrerequisitesComplete()) && (!first.RequiresAllIngredientsDiscovered || g.Any(found));
                    return g.Any(r=>fab.GetRecipeQueueCount(r)>0) || (first.RequiresAllIngredientsDiscovered?g.Any(found):g.Any(r=>r.ingredients.Any(i=>Known(i.material))));
                };
                // A name must not change when another recipe is discovered, so it has the materials wherever several recipes share a name.
                var often=new HashSet<string>(all.GroupBy(made).Where(g=>g.Skip(1).Any()).Select(g=>g.Key));
                Func<ComplexRecipe,string> name=r=>often.Contains(made(r))?made(r)+" ("+String.Join(", ",r.ingredients.Select(i=>Called(i.material)).ToArray())+")":made(r);
                Func<ComplexRecipe.RecipeElement,string> part=i=>Clean(GameUtil.GetFormattedByTag(i.material,i.amount,GameUtil.TimeSlice.None))+" "+Called(i.material);
                Table("recipes",()=>Named(all.GroupBy(r=>r.recipeCategoryID).Select(g=>g.ToArray()).Where(row).SelectMany(g=>g).Where(found),name,r=>r.id,(o,r)=>{
                    o.Blocked=!open(r);
                    o.More=new Dictionary<string,object>{{"ingredients",r.ingredients.Select(part).ToArray()},{"products",r.results.Select(part).ToArray()},{"seconds",Setting.Tidy(D(r.time))}};
                    if(r.consumedHEP>0)o.More["radbolts_used"]=r.consumedHEP;
                    if(r.producedHEP>0)o.More["radbolts_made"]=r.producedHEP;
                }),new Setting{Kind="integer",Min=0,Max=ComplexFabricator.MAX_QUEUE_SIZE,Word="forever"},
                    (o,v)=>fab.SetRecipeQueueCount((ComplexRecipe)o.Value,v is string?ComplexFabricator.QUEUE_INFINITE:(int)(double)v),
                    "Orders in the queue, by recipe. 0 removes a recipe. Those that are not given stay as they are.").Now=()=>All.First(s=>s.Name=="recipes").Options().ToDictionary(o=>o.Name,o=>{
                        int n=fab.GetRecipeQueueCount((ComplexRecipe)o.Value);
                        return n==ComplexFabricator.QUEUE_INFINITE?(object)"forever":n;
                    });
            }
            bool spaced=Game.IsDlcActiveForCurrentSave("EXPANSION1_ID");
            var mill=go.GetSMI<SpiceGrinder.StatesInstance>();
            var feeder=go.GetSMI<FishFeeder.Instance>();
            const string mutants="accept_mutant_seeds",seeds="Mutant seeds may be used.";
            if(fab && spaced && (bool)Press<ComplexFabricator>(fab,"HasRecipiesWithSeeds"))Flag(mutants,()=>!fab.ForbidMutantSeeds,v=>fab.ForbidMutantSeeds=!v,seeds);
            else if(mill!=null && DlcManager.FeatureRadiationEnabled())Flag(mutants,()=>mill.AllowMutantSeeds,v=>{if(v!=mill.AllowMutantSeeds)mill.ToggleMutantSeedFetches(v);},seeds);
            else if(feeder!=null && spaced)Flag(mutants,()=>!feeder.ForbidMutantSeeds,v=>feeder.ForbidMutantSeeds=!v,seeds);
            var consumer=Part<IConfigurableConsumer>();
            Func<List<Option>> spices=()=>Named(consumer.GetSettingOptions(),o=>o.GetName(),o=>o.GetID().Name);
            if(consumer!=null)Pick("spice",spices,
                ()=>consumer.GetSelectedOption()==null?null:NameOf<IConfigurableConsumerOption>(spices(),o=>o.GetID()==consumer.GetSelectedOption().GetID()),o=>consumer.SetSelectedOption((IConfigurableConsumerOption)o.Value),false);
        }

        sealed class Sort {public Tag Tag,Kind;public string Name;public float Amount;public bool Usable;}       // Kind: the mutation of a seed
        void Receptacles(){
            var pot=Part<SingleEntityReceptacle>();
            if(!pot || !pot.enabled)return;
            var plot=pot as PlantablePlot;
            var nest=pot as EggIncubator;
            bool cage=pot is SpecialCargoBayClusterReceptacle;
            Func<List<Option>> all=()=>{
                var found=new List<Sort>();
                var stock=World.worldInventory;
                foreach(var o in pot.possibleDepositObjectTags.SelectMany(t=>Assets.GetPrefabsWithTag(t)).Distinct()){
                    var tag=o.PrefabID();
                    if(!pot.IsValidEntity(o) || o.GetComponent<IHasSortOrder>()==null || !Known(tag))continue;
                    var way=o.GetComponent<IReceptacleDirection>();
                    bool fits=!pot.rotatable || (way==null?SingleEntityReceptacle.ReceptacleDirection.Top:way.Direction)==pot.Direction;
                    var seed=plot?o.GetComponent<PlantableSeed>():null;
                    string name=Called(seed?Assets.GetPrefab(seed.PlantID):o);
                    var kinds=seed && DlcManager.FeaturePlantMutationsEnabled() && o.GetComponent<MutantPlant>()?PlantSubSpeciesCatalog.Instance.GetAllSubSpeciesForSpecies(seed.PlantID):null;
                    if(kinds==null){
                        float amount=stock.GetAmount(tag,true);
                        found.Add(new Sort{Tag=tag,Kind=Tag.Invalid,Name=name,Amount=amount,Usable=fits && (amount>0 || nest || cage)});
                    }else foreach(var k in kinds){
                        bool identified=PlantSubSpeciesCatalog.Instance.IsSubSpeciesIdentified(k.ID);
                        float amount=stock.GetCountWithAdditionalTag(tag,k.ID);
                        found.Add(new Sort{Tag=tag,Kind=k.ID,Name=Clean(k.GetNameWithMutations(name,identified,true)),Amount=amount,Usable=fits && identified && amount>0});
                    }
                }
                return Named(found,s=>s.Name,s=>(s.Kind.IsValid?s.Kind:s.Tag).Name,(o,s)=>{o.Blocked=!s.Usable;o.More=new Dictionary<string,object>{{"in_stock",Setting.Tidy(D(s.Amount))}};});
            };
            Func<Option,bool> asked=o=>{
                var s=o==null?null:(Sort)o.Value;
                return s!=null && pot.GetActiveRequest!=null && s.Tag==pot.requestedEntityTag && (!s.Kind.IsValid || s.Kind==pot.requestedEntityAdditionalFilterTag);
            };
            var item=Pick(plot?"plant":nest?"egg":cage?"critter":"displayed_item",all,()=>all().Where(asked).Select(o=>o.Name).FirstOrDefault(),o=>{
                if(asked(o))return;
                if(pot.GetActiveRequest!=null)pot.CancelActiveRequest();
                if(o==null)return;
                pot.CreateOrder(((Sort)o.Value).Tag,((Sort)o.Value).Kind);
                if(pot.GetActiveRequest==null)throw new InvalidOperationException("no order");
            },true,"What duplicants should bring. null cancels the request.");
            item.Later(()=>pot.GetActiveRequest!=null,()=>null,()=>pot.GetActiveRequest,pot.CancelActiveRequest);
            if(pot.Occupant)item.Blocked="It is occupied.";
            if(plot)Checks.Add(given=>{
                // The preview of the panel tells whether a plant has room here.
                object v;
                if(!given.TryGetValue(item.Name,out v) || v==null || pot.GetActiveRequest!=null)return;
                plot.SetPreview(((Sort)((Option)v).Value).Tag,false);
                if(plot.ValidPlant)return;                          // the order needs the same preview
                plot.SetPreview(Tag.Invalid,false);
                throw new Refusal("setting_unavailable",item.Name,"This plant has no room here.");
            });
            if(nest)Flag("continuous",()=>nest.autoReplaceEntity,v=>nest.autoReplaceEntity=v,"Ask for the same egg again after one has hatched.");
        }
        void Choices(){
            var station=go.GetSMI<GeneticAnalysisStation.StatesInstance>();
            if(station!=null){
                Func<Tag[]> seeds=()=>PlantSubSpeciesCatalog.Instance.GetAllDiscoveredSpecies().Where(k=>PlantSubSpeciesCatalog.Instance.GetAllSubSpeciesForSpecies(k).Count>1)
                    .Select(k=>Assets.GetPrefab(k)).Where(p=>p && p.GetComponent<SeedProducer>()).Select(p=>p.GetComponent<SeedProducer>().seedInfo.seedId.ToTag()).Where(Known).Distinct().ToArray();
                Several("analyzed_seeds",()=>Tags(seeds()),()=>Told(seeds().Where(t=>!station.GetSeedForbidden(t))),chosen=>{
                    foreach(var t in seeds())station.SetSeedForbidden(t,!chosen.Any(o=>(Tag)o.Value==t));
                },"The list replaces the seeds that may be analyzed.");
            }
            var lure=Part<CreatureLure>();
            if(lure)Pick("bait",()=>Tags(lure.baitTypes),()=>Told(lure.activeBaitSetting),o=>{
                Tag t=o==null?Tag.Invalid:(Tag)o.Value;
                if(lure.activeBaitSetting!=t)lure.ChangeBaitSetting(t);
            },true,"Duplicants deliver the bait. null for none.");
            var launcher=Either<IMissileSelectionInterface>();
            if(launcher!=null){
                Func<Tag[]> kinds=()=>{
                    IEnumerable<Tag> all=launcher.GetValidAmmunitionTags();
                    if(DlcManager.IsExpansion1Active())all=all.Concat(MissileLauncherConfig.CosmicBlastShotTypes);
                    else if(GameplayEventManager.Instance.GetGameplayEventInstance(Db.Get().GameplayEvents.LargeImpactor.IdHash)!=null)all=all.Concat(new[]{"MissileLongRange".ToTag()});
                    return all.Distinct().ToArray();
                };
                Several("ammunition",()=>Tags(kinds()),()=>Told(kinds().Where(launcher.AmmunitionIsAllowed)),chosen=>{
                    foreach(var t in kinds())launcher.ChangeAmmunition(t,chosen.Any(o=>(Tag)o.Value==t));
                    launcher.OnRowToggleClick();
                },"The list replaces the ammunition that may be used.");
            }
            var tuner=go.GetSMI<GeoTuner.Instance>();
            if(tuner!=null){
                Func<Geyser,int> others=g=>Components.GeoTuners.GetItems(World.id).Count(t=>t!=tuner && (t.GetFutureGeyser()==g || t.GetAssignedGeyser()==g));
                Pick("geyser",()=>Components.Geysers.GetItems(World.id).Where(g=>g && MapReader.Shown(g.gameObject,new[]{World})).Select(g=>{
                    var o=Thing(g);
                    o.Blocked=!g.GetComponent<Studyable>().Studied || others(g)>=5;
                    return o;
                }).ToList(),()=>Told(tuner.GetFutureGeyser()),o=>{
                    var g=o==null?null:(Geyser)o.Value;
                    if(tuner.GetFutureGeyser()!=g)tuner.AssignFutureGeyser(g);
                },true,"An analyzed geyser with fewer than 5 tuners. null for none. A duplicant switches it.").Later(()=>tuner.GetFutureGeyser()!=tuner.GetAssignedGeyser(),()=>Told(tuner.GetAssignedGeyser()),()=>"geyser "+Told(tuner.GetFutureGeyser()),()=>tuner.AssignFutureGeyser(tuner.GetAssignedGeyser()));
            }
            var terminal=Part<RemoteWorkTerminal>();
            if(terminal)Pick("dock",()=>Components.RemoteWorkerDocks.GetItems(World.id).Where(d=>d).Select(d=>Thing(d)).ToList(),()=>Told(terminal.FutureDock),
                o=>terminal.FutureDock=o==null?null:(RemoteWorkerDock)o.Value,true,"null for none.");
            ICheckboxControl box=go.GetSMI<FixedCapturePoint.AutoWrangleCapture>();
            if(box!=null)Flag("auto_wrangle",box.GetCheckboxValue,box.SetCheckboxValue,Clean(box.CheckboxTooltip));
            ICheckboxControl sky=go.GetSMI<ClusterTelescope.Instance>();
            if(sky!=null)Flag("identify_meteors",sky.GetCheckboxValue,sky.SetCheckboxValue,Clean(sky.CheckboxTooltip));
        }

        // ---- rockets and the star map
        // Where the star map lets this one go: a path that the player can see and, for one that aims at things, something there.
        static object Reach(ClusterDestinationSelector from,AxialI at){
            var grid=ClusterGrid.Instance;
            if(!grid.IsValidCell(at) || grid.GetPath(from.GetMyWorldLocation(),at,from)==null)return null;
            return from is EntityClusterDestinationSelector && !grid.GetVisibleEntityOfLayerAtCell(at,from.requiredEntityLayer)?null:(object)at;
        }
        static object Spot(AxialI at){return at==AxialI.INVALID?null:new Dictionary<string,object>{{"q",at.Q},{"r",at.R}};}
        Setting Aim(string name,ClusterDestinationSelector from,Func<AxialI> nowhere,string note){
            var s=Add(name,"location",()=>Spot(from.GetDestination()),v=>from.SetDestination(v==null?nowhere():(AxialI)v),note);
            s.Place=(q,r)=>Reach(from,new AxialI(r,q));
            s.Tells=v=>Spot((AxialI)v);
            s.Clear=true;
            s.Options=()=>Named(ClusterGrid.Instance.cellContents.Keys.SelectMany(at=>ClusterGrid.Instance.GetVisibleEntitiesAtCell(at)).Where(e=>e && e.gameObject!=from.gameObject
                && e.GetComponent<KSelectable>() && e.GetComponent<KSelectable>().IsSelectable && Reach(from,e.Location)!=null),e=>Called(e.gameObject),e=>e.Location.Q+", "+e.Location.R,
                (o,e)=>o.More=(Dictionary<string,object>)Spot(e.Location),true);
            return s;
        }
        void Targets(){
            var station=Part<RocketControlStation>();
            var module=Part<RocketModuleCluster>();
            var own=Part<ClusterDestinationSelector>();
            var craft=station?World.GetComponent<Clustercraft>():null;
            var from=own && own.assignable?own:null;
            if(!from && module && (module.GetComponent<PassengerRocketModule>() || module.GetComponent<RoboPilotModule>()))from=module.CraftInterface.GetClusterDestinationSelector();
            if(!from && craft && craft.Status!=Clustercraft.CraftStatus.Launching)from=craft.ModuleInterface.GetClusterDestinationSelector();
            if(from){
                Aim("destination",from,()=>from.GetMyWorldLocation(),"A location on the star map. The options are the places with something in them that can be reached. null goes nowhere.");
                var rocket=from as RocketClusterDestinationSelector;
                if(rocket){
                    var ship=rocket.GetComponent<Clustercraft>();
                    var pad=Pick("landing_pad",()=>LaunchPad.GetLaunchPadsForDestination(rocket.GetDestination()).Select(p=>{
                        var o=Thing(p);string why;
                        o.Blocked=ship.CanLandAtPad(p,out why)==Clustercraft.PadLandingStatus.CanNeverLand;
                        return o;
                    }).ToList(),()=>Told(rocket.GetDestinationPad()),o=>rocket.SetDestinationPad((LaunchPad)o.Value),false,"A platform at the destination. Set the destination first.");
                    if(rocket.IsAtDestination())pad.Blocked="The rocket has no destination.";
                    else if(LaunchPad.GetLaunchPadsForDestination(rocket.GetDestination()).Count==0)pad.Blocked="There is no rocket platform at the destination.";
                    Checks.Add(given=>{if(given.ContainsKey("destination") && given.ContainsKey("landing_pad"))
                        throw new Refusal("conflicting_settings","landing_pad","The platforms depend on the destination. Set the destination first.");});
                    Flag("round_trip",()=>rocket.Repeat,v=>rocket.Repeat=v);
                }
            }
            const string note="What to warn about. A rocket is chosen by its name.";
            var radar=DlcManager.IsExpansion1Active()?go.GetSMI<ClusterCometDetector.Instance>():null;
            var dish=DlcManager.IsExpansion1Active()?null:go.GetSMI<CometDetector.Instance>();
            var meteors=ClusterCometDetector.Instance.ClusterCometDetectorState.MeteorShower;
            var ballistic=ClusterCometDetector.Instance.ClusterCometDetectorState.BallisticObject;
            Func<List<Option>> rockets=()=>Named(Components.Clustercrafts.Items.Where(c=>c),c=>c.Name,c=>c.GetInstanceID().ToString());
            if(radar!=null)Pick("detect",()=>new[]{new Option{Name="meteors",Value=meteors},new Option{Name="ballistic_objects",Value=ballistic}}
                .Concat(rockets()).ToList(),()=>{
                    var now=radar.GetDetectorState();
                    var ship=radar.GetClustercraftTarget();
                    return now==meteors?"meteors":now==ballistic?"ballistic_objects":ship?NameOf<Clustercraft>(rockets(),c=>c==ship):null;
                },o=>{
                    var ship=o.Value as Clustercraft;
                    radar.SetDetectorState(ship?ClusterCometDetector.Instance.ClusterCometDetectorState.Rocket:(ClusterCometDetector.Instance.ClusterCometDetectorState)o.Value);
                    radar.SetClustercraftTarget(ship);
                },false,note);
            Func<List<Option>> crafts=()=>Named(SpacecraftManager.instance.GetSpacecraft(),c=>c.GetRocketName(),c=>c.id.ToString(),(o,c)=>o.Value=c.launchConditions);
            if(dish!=null)Pick("detect",()=>new[]{new Option{Name="meteors"}}.Concat(crafts()).ToList(),
                ()=>dish.GetTargetCraft()?NameOf<LaunchConditionManager>(crafts(),c=>c==dish.GetTargetCraft()):"meteors",
                o=>dish.SetTargetCraft((LaunchConditionManager)o.Value),false,note);
        }
        void Flights(){
            var station=Part<RocketControlStation>();
            var craft=station?World.GetComponent<Clustercraft>():null;
            if(!craft)return;
            var modules=craft.ModuleInterface.ClusterModules.Select(m=>m.Get()).Where(m=>m && m.gameObject.GetSMI<IEmptyableCargo>()!=null).ToList();
            Func<RocketModuleCluster,IEmptyableCargo> cargo=m=>m.gameObject.GetSMI<IEmptyableCargo>();
            // By name, with the position in the rocket behind it if there are several.
            Func<Func<IEmptyableCargo,bool>,List<Option>> with=test=>Named(modules,m=>Called(m.gameObject),m=>(modules.IndexOf(m)+1).ToString(),(o,m)=>o.Value=cargo(m),true).Where(o=>test((IEmptyableCargo)o.Value)).ToList();
            if(modules.Any(m=>cargo(m).CanAutoDeploy))
                Table("auto_deploy",()=>with(c=>c.CanAutoDeploy),new Setting{Kind="boolean"},(o,v)=>((IEmptyableCargo)o.Value).AutoDeploy=(bool)v,"By cargo module: deploy at every destination.")
                    .Now=()=>with(c=>c.CanAutoDeploy).ToDictionary(o=>o.Name,o=>(object)((IEmptyableCargo)o.Value).AutoDeploy);
            if(modules.Any(m=>cargo(m).ChooseDuplicant)){
                Table("passenger",()=>{
                    var all=with(c=>c.ChooseDuplicant);
                    foreach(var o in all)o.Blocked=((IEmptyableCargo)o.Value).ModuleDeployed;
                    return all;
                },new Setting{Kind="choice",Clear=true,Options=()=>Components.LiveMinionIdentities.GetWorldItems(World.id,false).Select(p=>{
                    var o=Thing(p);
                    o.Blocked=modules.Any(m=>cargo(m).ChosenDuplicant==p);
                    return o;
                }).ToList()},(o,v)=>((IEmptyableCargo)o.Value).ChosenDuplicant=v==null?null:(MinionIdentity)((Option)v).Value,"By cargo module: the ID of the duplicant that lands with it, or null.")
                    .Now=()=>with(c=>c.ChooseDuplicant).ToDictionary(o=>o.Name,o=>Told(((IEmptyableCargo)o.Value).ChosenDuplicant));
                Checks.Add(given=>{
                    object v;
                    if(given.TryGetValue("passenger",out v) && ((Dictionary<Option,object>)v).Values.Where(p=>p!=null).GroupBy(p=>p).Any(g=>g.Skip(1).Any()))
                        throw new Refusal("conflicting_settings","passenger","One duplicant cannot go with two modules.");
                });
            }
            int aimed=0;
            foreach(var m in modules.Where(m=>cargo(m).CanTargetClusterGridEntities && m.GetComponent<EntityClusterDestinationSelector>())){
                aimed++;
                Aim("cargo_target"+(aimed==1?"":"_"+aimed),m.GetComponent<EntityClusterDestinationSelector>(),()=>AxialI.INVALID,"What "+Called(m.gameObject)+" aims at on the star map. null for nothing.");
            }
        }
        void Crews(){
            var module=Part<RocketModuleCluster>();
            var station=Part<RocketControlStation>();
            CraftModuleInterface craft=null;
            if(module && (module.GetComponent<PassengerRocketModule>() || module.GetComponent<RoboPilotModule>()))craft=module.CraftInterface;
            else if(station && World.GetComponent<Clustercraft>()){
                var state=go.GetSMI<RocketControlStation.StatesInstance>();
                if(!state.sm.IsInFlight(state) && !state.sm.IsLaunching(state))craft=World.GetComponent<Clustercraft>().ModuleInterface;
            }
            var cabin=craft?craft.GetPassengerModule():null;
            if(!cabin)return;
            var group=cabin.GetComponent<AssignmentGroupController>();
            Several("crew",Persons,()=>People().Where(group.CheckMinionIsMember).Select(p=>Person(p)).ToArray(),chosen=>{
                foreach(var p in People().ToArray()){
                    bool on=chosen.Any(o=>(MinionAssignablesProxy)o.Value==p);
                    if(on!=group.CheckMinionIsMember(p))group.SetMember(p,on);
                }
            },"Duplicant IDs. The list replaces the crew.");
            const PassengerRocketModule.RequestCrewState aboard=PassengerRocketModule.RequestCrewState.Request;
            var call=Flag("summon_crew",()=>cabin.PassengersRequested==aboard,v=>cabin.RequestCrewBoard(v?aboard:PassengerRocketModule.RequestCrewState.Release),"true calls the crew on board. false lets everybody pass.");
            call.Later(()=>{var in_=cabin.GetCrewBoardedFraction();return cabin.PassengersRequested==aboard && in_.first<in_.second;},()=>false,()=>"asked",()=>cabin.RequestCrewBoard(PassengerRocketModule.RequestCrewState.Release));
            call.Owner=cabin.gameObject;call.Unaided=true;
            if(cabin.GetCrewCount()==0)call.Blocked="The rocket has no crew.";
        }
        void Restrictions(){
            var station=Part<RocketControlStation>();
            if(station && go.GetSMI<RocketControlStation.StatesInstance>()!=null){
                var s=Flag("restrict_when_grounded",()=>station.RestrictWhenGrounded,v=>station.RestrictWhenGrounded=v,"Block the controlled buildings of the rocket while it is on the ground.");
                if(station.IsLogicInputConnected())s.Blocked="Automation controls this.";
            }
            var use=go.GetSMI<RocketUsageRestriction.StatesInstance>();
            if(use!=null)Flag("rocket_controlled",()=>use.isControlled,v=>{if(v!=use.isControlled)Press<RocketUsageRestriction.StatesInstance>(use,"OnChange");},"The rocket control station may restrict its use.");
        }

        // ---- buttons of the menu that switch something
        void Menu(){
            var power=Part<BuildingEnabledButton>();
            if(power){
                Func<bool> queued=()=>go.GetComponent<Toggleable>().IsToggleQueued((int)Peek<BuildingEnabledButton>(power,"ToggleIdx"));
                Flag("enabled",()=>power.IsEnabled!=queued(),v=>{if(v!=(power.IsEnabled!=queued()))Press<BuildingEnabledButton>(power,"OnMenuToggle");},"A duplicant switches the building.").Later(queued,()=>power.IsEnabled,
                    ()=>Toggling(go.GetComponent<Toggleable>(),(int)Peek<BuildingEnabledButton>(power,"ToggleIdx")),()=>Press<BuildingEnabledButton>(power,"OnMenuToggle"));
            }
            var link=Part<ConnectionManager>();
            if(link && link.showButton)Flag("connected",()=>link.IsConnected!=link.WaitingForToggle,v=>{if(v!=(link.IsConnected!=link.WaitingForToggle))Press<ConnectionManager>(link,"OnMenuToggle");},
                "A duplicant switches it.").Later(()=>link.WaitingForToggle,()=>link.IsConnected,
                    ()=>Toggling((Toggleable)Peek<ConnectionManager>(link,"toggleable"),(int)Peek<ConnectionManager>(link,"toggleIdx")),()=>Press<ConnectionManager>(link,"OnMenuToggle"));
            var clean=Part<AutoDisinfectable>();
            if(clean)Flag("auto_disinfect",()=>(bool)Peek<AutoDisinfectable>(clean,"enableAutoDisinfect"),v=>{
                if(v)Press<AutoDisinfectable>(clean,"EnableAutoDisinfect");else Press<AutoDisinfectable>(clean,"DisableAutoDisinfect");
            });
            var fix=Part<Repairable>();
            var state=go.GetSMI<Repairable.SMInstance>();
            if(fix && state!=null){
                Func<bool> on=()=>state.GetCurrentState()!=state.sm.forbidden;
                Flag("auto_repair",on,v=>{if(v==on())return;if(v)Press<Repairable>(fix,"AllowRepair");else fix.CancelRepair();});
            }
            var way=Part<DirectionControl>();
            if(way)Lever("direction",new[]{"both","left","right"},new[]{WorkableReactable.AllowedDirection.Any,WorkableReactable.AllowedDirection.Left,WorkableReactable.AllowedDirection.Right},
                ()=>way.allowedDirection,v=>Press<DirectionControl>(way,"SetAllowedDirection",v),"In which direction duplicants must walk to use it.");
            var tinker=go.GetComponents<Tinkerable>().FirstOrDefault(t=>{var room=(RoomTracker)Peek<Tinkerable>(t,"roomTracker");return room && room.IsInCorrectRoom();});
            if(tinker)Flag("allow_tinkering",()=>(bool)Peek<Tinkerable>(tinker,"userMenuAllowed"),v=>{if(v!=(bool)Peek<Tinkerable>(tinker,"userMenuAllowed"))Press<Tinkerable>(tinker,"OnClickToggleTinker");},
                "Duplicants may apply "+Clean(Db.Get().effects.Get(tinker.addedEffect).Name)+".");
            var light=Part<LightColorMenu>();
            if(light && light.lightColors!=null && light.lightColors.Length>0){
                var names=light.lightColors.Select(c=>Clean(c.name)).ToArray();
                Lever("light_color",names,names.Select((n,i)=>i).ToArray(),()=>(int)Peek<LightColorMenu>(light,"currentColor"),v=>Press<LightColorMenu>(light,"SetColor",v));
            }
        }

        // ---- looks
        void Looks(){
            var art=Part<Artable>();
            // A chosen work clears the present one at once. The panel then has nothing to choose until a duplicant has made it.
            string chosen=art?(string)Peek<Artable>(art,"userChosenTargetStage"):null;
            if(art && art.allowUserSelection && (art.CurrentStage!="Default" || !String.IsNullOrEmpty(chosen))){
                Func<List<Database.ArtableStage>> stages=()=>Db.GetArtableStages().GetPrefabStages(go.PrefabID());
                var now=stages().FirstOrDefault(s=>s.id==(art.CurrentStage=="Default"?chosen:art.CurrentStage));
                Func<string> asked=()=>(string)Peek<Artable>(art,"userChosenTargetStage");
                Func<bool> open=()=>art.CurrentStage=="Default" && !String.IsNullOrEmpty(asked());
                Func<List<Option>> works=()=>Named(stages().Where(s=>s.id!="Default" && (now==null || s.statusItem.StatusType==now.statusItem.StatusType) && s.IsUnlocked()),s=>Clean(s.Name),s=>s.id);
                var work=Pick("artwork",works,()=>{
                    string id=open()?asked():art.CurrentStage;
                    return NameOf<Database.ArtableStage>(works(),s=>s.id==id)??stages().Where(s=>s.id==id && id!="Default").Select(s=>Clean(s.Name)).FirstOrDefault();
                },o=>{
                    if(o==null)art.SetDefault();else art.SetUserChosenTargetState(((Database.ArtableStage)o.Value).id);
                },true,"Another work of the same quality. The present one is gone at once, and a duplicant makes the new one. null clears it for a new work.");
                work.Later(open,()=>null,()=>"work "+asked(),null);           // the panel is closed until then
                if(open())work.Blocked="A duplicant still has to make the chosen work.";
            }
            var monument=Part<MonumentPart>();
            if(monument){
                Func<List<Database.MonumentPartResource>> parts=()=>Db.GetMonumentParts().GetParts(monument.part);
                Func<List<Option>> shapes=()=>Named(parts(),p=>p.Name,p=>p.Id);
                Pick("monument_part",shapes,()=>NameOf<Database.MonumentPartResource>(shapes(),p=>p.State==(string)Peek<MonumentPart>(monument,"chosenState") || p.Id==(string)Peek<MonumentPart>(monument,"chosenState")),o=>monument.SetState(((Database.MonumentPartResource)o.Value).Id),false);
            }
            var facade=Part<BuildingFacade>();
            var built=Part<Building>();
            if(facade && built && built.Def.AvailableFacades!=null && built.Def.AvailableFacades.Count>0){
                Func<string,string> title=id=>Clean(Db.GetBuildingFacades().Get(id).Name);
                Func<List<Option>> skins=()=>Named(built.Def.AvailableFacades.Where(id=>{var p=Db.Get().Permits.TryGet(id);return p!=null && p.IsUnlocked();}),title,id=>id);
                Pick("skin",skins,()=>facade.IsOriginal?null:NameOf<string>(skins(),id=>id==facade.CurrentFacade)??title(facade.CurrentFacade),o=>{
                    if(o==null)facade.ApplyDefaultFacade(true);else facade.ApplyBuildingFacade(Db.GetBuildingFacades().Get((string)o.Value),true);
                },true,"null for the normal look.");
            }
            var pixels=Part<PixelPack>();
            if(pixels)for(int n=0;n<pixels.colorSettings.Count*2;n++){
                int i=n/2;bool lit=n%2==0;
                Pick((lit?"active_color_":"standby_color_")+(i+1),Swatch,()=>Hex(lit?pixels.colorSettings[i].activeColor:pixels.colorSettings[i].standbyColor),o=>{
                    var c=pixels.colorSettings[i];
                    if(lit)c.activeColor=(Color)o.Value;else c.standbyColor=(Color)o.Value;
                    pixels.colorSettings[i]=c;
                    pixels.UpdateColors();
                },false);
            }
        }
        static string Hex(Color c){Color32 b=c;return "#"+b.r.ToString("X2")+b.g.ToString("X2")+b.b.ToString("X2");}
        // The colors exist only in the panel.
        static List<Option> Swatch(){
            var screens=(List<DetailsScreen.SideScreenRef>)Peek<DetailsScreen>(DetailsScreen.Instance,"sideScreens");
            var panel=screens.Select(s=>s.screenPrefab as PixelPackSideScreen).First(s=>s);
            return ((List<Color>)Peek<PixelPackSideScreen>(panel,"colorSwatch")).GroupBy(Hex).Select(g=>new Option{Name=g.Key,Value=g.First()}).ToList();
        }
    }
}
