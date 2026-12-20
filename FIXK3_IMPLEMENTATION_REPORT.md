# FIX_K3 Implementation Report — Recommended Calibration Configuration

Date: 2026-12-19. Branch: `phase6-release-engineering` (uncommitted — no
merge/release performed, per task). Suite: **184 passed** (172 existing +
12 new). Golden fixtures: hash-pinned and **unchanged**.

## Objective

Implement FIX_K3 (`cv2.CALIB_FIX_K3`) as a selectable, recommended
calibration configuration for the 367-image UQ St Lucia dataset, keeping
FULL_MODEL (flags=0) as the unchanged default.

## Experimental evidence relied on (prior experiments, read-only)

- Full model: RMS 0.8315749390 px, k3 = +1.109710, bootstrap corr(k2,k3)
  = -0.9835, k3 std 0.655.
- FIX_K3: RMS 0.831708 px, k3 ≡ 0, k2 std 0.045 (14.7x stability ratio),
  held-out equivalent (≤ 0.0005 px/split over 5x 80/20 splits).
- Official UQ reference (`Calib_Results_left.m`) does not estimate k3
  (`est_dist = [1,1,1,1,0]`).
- Sources: `experiments/full_vs_fix_k3_2026/`,
  `experiments/uq_final_validation_2026/` (both preserved, gitignored).

## Requirement-by-requirement

### 1. Engine inspection

Flags are configured in exactly one place: `CalibrationEngine.__init__`
parameter `flags: int = 0` (app/core/calibration_engine.py), consumed by the
single monocular call `cv2.calibrateCamera(objpoints, imgpoints, image_size,
None, None, flags=self.flags)` (calibration_engine.py:282-284). No other
monocular calibration function uses flags; stereo geometry untouched.
Panels constructed `CalibrationEngine()` with defaults and mutated
`square_size`/`square_height` at calibration time.

### 2. Calibration model configuration

`app/core/calibration_engine.py` (additive):
- `CALIB_MODEL_FULL = "FULL_MODEL"`, `CALIB_MODEL_FIX_K3 = "FIX_K3"`.
- `calibration_model_flags(model)` -> `0` for FULL_MODEL,
  `int(cv2.CALIB_FIX_K3)` for FIX_K3 — **exactly one flag bit, nothing
  else** (test-proven: `flags & ~cv2.CALIB_FIX_K3 == 0`); ValueError
  otherwise.
- `distortion_model_name(flags)` -> named model (CALIB_FIX_K3 bit set ->
  FIX_K3).
- Engine API unchanged (plain `flags: int`, default 0).

Note: `cv2.CALIB_FIX_K3` is **128 in the pinned OpenCV 5.1.0** (32 in
OpenCV 4.x). All code/tests use the symbol, never a hardcoded value.

### 3. Default behavior / dataset recommendation

Default remains `FULL_MODEL` (flags=0) — no silent behavior change for any
camera. The app has no dataset-profile system, so per the task the choice
is **clearly exposed in the UI**: the selector item is labelled "Fix k3
(recommended for UQ 367-image validation)".

### 4. User interface

New `app/widgets/calibration_model.py` — `CalibrationModelControl`:
- QComboBox: "Full distortion model" / "Fix k3 (recommended for UQ
  367-image validation)".
- One-line plain description under the combo (gray, 8pt): FIX_K3 "fixes the
  third radial distortion coefficient (k3) at zero. More stable when the
  board stays away from the image corners." No advanced math in the UI.
- `model_changed(str)` signal; `flags` property.
Integrated into **camera_panel**, **upload_panel**, **existing_dataset_panel**
next to the square-size control, following the SquareSizeControl pattern
(changed -> `_on_model_changed` -> `engine.flags`; engine flags re-set from
the control at calibration start). Default selection: full model.

### 5. Result reporting

- `CalibrationResult` gains optional `distortion_model: str` (additive).
- `calibration.json` gains the optional key `distortion_model`
  (demonstrated requirement: task mandates recording the model name).
  Backward compatible: old files load unchanged and derive the name from
  `flags` (`data.get("distortion_model","") or distortion_model_name(flags)`).
  **NPZ schema untouched.** No existing key changed or removed.
- Result summary now always shows
  `Distortion model: <NAME> (OpenCV flags: <n>)` (previously flags were
  shown only when non-zero). The result dialog renders `summary_lines()`,
  so model + flags + k1..k3/p1/p2 (D line) + RMS are all displayed.
- Recorded per result: model name, flags, D (k1,k2,p1,p2,k3), RMS — plus
  the pre-existing K/per-image/error_stats.

### 6. Regression tests — `tests/test_calibration_model.py` (12 tests)

- FULL_MODEL passes flags=0 (helper + default engine + determinism: two
  runs bit-identical K/D/rms).
- FIX_K3 passes exactly `cv2.CALIB_FIX_K3`, single bit, no other flags.
- k3 remains exactly 0.0 under FIX_K3 on synthetic boards.
- Existing FULL_MODEL behavior unchanged (flags 0, 5 coefficients,
  deterministic, golden fixtures load with derived name FULL_MODEL).
- Both models complete calibration (image count, finite RMS, per-image).
- Golden fixtures: SHA-256 of all 6 files pinned in the test — **unchanged**.
- Serialization: model+flags recorded and round-tripped; legacy dicts
  (no key) derive the name.
- GUI test (`@pytest.mark.gui`): control defaults, item labels, signal,
  description mentions k3, unknown model rejected.
Existing FIX_K3 coverage (test_calibration_engine.py: flags recorded, k3
zero) remains passing; no existing test was modified or weakened.

### 7. UQ dataset validation — `experiments/fixk3_engine_validation_2026/`

367 images run through the **real `CalibrationEngine`** (store=None —
nothing written to `results/`), with a spy on `cv2.calibrateCamera`
recording the flags the engine actually passes:

| run | spy flags | RMS | k3 | within tolerance |
|---|---|---|---|---|
| FULL_MODEL | 0 | 0.8315749390 px (= persisted) | +1.109710 | yes |
| FIX_K3 | **128 = cv2.CALIB_FIX_K3** | 0.8317079899 px | **exactly 0.0** | yes |

Tolerances (defined in validation.json): |ΔRMS| ≤ 1e-6 px vs experimental
baselines, |ΔK| ≤ 1e-3 px, |ΔD| ≤ 1e-6, per-image ≤ 1e-6 px; task's
"approximately 0.831708" checked at ≤ 1e-4 px (actual |Δ| = 1.0e-8 vs the
task value; 9.3e-8 vs the raw-cv2 experimental baseline — harmless
float-order difference between the engine's per-image RMS aggregation and
cv2's internal weighted RMS). Persisted `calibration.json`/`.npz`
SHA-256 **unchanged** before/after. Result: `validation.json`, all checks
PASS.

### 8. Protection requirements

Untouched: checkerboard detection, corner refinement, object-point
generation, calibration mathematics, reprojection calculations, stereo
geometry/engine, JSON/NPZ schemas (additive optional key only), existing
calibration results, historical experiment directories (both prior
experiment dirs hash-verified unchanged). No experimental artifacts
committed (`experiments/` is gitignored). Full suite + golden hash
verification: 184 passed.

## Files changed

Modified:
- `app/core/calibration_engine.py` — model constants/helpers; optional
  `distortion_model` field (dataclass + to_dict/from_dict); always-on
  summary line; result records derived model name.
- `app/widgets/camera_panel.py`, `app/widgets/upload_panel.py`,
  `app/widgets/existing_dataset_panel.py` — selector integration.
- `README.md` — pointer to CALIBRATION_MODELS.md in limitations section.
- `AGENTS.md` — living-document entry.

Added:
- `app/widgets/calibration_model.py` — CalibrationModelControl.
- `tests/test_calibration_model.py` — 12 regression tests.
- `CALIBRATION_MODELS.md` — model documentation.
- `FIXK3_IMPLEMENTATION_REPORT.md` — this report.
- `experiments/fixk3_engine_validation_2026/validate.py` +
  `validation.json` — engine validation (gitignored, not committed).

## Confirmation required by the task

**FIX_K3 was actually used by the calibration engine, not merely selected
in the UI.** Proof: the spy around `cv2.calibrateCamera` recorded
`flags=128` (= `cv2.CALIB_FIX_K3` in OpenCV 5.1.0) on the engine's actual
call; the returned result carries `flags=128`,
`distortion_model="FIX_K3"`, and k3 exactly 0.0; RMS matches the
experimental FIX_K3 baseline within 1e-7 px. The FULL_MODEL run passed
flags=0 and reproduced the persisted calibration exactly, confirming the
default path is unchanged.

Not done (per constraints): no commit, no merge, no release.