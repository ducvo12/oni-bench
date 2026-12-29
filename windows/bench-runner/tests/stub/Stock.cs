// Stand-ins for test_resources.py: the Resources screen and what the game counts for it, as traced in the installed game (game/contract.ps1).
// Total and Reserved, and the world that the game shows, are missing on purpose: the reader must not need them.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

public sealed class TagSet:IEnumerable<Tag> {
    readonly List<Tag> tags;
    public TagSet(params string[] names){tags=names.Select(n=>new Tag(n)).ToList();}
    public IEnumerator<Tag> GetEnumerator(){return tags.GetEnumerator();}
    IEnumerator IEnumerable.GetEnumerator(){return GetEnumerator();}
}
public static partial class GameTags {
    public static readonly TagSet MaterialCategories=new TagSet("Metal","BuildableRaw","Liquid","Breathable","Agriculture","Other"),CalorieCategories=new TagSet("Edible"),
        UnitCategories=new TagSet("Seed","Clothes","Other");
}
public sealed partial class WorldContainer {
    public readonly Dictionary<string,float> reserved=new Dictionary<string,float>(),foods=new Dictionary<string,float>();
    public bool HasValidCount=true;
    int Parent{get{return id==3?0:id;}}                                 // the rocket stands on the home planetoid
    public float GetAmount(Tag t,bool related){                         // related: a planetoid together with its rockets, as in the construction menu but not in the screen
        if(related)return ClusterManager.Instance.WorldContainers.Where(w=>w.Parent==Parent).Sum(w=>w.GetAmount(t,false));
        float all,kept;stock.TryGetValue(t.Name,out all);reserved.TryGetValue(t.Name,out kept);
        return Math.Max(0,all-kept);
    }
}
public sealed class RationTracker:WorldResourceAmountTracker<RationTracker> {
    public float CountAmountForItemWithID(string id,WorldContainer inventory,bool reachable){float v;return !reachable?-1:inventory.foods.TryGetValue(id,out v)?v:0;}
}
public sealed class AllResourcesScreen:KMonoBehaviour {
    sealed class ResourceRow {}
    public static AllResourcesScreen Instance;
    Dictionary<Tag,ResourceRow> resourceRows=new Dictionary<Tag,ResourceRow>();
    public void Show(string tag){resourceRows.Add(tag,new ResourceRow());}
}
public static class StockExtensions {
    public static string ProperNameStripLink(this Tag t){
        switch(t.Name){
            case "BuildableRaw":return "Raw Mineral";case "Metal":return "Metal Ore";case "Breathable":return "Breathable Gas";case "Clothes":return "Clothing";case "Edible":return "Edible";
            case "OxygenMask":return "Oxygen Mask";case "Seed":return "Seeds";
        }
        return BenchRun.MapReader.Clean(t.ProperName());
    }
}

public static partial class Program {
    // know=<category>,<resource>... in the order of discovery. have, reserve, eat: <world>,<tag>,<amount>. uncounted=<world>. screen=<tag>,<tag>...
    // resources|<world> is a reading.
    static bool Stocked(BenchRun.Worlds worlds,string what){
        if(what.StartsWith("resources|")){
            Watch.On=true;
            string text=new BenchRun.ResourceReader(worlds).Read(("s|get_"+what).Split('|'));
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        var p=what.Split('=');
        if(p.Length==1)return false;
        var n=p[1].Split(',');
        Func<WorldContainer> world=()=>ClusterManager.Instance.WorldContainers.First(w=>w.id==Int32.Parse(n[0]));
        Func<float> amount=()=>Single.Parse(n[2],System.Globalization.CultureInfo.InvariantCulture);
        switch(p[0]){
            case "know":
                HashSet<Tag> known;
                if(!DiscoveredResources.Instance.Known.TryGetValue(n[0],out known))DiscoveredResources.Instance.Known.Add(n[0],known=new HashSet<Tag>());
                foreach(var tag in n.Skip(1))known.Add(tag);
                return true;
            case "have":world().stock[n[1]]=amount();return true;
            case "reserve":world().reserved[n[1]]=amount();return true;
            case "eat":world().foods[n[1]]=amount();world().food=world().foods.Values.Sum();return true;
            case "uncounted":world().HasValidCount=false;return true;
            case "screen":
                AllResourcesScreen.Instance=new UnityEngine.GameObject().Add(new AllResourcesScreen());
                foreach(var tag in n)AllResourcesScreen.Instance.Show(tag);
                return true;
        }
        return false;
    }
}
