"""R8: real asyncio worker/Qt-independent queue and mailbox regressions."""
import asyncio
from dataclasses import replace
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock
from browser_bridge import Mailbox
from network_media.command_queue import CommandQueue
from network_media.models import Command, CommandResult, DeviceInfo, MediaSnapshot
from network_media.worker import NetworkWorker
from media_router import MediaRouter
from hud_ux import card_controls_budget, strip_budget, strip_extras
from native_volume_pool import NativeVolumePool
from local_transport import SerialTransport
from smtc_controller import SmtcController


class RemoteCommands(unittest.IsolatedAsyncioTestCase):
    async def test_40_events_do_not_accumulate_40_device_calls(self):
        w=NetworkWorker();w._generation=1;w._is_target_ready=True
        entered=asyncio.Event();release=asyncio.Event();calls=[];results=[]
        async def execute(cmd):
            calls.append(cmd)
            if cmd.action=='play':
                entered.set();await release.wait()
            return CommandResult(cmd.id,cmd.target_id,'acknowledged')
        w._active_adapter=NS(device=DeviceInfo('b','Browser','browser','127.0.0.1',0),execute_command=execute)
        w._on_command_result=results.append
        hold=asyncio.create_task(w._async_dispatch_command(Command('b','play',generation=1)))
        await asyncio.wait_for(entered.wait(),1)
        commands=[Command('b','adjust_volume',{'delta':5},generation=1,session_id='doc|track') for _ in range(40)]
        tasks=[asyncio.create_task(w._async_dispatch_command(c)) for c in commands]
        await asyncio.sleep(.02)
        self.assertEqual(len(w._commands.pending),1)
        release.set();await asyncio.wait_for(asyncio.gather(hold,*tasks),1)
        self.assertEqual([c.action for c in calls],['play','adjust_volume'])
        self.assertEqual(calls[1].args,{'delta':100})
        self.assertEqual(len(results),41)
        self.assertEqual(sum(r.status=='coalesced' for r in results),39)
        self.assertEqual(sum(r.status=='acknowledged' for r in results),2)
        self.assertEqual({r.command_id for r in results},{c.id for c in commands}|{calls[0].id})
    async def test_source_change_drops_pending_and_late_result(self):
        w=NetworkWorker();w._generation=1;w._is_target_ready=True
        entered=asyncio.Event();release=asyncio.Event();calls=[];results=[]
        async def execute(cmd):
            calls.append(cmd);entered.set();await release.wait()
            return CommandResult(cmd.id,cmd.target_id,'acknowledged')
        w._active_adapter=NS(device=DeviceInfo('b','Browser','browser','127.0.0.1',0),execute_command=execute)
        w._on_command_result=results.append
        t=asyncio.create_task(w._async_dispatch_command(Command('b','play',generation=1)))
        await asyncio.wait_for(entered.wait(),1)
        t2=asyncio.create_task(w._async_dispatch_command(Command('b','seek',{'seconds':2},generation=1,session_id='doc')))
        await asyncio.sleep(0)
        w._generation=2;w._cancel_old_commands();release.set()
        await asyncio.wait_for(asyncio.gather(t,t2),1)
        self.assertEqual(len(calls),1)
        self.assertEqual([r.status for r in results],['cancelled','cancelled'])
    async def test_invalid_adapter_response_cannot_strand_queue(self):
        w=NetworkWorker();w._generation=1;w._is_target_ready=True
        results=[]
        async def execute(cmd):
            if cmd.action=='play':return None
            return CommandResult(cmd.id,cmd.target_id,'acknowledged')
        w._active_adapter=NS(device=DeviceInfo('b','Browser','browser','127.0.0.1',0),execute_command=execute)
        w._on_command_result=results.append
        await asyncio.wait_for(asyncio.gather(
            w._async_dispatch_command(Command('b','play',generation=1)),
            w._async_dispatch_command(Command('b','pause',generation=1))),1)
        self.assertEqual([r.status for r in results],['rejected','acknowledged'])
    async def test_idle_callback_cannot_drop_renewed_native_socket(self):
        p=NativeVolumePool();p.serial=asyncio.Lock();p.idle_epoch=2
        p._drop=Mock(side_effect=AssertionError('stale timer closed a current connection'))
        await p._expire(1)
        p._drop.assert_not_called()


class QueueScope(unittest.TestCase):
    def test_same_direction_only_and_boundaries(self):
        n=time.monotonic();q=CommandQueue(clock=lambda:n)
        def command(action,delta,session='A',receipt=None):
            return Command('b',action,{'delta':delta},generation=1,session_id=session,receipt=receipt,created_at=n,deadline=n+5)
        for c in [command('adjust_seek',5), command('adjust_seek',5),command('adjust_seek',-5),
                  command('adjust_seek',5,'B'),command('adjust_seek',5,'B',receipt=object())]:
            self.assertTrue(q.admit(c)[0])
        self.assertEqual([b.command.args['delta'] for b in q.pending],[10,-5,5,5])
        self.assertEqual(q.pending[0].command.deadline,n+2.5)
    def test_absolute_replaces_pending_and_receipt_not_merged(self):
        q=CommandQueue()
        a=Command('b','set_volume',{'percent':20},session_id='A')
        b=replace(a,id='new',args={'percent':40})
        self.assertTrue(q.admit(a)[0])
        self.assertEqual(q.admit(b),(True,replace(a,deadline=min(a.deadline,a.created_at+2.5)),'superseded'))
        self.assertEqual(q.pending[0].command.args,{'percent':40})
        r=replace(b,id='receipt',receipt=object())
        self.assertTrue(q.admit(r)[0]);self.assertEqual(len(q.pending),2)
    def test_stale_remote_snapshot_does_not_replace_current(self):
        router=MediaRouter();g=router.select_remote(DeviceInfo('a','a','mock','127.0.0.1',0))
        a=MediaSnapshot('a',g,timestamp=20)
        self.assertTrue(router.update_snapshot(a))
        self.assertFalse(router.update_snapshot(MediaSnapshot('a',g,timestamp=19)))
        router.select_local()
        self.assertFalse(router.update_snapshot(a));self.assertIsNone(router.last_remote_snapshot)
    def test_local_relative_first_argument_not_silently_replaced(self):
        q=SerialTransport();self.addCleanup(q.close);q.select('target')
        fn=lambda *a:('acknowledged',None)
        self.assertTrue(q.submit('target','volume_delta',fn,'different owner',5,delta_index=1))
        self.assertTrue(q.submit('target','volume_delta',fn,'other owner',5,delta_index=1))
        with q.cv:self.assertEqual(len(q.jobs),2)


class BrowserMailbox(unittest.TestCase):
    def state(self,**kw):
        result=dict(session='doc',track='track',title='Fixture',playing=True,muted=False,
                    volume=20,position=5,duration=180,actions=['adjust_volume','set_volume','adjust_seek','seek','next'],protocol=2,seeking=False)
        return dict(result,**kw)
    def test_aggregate_uses_fresh_exchange_not_old_snapshot(self):
        m=Mailbox();m.exchange({'state':self.state()})
        self.assertFalse(m.submit('direct',1,'adjust_volume',{'delta':50},'doc',m.clock()+2))
        self.assertTrue(m.submit('batch',1,'adjust_volume',{'delta':50},'doc',m.clock()+2,aggregate=True))
        command=m.exchange({'state':self.state(volume=35)})
        self.assertEqual((command['action'],command['args']),('set_volume',{'percent':85}))
        m.exchange({'state':self.state(volume=85),'ack':{'id':'batch','status':'acknowledged','readback':2}})
        self.assertEqual(m.take_result('batch'),'acknowledged')
    def test_large_seek_clamped_to_fresh_duration(self):
        m=Mailbox();m.exchange({'state':self.state()})
        self.assertTrue(m.submit('seek',1,'adjust_seek',{'delta':150},'doc',m.clock()+2,aggregate=True))
        c=m.exchange({'state':self.state(position=50)})
        self.assertEqual((c['action'],c['args']),('seek',{'seconds':180}))
    def test_source_liveness_checked_before_dispatch_and_at_ack(self):
        m=Mailbox();m.exchange({'state':self.state()});live=[True]
        self.assertTrue(m.submit('a',1,'next',{},'doc',m.clock()+2,liveness=lambda:live[0]))
        live[0]=False;self.assertIsNone(m.exchange({'state':self.state()}))
        self.assertEqual(m.take_result('a'),'cancelled')
        live[0]=True;self.assertTrue(m.submit('b',1,'next',{},'doc',m.clock()+2,liveness=lambda:live[0]))
        self.assertIsNotNone(m.exchange({'state':self.state()}));live[0]=False
        m.exchange({'state':self.state(track='new'),'ack':{'id':'b','status':'acknowledged','readback':2}})
        self.assertEqual(m.take_result('b'),'cancelled')


class Geometry(unittest.TestCase):
    def test_card_all_controls_fit_with_real_margins(self):
        for w in range(180,500):
            for border in (0,1,4):
                available=w-30-2*border
                b=card_controls_budget(available,{})
                self.assertEqual(set(b.extras),{'repeat','star','lyrics'})
                self.assertLessEqual((2+len(b.extras))*(b.side+b.gap)+b.play,available)
    def test_strip_window_buttons_and_extra_controls(self):
        self.assertTrue(strip_budget(280,44).show_utilities)
        self.assertIn('speed',strip_extras(838,48,{}))
        self.assertIn('mute',strip_extras(838,48,{}))
        self.assertNotIn('mute',strip_extras(838,48,{'btn_visible_vol':False}))


class SmtcBatch(unittest.IsolatedAsyncioTestCase):
    async def test_neighbours_run_concurrently(self):
        n=0;peak=0
        class Session:
            def __init__(self,id):self.source_app_user_model_id=id
            def get_playback_info(self):return None
            def get_timeline_properties(self):return None
            async def try_get_media_properties_async(self):
                nonlocal n,peak
                n+=1;peak=max(peak,n)
                await asyncio.sleep(.075)
                n-=1
                return NS(title=self.source_app_user_model_id,artist='',album_title='',thumbnail=None)
        c=SmtcController();c._running=True;c.selected_app_id='1';c.manager=NS(get_sessions=lambda:[Session(str(i)) for i in range(12)])
        task=asyncio.create_task(c._worker())
        try:
            await asyncio.sleep(.2)
            self.assertEqual(peak,12)
            self.assertEqual(c.get_state()['title'],'1')
        finally:
            c.stop();task.cancel()
            await asyncio.gather(task,return_exceptions=True)


class LocalizedPlayback(unittest.TestCase):
    def test_new_playback_catalog_covers_12_and_keeps_placeholders(self):
        from string import Formatter
        from ui_locale import CORE, LANGUAGE_CODES, _R8_PLAYBACK_ROWS, translate_text
        from ui_strings import I18N
        for row in _R8_PLAYBACK_ROWS.strip().splitlines():
            key=row.split('|')[0]
            self.assertEqual(set(CORE[key]),set(LANGUAGE_CODES))
            fields={field for _,field,_,_ in Formatter().parse(key) if field}
            for code in LANGUAGE_CODES:
                value=translate_text(key,code,I18N)
                self.assertTrue(value)
                self.assertEqual(fields,{field for _,field,_,_ in Formatter().parse(value) if field})
                self.assertEqual(value,CORE[key][code])
                # Shared words such as Portuguese "Volume" may legitimately
                # equal English; the explicit catalog coverage is what matters.
