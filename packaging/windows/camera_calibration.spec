# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec — Windows x64 build (Phase 4).

Reproducible build (from the repo root, inside the Phase-3 build venv):

    python packaging\\make_icons.py
    python packaging\\make_version_info.py build\\version_info.json
    python -m PyInstaller packaging\\windows\\camera_calibration.spec `
        --distpath dist\\windows --workpath build\\pyinstaller\\windows `
        --clean --noconfirm

Bundles: the app, assets/icon.ico (EXE icon) + icon.png, build metadata
(version_info.json next to the EXE and in _internal), and tests/golden
fixtures (68 KB, synthetic — required by the frozen `--self-check`, §9).

Excludes dev-only content and unused PySide6 addons (app imports only
QtCore/QtGui/QtWidgets). Qt6 plugins (platforms\\qwindows.dll, imageformats,
styles) and OpenCV/NumPy binaries come from PyInstaller's built-in hooks.
The Windows version resource is synthesized from build/version_info.json.
"""
import json
from pathlib import Path

REPO = Path(SPECPATH).resolve().parents[1]

_vi_path = REPO / "build" / "version_info.json"
version_info = json.loads(_vi_path.read_text()) if _vi_path.exists() else {}

datas = [
    (str(REPO / "assets" / "icon.png"), "assets"),
    (str(REPO / "tests" / "golden"), "golden"),
]
if _vi_path.exists():
    # Lands in _internal/ (= sys._MEIPASS); app/version.py also checks
    # next to the executable first, so both layouts are covered.
    datas.append((str(_vi_path), "."))


def _write_version_resource(vi: dict):
    """Synthesize a PyInstaller/Windows version-resource file from metadata."""
    if not vi:
        return None
    ver = str(vi.get("app_version", "1.0.0"))
    parts = (ver.split(".") + ["0", "0", "0", "0"])[:4]
    try:
        tup = tuple(int(p) for p in parts)
    except ValueError:
        tup = (1, 0, 0, 0)
    commit = str(vi.get("commit", "unknown"))[:12]
    filever = ".".join(map(str, tup))
    text = (
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers={tup},\n"
        f"    prodvers={tup},\n"
        "    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)\n"
        "  ),\n"
        "  kids=[\n"
        "    StringFileInfo([\n"
        "      StringTable('040904B0', [\n"
        "        StringStruct('CompanyName', 'Camera Calibration'),\n"
        "        StringStruct('FileDescription', 'Camera Calibration GUI'),\n"
        f"        StringStruct('FileVersion', '{filever}'),\n"
        "        StringStruct('InternalName', 'CameraCalibration'),\n"
        "        StringStruct('LegalCopyright', ''),\n"
        "        StringStruct('OriginalFilename', 'CameraCalibration.exe'),\n"
        "        StringStruct('ProductName', 'Camera Calibration'),\n"
        f"        StringStruct('ProductVersion', '{filever}'),\n"
        f"        StringStruct('SpecialBuild', '{commit}'),\n"
        "      ])\n"
        "    ]),\n"
        "    VarFileInfo([VarStruct('Translation', [1033, 1200])])\n"
        "  ]\n"
        ")\n"
    )
    out = REPO / "build" / "version_resource.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return str(out)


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
    icon=str(REPO / "assets" / "icon.ico"),
    version=_write_version_resource(version_info),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CameraCalibration",
)