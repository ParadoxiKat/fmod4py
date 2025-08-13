from __future__ import annotations

from typing import Iterable, Tuple, overload

from .fmod_ffi import ffi

_FMOD_VECTOR_PTR_T = ffi.typeof("FMOD_VECTOR *")
_FMOD_VECTOR_T     = ffi.typeof("FMOD_VECTOR")

def _is_vec_ptr(obj) -> bool:
    try:
        return ffi.typeof(obj) == _FMOD_VECTOR_PTR_T
    except TypeError:
        return False

def _is_vec_struct(obj) -> bool:
    try:
        return ffi.typeof(obj) == _FMOD_VECTOR_T
    except TypeError:
        return False

class Vector:
    """
    Lightweight wrapper around FMOD_VECTOR.

    Construction:
      Vector()                  -> (0, 0, 0)
      Vector(x)                 -> (x, 0, 0)
      Vector(x, y)              -> (x, y, 0)
      Vector(x, y, z)           -> (x, y, z)
      Vector(cdata_FMOD_VECTOR) -> wraps existing pointer/struct

    Notes:
      - If constructed from an existing FMOD_VECTOR* pointer, we *borrow* it
        (no new allocation); mutations of x/y/z update that pointer.
      - If constructed from numbers (or a by-value FMOD_VECTOR), we allocate
        our own FMOD_VECTOR* and own its lifetime.
      - `.cdata` yields `FMOD_VECTOR*` ready for FMOD calls.
    """

    __slots__ = ("_vec", "_owned")

    @overload
    def __init__(self) -> None: ...
    @overload
    def __init__(self, x: float) -> None: ...
    @overload
    def __init__(self, x: float, y: float) -> None: ...
    @overload
    def __init__(self, x: float, y: float, z: float) -> None: ...
    @overload
    def __init__(self, vec_cdata) -> None: ...  # FMOD_VECTOR* or FMOD_VECTOR by-value

    def __init__(self, *args):
        # Wrap an existing FMOD_VECTOR* (borrow; no allocation)
        if len(args) == 1 and _is_vec_ptr(args[0]):
            self._vec = args[0]
            self._owned = False
            return

        # Accept a by-value FMOD_VECTOR (copy into a new pointer we own)
        if len(args) == 1 and _is_vec_struct(args[0]):
            self._vec = ffi.new("FMOD_VECTOR *")
            self._vec[0].x = float(args[0].x)
            self._vec[0].y = float(args[0].y)
            self._vec[0].z = float(args[0].z)
            self._owned = True
            return

        # Numbers / iterable cases
        if len(args) == 0:
            x = y = z = 0.0
        elif len(args) == 1:
            a = args[0]
            if isinstance(a, (int, float)):
                x, y, z = float(a), 0.0, 0.0
            else:
                try:
                    xs = list(a)  # iterable like (x,y[,z])
                except TypeError:
                    raise TypeError(
                        f"Vector: expected number(s), iterable, or FMOD_VECTOR; got {type(a).__name__}"
                    )
                if len(xs) == 2:
                    x, y, z = float(xs[0]), float(xs[1]), 0.0
                elif len(xs) == 3:
                    x, y, z = float(xs[0]), float(xs[1]), float(xs[2])
                else:
                    raise ValueError(f"Vector: iterable must have length 2 or 3, got {len(xs)}")
        elif len(args) == 2:
            x, y = args
            x, y, z = float(x), float(y), 0.0
        elif len(args) == 3:
            x, y, z = args
            x, y, z = float(x), float(y), float(z)
        else:
            raise TypeError("Vector: expected 0-3 numeric args, an iterable (x,y[,z]), or FMOD_VECTOR")

        self._vec = ffi.new("FMOD_VECTOR *")
        self._vec[0].x = x
        self._vec[0].y = y
        self._vec[0].z = z
        self._owned = True

    # ---- properties keep Python attrs <-> C memory in sync ----

    @property
    def x(self) -> float:
        return float(self._vec[0].x)

    @x.setter
    def x(self, v: float) -> None:
        self._vec[0].x = float(v)

    @property
    def y(self) -> float:
        return float(self._vec[0].y)

    @y.setter
    def y(self, v: float) -> None:
        self._vec[0].y = float(v)

    @property
    def z(self) -> float:
        return float(self._vec[0].z)

    @z.setter
    def z(self, v: float) -> None:
        self._vec[0].z = float(v)

    # ---- core accessors ----

    @property
    def cdata(self):
        """Return FMOD_VECTOR* suitable for passing to FMOD calls."""
        return self._vec

    @property
    def owned(self) -> bool:
        """True if this instance allocated its own FMOD_VECTOR*."""
        return self._owned

    def to_tuple(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)

    def copy(self) -> "Vector":
        """Deep copy (allocates a new FMOD_VECTOR*)."""
        return Vector(self.x, self.y, self.z)

    # ---- sugar ----

    def __iter__(self):
        yield self.x
        yield self.y
        yield self.z

    def __repr__(self) -> str:
        addr = int(ffi.cast("uintptr_t", self._vec)) if self._vec != ffi.NULL else 0
        src = "owned" if self._owned else "borrowed"
        return f"<Vector {self.x:.3f},{self.y:.3f},{self.z:.3f} ({src}) 0x{addr:x}>"

    def __eq__(self, other) -> bool:
        if isinstance(other, Vector):
            return self.to_tuple() == other.to_tuple()
        try:
            ox, oy, oz = other  # accept 3-tuple comparison
            return (self.x, self.y, self.z) == (float(ox), float(oy), float(oz))
        except Exception:
            return NotImplemented
