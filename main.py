#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))


def main():
    parser = argparse.ArgumentParser(description="Camera Calibration GUI")
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=PROJECT_DIR / "results",
        help="Root directory for calibration results (default: <project>/results)",
    )
    args = parser.parse_args()

    from PySide6.QtWidgets import QApplication
    from app.main_window import MainWindow

    try:
        import cv2
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("Camera Calibration")
    app.setOrganizationName("CameraCalibration")

    window = MainWindow(args.results_dir)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
