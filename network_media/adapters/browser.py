"""Explicitly paired Chromium tab via the NatHUD loopback mailbox."""
import asyncio, time
from .base import BaseDeviceAdapter
from ..models import MediaSnapshot, CommandResult, ConnectionState, PlaybackState, Capability
import browser_bridge

class BrowserAdapter(BaseDeviceAdapter):
    async def connect(self):
        self.mailbox=browser_bridge.get_mailbox()
        if self.device.stable_id!=browser_bridge.TARGET or not self.mailbox: return False
        for _ in range(40):
            if self._is_closed: return False
            if self.mailbox.snapshot(): return True
            await asyncio.sleep(.1)
        return False
    async def disconnect(self):
        self.close()
        if getattr(self,'mailbox',None): self.mailbox.cancel(self.generation)
    async def poll_status(self):
        s=self.mailbox.snapshot()
        if not s:
            snap=MediaSnapshot(self.device.stable_id,self.generation,connection_state=ConnectionState.OFFLINE,error_message='Browser tab offline')
        else:
            mapping={'play':Capability.PLAY,'pause':Capability.PAUSE,'play_pause':Capability.PLAY_PAUSE,'next':Capability.NEXT,'prev':Capability.PREV,'seek':Capability.SEEK,'adjust_seek':Capability.SEEK,'set_volume':Capability.VOLUME_ABSOLUTE,'adjust_volume':Capability.VOLUME_RELATIVE,'set_mute':Capability.MUTE,'set_repeat':Capability.REPEAT,'set_speed':Capability.SPEED,'set_like':Capability.LIKE,'set_dislike':Capability.DISLIKE}
            rep_mode=('track' if s.get('loop') is True else 'off') if 'set_repeat' in s['actions'] or isinstance(s.get('loop'),bool) else None
            spd_rate=float(s['speed']) if isinstance(s.get('speed'),(int,float)) and not isinstance(s.get('speed'),bool) else None
            snap=MediaSnapshot(self.device.stable_id,self.generation,connection_state=ConnectionState.READY,playback_state=PlaybackState.PLAYING if s['playing'] else PlaybackState.PAUSED,session_id=s['session']+'|'+s['track'],title=s['title'],artist=s.get('artist') or None,album=s.get('album') or None,timestamp=s.get('_observed_at',time.monotonic()),position_s=s['position'],duration_s=s['duration'],playback_rate=spd_rate,volume_pct=round(s['volume']),is_muted=s['muted'],repeat_mode=rep_mode,liked=s.get('liked'),disliked=s.get('disliked'),capabilities=frozenset(mapping[a] for a in s['actions'] if a in mapping and not (a in ('next','prev','set_like','set_dislike') and s.get('protocol')!=2) and not (a=='set_like' and type(s.get('liked')) is not bool) and not (a=='set_dislike' and type(s.get('disliked')) is not bool) and not (a=='set_repeat' and type(s.get('loop')) is not bool) and not (a=='set_speed' and spd_rate is None)))
        self.emit_snapshot(snap);return snap
    async def execute_command(self,cmd):
        s=self.mailbox.snapshot()
        def r(status,error=None): return CommandResult(cmd.id,cmd.target_id,status,error)
        if self._is_closed or not s or cmd.is_expired or cmd.session_id!=s['session']+'|'+s['track']: return r('rejected','Stale or unpaired browser tab')
        if cmd.action not in s['actions']: return r('unsupported')
        receipt=cmd.receipt
        def scope():return not self._is_closed and browser_bridge.get_mailbox() is self.mailbox and getattr(self,'source_valid',lambda:True)()
        def valid():return scope() and receipt.valid()
        if receipt is not None and (cmd.action not in browser_bridge.READBACK_ACTIONS or s.get('protocol')!=2):
            return r('unsupported','Update browser extension for verified readback')
        if not scope():return r('cancelled')
        if receipt is not None and not receipt.begin(scope):return r('rejected','Invalid receipt')
        status='error'
        try:
            if not self.mailbox.submit(cmd.id,self.generation,cmd.action,cmd.args,s['session'],cmd.deadline,expected_track=s['track'],guard=valid if receipt is not None else None,liveness=scope,aggregate=receipt is None):
                status='rejected';return r(status,'Queue busy or invalid')
            for _ in range(90):
                result=self.mailbox.take_result(cmd.id)
                if result:
                    status=result
                    if result == "acknowledged":
                        latest=self.mailbox.snapshot()
                        if receipt is not None and (not latest or latest['session']!=s['session'] or latest['track']!=s['track']):status='unconfirmed'
                        await self.poll_status()
                    return r(status)
                if not scope() or (receipt is not None and not valid()):
                    status='cancelled';return r(status)
                await asyncio.sleep(.05)
            status='timeout';return r(status)
        finally:
            # Normal acknowledged command is already removed; never replay it.
            with self.mailbox.lock:
                self.mailbox.pending.pop(cmd.id,None)
            if receipt is not None:receipt.finish(scope,(status,None))
