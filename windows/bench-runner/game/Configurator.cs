using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

// get_configure and configure: one object by its key, its settings as Controls.cs lists them, its actions as Actions.cs lists them, and the rules for a
// request. Every call looks the object up again and reads its controls again, so nothing from an earlier answer permits a change. All values are
// checked before the first one is set.
//
//   <session>|get_configure|<key>|<0 or 1, with the long lists of options>
//   <session>|configure|<key>|<JSON in base64url: {settings, ids} with the keys of the IDs in the settings, or {action}, or {copy_from} with a key>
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
        public Func<bool> Waits;                                    // does a duplicant still have to do it? Get is what was asked for
        public Func<object> Current;                                // while it waits: what holds until then
        public System.Action Undo;                                  // while it waits: takes the request back as the player can, see CancelOrders.cs. Null if the game has no way to do that
        public Func<object> Token;                                  // what tells this request from an earlier one, see Identity.Request. Null if nobody has ordered it
        public GameObject Owner;                                    // where it waits
        public bool Unaided;                                        // without an errand, so it has no priority
        public void Later(Func<bool> waits,Func<object> current,Func<object> token,System.Action undo){Waits=waits;Current=current;Token=token;Undo=undo;}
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
            if(found==null && t.Type==JTokenType.String){               // spaces make no difference either, as long as it is still one of them
                string word=Joined((string)t);
                var fits=Choices.Where(o=>o.Key==null && Joined(o.Name)==word).ToList();
                if(fits.Count==1)found=fits[0];
            }
            if(found==null)throw Wrong(Fixed?"Not one of the choices.":"Not among the options that are available now. get_configure lists them with include_options.").With("value",Short(t));
            if(found.Blocked)throw new Refusal("setting_unavailable",Name,"This option cannot be chosen now.").With("value",found.Told);
            return found;
        }
        static string Joined(string s){return Regex.Replace(s??"",@"\s","").ToUpperInvariant();}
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
        readonly MapReader maps;
        public Configurator(Worlds shared,MapReader reader){worlds=shared;maps=reader;}

        public string Read(string[] q){
            try{return Text(q[1]=="configure"?Configure(q[2],q[3]):Discover(q[2],q[3]=="1"));}
            catch(Refusal no){return Text(no.Body);}
        }
        static string Text(object body){return JsonConvert.SerializeObject(body);}

        // The object that has this key if the player can see and select it now. Gone, hidden and never there are the same answer, for an order as for an object.
        GameObject Find(string key){
            string own=key.Split(':')[0];
            // The map knows which orders there are. What they belong to may be nothing that can be selected, such as the marker of move_to.
            if(own!=key)throw new Refusal(maps.Look(worlds.All().Values,go=>MapReader.Key(go)==own,null).Any(f=>f.Key==key)?"not_configurable":"object_unavailable");
            var part=UnityEngine.Object.FindObjectsByType<KPrefabID>(FindObjectsSortMode.None).FirstOrDefault(k=>MapReader.Key(k.gameObject)==own);
            if(!part || !MapReader.Shown(part.gameObject,worlds.All().Values))throw new Refusal("object_unavailable");
            if(part.GetComponent<MinionIdentity>())throw new Refusal("not_configurable");
            return part.gameObject;
        }
        static string TypeOf(GameObject go){
            var b=go.GetComponent<Building>();
            if(b && b.Def!=null)return MapReader.TypeName(b.Def);
            return MapReader.Called(go);
        }

        object Discover(string key,bool all){
            var go=Find(key);
            var c=new Controls(go,new JObject());
            var actions=c.Acts.ToDictionary(a=>a.Name,a=>a.Describe());
            if(c.All.Count==0 && actions.Count==0 && c.Faults.Count==0)throw new Refusal("not_configurable");
            var body=new Dictionary<string,object>{{"type",TypeOf(go)}};
            var settings=new Dictionary<string,object>();
            foreach(var s in c.All)
                try{settings.Add(s.Name,s.Describe(all));}
                catch(Exception e){c.Fault(s.Name,e);}
            body["settings"]=settings;
            if(actions.Count>0)body["actions"]=actions;
            if(c.Faults.Count>0)body["faults"]=c.Faults;
            return body;
        }

        object Configure(string key,string coded){
            JObject request;
            using(var text=new JsonTextReader(new StringReader(Encoding.UTF8.GetString(Convert.FromBase64String(coded.Replace('-','+').Replace('_','/')+new string('=',(4-coded.Length%4)%4)))))
                {DateParseHandling=DateParseHandling.None})request=JObject.Load(text);
            if(new[]{"settings","action","copy_from"}.Count(k=>request[k]!=null)!=1)throw new Refusal("invalid_request");
            var go=Find(key);
            // Between these two looks a request that is done and a new one at the same control cannot be mixed up. See Identity.Request.
            Controls.Pending(go,new List<string>());
            try{
                return request["action"]!=null?Act(go,(string)request["action"]):request["copy_from"]!=null?Copy(go,key,(string)request["copy_from"]):Change(go,request);
            }finally{if(go)Controls.Pending(go,new List<string>());}
        }
        object Change(GameObject go,JObject request){
            var wanted=(JObject)request["settings"];
            var ids=((JObject)request["ids"]).Properties().ToDictionary(p=>p.Name,p=>(string)p.Value);
            var c=new Controls(go,wanted);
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
                catch(Exception e){throw new Refusal("setting_unavailable",s.Name,"This control could not be read.").With("faults",new List<string>{s.Name+": "+Controls.Cause(e)});}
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
                        .With("applied",applied).With("pending",pending).With("faults",new List<string>{s.Name+": "+Controls.Cause(e)});
                }
            return new{applied,pending};
        }
        object Act(GameObject go,string name){
            var c=new Controls(go,new JObject());
            var act=c.Acts.FirstOrDefault(a=>a.Name==name);
            if(act==null){
                if(c.Faults.Count>0)throw new Refusal("action_unavailable",null,"Some controls of this object could not be read.").With("action",Limit(name)).With("faults",c.Faults);
                if(c.All.Count==0 && c.Acts.Count==0)throw new Refusal("not_configurable");
                throw new Refusal("invalid_action").With("action",Limit(name)).With("available",c.Acts.Select(a=>a.Name).ToArray());
            }
            if(act.Blocked!=null)throw new Refusal("action_unavailable",null,act.Blocked).With("action",act.Name);
            var done=new Dictionary<string,object>{{"action",act.Name}};var none=new Dictionary<string,object>();
            bool waits;
            try{act.Do();}
            catch(Exception e){
                throw new Refusal("not_fully_applied",null,"The game failed during this action. It is unknown how much of it happened.").With("action",act.Name)
                    .With("applied",none).With("pending",none).With("faults",new List<string>{act.Name+": "+Controls.Cause(e)});
            }
            // It has happened. If the errand cannot be read any more, for example because the object is gone, nothing waits here.
            try{waits=act.Waits!=null && act.Waits();}
            catch(Exception e){return new{applied=done,pending=none,faults=new List<string>{act.Name+": "+Controls.Cause(e)}};}
            return new{applied=waits?none:done,pending=waits?done:none};
        }

        // What the player's tool for copying does with one source and one target. The game decides what is copied.
        object Copy(GameObject go,string key,string from){
            GameObject source;
            try{source=Find(from);}
            catch(Refusal no){throw new Refusal((string)no.Body["error"]=="object_unavailable"?"object_unavailable":"copy_unavailable").With("copy_from",Option.Mark+from);}
            Func<string,Refusal> not=why=>new Refusal("copy_unavailable",null,why).With("copy_from",Option.Mark+from);
            if(source==go)throw not("Source and target are the same object.");
            var mine=go.GetComponent<KPrefabID>();var copying=source.GetComponent<CopyBuildingSettings>();
            if(!copying || !go.GetComponent<CopyBuildingSettings>())throw not("The game cannot copy settings between these objects.");
            var before=Values(go,new List<string>());
            if(CopyBuildingSettings.ResolveTarget(CopyBuildingSettings.ResolveLayer(source),Grid.PosToCell(go))!=mine)throw not("The game cannot copy settings between these objects.");
            var applied=new Dictionary<string,object>();var pending=new Dictionary<string,object>();var faults=new List<string>();
            Exception failed=null;bool copied=false;
            try{copied=CopyBuildingSettings.ApplyCopy(mine,source,source.GetComponent<KPrefabID>(),copying);}
            catch(Exception e){failed=e;}
            if(failed==null && !copied)throw not("The game cannot copy settings between these objects.");
            foreach(var now in Values(go,faults)){
                KeyValuePair<object,bool> was;
                object value=now.Value.Key;
                if(before.TryGetValue(now.Key,out was)){
                    if(was.Value==now.Value.Value && Text(was.Key)==Text(value))continue;
                    value=Changed(was.Key,value);
                }
                (now.Value.Value?pending:applied)[now.Key]=value;
            }
            if(failed!=null)throw new Refusal("not_fully_applied",null,"The game failed while copying. Settings under applied and pending were changed, others may have been.").With("copy_from",Option.Mark+from)
                .With("applied",applied).With("pending",pending).With("faults",new List<string>{"copy: "+Controls.Cause(failed)}.Concat(faults).ToList());
            applied["copy_from"]=Option.Mark+from;
            return faults.Count==0?(object)new{applied,pending}:new{applied,pending,faults};
        }
        // Every setting as it was asked for, and whether it still waits.
        static Dictionary<string,KeyValuePair<object,bool>> Values(GameObject go,List<string> faults){
            var c=new Controls(go,new JObject());
            var all=new Dictionary<string,KeyValuePair<object,bool>>();
            foreach(var s in c.All)
                try{all.Add(s.Name,new KeyValuePair<object,bool>((s.Get??s.Now)(),s.Waits!=null && s.Waits()));}
                catch(Exception e){c.Fault(s.Name,e);}
            faults.AddRange(c.Faults);
            return all;
        }
        // Of a map only the entries that differ. An exception that is gone is "default" again.
        static object Changed(object was,object now){
            var old=was as Dictionary<string,object>;var all=now as Dictionary<string,object>;
            if(old==null || all==null)return now;
            var some=all.Where(e=>!old.ContainsKey(e.Key) || Text(old[e.Key])!=Text(e.Value)).ToDictionary(e=>e.Key,e=>e.Value);
            foreach(string gone in old.Keys.Where(k=>!all.ContainsKey(k)))some[gone]="default";
            return some;
        }
        static string Limit(string s){return s.Length>60?s.Substring(0,60):s;}
    }
}
