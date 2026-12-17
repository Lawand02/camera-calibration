# Phase 6 Report — Release Engineering, CI/CD, Licensing & Hardware Validation

Date: 2026-12-17 · Branch: `phase6-release-engineering` (7 commits + this
report; `main` remains at Phase 5 `4f595bc` — merge requires owner approval)
· Version: 1.0.0 · Bundle commit: `3bd029c` (app code unchanged since)

## Release decision

> ## CONDITIONALLY READY
>
> Software, packaging, regression and licensing requirements are verified
> (table below). The following **explicitly identified external
> requirements** remain and block a "READY FOR RELEASE" claim:
>
> 1. **CI not executed** — workflows are authored, YAML-validated and mirror
>    locally validated procedures, but this environment has no git remote /
>    CI account. First green run requires the owner to push to GitHub.
> 2. **Hardware matrix incomplete** — only the Windows Integrated Camera was
>    physically tested (recorded). See3CAM_CU30 (registered but not
>    connected), iGS612, AXIS Q8752-E and Linux V4L2 hardware remain
>    PENDING with procedures + recording template. Camera support may only
>    be claimed as far as recorded.
> 3. **Artifacts UNSIGNED** — no certificate exists in this environment;
>    signing scripts + procedures are provided and tested in skip/require
>    modes; unsigned status is explicit in the manifest and docs.
> 4. **Debian 12+ untested** — expected compatible (measured glibc floor
>    2.35) but all Linux validation was on Ubuntu 22.04.5.
>
> Nothing was published, tagged or uploaded (per the no-publish rule).

## Final validation table

| Validation | Result | Evidence |
|---|---|---|
| Calibration regression | **PASS** | 172 passed (Linux) / 170+2 skipped (Windows); golden fixtures + real-data sha256 manifest **byte-unchanged** (`git diff 4f595bc..HEAD -- tests/golden tests/baseline` empty); `app/`, `main.py`, `tests/` **zero diff across all of Phase 6** |
| JSON/NPZ compatibility | **PASS** | Schemas untouched (zero-diff proof above); golden round-trip tests in suite; frozen `--self-check` 4/4 both platforms |
| Linux tests | **PASS** | 172 passed — Ubuntu 22.04.5 / WSL2, py3.10.12, opencv-headless 5.1.0.95, pytest 9.2.0 (gate run 90.97 s) |
| Windows tests | **PASS** | 170 passed + 2 skipped (POSIX permission tests, by design) — py3.13.7, opencv-headless 5.1.0.95, pytest 9.2.0, clean throwaway venv (gate run 118.54 s) |
| Frozen Linux application | **PASS** | `--self-check` 4/4 exit 0 (gate run); Phase 5: `--version`/`--diagnostics`/`--smoke-test` green, XDG dirs, env-override, unicode |
| Frozen Windows application | **PASS** | `--self-check` 4/4 exit 0 (gate run); Phase 5: full CLI battery, LOCALAPPDATA dirs, version resource (PowerShell-verified) |
| Linux DEB | **PASS** | Revalidated after 6B rebuild: install (`ii 1.0.0`) → CLI battery → upgrade (`ii 1.0.1`) → purge; notices shipped; `License: MIT`; `dpkg-deb --info/--contents` OK; hash `8f4e6a97…` |
| Windows installer | **PASS** | Revalidated after 6B rebuild: silent install → layout + all-users Start Menu + registry → CLI battery → upgrade (DisplayVersion 1.0.0→1.0.1) → uninstall (dir/shortcuts/registry gone); notices in `{app}\licenses`; hash `2953a243…` |
| User-data preservation | **PASS** | SHA-256 manifests of seeded TEST data **identical** after install, upgrade, and uninstall (Windows) / purge (Linux), both phases 5 and 6B revalidation; structural guarantees: data outside `{app}`, DEB has no maintainer scripts |
| Licensing | **PASS** | Owner-confirmed **MIT** (2026-12-16): `LICENSE` + pyproject + DEB copyright + docs consistent; no `License: UNKNOWN` remains in release metadata |
| Dependency notices | **PASS** | `packaging/notices/` shipped in both artifacts: verbatim texts from the exact pinned wheels (Qt/PySide6 LGPL-3.0, OpenCV Apache-2.0 + LICENSE-3RD-PARTY incl. FFmpeg LGPL, NumPy BSD-3, PyInstaller COPYING w/ Bootloader Exception, PSF) + notes (MSVC runtime, system libs, Inno Setup, dev-only); audit: `DEPENDENCY_LICENSE_REPORT.md` (risks R1–R4 documented, none blocking) |
| Code signing | **UNSIGNED (documented)** | No certificate in environment; `sign_release.ps1` / `sign_manifest.sh` optional, env-credential-only (no secrets in git), tested skip-mode exit 0 + require-mode exit 2; procedures + verification commands in `RELEASE_CHECKLIST.md` §7; manifest states UNSIGNED |
| CI/CD | **AUTHORED — NOT EXECUTED** | `.github/workflows/tests.yml` (2 OS × py 3.10–3.13, matrix justified by PyPI wheel tags) + `linux-package.yml` (bundle→DEB→install→purge-preservation); YAML-validated; steps mirror locally validated clean-env runs; activation = push to owner's GitHub remote |
| Physical cameras | **PARTIAL** | **Tested & recorded (2026-12-17)**: Windows Integrated Camera — DirectShow 7.55 fps @1920×1080 (interval jitter 0.16, stable), MediaFoundation 25.64 fps (bursty, jitter 1.30), 3/3 probed resolutions genuinely supported, 0 failed reads, release/reconnect ok, graceful no-device handling; WSL V4L2 graceful-failure path recorded. **PENDING**: See3CAM_CU30, iGS612, AXIS Q8752-E (RGB+LWIR independence + dimension-mismatch checks), Linux V4L2 hardware. Evidence: `hardware-reports/*.json`, `HARDWARE_VALIDATION.md` |

## Stage summaries (files · decisions · tests · open issues)

### 6A — Audit (`148b533`)
`PHASE6_INITIAL_AUDIT.md`. Verified git/artifacts/bundles/172-test
baseline; found: `build_windows.ps1` exit-code gap, no LICENSE/README/CI,
hardware inventory (Integrated Camera present; See3CAM_CU30 registered but
absent; iGS612/AXIS absent; no WSL `/dev/video*`). Owner asked about the
three blocking decisions (license, CI hosting, hardware scope) — answered:
MIT, GitHub Actions, test Integrated Camera now.

### 6B — Licensing & notices (`cb5f808`)
`LICENSE` (MIT), pyproject field, `packaging/notices/` (9 components,
verbatim texts), installer/DEB wiring, MIT DEB copyright,
`DEPENDENCY_LICENSE_REPORT.md`, doc consistency. **Found & fixed**:
`build_deb.sh` kept a STALE artifact when the output `.deb` pre-existed
(rebuilt hashes matched Phase 5 exactly — that's how it was caught); now
always replaces. All 4 artifacts rebuilt and **fully revalidated** on both
platforms (install/CLI/upgrade/uninstall-purge + SHA-256 data identical).
Open: risks R1–R4 (FFmpeg build-config verification depth, OpenCV
component-set review, MSVC note-only, PySide6 text provenance) — documented,
none blocking internal distribution.

### 6C — CI (`e3e3591`)
`.github/workflows/tests.yml` + `linux-package.yml`. Matrix decision:
py 3.10/3.11/3.12/3.13 — justified by PyPI wheel tags (PySide6
`cp310-abi3`, opencv-headless `cp37-abi3`, numpy `cp310`–`cp313`; 3.14+
excluded, no pins). Least privilege (`contents: read`), pip caching, junit
uploads, no secrets, no publishing. Open: **not executed** (no remote).

### 6D — Packaging integrity (`621ac99`)
`build_windows.ps1`: explicit `$LASTEXITCODE` checks (venv/pip/icons/
metadata/PyInstaller) + final exe existence check; `build_linux.sh`: exe
existence check; `packaging/make_release_manifest.py` → `releases/
SHA256SUMS` + `RELEASE_MANIFEST.json` (version, commit, UTC timestamps,
toolchain versions, sizes, SHA-256; verified: no private paths/credentials;
`sha256sum -c` OK). Bit-for-bit reproducibility **not claimed** (PyInstaller
embeds timestamps/paths) — integrity via checksums + recorded provenance.

### 6E — Signing assessment (`b9524d3`)
`packaging/windows/sign_release.ps1` (store-based Authenticode via
`CC_SIGN_THUMBPRINT`/`CC_SIGN_SUBJECT`/`CC_SIGN_TIMESTAMP`; signs inner exe
+ installer in documented order; verification pass; **no secrets in git**) +
`packaging/linux/sign_manifest.sh` (GPG detached signatures of integrity
files via `CC_GPG_KEY`; checksum≠signature distinction; APT repo signing
explicitly NOT introduced). Both tested: skip-mode exit 0 with exact
UNSIGNED reporting; `-Require`/`--require` exit 2. Fixed a repo-root path
bug during testing. `RELEASE_CHECKLIST.md` §7 documents the architecture.

### 6F — Hardware validation (`f246ee2`)
`tools/hardware_camera_test.py` (cv2-level probe; resolution read-back,
measured FPS + interval stability, release/reconnect, graceful
unavailability; JSON reports). **Recorded** Integrated Camera results (both
backends — see table) + WSL V4L2 graceful path; evidence committed in
`hardware-reports/`. `HARDWARE_VALIDATION.md`: recorded results, PENDING
matrix, repeatable manual procedures (Windows DSHOW/MSMF, Linux V4L2,
See3CAM, iGS612, AXIS incl. RGB/LWIR independence + non-identical-dimension
checks), recording template, privacy notes. App backend preference left
UNCHANGED (protection rules); the "MSMF ~3.4× faster at 1080p" finding is
recorded as knowledge only.

### 6G — Documentation (`77b4e30`)
`README.md` (new: platforms, Python support honestly split, backends,
calibration limitations — 95-vs-99.5 mm finding + FIX_K3 recommendation,
known issues, data/backup/upgrade/uninstall, verification commands, docs
map); AGENTS.md Phase 6 entry; DEPENDENCIES 3.11/3.12 row (wheel tags
verified, CI includes, not executed); INSTALL docs ↔ HARDWARE_VALIDATION
cross-links; RELEASE_CHECKLIST CI step.

### 6H — Final gate (this report)
Gate runs: Linux suite **172 passed**; Windows native suite **170 passed +
2 skipped** (clean py3.13.7 venv, headless cv2, removed afterwards); frozen
self-checks **4/4 exit 0 both platforms**; artifact checksums **OK** (both
artifacts unchanged since the 6B revalidation); zero-diff proofs for
`app/`, `main.py`, `tests/`, golden fixtures and the real-data manifest.

## Release artifacts (releases/ — gitignored, never committed)

| Artifact | Size | SHA-256 |
|---|---|---|
| `CameraCalibration-Setup.exe` | 73,647,641 B | `2953a2433316c87faf7f9fcc378110e8d62116fed2102a256a69ce595f232ee1` |
| `camera-calibration.deb` | 109,213,970 B | `8f4e6a97a04166e6613d75265c8734742f8d90d368be84b86fcbc3834ff2bbf6` |

Plus test-labelled upgrade artifacts (`…-1.0.1-TEST.exe`,
`camera-calibration-1.0.1-test.deb`), `SHA256SUMS`, `RELEASE_MANIFEST.json`.

## Protection-rules compliance statement

- Calibration mathematics, detection, flags, object points, reprojection,
  stereo geometry and JSON/NPZ schemas: **untouched** (zero-diff proof).
- Git history: no amends/rewrites; 7 additive commits on a dedicated branch.
- Tests: none weakened or skipped-to-green (the 2 Windows skips are the
  documented POSIX-by-design skips present since Phase 3).
- User data: all install/upgrade/uninstall operations used seeded TEST data
  with SHA-256 manifests; real datasets untouched; no package operation can
  reach user data (structural guarantees verified).
- No secrets, keys or certificates committed; signing is env/store-based.
- Nothing published, tagged or uploaded.

## Recommended next steps (owner actions)

1. Review + merge `phase6-release-engineering` → `main` (explicit approval).
2. Push to a GitHub remote → first CI run (workflows ready; expect the
   linux-package job to exercise the full pipeline on ubuntu-22.04).
3. Hardware session: connect See3CAM_CU30 (and iGS612/AXIS if available),
   run the §3 procedures, record results in HARDWARE_VALIDATION.md.
4. Optional: acquire a code-signing certificate, sign, re-run checksums.
5. Optional: one Debian 12+ validation run to close the last platform gap.