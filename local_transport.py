"""Bounded serial local command execution. No GUI references in worker code.
A target is captured on submit, invalidated on selection/track changes; a command
already inside an OS call cannot be recalled. Never retry or retarget it.
"""
from collections import deque
from dataclasses import dataclass
import threading, time, math, logging
from recovery_metrics import TimingWindow

@dataclass(frozen=True)
class Result:
    token: int
    target: object
    kind: str
    status: str
    value: object = None

class SerialTransport:
    def __init__(self, capacity=24, clock=time.monotonic, on_result=None, relative_coalesce=0.045):
        self.capacity=capacity; self.clock=clock
        self._on_result=on_result; self._relative_coalesce=max(0.0,float(relative_coalesce))
        self.cv=threading.Condition(); self.jobs=deque(); self.results=deque(maxlen=capacity*2)
        self.token=0; self.target=None; self.closed=False; self.thread=None; self._active=None
        self.queue_timings=TimingWindow();self.execution_timings=TimingWindow()
    def select(self,target):
        with self.cv:
            if target!=self.target:
                self.target=target; self.token+=1; self.jobs.clear(); self.results.clear()
            return self.token
    @staticmethod
    def _same_argument(a,b):
        # StampedMpv views are recreated at each gesture; compare exact
        # underlying owner + stamp. Other arguments keep normal equality.
        if type(a) is type(b) and hasattr(a,'client') and hasattr(a,'stamp'):
            return a.client is b.client and a.stamp==b.stamp
        return a==b

    def submit(self,target,kind,fn,*args,ttl=4.,replace_pending=False, delta_index=None):
        with self.cv:
            if self.closed or target is None or self.target!=target:return False
            # Only explicitly opted-in absolute UI writes, and only adjacent
            # pending writes to the same lane. Never reorder mute/next/remote ACKs.
            now=self.clock()
            relative = kind in ('volume_delta','seek_delta')
            if not finite(ttl):return False
            # A plain scalar delta is unambiguous, including direct submissions.
            # Multi-argument operations must declare their value position; do not
            # guess it from port numbers, process IDs or an opaque receipt.
            if relative and delta_index is None and len(args)==1:
                delta_index=0
            if relative and (type(delta_index) is not int or not 0<=delta_index<len(args)
                             or not finite(args[delta_index])):return False
            if not relative and delta_index is not None:return False
            ready=now+self._relative_coalesce if relative else now
            item=(self.token,target,kind,fn,args,now+ttl,now,bool(replace_pending),delta_index,ready)
            if relative and self.jobs:
                tail=self.jobs[-1]
                # Same-direction deltas only: opposite signs must retain clamp order.
                if (tail[:4]==item[:4] and tail[8]==delta_index and now<tail[5] and now<item[5]
                        and len(tail[4])==len(args) and all(self._same_argument(a,b)
                            for i,(a,b) in enumerate(zip(tail[4],args)) if i!=delta_index)):
                    old,new=tail[4][delta_index],args[delta_index]
                    if old*new>0:
                        merged=list(args);merged[delta_index]=old+new
                        if finite(merged[delta_index]):
                            self.jobs[-1]=tail[:4]+(tuple(merged),min(tail[5],item[5]))+tail[6:]
                            self.cv.notify();return True
            if replace_pending and kind in ('volume','seek') and self.jobs and self.jobs[-1][:4]==item[:4] and self.jobs[-1][7]:
                self.jobs[-1]=item;self.cv.notify();return True
            if len(self.jobs)>=self.capacity:return False
            self.jobs.append(item)
            if self.thread is None or not self.thread.is_alive():
                self.thread=threading.Thread(target=self._run,name='NatHUD local transport',daemon=True);self.thread.start()
            self.cv.notify();return True
    def has_pending(self,*kinds):
        with self.cv:
            if self._active is not None and self._active[0]==self.token and self._active[1] in kinds:return True
            return any(item[2] in kinds for item in self.jobs) or any(r.kind in kinds for r in self.results)
    def valid(self,token,target):
        with self.cv:return not self.closed and token==self.token and target==self.target
    def _run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.jobs)
                if self.closed:return
                if self.jobs[0][9]>self.clock():
                    self.cv.wait(timeout=min(max(.005,self._relative_coalesce),self.jobs[0][9]-self.clock()))
                    continue
                token,target,kind,fn,args,deadline,enqueued,_replace,_delta,_ready=self.jobs.popleft()
                self._active=(token,kind)
            try:
                if not self.valid(token,target):continue
                started=self.clock()
                self.queue_timings.record(started-enqueued)
                if started>=deadline: outcome=('timeout',None)
                else:
                    try:
                        outcome=fn(lambda:self.valid(token,target) and self.clock()<deadline,*args)
                        if not isinstance(outcome,tuple) or len(outcome)!=2 or not isinstance(outcome[0],str):
                            outcome=('error',None)
                    except Exception as exc:
                        logging.getLogger('NatHUD').warning('Local command %s failed: %s',kind,type(exc).__name__)
                        outcome=('error',None)
                self.execution_timings.record(self.clock()-started)
                notify_cb=False
                with self.cv:
                    if not self.closed and token==self.token and target==self.target:
                        self.results.append(Result(token,target,kind,*outcome))
                        notify_cb=True
            finally:
                with self.cv:
                    if self._active==(token,kind):self._active=None
            if notify_cb and self._on_result is not None:
                try:self._on_result()
                except Exception:pass
    def take(self):
        with self.cv:
            out=list(self.results);self.results.clear();return out
    def close(self):
        with self.cv:
            self.closed=True;self.token+=1;self.jobs.clear();self.results.clear();self.cv.notify_all()


def finite(v):
    try:return not isinstance(v,bool) and isinstance(v,(int,float)) and math.isfinite(v)
    except OverflowError:return False


def mpv_operation(valid,mpv,target,kind,value=None):
    """Each operation is pinned to the actual IPC endpoint, not glob-first.
    Relative operations use fresh backend state, not the GUI poll cache.
    """
    pipe,path=target
    if not valid() or not pipe or not path or mpv._pipe()!=pipe:return 'rejected',None
    if mpv.get('path',pipe_path=pipe)!=path or not valid():return 'rejected',None
    def get(prop):return mpv.get(prop,pipe_path=pipe)
    def same_target():return valid() and mpv._pipe()==pipe and get('path')==path and valid()
    def send(cmd):return same_target() and mpv.send(cmd,pipe_path=pipe) is not None
    if kind in ('volume','volume_delta'):
        cur=get('volume')
        if not finite(value):return 'rejected',None
        if not finite(cur):return 'unavailable_before_write',None
        if mpv._pipe()!=pipe or get('path')!=path or not valid():return 'rejected',None
        target=max(0,min(100,round(cur+value if kind=='volume_delta' else value)))
        if not send(['set_property','volume',target]):return 'error',None
        val=get('volume')
        return ('acknowledged',round(val)) if finite(val) and abs(val-target)<=1 and mpv._pipe()==pipe and get('path')==path and valid() else ('unconfirmed',None)
    if kind in ('mute','mute_set'):
        cur=get('mute')
        if not isinstance(cur,bool):return 'rejected',None
        desired=not cur if kind=='mute' else value
        if not isinstance(desired,bool):return 'rejected',None
        if not send(['set_property','mute',desired]):return 'error',None
        val=get('mute');return ('acknowledged',val) if val is desired and same_target() else ('unconfirmed',None)
    if kind=='pause_set':
        if not isinstance(value,bool):return 'rejected',None
        if not send(['set_property','pause',value]):return 'error',None
        return ('acknowledged',value) if get('pause') is value and same_target() else ('unconfirmed',None)
    if kind=='toggle':
        before=get('pause')
        if type(before) is not bool:return 'unavailable_before_write',None
        desired=not before
        if not send(['set_property','pause',desired]):return 'error',None
        val=get('pause')
        return ('acknowledged',val) if val is desired and same_target() else ('unconfirmed',None)
    if kind in ('seek','seek_delta'):
        duration=get('duration');pos=get('time-pos') if kind=='seek_delta' else 0
        if not finite(duration) or duration<=0 or not finite(pos) or not finite(value):return 'rejected',None
        sec=max(0.,min(duration,pos+value if kind=='seek_delta' else value))
        if get('path')!=path or not valid():return 'rejected',None
        if not send(['set_property','time-pos',sec]):return 'error',None
        until=time.monotonic()+.4
        while valid() and time.monotonic()<until:
            if mpv._pipe()!=pipe or get('path')!=path:return 'unconfirmed',None
            actual=get('time-pos')
            if finite(actual) and abs(actual-sec)<=1.5 and valid() and get('path')==path:
                return 'acknowledged',sec
            time.sleep(.035)
        return 'unconfirmed',None
    if kind=='speed':
        if not finite(value) or not .25<=value<=3:return 'rejected',None
        if not send(['set_property','speed',value]):return 'error',None
        actual=get('speed')
        return ('acknowledged',actual) if finite(actual) and abs(actual-value)<.01 and same_target() else ('unconfirmed',None)
    if kind=='pitch_correction':
        if type(value) is not bool:return 'rejected',None
        if not send(['set_property','audio-pitch-correction',value]):return 'error',None
        actual=get('audio-pitch-correction')
        return ('acknowledged',actual) if actual is value and same_target() else ('unconfirmed',None)
    if kind=='repeat':
        if value not in ('track','playlist','off'):return 'rejected',None
        file_goal='inf' if value=='track' else 'no'
        list_goal='inf' if value=='playlist' else 'no'
        if not send(['set_property','loop-file',file_goal]):return 'error',None
        if not send(['set_property','loop-playlist',list_goal]):return 'unconfirmed',None
        actual_file,actual_list=get('loop-file'),get('loop-playlist')
        def matches(actual,goal):
            return actual==goal or (goal=='no' and actual is False)
        return ('acknowledged',value) if matches(actual_file,file_goal) and matches(actual_list,list_goal) and same_target() else ('unconfirmed',None)
    return 'unsupported',None


def remote_mpv_operation(valid,mpv,target,kind,value):
    """Addressed MPV command + backend readback, only for the Remote Bot.
    The MPV controller verifies request_id before returning a JSON response.
    A write with no success response or missing readback never confirms.
    """
    pipe,path=target
    if not pipe or not path:return 'rejected',None
    def same_target():
        return valid() and mpv._pipe()==pipe and mpv.get('path',pipe_path=pipe)==path and valid()
    if not same_target():return 'rejected',None
    if kind in ('pause_set','mute_set'):
        if type(value) is not bool:return 'rejected',None
        prop='pause' if kind=='pause_set' else 'mute';goal=value
        matches=lambda actual:actual is goal
    elif kind=='volume':
        if not finite(value) or not 0<=value<=100:return 'rejected',None
        prop='volume';goal=value
        matches=lambda actual:finite(actual) and abs(actual-goal)<=1
    elif kind=='seek':
        duration=mpv.get('duration',pipe_path=pipe)
        if not finite(duration) or not finite(value) or not 0<=value<=duration or duration<=0:return 'rejected',None
        prop='time-pos';goal=value
        matches=lambda actual:finite(actual) and abs(actual-goal)<=1.5
    else:return 'unsupported',None
    if not same_target():return 'rejected',None
    reply=mpv.send(['set_property',prop,goal],pipe_path=pipe)
    if not isinstance(reply,dict) or reply.get('error')!='success':return 'unconfirmed',None
    # Read after the correlated success, allowing a short asynchronous settle.
    # Check identity both before and after the read; do not retarget or retry.
    until=time.monotonic()+.65
    while same_target() and time.monotonic()<until:
        actual=mpv.get(prop,pipe_path=pipe)
        if matches(actual) and same_target():return 'acknowledged',actual
        time.sleep(.035)
    return 'unconfirmed',None


class WheelSteps:
    """Accumulate partial detents per gesture. Never carry a remainder across modes."""
    def __init__(self):self.action=None;self.remainder=0
    def feed(self,action,angle,pixels=0):
        if action!=self.action:self.action=action;self.remainder=0
        if action is None:return 0
        # Pixel-only scrolling is mapped conservatively to a 40px detent.
        delta=angle if angle else pixels*3
        self.remainder+=delta
        n=math.trunc(self.remainder/120);self.remainder-=n*120
        return max(-12,min(12,n))


class RelativeIntent:
    """Short-lived accumulation for absolute-only backends. Scope includes track/session.
    A late/stale read never causes successive wheel events to undo each other.
    Caller resets on explicit absolute commands, source changes, failures.
    """
    def __init__(self,clock=time.monotonic,ttl=1.5):self.clock=clock;self.ttl=ttl;self.data={}
    def clear(self):self.data.clear()
    def step(self,scope,kind,current,delta,maximum):
        if scope is None or not all(finite(x) for x in (current,delta,maximum)) or maximum<=0:return None
        key=(scope,kind);now=self.clock(); prior=self.data.get(key)
        base=prior[0] if prior and now-prior[1]<self.ttl else current
        val=max(0,min(maximum,base+delta));self.data={k:v for k,v in self.data.items() if now-v[1]<self.ttl};self.data[key]=(val,now);return val


def mixer_operation(valid,kind,value,read_volume,set_volume,read_mute,toggle_mute):
    if not valid():return 'rejected',None
    if kind=='mute_set':return 'unsupported',None
    if kind=='mute':
        value=toggle_mute();return ('acknowledged',value) if isinstance(value,bool) else ('error',None)
    cur=read_volume() if kind=='volume_delta' else 0
    if not finite(cur) or not finite(value) or not valid():return 'rejected',None
    target=max(0,min(100,round(cur+value if kind=='volume_delta' else value)))
    reading=set_volume(target/100.)
    return ('acknowledged',reading) if finite(reading) and abs(reading-target)<=1 else ('error',None)


def probe_mpv_navigation(valid,mpv,target,direction,*,settle=.9,expected_entry_id=None):
    """Backend-only transition evidence for a genuine multi-entry MPV playlist.

    NOT connected to Remote Bot yet: caller must use a stable source-only guard
    after dispatch, and commit the exact new binding atomically at the broker.
    Feishin-managed queues may contain only one MPV entry; never fall back.
    """
    pipe,path=target
    if direction not in ('next','prev') or not pipe or not path:return 'rejected',None
    def alive():return valid() and mpv._pipe()==pipe and valid()
    def read():
        if not alive():return None
        entries=mpv.get('playlist',pipe_path=pipe)
        if not isinstance(entries,list) or not 2<=len(entries)<=10000:return None
        ids=[e.get('id') if isinstance(e,dict) else None for e in entries]
        if any(type(i) is not int or i<0 for i in ids) or len(set(ids))!=len(ids):return None
        pos=mpv.get('playlist-pos',pipe_path=pipe)
        current=mpv.get('path',pipe_path=pipe)
        # Fail closed on partially loaded, inconsistent or stale playlist data.
        if type(pos) is not int or not 0<=pos<len(entries) or entries[pos].get('playing') is not True or not current:return None
        if mpv.get('playlist-pos',pipe_path=pipe)!=pos or not alive():return None
        return tuple(ids),pos,current
    before=read()
    if before is None or before[2]!=path:return 'rejected',None
    ids,pos,_=before
    if expected_entry_id is not None and (type(expected_entry_id) is not int or ids[pos]!=expected_entry_id):
        return 'rejected',None
    want=pos+(1 if direction=='next' else -1)
    if not 0<=want<len(ids):return 'unsupported',None
    if read()!=before or not alive():return 'rejected',None
    reply=mpv.send(['playlist-next' if direction=='next' else 'playlist-prev','weak'],pipe_path=pipe)
    if not isinstance(reply,dict) or reply.get('error')!='success':return 'unconfirmed',None
    until=time.monotonic()+settle
    while time.monotonic()<until and alive():
        after=read()
        if after is not None:
            if after[0]!=ids:return 'unconfirmed',None
            if after[1]==want and read()==after and alive():
                return 'acknowledged',{'entry_id':ids[want],'position':want,'path':after[2]}
            if after[1]!=pos:return 'unconfirmed',None
        time.sleep(.035)
    return 'unconfirmed',None
