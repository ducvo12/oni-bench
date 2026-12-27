using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace OniBench
{
    /// <summary>Simulated time from left to right: speed of each advance, actions by outcome and the recorded maps.</summary>
    public sealed class Timeline : FrameworkElement
    {
        const double Gutter = 62, BandH = 18, SpeedTop = 25, SpeedH = 34, ActTop = 68, Step = 11;
        static readonly Typeface Text = new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);
        static readonly Typeface Semi = new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
        static readonly Typeface Digits = new Typeface(new FontFamily("Bahnschrift"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);
        Run run; double t0, t1; Point? mouse; bool down;
        public int MapIndex { get; private set; }
        public RunAction SelectedAction { get; private set; }
        public event Action<int> MapPicked; public event Action<RunAction> ActionPicked;

        public Timeline() { Height = 146; ClipToBounds = true; Cursor = Cursors.Hand; System.Windows.Automation.AutomationProperties.SetName(this, "Run timeline"); }

        public void Show(Run r, int mapIndex, RunAction a)
        {
            run = r; MapIndex = mapIndex; SelectedAction = a;
            t0 = r.StartS ?? 0; t1 = Math.Max(r.EndS ?? 0, r.NightS + 30); if (r.Advances.Count > 0) t1 = Math.Max(t1, r.Advances.Max(k => k.EndS)); if (t1 <= t0) t1 = t0 + 1;
            InvalidateVisual();
        }
        double X(double t) { return Gutter + (t - t0) / (t1 - t0) * Math.Max(1, ActualWidth - Gutter - 16); }
        double TimeAt(double x) { return t0 + (x - Gutter) / Math.Max(1, ActualWidth - Gutter - 16) * (t1 - t0); }
        double AxisY { get { return ActualHeight - 22; } }

        IEnumerable<KeyValuePair<RunAction, Point>> Marks()
        {
            foreach (var g in run.Actions.Where(a => a.SimS != null && a.Tool != "advance_time").GroupBy(a => a.SimS.Value))
            {
                int i = 0; int rows = Math.Max(1, (int)((AxisY - 8 - ActTop) / Step));
                foreach (var a in g) { yield return new KeyValuePair<RunAction, Point>(a, new Point(X(g.Key) + 7 + i / rows * 13, ActTop + 5 + i % rows * Step)); i++; }
            }
        }
        RunAction Near(Point p)
        {
            var best = Marks().Select(m => new { m.Key, D = (m.Value - p).Length }).OrderBy(m => m.D).FirstOrDefault();
            return best != null && best.D < 9 ? best.Key : null;
        }
        /// <summary>The last recorded map at or before a moment. Between maps nothing was observed, so nothing is interpolated.</summary>
        public int MapAt(double t)
        {
            int best = 0; for (int i = 0; i < run.Maps.Count; i++) if (run.Maps[i].SimS != null && run.Maps[i].SimS <= t + 1) best = i; return best;
        }

        protected override HitTestResult HitTestCore(PointHitTestParameters p) { return new PointHitTestResult(this, p.HitPoint); }
        protected override void OnMouseDown(MouseButtonEventArgs e) { Click(e.GetPosition(this)); if (Near(e.GetPosition(this)) == null) { down = true; CaptureMouse(); } e.Handled = true; }
        protected override void OnMouseUp(MouseButtonEventArgs e) { down = false; ReleaseMouseCapture(); }
        protected override void OnLostMouseCapture(MouseEventArgs e) { down = false; }
        protected override void OnMouseMove(MouseEventArgs e) { mouse = e.GetPosition(this); if (down) Scrub(mouse.Value.X); InvalidateVisual(); }
        protected override void OnMouseLeave(MouseEventArgs e) { mouse = null; InvalidateVisual(); }
        public void Click(Point p) { if (run == null) return; var a = Near(p); if (a != null) { if (ActionPicked != null) ActionPicked(a); } else Scrub(p.X); }
        void Scrub(double x) { if (run == null || x < Gutter - 6 || run.Maps.Count < 2) return; int i = MapAt(TimeAt(x)); if (i != MapIndex && MapPicked != null) MapPicked(i); }

        FormattedText T(string s, Typeface f, double size, int rgb) { return new FormattedText(s, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, f, size, Sprites.B(rgb), null, TextFormattingMode.Display, VisualTreeHelper.GetDpi(this).PixelsPerDip); }

        protected override void OnRender(DrawingContext dc)
        {
            double w = ActualWidth, h = ActualHeight; dc.DrawRectangle(Brushes.Transparent, null, new Rect(0, 0, w, h)); if (run == null || w < Gutter + 60) return;
            if (run.MapOnly || run.StartS == null && run.Actions.Count == 0) { dc.DrawText(T("No timeline. This file holds a single map.", Text, 13, 0x51605C), new Point(0, 12)); return; }
            double right = w - 16, axis = AxisY, nx = X(run.NightS);
            // Day and night
            dc.DrawRectangle(Sprites.B(0xF3E2B0), null, new Rect(Gutter, 0, Math.Max(0, Math.Min(nx, right) - Gutter), BandH));
            if (nx < right) { dc.DrawRectangle(Sprites.B(0x343A78), null, new Rect(nx, 0, right - nx, BandH)); dc.DrawRectangle(Sprites.B(0x343A78, .08), null, new Rect(nx, BandH, right - nx, axis - BandH)); }
            var day = T("Day", Semi, 11.5, 0x574413); dc.DrawText(day, new Point(Gutter + 6, 1)); var night = T("Night", Semi, 11.5, 0xFFFFFF); if (right - nx > night.Width + 10) dc.DrawText(night, new Point(nx + 6, 1));
            dc.DrawText(T("Speed", Text, 12, 0x51605C), new Point(0, SpeedTop + SpeedH / 2 - 8)); dc.DrawText(T("Actions", Text, 12, 0x51605C), new Point(0, (ActTop + axis) / 2 - 12)); dc.DrawText(T("Maps", Text, 12, 0x51605C), new Point(0, axis - 8));
            // Speed
            double top = Math.Max(1, run.Advances.Select(a => Math.Max(a.TargetX ?? 0, a.ActualX ?? 0)).DefaultIfEmpty(3).Max());
            dc.DrawLine(Sprites.Line(0xA9B5B1, 1), new Point(Gutter, SpeedTop + SpeedH + .5), new Point(right, SpeedTop + SpeedH + .5));
            foreach (var a in run.Advances)
            {
                double x = X(a.StartS) + 1, x2 = X(a.EndS) - 1; if (x2 <= x) continue;
                if (a.ActualX != null)
                {
                    double bh = Math.Max(2, a.ActualX.Value / top * SpeedH); bool slow = a.TargetX != null && a.ActualX < a.TargetX * .8;
                    dc.DrawRectangle(Sprites.B(slow ? 0xD9A441 : 0x9DB4B0), null, new Rect(x, SpeedTop + SpeedH - bh, x2 - x, bh));
                    var s = T(Fmt.N(a.ActualX.Value, 2) + "×", Digits, 11.5, 0x16211F); if (x2 - x > s.Width + 6) dc.DrawText(s, new Point(x + 4, bh > 14 ? SpeedTop + SpeedH - bh + (bh - s.Height) / 2 : SpeedTop + SpeedH - bh - s.Height - 1));
                }
                else dc.DrawRectangle(null, Sprites.Line(0x8A9894, 1, 1, new[] { 3.0, 3.0 }), new Rect(x, SpeedTop + 4, x2 - x, SpeedH - 4));
                if (a.TargetX != null) { double ty = Math.Round(SpeedTop + SpeedH - a.TargetX.Value / top * SpeedH) + .5; dc.DrawLine(Sprites.Line(0x16211F, 1.4), new Point(x, ty), new Point(x2, ty)); }
            }
            // Axis
            dc.DrawLine(Sprites.Line(0x7B8A86, 1), new Point(Gutter, axis + .5), new Point(right, axis + .5));
            double step = (right - Gutter) / ((t1 - t0) / 50) > 44 ? 50 : 100;
            for (double t = Math.Ceiling(t0 / step) * step; t <= t1; t += step)
            {
                double x = X(t); var s = T(Fmt.N(t, 0) + " s", Digits, 11.5, 0x51605C); dc.DrawLine(Sprites.Line(0x7B8A86, 1), new Point(x, axis), new Point(x, axis + 4));
                if (Math.Abs(x - nx) > 30 && x + s.Width / 2 < w) dc.DrawText(s, new Point(x - s.Width / 2, axis + 6));
            }
            if (nx < right) { dc.DrawLine(Sprites.Line(0x343A78, 2), new Point(nx, 0), new Point(nx, axis)); var s = T(Fmt.N(run.NightS, 0) + " s", Digits, 11.5, 0x343A78); dc.DrawText(s, new Point(nx - s.Width / 2, axis + 6)); }
            // Playhead
            var shown = run.Maps[Math.Min(MapIndex, run.Maps.Count - 1)].SimS; double px = shown == null ? -1 : X(shown.Value);
            if (shown != null) { dc.DrawLine(Sprites.Line(0x16211F, 1.5), new Point(px, BandH), new Point(px, axis)); }
            // Maps
            for (int i = 0; i < run.Maps.Count; i++) if (run.Maps[i].SimS != null)
                {
                    double x = X(run.Maps[i].SimS.Value); bool on = i == MapIndex; var r = new Rect(x - (on ? 5.5 : 4), axis - (on ? 5.5 : 4), on ? 11 : 8, on ? 11 : 8);
                    dc.DrawRectangle(Sprites.B(on ? 0x16211F : 0xF3F5F3), Sprites.Line(0x16211F, 1.5), r);
                }
            // Actions
            foreach (var m in Marks()) { bool on = m.Key == SelectedAction; if (on) dc.DrawEllipse(Sprites.B(0xFFD84A), Sprites.Line(0x16211F, 1.5), m.Value, 8, 8); Mark(dc, m.Key.Outcome, m.Value, on ? 1.15 : 1); }
            if (mouse != null) Tip(dc, mouse.Value);
        }

        public static int Tint(string o) { switch (o) { case "completed": return 0x0B7F78; case "planned": case "in_progress": return 0x1668B0; case "skipped": case "error": return 0xB8321F; case "unconfirmed": case "unverified": return 0x85600B; default: return 0x66746F; } }

        /// <summary>Shape carries the outcome as well as colour.</summary>
        public static void Mark(DrawingContext dc, string o, Point p, double k)
        {
            var fill = Sprites.B(Tint(o)); var pen = Sprites.Line(Tint(o), 1.8);
            switch (o)
            {
                case "completed": dc.DrawEllipse(fill, null, p, 4 * k, 4 * k); break;
                case "planned": dc.DrawRectangle(Sprites.B(0xF3F5F3), pen, new Rect(p.X - 3.4 * k, p.Y - 3.4 * k, 6.8 * k, 6.8 * k)); break;
                case "in_progress": dc.DrawRectangle(Sprites.B(0xF3F5F3), pen, new Rect(p.X - 3.4 * k, p.Y - 3.4 * k, 6.8 * k, 6.8 * k)); dc.DrawRectangle(fill, null, new Rect(p.X - 3.4 * k, p.Y, 6.8 * k, 3.4 * k)); break;
                case "skipped": case "error": dc.DrawLine(pen, new Point(p.X - 3 * k, p.Y - 3 * k), new Point(p.X + 3 * k, p.Y + 3 * k)); dc.DrawLine(pen, new Point(p.X + 3 * k, p.Y - 3 * k), new Point(p.X - 3 * k, p.Y + 3 * k)); break;
                case "unconfirmed":
                case "unverified":
                    var g = new StreamGeometry(); using (var c = g.Open()) { c.BeginFigure(new Point(p.X, p.Y - 4.6 * k), true, true); c.LineTo(new Point(p.X + 4.6 * k, p.Y), true, true); c.LineTo(new Point(p.X, p.Y + 4.6 * k), true, true); c.LineTo(new Point(p.X - 4.6 * k, p.Y), true, true); }
                    g.Freeze(); dc.DrawGeometry(fill, null, g); break;
                case "cancelled": dc.DrawLine(pen, new Point(p.X - 3.4 * k, p.Y), new Point(p.X + 3.4 * k, p.Y)); break;
                default: dc.DrawEllipse(fill, null, p, 2 * k, 2 * k); break;
            }
        }

        void Tip(DrawingContext dc, Point p)
        {
            var a = Near(p); string s = null; var adv = run.Advances.FirstOrDefault(k => X(k.StartS) <= p.X && X(k.EndS) > p.X);
            if (a != null) s = a.TimeText + "   " + a.Title + "   " + a.OutcomeText.ToLowerInvariant();
            else if (adv != null && p.Y < ActTop - 4) s = Fmt.N(adv.StartS, 0) + " to " + Fmt.N(adv.EndS, 0) + " s   " + (adv.ActualX == null ? "speed not recorded" : "ran at " + Fmt.N(adv.ActualX.Value, 2) + "×") + (adv.TargetX == null ? "" : ", asked for " + Fmt.N(adv.TargetX.Value, 0) + "×");
            else if (p.X >= Gutter - 6 && run.Maps.Count > 1) { var m = run.Maps[MapAt(TimeAt(p.X))]; if (m.SimS != null) s = (m.Final ? "Final map, " : "Map recorded at ") + Fmt.N(m.SimS.Value, 0) + " s"; }
            if (s == null) return;
            var t = T(s, Text, 12, 0xFFFFFF); double x = Math.Max(0, Math.Min(ActualWidth - t.Width - 14, p.X + 12)), y = Math.Min(ActualHeight - t.Height - 8, p.Y + 14);
            if (y < p.Y + 6) y = p.Y - t.Height - 14;
            dc.DrawRoundedRectangle(Sprites.B(0x16211F, .96), null, new Rect(x, y, t.Width + 14, t.Height + 6), 3, 3); dc.DrawText(t, new Point(x + 7, y + 3));
        }
    }

    /// <summary>The same outcome mark, used in the action list.</summary>
    public sealed class OutcomeMark : FrameworkElement
    {
        public static readonly DependencyProperty OutcomeProperty = DependencyProperty.Register("Outcome", typeof(string), typeof(OutcomeMark), new FrameworkPropertyMetadata(null, FrameworkPropertyMetadataOptions.AffectsRender));
        public string Outcome { get { return (string)GetValue(OutcomeProperty); } set { SetValue(OutcomeProperty, value); } }
        public OutcomeMark() { Width = 14; Height = 14; }
        protected override void OnRender(DrawingContext dc) { Timeline.Mark(dc, Outcome, new Point(7, 7), 1.15); }
    }
}
