"""Trusted stock reader and deterministic resource composition. No module Python execution."""
import bisect, hashlib, json, os, re, struct, zipfile
from pathlib import Path
from core import gdtext, finish

BUILD=27172461
LOADER_VERSION="1.5.0-dev"
FILES={"HOOD.pck":"99ddf08ba6aa957a9a604cb36e77c8abdd325502dc247c93bf9a6a688f1f4bf4","HOOD.exe":"388316f7ce4d790b9b25e3f8354035da689fea6e454cf5f164acae4b7b06603e","steam_api64.dll":"8de54d32508e216c9135b8bf025749243d44e404c1c22a8e5fe35acecabe7a9c","libgodotsteam.windows.template_debug.x86_64.dll":"f45768d1bfc01eb4d97c317d24ed5dd2f95b1fb69b2c305fcf9b4d94850b4484","libgodotsteam.windows.template_release.x86_64.dll":"7587b66cfc5a3ff4b5f8aadcc2f2050507576fb4f4d84dd333b1243d302b01e3"}
def req(ok,msg):
    if not ok: raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def resource(n):
    req(isinstance(n,str) and len(n)<210 and n.isascii() and all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*",part) and not part.endswith(".") and part.split(".")[0].upper() not in {"CON","PRN","AUX","NUL","CONIN$","CONOUT$",*(f"{p}{i}" for p in ("COM","LPT") for i in range(1,10))} for part in n.split("/")),"Illegal resource path: "+str(n));return n
class Pack:
    def __init__(self,path):
        self.path=path;self.idx={}
        with path.open("rb") as f:
            req(f.read(24)==struct.pack("<4sIIIII",b"GDPC",4,4,7,2,2),"Unsupported PCK format")
            self.base,at=struct.unpack("<QQ",f.read(16));f.seek(at)
            for _ in range(int.from_bytes(f.read(4),"little")):
                name=f.read(int.from_bytes(f.read(4),"little")).rstrip(b"\0").decode()
                o,s,h,flags=struct.unpack("<QQ16sI",f.read(36));req(not flags and name not in self.idx,"Unsupported PCK entry");self.idx[name]=(o,s,h)
    def read(self,n):
        o,s,h=self.idx[n]
        with self.path.open("rb") as f:f.seek(self.base+o);b=f.read(s)
        req(hashlib.md5(b).digest()==h,"Damaged PCK entry: "+n);return b
def reconstruct(text,recipe):
    req(recipe.keys()=={"target","base","result","edits"} and digest(text.encode())==recipe["base"],"Unrecognized stock source "+recipe["target"])
    compiled=[];expanded=0
    req(isinstance(recipe["edits"],list) and len(recipe["edits"])<=2500,"Too many native edits")
    for left,right,parts in recipe["edits"]:
        req(type(left)==int and type(right)==int and 0<=left<=right<=len(text) and (not compiled or left>compiled[-1][1]),"Invalid/overlapping edit")
        req(isinstance(parts,list) and len(parts)<=15000,"Excessive recipe expansion")
        chunk=[]
        for op in parts:
            if isinstance(op,str):expanded+=len(op);req(expanded<=4_000_000,"Excessive expanded script");chunk.append(op)
            else:
                req(isinstance(op,list) and len(op)==2 and all(type(i)==int for i in op) and 0<=op[0]<op[1]<=len(text),"Invalid stock span")
                expanded+=op[1]-op[0];req(expanded<=4_000_000,"Excessive expanded script");chunk.append(text[op[0]:op[1]])
        compiled.append((left,right,"".join(chunk)))
    result=apply(text,compiled)
    req(digest(result.encode())==recipe["result"],"Reconstructed script mismatch: "+recipe["target"]);return compiled
def apply(src,edits):
    for a,b,rep in reversed(edits):src=src[:a]+rep+src[b:]
    return src
GUARDS={"scripts/ui/main_menu.gd","scripts/ui/menu_save_slots_window.gd","scripts/autoload/save_game.gd","scripts/boot.gd","scripts/ui/menu_play_window.gd","scripts/autoload/net_manager.gd","scripts/autoload/achievements.gd"}
OVERLAY_ASSETS=("gate.tscn","gate.gd","bus.gd","menu.gd","visual_probe.gd","native_boot.gd","native_solo.gd","native_ui.gd","native_save.gd")
CORE_RECIPES=frozenset("achievements boot hud_observer main_menu menu_play_window net_manager save-commit slot-picker".split())
def multiplayer_base(modules,platform,game_version):
    """Describe the exact running resolution; absence of a config declaration is unknown."""
    if any("multiplayer_config" not in m for m in modules):
        return ""
    return digest(canon({
        "format":"hood-multiplayer-content-v1",
        "game":{"version":game_version,"build":BUILD,"stock":FILES["HOOD.pck"]},
        "loader":{"version":LOADER_VERSION,"platform":platform},
        "modules":[{"id":m["id"],"version":m["version"],"sha256":m["_digest"],
                    "dependencies":m["dependencies"],"settings":m["multiplayer_config"]}
                   for m in modules],
    }))

def render(root,stock,modules,assets,compatibility_base):
    # Modules are ordered verified snapshots, not file names reopened from mutable install folders.
    out=dict(assets); owners={k.lower():"platform" for k in out}; writes={};hooks=[]; footprint={}
    stock_lower={n.lower() for n in stock.idx}
    def add(n,b,owner,replace=False):
        resource(n);key=n.lower();req(key not in owners,"Resource collision: "+n+" ("+str(owners.get(key))+" / "+owner+")")
        if not replace:req(key not in stock_lower,"Overwrites a stock resource: "+n)
        owners[key]=owner;out[n]=b
    recipes=sorted((root/"core/recipes").glob("*.json"))
    req({recipe.stem for recipe in recipes}==CORE_RECIPES,"Native integration recipes are incomplete")
    for n in recipes:
        d=json.loads(n.read_bytes());writes.setdefault(d["target"],[]).append(("platform",d))
    for m in modules:
        mid=m["id"];blob=m["_files"];footprint[mid]=[]
        for n,f in m["resources"].items():
            req(n.startswith("mods/"+mid+"/") or n in m["legacy_paths"],"Undeclared namespace: "+n)
            req(n.split("/")[0] not in {"core","scripts","hood_loader"} and n.endswith((".gd",".tscn",".tres",".svg",".png",".wav",".ogg")),"Reserved/unsupported resource: "+n)
            add(n,blob[f],mid);footprint[mid].append(n)
        for target,ref in m["patches"].items():
            resource(target);req(target.startswith("scripts/") and target.endswith(".gd") and target not in GUARDS and not target.startswith("scripts/autoload/") and target+"c" in stock.idx,"Reserved or unknown native patch: "+target)
            d=json.loads(blob[ref]);req(d["target"]==target,"Recipe target mismatch")
            writes.setdefault(target,[]).append((mid,d));footprint[mid].append(target)
        for spec in m["generators"]:
            req(set(spec)=={"kind","target","first","second"} and spec["kind"]=="bc1-livery-v1" and spec["target"].endswith(".tres") and (spec["target"] in m["legacy_paths"] or spec["target"].startswith("mods/"+mid+"/")) and all(spec[k] in stock.idx and spec[k].lower().endswith(".ctex") for k in ("first","second")),"Unsupported asset recipe")
            add(spec["target"],finish.bake(stock.read,spec["first"],spec["second"]),mid);footprint[mid].append(spec["target"])
        for h in m["hooks"]:
            req(h["script"] in m["resources"] and h["script"].startswith("mods/"+mid+"/") and h["script"].endswith(".gd"),"Hook script must be owned by "+mid)
            hooks.append(dict(h,owner=mid))
    for target,group in sorted(writes.items()):
        req(target+"c" in stock.idx and target+".remap" in stock.idx,"Native target not exported: "+target)
        source=gdtext.to_source(stock.read(target+"c"));edits=[];claims={}
        method_pos=[(m.start(),m.group(1)) for m in re.finditer(r"(?m)^(?:static )?func (\w+)\(",source)]
        symbols={}
        for owner,recipe in group:
            for a,b,repl in reconstruct(source,recipe):
                for symbol in re.findall(r"(?m)^(?:static )?(?:func|var|const|class|signal) (\w+)",repl):
                    req(symbol not in symbols or symbols[symbol]==owner,f"Conflicting declaration {target}::{symbol}")
                    symbols[symbol]=owner
                names={name for pos,name in method_pos if a<=pos<b}
                names.add(next((name for pos,name in reversed(method_pos) if pos<=a),"<globals>"))
                for name in names:
                    req(name not in claims or claims[name]==owner,f"Overlapping method {target}::{name}: {claims.get(name)} / {owner}")
                    claims[name]=owner
                edits.append((a,b,repl,owner))
        edits.sort(key=lambda x:(x[0],x[1],x[3]))
        for l,r in zip(edits,edits[1:]):req(l[1]<=r[0] and l[0]!=r[0],f"Overlapping native edits at {target}: {l[3]} / {r[3]}")
        add(target,apply(source,[(a,b,v) for a,b,v,_ in edits]).encode(),"composed")
        add(target+".remap",f'[remap]\npath="res://{target}"\n'.encode(),"composed",True)
    add("hood_loader/session.json",canon({"hooks":hooks,"modules":[m["id"] for m in modules],"compatibility_base":compatibility_base,"native":sorted(writes),"save_header":{"format":"hood-modular.slot","schema":1,"modules":[{"module_id":m["id"],"version":m["version"]} for m in modules]}}),"platform")
    return out,footprint
def write_zip(path,payloads):
    with zipfile.ZipFile(path,"x") as z:
        for n,b in sorted(payloads.items()):
            info=zipfile.ZipInfo(n);info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)

