# tests/test_find_fmod_library.py

import os
import sys
import platform
from pathlib import Path

import pytest

import fmod4py._find_fmod as locator
from fmod4py._find_fmod import find_fmod_library


# -----------------------
# Helpers for tests
# -----------------------

def lib_names_for_platform(logging: bool) -> list[str]:
    if sys.platform.startswith("win"):
        return ["fmodL.dll"] if logging else ["fmod.dll"]
    elif sys.platform == "darwin":
        return ["libfmodL.dylib"] if logging else ["libfmod.dylib"]
    else:
        return ["libfmodL.so"] if logging else ["libfmod.so"]


def base_name_for_platform(logging: bool) -> str:
    if sys.platform.startswith("win"):
        return "fmodL" if logging else "fmod"
    else:
        return "libfmodL" if logging else "libfmod"


def current_arch_tokens_for_tests() -> list[str]:
    """
    Prefer using the module's notion of arch tokens so we test the same policy.
    Fall back to a simple guess if unavailable.
    """
    if hasattr(locator, "_current_arch_tokens"):
        return locator._current_arch_tokens()
    m = platform.machine().lower()
    if sys.platform.startswith("win"):
        return ["x64", "amd64"] if (8 * (sys.maxsize.bit_length() // 8) == 64) else ["x86", "win32"]
    if sys.platform == "darwin":
        return ["arm64", "aarch64"] if m in ("arm64", "aarch64") else ["x86_64"]
    if "aarch64" in m or "arm64" in m:
        return ["aarch64", "arm64"]
    return ["x86_64", "amd64"]


# -----------------------
# Global cleanup (caches & env) so tests are independent
# -----------------------

@pytest.fixture(autouse=True)
def _clear_caches_and_env(monkeypatch: pytest.MonkeyPatch):
    # Clear the public memo cache
    cache = getattr(locator, "_FIND_FMOD_CACHE", None)
    if isinstance(cache, dict):
        cache.clear()

    # Clear lru_cache helpers if present
    for name in (
        "_candidate_library_names",
        "_current_arch_tokens",
        "_base_patterns_for_os",
        "_is_windows",
        "_is_macos",
        "_is_linux",
        "_is_64bit",
    ):
        func = getattr(locator, name, None)
        if callable(func) and hasattr(func, "cache_clear"):
            func.cache_clear()

    # Ensure no FMOD_* env vars leak between tests
    for var in ("FMOD_PATH", "FMOD_DIR", "FMOD_CORE_PATH"):
        monkeypatch.delenv(var, raising=False)

    yield

    # Clear again after each test
    if isinstance(cache, dict):
        cache.clear()
    for name in (
        "_candidate_library_names",
        "_current_arch_tokens",
        "_base_patterns_for_os",
        "_is_windows",
        "_is_macos",
        "_is_linux",
        "_is_64bit",
    ):
        func = getattr(locator, name, None)
        if callable(func) and hasattr(func, "cache_clear"):
            func.cache_clear()


# -----------------------
# Tests
# -----------------------

@pytest.mark.parametrize("logging_flag", [False, True])
def test_explicit_directory_is_exclusive_and_finds_nested_sdk(tmp_path: Path, logging_flag: bool):
    names = lib_names_for_platform(logging_flag)
    arch = current_arch_tokens_for_tests()[0]
    libdir = tmp_path / "api" / "core" / "lib" / arch
    libdir.mkdir(parents=True)
    libfile = libdir / names[0]
    libfile.write_bytes(b"fake")

    result = find_fmod_library(path=str(tmp_path), logging=logging_flag)
    assert result is not None
    assert Path(result) == libfile.resolve()


def test_explicit_full_file_path_is_accepted(tmp_path: Path):
    names = lib_names_for_platform(logging=False)
    libfile = tmp_path / names[0]
    libfile.write_bytes(b"fake")
    result = find_fmod_library(path=str(libfile), logging=False)
    assert result is not None
    assert Path(result) == libfile.resolve()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Versioned .so behavior specific to Linux")
def test_explicit_full_versioned_file_path_is_accepted_linux(tmp_path: Path):
    base = base_name_for_platform(logging=False)
    libfile = tmp_path / f"{base}.so.13.4.2"
    libfile.write_bytes(b"x")
    result = find_fmod_library(path=str(libfile), logging=False)
    assert result is not None
    assert Path(result) == libfile.resolve()


def test_env_dir_is_exclusive_over_system(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Valid lib in env dir
    names = lib_names_for_platform(logging=False)
    envdir = tmp_path / "env_base" / "lib"
    envdir.mkdir(parents=True)
    envfile = envdir / names[0]
    envfile.write_bytes(b"env")

    # Also create a system candidate with a *different* file, to prove exclusivity
    sysdir = tmp_path / "system_base" / "lib"
    sysdir.mkdir(parents=True)
    (sysdir / names[0]).write_bytes(b"sys")

    monkeypatch.setenv("FMOD_PATH", str(envdir.parent))
    # Force system candidates to our synthetic dir only
    monkeypatch.setattr(locator, "_system_candidates", lambda: [sysdir.parent])

    result = find_fmod_library(logging=False)
    assert result is not None
    assert Path(result) == envfile.resolve()


def test_env_dir_invalid_is_exclusive_and_returns_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Empty env dir
    empty = tmp_path / "empty"
    empty.mkdir()
    # Make sure system would otherwise succeed to prove we don't fall back
    names = lib_names_for_platform(logging=False)
    sysdir = tmp_path / "system_base"
    (sysdir / "lib").mkdir(parents=True)
    (sysdir / "lib" / names[0]).write_bytes(b"sys")
    monkeypatch.setattr(locator, "_system_candidates", lambda: [sysdir])

    monkeypatch.setenv("FMOD_PATH", str(empty))
    assert find_fmod_library(logging=False) is None


@pytest.mark.parametrize("env_var", ["FMOD_DIR", "FMOD_CORE_PATH"])
def test_env_file_or_dir_aliases_are_accepted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env_var: str):
    names = lib_names_for_platform(logging=True)
    # Provide a full file path for one alias
    fp = tmp_path / names[0]
    fp.write_bytes(b"fake")
    monkeypatch.setenv(env_var, str(fp))
    result = find_fmod_library(logging=True)
    assert result is not None
    assert Path(result) == fp.resolve()


def test_env_precedence_fmod_path_wins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    names = lib_names_for_platform(logging=False)
    # FMOD_DIR points to a bad location; FMOD_PATH points to the good one
    baddir = tmp_path / "bad"
    baddir.mkdir()
    gooddir = tmp_path / "good"
    (gooddir / "lib").mkdir(parents=True)
    good = gooddir / "lib" / names[0]
    good.write_bytes(b"good")

    monkeypatch.setenv("FMOD_DIR", str(baddir))
    monkeypatch.setenv("FMOD_PATH", str(gooddir))
    result = find_fmod_library(logging=False)
    assert Path(result) == good.resolve()


def test_system_candidates_are_used_when_no_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Build a fake "system" base with the library
    names = lib_names_for_platform(logging=False)
    base = tmp_path / "sys_base"
    (base / "lib").mkdir(parents=True)
    libfile = base / "lib" / names[0]
    libfile.write_bytes(b"sys")
    monkeypatch.setattr(locator, "_system_candidates", lambda: [base])

    result = find_fmod_library(logging=False)
    assert result is not None
    assert Path(result) == libfile.resolve()


def test_no_cwd_usage_even_if_library_present(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """
    Ensure we do not accidentally search CWD:
    - Provide no path/env
    - Make system candidates empty
    - Disable ctypes fallback
    - Drop a library into CWD and confirm it is ignored
    """
    names = lib_names_for_platform(logging=False)
    cwd_lib = Path.cwd() / names[0]
    try:
        cwd_lib.write_bytes(b"nope")
        monkeypatch.setattr(locator, "_system_candidates", lambda: [])
        import ctypes.util as cu
        monkeypatch.setattr(cu, "find_library", lambda name: None)
        assert find_fmod_library(logging=False) is None
    finally:
        try:
            cwd_lib.unlink()
        except FileNotFoundError:
            pass


@pytest.mark.parametrize("logging_flag", [False, True])
def test_logging_flag_selects_L_variant_when_both_exist(tmp_path: Path, logging_flag: bool):
    # Put both variants in same base, ensure the flag picks the right one.
    rel = lib_names_for_platform(logging=False)[0]
    log = lib_names_for_platform(logging=True)[0]
    base = tmp_path / "lib"
    base.mkdir(parents=True)
    (base / rel).write_bytes(b"rel")
    (base / log).write_bytes(b"log")

    # Explicit base so search is exclusive
    chosen = find_fmod_library(path=str(tmp_path), logging=logging_flag)
    assert chosen is not None
    expected = (log if logging_flag else rel)
    assert Path(chosen).name == expected


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-specific versioned soname test")
def test_linux_picks_highest_versioned_so_in_dir(tmp_path: Path):
    base = tmp_path
    (base / "lib").mkdir(parents=True)
    (base / "libfmod.so.12").write_bytes(b"x")
    (base / "libfmod.so.13.2").write_bytes(b"x")
    top = base / "libfmod.so.13.4.9"
    top.write_bytes(b"x")

    result = find_fmod_library(path=str(base), logging=False)
    assert result is not None
    assert Path(result) == top.resolve()


def test_arch_preference_within_same_base(tmp_path: Path):
    """
    If libs exist in two arch subdirs, prefer current process arch.
    """
    names = lib_names_for_platform(logging=False)
    preferred = current_arch_tokens_for_tests()[0]
    wrong = "x86" if preferred in ("x64", "amd64", "x86_64") else ("x64" if preferred in ("x86", "win32") else "x86_64")

    good_dir = tmp_path / "lib" / preferred
    good_dir.mkdir(parents=True)
    good_file = good_dir / names[0]
    good_file.write_bytes(b"good")

    bad_dir = tmp_path / "lib" / wrong
    bad_dir.mkdir(parents=True)
    (bad_dir / names[0]).write_bytes(b"bad")

    result = find_fmod_library(path=str(tmp_path), logging=False)
    assert result is not None
    assert Path(result) == good_file.resolve()


def test_ctypes_find_library_absolute_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Simulate ctypes.util.find_library returning an absolute path to our fake lib.
    names = lib_names_for_platform(logging=False)
    fp = tmp_path / names[0]
    fp.write_bytes(b"fake")

    import ctypes.util as cu
    monkeypatch.setattr(locator, "_system_candidates", lambda: [])  # ensure we hit fallback
    monkeypatch.setattr(cu, "find_library", lambda name: str(fp))

    result = find_fmod_library(logging=False)
    assert result is not None
    assert Path(result) == fp.resolve()


def test_ctypes_find_library_filename_lookup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Simulate find_library returning just a filename; the function should locate it in system candidates.
    names = lib_names_for_platform(logging=False)
    filename = names[0]
    base = tmp_path / "some_system_dir"
    base.mkdir(parents=True)
    (base / filename).write_bytes(b"fake")

    import ctypes.util as cu
    monkeypatch.setattr(locator, "_system_candidates", lambda: [base])
    monkeypatch.setattr(cu, "find_library", lambda name: filename)

    result = find_fmod_library(logging=False)
    assert result is not None
    assert Path(result) == (base / filename).resolve()


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS app bundle structure test")
def test_macos_app_bundle_internals_are_searched(tmp_path: Path):
    # Create MyApp.app/Contents/Frameworks/libfmod*.dylib and search by pointing at the .app
    names = lib_names_for_platform(logging=False)
    app = tmp_path / "MyApp.app"
    fw = app / "Contents" / "Frameworks"
    fw.mkdir(parents=True)
    target = fw / names[0]
    target.write_bytes(b"dy")

    result = find_fmod_library(path=str(app), logging=False)
    assert result is not None
    assert Path(result) == target.resolve()
