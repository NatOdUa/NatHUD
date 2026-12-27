"""Opt-in authenticated loopback mailbox. No listener until start()."""
import json, math, secrets, threading, time, os, base64, binascii
from recovery_logging import safe_failure
from native_sessions import NativeSessions, canonical_origin, token_matches, valid_epoch
from http.server import BaseHTTPRequestHandler, HTTPServer
from network_media.models import validate_command_args

PORT = 51839
TARGET = 'browser:paired-tab'
ACTIONS = {'play','pause','play_pause','next','prev','seek','set_volume','set_mute','adjust_volume','adjust_seek','set_repeat','set_speed','set_like','set_dislike'}
READBACK_ACTIONS = frozenset(('play','pause','seek','set_volume','set_mute','set_repeat','set_speed'))
VALID_SITES = frozenset(('youtube','ytm','spotify','deezer','soundcloud','yandex','apple','twitch','tidal','vk','generic'))

def readback_matches(command, state):
    # A second, fresh DOM state from the same document/track, not a click ACK.
    if state.get('protocol') != 2 or not isinstance(state.get('seeking'),bool) or state['session'] != command['session'] or state['track'] != command['track']:
        return False
    action, args = command['action'], command['args']
    if action in ('play','pause'):return state['playing'] is (action=='play')
    if action=='set_mute':return state['muted'] is args['is_muted']
    if action=='set_like':return state.get('liked') is args['liked']
    if action=='set_dislike':return state.get('disliked') is args['disliked']
    if action=='set_repeat':return state.get('loop') is args['enabled']
    if action=='set_speed':return number(state.get('speed'),0.25,4.0) and abs(state['speed']-args['speed'])<=0.05
    if action=='set_volume':return abs(state['volume']-args['percent'])<=1
    if action=='seek':
        return state.get('seeking') is False and abs(state['position']-args['seconds'])<=1.5
    if action=='play_pause':return type(command.get('before_playing')) is bool and state['playing'] is not command['before_playing']
    if action=='adjust_volume' and number(command.get('before_volume'),0,100):
        return abs(state['volume']-max(0,min(100,command['before_volume']+args['delta'])))<=1
    if action=='adjust_seek' and number(command.get('before_position'),0,864000) and number(command.get('before_duration'),.001,864000):
        goal=max(0,min(command['before_duration'],command['before_position']+args['delta']))
        return state.get('seeking') is False and abs(state['position']-goal)<=2
    return False


def decode_tab_artwork(state):
    """A tiny JPEG from the paired document, not a URL or an arbitrary file."""
    encoded=state.get('artwork')
    if (not state.get('track','').startswith('html:') or state.get('protocol')!=2
            or not isinstance(encoded,str) or not 4<=len(encoded)<=8192):
        return None
    try:
        data=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):
        return None
    return data if data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9') else None


def number(v, lo, hi):
    # Check range first: huge JSON integers must not raise OverflowError.
    return not isinstance(v, bool) and isinstance(v,(int,float)) and lo <= v <= hi and math.isfinite(v)

class PairingExhausted(ValueError):pass

class Mailbox:
    def __init__(self, clock=time.monotonic):
        self.clock=clock; self.lock=threading.RLock(); self.state=None; self.seen=0.; self.pending={}; self.results={}
        self.token=secrets.token_urlsafe(32); self.enabled=True; self.retired_sessions=set()
        self.native=NativeSessions(clock)
        self.native_disabled=False
    def issue_native_grant(self, origin=None):
        with self.lock:
            return self.native.issue(origin) if self.enabled and not self.native_disabled else None

    def revoke_native_pairing(self):
        """Invalidate native leases without disrupting a separately manual paired tab."""
        with self.lock:
            active = self.native.active is not None
            self.native.revoke()
            if active:
                self.cancel(); self.state=None; self.seen=0.; self.retired_sessions.clear()

    def discard_native_grant(self, token):
        with self.lock:
            if self.native.grant and token_matches(token,self.native.grant[0]):self.native.grant=None

    def native_grant_is_current(self, token):
        with self.lock:
            grant=self.native.grant
            return bool(grant and token_matches(token,grant[0]) and self.clock()<grant[1])

    def issue_manual_code(self):
        """Explicit user action: retire the old manual code and manual session."""
        with self.lock:
            if not self.enabled:return None
            self._expire_native()
            self.token=secrets.token_urlsafe(32)
            self.native.grant=None
            if not self.native.active:
                self.cancel();self.state=None;self.seen=0.;self.retired_sessions.clear()
            return self.token

    def redeem_native_grant(self, grant, origin, epoch):
        with self.lock:
            if not self.enabled:return None
            if self.native_disabled:return None
            token=self.native.redeem(grant,origin,epoch)
            if token:
                # An old manual extension must not take over a newly native-paired tab.
                self.token=secrets.token_urlsafe(32)
                self.cancel();self.state=None;self.seen=0.;self.retired_sessions.clear()
            return token

    def _expire_native(self):
        # Called with the mailbox lock. Never expose stale leased state or
        # leave a command eligible after the authorization itself has expired.
        if self.native.expire():
            self.cancel()
            self.state=None
            self.seen=0.
            self.retired_sessions.clear()

    def authorize_exchange(self, token, origin, session):
        # Manual code remains a deliberate local fallback. Native sessions may
        # only claim their own epoch AND origin; a manual code supersedes native
        # pairing but an expired/revoked native token never becomes a manual code.
        self._expire_native()
        if not self.enabled:return False
        if self.native.authorized(token,origin,session):return True
        if token_matches(token,self.token):
            if self.native.active:
                self.native.revoke();self.cancel();self.state=None;self.seen=0.
                self.retired_sessions.clear()
            return True
        return False

    def disconnect(self, token, origin, epoch):
        with self.lock:
            self._expire_native()
            if not self.enabled or not valid_epoch(epoch):return False
            if self.native.authorized(token,origin,epoch+':disconnect'):
                self.native.revoke()
            elif token_matches(token,self.token):
                if self.state and not self.state['session'].startswith(epoch+':'):return False
                self.token=secrets.token_urlsafe(32)
            else:return False
            self.native.grant=None
            self.cancel();self.state=None;self.seen=0.;self.retired_sessions.clear()
            return True

    def _purge(self):
        self._expire_native()
        now=self.clock()
        for k, c in list(self.pending.items()):
            if now >= c['deadline']:
                self.pending.pop(k); self.results[k]=((('timeout',None) if c.get('transition') else 'timeout'),now)
        for k, (_,at) in list(self.results.items()):
            if now-at>15: self.results.pop(k,None)
    def snapshot(self):
        with self.lock:
            self._expire_native()
            return dict(self.state, _observed_at=self.seen) if self.enabled and self.state and self.clock()-self.seen<=3 else None
    def submit(self, cid, owner, action, args, session, deadline, expected_track=None, guard=None, *, liveness=None, aggregate=False):
        with self.lock:
            self._purge(); s=self.snapshot()
            if not s or s['session']!=session or (expected_track is not None and s['track']!=expected_track) or len(self.pending)>=16 or cid in self.pending or cid in self.results: return False
            if action not in ACTIONS or action not in s['actions'] or not isinstance(args,dict) or validate_command_args(action,args): return False
            if liveness is not None and not liveness():return False
            # Large coalesced GUI gestures are converted to a bounded absolute
            # command using the fresh exchange state, not a stale HUD cache.
            if action in ('adjust_volume','adjust_seek'):
                limit=20 if action=='adjust_volume' else 60
                max_delta=(100 if action=='adjust_volume' else 864000) if aggregate else limit
                if not number(args.get('delta'),-max_delta,max_delta):return False
                if abs(args['delta'])>limit and ('set_volume' if action=='adjust_volume' else 'seek') not in s['actions']:return False
            # The local HUD command path has no transition receipt. Never issue
            # navigation when the paired page is ad-playing or cannot prove a
            # stable video identity (protocol 1). The Telegram path uses the
            # stricter submit_transition() with correlated destination readback.
            if action in ('next','prev','seek','adjust_seek','set_like','set_dislike') and s.get('protocol')!=2: return False
            if action=='set_like' and type(s.get('liked')) is not bool:return False
            if action=='set_dislike' and type(s.get('disliked')) is not bool:return False
            if self.clock() >= deadline: return False
            if guard is not None and (not guard() or action not in READBACK_ACTIONS or s.get('protocol')!=2):return False
            self.pending[cid]=dict(id=cid,owner=owner,action=action,args=dict(args),session=session,track=s['track'],deadline=min(deadline,self.clock()+4),sent=False,guard=guard,liveness=liveness)
            return True
    def submit_transition(self, cid, owner, action, session, track, deadline, guard):
        """One-shot, same-document YouTube Next/Prev. Track identity must change.

        The normal command contract deliberately rejects a changed track; a
        navigation receipt is the only opt-in exception, and still requires a
        fresh, correlated readback from the paired document.
        """
        with self.lock:
            self._purge(); s=self.snapshot()
            if (not s or action not in ('next','prev') or action not in s['actions']
                    or s.get('protocol')!=2 or s['session']!=session or s['track']!=track
                    or self.clock()>=deadline or len(self.pending)>=16 or cid in self.pending
                    or cid in self.results or self.pending or not callable(guard) or not guard()):
                return False
            self.pending[cid]=dict(id=cid,owner=owner,action=action,args={},
                                   session=session,track=track,deadline=min(deadline,self.clock()+4),
                                   sent=False,guard=guard,transition=True)
            return True
    def take_transition_result(self,cid):
        with self.lock:
            self._purge(); item=self.results.pop(cid,None)
            return item[0] if item and isinstance(item[0],tuple) and len(item[0])==2 else None
    def cancel_transition(self,cid):
        with self.lock:
            c=self.pending.pop(cid,None)
            if c and c.get('transition'):self.results[cid]=(('cancelled',None),self.clock())
    def claim(self,cid,session,track):
        # A delivered command is not yet permission to mutate the document.
        # Revalidate scope just before the extension begins its DOM operation.
        with self.lock:
            self._purge()
            s=self.snapshot(); c=self.pending.get(cid)
            if not s or not c or not c.get('sent') or not c.get('claim_required') or c.get('claimed'):
                return False
            if c['session']!=session or c['track']!=track or s['session']!=session or s['track']!=track:
                return False
            if (c.get('liveness') is not None and not c['liveness']()) or (c.get('guard') is not None and not c['guard']()):
                self.cancel(c['owner'])
                return False
            if c['action'] not in s['actions'] or self.clock()>=c['deadline']:return False
            c['claimed']=True
            return True

    def take_result(self,cid):
        with self.lock:
            self._purge(); item=self.results.pop(cid,None); return item[0] if item else None
    def cancel(self,owner=None):
        with self.lock:
            for k,c in list(self.pending.items()):
                if owner is None or c['owner']==owner:
                    self.pending.pop(k); self.results[k]=((('cancelled',None) if c.get('transition') else 'cancelled'),self.clock())
    def exchange(self, data):
        if not isinstance(data,dict): raise ValueError('bad data')
        s=data.get('state')
        if not isinstance(s,dict): raise ValueError('bad state')
        for k in ('session','track','title'):
            if not isinstance(s.get(k),str) or not s[k] or len(s[k])>512: raise ValueError('bad identity')
        if not isinstance(s.get('playing'),bool) or not isinstance(s.get('muted'),bool): raise ValueError('bad playback')
        if not number(s.get('volume'),0,100) or not number(s.get('position'),0,864000): raise ValueError('bad media value')
        if s.get('duration') is not None and not number(s['duration'],0,864000): raise ValueError('bad duration')
        caps=s.get('actions');
        if not isinstance(caps,list) or len(caps)>len(ACTIONS) or any(not isinstance(a,str) or a not in ACTIONS for a in caps): raise ValueError('bad actions')
        with self.lock:
            self._purge()
            if not self.enabled: raise ValueError('disabled')
            if s['session'] in self.retired_sessions: raise ValueError('retired session')
            if self.state and self.state['session'] != s['session']:
                if len(self.retired_sessions) >= 256:
                    self.token=secrets.token_urlsafe(32)
                    self.native.revoke();self.native.grant=None
                    self.cancel();self.state=None;self.seen=0.;self.retired_sessions.clear()
                    raise PairingExhausted('re-pair required')
                self.retired_sessions.add(self.state['session'])
            ack=data.get('ack')
            if isinstance(ack,dict) and isinstance(ack.get('id'),str):
                c=self.pending.get(ack['id'])
                if c and c['sent'] and c['session']==s['session'] and ack.get('status') in ('acknowledged','unsupported','rejected','error'):
                    status=ack['status']
                    if status=='acknowledged' and c.get('claim_required') and not c.get('claimed'):status='unconfirmed'
                    if c.get('liveness') is not None and not c['liveness']():status='cancelled'
                    if c.get('transition'):
                        # A different track is expected ONLY for an explicit
                        # navigation. Same tab/document, source guard, protocol 2,
                        # fresh worker readback and actual new video ID required.
                        if c['guard'] is None or not c['guard']():status='cancelled'
                        elif status=='acknowledged':
                            status=('acknowledged' if ack.get('readback')==2 and
                                    s.get('protocol')==2 and s['track']!=c['track'] and
                                    s.get('seeking') is False and number(s.get('duration'),0.001,864000)
                                    else 'unconfirmed')
                        destination=s['track'] if status=='acknowledged' else None
                        self.pending.pop(c['id']);self.results[c['id']]=((status,destination),self.clock())
                    else:
                        if c['guard'] is not None:
                            if not c['guard']() or s['track']!=c['track']:status='cancelled'
                            elif status=='acknowledged':
                                status='acknowledged' if ack.get('readback')==2 and readback_matches(c,s) else 'unconfirmed'
                        elif status=='acknowledged':
                            if c['action'] in ('next','prev'):
                                confirmed=(ack.get('readback')==2 and s.get('protocol')==2 and s['track']!=c['track'] and s.get('seeking') is False)
                            else:
                                confirmed=ack.get('readback')==2 and readback_matches(c,s)
                            status='acknowledged' if confirmed else 'unconfirmed'
                        self.pending.pop(c['id']); self.results[c['id']]=(status,self.clock())
            self.state={k:s[k] for k in ('session','track','title','playing','muted','volume','position','duration','actions')}
            if type(s.get('claimVersion')) is int and s['claimVersion']==1:self.state['claimVersion']=1
            if type(s.get('liked')) is bool and s.get('protocol')==2:
                self.state['liked']=s['liked']
            if type(s.get('disliked')) is bool and s.get('protocol')==2:
                self.state['disliked']=s['disliked']
            if isinstance(s.get('loop'), bool):
                self.state['loop'] = s['loop']
            if number(s.get('speed'), 0.25, 4.0):
                self.state['speed'] = float(s['speed'])
            for key in ('artist','album'):
                value=s.get(key,'');self.state[key]=value[:500] if isinstance(value,str) else ''
            if s.get('site') in VALID_SITES:
                self.state['site'] = s['site']
            if s.get('protocol')==2 and isinstance(s.get('seeking'),bool):
                self.state.update(protocol=2,seeking=s['seeking'])
            image=decode_tab_artwork(s)
            if image is not None:self.state['artwork_bytes']=image
            self.seen=self.clock()
            for k,c in list(self.pending.items()):
                if c['session']!=s['session'] or c['track']!=s['track'] or (c['guard'] is not None and not c['guard']()) or (c.get('liveness') is not None and not c['liveness']()):
                    self.pending.pop(k); self.results[k]=((('cancelled',None) if c.get('transition') else 'cancelled'),self.clock())
            # The extension closes the ACK exchange without processing commands.
            # Never assign the next command until a fresh polling exchange.
            if ack is not None: return None
            # At most one in flight; no retries of non-idempotent actions.
            if any(c['sent'] for c in self.pending.values()): return None
            for c in self.pending.values():
                # Recheck capabilities against this exact poll. Convert only a
                # locally aggregated gesture exceeding the original wire bound.
                a=c['action']; delta=c['args'].get('delta')
                if a in ('adjust_volume','adjust_seek') and abs(delta)>(20 if a=='adjust_volume' else 60):
                    if a=='adjust_volume' and 'set_volume' in s['actions']:
                        c.update(action='set_volume',args={'percent':max(0,min(100,round(s['volume']+delta)))})
                    elif a=='adjust_seek' and 'seek' in s['actions'] and number(s.get('duration'),.001,864000):
                        c.update(action='seek',args={'seconds':max(0,min(s['duration'],s['position']+delta))})
                    else:
                        self.pending.pop(c['id']);self.results[c['id']]=('unsupported',self.clock());return None
                if c['action'] not in s['actions'] or (c['action'] in ('next','prev','seek','adjust_seek','set_like','set_dislike') and s.get('protocol')!=2) or (c['action']=='set_like' and type(s.get('liked')) is not bool) or (c['action']=='set_dislike' and type(s.get('disliked')) is not bool):
                    self.pending.pop(c['id']);self.results[c['id']]=((('unsupported',None) if c.get('transition') else 'unsupported'),self.clock());return None
                c['sent']=True
                c['claim_required']=self.state.get('claimVersion')==1
                c.update(before_playing=s['playing'],before_volume=s['volume'],before_position=s['position'],before_duration=s['duration'])
                result={k:c[k] for k in ('id','action','args','session','track')}
                result['ttl_ms']=max(0,int((c['deadline']-self.clock())*1000))
                result['require_verified']=c['guard'] is not None
                if c['claim_required']:result['claim']=True
                return result
            return None

class LocalServer(HTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        if os.name=='nt':
            import socket
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
    def get_request(self):
        sock, addr=super().get_request(); sock.settimeout(.7); return sock,addr

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,status,data):
        body=json.dumps(data,allow_nan=False).encode(); self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        m=self.server.mailbox
        if self.path not in ('/exchange','/native/pair','/disconnect','/claim') or self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':
            return self.send_json(404,{})
        origin=self.headers.get('Origin','')
        if origin and not canonical_origin(origin):return self.send_json(403,{})
        auth=self.headers.get('Authorization','')
        token=auth[7:] if auth.startswith('Bearer ') else ''
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16384:raise ValueError('body size')
            if self.headers.get_content_type()!='application/json':raise ValueError()
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):raise ValueError()
            # Never write to a client socket while holding the mailbox lock:
            # a slow/disconnected peer must not block the GUI snapshot reader.
            with m.lock:
                if self.path=='/native/pair':
                    if set(data)!={'epoch'}:raise ValueError()
                    paired=m.redeem_native_grant(token,origin,data['epoch'])
                    status,payload=(200,{'ok':True,'token':paired}) if paired else (403,{})
                elif self.path=='/claim':
                    if set(data)!={'id','session','track'} or any(not isinstance(v,str) or not 0<len(v)<=512 for v in data.values()):raise ValueError()
                    if not m.authorize_exchange(token,origin,data['session']):
                        status,payload=403,{}
                    else:
                        status,payload=200,{'granted':m.claim(data['id'],data['session'],data['track'])}
                elif self.path=='/disconnect':
                    if set(data)!={'epoch'}:raise ValueError()
                    status,payload=(200,{'ok':True}) if m.disconnect(token,origin,data['epoch']) else (403,{})
                else:
                    state=data.get('state')
                    if not isinstance(state,dict):raise ValueError()
                    if m.authorize_exchange(token,origin,state.get('session')):
                        status,payload=200,{'command':m.exchange(data)}
                    else:status,payload=403,{}
            self.send_json(status,payload)
        except PairingExhausted:self.send_json(410,{'error':'re-pair required'})
        except (ValueError,TypeError,KeyError,AssertionError,TimeoutError):self.send_json(400,{})


_instance=None
_server=None
_thread=None

def get_mailbox(): return _instance


def get_port():
    s = _server
    if _instance and _instance.enabled and s is not None:
        return s.server_address[1]
    return PORT

class NativeGrantPublisher:
    """Bounded ticket renewals, immediately replenish redeemed/revoked grants.

    The bridge thread owns the registry checks and WinCred I/O. The GUI only
    requests a refresh after explicit enable/disable.
    """
    def __init__(self, mailbox, allowed, publish, revoke, clock=time.monotonic, origin=None):
        self.mailbox=mailbox; self.allowed=allowed
        self.publish=publish; self.revoke=revoke; self.clock=clock; self.origin=origin
        self.ticket=None; self.enabled=False
        self.next_check=0.; self.next_renew=0.; self.retry_at=0.

    def tick(self, force=False):
        now=self.clock()
        if force or now>=self.next_check:
            self.next_check=now+2.
            self.enabled=bool(self.allowed())
        if not self.enabled:
            if self.ticket is not None:
                self.close()
            return
        if now>=self.retry_at and (now>=self.next_renew or not self.mailbox.native_grant_is_current(self.ticket)):
            self.next_renew=now+30.
            token=self.mailbox.issue_native_grant(self.origin)
            if token:
                try:
                    self.publish(token)
                    self.ticket=token
                except Exception as exc:
                    # A failed publication must not leave a redeemable grant.
                    self.mailbox.discard_native_grant(token)
                    self.retry_at=now+2.
                    safe_failure('Native pairing publish',exc)

    def close(self):
        self.mailbox.revoke_native_pairing()
        token,self.ticket=self.ticket,None
        self.next_renew=0.; self.retry_at=0.
        if token:
            try:self.revoke(token)
            except Exception as exc:safe_failure('Native pairing revoke',exc)


def refresh_native_pairing(*, disabled=False):
    m=get_mailbox()
    if m is None:return
    with m.lock:
        m.native_disabled=bool(disabled)
        if disabled:m.revoke_native_pairing()
    m.native_refresh.set()


def start(port=PORT,*,profile_scope=None,native_host=None,fallback_dynamic=True):
    global _instance,_server,_thread
    if _instance and _instance.enabled: return _instance.token
    if _thread and _thread.is_alive(): raise RuntimeError('Previous bridge is still closing')
    m=Mailbox()
    try:
        server=LocalServer(('127.0.0.1',port),Handler)
    except OSError:
        if not fallback_dynamic or port!=PORT:
            raise
        server=LocalServer(('127.0.0.1',0),Handler)
    actual_port=server.server_address[1]
    server.mailbox=m
    m.native_disabled=False; m.native_refresh=threading.Event()
    native = bool(profile_scope) and os.name=='nt'
    def allowed():
        if m.native_disabled:return False
        # Explicit legacy developer launcher remains compatible; the normal
        # UI path requires an exact registration for this host/profile.
        if os.environ.get('NATHUD_NATIVE_PAIRING_DEV')=='1':return True
        if native_host is None:return False
        from native_registration import registration_ready
        return registration_ready(native_host,profile_scope)
    def run():
        publisher=None
        try:
            if native:
                from native_pairing import publish_ticket,revoke_ticket
                from native_registration import EXTENSION_ORIGIN
                origin=None if os.environ.get('NATHUD_NATIVE_PAIRING_DEV')=='1' else EXTENSION_ORIGIN
                publisher=NativeGrantPublisher(m,allowed,lambda token:publish_ticket(token,profile_scope,port=actual_port),
                                               lambda token:revoke_ticket(token,profile_scope),origin=origin)
            while m.enabled:
                if publisher:
                    force=m.native_refresh.is_set()
                    if force:m.native_refresh.clear()
                    publisher.tick(force)
                server.handle_request()
        finally:
            if publisher:publisher.close()
            server.server_close()
    server.timeout=.15; _instance=m;_server=server
    _thread=threading.Thread(target=run,name='NatHUD browser bridge',daemon=True);_thread.start()
    return m.token


def stop():
    global _instance
    m=_instance
    if m:
        with m.lock: m.enabled=False; m.cancel();m.state=None; m.native.revoke();m.native.grant=None
    _instance=None
