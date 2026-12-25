"""R9.3 capability, source identity and browser like regression contracts."""
import asyncio
from enum import IntEnum
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch, Mock

import browser_bridge
from config_support import normalize_config
from desktop_mode import snap_position
from network_media.adapters.browser import BrowserAdapter
from network_media.models import Capability, Command, DeviceInfo, validate_command_args
import smtc_controller
from smtc_controller import SmtcController, playback_options
from smtc_local import LocalSmtcQueue

class Repeat(IntEnum):
    NONE=0
    TRACK=1
    LIST=2

class CapabilityTests(unittest.TestCase):
    def test_repeat_and_rate_have_observed_values_not_unknown_flags(self):
        for mode, name in [(Repeat.NONE,'off'),(Repeat.TRACK,'track'),(Repeat.LIST,'playlist')]:
            info=NS(controls=NS(is_repeat_enabled=True,is_playback_rate_enabled=True),auto_repeat_mode=mode,playback_rate=1.5)
            self.assertEqual(playback_options(info),dict(can_repeat=True,can_rate=True,repeat_mode=name,playback_rate=1.5))
        self.assertFalse(playback_options(NS(controls=NS(is_repeat_enabled=True)))['can_repeat'])
        self.assertFalse(playback_options(NS(controls=NS(is_repeat_enabled=False),auto_repeat_mode=Repeat.TRACK))['can_repeat'])
        self.assertFalse(playback_options(None)['can_rate'])
        self.assertIsNone(playback_options(NS(playback_rate=float('inf')))['playback_rate'])

    def test_repeat_dispatch_only_exact_enum_when_capability(self):
        ctl=SmtcController();ctl._schedule=Mock(return_value=True)
        with patch.object(smtc_controller,'MediaPlaybackAutoRepeatMode',Repeat):
            ctl.get_state=Mock(return_value={'can_repeat':True,'can_rate':False})
            self.assertTrue(ctl.change_repeat_mode('playlist'))
            ctl._schedule.assert_called_once_with('try_change_auto_repeat_mode_async',Repeat.LIST)
            self.assertFalse(ctl.change_repeat_mode('unknown'))
            self.assertFalse(ctl.change_playback_rate(1.5))
            ctl.get_state.return_value={'can_repeat':False,'can_rate':True}
            self.assertFalse(ctl.change_repeat_mode('track'))
            self.assertTrue(ctl.change_playback_rate(1.5))
            ctl._schedule.assert_called_with('try_change_playback_rate_async',1.5)

    def test_navidrome_like_cancelled_if_source_changes_during_preflight(self):
        from music_support import toggle_confirmed_star
        alive=True
        def read(_):
            nonlocal alive
            alive=False
            return False
        client=NS(starred=read,set_starred=Mock())
        self.assertIsNone(toggle_confirmed_star(client,'id','title','artist',valid=lambda:alive))
        client.set_starred.assert_not_called()

    def test_snap_config_and_existing_mixer_opt_in(self):
        defaults={'snap_distance_px':16,'snap_to_edges':True,'browser_mixer_fallback':False}
        for raw, expected in [(999,40),(-2,0),(True,16),(float('nan'),16),('12',16),(7,7)]:
            cfg=normalize_config({'snap_distance_px':raw,'browser_mixer_fallback':True},defaults)
            self.assertEqual(cfg['snap_distance_px'],expected)
            self.assertTrue(cfg['browser_mixer_fallback'])
        area=(-1920,-62,1920,1080);rect=(-1910,10,340,95)
        self.assertEqual(snap_position(rect,area,True,5),rect[:2])
        self.assertEqual(snap_position(rect,area,True,16),(-1920,10))
        self.assertEqual(snap_position(rect,area,True,0),rect[:2])
        self.assertEqual(snap_position(rect,area,False,40),rect[:2])

class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_repeat_checks_live_capability_before_write(self):
        calls=[]; replies=[]; enabled=False
        class Session:
            async def try_get_media_properties_async(self):return NS(title='Track',artist='',album_title='')
            def get_playback_info(self):return NS(controls=NS(is_repeat_enabled=enabled))
            async def try_change_auto_repeat_mode_async(self, mode):calls.append(mode);return True
        session=Session()
        q=LocalSmtcQueue(lambda _:session,lambda *v:replies.append(v))
        async def send():
            self.assertTrue(q.submit(asyncio.get_running_loop(),('player','Track','',''),'try_change_auto_repeat_mode_async',(Repeat.TRACK,)))
            for _ in range(100):
                if not q.running:return
                await asyncio.sleep(.01)
            self.fail('queue not drained')
        await send()
        self.assertEqual(calls,[])
        self.assertEqual(replies[-1][-1],'unsupported')
        enabled=True;await send()
        self.assertEqual(calls,[Repeat.TRACK])
        self.assertEqual(replies[-1][-1],'sent')

class BrowserLikeTests(unittest.TestCase):
    def setUp(self):
        self.box=browser_bridge.Mailbox(clock=lambda:100.)
        self.state=dict(session='s',track='track-a',title='A',playing=True,muted=False,volume=50,position=5,duration=60,
                        protocol=2,seeking=False,liked=False,actions=['set_like','play','set_speed','set_repeat'],speed=1.0,loop=False)
        self.box.exchange({'state':self.state})
    def issue(self,cid='a',**kwargs):
        return self.box.submit(cid,1,'set_like',{'liked':True},'s',104.,expected_track='track-a',**kwargs)
    def ack(self,cid,state):
        self.box.exchange({'state':state,'ack':{'id':cid,'status':'acknowledged','readback':2}})
        return self.box.take_result(cid)
    def test_only_readback_confirms_like(self):
        self.assertTrue(self.issue())
        self.assertEqual(self.box.exchange({'state':self.state})['action'],'set_like')
        self.assertEqual(self.ack('a',self.state),'unconfirmed')
        self.assertTrue(self.issue('b'))
        self.box.exchange({'state':self.state})
        self.assertEqual(self.ack('b',dict(self.state,liked=True)),'acknowledged')
    def test_unknown_like_and_ad_fail_closed(self):
        self.assertIsNotNone(validate_command_args('set_like',{'liked':1}))
        self.box.exchange({'state':dict(self.state,liked='true')})
        self.assertFalse(self.issue())
        self.box.exchange({'state':dict(self.state,protocol=1)})
        self.assertFalse(self.issue())
    def test_switch_drops_pending_and_late_feedback(self):
        alive=True
        self.assertTrue(self.issue(liveness=lambda:alive))
        alive=False
        self.assertIsNone(self.box.exchange({'state':self.state}))
        self.assertEqual(self.box.take_result('a'),'cancelled')
        alive=True
        self.assertTrue(self.issue('b',liveness=lambda:alive))
        self.box.exchange({'state':self.state})
        alive=False
        self.assertEqual(self.ack('b',dict(self.state,liked=True)),'cancelled')
    def test_negotiated_claim_before_execution(self):
        state=dict(self.state,claimVersion=1)
        self.box.exchange({'state':state})
        live=True
        self.assertTrue(self.issue(liveness=lambda:live))
        delivered=self.box.exchange({'state':state})
        self.assertTrue(delivered['claim'])
        self.assertFalse(self.box.claim('a','wrong','track-a'))
        live=False
        self.assertFalse(self.box.claim('a','s','track-a'))
        self.assertEqual(self.box.take_result('a'),'cancelled')
        live=True
        self.assertTrue(self.issue('b',liveness=lambda:live))
        self.box.exchange({'state':state})
        self.assertTrue(self.box.claim('b','s','track-a'))
        self.assertFalse(self.box.claim('b','s','track-a'))
        self.assertEqual(self.ack('b',dict(state,liked=True)),'acknowledged')
        self.box.exchange({'state':state})
        self.assertTrue(self.issue('c'))
        self.box.exchange({'state':state})
        self.assertEqual(self.ack('c',dict(state,liked=True)),'unconfirmed')

    def test_adapter_observed_like_capabilities_and_track(self):
        adapter=BrowserAdapter(DeviceInfo(browser_bridge.TARGET,'Browser','browser','127.0.0.1',51839),1)
        adapter.mailbox=self.box
        snap=asyncio.run(adapter.poll_status())
        self.assertIn(Capability.LIKE,snap.capabilities)
        self.assertFalse(snap.liked)
        self.box.exchange({'state':dict(self.state,liked=None,speed=None,loop=None)})
        snap=asyncio.run(adapter.poll_status())
        self.assertFalse({Capability.LIKE,Capability.SPEED,Capability.REPEAT}.intersection(snap.capabilities))

if __name__=='__main__':unittest.main()
