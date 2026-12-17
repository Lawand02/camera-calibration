# Release checklist

Process for cutting a release from the Phase-5 packaging pipeline.
Artifacts land in `releases/` (gitignored — never commit binaries).

## 0. Version consistency (single source of truth)

- [ ] `app/version.py` `__version__` is the ONLY version source; bump it in
      its own commit.
- [ ] Installer version is read from it by `packaging\windows\build_installer.ps1`
      (`INSTALLER_VERSION` env override is for TEST builds only).
- [ ] DEB version is read from it by `packaging/linux/build_deb.sh`
      (`DEB_VERSION` override is for TEST builds only).
- [ ] Bundle build metadata (`version_info.json`: commit + UTC timestamp)
      matches the app-code commit. If app code changed, rebuild the bundle
      FIRST — installers/DEB wrap the Phase-4 output and never rebuild it.
- [ ] License declarations consistent: `LICENSE` (MIT) == pyproject ==
      DEB copyright == docs; third-party notices in `packaging/notices/`
      current (regenerate after any dependency upgrade —
      `DEPENDENCY_LICENSE_REPORT.md` §6).
- [ ] About dialog (in-app) shows the expected version (it reads
      `app/version.py` at runtime).

## 1. Build

- [ ] `bash packaging/build_linux.sh` → `dist/linux/CameraCalibration/`
- [ ] `powershell -File packaging\build_windows.ps1` → `dist\windows\CameraCalibration\`
- [ ] `powershell -File packaging\windows\build_installer.ps1` → `releases\CameraCalibration-Setup.exe`
- [ ] `bash packaging/linux/build_deb.sh` → `releases\camera-calibration.deb`
- [ ] `python3 packaging/make_release_manifest.py` → `releases\SHA256SUMS`
      + `releases\RELEASE_MANIFEST.json` (version, commit, UTC timestamp,
      toolchain versions, per-artifact size + SHA-256; no private paths)

## 2. Regression (all must pass — never alter calibration values to pass)

- [ ] `QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q` → 172 passed
- [ ] CI green if the repo is hosted (`.github/workflows/tests.yml` matrix +
      `linux-package.yml`); otherwise run the equivalent steps locally in
      clean environments (both OpenCV variants not required simultaneously)
- [ ] Golden fixtures + real-data sha256 manifest unchanged
      (`tests/golden/`, `tests/baseline/real_results_manifest.json`)
- [ ] Frozen `--self-check` 4/4 on BOTH bundles (before packaging)

## 3. Package validation

- [ ] `dpkg-deb --info` / `--contents`: name `camera-calibration`, version,
      `amd64`, Depends list intact.
- [ ] Windows silent install: layout in `C:\Program Files\CameraCalibration`,
      all-users Start Menu group, registry key
      `HKLM\...\Uninstall\e9c26212-153d-4778-8261-a5ec38b91a1e_is1`
      (no braces around the GUID) with the correct `DisplayVersion`.
- [ ] Installed app on both platforms: `--version`, `--diagnostics`,
      `--smoke-test`, `--self-check` all exit 0.
- [ ] Windows exe version resource (ProductVersion/SpecialBuild) correct.

## 4. Data-preservation battery (SHA-256 evidence)

- [ ] Seed TEST data only (never real results): monocular
      `calibration.json` + `calibration.npz` + one `history/` file into the
      platform data dir.
- [ ] Manifest (`sha256sum`) → install → manifest → identical.
- [ ] Upgrade (Windows: same-AppId setup, e.g. a 1.0.1 test build;
      Linux: `dpkg -i` newer version) → manifest → identical;
      registered version updated (1.0.0 → 1.0.1).
- [ ] Uninstall (Windows) / purge (Linux) → manifest → identical.
- [ ] After Linux purge: `/opt/camera-calibration`, `/usr/bin/camera-calibration`,
      desktop entry and icon are gone; user data untouched.
- [ ] After Windows uninstall: app dir, Start Menu group and registry key gone.

## 5. Camera (manual — never claim support without hardware evidence)

- [ ] Run the manual camera procedure in `INSTALL_WINDOWS.md` /
      `INSTALL_LINUX.md` (DirectShow / MediaFoundation / V4L2 / See3CAM_CU30,
      discovery, capture, resolution switch, disconnection, resource release).
- [ ] Record backend(s), camera model, date and results in the release notes.

## 6. Distribute

- [ ] Verify artifact integrity: `cd releases && sha256sum -c SHA256SUMS`
      (must print OK for both artifacts); ship `RELEASE_MANIFEST.json`
      with the release.
- [ ] Record SHA-256 + size of both artifacts in the release notes.
- [ ] Artifacts are unsigned — document the SmartScreen (Windows) and
      "unauthenticated local package" (apt) warnings for users.
- [ ] Commit packaging/doc changes separately (`release: ...`);
      never amend history.

## 7. Code signing (optional — currently UNSIGNED)

Current status (explicit): **both release artifacts are UNSIGNED.** No fake
signatures are ever produced; unsigned status is recorded in
`releases/RELEASE_MANIFEST.json` and must be restated in release notes.

### Windows (Authenticode)

- Certificate requirement: a code-signing certificate (OV/EV from a CA, or
  Azure Trusted Signing). The private key / certificate **never** goes into
  git — only environment variables and the local certificate store.
- Procedure (`packaging\windows\sign_release.ps1`, store-based, no password
  on command lines):
  1. Certificate present in `Cert:\CurrentUser\My` or `Cert:\LocalMachine\My`;
     set `CC_SIGN_THUMBPRINT` (or `CC_SIGN_SUBJECT` wildcard) and optionally
     `CC_SIGN_TIMESTAMP` (default: digicert RFC3161).
  2. Sign the inner exe → rebuild the installer → sign the installer
     (order matters; the script header documents it).
  3. Regenerate `releases\SHA256SUMS` + `RELEASE_MANIFEST.json`
     (signing changes hashes).
  4. Verify: `Get-AuthenticodeSignature <file>` (OK / NotTrusted-for-test-certs)
     or `signtool verify /pa /v <file>` when the Windows SDK is installed.
- Without a certificate the script prints the exact unsigned status and exits 0
  (`-Require` turns that into exit 2 for release gates).

### Linux

- **Integrity** (any publisher): `cd releases && sha256sum -c SHA256SUMS`.
- **Authenticity** (optional): `CC_GPG_KEY=<fingerprint> bash
  packaging/linux/sign_manifest.sh` produces detached `*.asc` signatures of
  `SHA256SUMS` and `RELEASE_MANIFEST.json`; recipients verify with
  `gpg --verify <file>.asc <file>` after importing the public key.
- **APT repository metadata signing is NOT introduced** — this project ships
  a direct `.deb`, not a repository. Do not confuse checksum files with
  repository signing (Releases/InRelease).

## Known platform limitations (carry into release notes)

- Unsigned artifacts; no automatic updates; no CI release automation.
- Windows x64 only; Linux amd64 only.
- Linux glibc ≥ 2.35 (Ubuntu 22.04+ / Debian 12+; tested on Ubuntu 22.04.5 only).
- Project license: MIT (resolved 2026-12-16); third-party notices ship in
  both artifacts — see `DEPENDENCY_LICENSE_REPORT.md` for risks R1–R4.
- Physical camera support not validated by automation.