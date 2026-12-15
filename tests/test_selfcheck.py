"""Smoke-test and frozen self-check harness tests (Phase 4 §7, §9)."""
from __future__ import annotations

import json
import shutil

import pytest

from app import selfcheck, selftest


@pytest.mark.gui
def test_smoke_test_builds_and_closes_window(qapp):
    """--smoke-test logic: construct MainWindow offscreen, process events,
    verify components, clean shutdown, exit code 0. Reuses the fixture's
    QApplication (run_smoke_test must not create a second one)."""
    assert selftest.run_smoke_test() == 0


def test_self_check_passes_in_development(tmp_path, monkeypatch):
    """Golden persistence regressions pass against the app.core components;
    the data-dir probe is redirected to a temp dir (never touches real data)."""
    monkeypatch.setenv("CAMCAL_RESULTS_DIR", str(tmp_path / "data"))
    assert selfcheck.run_self_check() == 0


def test_self_check_fixture_root_resolves():
    root = selfcheck._fixture_root()
    assert (root / "monocular" / "expected.json").exists()
    assert (root / "monocular" / "calibration.json").exists()
    assert (root / "stereo" / "expected.json").exists()
    assert (root / "stereo" / "stereo.json").exists()


def test_self_check_fails_on_tampered_golden(tmp_path, monkeypatch):
    """The harness must actually detect value drift (not vacuously pass)."""
    dst = tmp_path / "golden"
    shutil.copytree(selfcheck._fixture_root(), dst)
    exp_path = dst / "monocular" / "expected.json"
    expected = json.loads(exp_path.read_text())
    expected["rms"] = expected["rms"] + 1.0  # tamper
    exp_path.write_text(json.dumps(expected))
    monkeypatch.setattr(selfcheck, "_fixture_root", lambda: dst)
    monkeypatch.setenv("CAMCAL_RESULTS_DIR", str(tmp_path / "data"))
    assert selfcheck.run_self_check() == 1