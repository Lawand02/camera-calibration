# V1 Release Readiness Report — Camera Calibration 1.0.0

Prepared 2026-12-20 on branch `phase6-release-engineering` @ `d74ac9d`
(main @ `4f595bc`). No commits, pushes, resets or branch changes were made
during this preparation. Nothing is staged.

## Verdict: CONDITIONALLY READY

The software, documentation, packaging scripts and quality gates are
verified (below). The remaining blockers are **external/user actions**:
no GitHub remote exists (CI cannot have run; no release can be published),
the shipped artifacts in `releases/` predate the FIX_K3 changes and must be
rebuilt from the release commit, and artifacts are unsigned by default.

## 1. Release scope (audited against actual code + tests)

| Area | Status in v1.0.0 |
|---|---|
| Live camera acquisition (enumerate/probe/capture, live overlay) | Implemented + tested (graceful no-device path tested; hardware: Integrated Camera recorded) |
| Image upload / batch import + validation + re-detect | Implemented + tested |
| Existing-dataset reload + re-calibration | Implemented + tested |
| Checkerboard detection (SB canonicalized + fallback + refine), auto-pattern, presets, custom | Implemented + tested |
| Mono calibration (K, D, per-view extrinsics, reprojection diagnostics) | Implemented + tested (golden fixtures + 367-image baseline manifest) |
| FULL / FIX_K3 distortion models + UI selector (default FULL, unchanged) | Implemented + tested (12 dedicated tests; engine spy-validated; suite 184) |
| Result reporting (errors, stats, pose diversity, coverage, overlays) | Implemented + tested |
| Persistence (JSON+NPZ, history, atomic writes) | Implemented + tested (incl. corruption-recovery tests) |
| Stereo pair calibration (R, T, E, F, rectification R1/R2/P1/P2/Q, persistence) | Implemented + tested (unit incl. synthetic baseline recovery) — pair-based, NOT synchronized |
| CLI (--version/--diagnostics/--smoke-test/--self-check/--results-dir) | Implemented + tested |
| Windows installer + bundle; Linux DEB + bundle; release manifest; signing scripts | Implemented; build scripts verified (Linux rebuilt + gated today; Windows recorded from Phase 6) |
| CI workflows (tests matrix, linux-package) | Authored + YAML-validated; **NOT executed** (no remote) |
| Synchronized dual-camera acquisition, RGB–LWIR, epipolar tooling | **Planned only** (docs/ROADMAP.md) — not in v1.0.0 |

No calibration mathematics was changed; the default distortion model
remains FULL; no dual-camera implementation was added.

## 2. README changes

`README.md` fully rewritten for a public audience (sections: intro,
features with verification status, screenshots policy, requirements with
actual pins, installation per artifact + signing status, quick start
verified against real UI labels, "Understanding calibration results"
incl. FULL-vs-FIX_K3 and the physical-accuracy caveat, project structure,
build from source, testing, known limitations, roadmap with the
`X_LWIR = R_rel · X_RGB + T_rel` convention, contributing, license).
Removed: stale "172 tests" claim (now 184, verified today).

## 3. .gitignore changes

Added: `.mypy_cache/`, `.ruff_cache/`, `.coverage*`, `htmlcov/`, `env/`,
`logs/`, `*.log`, `*.part`, `*.tmp`, `.env`, `.env.*`, `*.pem`, `*.key`,
`.idea/`, `.vscode/`, `desktop.ini`; kept all prior entries (venv,
results/, experiments/, img/, config/, .cache/, dist/, build/, releases/,
*.egg-info/, OS files). Deliberately NOT ignored: `*.spec` (the packaging
specs are maintained sources). Validated: `git check-ignore` — 22 required
files (requirements*, pyproject, LICENSE, AGENTS, docs, golden fixtures,
packaging, workflows, assets, samples, hardware-reports, version.py) are
NOT ignored; 11 generated/local paths ARE ignored. No tracked file was
removed; nothing was untracked.

## 4. Documentation created

- `CHANGELOG.md` — Keep-a-Changelog format, `## [1.0.0] - 2026-12-20`,
  verified content only.
- `RELEASE_NOTES.md` — what v1.0.0 provides, workflows, installation
  options, known limitations, future dual-camera/LWIR development.
- `docs/INSTALLATION.md`, `docs/BUILDING.md`, `docs/ROADMAP.md` —
  consolidated indexes (no duplication of root docs; roadmap marks
  exists-today vs planned per item).
- `docs/screenshots/README.md` — documented screenshot location; **no
  screenshots shipped** (none fabricated; planned-capture list included).
- `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/bug_report.md`,
  `.github/ISSUE_TEMPLATE/feature_request.md`.
- Existing root docs retained and linked (INSTALL_WINDOWS/LINUX,
  BUILD_LINUX/WINDOWS, DEPENDENCIES, DEPENDENCY_LICENSE_REPORT,
  HARDWARE_VALIDATION, RELEASE_CHECKLIST, CALIBRATION_MODELS,
  FIXK3_IMPLEMENTATION_REPORT, PHASE6_*).

## 5. Version consistency

Single source `app/version.py` = **1.0.0**; verified consumers all derive
from it: `pyproject.toml` (1.0.0), `packaging/linux/build_deb.sh` (parses
version.py), `packaging/make_version_info.py` + `build_windows.ps1`,
`packaging/windows/build_installer.ps1` (parses version.py; env override
optional), `packaging/make_release_manifest.py` (parses version.py),
README/CHANGELOG/RELEASE_NOTES (1.0.0). No stale version strings found
(1.0.1 references are historical test-build records). Note: the local dev
`build/version_info.json` is stale (Phase 4 test build) so
`python main.py --version` in dev shows an old commit line; it is a
gitignored artifact regenerated by every build — the frozen bundle built
today reports the correct commit/timestamp.

## 6. Packaging status

- **Linux bundle REBUILT + verified today** from the current tree:
  `packaging/build_linux.sh` exit 0; metadata: 1.0.0 @ d74ac9d,
  py3.10.12/PyInstaller 6.22.3/OpenCV 5.1.0/NumPy 2.2.6/PySide6 6.12.1;
  frozen `--smoke-test` OK and `--self-check` 4/4 (exit 0); frozen
  `--version` correct.
- **DEB + Windows installer NOT rebuilt** — `releases/` still holds the
  Phase 6 artifacts (pre-FIX_K3, dated 2026-12-17). They must be rebuilt
  from the release commit before publication (see §12).
- Artifacts **unsigned** (signing scripts available; keys not distributed).

## 7. Test results (executed today, this environment)

- Suite: `QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q` →
  **184 passed** (96 s).
- `python main.py --smoke-test` → OK, exit 0 (WSL has no camera device —
  the graceful no-device path, as recorded).
- `python main.py --self-check` → **4/4 passed**, exit 0.
- Frozen Linux bundle: smoke OK, self-check 4/4, exit 0 (above).
- Windows build/installer: NOT re-executed in this environment; recorded
  Phase 6 verification stands (Windows 11, py3.13.7, silent install,
  upgrade, uninstall, notices, hashes — PHASE6_REPORT.md).

## 8. CI status

`.github/workflows/tests.yml` (ubuntu-22.04 + windows-latest × Python
3.10–3.13; pinned deps via requirements-dev.txt; headless pytest + JUnit
upload; read-only permissions; no secrets) and `linux-package.yml`
(bundle → DEB → install → CLI battery → purge data-preservation) are
authored, YAML-validated (Phase 6C) and mirror the locally validated
procedures. **Not executed** — no GitHub remote exists in this
environment. First green run requires the owner to push.

## 9. Security & repository hygiene findings

- Secrets scan: no secret-like filenames tracked; no credential patterns
  in app/packaging/tools/CI sources. CI uses read-only permissions, no
  secrets.
- No large datasets or experiment artifacts staged or trackable
  (experiments/, results/, releases/, build/, dist/, venv/, img/, config/,
  .cache/ all ignored; verified via check-ignore).
- Golden fixtures tracked (6 files) + baseline manifest intact.
- Existing calibration results UNCHANGED (SHA-256 re-verified against the
  Phase 10 intake record).
- Application behavior unmodified by this preparation (only docs,
  .gitignore, .github templates; app/ diff is exactly the pre-existing
  FIX_K3 change set).

## 10. Remaining release blockers

1. **No GitHub remote** — CI unexecuted; release cannot be published;
   owner must create/connect the remote (no username/URL invented here).
2. **Release commit not created** (per task rules) — see §12 for the exact
   proposed commands.
3. **Artifacts stale** — rebuild DEB + Windows installer from the release
   commit; regenerate `SHA256SUMS` + `RELEASE_MANIFEST.json`.
4. **Signing decision** — artifacts are unsigned; sign or document as-is
   (RELEASE_CHECKLIST.md §7).
5. **Hardware matrix incomplete** — only the Windows Integrated Camera is
   physically validated (recorded); claims stay limited to that.
6. Screenshots pending (non-blocking; documented location prepared).

## 11. What must remain local (never commit)

`experiments/`, `results/`, `releases/`, `build/`, `dist/`, `venv/`,
`img/`, `config/`, `.cache/`, logs, `.env*`, keys — all ignored; verified.

## 12. Exact git commands for the user (NOT executed here)

```bash
# A. application source (FIX_K3 model support)
git add app/core/calibration_engine.py \
        app/widgets/camera_panel.py app/widgets/upload_panel.py \
        app/widgets/existing_dataset_panel.py \
        app/widgets/calibration_model.py tests/test_calibration_model.py
# B. release documentation
git add README.md AGENTS.md CHANGELOG.md RELEASE_NOTES.md \
        CALIBRATION_MODELS.md FIXK3_IMPLEMENTATION_REPORT.md \
        V1_RELEASE_READINESS_REPORT.md docs/
# C. repository hygiene + GitHub templates (.gitignore; no packaging/version
#    changes were needed — versions were already consistent)
git add .gitignore .github/pull_request_template.md .github/ISSUE_TEMPLATE/
# verify, then commit (message as proposed):
git status        # must show ONLY the above staged
git commit -m "release: prepare Camera Calibration v1.0.0"
```

After the commit (owner actions): rebuild artifacts
(`packaging/build_linux.sh`, `packaging/linux/build_deb.sh`,
`packaging/windows/build_installer.ps1`), regenerate
`packaging/make_release_manifest.py` outputs, verify
`sha256sum -c`, then create/connect the GitHub remote, push the branch
(or merge to `main` per your branching policy), tag `v1.0.0`, and publish
the release with RELEASE_NOTES.md. CI runs on push.