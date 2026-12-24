"""Correlated browser receipts; synthetic page, real local HTTP in integration test."""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import asyncio, json, secrets, time, unittest, urllib.request
import browser_bridge as bb
from bridge_core import Snapshot
from network_media.adapters.browser import BrowserAdapter
from network_media.models import DeviceInfo, Command
from nathud_remote_server import NatHUDServer
from remote_bot_runtime import RemoteRuntime, PlaybackReceipt
from unittest.mock import patch


def state():
    return dict(session='paired',track='video-a',title='Video',playing=True,muted=False,
                volume=50,position=10,duration=120,actions=['play','pause','seek','set_volume','set_mute','next'],protocol=2,seeking=False)

class MailboxReadback(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.enabled=True;self.m=bb.Mailbox(lambda:self.now);self.s=state();self.exchange()
    def exchange(self,ack=None):return self.m.exchange({'state':dict(self.s),'ack':ack})
    def submit(self,action='set_volume',args=None):return self.m.submit('c',1,action,{'percent':40} if args is None else args,'paired',self.now+3,'video-a',guard=lambda:self.enabled)
    def ack(self,**extra):return self.exchange(dict(id='c',status='acknowledged',readback=2,**extra))
    def test_readback_all_five(self):
        for action,args,update in [('play',{},dict(playing=True)),('pause',{},dict(playing=False)),('set_volume',{'percent':40},dict(volume=40)),('set_mute',{'is_muted':True},dict(muted=True)),('seek',{'seconds':70},dict(position=70))]:
            self.setUp();self.assertTrue(self.submit(action,args));self.assertGreater(self.exchange()['ttl_ms'],0);self.s.update(update);self.ack();self.assertEqual(self.m.take_result('c'),'acknowledged')
    def test_false_volume_ack(self):
        self.assertTrue(self.submit());self.exchange();self.ack();self.assertEqual(self.m.take_result('c'),'unconfirmed')
    def test_false_pause_ack(self):
        self.submit('pause',{});self.exchange();self.ack();self.assertEqual(self.m.take_result('c'),'unconfirmed')
    def test_unsettled_seek(self):
        self.submit('seek',{'seconds':70});self.exchange();self.s.update(position=70,seeking=True);self.ack();self.assertEqual(self.m.take_result('c'),'unconfirmed')
    def test_changed_track_ack(self):
        self.submit();self.exchange();self.s.update(track='different',volume=40);self.ack();self.assertEqual(self.m.take_result('c'),'cancelled')
    def test_disabled_before_delivery(self):
        self.submit();self.enabled=False;self.assertIsNone(self.exchange());self.assertEqual(self.m.take_result('c'),'cancelled')
    def test_disabled_after_delivery(self):
        self.submit();self.exchange();self.enabled=False;self.s['volume']=40;self.ack();self.assertEqual(self.m.take_result('c'),'cancelled')
    def test_old_extension(self):
        self.s.pop('protocol');self.exchange();self.assertFalse(self.submit())
    def test_old_ack(self):
        self.submit();self.exchange();self.s['volume']=40;self.exchange({'id':'c','status':'acknowledged'});self.assertEqual(self.m.take_result('c'),'unconfirmed')
    def test_late_ack(self):
        self.submit();self.exchange();self.now+=4;self.s['volume']=40;self.ack();self.assertEqual(self.m.take_result('c'),'timeout')
    def test_next_not_verifiable(self):self.assertFalse(self.submit('next',{}))
    def test_no_replay(self):
        self.submit();self.exchange();self.assertIsNone(self.exchange());self.s['volume']=40;self.ack();self.assertEqual(self.m.take_result('c'),'acknowledged');self.ack();self.assertIsNone(self.m.take_result('c'))

class AdapterReadback(unittest.IsolatedAsyncioTestCase):
    async def test_adapter_receipt(self):
        m=bb.Mailbox();s=state();m.exchange({'state':s});dev=DeviceInfo(bb.TARGET,'Browser','browser','127.0.0.1',51839)
        a=BrowserAdapter(dev,1);r=PlaybackReceipt('req','lease',('a','b','c'),time.monotonic()+2,lambda:True)
        with patch.object(bb,'get_mailbox',return_value=m):
            self.assertTrue(await a.connect());cmd=Command(bb.TARGET,'pause',{},1,session_id='paired|video-a',deadline=r.deadline,receipt=r)
            job=asyncio.create_task(a.execute_command(cmd));await asyncio.sleep(.02)
            c=m.exchange({'state':s});self.assertEqual(c['id'],cmd.id);self.assertIsNone(r.outcome());s['playing']=False
            m.exchange({'state':s,'ack':{'id':c['id'],'status':'acknowledged','readback':2}})
            self.assertEqual((await job).status,'acknowledged');self.assertEqual(r.outcome(),'confirmed');await a.disconnect()

    async def test_two_http_services_end_to_end(self):
        token=bb.start(0);m=bb.get_mailbox();port=bb._server.server_port
        server=NatHUDServer(port=0);server.start();cred=secrets.token_urlsafe(32);server.broker.register('device','owner',cred)
        runtime=RemoteRuntime('http://127.0.0.1:'+str(server.httpd.server_address[1]),'device',cred)
        jobs=[];s=state();dev=DeviceInfo(bb.TARGET,'Browser','browser','127.0.0.1',port);a=BrowserAdapter(dev,1)
        def http(ack=None):
            req=urllib.request.Request(f'http://127.0.0.1:{port}/exchange',json.dumps({'state':s,'ack':ack}).encode(),{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=2) as response:return json.load(response)['command']
        async def exchange(ack=None):return await asyncio.to_thread(http,ack)
        def snapshot():return Snapshot(0,'browser','session','track',frozenset({'pause'}),title='Video')
        def dispatch(action,args,snap,receipt):
            jobs.append(asyncio.create_task(a.execute_command(Command(bb.TARGET,action,args,1,session_id='paired|video-a',deadline=receipt.deadline,receipt=receipt))))
            return 'deferred'
        try:
            await exchange();self.assertTrue(await a.connect());end=time.monotonic()+5;submitted=False;executed=0
            while time.monotonic()<end:
                runtime.exchange(snapshot(),dispatch,correlated=True)
                if not submitted and server.broker.view('owner','device') is not None:
                    server.broker.submit('owner','device','req',snapshot().binding,'pause',{});submitted=True
                c=await exchange()
                if c:
                    self.assertEqual(c['action'],'pause');executed+=1;s['playing']=False
                    await exchange({'id':c['id'],'status':'acknowledged','readback':2})
                if submitted and server.broker.status('owner','device','req')=='confirmed':break
                await asyncio.sleep(.04)
            self.assertTrue(submitted);self.assertEqual(executed,1);self.assertEqual(server.broker.status('owner','device','req'),'confirmed')
        finally:
            runtime.close();await a.disconnect()
            await asyncio.gather(*jobs,return_exceptions=True)
            bb.stop();await asyncio.to_thread(bb._thread.join,2)
            await asyncio.to_thread(runtime.thread.join,5);await asyncio.to_thread(server.stop)
