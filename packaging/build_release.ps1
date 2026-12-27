param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
if (-not $env:NATHUD_QT_BINDING) { $env:NATHUD_QT_BINDING = "pyside6" }
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Version) {
    $rv = Get-Content (Join-Path $Root "recovery_version.py") -Raw -Encoding UTF8
    if ($rv -match 'BUILD_ID\s*=\s*"([^"]+)"') { $Version = $Matches[1] }
    else { throw "Could not detect BUILD_ID from recovery_version.py" }
}
Push-Location $Root
try {
    Write-Host "=== 1. Running Python & JS Tests ===" -ForegroundColor Cyan
    python tools/audit_ui_locales.py
    if ($LASTEXITCODE -ne 0) { throw "Locale catalog audit failed" }
    python tools/check_recovery_source.py --require-all
    if ($LASTEXITCODE -ne 0) { throw "Strict source gate failed" }

    Write-Host "=== 2. Building Browser Extension (unpacked + CWS ZIP) ===" -ForegroundColor Cyan
    python tools/build_extension.py
    if ($LASTEXITCODE -ne 0) { throw "Extension build failed" }

    Write-Host "=== 3. Building NatHUD.exe via PyInstaller ===" -ForegroundColor Cyan
    python -m PyInstaller --noconfirm NatHUD.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

    python -m PyInstaller --noconfirm NatHUD_NMH.spec
    if ($LASTEXITCODE -ne 0) { throw "Native Messaging host build failed" }

    $OutDir = Join-Path $Root "dist\release_artifacts"
    if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    Write-Host "=== 4. Packaging Portable & Extension ZIPs ===" -ForegroundColor Cyan
    $PortPkg = Join-Path $OutDir "_portable"
    New-Item -ItemType Directory -Force -Path (Join-Path $PortPkg "browser_extension") | Out-Null
    Copy-Item (Join-Path $Root "dist\NatHUD.exe"), (Join-Path $Root "dist\nathud-nmh.exe") $PortPkg
    Copy-Item (Join-Path $Root "START_NATHUD.cmd") $PortPkg
    Copy-Item (Join-Path $Root "LICENSE"), (Join-Path $Root "THIRD_PARTY_LICENSES.txt"), (Join-Path $Root "README.md"), (Join-Path $Root "README.ru.md") $PortPkg
    Copy-Item -Recurse -Force (Join-Path $Root "plugins") (Join-Path $PortPkg "plugins")
    $ExtPkg = Join-Path $PortPkg "browser_extension"
    Copy-Item -Recurse -Force (Join-Path $Root "dist\unpacked\*") $ExtPkg

    $PortZip = Join-Path $OutDir "NatHUD-v$Version-win64-portable.zip"
    Compress-Archive -Path "$PortPkg\*" -DestinationPath $PortZip -Force

    $ExtZip = Join-Path $OutDir "NatHUD-v$Version-browser-extension.zip"
    Compress-Archive -Path "$ExtPkg\*" -DestinationPath $ExtZip -Force
    Copy-Item (Join-Path $Root "dist\nathud-browser-bridge-cws.zip") (Join-Path $OutDir "nathud-browser-bridge-cws.zip")
    Remove-Item -Recurse -Force $PortPkg

    Copy-Item (Join-Path $Root "dist\NatHUD.exe") (Join-Path $OutDir "NatHUD.exe")
    Copy-Item (Join-Path $Root "dist\nathud-nmh.exe") (Join-Path $OutDir "nathud-nmh.exe")

    Write-Host "=== 5. Compiling Inno Setup Installer (if ISCC.exe available) ===" -ForegroundColor Cyan
    $iscc = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $iscc) {
        $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if ($cmd) { $iscc = $cmd.Source }
    }
    if ($iscc) {
        & $iscc "/DMyAppVersion=$Version" (Join-Path $Root "installer\NatHUD.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }
        $setupSrc = Join-Path $Root "installer\Output\NatHUD_Setup_v$Version.exe"
        if (Test-Path $setupSrc) {
            Copy-Item $setupSrc (Join-Path $OutDir "NatHUD_Setup_v$Version.exe")
        }
    } else {
        Write-Warning "Inno Setup 6 not found locally; skipped NatHUD_Setup_v$Version.exe compilation."
    }

    Write-Host "=== 6. Generating SHA256SUMS.txt ===" -ForegroundColor Cyan
    $sums = Get-ChildItem $OutDir -File | Sort-Object Name | ForEach-Object {
        $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$h  $($_.Name)"
    }
    $sums | Set-Content -Encoding Ascii (Join-Path $OutDir "SHA256SUMS.txt")
    Get-Content (Join-Path $OutDir "SHA256SUMS.txt")
} finally {
    Pop-Location
}
