using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace OniBench
{
    public sealed class MapView : FrameworkElement
    {
        public const double MinZoom = 3, MaxZoom = 96;
        const double Ruler = 22;
        static readonly Typeface Text = new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
        static readonly Typeface Digits = new Typeface(new FontFamily("Bahnschrift"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);

        ColonyMap map; Run run; Layer layer; BitmapSource terrain; DrawingGroup objects;
        readonly Dictionary<string, BitmapSource> cache = new Dictionary<string, BitmapSource>();
        double zoom = 14, tZoom = 14; Point center, tCenter; bool animating, fitted = true; long lastTick;
        Point? press; Point pressCenter; bool dragging, mini; P? hover;

        public bool ShowPlans = true, ShowDupes = true, ShowLabels = true, ShowGrid;
        public bool Animate = SystemParameters.ClientAreaAnimation;
        public P? Selected { get; private set; }
        public P? Hover { get { return hover; } }
        public List<P> Highlight { get; private set; }
        public ColonyMap Map { get { return map; } }
        public double Zoom { get { return tZoom; } }
        public Point Center { get { return tCenter; } }
        public event Action TileChanged, ViewChanged;

        public MapView()
        {
            Focusable = true; ClipToBounds = true; Cursor = Cursors.Cross; Highlight = new List<P>(); SnapsToDevicePixels = true; FocusVisualStyle = null;
            RenderOptions.SetBitmapScalingMode(this, BitmapScalingMode.HighQuality);
            System.Windows.Automation.AutomationProperties.SetName(this, "Colony map. Arrow keys choose a tile, plus and minus zoom.");
        }

        public void Show(Run r, ColonyMap m)
        {
            bool sameRun = run == r; run = r; map = m;
            if (!sameRun) { cache.Clear(); Selected = null; Highlight = new List<P>(); hover = null; }
            Rebuild(); if (!sameRun || fitted) Fit(!sameRun); Raise(TileChanged); InvalidateVisual();
        }
        public void SetLayer(Layer l) { layer = l; Rebuild(); InvalidateVisual(); }
        public Layer CurrentLayer { get { return layer; } }
        public void Refresh() { objects = null; InvalidateVisual(); }
        void Rebuild()
        {
            objects = null; if (map == null) { terrain = null; return; }
            string key = map.GetHashCode() + "/" + layer;
            if (cache.Count > 14) cache.Clear(); // about 9 MB each
            if (!cache.TryGetValue(key, out terrain)) cache[key] = terrain = Terrain.Render(map, layer, Math.Max(8, Math.Min(32, 1900 / map.Width)));
        }
        static void Raise(Action a) { if (a != null) a(); }

        // ---- camera

        Rect Plate { get { return new Rect(Ruler, Ruler, Math.Max(1, ActualWidth - Ruler), Math.Max(1, ActualHeight - Ruler)); } }
        Point Origin { get { var p = Plate; return new Point(p.X + p.Width / 2 - center.X * zoom, p.Y + p.Height / 2 - center.Y * zoom); } }
        public Point ToScreen(double x, double y) { var o = Origin; return new Point(o.X + x * zoom, o.Y + y * zoom); }
        public Point ToWorld(Point s) { var o = Origin; return new Point((s.X - o.X) / zoom, (s.Y - o.Y) / zoom); }
        public P? TileAt(Point s)
        {
            if (map == null || !Plate.Contains(s)) return null;
            var w = ToWorld(s); var p = new P((int)Math.Floor(w.X), (int)Math.Floor(w.Y));
            return map.Inside(p.X, p.Y) ? p : (P?)null;
        }
        /// <summary>Everything the source recorded, with a little fog around it.</summary>
        public void Fit(bool jump = false)
        {
            if (map == null) return;
            int x0 = map.Width, y0 = map.Height, x1 = 0, y1 = 0;
            for (int y = 0; y < map.Height; y++) for (int x = 0; x < map.Width; x++) if (map.At(x, y) != null) { x0 = Math.Min(x0, x); y0 = Math.Min(y0, y); x1 = Math.Max(x1, x + 1); y1 = Math.Max(y1, y + 1); }
            if (x1 <= x0) { x0 = y0 = 0; x1 = map.Width; y1 = map.Height; }
            Frame(new Rect(x0, y0, x1 - x0, y1 - y0), 1, jump); fitted = true;
        }
        public void Frame(Rect r, double pad, bool jump = false)
        {
            var p = Plate; fitted = false;
            tZoom = Clamp(Math.Min(p.Width / (r.Width + 2 * pad), p.Height / (r.Height + 2 * pad)), MinZoom, MaxZoom);
            tCenter = new Point(r.X + r.Width / 2, r.Y + r.Height / 2); Go(jump);
        }
        public void ZoomAt(Point s, double factor)
        {
            if (map == null) return;
            var p = Plate; var mid = new Point(p.X + p.Width / 2, p.Y + p.Height / 2);
            var at = new Point(tCenter.X + (s.X - mid.X) / tZoom, tCenter.Y + (s.Y - mid.Y) / tZoom);
            tZoom = Clamp(tZoom * factor, MinZoom, MaxZoom); fitted = false;
            tCenter = new Point(at.X - (s.X - mid.X) / tZoom, at.Y - (s.Y - mid.Y) / tZoom); Go(false);
        }
        public void ZoomBy(double factor) { var p = Plate; ZoomAt(new Point(p.X + p.Width / 2, p.Y + p.Height / 2), factor); }
        public void PanBy(double dx, double dy, bool jump = false) { tCenter = new Point(tCenter.X - dx / tZoom, tCenter.Y - dy / tZoom); fitted = false; Go(jump); }
        static double Clamp(double v, double a, double b) { return Math.Max(a, Math.Min(b, v)); }

        void Go(bool jump)
        {
            if (map != null) tCenter = new Point(Clamp(tCenter.X, 0, map.Width), Clamp(tCenter.Y, 0, map.Height));
            if (jump || !Animate || !IsLoaded) { zoom = tZoom; center = tCenter; Stop(); InvalidateVisual(); }
            else if (!animating) { animating = true; lastTick = 0; CompositionTarget.Rendering += Tick; }
            Raise(ViewChanged);
        }
        void Stop() { if (animating) { animating = false; CompositionTarget.Rendering -= Tick; } }
        void Tick(object s, EventArgs e)
        {
            long now = ((RenderingEventArgs)e).RenderingTime.Ticks; if (now == lastTick) return;
            double dt = lastTick == 0 ? .016 : Math.Min(.05, (now - lastTick) / 1e7), k = 1 - Math.Exp(-dt * 16); lastTick = now;
            zoom *= Math.Pow(tZoom / zoom, k); center = new Point(center.X + (tCenter.X - center.X) * k, center.Y + (tCenter.Y - center.Y) * k);
            if (Math.Abs(tZoom / zoom - 1) < .002 && Math.Abs(center.X - tCenter.X) * zoom < .3 && Math.Abs(center.Y - tCenter.Y) * zoom < .3) { zoom = tZoom; center = tCenter; Stop(); }
            InvalidateVisual();
        }
        protected override void OnRenderSizeChanged(SizeChangedInfo i) { base.OnRenderSizeChanged(i); if (fitted) Fit(true); }

        // ---- selection

        public void Select(P? p)
        {
            Selected = p; if (p != null) EnsureVisible(p.Value); Raise(TileChanged); InvalidateVisual();
        }
        void EnsureVisible(P p)
        {
            var s = Plate; double hw = s.Width / 2 / tZoom - 1.5, hh = s.Height / 2 / tZoom - 1.5; var c = tCenter;
            if (hw > 0) c.X = Clamp(c.X, p.X + .5 - hw, p.X + .5 + hw); if (hh > 0) c.Y = Clamp(c.Y, p.Y + .5 - hh, p.Y + .5 + hh);
            if (c != tCenter) { tCenter = c; fitted = false; Go(false); }
        }
        /// <summary>Outlines the cells of an action or a cot and brings them into view.</summary>
        public void Focus(IEnumerable<P> cells, bool move)
        {
            Highlight = cells.ToList();
            if (move && Highlight.Count > 0)
            {
                int x0 = Highlight.Min(c => c.X), y0 = Highlight.Min(c => c.Y), x1 = Highlight.Max(c => c.X) + 1, y1 = Highlight.Max(c => c.Y) + 1; var p = Plate;
                double fit = Math.Min(p.Width / (x1 - x0 + 10), p.Height / (y1 - y0 + 8));
                if (fit < tZoom || tZoom < 22) tZoom = Clamp(Math.Min(fit, 34), MinZoom, MaxZoom);
                tCenter = new Point((x0 + x1) / 2.0, (y0 + y1) / 2.0); fitted = false; Go(false);
            }
            InvalidateVisual();
        }

        // ---- input

        protected override HitTestResult HitTestCore(PointHitTestParameters p) { return new PointHitTestResult(this, p.HitPoint); }
        protected override void OnMouseWheel(MouseWheelEventArgs e) { ZoomAt(e.GetPosition(this), Math.Pow(1.0018, e.Delta)); e.Handled = true; }
        protected override void OnMouseDown(MouseButtonEventArgs e)
        {
            Focus(); var at = e.GetPosition(this); press = at; pressCenter = tCenter; dragging = false; CaptureMouse();
            mini = e.ChangedButton == MouseButton.Left && MiniRect().Contains(at); if (mini) MiniGo(at); e.Handled = true;
        }
        protected override void OnMouseMove(MouseEventArgs e)
        {
            var at = e.GetPosition(this);
            if (press != null && mini) { MiniGo(at); return; }
            if (press != null)
            {
                var d = at - press.Value;
                if (!dragging && d.Length > 4) { dragging = true; Cursor = Cursors.SizeAll; }
                if (dragging) { tCenter = new Point(pressCenter.X - d.X / tZoom, pressCenter.Y - d.Y / tZoom); tZoom = zoom; fitted = false; Go(true); }
                return;
            }
            SetHover(MiniRect().Contains(at) ? null : TileAt(at));
        }
        protected override void OnMouseUp(MouseButtonEventArgs e)
        {
            var at = e.GetPosition(this); bool click = press != null && !dragging && !mini && e.ChangedButton == MouseButton.Left;
            press = null; dragging = mini = false; Cursor = Cursors.Cross; ReleaseMouseCapture();
            if (click) ClickAt(at); e.Handled = true;
        }
        public void ClickAt(Point at) { var t = TileAt(at); Selected = t != null && Selected != null && t.Value.Equals(Selected.Value) ? null : t; Raise(TileChanged); InvalidateVisual(); }
        protected override void OnMouseLeave(MouseEventArgs e) { SetHover(null); }
        protected override void OnLostMouseCapture(MouseEventArgs e) { press = null; dragging = mini = false; Cursor = Cursors.Cross; }
        public void SetHover(P? p) { if (Nullable.Equals(p, hover)) return; hover = p; Raise(TileChanged); InvalidateVisual(); }
        protected override void OnGotKeyboardFocus(KeyboardFocusChangedEventArgs e) { InvalidateVisual(); }
        protected override void OnLostKeyboardFocus(KeyboardFocusChangedEventArgs e) { InvalidateVisual(); }
        protected override void OnKeyDown(KeyEventArgs e)
        {
            int dx = e.Key == Key.Left ? -1 : e.Key == Key.Right ? 1 : 0, dy = e.Key == Key.Up ? -1 : e.Key == Key.Down ? 1 : 0;
            if ((dx != 0 || dy != 0) && map != null)
            {
                if ((Keyboard.Modifiers & ModifierKeys.Shift) != 0) PanBy(-dx * 90, -dy * 90);
                else { var s = Selected ?? new P((int)tCenter.X - dx, (int)tCenter.Y - dy); Select(new P((int)Clamp(s.X + dx, 0, map.Width - 1), (int)Clamp(s.Y + dy, 0, map.Height - 1))); }
                e.Handled = true;
            }
            else base.OnKeyDown(e);
        }

        // ---- overview

        Rect MiniRect()
        {
            if (map == null) return Rect.Empty;
            var p = Plate; if (p.Width < 560 || map.Width * zoom <= p.Width + 1 && map.Height * zoom <= p.Height + 1) return Rect.Empty;
            double w = Math.Min(190, p.Width * .26), h = w * map.Height / map.Width; if (h > p.Height * .3) { h = p.Height * .3; w = h * map.Width / map.Height; }
            return new Rect(p.Right - w - 14, p.Y + 14, w, h);
        }
        void MiniGo(Point s) { var r = MiniRect(); if (r.IsEmpty) return; tCenter = new Point((s.X - r.X) / r.Width * map.Width, (s.Y - r.Y) / r.Height * map.Height); fitted = false; Go(false); }

        // ---- drawing

        FormattedText T(string s, Typeface f, double size, Brush b) { return new FormattedText(s, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, f, size, b, null, TextFormattingMode.Display, VisualTreeHelper.GetDpi(this).PixelsPerDip); }

        DrawingGroup Objects()
        {
            if (objects != null) return objects;
            var g = new DrawingGroup();
            using (var dc = g.Open())
            {
                var list = map.Entities.Where(e => (ShowPlans || e.Kind != "blueprint" && e.Kind != "digMarker") && (ShowDupes || e.Kind != "duplicant")).OrderBy(Sprites.Order).ToList();
                var names = DupeNames();
                if (layer != Layer.Materials) dc.PushOpacity(.82);
                foreach (var e in list) Sprites.Draw(dc, e, e.Kind == "duplicant" ? Math.Max(0, names.IndexOf(e.Id)) : 0, e.Kind == "duplicant" && Dead(e.Id));
                if (layer != Layer.Materials) dc.Pop();
            }
            g.Freeze(); return objects = g;
        }
        List<string> DupeNames() { return run.Dupes.Select(d => d.Name).Concat(map.Entities.Where(e => e.Kind == "duplicant").Select(e => e.Id)).Distinct().ToList(); }
        bool Dead(string name) { var d = run.Dupes.FirstOrDefault(k => k.Name == name); return d != null && d.Alive == false && (map.Final || d.DiedS <= map.SimS); }

        protected override void OnRender(DrawingContext dc)
        {
            var all = new Rect(0, 0, ActualWidth, ActualHeight); dc.DrawRectangle(Sprites.B(0x0B1213), null, all);
            if (map == null || terrain == null) return;
            var plate = Plate; var o = Origin; var world = new Rect(o.X, o.Y, map.Width * zoom, map.Height * zoom);
            dc.PushClip(new RectangleGeometry(plate));
            dc.DrawImage(terrain, world);
            dc.PushTransform(new MatrixTransform(zoom, 0, 0, zoom, o.X, o.Y)); dc.DrawDrawing(Objects()); dc.Pop();
            int x0 = Math.Max(0, (int)Math.Floor((plate.X - o.X) / zoom)), x1 = Math.Min(map.Width, (int)Math.Ceiling((plate.Right - o.X) / zoom));
            int y0 = Math.Max(0, (int)Math.Floor((plate.Y - o.Y) / zoom)), y1 = Math.Min(map.Height, (int)Math.Ceiling((plate.Bottom - o.Y) / zoom));
            if (ShowGrid && zoom >= 7)
            {
                Pen thin = Sprites.Line(0xFFFFFF, 1, .09), five = Sprites.Line(0xFFFFFF, 1, .22);
                for (int x = x0; x <= x1; x++) { double sx = Math.Round(o.X + x * zoom) + .5; dc.DrawLine(x % 5 == 0 ? five : thin, new Point(sx, Math.Max(plate.Y, world.Y)), new Point(sx, Math.Min(plate.Bottom, world.Bottom))); }
                for (int y = y0; y <= y1; y++) { double sy = Math.Round(o.Y + y * zoom) + .5; dc.DrawLine(y % 5 == 0 ? five : thin, new Point(Math.Max(plate.X, world.X), sy), new Point(Math.Min(plate.Right, world.Right), sy)); }
            }
            if (zoom >= 40 && layer != Layer.Materials) CellReadings(dc, o, x0, y0, x1, y1);
            DrawHighlight(dc, o);
            if (ShowLabels) { CotFlags(dc); if (ShowDupes && zoom >= 15) DupeNames(dc); }
            if (hover != null && (Selected == null || !hover.Value.Equals(Selected.Value))) dc.DrawRectangle(null, Sprites.Line(0xFFFFFF, 1.5, .8), Cell(o, hover.Value, 0));
            if (Selected != null)
            {
                var r = Cell(o, Selected.Value, 1.5); dc.DrawRectangle(null, Sprites.Line(0x0B1213, 5), r); dc.DrawRectangle(null, Sprites.Line(0xFFD84A, 2.5), r);
            }
            dc.Pop();
            DrawMini(dc, plate, o); Rulers(dc, plate, o, x0, y0, x1, y1);
            if (IsKeyboardFocused) dc.DrawRectangle(null, Sprites.Line(0xFFD84A, 2), new Rect(1, 1, Math.Max(0, ActualWidth - 2), Math.Max(0, ActualHeight - 2)));
        }

        Rect Cell(Point o, P p, double grow) { return new Rect(o.X + p.X * zoom - grow, o.Y + p.Y * zoom - grow, zoom + 2 * grow, zoom + 2 * grow); }

        void CellReadings(DrawingContext dc, Point o, int x0, int y0, int x1, int y1)
        {
            for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++)
                {
                    var c = map.At(x, y); if (c == null || layer == Layer.Gas && c.Solid) continue;
                    string s = layer == Layer.Gas ? (c.MassKg == null ? "" : Fmt.Mass(c.MassKg.Value)) : c.TemperatureC == null ? "" : Fmt.N(c.TemperatureC.Value, 1) + "°";
                    var t = T(s, Digits, Math.Min(13, zoom * .24), Sprites.B(0xFFFFFF, .92));
                    var at = new Point(o.X + (x + .5) * zoom - t.Width / 2, o.Y + (y + .5) * zoom - t.Height / 2);
                    dc.DrawRoundedRectangle(Sprites.B(0x0B1213, .5), null, new Rect(at.X - 2, at.Y, t.Width + 4, t.Height), 2, 2); dc.DrawText(t, at);
                }
        }

        void DrawHighlight(DrawingContext dc, Point o)
        {
            if (Highlight.Count == 0) return;
            var g = Geometry.Empty; foreach (var c in Highlight) g = Geometry.Combine(g, new RectangleGeometry(Cell(o, c, .5)), GeometryCombineMode.Union, null);
            dc.DrawGeometry(Sprites.B(0xFFD84A, .13), Sprites.Line(0x0B1213, 5, .8), g); dc.DrawGeometry(null, Sprites.Line(0xFFD84A, 2), g);
        }

        void CotFlags(DrawingContext dc)
        {
            foreach (var cot in run.Check.Cots.Where(c => c.Cells.Count > 0))
            {
                var here = map.EntitiesAt(cot.Cells[0].X, cot.Cells[0].Y).FirstOrDefault(e => e.Id == run.CotId);
                bool plan = here != null && here.Kind == "blueprint"; if (here == null && !map.Final || plan && !ShowPlans) continue;
                int left = cot.Cells.Min(c => c.X), top = cot.Cells.Min(c => c.Y), w = here == null ? 1 : here.Width;
                var at = ToScreen(left + w / 2.0, top);
                bool full = zoom >= 26; string word = here == null ? "not visible" : plan ? "blueprint" : "finished";
                var num = T(cot.Number.ToString(), Digits, 13, Sprites.B(here == null ? 0x2B2410 : plan ? 0x062338 : 0x062B28)); var label = T(word, Text, 11.5, Sprites.B(0xFFFFFF));
                int color = here == null ? 0xE9C46A : plan ? 0x6FC3FF : 0x5FD8C4;
                double bw = 20 + (full ? label.Width + 11 : 0), bx = Math.Round(at.X - bw / 2), by = Math.Round(at.Y - 29);
                dc.DrawLine(Sprites.Line(color, 2), new Point(at.X, by + 18), new Point(at.X, at.Y + zoom * .45));
                dc.DrawRoundedRectangle(Sprites.B(0x0B1213, .92), Sprites.Line(color, 1.5), new Rect(bx, by, bw, 20), 4, 4);
                dc.DrawRoundedRectangle(Sprites.B(color), null, new Rect(bx, by, 20, 20), 4, 4); dc.DrawText(num, new Point(bx + 10 - num.Width / 2, by + 10 - num.Height / 2));
                if (full) dc.DrawText(label, new Point(bx + 25, by + 10 - label.Height / 2));
            }
        }

        void DupeNames(DrawingContext dc)
        {
            foreach (var e in map.Entities.Where(k => k.Kind == "duplicant"))
            {
                var at = ToScreen(e.Cells[0].X + .5, e.Cells[0].Y + 1); var t = T(e.Id + (Dead(e.Id) ? " (dead)" : ""), Text, 11.5, Sprites.B(0xFFFFFF));
                var r = new Rect(Math.Round(at.X - t.Width / 2 - 5), Math.Round(at.Y + 3), t.Width + 10, t.Height + 1);
                dc.DrawRoundedRectangle(Sprites.B(0x0B1213, .82), null, r, 3, 3); dc.DrawText(t, new Point(r.X + 5, r.Y));
            }
        }

        void DrawMini(DrawingContext dc, Rect plate, Point o)
        {
            var r = MiniRect(); if (r.IsEmpty) return;
            var frame = r; frame.Inflate(4, 4); dc.DrawRoundedRectangle(Sprites.B(0x0B1213, .95), Sprites.Line(0x4B6366, 1), frame, 3, 3); dc.DrawImage(terrain, r);
            foreach (var cot in run.Check.Cots.Where(c => c.Cells.Count > 0)) { var c = cot.Cells[0]; var here = map.EntitiesAt(c.X, c.Y).FirstOrDefault(e => e.Id == run.CotId); if (here == null && !map.Final) continue; dc.DrawRectangle(Sprites.B(here == null ? 0xE9C46A : here.Kind == "blueprint" ? 0x6FC3FF : 0x5FD8C4), null, new Rect(r.X + r.Width * c.X / map.Width - 1, r.Y + r.Height * c.Y / map.Height - 1, 7, 6)); }
            var view = new Rect(r.X + (plate.X - o.X) / zoom / map.Width * r.Width, r.Y + (plate.Y - o.Y) / zoom / map.Height * r.Height, plate.Width / zoom / map.Width * r.Width, plate.Height / zoom / map.Height * r.Height);
            view.Intersect(r); if (!view.IsEmpty) dc.DrawRectangle(null, Sprites.Line(0xFFD84A, 1.5), view);
        }

        void Rulers(DrawingContext dc, Rect plate, Point o, int x0, int y0, int x1, int y1)
        {
            dc.DrawRectangle(Sprites.B(0x1A2627), null, new Rect(0, 0, ActualWidth, Ruler)); dc.DrawRectangle(Sprites.B(0x1A2627), null, new Rect(0, 0, Ruler, ActualHeight));
            int step = zoom >= 26 ? 1 : zoom >= 9 ? 5 : 10; var mark = Selected ?? hover;
            for (int x = x0; x < x1; x++)
            {
                double sx = o.X + (x + .5) * zoom; bool hot = mark != null && mark.Value.X == x; if (sx < Ruler || !hot && x % step != 0) continue;
                if (!hot && mark != null && Math.Abs(mark.Value.X - x) * zoom < 20) continue;
                var t = T(x.ToString(), Digits, 11, Sprites.B(hot ? 0x0B1213 : 0xA9BDBC)); if (hot) dc.DrawRoundedRectangle(Sprites.B(0xFFD84A), null, new Rect(sx - t.Width / 2 - 3, 3, t.Width + 6, 16), 2, 2); dc.DrawText(t, new Point(sx - t.Width / 2, 11 - t.Height / 2));
            }
            for (int y = y0; y < y1; y++)
            {
                double sy = o.Y + (y + .5) * zoom; bool hot = mark != null && mark.Value.Y == y; if (sy < Ruler || !hot && y % step != 0) continue;
                if (!hot && mark != null && Math.Abs(mark.Value.Y - y) * zoom < 16) continue;
                var t = T(y.ToString(), Digits, 11, Sprites.B(hot ? 0x0B1213 : 0xA9BDBC)); if (hot) dc.DrawRoundedRectangle(Sprites.B(0xFFD84A), null, new Rect(2, sy - 8, 18, 16), 2, 2); dc.DrawText(t, new Point(11 - t.Width / 2, sy - t.Height / 2));
            }
        }
    }
}
