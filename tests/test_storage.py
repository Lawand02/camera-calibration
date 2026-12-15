from __future__ import annotations

import json

import numpy as np

from app.core.calibration_engine import CalibrationResult
from app.core.storage import CalibrationStore


def make_result(rms: float) -> CalibrationResult:
    return CalibrationResult(
        camera_name="C", resolution_key="640x480", pattern_key="8x5",
        pattern_cols=8, pattern_rows=5, image_width=640, image_height=480,
        image_count=3, rms=rms, K=np.eye(3), D=np.zeros(5),
    )


def test_save_calibration_archives_previous(tmp_path):
    store = CalibrationStore(tmp_path / "store")
    directory = tmp_path / "store" / "C" / "640x480"
    json_path = directory / "calibration.json"

    store.save_calibration(make_result(0.5))
    assert json_path.exists()

    store.save_calibration(make_result(0.7))

    history = directory / "history"
    archived = sorted(history.glob("calibration_*.json"))
    assert len(archived) == 1, "previous calibration must be archived, not overwritten"
    assert json.loads(archived[0].read_text())["rms"] == 0.5
    assert json.loads(json_path.read_text())["rms"] == 0.7
    npz_archived = history / archived[0].name.replace(".json", ".npz")
    assert npz_archived.exists(), "previous NPZ must be archived too"


def test_save_calibration_sets_directory(tmp_path):
    store = CalibrationStore(tmp_path / "store")
    result = make_result(0.5)
    store.save_calibration(result)
    assert result.directory == str(tmp_path / "store" / "C" / "640x480")


def test_save_reprojection_writes_detected_image(tmp_path):
    import cv2
    store = CalibrationStore(tmp_path / "store")
    img = np.zeros((48, 64, 3), np.uint8)
    path = store.save_reprojection("C", "640x480", "img_0001", img)
    assert path.exists()
    assert path.name == "img_0001_reproj.jpg"
    assert cv2.imread(str(path)) is not None