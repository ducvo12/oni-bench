using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

// get_configure and configure: one object by its key, its settings as Controls.cs lists them, and the rules for a request. Every call looks the object
// up again and reads its controls again, so nothing from an earlier answer permits a change. All values are checked before the first one is set.
//
//   <session>|get_configure|<key>|<0 or 1, with the long lists of options>
//   <session>|configure|<key>|<the settings and the keys of the IDs in them, as JSON in base64url>
//
// An object in an answer is Mark and its key. The agent side turns that into a short ID, as it does for the other tools.
namespace BenchRun {
    // A request that is turned down, as the answer that the agent gets.
    internal sealed class Refusal:Exception {
        public readonly Dictionary<string,object> Body=new Dictionary<string,object>();
        public Refusal(string code,string setting=null,string message=null):base(code){
            Body["error"]=code;
            if(setting!=null)Body["setting"]=setting;
            if(message!=null)Body["message"]=message;
        }
        public Refusal With(string key,object value){if(value!=null)Body[key]=value;return this;}
    }

    // Something that a setting can be: a material, a recipe, a duplicant, a position of a lever.
    internal sealed class Option {
        public const string Mark="\u0001";
        public string Name,Key;                                     // Key for an object with an ID. It is chosen by the ID, anything else by its name
        public object Value;
        public bool Blocked;                                        // the panel shows it, but it cannot be chosen now
        public Dictionary<string,object> More;                      // what the panel shows about it
        public string Told{get{return Key==null?Name:Mark+Key;}}
        public object Shown{get{
            if(Key==null && More==null && !Blocked)return Name;
            var all=new Dictionary<string,object>();
            if(Key!=null)all["id"]=Told;
            all["name"]=Name;
            if(More!=null)foreach(var m in More)all[m.Key]=m.Value;
            if(Blocked)all["available"]=false;
            return all;
        }}
    }

    internal sealed class Setting {
        public string Name,Kind,Unit,Note,Word;                     // Kind: boolean, integer, number, text, choice, list, map, location. Word: also allowed for a number
        public string Blocked;                                      // why the control is there but cannot be used now
        public double? Min,Max;
        public int Digits=3,Longest;
        public bool Clear,Fixed;                                    // null is a value, and the options are few and always the same
        public Func<List<Option>> Options;
        public Setting Each;                                        // for a map: what every option gets
        public Func<int,int,object> Place;                          // for a location
        public Func<object> Get;                                    // the present value, in the same terms as a request
        public Func<object> Now;                                    // the same for InspectReader.cs, where Get cannot tell: all entries of a map, a work of art
        public Action<object> Set;
        public Func<object,object> Tells;                           // a location as it is written in an answer
        public Func<bool> Waits;                                    // after Set: does a duplicant still have to do it?
        List<Option> options;
        List<Option> Choices{get{return options??(options=Options());}}

        public Dictionary<string,object> Describe(bool all){
            var d=new Dictionary<string,object>{{"type",Kind}};
            if(Unit!=null)d["unit"]=Unit;
            if(Min!=null)d["min"]=Tidy(Min.Value);
            if(Max!=null)d["max"]=Tidy(Max.Value);
            if(Longest>0)d["max_length"]=Longest;
            if(Word!=null)d["or"]=Word;
            if(Clear)d["nullable"]=true;
            if(Options!=null && Fixed)d["choices"]=Choices.Select(o=>o.Shown).ToArray();
            else if(Options!=null && all)d["options"]=Choices.Select(o=>o.Shown).ToArray();
            if(Each!=null)d["values"]=Each.Describe(all);
            if(Note!=null)d["note"]=Note;
            if(Blocked!=null)d["unavailable"]=Blocked;
            return d;
        }
        internal static object Tidy(double v){return v==Math.Floor(v) && Math.Abs(v)<1e15?(object)(long)v:v;}

        Refusal Wrong(string message){
            var r=new Refusal("invalid_value",Name,message);
            return Options!=null && Fixed && Each==null?r.With("choices",Choices.Select(o=>o.Told).ToArray()):r;
        }
        // The value for Set, or a refusal. Nothing is changed here.
        public object Parse(JToken t,Dictionary<string,string> ids){
            if(t.Type==JTokenType.Null){
                if(!Clear)throw Wrong("null is not a value of this setting.");
                return null;
            }
            switch(Kind){
                case "boolean":
                    if(t.Type!=JTokenType.Boolean)throw Wrong("Expected true or false.");
                    return (bool)t;
                case "integer":case "number":
                    if(Word!=null && t.Type==JTokenType.String && (string)t==Word)return Word;
                    if(t.Type!=JTokenType.Integer && t.Type!=JTokenType.Float)throw Wrong(Word==null?"Expected a number.":"Expected a number or \""+Word+"\".");
                    double v=Double.Parse(((JValue)t).ToString(CultureInfo.InvariantCulture),CultureInfo.InvariantCulture);
                    if(Double.IsNaN(v) || Double.IsInfinity(v))throw Wrong("Expected a number.");
                    if(Kind=="integer" && v!=Math.Floor(v))throw Wrong("Expected a whole number.");
                    if(v<Min || v>Max)throw new Refusal("out_of_range",Name).With("min",Tidy(Min.Value)).With("max",Tidy(Max.Value)).With("unit",Unit);
                    return Math.Max(Min.Value,Math.Min(Max.Value,Math.Round(v,Digits)));
                case "text":
                    if(t.Type!=JTokenType.String)throw Wrong("Expected text.");
                    string text=((string)t).Trim();
                    if(text=="" || text.Any(c=>Char.IsControl(c) || c=='<' || c=='>'))throw Wrong("Expected one line of text without < or >.");
                    if(text.Length>Longest)throw new Refusal("out_of_range",Name,"The text is too long.").With("max_length",Longest);
                    return text;
                case "choice":return Pick(t,ids);
                case "list":
                    if(t.Type!=JTokenType.Array)throw Wrong("Expected a list.");
                    return t.Children().Select(o=>Pick(o,ids)).Distinct().ToList();
                case "map":
                    if(t.Type!=JTokenType.Object || !t.HasValues)throw Wrong("Expected an object with at least one entry.");
                    Each.Name=Name;
                    var map=new Dictionary<Option,object>();
                    foreach(var p in ((JObject)t).Properties())map[Pick(new JValue(p.Name),ids)]=Each.Parse(p.Value,ids);
                    return map;
                case "location":
                    var at=t as JObject;
                    if(at==null || at.Count!=2 || at["q"]==null || at["r"]==null || new[]{at["q"],at["r"]}.Any(n=>n.Type!=JTokenType.Integer || Math.Abs((double)n)>1000))
                        throw Wrong("Expected {\"q\":integer,\"r\":integer}.");
                    var place=Place((int)at["q"],(int)at["r"]);
                    if(place==null)throw new Refusal("invalid_value",Name,"This location cannot be chosen.");
                    return place;
            }
            throw new InvalidOperationException(Kind);
        }
        Option Pick(JToken t,Dictionary<string,string> ids){
            Option found=null;string key;
            if(t.Type==JTokenType.Integer || t.Type==JTokenType.String){
                string text=((JValue)t).ToString(CultureInfo.InvariantCulture);
                if(ids.TryGetValue(text,out key))found=Choices.FirstOrDefault(o=>o.Key==key);
                if(found==null && t.Type==JTokenType.String)found=Choices.FirstOrDefault(o=>o.Key==null && String.Equals(o.Name,text.Trim(),StringComparison.OrdinalIgnoreCase));
            }
            if(found==null)throw Wrong(Fixed?"Not one of the choices.":"Not among the options that are available now. get_configure lists them with include_options.").With("value",Short(t));
            if(found.Blocked)throw new Refusal("setting_unavailable",Name,"This option cannot be chosen now.").With("value",found.Told);
            return found;
        }
        static string Short(JToken t){string s=t.ToString(Formatting.None);return s.Length>80?s.Substring(0,80):s;}

        // A value of Parse as it is written in an answer.
        public object Tell(object value){
            var option=value as Option;var list=value as List<Option>;var map=value as Dictionary<Option,object>;
            if(Tells!=null)return value==null?null:Tells(value);
            if(option!=null)return option.Told;
            if(list!=null)return list.Select(o=>o.Told).ToArray();
            if(map!=null)return map.ToDictionary(m=>m.Key.Told,m=>Each.Tell(m.Value));
            return value is double?Tidy((double)value):value;
        }
    }

    internal sealed class Configurator {
        readonly Worlds worlds;
        public Configurator(Worlds shared){worlds=shared;}

        public string Read(string[] q){
            try{return Text(q[1]=="configure"?Configure(q[2],q[3]):Discover(q[2],q[3]=="1"));}
            catch(Refusal no){return Text(no.Body);}
        }
        static string Text(object body){return JsonConvert.SerializeObject(body);}

        // The object that has this key if the player can see and select it now. Gone, hidden and never there are the same answer.
        GameObject Find(string key){
            string own=key.Split(':')[0];
            var part=UnityEngine.Object.FindObjectsByType<KPrefabID>(FindObjectsSortMode.None).FirstOrDefault(k=>MapReader.Key(k.gameObject)==own);
            if(!part || !MapReader.Shown(part.gameObject,worlds.All().Values))throw new Refusal("object_unavailable");
            if(own!=key || part.GetComponent<MinionIdentity>())throw new Refusal("not_configurable");     // an order, or a duplicant
            return part.gameObject;
        }
        static string TypeOf(GameObject go){
            var b=go.GetComponent<Building>();
            if(b && b.Def!=null)return MapReader.TypeName(b.Def);
            var shown=go.GetComponent<KSelectable>();
            return shown?MapReader.Clean(shown.GetName()):go.GetComponent<KPrefabID>().PrefabID().Name;
        }

        object Discover(string key,bool all){
            var go=Find(key);
            var c=new Controls(go,new JObject());
            if(c.All.Count==0 && c.Faults.Count==0)throw new Refusal("not_configurable");
            var body=new Dictionary<string,object>{{"type",TypeOf(go)}};
            var settings=new Dictionary<string,object>();
            foreach(var s in c.All)
                try{settings.Add(s.Name,s.Describe(all));}
                catch(Exception e){c.Fault(s.Name,e);}
            body["settings"]=settings;
            if(c.Faults.Count>0)body["faults"]=c.Faults;
            return body;
        }

        object Configure(string key,string coded){
            JObject request;
            using(var text=new JsonTextReader(new StringReader(Encoding.UTF8.GetString(Convert.FromBase64String(coded.Replace('-','+').Replace('_','/')+new string('=',(4-coded.Length%4)%4)))))
                {DateParseHandling=DateParseHandling.None})request=JObject.Load(text);
            var wanted=(JObject)request["settings"];
            var ids=((JObject)request["ids"]).Properties().ToDictionary(p=>p.Name,p=>(string)p.Value);
            var c=new Controls(Find(key),wanted);
            if(c.All.Count==0 && c.Faults.Count==0)throw new Refusal("not_configurable");
            if(!wanted.HasValues)throw new Refusal("empty_settings");
            var values=new Dictionary<Setting,object>();
            foreach(var p in wanted.Properties()){
                var s=c.All.FirstOrDefault(o=>o.Name==p.Name);
                if(s==null)throw c.Faults.Count>0?new Refusal("setting_unavailable",Limit(p.Name),"Some controls of this object could not be read.").With("faults",c.Faults):
                    new Refusal("invalid_setting",Limit(p.Name)).With("available",c.All.Select(o=>o.Name).ToArray());
                if(s.Blocked!=null)throw new Refusal("setting_unavailable",s.Name,s.Blocked);
                try{values.Add(s,s.Parse(p.Value,ids));}
                catch(Refusal){throw;}
                catch(Exception e){throw new Refusal("setting_unavailable",s.Name,"This control could not be read.").With("faults",new List<string>{s.Name+": "+e.GetType().Name});}
            }
            var named=values.ToDictionary(v=>v.Key.Name,v=>v.Value);
            foreach(var check in c.Checks)check(named);
            // From here on the game changes. Everything that can be refused has been.
            var applied=new Dictionary<string,object>();var pending=new Dictionary<string,object>();
            foreach(var s in c.All.Where(values.ContainsKey))
                try{
                    s.Set(values[s]);
                    if(s.Waits!=null && s.Waits())pending[s.Name]=s.Tell(values[s]);
                    else applied[s.Name]=s.Get==null?s.Tell(values[s]):s.Get();
                }catch(Exception e){
                    throw new Refusal("not_fully_applied",s.Name,"The game did not accept this setting. Settings under applied and pending were changed.")
                        .With("applied",applied).With("pending",pending).With("faults",new List<string>{s.Name+": "+e.GetType().Name});
                }
            return new{applied,pending};
        }
        static string Limit(string s){return s.Length>60?s.Substring(0,60):s;}
    }
}
