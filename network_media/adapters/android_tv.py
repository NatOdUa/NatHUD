"""
network_media.adapters.android_tv
Android TV Remote v2 TLS + protobuf adapter integrated into BaseDeviceAdapter & NetworkWorker.

Provides:
- Mutual-TLS client identity with DPAPI encryption on Windows (or 0600 on POSIX).
- Explicit SHA-256 server certificate fingerprint pinning (no silent TOFU).
- Two-step PIN pairing (begin_pairing / complete_pairing / cancel_pairing).
- Persistent TLS control session with server-initiated Configure/SetActive/RemoteStart,
  Ping/Pong heartbeat, automatic reconnect, and key-injection dispatch.
"""

from __future__ import annotations

import asyncio
import ctypes
import ctypes.wintypes
import datetime
import hashlib
import json
import os
import re
import socket
import ssl
import threading
import time
import functools
import tempfile
from pathlib import Path
from typing import Dict, Optional, Tuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from .base import BaseDeviceAdapter
from ..discovery import is_safe_lan_location
from ..models import (
    Capability,
    Command,
    CommandResult,
    ConnectionState,
    DeviceInfo,
    MediaSnapshot,
    PlaybackState,
)


class AndroidTvKey:
    MEDIA_PLAY_PAUSE = 85
    MEDIA_NEXT = 87
    MEDIA_PREVIOUS = 88
    VOLUME_UP = 24
    VOLUME_DOWN = 25
    VOLUME_MUTE = 164


# --- Protobuf Wire Helpers ---

def _encode_varint(value: int) -> bytes:
    if value < 0:
        raise ValueError("Negative varint not supported")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def _decode_varint(buf: bytes, offset: int = 0) -> Tuple[int, int]:
    result = 0
    shift = 0
    while offset < len(buf):
        b = buf[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, offset
        shift += 7
        if shift > 63:
            raise ValueError("Varint too long")
    raise EOFError("Truncated varint")


def _pb_varint(field_num: int, val: int) -> bytes:
    return _encode_varint((field_num << 3) | 0) + _encode_varint(val)


def _pb_bytes(field_num: int, data: bytes) -> bytes:
    return _encode_varint((field_num << 3) | 2) + _encode_varint(len(data)) + data


def _pb_str(field_num: int, text: str) -> bytes:
    return _pb_bytes(field_num, text.encode("utf-8"))


def _parse_pb(data: bytes) -> Dict[int, list]:
    fields: Dict[int, list] = {}
    i = 0
    while i < len(data):
        tag, i = _decode_varint(data, i)
        fnum = tag >> 3
        wtype = tag & 0x07
        if wtype == 0:
            val, i = _decode_varint(data, i)
        elif wtype == 2:
            length, i = _decode_varint(data, i)
            if i + length > len(data):
                raise EOFError("Truncated length-delimited field")
            val = data[i : i + length]
            i += length
        else:
            raise ValueError(f"Unsupported wire type {wtype}")
        fields.setdefault(fnum, []).append(val)
    return fields


def _pack_frame(payload: bytes) -> bytes:
    return _encode_varint(len(payload)) + payload


def _read_frame(sock: ssl.SSLSocket, max_bytes: int = 65536, deadline: Optional[float] = None) -> bytes:
    def recv_bounded(count):
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout("Pairing deadline exceeded")
            sock.settimeout(remaining)
        return sock.recv(count)

    hdr = bytearray()
    while True:
        try:
            b = recv_bounded(1)
        except (socket.timeout, ssl.SSLWantReadError) as exc:
            if hdr:
                raise EOFError("Timeout in partial frame header") from exc
            raise
        if not b:
            raise EOFError("Socket closed while reading frame length")
        hdr.append(b[0])
        if not (b[0] & 0x80):
            break
        if len(hdr) > 5:
            raise ValueError("Frame length varint too long")
    length, _ = _decode_varint(bytes(hdr), 0)
    if length <= 0 or length > max_bytes:
        raise ValueError(f"Invalid protobuf frame length: {length}")
    buf = bytearray()
    while len(buf) < length:
        try:
            chunk = recv_bounded(length - len(buf))
        except (socket.timeout, ssl.SSLWantReadError) as exc:
            raise EOFError("Timeout in partial frame body") from exc
        if not chunk:
            raise EOFError("Socket closed mid-frame")
        buf.extend(chunk)
    return bytes(buf)


# --- DPAPI-Protected Windows / 0600 POSIX Client Identity & Fingerprint Store ---

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(raw: bytes) -> bytes:
    if os.name != "nt":
        return raw
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(raw, len(raw))
    blob_in = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _dpapi_unprotect(enc: bytes) -> bytes:
    if os.name != "nt":
        return enc
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(enc, len(enc))
    blob_in = _DATA_BLOB(len(enc), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def cert_sha256_fingerprint(der_bytes: bytes) -> str:
    return "sha256:" + hashlib.sha256(der_bytes).hexdigest()


_network_profile_dir: Optional[Path] = None


def bind_network_profile(config_path: str) -> None:
    """Use the directory of the actual HUD config (CLI overrides env)."""
    global _network_profile_dir
    _network_profile_dir = Path(config_path).resolve().parent


def default_atv_cert_dir() -> Path:
    base = _network_profile_dir or Path(os.environ.get("NATHUD_CONFIG_DIR") or str(Path.home() / ".nathud"))
    return base / "atv_certs"


_identity_lock = threading.RLock()


def _on_windows():
    return os.name == "nt"


def _atomic_private_write(path: Path, data: bytes) -> None:
    fd, name = tempfile.mkstemp(prefix=".nat-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _key_password(cert_dir: Path) -> Optional[bytes]:
    if not _on_windows():
        return None
    return _dpapi_unprotect((cert_dir / "atv_client_password.dpapi").read_bytes())


def _write_windows_key(cert_dir: Path, key_path: Path, key) -> None:
    # Keep the PEM itself encrypted. Only the password is DPAPI sealed.
    # Reuse a pre-existing password after interrupted migration.
    sidecar = cert_dir / "atv_client_password.dpapi"
    if sidecar.exists():
        password = _key_password(cert_dir)
    else:
        password = os.urandom(32).hex().encode("ascii")
        _atomic_private_write(sidecar, _dpapi_protect(password))
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.BestAvailableEncryption(password))
    _atomic_private_write(key_path, pem)


def ensure_client_identity(cert_dir: Path, common_name: str = "NatHUD Remote") -> Tuple[Path, Path]:
    with _identity_lock:
        cert_dir.mkdir(parents=True, exist_ok=True)
        cert_path = cert_dir / "atv_client_cert.pem"
        key_path = cert_dir / "atv_client_key.pem"
        if cert_path.is_file() != key_path.is_file():
            raise ValueError("Incomplete client identity; recover or re-pair explicitly")
        if cert_path.is_file():
            raw = key_path.read_bytes()
            if _on_windows() and b"ENCRYPTED PRIVATE KEY" not in raw:
                # Migrate legacy plaintext without changing the paired public key.
                key = serialization.load_pem_private_key(raw, password=None)
                cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
                if key.public_key().public_numbers() != cert.public_key().public_numbers():
                    raise ValueError("Client identity mismatch")
                _write_windows_key(cert_dir, key_path, key)
            key = serialization.load_pem_private_key(key_path.read_bytes(), password=_key_password(cert_dir))
            cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
            if key.public_key().public_numbers() != cert.public_key().public_numbers():
                raise ValueError("Client identity mismatch")
            if not _on_windows():
                os.chmod(key_path, 0o600)
            return cert_path, key_path
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = datetime.datetime.now(datetime.timezone.utc)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(minutes=5))
                .not_valid_after(now + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
        if _on_windows():
            _write_windows_key(cert_dir, key_path, key)
        else:
            _atomic_private_write(key_path, key.private_bytes(serialization.Encoding.PEM,
                                  serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        _atomic_private_write(cert_path, cert.public_bytes(serialization.Encoding.PEM))
        return cert_path, key_path


def save_paired_fingerprint(store_path: Path, host: str, fingerprint: str) -> None:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", fingerprint or ""):
        raise ValueError("Invalid SHA-256 fingerprint")
    data = {}
    if store_path.is_file():
        data = json.loads(store_path.read_text(encoding="utf-8"))
    data[host] = fingerprint
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_paired_fingerprint(store_path: Path, host: str) -> Optional[str]:
    if not store_path.is_file():
        return None
    data = json.loads(store_path.read_text(encoding="utf-8"))
    val = data.get(host)
    if isinstance(val, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", val):
        return val
    return None


def compute_pairing_secret(client_cert_der: bytes, server_cert_der: bytes, pin_hex: str) -> bytes:
    if not isinstance(pin_hex, str) or re.fullmatch(r"[0-9A-Fa-f]{6}", pin_hex) is None:
        raise ValueError("Six-digit hex PIN required")
    c_cert = x509.load_der_x509_certificate(client_cert_der)
    s_cert = x509.load_der_x509_certificate(server_cert_der)
    c_pub = c_cert.public_key().public_numbers()
    s_pub = s_cert.public_key().public_numbers()

    def _to_be(n: int) -> bytes:
        return n.to_bytes((n.bit_length() + 7) // 8, "big")

    h = hashlib.sha256()
    h.update(_to_be(c_pub.n))
    h.update(_to_be(c_pub.e))
    h.update(_to_be(s_pub.n))
    h.update(_to_be(s_pub.e))
    h.update(bytes.fromhex(pin_hex[2:]))
    secret = h.digest()
    if secret[0] != int(pin_hex[:2], 16):
        raise ValueError("PIN check byte mismatch")
    return secret


# --- Protobuf Message Builders ---

def _build_pairing_request(service_name: str, client_name: str) -> bytes:
    return _pb_varint(1, 2) + _pb_varint(2, 200) + _pb_bytes(10, _pb_str(1, service_name) + _pb_str(2, client_name))


def _build_pairing_option() -> bytes:
    enc = _pb_varint(1, 3) + _pb_varint(2, 6)
    return _pb_varint(1, 2) + _pb_varint(2, 200) + _pb_bytes(20, _pb_bytes(1, enc) + _pb_varint(3, 1))


def _build_pairing_configuration() -> bytes:
    enc = _pb_varint(1, 3) + _pb_varint(2, 6)
    return _pb_varint(1, 2) + _pb_varint(2, 200) + _pb_bytes(30, _pb_bytes(1, enc) + _pb_varint(2, 1))


def _build_pairing_secret(secret_digest: bytes) -> bytes:
    return _pb_varint(1, 2) + _pb_varint(2, 200) + _pb_bytes(40, _pb_bytes(1, secret_digest))


def _build_remote_configure(client_name: str = "NatHUD", features: int = 3) -> bytes:
    dev_info = (_pb_str(1, "PC") + _pb_str(2, client_name) + _pb_varint(3, 1)
                + _pb_str(4, "1") + _pb_str(5, "atvremote") + _pb_str(6, "1.0.0"))
    return _pb_bytes(1, _pb_varint(1, features) + _pb_bytes(2, dev_info))


def _build_remote_set_active(features: int) -> bytes:
    return _pb_bytes(2, _pb_varint(1, features))


def _build_remote_key_inject(key_code: int, direction: int = 3) -> bytes:
    return _pb_bytes(10, _pb_varint(1, key_code) + _pb_varint(2, direction))


def _build_remote_ping_response(val1: int) -> bytes:
    return _pb_bytes(9, _pb_varint(1, val1))


# --- Persistent TLS Session + Two-Step Pairing ---

def _serial_control(fn):
    @functools.wraps(fn)
    def wrapped(self, *args, **kwargs):
        with self._control_io_lock:
            return fn(self, *args, **kwargs)
    return wrapped


class AndroidTvTlsClient:
    """Manages persistent mutual-TLS control socket, Ping/Pong heartbeat, and two-step pairing."""

    def __init__(self, cert_dir: Optional[Path] = None, timeout_s: float = 5.0, client_name: str = "NatHUD"):
        self.cert_dir = Path(cert_dir) if cert_dir else default_atv_cert_dir()
        self.timeout_s = timeout_s
        self.client_name = client_name
        self.cert_path, self.key_path = ensure_client_identity(self.cert_dir, common_name=client_name)
        self.client_cert_der = x509.load_pem_x509_certificate(self.cert_path.read_bytes()).public_bytes(
            serialization.Encoding.DER
        )
        self._lock = threading.Lock()
        self._control_io_lock = threading.RLock()
        self._control_sock: Optional[ssl.SSLSocket] = None
        self._control_fp: Optional[str] = None
        self._pairing_state: Optional[Tuple[ssl.SSLSocket, str, bytes, str, float]] = None
        self._pairing_epoch = 0
        self._pairing_socket = None

    def _connect_pinned_tls(self, host: str, port: int, expected_fingerprint: str) -> Tuple[ssl.SSLSocket, str, bytes]:
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_fingerprint or ""):
            raise ValueError("Explicit sha256 fingerprint required")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=str(self.cert_path), keyfile=str(self.key_path), password=_key_password(self.cert_dir))

        raw_sock = socket.create_connection((host, port), timeout=self.timeout_s)
        try:
            ssl_sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        except BaseException:
            raw_sock.close()
            raise
        ssl_sock.settimeout(self.timeout_s)
        peer_der = ssl_sock.getpeercert(binary_form=True)
        if not peer_der:
            ssl_sock.close()
            raise ssl.SSLError("Peer presented no certificate")
        actual_fp = cert_sha256_fingerprint(peer_der)
        if actual_fp != expected_fingerprint:
            ssl_sock.close()
            raise ssl.SSLError("Peer certificate fingerprint mismatch")
        return ssl_sock, actual_fp, peer_der

    @staticmethod
    def _close_pair_socket(sock):
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def cancel_pairing(self) -> None:
        with self._lock:
            self._pairing_epoch += 1
            state, active = self._pairing_state, self._pairing_socket
            self._pairing_state = self._pairing_socket = None
        self._close_pair_socket(active)
        if state is not None and state[0] is not active:
            self._close_pair_socket(state[0])

    def begin_pairing(self, host: str, pairing_port: int, expected_fingerprint: str) -> bool:
        # Allocate a fresh attempt atomically. A late connection must never resurrect a cancelled attempt.
        with self._lock:
            self._pairing_epoch += 1
            epoch = self._pairing_epoch
            previous, active = self._pairing_state, self._pairing_socket
            self._pairing_state = self._pairing_socket = None
        self._close_pair_socket(active)
        if previous is not None and previous[0] is not active:
            self._close_pair_socket(previous[0])
        sock = None
        retained = False
        deadline = time.monotonic() + 15
        try:
            sock, actual_fp, peer_der = self._connect_pinned_tls(host, pairing_port, expected_fingerprint)
            with self._lock:
                if epoch != self._pairing_epoch:
                    return False
                self._pairing_socket = sock
            for request, required in (
                (_build_pairing_request("com.google.android.tv.remote", self.client_name), 11),
                (_build_pairing_option(), 20),
                (_build_pairing_configuration(), 31),
            ):
                sock.sendall(_pack_frame(request))
                reply = _parse_pb(_read_frame(sock, deadline=deadline))
                if reply.get(2, [0])[0] != 200 or required not in reply:
                    return False
            with self._lock:
                if epoch != self._pairing_epoch or time.monotonic() > deadline:
                    return False
                self._pairing_state = (sock, actual_fp, peer_der, host, time.monotonic() + 120)
                self._pairing_socket = None
                retained = True
                return True
        except Exception:
            return False
        finally:
            if not retained:
                with self._lock:
                    if self._pairing_socket is sock:
                        self._pairing_socket = None
                self._close_pair_socket(sock)

    def complete_pairing(self, host: str, pin_code: str, expected_fingerprint: str) -> bool:
        with self._lock:
            state = self._pairing_state
            self._pairing_state = None
            epoch = self._pairing_epoch
            if state is not None:
                self._pairing_socket = state[0]
        if state is None:
            return False
        sock, actual_fp, peer_der, original_host, deadline = state
        try:
            if actual_fp != expected_fingerprint or host != original_host or time.monotonic() > deadline:
                return False
            secret = compute_pairing_secret(self.client_cert_der, peer_der, pin_code)
            sock.sendall(_pack_frame(_build_pairing_secret(secret)))
            sec_ack = _parse_pb(_read_frame(sock, deadline=min(deadline, time.monotonic() + 15)))
            paired = sec_ack.get(2, [0])[0] == 200 and 41 in sec_ack
            with self._lock:
                if epoch != self._pairing_epoch or time.monotonic() > deadline or not paired:
                    return False
                save_paired_fingerprint(self.cert_dir / "paired_devices.json", host, actual_fp)
                return True
        except Exception:
            return False
        finally:
            with self._lock:
                if self._pairing_socket is sock:
                    self._pairing_socket = None
            self._close_pair_socket(sock)

    def _handshake_control_socket(self, sock: ssl.SSLSocket) -> bool:
        features = None
        active = False
        deadline = time.monotonic() + self.timeout_s
        for _ in range(32):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            sock.settimeout(remaining)
            fields = _parse_pb(_read_frame(sock))
            if 3 in fields:
                return False
            if 8 in fields:
                ping = _parse_pb(fields[8][0]).get(1, [None])[0]
                if type(ping) is not int:
                    return False
                sock.sendall(_pack_frame(_build_remote_ping_response(ping)))
            elif 1 in fields and features is None:
                caps = _parse_pb(fields[1][0]).get(1, [0])[0]
                if type(caps) is not int or not caps & 2:
                    return False
                features = caps & 3
                sock.sendall(_pack_frame(_build_remote_configure(self.client_name, features)))
            elif 2 in fields and features is not None:
                sock.sendall(_pack_frame(_build_remote_set_active(features)))
                active = True
            elif 40 in fields and active and isinstance(fields[40][0], bytes):
                sock.settimeout(self.timeout_s)
                return True
        return False

    @_serial_control
    def connect_control(self, host: str, port: int, expected_fingerprint: str) -> bool:
        self.close_control()
        sock, actual_fp, _ = self._connect_pinned_tls(host, port, expected_fingerprint)
        try:
            if not self._handshake_control_socket(sock):
                sock.close()
                return False
        except Exception:
            sock.close()
            return False
        with self._lock:
            self._control_sock = sock
            self._control_fp = actual_fp
        return True

    @_serial_control
    def heartbeat_and_drain(self) -> bool:
        """Process pending Ping frames on the persistent control socket without blocking."""
        with self._lock:
            sock = self._control_sock
        if sock is None:
            return False
        old_timeout = sock.gettimeout()
        try:
            sock.settimeout(0.05)
            for _ in range(32):
                try:
                    fields = _parse_pb(_read_frame(sock))
                except (socket.timeout, ssl.SSLWantReadError):
                    return True
                if 3 in fields:
                    self.close_control()
                    return False
                if 8 in fields:
                    ping = _parse_pb(fields[8][0]).get(1, [None])[0]
                    if type(ping) is not int:
                        raise ValueError("Invalid ping")
                    sock.sendall(_pack_frame(_build_remote_ping_response(ping)))
            return True
        except Exception:
            self.close_control()
            return False
        finally:
            try:
                sock.settimeout(old_timeout)
            except OSError:
                pass

    @_serial_control
    def send_key(self, key_code: int) -> bool:
        with self._lock:
            sock = self._control_sock
        if sock is None:
            return False
        try:
            sock.sendall(_pack_frame(_build_remote_key_inject(key_code)))
            return True
        except OSError:
            self.close_control()
            return False

    @_serial_control
    def close_control(self) -> None:
        with self._lock:
            sock = self._control_sock
            self._control_sock = None
            self._control_fp = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


class AndroidTvDeviceAdapter(BaseDeviceAdapter):
    """Persistent BaseDeviceAdapter for Android TV Remote v2."""

    def __init__(
        self,
        device: DeviceInfo,
        generation: int,
        on_snapshot_cb=None,
        cert_dir: Optional[Path] = None,
        expected_fingerprint: Optional[str] = None,
    ):
        super().__init__(device, generation, on_snapshot_cb)
        if not is_safe_lan_location(f"https://{device.address}:{device.port}/"):
            raise ValueError(f"Unsafe non-LAN Android TV address: {device.address}")
        self._client = AndroidTvTlsClient(cert_dir=cert_dir)
        self._expected_fp = expected_fingerprint or load_paired_fingerprint(
            self._client.cert_dir / "paired_devices.json", device.address
        )
        self._connected = False

    def _build_snapshot(self, conn_state: str) -> MediaSnapshot:
        caps = frozenset({
            Capability.PLAY_PAUSE,
            Capability.NEXT,
            Capability.PREV,
            # Absolute mute and volume cannot be inferred from key injection.
        })
        return MediaSnapshot(
            target_id=self.device.stable_id,
            generation=self.generation,
            connection_state=conn_state,
            playback_state=PlaybackState.UNKNOWN,
            capabilities=caps,
        )

    async def connect(self) -> bool:
        if self._is_closed:
            return False
        if not self._expected_fp:
            self.emit_snapshot(self._build_snapshot(ConnectionState.AUTH_REQUIRED))
            return False
        ok = await asyncio.to_thread(
            self._client.connect_control, self.device.address, self.device.port, self._expected_fp
        )
        self._connected = ok
        if ok:
            self.emit_snapshot(self._build_snapshot(ConnectionState.READY))
        return ok

    async def disconnect(self) -> None:
        self.close()
        self._connected = False
        await asyncio.to_thread(self._client.close_control)

    async def poll_status(self) -> Optional[MediaSnapshot]:
        if self._is_closed:
            return None
        alive = await asyncio.to_thread(self._client.heartbeat_and_drain)
        if not alive and self._expected_fp and not self._is_closed:
            # Attempt bounded reconnect on persistent session drop
            alive = await asyncio.to_thread(
                self._client.connect_control, self.device.address, self.device.port, self._expected_fp
            )
        self._connected = alive
        state = ConnectionState.READY if alive else ConnectionState.RECONNECTING
        snap = self._build_snapshot(state)
        self.emit_snapshot(snap)
        return snap

    async def execute_command(self, cmd: Command) -> CommandResult:
        if self._is_closed or cmd.is_expired or cmd.generation != self.generation or cmd.target_id != self.device.stable_id:
            return CommandResult(cmd.id, self.device.stable_id, "rejected", "stale, expired, or closed target")
        if not self._connected:
            return CommandResult(cmd.id, self.device.stable_id, "rejected", "not connected")

        key_map = {
            "play_pause": AndroidTvKey.MEDIA_PLAY_PAUSE,
            "next": AndroidTvKey.MEDIA_NEXT,
            "prev": AndroidTvKey.MEDIA_PREVIOUS,
            "volume_up": AndroidTvKey.VOLUME_UP,
            "volume_down": AndroidTvKey.VOLUME_DOWN,

        }
        if cmd.action not in key_map:
            return CommandResult(cmd.id, self.device.stable_id, "unsupported", f"unsupported action {cmd.action}")

        def send_if_current():
            with self._client._control_io_lock:
                if self._is_closed or cmd.is_expired or not self._connected:
                    return False
                return self._client.send_key(key_map[cmd.action])
        sent = await asyncio.to_thread(send_if_current)
        # Note: key injection is local TLS send acknowledgement, not confirmed playback state change
        return CommandResult(
            cmd.id,
            self.device.stable_id,
            "unconfirmed" if sent else "error",
            "Key sent; device playback state not confirmed" if sent else "control socket send failed",
        )
