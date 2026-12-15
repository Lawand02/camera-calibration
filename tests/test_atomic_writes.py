"""Atomic writes: interrupted writes must never corrupt or delete existing data."""
from __future__ import annotations

import numpy as np
import pytest

from app.util import atomicio


def _boom(src, dst):
    raise OSError(28, "No space left on device")


def test_write_bytes_replaces_content_and_leaves_no_part(tmp_path):
    target = tmp_path / "data.json"
    atomicio.atomic_write_text(target, "old")
    atomicio.atomic_write_text(target, "new")
    assert target.read_text() == "new"
    assert not list(tmp_path.glob("*.part"))


def test_interrupted_write_preserves_original_and_recovers(tmp_path, monkeypatch):
    target = tmp_path / "calibration.json"
    atomicio.atomic_write_text(target, "original")

    with monkeypatch.context() as ctx:
        ctx.setattr(atomicio.os, "replace", _boom)
        with pytest.raises(OSError):
            atomicio.atomic_write_text(target, "corrupted-new")
    assert target.read_text() == "original", "original must survive a failed write"
    assert not list(tmp_path.glob("*.part")), "failed write must clean up its .part"

    # Recovery: a stale .part from a hard crash is overwritten, then the write succeeds.
    atomicio.atomic_write_text(target.with_name(target.name + ".part"), "stale-garbage")
    atomicio.atomic_write_text(target, "recovered")
    assert target.read_text() == "recovered"
    assert not list(tmp_path.glob("*.part"))


def test_interrupted_npz_write_preserves_original(tmp_path, monkeypatch):
    target = tmp_path / "calibration.npz"
    atomicio.atomic_write_npz(target, K=np.eye(3))
    before = target.read_bytes()

    with monkeypatch.context() as ctx:
        ctx.setattr(atomicio.os, "replace", _boom)
        with pytest.raises(OSError):
            atomicio.atomic_write_npz(target, K=np.zeros((3, 3)))
    assert target.read_bytes() == before
    assert np.array_equal(np.load(target)["K"], np.eye(3))
    assert not list(tmp_path.glob("*.part"))


def test_atomic_copy(tmp_path, monkeypatch):
    source = tmp_path / "src.bin"
    source.write_bytes(b"payload")
    target = tmp_path / "dst.bin"
    atomicio.atomic_copy(source, target)
    assert target.read_bytes() == b"payload"

    with monkeypatch.context() as ctx:
        ctx.setattr(atomicio.os, "replace", _boom)
        with pytest.raises(OSError):
            atomicio.atomic_copy(source, target)
    assert target.read_bytes() == b"payload"
    assert not list(tmp_path.glob("*.part"))


def test_atomic_write_image(tmp_path):
    import cv2

    image = (np.random.default_rng(0).random((60, 80, 3)) * 255).astype(np.uint8)
    target = tmp_path / "overlay.jpg"
    atomicio.atomic_write_image(target, image)
    assert target.exists()
    assert cv2.imread(str(target)) is not None
    assert not list(tmp_path.glob("*.part"))


def test_unicode_filename_roundtrip(tmp_path):
    target = tmp_path / "نتيجة_-camera_相机.json"
    atomicio.atomic_write_text(target, "unicode ✓")
    assert target.read_text(encoding="utf-8") == "unicode ✓"