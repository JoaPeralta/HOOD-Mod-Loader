using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace HoodShell {
internal static class Common {
    internal const string Product = "HOOD Mod Loader";
    // The historical folder is part of the storage and startup contract, not the display brand.
    internal const string LegacyFolder = "HOOD Modular";
    internal const string Stamp = ".hood-modular-install-v1.json";
    internal static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 8*1024*1024 };
    internal static string Root { get { return LocalFullPath(AppDomain.CurrentDomain.BaseDirectory).TrimEnd('\\'); } }
    internal static string DefaultRoot { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),"Games",LegacyFolder); } }
    internal static void Require(bool condition, string message) { if(!condition) throw new InvalidOperationException(message); }
    internal static string Hash(Stream s) { using(var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(s)).Replace("-","").ToLowerInvariant(); }
    internal static string Hash(string p) { using(var s=new FileStream(p,FileMode.Open,FileAccess.Read,FileShare.Read)) return Hash(s); }
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern uint QueryDosDeviceW(string name,StringBuilder target,int capacity);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern uint GetDriveTypeW(string root);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
    static extern uint GetFileAttributesW(string path);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
    static extern uint GetLongPathNameW(string shortPath,StringBuilder longPath,int capacity);
    internal static bool DrivePathSyntax(string path) {
        if(String.IsNullOrEmpty(path) || !Regex.IsMatch(path,@"\A[A-Za-z]:[\\/]"))return false;
        foreach(var part in path.Substring(3).Replace('/','\\').TrimEnd('\\').Split('\\')){
            if(part.Length==0)continue;
            if(part.EndsWith(".")||part.EndsWith(" ")||part.Any(c=>c<32 || "\"<>:|?*".IndexOf(c)>=0))return false;
            if(Regex.IsMatch(part.Split('.')[0].TrimEnd(' '),@"\A(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant))return false;
        }
        return true;
    }
    internal static string LocalFullPath(string path) {
        Require(DrivePathSyntax(path),"Use an absolute local fixed-drive path.");
        // Path.GetFullPath on .NET Framework may read the filesystem to expand short names.
        string root=path.Substring(0,2)+"\\";
        var device=new StringBuilder(32768);
        // Resolve the drive alias without accessing descendants. Reject network and SUBST aliases.
        Require(QueryDosDeviceW(root.Substring(0,2),device,device.Capacity)!=0
                && Regex.IsMatch(device.ToString(),@"\A\\Device\\HarddiskVolume[0-9]+\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant)
                && GetDriveTypeW(root)==3,"Use a directly mounted local fixed drive.");
        return root+String.Join("\\",path.Substring(3).Split(new[]{'\\','/'},StringSplitOptions.RemoveEmptyEntries));
    }
    internal static void Anchors(string path) {
        string full=LocalFullPath(path),p=full.Substring(0,3);
        foreach(var part in new[]{""}.Concat(full.Substring(3).Split(new[]{'\\'},StringSplitOptions.RemoveEmptyEntries))){
            p+=part;
            uint a=GetFileAttributesW(p);
            if(a==UInt32.MaxValue){
                int error=Marshal.GetLastWin32Error();
                if(error==2||error==3)break;
                throw new IOException("Cannot verify local path: "+p,new System.ComponentModel.Win32Exception(error));
            }
            Require((a & (uint)FileAttributes.ReparsePoint)==0,"Cannot use a linked or redirected path: "+p);
            if(p.Length>3)p+="\\";
        }
    }
    static string LongPathWithMissingTail(string path){
        var missing=new Stack<string>();
        var expanded=new StringBuilder(32768);
        for(string p=path;p.Length>=3;){
            uint length=GetLongPathNameW(p,expanded,expanded.Capacity);
            if(length!=0){
                Require(length<expanded.Capacity,"Local path is too long.");
                return expanded.ToString().TrimEnd('\\')+(missing.Count==0?"":"\\"+String.Join("\\",missing));
            }
            int error=Marshal.GetLastWin32Error();
            int slash=p.LastIndexOf('\\');
            if((error!=2&&error!=3) || p.Length==3 || slash<2)
                throw new IOException("Cannot verify the canonical install path.",new System.ComponentModel.Win32Exception(error));
            missing.Push(p.Substring(slash+1));
            p=p.Substring(0,Math.Max(3,slash));
        }
        throw new IOException("Invalid local install path.");
    }
    internal static string Target(string path) {
        string p=LocalFullPath(path);Anchors(p);
        p=LongPathWithMissingTail(p);
        Anchors(p);
        Require(String.Equals(Path.GetFileName(p),LegacyFolder,StringComparison.OrdinalIgnoreCase),"Select a local folder named "+LegacyFolder+" (the existing loader folder).");
        var lower=p.Split('\\').Select(x=>x.ToLowerInvariant()).ToList();
        Require(!lower.Any(x=>new[]{"windows","program files","program files (x86)","steam","steamapps","userdata","appdata","saves","onedrive"}.Contains(x) || x.StartsWith("onedrive - ")),"Install outside Windows, Steam, AppData, saves and synchronized folders.");
        Anchors(p);return p;
    }
    internal static string Relative(string path) {
        Require(!String.IsNullOrWhiteSpace(path) && path.Length<240 && !path.Contains("\\") && !Path.IsPathRooted(path),"Unsupported payload path.");
        foreach(string s in path.Split('/')) {
            Require(s.Length>0 && s!="." && s!=".." && !s.EndsWith(".") && !s.EndsWith(" ") && s.All(c=>c>=32 && c<=126 && "\"<>:|?*".IndexOf(c)<0),"Unsafe payload path: "+path);
            string stem=s.Split('.')[0].ToUpperInvariant();
            Require(!new[]{"CON","PRN","AUX","NUL","COM1","COM2","COM3","COM4","COM5","COM6","COM7","COM8","COM9","LPT1","LPT2","LPT3","LPT4","LPT5","LPT6","LPT7","LPT8","LPT9"}.Contains(stem),"Reserved payload path.");
        }
        string first=path.Split('/')[0].ToLowerInvariant();
        Require(first!=Stamp && !new[]{"mods","data","profiles","saves","backups","settings","userdata","private"}.Contains(first),"User-owned paths must not be installation payload: "+path);
        return path;
    }
    internal static string Join(string root,string name){root=LocalFullPath(root).TrimEnd('\\');string p=Path.Combine(root,Relative(name).Replace('/','\\'));Require(p.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase),"Path escaped installation.");Anchors(p);return p;}
    internal static string Arg(string s) {
        var b=new StringBuilder("\"");int n=0;foreach(char c in s){if(c=='\\'){n++;continue;}if(c=='"'){b.Append('\\',2*n+1);b.Append(c);}else{b.Append('\\',n);b.Append(c);}n=0;}b.Append('\\',2*n);b.Append('"');return b.ToString();
    }
    internal static bool Flag(IDictionary<string,object> d,string k){object v;return d.TryGetValue(k,out v)&&v is bool&&(bool)v;}
    internal static string Str(IDictionary<string,object> d,string k,string def=""){object v;return d.TryGetValue(k,out v)&&v!=null?Convert.ToString(v):def;}
    internal static List<Dictionary<string,object>> Rows(IDictionary<string,object> d,string k){object v;var rows=new List<Dictionary<string,object>>();if(d.TryGetValue(k,out v)&&v is IEnumerable && !(v is string))foreach(var item in (IEnumerable)v){var obj=item as Dictionary<string,object>;if(obj!=null)rows.Add(obj);}return rows;}
    internal static string Issues(IDictionary<string,object>d){object v;if(!d.TryGetValue("issues",out v)||v==null)return "";if(v is string)return (string)v;var a=v as IEnumerable;return a==null?"":String.Join("; ",a.Cast<object>().Select(x=>Convert.ToString(x)));}
}
internal sealed class Installed {
    public string product {get;set;} public string version {get;set;} public string game {get;set;} public Dictionary<string,string> files {get;set;}
}
internal static class Ownership {
    internal const string Id="org.hoodmodular.player.install/1";
    internal static Installed Read(string root) {
        root=Common.Target(root);string path=Path.Combine(root,Common.Stamp);Common.Anchors(path);
        if(!File.Exists(path)) return null;
        Common.Require(new FileInfo(path).Length<=4*1024*1024,"Invalid installation receipt.");
        var i=Common.Json.Deserialize<Installed>(File.ReadAllText(path));
        Common.Require(i!=null && i.product==Id && i.files!=null && i.files.Count<=2500,"Unknown installation ownership.");
        var normalized=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(var kv in i.files){Common.Relative(kv.Key);Common.Require(kv.Value!=null && System.Text.RegularExpressions.Regex.IsMatch(kv.Value,"^[a-f0-9]{64}$"),"Invalid installed fingerprint.");normalized.Add(kv.Key,kv.Value);}
        i.files=normalized;return i;
    }
    internal static void Remove(string root) {
        root=Common.Target(root);var record=Read(root);Common.Require(record!=null,"This is not an installed copy. No files were removed.");
        foreach(var row in record.files){string f=Common.Join(root,row.Key);if(File.Exists(f)&&Common.Hash(f)==row.Value){
            try{using(var probe=new FileStream(f,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}}
            catch(IOException){throw new IOException("Close the manager and game before uninstalling. No files were removed.");}
        }}
        var dirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var row in record.files){string path=Common.Join(root,row.Key);if(!File.Exists(path) || Common.Hash(path)!=row.Value) continue;
            File.Delete(path);for(string parent=Path.GetDirectoryName(path); !String.Equals(parent,root,StringComparison.OrdinalIgnoreCase);parent=Path.GetDirectoryName(parent))dirs.Add(parent);}
        foreach(var d in dirs.OrderByDescending(x=>x.Length)){Common.Anchors(d);if(Directory.Exists(d)&&!Directory.EnumerateFileSystemEntries(d).Any())Directory.Delete(d,false);}
        string receipt=Path.Combine(root,Common.Stamp);Common.Anchors(receipt);File.Delete(receipt);
        if(!Directory.EnumerateFileSystemEntries(root).Any())Directory.Delete(root,false);
    }
}
}

