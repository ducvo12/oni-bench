using System;
using System.Collections.Generic;
using System.Linq;

// Text files exchanged between the helper and the controller. No Unity or ONI types, so both sides compile it.
namespace CotPilot {
    // name=value lines
    internal sealed class Facts {
        readonly List<string> lines=new List<string>();
        public void Add(string k,string v){lines.Add(k+"="+(v??"").Replace("\r","").Replace("\n"," / "));}
        public override string ToString(){return String.Concat(lines.Select(l=>l+"\n").ToArray());}
        public static Dictionary<string,string> Parse(string text){
            var d=new Dictionary<string,string>();
            foreach(var l in text.Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)){
                int i=l.IndexOf('=');if(i>0)d[l.Substring(0,i)]=l.Substring(i+1);
            }
            return d;
        }
    }
}
