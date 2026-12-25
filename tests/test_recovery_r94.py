"""R9.4 registration safety and ticket lifecycle, including real HKCU on Windows."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock

from browser_bridge import Mailbox, NativeGrantPublisher
from native_registration import (ALLOWED_ORIGINS, BROWSERS, EXTENSION_ORIGIN, EXTENSION_ID, NativeRegistration,
                                 RegistrationError, WindowsRegistry, extension_id)
from native_pairing import registered_scope
from profile_scope import profile_scope

ROOT=Path(__file__).resolve().parents[1]
SCOPE='a'*32
EPOCH='12345678-1234-4234-8234-123456789abc'


class FakeRegistry:
    def __init__(self):
        self.slots=tuple((r,v,b) for r in ('user','machine') for v in (32,64) for b in BROWSERS)
        self.preferred=tuple(('user',32,b) for b in BROWSERS)
        self.data={}
        self.fail_on=None
    def read(self,slot):return self.data.get(slot)
    def create(self,slot,value):
        if slot==self.fail_on:raise OSError('test failure')
        if slot in self.data:raise AssertionError('overwrite')
        self.data[slot]=value
    def remove(self,slot,expected):
        if slot[0]=='user' and self.data.get(slot)==expected:self.data.pop(slot)


def fixture(path,registry,scope=SCOPE):
    host=path/'nathud-nmh.exe';host.write_bytes(b'fixture only')
    folder=path/'browser_extension';folder.mkdir()
    shutil.copyfile(ROOT/'browser_extension/manifest.json',folder/'manifest.json')
    return NativeRegistration(host,scope,registry)


class RegistrySafety(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.registry=FakeRegistry()
        self.reg=fixture(Path(self.tmp.name),self.registry)

    def test_stable_packaged_identity_and_idempotence(self):
        self.assertEqual(extension_id(self.reg.extension),EXTENSION_ID)
        self.assertEqual(self.reg.status(),'unconfigured')
        self.reg.enable()
        self.assertEqual(self.reg.status(),'ready')
        manifest=json.loads(self.reg.manifest.read_bytes())
        self.assertEqual(manifest['allowed_origins'],[EXTENSION_ORIGIN])
        self.assertEqual(manifest['path'],str(self.reg.host))
        self.assertEqual(registered_scope(self.reg.manifest),SCOPE)
        before=dict(self.registry.data)
        self.reg.enable()
        self.assertEqual(self.registry.data,before)
        self.reg.disable()
        self.assertEqual(self.registry.data,{})
        self.assertEqual(self.reg.status(),'unconfigured')

    def test_same_host_different_profile_not_replaced(self):
        self.reg.enable()
        other=NativeRegistration(self.reg.host,'b'*32,self.registry)
        before=dict(self.registry.data)
        self.assertEqual(other.status(),'conflict')
        with self.assertRaises(RegistrationError):other.enable()
        with self.assertRaises(RegistrationError):other.disable()
        self.assertEqual(self.registry.data,before)
        self.assertEqual(registered_scope(self.reg.manifest),SCOPE)

    def test_other_installation_and_machine_view_preserved(self):
        for slot in self.registry.slots:
            with self.subTest(slot=slot):
                self.registry.data={slot:str(self.reg.host.parent/'elsewhere.json')}
                self.assertEqual(self.reg.status(),'conflict')
                with self.assertRaises(RegistrationError):self.reg.enable()
                self.assertFalse(self.reg.manifest.exists())
                self.assertEqual(len(self.registry.data),1)

    def test_partial_failure_rolls_back_only_created_values(self):
        self.registry.fail_on=self.registry.preferred[1]
        with self.assertRaises(OSError):self.reg.enable()
        self.assertFalse(self.reg.manifest.exists())
        self.assertFalse(self.reg.scope_file.exists())
        self.assertEqual(self.registry.data,{})
        self.registry.fail_on=None
        self.reg.enable()
        self.assertEqual(self.reg.status(),'ready')

    def test_wrong_extension_and_missing_host_never_write(self):
        self.reg.extension.write_text('{"key":"abcd"}')
        self.assertEqual(self.reg.status(),'missing_files')
        with self.assertRaises(RegistrationError):self.reg.enable()
        self.assertFalse(self.registry.data)
        shutil.copyfile(ROOT/'browser_extension/manifest.json',self.reg.extension)
        self.reg.host.unlink()
        self.assertEqual(self.reg.status(),'missing_files')
        with self.assertRaises(RegistrationError):self.reg.enable()

    def test_disable_preserves_foreign_values(self):
        self.reg.enable()
        other=self.registry.preferred[1]
        self.registry.data[other]=str(self.reg.host.parent/'new.json')
        self.reg.disable()
        self.assertEqual(self.registry.data,{other:str(self.reg.host.parent/'new.json')})

    def test_existing_files_not_overwritten(self):
        self.reg.manifest.write_bytes(b'foreign')
        with self.assertRaises(RegistrationError):self.reg.enable()
        self.assertEqual(self.reg.manifest.read_bytes(),b'foreign')
        self.assertFalse(self.registry.data)


class TicketLifecycle(unittest.TestCase):
    def test_immediate_replenishment_and_origin_binding(self):
        time=[100.]
        m=Mailbox(clock=lambda:time[0]);published=[];revoked=[];allowed=[True]
        pub=NativeGrantPublisher(m,lambda:allowed[0],published.append,revoked.append,
                                 clock=lambda:time[0],origin=EXTENSION_ORIGIN)
        pub.tick()
        token=published[-1]
        self.assertIsNone(m.redeem_native_grant(token,'chrome-extension://'+'a'*32+'/',EPOCH))
        self.assertTrue(m.redeem_native_grant(token,EXTENSION_ORIGIN,EPOCH))
        pub.tick()
        self.assertEqual(len(published),2)
        self.assertNotEqual(token,published[-1])
        self.assertIsNotNone(m.redeem_native_grant(published[-1],EXTENSION_ORIGIN,EPOCH))
        pub.tick()
        self.assertEqual(len(published),3)
        allowed[0]=False;pub.tick(force=True)
        self.assertIsNone(m.native.active)
        self.assertIsNone(m.native.grant)
        self.assertEqual(revoked,[published[-1]])

    def test_publish_failure_backoff_preserves_active_native_session(self):
        t=[100.];m=Mailbox(clock=lambda:t[0])
        wrote=Mock(side_effect=[None,OSError('fixture'),None])
        pub=NativeGrantPublisher(m,lambda:True,wrote,lambda _:None,clock=lambda:t[0])
        pub.tick()
        token=m.redeem_native_grant(wrote.call_args.args[0],EXTENSION_ORIGIN,EPOCH)
        self.assertTrue(token)
        pub.tick()
        self.assertIsNone(m.native.grant)
        self.assertIsNotNone(m.native.active)
        pub.tick()
        self.assertEqual(wrote.call_count,2)
        t[0]+=2.;pub.tick()
        self.assertEqual(wrote.call_count,3)
        self.assertIsNotNone(m.native.grant)

    def test_native_disable_does_not_clear_manual_code(self):
        m=Mailbox()
        old=m.token
        m.issue_native_grant(EXTENSION_ORIGIN)
        m.revoke_native_pairing()
        self.assertEqual(m.token,old)
        self.assertTrue(m.authorize_exchange(old,EXTENSION_ORIGIN,EPOCH+':doc'))


class InteractiveProbe(unittest.TestCase):
    def test_pid_or_hidden_window_is_not_interactive_acceptance(self):
        from tools.check_interactive_windows import verdict
        w=dict(main_window=True,on_screen=True,visible=True,cloaked=False,minimized=False,rect=[0,0,420,48])
        self.assertEqual(verdict('WinSta0','Default',1,[w]),('PASS_VISIBLE_HWND',0))
        self.assertEqual(verdict('WinSta0','exebox',0,[w]),('BLOCKED',3))
        self.assertEqual(verdict('WinSta0','Default',0,[w]),('BLOCKED',3))
        for key in ('main_window','on_screen','visible'):
            self.assertEqual(verdict('WinSta0','Default',1,[dict(w,**{key:False})]),('FAIL_NOT_VISIBLE',4))
        self.assertEqual(verdict('WinSta0','Default',1,[dict(w,minimized=True)]),('FAIL_NOT_VISIBLE',4))
        self.assertEqual(verdict('WinSta0','Default',1,[dict(w,cloaked=True)]),('FAIL_NOT_VISIBLE',4))

    def test_disabled_native_cannot_race_a_new_grant(self):
        m=Mailbox();old=m.issue_native_grant(EXTENSION_ORIGIN)
        m.native_disabled=True;m.revoke_native_pairing()
        self.assertIsNone(m.issue_native_grant(EXTENSION_ORIGIN))
        self.assertIsNone(m.redeem_native_grant(old,EXTENSION_ORIGIN,EPOCH))

class MultiMonitorLyricsTests(unittest.TestCase):
    def test_toggle_lyrics_uses_hud_screen_not_only_primary(self):
        src=(Path(__file__).resolve().parents[1]/'nathud.pyw').read_text(encoding='utf-8')
        self.assertIn('QApplication.screenAt(self.geometry().center())',src)

class DynamicPortBridgeTests(unittest.TestCase):
    def test_ticket_pack_unpack_port_bounds(self):
        from native_pairing import pack_ticket,unpack_ticket,unpack_ticket_info
        grant='a'*43
        raw_default=pack_ticket(grant,now=1000)
        self.assertEqual(unpack_ticket(raw_default,now=1001),grant)
        self.assertEqual(unpack_ticket_info(raw_default,now=1001),(grant,51839))
        raw_dyn=pack_ticket(grant,now=1000,port=54321)
        self.assertEqual(unpack_ticket_info(raw_dyn,now=1001),(grant,54321))
        with self.assertRaises(ValueError):
            pack_ticket(grant,now=1000,port=80)
        bad_payload=json.dumps({'version':1,'token':grant,'expires':1030,'port':70000})
        self.assertEqual(unpack_ticket_info(bad_payload,now=1001),(None,None))

    def test_nmh_exchange_includes_dynamic_port_and_redeems_on_it(self):
        import http.client
        import io
        import struct
        import threading
        import browser_bridge
        from native_pairing import pack_ticket
        from native_registration import EXTENSION_ORIGIN
        from nathud_nmh import exchange
        box=Mailbox()
        srv=browser_bridge.LocalServer(('127.0.0.1',0),browser_bridge.Handler)
        srv.mailbox=box; srv.timeout=0.05
        port=srv.server_address[1]
        stop_flag=False
        def serve():
            while not stop_flag:
                srv.handle_request()
        t=threading.Thread(target=serve,daemon=True); t.start()
        try:
            grant=box.issue_native_grant(EXTENSION_ORIGIN)
            manifest={'name':'ua.od.nat.nathud','type':'stdio','allowed_origins':[EXTENSION_ORIGIN]}
            with tempfile.TemporaryDirectory() as tmp:
                mpath=Path(tmp)/'manifest.json'; mpath.write_text(json.dumps(manifest))
                req=json.dumps({'op':'pair','version':2,'epoch':EPOCH}).encode()
                out=io.BytesIO()
                ok=exchange(io.BytesIO(struct.pack('<I',len(req))+req),out,EXTENSION_ORIGIN,mpath,
                            read=lambda:pack_ticket(grant,port=port))
                self.assertTrue(ok)
                res=json.loads(out.getvalue()[4:])
                self.assertTrue(res['ok'])
                self.assertEqual(res['port'],port)
                self.assertNotEqual(res['token'],grant)
        finally:
            stop_flag=True; t.join(timeout=1.0); srv.server_close()

    def test_bridge_start_falls_back_when_default_port_occupied(self):
        import socket
        import time
        import browser_bridge
        sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        try:
            try:
                sock.bind(('127.0.0.1',browser_bridge.PORT))
                sock.listen(1)
            except OSError:
                sock.close()
                sock=None
            browser_bridge.stop()
            time.sleep(0.25)
            tok=browser_bridge.start(profile_scope=None,native_host=None)
            self.assertTrue(tok)
            bound=browser_bridge.get_port()
            self.assertGreaterEqual(bound,1024)
            self.assertNotEqual(bound,browser_bridge.PORT)
        finally:
            browser_bridge.stop()
            time.sleep(0.25)
            if sock is not None:
                sock.close()

    def test_mailbox_allowlists_browser_site_label(self):
        box=Mailbox()
        base=dict(session=EPOCH+':doc1',track='v1',title='T',playing=True,muted=False,volume=50,position=1.0,duration=60.0,actions=['play'])
        box.exchange({'state':{**base,'site':'youtube'}})
        self.assertEqual(box.snapshot().get('site'),'youtube')
        box.exchange({'state':{**base,'site':'ytm'}})
        self.assertEqual(box.snapshot().get('site'),'ytm')
        box.exchange({'state':{**base,'site':'evil<script>'}})
        self.assertIsNone(box.snapshot().get('site'))

class LyricsCollectionAndElideTests(unittest.TestCase):
    def test_allowed_origins_defaults_to_extension_origin(self):
        self.assertEqual(ALLOWED_ORIGINS, [EXTENSION_ORIGIN])
        nmh_src = (ROOT / 'nathud_nmh.py').read_text(encoding='utf-8')
        self.assertIn("'--register-installed'", nmh_src)
        iss_src = (ROOT / 'installer' / 'NatHUD.iss').read_text(encoding='utf-8')
        self.assertIn('--register-installed', iss_src)

    def test_collect_lyrics_clears_loading_key_and_marks_changed_on_miss(self):
        import ast
        import time
        from collections import OrderedDict
        src=(ROOT/'nathud.pyw').read_text(encoding='utf-8')
        tree=ast.parse(src)
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        collect_fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_collect_lyrics')
        ns={'parse_lrc_lines':lambda x:[],'time':time}
        exec(compile(ast.Module(body=[collect_fn],type_ignores=[]),'collect_test','exec'),ns)
        key=('title','artist',120)
        obj=type('Obj',(),{
            '_lyrics_job':type('J',(),{'take':lambda s:(key,None)})(),
            '_lyrics_loading_key':key,
            '_lyrics_result_changed':False,
            '_lyrics_cache':OrderedDict(),
            '_lyrics_retry':OrderedDict(),
        })()
        ns['_collect_lyrics'](obj)
        self.assertIsNone(obj._lyrics_loading_key)
        self.assertTrue(obj._lyrics_result_changed)
        self.assertIn(key,obj._lyrics_retry)

    def test_state_view_collects_lyrics_in_local_tick(self):
        src=(ROOT/'hud_state_view.py').read_text(encoding='utf-8')
        self.assertIn('self._collect_lyrics()',src)
        self.assertIn('_lyrics_result_changed',src)

@unittest.skipUnless(os.name=='nt','real Windows isolated HKCU registry required')
class WindowsRegistryIntegration(unittest.TestCase):
    def test_real_registry_isolated_namespace(self):
        import uuid
        import winreg
        prefix='Software\\NatHUD_R94_Test_'+uuid.uuid4().hex
        class Isolated(WindowsRegistry):
            def __init__(self):
                super().__init__()
                self.slots=tuple(s for s in self.slots if s[0]=='user')
            def _args(self,slot):
                root,_,view=super()._args(slot)
                return root,prefix+'_'+str(BROWSERS.index(slot[2])),view
        registry=Isolated()
        try:
            with tempfile.TemporaryDirectory() as temp:
                reg=fixture(Path(temp),registry)
                reg.enable()
                self.assertEqual(reg.status(),'ready')
                self.assertTrue(all(registry.read(key) for key in registry.preferred))
                reg.disable()
                self.assertEqual(reg.status(),'unconfigured')
        finally:
            for slot in registry.slots:
                root,key,view=registry._args(slot)
                try:winreg.DeleteKeyEx(root,key,view,0)
                except FileNotFoundError:pass


if __name__=='__main__':unittest.main()
