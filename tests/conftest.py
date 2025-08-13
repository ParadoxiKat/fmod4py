import os
import pytest
from pathlib import Path

def pytest_addoption(parser):
    parser.addoption(
        "--run-fmod",
        action="store_true",
        default=False,
        help="Run tests that require a real FMOD library (FMOD_LIB_PATH or FMOD_PATH must point to it).",
    )

def _real_fmod_path():
    # Accept either explicit FMOD_LIB_PATH (file) or the same FMOD_PATH dir you use in code.
    p = os.environ.get("FMOD_LIB_PATH")
    if p and Path(p).is_file():
        return Path(p)
    d = os.environ.get("FMOD_PATH")
    if d and Path(d).is_dir():
        # let your find_fmod_library do the walking in the integration test
        return Path(d)
    return None

@pytest.fixture
def real_fmod_available(request):
    """Skip unless --run-fmod AND a plausible path/env is set."""
    wants = request.config.getoption("--run-fmod")
    path = _real_fmod_path()
    if not wants or path is None:
        pytest.skip("Real FMOD not available or --run-fmod not passed")
    return path
