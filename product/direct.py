"""Steam-direct session uses an exclusive, transient settings file; never replace a foreign file."""
from pathlib import Path
import ctypes,contextlib,json,os,re,subprocess,sys,time,uuid
from ctypes import wintypes as w
import guard as g
from engine import BUILD,FILES,canon,digest,req,sha
def folder():return g.safe(g.DATA/"direct")
def owner():return {"build":BUILD,"steam":str(g.STEAM),"transport":"exclusive-override-v1"}
def stock_inventory(vanilla=False):
    g.verify_steam()
    extra=[p.name for p in g.STEAM.iterdir() if p.name not in FILES]
    req(not extra,"Additional Steam-side files or an active override; leaving them untouched. Choose isolated mode or close/recover the owner: "+", ".join(extra))
def check():
    d=folder();g.tree(d);req(d.is_dir(),"Install direct mode first")
    req({p.name for p in d.iterdir()}=={"owner.json"} and g.read(d/"owner.json")==owner(),"Unknown direct runtime or pending lease; close HOOD and recover first")
    return d
def install():
    stock_inventory();d=folder()
    if d.exists():check();return
    d.mkdir();g.atomic(d/"owner.json",canon(owner()))
def uninstall():
    d=check();g.safe(d/"owner.json").unlink();d.rmdir()
    print("Removed managed direct registration. Steam and saves untouched.")
def lease_bytes(token,tracked=False):return ("; HOOD Loader session "+token+"\n").encode()+(__import__("steamlaunch").session_cfg(token) if tracked else g.cfg(True))
def leasefile():return g.safe(folder()/"lease.json")
def nfile(r):
    req(r.get("owner")==owner() and re.fullmatch("[a-f0-9]{32}",r.get("token","")),"Foreign session record")
    return g.STEAM/(".hood-loader-"+r["token"]+".tmp")
def identity(p):
    st=p.stat(follow_symlinks=False);return [st.st_dev,st.st_ino]
def remove_exact(p,r):
    """Open the current file non-following and deny replacements; dispose that handle, not its name."""
    g.check_anchor(p.parent);kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    fn=kernel.CreateFileW;fn.argtypes=(w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE);fn.restype=w.HANDLE
    # DELETE + read, share READ only: another writer/deleter cannot race validation.
    h=fn(str(p),0x80010000,1,None,3,0x00200000,None)
    if h==w.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    close=kernel.CloseHandle;close.argtypes=(w.HANDLE,)
    try:
        g.check_anchor(p);req(identity(p)==r.get("identity"),"Refusing removal: foreign file ID")
        expected=lease_bytes(r["token"],r.get("tracked",False));req(r.get("sha256")==digest(expected),"Invalid private certificate")
        read=kernel.ReadFile;read.argtypes=(w.HANDLE,w.LPVOID,w.DWORD,ctypes.POINTER(w.DWORD),w.LPVOID)
        data=ctypes.create_string_buffer(len(expected)+1);used=w.DWORD()
        req(read(h,data,len(data),ctypes.byref(used),None) and data.raw[:used.value]==expected,"Refusing removal: different settings")
        remove=kernel.SetFileInformationByHandle;remove.argtypes=(w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD)
        yes=ctypes.c_ubyte(1)
        if not remove(h,4,ctypes.byref(yes),1):raise ctypes.WinError(ctypes.get_last_error())
    finally:close(h)
def release(r):
    tmp=nfile(r);dest=g.STEAM/"override.cfg"
    # A foreign file appearing after publication fails closed. Never remove that replacement.
    if os.path.lexists(tmp):remove_exact(tmp,r)
    if os.path.lexists(dest):remove_exact(dest,r)
    req(g.read(leasefile())==r,"Lease receipt changed");leasefile().unlink()
def recover():
    g.quiet();g.check_anchor(g.STEAM);d=folder();g.tree(d);req(g.read(d/"owner.json")==owner(),"Unknown direct registration")
    r=g.read(leasefile())
    if r:release(r)
    check();print("No owned pending Steam-side lease remains.")
def acquire(tracked=False):
    check();stock_inventory();token=uuid.uuid4().hex;data=lease_bytes(token,tracked)
    r={"owner":owner(),"tracked":tracked,"token":token,"sha256":digest(data),"identity":None};tmp=nfile(r);dest=g.STEAM/"override.cfg"
    g.atomic(leasefile(),canon(r))
    created=False
    try:
        with tmp.open("xb") as f:
            created=True;f.write(data);f.flush();os.fsync(f.fileno())
        r["identity"]=identity(tmp);g.atomic(leasefile(),canon(r));g.check_anchor(tmp)
        req(not os.path.lexists(dest),"Another mod owns override.cfg; no changes to it")
        os.rename(tmp,dest) # Windows MoveFile refuses to replace a destination, including a racing creator.
        req(identity(dest)==r["identity"],"Published sidecar identity changed");return r
    except BaseException:
        if created and r.get("identity") and os.path.lexists(tmp):remove_exact(tmp,r)
        if not os.path.lexists(tmp) and (not os.path.lexists(dest) or identity(dest)!=r["identity"]):leasefile().unlink(missing_ok=True)
        raise
def run(cmd,env,console,case,timeout):
    req(os.name=="nt","Steam-direct lease requires Windows")
    r=acquire();ack=g.safe(case/("mounted-"+r["token"]+".txt"));env.update(HOOD_LOADER_ACK=str(ack),HOOD_LOADER_TOKEN=r["token"])
    released=False;p=None;acknowledged=False
    try:
        watcher=subprocess.Popen([sys.executable,"-I","-B",str(g.ROOT/"watch.py"),str(os.getpid()),r["token"],str(g.STEAM)],cwd=g.ROOT,creationflags=subprocess.CREATE_NO_WINDOW)
        with console.open("wb") as f:
            p=subprocess.Popen(cmd,cwd=g.STEAM,env=env,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            deadline=time.monotonic()+45
            while p.poll() is None and time.monotonic()<deadline:
                if ack.is_file() and ack.read_bytes()==r["token"].encode():acknowledged=True;break
                time.sleep(.05)
            release(r);released=True
            if not acknowledged and ack.is_file():acknowledged=ack.read_bytes()==r["token"].encode()
            if not acknowledged:raise ValueError("No authenticated bootstrap handshake; launch stopped")
            import menu
            return menu.wait(p,case,timeout)
    finally:
        if p and p.poll() is None:p.kill();p.wait(10)
        if not released:release(r)

def vanilla(qa,confirmed):
    stock_inventory(True);g.quiet()
    session=g.session(confirmed if qa else True);req(g.session(confirmed if qa else True)==session,"Steam account changed")
    if not qa:
        client=__import__("steamlaunch").client();p=subprocess.Popen([str(client),"-applaunch","5165390"],cwd=client.parent)
        print("Started genuine vanilla with normal Steam saves:",p.pid);return
    case=g.safe(g.DATA/"qa"/uuid.uuid4().hex);case.mkdir(parents=True);env=g.environment(case)
    cmd=[str(g.STEAM/"HOOD.exe"),"--headless","--rendering-method","gl_compatibility","--audio-driver","Dummy","--log-file",str(case/"engine.log"),"--quit-after","240","--","--no-save"]
    with (case/"console.log").open("wb") as f:code=subprocess.run(cmd,cwd=g.STEAM,env=env,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,timeout=120).returncode
    raw=(case/"console.log").read_text(errors="replace")
    req(code==0 and "Godot Engine" in raw and "[HoodLoader]" not in raw and "SCRIPT ERROR" not in raw and "Parse Error" not in raw,"Vanilla startup failed: "+str(case))
    g.atomic(case/"vanilla.json",canon({"build":BUILD,"exe":str(g.STEAM/"HOOD.exe"),"args":cmd[1:],"stock":FILES,"exit":code,"native_log_sha256":sha(case/"console.log"),"case":str(case)}))
    stock_inventory(True);print("CASE",case);print("Clean stock startup: no loader or actual saves; receipt",case/"vanilla.json")

