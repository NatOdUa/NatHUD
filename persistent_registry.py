"""Durable paired-device registry, opt-in for the separate Remote Bot service.
Only owner IDs and SHA-256 of high-entropy credentials persist. Playback data,
leases, pending commands, pairing tickets and result history are never restored.
Single broker process per database; run in a private service state directory.
"""
import hashlib
import hmac
import os
import re
import sqlite3
from pathlib import Path
from bridge_core import Broker, Rejected, ident


def credential_digest(credential):
    if not isinstance(credential, str) or not credential.isascii() or not 32 <= len(credential) <= 512:
        raise Rejected('not authorized')
    return hashlib.sha256(b'NatHUD credential v1\0' + credential.encode('utf-8')).hexdigest()


class PersistentBroker(Broker):
    def __init__(self, path, **kwargs):
        super().__init__(**kwargs)
        self.path = Path(path).expanduser().absolute()
        if not self.path.parent.is_dir() or self.path.is_symlink():
            raise ValueError('use an existing private state directory and a regular registry file')
        # Set permissions before SQLite creates the database. Windows ACLs are
        # the deploying operator's responsibility, not implied by chmod.
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600) if not self.path.exists() else None
        if fd is not None:
            os.close(fd)
        if not self.path.is_file():
            raise ValueError('invalid registry file')
        if os.name != 'nt' and self.path.stat().st_mode & 0o077:
            raise ValueError('registry file must be private (0600)')
        self._db = sqlite3.connect(str(self.path), timeout=3, check_same_thread=False)
        try:
            with self._db:
                self._db.execute('CREATE TABLE IF NOT EXISTS devices (device TEXT PRIMARY KEY, owner TEXT NOT NULL, digest TEXT NOT NULL)')
            for device, owner, digest in self._db.execute('SELECT device, owner, digest FROM devices'):
                ident(device); ident(owner)
                if not re.fullmatch(r'[0-9a-f]{64}', digest):
                    raise ValueError('invalid registry digest')
                super().register(device, owner, digest)
        except Exception:
            self._db.close()
            raise

    def register(self, device, owner, credential):
        with self._lock:
            ident(device); ident(owner)
            if device in self.devices:
                raise Rejected('invalid registration')
            digest = credential_digest(credential)
            try:
                with self._db:
                    self._db.execute('INSERT INTO devices VALUES (?, ?, ?)', (device, owner, digest))
            except sqlite3.Error as exc:
                raise Rejected('registry unavailable') from exc
            super().register(device, owner, digest)

    def connect(self, device, credential):
        return super().connect(device, credential_digest(credential))

    def _remove(self, device):
        try:
            with self._db:
                cursor = self._db.execute('DELETE FROM devices WHERE device=?', (device,))
                if cursor.rowcount != 1:
                    raise Rejected('registry mismatch')
        except sqlite3.Error as exc:
            raise Rejected('registry unavailable') from exc
        d = self._device(device)
        self._invalidate(d)
        del self.devices[device]

    def revoke(self, device, credential):
        with self._lock:
            d = self._device(device)
            if not hmac.compare_digest(d.credential, credential_digest(credential)):
                raise Rejected('not authorized')
            self._remove(device)

    def revoke_owner(self, owner, device):
        with self._lock:
            self._owner(owner, device)
            self._remove(device)

    def close(self):
        with self._lock:
            for d in self.devices.values():
                self._invalidate(d); d.lease=''; d.snapshot=None
            self._db.close()
