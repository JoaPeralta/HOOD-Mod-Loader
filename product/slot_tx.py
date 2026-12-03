"""Atomic no-replace publication while holding the exact old slot against writers or replacement."""
import ctypes,os
from ctypes import wintypes as w
from pathlib import Path
import guard as g
from engine import req,digest
def api():
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.argtypes=(w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE);k.CreateFileW.restype=w.HANDLE
    k.SetFileInformationByHandle.argtypes=(w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD);k.CloseHandle.argtypes=(w.HANDLE,)
    k.ReadFile.argtypes=(w.HANDLE,w.LPVOID,w.DWORD,ctypes.POINTER(w.DWORD),w.LPVOID)
    return k
def rename(k,h,name):
    class INFO(ctypes.Structure):_fields_=[("Flags",w.DWORD),("RootDirectory",w.HANDLE),("FileNameLength",w.DWORD),("FileName",w.WCHAR*1)]
    dest=str(name.absolute()).encode("utf-16-le");raw=ctypes.create_string_buffer(INFO.FileName.offset+len(dest)+2);i=INFO.from_buffer(raw)
    i.Flags=0;i.RootDirectory=None;i.FileNameLength=len(dest);ctypes.memmove(ctypes.addressof(raw)+INFO.FileName.offset,dest,len(dest))
    if not k.SetFileInformationByHandle(h,3,raw,len(raw)):raise ctypes.WinError(ctypes.get_last_error())
def open_exact(k,p,hsh):
    g.check_anchor(p);h=k.CreateFileW(str(p),0x80010000,1,None,3,0x00200000,None)
    if h==w.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    try:
        g.check_anchor(p);buf=ctypes.create_string_buffer(65536);count=w.DWORD();import hashlib
        real=hashlib.sha256();size=0
        while True:
            if not k.ReadFile(h,buf,len(buf),ctypes.byref(count),None):raise ctypes.WinError(ctypes.get_last_error())
            if not count.value:break
            size+=count.value;req(size<=64*1024**2,"Oversized slot");real.update(buf.raw[:count.value])
        req(real.hexdigest()==hsh,"Native slot changed after the backup; the newer file is untouched")
        return h
    except BaseException:k.CloseHandle(h);raise
def swap(dst,tmp,oldpath,expected):
    k=api();h=open_exact(k,dst,expected);moved=False
    try:
        rename(k,h,oldpath);moved=True
        try:os.rename(tmp,dst) # no replace on Windows, including races
        except BaseException:
            if not os.path.lexists(dst):rename(k,h,dst);moved=False
            raise
        yes=ctypes.c_ubyte(1)
        if not k.SetFileInformationByHandle(h,4,ctypes.byref(yes),1):raise ctypes.WinError(ctypes.get_last_error())
    finally:k.CloseHandle(h)
def recover_old(oldpath,dst,expected,identity,published):
    from engine import sha
    k=api();h=open_exact(k,oldpath,expected)
    try:
        st=oldpath.stat();req([st.st_dev,st.st_ino]==identity,"Recovery file identity mismatch")
        if not os.path.lexists(dst):
            rename(k,h,dst);return "original-restored",expected
        # Close a completed or contested transaction without ever deleting the current destination.
        # Keep the displaced original durably in the vault before disposing its *verified* transaction alias.
        g.check_anchor(dst);actual=sha(dst);current=open_exact(k,dst,actual)
        try:
            yes=ctypes.c_ubyte(1)
            if not k.SetFileInformationByHandle(h,4,ctypes.byref(yes),1):raise ctypes.WinError(ctypes.get_last_error())
            return ("publication-completed" if actual==published else "newer-destination-preserved"),actual
        finally:k.CloseHandle(current)
    finally:k.CloseHandle(h)
