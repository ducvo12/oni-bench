using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// Judges First Night after every update of the game, so also inside a long advance: have all duplicants survived who were alive at the start, and is there one Barracks with enough finished cots? The rules
// are in research/mcp-design.md, but any colony can be a start: whoever lives in it, whatever it has been ordered to do, and also if it has what is wanted already. Nothing here changes the game, and nothing of it is told to the agent.
//
// What a room is, what it contains and what type it has is what ONI itself has found. It looks again once per second after something has changed (RoomProber.Sim1000ms), so a cot counts
// at most a second after it was finished. The update in which the clock reaches the limit is the last one that counts.
namespace BenchRun {
    internal sealed class Evaluation {
        const string Cot="Bed";
        const double Tolerance=.001;                                // clocks go through text with six decimals between the helper and the controller
        readonly Func<double> clock;
        readonly string folder;
        MinionAssignablesProxy[] originals;                         // the same object for a duplicant's whole life, also inside a rocket
        double start,limit;
        int cots;
        public Evaluation(Func<double> time,string session){clock=time;folder=session;}

        public bool Over {get;private set;}                         // no more time, whoever has ended the attempt

        // Null, or why nothing can be evaluated with this colony. The time counts from here, and the first look is now, so an attempt can be over at 0 seconds.
        // people: how many the controller has seen in the paused colony. Those inside a rocket are not among them, but they are originals too.
        public string Begin(double seconds,int people,int wanted){
            var alive=Components.LiveMinionIdentities.Items.Where(m=>m).ToArray();
            if(alive.Length!=people)return "there are "+alive.Length+" duplicants instead of "+people;
            var inside=Components.MinionStorages.Items.Where(s=>s).SelectMany(s=>s.GetStoredMinionInfo()).Select(i=>i.serializedMinion==null?null:i.serializedMinion.Get<StoredMinionIdentity>()).Where(m=>m);
            originals=alive.Select(m=>m.assignableProxy.Get()).Concat(inside.Select(m=>m.assignableProxy.Get())).ToArray();
            if(originals.Any(p=>!p) || originals.Distinct().Count()!=originals.Length || originals.Any(Dead))return "the duplicants cannot be told apart";
            cots=wanted;start=clock();limit=start+seconds;
            Ended();
            return null;
        }

        // Is the attempt over? Called at the start and after every update while time runs.
        public bool Ended(){
            if(Over || Ending.There(folder))return Over=true;
            string reason,detail;
            double? used=null;
            try{
                used=Math.Round(clock()-start,3);
                reason=Verdict(out detail);
            }catch(Exception e){reason="evaluator_failure";detail=e.GetType().Name+". "+e.Message;}
            if(reason==null)return false;
            Ending.Claim(folder,reason=="barracks_completed"?"success":reason=="evaluator_failure"?"invalid":"failure",reason,"game",used,detail);
            return Over=true;
        }
        // All of them have to live for a success, so a death comes first.
        string Verdict(out string detail){
            var dead=originals.Where(Dead).ToArray();
            if(dead.Length>0){detail=String.Join(", ",dead.Select(p=>MapReader.Clean(p.GetTargetGameObject().GetComponent<KSelectable>().GetName())).ToArray());return "duplicant_death";}
            var room=Rooms().FirstOrDefault(r=>r.Length>=cots);
            if(room!=null){detail="cots at "+String.Join(" ",room.Select(b=>{var at=Grid.CellToXY(Grid.PosToCell(b));return at.x+","+at.y;}).ToArray());return "barracks_completed";}
            detail=null;
            return clock()>=limit-Tolerance?"simulation_deadline":null;
        }
        // Dead is what the game calls dead. Somebody who is dying or incapacitated can still be saved, or not.
        static bool Dead(MinionAssignablesProxy original){
            var who=original?original.GetTargetGameObject():null;
            if(!who)throw new InvalidOperationException("an original duplicant is neither alive nor dead");
            if(!who.GetComponent<MinionIdentity>() && !who.GetComponent<StoredMinionIdentity>())throw new InvalidOperationException("an original duplicant is something else");
            return who.GetComponent<KPrefabID>().HasTag(GameTags.Dead);
        }
        // The finished cots of every Barracks, each once. They are told apart by their objects: for ONI two KPrefabID are equal if they are of the same type, so among those all cots would be one.
        static IEnumerable<GameObject[]> Rooms(){
            var barracks=Db.Get().RoomTypes.Barracks;
            return Game.Instance.roomProber.rooms.Where(r=>r.roomType==barracks).Select(r=>r.buildings.Where(b=>b && Finished(b)).Select(b=>b.gameObject).Distinct().ToArray());
        }
        static bool Finished(KPrefabID thing){
            var building=thing.GetComponent<BuildingComplete>();
            return building && building.Def.PrefabID==Cot;
        }
    }
}
