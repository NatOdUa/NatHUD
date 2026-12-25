"""
network_media.adapters.kodi
Kodi JSON-RPC v12 LAN adapter integrated into BaseDeviceAdapter & NetworkWorker.
"""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import math
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .base import BaseDeviceAdapter
from ..discovery import is_safe_lan_location
from ..models import (
    Capability,
    Command,
    CommandResult,
    ConnectionState,
    DeviceInfo,
    MediaSnapshot,
    PlaybackState,
)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class KodiSnapshot:
    title: str
    artist: str
    state: str
    position_ms: int
    duration_ms: int
    volume: int
    muted: bool
    ts: float
    player_id: Optional[int] = None


class KodiJsonRpcClient:
    MAX_RESPONSE_BYTES = 262144

    def __init__(
        self,
        host: str,
        port: int = 8080,
        timeout_s: float = 3.0,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        if not isinstance(host, str) or not isinstance(port, int) or isinstance(port, bool):
            raise ValueError("Explicit IPv4 host and port required")
        if str(ipaddress.IPv4Address(host)) != host or not 1 <= port <= 65535:
            raise ValueError("Invalid Kodi endpoint")
        self.base_url = f"http://{host}:{port}/jsonrpc"
        if not is_safe_lan_location(self.base_url):
            raise ValueError(f"Unsafe non-LAN Kodi address rejected: {self.base_url}")
        self.timeout_s = timeout_s
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler)
        self._req_id = 0
        self._id_lock = threading.Lock()
        self._auth_header: Optional[str] = None
        if username is not None and password is not None and (username or password):
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            self._auth_header = f"Basic {token}"

    def rpc(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        with self._id_lock:
            self._req_id += 1
            request_id = self._req_id
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self._auth_header:
            headers["Authorization"] = self._auth_header
        req = urllib.request.Request(
            self.base_url,
            data=payload,
            headers=headers,
            method="POST",
        )
        with self._opener.open(req, timeout=self.timeout_s) as resp:
            raw = resp.read(self.MAX_RESPONSE_BYTES + 1)
            if len(raw) > self.MAX_RESPONSE_BYTES:
                raise ValueError("Kodi JSON-RPC response exceeded byte limit")
            data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or data.get("jsonrpc") != "2.0" or data.get("id") != request_id:
            raise RuntimeError("Kodi RPC response correlation mismatch")
        if "error" in data:
            raise RuntimeError(f"Kodi RPC error: {data['error']}")
        if "result" not in data:
            raise RuntimeError("Kodi RPC response missing result")
        return data["result"]

    def poll_snapshot(self) -> KodiSnapshot:
        players = self.rpc("Player.GetActivePlayers")
        if not isinstance(players, list):
            raise RuntimeError("Invalid active players payload")
        app_props = self.rpc("Application.GetProperties", {"properties": ["volume", "muted"]})
        if not isinstance(app_props, dict):
            raise RuntimeError("Invalid application properties payload")
        vol = app_props.get("volume")
        muted = app_props.get("muted")
        if type(vol) is not int or not 0 <= vol <= 100 or type(muted) is not bool:
            raise RuntimeError("Invalid Kodi volume/mute readback")
        if not players:
            return KodiSnapshot("", "", "idle", 0, 0, vol, muted, time.monotonic(), None)
        if len(players) > 1:
            raise RuntimeError("Multiple active Kodi players")
        pid = players[0].get("playerid")
        if type(pid) is not int or pid < 0:
            raise RuntimeError("Invalid Kodi player ID")
        props = self.rpc(
            "Player.GetProperties",
            {"playerid": pid, "properties": ["speed", "time", "totaltime"]},
        )
        item = self.rpc(
            "Player.GetItem",
            {"playerid": pid, "properties": ["title", "artist"]},
        ).get("item", {})

        def _to_ms(t: Dict[str, Any]) -> int:
            return (
                int(t.get("hours", 0)) * 3600
                + int(t.get("minutes", 0)) * 60
                + int(t.get("seconds", 0))
            ) * 1000 + int(t.get("milliseconds", 0))

        speed = props.get("speed", 0)
        state = "playing" if speed else "paused"
        artist_val = item.get("artist") or ""
        if isinstance(artist_val, list):
            artist_val = ", ".join(str(a) for a in artist_val)
        return KodiSnapshot(
            title=str(item.get("title") or item.get("label") or ""),
            artist=str(artist_val),
            state=state,
            position_ms=_to_ms(props.get("time", {})),
            duration_ms=_to_ms(props.get("totaltime", {})),
            volume=vol,
            muted=muted,
            ts=time.monotonic(),
            player_id=pid,
        )

    def play_pause(self, player_id: int, play: Optional[bool] = None) -> bool:
        if type(player_id) is not int or player_id < 0:
            raise ValueError("Explicit non-negative player_id required")
        params: Dict[str, Any] = {"playerid": player_id}
        if play is not None:
            params["play"] = bool(play)
        res = self.rpc("Player.PlayPause", params)
        if not isinstance(res, dict) or type(res.get("speed")) is not int:
            return False
        if play is True:
            return res["speed"] != 0
        if play is False:
            return res["speed"] == 0
        return True

    def set_volume(self, volume: int) -> int:
        if isinstance(volume, bool) or not isinstance(volume, int):
            raise ValueError("Integer volume required")
        bounded = max(0, min(100, volume))
        res = self.rpc("Application.SetVolume", {"volume": bounded})
        if type(res) is not int or not 0 <= res <= 100:
            raise RuntimeError("Invalid SetVolume response")
        return res


class KodiDeviceAdapter(BaseDeviceAdapter):
    """Async adapter bridging KodiJsonRpcClient to BaseDeviceAdapter & NetworkWorker."""

    def __init__(
        self,
        device: DeviceInfo,
        generation: int,
        on_snapshot_cb=None,
        timeout_s: float = 3.0,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        super().__init__(device, generation, on_snapshot_cb)
        if username is None and password is None:
            from ..kodi_credentials import load_credentials
            username, password = load_credentials(device.address, device.port)
        self._client = KodiJsonRpcClient(
            device.address,
            device.port,
            timeout_s=timeout_s,
            username=username,
            password=password,
        )
        self._active_player_id: Optional[int] = None

    def _to_media_snapshot(self, kodi_snap: KodiSnapshot, conn_state: str = ConnectionState.READY) -> MediaSnapshot:
        state_map = {
            "playing": PlaybackState.PLAYING,
            "paused": PlaybackState.PAUSED,
            "idle": PlaybackState.IDLE,
        }
        caps = frozenset({
            Capability.PLAY,
            Capability.PAUSE,
            Capability.PLAY_PAUSE,
            Capability.STOP,
            Capability.SEEK,
            Capability.VOLUME_ABSOLUTE,
            Capability.MUTE,
            Capability.NEXT,
            Capability.PREV,
            Capability.METADATA,
        })
        if kodi_snap.player_id is None:
            caps = frozenset({Capability.VOLUME_ABSOLUTE, Capability.MUTE})
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=conn_state,
            playback_state=state_map.get(kodi_snap.state, PlaybackState.UNKNOWN),
            title=kodi_snap.title or None,
            artist=kodi_snap.artist or None,
            position_s=kodi_snap.position_ms / 1000.0,
            duration_s=kodi_snap.duration_ms / 1000.0,
            volume_pct=kodi_snap.volume,
            is_muted=kodi_snap.muted,
            capabilities=caps,
        )

    async def connect(self) -> bool:
        if self._is_closed:
            return False
        try:
            snap = await self.poll_status()
            return snap is not None and snap.connection_state == ConnectionState.READY
        except Exception:
            return False

    async def disconnect(self) -> None:
        self.close()

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        kodi_snap = await asyncio.to_thread(self._client.poll_snapshot)
        if kodi_snap is None or self._is_closed:
            return None
        self._active_player_id = kodi_snap.player_id
        ms = self._to_media_snapshot(kodi_snap)
        self.emit_snapshot(ms)
        return ms

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired or cmd.generation != self.generation or cmd.target_id != self.device.stable_id:
            return CommandResult(cmd.id, self.device.stable_id, "rejected", "stale, expired, or closed target")

        def _exec() -> bool:
            def guard():
                if self._is_closed or cmd.is_expired:
                    raise ValueError("Command expired or target closed")
            guard()
            if cmd.action in ("volume_absolute", "set_volume"):
                raw_vol = cmd.args.get("percent")
                if raw_vol is None:
                    raw_vol = cmd.args.get("volume", cmd.args.get("value"))
                if isinstance(raw_vol, bool) or not isinstance(raw_vol, (int, float)) or not math.isfinite(raw_vol):
                    raise ValueError("Invalid volume argument")
                vol = max(0, min(100, int(round(raw_vol))))
                return self._client.set_volume(vol) == vol

            if cmd.action in ("mute", "set_mute"):
                muted = cmd.args.get("is_muted")
                if muted is None:
                    muted = cmd.args.get("muted")
                if not isinstance(muted, bool):
                    raise ValueError("Boolean mute state required")
                res = self._client.rpc("Application.SetMute", {"mute": muted})
                return res is muted

            players = self._client.rpc("Player.GetActivePlayers")
            if not isinstance(players, list) or len(players) != 1 or type(players[0].get("playerid")) is not int:
                return False
            pid = players[0]["playerid"]
            if pid < 0:
                return False
            guard()
            self._active_player_id = pid

            if cmd.action == "play_pause":
                return self._client.play_pause(pid, play=None)
            if cmd.action == "play":
                return self._client.play_pause(pid, play=True)
            if cmd.action == "pause":
                return self._client.play_pause(pid, play=False)
            if cmd.action == "stop":
                return self._client.rpc("Player.Stop", {"playerid": pid}) == "OK"
            if cmd.action == "next":
                return self._client.rpc("Player.GoTo", {"playerid": pid, "to": "next"}) == "OK"
            if cmd.action == "prev":
                return self._client.rpc("Player.GoTo", {"playerid": pid, "to": "previous"}) == "OK"
            if cmd.action == "seek":
                if "seconds" in cmd.args:
                    sec_val = cmd.args["seconds"]
                    if isinstance(sec_val, bool) or not isinstance(sec_val, (int, float)) or not math.isfinite(sec_val) or sec_val < 0:
                        raise ValueError("Invalid seek seconds")
                    pos_ms = int(round(float(sec_val) * 1000))
                elif "position_s" in cmd.args:
                    sec_val = cmd.args["position_s"]
                    if isinstance(sec_val, bool) or not isinstance(sec_val, (int, float)) or not math.isfinite(sec_val) or sec_val < 0:
                        raise ValueError("Invalid seek position_s")
                    pos_ms = int(round(float(sec_val) * 1000))
                elif "position_ms" in cmd.args:
                    ms_val = cmd.args["position_ms"]
                    if isinstance(ms_val, bool) or not isinstance(ms_val, (int, float)) or not math.isfinite(ms_val) or ms_val < 0:
                        raise ValueError("Invalid seek position_ms")
                    pos_ms = int(round(float(ms_val)))
                else:
                    raise ValueError("Missing seek target")
                sec = pos_ms // 1000
                h, rem = divmod(sec, 3600)
                m, s = divmod(rem, 60)
                res = self._client.rpc(
                    "Player.Seek",
                    {"playerid": pid, "value": {"time": {"hours": h, "minutes": m, "seconds": s, "milliseconds": pos_ms % 1000}}},
                )
                if not isinstance(res, dict) or not isinstance(res.get("time"), dict):
                    return False
                t = res["time"]
                if not all(type(t.get(k)) is int and t[k] >= 0 for k in ("hours", "minutes", "seconds", "milliseconds")):
                    return False
                actual_ms = (
                    int(t.get("hours", 0)) * 3600
                    + int(t.get("minutes", 0)) * 60
                    + int(t.get("seconds", 0))
                ) * 1000 + int(t.get("milliseconds", 0))
                return abs(actual_ms - pos_ms) <= 2000
            raise ValueError(f"Unsupported action: {cmd.action}")

        try:
            ok = await asyncio.to_thread(_exec)
            return CommandResult(cmd.id, self.device.stable_id, "acknowledged" if ok else "rejected", None if ok else "rejected by kodi")
        except Exception as exc:
            return CommandResult(cmd.id, self.device.stable_id, "error", str(exc))
