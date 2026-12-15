# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec — Linux build (Phase 4).

Reproducible build (from the repo root, inside the Phase-3 build venv):

    python packaging/make_icons.py
    python packaging/make_version_info.py build/version_info.json
    python -m PyInstaller packaging/linux/camera_calibration.spec \
        --distpath dist/linux --workpath build/pyinstaller/linux \
        --clean --noconfirm

Bundles: the app (main.py + app package), assets/icon.png, build metadata
(version_info.json, optional) and tests/golden fixtures (68 KB, synthetic —
required by the frozen `--self-check` harness, Phase 4 §9).

Excludes dev-only content and unused PySide6 addon modules (the app imports
only QtCore/QtGui/QtWidgets). Qt6 platform/imageformat/style plugins and
OpenCV/NumPy binaries are collected by PyInstaller's built-in hooks.
"""
import json
from pathlib import Path

REPO = Path(SPECPATH).resolve().parents[1]

_vi_path = REPO / "build" / "version_info.json"
if _vi_path.exists():
    version_info = json.loads(_vi_path.read_text())
else:
    version_info = {}

datas = [
    (str(REPO / "assets" / "icon.png"), "assets"),
    (str(REPO / "tests" / "golden"), "golden"),
]
if _vi_path.exists():
    datas.append((str(_vi_path), "."))

EXCLUDES = [
    # Development-only content (never imported by the app; belt-and-braces)
    "pytest", "_pytest", "pluggy", "iniconfig",
    # Unused PySide6 addons (app uses QtCore/QtGui/QtWidgets only)
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQml",
    "PySide6.QtCharts", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtSensors", "PySide6.QtPositioning", "PySide6.QtSerialPort",
    "PySide6.QtHelp", "PySide6.QtTextToSpeech", "PySide6.QtRemoteObjects",
    "PySide6.QtNfc", "PySide6.QtScxml", "PySide6.QtWebSockets",
]

a = Analysis(
    [str(REPO / "main.py")],
    pathex=[str(REPO)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CameraCalibration",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CameraCalibration",
)