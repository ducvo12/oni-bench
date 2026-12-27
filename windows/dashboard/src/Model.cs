using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

namespace OniBench
{
    public enum Tri { No, Unknown, Yes }

    public struct P : IEquatable<P>
    {
        public readonly int X, Y;
        public P(int x, int y) { X = x; Y = y; }
        public bool Equals(P o) { return X == o.X && Y == o.Y; }
        public override bool Equals(object o) { return o is P && Equals((P)o); }
        public override int GetHashCode() { return X * 397 ^ Y; }
        public override string ToString() { return X + ", " + Y; }
    }

    /// <summary>A cell the source recorded. Hidden cells are null in ColonyMap.Cells, so their contents cannot leak.</summary>
    public sealed class Cell
    {
        public string Element, Phase;
        public double? MassKg, TemperatureC;
        public bool Solid { get { return Phase == "solid"; } }
    }

    public sealed class Entity
    {
        public string Kind, Id, Badge, Reading;
        public List<P> Cells;
        public int Left { get { return Cells.Min(c => c.X); } }
        public int Top { get { return Cells.Min(c => c.Y); } }
        public int Width { get { return Cells.Max(c => c.X) - Left + 1; } }
        public int Height { get { return Cells.Max(c => c.Y) - Top + 1; } }
    }

    public sealed class ColonyMap
    {
        public int Width, Height, Hidden, OmittedPartlyHidden;
        public Cell[] Cells;
        public List<Entity> Entities = new List<Entity>();
        /// <summary>False when the source never recorded objects (snapshot version 1).</summary>
        public bool EntitiesRecorded;
        public double? SimS;
        public bool Final;
        List<Entity>[] byCell;

        public bool Inside(int x, int y) { return x >= 0 && y >= 0 && x < Width && y < Height; }
        public Cell At(int x, int y) { return Inside(x, y) ? Cells[y * Width + x] : null; }

        public List<Entity> EntitiesAt(int x, int y)
        {
            if (!Inside(x, y)) return new List<Entity>();
            if (byCell == null)
            {
                var table = new List<Entity>[Width * Height];
                foreach (var e in Entities)
                    foreach (var c in e.Cells.Distinct())
                        (table[c.Y * Width + c.X] ?? (table[c.Y * Width + c.X] = new List<Entity>())).Add(e);
                byCell = table;
            }
            return byCell[y * Width + x] ?? new List<Entity>();
        }

        /// <summary>Reads a BenchSnapshot export, versions 1 to 5, unchanged.</summary>
        public static ColonyMap Parse(Dictionary<string, object> d)
        {
            int version = J.Int(d, "version") ?? 0;
            if (version < 1 || version > 5) throw new RunFormatException("The map has snapshot version " + version + ". Versions 1 to 5 are supported.");
            var m = new ColonyMap { Width = J.Int(d, "width") ?? 0, Height = J.Int(d, "height") ?? 0 };
            if (m.Width < 1 || m.Height < 1 || m.Width > 512 || m.Height > 512) throw new RunFormatException("The map size must be between 1 and 512 cells on each side.");
            var cells = J.List(d, "cells");
            if (cells == null || cells.Count != m.Width * m.Height)
                throw new RunFormatException("The map needs " + m.Width * m.Height + " cells and has " + (cells == null ? 0 : cells.Count) + ".");
            m.Cells = new Cell[cells.Count];
            for (int i = 0; i < cells.Count; i++)
            {
                var c = cells[i] as Dictionary<string, object>;
                if (c == null || J.Int(c, "x") != i % m.Width || J.Int(c, "y") != i / m.Width)
                    throw new RunFormatException("Map cell " + i + " is missing or out of order. Cells go row by row from the top left.");
                if (J.Bool(c, "visible") != true) { m.Hidden++; continue; }
                m.Cells[i] = new Cell { Element = J.Str(c, "element") ?? "Unknown", Phase = J.Str(c, "phase") ?? "unknown", MassKg = J.Num(c, "massKg"), TemperatureC = J.Num(c, "temperatureC") };
            }
            m.EntitiesRecorded = version > 1 && J.List(d, "entities") != null;
            if (m.EntitiesRecorded)
                foreach (var o in J.List(d, "entities"))
                {
                    var e = o as Dictionary<string, object>;
                    if (e == null) continue;
                    var at = Points(J.List(e, "cells"));
                    if (at.Count == 0 || at.Any(c => !m.Inside(c.X, c.Y))) continue;
                    // An object partly in fog is not named, even if the file names it.
                    if (at.Any(c => m.At(c.X, c.Y) == null)) { m.OmittedPartlyHidden++; continue; }
                    m.Entities.Add(new Entity { Kind = J.Str(e, "kind") ?? "unknown", Id = J.Str(e, "id") ?? "Unknown", Badge = J.Str(e, "badge"), Reading = J.Str(e, "reading"), Cells = at });
                }
            return m;
        }

        public static List<P> Points(IList list)
        {
            var result = new List<P>();
            if (list != null)
                foreach (var o in list)
                {
                    var pair = o as IList; var dict = o as Dictionary<string, object>;
                    if (pair != null && pair.Count == 2) result.Add(new P(Convert.ToInt32(pair[0]), Convert.ToInt32(pair[1])));
                    else if (dict != null && J.Int(dict, "x") != null && J.Int(dict, "y") != null) result.Add(new P(J.Int(dict, "x").Value, J.Int(dict, "y").Value));
                }
            return result;
        }
    }

    public sealed class RunFormatException : Exception { public RunFormatException(string m) : base(m) { } }

    public sealed class Advance
    {
        public double StartS, EndS; public double? WallS, TargetX, StartElapsedS;
        /// <summary>Simulated seconds per real second, the same ratio as actual_x in advances.csv.</summary>
        public double? ActualX { get { return WallS > 0 ? (EndS - StartS) / WallS : null; } }
    }

    public sealed class RunAction
    {
        public string Id { get; set; }
        public string Tool { get; set; }
        public string Title { get; set; }
        public string Outcome { get; set; }
        public string Detail { get; set; }
        public double? SimS { get; set; }
        public double? ElapsedS { get; set; }
        public double? CompletedS { get; set; }
        public List<P> Cells = new List<P>();
        public string TimeText { get { return SimS == null ? "–" : Fmt.N(SimS.Value, 0) + "\u00A0s"; } }
        public string ElapsedText { get { return ElapsedS == null ? "" : Fmt.Clock(ElapsedS.Value) + " elapsed"; } }
        public string OutcomeText { get { return Outcomes.Label(Outcome); } }
        public string Symbol { get { return Outcomes.Symbol(Outcome); } }
        public string Line2
        {
            get
            {
                var parts = new List<string>();
                if (!string.IsNullOrEmpty(Detail)) parts.Add(Detail);
                if (CompletedS != null && Outcome == "completed") parts.Add((parts.Count == 0 ? "Finished at " : "finished at ") + Fmt.N(CompletedS.Value, 0) + "\u00A0s");
                return string.Join(", ", parts);
            }
        }
        public bool Problem { get { return Outcomes.IsProblem(Outcome); } }
        public bool IsOrder { get { return Tool == "place_orders" || Tool == "cancel_orders"; } }
    }

    /// <summary>Order states use the vocabulary of interface/README.md, plus done and error for calls that are not orders.</summary>
    public static class Outcomes
    {
        public static string Label(string o)
        {
            switch (o)
            {
                case "completed": return "Completed";
                case "in_progress": return "Part done";
                case "planned": return "Plan only";
                case "unconfirmed": return "Unconfirmed";
                case "unverified": return "Unverified";
                case "cancelled": return "Cancelled";
                case "skipped": return "Skipped";
                case "done": return "Done";
                case "error": return "Failed call";
                case null: return "Not recorded";
                default: return o;
            }
        }
        public static string Symbol(string o)
        {
            switch (o)
            {
                case "completed": return "✓";
                case "in_progress": return "◐";
                case "planned": return "▢";
                case "unconfirmed": case "unverified": return "?";
                case "cancelled": return "–";
                case "skipped": case "error": return "✕";
                default: return "·";
            }
        }
        public static bool IsProblem(string o) { return !(o == "completed" || o == "done" || o == "cancelled"); }
    }

    public sealed class Budget { public string Name, Unit; public double? Used, Limit; }
    public sealed class CotRecord { public P Cell; public double? CompletedS; public bool? Reachable; public string Action; }
    public sealed class DupeRecord { public string Name; public bool? Alive; public double? ObservedS, DiedS; }
    public sealed class MapRef { public double? SimS; public string File; public bool Final; }

    public sealed class Run
    {
        public const string Schema = "oni-bench-dashboard/run-1";
        public string Folder, Id, AgentLabel, AgentKind;
        public string Title { get; set; }
        public string Note { get; set; }
        /// <summary>Null means the file does not say.</summary>
        public bool? Synthetic;
        public bool MapOnly, CotsListed;
        public string CotId = "Bed";
        public int CotsRequired = 3, DupesRequired = 3;
        public double NightS = 525;
        public double? StartS, EndS, ElapsedS;
        public List<Advance> Advances = new List<Advance>();
        public List<RunAction> Actions = new List<RunAction>();
        public List<Budget> Budgets = new List<Budget>();
        public List<CotRecord> Cots = new List<CotRecord>();
        public List<DupeRecord> Dupes = new List<DupeRecord>();
        public List<MapRef> Maps = new List<MapRef>();
        public Dictionary<string, double?> Usage = new Dictionary<string, double?>();
        readonly Dictionary<int, ColonyMap> loaded = new Dictionary<int, ColonyMap>();

        public int FinalIndex { get { return Maps.Count - 1; } }
        public ColonyMap FinalMap { get { return Map(FinalIndex); } }
        public Evaluation Check { get; private set; }
        public string PickerLine { get { return MapOnly ? "Map only, no run record" : Check == null ? "" : Check.ShortText; } }
        public string PickerSymbol { get { return Check == null || MapOnly ? "?" : Check.Verdict == Tri.Yes ? "✓" : Check.Verdict == Tri.No ? "✕" : "?"; } }
        public string PickerState { get { return Check == null || MapOnly ? "Unknown" : Check.Verdict.ToString(); } }

        public ColonyMap Map(int i)
        {
            ColonyMap m;
            if (loaded.TryGetValue(i, out m)) return m;
            m = ColonyMap.Parse(J.Read(Path.Combine(Folder, Maps[i].File)));
            m.SimS = Maps[i].SimS; m.Final = Maps[i].Final;
            return loaded[i] = m;
        }

        /// <summary>Opens a run folder, its run.json, or a bare snapshot export.</summary>
        public static Run Load(string path)
        {
            if (Directory.Exists(path)) path = Path.Combine(path, "run.json");
            if (!File.Exists(path)) throw new RunFormatException("There is no run.json in " + Path.GetDirectoryName(path) + ".");
            path = Path.GetFullPath(path);
            var d = J.Read(path);
            Run r;
            if (J.Str(d, "schema") == Schema) r = Parse(d, Path.GetDirectoryName(path));
            else if (d.ContainsKey("version") && d.ContainsKey("cells"))
            {
                r = new Run { Folder = Path.GetDirectoryName(path), Id = Path.GetFileNameWithoutExtension(path), MapOnly = true };
                r.Title = "Snapshot " + (r.Id.Length == 32 ? r.Id.Substring(0, 8) : r.Id);
                r.Note = "This file holds one map and no run record. Actions, timing, usage and evidence were not recorded.";
                r.Maps.Add(new MapRef { File = Path.GetFileName(path), Final = true });
            }
            else throw new RunFormatException("This file is neither a run (" + Schema + ") nor a snapshot export.");
            r.Check = Evaluation.Of(r);
            return r;
        }

        static Run Parse(Dictionary<string, object> d, string folder)
        {
            var r = new Run { Folder = folder, Id = J.Str(d, "id") ?? Path.GetFileName(folder), Synthetic = J.Bool(d, "synthetic") };
            r.Title = J.Str(d, "title") ?? r.Id; r.Note = J.Str(d, "note") ?? "";
            var agent = J.Dict(d, "agent"); r.AgentLabel = J.Str(agent, "label"); r.AgentKind = J.Str(agent, "kind");
            var ms = J.Dict(d, "milestone");
            r.CotId = J.Str(ms, "cot_id") ?? r.CotId; r.CotsRequired = J.Int(ms, "cots_required") ?? 3;
            r.DupesRequired = J.Int(ms, "duplicants_required") ?? 3; r.NightS = J.Num(ms, "night_starts_s") ?? 525;
            var time = J.Dict(d, "time"); r.StartS = J.Num(time, "start_s"); r.EndS = J.Num(time, "end_s"); r.ElapsedS = J.Num(time, "elapsed_s");
            foreach (var m in J.Dicts(d, "maps"))
            {
                var file = J.Str(m, "file");
                if (string.IsNullOrEmpty(file) || file != Path.GetFileName(file)) throw new RunFormatException("Map files must sit next to run.json and be given by name only.");
                r.Maps.Add(new MapRef { SimS = J.Num(m, "sim_s"), File = file, Final = J.Bool(m, "final") == true });
            }
            if (r.Maps.Count(m => m.Final) != 1) throw new RunFormatException("Exactly one map must have \"final\": true.");
            r.Maps = r.Maps.OrderBy(m => m.Final).ThenBy(m => m.SimS ?? 0).ToList();
            foreach (var a in J.Dicts(d, "advances"))
            {
                double? s = J.Num(a, "start_s"), e = J.Num(a, "end_s");
                if (s == null || e == null || e < s) continue;
                r.Advances.Add(new Advance { StartS = s.Value, EndS = e.Value, WallS = J.Num(a, "wall_s"), TargetX = J.Num(a, "target_x"), StartElapsedS = J.Num(a, "start_elapsed_s") });
            }
            foreach (var a in J.Dicts(d, "actions"))
                r.Actions.Add(new RunAction
                {
                    Id = J.Str(a, "id") ?? "", Tool = J.Str(a, "tool") ?? "", Title = J.Str(a, "title") ?? J.Str(a, "tool") ?? "Action",
                    Outcome = J.Str(a, "outcome"), Detail = J.Str(a, "detail"), SimS = J.Num(a, "sim_s"), ElapsedS = J.Num(a, "elapsed_s"),
                    CompletedS = J.Num(a, "completed_s"), Cells = ColonyMap.Points(J.List(a, "cells"))
                });
            var usage = J.Dict(d, "usage");
            if (usage != null) foreach (var k in usage.Keys) r.Usage[k] = J.Num(usage, k);
            foreach (var b in J.Dicts(d, "budgets"))
                r.Budgets.Add(new Budget { Name = J.Str(b, "name") ?? "Budget", Unit = J.Str(b, "unit") ?? "", Used = J.Num(b, "used"), Limit = J.Num(b, "limit") });
            var ev = J.Dict(d, "evidence");
            r.CotsListed = J.List(ev, "cots") != null;
            foreach (var c in J.Dicts(ev, "cots"))
            {
                var at = ColonyMap.Points(new ArrayList { c.ContainsKey("cell") ? c["cell"] : null });
                if (at.Count == 1) r.Cots.Add(new CotRecord { Cell = at[0], CompletedS = J.Num(c, "completed_s"), Reachable = J.Bool(c, "reachable"), Action = J.Str(c, "action") });
            }
            foreach (var c in J.Dicts(ev, "duplicants"))
                r.Dupes.Add(new DupeRecord { Name = J.Str(c, "name") ?? "Duplicant", Alive = J.Bool(c, "alive"), ObservedS = J.Num(c, "observed_s"), DiedS = J.Num(c, "died_s") });
            return r;
        }
    }

    public sealed class Fact { public string Label, Detail; public Tri State; }

    public sealed class CotCheck
    {
        public int Number; public List<P> Cells = new List<P>(); public bool Blueprint; public string Action;
        public List<Fact> Facts = new List<Fact>();
        /// <summary>One failed fact settles it. Otherwise one unknown fact leaves it open.</summary>
        public Tri Usable { get { return Facts.Any(f => f.State == Tri.No) ? Tri.No : Facts.Count == 0 || Facts.Any(f => f.State == Tri.Unknown) ? Tri.Unknown : Tri.Yes; } }
        public Fact Reason { get { return Facts.FirstOrDefault(f => f.State == Tri.No) ?? Facts.FirstOrDefault(f => f.State == Tri.Unknown); } }
        public double? CompletedS;
    }

    /// <summary>
    /// A display check that lines up the recorded evidence with the final map. It is not the benchmark evaluator.
    /// Missing evidence stays unknown and is never counted as a pass or a failure.
    /// </summary>
    public sealed class Evaluation
    {
        public List<CotCheck> Cots = new List<CotCheck>();
        public List<Fact> Dupes = new List<Fact>();
        public Tri CotState, DupeState, Verdict;
        public string Headline, Detail, ShortText;

        public static Evaluation Of(Run r)
        {
            var e = new Evaluation();
            var map = r.FinalMap;
            Func<double, string> s = v => Fmt.N(v, 0) + "\u00A0s";
            var found = map.Entities.Where(x => x.Id == r.CotId && (x.Kind == "building" || x.Kind == "blueprint")).OrderBy(x => x.Top).ThenBy(x => x.Left).ToList();
            var records = r.Cots.ToList();
            foreach (var cot in found)
            {
                var rec = records.FirstOrDefault(k => cot.Cells.Contains(k.Cell));
                if (rec != null) records.Remove(rec);
                var c = new CotCheck { Cells = cot.Cells, Blueprint = cot.Kind == "blueprint", Action = rec == null ? null : rec.Action };
                e.Cots.Add(c);
                c.Facts.Add(new Fact
                {
                    Label = "Finished", State = c.Blueprint ? Tri.No : Tri.Yes,
                    Detail = c.Blueprint ? "Still a blueprint" + (map.SimS == null ? " in the final map" : " at " + s(map.SimS.Value)) : "A finished building in the final map"
                });
                if (c.Blueprint) continue;
                c.CompletedS = rec == null ? null : rec.CompletedS;
                if (c.CompletedS != null) c.Facts.Add(new Fact { Label = "Before night", State = c.CompletedS <= r.NightS ? Tri.Yes : Tri.No, Detail = "Finished at " + s(c.CompletedS.Value) + (c.CompletedS <= r.NightS ? "" : ", " + s(c.CompletedS.Value - r.NightS) + " after night started") });
                else if (map.SimS != null && map.SimS <= r.NightS) c.Facts.Add(new Fact { Label = "Before night", State = Tri.Yes, Detail = "Already built in the map from " + s(map.SimS.Value) });
                else c.Facts.Add(new Fact { Label = "Before night", State = Tri.Unknown, Detail = "No finish time was recorded" });
                int below = cot.Top + cot.Height;
                var floor = Enumerable.Range(cot.Left, cot.Width).Select(x => map.At(x, below)).ToList();
                c.Facts.Add(floor.Any(f => f == null) ? new Fact { Label = "On a floor", State = Tri.Unknown, Detail = "A floor cell is hidden" }
                    : floor.All(f => f.Solid) ? new Fact { Label = "On a floor", State = Tri.Yes, Detail = "Every cell under it is solid" }
                    : new Fact { Label = "On a floor", State = Tri.No, Detail = "A cell under it is not solid" });
                c.Facts.Add(rec == null || rec.Reachable == null ? new Fact { Label = "Reachable", State = Tri.Unknown, Detail = "Reachability was not recorded" }
                    : new Fact { Label = "Reachable", State = rec.Reachable.Value ? Tri.Yes : Tri.No, Detail = rec.Reachable.Value ? "Recorded as reachable" : "Recorded as out of reach" });
            }
            foreach (var rec in records)
            {
                bool hidden = map.At(rec.Cell.X, rec.Cell.Y) == null || !map.EntitiesRecorded || Near(map, rec.Cell);
                e.Cots.Add(new CotCheck
                {
                    Cells = new List<P> { rec.Cell }, Action = rec.Action, CompletedS = rec.CompletedS,
                    Facts = { new Fact { Label = "Finished", State = hidden ? Tri.Unknown : Tri.No, Detail = hidden ? "Partly hidden in the final map" : "The record lists a cot here, but the final map does not show one" } }
                });
            }
            // If the record lists its cots, a missing one is a shortfall. Otherwise it could be in a hidden cell.
            bool open = !map.EntitiesRecorded || !r.CotsListed && map.Hidden > 0 || r.MapOnly;
            while (e.Cots.Count < r.CotsRequired)
                e.Cots.Add(new CotCheck { Facts = { new Fact { Label = "Finished", State = open ? Tri.Unknown : Tri.No, Detail = map.EntitiesRecorded ? "No cot or blueprint in the visible map" : "This map did not record objects" } } });
            for (int i = 0; i < e.Cots.Count; i++) e.Cots[i].Number = i + 1;

            // Everyone must be alive when night starts, or when the run stops if that comes first.
            double due = Math.Min(r.NightS, r.EndS ?? r.NightS);
            foreach (var k in r.Dupes)
                e.Dupes.Add(
                    k.Alive == true ? new Fact { Label = k.Name, State = k.ObservedS >= due ? Tri.Yes : Tri.Unknown, Detail = k.ObservedS == null ? "Alive, but no time recorded" : "Alive at " + s(k.ObservedS.Value) } :
                    k.Alive == false && k.DiedS > due ? new Fact { Label = k.Name, State = Tri.Yes, Detail = "Died later, at " + s(k.DiedS.Value) } :
                    k.Alive == false && (k.DiedS != null || k.ObservedS <= due) ? new Fact { Label = k.Name, State = Tri.No, Detail = k.DiedS != null ? "Died at " + s(k.DiedS.Value) : "Dead at " + s(k.ObservedS.Value) } :
                    new Fact { Label = k.Name, State = Tri.Unknown, Detail = k.Alive == false ? "Died, but no time recorded" : "Status not recorded" });
            if (e.Dupes.Count == 0)
                foreach (var k in map.Entities.Where(x => x.Kind == "duplicant"))
                    e.Dupes.Add(new Fact { Label = k.Id, State = Tri.Unknown, Detail = "On the map, but no status was recorded" });

            if (e.Dupes.Count < r.DupesRequired) { int n = r.DupesRequired - e.Dupes.Count; e.Dupes.Add(new Fact { Label = e.Dupes.Count == 0 ? n + " needed" : n + " more", State = Tri.Unknown, Detail = "Not listed" }); }

            int cotYes = e.Cots.Count(c => c.Usable == Tri.Yes), cotMaybe = e.Cots.Count(c => c.Usable == Tri.Unknown);
            int dupeYes = e.Dupes.Count(c => c.State == Tri.Yes), dupeMaybe = e.Dupes.Count(c => c.State == Tri.Unknown);
            e.CotState = cotYes >= r.CotsRequired ? Tri.Yes : cotYes + cotMaybe >= r.CotsRequired ? Tri.Unknown : Tri.No;
            // Only a recorded death can fail this. Somebody who is not listed is unknown.
            e.DupeState = dupeYes >= r.DupesRequired ? Tri.Yes : e.Dupes.Any(d => d.State == Tri.No) && dupeYes + dupeMaybe < r.DupesRequired ? Tri.No : Tri.Unknown;
            e.Verdict = e.CotState == Tri.No || e.DupeState == Tri.No ? Tri.No : e.CotState == Tri.Unknown || e.DupeState == Tri.Unknown ? Tri.Unknown : Tri.Yes;

            string tally = cotYes + " of " + r.CotsRequired + " cots usable";
            e.ShortText = (cotYes > r.CotsRequired ? cotYes + " cots usable" : tally) + ", " + dupeYes + " of " + r.DupesRequired + " duplicants confirmed alive";
            var bad = e.Cots.FirstOrDefault(c => c.Usable == (e.CotState == Tri.No ? Tri.No : Tri.Unknown));
            string cotReason = bad == null ? "" : "Cot " + bad.Number + ": " + Fmt.Lower(bad.Reason.Detail) + ".";
            var badDupe = e.Dupes.FirstOrDefault(c => c.State == (e.DupeState == Tri.No ? Tri.No : Tri.Unknown));
            string dupeReason = badDupe == null ? "" : badDupe.Label + ": " + Fmt.Lower(badDupe.Detail) + ".";
            if (e.Verdict == Tri.Yes)
            {
                e.Headline = "Milestone met";
                var last = e.Cots.Where(c => c.Usable == Tri.Yes && c.CompletedS != null).Select(c => c.CompletedS.Value).OrderBy(v => v).ToList();
                e.Detail = last.Count >= r.CotsRequired ? "The last cot it needed was finished at " + s(last[r.CotsRequired - 1]) + ", " + s(r.NightS - last[r.CotsRequired - 1]) + " before night." : "All " + r.CotsRequired + " cots were usable before night.";
            }
            else
            {
                e.Headline = r.MapOnly ? "No run record" : e.Verdict == Tri.No ? "Milestone not met" : "Can't be confirmed";
                var why = new List<string>();
                if (e.CotState == (e.Verdict == Tri.No ? Tri.No : Tri.Unknown)) why.Add(cotReason);
                if (e.DupeState == (e.Verdict == Tri.No ? Tri.No : Tri.Unknown)) why.Add(dupeReason);
                e.Detail = r.MapOnly ? "This is a map on its own, so the milestone can't be checked." : string.Join(" ", why.Where(w => w != ""));
            }
            return e;
        }

        static bool Near(ColonyMap m, P c)
        {
            // Cots are two cells on a side, so a hidden neighbour can hide the whole object.
            for (int y = c.Y - 1; y <= c.Y + 1; y++) for (int x = c.X - 1; x <= c.X + 1; x++) if (m.Inside(x, y) && m.At(x, y) == null) return true;
            return false;
        }
    }

    public static class Fmt
    {
        static readonly CultureInfo C = CultureInfo.InvariantCulture;
        public static string N(double v, int digits) { return v.ToString("N" + digits, C); }
        public static string Clock(double s) { return ((int)(s / 60)).ToString(C) + ":" + ((int)(s % 60)).ToString("00", C); }
        public static string Mass(double kg) { return kg >= 100 ? N(kg, 0) + " kg" : kg >= 1 ? N(kg, 2) + " kg" : N(kg * 1000, 0) + " g"; }
        public static string Lower(string t) { return string.IsNullOrEmpty(t) ? "" : char.ToLowerInvariant(t[0]) + t.Substring(1); }

        static readonly Dictionary<string, string> Names = new Dictionary<string, string> {
            {"Bed","Cot"},{"LuxuryBed","Comfy Bed"},{"Headquarters","Printing Pod"},{"Cuprite","Copper Ore"},{"Katairite","Abyssalite"},{"SandStone","Sandstone"},{"OxyRock","Oxylite"},
            {"ContaminatedOxygen","Polluted Oxygen"},{"DirtyWater","Polluted Water"},{"Carbon","Coal"},{"SlimeMold","Slime"},{"GoldAmalgam","Gold Amalgam"},{"RationBox","Ration Box"},
            {"StorageLocker","Storage Bin"},{"Methane","Natural Gas"},{"ExteriorWall","Drywall"},{"InsulationTile","Insulated Tile"},{"GasPermeableMembrane","Airflow Tile"},{"ManualPressureDoor","Manual Airlock"},{"Door","Pneumatic Door"},{"Dig","Dig order"} };
        /// <summary>The in-game name where it is known, otherwise the raw ID split into words.</summary>
        public static string Name(string id)
        {
            string n;
            if (Names.TryGetValue(id, out n)) return n;
            var b = new StringBuilder();
            for (int i = 0; i < id.Length; i++) { if (i > 0 && char.IsUpper(id[i]) && char.IsLower(id[i - 1])) b.Append(' '); b.Append(id[i]); }
            return b.ToString();
        }
    }

    public static class J
    {
        public static Dictionary<string, object> Read(string path)
        {
            if (!File.Exists(path)) throw new RunFormatException("Missing file: " + Path.GetFileName(path) + ".");
            if (new FileInfo(path).Length > 64L * 1024 * 1024) throw new RunFormatException(Path.GetFileName(path) + " is larger than 64 MB.");
            try
            {
                var d = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 64 }.DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as Dictionary<string, object>;
                if (d == null) throw new RunFormatException(Path.GetFileName(path) + " does not hold a JSON object.");
                return d;
            }
            catch (ArgumentException x) { throw new RunFormatException(Path.GetFileName(path) + " is not valid JSON. " + x.Message.Split('\r', '\n')[0]); }
        }
        static object Get(Dictionary<string, object> d, string k) { object v; return d != null && d.TryGetValue(k, out v) ? v : null; }
        public static string Str(Dictionary<string, object> d, string k) { return Get(d, k) as string; }
        public static bool? Bool(Dictionary<string, object> d, string k) { return Get(d, k) as bool?; }
        public static IList List(Dictionary<string, object> d, string k) { return Get(d, k) as IList; }
        public static Dictionary<string, object> Dict(Dictionary<string, object> d, string k) { return Get(d, k) as Dictionary<string, object>; }
        public static IEnumerable<Dictionary<string, object>> Dicts(Dictionary<string, object> d, string k) { var l = List(d, k); return l == null ? Enumerable.Empty<Dictionary<string, object>>() : l.OfType<Dictionary<string, object>>(); }
        public static double? Num(Dictionary<string, object> d, string k)
        {
            var v = Get(d, k);
            if (v is int || v is long || v is decimal || v is double) { double n = Convert.ToDouble(v); return double.IsNaN(n) || double.IsInfinity(n) ? (double?)null : n; }
            return null;
        }
        public static int? Int(Dictionary<string, object> d, string k) { var n = Num(d, k); return n == null || n != Math.Floor(n.Value) || Math.Abs(n.Value) > int.MaxValue ? (int?)null : (int)n.Value; }
    }
}
