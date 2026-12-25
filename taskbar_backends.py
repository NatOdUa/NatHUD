"""Multi-backend Windows 11 taskbar placement engine for NatHUD.

Supports 4 selectable placement backends:
- 'overlay': Top-level WS_POPUP + WS_EX_TOPMOST over the taskbar gap.
- 'owned':   Top-level WS_POPUP owned by Shell_TrayWnd (GWLP_HWNDPARENT).
- 'embed':   Child window (WS_CHILD | WS_CLIPSIBLINGS) via SetParent into Shell_TrayWnd.
- 'appbar':  Official SHAppBarMessage reserved strip along monitor bottom/top edge.

Safety guarantees:
- Original GWL_STYLE / GWL_EXSTYLE are saved before first embed and restored on detach.
- Explorer restarts (dead bar HWND or broken parent) trigger automatic re-attachment.
- AppBar registrations are tracked globally and unregistered via atexit on abnormal exit.
- All Win32 API calls use explicit 64-bit-safe argtypes/restype and fail gracefully.
"""
from __future__ import annotations

import atexit
import sys
import weakref

TASKBAR_BACKENDS = ('embed', 'owned', 'overlay', 'appbar')
TASKBAR_WIDTH_MODES = ('fill', 'fixed')
APPBAR_EDGES = ('bottom', 'top')
DEFAULT_TASKBAR_BACKEND = 'owned'

GWL_STYLE = -16
GWL_EXSTYLE = -20
GWLP_HWNDPARENT = -8

WS_POPUP = 0x80000000
WS_CHILD = 0x40000000
WS_CLIPSIBLINGS = 0x04000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080

HWND_TOP = 0
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_NOOWNERZORDER = 0x0200

ABM_NEW = 0x00000000
ABM_REMOVE = 0x00000001
ABM_QUERYPOS = 0x00000002
ABM_SETPOS = 0x00000003

ABE_TOP = 1
ABE_BOTTOM = 3

WM_USER = 0x0400
APPBAR_CALLBACK_MSG = WM_USER + 0x241

_LIVE_APPBAR_HWND_REFS: set[int] = set()
_ATEXIT_REGISTERED = False


def _ensure_atexit():
    global _ATEXIT_REGISTERED
    if _ATEXIT_REGISTERED or sys.platform != 'win32':
        return
    _ATEXIT_REGISTERED = True

    def _cleanup_all_appbars():
        for hwnd in list(_LIVE_APPBAR_HWND_REFS):
            try:
                _remove_appbar_raw(hwnd)
            except Exception:
                pass
            _LIVE_APPBAR_HWND_REFS.discard(hwnd)

    atexit.register(_cleanup_all_appbars)


def _build_win32_api():
    """Create 64-bit-safe ctypes Win32 bindings."""
    import ctypes as c
    from ctypes import wintypes as w

    u = c.WinDLL('user32', use_last_error=True)
    sh = c.WinDLL('shell32', use_last_error=True)

    is_64 = c.sizeof(c.c_void_p) == 8
    ptr_t = c.c_ssize_t

    class APPBARDATA(c.Structure):
        _fields_ = [
            ('cbSize', w.DWORD),
            ('hWnd', w.HWND),
            ('uCallbackMessage', w.UINT),
            ('uEdge', w.UINT),
            ('rc', w.RECT),
            ('lParam', w.LPARAM),
        ]

    if is_64 and hasattr(u, 'GetWindowLongPtrW') and hasattr(u, 'SetWindowLongPtrW'):
        get_long = u.GetWindowLongPtrW
        set_long = u.SetWindowLongPtrW
        get_long.argtypes = [w.HWND, c.c_int]
        get_long.restype = ptr_t
        set_long.argtypes = [w.HWND, c.c_int, ptr_t]
        set_long.restype = ptr_t
    else:
        get_long = u.GetWindowLongW
        set_long = u.SetWindowLongW
        get_long.argtypes = [w.HWND, c.c_int]
        get_long.restype = c.c_long
        set_long.argtypes = [w.HWND, c.c_int, c.c_long]
        set_long.restype = c.c_long

    u.GetWindowLongW.argtypes = [w.HWND, c.c_int]
    u.GetWindowLongW.restype = c.c_long
    u.SetWindowLongW.argtypes = [w.HWND, c.c_int, c.c_long]
    u.SetWindowLongW.restype = c.c_long

    u.SetParent.argtypes = [w.HWND, w.HWND]
    u.SetParent.restype = w.HWND
    u.GetParent.argtypes = [w.HWND]
    u.GetParent.restype = w.HWND
    u.GetWindow.argtypes = [w.HWND, w.UINT]
    u.GetWindow.restype = w.HWND
    u.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
    u.SetWindowPos.restype = w.BOOL
    u.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    u.GetWindowRect.restype = w.BOOL
    u.IsWindow.argtypes = [w.HWND]
    u.IsWindow.restype = w.BOOL
    u.IsWindowVisible.argtypes = [w.HWND]
    u.IsWindowVisible.restype = w.BOOL
    u.FindWindowExW.argtypes = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR]
    u.FindWindowExW.restype = w.HWND
    u.RedrawWindow.argtypes = [w.HWND, c.c_void_p, w.HANDLE, w.UINT]
    u.RedrawWindow.restype = w.BOOL

    sh.SHAppBarMessage.argtypes = [w.DWORD, c.POINTER(APPBARDATA)]
    sh.SHAppBarMessage.restype = w.UINT if not is_64 else c.c_size_t

    return {
        'c': c,
        'w': w,
        'u': u,
        'sh': sh,
        'APPBARDATA': APPBARDATA,
        'get_long_ptr': get_long,
        'set_long_ptr': set_long,
    }


def _remove_appbar_raw(hwnd: int, api=None) -> bool:
    if not hwnd:
        return False
    a = api or _build_win32_api()
    abd = a['APPBARDATA']()
    abd.cbSize = a['c'].sizeof(abd)
    abd.hWnd = a['w'].HWND(int(hwnd))
    a['sh'].SHAppBarMessage(ABM_REMOVE, a['c'].byref(abd))
    _LIVE_APPBAR_HWND_REFS.discard(int(hwnd))
    return True


def compute_appbar_phys_rect(monitor_rect: tuple[int, int, int, int], edge: str, height_px: int) -> tuple[int, int, int, int]:
    """Compute desired physical (left, top, right, bottom) RECT for an AppBar."""
    mx, my, mw, mh = monitor_rect
    h = max(32, min(int(height_px), max(32, mh // 4)))
    if edge == 'top':
        return (mx, my, mx + mw, my + h)
    return (mx, my + mh - h, mx + mw, my + mh)


def compute_embed_relative_rect(
    slot_logical: tuple[int, int, int, int],
    screen_rect: tuple[int, int, int, int],
    monitor_rect: tuple[int, int, int, int],
    bar_rect: tuple[int, int, int, int],
    dpr: float,
) -> tuple[int, int, int, int]:
    """Map Qt logical slot rect to physical coordinates relative to bar_rect origin."""
    sl, st, sw, sh = slot_logical
    sx, sy, _sw, _sh = screen_rect
    mx, my, _mw, _mh = monitor_rect
    bx, by, bw, bh = bar_rect
    phys_x = int(round((sl - sx) * dpr)) + mx
    phys_y = int(round((st - sy) * dpr)) + my
    phys_w = max(1, int(round(sw * dpr)))
    phys_h = max(1, int(round(sh * dpr)))
    rel_x = max(0, min(bw - 1, phys_x - bx))
    rel_y = max(0, min(bh - 1, phys_y - by))
    phys_w = max(1, min(bw - rel_x, phys_w))
    phys_h = max(1, min(bh - rel_y, phys_h))
    return (rel_x, rel_y, phys_w, phys_h)


def has_xaml_taskbar_bridge(api, bar_hwnd: int) -> bool:
    """Return True if bar_hwnd hosts a full-width Win11 XAML DesktopWindowContentBridge.

    On Win11 26300+, DirectComposition Mica covers WS_CHILD HWNDs inside Shell_TrayWnd,
    making raw SetParent children appear behind the taskbar backdrop.
    """
    if not bar_hwnd or api is None or not hasattr(api['u'], 'FindWindowExW'):
        return False
    try:
        u = api['u']
        c = api['c']
        w = api['w']
        bridge = u.FindWindowExW(w.HWND(int(bar_hwnd)), w.HWND(0), 'Windows.UI.Composition.DesktopWindowContentBridge', None)
        if not bridge:
            return False
        if not hasattr(u, 'IsWindowVisible') or not u.IsWindowVisible(bridge):
            return False
        br = w.RECT(); cr = w.RECT()
        if hasattr(u, 'GetWindowRect') and u.GetWindowRect(w.HWND(int(bar_hwnd)), c.byref(br)) and u.GetWindowRect(bridge, c.byref(cr)):
            return (cr.right - cr.left) >= (br.right - br.left) - 4 and (cr.bottom - cr.top) >= (br.bottom - br.top) - 4
        return True
    except Exception:
        return False


class TaskbarBackendController:
    """Manages attaching, positioning, suspending, and cleanly detaching taskbar backends."""

    def __init__(self, api=None):
        self._api = api
        self.active_backend: str | None = None
        self.attached_hwnd: int = 0
        self.attached_bar: int = 0
        self._orig_style: int | None = None
        self._orig_exstyle: int | None = None
        self._saved_translucent: bool | None = None
        self._appbar_registered: bool = False
        self._appbar_hwnd: int = 0
        self._appbar_last_key = None
        self._last_embed_rel: tuple[int, int, int, int] | None = None
        self.embed_opaque_fallback: bool = True
        _ensure_atexit()

    def _get_api(self):
        if self._api is None:
            if sys.platform != 'win32':
                return None
            self._api = _build_win32_api()
        return self._api

    def _save_styles_once(self, api, hwnd: int):
        if self._orig_style is None:
            self._orig_style = int(api['u'].GetWindowLongW(hwnd, GWL_STYLE))
        if self._orig_exstyle is None:
            self._orig_exstyle = int(api['u'].GetWindowLongW(hwnd, GWL_EXSTYLE))

    def _restore_styles(self, api, hwnd: int):
        u = api['u']
        if self._orig_style is not None:
            u.SetWindowLongW(hwnd, GWL_STYLE, self._orig_style)
        if self._orig_exstyle is not None:
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, self._orig_exstyle)
        self._orig_style = None
        self._orig_exstyle = None

    def _set_embed_opacity_mode(self, widget, embedded: bool) -> bool:
        """Never toggle WA_TranslucentBackground post-show in Qt6 (corrupts layered backing store)."""
        return False

    def _detach_embed(self, api, hwnd: int, widget=None):
        u = api['u']
        w = api['w']
        targets = []
        for cand in (hwnd, self.attached_hwnd):
            if cand and int(cand) not in targets:
                targets.append(int(cand))
        for target in targets:
            if u.IsWindow(target):
                cur_parent = int(u.GetParent(target) or 0)
                if cur_parent != 0:
                    u.SetParent(target, w.HWND(0))
                    if u.IsWindow(cur_parent):
                        u.RedrawWindow(cur_parent, None, None, 0x0001 | 0x0004 | 0x0100)  # clear residual child pixels
                self._restore_styles(api, target)
                u.SetWindowPos(
                    target, w.HWND(0), 0, 0, 0, 0,
                    SWP_NOZORDER | SWP_NOMOVE | SWP_NOSIZE | SWP_FRAMECHANGED | SWP_NOACTIVATE,
                )
        self._set_embed_opacity_mode(widget, False)
        self.attached_bar = 0
        self._last_embed_rel = None

    def _detach_owned(self, api, hwnd: int):
        u = api['u']
        w = api['w']
        if hwnd and u.IsWindow(hwnd):
            cur_owner = int(api['get_long_ptr'](hwnd, GWLP_HWNDPARENT) or 0)
            if cur_owner != 0:
                api['set_long_ptr'](hwnd, GWLP_HWNDPARENT, 0)
            u.SetWindowPos(
                hwnd, w.HWND(HWND_NOTOPMOST), 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        self.attached_bar = 0

    def _detach_appbar(self, api, hwnd: int):
        target = int(hwnd or self._appbar_hwnd or 0)
        if self._appbar_registered and target:
            _remove_appbar_raw(target, api=api)
        elif self._appbar_hwnd:
            _remove_appbar_raw(self._appbar_hwnd, api=api)
        self._appbar_registered = False
        self._appbar_hwnd = 0
        self._appbar_last_key = None

    def detach(self, hwnd: int, widget=None):
        """Idempotently detach whichever taskbar backend is currently active."""
        api = self._get_api()
        if api is None:
            self.active_backend = None
            self.attached_hwnd = 0
            self.attached_bar = 0
            return
        target = int(hwnd or self.attached_hwnd or self._appbar_hwnd or 0)
        if self.active_backend == 'embed' or (target and api['u'].IsWindow(target) and int(api['u'].GetParent(target) or 0)):
            self._detach_embed(api, target, widget=widget)
        if self.active_backend == 'owned' or (target and api['u'].IsWindow(target) and int(api['get_long_ptr'](target, GWLP_HWNDPARENT) or 0)):
            self._detach_owned(api, target)
        if self.active_backend == 'appbar' or self._appbar_registered or self._appbar_hwnd:
            self._detach_appbar(api, target)
        self.active_backend = None
        self.attached_hwnd = 0
        self.attached_bar = 0
        self._last_embed_rel = None

    def is_embedded(self) -> bool:
        return self.active_backend in ('embed', 'appbar')

    def suspend(self, hwnd: int, widget=None):
        """Temporarily yield ownership/topmost for Start/Search/Alt+Tab/fullscreen."""
        api = self._get_api()
        if api is None or not hwnd:
            return
        if self.active_backend == 'owned':
            # Clear owner and yield topmost so Start/Alt+Tab/fullscreen sit cleanly above.
            cur_owner = int(api['get_long_ptr'](hwnd, GWLP_HWNDPARENT) or 0)
            if cur_owner != 0:
                api['set_long_ptr'](hwnd, GWLP_HWNDPARENT, 0)
            api['u'].SetWindowPos(
                hwnd, api['w'].HWND(HWND_NOTOPMOST), 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        elif self.active_backend == 'appbar':
            api['u'].SetWindowPos(
                hwnd, api['w'].HWND(HWND_NOTOPMOST), 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        elif self.active_backend == 'embed':
            # Embedded child naturally follows Shell_TrayWnd z-order and hides with taskbar in fullscreen.
            pass

    def apply_slot(
        self,
        backend: str,
        widget,
        hwnd: int,
        bar,
        slot_logical: tuple[int, int, int, int],
        screen_rect: tuple[int, int, int, int],
        dpr: float,
        native=None,
        allowed: bool = True,
    ) -> bool:
        """Apply a confirmed slot using 'embed', 'owned', or 'overlay'."""
        api = self._get_api()
        if api is None or not hwnd or bar is None:
            return False
        if self.active_backend and self.active_backend != backend:
            self.detach(hwnd, widget=widget)
        if self.attached_hwnd and self.attached_hwnd != hwnd:
            self.detach(self.attached_hwnd, widget=widget)

        u = api['u']
        w = api['w']
        bar_hwnd = int(bar.hwnd)
        if not u.IsWindow(hwnd) or not u.IsWindow(bar_hwnd):
            return False

        if backend == 'embed' and has_xaml_taskbar_bridge(api, bar_hwnd):
            # Win11 XAML Island (DesktopWindowContentBridge) paints above WS_CHILD HWNDs;
            # fall back transparently to 'owned' so the HUD is never trapped behind Mica.
            self.embed_xaml_fallback_active = True
            backend = 'owned'
        elif backend == 'embed':
            self.embed_xaml_fallback_active = False

        if backend == 'owned':
            self.active_backend = 'owned'
            self.attached_hwnd = hwnd
            geom_changed = False
            if widget is not None:
                cur_geom = (widget.x(), widget.y(), widget.width(), widget.height())
                if cur_geom != tuple(slot_logical):
                    widget.setGeometry(*slot_logical)
                    geom_changed = True
            if allowed:
                cur_owner = int(api['get_long_ptr'](hwnd, GWLP_HWNDPARENT) or 0)
                owner_changed = cur_owner != bar_hwnd
                if owner_changed:
                    api['set_long_ptr'](hwnd, GWLP_HWNDPARENT, bar_hwnd)
                self.attached_bar = bar_hwnd
                is_topmost = bool(u.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
                bar_above = False
                if not (owner_changed or geom_changed or not is_topmost):
                    cur = hwnd
                    seen = {hwnd}
                    for _ in range(64):
                        nxt = u.GetWindow(cur, 3)  # GW_HWNDPREV
                        if not isinstance(nxt, int) or nxt <= 0 or nxt in seen:
                            break
                        if nxt == bar_hwnd:
                            bar_above = True
                            break
                        seen.add(nxt)
                        cur = nxt
                if owner_changed or geom_changed or not is_topmost or bar_above:
                    u.SetWindowPos(
                        hwnd, w.HWND(HWND_TOPMOST), 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
                    )
            else:
                self.suspend(hwnd, widget=widget)
            return True

        if backend == 'embed':
            self.active_backend = 'embed'
            self.attached_hwnd = hwnd
            cur_parent = int(u.GetParent(hwnd) or 0)
            needs_attach = (cur_parent != bar_hwnd) or (self.attached_bar != bar_hwnd)
            if needs_attach:
                if self._set_embed_opacity_mode(widget, True) and widget is not None and hasattr(widget, 'winId'):
                    hwnd = int(widget.winId())
                    self.attached_hwnd = hwnd
                    if not u.IsWindow(hwnd):
                        return False
                self._save_styles_once(api, hwnd)
                style = int(u.GetWindowLongW(hwnd, GWL_STYLE))
                new_style = (style & ~WS_POPUP) | WS_CHILD | WS_CLIPSIBLINGS
                u.SetWindowLongW(hwnd, GWL_STYLE, new_style)
                exstyle = int(u.GetWindowLongW(hwnd, GWL_EXSTYLE))
                new_exstyle = exstyle & ~WS_EX_TOPMOST
                if self.embed_opaque_fallback:
                    new_exstyle &= ~WS_EX_LAYERED
                if new_exstyle != exstyle:
                    u.SetWindowLongW(hwnd, GWL_EXSTYLE, new_exstyle)
                u.SetParent(hwnd, w.HWND(bar_hwnd))
                self.attached_bar = bar_hwnd
                self._last_embed_rel = None

            rel = compute_embed_relative_rect(slot_logical, screen_rect, bar.monitor, bar.rect, dpr)
            if needs_attach or rel != self._last_embed_rel:
                rx, ry, rw, rh = rel
                if widget is not None and (widget.width(), widget.height()) != (slot_logical[2], slot_logical[3]):
                    widget.resize(slot_logical[2], slot_logical[3])
                u.SetWindowPos(
                    hwnd, w.HWND(HWND_TOP), rx, ry, rw, rh,
                    SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW,
                )
                # Ensure child repaints cleanly inside Explorer's host window.
                u.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)  # INVALIDATE|ERASE|ALLCHILDREN|UPDATENOW
                self._last_embed_rel = rel
            else:
                # Re-assert top among sibling children (above XAML DesktopWindowContentBridge).
                u.SetWindowPos(
                    hwnd, w.HWND(HWND_TOP), 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
                )
            return True

        # Fallback / explicit 'overlay'
        self.active_backend = 'overlay'
        self.attached_hwnd = hwnd
        self.attached_bar = 0
        if widget is not None:
            cur_geom = (widget.x(), widget.y(), widget.width(), widget.height())
            if cur_geom != tuple(slot_logical):
                widget.setGeometry(*slot_logical)
        if native is not None:
            if allowed:
                native.yield_topmost(hwnd, True)
                native.keep_above_taskbar(hwnd)
            else:
                native.yield_topmost(hwnd, False)
        return True

    def tick_appbar(self, widget, hwnd: int, screen, edge: str = 'bottom', allowed: bool = True, height_logical: int = 48) -> bool:
        """Register/update an official Win32 AppBar along the selected monitor edge."""
        api = self._get_api()
        if api is None or not hwnd or screen is None:
            return False
        if self.active_backend and self.active_backend != 'appbar':
            self.detach(hwnd, widget=widget)
        if self._appbar_registered and self._appbar_hwnd != hwnd:
            self._detach_appbar(api, self._appbar_hwnd)

        u = api['u']
        w = api['w']
        c = api['c']
        sh = api['sh']
        if not u.IsWindow(hwnd):
            return False

        edge = edge if edge in APPBAR_EDGES else 'bottom'
        u_edge = ABE_TOP if edge == 'top' else ABE_BOTTOM
        dpr = float(screen.devicePixelRatio())
        sg = screen.geometry()
        s_rect = (sg.x(), sg.y(), sg.width(), sg.height())
        # Obtain physical monitor rect matching QScreen (handles Qt6 friendly monitor names).
        m_info = None
        if hasattr(widget, '_desktop_native') and widget._desktop_native is not None:
            from taskbar_widget import select_bar
            bar = select_bar(widget._desktop_native.taskbars(), screen.name(), s_rect, dpr)
            if bar is not None:
                m_info = bar.monitor
        if m_info is None:
            m_info = (s_rect[0], s_rect[1], int(round(s_rect[2] * dpr)), int(round(s_rect[3] * dpr)))

        h_log = max(36, min(60, int(height_logical)))
        h_phys = max(32, int(round(h_log * dpr)))
        key = (hwnd, m_info, u_edge, h_phys)

        if not self._appbar_registered:
            abd = api['APPBARDATA']()
            abd.cbSize = c.sizeof(abd)
            abd.hWnd = w.HWND(int(hwnd))
            abd.uCallbackMessage = APPBAR_CALLBACK_MSG
            sh.SHAppBarMessage(ABM_NEW, c.byref(abd))
            self._appbar_registered = True
            self._appbar_hwnd = int(hwnd)
            _LIVE_APPBAR_HWND_REFS.add(int(hwnd))
            self._appbar_last_key = None

        self.active_backend = 'appbar'
        self.attached_hwnd = int(hwnd)

        if self._appbar_last_key != key:
            l, t, r, b = compute_appbar_phys_rect(m_info, edge, h_phys)
            abd = api['APPBARDATA']()
            abd.cbSize = c.sizeof(abd)
            abd.hWnd = w.HWND(int(hwnd))
            abd.uEdge = u_edge
            abd.rc.left, abd.rc.top, abd.rc.right, abd.rc.bottom = l, t, r, b
            sh.SHAppBarMessage(ABM_QUERYPOS, c.byref(abd))
            if u_edge == ABE_TOP:
                abd.rc.bottom = abd.rc.top + h_phys
            else:
                abd.rc.top = abd.rc.bottom - h_phys
            sh.SHAppBarMessage(ABM_SETPOS, c.byref(abd))
            # Convert physical rect back to Qt logical coordinates.
            mx, my = m_info[0], m_info[1]
            sx, sy = s_rect[0], s_rect[1]
            lx = int(round((abd.rc.left - mx) / dpr)) + sx
            ly = int(round((abd.rc.top - my) / dpr)) + sy
            lw = max(180, int(round((abd.rc.right - abd.rc.left) / dpr)))
            lh = max(32, int(round((abd.rc.bottom - abd.rc.top) / dpr)))
            if widget is not None:
                widget.setGeometry(lx, ly, lw, lh)
            self._appbar_last_key = key

        if allowed:
            u.SetWindowPos(
                hwnd, w.HWND(HWND_TOPMOST), 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        else:
            self.suspend(hwnd, widget=widget)
        return True


def clamp_taskbar_sizing_rect(
    rect_ltrb: tuple[int, int, int, int],
    side: str,
    bar_rect: tuple[int, int, int, int],
    max_slot_w_phys: int,
    min_w_phys: int,
    max_w_phys: int,
    *,
    slot_bounds_phys: tuple[int, int] | None = None,
    orig_lr: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    """Clamp a live WM_SIZING RECT on the taskbar so it locks height and never overlaps icons."""
    l, _t, r, _b = rect_ltrb
    bx, by, bw, bh = bar_rect
    min_w = max(1, int(min_w_phys))
    if slot_bounds_phys is not None:
        sl = max(int(bx), int(slot_bounds_phys[0]))
        sr = min(int(bx + bw), int(slot_bounds_phys[1]))
        span = max(min_w, sr - sl)
        eff_max = max(min_w, min(int(max_w_phys), int(max_slot_w_phys), span))
        ol, or_ = orig_lr if orig_lr is not None else (int(l), int(r))
        if abs(int(l) - int(ol)) > abs(int(r) - int(or_)):
            nr = min(sr, max(sl + min_w, int(or_)))
            nw = max(min_w, min(eff_max, nr - sl, nr - int(l)))
            return (nr - nw, by, nr, by + bh)
        nl = max(sl, min(sr - min_w, int(ol)))
        nw = max(min_w, min(eff_max, sr - nl, int(r) - nl))
        return (nl, by, nl + nw, by + bh)
    eff_max = max(min_w, min(int(max_w_phys), int(max_slot_w_phys), int(bw)))
    if side == 'right':
        nr = bx + bw
        nw = max(min_w, min(eff_max, nr - int(l)))
        return (nr - nw, by, nr, by + bh)
    nw = max(min_w, min(eff_max, int(r) - bx))
    return (bx, by, bx + nw, by + bh)


def clamp_taskbar_drag_x(desired_x: int, widget_w: int, avail_slot: tuple[int, int, int, int]) -> int:
    """Clamp horizontal drag position strictly inside the vacant taskbar slot."""
    ax, _ay, aw, _ah = avail_slot
    max_x = ax + max(0, int(aw) - int(widget_w))
    return max(int(ax), min(int(max_x), int(desired_x)))


def compute_taskbar_offset_x(widget_x: int, widget_w: int, avail_slot: tuple[int, int, int, int], side: str) -> int:
    """Compute persisted horizontal offset from the taskbar slot's anchor edge."""
    ax, _ay, aw, _ah = avail_slot
    if side == 'right':
        return max(0, int(ax + aw - (int(widget_x) + int(widget_w))))
    return max(0, int(int(widget_x) - ax))


def handle_taskbar_middle_drag(widget, global_x: int, save_fn) -> bool:
    """Move widget horizontally within the vacant taskbar slot on middle-button drag."""
    if not (widget._taskbar_widget_active() and widget.cfg.get('taskbar_widget_backend', 'owned') != 'appbar'):
        return False
    avail = getattr(widget, '_widget_avail_slot', None)
    if avail and avail[2] > widget.width():
        widget.move(clamp_taskbar_drag_x(global_x - widget._middle_drag_pos.x(), widget.width(), avail), avail[1])
    return True


def finish_taskbar_middle_drag(widget, save_fn, now: float) -> bool:
    """Persist horizontal offset and width after middle-button drag inside the taskbar slot."""
    avail = getattr(widget, '_widget_avail_slot', None)
    if not (widget._taskbar_widget_active() and widget.cfg.get('taskbar_widget_backend', 'owned') != 'appbar' and avail):
        return False
    side = widget.cfg.get('taskbar_widget_side', 'left')
    widget.cfg['taskbar_widget_offset_x'] = compute_taskbar_offset_x(widget.x(), widget.width(), avail, side)
    widget.cfg['taskbar_widget_width'] = max(64, min(1600, widget.width()))
    widget.cfg['taskbar_widget_width_mode'] = 'fixed'
    meta = widget._widget_last_slot[0] if getattr(widget, '_widget_last_slot', None) else None
    if meta is not None:
        widget._widget_last_slot = (meta[:4] + (widget.cfg['taskbar_widget_width'],), widget._rect_tuple(widget.geometry()))
        widget._widget_grace_until = now + 4.5
    widget._widget_policy.reset()
    widget._widget_epoch += 1
    widget._widget_next_scan = 0.0
    save_fn(widget.cfg)
    if widget.cfg.get('taskbar_widget_backend', 'owned') == 'embed':
        widget._queue_taskbar_check()
    return True
