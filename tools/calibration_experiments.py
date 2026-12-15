#!/usr/bin/env python3
"""Reproducible monocular calibration experiments.

Compares calibration configurations using exactly the same selected images
and detected image points. Detection runs once and is cached under
``experiments/``; every configuration reuses the cached corners, so the only
differences between configurations are the explicitly changed parameters.

The calibration mathematics mirror ``CalibrationEngine.calibrate()``:
  - ``cv2.calibrateCamera(objpoints, imgpoints, image_size, None, None, flags)``
  - per-image error = ||corners - projectPoints(obj, rvec, tvec, K, D)|| / sqrt(N)
  - reported RMS = sqrt(mean(error^2))  (the engine's overall_rms)

Configurations:
  base      app points (mixed SB/classic order), 100x95 mm, full model
            [reproduces the saved calibration; Experiment C is identical]
  a         app points, 100x95 mm, k3 fixed (CALIB_FIX_K3)        [Experiment A]
  b         app points, 100x99.5 mm, k3 fixed (CALIB_FIX_K3)      [Experiment B]
  canon     canonicalized corner order, 100x95 mm, full model     [ordering diag]
  canon_k3  canonicalized corner order, 100x95 mm, k3 fixed       [order + model]
  sb_only   only SB-detected images, as-is order, 100x95 mm       [mixing diag]

Usage:
    python3 tools/calibration_experiments.py
    python3 tools/calibration_experiments.py --configs base,a,b
    python3 tools/calibration_experiments.py --force-detect --no-overlays
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.checkerboard import CheckerboardPattern, TERMINATION, object_points

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

# Official reference (Calib_Results_left.m, UQ St Lucia) — comparison only.
OFFICIAL = {
    "fx": 1258.5102, "fy": 1259.6726, "cx": 537.9831, "cy": 380.4177,
    "k1": -0.323503, "k2": 0.179713, "p1": -0.000167, "p2": -0.000626, "k3": 0.0,
}

SB_FLAGS = cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY
CLASSIC_FLAGS = (
    cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_FAST_CHECK
)
SB_STRATEGY = "findChessboardCornersSB"


def make_configs() -> Dict[str, dict]:
    fix_k3 = cv2.CALIB_FIX_K3
    return {
        "base": dict(label="BASE     app points (mixed order), 100x95 mm, full model",
                     w=100.0, h=95.0, flags=0, order="as_is"),
        "a": dict(label="A        app points, 100x95 mm, k3 FIXED (CALIB_FIX_K3)",
                  w=100.0, h=95.0, flags=fix_k3, order="as_is"),
        "b": dict(label="B        app points, 100x99.5 mm, k3 FIXED (CALIB_FIX_K3)",
                  w=100.0, h=99.5, flags=fix_k3, order="as_is"),
        "b_full": dict(label="B_FULL   app points, 100x99.5 mm, full model (isolate k3 effect)",
                       w=100.0, h=99.5, flags=0, order="as_is"),
        "canon": dict(label="CANON    canonicalized order, 100x95 mm, full model",
                      w=100.0, h=95.0, flags=0, order="canonical"),
        "canon_k3": dict(label="CANON_K3 canonicalized order, 100x95 mm, k3 FIXED",
                         w=100.0, h=95.0, flags=fix_k3, order="canonical"),
        "sb_only": dict(label="SB_ONLY  only SB-detected images, as-is, 100x95 mm",
                        w=100.0, h=95.0, flags=0, order="as_is", sb_only=True),
    }


def detect_phase(image_paths: List[Path], pattern: CheckerboardPattern,
                 cache_path: Path, force: bool = False) -> Dict:
    """Detect corners once and cache them.

    Mirrors ``app.core.checkerboard.detect_corners``: findChessboardCornersSB
    first, classic findChessboardCorners as fallback, then cornerSubPix.
    Also caches raw classic corners for the ordering audit.
    """
    if cache_path.exists() and not force:
        print(f"Loading detection cache: {cache_path}")
        with np.load(str(cache_path), allow_pickle=False) as z:
            return {key: z[key] for key in z.files}

    n = len(image_paths)
    k = pattern.square_count
    target = (pattern.inner_cols, pattern.inner_rows)
    corners_app = np.full((n, k, 2), np.nan, np.float32)
    ok_app = np.zeros(n, bool)
    strategies = np.array([""] * n, dtype="<U32")
    corners_classic = np.full((n, k, 2), np.nan, np.float32)
    ok_classic = np.zeros(n, bool)

    t0 = time.time()
    for i, path in enumerate(image_paths):
        img = cv2.imread(str(path))
        if img is None:
            strategies[i] = "unreadable"
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        f_sb, c_sb = cv2.findChessboardCornersSB(gray, target, flags=SB_FLAGS)
        f_cl, c_cl = cv2.findChessboardCorners(gray, target, flags=CLASSIC_FLAGS)
        if f_cl and c_cl is not None:
            ok_classic[i] = True
            corners_classic[i] = np.asarray(c_cl, np.float32).reshape(k, 2)
        if f_sb and c_sb is not None:
            corners, strategy = c_sb, SB_STRATEGY
        elif f_cl and c_cl is not None:
            corners, strategy = c_cl, "findChessboardCorners"
        else:
            strategies[i] = "failed"
            continue
        corners = np.asarray(corners, np.float32).reshape(-1, 1, 2)
        refined = cv2.cornerSubPix(gray, corners.copy(), (11, 11), (-1, -1), TERMINATION)
        if refined is not None:
            corners = refined
        corners_app[i] = corners.reshape(k, 2)
        ok_app[i] = True
        strategies[i] = strategy
        if (i + 1) % 50 == 0:
            print(f"  detected {i + 1}/{n} ({time.time() - t0:.0f}s)")

    cache = dict(
        names=np.array([p.name for p in image_paths], dtype="<U64"),
        ok_app=ok_app, corners_app=corners_app, strategies=strategies,
        ok_classic=ok_classic, corners_classic=corners_classic,
    )
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(str(cache_path), **cache)
    print(f"Cached {int(ok_app.sum())}/{n} detections in {time.time() - t0:.0f}s -> {cache_path}")
    return cache


def permutation_audit(cache: Dict) -> Dict:
    """For SB-detected images, check the corner ordering vs the classic detector.

    findChessboardCornersSB is known to return corners in an order that can
    differ from findChessboardCorners. object_points() uses the classic
    (x-fastest) order, so any SB/classic ordering difference is a
    correspondence inconsistency when both strategies feed one calibration.
    """
    n = len(cache["names"])
    k = cache["corners_app"].shape[1]
    ar = np.arange(k)
    counts = {"rot180": 0, "identity": 0, "other": 0, "unchecked": 0}
    others = []
    for i in range(n):
        if not cache["ok_app"][i]:
            continue
        if cache["strategies"][i] != SB_STRATEGY or not cache["ok_classic"][i]:
            counts["unchecked"] += 1
            continue
        sb = cache["corners_app"][i].astype(np.float64)
        cl = cache["corners_classic"][i].astype(np.float64)
        d = np.linalg.norm(sb[:, None, :] - cl[None, :, :], axis=2)
        perm = d.argmin(axis=1)
        if np.all(perm == ar[::-1]):
            counts["rot180"] += 1
        elif np.all(perm == ar):
            counts["identity"] += 1
        else:
            counts["other"] += 1
            if len(others) < 5:
                others.append({"image": str(cache["names"][i]), "perm_head": perm[:8].tolist()})
    return {"counts": counts, "examples_other": others}
def points_for(cache: Dict, i: int, order: str) -> np.ndarray:
    """Cached app-detected corners for image i, optionally order-canonicalized.

    The ordering audit verifies that SB detections are the exact reverse
    (rot180) of the classic ordering, so reversing them puts every image into
    the canonical x-fastest order used by object_points().
    """
    pts = cache["corners_app"][i]
    if order == "canonical" and cache["strategies"][i] == SB_STRATEGY:
        pts = pts[::-1]
    return pts


def _draw_contact_sheet(cfg_name, cfg, pattern, cache, dataset_dir, idx,
                        rvecs, tvecs, errors, K, D, order, draw_dir):
    """Contact sheet: worst-3 and best-3 error images with detected (green),
    reprojected (red) corners and yellow reprojection-error vectors."""
    order_idx = np.argsort(errors)
    picks = list(order_idx[-3:][::-1]) + list(order_idx[:3])
    obj = object_points(pattern, cfg["w"], cfg["h"])
    cells = []
    for pos in picks:
        i = idx[pos]
        img = cv2.imread(str(dataset_dir / str(cache["names"][i])))
        if img is None:
            continue
        projected, _ = cv2.projectPoints(obj, rvecs[pos], tvecs[pos], K, D)
        det = points_for(cache, i, order).reshape(-1, 2)
        rep = projected.reshape(-1, 2)
        out = img.copy()
        for p in det:
            cv2.circle(out, tuple(int(round(v)) for v in p), 3, (0, 200, 0), -1)
        for p in rep:
            cv2.drawMarker(out, tuple(int(round(v)) for v in p), (0, 0, 255),
                           cv2.MARKER_CROSS, 9, 1)
        for a, b in zip(det, rep):
            cv2.line(out, tuple(int(round(v)) for v in a), tuple(int(round(v)) for v in b),
                     (0, 220, 220), 1)
        cv2.putText(out, f"{cache['names'][i]}  err={errors[pos]:.3f}px", (8, 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        cells.append(cv2.resize(out, (480, 360)))
    if not cells:
        return None
    while len(cells) % 3:
        cells.append(np.zeros_like(cells[0]))
    sheet = np.vstack([np.hstack(cells[r:r + 3]) for r in range(0, len(cells), 3)])
    out_path = draw_dir / f"overlays_{cfg_name}.png"
    cv2.imwrite(str(out_path), sheet)
    return str(out_path)


def run_config(name, cfg, pattern, cache, image_size, dataset_dir, draw_dir=None):
    n = len(cache["names"])
    idx = [i for i in range(n) if cache["ok_app"][i]]
    if cfg.get("sb_only"):
        idx = [i for i in idx if cache["strategies"][i] == SB_STRATEGY]
    if len(idx) < 3:
        return {"name": name, "label": cfg["label"], "error": f"only {len(idx)} usable images"}

    objpoints, imgpoints = [], []
    for i in idx:
        objpoints.append(object_points(pattern, cfg["w"], cfg["h"]))
        imgpoints.append(points_for(cache, i, cfg["order"]).reshape(-1, 1, 2).astype(np.float64))

    t0 = time.time()
    rms_cv, K, D, rvecs, tvecs = cv2.calibrateCamera(
        objpoints, imgpoints, image_size, None, None, flags=cfg["flags"]
    )
    obj = object_points(pattern, cfg["w"], cfg["h"])
    errors = np.zeros(len(idx))
    for j, (rv, tv) in enumerate(zip(rvecs, tvecs)):
        pts = points_for(cache, idx[j], cfg["order"])
        projected, _ = cv2.projectPoints(obj, rv, tv, K, D)
        errors[j] = float(cv2.norm(pts.reshape(-1, 1, 2), projected, cv2.NORM_L2)
                          / np.sqrt(len(projected)))
    overall_rms = float(np.sqrt(np.mean(errors ** 2)))
    rvec_arr = np.array(rvecs, dtype=np.float64).reshape(-1, 3)
    tvec_arr = np.array(tvecs, dtype=np.float64).reshape(-1, 3)
    rot_mag = np.degrees(np.linalg.norm(rvec_arr, axis=1))
    tz = tvec_arr[:, 2]

    result = {
        "name": name,
        "label": cfg["label"],
        "n_images": len(idx),
        "rms": overall_rms,
        "rms_cv": float(rms_cv),
        "K": K.tolist(),
        "D": D.ravel().tolist(),
        "error_stats": {
            "mean": float(errors.mean()), "median": float(np.median(errors)),
            "std": float(errors.std()), "min": float(errors.min()),
            "max": float(errors.max()), "p95": float(np.percentile(errors, 95)),
            "count_gt_2px": int((errors > 2).sum()),
        },
        "pose": {
            "rot_deg_mean": float(rot_mag.mean()), "rot_deg_max": float(rot_mag.max()),
            "tz_min": float(tz.min()), "tz_max": float(tz.max()),
        },
        "seconds": round(time.time() - t0, 1),
        "worst_images": [
            {"name": str(cache["names"][idx[j]]), "error": float(errors[j])}
            for j in np.argsort(errors)[-5:][::-1]
        ],
    }
    if draw_dir is not None:
        sheet = _draw_contact_sheet(name, cfg, pattern, cache, dataset_dir, idx,
                                    rvecs, tvecs, errors, K, D, cfg["order"], draw_dir)
        if sheet:
            result["overlay_sheet"] = sheet
    return result


def coverage_grid(cache: Dict, image_size) -> Dict:
    W, H = image_size
    grid = np.zeros((3, 4), int)
    total = 0
    for i in range(len(cache["names"])):
        if not cache["ok_app"][i]:
            continue
        pts = cache["corners_app"][i].astype(np.float64) / np.array([W, H])
        gx = np.clip((pts[:, 0] * 4).astype(int), 0, 3)
        gy = np.clip((pts[:, 1] * 3).astype(int), 0, 2)
        for x, y in zip(gx, gy):
            grid[y, x] += 1
        total += len(pts)
    return {"grid_4x3": grid.tolist(), "total_corners": int(total)}


def _fmt_official_row():
    o = OFFICIAL
    return (f"{'OFFICIAL':<9} {'-':>4} {'-':>7} | {o['fx']:>8.2f} {o['fy']:>8.2f} "
            f"{o['cx']:>8.2f} {o['cy']:>8.2f} | {o['k1']:>8.4f} {o['k2']:>8.4f} "
            f"{o['p1']:>9.5f} {o['p2']:>9.5f} {o['k3']:>8.4f}")


def print_report(results, audit, strategies, coverage, image_size):
    print()
    print("=" * 108)
    print(f"DETECTION / ORDERING AUDIT   strategies={strategies}")
    print(f"  SB-vs-classic permutation: {audit['counts']}")
    for ex in audit["examples_other"]:
        print(f"    non-rot180 example: {ex}")
    print("=" * 108)
    header = (f"{'config':<9} {'n':>4} {'rms':>7} | {'fx':>8} {'fy':>8} {'cx':>8} {'cy':>8} "
              f"| {'k1':>8} {'k2':>8} {'p1':>9} {'p2':>9} {'k3':>8}")
    print(header)
    print("-" * 108)
    print(_fmt_official_row())
    for r in results:
        if "error" in r:
            print(f"{r['name']:<9} ERROR: {r['error']}")
            continue
        K = np.array(r["K"])
        D = np.array(r["D"]).ravel()
        print(f"{r['name']:<9} {r['n_images']:>4} {r['rms']:>7.4f} | "
              f"{K[0, 0]:>8.2f} {K[1, 1]:>8.2f} {K[0, 2]:>8.2f} {K[1, 2]:>8.2f} | "
              f"{D[0]:>8.4f} {D[1]:>8.4f} {D[2]:>9.5f} {D[3]:>9.5f} {D[4]:>8.4f}")
    print("-" * 108)
    print(f"{'config':<9} {'err mean':>9} {'median':>8} {'std':>7} {'min':>7} {'max':>7} {'p95':>7} {'>2px':>5}")
    for r in results:
        if "error" in r:
            continue
        s = r["error_stats"]
        print(f"{r['name']:<9} {s['mean']:>9.4f} {s['median']:>8.4f} {s['std']:>7.4f} "
              f"{s['min']:>7.4f} {s['max']:>7.4f} {s['p95']:>7.4f} {s['count_gt_2px']:>5}")
    print("-" * 108)
    print("Corner coverage grid (4 cols x 3 rows of the image, corner counts):")
    for row in coverage["grid_4x3"]:
        print("   ", " ".join(f"{v:>6}" for v in row))
    print(f"    total corners: {coverage['total_corners']}")
    print("=" * 108)


def main():
    ap = argparse.ArgumentParser(description="Reproducible calibration experiments")
    ap.add_argument("--dataset", default=str(ROOT / "results/UPLOADED/1024x768/images"))
    ap.add_argument("--pattern", default="8x5")
    ap.add_argument("--configs", default="base,a,b,canon,canon_k3,sb_only")
    ap.add_argument("--no-overlays", action="store_true")
    ap.add_argument("--force-detect", action="store_true")
    args = ap.parse_args()

    dataset = Path(args.dataset)
    image_paths = sorted(p for p in dataset.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
    if not image_paths:
        print(f"No images found in {dataset}")
        return 1
    cols, rows = (int(v) for v in args.pattern.lower().split("x"))
    pattern = CheckerboardPattern(cols, rows)
    probe = cv2.imread(str(image_paths[0]))
    image_size = (int(probe.shape[1]), int(probe.shape[0]))
    print(f"Dataset: {dataset}")
    print(f"  images={len(image_paths)}  pattern={pattern}  size={image_size[0]}x{image_size[1]}")

    exp_dir = ROOT / "experiments"
    exp_dir.mkdir(exist_ok=True)
    stem = f"{dataset.parent.name}_{dataset.name}"
    cache = detect_phase(image_paths, pattern, exp_dir / f"cache_{stem}.npz", force=args.force_detect)

    audit = permutation_audit(cache)
    strategies: Dict[str, int] = {}
    for s in cache["strategies"]:
        key = str(s) or "none"
        strategies[key] = strategies.get(key, 0) + 1
    coverage = coverage_grid(cache, image_size)

    configs = make_configs()
    draw_dir = None
    if not args.no_overlays:
        draw_dir = exp_dir / "overlays"
        draw_dir.mkdir(exist_ok=True)

    results = []
    for name in [c.strip() for c in args.configs.split(",") if c.strip()]:
        cfg = configs.get(name)
        if cfg is None:
            print(f"Unknown config: {name}")
            continue
        print(f"\nRunning '{name}': {cfg['label']} ...")
        r = run_config(name, cfg, pattern, cache, image_size, dataset, draw_dir)
        results.append(r)
        if "error" not in r:
            K = r["K"]
            print(f"  n={r['n_images']} rms={r['rms']:.4f} "
                  f"fx={K[0][0]:.2f} fy={K[1][1]:.2f} cx={K[0][2]:.2f} cy={K[1][2]:.2f} "
                  f"({r['seconds']}s)")

    print_report(results, audit, strategies, coverage, image_size)
    print("Note: Experiment C (full model, verified 100x95 mm dimensions) is identical to BASE.")

    report_path = exp_dir / f"report_{stem}.json"
    report_path.write_text(json.dumps({
        "dataset": str(dataset), "image_size": list(image_size), "pattern": str(pattern),
        "official_reference": OFFICIAL, "strategy_counts": strategies,
        "ordering_audit": audit, "coverage": coverage, "results": results,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "opencv_version": cv2.__version__,
    }, indent=2, default=str))
    print(f"Report saved: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())