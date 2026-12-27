using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.Versioning;
using System.Windows;
using System.Windows.Threading;

[assembly: AssemblyTitle("ONI Bench run review")]
[assembly: AssemblyDescription("Offline prototype")]
[assembly: AssemblyVersion("0.1.0.0")]
[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]

namespace OniBench
{
    public static class Program
    {
        public static string Home { get { return AppDomain.CurrentDomain.BaseDirectory; } }

        [STAThread]
        public static int Main(string[] args)
        {
            // Development modes. None of them shows a window or takes focus.
            if (args.Length > 0 && args[0] == "--test") return Review.Test(args.Length > 1 ? args[1] : null);
            if (args.Length > 1 && args[0] == "--review") return Review.Shots(args[1], args.Length > 2 ? args[2] : null);

            // --smoke opens the real window far off screen without activating it, then closes it.
            bool smoke = args.Length > 0 && args[0] == "--smoke"; if (smoke) args = new string[0];
            var app = new Application(); var view = new MainView();
            string error = LoadFixtures(view); foreach (var a in args) view.Open(a);
            var area = SystemParameters.WorkArea;
            var w = new Window { Title = "ONI Bench run review", Content = view.Root, Width = Math.Min(1640, area.Width * .94), Height = Math.Min(980, area.Height * .94), MinWidth = 1120, MinHeight = 680, WindowStartupLocation = WindowStartupLocation.CenterScreen, Icon = AppIcon() };
            view.OpenRequested = () =>
            {
                var d = new Microsoft.Win32.OpenFileDialog { Title = "Open a run", Filter = "Run or snapshot (*.json)|*.json", InitialDirectory = Directory.Exists(Path.Combine(Home, "fixtures")) ? Path.Combine(Home, "fixtures") : Home };
                if (d.ShowDialog(w) == true) view.Open(d.FileName);
            };
            view.Root.Drop += (s, e) => { var f = e.Data.GetData(DataFormats.FileDrop) as string[]; if (f != null) foreach (var p in f) view.Open(p); };
            if (view.Run == null && view.Runs.Count > 0) view.Show(view.Runs[0]);
            if (error != null) view.Notice(error); else if (view.Runs.Count == 0) view.Notice("No runs found next to the program. Use Open run to choose a run.json.");
            app.DispatcherUnhandledException += (s, e) => { view.Notice("Something went wrong. " + e.Exception.Message); e.Handled = true; };
            if (smoke)
            {
                w.WindowStartupLocation = WindowStartupLocation.Manual; w.Left = w.Top = -20000; w.ShowActivated = w.ShowInTaskbar = false; bool drawn = false;
                w.ContentRendered += (s, e) => { drawn = view.Run != null && view.Map.ActualWidth > 400 && !view.NoticeVisible; w.Close(); };
                app.Run(w); return drawn ? 0 : 1;
            }
            w.Loaded += (s, e) => view.Map.Focus();
            return app.Run(w);
        }

        public static string LoadFixtures(MainView view)
        {
            string folder = Path.Combine(Home, "fixtures"), error = null; if (!Directory.Exists(folder)) return null;
            foreach (var d in Directory.GetDirectories(folder).OrderBy(x => x, StringComparer.Ordinal))
                if (File.Exists(Path.Combine(d, "run.json"))) try { view.Add(Run.Load(d)); } catch (Exception x) { error = "Skipped " + Path.GetFileName(d) + ". " + x.Message; }
            // Open on the failure: it shows the difference between a plan and a result.
            var first = view.Runs.FirstOrDefault(r => r.Check.Verdict == Tri.No); if (first != null) view.Show(first);
            return error;
        }

        static System.Windows.Media.ImageSource AppIcon()
        {
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.ico")) return s == null ? null : System.Windows.Media.Imaging.BitmapFrame.Create(s, System.Windows.Media.Imaging.BitmapCreateOptions.None, System.Windows.Media.Imaging.BitmapCacheOption.OnLoad);
        }
    }
}
