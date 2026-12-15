from __future__ import annotations

import numpy as np
import pytest

from app.core.calibration_engine import CalibrationEngine
from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.synthetic import render_checkerboard_image
from tests.conftest import make_K, project_board


def build_detected(dataset_images, pattern):
    ds = Dataset("t", pattern)
    for img in dataset_images:
        rec = ds.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    return ds


def test_calibration_runs_on_synthetic_boards(board_images, pattern):
    ds = build_detected(board_images, pattern)
    engine = CalibrationEngine()
    result = engine.calibrate(ds.detected_records(), pattern, "TESTCAM")
    assert result.image_count == len(board_images)
    assert result.rms >= 0.0
    assert result.K.shape == (3, 3)
    assert result.D.shape[0] >= 1
    assert len(result.per_image) == len(board_images)
    assert all(p.error >= 0 for p in result.per_image)


def test_calibration_recovers_ground_truth_intrinsics(pattern):
    import cv2
    rng = np.random.default_rng(42)
    K_true = make_K(900.0, 640.0, 480.0)
    size = (1280, 960)
    images = []
    for i in range(12):
        rvec = np.array([rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(-0.15, 0.15)])
        R = cv2.Rodrigues(rvec)[0]
        t = np.array([rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), rng.uniform(0.45, 0.65)])
        images.append(project_board(K_true, R, t, size))
    ds = build_detected(images, pattern)
    detected = ds.detected_records()
    assert len(detected) >= 8, "synthetic projections should be detectable"

    engine = CalibrationEngine()
    result = engine.calibrate(detected, pattern, "GT_CAM")
    fx_err = abs(result.K[0, 0] - K_true[0, 0]) / K_true[0, 0]
    fy_err = abs(result.K[1, 1] - K_true[1, 1]) / K_true[1, 1]
    cx_err = abs(result.K[0, 2] - K_true[0, 2]) / K_true[0, 2]
    cy_err = abs(result.K[1, 2] - K_true[1, 2]) / K_true[1, 2]
    assert fx_err < 0.05, f"fx error too large: {fx_err:.3%}"
    assert fy_err < 0.05, f"fy error too large: {fy_err:.3%}"
    assert cx_err < 0.05, f"cx error too large: {cx_err:.3%}"
    assert cy_err < 0.05, f"cy error too large: {cy_err:.3%}"
    assert result.rms < 1.0


def test_calibration_rejects_mixed_resolutions(pattern):
    ds = Dataset("t", pattern)
    for i in range(3):
        img = render_checkerboard_image(square_px=30, seed=20 + i, canvas=(1280, 960))
        rec = ds.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    for i in range(3):
        img = render_checkerboard_image(square_px=15, seed=30 + i, canvas=(640, 480))
        rec = ds.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    engine = CalibrationEngine()
    with pytest.raises(ValueError, match="resolution"):
        engine.calibrate(ds.detected_records(), pattern, "MIXED")


def test_calibration_requires_min_images(pattern):
    ds = Dataset("t", pattern)
    engine = CalibrationEngine()
    with pytest.raises(ValueError):
        engine.calibrate(ds.detected_records(), pattern, "EMPTY")


def test_extrinsics_summary(board_images, pattern):
    ds = build_detected(board_images, pattern)
    engine = CalibrationEngine()
    result = engine.calibrate(ds.detected_records(), pattern, "TESTCAM")
    rows = engine.extrinsics_summary(result)
    assert len(rows) == len(board_images)
    for row in rows:
        assert "tx" in row and "yaw_deg" in row and "reprojection_error_px" in row


def test_result_roundtrip_dict(board_images, pattern):
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine()
    result = engine.calibrate(ds.detected_records(), pattern, "ROUNDTRIP")
    data = result.to_dict()
    from app.core.calibration_engine import CalibrationResult
    loaded = CalibrationResult.from_dict(data)
    assert loaded.camera_name == "ROUNDTRIP"
    assert np.allclose(loaded.K, result.K)
    assert np.allclose(loaded.D, result.D)
    assert len(loaded.per_image) == len(result.per_image)
    assert abs(loaded.rms - result.rms) < 1e-9
    assert loaded.square_size == result.square_size
    assert loaded.square_unit == result.square_unit


def test_engine_square_size_populates_result(board_images, pattern):
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=30.0, square_unit="mm")
    result = engine.calibrate(ds.detected_records(), pattern, "SIZED")
    assert result.square_size == 30.0
    assert result.square_unit == "mm"
    assert result.board_size == (30.0 * (pattern.inner_cols + 1), 30.0 * (pattern.inner_rows + 1))


def test_engine_rectangular_square_height(board_images, pattern):
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=100.0, square_height=95.0, square_unit="mm")
    result = engine.calibrate(ds.detected_records(), pattern, "RECT")
    assert result.square_size == 100.0
    assert result.effective_square_height == 95.0
    # height dimension uses the 95mm square height
    assert result.board_size == (
        100.0 * (pattern.inner_cols + 1),
        95.0 * (pattern.inner_rows + 1),
    )
    text = "\n".join(result.summary_lines())
    assert "100 x 95 mm" in text


def test_rectangular_square_height_roundtrip(board_images, pattern):
    from app.core.calibration_engine import CalibrationResult
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=100.0, square_height=95.0)
    result = engine.calibrate(ds.detected_records(), pattern, "RECT_RT")
    loaded = CalibrationResult.from_dict(result.to_dict())
    assert loaded.square_size == 100.0
    assert loaded.square_height == 95.0
    assert loaded.board_size == result.board_size


def test_engine_redetects_records_with_stale_pattern(board_images, pattern):
    """Records whose detection metadata is stale are re-detected before use."""
    from app.core.dataset import redetect_for_pattern
    ds = build_detected(board_images[:5], pattern)
    records = ds.detected_records()
    assert len(records) == 5
    for rec in records:
        rec.detected_pattern = CheckerboardPattern(7, 6)
    assert redetect_for_pattern(records, pattern) == 5
    assert all(rec.is_detected for rec in records)
    result = CalibrationEngine(square_size=25.0).calibrate(records, pattern, "STALE")
    assert result.image_count == 5


def test_calibrate_wrong_pattern_raises_clear_error(board_images, pattern):
    """A pattern not present in the images raises a clear ValueError instead of
    an OpenCV object-point/image-point count crash."""
    ds = build_detected(board_images[:5], pattern)
    other = CheckerboardPattern(9, 6)
    engine = CalibrationEngine(square_size=25.0)
    with pytest.raises(ValueError, match="at least 3"):
        engine.calibrate(ds.detected_records(), other, "MISMATCH")


def test_engine_progress_callback_reports_steps(board_images, pattern):
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=25.0)
    events = []
    engine.calibrate(
        ds.detected_records(), pattern, "PROG",
        progress=lambda i, t, label: events.append((i, t, label)),
    )
    assert events, "progress callback should fire"
    assert events[0][0] == 0
    assert events[-1][0] == events[-1][1], "should end at the full range"
    assert all(t == events[0][1] for _, t, _ in events)


def test_summary_lines_include_board_geometry(board_images, pattern):
    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=25.0)
    result = engine.calibrate(ds.detected_records(), pattern, "SUMMARY")
    text = "\n".join(result.summary_lines())
    assert "Square size: 25 mm" in text
    assert "Board size:" in text
    assert "squares" in text


def test_from_dict_defaults_square_size():
    from app.core.calibration_engine import CalibrationResult
    data = {
        "camera_name": "OLD",
        "resolution_key": "640x480",
        "pattern": "8x5",
        "pattern_cols": 8,
        "pattern_rows": 5,
        "image_size": [640, 480],
        "image_count": 3,
        "rms": 0.5,
        "K": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        "D": [0, 0, 0, 0, 0],
        "per_image": [],
        "undistortion_validation": [],
        "timestamp": "2024-01-01T00:00:00",
        "coverage": [],
    }
    result = CalibrationResult.from_dict(data)
    assert result.square_size == 1.0
    assert result.square_unit == "mm"


def test_result_records_flags_stats_and_diagnostics(board_images, pattern, tmp_path):
    import cv2
    from app.core.calibration_engine import CalibrationResult
    from app.core.storage import CalibrationStore

    ds = build_detected(board_images[:5], pattern)
    engine = CalibrationEngine(square_size=25.0, flags=cv2.CALIB_FIX_K3)
    store = CalibrationStore(tmp_path / "store")
    result = engine.calibrate(ds.detected_records(), pattern, "META", store=store)

    assert result.flags == cv2.CALIB_FIX_K3
    assert result.opencv_version == cv2.__version__
    assert float(np.ravel(result.D)[4]) == 0.0, "CALIB_FIX_K3 must fix k3 at zero"
    assert result.error_stats["mean"] >= 0.0
    assert result.error_stats["count_gt_2px"] >= 0
    assert result.pose_diversity["rot_deg_max"] >= 0.0
    assert 0.0 <= result.undistortion_crop_fraction < 1.0
    reproj = sorted((store.root / "META" / "1280x960" / "detected").glob("*_reproj.jpg"))
    assert len(reproj) == 5

    loaded = CalibrationResult.from_dict(result.to_dict())
    assert loaded.flags == result.flags
    assert loaded.error_stats == result.error_stats
    assert loaded.pose_diversity == result.pose_diversity
    assert loaded.undistortion_crop_fraction == result.undistortion_crop_fraction


def test_summary_lines_include_validation_diagnostics(board_images, pattern):
    ds = build_detected(board_images[:4], pattern)
    engine = CalibrationEngine(square_size=25.0)
    result = engine.calibrate(ds.detected_records(), pattern, "SUMM")
    text = "\n".join(result.summary_lines())
    assert "Per-image error:" in text
    assert "Pose diversity:" in text
    assert "OpenCV:" in text


def test_from_dict_tolerates_missing_new_fields():
    from app.core.calibration_engine import CalibrationResult
    data = {
        "camera_name": "OLD",
        "resolution_key": "640x480",
        "pattern": "8x5",
        "pattern_cols": 8,
        "pattern_rows": 5,
        "image_size": [640, 480],
        "image_count": 3,
        "rms": 0.5,
        "K": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        "D": [0, 0, 0, 0, 0],
        "per_image": [],
        "undistortion_validation": [],
        "coverage": [],
    }
    result = CalibrationResult.from_dict(data)
    assert result.flags == 0
    assert result.opencv_version == ""
    assert result.error_stats == {}
    assert result.pose_diversity == {}
    assert result.undistortion_crop_fraction == -1.0
