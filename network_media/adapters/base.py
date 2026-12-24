"""
network_media.adapters.base
Abstract base class for network media device adapters.
"""

from abc import ABC, abstractmethod
from typing import Optional, Callable
from ..models import DeviceInfo, MediaSnapshot, Command, CommandResult, ConnectionState, PlaybackState


class BaseDeviceAdapter(ABC):
    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb: Optional[Callable[[MediaSnapshot], None]] = None):
        self.device = device
        self.generation = generation
        self.on_snapshot_cb = on_snapshot_cb
        self._is_closed = False

    @abstractmethod
    async def connect(self) -> bool:
        """Connect to device. Return True if successful."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Gracefully disconnect."""
        pass

    @abstractmethod
    async def execute_command(self, cmd: Command) -> CommandResult:
        """Execute playback or volume command."""
        pass

    @abstractmethod
    async def poll_status(self) -> Optional[MediaSnapshot]:
        """Fetch latest status from device."""
        pass

    def emit_snapshot(self, snapshot: MediaSnapshot):
        """Notify manager about status update."""
        if self.on_snapshot_cb and not self._is_closed:
            try:
                self.on_snapshot_cb(snapshot)
            except Exception:
                pass

    def close(self):
        self._is_closed = True
