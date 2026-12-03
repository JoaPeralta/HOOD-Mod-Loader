"""Passively inspect user ZIPs; no module import, callbacks, trust changes or code execution."""
import json,re,tempfile
from pathlib import Path
import guard as g,schema as s,packages
from engine import canon,req,sha
def inbox():
    p=g.STEAM/"mods";g.check_anchor(p)
    if p.exists():req(p.is_dir(),"Expected a plain mods folder beside HOOD.exe")
    return p
def zip_paths():
    folder=inbox()
    if not folder.exists():return []
    return [p for p in sorted(folder.iterdir()) if p.suffix.lower()==".zip"]

def sync():
    paths=zip_paths()
    req(len(paths)<=100,"At most 100 ZIPs can be scanned at once")
    state={};problems=[];counts={};rows=[]
    old=g.read(g.DATA/"inbox-index.json",{})
    for path in paths:
        try:
            g.check_anchor(path);req(path.stat().st_size<=40*1024**2,"Oversized ZIP");h=sha(path)
            with tempfile.TemporaryDirectory(dir=g.DATA) as tmp:
                _,m=packages.extract(path,Path(tmp));mid=m["id"];finger=m["_digest"]
            req(sha(path)==h,"Archive changed while scanning");counts[mid]=counts.get(mid,0)+1;rows.append((mid,path,h,finger))
        except Exception as err:problems.append({"name":path.name,"message":str(err)})
    for mid,path,h,finger in rows:
        if counts[mid]!=1:problems.append({"name":path.name,"message":"Duplicate module ID: "+mid});continue
        dest=g.safe(g.DATA/"mods"/mid)
        if dest.exists():
            current=s.snapshot(dest,mid)
            if current["_digest"]!=finger and not (mid in old and old[mid]["digest"]==current["_digest"]):
                problems.append({"name":path.name,"message":"Another managed package owns this ID: "+mid});continue
        if not dest.exists() or s.snapshot(dest,mid)["_digest"]!=finger:packages.install(path)
        req(s.snapshot(dest,mid)["_digest"]==finger,"Package changed during import")
        state[mid]={"file":path.name,"zip":h,"digest":finger}
    for mid,row in old.items():
        if mid in state:continue
        dest=g.safe(g.DATA/"mods"/mid)
        if dest.exists() and s.snapshot(dest,mid)["_digest"]==row["digest"]:packages.remove(mid)
    g.atomic(g.DATA/"inbox-index.json",canon(state));g.atomic(g.DATA/"inbox-issues.json",canon(problems))
    return problems
def snapshot():
    """Return only staged packages still owned by this scan of Steam's mods inbox."""
    root=inbox();index=g.read(g.DATA/"inbox-index.json",{});found={}
    req(isinstance(index,dict),"Invalid ZIP inbox index")
    for mid,row in index.items():
        req(type(mid)==str and re.fullmatch(s.ID,mid) and isinstance(row,dict),"Invalid ZIP inbox entry")
        file=row.get("file")
        req(type(file)==str and Path(file).name==file and Path(file).suffix.lower()==".zip","Invalid ZIP inbox entry path")
        z=root/file;g.check_anchor(z)
        if not z.is_file() or sha(z)!=row.get("zip"):continue  # A copy/replacement raced the scan.
        dest=g.safe(g.DATA/"mods"/mid);module=s.snapshot(dest,mid)
        req(module["_digest"]==row.get("digest"),"Cached ZIP content differs from the approved scan: "+mid)
        found[mid]=module
    return found
def catalog():
    """Deprecated private setup hook: the installer creates an empty inbox."""
    return inbox()

def activation(found,desired,trust):
    """Keep desired roots on disk; filter only the active graph until approval/repair."""
    eligible=[];warnings=[]
    for mid in sorted(set(desired)):
        name=found.get(mid,{}).get("name",mid)
        try:s.resolve(found,[mid],trust)
        except ValueError as err:
            msg=str(err)
            if msg.startswith("Explicit content trust required: "):
                module=msg.split()[4]
                label=found.get(module,{}).get("name",module)
                # No fingerprints in the normal user's UI.
                msg="Approval required: "+label
            warnings.append({"name":name,"message":msg});continue
        eligible.append(mid)
    return eligible,warnings

def evaluate(found,roots,trust):
    """Legacy development launcher entry point; never call this to persist desired roots."""
    import loader
    clean,_=activation(found,roots,trust)
    loader.assemble(found,clean,trust)
    return clean,[mid for mid in roots if mid not in clean]