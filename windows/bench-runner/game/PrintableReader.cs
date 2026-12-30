using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Klei.AI;
using Newtonsoft.Json;
using UnityEngine;

// The offer of the Printing Pod, for get_printables and choose_printable. The game rolls the cards when its own selection screen opens for the first time, one
// frame later, and keeps them while the offer is open. So the first reading opens that screen as the button of the pod does, waits for every card, notes what
// the cards show and closes it again. Later readings give what was noted, while the screen still has the very same cards. Nothing is ever rolled here.
//
// The screen pauses the game once more while it is open. Both calls take several frames, and Host.cs asks for the next step in each of them. A step gives
// null while the call waits, and then the answer. After any fault Host.cs closes the screen.
namespace BenchRun {
    internal sealed class PrintableReader {
        internal sealed class Card {public ITelepadDeliverableContainer Box;public ITelepadDeliverable Goods;public string Type;public object Shown;}
        static readonly FieldInfo boxes=MapReader.Field(typeof(CharacterSelectionController),"containers"),preview=MapReader.Field(typeof(CharacterContainer),"animController");
        internal readonly Worlds Worlds;
        readonly Func<double> now;
        readonly string process;
        int number;
        Card[] cards;
        // name: 8 hexadecimal digits that no other process of the game has, so an offer from before a load is never taken for one of now
        public PrintableReader(Worlds shared,Func<double> clock,string name){Worlds=shared;now=clock;process=name;}

        // <session>|get_printables|all or <session>|choose_printable|<offer>|<number of the card or reject>|<world, or 0 to reject>
        public IEnumerator<string> Start(string[] q){return q[1]=="choose_printable"?PrintableOrder.Give(this,q):Get();}

        IEnumerator<string> Get(){
            var pod=Pods().OrderBy(p=>p.GetMyWorldId()==Worlds.Find(1).id?0:1).FirstOrDefault();
            if(!Open || !pod){
                yield return JsonConvert.SerializeObject(new{available=false,next=StatusReader.Cooldown()});
                yield break;
            }
            if(!Current()){
                // Only cards of this very opening can be read in full. Older ones are left from an opening that failed.
                if(Boxes().Length>0)throw new InvalidOperationException("The native cards of this offer were not read when they were new");
                ImmigrantScreen.InitializeImmigrantScreen(pod);
                var wait=Wait();
                while(!Boxes().Any() || !Boxes().All(Generated)){
                    if(wait.Over())throw new TimeoutException("The game did not generate its native cards. They need the end of a drawn frame (WaitForEndOfFrame)");
                    yield return null;
                }
                for(int i=0;i<Settle;i++)yield return null;                             // the attributes come a frame after the rest
                var read=Boxes().Select(Read).ToArray();
                Close();
                if(!Same(read))throw new InvalidOperationException("The native cards changed while they were read");
                cards=read;number++;
            }
            yield return JsonConvert.SerializeObject(new{available=true,offer=Key,options=cards.Select(c=>c.Shown)});
        }

        // ---- the offer
        internal const int Settle=5;
        string Key{get{return "o0:offer:"+process+":"+number;}}
        static bool Open{get{return Immigration.Instance.ImmigrantsAvailable && !(GameFlowManager.Instance && GameFlowManager.Instance.IsGameOver());}}
        // Pods whose button for this screen can be clicked now.
        internal static IEnumerable<Telepad> Pods(){
            return Components.Telepads.Items.Where(t=>t && t.GetComponent<Operational>() && t.GetComponent<Operational>().IsOperational);
        }
        internal static ImmigrantScreen Screen{get{
            var s=ImmigrantScreen.instance;
            if(!s)throw new InvalidOperationException("The game has no screen for the Printing Pod");
            return s;
        }}
        // Safe at any time
        internal static void Close(){
            var s=ImmigrantScreen.instance;
            if(s && s.gameObject.activeSelf)s.Deactivate();
        }
        // The cards on the screen from left to right. Packages are put between the duplicants only there, not in the game's list.
        static ITelepadDeliverableContainer[] Boxes(){
            var all=(List<ITelepadDeliverableContainer>)boxes.GetValue(Screen);
            return all==null?new ITelepadDeliverableContainer[0]:all.OrderBy(b=>b.GetGameObject().transform.GetSiblingIndex()).ToArray();
        }
        static ITelepadDeliverable Goods(ITelepadDeliverableContainer box){
            var who=box as CharacterContainer;
            return who!=null?(ITelepadDeliverable)who.Stats:((CarePackageContainer)box).carePackageInstanceData;
        }
        static bool Same(Card[] known){
            var there=Boxes();
            return there.Length==known.Length && there.Select((b,i)=>ReferenceEquals(b,known[i].Box) && ReferenceEquals(Goods(b),known[i].Goods)).All(same=>same);
        }
        bool Current(){return cards!=null && Open && Same(cards);}
        // The cards of this offer, or null if it is over or another one.
        internal Card[] Find(string key){return key==Key && Current()?cards:null;}
        internal void Forget(){cards=null;}

        // ---- what a card shows
        static bool Generated(ITelepadDeliverableContainer box){
            var who=box as CharacterContainer;
            return Goods(box)!=null && (who==null || Preview(who));
        }
        static Component Preview(CharacterContainer who){return (Component)preview.GetValue(who);}
        static string Clean(string s){return MapReader.Clean(s);}
        static Card Read(ITelepadDeliverableContainer box){
            var who=box as CharacterContainer;
            var c=new Card{Box=box,Goods=Goods(box)};
            if(who==null){
                var package=((CarePackageContainer)box).carePackageInstanceData;
                string unit;
                float amount=Amount(package.info,out unit);
                c.Type="care_package";c.Shown=new{type=c.Type,item=Item(package),quantity=StatusReader.Shown(amount,"0.#"),unit};
                return c;
            }
            var s=who.Stats;
            if(s.personality.model==GameTags.Minions.Models.Bionic){c.Type="bionic_dupe";c.Shown=new{type=c.Type,name=Clean(s.Name)};return c;}
            c.Type="dupe";
            c.Shown=new{type=c.Type,name=Clean(s.Name),interests=s.skillAptitudes.Where(a=>a.Value!=0).Select(a=>Clean(a.Key.Name)),
                attributes=Preview(who).gameObject.GetAttributes().AttributeTable.Where(a=>a.Attribute.ShowInUI==Klei.AI.Attribute.Display.Skill).Select(a=>new{name=Clean(a.Attribute.Name),value=StatusReader.Shown(a.GetTotalValue(),"0.#")})
                    .OrderBy(a=>a.name,StringComparer.Ordinal),
                traits=s.Traits.Skip(1).Select(t=>Clean(t.GetName())),                       // the first one is what every duplicant has, and no card shows it
                stress=s.stressTrait==null?null:Clean(s.stressTrait.GetName()),joy=s.joyTrait==null?null:Clean(s.joyTrait.GetName())};
            return c;
        }
        // As CarePackageContainer.GetSpawnableName and GetSpawnableQuantityOnly
        static string Item(CarePackageContainer.CarePackageInstanceData package){
            var prefab=Assets.TryGetPrefab(package.info.id.ToTag());
            if(prefab)return MapReader.Label(String.IsNullOrEmpty(package.facadeID)?prefab.GetProperName():EquippableFacade.GetNameOverride(package.info.id,package.facadeID));
            var element=ElementLoader.GetElement(package.info.id.ToTag());
            return MapReader.Label(element==null?null:element.name);
        }
        static float Amount(CarePackageInfo info,out string unit){
            unit="kg";
            if(ElementLoader.GetElement(info.id.ToTag())!=null)return info.quantity;
            var food=EdiblesManager.GetFoodInfo(info.id);
            unit=food!=null && food.CaloriesPerUnit>0?"kcal":"units";
            return unit=="kcal"?food.CaloriesPerUnit*info.quantity/1000:info.quantity;
        }

        // How long a call waits for the game: some seconds and some frames, but never as long as the runner, which gives up after 40 seconds.
        internal sealed class Patience {
            readonly Func<double> now;
            readonly double since;
            int frames;
            public Patience(Func<double> clock){now=clock;since=clock();}
            public bool Over(){double t=now()-since;return ++frames>120 && t>8 || t>15;}
        }
        internal Patience Wait(){return new Patience(now);}
    }

    // choose_printable, and the only place that takes or rejects an offer. It opens the screen again at the pod that is to deliver, and clicks what a player clicks.
    internal static class PrintableOrder {
        static readonly FieldInfo picked=Field(typeof(CharacterSelectionController),"selectedDeliverables"),proceed=Field(typeof(CharacterSelectionController),"proceedButton"),
            reject=Field(typeof(ImmigrantScreen),"rejectButton"),confirm=Field(typeof(ImmigrantScreen),"confirmRejectionBtn");
        static FieldInfo Field(Type type,string name){return MapReader.Field(type,name);}

        public static IEnumerator<string> Give(PrintableReader reader,string[] q){
            var cards=reader.Find(q[2]);
            PrintableReader.Card card=null;
            Telepad pod=null;
            string no=cards==null?"offer_expired":null;
            if(no==null && q[3]!="reject"){
                int n=Int32.Parse(q[3]);
                card=n<=cards.Length?cards[n-1]:null;
                no=card==null?"invalid_choice":card.Type=="bionic_dupe"?"bionic_not_supported":null;
            }
            if(no==null){
                var world=card==null?null:reader.Worlds.Find(Int32.Parse(q[4]));
                pod=PrintableReader.Pods().FirstOrDefault(p=>card==null || world && p.GetMyWorldId()==world.id);
                no=card!=null && !world?"world_unavailable":!pod?"no_printing_pod":null;
            }
            if(no!=null){yield return No(no);yield break;}

            int people=Components.LiveMinionIdentities.Items.Count;
            ImmigrantScreen.InitializeImmigrantScreen(pod);                             // with its cards still there it rolls nothing
            for(int i=0;i<PrintableReader.Settle;i++)yield return null;
            if(reader.Find(q[2])!=cards || PrintableReader.Screen.Telepad!=pod){PrintableReader.Close();yield return No("offer_expired");yield break;}
            var screen=PrintableReader.Screen;
            // What is still selected from before goes first. The game itself would refuse a second selection with an error.
            foreach(var c in cards)if(screen.IsSelected(c.Goods))c.Box.DeselectDeliverable();
            var chosen=(List<ITelepadDeliverable>)picked.GetValue(screen);
            if(chosen.Count!=0)throw new InvalidOperationException("Something else is selected");
            if(card==null){
                Click(screen,reject);
                Click(screen,confirm);
            }else{
                card.Box.SelectDeliverable();
                if(chosen.Count!=1 || !ReferenceEquals(chosen[0],card.Goods))throw new InvalidOperationException("The game selected something else");
                Click(screen,proceed);
            }
            reader.Forget();
            // The new duplicant counts from a later frame on.
            var wait=reader.Wait();
            while(Immigration.Instance.ImmigrantsAvailable || screen.gameObject.activeSelf || card!=null && card.Type=="dupe" && Components.LiveMinionIdentities.Items.Count<=people){
                if(wait.Over())throw new TimeoutException("The game did not take the choice");
                yield return null;
            }
            yield return JsonConvert.SerializeObject(new{accepted=true});
        }
        static void Click(ImmigrantScreen screen,FieldInfo which){
            var button=(KButton)which.GetValue(screen);
            if(!button || !button.isInteractable)throw new InvalidOperationException("Cannot click "+which.Name);
            button.SignalClick(KKeyCode.Mouse0);
        }
        static string No(string error){return JsonConvert.SerializeObject(new{error});}
    }
}
