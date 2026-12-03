"""Find actual local Steam library manifests. Never start a client, infer ownership, or edit Steam."""
import os,re
from pathlib import Path
import guard as g
from engine import BUILD,req
from local_paths import require_local
def libraries():
    roots=[os.path.join(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"),"Steam")]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam") as k:roots.insert(0,winreg.QueryValueEx(k,"SteamPath")[0])
    except (OSError,ImportError):pass
    ordered=[]
    scanned=set()
    for raw in roots:
        try:
            base=require_local(raw)
            if base in scanned:continue
            scanned.add(base);g.check_anchor(base)
            if base not in ordered:ordered.append(base)
            vf=base/"steamapps/libraryfolders.vdf"
            g.check_anchor(vf)
            if vf.is_file():
                req(vf.stat().st_size<4*1024**2,"Oversized Steam library registry")
                for v in re.findall(r'(?im)^\s*"(?:path|[0-9]+)"\s+"([^"\r\n]+)"\s*$',vf.read_text(encoding="utf-8-sig",errors="strict")):
                    try:
                        p=require_local(v.replace("\\\\","\\"))
                        g.check_anchor(p)
                        if p not in ordered:ordered.append(p)
                    except (TypeError,ValueError,OSError):continue
        except (TypeError,ValueError,OSError):continue
    return ordered
def locate(explicit=None):
    saved=g.read(g.DATA/"game-location.json",{})
    candidates=[explicit] if explicit else ([saved["path"]] if saved.get("path") else [])+[p/"steamapps/common/HOOD" for p in libraries()]
    for raw in candidates:
        try:
            p=require_local(raw)
            if (p.name.lower(),p.parent.name.lower(),p.parent.parent.name.lower())!=("hood","common","steamapps"):continue
            manifest=p.parent.parent/"appmanifest_5165390.acf"
            exe=p/"HOOD.exe"
            for item in (p,manifest,exe):g.check_anchor(item)
            if not manifest.is_file() or not exe.is_file():continue
            req(manifest.stat().st_size<4*1024**2,"Oversized Steam application manifest")
            m=manifest.read_text()
            if re.search(r'"appid"\s+"5165390"',m) and re.search(r'"installdir"\s+"HOOD"',m,re.I):
                g.STEAM=p;return p
        except (TypeError,ValueError,OSError):
            if explicit:raise
    raise ValueError("HOOD was not found in your Steam libraries. Choose the installed HOOD folder.")

