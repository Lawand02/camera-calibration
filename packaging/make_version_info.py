#!/usr/bin/env python3
"""Generate build/version_info.json (Phase 4 build metadata).

Collects: app version, git commit, UTC build timestamp, build OS, Python,
PyInstaller, OpenCV, NumPy and PySide6 versions. The app tolerates a
missing file — development runs simply show no build metadata
(app/version.py returns {}), so a build never fails on absent metadata.

Usage:
    python packaging/make_version_info.py [output_path]
    (default output: <repo>/build/version_info.json)
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import version as app_version


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=10)
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _mod_version(module_name: str) -> str:
    try:
        mod = __import__(module_name)
        return str(getattr(mod, "__version__", "unknown"))
    except Exception:
        return "unknown"


def collect() -> dict:
    try:
        import PyInstaller
        pyinstaller = str(PyInstaller.__version__)
    except Exception:
        pyinstaller = "not installed"
    return {
        "app_version": app_version.__version__,
        "commit": _git_commit(),
        "build_timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "build_os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "pyinstaller": pyinstaller,
        "opencv": _mod_version("cv2"),
        "numpy": _mod_version("numpy"),
        "pyside6": _mod_version("PySide6"),
    }


def main(argv: list) -> int:
    out = Path(argv[1]) if len(argv) > 1 else ROOT / "build" / "version_info.json"
    info = collect()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(info, indent=2))
    print(f"Wrote {out}")
    for key, value in info.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))