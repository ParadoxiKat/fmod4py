from __future__ import annotations

import os
import sys
import struct
import platform
import ctypes.util
from pathlib import Path
from functools import lru_cache
from typing import Iterable, Optional

# Public, so tests can clear it between runs.
_FIND_FMOD_CACHE: dict[tuple[Optional[str], bool], Optional[str]] = {}

_FMOD_ENV_VARS: tuple[str, ...] = ("FMOD_PATH", "FMOD_DIR", "FMOD_CORE_PATH")


# -----------------------
# Platform / naming
# -----------------------

@lru_cache(maxsize=None)
def _is_windows() -> bool:
    return sys.platform.startswith("win")

@lru_cache(maxsize=None)
def _is_macos() -> bool:
    return sys.platform == "darwin"

@lru_cache(maxsize=None)
def _is_linux() -> bool:
    return not _is_windows() and not _is_macos()

@lru_cache(maxsize=None)
def _is_64bit() -> bool:
    return struct.calcsize("P") * 8 == 64

@lru_cache(maxsize=None)
def _candidate_library_names(logging: bool) -> tuple[str, list[str]]:
    """
    Returns (base_name, primary_names)
      base_name:
        - windows: "fmod" or "fmodL"
        - mac/linux: "libfmod" or "libfmodL"
      primary_names: concrete filenames to try first (no versions)
    """
    if _is_windows():
        base = "fmodL" if logging else "fmod"
        return base, [f"{base}.dll"]
    if _is_macos():
        base = "libfmodL" if logging else "libfmod"
        return base, [f"{base}.dylib"]
    # linux
    base = "libfmodL" if logging else "libfmod"
    return base, [f"{base}.so"]


@lru_cache(maxsize=None)
def _current_arch_tokens() -> list[str]:
    """
    Folder-name tokens that indicate the *preferred* architecture
    for the current Python process, ordered by preference.
    """
    m = platform.machine().lower()
    if _is_windows():
        return ["x64", "amd64"] if _is_64bit() else ["x86", "win32"]
    if _is_macos():
        return ["arm64", "aarch64"] if m in ("arm64", "aarch64") else ["x86_64"]
    # linux
    if "aarch64" in m or "arm64" in m:
        return ["aarch64", "arm64"]
    return ["x86_64", "amd64"]


def _arch_rank(path_like: Path, arch_tokens: list[str]) -> int:
    """
    Rank a path based on matching arch token; lower is better.
    Neutral folders (no token) get medium priority.
    """
    s = str(path_like).replace("\\", "/").lower()
    for i, token in enumerate(arch_tokens):
        if f"/{token}/" in s or s.endswith(f"/{token}") or s.startswith(f"{token}/"):
            return i
    return len(arch_tokens)  # neutral


# -----------------------
# Directory patterns
# -----------------------

@lru_cache(maxsize=None)
def _base_patterns_for_os() -> list[str]:
    """
    Common subdir patterns to probe *under a given base*,
    including typical FMOD SDK layouts.
    """
    patterns: list[str] = ["", "lib", "bin", "lib64", "Release", "Debug", "build"]
    sdk_common = ["api/core/lib", "core/lib", "api/lib"]

    if _is_windows():
        archs = ["x64", "x86", "Win64", "Win32", "arm64"]
        nested = [f"{p}/{a}" for a in archs for p in (["lib", "bin"] + sdk_common)]
        patterns += archs + nested + sdk_common
    elif _is_macos():
        archs = ["arm64", "x86_64"]
        nested = [f"{p}/{a}" for a in archs for p in (["lib", "bin"] + sdk_common)]
        patterns += ["Frameworks"] + nested + sdk_common
    else:
        archs = ["x86_64", "aarch64", "arm64", "armhf", "armv7l"]
        multiarch = [
            "lib/x86_64-linux-gnu", "lib64/x86_64-linux-gnu",
            "lib/aarch64-linux-gnu", "lib/arm-linux-gnueabihf", "lib/arm64-linux-gnu",
            "usr/lib/x86_64-linux-gnu", "usr/lib/aarch64-linux-gnu",
            "usr/lib/arm-linux-gnueabihf", "usr/lib/arm64-linux-gnu",
        ]
        nested = [f"{p}/{a}" for a in archs for p in (["lib", "bin", "lib64"] + sdk_common)]
        patterns += archs + nested + multiarch + sdk_common
    return patterns


def _app_bundle_dirs(base: Path) -> list[Path]:
    """macOS .app bundle internal dirs to probe (if base points at an app)."""
    if not (_is_macos() and base.suffix == ".app" and base.is_dir()):
        return []
    cont = base / "Contents"
    out = []
    for p in ("Frameworks", "MacOS", "Resources"):
        d = cont / p
        if d.is_dir():
            out.append(d)
    return out


def _iter_dir_candidates(base: Path, arch_tokens: list[str]) -> Iterable[Path]:
    """Yield candidate subdirs under base, arch-preferred and deduped."""
    seen: set[Path] = set()

    # app bundle internals first (macOS)
    for d in _app_bundle_dirs(base):
        rp = d.resolve()
        if rp not in seen:
            seen.add(rp)
            yield rp

    # then patterns, ordered by arch rank
    ranked = []
    for pat in _base_patterns_for_os():
        d = (base / pat) if pat else base
        if d.is_dir():
            ranked.append(d)
    for d in sorted(ranked, key=lambda p: _arch_rank(p, arch_tokens)):
        rp = d.resolve()
        if rp not in seen:
            seen.add(rp)
            yield rp


# -----------------------
# Linux versioned .so helpers
# -----------------------

def _valid_linux_versioned(candidate: Path, base_name: str) -> bool:
    """Accept libfmod*.so.<digits>[.<digits>]* only."""
    name = candidate.name
    if not name.startswith(base_name + ".so."):
        return False
    tail = name.split(".so.", 1)[1]
    if not tail:
        return False
    parts = tail.split(".")
    return all(part.isdigit() for part in parts)

def _so_version_tuple(candidate: Path) -> tuple[int, ...]:
    name = candidate.name
    if ".so." not in name:
        return ()
    tail = name.split(".so.", 1)[1]
    return tuple(int(p) for p in tail.split(".") if p.isdigit())


# -----------------------
# File validation / lookup
# -----------------------

def _validate_explicit_file(fp: Path, primary_names: list[str], base_name: str) -> bool:
    if not fp.is_file():
        return False
    nm = fp.name
    if _is_windows() or _is_macos():
        return nm.lower() in [n.lower() for n in primary_names]
    # linux
    if nm in primary_names:
        return True
    return _valid_linux_versioned(fp, base_name)

def _try_find_in_dir(d: Path, primary_names: list[str], base_name: str) -> Optional[Path]:
    # direct names
    for nm in primary_names:
        p = d / nm
        if p.is_file():
            return p.resolve()
    # linux: choose highest versioned libfmod.so.*
    if _is_linux():
        hits = [h for h in d.glob(base_name + ".so.*") if h.is_file() and _valid_linux_versioned(h, base_name)]
        if hits:
            hits.sort(key=_so_version_tuple, reverse=True)
            return hits[0].resolve()
    return None


# -----------------------
# Sources: explicit, env, system
# -----------------------

def _explicit_override(path_arg: str | os.PathLike | None,
                       primary_names: list[str],
                       base_name: str,
                       arch_tokens: list[str]) -> Optional[Path]:
    if path_arg is None:
        return None
    base = Path(path_arg)
    if base.is_file():
        return base.resolve() if _validate_explicit_file(base, primary_names, base_name) else None
    if base.is_dir():
        for d in _iter_dir_candidates(base, arch_tokens):
            found = _try_find_in_dir(d, primary_names, base_name)
            if found:
                return found
    return None  # exclusive per spec

def _env_override(primary_names: list[str], base_name: str, arch_tokens: list[str]) -> tuple[bool, Optional[Path]]:
    """
    Returns (handled_exclusively, result_or_none).
    If any env var is set, we *always* return (True, result) where result may be None (exclusive).
    If none set, returns (False, None).
    """
    for var in _FMOD_ENV_VARS:
        val = os.environ.get(var)
        if not val:
            continue
        base = Path(val)
        if base.is_file():
            return True, (base.resolve() if _validate_explicit_file(base, primary_names, base_name) else None)
        if base.is_dir():
            for d in _iter_dir_candidates(base, arch_tokens):
                found = _try_find_in_dir(d, primary_names, base_name)
                if found:
                    return True, found
        return True, None  # env provided but not usable → still exclusive
    return False, None


def _system_candidates() -> list[Path]:
    """Build the ordered list of system bases to probe (CWD intentionally omitted)."""
    out: list[Path] = []

    # package dir (this file)
    try:
        out.append(Path(__file__).resolve().parent)
    except NameError:
        pass

    # frozen / executable dirs
    if getattr(sys, "frozen", False):
        out.append(Path(sys.executable).resolve().parent)
        _meipass = getattr(sys, "_MEIPASS", None)
        if _meipass:
            out.append(Path(_meipass).resolve())
    else:
        out.append(Path(sys.executable).resolve().parent)

    # PATH-style envs
    def _split_env_paths(var: str, sep: Optional[str] = None) -> list[Path]:
        val = os.environ.get(var)
        if not val:
            return []
        if sep is None:
            sep = ";" if _is_windows() else ":"
        return [Path(p) for p in val.split(sep) if p]

    out += _split_env_paths("PATH")
    if _is_linux():
        out += _split_env_paths("LD_LIBRARY_PATH")
    if _is_macos():
        out += _split_env_paths("DYLD_LIBRARY_PATH")

    # OS-standard lib dirs
    if _is_windows():
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        out += [Path(system_root) / "System32", Path(system_root) / "SysWOW64"]
    elif _is_macos():
        out += [Path("/usr/local/lib"), Path("/opt/homebrew/lib"), Path("/opt/local/lib"), Path.home() / "lib"]
    else:
        out += [
            Path("/usr/local/lib"), Path("/usr/local/lib64"),
            Path("/usr/lib"), Path("/usr/lib64"),
            Path("/lib"), Path("/lib64"),
            Path("/usr/lib/x86_64-linux-gnu"), Path("/usr/lib/aarch64-linux-gnu"),
            Path("/usr/lib/arm-linux-gnueabihf"), Path("/usr/lib/arm64-linux-gnu"),
            Path("/lib/x86_64-linux-gnu"), Path("/lib/aarch64-linux-gnu"),
            Path("/lib/arm-linux-gnueabihf"), Path("/lib/arm64-linux-gnu"),
            Path.home() / ".local" / "lib",
        ]

    # Typical FMOD SDK spots
    if _is_windows():
        out += [
            Path(r"C:\Program Files\FMOD SoundSystem\FMOD Studio API Windows\api\core\lib\x64"),
            Path(r"C:\Program Files (x86)\FMOD SoundSystem\FMOD Studio API Windows\api\core\lib\x64"),
            Path(r"C:\Program Files (x86)\FMOD SoundSystem\FMOD Studio API Windows\api\core\lib\x86"),
        ]
    elif _is_macos():
        out += [
            Path("/Applications/FMOD Studio") / "api" / "core" / "lib",
            Path("/Applications/FMOD Studio API") / "api" / "core" / "lib",
        ]
    else:
        out += [
            Path("/opt/fmod"),
            Path("/opt/fmod/api/core/lib"),
            Path("/opt/fmodstudio/api/core/lib"),
            Path("/opt/FMOD/api/core/lib"),
        ]

    # Dedup + existence filter, preserving order
    seen: set[Path] = set()
    ordered: list[Path] = []
    for p in out:
        try:
            rp = p.resolve()
        except Exception:
            continue
        if rp not in seen and rp.exists():
            seen.add(rp)
            ordered.append(rp)
    return ordered


def _ctypes_find_library(base_name: str, primary_names: list[str], ordered_dirs: list[Path]) -> Optional[Path]:
    """
    Last-ditch: use ctypes.util.find_library("fmod"/"fmodL"). If it returns a
    name, try to resolve to an absolute path or locate within known dirs.
    """
    # probe name: "fmodL" or "fmod" (strip "lib" on unix)
    probe = "fmodL" if base_name.endswith("L") else "fmod"
    hint = ctypes.util.find_library(probe)
    if not hint:
        return None

    cand = Path(hint)
    if cand.is_absolute() and _validate_explicit_file(cand, primary_names, base_name):
        return cand.resolve()

    # otherwise, search for the filename among ordered dirs
    filename = cand.name
    for base in ordered_dirs:
        maybe = base / filename
        if maybe.is_file() and _validate_explicit_file(maybe, primary_names, base_name):
            return maybe.resolve()
    return None


# -----------------------
# Public API
# -----------------------

def find_fmod_library(path: Optional[str | os.PathLike] = None, logging: bool = False) -> Optional[str]:
    """
    Locate the FMOD *core* runtime library and return its full path (string),
    or None if not found.

    Priority:
      1) Explicit path (exclusive; accepts dir or full file)
      2) Env var override: FMOD_PATH / FMOD_DIR / FMOD_CORE_PATH (exclusive)
      3) System candidates (safe order; CWD intentionally omitted)
      4) ctypes.util.find_library fallback

    'logging' selects the 'L' build (fmodL / libfmodL.*) vs normal.
    """
    cache_key = (str(path) if path is not None else None, logging)
    if cache_key in _FIND_FMOD_CACHE:
        return _FIND_FMOD_CACHE[cache_key]

    base_name, primary_names = _candidate_library_names(logging)
    arch_tokens = _current_arch_tokens()

    # 1) explicit (exclusive)
    got = _explicit_override(path, primary_names, base_name, arch_tokens)
    if path is not None:
        _FIND_FMOD_CACHE[cache_key] = (str(got) if got else None)
        return _FIND_FMOD_CACHE[cache_key]

    # 2) env (exclusive if any env var is set)
    handled, env_result = _env_override(primary_names, base_name, arch_tokens)
    if handled:
        _FIND_FMOD_CACHE[cache_key] = (str(env_result) if env_result else None)
        return _FIND_FMOD_CACHE[cache_key]

    # 3) system candidates
    ordered_dirs = _system_candidates()
    for base in ordered_dirs:
        for d in _iter_dir_candidates(base, arch_tokens):
            found = _try_find_in_dir(d, primary_names, base_name)
            if found:
                _FIND_FMOD_CACHE[cache_key] = str(found)
                return _FIND_FMOD_CACHE[cache_key]

    # 4) ctypes fallback
    found = _ctypes_find_library(base_name, primary_names, ordered_dirs)
    _FIND_FMOD_CACHE[cache_key] = (str(found) if found else None)
    return _FIND_FMOD_CACHE[cache_key]
