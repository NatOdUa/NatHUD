"""
network_media.adapters.dlna
DLNA / UPnP MediaRenderer adapter using async_upnp_client.
"""

import asyncio
import time
import logging
from datetime import timedelta
from typing import Optional
from .base import BaseDeviceAdapter
from .lan_receipt import identity, run_receipt, finite
from ..models import (DeviceInfo, MediaSnapshot, Command, CommandResult,
                      ConnectionState, PlaybackState, Capability, validate_command_args)

logger = logging.getLogger(__name__)


class SafeLanRequester:
    """Lazy wrapper to guard UPnP requester enforcing RFC1918 LAN egress, disabled redirects, and 256KB max response size."""
    pass


class DlnaDeviceAdapter(BaseDeviceAdapter):
    def __init__(self, device: DeviceInfo, generation: int, on_snapshot_cb=None):
        super().__init__(device, generation, on_snapshot_cb)
        self._dmr = None
        self._session = None

    async def connect(self) -> bool:
        from async_upnp_client.client_factory import UpnpFactory
        from async_upnp_client.aiohttp import AiohttpRequester, _fixed_host_header
        from async_upnp_client.const import HttpResponse
        from async_upnp_client.exceptions import (
            UpnpConnectionError, UpnpCommunicationError,
            UpnpConnectionTimeoutError, UpnpClientResponseError
        )
        from aiohttp import ClientSession, ClientTimeout, ClientConnectionError, ClientResponseError, ClientError
        from async_upnp_client.profiles.dlna import DmrDevice

        url = f"http://{self.device.address}:{self.device.port}/description.xml"
        if getattr(self.device, 'location_url', None):
            url = self.device.location_url

        from ..discovery import is_safe_lan_location, read_bounded_body
        if not is_safe_lan_location(url):
            logger.warning("DLNA connect rejected unsafe/non-LAN URL: %s", url)
            return False

        class _SafeLanRequester(AiohttpRequester):
            MAX_RESPONSE_BYTES = 262144

            async def async_http_request(self, http_request):
                if not is_safe_lan_location(http_request.url):
                    raise UpnpConnectionError(f"URL is not a safe LAN location: {http_request.url}")

                req_headers = {
                    **_fixed_host_header(http_request.url),
                    **self._http_headers,
                    **(http_request.headers or {}),
                }

                try:
                    async with ClientSession() as session:
                        async with session.request(
                            http_request.method,
                            http_request.url,
                            headers=req_headers,
                            data=http_request.body,
                            timeout=self._timeout_for(http_request),
                            allow_redirects=False,
                        ) as response:
                            cl = response.headers.get("Content-Length")
                            if cl and int(cl) > self.MAX_RESPONSE_BYTES:
                                raise UpnpCommunicationError(f"Response Content-Length {cl} exceeds {self.MAX_RESPONSE_BYTES} limit")
                            try:
                                resp_body = await read_bounded_body(response.content, self.MAX_RESPONSE_BYTES)
                            except ValueError as err:
                                raise UpnpCommunicationError(str(err)) from err
                            status = response.status
                            resp_headers = response.headers or {}
                            resp_body_text = resp_body.decode('utf-8', errors='ignore')
                            return HttpResponse(status, resp_headers, resp_body_text)
                except TimeoutError as err:
                    raise UpnpConnectionTimeoutError(repr(err)) from err
                except ClientConnectionError as err:
                    raise UpnpConnectionError(repr(err)) from err
                except ClientResponseError as err:
                    raise UpnpClientResponseError(
                        request_info=err.request_info,
                        history=err.history,
                        status=err.status,
                        message=err.message,
                        headers=err.headers,
                    ) from err
                except ClientError as err:
                    raise UpnpCommunicationError(repr(err)) from err
                except UnicodeDecodeError as err:
                    raise UpnpCommunicationError(repr(err)) from err

        try:
            requester = _SafeLanRequester(timeout=4)
            factory = UpnpFactory(requester, non_strict=True)
            upnp_dev = await asyncio.wait_for(factory.async_create_device(url), timeout=5.0)
            
            def _on_event(service, state_variables):
                snap = self._build_snapshot()
                self.emit_snapshot(snap)

            self._dmr = DmrDevice(upnp_dev, None)
            try:
                self._dmr.on_event = _on_event
            except Exception:
                pass
            await asyncio.wait_for(self._dmr.async_update(), timeout=4.0)
            
            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return True
        except Exception as e:
            logger.warning("DLNA connect failed for %s (%s): %s", self.device.friendly_name, url, e)
            return False

    def _build_snapshot(self) -> MediaSnapshot:
        if not self._dmr:
            return MediaSnapshot(
                target_id=self.device.stable_id,
                generation=self.generation,
                connection_state=ConnectionState.OFFLINE
            )

        caps = set()
        if self._dmr.has_play: caps.add(Capability.PLAY)
        if self._dmr.has_pause: caps.add(Capability.PAUSE)
        if self._dmr.has_play and self._dmr.has_pause: caps.add(Capability.PLAY_PAUSE)
        if self._dmr.has_seek_rel_time: caps.add(Capability.SEEK)
        if self._dmr.has_volume_level: caps.add(Capability.VOLUME_ABSOLUTE)
        if self._dmr.has_volume_mute: caps.add(Capability.MUTE)
        if self._dmr.has_next: caps.add(Capability.NEXT)
        if self._dmr.has_previous: caps.add(Capability.PREV)
        caps.add(Capability.METADATA)

        # Transport state
        raw_state = getattr(self._dmr, 'transport_state', '') or ''
        pb_state = PlaybackState.IDLE
        if 'PLAYING' in raw_state.upper():
            pb_state = PlaybackState.PLAYING
        elif 'PAUSED' in raw_state.upper():
            pb_state = PlaybackState.PAUSED
        elif 'TRANSITION' in raw_state.upper():
            pb_state = PlaybackState.BUFFERING

        # Volume
        vol_pct = None
        if self._dmr.has_volume_level and self._dmr.volume_level is not None:
            vol_pct = int(round(float(self._dmr.volume_level) * 100))

        is_muted = None
        if self._dmr.has_volume_mute and self._dmr.is_volume_muted is not None:
            is_muted = bool(self._dmr.is_volume_muted)

        # Metadata
        dur_s = self._dmr.media_duration
        pos_s = self._dmr.media_position
        title = self._dmr.media_title
        artist = self._dmr.media_artist
        album = self._dmr.media_album_name

        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=ConnectionState.READY,
            playback_state=pb_state,
            session_id=self._receipt_identity(),
            title=title,
            artist=artist,
            album=album,
            duration_s=float(dur_s) if dur_s is not None else None,
            position_s=float(pos_s) if pos_s is not None else None,
            volume_pct=vol_pct,
            is_muted=is_muted,
            capabilities=caps,
            timestamp=time.monotonic()
        )

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if not self._dmr:
            return None
        try:
            await asyncio.wait_for(self._dmr.async_update(), timeout=4.0)
            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return snap
        except Exception:
            return None

    def _receipt_identity(self):
        dmr=self._dmr
        if not dmr:return None
        try:
            track=dmr._state_variable('AVT','CurrentTrack')
            return identity(dmr.current_track_uri,getattr(track,'value',None))
        except (AttributeError,TypeError):return None

    @staticmethod
    def _seconds(value):
        try:
            h,m,s=map(float,value.split(':'))
            return h*3600+m*60+s if 0<=m<60 and 0<=s<60 and h>=0 else None
        except (AttributeError,ValueError,TypeError):return None

    async def _verified_dlna(self,cmd):
        dmr=self._dmr
        def scope():return dmr is not None and self._dmr is dmr and not self._is_closed
        async def call(service,name,**kw):
            if not scope() or not cmd.receipt.valid():raise RuntimeError('stale device')
            action=dmr._action(service,name)
            if action is None:raise RuntimeError('unsupported readback')
            return await action.async_call(InstanceID=0,**kw)
        async def sample(action):
            position=await call('AVT','GetPositionInfo')
            key=identity(position.get('TrackURI'),position.get('Track'))
            if not key:return None
            if action in ('play','pause'):
                state=(await call('AVT','GetTransportInfo')).get('CurrentTransportState')
                value={'PLAYING':'PLAYING','PAUSED_PLAYBACK':'PAUSED'}.get(state)
            elif action=='seek':value=self._seconds(position.get('RelTime'))
            elif action=='set_mute':
                value=(await call('RC','GetMute',Channel='Master')).get('CurrentMute')
                if type(value) is not bool:value=None
            else:
                # UPnP Volume can have a non-100 maximum. Restrict verified
                # mode to advertised 0..100 range until scaling is verified.
                var=dmr._state_variable('RC','Volume')
                if getattr(var,'min_value',None)!=0 or getattr(var,'max_value',None)!=100:value=None
                else:value=(await call('RC','GetVolume',Channel='Master')).get('CurrentVolume')
            # Check identity again after separate transport/rendering query.
            if action!='seek':
                after=await call('AVT','GetPositionInfo')
                if identity(after.get('TrackURI'),after.get('Track'))!=key:return None
            return key,value,self._seconds(position.get('TrackDuration'))
        async def send(action,args,before,valid):
            if not valid() or self._receipt_identity()!=before[0]:return False
            # Direct SOAP write on the same renderer. Avoid convenience APIs
            # that silently return without sending on unsupported capabilities.
            if action=='play':await call('AVT','Play',Speed='1')
            elif action=='pause':await call('AVT','Pause')
            elif action=='seek':
                sec=int(args['seconds']);target=f'{sec//3600}:{sec//60%60:02}:{sec%60:02}'
                await call('AVT','Seek',Unit='REL_TIME',Target=target)
            elif action=='set_volume':await call('RC','SetVolume',Channel='Master',DesiredVolume=int(round(args['percent'])))
            else:await call('RC','SetMute',Channel='Master',DesiredMute=args['is_muted'])
            return True
        return await run_receipt(self,cmd,scope,sample,send)

    async def execute_command(self, cmd: Command) -> CommandResult:
        if cmd.receipt is not None:return await self._verified_dlna(cmd)
        err = validate_command_args(cmd.action, cmd.args)
        if err:
            return CommandResult(cmd.id, cmd.target_id, status="rejected", error=err)

        if not self._dmr:
            return CommandResult(cmd.id, cmd.target_id, "error", "DLNA device not connected")

        action = cmd.action
        try:
            if action == "play":
                if not getattr(self._dmr, 'can_play', getattr(self._dmr, 'has_play', True)):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Play not supported")
                await self._dmr.async_play()
            elif action == "pause":
                if not getattr(self._dmr, 'can_pause', getattr(self._dmr, 'has_pause', True)):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Pause not supported")
                await self._dmr.async_pause()
            elif action == "play_pause":
                can_play = getattr(self._dmr, 'can_play', getattr(self._dmr, 'has_play', True))
                can_pause = getattr(self._dmr, 'can_pause', getattr(self._dmr, 'has_pause', True))
                if not can_play and not can_pause:
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Play/Pause not supported")
                if 'PLAYING' in (self._dmr.transport_state or '').upper():
                    if not can_pause:
                        return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Pause not supported")
                    await self._dmr.async_pause()
                else:
                    if not can_play:
                        return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Play not supported")
                    await self._dmr.async_play()
            elif action == "seek":
                if not getattr(self._dmr, 'can_seek_rel_time', getattr(self._dmr, 'has_seek_rel_time', True)):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Seek not supported")
                sec = float(cmd.args.get("seconds", cmd.args.get("position_s", 0.0)))
                await self._dmr.async_seek_rel_time(timedelta(seconds=int(sec)))
            elif action == "set_volume":
                if not getattr(self._dmr, 'has_volume_level', True):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Volume control not supported")
                vol_pct = int(cmd.args.get("percent", cmd.args.get("volume_pct", 50)))
                lvl = max(0.0, min(1.0, float(vol_pct) / 100.0))
                await self._dmr.async_set_volume_level(lvl)
            elif action == "set_mute":
                if not getattr(self._dmr, 'has_volume_mute', True):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Mute not supported")
                m = bool(cmd.args.get("is_muted", False))
                await self._dmr.async_mute_volume(m)
            elif action == "next":
                if not getattr(self._dmr, 'can_next', getattr(self._dmr, 'has_next', True)):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Next not supported")
                await self._dmr.async_next()
            elif action == "prev":
                if not getattr(self._dmr, 'can_previous', getattr(self._dmr, 'has_previous', True)):
                    return CommandResult(cmd.id, cmd.target_id, status="unsupported", error="Previous not supported")
                await self._dmr.async_previous()
            else:
                return CommandResult(cmd.id, cmd.target_id, "unsupported", f"Action {action} not supported")

            snap = self._build_snapshot()
            self.emit_snapshot(snap)
            return CommandResult(cmd.id, cmd.target_id, "acknowledged")
        except asyncio.TimeoutError:
            return CommandResult(cmd.id, cmd.target_id, "timeout", "Command timed out")
        except Exception as e:
            return CommandResult(cmd.id, cmd.target_id, "error", str(e))

    async def disconnect(self) -> None:
        self.close()
        self._dmr = None
