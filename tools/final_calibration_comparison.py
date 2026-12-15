#!/usr/bin/env python3
"""Final A/B/C calibration comparison on the cached 367 detections.

Reads the detection cache and the saved calibration (read-only); writes NEW
artifacts only: experiments/final_comparison_report.json and
experiments/overlays/high_error_C_1024x768.png.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.checkerboard import CheckerboardPattern, object_points

CACHE = ROOT / "experiments/cache_1024x768_images.npz"
SAVED = ROOT / "results/UPLOADED/1024x768/calibration.json"
DATASET = ROOT / "results/UPLOADED/1024x768/images"
REPORT = ROOT / "experiments/final_comparison_report.json"
SHEET = ROOT / "experiments/overlays/high_error_C_1024x768.png"
SB = "findChessboardCornersSB"
PN = ["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2", "k3"]
OFFICIAL = [1258.5102, 1259.6726, 537.9831, 380.4177,
            -0.323503, 0.179713, -0.000167, -0.000626, 0.0]


def load_cache():
    with np.load(str(CACHE), allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def pts_for(cache, i, order):
    p = cache["corners_app"][i]
    return p[::-1] if order == "canonical" and cache["strategies"][i] == SB else p


def calibrate(cache, pattern, w, h, flags, order, size):
    idx = [i for i in range(len(cache["names"])) if cache["ok_app"][i]]
    obj = object_points(pattern, w, h)
    ip = [pts_for(cache, i, order).reshape(-1, 1, 2).astype(np.float64) for i in idx]
    rms, K, D, rvecs, tvecs = cv2.calibrateCamera(
        [obj] * len(idx), ip, size, None, None, flags=flags)
    errors = np.zeros(len(idx))
    for j, (rv, tv) in enumerate(zip(rvecs, tvecs)):
        pr, _ = cv2.projectPoints(obj, rv, tv, K, D)
        errors[j] = cv2.norm(ip[j], pr.astype(np.float64), cv2.NORM_L2) / np.sqrt(len(pr))
    return dict(idx=idx, rms=float(rms), K=K, D=np.ravel(D).astype(float),
                rvecs=rvecs, tvecs=tvecs, errors=errors, obj=obj,
                w=w, h=h, flags=flags, order=order)


def params(res):
    K, D = res["K"], res["D"]
    out = dict(zip(PN, [K[0, 0], K[1, 1], K[0, 2], K[1, 2],
                        D[0], D[1], D[2], D[3], D[4]]))
    out["rms"] = res["rms"]
    return out


def bootstrap(cache, pattern, w, h, flags, size, n=30, seed=0):
    idx = [i for i in range(len(cache["names"])) if cache["ok_app"][i]]
    obj = object_points(pattern, w, h)
    pts = np.stack([pts_for(cache, i, "as_is") for i in idx]).astype(np.float64)
    rng = np.random.default_rng(seed)
    S = []
    for _ in range(n):
        sel = rng.integers(0, len(idx), len(idx))
        _, K, D, _, _ = cv2.calibrateCamera(
            [obj] * len(sel), [pts[s].reshape(-1, 1, 2) for s in sel],
            size, None, None, flags=flags)
        d = np.ravel(D)
        S.append([K[0, 0], K[1, 1], K[0, 2], K[1, 2],
                  d[0], d[1], d[2], d[3], d[4]])
    return np.array(S)


def sanitize(a, nd=6):
    a = np.atleast_2d(np.asarray(a, float))
    return [[None if not np.isfinite(v) else round(float(v), nd) for v in row]
            for row in a]


def radial_corr(cache, K):
    cx, cy = float(K[0, 2]), float(K[1, 2])
    r2 = []
    for i in range(len(cache["names"])):
        if cache["ok_app"][i]:
            p = cache["corners_app"][i].astype(np.float64)
            r2.append((p[:, 0] - cx) ** 2 + (p[:, 1] - cy) ** 2)
    r = np.sqrt(np.concatenate(r2))
    return dict(n=int(len(r)), r_min=round(float(r.min()), 1),
                r_max=round(float(r.max()), 1),
                r_p95=round(float(np.percentile(r, 95)), 1),
                corr_r4_r6=round(float(np.corrcoef(r ** 4, r ** 6)[0, 1]), 5))


def pose_audit(rvecs, tvecs, w, h):
    rv = np.asarray(rvecs, float).reshape(-1, 3)
    tv = np.asarray(tvecs, float).reshape(-1, 3)
    nm = np.linalg.norm(rv, axis=1)
    rot = np.degrees(nm)
    ax = rv / np.where(nm[:, None] == 0, 1.0, nm[:, None])
    tilt, yaw = [], []
    for j in range(len(rv)):
        R, _ = cv2.Rodrigues(rv[j])
        tilt.append(np.degrees(np.arccos(np.clip(abs(R[2, 2]), -1, 1))))
        yaw.append(np.degrees(np.arctan2(R[1, 0], R[0, 0])))

    def q(a):
        return [round(float(np.min(a)), 2), round(float(np.mean(a)), 2),
                round(float(np.max(a)), 2)]

    return dict(rot_min_mean_max=q(rot),
                axis_z_mean=round(float(ax[:, 2].mean()), 3),
                axis_z_std=round(float(ax[:, 2].std()), 3),
                tilt_min_mean_max=q(tilt),
                yaw_min_mean_max=q(yaw),
                tz_min=round(float(tv[:, 2].min()), 1),
                tz_max=round(float(tv[:, 2].max()), 1),
                frac_rot_gt_150=round(float((rot > 150).mean()), 3))


def contact_sheet(cache, res, path):
    errors, idx = res["errors"], res["idx"]
    hi = [j for j in np.argsort(errors)[::-1] if errors[j] > 2.0]
    cells = []
    for j in hi:
        name = str(cache["names"][idx[j]])
        img = cv2.imread(str(DATASET / name))
        if img is None:
            continue
        pr, _ = cv2.projectPoints(res["obj"], res["rvecs"][j], res["tvecs"][j],
                                  res["K"], res["D"])
        det = pts_for(cache, idx[j], res["order"]).reshape(-1, 2)
        rep = pr.reshape(-1, 2)
        out = img.copy()
        for p in det:
            cv2.circle(out, tuple(int(round(v)) for v in p), 3, (0, 200, 0), -1)
        for p in rep:
            cv2.drawMarker(out, tuple(int(round(v)) for v in p), (0, 0, 255),
                           cv2.MARKER_CROSS, 9, 1)
        for a, b in zip(det, rep):
            cv2.line(out, tuple(int(round(v)) for v in a),
                     tuple(int(round(v)) for v in b), (0, 220, 220), 1)
        cv2.putText(out, f"{name}  err={errors[j]:.3f}px", (8, 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        cells.append(cv2.resize(out, (480, 360)))
    while len(cells) % 3:
        cells.append(np.zeros_like(cells[0]))
    cv2.imwrite(str(path), np.vstack([np.hstack(cells[r:r + 3])
                                      for r in range(0, len(cells), 3)]))
    return [(str(cache["names"][idx[j]]), round(float(errors[j]), 4)) for j in hi]


def main():
    cache = load_cache()
    saved = json.loads(SAVED.read_text())
    pattern = CheckerboardPattern(8, 5)
    probe = cv2.imread(str(DATASET / str(cache["names"][0])))
    size = (int(probe.shape[1]), int(probe.shape[0]))
    fix_k3 = cv2.CALIB_FIX_K3
    Dsaved = np.array(saved["D"]).ravel()

    print("=" * 96)
    print("TASK 1 - saved run metadata")
    used_fix = bool(Dsaved[4] == 0.0 and saved.get("flags") == fix_k3)
    print(f"  flags={saved.get('flags')} (CALIB_FIX_K3={fix_k3}) k3={Dsaved[4]!r} "
          f"square={saved.get('square_size')}x{saved.get('square_height')} "
          f"rms={saved['rms']:.6f} opencv={saved.get('opencv_version')}")
    print(f"  => used CALIB_FIX_K3: {used_fix}")

    cfgs = {
        "A": (100.0, 95.0, fix_k3, "as_is", "100x95, k3 FIXED"),
        "B": (100.0, 99.5, fix_k3, "as_is", "100x99.5, k3 FIXED"),
        "C": (100.0, 99.5, 0, "as_is", "100x99.5, FULL model"),
        "C_canon": (100.0, 99.5, 0, "canonical", "100x99.5, FULL, canonical order"),
    }
    res = {}
    for name, (w, h, fl, order, label) in cfgs.items():
        t0 = time.time()
        res[name] = calibrate(cache, pattern, w, h, fl, order, size)
        res[name]["label"] = label
        print(f"  ran {name}: {label} ({time.time() - t0:.1f}s)")

    rc = res["C_canon"]
    dK = float(np.abs(rc["K"] - np.array(saved["K"])).max())
    dD = float(np.abs(rc["D"] - Dsaved).max())
    drms = abs(rc["rms"] - saved["rms"])
    print(f"  reproduce saved run: max|dK|={dK:.2e} max|dD|={dD:.2e} "
          f"|drms|={drms:.2e}")

    print("=" * 96)
    print("TASKS 3-5 - parameters (identical cached detections / object points)")
    print(f"{'cfg':<8}{'rms':>8} |{'fx':>9}{'fy':>9}{'cx':>8}{'cy':>8} |"
          f"{'k1':>8}{'k2':>8}{'p1':>9}{'p2':>9}{'k3':>8} | k3==0")
    print(f"{'OFFICIAL':<8}{'-':>8} |{OFFICIAL[0]:>9.2f}{OFFICIAL[1]:>9.2f}"
          f"{OFFICIAL[2]:>8.2f}{OFFICIAL[3]:>8.2f} |{OFFICIAL[4]:>8.4f}"
          f"{OFFICIAL[5]:>8.4f}{OFFICIAL[6]:>9.5f}{OFFICIAL[7]:>9.5f}"
          f"{OFFICIAL[8]:>8.4f} | fixed")
    for name in cfgs:
        p = params(res[name])
        print(f"{name:<8}{p['rms']:>8.5f} |{p['fx']:>9.3f}{p['fy']:>9.3f}"
              f"{p['cx']:>8.3f}{p['cy']:>8.3f} |{p['k1']:>8.5f}{p['k2']:>8.5f}"
              f"{p['p1']:>9.6f}{p['p2']:>9.6f}{p['k3']:>8.5f} | {p['k3'] == 0.0}")

    print("=" * 96)
    print("TASK 6 - stability (bootstrap 30x, as-is order)")
    stab = {}
    for name in ("B", "C"):
        w, h, fl = cfgs[name][0], cfgs[name][1], cfgs[name][2]
        S = bootstrap(cache, pattern, w, h, fl, size)
        sd = S.std(axis=0, ddof=1)
        corr = np.corrcoef(S.T)
        rho = float(corr[5, 8]) if np.isfinite(corr[5, 8]) else None
        stab[name] = dict(std=dict(zip(PN, [round(float(v), 6) for v in sd])),
                          corr=sanitize(corr), rho_k2_k3=rho)
        print(f"  {name}: std fx={sd[0]:.2f} fy={sd[1]:.2f} cx={sd[2]:.2f} "
              f"cy={sd[3]:.2f} | k1={sd[4]:.4f} k2={sd[5]:.4f} "
              f"k3={sd[8]:.4f} | rho(k2,k3)={rho}")
    rad = radial_corr(cache, res["C"]["K"])
    print(f"  radial basis corr(r^4,r^6)={rad['corr_r4_r6']} "
          f"r in [{rad['r_min']},{rad['r_max']}] px (p95 {rad['r_p95']})")

    print("=" * 96)
    print("TASK 7 - pose audit of the SAVED run (source of '168.1-180.7 deg')")
    pa = pose_audit([p["rvec"] for p in saved["per_image"]],
                    [p["tvec"] for p in saved["per_image"]], 100.0, 99.5)
    for k, v in pa.items():
        print(f"  {k}: {v}")

    print("=" * 96)
    print("TASK 8 - images with error > 2 px (config C; kept)")
    hi = contact_sheet(cache, res["C"], SHEET)
    saved_hi = sorted(((p["display_name"], round(p["error"], 4))
                       for p in saved["per_image"] if p["error"] > 2.0),
                      key=lambda t: -t[1])
    match = ([n for n, _ in hi] == [n for n, _ in saved_hi]) and \
        all(abs(a - b) < 1e-3 for (_, a), (_, b) in zip(hi, saved_hi))
    for n, e in hi:
        print(f"  {n}: {e:.4f} px")
    print(f"  cross-check vs saved run: match={match} sheet={SHEET.name}")

    report = dict(
        generated=time.strftime("%Y-%m-%dT%H:%M:%S"),
        opencv_version=cv2.__version__,
        task1=dict(flags=saved.get("flags"), k3=float(Dsaved[4]),
                   used_calib_fix_k3=used_fix,
                   square=[saved.get("square_size"), saved.get("square_height")],
                   rms=saved["rms"], opencv_version=saved.get("opencv_version")),
        reproduction=dict(max_abs_dK=dK, max_abs_dD=dD, max_abs_drms=drms),
        official_reference=dict(zip(PN, OFFICIAL)),
        configs={n: dict(label=res[n]["label"], params=params(res[n]),
                         k3_exact_zero=bool(params(res[n])["k3"] == 0.0))
                 for n in cfgs},
        stability=stab, radial_basis=rad, pose_audit_saved_run=pa,
        high_error_images=[dict(name=n, error=e) for n, e in hi],
        high_error_matches_saved=bool(match),
        contact_sheet=str(SHEET),
    )
    REPORT.write_text(json.dumps(report, indent=2, default=str))
    print(f"\nReport: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())