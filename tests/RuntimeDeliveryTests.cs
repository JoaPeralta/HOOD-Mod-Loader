using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;

// Reflect into the exact Setup build without invoking Main or making network calls.
internal static class RuntimeDeliveryTests {
    const string ArchiveSha="90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159";
    const BindingFlags Static=BindingFlags.Static|BindingFlags.NonPublic;
    const BindingFlags Instance=BindingFlags.Instance|BindingFlags.NonPublic;
    static MethodInfo open,backups,readBody;
    static PropertyInfo members;
    static string work;

    static void Require(bool condition,string message){
        if(!condition)throw new Exception(message);
    }
    static void Reject(Action step,string message){
        try{step();}catch(Exception error){
            Require(error.GetBaseException().Message.IndexOf(message,StringComparison.OrdinalIgnoreCase)>=0,
                    "Unexpected failure: "+error.GetBaseException().Message);
            return;
        }
        throw new Exception("Expected failure: "+message);
    }
    static string Hash(byte[] data){
        using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(data)).Replace("-","").ToLowerInvariant();
    }
    static string Target(string name){return Path.Combine(work,name,"HOOD Modular");}
    static string Cache(string target){return Path.Combine(target+" - Private","python-cache-3.14.10-amd64.zip");}
    static object Open(string target,Func<Action<int>,byte[]> fetch,Action<int> progress){return open.Invoke(null,new object[]{target,fetch,progress});}
    static object Backups(string target){return backups.Invoke(null,new object[]{target});}
    static byte[] Read(byte[] data,int length,Action<int> progress){
        using(var input=new MemoryStream(data,false))return (byte[])readBody.Invoke(null,new object[]{input,length,progress});
    }
    static void Verify(object payload){
        using((IDisposable)payload){
            var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(var member in (IEnumerable)members.GetValue(payload)){
                var name=(string)member.GetType().GetField("Name",Instance).GetValue(member);
                Require(names.Add(name),"Duplicate payload member.");
            }
            Require(names.Count==101 && names.Contains("runtime/python.exe") && names.Contains("runtime/python314._pth"),
                    "The verified payload is incomplete.");
        }
    }
    static int Main(string[] args){
        try{
            var assembly=Assembly.LoadFrom(args[0]);
            var payload=assembly.GetType("HoodShell.VerifiedPayload",true);
            open=payload.GetMethod("Open",Static);
            backups=payload.GetMethod("OpenForBackups",Static);
            members=payload.GetProperty("Members",Instance);
            readBody=assembly.GetType("HoodShell.RuntimeDownload",true).GetMethod("ReadBody",Static);
            byte[] archive=File.ReadAllBytes(args[1]);
            Require(Hash(archive)==ArchiveSha,"Wrong official archive test fixture.");
            work=args[2];
            int requests=0;
            Func<Action<int>,byte[]> fetch=progress=>{requests++;return Read(archive,archive.Length,progress);};
            Func<Action<int>,byte[]> forbidden=progress=>{throw new Exception("Unexpected network call");};
            var percent=new List<int>();

            string cold=Target("cold");
            Reject(()=>Backups(cold),"Backups never downloads");
            Require(!Directory.Exists(cold+" - Private"),"Cold Backups created files.");
            Verify(Open(cold,fetch,percent.Add));
            Require(requests==1 && percent[0]==0 && percent.FindAll(n=>n>0 && n<100).Count>1 &&
                    percent.Contains(100) && percent[percent.Count-1]==-1,"Missing or unexpected progress.");
            Require(File.Exists(Cache(cold)) && !Directory.Exists(cold),"Acquisition did not keep staging separate.");
            Verify(Open(cold,forbidden,null));Verify(Backups(cold));
            Console.WriteLine("PASS: cold verified transfer, progress, warm cache and offline Backups");

            string installed=Target("installed"), runtime=Path.Combine(installed,"runtime");
            Directory.CreateDirectory(runtime);
            using(var zip=ZipFile.OpenRead(Cache(cold)))foreach(var entry in zip.Entries){
                Require(entry.FullName==Path.GetFileName(entry.FullName),"Unsafe member in test cache.");
                entry.ExtractToFile(Path.Combine(runtime,entry.FullName));
            }
            Verify(Open(installed,forbidden,null));
            Require(File.Exists(Cache(installed)),"Installed runtime did not seed the cache.");
            File.WriteAllText(Path.Combine(runtime,"python.exe"),"damaged test fixture");
            Verify(Backups(installed));
            Console.WriteLine("PASS: installed runtime reuse, cache seeding and offline damaged-install fallback");

            string fail=Target("fail");
            Directory.CreateDirectory(fail);
            string sentinel=Path.Combine(fail,"existing.txt");
            File.WriteAllText(sentinel,"Existing data remains untouched.");
            string before=Hash(File.ReadAllBytes(sentinel));
            byte[] wrong=(byte[])archive.Clone();wrong[0]^=1;
            Reject(()=>Open(fail,p=>wrong,null),"SHA-256 verification");
            Reject(()=>Open(fail,p=>{throw new IOException("Simulated interruption");},null),"Simulated interruption");
            Require(!Directory.Exists(fail+" - Private") && Directory.GetFiles(fail).Length==1 &&
                    Hash(File.ReadAllBytes(sentinel))==before,"Failure touched an existing installation.");
            Verify(Open(fail,fetch,null));
            Require(requests==2 && Hash(File.ReadAllBytes(sentinel))==before,"Retry acquisition changed existing data.");
            Reject(()=>Read(new byte[1],2,null),"expected size");
            Reject(()=>Read(new byte[3],2,null),"expected size");
            Console.WriteLine("PASS: wrong hash, interrupted transfer, retry, and bounded stream lengths");
            return 0;
        }catch(Exception error){
            Console.Error.WriteLine(error);
            return 1;
        }
    }
}
