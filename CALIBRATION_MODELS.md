# Calibration distortion models: FULL_MODEL vs FIX_K3

The application supports two named monocular calibration models. Select them
in the **"Model:"** control next to the square-size control in the camera,
upload and existing-dataset panels.

| model | OpenCV flags | what it estimates | when to use |
|---|---|---|---|
| **Full distortion model** (`FULL_MODEL`, default) | `0` | k1, k2, p1, p2, k3 (all five) | historical behaviour; boards that fill the frame to the corners |
| **Fix k3** (`FIX_K3`) | `cv2.CALIB_FIX_K3` | k1, k2, p1, p2 (k3 held at exactly 0) | boards that stay away from the image corners — recommended for the UQ St Lucia 367-image validation dataset |

FIX_K3 fixes the third radial distortion coefficient (k3) to zero. It does
**not** add any other calibration flags — the engine passes exactly
`cv2.CALIB_FIX_K3` and nothing else.

> Note: the numeric value of `cv2.CALIB_FIX_K3` is OpenCV-version dependent
> (128 in the pinned OpenCV 5.1.0, 32 in OpenCV 4.x). All code and tests use
> the symbol, never a hardcoded number.

## Why FIX_K3 is recommended (evidence)

From the 2026 calibration experiments on the 367-image UQ St Lucia dataset
(1024x768, 8x5 inner corners, 100 x 99.5 mm pitch):

- **Fit-equivalent**: RMS 0.831708 px (FIX_K3) vs 0.831575 px (full) — a
  1.3e-4 px difference; held-out validation (5x 80/20 splits) differs by at
  most 0.0005 px per split.
- **The full model's k3 is degenerate on this dataset**: bootstrap
  corr(k2, k3) = -0.9835, k3 std 0.655 vs FIX_K3 k2 std 0.045 (14.7x
  stability ratio). Root cause: corr(r^4, r^6) = 0.966 over the sampled
  radii — the board never reaches the frame corners (outer 36% of the image
  radius annulus is unsampled), so k2 and k3 cannot be separated.
- **The official UQ reference calibration does not estimate k3 either**
  (`Calib_Results_left.m`: `est_dist = [1,1,1,1,0]`), and its k1/k2 are
  closer to the FIX_K3 solution (same k2 sign).
- **Physical accuracy is unverified for both models** until the board is
  physically re-measured; RMS equivalence says nothing about absolute scale.
  The degeneracy verdict is dataset-specific — a dataset that reaches the
  frame corners could separate k2/k3 again.

Full evidence: `experiments/full_vs_fix_k3_2026/comparison_report.md` and
`experiments/uq_final_validation_2026/comparison_report.md` (both
gitignored, not shipped).

## Where the choice lives

- Core: `app/core/calibration_engine.py` — `CALIB_MODEL_FULL` /
  `CALIB_MODEL_FIX_K3`, `calibration_model_flags(model)`,
  `distortion_model_name(flags)`. The engine itself keeps a plain
  `flags: int` (default 0 = unchanged historical behaviour); panels map the
  selector to flags via `calibration_model_flags`.
- UI: `app/widgets/calibration_model.py` — `CalibrationModelControl`
  (default: full model; one-line description of each model).
- Result reporting: `CalibrationResult.distortion_model` (name) + `flags`
  are recorded in `calibration.json` and shown in the result summary
  ("Distortion model: FIX_K3 (OpenCV flags: 128)"). The NPZ schema is
  unchanged.

## Backward compatibility

- Default remains `FULL_MODEL` (flags=0) — nothing changes for existing
  users or cameras unless the selector is moved.
- `distortion_model` is an **additive, optional** JSON field: results saved
  before this feature load unchanged and get their model name derived from
  the recorded `flags` (flags without the CALIB_FIX_K3 bit -> FULL_MODEL).
- Golden fixtures and all existing calibration results are untouched
  (hash-pinned by `tests/test_calibration_model.py`).

## Verification

- `tests/test_calibration_model.py` — flags exactness (0 vs
  `cv2.CALIB_FIX_K3`, no extra bits), k3 == 0 under FIX_K3, full-model
  determinism, both models completing calibration, serialization
  compatibility, golden-fixture hash pins.
- `experiments/fixk3_engine_validation_2026/validation.json` — the 367-image
  UQ dataset run through the real `CalibrationEngine` with a spy on
  `cv2.calibrateCamera`: the engine passed flags=0 (FULL) and
  flags=cv2.CALIB_FIX_K3 (FIX_K3); FIX_K3 RMS 0.8317080 px, k3 exactly 0;
  persisted files unchanged (store=None).