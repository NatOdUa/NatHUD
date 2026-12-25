<#
.SYNOPSIS
Safely enables VLC's built-in HTTP interface (127.0.0.1:8080) for direct NatHUD control.
Creates a timestamped backup of %APPDATA%\vlc\vlcrc before editing.
#>
param(
    [int]$Port = 8080,
    [string]$HostIp = "127.0.0.1",
    [string]$Password
)

if ($Port -lt 1024 -or $Port -gt 65535) {
    throw "Port must be between 1024 and 65535."
}

$vlcDir = Join-Path $env:APPDATA "vlc"
$vlcrc = Join-Path $vlcDir "vlcrc"
New-Item -ItemType Directory -Force -Path $vlcDir | Out-Null

if (-not $Password) {
    $sec = Read-Host "Enter a local password for VLC HTTP interface (stored in vlcrc)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try { $Password = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}
if (-not $Password) {
    throw "VLC requires a non-empty http-password when enabling the HTTP interface."
}

if (Test-Path $vlcrc) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    Copy-Item $vlcrc "$vlcrc.bak_$stamp" -Force
    $lines = Get-Content $vlcrc -Encoding UTF8
} else {
    $lines = @("[core]", "[http]")
}

function Set-VlcIniValue([string[]]$arr, [string]$key, [string]$val) {
    $pattern = "^\s*#?\s*" + [regex]::Escape($key) + "="
    $idx = -1
    for ($i = 0; $i -lt $arr.Count; $i++) {
        if ($arr[$i] -match $pattern) { $idx = $i; break }
    }
    if ($idx -ge 0) {
        $arr[$idx] = "$key=$val"
        return ,$arr
    }
    return ,($arr + "$key=$val")
}

$lines = Set-VlcIniValue $lines "extraintf" "http"
$lines = Set-VlcIniValue $lines "http-host" $HostIp
$lines = Set-VlcIniValue $lines "http-port" "$Port"
$lines = Set-VlcIniValue $lines "http-password" $Password

Set-Content -Path $vlcrc -Value $lines -Encoding UTF8
Write-Host "VLC HTTP interface configured ($HostIp`:$Port). Restart VLC and add VLC (HTTP) in NatHUD -> Devices."
