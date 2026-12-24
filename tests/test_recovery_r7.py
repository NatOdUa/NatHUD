"""R7 regression probes: real queues/HTTP where possible; Win32 calls explicitly mocked."""
import asyncio
import ctypes
import itertools
import math
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from browser_bridge import Mailbox
from feishin_navigation import local_navigation
from feishin_remote import credential_target, native_song_matches
from local_transport import SerialTransport
from mpv_client import MpvClient
from music_support import atomic_json_write,read_json_object
from native_pairing import ticket_target,registered_scope
from navigation_lane import NavigationLane
from profile_scope import profile_scope,profile_autostart
from recovery_persistence import quarantine_invalid_profile
from smtc_controller import SmtcController
from taskbar_widget import SlotPolicy
from artwork_support import read_matching_local_art
from native_volume_pool import NativeVolumePool


def wait_for(check,timeout=2.):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if check():return True
        time.sleep(.005)
    return bool(check())


class Commands(unittest.TestCase):
    def test_40_wheel_events_coalesce_without_dropping(self):
        q=SerialTransport();self.addCleanup(q.close);q.select('A')
        release=threading.Event();self.addCleanup(release.set);running=threading.Event()
        observed=[]
        def hold(valid):running.set();release.wait(1);return 'acknowledged',None
        def volume(valid,delta):
            if valid():observed.append(delta)
            return 'acknowledged',delta
        self.assertTrue(q.submit('A','hold',hold));self.assertTrue(running.wait(1))
        for _ in range(40):self.assertTrue(q.submit('A','volume_delta',volume,5,delta_index=0))
        self.assertEqual(len(q.jobs),1)
        release.set();self.assertTrue(wait_for(lambda:observed==[200]))
    def test_opposite_delta_and_absolute_barriers_preserve_order(self):
        q=SerialTransport();self.addCleanup(q.close);q.select('A')
        seen=[]
        def fn(valid,x):seen.append(x);return 'acknowledged',x
        for kind,n in [('volume_delta',5),('volume_delta',5),('volume_delta',-5),('volume',40),('volume_delta',5)]:
            q.submit('A',kind,fn,n,delta_index=0 if kind.endswith('delta') else None)
        self.assertTrue(wait_for(lambda:len(seen)==4));self.assertEqual(seen,[10,-5,40,5])
    def test_generation_cancels_coalesced_pending(self):
        q=SerialTransport();self.addCleanup(q.close);q.select('A')
        fn=Mock(return_value=('acknowledged',5))
        q.submit('A','volume_delta',fn,5,delta_index=0)
        q.select('B');time.sleep(.09);fn.assert_not_called()
    def test_repeat_without_consuming_result_and_stale_path_continuation(self):
        q=NavigationLane();self.addCleanup(q.close)
        seen=[]
        def execute(valid,target,action):
            self.assertTrue(valid());seen.append((target[2],action))
            return 'acknowledged',{'path':'B' if target[2]=='A' else 'C'}
        target=('mpv','pipe','A',(5,1))
        self.assertTrue(q.submit(1,target,'next',execute));self.assertTrue(wait_for(lambda:len(q.results)==1))
        self.assertTrue(q.submit(1,target,'next',execute));self.assertTrue(wait_for(lambda:len(q.results)==2))
        self.assertEqual(seen,[('A','next'),('B','next')])
    def test_uncertain_first_disarms_queued_dependent_click(self):
        q=NavigationLane();self.addCleanup(q.close)
        release=threading.Event();self.addCleanup(release.set)
        calls=[]
        def execute(valid,target,action):calls.append(action);release.wait(1);return 'unconfirmed',None
        target=('mpv','pipe','A',(5,1))
        q.submit(1,target,'next',execute);q.submit(1,target,'prev',execute)
        release.set();self.assertTrue(wait_for(lambda:len(q.results)==2))
        self.assertEqual(calls,['next']);self.assertIn((1,('cancelled',None)),q.take())
    def test_prev_restart_is_not_track_changed(self):
        m=NS(_pipe=lambda:'p',pipe_server_stamp=lambda p:(1,1),feishin_smtc_binding=lambda p:((1,1),(),{'mpv'}),sent=False)
        def get(prop,**kw):
            return {'path':'A','time-pos':0 if m.sent else 30,'metadata':{'title':'T'},'duration':180,'media-title':'T'}[prop]
        m.get=get
        def smtc(*args):m.sent=True;return 'sent',None
        self.assertEqual(local_navigation(lambda:True,m,('p','A'),'prev',smtc),('restarted',{'path':'A'}))


class ProfileAndBrowser(unittest.TestCase):
    def test_config_nonfinite_nested_unknown_quarantined_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json';p.write_text('{"unknown":{"list":[1e10000]}}')
            with self.assertRaises(ValueError):read_json_object(p)
            invalid=quarantine_invalid_profile(p);self.assertTrue(invalid.is_file())
            atomic_json_write(p,{'x':3});before=p.read_bytes()
            with self.assertRaises(ValueError):atomic_json_write(p,{'unknown':[math.inf]})
            self.assertEqual(p.read_bytes(),before)
    def test_namespaces_path_and_exe_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=p/'A/config.json';b=p/'B/config.json';exe=p/'NatHUD.exe'
            sa,sb=profile_scope(a,exe),profile_scope(b,exe)
            self.assertNotEqual(sa,sb)
            self.assertNotEqual(sa,profile_scope(a,p/'NatHUD1.exe'))
            self.assertEqual(sa,profile_scope(p/'A/../A/config.json',exe))
            self.assertNotEqual(profile_autostart(a,exe),profile_autostart(b,exe))
            self.assertNotEqual(ticket_target(sa),ticket_target(sb))
            self.assertNotEqual(credential_target(str(exe),['--dev-profile','9','--profile-config',str(a)],{}),
                                credential_target(str(exe),['--dev-profile','9','--profile-config',str(b)],{}))
            manifest=p/'native.json'
            self.assertIsNone(registered_scope(manifest))
            manifest.with_suffix('.scope').write_text(sa)
            self.assertEqual(registered_scope(manifest),sa)
    def test_browser_all_actions_deadline_and_no_ad_guard_conflation(self):
        for action,args in [('set_volume',{'percent':30}),('next',{}),('play_pause',{})]:
            m=Mailbox()
            s=dict(session='session',track='vid',title='T',playing=True,muted=False,volume=50,position=3,duration=180,actions=[action],protocol=2,seeking=False)
            m.exchange({'state':s})
            self.assertTrue(m.submit('A',1,action,args,'session',m.clock()+1))
            c=m.exchange({'state':s});self.assertGreater(c['ttl_ms'],0);self.assertLessEqual(c['ttl_ms'],1000);self.assertFalse(c['require_verified'])
    def test_bounded_replay_history_revokes_old_token_and_allows_new_pairing(self):
        from browser_bridge import PairingExhausted
        m=Mailbox();old=m.token
        st=dict(session='a',track='vid',title='T',playing=True,muted=False,volume=50,position=3,duration=180,actions=['pause'],protocol=2,seeking=False)
        for i in range(257):m.exchange({'state':dict(st,session=f'doc{i}')})
        with self.assertRaises(PairingExhausted):m.exchange({'state':dict(st,session='new')})
        self.assertIsNone(m.snapshot());self.assertNotEqual(m.token,old)
        self.assertFalse(m.authorize_exchange(old,'','doc0'))
        self.assertTrue(m.authorize_exchange(m.token,'','new'))
        m.exchange({'state':dict(st,session='new')});self.assertEqual(m.snapshot()['session'],'new')
    def test_slot_small_move_and_duplicate_observation(self):
        p=SlotPolicy();old=(0,1392,420,48);new=(5,1392,420,48)
        self.assertIsNone(p.observe('s',old,0,0))
        self.assertIsNone(p.observe('s',old,0,0))
        self.assertEqual(p.observe('s',old,1,1),old)
        self.assertEqual(p.observe('s',new,2,2),new)
        p.reset();self.assertEqual(p.observe('new-epoch',new,3,3,previous_safe=old),new)
        self.assertIsNone(p.observe('new-epoch',None,4,4))
        self.assertIsNone(p.observe('s',old,5,5))
        self.assertTrue(p.awaiting_confirmation('s',5.1))
        self.assertFalse(p.awaiting_confirmation('s',10))


class Win32Contract(unittest.TestCase):
    def client(self):
        c=MpvClient.__new__(MpvClient);c._kernel32=Mock();c._kernel32.CreateEventW.return_value=456
        c._kernel32.CreateFileW.return_value=123;c._request_ids=itertools.count(1)
        c._ipc_lock=threading.RLock();c._pipe=lambda:'p';c._pending_io=None
        return c
    def test_pending_write_cancel_retains_memory_and_prevents_reuse(self):
        c=self.client();k=c._kernel32
        k.WriteFile.return_value=False;k.WaitForSingleObject.return_value=258
        with patch.object(ctypes,'get_last_error',return_value=997,create=True):
            self.assertIsNone(c.send(['get_property','path'],timeout_sec=.02))
        k.CancelIoEx.assert_called_once();self.assertIsNotNone(c._pending_io)
        self.assertEqual(k.CreateFileW.call_args.args[5],0x40000000)
        self.assertLessEqual(k.WaitForSingleObject.call_args.args[1],20)
        k.CloseHandle.assert_not_called()
        self.assertIsNone(c.send(['get_property','path'],timeout_sec=.02))
        k.CreateFileW.assert_called_once()
        k.WaitForSingleObject.return_value=0
        self.assertTrue(c._reap_pending())
        self.assertEqual([x.args[0] for x in k.CloseHandle.call_args_list],[456,123])
    def test_poll_identity_recovers_after_cancelled_io_completes(self):
        c=self.client();k=c._kernel32
        k.WriteFile.return_value=False;k.WaitForSingleObject.return_value=258
        with patch.object(ctypes,'get_last_error',return_value=997,create=True):
            self.assertIsNone(c.send(['get_property','path'],timeout_sec=.02))
        self.assertIsNone(c.pipe_server_stamp('p'))
        k.CreateFileW.assert_called_once()
        k.WaitForSingleObject.return_value=0
        def pid(handle,out):out._obj.value=42;return True
        k.GetNamedPipeServerProcessId.side_effect=pid
        with patch('psutil.Process',return_value=NS(pid=42,is_running=lambda:True,create_time=lambda:3.0)):
            self.assertEqual(c.pipe_server_stamp('p'),(42,3.0))
        self.assertIsNone(c._pending_io)
        self.assertEqual(k.CreateFileW.call_count,2)
    def test_read_write_immediate_response(self):
        c=self.client();k=c._kernel32
        count=[0]
        def write(h,buffer,length,n,ov):
            self.assertIsNone(n);count[0]=length;return True
        def read(h,buffer,length,n,ov):
            response=b'{"request_id":1,"error":"success","data":42}\n'
            ctypes.memmove(buffer,response,len(response));self.assertIsNone(n);count[0]=len(response);return True
        def result(h,ov,n,wait):n._obj.value=count[0];return True
        k.GetOverlappedResult.side_effect=result
        k.WriteFile.side_effect=write;k.ReadFile.side_effect=read
        self.assertEqual(c.get('volume'),42)
        self.assertEqual(k.CloseHandle.call_count,3)
    def test_unique_feishin_among_multiple_candidates_and_explicit_fail_closed(self):
        c=MpvClient.__new__(MpvClient);c.configured_pipe='';c._owned_by_feishin=lambda p:p=='F'
        with patch('mpv_client.glob.glob',return_value=['standalone','F']):
            self.assertEqual(MpvClient._pipe(c),'F')
            c.configured_pipe='gone';self.assertIsNone(MpvClient._pipe(c))
            c.configured_pipe='';c._owned_by_feishin=lambda _:True
            self.assertIsNone(MpvClient._pipe(c))


class IdentityAndSmtc(unittest.IsolatedAsyncioTestCase):
    async def test_bad_neighbour_keeps_selected_healthy(self):
        class Bad:
            source_app_user_model_id='bad.exe'
            def get_playback_info(self):return None
            async def try_get_media_properties_async(self):raise RuntimeError('fixture')
        class Good:
            source_app_user_model_id='good.exe'
            def get_playback_info(self):return None
            def get_timeline_properties(self):return None
            async def try_get_media_properties_async(self):return NS(title='Good',artist='Artist',album_title='Album',thumbnail=None)
        c=SmtcController();c._running=True;c.selected_app_id='good.exe'
        manager=NS(get_sessions=lambda:[Good(),Bad()]);c.manager=manager
        task=asyncio.create_task(c._worker())
        try:
            await asyncio.sleep(.05)
            self.assertIs(c.manager,manager);self.assertTrue(c.get_state()['has_session'])
            self.assertEqual(c.get_state()['title'],'Good')
        finally:
            c.stop();task.cancel()
            try:await task
            except asyncio.CancelledError:pass
    async def test_no_wrong_artist_or_unowned_art(self):
        self.assertFalse(native_song_matches({'song':{'title':'Song','artist':'Other'}},{'title':'Song','artist':'Artist'},None))
        wrong=NS(source_app_user_model_id='C:/Standalone/mpv.exe',try_get_media_properties_async=Mock())
        manager=NS(get_sessions=lambda:[wrong])
        bound=((1,1),(),frozenset({('mpv.exe','c:\\feishin\\mpv.exe')}))
        self.assertIsNone(await read_matching_local_art(manager,Mock(),'Song','Artist','Album',180,binding=bound))
        wrong.try_get_media_properties_async.assert_not_called()


class PersistentRemote(unittest.IsolatedAsyncioTestCase):
    async def test_real_local_websocket_reuses_auth_and_rechecks_identity(self):
        try:from aiohttp import web
        except ImportError:self.skipTest('aiohttp unavailable')
        messages=[];current=[40]
        async def handler(req):
            ws=web.WebSocketResponse();await ws.prepare(req)
            messages.append(await ws.receive_json())
            await ws.send_json({'event':'state','data':{'song':{'name':'T'},'volume':40}})
            async for msg in ws:
                if msg.type.name=='TEXT':
                    event=msg.json();messages.append(event)
                    current[0]=event['volume']
                    await ws.send_json({'event':'volume','data':current[0]})
            return ws
        app=web.Application();app.router.add_get('/',handler)
        runner=web.AppRunner(app);await runner.setup()
        site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
        port=site._server.sockets[0].getsockname()[1]
        pool=NativeVolumePool(idle=.5)
        try:
            async def attempt(stamp=(1,1),accept=True):
                return await asyncio.to_thread(pool.attempt,('pipe',stamp),port,'fixture','secret',lambda:True,'volume_delta',5,
                    state_guard=lambda state:accept and state['song']['name']=='T',current_volume=lambda:current[0])
            self.assertEqual(await attempt(),('sent',45))
            await asyncio.sleep(.05)
            self.assertEqual(await attempt(),('sent',50))
            await asyncio.sleep(.05)
            self.assertEqual([m['event'] for m in messages],['authenticate','volume','volume'])
            self.assertEqual(await attempt(accept=False),('unavailable_before_write',None))
            self.assertEqual(len(messages),3)
            self.assertEqual(await attempt(stamp=(1,2)),('sent',55))
            await asyncio.sleep(.05)
            self.assertEqual([m['event'] for m in messages],['authenticate','volume','volume','authenticate','volume'])
        finally:
            pool.close()
            if pool.thread:await asyncio.to_thread(pool.thread.join,2)
            await runner.cleanup()
