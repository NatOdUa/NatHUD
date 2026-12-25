import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import asyncio, time, unittest, threading, secrets, ast, hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from smtc_receipt import confirm_smtc
from remote_bot_runtime import PlaybackReceipt, RemoteRuntime
from nathud_remote_server import NatHUDServer
from bridge_core import Snapshot

class Session:
    def __init__(self):
        self.props=NS(title='Title',artist='Artist',album_title='Album')
        self.status='playing';self.pos=10;self.stamp=1;self.calls=[]
        self.controls=NS(is_play_enabled=True,is_pause_enabled=True,is_playback_position_enabled=True)
        self.ack=True;self.apply=True;self.fresh=True;self.after=None
    async def try_get_media_properties_async(self):return self.props
    def get_playback_info(self):return NS(playback_status=self.status,controls=self.controls)
    def get_timeline_properties(self):return NS(position=timedelta(seconds=self.pos),start_time=timedelta(0),end_time=timedelta(seconds=120),last_updated_time=self.stamp)
    async def _cmd(self,action,*args):
        self.calls.append((action,args))
        if self.apply:
            if action=='seek':self.pos=args[0]/10000000;self.stamp+=int(self.fresh)
            else:self.status=action
        if self.after:self.after()
        return self.ack
    async def try_pause_async(self):return await self._cmd('paused')
    async def try_play_async(self):return await self._cmd('playing')
    async def try_change_playback_position_async(self,pos):return await self._cmd('seek',pos)

class SMTC(unittest.IsolatedAsyncioTestCase):
    def setUp(self):self.session=Session();self.bound=True
    def receipt(self,ttl=1):return PlaybackReceipt('id','lease',('a','b','c'),time.monotonic()+ttl,lambda:self.bound)
    async def run_op(self,action='pause',args=None,receipt=None,valid=lambda:True):
        r=receipt or self.receipt();res=await confirm_smtc(r,self.session,('Title','Artist','Album'),action,args or {},valid,{'play':'playing','pause':'paused'},settle=.12);return res[0],r.outcome()
    async def test_pause_play_seek(self):
        for action,args in [('pause',{}),('play',{}),('seek',{'seconds':44})]:self.assertEqual(await self.run_op(action,args),('acknowledged','confirmed'))
        self.assertEqual(self.session.pos,44)
    async def test_false_ack(self):
        self.session.ack=False;self.assertEqual(await self.run_op(),('unconfirmed','unknown'))
    async def test_no_change(self):
        self.session.apply=False;self.assertEqual(await self.run_op(),('unconfirmed','unknown'))
    async def test_stopped_not_paused(self):
        self.session.apply=False;self.session.status='stopped';self.assertEqual(await self.run_op(),('unconfirmed','unknown'))
    async def test_wrong_album(self):
        self.session.props.album_title='other';self.assertEqual(await self.run_op(),('rejected','rejected'));self.assertFalse(self.session.calls)
    async def test_change_after_ack(self):
        self.session.after=lambda:setattr(self.session.props,'title','other');self.assertEqual(await self.run_op(),('unconfirmed','unknown'))
    async def test_rebind_after_ack(self):
        self.session.after=lambda:setattr(self,'bound',False);self.assertEqual(await self.run_op(),('unconfirmed','unknown'))
    async def test_unsupported_cap(self):
        self.session.controls.is_pause_enabled=False;self.assertEqual(await self.run_op(),('unsupported','unsupported'));self.assertFalse(self.session.calls)
    async def test_stale_seek(self):
        self.session.fresh=False;self.assertEqual(await self.run_op('seek',{'seconds':50}),('unconfirmed','unknown'))
    async def test_invalid_seek(self):
        for v in [True,-1,121,float('nan')]:self.assertEqual(await self.run_op('seek',{'seconds':v}),('rejected','rejected'))
        self.assertFalse(self.session.calls)
    async def test_expired_or_wrong_target(self):
        self.assertEqual(await self.run_op(receipt=self.receipt(-1)),('rejected','rejected'));self.assertEqual(await self.run_op(valid=lambda:False),('rejected','rejected'));self.assertFalse(self.session.calls)
    async def test_duplicate(self):
        r=self.receipt();self.assertEqual(await self.run_op(receipt=r),('acknowledged','confirmed'));self.assertEqual((await self.run_op(receipt=r))[0],'rejected');self.assertEqual(len(self.session.calls),1)
    async def test_timeout(self):
        async def hung():await asyncio.sleep(5)
        self.session.try_pause_async=hung;self.assertEqual(await self.run_op(receipt=self.receipt(.05)),('unconfirmed','unknown'))
    async def test_unsupported_next(self):
        self.assertEqual((await self.run_op('next'))[0],'unsupported');self.assertFalse(self.session.calls)
    async def test_broker_end_to_end(self):
        server=NatHUDServer(port=0);server.start();credential=secrets.token_urlsafe(32);server.broker.register('dev','owner',credential)
        runtime=RemoteRuntime('http://127.0.0.1:'+str(server.httpd.server_address[1]),'dev',credential);jobs=[]
        s=Snapshot(0,'smtc','session','track',frozenset({'pause'}))
        def dispatch(action,args,snapshot,receipt):
            jobs.append(asyncio.create_task(confirm_smtc(receipt,self.session,('Title','Artist','Album'),action,args,lambda:True,{'pause':'paused','play':'playing'})));return 'deferred'
        try:
            end=time.monotonic()+5;submitted=False
            while time.monotonic()<end:
                runtime.exchange(s,dispatch,correlated=True)
                if not submitted and server.broker.view('owner','dev') is not None:
                    server.broker.submit('owner','dev','req',s.binding,'pause',{});submitted=True
                if submitted and server.broker.status('owner','dev','req')=='confirmed':break
                await asyncio.sleep(.03)
            self.assertTrue(submitted);self.assertEqual(server.broker.status('owner','dev','req'),'confirmed');self.assertEqual(len(self.session.calls),1)
        finally:
            await asyncio.gather(*jobs,return_exceptions=True);runtime.close();await asyncio.to_thread(runtime.thread.join,5);await asyncio.to_thread(server.stop)

class ScheduleGate(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tree=ast.parse((Path(__file__).resolve().parent.parent / 'smtc_controller.py').read_text(encoding='utf-8'))
        cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='SmtcController')
        method=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='schedule_remote_receipt')
        ns={'HAS_WINSDK':True,'asyncio':asyncio,'hashlib':hashlib,'wmc':NS(GlobalSystemMediaTransportControlsSessionPlaybackStatus=NS(PLAYING='playing',PAUSED='paused'))}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'<schedule-gate>','exec'),ns)
        self.schedule=ns['schedule_remote_receipt'];self.session=Session()
        self.ctrl=NS(_fresh_locked=lambda:True,_sessions_fresh_locked=lambda:True,_lock=threading.Lock(),current_session=self.session,selected_app_id='app',loop=asyncio.get_running_loop(),_running=True,state=dict(title='Title',artist='Artist',album='Album',app_id='app',has_session=True),available_sessions=[{'app_id':'app'}])
        self.target=('mixer','app','Player','Title','Artist')
        key=lambda value:hashlib.sha256(repr(value).encode()).hexdigest()
        self.snapshot=Snapshot(0,'smtc:Player#'+key('app')[:8],'session',key((self.target[3:],'Album')),frozenset({'pause'}))
        self.r=PlaybackReceipt('r','l',self.snapshot.binding,time.monotonic()+1,lambda:True)
    async def test_schedule_on_existing_loop(self):
        self.assertTrue(self.schedule(self.ctrl,'pause',{},self.target,self.snapshot,self.r))
        self.assertIsNone(self.r.outcome())
        for _ in range(50):
            if self.r.outcome() is not None:break
            await asyncio.sleep(.01)
        self.assertEqual(self.r.outcome(),'confirmed')
    async def test_race_between_snapshot_and_dispatch(self):
        self.ctrl.state['album']='different';self.assertFalse(self.schedule(self.ctrl,'pause',{},self.target,self.snapshot,self.r));self.assertFalse(self.session.calls)
    async def test_duplicate_app(self):
        self.ctrl.available_sessions.append({'app_id':'app'});self.assertFalse(self.schedule(self.ctrl,'pause',{},self.target,self.snapshot,self.r));self.assertFalse(self.session.calls)

class SmtcLivePositionTests(unittest.TestCase):
    def test_extrapolates_at_normal_and_custom_rate_and_clamps(self):
        from smtc_controller import smtc_live_position
        t0 = datetime(2026, 12, 22, 17, 32, 0, tzinfo=timezone.utc)
        # 1.0x playback after 10s
        self.assertAlmostEqual(
            smtc_live_position(200.0, 1000.0, True, t0, 1.0, 0.0, t0 + timedelta(seconds=10)),
            210.0,
        )
        # 1.6x playback after 10s
        self.assertAlmostEqual(
            smtc_live_position(200.0, 1000.0, True, t0, 1.6, 0.0, t0 + timedelta(seconds=10)),
            216.0,
        )
        # Naive UTC datetime treated as UTC
        self.assertAlmostEqual(
            smtc_live_position(100.0, 500.0, True, t0.replace(tzinfo=None), 1.5, 0.0, t0 + timedelta(seconds=20)),
            130.0,
        )
        # Clamped to duration and start_time
        self.assertAlmostEqual(
            smtc_live_position(990.0, 1000.0, True, t0, 2.0, 0.0, t0 + timedelta(seconds=20)),
            1000.0,
        )
        self.assertAlmostEqual(
            smtc_live_position(5.0, 1000.0, False, t0, 1.0, 15.0, t0 + timedelta(seconds=20)),
            15.0,
        )

    def test_paused_and_invalid_timestamps_keep_base_position(self):
        from smtc_controller import smtc_live_position
        t0 = datetime(2026, 12, 22, 17, 32, 0, tzinfo=timezone.utc)
        # Paused does not advance
        self.assertAlmostEqual(
            smtc_live_position(208.5, 2847.0, False, t0, 1.6, 0.0, t0 + timedelta(seconds=30)),
            208.5,
        )
        # WinRT zero timestamp (1601-01-01), None, negative clock skew, >24h stale
        for bad_lu, now_t in (
            (datetime(1601, 1, 1, tzinfo=timezone.utc), t0),
            (None, t0),
            (t0 + timedelta(seconds=5), t0),
            (t0 - timedelta(hours=25), t0),
        ):
            self.assertAlmostEqual(
                smtc_live_position(208.5, 2847.0, True, bad_lu, 1.6, 0.0, now_t),
                208.5,
            )
        # Invalid playback_rate falls back to 1.0x
        self.assertAlmostEqual(
            smtc_live_position(100.0, 1000.0, True, t0, float('nan'), 0.0, t0 + timedelta(seconds=5)),
            105.0,
        )
        # Non-finite base position returns 0.0
        self.assertEqual(smtc_live_position(float('nan'), 1000.0, True, t0, 1.0, 0.0, t0), 0.0)

    def test_controller_get_state_extrapolates_fresh_and_resets_stale(self):
        from smtc_controller import SmtcController
        ctrl = SmtcController()
        anchor = datetime.now(timezone.utc) - timedelta(seconds=10)
        ctrl._running = True
        ctrl._last_state_at = time.monotonic()
        ctrl.state.update(
            has_session=True,
            is_playing=True,
            app_id='Chrome',
            title='Video',
            position=200.0,
            duration=1000.0,
            timeline_start=0.0,
            timeline_updated_utc=anchor,
            playback_rate=1.6,
        )
        st = ctrl.get_state()
        self.assertAlmostEqual(st['raw_position'], 200.0)
        self.assertGreaterEqual(st['position'], 215.0)
        self.assertLessEqual(st['position'], 220.0)
        # Stale state clears timeline metadata and position
        ctrl._last_state_at = time.monotonic() - 10.0
        st_stale = ctrl.get_state()
        self.assertFalse(st_stale['has_session'])
        self.assertEqual(st_stale['position'], 0.0)
        self.assertEqual(st_stale['timeline_start'], 0.0)
        self.assertIsNone(st_stale['timeline_updated_utc'])


if __name__=='__main__':unittest.main()
