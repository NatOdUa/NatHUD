"""Opt-in GitHub Releases update checker & SHA-256 verified 1-click self-updater."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Optional
import urllib.parse
import urllib.request

RELEASES_API_URL = 'https://api.github.com/repos/NatOdUa/NatHUD/releases/latest'
_ALLOWED_HOSTS = frozenset({
    'github.com',
    'objects.githubusercontent.com',
    'release-assets.githubusercontent.com',
})
_SEMVER_RE = re.compile(r'^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?\s*$')
_SHA256_LINE_RE = re.compile(r'^\s*([0-9a-fA-F]{64})\s+\*?([^\s]+)\s*$')
MAX_DOWNLOAD_BYTES = 150 * 1024 * 1024


def parse_version(text: str) -> Optional[tuple[int, int, int]]:
    if not isinstance(text, str):
        return None
    m = _SEMVER_RE.match(text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def compare_versions(local: str, remote: str) -> Optional[int]:
    """Return 1 if remote > local, 0 if equal, -1 if local > remote, None if invalid."""
    lv = parse_version(local)
    rv = parse_version(remote)
    if lv is None or rv is None:
        return None
    if rv > lv:
        return 1
    if rv < lv:
        return -1
    return 0


def is_allowed_download_url(url: str) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() != 'https':
        return False
    host = (parsed.hostname or '').lower()
    return host in _ALLOWED_HOSTS


def parse_sha256sums(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if not isinstance(text, str):
        return out
    for line in text.splitlines():
        m = _SHA256_LINE_RE.match(line)
        if m:
            out[os.path.basename(m.group(2))] = m.group(1).lower()
    return out


def verify_file_sha256(path: str | Path, expected_hex: str) -> bool:
    exp = (expected_hex or '').strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}', exp):
        return False
    p = Path(path)
    if not p.is_file():
        return False
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest().lower() == exp


def fetch_latest_release(url: str = RELEASES_API_URL, timeout: float = 4.0) -> dict:
    """Perform a single bounded HTTPS GET for latest release metadata."""
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'NatHUD-UpdateCheck/1.0',
            'Accept': 'application/vnd.github+json',
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(131072)
    data = json.loads(raw.decode('utf-8'))
    tag = str(data.get('tag_name') or '').strip()
    html_url = str(data.get('html_url') or '').strip()
    if not html_url.startswith('https://github.com/'):
        html_url = ''
    installer_url = installer_name = ''
    portable_url = portable_name = ''
    checksums_url = ''
    for asset in data.get('assets') or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get('name') or '').strip()
        dl = str(asset.get('browser_download_url') or '').strip()
        if not is_allowed_download_url(dl):
            continue
        low = name.lower()
        if low.startswith('nathud_setup_') and low.endswith('.exe'):
            installer_url, installer_name = dl, name
        elif 'win64-portable' in low and low.endswith('.zip'):
            portable_url, portable_name = dl, name
        elif low.startswith('sha256sums') and low.endswith('.txt'):
            checksums_url = dl
    return {
        'tag': tag,
        'url': html_url,
        'name': str(data.get('name') or tag).strip(),
        'body': str(data.get('body') or '').strip(),
        'installer_url': installer_url,
        'installer_name': installer_name,
        'portable_url': portable_url,
        'portable_name': portable_name,
        'checksums_url': checksums_url,
    }


def fetch_checksums(url: str, timeout: float = 10.0) -> dict[str, str]:
    if not is_allowed_download_url(url):
        raise ValueError('Disallowed checksums URL')
    req = urllib.request.Request(url, headers={'User-Agent': 'NatHUD-UpdateCheck/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(65536)
    return parse_sha256sums(raw.decode('utf-8', errors='replace'))


def download_verified_asset(
    url: str,
    dest_path: str | Path,
    expected_sha256: str,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    timeout: float = 60.0,
) -> Path:
    if not is_allowed_download_url(url):
        raise ValueError('Disallowed download URL')
    exp = (expected_sha256 or '').strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}', exp):
        raise ValueError('Missing or invalid expected SHA-256')
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': 'NatHUD-UpdateCheck/1.0'})
    h = hashlib.sha256()
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open('wb') as out:
            try:
                total = int(resp.headers.get('Content-Length') or 0)
            except ValueError:
                total = 0
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError('Asset exceeds maximum allowed size')
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_DOWNLOAD_BYTES:
                    raise ValueError('Asset exceeds maximum allowed size')
                h.update(chunk)
                out.write(chunk)
                if progress_cb is not None:
                    progress_cb(done, total)
        if h.hexdigest().lower() != exp:
            dest.unlink(missing_ok=True)
            raise ValueError('SHA-256 verification failed')
        return dest
    except Exception:
        dest.unlink(missing_ok=True)
        raise


def detect_install_mode(exe_path: Optional[str] = None) -> str:
    if exe_path is None:
        if not getattr(sys, 'frozen', False):
            return 'source'
        exe_path = sys.executable
    p = Path(exe_path).resolve()
    if (p.parent / 'unins000.exe').exists():
        return 'installed'
    local_app = os.environ.get('LOCALAPPDATA', '')
    if local_app:
        try:
            inst_dir = (Path(local_app) / 'Programs' / 'NatHUD').resolve()
            if p.parent == inst_dir:
                return 'installed'
        except Exception:
            pass
    return 'portable'


def build_rollback_updater_script(
    installer_path: str,
    target_exe: str,
    backup_exe: str,
    pid: int,
) -> str:
    def _ps_quote(s: str) -> str:
        return "'" + str(s).replace("'", "''") + "'"

    return "\n".join([
        "$ErrorActionPreference = 'Continue'",
        f"$pidToWait = {int(pid)}",
        f"$installer = {_ps_quote(installer_path)}",
        f"$targetExe = {_ps_quote(target_exe)}",
        f"$backupExe = {_ps_quote(backup_exe)}",
        "$deadline = (Get-Date).AddSeconds(20)",
        "while ((Get-Date) -lt $deadline) {",
        "  if (-not (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue)) { break }",
        "  Start-Sleep -Milliseconds 300",
        "}",
        "Start-Sleep -Milliseconds 500",
        "$exitCode = 1",
        "try {",
        "  $p = Start-Process -FilePath $installer -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait -PassThru",
        "  $exitCode = $p.ExitCode",
        "} catch { $exitCode = 1 }",
        "$healthy = $false",
        "if ($exitCode -eq 0 -and (Test-Path $targetExe)) {",
        "  Start-Process explorer.exe -ArgumentList ('\"' + $targetExe + '\"')",
        "  Start-Sleep -Seconds 6",
        "  if (@(Get-Process -Name 'NatHUD' -ErrorAction SilentlyContinue).Count -gt 0) { $healthy = $true }",
        "}",
        "if (-not $healthy -and (Test-Path $backupExe)) {",
        "  Get-Process -Name 'NatHUD' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue",
        "  Start-Sleep -Milliseconds 600",
        "  Copy-Item -Force $backupExe $targetExe",
        "  Start-Process explorer.exe -ArgumentList ('\"' + $targetExe + '\"')",
        "}",
        "Remove-Item -Force $installer -ErrorAction SilentlyContinue",
        "Remove-Item -Force $PSCommandPath -ErrorAction SilentlyContinue",
        "",
    ])


def launch_safe_self_update(installer_path: str, current_exe: Optional[str] = None) -> str:
    target = Path(current_exe or sys.executable).resolve()
    backup = Path(str(target) + '.prev')
    if target.is_file():
        shutil.copy2(target, backup)
    script_path = Path(tempfile.gettempdir()) / 'nathud_self_update.ps1'
    script_path.write_text(
        build_rollback_updater_script(str(Path(installer_path).resolve()), str(target), str(backup), os.getpid()),
        encoding='utf-8-sig',
    )
    creationflags = 0
    if sys.platform == 'win32':
        creationflags = getattr(subprocess, 'DETACHED_PROCESS', 0x00000008) | getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
    subprocess.Popen(
        ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script_path)],
        creationflags=creationflags,
        close_fds=True,
    )
    return str(script_path)
