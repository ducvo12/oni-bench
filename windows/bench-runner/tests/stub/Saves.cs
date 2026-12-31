// Stand-ins for test_watcher.py: how the game writes a save. The real methods have the same names and order, which game/contract.ps1 checks. What is in a real save is not shown here.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;

public sealed partial class Game {public static bool blocked;public bool CanSave(){return !blocked;}}
namespace KSerialization {
    public static class Manager {
        public static int Cleared;
        public static void Clear(){Cleared++;}
        public static void SerializeDirectory(BinaryWriter w){w.Write(new byte[]{7,7,7,7,7,7});}
    }
}
public sealed class SaveGame {
    public static readonly SaveGame Instance=new SaveGame();
    public struct Header {public uint buildVersion;public int headerSize;public uint headerVersion;public int compression;}
    public struct GameInfo {public Guid colonyGuid;public int numberOfCycles,numberOfDuplicants;}
    public byte[] GetSaveHeader(bool auto,bool small,out Header h){
        var about=Encoding.UTF8.GetBytes(SaveLoader.Instance.GameInfo.colonyGuid.ToString("N")+" "+GameClock.Instance.GetCycle()+" "+Components.LiveMinionIdentities.Items.Count);
        h=new Header{buildVersion=766861,headerSize=about.Length,headerVersion=1,compression=small?1:0};
        return about;
    }
}
public sealed class SaveLoader {
    public static readonly SaveLoader Instance=new SaveLoader();
    public static string wrong;                                     // how the next save goes wrong
    bool compressSaveData=true;
    int lastUncompressedSize;
    public int Size {get{return lastUncompressedSize;}}
    public SaveGame.GameInfo GameInfo {get{return new SaveGame.GameInfo{colonyGuid=new Guid("0e2af131-cee4-4cc8-9751-9ac77fc61ca0")};}}
    void Save(BinaryWriter w){
        if(wrong=="fails")throw new IOException("There is not enough space on the disk");
        if(wrong=="ticks")GameClock.Instance.seconds+=1;
        w.Write(String.Join("\n",UnityEngine.Object.World.Select(g=>g.name+" "+g.cell).ToArray()));
    }
    static void CompressContents(BinaryWriter w,byte[] all,int length){
        all=all.ToArray();
        if(wrong=="corrupt")all[length/2]^=1;
        using(var z=new DeflateStream(w.BaseStream,CompressionMode.Compress))z.Write(all,0,wrong=="cut"?length/2:length);
    }
    static byte[] DecompressContents(byte[] all){using(var z=new DeflateStream(new MemoryStream(all),CompressionMode.Decompress))using(var to=new MemoryStream()){z.CopyTo(to);return to.ToArray();}}
    public static SaveGame.GameInfo LoadHeader(string file,out SaveGame.Header h){
        using(var r=new BinaryReader(File.OpenRead(file))){
            h=new SaveGame.Header{buildVersion=r.ReadUInt32(),headerSize=r.ReadInt32(),headerVersion=r.ReadUInt32(),compression=r.ReadInt32()};
            var about=Encoding.UTF8.GetString(r.ReadBytes(h.headerSize)).Split(' ');
            return new SaveGame.GameInfo{colonyGuid=wrong=="other"?Guid.Empty:new Guid(about[0]),numberOfCycles=Int32.Parse(about[1]),numberOfDuplicants=Int32.Parse(about[2])};
        }
    }
}

// Steps:
//   snapshot=            prints what the dashboard gets. The same reader for the whole colony, as in the helper
//   save=<file>          prints what the save has, or {"fault"}
//   wrong=<how>          blocked, fails, corrupt, cut, other, ticks or nothing
public static partial class Program {
    static BenchRun.WorldReader operators;
    static bool Saving(BenchRun.Worlds worlds,string q){
        if(q=="snapshot="){Console.WriteLine((operators??(operators=new BenchRun.WorldReader(worlds))).Read());return true;}
        if(q.StartsWith("wrong=")){SaveLoader.wrong=q.Substring(6);Game.blocked=SaveLoader.wrong=="blocked";return true;}
        if(!q.StartsWith("save="))return false;
        try{Console.WriteLine(BenchRun.Checkpoint.Save(q.Substring(5)));}
        catch(Exception e){Console.WriteLine(Newtonsoft.Json.JsonConvert.SerializeObject(new{fault=(e.InnerException??e).Message}));}
        return true;
    }
}
