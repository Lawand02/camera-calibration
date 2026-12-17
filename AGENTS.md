# AGENTS.md — Camera Calibration GUI

> **Living document for AI assistants.** Read this first to understand the project.
> **RULE: whenever you change behavior, architecture, or conventions, update this
> file in the same change** (append to "Recent changes" at the bottom).

## What this project is

A PySide6 desktop application for **checkerboard camera calibration**:

- **Live USB camera** capture with real-time corner-detection overlay and
  "checkerboard detected — ready to capture" status.
- **Image upload / batch import** with background detection, validation
  (duplicates, corner counts), and a result popup offering Re-detect.
- **Stereo (two-camera)** calibration over validated pairs.
- **Existing-dataset** panel to reload saved datasets and recalibrate.
- Results: intrinsics (K, D), per-image extrinsics, reprojection errors,
  undistortion validation, coverage map — saved as JSON + NPZ under
  `results/<camera>/<resolution>/`.

## Run & test

```bash
python main.py                                          # run the app
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q   # run all tests
bash packaging/build_linux.sh                           # frozen build (Linux)
powershell -File packaging\build_windows.ps1            # frozen build (Windows)
```

Frozen-build docs: `BUILD_LINUX.md`, `BUILD_WINDOWS.md`. Frozen exes accept
`--version`, `--diagnostics`, `--smoke-test`, `--self-check` (exit 0 = OK).

- No linter/typechecker is configured; pytest is the only gate. GUI tests carry
  `@pytest.mark.gui`.
- Env: WSL Python 3.10, PySide6 6.12, OpenCV 5.1, numpy.
- `rg` is NOT installed in WSL — use `grep`.

## Architecture

### `app/core/` — headless logic (no Qt)
- `checkerboard.py` — `CheckerboardPattern` (frozen dataclass, value equality),
  `detect_corners`, `detect_corners_live` (720px + EXHAUSTIVE, ~18 ms),
  `object_points(pattern, square_size=1.0, square_height=None)`,
  `auto_detect_pattern`, `draw_corners`.
- `dataset.py` — `ImageRecord` (stores `detected_pattern`), `Dataset`,
  **`redetect_for_pattern(records, pattern)`** — re-detects records whose
  corners/metadata don't match the current pattern (the fix for the
  pattern-change calibration crash).
- `calibration_engine.py` — `CalibrationEngine.calibrate(records, pattern,
  camera_name, resolution, validate_undistortion, store, progress)`. The
  `progress(index, total, label)` callback drives the calibration popup.
  `CalibrationResult` carries `square_size`/`square_height`/`square_unit`
  plus `flags`/`opencv_version`/`error_stats`/`pose_diversity`/
  `undistortion_crop_fraction` (all optional when loading old files).
- `stereo_engine.py` — `StereoPairManager.validate()` (re-detects stale
  records first), `StereoCalibrationEngine.run()` (guards corner counts),
  `StereoCalibrationResult`.
- `validation.py` — `validate_records()` (duplicates, corner-count checks).
- `storage.py` — `CalibrationStore` (results, overlays, undistorted images,
  failed captures), `sanitize_name`.
- `camera_manager.py` — camera enumeration/capture. **The See3CAM_CU30 has
  never been physically tested — never claim hardware works.**
- `synthetic.py` — `render_checkerboard_image` for tests.

### `app/workers.py` — QThread workers + progress-dialog helpers
- `DetectionWorker`, `ValidationWorker`, `PatternDetectWorker`.
- `CalibrationWorker` — signals `progress(str)`, **`progress_step(int,int,str)`**,
  `finished_with_result(object)`, `error(str)`; `cancel()` raises
  `CalibrationCancelled` internally so a cancelled run delivers **no result**.
- **`run_calibration_with_progress(engine, records, pattern, camera_name,
  resolution, store, parent, on_finished, on_error=None)`** — modal
  QProgressDialog (slider + Cancel) around CalibrationWorker. Used by the
  camera, upload, and existing-dataset panels.
- `RedetectWorker` + `run_redetect_with_progress(...)` — same pattern for
  re-detection.
- `DiscoveryWorker`, `FormatProbeWorker` — async camera probing.

### `app/util/` + `app/version.py` — cross-platform infrastructure
- `paths.py` — **the only module** allowed to branch on `sys.frozen`,
  platform or data-dir env vars. Dev → `<repo>/results`; frozen Windows →
  `%LOCALAPPDATA%\CameraCalibration\{Data,Logs,Config,Cache}`; frozen Linux →
  XDG dirs. `CAMCAL_RESULTS_DIR` overrides results. Never scatter such
  checks into widgets/engines.
- `atomicio.py` — `atomic_write_bytes/text/npz/image`, `atomic_copy`
  (`.part` + `os.replace`, atomic on Windows and Linux; cleanup on failure).
  **All persistence must go through these** — no direct `write_text`/
  `write_bytes`/`imwrite`/`np.savez` for results.
- `diagnostics.py` — system diagnostics report (no image/calibration content).
- `../version.py` — `__version__` single source; build metadata injected by
  packaging via `build/version_info.json` (absent in dev → empty dict).

### `app/widgets/` — Qt UI
- `main_window.py` (in `app/`) — tab container for the four source panels.
- `camera_panel.py`, `upload_panel.py`, `stereo_panel.py`,
  `existing_dataset_panel.py` — the four workflows.
- `dataset_panel.py` — shared image table/viewer with Add / Remove Selected /
  **Re-detect** / Clear buttons and a right-click context menu.
- `square_size.py` — `SquareSizeControl`: square **width × height** with a
  "link" checkbox (linked = square board) and a live board-size readout.
  **The dx/dy origin-offset feature was removed on purpose — do not re-add it.**
- `calibration_result_dialog.py`, `validation_dialog.py`, `image_viewer.py`
  (`ImageCanvas`, 16:9-capped), `coverage_widget.py`.

## Key conventions & gotchas

- **Board geometry**: square width × height (`square_height=None` means square).
  GUI default square size 25.0 mm; engine default 1.0 (tests rely on it).
  Board presets: 9x6, 8x6, 10x7, 11x8, 7x6, 6x6, Custom (inner corners).
- **Pattern changes are safe**: engines call `redetect_for_pattern()` before
  calibrating and filter out records whose corner count ≠ pattern. This
  prevents the OpenCV `numberOfObjectPoints == numberOfImagePoints` crash when
  calibrating after switching patterns.
- **Calibration UX**: clicking Calibrate opens a cancelable progress popup
  (slider over reprojection + undistortion passes). Stereo calibration is
  still **synchronous** (no popup yet) — known follow-up.
- Long operations must run on QThread workers with a progress dialog; never
  block the GUI thread. `shutdown()` on panels must cancel + wait workers.
- Qt layout lessons (don't regress):
  - `addWidget(w, stretch, Qt.AlignHCenter)` stops stretching unless the
    widget's size policy is `Expanding` in both axes.
  - 16:9 video cap = `sizeHint()` → `QSize(int(h*16/9), h)` +
    `setMaximumWidth` in `resizeEvent` + `AlignHCenter`.
  - `int(Qt.ContextMenuPolicy)` raises TypeError in this PySide6 — compare
    enums directly. `QSize` has no `.getRect()`.
- Failed captures are **kept** in the dataset (not auto-deleted) so they can
  be re-detected or removed individually.
- **Corner ordering**: `object_points()` uses the classic x-fastest (row-major)
  order. `findChessboardCornersSB` returns rot180 order — both
  `detect_corners` and `detect_corners_live` canonicalize (reverse) it so
  correspondence always matches object points.
- **Storage**: `save_calibration` archives previous results into `history/`
  (never overwrite silently) and sets `result.directory`; per-image
  reprojection diagnostics are saved as `detected/<id>_reproj.jpg` during
  calibration when a store is present.
- **Experiments**: `tools/calibration_experiments.py` compares calibration
  configurations on identical cached detections (cache + report + overlay
  contact sheets under `experiments/`). Run with `--configs base,a,b,...`.
- **Baseline protection**: `tests/golden/` fixtures and
  `tests/baseline/real_results_manifest.json` pin persisted calibration
  values and the real 367-image dataset (sha256). Regression tests fail if
  packaging work changes them. After an *intentional* recalibration run
  `tools/update_baseline_manifest.py`; never regenerate golden fixtures
  casually (they capture the pristine pre-production behavior).
- **Repo hygiene**: git on `main`; `.gitignore` excludes `venv/` (Windows
  build env), `results/`, `experiments/`, `img/`, `build/`, `dist/`,
  `releases/`, `config/`, `.cache/`. Baseline commits: `075b341` (pristine),
  `6d6cbd1` (fixtures), `4ea5afd` (Phase 2), `394b683` (Phase 3). Release
  bundles exclude tools/, tests/, experiments/, samples/, img/, results/,
  venv/ (enforced by the `packaging/` specs; sole exception: golden fixtures
  bundled as `golden/` for the frozen self-check).

## Recent changes (newest first — always append here)

- **2026-12-17**: Phase 6 — release engineering (branch
  `phase6-release-engineering`; main stays at Phase 5 until merge).
  **6A** audit (`PHASE6_INITIAL_AUDIT.md`): artifacts/scripts/hardware
  inventoried; found `build_windows.ps1` exit-code gap + repo has no
  LICENSE/README/CI. **6B** license: owner confirmed **MIT** — `LICENSE`,
  pyproject field, DEB copyright (no more `License: UNKNOWN`),
  `packaging/notices/` (verbatim texts from the pinned wheels: Qt/PySide6
  LGPL-3.0, OpenCV Apache-2.0 + LICENSE-3RD-PARTY incl. FFmpeg LGPL, NumPy
  BSD-3, PyInstaller COPYING w/ **Bootloader Exception** — no GPL effect on
  the app, PSF; notes for MSVC runtime/system libs/Inno/dev-only tools)
  shipped in installer (`{app}\licenses`) + DEB
  (`/usr/share/doc/camera-calibration/licenses`); `DEPENDENCY_LICENSE_REPORT.md`
  (risks R1–R4 documented). **FIX**: `build_deb.sh` kept a STALE artifact
  when the output .deb pre-existed (`mv` was guarded) — always replaces now.
  **6C** CI: `.github/workflows/tests.yml` (ubuntu-22.04 + windows-latest ×
  py 3.10–3.13; matrix justified by wheel tags: PySide6 cp310-abi3, cv2
  cp37-abi3, numpy cp310–cp313) + `linux-package.yml` (bundle→DEB→install→
  purge data-preservation); YAML-validated, steps mirror locally validated
  procedures; **not executed** (no CI remote — documented). **6D**:
  `build_windows.ps1` $LASTEXITCODE checks + artifact existence checks
  (both scripts); `packaging/make_release_manifest.py` →
  `releases/SHA256SUMS` + `RELEASE_MANIFEST.json` (provenance, no private
  paths; bit-for-bit reproducibility NOT claimed — checksums + recorded
  provenance instead). **6E**: optional signing — `packaging/windows/
  sign_release.ps1` (store-based Authenticode via env vars, no secrets in
  git, UNSIGNED-reporting skip mode, -Require exit 2) +
  `packaging/linux/sign_manifest.sh` (GPG detached sigs of integrity files;
  checksum≠signature; no APT repo signing); artifacts currently **UNSIGNED**
  (explicit). **6F** hardware: `tools/hardware_camera_test.py` (cv2-level
  probe: enumeration/open/capture/resolution read-back/measured FPS +
  stability/release/reconnect/graceful-unavailable); **RECORDED** Windows
  Integrated Camera: DSHOW 7.55 fps @1080p stable (jitter 0.16) vs MSMF
  25.64 fps bursty (jitter 1.30), 3 resolutions genuinely supported, 0
  failed reads; WSL V4L2 graceful no-device path; evidence in
  `hardware-reports/*.json`; `HARDWARE_VALIDATION.md` (procedures, PENDING
  matrix: See3CAM_CU30 absent/iGS612 absent/AXIS absent/Linux V4L2
  hardware; recording template). App backend preference UNCHANGED.
  **6G** docs: `README.md` (new — platforms, backends, calibration
  limitations incl. 95-vs-99.5 mm + FIX_K3, known issues, data/backup/
  upgrade/uninstall, verification), DEPENDENCIES Python-matrix note,
  checklist CI step. Full gate + release decision: `PHASE6_REPORT.md`.

- **2026-12-16**: Phase 5 — Windows installer + Linux DEB (no AppImage /
  auto-update / CI). New: `packaging/windows/installer.iss` (Inno Setup 6;
  stable AppId `e9c26212-153d-4778-8261-a5ec38b91a1e` — registry key has NO
  braces around the GUID; Program Files default; all-users Start Menu;
  optional desktop icon; uninstall never touches `%LOCALAPPDATA%`),
  `packaging/windows/build_installer.ps1` (version from `app/version.py`,
  ISCC auto-detect; wraps the Phase-4 bundle, never rebuilds it),
  `packaging/linux/deb-template/` (control/launcher/desktop/copyright/
  changelog) + `packaging/linux/build_deb.sh` (stages under `/tmp` — drvfs
  0777 breaks dpkg-deb; normalizes 0755/0644; **no maintainer scripts by
  design** so removal/purge can never touch user data). DEB `Depends:`
  verified by scanning NEEDED entries of every bundle ELF + dpkg -S/apt-cache
  mapping: libc6, libdrm2, libegl1, libgl1, libwayland-{client,cursor,server}0,
  libwayland-egl1, libxcb1 + 8 xcb util libs, libxkbcommon-x11-0 (bundled and
  therefore NOT declared: libstdc++, libgcc_s, libfontconfig, Qt/OpenCV/
  NumPy/Python). glibc floor measured by full symbol scan: **2.35** →
  Ubuntu 22.04+/Debian 12+ (tested 22.04.5 incl. WSLg; Debian untested).
  Repo declares NO license → DEB copyright honestly says `License: UNKNOWN`.
  Launcher gates GUI mode on xcb libs with an actionable apt hint; CLI modes
  need none (both paths validated). Validated end-to-end on both platforms:
  install → CLI battery → upgrade (1.0.0→1.0.1 test builds) → uninstall/purge,
  with SHA-256-proven user-data preservation; Windows registry version
  transition verified. Docs: `INSTALL_WINDOWS.md`, `INSTALL_LINUX.md`,
  `RELEASE_CHECKLIST.md` (incl. manual camera test procedures — hardware
  still never claimed). Suite unchanged: 172 passed.

- **2026-12-15 (4)**: Phase 4 — PyInstaller **onedir** frozen builds (both
  platforms; no installers yet). New: `packaging/make_icons.py` (deterministic
  `assets/icon.png` + hand-written multi-size `icon.ico`, no Pillow),
  `packaging/make_version_info.py` (→ `build/version_info.json`: app version,
  commit, UTC timestamp, build OS, Python/PyInstaller/OpenCV/NumPy/PySide6 —
  the build provenance record), `packaging/{linux,windows}/camera_calibration.spec`
  (onedir, `console=False`, excludes pytest + unused PySide6 addons, bundles
  icon + `golden/` fixtures + version metadata; Windows spec also embeds the
  icon and a synthesized version resource — ProductVersion 1.0.0.0,
  SpecialBuild=commit, verified via PowerShell), `packaging/build_linux.sh` +
  `packaging/build_windows.ps1` (isolated build venvs from
  `requirements-build.txt`; env overrides BUILD_VENV/DIST/WORK),
  `app/selftest.py` (`--smoke-test`: offscreen MainWindow build/teardown,
  exit 0/1), `app/selfcheck.py` (`--self-check`: bundled golden persistence
  regression + data/log/config/cache writability incl. unicode + bundle
  integrity; works frozen and in dev), `tests/test_selfcheck.py`. Changed:
  `main.py` (new CLI flags, icon, `sys.exit(main())`, windowed-stdout guard),
  `paths.py` (`resource_root()`/`asset_path()` for `_MEIPASS`), `version.py`
  (multi-candidate build-info lookup), `main_window.py` (window icon),
  `storage.py` (**Windows fix**: `load_calibration` closes the NPZ handle
  eagerly — an open handle blocks `os.replace` on Windows, WinError 32),
  `main.py` (**Windows fix**: `_ensure_stdout` forces UTF-8 on piped streams
  — cp1252 pipes crashed on non-ASCII paths, e.g. unicode `CAMCAL_RESULTS_DIR`;
  consoles untouched), ASCII-only self-check output. Frozen data dirs:
  Windows `%LOCALAPPDATA%\CameraCalibration`, Linux XDG;
  `CAMCAL_RESULTS_DIR` / `--results-dir` overrides verified (argument wins);
  bundles never write into their own directory. Validated: Linux bundle
  (py3.10.12 build venv) and Windows bundle (py3.13.7 build venv, built via
  WSL interop — native toolchain) both pass `--version`/`--diagnostics`/
  `--smoke-test`/`--self-check` 4/4, env-override + unicode runs, and leave
  the bundle unmodified. Suite: **172 passed**. Docs: `BUILD_LINUX.md`,
  `BUILD_WINDOWS.md`; DEPENDENCIES.md pyinstaller row now verified.

- **2026-12-15 (3)**: Phase 3 — reproducible dependencies. `requirements.txt`
  = release lock (PySide6==6.12.1, numpy==2.2.6, **opencv-python-headless**==5.1.0.95),
  `requirements-dev.txt` (+pytest==9.2.0), `requirements-build.txt`
  (+pyinstaller==6.22.3 — verified in Phase 4). pyproject floors synced:
  `numpy>=2` (OpenCV 5.x metadata requires it), headless variant, extras
  `dev`/`build`. **Decision: headless OpenCV = release pin** — verified in
  4 clean environments (Linux py3.10.12 + Windows py3.13.7 × full &
  headless): full suite 168 passed (Linux) / 166+2 skipped (Windows) in all
  four; headless ships no Qt (the Linux full wheel ships `cv2/qt/` plugins);
  app has zero HighGUI usage. **Never install both OpenCV variants in one
  env.** Clean-install verification used throwaway venvs (Windows ones
  deleted for disk space; recreate per DEPENDENCIES.md). Existing `venv/`
  untouched (full opencv, numpy 2.5.5 — still valid for dev). Doc:
  DEPENDENCIES.md.
- **2026-12-15 (2)**: Phase 2 — production safety / cross-platform compatibility.
  **No calibration math, detector, object-point, flag or stereo-geometry changes.**
  New: `app/util/paths.py` (single source of truth for platform dirs: dev
  `<repo>/results`; frozen Windows `%LOCALAPPDATA%\CameraCalibration\{Data,Logs,Config,Cache}`;
  frozen Linux XDG data/state/config/cache; `CAMCAL_RESULTS_DIR` env override;
  `ensure_dir()` with actionable permission errors), `app/util/atomicio.py`
  (atomic `.part`+`os.replace` writes for bytes/text/NPZ/images/copies —
  interrupted writes never corrupt or delete data), `app/version.py`
  (`__version__` + optional `build/version_info.json`; CLI `--version`),
  `app/util/diagnostics.py` + Help → *System Diagnostics* dialog (CLI
  `--diagnostics [PATH]`; records version/OS/Python/OpenCV/NumPy/PySide6/
  camera backends/data+log dirs; no file contents). Changed: `storage.py`
  (every write atomic; corrupt `calibration.json` → clear `ValueError`),
  `stereo_engine.py` (`save()` archives previous stereo.json/npz into
  `history/` — parity with the mono store), `main.py` (paths-based default,
  `--version`, `--diagnostics`), `main_window.py` (About version line,
  diagnostics menu action — additive only). **Baseline protection:** git repo
  initialized; pristine commit `075b341`; golden fixtures `tests/golden/`
  (mono+stereo, generated from pristine code) and real-dataset sha256 manifest
  `tests/baseline/real_results_manifest.json` prove K, D, rvecs, tvecs, R, T,
  errors and the real 367-image calibration are unchanged; new tests cover
  fresh-install layout, upgrade-over-existing-data preservation, stereo
  history, interrupted-write recovery, unicode filenames, permission errors.
  Suite: **168 passed** (was 142).
- **2026-12-15**: Final A/B/C calibration comparison — `tools/final_calibration_comparison.py`
  (report `experiments/final_comparison_report.json`, high-error sheet
  `experiments/overlays/high_error_C_1024x768.png`). Read-only against the
  detection cache, saved calibration and history; writes NEW artifacts only.
  Findings:
  - The latest saved run (99.5 mm, RMS 0.8316, k3 1.1097) used `flags=0`
    (full model) — **NOT** CALIB_FIX_K3. It is reproduced exactly from the
    cache with canonical ordering (max|dK| 1.8e-9, max|dD| 1.7e-10).
  - A (95 mm, k3 fixed) RMS 1.0805 / fx 1402.4; B (99.5 mm, k3 fixed) RMS
    0.8317 / fx 1292.2; C (99.5 mm, full) RMS 0.8316 / fx 1291.9 / k3 1.108.
    k3 is exactly 0.0 for A and B.
  - Stability (30x image bootstrap): intrinsics are stable (std fx ~5.7 px
    ~0.4%, cx ~7.4 px); full-model k2/k3 are degenerate (rho -0.98, std k3
    0.58) explained by corr(r^4, r^6) = 0.97 over r in [6, 528] px; FIX_K3
    yields a stable k2 (std 0.04). **B is the most stable configuration.**
  - Pose audit: the summary line "rotation 168.1-180.7 deg" is the **mean-max**
    of the axis-angle magnitude (true min 41.2 deg), not a min-max range, and
    NOT an Euler-angle artifact. The ~180 deg magnitude is a **corner-labeling
    convention** effect: the same physical boards give mean ~28 deg with SB
    labeling vs ~162 deg with classic labeling. Harmless — absorbed by the
    extrinsics (intrinsics + per-image errors invariant). Follow-up: report
    min-max / tilt / azimuth diversity instead of mean-max.
  - Seven images exceed 2 px (image_110 5.22, image_141 4.46, image_250 3.69,
    image_355 2.71, image_366 2.47, image_089 2.39, image_209 2.01) — kept.
- **2026-12-14**: Monocular calibration audit + corrections (evidence in
  `experiments/report_1024x768_images.json`, harness `tools/calibration_experiments.py`):
  - `detect_corners`/`detect_corners_live` now canonicalize the
    `findChessboardCornersSB` corner order (SB returns rot180 vs the classic/
    `object_points` convention — verified 225/225 comparable images), so
    object/image correspondence matches the documented "origin at first inner
    corner". Do not remove this canonicalization.
  - `CalibrationResult` records `flags`, `opencv_version`, `error_stats`
    (mean/median/std/min/max/p95/>2px count), `pose_diversity` and
    `undistortion_crop_fraction`; shown in summary lines; old result files
    still load (defaults).
  - `CalibrationStore.save_calibration` archives the previous calibration
    json+npz into `history/` (never silently overwrites) and sets
    `result.directory`; new `save_reprojection()` stores per-image
    diagnostic overlays (`detected/<id>_reproj.jpg`) written during
    calibration when a store is present.
  - Result dialog: error histogram widget, top-5 high-error list (images are
    reported, never auto-discarded), reprojection diagnostics view on error
    table selection.
  - Key audit finding: the assumed **95 mm vertical pitch is physically
    suspect** — 99.5 mm drops RMS 1.08→0.83 and converges every parameter
    toward the official UQ reference (fx 1292 vs 1258, cx 526 vs 538,
    cy 365 vs 380, k1 -0.30 vs -0.32). `CALIB_FIX_K3` removes the k2/k3
    degeneracy (full model re-grows k3≈1.1 and flips k2's sign). Board needs
    physical re-measurement; use a k3-fixed model for stability.
- **2026-12-13 (2)**: Added `tools/diagnose_camera.py` — scans device indexes
  0-7 across backends and reports why each fails (privacy settings, WSL,
  in-use camera). Note: this WSL dev environment has NO `/dev/video*` devices
  and Windows Python 3.13 lacks PySide6 — the GUI must run natively on Windows
  to see the laptop webcam.
- **2026-12-13**: Removed the dx/dy origin-offset feature entirely (control
  spinboxes, engine/result fields, serialization, summary lines, panel
  wiring). Fixed the calibrate-after-pattern-change crash via
  `redetect_for_pattern()` + corner-count guards in both engines. Added the
  cancelable calibration progress popup (`run_calibration_with_progress`) to
  the camera, upload, and existing-dataset panels.
- **2026-12-12**: Upload "add images" result popup with Re-detect action;
  rectangular boards (square width × height); re-detect background worker +
  progress dialog; context-menu Re-detect/Delete; per-image removal; live
  corner overlay; capture-ready notification; 16:9 panel caps; async camera
  discovery/format probing.