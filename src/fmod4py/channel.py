from __future__ import annotations
from contextlib import contextmanager
from typing import Optional, Self

from .fmod_ffi import ffi, lib
from .result import FMODResult
from .ptr import ChannelPtr
from .vector import Vector


class Channel:
    """
    High-level channel handle returned by System.play_sound(...).

    - You don't 'own' the underlying FMOD_CHANNEL: FMOD manages its lifetime.
    - After stop() or natural end, certain operations will fail or be no-ops.
    """

    __slots__ = ("_sys", "_ptr")

    def __init__(self, system, ptr: ChannelPtr):
        self._sys = system
        self._ptr = ptr

    # --------------- basic controls ---------------

    def set_paused(self, paused: bool) -> None:
        FMODResult(lib.FMOD_Channel_SetPaused(self._ptr.cdata, 1 if paused else 0)).raise_for_status()

    def get_paused(self) -> bool:
        p = ffi.new("FMOD_BOOL *")
        FMODResult(lib.FMOD_Channel_GetPaused(self._ptr.cdata, p)).raise_for_status()
        return bool(p[0])

    @contextmanager
    def paused(self):
        was = self.get_paused()
        self.set_paused(True)
        try: yield self
        finally: self.set_paused(was)

    def is_playing(self) -> bool:
        playing = ffi.new("FMOD_BOOL *")
        FMODResult(lib.FMOD_Channel_IsPlaying(self._ptr.cdata, playing)).raise_for_status()
        return bool(playing[0])

    def stop(self) -> None:
        # Stop is idempotent; after this, pointer may still be valid briefly but
        # treat it as done and invalidate our handle.
        FMODResult(lib.FMOD_Channel_Stop(self._ptr.cdata)).raise_for_status()
        self._ptr.invalidate()

    # --------------- gain / pitch / pan ---------------

    def set_volume(self, vol: float) -> None:
        """Linear 0.0–1.0, can exceed 1.0 if you want (FMOD allows >1.0)."""
        FMODResult(lib.FMOD_Channel_SetVolume(self._ptr.cdata, float(vol))).raise_for_status()

    def get_volume(self) -> float:
        v = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_GetVolume(self._ptr.cdata, v)).raise_for_status()
        return float(v[0])

    def set_pitch_factor(self, factor: float) -> None:
        """
        Set pitch as a multiplicative factor (1.0 = original, 2.0 = +12 semitones).
        """
        FMODResult(lib.FMOD_Channel_SetPitch(self._ptr.cdata, float(factor))).raise_for_status()

    def get_pitch_factor(self) -> float:
        f = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_GetPitch(self._ptr.cdata, f)).raise_for_status()
        return float(f[0])

    def set_semitones(self, semitones: float) -> None:
        """
        Convenience: convert semitones to FMOD pitch factor.
        """
        factor = 2.0 ** (semitones / 12.0)
        self.set_pitch_factor(factor)

    def set_pan(self, pan: float) -> None:
        """
        -1.0 = full left, 0.0 = center, +1.0 = full right.
        """
        FMODResult(lib.FMOD_Channel_SetPan(self._ptr.cdata, float(pan))).raise_for_status()

    # --------------- position ---------------

    def get_position(self, timeunit: int) -> int:
        """
        Get playback position (e.g., TIMEUNIT_MS/TIMEUNIT_PCM).
        """
        pos = ffi.new("unsigned int *")
        FMODResult(lib.FMOD_Channel_GetPosition(self._ptr.cdata, pos, timeunit)).raise_for_status()
        return int(pos[0])

    def set_position(self, pos: int, timeunit: int) -> None:
        FMODResult(lib.FMOD_Channel_SetPosition(self._ptr.cdata, int(pos), timeunit)).raise_for_status()

    # --------------- 3D basics (optional, safe to add now) ---------------

    # --------------- 3D getters and extras (Vector-enabled) ---------------

    def set_3d_attributes(
        self,
        pos: Vector | tuple[float, float, float],
        vel: Vector | tuple[float, float, float] | None = None,
    ) -> None:
        """
        Set 3D position/velocity for this channel.
        Accepts Vector or (x, y, z) tuples.
        """
        pos_vec = pos if isinstance(pos, Vector) else Vector(pos)
        if vel is None:
            vel_vec = Vector() # Zero vector
        else:
            vel_vec = vel if isinstance(vel, Vector) else Vector(vel)
        vel_c = vel_vec.cdata

        FMODResult(
            lib.FMOD_Channel_Set3DAttributes(self._ptr.cdata, pos_vec.cdata, vel_c)
        ).raise_for_status()

    def get_3d_attributes(self) -> tuple[Vector, Vector]:
        """
        Return (position: Vector, velocity: Vector).
        """
        pos = ffi.new("FMOD_VECTOR *")
        vel = ffi.new("FMOD_VECTOR *")
        FMODResult(lib.FMOD_Channel_Get3DAttributes(self._ptr.cdata, pos, vel)).raise_for_status()
        return Vector(pos), Vector(vel)

    def set_3d_min_max_distance(self, mindistance: float, maxdistance: float) -> None:
        """
        Set 3D attenuation range (in world units).
        """
        FMODResult(
            lib.FMOD_Channel_Set3DMinMaxDistance(self._ptr.cdata, float(mindistance), float(maxdistance))
        ).raise_for_status()

    def get_3d_min_max_distance(self) -> tuple[float, float]:
        """
        Get 3D attenuation range -> (mindistance, maxdistance).
        """
        minp = ffi.new("float *")
        maxp = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DMinMaxDistance(self._ptr.cdata, minp, maxp)).raise_for_status()
        return float(minp[0]), float(maxp[0])

    def set_3d_cone_settings(self, inside_angle_deg: float, outside_angle_deg: float, outside_volume: float) -> None:
        """
        Set directional cone (degrees) and outside-of-cone volume (linear gain, >1.0 allowed).
        """
        FMODResult(
            lib.FMOD_Channel_Set3DConeSettings(
                self._ptr.cdata, float(inside_angle_deg), float(outside_angle_deg), float(outside_volume)
            )
        ).raise_for_status()

    def get_3d_cone_settings(self) -> tuple[float, float, float]:
        """
        Get (inside_angle_deg, outside_angle_deg, outside_volume).
        """
        inside = ffi.new("float *")
        outside = ffi.new("float *")
        outvol = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DConeSettings(self._ptr.cdata, inside, outside, outvol)).raise_for_status()
        return float(inside[0]), float(outside[0]), float(outvol[0])

    def set_3d_cone_orientation(self, orientation: Vector | tuple[float, float, float]) -> None:
        """
        Set cone forward vector. (Unit vector recommended.)
        """
        ori = orientation if isinstance(orientation, Vector) else Vector(orientation)
        FMODResult(lib.FMOD_Channel_Set3DConeOrientation(self._ptr.cdata, ori.cdata)).raise_for_status()

    def get_3d_cone_orientation(self) -> Vector:
        """
        Get cone forward vector as a Vector.
        """
        ori = ffi.new("FMOD_VECTOR *")
        FMODResult(lib.FMOD_Channel_Get3DConeOrientation(self._ptr.cdata, ori)).raise_for_status()
        return Vector(ori)

    def set_3d_custom_rolloff(self, points: list[Vector] | list[tuple[float, float, float]]) -> None:
        """
        Provide a custom distance rolloff curve as a sequence of points.
        Each point is (x=distance, y=gain, z=ignored) or a Vector.
        """
        if not points:
            # FMOD expects at least 1 point if you call this.
            arr = ffi.NULL
            n = 0
        else:
            data = []
            for p in points:
                if isinstance(p, Vector):
                    data.append({"x": float(p.x), "y": float(p.y), "z": float(p.z)})
                else:
                    x, y, z = p
                    data.append({"x": float(x), "y": float(y), "z": float(z)})
            arr = ffi.new("FMOD_VECTOR[]", data)
            n = len(data)
        FMODResult(lib.FMOD_Channel_Set3DCustomRolloff(self._ptr.cdata, arr, int(n))).raise_for_status()

    def get_3d_custom_rolloff(self) -> list[Vector]:
        """
        Retrieve the current custom rolloff points as a list[Vector].
        (Values are copied; no ownership of FMOD memory.)
        """
        points_pp = ffi.new("FMOD_VECTOR **")
        count_p = ffi.new("int *")
        FMODResult(lib.FMOD_Channel_Get3DCustomRolloff(self._ptr.cdata, points_pp, count_p)).raise_for_status()
        count = int(count_p[0])
        if not points_pp[0] or count <= 0:
            return []
        pts = points_pp[0]
        out: list[Vector] = []
        for i in range(count):
            v = pts[i]
            out.append(Vector(float(v.x), float(v.y), float(v.z)))
        return out

    def set_3d_occlusion(self, direct_occlusion: float, reverb_occlusion: float) -> None:
        FMODResult(
            lib.FMOD_Channel_Set3DOcclusion(self._ptr.cdata, float(direct_occlusion), float(reverb_occlusion))
        ).raise_for_status()

    def get_3d_occlusion(self) -> tuple[float, float]:
        direct_p = ffi.new("float *")
        reverb_p = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DOcclusion(self._ptr.cdata, direct_p, reverb_p)).raise_for_status()
        return float(direct_p[0]), float(reverb_p[0])

    def set_3d_spread(self, angle_deg: float) -> None:
        FMODResult(lib.FMOD_Channel_Set3DSpread(self._ptr.cdata, float(angle_deg))).raise_for_status()

    def get_3d_spread(self) -> float:
        ang_p = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DSpread(self._ptr.cdata, ang_p)).raise_for_status()
        return float(ang_p[0])

    def set_3d_level(self, level: float) -> None:
        """
        Scales 3D panning/attenuation. 1.0 = normal, 0.0 = fully 2D.
        """
        FMODResult(lib.FMOD_Channel_Set3DLevel(self._ptr.cdata, float(level))).raise_for_status()

    def get_3d_level(self) -> float:
        lvl_p = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DLevel(self._ptr.cdata, lvl_p)).raise_for_status()
        return float(lvl_p[0])

    def set_3d_doppler_level(self, level: float) -> None:
        """
        Doppler intensity scale. 0.0 disables doppler shift.
        """
        FMODResult(lib.FMOD_Channel_Set3DDopplerLevel(self._ptr.cdata, float(level))).raise_for_status()

    def get_3d_doppler_level(self) -> float:
        lvl_p = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DDopplerLevel(self._ptr.cdata, lvl_p)).raise_for_status()
        return float(lvl_p[0])

    def set_3d_distance_filter(self, custom: bool, custom_level: float, center_freq: float) -> None:
        """
        Enable/disable a distance filter and set its parameters.
        """
        FMODResult(
            lib.FMOD_Channel_Set3DDistanceFilter(
                self._ptr.cdata,
                1 if custom else 0,
                float(custom_level),
                float(center_freq),
            )
        ).raise_for_status()

    def get_3d_distance_filter(self) -> tuple[bool, float, float]:
        custom_p = ffi.new("FMOD_BOOL *")
        level_p = ffi.new("float *")
        freq_p = ffi.new("float *")
        FMODResult(lib.FMOD_Channel_Get3DDistanceFilter(self._ptr.cdata, custom_p, level_p, freq_p)).raise_for_status()
        return bool(custom_p[0]), float(level_p[0]), float(freq_p[0])

    # --------------- niceties ---------------

    def __enter__(self) -> Self:
        self._sys._lock.acquire()
        return self

    def __exit__(self, et, ev, tb):
        self._sys._lock.release()

    def __bool__(self) -> bool:
        return bool(self._ptr)

    def __repr__(self) -> str:
        return f"<Channel {self._ptr!r}>"
