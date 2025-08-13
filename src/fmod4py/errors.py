from __future__ import annotations
from typing import Dict, Type
from .constants import Result
from .result import pretty_label

class FMODError(Exception):
    """Base for all FMOD-related errors."""
    code: int = -1
    raw_name: str = "UNKNOWN"

    def __str__(self) -> str:
        return f"{pretty_label(self.raw_name)} (code={self.code}, name={self.raw_name})"

_BUILT = False
_CODE_TO_EXC: Dict[int, Type[FMODError]] = {}
__all__ = ["FMODError", "exception_for_code"]

def _class_name_for(enum_name: str) -> str:
    """
    enum_name: e.g., 'ERR_BADCOMMAND' or 'ERR_HTTP_SERVER_ERROR'
    pretty_label(enum_name): 'Bad Command' or 'HTTP Server Error'
    class name: 'BadCommandError' or 'HTTPServerError' (no double 'Error')
    """
    label = pretty_label(enum_name)                # human-friendly, spaced
    cleaned = "".join(ch for ch in label if ch.isalnum())  # drop spaces/punct, keep case
    if not cleaned.endswith("Error"):
        cleaned += "Error"
    return cleaned

def _build_exceptions() -> None:
    global _BUILT
    if _BUILT:
        return # Already run — noop
    mod_globals = globals()
    for name, member in Result.__members__.items():
        if name == "OK":
            continue
        code = int(member)
        cls_name = _class_name_for(name)
        attrs = {"code": code, "raw_name": f'FMOD_{member.name}'}
        exc_cls = type(cls_name, (FMODError,), attrs)

        # keep for numeric lookups
        _CODE_TO_EXC[code] = exc_cls

        # export on the module so it shows up in dir() and is importable
        if cls_name not in mod_globals: mod_globals[cls_name] = exc_cls
        if cls_name not in __all__: __all__.append(cls_name)
    _BUILT = True

_build_exceptions()

def exception_for_code(code: int) -> Type[FMODError]:
    """Return the exception class for a result code; defaults to FMODError."""
    return _CODE_TO_EXC.get(code, FMODError)
