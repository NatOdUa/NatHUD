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


from qt_compat.QtCore import Qt, QTimer, pyqtSignal, QObject
from qt_compat.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
    QSlider, QSystemTrayIcon, QVBoxLayout, QWidget,
)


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

    def show_level(self, pct: int, muted: bool, device_name: str = '') -> None:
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
        self._position_on_screen()
        if not self.isVisible():
            self.show()
        self.raise_()
        self._restart_timer()

    def _position_on_screen(self) -> None:
        from qt_compat.QtGui import QCursor
        screen = QApplication.screenAt(QCursor.pos()) or self.controller.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        ag = screen.availableGeometry()
        x = ag.x() + (ag.width() - self.width()) // 2
        y = ag.y() + ag.height() - self.height() - 18
        self.move(x, y)

    def _on_slider_changed(self, value: int) -> None:
        self.pct_lbl.setText(f'{int(value)}%')
        self.mute_btn.setText('🔇' if value == 0 else '🔊')
        self.volume_changed.emit(int(value))
        self._restart_timer()

    def _restart_timer(self) -> None:
        self._hide_timer.start(1800)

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
    """Optional standalone mixer icon in the Windows notification area."""

    def __init__(self, controller):
        self.controller = controller
        self._tray: Optional[QSystemTrayIcon] = None

    @property
    def is_visible(self) -> bool:
        return bool(self._tray is not None and self._tray.isVisible())

    def set_visible(self, visible: bool) -> None:
        if visible:
            if self._tray is None:
                self._create()
            self._tray.show()
        elif self._tray is not None:
            self._tray.hide()

    def _create(self) -> None:
        from qt_compat.QtGui import QIcon
        import hud_actions
        tr = self.controller.ui if hasattr(self.controller, 'ui') else (lambda s: s)
        icon = self.controller.tray_icon.icon() if getattr(self.controller, 'tray_icon', None) else QIcon()
        tray = QSystemTrayIcon(icon, self.controller)
        tray.setToolTip(tr('Микшер громкости'))
        menu = QMenu(self.controller)
        menu.addAction(tr('🎚 Микшер громкости'), lambda: hud_actions.toggle_audio_mixer(self.controller))
        menu.addAction(tr('🔊 Переключить аудиоустройство'), lambda: hud_actions.cycle_audio_device(self.controller))
        menu.addSeparator()
        menu.addAction(tr('Вернуть стандартный HUD Windows'), lambda: hud_actions.restore_windows_volume_osd(self.controller))
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_activated)
        self._tray = tray

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            import hud_actions
            hud_actions.toggle_audio_mixer(self.controller)

    def teardown(self) -> None:
        if self._tray is not None:
            try:
                self._tray.hide()
                self._tray.deleteLater()
            except Exception:
                pass
            self._tray = None


class VolumeOsdController(QObject):
    """Coordinates volume hotkey interception, themed OSD popup, and mixer tray icon."""

    _action_signal = pyqtSignal(str)

    def __init__(self, controller, api_factory=WinVolumeKeyAPI, backend_factory=None):
        super().__init__(controller)
        self.controller = controller
        self._hook = VolumeKeyHook(lambda a: self._action_signal.emit(a), api_factory=api_factory)
        self._popup: Optional[VolumeOsdPopup] = None
        self._tray = MixerTrayController(controller)
        self._backend = None
        self._backend_factory = backend_factory
        self._last_device_name = ''
        self._backend_idle_timer = QTimer(self)
        self._backend_idle_timer.setSingleShot(True)
        self._backend_idle_timer.timeout.connect(self._release_backend)
        self._action_signal.connect(self._handle_action, Qt.ConnectionType.QueuedConnection)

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

    def _open_mixer(self) -> None:
        import hud_actions
        if not hud_actions.is_audio_mixer_enabled(self.controller):
            hud_actions.set_audio_mixer_enabled(self.controller, True, lambda cfg: self.controller._persist_settings())
        hud_actions.toggle_audio_mixer(self.controller)

    def apply_config(self) -> None:
        cfg = self.controller.cfg
        want_osd = bool(cfg.get('replace_volume_osd', False))
        want_tray = bool(cfg.get('mixer_tray_icon', False))
        if want_osd:
            hide_win10_volume_osd()
            self._hook.start()
        else:
            self._hook.stop()
            restore_win10_volume_osd()
            if self._popup is not None:
                self._popup.hide()
        self._tray.set_visible(want_tray)

    def _handle_action(self, action: str) -> None:
        cfg = self.controller.cfg
        step = max(1, min(10, int(cfg.get('volume_osd_step', 2) or 2)))
        try:
            backend = self._get_backend()
            snap = backend.snapshot(include_inactive=False)
            cur = int(snap.master_volume)
            muted = bool(snap.master_muted)
            dev_name = ''
            for d in snap.devices:
                if d.id == snap.default_device_id:
                    dev_name = d.name
                    break
            self._last_device_name = dev_name
            if action == 'vol_up':
                new_v = min(100, cur + step)
                if muted:
                    backend.set_master_mute(False)
                    muted = False
                backend.set_master_volume(new_v)
                cur = new_v
            elif action == 'vol_down':
                new_v = max(0, cur - step)
                backend.set_master_volume(new_v)
                cur = new_v
            elif action == 'vol_mute':
                muted = not muted
                backend.set_master_mute(muted)
        except Exception:
            return
        mixer_win = getattr(self.controller, '_audio_mixer_win', None)
        if mixer_win is not None and mixer_win.isVisible():
            try:
                mixer_win.refresh_from_backend()
            except Exception:
                pass
        if cfg.get('volume_osd_mode', 'osd') == 'mixer':
            self._open_mixer()
        else:
            self._ensure_popup().show_level(cur, muted, self._last_device_name)

    def _on_popup_volume(self, value: int) -> None:
        try:
            backend = self._get_backend()
            backend.set_master_volume(max(0, min(100, int(value))))
        except Exception:
            return
        mixer_win = getattr(self.controller, '_audio_mixer_win', None)
        if mixer_win is not None and mixer_win.isVisible():
            try:
                mixer_win.refresh_from_backend()
            except Exception:
                pass

    def restore_windows_default(self) -> None:
        self._hook.stop()
        restore_win10_volume_osd()
        if self._popup is not None:
            self._popup.hide()
        self._tray.set_visible(False)
        self._release_backend()

    def teardown(self) -> None:
        self._backend_idle_timer.stop()
        self._hook.stop()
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
