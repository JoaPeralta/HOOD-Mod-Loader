using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace HoodShell {
internal static class NativeSetup {
    internal const string Build = "27105890";
    static readonly Dictionary<string,string> Stock = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase) {
        {"HOOD.exe", "ba2b4378514eb733788619e7e9a744818965c4355deb09acf57c481f9b0aab41"},
        {"HOOD.pck", "ae1f00b64521be12c490ad16f5aa00d93a47e00fb3a3c0aab12a4bc29bd77477"},
        {"libgodotsteam.windows.template_debug.x86_64.dll", "f45768d1bfc01eb4d97c317d24ed5dd2f95b1fb69b2c305fcf9b4d94850b4484"},
        {"libgodotsteam.windows.template_release.x86_64.dll", "7587b66cfc5a3ff4b5f8aadcc2f2050507576fb4f4d84dd333b1243d302b01e3"},
        {"steam_api64.dll", "8de54d32508e216c9135b8bf025749243d44e404c1c22a8e5fe35acecabe7a9c"}
    };
    static bool EqualsPath(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static string GamePath(string game){
        Common.Require(!String.IsNullOrWhiteSpace(game),"Select the installed Steam HOOD game folder.");
        string p=Common.LocalFullPath(game).TrimEnd('\\');
        Common.Anchors(p);
        var d=new DirectoryInfo(p);
        Common.Require(EqualsPath(d.Name,"HOOD") && d.Parent!=null && EqualsPath(d.Parent.Name,"common") && d.Parent.Parent!=null && EqualsPath(d.Parent.Parent.Name,"steamapps"),"Select Steam's steamapps/common/HOOD folder.");
        return p;
    }
    static string ReadBounded(string path,int max){
        Common.Anchors(path);Common.Require(File.Exists(path)&&new FileInfo(path).Length<=max,"Missing or oversized Steam metadata.");
        return File.ReadAllText(path);
    }
    static string Field(string manifest,string name){
        var m=Regex.Matches(manifest,"\""+name+"\"\\s+\"([^\"]+)\"",RegexOptions.IgnoreCase);
        Common.Require(m.Count==1,"Missing or ambiguous Steam field: "+name);
        return m[0].Groups[1].Value;
    }
    internal static string Manifest(string game){game=GamePath(game);return Path.Combine(Directory.GetParent(game).Parent.FullName,"appmanifest_5165390.acf");}
    internal static string Registered(string game){
        game=GamePath(game);
        var m=ReadBounded(Manifest(game),4*1024*1024);
        Common.Require(Field(m,"appid")=="5165390" && EqualsPath(Field(m,"installdir"),"HOOD"),"This Steam manifest does not describe HOOD.");
        return game;
    }
    static void VerifyStock(string game){
        string m=ReadBounded(Manifest(game),4*1024*1024);
        var actual=Field(m,"buildid");
        Common.Require(Field(m,"StateFlags")=="4","Finish updating HOOD in Steam before installing.");
        Common.Require(actual==Build,"This setup is for HOOD Steam build "+Build+"; installed build is "+actual+". Steam's game was not changed.");
        foreach(var entry in Stock){
            var p=Path.Combine(game,entry.Key);Common.Anchors(p);
            Common.Require(File.Exists(p)&&Common.Hash(p)==entry.Value,"Original HOOD file changed: "+entry.Key+". Use Steam to verify the game files.");
        }
    }
    internal static void Quiet(){
        var running=Process.GetProcessesByName("HOOD").Concat(Process.GetProcessesByName("HOOD Modular")).ToArray();
        try{Common.Require(running.Length==0,"Close HOOD and any previous mod manager before making this change.");}
        finally{foreach(var p in running)p.Dispose();}
    }
    static string[] SteamBases(){
        var roots=new List<string>();
        foreach(var k in new[]{"Software\\Valve\\Steam","Software\\WOW6432Node\\Valve\\Steam"}){
            foreach(var hive in new[]{Registry.CurrentUser,Registry.LocalMachine})try{
                using(var key=hive.OpenSubKey(k,false))if(key!=null){
                    string value=(key.GetValue("SteamPath") ?? key.GetValue("InstallPath")) as string;
                    if(Common.DrivePathSyntax(value))roots.Add(value);
                }
            }catch(UnauthorizedAccessException){}
        }
        string defaultBase=Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
        if(!String.IsNullOrEmpty(defaultBase))roots.Add(Path.Combine(defaultBase,"Steam"));
        return roots.Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
    }
    internal static string Detect(){
        var games=new List<string>();
        foreach(var b in SteamBases()){
            var roots=new List<string>{b};
            try{
                string p=Path.Combine(Common.LocalFullPath(b),"steamapps","libraryfolders.vdf");
                Common.Anchors(p);
                if(File.Exists(p)){
                    string data=ReadBounded(p,4*1024*1024);
                    foreach(Match match in Regex.Matches(data,"(?im)^\\s*\"path\"\\s+\"([^\"\\r\\n]+)\"\\s*$")){
                        var actual=match.Groups[1].Value.Replace("\\\\","\\");
                        if(Common.DrivePathSyntax(actual))roots.Add(actual);
                    }
                }
            }catch(IOException){}catch(UnauthorizedAccessException){}catch(InvalidOperationException){}
            foreach(var root in roots.Distinct(StringComparer.OrdinalIgnoreCase)){
                try{
                    var game=Registered(Path.Combine(Common.LocalFullPath(root),"steamapps","common","HOOD"));
                    string exe=Path.Combine(game,"HOOD.exe");Common.Anchors(exe);
                    if(File.Exists(exe))games.Add(game);
                }
                catch(IOException){}catch(UnauthorizedAccessException){}catch(InvalidOperationException){}
            }
        }
        var unique=games.Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        return unique.Length==1?unique[0]:"";
    }
    internal static byte[] Config(string target){
        target=Common.Target(target);
        string script=Common.Join(target,"core/early_bootstrap.gd").Replace('\\','/');
        string cfg="; HOOD Modular permanent bootstrap v1\n[autoload_prepend]\nHoodLoader="+Common.Json.Serialize("*"+script)+"\n";
        return new UTF8Encoding(false).GetBytes(cfg);
    }
    static string ConfigHash(string target){using(var s=new MemoryStream(Config(target)))return Common.Hash(s);}
    internal static bool ExistingOwn(string target,string game){
        var p=Path.Combine(GamePath(game),"override.cfg");
        Common.Anchors(p);
        if(!File.Exists(p))return false;
        return new FileInfo(p).Length<=64*1024 && Common.Hash(p)==ConfigHash(target);
    }
    internal static string Check(string target,string game,Installed old){
        Quiet();
        game=Registered(game);
        Common.Anchors(Path.Combine(game,"mods"));
        if(old!=null&&!String.IsNullOrEmpty(old.game)&&!EqualsPath(old.game,game)){
            Common.Require(!ExistingOwn(target,old.game),"This installation already has a startup hook in a different Steam library. Recover/remove that hook first; no files were changed.");
        }
        var cfg=Path.Combine(game,"override.cfg");
        Common.Anchors(cfg);
        Common.Require(!Directory.Exists(cfg)&&(!File.Exists(cfg)||ExistingOwn(target,game)),"Another file owns override.cfg. Setup did not replace or merge it.");
        VerifyStock(game);
        return game;
    }
    internal static bool Attach(string target,string game){
        Quiet();
        game=Registered(game);string p=Path.Combine(game,"override.cfg"),modInbox=Path.Combine(game,"mods");
        Common.Anchors(p);Common.Anchors(modInbox);Directory.CreateDirectory(modInbox);Common.Anchors(modInbox);
        if(File.Exists(p)){
            Common.Require(ExistingOwn(target,game),"A foreign override.cfg appeared. Nothing was overwritten.");
            return false;
        }
        string staging=Path.Combine(game,".hood-modular-"+Guid.NewGuid().ToString("N")+".tmp");var bytes=Config(target);bool own=false;
        try {
            Common.Anchors(staging);using(var f=new FileStream(staging,FileMode.CreateNew,FileAccess.Write,FileShare.None)){own=true;f.Write(bytes,0,bytes.Length);f.Flush(true);}
            Quiet();Common.Anchors(p);File.Move(staging,p);return true;
        }finally{if(own&&File.Exists(staging)){Common.Anchors(staging);if(Common.Hash(staging)==ConfigHash(target))File.Delete(staging);}}
    }
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern SafeFileHandle CreateFileW(string path,uint access,uint share,IntPtr security,uint open,uint flags,IntPtr template);
    [DllImport("kernel32.dll",SetLastError=true)]
    static extern bool SetFileInformationByHandle(SafeFileHandle h,int kind,ref byte info,uint size);
    internal static bool Recover(string target,string game){
        Quiet();game=GamePath(game);
        string p=Path.Combine(game,"override.cfg");Common.Anchors(p);
        Common.Require(!Directory.Exists(p),"A foreign directory occupies override.cfg. No change.");
        if(!File.Exists(p))return false;
        // Hold the exact file against replacement until disposition, including same-name races.
        using(SafeFileHandle h=CreateFileW(p,0x80010000,1,IntPtr.Zero,3,0x00200000,IntPtr.Zero)){
            Common.Require(!h.IsInvalid,"Could not open override.cfg safely; close HOOD and leave existing files untouched.");
            Common.Anchors(p);
            using(var f=new FileStream(h,FileAccess.Read)){
                Common.Require(f.Length<=64*1024 && Common.Hash(f)==ConfigHash(target),"This override.cfg is not the exact HOOD Mod Loader startup hook; it was left untouched.");
                byte one=1; if(!SetFileInformationByHandle(h,4,ref one,1))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            }
        }
        return true;
    }
    internal static void Uninstall(string target,string game){
        target=Common.Target(target);Quiet();
        var own=Ownership.Read(target);Common.Require(own!=null,"No recorded HOOD Mod Loader installation. Use Recover original to remove only the exact owned hook.");
        string bound=own.game;
        if(!String.IsNullOrEmpty(bound)){
            Common.Require(String.IsNullOrEmpty(game)||EqualsPath(GamePath(game),GamePath(bound)),"Select the Steam library recorded by this installation.");
            string sidecar=Path.Combine(GamePath(bound),"override.cfg");Common.Anchors(sidecar);
            if(ExistingOwn(target,bound))Recover(target,bound);
            else if(File.Exists(sidecar)){
                Common.Require(new FileInfo(sidecar).Length<=64*1024,"The startup hook was modified. Leave it untouched and ask its owner to review it.");
                string contents=File.ReadAllText(sidecar).Replace((char)92,'/');
                var ours=Common.Join(target,"core/early_bootstrap.gd").Replace((char)92,'/');
                Common.Require(contents.IndexOf("; HOOD Modular permanent bootstrap v1",StringComparison.OrdinalIgnoreCase)<0 && contents.IndexOf(ours,StringComparison.OrdinalIgnoreCase)<0,"A modified override.cfg still references this loader; it was left untouched. Ask its owner to disable it first.");
            }
        }else if(!String.IsNullOrEmpty(game)&&ExistingOwn(target,game)){Recover(target,game);}
        // Save state and backups are outside the package inventory; Steam mods is untouchable here.
        Ownership.Remove(target);
    }
}
}
