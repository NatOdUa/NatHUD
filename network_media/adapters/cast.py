"""
network_media.adapters.cast
Google Cast adapter using pychromecast.
"""

import asyncio
import time
import logging
import threading
from typing import Optional
from .base import BaseDeviceAdapter
from .lan_receipt import identity, run_receipt, finite
from ..models import (DeviceInfo, MediaSnapshot, Command, CommandResult,
                      ConnectionState, PlaybackState, Capability, validate_command_args)

logger = logging.getLogger(__name__)


class CastDeviceAdapter(BaseDeviceAdapter):
    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None):
        super().__init__(device, generation, on_snapshot_cb)
        self._cast = None
        self._status_listener = None
        self._media_listener = None
        self._last_poll_failed = False
        self._connect_future = None
        self._is_disconnected = False
        self._ownership_lock = threading.Lock()
        self._pending_cast = None

    @staticmethod
    def _dispose_cast(cast_obj):
        if cast_obj is not None:
            try:
                cast_obj.disconnect(timeout=4.0)
            except Exception:
                logger.warning("Cast disconnect did not confirm termination", exc_info=True)

    def _sync_connect_owned(self):
        # The executor owns a late result until the event loop adopts it.
        # Cancellation never relies on a callback running on a closing loop.
        cast_obj = self._sync_connect()
        if cast_obj is None:
            return None
        with self._ownership_lock:
            if not self._is_disconnected:
                self._pending_cast = cast_obj
                return cast_obj
        self._dispose_cast(cast_obj)
        return None

    def _detach_casts(self):
        with self._ownership_lock:
            self._is_disconnected = True
            pending, active = self._pending_cast, self._cast
            self._pending_cast = self._cast = None
        return [obj for obj in (pending, active) if obj is not None]

    async def connect(self) -> bool:
        loop = asyncio.get_running_loop()
        with self._ownership_lock:
            if self._is_closed or self._is_disconnected or self._connect_future is not None:
                return False
            self._connect_future = loop.run_in_executor(None, self._sync_connect_owned)
        try:
            cast_obj = await asyncio.wait_for(asyncio.shield(self._connect_future), timeout=5.0)
            with self._ownership_lock:
                if self._is_disconnected or cast_obj is None or self._pending_cast is not cast_obj:
                    return False
                self._pending_cast = None
                self._cast = cast_obj
            self._setup_listeners()
            self.emit_snapshot(self._build_snapshot())
            return True
        except asyncio.CancelledError:
            self.close()
            raise
        except Exception as e:
            logger.warning("Failed to connect to Cast device %s: %s", self.device.friendly_name, e)
            self.close()
            return False

    def _sync_connect(self):
        from ..discovery import is_safe_lan_location
        # Accept explicit local IPv4 only, consistent with DLNA transport policy.
        if not is_safe_lan_location(f"http://{self.device.address}:{self.device.port}/"):
            logger.warning("Cast connect rejected non-LAN destination")
            return None
        import pychromecast
        cast = None
        try:
            # host tuple: (host, port, uuid, model_name, friendly_name)
            from uuid import UUID
            dev_uuid = None
            raw_uuid = self.device.stable_id.replace("cast:", "")
            try:
                dev_uuid = UUID(raw_uuid)
            except Exception:
                pass

            host_tuple = (self.device.address, self.device.port, dev_uuid, self.device.model_name, self.device.friendly_name)
            cast = pychromecast.get_chromecast_from_host(host_tuple, tries=2, timeout=4.0)
            cast.wait(timeout=3.0)
            return cast
        except Exception as e:
            logger.warning("pychromecast _sync_connect failed: %s", e)
            if cast is not None:
                try:
                    cast.disconnect(timeout=4.0)
                except Exception:
                    logger.warning("Failed to confirm termination of unsuccessful Cast connection", exc_info=True)
            return None

    def _setup_listeners(self):
        if not self._cast:
            return

        class StatusListener:
            def __init__(self, adapter):
                self.adapter = adapter
            def new_cast_status(self, status):
                snap = self.adapter._build_snapshot()
                self.adapter.emit_snapshot(snap)

        class MediaListener:
            def __init__(self, adapter):
                self.adapter = adapter
            def new_media_status(self, status):
                snap = self.adapter._build_snapshot()
                self.adapter.emit_snapshot(snap)

        self._status_listener = StatusListener(self)
        self._media_listener = MediaListener(self)
        try:
            self._cast.register_status_listener(self._status_listener)
            self._cast.media_controller.register_status_listener(self._media_listener)
        except Exception:
            pass

    def _build_snapshot(self) -> MediaSnapshot:
        if not self._cast or getattr(self, '_last_poll_failed', False):
            return MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE
            )

        caps = {
            Capability.VOLUME_ABSOLUTE,
            Capability.MUTE
        }

        # Volume
        vol_pct = None
        is_muted = None
        if self._cast.status:
            if self._cast.status.volume_level is not None:
                vol_pct = int(round(self._cast.status.volume_level * 100))
            is_muted = bool(self._cast.status.volume_muted)

        # Media status
        mc = self._cast.media_controller
        pb_state = PlaybackState.IDLE
        title = None
        artist = None
        album = None
        dur_s = None
        pos_s = None
        speed = 1.0

        if mc and mc.status:
            st = mc.status
            session_id = getattr(st, 'media_session_id', None)
            if session_id:
                player_state = getattr(st, 'player_state', '')
                if player_state == 'PLAYING':
                    pb_state = PlaybackState.PLAYING
                elif player_state == 'PAUSED':
                    pb_state = PlaybackState.PAUSED
                elif player_state == 'BUFFERING':
                    pb_state = PlaybackState.BUFFERING
                elif player_state == 'IDLE':
                    pb_state = PlaybackState.IDLE

                if pb_state in (PlaybackState.PLAYING, PlaybackState.PAUSED, PlaybackState.BUFFERING):
                    caps.update({Capability.PLAY, Capability.PAUSE, Capability.PLAY_PAUSE})
                    if getattr(st, 'supports_seek', True):
                        caps.add(Capability.SEEK)

                title = getattr(st, 'title', None)
                artist = getattr(st, 'artist', None)
                album = getattr(st, 'album_name', None)
                dur_s = getattr(st, 'duration', None)
                pos_s = getattr(st, 'current_time', None)
                speed = getattr(st, 'playback_rate', 1.0) or 1.0

        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=pb_state,
            session_id=self._receipt_identity(),
            title=title,
            artist=artist,
            album=album,
            duration_s=dur_s,
            position_s=pos_s,
            playback_rate=speed,
            volume_pct=vol_pct,
            is_muted=is_muted,
            capabilities=caps,
            timestamp=time.monotonic()
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, self._sync_poll)
            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return snap
        except Exception:
            self._last_poll_failed = True
            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return snap

    def _sync_poll(self):
        if self._cast and self._cast.media_controller:
            try:
                self._cast.media_controller.update_status()
                self._last_poll_failed = False
            except Exception as e:
                self._last_poll_failed = True
                raise e

    def _receipt_identity(self):
        cast=self._cast
        if not cast:return None
        st=getattr(cast.media_controller,'status',None)
        receiver=getattr(cast,'status',None)
        return identity(getattr(receiver,'session_id',None),getattr(st,'media_session_id',None),getattr(st,'content_id',None))

    async def _cast_reply(self, sender, expected_type):
        # The SDK correlates callback by request ID. The payload, not merged
        # MediaStatus cache (which retains missing fields), is the evidence.
        loop=asyncio.get_running_loop(); fut=loop.create_future()
        def complete(ok,data):
            def deliver():
                if not fut.done():fut.set_result(data if ok is True and isinstance(data,dict) and data.get('type')==expected_type else None)
            try:loop.call_soon_threadsafe(deliver)
            except RuntimeError:pass
        sender(complete)
        return await fut

    async def _verified_cast(self,cmd):
        cast=self._cast
        def scope():return cast is not None and self._cast is cast and not self._is_closed and not self._is_disconnected
        async def sample(action):
            if not scope():return None
            rc=cast.socket_client.receiver_controller;mc=cast.media_controller
            r=await self._cast_reply(lambda cb:rc.update_status(callback_function=cb),'RECEIVER_STATUS')
            if not r or not scope() or not cmd.receipt.valid():return None
            if not mc.is_active:return None
            m=await self._cast_reply(lambda cb:mc.send_message_nocheck({'type':'GET_STATUS'},callback_function=cb),'MEDIA_STATUS')
            if not m:return None
            apps=r.get('status',{}).get('applications',[]);items=m.get('status',[])
            if len(apps)!=1 or len(items)!=1:return None
            app=apps[0];st=items[0];media=st.get('media') or {};vol=r['status'].get('volume') or {}
            sid=app.get('sessionId');mid=st.get('mediaSessionId');content=media.get('contentId')
            key=identity(sid,mid,content)
            if not key or key!=self._receipt_identity() or not sid or not mid:return None
            state=st.get('playerState');duration=media.get('duration')
            if state not in ('PLAYING','PAUSED','BUFFERING'):return None
            if action in ('play','pause'):value=state
            elif action=='seek':value=st.get('currentTime')
            elif action=='set_volume':value=vol.get('level');value=value*100 if finite(value) else None
            else:value=vol.get('muted');value=value if type(value) is bool else None
            return key,value,duration,(sid,mid,state)
        async def send(action,args,before,valid):
            if not valid() or self._receipt_identity()!=before[0]:return False
            sid,mid,state=before[3];mc=cast.media_controller;rc=cast.socket_client.receiver_controller
            if action in ('set_volume','set_mute'):
                payload={'type':'SET_VOLUME','volume':{'level':args['percent']/100} if action=='set_volume' else {'muted':args['is_muted']}}
                return bool(await self._cast_reply(lambda cb:rc.send_message(payload,callback_function=cb),'RECEIVER_STATUS'))
            payload={'type':{'play':'PLAY','pause':'PAUSE','seek':'SEEK'}[action],'mediaSessionId':mid,'sessionId':sid}
            if action=='seek':payload.update(currentTime=args['seconds'],resumeState='PLAYBACK_PAUSE' if state=='PAUSED' else 'PLAYBACK_START')
            if not mc.is_active:return False
            return bool(await self._cast_reply(lambda cb:mc.send_message_nocheck(payload,callback_function=cb),'MEDIA_STATUS'))
        return await run_receipt(self,cmd,scope,sample,send)

    async def execute_command(self, cmd: Command) -> CommandResult:
        if cmd.receipt is not None:return await self._verified_cast(cmd)
        err = validate_command_args(cmd.action, cmd.args)
        if err:
            return CommandResult(cmd.id, cmd.target_id, status="rejected", error=err)

        if not self._cast:
            return CommandResult(cmd.id, cmd.target_id, status="error", error="Device not connected")

        mc = self._cast.media_controller if self._cast else None
        if cmd.action in ("play", "pause", "play_pause", "seek"):
            st = getattr(mc, 'status', None) if mc else None
            session_id = getattr(st, 'media_session_id', None) if st else None
            if not mc or not st or not session_id:
                return CommandResult(cmd.id, cmd.target_id, status="rejected", error="No active media session")
            if cmd.action == "seek" and not getattr(st, 'supports_seek', True):
                return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Seek not supported")

        loop = asyncio.get_running_loop()
        action = cmd.action
        try:
            await asyncio.wait_for(
                loop.run_in_executor(None, self._sync_execute, action, cmd.args),
                timeout=6.0
            )
            # Emit updated snapshot
            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return CommandResult(cmd.id, cmd.target_id, "acknowledged")
        except asyncio.TimeoutError:
            return CommandResult(cmd.id, cmd.target_id, "timeout", "Command timed out")
        except Exception as e:
            return CommandResult(cmd.id, cmd.target_id, "error", str(e))

    def _sync_execute(self, action: str, args: dict):
        with self._ownership_lock:
            cast = self._cast
            if self._is_disconnected or cast is None:
                raise RuntimeError("Cast session is closed")
        mc = cast.media_controller
        if action == "play":
            if mc: mc.play()
        elif action == "pause":
            if mc: mc.pause()
        elif action == "play_pause":
            if mc:
                if mc.status and getattr(mc.status, 'player_state', '') == 'PLAYING':
                    mc.pause()
                else:
                    mc.play()
        elif action == "seek":
            sec = float(args.get("seconds", args.get("position_s", 0.0)))
            if mc:
                was_paused = False
                if mc.status and getattr(mc.status, 'player_state', '') == 'PAUSED':
                    was_paused = True
                mc.seek(float(sec))
                if was_paused:
                    try:
                        mc.pause()
                    except Exception:
                        pass
        elif action == "set_volume":
            vol_pct = float(args.get("percent", args.get("volume_pct", 50)))
            lvl = max(0.0, min(1.0, float(vol_pct) / 100.0))
            cast.set_volume(lvl)
        elif action == "set_mute":
            m = bool(args.get("is_muted", False))
            cast.set_volume_muted(m)
        else:
            raise NotImplementedError(f"Action {action} not supported by Cast adapter")

    def close(self):
        super().close()
        # Transfer ownership exactly once, even if close() races connect().
        objects = self._detach_casts()
        if not objects:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            for obj in objects:
                self._dispose_cast(obj)
        else:
            for obj in objects:
                loop.run_in_executor(None, self._dispose_cast, obj)

    async def disconnect(self) -> None:
        super().close()
        objects = self._detach_casts()
        loop = asyncio.get_running_loop()
        # A cancelled wait does not cancel a running disconnect in the executor.
        if objects:
            await asyncio.gather(*(loop.run_in_executor(None, self._dispose_cast, obj) for obj in objects))
