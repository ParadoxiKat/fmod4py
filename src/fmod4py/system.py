from __future__ import annotations
from array import array
from contextlib import contextmanager
from sys import platform
from threading import RLock
from typing import Optional, Self, Tuple

from .fmod_ffi import ffi, lib, F_CALL
from .channel import Channel
from .constants import InitFlags, Mode, SpeakerMode, Speaker, TimeUnit, VERSION
from .ptr import ChannelPtr, SystemPtr
from .result import FMODResult
from .sound import Sound
from .utils import parse_version, as_void
from .vector import Vector

class System:
    """
    Pythonic FMOD System handle.

    This class performs all FMOD calls and manages the lifetime of the
    underlying FMOD system according to ownership.

    Typical usage:
        with System.create() as sys:
            sys.init()
            sys.update()
            v, build = sys.get_version()
    """
    __slots__ = ("_cb_store", "_lock", "_ptr",)

    # ---- construction helpers ----
    def __init__(self, ptr: SystemPtr):
        if not isinstance(ptr, SystemPtr):
            raise TypeError(f"System expects SystemPtr, got {type(ptr)!r}")
        self._ptr: Optional[SystemPtr] = ptr
        self._cb_store = {}             # holds keepalives: {name: (py_fn, c_fn)}
        self._lock = RLock()

    @classmethod
    def create(cls, headerversion: int = VERSION) -> System:
        """
        Allocate a new FMOD::System via FMOD_System_Create and return a System
        that OWNS it.
        """
        out = ffi.new("FMOD_SYSTEM **")
        FMODResult(lib.FMOD_System_Create(out, headerversion)).raise_for_status()
        return cls(SystemPtr(out[0], owned=True))

    @classmethod
    def from_borrowed(cls, p) -> System:
        """
        Wrap an existing FMOD_SYSTEM* that is managed elsewhere.
        This System will NOT Close/Release it.
        """
        return cls(SystemPtr(p, owned=False))

    @classmethod
    def from_ptr(cls, ptr: SystemPtr) -> System:
        """Adopt an existing SystemPtr as-is."""
        return cls(ptr)

    # ---- generic callback helpers on System ----

    def _ensure_cb_store(self) -> None:
        if not hasattr(self, "_cb_store"):
            # name -> (py_fn, c_fn)
            self._cb_store = {}

    @staticmethod
    def _ptr_address(p) -> int:
        # Turn any cffi pointer into an integer address (for dict lookups, etc.)
        return int(ffi.cast("uintptr_t", p))

    @staticmethod
    def _make_cb_sig(ret: str, args: str) -> str:
        # Build "RET(F_CALL *)(ARGS)" using the imported F_CALL ("__stdcall " or "")
        return f"{ret}({F_CALL}*)({args})"

    def _install_system_callback(
        self,
        name: str,
        setter_cfunc,               # e.g., lib.FMOD_System_Set3DRolloffCallback
        sig: str,                   # e.g., self._make_cb_sig("float","FMOD_CHANNELCONTROL *, float")
        py_fn,                      # Python callable or None
        *,
        error_return,               # value returned if Python raises, must match 'ret' type
        arg_adapter=None,           # fn(*c_args) -> py_args tuple; if None, pass c_args as-is
        result_coercer=None,        # fn(py_result) -> c_result; if None, use as-is
    ):
        """
        Common installer/clearer for System-level callbacks with signature (system, callback).

        Stores keepalive under `name` so GC can't collect the cffi function pointer.
        """
        self._ensure_cb_store()

        # Clear callback
        if py_fn is None:
            FMODResult(setter_cfunc(self.cdata, ffi.NULL)).raise_for_status()
            self._cb_store.pop(name, None)
            return

        # Wrap Python callable as cffi callback
        @ffi.callback(sig, error=error_return)
        def _c_cb(*c_args):
            try:
                args = arg_adapter(*c_args) if arg_adapter else c_args
                res = py_fn(*args)
                return result_coercer(res) if result_coercer else res
            except Exception:
                return error_return

        FMODResult(setter_cfunc(self.cdata, _c_cb)).raise_for_status()
        self._cb_store[name] = (py_fn, _c_cb)

    def _get_system_callback(self, name: str):
        self._ensure_cb_store()
        pair = self._cb_store.get(name)
        return pair[0] if pair else None

    # ---- accessors ----
    @property
    def ptr(self) -> SystemPtr:
        """
        Low-level pointer wrapper (for advanced use).
        Note: May be invalid after release().
        """
        if self._ptr is None:
            raise RuntimeError("System: pointer no longer available (released).")
        return self._ptr

    @property
    def cdata(self):
        """Raw FMOD_SYSTEM* (raises if released/NULL)."""
        return self.ptr.cdata

    # ---- context manager ----
    def __enter__(self) -> Self:
        return self

    def __exit__(self, et, ev, tb):
        self.release()

    # ---- niceties ----
    def __bool__(self) -> bool:
        return self._ptr is not None and bool(self._ptr)

    def __repr__(self) -> str:
        return f"<System {self._ptr!r}>"

    def __del__(self):
        # Best-effort cleanup; avoid raising in GC.
        try:
            self.release()
        except Exception:
            pass

    # ---- FMOD operations ----
    def init(
        self,
        maxchannels: int = 32,
        flags: InitFlags = InitFlags.NORMAL,
        extradriverdata=None,
    ) -> None:
        ed = as_void(extradriverdata)
        FMODResult(
            lib.FMOD_System_Init(self.cdata, int(maxchannels), int(flags), ed)
        ).raise_for_status()

    def update(self) -> None:
        FMODResult(lib.FMOD_System_Update(self.cdata)).raise_for_status()

    def get_version(self) -> Tuple[int, int]:
        """
        Returns (version, build_number) as unsigned ints.
        """
        version = ffi.new("unsigned int *")
        build_number = ffi.new("unsigned int *")
        FMODResult(lib.FMOD_System_GetVersion(self.cdata, version, build_number)).raise_for_status()
        return version[0], build_number[0]

    # ---- lifetime management ----
    def close(self) -> None:
        """
        Close the system if owned & valid.
        Safe to call multiple times.
        """
        if self._ptr and self._ptr.owned and not self._ptr.is_null():
            # Close is safe even if not fully initialized; use FMODResult anyway.
            FMODResult(lib.FMOD_System_Close(self._ptr.cdata)).raise_for_status()

    def release(self) -> None:
        """
        Release the FMOD system if owned. Idempotent.

        For owned systems: Close() (best-effort) then Release() and invalidate.
        For borrowed systems: simply drop the reference.
        """
        if not self._ptr:
            return

        # If we own it and it's valid, try to Close then Release.
        if self._ptr.owned and not self._ptr.is_null():
            # Best effort Close; even if Close fails we still attempt Release.
            try:
                FMODResult(lib.FMOD_System_Close(self._ptr.cdata)).raise_for_status()
            except Exception:
                pass
            # Release the underlying FMOD system.
            FMODResult(lib.FMOD_System_Release(self._ptr.cdata)).raise_for_status()

        # Invalidate pointer regardless of ownership after we're done.
        self._ptr.invalidate()
        self._ptr = None

    # ---- Sound management ----

    def set_speaker_position(
        self,
        speaker: Speaker | int,
        x: float,
        y: float,
        active: bool = True,
    ) -> None:
        """
        Configure the pan-plane position of a logical speaker.

        Args:
            speaker: constants.Speaker (IntEnum) or int.
            x, y: floats (typically in ~[-1.0, +1.0]).
            active: whether this speaker is enabled in the current layout.
        """
        spk = int(speaker)
        FMODResult(
            lib.FMOD_System_SetSpeakerPosition(
                self.cdata,
                spk,
                float(x),
                float(y),
                1 if active else 0,   # FMOD_BOOL
            )
        ).raise_for_status()


    def get_speaker_position(self, speaker: Speaker | int) -> tuple[float, float, bool]:
        """
        Query the pan-plane position and active flag for a logical speaker.

        Returns:
            (x: float, y: float, active: bool)
        """
        spk = int(speaker)
        x_out = ffi.new("float *")
        y_out = ffi.new("float *")
        active_out = ffi.new("FMOD_BOOL *")  # typedef int in FMOD; bool() is fine
        FMODResult(
            lib.FMOD_System_GetSpeakerPosition(
                self.cdata,
                spk,
                x_out,
                y_out,
                active_out,
            )
        ).raise_for_status()
        return float(x_out[0]), float(y_out[0]), bool(active_out[0])

    def create_sound(self, path: str, mode: Mode = Mode.DEFAULT) -> Sound:
        return Sound.from_path(self, path, mode)

    def create_stream(self, path: str, mode: Mode = Mode.DEFAULT) -> Sound:
        return Sound.stream(self, path, mode)

    def play_sound(self, sound: Sound, paused: bool = False, channelgroup=None) -> Channel:
        ch_out = ffi.new("FMOD_CHANNEL **")
        cg = ffi.NULL if channelgroup is None else channelgroup.ptr.cdata
        FMODResult(
            lib.FMOD_System_PlaySound(
                self.cdata,
                sound._ptr.cdata,
                cg,
                1 if paused else 0,
                ch_out,
            )
        ).raise_for_status()
        return Channel(self, ChannelPtr(ch_out[0]))

    # ---- General post-init system functions ----
    
    def set_stream_buffer_size(self, filebuffersize: int, filebuffersizetype: TimeUnit) -> None:
        """
        Set the system's stream buffer size.

        Args:
            filebuffersize: size value (units determined by filebuffersizetype).
            filebuffersizetype: a TimeUnit bitflag (e.g., TimeUnit.RAWBYTES, TimeUnit.MS, TimeUnit.PCM, …).
        """
        FMODResult(
            lib.FMOD_System_SetStreamBufferSize(
                self.cdata,
                int(filebuffersize),
                int(filebuffersizetype),
            )
        ).raise_for_status()

    def get_stream_buffer_size(self) -> tuple[int, TimeUnit]:
        """
        Returns:
            (filebuffersize, filebuffersizetype)
        """
        size_out = ffi.new("unsigned int *")
        type_out = ffi.new("FMOD_TIMEUNIT *")
        FMODResult(
            lib.FMOD_System_GetStreamBufferSize(
                self.cdata,
                size_out,
                type_out,
            )
        ).raise_for_status()
        return int(size_out[0]), TimeUnit(int(type_out[0]))

    def set_3d_settings(self, dopplerscale: float, distancefactor: float, rolloffscale: float) -> None:
        """
        Configure global 3D mixer settings.
        dopplerscale:    Doppler effect intensity (1.0 = default).
        distancefactor:  World units per meter (1.0 = meters, 0.3048 ≈ feet).
        rolloffscale:    Distance attenuation scale (1.0 = default).
        """
        FMODResult(
            lib.FMOD_System_Set3DSettings(
                self.cdata,
                float(dopplerscale),
                float(distancefactor),
                float(rolloffscale),
            )
        ).raise_for_status()

    def get_3d_settings(self) -> tuple[float, float, float]:
        """
        Returns:
            (dopplerscale, distancefactor, rolloffscale)
        """
        dop = ffi.new("float *")
        dist = ffi.new("float *")
        roll = ffi.new("float *")
        FMODResult(
            lib.FMOD_System_Get3DSettings(
                self.cdata,
                dop,
                dist,
                roll,
            )
        ).raise_for_status()
        return float(dop[0]), float(dist[0]), float(roll[0])


    def set_3d_num_listeners(self, numlisteners: int) -> None:
        """
        Set number of simultaneous 3D listeners (e.g., split-screen).
        Typically 1 for most games.
        """
        FMODResult(
            lib.FMOD_System_Set3DNumListeners(
                self.cdata,
                int(numlisteners),
            )
        ).raise_for_status()


    def get_3d_num_listeners(self) -> int:
        """Return current number of 3D listeners."""
        out = ffi.new("int *")
        FMODResult(
            lib.FMOD_System_Get3DNumListeners(
                self.cdata,
                out,
            )
        ).raise_for_status()
        return int(out[0])

    def set_3d_listener_attributes(
        self,
        listener: int,
        *,
        pos: "Vector",
        forward: "Vector",
        up: "Vector",
        vel: "Vector | None" = None,
    ) -> None:
        """
        Set 3D attributes for the given listener.

        Args:
            listener: Listener index (usually 0).
            pos:      Vector for position.
            forward:  Vector for forward (look) direction.
            up:       Vector for up direction.
            vel:      Optional Vector for velocity (may be None).
        """
        p_pos = pos.cdata
        p_vel = vel.cdata if vel is not None else ffi.NULL
        p_fwd = forward.cdata
        p_up  = up.cdata

        FMODResult(
            lib.FMOD_System_Set3DListenerAttributes(
                self.cdata,
                int(listener),
                p_pos,
                p_vel,
                p_fwd,
                p_up,
            )
        ).raise_for_status()


    def get_3d_listener_attributes(
        self,
        listener: int,
    ) -> tuple["Vector", "Vector", "Vector", "Vector"]:
        """
        Get 3D attributes for the given listener.

        Returns:
            (pos, vel, forward, up) as Vector objects.
        """
        pos = Vector()
        vel = Vector()
        fwd = Vector()
        upv = Vector()

        FMODResult(
            lib.FMOD_System_Get3DListenerAttributes(
                self.cdata,
                int(listener),
                pos.cdata,
                vel.cdata,
                fwd.cdata,
                upv.cdata,
            )
        ).raise_for_status()

        return pos, vel, fwd, upv

    def set_3d_rolloff_callback(self, fn):
        """
        Set or clear a custom 3D rolloff callback.

        Args:
            fn: callable or None.
                Signature: fn(channel_addr: int, distance: float) -> float
                Return a gain scalar (0..1+). Keep it extremely fast; no FMOD calls here.
        """
        sig = self._make_cb_sig("float", "FMOD_CHANNELCONTROL *, float")

        def _args(chctl, dist):
            # Map C args -> Python args
            return (self._ptr_address(chctl), float(dist))

        self._install_system_callback(
            name="rolloff",
            setter_cfunc=lib.FMOD_System_Set3DRolloffCallback,
            sig=sig,
            py_fn=fn,
            error_return=1.0,        # safe fallback gain if Python throws
            arg_adapter=_args,
            result_coercer=float,
        )

    def get_3d_rolloff_callback(self):
        """Return the current Python rolloff callback (or None)."""
        return self._get_system_callback("rolloff")

    def mixer_suspend(self) -> None:
        """
        Temporarily suspend FMOD's mixer thread.

        Use when you need to block the audio device or perform operations that
        shouldn’t run concurrently with the mixer. Pair with mixer_resume().
        """
        FMODResult(lib.FMOD_System_MixerSuspend(self.cdata)).raise_for_status()

    def mixer_resume(self) -> None:
        """
        Resume FMOD's mixer thread after mixer_suspend().
        """
        FMODResult(lib.FMOD_System_MixerResume(self.cdata)).raise_for_status()

    @contextmanager
    def mixer_suspended(self):
        """Suspend FMOD's mixer for the duration of the block."""
        self.mixer_suspend()
        try:
            yield
        finally:
            self.mixer_resume()

    def get_speaker_mode_channels(self, mode) -> int:
        """
        Return the number of channels for the given FMOD_SPEAKERMODE.
        Accepts constants.SpeakerMode or int.
        """
        out = ffi.new("int *")
        FMODResult(lib.FMOD_System_GetSpeakerModeChannels(self.cdata, int(mode), out)).raise_for_status()
        return int(out[0])

    def get_default_mix_matrix(self, source_mode: SpeakerMode | int, target_mode: SpeakerMode | int, matrixhop: int) -> list[float]:
        """
        Thin wrapper over FMOD_System_GetDefaultMixMatrix.

        Args (positional, mirroring FMOD):
            source_mode   : SpeakerMode | int
            target_mode   : SpeakerMode | int
            matrixhop     : int  (stride per row; must be >= source channel count)

        Returns:
            Flat row-major list of floats of length (matrixhop * target_channels).
            Indexing: row * matrixhop + col, where row = target channel, col = source channel.
        """
        # Rows = number of target channels
        target_channels = self.get_speaker_mode_channels(target_mode)

        # Safety: ensure hop can hold all source columns (prevents buffer overwrite)
        hop = int(matrixhop)
        source_channels = self.get_speaker_mode_channels(source_mode)
        if hop < source_channels:
            raise ValueError(f"matrixhop ({hop}) must be >= source channel count ({source_channels}).")

        total = hop * target_channels
        buf = ffi.new("float[]", total)

        FMODResult(
            lib.FMOD_System_GetDefaultMixMatrix(
                self.cdata,
                int(source_mode),
                int(target_mode),
                buf,
                hop,
            )
        ).raise_for_status()

        return array('f', (buf[i] for i in range(total)))

    # ---- System level DSP functionality. ----
    
    def lock_dsp(self) -> None:
        FMODResult(lib.FMOD_System_LockDSP(self._ptr.cdata)).raise_for_status()

    def unlock_dsp(self) -> None:
        FMODResult(lib.FMOD_System_UnlockDSP(self._ptr.cdata)).raise_for_status()

    def locked(self, dsp: bool = False):
        @contextmanager
        def _cm():
            with self._lock:
                if dsp:
                    self.lock_dsp()
                try:
                    yield
                finally:
                    if dsp:
                        self.unlock_dsp()
        return _cm()

