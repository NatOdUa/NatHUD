"""NatHUD Remote Bridge Adapter
Connects NatHUD MediaRouter with the NatHUD Remote Broker (bridge_core.py).
Follows strict capability checks, snapshot validation, and command preflight.
Provides both direct in-memory (NatHUDClientBridge) and HTTP (HttpNatHUDClientBridge) transports.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional, Set, Tuple
from urllib.parse import urlsplit
import ipaddress

from bridge_core import (
    ACTIONS,
    Broker,
    Rejected,
    Snapshot,
    prepare_dispatch,
)

logger = logging.getLogger("NatHUD.RemoteBridge")


def map_router_capabilities(router_caps: Any) -> frozenset:
    """Maps NatHUD Capability flags to bridge_core ACTIONS."""
    caps = set()
    if not router_caps:
        return frozenset()

    for c in router_caps:
        name = getattr(c, 'name', str(c)).lower()
        if name == 'play': caps.add('play')
        elif name == 'pause': caps.add('pause')
        elif 'next' in name:
            caps.add('next')
        elif 'prev' in name:
            caps.add('prev')
        elif 'seek' in name:
            caps.add('seek')
            caps.add('seek_relative')
        elif name in ('volume_absolute','set_volume'):
            caps.add('set_volume')
        elif 'mute' in name:
            caps.add('set_mute')

    return frozenset(caps & ACTIONS)


class NatHUDClientBridge:
    """Client bridge running on the PC with NatHUD (in-memory mode).
    Transfers MediaRouter snapshots to the Broker and executes confirmed commands.
    """

    def __init__(
        self,
        broker: Broker,
        device_id: str,
        credential: str,
        router: Any,
        clock: Callable[[], float] = time.monotonic,
        max_volume: float = 100.0,
        local_handlers: Optional[Dict[str, Callable]] = None,
        remote_handler: Optional[Callable] = None,
    ):
        self.broker = broker
        self.device_id = device_id
        self.credential = credential
        self.router = router
        self.clock = clock
        self.max_volume = max_volume
        self.local_handlers = local_handlers or {}
        self.remote_handler = remote_handler

        self.lease: Optional[str] = None
        self.seq: int = 0
        self.current_snapshot: Optional[Snapshot] = None
        self._lock = threading.Lock()

    def connect(self) -> bool:
        """Authenticates with the broker and obtains a dynamic session lease."""
        try:
            self.lease = self.broker.connect(self.device_id, self.credential)
            self.current_snapshot = None
            return True
        except Rejected as e:
            logger.warning(f"Connection rejected: {e}")
            self.lease = None
            return False

    def build_snapshot(
        self,
        target: str,
        session: str,
        track_id: str,
        title: str = "",
        position: Optional[float] = None,
        duration: Optional[float] = None,
        volume: Optional[float] = None,
        capabilities: Optional[frozenset] = None,
    ) -> Snapshot:
        """Constructs a validated immutable Snapshot."""
        self.seq += 1
        caps = capabilities if capabilities is not None else frozenset({'play', 'pause'})
        return Snapshot(
            seq=self.seq,
            target=target or "local",
            session=session or "default",
            track=track_id or "idle",
            capabilities=caps,
            title=title or "",
            position=position,
            duration=duration,
            volume=volume,
        )

    def publish_state(self, snapshot: Snapshot) -> bool:
        """Publishes the current snapshot to the broker."""
        if not self.lease:
            if not self.connect():
                return False
        try:
            self.broker.publish(self.device_id, self.lease, snapshot)
            self.current_snapshot = snapshot
            return True
        except Rejected as e:
            logger.warning(f"Publish failed: {e}")
            self.lease = None
            return False

    def poll_and_dispatch(self) -> Optional[Dict[str, Any]]:
        """Polls for a pending command, performs preflight verification, and executes via MediaRouter."""
        if not self.lease or not self.current_snapshot:
            return None

        started=self.clock()
        envelope = self.broker.poll(self.device_id, self.lease)
        if not envelope:
            return None

        req_id = envelope['id']
        try:
            action, args, remaining_ttl = prepare_dispatch(
                envelope,
                self.current_snapshot,
                elapsed_s=max(0.0, self.clock()-started),
                max_volume=self.max_volume,
            )
        except Rejected as e:
            logger.info(f"Command {req_id} rejected in preflight: {e}")
            self.broker.ack(self.device_id, self.lease, req_id, 'rejected')
            return {'id': req_id, 'status': 'rejected', 'error': str(e)}

        success = self._execute_on_router(action, args)
        final_status = ('unknown' if action in ('next','prev') else 'confirmed') if success is True else ('failed' if success is False else 'unknown')
        try:
            self.broker.ack(self.device_id, self.lease, req_id, final_status)
        except Rejected:
            pass

        return {'id': req_id, 'status': final_status, 'action': action, 'args': args}

    def _execute_on_router(self, action: str, args: Dict[str, Any]):
        """Require explicit handlers and propagate the backend result. None means unknown."""
        local=self.local_handlers.get(action); remote=self.remote_handler
        if self.router is None: return False
        def unavailable(*unused): return False
        local=local or unavailable;remote=remote or unavailable
        names={'play':'route_play','pause':'route_pause','next':'route_next','prev':'route_prev','seek':'route_seek','set_volume':'route_volume','set_mute':'route_mute'}
        method=getattr(self.router,names.get(action,''),None)
        if method is None:return False
        values={'seek':('seconds',),'set_volume':('percent',),'set_mute':('is_muted',)}.get(action,())
        try:return method(*(args[k] for k in values),local_fn=local,remote_fn=remote)
        except Exception:return False


def checked_url(url):
    p=urlsplit(url)
    if not p.hostname or p.username or p.password or p.query or p.fragment:raise ValueError('invalid broker URL')
    loopback=p.hostname in ('localhost','127.0.0.1','::1')
    if p.scheme!='https' and not (p.scheme=='http' and loopback):raise ValueError('broker requires HTTPS (HTTP only loopback)')
    return url.rstrip('/')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None



class HttpNatHUDClientBridge:
    """HTTP client bridge connecting NatHUD to a remote NatHUD Remote Server via REST API."""

    def __init__(
        self,
        base_url: str,
        device_id: str,
        credential: str,
        router: Any,
        clock: Callable[[], float] = time.monotonic,
        max_volume: float = 100.0,
        local_handlers: Optional[Dict[str, Callable]] = None,
        remote_handler: Optional[Callable] = None,
        timeout: float = 3.0,
    ):
        self.base_url = checked_url(base_url)
        self._opener=urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
        self.device_id = device_id
        self.credential = credential
        self.router = router
        self.clock = clock
        self.max_volume = max_volume
        self.local_handlers = local_handlers or {}
        self.remote_handler = remote_handler
        self.timeout = timeout

        self.lease: Optional[str] = None
        self.seq: int = 0
        self.current_snapshot: Optional[Snapshot] = None
        self._lock = threading.Lock()

    def _http_request(self, method: str, path: str, data: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
        url = f"{self.base_url}{path}"
        body = json.dumps(data).encode('utf-8') if data is not None else None
        headers = {'Content-Type': 'application/json'} if body is not None else {}
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                status = resp.status
                raw = resp.read(65537)
                if len(raw)>65536: return 599,{"error":"response too large"}
                return status, json.loads(raw.decode('utf-8')) if raw else {}
        except urllib.error.HTTPError as e:
            raw = e.read(65537)
            try:
                err_data = json.loads(raw.decode('utf-8'))
            except Exception:
                err_data = {'error': str(e)}
            return e.code, err_data
        except Exception as e:
            return 599, {'error': str(e)}

    def connect(self) -> bool:
        status, resp = self._http_request(
            'POST',
            '/api/v1/bridge/connect',
            {'device_id': self.device_id, 'credential': self.credential},
        )
        if status == 200 and isinstance(resp,dict) and isinstance(resp.get('lease'),str) and resp['lease']:
            self.lease = resp['lease']
            self.current_snapshot = None
            return True
        self.lease = None
        return False

    def build_snapshot(
        self,
        target: str,
        session: str,
        track_id: str,
        title: str = "",
        position: Optional[float] = None,
        duration: Optional[float] = None,
        volume: Optional[float] = None,
        capabilities: Optional[frozenset] = None,
    ) -> Snapshot:
        self.seq += 1
        caps = capabilities if capabilities is not None else frozenset({'play', 'pause'})
        return Snapshot(
            seq=self.seq,
            target=target or "local",
            session=session or "default",
            track=track_id or "idle",
            capabilities=caps,
            title=title or "",
            position=position,
            duration=duration,
            volume=volume,
        )

    def publish_state(self, snapshot: Snapshot) -> bool:
        if not self.lease:
            if not self.connect():
                return False
        snap_dict = {
            'seq': snapshot.seq,
            'target': snapshot.target,
            'session': snapshot.session,
            'track': snapshot.track,
            'capabilities': list(snapshot.capabilities),
            'title': snapshot.title,
            'position': snapshot.position,
            'duration': snapshot.duration,
            'volume': snapshot.volume,
        }
        status, _ = self._http_request(
            'POST',
            '/api/v1/bridge/publish',
            {'device_id': self.device_id, 'lease': self.lease, 'snapshot': snap_dict},
        )
        if status == 200:
            self.current_snapshot = snapshot
            return True
        elif status == 401:
            self.lease = None
        return False

    def poll_envelope(self):
        if not self.lease or not self.current_snapshot:return None
        started=self.clock()
        status,resp=self._http_request('POST','/api/v1/bridge/poll',{'device_id':self.device_id,'lease':self.lease})
        if status==401:self.lease=None;return None
        if status!=200 or not isinstance(resp,dict) or not isinstance(resp.get('envelope'),dict):return None
        return resp['envelope'],started,self.lease

    def poll_and_dispatch(self) -> Optional[Dict[str, Any]]:
        pending=self.poll_envelope()
        if pending is None:return None
        envelope,started,lease=pending
        req_id = envelope['id']
        try:
            action, args, remaining_ttl = prepare_dispatch(
                envelope,
                self.current_snapshot,
                elapsed_s=max(0.0, self.clock()-started),
                max_volume=self.max_volume,
            )
        except Rejected as e:
            self._ack(req_id, 'rejected')
            return {'id': req_id, 'status': 'rejected', 'error': str(e)}

        success = self._execute_on_router(action, args)
        final_status = ('unknown' if action in ('next','prev') else 'confirmed') if success is True else ('failed' if success is False else 'unknown')
        self._ack(req_id, final_status)
        return {'id': req_id, 'status': final_status, 'action': action, 'args': args}

    def commit_transition(self, request_id: str, lease: str, before, snapshot: Snapshot) -> bool:
        """One HTTP transaction; never replay the playback command after lost ACK.

        Called only by the worker after a transition receipt and fresh GUI snapshot.
        A false response is ambiguous (e.g. response lost after commit).
        """
        if not lease or self.lease!=lease or self.current_snapshot is None or not isinstance(snapshot,Snapshot):return False
        if not isinstance(before,(tuple,list)) or tuple(before)!=self.current_snapshot.binding:return False
        if snapshot.binding[:2]!=tuple(before)[:2] or snapshot.track==before[2] or snapshot.seq<=self.current_snapshot.seq:return False
        raw={'seq':snapshot.seq,'target':snapshot.target,'session':snapshot.session,'track':snapshot.track,
             'capabilities':sorted(snapshot.capabilities),'title':snapshot.title,'position':snapshot.position,
             'duration':snapshot.duration,'volume':snapshot.volume}
        code,reply=self._http_request('POST','/api/v1/bridge/transition',{'device_id':self.device_id,'lease':lease,
                                    'request_id':request_id,'before':list(before),'snapshot':raw})
        if self.lease!=lease:return False
        if code==200 and isinstance(reply,dict) and reply.get('status')=='ok':
            self.current_snapshot=snapshot
            return True
        if code==401:self.lease=None
        return False

    def _ack(self, request_id: str, status: str):
        if not self.lease:
            return
        self._http_request(
            'POST',
            '/api/v1/bridge/ack',
            {'device_id': self.device_id, 'lease': self.lease, 'request_id': request_id, 'status': status},
        )

    def _execute_on_router(self, action: str, args: Dict[str, Any]) -> bool:
        # Delegate to in-memory logic
        helper = NatHUDClientBridge(
            None,
            self.device_id,
            self.credential,
            self.router,
            local_handlers=self.local_handlers,
            remote_handler=self.remote_handler,
        )
        return helper._execute_on_router(action, args)
