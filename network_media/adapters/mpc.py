"""Direct MPC-HC / MPC-BE Web Interface adapter (default http://127.0.0.1:13579)."""
from __future__ import annotations

import asyncio
import html
import re
import time
import urllib.parse
import urllib.request
from typing import Dict, Optional

from .base import BaseDeviceAdapter
from ..local_players import (
    MAX_LOCAL_HTTP_BYTES,
    build_local_http_opener,
    is_safe_local_or_lan_host,
    read_bounded_http,
)
from ..models import (
    Capability,
    Command,
    CommandResult,
    ConnectionState,
    DeviceInfo,
    MediaSnapshot,
    PlaybackState,
)

_VAR_RE = re.compile(r'<p\s+id="([a-z0-9_]+)">(.*?)</p>', re.IGNORECASE | re.DOTALL)


def parse_mpc_variables(body: str) -> Dict[str, str]:
    return {m.group(1).lower(): html.unescape(m.group(2)).strip() for m in _VAR_RE.finditer(body)}


def _fmt_hhmmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f'{h:02d}:{m:02d}:{s:02d}'


class MpcWebClient:
    def __init__(self, host: str = '127.0.0.1', port: int = 13579, timeout_s: float = 2.0):
        if not is_safe_local_or_lan_host(host, port):
            raise ValueError(f'Unsafe MPC endpoint rejected: {host}:{port}')
        self.base_url = f'http://{host}:{port}'
        self.timeout_s = timeout_s
        self._opener = build_local_http_opener()

    def variables(self) -> Dict[str, str]:
        req = urllib.request.Request(f'{self.base_url}/variables.html', method='GET')
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            raw = read_bounded_http(resp, MAX_LOCAL_HTTP_BYTES)
        return parse_mpc_variables(raw.decode('utf-8', errors='replace'))

    def command(self, wm_command: int, extra: Optional[Dict[str, str]] = None) -> None:
        params = {'wm_command': str(int(wm_command))}
        if extra:
            params.update(extra)
        url = f'{self.base_url}/command.html?' + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, method='GET')
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            read_bounded_http(resp, 65536)


class MpcDeviceAdapter(BaseDeviceAdapter):
    CAPS = frozenset({
        Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE, Capability.STOP,
        Capability.NEXT, Capability.PREV, Capability.SEEK,
        Capability.VOLUME_ABSOLUTE, Capability.MUTE, Capability.METADATA,
    })

    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None, client: Optional[MpcWebClient] = None):
        super().__init__(device, generation, on_snapshot_cb)
        self._client = client if client is not None else MpcWebClient(device.address, device.port or 13579)

    async def connect(self) -> bool:
        try:
            await asyncio.to_thread(self._client.variables)
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        self.close()

    def _to_snapshot(self, v: Dict[str, str]) -> MediaSnapshot:
        state_code = v.get('state', '')
        pb = {'2': PlaybackState.PLAYING, '1': PlaybackState.PAUSED, '0': PlaybackState.IDLE}.get(state_code, PlaybackState.UNKNOWN)
        raw_file = v.get('file') or v.get('filepath') or ''
        title = raw_file.rsplit('\\', 1)[-1].rsplit('/', 1)[-1] or 'MPC Player'
        try:
            pos_s = max(0.0, float(v.get('position', 0)) / 1000.0)
        except ValueError:
            pos_s = 0.0
        try:
            dur_val = float(v.get('duration', 0)) / 1000.0
            dur_s = dur_val if dur_val > 0 else None
        except ValueError:
            dur_s = None
        try:
            vol_pct = max(0, min(100, int(round(float(v.get('volumelevel', 0))))))
        except ValueError:
            vol_pct = None
        is_muted = v.get('muted') == '1'
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=pb,
            title=title[:500],
            artist='MPC-HC / MPC-BE',
            position_s=pos_s,
            duration_s=dur_s,
            volume_pct=vol_pct,
            is_muted=is_muted,
            capabilities=self.CAPS,
            timestamp=time.monotonic(),
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        try:
            vars_map = await asyncio.to_thread(self._client.variables)
            snap = self._to_snapshot(vars_map)
        except Exception as exc:
            snap = MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE,
                error_message=f'MPC offline: {type(exc).__name__}',
            )
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired:
            return CommandResult(cmd.id, cmd.target_id, 'rejected', 'Expired or closed')
        try:
            a, args = cmd.action, cmd.args
            if a == 'play':
                await asyncio.to_thread(self._client.command, 887)
            elif a == 'pause':
                await asyncio.to_thread(self._client.command, 888)
            elif a == 'play_pause':
                await asyncio.to_thread(self._client.command, 889)
            elif a == 'stop':
                await asyncio.to_thread(self._client.command, 890)
            elif a == 'next':
                await asyncio.to_thread(self._client.command, 922)
            elif a == 'prev':
                await asyncio.to_thread(self._client.command, 921)
            elif a == 'seek':
                await asyncio.to_thread(self._client.command, -1, {'position': _fmt_hhmmss(float(args.get('seconds', 0)))})
            elif a == 'set_volume':
                pct = max(0, min(100, int(round(float(args.get('percent', 0))))))
                await asyncio.to_thread(self._client.command, -2, {'volume': str(pct)})
            elif a == 'set_mute':
                vars_map = await asyncio.to_thread(self._client.variables)
                cur_muted = vars_map.get('muted') == '1'
                if cur_muted != bool(args.get('is_muted')):
                    await asyncio.to_thread(self._client.command, 909)
            else:
                return CommandResult(cmd.id, cmd.target_id, 'unsupported')
            await self.poll_status()
            return CommandResult(cmd.id, cmd.target_id, 'acknowledged')
        except Exception as exc:
            return CommandResult(cmd.id, cmd.target_id, 'error', str(exc))
