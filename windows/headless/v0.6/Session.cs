using System;
using System.IO;
using System.Globalization;
using System.Diagnostics;
using System.Text;

namespace Bench {
    // File mailbox shared by Windows .NET Framework and Unity Mono. No listener,
    // arbitrary paths or executable commands cross the boundary.
    internal sealed class Session {
        // Steam starts the game in its own environment. Identify the session
        // by its unique log path, never by the newest folder or process name.
        public static Session FromArgs(string[] args){
            bool batch=false,headless=false;
            string log=null;
            for(int i=0;i<args.Length;i++){
                string arg=args[i].ToLowerInvariant();
                if(arg=="-batchmode")batch=true;
                if(arg=="-nographics")headless=true;
                if(arg=="-logfile"){
                    if(log!=null || i+1>=args.Length)return null;
                    log=args[++i].Replace('/','\\');
                }
            }
            if(!batch || !headless || log==null)return null;
            string prefix=Root+"\\";
            if(!log.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)||log.Length!=prefix.Length+32+11)return null;
            Guid id;
            if(!Guid.TryParseExact(log.Substring(prefix.Length,32),"N",out id))return null;
            var s=new Session(id.ToString("N"));
            return String.Equals(log,s.At("Player.log"),StringComparison.OrdinalIgnoreCase)?s:null;
        }
#if TEST
        public static readonly string Root=Path.Combine(Environment.CurrentDirectory,"offline-"+Guid.NewGuid().ToString("N"));
#else
        public static readonly string Root = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.UserProfile),"ONI-Bench","BenchRunnerLogs");
#endif
        public readonly string Id, Folder, Input, Partial, Output;
        public static readonly CultureInfo Ci=CultureInfo.InvariantCulture;
        public static double Now {get {return Stopwatch.GetTimestamp()/(double)Stopwatch.Frequency;}}
        public static string F(double n){return n.ToString("0.000000",Ci);}
        public string At(string name){return Path.Combine(Folder,name);}
        public bool Cancelled {get{return File.Exists(At("stop"));}}
        public Session(string id) {
            if(Guid.ParseExact(id,"N").ToString("N")!=id)throw new InvalidDataException("Invalid session ID");
            Id=id; Folder=Path.Combine(Root,id); Input=At("Input.sav");
            Partial=At("Pending.sav"); Output=At("Bench-"+id.Substring(0,10)+".sav");
        }
        public void Validate(){
            foreach(string p in new[]{Root,Folder})
                if(!Directory.Exists(p)||(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)
                    throw new IOException("Unsafe or missing session directory");
        }
        public static void CopyInput(string path,string destination){
            if(!String.Equals(Path.GetExtension(path),".sav",StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Select a .sav file");
            using(var input=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read)){
                if(input.Length<16)throw new InvalidDataException("Incomplete save");
                using(var output=new FileStream(destination,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    input.CopyTo(output);output.Flush(true);
                }
            }
        }
        public static Session Create(string path){
            var s=new Session(Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(s.Folder); s.Validate();
            if(path!=null)CopyInput(path,s.Input);
            File.WriteAllText(s.At("mode"),path==null?"probe":"colony");
            s.Pulse();
            return s;
        }
        public void Pulse(){
            File.WriteAllText(At("heartbeat"),"1");
        }
        public bool Fresh(string file,double seconds){
            double age=(System.DateTime.UtcNow-File.GetLastWriteTimeUtc(At(file))).TotalSeconds;
            return age>=-1 && age<seconds;
        }
        const int InUse=unchecked((int)0x80070020);     // ERROR_SHARING_VIOLATION
        const double Patience=.25;
        // A reader or a virus scanner can have either file open for a moment, and then Windows refuses. Only that is tried again, and not for long: the game waits meanwhile.
        public void Publish(string name,string value){
            string tmp=At(name+".new"),dst=At(name);
            double until=Now+Patience;
            while(true)
                try{
                    File.WriteAllText(tmp,value,new UTF8Encoding(false));
                    if(File.Exists(dst))File.Replace(tmp,dst,null);
                    else File.Move(tmp,dst);
                    return;
                }catch(IOException e){
                    if(e.HResult!=InUse || Now>=until)throw;
                    System.Threading.Thread.Sleep(5);
                }
        }
        public string Read(string file){
            using(var f=new FileStream(At(file),FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
            using(var r=new StreamReader(f))return r.ReadToEnd();
        }
        public void Send(string value){
            if(File.Exists(At("command")))throw new IOException("Waiting for previous command");
            File.WriteAllText(At("next"),value);
            File.Move(At("next"),At("command"));
        }
        public string Take(){
            if(!File.Exists(At("command")))return null;
            string value=Read("command");
            bool fresh=Fresh("command",4);
            File.Delete(At("command"));
            return fresh?value:"expired";
        }
        public static readonly int[] Rates={1,2,3,6,10};
        public const string Standard="Standard", Substepping="Substepping", Uncapped="Uncapped";
        public static bool Advance(string command,out int seconds,out int speed,out string mode){
            seconds=speed=0;string[] a=command.Split(' ');
            mode=a.Length==4?a[3]:Standard;
            return (a.Length==3 || a.Length==4) && a[0]=="advance" &&
                int.TryParse(a[1],NumberStyles.None,Ci,out seconds) && seconds>=1 && seconds<=600 &&
                int.TryParse(a[2],NumberStyles.None,Ci,out speed) && Array.IndexOf(Rates,speed)>=0 &&
                (mode==Standard || mode==Substepping || (mode==Uncapped && speed==1));
        }
        public void CheckDestination(string filename,bool auto,bool update){
            Validate();
            if(auto||update||!String.Equals(filename,Partial,StringComparison.Ordinal)||
                File.Exists(Partial)||File.Exists(Output)||Directory.Exists(Partial))
                throw new IOException("Refusing unexpected save destination or replacement");
        }
        public void Finish(){
            Validate();
            if(!File.Exists(Partial)||new FileInfo(Partial).Length<16||
               (File.GetAttributes(Partial)&FileAttributes.ReparsePoint)!=0)
                throw new InvalidDataException("Incomplete output");
            File.Move(Partial,Output);
        }
    }
}
