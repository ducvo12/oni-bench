using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using Newtonsoft.Json;

// Saves the paused colony for the operator without leaving it. SaveLoader.Save(string, bool, bool) is not used: the bridge allows it once, for the save at the
// end of a run, and closes ONI after it. This does what that method does around SaveLoader.Save(BinaryWriter), into a file of the session, and nothing of what
// it does for the player: no other save is deleted, no picture is taken, and the game does not take the new file for its own. contract.ps1 checks both methods.
// Then the file is read again, and it counts only if all of it is there and unpacks to the very bytes that the game has written.
namespace BenchRun {
    internal static class Checkpoint {
        const BindingFlags Any=BindingFlags.Instance|BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic;
        static MethodInfo Method(string name,params Type[] takes){
            var m=typeof(SaveLoader).GetMethod(name,Any,null,takes,null);
            if(m==null)throw new MissingMethodException("SaveLoader",name);
            return m;
        }
        static readonly MethodInfo write=Method("Save",typeof(BinaryWriter)),pack=Method("CompressContents",typeof(BinaryWriter),typeof(byte[]),typeof(int)),unpack=Method("DecompressContents",typeof(byte[]));
        static readonly FieldInfo packed=MapReader.Field(typeof(SaveLoader),"compressSaveData"),length=MapReader.Field(typeof(SaveLoader),"lastUncompressedSize");
        const uint Build=766861;
        static double Now {get{return Stopwatch.GetTimestamp()/(double)Stopwatch.Frequency;}}

        static void Require(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
        // What the file has, or an exception. The file is there only afterwards.
        public static string Save(string to){
            if(!Game.Instance.CanSave())throw new InvalidOperationException("The game cannot be saved at this moment");
            var loader=SaveLoader.Instance;
            double begun=Now,clock=GameClock.Instance.GetTimeAsDouble();
            string next=to+".part";
            if(File.Exists(to))throw new IOException("The file is there already");
            byte[] contents,head,directory,file;
            KSerialization.Manager.Clear();
            using(var memory=new MemoryStream())using(var w=new BinaryWriter(memory)){
                write.Invoke(loader,new object[]{w});
                w.Flush();contents=memory.ToArray();
            }
            length.SetValue(loader,contents.Length);
            bool small=(bool)packed.GetValue(loader);
            SaveGame.Header header;
            var about=SaveGame.Instance.GetSaveHeader(false,small,out header);
            using(var memory=new MemoryStream())using(var w=new BinaryWriter(memory)){
                w.Write(header.buildVersion);w.Write(header.headerSize);w.Write(header.headerVersion);w.Write(header.compression);w.Write(about);
                w.Flush();head=memory.ToArray();
            }
            using(var memory=new MemoryStream())using(var w=new BinaryWriter(memory)){KSerialization.Manager.SerializeDirectory(w);w.Flush();directory=memory.ToArray();}
            double made=Now;
            try{
                using(var f=new FileStream(next,FileMode.Create,FileAccess.Write,FileShare.None))using(var w=new BinaryWriter(f)){
                    w.Write(head);w.Write(directory);
                    if(small)pack.Invoke(loader,new object[]{w,contents,contents.Length});       // it closes the file
                    else w.Write(contents);
                }
                double written=Now;
                file=File.ReadAllBytes(next);
                SaveGame.Header read;
                var info=SaveLoader.LoadHeader(next,out read);
                Require(read.buildVersion==Build && read.headerSize==about.Length && read.compression==header.compression,"The header of the save is not right");
                Require(info.colonyGuid==loader.GameInfo.colonyGuid && info.numberOfCycles==GameClock.Instance.GetCycle() && info.numberOfDuplicants==Components.LiveMinionIdentities.Items.Count,"The save is of another colony or moment");
                int at=head.Length+directory.Length;
                Require(file.Length>at && Same(file,0,head) && Same(file,head.Length,directory),"The save is not whole");
                var rest=new byte[file.Length-at];
                Buffer.BlockCopy(file,at,rest,0,rest.Length);
                if(small)rest=(byte[])unpack.Invoke(loader,new object[]{rest});
                Require(rest.Length==contents.Length && Same(rest,0,contents),"The contents of the save are not what the game has written");
                Require(GameClock.Instance.GetTimeAsDouble()==clock,"The clock has moved");
                File.Move(next,to);
                double proven=Now;
                return JsonConvert.SerializeObject(new{bytes=file.Length,uncompressed=contents.Length,sha256=Hash(file),cycle=info.numberOfCycles,duplicants=info.numberOfDuplicants,clock,
                    seconds=new{serialize=Math.Round(made-begun,3),write=Math.Round(written-made,3),verify=Math.Round(proven-written,3)}});
            }finally{if(File.Exists(next))File.Delete(next);}
        }
        static bool Same(byte[] all,int at,byte[] part){
            if(all.Length<at+part.Length)return false;
            for(int i=0;i<part.Length;i++)if(all[at+i]!=part[i])return false;
            return true;
        }
        static string Hash(byte[] all){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(all)).Replace("-","");}
    }
}
