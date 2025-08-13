from __future__ import annotations
from typing import Optional, Self, Tuple

from .fmod_ffi import ffi, lib
from .result import FMODResult
from .ptr import SoundPtr
from .constants import Mode, TimeUnit


class Sound:
    """
    High-level FMOD sound resource.

    - Owns a SoundPtr (and typically the underlying FMOD_SOUND when created here).
    - No file I/O of our own; we just call FMOD.
    - Supports creation from path, stream, or memory (OPENMEMORY).
    """

    __slots__ = ("_sys", "_ptr", "_keepalive")

    def __init__(self, system, ptr: SoundPtr, *, keepalive: Optional[object] = None):
        self._sys = system
        self._ptr = ptr
        # Anything that must live as long as the sound (e.g., memory buffer for OPENMEMORY)
        self._keepalive = keepalive

    # ----------------------- creation -----------------------

    @classmethod
    def from_path(cls, system, path: str, mode: Mode = Mode.DEFAULT) -> "Sound":
        """
        Create a sound from a filesystem path or URL (as supported by FMOD).
        """
        out = ffi.new("FMOD_SOUND **")
        FMODResult(
            lib.FMOD_System_CreateSound(
                system.cdata,
                path.encode("utf-8"),
                int(mode),
                ffi.NULL,
                out,
            )
        ).raise_for_status()
        return cls(system, SoundPtr(out[0], owned=True))

    @classmethod
    def stream(cls, system, path: str, mode: Mode = Mode.DEFAULT) -> "Sound":
        """
        Create a streamed sound from a path (useful for big files/long music).
        """
        out = ffi.new("FMOD_SOUND **")
        FMODResult(
            lib.FMOD_System_CreateStream(
                system.cdata,
                path.encode("utf-8"),
                int(mode),
                ffi.NULL,
                out,
            )
        ).raise_for_status()
        return cls(system, SoundPtr(out[0], owned=True))

    @classmethod
    def from_memory(
        cls,
        system,
        data: bytes,
        mode: Mode = Mode.DEFAULT,
        *,
        use_openmemory_point: bool = False,
        exinfo_ptr=None,
    ) -> "Sound":
        """
        Create a sound from a bytes object.

        - If `use_openmemory_point` is False (default), we OR in Mode.OPENMEMORY and let FMOD
          read from a buffer we keep alive in Python. FMOD may copy internally depending on
          format/flags; we *still* keep it alive to be safe.

        - If True, we OR in Mode.OPENMEMORY_POINT: FMOD will *not* copy; it uses our buffer
          directly. You must keep the buffer alive for as long as FMOD needs it (we do that
          via _keepalive). Some formats may not support this mode.

        - `exinfo_ptr` (optional) is an `FMOD_CREATESOUNDEXINFO*`. If not supplied, we create
          one with just cbsize/length set. Provide your own if you need advanced fields.
        """
        # Allocate a buffer for FMOD to read from; keep it referenced in the Sound.
        buf = ffi.new("unsigned char[]", data)

        # Build exinfo if none provided
        if exinfo_ptr is None:
            ex = ffi.new("FMOD_CREATESOUNDEXINFO *")
            ex.cbsize = ffi.sizeof("FMOD_CREATESOUNDEXINFO")
            ex.length = len(data)
            exinfo_ptr = ex

        # Decide flags + name_or_data pointer
        if use_openmemory_point:
            mode = Mode(int(mode) | int(Mode.OPENMEMORY_POINT))
        else:
            mode = Mode(int(mode) | int(Mode.OPENMEMORY))

        name_or_data = ffi.cast("const char *", buf)

        out = ffi.new("FMOD_SOUND **")
        FMODResult(
            lib.FMOD_System_CreateSound(
                system.cdata,
                name_or_data,
                int(mode),
                exinfo_ptr,
                out,
            )
        ).raise_for_status()

        # Keep the buffer/exinfo alive as long as the sound lives
        keepalive = (buf, exinfo_ptr)
        return cls(system, SoundPtr(out[0], owned=True), keepalive=keepalive)

    # ----------------------- lifetime -----------------------

    def release(self) -> None:
        """
        Release the underlying FMOD_SOUND. Idempotent.
        """
        if self._ptr and not self._ptr.is_null():
            FMODResult(lib.FMOD_Sound_Release(self._ptr.cdata)).raise_for_status()
            self._ptr.invalidate()
        # Drop Python-side keepalives
        self._keepalive = None

    # ----------------------- queries -----------------------

    def get_length(self, timeunit: TimeUnit) -> int:
        """
        Return length in the requested FMOD timeunit (e.g., TIMEUNIT_MS or TIMEUNIT_PCM).
        """
        length = ffi.new("unsigned int *")
        FMODResult(
            lib.FMOD_Sound_GetLength(self._ptr.cdata, length, int(timeunit))
        ).raise_for_status()
        return int(length[0])

    def get_length_ms(self) -> int:
        return self.get_length(TimeUnit.MS)

    # ----------------------- context mgr / repr -----------------------

    def __enter__(self) -> Self:
        return self

    def __exit__(self, et, ev, tb):
        self.release()

    def __bool__(self) -> bool:
        return bool(self._ptr)

    def __repr__(self) -> str:
        return f"<Sound {self._ptr!r}>"
