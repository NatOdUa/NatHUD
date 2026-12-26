"""Pure helpers + Windows check for Game / Fullscreen / Follow-Taskbar auto-behavior."""
from __future__ import annotations

import ctypes
import sys

VALID_BEHAVIORS = ('keep', 'hide', 'follow_taskbar', 'click_through')
_SHELL_CLASSES = frozenset(('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'))
_TASKBAR_CLASSES = frozenset(('Shell_TrayWnd', 'Shell_SecondaryTrayWnd'))
_SHELL_POPUP_CLASSES = frozenset((
    'XamlExplorerHostIslandWindow', 'Windows.UI.Core.CoreWindow',
    'Windows.UI.Composition.DesktopWindowContentBridge',
    'Microsoft.UI.Content.DesktopChildSiteBridge',
    'ImmersiveLauncher', 'SearchPane', 'Shell_TrayWndOverflow',
    'NotifyIconOverflowWindow', 'TopLevelWindowForOverflowXamlIsland',
    'ControlCenterWindow', 'MultitaskingViewFrame', 'TaskListThumbnailWnd',
    '#32768',
))
_QUNS_HIDE_STATES = frozenset((2, 3, 4))  # BUSY, D3D_FULL_SCREEN, PRESENTATION_MODE


def decide_fullscreen_state(is_fullscreen: bool, behavior: str) -> str:
    """Return desired HUD overlay mode: 'normal' | 'hide' | 'click_through'."""
    if not is_fullscreen or behavior not in VALID_BEHAVIORS or behavior == 'keep':
        return 'normal'
    if behavior == 'follow_taskbar':
        return 'hide'
    return behavior


def decide_taskbar_follow_state(taskbar_visible: bool, is_fullscreen: bool) -> str:
    """Return 'hide' when taskbar is hidden/covered or monitor is fullscreen, else 'normal'."""
    return 'hide' if (not taskbar_visible or is_fullscreen) else 'normal'


def _rect_intersection_size(a, b) -> tuple[int, int]:
    """Return (width, height) intersection for two (left, top, right, bottom) rects."""
    ix = max(0, min(int(a[2]), int(b[2])) - max(int(a[0]), int(b[0])))
    iy = max(0, min(int(a[3]), int(b[3])) - max(int(a[1]), int(b[1])))
    return ix, iy


def is_bar_rect_visible_on_monitor(bar_rect, mon_rect, min_px: int = 16) -> bool:
    """Return True iff the visible taskbar strip on monitor is at least min_px x min_px."""
    iw, ih = _rect_intersection_size(bar_rect, mon_rect)
    return iw >= int(min_px) and ih >= int(min_px)


def is_bar_covered_by_window(bar_rect, mon_rect, win_rect, tol: int = 2) -> bool:
    """Return True if win_rect covers the full monitor or >=90% of the visible taskbar area."""
    ml, mt, mr, mb = (int(v) for v in mon_rect)
    wl, wt, wr, wb = (int(v) for v in win_rect)
    if wl <= ml + tol and wt <= mt + tol and wr >= mr - tol and wb >= mb - tol:
        return True
    vis_l = max(int(bar_rect[0]), ml)
    vis_t = max(int(bar_rect[1]), mt)
    vis_r = min(int(bar_rect[2]), mr)
    vis_b = min(int(bar_rect[3]), mb)
    bar_w = max(0, vis_r - vis_l)
    bar_h = max(0, vis_b - vis_t)
    bar_area = bar_w * bar_h
    if bar_area <= 0:
        return True
    cw, ch = _rect_intersection_size((vis_l, vis_t, vis_r, vis_b), win_rect)
    return (cw * ch) >= (bar_area * 0.9)


def _window_rect_ltrb(user32, dwmapi, hwnd: int, wintypes):
    """Prefer DWMWA_EXTENDED_FRAME_BOUNDS (9) with GetWindowRect fallback."""
    rect = wintypes.RECT()
    if dwmapi is not None:
        try:
            if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
                return (rect.left, rect.top, rect.right, rect.bottom)
        except Exception:
            pass
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def _is_window_cloaked(dwmapi, hwnd: int, wintypes) -> bool:
    if dwmapi is None:
        return False
    try:
        val = wintypes.DWORD(0)
        if dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val)) == 0:
            return bool(val.value)
    except Exception:
        pass
    return False


def is_foreground_fullscreen_on_monitor(hud_hwnd: int, own_pid: int | None = None) -> bool:
    """Return True if a foreign foreground window covers the HUD's monitor."""
    if sys.platform != 'win32' or not hud_hwnd:
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        dwmapi = getattr(ctypes.windll, 'dwmapi', None)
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
        fg_rect = _window_rect_ltrb(user32, dwmapi, fg, wintypes)
        if fg_rect is None:
            return False
        class _MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(mon_fg, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        tol = 2
        return (
            fg_rect[0] <= m.left + tol and fg_rect[1] <= m.top + tol
            and fg_rect[2] >= m.right - tol and fg_rect[3] >= m.bottom - tol
        )
    except Exception:
        return False


def is_taskbar_visible_on_monitor(hud_hwnd: int, own_pid: int | None = None) -> bool:
    """Return True iff the Explorer taskbar on the HUD's monitor is visible and uncovered."""
    if sys.platform != 'win32' or not hud_hwnd:
        return True
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        dwmapi = getattr(ctypes.windll, 'dwmapi', None)
        shell32 = getattr(ctypes.windll, 'shell32', None)
        if shell32 is not None:
            state = ctypes.c_int(0)
            if shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
                if state.value in _QUNS_HIDE_STATES:
                    return False
        if is_foreground_fullscreen_on_monitor(hud_hwnd, own_pid):
            return False
        mon_hud = user32.MonitorFromWindow(hud_hwnd, 2)
        if not mon_hud:
            return True
        class _MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(mon_hud, ctypes.byref(mi)):
            return True
        m = mi.rcMonitor
        mon_rect = (m.left, m.top, m.right, m.bottom)
        shell_hwnd = user32.GetShellWindow()
        shell_pid = 0
        if shell_hwnd:
            sp = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(shell_hwnd, ctypes.byref(sp))
            shell_pid = sp.value
        bar_hwnd = 0
        for cls in _TASKBAR_CLASSES:
            prev = 0
            for _ in range(16):
                cand = user32.FindWindowExW(0, prev, cls, None)
                if not cand:
                    break
                prev = cand
                if shell_pid:
                    cp = wintypes.DWORD(0)
                    user32.GetWindowThreadProcessId(cand, ctypes.byref(cp))
                    if cp.value != shell_pid:
                        continue
                if user32.MonitorFromWindow(cand, 2) == mon_hud:
                    bar_hwnd = int(cand)
                    break
            if bar_hwnd:
                break
        if not bar_hwnd:
            return False
        if not user32.IsWindowVisible(bar_hwnd) or _is_window_cloaked(dwmapi, bar_hwnd, wintypes):
            return False
        br = wintypes.RECT()
        if not user32.GetWindowRect(bar_hwnd, ctypes.byref(br)):
            return False
        bar_rect = (br.left, br.top, br.right, br.bottom)
        if not is_bar_rect_visible_on_monitor(bar_rect, mon_rect):
            return False
        # Walk up Z-order above bar_hwnd to detect covering games/videos/fullscreen windows.
        GW_HWNDPREV = 3
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        cur = bar_hwnd
        seen = {bar_hwnd}
        for _ in range(128):
            cur = user32.GetWindow(cur, GW_HWNDPREV)
            if not cur or cur in seen:
                break
            seen.add(cur)
            if not user32.IsWindowVisible(cur) or user32.IsIconic(cur):
                continue
            if _is_window_cloaked(dwmapi, cur, wintypes):
                continue
            wp = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(cur, ctypes.byref(wp))
            if (own_pid is not None and wp.value == own_pid) or (shell_pid and wp.value == shell_pid):
                continue
            cls_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(cur, cls_buf, 64)
            if cls_buf.value in _SHELL_CLASSES or cls_buf.value in _SHELL_POPUP_CLASSES:
                continue
            if user32.GetWindowLongW(cur, GWL_EXSTYLE) & WS_EX_TRANSPARENT:
                continue
            w_rect = _window_rect_ltrb(user32, dwmapi, cur, wintypes)
            if w_rect is not None and is_bar_covered_by_window(bar_rect, mon_rect, w_rect):
                return False
        return True
    except Exception:
        return True


def apply_fullscreen_tick(ctrl) -> None:
    """Apply configured fullscreen / follow-taskbar behavior safely on Win32."""
    behavior = ctrl.cfg.get('fullscreen_behavior', 'keep')
    if behavior == 'keep' or behavior not in VALID_BEHAVIORS:
        if getattr(ctrl, '_fs_applied', 'normal') != 'normal':
            _restore_normal(ctrl)
        return
    try:
        hwnd = int(ctrl.winId())
    except Exception:
        return
    import os
    if behavior == 'follow_taskbar':
        tb_vis = is_taskbar_visible_on_monitor(hwnd, os.getpid())
        desired = decide_taskbar_follow_state(tb_vis, not tb_vis)
    else:
        is_fs = is_foreground_fullscreen_on_monitor(hwnd, os.getpid())
        desired = decide_fullscreen_state(is_fs, behavior)
    if desired == getattr(ctrl, '_fs_applied', 'normal'):
        return
    _apply_mode(ctrl, hwnd, desired)


def desktop_tick_guard(ctrl) -> bool:
    """Run follow-taskbar/fullscreen check from _desktop_tick; return True if HUD is hidden."""
    if ctrl.cfg.get('fullscreen_behavior', 'keep') == 'follow_taskbar' or getattr(ctrl, '_fs_applied', 'normal') != 'normal':
        apply_fullscreen_tick(ctrl)
    return getattr(ctrl, '_fs_applied', 'normal') == 'hide'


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
                if hasattr(ctrl, '_queue_taskbar_check'):
                    ctrl._queue_taskbar_check()
            return
        elif ex & WS_EX_TRANSPARENT:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_TRANSPARENT)
    if mode == 'hide':
        if ctrl.isVisible():
            tb = getattr(ctrl, '_taskbar_backend', None)
            if tb is not None and getattr(tb, 'active_backend', None) in ('owned', 'appbar'):
                try:
                    tb.suspend(hwnd, widget=ctrl)
                except Exception:
                    pass
            ctrl._fs_was_visible = True
            ctrl.hide()
    elif mode == 'normal' and prev == 'hide' and getattr(ctrl, '_fs_was_visible', False) and not getattr(ctrl, '_explicit_hidden', False):
        ctrl._fs_was_visible = False
        ctrl.show()
        if hasattr(ctrl, '_queue_taskbar_check'):
            ctrl._queue_taskbar_check()
