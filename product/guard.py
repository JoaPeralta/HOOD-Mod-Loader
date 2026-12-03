"""Local, isolated Windows lifecycle. Never writes to a source game, module or live save."""
import contextlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
from engine import BUILD,FILES,canon,digest,req,sha
from schema import plain
from local_paths import check_anchors
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/(ROOT.name+" - Private")
GAME=DATA/"game"
STEAM=Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))/"Steam/steamapps/common/HOOD"
MARK=b"HOOD PRIVATE LOADER V1\n"
def check_anchor(p):
    check_anchors(p)
def safe(p):
    p=Path(p).absolute();req(".." not in p.parts and p.is_relative_to(DATA),"Path outside private data");check_anchor(p);return p
def tree(p):
    stack=[safe(p)]
    while stack:
        p=stack.pop()
        if os.path.lexists(p):
            plain(p)
            if p.is_dir():stack.extend(p.iterdir())
def atomic(p,b):
    p=safe(p);p.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:Path(tmp).unlink(missing_ok=True)
def private():
    protected=[os.environ.get(k) for k in ("APPDATA","LOCALAPPDATA","OneDrive","OneDriveConsumer","OneDriveCommercial","ProgramFiles","ProgramFiles(x86)")]
    for path in (DATA,ROOT):
        check_anchor(path)
        req(not any(x.lower() in ("steamapps","userdata","steam","saves") for x in path.parts),"Unpack the loader outside Steam and save folders")
        req(not any(path.is_relative_to(Path(x).absolute()) for x in protected if x),"Unpack outside program, profile-data and sync directories")
        req(path!=STEAM and not path.is_relative_to(STEAM) and not STEAM.is_relative_to(path),"Loader and Steam paths must be independent")
    safe(DATA)
    if not DATA.exists():
        DATA.mkdir()
        atomic(DATA/"owner.txt",MARK)
    req(safe(DATA/"owner.txt").read_bytes()==MARK,"Unknown private directory; refusing access")
def read(p,default=None):
    p=safe(p);return json.loads(p.read_bytes()) if p.exists() else default
@contextlib.contextmanager
def lock():
    import msvcrt
    private()
    with safe(DATA/"manager.lock").open("a+b") as f:
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
def verify_steam():
    manifest=STEAM.parent.parent/"appmanifest_5165390.acf"
    check_anchor(STEAM);check_anchor(manifest);m=manifest.read_text()
    def field(name):
        vals=re.findall(r'"'+name+r'"\s+"([0-9]+)"',m,re.I)
        req(len(vals)==1,"Missing or ambiguous Steam app manifest field: "+name)
        return int(vals[0])
    req(field("appid")==5165390,"Steam manifest does not belong to HOOD")
    installed=field("buildid");state=field("StateFlags")
    req(state==4,f"Steam installation is incomplete or updating (state {state}, installed build {installed}, required build {BUILD}). Finish the update in Steam before retrying.")
    req(installed==BUILD,f"Unsupported HOOD build: installed {installed}, required {BUILD}. Use the loader made for the installed build; do not retry this one.")
    verify_files(STEAM)
def verify_files(p):
    for n,h in FILES.items():plain(p/n);req(sha(p/n)==h,"Changed game file: "+n)
def processes(name):
    req(name in ("steam","HOOD"),"Invalid process check")
    result=subprocess.run([str(Path(os.environ.get("SystemRoot","C:/Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"),"-NoProfile","-Command",f"$ErrorActionPreference='Stop';Get-Process | Where-Object ProcessName -eq {name} | ForEach-Object Id"],capture_output=True,text=True,creationflags=subprocess.CREATE_NO_WINDOW)
    req(result.returncode==0,"Cannot check running processes");return {int(v) for v in result.stdout.split()}
def quiet():req(not processes("HOOD"),"Close HOOD before managing or launching")
def session(confirmed,offline=False):
    pids=processes("steam")
    if not pids:req(offline,"Genuine signed-in Steam client required");return None
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam\ActiveProcess") as k:
        pid=int(winreg.QueryValueEx(k,"pid")[0]);uid=int(winreg.QueryValueEx(k,"ActiveUser")[0])
    req(pid in pids and uid>0 and confirmed,"Finish Steam sync, resolve any conflict in Steam, and confirm --confirm-sync-settled before playing.");return (pid,uid)
def cfg(active=False):
    name="HoodPublicSolo" if active else "HoodPublicLocked"
    return ('; Private HOOD Loader v1\n[application]\nconfig/use_custom_user_dir=true\nconfig/custom_user_dir_name="'+name+'"\nrun/main_scene="res://hood_loader/gate.tscn"\n[autoload_prepend]\nHoodLoader='+json.dumps("*"+(ROOT/"core/bootstrap.gd").as_posix())+'\n').encode()
def inventory(recover=False):
    safe(GAME)
    if not GAME.exists():return
    for p in GAME.iterdir():
        plain(p);req(p.is_file() and p.name in {*FILES,"override.cfg"},"Foreign runtime file: "+str(p))
    c=safe(GAME/"override.cfg")
    if c.exists():req(c.read_bytes() in ([cfg(),cfg(True)] if recover else [cfg()]),"Foreign or busy configuration; use recover only after closing HOOD")
def install():
    quiet();verify_steam();inventory();GAME.mkdir(exist_ok=True)
    for n,h in FILES.items():
        p=safe(GAME/n)
        if p.exists():req(sha(p)==h,"Refusing to overwrite a changed file: "+n)
    atomic(GAME/"override.cfg",cfg())
    for n in sorted(FILES,key=lambda n:n=="HOOD.exe"):
        dest=safe(GAME/n)
        if dest.exists():continue
        fd,tmp=tempfile.mkstemp(dir=DATA)
        try:
            with os.fdopen(fd,"wb") as out,(STEAM/n).open("rb") as src:shutil.copyfileobj(src,out)
            req(sha(Path(tmp))==FILES[n],"Incomplete copy");Path(tmp).rename(dest)
        finally:Path(tmp).unlink(missing_ok=True)
    verify_files(GAME)
def environment(case):
    # Slot routing is supplied only by a newly prepared loader session, never the caller.
    env={k:v for k,v in os.environ.items() if not k.lower().startswith(("steam","hood_loader","hood_native_","hood_slot_"))}
    tree(case)
    for k,n in {"APPDATA":"roaming","LOCALAPPDATA":"local","USERPROFILE":"user","TEMP":"temp","TMP":"temp"}.items():
        p=safe(case/n);p.mkdir(parents=True,exist_ok=True);env[k]=str(p)
    user=safe(case/"roaming/HoodPublicSolo");user.mkdir(exist_ok=True);env["HOOD_LOADER_USERDIR"]=str(user)
    return env
def uninstall():
    quiet();inventory();verify_files(GAME);req(safe(GAME/"override.cfg").read_bytes()==cfg(),"Unknown runtime")
    for n in sorted(FILES,key=lambda n:n!="HOOD.exe"):safe(GAME/n).unlink()
    safe(GAME/"override.cfg").unlink();GAME.rmdir()
    print("Managed runtime removed. Profiles, selection, overlays and progress retained.")

