"""
network_media.worker
Dedicated background worker thread running an asyncio event loop for network media.
Completely decouples network I/O from the Qt GUI thread.
"""

import asyncio
import threading
import logging
import time
from typing import Optional, Callable

from .models import (
    DeviceInfo, MediaSnapshot, Command, CommandResult,
    ConnectionState, PlaybackState
)
from .adapters.base import BaseDeviceAdapter
from .adapters.cast import CastDeviceAdapter
from .adapters.dlna import DlnaDeviceAdapter
from .adapters.kodi import KodiDeviceAdapter
from .adapters.android_tv import AndroidTvDeviceAdapter
from .adapters.mock import MockDeviceAdapter
from .adapters.browser import BrowserAdapter
from .adapters.vlc import VlcDeviceAdapter
from .adapters.mpc import MpcDeviceAdapter
from .adapters.mpv_ipc import MpvIpcDeviceAdapter
from .adapters.foobar_beefweb import FoobarDeviceAdapter
from .discovery import NetworkDiscovery
from .command_queue import CommandQueue

logger = logging.getLogger(__name__)


class NetworkWorker:
    """
    Manages the asyncio event loop and network operations in a background thread.
    Thread-safe communication: GUI calls thread-safe methods, worker calls callbacks.
    """
    def __init__(
        self,
        on_device_discovered: Optional[Callable[[DeviceInfo], None]] = None,
        on_scan_status: Optional[Callable[[bool, int], None]] = None,
        on_snapshot: Optional[Callable[[MediaSnapshot], None]] = None,
        on_command_result: Optional[Callable[[CommandResult], None]] = None,
    ):
        self._on_device_discovered = on_device_discovered
        self._on_scan_status = on_scan_status
        self._on_snapshot = on_snapshot
        self._on_command_result = on_command_result

        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._running = False
        self._is_stopping = False

        self._active_adapter: Optional[BaseDeviceAdapter] = None
        self._active_target_id: Optional[str] = None
        self._generation: int = 0
        self._is_target_ready: bool = False

        self._scan_task: Optional[asyncio.Task] = None
        self._poll_task: Optional[asyncio.Task] = None
        self._discovery: Optional[NetworkDiscovery] = None
        self._commands = CommandQueue()
        self._command_waiters = {}
        self._command_task = None

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def start(self):
        """Start worker thread and event loop."""
        if self.is_running or self._is_stopping:
            return

        self._running = True
        self._is_stopping = False
        ready_evt = threading.Event()

        def _thread_target():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            # Only announce readiness from the running loop. A stop before
            # loop creation must not leave an orphan thread.
            def on_started():
                ready_evt.set()
                if self._is_stopping: loop.create_task(self._async_stop())
            loop.call_soon(on_started)
            try:
                loop.run_forever()
            finally:
                # Clean up loop
                try:
                    pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                except Exception:
                    pass
                # Cancelling asyncio wrappers does not cancel running SDK functions.
                # Drain the default executor here, on the background thread, before
                # publishing STOPPED or dropping the thread reference.
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                    loop.run_until_complete(loop.shutdown_default_executor())
                except Exception:
                    logger.exception("NetworkWorker executor shutdown failed")
                try:
                    loop.close()
                except Exception:
                    pass
                self._running = False
                self._is_stopping = False
                self._thread = None
                self._loop = None
                logger.debug("NetworkWorker event loop finished.")

        self._thread = threading.Thread(target=_thread_target, name="NetworkWorkerThread", daemon=True)
        self._thread.start()
        ready_evt.wait(timeout=2.0)

    def invalidate_callbacks(self):
        """Invalidate all caller callbacks so terminating tasks don't emit stale events."""
        self._on_device_discovered = None
        self._on_scan_status = None
        self._on_snapshot = None
        self._on_command_result = None

    def stop(self, blocking: bool = False, timeout: Optional[float] = None):
        """Stop worker thread and disconnect any active session."""
        if self._running and not self._is_stopping:
            self._is_stopping = True
            self._running = False
            self.invalidate_callbacks()
            loop = self._loop
            if loop and loop.is_running():
                try:
                    asyncio.run_coroutine_threadsafe(self._async_stop(), loop)
                except Exception as e:
                    logger.debug("Worker run_coroutine_threadsafe error: %s", e)

        # Repeated stop(blocking=True) must also be able to await a retiring worker.
        thread = self._thread
        if blocking and thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout if timeout is not None else 0.5)

    async def _async_stop(self):
        """Internal cleanup inside the event loop."""
        self._is_target_ready = False
        if self._command_task and not self._command_task.done():
            self._command_task.cancel()
        for future in self._command_waiters.values():
            if not future.done():future.cancel()
        self._command_waiters.clear()
        self._commands.pending.clear()
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
        if self._discovery:
            self._discovery.cancel()
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
        if self._active_adapter:
            adapter = self._active_adapter
            self._active_adapter = None
            try:
                await asyncio.wait_for(adapter.disconnect(), timeout=0.03)
            except Exception:
                pass
        self._active_target_id = None
        try:
            cur_loop = asyncio.get_running_loop()
            cur_loop.call_soon(cur_loop.stop)
        except Exception:
            pass

    # --- Discovery ---

    def start_scan(self, timeout_s: float = 4.5):
        """Initiate network discovery."""
        if not self.is_running or not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._async_start_scan(timeout_s), self._loop)

    def cancel_scan(self):
        """Cancel ongoing discovery."""
        if not self.is_running or not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._async_cancel_scan(), self._loop)

    async def _async_start_scan(self, timeout_s: float):
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()

        if self._on_scan_status:
            self._on_scan_status(True, 0)

        found_count = 0

        def _on_found(dev: DeviceInfo):
            nonlocal found_count
            found_count += 1
            if self._on_device_discovered:
                self._on_device_discovered(dev)
            if self._on_scan_status:
                self._on_scan_status(True, found_count)

        self._discovery = NetworkDiscovery(on_device_found_cb=_on_found)
        try:
            self._scan_task = asyncio.current_task()
            devices = await self._discovery.run_discovery(timeout_s=timeout_s)
            logger.info("Scan completed, found %d devices", len(devices))
        except asyncio.CancelledError:
            logger.debug("Scan was cancelled")
        except Exception as e:
            logger.warning("Scan error: %s", e)
        finally:
            if self._on_scan_status:
                self._on_scan_status(False, found_count)

    async def _async_cancel_scan(self):
        if self._discovery:
            self._discovery.cancel()
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
        if self._on_scan_status:
            self._on_scan_status(False, 0)

    # --- Connection & Target Selection ---

    def select_target(self, device: DeviceInfo, generation: int):
        """Connect to device under generation token."""
        if not self.is_running or not self._loop:
            return
        self._generation = generation
        self._is_target_ready = False
        asyncio.run_coroutine_threadsafe(self._async_select_target(device, generation), self._loop)

    def disconnect_target(self, generation: int):
        """Disconnect current target."""
        if not self.is_running or not self._loop:
            return
        self._generation = generation
        self._is_target_ready = False
        asyncio.run_coroutine_threadsafe(self._async_disconnect_target(generation), self._loop)

    async def _async_select_target(self, device: DeviceInfo, generation: int):
        if generation != self._generation:return
        self._cancel_old_commands()
        # Cancel active polling and disconnect previous adapter
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()

        old_adapter = self._active_adapter
        if old_adapter:
            try:
                await old_adapter.disconnect()
            except Exception:
                pass
            if self._active_adapter is old_adapter:
                self._active_adapter = None
                self._is_target_ready = False

        if generation != self._generation:
            return

        self._active_target_id = device.stable_id
        self._is_target_ready = False

        # Notify initial connecting state
        if self._on_snapshot:
            self._on_snapshot(MediaSnapshot(
                target_id=device.stable_id,
                generation=generation,
                connection_state=ConnectionState.CONNECTING
            ))

        # Instantiate appropriate adapter
        adapter: Optional[BaseDeviceAdapter] = None
        try:
            if device.protocol == "cast":
                adapter = CastDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "dlna":
                adapter = DlnaDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "kodi":
                adapter = KodiDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "android_tv":
                adapter = AndroidTvDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "vlc":
                adapter = VlcDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "mpc":
                adapter = MpcDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "mpv_ipc":
                adapter = MpvIpcDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "foobar":
                adapter = FoobarDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            elif device.protocol == "browser":
                adapter = BrowserAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
                adapter.source_valid = lambda: self._generation == generation and not self._is_stopping
            elif device.protocol == "mock":
                adapter = MockDeviceAdapter(device, generation, on_snapshot_cb=self._on_snapshot)
            else:
                logger.warning("Unsupported protocol: %s", device.protocol)
                if self._on_snapshot:
                    self._on_snapshot(MediaSnapshot(
                        target_id=device.stable_id,
                        generation=generation,
                        connection_state=ConnectionState.ERROR,
                        error_message=f"Unsupported protocol: {device.protocol}"
                    ))
                return

        except Exception as exc:
            if generation == self._generation and self._on_snapshot:
                self._on_snapshot(MediaSnapshot(target_id=device.stable_id, generation=generation,
                    connection_state=ConnectionState.ERROR, error_message=f"Adapter initialization failed: {type(exc).__name__}"))
            return

        # Attempt connection - keep candidate adapter local until connection succeeds
        try:
            ok = await asyncio.wait_for(adapter.connect(), timeout=6.0)
            if generation != self._generation:
                try:
                    await adapter.disconnect()
                except Exception:
                    pass
                return

            if ok:
                if generation == self._generation:
                    logger.info("Connected to %s (%s)", device.friendly_name, device.stable_id)
                    self._active_adapter = adapter
                    self._active_target_id = device.stable_id
                    self._is_target_ready = True
                    self._poll_task = asyncio.create_task(self._poll_loop(adapter, generation))
                else:
                    try:
                        await adapter.disconnect()
                    except Exception:
                        pass
            else:
                logger.warning("Failed to connect to %s", device.friendly_name)
                try:
                    await adapter.disconnect()
                except Exception:
                    pass
                if generation == self._generation:
                    self._is_target_ready = False
                    if self._on_snapshot:
                        self._on_snapshot(MediaSnapshot(
                            target_id=device.stable_id,
                            generation=generation,
                            connection_state=ConnectionState.OFFLINE,
                            error_message="Connection refused or unreachable"
                        ))
        except asyncio.TimeoutError:
            logger.warning("Connection to %s timed out", device.friendly_name)
            try:
                await adapter.disconnect()
            except Exception:
                pass
            if generation == self._generation:
                self._is_target_ready = False
                if self._on_snapshot:
                    self._on_snapshot(MediaSnapshot(
                        target_id=device.stable_id,
                        generation=generation,
                        connection_state=ConnectionState.OFFLINE,
                        error_message="Connection timed out"
                    ))
        except Exception as e:
            logger.warning("Connection exception for %s: %s", device.friendly_name, e)
            try:
                await adapter.disconnect()
            except Exception:
                pass
            if generation == self._generation:
                self._is_target_ready = False
                if self._on_snapshot:
                    self._on_snapshot(MediaSnapshot(
                        target_id=device.stable_id,
                        generation=generation,
                        connection_state=ConnectionState.ERROR,
                        error_message=str(e)
                    ))

    async def _async_disconnect_target(self, generation: int):
        if generation != self._generation:
            return
        self._cancel_old_commands()
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
        old_adapter = self._active_adapter
        if old_adapter:
            try:
                await old_adapter.disconnect()
            except Exception:
                pass
            if generation == self._generation and self._active_adapter is old_adapter:
                self._active_adapter = None
                self._active_target_id = None
                self._is_target_ready = False
        elif generation == self._generation:
            self._active_adapter = None
            self._active_target_id = None
            self._is_target_ready = False

    async def _poll_loop(self, adapter: BaseDeviceAdapter, generation: int):
        """Polls device periodically to keep metadata and position fresh."""
        consecutive_errors = 0
        try:
            while generation == self._generation and not adapter._is_closed:
                # Interval: 1.5s if PLAYING, 3.5s if PAUSED/IDLE
                interval = 1.5
                try:
                    snap = await adapter.poll_status()
                    if snap:
                        if generation == self._generation:
                            self._is_target_ready = snap.connection_state == ConnectionState.READY
                        consecutive_errors = 0
                        if snap.playback_state in (PlaybackState.PAUSED, PlaybackState.IDLE):
                            interval = 3.5
                    else:
                        consecutive_errors += 1
                except Exception as e:
                    consecutive_errors += 1
                    logger.debug("Poll exception: %s", e)

                if consecutive_errors >= 3:
                    logger.warning("Device %s marked OFFLINE after 3 failed polls", adapter.device.friendly_name)
                    if generation == self._generation:
                        self._is_target_ready = False
                    if self._on_snapshot:
                        self._on_snapshot(MediaSnapshot(
                            target_id=adapter.device.stable_id,
                            generation=generation,
                            connection_state=ConnectionState.OFFLINE,
                            is_stale=True,
                            error_message="Lost connection to device"
                        ))
                    break

                await asyncio.sleep(.4 if adapter.device.protocol == "browser" else interval)
        except asyncio.CancelledError:
            pass

    # --- Command Dispatch ---

    def dispatch_command(self, cmd: Command):
        """Dispatch remote control command."""
        if not self.is_running or not self._loop:
            if self._on_command_result:
                self._on_command_result(CommandResult(
                    command_id=cmd.id,
                    target_id=cmd.target_id,
                    outcome="rejected",
                    error="Network worker is not running"
                ))
            return
        asyncio.run_coroutine_threadsafe(self._async_dispatch_command(cmd), self._loop)

    def _finish_command(self, cmd, status, error=None):
        future = self._command_waiters.pop(cmd.id, None)
        if future is not None and not future.done():
            future.set_result(CommandResult(cmd.id, cmd.target_id, status, error))

    def _cancel_old_commands(self):
        for cmd in self._commands.cancel_except(self._generation):
            self._finish_command(cmd, 'cancelled')

    async def _async_dispatch_command(self, cmd: Command):
        # Admission and retirement happen on the worker loop, never wait on UI
        # polling. The raw caller ID is retired even when a gesture is merged.
        if cmd.generation != self._generation or cmd.id in self._command_waiters:
            result = CommandResult(cmd.id, cmd.target_id, 'rejected', 'Stale or duplicate command')
        else:
            accepted, retired, status = self._commands.admit(cmd)
            if retired is not None:
                self._finish_command(retired, status)
            if not accepted:
                result = CommandResult(cmd.id, cmd.target_id, status)
            else:
                future = asyncio.get_running_loop().create_future()
                self._command_waiters[cmd.id] = future
                if self._command_task is None or self._command_task.done():
                    self._command_task = asyncio.create_task(self._drain_commands())
                result = await future
        if self._on_command_result:
            self._on_command_result(result)

    async def _drain_commands(self):
        while self._commands.pending:
            self._cancel_old_commands()
            if not self._commands.pending:return
            head = self._commands.pending[0]
            delay = head.ready_at - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
                continue
            cmd = self._commands.pending.popleft().command
            result = await self._dispatch_serial(cmd)
            self._finish_command(cmd, result.status, result.error)

    async def _dispatch_serial(self, cmd: Command):
        def result(status,error=None):
            return CommandResult(cmd.id,cmd.target_id,status,error)
        if cmd.is_expired:
            return result('timeout', 'Command expired before execution')
        if cmd.generation != self._generation:
            return result('cancelled', 'Command generation is stale')
        adapter = self._active_adapter
        if not self._is_target_ready or not adapter or adapter.device.stable_id != cmd.target_id:
            return result('rejected', 'Target device is not ready')
        # Prevent an SDK/bridge command belonging to an obsolete generation
        # from becoming a successful receipt after source switching.
        try:
            limit = 7.
            if adapter.device.protocol == 'browser':
                limit = min(limit, max(.001, cmd.deadline - time.monotonic()))
            reply = await asyncio.wait_for(adapter.execute_command(cmd), timeout=limit)
            if cmd.generation != self._generation or adapter is not self._active_adapter:
                return result('cancelled')
            if not isinstance(reply, CommandResult) or reply.command_id != cmd.id or reply.target_id != cmd.target_id:
                return result('rejected', 'Invalid adapter response')
            return reply
        except asyncio.TimeoutError:
            return result('timeout', 'Command execution timed out')
        except Exception as exc:
            logger.warning('Network command failed: %s', type(exc).__name__)
            return result('rejected', 'Command failed')
