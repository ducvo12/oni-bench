using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace OniBench
{
    /// <summary>Tests and screenshots. The view lives in a native window that is never shown, so nothing appears or takes focus.</summary>
    static class Review
    {
        sealed class Stage : IDisposable
        {
            public readonly MainView View = new MainView(); readonly HwndSource source; public readonly int W, H;
            public Stage(int w, int h)
            {
                W = w; H = h; var p = new HwndSourceParameters("ONI Bench offscreen review", w, h) { WindowStyle = unchecked((int)0x80000000), ExtendedWindowStyle = 0x08000080, PositionX = -20000, PositionY = -20000 };
                source = new HwndSource(p) { SizeToContent = SizeToContent.Manual }; View.Root.Width = w; View.Root.Height = h; source.RootVisual = View.Root; View.Map.Animate = false; Settle();
            }
            public void Settle() { View.Root.UpdateLayout(); Dispatcher.CurrentDispatcher.Invoke(new Action(() => { }), DispatcherPriority.ApplicationIdle); View.Root.UpdateLayout(); }
            public void Save(string path)
            {
                Settle(); var b = new RenderTargetBitmap(W, H, 96, 96, PixelFormats.Pbgra32); b.Render(View.Root);
                var e = new PngBitmapEncoder(); e.Frames.Add(BitmapFrame.Create(b)); using (var f = File.Create(path)) e.Save(f);
            }
            public void Raise(UIElement target, RoutedEventArgs e) { target.RaiseEvent(e); Settle(); }
            public PresentationSource Source { get { return source; } }
            public void Dispose() { source.Dispose(); }
        }

        static T Find<T>(MainView v, string name) where T : class { return v.Root.FindName(name) as T; }

        public static int Shots(string folder, string snapshot)
        {
            Directory.CreateDirectory(folder); Func<string, string> at = n => Path.Combine(folder, n);
            using (var s = new Stage(1600, 940))
            {
                var v = s.View; Program.LoadFixtures(v); s.Settle(); v.Map.Fit(true);
                v.Show(v.Runs[1]); s.Save(at("01-unfinished-cot.png"));
                v.ShowCot(v.Run.Check.Cots[2]); v.PickAction(v.Run.Actions.Last(a => a.Title == "Build cot 3"), true); s.Save(at("02-blueprint-close-up.png"));
                v.Show(v.Runs[0]); s.Save(at("03-three-cots.png"));
                v.SetLayer(Layer.Gas); v.Map.Frame(new Rect(20, 12, 22, 17), 0, true); v.Map.Select(new P(25, 29)); s.Save(at("04-gas.png"));
                v.SetLayer(Layer.Temperature); v.Map.Fit(true); v.Map.Select(new P(25, 26)); s.Save(at("05-temperature.png"));
                v.SetLayer(Layer.Materials); v.ShowMap(3); s.Save(at("06-earlier-map.png"));
                v.Show(v.Runs[2]); s.Save(at("07-third-cot-late.png"));
                v.Show(v.Runs[3]); v.ShowCot(v.Run.Check.Cots[2]); s.Save(at("08-evidence-missing.png"));
                Find<ScrollViewer>(v, "LeftScroll").ScrollToEnd(); s.Save(at("09-time-and-budget.png"));
                v.Show(v.Runs[1]); v.PanelsHidden(true); v.Map.ShowGrid = true; s.Settle(); v.Map.Fit(true); s.Save(at("10-map-only.png"));
            }
            using (var s = new Stage(1120, 680)) { Program.LoadFixtures(s.View); s.Settle(); s.View.Map.Fit(true); s.Save(at("11-smallest-window.png")); }
            if (snapshot != null) using (var s = new Stage(1600, 940)) { s.View.Open(snapshot); s.Settle(); s.View.Map.Fit(true); s.Save(at("snapshot-only.png")); }
            return 0;
        }

        // ---- tests

        static readonly List<string> log = new List<string>(); static int bad;
        static void Check(string name, bool ok) { log.Add((ok ? "ok    " : "FAIL  ") + name); if (!ok) bad++; }
        static bool Refused(string path, string part) { try { Run.Load(path); return false; } catch (RunFormatException x) { return x.Message.Contains(part); } }

        /// <summary>A copy of a fixture's run.json with one change, next to the same maps.</summary>
        static Run Changed(string folder, Action<Dictionary<string, object>> edit, Action<Dictionary<string, object>> editMap = null)
        {
            string tmp = Path.Combine(Path.GetTempPath(), "oni-dash-" + Guid.NewGuid().ToString("N")); Directory.CreateDirectory(tmp);
            try
            {
                foreach (var f in Directory.GetFiles(folder)) File.Copy(f, Path.Combine(tmp, Path.GetFileName(f)));
                var js = new JavaScriptSerializer { MaxJsonLength = int.MaxValue }; Action<string, Action<Dictionary<string, object>>> apply = (n, e) => { if (e == null) return; string p = Path.Combine(tmp, n); var d = J.Read(p); e(d); File.WriteAllText(p, js.Serialize(d)); };
                apply("run.json", edit); apply("map-final.json", editMap); return Run.Load(tmp);
            }
            finally { Directory.Delete(tmp, true); }
        }
        static Dictionary<string, object> D(object o) { return (Dictionary<string, object>)o; }
        static object[] A(object o) { return (object[])o; }

        public static int Test(string realSnapshot)
        {
            string fx = Path.Combine(Program.Home, "fixtures"); Func<string, string> dir = n => Path.Combine(fx, n);
            var clear = Run.Load(dir("01-three-cots")); var unfinished = Run.Load(dir("02-unfinished-cot")); var late = Run.Load(dir("03-third-cot-late")); var gap = Run.Load(dir("04-evidence-missing"));
            var all = new[] { clear, unfinished, late, gap };
            Check("every fixture is marked synthetic", all.All(r => r.Synthetic == true));
            Check("three finished cots before night: met", clear.Check.Verdict == Tri.Yes && clear.Check.Cots.Count(c => c.Usable == Tri.Yes) == 3);
            Check("a blueprint is not a cot: not met", unfinished.Check.Verdict == Tri.No && unfinished.Check.Cots.Count(c => c.Usable == Tri.Yes) == 2 && unfinished.Check.Cots.Count(c => c.Blueprint) == 1);
            Check("three finished cots, one after night: not met", late.Check.Verdict == Tri.No && late.FinalMap.Entities.Count(e => e.Id == "Bed" && e.Kind == "building") == 3);
            Check("hidden cot and unknown duplicant: can't be confirmed", gap.Check.Verdict == Tri.Unknown && gap.Check.CotState == Tri.Unknown && gap.Check.DupeState == Tri.Unknown);
            Check("maps run in time order and end with the final map", all.All(r => r.Maps.Last().Final && r.Maps.Zip(r.Maps.Skip(1), (a, b) => a.SimS < b.SimS).All(k => k)));
            Check("every completed action has a finish time inside the run", all.All(r => r.Actions.Where(a => a.Outcome == "completed").All(a => a.CompletedS >= a.SimS && a.CompletedS <= r.EndS)));
            Check("each cot record points to the order that built it", all.All(r => r.Cots.All(c => r.Actions.Any(a => a.Id == c.Action && a.Cells.Contains(c.Cell)))));
            Check("speed is simulated time over real time", all.All(r => r.Advances.All(a => Math.Abs(a.ActualX.Value * a.WallS.Value - (a.EndS - a.StartS)) < 1e-6)));
            Check("elapsed time covers the time spent running", all.All(r => r.ElapsedS > r.Advances.Sum(a => a.WallS)));

            Check("no duplicant, item or finished building is inside rock in any map", all.All(r => Enumerable.Range(0, r.Maps.Count).All(i => { var m = r.Map(i); return m.Entities.Where(e => e.Kind != "digMarker" && e.Kind != "blueprint" && e.Id != "Tile").All(e => e.Cells.All(c => !m.At(c.X, c.Y).Solid)); })));
            Check("all three duplicants appear in every map that is not masked", all.All(r => Enumerable.Range(0, r.Maps.Count).All(i => r == gap && i == r.FinalIndex || r.Map(i).Entities.Count(e => e.Kind == "duplicant") == 3)));
            var example = Run.Load(Path.Combine(Program.Home, "example")); Check("the documented example loads and shows one cot of three", example.Check.Verdict == Tri.No && example.Check.Cots.Count(c => c.Usable == Tri.Yes) == 1 && example.Synthetic == true);

            Func<Dictionary<string, object>, Dictionary<string, object>> firstDupe = d => D(A(D(d["evidence"])["duplicants"])[0]), lastCot = d => D(A(D(d["evidence"])["cots"])[2]);
            Check("a death before night fails the milestone", Changed(dir("01-three-cots"), d => { firstDupe(d)["alive"] = false; firstDupe(d)["died_s"] = 400; }).Check.Verdict == Tri.No);
            Check("a death after night does not", Changed(dir("01-three-cots"), d => { firstDupe(d)["alive"] = false; firstDupe(d)["died_s"] = 560; }).Check.Verdict == Tri.Yes);
            Check("a death with no time is unknown", Changed(dir("03-third-cot-late"), d => { firstDupe(d)["alive"] = false; }).Check.DupeState == Tri.Unknown);
            Check("an early sighting does not prove survival", Changed(dir("01-three-cots"), d => { firstDupe(d)["observed_s"] = 200; }).Check.Verdict == Tri.Unknown);
            Check("missing reachability is unknown", Changed(dir("01-three-cots"), d => lastCot(d).Remove("reachable")).Check.Verdict == Tri.Unknown);
            Check("an unreachable cot fails", Changed(dir("01-three-cots"), d => lastCot(d)["reachable"] = false).Check.Verdict == Tri.No);
            Check("no finish time: a map taken before night settles it", Changed(dir("01-three-cots"), d => lastCot(d)["completed_s"] = null).Check.Verdict == Tri.Yes);
            Check("no finish time and a later map: unknown", Changed(dir("03-third-cot-late"), d => lastCot(d)["completed_s"] = null).Check.Verdict == Tri.Unknown);
            Check("a claimed cot the map contradicts fails", Changed(dir("01-three-cots"), null, d => d["entities"] = A(d["entities"]).Where(e => !(((string)D(e)["id"]) == "Bed" && (int)D(A(D(e)["cells"])[0])["x"] == 50)).ToArray()).Check.Verdict == Tri.No);
            Check("an unlisted duplicant is unknown", Changed(dir("01-three-cots"), d => { var ev = D(d["evidence"]); ev["duplicants"] = A(ev["duplicants"]).Take(2).ToArray(); }).Check.DupeState == Tri.Unknown);
            Check("no cot list and hidden cells: a missing cot is unknown", Changed(dir("04-evidence-missing"), d => D(d["evidence"]).Remove("cots")).Check.CotState == Tri.Unknown);
            Check("a finished cot over a gap fails", Changed(dir("01-three-cots"), null, d => { var c = D(A(d["cells"])[22 * 60 + 50]); c["phase"] = "gas"; c["element"] = "Oxygen"; }).Check.Cots[2].Usable == Tri.No);
            var leak = Changed(dir("01-three-cots"), null, d => { var c = D(A(d["cells"])[21 * 60 + 50]); c["visible"] = false; });
            Check("hidden cells drop their contents, and objects partly in fog are not named", leak.FinalMap.At(50, 21) == null && !leak.FinalMap.EntitiesAt(51, 21).Any(e => e.Id == "Bed") && leak.FinalMap.OmittedPartlyHidden > 0 && leak.Check.Verdict == Tri.Unknown);
            var sparse = Changed(dir("01-three-cots"), d => { foreach (var k in new[] { "usage", "budgets", "advances", "time", "agent", "synthetic", "actions" }) d.Remove(k); });
            Check("optional sections can be missing", sparse.Synthetic == null && sparse.Usage.Count == 0 && sparse.Actions.Count == 0);

            string tmp = Path.Combine(Path.GetTempPath(), "oni-dash-bad-" + Guid.NewGuid().ToString("N")); Directory.CreateDirectory(tmp); string file = Path.Combine(tmp, "run.json");
            try
            {
                File.WriteAllText(file, "{ not json"); Check("broken JSON is refused", Refused(file, "not valid JSON"));
                File.WriteAllText(file, "{\"hello\":1}"); Check("an unrelated file is refused", Refused(file, "neither a run"));
                File.WriteAllText(file, "{\"schema\":\"" + Run.Schema + "\",\"maps\":[{\"file\":\"../x.json\",\"final\":true}]}"); Check("a map outside the folder is refused", Refused(file, "by name only"));
                File.WriteAllText(file, "{\"schema\":\"" + Run.Schema + "\",\"maps\":[{\"file\":\"gone.json\",\"final\":true}]}"); Check("a missing map is refused", Refused(file, "Missing file"));
                File.WriteAllText(file, "{\"version\":4,\"width\":9,\"height\":9,\"cells\":[]}"); Check("a short map is refused", Refused(file, "needs 81 cells"));
                Check("an empty folder is refused", Refused(Path.Combine(tmp, "none"), "no run.json") || Refused(tmp + "\\x\\run.json", "no run.json"));

                using (var s = new Stage(1600, 940)) Interface(s, sparse, file, dir);
                Smallest(dir);
            }
            finally { Directory.Delete(tmp, true); }

            if (realSnapshot != null) foreach (var f in realSnapshot.Split('|').SelectMany(p => Directory.Exists(p) ? Directory.GetFiles(p, "*.json") : new[] { p }))
                { var r = Run.Load(f); Check("reads recorded snapshot " + Path.GetFileName(f).Substring(0, 8) + ": " + r.FinalMap.Width + "x" + r.FinalMap.Height + ", " + r.FinalMap.Entities.Count + " objects, result unknown", r.MapOnly && r.Check.Verdict == Tri.Unknown && r.Synthetic == null); }
            log.Add(bad == 0 ? "All " + log.Count + " checks passed." : bad + " checks failed.");
            File.WriteAllLines(Path.Combine(Program.Home, "review", "tests.txt"), log, new UTF8Encoding(false)); return bad == 0 ? 0 : 1;
        }

        static void Interface(Stage s, Run sparse, string brokenFile, Func<string, string> dir)
        {
            var v = s.View; Program.LoadFixtures(v); s.Settle(); v.Map.Fit(true); var map = v.Map;
            Check("opens on the run with the unfinished cot, final map", v.Run.Id == "02-unfinished-cot" && map.Map.Final);
            Check("starts on the deciding tile", map.Selected != null && map.Map.EntitiesAt(map.Selected.Value.X, map.Selected.Value.Y).Any(e => e.Kind == "blueprint" && e.Id == "Bed"));
            var middle = new Point(map.ActualWidth * .6, map.ActualHeight * .4); var before = map.ToWorld(middle); double z = map.Zoom; map.ZoomAt(middle, 2); var after = map.ToWorld(middle);
            Check("zoom keeps the point under the cursor", Math.Abs(before.X - after.X) < .01 && Math.Abs(before.Y - after.Y) < .01 && Math.Abs(map.Zoom / z - 2) < .01);
            map.ZoomAt(middle, 1e6); Check("zoom has an upper limit", map.Zoom == MapView.MaxZoom); map.ZoomAt(middle, 1e-6); Check("zoom has a lower limit", map.Zoom == MapView.MinZoom); map.Fit(true);
            var c0 = map.Center; map.PanBy(120, -60, true); Check("panning moves the map with the pointer", map.Center.X < c0.X && map.Center.Y > c0.Y); map.PanBy(1e7, 1e7, true); Check("the colony can't be lost off screen", map.Center.X == 0 && map.Center.Y == 0); map.Fit(true);
            foreach (var p in new[] { new P(47, 21), new P(28, 18), new P(30, 22) }) { var q = map.ToScreen(p.X + .5, p.Y + .5); Check("the pointer reads tile " + p, Nullable.Equals(map.TileAt(q), p)); }
            map.Select(null); map.ClickAt(map.ToScreen(50.5, 20.5)); Check("click selects a tile", Nullable.Equals(map.Selected, new P(50, 20))); map.ClickAt(map.ToScreen(50.5, 20.5)); Check("a second click clears it", map.Selected == null);
            double w0 = map.Zoom; s.Raise(map, new MouseWheelEventArgs(Mouse.PrimaryDevice, 0, 120) { RoutedEvent = UIElement.MouseWheelEvent }); Check("a real wheel event zooms in", map.Zoom > w0); map.Fit(true);
            Action<UIElement, Key> key = (t, k) => { s.Raise(t, new KeyEventArgs(Keyboard.PrimaryDevice, s.Source, 0, k) { RoutedEvent = Keyboard.PreviewKeyDownEvent }); s.Raise(t, new KeyEventArgs(Keyboard.PrimaryDevice, s.Source, 0, k) { RoutedEvent = Keyboard.KeyDownEvent }); };
            map.Select(new P(47, 21)); key(map, Key.Right); Check("arrow keys move the selected tile", Nullable.Equals(map.Selected, new P(48, 21)));
            key(map, Key.D2); Check("key 2 switches to gas", map.CurrentLayer == Layer.Gas && Find<RadioButton>(v, "LGas").IsChecked == true); key(map, Key.D1);
            key(map, Key.OemOpenBrackets); Check("the bracket key steps back one map", v.MapIndex == v.Run.FinalIndex - 1 && !map.Map.Final); Check("earlier maps are labelled", Find<TextBlock>(v, "MomentText").Text.StartsWith("Earlier")); key(map, Key.OemCloseBrackets); Check("and forward again", map.Map.Final);
            Check("the playhead snaps to a recorded map", v.Time.MapAt(300) == v.Run.Maps.FindLastIndex(m => m.SimS <= 301));
            Find<RadioButton>(v, "FProblems").IsChecked = true; s.Settle(); Check("the filter lists only actions that did not complete", v.ActionRows == v.Run.Actions.Count(a => a.Problem) && v.ActionRows > 0);
            var plan = v.Run.Actions.Last(a => a.Title == "Build cot 3"); v.PickAction(plan, true); Check("choosing an action outlines its cells", map.Highlight.Count == 4);
            v.PickAction(v.Run.Actions[0], false); Check("choosing a filtered action shows the full list", v.ActionRows == v.Run.Actions.Count);
            int runsBefore = v.Runs.Count; var kept = v.Run; v.Open(brokenFile); Check("a bad file explains itself and keeps the current run", v.NoticeVisible && v.Run == kept && v.Runs.Count == runsBefore);
            v.Open(dir("01-three-cots")); Check("reopening a run replaces it in the list", v.Runs.Count == runsBefore && v.Run.Id == "01-three-cots" && !v.NoticeVisible);
            foreach (var r in v.Runs.ToList()) { v.Show(r); for (int i = 0; i < r.Maps.Count; i++) v.ShowMap(i); s.Settle(); }
            Check("every map in every fixture draws", true);
            var clipped = new List<string>(); foreach (var r in v.Runs.ToList()) { v.Show(r); s.Settle(); Clipped(v.Root, clipped); } Check("no single-line text is cut off" + (clipped.Count == 0 ? "" : ": " + string.Join(" | ", clipped.Distinct().Take(6))), clipped.Count == 0);
        }

        static void Smallest(Func<string, string> dir)
        {
            using (var s = new Stage(1120, 680))
            {
                Program.LoadFixtures(s.View); s.Settle(); var clipped = new List<string>(); Clipped(s.View.Root, clipped);
                Check("nothing is cut off in the smallest window" + (clipped.Count == 0 ? "" : ": " + string.Join(" | ", clipped.Distinct())), clipped.Count == 0);
                var off = new[] { "LMaterials", "LHeat", "TPlans", "TGrid", "ZoomOut", "Fit", "Play", "ToFinal", "Open", "FProblems" }.Where(n => { var b = Find<FrameworkElement>(s.View, n); var r = b.TransformToAncestor(s.View.Root).TransformBounds(new Rect(b.RenderSize)); return b.ActualHeight > 40 || b.ActualWidth < 28 || r.Right > 1120 || r.Left < 0 || r.Bottom > 680; }).ToList();
                Check("every control keeps its size and stays inside" + (off.Count == 0 ? "" : ": " + string.Join(", ", off)), off.Count == 0);
                Check("the map keeps at least 200 px of height", s.View.Map.ActualHeight >= 200);
            }
        }

        static void Clipped(DependencyObject o, List<string> found)
        {
            var t = o as TextBlock;
            if (t != null && t.IsVisible && t.TextWrapping == TextWrapping.NoWrap && t.Text != "") { var f = new FormattedText(t.Text, System.Globalization.CultureInfo.InvariantCulture, FlowDirection.LeftToRight, new Typeface(t.FontFamily, t.FontStyle, t.FontWeight, t.FontStretch), t.FontSize, Brushes.Black, null, TextFormattingMode.Display, 1); if (!t.Text.Contains("\n") && f.Width > t.ActualWidth + 2) found.Add(t.Text); }
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(o); i++) Clipped(VisualTreeHelper.GetChild(o, i), found);
        }
    }
}
