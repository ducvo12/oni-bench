// Stand-ins for test_first_night.py: the rooms that the game has found, with what it says is in them, and the object that stays the same for a duplicant's whole life. That the installed
// game has them like this is checked by game/contract.ps1.
using System;
using System.Collections.Generic;
using System.Linq;

public sealed partial class Room {public CavityInfo cavity;public List<KPrefabID> buildings{get{return cavity.buildings;}}}
public sealed partial class CavityInfo {public List<KPrefabID> buildings=new List<KPrefabID>();}
public sealed partial class RoomProber {public List<Room> rooms=new List<Room>();}
public sealed partial class MinionIdentity {public Ref<MinionAssignablesProxy> assignableProxy=new Ref<MinionAssignablesProxy>();}

// Steps for test_first_night.py, with those of Advance.cs:
//   dawn=on                         nothing is left but the duplicants and the Printing Pod, and everybody has a proxy
//   session=<folder>                where ending.json goes
//   evaluate|<seconds>|<duplicants>|<cots>     prints null, or why it cannot start
//   bed=<name>,<x>,<y>[,planned]    a cot, or its blueprint
//   room=<name>,<type>[,<thing>...] what the game has found now. The same name again replaces it, and <type> gone takes it away
//   stores=<name>, fetches=<name>   the duplicant goes into a rocket, or comes out of it as a new object
//   vanishes=<name>                 the object of a duplicant is gone without a death
//   claims=<reason>                 somebody else ends the attempt
//   ended=                          prints ending.json
public static partial class Program {
    static string session;
    static readonly Dictionary<string,Room> rooms=new Dictionary<string,Room>();
    static readonly List<MinionAssignablesProxy> proxies=new List<MinionAssignablesProxy>();
    static bool Judging(BenchRun.Worlds worlds,BenchRun.MapReader reader,string q){
        if(q.StartsWith("evaluate|")){
            var a=q.Split('|');
            wake=wake??new BenchRun.AdvanceWatch(worlds,reader,Alarms(worlds),Time,()=>runs,s=>s.Depth);
            wake.Goal=new BenchRun.Evaluation(Time,session);
            Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(wake.Goal.Begin(Double.Parse(a[1]),Int32.Parse(a[2]),Int32.Parse(a[3]),reader,worlds)));
            return true;
        }
        int at=q.IndexOf('=');
        if(at<0)return false;
        var n=q.Substring(at+1).Split(',');
        switch(q.Substring(0,at)){
            case "dawn":
                foreach(var g in UnityEngine.Object.World.Where(g=>g.name!="Minion" && g.name!="Headquarters").ToArray())Destroy(g);
                foreach(var m in Components.LiveMinionIdentities.Items){Own(m);var about=m.GetComponent<KSelectable>();about.group=about.group??new StatusItemGroup();}
                break;
            case "session":session=q.Substring(at+1);break;
            case "bed":Build("Bed",n[0],Int32.Parse(n[1]),Int32.Parse(n[2]),2,2,n.Length>3,null);break;
            case "room":
                var all=Game.Instance.roomProber.rooms;
                Room old;
                if(rooms.TryGetValue(n[0],out old))all.Remove(old);
                if(n[1]=="gone")break;
                var types=Db.Get().RoomTypes;
                var room=new Room{roomType=n[1]=="Barracks"?types.Barracks:types.Neutral,cavity=new CavityInfo()};
                room.cavity.buildings.AddRange(n.Skip(2).Select(t=>Of(t).GetComponent<KPrefabID>()));
                rooms[n[0]]=room;all.Add(room);
                break;
            case "stores":
                var who=Of(n[0]);var proxy=who.GetComponent<MinionIdentity>().assignableProxy.Get();
                Components.LiveMinionIdentities.Items.Remove(who.GetComponent<MinionIdentity>());
                Destroy(who);
                var inside=Thing("StoredMinion",n[0]+" inside",0,59,Box(1,1));inside.Add(new StoredMinionIdentity{storedName=n[0]});
                proxy.target=inside;
                break;
            case "fetches":
                var same=Of(n[0]+" inside");var kept=proxies.First(p=>p.target==same);
                Destroy(same);
                Person(n[0],20,20);
                var back=Of(n[0]).GetComponent<MinionIdentity>();
                back.assignableProxy.it=kept;kept.target=back.gameObject;
                break;
            case "vanishes":var lost=Of(n[0]);Components.LiveMinionIdentities.Items.Remove(lost.GetComponent<MinionIdentity>());Destroy(lost);break;
            case "claims":Console.WriteLine(BenchRun.Ending.Claim(session,"failure",n[0],"server",null,"\"Größe\"\n")?"true":"false");break;
            case "ended":Console.WriteLine(BenchRun.Ending.There(session)?System.IO.File.ReadAllText(System.IO.Path.Combine(session,BenchRun.Ending.Name)):"null");break;
            default:return false;
        }
        return true;
    }
    static void Own(MinionIdentity m){
        proxies.Add(m.assignableProxy.it=new UnityEngine.GameObject{prefab=true}.Add(new MinionAssignablesProxy{target=m.gameObject}));
    }
}
