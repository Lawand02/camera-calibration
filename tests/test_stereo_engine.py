from __future__ import annotations

import numpy as np
import pytest

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.stereo_engine import StereoCalibrationEngine, StereoPairManager
from tests.conftest import make_K, project_board

import cv2


@pytest.fixture
def stereo_setup(pattern):
    """Two virtual cameras observing the same board with a known baseline."""
    rng = np.random.default_rng(7)
    K1 = make_K(800.0, 640.0, 480.0)
    K2 = make_K(810.0, 630.0, 490.0)
    size = (1280, 960)
    ds1, ds2 = Dataset("L", pattern), Dataset("R", pattern)
    mgr = StereoPairManager()
    baseline = np.array([0.12, 0.005, 0.0])
    for i in range(8):
        rvec = np.array([rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), rng.uniform(-0.05, 0.05)])
        R = cv2.Rodrigues(rvec)[0]
        t1 = np.array([0.0, 0.0, 0.55]) + rng.normal(0, 0.005, 3)
        t1[2] += rng.uniform(-0.05, 0.08)
        t2 = t1 + baseline
        img1 = project_board(K1, R, t1, size)
        img2 = project_board(K2, R, t2, size)
        rec1 = ds1.add_image(image=img1)
        rec2 = ds2.add_image(image=img2)
        rec1.load_image()
        rec2.load_image()
        rec1.detect(pattern)
        rec2.detect(pattern)
        if rec1.is_detected and rec2.is_detected:
            mgr.add_pair(rec1, rec2)
    return K1, K2, size, ds1, ds2, mgr, baseline


def test_pair_creation_and_identifiers(stereo_setup):
    K1, K2, size, ds1, ds2, mgr, baseline = stereo_setup
    assert len(mgr.pairs) >= 5
    for pair in mgr.pairs:
        assert pair.pair_id.startswith("pair_")
        assert "<->" in pair.identifier


def test_pair_validation_passes(stereo_setup, pattern):
    K1, K2, size, ds1, ds2, mgr, baseline = stereo_setup
    mgr.validate(pattern, left_size=size, right_size=size)
    assert len(mgr.valid_pairs()) == len(mgr.pairs)


def test_pair_validation_flags_missing_detection(pattern):
    ds1, ds2 = Dataset("L", pattern), Dataset("R", pattern)
    mgr = StereoPairManager()
    blank = np.full((480, 640), 128, np.uint8)
    img = np.full((480, 640), 200, np.uint8)
    from app.core.synthetic import render_checkerboard_image
    board = render_checkerboard_image(inner_cols=8, inner_rows=5, square_px=30, seed=31, canvas=(640, 480))
    r1 = ds1.add_image(image=board)
    r2 = ds2.add_image(image=blank)
    for r in (r1, r2):
        r.load_image()
        r.detect(pattern)
    mgr.add_pair(r1, r2)
    mgr.validate(pattern)
    assert mgr.pairs[0].status == "invalid"
    assert "not detected" in mgr.pairs[0].message


def test_pair_validation_flags_wrong_size(pattern):
    from app.core.synthetic import render_checkerboard_image
    ds1, ds2 = Dataset("L", pattern), Dataset("R", pattern)
    mgr = StereoPairManager()
    board_big = render_checkerboard_image(square_px=50, seed=32, canvas=(1280, 960))
    board_small = render_checkerboard_image(square_px=25, seed=33, canvas=(640, 480))
    r1 = ds1.add_image(image=board_big)
    r2 = ds2.add_image(image=board_small)
    for r in (r1, r2):
        r.load_image()
        r.detect(pattern)
    mgr.add_pair(r1, r2)
    mgr.validate(pattern, left_size=(1280, 960), right_size=(1280, 960))
    assert mgr.pairs[0].status == "invalid"
    assert "expected" in mgr.pairs[0].message


def test_auto_pair_by_order(pattern):
    from app.core.synthetic import render_checkerboard_image
    ds1, ds2 = Dataset("L", pattern), Dataset("R", pattern)
    mgr = StereoPairManager()
    for i in range(4):
        img = render_checkerboard_image(seed=40 + i)
        r1 = ds1.add_image(image=img)
        r2 = ds2.add_image(image=img.copy())
        for r in (r1, r2):
            r.load_image()
            r.detect(pattern)
    count = mgr.auto_pair(ds1, ds2)
    assert count == 4
    assert len(mgr.pairs) == 4


def test_stereo_calibration_recovers_baseline(stereo_setup, pattern):
    K1, K2, size, ds1, ds2, mgr, baseline = stereo_setup
    mgr.validate(pattern, left_size=size, right_size=size)
    engine = StereoCalibrationEngine(square_size=0.025)
    result = engine.run(
        mgr.valid_pairs(), pattern, size, size,
        left_camera="L", right_camera="R",
        K1=K1, D1=np.zeros(5), K2=K2, D2=np.zeros(5),
    )
    assert result.rms >= 0
    T = result.T.ravel()
    Tn = np.linalg.norm(T)
    assert Tn > 0
    direction = T / Tn
    expected_dir = baseline / np.linalg.norm(baseline)
    cosine = float(np.dot(direction, expected_dir))
    assert abs(cosine) > 0.95, f"baseline direction mismatch: cosine={cosine:.3f}"
    scale = Tn / np.linalg.norm(baseline)
    assert abs(scale - 1.0) < 0.35, f"baseline magnitude off by factor {scale:.2f}"


def test_stereo_result_save_load(tmp_path, stereo_setup, pattern):
    K1, K2, size, ds1, ds2, mgr, baseline = stereo_setup
    mgr.validate(pattern, left_size=size, right_size=size)
    engine = StereoCalibrationEngine(square_size=25.0, square_unit="mm")
    result = engine.run(mgr.valid_pairs(), pattern, size, size)
    assert result.square_size == 25.0
    assert result.square_unit == "mm"
    path = result.save(tmp_path / "stereo.json")
    assert path.exists()
    assert (tmp_path / "stereo.npz").exists()
    loaded = type(result).load(path)
    assert np.allclose(loaded.R, result.R)
    assert np.allclose(loaded.T, result.T)
    assert abs(loaded.rms - result.rms) < 1e-9
    assert loaded.square_size == 25.0
    assert loaded.square_unit == "mm"


def test_stereo_result_defaults_square_size():
    from app.core.stereo_engine import StereoCalibrationResult
    result = StereoCalibrationResult(
        left_camera="L", right_camera="R", pattern_key="8x5",
        left_size=(640, 480), right_size=(640, 480), pair_count=3, rms=0.5,
        R=np.eye(3), T=np.zeros((3, 1)), E=np.zeros((3, 3)), F=np.zeros((3, 3)),
    )
    assert result.square_size == 1.0
    assert result.square_unit == "mm"
    data = result.to_dict()
    assert data["square_size"] == 1.0
    assert data["square_unit"] == "mm"
    loaded = StereoCalibrationResult.from_dict(data)
    assert loaded.square_size == 1.0
    assert loaded.square_unit == "mm"


def test_stereo_rectangular_square_height_roundtrip():
    from app.core.stereo_engine import StereoCalibrationResult
    result = StereoCalibrationResult(
        left_camera="L", right_camera="R", pattern_key="8x5",
        left_size=(640, 480), right_size=(640, 480), pair_count=3, rms=0.5,
        R=np.eye(3), T=np.zeros((3, 1)), E=np.zeros((3, 3)), F=np.zeros((3, 3)),
        square_size=100.0, square_height=95.0,
    )
    assert result.effective_square_height == 95.0
    data = result.to_dict()
    assert data["square_size"] == 100.0
    assert data["square_height"] == 95.0
    loaded = StereoCalibrationResult.from_dict(data)
    assert loaded.square_size == 100.0
    assert loaded.square_height == 95.0
    assert loaded.effective_square_height == 95.0


def test_stereo_engine_rectangular_uses_height(tmp_path, stereo_setup, pattern):
    K1, K2, size, ds1, ds2, mgr, baseline = stereo_setup
    mgr.validate(pattern, left_size=size, right_size=size)
    engine = StereoCalibrationEngine(square_size=100.0, square_height=95.0)
    result = engine.run(mgr.valid_pairs(), pattern, size, size)
    assert result.square_size == 100.0
    assert result.square_height == 95.0
    assert result.effective_square_height == 95.0


def test_stereo_requires_min_pairs(pattern):
    mgr = StereoPairManager()
    engine = StereoCalibrationEngine()
    with pytest.raises(ValueError):
        engine.run([], pattern, (640, 480), (640, 480))
