# Installing on Linux (amd64)

## Requirements (evidence-based)

- **glibc ≥ 2.35** — measured floor: a full ELF scan of the bundle shows the
  bundled Qt/OpenCV libraries reference `GLIBC_2.35` symbols.
  → **Ubuntu 22.04+ or Debian 12+**. Ubuntu 20.04 / Debian 11 (glibc 2.31)
  are **not supported**.
- **Tested on**: Ubuntu 22.04.5 LTS (glibc 2.35), amd64 — including WSL2 with
  WSLg (GUI launched successfully under WSLg).
- Debian 12+ is expected to work (same glibc ABI family) but was **not tested**.

## Installation

```bash
sudo apt install ./camera-calibration.deb        # resolves dependencies automatically
# or:
sudo dpkg -i camera-calibration.deb && sudo apt-get -f install
```

## Package contents

| Path | Contents |
|---|---|
| `/opt/camera-calibration/` | PyInstaller onedir bundle (executable + `_internal/`) |
| `/usr/bin/camera-calibration` | launcher (forwards arguments, preserves environment) |
| `/usr/share/applications/camera-calibration.desktop` | desktop entry |
| `/usr/share/icons/hicolor/256x256/apps/camera-calibration.png` | application icon |
| `/usr/share/doc/camera-calibration/` | copyright, changelog, `licenses/` (third-party notices) |

**License**: the project is **MIT** licensed (repository `LICENSE`).
Third-party license texts (Qt/PySide6 LGPL-3.0, OpenCV Apache-2.0 + bundled
components incl. FFmpeg, NumPy BSD-3-Clause, Python PSF, PyInstaller
GPLv2-with-Bootloader-Exception, plus notes for MSVC runtime / system
libraries / Inno Setup) ship in
`/usr/share/doc/camera-calibration/licenses/` — see `NOTICES.md` there.
Full audit: `DEPENDENCY_LICENSE_REPORT.md`.

## Runtime dependencies (inspected, not guessed)

Determined by scanning the `NEEDED` entries of **every ELF file** in the
bundle and mapping each OS-provided soname to its Ubuntu 22.04 package
(`dpkg -S` / `apt-cache`):

```
libc6, libdrm2, libegl1, libgl1, libwayland-client0, libwayland-cursor0,
libwayland-egl1, libwayland-server0, libxcb1, libxcb-cursor0, libxcb-icccm4,
libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0,
libxcb-util1, libxcb-xkb1, libxkbcommon-x11-0
```

Bundled by PyInstaller (no OS package required): Python, Qt 6, OpenCV
(+ffmpeg), NumPy, `libstdc++`, `libgcc_s`, `libfontconfig`.

The X11/Wayland/GL libraries are needed only by the **graphical** session.
CLI modes (`--version`, `--diagnostics`, `--smoke-test`, `--self-check`) run
without them: the launcher enforces this split and prints an actionable
`apt install` hint listing the missing libraries when GUI libraries are absent.

Camera access (V4L2) needs **no extra packages** — it is a kernel interface,
and standard udev rules cover webcams.

## Where user data lives (XDG)

- `~/.local/share/CameraCalibration` — results (+ `history/`)
- `~/.local/state/CameraCalibration` — logs
- `~/.config/CameraCalibration`, `~/.cache/CameraCalibration`
- Override: `CAMCAL_RESULTS_DIR` or `--results-dir` (the argument wins).

## Upgrade

```bash
sudo apt install ./camera-calibration_NEW.deb    # or: sudo dpkg -i new.deb
```

The package ships **no maintainer scripts** — by design it can never modify or
delete anything under `$HOME`. Upgrade, removal and purge preserve user data
(validated with SHA-256 manifests).

## Remove / purge

```bash
sudo apt remove camera-calibration      # or: sudo apt purge camera-calibration
```

Removes `/opt/camera-calibration`, the launcher, desktop entry and icon.
User data under `~/.local/...` is **preserved** (verified: package removal
left the seeded data byte-identical).

## Validating an installation

```bash
dpkg -l camera-calibration
/usr/bin/camera-calibration --version
/usr/bin/camera-calibration --diagnostics
/usr/bin/camera-calibration --smoke-test     # exit 0
/usr/bin/camera-calibration --self-check     # exit 0, "SELF-CHECK: 4/4 passed"
dpkg-deb --info camera-calibration.deb
dpkg-deb --contents camera-calibration.deb
```

## Manual camera test procedure (hardware — never auto-validated)

1. `ls /dev/video*` — confirm the kernel exposes the device.
2. Launch the app → Camera tab → the V4L2 backend should enumerate the camera;
   select it, probe formats, preview, capture, switch resolution, capture again.
3. Permissions: the user must have access to `/dev/video0` (usually group
   `video`): check `groups` and `ls -l /dev/video*`.
4. See3CAM_CU30: if enumeration fails, check `dmesg`, try a direct USB port,
   and verify UVC compliance (`v4l2-ctl --list-devices`, if installed).
5. Disconnection: unplug during preview — expect a graceful error, no crash;
   closing the app releases the device.

WSL2 has no `/dev/video*` devices — hardware testing requires a real Linux
machine. Recorded results, the PENDING matrix (incl. the V4L2 graceful
no-device path) and the recording template: `HARDWARE_VALIDATION.md`.

## Known limitations

- amd64 only; tested on Ubuntu 22.04 only (Debian untested).
- No signed repository — manual `apt install ./file.deb`.
- No automatic updates.
- Some desktops may need a re-login before the icon/menu entry appears.