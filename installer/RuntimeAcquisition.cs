using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Net.Cache;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace HoodShell {
internal static class RuntimeDownload {
    internal const string Url="https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip";
    internal const int Size=12619664;
    const int TotalTimeout=90000, InactivityTimeout=20000;

    internal static byte[] Fetch(Action<int> progress){
        // The legacy inbox compiler does not set a modern target-framework default.
        // This setting is process-scoped; certificate validation and OS policy stay intact.
        ServicePointManager.SecurityProtocol=SecurityProtocolType.SystemDefault;
        var request=(HttpWebRequest)WebRequest.Create(Url);
        request.Method="GET";
        request.AllowAutoRedirect=false;
        request.Timeout=InactivityTimeout;
        request.ReadWriteTimeout=InactivityTimeout;
        request.CachePolicy=new RequestCachePolicy(RequestCacheLevel.NoCacheNoStore);
        request.AutomaticDecompression=DecompressionMethods.None;
        request.UseDefaultCredentials=false;
        request.PreAuthenticate=false;
        if(progress!=null)progress(0);
        using(var deadline=new Timer(_=>request.Abort(),null,TotalTimeout,Timeout.Infinite)) {
            try {
                using(var response=(HttpWebResponse)request.GetResponse()) {
                    Common.Require(response.StatusCode==HttpStatusCode.OK &&
                        String.Equals(response.ResponseUri.AbsoluteUri,Url,StringComparison.Ordinal),
                        "Python.org did not return the expected archive. No files were installed; retry with Install / Update.");
                    Common.Require(response.ContentLength<0 || response.ContentLength==Size,
                        "Python.org returned an unexpected archive size. No files were installed; retry with Install / Update.");
                    using(var body=response.GetResponseStream())return ReadBody(body,Size,progress);
                }
            } catch(WebException error) {
                throw new IOException("Could not download the required Python runtime from python.org. Check your internet connection and select Install / Update to retry. No files were installed.",error);
            } catch(IOException error) {
                throw new IOException("The Python runtime download did not finish. Check your internet connection and select Install / Update to retry. No files were installed.",error);
            }
        }
    }
    internal static byte[] ReadBody(Stream input,int length,Action<int> progress){
        var data=new byte[length];
        int offset=0,reported=0;
        if(progress!=null)progress(0);
        while(offset<data.Length){
            int count=input.Read(data,offset,Math.Min(65536,data.Length-offset));
            if(count==0)throw new IOException("The runtime response ended before the expected size.");
            offset+=count;
            int pct=(int)(100L*offset/data.Length);
            if(pct>reported && pct<100){reported=pct;if(progress!=null)progress(pct);}
        }
        if(input.ReadByte()!=-1)throw new IOException("The runtime response exceeded the expected size.");
        if(progress!=null)progress(100);
        return data;
    }
}

internal sealed class RuntimeFiles {
    internal const string ArchiveSha="90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159";
    internal const string CacheName="python-cache-3.14.10-amd64.zip";
    const string UpstreamPthSha="2ed7ccda80e9e28ab5877902a9a325586c8a7b7b3e6731d944565bee082e216c";
    const string Pth="python314._pth";
    const long MemberMax=32L*1024*1024, RuntimeMax=64L*1024*1024, CacheMax=32L*1024*1024;
    readonly string installed,cache;
    readonly Dictionary<string,string> expected;
    readonly byte[] pth;

    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
    static extern uint GetFinalPathNameByHandleW(SafeFileHandle handle,StringBuilder path,uint capacity,uint flags);

    internal RuntimeFiles(string target,Dictionary<string,string> expected,byte[] pth){
        installed=Path.Combine(target,"runtime");
        cache=Path.Combine(target+" - Private",CacheName);
        this.expected=expected;this.pth=pth;
    }
    internal Dictionary<string,byte[]> Acquire(Func<Action<int>,byte[]> download,Action<int> progress){
        var result=TryRead(ReadInstalled);
        // An Install always establishes a backup copy so that Backups also works after uninstall.
        var cached=(result==null || download!=null)?TryRead(ReadCache):null;
        if(result==null)result=cached;
        if(result==null){
            Common.Require(download!=null,"No verified local Python runtime is available. Run Install / Update first to set up or repair the runtime. Backups never downloads it.");
            byte[] archive=download(progress);
            if(progress!=null)progress(-1);
            Common.Require(archive!=null && archive.Length==RuntimeDownload.Size && Hash(archive)==ArchiveSha,
                "The downloaded Python runtime failed SHA-256 verification. No files were installed; select Install / Update to retry.");
            result=ReadZip(archive,true);
        }
        if(download!=null && cached==null)WriteCache(result);
        return result;
    }
    static Dictionary<string,byte[]> TryRead(Func<Dictionary<string,byte[]>> read){
        try{return read();}
        catch(InvalidDataException){return null;}
        catch(IOException){return null;}
        catch(UnauthorizedAccessException){return null;}
        catch(InvalidOperationException){return null;}
    }
    internal static string Hash(byte[] bytes){using(var s=new MemoryStream(bytes,false))return Common.Hash(s);}
    internal static byte[] ReadExact(Stream stream,long length){
        Common.Require(length>0 && length<=MemberMax,"Empty or oversized Python runtime file.");
        var bytes=new byte[(int)length];
        int offset=0;
        while(offset<bytes.Length){
            int read=stream.Read(bytes,offset,bytes.Length-offset);
            Common.Require(read>0,"A Python runtime file was truncated.");
            offset+=read;
        }
        Common.Require(stream.ReadByte()==-1,"A Python runtime file exceeded its expected size.");
        return bytes;
    }
    static byte[] SnapshotLocalFile(string input,long max){
        string path=Common.LocalFullPath(input);Common.Anchors(path);
        using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read)){
            var final=new StringBuilder(32768);
            uint n=GetFinalPathNameByHandleW(file.SafeFileHandle,final,(uint)final.Capacity,0);
            Common.Require(n>0 && n<final.Capacity && String.Equals(final.ToString(),@"\\?\"+path,StringComparison.OrdinalIgnoreCase),
                           "A Python runtime file is not at its verified local path.");
            Common.Anchors(path);
            var length=file.Length;
            Common.Require(length<=max,"A Python runtime file is oversized.");
            return ReadExact(file,length);
        }
    }
    Dictionary<string,byte[]> ReadInstalled(){
        Common.Anchors(installed);
        if(!Directory.Exists(installed))return null;
        long total=0;
        var result=new Dictionary<string,byte[]>(StringComparer.Ordinal);
        foreach(var item in expected){
            byte[] data=SnapshotLocalFile(Common.Join(installed,item.Key),Math.Min(MemberMax,RuntimeMax-total));
            total+=data.LongLength;
            Common.Require(Hash(data)==item.Value,"An installed Python runtime file failed verification.");
            result.Add(item.Key,data);
        }
        return result;
    }
    Dictionary<string,byte[]> ReadCache(){
        Common.Anchors(cache);
        return File.Exists(cache)?ReadZip(SnapshotLocalFile(cache,CacheMax),false):null;
    }
    Dictionary<string,byte[]> ReadZip(byte[] bytes,bool upstream){
        var result=new Dictionary<string,byte[]>(StringComparer.Ordinal);
        var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        long total=0;
        using(var body=new MemoryStream(bytes,false))
        using(var zip=new ZipArchive(body,ZipArchiveMode.Read)){
            Common.Require(zip.Entries.Count==expected.Count,"Unexpected Python runtime archive inventory.");
            foreach(var entry in zip.Entries){
                string name=entry.FullName,hash;
                Common.Require(expected.TryGetValue(name,out hash) && seen.Add(name),"Unexpected or duplicate Python runtime archive entry.");
                Common.Require(entry.Length<=MemberMax && entry.Length<=RuntimeMax-total,"Unexpected Python runtime archive size.");
                total+=entry.Length;
                byte[] data;
                using(var input=entry.Open())data=ReadExact(input,entry.Length);
                Common.Require(Hash(data)==(upstream && name==Pth?UpstreamPthSha:hash),"A Python runtime file failed verification.");
                result.Add(name,upstream && name==Pth?pth:data);
            }
        }
        return result;
    }
    void WriteCache(Dictionary<string,byte[]> snapshot){
        string folder=Path.GetDirectoryName(cache);
        Common.Anchors(cache);Directory.CreateDirectory(folder);Common.Anchors(cache);
        string stage=Common.Join(folder,".hood-python-"+Guid.NewGuid().ToString("N")+".tmp");
        bool created=false;
        try{
            using(var output=new FileStream(stage,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                created=true;
                using(var zip=new ZipArchive(output,ZipArchiveMode.Create,true)){
                    foreach(var item in snapshot){
                        var entry=zip.CreateEntry(item.Key,CompressionLevel.Optimal);
                        using(var contents=entry.Open())contents.Write(item.Value,0,item.Value.Length);
                    }
                }
                Common.Require(output.Length<=CacheMax,"The verified Python cache is oversized.");
                output.Flush(true);
            }
            Common.Anchors(stage);Common.Anchors(cache);
            if(File.Exists(cache))File.Replace(stage,cache,null);
            else File.Move(stage,cache);
            created=false;
        } finally {
            if(created){Common.Anchors(stage);if(File.Exists(stage))File.Delete(stage);}
        }
    }
}
}
