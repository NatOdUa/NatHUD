"""
media_router.py
State machine managing target routing between local audio/video and remote network devices.
Guarantees strict isolation: local commands never touch remote, remote commands never touch local.
Pure Python, 100% unit-testable without Qt or network sockets.
"""

import math
from typing import Optional, Callable, Any, Dict
from network_media.models import DeviceInfo, MediaSnapshot, Command, CommandResult


class MediaRouter:
    """
    Manages active target ('local' or 'remote:<stable_id>') and generation token.
    Dispatches media commands strictly to the active target.
    """
    TARGET_LOCAL = "local"

    def __init__(self):
        self._target: str = self.TARGET_LOCAL
        self._active_device: Optional[DeviceInfo] = None
        self._generation: int = 0
        self._last_remote_snapshot: Optional[MediaSnapshot] = None

    @property
    def target(self) -> str:
        return self._target

    @property
    def is_remote(self) -> bool:
        return self._target != self.TARGET_LOCAL

    @property
    def active_device(self) -> Optional[DeviceInfo]:
        return self._active_device if self.is_remote else None

    @property
    def generation(self) -> int:
        return self._generation

    @property
    def last_remote_snapshot(self) -> Optional[MediaSnapshot]:
        return self._last_remote_snapshot

    def update_snapshot(self, snapshot: MediaSnapshot):
        """Update cached snapshot if it matches current target and generation."""
        if self.is_remote and self._active_device:
            if snapshot.target_id == self._active_device.stable_id and snapshot.generation == self._generation:
                if self._last_remote_snapshot is not None and snapshot.timestamp < self._last_remote_snapshot.timestamp:
                    return False
                self._last_remote_snapshot = snapshot
                return True
        return False

    def select_local(self) -> int:
        """Switch target to local PC. Increments generation token."""
        self._target = self.TARGET_LOCAL
        self._active_device = None
        self._last_remote_snapshot = None
        self._generation += 1
        return self._generation

    def select_remote(self, device: DeviceInfo) -> int:
        """Switch target to specified remote device. Increments generation token."""
        self._target = f"remote:{device.stable_id}"
        self._active_device = device
        self._last_remote_snapshot = None
        self._generation += 1
        return self._generation

    # --- Routing Helper Methods ---

    def route_command(
        self,
        action: str,
        args: Dict[str, Any],
        local_handler: Callable[..., Any],
        remote_handler: Callable[[Command], Any]
    ) -> Any:
        """
        Routes command strictly to either local_handler or remote_handler based on target.
        """
        if not self.is_remote:
            return local_handler()
        else:
            if not self._active_device:
                return None
            cmd = Command(
                target_id=self._active_device.stable_id,
                action=action,
                args=args,
                generation=self._generation,
                session_id=self._last_remote_snapshot.session_id if self._last_remote_snapshot else None
            )
            return remote_handler(cmd)

    def route_play_pause(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        return self.route_command("play_pause", {}, local_fn, remote_fn)

    def route_play(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        return self.route_command("play", {}, local_fn, remote_fn)

    def route_pause(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        return self.route_command("pause", {}, local_fn, remote_fn)

    def route_next(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        return self.route_command("next", {}, local_fn, remote_fn)

    def route_prev(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        return self.route_command("prev", {}, local_fn, remote_fn)

    def route_seek(self, seconds: float, local_fn: Callable[[float], Any], remote_fn: Callable[[Command], Any]) -> Any:
        # Validate seconds: strictly reject invalid/non-numeric/NaN/Inf/negative
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            return None
        if not math.isfinite(seconds) or seconds < 0:
            return None
        sec = float(seconds)

        if not self.is_remote:
            return local_fn(sec)
        else:
            if not self._active_device:
                return None
            cmd = Command(
                target_id=self._active_device.stable_id,
                action="seek",
                args={"seconds": sec},
                generation=self._generation,
                session_id=self._last_remote_snapshot.session_id if self._last_remote_snapshot else None
            )
            return remote_fn(cmd)

    def route_volume(self, percent: int, local_fn: Callable[[int], Any], remote_fn: Callable[[Command], Any]) -> Any:
        # Validate percent: strictly reject invalid/non-numeric/NaN/Inf/out-of-range
        if isinstance(percent, bool) or not isinstance(percent, (int, float)):
            return None
        if not math.isfinite(percent) or not (0 <= percent <= 100):
            return None
        pct = int(round(percent))

        if not self.is_remote:
            return local_fn(pct)
        else:
            if not self._active_device:
                return None
            cmd = Command(
                target_id=self._active_device.stable_id,
                action="set_volume",
                args={"percent": pct},
                generation=self._generation,
                session_id=self._last_remote_snapshot.session_id if self._last_remote_snapshot else None
            )
            return remote_fn(cmd)

    def route_mute(self, is_muted: bool, local_fn: Callable[[bool], Any], remote_fn: Callable[[Command], Any]) -> Any:
        if not isinstance(is_muted, bool):
            return None
        m = bool(is_muted)
        if not self.is_remote:
            return local_fn(m)
        else:
            if not self._active_device:
                return None
            cmd = Command(
                target_id=self._active_device.stable_id,
                action="set_mute",
                args={"is_muted": m},
                generation=self._generation,
                session_id=self._last_remote_snapshot.session_id if self._last_remote_snapshot else None
            )
            return remote_fn(cmd)

    def route_toggle_mute(self, local_fn: Callable[[], Any], remote_fn: Callable[[Command], Any]) -> Any:
        if not self.is_remote:
            return local_fn()
        else:
            if not self._active_device:
                return None
            cur_muted = False
            if self._last_remote_snapshot and self._last_remote_snapshot.is_muted is not None:
                cur_muted = bool(self._last_remote_snapshot.is_muted)
            cmd = Command(
                target_id=self._active_device.stable_id,
                action="set_mute",
                args={"is_muted": not cur_muted},
                generation=self._generation,
                session_id=self._last_remote_snapshot.session_id if self._last_remote_snapshot else None
            )
            return remote_fn(cmd)
