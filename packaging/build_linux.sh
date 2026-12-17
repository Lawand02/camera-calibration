#!/usr/bin/env bash
# Reproducible Linux onedir build (Phase 4). Run from anywhere; cd's to repo root.
#
# Prerequisites: python3 (tested 3.10.12), git for commit metadata.
# Creates an isolated build venv with the EXACT Phase-3 pins (requirements.txt
# + requirements-build.txt), generates icons/metadata, then builds:
#   dist/linux/CameraCalibration/CameraCalibration
#
# Env overrides: BUILD_VENV, DIST, WORK.
set -euo pipefail
cd "$(dirname "$0")/.."

BUILD_VENV="${BUILD_VENV:-build/venv-linux}"
DIST="${DIST:-dist/linux}"
WORK="${WORK:-build/pyinstaller/linux}"

if [ ! -x "$BUILD_VENV/bin/python" ]; then
    echo "== creating isolated build venv: $BUILD_VENV =="
    python3 -m venv "$BUILD_VENV"
fi
PY="$BUILD_VENV/bin/python"

echo "== installing pinned build dependencies =="
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q -r requirements-build.txt
"$PY" -m pip list | grep -iE "^(pyside6|opencv|numpy|pytest|pyinstaller)" || true

echo "== generating icon + build metadata =="
"$PY" packaging/make_icons.py
"$PY" packaging/make_version_info.py build/version_info.json

echo "== building (onedir) =="
"$PY" -m PyInstaller packaging/linux/camera_calibration.spec \
    --distpath "$DIST" --workpath "$WORK" --clean --noconfirm

EXE="$DIST/CameraCalibration/CameraCalibration"
[[ -x "$EXE" ]] || { echo "ERROR: build produced no executable at $EXE" >&2; exit 1; }

echo
echo "== build metadata used =="
cat build/version_info.json
echo
echo "== done: $EXE =="
echo "smoke test:  $EXE --smoke-test"
echo "self-check:  $EXE --self-check"