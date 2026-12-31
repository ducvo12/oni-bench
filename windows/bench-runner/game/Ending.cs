using System;
using System.Globalization;
using System.IO;
using System.Text;

// How an attempt with an evaluation ended: the file ending.json in the session folder. The game (Evaluation.cs), the controller, the MCP server and the contestant driver can each end
// one, and the first of them counts. The file is written whole and then renamed, which fails if it is there already. ../agent/ending.py does the same and lists the reasons.
// Once it exists, the game lets no more time run, and nobody takes calls any more.
namespace BenchRun {
    internal static class Ending {
        public const string Name="ending.json";
        public static bool There(string folder){return File.Exists(Path.Combine(folder,Name));}
        // seconds: the simulated ones since the handoff, or null if nobody knows them. False if something else had ended it before.
        public static bool Claim(string folder,string outcome,string reason,string by,double? seconds,string detail){
            if(There(folder))return false;
            string to=Path.Combine(folder,Name),own=to+"."+Guid.NewGuid().ToString("N");
            var now=(System.DateTime.UtcNow-new System.DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalSeconds;
            File.WriteAllText(own,"{\"outcome\":"+Quote(outcome)+",\"reason\":"+Quote(reason)+",\"by\":"+Quote(by)+",\"at\":"+now.ToString("0.000",CultureInfo.InvariantCulture)
                +",\"simulated_seconds\":"+(seconds==null?"null":seconds.Value.ToString("0.###",CultureInfo.InvariantCulture))+",\"detail\":"+Quote(detail)+"}",new UTF8Encoding(false));
            try{File.Move(own,to);return true;}
            catch(IOException){
                if(!There(folder))throw;
                File.Delete(own);
                return false;
            }
        }
        public static string Quote(string text){
            if(text==null)return "null";
            var s=new StringBuilder("\"");
            foreach(char c in text)s.Append(c=='"' || c=='\\'?"\\"+c:c<' ' || c>'~'?"\\u"+((int)c).ToString("x4"):c.ToString());
            return s.Append('"').ToString();
        }
    }
}
