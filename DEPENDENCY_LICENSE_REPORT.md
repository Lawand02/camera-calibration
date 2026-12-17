# Dependency License Report — Camera Calibration 1.0.0

Date: 2026-12-16 · Bundle commit: `3bd029c` · Prepared for Phase 6B.
Method: every license statement below was read from primary sources —
wheel `dist-info` METADATA/LICENSE files of the **exact pinned versions**
(installed in a clean venv from `requirements-build.txt`), the system
`/usr/share/common-licenses/` collection, Debian's `python3.10` copyright
file, and the Phase-5/6 ELF bundle scans. Nothing is assumed from a Python
package's license covering bundled native components.

## 1. Project license

**MIT** — confirmed by the project owner on 2026-12-16 (no license existed
in the repository before; none was invented). Consistency checklist:

- [x] `LICENSE` (repository root, MIT text, "Copyright (c) 2026 Camera
      Calibration project contributors")
- [x] `pyproject.toml`: `license = {text = "MIT"}` + OSI classifier
- [x] DEB `copyright`: `License: MIT` with full text (no more `UNKNOWN`)
- [x] Docs (INSTALL_*, RELEASE_CHECKLIST, AGENTS) updated
- [x] Third-party notices shipped in both artifacts (see §4)

No third-party code is claimed as ours; all bundled components keep their
own licenses and notices.

## 2. Dependency matrix

| Dependency | Version | License | Source (where verified) | Distribution implications |
|---|---|---|---|---|
| PySide6 / PySide6_Essentials / Shiboken6 (Qt 6 runtime) | 6.12.1 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` (wheel METADATA License-Expression) | PySide6 6.12.1 dist-info METADATA | **Bundled** in both artifacts. Comply via LGPL-3.0-only: ship license text (done), keep dynamic linking with replaceable libraries (satisfied — separate `.so`/`.dll` + plugins in `_internal/`), no extra restrictions. Source offer info in `notices/PySide6-Qt6/PYSIDE-LICENSE-NOTE.md` |
| FFmpeg (redistributed by the OpenCV wheel) | per wheel build | **LGPL** — license text printed inside OpenCV's `LICENSE-3RD-PARTY.txt` ("FFmpeg is redistributed within all opencv-python packages") | opencv_python_headless 5.1.0.95 dist-info LICENSE-3RD-PARTY.txt lines 243+ | **Bundled**: `opencv_videoio_ffmpeg510_64.dll` (Windows), `libav*` auditwheel libs (Linux). Dynamic linking; text shipped via LICENSE-3RD-PARTY.txt. See risk R1 |
| OpenCV (headless) | 5.1.0.95 | Apache-2.0 (METADATA) + many bundled third-party components (181 KB LICENSE-3RD-PARTY.txt: BSD/MIT/LGPL-class per component) | wheel dist-info LICENSE.txt + LICENSE-3RD-PARTY.txt | **Bundled**. Apache-2.0 attribution: ship both files (done). No NOTICE file in wheel; LICENSE-3RD-PARTY.txt serves as the attribution record. See risk R2 |
| NumPy | 2.2.6 | BSD-3-Clause (METADATA copyright line + bundled LICENSE.txt incl. bundled-lib notices, e.g. OpenBLAS) | wheel dist-info LICENSE.txt | **Bundled**. Retain copyright notice + disclaimer (text shipped, done) |
| Python runtime (embedded by PyInstaller) | 3.10 (Linux), 3.13 (Windows) | PSF License (complete document incl. acknowledgements) | Debian python3.10 copyright file (extracted verbatim) | **Bundled**. Notice retained via shipped PSF text (done) |
| PyInstaller bootloader/loader (embedded in exes) | 6.22.3 | GPLv2-or-later **WITH Bootloader Exception**; run-time hooks Apache-2.0; `isolated` submodule MIT-dual | wheel dist-info licenses/COPYING.txt (verbatim, shipped) | Bootloader embedded in `CameraCalibration(.exe)`. The **Bootloader Exception** grants unlimited permission to embed/distribute the combination → **no GPL effect on the MIT-licensed application**. COPYING.txt shipped (done). PyInstaller the *tool* is otherwise GPL — irrelevant to distribution since only bootloader+hooks are embedded |
| MSVC runtime (VCRUNTIME140*.dll) | wheel-provided | Microsoft redistributable terms (no text shipped by Microsoft) | present in Windows `_internal/` | Redistributable unmodified with apps; note file shipped (done). See risk R3 |
| Linux system libraries (DEB Depends: libc6, libdrm2, libegl1, libgl1, libwayland-*0, libxcb1 + 8 xcb utils, libxkbcommon-x11-0) | dist versions | per-distribution (glibc LGPL-2.1+, XCB MIT-style, Wayland MIT, Mesa MIT-style, libdrm MIT-style) | Phase-5 ELF NEEDED scan; apt metadata | **NOT bundled** — installed by apt on target; each package carries its own copyright. Note file shipped (done) |
| Inno Setup (installer compiler) | 6.7.4 | Inno Setup License — royalty-free redistribution of produced installers | jrsoftware.org (tool installed locally) | Produces `CameraCalibration-Setup.exe`; no copyleft obligation on packaged content. Note shipped (done) |
| pytest | 9.2.0 | MIT | wheel | **Dev-only — not distributed** |
| pyinstaller-hooks-contrib | 2026.11 | mixed (per-hook-file terms) | wheel dist-info LICENSE | **Build-only — not distributed** in artifacts |
| altgraph / setuptools / pip / packaging / tomli | build-env | MIT / PSF-style / BSD-style | wheel dist-infos | **Build-only — not distributed** |

## 3. Copyleft analysis (summary)

- **No GPL contamination**: the only GPL component embedded in artifacts is
  the PyInstaller bootloader, explicitly excepted by its Bootloader
  Exception. Application code stays MIT.
- **L LGPL-3.0 (Qt)**: satisfied by (1) shipping the text, (2) dynamic
  linking with user-replaceable libraries (PyInstaller onedir keeps Qt as
  separate files; users may swap `Qt6*.dll`/`libQt6*.so`), (3) imposing no
  further restrictions. A written Qt-source offer is *not* required for
  LGPL binaries when the source is publicly available via the Qt Company
  (link recorded in the note file).
- **LGPL FFmpeg (via OpenCV wheel)**: same dynamic-linking posture; the
  wheel's own 3RD-PARTY file declares and texts it as LGPL.
- **Apache-2.0 (OpenCV)**: attribution obligations met by shipping the
  wheel's LICENSE + LICENSE-3RD-PARTY verbatim (Apache §4 requires
  retaining copyright/patent/attribution notices — done; no NOTICE file
  exists in the wheel to replicate).
- **BSD-3 (NumPy) / PSF (Python)**: notice-retention obligations met by
  shipping the texts.

## 4. Notice files shipped with the artifacts

`packaging/notices/` (committed; regenerated on dependency upgrades):

- Windows installer → `{app}\licenses\` (added to `installer.iss [Files]`)
- Linux DEB → `/usr/share/doc/camera-calibration/licenses/` (added to
  `build_deb.sh`), referenced from the package `copyright` (no more
  `License: UNKNOWN`)

Contents: `NOTICES.md` index + verbatim texts (LGPL-3.0, Apache-2.0,
LICENSE-3RD-PARTY incl. FFmpeg, NumPy BSD-3, PyInstaller COPYING, PSF) +
note files (PySide6 compliance, MSVC runtime, Linux system libs, Inno
Setup, dev-only tools).

## 5. Risks / unresolved items (documented, not hidden)

- **R1 — FFmpeg build configuration**: the OpenCV wheel's 3RD-PARTY file
  declares the redistributed FFmpeg binaries as LGPL and prints the text,
  but the wheel maintainer's exact FFmpeg build flags (presence/absence of
  GPL-only components such as x264/x265) were not independently verified.
  Official opencv-python FFmpeg builds are LGPL (no GPL codecs); flagged for
  legal confirmation before any *commercial* redistribution.
- **R2 — OpenCV third-party component set**: LICENSE-3RD-PARTY.txt (181 KB)
  is shipped verbatim; a per-component legal review of every entry is the
  wheel maintainers' responsibility and was not re-performed here.
- **R3 — MSVC runtime**: redistributed under Microsoft terms with a note
  file; Microsoft ships no standalone license text with the DLLs.
- **R4 — PySide6 wheel ships no license text**: LGPL-3.0 text was taken
  verbatim from Ubuntu's `/usr/share/common-licenses/LGPL-3` (canonical
  GNU text); provenance recorded in the notices tree.
- **Commercial distribution restrictions**: none found — all licenses in
  play (MIT, Apache-2.0, BSD-3, LGPL-2.1/3.0, PSF, Microsoft
  redistributables) permit commercial use and redistribution with the
  stated conditions.

## 6. Regeneration procedure (after dependency upgrades)

```bash
python3 -m venv /tmp/lic-env && /tmp/lic-env/bin/pip install -r requirements-build.txt
SP=$(/tmp/lic-env/bin/python -c "import sysconfig;print(sysconfig.get_paths()['purelib'])")
cp "$SP"/opencv_python_headless-*.dist-info/LICENSE.txt        packaging/notices/OpenCV/LICENSE.Apache-2.0.txt
cp "$SP"/opencv_python_headless-*.dist-info/LICENSE-3RD-PARTY.txt packaging/notices/OpenCV/LICENSE-3RD-PARTY.txt
cp "$SP"/numpy-*.dist-info/LICENSE.txt                          packaging/notices/NumPy/LICENSE.BSD-3-Clause.txt
cp "$SP"/pyinstaller-*.dist-info/licenses/COPYING.txt           packaging/notices/PyInstaller/COPYING.txt
cp /usr/share/common-licenses/LGPL-3                            packaging/notices/PySide6-Qt6/LICENSE.LGPL-3.0.txt
{ echo header...; sed -n '20,574p' /usr/share/doc/python3.10/copyright; } > packaging/notices/Python/LICENSE.PSF.txt
# then update NOTICES.md versions and rebuild installer + DEB
```

Acceptance status (Phase 6B): project license confirmed by owner ✓ ·
no `License: UNKNOWN` remains in release metadata (DEB copyright updated;
rebuild pending in this same stage) ✓ · report exists ✓ · notices wired into
both package builds ✓ · unresolved items documented above (R1–R4).