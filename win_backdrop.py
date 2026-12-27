"""Lightweight Win32 theme detection, animation check, Acrylic/DWM corners & window focus.

Pure Python + ctypes (zero Qt imports at module load). Every Win32 call fails
safely on non-Windows platforms or restricted environments.
"""
from __future__ import annotations

import os
import sys

SPI_GETCLIENTAREAANIMATION = 0x1042
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
WCA_ACCENT_POLICY = 19
ACCENT_DISABLED = 0
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
SW_RESTORE = 9


def _win_build() -> int:
    if sys.platform != 'win32':
        return 0
    try:
        return int(sys.getwindowsversion().build)
    except (AttributeError, OSError):
        return 0


def read_windows_theme() -> dict[str, bool]:
    """Read HKCU Windows Personalize theme flags without external dependencies."""
    if sys.platform != 'win32':
        return {'app_light': False, 'system_light': False}
    try:
        import winreg
        key_path = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            def _read_bool(name: str) -> bool:
                try:
                    val, _ = winreg.QueryValueEx(key, name)
                    return int(val) > 0
                except OSError:
                    return False
            return {
                'app_light': _read_bool('AppsUseLightTheme'),
                'system_light': _read_bool('SystemUsesLightTheme'),
            }
    except Exception:
        return {'app_light': False, 'system_light': False}


def system_animations_enabled() -> bool:
    """Respect Windows 'Show animations in Windows' accessibility preference."""
    if sys.platform != 'win32':
        return True
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL('user32', use_last_error=True)
        u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
        u.SystemParametersInfoW.restype = wintypes.BOOL
        enabled = wintypes.BOOL(True)
        if u.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0):
            return bool(enabled.value)
    except Exception:
        pass
    return True


def apply_win11_backdrop(
    hwnd: int,
    *,
    enable_acrylic: bool = False,
    is_light: bool = False,
    rounded: bool = True,
    is_embedded_child: bool = False,
) -> bool:
    """Apply safe Win11 DWM rounded corners and optional Acrylic blur.

    Never applies Acrylic to embedded WS_CHILD taskbar windows.
    """
    if sys.platform != 'win32' or not hwnd or is_embedded_child:
        return False
    applied = False
    try:
        import ctypes
        from ctypes import wintypes

        h = wintypes.HWND(int(hwnd))
        if rounded and _win_build() >= 22000:
            try:
                dwm = ctypes.WinDLL('dwmapi', use_last_error=True)
                dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
                dwm.DwmSetWindowAttribute.restype = ctypes.c_long
                pref = wintypes.DWORD(DWMWCP_ROUND)
                if dwm.DwmSetWindowAttribute(h, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)) == 0:
                    applied = True
            except Exception:
                pass

        # SetWindowCompositionAttribute for Acrylic blur behind frameless translucent windows
        u = ctypes.WinDLL('user32', use_last_error=True)
        if hasattr(u, 'SetWindowCompositionAttribute'):
            class _AccentPolicy(ctypes.Structure):
                _fields_ = [
                    ('AccentState', ctypes.c_int),
                    ('AccentFlags', ctypes.c_int),
                    ('GradientColor', ctypes.c_uint32),
                    ('AnimationId', ctypes.c_int),
                ]

            class _WindowCompositionAttributeData(ctypes.Structure):
                _fields_ = [
                    ('Attribute', ctypes.c_int),
                    ('Data', ctypes.c_void_p),
                    ('SizeOfData', ctypes.c_size_t),
                ]

            if enable_acrylic and _win_build() >= 17134:
                # BGR format: soft translucent frost for light or dark Liquid Glass
                bgr = 0xF8F4F0 if is_light else 0x1E1612
                alpha = 0xB8 if is_light else 0xAA
                policy = _AccentPolicy(ACCENT_ENABLE_ACRYLICBLURBEHIND, 2, (alpha << 24) | bgr, 0)
            else:
                policy = _AccentPolicy(ACCENT_DISABLED, 0, 0, 0)

            data = _WindowCompositionAttributeData(
                WCA_ACCENT_POLICY,
                ctypes.cast(ctypes.byref(policy), ctypes.c_void_p),
                ctypes.sizeof(policy),
            )
            u.SetWindowCompositionAttribute.argtypes = [wintypes.HWND, ctypes.POINTER(_WindowCompositionAttributeData)]
            u.SetWindowCompositionAttribute.restype = wintypes.BOOL
            if u.SetWindowCompositionAttribute(h, ctypes.byref(data)):
                applied = True
    except Exception:
        return False
    return applied


_APP_EXE_HINTS = {
    'spotify': ('spotify',),
    'feishin': ('feishin',),
    'chrome': ('chrome',),
    'google chrome': ('chrome',),
    'edge': ('msedge',),
    'microsoft edge': ('msedge',),
    'brave': ('brave',),
    'firefox': ('firefox',),
    'opera': ('opera',),
    'vivaldi': ('vivaldi',),
    'yandex': ('yandex', 'browser'),
    'youtube': ('chrome', 'msedge', 'brave', 'firefox', 'opera', 'vivaldi'),
    'vlc': ('vlc',),
    'mpv': ('mpv',),
    'aimp': ('aimp',),
    'foobar': ('foobar2000',),
    'musicbee': ('musicbee',),
    'potplayer': ('potplayermini64', 'potplayermini'),
    'mpc-hc': ('mpc-hc64', 'mpc-hc'),
    'mpc-be': ('mpc-be64', 'mpc-be'),
    'winamp': ('winamp',),
    'apple music': ('applemusic', 'itunes'),
    'deezer': ('deezer',),
    'tidal': ('tidal',),
    'cider': ('cider',),
    'plexamp': ('plexamp',),
    'soundcloud': ('chrome', 'msedge', 'brave', 'firefox'),
}


def _candidate_tokens(app_id_or_exe: str) -> tuple[str, ...]:
    raw = str(app_id_or_exe or '').strip().casefold()
    if not raw:
        return ()
    tokens = []
    for k, vals in _APP_EXE_HINTS.items():
        if k in raw:
            tokens.extend(vals)
    stem = os.path.splitext(os.path.basename(raw.split('!')[0]))[0].strip()
    if len(stem) >= 3:
        tokens.append(stem)
    out = []
    for t in tokens:
        if t and t not in out:
            out.append(t)
    return tuple(out)


def focus_window_for_app(app_id_or_exe: str) -> bool:
    """Bring the visible top-level window matching app_id_or_exe to the foreground."""
    if sys.platform != 'win32':
        return False
    tokens = _candidate_tokens(app_id_or_exe)
    if not tokens:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        u = ctypes.WinDLL('user32', use_last_error=True)
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        u.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.IsIconic.argtypes = [wintypes.HWND]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]

        matched_hwnd = []
        my_pid = os.getpid()

        def _proc_stem(pid: int) -> str:
            hproc = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not hproc:
                return ''
            try:
                buf = ctypes.create_unicode_buffer(512)
                sz = wintypes.DWORD(512)
                if k.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
                    return os.path.splitext(os.path.basename(buf.value))[0].casefold()
            finally:
                k.CloseHandle(hproc)
            return ''

        def _enum_cb(hwnd, _lp):
            if not u.IsWindowVisible(hwnd) or u.GetWindowTextLengthW(hwnd) <= 0:
                return True
            pid = wintypes.DWORD(0)
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value or int(pid.value) == my_pid:
                return True
            stem = _proc_stem(int(pid.value))
            if stem and any(tok in stem for tok in tokens):
                matched_hwnd.append(int(hwnd))
                return False
            return True

        cb_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows(cb_t(_enum_cb), 0)
        if not matched_hwnd:
            return False
        target = wintypes.HWND(matched_hwnd[0])
        if u.IsIconic(target):
            u.ShowWindow(target, SW_RESTORE)
        u.SetForegroundWindow(target)
        return True
    except Exception:
        return False
