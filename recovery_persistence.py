"""Single-writer, latest-value configuration persistence (no Qt calls in worker)."""
from copy import deepcopy
import json
import os
import secrets
import socket
import threading
import time
from pathlib import Path
from music_support import atomic_json_write, read_json_object, assert_finite_json
from recovery_logging import safe_failure


class ConfigWriter:
    def __init__(self, path, *, delay=.35, writer=atomic_json_write, clock=time.monotonic):
        self.path=Path(path); self.delay=delay; self.writer=writer; self.clock=clock
        self.cv=threading.Condition(); self.pending=None; self.revision=0
        self.saved=0; self.failed=0; self.closed=False; self.thread=None

    def submit(self, value):
        # Copy on the caller thread so subsequent GUI mutations cannot change the payload.
        try:assert_finite_json(value)
        except ValueError as exc:
            safe_failure('Config validation',exc);return False
        data=deepcopy(value)
        with self.cv:
            if self.closed:return False
            self.revision+=1
            self.pending=(self.revision,data,self.clock()+self.delay)
            if self.thread is None:
                self.thread=threading.Thread(target=self._run,name='NatHUD config writer',daemon=True)
                self.thread.start()
            self.cv.notify_all()
            return True

    def _run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.pending is not None or self.closed)
                if self.pending is None:return
                rev,data,due=self.pending
                remaining=due-self.clock()
                if not self.closed and remaining>0:
                    self.cv.wait(remaining);continue
                self.pending=None
            ok=False
            try:self.writer(self.path,data);ok=True
            except Exception as exc:safe_failure('Config writer',exc)
            with self.cv:
                if ok:self.saved=rev
                else:self.failed=rev
                self.cv.notify_all()

    def close(self, timeout=2.):
        # Only shutdown waits; GUI edits and geometry changes never wait for I/O.
        with self.cv:
            self.closed=True; self.cv.notify_all(); thread=self.thread
        if thread is not None:thread.join(timeout)
        with self.cv:return self.saved==self.revision and not (thread and thread.is_alive())


def quarantine_invalid_profile(path):
    """Return a local quarantine path only when existing profile cannot be parsed.
    The original is moved, not copied; this may contain secrets and must stay local.
    An unreadable file or failed rename raises instead of allowing overwrite.
    """
    path=Path(path)
    if not path.exists():return None
    try:read_json_object(path)
    except (ValueError,UnicodeError):
        backup=path.with_name(path.name+'.invalid-'+str(time.time_ns()))
        path.rename(backup);return backup
    return None


def wake_file_path(config_path) -> str:
    """Return the per-profile loopback wake descriptor path."""
    return os.path.realpath(str(config_path)) + '.wake'


class SingleInstanceWakeServer:
    """Tiny authenticated localhost wake server for reopening a hidden running HUD."""

    def __init__(self, config_path, on_wake):
        self._path = Path(wake_file_path(config_path))
        self._on_wake = on_wake
        self._token = secrets.token_hex(16)
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.bind(('127.0.0.1', 0))
        self._sock.listen(4)
        self._sock.settimeout(0.5)
        self.port = int(self._sock.getsockname()[1])
        atomic_json_write(self._path, {'port': self.port, 'token': self._token})
        self._thread = threading.Thread(target=self._run, name='NatHUD wake server', daemon=True)
        self._thread.start()

    def _run(self):
        expected = f'WAKE {self._token}'
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                conn.settimeout(0.5)
                data = conn.recv(128)
                line = data.decode('ascii', errors='ignore').strip()
                if line == expected:
                    conn.sendall(b'OK\n')
                    try:
                        self._on_wake()
                    except Exception as exc:
                        safe_failure('Wake callback', exc)
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def close(self):
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        try:
            if self._path.exists():
                payload = read_json_object(self._path)
                if payload.get('token') == self._token:
                    self._path.unlink()
        except Exception:
            pass


def try_wake_running_instance(config_path, timeout=0.6) -> bool:
    """Signal an already-running NatHUD instance for the same profile to show itself."""
    try:
        path = Path(wake_file_path(config_path))
        if not path.exists():
            return False
        payload = read_json_object(path)
        port = payload.get('port')
        token = payload.get('token')
        if type(port) is not int or not (1 <= port <= 65535) or not isinstance(token, str) or not token:
            return False
        with socket.create_connection(('127.0.0.1', port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(f'WAKE {token}\n'.encode('ascii'))
            resp = sock.recv(16)
            return resp.startswith(b'OK')
    except Exception:
        return False
