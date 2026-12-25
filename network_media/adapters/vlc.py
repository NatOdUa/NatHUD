"""Direct VLC HTTP Lua interface adapter (default http://127.0.0.1:8080)."""
from __future__ import annotations

import asyncio
import base64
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
    load_player_secret,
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


def _first_nonempty(*vals) -> str:
    for v in vals:
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ''


class VlcHttpClient:
    def __init__(self, host: str = '127.0.0.1', port: int = 8080, password: Optional[str] = None, timeout_s: float = 2.5):
        if not is_safe_local_or_lan_host(host, port):
            raise ValueError(f'Unsafe VLC endpoint rejected: {host}:{port}')
        self.base_url = f'http://{host}:{port}'
        self.timeout_s = timeout_s
        self._opener = build_local_http_opener()
        self._auth_header: Optional[str] = None
        if password is not None:
            token = base64.b64encode(f':{password}'.encode('utf-8')).decode('ascii')
            self._auth_header = f'Basic {token}'

    def status(self, command: Optional[str] = None, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        qs = {}
        if command:
            qs['command'] = command
        if params:
            qs.update(params)
        url = f'{self.base_url}/requests/status.json'
        if qs:
            url += '?' + urllib.parse.urlencode(qs)
        headers = {'Accept': 'application/json'}
        if self._auth_header:
            headers['Authorization'] = self._auth_header
        req = urllib.request.Request(url, headers=headers, method='GET')
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            raw = read_bounded_http(resp, MAX_LOCAL_HTTP_BYTES)
        data = json.loads(raw.decode('utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Invalid VLC status payload')
        return data

    def fetch_art(self) -> Optional[bytes]:
        headers = {}
        if self._auth_header:
            headers['Authorization'] = self._auth_header
        req = urllib.request.Request(f'{self.base_url}/art', headers=headers, method='GET')
        try:
            with self._opener.open(req, timeout=self.timeout_s) as resp:
                raw = read_bounded_http(resp, 524288)
            if raw.startswith(b'\xff\xd8\xff') or raw.startswith(b'\x89PNG\r\n\x1a\n'):
                return raw
            return None
        except Exception:
            return None


class VlcDeviceAdapter(BaseDeviceAdapter):
    CAPS = frozenset({
        Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE, Capability.STOP,
        Capability.NEXT, Capability.PREV, Capability.SEEK,
        Capability.VOLUME_ABSOLUTE, Capability.MUTE,
        Capability.REPEAT, Capability.SPEED, Capability.METADATA,
    })

    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None, client: Optional[VlcHttpClient] = None):
        super().__init__(device, generation, on_snapshot_cb)
        if client is not None:
            self._client = client
        else:
            pwd = load_player_secret('vlc', device.address, device.port or 8080)
            self._client = VlcHttpClient(device.address, device.port or 8080, password=pwd)
        self._last_non_zero_vol = 256

    async def connect(self) -> bool:
        try:
            await asyncio.to_thread(self._client.status)
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        self.close()

    def _to_snapshot(self, st: Dict[str, Any]) -> MediaSnapshot:
        state_str = str(st.get('state', '')).lower()
        pb = {'playing': PlaybackState.PLAYING, 'paused': PlaybackState.PAUSED, 'stopped': PlaybackState.IDLE}.get(state_str, PlaybackState.UNKNOWN)
        info = st.get('information') if isinstance(st.get('information'), dict) else {}
        cat = info.get('category') if isinstance(info.get('category'), dict) else {}
        meta = cat.get('meta') if isinstance(cat.get('meta'), dict) else {}
        title = _first_nonempty(meta.get('title'), meta.get('filename')) or ('VLC' if pb == PlaybackState.IDLE else 'VLC Media')
        artist = _first_nonempty(meta.get('artist'), meta.get('now_playing')) or None
        album = _first_nonempty(meta.get('album')) or None
        raw_vol = st.get('volume', 0)
        vol_int = int(raw_vol) if isinstance(raw_vol, (int, float)) and math.isfinite(raw_vol) else 0
        if vol_int > 0:
            self._last_non_zero_vol = min(256, vol_int)
        vol_pct = max(0, min(100, round(vol_int * 100 / 256)))
        is_muted = vol_int == 0
        pos = float(st.get('time', 0) or 0)
        dur = st.get('length')
        dur_s = float(dur) if isinstance(dur, (int, float)) and dur > 0 else None
        rate = st.get('rate')
        speed = float(rate) if isinstance(rate, (int, float)) and not isinstance(rate, bool) and 0.25 <= rate <= 4.0 else 1.0
        if st.get('repeat'):
            repeat_mode = 'track'
        elif st.get('loop'):
            repeat_mode = 'playlist'
        else:
            repeat_mode = 'off'
        self._last_repeat_flags = (bool(st.get('repeat')), bool(st.get('loop')))
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=pb,
            title=title[:500],
            artist=artist[:500] if artist else None,
            album=album[:500] if album else None,
            position_s=max(0.0, pos),
            duration_s=dur_s,
            volume_pct=vol_pct,
            is_muted=is_muted,
            repeat_mode=repeat_mode,
            playback_rate=speed,
            capabilities=self.CAPS,
            timestamp=time.monotonic(),
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        try:
            st = await asyncio.to_thread(self._client.status)
            snap = self._to_snapshot(st)
        except Exception as exc:
            snap = MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE,
                error_message=f'VLC offline: {type(exc).__name__}',
            )
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired:
            return CommandResult(cmd.id, cmd.target_id, 'rejected', 'Expired or closed')
        try:
            action, args = cmd.action, cmd.args
            if action == 'play':
                st = await asyncio.to_thread(self._client.status)
                if str(st.get('state', '')).lower() != 'playing':
                    st = await asyncio.to_thread(self._client.status, 'pl_pause')
            elif action == 'pause':
                st = await asyncio.to_thread(self._client.status)
                if str(st.get('state', '')).lower() == 'playing':
                    st = await asyncio.to_thread(self._client.status, 'pl_pause')
            elif action == 'play_pause':
                st = await asyncio.to_thread(self._client.status, 'pl_pause')
            elif action == 'stop':
                st = await asyncio.to_thread(self._client.status, 'pl_stop')
            elif action == 'next':
                st = await asyncio.to_thread(self._client.status, 'pl_next')
            elif action == 'prev':
                st = await asyncio.to_thread(self._client.status, 'pl_previous')
            elif action == 'seek':
                sec = int(max(0, round(float(args.get('seconds', 0)))))
                st = await asyncio.to_thread(self._client.status, 'seek', {'val': str(sec)})
            elif action == 'set_volume':
                pct = max(0, min(100, int(round(float(args.get('percent', 0))))))
                vlc_vol = round(pct * 256 / 100)
                st = await asyncio.to_thread(self._client.status, 'volume', {'val': str(vlc_vol)})
            elif action == 'set_mute':
                mute = bool(args.get('is_muted'))
                target_vol = 0 if mute else (self._last_non_zero_vol or 256)
                st = await asyncio.to_thread(self._client.status, 'volume', {'val': str(target_vol)})
            elif action == 'set_repeat':
                mode = args.get('mode')
                if mode in ('off', 'track', 'playlist'):
                    want_rep, want_loop = {'off': (False, False), 'track': (True, False), 'playlist': (False, True)}[mode]
                    cur_rep, cur_loop = getattr(self, '_last_repeat_flags', (False, False))
                    st = None
                    if cur_rep != want_rep:
                        st = await asyncio.to_thread(self._client.status, 'pl_repeat')
                    if cur_loop != want_loop:
                        st = await asyncio.to_thread(self._client.status, 'pl_loop')
                    if st is None:
                        st = await asyncio.to_thread(self._client.status)
                else:
                    st = await asyncio.to_thread(self._client.status, 'pl_repeat')
            elif action == 'set_speed':
                spd = max(0.25, min(4.0, float(args.get('speed', 1.0))))
                st = await asyncio.to_thread(self._client.status, 'rate', {'val': f'{spd:.2f}'})
            else:
                return CommandResult(cmd.id, cmd.target_id, 'unsupported')
            self.emit_snapshot(self._to_snapshot(st))
            return CommandResult(cmd.id, cmd.target_id, 'acknowledged')
        except Exception as exc:
            return CommandResult(cmd.id, cmd.target_id, 'error', str(exc))
