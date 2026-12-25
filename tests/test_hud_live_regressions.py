"""Focused regressions from real-user feedback. No claim of live Windows acceptance."""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import ast, asyncio, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, AsyncMock
from local_transport import mpv_operation
from feishin_remote import native_song_matches, native_volume, load_remote_credentials, save_remote_credentials, clear_remote_credentials
from browser_bridge import Mailbox
from test_ux4_transport import FakeMPV

SOURCE=(Path(__file__).resolve().parent.parent / 'nathud.pyw')
TREE=ast.parse(SOURCE.read_text(encoding='utf-8'))
def methods(cls,*names,namespace=None):
    src=SOURCE.with_name({"MpvClient":"mpv_client.py","SmtcController":"smtc_controller.py"}.get(cls,SOURCE.name))
    tree=ast.parse(src.read_text(encoding="utf-8"))
    c=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    nodes=[n for n in c.body if isinstance(n,ast.FunctionDef) and n.name in names]
    ns=dict(namespace or {});exec(compile(ast.Module(body=nodes,type_ignores=[]),str(SOURCE),'exec'),ns)
    return {n.name:ns[n.name] for n in nodes}

def timer():
    t=Mock();t.isActive.return_value=False;return t

class HudLive(unittest.TestCase):
    def test_ipc_poll_and_commands_share_one_transaction_lock(self):
        active=0;peak=0;mutex=threading.Lock();barrier=threading.Barrier(5)
        def transaction(*args,**kwargs):
            nonlocal active,peak
            with mutex:active+=1;peak=max(active,peak)
            time.sleep(.008)
            with mutex:active-=1
            return {'error':'success'}
        send=methods('MpvClient','send',namespace={'time':time})['send']
        m=NS(_ipc_lock=threading.RLock(),_send_locked=transaction)
        def run():barrier.wait();[send(m,['get_property','path']) for _ in range(3)]
        threads=[threading.Thread(target=run) for _ in range(5)]
        for t in threads:t.start()
        for t in threads:t.join(2);self.assertFalse(t.is_alive())
        self.assertEqual(peak,1)
    def test_mpv_seek_requires_actual_readback(self):
        m=FakeMPV();m.send=Mock(return_value={'error':'success'})
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'seek',70)[0],'unconfirmed')
        m=FakeMPV();self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'seek',70),('acknowledged',70))
    def test_seek_rejects_track_switch_between_validation_and_write(self):
        m=FakeMPV();original=m.get;calls=0
        def get(prop,pipe_path=None):
            nonlocal calls
            if prop=='path':
                calls+=1
                if calls>1:return 'other'
            return original(prop,pipe_path=pipe_path)
        m.get=get
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'seek',70)[0],'rejected');self.assertEqual(m.calls,[])
    def test_resize_coalesces_and_restores_glow(self):
        ns={'QTimer':NS(singleShot=lambda n,fn:fn())};d=methods('NatHUDWindow','_begin_live_resize','_flush_live_resize','_finish_live_resize',namespace=ns)
        effect=Mock();effect.isEnabled.return_value=True
        obj=NS(_live_resize=False,_live_resize_dirty=False,glow_effect=effect,_persist_timer=timer(),_live_resize_timer=timer(),_apply_window_geometry=Mock(),_sync_state=Mock())
        d['_begin_live_resize'](obj);d['_begin_live_resize'](obj);effect.setEnabled.assert_called_once_with(False)
        for _ in range(50):obj._live_resize_dirty=True
        d['_flush_live_resize'](obj);d['_flush_live_resize'](obj);self.assertEqual(obj._apply_window_geometry.call_count,1)
        d['_finish_live_resize'](obj);self.assertFalse(obj._live_resize);self.assertEqual(obj._apply_window_geometry.call_count,2);effect.setEnabled.assert_called_with(True);obj._sync_state.assert_called_once()
    def test_seek_drag_routes_only_original_source(self):
        d=methods('NatHUDWindow','_begin_seek_drag','_finish_seek_drag');scope=Mock(return_value=('mpv','pipe','track'))
        obj=NS(_seek_drag_scope=scope,_apply_seek=Mock(),_show_temp_cube_status=Mock())
        slider=NS(value=lambda:55);d['_begin_seek_drag'](obj);d['_finish_seek_drag'](obj,slider);obj._apply_seek.assert_called_once_with(55)
        d['_begin_seek_drag'](obj);scope.return_value=('mpv','pipe','other');d['_finish_seek_drag'](obj,slider);self.assertEqual(obj._apply_seek.call_count,1)
    def test_smtc_seek_survives_recreated_wrapper_but_not_source_change(self):
        from smtc_controller import SmtcController
        from unittest.mock import patch
        tasks=[]
        first=NS(try_change_playback_position_async=AsyncMock(return_value=True))
        second=NS(try_change_playback_position_async=AsyncMock(return_value=True),
                  try_get_media_properties_async=AsyncMock(return_value=NS(title='Video',artist='',album_title='')))
        obj=SmtcController();obj._running=True;obj._sessions_at=obj._last_state_at=time.monotonic()
        obj.state.update(app_id='Chrome',has_session=True,title='Video',artist='',album='',can_seek=True)
        obj.selected_app_id='Chrome';obj.loop=NS(is_running=lambda:True);obj.available_sessions=[{'app_id':'Chrome','session':first}]
        with patch('smtc_local.asyncio.run_coroutine_threadsafe',side_effect=lambda c,l:tasks.append(c)):
            self.assertTrue(obj.seek(42));obj.available_sessions=[{'app_id':'Chrome','session':second}]
            asyncio.run(tasks.pop());second.try_change_playback_position_async.assert_awaited_once_with(420000000);first.try_change_playback_position_async.assert_not_awaited()
            self.assertTrue(obj.seek(50));obj.state['title']='Other video';asyncio.run(tasks.pop());self.assertEqual(second.try_change_playback_position_async.await_count,1)
    def test_networkdev_migration_native_volume_and_explicit_override(self):
        node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='load_config')
        cfg={'feishin_native_volume':False};ns={'DEFAULT_CONFIG':{},'CONFIG_PATH':'fake','os':NS(path=NS(exists=lambda p:True)),'read_json_object':lambda p:cfg,'normalize_config':lambda c,d:c,'_dev_profile_generation':lambda:8}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(SOURCE),'exec'),ns)
        self.assertTrue(ns['load_config']()['feishin_native_volume']);cfg['native_volume_hotfix_v1']=True;self.assertFalse(ns['load_config']()['feishin_native_volume']);cfg.pop('native_volume_hotfix_v1');ns['_dev_profile_generation']=lambda:0;self.assertFalse(ns['load_config']()['feishin_native_volume'])
    def test_browser_local_seek_readback(self):
        from test_browser_readback import state
        m=Mailbox();s=state();m.exchange({'state':s});self.assertTrue(m.submit('id',1,'seek',{'seconds':55},s['session'],time.monotonic()+3,s['track']));c=m.exchange({'state':s});self.assertGreater(c['ttl_ms'],0)
        m.exchange({'state':s,'ack':{'id':'id','status':'acknowledged','readback':2}});self.assertEqual(m.take_result('id'),'unconfirmed')
        self.assertTrue(m.submit('id2',1,'seek',{'seconds':55},s['session'],time.monotonic()+3,s['track']));m.exchange({'state':s});s['position']=55;m.exchange({'state':s,'ack':{'id':'id2','status':'acknowledged','readback':2}});self.assertEqual(m.take_result('id2'),'acknowledged')

class NativeVolume(unittest.IsolatedAsyncioTestCase):
    async def test_native_volume_tracks_exact_feishin_song(self):
        state={'song':{'name':'Track'},'volume':40};sess=NS(connect=AsyncMock(return_value=state),send=AsyncMock(),close=AsyncMock())
        self.assertEqual(await native_volume(sess,lambda:True,'volume_delta',5,state_guard=lambda s:native_song_matches(s,{'title':'Track'},'')),('sent',45));sess.send.assert_awaited_once_with('volume',45)
        sess.send.reset_mock();self.assertEqual((await native_volume(sess,lambda:True,'volume_delta',5,state_guard=lambda s:native_song_matches(s,{'title':'Other'},'')))[0],'rejected');sess.send.assert_not_awaited()
    @unittest.skipUnless(__import__("os").name=="nt", "requires real Windows Credential Manager")
    def test_remote_credentials_wincred_and_env_override(self):
        import os
        tgt = 'NatHUD/UnitTestFeishinCred'
        clear_remote_credentials(tgt)
        try:
            save_remote_credentials('u_test', 'pw_test_123', target=tgt)
            u, p, src = load_remote_credentials(tgt)
            if not (os.environ.get('NATHUD_FEISHIN_REMOTE_USER') or os.environ.get('NATHUD_FEISHIN_REMOTE_PASSWORD')):
                self.assertEqual((u, p, src), ('u_test', 'pw_test_123', 'wincred'))
            old_u, old_p = os.environ.get('NATHUD_FEISHIN_REMOTE_USER'), os.environ.get('NATHUD_FEISHIN_REMOTE_PASSWORD')
            try:
                os.environ['NATHUD_FEISHIN_REMOTE_USER'] = 'env_u'
                os.environ['NATHUD_FEISHIN_REMOTE_PASSWORD'] = 'env_p'
                self.assertEqual(load_remote_credentials(tgt), ('env_u', 'env_p', 'env'))
            finally:
                if old_u is None: os.environ.pop('NATHUD_FEISHIN_REMOTE_USER', None)
                else: os.environ['NATHUD_FEISHIN_REMOTE_USER'] = old_u
                if old_p is None: os.environ.pop('NATHUD_FEISHIN_REMOTE_PASSWORD', None)
                else: os.environ['NATHUD_FEISHIN_REMOTE_PASSWORD'] = old_p
            with self.assertRaises(ValueError):
                save_remote_credentials('bad:user', 'ok', target=tgt)
        finally:
            clear_remote_credentials(tgt)
    def test_universal_defaults_require_browser_mixer_opt_in_and_disable_feishin_autolaunch(self):
        import ast as _ast
        assign=next(n for n in TREE.body if isinstance(n,_ast.Assign) and any(isinstance(t,_ast.Name) and t.id=='DEFAULT_CONFIG' for t in n.targets))
        src_seg=_ast.get_source_segment(SOURCE.read_text(encoding='utf-8'),assign)
        ns={'_is_dev_build':lambda:False,'DEFAULT_BINDINGS':{}}
        exec(src_seg,ns)
        cfg=ns['DEFAULT_CONFIG']
        self.assertFalse(cfg['auto_launch_feishin'])
        self.assertTrue(cfg['browser_bridge_enabled'])
        self.assertFalse(cfg['browser_mixer_fallback'])
        self.assertTrue(cfg['feishin_native_volume'])
        self.assertEqual(cfg['config_version'],2)
    def test_load_config_non_destructive_with_atomic_write(self):
        import json,os,tempfile
        from config_support import migrate_config
        from music_support import atomic_json_write
        node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='load_config')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'config.json'
            p.write_text(json.dumps({'w':420,'h':48,'theme':'dracula','custom_key':'keep'}),encoding='utf-8')
            defaults={'config_version':2,'w':340,'h':95,'theme':'tokyo_night','new_option':True}
            ns={'DEFAULT_CONFIG':defaults,'CONFIG_PATH':str(p),'os':os,'read_json_object':lambda path:json.loads(Path(path).read_text(encoding='utf-8')),'migrate_config':migrate_config,'normalize_config':lambda c,d:c,'atomic_json_write':atomic_json_write,'_dev_profile_generation':lambda:0}
            exec(compile(ast.Module(body=[node],type_ignores=[]),str(SOURCE),'exec'),ns)
            loaded=ns['load_config']()
            self.assertEqual((loaded['w'],loaded['h']),(420,48))
            self.assertEqual(loaded['theme'],'dracula')
            self.assertIs(loaded['new_option'],True)
            self.assertEqual(loaded['custom_key'],'keep')
            saved=json.loads(p.read_text(encoding='utf-8'))
            self.assertEqual(saved['config_version'],2)
            self.assertEqual(saved['w'],420)
            self.assertIs(saved['new_option'],True)
    def test_volume_distinction_video_vs_browser_mixer(self):
        src=SOURCE.read_text(encoding='utf-8')+SOURCE.with_name('hud_state_view.py').read_text(encoding='utf-8')
        self.assertIn('Микшер браузера (Windows)',src)
        self.assertIn("'Видео (YouTube)'",src)
        self.assertIn('Громкость конкретного видео (YouTube)',src)
        self.assertIn('Громкость всего браузера (микшер Windows)',src)
