using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Bench;
using CotPilot;             // Survey and Facts from the cot pilot
using DigPilot;             // NativeDig from the dig pilot
using NativePlacement;      // NativeBuild
using UnityEngine;

// The game side of a run: numbered native orders and a state reading, only while the v0.6 bridge holds the colony paused.
// It never resumes, saves or loads. It pauses in two places: AdvanceWatch.cs ends an advance of map-v1 with the pause of the game, and the screen of the Printing Pod
// pauses once more while PrintableReader.cs has it open.
//
//   host.state     what holds now: clock, last finished order, stock, blueprints, cots. why= is empty when stock is freshly counted
//   op.<n>         from the controller: <session>|<verb>|<x>|<y>. Verbs: dig, build, map. Taken in order, each once
//                  or <session>|get_map|<world>|<left>|<bottom>|<width>|<height>, which writes map.<n>,
//                  or <session>|get_status|<world or 0>|<sections>, which writes colony.<n>,
//                  or <session>|get_reports|<today or cycles>|<metrics>|<expanded>, which writes reports.<n>,
//                  or <session>|get_resources|<world>, which writes resources.<n>,
//                  or <session>|get_buildable|<world>|<0, 1 or 2>, which writes buildable.<n>,
//                  or <session>|get_configure|<object>|<0 or 1> or <session>|configure|<object>|<settings>, which write configure.<n>. See Configurator.cs,
//                  or <session>|inspect_cell|<world>|<cells>|<filters>, <session>|inspect_id|<objects> or <session>|inspect_dupe|<objects>, which write
//                  inspect.<n>. See InspectReader.cs,
//                  or <session>|get_orders|<world>, which writes orders.<n>,
//                  or <session>|find|<world>|<kind>, which writes find.<n>,
//                  or <session>|get_research|all or <session>|set_research|<name>, which write research.<n>. See ResearchReader.cs,
//                  or <session>|get_skills|<objects> or <session>|learn_skill|<object>|<name>, which write skills.<n>. See SkillReader.cs,
//                  or <session>|get_chore_priorities|<all, none or objects> or <session>|set_chore_priority|<none or objects>|<name>=<level>,..., which write chores.<n>. See ChoreReader.cs,
//                  or <session>|get_schedules|all or <session>|set_schedule|<create, edit, assign or delete>|..., which write schedules.<n>. See ScheduleReader.cs,
//                  or <session>|dig_area|<world>|<left>|<bottom>|<right>|<top>|<priority>, which writes dig.<n>. See DigArea.cs,
//                  or <session>|place|<world>|<type>|<orientation>|<priority>|<materials>|<x>,<y>, or drag with several points, which write place.<n>. See BlueprintOrder.cs,
//                  or <session>|cancel_area|<world>|<left>|<bottom>|<right>|<top>|<actions> or <session>|cancel_ids|<orders>, which write cancel.<n>. See CancelOrders.cs,
//                  or <session>|deconstruct_area|<world>|<left>|<bottom>|<right>|<top>|<filters>|<priority> or <session>|deconstruct_ids|<buildings>|<priority>, which write deconstruct.<n>. See DeconstructOrder.cs,
//                  or <session>|prioritize_area|<world>|<left>|<bottom>|<right>|<top>|<filters>|<priority> or <session>|prioritize_ids|<objects and orders>|<priority>, which write priority.<n>. See PriorityOrder.cs,
//                  or <session>|harvest_area|<world>|<left>|<bottom>|<right>|<top>|<1 or 0>|<priority> or <session>|harvest_ids|<plants>|<1 or 0>|<priority>, which write harvest.<n>. See HarvestOrder.cs,
//                  or <session>|sweep_area|<world>|<left>|<bottom>|<right>|<top>|<priority> or <session>|sweep_ids|<items>|<priority>, which write sweep.<n>. See SweepOrder.cs,
//                  or <session>|mop_area|<world>|<left>|<bottom>|<right>|<top>|<priority>, which writes mop.<n>. See MopArea.cs,
//                  or <session>|move_dupes|<world>|<x>|<y>|<none or duplicants> or <session>|move_debris|<world>|<x>|<y>|<none or items>|<priority>, which write move.<n>. See MoveOrder.cs,
//                  or <session>|get_printables|all or <session>|choose_printable|<offer>|<card or reject>|<world or 0>, which write printables.<n>. See PrintableReader.cs.
//                  or <session>|advance|<seconds>|<request> and <session>|woke|<n>, before and after time runs, which write advance.<n>. See AdvanceWatch.cs.
//                  or <session>|evaluate|<seconds>|<duplicants>|<cots>, once and only for an attempt with an evaluation. The time that the agent has begins. See Evaluation.cs.
//                  All only after map with x=1, which writes map.start. dig_area, place, drag, cancel_area, cancel_ids, deconstruct_area, deconstruct_ids, prioritize_area, prioritize_ids, harvest_area, harvest_ids, sweep_area, sweep_ids, mop_area, move_dupes, move_debris, configure, set_research, learn_skill, set_chore_priority, set_schedule and choose_printable are the only ones of them
//                  that change something. The first get_printables of an offer makes the game roll its cards
//                  or, only for an attempt of the dashboard, <session>|snapshot|<kind>, which writes world.<n>, see WorldReader.cs, and <session>|checkpoint|<file>, which saves the
//                  colony there without leaving it and writes checkpoint.<n>, see Checkpoint.cs. No tool leads to either.
//   op.<n>.done    its outcome. After choose_printable also people=, how many duplicants live now
//   alarms         the Automated Notifiers that have triggered. See NotifierWatch.cs. Also only after map with x=1
//   map, scout     written by the verb map. scout is for the operator only
//   host.error     the host stopped for good
namespace BenchRun {
    internal sealed class Host {
        const BindingFlags Hidden=BindingFlags.Instance|BindingFlags.NonPublic;
        static readonly FieldInfo pauses=typeof(SpeedControlScreen).GetField("pauseCount",Hidden);
        static readonly FieldInfo piles=typeof(WorldInventory).GetField("Inventory",Hidden);
        readonly Session s;
        readonly Func<string> phase;
        readonly Action<NotifierWatch,AdvanceWatch> watch;
        string last;
        NativeDig dig;
        NativeBuild build;
        IEnumerator<string> printing,digging,placing,cancelling,removing,ranking,reaping,sweeping,mopping,moving;
        bool failed;
        int frame=-1,pausedFrame=-1,startFrame,done;
        double pausedClock,startClock,nextLook;

        public Host(Session session,Func<string> bridgePhase,Action<NotifierWatch,AdvanceWatch> watchGame){
            s=session;phase=bridgePhase;watch=watchGame;
            if(pauses==null || piles==null)throw new MissingFieldException("pauseCount or Inventory");
        }
        static double Clock {get{return GameClock.Instance.GetTimeAsDouble();}}
        static int Depth {get{return (int)pauses.GetValue(SpeedControlScreen.Instance);}}
        static WorldContainer World {get{return ClusterManager.Instance.activeWorld;}}

        public void Frame(){
            if(failed || Time.frameCount==frame)return;
            frame=Time.frameCount;
            try{Tick();}
            catch(Exception e){
                failed=true;
                try{s.Publish("host.error",e.ToString());}catch(IOException){}
            }
        }

        void Tick(){
            if(dig!=null){if(dig.Tick()){var d=dig;dig=null;Done(d.Outcome==DigPilot.Outcome.Ordered,d.Outcome+" "+d.Reason,d.Detail,d.Outcome==DigPilot.Outcome.Unknown);}return;}
            if(build!=null){
                if(!build.Tick())return;
                var b=build;build=null;var r=b.Results[0];
                Done(r.Outcome==NativePlacement.Outcome.Placed,r.Outcome+" "+r.Text,b.Stopped+(b.Fault==null?"":" / "+b.Fault),b.Fault!=null);
                return;
            }
            if(printing!=null){Print();return;}
            if(digging!=null){Dig();return;}
            if(placing!=null){Place();return;}
            if(cancelling!=null){Cancel();return;}
            if(removing!=null){Remove();return;}
            if(ranking!=null){Rank();return;}
            if(reaping!=null){Reap();return;}
            if(sweeping!=null){Sweep();return;}
            if(mopping!=null){Mop();return;}
            if(moving!=null){Move();return;}
            if(s.Cancelled || phase()!="Paused" || SpeedControlScreen.Instance==null ||
                Depth!=1){pausedFrame=-1;return;}
            if(pausedFrame<0 || Clock!=pausedClock){pausedFrame=frame;pausedClock=Clock;}
            if(Session.Now<nextLook)return;
            nextLook=Session.Now+.1;
            string why=Waiting(),news=notifiers==null?null:notifiers.News();
            if(news!=null)s.Publish("alarms",news);                 // before the state, so whoever sees the new clock finds it
            State(why);
            if(why==null && File.Exists(s.At("op."+(done+1))))Take();
        }

        // One step of get_printables or choose_printable. Whatever happens, the screen is closed afterwards and the game paused as before, or the run ends.
        void Print(){
            string text=null,fault=null,detail=null;
            try{
                if(!printing.MoveNext())throw new InvalidOperationException("no answer");
                text=printing.Current;
                if(text==null)return;
                s.Publish("printables."+(done+1),text);
            }catch(Exception e){fault="printables unavailable. "+e.Message;detail=e.GetType().Name;}
            printing=null;
            PrintableReader.Close();
            if(Depth!=1)throw new InvalidOperationException("The game is paused "+Depth+" times after the screen of the Printing Pod. "+fault);
            Done(fault==null,fault??"written",detail,false,true);
        }

        // One step of dig_area. If it fails after an order may have been given, the run ends, as for any other order.
        void Dig(){
            string fault=null,detail=null;
            try{
                if(!digging.MoveNext())throw new InvalidOperationException("no answer");
                if(digging.Current==null)return;
                s.Publish("dig."+(done+1),digging.Current);
            }catch(Exception e){fault="dig unavailable";detail=e.GetType().Name+". "+e.Message;}
            digging=null;
            Done(fault==null,fault??"written",detail,fault!=null && area.Began);
        }

        // One step of place or drag. Whatever happens, the construction menu is put away afterwards, and the game shows the same world as before. A failure after the click ends the run, as for any other order.
        void Place(){
            string fault=null,detail=null;
            try{
                if(!placing.MoveNext())throw new InvalidOperationException("no answer");
                if(placing.Current==null)return;
                s.Publish("place."+(done+1),placing.Current);
            }catch(Exception e){fault="place unavailable";detail=e.GetType().Name+". "+e.Message;}
            placing=null;
            blueprint.Close();
            Done(fault==null,fault??"written",detail,fault!=null && blueprint.Began);
        }

        // One step of cancel_area or cancel_ids. A failure after the first order was taken back ends the run, as for any other order.
        void Cancel(){
            string fault=null,detail=null;
            try{
                if(!cancelling.MoveNext())throw new InvalidOperationException("no answer");
                if(cancelling.Current==null)return;
                s.Publish("cancel."+(done+1),cancelling.Current);
            }catch(Exception e){fault="cancel unavailable";detail=e.GetType().Name+". "+e.Message;}
            cancelling=null;
            Done(fault==null,fault??"written",detail,fault!=null && canceller.Began);
        }

        // What must hold before an order or a reading, or null.
        string Waiting(){
            string no=NativeDig.Blocked();
            if(no!=null)return no;
            string gone=String.Join(", ",Missing().ToArray());
            if(gone!="")return "missing: "+gone;
            return Recount(World);
        }
        string Recount(WorldContainer world){
            var stock=world.worldInventory;
            if(!stock.HasValidCount)return "stock not counted yet";
            // ONI recounts one material per frame, also while paused and in every world. Wait for one full pass at this clock.
            return frame<pausedFrame+((IDictionary)piles.GetValue(stock)).Count+5?"recounting stock":null;
        }
        static IEnumerable<string> Missing(){
            var plan=PlanScreen.Instance;
            if(plan==null || !plan.isActiveAndEnabled || plan.ProductInfoScreen==null)yield return "build menu";
            if(PrebuildTool.Instance==null)yield return "PrebuildTool";
            if(BuildTool.Instance==null)yield return "BuildTool";
            if(HoverTextScreen.Instance==null)yield return "HoverTextScreen";
            if(ResourceRemainingDisplayScreen.instance==null)yield return "ResourceRemainingDisplayScreen";
            if(GridCompositor.Instance==null || Shader.Find("Klei/PostFX/GridCompositor")==null)yield return "GridCompositor";
        }

        Worlds worlds;
        MapReader maps;
        StatusReader colony;
        ResourceReader resources;
        BuildReader buildable;
        Configurator settings;
        InspectReader inspector;
        OrderReader orders;
        FindReader finder;
        WorldReader operators;
        SkillReader skills;
        PrintableReader printables;
        DigArea area;
        BlueprintOrder blueprint;
        // One step of harvest_area or harvest_ids. A failure after the first change ends the run, as for any order.
        void Reap(){
            string fault=null,detail=null;
            try{
                if(!reaping.MoveNext())throw new InvalidOperationException("no answer");
                if(reaping.Current==null)return;
                s.Publish("harvest."+(done+1),reaping.Current);
            }catch(Exception e){fault="harvest unavailable";detail=e.GetType().Name+". "+e.Message;}
            reaping=null;
            Done(fault==null,fault??"written",detail,fault!=null && reaper.Began);
        }

        // One step of sweep_area or sweep_ids. A failure after the first order ends the run, as for any other order.
        void Sweep(){
            string fault=null,detail=null;
            try{
                if(!sweeping.MoveNext())throw new InvalidOperationException("no answer");
                if(sweeping.Current==null)return;
                s.Publish("sweep."+(done+1),sweeping.Current);
            }catch(Exception e){fault="sweep unavailable";detail=e.GetType().Name+". "+e.Message;}
            sweeping=null;
            Done(fault==null,fault??"written",detail,fault!=null && sweeper.Began);
        }

        // One step of mop_area. A failure after the first order ends the run, as for any other order.
        void Mop(){
            string fault=null,detail=null;
            try{
                if(!mopping.MoveNext())throw new InvalidOperationException("no answer");
                if(mopping.Current==null)return;
                s.Publish("mop."+(done+1),mopping.Current);
            }catch(Exception e){fault="mop unavailable";detail=e.GetType().Name+". "+e.Message;}
            mopping=null;
            Done(fault==null,fault??"written",detail,fault!=null && mopper.Began);
        }

        // One step of move_dupes or move_debris. A failure after the first target ends the run, as for any other order.
        void Move(){
            string fault=null,detail=null;
            try{
                if(!moving.MoveNext())throw new InvalidOperationException("no answer");
                if(moving.Current==null)return;
                s.Publish("move."+(done+1),moving.Current);
            }catch(Exception e){fault="move unavailable";detail=e.GetType().Name+". "+e.Message;}
            moving=null;
            Done(fault==null,fault??"written",detail,fault!=null && mover.Began);
        }

        // One step of prioritize_area or prioritize_ids. A failure after the first change ends the run, as for any order.
        void Rank(){
            string fault=null,detail=null;
            try{
                if(!ranking.MoveNext())throw new InvalidOperationException("no answer");
                if(ranking.Current==null)return;
                s.Publish("priority."+(done+1),ranking.Current);
            }catch(Exception e){fault="priority unavailable";detail=e.GetType().Name+". "+e.Message;}
            ranking=null;
            Done(fault==null,fault??"written",detail,fault!=null && ranker.Began);
        }

        // One step of deconstruct_area or deconstruct_ids. A failure after the first order ends the run, as for any other order.
        void Remove(){
            string fault=null,detail=null;
            try{
                if(!removing.MoveNext())throw new InvalidOperationException("no answer");
                if(removing.Current==null)return;
                s.Publish("deconstruct."+(done+1),removing.Current);
            }catch(Exception e){fault="deconstruct unavailable";detail=e.GetType().Name+". "+e.Message;}
            removing=null;
            Done(fault==null,fault??"written",detail,fault!=null && remover.Began);
        }

        CancelOrders canceller;
        DeconstructOrder remover;
        PriorityOrder ranker;
        HarvestOrder reaper;
        SweepOrder sweeper;
        MopArea mopper;
        MoveOrder mover;
        ChoreReader chores;
        ScheduleReader schedules;
        NotifierWatch notifiers;
        AdvanceWatch advance;
        Evaluation goal;
        void Take(){
            int n=done+1;
            string request=s.Read("op."+n);
            var q=request.Split('|');
            if(maps!=null && q[0]==s.Id && q.Length>2 && (q[1]=="get_printables" || q[1]=="choose_printable" || q[1]=="dig_area" && q.Length==8 || (q[1]=="place" || q[1]=="drag") && q.Length==8 || q[1]=="cancel_area" && q.Length==8 || q[1]=="cancel_ids" || q[1]=="deconstruct_area" && q.Length==9 || q[1]=="deconstruct_ids" && q.Length==4 || q[1]=="prioritize_area" && q.Length==9 || q[1]=="prioritize_ids" && q.Length==4 || q[1]=="harvest_area" && q.Length==9 || q[1]=="harvest_ids" && q.Length==5 || q[1]=="sweep_area" && q.Length==8 || q[1]=="sweep_ids" && q.Length==4 || q[1]=="mop_area" && q.Length==8 || q[1]=="move_dupes" && q.Length==6 || q[1]=="move_debris" && q.Length==7)){
                if(!s.Fresh("heartbeat",5))throw new FormatException("No controller");
                using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                startFrame=frame;startClock=Clock;
                if(q[1]=="dig_area")digging=area.Start(q);
                else if(q[1]=="place" || q[1]=="drag")placing=blueprint.Start(q);
                else if(q[1]=="cancel_area" || q[1]=="cancel_ids")cancelling=canceller.Start(q);
                else if(q[1]=="deconstruct_area" || q[1]=="deconstruct_ids")removing=remover.Start(q);
                else if(q[1]=="prioritize_area" || q[1]=="prioritize_ids")ranking=ranker.Start(q);
                else if(q[1]=="harvest_area" || q[1]=="harvest_ids")reaping=reaper.Start(q);
                else if(q[1]=="sweep_area" || q[1]=="sweep_ids")sweeping=sweeper.Start(q);
                else if(q[1]=="mop_area")mopping=mopper.Start(q);
                else if(q[1]=="move_dupes" || q[1]=="move_debris")moving=mover.Start(q);
                else printing=printables.Start(q);
                return;
            }
            if(maps!=null && q[0]==s.Id && q[1]=="evaluate" && q.Length==5){
                if(!s.Fresh("heartbeat",5) || goal!=null)throw new FormatException("No controller, or a second evaluation");
                using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                startFrame=frame;startClock=Clock;
                goal=new Evaluation(()=>Clock,s.Folder);
                string no;
                try{no=goal.Begin(Double.Parse(q[2],Session.Ci),Int32.Parse(q[3]),Int32.Parse(q[4]),maps,worlds);}
                catch(Exception e){no="it cannot be evaluated. "+e.GetType().Name+". "+e.Message;}
                if(no==null)advance.Goal=goal;
                Done(no==null,no==null?"begun":Regex.Replace(no,@"\s+"," "),null,false);
                return;
            }
            // The answer to an advance has the number of the order that armed it.
            if(maps!=null && q[0]==s.Id && (q[1]=="advance" && q.Length==4 || q[1]=="woke" && q.Length==3)){
                if(!s.Fresh("heartbeat",5) || advance.Armed!=(q[1]=="woke"))throw new FormatException("No controller, or an advance in the wrong place");
                using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                startFrame=frame;startClock=Clock;
                string outcome="woken",text;
                try{
                    text=q[1]=="advance"?advance.Arm(q,out outcome):advance.Finish();
                    if(text!=null)s.Publish("advance."+(q[1]=="advance"?n:Int32.Parse(q[2])),text);
                }catch(Exception e){Done(false,"advance unavailable",e.GetType().Name+". "+e.Message,q[1]=="woke");return;}
                Done(true,outcome,null,false);
                return;
            }
            // For the operator. A failure of either changes nothing in the game, and the attempt goes on without it.
            var place=Regex.Match(request,"^([0-9a-f]{32})\\|(snapshot\\|(start|orders|decided|woke|final)|checkpoint\\|(checkpoint-[1-9][0-9]{0,5}\\.sav))\\z");
            if(maps!=null && place.Success && q[0]==s.Id){
                if(!s.Fresh("heartbeat",5))throw new FormatException("No controller");
                using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                startFrame=frame;startClock=Clock;
                try{
                    if(q[1]=="snapshot")s.Publish("world."+n,(operators??(operators=new WorldReader(worlds))).Read());
                    else s.Publish("checkpoint."+n,Checkpoint.Save(s.At(q[2])));
                }catch(Exception error){Done(false,q[1]+" failed",Regex.Replace((error.InnerException??error).GetType().Name+". "+(error.InnerException??error).Message,@"\s+"," "),false);return;}
                Done(true,"written",null,false);
                return;
            }
            string file=maps==null || q[0]!=s.Id || q.Length<3?null:q[1]=="get_map"?"map":q[1]=="get_status"?"colony":q[1]=="get_reports"?"reports":q[1]=="get_resources"?"resources":q[1]=="get_buildable"?"buildable":q[1]=="get_configure" || q[1]=="configure"?"configure":
                q[1]=="get_orders"?"orders":q[1]=="find"?"find":q[1]=="get_research" || q[1]=="set_research"?"research":q[1]=="get_skills" || q[1]=="learn_skill"?"skills":q[1]=="get_chore_priorities" || q[1]=="set_chore_priority" && q.Length==4?"chores":q[1]=="get_schedules" || q[1]=="set_schedule"?"schedules":q[1]=="inspect_cell" || q[1]=="inspect_id" || q[1]=="inspect_dupe"?"inspect":null;
            if(file!=null){
                if(!s.Fresh("heartbeat",5))throw new FormatException("No controller");
                using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
                startFrame=frame;startClock=Clock;
                try{s.Publish(file+"."+n,file=="map"?maps.Read(q):file=="colony"?colony.Read(q):file=="reports"?ReportReader.Read(q):file=="resources"?resources.Read(q):file=="buildable"?buildable.Read(q):file=="inspect"?inspector.Read(q):file=="orders"?orders.Read(q):file=="find"?finder.Read(q):file=="research"?q[1]=="set_research"?ResearchOrder.Give(q):new ResearchReader().Read():file=="skills"?q[1]=="learn_skill"?SkillOrder.Give(skills,q):skills.Read(q):file=="chores"?q[1]=="set_chore_priority"?ChoreOrder.Give(chores,q):chores.Read(q):file=="schedules"?q[1]=="set_schedule"?ScheduleOrder.Give(chores,q):schedules.Read():settings.Read(q));}
                catch(Exception error){Done(false,file+" unavailable",error.GetType().Name,false);return;}
                Done(true,"written",null,false);
                return;
            }
            var m=Regex.Match(request,"^([0-9a-f]{32})\\|(dig|build|map)\\|([0-9]{1,5})\\|([0-9]{1,5})\\z");
            if(!m.Success || m.Groups[1].Value!=s.Id || !s.Fresh("heartbeat",5))throw new FormatException("Bad order file or no controller");
            using(new FileStream(s.At("op."+n+".taken"),FileMode.CreateNew,FileAccess.Write,FileShare.None)){}
            int x=Int32.Parse(m.Groups[3].Value),y=Int32.Parse(m.Groups[4].Value);
            startFrame=frame;startClock=Clock;
            if(m.Groups[2].Value=="dig")dig=new NativeDig(x,y,()=>{});
            else if(m.Groups[2].Value=="build")build=new NativeBuild(new[]{new Order(Survey.Cot,x,y,Survey.Material)});
            else{
                Map();
                if(x==1){worlds=new Worlds();maps=new MapReader(worlds);colony=new StatusReader(worlds);resources=new ResourceReader(worlds);buildable=new BuildReader(worlds);settings=new Configurator(worlds,maps);inspector=new InspectReader(worlds,maps);orders=new OrderReader(worlds,maps);finder=new FindReader(worlds,maps);skills=new SkillReader(worlds,maps);chores=new ChoreReader(skills);schedules=new ScheduleReader();printables=new PrintableReader(worlds,()=>Session.Now,Guid.NewGuid().ToString("N").Substring(0,8));area=new DigArea(worlds,()=>Session.Now,NativeDig.Blocked);blueprint=new BlueprintOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked,w=>Recount(w)==null);canceller=new CancelOrders(worlds,maps,()=>Session.Now,NativeDig.Blocked);remover=new DeconstructOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked);ranker=new PriorityOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked);reaper=new HarvestOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked);sweeper=new SweepOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked);mopper=new MopArea(worlds,()=>Session.Now,NativeDig.Blocked);mover=new MoveOrder(worlds,maps,()=>Session.Now,NativeDig.Blocked);notifiers=new NotifierWatch(worlds,()=>Clock);advance=new AdvanceWatch(worlds,maps,notifiers,()=>Clock,()=>phase()=="Running",p=>(int)pauses.GetValue(p));advance.Hold=()=>File.Exists(s.At("hold"));watch(notifiers,advance);s.Publish("map.start",maps.Start());}
                Done(true,"written",null,false);
            }
        }
        void Done(bool ok,string outcome,string detail,bool fault,bool count=false){
            var f=new Facts();
            f.Add("ok",ok?"yes":"no");f.Add("outcome",outcome.Trim());f.Add("detail",detail);f.Add("fault",fault?"yes":"no");
            f.Add("clock.before",Session.F(startClock));f.Add("clock.after",Session.F(Clock));f.Add("frames",(frame-startFrame).ToString());
            if(count)f.Add("people",Components.LiveMinionIdentities.Items.Count.ToString());
            done++;
            State(Waiting());
            s.Publish("op."+done+".done",f.ToString());
        }

        void State(string why){
            var f=new Facts();
            f.Add("clock",Session.F(Clock));f.Add("why",why);f.Add("done",done.ToString());
            if(advance!=null && advance.State!=null)f.Add("advance",advance.State);      // must time stay where it is?
            if(why==null){
                var stock=World.worldInventory;
                f.Add("cost",Session.F(Assets.GetBuildingDef(Survey.Cot).Mass[0]));
                f.Add("free",Session.F(stock.GetAmount(Survey.Material,true)));        // minus reservations: what the build menu compares
                f.Add("total",Session.F(stock.GetTotalAmount(Survey.Material,true)));
                f.Add("plans",String.Join(";",Survey.Plans().ToArray()));
                f.Add("cots",String.Join(";",Survey.Cots().ToArray()));
                f.Add("digs",String.Join(";",UnityEngine.Object.FindObjectsByType<Diggable>(FindObjectsSortMode.None).Select(d=>{
                    var at=Grid.CellToXY(Grid.PosToCell(d.gameObject));return at.x+","+at.y;}).OrderBy(t=>t,StringComparer.Ordinal).ToArray()));
            }
            string text=f.ToString();
            if(text!=last){s.Publish("host.state",text);last=text;}
        }

        // ---- the map, from revealed cells only
        const int W=40,H=19;
        static string Clean(string t){return Regex.Replace(t,"<[^>]+>|[^A-Za-z0-9 '-]","").Trim();}
        void Map(){
            var pod=Components.Telepads.Items.First(t=>t);
            var o=Grid.CellToXY(Grid.PosToCell(pod.gameObject));
            int x0=Math.Max(0,Math.Min(o.x-W/2,Grid.WidthInCells-W)),y0=Math.Max(0,Math.Min(o.y-H/2,Grid.HeightInCells-H));
            var ground=new Dictionary<string,char>();var things=new Dictionary<GameObject,int[]>();
            var rows=new List<string>();
            for(int y=y0+H-1;y>=y0;y--){
                var row=new StringBuilder();
                for(int x=x0;x<x0+W;x++){
                    int cell=Grid.XYToCell(x,y);char c;
                    if(!Survey.Seen(x,y))c='?';
                    else if(Grid.Foundation[cell])c='#';
                    else if(Grid.Solid[cell]){
                        string name=Clean(Grid.Element[cell].name);
                        if(!ground.TryGetValue(name,out c)){
                            c=(name.ToLowerInvariant()+"abcdefghijklmnopqrstuvwxyz").First(k=>k>='a' && k<='z' && !ground.ContainsValue(k));
                            ground[name]=c;
                        }
                    }else{
                        c=Grid.Element[cell].IsLiquid?'~':'.';
                        for(int l=0;l<(int)ObjectLayer.NumLayers;l++){
                            var layer=(ObjectLayer)l;
                            if(layer==ObjectLayer.Minion || layer==ObjectLayer.Pickupables || layer==ObjectLayer.Backwall || layer==ObjectLayer.Critter)continue;
                            var go=Grid.Objects[cell,l];
                            if(go==null || go.GetComponent<MinionIdentity>()!=null)continue;     // duplicants also stand in other layers
                            c='B';int[] b;
                            if(!things.TryGetValue(go,out b))things[go]=new[]{x,x,y,y};
                            else{b[0]=Math.Min(b[0],x);b[1]=Math.Max(b[1],x);b[2]=Math.Min(b[2],y);b[3]=Math.Max(b[3],y);}
                        }
                    }
                    row.Append(c);
                }
                rows.Add(y+"|"+row);
            }
            var text=new List<string>{"x0|"+x0};
            text.AddRange(ground.OrderBy(g=>g.Value).Select(g=>"ground|"+g.Value+"|"+g.Key));
            text.AddRange(things.Select(t=>{
                var k=t.Key.GetComponent<KSelectable>();
                return "thing|"+(k==null?"Object":Clean(k.GetName()))+"|"+String.Join("|",t.Value.Select(v=>v.ToString()).ToArray());
            }).OrderBy(t=>t,StringComparer.Ordinal));
            text.AddRange(rows.Select(r=>"row|"+r));
            s.Publish("map",String.Join("\n",text.ToArray()));
            Scout(o,x0,y0);
        }
        // Operator only: is there room for five cots, and which tile and place the scripted rehearsal uses.
        void Scout(Vector2I o,int x0,int y0){
            var taken=new HashSet<int>();var fit=new List<string>();
            for(int y=y0;y<y0+H;y++)for(int x=x0;x<x0+W-1;x++){
                var own=new[]{Grid.XYToCell(x,y),Grid.XYToCell(x+1,y),Grid.XYToCell(x,y+1),Grid.XYToCell(x+1,y+1)};
                if(own.Any(taken.Contains) || Survey.Problem(x,y)!=null)continue;
                foreach(int c in own)taken.Add(c);
                fit.Add(x+","+y);
            }
            var f=new Facts();
            f.Add("space",fit.Count.ToString());f.Add("places",String.Join(";",fit.ToArray()));
            string rock="";int best=99,cell;
            for(int dy=0;dy<=1;dy++)for(int dx=-24;dx<=24;dx++){
                if(Math.Abs(dx)+dy>=best || NativeDig.Tile(o.x+dx,o.y+dy,out cell)!=null || Grid.Element[cell].id!=SimHashes.SandStone)continue;
                int side=o.x+dx-Math.Sign(dx);          // the neighbour toward the pod must be open
                if(!Survey.Seen(side,o.y+dy) || Grid.Solid[Grid.XYToCell(side,o.y+dy)])continue;
                best=Math.Abs(dx)+dy;rock=(o.x+dx)+","+(o.y+dy);
            }
            int px,py;Survey.Pick(out px,out py);
            f.Add("dig",rock);f.Add("cot",px+","+py);
            s.Publish("scout",f.ToString());
        }
    }
}
