# Third-party notices — Camera Calibration 1.0.0

Shipped with the release artifacts: Windows installer (`{app}\licenses\`),
Linux DEB (`/usr/share/doc/camera-calibration/licenses/`).

Generated from the **exact pinned dependency set** (`requirements.txt`:
PySide6 6.12.1, numpy 2.2.6, opencv-python-headless 5.1.0.95; build toolchain:
pyinstaller 6.22.3, Inno Setup 6.7.4) for bundle commit `3bd029c`.
License texts were taken verbatim from the wheels' `dist-info` metadata
(OpenCV, NumPy, PyInstaller), the system `common-licenses` collection (LGPL-3),
and Debian's python3.10 copyright file (PSF). Full audit and provenance:
`DEPENDENCY_LICENSE_REPORT.md`. **Regenerate after any dependency upgrade.**

Application code: Copyright (c) 2026 Camera Calibration project contributors —
**MIT** (see the repository `LICENSE`).

| Component | Version | License | Where | Notes |
|---|---|---|---|---|
| PySide6 / PySide6_Essentials / Shiboken6 (Qt 6 runtime) | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | `PySide6-Qt6/` | Compliance via LGPL-3.0-only; dynamic linking; text + note shipped |
| FFmpeg (redistributed by the OpenCV wheel) | wheel build | LGPL (text inside `LICENSE-3RD-PARTY.txt`) | `OpenCV/LICENSE-3RD-PARTY.txt` | Present as `opencv_videoio_ffmpeg510_64.dll` (Windows) / `libav*` (Linux) |
| OpenCV (headless) | 5.1.0.95 | Apache-2.0 | `OpenCV/LICENSE.Apache-2.0.txt` | Plus all bundled third-party components: `OpenCV/LICENSE-3RD-PARTY.txt` (181 KB, verbatim from the wheel) |
| NumPy | 2.2.6 | BSD-3-Clause (+ bundled lib licenses) | `NumPy/` | Wheel LICENSE.txt includes bundled-component notices |
| Python runtime (embedded by PyInstaller) | 3.10 / 3.13 | PSF License | `Python/` | Complete Python License document incl. PSF agreement |
| PyInstaller bootloader (embedded in exes) | 6.22.3 | GPLv2+ **with Bootloader Exception**; run-time hooks Apache-2.0 | `PyInstaller/COPYING.txt` | Exception permits embedding/distribution without GPL effect on this app |
| MSVC runtime | — | Microsoft redistributable terms (Windows) | `Microsoft-VC-Runtime/` | Note only (no text shipped by Microsoft) |
| Linux system libraries | — | per-distribution licenses | `Linux-system-libraries/` | DEB Depends — NOT bundled |
| Inno Setup (installer tool) | 6.7.4 | royalty-free redistribution of produced installers | `Inno-Setup/` | Note only |
| Dev/build tools (pytest, hooks-contrib, altgraph, …) | — | various | `dev-only/` | NOT redistributed |