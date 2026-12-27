using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace OniBench
{
    public enum Layer { Materials, Gas, Temperature }

    /// <summary>Paints rock, gas, liquid and fog into one bitmap. All artwork is procedural.</summary>
    public static class Terrain
    {
        struct F { public float R, G, B; public F(float r, float g, float b) { R = r; G = g; B = b; } }
        sealed class Look { public F A, B, Accent; public int Kind; }

        static F Hex(int v) { return new F((v >> 16 & 255) / 255f, (v >> 8 & 255) / 255f, (v & 255) / 255f); }
        static Look L(int a, int b, int accent, int kind) { return new Look { A = Hex(a), B = Hex(b), Accent = Hex(accent), Kind = kind }; }

        // Kinds: 0 plain, 1 strata, 2 grains, 3 lobes, 4 nuggets, 5 facets, 6 shards
        static readonly Dictionary<string, Look> Looks = new Dictionary<string, Look> {
            {"SandStone", L(0xC49566, 0x94693F, 0xDDB384, 1)}, {"Dirt", L(0x7D5B42, 0x573E2F, 0x9C7857, 2)}, {"Algae", L(0x5E9A50, 0x33653A, 0x8CC46B, 3)},
            {"Cuprite", L(0x8D6F55, 0x5F4A3C, 0xF09A55, 4)}, {"IgneousRock", L(0x626C78, 0x434B57, 0x7F8B98, 5)}, {"Granite", L(0x93868F, 0x675C68, 0xB3A5AE, 5)},
            {"Katairite", L(0x7F92B4, 0x4E5E80, 0xAFC2E0, 6)}, {"Carbon", L(0x44454F, 0x25262D, 0x666977, 5)}, {"Sand", L(0xE3CB95, 0xC4A66D, 0xF4E3B8, 2)},
            {"OxyRock", L(0x84B4CC, 0x55849F, 0xD5F0FA, 4)}, {"Clay", L(0xB0705A, 0x834D3E, 0xCB8D75, 1)}, {"SlimeMold", L(0x7F8F3C, 0x525F28, 0xB2C456, 3)},
            {"GoldAmalgam", L(0x7E7250, 0x574E38, 0xF2CB4E, 4)}, {"Gold", L(0xD9AE3E, 0xA57E25, 0xF7DE8C, 5)}, {"Phosphorite", L(0x59708A, 0x3B4C62, 0x8FC7D8, 4)},
            {"Obsidian", L(0x3B3448, 0x231F2D, 0x6C6184, 6)}, {"Ice", L(0xBFE0EE, 0x8DBCD3, 0xEFFAFF, 6)}, {"Unobtanium", L(0x2C2F36, 0x17191E, 0x4A4F5A, 6)}, {"Regolith", L(0x9A8D85, 0x6E635D, 0xB6A9A0, 2)} };
        static readonly Look Fallback = L(0x8A8178, 0x655E57, 0xA79E95, 2);

        public static readonly Dictionary<string, Color> GasColors = new Dictionary<string, Color> {
            {"Oxygen", C(0x3F97CF)}, {"ContaminatedOxygen", C(0x8F9A1E)}, {"Hydrogen", C(0xC765AE)}, {"CarbonDioxide", C(0xC8642F)} };
        public static readonly Color OtherGas = C(0x8E9A9A);
        static readonly Dictionary<string, int> Liquids = new Dictionary<string, int> { {"Water", 0x3E8FC4}, {"DirtyWater", 0x8C8A3A}, {"SaltWater", 0x4FA7A8}, {"Brine", 0x7FA39C}, {"CrudeOil", 0x2A2420}, {"Petroleum", 0xA3742E}, {"Magma", 0xF0641E} };

        static Color C(int v) { return Color.FromRgb((byte)(v >> 16), (byte)(v >> 8), (byte)v); }
        public static Color GasColor(string el) { Color c; return GasColors.TryGetValue(el, out c) ? c : OtherGas; }

        /// <summary>Cool to warm around 25 °C, clipped at 0 and 50.</summary>
        public static Color Heat(double celsius)
        {
            double t = Math.Max(-1, Math.Min(1, (celsius - 25) / 25));
            F mid = Hex(0xC9CFCC), end = t < 0 ? Hex(0x1F5FA8) : Hex(0xC2341C);
            F f = Mix(mid, end, (float)Math.Pow(Math.Abs(t), .62));
            return Color.FromRgb((byte)(f.R * 255), (byte)(f.G * 255), (byte)(f.B * 255));
        }

        static float H(int x, int y, int seed)
        {
            unchecked { uint h = (uint)(x * 374761393 + y * 668265263 + seed * 1274126177); h = (h ^ (h >> 13)) * 1274126177u; h ^= h >> 16; return h / 4294967295f; }
        }
        static float Noise(float x, float y, int seed)
        {
            int xi = (int)Math.Floor(x), yi = (int)Math.Floor(y);
            float fx = x - xi, fy = y - yi; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
            float a = H(xi, yi, seed), b = H(xi + 1, yi, seed), c = H(xi, yi + 1, seed), d = H(xi + 1, yi + 1, seed);
            return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
        }
        static F Mix(F a, F b, float t) { return new F(a.R + (b.R - a.R) * t, a.G + (b.G - a.G) * t, a.B + (b.B - a.B) * t); }
        static F Mul(F a, float k) { return new F(a.R * k, a.G * k, a.B * k); }
        static F Of(Color c) { return new F(c.R / 255f, c.G / 255f, c.B / 255f); }

        /// <summary>Distance to the nearest and second nearest Voronoi point, and a value for the nearest.</summary>
        static void Voronoi(float x, float y, int seed, out float edge, out float id)
        {
            int xi = (int)Math.Floor(x), yi = (int)Math.Floor(y); float a = 9, b = 9; id = 0;
            for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++)
                {
                    float px = xi + i + H(xi + i, yi + j, seed), py = yi + j + H(xi + i, yi + j, seed + 1);
                    float d = (px - x) * (px - x) + (py - y) * (py - y);
                    if (d < a) { b = a; a = d; id = H(xi + i, yi + j, seed + 2); } else if (d < b) b = d;
                }
            edge = (float)(Math.Sqrt(b) - Math.Sqrt(a));
        }

        static F Rock(string el, float x, float y)
        {
            Look k; if (!Looks.TryGetValue(el, out k)) k = Fallback;
            float n = Noise(x * 1.1f, y * 1.1f, 31) * .6f + Noise(x * 3.7f, y * 3.7f, 32) * .4f, grain = H((int)(x * 24), (int)(y * 24), 33);
            F c; float e, id;
            switch (k.Kind)
            {
                case 1:
                    float band = Noise(x * .22f, (y + .3f * Noise(x * .6f, y * .6f, 34)) * 2.4f, 35);
                    c = Mix(k.B, k.A, band * .5f + n * .5f);
                    Voronoi(x * 4.6f, y * 4.6f, 38, out e, out id);
                    if (id > .84f && e > .25f) c = Mix(c, id > .92f ? k.Accent : Mul(k.B, .8f), .45f);
                    return Mul(c, .88f + .22f * grain);
                case 2:
                    c = Mix(k.B, k.A, n);
                    Voronoi(x * 3.4f, y * 3.4f, 41, out e, out id);
                    if (id > .72f && e > .3f) c = Mix(c, k.Accent, .5f);
                    return Mul(c, .91f + .18f * grain);
                case 3:
                    Voronoi(x * 2.3f, y * 2.3f, 44, out e, out id);
                    c = Mix(k.B, k.A, Math.Min(1, e * 1.5f));
                    return Mul(id > .8f ? Mix(c, k.Accent, .45f * Math.Min(1, e * 2)) : c, .94f + .1f * n);
                case 4:
                    c = Mix(k.B, k.A, n);
                    Voronoi(x * 1.9f, y * 1.9f, 47, out e, out id);
                    if (id > .5f && e > .22f) c = Mix(k.Accent, c, Math.Max(0, .45f - e));
                    return Mul(c, .92f + .14f * grain);
                case 5:
                    Voronoi(x * 1.5f, y * 1.5f, 50, out e, out id);
                    c = Mix(k.B, k.A, id * .7f + n * .3f);
                    return e < .05f ? Mix(c, k.Accent, .4f) : Mul(c, .97f + .06f * grain);
                case 6:
                    Voronoi((x + y * .6f) * 1.2f, (y - x * .25f) * 2.6f, 53, out e, out id);
                    c = Mix(k.B, k.A, id);
                    return e < .07f ? Mix(c, k.Accent, .55f) : c;
                default: return Mix(k.B, k.A, n);
            }
        }

        public static BitmapSource Render(ColonyMap m, Layer mode, int s)
        {
            int W = m.Width, Hh = m.Height, pw = W * s, ph = Hh * s;
            var px = new int[pw * ph];
            // 0 hidden, 1 solid, 2 liquid, 3 gas or vacuum
            var kind = new byte[(W + 2) * (Hh + 2)];
            for (int y = 0; y < Hh; y++) for (int x = 0; x < W; x++)
                {
                    var c = m.At(x, y);
                    kind[(y + 1) * (W + 2) + x + 1] = (byte)(c == null ? 0 : c.Solid ? 1 : c.Phase == "liquid" ? 2 : 3);
                }
            Func<int, int, byte> K = (x, y) => kind[(y + 1) * (W + 2) + x + 1];
            var depth = Depth(m, K);
            F fogA = Hex(0x0D1516), fogB = Hex(0x141F20), fogLine = Hex(0x26373A), cave = Hex(0x1B2B31), rim = Hex(0x07100F);
            Parallel.For(0, Hh, cy =>
            {
                for (int cx = 0; cx < W; cx++)
                {
                    var cell = m.At(cx, cy);
                    byte me = K(cx, cy), l = K(cx - 1, cy), r = K(cx + 1, cy), u = K(cx, cy - 1), d = K(cx, cy + 1);
                    bool ol = l > 1, or = r > 1, ou = u > 1, od = d > 1;
                    for (int j = 0; j < s; j++) for (int i = 0; i < s; i++)
                        {
                            float fx = (i + .5f) / s, fy = (j + .5f) / s, x = cx + fx, y = cy + fy; F c;
                            if (me == 0)
                            {
                                c = Mix(fogA, fogB, Noise(x * .45f, y * .45f, 61));
                                float hatch = (x - y) * 1.5f; hatch -= (float)Math.Floor(hatch);
                                if (hatch < .09f) c = Mix(c, fogLine, .55f);
                                float near = 9;
                                if (l > 0) near = Math.Min(near, fx); if (r > 0) near = Math.Min(near, 1 - fx);
                                if (u > 0) near = Math.Min(near, fy); if (d > 0) near = Math.Min(near, 1 - fy);
                                if (near < .07f) c = Hex(0x31474A);
                                px[(cy * s + j) * pw + cx * s + i] = Pack(c); continue;
                            }
                            bool solid = me == 1; float edge = 9; Cell source = cell;
                            if (solid)
                            {
                                if (ol) edge = Math.Min(edge, fx); if (or) edge = Math.Min(edge, 1 - fx);
                                if (ou) edge = Math.Min(edge, fy); if (od) edge = Math.Min(edge, 1 - fy);
                                if (!ol && !ou && K(cx - 1, cy - 1) > 1) edge = Math.Min(edge, Hyp(fx, fy)); if (!or && !ou && K(cx + 1, cy - 1) > 1) edge = Math.Min(edge, Hyp(1 - fx, fy));
                                if (!ol && !od && K(cx - 1, cy + 1) > 1) edge = Math.Min(edge, Hyp(fx, 1 - fy)); if (!or && !od && K(cx + 1, cy + 1) > 1) edge = Math.Min(edge, Hyp(1 - fx, 1 - fy));
                                // Round the corners where two sides are open. The cell still reads as rock.
                                const float R = .34f; float qx = -1, qy = 0;
                                if (ol && ou && fx < R && fy < R) { qx = R - fx; qy = R - fy; }
                                else if (or && ou && fx > 1 - R && fy < R) { qx = fx - 1 + R; qy = R - fy; }
                                else if (ol && od && fx < R && fy > 1 - R) { qx = R - fx; qy = fy - 1 + R; }
                                else if (or && od && fx > 1 - R && fy > 1 - R) { qx = fx - 1 + R; qy = fy - 1 + R; }
                                if (qx >= 0)
                                {
                                    edge = R - (float)Math.Sqrt(qx * qx + qy * qy);
                                    if (edge < 0) { solid = false; source = fx < .5f ? m.At(cx - 1, cy) : m.At(cx + 1, cy); edge = 0; }
                                }
                            }
                            if (solid)
                            {
                                string el = cell.Element;
                                // Let neighbouring minerals interlock instead of meeting along the grid.
                                float wx = x + (Noise(x * 2.6f, y * 2.6f, 71) - .5f) * .55f, wy = y + (Noise(x * 2.6f, y * 2.6f, 72) - .5f) * .55f;
                                int nx = (int)Math.Floor(wx), ny = (int)Math.Floor(wy);
                                if (m.Inside(nx, ny) && K(nx, ny) == 1) el = m.At(nx, ny).Element;
                                float deep = Sample(depth, W, Hh, x, y), shade = Math.Max(.5f, 1.06f - deep * .13f);
                                if (mode == Layer.Temperature && cell.TemperatureC != null) c = Mix(Of(Heat(cell.TemperatureC.Value)), Mul(Rock(el, x, y), .6f), .14f);
                                else
                                {
                                    c = Mul(Rock(el, x, y), shade);
                                    if (mode == Layer.Gas) { float g = (c.R + c.G + c.B) / 3; c = Mix(new F(g, g * 1.04f, g * 1.05f), Hex(0x1A2425), .62f); }
                                }
                                if (edge < .055f) c = Mix(c, rim, .85f);
                                else if (edge < .17f) c = ou && fy < .17f ? Mix(c, Hex(0xFFF0D0), mode == Layer.Materials ? .38f : .16f) : Mix(c, rim, .28f * (1 - (edge - .055f) / .115f));
                                // Rock fades towards the fog, never the other way round.
                                float f = 9; if (l == 0) f = Math.Min(f, fx); if (r == 0) f = Math.Min(f, 1 - fx); if (u == 0) f = Math.Min(f, fy); if (d == 0) f = Math.Min(f, 1 - fy);
                                if (Fog(K, cx - 1, cy - 1)) f = Math.Min(f, Hyp(fx, fy)); if (Fog(K, cx + 1, cy - 1)) f = Math.Min(f, Hyp(1 - fx, fy)); if (Fog(K, cx - 1, cy + 1)) f = Math.Min(f, Hyp(fx, 1 - fy)); if (Fog(K, cx + 1, cy + 1)) f = Math.Min(f, Hyp(1 - fx, 1 - fy));
                                if (f < .8f) c = Mul(c, .62f + .38f * f / .8f);
                            }
                            else
                            {
                                source = source ?? cell;
                                float wall = 9;
                                if (me != 1) { if (l == 1) wall = Math.Min(wall, fx); if (r == 1) wall = Math.Min(wall, 1 - fx); if (u == 1) wall = Math.Min(wall, fy); if (d == 1) wall = Math.Min(wall, 1 - fy);
                                    if (K(cx - 1, cy - 1) == 1) wall = Math.Min(wall, Hyp(fx, fy)); if (K(cx + 1, cy - 1) == 1) wall = Math.Min(wall, Hyp(1 - fx, fy)); if (K(cx - 1, cy + 1) == 1) wall = Math.Min(wall, Hyp(fx, 1 - fy)); if (K(cx + 1, cy + 1) == 1) wall = Math.Min(wall, Hyp(1 - fx, 1 - fy)); }
                                else wall = 0;
                                F back = Mul(cave, .82f + .5f * Noise(x * .7f, y * .9f, 81) + .12f * Noise(x * 4, y * 4, 82));
                                if (source.Phase == "liquid")
                                {
                                    int v; F water = Hex(Liquids.TryGetValue(source.Element, out v) ? v : 0x5A8794);
                                    c = Mix(back, water, mode == Layer.Gas ? .28f : .74f);
                                    c = Mul(c, .9f + .16f * Noise(x * 1.2f + y, y * 3.4f, 84));
                                    if (u == 3 && me == 2 && fy < .1f + .05f * (float)Math.Sin(x * 5)) c = Mix(c, Hex(0xE3F6FF), .6f);
                                }
                                else if (source.Phase == "vacuum") { c = Hex(0x080B0E); if (H((int)(x * 7), (int)(y * 7), 85) > .985f) c = Hex(0x55616A); }
                                else
                                {
                                    F tint = Of(GasColor(source.Element));
                                    float mass = (float)Math.Min(2, source.MassKg ?? .6) / 2, wisp = Noise(x * .9f, y * 1.3f, 83);
                                    float amount = mode == Layer.Gas ? .3f + .62f * mass : .07f + .15f * mass + .05f * wisp;
                                    c = Mix(back, tint, amount);
                                    // Carbon dioxide also gets dots, so it does not depend on hue alone.
                                    if (mode == Layer.Gas && source.Element == "CarbonDioxide") { float gx = fx * 3 % 1 - .5f, gy = fy * 3 % 1 - .5f; if (gx * gx + gy * gy < .035f) c = Mix(c, Hex(0xFFE3D0), .5f); }
                                }
                                if (mode == Layer.Temperature && source.TemperatureC != null) c = Mix(Of(Heat(source.TemperatureC.Value)), back, .42f);
                                if (wall < .42f) c = Mul(c, .55f + .45f * wall / .42f);
                            }
                            px[(cy * s + j) * pw + cx * s + i] = Pack(c);
                        }
                }
            });
            var bmp = BitmapSource.Create(pw, ph, 96, 96, PixelFormats.Bgr32, null, px, pw * 4);
            bmp.Freeze();
            return bmp;
        }

        static float Hyp(float a, float b) { return (float)Math.Sqrt(a * a + b * b); }
        static bool Fog(Func<int, int, byte> K, int x, int y) { return K(x, y) == 0; }

        static float[] Depth(ColonyMap m, Func<int, int, byte> K)
        {
            var d = new float[m.Width * m.Height]; var q = new Queue<P>();
            for (int i = 0; i < d.Length; i++) { d[i] = 6; if (K(i % m.Width, i / m.Width) > 1) { d[i] = 0; q.Enqueue(new P(i % m.Width, i / m.Width)); } }
            while (q.Count > 0)
            {
                var p = q.Dequeue(); float v = d[p.Y * m.Width + p.X] + 1;
                for (int k = 0; k < 4; k++)
                {
                    int x = p.X + (k == 0 ? 1 : k == 1 ? -1 : 0), y = p.Y + (k == 2 ? 1 : k == 3 ? -1 : 0);
                    if (m.Inside(x, y) && d[y * m.Width + x] > v) { d[y * m.Width + x] = v; q.Enqueue(new P(x, y)); }
                }
            }
            return d;
        }
        static float Sample(float[] d, int w, int h, float x, float y)
        {
            x -= .5f; y -= .5f; int xi = (int)Math.Floor(x), yi = (int)Math.Floor(y); float fx = x - xi, fy = y - yi;
            Func<int, int, float> g = (a, b) => d[Math.Max(0, Math.Min(h - 1, b)) * w + Math.Max(0, Math.Min(w - 1, a))];
            return (g(xi, yi) * (1 - fx) + g(xi + 1, yi) * fx) * (1 - fy) + (g(xi, yi + 1) * (1 - fx) + g(xi + 1, yi + 1) * fx) * fy;
        }
        static int Pack(F c)
        {
            int r = (int)(Math.Max(0, Math.Min(1, c.R)) * 255), g = (int)(Math.Max(0, Math.Min(1, c.G)) * 255), b = (int)(Math.Max(0, Math.Min(1, c.B)) * 255);
            return r << 16 | g << 8 | b;
        }
    }
}
