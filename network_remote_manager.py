"""
network_remote_manager.py
Qt facade for Network Media / Universal Remote Control.
Inherits QObject, manages worker thread, device registry, and media router.
Emits Qt signals to safely deliver background network events to GUI thread.
"""

import logging
import time
import threading
from collections import OrderedDict
from typing import Optional, List, Dict, Any
from qt_compat.QtCore import QObject, pyqtSignal, QTimer, Qt

from network_media.models import (
    DeviceInfo, MediaSnapshot, Command, CommandResult,
    ConnectionState, PlaybackState
)
from network_media.registry import DeviceRegistry
from network_media.worker import NetworkWorker
from media_router import MediaRouter

logger = logging.getLogger(__name__)


class NetworkRemoteManager(QObject):
    # Qt Signals for GUI
    devices_changed = pyqtSignal()
    snapshot_changed = pyqtSignal(object)       # MediaSnapshot
    scan_status = pyqtSignal(bool, int)         # (is_scanning, count)
    command_result = pyqtSignal(object)        # CommandResult
    _worker_event = pyqtSignal(object)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.router = MediaRouter()
        self.registry = DeviceRegistry()
        self._enabled = False
        self._lan_enabled = False
        self._browser_enabled = False
        self._worker: Optional[NetworkWorker] = None
        self._retiring_workers: List[NetworkWorker] = []
        self._pending_scan = None
        self._worker_epoch = 0
        self._worker_event.connect(self._deliver_worker_event, Qt.ConnectionType.QueuedConnection)
        self._command_scopes = OrderedDict()
        self._command_scope_lock = threading.Lock()
        self._restart_timer = QTimer(self)
        self._restart_timer.setInterval(50)
        self._restart_timer.timeout.connect(self._start_when_drained)

    def _prune_retiring(self):
        self._retiring_workers = [
            w for w in self._retiring_workers
            if (w._thread and w._thread.is_alive())
        ]

    @property
    def is_enabled(self) -> bool:
        return self._lan_enabled

    @property
    def browser_enabled(self) -> bool:
        return self._browser_enabled

    @property
    def is_remote_active(self) -> bool:
        return self._enabled and self.router.is_remote

    @property
    def active_device(self) -> Optional[DeviceInfo]:
        return self.router.active_device

    @property
    def last_snapshot(self) -> Optional[MediaSnapshot]:
        return self.router.last_remote_snapshot

    def enable(self):
        """Enable LAN only. Browser loopback is an independent opt-in."""
        self._lan_enabled = True
        self._enable_backend()

    def enable_browser(self):
        self._browser_enabled = True
        self._enable_backend()

    def _enable_backend(self):
        if self._enabled:
            return
        self._enabled = True
        self._start_when_drained()

    def disable_browser(self):
        self._browser_enabled = False
        if self.active_device and self.active_device.protocol == 'browser':
            self.select_local()
        if not self._lan_enabled:
            self._stop_backend()

    def _start_when_drained(self):
        self._prune_retiring()
        if not self._enabled or self._worker:
            self._restart_timer.stop()
            return
        if self._retiring_workers:
            if not self._restart_timer.isActive():
                self._restart_timer.start()
            return
        self._restart_timer.stop()
        self._worker_epoch += 1
        epoch = self._worker_epoch
        # Queued Qt connection: registry/router/scopes and public signals are
        # mutated on the GUI owner thread, not by a retiring worker.
        self._worker = NetworkWorker(
            on_device_discovered=lambda dev:self._worker_event.emit((epoch,'device',dev)),
            on_scan_status=lambda active,count:self._worker_event.emit((epoch,'scan',(active,count))),
            on_snapshot=lambda snap:self._worker_event.emit((epoch,'snapshot',snap)),
            on_command_result=lambda result:self._worker_event.emit((epoch,'command',result)),
        )
        self._worker.start()
        if self.router.is_remote and self.router.active_device:
            self._worker.select_target(self.router.active_device, self.router.generation)
        if self._pending_scan is not None:
            timeout_s, self._pending_scan = self._pending_scan, None
            self._worker.start_scan(timeout_s=timeout_s)

    def disable(self):
        """Turn LAN off without interrupting an explicitly paired browser."""
        self._lan_enabled = False
        self.cancel_scan()
        if self.active_device and self.active_device.protocol != 'browser':
            self.select_local()
        if not self._browser_enabled:
            self._stop_backend()
        self.scan_status.emit(False, 0)

    def _stop_backend(self):
        if not self._enabled:
            return
        self._enabled = False
        self._worker_epoch += 1
        self._restart_timer.stop()
        self._pending_scan = None
        self.select_local()
        if self._worker:
            worker = self._worker
            self._worker = None
            worker.invalidate_callbacks()
            self._retiring_workers.append(worker)
            worker.stop(blocking=False)
            self._prune_retiring()

    def scan(self, timeout_s: float = 4.5):
        """Trigger LAN discovery."""
        if not self._lan_enabled:
            return
        if not self._worker:
            self._pending_scan = timeout_s
            return
        self._worker.start_scan(timeout_s=timeout_s)

    def cancel_scan(self):
        """Cancel ongoing LAN discovery."""
        self._pending_scan = None
        if self._worker:
            self._worker.cancel_scan()

    def select_target(self, stable_id: str) -> bool:
        """Select a remote device by its stable_id."""
        if not self._enabled:
            return False
        dev = self.registry.get(stable_id)
        if not dev or not (self._browser_enabled if dev.protocol == "browser" else self._lan_enabled):
            logger.warning("Device not found in registry: %s", stable_id)
            return False

        with self._command_scope_lock:self._command_scopes.clear()
        gen = self.router.select_remote(dev)
        if self._worker:
            self._worker.select_target(dev, gen)
        return True

    def select_local(self):
        """Switch back to local PC playback."""
        with self._command_scope_lock:self._command_scopes.clear()
        gen = self.router.select_local()
        if self._worker:
            self._worker.disconnect_target(gen)

    def set_device_alias(self, stable_id: str, alias: Optional[str]):
        if self.registry.set_alias(stable_id, alias):
            self.devices_changed.emit()

    def save_device(self, stable_id: str):
        if self.registry.set_saved(stable_id, True):
            self.devices_changed.emit()

    def forget_device(self, stable_id: str):
        if self.router.is_remote and self.router.active_device and self.router.active_device.stable_id == stable_id:
            self.select_local()
        self.registry.set_saved(stable_id, False)
        self.registry.remove(stable_id)
        self.devices_changed.emit()

    def dispatch(self, cmd: Command):
        """Dispatch remote control command to worker."""
        if not self._enabled or not self._worker or not self._worker.is_running:
            self.command_result.emit(CommandResult(cmd.id,cmd.target_id,'rejected','Worker unavailable'));return
        with self._command_scope_lock:
            now=time.monotonic()
            for key, scope in list(self._command_scopes.items()):
                if scope[2]<now:self._command_scopes.pop(key,None)
            accepted=len(self._command_scopes)<256 and cmd.generation==self.router.generation and cmd.id not in self._command_scopes
            if accepted:self._command_scopes[cmd.id]=(cmd.target_id,cmd.generation,cmd.deadline+7)
        if not accepted:
            self.command_result.emit(CommandResult(cmd.id,cmd.target_id,'rejected','Queue busy or stale'));return
        self._worker.dispatch_command(cmd)

    def shutdown(self, timeout: float = 2.0):
        """App closing cleanup. Awaits all active and retiring workers."""
        logger.info("Shutting down NetworkRemoteManager...")
        self._lan_enabled = self._browser_enabled = self._enabled = False
        self._worker_epoch += 1
        self._restart_timer.stop()
        self._pending_scan = None
        self.select_local()

        if self._worker:
            self._retiring_workers.append(self._worker)
            self._worker = None
        for worker in self._retiring_workers:
            worker.invalidate_callbacks()
            worker.stop(blocking=False)
        deadline = time.monotonic() + max(0.0, timeout)
        for worker in self._retiring_workers:
            worker.stop(blocking=True, timeout=max(0.0, deadline - time.monotonic()))
        self._prune_retiring()
        if self._retiring_workers:
            logger.warning("Shutdown deadline elapsed; %d worker(s) still draining", len(self._retiring_workers))

        self.scan_status.emit(False, 0)

    # Only _worker_event.emit runs on the worker. All delivery is owner-thread.
    def _deliver_worker_event(self, event):
        epoch,kind,data=event
        if epoch!=self._worker_epoch or not self._enabled:return
        if kind=='device':self._on_worker_device_discovered(data)
        elif kind=='scan':self._on_worker_scan_status(*data)
        elif kind=='snapshot':self._on_worker_snapshot(data)
        elif kind=='command':self._on_worker_command_result(data)

    def _on_worker_device_discovered(self, dev: DeviceInfo):
        if not self._lan_enabled:
            return
        try:
            self.registry.add_or_update(dev)
            self.devices_changed.emit()
        except Exception:
            pass

    def _on_worker_scan_status(self, is_scanning: bool, count: int):
        if not self._lan_enabled:
            return
        try:
            self.scan_status.emit(is_scanning, count)
        except Exception:
            pass

    def _on_worker_snapshot(self, snapshot: MediaSnapshot):
        if not self._enabled:
            return
        try:
            if self.router.update_snapshot(snapshot):
                self.snapshot_changed.emit(snapshot)
        except Exception:
            pass

    def _on_worker_command_result(self, result: CommandResult):
        if not self._enabled:
            return
        try:
            with self._command_scope_lock:scope=self._command_scopes.pop(result.command_id,None)
            if not scope or scope[0]!=result.target_id or scope[1]!=self.router.generation:return
            self.command_result.emit(result)
        except Exception:
            pass
