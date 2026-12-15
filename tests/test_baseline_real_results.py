"""Integrity baseline for the real 367-image calibration dataset.

Guards results/UPLOADED/1024x768/calibration.{json,npz} against any change
introduced by infrastructure/packaging work. Skipped when the dataset is not
present (e.g. fresh CI checkout). If the calibration was intentionally
redone, regenerate the manifest with tools/update_baseline_manifest.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from app.core.calibration_engine import CalibrationResult

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "tests/baseline/real_results_manifest.json"
REAL_DIR = ROOT / "results/UPLOADED/1024x768"

pytestmark = pytest.mark.skipif(
    not (REAL_DIR / "calibration.json").exists(),
    reason="real calibration dataset not present",
)

REGEN_HINT = (" changed since the baseline — if this was an intentional "
              "recalibration, run tools/update_baseline_manifest.py")


@pytest.fixture
def manifest():
    return json.loads(MANIFEST_PATH.read_text())


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_real_calibration_files_intact(manifest):
    jp = ROOT / manifest["files"]["calibration.json"]
    npz = ROOT / manifest["files"]["calibration.npz"]
    assert _sha256(jp) == manifest["sha256_json"], "calibration.json" + REGEN_HINT
    assert _sha256(npz) == manifest["sha256_npz"], "calibration.npz" + REGEN_HINT


def test_real_calibration_loads_with_expected_values(manifest):
    data = json.loads((ROOT / manifest["files"]["calibration.json"]).read_text())
    assert data["rms"] == manifest["rms"]
    assert np.array_equal(np.array(data["K"]), np.array(manifest["K"]))
    assert np.array_equal(np.array(data["D"]), np.array(manifest["D"]))
    assert data["image_count"] == manifest["image_count"]
    assert len(data["per_image"]) == manifest["per_image_count"]
    assert data["per_image"][0]["record_id"] == manifest["first"]["record_id"]
    assert data["per_image"][0]["display_name"] == manifest["first"]["display_name"]
    assert data["per_image"][0]["error"] == manifest["first"]["error"]
    assert data["per_image"][-1]["record_id"] == manifest["last"]["record_id"]
    assert data["per_image"][-1]["error"] == manifest["last"]["error"]
    result = CalibrationResult.from_dict(data)
    assert result.rms == manifest["rms"]


def test_real_npz_matches_json(manifest):
    jp = ROOT / manifest["files"]["calibration.json"]
    data = json.loads(jp.read_text())
    arrays = np.load(ROOT / manifest["files"]["calibration.npz"])
    assert np.array_equal(arrays["K"], np.array(manifest["K"]))
    assert np.array_equal(arrays["D"], np.array(manifest["D"]))
    assert np.array_equal(
        arrays["errors"], np.array([p["error"] for p in data["per_image"]]))