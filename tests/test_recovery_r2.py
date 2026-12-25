"""R2 regression suite: portable contracts and real file/thread/HTTP boundaries."""
import ast
import io
import json
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock
from recovery_persistence import ConfigWriter
from local_transport import SerialTransport
from config_support import migrate_config
from music_support import read_json_object
from native_pairing import pack_ticket,unpack_ticket,HOST_NAME,allowed_origin
from nathud_nmh import exchange

ROOT=Path(__file__).resolve().parents[1]

class Persistence(unittest.TestCase):
    def test_burst_and_copy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json';w=ConfigWriter(path,delay=.2)
            v={'n':0,'nested':{'x':1}}
            for i in range(100):v['n']=i;w.submit(v)
            v['nested']['x']=99
            self.assertTrue(w.close());self.assertEqual(read_json_object(path),{'n':99,'nested':{'x':1}})
            self.assertFalse(w.submit(v));self.assertEqual(list(Path(d).glob('*.tmp')),[])
    def test_slow_write_does_not_block_submit_or_reorder(self):
        started=threading.Event();release=threading.Event();written=[]
        def write(path,data):started.set();release.wait(2);written.append(data['n'])
        w=ConfigWriter('unused',delay=0,writer=write);w.submit({'n':1});self.assertTrue(started.wait(1))
        t=time.monotonic();w.submit({'n':2});w.submit({'n':3});self.assertLess(time.monotonic()-t,.1)
        release.set();self.assertTrue(w.close());self.assertEqual(written,[1,3])
    def test_failed_write_not_success(self):
        w=ConfigWriter('unused',writer=Mock(side_effect=OSError('secret fixture')));w.submit({'n':1});self.assertFalse(w.close())
    def test_normalization_persisted_even_if_version_matches(self):
        raw={'config_version':2,'w':'broken','network_devices':[3,{'id':'a'}],'custom_note':'preserve'}
        normalized,changed=migrate_config(raw,{'w':340,'network_devices':[]})
        self.assertTrue(changed);self.assertEqual(normalized['w'],340);self.assertEqual(normalized['network_devices'],[{'id':'a'}]);self.assertEqual(normalized['custom_note'],'preserve')

class Coalescing(unittest.TestCase):
    def test_replace_only_adjacent_opted_in_absolute(self):
        q=SerialTransport(8);q.select('target');started=threading.Event();release=threading.Event();ran=[]
        def block(ok):started.set();release.wait(2);return 'acknowledged','block'
        def work(ok,v):ran.append(v);return 'acknowledged',v
        try:
            q.submit('target','block',block);self.assertTrue(started.wait(1))
            for v in range(100):self.assertTrue(q.submit('target','volume',work,v,replace_pending=True))
            q.submit('target','mute',work,'mute')
            q.submit('target','volume',work,'remote') # ordinary receipt cannot be replaced
            q.submit('target','volume',work,3,replace_pending=True)
            q.submit('target','volume',work,4,replace_pending=True)
            release.set();deadline=time.monotonic()+2
            while len(ran)<4 and time.monotonic()<deadline:time.sleep(.005)
            self.assertEqual(ran,[99,'mute','remote',4])
        finally:release.set();q.close();q.thread.join(1)
    def test_relative_commands_not_collapsed(self):
        q=SerialTransport();q.select('target');start=threading.Event();release=threading.Event();ran=[]
        try:
            q.submit('target','block',lambda valid:(start.set(),release.wait(2),('acknowledged',None))[-1]);self.assertTrue(start.wait(1))
            for v in range(3):q.submit('target','volume_delta',lambda valid,x:(ran.append(x),('acknowledged',x))[-1],v,replace_pending=True)
            release.set();deadline=time.monotonic()+1
            while len(ran)<3 and time.monotonic()<deadline:time.sleep(.005)
            self.assertEqual(ran,[0,1,2])
        finally:release.set();q.close();q.thread.join(1)

class NativeHost(unittest.TestCase):
    origin='chrome-extension://'+'a'*32+'/'
    token='A'*43
    session_token='B'*43
    epoch='12345678-1234-4234-8234-123456789abc'
    def request(self,op='pair'):return {'op':op,'version':2,'epoch':self.epoch}
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.manifest=Path(self.tmp.name)/'host.json'
        self.manifest.write_text(json.dumps({'name':HOST_NAME,'type':'stdio','allowed_origins':[self.origin]}))
    def send(self,body,origin=None,raw=None,read=None):
        data=json.dumps(body).encode();inp=io.BytesIO(raw if raw is not None else struct.pack('<I',len(data))+data);out=io.BytesIO()
        ok=exchange(inp,out,origin or self.origin,self.manifest,read or (lambda:pack_ticket(self.token)),redeem=lambda grant,origin,epoch:self.session_token)
        size=struct.unpack('<I',out.getvalue()[:4])[0];self.assertEqual(size,len(out.getvalue()[4:]));return ok,json.loads(out.getvalue()[4:])
    def test_valid_origin_and_ticket(self):self.assertEqual(self.send(self.request()),(True,{'ok':True,'token':self.session_token}))
    def test_wrong_origin_and_operation_never_reads_credential(self):
        read=Mock();self.assertFalse(self.send(self.request(),'chrome-extension://'+'b'*32+'/',read=read)[0]);self.assertFalse(self.send(self.request('execute'),read=read)[0]);read.assert_not_called()
    def test_truncated_and_oversized_frames(self):
        read=Mock();self.assertFalse(self.send({},raw=b'\x01',read=read)[0]);self.assertFalse(self.send({},raw=struct.pack('<I',99999),read=read)[0]);read.assert_not_called()
    def test_expired_or_wrong_ticket_no_token(self):
        for raw in (pack_ticket(self.token,now=0),json.dumps({'version':1,'token':'secret','expires':int(time.time()+10)}),'[]'):
            self.assertEqual(self.send(self.request(),read=lambda:raw),(False,{'ok':False,'error':'bridge_not_ready'}))
    def test_manifest_wildcard_forbidden(self):
        self.manifest.write_text(json.dumps({'name':HOST_NAME,'type':'stdio','allowed_origins':['chrome-extension://*/',self.origin]}));self.assertFalse(allowed_origin(self.origin,self.manifest))
    def test_ticket_ttl_future_and_boundary(self):
        t=pack_ticket(self.token,100);self.assertEqual(unpack_ticket(t,144),self.token);self.assertIsNone(unpack_ticket(t,145));self.assertIsNone(unpack_ticket(t,10))

class ProductionWiring(unittest.TestCase):
    def test_entrypoint_uses_profile_lock_and_writer(self):
        code=(ROOT/'nathud.pyw').read_text();self.assertIn("QLockFile(os.path.realpath(CONFIG_PATH) + '.lock')",code);self.assertIn('_config_writer = ConfigWriter(CONFIG_PATH)',code)
    def test_render_reentry_and_shutdown_guard(self):
        from types import SimpleNamespace
        code=ast.parse((ROOT/'nathud.pyw').read_text());fn=next(n for n in ast.walk(code) if isinstance(n,ast.FunctionDef) and n.name=='_sync_state');ns={'time':time,'safe_failure':Mock(),'logger':Mock()};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<test>','exec'),ns)
        obj=SimpleNamespace();calls=[]
        def render():calls.append(1);ns['_sync_state'](obj)
        obj._render_state_tick=render;ns['_sync_state'](obj);self.assertEqual(calls,[1]);self.assertFalse(obj._render_in_progress)
        obj._shutdown_started=True;ns['_sync_state'](obj);self.assertEqual(calls,[1])


class AdditionalRecovery(unittest.TestCase):
    def test_invalid_profile_preserves_original(self):
        from recovery_persistence import quarantine_invalid_profile
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'profile.json';raw=b'{"w":NaN}';path.write_bytes(raw)
            backup=quarantine_invalid_profile(path)
            self.assertFalse(path.exists());self.assertEqual(backup.read_bytes(),raw)
            path.write_text('{"w":340}');self.assertIsNone(quarantine_invalid_profile(path))
    def test_stale_smtc_state_is_not_command_target(self):
        from smtc_controller import SmtcController
        c=SmtcController();c._running=True;c._last_state_at=c._sessions_at=time.monotonic()-6
        c.current_session=Mock();c.loop=Mock();c.state.update(has_session=True,app_id='app',title='track')
        c.available_sessions=[{'app_id':'app','session':c.current_session}]
        self.assertFalse(c.get_state()['has_session']);self.assertEqual(c.get_available_sessions(),[])
        self.assertFalse(c.seek(40));c.next_track();c.loop.is_running.assert_not_called()
        c.select_session('app');self.assertIsNone(c.current_session);self.assertFalse(c.get_state()['has_session'])
    def test_stop_smtc_clears_old_source(self):
        from smtc_controller import SmtcController
        c=SmtcController();c._running=True;c._last_state_at=c._sessions_at=time.monotonic()
        c.state.update(has_session=True,app_id='app');c.available_sessions=[{'app_id':'app'}]
        self.assertTrue(c.get_state()['has_session']);self.assertEqual(len(c.get_available_sessions()),1)
        c.stop();self.assertFalse(c.get_state()['has_session']);self.assertEqual(c.get_available_sessions(),[])
    def test_render_skip_unchanged(self):
        from recovery_state import write_if_changed
        widget=Mock();widget.text.return_value='same';write_if_changed(widget,'text','setText','same');widget.setText.assert_not_called()
        write_if_changed(widget,'text','setText','other');widget.setText.assert_called_once_with('other')

if __name__=='__main__':unittest.main()
