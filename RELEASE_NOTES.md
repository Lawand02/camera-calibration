# Camera Calibration v1.0.0 — Release Notes

**First stable public release.** A PySide6/OpenCV desktop application for
checkerboard camera calibration: acquisition, processing, validation and
result management through a graphical interface. License: MIT.

## What v1.0.0 provides

- **Four calibration workflows**: live camera capture (with real-time
  detection overlay), image upload/batch import (with validation report),
  existing-dataset reload + re-calibration, and stereo (two-camera)
  calibration over validated image pairs.
- **Robust detection**: exhaustive SB corner detection with canonical
  ordering, classic fallback, sub-pixel refinement, auto-pattern detection
  and custom board presets; rectangular boards supported.
- **Calibration models**: Full distortion model (default) or **Fix k3**
  (recommended where k2/k3 degeneracy would otherwise produce unstable
  k3); the choice is per-run, recorded in every result, and documented in
  CALIBRATION_MODELS.md.
- **Diagnostics**: per-image reprojection errors (histogram + top
  high-error list), error statistics, pose-diversity metrics, undistortion
  crop fraction, reprojection overlays. High-error images are reported,
  never auto-discarded.
- **Safe persistence**: JSON + NPZ with history archiving, atomic writes,
  platform data directories, override via `--results-dir` /
  `CAMCAL_RESULTS_DIR`.
- **Stereo**: relative pose (R, T), essential/fundamental matrices and
  rectification parameters (R1, R2, P1, P2, Q), persisted with per-camera
  parameters. Pair-based (not synchronized acquisition — roadmap).
- **CLI**: `--version`, `--diagnostics`, `--smoke-test`, `--self-check`.
- **Quality**: 184-test suite (headless-capable), golden fixtures +
  baseline manifests, recorded hardware validation, authored CI workflows.

## Installation options

| Option | Platform | Notes |
|---|---|---|
| `CameraCalibration-Setup.exe` | Windows 10/11 x64 | Inno Setup installer; **unsigned** (SmartScreen prompt expected) |
| `camera-calibration.deb` | Ubuntu 22.04+ / Debian 12+ | `sudo apt install ./camera-calibration.deb`; **unsigned** |
| Frozen onedir bundle | Windows / Linux | No installer; run `CameraCalibration` |
| Python source | any, Python ≥ 3.10 | `pip install -r requirements.txt && python main.py` |

Verify after install: `CameraCalibration --version`, `--smoke-test`,
`--self-check` (each exits 0 when healthy). Artifact integrity:
`sha256sum -c SHA256SUMS` in the release directory.

## Known limitations (read before trusting results)

- **Physical accuracy is not validated by this release.** Metric scale
  inherits the checkerboard's true square dimensions 1:1 — measure the
  board with calipers; nominal print values bias every depth/3D result.
  Low reprojection error does not prove physical accuracy.
- **Camera hardware coverage is incomplete**: only the Windows Integrated
  Camera was physically tested (recorded). Other cameras depend on
  drivers; Media Foundation frame delivery can be bursty.
- **Per-resolution calibration**: results are valid for the calibrated
  resolution/configuration only.
- **Artifacts are unsigned**; **CI has not yet been executed** (no remote
  at release time); Debian 12+ expected compatible but untested; stereo
  calibration runs synchronously (progress dialog is a roadmap item).

## Future development: dual-camera & RGB–LWIR

v1.0.0's stereo engine (R/T + E/F + rectification, persisted) is the
foundation for the planned dual-camera extension: synchronized acquisition,
epipolar validation tooling, RGB–LWIR bispectral calibration with the
convention `X_LWIR = R_rel · X_RGB + T_rel`, cross-spectral alignment
diagnostics and consistency reports — supporting different sensor
resolutions and fields of view. See [docs/ROADMAP.md](docs/ROADMAP.md).
None of these are v1.0.0 features.

## Full documentation

README.md (features, quick start, results guide), docs/INSTALLATION.md,
docs/BUILDING.md, docs/ROADMAP.md, AGENTS.md (architecture),
CHANGELOG.md, HARDWARE_VALIDATION.md, CALIBRATION_MODELS.md,
RELEASE_CHECKLIST.md.