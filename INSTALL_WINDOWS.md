# Installing on Windows (10/11 x64)

## Requirements

- Windows 10/11 x64 (ARM not supported — the installer is `x64compatible` only).
- Administrator rights for the install (it writes to `C:\Program Files\CameraCalibration`).
- ~600 MB free disk (70 MB installer → 267 MB installed).
- **No runtime prerequisites**: Python, Qt 6, OpenCV and the VC runtime are all bundled.

## Installation

1. Run `CameraCalibration-Setup.exe`.
2. Follow the wizard. Defaults: `C:\Program Files\CameraCalibration`,
   Start Menu group *Camera Calibration* (created for all users).
3. Optionally tick *Create a desktop icon* (unticked by default).
4. Launch from the Start Menu or `C:\Program Files\CameraCalibration\CameraCalibration.exe`.

The installer is **unsigned**; SmartScreen/antivirus may warn (a known false-positive
pattern for PyInstaller applications). Record the SHA-256 before distributing —
see `RELEASE_CHECKLIST.md`.

## License and third-party notices

The application is **MIT** licensed (repository `LICENSE`). Third-party
license texts ship in `C:\Program Files\CameraCalibration\licenses\`
(`NOTICES.md` index + Qt/PySide6 LGPL-3.0, OpenCV Apache-2.0 and bundled
components incl. FFmpeg, NumPy BSD-3-Clause, Python PSF, PyInstaller
COPYING with the Bootloader Exception). Full audit:
`DEPENDENCY_LICENSE_REPORT.md` in the source repository.

## Where user data lives

All user data lives **outside** the installation directory:

- `%LOCALAPPDATA%\CameraCalibration\Data` — calibration results (+ `history\`)
- `%LOCALAPPDATA%\CameraCalibration\Logs`, `...\Config`, `...\Cache`
- Override: `CAMCAL_RESULTS_DIR` environment variable or `--results-dir`
  (the argument wins over the environment variable).

The application never writes into `Program Files`, so upgrades and uninstalls
cannot reach user data by construction.

## Upgrade

1. Close the running application.
2. Run the newer `CameraCalibration-Setup.exe`. The stable AppId
   `e9c26212-153d-4778-8261-a5ec38b91a1e` makes Setup detect and upgrade the
   existing installation in place.
3. Calibration data, logs, configuration and history are preserved
   (validated with SHA-256 manifests across install → upgrade → uninstall).

## Uninstall

- Start Menu → *Uninstall Camera Calibration*, or Settings → Apps.
- Removes the program files, shortcuts, and the uninstall registry key
  `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\e9c26212-153d-4778-8261-a5ec38b91a1e_is1`
  (note: no braces around the GUID — that is the actual key name).
- `%LOCALAPPDATA%\CameraCalibration` is **never** removed automatically.
  Delete it manually only if you truly want to discard calibration data.

## Validating an installation

From any terminal (exit code 0 = OK):

```bat
"C:\Program Files\CameraCalibration\CameraCalibration.exe" --version
"C:\Program Files\CameraCalibration\CameraCalibration.exe" --diagnostics
"C:\Program Files\CameraCalibration\CameraCalibration.exe" --smoke-test
"C:\Program Files\CameraCalibration\CameraCalibration.exe" --self-check
```

Notes:

- The exe is a windowed (GUI-subsystem) build: CLI output appears when launched
  from a terminal, but **exit codes are the authoritative contract**.
- PowerShell 5.1 can mask a failing native exe (stderr becomes error records);
  check `$LASTEXITCODE` immediately, or use `cmd /c` / a Python subprocess harness.

## Manual camera test procedure (hardware — never auto-validated)

Camera support has not been physically validated in the build environment.
On a machine with a camera:

1. **DirectShow (default backend)**: launch the app → Camera tab → the device
   list should show the camera; select it; probe resolution/format; verify the
   live preview with corner overlay; capture one image; switch resolution;
   capture again.
2. **MediaFoundation (fallback)**: if the camera does not appear under
   DirectShow, check Settings → Privacy → Camera ("allow desktop apps") —
   Windows privacy settings silently block enumeration. In a dev checkout,
   `tools\diagnose_camera.py` scans indexes 0–7 across backends and reports why
   each fails.
3. **See3CAM_CU30**: confirm it appears in Device Manager under *Imaging
   devices*; repeat step 1. If access is denied, check privacy settings and try
   a direct USB port (avoid hubs).
4. **Disconnection handling**: unplug the camera while previewing — the app
   should report the loss gracefully (no crash). Closing the app must release
   the device (replug → it can be opened again immediately).

Record results (backend, camera model, date) in the release notes before
claiming hardware support. Recorded results, the PENDING device matrix and
the reusable recording template: `HARDWARE_VALIDATION.md` (2026-12-17:
Integrated Camera tested on both backends — note MSMF delivered ~3.4× the
FPS of DirectShow at 1080p on that device).

## Known limitations

- Unsigned installer (SmartScreen prompt); no code signing yet.
- No automatic updates.
- x64 only.
- The delayed removal of an empty `{app}` directory after uninstall can lag a
  few seconds behind the uninstaller exit (Inno self-deletion scheduling).