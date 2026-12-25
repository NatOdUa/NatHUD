import ast
from pathlib import Path
from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import Mock, AsyncMock
from audio_routing import audio_identity, matching_sessions, mixer_write, select_volume_route, packaged_identity, matching_packaged_sessions, PreflightBackoff
from feishin_remote import local_native_volume_attempt
from desktop_mode import taskbar_slot, WindowsDesktop

class Geometry(TestCase):
    def test_left_right_and_negative_monitor(self):
        bar=(-2560,1392,2560,48)
        occupied=[(-1600,1392,700,48),(-300,1392,300,48)]
        self.assertEqual(taskbar_slot(bar,occupied,420,280),(-2560,1392,420,48))
        self.assertEqual(taskbar_slot(bar,occupied,420,280,right=True),(-724,1392,420,48))
    def test_compact_and_no_fabrication(self):
        bar=(0,0,800,48)
        occupied=[(0,0,100,48),(400,0,400,48)]
        self.assertEqual(taskbar_slot(bar,occupied,420,280),(104,0,292,48))
        self.assertIsNone(taskbar_slot(bar,occupied,420,300))
        for missing in ([],None,[(0,90,20,40)]):
            self.assertIsNone(taskbar_slot(bar,missing,420,280))
        self.assertIsNone(taskbar_slot((0,0,48,800),occupied,420,280))

class Hook(TestCase):
    def test_registration_lifetime_and_cleanup(self):
        n=WindowsDesktop.__new__(WindowsDesktop)
        n._event_hooks=[];n._event_callback=None;n._hook_type=lambda f:f;n.u=Mock()
        n.u.SetWinEventHook.side_effect=[10,11,12];n.u.UnhookWinEvent.return_value=True
        n._class=lambda hwnd:'Shell_TrayWnd' if hwnd==1 else 'other';n._pid=lambda hwnd:5
        notify=Mock()
        self.assertTrue(n.start_taskbar_watch(notify))
        self.assertEqual(n.u.SetWinEventHook.call_count,3)
        self.assertTrue(all(call.args[-1]==2 for call in n.u.SetWinEventHook.call_args_list))
        self.assertTrue(n.start_taskbar_watch(notify));self.assertEqual(n.u.SetWinEventHook.call_count,3)
        callback=n._event_callback
        callback(None,0x8004,2,0,0,0,0);notify.assert_not_called()
        callback(None,0x8004,1,0,0,0,0);callback(None,3,2,0,0,0,0)
        self.assertEqual(notify.call_count,2)
        n.stop_taskbar_watch();self.assertEqual(n.u.UnhookWinEvent.call_count,3)
        self.assertIsNone(n._event_callback)

class Audio(TestCase):
    def test_exact_application_and_unknown_desktop_exe(self):
        a,b=object(),object()
        sessions=[(1,r'C:\Apps\myplayer.exe',a),(2,r'C:\Apps\notmyplayer.exe',b)]
        self.assertEqual(matching_sessions('myplayer.exe',sessions),[a])
        self.assertEqual(matching_sessions(r'C:\Apps\myplayer.exe',sessions),[a])
        self.assertEqual(matching_sessions('myplayer',sessions),[])
    def test_pwa_and_system_not_guessed(self):
        for identity in ('Chrome!app','Chrome._crx_abcd','SpotifyAB.SpotifyMusic_123!Spotify',
                         'foo.chrome',r'C:\Windows\audiodg.exe','msedgewebview2.exe','svchost.exe'):
            self.assertIsNone(audio_identity(identity))
    def test_ambiguous_process_or_installation(self):
        a,b=object(),object()
        self.assertEqual(matching_sessions('vlc',[(1,r'C:\Apps\vlc.exe',a),(2,r'C:\Apps\vlc.exe',b)]),[])
        self.assertEqual(matching_sessions('chrome',[(1,r'C:\Apps\chrome.exe',a),(2,r'D:\Apps\chrome.exe',b)]),[])
        self.assertEqual(matching_sessions('chrome',[(1,r'C:\Apps\chrome.exe',a),(2,r'C:\Apps\chrome.exe',b)]),[a,b])
    def test_verified_package_only_and_browser_pwa_exclusion(self):
        aid='SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify'
        family=aid.split('!')[0]
        ctl=object();path=r'C:\Program Files\WindowsApps\Spotify.exe'
        rows=[(7,path,aid,family,ctl)]
        self.assertEqual(matching_packaged_sessions(aid,rows),[ctl])
        self.assertEqual(matching_packaged_sessions(aid,[(7,path,aid,'wrong_family',ctl)]),[])
        self.assertEqual(matching_packaged_sessions(aid,rows+[(8,path,aid,family,object())]),[])
        self.assertEqual(matching_packaged_sessions(aid,[(7,r'C:\Apps\msedgewebview2.exe',aid,family,ctl)]),[])
        self.assertIsNone(packaged_identity('Microsoft.MicrosoftEdge_8wekyb3d8bbwe!App'))
        self.assertEqual(audio_identity('org.jeffvli.feishin'),('feishin.exe',None))
    def test_preflight_backoff_does_not_cache_attempted_write(self):
        now=[0.];p=PreflightBackoff(lambda:now[0]);valid=lambda:True
        attempt=Mock(return_value=('unavailable_before_write',None))
        for _ in range(2):self.assertEqual(p.run('a',valid,attempt)[0],'unavailable_before_write')
        attempt.assert_called_once()
        now[0]=4.;attempt.return_value=('unconfirmed',None)
        self.assertEqual(p.run('a',valid,attempt)[0],'unconfirmed')
        self.assertEqual(p.run('a',valid,attempt)[0],'unconfirmed')
        self.assertEqual(attempt.call_count,3)
        p.reset();attempt.return_value=('unavailable_before_write',None)
        p.run('a',valid,attempt);p.reset();p.run('a',valid,attempt)
        self.assertEqual(attempt.call_count,5)
    def test_isolated_credential_and_profile(self):
        from feishin_remote import credential_target
        import os
        from types import SimpleNamespace
        self.assertNotEqual(credential_target('NatHUD_v225_P0_DEV_test.exe',[],{}),
                            credential_target('NatHUD.exe',[],{}))
        self.assertEqual(credential_target('pythonw.exe',['nathud.pyw','--dev-profile','9'],{}),
                         'NatHUD/V225P0DEV/FeishinRemote/v1')
        tree=ast.parse((Path(__file__).resolve().parent.parent/'nathud.pyw').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_dev_profile_generation')
        ns={'os':os,'sys':SimpleNamespace(executable='NatHUD_v225_P0_DEV_test.exe',argv=['NatHUD_v225_P0_DEV_test.exe'],frozen=True)}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'profile','exec'),ns)
        self.assertEqual(ns['_dev_profile_generation'](),9)
    def test_mpv_no_volume_preflight_or_changed_track_before_write(self):
        from local_transport import mpv_operation
        mpv=Mock();mpv._pipe.return_value='pipe'
        mpv.get.side_effect=lambda prop,**kw: 'track' if prop=='path' else None
        for kind in ('volume','volume_delta'):
            self.assertEqual(mpv_operation(lambda:True,mpv,('pipe','track'),kind,5),('unavailable_before_write',None))
        mpv.send.assert_not_called()
        mpv.get.side_effect=['track',50,'different track']
        self.assertEqual(mpv_operation(lambda:True,mpv,('pipe','track'),'volume_delta',5),('rejected',None))
        mpv.send.assert_not_called()
    def test_one_write_and_readback_same_control(self):
        ctl=Mock();ctl.GetMasterVolume.side_effect=[.5,.55]
        self.assertEqual(mixer_write(lambda:True,[ctl],'volume_delta',5),('acknowledged',55))
        ctl.SetMasterVolume.assert_called_once_with(.55,None)
    def test_target_expiry_stops_before_write(self):
        ctl=Mock();ctl.GetMasterVolume.return_value=.5;valid=Mock(side_effect=[True,False])
        self.assertEqual(mixer_write(valid,[ctl],'volume_delta',5),('unconfirmed',None))
        ctl.SetMasterVolume.assert_not_called()
    def test_no_fallback_after_possible_write(self):
        for status in ('unconfirmed','rejected','error','sent'):
            second=Mock();self.assertEqual(select_volume_route(lambda:True,[('API',lambda:(status,None)),('MPV',second)]),(status,None));second.assert_not_called()
        error=Mock(side_effect=OSError());second=Mock()
        self.assertEqual(select_volume_route(lambda:True,[('API',error),('MPV',second)]),('unconfirmed',None));second.assert_not_called()
    def test_preflight_only_fallback(self):
        second=Mock(return_value=('acknowledged',55))
        self.assertEqual(select_volume_route(lambda:True,[('API',lambda:('unavailable_before_write',None)),('MPV',second)]),('acknowledged',('MPV',55)));second.assert_called_once()
        second.reset_mock();valid=Mock(side_effect=[True,False])
        self.assertEqual(select_volume_route(valid,[('API',lambda:('unavailable_before_write',None)),('MPV',second)]),('rejected',None));second.assert_not_called()

class Native(IsolatedAsyncioTestCase):
    def session(self):
        return Mock(connect=AsyncMock(return_value={'volume':50}),send=AsyncMock(return_value='sent'),close=AsyncMock())
    async def call(self,s,guard=lambda _:True):
        return await local_native_volume_attempt(s,lambda:True,'volume_delta',5,state_guard=guard)
    async def test_connection_refused_is_prewrite(self):
        s=self.session();s.connect.side_effect=ConnectionRefusedError()
        self.assertEqual(await self.call(s),('unavailable_before_write',None));s.send.assert_not_awaited();s.close.assert_awaited_once()
    async def test_uncertain_send_no_fallback(self):
        s=self.session();s.send.side_effect=TimeoutError()
        self.assertEqual(await self.call(s),('unconfirmed',None));s.send.assert_awaited_once_with('volume',55)
    async def test_wrong_track_prewrite_only(self):
        s=self.session();self.assertEqual(await self.call(s,lambda _:False),('unavailable_before_write',None));s.send.assert_not_awaited()
    async def test_normal_send_not_readback(self):
        s=self.session();self.assertEqual(await self.call(s),('sent',55))

class Integration(TestCase):
    def test_actual_auto_route_readback(self):
        tree=ast.parse((Path(__file__).resolve().parent.parent/'nathud.pyw').read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_auto_volume_background')
        second=Mock(return_value=('acknowledged',55))
        first=Mock(return_value=('unavailable_before_write',None))
        ns={'select_volume_route':select_volume_route,'_native_volume_background':first,'mpv_operation':second}
        exec(compile(ast.Module(body=[node],type_ignores=[]),'route','exec'),ns)
        mpv=Mock();mpv._pipe.return_value='pipe';mpv.get.return_value='song';mpv.pipe_server_stamp.return_value=(42,1)
        call=lambda:ns['_auto_volume_background'](lambda:True,mpv,('pipe','song'),4333,'','','volume_delta',5)
        self.assertEqual(call(),('acknowledged',('MPV',55)));second.assert_called_once()
        second.reset_mock();first.return_value=('unconfirmed',None)
        self.assertEqual(call(),('unconfirmed',None));second.assert_not_called()

    def test_actual_submit_uses_identity_not_display_label(self):
        from types import SimpleNamespace as NS
        tree=ast.parse((Path(__file__).resolve().parent.parent/'nathud.pyw').read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        node=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_submit_local')
        from audio_routing import is_browser, mixer_identity_available
        worker=Mock()
        ns={'mixer_identity_available':mixer_identity_available,'is_browser':is_browser,'_mixer_command_background':worker}
        exec(compile(ast.Module(body=[node],type_ignores=[]),'dispatch','exec'),ns)
        transport=Mock();transport.submit.return_value=True
        target=('mixer','myplayer.exe','Chrome','title','artist')
        smtc=Mock();smtc.get_available_sessions.return_value=[{'app_id':'myplayer.exe'}]
        hud=NS(_local_target_key=lambda:target,_local_transport=transport,smtc=smtc,cfg={},_show_temp_cube_status=Mock())
        self.assertTrue(ns['_submit_local'](hud,'volume_delta',5))
        transport.submit.assert_called_once_with(target,'volume_delta',worker,smtc,target,'volume_delta',5,replace_pending=False,delta_index=3)
        transport.submit.reset_mock()
        smtc.get_available_sessions.return_value=[{'app_id':'myplayer.exe'}]*2
        self.assertFalse(ns['_submit_local'](hud,'volume_delta',5));transport.submit.assert_not_called()
