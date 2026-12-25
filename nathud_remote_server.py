"""NatHUD Remote Server & REST Broker
Hosts the transport-independent Broker from bridge_core.py over HTTP/REST.
Provides secure device pairing, strict 64KB request size limits, and lease authentication.
Zero external dependencies (uses standard library http.server).
"""
from __future__ import annotations

import json
import hmac
import re
import socket
import ipaddress
import logging
import secrets
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse, parse_qs

from bridge_core import Broker, Rejected, Snapshot

logger = logging.getLogger("NatHUD.RemoteServer")

MAX_PAYLOAD_BYTES = 65536  # 64 KB limit


def _snapshot_from_json(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get('capabilities'),list):
        raise Rejected('invalid snapshot')
    return Snapshot(seq=raw['seq'], target=raw['target'], session=raw['session'],
                    track=raw['track'], capabilities=frozenset(raw['capabilities']),
                    title=raw.get('title',''), position=raw.get('position'),
                    duration=raw.get('duration'), volume=raw.get('volume'))


class PairingManager:
    """Manages short-lived one-time pairing codes for NatHUD devices."""

    def __init__(self, code_ttl: float = 300.0, clock=time.monotonic):
        self.code_ttl = code_ttl
        self.clock = clock
        self._pending: Dict[str, Dict[str, Any]] = {}  # code -> {device_id, expires_at}
        self._approved: Dict[str, Dict[str, Any]] = {}  # device_id -> {credential, owner_id, expires_at}
        self._lock = threading.Lock()

    @staticmethod
    def valid_device(device_id):
        # Telegram callback_data has a 64-byte bound; reserve space for the action.
        return isinstance(device_id,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,32}',device_id) is not None

    def request_code(self, device_id: str, ticket: str = "") -> str:
        if not self.valid_device(device_id): raise Rejected('invalid device id')
        with self._lock:
            self._purge()
            if len(self._pending)+len(self._approved)>=128: raise Rejected('pairing capacity')
            # Do not allow another untrusted request to cancel an existing pairing.
            if any(d['device_id']==device_id for d in self._pending.values()) or device_id in self._approved:
                raise Rejected('pairing already pending')
            code = f"{secrets.randbelow(900000) + 100000}"
            while code in self._pending:
                code = f"{secrets.randbelow(900000) + 100000}"
            self._pending[code] = {"device_id":device_id,"ticket":ticket,"expires_at":self.clock()+self.code_ttl}
            return code

    def approve_code(self, code: str, owner_id: str, credential: str, broker=None) -> Optional[str]:
        """Called only by the authenticated Telegram frontend, not by public REST."""
        with self._lock:
            self._purge()
            info = self._pending.get(code)
            if not info: return None
            device_id = info['device_id']
            if broker is not None and broker.owner_of(device_id) is not None:return None
            self._pending.pop(code)
            self._approved[device_id] = {"credential":credential,"owner_id":str(owner_id),"ticket":info['ticket'],"expires_at":self.clock()+self.code_ttl}
            return device_id

    def check_status(self, device_id: str, ticket: str = "", broker=None) -> Optional[Dict[str, str]]:
        with self._lock:
            self._purge()
            res = self._approved.get(device_id)
            if not res or not isinstance(ticket,str) or not ticket.isascii() or not hmac.compare_digest(res['ticket'],ticket): return None
            if broker is not None:
                try:broker.register(device_id,res['owner_id'],res['credential'])
                except Rejected:return None
            self._approved.pop(device_id)
            return {"credential":res['credential'],"owner_id":res['owner_id']}

    def _purge(self):
        now = self.clock()
        for c, data in list(self._pending.items()):
            if now >= data["expires_at"]:
                del self._pending[c]
        for dev, data in list(self._approved.items()):
            if now >= data["expires_at"]:
                del self._approved[dev]


class NatHUDBrokerHTTPHandler(BaseHTTPRequestHandler):
    """HTTP request handler for NatHUD Remote Broker REST API."""

    broker: Broker
    pairing: PairingManager

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, format, *args):
        # Silence default stderr logging during unit tests
        pass

    def _send_json(self, status: int, data: Dict[str, Any]):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Optional[Dict[str, Any]]:
        clen = self.headers.get("Content-Length")
        if not clen or not clen.isdigit():
            self._send_json(400, {"error": "Missing or invalid Content-Length"})
            return None
        length = int(clen)
        if length > MAX_PAYLOAD_BYTES:
            self._send_json(413, {"error": "Payload too large (> 64KB)"})
            return None
        try:
            raw = self.rfile.read(length)
            data=json.loads(raw.decode("utf-8"))
            if not isinstance(data,dict): raise ValueError("expected object")
            return data
        except Exception:
            self._send_json(400, {"error": "Malformed JSON"})
            return None

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/v1/health":
            self._send_json(200, {"status": "ok", "devices": len(self.broker.devices)})
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        data = self._read_json()
        if data is None:
            return

        if path == "/api/v1/pair/request":
            dev=data.get('device_id'); ticket=data.get('ticket')
            if not self.pairing.valid_device(dev) or not isinstance(ticket,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43,128}',ticket):
                self._send_json(400,{"error":"invalid pairing request"});return
            if self.broker.owner_of(dev) is not None:
                self._send_json(409,{"error":"device already registered; revoke first"});return
            try: code=self.pairing.request_code(dev,ticket)
            except Rejected: self._send_json(409,{"error":"pairing unavailable"});return
            self._send_json(200,{"code":code,"ttl_s":self.pairing.code_ttl});return

        if path == "/api/v1/pair/status":
            dev=data.get('device_id');ticket=data.get('ticket')
            if not self.pairing.valid_device(dev) or not isinstance(ticket,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43,128}',ticket):
                self._send_json(400,{"error":"invalid pairing proof"});return
            res=self.pairing.check_status(dev,ticket,broker=self.broker)
            self._send_json(200,{"status":"approved",**res} if res else {"status":"pending"});return

        if path == "/api/v1/bridge/disconnect":
            try:self.broker.disconnect(data.get('device_id'),data.get('lease'))
            except (Rejected,TypeError):self._send_json(401,{"error":"not authorized"});return
            self._send_json(200,{"status":"ok"});return

        if path == "/api/v1/bridge/revoke":
            try:self.broker.revoke(data.get('device_id'),data.get('credential'))
            except (Rejected,TypeError):self._send_json(401,{"error":"not authorized"});return
            self._send_json(200,{"status":"ok"});return

        if path == "/api/v1/bridge/poll":
            try:envelope=self.broker.poll(data.get('device_id'),data.get('lease'))
            except (Rejected,TypeError):self._send_json(401,{"error":"not authorized"});return
            if envelope is None:
                self.send_response(204);self.send_header('Content-Length','0');self.send_header('Connection','close');self.end_headers()
            else:self._send_json(200,{"envelope":envelope})
            return

        if path == "/api/v1/bridge/connect":
            dev = data.get("device_id", "")
            cred = data.get("credential", "")
            try:
                lease = self.broker.connect(dev, cred)
                self._send_json(200, {"status": "ok", "lease": lease})
            except (Rejected, TypeError, ValueError, KeyError, AttributeError, OverflowError) as e:
                self._send_json(401, {"error": str(e)})
            return

        if path == "/api/v1/bridge/publish":
            dev = data.get("device_id", "")
            lease = data.get("lease", "")
            s_raw = data.get("snapshot", {})
            try:
                snap = _snapshot_from_json(s_raw)
                self.broker.publish(dev, lease, snap)
                self._send_json(200, {"status": "ok"})
            except (Rejected, TypeError, ValueError, KeyError, AttributeError, OverflowError) as e:
                self._send_json(401 if str(e)=="not authorized" else 400, {"error": "invalid snapshot or lease"})
            return

        if path == "/api/v1/bridge/transition":
            try:
                if set(data)!={'device_id','lease','request_id','before','snapshot'}:
                    raise Rejected('invalid transition envelope')
                snap = _snapshot_from_json(data['snapshot'])
                self.broker.ack_transition(data['device_id'],data['lease'],data['request_id'],data['before'],snap)
                self._send_json(200, {'status':'ok'})
            except (Rejected, TypeError, ValueError, KeyError, AttributeError, OverflowError) as e:
                self._send_json(401 if str(e)=='not authorized' else 400, {'error':'transition rejected'})
            return

        if path == "/api/v1/bridge/ack":
            dev = data.get("device_id", "")
            lease = data.get("lease", "")
            req_id = data.get("request_id", "")
            st = data.get("status", "")
            try:
                self.broker.ack(dev, lease, req_id, st)
                self._send_json(200, {"status": "ok"})
            except (Rejected, TypeError, ValueError, KeyError, AttributeError, OverflowError) as e:
                self._send_json(400, {"error": str(e)})
            return

        self._send_json(404, {"error": "Not found"})


class NatHUDServer:
    """Threaded HTTP Server exposing Broker and PairingManager."""

    def __init__(self, host: str = "127.0.0.1", port: int = 5055, broker: Optional[Broker] = None):
        if host != "127.0.0.1": raise ValueError("bind broker to 127.0.0.1; use authenticated HTTPS reverse proxy for remote access")
        self.host = host
        self.port = port
        self.broker = broker or Broker()
        self.pairing = PairingManager()

        handler_cls = type(
            "BoundHandler",
            (NatHUDBrokerHTTPHandler,),
            {"broker": self.broker, "pairing": self.pairing},
        )
        self.httpd = HTTPServer((self.host, self.port), handler_cls)
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Starts server in a background thread."""
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        logger.info(f"NatHUD Remote Server listening on {self.host}:{self.port}")

    def stop(self):
        """Stops the server cleanly."""
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
