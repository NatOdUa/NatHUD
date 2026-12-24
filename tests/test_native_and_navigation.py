import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import ast, time, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock
from feishin_remote import remote_native_volume
from local_transport import probe_mpv_navigation
from remote_bot_runtime import PlaybackReceipt

class MPV:
    def __init__(self):
        self.pipe='p';self.path='a';self.volume=45;self.pos=1;self.ids=[10,20,30];self.paths=['z','a','b'];self.calls=[];self.apply=True;self.reply={'error':'success'}
    def _pipe(self):return self.pipe
    def get(self,key,pipe_path=None):
        assert pipe_path=='p'
        if key=='playlist':return [{'id':i,'playing':j==self.pos} for j,i in enumerate(self.ids)]
        return {'path':self.path,'volume':self.volume,'playlist-pos':self.pos}.get(key)
    def send(self,cmd,pipe_path=None):
        self.calls.append(cmd)
        if self.apply:
            self.pos+=1 if cmd[0]=='playlist-next' else -1;self.path=self.paths[self.pos]
        return self.reply

class Native(unittest.TestCase):
    def setUp(self):self.m=MPV();self.s=NS(connect=AsyncMock(return_value={'volume':45}),send=AsyncMock(),close=AsyncMock());self.valid=True
    def call(self,value=66):return remote_native_volume(lambda:self.valid,self.m,('p','a'),4333,'','',value,session_factory=lambda *x:self.s,settle=.08)
    def test_real_readback(self):
        async def send(*args):self.m.volume=66;return 'sent'
        self.s.send.side_effect=send;self.assertEqual(self.call(),('acknowledged',66));self.s.send.assert_awaited_once_with('volume',66);self.s.close.assert_awaited_once()
    def test_echo_only(self):
        self.s.send.return_value='sent';self.assertEqual(self.call()[0],'unconfirmed')
    def test_wrong_track_after_connect(self):
        async def connect():self.m.path='b';return {'volume':45}
        self.s.connect.side_effect=connect;self.assertEqual(self.call()[0],'rejected');self.s.send.assert_not_awaited()
    def test_wrong_track_after_send(self):
        async def send(*args):self.m.path='b';self.m.volume=66;return 'sent'
        self.s.send.side_effect=send;self.assertEqual(self.call()[0],'unconfirmed')
    def test_invalid_and_noop(self):
        self.assertEqual(self.call(True)[0],'rejected');self.assertEqual(self.call(45)[0],'unconfirmed');self.s.send.assert_not_awaited()
    def test_lease_cancel(self):
        async def send(*args):self.valid=False;self.m.volume=66;return 'sent'
        self.s.send.side_effect=send;self.assertEqual(self.call()[0],'unconfirmed')
    def test_no_retry_on_exception(self):
        self.s.send.side_effect=OSError();self.assertEqual(self.call()[0],'unconfirmed');self.s.send.assert_awaited_once();self.s.close.assert_awaited_once()
    def test_dispatch_native_opt_in(self):
        tree=ast.parse((Path(__file__).resolve().parent.parent / 'nathud.pyw').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow');method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_remote_bot_dispatch')
        import os
        auto_volume=Mock()
        ns={'time':time,'os':os,'_remote_auto_volume_background':auto_volume};exec(compile(ast.Module(body=[method],type_ignores=[]),'dispatch','exec'),ns)
        snap=NS(binding=('a','b','c'),capabilities={'set_volume'});transport=Mock();receipt=PlaybackReceipt('r','l',snap.binding,time.monotonic()+4,lambda:True)
        self.m.for_stamp=lambda stamp:self.m
        gui=NS(_remote_bot_snapshot=lambda:snap,remote_mgr=NS(is_remote_active=False),_local_target_key=lambda:('mpv','p','a',(42,1)),cfg={'feishin_native_volume':True},_local_transport=transport,mpv=self.m)
        self.assertEqual(ns['_remote_bot_dispatch'](gui,'set_volume',{'percent':66},snap,receipt),'deferred');self.assertIs(transport.submit.call_args.args[3],auto_volume)

class Navigation(unittest.TestCase):
    def setUp(self):self.m=MPV();self.valid=True
    def call(self,d='next'):return probe_mpv_navigation(lambda:self.valid,self.m,('p','a'),d,settle=.08)
    def test_next(self):self.assertEqual(self.call(),('acknowledged',{'entry_id':30,'position':2,'path':'b'}));self.assertEqual(len(self.m.calls),1)
    def test_previous(self):self.assertEqual(self.call('prev')[1]['entry_id'],10)
    def test_duplicate_path_different_entry(self):self.m.paths[2]='a';self.assertEqual(self.call()[1]['entry_id'],30)
    def test_no_effect(self):self.m.apply=False;self.assertEqual(self.call()[0],'unconfirmed');self.assertEqual(len(self.m.calls),1)
    def test_error_ack(self):self.m.reply={};self.assertEqual(self.call()[0],'unconfirmed')
    def test_one_entry(self):self.m.ids=[20];self.m.pos=0;self.assertEqual(self.call()[0],'rejected');self.assertFalse(self.m.calls)
    def test_wrong_track(self):self.m.path='other';self.assertEqual(self.call()[0],'rejected');self.assertFalse(self.m.calls)
    def test_wrong_entry(self):self.m.ids=[10,20,20];self.assertEqual(self.call()[0],'rejected');self.assertFalse(self.m.calls)
    def test_source_changed(self):
        send=self.m.send
        def changed(*args,**kw):r=send(*args,**kw);self.m.pipe='q';return r
        self.m.send=changed;self.assertEqual(self.call()[0],'unconfirmed')
    def test_mutated_queue(self):
        send=self.m.send
        def changed(*args,**kw):r=send(*args,**kw);self.m.ids[2]=40;return r
        self.m.send=changed;self.assertEqual(self.call()[0],'unconfirmed')
    def test_end_no_wrap(self):self.m.pos=2;self.m.path='a';self.assertEqual(self.call()[0],'unsupported');self.assertFalse(self.m.calls)
