"""Single-worker bridge. GUI calls exchange() and takes a pending envelope; worker owns HTTP.
No automatic replay. Credentials passed to GUI for user-scoped DPAPI persistence.
"""
import queue, threading, time, secrets, math
from dataclasses import replace
from nathud_remote_bridge import HttpNatHUDClientBridge, checked_url
from bridge_core import Snapshot, prepare_dispatch, Rejected

class PlaybackReceipt:
    """One command only. Worker completion, not a GUI/queue acknowledgement.
    Cancellation is conservative: after starting, outcome may be unknown.
    A command already in an OS call cannot be recalled.
    """
    def __init__(self, request_id, lease, binding, deadline, guard, clock=time.monotonic):
        self.request_id=request_id; self.lease=lease; self.binding=binding
        self.deadline=deadline; self.guard=guard; self.clock=clock
        self.lock=threading.Lock(); self.started=False; self.status=None
    def valid(self):
        return self.clock()<self.deadline and self.guard()
    def outcome(self):
        with self.lock:
            if self.status is None and not self.valid():
                self.status='unknown' if self.started else 'rejected'
            # Even a completed result cannot be attributed to a different lease/binding.
            if self.status=='confirmed' and not self.guard():self.status='unknown'
            return self.status
    def begin(self, queue_valid):
        with self.lock:
            if self.started or self.status is not None or not (queue_valid() and self.valid()):
                if self.status is None and not self.started:self.status='rejected'
                return False
            self.started=True
            return True
    def finish(self, queue_valid, result):
        with self.lock:
            if not self.started:return 'rejected',None
            if self.status is None:
                if not (queue_valid() and self.valid()):self.status='unknown'
                elif result[0]=='acknowledged':self.status='confirmed'
                elif result[0] in ('rejected','unsupported'):self.status=result[0]
                else:self.status='unknown' # timeout/write error may be ambiguous
            if self.status!='confirmed' and result[0]=='acknowledged':return 'unconfirmed',None
        return result
    def run(self, queue_valid, fn, *args):
        def valid():return queue_valid() and self.valid()
        if not self.begin(queue_valid):return 'rejected',None
        try: result=fn(valid,*args)
        except Exception:result=('error',None)
        return self.finish(queue_valid,result)


class TransitionReceipt:
    """Opt-in navigation contract. The source session must remain stable across
    tracks and change on a route/device rebind. Track identities must distinguish
    distinct playlist entries (even with identical paths) and repeated visits.
    Adapter supplies exact destination identity only after verified backend ACK.
    GUI must corroborate that identity with a fresh snapshot before commit.
    """
    def __init__(self,request_id,lease,before,deadline,current,guard,clock=time.monotonic):
        self.request_id=request_id;self.lease=lease;self.before=before;self.deadline=deadline
        self.current=current;self.guard=guard;self.clock=clock;self.lock=threading.Lock()
        self.started=False;self.status=None;self.expected_track=None;self.source_valid=None;self.observed_track=None
    def valid(self):
        snap=self.current()
        return (self.clock()<self.deadline and self.guard() and snap is not None and
                snap.binding[:2]==self.before.binding[:2])
    def run(self,source_valid,fn,*args):
        # source_valid must be route-only after start, not the ordinary track token.
        with self.lock:
            if self.started or self.status is not None:return 'rejected',None
            snap=self.current()
            if not self.valid() or not source_valid() or snap.binding!=self.before.binding:
                self.status='rejected';return 'rejected',None
            self.started=True;self.source_valid=source_valid
        def alive():return source_valid() and self.valid()
        try:result=fn(alive,*args)
        except Exception:result=('unconfirmed',None)
        if not isinstance(result,tuple) or len(result)!=2:result=('unconfirmed',None)
        with self.lock:
            if self.status is not None:return 'unconfirmed',None
            if not alive():self.status='unknown'
            elif result[0]=='acknowledged':
                track=result[1]
                if isinstance(track,str) and 0<len(track)<=128 and track!=self.before.track and not any(ord(c)<32 for c in track):
                    self.expected_track=track
                else:self.status='unknown'
            elif result[0] in ('rejected','unsupported'):self.status=result[0]
            else:self.status='unknown'
            if self.status is not None:return ('unconfirmed' if self.status=='unknown' else self.status),None
        return result
    def outcome(self,snapshot):
        with self.lock:
            if self.status is not None:return self.status,None
            if not self.valid() or (self.source_valid is not None and not self.source_valid()) or (not self.started and snapshot.binding!=self.before.binding):
                self.status='unknown' if self.started else 'rejected';return self.status,None
            if self.observed_track is not None and snapshot.track!=self.observed_track:
                self.status='unknown';return self.status,None
            if snapshot.track!=self.before.track:self.observed_track=snapshot.track
            if self.expected_track is not None and snapshot.seq>self.before.seq:
                if snapshot.track==self.expected_track:return 'confirmed',snapshot
                if snapshot.binding!=self.before.binding:
                    self.status='unknown';return self.status,None
            return None,None


class RemoteRuntime:
    def __init__(self,url,device_id,credential='',max_volume=80,clock=time.monotonic,previous=None):
        self.client=HttpNatHUDClientBridge(checked_url(url),device_id,credential,None,max_volume=max_volume,timeout=3.)
        self.previous=tuple(previous or ());self.credential_event=None;self.clock=clock;self.stop_event=threading.Event();self.lock=threading.Lock()
        self.snapshot=None;self._publish_snapshot=None;self._transition=None;self.pending=None;self.result=None;self.pair_job=None;self.notice=None;self.sequence=0;self.revoke_requested=False;self._receipt=None
        self.thread=threading.Thread(target=self._run,name='NatHUDRemoteBot',daemon=True);self.thread.start()
    def close(self):
        self.stop_event.set()
        with self.lock:self.pending=None;self.snapshot=None;self._publish_snapshot=None;self.result=None
    def pair(self):
        with self.lock:
            if self.stop_event.is_set() or self.pair_job or self.client.credential:return False
            self.pair_job={'ticket':secrets.token_urlsafe(32),'deadline':self.clock()+300,'code':None}
            return True
    def revoke(self):
        with self.lock:
            if self.stop_event.is_set() or not self.client.credential:return False
            self.revoke_requested=True;self.pending=None;self.snapshot=None;self._publish_snapshot=None;return True
    def exchange(self,snapshot,dispatch,*,correlated=False,transition_dispatch=None):
        # Main GUI thread only. No HTTP, never wait for worker.
        with self.lock:
            if self.stop_event.is_set():return None
            self.sequence+=1
            self.snapshot=replace(snapshot,seq=self.sequence) if snapshot is not None else Snapshot(self.sequence,'idle','idle','idle',frozenset(),title='Нет активного источника')
            transition=getattr(self,'_transition',None)
            observed=self.snapshot
            if transition is None:self._publish_snapshot=observed
            pending=self.pending;self.pending=None
            notice=self.notice;self.notice=None
            blocked=self.revoke_requested
        if transition is not None:
            status,new=transition.outcome(observed)
            if status is not None:
                with self.lock:
                    if not self.stop_event.is_set():
                        self.result=(transition.request_id,status,transition.lease,transition.before.binding,new)
                        self._publish_snapshot=observed
                    self._transition=None
            return notice
        receipt=getattr(self,'_receipt',None)
        if receipt is not None:
            status=receipt.outcome()
            if status is not None:
                with self.lock:
                    if not self.stop_event.is_set():self.result=(receipt.request_id,'unknown' if status=='confirmed' and getattr(receipt,'navigation',False) else status,receipt.lease)
                self._receipt=None
            # Only one broker-delivered command may be in flight. Unexpected new
            # envelopes while a receipt/result is outstanding are not executed.
            if pending:return notice
        if pending:
            env,started,lease=pending
            status='rejected'
            try:
                if not blocked and snapshot is not None and lease and lease==self.client.lease and not self.stop_event.is_set():
                    action,args,remaining=prepare_dispatch(env,snapshot,elapsed_s=max(0.,self.clock()-started),max_volume=self.client.max_volume)
                    if action in ('next','prev') and transition_dispatch is not None:
                        def route_guard():
                            return not self.stop_event.is_set() and not self.revoke_requested and self.client.lease==lease
                        transition=TransitionReceipt(env['id'],lease,observed,self.clock()+max(0.,remaining-.85),lambda:self.snapshot,route_guard,self.clock)
                        if not transition.valid():status='rejected'
                        else:
                            # Hold publication during the navigation; never publish the new
                            # binding before the atomic result transaction. Bounded by TTL.
                            with self.lock:self._transition=transition
                            try:status=transition_dispatch(action,args,snapshot,transition)
                            except Exception:status='unknown'
                            if status=='deferred':return notice
                            with self.lock:self._transition=None
                            if status=='confirmed':status='unknown'
                    elif correlated:
                        # Leave time for the GUI tick and HTTP ACK before server TTL.
                        # If the network is too slow the broker still fails closed.
                        def guard():
                            active=self.snapshot
                            return (not self.stop_event.is_set() and not self.revoke_requested
                                    and self.client.lease==lease and active is not None and active.binding==snapshot.binding
                                    and (action!='set_volume' or args['percent']<=self.client.max_volume))
                        receipt=PlaybackReceipt(env['id'],lease,snapshot.binding,self.clock()+max(0.,remaining-.85),guard,self.clock)
                        receipt.navigation=action in ('next','prev')
                        if not receipt.valid():status='rejected'
                        else:
                            status=dispatch(action,args,snapshot,receipt)
                            if status=='deferred':
                                self._receipt=receipt
                                return notice
                            # A synchronous return is not proof on the correlated path.
                            if status=='confirmed':status='unknown'
                    else:status=dispatch(action,args,snapshot)
                    if status not in ('confirmed','unknown','rejected','failed','unsupported') or (action in ('next','prev') and status=='confirmed'):status='unknown'
            except (Rejected,ValueError,TypeError,KeyError):status='rejected'
            except Exception:status='failed'
            with self.lock:
                if not self.stop_event.is_set():self.result=(env.get('id'),status,lease)
        return notice
    def take_credential_event(self):
        with self.lock:
            result=self.credential_event;self.credential_event=None;return result
    def _note(self,text):
        with self.lock:
            if not self.stop_event.is_set():self.notice=text
    def _pair_step(self,job):
        if self.clock()>=job['deadline']:
            self._note('Срок сопряжения истёк');return False
        path='/api/v1/pair/status' if job['code'] else '/api/v1/pair/request'
        status,data=self.client._http_request('POST',path,{'device_id':self.client.device_id,'ticket':job['ticket']})
        if status!=200 or not isinstance(data,dict):self._note('Сопряжение: запрос отклонён');return False
        if not job['code']:
            code=data.get('code')
            if not isinstance(code,str) or len(code)!=6 or not code.isdigit():self._note('Неверный ответ сопряжения');return False
            with self.lock:job['code']=code
            self._note('Код сопряжения: /pair '+code+' (5 минут)');return True
        if data.get('status')=='approved':
            cred=data.get('credential')
            if isinstance(cred,str) and len(cred)>=32 and not self.stop_event.is_set():
                self.client.credential=cred;self.client.lease=None
                with self.lock:self.credential_event=cred
                self._note('NatHUD Remote: сопряжение выполнено')
            return False
        return True
    def _run(self):
        # Wait in the worker, never in GUI; no overlapping authenticated sessions.
        while any(w.thread.is_alive() for w in self.previous):
            if self.stop_event.wait(.1):return
        self.previous=()
        try:self._loop()
        finally:
            if self.client.lease:
                self.client._http_request('POST','/api/v1/bridge/disconnect',{'device_id':self.client.device_id,'lease':self.client.lease})
    def _loop(self):
        while not self.stop_event.is_set():
            try:
                with self.lock:
                    job=self.pair_job;rev=self.revoke_requested;result=self.result;self.result=None;snap=self._publish_snapshot
                if rev:
                    code,_=self.client._http_request('POST','/api/v1/bridge/revoke',{'device_id':self.client.device_id,'credential':self.client.credential})
                    if code in (200,401):
                        self.client.credential='';self.client.lease=None
                        with self.lock:self.credential_event=''
                        self._note('Привязка отозвана на сервере' if code==200 else 'Сервер не признаёт ключ: локальный ключ сброшен; при необходимости /unpair ID')
                    else:self._note('Отзыв не подтверждён; повторите')
                    with self.lock:self.revoke_requested=False;self.pending=None;self.pair_job=None
                elif job is not None:
                    if not self._pair_step(job):
                        with self.lock:
                            if self.pair_job is job:self.pair_job=None
                elif self.client.credential:
                    if result and result[2]==self.client.lease:
                        if len(result)==5 and result[1]=='confirmed':
                            # New snapshots may arrive between GUI ticks and this worker.
                            # Never commit a destination already superseded locally.
                            if snap is not None and snap.binding==result[4].binding:
                                self.client.commit_transition(result[0],result[2],result[3],result[4])
                            else:self.client._ack(result[0],'unknown')
                        else:self.client._ack(result[0],result[1])
                    if snap is not None and not self.stop_event.is_set():
                        # Heartbeat timestamps are not fresh if GUI stopped. Publish only new sequence.
                        if self.client.current_snapshot is None or snap.seq!=self.client.current_snapshot.seq:
                            if self.client.publish_state(snap) and not self.stop_event.is_set():
                                pending=self.client.poll_envelope()
                                if pending:
                                    with self.lock:
                                        if not self.stop_event.is_set() and not self.revoke_requested:self.pending=pending
            except Exception:
                self._note('NatHUD Remote: ошибка связи')
            self.stop_event.wait(.65)
