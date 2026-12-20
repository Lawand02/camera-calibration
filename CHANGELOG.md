# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow semantic versioning.

## [1.0.0] - 2026-12-20

First stable public release.

### Added

- **Calibration acquisition workflows**
  - Live camera acquisition: camera enumeration, resolution probing,
    start/stop streaming, per-image capture with real-time corner-detection
    overlay (DirectShow/Media Foundation on Windows, V4L2 on Linux).
  - Image upload / batch import with background detection, dataset
    validation report (duplicates, corner counts) and re-detection.
  - Existing-dataset reload with re-calibration from stored images.
  - Stereo (two-camera) calibration over validated image pairs: pair
    management (manual + auto-pair by order), validation, and estimation
    of both cameras' intrinsics, relative pose (R, T), essential and
    fundamental matrices, and rectification parameters (R1, R2, P1, P2,
    Q); stereo results persist alongside per-camera parameters.
- **Checkerboard detection & refinement** — exhaustive SB detection with
  canonical corner ordering, classic-detector fallback, cornerSubPix
  refinement, auto-pattern detection across common board presets and
  custom inner-corner counts; rectangular boards (independent square
  width × height).
- **Calibration engine** — intrinsic + distortion estimation with per-image
  extrinsics and reprojection diagnostics; selectable distortion models:
  **Full distortion model** (default) and **Fix k3** (`cv2.CALIB_FIX_K3`)
  for stable k2 estimates under k2/k3 degeneracy; model + flags recorded
  in every result.
- **Result reporting & diagnostics** — intrinsics/distortion tables,
  per-image reprojection error histogram/table with top high-error list,
  error statistics (mean/median/std/min/max/p95, >2 px count),
  pose-diversity metrics, undistortion crop fraction, per-image
  reprojection overlays; high-error images are reported, never
  auto-discarded. System diagnostics report (no user data).
- **Persistence** — JSON + NPZ results with history archiving (never
  silent overwrite), undistorted images, coverage map, failed captures
  kept for re-detection; atomic writes (`.part` + `os.replace`);
  platform data directories with `--results-dir` / `CAMCAL_RESULTS_DIR`
  overrides.
- **CLI modes** — `--version`, `--diagnostics [PATH]`, `--smoke-test`,
  `--self-check`.
- **Packaging** — Windows: PyInstaller onedir bundle + Inno Setup
  installer (per-user/all-users). Linux: onedir bundle + DEB (Ubuntu
  22.04+/Debian 12+, glibc floor 2.35). Version single-sourced from
  `app/version.py` into all package metadata; third-party license notices
  shipped inside both installers; release checksum + manifest generator;
  optional signing scripts (artifacts unsigned by default).
- **Quality infrastructure** — pytest suite (184 tests, headless-capable),
  golden fixtures + real-dataset SHA-256 baseline manifests pinning
  pristine behavior, hardware camera probe tool with recorded validation
  results, GitHub Actions workflows (tests matrix Ubuntu+Windows ×
  Python 3.10–3.13; Linux package build/verify) — authored and
  YAML-validated, first execution pending a CI remote.
- **Documentation** — README, INSTALL_WINDOWS/INSTALL_LINUX,
  BUILD_LINUX/BUILD_WINDOWS, DEPENDENCIES, DEPENDENCY_LICENSE_REPORT,
  HARDWARE_VALIDATION, RELEASE_CHECKLIST, CALIBRATION_MODELS,
  docs/ (INSTALLATION, BUILDING, ROADMAP), AGENTS.md (architecture &
  conventions).
- **License** — MIT (see LICENSE); bundled notices for Qt/PySide6 (LGPL),
  OpenCV (Apache-2.0), NumPy (BSD), PyInstaller (PSF + Bootloader
  Exception).

### Notes

- Physical accuracy is NOT validated by this release: metric scale
  inherits the checkerboard's true dimensions, which must be measured
  independently (see README → Known limitations).
- Physically validated camera hardware: Windows Integrated Camera only
  (recorded in HARDWARE_VALIDATION.md + hardware-reports/).
- CI workflows have not been executed at release time (no remote).
- Development history (Phases 1–10, including the calibration validation
  research campaigns) is recorded in AGENTS.md; research artifacts live in
  gitignored `experiments/` directories.

## Pre-1.0.0 development history

Commit history on the `main`/release branches documents the phased
development (production safety, dependency pinning, frozen builds,
packaging, release engineering). See `git log` and AGENTS.md.