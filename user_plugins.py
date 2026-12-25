"""Opt-in user plugin engine for NatHUD.

Disabled by default (user_plugins_enabled = False): when disabled, this module
is never imported and the plugins directory is never scanned.
"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import logging
import queue
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

PLUGIN_ID_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,47}$')
_SUPPORTED_TYPES = {'str', 'string', 'int', 'bool', 'url'}
_logger = logging.getLogger('NatHUD.plugins')


def plugins_root_dir(config_path: str) -> Path:
    return Path(config_path).resolve().parent / 'user_plugins'


def is_valid_plugin_id(pid: Any) -> bool:
    return isinstance(pid, str) and bool(PLUGIN_ID_RE.fullmatch(pid))


def _is_safe_child(child: Path, root: Path) -> bool:
    try:
        if child.is_symlink():
            return False
        rc = child.resolve()
        rr = root.resolve()
        rc.relative_to(rr)
        return True
    except (OSError, ValueError):
        return False


class PluginSecretStore:
    """Stores secret plugin fields in Windows Credential Manager (never config.json)."""

    def __init__(self, backend=None):
        self._backend = backend

    @staticmethod
    def _target(plugin_id: str, key: str) -> str:
        return f'NatHUD/UserPlugin/{plugin_id}/{key}'

    def _win_read(self, target: str) -> str:
        if sys.platform != 'win32':
            return ''
        from ctypes import wintypes

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [
                ('Flags', wintypes.DWORD),
                ('Type', wintypes.DWORD),
                ('TargetName', wintypes.LPWSTR),
                ('Comment', wintypes.LPWSTR),
                ('LastWritten', wintypes.FILETIME),
                ('CredentialBlobSize', wintypes.DWORD),
                ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)),
                ('Persist', wintypes.DWORD),
                ('AttributeCount', wintypes.DWORD),
                ('Attributes', ctypes.c_void_p),
                ('TargetAlias', wintypes.LPWSTR),
                ('UserName', wintypes.LPWSTR),
            ]

        adv = ctypes.WinDLL('advapi32', use_last_error=True)
        adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
        adv.CredReadW.restype = wintypes.BOOL
        adv.CredFree.argtypes = [ctypes.c_void_p]
        ptr = ctypes.POINTER(CREDENTIAL)()
        if not adv.CredReadW(target, 1, 0, ctypes.byref(ptr)):
            return ''
        try:
            cred = ptr.contents
            if not cred.CredentialBlobSize or not cred.CredentialBlob:
                return ''
            raw = ctypes.string_at(cred.CredentialBlob, int(cred.CredentialBlobSize))
            return raw.decode('utf-16-le', errors='replace')
        finally:
            adv.CredFree(ptr)

    def _win_write(self, target: str, value: str) -> bool:
        if sys.platform != 'win32':
            return False
        from ctypes import wintypes

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [
                ('Flags', wintypes.DWORD),
                ('Type', wintypes.DWORD),
                ('TargetName', wintypes.LPWSTR),
                ('Comment', wintypes.LPWSTR),
                ('LastWritten', wintypes.FILETIME),
                ('CredentialBlobSize', wintypes.DWORD),
                ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)),
                ('Persist', wintypes.DWORD),
                ('AttributeCount', wintypes.DWORD),
                ('Attributes', ctypes.c_void_p),
                ('TargetAlias', wintypes.LPWSTR),
                ('UserName', wintypes.LPWSTR),
            ]

        adv = ctypes.WinDLL('advapi32', use_last_error=True)
        adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
        adv.CredWriteW.restype = wintypes.BOOL
        blob = value.encode('utf-16-le')
        buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = CREDENTIAL()
        cred.Type = 1  # CRED_TYPE_GENERIC
        cred.TargetName = target
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = buf
        cred.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = 'nathud-plugin'
        return bool(adv.CredWriteW(ctypes.byref(cred), 0))

    def _win_delete(self, target: str) -> bool:
        if sys.platform != 'win32':
            return False
        from ctypes import wintypes
        adv = ctypes.WinDLL('advapi32', use_last_error=True)
        adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        adv.CredDeleteW.restype = wintypes.BOOL
        return bool(adv.CredDeleteW(target, 1, 0))

    def get(self, plugin_id: str, key: str) -> str:
        t = self._target(plugin_id, key)
        if self._backend is not None:
            return str(self._backend.get(t, '') or '')
        try:
            return self._win_read(t)
        except Exception:
            return ''

    def set(self, plugin_id: str, key: str, value: str) -> bool:
        t = self._target(plugin_id, key)
        val = str(value or '')
        if self._backend is not None:
            if val:
                self._backend[t] = val
            else:
                self._backend.pop(t, None)
            return True
        try:
            return self._win_write(t, val) if val else self._win_delete(t)
        except Exception:
            return False


@dataclass
class PluginInfo:
    id: str
    name: str
    version: str
    description: str
    icon: str
    provides_source: bool
    settings_schema: list[dict[str, Any]]
    plugin_dir: Path
    entry_path: Path
    status: str = 'disabled'  # 'disabled' | 'active' | 'error'
    last_error: str = ''
    last_state: dict[str, Any] = field(default_factory=dict)
    actions: list[dict[str, str]] = field(default_factory=list)


class PluginAPI:
    """Minimal safe surface handed to Plugin(api)."""

    def __init__(
        self,
        info: PluginInfo,
        settings_getter: Callable[[str, str, Any], Any],
        toast_cb: Optional[Callable[[str], None]] = None,
    ):
        self.plugin_id = info.id
        self.plugin_dir = str(info.plugin_dir)
        self._settings_getter = settings_getter
        self._toast_cb = toast_cb

    def get_setting(self, key: str, default: Any = None) -> Any:
        return self._settings_getter(self.plugin_id, str(key), default)

    def log(self, message: str) -> None:
        _logger.info('[plugin:%s] %s', self.plugin_id, str(message)[:500])

    def toast(self, message: str) -> None:
        if self._toast_cb is not None:
            try:
                self._toast_cb(str(message)[:200])
            except Exception:
                pass


def sanitize_state(raw: Any) -> dict[str, Any]:
    """Clamp plugin-returned state dictionary to safe bounded values."""
    if not isinstance(raw, dict):
        return {'connected': False}

    def _s(k: str, limit: int = 512) -> str:
        v = raw.get(k)
        return str(v)[:limit] if v is not None else ''

    def _f(k: str, lo: float = 0.0, hi: float = 864000.0) -> float:
        v = raw.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return 0.0
        if v != v:  # NaN
            return 0.0
        return max(lo, min(hi, float(v)))

    art = _s('art_url', 1024).strip()
    if art and not (art.startswith('https://') or art.startswith('http://')):
        art = ''

    vol = raw.get('volume')
    if isinstance(vol, bool) or not isinstance(vol, (int, float)):
        vol_pct: Optional[int] = None
    else:
        vol_pct = max(0, min(150, int(round(float(vol)))))

    caps_raw = raw.get('capabilities')
    if isinstance(caps_raw, (list, tuple, set)):
        caps = sorted({str(c)[:32] for c in caps_raw if isinstance(c, str)})
    else:
        caps = ['play_pause', 'next', 'prev', 'volume', 'mute']

    return {
        'connected': bool(raw.get('connected', True)),
        'title': _s('title', 512),
        'artist': _s('artist', 512),
        'album': _s('album', 512),
        'art_url': art,
        'position': _f('position', 0.0, 864000.0),
        'duration': _f('duration', 0.0, 864000.0),
        'is_playing': bool(raw.get('is_playing', False)),
        'volume': vol_pct,
        'is_muted': bool(raw.get('is_muted', False)) if raw.get('is_muted') is not None else None,
        'capabilities': caps,
        'observed_at': time.monotonic(),
    }


def sanitize_actions(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:64]:
        if not isinstance(item, dict):
            continue
        aid = str(item.get('id') or '').strip()[:64]
        label = str(item.get('label') or aid).strip()[:80]
        group = str(item.get('group') or '').strip()[:40]
        if aid:
            out.append({'id': aid, 'label': label, 'group': group})
    return out


class PluginManager:
    """Discovers, isolates, polls, and dispatches commands to user plugins."""

    def __init__(
        self,
        root_dir: Path,
        secret_store: Optional[PluginSecretStore] = None,
        toast_cb: Optional[Callable[[str], None]] = None,
        poll_interval: float = 1.0,
    ):
        self.root_dir = Path(root_dir)
        self.secrets = secret_store if secret_store is not None else PluginSecretStore()
        self._toast_cb = toast_cb
        self._poll_interval = max(0.25, float(poll_interval))
        self._lock = threading.Lock()
        self._plugins: dict[str, PluginInfo] = {}
        self._instances: dict[str, Any] = {}
        self._settings_cache: dict[str, dict[str, Any]] = {}
        self._stop = threading.Event()
        self._poll_thread: Optional[threading.Thread] = None
        self._cmd_queue: queue.Queue = queue.Queue(maxsize=64)
        self._cmd_thread: Optional[threading.Thread] = None

    def discover(self) -> list[PluginInfo]:
        """Scan root_dir for valid <id>/plugin.json + main.py manifests without importing code."""
        found: dict[str, PluginInfo] = {}
        if not self.root_dir.exists() or not self.root_dir.is_dir():
            with self._lock:
                self._plugins = {}
            return []
        for entry in sorted(self.root_dir.iterdir()):
            if not entry.is_dir() or not is_valid_plugin_id(entry.name):
                continue
            if not _is_safe_child(entry, self.root_dir):
                continue
            manifest_path = entry / 'plugin.json'
            main_path = entry / 'main.py'
            if not (manifest_path.is_file() and main_path.is_file()):
                continue
            if not (_is_safe_child(manifest_path, entry) and _is_safe_child(main_path, entry)):
                continue
            try:
                raw = json.loads(manifest_path.read_text(encoding='utf-8'))
                if not isinstance(raw, dict):
                    continue
                pid = str(raw.get('id') or entry.name).strip()
                if pid != entry.name or not is_valid_plugin_id(pid):
                    continue
                schema: list[dict[str, Any]] = []
                for field_def in raw.get('settings', []) or []:
                    if not isinstance(field_def, dict):
                        continue
                    fkey = str(field_def.get('key') or '').strip()
                    if not fkey or not re.fullmatch(r'[a-zA-Z0-9_]{1,48}', fkey):
                        continue
                    ftype = str(field_def.get('type') or 'str').lower()
                    if ftype not in _SUPPORTED_TYPES:
                        ftype = 'str'
                    schema.append({
                        'key': fkey,
                        'label': str(field_def.get('label') or fkey)[:80],
                        'type': ftype,
                        'default': field_def.get('default', '' if ftype != 'bool' else False),
                        'secret': bool(field_def.get('secret', False)),
                        'placeholder': str(field_def.get('placeholder') or '')[:120],
                    })
                info = PluginInfo(
                    id=pid,
                    name=str(raw.get('name') or pid)[:64],
                    version=str(raw.get('version') or '1.0.0')[:24],
                    description=str(raw.get('description') or '')[:240],
                    icon=str(raw.get('icon') or '🧩')[:4],
                    provides_source=bool(raw.get('provides_source', True)),
                    settings_schema=schema,
                    plugin_dir=entry,
                    entry_path=main_path,
                )
                with self._lock:
                    prev = self._plugins.get(pid)
                    if prev is not None and pid in self._instances:
                        info.status = prev.status
                        info.last_error = prev.last_error
                        info.last_state = prev.last_state
                        info.actions = prev.actions
                found[pid] = info
            except Exception as exc:
                _logger.warning('Skipping invalid plugin manifest %s: %s', entry.name, exc)
        with self._lock:
            self._plugins = found
            return list(found.values())

    def list_plugins(self) -> list[PluginInfo]:
        with self._lock:
            return list(self._plugins.values())

    def get_plugin(self, plugin_id: str) -> Optional[PluginInfo]:
        with self._lock:
            return self._plugins.get(plugin_id)

    def _get_setting(self, plugin_id: str, key: str, default: Any = None) -> Any:
        info = self.get_plugin(plugin_id)
        if info is not None:
            for item in info.settings_schema:
                if item['key'] == key and item.get('secret'):
                    val = self.secrets.get(plugin_id, key)
                    return val if val != '' else default
        with self._lock:
            return self._settings_cache.get(plugin_id, {}).get(key, default)

    def _load_one(self, pid: str) -> bool:
        with self._lock:
            info = self._plugins.get(pid)
            if info is None or pid in self._instances:
                return pid in self._instances
        try:
            mod_name = f'_nathud_user_plugin_{pid}'
            spec = importlib.util.spec_from_file_location(mod_name, str(info.entry_path))
            if spec is None or spec.loader is None:
                raise RuntimeError('Failed to create module spec')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls = getattr(module, 'Plugin', None)
            if cls is None:
                raise RuntimeError('Missing Plugin class in main.py')
            api = PluginAPI(info, self._get_setting, self._toast_cb)
            inst = cls(api)
            if hasattr(inst, 'on_load'):
                inst.on_load()
            actions = sanitize_actions(inst.get_actions()) if hasattr(inst, 'get_actions') else []
            with self._lock:
                self._instances[pid] = inst
                info.status = 'active'
                info.last_error = ''
                info.actions = actions
            return True
        except Exception as exc:
            with self._lock:
                info.status = 'error'
                info.last_error = str(exc)[:300]
            _logger.warning('Failed to load plugin %s: %s', pid, exc)
            return False

    def _unload_one(self, pid: str) -> None:
        with self._lock:
            inst = self._instances.pop(pid, None)
            info = self._plugins.get(pid)
            if info is not None:
                info.status = 'disabled'
                info.last_state = {}
                info.actions = []
        if inst is not None and hasattr(inst, 'on_unload'):
            try:
                inst.on_unload()
            except Exception as exc:
                _logger.warning('Plugin %s on_unload failed: %s', pid, exc)

    def sync_from_config(self, cfg: dict[str, Any]) -> None:
        self.discover()
        active_ids = {
            pid for pid in (cfg.get('user_plugins_active') or [])
            if is_valid_plugin_id(pid)
        }
        raw_cfg = cfg.get('user_plugins_config') or {}
        with self._lock:
            self._settings_cache = {
                k: dict(v) for k, v in raw_cfg.items()
                if is_valid_plugin_id(k) and isinstance(v, dict)
            }
            currently_loaded = set(self._instances.keys())
            known = set(self._plugins.keys())
        for pid in currently_loaded - active_ids:
            self._unload_one(pid)
        for pid in currently_loaded - known:
            self._unload_one(pid)
        for pid in sorted(active_ids & known):
            self._load_one(pid)
        self._ensure_workers()

    def _ensure_workers(self) -> None:
        with self._lock:
            has_loaded = bool(self._instances)
            has_source = any(
                (p.provides_source and pid in self._instances)
                for pid, p in self._plugins.items()
            )
            if has_loaded:
                self._stop.clear()
                if self._cmd_thread is None or not self._cmd_thread.is_alive():
                    self._cmd_thread = threading.Thread(
                        target=self._cmd_loop, name='NatHUDPluginCmd', daemon=True
                    )
                    self._cmd_thread.start()
            if has_source:
                if self._poll_thread is None or not self._poll_thread.is_alive():
                    self._poll_thread = threading.Thread(
                        target=self._poll_loop, name='NatHUDPluginPoll', daemon=True
                    )
                    self._poll_thread.start()
            if not has_loaded:
                self._stop.set()

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                targets = [
                    (pid, self._instances[pid], self._plugins[pid])
                    for pid in list(self._instances)
                    if pid in self._plugins and self._plugins[pid].provides_source
                ]
            if not targets:
                return
            for pid, inst, info in targets:
                if self._stop.is_set():
                    return
                try:
                    raw = inst.get_state() if hasattr(inst, 'get_state') else None
                    st = sanitize_state(raw)
                    acts = sanitize_actions(inst.get_actions()) if hasattr(inst, 'get_actions') else info.actions
                    with self._lock:
                        info.last_state = st
                        info.actions = acts
                        if info.status == 'error':
                            info.status = 'active'
                            info.last_error = ''
                except Exception as exc:
                    with self._lock:
                        info.last_state = {'connected': False}
                        info.last_error = str(exc)[:240]
            self._stop.wait(self._poll_interval)

    def _cmd_loop(self) -> None:
        while not self._stop.is_set():
            try:
                pid, action, value, cb = self._cmd_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            with self._lock:
                inst = self._instances.get(pid)
                info = self._plugins.get(pid)
            ok = False
            msg = ''
            if inst is not None and hasattr(inst, 'on_command'):
                try:
                    res = inst.on_command(action, value)
                    if isinstance(res, tuple) and len(res) == 2:
                        ok, msg = bool(res[0]), str(res[1] or '')
                    else:
                        ok = bool(res) if res is not None else True
                except Exception as exc:
                    msg = str(exc)[:200]
                    if info is not None:
                        with self._lock:
                            info.last_error = msg
            if cb is not None:
                try:
                    cb(ok, msg)
                except Exception:
                    pass

    def get_source_state(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            info = self._plugins.get(plugin_id)
            if info is None or plugin_id not in self._instances:
                return {'connected': False}
            return dict(info.last_state)

    def get_source_plugins(self) -> list[PluginInfo]:
        with self._lock:
            return [
                self._plugins[pid]
                for pid in sorted(self._instances)
                if pid in self._plugins and self._plugins[pid].provides_source
            ]

    def dispatch_command(
        self,
        plugin_id: str,
        action: str,
        value: Any = None,
        callback: Optional[Callable[[bool, str], None]] = None,
    ) -> bool:
        with self._lock:
            if plugin_id not in self._instances:
                return False
        self._ensure_workers()
        try:
            self._cmd_queue.put_nowait((plugin_id, str(action), value, callback))
            return True
        except queue.Full:
            return False

    def unload_all(self, timeout: float = 1.0) -> None:
        self._stop.set()
        with self._lock:
            pids = list(self._instances.keys())
        for pid in pids:
            self._unload_one(pid)
        for t in (self._poll_thread, self._cmd_thread):
            if t is not None and t.is_alive() and t is not threading.current_thread():
                t.join(timeout=timeout)
        self._poll_thread = None
        self._cmd_thread = None
