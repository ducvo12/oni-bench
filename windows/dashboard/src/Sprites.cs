using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Media;

namespace OniBench
{
    /// <summary>Original vector artwork for objects, drawn in cell units with the origin at the top left of the map.</summary>
    public static class Sprites
    {
        static readonly Dictionary<int, Brush> brushes = new Dictionary<int, Brush>();
        public static Brush B(int rgb, double a = 1)
        {
            int key = rgb | (int)(a * 255) << 24; Brush b;
            if (brushes.TryGetValue(key, out b)) return b;
            b = new SolidColorBrush(Color.FromArgb((byte)(a * 255), (byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb)); b.Freeze();
            return brushes[key] = b;
        }
        public static Pen Line(int rgb, double w, double a = 1, double[] dash = null)
        {
            var p = new Pen(B(rgb, a), w) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round, LineJoin = PenLineJoin.Round };
            if (dash != null) { p.DashStyle = new DashStyle(dash, 0); p.DashCap = PenLineCap.Flat; p.StartLineCap = p.EndLineCap = PenLineCap.Flat; }
            p.Freeze(); return p;
        }
        static readonly Pen Ink = Line(0x10191A, .07), Plan = Line(0x6FC3FF, .07, 1, new[] { 2.4, 1.6 }), PlanThin = Line(0x6FC3FF, .045, .85);
        static readonly int[] Suits = { 0xE2A33A, 0x4FA7A0, 0xC9624C, 0x7C83C9, 0x88A84C }, Hair = { 0x6B3F2A, 0x2E2A33, 0xD98A3D, 0x8C4A5E, 0xD8C070 };
        static readonly HashSet<string> Utility = new HashSet<string> { "GasConduit", "LiquidConduit", "InsulatedGasConduit", "InsulatedLiquidConduit", "GasConduitRadiant", "LiquidConduitRadiant", "Wire", "HighWattageWire", "WireRefined", "LogicWire", "SolidConduit", "TravelTube" };

        static Brush hatch;
        static Brush Hatch
        {
            get
            {
                if (hatch != null) return hatch;
                var g = new DrawingGroup();
                using (var dc = g.Open()) { dc.DrawRectangle(B(0x2F8FD6, .2), null, new Rect(0, 0, .25, .25)); dc.DrawLine(Line(0x6FC3FF, .03, .6), new Point(0, .25), new Point(.25, 0)); }
                hatch = new DrawingBrush(g) { TileMode = TileMode.Tile, Viewport = new Rect(0, 0, .25, .25), ViewportUnits = BrushMappingMode.Absolute, Viewbox = new Rect(0, 0, .25, .25), ViewboxUnits = BrushMappingMode.Absolute };
                hatch.Freeze(); return hatch;
            }
        }

        public static bool IsUtility(string id) { return Utility.Contains(id); }

        /// <summary>Back to front: walls, wires and pipes, buildings, plans, loose items, creatures, duplicants.</summary>
        public static int Order(Entity e)
        {
            switch (e.Kind)
            {
                case "building": return e.Id == "ExteriorWall" ? 0 : Utility.Contains(e.Id) ? 1 : e.Id == "Tile" ? 2 : e.Id == "Ladder" ? 3 : 4;
                case "blueprint": return 5; case "digMarker": return 6; case "resource": case "egg": return 7; case "plant": case "critter": return 8; case "duplicant": return 9; default: return 4;
            }
        }

        public static void Draw(DrawingContext dc, Entity e, int index, bool dead)
        {
            double x = e.Left, y = e.Top, w = e.Width, h = e.Height;
            switch (e.Kind)
            {
                case "building": Building(dc, e.Id, x, y, w, h); break;
                case "blueprint": Blueprint(dc, e.Id, x, y, w, h); break;
                case "digMarker": Dig(dc, x, y); break;
                case "resource": Pile(dc, e.Id, x, y); break;
                case "duplicant": Dupe(dc, e.Cells.Count > 1 || e.Cells.Count == 1 ? e.Cells[0] : new P(), index, dead); break;
                case "egg": dc.DrawEllipse(B(0xEADFC8), Ink, new Point(x + .5, y + .72), .17, .23); break;
                case "critter":
                    dc.DrawEllipse(B(0xB08BC4), Ink, new Point(x + .5, y + .66), .4, .3);
                    dc.DrawEllipse(B(0x10191A), null, new Point(x + .68, y + .6), .05, .05); break;
                case "plant":
                    dc.DrawLine(Line(0x6FA352, .1), new Point(x + w / 2, y + h), new Point(x + w / 2, y + .3));
                    dc.DrawEllipse(B(0x86BD62), Ink, new Point(x + w / 2, y + Math.Min(.4, h / 2)), .3, .26); break;
                default: Box(dc, x, y, w, h, 0x6F7D7F, 0xA3B0B0); break;
            }
        }

        static void Building(DrawingContext dc, string id, double x, double y, double w, double h)
        {
            switch (id)
            {
                case "Bed": Cot(dc, x, y, false); return;
                case "Ladder": Ladder(dc, x, y, Line(0xE0B46E, .13), Line(0x3A2C1A, .2)); return;
                case "Tile":
                    dc.DrawRectangle(B(0xB9A78C), null, new Rect(x, y, 1, 1));
                    dc.DrawRectangle(B(0xE6D7BC), null, new Rect(x, y, 1, .12)); dc.DrawRectangle(B(0x8C7B62), null, new Rect(x, y + .88, 1, .12));
                    dc.DrawRectangle(null, Line(0x3A3127, .06), new Rect(x + .03, y + .03, .94, .94));
                    foreach (var p in new[] { new Point(.2, .28), new Point(.8, .28), new Point(.2, .74), new Point(.8, .74) }) dc.DrawEllipse(B(0x5F523F), null, new Point(x + p.X, y + p.Y), .055, .055);
                    return;
                case "Headquarters": Pod(dc, x, y); return;
                case "Outhouse":
                    dc.DrawRoundedRectangle(B(0x8A6A46), Ink, new Rect(x + .12, y + .35, 1.76, 2.65), .1, .1);
                    dc.DrawRectangle(B(0x6B4F32), null, new Rect(x + .42, y + .8, 1.16, 2.2));
                    dc.DrawRectangle(B(0xA5825A), null, new Rect(x + .5, y + .88, 1, 2.04));
                    dc.DrawEllipse(B(0x2C2116), null, new Point(x + 1, y + 1.4), .2, .2); dc.DrawEllipse(B(0xA5825A), null, new Point(x + 1.09, y + 1.34), .17, .17);
                    dc.DrawGeometry(B(0x5D7C7A), Ink, Poly(x, y, 0, .42, .3, .05, 1.7, .05, 2, .42)); return;
                case "RationBox":
                    dc.DrawRoundedRectangle(B(0x5C8F8C), Ink, new Rect(x + .1, y + .5, 1.8, 1.5), .16, .16);
                    dc.DrawRectangle(B(0x3F6B69), null, new Rect(x + .1, y + 1.05, 1.8, .13)); dc.DrawRoundedRectangle(B(0xE8D9A8), null, new Rect(x + .8, y + .95, .4, .34), .05, .05); return;
                case "StorageLocker":
                    dc.DrawRoundedRectangle(B(0x8C9AA0), Ink, new Rect(x + .08, y + .1, .84, 1.9), .1, .1); dc.DrawLine(Line(0x4F5B60, .06), new Point(x + .2, y + 1), new Point(x + .8, y + 1)); return;
                case "ExteriorWall": dc.DrawRectangle(B(0x7F8C8A, .3), null, new Rect(x, y, 1, 1)); return;
            }
            if (Utility.Contains(id))
            {
                int c = id.Contains("Gas") ? 0xD9D4C6 : id.Contains("Liquid") ? 0x7FB6DC : id.Contains("Logic") ? 0x7ECB8E : id == "SolidConduit" ? 0xC79B62 : 0xE0A24C;
                dc.DrawRectangle(B(c, .5), null, new Rect(x + .36, y + .36, .28, .28)); return;
            }
            Box(dc, x, y, w, h, 0x5F7C80, 0x9DBBBC);
        }

        static void Box(DrawingContext dc, double x, double y, double w, double h, int body, int top)
        {
            dc.DrawRoundedRectangle(B(body), Ink, new Rect(x + .07, y + .07, w - .14, h - .1), .13, .13);
            dc.DrawRoundedRectangle(B(top, .75), null, new Rect(x + .16, y + .15, w - .32, .14), .06, .06);
        }

        static Geometry Poly(double ox, double oy, params double[] v)
        {
            var g = new StreamGeometry();
            using (var c = g.Open()) { c.BeginFigure(new Point(ox + v[0], oy + v[1]), true, true); for (int i = 2; i < v.Length; i += 2) c.LineTo(new Point(ox + v[i], oy + v[i + 1]), true, true); }
            g.Freeze(); return g;
        }

        static void Ladder(DrawingContext dc, double x, double y, Pen p, Pen back)
        {
            foreach (var pen in new[] { back, p })
            {
                if (pen == null) continue;
                dc.DrawLine(pen, new Point(x + .22, y), new Point(x + .22, y + 1)); dc.DrawLine(pen, new Point(x + .78, y), new Point(x + .78, y + 1));
                for (double r = .2; r < 1; r += .33) dc.DrawLine(pen, new Point(x + .22, y + r), new Point(x + .78, y + r));
            }
        }

        static void Cot(DrawingContext dc, double x, double y, bool plan)
        {
            Geometry blanket = Poly(x, y, .72, 1.02, 1.86, 1.02, 1.86, 1.5, .72, 1.5);
            if (plan)
            {
                dc.DrawLine(PlanThin, new Point(x + .16, y + .62), new Point(x + .16, y + 1.9)); dc.DrawLine(PlanThin, new Point(x + 1.84, y + .95), new Point(x + 1.84, y + 1.9));
                dc.DrawRoundedRectangle(null, PlanThin, new Rect(x + .16, y + 1.05, 1.68, .5), .12, .12);
                dc.DrawRoundedRectangle(null, PlanThin, new Rect(x + .24, y + .84, .46, .24), .1, .1); return;
            }
            dc.DrawRoundedRectangle(B(0x000000, .3), null, new Rect(x + .1, y + 1.88, 1.8, .12), .06, .06);
            dc.DrawRoundedRectangle(B(0xA8703C), Ink, new Rect(x + .04, y + .5, .2, 1.46), .08, .08);
            dc.DrawRoundedRectangle(B(0xA8703C), Ink, new Rect(x + 1.76, y + .82, .2, 1.14), .08, .08);
            dc.DrawRoundedRectangle(B(0xF1E6CF), Ink, new Rect(x + .2, y + 1.04, 1.6, .46), .14, .14);
            dc.DrawGeometry(B(0xD9573F), Ink, blanket);
            dc.DrawRectangle(B(0xF3C25B), null, new Rect(x + .84, y + 1.06, .12, .4)); dc.DrawRectangle(B(0xB8432E), null, new Rect(x + .76, y + 1.38, 1.06, .1));
            dc.DrawRoundedRectangle(B(0xFFFFFF), Ink, new Rect(x + .26, y + .82, .46, .28), .12, .12);
            dc.DrawRectangle(B(0x8A5829), Ink, new Rect(x + .2, y + 1.5, 1.6, .15));
        }

        static void Pod(DrawingContext dc, double x, double y)
        {
            dc.DrawGeometry(B(0x6D7F86), Ink, Poly(x, y, .2, 4, .55, 3.1, 3.45, 3.1, 3.8, 4));
            dc.DrawRoundedRectangle(B(0x93A7AD), Ink, new Rect(x + .5, y + .25, 3, 2.95), .9, .9);
            dc.DrawRoundedRectangle(B(0x17363D), Ink, new Rect(x + .95, y + .62, 2.1, 1.85), .55, .55);
            dc.DrawEllipse(B(0x58D7DB, .3), null, new Point(x + 2, y + 1.55), .8, .7); dc.DrawEllipse(B(0x9BF4EE, .75), null, new Point(x + 2, y + 1.55), .36, .36);
            dc.DrawEllipse(null, Line(0xD9FFFB, .06), new Point(x + 2, y + 1.55), .56, .56);
            dc.DrawRectangle(B(0xF0B541), null, new Rect(x + 1.1, y + 2.72, 1.8, .16));
            for (int i = 0; i < 3; i++) dc.DrawEllipse(B(i == 1 ? 0xF0B541 : 0xDDE7E8), null, new Point(x + 1.5 + i * .5, y + 3.55), .11, .11);
            dc.DrawLine(Line(0x93A7AD, .12), new Point(x + 2, y + .25), new Point(x + 2, y + .02)); dc.DrawEllipse(B(0xF2694F), null, new Point(x + 2, y + .08), .1, .1);
        }

        static void Dupe(DrawingContext dc, P foot, int i, bool dead)
        {
            double x = foot.X + .5, y = foot.Y + 1; int suit = dead ? 0x7F8789 : Suits[i % Suits.Length], hair = dead ? 0x565C5E : Hair[i % Hair.Length], skin = dead ? 0xB9BDBC : i % 3 == 1 ? 0xB67B55 : i % 3 == 2 ? 0xE9B48C : 0xF3CBA6;
            dc.DrawEllipse(B(0x000000, .35), null, new Point(x, y - .03), .36, .08);
            dc.DrawLine(Line(0x10191A, .25), new Point(x - .12, y - .3), new Point(x - .13, y - .1)); dc.DrawLine(Line(0x10191A, .25), new Point(x + .12, y - .3), new Point(x + .13, y - .1));
            dc.DrawLine(Line(0x3C4A55, .16), new Point(x - .12, y - .3), new Point(x - .13, y - .1)); dc.DrawLine(Line(0x3C4A55, .16), new Point(x + .12, y - .3), new Point(x + .13, y - .1));
            dc.DrawLine(Line(0x10191A, .2), new Point(x - .2, y - .72), new Point(x - .33, y - .42)); dc.DrawLine(Line(0x10191A, .2), new Point(x + .2, y - .72), new Point(x + .33, y - .42));
            dc.DrawLine(Line(skin, .12), new Point(x - .2, y - .72), new Point(x - .33, y - .42)); dc.DrawLine(Line(skin, .12), new Point(x + .2, y - .72), new Point(x + .33, y - .42));
            dc.DrawRoundedRectangle(B(suit), Ink, new Rect(x - .24, y - .84, .48, .58), .15, .15); dc.DrawRectangle(B(0xFFFFFF, .35), null, new Rect(x - .06, y - .8, .12, .48));
            dc.DrawEllipse(B(skin), Ink, new Point(x, y - 1.2), .42, .4);
            var top = new StreamGeometry();
            using (var c = top.Open())
            {
                c.BeginFigure(new Point(x - .45, y - 1.16), true, true);
                if (i % 3 == 0) { c.BezierTo(new Point(x - .5, y - 1.75), new Point(x + .5, y - 1.8), new Point(x + .45, y - 1.16), true, true); c.BezierTo(new Point(x + .25, y - 1.42), new Point(x - .1, y - 1.45), new Point(x - .45, y - 1.16), true, true); }
                else if (i % 3 == 1) { c.LineTo(new Point(x - .42, y - 1.62), true, true); c.LineTo(new Point(x - .14, y - 1.56), true, true); c.LineTo(new Point(x + .02, y - 1.76), true, true); c.LineTo(new Point(x + .2, y - 1.56), true, true); c.LineTo(new Point(x + .44, y - 1.6), true, true); c.LineTo(new Point(x + .44, y - 1.18), true, true); c.LineTo(new Point(x, y - 1.4), true, true); }
                else { c.BezierTo(new Point(x - .55, y - 1.7), new Point(x + .5, y - 1.78), new Point(x + .47, y - 1.2), true, true); c.BezierTo(new Point(x + .5, y - .95), new Point(x + .4, y - .85), new Point(x + .36, y - .9), true, true); c.BezierTo(new Point(x + .34, y - 1.3), new Point(x - .1, y - 1.4), new Point(x - .45, y - 1.16), true, true); }
            }
            top.Freeze(); dc.DrawGeometry(B(hair), Ink, top);
            foreach (double s in new[] { -.14, .14 })
                if (dead) { dc.DrawLine(Line(0x10191A, .05), new Point(x + s - .06, y - 1.2), new Point(x + s + .06, y - 1.08)); dc.DrawLine(Line(0x10191A, .05), new Point(x + s + .06, y - 1.2), new Point(x + s - .06, y - 1.08)); }
                else { dc.DrawEllipse(B(0xFFFFFF), null, new Point(x + s, y - 1.13), .1, .12); dc.DrawEllipse(B(0x10191A), null, new Point(x + s + .02, y - 1.11), .05, .065); }
        }

        static void Pile(DrawingContext dc, string id, double x, double y)
        {
            int c = id == "Algae" ? 0x6FAE58 : id == "Cuprite" ? 0xE3924F : id == "Dirt" ? 0x8E6B4F : id == "Sand" ? 0xE6D09C : id == "SandStone" ? 0xCB9E6E : id == "Carbon" ? 0x51525C : 0x9AA3A2;
            dc.DrawGeometry(B(c), Line(0x10191A, .05), Poly(x, y, .2, 1, .28, .8, .44, .7, .62, .76, .8, 1)); dc.DrawLine(Line(0xFFFFFF, .035, .4), new Point(x + .34, y + .82), new Point(x + .46, y + .76));
        }

        static void Dig(DrawingContext dc, double x, double y)
        {
            dc.DrawRectangle(B(0xF3B43E, .16), Line(0xF3B43E, .06, .95, new[] { 1.5, 1.5 }), new Rect(x + .1, y + .1, .8, .8));
            dc.DrawLine(Line(0xF3B43E, .08), new Point(x + .34, y + .68), new Point(x + .64, y + .38));
            dc.DrawLine(Line(0xF3B43E, .08), new Point(x + .48, y + .28), new Point(x + .74, y + .54));
        }

        static void Blueprint(DrawingContext dc, string id, double x, double y, double w, double h)
        {
            dc.DrawRectangle(B(0x0B2A42, .72), null, new Rect(x + .05, y + .05, w - .1, h - .1));
            dc.DrawRectangle(Hatch, Plan, new Rect(x + .05, y + .05, w - .1, h - .1));
            if (id == "Bed") Cot(dc, x, y, true);
            else if (id == "Ladder") Ladder(dc, x, y, PlanThin, null);
            else dc.DrawRoundedRectangle(null, PlanThin, new Rect(x + .2, y + .2, w - .4, h - .4), .1, .1);
        }
    }
}
