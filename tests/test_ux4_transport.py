import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import asyncio, threading, time, unittest, ast, os, tempfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from local_transport import SerialTransport, WheelSteps, RelativeIntent, mpv_operation, mixer_operation
from feishin_remote import native_volume
from hud_geometry import layout_mode, cube_budget, PRESETS
from network_media.worker import NetworkWorker
from network_media.models import Command, CommandResult, DeviceInfo

class FakeMPV:
    def __init__(self):self.pipe='p';self.values={'path':'track','volume':50,'time-pos':10,'duration':120,'mute':False,'pause':False};self.calls=[]
    def _pipe(self):return self.pipe
    def get(self,prop,pipe_path=None):assert pipe_path=='p';return self.values.get(prop)
    def send(self,cmd,pipe_path=None):
        assert pipe_path=='p';self.calls.append(cmd)
        if cmd[0]=='set_property':self.values[cmd[1]]=cmd[2]
        elif cmd[0]=='cycle':self.values[cmd[1]]=not self.values[cmd[1]]
        return {'error':'success'}

class LocalCommands(unittest.TestCase):
    def setUp(self):self.m=FakeMPV();self.key=('p','track')
    def runop(self,kind,value=None,valid=lambda:True):return mpv_operation(valid,self.m,self.key,kind,value)
    def test_relative_volume_accumulates_from_real_backend(self):
        self.assertEqual([self.runop('volume_delta',5)[1] for _ in range(3)],[55,60,65]);self.assertEqual(self.m.values['volume'],65)
    def test_relative_seek_reads_actual_position(self):
        self.assertEqual(self.runop('seek_delta',5),('acknowledged',15));self.assertEqual(self.runop('seek_delta',5),('acknowledged',20))
    def test_volume_clamp(self):self.assertEqual(self.runop('volume_delta',500),('acknowledged',100))
    def test_unknown_volume_preflight_never_writes_even_absolute(self):
        self.m.values['volume']=None
        for kind in ('volume','volume_delta'):
            self.assertEqual(self.runop(kind,50),('unavailable_before_write',None))
        self.assertFalse(self.m.calls)
    def test_seek_clamp(self):self.assertEqual(self.runop('seek_delta',-30),('acknowledged',0))
    def test_changed_pipe_never_sends(self):self.m.pipe='other';self.assertEqual(self.runop('volume',10)[0],'rejected');self.assertEqual(self.m.calls,[])
    def test_changed_track_never_sends(self):self.m.values['path']='other';self.assertEqual(self.runop('seek',10)[0],'rejected');self.assertEqual(self.m.calls,[])
    def test_invalid_numbers(self):
        for value in (float('nan'),float('inf'),True,'40'):self.assertEqual(self.runop('volume',value)[0],'rejected')
        self.assertEqual(self.m.calls,[])
    def test_no_confirm_on_failed_ipc(self):self.m.send=Mock(return_value=None);self.assertEqual(self.runop('volume',50)[0],'error')
    def test_volume_readback_required(self):self.m.send=Mock(return_value={});self.assertEqual(self.runop('volume',10)[0],'unconfirmed')
    def test_mute(self):self.assertEqual(self.runop('mute'),('acknowledged',True));self.assertEqual(self.runop('mute'),('acknowledged',False))
    def test_cancel_before_send(self):self.assertEqual(self.runop('volume',10,lambda:False)[0],'rejected');self.assertFalse(self.m.calls)
    def test_mixer_relative_and_no_fabricated_ack(self):
        self.assertEqual(mixer_operation(lambda:True,'volume_delta',5,lambda:50,lambda n:55,None,None),('acknowledged',55))
        self.assertEqual(mixer_operation(lambda:True,'volume_delta',5,lambda:None,Mock(),None,None)[0],'rejected')

class Queue(unittest.TestCase):
    def setUp(self):self.q=SerialTransport(capacity=3);self.q.select('a')
    def tearDown(self):self.q.close();self.q.thread.join(1) if self.q.thread else None
    def wait_results(self,n):
        deadline=time.monotonic()+1;out=[]
        while time.monotonic()<deadline and len(out)<n:out+=self.q.take();time.sleep(.005)
        return out
    def test_fifo(self):
        for i in range(3):self.assertTrue(self.q.submit('a','volume',lambda ok,v:('acknowledged',v),i))
        self.assertEqual([r.value for r in self.wait_results(3)],[0,1,2])
    def test_cancel_pending_and_suppress_old_result(self):
        started=threading.Event();release=threading.Event();ran=[]
        def block(ok):started.set();release.wait(1);return 'acknowledged',1
        self.q.submit('a','first',block);self.assertTrue(started.wait(.5));self.q.submit('a','old',lambda ok:ran.append(1) or ('acknowledged',1));self.q.select('b');self.q.submit('b','new',lambda ok:('acknowledged',2));release.set()
        self.assertEqual([r.value for r in self.wait_results(1)],[2]);self.assertFalse(ran)
    def test_nonblocking_and_bounded(self):
        e=threading.Event();r=threading.Event()
        def block(ok):e.set();r.wait(1);return 'acknowledged',1
        t=time.monotonic();self.q.submit('a','block',block);self.assertLess(time.monotonic()-t,.1);self.assertTrue(e.wait(.5))
        try:
            for _ in range(3):self.assertTrue(self.q.submit('a','job',lambda ok:('acknowledged',1)))
            self.assertFalse(self.q.submit('a','overflow',lambda ok:('acknowledged',0)))
        finally:r.set()
    def test_rejected_target(self):self.assertFalse(self.q.submit('b','x',lambda ok:('acknowledged',1)))
    def test_expiry(self):
        self.q.submit('a','x',lambda ok:('acknowledged',1),ttl=-1);self.assertEqual(self.wait_results(1)[0].status,'timeout')

class GestureAndLayout(unittest.TestCase):
    def test_multiple_detents(self):self.assertEqual(WheelSteps().feed('volume',360),3)
    def test_partial_detents(self):
        w=WheelSteps();self.assertEqual([w.feed('seek',30) for _ in range(4)],[0,0,0,1]);self.assertEqual(w.feed('seek',-240),-2)
    def test_modifiers_do_not_share_remainders(self):
        w=WheelSteps();w.feed('volume',90);self.assertEqual(w.feed('opacity',30),0);self.assertEqual(w.feed('volume',30),0)
    def test_pixel_only(self):self.assertEqual(WheelSteps().feed('seek',0,40),1)
    def test_relative_intent(self):
        now=[0];i=RelativeIntent(lambda:now[0]);self.assertEqual(i.step('a','volume',50,5,100),55);self.assertEqual(i.step('a','volume',50,5,100),60);self.assertEqual(i.step('b','volume',10,5,100),15);now[0]=2;self.assertEqual(i.step('a','volume',20,5,100),25)
    def test_geometry_classifier(self):
        for size,idx in [((68,54),1),((42,40),1),((140,32),3),((64,30),3),((340,95),0),((210,350),2),((105,75),1),((280,72),3)]:self.assertEqual(layout_mode(*size),idx,size)
    def test_micro_cube_controls_and_seek(self):
        for w,h in [(54,48),(64,60),(68,54)]:
            b=cube_budget(w,h);self.assertTrue(b.side and b.seek_h and b.title_h);self.assertLessEqual(b.controls_w,b.width);self.assertLessEqual(b.used_h,b.height)
    def test_geometry_on_full_grid(self):
        for w in range(38,241):
            for h in range(30,151):
                if layout_mode(w,h)==1:
                    b=cube_budget(w,h);self.assertLessEqual(b.used_h,b.height);self.assertLessEqual(b.controls_w,b.width)
    def test_source_sync_and_no_gui_ipc(self):
        p=Path(__file__).resolve().parent.parent;f=p/'nathud.pyw';t=ast.parse(f.read_text(encoding='utf-8'));c=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow');self.assertFalse(any(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Attribute) and n.value.attr=='mpv' and n.attr in ('get','send','command') for n in ast.walk(c)))

class Native(unittest.IsolatedAsyncioTestCase):
    async def test_native_has_sent_not_fake_ack(self):
        s=Mock();s.connect=AsyncMock(return_value={'volume':60});s.send=AsyncMock();s.close=AsyncMock();self.assertEqual(await native_volume(s,lambda:True,'volume_delta',5),('sent',65));s.send.assert_awaited_once_with('volume',65);s.close.assert_awaited_once()
    async def test_native_cancel_no_send(self):
        s=Mock();s.connect=AsyncMock(return_value={'volume':60});s.send=AsyncMock();s.close=AsyncMock();self.assertEqual((await native_volume(s,lambda:False,'volume',5))[0],'rejected');s.send.assert_not_awaited();s.close.assert_awaited_once()
    async def test_native_unknown_volume(self):
        s=Mock();s.connect=AsyncMock(return_value={});s.send=AsyncMock();s.close=AsyncMock();self.assertEqual((await native_volume(s,lambda:True,'volume_delta',5))[0],'rejected');s.send.assert_not_awaited()
    async def test_remote_commands_serial_after_wait(self):
        worker=NetworkWorker();worker._generation=1;worker._is_target_ready=True
        results=[];active=0;peak=0
        async def run(c):
            nonlocal active,peak
            active+=1;peak=max(peak,active);await asyncio.sleep(.02);active-=1;return CommandResult(c.id,c.target_id,'acknowledged')
        worker._active_adapter=Mock();worker._active_adapter.device=DeviceInfo('a','a','mock','127.0.0.1',0);worker._active_adapter.execute_command=run;worker._on_command_result=results.append
        await asyncio.gather(*(worker._async_dispatch_command(Command('a','play',generation=1)) for _ in range(3)))
        self.assertEqual(peak,1);self.assertEqual(len(results),3)

if __name__=='__main__':unittest.main(verbosity=2)
