from __future__ import annotations
from typing import ClassVar
from .fmod_ffi import ffi

class PtrBase:
    """
    Minimal common base for thin FMOD pointer wrappers.

    Subclasses must define:
      - _C_TYPE: cffi typeof("TYPE *")
      - _NAME:   human name for errors/repr, e.g., "FMOD_SOUND*"

    No FMOD calls here. Higher-level classes manage lifecycle.
    """
    __slots__ = ("_p", "_owned")

    _C_TYPE: ClassVar = None
    _NAME: ClassVar[str] = "void*"

    def __init__(self, p, owned: bool = False):
        # Accept NULL; normalize to the correct pointer type for stable typeof()
        if p == ffi.NULL:
            p = ffi.cast(self._C_TYPE, p)
        t = ffi.typeof(p)
        if t != self._C_TYPE:
            raise TypeError(f"{self._NAME} expected, got {t}")
        self._p = p
        self._owned = bool(owned)

    # ---- state ----
    @property
    def owned(self) -> bool:
        return self._owned

    def is_null(self) -> bool:
        return self._p == ffi.NULL

    # ---- accessors ----
    @property
    def cdata(self):
        """Return the typed pointer or raise if NULL."""
        if self.is_null():
            raise RuntimeError(f"{self._NAME} is NULL (released/invalidated).")
        return self._p

    @property
    def voidp(self):
        """Same pointer as void* (useful for userdata hooks)."""
        return ffi.cast("void *", self.cdata)

    def address(self) -> int:
        """Pointer address as Python int (debug/logging only)."""
        return int(ffi.cast("uintptr_t", self._p)) if not self.is_null() else 0

    # ---- lifecycle (no FMOD calls) ----
    def invalidate(self) -> None:
        self._p = ffi.cast(self._C_TYPE, ffi.NULL)
        self._owned = False

    # ---- niceties ----
    def __bool__(self) -> bool:
        return not self.is_null()

    def __repr__(self) -> str:
        state = "owned" if self._owned else "borrowed"
        return f"<{self._NAME} {state} 0x{self.address():x}>"

    # Compare by address for same subclass
    def __eq__(self, other) -> bool:
        return isinstance(other, self.__class__) and self.address() == other.address()

    def __hash__(self) -> int:
        return hash((self.__class__, self.address()))


# Cache cffi pointer types once at import
_FMOD_SYSTEM_PTR_T       = ffi.typeof("FMOD_SYSTEM *")
_FMOD_SOUND_PTR_T        = ffi.typeof("FMOD_SOUND *")
_FMOD_CHANNEL_PTR_T      = ffi.typeof("FMOD_CHANNEL *")
_FMOD_CHANNELGROUP_PTR_T = ffi.typeof("FMOD_CHANNELGROUP *")
_FMOD_DSP_PTR_T          = ffi.typeof("FMOD_DSP *")
# _FMOD_GEOMETRY_PTR_T     = ffi.typeof("FMOD_GEOMETRY *")
# _FMOD_DSPCONNECTION_PTR_T= ffi.typeof("FMOD_DSPCONNECTION *")


class SystemPtr(PtrBase):
    _C_TYPE = _FMOD_SYSTEM_PTR_T
    _NAME   = "FMOD_SYSTEM*"


class SoundPtr(PtrBase):
    _C_TYPE = _FMOD_SOUND_PTR_T
    _NAME   = "FMOD_SOUND*"


class ChannelPtr(PtrBase):
    _C_TYPE = _FMOD_CHANNEL_PTR_T
    _NAME   = "FMOD_CHANNEL*"


class ChannelGroupPtr(PtrBase):
    _C_TYPE = _FMOD_CHANNELGROUP_PTR_T
    _NAME   = "FMOD_CHANNELGROUP*"


class DspPtr(PtrBase):
    _C_TYPE = _FMOD_DSP_PTR_T
    _NAME   = "FMOD_DSP*"


__all__ = [
    "PtrBase",
    "FMODSystemPtr",
    "SoundPtr",
    "ChannelPtr",
    "ChannelGroupPtr",
    "DspPtr",
]
