"""
fmod4py: Pythonic CFFI bindings for FMOD Core.

Public surface:
- System: main entry point for creating/owning an FMOD system
- Channel: handle returned by System.play_sound(...)
- Sound: audio asset (sample/stream) created via System.create_sound(...)
- Vector: tiny wrapper for FMOD_VECTOR
- InitFlags, VERSION, VERSION_STR: selected FMOD constants
- errors, FMODError: errors submodule and base error class
- create(): alias for System.create for quick starts
- raw, cffi: advanced escape hatches to the FMOD C API and CFFI objects
"""

from .system import System
from .channel import Channel
from .sound import Sound
from .vector import Vector
from .constants import InitFlags, VERSION, VERSION_STR
from .result import FMODResult
from . import errors
from .errors import FMODError

# Convenience factory
create = System.create

# Advanced: expose raw FMOD C API (+ cffi objects) for power users.
from . import fmod_ffi as _backend
raw = _backend.lib     # FMOD native symbols via CFFI
cffi = _backend.ffi    # The CFFI FFI object

# Package version (best effort; falls back during editable/local use)
try:
    from importlib.metadata import version as _pkg_version  # type: ignore
    __version__ = _pkg_version("fmod4py")
except Exception:
    __version__ = f"{VERSION_STR}+local"

__all__ = [
    "System",
    "Channel",
    "Sound",
    "Vector",
    "InitFlags",
    "VERSION",
    "VERSION_STR",
    "FMODResult",
    "errors",
    "FMODError",
    "create",
    "raw",
    "cffi",
    "__version__",
]
