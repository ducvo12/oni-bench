using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using Bench;

// What the controller does for the dashboard while an attempt of First Night is paused: pictures of the colony, the hold before time runs, and saves to go back to.
// Controller.cs says when, and the helper does the reading and saving (WorldReader.cs and Checkpoint.cs). ../app/viewer.py reads the files:
//
//   <session>/snapshots/index.jsonl       one line for each picture that stays: start, woke (before the agent decides), decided (its orders are given, before time runs) and final
//                       <n>.json.gz       the picture. live.<n>.json.gz is one of a pause that goes on and is replaced by the next
//   <session>/checkpoints/<k>/            the two newest saves before an advance: colony.sav, copies of what the agent side had at that moment, and checkpoint.json, written last
//                       log.jsonl         every try, with how long it took and how many bytes it has
//   <session>/clock/<kind>.*              see ../agent/scored.py
//   <attempt>/inspect                     manual or auto. The dashboard writes it at any time
//   <attempt>/advance.json, continue      there while the attempt is held before an advance, and the one word that lets this advance begin
//
// Nothing here is within reach of the agent, and nothing of it is in its history.
namespace BenchRun {
    internal sealed class Watcher {
        [DllImport("kernel32")] static extern ulong GetTickCount64();
        static double Tick {get{return GetTickCount64()/1000.0;}}                   // time.monotonic() of Python
        static readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue};
        const int Kept=2;
        readonly Session s;
        readonly string desk,shots,saves;
        string busy,interval;               // the order to the helper that is out, and the file of an interval that goes on
        int order,shot,save,turn;
        double left,clock,want,began;
        string call;
        string live;
        public double Last;                 // when the last picture was asked for

        public Watcher(Session session,string attempt){
            s=session;desk=attempt;
            Directory.CreateDirectory(shots=s.At("snapshots"));Directory.CreateDirectory(saves=s.At("checkpoints"));Directory.CreateDirectory(s.At("clock"));
        }
        public bool Busy {get{return busy!=null;}}
        public bool Overdue {get{return Busy && Session.Now-began>120;}}
        public bool Holding {get;private set;}
        static string N(double v){return v.ToString("0.###",CultureInfo.InvariantCulture);}
        static double Unix {get{return (DateTime.UtcNow-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalSeconds;}}

        // ---- the scored clock
        void Begin(string kind){
            interval=Path.Combine(s.At("clock"),kind+"."+Guid.NewGuid().ToString("N"));
            File.WriteAllText(interval,N(Tick));
        }
        void End(){
            if(interval==null)return;
            File.AppendAllText(interval," "+N(Tick));
            interval=null;
        }

        // ---- pictures and saves. Each is one order to the helper, and Done takes what it has written
        public void Snapshot(int op,string kind,int at,double seconds,double time){
            busy=kind;order=op;turn=at;left=seconds;clock=time;Last=began=Session.Now;
            s.Publish("op."+op,s.Id+"|snapshot|"+kind);
        }
        public void Checkpoint(int op,int at,double seconds,double time,int number,string request){
            Begin("checkpoint");
            busy="checkpoint";order=op;turn=at;left=seconds;clock=time;save++;began=Session.Now;call=json.Serialize(new{number,request});
            s.Publish("op."+op,s.Id+"|checkpoint|checkpoint-"+save+".sav");
        }
        public void Done(Dictionary<string,string> result){
            string what=busy;busy=null;
            double asked=Session.Now-began;
            if(what=="checkpoint"){
                string why=null;
                try{Keep(result,asked);}catch(Exception e){why=e.GetType().Name+". "+e.Message;}
                finally{End();}
                if(why!=null){
                    foreach(string f in Directory.GetFiles(s.Folder,"checkpoint-*.sav"))Try(()=>File.Delete(f));
                    Try(()=>Directory.Delete(Path.Combine(saves,save.ToString()),true));
                    Note(Path.Combine(saves,"log.jsonl"),new{number=save,at=Unix,turn,ok=false,why,seconds=Math.Round(Session.Now-began,3)});
                    Console.WriteLine("Checkpoint "+save+" failed. The attempt goes on, and the earlier ones stay. "+why);
                }
                return;
            }
            try{
                if(result["ok"]!="yes")throw new InvalidDataException(result["outcome"]+". "+result["detail"]);
                string raw=s.At("world."+order);
                shot++;
                bool stays=what!="orders";
                string name=(stays?"":"live.")+shot+".json.gz";
                double from=Session.Now;
                long size=new FileInfo(raw).Length;
                using(var a=File.OpenRead(raw))using(var b=new FileStream(Path.Combine(shots,name+".part"),FileMode.Create,FileAccess.Write))using(var z=new GZipStream(b,CompressionLevel.Optimal))a.CopyTo(z);
                File.Move(Path.Combine(shots,name+".part"),Path.Combine(shots,name));
                Try(()=>File.Delete(raw));
                var line=new{n=shot,kind=what,file=name,at=Math.Round(Unix,3),turn,simulated_seconds_left=Math.Round(left,1),clock=Math.Round(clock,3),raw=size,bytes=new FileInfo(Path.Combine(shots,name)).Length,
                    seconds=new{read=Math.Round(asked,3),pack=Math.Round(Session.Now-from,3)}};
                if(stays)Note(Path.Combine(shots,"index.jsonl"),line);
                else s.Publish(@"snapshots\live.json",json.Serialize(line));
                string old=live;
                live=stays?null:Path.Combine(shots,name);
                if(old!=null)Try(()=>File.Delete(old));
            }catch(Exception e){Note(Path.Combine(shots,"log.jsonl"),new{at=Unix,turn,kind=what,why=e.GetType().Name+". "+e.Message});Console.WriteLine("No picture of the colony ("+what+"). "+e.Message);}
        }
        static void Note(string file,object line){File.AppendAllText(file,json.Serialize(line)+"\n",new UTF8Encoding(false));}
        static void Try(Action what){try{what();}catch(IOException){}catch(UnauthorizedAccessException){}}
        static string Hash(string file){
            using(var h=SHA256.Create())using(var f=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))return BitConverter.ToString(h.ComputeHash(f)).Replace("-","");
        }

        // The save with everything that belongs to the same moment. The agent waits for its advance, so nobody writes any of it now. Only what is proven to be whole counts,
        // and only then the oldest one goes.
        void Keep(Dictionary<string,string> result,double asked){
            if(result["ok"]!="yes")throw new InvalidDataException(result["outcome"]+". "+result["detail"]);
            if(result["clock.before"]!=result["clock.after"])throw new InvalidDataException("The clock has moved");
            var told=json.Deserialize<Dictionary<string,object>>(s.Read("checkpoint."+order));
            string folder=Path.Combine(saves,save.ToString()),colony=Path.Combine(folder,"colony.sav");
            Directory.CreateDirectory(folder);
            File.Move(s.At("checkpoint-"+save+".sav"),colony);
            if(Hash(colony)!=(string)told["sha256"])throw new InvalidDataException("The save on the disk is not what the game has checked");
            var files=new SortedDictionary<string,string>(StringComparer.Ordinal);
            foreach(string name in new[]{"config.json","prompt.txt","accounts.json","simulation.now","map.state","history.lock"})Copy(name,folder,files);
            foreach(string part in new[]{"workspace","clock"})if(Directory.Exists(s.At(part)))
                foreach(string f in Directory.GetFiles(s.At(part),"*",SearchOption.AllDirectories))Copy(f.Substring(s.Folder.Length+1),folder,files);
            string text=json.Serialize(new{number=save,at=Math.Round(Unix,3),monotonic=Tick,session=s.Id,turn,clock,simulated_seconds_left=left,operation=order,pending=json.DeserializeObject(call),save=told,files});
            File.WriteAllText(Path.Combine(folder,"checkpoint.part"),text,new UTF8Encoding(false));
            File.Move(Path.Combine(folder,"checkpoint.part"),Path.Combine(folder,"checkpoint.json"));
            foreach(string old in Directory.GetDirectories(saves).Where(d=>File.Exists(Path.Combine(d,"checkpoint.json"))).OrderByDescending(d=>Int32.Parse(Path.GetFileName(d))).Skip(Kept))Directory.Delete(old,true);
            Note(Path.Combine(saves,"log.jsonl"),new{number=save,at=Unix,turn,ok=true,bytes=told["bytes"],uncompressed=told["uncompressed"],game=told["seconds"],seconds=Math.Round(Session.Now-began,3)});
        }
        void Copy(string name,string folder,SortedDictionary<string,string> files){
            string to=Path.Combine(folder,name);
            if(!File.Exists(s.At(name)))return;
            Directory.CreateDirectory(Path.GetDirectoryName(to));
            string before=Hash(s.At(name));
            File.Copy(s.At(name),to,false);
            if(Hash(to)!=before)throw new InvalidDataException("A copy differs: "+Path.GetFileName(name));
            files.Add(name.Replace('\\','/'),before);
        }

        // ---- the hold before an advance
        bool Manual {get{string f=Path.Combine(desk,"inspect");try{return File.Exists(f) && File.ReadAllText(f).Trim()=="manual";}catch(IOException){return true;}}}
        // Must this advance still wait? One word of the operator lets one advance begin. Without a word nothing does, however long it takes and whoever is connected.
        public bool Waits(int at,double seconds,double all,bool over){
            string go=Path.Combine(desk,"continue"),shown=Path.Combine(desk,"advance.json");
            if(!Holding){
                if(over || !Manual)return false;
                Try(()=>File.Delete(go));                                   // a word for an earlier one
                want=seconds;Holding=true;Begin("inspection");
                File.WriteAllText(shown+".part",json.Serialize(new{since=Math.Round(Unix,1),turn=at,seconds=Math.Round(want,1),left=Math.Round(all,1)}));
                File.Move(shown+".part",shown);
                return true;
            }
            if(!over && Manual && !File.Exists(go))return true;
            Release();
            return false;
        }
        // Also at the end of the attempt, whatever ended it.
        public void Release(){
            End();
            if(!Holding)return;
            Holding=false;
            foreach(string name in new[]{"advance.json","continue"})Try(()=>File.Delete(Path.Combine(desk,name)));
        }
    }
}
