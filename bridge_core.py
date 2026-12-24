"""Transport-independent prototype for a NEW NatHUD bot. No production integration.
One event-loop/thread owns the broker. REST/Telegram authentication is external;
owner_id must come from authenticated identity, never from untrusted JSON.
"""
from dataclasses import dataclass, field
from collections import OrderedDict, deque
import math, secrets, time, hmac, threading
from functools import wraps

class Rejected(ValueError): pass

ACTIONS = {'play','pause','next','prev','seek_relative','seek','set_volume','set_mute'}
TERMINAL = {'confirmed','rejected','expired','unknown','failed','unsupported'}

def validate_args(action, args):
    if action not in ACTIONS or not isinstance(args, dict): raise Rejected('invalid action')
    if action in {'play','pause','next','prev'}:
        if args: raise Rejected('unexpected args')
        return {}
    key = {'seek_relative':'delta','seek':'seconds','set_volume':'percent','set_mute':'is_muted'}[action]
    if set(args) != {key}: raise Rejected('invalid args')
    x = args[key]
    if action == 'set_mute':
        if type(x) is not bool: raise Rejected('invalid mute')
    else:
        if type(x) not in (int,float) or (type(x) is float and not math.isfinite(x)):
            raise Rejected('invalid number')
        if action == 'seek_relative' and x not in (-15,-5,5,15): raise Rejected('invalid delta')
        if action == 'seek' and not 0 <= x <= 7*24*3600: raise Rejected('invalid position')
        if action == 'set_volume' and not 0 <= x <= 100: raise Rejected('invalid volume')
    return {key:x}

def ident(x):
    if not isinstance(x,str) or not 1 <= len(x) <= 128 or any(ord(c)<32 for c in x): raise Rejected('invalid identifier')
    return x

@dataclass(frozen=True)
class Snapshot:
    seq:int
    target:str
    session:str
    track:str
    capabilities:frozenset
    title:str=''
    position:float|None=None
    duration:float|None=None
    volume:float|None=None
    def __post_init__(self):
        if type(self.seq) is not int or self.seq < 0: raise Rejected('invalid sequence')
        for x in (self.target,self.session,self.track): ident(x)
        if not isinstance(self.capabilities,frozenset) or not self.capabilities <= ACTIONS: raise Rejected('invalid capabilities')
        if not isinstance(self.title,str) or len(self.title)>512: raise Rejected('invalid title')
        for x,limit in ((self.position,604800),(self.duration,604800),(self.volume,100)):
            if x is not None and (type(x) not in (int,float) or not 0<=x<=limit): raise Rejected('invalid snapshot number')
    @property
    def binding(self): return self.target,self.session,self.track

@dataclass
class Record:
    id:str; binding:tuple; action:str; args:dict; deadline:float
    status:str='queued'

@dataclass
class Device:
    owner:str; credential:str = field(repr=False)
    lease:str = field(default='',repr=False)
    snapshot:Snapshot|None=None
    seen:float=-float('inf')
    records:OrderedDict=field(default_factory=OrderedDict)
    queue:deque=field(default_factory=deque)
    inflight:str|None=None

def locked(fn):
    @wraps(fn)
    def safe(self,*args,**kwargs):
        with self._lock:
            return fn(self,*args,**kwargs)
    return safe

class Broker:
    """In-memory, bounded, no automatic replay of delivered commands.
    Single owner loop only. Authenticated reconnect invalidates old leases/commands.
    """
    def __init__(self, clock=time.monotonic, heartbeat=12, ttl=5, max_pending=8, max_history=128, history_ttl=120):
        self.clock=clock; self.heartbeat=heartbeat; self.ttl=ttl
        self._lock=threading.RLock()
        self.max_pending=max_pending; self.max_history=max_history; self.history_ttl=history_ttl; self.devices={}
        if not (0<ttl<=heartbeat and 0<max_pending<max_history and history_ttl>=ttl): raise ValueError('invalid limits')
    @locked
    def register(self, device, owner, credential):
        ident(device); ident(owner)
        if device in self.devices or not isinstance(credential,str) or len(credential)<32 or len(credential)>512: raise Rejected('invalid registration')
        self.devices[device]=Device(owner,credential)
    @locked
    def owner_of(self, device):
        return self.devices[device].owner if device in self.devices else None
    @locked
    def owned_devices(self, owner):
        return tuple(dev for dev,d in self.devices.items() if d.owner==owner)
    @locked
    def revoke(self, device, credential):
        d=self._device(device)
        if not self._equal(d.credential,credential): raise Rejected('not authorized')
        self._invalidate(d)
        del self.devices[device]
    @locked
    def disconnect(self,device,lease):
        d=self._lease(device,lease);self._invalidate(d);d.snapshot=None;d.seen=-float('inf');d.lease=''
    @locked
    def revoke_owner(self,owner,device):
        d=self._owner(owner,device);self._invalidate(d);del self.devices[device]
    def _device(self,device):
        if device not in self.devices: raise Rejected('not authorized')
        return self.devices[device]
    def _owner(self,owner,device):
        d=self._device(device)
        if d.owner!=owner: raise Rejected('not authorized')
        return d
    @staticmethod
    def _equal(expected,received):
        return isinstance(received,str) and bool(expected) and hmac.compare_digest(expected.encode(),received.encode())
    def _lease(self,device,lease):
        d=self._device(device)
        if not self._equal(d.lease,lease): raise Rejected('not authorized')
        return d
    def _invalidate(self,d):
        for r in d.records.values():
            if r.status=='queued': r.status='rejected'
            elif r.status=='delivered': r.status='unknown'
        d.queue.clear(); d.inflight=None
    @locked
    def connect(self,device,credential):
        d=self._device(device)
        if not self._equal(d.credential,credential): raise Rejected('not authorized')
        self._invalidate(d); d.snapshot=None; d.seen=-float('inf'); d.lease=secrets.token_urlsafe(32)
        return d.lease
    def _online(self,d): return d.snapshot is not None and self.clock()-d.seen<self.heartbeat
    def _expire(self,d):
        now=self.clock()
        for r in d.records.values():
            if r.status=='queued' and now>=r.deadline: r.status='expired'
            elif r.status=='delivered' and now>=r.deadline:
                r.status='unknown'
                if d.inflight==r.id:d.inflight=None
        d.queue=deque(i for i in d.queue if d.records[i].status=='queued')
        if not self._online(d): self._invalidate(d)
        # Bounded idempotency window; the HTTP/Telegram adapter MUST reject expired actions.
        for i,r in tuple(d.records.items()):
            if r.status in TERMINAL and now>=r.deadline+self.history_ttl: del d.records[i]
    @locked
    def publish(self,device,lease,snapshot):
        d=self._lease(device,lease)
        if not isinstance(snapshot,Snapshot): raise Rejected('invalid snapshot')
        if d.snapshot and snapshot.seq<=d.snapshot.seq: raise Rejected('stale snapshot')
        self._expire(d)
        if d.snapshot and d.snapshot.binding!=snapshot.binding: self._invalidate(d)
        d.snapshot=snapshot; d.seen=self.clock()
    @locked
    def view(self,owner,device):
        d=self._owner(owner,device); self._expire(d)
        return d.snapshot if self._online(d) else None
    @locked
    def submit(self,owner,device,request_id,binding,action,args):
        d=self._owner(owner,device); ident(request_id); args=validate_args(action,args)
        self._expire(d)
        if request_id in d.records:
            r=d.records[request_id]
            if (r.binding,r.action,r.args)!=(binding,action,args): raise Rejected('request id collision')
            return r.status
        if not self._online(d) or d.snapshot.binding!=binding: raise Rejected('offline or stale target')
        if action not in d.snapshot.capabilities: raise Rejected('unsupported')
        if action=='seek' and d.snapshot.duration is not None and args['seconds']>d.snapshot.duration: raise Rejected('outside media')
        if sum(r.status in {'queued','delivered'} for r in d.records.values())>=self.max_pending: raise Rejected('queue full')
        if len(d.records)>=self.max_history:
            # No eviction of recent ids: backpressure instead.
            raise Rejected('history full; retry later with a new action')
        r=Record(request_id,binding,action,args,self.clock()+self.ttl)
        d.records[request_id]=r; d.queue.append(request_id); return r.status
    @locked
    def poll(self,device,lease):
        d=self._lease(device,lease); self._expire(d)
        if not self._online(d) or d.inflight: return None
        while d.queue:
            r=d.records[d.queue.popleft()]
            if r.status!='queued': continue
            if d.snapshot.binding!=r.binding or r.action not in d.snapshot.capabilities:
                r.status='rejected'; continue
            r.status='delivered'; d.inflight=r.id
            return {'id':r.id,'binding':r.binding,'action':r.action,'args':dict(r.args),'ttl_s':max(0,r.deadline-self.clock())}
        return None
    @locked
    def ack(self,device,lease,request_id,status):
        d=self._lease(device,lease); self._expire(d)
        if status not in {'confirmed','rejected','unknown','failed','unsupported'}: raise Rejected('invalid result')
        r=d.records.get(request_id)
        if r is None or r.status!='delivered' or d.inflight!=request_id: raise Rejected('stale result')
        # A generic ACK cannot establish a track transition. Older clients
        # may still send it; terminate conservatively instead of wedging the queue.
        r.status='unknown' if status=='confirmed' and r.action in ('next','prev') else status
        d.inflight=None
    @locked
    def ack_transition(self,device,lease,request_id,before,snapshot):
        """Atomically confirm one delivered navigation and publish its new binding.

        The authenticated HUD must provide backend-verified transition evidence;
        this broker checks authorization, ordering and stable source identity.
        No ordinary publish is allowed to rescue an already invalidated command.
        """
        d=self._lease(device,lease); self._expire(d)
        r=d.records.get(ident(request_id))
        if r is None or r.status!='delivered' or d.inflight!=request_id or r.action not in ('next','prev'):
            raise Rejected('stale or non-navigation result')
        if not isinstance(before,(list,tuple)) or tuple(before)!=r.binding or not isinstance(snapshot,Snapshot):
            raise Rejected('invalid transition evidence')
        if not self._online(d) or d.snapshot.binding!=r.binding or r.action not in d.snapshot.capabilities:
            raise Rejected('stale transition source')
        if snapshot.seq<=d.snapshot.seq or snapshot.binding[:2]!=r.binding[:2] or snapshot.track==r.binding[2]:
            raise Rejected('invalid transition destination')
        # Under the same lock: no observer or poll can see a half-committed state.
        r.status='confirmed'
        self._invalidate(d)
        d.snapshot=snapshot; d.seen=self.clock()
    @locked
    def status(self,owner,device,request_id):
        d=self._owner(owner,device); self._expire(d)
        return d.records[request_id].status if request_id in d.records else None


def prepare_dispatch(envelope, current:Snapshot, *, elapsed_s=0, max_volume=100):
    """Preflight immediately before actual HUD dispatch, not a transport driver.
    elapsed_s includes measured transport/queue delay, from local monotonic clock.
    Caller owns serialization, final target/epoch validation and operation timeout.
    """
    if not isinstance(envelope,dict) or set(envelope)!={'id','binding','action','args','ttl_s'}: raise Rejected('bad envelope')
    ident(envelope['id'])
    ttl=envelope['ttl_s']
    if type(ttl) not in (int,float) or type(elapsed_s) not in (int,float) or not 0<=elapsed_s<ttl<=60: raise Rejected('expired')
    binding=envelope['binding']
    if not isinstance(binding,(tuple,list)) or tuple(binding)!=current.binding: raise Rejected('stale binding')
    action=envelope['action']; args=validate_args(action,envelope['args'])
    if action not in current.capabilities: raise Rejected('unsupported')
    if action=='set_volume':
        if type(max_volume) not in (int,float) or not 0<=max_volume<=100 or args['percent']>max_volume: raise Rejected('volume limit')
    if action=='seek_relative':
        if current.position is None or current.duration is None or current.duration<=0: raise Rejected('unknown position')
        if 'seek' not in current.capabilities: raise Rejected('absolute seek unavailable')
        action='seek'; args={'seconds':min(current.duration,max(0,current.position+args['delta']))}
    if action=='seek' and (current.duration is None or args['seconds']>current.duration):raise Rejected('unknown or outside media')
    return action,args,ttl-elapsed_s
