#!/usr/bin/env python3
"""Generate releases/SHA256SUMS and releases/RELEASE_MANIFEST.json (Phase 6D).

Checksums *identify* release artifacts; they are NOT cryptographic
signatures (signing status/assessment: RELEASE_CHECKLIST.md). Provenance
comes from the frozen bundles' `version_info.json` (commit, UTC timestamp,
toolchain versions) — no credentials and no private/absolute paths are
included in the outputs.

Usage:  python3 packaging/make_release_manifest.py
Run AFTER the installer and the DEB have been built into releases/.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RELEASES = REPO / "releases"

RELEASE_ARTIFACTS = [
    # (filename, role, architecture, bundle platform dir)
    ("CameraCalibration-Setup.exe", "windows-installer", "x64", "windows"),
    ("camera-calibration.deb", "linux-deb", "amd64", "linux"),
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def app_version() -> str:
    text = (REPO / "app" / "version.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        sys.exit("ERROR: could not read __version__ from app/version.py")
    return m.group(1)


def bundle_info(platform: str) -> dict:
    vi = (REPO / "dist" / platform / "CameraCalibration"
          / "_internal" / "version_info.json")
    if not vi.exists():
        return {"bundle": f"dist/{platform}/CameraCalibration (MISSING)"}
    data = json.loads(vi.read_text(encoding="utf-8"))
    return {
        "bundle": f"dist/{platform}/CameraCalibration",
        "commit": data.get("commit", ""),
        "build_timestamp_utc": data.get("build_timestamp", ""),
        "build_os": data.get("build_os", ""),
        "python": data.get("python", ""),
        "pyinstaller": data.get("pyinstaller", ""),
        "opencv": data.get("opencv", ""),
        "numpy": data.get("numpy", ""),
        "pyside6": data.get("pyside6", ""),
    }


def main() -> int:
    version = app_version()
    missing = [name for name, *_ in RELEASE_ARTIFACTS
               if not (RELEASES / name).exists()]
    if missing:
        sys.exit("ERROR: missing release artifacts in releases/: "
                 + ", ".join(missing))

    sums_lines: list[str] = []
    artifacts: list[dict] = []
    for filename, role, arch, platform in RELEASE_ARTIFACTS:
        path = RELEASES / filename
        digest = sha256_of(path)
        sums_lines.append(f"{digest}  {filename}")
        entry = {
            "filename": filename,
            "role": role,
            "architecture": arch,
            "size_bytes": path.stat().st_size,
            "sha256": digest,
        }
        entry.update(bundle_info(platform))
        artifacts.append(entry)

    manifest = {
        "app_version": version,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "packaging/make_release_manifest.py",
        "note": ("SHA-256 checksums identify artifacts; they are not "
                 "signatures. Signing status: UNSIGNED "
                 "(see RELEASE_CHECKLIST.md)."),
        "artifacts": artifacts,
    }

    RELEASES.mkdir(parents=True, exist_ok=True)
    (RELEASES / "SHA256SUMS").write_text(
        "\n".join(sums_lines) + "\n", encoding="utf-8")
    (RELEASES / "RELEASE_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"app_version: {version}")
    for line in sums_lines:
        print(" ", line)
    print("wrote releases/SHA256SUMS + releases/RELEASE_MANIFEST.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())