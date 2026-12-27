using System;
using System.Diagnostics;
using System.IO;
using Bench;

// Test build only. Points the real controller at a temporary folder and stand-in programs. See ../tests/test_run.py.
namespace BenchRun {
    static class Outside {
        static readonly string Room=Environment.GetEnvironmentVariable("RUN_REHEARSAL");
        internal const string Game="BenchRunStandInGame";
        internal static readonly string Klei=Path.Combine(Room,"klei"),Pilot=Path.Combine(Room,"pilot");
        internal static readonly string Approval=Path.Combine(Pilot,"start-approval.txt");
        internal static bool SteamRunning(){return true;}
        internal static bool SteamBusy(){return false;}
        static string StandIn(string role,Session s){
            return "-B \""+Environment.GetEnvironmentVariable("RUN_STANDIN")+"\" \""+role+"\" \""+s.Folder+"\" "+Environment.GetEnvironmentVariable("RUN_SCENARIO");
        }
        internal static ProcessStartInfo Launch(Session s){return new ProcessStartInfo("python",StandIn("game",s)){UseShellExecute=false,CreateNoWindow=true};}
        internal static bool Ours(Session s,string exe,string line){return line!=null && line.Contains(s.Folder);}
        internal static string Agent(Session s,string file){return StandIn(file,s);}
    }
}
