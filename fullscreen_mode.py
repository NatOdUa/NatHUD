"""Pure helpers + Windows check for Game / Fullscreen auto-behavior."""
from __future__ import annotations

import ctypes
import sys

VALID_BEHAVIORS = ('keep', 'hide', 'click_through')
_SHELL_CLASSES = frozenset(('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'))


def decide_fullscreen_state(is_fullscreen: bool, behavior: str) -> str:
    """Return desired HUD overlay mode: 'normal' | 'hide' | 'click_through'."""
    if not is_fullscreen or behavior not in VALID_BEHAVIORS or behavior == 'keep':
        return 'normal'
    return behavior


def is_foreground_fullscreen_on_monitor(hud_hwnd: int, own_pid: int | None = None) -> bool:
    """Return True if a foreign foreground window covers the HUD's monitor."""
    if sys.platform != 'win32' or not hud_hwnd:
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or fg == hud_hwnd:
            return False
        if own_pid is not None:
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            if pid.value == own_pid:
                return False
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(fg, cls_buf, 64)
        if cls_buf.value in _SHELL_CLASSES:
            return False
        mon_hud = user32.MonitorFromWindow(hud_hwnd, 2)
        mon_fg = user32.MonitorFromWindow(fg, 2)
        if not mon_hud or mon_hud != mon_fg:
            return False
        fg_rect = wintypes.RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(fg_rect)):
            return False
        class _MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(mon_fg, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        return (
            fg_rect.left <= m.left and fg_rect.top <= m.top
            and fg_rect.right >= m.right and fg_rect.bottom >= m.bottom
        )
    except Exception:
        return False


def apply_fullscreen_tick(ctrl) -> None:
    """Apply configured fullscreen behavior safely on Win32 without bloating nathud.pyw."""
    behavior = ctrl.cfg.get('fullscreen_behavior', 'keep')
    if behavior == 'keep':
        if getattr(ctrl, '_fs_applied', 'normal') != 'normal':
            _restore_normal(ctrl)
        return
    try:
        hwnd = int(ctrl.winId())
    except Exception:
        return
    import os
    is_fs = is_foreground_fullscreen_on_monitor(hwnd, os.getpid())
    desired = decide_fullscreen_state(is_fs, behavior)
    if desired == getattr(ctrl, '_fs_applied', 'normal'):
        return
    _apply_mode(ctrl, hwnd, desired)


def _restore_normal(ctrl) -> None:
    try:
        _apply_mode(ctrl, int(ctrl.winId()), 'normal')
    except Exception:
        ctrl._fs_applied = 'normal'


def _apply_mode(ctrl, hwnd: int, mode: str) -> None:
    prev = getattr(ctrl, '_fs_applied', 'normal')
    ctrl._fs_applied = mode
    if sys.platform == 'win32':
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        user32 = ctypes.windll.user32
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if mode == 'click_through':
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT)
            if prev == 'hide' and not getattr(ctrl, '_explicit_hidden', False):
                ctrl.show()
            return
        elif ex & WS_EX_TRANSPARENT:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_TRANSPARENT)
    if mode == 'hide':
        if ctrl.isVisible():
            ctrl._fs_was_visible = True
            ctrl.hide()
    elif mode == 'normal' and prev == 'hide' and getattr(ctrl, '_fs_was_visible', False) and not getattr(ctrl, '_explicit_hidden', False):
        ctrl._fs_was_visible = False
        ctrl.show()
