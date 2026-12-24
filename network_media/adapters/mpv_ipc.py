"""Direct standalone MPV / mpv.net Windows named-pipe IPC adapter."""
from __future__ import annotations

import asyncio
import math
import time
from typing import Any, Dict, Optional

from .base import BaseDeviceAdapter
from ..local_players import is_valid_mpv_pipe
from ..models import (
    Capability,
    Command,
    CommandResult,
    ConnectionState,
    DeviceInfo,
    MediaSnapshot,
    PlaybackState,
)


class MpvIpcDeviceAdapter(BaseDeviceAdapter):
    DEFAULT_PIPE = r'\\.\pipe\mpvsocket'
    CAPS = frozenset({
        Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE,
        Capability.NEXT, Capability.PREV, Capability.SEEK,
        Capability.VOLUME_ABSOLUTE, Capability.MUTE,
        Capability.REPEAT, Capability.SPEED, Capability.METADATA,
    })

    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None, client: Any = None):
        super().__init__(device, generation, on_snapshot_cb)
        pipe = device.location_url or self.DEFAULT_PIPE
        if not is_valid_mpv_pipe(pipe):
            raise ValueError(f'Invalid MPV pipe path: {pipe!r}')
        self.pipe_path = pipe
        if client is not None:
            self._client = client
        else:
            from mpv_client import MpvClient
            self._client = MpvClient(configured_pipe=pipe)

    async def connect(self) -> bool:
        try:
            snap = await asyncio.to_thread(self._client.read_snapshot)
            return bool(snap)
        except Exception:
            return False

    async def disconnect(self) -> None:
        self.close()

    def _to_snapshot(self, st: Dict[str, Any]) -> MediaSnapshot:
        paused = bool(st.get('pause', True))
        title = str(st.get('media-title') or st.get('filename') or 'MPV').strip()
        artist = str(st.get('metadata/by-key/artist') or st.get('metadata/by-key/Artist') or '').strip() or None
        album = str(st.get('metadata/by-key/album') or st.get('metadata/by-key/Album') or '').strip() or None
        pos = float(st.get('time-pos') or 0.0)
        dur = st.get('duration')
        dur_s = float(dur) if isinstance(dur, (int, float)) and math.isfinite(dur) and dur > 0 else None
        vol = st.get('volume')
        vol_pct = max(0, min(100, int(round(vol)))) if isinstance(vol, (int, float)) and math.isfinite(vol) else None
        mute = st.get('mute') if isinstance(st.get('mute'), bool) else None
        rate = st.get('speed')
        speed = float(rate) if isinstance(rate, (int, float)) and math.isfinite(rate) and 0.25 <= rate <= 4.0 else 1.0
        if st.get('loop-file') in ('inf', 'yes', True, 1):
            rep = 'track'
        elif st.get('loop-playlist') in ('inf', 'yes', True, 1):
            rep = 'playlist'
        else:
            rep = 'off'
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=PlaybackState.PAUSED if paused else PlaybackState.PLAYING,
            title=title[:500],
            artist=artist[:500] if artist else None,
            album=album[:500] if album else None,
            position_s=max(0.0, pos),
            duration_s=dur_s,
            volume_pct=vol_pct,
            is_muted=mute,
            repeat_mode=rep,
            playback_rate=speed,
            capabilities=self.CAPS,
            timestamp=time.monotonic(),
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        try:
            st = await asyncio.to_thread(self._client.read_snapshot)
            if not st:
                snap = MediaSnapshot(self.device.stable_id, self.generation, connection_state=ConnectionState.OFFLINE, error_message='MPV socket offline')
            else:
                snap = self._to_snapshot(st)
        except Exception as exc:
            snap = MediaSnapshot(self.device.stable_id, self.generation, connection_state=ConnectionState.OFFLINE, error_message=f'MPV offline: {type(exc).__name__}')
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired:
            return CommandResult(cmd.id, cmd.target_id, 'rejected', 'Expired or closed')
        try:
            a, args = cmd.action, cmd.args
            if a == 'play':
                res = await asyncio.to_thread(self._client.command, ['set_property', 'pause', False])
            elif a == 'pause':
                res = await asyncio.to_thread(self._client.command, ['set_property', 'pause', True])
            elif a == 'play_pause':
                res = await asyncio.to_thread(self._client.command, ['cycle', 'pause'])
            elif a == 'next':
                res = await asyncio.to_thread(self._client.command, ['playlist-next'])
            elif a == 'prev':
                res = await asyncio.to_thread(self._client.command, ['playlist-prev'])
            elif a == 'seek':
                sec = max(0.0, float(args.get('seconds', 0.0)))
                res = await asyncio.to_thread(self._client.command, ['seek', sec, 'absolute'])
            elif a == 'set_volume':
                pct = max(0, min(100, int(round(float(args.get('percent', 0))))))
                res = await asyncio.to_thread(self._client.command, ['set_property', 'volume', pct])
            elif a == 'set_mute':
                res = await asyncio.to_thread(self._client.command, ['set_property', 'mute', bool(args.get('is_muted'))])
            elif a == 'set_repeat':
                mode = args.get('mode')
                if mode in ('off', 'track', 'playlist'):
                    lf = 'inf' if mode == 'track' else 'no'
                    lp = 'inf' if mode == 'playlist' else 'no'
                    res1 = await asyncio.to_thread(self._client.command, ['set_property', 'loop-file', lf])
                    res2 = await asyncio.to_thread(self._client.command, ['set_property', 'loop-playlist', lp])
                    res = res1 if res1 is not None else res2
                else:
                    val = 'inf' if args.get('enabled') else 'no'
                    res = await asyncio.to_thread(self._client.command, ['set_property', 'loop-file', val])
            elif a == 'set_speed':
                spd = max(0.25, min(4.0, float(args.get('speed', 1.0))))
                res = await asyncio.to_thread(self._client.command, ['set_property', 'speed', spd])
            else:
                return CommandResult(cmd.id, cmd.target_id, 'unsupported')
            if res is None:
                return CommandResult(cmd.id, cmd.target_id, 'error', 'MPV pipe unavailable')
            await self.poll_status()
            return CommandResult(cmd.id, cmd.target_id, 'acknowledged')
        except Exception as exc:
            return CommandResult(cmd.id, cmd.target_id, 'error', str(exc))
