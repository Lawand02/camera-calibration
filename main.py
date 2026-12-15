#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))


def main():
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
    args = parser.parse_args()

    if args.diagnostics is not None:
        from app.util import diagnostics
        print(diagnostics.format_report())
        if args.diagnostics:
            diagnostics.write_report(args.diagnostics)
            print(f"Saved: {args.diagnostics}")
        return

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

    window = MainWindow(paths.results_dir(args.results_dir))
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()