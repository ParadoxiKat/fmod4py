from __future__ import annotations

import os
from pathlib import Path
import platform
import struct
import sys
from typing import Iterable, Optional

from ._find_fmod import find_fmod_library

# Detect 32-bit Windows process
WIN32 = sys.platform.startswith("win") and struct.calcsize("P") == 4
F_CALL = '__stdcall ' if WIN32 else ''

from cffi import FFI
from .cdef import load_cdef

ffi = FFI()
ffi.cdef(load_cdef(F_CALL=F_CALL))

_lib = None

def load_lib(path: str | None = None):
    """Load and memoize the FMOD shared lib on first use — not at import."""
    global _lib
    if _lib is not None:
        return _lib
    libpath = path or find_fmod_library()
    if libpath is None:
        raise OSError("FMOD not found. Set FMOD_LIB_PATH or install the shared library.")
    _lib = ffi.dlopen(str(libpath))
    return _lib

class _LibProxy:
    """
    A read-only proxy that lazy-loads the C library.
    - No load at import time.
    - getattr forwards to the real library.
    - dir() mirrors the underlying library once loaded.
    - Attribute writes/deletes are disallowed.
    """
    __slots__ = () 

    # ---- core delegation ----
    def __getattr__(self, name):
        # Only called if normal attribute lookup fails; triggers load on first use.
        return getattr(load_lib(), name)

    # ---- introspection niceties ----
    def __dir__(self):
        return dir(load_lib())

    def __repr__(self):
        try:
            target = load_lib()
        except Exception:
            return "<LibProxy (unloaded)>"
        else:
            return f"<LibProxy -> {target!r}>"

    # ---- make it read-only ----
    def __setattr__(self, name, value):
        raise AttributeError("lib proxy is read-only (cannot set attributes)")

    def __delattr__(self, name):
        raise AttributeError("lib proxy is read-only (cannot delete attributes)")

# Expose a proxy object so callers can do `from fmod4py.fmod_ffi import lib`
# without causing an eager load at import time.
lib = _LibProxy()

__all__ = ["ffi", "load_lib", "lib"] 
