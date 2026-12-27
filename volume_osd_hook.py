"""Optional Windows Volume OSD replacement and standalone mixer tray icon.

Zero-overhead & antivirus-safe:
- Uses official Win32 RegisterHotKey for VK_VOLUME_MUTE / VK_VOLUME_DOWN / VK_VOLUME_UP
  (no global keyboard hook WH_KEYBOARD_LL, no DLL injection into explorer.exe).
- On Windows 10 (build < 22000), optionally hides NativeHWNDHost via ShowWindow(SW_HIDE)
  and always restores SW_SHOW on disable/exit via atexit.
- Completely lazy: never imported when replace_volume_osd and mixer_tray_icon are False.
"""
from __future__ import annotations

import atexit
import sys
import threading
import time
from typing import Callable, Optional

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
MOD_NOREPEAT = 0x4000
VOLUME_OSD_MODES = ('osd', 'mixer')

_HOTKEY_SPECS = (
    (9401, MOD_NOREPEAT, VK_VOLUME_MUTE, 'vol_mute'),
    (9402, 0, VK_VOLUME_DOWN, 'vol_down'),
    (9403, 0, VK_VOLUME_UP, 'vol_up'),
)

_HIDDEN_WIN10_HWNDS: set[int] = set()
_ATEXIT_REGISTERED = False


def _win_build() -> int:
    if sys.platform != 'win32':
        return 0
    try:
        return int(sys.getwindowsversion().build)
    except (AttributeError, OSError):
        return 0


def _ensure_win10_restore_atexit() -> None:
    global _ATEXIT_REGISTERED
    if _ATEXIT_REGISTERED or sys.platform != 'win32':
        return
    _ATEXIT_REGISTERED = True
    atexit.register(restore_win10_volume_osd)


def _find_win10_osd_hwnds() -> list[int]:
    """Locate Win10 NativeHWNDHost windows hosting a DirectUIHWND volume OSD."""
    build = _win_build()
    if not (10240 <= build < 22000):
        return []
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL('user32', use_last_error=True)
    u.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.FindWindowExW.restype = wintypes.HWND
    found: list[int] = []
    prev = None
    for _ in range(16):
        hwnd = u.FindWindowExW(None, prev, 'NativeHWNDHost', None)
        if not hwnd:
            break
        prev = hwnd
        child = u.FindWindowExW(hwnd, None, 'DirectUIHWND', None)
        if child:
            found.append(int(hwnd))
    return found


def hide_win10_volume_osd() -> int:
    """Hide native Win10 volume OSD host windows; no-op on Win11+ / non-Windows."""
    if not (10240 <= _win_build() < 22000):
        return 0
    import ctypes
    from ctypes import wintypes

    _ensure_win10_restore_atexit()
    u = ctypes.WinDLL('user32', use_last_error=True)
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.ShowWindow.restype = wintypes.BOOL
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindow.restype = wintypes.BOOL
    count = 0
    for hwnd in _find_win10_osd_hwnds():
        if u.IsWindow(hwnd):
            u.ShowWindow(hwnd, 0)  # SW_HIDE
            _HIDDEN_WIN10_HWNDS.add(hwnd)
            count += 1
    return count


def restore_win10_volume_osd() -> int:
    """Restore any Win10 volume OSD windows previously hidden by NatHUD."""
    if sys.platform != 'win32' or not _HIDDEN_WIN10_HWNDS:
        _HIDDEN_WIN10_HWNDS.clear()
        return 0
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL('user32', use_last_error=True)
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.ShowWindow.restype = wintypes.BOOL
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindow.restype = wintypes.BOOL
    count = 0
    for hwnd in list(_HIDDEN_WIN10_HWNDS):
        try:
            if u.IsWindow(hwnd):
                u.ShowWindow(hwnd, 5)  # SW_SHOW
                count += 1
        except Exception:
            pass
        _HIDDEN_WIN10_HWNDS.discard(hwnd)
    return count


class WinVolumeKeyAPI:
    """Thin Win32 RegisterHotKey wrapper for the 3 hardware media volume keys."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.msg = wintypes.MSG()
        self.u = ctypes.WinDLL('user32', use_last_error=True)
        self.u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self.u.RegisterHotKey.restype = wintypes.BOOL
        self.u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self.u.UnregisterHotKey.restype = wintypes.BOOL
        self.u.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
        ]
        self.u.PeekMessageW.restype = wintypes.BOOL

    def register(self, hid: int, mods: int, vk: int) -> int:
        self.ctypes.set_last_error(0)
        return 0 if self.u.RegisterHotKey(None, hid, mods, vk) else (self.ctypes.get_last_error() or -1)

    def unregister(self, hid: int) -> None:
        self.u.UnregisterHotKey(None, hid)

    def take(self) -> Optional[int]:
        if self.u.PeekMessageW(self.ctypes.byref(self.msg), None, 0x0312, 0x0312, 1):
            return int(self.msg.wParam)
        return None


class VolumeKeyHook:
    """Background worker registering strictly VK_VOLUME_MUTE/DOWN/UP."""

    def __init__(self, on_action: Callable[[str], None], api_factory=WinVolumeKeyAPI):
        self._on_action = on_action
        self._api_factory = api_factory
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._status: dict[str, int] = {}

    @property
    def is_running(self) -> bool:
        t = self._thread
        return bool(t is not None and t.is_alive() and not self._stop.is_set())

    def status(self) -> dict[str, int]:
        with self._lock:
            return dict(self._status)

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._status = {}
            self._thread = threading.Thread(target=self._loop, name='NatHUDVolumeKeys', daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 1.0) -> None:
        with self._lock:
            self._stop.set()
            t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=timeout)
        with self._lock:
            if self._thread is t:
                self._thread = None

    def _loop(self) -> None:
        api = None
        registered: dict[int, str] = {}
        try:
            api = self._api_factory()
            statuses: dict[str, int] = {}
            for hid, mods, vk, action in _HOTKEY_SPECS:
                err = api.register(hid, mods, vk)
                statuses[action] = int(err)
                if err == 0:
                    registered[hid] = action
            with self._lock:
                self._status = statuses
            while not self._stop.is_set():
                fired = api.take()
                if fired is not None:
                    act = registered.get(fired)
                    if act:
                        try:
                            self._on_action(act)
                        except Exception:
                            pass
                    continue
                self._stop.wait(0.015)
        except Exception:
            with self._lock:
                self._status = {'error': -1}
        finally:
            if api is not None:
                for hid in list(registered):
                    try:
                        api.unregister(hid)
                    except Exception:
                        pass


from qt_compat.QtCore import Qt, QRectF, QTimer, pyqtSignal, QObject
from qt_compat.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from qt_compat.QtCore import QPointF
from qt_compat.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
    QSlider, QSystemTrayIcon, QVBoxLayout, QWidget,
)


def make_mixer_tray_icon(muted: bool = False, level_pct: int = 65, accent: str = '#7aa2f7', light_taskbar: Optional[bool] = None) -> QIcon:
    """Render a crisp 32x32 vector speaker icon distinct from the main NatHUD tray icon."""
    if light_taskbar is None:
        try:
            from win_backdrop import read_windows_theme
            light_taskbar = bool(read_windows_theme().get('system_light', False))
        except Exception:
            light_taskbar = False
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        normal_body = '#1e2330' if light_taskbar else '#e6ecf9'
        body_col = QColor('#f7768e' if (muted or level_pct <= 0) else normal_body)
        acc_col = QColor(accent or '#7aa2f7')
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(body_col)
        speaker = QPolygonF([
            QPointF(4, 12), QPointF(9, 12), QPointF(16, 6),
            QPointF(16, 26), QPointF(9, 20), QPointF(4, 20),
        ])
        p.drawPolygon(speaker)
        if muted or level_pct <= 0:
            pen = QPen(QColor('#f7768e'), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(20, 12), QPointF(28, 20))
            p.drawLine(QPointF(28, 12), QPointF(20, 20))
        else:
            lvl = max(1, min(100, int(level_pct)))
            waves = 1 if lvl <= 33 else (2 if lvl <= 66 else 3)
            pen = QPen(acc_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if waves >= 1:
                p.drawArc(QRectF(14.5, 11.5, 7, 9), -55 * 16, 110 * 16)
            if waves >= 2:
                p.drawArc(QRectF(14, 8, 12, 16), -55 * 16, 110 * 16)
            if waves >= 3:
                p.drawArc(QRectF(13.5, 4.5, 17, 23), -55 * 16, 110 * 16)
    finally:
        p.end()
    return QIcon(pix)


def tray_physical_rect(tray: QSystemTrayIcon, pad: int = 4) -> Optional[tuple[int, int, int, int]]:
    """Map QSystemTrayIcon logical geometry into physical Win32 screen coordinates."""
    if tray is None:
        return None
    try:
        g = tray.geometry()
    except Exception:
        return None
    if not g.isValid() or g.width() <= 0 or g.height() <= 0:
        return None
    scr = QApplication.screenAt(g.center()) or QApplication.primaryScreen()
    if scr is None:
        return None
    sg = scr.geometry()
    dpr = float(scr.devicePixelRatio() or 1.0)
    ox, oy = int(sg.x()), int(sg.y())
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFOEXW(ctypes.Structure):
                _fields_ = [
                    ('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                    ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD),
                    ('szDevice', wintypes.WCHAR * 32),
                ]

            u = ctypes.WinDLL('user32', use_last_error=True)
            found = []
            cb_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

            def _cb(hmon, _hdc, _lprc, _lp):
                mi = MONITORINFOEXW()
                mi.cbSize = ctypes.sizeof(mi)
                if u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    found.append((str(mi.szDevice), int(mi.rcMonitor.left), int(mi.rcMonitor.top), int(mi.rcMonitor.right - mi.rcMonitor.left)))
                return True

            u.EnumDisplayMonitors(None, None, cb_t(_cb), 0)
            sname = str(scr.name() or '').casefold()
            for dev, mx, my, mw in found:
                if sname and dev.casefold() == sname:
                    ox, oy = mx, my
                    break
            else:
                target_w = int(round(sg.width() * dpr))
                for _dev, mx, my, mw in found:
                    if abs(mw - target_w) <= 2:
                        ox, oy = mx, my
                        break
        except Exception:
            pass
    left = int(round((g.x() - sg.x()) * dpr)) + ox - int(pad)
    top = int(round((g.y() - sg.y()) * dpr)) + oy - int(pad)
    right = int(round((g.x() + g.width() - sg.x()) * dpr)) + ox + int(pad)
    bottom = int(round((g.y() + g.height() - sg.y()) * dpr)) + oy + int(pad)
    return (left, top, right, bottom)


def tray_wheel_hit(rect: Optional[tuple[int, int, int, int]], wparam: int, pt_x: int, pt_y: int, mouse_data: int) -> int:
    """Return +1/-1 if a WM_MOUSEWHEEL event falls inside rect, else 0."""
    if wparam != 0x020A or rect is None:
        return 0
    left, top, right, bottom = rect
    if not (left <= pt_x <= right and top <= pt_y <= bottom):
        return 0
    delta = (int(mouse_data) >> 16) & 0xFFFF
    if delta >= 0x8000:
        delta -= 0x10000
    if delta == 0:
        return 0
    return 1 if delta > 0 else -1


class TrayWheelHook:
    """Opt-in WH_MOUSE_LL listener active ONLY while the standalone mixer tray icon is visible."""

    def __init__(self, on_wheel: Callable[[int], None]):
        self._on_wheel = on_wheel
        self._rect: Optional[tuple[int, int, int, int]] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._tid: int = 0

    def set_rect(self, rect: Optional[tuple[int, int, int, int]]) -> None:
        self._rect = rect

    @property
    def is_running(self) -> bool:
        t = self._thread
        return bool(t is not None and t.is_alive() and not self._stop.is_set())

    def start(self) -> None:
        if sys.platform != 'win32':
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name='NatHUDTrayWheel', daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 1.0) -> None:
        with self._lock:
            self._stop.set()
            tid = self._tid
            t = self._thread
        if sys.platform == 'win32' and tid:
            try:
                import ctypes
                ctypes.WinDLL('user32', use_last_error=True).PostThreadMessageW(tid, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=timeout)
        with self._lock:
            if self._thread is t:
                self._thread = None
                self._tid = 0

    def _loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [
                ('pt', wintypes.POINT),
                ('mouseData', wintypes.DWORD),
                ('flags', wintypes.DWORD),
                ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.c_size_t),
            ]

        u = ctypes.WinDLL('user32', use_last_error=True)
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        self._tid = int(k.GetCurrentThreadId())
        hook_proc_t = ctypes.WINFUNCTYPE(ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long,
                                         ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, hook_proc_t, wintypes.HINSTANCE, wintypes.DWORD]
        u.SetWindowsHookExW.restype = wintypes.HANDLE
        u.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long
        u.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
        u.UnhookWindowsHookEx.restype = wintypes.BOOL
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u.GetMessageW.restype = ctypes.c_int

        hhook_holder = [None]

        def _proc(ncode, wparam, lparam):
            if ncode >= 0 and wparam == 0x020A and lparam:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                sign = tray_wheel_hit(self._rect, int(wparam), int(info.pt.x), int(info.pt.y), int(info.mouseData))
                if sign:
                    try:
                        self._on_wheel(sign)
                    except Exception:
                        pass
                    return 1
            return u.CallNextHookEx(hhook_holder[0], ncode, wparam, lparam)

        cb = hook_proc_t(_proc)
        hhook = u.SetWindowsHookExW(14, cb, None, 0)  # WH_MOUSE_LL
        hhook_holder[0] = hhook
        if not hhook:
            return
        try:
            msg = wintypes.MSG()
            while not self._stop.is_set():
                ret = u.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
        finally:
            try:
                u.UnhookWindowsHookEx(hhook)
            except Exception:
                pass
            hhook_holder[0] = None


class VolumeOsdPopup(QWidget):
    """Compact themed volume OSD popup positioned bottom-center above the taskbar."""

    volume_changed = pyqtSignal(int)
    mute_toggled = pyqtSignal()
    open_mixer_requested = pyqtSignal()

    def __init__(self, controller):
        super().__init__(None)
        self.controller = controller
        self._dragging = False
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setObjectName('natVolumeOsdRoot')
        self.setFixedSize(296, 62)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._card = QFrame(self)
        self._card.setObjectName('volOsdCard')
        outer.addWidget(self._card)

        col = QVBoxLayout(self._card)
        col.setContentsMargins(10, 7, 10, 7)
        col.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.mute_btn = QPushButton('🔊')
        self.mute_btn.setFixedSize(26, 24)
        self.mute_btn.clicked.connect(self.mute_toggled.emit)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setFixedHeight(18)
        self.slider.sliderPressed.connect(lambda: setattr(self, '_dragging', True))
        self.slider.sliderReleased.connect(lambda: (setattr(self, '_dragging', False), self._restart_timer()))
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.pct_lbl = QLabel('50%')
        self.pct_lbl.setFixedWidth(36)
        self.pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.mixer_btn = QPushButton('🎚')
        self.mixer_btn.setFixedSize(24, 24)
        self.mixer_btn.setToolTip(controller.ui('Микшер громкости') if hasattr(controller, 'ui') else 'Mixer')
        self.mixer_btn.clicked.connect(lambda: (self.hide(), self.open_mixer_requested.emit()))
        top.addWidget(self.mute_btn)
        top.addWidget(self.slider, 1)
        top.addWidget(self.pct_lbl)
        top.addWidget(self.mixer_btn)
        col.addLayout(top)

        self.device_lbl = QLabel('')
        self.device_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        col.addWidget(self.device_lbl)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._maybe_hide)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = getattr(self.controller, 'current_theme', {}) or {}
        bg = t.get('surface', '#1a1b26')
        border = t.get('border', '#414868')
        text = t.get('text', '#c0caf5')
        muted = t.get('text_muted', '#787c99')
        accent = t.get('accent', '#7aa2f7')
        self.setStyleSheet(
            f"#volOsdCard {{ background: {bg}; border: 1px solid {border}; border-radius: 10px; }}"
            f"QLabel {{ color: {text}; font-size: 11px; background: transparent; }}"
            f"#volOsdDevice {{ color: {muted}; font-size: 9px; }}"
            f"QPushButton {{ background: transparent; color: {text}; border: none; border-radius: 5px; font-size: 12px; }}"
            f"QPushButton:hover {{ background: rgba(122,162,247,0.22); }}"
            f"QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {border}; }}"
            f"QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {accent}; }}"
            f"QSlider::handle:horizontal {{ width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: {text}; }}"
        )
        self.device_lbl.setObjectName('volOsdDevice')

    def show_level(self, pct: int, muted: bool, device_name: str = '', near_tray: bool = False) -> None:
        pct = max(0, min(100, int(pct)))
        self.apply_theme()
        prev = self.slider.blockSignals(True)
        try:
            self.slider.setValue(pct)
        finally:
            self.slider.blockSignals(prev)
        self.mute_btn.setText('🔇' if muted or pct == 0 else '🔊')
        self.pct_lbl.setText('🔇' if muted else f'{pct}%')
        dev = str(device_name or '').strip()
        if len(dev) > 40:
            dev = dev[:39] + '…'
        self.device_lbl.setText(dev)
        self.device_lbl.setVisible(bool(dev))
        self._position_on_screen(near_tray=near_tray)
        if not self.isVisible():
            try:
                from hud_dock import animate_opacity
                anim_on = bool(self.controller.cfg.get('enable_animations', True))
                self.setWindowOpacity(0.0 if anim_on else 1.0)
                self.show()
                animate_opacity(self, 1.0, enabled=anim_on, duration_ms=120)
            except Exception:
                self.show()
        self.raise_()
        self._restart_timer()

    def _position_on_screen(self, near_tray: bool = False) -> None:
        from qt_compat.QtGui import QCursor
        screen = QApplication.screenAt(QCursor.pos()) or self.controller.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        ag = screen.availableGeometry()
        if near_tray:
            x = ag.x() + ag.width() - self.width() - 12
            y = ag.y() + ag.height() - self.height() - 14
        else:
            x = ag.x() + (ag.width() - self.width()) // 2
            y = ag.y() + ag.height() - self.height() - 18
        self.move(x, y)

    def _on_slider_changed(self, value: int) -> None:
        self.pct_lbl.setText(f'{int(value)}%')
        self.mute_btn.setText('🔇' if value == 0 else '🔊')
        self.volume_changed.emit(int(value))
        self._restart_timer()

    def _restart_timer(self) -> None:
        try:
            dur = max(400, min(5000, int(self.controller.cfg.get('volume_osd_ms', 1800) or 1800)))
        except (ValueError, TypeError, OverflowError):
            dur = 1800
        self._hide_timer.start(dur)

    def _maybe_hide(self) -> None:
        if self._dragging or self.underMouse():
            self._hide_timer.start(400)
            return
        self.hide()

    def wheelEvent(self, e) -> None:
        dy = e.angleDelta().y()
        if dy:
            step = max(1, min(10, int(self.controller.cfg.get('volume_osd_step', 2) or 2)))
            new_v = max(0, min(100, self.slider.value() + (step if dy > 0 else -step)))
            self.slider.setValue(new_v)
            self._restart_timer()
        e.accept()

    def enterEvent(self, e) -> None:
        self._hide_timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        if not self._dragging:
            self._restart_timer()
        super().leaveEvent(e)


class MixerTrayController:
    """Interactive standalone mixer icon in the Windows notification area."""

    def __init__(self, controller, on_middle_click=None, on_wheel=None, wheel_hook_factory=TrayWheelHook):
        self.controller = controller
        self._on_middle_click = on_middle_click
        self._on_wheel = on_wheel
        self._wheel_hook_factory = wheel_hook_factory
        self._wheel_hook = None
        self._tray: Optional[QSystemTrayIcon] = None
        self._menu: Optional[QMenu] = None
        self._last_level = (65, False, '')
        self._rect_timer = QTimer(controller if isinstance(controller, QObject) else None)
        self._rect_timer.setInterval(1500)
        self._rect_timer.timeout.connect(self._sync_rect)

    @property
    def is_visible(self) -> bool:
        return bool(self._tray is not None and self._tray.isVisible())

    def set_visible(self, visible: bool) -> None:
        if visible:
            if self._tray is None:
                self._create()
            self._tray.show()
            self._sync_rect()
            if self._on_wheel is not None and self._wheel_hook is None and self._wheel_hook_factory is not None:
                self._wheel_hook = self._wheel_hook_factory(self._on_wheel)
                self._wheel_hook.set_rect(tray_physical_rect(self._tray))
                self._wheel_hook.start()
            if not self._rect_timer.isActive():
                self._rect_timer.start()
        else:
            self._stop_wheel()
            if self._tray is not None:
                self._tray.hide()

    def _stop_wheel(self) -> None:
        if self._rect_timer.isActive():
            self._rect_timer.stop()
        if self._wheel_hook is not None:
            try:
                self._wheel_hook.stop()
            except Exception:
                pass
            self._wheel_hook = None

    def _sync_rect(self) -> None:
        if self._wheel_hook is not None and self._tray is not None and self._tray.isVisible():
            self._wheel_hook.set_rect(tray_physical_rect(self._tray))

    def update_level(self, pct: int, muted: bool, device_name: str = '') -> None:
        pct = max(0, min(100, int(pct)))
        muted = bool(muted)
        dev = str(device_name or '').strip()
        self._last_level = (pct, muted, dev)
        if self._tray is None:
            return
        accent = (getattr(self.controller, 'current_theme', None) or {}).get('accent', '#7aa2f7')
        self._tray.setIcon(make_mixer_tray_icon(muted=muted, level_pct=pct, accent=accent))
        tr = self.controller.ui if hasattr(self.controller, 'ui') else (lambda s: s)
        lvl_txt = '🔇' if muted else f'{pct}%'
        tip = f"{tr('Микшер громкости')}: {lvl_txt}" + (f' ({dev})' if dev else '')
        self._tray.setToolTip(tip[:127])

    def _rebuild_menu(self) -> None:
        import hud_actions
        from hud_theme import get_menu_stylesheet
        if self._menu is None:
            return
        menu = self._menu
        menu.clear()
        menu.setStyleSheet(get_menu_stylesheet(getattr(self.controller, 'current_theme', {}) or {}))
        tr = self.controller.ui if hasattr(self.controller, 'ui') else (lambda s: s)
        menu.addAction(tr('🎚 Микшер громкости'), lambda: hud_actions.toggle_audio_mixer(self.controller, anchor='tray'))
        if self._on_middle_click is not None:
            menu.addAction('🔇 ' + tr('Отключить / включить звук'), self._on_middle_click)
        menu.addAction(tr('🔊 Переключить аудиоустройство'), lambda: hud_actions.cycle_audio_device(self.controller))
        hud_actions.build_mixer_mode_submenu(self.controller, menu)
        if hasattr(self.controller, '_open_organized_settings'):
            menu.addAction(tr('Настройки микшера…'), self.controller._open_organized_settings)
        menu.addSeparator()
        menu.addAction(tr('Выключить микшер полностью'), lambda: hud_actions.disable_audio_mixer(self.controller))

    def _create(self) -> None:
        accent = (getattr(self.controller, 'current_theme', None) or {}).get('accent', '#7aa2f7')
        pct, muted, dev = self._last_level
        icon = make_mixer_tray_icon(muted=muted, level_pct=pct, accent=accent)
        tray = QSystemTrayIcon(icon, self.controller)
        menu = QMenu(self.controller)
        self._menu = menu
        menu.aboutToShow.connect(self._rebuild_menu)
        self._rebuild_menu()
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_activated)
        self._tray = tray
        self.update_level(pct, muted, dev)

    def _on_activated(self, reason) -> None:
        import hud_actions
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            hud_actions.toggle_audio_mixer(self.controller, anchor='tray')
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick and self._on_middle_click is not None:
            self._on_middle_click()

    def teardown(self) -> None:
        self._stop_wheel()
        if self._tray is not None:
            try:
                self._tray.hide()
                self._tray.deleteLater()
            except Exception:
                pass
            self._tray = None
        if self._menu is not None:
            try:
                self._menu.deleteLater()
            except Exception:
                pass
            self._menu = None


class ExternalVolumeMonitor:
    """Optional WASAPI IAudioEndpointVolumeCallback listener for Bluetooth / DAC hardware volume.

    Runs only while Mode 4 (replace_volume_osd) + osd_external_volume are enabled.
    Uses a grace period after NatHUD's own writes so internal slider drags never echo.
    """

    def __init__(self, on_external_change: Callable[[int, bool], None], grace_sec: float = 0.55):
        self._on_external_change = on_external_change
        self._grace_sec = float(grace_sec)
        self._last_local_write = 0.0
        self._last_state: Optional[tuple[int, bool]] = None
        self._running = False
        self._ev = None
        self._cb = None
        self._com_init = False

    def mark_local_write(self) -> None:
        self._last_local_write = time.monotonic()

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running or sys.platform != 'win32':
            return False
        try:
            import comtypes
            from comtypes import CLSCTX_ALL, CoCreateInstance, COMObject, GUID
            from pycaw.pycaw import IAudioEndpointVolume, IAudioEndpointVolumeCallback, IMMDeviceEnumerator

            try:
                comtypes.CoInitialize()
                self._com_init = True
            except OSError:
                self._com_init = False

            outer = self

            class _VolCallback(COMObject):
                _com_interfaces_ = [IAudioEndpointVolumeCallback]

                def OnNotify(self, pNotify):
                    try:
                        data = pNotify.contents
                        pct = max(0, min(100, int(round(float(data.fMasterVolume) * 100.0))))
                        muted = bool(data.bMuted)
                        prev = outer._last_state
                        outer._last_state = (pct, muted)
                        if prev is None or prev == (pct, muted):
                            return 0
                        if (time.monotonic() - outer._last_local_write) < outer._grace_sec:
                            return 0
                        outer._on_external_change(pct, muted)
                    except Exception:
                        pass
                    return 0

            clsid_enum = GUID('{BCDE0395-E52F-467C-8E3D-C4579291692E}')
            enumerator = CoCreateInstance(clsid_enum, IMMDeviceEnumerator, CLSCTX_ALL)
            dev = enumerator.GetDefaultAudioEndpoint(0, 1)
            ev = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
            self._last_state = (
                max(0, min(100, int(round(float(ev.GetMasterVolumeLevelScalar()) * 100.0)))),
                bool(ev.GetMute()),
            )
            cb = _VolCallback()
            ev.RegisterControlChangeNotify(cb)
            self._ev = ev
            self._cb = cb
            self._running = True
            return True
        except Exception:
            self.stop()
            return False

    def stop(self) -> None:
        ev, cb = self._ev, self._cb
        self._ev = None
        self._cb = None
        self._running = False
        if ev is not None and cb is not None:
            try:
                ev.UnregisterControlChangeNotify(cb)
            except Exception:
                pass
        if self._com_init:
            try:
                import comtypes
                comtypes.CoUninitialize()
            except Exception:
                pass
            self._com_init = False


class VolumeOsdController(QObject):
    """Coordinates volume hotkey interception, themed OSD popup, and interactive mixer tray icon."""

    _action_signal = pyqtSignal(str)
    _external_vol_signal = pyqtSignal(int, bool)

    def __init__(self, controller, api_factory=WinVolumeKeyAPI, backend_factory=None, wheel_hook_factory=TrayWheelHook):
        super().__init__(controller)
        self.controller = controller
        self._hook = VolumeKeyHook(lambda a: self._action_signal.emit(a), api_factory=api_factory)
        self._ext_mon: Optional[ExternalVolumeMonitor] = None
        self._popup: Optional[VolumeOsdPopup] = None
        self._tray = MixerTrayController(
            controller,
            on_middle_click=lambda: self._action_signal.emit('tray_mute'),
            on_wheel=lambda sign: self._action_signal.emit('tray_up' if sign > 0 else 'tray_down'),
            wheel_hook_factory=wheel_hook_factory,
        )
        self._backend = None
        self._backend_factory = backend_factory
        self._last_device_name = ''
        self._backend_idle_timer = QTimer(self)
        self._backend_idle_timer.setSingleShot(True)
        self._backend_idle_timer.timeout.connect(self._release_backend)
        self._action_signal.connect(self._handle_action, Qt.ConnectionType.QueuedConnection)
        self._external_vol_signal.connect(self._handle_external_volume, Qt.ConnectionType.QueuedConnection)

    def _get_backend(self):
        if self._backend is None:
            if self._backend_factory is not None:
                self._backend = self._backend_factory()
            else:
                from mixer_backend import WinAudioMixerBackend
                self._backend = WinAudioMixerBackend()
        self._backend_idle_timer.start(10000)
        return self._backend

    def _release_backend(self) -> None:
        b = self._backend
        self._backend = None
        if b is not None:
            try:
                b.release()
            except Exception:
                pass

    def _ensure_popup(self) -> VolumeOsdPopup:
        if self._popup is None:
            p = VolumeOsdPopup(self.controller)
            p.volume_changed.connect(self._on_popup_volume)
            p.mute_toggled.connect(lambda: self._handle_action('vol_mute'))
            p.open_mixer_requested.connect(self._open_mixer)
            self._popup = p
        return self._popup

    def _open_mixer(self, anchor: str = 'hud') -> None:
        import hud_actions
        if not hud_actions.is_audio_mixer_enabled(self.controller):
            hud_actions.set_audio_mixer_enabled(self.controller, True, lambda cfg: self.controller._persist_settings())
        hud_actions.toggle_audio_mixer(self.controller, anchor=anchor, force_open=True)

    def apply_config(self) -> None:
        cfg = self.controller.cfg
        want_osd = bool(cfg.get('replace_volume_osd', False))
        want_tray = bool(cfg.get('mixer_tray_icon', False))
        if want_osd:
            hide_win10_volume_osd()
            self._hook.start()
            if cfg.get('osd_external_volume', True) and self._ext_mon is None:
                self._ext_mon = ExternalVolumeMonitor(lambda pct, muted: self._external_vol_signal.emit(int(pct), bool(muted)))
                if not self._ext_mon.start():
                    self._ext_mon = None
            elif not cfg.get('osd_external_volume', True) and self._ext_mon is not None:
                self._ext_mon.stop()
                self._ext_mon = None
        else:
            self._hook.stop()
            if self._ext_mon is not None:
                self._ext_mon.stop()
                self._ext_mon = None
            restore_win10_volume_osd()
            if self._popup is not None:
                self._popup.hide()
        self._tray.set_visible(want_tray)
        if want_tray:
            try:
                snap = self._get_backend().snapshot(include_inactive=False)
                dev_name = next((d.name for d in snap.devices if d.id == snap.default_device_id), '')
                self._last_device_name = dev_name
                self._tray.update_level(int(snap.master_volume), bool(snap.master_muted), dev_name)
            except Exception:
                pass

    def _handle_action(self, action: str) -> None:
        cfg = self.controller.cfg
        is_tray = action in ('tray_up', 'tray_down', 'tray_mute')
        if is_tray:
            step = max(1, min(15, int(cfg.get('wheel_volume_step', 5) or 5)))
        else:
            step = max(1, min(10, int(cfg.get('volume_osd_step', 2) or 2)))
        try:
            backend = self._get_backend()
            snap = backend.snapshot(include_inactive=False)
            cur = int(snap.master_volume)
            muted = bool(snap.master_muted)
            dev_name = next((d.name for d in snap.devices if d.id == snap.default_device_id), '')
            self._last_device_name = dev_name
            if action in ('vol_up', 'tray_up'):
                new_v = min(100, cur + step)
                if self._ext_mon is not None:
                    self._ext_mon.mark_local_write()
                if muted:
                    backend.set_master_mute(False)
                    muted = False
                backend.set_master_volume(new_v)
                cur = new_v
            elif action in ('vol_down', 'tray_down'):
                new_v = max(0, cur - step)
                if self._ext_mon is not None:
                    self._ext_mon.mark_local_write()
                backend.set_master_volume(new_v)
                cur = new_v
            elif action in ('vol_mute', 'tray_mute'):
                muted = not muted
                if self._ext_mon is not None:
                    self._ext_mon.mark_local_write()
                backend.set_master_mute(muted)
        except Exception:
            return
        if self._tray.is_visible or cfg.get('mixer_tray_icon', False):
            self._tray.update_level(cur, muted, self._last_device_name)
        mixer_win = getattr(self.controller, '_audio_mixer_win', None)
        if mixer_win is not None and mixer_win.isVisible():
            try:
                mixer_win.refresh_from_backend()
            except Exception:
                pass
        if not is_tray and cfg.get('volume_osd_mode', 'osd') == 'mixer':
            self._open_mixer()
        else:
            self._ensure_popup().show_level(cur, muted, self._last_device_name, near_tray=is_tray)

    def _handle_external_volume(self, pct: int, muted: bool) -> None:
        cfg = self.controller.cfg
        if not cfg.get('replace_volume_osd', False) or not cfg.get('osd_external_volume', True):
            return
        if self._tray.is_visible or cfg.get('mixer_tray_icon', False):
            self._tray.update_level(pct, muted, self._last_device_name)
        mixer_win = getattr(self.controller, '_audio_mixer_win', None)
        if mixer_win is not None and mixer_win.isVisible():
            try:
                mixer_win.refresh_from_backend()
            except Exception:
                pass
        self._ensure_popup().show_level(pct, muted, self._last_device_name, near_tray=False)

    def _on_popup_volume(self, value: int) -> None:
        v = max(0, min(100, int(value)))
        try:
            if self._ext_mon is not None:
                self._ext_mon.mark_local_write()
            backend = self._get_backend()
            backend.set_master_volume(v)
        except Exception:
            return
        if self._tray.is_visible or self.controller.cfg.get('mixer_tray_icon', False):
            self._tray.update_level(v, v == 0, self._last_device_name)
        mixer_win = getattr(self.controller, '_audio_mixer_win', None)
        if mixer_win is not None and mixer_win.isVisible():
            try:
                mixer_win.refresh_from_backend()
            except Exception:
                pass

    def restore_windows_default(self) -> None:
        self._hook.stop()
        if self._ext_mon is not None:
            self._ext_mon.stop()
            self._ext_mon = None
        restore_win10_volume_osd()
        if self._popup is not None:
            self._popup.hide()
        self._tray.set_visible(False)
        self._release_backend()

    def teardown(self) -> None:
        self._backend_idle_timer.stop()
        self._hook.stop()
        if self._ext_mon is not None:
            self._ext_mon.stop()
            self._ext_mon = None
        restore_win10_volume_osd()
        if self._popup is not None:
            try:
                self._popup.close()
                self._popup.deleteLater()
            except Exception:
                pass
            self._popup = None
        self._tray.teardown()
        self._release_backend()
