"""Opt-in v2.29.0 extras: Sleep Timer + Fade-Out, Auto-Ducking & Share Codes.

Pure helpers stay Qt-free and mixer-free so module import never triggers
WASAPI / COM / pycaw loading (preserving 0% idle overhead).
"""
from __future__ import annotations

import base64
import json
import re
import time
from typing import Optional
import zlib

SHARE_PREFIX = 'NATHUD1:'
MAX_SHARE_CODE_LEN = 8192
MAX_DECOMPRESSED_BYTES = 32768
_HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
_ALLOWED_THEME_COLOR_KEYS = (
    'bg', 'surface', 'border', 'accent', 'accent_sec', 'accent_alt',
    'text', 'text_muted', 'btn_bg', 'btn_border', 'btn_hover', 'play_text',
)

DEFAULT_VOICE_APPS = frozenset({
    'discord.exe',
    'telegram.exe',
    'zoom.exe',
    'teams.exe',
    'ms-teams.exe',
    'skype.exe',
    'viber.exe',
    'mumble.exe',
    'ts3client_win64.exe',
    'slack.exe',
})


def _clamp_pct(value) -> int:
    try:
        import math
        v = float(value)
        if not math.isfinite(v):
            return 0
        return max(0, min(100, int(round(v))))
    except (TypeError, ValueError, OverflowError):
        return 0


# ── Shareable Theme & Layout Codes (NATHUD1:...) ─────────────────────────────

def _sanitize_theme_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError('Theme payload must be a dict')
    out: dict[str, str] = {}
    name = str(payload.get('name') or 'Shared Theme').strip()[:40]
    out['name'] = name or 'Shared Theme'
    for k in _ALLOWED_THEME_COLOR_KEYS:
        val = str(payload.get(k) or '').strip()
        if not _HEX_COLOR_RE.match(val):
            raise ValueError(f'Invalid color for {k}: {val!r}')
        out[k] = val.lower()
    return out


def encode_share_code(kind: str, payload: dict) -> str:
    if kind not in ('theme', 'layout'):
        raise ValueError(f'Unsupported share kind: {kind!r}')
    if not isinstance(payload, dict):
        raise ValueError('Payload must be a dict')
    clean = _sanitize_theme_payload(payload) if kind == 'theme' else dict(payload)
    raw = json.dumps({'v': 1, 'k': kind, 'd': clean}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(raw) > 16384:
        raise ValueError('Share payload too large')
    compressed = zlib.compress(raw, level=9)
    encoded = base64.urlsafe_b64encode(compressed).decode('ascii').rstrip('=')
    code = f'{SHARE_PREFIX}{encoded}'
    if len(code) > MAX_SHARE_CODE_LEN:
        raise ValueError('Encoded share code too large')
    return code


def decode_share_code(code: str) -> tuple[str, dict]:
    if not isinstance(code, str):
        raise ValueError('Share code must be a string')
    s = code.strip()
    if not s.startswith(SHARE_PREFIX) or len(s) > MAX_SHARE_CODE_LEN:
        raise ValueError('Invalid share code prefix or length')
    b64 = s[len(SHARE_PREFIX):]
    pad = (-len(b64)) % 4
    try:
        compressed = base64.urlsafe_b64decode((b64 + ('=' * pad)).encode('ascii'))
    except Exception as exc:
        raise ValueError('Invalid base64 payload') from exc
    try:
        decomp = zlib.decompressobj()
        raw = decomp.decompress(compressed, MAX_DECOMPRESSED_BYTES + 1)
        if len(raw) > MAX_DECOMPRESSED_BYTES or not decomp.eof:
            raise ValueError('Decompressed payload too large')
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Corrupt compressed payload') from exc
    try:
        env = json.loads(raw.decode('utf-8'))
    except Exception as exc:
        raise ValueError('Invalid JSON payload') from exc
    if not isinstance(env, dict) or env.get('v') != 1:
        raise ValueError('Unsupported share code version')
    kind = env.get('k')
    data = env.get('d')
    if kind == 'theme':
        return 'theme', _sanitize_theme_payload(data)
    if kind == 'layout' and isinstance(data, dict):
        return 'layout', data
    raise ValueError('Unsupported share code content')


# ── Sleep Timer + Smooth Fade-Out ────────────────────────────────────────────

def fade_volume_level(start_vol: int, remaining_sec: float, fade_sec: float = 30.0) -> int:
    sv = _clamp_pct(start_vol)
    rem = float(remaining_sec)
    fs = max(1.0, float(fade_sec))
    if rem >= fs:
        return sv
    if rem <= 0.0:
        return 0
    ratio = max(0.0, min(1.0, rem / fs))
    return max(0, min(sv, int(round(sv * ratio))))


class SleepTimerController:
    """Lazy 1-second timer that fades volume down and pauses active playback."""

    def __init__(self, hud):
        from qt_compat.QtCore import QTimer
        self.hud = hud
        self._end_ts: Optional[float] = None
        self._fade_sec: float = 30.0
        self._start_vol: Optional[int] = None
        self._last_sent_vol: Optional[int] = None
        self._timer = QTimer(hud)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def is_active(self) -> bool:
        return self._end_ts is not None and self._timer.isActive()

    def remaining_seconds(self) -> int:
        if self._end_ts is None:
            return 0
        return max(0, int(round(self._end_ts - time.monotonic())))

    def _read_volume(self) -> Optional[int]:
        slider = getattr(self.hud, 'vol_slider', None)
        if slider is not None:
            try:
                return _clamp_pct(slider.value())
            except Exception:
                pass
        return None

    def _is_playing(self) -> bool:
        if hasattr(self.hud, 'remote_mgr') and self.hud.remote_mgr.is_remote_active:
            snap = getattr(self.hud.remote_mgr, 'last_snapshot', None)
            if snap is not None and hasattr(snap, 'playback_state'):
                return str(getattr(snap.playback_state, 'name', snap.playback_state)).upper() == 'PLAYING'
        if hasattr(self.hud, 'smtc') and self.hud.smtc is not None:
            try:
                st = self.hud.smtc.get_state()
                if st.get('has_session') and getattr(self.hud, '_active_source', '') == 'smtc':
                    return bool(st.get('is_playing'))
            except Exception:
                pass
        try:
            poller = getattr(self.hud, '_mpv_poller', None)
            if poller is not None:
                cur = poller.current()
                if 'pause' in cur:
                    return not bool(cur.get('pause'))
        except Exception:
            pass
        return bool(getattr(self.hud, '_last_is_playing', False))

    def _apply_volume(self, vol: int):
        if hasattr(self.hud, '_set_volume_universal'):
            try:
                self.hud._set_volume_universal(vol)
            except Exception:
                pass

    def start(self, minutes: int, fade_sec: int = 30):
        mins = max(1, min(360, int(minutes)))
        self._fade_sec = float(max(5, min(120, int(fade_sec))))
        self._end_ts = time.monotonic() + mins * 60.0
        self._start_vol = None
        self._last_sent_vol = None
        if not self._timer.isActive():
            self._timer.start()
        if hasattr(self.hud, '_show_toast'):
            tr = getattr(self.hud, 'ui', lambda s: s)
            dur_lbl = tr(f'{mins} мин') if mins in (15, 30, 45, 60) else f'{mins}m'
            self.hud._show_toast(f"{tr('Таймер сна включён')}: {dur_lbl}")

    def cancel(self, restore_volume: bool = True, notify: bool = True):
        if self._timer.isActive():
            self._timer.stop()
        sv = self._start_vol
        self._end_ts = None
        self._start_vol = None
        self._last_sent_vol = None
        if restore_volume and sv is not None:
            self._apply_volume(sv)
        if notify and hasattr(self.hud, '_show_toast'):
            tr = getattr(self.hud, 'ui', lambda s: s)
            self.hud._show_toast(tr('Таймер сна отменён'))

    def teardown(self):
        self.cancel(restore_volume=True, notify=False)

    def _tick(self):
        from qt_compat.QtCore import QTimer
        if self._end_ts is None:
            self._timer.stop()
            return
        rem = self._end_ts - time.monotonic()
        if rem <= self._fade_sec and self._start_vol is None:
            self._start_vol = self._read_volume()
        if rem <= 0.0:
            sv = self._start_vol
            self._timer.stop()
            self._end_ts = None
            self._start_vol = None
            self._last_sent_vol = None
            if self._is_playing() and hasattr(self.hud, '_toggle_play_pause'):
                try:
                    self.hud._toggle_play_pause()
                except Exception:
                    pass
            if sv is not None:
                QTimer.singleShot(450, lambda v=sv: self._apply_volume(v))
            if hasattr(self.hud, '_show_toast'):
                tr = getattr(self.hud, 'ui', lambda s: s)
                self.hud._show_toast(tr('Таймер сна завершён'))
            return
        if self._start_vol is not None and rem <= self._fade_sec:
            target = fade_volume_level(self._start_vol, rem, self._fade_sec)
            if target != self._last_sent_vol:
                self._last_sent_vol = target
                self._apply_volume(target)


# ── Auto-Ducking for Voice / Calls (opt-in, lazy WASAPI) ─────────────────────

def evaluate_ducking_state(apps, voice_apps=DEFAULT_VOICE_APPS, peak_threshold: float = 0.03) -> bool:
    for ch in apps or ():
        key = str(getattr(ch, 'key', '') or '').strip().lower()
        if key not in voice_apps:
            continue
        if getattr(ch, 'muted', False) or not getattr(ch, 'active', False):
            continue
        try:
            peak = float(getattr(ch, 'peak', 0.0) or 0.0)
        except (TypeError, ValueError):
            peak = 0.0
        if peak >= peak_threshold:
            return True
    return False


def ducked_volume(original_vol: int, reduction_pct: int) -> int:
    orig = _clamp_pct(original_vol)
    red = max(10, min(85, int(reduction_pct)))
    if orig <= 0:
        return 0
    return max(5, min(orig, int(round(orig * (100 - red) / 100.0))))


class AutoDuckingController:
    """Strictly lazy WASAPI voice-detection ducker (0 imports when disabled)."""

    def __init__(self, hud):
        from qt_compat.QtCore import QTimer
        self.hud = hud
        self._backend = None
        self._saved_vols: dict[str, int] = {}
        self._last_voice_ts: float = 0.0
        self._hold_sec: float = 1.5
        self._timer = QTimer(hud)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)

    def apply_config(self):
        want = bool(self.hud.cfg.get('auto_ducking_enabled', False))
        if want:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self.teardown()

    def _ensure_backend(self):
        if self._backend is None:
            from mixer_backend import WinAudioMixerBackend
            self._backend = WinAudioMixerBackend()
        return self._backend

    def _restore_ducked(self):
        if not self._saved_vols:
            return
        saved = dict(self._saved_vols)
        self._saved_vols.clear()
        if self._backend is None:
            return
        for key, vol in saved.items():
            try:
                self._backend.set_app_volume(key, vol)
            except Exception:
                continue

    def teardown(self):
        if self._timer.isActive():
            self._timer.stop()
        self._restore_ducked()
        if self._backend is not None:
            try:
                self._backend.release()
            except Exception:
                pass
            self._backend = None

    def _tick(self):
        if not self.hud.cfg.get('auto_ducking_enabled', False):
            self.teardown()
            return
        try:
            backend = self._ensure_backend()
            snap = backend.snapshot(include_inactive=False)
        except Exception:
            return
        now = time.monotonic()
        speaking = evaluate_ducking_state(snap.apps)
        if speaking:
            self._last_voice_ts = now
            if not self._saved_vols:
                red = int(self.hud.cfg.get('auto_ducking_percent', 50) or 50)
                for ch in snap.apps:
                    k = str(getattr(ch, 'key', '') or '').strip().lower()
                    if not k or k in DEFAULT_VOICE_APPS or k == '_system':
                        continue
                    if getattr(ch, 'muted', False) or not getattr(ch, 'active', False):
                        continue
                    orig = _clamp_pct(getattr(ch, 'volume', 100))
                    target = ducked_volume(orig, red)
                    if target < orig:
                        try:
                            backend.set_app_volume(ch.key, target)
                            self._saved_vols[ch.key] = orig
                        except Exception:
                            continue
        elif self._saved_vols and (now - self._last_voice_ts) >= self._hold_sec:
            self._restore_ducked()
