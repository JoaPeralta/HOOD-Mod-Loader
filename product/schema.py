"""Strict inert directory bundle reader. Only manifests run through this parser, never module scripts."""
import hashlib,json,os,re,stat
from pathlib import Path
from engine import BUILD,canon,digest,req,resource

ID=r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
VER=r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
EVENTS={"session.ready","hud.ready"}
GAME_VERSION="0.14.34.0"  # Product version belonging to engine.BUILD's certified stock tuple.
_GAME_PART=r"(?:0|[1-9][0-9]{0,5})"
GAME_VER=r"\.".join([_GAME_PART]*4)

def version_info(m,build=None,installed=None):
    """Declaration only; this deliberately does not check that module code works."""
    build=BUILD if build is None else build
    installed=GAME_VERSION if installed is None else installed
    declared=m.get("game_version")
    if declared is not None:
        a,b=tuple(map(int,declared.split("."))),tuple(map(int,installed.split(".")))
        relation="exact" if declared==installed else "older" if a<b else "newer" if a>b else "different"
        return {"declared":declared,"installed":installed,"relation":relation,"kind":"version"}
    builds=sorted(set(m["builds"]))
    relation="exact" if build in builds else "older" if builds[-1]<build else "newer" if builds[0]>build else "different"
    return {"declared":", ".join(map(str,builds)),"installed":str(build),"relation":relation,"kind":"build"}
def obj(pairs):
    result={}
    for k,v in pairs:req(k not in result,"Duplicate JSON key: "+k);result[k]=v
    return result
def readjson(b):return json.loads(b,object_pairs_hook=obj)
def plain(p):
    s=p.lstat();req(not getattr(s,"st_file_attributes",0)&0x400 and not p.is_symlink() and (stat.S_ISDIR(s.st_mode) or (stat.S_ISREG(s.st_mode) and s.st_nlink==1)),"Not a plain local path: "+str(p))
def validate(m):
    fields={"schema","id","version","name","builds","dependencies","resources","patches","generators","legacy_paths","hooks"}
    req(isinstance(m,dict) and fields<=set(m) and not set(m)-fields-{"author","description","game_version","multiplayer_config"} and type(m["schema"])==int and m["schema"]==1,"Unsupported/incomplete manifest v1")
    req(re.fullmatch(ID,m["id"]) and len(m["id"])<=48 and re.fullmatch(VER,m["version"]),"Invalid module id/version")
    if "game_version" in m:req(type(m["game_version"])==str and re.fullmatch(GAME_VER,m["game_version"]),"Invalid authored HOOD version; use four numeric components")
    for k,n in (("author",100),("description",700)):
        if k in m:req(type(m[k])==str and len(m[k])<=n and m[k].isprintable(),"Invalid display metadata: "+k)
    req(isinstance(m["name"],str) and len(m["name"])<=100 and m["name"].isprintable(),"Invalid display name")
    req(isinstance(m["builds"],list) and 0<len(m["builds"])<=32 and all(type(i)==int and 0<i<=0xffffffff for i in m["builds"] ),"Expected build IDs")
    req(isinstance(m["dependencies"],dict) and all(re.fullmatch(ID,k) and re.fullmatch(VER,v) for k,v in m["dependencies"].items()),"Dependencies require exact versions")
    if "multiplayer_config" in m:
        config=m["multiplayer_config"]
        req(type(config) is dict and len(config)<=64 and all(
            re.fullmatch(r"[a-z][a-z0-9_]{0,47}",key) and
            (type(value) is bool or type(value) is int and -(2**31)<=value<2**31)
            for key,value in config.items()),"Invalid multiplayer gameplay configuration")
    for f in ("resources","patches"):
        req(isinstance(m[f],dict),"Invalid "+f)
        for n,v in m[f].items():resource(n);resource(v)
    req(isinstance(m["legacy_paths"],list) and len(set(m["legacy_paths"]))==len(m["legacy_paths"]),"Invalid legacy path list")
    for n in m["legacy_paths"]:
        resource(n);req("/" in n and n.split("/")[0].lower() not in {"core","scripts","hood_loader","mods","addons","scenes"} and (n in m["resources"] or any(isinstance(g,dict) and g.get("target")==n for g in m["generators"])),"Unexpected legacy alias")
    req(isinstance(m["generators"],list) and isinstance(m["hooks"],list),"Expected generator and hook lists")
    for h in m["hooks"]:
        req(isinstance(h,dict) and set(h)=={"event","script","method"} and h["event"] in EVENTS and re.fullmatch("[a-z][a-z0-9_]{0,63}",h["method"]),"Invalid hook")
        resource(h["script"])
    req(len({(h["event"],h["script"],h["method"]) for h in m["hooks"]})==len(m["hooks"]),"Duplicate subscription")
def snapshot(d,archive_id=None):
    plain(d);req(d.is_dir(),"Expected unpacked module folder: "+d.name)
    files={};seen=set();stack=[d];size=0
    while stack:
        parent=stack.pop()
        for p in sorted(parent.iterdir()):
            plain(p);n=p.relative_to(d).as_posix();resource(n);req(n.lower() not in seen,"Case-insensitive collision in "+d.name);seen.add(n.lower())
            req(len(seen)<=1024 and len(n.split("/"))<=12,"Module exceeds entry/depth limit")
            if p.is_dir():stack.append(p);continue
            size+=p.stat().st_size;req(size<=32*1024*1024 and p.stat().st_size<=12*1024*1024,"Module exceeds size limit")
            req(p.suffix.lower() in {".json",".gd",".tres",".tscn",".svg",".png",".wav",".ogg"},"No native libraries, archives or executables: "+n)
            files[n]=p.read_bytes()
    req("mod.json" in files,"Missing mod.json in "+d.name)
    m=readjson(files["mod.json"]);validate(m);req((archive_id or d.name)==m["id"],"Module folder must match manifest ID")
    req(set(files)=={"mod.json",*m["resources"].values(),*m["patches"].values()},"Unreferenced/missing resource in "+d.name)
    m["_digest"]=digest(canon({n:digest(b) for n,b in sorted(files.items())}));m["_files"]=files;return m
def discover(root):
    plain(root);found={};errors=[]
    for d in sorted(root.iterdir(),key=lambda p:p.name.lower()):
        try:
            m=snapshot(d);req(m["id"] not in found,"Duplicate module id");found[m["id"]]=m
        except (OSError,ValueError,TypeError,KeyError,RecursionError) as e:errors.append(f"{d.name}: {e}")
    return found,errors
def resolve(found,roots,trust):
    order=[];stack=[];done=set()
    def visit(mid):
        req(mid in found,"Missing module: "+mid)
        if mid in done:return
        req(mid not in stack,"Dependency cycle: "+" -> ".join(stack+[mid]))
        m=found[mid]  # Authored game version is advisory; require exact integrity and dependencies below.
        req(trust.get(mid)==m["_digest"],"Explicit content trust required: "+mid+" "+m["_digest"]);stack.append(mid)
        for dep,v in sorted(m["dependencies"].items()):
            req(dep in found and found[dep]["version"]==v,f"{mid} requires {dep} == {v}");visit(dep)
        stack.pop();done.add(mid);order.append(m)
    for mid in sorted(set(roots)):visit(mid)
    return order

