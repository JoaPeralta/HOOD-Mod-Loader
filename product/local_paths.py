"""Windows path policy shared by discovery, runtime, and the backup helper."""
import ctypes
import os
import re
import stat
from ctypes import wintypes
from pathlib import Path, PureWindowsPath

_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
_LOCAL_DISK = re.compile(r"\\Device\\HarddiskVolume[0-9]+", re.IGNORECASE)
_RESERVED = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", re.IGNORECASE)


def drive_path_syntax(value):
    if not isinstance(value, str) or not _DRIVE.match(value):
        return False
    for part in re.split(r"[\\/]", value[3:]):
        if (part.endswith((" ", ".")) or any(ord(c) < 32 or c in '"<>:|?*' for c in part)
                or _RESERVED.fullmatch(part.split(".")[0].rstrip(" "))):
            return False
    return True


def _fixed_mount(root):
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    device = api.QueryDosDeviceW
    device.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    device.restype = wintypes.DWORD
    drive_type = api.GetDriveTypeW
    drive_type.argtypes = (wintypes.LPCWSTR,)
    drive_type.restype = wintypes.UINT
    buf = ctypes.create_unicode_buffer(32768)
    return bool(device(root[:2], buf, len(buf)) and _LOCAL_DISK.fullmatch(buf.value) and drive_type(root) == 3)


def require_local(path):
    raw = os.fspath(path)
    if not drive_path_syntax(raw):
        raise ValueError("Use an absolute local fixed-drive path")
    root = PureWindowsPath(raw).anchor
    if os.name != "nt" or not _fixed_mount(root):
        raise ValueError("Use a directly mounted local fixed drive")
    return Path(raw)


def check_anchors(path):
    p = require_local(path) if os.name == "nt" else Path(path).absolute()
    if os.name == "nt":
        api = ctypes.WinDLL("kernel32", use_last_error=True).GetFileAttributesW
        api.argtypes = (wintypes.LPCWSTR,)
        api.restype = wintypes.DWORD
        for q in (*reversed(p.parents), p):
            flags = api(str(q))
            if flags == 0xFFFFFFFF:
                error = ctypes.get_last_error()
                if error in (2, 3):
                    return
                raise ctypes.WinError(error)
            if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Cannot use a linked or redirected path: " + str(q))
        return
    # Inspect from the mount root downward; never traverse a known reparse point.
    for q in (*reversed(p.parents), p):
        try:
            info = q.lstat()
        except (FileNotFoundError, NotADirectoryError):
            return
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Cannot use a linked or redirected path: " + str(q))
