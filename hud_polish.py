"""Opt-in visual polish, Dynamic Pill, Smart Dodge & Mixer Audio Profiles.

Pure geometry and profile helpers stay Qt-free so headless tests verify every
policy rule directly. Runtime timers start ONLY when the corresponding opt-in
config flag is enabled (0% idle overhead by default).
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Optional


def _clamp_pct(value) -> int:
    try:
        import math
        v = float(value)
        if not math.isfinite(v):
            return 0
        return max(0, min(100, int(round(v))))
    except (TypeError, ValueError, OverflowError):
        return 0

IGNORED_DODGE_CLASSES = frozenset({
    'Progman',
    'WorkerW',
    'Shell_TrayWnd',
    'Shell_SecondaryTrayWnd',
    'NotifyIconOverflowWindow',
    'Windows.UI.Core.CoreWindow',
})

MAX_AUDIO_PROFILES = 12


def rects_overlap(a, b, pad: int = 0) -> bool:
    ax, ay, aw, ah = (int(v) for v in a)
    bx, by, bw, bh = (int(v) for v in b)
    if aw <= 0 or ah <= 0 or bw <= 0 or bh <= 0:
        return False
    return (
        ax < bx + bw + pad
        and ax + aw + pad > bx
        and ay < by + bh + pad
        and ay + ah + pad > by
    )


def should_dodge_foreground(
    hud_rect,
    fg_rect,
    hud_hwnd: int,
    fg_hwnd: int,
    fg_class: str = '',
    fg_minimized: bool = False,
) -> bool:
    if not fg_hwnd or int(fg_hwnd) == int(hud_hwnd or 0):
        return False
    if fg_minimized:
        return False
    if (fg_class or '').strip() in IGNORED_DODGE_CLASSES:
        return False
    return rects_overlap(hud_rect, fg_rect)


def pill_geometry(
    workarea,
    expanded: bool,
    collapsed_size=(188, 36),
    expanded_size=(340, 95),
    top_margin: int = 8,
) -> tuple[int, int, int, int]:
    wx, wy, ww, wh = (int(v) for v in workarea)
    tw, th = expanded_size if expanded else collapsed_size
    tw = max(48, min(int(tw), max(48, ww)))
    th = max(28, min(int(th), max(28, wh)))
    x = wx + max(0, (ww - tw) // 2)
    y = wy + max(0, min(int(top_margin), max(0, wh - th)))
    return x, y, tw, th


def sanitize_audio_profiles(raw) -> dict[str, dict]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict] = {}
    for name, val in raw.items():
        if len(out) >= MAX_AUDIO_PROFILES:
            break
        if not isinstance(name, str) or not isinstance(val, dict):
            continue
        clean_name = name.strip()[:40]
        if not clean_name:
            continue
        apps_out: dict[str, dict] = {}
        raw_apps = val.get('apps')
        if isinstance(raw_apps, dict):
            for ak, av in raw_apps.items():
                if not isinstance(ak, str) or not ak.strip():
                    continue
                if isinstance(av, dict):
                    vol = _clamp_pct(av.get('vol', av.get('volume', 100)))
                    muted = bool(av.get('muted', False))
                elif isinstance(av, (list, tuple)) and len(av) == 2:
                    vol = _clamp_pct(av[0])
                    muted = bool(av[1])
                else:
                    continue
                apps_out[ak.strip()[:120]] = {'vol': vol, 'muted': muted}
        dev_id = str(val.get('device_id') or '').strip()
        dev_name = str(val.get('device_name') or '').strip()[:80]
        out[clean_name] = {
            'device_id': dev_id,
            'device_name': dev_name,
            'master_volume': _clamp_pct(val.get('master_volume', 100)),
            'master_muted': bool(val.get('master_muted', False)),
            'apps': apps_out,
        }
    return out


def snapshot_to_audio_profile(snapshot) -> dict:
    dev_id = str(getattr(snapshot, 'default_device_id', '') or '')
    dev_name = ''
    for d in getattr(snapshot, 'devices', ()) or ():
        if getattr(d, 'id', '') == dev_id or getattr(d, 'is_default', False):
            dev_name = str(getattr(d, 'name', '') or '')[:80]
            if not dev_id:
                dev_id = str(getattr(d, 'id', '') or '')
            break
    apps = {}
    for ch in getattr(snapshot, 'apps', ()) or ():
        k = str(getattr(ch, 'key', '') or '').strip()
        if not k:
            continue
        apps[k[:120]] = {
            'vol': _clamp_pct(getattr(ch, 'volume', 100)),
            'muted': bool(getattr(ch, 'muted', False)),
        }
    return {
        'device_id': dev_id,
        'device_name': dev_name,
        'master_volume': _clamp_pct(getattr(snapshot, 'master_volume', 100)),
        'master_muted': bool(getattr(snapshot, 'master_muted', False)),
        'apps': apps,
    }


def apply_audio_profile_to_backend(backend, profile: dict) -> tuple[bool, int]:
    """Apply saved device, master level, and matching per-app levels via WASAPI backend."""
    if not isinstance(profile, dict) or backend is None:
        return False, 0
    snap = backend.snapshot(include_inactive=True)
    dev_switched = False
    target_dev = str(profile.get('device_id') or '').strip()
    if target_dev and target_dev != getattr(snap, 'default_device_id', ''):
        avail_ids = {str(getattr(d, 'id', '') or '') for d in getattr(snap, 'devices', ()) or ()}
        if target_dev in avail_ids and hasattr(backend, 'set_default_device'):
            try:
                dev_switched = bool(backend.set_default_device(target_dev))
                if dev_switched:
                    snap = backend.snapshot(include_inactive=True)
            except Exception:
                dev_switched = False
    try:
        backend.set_master_volume(_clamp_pct(profile.get('master_volume', 100)))
        backend.set_master_mute(bool(profile.get('master_muted', False)))
    except Exception:
        pass
    present_keys = {str(getattr(a, 'key', '') or '') for a in getattr(snap, 'apps', ()) or ()}
    apps_applied = 0
    for ak, av in (profile.get('apps') or {}).items():
        if ak not in present_keys or not isinstance(av, dict):
            continue
        try:
            backend.set_app_volume(ak, _clamp_pct(av.get('vol', 100)))
            backend.set_app_mute(ak, bool(av.get('muted', False)))
            apps_applied += 1
        except Exception:
            continue
    return dev_switched, apps_applied


def _win32_window_rect(hwnd: int) -> Optional[tuple[int, int, int, int]]:
    if sys.platform != 'win32' or not hwnd:
        return None
    try:
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            return None
        return (
            int(rect.left),
            int(rect.top),
            int(rect.right - rect.left),
            int(rect.bottom - rect.top),
        )
    except Exception:
        return None


def _win32_foreground_info() -> Optional[tuple[int, str, bool, tuple[int, int, int, int]]]:
    if sys.platform != 'win32':
        return None
    try:
        u32 = ctypes.windll.user32
        hwnd = int(u32.GetForegroundWindow() or 0)
        if not hwnd:
            return None
        buf = ctypes.create_unicode_buffer(128)
        u32.GetClassNameW(wintypes.HWND(hwnd), buf, 128)
        cls_name = buf.value or ''
        minimized = bool(u32.IsIconic(wintypes.HWND(hwnd)))
        rect = _win32_window_rect(hwnd)
        if rect is None:
            return None
        return hwnd, cls_name, minimized, rect
    except Exception:
        return None


def should_idle_autohide(
    is_playing: bool,
    idle_since: Optional[float],
    now: float,
    threshold_sec: int,
) -> bool:
    """Return True when playback has been idle/stopped for at least threshold_sec."""
    try:
        thr = int(threshold_sec or 0)
    except (TypeError, ValueError):
        return False
    if thr <= 0 or is_playing or idle_since is None:
        return False
    return (float(now) - float(idle_since)) >= float(thr)


class HudPolishController:
    """Lazy Qt controller for opt-in Dynamic Pill, Smart Dodge & Idle Auto-Hide."""

    def __init__(self, hud):
        import time
        from qt_compat.QtCore import QTimer
        self.hud = hud
        self._dodge_active = False
        self._pill_prev_geom: Optional[tuple[int, int, int, int]] = None
        self._pill_expanded = False
        self._pill_applied = False
        self._pill_track_peek_until = 0.0
        self._idle_since: Optional[float] = None
        self._last_is_playing: Optional[bool] = None
        self._clock = time.monotonic

        self._dodge_timer = QTimer(hud)
        self._dodge_timer.setInterval(350)
        self._dodge_timer.timeout.connect(self._dodge_tick)

        self._pill_timer = QTimer(hud)
        self._pill_timer.setInterval(120)
        self._pill_timer.timeout.connect(self._pill_tick)

        self._collapse_timer = QTimer(hud)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.setInterval(self._pill_collapse_ms())
        self._collapse_timer.timeout.connect(self._pill_collapse)

        self._idle_timer = QTimer(hud)
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._idle_tick)

    def _pill_collapse_ms(self) -> int:
        try:
            return max(300, min(5000, int(self.hud.cfg.get('pill_collapse_ms', 1200) or 1200)))
        except (ValueError, TypeError, OverflowError):
            return 1200

    def _taskbar_active(self) -> bool:
        try:
            if hasattr(self.hud, '_taskbar_widget_active') and self.hud._taskbar_widget_active():
                return True
            if hasattr(self.hud, '_taskbar_overlay_active') and self.hud._taskbar_overlay_active():
                return True
        except Exception:
            pass
        return False

    def apply_config(self):
        cfg = self.hud.cfg
        want_dodge = bool(cfg.get('smart_dodge_enabled', False))
        want_pill = bool(cfg.get('dynamic_pill_enabled', False))
        want_idle = int(cfg.get('idle_autohide_sec', 0) or 0) > 0

        if want_dodge:
            if not self._dodge_timer.isActive():
                self._dodge_timer.start()
        else:
            if self._dodge_timer.isActive():
                self._dodge_timer.stop()
            self._restore_opacity()

        if want_pill and not self._taskbar_active():
            if not self._pill_applied:
                self._enter_pill_mode()
            if not self._pill_timer.isActive():
                self._pill_timer.start()
        else:
            if self._pill_timer.isActive():
                self._pill_timer.stop()
            if self._collapse_timer.isActive():
                self._collapse_timer.stop()
            if self._pill_applied:
                self._exit_pill_mode()

        if want_idle:
            if not self._idle_timer.isActive():
                self._idle_timer.start()
        else:
            if self._idle_timer.isActive():
                self._idle_timer.stop()
            self._idle_since = None
            if getattr(self.hud, '_idle_hidden', False):
                self._restore_from_idle()

    def teardown(self):
        for t in (self._dodge_timer, self._pill_timer, self._collapse_timer, self._idle_timer):
            if t.isActive():
                t.stop()
        self._restore_opacity()
        if self._pill_applied:
            self._exit_pill_mode()
        if getattr(self.hud, '_idle_hidden', False):
            self._restore_from_idle()

    def _anim_enabled(self) -> bool:
        return bool(self.hud.cfg.get('enable_animations', True))

    def _restore_from_idle(self):
        hud = self.hud
        if not getattr(hud, '_idle_hidden', False):
            return
        hud._idle_hidden = False
        if not getattr(hud, '_explicit_hidden', False):
            try:
                hud.show()
                if hasattr(hud, '_queue_taskbar_check') and self._taskbar_active():
                    hud._queue_taskbar_check()
            except Exception:
                pass

    def update_playback_activity(self, is_playing: bool):
        playing = bool(is_playing)
        self._last_is_playing = playing
        if playing:
            self._idle_since = None
            if getattr(self.hud, '_idle_hidden', False):
                self._restore_from_idle()
        elif self._idle_since is None:
            self._idle_since = self._clock()

    def _idle_tick(self):
        from qt_compat.QtCore import Qt
        from qt_compat.QtGui import QCursor
        from qt_compat.QtWidgets import QApplication
        hud = self.hud
        thr = int(hud.cfg.get('idle_autohide_sec', 0) or 0)
        if thr <= 0:
            self._idle_timer.stop()
            self._restore_from_idle()
            return
        if getattr(hud, '_explicit_hidden', False):
            return
        playing = bool(self._last_is_playing)
        if playing:
            self._idle_since = None
            if getattr(hud, '_idle_hidden', False):
                self._restore_from_idle()
            return
        if self._idle_since is None:
            self._idle_since = self._clock()
            return
        if getattr(hud, '_idle_hidden', False):
            return
        if (
            QApplication.activePopupWidget()
            or QApplication.activeModalWidget()
            or QApplication.mouseButtons() != Qt.MouseButton.NoButton
            or (hud.isVisible() and hud.frameGeometry().contains(QCursor.pos()))
        ):
            return
        if should_idle_autohide(False, self._idle_since, self._clock(), thr):
            hud._idle_hidden = True
            try:
                hud.hide()
            except Exception:
                pass

    def notify_track_change(self, peek_ms: int = 3500):
        if (
            not self._pill_applied
            or self._taskbar_active()
            or not self.hud.cfg.get('edge_dock_peek_on_track', True)
        ):
            return
        if self._pill_expanded:
            return
        self._pill_track_peek_until = self._clock() + max(1.0, float(peek_ms) / 1000.0)
        self._set_pill_expanded(True)
        self._collapse_timer.setInterval(int(peek_ms))
        self._collapse_timer.start()

    # ── Smart Dodge ──────────────────────────────────────────────────────────
    def _restore_opacity(self):
        if self._dodge_active:
            self._dodge_active = False
            try:
                from hud_dock import animate_opacity
                base = float(getattr(self.hud, 'opacity', self.hud.cfg.get('opacity', 0.95)))
                animate_opacity(self.hud, max(0.05, min(1.0, base)), enabled=self._anim_enabled())
            except Exception:
                pass

    def _dodge_tick(self):
        from qt_compat.QtGui import QCursor
        from qt_compat.QtWidgets import QApplication
        hud = self.hud
        if (
            not hud.cfg.get('smart_dodge_enabled', False)
            or self._taskbar_active()
            or not hud.isVisible()
            or hud.isMinimized()
            or getattr(hud, '_explicit_hidden', False)
        ):
            self._restore_opacity()
            return
        # Keep full opacity while user interacts or a popup/menu/mixer is open
        if QApplication.activePopupWidget() or QApplication.activeModalWidget():
            self._restore_opacity()
            return
        cursor = QCursor.pos()
        if hud.frameGeometry().contains(cursor):
            self._restore_opacity()
            return
        info = _win32_foreground_info()
        if info is None:
            self._restore_opacity()
            return
        fg_hwnd, fg_cls, fg_min, fg_phys = info
        try:
            hud_hwnd = int(hud.winId())
        except Exception:
            hud_hwnd = 0
        # Compare native Win32 physical rects directly (accurate across mixed-DPI multi-monitor setups)
        hud_phys = _win32_window_rect(hud_hwnd)
        if hud_phys is not None:
            hud_cmp = hud_phys
            fg_cmp = fg_phys
        else:
            g = hud.frameGeometry()
            hud_cmp = (g.x(), g.y(), g.width(), g.height())
            fg_cmp = fg_phys

        hit = should_dodge_foreground(hud_cmp, fg_cmp, hud_hwnd, fg_hwnd, fg_cls, fg_min)
        if hit and not self._dodge_active:
            self._dodge_active = True
            try:
                from hud_dock import animate_opacity
                animate_opacity(hud, 0.16, enabled=self._anim_enabled())
            except Exception:
                pass
        elif not hit and self._dodge_active:
            self._restore_opacity()

    # ── Dynamic Pill ─────────────────────────────────────────────────────────
    def _workarea(self) -> tuple[int, int, int, int]:
        from qt_compat.QtWidgets import QApplication
        scr = self.hud.screen() or QApplication.primaryScreen()
        if scr is None:
            return (0, 0, 1920, 1080)
        geo = scr.availableGeometry()
        return (geo.x(), geo.y(), geo.width(), geo.height())

    def _enter_pill_mode(self):
        self._pill_prev_geom = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        self._pill_applied = True
        self._pill_expanded = False
        x, y, w, h = pill_geometry(self._workarea(), expanded=False)
        self.hud.resize(w, h)
        self.hud.move(x, y)
        if hasattr(self.hud, '_apply_window_geometry'):
            self.hud._apply_window_geometry()

    def _exit_pill_mode(self):
        self._pill_applied = False
        self._pill_expanded = False
        prev = self._pill_prev_geom
        self._pill_prev_geom = None
        if prev is not None:
            x, y, w, h = prev
            self.hud.resize(w, h)
            self.hud.move(x, y)
            if hasattr(self.hud, '_apply_window_geometry'):
                self.hud._apply_window_geometry()

    def _set_pill_expanded(self, expanded: bool):
        from hud_dock import animate_pos
        self._pill_expanded = bool(expanded)
        x, y, w, h = pill_geometry(self._workarea(), expanded=self._pill_expanded)
        self.hud.resize(w, h)
        animate_pos(self.hud, x, y, enabled=self._anim_enabled(), duration_ms=140)
        if hasattr(self.hud, '_apply_window_geometry'):
            self.hud._apply_window_geometry()

    def _pill_collapse(self):
        if not self._pill_applied or not self._pill_expanded:
            return
        self._pill_track_peek_until = 0.0
        self._set_pill_expanded(False)

    def _pill_tick(self):
        from qt_compat.QtCore import Qt
        from qt_compat.QtGui import QCursor
        from qt_compat.QtWidgets import QApplication
        hud = self.hud
        if not self._pill_applied or self._taskbar_active():
            return
        if not hud.isVisible() or hud.isMinimized() or getattr(hud, '_explicit_hidden', False):
            return
        if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._collapse_timer.stop()
            return
        inside = hud.frameGeometry().contains(QCursor.pos())
        if inside:
            self._collapse_timer.stop()
            self._pill_track_peek_until = 0.0
            if not self._pill_expanded:
                self._set_pill_expanded(True)
        elif self._pill_expanded and self._clock() >= self._pill_track_peek_until and not self._collapse_timer.isActive():
            self._collapse_timer.setInterval(self._pill_collapse_ms())
            self._collapse_timer.start()
