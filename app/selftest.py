"""Headless smoke test for development and frozen runs (Phase 4 §7).

Validates that the application starts, constructs the full UI offscreen,
processes events and shuts down workers/cameras cleanly — without a
physical camera and without touching real calibration data (a temporary
directory is used as the results root).

Usage:  CameraCalibration --smoke-test     (exit code 0 = success)

Normal GUI execution is unaffected: this behavior only activates when the
option is explicitly requested.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


def _ensure_stdout() -> None:
    if sys.stdout is None:  # frozen windowed builds on Windows
        try:
            sys.stdout = open(os.devnull, "w")
        except Exception:
            pass


def run_smoke_test() -> int:
    _ensure_stdout()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtWidgets import QApplication
        from app.main_window import MainWindow
        from app.util import paths

        app = QApplication.instance() or QApplication(sys.argv)
        with tempfile.TemporaryDirectory() as td:
            window = MainWindow(Path(td))
            window.show()
            for _ in range(5):
                app.processEvents()
            assert window.store.root.exists(), "store root missing"
            assert window.source_combo.count() == 4, "source combo not populated"
            assert window.stack.count() == 4, "panels not stacked"
            assert window.menuBar() is not None, "menu bar missing"
            assert paths is not None
            window.close()
            for _ in range(5):
                app.processEvents()
        print("SMOKE TEST: OK (window built, events processed, clean shutdown)")
        return 0
    except Exception as exc:
        print(f"SMOKE TEST: FAILED: {type(exc).__name__}: {exc}")
        return 1