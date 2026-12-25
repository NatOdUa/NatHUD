"""1-click VLC HTTP interface configurator and NatHUD registration."""
from __future__ import annotations

import os
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path


def _set_vlc_ini(lines: list[str], key: str, value: str) -> list[str]:
    pat = re.compile(r'^\s*#?\s*' + re.escape(key) + r'=')
    for i, line in enumerate(lines):
        if pat.match(line):
            lines[i] = f'{key}={value}'
            return lines
    lines.append(f'{key}={value}')
    return lines


def configure_vlc_http(vlcrc_path: Path | str | None = None, port: int = 8080,
                       host: str = '127.0.0.1', password: str | None = None) -> dict:
    """Safely enable VLC HTTP interface with a timestamped backup of vlcrc."""
    if not (1024 <= int(port) <= 65535):
        raise ValueError('Port must be between 1024 and 65535')
    if vlcrc_path is None:
        appdata = os.environ.get('APPDATA', '')
        if not appdata:
            raise RuntimeError('APPDATA is not set')
        path = Path(appdata) / 'vlc' / 'vlcrc'
    else:
        path = Path(vlcrc_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    pw = password if (isinstance(password, str) and password) else secrets.token_urlsafe(18)
    backup_path = None
    if path.exists():
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = path.with_name(f'{path.name}.bak_{stamp}')
        shutil.copy2(path, backup_path)
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    else:
        lines = ['[core]', '[http]']

    _set_vlc_ini(lines, 'extraintf', 'http')
    _set_vlc_ini(lines, 'http-host', host)
    _set_vlc_ini(lines, 'http-port', str(int(port)))
    _set_vlc_ini(lines, 'http-password', pw)

    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    os.replace(tmp, path)
    return {
        'vlcrc': str(path),
        'backup': str(backup_path) if backup_path else None,
        'host': host,
        'port': int(port),
        'password': pw,
    }


def connect_vlc_one_click(controller, port: int = 8080) -> tuple[bool, str]:
    """Configure VLC HTTP, store password in DPAPI, and register VLC device in NatHUD."""
    from network_media.local_players import save_player_secret
    from network_media.models import DeviceInfo
    try:
        res = configure_vlc_http(port=port)
        save_player_secret('vlc', '127.0.0.1', int(port), res['password'])
        controller.cfg['network_media_enabled'] = True
        if hasattr(controller, 'remote_mgr') and controller.remote_mgr is not None:
            dev = DeviceInfo(
                stable_id=f'vlc:127.0.0.1:{int(port)}',
                friendly_name='VLC (Local)',
                protocol='vlc',
                address='127.0.0.1',
                port=int(port),
                is_saved=True,
            )
            controller.remote_mgr.registry.add_or_update(dev)
            if hasattr(controller, '_on_remote_devices_changed'):
                controller._on_remote_devices_changed()
            elif hasattr(controller, '_persist_settings'):
                controller._persist_settings()
            if hasattr(controller, '_on_network_cfg_changed'):
                controller._on_network_cfg_changed()
            return True, f"VLC HTTP 127.0.0.1:{int(port)}"
        if hasattr(controller, '_persist_settings'):
            controller._persist_settings()
        return True, f"VLC HTTP 127.0.0.1:{int(port)}"
    except Exception as exc:
        return False, str(exc)
