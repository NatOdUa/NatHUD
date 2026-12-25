"""
network_media.adapters.mock
Mock device adapter for testing without physical hardware.
"""

import asyncio
import time
from .base import BaseDeviceAdapter
from ..models import (DeviceInfo, MediaSnapshot, Command, CommandResult, 
                      ConnectionState, PlaybackState, Capability)


class MockDeviceAdapter(BaseDeviceAdapter):
    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None):
        super().__init__(device, generation, on_snapshot_cb)
        self.state = PlaybackState.PLAYING
        self.title = "Тестовый Фильм 4K"
        self.artist = "Проектор Wanbo"
        self.album = "Домашний кинотеатр"
        self.duration_s = 7200.0        # 2 часа
        self.position_s = 1500.0        # 25 минут
        self.volume_pct = 65
        self.is_muted = False
        self.speed = 1.0
        self.connected = False
        self.simulate_unresponsive = False

    async def connect(self) -> bool:
        if self.simulate_unresponsive:
            await asyncio.sleep(2.0)
            return False
        self.connected = True
        snap = self._create_snapshot(ConnectionState.READY)
        self.emit_snapshot(snap)
        return True

    async def disconnect(self) -> None:
        self.connected = False
        self.close()

    def _create_snapshot(self, conn_state=ConnectionState.READY) -> MediaSnapshot:
        caps = {
            Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE, 
            Capability.SEEK, Capability.VOLUME_ABSOLUTE, Capability.MUTE,
            Capability.METADATA
        }
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=conn_state,
            playback_state=self.state,
            session_id="mock_session_1",
            title=self.title,
            artist=self.artist,
            album=self.album,
            duration_s=self.duration_s,
            position_s=self.position_s,
            playback_rate=self.speed,
            volume_pct=self.volume_pct,
            is_muted=self.is_muted,
            capabilities=caps,
            timestamp=time.monotonic()
        )

    async def poll_status(self) -> MediaSnapshot:
        if not self.connected or self.simulate_unresponsive:
            return MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE,
                playback_state=PlaybackState.UNKNOWN,
                is_stale=True,
                error_message="Device unreachable"
            )
        snap = self._create_snapshot()
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self.simulate_unresponsive:
            await asyncio.sleep(0.05)
            return CommandResult(cmd.id, cmd.target_id, "timeout", "Device timed out")

        action = cmd.action
        if action == "play":
            self.state = PlaybackState.PLAYING
        elif action == "pause":
            self.state = PlaybackState.PAUSED
        elif action == "play_pause":
            self.state = PlaybackState.PAUSED if self.state == PlaybackState.PLAYING else PlaybackState.PLAYING
        elif action == "seek":
            sec = cmd.args.get("position_s", cmd.args.get("seconds", 0.0))
            self.position_s = max(0.0, min(self.duration_s, float(sec)))
        elif action == "set_volume":
            vol = cmd.args.get("volume_pct", cmd.args.get("percent", 50))
            self.volume_pct = max(0, min(100, int(vol)))
        elif action == "set_mute":
            m = cmd.args.get("is_muted", False)
            self.is_muted = bool(m)
        else:
            return CommandResult(cmd.id, cmd.target_id, "unsupported", f"Action {action} not supported")

        snap = self._create_snapshot()
        self.emit_snapshot(snap)
        return CommandResult(cmd.id, cmd.target_id, "acknowledged")
