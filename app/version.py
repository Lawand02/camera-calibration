"""Application version and build metadata — single source of truth."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

__version__ = "1.0.0"
APP_NAME = "Camera Calibration"


def _build_info_path() -> Optional[Path]:
    if getattr(sys, "frozen", False):
        # onedir: metadata sits next to the executable; the bundle copy
        # (_MEIPASS) is a fallback for alternative layouts.
        candidates = [Path(sys.executable).resolve().parent / "version_info.json"]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "version_info.json")
    else:
        candidates = [Path(__file__).resolve().parents[1] / "build" / "version_info.json"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def build_info() -> dict:
    """Build metadata written by packaging (commit, timestamp, ...).

    Returns an empty dict in development runs without build metadata.
    """
    path = _build_info_path()
    if path is None:
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def version_string() -> str:
    lines = [f"{APP_NAME} {__version__}"]
    info = build_info()
    if info.get("commit"):
        lines.append(f"commit {str(info['commit'])[:12]}")
    if info.get("build_timestamp"):
        lines.append(f"built {info['build_timestamp']}")
    return "\n".join(lines)