from __future__ import annotations
from importlib.resources import files
from string import Template
from functools import lru_cache
import re

# Accept only files like "00_prelude.cdef.h", "20_system.cdef.h", ...
_SUFFIX = ".cdef.h"
_PREFIX = re.compile(r"^(\d+)_")

def _sort_key(name: str):
    m = _PREFIX.match(name)
    return (int(m.group(1)) if m else 10**9, name)

def _iter_parts():
    base = files(__name__)             # this package's data, zip-safe
    for p in base.iterdir():
        if p.is_file() and p.name.endswith(_SUFFIX):
            yield p

@lru_cache(maxsize=1)
def _concat() -> str:
    """Read, sort, and concatenate all .cdef.h fragments."""
    parts = sorted(_iter_parts(), key=lambda p: _sort_key(p.name))
    if not parts:
        raise RuntimeError("No .cdef.h fragments found in fmod4py/cdef")
    return "\n\n".join(p.read_text(encoding="utf-8").strip() for p in parts)

def cdef_filenames() -> list[str]:
    return [p.name for p in sorted(_iter_parts(), key=lambda p: _sort_key(p.name))]

def load_cdef(*, F_CALL: str = "") -> str:
    # Requires all braces in fragments pre-escaped to {{ }}
    return _concat().format(F_CALL=F_CALL)

