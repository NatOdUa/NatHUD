"""Same-document Browser Next/Prev: never turn a click or a tab switch into ACK."""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import ast
from dataclasses import replace
import hashlib
import math
from pathlib import Path
import secrets
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import browser_bridge
from bridge_core import Snapshot
from nathud_remote_server import NatHUDServer
from remote_bot_runtime import RemoteRuntime, TransitionReceipt
from network_media.models import ConnectionState


def state(track='video-1',session='doc-1',*,protocol=2,seeking=False,actions=None):
    return dict(session=session,track=track,title='Example '+track,
        playing=True,muted=False,volume=55,position=2,duration=180,
        actions=actions or ['play','pause','next','prev','seek','set_volume'],
        protocol=protocol,seeking=seeking)


def gui_method(name):
    p=(Path(__file__).resolve().parent.parent / 'nathud.pyw')
    tree=ast.parse(p.read_text(encoding='utf-8'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==name)
    scope={'hashlib':hashlib,'time':time,'threading':threading,
           'browser_bridge':browser_bridge,'ConnectionState':ConnectionState,
           'finite':lambda v:type(v) in (int,float) and math.isfinite(v)}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(p),'exec'),scope)
    return scope[name]


class MailboxTransition(unittest.TestCase):
    def setUp(self):
        self.m=browser_bridge.Mailbox();self.m.exchange({'state':state('video-1')})
        self.valid=True
    def submit(self,action='next'):
        return self.m.submit_transition('nav','owner',action,'doc-1','video-1',
                                       time.monotonic()+2,lambda:self.valid)
    def poll(self):return self.m.exchange({'state':state('video-1')})
    def ack(self,track='video-2',*,status='acknowledged',readback=2,protocol=2,seeking=False,session='doc-1'):
        return self.m.exchange({'state':state(track,session,protocol=protocol,seeking=seeking),
            'ack':{'id':'nav','status':status,'readback':readback}})
    def test_success_exact_same_document_new_video(self):
        self.assertTrue(self.submit())
        self.assertEqual(self.poll()['action'],'next')
        self.ack()
        self.assertEqual(self.m.take_transition_result('nav'),('acknowledged','video-2'))
    def test_previous_supported(self):
        self.assertTrue(self.submit('prev'));self.assertEqual(self.poll()['action'],'prev')
        self.ack('video-0');self.assertEqual(self.m.take_transition_result('nav'),('acknowledged','video-0'))
    def test_click_without_track_change_is_not_success(self):
        self.assertTrue(self.submit());self.poll();self.ack('video-1')
        self.assertEqual(self.m.take_transition_result('nav')[0],'unconfirmed')
    def test_missing_readback_is_not_success(self):
        self.assertTrue(self.submit());self.poll();self.ack(readback=1)
        self.assertEqual(self.m.take_transition_result('nav')[0],'unconfirmed')
    def test_ad_or_unsettled_is_not_success(self):
        for params in ({'protocol':1},{'seeking':True}):
            with self.subTest(params=params):
                self.m=browser_bridge.Mailbox();self.m.exchange({'state':state()})
                self.assertTrue(self.submit());self.poll();self.ack(**params)
                self.assertEqual(self.m.take_transition_result('nav')[0],'unconfirmed')
    def test_document_change_never_confirms(self):
        self.assertTrue(self.submit());self.poll()
        self.ack(session='doc-2')
        self.assertNotEqual(self.m.take_transition_result('nav'),('acknowledged','video-2'))
    def test_unsolicited_change_before_ack_cancels(self):
        self.assertTrue(self.submit());self.poll()
        self.m.exchange({'state':state('video-2')})
        self.ack('video-2')
        self.assertNotEqual(self.m.take_transition_result('nav'),('acknowledged','video-2'))
    def test_guard_revocation_is_not_success(self):
        self.assertTrue(self.submit());self.poll();self.valid=False;self.ack()
        self.assertEqual(self.m.take_transition_result('nav')[0],'cancelled')
    def test_v1_extension_cannot_start(self):
        self.m.exchange({'state':state(protocol=1)})
        self.assertFalse(self.submit())
    def test_busy_or_duplicate_rejected(self):
        self.assertTrue(self.submit())
        self.assertFalse(self.submit())
        self.assertFalse(self.m.submit_transition('nav2','owner','next','doc-1','video-1',time.monotonic()+2,lambda:True))
    def test_expired_deadline_never_sent(self):
        self.assertFalse(self.m.submit_transition('nav','owner','next','doc-1','video-1',time.monotonic()-1,lambda:True))
    def test_cancel_only_specified_transition(self):
        self.assertTrue(self.submit());self.m.cancel_transition('nav')
        self.assertEqual(self.m.take_transition_result('nav')[0],'cancelled')
        self.assertIsNone(self.m.exchange({'state':state()}))


class GuiBrowserTransition(unittest.TestCase):
    def setUp(self):
        self.m=browser_bridge.Mailbox();self.m.exchange({'state':state()})
        self.patcher=patch.object(browser_bridge,'_instance',self.m);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.g=NS(_remote_bot_nav_lock=threading.Lock());self.g.remote_mgr=NS(is_remote_active=True,
            active_device=NS(protocol='browser',stable_id=browser_bridge.TARGET),
            last_snapshot=NS(is_stale=False,connection_state=ConnectionState.READY,
                             session_id='doc-1|video-1',generation=9),
            router=NS(generation=10))
        self.g._remote_bot_snapshot=gui_method('_remote_bot_snapshot').__get__(self.g)
        self.g._remote_bot_dispatch=lambda *a:'unknown'
        self.g.nav=gui_method('_remote_bot_transition_dispatch').__get__(self.g)
        self.g.remote_bot_bridge=object()
    def current(self):return self.g._remote_bot_snapshot()
    def test_browser_epoch_survives_spa_track_change(self):
        old=self.current();self.assertIsNotNone(old)
        self.m.exchange({'state':state('video-2')})
        new=self.current()
        self.assertEqual(old.binding[:2],new.binding[:2]);self.assertNotEqual(old.track,new.track)
        self.m.exchange({'state':state('video-3',session='doc-2')})
        self.assertIsNone(self.current())
    def test_navigation_async_verified_and_no_double_send(self):
        before=self.current();receipt=TransitionReceipt('nav','lease',before,time.monotonic()+2,
                        self.current,lambda:True)
        self.assertEqual(self.g.nav('next',{},before,receipt),'deferred')
        self.assertEqual(self.g.nav('next',{},before,TransitionReceipt('nav2','lease',before,time.monotonic()+2,self.current,lambda:True)),'rejected')
        deadline=time.monotonic()+2;command=None
        while time.monotonic()<deadline and command is None:
            command=self.m.exchange({'state':state()});time.sleep(.02)
        self.assertEqual(command['action'],'next')
        self.m.exchange({'state':state('video-2'),'ack':{'id':'nav','status':'acknowledged','readback':2}})
        deadline=time.monotonic()+2
        while time.monotonic()<deadline and receipt.expected_track is None:time.sleep(.02)
        self.assertIsNotNone(receipt.expected_track)
        after=replace(self.current(),seq=2)
        self.assertEqual(receipt.outcome(after),('confirmed',after))
    def test_full_http_broker_runtime_browser_transition(self):
        server=NatHUDServer(port=0);server.start();self.addCleanup(server.stop)
        token=secrets.token_urlsafe(32);server.broker.register('pc','owner',token)
        url=f'http://127.0.0.1:{server.httpd.server_address[1]}'
        runtime=RemoteRuntime(url,'pc',token);self.addCleanup(lambda:(runtime.close(),runtime.thread.join(5)))
        self.g.remote_bot_bridge=runtime
        current_track='video-1';seen=[]
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and server.broker.view('owner','pc') is None:
            runtime.exchange(self.current(),self.g._remote_bot_dispatch,correlated=True,transition_dispatch=self.g.nav)
            time.sleep(.03)
        before=server.broker.view('owner','pc');self.assertIsNotNone(before)
        server.broker.submit('owner','pc','nav',before.binding,'next',{})
        while time.monotonic()<deadline and server.broker.status('owner','pc','nav')!='confirmed':
            runtime.exchange(self.current(),self.g._remote_bot_dispatch,correlated=True,transition_dispatch=self.g.nav)
            c=self.m.exchange({'state':state(current_track)})
            if c:
                seen.append(c['id']);current_track='video-2'
                self.m.exchange({'state':state(current_track),
                                 'ack':{'id':c['id'],'status':'acknowledged','readback':2}})
            time.sleep(.03)
        self.assertEqual(server.broker.status('owner','pc','nav'),'confirmed')
        self.assertEqual(seen,['nav'])
        after=server.broker.view('owner','pc')
        self.assertEqual(before.binding[:2],after.binding[:2])
        self.assertNotEqual(before.track,after.track)

if __name__=='__main__':unittest.main()
