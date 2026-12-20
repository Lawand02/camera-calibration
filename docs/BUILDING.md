# Building from Source

Full build documentation: [BUILD_LINUX.md](../BUILD_LINUX.md) and
[BUILD_WINDOWS.md](../BUILD_WINDOWS.md) (root). This page is the index for
v1.0.0.

## Prerequisites

- Python ≥ 3.10 (validated: 3.10.12 Linux/WSL, 3.13.7 Windows)
- Linux: standard build tools; glibc ≥ 2.35 for the frozen bundle
  (Ubuntu 22.04+ / Debian 12+)
- Windows: PowerShell 5+; Inno Setup 6 for the installer
  (`packaging/windows/build_installer.ps1` locates ISCC automatically)

## Environment

```bash
python -m venv .venv
# Linux/macOS: . .venv/bin/activate   Windows: .venv\Scripts\activate
pip install -r requirements.txt       # runtime pins (exact tested versions)
pip install -r requirements-dev.txt   # + pytest (test suite)
pip install -r requirements-build.txt # + PyInstaller (frozen bundles)
```

Dependency rationale and the tested-version matrix:
[DEPENDENCIES.md](../DEPENDENCIES.md). Never install both OpenCV variants
in one environment (the pins use the headless build).

## Run & test

```bash
python main.py
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q   # 184 tests
python main.py --smoke-test    # headless startup/shutdown
python main.py --self-check    # golden persistence regression
```

Golden fixtures (`tests/golden/`) and the real-dataset baseline manifest
(`tests/baseline/`) pin pristine behavior — never regenerate them casually.
After an *intentional* recalibration run: `tools/update_baseline_manifest.py`.

## Frozen bundles

```bash
bash packaging/build_linux.sh                  # → dist/linux/CameraCalibration/
powershell -File packaging/build_windows.ps1   # → dist/windows/CameraCalibration/
```

Both scripts build in an isolated venv from `requirements-build.txt`,
generate `build/version_info.json` (version, commit, timestamp, toolchain
versions — consumed by `app/version.py` at runtime), run the frozen
`--smoke-test`/`--self-check` gate, and fail on any non-zero exit.

## Installers & packages

```bash
bash packaging/linux/build_deb.sh                        # → releases/camera-calibration.deb
powershell -File packaging\windows\build_installer.ps1   # → Inno Setup build
```

The DEB version and the installer's `MyAppVersion` both derive from
`app/version.py` (single source of truth — never hardcode versions in
packaging files). Third-party notices ship inside both installers
(`packaging/notices/`).

## Release metadata & signing

```bash
python packaging/make_release_manifest.py   # → releases/SHA256SUMS + RELEASE_MANIFEST.json
```

Optional signing (artifacts are unsigned by default):
`packaging/windows/sign_release.ps1`, `packaging/linux/sign_manifest.sh`
(see RELEASE_CHECKLIST.md §7).

## CI

`.github/workflows/tests.yml` (matrix: Ubuntu + Windows × Python
3.10–3.13, headless pytest with JUnit upload) and
`.github/workflows/linux-package.yml` (bundle → DEB → install → CLI
battery → purge data-preservation). Both are authored, YAML-validated and
mirror the locally validated procedures; they run on push/PR once a GitHub
remote exists (not yet executed at the time of writing).