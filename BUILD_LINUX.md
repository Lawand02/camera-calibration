# Building on Linux (Ubuntu/Debian x64)

Phase 4 produced a **PyInstaller onedir** build. Installers/packaging
(DEB/AppImage) come in later phases.

## Required environment

- Ubuntu/Debian x64 (built & validated on WSL2, kernel 6.18, Python 3.10.12).
- `python3` ≥ 3.10 with `python3-venv` available.
- `git` (the build records the commit hash in `build/version_info.json`).
- No compiler or system dev packages are needed for the build itself;
  PyInstaller wheels are prebuilt.

## Dependency installation (handled by the build script)

The script creates an **isolated** build venv (`build/venv-linux/`) and
installs the exact Phase-3 pins from `requirements-build.txt`
(PySide6 6.12.1, numpy 2.2.6, opencv-python-**headless** 5.1.0.95,
pyinstaller 6.22.3). It never touches the system Python or the dev `venv/`.

## Build

```bash
bash packaging/build_linux.sh
```

Output overrides (optional):

```bash
BUILD_VENV=/tmp/cc-build WORK=/tmp/pyi-work DIST=dist/linux bash packaging/build_linux.sh
```

What the script does:

1. create/refresh the isolated build venv + `pip install -r requirements-build.txt`
2. `packaging/make_icons.py` → `assets/icon.png`, `assets/icon.ico`
3. `packaging/make_version_info.py build/version_info.json` (app version,
   commit, UTC timestamp, build OS, Python/PyInstaller/OpenCV/NumPy/PySide6)
4. `python -m PyInstaller packaging/linux/camera_calibration.spec
   --distpath dist/linux --workpath build/pyinstaller/linux --clean --noconfirm`

## Output

```
dist/linux/CameraCalibration/
    CameraCalibration          <- executable (~3 MB)
    _internal/                 <- Qt6, OpenCV(headless), NumPy, Python runtime,
                                  assets/, golden/ fixtures, version_info.json
```

Total ~383 MB. The bundle contains **no** dev content (tests/, tools/,
experiments/, samples/, img/, results/, venv/, .git are excluded by the spec).

## Smoke-test / validation commands

```bash
dist/linux/CameraCalibration/CameraCalibration --version
dist/linux/CameraCalibration/CameraCalibration --diagnostics
dist/linux/CameraCalibration/CameraCalibration --smoke-test   # exit 0 = OK
dist/linux/CameraCalibration/CameraCalibration --self-check   # golden persistence regression
```

`--self-check` validates the **bundled** calibration/persistence code against
the golden fixtures (K, D, rvecs, tvecs, R, T, errors, round-trips, history
archiving) and probes the resolved data/log/config/cache directories.

Data locations (frozen, XDG): `~/.local/share/CameraCalibration` (data),
`~/.local/state/CameraCalibration` (logs), `~/.config/CameraCalibration`,
`~/.cache/CameraCalibration`. Override with `CAMCAL_RESULTS_DIR` or
`--results-dir` (the argument wins). Nothing is ever written inside the
bundle directory.

## External runtime dependencies (provided by the OS — NOT bundled)

The xcb platform plugin (real desktop GUI) needs these system libraries:

```
libxcb1 libxcb-util1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4
libxcb-keysyms1 libxcb-shape0 libxcb-render-util0 libxcb-xkb1
libxkbcommon0 libegl1 libgl1 libfontconfig1 libdbus-1-3
```

Typical one-liner on Ubuntu/Debian:

```bash
sudo apt install -y libxcb-util1 libxkbcommon-x11-0 libxcb-cursor0 \
    libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-render-util0 \
    libegl1 libfontconfig1 libdbus-1-3
```

The **offscreen** platform plugin and all CLI modes (`--version`,
`--diagnostics`, `--smoke-test`, `--self-check`) need no X11 libraries.

## Common Qt/PyInstaller issues on Linux

- Build warnings `Library not found: libxcb-util.so.1 / libxkbcommon-x11.so.0`
  are **expected** on minimal systems: they are OS-provided xcb plugin
  dependencies (see above). They do not affect offscreen/CLI use, and we do
  not bundle system libraries on purpose.
- `warn-*.txt` entries for `_winapi`, `_winreg`, `msvcrt`, `nt`, `_scproxy`,
  `java`, etc. are other-platform/Jython modules — harmless.
- Qt plugins land in `_internal/PySide6/Qt/plugins/` (platforms/,
  imageformats/, styles/) — collected automatically by PyInstaller's
  PySide6 hooks; no manual `--add-data` needed.

## Known limitations

- Validated on WSL2 only in this environment; a bare-metal Ubuntu/Debian
  desktop run (xcb GUI) is still pending manual testing.
- No physical camera testing (WSL has no `/dev/video*`).
- No code signing / AppImage / DEB yet (later phases).