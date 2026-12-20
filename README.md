# Camera Calibration

A desktop application for **camera calibration with checkerboard targets**,
built with Python, OpenCV and PySide6. It makes calibration acquisition,
processing, validation and result management accessible through a
graphical interface: capture or import images, detect the board, estimate
camera intrinsics and distortion, inspect reprojection diagnostics, and
save/load results with full history.

- **Version:** 1.0.0 (first stable public release) — single source:
  [`app/version.py`](app/version.py)
- **License:** MIT — see [LICENSE](LICENSE); third-party notices:
  [DEPENDENCY_LICENSE_REPORT.md](DEPENDENCY_LICENSE_REPORT.md) and
  `packaging/notices/` (shipped inside both installers)
- **Architecture & conventions:** [AGENTS.md](AGENTS.md) (read first if
  you plan to contribute)

## Features

Everything below is implemented in v1.0.0 and covered by the automated
test suite (`QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q`).

### Calibration workflows

- **Live camera acquisition** — enumerate cameras, probe supported
  resolutions, start/stop the stream, capture images with a real-time
  corner-detection overlay ("checkerboard detected — ready to capture").
- **Image upload / batch import** — add files or whole folders; background
  detection with a validation report (duplicate detection, corner-count
  checks) and a one-click **Re-detect** action.
- **Existing-dataset processing** — reload a previously saved dataset and
  **re-calibrate from the stored images** without re-capturing.
- **Stereo (two-camera) calibration** — manage image pairs (manual
  "Create Pair from Selection" or "Auto-Pair by Order"), validate them,
  then run stereo calibration. The engine refines both cameras' intrinsics
  and estimates the relative pose **R, T**, the **essential and fundamental
  matrices**, and rectification parameters (R1, R2, P1, P2, Q). Results are
  persisted alongside the individual camera parameters. Stereo pairs are
  file/record-based; *synchronized* dual-camera acquisition is roadmap
  (see [Roadmap](#roadmap)). Convention for the future bispectral
  extension: `X_LWIR = R_rel · X_RGB + T_rel`.

### Detection & calibration

- **Checkerboard detection & refinement** — `findChessboardCornersSB`
  (exhaustive) with canonical corner ordering, classic-detector fallback,
  `cornerSubPix` refinement, and **Auto Pattern** detection across common
  board presets (9×6, 8×6, 10×7, … custom inner-corner counts).
- **Intrinsic calibration** — camera matrix K plus distortion coefficients
  (k1, k2, p1, p2, k3) and per-image extrinsics (rotation/translation),
  using your measured square size (width × height, mm).
- **Distortion model selection** — **Full distortion model** (default,
  unchanged historical behavior) or **Fix k3** (`cv2.CALIB_FIX_K3`, k3
  constrained to 0). FIX_K3 removes the well-documented k2/k3 degeneracy
  (ρ ≈ −0.98) and is recommended for stable k2 estimates; the choice is
  per-run in the UI and recorded in every result. Details:
  [CALIBRATION_MODELS.md](CALIBRATION_MODELS.md).
- **Rectangular boards** — independent horizontal/vertical square pitch.

### Results, diagnostics & data

- **Result reporting** — intrinsics, distortion, per-image reprojection
  errors (histogram + table + top-5 high-error list), error statistics
  (mean/median/std/min/max/p95, >2 px count), pose-diversity metrics,
  undistortion crop fraction, and the active distortion model with its
  OpenCV flags. High-error images are **reported, never auto-discarded**.
- **Reprojection diagnostics** — per-image overlay images
  (`detected/<id>_reproj.jpg`) saved during calibration.
- **Persistence** — results saved as JSON + NPZ with **history
  archiving** (previous results are never silently overwritten), undistorted
  images, coverage map and failed captures kept for re-detection. All writes
  are atomic (`.part` + `os.replace`).
- **System diagnostics** — Help → *System Diagnostics* (or
  `--diagnostics`) writes an environment report (versions, backends, data
  directories) with no image or calibration content.
- **CLI modes** — `--version`, `--diagnostics [PATH]`, `--smoke-test`
  (headless startup/shutdown), `--self-check` (golden persistence
  regression), `--results-dir` (or `CAMCAL_RESULTS_DIR`).

### Packaging

- **Windows** — PyInstaller onedir bundle + Inno Setup installer
  (per-user or all-users).
- **Linux** — PyInstaller onedir bundle + DEB package (Ubuntu 22.04+/
  Debian 12+; glibc floor 2.35 measured).
- Bundles are **unsigned** (see [Known limitations](#known-limitations));
  release checksums + manifest generator included.

## Screenshots

No application screenshots are shipped with v1.0.0 yet. The dedicated
location is [`docs/screenshots/`](docs/screenshots/) — genuine captures of
the running application will be added there in a future release. (No
placeholder or unrelated imagery is used.)

## Requirements

| Component | Requirement |
|---|---|
| Operating systems | Windows 10/11 x64 (installer + frozen bundle); Ubuntu 22.04+ / Debian 12+ amd64 (DEB + bundle; glibc ≥ 2.35); macOS: source/dev only (not packaged) |
| Python (from source) | ≥ 3.10 (validated: 3.10.12 on Linux, 3.13.7 on Windows) |
| PySide6 | 6.12.1 (pinned) |
| NumPy | 2.2.6 (pinned) |
| OpenCV | opencv-python-headless 5.1.0.95 (pinned; install **exactly one** OpenCV distribution — see [DEPENDENCIES.md](DEPENDENCIES.md)) |
| Camera | Any OpenCV-supported USB camera. Backends: DirectShow/Media Foundation (Windows), V4L2 (Linux). **Physically validated hardware:** Windows Integrated Camera only (recorded results in [HARDWARE_VALIDATION.md](HARDWARE_VALIDATION.md) + `hardware-reports/`); other cameras are untested — behavior depends on drivers |
| Checkerboard | Printed board with known, **physically accurate** square dimensions; presets for common inner-corner counts or custom. Measure your board with calipers before trusting absolute scale |

Pinned versions live in [requirements.txt](requirements.txt) (runtime),
[requirements-dev.txt](requirements-dev.txt) (+pytest) and
[requirements-build.txt](requirements-build.txt) (+PyInstaller).

## Installation

All published artifacts are **unsigned** — expect SmartScreen (Windows) or
unauthenticated-package warnings (Linux). Signing procedures are documented
in [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) §7.

### Windows installer

Run `CameraCalibration-Setup.exe` (Inno Setup 6). Choose per-user or
all-users installation. Details:
[INSTALL_WINDOWS.md](INSTALL_WINDOWS.md).

### Windows portable executable

The frozen onedir bundle (`dist/windows/CameraCalibration/` after
`packaging/build_windows.ps1`) runs without an installer:
`CameraCalibration.exe` inside the folder.

### Linux DEB package

```bash
sudo apt install ./camera-calibration.deb
```

Details: [INSTALL_LINUX.md](INSTALL_LINUX.md). The DEB declares only the
OS runtime libraries (Qt 6, OpenCV, Python, VC-runtime equivalents are
bundled or OS-provided); user data is never touched on upgrade/purge.

### From Python source

```bash
git clone <your-fork-or-remote>
cd camera-calibration
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Quick start

1. **Launch** — `python main.py` (or the installed executable). The window
   opens with an **Input source** selector: *Live Camera*, *Upload Images*,
   *Load Existing Calibration Dataset*, *Stereo Calibration (Camera 1 +
   Camera 2)*.
2. **Provide images** —
   - *Live Camera*: **Refresh Cameras** → pick a camera → **Start Camera**
     (optionally **Probe Resolutions** first) → **Capture Image** for each
     board view; the **Live Detection** overlay shows tracking quality.
   - *Upload Images*: **Add Images…** / **Add Folder…** → background
     detection runs → **Validate Dataset** → inspect the report →
     **Re-detect** if needed.
   - *Load Existing Calibration Dataset*: **Refresh** → **Load Dataset** →
     **Re-calibrate from Stored Images**.
3. **Configure the board** — pick the checkerboard preset or **Auto
   Pattern**; set the square **width × height** in mm from your *physical
   measurement* (not the print file — see
   [Known limitations](#known-limitations)); choose the distortion **Model**
   (Full or Fix k3).
4. **Calibrate** — click **Calibrate**; a cancelable progress dialog runs
   detection re-check, calibration and undistortion validation.
5. **Understand the output** — the result dialog shows K, D, the
   per-image error histogram/table, top high-error images, pose diversity
   and undistortion crop fraction (see
   [Understanding calibration results](#understanding-calibration-results)).
6. **Save** — **Save** writes JSON + NPZ into your results directory
   (default: platform data dir; override with `--results-dir` or
   `CAMCAL_RESULTS_DIR`). Previous results are archived to `history/`,
   never overwritten.

## Understanding calibration results

- **Camera matrix K** — maps 3D camera coordinates to 2D pixels:
  `fx, fy` (focal length in pixels per axis), `cx, cy` (principal point,
  usually near the image center).
- **Distortion coefficients D** — radial (`k1, k2, k3`) and tangential
  (`p1, p2`) terms describing lens distortion. `k3` is the weakest-
  determined coefficient on typical pose sets.
- **Reprojection error** — per-image distance (px) between observed corners
  and where the calibrated model predicts them. The **RMS** aggregates all
  images/corners; the dialog also reports mean/median/std/min/max/p95 and
  the count of images above 2 px.
- **FULL vs FIX_K3** — FULL estimates all five distortion coefficients;
  FIX_K3 fixes `k3 = 0` (OpenCV `CALIB_FIX_K3`). With limited pose
  diversity, k2 and k3 are strongly anti-correlated (ρ ≈ −0.98): FULL can
  produce a large, unstable k3 that swings with image selection, while
  FIX_K3 yields a stable k2. Both fit equally well (held-out differences
  ~1e-4 px in our validation runs); FIX_K3 is the recommended, more
  defensible choice for such datasets — but the preference is
  dataset-specific, and both models remain available. Every saved result
  records the active model and its flags.
- **Low reprojection error is not proof of physical accuracy.** It says
  the model explains the *image measurements* well — not that the board's
  true dimensions match your input. **Metric scale (depths, 3D sizes)
  scales directly with the square-size you enter**: if your board's real
  pitch differs by δ%, every reconstructed distance is off by ~δ%.
  Measure the board with calipers and enter the measured values.

## Project structure

```
app/                    application source
  core/                 headless logic: checkerboard detection, calibration
                        engine (FULL/FIX_K3), stereo engine, dataset,
                        validation, storage, camera manager, synthetic
  widgets/              PySide6 UI: four source panels, result dialog,
                        coverage widget, distortion-model selector, ...
  util/                 paths (platform data dirs), atomic I/O, diagnostics
  workers.py            QThread workers + progress-dialog helpers
  main_window.py        main window (input-source selector)
  version.py            __version__ — single source of truth
  selftest.py /         --smoke-test / --self-check implementations
  selfcheck.py
tests/                  pytest suite (headless-capable)
  golden/               golden fixtures pinning pristine behavior
  baseline/             real-dataset SHA-256 manifest (regression pin)
packaging/              build scripts: PyInstaller specs (linux/windows),
                        build_linux.sh, build_windows.ps1, DEB template,
                        Inno Setup installer, icon/version-info/manifest
                        generators, third-party notices
tools/                  analysis & validation harnesses (experiments,
                        hardware camera probe, sample generator)
samples/                small demo images for trying the upload workflow
docs/                   installation/building/roadmap docs + screenshots
hardware-reports/       recorded physical-camera validation results
assets/                 application icon
main.py                 entry point (+ CLI modes)
requirements*.txt       pinned dependencies (runtime / dev / build)
pyproject.toml          package metadata (version mirrors app/version.py)
```

Directories excluded from the repository (local only): `results/` (your
calibration data), `experiments/` (research artifacts), `build/`, `dist/`,
`releases/`, `venv/`, caches — see [.gitignore](.gitignore).

## Build from source

```bash
# environment (Python ≥ 3.10)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt        # runtime + pytest
pip install -r requirements-build.txt      # + PyInstaller (for bundles)

# run & test
python main.py
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q

# frozen bundles
bash packaging/build_linux.sh              # → dist/linux/CameraCalibration/
powershell -File packaging/build_windows.ps1   # → dist/windows/CameraCalibration/

# installers
bash packaging/linux/build_deb.sh          # → releases/camera-calibration.deb
powershell -File packaging\windows\build_installer.ps1  # → Inno Setup build

# release metadata
python packaging/make_release_manifest.py  # → releases/SHA256SUMS + RELEASE_MANIFEST.json
```

Build details: [BUILD_LINUX.md](BUILD_LINUX.md),
[BUILD_WINDOWS.md](BUILD_WINDOWS.md), [docs/BUILDING.md](docs/BUILDING.md).
Dependency rationale: [DEPENDENCIES.md](DEPENDENCIES.md).

## Testing

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q   # full suite (184 tests)
python main.py --smoke-test    # headless startup/shutdown (exit 0 = OK)
python main.py --self-check    # golden persistence regression (exit 0 = OK)
python main.py --diagnostics   # environment report
```

Frozen-build verification: run `--self-check` / `--smoke-test` on the
bundled executable (both are bundled). CI (`.github/workflows/tests.yml`,
`linux-package.yml`) is authored and YAML-validated but **has not been
executed** — this repository copy has no CI remote yet; the workflows
mirror the locally validated procedures. Hardware: only the Windows
Integrated Camera was physically tested (recorded in
[HARDWARE_VALIDATION.md](HARDWARE_VALIDATION.md)); no other camera, OS or
CI claim is made beyond recorded results. `tools/hardware_camera_test.py`
probes any camera and records the result.

## Known limitations

- **Physical accuracy requires independent physical measurement.** The
  application cannot verify a board's true dimensions; entering nominal
  print values instead of measured ones biases every metric quantity
  (depths scale 1:1 with the pitch error). Calibration validation
  campaigns (RMS, stability, reference comparison) say nothing about
  absolute scale until the board is measured.
- **Camera-specific behavior depends on hardware and drivers.** Only the
  Windows Integrated Camera was physically validated (both backends,
  recorded). Other cameras may differ (e.g., Media Foundation delivers
  bursty frames — ~3.4× the FPS of DirectShow at 1080p on the tested
  webcam, with higher jitter).
- **Per-resolution calibration.** Intrinsics are valid for the resolution
  used; different resolutions or camera configurations require their own
  calibration.
- **Unsigned artifacts.** SmartScreen/apt warnings are expected; signing
  procedures are documented but keys are not distributed.
- **CI not yet executed** (no remote in the build environment); workflows
  are ready to run on first push.
- **Stereo calibration runs synchronously** (no progress dialog yet) —
  known follow-up.
- **Debian 12+** is expected compatible (glibc ABI) but was not tested;
  only Ubuntu 22.04.5 was validated.
- **k2/k3 degeneracy** on limited pose sets — use the FIX_K3 model for
  stable distortion estimates (see [CALIBRATION_MODELS.md](CALIBRATION_MODELS.md)).

## Roadmap

*The items below are PLANNED, not implemented in v1.0.0.* v1.0.0 already
provides stereo pair calibration (relative R/T, essential & fundamental
matrices, rectification parameters, persisted per-camera parameters) over
file/record-based pairs.

### Future: dual-camera & bispectral (RGB–LWIR) calibration

The current release establishes the foundation for extending the
application to dual-camera calibration:

1. Synchronized acquisition from two cameras.
2. Independent intrinsic calibration of each camera (per-camera mono
   workflows exist today; synchronized pipelines do not).
3. Stereo checkerboard observation collection (synchronized).
4. Stereo calibration using corresponding observations (exists for
   file-based pairs today).
5. Relative rotation and translation estimation (exists in the stereo
   engine today).
6. Essential and fundamental matrix estimation (computed by the stereo
   engine today; exposed tooling planned).
7. Epipolar geometry validation (tooling planned).
8. RGB–LWIR calibration for bispectral cameras.
9. Cross-spectral image alignment and overlay diagnostics.
10. Reprojection and stereo consistency reports.
11. Persistence of both individual camera parameters and relative
    extrinsics (stereo results persist K1/D1/K2/D2 + R/T today; extending
    to the synchronized pipeline is planned).

Future mathematical convention (documented consistently):
`X_LWIR = R_rel · X_RGB + T_rel`. The future system is intended to support
different sensor resolutions and potentially different fields of view.

### Other planned improvements

- Progress dialog for stereo calibration (parity with mono workflows).
- Additional physical-camera validation records (See3CAM_CU30, iGS612,
  AXIS Q8752-E, Linux V4L2 hardware — procedures + recording template
  provided in HARDWARE_VALIDATION.md).
- First CI execution + published artifacts with checksums.
- Optional artifact signing.
- Application screenshots in `docs/screenshots/`.

## Contributing

1. Fork/clone the repository and create a development environment:
   `python -m venv .venv` + `pip install -r requirements-dev.txt`.
2. Read [AGENTS.md](AGENTS.md) first (architecture, conventions, gotchas).
3. Run the suite before and after your change:
   `QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q` (all tests must
   pass; golden fixtures must not be regenerated casually).
4. Create a feature branch, keep changes focused, and update
   AGENTS.md's "Recent changes" when behavior/architecture/conventions
   change.
5. Submit a pull request describing what changed and how it was verified.
   Do not commit user data (`results/`), research artifacts
   (`experiments/`) or build outputs — they are gitignored for a reason.

## License

Released under the **MIT License** — see [LICENSE](LICENSE)
(Copyright (c) 2026 Camera Calibration project contributors). Bundled
third-party notices: [DEPENDENCY_LICENSE_REPORT.md](DEPENDENCY_LICENSE_REPORT.md)
and `packaging/notices/` (shipped inside both installers).