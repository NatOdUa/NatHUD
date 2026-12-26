"""Deterministic fixtures for exact Feishin ownership, transport and source routing.
WinRT/proc/IPC objects here are fixtures, not a live Windows E2E claim.
"""
import ast
import os
import asyncio
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock
from feishin_navigation import (feishin_process_binding, matches_app, track_signature,
    matches_track, cached_native_caps, native_smtc_navigation, local_navigation,
    command_source, choose_source)
from feishin_remote import local_native_volume_attempt
from music_support import SingleFlight
from audio_routing import select_volume_route
from tests.test_native_and_navigation import MPV

ROOT=Path(__file__).resolve().parent.parent

class Proc:
    def __init__(self,pid,name,parent=None,where=r'C:\Apps\Feishin',born=1):
        self.pid=pid;self.n=name;self.p=parent;self.path=where+'\\'+name;self.born=born
    def name(self):return self.n
    def exe(self):return self.path
    def is_running(self):return True
    def parent(self):return self.p
    def create_time(self):return self.born

def pair():
    root=Proc(1,'Feishin.exe');child=Proc(2,'Feishin.exe',root)
    mpv=Proc(3,'mpv.exe',child);chrome=Proc(4,'chrome.exe')
    return root,mpv,[root,child,mpv,chrome]

def binding():
    _,m,procs=pair()
    return feishin_process_binding(m,procs)

def state():
    return {'metadata':{'title':'Keys to the City','artist':'Artist','album':'Album'},'media-title':'Artist - Keys to the City','duration':180}

class Identity(unittest.TestCase):
    def test_exact_owner_alias(self):
        b=binding()
        self.assertTrue(matches_app('mpv.exe',b))
        self.assertTrue(matches_app('org.jeffvli.feishin',b))
        self.assertTrue(matches_app(r'C:\Apps\Feishin\mpv.exe',b))
        for wrong in ('chrome.exe','my-mpv.exe',r'D:\Other\mpv.exe','mpv.exe!app','notfeishin.exe'):
            self.assertFalse(matches_app(wrong,b))
    def test_standalone_owner_is_not_feishin(self):
        f,m,procs=pair();other=Proc(9,'mpv.exe',where=r'D:\Other')
        self.assertIsNone(feishin_process_binding(other,procs+[other]))
    def test_multiple_mpv_suppresses_generic_alias(self):
        f,m,procs=pair();other=Proc(9,'mpv.exe',where=r'D:\Other')
        b=feishin_process_binding(m,procs+[other])
        self.assertFalse(matches_app('mpv.exe',b))
        self.assertTrue(matches_app('feishin.exe',b))
    def test_multiple_independent_feishin_suppresses_feishin_alias(self):
        f,m,procs=pair()
        b=feishin_process_binding(m,procs+[Proc(9,'Feishin.exe',where=r'D:\Other')])
        self.assertFalse(matches_app('feishin.exe',b))
        self.assertTrue(matches_app('mpv.exe',b))
    def test_pid_reuse_changes_binding(self):
        f,m,procs=pair();a=feishin_process_binding(m,procs);m.born=2
        self.assertNotEqual(feishin_process_binding(m,procs),a)
    def test_session_caps_require_one_exact_matching_track(self):
        data=state();data['_feishin_smtc_binding']=binding()
        row={'app_id':'mpv.exe','title':'Keys to the City','artist':'Artist','album':'Album',
             'can_next':True,'can_prev':False}
        self.assertEqual(cached_native_caps(data,[row,{'app_id':'chrome.exe'}]),{'next'})
        self.assertEqual(cached_native_caps(data,[row,dict(row)]),set())
        self.assertEqual(cached_native_caps(data,[dict(row,title='Other')]),set())
        self.assertEqual(cached_native_caps(data,[dict(row,artist='Wrong')]),set())
    def test_title_artist_album_and_duration(self):
        sig=track_signature(state())
        self.assertTrue(matches_track(sig,' artist - keys to the city ','Artist','Album',181))
        for values in [('Other','Artist','Album',180),('Keys to the City','Wrong','Album',180),
                       ('Keys to the City','Artist','Wrong',180),('Keys to the City','Artist','Album',200)]:
            self.assertFalse(matches_track(sig,*values))

def session(aid='mpv.exe', title='Keys to the City', next_enabled=True):
    return NS(source_app_user_model_id=aid,
              try_get_media_properties_async=AsyncMock(return_value=NS(title=title,artist='Artist',album_title='Album')),
              get_playback_info=lambda:NS(controls=NS(is_next_enabled=next_enabled,is_previous_enabled=True)),
              try_skip_next_async=AsyncMock(return_value=True),try_skip_previous_async=AsyncMock(return_value=True))

class NativeSMTC(unittest.IsolatedAsyncioTestCase):
    async def call(self,rows,action='next',valid=lambda:True,prewrite=lambda:True):
        mgr=NS(get_sessions=lambda:rows)
        return await native_smtc_navigation(mgr,action,binding(),track_signature(state()),valid,prewrite)
    async def test_next_targets_mpv_not_playing_chrome(self):
        m=session();c=session('chrome.exe')
        self.assertEqual(await self.call([c,m]),('sent',None))
        m.try_skip_next_async.assert_awaited_once();c.try_skip_next_async.assert_not_awaited()
    async def test_prev(self):
        m=session()
        self.assertEqual(await self.call([m],'prev'),('sent',None))
        m.try_skip_previous_async.assert_awaited_once();m.try_skip_next_async.assert_not_awaited()
    async def test_missing_disabled_wrong_track_or_ambiguous(self):
        for rows in ([],[session(next_enabled=False)],[session(title='Other')],[session(),session()],[session('chrome.exe')]):
            self.assertEqual((await self.call(rows))[0],'unavailable_before_write')
            for m in rows:m.try_skip_next_async.assert_not_awaited()
    async def test_owner_revalidation(self):
        m=session()
        self.assertEqual((await self.call([m],prewrite=lambda:False))[0],'rejected')
        m.try_skip_next_async.assert_not_awaited()
    async def test_cancel_before_write(self):
        m=session();live=[True]
        def prewrite():live[0]=False;return True
        self.assertEqual((await self.call([m],valid=lambda:live[0],prewrite=prewrite))[0],'rejected')
        m.try_skip_next_async.assert_not_awaited()
    async def test_false_and_exception_are_ambiguous(self):
        for result in (False,OSError()):
            m=session()
            if isinstance(result,Exception):m.try_skip_next_async.side_effect=result
            else:m.try_skip_next_async.return_value=result
            self.assertEqual((await self.call([m]))[0],'unconfirmed')
            m.try_skip_next_async.assert_awaited_once()
    async def test_session_changes_before_write(self):
        m=session();other=session(title='Wrong')
        mgr=Mock();mgr.get_sessions.side_effect=[[m],[other]]
        self.assertEqual((await native_smtc_navigation(mgr,'next',binding(),track_signature(state()),lambda:True,lambda:True))[0],'rejected')
        other.try_skip_next_async.assert_not_awaited();m.try_skip_next_async.assert_not_awaited()

class RealPlaylistFixture(MPV):
    def __init__(self):
        super().__init__();self.bound=binding();self.stamp=(3,1)
    def pipe_server_stamp(self,pipe):return self.stamp if self.pipe==pipe else None
    def feishin_smtc_binding(self,pipe):return self.bound
    def get(self,key,pipe_path=None):
        if key in state():return state()[key]
        return super().get(key,pipe_path)

class Navigation(unittest.TestCase):
    def setUp(self):self.m=RealPlaylistFixture();self.valid=True
    def call(self,smtc,direction='next'):
        return local_navigation(lambda:self.valid,self.m,('p','a'),direction,smtc,settle=.07)
    def test_smtc_next_and_no_double_write(self):
        def smtc(action,b,sig,valid,prewrite):
            self.assertTrue(prewrite());self.m.path='b';return 'sent',None
        self.assertEqual(self.call(smtc)[0],'acknowledged')
        self.assertEqual(self.m.calls,[])
    def test_success_ack_without_observed_change(self):
        self.assertEqual(self.call(lambda *a:('sent',None))[0],'unconfirmed')
        self.assertEqual(self.m.calls,[])
    def test_ambiguous_after_write_never_falls_back(self):
        for status in ('unconfirmed','rejected','error'):
            self.assertEqual(self.call(lambda *a:(status,None))[0],status)
        self.assertEqual(self.m.calls,[])
    def test_before_write_fallback_real_playlist(self):
        self.assertEqual(self.call(lambda *a:('unavailable_before_write',None))[0],'acknowledged')
        self.assertEqual(self.m.calls,[['playlist-next','weak']])
    def test_single_entry_never_forces_eof(self):
        self.m.ids=[20];self.m.pos=0
        self.assertEqual(self.call(lambda *a:('unavailable_before_write',None))[0],'rejected')
        self.assertFalse(self.m.calls)
    def test_standalone_uses_only_own_playlist(self):
        self.m.bound=None;smtc=Mock()
        self.assertEqual(self.call(smtc)[0],'acknowledged');smtc.assert_not_called()
        self.assertEqual(len(self.m.calls),1)
    def test_pid_replacement_before_fallback(self):
        def smtc(*a):self.m.stamp=(3,2);return 'unavailable_before_write',None
        self.assertEqual(self.call(smtc)[0],'rejected');self.assertFalse(self.m.calls)
    def test_owner_change_after_write_is_not_success(self):
        def smtc(*a):self.m.path='b';self.m.stamp=(3,2);return 'sent',None
        self.assertEqual(self.call(smtc)[0],'unconfirmed');self.assertFalse(self.m.calls)
    def test_source_change(self):
        def smtc(*a):self.valid=False;return 'unavailable_before_write',None
        self.assertEqual(self.call(smtc)[0],'rejected');self.assertFalse(self.m.calls)
    def test_stale_initial_path(self):
        self.m.path='wrong';smtc=Mock()
        self.assertEqual(self.call(smtc)[0],'rejected');smtc.assert_not_called()

    def test_local_navigation_prefers_feishin_remote_for_prev_and_falls_back_when_unavailable(self):
        smtc=Mock(return_value=('sent',None))
        # Remote switches track for 'prev' -> acknowledged without touching SMTC
        def remote_prev_switch(action, valid, prewrite, meta, mtitle):
            self.assertEqual(action, 'prev')
            self.assertTrue(prewrite())
            self.m.path='prev_track'
            return 'sent', None
        self.assertEqual(local_navigation(lambda:self.valid, self.m, ('p','a'), 'prev', smtc, settle=.07, remote=remote_prev_switch), ('acknowledged', {'path':'prev_track'}))
        smtc.assert_not_called()
        # Remote restarts current track -> restarted without touching SMTC
        self.m.path='a'
        pos_state=[25.0]
        orig_get=self.m.get
        def get_with_pos(key, pipe_path=None):
            if key=='time-pos':return pos_state[0]
            return orig_get(key, pipe_path)
        self.m.get=get_with_pos
        def remote_prev_restart(action, valid, prewrite, meta, mtitle):
            pos_state[0]=0.2
            return 'sent', None
        self.assertEqual(local_navigation(lambda:self.valid, self.m, ('p','a'), 'prev', smtc, settle=.07, remote=remote_prev_restart), ('restarted', {'path':'a'}))
        smtc.assert_not_called()
        # Remote unavailable_before_write -> falls back cleanly to SMTC
        def smtc_ok(*a):
            self.m.path='prev_smtc'
            return 'sent', None
        smtc.side_effect=smtc_ok
        self.assertEqual(local_navigation(lambda:self.valid, self.m, ('p','a'), 'prev', smtc, settle=.07, remote=lambda *a:('unavailable_before_write', None)), ('acknowledged', {'path':'prev_smtc'}))
        smtc.assert_called_once()

    def test_feishin_remote_navigation_sends_previous_event_and_guards_song(self):
        from feishin_remote import feishin_remote_navigation
        sent_actions=[]
        class FakeSession:
            def __init__(self, port, user, pw): pass
            async def connect(self):
                return {'song': {'name': 'Keys to the City', 'artistName': 'Artist'}}
            async def send(self, action):
                sent_actions.append(action)
                return 'sent'
            async def close(self): pass
        from unittest.mock import patch as _patch
        with _patch('socket.create_connection'):
            res=feishin_remote_navigation(lambda:True, lambda:True, 4333, 'prev', {'title':'Keys to the City','artist':'Artist'}, 'Keys to the City', session_factory=FakeSession)
            self.assertEqual(res, ('sent', None))
            self.assertEqual(sent_actions, ['prev'])
            # Track mismatch returns unavailable_before_write without sending
            sent_actions.clear()
            res2=feishin_remote_navigation(lambda:True, lambda:True, 4333, 'prev', {'title':'Other','artist':'Artist'}, 'Other', session_factory=FakeSession)
            self.assertEqual(res2, ('unavailable_before_write', None))
            self.assertEqual(sent_actions, [])
            # Connect error returns unavailable_before_write
            class FailSession(FakeSession):
                async def connect(self): raise OSError('auth failed')
            res3=feishin_remote_navigation(lambda:True, lambda:True, 4333, 'prev', {'title':'Keys to the City'}, 'Keys to the City', session_factory=FailSession)
            self.assertEqual(res3, ('unavailable_before_write', None))

class Arbitration(unittest.TestCase):
    def test_manual_feishin_never_falls_to_chrome(self):
        self.assertEqual(choose_source('feishin','smtc',False,False,True,True,False,None,1),'feishin')
        self.assertEqual(command_source('feishin','smtc'),'feishin')
    def test_explicit_smtc_stays_smtc(self):
        self.assertEqual(choose_source('smtc','feishin',True,True,False,False,False,None,1),'smtc')
        self.assertEqual(command_source('smtc','feishin'),'smtc')
    def test_auto_track_transition_and_bounded_grace(self):
        self.assertEqual(choose_source('auto','feishin',False,False,True,True,False,10,11),'feishin')
        self.assertEqual(choose_source('auto','feishin',False,False,True,True,False,10,13),'smtc')
        self.assertEqual(choose_source('auto','smtc',True,True,True,True,False,10,13),'feishin')
    def test_auto_explicit_hold(self):
        self.assertEqual(choose_source('auto','smtc',True,True,True,True,True,10,13),'smtc')

def extract(*names):
    tree=ast.parse((ROOT/'nathud.pyw').read_text(encoding='utf-8'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
    ns={'command_source':command_source,'time':time,'local_navigation':local_navigation}
    nodes=[n for n in list(tree.body)+list(cls.body) if isinstance(n,ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'integration','exec'),ns)
    return ns

class Integration(unittest.TestCase):
    def test_explicit_feishin_target_does_not_access_system_mixer(self):
        n=extract('_command_source','_local_target_key')
        gui=NS(media_source='feishin',_active_source='smtc',remote_mgr=NS(is_remote_active=False),
               _mpv_poller=NS(current=lambda:{}),smtc=Mock())
        gui._command_source=lambda:n['_command_source'](gui)
        self.assertIsNone(n['_local_target_key'](gui))
        gui._mpv_poller.current=lambda:{'_pipe_path':'p','path':'a','_pipe_server_stamp':(42,1)}
        self.assertEqual(n['_local_target_key'](gui),('mpv','p','a',(42,1)));gui.smtc.get_state.assert_not_called()
    def test_navigation_worker_accepts_second_click_without_gui_block(self):
        n=extract('_dispatch_feishin_transport','_consume_navigation_result')
        from navigation_lane import NavigationLane
        gate=threading.Event();m=RealPlaylistFixture();m.for_stamp=lambda stamp:m
        def backend(*a):
            gate.wait(1);m.path='b' if m.path=='a' else 'c';return 'sent',None
        gui=NS(_local_target_key=lambda:('mpv','p','a',(42,1)),_remote_bot_nav_lock=threading.Lock(),
               _local_nav_job=NavigationLane(),_local_nav_epoch=1,_command_source=lambda:'feishin',
               remote_mgr=NS(is_remote_active=False),mpv=m,smtc=NS(feishin_transport=backend),
               _show_temp_cube_status=Mock())
        start=time.monotonic()
        self.assertTrue(n['_dispatch_feishin_transport'](gui,'next'))
        self.assertLess(time.monotonic()-start,.1)
        self.assertTrue(n['_dispatch_feishin_transport'](gui,'next'))
        gate.set()
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            n['_consume_navigation_result'](gui)
            if gui._show_temp_cube_status.call_count==2:break
            time.sleep(.01)
        gui._local_nav_job.close()
        self.assertEqual(gui._show_temp_cube_status.call_count,2)
        self.assertEqual(m.path,'c')
    def test_real_submit_uses_mpv_when_native_disabled_and_never_mixer(self):
        n=extract('_command_source','_local_target_key','_submit_local')
        native,ipc,mixer=Mock(),Mock(),Mock()
        n.update(os=os,_auto_volume_background=native,mpv_operation=ipc,_mixer_command_background=mixer)
        gui=NS(media_source='feishin',_active_source='smtc',
               remote_mgr=NS(is_remote_active=False),
               _mpv_poller=NS(current=lambda:{'_pipe_path':'p','path':'a','_pipe_server_stamp':(42,1)}),
               smtc=Mock(),mpv=Mock(),_local_transport=Mock(),
               _native_volume_backoff=Mock(),cfg={'feishin_native_volume':False})
        gui._command_source=lambda:n['_command_source'](gui)
        gui._local_target_key=lambda:n['_local_target_key'](gui)
        self.assertTrue(n['_submit_local'](gui,'volume_delta',5))
        self.assertIs(gui._local_transport.submit.call_args.args[2],ipc)
        gui.cfg['feishin_native_volume']=True
        self.assertTrue(n['_submit_local'](gui,'volume_delta',5))
        self.assertIs(gui._local_transport.submit.call_args.args[2],native)
        gui.smtc.get_state.assert_not_called();mixer.assert_not_called()

    def test_actual_auto_volume_routes_once(self):
        n=extract('_auto_volume_background')
        native=Mock(return_value=('unavailable_before_write',None))
        ipc=Mock(return_value=('acknowledged',15))
        n.update(select_volume_route=select_volume_route,_native_volume_background=native,mpv_operation=ipc)
        mpv=RealPlaylistFixture()
        self.assertEqual(n['_auto_volume_background'](lambda:True,mpv,('p','a'),4333,'','','volume_delta',5),('acknowledged',('MPV',15)))
        native.assert_called_once();ipc.assert_called_once()
        ipc.reset_mock();native.return_value=('unconfirmed',None)
        self.assertEqual(n['_auto_volume_background'](lambda:True,mpv,('p','a'),4333,'','','volume_delta',5),('unconfirmed',None))
        ipc.assert_not_called()

    def test_remote_volume_adapter_unwraps_actual_value(self):
        n=extract('_remote_auto_volume_background')
        route=Mock(return_value=('acknowledged',('MPV',15)))
        n['_auto_volume_background']=route
        self.assertEqual(n['_remote_auto_volume_background'](lambda:True,None,('p','a'),4333,'','',15),('acknowledged',15))
        route.assert_called_once()

class CurrentVolume(unittest.IsolatedAsyncioTestCase):
    async def test_relative_from_actual_mpv_not_stale_api(self):
        s=NS(connect=AsyncMock(return_value={'volume':80}),send=AsyncMock(return_value='sent'),close=AsyncMock())
        result=await local_native_volume_attempt(s,lambda:True,'volume_delta',5,
                                                state_guard=lambda st:True,current_volume=lambda:10)
        self.assertEqual(result,('sent',15));s.send.assert_awaited_once_with('volume',15)
    async def test_unknown_current_value_is_not_a_write(self):
        s=NS(connect=AsyncMock(return_value={'volume':80}),send=AsyncMock(),close=AsyncMock())
        result=await local_native_volume_attempt(s,lambda:True,'volume_delta',5,
                                                state_guard=lambda st:True,current_volume=lambda:None)
        self.assertEqual(result[0],'unavailable_before_write');s.send.assert_not_awaited()

if __name__=='__main__':unittest.main()
