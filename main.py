#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))


def _ensure_stdout() -> None:
    """Frozen windowed builds (Windows) may have no stdout; never crash on it."""
    if sys.stdout is None:
        try:
            sys.stdout = open(os.devnull, "w")
        except Exception:
            pass


def main():
    _ensure_stdout()
    from app import version as app_version
    from app.util import paths

    parser = argparse.ArgumentParser(description="Camera Calibration GUI")
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="Root directory for calibration results "
             "(default: platform application data; in development <project>/results)",
    )
    parser.add_argument(
        "--version", action="version", version=app_version.version_string())
    parser.add_argument(
        "--diagnostics", nargs="?", const="", default=None, metavar="PATH",
        help="Print a diagnostics report; also write it to PATH when given",
    )
    parser.add_argument(
        "--smoke-test", action="store_true",
        help="Headless startup/shutdown self-test (exit code 0 on success); "
             "requires no camera and never touches real calibration data")
    parser.add_argument(
        "--self-check", action="store_true",
        help="Run golden calibration persistence checks against the bundled "
             "application components (exit code 0 on success)")
    args = parser.parse_args()

    if args.self_check:
        from app.selfcheck import run_self_check
        return run_self_check()

    if args.smoke_test:
        from app.selftest import run_smoke_test
        return run_smoke_test()

    if args.diagnostics is not None:
        from app.util import diagnostics
        print(diagnostics.format_report())
        if args.diagnostics:
            diagnostics.write_report(args.diagnostics)
            print(f"Saved: {args.diagnostics}")
        return 0

    try:
        import cv2
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except Exception:
        pass

    from PySide6.QtWidgets import QApplication
    from app.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(paths.DISPLAY_NAME)
    app.setOrganizationName(paths.ORGANIZATION_NAME)
    icon = paths.asset_path("icon.png")
    if icon.exists():
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(icon)))

    window = MainWindow(paths.results_dir(args.results_dir))
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())