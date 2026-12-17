# Dependencies & Reproducible Environments

Canonical metadata: `pyproject.toml` (minimum supported floors).
Exact tested pins: `requirements.txt` (runtime/release lock),
`requirements-dev.txt` (tests), `requirements-build.txt` (packaging).
Update floors and pins together — never one without the other.

License audit for every dependency (incl. bundled native components):
`DEPENDENCY_LICENSE_REPORT.md` (Phase 6B); shipped notice texts:
`packaging/notices/`.

## Supported vs tested Python

| Version | Status | Evidence |
|---|---|---|
| 3.10 | **Tested** | 3.10.12 Linux/WSL x64 — 168 passed (both OpenCV variants) |
| 3.13 | **Tested** | 3.13.7 Windows x64 — 166 passed + 2 skipped (POSIX-only tests) |
| 3.11 / 3.12 | Wheels exist, **not tested here** | PyPI wheel tags verified 2026-12-17 (PySide6 `cp310-abi3`, opencv-headless `cp37-abi3`, numpy `cp310`–`cp313`); CI matrix includes them (`.github/workflows/tests.yml`) but CI has not been executed yet |
| < 3.10 | Not supported | `requires-python = ">=3.10"` |
| 3.14+ | Not evaluated | — |

## Tested dependency matrix (exact pins)

| Component | Version | Windows x64 (py 3.13.7) | Linux/WSL x64 (py 3.10.12) |
|---|---|---|---|
| PySide6 | 6.12.1 | pass | pass |
| numpy | 2.2.6 | pass | pass |
| opencv-python-headless | 5.1.0.95 | pass (166+2 skip) | pass (168) |
| opencv-python (full) | 5.1.0.95 | pass (166+2 skip) | pass (168) |
| pytest | 9.2.0 | pass | pass |
| pyinstaller | 6.22.3 (pinned) | pass — built the frozen onedir bundle (Phase 4) | pass — built the frozen onedir bundle (Phase 4) |

Suite expectations: Linux **168 passed** at Phase 3 (**172** with the Phase-4
self-check tests); Windows **166 passed + 2 skipped**
(the two POSIX permission tests skip by design when `os.geteuid` is absent).

All four clean-environment runs (2 platforms x 2 OpenCV variants) used
fresh virtual environments with the exact pins; the existing dev `venv/`
was not modified. Windows used throwaway venvs under `C:\Users\Public`
(`cc-win-full`, `cc-win-headless`), deleted after verification to reclaim
disk space — recreate with the commands below.

## Dependency separation

| Group | File | Contents |
|---|---|---|
| Runtime (release lock) | `requirements.txt` | PySide6, numpy, opencv-python-headless — exact pins |
| Development | `requirements-dev.txt` | `-r requirements.txt` + pytest |
| Build | `requirements-build.txt` | `-r requirements.txt` + pyinstaller |
| Minimum supported | `pyproject.toml` | floors (`>=`) + extras `dev`, `build` |

PyInstaller/pytest/installer tools are never runtime dependencies.

Why `numpy>=2` floor: `opencv-python(-headless) 5.1.0.95` PyPI metadata
requires `numpy>=2`; the previous `numpy>=1.24` floor could never resolve
with OpenCV 5.x.

## OpenCV headless vs full — evaluation & decision

The application never uses OpenCV HighGUI (zero occurrences of
`imshow/namedWindow/waitKey/startWindow/destroyWindow/moveWindow` in
`app/`, `tests/`, `tools/`); all UI is PySide6/Qt.

| Check | full | headless |
|---|---|---|
| `import cv2`, version 5.1.0 | both platforms pass | both platforms pass |
| Full test suite (calibration, golden, storage, camera mocks) | 168 / 166+2 | 168 / 166+2 |
| `VideoCapture`, `CAP_DSHOW/MSMF/V4L2` present | yes | yes |
| Bundles Qt runtime/plugins | Linux wheel ships `cv2/qt/`; Windows ships none (ffmpeg DLL only) | **ships none on any platform** |
| cv2 size (Linux) | 85 MB | 80 MB |
| Qt6 (PySide6) coexistence | no conflicts observed | no conflicts observed |

Note: OpenCV 5.x headless wheels still expose HighGUI *symbols* as
attributes, but bundle no Qt backend; the app calls none of them.

**Decision: `opencv-python-headless==5.1.0.95` is the release pin** —
safest for PyInstaller (no OpenCV-bundled Qt plugin directory to collide
with PySide6's Qt6 plugins, smaller artifact). Compatibility was verified
before switching (table above). Full `opencv-python` remains a valid
development choice (suite passes with either); the repo `venv/` (full
wheel) stays usable.

**Rule: install exactly one OpenCV distribution per environment — never
both variants together.**

## Installation & reproduction

### Windows (x64)

```bat
py -3.13 -m venv %TEMP%\camcal-dev
%TEMP%\camcal-dev\Scripts\python.exe -m pip install --upgrade pip
%TEMP%\camcal-dev\Scripts\python.exe -m pip install -r requirements-dev.txt
%TEMP%\camcal-dev\Scripts\python.exe -m pytest tests\ -q
```

Without the `py` launcher use the full interpreter path, e.g.
`"C:\Program Files\Python313\python.exe" -m venv ...`.

### Linux (Ubuntu/Debian x64)

```bash
python3 -m venv .venv                       # python3.10+ required
.venv/bin/python -m pip install --upgrade pip   # modern wheel metadata
.venv/bin/python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/ -q   # headless/CI
```

### Release environment (exact pins, no dev tools)

```bash
python -m venv release-env
release-env/bin/python -m pip install --upgrade pip
release-env/bin/python -m pip install -r requirements.txt
release-env/bin/python -m pip freeze    # must match the pins exactly
```

Build environment (Phase 4+): `pip install -r requirements-build.txt`.

## Compatibility notes & known limitations

- **NumPy 2.x**: codebase scanned — no removed aliases (`np.float`,
  `np.alltrue`, `np.round_`, …) or deprecated APIs; passes on numpy 2.2.6.
- **Python syntax**: nothing newer than 3.10 in `app/` (no match
  statements / 3.11+ APIs); `from __future__ import annotations` throughout.
- **PySide6 6.12.1**: GUI suite passes offscreen on both platforms.
- **Cameras**: neither clean environment had camera hardware (WSL has no
  `/dev/video*`; Windows venvs not exercised against a physical camera).
  Camera logic is covered by mocked discovery tests only — hardware
  validation remains manual (`tools/diagnose_camera.py`).
- **pyinstaller 6.22.3** is pinned (current release) and **verified in
  Phase 4**: installed in isolated build venvs on both platforms (Windows
  py3.13.7, Linux py3.10.12, both with hooks-contrib 2026.11) and used to
  produce the onedir bundles; frozen `--smoke-test` and `--self-check` pass
  on both. Build recipes: `BUILD_WINDOWS.md`, `BUILD_LINUX.md`.
- `pyproject.toml` floors (PySide6>=6.5, headless>=4.8) are expected
  minimums, not individually tested; only the pinned matrix is tested.
- Repo `venv/` (Windows dev: py3.13.7, PySide6 6.12.1, opencv-python full
  5.1.0.95, numpy 2.5.5, no pytest) is preserved untouched, excluded from
  all release artifacts, and is NOT the release pin set.