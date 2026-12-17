#!/usr/bin/env bash
# ============================================================================
#  OPTIONAL GPG detached signing of release integrity files (Phase 6E).
#
#  IMPORTANT DISTINCTION:
#    - SHA256SUMS / RELEASE_MANIFEST.json checksums provide INTEGRITY
#      (anybody can recompute them; they prove nothing about the publisher).
#    - GPG detached signatures add AUTHENTICITY (who published the files).
#    - APT repository metadata signing is NOT introduced here (this project
#      ships a direct .deb, not a repository).
#
#  Without a configured key this script reports the unsigned status and
#  exits 0. Pass --require to fail hard (exit 2). No secrets in the repo.
#
#  Environment:
#    CC_GPG_KEY   GPG fingerprint (or long key ID) used to sign
#
#  Usage:
#    bash packaging/linux/sign_manifest.sh [--require]
#  Verify:
#    gpg --verify releases/SHA256SUMS.asc releases/SHA256SUMS
#    gpg --verify releases/RELEASE_MANIFEST.json.asc releases/RELEASE_MANIFEST.json
# ============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
REL="$REPO/releases"
REQUIRE=0
if [ "${1-}" = "--require" ]; then REQUIRE=1; fi

for f in SHA256SUMS RELEASE_MANIFEST.json; do
    if [ ! -f "$REL/$f" ]; then
        echo "ERROR: missing $REL/$f - run packaging/make_release_manifest.py first." >&2
        exit 1
    fi
done

skip_unsigned() {
    echo "SIGNING SKIPPED - files remain UNSIGNED (checksums only)."
    echo "Reason: $1"
    if [ "$REQUIRE" = "1" ]; then exit 2; fi
    exit 0
}

if ! command -v gpg >/dev/null 2>&1; then
    skip_unsigned "gpg is not installed"
fi
if [ -z "${CC_GPG_KEY:-}" ]; then
    skip_unsigned "CC_GPG_KEY is not set (expected a GPG fingerprint)"
fi

if ! gpg --list-secret-keys "$CC_GPG_KEY" >/dev/null 2>&1; then
    skip_unsigned "no secret key matching CC_GPG_KEY=$CC_GPG_KEY in this keyring"
fi

for f in SHA256SUMS RELEASE_MANIFEST.json; do
    gpg --detach-sign --armor --local-user "$CC_GPG_KEY" \
        --output "$REL/$f.asc" "$REL/$f"
    echo "signed: $REL/$f.asc"
done

echo "NOTE: APT repository metadata signing is intentionally NOT introduced"
echo "(no repository in this project). Verify with:"
echo "  gpg --verify releases/SHA256SUMS.asc releases/SHA256SUMS"