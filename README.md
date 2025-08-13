# fmod4py

**Python CFFI bindings for the FMOD audio library (Core API).**  
⚠️ Very early stage — expect missing functions and rough edges.

---

## Status
This project is under active development and is **not feature-complete**.  
Right now, only a subset of FMOD’s API is mapped (basic system, sound, channel support).

---

## Installation (dev)

Clone the repo and install in editable mode with test extras:

```bash
git clone https://github.com/ParadoxiKat/fmod4py.git
cd fmod4py
pip install -e .[test]
```

---

## Usage (minimal example)

```python
from fmod4py.system import System

# Create and release an FMOD system
sys = System.create()
print("FMOD version:", sys.get_version())
sys.release()
```

**Note:** You must have the FMOD runtime libraries available on your system.  
Set `FMOD_PATH`, `FMOD_DIR` or `FMOD_CORE_PATH` environment variables to help the loader find them.  
(See FMOD licensing terms: https://fmod.com/licensing)

---

## Development / Testing

Run unit tests:

```bash
pytest -q
```

Run with coverage:

```bash
pytest --cov=fmod4py
```

Tests that require the FMOD runtime are marked with `@pytest.mark.fmod`.  
They’ll be skipped automatically if FMOD isn’t installed.

---

## License

- **Code:** MIT License  
  ```
  Copyright (c) 2025 Katalina (Kat) Tudela
  Copyright (c) 2025 Blind Sighted Interactive
  ```
- **FMOD:** FMOD is © Firelight Technologies Pty Ltd.  
  This project only provides Python bindings and does not distribute FMOD itself.  
  You must obtain FMOD under its own license.

---

## Roadmap (short version)

- ✅ Core system functions  
- ✅ Basic vector and error handling  
- 🔄 Expand sound / channel support  
- ⬜ Add DSP and geometry APIs  
- ⬜ Add FMOD Studio support
- ⬜ Integration tests with FMOD runtime  
- ⬜ Publish to PyPI once stable
