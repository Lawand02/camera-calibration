#!/usr/bin/env python3
"""Regenerate tests/baseline/real_results_manifest.json.

The manifest is an integrity baseline for the real calibration dataset.
Run this ONLY after an intentional recalibration; the regression test
tests/test_baseline_real_results.py fails whenever the dataset changes.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REAL = ROOT / "results/UPLOADED/1024x768"
MANIFEST = ROOT / "tests/baseline/real_results_manifest.json"


def main() -> int:
    jp, npz = REAL / "calibration.json", REAL / "calibration.npz"
    if not jp.exists():
        print(f"Not found: {jp}")
        return 1
    j = json.loads(jp.read_text())
    manifest = {
        "note": "Integrity baseline for the real 367-image calibration. Regenerate ONLY with tools/update_baseline_manifest.py after an intentional recalibration.",
        "files": {"calibration.json": str(jp.relative_to(ROOT)),
                  "calibration.npz": str(npz.relative_to(ROOT))},
        "sha256_json": hashlib.sha256(jp.read_bytes()).hexdigest(),
        "sha256_npz": hashlib.sha256(npz.read_bytes()).hexdigest() if npz.exists() else "",
        "rms": j["rms"], "K": j["K"], "D": j["D"],
        "image_count": j["image_count"], "per_image_count": len(j["per_image"]),
        "max_error": max(p["error"] for p in j["per_image"]),
        "first": {"record_id": j["per_image"][0]["record_id"],
                  "display_name": j["per_image"][0]["display_name"],
                  "error": j["per_image"][0]["error"]},
        "last": {"record_id": j["per_image"][-1]["record_id"],
                 "display_name": j["per_image"][-1]["display_name"],
                 "error": j["per_image"][-1]["error"]},
        "square": [j.get("square_size"), j.get("square_height")],
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2))
    print(f"Manifest regenerated: {MANIFEST}")
    print(f"  rms={j['rms']:.6f}  images={j['image_count']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())