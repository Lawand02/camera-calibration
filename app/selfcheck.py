"""Frozen-application validation harness (Phase 4 §9).

Runs the golden monocular/stereo persistence regressions against the
application's *bundled* components (app.core.*) so a frozen build can prove
it contains the same calibration engine and persistence implementation as
the development app: identical K, D, rvecs, tvecs, R, T and error values,
working load/save round-trips and history archiving.

Usage:  CameraCalibration --self-check        (exit 0 = all checks pass)

The pytest golden tests (tests/test_regression_golden.py) remain the
development-side authority; pytest is intentionally not bundled, so this
harness mirrors their assertions for frozen validation. Fixtures come from
tests/golden (bundled as `golden/` data — small, synthetic, no user data).
Real user calibration data is never touched: stores are temp/isolated and
the data-dir probe only creates and removes its own probe files.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable, List, Tuple

import numpy as np

from app import version as app_version
from app.core.stereo_engine import StereoCalibrationResult
from app.core.storage import CalibrationStore
from app.util import paths

STEREO_KEYS = ("R", "T", "E", "F", "R1", "R2", "P1", "P2", "Q",
               "K1", "D1", "K2", "D2")


def _ensure_stdout() -> None:
    if sys.stdout is None:  # frozen windowed builds on Windows
        try:
            sys.stdout = open(os.devnull, "w")
        except Exception:
            pass


def _fixture_root() -> Path:
    if paths.is_frozen():
        return paths.resource_root() / "golden"
    return paths.REPO_ROOT / "tests" / "golden"


def _eq(a, b) -> bool:
    return np.array_equal(np.asarray(a), np.asarray(b))


def check_monocular(golden: Path, store: CalibrationStore) -> None:
    d = store.dataset_dir("GoldenCam", "1280x960")
    shutil.copy2(golden / "monocular/calibration.json", d / "calibration.json")
    shutil.copy2(golden / "monocular/calibration.npz", d / "calibration.npz")
    expected = json.loads((golden / "monocular/expected.json").read_text())

    result = store.load_calibration("GoldenCam", "1280x960")
    assert result is not None, "golden calibration did not load"
    assert result.rms == expected["rms"], "rms changed"
    assert _eq(result.K, expected["K"]), "K changed"
    assert _eq(np.ravel(result.D), expected["D"]), "D changed"
    assert len(result.per_image) == len(expected["per_image"]), "per_image count changed"
    for got, exp in zip(result.per_image, expected["per_image"]):
        assert got.record_id == exp["record_id"], "record_id changed"
        assert got.error == exp["error"], "per-image error changed"
        assert _eq(got.rvec, exp["rvec"]), "rvec changed"
        assert _eq(got.tvec, exp["tvec"]), "tvec changed"
        assert _eq(got.rotation_matrix, exp["rotation_matrix"]), "R changed"

    arrays = np.load(d / "calibration.npz")
    try:
        assert _eq(arrays["K"], expected["K"]), "npz K changed"
        assert _eq(arrays["rvecs"], [e["rvec"] for e in expected["per_image"]]), "npz rvecs changed"
        assert _eq(arrays["tvecs"], [e["tvec"] for e in expected["per_image"]]), "npz tvecs changed"
        assert _eq(arrays["errors"], [e["error"] for e in expected["per_image"]]), "npz errors changed"
    finally:
        # Close before any save: an open NPZ handle blocks os.replace on Windows.
        arrays.close()

    # Save path: re-saving archives the previous file (never overwrites).
    store.save_calibration(result)
    reloaded = store.load_calibration("GoldenCam", "1280x960")
    assert reloaded.rms == result.rms, "round-trip rms changed"
    assert _eq(reloaded.K, result.K), "round-trip K changed"
    history = sorted((d / "history").glob("calibration_*.json"))
    assert len(history) == 1, "previous result was not archived"
    archived = json.loads(history[0].read_text())
    assert archived["rms"] == expected["rms"], "archived copy differs from golden"


def check_stereo(golden: Path, tmp: Path) -> None:
    expected = json.loads((golden / "stereo/expected.json").read_text())
    res = StereoCalibrationResult.load(golden / "stereo/stereo.json")
    assert res.rms == expected["rms"], "stereo rms changed"
    assert res.left_camera == expected["left_camera"], "left_camera changed"
    assert res.right_camera == expected["right_camera"], "right_camera changed"
    assert res.pair_count == expected["pair_count"], "pair_count changed"
    assert list(res.left_size) == expected["left_size"], "left_size changed"
    assert list(res.right_size) == expected["right_size"], "right_size changed"
    assert res.square_size == expected["square_size"], "square_size changed"
    assert res.square_height == expected["square_height"], "square_height changed"
    assert res.flags == expected["flags"], "flags changed"
    for name in STEREO_KEYS:
        assert _eq(getattr(res, name), expected[name]), f"stereo {name} changed"
    arrays = np.load(golden / "stereo/stereo.npz")
    try:
        for name in STEREO_KEYS:
            assert _eq(arrays[name], expected[name]), f"stereo npz {name} changed"
    finally:
        arrays.close()

    path = tmp / "stereo.json"
    res.save(path)
    assert not (tmp / "history").exists(), "first save must not create history"
    data = res.to_dict()
    data["rms"] = res.rms + 1.0
    StereoCalibrationResult.from_dict(data).save(path)
    archived = sorted((tmp / "history").glob("stereo_*.json"))
    assert len(archived) == 1, "stereo previous result was not archived"
    assert json.loads(archived[0].read_text())["rms"] == res.rms, "archived stereo differs"
    reloaded = StereoCalibrationResult.load(path)
    assert reloaded.rms == res.rms + 1.0, "stereo round-trip changed"


def check_data_dirs() -> str:
    """Probe every platform directory for writability (Phase 4 §8)."""
    dirs = {
        "data": paths.results_dir(),
        "log": paths.log_dir(),
        "config": paths.config_dir(),
        "cache": paths.cache_dir(),
    }
    for label, directory in dirs.items():
        paths.ensure_dir(directory)
        probe = directory / ".selfcheck_probe"
        probe.write_text("ok", encoding="utf-8")
        assert probe.read_text(encoding="utf-8") == "ok", f"{label} dir not writable"
        probe.unlink()
    data = dirs["data"]
    uni = data / "selfcheck_相机_тест"
    try:
        paths.ensure_dir(uni)
        f = uni / "файл.json"
        f.write_text("{}", encoding="utf-8")
        assert json.loads(f.read_text(encoding="utf-8")) == {}, "unicode path round-trip failed"
    finally:
        shutil.rmtree(uni, ignore_errors=True)
    return str(data)


def check_bundle_locations() -> None:
    import app.core.calibration_engine as engine
    import app.core.stereo_engine as stereo
    root = paths.resource_root()
    for mod in (engine, stereo):
        f = Path(mod.__file__).resolve()
        if paths.is_frozen():
            # Frozen modules live inside the PYZ archive: __file__ is a
            # virtual path under the bundle — verify location, not the disk.
            assert root in f.parents or str(f).startswith(str(root)), \
                f"module outside bundle: {f}"
        else:
            assert f.exists(), f"module not importable: {f}"
            assert root in f.parents, f"module outside repo: {f}"


def run_self_check() -> int:
    _ensure_stdout()
    golden = _fixture_root()
    checks: List[Tuple[str, Callable[[], None]]] = []
    data_dir_holder: List[str] = [""]

    def _mono():
        with tempfile.TemporaryDirectory() as td:
            check_monocular(golden, CalibrationStore(Path(td) / "selfcheck"))

    def _stereo():
        with tempfile.TemporaryDirectory() as td:
            check_stereo(golden, Path(td))

    def _dirs():
        data_dir_holder[0] = check_data_dirs()

    checks = [
        ("monocular golden values + round-trip + history", _mono),
        ("stereo golden values + round-trip + history", _stereo),
        ("data/log/config/cache writable (probe + unicode)", _dirs),
        ("bundled modules resolve inside the bundle", check_bundle_locations),
    ]

    print(f"{app_version.APP_NAME} {app_version.__version__} self-check")
    print(f"Runtime : {'frozen build' if paths.is_frozen() else 'development'}")
    print(f"Fixtures: {golden}")
    results = []
    for name, fn in checks:
        try:
            fn()
            results.append((name, True, ""))
            print(f"[PASS] {name}")
        except Exception as exc:
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
            print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
    if data_dir_holder[0]:
        print(f"Data dir: {data_dir_holder[0]}")
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"SELF-CHECK: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1