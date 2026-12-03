"""Release only an exact marked Steam-side launch file if its parent manager terminates."""
import ctypes,os,re,sys,time
from pathlib import Path
from ctypes import wintypes as w
sys.path.insert(0,str(Path(__file__).resolve().parent))
import guard as g,direct,loader
def main():
    pid=int(sys.argv[1]);token=sys.argv[2];g.STEAM=Path(sys.argv[3]);assert re.fullmatch("[a-f0-9]{32}",token)
    loader.integrity();k=ctypes.WinDLL("kernel32",use_last_error=True)
    openp=k.OpenProcess;openp.argtypes=(w.DWORD,w.BOOL,w.DWORD);openp.restype=w.HANDLE
    wait=k.WaitForSingleObject;wait.argtypes=(w.HANDLE,w.DWORD);wait.restype=w.DWORD
    h=openp(0x00100000,False,pid)
    try:
        # The manager already recorded/published this nonce before starting us.
        # A recycled PID only delays cleanup, never broadens permission to remove.
        while True:
            rec=g.read(direct.leasefile())
            if not rec or rec.get("token")!=token:return
            if h and wait(h,250)==258:continue
            for attempt in range(16):
                try:
                    with g.lock():
                        existing=g.read(direct.leasefile())
                        if existing and existing==rec:direct.release(rec)
                    return
                except OSError:time.sleep(.25)
            return
    finally:
        if h:
            k.CloseHandle.argtypes=(w.HANDLE,);k.CloseHandle(h)
if __name__=="__main__":main()

