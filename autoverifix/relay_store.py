"""Current-user Windows DPAPI storage for one relay profile."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


class Blob(c.Structure):
    _fields_ = [("length", w.DWORD), ("ptr", c.c_void_p)]


def profile_path():
    return Path(os.environ["LOCALAPPDATA"]) / "AutoVeriFix-Lab" / "relay.dpapi"


def _transform(data, decrypt):
    lib = c.WinDLL("crypt32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [c.c_void_p]
    kernel.LocalFree.restype = c.c_void_p
    action = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    action.argtypes = [c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                       c.c_void_p, w.DWORD, c.POINTER(Blob)]
    action.restype = w.BOOL
    buf = c.create_string_buffer(data)
    src = Blob(len(data), c.addressof(buf))
    result = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN, without CRYPTPROTECT_LOCAL_MACHINE.
        if not action(c.byref(src), None, None, None, None, 1, c.byref(result)):
            raise c.WinError(c.get_last_error())
        return c.string_at(result.ptr, result.length)
    finally:
        c.memset(src.ptr, 0, src.length)
        if result.ptr:
            c.memset(result.ptr, 0, result.length)
            kernel.LocalFree(result.ptr)


def load(path=None):
    path = path or profile_path()
    if not path.exists():
        return None
    data = json.loads(_transform(path.read_bytes(), True))
    return data["endpoint"], data["model"], data["key"]


def save(endpoint, model, key, path=None):
    path = path or profile_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(dict(endpoint=endpoint, model=model, key=key)).encode()
    sealed = _transform(payload, False)
    if _transform(sealed, True) != payload:
        raise OSError("Profile verification failed")
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(sealed)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)
