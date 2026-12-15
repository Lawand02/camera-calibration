"""Sole source of truth for platform-specific application directories.

All ``sys.frozen`` / platform / environment-variable checks about data
locations live here; application code must use these helpers instead of
branching on platform or frozen state on its own.

Layout:
    Development (running from source):
        results  <repo>/results          (unchanged historical default)
        logs     <repo>/results/logs
        config   <repo>/config
        cache    <repo>/.cache
    Frozen on Windows:
        %LOCALAPPDATA%\\CameraCalibration\\{Data,Logs,Config,Cache}
    Frozen on Linux (XDG Base Directory conventions):
        results  $XDG_DATA_HOME/CameraCalibration      (~/.local/share/...)
        logs     $XDG_STATE_HOME/CameraCalibration     (~/.local/state/...)
        config   $XDG_CONFIG_HOME/CameraCalibration    (~/.config/...)
        cache    $XDG_CACHE_HOME/CameraCalibration     (~/.cache/...)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional, Union

APP_ID = "CameraCalibration"
DISPLAY_NAME = "Camera Calibration"
ORGANIZATION_NAME = "CameraCalibration"
RESULTS_ENV_VAR = "CAMCAL_RESULTS_DIR"

REPO_ROOT = Path(__file__).resolve().parents[2]

PathLike = Union[str, Path]


def is_frozen() -> bool:
    """True when running from a frozen/packaged build (e.g. PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def _is_windows() -> bool:
    return os.name == "nt"


def _windows_app_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_ID


def _xdg_home(var: str, fallback_rel: str) -> Path:
    base = os.environ.get(var) or str(Path.home() / fallback_rel)
    return Path(base) / APP_ID


def results_dir(explicit: Optional[PathLike] = None) -> Path:
    """Root directory for calibration results.

    Priority: explicit argument > ``CAMCAL_RESULTS_DIR`` env var >
    platform default (frozen) or ``<repo>/results`` (development).
    """
    if explicit is not None and str(explicit):
        return Path(explicit)
    env = os.environ.get(RESULTS_ENV_VAR)
    if env:
        return Path(env)
    if is_frozen():
        if _is_windows():
            return _windows_app_root() / "Data"
        return _xdg_home("XDG_DATA_HOME", ".local/share")
    return REPO_ROOT / "results"


def log_dir() -> Path:
    if is_frozen():
        if _is_windows():
            return _windows_app_root() / "Logs"
        return _xdg_home("XDG_STATE_HOME", ".local/state")
    return REPO_ROOT / "results" / "logs"


def config_dir() -> Path:
    if is_frozen():
        if _is_windows():
            return _windows_app_root() / "Config"
        return _xdg_home("XDG_CONFIG_HOME", ".config")
    return REPO_ROOT / "config"


def cache_dir() -> Path:
    if is_frozen():
        if _is_windows():
            return _windows_app_root() / "Cache"
        return _xdg_home("XDG_CACHE_HOME", ".cache")
    return REPO_ROOT / ".cache"


def resource_root() -> Path:
    """Root of bundled read-only resources.

    Frozen (PyInstaller onedir): the extraction directory (``sys._MEIPASS``,
    i.e. ``_internal`` next to the executable). Development: the repo root.
    """
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return REPO_ROOT


def asset_path(name: str) -> Path:
    """Path to a bundled asset (e.g. ``icon.png``). May not exist in dev."""
    return resource_root() / "assets" / name


def ensure_dir(path: PathLike) -> Path:
    """mkdir -p with an actionable error on permission problems."""
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise PermissionError(
            f"No permission to create '{path}'. "
            "Choose a writable location or check folder permissions."
        ) from exc
    return path