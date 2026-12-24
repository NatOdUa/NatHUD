"""
network_media.registry
Device Registry managing discovered, saved, and aliased network media devices.
Thread-safe in memory; handles deduplication, stable IDs, and config serialization.
"""

import time
import logging
from typing import Dict, List, Optional, Any
from .models import DeviceInfo

logger = logging.getLogger(__name__)


class DeviceRegistry:
    def __init__(self):
        self._devices: Dict[str, DeviceInfo] = {}

    def get(self, stable_id: str) -> Optional[DeviceInfo]:
        return self._devices.get(stable_id)

    def get_all(self) -> List[DeviceInfo]:
        return list(self._devices.values())

    def get_saved(self) -> List[DeviceInfo]:
        return [d for d in self._devices.values() if d.is_saved]

    def add_or_update(self, new_dev: DeviceInfo) -> DeviceInfo:
        """
        Merge newly discovered device into registry.
        Preserves user alias, saved status, and location_url if previously known.
        """
        existing = self._devices.get(new_dev.stable_id)
        if existing:
            # Preserve user alias and saved status
            alias = existing.alias if existing.alias is not None else new_dev.alias
            is_saved = existing.is_saved or new_dev.is_saved
            mac = new_dev.mac or existing.mac
            loc_url = new_dev.location_url or existing.location_url
            merged = DeviceInfo(
                stable_id=new_dev.stable_id,
                friendly_name=new_dev.friendly_name,
                protocol=new_dev.protocol,
                address=new_dev.address,
                port=new_dev.port,
                model_name=new_dev.model_name or existing.model_name,
                vendor=new_dev.vendor or existing.vendor,
                device_type=new_dev.device_type or existing.device_type,
                mac=mac,
                location_url=loc_url,
                last_seen=time.monotonic(),
                reachable=True,
                capabilities=new_dev.capabilities if new_dev.capabilities else existing.capabilities,
                alias=alias,
                is_saved=is_saved
            )
            self._devices[new_dev.stable_id] = merged
            return merged
        else:
            self._devices[new_dev.stable_id] = new_dev
            return new_dev

    def set_alias(self, stable_id: str, alias: Optional[str]) -> bool:
        dev = self._devices.get(stable_id)
        if not dev:
            return False
        clean_alias = alias.strip() if alias and alias.strip() else None
        updated = DeviceInfo(
            stable_id=dev.stable_id,
            friendly_name=dev.friendly_name,
            protocol=dev.protocol,
            address=dev.address,
            port=dev.port,
            model_name=dev.model_name,
            vendor=dev.vendor,
            device_type=dev.device_type,
            mac=dev.mac,
            location_url=dev.location_url,
            last_seen=dev.last_seen,
            reachable=dev.reachable,
            capabilities=dev.capabilities,
            alias=clean_alias,
            is_saved=dev.is_saved
        )
        self._devices[stable_id] = updated
        return True

    def set_saved(self, stable_id: str, saved: bool) -> bool:
        dev = self._devices.get(stable_id)
        if not dev:
            return False
        updated = DeviceInfo(
            stable_id=dev.stable_id,
            friendly_name=dev.friendly_name,
            protocol=dev.protocol,
            address=dev.address,
            port=dev.port,
            model_name=dev.model_name,
            vendor=dev.vendor,
            device_type=dev.device_type,
            mac=dev.mac,
            location_url=dev.location_url,
            last_seen=dev.last_seen,
            reachable=dev.reachable,
            capabilities=dev.capabilities,
            alias=dev.alias,
            is_saved=saved
        )
        self._devices[stable_id] = updated
        return True

    def remove(self, stable_id: str) -> bool:
        """Remove a device completely from registry."""
        if stable_id in self._devices:
            del self._devices[stable_id]
            return True
        return False

    def mark_all_unreachable(self):
        for sid, dev in list(self._devices.items()):
            if dev.reachable:
                self._devices[sid] = DeviceInfo(
                    stable_id=dev.stable_id,
                    friendly_name=dev.friendly_name,
                    protocol=dev.protocol,
                    address=dev.address,
                    port=dev.port,
                    model_name=dev.model_name,
                    vendor=dev.vendor,
                    device_type=dev.device_type,
                    mac=dev.mac,
                    location_url=dev.location_url,
                    last_seen=dev.last_seen,
                    reachable=False,
                    capabilities=dev.capabilities,
                    alias=dev.alias,
                    is_saved=dev.is_saved
                )

    def prune_unseen(self, max_age_s: float = 300.0):
        """Remove unsaved devices not seen for max_age_s seconds."""
        now = time.monotonic()
        to_del = [
            sid for sid, d in self._devices.items()
            if not d.is_saved and (now - d.last_seen > max_age_s)
        ]
        for sid in to_del:
            del self._devices[sid]

    def to_config_list(self) -> List[Dict[str, Any]]:
        """Serialize saved devices to dictionary list for config.json."""
        return [d.to_dict() for d in self._devices.values() if d.is_saved]

    def load_config_list(self, items: List[Dict[str, Any]]):
        """Load saved devices from config.json."""
        for item in items:
            try:
                dev = DeviceInfo.from_dict(item)
                unreach_dev = DeviceInfo(
                    stable_id=dev.stable_id,
                    friendly_name=dev.friendly_name,
                    protocol=dev.protocol,
                    address=dev.address,
                    port=dev.port,
                    model_name=dev.model_name,
                    vendor=dev.vendor,
                    device_type=dev.device_type,
                    mac=dev.mac,
                    location_url=dev.location_url,
                    last_seen=dev.last_seen,
                    reachable=False,
                    capabilities=dev.capabilities,
                    alias=dev.alias,
                    is_saved=True
                )
                self._devices[dev.stable_id] = unreach_dev
            except Exception as e:
                logger.warning("Failed to deserialize saved device: %s", e)
