#!/usr/bin/env bash
# ============================================================================
#  Build the Debian package (camera-calibration.deb) from the Phase-4 Linux
#  onedir bundle. Requires: dpkg-deb (Ubuntu/Debian). The bundle is never
#  rebuilt here.
#
#  Usage:    bash packaging/linux/build_deb.sh
#  Overrides:
#    DEB_VERSION  package version   (default: read from app/version.py)
#    DEB_OUTPUT   output .deb path  (default: releases/camera-calibration.deb)
# ============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="$REPO_ROOT/dist/linux/CameraCalibration"
# Stage on the WSL filesystem, NOT under the repo: /mnt/c (drvfs/NTFS) reports
# every file as 0777 and dpkg-deb rejects a DEBIAN directory outside 0755-0775.
STAGING="${DEB_STAGE_DIR:-/tmp/camera-calibration-deb-stage}"
TEMPLATE="$REPO_ROOT/packaging/linux/deb-template"
OUT="${DEB_OUTPUT:-$REPO_ROOT/releases/camera-calibration.deb}"

# --- version: single source of truth is app/version.py ----------------------
if [[ -n "${DEB_VERSION:-}" ]]; then
    VERSION="$DEB_VERSION"
else
    VERSION="$(sed -nE 's/^__version__[[:space:]]*=[[:space:]]*"([^"]+)"/\1/p' "$REPO_ROOT/app/version.py" | head -1)"
fi
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)*$ ]] || { echo "Invalid DEB version: '$VERSION'" >&2; exit 1; }

# --- verify the Phase-4 bundle exists (this script never rebuilds it) -------
[[ -x "$BUNDLE/CameraCalibration" ]] || {
    echo "Bundle missing: $BUNDLE - run packaging/build_linux.sh first." >&2
    exit 1
}

# --- OS-provided runtime dependencies ----------------------------------------
# Verified 2026-12-16 by inspecting the NEEDED entries of EVERY ELF file in
# the bundle (exe + all bundled .so + Qt plugins) and mapping each
# OS-provided soname to its Ubuntu 22.04 package (dpkg -S / apt-cache).
# Bundled by PyInstaller and therefore NOT declared: libstdc++, libgcc_s,
# libfontconfig, and the whole Python/Qt6/OpenCV/NumPy runtime.
# Soname -> package provenance:
#   libc.so.6 libm.so.6 libdl.so.2 libpthread.so.0 libresolv.so.2
#       ld-linux-x86-64.so.2 -> libc6 (essential)
#   libEGL.so.1 -> libegl1 | libGL.so.1 -> libgl1 | libdrm.so.2 -> libdrm2
#   libxcb.so.1 -> libxcb1
#   libwayland-{client,cursor,server}.so.0 -> libwayland-{client,cursor,server}0
#   libwayland-egl.so.1 -> libwayland-egl1
#   libxcb-{cursor,icccm,image,keysyms,render-util,shape,util,xkb}.so.* ->
#       libxcb-{cursor,icccm,image,keysyms,render-util,shape,util,xkb}{0,4,1,1,0,0,1,1}
#   libxkbcommon-x11.so.0 -> libxkbcommon-x11-0
DEPENDS="libc6, libdrm2, libegl1, libgl1, libwayland-client0, libwayland-cursor0, libwayland-egl1, libwayland-server0, libxcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-util1, libxcb-xkb1, libxkbcommon-x11-0"

# --- sanity scan: list sonames unresolvable on THIS build machine ------------
# Informational only (headless build machines legitimately lack X11 libs);
# the DEPENDS list above is the verified set for this bundle.
echo "Scanning bundle ELF dependencies..." >&2
MISSING_ON_BUILD_HOST="$(
    find "$BUNDLE" -type f -print0 2>/dev/null | while IFS= read -r -d '' f; do
        head -c4 "$f" | grep -q $'\x7fELF' 2>/dev/null || continue
        ldd "$f" 2>/dev/null | awk '/not found/ {print $1}'
    done | sort -u || true
)"
if [[ -n "$MISSING_ON_BUILD_HOST" ]]; then
    echo "note: sonames not resolvable on this build host (expected headless):" >&2
    echo "$MISSING_ON_BUILD_HOST" | sed 's/^/  /' >&2
fi

# --- stage ---------------------------------------------------------------------
rm -rf "$STAGING"
mkdir -p "$STAGING/DEBIAN" \
         "$STAGING/opt" \
         "$STAGING/usr/bin" \
         "$STAGING/usr/share/applications" \
         "$STAGING/usr/share/doc/camera-calibration" \
         "$STAGING/usr/share/icons/hicolor/256x256/apps"

cp -a "$BUNDLE" "$STAGING/opt/camera-calibration"

# Normalize permissions to Debian conventions (drvfs copies arrive as 0777):
# dirs 0755, regular files 0644, the application executable 0755.
find "$STAGING/opt/camera-calibration" -type d -exec chmod 0755 {} +
find "$STAGING/opt/camera-calibration" -type f -exec chmod 0644 {} +
chmod 0755 "$STAGING/opt/camera-calibration/CameraCalibration"

install -m 0755 "$TEMPLATE/launcher" "$STAGING/usr/bin/camera-calibration"
install -m 0644 "$TEMPLATE/camera-calibration.desktop" \
        "$STAGING/usr/share/applications/camera-calibration.desktop"
install -m 0644 "$REPO_ROOT/assets/icon.png" \
        "$STAGING/usr/share/icons/hicolor/256x256/apps/camera-calibration.png"
install -m 0644 "$TEMPLATE/copyright" \
        "$STAGING/usr/share/doc/camera-calibration/copyright"

# Third-party license notices (ships with the package)
mkdir -p "$STAGING/usr/share/doc/camera-calibration/licenses"
cp -a "$REPO_ROOT/packaging/notices/." "$STAGING/usr/share/doc/camera-calibration/licenses/"
find "$STAGING/usr/share/doc/camera-calibration/licenses" -type d -exec chmod 0755 {} +
find "$STAGING/usr/share/doc/camera-calibration/licenses" -type f -exec chmod 0644 {} +

INSTALLED_SIZE="$(du -sk "$STAGING" | awk '{print $1}')"

sed -e "s/@VERSION@/$VERSION/g" \
    -e "s/@DEPENDS@/$DEPENDS/g" \
    -e "s/@INSTALLED_SIZE@/$INSTALLED_SIZE/g" \
    "$TEMPLATE/control.template" > "$STAGING/DEBIAN/control"
# dpkg-deb requires the control file to end with a newline
[[ -s "$STAGING/DEBIAN/control" && "$(tail -c1 "$STAGING/DEBIAN/control")" == "" ]] \
    || printf '\n' >> "$STAGING/DEBIAN/control"

sed -e "s/@VERSION@/$VERSION/g" \
    -e "s/@DATE@/$(date '+%a, %d %b %Y %H:%M:%S %z')/g" \
    "$TEMPLATE/changelog.template" | gzip -9n \
    > "$STAGING/usr/share/doc/camera-calibration/changelog.Debian.gz"

# No maintainer scripts on purpose: the package must NEVER be able to modify
# or delete user data (XDG dirs under $HOME) on upgrade, removal or purge.

# --- build ---------------------------------------------------------------------
mkdir -p "$(dirname "$OUT")"
dpkg-deb --build --root-owner-group "$STAGING"
# dpkg-deb names the artifact after the staging directory; ALWAYS replace the
# requested output (a previous guard silently kept a stale artifact when OUT
# already existed — found in Phase 6B, fixed here).
mv -f "$STAGING.deb" "$OUT"

echo "DEB: $OUT ($(du -h "$OUT" | awk '{print $1}'))"
sha256sum "$OUT"