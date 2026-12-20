# Installation Guide

Detailed per-OS instructions live in the root documents:
[INSTALL_WINDOWS.md](../INSTALL_WINDOWS.md) and
[INSTALL_LINUX.md](../INSTALL_LINUX.md). This page is the quick index for
v1.0.0.

## Prebuilt artifacts (v1.0.0)

| Artifact | Platform | Install |
|---|---|---|
| `CameraCalibration-Setup.exe` | Windows 10/11 x64 | Run the Inno Setup installer; choose per-user or all-users |
| `camera-calibration.deb` | Ubuntu 22.04+ / Debian 12+ amd64 | `sudo apt install ./camera-calibration.deb` |
| Frozen onedir bundle | Windows / Linux | Unzip/copy and run `CameraCalibration` (no installer needed) |

**All artifacts are unsigned** — expect a SmartScreen prompt (Windows) or
an unauthenticated-package warning (Linux). Verify integrity with the
published `SHA256SUMS`:

```bash
cd releases && sha256sum -c SHA256SUMS
```

After installation, verify the build itself:

```bash
CameraCalibration --version        # version + build commit/timestamp
CameraCalibration --smoke-test     # headless startup/shutdown, exit 0
CameraCalibration --self-check     # golden persistence regression, exit 0
CameraCalibration --diagnostics    # environment report (no user data)
```

## From source (any platform with Python ≥ 3.10)

```bash
git clone <repository-url>
cd camera-calibration
python -m venv .venv
# Linux/macOS: . .venv/bin/activate    Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Install **exactly one** OpenCV distribution (the pins use
`opencv-python-headless`; see DEPENDENCIES.md for the rationale and the
full-wheel alternative).

## Data locations

| | Windows | Linux |
|---|---|---|
| Data (results + history) | `%LOCALAPPDATA%\CameraCalibration\Data` | `~/.local/share/CameraCalibration` |
| Logs | `...\Logs` | `~/.local/state/CameraCalibration` |
| Config / Cache | `...\Config`, `...\Cache` | `~/.config/...`, `~/.cache/...` |

Override the results directory with `--results-dir PATH` (argument wins)
or the `CAMCAL_RESULTS_DIR` environment variable.

## Upgrade & uninstall

- **Upgrade:** installers/DEB replace program files only — user data,
  logs, config and result history survive (SHA-256-verified during the
  release process; see RELEASE_CHECKLIST.md).
- **Uninstall/purge:** removes program files, shortcuts and the registry
  entry; user data is **never** deleted automatically (the DEB has no
  maintainer scripts by design). Delete the data directories manually only
  if that is intended.
- **Backup:** copy the Data directory (results + `history/` archives). All
  writes are atomic; interrupted writes never corrupt existing results.