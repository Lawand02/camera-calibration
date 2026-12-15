"""System diagnostics report: versions, camera backends, storage directories.

Records application version, OS, Python, OpenCV, NumPy, PySide6, camera
backend, data directory and log directory. Contains no image or calibration
file content.
"""
from __future__ import annotations

import platform
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

from app import version as app_version
from app.util import paths

_BACKEND_ATTRS = (
    ("DirectShow", "CAP_DSHOW"),
    ("MediaFoundation", "CAP_MSMF"),
    ("V4L2", "CAP_V4L2"),
    ("AVFoundation", "CAP_AVFOUNDATION"),
    ("FFMPEG", "CAP_FFMPEG"),
)


def _camera_backends() -> dict:
    import cv2

    system = platform.system()
    if system == "Windows":
        default = "DirectShow (fallback: MediaFoundation)"
    elif system == "Linux":
        default = "V4L2"
    else:
        default = "AVFoundation"
    return {
        "available": {name: hasattr(cv2, attr) for name, attr in _BACKEND_ATTRS},
        "platform_default": default,
    }


def collect() -> dict:
    import cv2
    import PySide6

    info = app_version.build_info()
    return {
        "app_name": app_version.APP_NAME,
        "app_version": app_version.__version__,
        "build": info or {"note": "development run (no build metadata)"},
        "runtime": "frozen build" if paths.is_frozen() else "development",
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "pyside6": PySide6.__version__,
        "camera_backends": _camera_backends(),
        "data_directory": str(paths.results_dir()),
        "log_directory": str(paths.log_dir()),
        "config_directory": str(paths.config_dir()),
        "cache_directory": str(paths.cache_dir()),
        "collected_at": datetime.now().isoformat(timespec="seconds"),
    }


def format_report(info: Optional[dict] = None) -> str:
    info = info or collect()
    backends = info["camera_backends"]
    available = ", ".join(name for name, ok in backends["available"].items() if ok) or "none"
    build = info.get("build") or {}
    lines = [
        f"{info['app_name']} {info['app_version']}",
        "=" * 64,
    ]
    if build.get("commit"):
        lines.append(f"Build commit : {build['commit']}")
    if build.get("build_timestamp"):
        lines.append(f"Built at     : {build['build_timestamp']}")
    if build.get("note"):
        lines.append(f"Build        : {build['note']}")
    lines += [
        f"Runtime      : {info['runtime']}",
        f"OS           : {info['os']}",
        f"Python       : {info['python']}  ({info['executable']})",
        f"OpenCV       : {info['opencv']}",
        f"NumPy        : {info['numpy']}",
        f"PySide6      : {info['pyside6']}",
        f"Camera       : default {backends['platform_default']}",
        f"               available: {available}",
        f"Data dir     : {info['data_directory']}",
        f"Log dir      : {info['log_directory']}",
        f"Config dir   : {info['config_directory']}",
        f"Cache dir    : {info['cache_directory']}",
        f"Collected    : {info['collected_at']}",
    ]
    return "\n".join(lines)


def write_report(target: Path) -> Path:
    from app.util.atomicio import atomic_write_text

    return atomic_write_text(Path(target), format_report() + "\n")