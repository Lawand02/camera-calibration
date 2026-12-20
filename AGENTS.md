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

- **2026-12-20 (7)**: v1.0.0 release preparation (branch
  `phase6-release-engineering` @ d74ac9d; **nothing committed/staged** per
  task rules; no app/ code changes — the app diff remains exactly the
  FIX_K3 set; calibration results hash-verified UNCHANGED).
  `README.md` fully rewritten for a public audience (features with
  verification status, screenshots policy, pinned requirements,
  per-artifact installation + unsigned status, quick start verified
  against real UI labels — input-source combo, panel buttons — results
  guide incl. FULL-vs-FIX_K3 + "low RMS ≠ physical accuracy", structure,
  build-from-source, testing, limitations, roadmap with
  `X_LWIR = R_rel · X_RGB + T_rel`, contributing, MIT). `.gitignore`
  extended (.mypy/.ruff caches, .coverage, htmlcov, env/, logs/, *.log,
  *.part/*.tmp, .env*, *.pem/*.key, .idea/, .vscode/, desktop.ini;
  `*.spec` deliberately NOT ignored — packaging specs are maintained
  sources); `git check-ignore` validated both directions. New:
  `CHANGELOG.md` ([1.0.0] - 2026-12-20, verified content only),
  `RELEASE_NOTES.md`, `docs/{INSTALLATION,BUILDING,ROADMAP}.md`,
  `docs/screenshots/README.md` (NO screenshots shipped — none fabricated),
  `.github/pull_request_template.md` + ISSUE_TEMPLATE (bug/feature),
  `V1_RELEASE_READINESS_REPORT.md` → verdict **CONDITIONALLY READY**.
  Version already consistent: single source `app/version.py` = 1.0.0 →
  pyproject/deb (build_deb.sh parses)/installer (build_installer.ps1
  parses)/make_version_info/make_release_manifest; frozen bundle built
  TODAY reports 1.0.0 @ d74ac9d correctly (dev `build/version_info.json`
  is a stale gitignored artifact — cosmetic only). Executed today: suite
  **184 passed**, `--smoke-test` OK, `--self-check` 4/4, Linux bundle
  rebuilt (`build_linux.sh` exit 0) + frozen smoke/self-check gates pass.
  Blockers (owner actions): no GitHub remote (CI never executed; publish
  impossible), `releases/` artifacts stale (Phase 6, pre-FIX_K3 — rebuild
  DEB/installer + manifest from the release commit), artifacts unsigned,
  hardware matrix incomplete (Integrated Camera only), screenshots
  pending. Staging plan (categories A–D, explicit `git add` list +
  commit message `release: prepare Camera Calibration v1.0.0`) in
  V1_RELEASE_READINESS_REPORT.md §12 — NOT executed.

- **2026-12-20 (6)**: Phase 10 — physical accuracy validation
  (`experiments/phase10_physical_accuracy_2026/`, gitignored). **Physical
  accuracy NOT VALIDATED — all six spec questions INCONCLUSIVE**: no
  independent board measurements exist (board never measured; spec §9 stop
  rule applied — nothing fabricated, nothing inferred from the calibration,
  calibration untouched, model selection stays closed at Phase 9's FIX_K3).
  Delivered: `PHYSICAL_MEASUREMENT_PROTOCOL.md` (multi-square-span pitch
  measurement, board dims, flatness, rigidity, instrument/resolution
  recording, Type A/B + combined uncertainty, STOP rule),
  `measurement_template.csv`, `scripts/` (00_intake, 01_sensitivity with
  ready-to-use MEASURED mode, 02_uncertainty, 03_summarize_measurements,
  geometry_tests_template = §5 design gated NOT RUNNABLE, 90_finalize),
  manifests + `validation.json` (protection **PASS**: app/tests/golden/
  persisted/all 5 prior experiment dirs/official .m UNCHANGED, git HEAD
  d74ac9d unchanged, status identical, no commits; suite not re-run — no
  app code touched). **Key computational finding (F1, measured)**: under
  UNIFORM pitch scaling the solution scales EXACTLY — depths ×s while
  fx/fy/cx/cy, D, R and reprojection are INVARIANT (|Δfx| ≤ 1e-4 %,
  |dD| ≤ 6e-6, RMS 1±1e-7, tz ratio/s = 1±2e-8): object scale is absorbed
  by translation (u = cx + f·X/Z) → **board scale cannot explain any
  intrinsic-focal discrepancy** (upgrades the Phase 8/9 ledger: Phase 8's
  −4.86 px fx move was ANISOTROPIC scaling, unabsorbable, still ≪ 33 px;
  Phase 9 H1 decomposition stands). Metric scale is inherited 1:1 from the
  pitch assumption (tz ∝ s). **Uncertainty budget (F2)**: corner-residual
  proxy mean 0.432/p95 1.35 px (n=14,680, both models); intrinsic
  bootstrap std fx 6.49 px etc. (Phase 9 cited); NEW depth estimator
  variability **1.68 %** (median-tz std 59.3 mm @ 3530 mm, B=50 paired,
  seeds 20268220..20268269) — larger than caliper-grade pitch uncertainty
  would be. To complete validation: fill measurements/measurement_log.csv
  per protocol → 03_summarize → 01_sensitivity (measured mode) → report
  re-issue. Gotcha: p10common.py imports app modules headlessly; Phase 10
  never decodes raw images (Phase 9 detections_492.npz, hash-pinned).

- **2026-12-19 (5)**: Phase 9 — full 492-image calibration & model
  stability validation (`experiments/phase9_full492_validation_2026/`,
  gitignored; `bash run_all.sh` = stages 00→12, report before manifest;
  master report `PHASE9_REPORT.md`, plan `PHASE9_PLAN.md`). Read-only:
  intake + stage-11 SHA-256 re-verification → official 492, reference .m,
  our 367 + persisted calibration, all 4 prior experiment dirs, app/,
  tests/, golden, failed/ ALL UNCHANGED; git HEAD/branch UNCHANGED, status
  identical; suite **184 passed**; nothing committed. **Central finding:
  only 367/492 official images are usable and they ARE the existing 367
  (pixel-identical, Hamming-0 + full-array equality)** — the other 125
  contain no detectable 8x5 board under ANY production-equivalent config
  (24-pattern sweep: 25 images with relaxed-flag false-positive hits only,
  e.g. 5 "8x5" with aspect 0.88–0.99 vs board ~1.005; **100 are
  pixel-identical to the app's own 2026-12-14 failed/ captures**, 25 never
  uploaded; official .m exports **no valid poses among the 125** — .m fact:
  492 pose slots, only **103 non-NaN, ALL inside our 367**). So the
  "full-492" calibration == the 367 calibration (reproduction gate:
  detections bit-identical to Phase 8 record; persisted reproduced to
  max|dK| 6.4e-10 px; FIX_K3 == uq record to 4e-16). Verdict **FIX_K3
  preferred** (rules R1 corr(k2,k3)=−0.984 ✓, R2 ratio 15.2× ✓, R4
  held-out Δ 1.3e-4 px ✓, R5 no FULL benefit 0/5 ✓; R3 strict-fail
  documented: k3 bootstrap CI [0.002, 2.219] barely excludes 0 — OR-rule
  carried by R1). **NEW: k3 sign-flips across coverage subsets** (inner
  −2.59 vs outer +1.64, spread 1.90) — decisive non-identifiability
  evidence; corr(r⁴,r⁶)=0.9665 over radii 3–533 px. Coverage identical to
  uq record (9/9 cross-checks; annulus 36.1% unsampled stands). Held-out:
  cluster-aware splits leak-free (fixed a real bug en route: seen-set mixed
  filenames/indices duplicated clusters → 10 phantom leaks; after fix 0/5);
  standard splits leak 36/365 (comparison only). **Reference gap
  DECOMPOSED**: calibrating on the official 103-pose subset → fx 1268.06
  (**+9.55 px** vs official, was +33.40) → ~71% of the gap = official
  effective observation set (H1 supported, assumption-labeled); ~9.5 px
  (~1.9σ) residual = estimator-level, untestable locally; board scale
  re-contradicted (implied 102.654×102.751 mm → fx −4.86 only, residual
  +28.53); 125-image difference measured NOT the cause. Root cause
  INCONCLUSIVE-but-narrowed. Undistortion FULL-vs-FIX_K3: mean 0.187 / p95
  0.610 / max 3.98 px (center band 0.028) — exceeds 0.1 px insignificance
  band (edge-precision relevant). Same 7 outliers as all prior phases
  (max 5.22 px, ALL classic-fallback detections; 25/367 valid images use
  fallback); labeled sensitivity (exclude 5 clipped+top-decile) −0.028 px
  RMS, nothing removed. Gotchas: uq coverage definitions are
  principal-point-referenced CORNER radii + corner-count 4×4 grid +
  "azimuth"=horizontal tilt atan2(nx,|nz|) (reverse-engineered from
  uq/05_pose.py to pass the cross-check); `np.histogram2d` returns 3
  values; read tool cannot view BMPs (quantitative forensics instead).

- **2026-12-19 (4)**: Phase 8 — physical accuracy & repeatability
  validation (`experiments/phase8_physical_validation_2026/`, gitignored;
  `bash run_all.sh` = stages 00–06, ~8 min; master report
  `PHASE8_REPORT.md`, plan pre-registered in `PHASE8_PLAN.md`). Read-only:
  all historical experiments + golden + dataset + persisted calibration
  SHA-256-verified UNCHANGED (stage 00 and 05); git state identical before/
  after; suite **184 passed**; symbolic flags only (app model API); nothing
  committed. Findings: (1) **Repeatability PASS** — FULL vs FIX_K3
  held-out equivalent under BOTH 5x 80/20 split schemes (seeds
  20261217+1000+i standard / +2000+i cluster-aware; |Δ| ≤ 0.0005 px); k3
  degeneracy reproduces on independent subsets (FULL k3 std 0.474/0.103 vs
  FIX_K3 k2 std 0.016–0.018, k3 ≡ 0). (2) **Leak audit (new)** — 24
  perceptual near-duplicate pairs at the app's own `_dhash` Hamming ≤5
  threshold (335 at ≤8), **0 corner-space duplicates** (min corner
  deviation 3.95 px), 18 multi-clusters (largest 5, 42 images); standard
  splits leak 37/365 val slots → standard held-out NOT claimed fully
  independent; cluster-aware (leak-free) splits carry the independence
  claim, equivalence holds there too. (3) **Official-reference
  investigation** — MEASURED: our 367 images are a **shuffled, 1:1,
  pixel-identical subset of the official 492 cam0 images** (367/367
  Hamming-0 dHash matches; our image_001 = cam0_image00475; official set
  lives in Downloads/MultiCamera0_calibration — all 492 are available
  locally for a future full-set calibration!). The naive board-scale
  explanation is **contradicted**: recalibrating at the implied ~102.7 mm
  pitch moves fx only −4.9 px (residual +28.6 vs official 1258.51) —
  distortion+pose absorb ~85% of object-scale change; cx converges toward
  official (535.8 vs 538.0), cy does not (371.4 vs 380.4). Ledger:
  image-set difference = confirmed contributing factor; estimator/corner
  effects untestable locally; physical board unmeasured → root cause
  INCONCLUSIVE. (4) **Protocols prepared, no claims made**:
  `PHYSICAL_VALIDATION_PROTOCOL.md` (caliper pitch/board/flatness/print-
  scaling procedure + uncertainty budget) and
  `REAL_CAMERA_VALIDATION_PLAN.md` (See3CAM_CU30 capture matrix incl.
  frame-corner coverage for k2/k3 separability, Full-vs-FIX_K3 with
  pre-registered rules, independent distance checks; hardware never tested
  — nothing claimed; UQ preference NOT assumed universal). Verdicts:
  8 PASS / 0 FAIL / 4 INCONCLUSIVE (physical accuracy, reference root
  cause, real camera, full-frame k2/k3 separability). Gotchas: `_dhash`
  returns Python ints > int64 → use dtype=uint64 for hash arrays;
  uq_final_validation's stage-07 manifest recorded only TOP-LEVEL data
  files (scope hash comparisons accordingly).

- **2026-12-19 (3)**: FIX_K3 implemented as the recommended calibration
  configuration (branch `phase6-release-engineering`, **uncommitted** — no
  merge/release). New in `app/core/calibration_engine.py`: named models
  `CALIB_MODEL_FULL` ("FULL_MODEL", flags=0 — unchanged historical default)
  and `CALIB_MODEL_FIX_K3` ("FIX_K3", flags=`cv2.CALIB_FIX_K3` exactly, no
  other bits) + `calibration_model_flags()` / `distortion_model_name()`.
  Engine API unchanged (plain `flags: int = 0`). UI: new
  `app/widgets/calibration_model.py` (`CalibrationModelControl`: combo
  "Full distortion model" / "Fix k3 (recommended for UQ 367-image
  validation)" + one-line description) integrated into camera/upload/
  existing-dataset panels (default = full model; no dataset-profile system
  exists, so the choice is exposed in the UI per spec). Result reporting:
  `CalibrationResult.distortion_model` (optional, additive JSON key — old
  files load unchanged, name derived from flags; NPZ untouched); summary
  now always shows "Distortion model: NAME (OpenCV flags: n)". Tests:
  `tests/test_calibration_model.py` (12: flags exactness incl.
  `flags & ~CALIB_FIX_K3 == 0`, k3≡0 under FIX_K3, full-model
  determinism, both models complete, legacy-dict compat, **golden
  fixture SHA-256 pins**, GUI control). Suite **184 passed**. Engine
  validation `experiments/fixk3_engine_validation_2026/` (gitignored):
  367-image UQ dataset through the real engine with a `calibrateCamera`
  spy — **engine really passed flags=128 for FIX_K3** (spy-proven, not
  just UI), RMS 0.8317079899 (baseline 0.8317080825, Δ9.3e-8 px float
  order; task "~0.831708" ✓), k3 exactly 0; FULL run flags=0 reproduced
  persisted RMS exactly; persisted files unchanged (store=None). Docs:
  `CALIBRATION_MODELS.md` (new) + README pointer; report
  `FIXK3_IMPLEMENTATION_REPORT.md`. **Gotcha: `cv2.CALIB_FIX_K3` = 128 in
  OpenCV 5.x (32 in 4.x) — never hardcode the number.** Untouched:
  detection, refinement, object points, calibration math, reprojection,
  stereo, schemas, existing results, both prior experiment dirs.

- **2026-12-19 (2)**: Final independent validation — UQ St Lucia 367-image
  calibration (`experiments/uq_final_validation_2026/`, self-contained +
  gitignored; `bash run_all.sh` re-runs stages 00–08, ~6 min). Read-only;
  previous experiment `full_vs_fix_k3_2026/` hashed before/after →
  **PRESERVED**; inputs (367 images, persisted calibration + history, golden
  fixtures, app/ + main.py + tests/ trees, official .m, tools) re-hashed
  after → **UNCHANGED**; git shows only this AGENTS.md entry; suite 172
  passed; **nothing committed**. Findings: **Task 1** latest saved run
  (ts 2026-12-15T09:37:56) = **FULL model** — flags=0, k3=+1.109710
  estimated, RMS 0.8315749390; app has no flag config (engine default
  `flags: int = 0`); history holds the old 95 mm run (RMS 1.0797, flags
  absent — pre-Phase-2 schema) + a bit-identical archived 99.5 mm run.
  **Task 2** A/B reproduced on identical fresh detections: full vs persisted
  max|dK| 1.8e-9, per-image diff 8.9e-16 px; results **bit-identical** to
  the previous experiment; undistortion maps (all 367, alpha=0) differ by
  max 5.18 px / mean 0.36 px (growth with radius = frame corners).
  **Task 3** 7 images >2 px — **the same 7 under both models** (image-
  specific, not model-specific); full metrics + corner overlays in
  `outlier_images/`; no removals. **Task 4** the persisted "rotation
  168.1–180.7°" = **mean–max of per-image axis-angle magnitudes
  degrees(‖rvec‖)** (`calibration_engine.py`), verified by exact
  recomputation; ~180° is the corner-labeling convention artifact. Tilt
  0.4–57.7°, depth 1870–5677 mm (3.0×), 15/16 grid cells, pairwise
  orientation mean 39.4°; **azimuth swing narrow (4/12 bins)** →
  pre-registered diversity verdict **PARTIAL** (sufficient for intrinsics;
  limits: azimuth + unsampled outer annulus → k2/k3 inseparable).
  **Task 5** official references distinguished: webpage record (hardcoded
  OFFICIAL in `tools/final_calibration_comparison.py`) is numerically
  **identical** to `Calib_Results_left.m` (Downloads/MultiCamera0_calibration/
  …/cam0/, Bouguet export) which adds uncertainties (fc ±4.98 px) +
  **est_dist=[1,1,1,1,0] → official k3 NOT estimated** + n_ima=492 (103
  valid poses). Official k2=+0.1797 matches FIX_K3's sign (full model's is
  opposite); both our models sit +33 px (+6.7σ) above official fx — board-
  scale assumption, not model choice; RMS differences ≠ proof of physical
  accuracy. **Recommendation: FIX_K3** (fit-equivalent ΔRMS 1.3e-4 px;
  k3 degenerate corr −0.9835, 14.7× stability ratio; structurally
  consistent with official reference; identical outlier behavior).
  Deliverables: `comparison_report.md`, `calibration_full/fix_k3.json`,
  `per_image_errors.csv`, `outlier_images/`, `pose_diversity.png`,
  `intrinsic_comparison.csv`, `reproduction_manifest.json`. Gotcha fixed
  en route: OpenCV 5.1 `initUndistortRectifyMap(CV_32FC2)` returns
  `(interleaved (H,W,2) array, None)`; tilt formulas must reference |nz|
  (board normal can point away from camera).

- **2026-12-19**: Calibration experiment — full 5-coefficient model vs
  `cv2.CALIB_FIX_K3` (`experiments/full_vs_fix_k3_2026/`, self-contained +
  gitignored; `bash run_all.sh` re-runs all 8 stages, ~5 min). Read-only
  against the 367-image UQ St Lucia dataset; production code, persisted
  calibration and golden fixtures untouched (SHA-256 re-verified; git clean;
  suite 172 passed). Protocol pre-registered in `experiment_config.json`
  before execution; calibration call mirrors `calibration_engine.py` exactly.
  Results: (1) fresh production detection reproduces the persisted full-model
  calibration **exactly** (max|dK| 1.8e-9) and matches
  `experiments/cache_1024x768_images.npz` 367/367 — **gotcha: that cache
  stores RAW SB (rot180) corner order; reverse SB rows before comparing with
  production detections** (same canonicalization as
  `tools/final_calibration_comparison.py`). (2) Both models fit identically:
  RMS 0.831575 (full) vs 0.831708 (FIX_K3) px; held-out (5× 80/20 splits,
  solvePnP protocol) differs by ≤0.0005 px per split. (3) Full model's k3 is
  degenerate: 50-rep paired bootstrap corr(k2,k3) = −0.9835, k3 std 0.655 vs
  FIX_K3 k2 std 0.045 (14.7× ratio), explained by corr(r⁴,r⁶) = 0.966 over
  r ∈ [6, 528] px. (4) Pre-registered rules R1∧R2∧R3 all PASS →
  **prefer FIX_K3 for this dataset**, standing caveat: physical accuracy is
  unverified until the board is physically re-measured (99.5 mm pitch is an
  assumption; first-order 100 mm scaling → fx ≈ 1298.4, D invariant).
  Undistortals (alpha=0) geometrically identical — max 8-bit diff 190 only at
  frame corners (r≈583–624 px), ≤0.021% of pixels >100 levels. Evidence:
  `comparison_report.md` + 10 plots + 6 visualizations + per-stage JSON/NPZ.
  Nothing committed (experiment outputs gitignored; AGENTS.md edit only).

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