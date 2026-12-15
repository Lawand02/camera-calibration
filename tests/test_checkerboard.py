from __future__ import annotations

import numpy as np
import pytest

from app.core.checkerboard import (
    CheckerboardPattern,
    corner_coverage,
    detect_corners,
    draw_corners,
    draw_reprojection,
    object_points,
)


def test_pattern_properties():
    pattern = CheckerboardPattern(8, 5)
    assert pattern.square_count == 40
    assert pattern.board_squares == (9, 6)
    assert pattern.key() == "8x5"


def test_board_size_uses_square_size():
    pattern = CheckerboardPattern(8, 5)
    assert pattern.board_size(25.0) == (225.0, 150.0)
    assert pattern.board_size(1.0) == (9.0, 6.0)
    assert pattern.board_size() == (9.0, 6.0)


def test_board_size_rectangular():
    pattern = CheckerboardPattern(8, 5)
    # width 100, height 95 -> 9 cols * 100 x 6 rows * 95
    assert pattern.board_size(100.0, 95.0) == (900.0, 570.0)
    # height None falls back to square
    assert pattern.board_size(100.0, None) == (900.0, 600.0)


def test_object_points_rectangular():
    pattern = CheckerboardPattern(8, 5)
    obj = object_points(pattern, 100.0, 95.0)
    assert obj.shape == (40, 3)
    # x spacing follows width, y spacing follows height
    xs = obj[:, 0]
    ys = obj[:, 1]
    assert np.allclose(np.unique(xs), np.arange(8) * 100.0)
    assert np.allclose(np.unique(ys), np.arange(5) * 95.0)
    assert np.allclose(obj[:, 2], 0.0)


def test_object_points_square_unchanged():
    pattern = CheckerboardPattern(8, 5)
    sq = object_points(pattern, 25.0)
    explicit = object_points(pattern, 25.0, 25.0)
    assert np.allclose(sq, explicit)


def test_pattern_rejects_tiny():
    with pytest.raises(ValueError):
        CheckerboardPattern(1, 5)


def test_object_points_shape(pattern):
    obj = object_points(pattern)
    assert obj.shape == (40, 3)
    assert np.allclose(obj[:, 2], 0.0)


def test_detect_on_synthetic_board(board_images, pattern):
    for img in board_images:
        result = detect_corners(img, pattern)
        assert result.success, "synthetic board should be detected"
        assert result.corners.shape == (40, 1, 2)


def test_detect_on_blank_image(pattern):
    blank = np.full((480, 640), 128, np.uint8)
    result = detect_corners(blank, pattern)
    assert not result.success


def test_detect_on_empty_image(pattern):
    result = detect_corners(np.zeros((0, 0), np.uint8), pattern)
    assert not result.success


def test_draw_corners_changes_image(board_images, pattern):
    result = detect_corners(board_images[0], pattern)
    overlay = draw_corners(board_images[0], result.corners, pattern)
    assert overlay.shape == board_images[0].shape
    assert not np.array_equal(overlay, board_images[0])


def test_corner_coverage_normalized(board_images, pattern):
    result = detect_corners(board_images[0], pattern)
    coverage = corner_coverage(result.corners, 1280, 960)
    assert coverage.shape == (40, 2)
    assert coverage.min() >= 0.0 and coverage.max() <= 1.0


def test_detect_corners_live_matches_full_resolution(board_images, pattern):
    from app.core.checkerboard import detect_corners, detect_corners_live

    img = board_images[0]
    full = detect_corners(img, pattern, refine=False)
    live = detect_corners_live(img, pattern)
    assert full.success and live.success
    assert live.corners.shape == full.corners.shape
    mean_diff = np.abs(live.corners.reshape(-1, 2) - full.corners.reshape(-1, 2)).mean()
    assert mean_diff < 5.0, f"live corners deviate {mean_diff:.2f}px from full-res"


def test_detect_corners_live_on_large_frame_is_fast():
    import time
    from app.core.checkerboard import CheckerboardPattern, detect_corners_live
    from app.core.synthetic import render_checkerboard_image

    big = render_checkerboard_image(inner_cols=10, inner_rows=7, square_px=85,
                                    seed=99, canvas=(2304, 1296))
    pat = CheckerboardPattern(10, 7)
    start = time.monotonic()
    result = detect_corners_live(big, pat)
    elapsed = time.monotonic() - start
    assert result.success
    assert elapsed < 0.25, f"live detection took {elapsed*1000:.0f}ms (should be ~20ms)"


def test_auto_detect_pattern_recovers_board(board_images):
    from app.core.checkerboard import auto_detect_pattern, CheckerboardPattern
    result = auto_detect_pattern(board_images[:5])
    assert result is not None
    assert isinstance(result, CheckerboardPattern)
    assert (result.inner_cols, result.inner_rows) == (8, 5)


def test_auto_detect_pattern_none_on_blank():
    from app.core.checkerboard import auto_detect_pattern
    blank = [np.full((480, 640, 3), 128, np.uint8) for _ in range(4)]
    assert auto_detect_pattern(blank) is None


def test_auto_detect_pattern_empty_input():
    from app.core.checkerboard import auto_detect_pattern
    assert auto_detect_pattern([]) is None


def test_detect_corners_canonical_order_matches_classic(board_images):
    """detect_corners must return corners in the canonical x-fastest ordering
    (the object_points convention) even on the findChessboardCornersSB path."""
    import cv2

    pattern = CheckerboardPattern(8, 5)
    img = board_images[0]
    res = detect_corners(img, pattern)
    assert res.success
    assert res.strategy == "findChessboardCornersSB", "test requires the SB path"
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    found, cl = cv2.findChessboardCorners(
        gray, (8, 5),
        flags=cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_FAST_CHECK,
    )
    assert found
    det = res.corners.reshape(-1, 2)
    cl = np.asarray(cl, np.float32).reshape(-1, 2)
    assert det.shape == cl.shape
    d = np.linalg.norm(det[:, None, :] - cl[None, :, :], axis=2)
    perm = d.argmin(axis=1)
    assert np.all(perm == np.arange(len(perm))), "ordering must match the classic canonical order"
    assert d.min(axis=1).max() < 2.0


def test_draw_reprojection_output():
    img = np.zeros((100, 100, 3), np.uint8)
    det = np.array([[10, 10], [20, 20]], np.float32)
    rep = np.array([[12, 10], [20, 23]], np.float32)
    out = draw_reprojection(img, det, rep)
    assert out.shape == img.shape
    assert not np.array_equal(out, img), "overlay should differ from the input"
