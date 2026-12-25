"""Shared loopback/LAN safety checks, HTTP helpers, and DPAPI credentials for local player bridges."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import urllib.request
from pathlib import Path
from typing import Optional

from .discovery import is_safe_lan_location

_MPV_PIPE_RE = re.compile(r'^\\\\\.\\pipe\\[A-Za-z0-9._-]{1,64}$')
MAX_LOCAL_HTTP_BYTES = 262144


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_local_http_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirectHandler)


def read_bounded_http(resp, limit: int = MAX_LOCAL_HTTP_BYTES) -> bytes:
    data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response exceeded bounded limit')
    return data


def is_safe_local_or_lan_host(host: str, port: int) -> bool:
    """Allow strict IPv4 127.0.0.1 or RFC 1918 LAN IPv4 with valid port; reject DNS/public."""
    if not isinstance(host, str) or isinstance(port, bool) or not isinstance(port, int):
        return False
    if not 1 <= port <= 65535:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if not isinstance(ip, ipaddress.IPv4Address):
        return False
    return is_safe_lan_location(f'http://{host}:{port}/', allow_loopback=(host == '127.0.0.1'))


def is_valid_mpv_pipe(pipe: str) -> bool:
    return isinstance(pipe, str) and bool(_MPV_PIPE_RE.fullmatch(pipe))


def _secret_path(namespace: str, host: str, port: int) -> Path:
    from .adapters.android_tv import default_atv_cert_dir
    safe_ns = re.sub(r'[^a-z0-9_]+', '_', namespace.lower()).strip('_') or 'player'
    root = default_atv_cert_dir().parent / f'{safe_ns}_credentials'
    return root / (hashlib.sha256(f'{host}:{port}'.encode('utf-8')).hexdigest() + '.dpapi')


def save_player_secret(namespace: str, host: str, port: int, secret: str) -> None:
    from .adapters.android_tv import _atomic_private_write, _dpapi_protect, _on_windows
    if not _on_windows():
        raise RuntimeError('Windows DPAPI is required for local player credentials')
    if not is_safe_local_or_lan_host(host, port) or not isinstance(secret, str):
        raise ValueError('Invalid player endpoint or secret')
    path = _secret_path(namespace, host, port)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({'secret': secret}).encode('utf-8')
    _atomic_private_write(path, _dpapi_protect(payload))


def load_player_secret(namespace: str, host: str, port: int) -> Optional[str]:
    path = _secret_path(namespace, host, port)
    if not path.exists():
        return None
    from .adapters.android_tv import _dpapi_unprotect, _on_windows
    if not _on_windows():
        return None
    data = json.loads(_dpapi_unprotect(path.read_bytes()))
    val = data.get('secret')
    return val if isinstance(val, str) else None
