from __future__ import annotations

import numpy as np
import pytest

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset, ImageStatus
from app.core.synthetic import render_checkerboard_image
from app.core.validation import validate_records


def build_dataset(pattern, images):
    ds = Dataset("t", pattern)
    for img in images:
        rec = ds.add_image(image=img)
        rec.load_image()
    return ds


def test_report_counts(board_images, pattern):
    ds = build_dataset(pattern, board_images)
    report = validate_records(ds, pattern)
    assert report.total_images == len(board_images)
    assert report.detected_count == len(board_images)
    assert report.failed_count == 0
    assert report.valid_for_calibration == len(board_images)
    assert len(report.resolution_groups) == 1


def test_report_flags_failed_detection(pattern):
    ds = build_dataset(pattern, [render_checkerboard_image(seed=10)])
    blank = np.full((960, 1280), 128, np.uint8)
    ds.add_image(image=blank)
    report = validate_records(ds, pattern)
    assert report.detected_count == 1
    assert report.failed_count == 1
    failed = report.failed_results
    assert len(failed) == 1
    assert failed[0].status == ImageStatus.FAILED_DETECTION


def test_report_separates_resolution_groups(pattern):
    ds = build_dataset(pattern, [
        render_checkerboard_image(square_px=50, seed=11, canvas=(1280, 960)),
        render_checkerboard_image(square_px=50, seed=12, canvas=(1280, 960)),
        render_checkerboard_image(square_px=25, seed=13, canvas=(640, 480)),
    ])
    report = validate_records(ds, pattern)
    assert len(report.resolution_groups) == 2
    sizes = {(g.width, g.height) for g in report.resolution_groups}
    assert sizes == {(1280, 960), (640, 480)}
    for group in report.resolution_groups:
        assert group.valid_for_calibration >= 1


def test_report_detects_duplicates(pattern):
    img = render_checkerboard_image(seed=14)
    ds = build_dataset(pattern, [img, img.copy(), render_checkerboard_image(seed=15)])
    report = validate_records(ds, pattern)
    assert report.duplicate_count + report.near_duplicate_count >= 1
    assert report.valid_for_calibration == 2


def test_report_serializable(board_images, pattern):
    ds = build_dataset(pattern, board_images[:3])
    report = validate_records(ds, pattern)
    data = report.to_dict()
    assert data["total_images"] == 3
    assert len(data["results"]) == 3


def test_corner_count_mismatch_reported(pattern):
    ds = Dataset("t", pattern)
    img = render_checkerboard_image(inner_cols=8, inner_rows=5, seed=16)
    rec = ds.add_image(image=img)
    rec.load_image()
    rec.detect(CheckerboardPattern(8, 5))
    assert rec.is_detected
    report = validate_records(ds, pattern)
    assert report.detected_count == 1


def test_redetects_when_pattern_changes(pattern, board_images):
    """A record detected (and failed) under one pattern must be re-detected
    when validated under a different pattern."""
    from app.core.checkerboard import CheckerboardPattern
    ds = Dataset("t", pattern)
    rec = ds.add_image(image=board_images[0])
    rec.load_image()

    wrong = CheckerboardPattern(6, 9)
    rec.detect(wrong)
    assert not rec.is_detected
    assert rec.detected_pattern == wrong

    report = validate_records(ds, pattern)
    assert rec.is_detected, "should be re-detected under the correct pattern"
    assert rec.detected_pattern == pattern
    assert report.detected_count == 1
    assert report.valid_for_calibration == 1


def test_no_redundant_redetection_for_matching_pattern(pattern, board_images):
    ds = Dataset("t", pattern)
    rec = ds.add_image(image=board_images[0])
    rec.load_image()
    rec.detect(pattern)
    detected_obj = rec.detection
    validate_records(ds, pattern)
    assert rec.detection is detected_obj, "must not re-detect when pattern already matches"
