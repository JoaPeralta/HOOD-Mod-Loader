using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;

namespace HoodShell {
internal sealed class PayloadMember {
    internal readonly string Name;
    readonly ZipArchiveEntry entry;
    readonly byte[] data;
    internal PayloadMember(string name,ZipArchiveEntry value){Name=name;entry=value;}
    internal PayloadMember(string name,byte[] value){Name=name;data=value;}
    internal long Length { get { return data==null?entry.Length:data.LongLength; } }
    internal Stream Open(){return data==null?entry.Open():new MemoryStream(data,false);}
}
internal sealed class VerifiedPayload : IDisposable {
    const string Pth="python314._pth";
    const long MemberMax=192L*1024*1024, PayloadMax=400L*1024*1024;
    readonly Dictionary<string,PayloadMember> files=new Dictionary<string,PayloadMember>(StringComparer.OrdinalIgnoreCase);
    Stream embedded;
    ZipArchive embeddedZip;
    long size;
    internal IEnumerable<PayloadMember> Members { get { return files.Values; } }

    internal static VerifiedPayload OpenForInstall(string target,Action<int> progress){
        return Open(target,RuntimeDownload.Fetch,progress);
    }
    internal static VerifiedPayload OpenForBackups(string target){
        return Open(target,null,null);
    }
    // A null downloader is a local-only read. Production network access is selected
    // only by OpenForInstall, after the installer preflight has passed.
    internal static VerifiedPayload Open(string target,Func<Action<int>,byte[]> download,Action<int> progress){
        var result=new VerifiedPayload();
        try{result.Read(target,download,progress);return result;}catch{result.Dispose();throw;}
    }
    void Add(PayloadMember member){
        Common.Relative(member.Name);
        Common.Require(files.Count<2500 && !files.ContainsKey(member.Name) && member.Length<=MemberMax,"Duplicate or large payload entry.");
        size+=member.Length;
        Common.Require(size<=PayloadMax,"Unexpected payload size.");
        files.Add(member.Name,member);
    }
    void Read(string target,Func<Action<int>,byte[]> download,Action<int> progress){
        embedded=Assembly.GetExecutingAssembly().GetManifestResourceStream("HoodPayload");
        Common.Require(embedded!=null && Common.Hash(embedded)==ReleaseInfo.Hash,"Setup payload failed verification.");
        embedded.Position=0;embeddedZip=new ZipArchive(embedded,ZipArchiveMode.Read,true);
        Common.Require(embeddedZip.Entries.Count>0 && embeddedZip.Entries.Count<=2500,"Unexpected number of files.");
        foreach(var entry in embeddedZip.Entries) {
            var name=entry.FullName;
            if(ReleaseInfo.ExternalRuntime){
                Common.Require(!name.StartsWith("runtime/",StringComparison.OrdinalIgnoreCase) || name=="runtime/"+Pth,
                               "Unexpected embedded runtime content in external-runtime Setup.");
                var ext=Path.GetExtension(name).ToLowerInvariant();
                Common.Require(!new[]{".exe",".dll",".pyd",".zip",".cat",".pck"}.Contains(ext),
                               "Unexpected embedded binary in external-runtime Setup.");
            }
            Add(new PayloadMember(name,entry));
        }
        if(ReleaseInfo.ExternalRuntime)ReadRuntime(target,download,progress);
    }
    void ReadRuntime(string target,Func<Action<int>,byte[]> download,Action<int> progress){
        PayloadMember lockFile, pthFile;
        Common.Require(files.TryGetValue("runtime-files.json",out lockFile) && lockFile.Length<=65536,"Missing Python runtime lock.");
        Common.Require(files.TryGetValue("runtime/"+Pth,out pthFile),"Missing Python path configuration.");
        Dictionary<string,string> expected;
        using(var reader=new StreamReader(lockFile.Open(),new UTF8Encoding(false,true))) {
            expected=Common.Json.Deserialize<Dictionary<string,string>>(reader.ReadToEnd());
        }
        Common.Require(expected!=null && expected.Count>0 && expected.Count<=128 &&
            expected.ContainsKey(Pth) && expected.ContainsKey("python.exe") && expected.ContainsKey("pythonw.exe") && expected.ContainsKey("LICENSE.txt") &&
            expected.Keys.Distinct(StringComparer.OrdinalIgnoreCase).Count()==expected.Count &&
            expected.All(x=>Regex.IsMatch(x.Key,@"\A[A-Za-z0-9_.-]+\z") && Regex.IsMatch(x.Value,@"\A[a-f0-9]{64}\z")),
            "Invalid Python runtime lock.");
        byte[] pth;
        using(var input=pthFile.Open()){
            pth=RuntimeFiles.ReadExact(input,pthFile.Length);
            Common.Require(RuntimeFiles.Hash(pth)==expected[Pth],"Python path configuration failed verification.");
        }
        var runtime=new RuntimeFiles(Common.Target(target),expected,pth).Acquire(download,progress);
        foreach(var item in runtime)if(item.Key!=Pth)Add(new PayloadMember("runtime/"+item.Key,item.Value));
    }
    public void Dispose(){
        if(embeddedZip!=null)embeddedZip.Dispose();
        if(embedded!=null)embedded.Dispose();
    }
}
}
