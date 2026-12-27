"""
network_media.models
Immutable data transfer objects and enums for network media devices.
Zero Qt/Windows dependencies - pure Python for maximum testability.
"""

from dataclasses import dataclass, field
from typing import Optional, Set, Dict, Any, FrozenSet
import math
import time
import uuid


class ConnectionState:
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    READY = "ready"
    RECONNECTING = "reconnecting"
    OFFLINE = "offline"
    AUTH_REQUIRED = "auth_required"
    ERROR = "error"


class PlaybackState:
    UNKNOWN = "unknown"
    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"
    BUFFERING = "buffering"


class Capability:
    PLAY = "play"
    PAUSE = "pause"
    PLAY_PAUSE = "play_pause"
    STOP = "stop"
    SEEK = "seek"
    VOLUME_ABSOLUTE = "volume_absolute"
    VOLUME_RELATIVE = "volume_relative"
    MUTE = "mute"
    NEXT = "next"
    PREV = "prev"
    SPEED = "speed"
    REPEAT = "repeat"
    LIKE = "like"
    DISLIKE = "dislike"
    METADATA = "metadata"
    ARTWORK = "artwork"


@dataclass(frozen=True)
class DeviceInfo:
    """Represents a discovered or configured network media device."""
    stable_id: str                          # protocol + UUID/UDN
    friendly_name: str                      # Display name from discovery
    protocol: str                           # 'cast', 'dlna', 'kodi', 'mock'
    address: str                            # IPv4 address
    port: int                               # Port number
    model_name: Optional[str] = None
    vendor: Optional[str] = None
    device_type: Optional[str] = None       # 'tv', 'projector', 'speaker', 'mediaplayer'
    mac: Optional[str] = None               # Hardware MAC if verifiable via L2 ARP
    location_url: Optional[str] = None      # Exact SSDP / UPnP device description URL
    last_seen: float = field(default_factory=time.monotonic)
    reachable: bool = True
    capabilities: FrozenSet[str] = field(default_factory=frozenset)
    alias: Optional[str] = None             # User custom alias
    is_saved: bool = False

    @property
    def display_name(self) -> str:
        return self.alias or self.friendly_name

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stable_id": self.stable_id,
            "friendly_name": self.friendly_name,
            "protocol": self.protocol,
            "address": self.address,
            "port": self.port,
            "model_name": self.model_name,
            "vendor": self.vendor,
            "device_type": self.device_type,
            "mac": self.mac,
            "location_url": self.location_url,
            "alias": self.alias,
            "is_saved": self.is_saved,
            "capabilities": list(self.capabilities)
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DeviceInfo':
        caps = frozenset(data.get("capabilities", []))
        return cls(
            stable_id=data["stable_id"],
            friendly_name=data.get("friendly_name", "Unknown Device"),
            protocol=data.get("protocol", "dlna"),
            address=data.get("address", "127.0.0.1"),
            port=data.get("port", 0),
            model_name=data.get("model_name"),
            vendor=data.get("vendor"),
            device_type=data.get("device_type"),
            mac=data.get("mac"),
            location_url=data.get("location_url"),
            alias=data.get("alias"),
            is_saved=data.get("is_saved", False),
            capabilities=caps
        )


@dataclass(frozen=True)
class MediaSnapshot:
    """Immutable state snapshot from a target media renderer."""
    target_id: str
    generation: int
    connection_state: str = ConnectionState.DISCONNECTED
    playback_state: str = PlaybackState.UNKNOWN
    session_id: Optional[str] = None
    title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    duration_s: Optional[float] = None
    position_s: Optional[float] = None
    playback_rate: Optional[float] = 1.0
    volume_pct: Optional[int] = None        # 0 - 100
    is_muted: Optional[bool] = None
    repeat_mode: Optional[str] = None       # 'off', 'track', 'playlist'
    liked: Optional[bool] = None
    disliked: Optional[bool] = None
    capabilities: FrozenSet[str] = field(default_factory=frozenset)
    timestamp: float = field(default_factory=time.monotonic)
    is_stale: bool = False
    error_message: Optional[str] = None

    def extrapolated_position(self) -> Optional[float]:
        """Extrapolates position smoothly during active playback."""
        if self.playback_state != PlaybackState.PLAYING or self.position_s is None or self.is_stale:
            return self.position_s
        elapsed = (time.monotonic() - self.timestamp) * (self.playback_rate or 1.0)
        pos = self.position_s + elapsed
        if self.duration_s is not None and self.duration_s > 0:
            return min(self.duration_s, max(0.0, pos))
        return max(0.0, pos)


@dataclass(frozen=True)
class Command:
    """Command sent to remote device."""
    target_id: str
    action: str                             # 'play', 'pause', 'play_pause', 'seek', 'set_volume', 'set_mute', 'next', 'prev'
    args: Dict[str, Any] = field(default_factory=dict)
    generation: int = 0
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: Optional[str] = None
    created_at: float = field(default_factory=time.monotonic)
    deadline: float = field(default_factory=lambda: time.monotonic() + 8.0)
    # Local-only completion handle; never serialized to a device or broker.
    receipt: Any = field(default=None, repr=False, compare=False)

    @property
    def is_expired(self) -> bool:
        return time.monotonic() > self.deadline


@dataclass(frozen=True, init=False)
class CommandResult:
    """Outcome of command dispatch."""
    command_id: str
    target_id: str
    status: str                             # 'acknowledged', 'unsupported', 'rejected', 'timeout', 'cancelled', 'error'
    error: Optional[str] = None

    def __init__(
        self,
        command_id: str,
        target_id: str,
        status: Optional[str] = None,
        error: Optional[str] = None,
        outcome: Optional[str] = None
    ):
        final_status = status if status is not None else (outcome if outcome is not None else "acknowledged")
        object.__setattr__(self, "command_id", str(command_id))
        object.__setattr__(self, "target_id", str(target_id))
        object.__setattr__(self, "status", str(final_status))
        object.__setattr__(self, "error", error)

    @property
    def outcome(self) -> str:
        return self.status


def validate_command_args(action: str, args: Dict[str, Any]) -> Optional[str]:
    """
    Validates command arguments strictly according to the unified contract.
    Returns None if valid, or an error description string if rejected.
    """
    if action == "seek":
        if "seconds" not in args:
            return "Missing mandatory argument: 'seconds'"
        val = args["seconds"]
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return "Invalid 'seconds': must be a finite numeric value (not bool)"
        if not math.isfinite(val):
            return "Invalid 'seconds': must be finite (not NaN or Inf)"
        if val < 0.0:
            return "Invalid 'seconds': cannot be negative"
        return None

    elif action == "set_volume":
        if "percent" not in args:
            return "Missing mandatory argument: 'percent'"
        val = args["percent"]
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return "Invalid 'percent': must be a finite numeric value (not bool)"
        if not math.isfinite(val):
            return "Invalid 'percent': must be finite (not NaN or Inf)"
        if not (0.0 <= val <= 100.0):
            return "Invalid 'percent': must be between 0 and 100"
        return None

    elif action == "set_mute":
        if "is_muted" not in args:
            return "Missing mandatory argument: 'is_muted'"
        val = args["is_muted"]
        if not isinstance(val, bool):
            return "Invalid 'is_muted': must be a strict boolean"
        return None

    elif action == "set_speed":
        if "speed" not in args:
            return "Missing mandatory argument: 'speed'"
        val = args["speed"]
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return "Invalid 'speed': must be a finite numeric value (not bool)"
        if not math.isfinite(val):
            return "Invalid 'speed': must be finite (not NaN or Inf)"
        if not (0.25 <= val <= 4.0):
            return "Invalid 'speed': must be between 0.25 and 4.0"
        return None

    elif action == "set_like":
        if type(args.get("liked")) is not bool:
            return "Invalid liked: must be a strict boolean"
        return None

    elif action == "set_dislike":
        if type(args.get("disliked")) is not bool:
            return "Invalid disliked: must be a strict boolean"
        return None

    elif action == "set_repeat":
        if "enabled" not in args or not isinstance(args["enabled"], bool):
            return "Invalid 'enabled': must be a strict boolean"
        if "mode" in args and args["mode"] not in ("off", "track", "playlist"):
            return "Invalid 'mode': must be off, track, or playlist"
        return None

    return None
