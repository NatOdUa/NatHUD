"""R4 transport, actual loopback HTTP, code boundaries and locale contracts."""
import ast
import base64
import builtins
import http.client
import importlib.util
import io
import json
import struct
import symtable
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock

from browser_bridge import Mailbox, LocalServer, Handler, decode_tab_artwork
from native_sessions import NativeSessions, SESSION_TTL
from native_pairing import HOST_NAME, pack_ticket
from nathud_nmh import exchange, redeem_grant
from artwork_support import generic_browser_artwork
from hud_accessibility import keyboard_slider_target, control_names
from ui_locale import translate_text, LANGUAGE_CODES, CORE, EN, dialog_translator
from ui_strings import I18N
ROOT=Path(__file__).resolve().parents[1]
ORIGIN='chrome-extension://'+'a'*32
OTHER='chrome-extension://'+'b'*32
EPOCH='12345678-1234-4234-8234-123456789abc'
EPOCH2='12345678-1234-4234-8234-123456789def'
JPEG=b'\xff\xd8\xfffakejpeg\xff\xd9'
def state(epoch=EPOCH,track='html:1:a:b'):
    return dict(session=epoch+':document',track=track,title='Title',playing=True,muted=False,
                volume=50,position=2,duration=100,actions=['play','next','set_volume'],
                protocol=2,seeking=False)

class NativeLifecycle(unittest.TestCase):
    def setUp(self):
        self.time=100.;self.m=Mailbox(clock=lambda:self.time)
        self.server=LocalServer(('127.0.0.1',0),Handler);self.server.mailbox=self.m
        self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join,2);self.addCleanup(self.server.shutdown)
    def post(self,endpoint,token,body,origin=ORIGIN):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=2)
        try:
            c.request('POST',endpoint,json.dumps(body),{'Origin':origin,'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    def pair(self,epoch=EPOCH):
        grant=self.m.issue_native_grant()
        token=redeem_grant(grant,ORIGIN+'/',epoch,port=self.port)
        self.assertIsNotNone(token);self.assertNotEqual(token,grant);self.assertNotEqual(token,self.m.token)
        return grant,token
    def test_host_exchange_real_http_one_shot(self):
        grant=self.m.issue_native_grant()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'manifest.json';path.write_text(json.dumps({'name':HOST_NAME,'type':'stdio','allowed_origins':[ORIGIN+'/']}))
            data=json.dumps({'op':'pair','version':2,'epoch':EPOCH}).encode()
            request=struct.pack('<I',len(data))+data
            def run():
                out=io.BytesIO();ok=exchange(io.BytesIO(request),out,ORIGIN+'/',path,read=lambda:pack_ticket(grant),redeem=lambda *a:redeem_grant(*a,port=self.port))
                return ok,json.loads(out.getvalue()[4:])
            ok,res=run();self.assertTrue(ok);token=res['token']
            self.assertNotEqual(token,grant);self.assertNotEqual(token,self.m.token)
            self.assertEqual(run(),(False,{'ok':False,'error':'bridge_not_ready'}))
            self.assertEqual(self.post('/exchange',token,{'state':state()})[0],200)
    def test_scope_origin_epoch_and_replay(self):
        grant,token=self.pair()
        self.assertEqual(self.post('/exchange',grant,{'state':state()})[0],403)
        self.assertEqual(self.post('/exchange',token,{'state':state(EPOCH2)})[0],403)
        self.assertEqual(self.post('/exchange',token,{'state':state()},OTHER)[0],403)
        self.assertEqual(self.post('/exchange',token,{'state':state()},ORIGIN+'.evil')[0],403)
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],200)
        self.assertEqual(self.post('/native/pair',grant,{'epoch':EPOCH2})[0],403)
        self.assertEqual(self.post('/disconnect',token,{'epoch':EPOCH2})[0],403)
        self.assertEqual(self.post('/disconnect',token,{'epoch':EPOCH})[0],200)
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],403);self.assertIsNone(self.m.snapshot())
    def test_new_pair_retires_prior_and_pending(self):
        _,token=self.pair();self.post('/exchange',token,{'state':state()})
        self.assertTrue(self.m.submit('next',1,'next',{},state()['session'],self.time+2))
        _,second=self.pair(EPOCH2);self.assertEqual(self.m.take_result('next'),'cancelled')
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],403)
        self.assertEqual(self.post('/exchange',second,{'state':state(EPOCH2)})[0],200)
    def test_grant_and_session_expiry(self):
        grant=self.m.issue_native_grant();self.time+=45
        self.assertEqual(self.post('/native/pair',grant,{'epoch':EPOCH})[0],403)
        _,token=self.pair();self.time+=SESSION_TTL
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],403)
    def test_manual_disconnect_rotates_code(self):
        token=self.m.token;self.assertEqual(self.post('/exchange',token,{'state':state()})[0],200)
        self.assertEqual(self.post('/disconnect',token,{'epoch':EPOCH})[0],200)
        self.assertNotEqual(self.m.token,token)
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],403)
        self.assertEqual(self.post('/exchange',self.m.token,{'state':state()})[0],200)
    def test_manual_explicit_fallback_supersedes_native(self):
        _,token=self.pair();master=self.m.token
        self.assertEqual(self.post('/exchange',master,{'state':state(EPOCH2)})[0],200)
        self.assertEqual(self.post('/exchange',token,{'state':state()})[0],403)

class Artwork(unittest.TestCase):
    def test_bounded_no_url_or_wrong_type(self):
        s=state();s['artwork']=base64.b64encode(JPEG).decode();self.assertEqual(decode_tab_artwork(s),JPEG)
        for data in ['https://example.test/art.jpg', '!!!!', 'a'*8196,base64.b64encode(b'PNG').decode()]:
            self.assertIsNone(decode_tab_artwork(dict(s,artwork=data)))
        self.assertIsNone(decode_tab_artwork(dict(s,protocol=1)))
        self.assertIsNone(decode_tab_artwork(dict(s,track='dQw4w9WgXcQ')))
    def test_track_scoped_and_no_stale_art(self):
        m=Mailbox();s=state();s['artwork']=base64.b64encode(JPEG).decode();m.exchange({'state':s})
        dev=NS(protocol='browser',stable_id='browser:paired-tab')
        snap=NS(target_id=dev.stable_id,connection_state='ready',is_stale=False,session_id=s['session']+'|'+s['track'],title=s['title'])
        self.assertEqual(generic_browser_artwork(snap,dev,m.snapshot())[1],JPEG)
        s['track']='html:2:c:d';s.pop('artwork');m.exchange({'state':s})
        self.assertIsNone(generic_browser_artwork(snap,dev,m.snapshot()))
        self.assertNotIn('artwork_bytes',m.snapshot())

class ModulesAndAccessibility(unittest.TestCase):
    def test_extracted_modules_have_no_unresolved_globals_or_main_import(self):
        for name in ('hud_layouts.py','hud_theme.py','hud_dialogs.py','hud_render.py','hud_accessibility.py','hud_settings.py'):
            src=(ROOT/name).read_text()
            tree=ast.parse(src)
            self.assertFalse(any(isinstance(n,ast.ImportFrom) and n.module=='nathud' for n in ast.walk(tree)))
            st=symtable.symtable(src,name,'exec')
            allowed={x.get_name() for x in st.get_symbols() if x.is_assigned() or x.is_imported() or x.is_namespace()}|set(dir(builtins))
            def scan(t):
                for sym in t.get_symbols():
                    if sym.is_global() and sym.is_referenced():self.assertIn(sym.get_name(),allowed,(name,t.get_name(),sym.get_name()))
                for child in t.get_children():scan(child)
            scan(st)
        self.assertLess(len((ROOT/'nathud.pyw').read_text().splitlines()),6000)
    def test_4_layouts_retained_and_controller_mixin(self):
        tree=ast.parse((ROOT/'hud_layouts.py').read_text());c=next(n for n in tree.body if isinstance(n,ast.ClassDef))
        self.assertTrue({'_build_ui','_build_card_page','_build_strip_page','_update_cube_responsive_layout'}<={n.name for n in c.body if isinstance(n,ast.FunctionDef)})
        main=ast.parse((ROOT/'nathud.pyw').read_text());hud=next(n for n in main.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        self.assertEqual({b.id for b in hud.bases},{'QWidget','HudLayouts','HudSettings','HudStateView'})
    def test_controls_include_all_layouts_and_icon_only_actions(self):
        names=control_names()
        for name in ('wide_cls_btn','card_cube_btn','cube_exp_btn','strip_vol_slider','min_btn','strip_play_btn'):
            self.assertIn(name,names)
        for label in names.values():
            for lang in LANGUAGE_CODES:self.assertTrue(translate_text(label,lang,I18N))
    def test_keyboard_slider_clamped_and_inverted(self):
        args=(50,0,100,1,10)
        for k,e in [('left',49),('up',51),('pageup',60),('pagedown',40),('home',0),('end',100)]:
            self.assertEqual(keyboard_slider_target(k,*args),e)
        self.assertEqual(keyboard_slider_target('left',*args,inverted=True),51)
        self.assertEqual(keyboard_slider_target('pageup',99,0,100,1,10),100)
        self.assertIsNone(keyboard_slider_target('escape',*args))
    def test_locale_dialogs_and_popup(self):
        for key in ('Пароль','Выбрать','Ошибка сопряжения','Переключить раскладку','Обложка альбома'):
            self.assertEqual(set(CORE[key]),set(LANGUAGE_CODES))
            self.assertEqual(dialog_translator(NS(current_lang='en'))(key),CORE[key]['en'])
        self.assertEqual(dialog_translator(NS(current_lang='de'))('Artist — title'),'Artist — title')
        locales=ROOT/'browser_extension'/'_locales'
        expected=set(json.loads((locales/'en'/'messages.json').read_text()))
        self.assertEqual(len(list(locales.glob('*/messages.json'))),12)
        for f in locales.glob('*/messages.json'):
            data=json.loads(f.read_text());self.assertEqual(set(data),expected)
            self.assertTrue(all(v.get('message') for v in data.values()))

class OptionalXml(unittest.TestCase):
    def test_missing_secure_parser_fails_closed(self):
        from network_media.discovery import NetworkDiscovery
        with patch.dict('sys.modules',{'defusedxml':None}):
            self.assertIsNone(NetworkDiscovery()._parse_upnp_xml('<xml/>','http://192.168.1.2/desc'))
    @unittest.skipUnless(importlib.util.find_spec('defusedxml'),'defusedxml not installed; live XML parser not tested')
    def test_real_secure_parser_positive_and_entity_rejection(self):
        from network_media.discovery import NetworkDiscovery
        d=NetworkDiscovery()
        xml='<root><device><deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType><friendlyName>Demo</friendlyName><UDN>uuid:abc</UDN></device></root>'
        with patch('network_media.discovery.get_mac_for_ip',return_value=None):
            self.assertIsNotNone(d._parse_upnp_xml(xml,'http://192.168.1.2/desc'))
            self.assertIsNone(d._parse_upnp_xml('<!DOCTYPE x [<!ENTITY y "unsafe">]><root>&y;</root>','http://192.168.1.2/desc'))

class RealQtViews(unittest.TestCase):
    def test_render_dialogs_and_scoped_keyboard_with_real_qt6(self):
        import os
        import sys
        import subprocess
        binding='PySide6' if os.environ.get('NATHUD_QT_BINDING')=='pyside6' else 'PyQt6'
        if importlib.util.find_spec(binding) is None:
            self.skipTest(binding+' not installed; requires real Qt6')
        result=subprocess.run([sys.executable,str(ROOT/'tools/check_r4_qt_views.py')],
                              cwd=ROOT,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),
                              capture_output=True,text=True,timeout=45)
        self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
        self.assertIn('R4_QT_VIEWS_OK',result.stdout)


if __name__=='__main__':unittest.main()
