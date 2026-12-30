// Stand-ins for test_research.py: the research tree and the queue, as traced in the installed game (game/contract.ps1).
// Research.GetOrAdd is missing on purpose: it adds a record, and the reader must not need it.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed class ResearchPointInventory {public Dictionary<string,float> PointsByTypeID=new Dictionary<string,float>();}
public sealed class TechItem {
    public string Id,Name;
    public bool done,dlc;                                                       // done: found in a ruin, or simply set by a test
    public Tech ParentTech;
    public bool IsComplete(){return done || ParentTech!=null && ParentTech.IsComplete();}
}
public sealed class Tech {
    public string Id,Name,category;
    public int tier;
    public Vector2 center;
    public List<Tech> requiredTech=new List<Tech>();
    public List<TechItem> unlockedItems=new List<TechItem>();
    public Dictionary<string,float> costsByResearchTypeID=new Dictionary<string,float>();
    public bool IsComplete(){var t=Research.Instance.Get(this);return t!=null && t.IsComplete();}
    public bool ArePrerequisitesComplete(){return requiredTech.All(t=>t.IsComplete());}
}
public sealed class TechInstance {
    public Tech tech;public float part;public bool complete;
    public ResearchPointInventory progressInventory=new ResearchPointInventory();
    public bool IsComplete(){return complete;}
    public float GetTotalPercentageComplete(){
        var costs=tech.costsByResearchTypeID.Where(c=>c.Value>0).ToArray();
        return costs.Length==0?part:costs.Average(c=>Math.Min(1,progressInventory.PointsByTypeID[c.Key]/c.Value));
    }
}
public sealed class ManagementMenu:KMonoBehaviour {public static ManagementMenu Instance;ResearchScreen researchScreen;public ManagementMenu(ResearchScreen s){researchScreen=s;}}
public sealed class ResearchScreen:KMonoBehaviour {
    Dictionary<Tech,object> entryMap;
    public void Open(){entryMap=new Dictionary<Tech,object>();}
    public void CancelResearch(){Did.All.Add("CancelResearch "+entryMap.Count);}
}
public sealed class Research {
    public static readonly Research Instance=new Research();
    static readonly string[] types={"basic","advanced","space","nuclear","orbital"};
    public readonly List<TechInstance> techs=new List<TechInstance>();
    public readonly List<string> stations=new List<string>();
    TechInstance activeResearch;public TechInstance active{get{return activeResearch;}set{activeResearch=value;}}
    List<TechInstance> queued=new List<TechInstance>();
    public TechInstance GetActiveResearch(){return active;}
    public TechInstance Get(Tech tech){return techs.FirstOrDefault(t=>t.tech==tech);}
    public List<TechInstance> GetResearchQueue(){return new List<TechInstance>(queued);}
    public TechInstance Known(Tech tech){
        var t=Get(tech);
        if(t==null){techs.Add(t=new TechInstance{tech=tech});foreach(var type in types)t.progressInventory.PointsByTypeID[type]=0;}
        return t;
    }
    // Like the game, this ends in an error when nothing is being researched.
    public string GetMissingResearchBuildingName(){
        foreach(var cost in active.tech.costsByResearchTypeID)if(cost.Value>0 && !stations.Contains(cost.Key))return "<link=\"X\">"+Program.Stations[cost.Key]+"</link>";
        return null;
    }
    void Queue(Tech tech){
        var t=Known(tech);
        if(!t.IsComplete() && !queued.Contains(t))queued.Add(t);
        tech.requiredTech.ForEach(Queue);
    }
    public void SetActiveResearch(Tech tech,bool clearQueue=false){
        Did.All.Add("SetActiveResearch "+tech.Id+" "+clearQueue);
        if(clearQueue)queued.Clear();
        active=null;
        Queue(tech);
        if(queued.Count>0){queued=queued.OrderBy(t=>t.tech.tier).ToList();active=queued[0];}
    }
    public void Finish(){
        active.complete=true;queued.Remove(active);
        active=queued.FirstOrDefault();
    }
}
public sealed class TechTreeTitle {public string Name;public Vector2 center;}
namespace Database {
    // one: what every recipe needs in test_configure.py
    public sealed class Techs {public readonly Tech one=new Tech();public readonly List<Tech> resources=new List<Tech>();public Tech Get(string id){return one;}}
}
public sealed partial class Db {
    public ResourceSet<TechItem> TechItems=new ResourceSet<TechItem>();
    public Database.Techs Techs=new Database.Techs();
    public ResourceSet<TechTreeTitle> TechTreeTitles=new ResourceSet<TechTreeTitle>();
}
public static partial class Program {
    public static readonly Dictionary<string,string> Stations=new Dictionary<string,string>{{"basic","Research Station"},{"advanced","Super Computer"},{"space","Virtual Planetarium"},{"nuclear","Materials Study Terminal"},{"orbital","Virtual Planetarium"}};
    static void Branch(string id,string name,float y){Db.Get().TechTreeTitles.all.Add(id,new TechTreeTitle{Name="<b>"+name+"</b>",center=new Vector2(0,y)});}
    // costs: <type>:<points> with a space between. needs: IDs. gives: <building ID>:<name>
    static Tech Learn(string id,string name,string branch,int tier,float y,string costs,string needs,string gives){
        var t=new Tech{Id=id,Name="<link=\"X\">"+name+"</link>",category=branch,tier=tier,center=new Vector2(tier*350,y)};
        foreach(var c in costs.Split(' '))t.costsByResearchTypeID.Add(c.Split(':')[0],F(c.Split(':')[1]));
        foreach(var n in needs.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries))t.requiredTech.Add(Db.Get().Techs.resources.First(r=>r.Id==n));
        foreach(var g in gives.Split(',')){
            var item=Db.Get().TechItems.TryGet(g.Split(':')[0]);
            if(item==null)Db.Get().TechItems.all.Add(g.Split(':')[0],item=new TechItem{Id=g.Split(':')[0]});
            item.Name="<link=\"X\">"+g.Split(':')[1]+"</link>";item.ParentTech=t;
            t.unlockedItems.Add(item);
        }
        Db.Get().Techs.resources.Add(t);
        return t;
    }
    // Basic Farming leads to Meal Preparation. Employment needs two technologies of different branches, one of them with a prerequisite of its own.
    static void Tree(bool spaced){
        Branch("Power","Power",300);Branch("Food","Food",900);Branch("Colony","Colony Development",100);
        Learn("Smarter","Advanced Research","Colony",1,90,"basic:20 advanced:0","","GlassTile:Window Tile,Beach:Beach Chair");
        Learn("Farming","Basic Farming","Food",1,880,"basic:20","","Electrolyzer:Electrolyzer");
        Learn("Meals","Meal Preparation","Food",2,860,"basic:35 advanced:0","Farming","CookingStation:Electric Grill,Fridge:Refrigerator");
        Learn("Ranch","Ranching","Food",2,920,"basic:30","Farming","Feeder:Critter Feeder").unlockedItems.Add(new TechItem{Id="Elsewhere",Name="Elsewhere",dlc=true});
        Learn("Grid","Power Regulation","Power",1,310,"basic:15","","Transformer:Transformer");
        Learn("Jobs","Employment","Colony",3,80,"basic:50 advanced:40","Smarter Meals","Fridge2:Printing Pod Upgrade");
        Learn("Far","Celestial Detection","Colony",4,70,spaced?"basic:70 advanced:50 nuclear:30 orbital:12.5":"basic:70 advanced:50 space:200","Jobs","LaunchPad:Rocket Platform");
        Db.Get().Techs.resources.Reverse();                                     // the game's own screen sorts this list again
    }
    static Tech Called(string name){return Db.Get().Techs.resources.First(t=>t.Name.Contains(">"+name+"<"));}
    // research=<spaced or base> makes the tree. points=<technology>,<type>,<amount>. learned=<technology>. station=<type>. finish=now ends the active one.
    // tree=<made or opened> is the research screen, which the game makes first and fills when it is opened.
    // get_research and set_research|<name> are calls.
    static bool Researched(string q){
        if(q=="get_research"){
            Watch.On=true;
            string text=new BenchRun.ResearchReader().Read();
            Watch.On=false;
            Console.WriteLine(text);
            return true;
        }
        if(q.StartsWith("set_research|")){Console.WriteLine(BenchRun.ResearchOrder.Give(("s|"+q).Split('|')));return true;}
        var p=q.Split('=');
        if(p.Length!=2)return false;
        var n=p[1].Split(',');
        switch(p[0]){
            case "research":Tree(n[0]=="spaced");return true;
            case "points":Research.Instance.Known(Called(n[0])).progressInventory.PointsByTypeID[n[1]]=F(n[2]);return true;
            case "learned":Research.Instance.Known(Called(n[0])).complete=true;return true;
            case "station":Research.Instance.stations.Add(n[0]);return true;
            case "tree":
                var screen=new ResearchScreen();
                if(n[0]=="opened")screen.Open();
                ManagementMenu.Instance=new ManagementMenu(screen);return true;
            case "finish":Research.Instance.Finish();return true;
        }
        return false;
    }
}
