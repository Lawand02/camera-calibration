# Reproducible Windows x64 onedir build (Phase 4). Run from the repo root.
#
# Prerequisites: Python 3.13 x64 (tested 3.13.7) via the `py` launcher or a
# full interpreter path; git for commit metadata.
# Creates an isolated build venv with the EXACT Phase-3 pins
# (requirements.txt + requirements-build.txt), generates icons/metadata,
# then builds dist\windows\CameraCalibration\CameraCalibration.exe
#
# Env overrides: $env:BUILD_VENV, $env:DIST, $env:WORK
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$BuildVenv = if ($env:BUILD_VENV) { $env:BUILD_VENV } else { "build\venv-windows" }
$Dist = if ($env:DIST) { $env:DIST } else { "dist\windows" }
$Work = if ($env:WORK) { $env:WORK } else { "build\pyinstaller\windows" }
$Py = Join-Path $BuildVenv "Scripts\python.exe"

if (-not (Test-Path $Py)) {
    Write-Host "== creating isolated build venv: $BuildVenv =="
    $Launcher = "py"
    if (-not (Get-Command $Launcher -ErrorAction SilentlyContinue)) {
        $Launcher = "C:\Program Files\Python313\python.exe"
    }
    & $Launcher -3.13 -m venv $BuildVenv
}

Write-Host "== installing pinned build dependencies =="
& $Py -m pip install -q --upgrade pip
& $Py -m pip install -q -r requirements-build.txt
& $Py -m pip list | Select-String -Pattern "^(PySide6|opencv|numpy|pytest|pyinstaller)"

Write-Host "== generating icon + build metadata =="
& $Py packaging\make_icons.py
& $Py packaging\make_version_info.py build\version_info.json

Write-Host "== building (onedir) =="
& $Py -m PyInstaller packaging\windows\camera_calibration.spec `
    --distpath $Dist --workpath $Work --clean --noconfirm

Write-Host ""
Write-Host "== build metadata used =="
Get-Content build\version_info.json
Write-Host ""
Write-Host "== done: $Dist\CameraCalibration\CameraCalibration.exe =="
Write-Host "smoke test:  $Dist\CameraCalibration\CameraCalibration.exe --smoke-test"
Write-Host "self-check:  $Dist\CameraCalibration\CameraCalibration.exe --self-check"