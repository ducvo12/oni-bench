using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace OniBench
{
    /// <summary>The whole screen. It holds no window code, so the review harness can render it without showing anything.</summary>
    public sealed class MainView
    {
        public readonly Grid Root; public readonly MapView Map = new MapView(); public readonly Timeline Time = new Timeline();
        public readonly ObservableCollection<Run> Runs = new ObservableCollection<Run>();
        public Run Run; public int MapIndex; public RunAction Action; public Action OpenRequested;
        readonly ComboBox runs; readonly ListBox actions; readonly StackPanel left, tile; readonly DispatcherTimer play = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(1100) };
        bool quiet;

        T Get<T>(string name) where T : class { var v = Root.FindName(name) as T; if (v == null) throw new InvalidOperationException("Missing " + name); return v; }
        static Brush Rgb(int v) { return Sprites.B(v); }
        const int Ink = 0x16211F, Soft = 0x4A5955;

        public MainView()
        {
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("Main.xaml")) Root = (Grid)XamlReader.Load(s);
            runs = Get<ComboBox>("Runs"); actions = Get<ListBox>("Actions"); left = Get<StackPanel>("Left"); tile = Get<StackPanel>("Tile");
            Get<Border>("MapHost").Child = Map; Get<Border>("TimeHost").Child = Time; Logo(Get<Canvas>("Logo"));
            runs.ItemsSource = Runs;
            runs.SelectionChanged += (a, b) => { if (!quiet && runs.SelectedItem != null) Show((Run)runs.SelectedItem); };
            Get<Button>("Open").Click += (a, b) => { if (OpenRequested != null) OpenRequested(); };
            Get<Button>("NoticeClose").Click += (a, b) => Notice(null);
            Toggle("FocusMap", on => PanelsHidden(on));
            Get<RadioButton>("LMaterials").Checked += (a, b) => SetLayer(Layer.Materials); Get<RadioButton>("LGas").Checked += (a, b) => SetLayer(Layer.Gas); Get<RadioButton>("LHeat").Checked += (a, b) => SetLayer(Layer.Temperature);
            Toggle("TPlans", on => { Map.ShowPlans = on; Map.Refresh(); }); Toggle("TDupes", on => { Map.ShowDupes = on; Map.Refresh(); });
            Toggle("TLabels", on => { Map.ShowLabels = on; Map.Refresh(); }); Toggle("TGrid", on => { Map.ShowGrid = on; Map.Refresh(); });
            Get<Button>("ZoomIn").Click += (a, b) => Map.ZoomBy(1.35); Get<Button>("ZoomOut").Click += (a, b) => Map.ZoomBy(1 / 1.35); Get<Button>("Fit").Click += (a, b) => Map.Fit();
            Get<Button>("Prev").Click += (a, b) => { Stop(); ShowMap(MapIndex - 1); }; Get<Button>("Next").Click += (a, b) => { Stop(); ShowMap(MapIndex + 1); };
            Get<Button>("ToFinal").Click += (a, b) => { Stop(); ShowMap(Run.FinalIndex); }; Get<Button>("Play").Click += (a, b) => PlayPause();
            play.Tick += (a, b) => { if (MapIndex >= Run.FinalIndex) Stop(); else { ShowMap(MapIndex + 1); if (MapIndex >= Run.FinalIndex) Stop(); } };
            foreach (var f in new[] { "FAll", "FOrders", "FProblems" }) Get<RadioButton>(f).Checked += (a, b) => Filter();
            actions.SelectionChanged += (a, b) => { if (!quiet) PickAction(actions.SelectedItem as RunAction, true); };
            Map.TileChanged += Inspect; Map.ViewChanged += () => Get<TextBlock>("ZoomText").Text = Fmt.N(Map.Zoom / 16 * 100, 0) + "%";
            Time.MapPicked += i => { Stop(); ShowMap(i); }; Time.ActionPicked += a => PickAction(a, true);
            Root.PreviewKeyDown += Keys; Root.SizeChanged += (a, b) => { if (b.WidthChanged) PanelsHidden(Get<ToggleButton>("FocusMap").IsChecked == true); };
        }

        void Toggle(string name, Action<bool> set) { var t = Get<ToggleButton>(name); t.Checked += (a, b) => set(true); t.Unchecked += (a, b) => set(false); }

        public void Add(Run r) { var old = Runs.FirstOrDefault(k => k.Folder == r.Folder && k.Id == r.Id); if (old != null) Runs[Runs.IndexOf(old)] = r; else Runs.Add(r); }

        public void Open(string path)
        {
            try { var r = Run.Load(path); Add(r); Show(r); Notice(null); }
            catch (Exception x) { if (!(x is RunFormatException || x is IOException || x is UnauthorizedAccessException || x is InvalidCastException || x is FormatException || x is OverflowException)) throw; Notice("Couldn't open that run. " + x.Message); }
        }
        public void Notice(string text) { Get<Border>("Notice").Visibility = text == null ? Visibility.Collapsed : Visibility.Visible; Get<TextBlock>("NoticeText").Text = text ?? ""; }
        public bool NoticeVisible { get { return Get<Border>("Notice").Visibility == Visibility.Visible; } }

        public void Show(Run r)
        {
            // Load the map first. If it is broken the screen stays on the previous run.
            var final = r.FinalMap; Stop(); Run = r; Action = null; quiet = true; runs.SelectedItem = r; quiet = false;
            var ribbon = Get<Border>("Ribbon"); ribbon.Visibility = r.Synthetic == false ? Visibility.Collapsed : Visibility.Visible;
            Get<TextBlock>("RibbonText").Text = r.Synthetic == true ? "Synthetic fixture. The colony, actions, timings and token counts on this screen are invented. No game or model produced them."
                : "This file does not say whether its data is synthetic.";
            Get<TextBlock>("Agent").Text = r.MapOnly ? "" : (r.AgentLabel ?? "Agent not recorded") + (r.AgentKind == "local" ? "\nLocal agent" : r.AgentKind == "cloud" ? "\nCloud agent" : "");
            PanelsHidden(Get<ToggleButton>("FocusMap").IsChecked == true); Left(); Filter(); if (actions.Items.Count > 0) actions.ScrollIntoView(actions.Items[0]); MapIndex = r.FinalIndex; ShowMap(MapIndex);
            // Start on the cot that decides the result.
            var key = r.Check.Cots.Where(c => c.Cells.Count > 0).OrderBy(c => c.Usable == Tri.No ? 0 : c.Usable == Tri.Unknown ? 1 : 2).ThenByDescending(c => c.CompletedS ?? 0).FirstOrDefault();
            Map.Select(key == null ? (P?)null : key.Cells[0]); Map.Fit(true); left.BringIntoView();
            Get<ScrollViewer>("LeftScroll").ScrollToTop();
        }

        public void ShowMap(int i)
        {
            if (Run == null || i < 0 || i >= Run.Maps.Count) return;
            ColonyMap m; try { m = Run.Map(i); } catch (RunFormatException x) { Stop(); Notice("Couldn't show that map. " + x.Message); return; }
            MapIndex = i; Map.Show(Run, m); Time.Show(Run, i, Action);
            string at = m.SimS == null ? "" : " at " + Fmt.N(m.SimS.Value, 0) + "\u00A0s";
            Get<TextBlock>("MomentText").Text = Run.MapOnly ? "Recorded map" : m.Final ? "Final map" + at : "Earlier map" + at; Get<Border>("Moment").Background = m.Final ? Sprites.B(0x0B1213, .9) : Rgb(0x1668B0);
            Get<TextBlock>("TimeTitle").Text = Run.MapOnly ? "One map" : "Map " + (i + 1) + " of " + Run.Maps.Count + at;
            Get<Button>("Prev").IsEnabled = i > 0; Get<Button>("Next").IsEnabled = Get<Button>("ToFinal").IsEnabled = i < Run.FinalIndex; Get<Button>("Play").IsEnabled = Run.Maps.Count > 1;
            Legend();
        }

        public void PlayPause()
        {
            if (play.IsEnabled) { Stop(); return; }
            if (Run.Maps.Count < 2) return; if (MapIndex >= Run.FinalIndex) ShowMap(0); play.Start(); Get<Button>("Play").Content = "Pause";
        }
        void Stop() { play.Stop(); Get<Button>("Play").Content = "Play"; }

        public void SetLayer(Layer l) { Map.SetLayer(l); var b = Get<RadioButton>(l == Layer.Gas ? "LGas" : l == Layer.Temperature ? "LHeat" : "LMaterials"); if (b.IsChecked != true) b.IsChecked = true; Legend(); }
        public void PanelsHidden(bool hide)
        {
            bool narrow = Root.ActualWidth < 1400; Get<TextBlock>("SpeedKey").Visibility = narrow && !hide || Run != null && Run.MapOnly ? Visibility.Collapsed : Visibility.Visible; Get<Border>("LegendBox").Visibility = Root.ActualHeight < 760 ? Visibility.Collapsed : Visibility.Visible;
            Get<ColumnDefinition>("LeftCol").Width = new GridLength(hide ? 0 : narrow ? 276 : 318); Get<ColumnDefinition>("RightCol").Width = new GridLength(hide ? 0 : narrow ? 318 : 372);
            var t = Get<ToggleButton>("FocusMap"); if (t.IsChecked != hide) t.IsChecked = hide;
        }

        public void PickAction(RunAction a, bool move)
        {
            Action = a; quiet = true;
            if (a != null && !actions.Items.Contains(a)) { Get<RadioButton>("FAll").IsChecked = true; Filter(); }
            actions.SelectedItem = a; if (a != null) actions.ScrollIntoView(a); quiet = false;
            Map.Focus(a == null ? new List<P>() : a.Cells.Where(c => Map.Map.Inside(c.X, c.Y)).ToList(), move); Time.Show(Run, MapIndex, a);
        }

        void Filter()
        {
            if (Run == null) return; quiet = true;
            var list = Run.Actions.Where(a => Get<RadioButton>("FProblems").IsChecked == true ? a.Problem : Get<RadioButton>("FOrders").IsChecked != true || a.IsOrder).ToList();
            actions.ItemsSource = list; if (Action != null && list.Contains(Action)) actions.SelectedItem = Action; quiet = false;
            var none = Get<TextBlock>("NoActions"); none.Visibility = list.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
            none.Text = Run.Actions.Count == 0 ? "No actions were recorded for this file." : "Nothing here. Every recorded action finished.";
        }
        public int ActionRows { get { return actions.Items.Count; } }

        void Keys(object s, KeyEventArgs e)
        {
            if (Run == null || (Keyboard.Modifiers & ModifierKeys.Alt) != 0) return;
            if (e.Key == Key.O && (Keyboard.Modifiers & ModifierKeys.Control) != 0) { if (OpenRequested != null) OpenRequested(); e.Handled = true; return; }
            if (runs.IsDropDownOpen || (Keyboard.Modifiers & ModifierKeys.Control) != 0) return;
            bool button = Keyboard.FocusedElement is ButtonBase || Keyboard.FocusedElement is ComboBox;
            switch (e.Key)
            {
                case Key.D1: SetLayer(Layer.Materials); break; case Key.D2: SetLayer(Layer.Gas); break; case Key.D3: SetLayer(Layer.Temperature); break;
                case Key.OemPlus: case Key.Add: Map.ZoomBy(1.35); break; case Key.OemMinus: case Key.Subtract: Map.ZoomBy(1 / 1.35); break; case Key.D0: case Key.NumPad0: Map.Fit(); break;
                case Key.G: var g = Get<ToggleButton>("TGrid"); g.IsChecked = g.IsChecked != true; break;
                case Key.M: var f = Get<ToggleButton>("FocusMap"); f.IsChecked = f.IsChecked != true; break;
                case Key.OemOpenBrackets: Stop(); ShowMap(MapIndex - 1); break; case Key.OemCloseBrackets: Stop(); ShowMap(MapIndex + 1); break;
                case Key.Space: if (button) return; PlayPause(); break;
                case Key.Escape: Map.Select(null); PickAction(null, false); Notice(null); break;
                default: return;
            }
            e.Handled = true;
        }

        // ---- small builders

        TextBlock Txt(string s, double size = 13.5, int color = Ink, bool bold = false) { return new TextBlock { Text = s, FontSize = size, Foreground = Rgb(color), FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal, TextWrapping = TextWrapping.Wrap }; }
        TextBlock Head(string s, double top = 0) { return new TextBlock { Text = s, Style = (Style)Root.Resources["H"], Margin = new Thickness(0, top, 0, 6), TextWrapping = TextWrapping.Wrap }; }
        static int Tint(Tri t) { return t == Tri.Yes ? 0x0B7F78 : t == Tri.No ? 0xB8321F : 0x85600B; }
        static string Sign(Tri t) { return t == Tri.Yes ? "✓" : t == Tri.No ? "✕" : "?"; }
        Border Badge(Tri t, double size)
        {
            return new Border { Width = size, Height = size, CornerRadius = new CornerRadius(size / 2), Background = Rgb(Tint(t)), VerticalAlignment = VerticalAlignment.Top, Child = new TextBlock { Text = Sign(t), Foreground = Brushes.White, FontSize = size * .58, FontWeight = FontWeights.Bold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
        }
        static DockPanel Row(UIElement a, UIElement b, double gap) { var d = new DockPanel(); DockPanel.SetDock(a, Dock.Left); ((FrameworkElement)a).Margin = new Thickness(0, 0, gap, 0); d.Children.Add(a); d.Children.Add(b); return d; }
        UIElement Pair(string name, string value, bool missing = false)
        {
            var d = new DockPanel { Margin = new Thickness(0, 2, 0, 2) }; var v = Txt(value, 13.5, missing ? 0x85600B : Ink); v.TextAlignment = TextAlignment.Right; v.Margin = new Thickness(10, 0, 0, 0);
            var n = Txt(name, 13.5, Soft); n.TextWrapping = TextWrapping.NoWrap; DockPanel.SetDock(n, Dock.Left); d.Children.Add(n); d.Children.Add(v); return d;
        }

        // ---- left panel

        void Left()
        {
            left.Children.Clear(); var ev = Run.Check;
            var verdict = new StackPanel(); verdict.Children.Add(new TextBlock { Text = ev.Headline, FontFamily = new FontFamily("Bahnschrift"), FontSize = 24, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 3) });
            left.Children.Add(Row(Badge(ev.Verdict, 28), verdict, 11));
            var why = Txt(ev.Detail, 14); why.Margin = new Thickness(0, 4, 0, 0); left.Children.Add(why);
            var goal = Txt("Goal: " + Run.CotsRequired + " usable cots before the first night at " + Fmt.N(Run.NightS, 0) + "\u00A0s, with " + Run.DupesRequired + " duplicants alive. Checked here from the recorded evidence. Not an official score.", 12.5, Soft); goal.Margin = new Thickness(0, 8, 0, 0); left.Children.Add(goal);

            left.Children.Add(Head("Cots", 18));
            foreach (var c in ev.Cots) left.Children.Add(CotRow(c));

            left.Children.Add(Head("Duplicants", 14));
            if (ev.Dupes.Count == 0) left.Children.Add(Txt("Not recorded", 13.5, Soft));
            foreach (var d in ev.Dupes)
            {
                var line = new DockPanel(); var det = Txt(d.Detail, 12.5, Soft); det.TextAlignment = TextAlignment.Right; det.VerticalAlignment = VerticalAlignment.Center; line.Children.Add(Row(Badge(d.State, 16), Txt(d.Label, 13.5, Ink, true), 8)); line.Children.Add(det); line.Margin = new Thickness(0, 3, 0, 3); left.Children.Add(line);
            }

            if (Run.MapOnly) return;
            left.Children.Add(Head(Run.AgentKind == "local" ? "Local budget" : "Budget", 18));
            if (Run.Budgets.Count == 0) left.Children.Add(Txt("Not recorded", 13.5, Soft));
            foreach (var b in Run.Budgets) left.Children.Add(Meter(b));
            left.Children.Add(Head("Time", 18));
            double? sim = Run.StartS != null && Run.EndS != null ? Run.EndS - Run.StartS : null;
            var timed = Run.Advances.Where(a => a.ActualX != null).ToList(); double wall = timed.Sum(a => a.WallS.Value), ran = timed.Sum(a => a.EndS - a.StartS);
            left.Children.Add(Pair("Simulated", sim == null ? "Not recorded" : Fmt.N(sim.Value, 0) + "\u00A0s", sim == null));
            left.Children.Add(Pair("Elapsed", Run.ElapsedS == null ? "Not recorded" : Fmt.Clock(Run.ElapsedS.Value) + " min", Run.ElapsedS == null));
            left.Children.Add(Pair("Speed while running", wall > 0 ? Fmt.N(ran / wall, 2) + "×" : "Not recorded", wall <= 0));
            left.Children.Add(Pair("Speed including pauses", sim != null && Run.ElapsedS > 0 ? Fmt.N(sim.Value / Run.ElapsedS.Value, 2) + "×" : "Not recorded", !(sim != null && Run.ElapsedS > 0)));

            left.Children.Add(Head("Tokens", 18));
            left.Children.Add(Usage("Input", "input_tokens")); left.Children.Add(Usage("Output", "output_tokens")); left.Children.Add(Usage("Reasoning", "reasoning_tokens"));
            left.Children.Add(Usage("Cache read", "cache_read_input_tokens")); left.Children.Add(Usage("Cache write", "cache_creation_input_tokens"));

        }

        UIElement Usage(string name, string key) { double? v; Run.Usage.TryGetValue(key, out v); return Pair(name, v == null ? "Not reported" : Fmt.N(v.Value, 0), v == null); }

        UIElement CotRow(CotCheck c)
        {
            var body = new StackPanel(); var top = new DockPanel();
            var state = Txt(c.Usable == Tri.Yes ? "Usable" : c.Usable == Tri.No ? "Not usable" : "Unknown", 13, Tint(c.Usable), true); DockPanel.SetDock(state, Dock.Right); top.Children.Add(state);
            top.Children.Add(Txt("Cot " + c.Number + (c.Blueprint ? ", blueprint" : ""), 13.5, Ink, true)); body.Children.Add(top);
            if (c.Usable == Tri.Yes) body.Children.Add(Txt(c.CompletedS == null ? "Built before night" : "Finished at " + Fmt.N(c.CompletedS.Value, 0) + "\u00A0s", 12.5, Soft));
            else foreach (var f in c.Facts.Where(f => f.State != Tri.Yes)) body.Children.Add(Txt(f.Detail, 12.5, Soft));
            var row = Row(Badge(c.Usable, 20), body, 10); if (c.Cells.Count == 0) { row.Margin = new Thickness(0, 7, 0, 7); return row; }
            var b = new Button { Style = (Style)Root.Resources["RowBtn"], Content = row, ToolTip = "Show on the map" };
            b.Click += (s, e) => ShowCot(c); return b;
        }
        public void ShowCot(CotCheck c) { Map.Focus(c.Cells, true); Map.Select(c.Cells[0]); }

        UIElement Meter(Budget b)
        {
            var p = new StackPanel { Margin = new Thickness(0, 3, 0, 8) }; Func<double, string> n = v => Fmt.N(v, v % 1 == 0 || v >= 100 ? 0 : 1);
            string unit = b.Unit == "" || b.Unit == "tokens" || b.Unit == "calls" ? "" : " " + b.Unit;
            p.Children.Add(Pair(b.Name, b.Used == null ? "Not reported" : n(b.Used.Value) + (b.Limit == null ? unit : " of " + n(b.Limit.Value) + unit), b.Used == null));
            if (b.Limit == null || b.Limit <= 0) return p;
            var track = new Grid { Height = 6, Margin = new Thickness(0, 2, 0, 0) }; double f = b.Used == null ? 0 : Math.Max(0, b.Used.Value / b.Limit.Value), part = Math.Min(1, f);
            if (b.Used == null) track.Children.Add(new Rectangle { Stroke = Rgb(0x8A9894), StrokeThickness = 1, StrokeDashArray = new DoubleCollection { 3, 3 }, RadiusX = 3, RadiusY = 3 });
            else
            {
                track.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(part, GridUnitType.Star) }); track.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1 - part, GridUnitType.Star) });
                var back = new Border { Background = Rgb(0xD3DBD8), CornerRadius = new CornerRadius(3) }; Grid.SetColumnSpan(back, 2); track.Children.Add(back);
                track.Children.Add(new Border { Background = Rgb(f > 1 ? 0xB8321F : 0x3E625F), CornerRadius = new CornerRadius(3) });
            }
            p.Children.Add(track); if (f > 1) p.Children.Add(Txt("Over the limit", 12.5, 0xB8321F, true)); return p;
        }

        // ---- tile inspector

        void Inspect()
        {
            tile.Children.Clear(); if (Run == null || Map.Map == null) return;
            var at = Map.Hover ?? Map.Selected; var m = Map.Map; bool pinned = Map.Hover == null || Nullable.Equals(Map.Hover, Map.Selected);
            if (at == null) { tile.Children.Add(Head("Tile")); tile.Children.Add(Txt("Point at a tile to read it. Click to keep it selected, then use the arrow keys to move.", 13.5, Soft)); return; }
            var p = at.Value; var c = m.At(p.X, p.Y); var top = new DockPanel(); var note = Txt(pinned ? "Selected" : "Under pointer", 12.5, Soft); note.VerticalAlignment = VerticalAlignment.Center; DockPanel.SetDock(note, Dock.Right); top.Children.Add(note); top.Children.Add(Head("Tile " + p)); tile.Children.Add(top);
            if (c == null)
            {
                tile.Children.Add(new TextBlock { Text = "Hidden", FontFamily = new FontFamily("Bahnschrift"), FontSize = 24, Margin = new Thickness(0, 0, 0, 4) });
                tile.Children.Add(Txt("This tile was not visible when the map was recorded. It may hold rock, gas or objects.", 13.5, Soft));
            }
            else
            {
                tile.Children.Add(new TextBlock { Text = c.Element == "Vacuum" ? "Vacuum" : Fmt.Name(c.Element), FontFamily = new FontFamily("Bahnschrift"), FontSize = 24, Margin = new Thickness(0, 0, 0, 4) });
                tile.Children.Add(Pair("State", char.ToUpperInvariant(c.Phase[0]) + c.Phase.Substring(1)));
                tile.Children.Add(Pair("Mass", c.MassKg == null ? "Not recorded" : Fmt.Mass(c.MassKg.Value), c.MassKg == null));
                tile.Children.Add(Pair("Temperature", c.TemperatureC == null ? "Not recorded" : Fmt.N(c.TemperatureC.Value, 1) + " °C", c.TemperatureC == null && c.Phase != "vacuum"));
                if (!m.EntitiesRecorded) tile.Children.Add(Pair("Objects", "Not recorded", true));
                foreach (var g in m.EntitiesAt(p.X, p.Y).OrderByDescending(Sprites.Order).GroupBy(e => e.Kind + "/" + e.Id).Take(12)) tile.Children.Add(ObjectRow(g.First(), g.Count()));
            }
            var cot = Run.Check.Cots.FirstOrDefault(k => k.Cells.Contains(p));
            if (cot != null && m.Final)
            {
                var facts = new StackPanel { Margin = new Thickness(0, 8, 0, 0) }; facts.Children.Add(Txt("Cot " + cot.Number + " evidence", 13.5, Ink, true));
                foreach (var f in cot.Facts) { var r = Row(Badge(f.State, 15), Txt(f.Detail, 13), 8); r.Margin = new Thickness(0, 4, 0, 0); facts.Children.Add(r); }
                tile.Children.Add(facts);
            }
            var here = Run.Actions.Where(a => a.Cells.Contains(p)).ToList(); if (here.Count == 0) return;
            var h = Txt("Actions on this tile", 13.5, Ink, true); h.Margin = new Thickness(0, 10, 0, 0); tile.Children.Add(h);
            foreach (var a in here)
            {
                var b = new Button { Style = (Style)Root.Resources["RowBtn"], ToolTip = "Show in the action list" }; var act = a; b.Click += (s, e) => PickAction(act, false);
                var line = new DockPanel(); var o = Txt(a.OutcomeText, 12.5, Soft); DockPanel.SetDock(o, Dock.Right); line.Children.Add(o); line.Children.Add(Row(new OutcomeMark { Outcome = a.Outcome }, Txt(a.TimeText + "  " + a.Title, 13), 6)); b.Content = line; tile.Children.Add(b);
            }
        }

        UIElement ObjectRow(Entity e, int count)
        {
            bool plan = e.Kind == "blueprint", dig = e.Kind == "digMarker", building = e.Kind == "building";
            string tag = plan ? "Blueprint, not built" : building ? "Finished building" : dig ? "Dig order, not dug" : e.Kind == "resource" ? "Loose material" : char.ToUpperInvariant(e.Kind[0]) + e.Kind.Substring(1);
            var chip = new Border { Background = plan ? Rgb(0xDCEBF7) : building ? Rgb(0xD5EBE7) : dig ? Rgb(0xF8E7BF) : Rgb(0xE1E7E4), BorderBrush = plan ? Rgb(0x1668B0) : null, BorderThickness = new Thickness(plan ? 1 : 0), CornerRadius = new CornerRadius(3), Padding = new Thickness(7, 2, 7, 2), HorizontalAlignment = HorizontalAlignment.Right, Child = Txt(tag, 12.5) };
            var d = new DockPanel { Margin = new Thickness(0, 5, 0, 1) }; DockPanel.SetDock(chip, Dock.Right); d.Children.Add(chip); var n = Txt((e.Kind == "duplicant" ? e.Id : Fmt.Name(e.Id)) + (count > 1 ? " × " + count : ""), 14, Ink, true); n.VerticalAlignment = VerticalAlignment.Center; d.Children.Add(n); return d;
        }

        // ---- legend

        void Legend()
        {
            var w = Get<WrapPanel>("Legend"); w.Children.Clear(); if (Map.Map == null) return; var m = Map.Map;
            Action<UIElement, string> add = (icon, text) => { var s = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 1, 14, 1) }; ((FrameworkElement)icon).VerticalAlignment = VerticalAlignment.Center; s.Children.Add(icon); s.Children.Add(new TextBlock { Text = text, Foreground = Brushes.White, FontSize = 12.5, Margin = new Thickness(6, 0, 0, 0) }); w.Children.Add(s); };
            Func<Brush, UIElement> box = b => new Rectangle { Width = 13, Height = 13, RadiusX = 2, RadiusY = 2, Fill = b };
            if (Map.CurrentLayer == Layer.Gas)
            {
                var gas = m.Cells.Where(c => c != null && c.Phase == "gas").GroupBy(c => c.Element).OrderByDescending(g => g.Count()).Select(g => g.Key).ToList();
                foreach (var g in gas.Where(k => Terrain.GasColors.ContainsKey(k))) add(box(new SolidColorBrush(Terrain.GasColor(g))), Fmt.Name(g) + (g == "CarbonDioxide" ? " (dotted)" : ""));
                if (gas.Any(k => !Terrain.GasColors.ContainsKey(k))) add(box(new SolidColorBrush(Terrain.OtherGas)), "Other gas"); add(new Border { Width = 0 }, "Brighter means more mass");
            }
            else if (Map.CurrentLayer == Layer.Temperature)
            {
                var ramp = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(1, 0) }; for (int i = 0; i <= 10; i++) ramp.GradientStops.Add(new GradientStop(Terrain.Heat(i * 5), i / 10.0));
                var s = new StackPanel { Orientation = Orientation.Horizontal }; foreach (var part in new UIElement[] { new TextBlock { Text = "0 °C or less", Foreground = Brushes.White, FontSize = 12.5 }, new Rectangle { Width = 150, Height = 11, Fill = ramp, Margin = new Thickness(8, 0, 8, 0) }, new TextBlock { Text = "50 °C or more", Foreground = Brushes.White, FontSize = 12.5 } }) s.Children.Add(part); w.Children.Add(s);
            }
            else
            {
                Func<string, UIElement> art = kind =>
                {
                    var g = new DrawingGroup(); using (var dc = g.Open()) { dc.DrawRectangle(Brushes.Transparent, null, new Rect(0, 0, 1, 1)); Sprites.Draw(dc, new Entity { Kind = kind, Id = kind == "digMarker" ? "Dig" : kind == "building" ? "Bed" : "Tile", Cells = kind == "building" ? new List<P> { new P(0, 0), new P(1, 1) } : new List<P> { new P(0, 0) } }, 0, false); }
                    return new Image { Source = new DrawingImage(g), Width = kind == "building" ? 24 : 16, Height = kind == "building" ? 20 : 16 };
                };
                add(art("building"), "Finished cot"); add(art("blueprint"), "Blueprint"); add(art("digMarker"), "Dig order");
                if (m.Hidden > 0)
                {
                    var g = new DrawingGroup(); using (var dc = g.Open()) { dc.DrawRectangle(Rgb(0x101A1B), Sprites.Line(0x4B6366, 1), new Rect(0, 0, 13, 13)); dc.DrawLine(Sprites.Line(0x4B6366, 1), new Point(1, 9), new Point(9, 1)); dc.DrawLine(Sprites.Line(0x4B6366, 1), new Point(5, 12), new Point(12, 5)); }
                    add(new Image { Source = new DrawingImage(g), Width = 14, Height = 14 }, "Hidden, contents unknown");
                }
            }
        }

        static void Logo(Canvas c)
        {
            // Three bunks in a shaft: two finished, one still to build.
            for (int i = 0; i < 3; i++) { var r = new Rectangle { Width = 22, Height = 6, RadiusX = 1.5, RadiusY = 1.5, Fill = i == 2 ? null : Rgb(i == 0 ? 0xD9573F : 0x22312F), Stroke = Rgb(i == 0 ? 0xD9573F : i == 1 ? 0x22312F : 0x1668B0), StrokeThickness = 1.5 }; if (i == 2) r.StrokeDashArray = new DoubleCollection { 2, 1.4 }; Canvas.SetLeft(r, 6); Canvas.SetTop(r, 3 + i * 9.5); c.Children.Add(r); }
            var post = new Rectangle { Width = 3, Height = 29, Fill = Rgb(0x22312F) }; Canvas.SetLeft(post, 1); Canvas.SetTop(post, 1); c.Children.Add(post);
        }
    }
}
