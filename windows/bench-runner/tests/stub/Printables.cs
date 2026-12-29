// Stand-ins for test_printables.py: the screen of the Printing Pod with its cards, as traced in the installed game (game/contract.ps1). Frames are counted by
// Frames.Next. A card is made at the end of the frame in which the screen first opened, and its attributes a frame later. Closing earlier stops that for good.
using System;
using System.Collections.Generic;
using System.Linq;
using Klei.AI;
using UnityEngine;

public static class Frames {
    sealed class Job {public int At;public object Owner;public Action Do;}
    static readonly List<Job> jobs=new List<Job>();
    static int now;
    public static int Pauses=1;                                             // the bridge's own
    public static void In(int frames,object owner,Action what){jobs.Add(new Job{At=now+frames,Owner=owner,Do=what});}
    public static void Stop(object owner){jobs.RemoveAll(j=>j.Owner==owner);}
    public static double Seconds(){return now*.1;}
    public static void Next(){
        foreach(var j in jobs.Where(j=>j.At<=now).ToArray()){jobs.Remove(j);j.Do();}
        now++;
    }
}
public enum KKeyCode {None,Mouse0=323}
public sealed class KButton:KMonoBehaviour {
    public bool isInteractable=true;public Action onClick;
    public void SignalClick(KKeyCode k){if(isInteractable && k==KKeyCode.Mouse0)onClick();}
}
public sealed partial class Transform {public int Sibling;public int GetSiblingIndex(){return Sibling;}}

public interface ITelepadDeliverable {void Deliver(Telepad pod);}
public interface ITelepadDeliverableContainer {void SelectDeliverable();void DeselectDeliverable();GameObject GetGameObject();}
public sealed class MinionStartingStats:ITelepadDeliverable {
    public string Name;
    public List<Trait> Traits=new List<Trait>();
    public Trait stressTrait,joyTrait;
    public Dictionary<Database.SkillGroup,float> skillAptitudes=new Dictionary<Database.SkillGroup,float>();
    public Personality personality;
    public void Deliver(Telepad pod){Frames.In(2,this,()=>{if(Program.broken!="deliver")Program.Arrive(Name,pod);});}
}
public sealed class CarePackageInfo {public string id;public float quantity;}
public sealed class KBatchedAnimController:KMonoBehaviour {}
public abstract class Card:KMonoBehaviour,ITelepadDeliverableContainer {
    protected CharacterSelectionController controller;
    public Action Make;
    bool spawned;
    protected abstract ITelepadDeliverable Goods{get;}
    protected Card(CharacterSelectionController c,int place){controller=c;new GameObject{prefab=true}.Add(this);gameObject.transform.Sibling=place;}
    public GameObject GetGameObject(){return gameObject;}
    public void SelectDeliverable(){controller.AddDeliverable(Goods);}
    public void DeselectDeliverable(){controller.RemoveDeliverable(Goods);}
    public virtual void Shown(){if(!spawned && !Program.stuck)Frames.In(0,this,Make);spawned=true;}
    public virtual void Hidden(){Frames.Stop(this);}
}
public sealed class CharacterContainer:Card {
    KBatchedAnimController animController;
    MinionStartingStats stats;
    public MinionStartingStats Stats{get{return stats;}}
    protected override ITelepadDeliverable Goods{get{return stats;}}
    public CharacterContainer(CharacterSelectionController c,int place,string name):base(c,place){
        Make=()=>{
            stats=Program.Roll(name);Figure();
            Frames.In(1,this,()=>{var a=Db.Get().Attributes;animController.GetComponent<Vitals>().Is(a.Digging,7).Is(Program.Athletics,-2.5f).Is(Program.Creativity,0);});
        };
    }
    void Figure(){animController=new GameObject{prefab=true}.Add(new KBatchedAnimController());animController.gameObject.Add(new Vitals().Is(Db.Get().Attributes.Secret,99));}
    public override void Shown(){base.Shown();if(stats!=null)Figure();}
    public override void Hidden(){base.Hidden();if(animController)animController.destroyed=true;animController=null;}
}
public sealed class CarePackageContainer:Card {
    public sealed class CarePackageInstanceData:ITelepadDeliverable {
        public CarePackageInfo info;public string facadeID;
        public void Deliver(Telepad pod){Did.It("package "+info.id+" "+info.quantity+" to "+pod.GetMyWorldId());}
    }
    public CarePackageInstanceData carePackageInstanceData;
    protected override ITelepadDeliverable Goods{get{return carePackageInstanceData;}}
    public CarePackageContainer(CharacterSelectionController c,int place,string id,float amount,string facade):base(c,place){
        Make=()=>{carePackageInstanceData=new CarePackageInstanceData{info=new CarePackageInfo{id=id,quantity=amount},facadeID=facade};};
    }
}
public abstract class CharacterSelectionController:KMonoBehaviour {
    KButton proceedButton=new KButton();
    List<ITelepadDeliverable> selectedDeliverables;
    protected List<ITelepadDeliverableContainer> containers;
    protected List<ITelepadDeliverable> Selected{get{return selectedDeliverables;}}
    protected abstract void OnProceed();
    void Disable(){proceedButton.onClick=()=>{};proceedButton.isInteractable=false;}
    protected void InitializeContainers(){
        Disable();
        if(containers!=null && containers.Count>0)return;
        Did.It("roll");
        // Duplicants first and then the packages, which only the screen puts in between
        var cards=Program.Cards();
        containers=new List<ITelepadDeliverableContainer>();
        for(int i=0;i<cards.Length;i++)if(cards[i][0]!='+')containers.Add(new CharacterContainer(this,i,cards[i]));
        for(int i=0;i<cards.Length;i++)if(cards[i][0]=='+'){
            var p=cards[i].Substring(1).Split('*');
            containers.Add(new CarePackageContainer(this,i,p[0],Single.Parse(p[1],System.Globalization.CultureInfo.InvariantCulture),p.Length>2?p[2]:null));
        }
        selectedDeliverables=new List<ITelepadDeliverable>();
    }
    public bool IsSelected(ITelepadDeliverable d){return selectedDeliverables.Contains(d);}
    public void AddDeliverable(ITelepadDeliverable d){
        if(!gameObject.activeSelf)throw new Exception("the screen is closed");
        if(selectedDeliverables.Count>=1)throw new Exception("Tried to add minions beyond the allowed limit");
        selectedDeliverables.Add(Program.broken=="select"?new CarePackageContainer.CarePackageInstanceData():d);
        proceedButton.isInteractable=true;proceedButton.onClick=OnProceed;
    }
    public void RemoveDeliverable(ITelepadDeliverable d){selectedDeliverables.Remove(d);Disable();}
}
public sealed class ImmigrantScreen:CharacterSelectionController {
    public static ImmigrantScreen instance=new ImmigrantScreen();
    Telepad telepad;
    bool asked;
    KButton rejectButton=new KButton(),confirmRejectionBtn=new KButton();
    public Telepad Telepad{get{return telepad;}}
    public ImmigrantScreen(){
        new GameObject{prefab=true}.Add(this);gameObject.activeSelf=false;
        rejectButton.onClick=()=>asked=true;
        confirmRejectionBtn.onClick=()=>{if(!asked)throw new Exception("not asked");Did.It("rejected");Immigration.Instance.End();containers.Clear();asked=false;Show(false);};
    }
    public static void InitializeImmigrantScreen(Telepad pod){instance.InitializeContainers();instance.telepad=pod;instance.Show(true);}
    public void Deactivate(){Show(false);}
    void Show(bool show){
        gameObject.activeSelf=show;Frames.Pauses+=show?1:-1;
        foreach(Card c in containers)if(show)c.Shown();else c.Hidden();
    }
    protected override void OnProceed(){
        Immigration.Instance.End();Selected[0].Deliver(telepad);Show(false);containers.Clear();
    }
    public void Drop(){containers.Clear();}
    public void Residual(int n){Show(true);containers.OrderBy(c=>c.GetGameObject().transform.Sibling).ElementAt(n-1).SelectDeliverable();Show(false);}
}
public sealed partial class Immigration {public void End(){ImmigrantsAvailable=false;left=1800;}}
public static class EdiblesManager {
    public sealed class FoodInfo {public float CaloriesPerUnit;}
    public static FoodInfo GetFoodInfo(string id){return id=="FieldRation"?new FoodInfo{CaloriesPerUnit=800000}:id=="Spice"?new FoodInfo():null;}
}
public static class EquippableFacade {public static string GetNameOverride(string id,string facade){return "<b>"+facade+" Outfit</b>";}}

public static partial class Program {
    public static readonly Klei.AI.Attribute Athletics=new Klei.AI.Attribute("<b>Athletics</b>",Klei.AI.Attribute.Display.Skill),Creativity=new Klei.AI.Attribute("Creativity",Klei.AI.Attribute.Display.Skill);
    public static bool stuck;
    public static string broken;
    static int rolls;
    static readonly Queue<string> given=new Queue<string>();
    static BenchRun.PrintableReader printables;
    static string process="0000000a";
    public static string[] Cards(){rolls++;return (given.Count>0?given.Dequeue():String.Format("Mia {0},+Cuprite*1000,Rob {0},Zoe {0}",rolls)).Split(',');}
    // A name with ! is a Bionic Duplicant, and one with ? has no reactions.
    public static MinionStartingStats Roll(string name){
        var s=new MinionStartingStats{Name=name.TrimEnd('!','?'),personality=new Personality{model=name.EndsWith("!")?GameTags.Minions.Models.Bionic:GameTags.Minions.Models.Standard}};
        foreach(var t in new[]{"Duplicant","<b>Mole Hands</b>","Flatulent"})s.Traits.Add(new Trait{Name=t});
        if(!name.EndsWith("?")){s.stressTrait=new Trait{Name="Ugly Crier"};s.joyTrait=new Trait{Name="<i>Super Productive</i>"};}
        s.skillAptitudes[new Database.SkillGroup{Name="<b>Digging</b>"}]=1;s.skillAptitudes[new Database.SkillGroup{Name="Cooking"}]=0;s.skillAptitudes[new Database.SkillGroup{Name="Art"}]=1;
        return s;
    }
    public static void Arrive(string name,Telepad pod){
        var at=Grid.CellToXY(pod.gameObject.cell);
        Did.It("duplicant "+name+" to "+pod.GetMyWorldId());Person(name,at.x,at.y);
    }
    // cards=<name or +item*amount[*look]>,... are the cards of the next roll. stuck=on|off: no frame ever ends. broken=select|deliver|off. residual=<n>: that card is still selected.
    // pod=<x>,<y> is another Printing Pod, and off=<n> turns one off, on=<n> on. replace=on drops the cards as another building of the game can. load=<8 digits>: the game was
    // loaded again. get_printables|all and choose_printable|<offer>|<choice>|<world> are calls, and state tells how the game is left.
    static bool Printed(BenchRun.Worlds worlds,string q){
        if(q=="state"){
            Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{pauses=Frames.Pauses,open=ImmigrantScreen.instance.gameObject.activeSelf,rolls,people=Components.LiveMinionIdentities.Items.Count,left=Immigration.Instance.left}));
            return true;
        }
        if(q.StartsWith("get_printables|") || q.StartsWith("choose_printable|")){
            printables=printables??new BenchRun.PrintableReader(worlds,Frames.Seconds,process);
            var steps=printables.Start(("s|"+q).Split('|'));
            string text=null;
            try{for(;;){if(!steps.MoveNext())throw new Exception("no answer");text=steps.Current;if(text!=null)break;Frames.Next();}}       // as Host.cs does it
            catch(Exception e){text=Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=e.Message});}
            BenchRun.PrintableReader.Close();
            Console.WriteLine(text);
            return true;
        }
        var p=q.Split('=');
        if(p.Length!=2)return false;
        switch(p[0]){
            case "cards":given.Enqueue(p[1]);break;
            case "stuck":stuck=p[1]=="on";break;
            case "broken":broken=p[1];break;
            case "residual":ImmigrantScreen.instance.Residual(Int32.Parse(p[1]));break;
            case "replace":ImmigrantScreen.instance.Drop();break;
            case "load":process=p[1];printables=null;ImmigrantScreen.instance=new ImmigrantScreen();break;
            case "noscreen":ImmigrantScreen.instance=null;break;
            case "pod":
                var n=p[1].Split(',');
                var pod=Thing("ExobaseHeadquarters","Mini-Pod",Int32.Parse(n[0]),Int32.Parse(n[1]),Box(1,1));
                pod.Add(new Operational());Components.Telepads.Items.Insert(0,pod.Add(new Telepad()));break;
            case "off":case "on":Components.Telepads.Items[Int32.Parse(p[1])].GetComponent<Operational>().IsOperational=p[0]=="on";break;
            case "goods":
                foreach(var g in new[]{"Cuprite:Copper Ore","FieldRation:Nutrient Bar","CustomClothing:Snazzy Suit","Spice:Spice","HatchEgg:Hatchling Egg"}){
                    var k=new GameObject{prefab=true};k.Add(new KSelectable{shown=g.Split(':')[1]});Assets.Goods[g.Split(':')[0]]=k;
                }
                ElementLoader.Solids["Cuprite"]=ElementLoader.All[SimHashes.Cuprite];ElementLoader.Solids["Mist"]=new Element{name="<b>Mist</b>"};break;
            default:return false;
        }
        return true;
    }
}
