using System;
using System.IO;
using System.Text;
using System.Threading;

// Runs reader.exe again and again without a new process, for test_reader.py. Most of the time of such a process is the compiler of .NET, which starts from nothing.
//
// Each run has an application domain of its own and a thread of its own, so every static field of the stand-ins and of the readers begins as in a new process, and
// no culture is left over. The domains only share the compiled code. test_reader.py compares the answers with those of real processes.
//
// In: the number of arguments, then each of them in Base64, a line each. Out: what the program prints, then a zero byte, its exit code and a line break.
static class Keeper {
    const int Crashed=unchecked((int)0xE0434352);                       // the exit code of a process that ends with an exception
    [LoaderOptimization(LoaderOptimization.MultiDomain)]
    static void Main(){
        string folder=AppDomain.CurrentDomain.BaseDirectory,line;
        var setup=new AppDomainSetup{ApplicationBase=folder,LoaderOptimization=LoaderOptimization.MultiDomain};
        var plain=new UTF8Encoding(false);
        var input=new StreamReader(Console.OpenStandardInput(),plain);
        var output=Console.OpenStandardOutput();
        while((line=input.ReadLine())!=null){
            var args=new string[Int32.Parse(line)];
            for(int i=0;i<args.Length;i++)args[i]=plain.GetString(Convert.FromBase64String(input.ReadLine()));
            int code=Crashed;
            var run=new Thread(()=>{
                var own=AppDomain.CreateDomain("reader",null,setup);
                try{code=own.ExecuteAssembly(Path.Combine(folder,"reader.exe"),args);}
                catch(Exception e){Console.Error.WriteLine(e);}
                finally{AppDomain.Unload(own);}
            });
            run.Start();run.Join();
            var end=Encoding.ASCII.GetBytes("\0"+unchecked((uint)code)+"\n");
            output.Write(end,0,end.Length);output.Flush();
        }
    }
}
