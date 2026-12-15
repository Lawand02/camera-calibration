"""Persistence safety: fresh install, upgrade over existing data, stereo
history, corrupt-file errors, permission errors, and .part hygiene."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from app.core.calibration_engine import CalibrationResult
from app.core.stereo_engine import StereoCalibrationResult
from app.core.storage import CalibrationStore

GOLD = Path(__file__).resolve().parent / "golden"


def _install_golden_mono(store: CalibrationStore) -> Path:
    d = store.dataset_dir("GoldenCam", "1280x960")
    shutil.copy2(GOLD / "monocular/calibration.json", d / "calibration.json")
    shutil.copy2(GOLD / "monocular/calibration.npz", d / "calibration.npz")
    return d


def test_fresh_install_layout(tmp_path):
    store = CalibrationStore(tmp_path / "data")
    d = store.dataset_dir("FreshCam", "640x480")
    for sub in ("images", "detected", "failed"):
        assert (d / sub).is_dir()
    assert store.root.is_dir()
    assert not (d / "history").exists()
    assert not list(store.root.rglob("*.part"))


def test_second_save_archives_previous(tmp_path):
    store = CalibrationStore(tmp_path / "data")
    d = _install_golden_mono(store)
    old = store.load_calibration("GoldenCam", "1280x960")

    data = old.to_dict()
    data["rms"] = old.rms + 1.0
    new = CalibrationResult.from_dict(data)
    store.save_calibration(new)

    archived = sorted((d / "history").glob("calibration_*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text())["rms"] == old.rms
    assert list((d / "history").glob("calibration_*.npz")), "npz must be archived too"
    assert json.loads((d / "calibration.json").read_text())["rms"] == new.rms
    reloaded = store.load_calibration("GoldenCam", "1280x960")
    assert reloaded.rms == new.rms
    assert not list(store.root.rglob("*.part"))


def test_upgrade_preserves_existing_calibration_data(tmp_path):
    """Simulate upgrading over an installation that already holds results:
    the previous calibration must survive in history/ untouched."""
    root = tmp_path / "installed-data"
    store = CalibrationStore(root)
    d = _install_golden_mono(store)
    golden_json = json.loads((d / "calibration.json").read_text())

    old = store.load_calibration("GoldenCam", "1280x960")
    data = old.to_dict()
    data["rms"] = 9.99
    store.save_calibration(CalibrationResult.from_dict(data))

    archived = sorted((d / "history").glob("calibration_*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text()) == golden_json, \
        "archived copy must equal the pre-upgrade file exactly"
    assert json.loads((d / "calibration.json").read_text())["rms"] == 9.99
    assert not list(root.rglob("*.part"))


def test_stereo_save_archives_previous(tmp_path):
    res = StereoCalibrationResult.load(GOLD / "stereo/stereo.json")
    path = res.save(tmp_path / "stereo.json")
    assert not (tmp_path / "history").exists(), "first save must not create history"

    data = res.to_dict()
    data["rms"] = res.rms + 1.0
    res2 = StereoCalibrationResult.from_dict(data)
    res2.save(path)

    archived = sorted((tmp_path / "history").glob("stereo_*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text())["rms"] == res.rms
    assert list((tmp_path / "history").glob("stereo_*.npz"))
    assert json.loads(path.read_text())["rms"] == res.rms + 1.0
    reloaded = StereoCalibrationResult.load(path)
    assert reloaded.rms == res.rms + 1.0
    assert not list(tmp_path.rglob("*.part"))


def test_corrupt_calibration_json_gives_clear_error(tmp_path):
    store = CalibrationStore(tmp_path / "s")
    d = store.dataset_dir("X", "640x480")
    (d / "calibration.json").write_text("{not valid json")
    with pytest.raises(ValueError, match="corrupt"):
        store.load_calibration("X", "640x480")


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="permission enforcement requires a non-root user")
def test_store_permission_error_is_actionable(tmp_path):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    os.chmod(blocked, 0o555)
    try:
        with pytest.raises(PermissionError, match="No permission"):
            CalibrationStore(blocked / "sub")
    finally:
        os.chmod(blocked, 0o755)