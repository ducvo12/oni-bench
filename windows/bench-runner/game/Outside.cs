using System;
using System.Diagnostics;
using System.IO;
using Bench;

// Everything Controller.cs touches outside this project, in one place. Rehearsal.cs replaces this file in tests.
namespace BenchRun {
    static class Outside {
        const string Steam=@"HKEY_CURRENT_USER\Software\Valve\Steam\Apps\457140";
        internal const string Game="OxygenNotIncluded";
        internal static readonly string Klei=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),@"Klei\OxygenNotIncluded");
        internal static readonly string Pilot=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".."));
        internal static readonly string Approval=Path.Combine(Pilot,"start-approval.txt");
        internal static bool SteamRunning(){return Process.GetProcessesByName("steam").Length>0;}
        internal static bool SteamBusy(){return Convert.ToInt32(Microsoft.Win32.Registry.GetValue(Steam,"Running",0))!=0;}
        internal static ProcessStartInfo Launch(Session s){return Runner.LaunchInfo(s);}
        internal static bool Ours(Session s,string exe,string line){return Runner.Matches(s,exe,line);}
        internal static string Agent(Session s,string file){return "-B \""+Path.Combine(Pilot,"agent",file)+"\" run "+s.Id;}
    }
}
