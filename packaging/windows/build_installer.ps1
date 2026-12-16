# ============================================================================
#  Build the Windows installer (Inno Setup 6) from the Phase-4 frozen output.
#
#  Prerequisites:
#    - Inno Setup 6 installed (ISCC.exe auto-detected in standard locations)
#    - dist\windows\CameraCalibration built (packaging\build_windows.ps1)
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
#
#  Optional environment overrides (used for test builds):
#    INSTALLER_VERSION  version string   (default: read from app\version.py)
#    INSTALLER_NAME     output base name (default: CameraCalibration-Setup)
#    INSTALLER_DIST     output directory (default: <repo>\releases)
# ============================================================================
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

# --- version: single source of truth is app\version.py ----------------------
if ($env:INSTALLER_VERSION) {
    $AppVersion = $env:INSTALLER_VERSION
} else {
    $m = Select-String -Path (Join-Path $RepoRoot "app\version.py") `
            -Pattern '__version__\s*=\s*"([^"]+)"' | Select-Object -First 1
    if (-not $m) { throw "Could not read __version__ from app\version.py" }
    $AppVersion = $m.Matches[0].Groups[1].Value
}

# --- locate ISCC --------------------------------------------------------------
$candidates = @(
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
)
$Iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    throw "Inno Setup 6 not found (ISCC.exe). Install it from https://jrsoftware.org/isinfo.php, then re-run."
}

# --- verify the Phase-4 bundle exists (this script never rebuilds it) --------
$BundleExe = Join-Path $RepoRoot "dist\windows\CameraCalibration\CameraCalibration.exe"
if (-not (Test-Path $BundleExe)) {
    throw "Phase-4 bundle missing: $BundleExe. Run packaging\build_windows.ps1 first."
}

$OutDir  = if ($env:INSTALLER_DIST) { $env:INSTALLER_DIST } else { Join-Path $RepoRoot "releases" }
$OutName = if ($env:INSTALLER_NAME) { $env:INSTALLER_NAME } else { "CameraCalibration-Setup" }
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }

Write-Host "Building installer version $AppVersion from $BundleExe"
& $Iscc "/DMyAppVersion=$AppVersion" "/DMyOutputDir=$OutDir" "/DMyOutputName=$OutName" `
    (Join-Path $RepoRoot "packaging\windows\installer.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }

$Setup = Join-Path $OutDir "$OutName.exe"
$size = [math]::Round((Get-Item $Setup).Length / 1MB, 1)
Write-Host "Installer: $Setup ($size MB)"