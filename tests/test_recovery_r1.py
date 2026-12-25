"""Recovery regressions: deterministic and real local socket protocol tests, not Windows E2E."""
import ast
import builtins
import json
import socket
import symtable
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

from recovery_state import BindingCache, PendingValue, slider_update
from navidrome_credentials import load_for_profile, disk_config, target_for
from mpv_support import BatchReplyReader, collect_batch_snapshot, PROPERTIES
from hud_ux import strip_budget, strip_extras
from music_support import NavidromeClient
from local_transport import mpv_operation
from tests.test_ux4_transport import FakeMPV

SOURCE=Path(__file__).resolve().parent.parent/'nathud.pyw'

class Cache(unittest.TestCase):
    def test_same_stamp_cache_expiry(self):
        t=[0];c=BindingCache(lambda:t[0]);resolver=Mock(return_value='owner')
        for _ in range(10):self.assertEqual(c.get('p',(3,1),resolver),'owner')
        self.assertEqual(resolver.call_count,1)
        t[0]=2;self.assertEqual(c.get('p',(3,1),resolver),'owner');self.assertEqual(resolver.call_count,2)
    def test_pid_reuse_and_pipe_change(self):
        c=BindingCache();r=Mock(side_effect=['a','b','c'])
        self.assertEqual(c.get('p',(3,1),r),'a')
        self.assertEqual(c.get('p',(3,2),r),'b')
        self.assertEqual(c.get('q',(3,2),r),'c')
    def test_none_is_cached_without_fake_owner(self):
        c=BindingCache();r=Mock(return_value=None)
        self.assertIsNone(c.get('p',(3,1),r));self.assertIsNone(c.get('p',(3,1),r));r.assert_called_once()
    def test_missing_stamp_no_scan(self):
        c=BindingCache();r=Mock();self.assertIsNone(c.get('p',None,r));r.assert_not_called()

class Preview(unittest.TestCase):
    def test_stale_read_cannot_clear_hold_even_near_target(self):
        p=PendingValue.create('a',70,10)
        self.assertEqual(p.display('a',69,10.1,9),(70,p))
        self.assertEqual(p.display('a',20,10.2,10.1),(70,p))
    def test_fresh_matching_read_releases(self):
        p=PendingValue.create('a',70,10)
        self.assertEqual(p.display('a',70,10.2,10.1),(70,None))
    def test_timeout_and_changed_source(self):
        p=PendingValue.create('a',70,10)
        self.assertEqual(p.display('b',20,10.1,10.1),(20,None))
        self.assertEqual(p.display('a',20,13,12),(20,None))
    def test_drag_no_setters(self):
        s=Mock();s.isSliderDown.return_value=True
        slider_update(s,180,50);s.setRange.assert_not_called();s.setValue.assert_not_called()
    def test_only_changed_setters(self):
        s=Mock();s.isSliderDown.return_value=False;s.minimum.return_value=0;s.maximum.return_value=180;s.value.return_value=50
        slider_update(s,180,50);s.setRange.assert_not_called();s.setValue.assert_not_called()
        slider_update(s,180,71);s.setValue.assert_called_once_with(71)

class Batch(unittest.TestCase):
    def test_correlated_partial_and_unsolicited(self):
        r=BatchReplyReader([1,2]);self.assertFalse(r.feed(b'{"event":"tick"}\n{"request_id":2,"error":"success","data":'))
        self.assertFalse(r.feed(b'42}\n{"request_id":99,"error":"success","data":10}\n'))
        self.assertTrue(r.feed(b'{"request_id":1,"error":"property unavailable"}\n'))
        self.assertEqual(r.replies,{2:42,1:None})
    def test_reject_bool_id_and_overflow(self):
        r=BatchReplyReader([1],limit=100)
        self.assertFalse(r.feed(b'{"request_id":true,"error":"success","data":42}\n'))
        with self.assertRaises(ValueError):r.feed(b'x'*100)
    def test_snapshot_identity_changes_rejected(self):
        vals=['a',0]+[None]*len(PROPERTIES)+['b',0]
        self.assertEqual(collect_batch_snapshot(lambda _:vals),{})
        self.assertEqual(collect_batch_snapshot(lambda _:None),{})
    def test_snapshot_and_playlist_proof(self):
        vals=['a',0]+[{'title':'Song'}]+[None]*(len(PROPERTIES)-1)+['a',0]
        r=collect_batch_snapshot(Mock(side_effect=[vals,['a',0,3,101,True,'a',0]]),navigation_identity=True)
        self.assertEqual(r['path'],'a');self.assertEqual(r['_playlist_entry_id'],101)
    def test_real_local_socket_fragmentation(self):
        # Real socket boundary; fixture peer is not the MPV executable.
        a,b=socket.socketpair();self.addCleanup(a.close);self.addCleanup(b.close)
        a.settimeout(1);b.settimeout(1)
        def peer():
            b.recv(4096)
            b.sendall(b'{"request_id":2,"error":"success","data":70}\n{"event":"playback-restart"}\n')
            b.sendall(b'{"request_id":1,"error":"success","data":"track"}\n')
        t=threading.Thread(target=peer);t.start();a.sendall(b'test\n');r=BatchReplyReader([1,2])
        while not r.feed(a.recv(7)):pass
        t.join(1);self.assertFalse(t.is_alive());self.assertEqual(r.replies,{1:'track',2:70})

class Credentials(unittest.TestCase):
    def sample(self):return dict(navidrome_url='https://music.example.test',navidrome_user='alice',navidrome_pass='fixture-password')
    def test_profile_and_server_scopes(self):
        a=target_for('one.json','https://a.test','alice')
        self.assertNotEqual(a,target_for('two.json','https://a.test','alice'))
        self.assertNotEqual(a,target_for('one.json','https://b.test','alice'))
        self.assertNotEqual(a,target_for('one.json','https://a.test','bob'))
        self.assertIsNone(target_for('one.json','https://a.test/?x=y','alice'))
    def test_migrate_verified_then_strip_disk(self):
        cfg=self.sample();store={}
        self.assertTrue(load_for_profile(cfg,'one.json',store.get,lambda t,u,p:store.__setitem__(t,p)))
        self.assertEqual(cfg['navidrome_pass'],'');self.assertTrue(NavidromeClient(cfg).configured)
        self.assertNotIn('fixture-password',json.dumps(disk_config(cfg)))
        self.assertFalse(load_for_profile(cfg,'one.json',store.get,lambda *a:None))
        self.assertEqual(cfg['_navidrome_runtime_password'],'fixture-password')
    def test_failure_does_not_erase_legacy_value(self):
        cfg=self.sample()
        with self.assertRaises(OSError):load_for_profile(cfg,'one.json',lambda _: '',lambda *a:None)
        self.assertEqual(cfg['navidrome_pass'],'fixture-password')
    def test_change_account_does_not_reuse_runtime_password(self):
        cfg=self.sample();store={}
        load_for_profile(cfg,'one.json',store.get,lambda t,u,p:store.__setitem__(t,p))
        cfg['navidrome_user']='bob';load_for_profile(cfg,'one.json',lambda t:store.get(t,''),lambda *a:None)
        self.assertFalse(NavidromeClient(cfg).configured)

class Layout(unittest.TestCase):
    def test_long_strip_uses_space(self):self.assertEqual(strip_extras(1000,48,{}),('vol','star','repeat','lyrics','speed','mute'))
    def test_minimum_strip_stays_usable(self):self.assertEqual(strip_extras(105,32,{}),())
    def test_flags_and_budget(self):
        for w in range(64,1001):
            b=strip_budget(w,48);e=strip_extras(w,48,{'btn_visible_star':False})
            self.assertNotIn('star',e)
            if e:self.assertGreaterEqual(b.seek_width(w)-sum((64 if k=='vol' else 36 if k=='speed' else b.side_w)+b.gap for k in e),100)

class ProductionPath(unittest.TestCase):
    def test_no_unbound_global_in_main_module(self):
        table=symtable.symtable(SOURCE.read_text(),str(SOURCE),'exec')
        known={s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}|set(dir(builtins))|{'__file__','__name__','__package__','__spec__','__doc__'}
        missing=[]
        def scan(t):
            for s in t.get_symbols():
                if s.is_global() and s.is_referenced() and s.get_name() not in known:missing.append((t.get_name(),s.get_name()))
            for child in t.get_children():scan(child)
        scan(table);self.assertEqual(missing,[])
    def test_real_snapshot_method_no_incompatible_cache(self):
        tree=ast.parse(SOURCE.with_name('mpv_client.py').read_text());fn=next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name=='read_snapshot')
        ns={'collect_batch_snapshot':collect_batch_snapshot};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(SOURCE),'exec'),ns)
        vals=['track',0]+[{'lyrics':'Words'}]+[None]*(len(PROPERTIES)-1)+['track',0]
        m=NS(_pipe=lambda:'p',pipe_server_stamp=lambda p:(42,1),get_many=lambda props,**kw:vals,feishin_smtc_binding=lambda p:'owner')
        for _ in range(3):self.assertEqual(ns['read_snapshot'](m)['_feishin_smtc_binding'],'owner')
    def test_mute_readback_rejects_changed_track(self):
        m=FakeMPV();original=m.send
        def send(*a,**k):
            reply=original(*a,**k);m.values['path']='different';return reply
        m.send=send
        self.assertEqual(mpv_operation(lambda:True,m,('p','track'),'mute')[0],'unconfirmed')
    def test_native_port_unavailable_no_expensive_scan(self):
        fn=next(x for x in ast.parse(SOURCE.read_text()).body if isinstance(x,ast.FunctionDef) and x.name=='_native_volume_background')
        ns={'socket':NS(create_connection=Mock(side_effect=ConnectionRefusedError()))};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(SOURCE),'exec'),ns)
        m=Mock();self.assertEqual(ns[fn.name](lambda:True,m,('p','track'),4333,'','','volume',50),('unavailable_before_write',None));m.get.assert_not_called();m.feishin_smtc_binding.assert_not_called()

class Lifecycle(unittest.TestCase):
    def test_closed_job_discards_late_result_and_rejects_new_job(self):
        from music_support import SingleFlight
        job=SingleFlight();release=threading.Event();done=threading.Event()
        def work():
            release.wait(2);done.set();return 'stale'
        self.assertTrue(job.submit('old',work));job.close();release.set()
        self.assertTrue(done.wait(2));self.assertIsNone(job.take());self.assertFalse(job.submit('new',lambda:1))
    def test_closed_snapshot_poller_invalidates_generation(self):
        from mpv_support import SnapshotPoller
        p=SnapshotPoller(lambda:{'path':'old'});p.snapshot={'path':'old'};p.updated_at=time.monotonic();p.close()
        self.assertEqual(p.tick(),{});self.assertFalse(p.job.submit(0,lambda:{}))

if __name__=='__main__':unittest.main()
