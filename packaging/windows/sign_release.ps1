# ============================================================================
#  OPTIONAL Authenticode signing of release artifacts (Phase 6E).
#
#  Signing is OPTIONAL: without a configured certificate this script reports
#  the exact unsigned status and exits 0. Pass -Require to make a missing
#  certificate an error (exit 2). NO secrets are ever stored in the
#  repository — credentials come only from the environment / certificate
#  stores.
#
#  Certificate sources (environment variables, pick one):
#    CC_SIGN_THUMBPRINT  certificate thumbprint in one of the "My" stores
#    CC_SIGN_SUBJECT     subject wildcard, e.g. "*Camera Calibration*"
#    (stores searched: Cert:\CurrentUser\My then Cert:\LocalMachine\My)
#    CC_SIGN_TIMESTAMP   RFC3161 timestamp server
#                        (default: http://timestamp.digicert.com)
#
#  PFX-only users: import the PFX into a "My" store first (or sign manually
#  with signtool /f <pfx> /p <password> — note the password would then be
#  visible in the process list; store-based signing avoids that).
#
#  RECOMMENDED ORDER for a signed release:
#    1. sign dist\windows\CameraCalibration\CameraCalibration.exe (inner exe)
#    2. rebuild the installer (packaging\windows\build_installer.ps1) so it
#       wraps the SIGNED inner exe
#    3. sign releases\CameraCalibration-Setup.exe
#    4. regenerate releases\SHA256SUMS + RELEASE_MANIFEST.json
#       (python3 packaging\make_release_manifest.py)
#    5. verify (Get-AuthenticodeSignature / signtool verify /pa /v)
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File packaging\windows\sign_release.ps1
#    powershell -ExecutionPolicy Bypass -File packaging\windows\sign_release.ps1 -Require
# ============================================================================
param([switch]$Require)
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Targets = @(
    (Join-Path $RepoRoot "dist\windows\CameraCalibration\CameraCalibration.exe"),
    (Join-Path $RepoRoot "releases\CameraCalibration-Setup.exe")
) | Where-Object { Test-Path $_ }

if ($Targets.Count -eq 0) {
    throw "No signing targets found (build the bundle and the installer first)."
}

# --- resolve certificate from the environment / stores -----------------------
$Cert = $null
$Stores = @("Cert:\CurrentUser\My", "Cert:\LocalMachine\My")
foreach ($Store in $Stores) {
    if ($env:CC_SIGN_THUMBPRINT) {
        $Found = Get-ChildItem -Path "$Store\$($env:CC_SIGN_THUMBPRINT)" -ErrorAction SilentlyContinue
        if ($Found) { $Cert = $Found; break }
    }
    elseif ($env:CC_SIGN_SUBJECT) {
        $Found = Get-ChildItem -Path $Store -ErrorAction SilentlyContinue |
            Where-Object { $_.Subject -like $env:CC_SIGN_SUBJECT } |
            Select-Object -First 1
        if ($Found) { $Cert = $Found; break }
    }
}

$Timestamp = if ($env:CC_SIGN_TIMESTAMP) { $env:CC_SIGN_TIMESTAMP }
             else { "http://timestamp.digicert.com" }

if (-not $Cert) {
    Write-Host "SIGNING SKIPPED - artifacts remain UNSIGNED."
    Write-Host "Reason: no certificate configured (set CC_SIGN_THUMBPRINT or"
    Write-Host "CC_SIGN_SUBJECT; the certificate must live in CurrentUser\My or"
    Write-Host "LocalMachine\My). Unsigned files:"
    foreach ($t in $Targets) { Write-Host "  $t" }
    if ($Require) { exit 2 }
    exit 0
}

Write-Host "Signing certificate: $($Cert.Subject) (thumbprint $($Cert.Thumbprint))"
Write-Host "Timestamp server:    $Timestamp"
foreach ($t in $Targets) {
    Write-Host "== signing: $t"
    $Result = Set-AuthenticodeSignature -FilePath $t -Certificate $Cert -TimestampServer $Timestamp
    if ($Result.Status -ne "OK") {
        throw "signing failed for $t : $($Result.Status) $($Result.StatusMessage)"
    }
}

foreach ($t in $Targets) {
    $Verify = Get-AuthenticodeSignature -FilePath $t
    # OK = signature present and valid; NotTrusted = signed but the chain is
    # not trusted on this machine (expected for self-signed/test certs).
    Write-Host "verify: $($Verify.Status) - $($Verify.SignerCertificate.Subject) - $t"
    if ($Verify.Status -ne "OK" -and $Verify.Status -ne "NotTrusted") {
        throw "verification failed for $t : $($Verify.Status)"
    }
}
Write-Host "SIGNING COMPLETE. Regenerate releases\SHA256SUMS + RELEASE_MANIFEST.json"
Write-Host "(signing changes file hashes) and re-record them in the release notes."