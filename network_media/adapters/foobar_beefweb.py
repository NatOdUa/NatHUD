"""Direct Foobar2000 / DeaDBeeF foo_beefweb HTTP REST adapter (default http://127.0.0.1:8880)."""
from __future__ import annotations

import asyncio
import json
import math
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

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


def _linear_pct_to_db(pct: int, vmin: float, vmax: float) -> float:
    if pct <= 0:
        return vmin
    if pct >= 100:
        return vmax
    # Standard perceptual dB mapping bounded to beefweb's reported min..max.
    db = 20.0 * math.log10(pct / 100.0)
    return max(vmin, min(vmax, db))


def _db_to_linear_pct(val: float, vmin: float, vmax: float) -> int:
    if val <= vmin + 0.05:
        return 0
    if val >= vmax - 0.05:
        return 100
    pct = 100.0 * (10.0 ** (val / 20.0))
    return max(0, min(100, round(pct)))


class FoobarBeefwebClient:
    def __init__(self, host: str = '127.0.0.1', port: int = 8880, timeout_s: float = 2.0):
        if not is_safe_local_or_lan_host(host, port):
            raise ValueError(f'Unsafe Beefweb endpoint rejected: {host}:{port}')
        self.base_url = f'http://{host}:{port}'
        self.timeout_s = timeout_s
        self._opener = build_local_http_opener()

    def get_player(self) -> Dict[str, Any]:
        cols = urllib.parse.quote('%title%,%artist%,%album%')
        url = f'{self.base_url}/api/player?columns={cols}'
        req = urllib.request.Request(url, headers={'Accept': 'application/json'}, method='GET')
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            raw = read_bounded_http(resp, MAX_LOCAL_HTTP_BYTES)
        data = json.loads(raw.decode('utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('player'), dict):
            raise ValueError('Invalid beefweb player payload')
        return data['player']

    def post(self, path: str, body: Optional[Dict[str, Any]] = None) -> None:
        raw_body = json.dumps(body).encode('utf-8') if body is not None else b''
        headers = {'Content-Type': 'application/json'} if body is not None else {}
        req = urllib.request.Request(f'{self.base_url}{path}', data=raw_body, headers=headers, method='POST')
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            read_bounded_http(resp, 65536)


class FoobarDeviceAdapter(BaseDeviceAdapter):
    CAPS = frozenset({
        Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE, Capability.STOP,
        Capability.NEXT, Capability.PREV, Capability.SEEK,
        Capability.VOLUME_ABSOLUTE, Capability.MUTE, Capability.REPEAT, Capability.METADATA,
    })

    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None, client: Optional[FoobarBeefwebClient] = None):
        super().__init__(device, generation, on_snapshot_cb)
        self._client = client if client is not None else FoobarBeefwebClient(device.address, device.port or 8880)
        self._vol_bounds = (-100.0, 0.0)

    async def connect(self) -> bool:
        try:
            await asyncio.to_thread(self._client.get_player)
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        self.close()

    def _to_snapshot(self, pl: Dict[str, Any]) -> MediaSnapshot:
        state_str = str(pl.get('playbackState', '')).lower()
        pb = {'playing': PlaybackState.PLAYING, 'paused': PlaybackState.PAUSED, 'stopped': PlaybackState.IDLE}.get(state_str, PlaybackState.UNKNOWN)
        item = pl.get('activeItem') if isinstance(pl.get('activeItem'), dict) else {}
        cols = item.get('columns') if isinstance(item.get('columns'), list) else []
        title = str(cols[0]).strip() if len(cols) > 0 and cols[0] else 'Foobar2000'
        artist = str(cols[1]).strip() if len(cols) > 1 and cols[1] else None
        album = str(cols[2]).strip() if len(cols) > 2 and cols[2] else None
        pos_s = float(item.get('position') or 0.0)
        dur = item.get('duration')
        dur_s = float(dur) if isinstance(dur, (int, float)) and dur > 0 else None
        vol = pl.get('volume') if isinstance(pl.get('volume'), dict) else {}
        vmin = float(vol.get('min', -100.0))
        vmax = float(vol.get('max', 0.0))
        self._vol_bounds = (vmin, vmax)
        vtype = str(vol.get('type', 'db')).lower()
        vval = float(vol.get('value', 0.0))
        vol_pct = max(0, min(100, round(vval))) if vtype == 'linear' else _db_to_linear_pct(vval, vmin, vmax)
        is_muted = bool(vol.get('isMuted', False))
        pb_mode = str(pl.get('playbackMode', 'default')).lower()
        repeat_mode = 'track' if 'track' in pb_mode else 'playlist' if 'repeat' in pb_mode else 'off'
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=pb,
            title=title[:500],
            artist=artist[:500] if artist else None,
            album=album[:500] if album else None,
            position_s=max(0.0, pos_s),
            duration_s=dur_s,
            volume_pct=vol_pct,
            is_muted=is_muted,
            repeat_mode=repeat_mode,
            capabilities=self.CAPS,
            timestamp=time.monotonic(),
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        try:
            pl = await asyncio.to_thread(self._client.get_player)
            snap = self._to_snapshot(pl)
        except Exception as exc:
            snap = MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE,
                error_message=f'Foobar2000 offline: {type(exc).__name__}',
            )
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired:
            return CommandResult(cmd.id, cmd.target_id, 'rejected', 'Expired or closed')
        try:
            a, args = cmd.action, cmd.args
            if a == 'play':
                await asyncio.to_thread(self._client.post, '/api/player/play')
            elif a == 'pause':
                await asyncio.to_thread(self._client.post, '/api/player/pause')
            elif a == 'play_pause':
                await asyncio.to_thread(self._client.post, '/api/player/pause/toggle')
            elif a == 'stop':
                await asyncio.to_thread(self._client.post, '/api/player/stop')
            elif a == 'next':
                await asyncio.to_thread(self._client.post, '/api/player/next')
            elif a == 'prev':
                await asyncio.to_thread(self._client.post, '/api/player/previous')
            elif a == 'seek':
                sec = max(0.0, float(args.get('seconds', 0.0)))
                await asyncio.to_thread(self._client.post, '/api/player', {'position': sec})
            elif a == 'set_volume':
                pct = max(0, min(100, int(round(float(args.get('percent', 0))))))
                val = _linear_pct_to_db(pct, *self._vol_bounds)
                await asyncio.to_thread(self._client.post, '/api/player', {'volume': val})
            elif a == 'set_mute':
                await asyncio.to_thread(self._client.post, '/api/player', {'isMuted': bool(args.get('is_muted'))})
            elif a == 'set_repeat':
                mode = args.get('mode')
                if mode in ('off', 'playlist', 'track'):
                    pb_mode = {'off': 0, 'playlist': 1, 'track': 2}[mode]
                else:
                    pb_mode = 2 if args.get('enabled') else 0
                await asyncio.to_thread(self._client.post, '/api/player', {'playbackMode': pb_mode})
            else:
                return CommandResult(cmd.id, cmd.target_id, 'unsupported')
            await self.poll_status()
            return CommandResult(cmd.id, cmd.target_id, 'acknowledged')
        except Exception as exc:
            return CommandResult(cmd.id, cmd.target_id, 'error', str(exc))
