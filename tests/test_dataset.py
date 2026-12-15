from __future__ import annotations

import numpy as np
import pytest

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset, ImageRecord, ImageStatus
from app.core.synthetic import render_checkerboard_image


def make_record(dataset, image=None, path=None):
    return dataset.add_image(path=path, image=image)


def test_dataset_add_and_remove(pattern):
    ds = Dataset("t", pattern)
    img = render_checkerboard_image(seed=1)
    rec = ds.add_image(image=img)
    assert len(ds) == 1
    assert ds.remove(rec.record_id)
    assert len(ds) == 0


def test_dataset_load_and_detect(board_images, pattern):
    ds = Dataset("t", pattern)
    for img in board_images[:5]:
        rec = ds.add_image(image=img)
        assert rec.load_image()
        result = rec.detect(pattern)
        assert result.success
        assert rec.status == ImageStatus.DETECTED
    assert len(ds.detected_records()) == 5


def test_dataset_resolution_groups(pattern):
    ds = Dataset("t", pattern)
    img_a = render_checkerboard_image(square_px=50, seed=1, canvas=(1280, 960))
    img_b = render_checkerboard_image(square_px=25, seed=2, canvas=(640, 480))
    ds.add_image(image=img_a).load_image()
    ds.add_image(image=img_b).load_image()
    groups = ds.resolution_groups()
    assert (1280, 960) in groups
    assert (640, 480) in groups
    assert len(groups[(1280, 960)]) == 1


def test_dataset_duplicate_detection(pattern):
    ds = Dataset("t", pattern)
    img = render_checkerboard_image(seed=3)
    r1 = ds.add_image(image=img.copy())
    r2 = ds.add_image(image=img.copy())
    r3 = ds.add_image(image=render_checkerboard_image(seed=4))
    for r in (r1, r2, r3):
        r.load_image()
    groups = ds.duplicate_groups()
    assert len(groups) >= 1
    ids = {r.record_id for group in groups for r in group}
    assert r1.record_id in ids and r2.record_id in ids


def test_failed_open_status(tmp_path, pattern):
    ds = Dataset("t", pattern)
    missing = tmp_path / "does_not_exist.png"
    rec = ds.add_image(path=missing)
    assert not rec.load_image()
    assert rec.status == ImageStatus.FAILED_OPEN


def test_corrupted_file(tmp_path, pattern):
    ds = Dataset("t", pattern)
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    rec = ds.add_image(path=bad)
    assert not rec.load_image()
    assert rec.status == ImageStatus.FAILED_CORRUPTED


def test_clear_resets_counter(pattern):
    ds = Dataset("t", pattern)
    ds.add_image(image=render_checkerboard_image(seed=5))
    ds.clear()
    assert len(ds) == 0
    assert ds.next_id() == "img_0001"
