from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Iterable, Tuple
from .constants import Result 

# -------- build maps from the IntEnum once --------
_NAME_TO_CODE: Dict[str, int] = {name: int(member) for name, member in Result.__members__.items()}
_CODE_TO_NAME: Dict[int, str] = {int(member): name for name, member in Result.__members__.items()}
_FMOD_OK: int = int(Result.OK)

# -------- public API: raw lookups --------
def result_name(code: int) -> str:
    """Return enum name for a code, e.g. 2 -> 'ERR_CHANNEL_ALLOC'."""
    return _CODE_TO_NAME.get(code, f"UNKNOWN({code})")

def result_code(name: str) -> int | None:
    """Return numeric code for a name, e.g. 'ERR_CHANNEL_ALLOC' -> 2."""
    return _NAME_TO_CODE.get(name)

def iter_results() -> Iterable[Tuple[str, int]]:
    """Iterate (name, code) pairs from Result enum."""
    return _NAME_TO_CODE.items()

# -------- presentation helpers (pretty, optional) --------
_pretty_labels = {
    # NOTE: keys here are suffix parts WITHOUT a prefix; we normalize below.
    "BADCOMMAND": "BAD_COMMAND",
    "DSP_DONTPROCESS": "DSP_DONT_PROCESS",
    "DSP_INUSE": "DSP_IN_USE",
    "DSP_NOTFOUND": "DSP_NOT_FOUND",
    "FILE_COULDNOTSEEK": "FILE_COULD_NOT_SEEK",
    "FILE_DISKEJECTED": "FILE_DISK_EJECTED",
    "FILE_ENDOFDATA": "FILE_END_OF_DATA",
    "FILE_NOTFOUND": "FILE_NOT_FOUND",
    "MAXAUDIBLE": "MAX_AUDIBLE",
    "MEMORY_CANTPOINT": "MEMORY_CANT_POINT", 
    "NEEDSHARDWARE": "NEEDS_HARDWARE",
    "NOTREADY": "NOT_READY",
    "OUTPUT_CREATEBUFFER": "OUTPUT_CREATE_BUFFER",
    "OUTPUT_DRIVERCALL": "OUTPUT_DRIVER_CALL",
    "OUTPUT_NODRIVERS": "OUTPUT_NO_DRIVERS",
    "REVERB_CHANNELGROUP": "REVERB_CHANNEL_GROUP",
    "SUBSOUND_CANTMOVE": "SUBSOUND_CANT_MOVE",
    "TAGNOTFOUND": "TAG_NOT_FOUND",
    "TOOMANYCHANNELS": "TOO_MANY_CHANNELS",
    "EVENT_NOTFOUND": "EVENT_NOT_FOUND",
    "TOOMANYSAMPLES": "TOO_MANY_SAMPLES",
}
_upper_parts = frozenset({"dma", "dsp", "eof", "http", "url"})

def _strip_prefix(raw_name: str) -> str:
    # Accept either 'FMOD_ERR_FOO' or 'ERR_FOO' or 'FMOD_OK'/'OK' shapes.
    if raw_name.startswith("FMOD_ERR_"):
        return raw_name.removeprefix("FMOD_ERR_")
    if raw_name.startswith("ERR_"):
        return raw_name.removeprefix("ERR_")
    if raw_name in ("FMOD_OK", "OK"):
        return "OK"
    return raw_name

def pretty_label(raw_name: str) -> str:
    """
    Make a human-facing label from a raw FMOD-ish name.
    'ERR_CHANNEL_STOLEN' -> 'Channel Stolen'
    'OK' -> 'OK'
    """
    base = _strip_prefix(raw_name)
    if base == "OK":
        return "OK"

    base = _pretty_labels.get(base, base)
    parts = base.split("_")
    out = []
    for part in parts:
        low = part.lower()
        out.append(part.upper() if low in _upper_parts else part.capitalize())
    return " ".join(out)

# -------- value object --------
@dataclass(frozen=True, slots=True)
class FMODResult:
    code: int

    @property
    def name(self) -> str:
        return f'FMOD_{result_name(self.code)}'

    @property
    def ok(self) -> bool:
        return self.code == _FMOD_OK

    def __bool__(self) -> bool:
        return self.ok

    def raise_for_status(self) -> None:
        """Raise a specific FMOD exception for this code if not OK."""
        if self.ok:
            return
        from .errors import exception_for_code  # local to avoid cycles
        raise exception_for_code(self.code)()

    def __repr__(self) -> str:
        status = "OK" if self.ok else "ERROR"
        return f"<FMODResult {status} {self.name} ({self.code})>"
