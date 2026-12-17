# Phase 6A — Initial Repository and Release Audit

Date: 2026-12-16 · Branch: `main` @ `4f595bc` (clean tree, no remotes)
Scope: read-only audit before any Phase 6 implementation.

> Note: the Phase 6 task header names the repository `stereo-calibration-framework`;
> the local repository has **no remote configured** and the working directory is
> `camera calibration/Qwen4-35B`. No rename/remote action taken — pending owner decision.

## 1. Verified current state

| Item | State | Evidence |
|---|---|---|
| Git history | `075b341 → 6d6cbd1 → 4ea5afd → 394b683 → b234fb6 → 3bd029c → 4f595bc`, clean tree | `git log`, `git status` |
| Test baseline | **172 collected** (last full run: 172 passed) | `pytest --collect-only`, Phase 5 run |
| Linux bundle | present; provenance commit `3bd029c`, built 2026-12-15T12:39:30Z | `dist/linux/.../version_info.json` |
| Windows bundle | present; provenance commit `3bd029c`, built 2026-12-15T12:39:47Z | `dist/windows/.../version_info.json` |
| Bundle vs app code | consistent — no app-code changes since `3bd029c` (Phases 5 touched packaging/docs only) | `git diff 3bd029c..HEAD -- app/ main.py` = empty |
| Windows installer | `releases/CameraCalibration-Setup.exe` 73,597,448 B, sha256 `40dadcec…7fcc2db` | Phase 5 validation |
| Linux DEB | `releases/camera-calibration.deb` 109,161,402 B, sha256 `f268f6a4…3ffa9404da52` | Phase 5 validation |
| Test artifacts | `CameraCalibration-Setup-1.0.1-TEST.exe`, `camera-calibration-1.0.1-test.deb` (clearly labelled, gitignored dir) | `ls releases/` |
| Frozen self-checks | 4/4 on both bundles (re-run after Phase 5) | Phase 5 logs |
| Atomic persistence | `app/util/atomicio.py` + tests (`test_atomic_writes.py`, `test_persistence_safety.py`) | suite |
| Golden regression | `tests/golden/` + real-data sha256 manifest, guarded by `test_regression_golden.py` / `test_baseline_real_results.py` | suite |
| Version metadata | `app/version.py` = single source (1.0.0); installer/DEB scripts read it; bundle `version_info.json` records commit+UTC | scripts |
| Camera backends | Windows `[CAP_DSHOW, CAP_MSMF]`, Linux `[CAP_V4L2]`, macOS AVFoundation; FFMPEG compiled in | `app/core/camera_manager.py:104-112` |
| CI | **none** (no `.github/`, no remotes, no `gh` auth assumed) | directory/git inspection |
| README | **does not exist** | `ls *.md` |
| LICENSE | **does not exist**; DEB copyright honestly states `License: UNKNOWN` | repo inspection |
| Physical hardware (inventory) | **Integrated Camera: Present OK** (Windows PnP). **See3CAM_CU30: PnP-registered but NOT present** (Status Unknown). iGS612: not found. AXIS Q8752-E: not found (network device; not probed). WSL: no `/dev/video*`. | `Get-PnpDevice`, `ls /dev/video*` |

## 2. Audit matrix

| Area | Current status | Remaining work | Risk |
|---|---|---|---|
| Licensing | No project license anywhere; DEB copyright `License: UNKNOWN` (honest placeholder); pyproject has no `license` field | Owner must choose license (6B blocks external redistribution); then LICENSE file + pyproject + DEB copyright + docs consistency | **High** — blocks release; also Qt LGPL compliance statements needed regardless |
| Dependencies | Exact pins verified in 4 clean envs (Phase 3); DEPENDENCIES.md matrix; headless=release pin decision | Dependency **license** audit (Python + bundled natives: Qt6 LGPL-3, OpenCV Apache-2.0, NumPy BSD/MIT-ish, PySide6, PyInstaller GPL-with-bundling-exception, Inno Setup; system libs) + notices in packages | Medium — redistribution compliance |
| Windows CI | None | Workflow for windows runner (py 3.10/3.13 matrix); **cannot be executed here** (no remote/account) — provide file + locally validated equivalent steps | Medium — unverified until first push |
| Linux CI | None | Workflow for ubuntu-22.04 runner (same matrix); same execution caveat | Medium |
| Windows packaging | Installer validated end-to-end (install/upgrade/uninstall, data preservation, registry, version resource) | `build_windows.ps1` **exit-code gap** (native cmd failures don't fail the script); determinism not claimed (correctly); artifact integrity via checksums (6D) | Low-Medium |
| Linux packaging | DEB validated end-to-end (incl. dep resolution, launcher gate, purge data preservation) | Same checksum/manifest work (6D); staging-on-/tmp rationale documented | Low |
| Code signing | Unsigned (documented); no certs, no keys anywhere | Optional signing scripts reading credentials from env/secure store only; `signtool verify` + `sha256sum -c` + optional GPG manifest signing procedures; unsigned status stays explicit | Medium — SmartScreen/apt warnings persist until signed |
| Hardware validation | Automated camera coverage = mocked discovery/capture tests only; **no physical validation ever recorded**; Integrated Camera available now; See3CAM_CU30 absent; iGS612/AXIS absent | Live capture tests on Integrated Camera (DSHOW+MSMF) if owner approves (webcam privacy); matrix for See3CAM/iGS612/AXIS with procedures + report template; results recorded only when actually tested | **High for claims** — never mark passed without evidence |
| Release documentation | BUILD_*, INSTALL_*, RELEASE_CHECKLIST, DEPENDENCIES, AGENTS all current for Phases 1-5 | README.md (missing); PHASE6_REPORT.md; HARDWARE_VALIDATION.md; DEPENDENCY_LICENSE_REPORT.md; SHA256SUMS + RELEASE_MANIFEST.json; final release-gate table + decision | Medium |

## 3. Build-script safety review (6D pre-check)

| Script | Clean scope | Failure → nonzero exit | Notes |
|---|---|---|---|
| `packaging/build_linux.sh` | PyInstaller `--clean` on workpath/dist only; venv under `build/` | **OK** (`set -euo pipefail`) | |
| `packaging/build_windows.ps1` | PyInstaller `--clean`; venv under `build\venv-windows` | **GAP**: no `$LASTEXITCODE` checks after pip/PyInstaller (EAP=Stop does not fail on native commands) | Fix in 6D |
| `packaging/windows/build_installer.ps1` | none destructive | **OK** (checks ISCC exit; throws on missing bundle/version) | |
| `packaging/linux/build_deb.sh` | `rm -rf` only on `/tmp` staging | **OK** (`set -euo pipefail` + explicit checks) | Staging on /tmp required (drvfs 0777 breaks dpkg) |

No script touches user data directories (`results/`, `%LOCALAPPDATA%`, XDG) — verified by inspection.

## 4. Reproducibility status (honest baseline)

- Build **inputs** are pinned and recorded (requirements-build.txt; `version_info.json`: commit, UTC timestamp, OS, Python/PyInstaller/OpenCV/NumPy/PySide6 versions).
- Bundle/installer/DEB **contents** are deterministic in structure; **bit-for-bit reproducibility is NOT claimed and NOT verified** (PyInstaller embeds timestamps/paths; no independent double-build comparison performed).
- Artifact integrity is therefore established via **SHA-256 checksums** (to be formalized in 6D: `releases/SHA256SUMS`, `releases/RELEASE_MANIFEST.json`).

## 5. Decisions required from the project owner (blocking)

1. **License** for the project (no ownership/licensing intent is discoverable in the repo — per Phase 6B rules this must not be invented). Candidates: MIT / Apache-2.0 / BSD-3-Clause / proprietary (all rights reserved).
2. **CI hosting**: no git remote and no GitHub account/auth exist in this environment. GitHub Actions workflow file can be authored and the exact steps are locally validated, but a green CI run requires a hosted remote the owner controls.
3. **Hardware validation scope**: Integrated Camera (webcam) is present — may live capture tests run on it (webcam privacy indicator)? Can the See3CAM_CU30 be physically connected during this session? iGS612 / AXIS Q8752-E availability?

## 6. Protection rules acknowledged

Calibration math/detection/flags/schemas untouched; `X_LWIR = R_rel X_RGB + T_rel` convention preserved; no history rewrite; no test weakening; user data preserved (all install/upgrade/uninstall operations use seeded TEST data + SHA-256 manifests); no secrets/keys committed; **no publishing or artifact upload without explicit approval**.