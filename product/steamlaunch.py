"""Opt-in Steam-client launch. No Steam prefs, cloud files, Remote Storage or conflict APIs."""
import ctypes,json,os,re,subprocess,sys,time
from ctypes import wintypes as W
from pathlib import Path
import guard as g,direct,menu
from engine import canon,digest,req
from local_paths import require_local
def client():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam") as k:
        home=require_local(winreg.QueryValueEx(k,"SteamPath")[0]);exe=home/"steam.exe"
    g.check_anchor(exe);req(exe.is_file(),"Steam client not found");return exe
def session_cfg(token):
    from engine import req
    req(re.fullmatch("[a-f0-9]{32}",token),"Invalid session identifier")
    descriptor=g.safe(g.DATA/"steam-launch"/(token+".json")).as_posix()
    return (g.cfg(True).replace(b'custom_user_dir_name="HoodPublicSolo"',('custom_user_dir_name="HoodModularCloud-'+token+'"').encode())+
            ('\n[hood_modular]\nsteam_session='+json.dumps(token)+'\nsteam_descriptor='+json.dumps(descriptor,ensure_ascii=False)+'\n').encode())
class Process:
    def __init__(self,pid,path):
        k=self.k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=(W.DWORD,W.BOOL,W.DWORD);k.OpenProcess.restype=W.HANDLE
        k.QueryFullProcessImageNameW.argtypes=(W.HANDLE,W.DWORD,W.LPWSTR,ctypes.POINTER(W.DWORD));k.CloseHandle.argtypes=(W.HANDLE,)
        k.GetExitCodeProcess.argtypes=(W.HANDLE,ctypes.POINTER(W.DWORD));k.WaitForSingleObject.argtypes=(W.HANDLE,W.DWORD);k.WaitForSingleObject.restype=W.DWORD
        self.h=k.OpenProcess(0x101000,False,pid);self.returncode=None
        if not self.h:raise ctypes.WinError(ctypes.get_last_error())
        try:
            n=W.DWORD(32768);buf=ctypes.create_unicode_buffer(n.value)
            req(k.QueryFullProcessImageNameW(self.h,0,buf,ctypes.byref(n)),"Cannot verify the Steam-started process")
            observed,expected=require_local(buf.value),require_local(path)
            g.check_anchor(observed);g.check_anchor(expected)
            req(observed.samefile(expected),"Steam started a different process")
        except: self.close();raise
    def poll(self):
        n=self.k.WaitForSingleObject(self.h,0)
        if n==258:return None
        v=W.DWORD();req(n==0 and self.k.GetExitCodeProcess(self.h,ctypes.byref(v)),"Could not observe registered HOOD process")
        self.returncode=v.value;return self.returncode
    def close(self):
        if self.h:self.k.CloseHandle(self.h);self.h=None
def run(env,case,console,engine_log):
    req(os.name=="nt" and env.get("HOOD_NATIVE_LEGACY")!="1","Use ordinary Direct once for legacy-only native conversion")
    steam=client();r=direct.acquire(True);token=r["token"];released=False;proc=None
    desc=g.safe(g.DATA/"steam-launch"/(token+".json"));ack=g.safe(case/"steam-mounted.json")
    try:
        # Scope to loader-owned names ONLY. Steam retains its own environment/account.
        E={k:v for k,v in env.items() if k.startswith(("HOOD_LOADER_","HOOD_NATIVE_","HOOD_SLOT_","HOOD_QA_"))}
        E.update(HOOD_LOADER_USERDIR=str(Path(os.environ["APPDATA"])/("HoodModularCloud-"+token)),HOOD_LOADER_TOKEN=token,HOOD_LOADER_ACK=str(ack))
        g.atomic(desc,canon({"token":token,"exe":str(g.STEAM/"HOOD.exe"),"env":E}))
        subprocess.Popen([sys.executable,"-I","-B",str(g.ROOT/"watch.py"),str(os.getpid()),token,str(g.STEAM)],cwd=g.ROOT,creationflags=subprocess.CREATE_NO_WINDOW)
        argv=[str(steam),"-applaunch","5165390","--log-file",str(engine_log),"--","--hood-session-"+token]
        subprocess.Popen(argv,cwd=steam.parent,creationflags=subprocess.CREATE_NO_WINDOW)
        receipt={"app":5165390,"request":"steam.exe -applaunch","dispatch":True,"sync_status":"not observed","transport":"steam-client"}
        g.atomic(case/"steam-client-launch.json",canon(receipt))
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            try:a=g.read(ack,{})
            except (OSError,ValueError):a={}
            if a.get("token")==token and type(a.get("pid"))==int:
                proc=Process(a["pid"],g.STEAM/"HOOD.exe");break
            time.sleep(.12)
        req(proc is not None,"Steam did not hand off the selected game with the session token. Check Steam's sync or launch dialog; no fallback launch was attempted.")
        direct.release(r);released=True;receipt.update(pid=a["pid"],handshake=True);g.atomic(case/"steam-client-launch.json",canon(receipt))
        code=menu.wait(proc,case);receipt.update(exit=code);g.atomic(case/"steam-client-launch.json",canon(receipt))
        req(engine_log.is_file(),"Cannot validate Steam-started game's engine log")
        g.atomic(console,engine_log.read_bytes());return code
    finally:
        if proc:proc.close()
        if not released:direct.release(r)
        desc.unlink(missing_ok=True)


def reopen_from_client():
    steam = client()
    g.quiet()
    g.session(True)
    return subprocess.Popen([str(steam), "-applaunch", "5165390"], cwd=steam.parent,
                            creationflags=subprocess.CREATE_NO_WINDOW)
