# Building on Windows (10/11 x64)

Phase 4 produced a **PyInstaller onedir** build. The Inno Setup installer
comes in Phase 5.

## Required environment

- Windows 10/11 x64.
- Python 3.13 x64 (validated with 3.13.7) via the `py` launcher or a full
  interpreter path (`C:\Program Files\Python313\python.exe`).
- `git` in PATH (the build records the commit hash).
- PowerShell 5+ (the build script is `.ps1`).
- No compiler needed; PyInstaller wheels are prebuilt. PySide6 wheels carry
  their own VC runtime DLLs, so no separate Visual Redistributable install
  is required to run the app.

## Dependency installation (handled by the build script)

`packaging\build_windows.ps1` creates an **isolated** build venv
(`build\venv-windows\`) and installs the exact Phase-3 pins from
`requirements-build.txt` (PySide6 6.12.1, numpy 2.2.6,
opencv-python-**headless** 5.1.0.95, pyinstaller 6.22.3). The repo's
development `venv/` is never touched, and both OpenCV distributions are
never installed in the same environment.

## Build

```powershell
# from the repository root
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

Overrides: `$env:BUILD_VENV`, `$env:DIST`, `$env:WORK`.

Steps performed: venv creation → `pip install -r requirements-build.txt` →
`packaging\make_icons.py` → `packaging\make_version_info.py
build\version_info.json` → `python -m PyInstaller
packaging\windows\camera_calibration.spec --distpath dist\windows
--workpath build\pyinstaller\windows --clean --noconfirm`.

The spec embeds `assets\icon.ico` and synthesizes the Windows version
resource (ProductVersion/FileVersion/CompanyName/SpecialBuild=commit) from
`build\version_info.json`.

## Output

```
dist\windows\CameraCalibration\
    CameraCalibration.exe      <- executable (~4.7 MB, icon + version resource)
    _internal\                 <- Qt6 (qwindows.dll, qoffscreen.dll,
                                  imageformats, styles), OpenCV(headless),
                                  NumPy, Python runtime, assets\, golden\,
                                  version_info.json
```

Total ~267 MB. No dev content is bundled (tests/, tools/, experiments/,
samples/, img/, results/, venv/, .git excluded by the spec).

## Smoke-test / validation commands

```powershell
dist\windows\CameraCalibration\CameraCalibration.exe --version
dist\windows\CameraCalibration\CameraCalibration.exe --diagnostics
dist\windows\CameraCalibration\CameraCalibration.exe --smoke-test   ; echo $LASTEXITCODE
dist\windows\CameraCalibration\CameraCalibration.exe --self-check   ; echo $LASTEXITCODE
```

Exit code 0 = success. The exe is a windowed (GUI-subsystem) build: when
launched from a terminal, stdout is inherited and CLI output is visible;
exit codes are the authoritative contract in all cases.

**Verification caveat (PowerShell 5.1):** it treats a native command's
stderr as error records, which can mask a failing exe (subsequent statements
and `$LASTEXITCODE` handling may misreport). For scripted/CI verification,
check `$LASTEXITCODE` immediately after the call, or use `cmd /c` or a small
Python `subprocess` harness — both report the true exit code and streams.

Data locations (frozen): `%LOCALAPPDATA%\CameraCalibration\` with `Data\`,
`Logs\`, `Config\`, `Cache\` subfolders. Override with `CAMCAL_RESULTS_DIR`
or `--results-dir` (the argument wins). **Nothing is ever written inside the
installation directory**, so upgrades/uninstalls preserve user data.

## Common Qt/PyInstaller issues on Windows

- `qwindows.dll` (platform), image format and style plugins are collected
  automatically by PyInstaller's PySide6 hooks into
  `_internal\PySide6\plugins\` — no manual steps.
- Antivirus/SmartScreen may flag unsigned PyInstaller onedir executables;
  this is a known false-positive pattern. Code signing is a release-phase
  concern.
- If a rebuild fails after pulling changes, rerun with `--clean` (the build
  script already passes it) to clear stale analysis caches.
- The OpenCV **headless** wheel is used deliberately: it ships no Qt, so
  there is no Qt5-vs-Qt6 DLL conflict with PySide6.

## Known limitations

- This Phase-4 Windows build was orchestrated from WSL via Windows interop
  (native Windows Python 3.13.7 + native PyInstaller produced a genuine
  Windows binary), but a build from a native Windows shell has not yet been
  separately re-validated.
- No physical camera testing yet (DirectShow/Media Foundation enumeration
  degrades gracefully; `tools\diagnose_camera.py` is the field tool).
- No installer, code signing, or CI release automation yet (Phases 5+).