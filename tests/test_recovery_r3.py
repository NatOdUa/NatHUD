"""R3 focused regressions: actual async scheduler, fake WinRT/MPV endpoints."""
import asyncio
import ast
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
from local_transport import mpv_operation, finite
from recovery_state import BindingCache
from smtc_local import LocalSmtcQueue
from test_ux4_transport import FakeMPV

IDENTITY=('app','Title','Artist','Album')

class Session:
    def __init__(self):
        self.calls=[];self.started=asyncio.Event();self.release=asyncio.Event();self.block=False;self.title='Title';self.outcome=True
    async def try_get_media_properties_async(self):
        return NS(title=self.title,artist='Artist',album_title='Album')
    async def try_change_playback_position_async(self,v):
        self.calls.append(('seek',v));return self.outcome
    async def try_skip_next_async(self):
        self.calls.append(('next',));self.started.set()
        if self.block:await self.release.wait()
        return self.outcome
    async def try_skip_previous_async(self):
        self.calls.append(('prev',));return self.outcome

class SmtcQueue(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.session=Session();self.identity=IDENTITY;self.feedback=[]
        self.queue=LocalSmtcQueue(lambda ident:self.session if ident==self.identity else None,lambda *x:self.feedback.append(x),capacity=3)
    def submit(self,method,*args,**kw):return self.queue.submit(asyncio.get_running_loop(),IDENTITY,method,args,**kw)
    async def drain(self):
        for _ in range(300):
            if not self.queue.running:return
            await asyncio.sleep(.005)
        self.fail('queue did not drain')
    async def test_coalesces_seek_but_preserves_navigation_order(self):
        self.session.block=True
        self.assertTrue(self.submit('try_skip_next_async'));await self.session.started.wait()
        for i in range(100):self.assertTrue(self.submit('try_change_playback_position_async',i))
        self.assertTrue(self.submit('try_skip_previous_async'))
        self.assertTrue(self.submit('try_change_playback_position_async',999))
        self.assertFalse(self.submit('try_skip_next_async'))
        self.session.release.set();await self.drain()
        self.assertEqual(self.session.calls,[('next',),('seek',99),('prev',),('seek',999)])
    async def test_invalidation_cancels_pending_and_late_feedback(self):
        self.session.block=True
        self.submit('try_skip_next_async');await self.session.started.wait()
        self.submit('try_skip_previous_async');self.queue.invalidate();self.session.release.set();await self.drain()
        self.assertEqual(self.session.calls,[('next',)]);self.assertEqual(self.feedback,[])
    async def test_live_title_mismatch_even_if_cached_state_matches(self):
        self.session.title='Other';self.submit('try_skip_next_async');await self.drain()
        self.assertEqual(self.session.calls,[]);self.assertEqual(self.feedback[-1][-1],'rejected')
    async def test_expiry_no_call(self):
        self.submit('try_skip_next_async',ttl=-1);await self.drain();self.assertEqual(self.session.calls,[])
    async def test_false_winrt_result_not_retried_or_confirmed(self):
        self.session.outcome=False;self.submit('try_skip_next_async');await self.drain()
        self.assertEqual(self.session.calls,[('next',)]);self.assertEqual(self.feedback[-1][-1],'unconfirmed')
    async def test_true_winrt_result_is_sent_not_confirmed(self):
        self.submit('try_skip_next_async');await self.drain();self.assertEqual(self.feedback[-1][-1],'sent')

class MpvProof(unittest.TestCase):
    def test_toggle_must_actually_change_pause(self):
        m=FakeMPV();m.send=Mock(return_value={'error':'success'})
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'toggle'),('unconfirmed',None))
    def test_toggle_with_unknown_state_no_write(self):
        m=FakeMPV();m.values['pause']=None
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'toggle'),('unavailable_before_write',None));self.assertEqual(m.calls,[])
    def test_repeat_requires_both_properties_readback(self):
        m=FakeMPV();m.send=Mock(return_value={'error':'success'})
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'repeat','track'),('unconfirmed',None))
        m=FakeMPV();self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'repeat','track'),('acknowledged','track'))
    def test_repeat_partial_failure_not_confirmed(self):
        m=FakeMPV();m.send=Mock(side_effect=[{'error':'success'},None])
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'repeat','track'),('unconfirmed',None))
    def test_large_int_not_finite(self):self.assertFalse(finite(10**1000))

class BindingRace(unittest.TestCase):
    def test_older_scan_cannot_overwrite_newer_owner(self):
        cache=BindingCache();started=threading.Event();release=threading.Event();out=[]
        def slow():started.set();release.wait(1);return 'old'
        thread=threading.Thread(target=lambda:out.append(cache.get('p',(1,1),slow)));thread.start()
        try:
            self.assertTrue(started.wait(1));self.assertEqual(cache.get('p',(2,2),lambda:'new'),'new')
        finally:release.set();thread.join(1)
        self.assertEqual(out,[None]);resolve=Mock();self.assertEqual(cache.get('p',(2,2),resolve),'new');resolve.assert_not_called()

class WidgetExtraction(unittest.TestCase):
    def test_module_no_main_dependency(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/'hud_widgets.py').read_text())
        self.assertEqual({n.name for n in tree.body if isinstance(n,ast.ClassDef)},{'ClickSlider','KaraokeRibbon','StripTitleLabel','LyricsWindow','SpeedPopupWidget','VolumeHudBadge'})
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and n.module in ('nathud','mpv_client','smtc_controller') for n in ast.walk(tree)))

class LocalBrowserReadback(unittest.TestCase):
    def setUp(self):
        from browser_bridge import Mailbox
        self.m=Mailbox();self.s=dict(session='doc',track='a',title='Song',playing=True,muted=False,volume=50,position=10,duration=120,actions=['play','pause','play_pause','seek','adjust_seek','set_volume','adjust_volume','set_mute','next','prev'],protocol=2,seeking=False)
        self.m.exchange({'state':self.s})
    def execute(self, action, args, update):
        self.assertTrue(self.m.submit('cmd',1,action,args,'doc',time.monotonic()+3,'a'))
        self.assertIsNotNone(self.m.exchange({'state':self.s}))
        self.s.update(update);self.m.exchange({'state':self.s,'ack':dict(id='cmd',status='acknowledged',readback=2)})
        return self.m.take_result('cmd')
    def test_volume_false_readback(self):self.assertEqual(self.execute('set_volume',{'percent':80},{}),'unconfirmed')
    def test_volume_relative_actual(self):self.assertEqual(self.execute('adjust_volume',{'delta':-10},{'volume':40}),'acknowledged')
    def test_navigation_same_track_is_not_success(self):self.assertEqual(self.execute('next',{},{}),'unconfirmed')
    def test_navigation_changed_track(self):self.assertEqual(self.execute('next',{},dict(track='b')),'acknowledged')
    def test_pause_without_change(self):self.assertEqual(self.execute('pause',{},{}),'unconfirmed')
    def test_toggle_actual_state(self):self.assertEqual(self.execute('play_pause',{},dict(playing=False)),'acknowledged')
    def test_snapshot_uses_host_clock_not_untrusted_timestamp(self):
        self.s.update(artist='Artist',album='Album',_observed_at=-1);self.m.exchange({'state':self.s});state=self.m.snapshot()
        self.assertGreaterEqual(state['_observed_at'],0);self.assertEqual(state['artist'],'Artist');self.assertEqual(state['album'],'Album')
    def test_huge_integer_rejected_without_overflow(self):
        from browser_bridge import number
        self.assertFalse(number(10**1000,0,100))
