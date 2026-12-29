using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Newtonsoft.Json;

// Private, one-frame reading for get_resources: the rows and the Available column of the Resources screen, without opening it. Nothing is changed.
// The screen shows the world that the player looks at. This reads the inventory of the asked world in the same way. The amounts are the numbers that
// the screen gets, and the agent side rounds them as the screen does. contract.ps1 checks the installed game for all of this.
namespace BenchRun {
    internal sealed class ResourceReader {
        static readonly FieldInfo onScreen=MapReader.Field(typeof(AllResourcesScreen),"resourceRows");
        readonly Worlds worlds;
        public ResourceReader(Worlds shared){worlds=shared;}

        // <session>|get_resources|<world>. Rows are [category, resource or null for the category itself, amount, unit]. An amount is null while the screen
        // shows "...", which is until the game has counted the world's items for the first time.
        public string Read(string[] q){
            var world=worlds.Find(Int32.Parse(q[2]));
            if(!world)return "{}";
            var stock=world.worldInventory;
            var food=WorldResourceAmountTracker<RationTracker>.Get();
            var order=Order();
            var taken=new HashSet<Tag>();
            var blocks=new List<KeyValuePair<string,List<object[]>>>();                             // a category with its resources
            Action<TagSet,string,Func<Tag,float>,Func<Tag,float>> add=(categories,unit,whole,part)=>{
                foreach(Tag category in categories){
                    // A category without a discovered resource has no row. A resource with two categories has one, in the first.
                    var known=DiscoveredResources.Instance.GetDiscoveredResourcesFromTag(category);
                    if(known.Count==0)continue;
                    string name=Name(category);
                    var block=new List<object[]>{new object[]{name,null,stock.HasValidCount?(object)whole(category):null,unit}};
                    int place;
                    foreach(Tag tag in known.Where(taken.Add).ToArray().OrderBy(t=>order.TryGetValue(t,out place)?place:Int32.MaxValue))
                        block.Add(new object[]{name,Name(tag),stock.HasValidCount?(object)part(tag):null,unit});
                    blocks.Add(new KeyValuePair<string,List<object[]>>(name,block));
                }
            };
            Func<Tag,float> amount=t=>stock.GetAmount(t,false);                                    // without what is reserved, never below zero
            add(GameTags.MaterialCategories,"kg",amount,amount);
            add(GameTags.CalorieCategories,"cal",t=>food.CountAmount(null,stock,true),t=>food.CountAmountForItemWithID(t.Name,stock,true));
            add(GameTags.UnitCategories,"units",amount,amount);
            return JsonConvert.SerializeObject(new{rows=blocks.OrderBy(b=>b.Key).SelectMany(b=>b.Value)});
        }
        // The screen adds the row of a new discovery at the end of its category. After a game was loaded that is the order of the discoveries too, but they
        // are in a set, which can put a new one into a gap. Without the screen, the set is what a new one would be made from.
        static Dictionary<Tag,int> Order(){
            var screen=AllResourcesScreen.Instance;
            var order=new Dictionary<Tag,int>();
            if(screen)foreach(Tag tag in ((IDictionary)onScreen.GetValue(screen)).Keys)order.Add(tag,order.Count);
            return order;
        }
        static string Name(Tag tag){return MapReader.Clean(tag.ProperNameStripLink());}
    }
}
