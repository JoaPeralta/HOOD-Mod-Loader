"""Explicit installs only: inert validation, bounded extraction, no archive execution."""
import hashlib,os,re,stat,tempfile,zipfile,uuid
from pathlib import Path
import guard as g, schema as s
from engine import req,resource

def registry():
    result={};errors=[]
    if g.DATA.exists():req(g.safe(g.DATA/"owner.txt").read_bytes()==g.MARK,"Foreign private directory")
    for folder in [g.safe(g.DATA/"mods")]:
        if not folder.exists():continue
        found,issues=s.discover(folder);errors+=issues
        for k,m in found.items():
            req(k not in result,"Ambiguous duplicate package ID across mod directories: "+k);result[k]=m
    return result,errors
def extract(zpath,root):
    g.check_anchor(zpath);req(zpath.is_file() and zpath.stat().st_size<=40*1024**2,"Invalid/oversized ZIP")
    with zipfile.ZipFile(zpath) as z:
        entries=z.infolist();req(0<len(entries)<=1024,"Invalid archive entry count");names=set();prefixes={};total=0
        for i in entries:
            name=i.filename[:-1] if i.is_dir() else i.filename;resource(name)
            req(name.lower() not in names and len(name.split("/"))<=12,"Duplicate or excessively deep archive path");names.add(name.lower())
            parts=name.split("/")
            for k in range(1,len(parts)+1):
                prefix="/".join(parts[:k]);req(prefixes.setdefault(prefix.lower(),prefix)==prefix,"Inconsistent archive path casing")
            kind=stat.S_IFMT(i.external_attr>>16)
            req(kind in (0,stat.S_IFREG,stat.S_IFDIR) and not i.flag_bits&1 and not i.external_attr&0x400,"Links, reparse points and encrypted entries are not supported")
            total+=i.file_size;req(total<=32*1024**2 and i.file_size<=12*1024**2,"Archive exceeds unpacked size limit")
            dest=g.safe(root/name)
            if i.is_dir():dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as src,dest.open("xb") as out:
                remaining=i.file_size
                while remaining:
                    b=src.read(min(65536,remaining));req(b,"Truncated ZIP member");out.write(b);remaining-=len(b)
                req(not src.read(1),"Expanded size mismatch")
    children=list(root.iterdir());req(len(children)==1 and children[0].is_dir(),"ZIP must contain one module-ID directory");return children[0],s.snapshot(children[0])
def archive_target(mid,h):
    dest=g.safe(g.DATA/"module-backups"/mid/h)
    if dest.exists():
        req(s.snapshot(dest,mid)["_digest"]==h,"Existing archive contains different bytes; refused")
        # Preserve both recognized copies without clobbering unrelated data.
        dest=g.safe(g.DATA/"duplicate-archives"/mid/(h+"-"+uuid.uuid4().hex))
    dest.parent.mkdir(parents=True,exist_ok=True);return dest
def install(path):
    user=g.safe(g.DATA/"mods");user.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=g.DATA) as tmp:
        d,m=extract(Path(path).absolute(),Path(tmp));mid=m["id"]
        req(not (g.ROOT/"mods"/mid).exists(),"Bundled module is part of the loader release; cannot shadow it")
        dest=g.safe(user/mid);prev=None
        if dest.exists():
            prior=s.snapshot(dest)
            if prior["_digest"]==m["_digest"]:print("Identical package already installed");return
            prev=archive_target(mid,prior["_digest"])
            prev.parent.mkdir(parents=True,exist_ok=True);dest.rename(prev)
        matching=g.safe(g.DATA/"module-backups"/mid/m["_digest"])
        try:
            if matching.exists():
                req(s.snapshot(matching,mid)["_digest"]==m["_digest"],"Archived content mismatch")
                matching.rename(dest)
            else:d.rename(dest)
        except BaseException:
            if prev and not dest.exists():prev.rename(dest)
            raise
        print("Stored inert package",mid,m["_digest"],"; review and trust new content explicitly")
def remove(mid):
    req(isinstance(mid,str) and re.fullmatch(s.ID,mid),"Invalid module ID")
    p=g.safe(g.DATA/"mods"/mid);m=s.snapshot(p);dest=archive_target(mid,m["_digest"])
    p.rename(dest);print("Archived package; saves and graph locks preserved")
def restore(mid,h):
    req(isinstance(mid,str) and re.fullmatch(s.ID,mid) and re.fullmatch(r"[a-f0-9]{64}",h or ""),"Provide exact ID and package fingerprint")
    p=g.safe(g.DATA/"module-backups"/mid/h);dest=g.safe(g.DATA/"mods"/mid);req(not dest.exists(),"Archive current package first")
    # Backup directory name is the hash, not the module ID; validate in original layout after moving, roll back on error.
    p.rename(dest)
    try:req(s.snapshot(dest)["_digest"]==h,"Archive differs from expected fingerprint")
    except BaseException:dest.rename(p);raise
    print("Restored inert package; existing trust must still match")

