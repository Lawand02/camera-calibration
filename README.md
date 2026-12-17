# Camera Calibration

A PySide6 desktop application for **checkerboard camera calibration**:
live USB camera capture with real-time corner overlay, image batch import,
**monocular** (intrinsics + distortion + per-image extrinsics + reprojection
diagnostics) and **stereo** calibration, existing-dataset reload, and saved
results with history archiving (JSON + NPZ).

Stereo convention: `X_LWIR = R_rel · X_RGB + T_rel`.

- **License:** MIT — see [LICENSE](LICENSE). Third-party notices:
  [DEPENDENCY_LICENSE_REPORT.md](DEPENDENCY_LICENSE_REPORT.md) +
  `packaging/notices/` (shipped inside both installers).
- **Version:** 1.0.0 (single source: `app/version.py`).

## Supported platforms

| Platform | Support | Tested |
|---|---|---|
| Windows 10/11 x64 | installer + frozen bundle | Windows 11 (build 26300), py3.13.7 build env |
| Ubuntu 22.04+ / Debian 12+ amd64 | DEB + frozen bundle | **Ubuntu 22.04.5 only** (glibc floor 2.35 measured); Debian untested |
| macOS | source/dev only | not packaged |

Python: **≥ 3.10** to run from source. Validated: 3.10.12 and 3.13.7 in clean
environments; pinned wheels exist for 3.11/3.12 (CI matrix covers them —
see `.github/workflows/tests.yml`, not yet executed: no CI remote yet).

## Installation

- **Windows:** [INSTALL_WINDOWS.md](INSTALL_WINDOWS.md)
  (`CameraCalibration-Setup.exe`, Inno Setup 6)
- **Linux:** [INSTALL_LINUX.md](INSTALL_LINUX.md)
  (`camera-calibration.deb`, `sudo apt install ./camera-calibration.deb`)

No runtime prerequisites beyond the documented OS libraries: Python, Qt 6,
OpenCV and (Windows) the VC runtime are bundled inside the artifacts.

## Camera backends

| OS | Backends (app preference order) |
|---|---|
| Windows | DirectShow (default), Media Foundation (fallback) |
| Linux | V4L2 |
| any | FFMPEG compiled in; AVFoundation on macOS |

Physical-camera validation status: [HARDWARE_VALIDATION.md](HARDWARE_VALIDATION.md)
— Integrated Camera **tested** (Windows, both backends, recorded results +
raw JSON in `hardware-reports/`); See3CAM_CU30 / iGS612 / AXIS Q8752-E /
Linux V4L2 hardware **pending** (procedures + recording template provided).
Camera support is never claimed as validated beyond what was actually
measured.

## Calibration limitations (read before trusting results)

- **Square size must be physically accurate.** The 95 mm vertical-pitch
  assumption used in early runs is physically suspect: 99.5 mm drops RMS
  1.08 → 0.83 px and converges toward the official UQ reference intrinsics.
  Re-measure the board before trusting absolute scale.
- **k2/k3 are degenerate** for typical pose sets (ρ ≈ −0.98; corr(r⁴, r⁶) ≈
  0.97). `CALIB_FIX_K3` yields a stable k2 — recommended for production runs.
- Pose diversity drives stability; the result dialog reports error
  statistics, pose diversity and undistortion crop fraction. High-error
  images are **reported, never auto-discarded**.
- Stereo calibration runs synchronously (no progress popup yet) — known
  follow-up.
- Corner ordering is canonicalized (SB rot180 → classic row-major) so
  object/image correspondence always matches; do not remove this.

## Known issues

- Artifacts are **unsigned** (SmartScreen / apt warnings expected); signing
  procedure: RELEASE_CHECKLIST.md §7.
- MSMF delivers bursty frames (~3.4× higher FPS than DirectShow at 1080p on
  the tested webcam; jitter recorded in HARDWARE_VALIDATION.md).
- CI workflows are authored but not yet executed (no remote/account in the
  build environment); steps mirror the locally validated procedures.
- Debian 12+ expected compatible (glibc ABI) but untested.

## Data storage, backup, upgrade, uninstall

| | Windows | Linux |
|---|---|---|
| Data | `%LOCALAPPDATA%\CameraCalibration\Data` | `~/.local/share/CameraCalibration` |
| Logs | `...\Logs` | `~/.local/state/CameraCalibration` |
| Config / Cache | `...\Config`, `...\Cache` | `~/.config/...`, `~/.cache/...` |

- Override: `CAMCAL_RESULTS_DIR` env var or `--results-dir` (argument wins).
- **Backup:** copy the Data directory (results + `history/` archives).
  All writes are atomic (`.part` + `os.replace`); interrupted writes never
  corrupt existing results.
- **Upgrade:** installers/DEB replace program files only — data, logs,
  config and history survive (SHA-256-verified in the release process).
- **Uninstall/purge:** removes program files + shortcuts + registry entry;
  user data is **never** deleted automatically (the DEB has no maintainer
  scripts by design). Delete the data dirs manually only if intended.

## Release verification

```bash
cd releases && sha256sum -c SHA256SUMS          # artifact integrity
CameraCalibration --version                      # version + build commit
CameraCalibration --diagnostics                  # environment report
CameraCalibration --smoke-test                   # headless startup/shutdown (exit 0)
CameraCalibration --self-check                   # golden persistence regression (4/4)
```

`releases/RELEASE_MANIFEST.json` records version, commit, UTC timestamps,
toolchain versions, sizes and SHA-256 per artifact. Full gate:
[RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

## Development

```bash
python main.py                                        # run from source
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q  # 172 tests, headless
bash packaging/build_linux.sh                          # frozen Linux bundle
powershell -File packaging\build_windows.ps1           # frozen Windows bundle
```

Docs map: [AGENTS.md](AGENTS.md) (architecture & conventions — read first),
BUILD_LINUX/BUILD_WINDOWS.md (frozen builds), DEPENDENCIES.md (pins &
compatibility), DEPENDENCY_LICENSE_REPORT.md (license audit),
PHASE6_INITIAL_AUDIT.md / PHASE6_REPORT.md (release engineering record).