# Roadmap

*Everything on this page is PLANNED. Nothing listed here (except where a
line explicitly says "exists today") is implemented in v1.0.0.*

## v1.0.0 — what exists today (baseline)

- Single-camera calibration: live capture, image upload, existing-dataset
  reload; FULL and FIX_K3 distortion models; persistence with history and
  atomic writes; reprojection/pose/coverage diagnostics.
- **Stereo (two-camera) calibration over file/record-based pairs**: pair
  management + validation; `cv2.stereoCalibrate`-based estimation of both
  cameras' intrinsics (optionally refined from mono results), relative
  pose **R, T**, **essential (E) and fundamental (F) matrices**, and
  rectification parameters (R1, R2, P1, P2, Q); saved/loaded with the
  individual camera parameters. Covered by unit tests (including synthetic
  baseline recovery).
- Packaging: Windows installer + onedir bundle, Linux DEB + bundle;
  release checksums/manifest; optional signing scripts.
- Test suite (184 tests), golden fixtures, regression baseline manifests,
  authored CI workflows (not yet executed — no remote at release time).

## Future: dual-camera & bispectral (RGB–LWIR) calibration

v1.0.0 establishes the foundation for extending the application to
dual-camera calibration. Planned capabilities:

1. **Synchronized acquisition from two cameras** (hardware-triggered or
   timestamp-aligned capture; today's stereo workflow is pair-based, not
   synchronized).
2. **Independent intrinsic calibration of each camera** in the
   synchronized pipeline (per-camera mono workflows exist today).
3. **Stereo checkerboard observation collection** with synchronized
   capture and shared board poses.
4. **Stereo calibration using corresponding observations** (exists for
   file-based pairs today; extends to the synchronized pipeline).
5. **Relative rotation and translation estimation** (exists in the stereo
   engine today).
6. **Essential and fundamental matrix estimation** (computed and persisted
   by the stereo engine today; dedicated estimation tooling and reports
   planned).
7. **Epipolar geometry validation** (planned tooling: epipolar line
   overlays, symmetric transfer error statistics).
8. **RGB–LWIR calibration for bispectral cameras** (e.g., visible +
   long-wave infrared pairs).
9. **Cross-spectral image alignment and overlay diagnostics.**
10. **Reprojection and stereo consistency reports** (per-pair residual
    breakdowns, rectification quality, disparity-range diagnostics).
11. **Persistence of both individual camera parameters and relative
    extrinsics** (stereo results already persist K1/D1/K2/D2 + R/T; the
    synchronized pipeline will extend this schema).

### Mathematical convention (fixed for the future system)

```
X_LWIR = R_rel · X_RGB + T_rel
```

A point expressed in the RGB (visible) camera frame maps to the LWIR
(infrared) camera frame via the relative rotation `R_rel` and translation
`T_rel`. The future system is intended to support **different sensor
resolutions** and **potentially different fields of view** between the two
spectral bands; all future stereo/LWIR schemas, diagnostics and reports
will use this convention consistently.

## Other planned improvements

- Progress dialog for stereo calibration (parity with the mono workflows;
  stereo currently runs synchronously).
- Additional physical-camera validation records (See3CAM_CU30, iGS612,
  AXIS Q8752-E, Linux V4L2 hardware — procedures and a recording template
  are provided in HARDWARE_VALIDATION.md; no hardware claims beyond
  recorded results).
- First CI execution once a GitHub remote exists; published artifacts with
  checksums.
- Optional artifact signing (scripts exist; keys are not distributed).
- Application screenshots in `docs/screenshots/`.
- Board-measurement helper workflow (guided caliper entry feeding the
  square-size control) — motivated by the finding that metric scale
  inherits the board-dimension assumption 1:1.

## Explicitly out of scope for v1.0.0

- Any change to calibration mathematics or the default distortion model
  (FULL remains the default; FIX_K3 is an explicit user choice).
- Dual-camera synchronized acquisition or LWIR support (roadmap above).
- Cloud/remote features, plugins, or scripting APIs.