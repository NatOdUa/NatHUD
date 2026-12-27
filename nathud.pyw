import sys

def _global_exception_handler(exctype, value, tb):
    import traceback
    frames = traceback.extract_tb(tb)
    err_msg = exctype.__name__ + ' | ' + ' > '.join(f'{os.path.basename(f.filename)}:{f.lineno}:{f.name}' for f in frames)
    try:
        logging.getLogger('NatHUD').error('Unhandled exception: %s',err_msg)
    except Exception:
        print('NAT_HUD_EXCEPTION:',exctype.__name__)

sys.excepthook = _global_exception_handler

import os
import re
import json
import html
import glob
import itertools
import hashlib
import logging
logger=logging.getLogger("NatHUD")
import math
import ctypes
import ctypes.wintypes
from ctypes import wintypes
import requests
import winreg
import subprocess
import socket
import time
from collections import OrderedDict
from pathlib import Path
from music_support import (atomic_json_write, read_json_object, LyricsDiskCache,
                           lyrics_key, fetch_lyrics, NavidromeClient, SingleFlight, trusted_song_id, toggle_confirmed_star, artwork_identity)

from artwork_support import (browser_artwork_key, fetch_youtube_thumbnail, generic_browser_artwork,
                             matches_local_track, fetch_local_smtc_art)
from feishin_navigation import (feishin_process_binding, matches_app, cached_native_caps,
                                native_smtc_navigation, local_navigation, command_source, choose_source)
from ui_locale import language_code, translate_text, localize_property
from ab_loop import ABLoopController
from hud_ux import strip_budget, strip_time_width, wheel_action, next_source, strip_extras
from recovery_state import BindingCache, PendingValue, slider_update, find_trigger_process, write_if_changed
from hud_widgets import KaraokeRibbon, ClickSlider, StripTitleLabel, LyricsWindow, SpeedPopupWidget, paint_resize_overlay, sync_hover_resize_edge
from hud_theme import (DEFAULT_CUSTOM_THEME, THEMES, BG_COLOR, SURFACE_COLOR, BORDER_COLOR, ACCENT_BLUE, ACCENT_PURPLE, ACCENT_GOLD, ACCENT_RED, TEXT_MAIN, TEXT_MUTED, build_app_stylesheet, build_tooltip_stylesheet, APP_STYLESHEET, get_menu_stylesheet, install_fast_tooltips)
from hud_render import (extract_dominant_color, decode_bounded_cover, make_rounded_pixmap, create_default_cover_pixmap, make_media_icon)
from hud_layouts import HudLayouts
from hud_settings import HudSettings
from hud_state_view import HudStateView, fmt_time, format_artists, get_cover_art_api, get_cover_art_by_metadata
from hud_accessibility import control_names
from recovery_logging import configure_logging, close_logging, safe_failure
from recovery_metrics import TimingWindow
from recovery_version import BUILD_ID
from recovery_persistence import ConfigWriter, quarantine_invalid_profile, SingleInstanceWakeServer, try_wake_running_instance
from navidrome_credentials import load_for_profile, disk_config, target_for, write_password, read_password
from config_support import normalize_config, migrate_config, restore_size
from hotkey_support import GlobalHotkeyListener, DEFAULT_BINDINGS, LABELS as HOTKEY_LABELS, validate_bindings, normalize_bindings, BindingError
from navigation_lane import NavigationLane
from native_volume_pool import NativeVolumePool, FeishinRemoteWatcher
_native_volume_pool=NativeVolumePool()
_feishin_remote_watcher=FeishinRemoteWatcher()
from local_transport import SerialTransport, WheelSteps, RelativeIntent, mpv_operation, mixer_operation, finite, remote_mpv_operation, probe_mpv_navigation
from audio_routing import (audio_identity, is_browser, matching_sessions, control_volume,
                           control_mute, mixer_write, select_volume_route, packaged_identity,
                           mixer_identity_available, matching_packaged_sessions,
                           windows_process_package, SYSTEM, BROWSERS, PreflightBackoff)
from feishin_remote import (FeishinRemoteSession, native_volume, local_native_volume_attempt,
                            confirm_local_native_volume, feishin_remote_favorite_state,
                            feishin_remote_toggle_favorite, native_song_matches,
                            load_remote_credentials, save_remote_credentials, clear_remote_credentials)
from hud_geometry import cube_budget, resize_margin, hit_resize_margin, layout_mode_name, nchittest_edge, border_budget, next_preset, seek_target, status_ms, PRESETS, layout_mode
import browser_bridge
from native_registration import registration_for, RegistrationError
from taskbar_widget import win11_supported, logical_slot, select_bar, SlotPolicy, read_occupancy
from taskbar_backends import (
    TaskbarBackendController, TASKBAR_BACKENDS, TASKBAR_WIDTH_MODES, APPBAR_EDGES, DEFAULT_TASKBAR_BACKEND, clamp_taskbar_sizing_rect, compute_taskbar_offset_x, handle_taskbar_middle_drag, finish_taskbar_middle_drag,
)
from desktop_mode import DesktopPolicy, WindowsDesktop, mode_from_config, MODES, recover_position, snap_position, dock_side, dock_position, can_hide_at_edge, clamp_position
from mpv_support import ReplyReader, BatchReplyReader, select_pipe, collect_snapshot, collect_batch_snapshot, sanitize_mpv_title, SnapshotPoller, MAX_IPC_BYTES
from network_remote_manager import NetworkRemoteManager
from network_media.models import Capability, Command, ConnectionState, PlaybackState, DeviceInfo
from qt_compat.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QSlider, QFrame, QSizePolicy,
                             QSizeGrip, QMenu, QTextEdit, QStackedLayout, QLayout,
                             QSystemTrayIcon, QDialog, QColorDialog, QScrollArea,
                             QGraphicsDropShadowEffect, QInputDialog, QSpinBox, QFormLayout, QGridLayout,
                             QCheckBox, QRadioButton, QButtonGroup, QToolTip, QTabWidget, QComboBox, QDoubleSpinBox, QToolButton)
from qt_compat.QtCore import Qt, QTimer, QPoint, QSize, QEvent, QPointF, QRectF, QRect, QBuffer, QByteArray, QIODevice, QLockFile, pyqtSignal
from qt_compat.QtGui import QFont, QFontMetrics, QCursor, QAction, QIcon, QPixmap, QPainter, QColor, QPolygonF, QPainterPath, QImageReader

# ─── Configuration & Persistence ─────────────────────────────────────────────

def get_resource_path(relative_path):
    """Resolve resource path for both frozen PyInstaller bundle and raw script."""
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(base, relative_path)
    if os.path.exists(p):
        return p
    local_p = os.path.join(os.path.dirname(os.path.abspath(__file__ if not getattr(sys, 'frozen', False) else sys.executable)), relative_path)
    if os.path.exists(local_p):
        return local_p
    return relative_path

def is_feishin_running() -> bool:
    """Check if Feishin desktop process is currently active."""
    try:
        import psutil
        for p in psutil.process_iter(['name']):
            name = p.info.get('name')
            if name and name.lower() == 'feishin.exe':
                return True
    except Exception:
        pass
    return False

def launch_feishin(cfg=None) -> bool:
    """Launch Feishin desktop app if found on system."""
    cfg = cfg or {}
    configured = cfg.get('feishin_executable') or os.environ.get('NATHUD_FEISHIN_EXE', '')
    if configured:
        configured = os.path.expanduser(os.path.expandvars(configured))
        if not os.path.isabs(configured):
            configured = os.path.join(os.path.dirname(CONFIG_PATH), configured)
    candidates = ([configured] if configured else []) + [
        r"C:\Program Files\Feishin\Feishin.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\feishin\Feishin.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Feishin\Feishin.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            try:
                subprocess.Popen([c], close_fds=True)
                return True
            except Exception:
                pass
    return False

def _dev_profile_generation():
    name = os.path.basename(sys.executable if getattr(sys, 'frozen', False) else (sys.argv[0] if sys.argv else '')).lower()
    profile = os.environ.get('NATHUD_DEV_PROFILE')
    for i,arg in enumerate(sys.argv):
        if arg == '--dev-profile' and i+1<len(sys.argv) and sys.argv[i+1] in ('1','2','3','4','5','6','7','8','9'):
            profile = sys.argv[i+1]
            break
    if '_v225_p0_dev_test' in name or profile == '9':
        return 9
    if '_network_dev_test' in name or profile == '8':
        return 8
    if '_ux5_test' in name or profile == '7':
        return 7
    if '_ux4_test' in name or profile == '6':
        return 6
    if '_ux3_test' in name or profile == '5':
        return 5
    if '_ux2_test' in name or profile == '4':
        return 4
    if '_ux_test' in name or profile == '3':
        return 3
    if '_dev2_test' in name or profile == '2':
        return 2
    if '_dev_test' in name or profile == '1':
        return 1
    return 0


def _is_dev_build():
    return bool(_dev_profile_generation())


def get_config_path():
    # Explicit profile file preserves the exact isolated profile on autostart.
    for idx,arg in enumerate(sys.argv):
        if arg == "--profile-config" and idx+1<len(sys.argv):
            path=os.path.abspath(sys.argv[idx+1]);os.makedirs(os.path.dirname(path),exist_ok=True);return path
    # 1. Explicit CLI argument --config-dir <dir> or --config-dir=<dir>
    for idx, arg in enumerate(sys.argv):
        if arg == '--config-dir' and idx + 1 < len(sys.argv):
            cdir = sys.argv[idx + 1]
            os.makedirs(cdir, exist_ok=True)
            return os.path.join(cdir, 'config.json')
        elif arg.startswith('--config-dir='):
            cdir = arg.split('=', 1)[1]
            os.makedirs(cdir, exist_ok=True)
            return os.path.join(cdir, 'config.json')

    # 2. Environment variable NATHUD_CONFIG_DIR
    env_dir = os.environ.get('NATHUD_CONFIG_DIR')
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return os.path.join(env_dir, 'config.json')

    # 3. Test executable / script isolation guard
    exec_name = os.path.basename(sys.executable).lower() if getattr(sys, 'frozen', False) else os.path.basename(sys.argv[0] if sys.argv else '').lower()
    if _is_dev_build():
        generation = _dev_profile_generation()
        suffix = {1:'DEV',2:'DEV2',3:'UX',4:'UX2',5:'UX3',6:'UX4',7:'UX5',8:'NetworkDEV',9:'V225P0DEV'}[generation]
        target_dir = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'NatHUD_' + suffix)
        os.makedirs(target_dir, exist_ok=True)
        return os.path.join(target_dir, 'config_' + suffix.lower() + '.json')
    if '_test' in exec_name or 'test_' in exec_name or 'auditor' in exec_name:
        app_data = os.environ.get('APPDATA', os.path.expanduser('~'))
        target_dir = os.path.join(app_data, 'NatHUD_Test')
        os.makedirs(target_dir, exist_ok=True)
        return os.path.join(target_dir, 'config_test.json')

    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    
    # Same precedence as START_NATHUD.cmd: one default profile for direct,
    # shortcut and launcher starts. An existing portable profile is retained
    # until the user explicitly selects/migrates another one.
    portable = os.path.join(base, 'config.json')
    target_dir = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'NatHUD')
    target = os.path.join(target_dir, 'config.json')
    if os.path.isfile(target):
        return target
    if os.path.isfile(portable):
        return portable
    os.makedirs(target_dir, exist_ok=True)
    return target

CONFIG_PATH = get_config_path()
from profile_scope import profile_autostart, profile_scope
from feishin_remote import bind_feishin_profile
_PROFILE_EXE = sys.executable if getattr(sys,'frozen',False) else __file__
bind_feishin_profile(CONFIG_PATH,_PROFILE_EXE)
from network_media.adapters.android_tv import bind_network_profile
bind_network_profile(CONFIG_PATH)

def get_custom_theme_path():
    cfg_path = get_config_path()
    return os.path.join(os.path.dirname(os.path.abspath(cfg_path)), 'custom_theme.json')

CUSTOM_THEME_PATH = get_custom_theme_path()


def load_custom_theme():
    t = dict(DEFAULT_CUSTOM_THEME)
    p = CUSTOM_THEME_PATH
    if not os.path.exists(p):
        res_p = get_resource_path('custom_theme.json')
        if os.path.exists(res_p):
            p = res_p
    if os.path.exists(p):
        try:
            with open(p, 'r', encoding='utf-8') as f:
                t.update(json.load(f))
        except Exception:
            pass
    return t

def save_custom_theme_file(theme_dict):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(CUSTOM_THEME_PATH)), exist_ok=True)
        atomic_json_write(CUSTOM_THEME_PATH, theme_dict)
    except Exception:
        pass

DEFAULT_CONFIG = {
    "language": "ru",
    "config_version": 2,
    "x": None,
    "y": None,
    "w": 340,
    "h": 95,
    "wide_w": 340,
    "wide_h": 95,
    "cube_size": 100,
    "is_cube": False,
    "opacity": 0.95,
    "theme": "tokyo_night",
    "always_on_top": True,
    "window_layer_mode": None,
    "window_layer_last_non_top": "normal",
    "hide_from_taskbar": True,
    "minimize_to_tray": True,
    "close_to_tray": True,
    "auto_launch_feishin": False,
    "lock_position": False,
    "lock_size": False,
    "custom_layout_enabled": False,
    "custom_layout_active": "default",
    "custom_layouts": {},
    "fullscreen_behavior": "keep",
    "snap_to_edges": True,
    "snap_distance_px": 16,
    "taskbar_overlay": False,
    "taskbar_widget_side": "off",
    "taskbar_widget_monitor": "",
    "taskbar_widget_width": 420, "taskbar_widget_offset_x": 0,
    "taskbar_widget_backend": "owned",
    "taskbar_widget_width_mode": "fill",
    "taskbar_widget_auto_uia": True,
    "taskbar_appbar_edge": "bottom",
    "wheel_volume": True,
    "show_cover_art": True,
    "enable_ambient_glow": True,
    "free_desktop_mode": False,
    "enable_karaoke_lyrics": False,
    "edge_dock_enabled": False,
    "enable_global_hotkeys": False,
    "global_hotkey_bindings": dict(DEFAULT_BINDINGS),
    "feishin_executable": "",
    "mpv_pipe": "",
    "feishin_native_volume": True,
    "browser_mixer_fallback": False,
    "browser_bridge_enabled": True,
    "feishin_remote_port": 4333,
    "offline_lyrics_cache": True,
    "navidrome_url": "",
    "navidrome_user": "",
    "navidrome_pass": "",
    "network_media_enabled": False,
    "network_devices": [],
    "border_radius_mode": "auto", "border_radius_fixed": 10,
    "border_radius_large": 10, "border_radius_medium": 6, "border_radius_small": 4,
    "border_width": 1.0, "border_width_mode": "auto", "border_width_nano": 0.5,
    "border_width_cube": 1.0, "border_width_strip": 0.5, "border_width_wide": 1.0, "border_width_card": 1.5,
    "border_color_mode": "adaptive", "border_color_fixed": "#7aa2f7", "border_opacity": 80,
    "feedback_ms": 2500, "vol_badge_ms": 1500, "volume_osd_ms": 1800, "tooltip_delay_ms": 180, "pill_collapse_ms": 1200, "wheel_volume_step": 5, "wheel_seek_step": 5, "wheel_opacity_step": 5,
    "double_click_mode": "off", "double_click_action": "play_pause", "double_click_preset": [340,95], "double_click_alternate": [68,54],
    "ctrl_mouse_nav": True, "ctrl_middle_mute": True, "middle_drag_move": True, "middle_click_source": True, "middle_click_action": "source", "left_click_action": "off", "right_click_action": "menu", "mouse_xbtn_nav": True, "context_menu_preset": "compact", "context_menu_items": {}, "context_menu_order": [], "context_menu_smart_active": True,
    "shift_wheel_seek": True, "invert_wheel_seek": False, "ctrl_wheel_opacity": True, "ctrl_alt_wheel_source": True,
    "playback_speed": 1.0, "ui_preset": "balanced",
    "btn_visible_repeat": True, "btn_visible_ab": True, "btn_visible_star": True, "btn_visible_lyrics": True,
    "btn_visible_speed": True, "btn_visible_vol": True, "btn_visible_cover": True, "btn_visible_source": True, "btn_visible_help": True,
    "shortcuts_opacity": 0.96, "shortcuts_scale": 100, "shortcuts_size": None, "shortcuts_pos": None, "shortcuts_pinned": False,
    "audio_mixer_enabled": True, "btn_visible_mixer": True, "mixer_preset": "flyout", "mixer_opacity": 0.96, "mixer_sizes": {},
    "mixer_show_inactive": False, "mixer_show_meters": True, "mixer_pinned_apps": [], "mixer_hidden_apps": [], "mixer_hidden_devices": [], "mixer_detached_pos": None,
    "replace_volume_osd": False, "volume_osd_mode": "osd", "volume_osd_step": 2, "mixer_tray_icon": False, "dynamic_pill_enabled": False, "smart_dodge_enabled": False, "mixer_audio_profiles": {}, "auto_ducking_enabled": False, "auto_ducking_percent": 50,
    "user_plugins_enabled": False, "user_plugins_active": [], "user_plugins_config": {}, "active_plugin_source": "",
    "show_cube_corner_buttons": False,
    "remote_bot_enabled": False,
    "remote_bot_url": "",
    "remote_bot_device_id": "nathud_pc",
    "remote_bot_secret": "",
    "remote_bot_protected": "",
    "remote_bot_max_volume": 80
}

def load_config():
    raw = None
    exists = os.path.exists(CONFIG_PATH)
    if exists:
        try:
            raw = read_json_object(CONFIG_PATH)
        except Exception:
            raw = None
    if 'migrate_config' in globals():
        cfg, changed = migrate_config(raw, DEFAULT_CONFIG)
    else:
        cfg = dict(DEFAULT_CONFIG)
        if isinstance(raw, dict):
            cfg.update(raw)
        changed = False
    # NetworkDEV hotfix: native volume is the required default, not MPV mixer compatibility.
    # One-time migration only; preserve any explicit choice after this migration.
    if _dev_profile_generation() == 8 and not cfg.get('native_volume_hotfix_v1'):
        cfg['feishin_native_volume'] = True
        cfg['native_volume_hotfix_v1'] = True
        changed = True
    cfg = normalize_config(cfg, DEFAULT_CONFIG)
    if 'load_for_profile' in globals():
        try:
            changed=load_for_profile(cfg,CONFIG_PATH) or changed
        except Exception as exc:
            safe_failure('Navidrome credential migration',exc)
    if exists and changed and isinstance(raw, dict) and 'atomic_json_write' in globals():
        try:
            atomic_json_write(CONFIG_PATH, disk_config(cfg) if 'disk_config' in globals() else cfg)
        except Exception:
            pass
    return cfg

_config_writer = None

def save_config(cfg):
    try:
        writer=globals().get("_config_writer")
        if writer is not None:
            writer.submit(disk_config(cfg)); return
        os.makedirs(os.path.dirname(os.path.abspath(CONFIG_PATH)), exist_ok=True)
        atomic_json_write(CONFIG_PATH, disk_config(cfg) if 'disk_config' in globals() else cfg)
    except Exception as exc:
        safe_failure('Config save',exc)

# ─── Windows Autostart ────────────────────────────────────────────────────────

REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = profile_autostart(CONFIG_PATH, _PROFILE_EXE)

def is_autostart_enabled() -> bool:
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ)
        winreg.QueryValueEx(key, APP_REG_NAME)
        winreg.CloseKey(key)
        return True
    except (FileNotFoundError, OSError):
        return False

def set_autostart(enable: bool):
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE)
        if enable:
            if getattr(sys, 'frozen', False):
                cmd = f'"{sys.executable}" --tray'
            else:
                pyw = sys.executable.replace("python.exe", "pythonw.exe")
                cmd = f'"{pyw}" "{os.path.abspath(__file__)}" --tray'
            cmd += f' --profile-config "{os.path.abspath(CONFIG_PATH)}"'
            if _dev_profile_generation(): cmd += f' --dev-profile {_dev_profile_generation()}'
            winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_REG_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except OSError as e:
        print(f"Autostart registry error: {e}")

# ─── MPV IPC Client ──────────────────────────────────────────────────────────


# ─── Internationalization (i18n) & About Dialog ───────────────────────────────

from ui_strings import LANGUAGES, I18N, tr


# ─── Smart Launch & App Triggers Dialog ───────────────────────────────────────


from mpv_client import MpvClient

# ─── Windows Media Keys & SMTC ───────────────────────────────────────────────

VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREV = 0xB1
VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE
KEYUP = 0x0002

def send_media_key(vk):
    try:
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, KEYUP, 0)
    except Exception:
        pass

# ─── Windows Universal Media Controller (SMTC: Deezer, Spotify, Web, etc.) ────

import threading
import asyncio

from smtc_controller import HAS_WINSDK

from media_labels import format_app_name, get_app_icon_str


# ─── WASAPI Per-Process Audio Control (pycaw) ──────────────────────────────

try:
    from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
    HAS_PYCAW = True
except Exception:
    HAS_PYCAW = False

def _matching_audio_controls(app_id):
    """Use the selected desktop app_id or verified package AUMID, not a UI label."""
    desktop=audio_identity(app_id);package=packaged_identity(app_id)
    if not HAS_PYCAW or not (desktop or package):return []
    sessions=[]
    for session in AudioUtilities.GetAllSessions():
        try:
            proc=session.Process
            if not proc:continue  # System sounds have no application process.
            name=proc.name().casefold()
        except Exception as exc:
            if type(exc).__name__=='NoSuchProcess':continue
            return []
        try:
            if name in SYSTEM:continue
            if desktop and name!=desktop[0]:continue
            full=proc.exe()
            if not full or not audio_identity(full):return []
            if package:
                if name in BROWSERS:continue
                identity=windows_process_package(proc.pid)
                if not identity:continue
                if identity[0].casefold()!=package[0]:continue
                ctl=session._ctl.QueryInterface(ISimpleAudioVolume)
                sessions.append((proc.pid,full,*identity,ctl))
            else:
                sessions.append((proc.pid,full,session._ctl.QueryInterface(ISimpleAudioVolume)))
        except Exception:
            return []
    return matching_packaged_sessions(app_id,sessions) if package else matching_sessions(app_id,sessions)


def _mixer_read_background(app_id):
    if not HAS_PYCAW: return None, None
    import comtypes
    comtypes.CoInitialize()
    try:
        controls=_matching_audio_controls(app_id)
        return control_volume(controls),control_mute(controls)
    except Exception:
        return None,None
    finally: comtypes.CoUninitialize()


def _timed_mixer_read(app_id):
    # The observation starts before reading, not when Qt receives the result.
    observed_at=time.monotonic()
    return (*_mixer_read_background(app_id),observed_at)


def _mixer_command_background(valid, smtc, target, kind, value):
    if not HAS_PYCAW: return 'unsupported', None
    import comtypes
    comtypes.CoInitialize()
    try:
        _,app_id,_,title,artist=target
        def same_target():
            state=smtc.get_state()
            return (valid() and state.get('has_session') and state.get('app_id')==app_id
                    and state.get('title')==title and state.get('artist')==artist
                    and sum(x.get('app_id')==app_id for x in smtc.get_available_sessions())==1
                    and valid())
        if not same_target():return 'rejected',None
        return mixer_write(same_target,_matching_audio_controls(app_id),kind,value)
    finally: comtypes.CoUninitialize()


def _native_volume_background(valid, mpv, target, port, username, password, kind, value):
    pipe,path=target
    def same_target():
        return valid() and mpv._pipe()==pipe and mpv.get('path',pipe_path=pipe)==path and valid()
    if not valid():return 'rejected',None
    try:
        with socket.create_connection(('127.0.0.1',int(port)),timeout=0.05):pass
    except OSError:
        return 'unavailable_before_write',None
    if not same_target():return 'rejected',None
    if not mpv.feishin_pipe(pipe):return 'unavailable_before_write',None
    binding=mpv.feishin_smtc_binding(pipe)
    if not matches_app('feishin.exe',binding):return 'unavailable_before_write',None
    before=mpv.get('volume',pipe_path=pipe)
    if not finite(before):return 'unavailable_before_write',None
    try:
        status,goal=_native_volume_pool.attempt((pipe,mpv.pipe_server_stamp(pipe)),port,username,password,same_target,kind,value,
            state_guard=lambda state: (mpv.feishin_smtc_binding(pipe)==binding and native_song_matches(state,mpv.get('metadata',pipe_path=pipe),mpv.get('media-title',pipe_path=pipe))),
            current_volume=lambda:mpv.get('volume',pipe_path=pipe))
    except Exception:
        return 'unconfirmed',None
    if status!='sent':return status,goal
    return confirm_local_native_volume(valid,same_target,mpv,pipe,before,goal)


def _auto_volume_background(valid, mpv, target, port, username, password, kind, value, backoff=None):
    pipe,path=target
    stamp=mpv.pipe_server_stamp(pipe) if pipe and valid() else None
    def bound():
        return bool(stamp and valid() and mpv._pipe()==pipe and mpv.pipe_server_stamp(pipe)==stamp and valid())
    def same_target():
        return bound() and mpv.get('path',pipe_path=pipe)==path and bound()
    def native():
        attempt=lambda:_native_volume_background(bound,mpv,target,port,username,password,kind,value)
        if backoff is None:return attempt()
        return backoff.run((pipe,stamp,port),same_target,attempt)
    return select_volume_route(same_target, (
        ('Feishin API',native),
        ('MPV',lambda:mpv_operation(bound,mpv,target,kind,value)),
    ))


def _remote_auto_volume_background(valid, mpv, target, port, username, password, value):
    """Remote Bot obeys the same pre-write-only route selection as local HUD."""
    status,result=_auto_volume_background(valid,mpv,target,port,username,password,'volume',value)
    return status,result[1] if status=='acknowledged' else result


from smtc_controller import SmtcController

# ─── Navidrome Star API ───────────────────────────────────────────────────────

def star_song_api(cfg, song_id, unstar=False):
    return NavidromeClient(cfg).set_starred(song_id, not unstar)


def check_starred_api(cfg, song_id):
    return NavidromeClient(cfg).starred(song_id)


def find_song_id_by_query_api(cfg, query, artist=''):
    return NavidromeClient(cfg).unique_song(query, artist)





def _toggle_confirmed_star(client, song_id, title, artist, album=None, duration=None, valid=lambda:True):
    return toggle_confirmed_star(client, song_id, title, artist, album, duration, valid=valid)


# ─── Helpers ──────────────────────────────────────────────────────────────────



# ─── LRCLIB Synced Lyrics & Live Karaoke ──────────────────────────────────────

def parse_lrc_lines(lrc_str: str):
    if not lrc_str:
        return []
    lines = []
    pattern = re.compile(r'\[(\d+):(\d+(?:\.\d+)?)\](.*)')
    for line in lrc_str.splitlines():
        line = line.strip()
        m = pattern.match(line)
        if m:
            mins = int(m.group(1))
            secs = float(m.group(2))
            t = mins * 60 + secs
            txt = m.group(3).strip()
            if txt:
                lines.append((t, txt))
    lines.sort(key=lambda x: x[0])
    return lines

def get_active_lrc_line(parsed_lines, pos):
    if not parsed_lines or pos is None:
        return ""
    cur = ""
    for t, txt in parsed_lines:
        if t <= pos:
            cur = txt
        else:
            break
    return cur

def fetch_lrclib_lyrics(title: str, artist: str, duration: float = 0, cache=None):
    return fetch_lyrics(title, artist, duration, cache)


# ─── Global Windows Hotkeys Listener ──────────────────────────────────────────

# Implemented in hotkey_support.py (native worker, config and conflict checking).

# ─── Clickable Slider (Jump instantly on click) ──────────────────────────────



# ─── Styling ─────────────────────────────────────────────────────────────────

# ─── Color Themes & Styling ───────────────────────────────────────────────────


# Backward compatibility fallbacks


# ─── Lyrics Floating Window ──────────────────────────────────────────────────


# ─── Custom Theme Editor Dialog ──────────────────────────────────────────────


# ─── Vector Media Icons ──────────────────────────────────────────────────────


# ─── Adaptive Border Radius Config Dialog ─────────────────────────────────────



# ─── Main Mini-Player Window ─────────────────────────────────────────────────


# ─── Speed Control Popover Widget ─────────────────────────────────────────────



class NatHUDWindow(QWidget, HudLayouts, HudSettings, HudStateView):
    _wake_signal = pyqtSignal(); _local_result_signal = pyqtSignal()
    _mixer_read_fn=staticmethod(_timed_mixer_read)
    _has_pycaw=HAS_PYCAW
    def contextMenuEvent(self,event):
        # QWidget defines this virtual itself; explicitly forward to the view mixin.
        return HudSettings.contextMenuEvent(self,event)

    def _persist_settings(self):
        return save_config(self.cfg)

    def _set_autostart(self, enable: bool):
        return set_autostart(bool(enable))

    def _is_autostart_enabled(self) -> bool:
        return is_autostart_enabled()

    def _settings_profile_path(self):
        return CONFIG_PATH

    def __init__(self):
        super().__init__()
        configure_logging(CONFIG_PATH)
        self._wake_signal.connect(self._manual_show, Qt.ConnectionType.QueuedConnection); self._local_result_signal.connect(self._on_local_result_ready, Qt.ConnectionType.QueuedConnection)
        self.cfg = load_config()
        logger.info("NatHUD %s started", BUILD_ID)
        initial_size = restore_size(self.cfg)
        self.current_lang = language_code(self.cfg.get('language','ru'))
        self.mpv = MpvClient(self.cfg.get("mpv_pipe", ""))
        self._mpv_poller = SnapshotPoller(self.mpv.read_snapshot)
        self._local_transport = SerialTransport(on_result=self._local_result_signal.emit)
        self._local_nav_job = NavigationLane()
        self._local_nav_epoch = 0
        self._seek_hold = None
        self._vol_hold = None
        self._volume_drag_scope = None
        self._remote_bot_nav_lock = threading.Lock()
        self._last_mpv_play = None
        self._wheel_steps = WheelSteps()
        self._relative_intent = RelativeIntent()
        self._mixer_job = SingleFlight()
        self._native_volume_backoff=PreflightBackoff()
        self._mixer_snapshot = (None, None, None, None)
        self.window_layer_mode = mode_from_config(self.cfg)
        self.pinned = self.window_layer_mode == 'top'
        self._desktop_policy = DesktopPolicy()
        self._desktop_native = None
        self._taskbar_backend = TaskbarBackendController()
        self._widget_job = SingleFlight()
        self._widget_policy = SlotPolicy()
        self._widget_epoch = 0
        self._widget_next_scan = 0.
        self._widget_suspended = False
        self._widget_in_slot = False
        self._widget_last_slot = None
        self._widget_max_avail_w = None
        self._widget_grace_until = 0.
        self._widget_fallback_geometry = None
        self._explicit_hidden = False
        self._desktop_wanted = not any(arg in ('--tray', '/minimized', '-tray', '--minimized') for arg in sys.argv)
        last = self.cfg.get('window_layer_last_non_top', 'normal')
        self._last_non_top_mode = self.window_layer_mode if not self.pinned else (last if last in ('normal','desktop') else 'normal')
        self._desktop_error_reported = False
        self.opacity = self.cfg.get('opacity', 0.95)
        self.lock_position = self.cfg.get('lock_position', False)
        self.lock_size = self.cfg.get('lock_size', False)
        self.snap_to_edges = self.cfg.get('snap_to_edges', True)
        self.wheel_volume = self.cfg.get('wheel_volume', True)
        self._seeking = False
        self._live_resize = False
        self._live_resize_dirty = False
        self._live_resize_timer = QTimer(self)
        self._live_resize_timer.setSingleShot(True)
        self._live_resize_timer.timeout.connect(self._flush_live_resize)
        self._current_song_id = None
        self._starred = False; self._star_job = SingleFlight()
        self._feishin_remote_watcher = _feishin_remote_watcher; self._feishin_remote_live = None
        self._star_identity = None; self._star_checked = False; self._star_retry_after = 0.0
        self._repeat_mode = 'off' # 'off', 'track', 'playlist'
        self._ab_loop = ABLoopController()
        self._current_lyrics = ""
        self._drag_pos = None
        self._left_drag_moved = False; self._left_click_armed = False
        self._left_press_origin = None
        self._is_cube = self.cfg.get('is_cube', False)
        self._temp_status = None
        self._cube_scroll_tick = 0

        # Media Source Bridge (Auto-Detect, Feishin Only, or SMTC: Deezer, Spotify, etc.)
        self.media_source = self.cfg.get('media_source', 'auto')
        self._active_source = 'feishin'
        self._active_app_name = 'NatHUD'
        self._active_app_icon = '🎵'
        self.smtc = SmtcController()
        self.smtc.start()

        # Theme initialization
        theme_name = self.cfg.get('theme', 'tokyo_night')
        self.current_theme_key = theme_name
        self.current_theme = self._resolve_theme(theme_name)
        self._speed_popup = None
        self._middle_drag_pos = None
        self._is_middle_dragging = False
        self._middle_press_origin = None
        self._suppress_next_context_menu = False

        # Vector media icons (crisp and immune to Windows emoji glitches)
        txt_c = self.current_theme.get('text', '#c0caf5')
        play_txt_c = self.current_theme.get('play_text', '#0c0d14')
        self.icon_prev = make_media_icon('prev', txt_c, '#ffffff')
        self.icon_next = make_media_icon('next', txt_c, '#ffffff')
        self.icon_play = make_media_icon('play', play_txt_c, play_txt_c)
        self.icon_pause = make_media_icon('pause', play_txt_c, play_txt_c)

        self.setWindowTitle('NatHUD')
        self._apply_flags()

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowOpacity(self.opacity)

        # Allow shrinking down to micro/nano sizes (down to 38x30)
        self.setMinimumSize(38, 30)

        # Cover cache and ambient glow state
        self._cover_cache = OrderedDict()
        self._cover_job = SingleFlight()
        self._cover_retry = OrderedDict()
        self._current_cover_key = None
        self._current_dominant_color = None
        self._default_cover_pixmap = create_default_cover_pixmap(44, 6)

        # Build UI first
        self._build_ui()
        self._refresh_control_accessibility()

        # Restore the exact last actual window geometry, not a stale mode preset.
        self.resize(*initial_size)
        self._apply_window_geometry()

        if self.cfg.get('x') is not None and self.cfg.get('y') is not None:
            self.move(self.cfg['x'], self.cfg['y'])
        else:
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                self.move(geo.x() + (geo.width() - self.width()) // 2,
                          geo.y() + (geo.height() - self.height()) // 2)

        # Lazy-constructed secondary windows (0 RAM overhead until opened)
        self._lyrics_win = None

        # App Icon & System Tray
        self._init_icon()
        self._init_tray()

        # Auto-launch Feishin if configured and not already running (only if not starting in tray)
        start_in_tray = any(arg in ('--tray', '/minimized', '-tray', '--minimized') for arg in sys.argv)
        if not start_in_tray and self.cfg.get('auto_launch_feishin', False):
            def optional_launch(cfg):
                if not is_feishin_running():launch_feishin(cfg)
            threading.Thread(target=optional_launch,args=(dict(self.cfg),),daemon=True,name='NatHUD optional launch').start()

        # Timer for temporary status toast
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._clear_temp_cube_status)

        # Karaoke Ribbon & LRCLIB state (lazy until enabled)
        self._karaoke_ribbon = None
        self._init_smart_watchdog()
        self._init_remote_bot()
        self._lyrics_cache = OrderedDict()
        self._lyrics_job = SingleFlight()
        self._lyrics_retry = OrderedDict()
        self._lyrics_disk = (LyricsDiskCache(os.path.join(os.path.dirname(CONFIG_PATH), 'lyrics_cache'))
                             if self.cfg.get('offline_lyrics_cache', True) else None)
        self._current_lyrics_identity = None
        self._current_duration = 0.0

        # Edge Dock and snap are independent. Dock only after deliberate drag.
        self._docked_side = None
        self._dock_screen_name = None
        self._dock_hide_timer = QTimer(self)
        self._dock_hide_timer.setSingleShot(True)
        self._dock_hide_timer.timeout.connect(self._slide_in_dock)
        self._dock_hover_timer=QTimer(self);self._dock_hover_timer.setInterval(150);self._dock_hover_timer.timeout.connect(self._dock_hover_poll)

        # Global Hotkeys listener
        self.hotkey_listener = GlobalHotkeyListener(self.cfg.get('global_hotkey_bindings'))
        if self.cfg.get('enable_global_hotkeys', False):
            self.hotkey_listener.start()

        # Network Remote Manager (Google Cast / DLNA / Mock)
        self.remote_mgr = NetworkRemoteManager(self)
        self.remote_mgr.registry.load_config_list([d for d in self.cfg.get('network_devices', []) if isinstance(d, dict) and d.get('protocol') != 'browser'])
        self.remote_mgr.snapshot_changed.connect(lambda snap: self._sync_state())
        self.remote_mgr.devices_changed.connect(self._on_remote_devices_changed)
        self.remote_mgr.command_result.connect(self._on_browser_command_result)
        if self.cfg.get('network_media_enabled', False):
            self.remote_mgr.enable()
            self.remote_mgr.scan()
        if self.cfg.get('browser_bridge_enabled', False): QTimer.singleShot(0, lambda: self._start_browser_bridge(interactive=False))
        QTimer.singleShot(0, lambda: __import__('hud_actions').init_optional_extensions(self))
        app_inst = QApplication.instance()
        if app_inst:
            app_inst.aboutToQuit.connect(self._on_app_about_to_quit)
            __import__('hud_theme').set_tooltip_delay(app_inst, self.cfg.get('tooltip_delay_ms', 180))

        # Measure event-loop stalls separately from render duration. These
        # are rolling aggregate samples, not media history or profiler claims.
        self._render_timings=TimingWindow()
        self._heartbeat_timings=TimingWindow()
        self._heartbeat_last=time.monotonic()
        self._heartbeat_report=self._heartbeat_last
        self._heartbeat_timer=QTimer(self)
        self._heartbeat_timer.setInterval(100)
        self._heartbeat_timer.timeout.connect(self._gui_heartbeat)
        self._heartbeat_timer.start()

        # Update timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync_state)
        self.timer.start(350)
        self._desktop_timer = QTimer(self)
        self._desktop_timer.setInterval(350)
        self._desktop_timer.timeout.connect(self._desktop_tick)
        self._taskbar_event_timer = QTimer(self)
        self._taskbar_event_timer.setSingleShot(True)
        self._taskbar_event_timer.setInterval(16)
        self._taskbar_event_timer.timeout.connect(self._desktop_tick)
        self._sync_taskbar_watch()
        if self.window_layer_mode == 'desktop' or self._taskbar_overlay_active():
            self._desktop_timer.start()
        self._screen_recovery_timer = QTimer(self)
        self._screen_recovery_timer.setSingleShot(True)
        self._screen_recovery_timer.setInterval(350)
        self._screen_recovery_timer.timeout.connect(self._recover_screen_position)
        if app_inst:
            app_inst.screenAdded.connect(self._screen_added)
            app_inst.screenRemoved.connect(self._schedule_screen_recovery)
            for screen in app_inst.screens(): self._screen_added(screen)
        self._schedule_screen_recovery()

    @property
    def lyrics_win(self):
        lw = self.__dict__.get('_lyrics_win')
        if lw is None:
            lw = LyricsWindow(self)
            self._lyrics_win = lw
        return lw

    @lyrics_win.setter
    def lyrics_win(self, value):
        self._lyrics_win = value

    @property
    def karaoke_ribbon(self):
        kr = self.__dict__.get('_karaoke_ribbon')
        if kr is None:
            kr = KaraokeRibbon(None)
            self._karaoke_ribbon = kr
        return kr

    @karaoke_ribbon.setter
    def karaoke_ribbon(self, value):
        self._karaoke_ribbon = value

    def _screen_added(self, screen):
        screen.availableGeometryChanged.connect(self._schedule_screen_recovery)
        screen.geometryChanged.connect(self._schedule_screen_recovery)
        self._schedule_screen_recovery()

    def _schedule_screen_recovery(self, *_):
        if not getattr(self,'_shutdown_started',False): self._screen_recovery_timer.start()

    def _recover_screen_position(self, force=False):
        if getattr(self,'_shutdown_started',False) or self.isMinimized(): return
        if self._taskbar_widget_active():
            if not force:
                self._widget_next_scan=0.
                # availableGeometryChanged may fire for temporary shell UI.
                # Let the real bar/monitor key decide whether the slot changed.
                if self._widget_last_slot is not None and not self._widget_grace_until:
                    self._widget_grace_until=time.monotonic()+4.5
                self._queue_taskbar_check()
                return
            self._deactivate_taskbar_widget()
        def box(r): return (r.x(),r.y(),r.width(),r.height())
        screens=[self._workarea(screen) for screen in QApplication.screens()]
        primary=QApplication.primaryScreen()
        primary=self._workarea(primary) if primary else None
        if force and primary:
            x,y,w,h=primary; pos=(x+max(0,(w-self.width())//2),y+max(0,(h-self.height())//2))
        else:
            pos=recover_position(box(self.geometry()),screens,primary,12 if getattr(self,'_docked_side',None) else 18)
        if not force and getattr(self,'_docked_side',None):
            dock_screen=self._dock_screen()
            if dock_screen is None or not self._dock_allowed(dock_screen,self._docked_side):
                self._clear_dock(reveal=dock_screen is not None)
                pos=recover_position(box(self.geometry()),screens,primary,18)
        if pos is not None:
            self._clear_dock()
            self.move(*pos); self._persist_geometry()

    def _recover_from_tray(self):
        self._manual_show()
        self._set_opacity(1.0)
        self._recover_screen_position(force=True)

    def _queue_taskbar_check(self):
        if (not getattr(self, '_shutdown_started', False)
                and (self._taskbar_overlay_active() or self.window_layer_mode=='desktop')
                and not self._taskbar_event_timer.isActive()):
            self._taskbar_event_timer.start()

    def _sync_taskbar_watch(self):
        try:
            if self._taskbar_overlay_active() or self.window_layer_mode=='desktop':
                if self._desktop_native is None:
                    self._desktop_native = WindowsDesktop()
                self._desktop_native.start_taskbar_watch(self._queue_taskbar_check)
            else:
                self._taskbar_event_timer.stop()
                if self._desktop_native is not None:
                    self._desktop_native.stop_taskbar_watch()
        except (OSError, RuntimeError, AttributeError):
            pass  # Existing 350 ms timer remains a fallback.

    def _desktop_tick(self):
        if getattr(self, '_shutdown_started', False) or (self.window_layer_mode != 'desktop' and not self._taskbar_overlay_active()) or not self._desktop_wanted or self._explicit_hidden:
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget() or QApplication.mouseButtons() != Qt.MouseButton.NoButton or self._live_resize:
            return
        try:
            if self._desktop_native is None:
                self._desktop_native = WindowsDesktop()
            hwnd = int(self.winId())
            if self._taskbar_overlay_active():
                if __import__('fullscreen_mode').desktop_tick_guard(self): return
                if self.isVisible() and not self.isMinimized():
                    if self._taskbar_widget_active():
                        self._taskbar_widget_tick(hwnd)
                    else:
                        allowed=self._desktop_native.taskbar_repair_allowed(hwnd)
                        self._desktop_native.yield_topmost(hwnd,allowed)
                        if allowed:self._desktop_native.keep_above_taskbar(hwnd)
                return
            obs = self._desktop_native.observe(hwnd)
            action = self._desktop_policy.decide(self.window_layer_mode, True, obs, time.monotonic())
            if action:
                ok = self._desktop_native.apply(hwnd, action)
                self._desktop_policy.applied_result(action, ok)
        except (OSError, RuntimeError, AttributeError) as exc:
            # Keep the regular non-topmost window usable; avoid repetitive errors.
            if not self._desktop_error_reported:
                self._desktop_error_reported = True
                print('NatHUD desktop mode unavailable:', type(exc).__name__)

    def _set_window_layer_mode(self, mode):
        if mode not in MODES: return
        self._ensure_visible_if_hidden()
        if mode == self.window_layer_mode: return
        self._clear_dock(reveal=True)
        leaving_overlay = mode != 'top' and self._taskbar_overlay_active()
        if leaving_overlay:
            self._deactivate_taskbar_widget()
            self.cfg['taskbar_overlay'] = False
            self._leave_taskbar_area()
        self.window_layer_mode = mode
        self.pinned = mode == 'top'
        if not self.pinned:
            self._last_non_top_mode = mode
        self.cfg['window_layer_mode'] = mode
        self.cfg['window_layer_last_non_top'] = self._last_non_top_mode
        self.cfg['always_on_top'] = self.pinned
        self._desktop_policy.reset()
        self._desktop_error_reported = False
        if mode == 'desktop' or self._taskbar_overlay_active():
            self._desktop_timer.start()
        else:
            self._desktop_timer.stop()
        self._sync_taskbar_watch()
        self._reapply_flags_preserving_visibility()
        self._update_pin_style()
        if leaving_overlay: self._persist_geometry()
        save_config(self.cfg)
        self._update_layer_actions()
        self._show_toast({'top':'Поверх всех окон','normal':'Обычное окно','desktop':'Виджет рабочего стола'}[mode])

    def _reapply_flags_preserving_visibility(self):
        # setWindowFlags may hide/recreate HWND. Detach taskbar backend first and preserve geometry & explicit hide.
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend is not None:
            try:
                tb.detach(int(self.winId()), widget=self)
            except Exception:
                pass
        visible = not self._explicit_hidden and self._desktop_wanted
        minimized = self.isMinimized()
        geom = self.normalGeometry() if minimized else self.geometry()
        self._apply_flags()
        if geom.isValid(): self.setGeometry(geom)
        if visible:
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            try:
                if minimized and self.window_layer_mode != 'desktop':
                    self.showMinimized()
                else:
                    self.showNormal()
            finally:
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        elif minimized and self._explicit_hidden:
            self.showMinimized()
        self._desktop_policy.reset()
        if tb is not None and self._taskbar_widget_active() and visible:
            self._widget_next_scan = 0.
            self._queue_taskbar_check()

    def _manual_hide(self):
        self._clear_dock(reveal=True)
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend is not None:
            try: tb.detach(int(self.winId()), widget=self)
            except Exception: pass
        self._explicit_hidden = True
        self._desktop_wanted = False
        self._desktop_policy.reset()
        self._hidden_by_watchdog = False
        self.hide()
        for name in ('_lyrics_win','_karaoke_ribbon','_vol_badge'):
            w = getattr(self, name, None)
            if w is not None: w.hide()
        if not getattr(self, '_tray_hide_notified', False) and getattr(self, 'tray_icon', None) and self.tray_icon.isVisible() and self.tray_icon.supportsMessages():
            self._tray_hide_notified = True
            self.tray_icon.showMessage('NatHUD', self.ui('NatHUD скрыт в трей — кликните по иконке, чтобы вернуть.'), QSystemTrayIcon.MessageIcon.Information, 3500)

    def _ensure_visible_if_hidden(self):
        if getattr(self, '_explicit_hidden', False) or not self.isVisible() or self.isMinimized():
            self._manual_show()

    def _manual_show(self):
        self._clear_dock(reveal=True)
        self._explicit_hidden = False
        self._desktop_wanted = True
        self._hidden_by_watchdog = False
        self._desktop_policy.reset()
        self.showNormal()
        self._recover_screen_position()
        if self._taskbar_widget_active():
            self._widget_next_scan = 0.; self._queue_taskbar_check()
        self.raise_()
        self.activateWindow()

    def _manual_minimize(self):
        self._clear_dock(reveal=True)
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend is not None:
            try: tb.detach(int(self.winId()), widget=self)
            except Exception: pass
        self._explicit_hidden = True
        self._desktop_wanted = False
        self._desktop_policy.reset()
        self.showMinimized()

    def _add_window_layer_menu(self, parent):
        menu = parent.addMenu('Режим окна')
        from qt_compat.QtGui import QActionGroup
        group = QActionGroup(menu); group.setExclusive(True)
        for text, mode in [('Поверх всех окон','top'),('Обычное окно','normal'),('Виджет рабочего стола (Win+D)','desktop')]:
            a = menu.addAction(text); a.setCheckable(True); a.setData(mode); group.addAction(a)
            a.setChecked(mode == self.window_layer_mode)
            a.triggered.connect(lambda checked, m=mode: self._set_window_layer_mode(m) if checked else None)
        menu.aboutToShow.connect(lambda: [a.setChecked(a.data()==self.window_layer_mode) for a in group.actions()])
        overlay = menu.addAction('Поверх панели задач Windows (свободное размещение)'); overlay.setCheckable(True); overlay.setEnabled(sys.platform == 'win32')
        overlay.setChecked(self._taskbar_overlay_active()); overlay.triggered.connect(self._toggle_taskbar_overlay)
        menu.aboutToShow.connect(lambda: overlay.setChecked(self._taskbar_overlay_active() and not self._taskbar_widget_active()))
        __import__('hud_actions').add_follow_taskbar_menu_action(self, menu, lambda c: self._persist_settings())
        if win11_supported():
            widget_menu=menu.addMenu('Виджет панели Windows 11')
            widgets=QActionGroup(widget_menu); widgets.setExclusive(True)
            for label,side in (('Слева (авто)','left'),('Справа (авто)','right'),('Свободное размещение','off')):
                action=widget_menu.addAction(label);action.setCheckable(True);action.setData(side);widgets.addAction(action)
                action.triggered.connect(lambda checked, value=side:self._set_taskbar_widget(value) if checked else None)
            widget_menu.aboutToShow.connect(lambda:[a.setChecked(a.data()==self.cfg.get('taskbar_widget_side','off') if self._taskbar_widget_active() else a.data()=='off') for a in widgets.actions()])
            monitors=widget_menu.addMenu('Монитор')
            def choose_monitor():
                monitors.clear()
                for screen in QApplication.screens():
                    name=screen.name()
                    action=monitors.addAction(name); action.setCheckable(True)
                    action.setChecked(name==self.cfg.get('taskbar_widget_monitor'))
                    action.triggered.connect(lambda checked=False, n=name:self._set_taskbar_widget(self.cfg.get('taskbar_widget_side') if self._taskbar_widget_active() else 'left',n))
            monitors.aboutToShow.connect(choose_monitor)
            b_menu = widget_menu.addMenu('Способ размещения')
            b_grp = QActionGroup(b_menu); b_grp.setExclusive(True)
            for label, val in (
                ('Встроить в панель задач (SetParent)', 'embed'),
                ('Собственное окно панели (Owned)', 'owned'),
                ('Поверх панели задач (Overlay)', 'overlay'),
                ('Отдельная полоса экрана (AppBar)', 'appbar'),
            ):
                act = b_menu.addAction(label); act.setCheckable(True); act.setData(val); b_grp.addAction(act)
                act.triggered.connect(lambda checked, v=val: self._set_taskbar_widget_backend(v) if checked else None)
            b_menu.aboutToShow.connect(lambda: [a.setChecked(a.data()==self.cfg.get('taskbar_widget_backend', DEFAULT_TASKBAR_BACKEND)) for a in b_grp.actions()])
            uia_act = widget_menu.addAction('Авто-обход иконок панели (UIA)')
            uia_act.setCheckable(True)
            uia_act.triggered.connect(self._toggle_taskbar_widget_auto_uia)
            widget_menu.aboutToShow.connect(lambda: uia_act.setChecked(bool(self.cfg.get('taskbar_widget_auto_uia', True))))
            w_menu = widget_menu.addMenu('Ширина виджета')
            w_grp = QActionGroup(w_menu); w_grp.setExclusive(True)
            for label, val in (('Заполнить свободное место', 'fill'), ('Фиксированная ширина', 'fixed')):
                act = w_menu.addAction(label); act.setCheckable(True); act.setData(val); w_grp.addAction(act)
                act.triggered.connect(lambda checked, v=val: self._set_taskbar_widget_width_mode(v) if checked else None)
            w_menu.aboutToShow.connect(lambda: [a.setChecked(a.data()==self.cfg.get('taskbar_widget_width_mode', 'fill')) for a in w_grp.actions()])
            w_menu.addSeparator()
            for pw in (80, 140, 200, 280, 420, 600, 800):
                w_menu.addAction(f'{pw} px', lambda _c=False, v=pw: self._set_taskbar_widget_width_preset(v))
            e_menu = widget_menu.addMenu('Край полосы AppBar')
            e_grp = QActionGroup(e_menu); e_grp.setExclusive(True)
            for label, val in (('Снизу (над панелью задач)', 'bottom'), ('Сверху экрана', 'top')):
                act = e_menu.addAction(label); act.setCheckable(True); act.setData(val); e_grp.addAction(act)
                act.triggered.connect(lambda checked, v=val: self._set_taskbar_appbar_edge(v) if checked else None)
            e_menu.aboutToShow.connect(lambda: [a.setChecked(a.data()==self.cfg.get('taskbar_appbar_edge', 'bottom')) for a in e_grp.actions()])
        return menu

    def _update_layer_actions(self):
        if hasattr(self, 'tray_pin_act'):
            self.tray_pin_act.setChecked(self.pinned)
        for a in getattr(self, '_tray_layer_actions', []):
            if a.menu() is not None:
                continue
            a.setChecked((self._taskbar_overlay_active() and not self._taskbar_widget_active()) if a.data() is None else a.data()==self.window_layer_mode)

    def showEvent(self, e):
        super().showEvent(e)
        w, h = self.width(), self.height()
        idx = getattr(self, 'stack', None).currentIndex() if hasattr(self, 'stack') else 0
        if idx == 1:
            self._update_cube_responsive_layout(w, h)
        elif idx == 2:
            self._update_card_responsive_layout(w, h)
        elif idx == 3:
            self._update_strip_responsive_layout(w, h)
        elif idx == 4 and hasattr(self, 'custom_page'):
            self.custom_page.set_canvas_size(w, h)
        else:
            self._update_responsive_layout(w, h)
        self._refresh_card_style(w, h, force=True)
        if hasattr(self,'_desktop_policy'):
            self._desktop_policy.reset()
        if hasattr(self,'_screen_recovery_timer'):
            self._schedule_screen_recovery()

    def minimumSizeHint(self):
        return QSize(38, 30)

    def _apply_flags(self):
        flags = Qt.WindowType.FramelessWindowHint
        if self.pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.cfg.get('hide_from_taskbar', True):
            flags |= Qt.WindowType.Tool
        self.setWindowFlags(flags)
        lw = self.__dict__.get('_lyrics_win')
        if lw is not None:
            l_flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            if self.pinned:
                l_flags |= Qt.WindowType.WindowStaysOnTopHint
            was_visible = lw.isVisible()
            lw.setWindowFlags(l_flags)
            if was_visible and not self._explicit_hidden:
                lw.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                lw.show()
                lw.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

    def _resolve_theme(self, theme_key):
        if theme_key == 'custom':
            return load_custom_theme()
        return dict(THEMES.get(theme_key, THEMES['tokyo_night']))


    def get_effective_border_radius(self, w=None, h=None):
        mode = self.cfg.get('border_radius_mode', 'auto')
        if mode == 'fixed':
            return min(int(self.cfg.get('border_radius_fixed', 10)), max(0, min(w or self.width(), h or self.height())//2-1))

        if w is None:
            w = self.width()
        if h is None:
            h = self.height()
        ratio = w / max(1, h)

        r_large = int(self.cfg.get('border_radius_large', 10))
        r_med = int(self.cfg.get('border_radius_medium', 6))
        r_small = int(self.cfg.get('border_radius_small', 4))
        limit=max(0,min(w,h)//2-1)
        r_small,r_med,r_large=(min(limit,r) for r in (r_small,r_med,r_large))

        if h < 75 and ratio >= 1.35:
            # TitleBar Strip Mode (Ultra-sleek: 4px, Normal strip: 6px)
            return r_small if h <= 36 else r_med
        elif ratio < 1.35 and h < 150:
            # Cube Mode (Nano/Micro: 4px, Medium: 6px, Large: 10px)
            if w < 65 or h < 55:
                return r_small
            elif w < 110 and h < 110:
                return r_med
            else:
                return r_large
        else:
            # Standard Wide Player or Tall Card
            return r_large

    def get_effective_border_width(self, w=None, h=None):
        w, h = w or self.width(), h or self.height()
        idx = self.stack.currentIndex() if hasattr(self,'stack') else 0
        eff_idx = layout_mode(w, h) if idx == 4 else min(max(0, idx), 3)
        key = 'nano' if eff_idx == 1 and h < 46 else ('wide','cube','card','strip')[eff_idx]
        mode = self.cfg.get('border_width_mode','auto')
        val = self.cfg.get('border_width',1.) if mode == 'fixed' else self.cfg.get('border_width_'+key,1.)
        return 0. if self.cfg.get('border_color_mode') == 'none' else border_budget(w,h,val)

    def _refresh_card_style(self, w=None, h=None, force=False):
        if not hasattr(self, 'card'):
            return
        r = self.get_effective_border_radius(w, h)
        bw = self.get_effective_border_width(w,h)
        rgb = getattr(self, '_current_dominant_color', None)
        theme = dict(getattr(self, 'current_theme', THEMES.get('tokyo_night', {})))
        cm = self.cfg.get('border_color_mode','adaptive')
        col = QColor(*rgb) if cm == 'adaptive' and rgb else QColor(self.cfg.get('border_color_fixed','#7aa2f7') if cm == 'fixed' else theme.get('border','#26283b'))
        alpha = max(0,min(255,round(int(self.cfg.get('border_opacity',80))*2.55)))
        theme['_frame_color_override'] = f'rgba({col.red()}, {col.green()}, {col.blue()}, {alpha})'
        theme_key = (getattr(self, 'current_theme_key', 'tokyo_night'), cm, theme['_frame_color_override'])

        if not force:
            if (getattr(self, '_applied_radius', None) == r and
                getattr(self, '_applied_bw', None) == bw and
                getattr(self, '_applied_rgb', None) == rgb and
                getattr(self, '_applied_theme_key', None) == theme_key):
                return

        self._applied_radius = r
        self._applied_bw = bw
        self._applied_rgb = rgb
        self._applied_theme_key = theme_key

        write_if_changed(self.card, 'styleSheet', 'setStyleSheet', build_app_stylesheet(theme, ambient_rgb=rgb, border_radius=r, border_width=bw))
        if QApplication.instance() is not None: write_if_changed(QApplication.instance(), 'styleSheet', 'setStyleSheet', build_tooltip_stylesheet(theme))

    def _set_border_radius_mode(self, mode, fixed_val=None):
        self.cfg['border_radius_mode'] = mode
        if mode == 'fixed' and fixed_val is not None:
            self.cfg['border_radius_fixed'] = int(fixed_val)
        save_config(self.cfg)
        self._refresh_card_style(force=True)

    def _set_border_width(self, width_val):
        self.cfg['border_width'] = float(width_val)
        self.cfg['border_width_mode'] = 'fixed'
        save_config(self.cfg)
        self._refresh_card_style(force=True)

    def _dialog_custom_border_radius(self):
        cur = self.get_effective_border_radius()
        val, ok = QInputDialog.getInt(
            self,
            self.ui("Радиус скругления углов"),
            self.ui("Введите радиус скругления карточки (в пикселях, 0 - 40):"),
            cur, 0, 40, 1
        )
        if ok:
            self._set_border_radius_mode('fixed', val)

    def _dialog_custom_border_width(self):
        cur = self.get_effective_border_width()
        val, ok = QInputDialog.getDouble(
            self,
            self.ui("Толщина рамки"),
            self.ui("Введите толщину рамки вокруг карточки (в пикселях, 0.0 - 10.0):"),
            cur, 0.0, 10.0, 1
        )
        if ok:
            self._set_border_width(val)

    def _build_frame_menu(self, parent_menu=None): return __import__('hud_actions').build_frame_menu(self, parent_menu)

    def _update_ambient_glow(self, rgb=None):
        self._current_dominant_color = rgb
        if not hasattr(self, 'glow_effect'):
            return
        if not self.cfg.get('enable_ambient_glow', True):
            self.glow_effect.setEnabled(False)
            self._refresh_card_style(force=True)
            return

        self.glow_effect.setEnabled(True)
        if rgb:
            r, g, b = rgb
            self.glow_effect.setColor(QColor(r, g, b, 130))
            self._refresh_card_style(force=True)
        else:
            theme = self.current_theme if hasattr(self, 'current_theme') else THEMES['tokyo_night']
            c_acc = QColor(theme.get('accent', '#7aa2f7'))
            self.glow_effect.setColor(QColor(c_acc.red(), c_acc.green(), c_acc.blue(), 85))
            self._refresh_card_style(force=True)

    def _toggle_show_cover(self):
        cur = self.cfg.get('show_cover_art', True)
        self.cfg['show_cover_art'] = not cur
        save_config(self.cfg)
        if hasattr(self, 'cover_lbl'):
            show = self.cfg['show_cover_art'] and (self.width() >= 240) and (self.height() >= 70) and not self._is_cube
            self.cover_lbl.setVisible(show)

    def _toggle_ambient_glow(self):
        cur = self.cfg.get('enable_ambient_glow', True)
        self.cfg['enable_ambient_glow'] = not cur
        save_config(self.cfg)
        self._update_ambient_glow(getattr(self, '_current_dominant_color', None))

    def _sync_cover_art(self, candidates):
        """Render only current-source candidates, in priority order.

        Each candidate is (identity, immediate bytes, worker callable, args).
        Background results cannot change an unrelated source or previous track.
        """
        now = time.monotonic()
        active_keys = {item[0] for item in candidates}

        def remember(key, data):
            if data:
                pix = decode_bounded_cover(data)
                if not pix.isNull():
                    self._cover_cache[key] = (pix, extract_dominant_color(pix.toImage()))
                    self._cover_cache.move_to_end(key)
                    self._cover_retry.pop(key, None)
                    while len(self._cover_cache) > 24:
                        self._cover_cache.popitem(last=False)
                    return
            prev = self._cover_retry.get(key)
            att = (prev[1] if isinstance(prev, tuple) else 0) + 1
            delay = (1.0, 2.5, 6.0)[att - 1] if att <= 3 else 20.0
            self._cover_retry[key] = (now + delay, att)
            self._cover_retry.move_to_end(key)
            while len(self._cover_retry) > 128:
                self._cover_retry.popitem(last=False)

        result = self._cover_job.take()
        if result is not None and result[0] in active_keys:
            remember(*result)

        selected = None
        for key, data, fetch, args in candidates:
            re_ = self._cover_retry.get(key)
            retry_at = re_[0] if isinstance(re_, tuple) else float(re_ or 0)
            if key not in self._cover_cache and now >= retry_at:
                if data:
                    remember(key, data)
                elif fetch is not None:
                    self._cover_job.submit(key, fetch, *args)
            if key in self._cover_cache:
                selected = key
                break

        if selected is None:
            if self._current_cover_key is not None or getattr(self, '_current_full_pixmap', None) is not None:
                self._current_cover_key = None
                self._current_full_pixmap = None
                self._rendered_card_cover_size = None
                self._rendered_cover_size = None
                self.cover_lbl.setPixmap(create_default_cover_pixmap(max(1, self.cover_lbl.width()), 6, self.devicePixelRatioF()))
                self.card_cover_lbl.setPixmap(create_default_cover_pixmap(max(1, self.card_cover_lbl.width()), 10, self.devicePixelRatioF()))
                self._update_ambient_glow(None)
                if hasattr(self, '_sync_strip_cover_pixmap'): self._sync_strip_cover_pixmap()
            return

        self._cover_cache.move_to_end(selected)
        full_pix, color = self._cover_cache[selected]
        card_size = self.card_cover_lbl.width() if self.card_cover_lbl.width() > 50 else 160
        wide_size = max(1, self.cover_lbl.width())
        geometry = (wide_size, card_size, self.devicePixelRatioF())
        if selected != self._current_cover_key or geometry != getattr(self, '_rendered_cover_size', None):
            self._current_cover_key = selected
            self._current_full_pixmap = full_pix
            self._rendered_cover_size = geometry
            self._rendered_card_cover_size = card_size
            self.cover_lbl.setPixmap(make_rounded_pixmap(full_pix, wide_size, 6, geometry[2]))
            self.card_cover_lbl.setPixmap(make_rounded_pixmap(full_pix, card_size, 10, geometry[2]))
            self._update_ambient_glow(color)
            if hasattr(self, '_sync_strip_cover_pixmap'): self._sync_strip_cover_pixmap()

    def _sync_strip_artwork(self, source_icon):
        # Reuse the existing source-icon cell; never change the strip's geometry.
        label = self.strip_icon_lbl
        pix = getattr(self, '_current_full_pixmap', None)
        key = getattr(self, '_current_cover_key', None)
        if (pix is not None and key is not None and self.stack.currentIndex() == 3
                and label.isVisible() and self.cfg.get('show_cover_art', True)
                and self.cfg.get('btn_visible_cover', True)):
            size = max(1, min(label.width(), label.height()))
            stamp = (key, size, self.devicePixelRatioF())
            if stamp != getattr(self, '_strip_artwork_stamp', None):
                label.setPixmap(make_rounded_pixmap(pix, size, 3, stamp[2]))
                self._strip_artwork_stamp = stamp
        else:
            self._strip_artwork_stamp = None
            if label.text() != source_icon:
                label.setText(source_icon)
        if hasattr(self, '_sync_strip_cover_pixmap'): self._sync_strip_cover_pixmap()

    def _execute_hotkey_action(self, act):
        if act == 'play_pause':
            self._toggle_play_pause()
            self._show_temp_cube_status("⏯ Пауза/Плей")
        elif act == 'next':
            self._on_next_clicked()
        elif act == 'prev':
            self._on_prev_clicked()
        elif act == 'vol_up':
            self._step_volume(self.cfg.get('wheel_volume_step',5))
        elif act == 'vol_down':
            self._step_volume(-self.cfg.get('wheel_volume_step',5))
        elif act == 'cycle_src':
            self._cycle_active_source()
        elif act == 'cycle_src_prev':
            self._cycle_active_source(-1)
        elif act in ('seek_back','seek_forward'):
            self._step_seek(self.cfg.get('wheel_seek_step',5) * (-1 if act=='seek_back' else 1))
        elif act == 'mute':
            self._toggle_mute()
        elif act == 'toggle_hud':
            self._toggle_visible()
        elif act == 'toggle_mixer': self._toggle_audio_mixer()
        elif act == 'cycle_audio_device': self._cycle_audio_device()

    def _command_source(self):
        return command_source(getattr(self,'media_source','auto'),getattr(self,'_active_source','feishin'))

    def _local_target_key(self):
        if getattr(self,'remote_mgr',None) and self.remote_mgr.is_remote_active:return None
        if self._command_source()=='feishin':
            st=self._mpv_poller.current(); pipe=st.get('_pipe_path'); path=st.get('path')
            if getattr(self,'media_source','auto')=='feishin' and '_feishin_smtc_binding' in st and not st['_feishin_smtc_binding']:
                return None
            stamp=st.get('_pipe_server_stamp')
            return ('mpv',pipe,path,stamp) if pipe and path and stamp else None
        st=self.smtc.get_state(); aid=st.get('app_id'); app=st.get('app_name')
        return ('mixer',aid,app,st.get('title'),st.get('artist')) if st.get('has_session') and aid and app else None

    def _invalidate_local_commands(self):
        self._local_nav_epoch=getattr(self,'_local_nav_epoch',0)+1
        self._local_transport.select(None)
        if hasattr(self,'_local_nav_job'):self._local_nav_job.invalidate()
        if hasattr(self,'smtc') and hasattr(self.smtc,'invalidate_local'):self.smtc.invalidate_local()
        self._native_volume_backoff.reset()
        _feishin_remote_watcher.reset()
        self._star_checked = False; self._star_retry_after = 0.0; self._remote_star_song_id = None; self._remote_star_tried = False
        self._last_local_volume_route=(None,None)
        self._relative_intent.clear()
        self._browser_volume_ids=set();self._volume_scopes={}
        self._seeking = False
        self._seek_hold = None; self._last_confirmed_seek = None
        self._vol_hold = None
        self._volume_drag_scope=None
        popup=getattr(self,'_speed_popup',None)
        if popup is not None:popup.hide()

    def _submit_local(self,kind,value=None):
        target=self._local_target_key()
        self._local_transport.select(target)
        ok=False
        if target and target[0]=='mpv':
            if kind in ('volume','volume_delta') and self.cfg.get('feishin_native_volume',False):
                ok=self._local_transport.submit(target,kind,_auto_volume_background,self.mpv.for_stamp(target[3]),target[1:3],int(self.cfg.get('feishin_remote_port',4333)),os.environ.get('NATHUD_FEISHIN_REMOTE_USER',''),os.environ.get('NATHUD_FEISHIN_REMOTE_PASSWORD',''),kind,value,self._native_volume_backoff,ttl=3.,replace_pending=kind in ('volume','seek'),delta_index=6 if kind=='volume_delta' else None)
            else:
                ok=self._local_transport.submit(target,kind,mpv_operation,self.mpv.for_stamp(target[3]),target[1:3],kind,value,replace_pending=kind in ('volume','seek'),delta_index=3 if kind in ('volume_delta','seek_delta') else None)
        elif target and kind in ('volume','volume_delta','mute'):
            if not mixer_identity_available(target[1]) or sum(x.get('app_id')==target[1] for x in self.smtc.get_available_sessions()) != 1:
                self._show_temp_cube_status('Аудиосессия не определена однозначно');return False
            if is_browser(target[1]) and not self.cfg.get('browser_mixer_fallback',False):
                __import__('hud_action_popover').show_browser_hint_popover(self,'Привяжите вкладку: звук браузера ≠ громкость видео');return False
            ok=self._local_transport.submit(target,kind,_mixer_command_background,self.smtc,target,kind,value,replace_pending=kind=='volume',delta_index=3 if kind=='volume_delta' else None)
        if not ok:self._show_temp_cube_status('Плеер недоступен / очередь занята')
        return ok

    def _consume_local_results(self,target):
        self._local_transport.select(target)
        results=self._local_transport.take()
        for i,r in enumerate(results):
            if r.status!='acknowledged':
                logger.info('Local command %s: %s',r.kind,r.status)
                self._relative_intent.clear()
                if r.kind in ('volume','volume_delta'):
                    if hasattr(self,'_handle_rejected_volume_ui') and not self._handle_rejected_volume_ui(has_more=any(x.kind in ('volume','volume_delta') for x in results[i+1:])): continue
                    self._last_local_volume_route=(None,None); self._vol_hold=None
                    if hasattr(self,'_sync_state'): QTimer.singleShot(0,self._sync_state)
                elif r.kind in ('seek','seek_delta'):
                    if any(x.kind in ('seek','seek_delta') for x in results[i+1:]) or (hasattr(self,'_has_pending_seek') and self._has_pending_seek()): continue
                    self._seek_hold=None; self._last_confirmed_seek=None
                self._show_temp_cube_status('Feishin Remote: проверьте сервер и авторизацию' if r.status=='native_unavailable' else 'Команда не подтверждена')
            elif r.kind in ('volume','volume_delta'):
                is_browser_mixer = r.target[0]=='mixer' and is_browser(r.target[1])
                label='Микшер браузера (Windows)' if is_browser_mixer else ('Микшер Windows' if r.target[0]=='mixer' else 'MPV')
                actual=r.value
                if isinstance(actual,tuple) and len(actual)==2: label,actual=actual
                self._last_local_volume_route=(r.target,label)
                if hasattr(self,'_apply_acknowledged_volume_ui'): self._apply_acknowledged_volume_ui(r.target,actual,label,has_more=any(x.kind in ('volume','volume_delta') for x in results[i+1:]))
                else: self._show_temp_cube_status(f'{label}: {actual}%')
            elif r.kind=='mute': self._show_temp_cube_status('🔇 Мут' if r.value else '🔈 Звук вкл')
            elif r.kind in ('seek','seek_delta'): (self._handle_seek_feedback(r.kind,r.value,has_more=any(x.kind in ('seek','seek_delta') for x in results[i+1:])) if hasattr(self,'_handle_seek_feedback') else self._show_temp_cube_status(f'Перемотка: {fmt_time(r.value)}'))

    def _toggle_mute(self):
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'): __import__('hud_actions').dispatch_plugin_command(self, 'mute'); return
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap = self.remote_mgr.last_snapshot
            if not snap or snap.connection_state != ConnectionState.READY or snap.is_stale or Capability.MUTE not in snap.capabilities or snap.is_muted is None:
                self._show_temp_cube_status('Mute недоступен'); return
            self.remote_mgr.router.route_toggle_mute(local_fn=lambda: None, remote_fn=self.remote_mgr.dispatch)
            return
        self._submit_local('mute')

    def _toggle_global_hotkeys(self):
        cur = self.cfg.get('enable_global_hotkeys', False)
        self.cfg['enable_global_hotkeys'] = not cur
        save_config(self.cfg)
        if self.cfg['enable_global_hotkeys']:
            self.hotkey_listener.start()
            self._show_temp_cube_status("⌨ Хоткеи ВКЛ")
        else:
            self.hotkey_listener.stop()
            self._show_temp_cube_status("⌨ Хоткеи ВЫКЛ")

    def _toggle_karaoke_lyrics(self):
        cur = self.cfg.get('enable_karaoke_lyrics', False)
        self.cfg['enable_karaoke_lyrics'] = not cur
        save_config(self.cfg)
        if not self.cfg['enable_karaoke_lyrics'] and self.__dict__.get('_karaoke_ribbon') is not None:
            self._karaoke_ribbon.hide()
            self._show_temp_cube_status("🎤 Караоке ВЫКЛ")
        else:
            self._show_temp_cube_status("🎤 Караоке ВКЛ")

    def _dock_screen(self):
        if self._dock_screen_name is None:
            return None
        return next((screen for screen in QApplication.screens()
                     if screen.name() == self._dock_screen_name), None)

    def _taskbar_overlay_active(self):
        return sys.platform == 'win32' and getattr(self,'window_layer_mode',None) == 'top' and getattr(self,'cfg',{}).get('taskbar_overlay') is True

    def _taskbar_widget_active(self):
        return (win11_supported() and self._taskbar_overlay_active()
                and self.cfg.get('taskbar_widget_side') in ('left','right'))

    @staticmethod
    def _rect_tuple(r):
        return (r.x(),r.y(),r.width(),r.height())

    def _widget_restore_fallback(self):
        # Preserve regular geometry in config even while the strip is
        # fitted to a taskbar. Never place fallback over the taskbar.
        if self.isMinimized():return
        saved=self.cfg
        w,h=restore_size(saved)
        x,y=saved.get('x'),saved.get('y')
        screen=(QApplication.screenAt(QPoint(x+w//2,y+h//2))
                if isinstance(x,int) and isinstance(y,int) else None)
        screen=screen or self.screen() or QApplication.primaryScreen()
        if screen is None:return
        area=self._rect_tuple(screen.availableGeometry())
        w=min(w,area[2]);h=min(h,area[3])
        if w<38 or h<30:return
        if not isinstance(x,int) or not isinstance(y,int):
            x=area[0]+(area[2]-w)//2;y=area[1]+(area[3]-h)//2
        x,y=clamp_position((x,y,w,h),area)
        geometry=(x,y,w,h)
        if self._rect_tuple(self.geometry())!=geometry:self.setGeometry(*geometry)
        self._widget_fallback_geometry=geometry
        self._widget_in_slot=False

    def _deactivate_taskbar_widget(self):
        if self.cfg.get('taskbar_widget_side','off')=='off':return
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend is not None:
            try: tb.detach(int(self.winId()), widget=self)
            except Exception: pass
        # Restore saved normal geometry before enabling its persistence.
        if win11_supported() and self._taskbar_widget_active():
            self._widget_restore_fallback()
        self.cfg['taskbar_widget_side']='off'
        self._widget_policy.reset();self._widget_epoch+=1
        self._widget_suspended=False;self._widget_in_slot=False
        self._widget_last_slot=None;self._widget_max_avail_w=None;self._widget_grace_until=0.
        if self._desktop_native is not None and self.isVisible() and self.pinned:
            self._desktop_native.yield_topmost(int(self.winId()),True)

    def _set_taskbar_widget_backend(self, backend):
        if backend not in TASKBAR_BACKENDS:return
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend is not None:
            try: tb.detach(int(self.winId()), widget=self)
            except Exception: pass
        self.cfg['taskbar_widget_backend'] = backend
        self._widget_policy.reset(); self._widget_epoch += 1; self._widget_next_scan = 0.
        if self._widget_last_slot is not None and self._widget_in_slot: self._widget_grace_until = time.monotonic() + 2.5
        save_config(self.cfg)
        if self._taskbar_widget_active():
            self._queue_taskbar_check()
        labels = {
            'embed': 'Встроить в панель задач (SetParent)',
            'owned': 'Собственное окно панели (Owned)',
            'overlay': 'Поверх панели задач (Overlay)',
            'appbar': 'Отдельная полоса экрана (AppBar)',
        }
        self._show_toast(self.ui(labels[backend]))

    def _toggle_taskbar_widget_auto_uia(self, checked):
        self.cfg['taskbar_widget_auto_uia'] = bool(checked)
        self._widget_policy.reset(); self._widget_epoch += 1; self._widget_next_scan = 0.
        if self._widget_last_slot is not None and self._widget_in_slot: self._widget_grace_until = time.monotonic() + 2.5
        save_config(self.cfg)
        if self._taskbar_widget_active(): self._queue_taskbar_check()
        self._show_toast(self.ui('Авто-обход иконок панели (UIA)' if checked else 'Ручная ширина на панели (без UIA)'))

    def _set_taskbar_widget_width_preset(self, width):
        self.cfg['taskbar_widget_width'] = max(64, min(1600, int(width))); self.cfg['taskbar_widget_width_mode'] = 'fixed'
        self._widget_policy.reset(); self._widget_epoch += 1; self._widget_next_scan = 0.
        if self._widget_last_slot is not None and self._widget_in_slot: self._widget_grace_until = time.monotonic() + 2.5
        save_config(self.cfg); (self._queue_taskbar_check() if self._taskbar_widget_active() else None); self._show_toast(f"{self.cfg['taskbar_widget_width']} px")

    def _set_taskbar_widget_width_mode(self, mode):
        if mode not in TASKBAR_WIDTH_MODES:return
        self.cfg['taskbar_widget_width_mode'] = mode
        if mode == 'fill': self.cfg['taskbar_widget_offset_x'] = 0
        self._widget_policy.reset(); self._widget_epoch += 1; self._widget_next_scan = 0.
        if self._widget_last_slot is not None and self._widget_in_slot: self._widget_grace_until = time.monotonic() + 2.5
        save_config(self.cfg); (self._queue_taskbar_check() if self._taskbar_widget_active() else None); self._show_toast(self.ui('Заполнить свободное место' if mode == 'fill' else 'Фиксированная ширина'))

    def _set_taskbar_appbar_edge(self, edge):
        if edge not in APPBAR_EDGES:return
        self.cfg['taskbar_appbar_edge'] = edge
        tb = getattr(self, '_taskbar_backend', None)
        if tb is not None and tb.active_backend == 'appbar':
            tb._appbar_last_key = None
        save_config(self.cfg)
        if self._taskbar_widget_active():
            self._queue_taskbar_check()
        self._show_toast(self.ui('Снизу (над панелью задач)' if edge == 'bottom' else 'Сверху экрана'))

    def _set_taskbar_widget(self, side, monitor=None):
        if not win11_supported() or side not in ('off','left','right'):return
        if side=='off':
            self._toggle_taskbar_overlay(True)
            return
        if not self._taskbar_widget_active():
            self._persist_geometry()
        self._clear_dock(reveal=True)
        if monitor is not None:
            screens=[sc for sc in QApplication.screens() if sc.name()==monitor]
            screen=screens[0] if len(screens)==1 else None
        else:
            screen=QApplication.screenAt(self.geometry().center()) or self.screen() or QApplication.primaryScreen()
        if screen is None:return
        self.cfg['taskbar_widget_side']=side
        self.cfg['taskbar_widget_monitor']=screen.name()
        self.cfg['taskbar_overlay']=True
        self._widget_policy.reset();self._widget_epoch+=1;self._widget_next_scan=0.
        self._widget_suspended=False;self._widget_in_slot=False
        self._widget_last_slot=None;self._widget_max_avail_w=None;self._widget_grace_until=0.
        self._set_window_layer_mode('top')
        self._ensure_visible_if_hidden()
        self._desktop_timer.start();self._sync_taskbar_watch();self._queue_taskbar_check()
        save_config(self.cfg);self._update_layer_actions()
        self._show_toast('Виджет панели: '+('слева' if side=='left' else 'справа'))

    def _taskbar_widget_tick(self, hwnd):
        now=time.monotonic()
        # Consume an old worker result even when its requested monitor
        # disappeared. No additional jobs while the provider is busy.
        result=self._widget_job.take()
        name=self.cfg.get('taskbar_widget_monitor','')
        screens=[sc for sc in QApplication.screens() if sc.name().casefold()==name.casefold()]
        screen=screens[0] if len(screens)==1 else None
        native=self._desktop_native
        tb=getattr(self,'_taskbar_backend',None)
        backend=self.cfg.get('taskbar_widget_backend','owned')
        bar=select_bar(native.taskbars(),name,self._rect_tuple(screen.geometry()),float(screen.devicePixelRatio())) if screen else None
        if tb is not None and backend=='appbar':
            allowed=native.taskbar_repair_allowed(bar.hwnd if bar else hwnd)
            if screen is not None:
                tb.tick_appbar(self,hwnd,screen,self.cfg.get('taskbar_appbar_edge','bottom'),allowed=allowed)
            else:
                tb.detach(hwnd,widget=self)
                self._widget_restore_fallback()
            return
        # Popups / actual fullscreen take priority. Yield topmost without snapping
        # the settled taskbar widget back to old floating coordinates on Alt-Tab/Start.
        allowed=native.taskbar_repair_allowed(bar.hwnd if bar else hwnd)
        if not allowed:
            if not self._widget_suspended:
                self._widget_epoch+=1;self._widget_policy.reset();self._widget_suspended=True
                if not self._widget_in_slot:self._widget_last_slot=None
            if tb is not None and backend in ('embed','owned'):
                tb.suspend(hwnd,widget=self)
            else:
                native.yield_topmost(hwnd,False)
            return
        if self._widget_suspended:
            self._widget_suspended=False;self._widget_next_scan=0.
            if self._widget_last_slot is not None:
                self._widget_grace_until=max(self._widget_grace_until,now+10.0)
        if screen and not bar and self._widget_last_slot is not None:
            if not self._widget_grace_until:self._widget_grace_until=now+4.5
            if now<=self._widget_grace_until:
                if tb is not None and backend in ('embed','owned'):
                    tb.suspend(hwnd,widget=self)
                else:
                    native.yield_topmost(hwnd,False)
                return
        if not screen or not bar:
            if tb is not None and tb.active_backend is not None:
                tb.detach(hwnd,widget=self)
            self._widget_policy.reset()
            self._widget_last_slot=None;self._widget_max_avail_w=None;self._widget_grace_until=0.
            self._widget_restore_fallback()
            native.yield_topmost(hwnd,native.taskbar_repair_allowed(hwnd))
            return
        screen_box=self._rect_tuple(screen.geometry());dpr=float(screen.devicePixelRatio())
        side=self.cfg['taskbar_widget_side'];base_w=self.cfg.get('taskbar_widget_width',420)
        if not self.cfg.get('taskbar_widget_auto_uia',True):
            sx,sy,sw,sh=screen_box;mx,my,mw,mh=bar.monitor;bx,by,bw,bh=bar.rect
            bl=int(round((bx-mx)/dpr))+sx;bt=int(round((by-my)/dpr))+sy
            blw=max(64,int(round(bw/dpr)));blh=max(30,int(round(bh/dpr)))
            req_w=max(64,min(blw,int(base_w)))
            off=0 if self.cfg.get('taskbar_widget_width_mode')=='fill' else max(0,min(blw-req_w,int(self.cfg.get('taskbar_widget_offset_x',0) or 0)))
            slot=((bl+blw-req_w-off) if side=='right' else (bl+off),bt,req_w,blh)
            meta=(bar,screen_box,dpr,side,req_w)
            self._widget_avail_slot=(bl,bt,blw,blh);self._widget_last_slot=(meta,slot);self._widget_grace_until=0.;self._widget_in_slot=True
            if tb is not None and backend in ('embed','owned'):
                tb.apply_slot(backend,self,hwnd,bar,slot,screen_box,dpr,native=native,allowed=True)
            else:
                if tb is not None and tb.active_backend in ('embed','owned','appbar'):tb.detach(hwnd,widget=self)
                if self._rect_tuple(self.geometry())!=slot:self.setGeometry(*slot)
                native.yield_topmost(hwnd,True);native.keep_above_taskbar(hwnd)
            return
        width=max(int(base_w),min(2400,int(screen_box[2]))) if self.cfg.get('taskbar_widget_width_mode')=='fill' else base_w
        meta=(bar,screen_box,dpr,side,width)
        key=(self._widget_epoch,*meta)
        scan_failed=False
        if result is not None and result[0]==key:
            scan=result[1]
            computed=logical_slot(bar,scan[1],screen_box,dpr,side,width) if scan else None
            if scan is None or scan[1] is None:
                scan_failed=True
                if self._widget_last_slot is not None:
                    self._widget_grace_until=max(self._widget_grace_until,now+12.0)
            else:
                avail_slot = logical_slot(bar, scan[1], screen_box, dpr, side, min(2400, int(screen_box[2])))
                if avail_slot is not None:
                    self._widget_max_avail_w = avail_slot[2]; self._widget_avail_slot = avail_slot
                    if computed is not None and self.cfg.get('taskbar_widget_width_mode') != 'fill':
                        off = max(0, min(max(0, avail_slot[2] - computed[2]), int(self.cfg.get('taskbar_widget_offset_x', 0) or 0)))
                        if off > 0: computed = (avail_slot[0] + avail_slot[2] - computed[2] - off if side == 'right' else avail_slot[0] + off, computed[1], computed[2], computed[3])
                # A successful scan that cannot fit a widget is not a transient error.
                if computed is None:
                    self._widget_last_slot=None;self._widget_max_avail_w=None;self._widget_grace_until=0.
                previous=self._widget_last_slot[1] if self._widget_last_slot and self._widget_last_slot[0][:4]==meta[:4] else None
                if previous is not None and computed is not None and computed[1]==previous[1] and computed[3]==previous[3] and abs(computed[0]-previous[0])<=6 and abs(computed[2]-previous[2])<=6:
                    computed=previous
                self._widget_policy.observe(key,computed,scan[0],now,previous_safe=previous)
        confirmed=self._widget_policy.current(key,now)
        if self._widget_in_slot and self._widget_policy.awaiting_confirmation(key,now):
            if now>=self._widget_next_scan and self._widget_job.submit(key,read_occupancy,bar):
                self._widget_next_scan=now+.35
            return
        if confirmed is not None:
            self._widget_last_slot=(meta,confirmed)
            if not scan_failed:self._widget_grace_until=max(self._widget_grace_until,now+10.0)
            slot=confirmed
        elif self._widget_last_slot is not None and self._widget_last_slot[0][:4]==meta[:4] and now<=self._widget_grace_until:
            slot=self._widget_last_slot[1]
        else:
            slot=None
        if slot is None:
            if tb is not None and tb.active_backend is not None:
                tb.detach(hwnd,widget=self)
            self._widget_last_slot=None;self._widget_max_avail_w=None;self._widget_grace_until=0.
            self._widget_restore_fallback()
        elif tb is not None and backend in ('embed','owned'):
            tb.apply_slot(backend,self,hwnd,bar,slot,screen_box,dpr,native=native,allowed=native.taskbar_repair_allowed(bar.hwnd))
            self._widget_in_slot=True
        else:
            if tb is not None and tb.active_backend in ('embed','owned','appbar'):
                tb.detach(hwnd,widget=self)
            if self._rect_tuple(self.geometry())!=slot:self.setGeometry(*slot)
            self._widget_in_slot=True
        # Recheck after placement and before any Z-order change; never
        # force a popup above or below the shell.
        if tb is None or backend=='overlay':
            if native.taskbar_repair_allowed(hwnd):
                native.yield_topmost(hwnd,True)
                if slot:native.keep_above_taskbar(hwnd)
            else:native.yield_topmost(hwnd,False)
        scan_interval=1.5 if confirmed is not None else 0.35
        if now>=self._widget_next_scan and self._widget_job.submit(key,read_occupancy,bar):
            self._widget_next_scan=now+scan_interval

    def _workarea(self, screen):
        g = screen.geometry() if self._taskbar_overlay_active() else screen.availableGeometry()
        return g.x(), g.y(), g.width(), g.height()

    def _leave_taskbar_area(self):
        if self.isMinimized(): return
        screen = QApplication.screenAt(self.geometry().center()) or self.screen() or QApplication.primaryScreen()
        if screen:
            g = screen.availableGeometry()
            pos = clamp_position((self.x(),self.y(),self.width(),self.height()),(g.x(),g.y(),g.width(),g.height()))
            self.move(*pos)

    def _toggle_taskbar_overlay(self, checked):
        if sys.platform != 'win32': return
        self._clear_dock(reveal=True)
        self._deactivate_taskbar_widget()
        if checked:
            self.cfg['taskbar_overlay'] = True
            self._set_window_layer_mode('top')
            self._desktop_timer.start()
        else:
            self.cfg['taskbar_overlay'] = False
            if self.window_layer_mode != 'desktop': self._desktop_timer.stop()
            self._leave_taskbar_area()
        self._sync_taskbar_watch()
        self._persist_geometry()
        save_config(self.cfg)
        self._update_layer_actions()
        self._show_toast('Панель задач: свободное размещение' if checked else 'Обычная рабочая область')

    def _clear_dock(self, reveal=False):
        if hasattr(self, '_dock_hide_timer'): self._dock_hide_timer.stop()
        if hasattr(self, '_dock_hover_timer'): self._dock_hover_timer.stop()
        if reveal and getattr(self, '_docked_side', None): self._slide_out_dock()
        self._docked_side = None
        self._dock_screen_name = None

    def _toggle_edge_dock(self, checked):
        self.cfg['edge_dock_enabled'] = bool(checked)
        if not checked:
            self._clear_dock(reveal=True)
            self._persist_geometry()
        else:
            # Don't hide the window beneath an open menu; arm on the next drag.
            self._clear_dock(reveal=True)
        if hasattr(self, 'tray_dock_act'): self.tray_dock_act.setChecked(bool(checked))
        save_config(self.cfg)
        self._show_temp_cube_status('Док: вкл' if checked else 'Док: выкл')

    def _snap_drag_position(self, pos, cursor):
        screen = (QApplication.screenAt(cursor)
                  or QApplication.screenAt(pos + QPoint(self.width() // 2, self.height() // 2))
                  or self.screen()
                  or QApplication.primaryScreen())
        if screen is None or not self.snap_to_edges:
            return pos
        xy = snap_position((pos.x(), pos.y(), self.width(), self.height()), self._workarea(screen), True, self.cfg.get('snap_distance_px',16))
        return QPoint(*xy)

    def _dock_allowed(self, screen, side):
        def box(r): return r.x(),r.y(),r.width(),r.height()
        rect=(self.x(),self.y(),self.width(),self.height())
        others=[box(sc.geometry()) for sc in QApplication.screens() if sc!=screen]
        return can_hide_at_edge(rect,self._workarea(screen),box(screen.geometry()),others,side)

    def _check_edge_dock(self, cursor):
        self._clear_dock()
        if self._taskbar_overlay_active() or not self.cfg.get('edge_dock_enabled', False) or self.lock_position:
            return
        screen = QApplication.screenAt(cursor)
        if screen is None: return
        side = dock_side((self.x(), self.y(), self.width(), self.height()), self._workarea(screen))
        if side is None or not self._dock_allowed(screen,side): return
        self._docked_side = side
        self._dock_screen_name = screen.name()
        if hasattr(self,'_dock_hover_timer'):self._dock_hover_timer.start()
        self._slide_out_dock()
        self._dock_hide_timer.start(1500)

    def _dock_hover_poll(self):
        # WM_NCHITTEST may consume hover on the thin visible strip. Poll only while armed.
        side=getattr(self,'_docked_side',None)
        if not side or not self.cfg.get('edge_dock_enabled',False) or self.lock_position:
            self._dock_hover_timer.stop();return
        if not self.isVisible() or self.isMinimized() or self._explicit_hidden:return
        if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons()!=Qt.MouseButton.NoButton:return
        screen=self._dock_screen()
        if not screen:self._clear_dock();self._schedule_screen_recovery();return
        here=(self.x(),self.y(),self.width(),self.height())
        hidden=here[:2]==dock_position(here,self._workarea(screen),side,True)
        inside=self.rect().contains(self.mapFromGlobal(QCursor.pos()))
        if inside:
            self._dock_hide_timer.stop()
            if hidden:self._slide_out_dock()
        elif not hidden and not self._dock_hide_timer.isActive():self._dock_hide_timer.start(1500)

    def _slide_out_dock(self):
        side = getattr(self, '_docked_side', None)
        if not side: return
        if hasattr(self, '_dock_hide_timer'): self._dock_hide_timer.stop()
        screen = self._dock_screen()
        if screen is None: return
        pos = dock_position((self.x(), self.y(), self.width(), self.height()), self._workarea(screen), side, False)
        self.move(*pos)

    def _slide_in_dock(self):
        if not self.cfg.get('edge_dock_enabled', False) or self.lock_position or not getattr(self, '_docked_side', None):
            return
        if not self.isVisible() or self.isMinimized() or self._explicit_hidden: return
        if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._dock_hide_timer.start(1500)
            return
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())): return
        screen = self._dock_screen()
        if screen is None:
            self._clear_dock()
            self._schedule_screen_recovery()
            return
        rect=(self.x(),self.y(),self.width(),self.height())
        if not self._dock_allowed(screen,self._docked_side):
            self._clear_dock(reveal=True)
            return
        pos = dock_position(rect, self._workarea(screen), self._docked_side, True)
        self.move(*pos)

    def _async_fetch_lrclib(self, title, artist, duration):
        key = lyrics_key(title, artist, duration)
        if not key[0] or key in self._lyrics_cache or time.monotonic() < self._lyrics_retry.get(key, 0):
            return False
        submitted = self._lyrics_job.submit(key, fetch_lrclib_lyrics, title, artist, duration, self._lyrics_disk)
        if submitted:
            self._lyrics_loading_key = key
        return bool(submitted or getattr(self, '_lyrics_loading_key', None) == key)

    def _collect_lyrics(self):
        result = self._lyrics_job.take()
        if result is None:
            return
        key, data = result
        if getattr(self, '_lyrics_loading_key', None) == key:
            self._lyrics_loading_key = None
        self._lyrics_result_changed = True
        if data:
            self._lyrics_cache[key] = (parse_lrc_lines(data['synced']), data['plain'] or data['synced'])
            self._lyrics_cache.move_to_end(key)
            while len(self._lyrics_cache) > 128:
                self._lyrics_cache.popitem(last=False)
            self._lyrics_retry.pop(key, None)
        else:
            self._lyrics_retry[key] = time.monotonic() + 60
            while len(self._lyrics_retry) > 128:
                self._lyrics_retry.popitem(last=False)

    def _get_current_karaoke_line(self, title, artist, duration, pos):
        key = lyrics_key(title, artist, duration)
        self._collect_lyrics()
        if key in self._lyrics_cache:
            self._lyrics_cache.move_to_end(key)
            return get_active_lrc_line(self._lyrics_cache[key][0], pos)
        self._async_fetch_lrclib(title, artist, duration)
        return ""

    def apply_theme(self, theme_key):
        self.current_theme_key = theme_key
        self.current_theme = self._resolve_theme(theme_key)
        self.cfg['theme'] = theme_key
        save_config(self.cfg)

        # 1. Update card stylesheet and ambient glow
        self._update_ambient_glow(getattr(self, '_current_dominant_color', None))

        # 2. Update lyrics window stylesheet (only if already created)
        lw = self.__dict__.get('_lyrics_win')
        if lw is not None:
            lw.apply_theme(self.current_theme)

        # 3. Regenerate vector icons
        txt_c = self.current_theme.get('text', '#c0caf5')
        play_txt_c = self.current_theme.get('play_text', '#0c0d14')
        self.icon_prev = make_media_icon('prev', txt_c, '#ffffff')
        self.icon_next = make_media_icon('next', txt_c, '#ffffff')
        self.icon_play = make_media_icon('play', play_txt_c, play_txt_c)
        self.icon_pause = make_media_icon('pause', play_txt_c, play_txt_c)

        # 4. Apply icons to buttons
        for p_attr, n_attr in (
            ('prev_btn', 'next_btn'),
            ('cube_prev_btn', 'cube_next_btn'),
            ('card_prev_btn', 'card_next_btn'),
            ('strip_prev_btn', 'strip_next_btn'),
        ):
            if hasattr(self, p_attr):
                getattr(self, p_attr).setIcon(self.icon_prev)
            if hasattr(self, n_attr):
                getattr(self, n_attr).setIcon(self.icon_next)
        self._last_rendered_paused = object()
        if hasattr(self, 'custom_page'):
            self.custom_page.rebuild_widgets()
        sp = getattr(self, '_speed_popup', None)
        if sp is not None:
            sp.close(); sp.deleteLater(); self._speed_popup = None
        mx = getattr(self, '_audio_mixer_win', None)
        if mx is not None: mx.apply_theme()
        hp = getattr(self, '_shortcuts_popup', None)
        if hp is not None: hp.refresh()

        # 5. Refresh play/pause icon and HTML track info
        self._sync_state()

    def preview_theme_dict(self, theme_dict):
        self.current_theme = dict(theme_dict)
        if hasattr(self, 'card'):
            self._refresh_card_style(force=True)
        txt_c = theme_dict.get('text', '#c0caf5')
        play_txt_c = theme_dict.get('play_text', '#0c0d14')
        self.icon_prev = make_media_icon('prev', txt_c, '#ffffff')
        self.icon_next = make_media_icon('next', txt_c, '#ffffff')
        self.icon_play = make_media_icon('play', play_txt_c, play_txt_c)
        self.icon_pause = make_media_icon('pause', play_txt_c, play_txt_c)
        for p_attr, n_attr in (
            ('prev_btn', 'next_btn'),
            ('cube_prev_btn', 'cube_next_btn'),
            ('card_prev_btn', 'card_next_btn'),
            ('strip_prev_btn', 'strip_next_btn'),
        ):
            if hasattr(self, p_attr):
                getattr(self, p_attr).setIcon(self.icon_prev)
            if hasattr(self, n_attr):
                getattr(self, n_attr).setIcon(self.icon_next)
        self._last_rendered_paused = object()
        if hasattr(self, 'custom_page'): self.custom_page.rebuild_widgets()
        mx = getattr(self, '_audio_mixer_win', None)
        if mx is not None: mx.apply_theme()
        hp = getattr(self, '_shortcuts_popup', None)
        if hp is not None: hp.refresh()
        self._sync_state()

    def save_custom_theme(self, theme_dict):
        save_custom_theme_file(theme_dict)
        self.apply_theme('custom')

    def _open_custom_theme_file(self):
        if not os.path.exists(CUSTOM_THEME_PATH): save_custom_theme_file(DEFAULT_CUSTOM_THEME)
        try: os.startfile(CUSTOM_THEME_PATH)
        except Exception: subprocess.Popen(['notepad.exe', CUSTOM_THEME_PATH])

    # ── Native Windows Border Resizing & Window Dragging ─────────────────────

    def paintEvent(self, event):
        # Alpha-zero layered pixels can pass pointer events to the window underneath.
        # Keep only the independent resize gutter barely nonzero, even with no visible border.
        super().paintEvent(event)
        if getattr(self, 'lock_size', False): return
        painter = QPainter(self)
        paint_resize_overlay(self, painter)
        painter.end()

    def _begin_live_resize(self):
        if self._live_resize:return
        self._live_resize = True
        effect=getattr(self,'glow_effect',None)
        self._resize_glow_was_enabled=bool(effect and effect.isEnabled())
        if self._resize_glow_was_enabled:effect.setEnabled(False)
        if hasattr(self,'_persist_timer'):self._persist_timer.stop()

    def _flush_live_resize(self):
        if self._live_resize and self._live_resize_dirty:
            self._live_resize_dirty=False
            self._apply_window_geometry()
            if hasattr(self,'_taskbar_widget_active') and hasattr(self,'width'):
                w,h=self.width(),self.height()
                badge=f'{w} px' if self._taskbar_widget_active() else f'{w} × {h} · {self.ui(layout_mode_name(w,h))}'
                gp=self.mapToGlobal(QPoint(w//2,-26))
                if gp.y()<0: gp=self.mapToGlobal(QPoint(w//2,h+4))
                QToolTip.showText(gp,badge,self,QRect(),1200)

    def _finish_live_resize(self):
        if not self._live_resize:return
        self._live_resize_timer.stop()
        self._live_resize=False
        self._live_resize_dirty=False
        if hasattr(self,'_taskbar_widget_active'):
            QToolTip.hideText()
            if self._taskbar_widget_active() and self.cfg.get('taskbar_widget_backend','owned')!='appbar':
                new_w=max(64,min(1600,self.width())); side=self.cfg.get('taskbar_widget_side','left')
                if self.width()!=new_w:
                    nx=self.x()+(self.width()-new_w) if side=='right' else self.x()
                    self.setGeometry(nx,self.y(),new_w,self.height())
                self.cfg['taskbar_widget_width']=new_w; self.cfg['taskbar_widget_width_mode']='fixed'
                avail=getattr(self,'_widget_avail_slot',None)
                self.cfg['taskbar_widget_offset_x']=compute_taskbar_offset_x(self.x(),new_w,avail,side) if avail else 0
                meta=self._widget_last_slot[0] if getattr(self,'_widget_last_slot',None) else None
                if meta is not None:
                    self._widget_last_slot=(meta[:4]+(new_w,),self._rect_tuple(self.geometry()))
                    self._widget_grace_until=time.monotonic()+4.5
                self._widget_policy.reset(); self._widget_epoch+=1; self._widget_next_scan=0.
                save_config(self.cfg); self._show_toast(f'{new_w} px')
        self._apply_window_geometry()
        if hasattr(self, '_set_hover_resize'): self._set_hover_resize(None)
        effect=getattr(self,'glow_effect',None)
        if effect and self._resize_glow_was_enabled:effect.setEnabled(True)
        QTimer.singleShot(0,self._sync_state)

    def _set_hover_resize(self, edge):
        sync_hover_resize_edge(self, edge)

    def nativeEvent(self, eventType, message):
        """Native Windows border hit-testing; defer expensive live resize work."""
        if eventType == b"windows_generic_MSG":
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message in (0x02A2, 0x02A3): # WM_NCMOUSELEAVE / WM_MOUSELEAVE
                    if hasattr(self, '_set_hover_resize'): self._set_hover_resize(None)
                if msg.message == 0x0232: # WM_EXITSIZEMOVE
                    self._finish_live_resize()
                if msg.message == 0x0214: # WM_SIZING (not ordinary window movement)
                    self._begin_live_resize()
                    if self._taskbar_widget_active() and self.cfg.get('taskbar_widget_backend','owned')!='appbar' and getattr(self,'_widget_last_slot',None):
                        rc=ctypes.wintypes.RECT.from_address(int(msg.lParam))
                        meta,last_slot=self._widget_last_slot; bar,sbox,dpr=meta[0],meta[1],meta[2]
                        avail=getattr(self,'_widget_avail_slot',None); avail_w=getattr(self,'_widget_max_avail_w',None)
                        max_slot=bar.rect[2] if (not self.cfg.get('taskbar_widget_auto_uia',True) or not avail_w) else int(round(max(avail_w,last_slot[2],self.width())*dpr))
                        sbounds=((int(round((avail[0]-sbox[0])*dpr))+bar.monitor[0],int(round((avail[0]+avail[2]-sbox[0])*dpr))+bar.monitor[0]) if (avail and int(self.cfg.get('taskbar_widget_offset_x',0) or 0)>0) else None)
                        orig_lr=(int(round((self.x()-sbox[0])*dpr))+bar.monitor[0],int(round((self.x()+self.width()-sbox[0])*dpr))+bar.monitor[0])
                        nl,nt,nr,nb=clamp_taskbar_sizing_rect((rc.left,rc.top,rc.right,rc.bottom),self.cfg.get('taskbar_widget_side','left'),bar.rect,max_slot,int(round(64*dpr)),int(round(1600*dpr)),slot_bounds_phys=sbounds,orig_lr=orig_lr)
                        rc.left,rc.top,rc.right,rc.bottom=nl,nt,nr,nb
                        return True,1
                if msg.message == 0x0024: # WM_GETMINMAXINFO — explicit tiny native tracking floor
                    class MinMaxInfo(ctypes.Structure):
                        _fields_=[(name,wintypes.POINT) for name in ('reserved','maxSize','maxPosition','minTrack','maxTrack')]
                    info=MinMaxInfo.from_address(int(msg.lParam))
                    dpr=max(1.,self.devicePixelRatioF())
                    info.minTrack.x=math.ceil(self.minimumWidth()*dpr)
                    info.minTrack.y=math.ceil(self.minimumHeight()*dpr)
                    return True,0
                if msg.message == 0x0084: # WM_NCHITTEST
                    if getattr(self, 'lock_size', False):
                        if hasattr(self, '_set_hover_resize'): self._set_hover_resize(None)
                        return True, 1
                    x = ctypes.c_short(msg.lParam & 0xFFFF).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                    w, h = self.width(), self.height()
                    rect = ctypes.wintypes.RECT()
                    if ctypes.windll.user32.GetWindowRect(wintypes.HWND(getattr(msg,"hWnd",getattr(msg,"hwnd",None))), ctypes.byref(rect)):
                        lx = (x-rect.left)*w/max(1,rect.right-rect.left)
                        ly = (y-rect.top)*h/max(1,rect.bottom-rect.top)
                    else:
                        p = self.mapFromGlobal(QPoint(x,y)); lx,ly = p.x(),p.y()
                    tb_side=(None if self.cfg.get('taskbar_widget_backend','owned')=='appbar' else self.cfg.get('taskbar_widget_side','left')) if self._taskbar_widget_active() else None
                    if self._taskbar_widget_active() and tb_side is None:
                        if hasattr(self, '_set_hover_resize'): self._set_hover_resize(None)
                        return True, 1
                    code, edge = nchittest_edge(lx, ly, w, h, taskbar_side=tb_side, allow_both_x=bool(tb_side and int(self.cfg.get('taskbar_widget_offset_x',0) or 0)>0))
                    self._set_hover_resize(edge)
                    if code != 1 or tb_side is not None: return True, code
            except Exception:
                pass
        return False, 0

    # ── Playback Speed Control ────────────────────────────────────────────────

    def get_playback_speed(self) -> float:
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap = self.remote_mgr.last_snapshot
            if snap and snap.playback_rate is not None:
                return float(snap.playback_rate)
            return 1.0
        if self._command_source() == 'smtc':
            rate=self.smtc.get_state().get('playback_rate')
            return float(rate) if finite(rate) and rate>0 else 1.0
        if self._command_source() == 'feishin':
            sp = self._mpv_poller.current().get('speed')
            if sp is not None:
                try:
                    return float(sp)
                except (ValueError, TypeError):
                    pass
        return float(self.cfg.get('playback_speed', 1.0))

    def set_playback_speed(self, speed: float):
        if not finite(speed):return
        speed=round(max(.25,min(3.,float(speed))),2)
        if hasattr(self,'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if not snap or snap.connection_state!=ConnectionState.READY or snap.is_stale or Capability.SPEED not in snap.capabilities:
                return
            self.remote_mgr.dispatch(Command(target_id=snap.target_id,action='set_speed',
                args={'speed':speed},generation=snap.generation,session_id=snap.session_id))
            return
        if self._command_source()=='smtc':
            if not self.smtc.change_playback_rate(speed):return
        elif not self._submit_local('speed',speed):return
        self.cfg['playback_speed']=speed
        save_config(self.cfg)
        # HUD labels are updated from actual playback readback.
        self._show_toast(f"⚡ Скорость запрошена: {speed:.2f}x")

    def supports_pitch_correction(self) -> bool:
        return bool((not getattr(self,'remote_mgr',None) or not self.remote_mgr.is_remote_active) and self._command_source()=='feishin' and self._local_target_key())
    def get_pitch_correction(self) -> bool:
        v=self._mpv_poller.current().get('audio-pitch-correction'); return True if v is None else bool(v)
    def set_pitch_correction(self, enabled: bool):
        if not self._submit_local('pitch_correction', bool(enabled)): return
        self._show_toast('🎵 Сохранять тон (Pitch): Вкл' if enabled else '🎵 Без коррекции тона (Vinyl)')

    def _open_speed_popup(self):
        if not hasattr(self, '_speed_popup') or self._speed_popup is None:
            self._speed_popup = SpeedPopupWidget(self)
        if self._speed_popup.isVisible():
            self._speed_popup.hide()
            return
        self._speed_popup.popup_near(self.sender(), self)

    # ── Universal Mouse Gestures & Event Filter ──────────────────────────────

    def _install_gesture_filters(self, root_widget):
        if not root_widget:
            return
        root_widget.installEventFilter(self)
        for child in root_widget.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.Type.MouseButtonDblClick and event.button()==Qt.MouseButton.LeftButton:
            if isinstance(obj,(QPushButton,QSlider)):
                return False
            if event.modifiers() != Qt.KeyboardModifier.NoModifier or getattr(self, '_custom_editor_step', 0) == 2:
                return True
            if obj in (getattr(self,'cover_lbl',None), getattr(self,'card_cover_lbl',None)):
                return True
            self.mouseDoubleClickEvent(event); return True
        if etype == QEvent.Type.MouseButtonPress:
            btn = event.button(); mods = event.modifiers(); has_ctrl = mods == Qt.KeyboardModifier.ControlModifier
            if btn in (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton) and __import__('hud_actions').handle_xbutton_press(self, btn):
                self._gesture_button = btn; return True
            if btn == Qt.MouseButton.RightButton and not has_ctrl:
                self._suppress_next_context_menu = False
                if mods == Qt.KeyboardModifier.ShiftModifier:
                    return False
                if __import__('hud_actions').should_right_click_next(self, mods) and (not hasattr(obj, 'contextMenuPolicy') or obj.contextMenuPolicy() != Qt.ContextMenuPolicy.CustomContextMenu):
                    self._suppress_next_context_menu = True; self._gesture_button = btn; self._on_next_clicked(); return True

            # 1. Ctrl + Left Click ➔ Previous Track
            if btn == Qt.MouseButton.LeftButton and has_ctrl and self.cfg.get('ctrl_mouse_nav', True):
                self._on_prev_clicked()
                self._gesture_button = btn
                return True

            # 2. Ctrl + Right Click ➔ Next Track (suppress context menu!)
            if btn == Qt.MouseButton.RightButton and has_ctrl and self.cfg.get('ctrl_mouse_nav', True):
                self._suppress_next_context_menu = True
                self._on_next_clicked()
                self._gesture_button = btn
                return True

            # 3. Ctrl + Middle Click ➔ Mute / Unmute
            if btn == Qt.MouseButton.MiddleButton and has_ctrl and self.cfg.get('ctrl_middle_mute', True):
                self._gesture_button = btn
                self._toggle_mute()
                return True

            # 4. Middle Mouse Dragging (respects lock_position)
            if btn == Qt.MouseButton.MiddleButton and mods == Qt.KeyboardModifier.NoModifier and (self.cfg.get('middle_drag_move',True) or __import__('hud_actions').resolve_middle_click_action(self.cfg) != 'off'):
                self._middle_drag_pos = event.globalPosition().toPoint() - self.pos()
                self._middle_press_origin = event.globalPosition().toPoint()
                self._is_middle_dragging = False
                return True

            if mods != Qt.KeyboardModifier.NoModifier and btn in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton,Qt.MouseButton.MiddleButton):
                self._gesture_button=btn
                if btn==Qt.MouseButton.RightButton:self._suppress_next_context_menu=True
                return True
            if btn==Qt.MouseButton.MiddleButton:
                self._gesture_button=btn;return True

        elif etype == QEvent.Type.MouseMove:
            if hasattr(self, '_middle_drag_pos') and self._middle_drag_pos is not None and (event.buttons() & Qt.MouseButton.MiddleButton) :
                origin = getattr(self, '_middle_press_origin', event.globalPosition().toPoint())
                dist = (event.globalPosition().toPoint() - origin).manhattanLength()
                if dist >= QApplication.startDragDistance():
                    self._is_middle_dragging = True
                if self._is_middle_dragging and self.cfg.get('middle_drag_move',True) and not getattr(self,"lock_position",False):
                    if handle_taskbar_middle_drag(self, event.globalPosition().toPoint().x(), save_config): return True
                    new_pos = event.globalPosition().toPoint() - self._middle_drag_pos
                    if getattr(self, '_docked_side', None): self._clear_dock()
                    new_pos = self._snap_drag_position(new_pos, event.globalPosition().toPoint())
                    self.move(new_pos)
                    return True

        elif etype == QEvent.Type.MouseButtonRelease:
            if event.button() == getattr(self, '_gesture_button', None):
                self._gesture_button = None
                return True
            if event.button() == Qt.MouseButton.MiddleButton and getattr(self, '_middle_drag_pos', None) is not None:
                if getattr(self, '_is_middle_dragging', False):
                    self._is_middle_dragging = False
                    self._middle_drag_pos = None
                    if finish_taskbar_middle_drag(self, save_config, time.monotonic()): return True
                    if not self.lock_position and self.cfg.get('middle_drag_move',True): self._check_edge_dock(event.globalPosition().toPoint())
                    self._persist_geometry()
                    return True
                else:
                    self._middle_drag_pos = None
                    # Short middle click without dragging and without Ctrl -> cycle audio source!
                    if event.modifiers()==Qt.KeyboardModifier.NoModifier: __import__('hud_actions').run_middle_click_action(self)
                    return True

        elif etype == QEvent.Type.Wheel:
            self.wheelEvent(event)
            return True

        elif etype == QEvent.Type.ContextMenu:
            if getattr(self, '_suppress_next_context_menu', False) or (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self._suppress_next_context_menu = False
                return True

        return super().eventFilter(obj, event)

    def mousePressEvent(self, e):
        if getattr(self, '_custom_editor_step', 0) == 2: e.accept(); return
        mods = e.modifiers()
        has_ctrl = mods == Qt.KeyboardModifier.ControlModifier

        if e.button() == Qt.MouseButton.LeftButton:
            if has_ctrl and self.cfg.get('ctrl_mouse_nav', True):
                self._on_prev_clicked()
                e.accept()
                return
            if __import__('hud_actions').handle_left_press(self, e): return
        elif e.button() == Qt.MouseButton.RightButton:
            self._suppress_next_context_menu = False
            if has_ctrl and self.cfg.get('ctrl_mouse_nav', True):
                self._suppress_next_context_menu = True; self._on_next_clicked(); e.accept(); return
            if __import__('hud_actions').should_right_click_next(self, mods):
                self._suppress_next_context_menu = True; self._on_next_clicked(); e.accept(); return
        elif e.button() == Qt.MouseButton.MiddleButton:
            if has_ctrl and self.cfg.get('ctrl_middle_mute', True):
                self._toggle_mute(); e.accept(); return
            if self.cfg.get('middle_drag_move', True) and not self._taskbar_widget_active():
                self._middle_drag_pos = e.globalPosition().toPoint() - self.pos()
                self._middle_press_origin = e.globalPosition().toPoint(); self._is_middle_dragging = False; e.accept(); return
            elif not self.cfg.get('middle_drag_move', True):
                __import__('hud_actions').run_middle_click_action(self)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if getattr(self, '_custom_editor_step', 0) == 2: e.accept(); return
        if __import__('hud_actions').handle_left_move(self, e): pass
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if __import__('hud_actions').handle_left_release(self, e): return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            __import__('hud_actions').handle_left_double_click(self, e); return
        super().mouseDoubleClickEvent(e)


    def _on_strip_seek_released(self):
        self._finish_seek_drag(self.strip_seek_slider)



    def resizeEvent(self, e):
        if not self.isMinimized():
            if getattr(self,'_docked_side',None): self._clear_dock(reveal=True)
            if getattr(self,'_live_resize',False):
                self._live_resize_dirty=True
                if not self._live_resize_timer.isActive():self._live_resize_timer.start(33)
            else:self._apply_window_geometry()
        super().resizeEvent(e)

    def _apply_window_geometry(self):
        if not hasattr(self,"stack"):return
        w, h = self.width(), self.height()
        if (getattr(self,'_custom_editor_step',0) or self.cfg.get('custom_layout_enabled',False)) and __import__('hud_custom_layout').handle_custom_resize(self,w,h):return
        mode = layout_mode(w,h)
        remember = not self._taskbar_widget_active()

        # 1. Rich Tall Card Mode (h >= 240 and w >= 180 and ratio < 1.15)
        if mode == 2:
            self._is_cube = False
            self.stack.setCurrentIndex(2)
            self._update_card_responsive_layout(w, h)
            if remember:self.cfg['wide_w'] = w
            if remember:self.cfg['wide_h'] = h

        # 2. TitleBar Strip Mode (When window is sleek/short: h < 75 and ratio >= 1.35)
        elif mode == 3:
            self._is_cube = False
            self.stack.setCurrentIndex(3)
            self._update_strip_responsive_layout(w, h)
            if remember:self.cfg['strip_w'] = w
            if remember:self.cfg['strip_h'] = h

        # 3. Standard Wide Player Mode (h >= 75 and ratio >= 1.35)
        elif mode == 0:
            self._is_cube = False
            self.stack.setCurrentIndex(0)
            self._update_responsive_layout(w, h)
            if remember:self.cfg['wide_w'] = w
            if remember:self.cfg['wide_h'] = h

        # 4. Cube / Square Mode (Roughly square or compact)
        else:
            self._is_cube = True
            self.stack.setCurrentIndex(1)
            self._update_cube_responsive_layout(w, h)
            if remember:self.cfg['cube_w'] = w
            if remember:self.cfg['cube_h'] = h
            if remember:self.cfg['cube_size'] = min(w, h)

        # Debounced geometry persistence: zero I/O stutter during live window dragging!
        if not hasattr(self, '_persist_timer'):
            self._persist_timer = QTimer(self)
            self._persist_timer.setSingleShot(True)
            self._persist_timer.timeout.connect(self._persist_geometry)
        if not getattr(self,'_live_resize',False):
            self._persist_timer.start(350)
            self._refresh_card_style(w, h)


    def enterEvent(self, e):
        if getattr(self, '_docked_side', None):
            self._slide_out_dock()
        super().enterEvent(e)

    def leaveEvent(self, e):
        if hasattr(self, '_set_hover_resize'): self._set_hover_resize(None)
        if getattr(self, '_docked_side', None) and self.cfg.get('edge_dock_enabled', False):
            self._dock_hide_timer.start(1500)
        if getattr(self, '_is_cube', False) and hasattr(self, 'cube_exp_btn'):
            self.cube_exp_btn.hide()
            self.cube_cls_btn.hide()
        super().leaveEvent(e)

    def _on_cube_page_resize(self, e):
        QWidget.resizeEvent(self.cube_page, e)
        if hasattr(self,'cube_exp_btn'):
            self.cube_exp_btn.hide(); self.cube_cls_btn.hide()


    def _set_preset_size(self,w,h,is_cube=None,mode=None,show_toast=True):
        was_tb=self._taskbar_widget_active()
        if was_tb:self._deactivate_taskbar_widget()
        self._ensure_visible_if_hidden()
        if self.cfg.get('custom_layout_enabled', False):
            self.cfg['custom_layout_enabled'] = False
        # Same mode-selection path as free resize; prevents stale layout after forced preset.
        self.resize(max(38,int(w)),max(30,int(h)))
        if hasattr(self,'stack'):
            self._apply_window_geometry()
        if show_toast: self._show_toast(f'{self.ui("Свободный режим")} · {self.width()} × {self.height()}' if was_tb else f'{self.width()} × {self.height()}')
        self._persist_geometry()


    def wheelEvent(self, e):
        delta=e.angleDelta().y() or e.angleDelta().x(); pixels=e.pixelDelta().y() or e.pixelDelta().x()
        modifiers=e.modifiers()
        action=wheel_action(delta or pixels, bool(modifiers & Qt.KeyboardModifier.ControlModifier),
                            bool(modifiers & Qt.KeyboardModifier.AltModifier), bool(modifiers & Qt.KeyboardModifier.ShiftModifier),
                            self.cfg.get('ctrl_alt_wheel_source',True), getattr(self,'wheel_volume',True))
        if action=='seek' and not self.cfg.get('shift_wheel_seek',True):action=None
        if action=='opacity' and not self.cfg.get('ctrl_wheel_opacity',True):action=None
        ticks=self._wheel_steps.feed(action,delta,pixels)
        if ticks:
            sign=1 if ticks>0 else -1
            if action=='source':
                for _ in range(abs(ticks)):self._cycle_active_source(sign)
            elif action=='opacity':
                self._step_opacity(max(1,min(10,int(self.cfg.get('wheel_opacity_step',5))))/100*ticks)
                self._show_temp_cube_status(f'Непрозрачность: {round(self.opacity*100)}%')
            elif action=='volume':
                step = max(1, min(10, int(self.cfg.get('wheel_volume_step', 5))))
                self._step_volume(max(-100,min(100,step*ticks)))
            elif action=='seek':
                step = max(1, min(60, int(self.cfg.get('wheel_seek_step', 5))))
                self._step_seek(step*ticks*(1 if self.cfg.get('invert_wheel_seek', False) else -1))
        e.accept()

    def _show_toast(self,text,duration_ms=None):
        self._show_temp_cube_status(text,duration_ms)

    def _show_temp_cube_status(self,text,duration_ms=None):
        self._temp_status=str(text)
        self._feedback_tooltip_key=None
        self._status_timer.start(status_ms(self.cfg,duration_ms))
        self._render_feedback()

    def _render_feedback(self):
        text=getattr(self,'_temp_status',None)
        if not text or not hasattr(self,'stack'): return
        text=self.ui(text)
        idx=self.stack.currentIndex()
        if idx == 1 and self.cube_meta_lbl.isVisible():
            label=self.cube_meta_lbl
            pct=re.search(r'(\d{1,3})%$',text)
            if pct:
                text=('Непр. ' if 'Непрозрачность' in text else '')+pct.group(1)+'%'
                if self.width()<100:text=pct.group(1)+'%'
            value=text
            if label.text()!=value: label.setText(value)
        elif getattr(self,"_feedback_tooltip_key",None)!=(idx,text):
            self._feedback_tooltip_key=(idx,text)
            QToolTip.showText(self.mapToGlobal(QPoint(self.width()//2,self.height()//2)),text,self,QRect(),max(1,self._status_timer.remainingTime()))

    def _clear_temp_cube_status(self):
        self._temp_status=None
        if not any(getattr(getattr(self,n,None),'_hover_tip_active',False) for n in ('seek_slider','card_seek_slider','cube_seek_slider','strip_seek_slider')): QToolTip.hideText()
        self._sync_state()

    # State Persistence

    def _persist_geometry(self):
        if self.isMinimized() or (self.x(),self.y()) == (-32000,-32000):
            return
        if self._taskbar_widget_active():
            # Persist changes such as opacity and selected side, but the
            # floating geometry remains the previous user-controlled one.
            self.cfg['opacity']=self.opacity
            self.cfg['always_on_top']=self.pinned
            self.cfg['window_layer_mode']=self.window_layer_mode
            save_config(self.cfg)
            return
        x,y = self.x(),self.y()
        if getattr(self,'_docked_side',None):
            screen = self._dock_screen()
            if screen is not None:
                x,y = dock_position((x,y,self.width(),self.height()), self._workarea(screen), self._docked_side, False)
        self.cfg['x'] = x
        self.cfg['y'] = y
        self.cfg['w'] = self.width()
        self.cfg['h'] = self.height()
        self.cfg['is_cube'] = self._is_cube
        self.cfg['opacity'] = self.opacity
        self.cfg['always_on_top'] = self.pinned
        self.cfg['window_layer_mode'] = self.window_layer_mode
        save_config(self.cfg)

    # ── UI Construction ───────────────────────────────────────────────────────


    # ── Button & Playback Actions ─────────────────────────────────────────────

    def _toggle_cube_mode(self):
        if self._taskbar_widget_active():self._deactivate_taskbar_widget()
        self._ensure_visible_if_hidden()
        if self.cfg.get('custom_layout_enabled', False):
            self.cfg['custom_layout_enabled'] = False
        if self._is_cube or self.stack.currentIndex() in [1, 3]:
            # Switch to Wide
            self._is_cube = False
            self.stack.setCurrentIndex(0)
            target_w = max(260, self.cfg.get('wide_w', 340))
            target_h = max(85, self.cfg.get('wide_h', 95))
            self.resize(target_w, target_h)
            self._update_responsive_layout(target_w, target_h)
            self._show_toast(f"▭ Плеер ({target_w}×{target_h})")
        else:
            # Switch to Cube
            self._is_cube = True
            self.stack.setCurrentIndex(1)
            target_w = self.cfg.get('cube_w', self.cfg.get('cube_size', 86))
            target_h = self.cfg.get('cube_h', self.cfg.get('cube_size', 86))
            self.resize(target_w, target_h)
            self._update_cube_responsive_layout(target_w, target_h)
            self._show_toast(f"◻ Кубик ({target_w}×{target_h})")
        self._persist_geometry()

    def _toggle_play_pause(self):
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'): __import__('hud_actions').dispatch_plugin_command(self, 'play_pause'); return
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if not snap or snap.connection_state!=ConnectionState.READY or snap.is_stale:return
            action='play_pause' if Capability.PLAY_PAUSE in snap.capabilities else ('pause' if snap.playback_state==PlaybackState.PLAYING else 'play')
            if (action=='play' and Capability.PLAY not in snap.capabilities) or (action=='pause' and Capability.PAUSE not in snap.capabilities):return
            self.remote_mgr.router.route_command(action,{},lambda:None,self.remote_mgr.dispatch)
            return
        if self._command_source() == 'smtc':
            st=self.smtc.get_state()
            if not st.get('has_session') or st.get('can_pause' if st.get('is_playing') else 'can_play') is False:return
            if self.media_source == 'auto':
                app=self.smtc.get_state().get('app_id')
                self._auto_hold_app=app
                # Pin the existing session without clearing the current object before dispatch.
                with self.smtc._lock:
                    if app and sum(x.get('app_id')==app for x in self.smtc.available_sessions)==1:
                        self.smtc.selected_app_id=app
            if self.smtc.toggle_play_pause() is False:self._show_temp_cube_status("Источник недоступен / очередь занята")
        else:
            self._submit_local('toggle')

    def _on_next_clicked(self):
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'): __import__('hud_actions').dispatch_plugin_command(self, 'next'); return
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if snap and snap.connection_state==ConnectionState.READY and not snap.is_stale and Capability.NEXT in snap.capabilities:
                self.remote_mgr.router.route_next(local_fn=lambda: None, remote_fn=self.remote_mgr.dispatch)
            return
        if self._command_source() == 'smtc':
            if self.smtc.get_state().get('can_next') is False:
                self._show_temp_cube_status('Следующее медиа недоступно — выберите точную вкладку YouTube'); return
            if self.smtc.next_track() is False:self._show_temp_cube_status("Источник недоступен / очередь занята")
        else:
            if not self._dispatch_feishin_transport('next'): self._show_temp_cube_status('Feishin: точная сессия недоступна')

    def _on_prev_clicked(self):
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'): __import__('hud_actions').dispatch_plugin_command(self, 'prev'); return
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if snap and snap.connection_state==ConnectionState.READY and not snap.is_stale and Capability.PREV in snap.capabilities:
                self.remote_mgr.router.route_prev(local_fn=lambda: None, remote_fn=self.remote_mgr.dispatch)
            return
        if self._command_source() == 'smtc':
            if self.smtc.get_state().get('can_prev') is False:
                self._show_temp_cube_status('Предыдущее медиа недоступно — выберите точную вкладку YouTube'); return
            if self.smtc.prev_track() is False:self._show_temp_cube_status("Источник недоступен / очередь занята")
        else:
            if not self._dispatch_feishin_transport('prev'): self._show_temp_cube_status('Feishin: точная сессия недоступна')

    def _dispatch_feishin_transport(self, action):
        target=self._local_target_key()
        if action not in ('next','prev') or not target or target[0]!='mpv':
            return False
        lock=self._remote_bot_nav_lock
        epoch=self._local_nav_epoch
        def execute(alive, pinned, direction):
            def valid():
                return (alive() and self._local_nav_epoch==epoch
                        and not self.remote_mgr.is_remote_active and self._command_source()=='feishin')
            if not valid() or not lock.acquire(timeout=.25):return 'rejected',None
            try:
                if not valid():return 'rejected',None
                return local_navigation(valid,self.mpv.for_stamp(pinned[3]),pinned[1:3],direction,self.smtc.feishin_transport,remote=(lambda a,v,p,md,mt:__import__('feishin_remote').feishin_remote_navigation(v,p,int(self.cfg.get('feishin_remote_port',4333) or 4333),a,md,mt)) if getattr(self,'cfg',None) else None)
            finally:
                lock.release()
        return self._local_nav_job.submit(epoch,target,action,execute)

    def _consume_navigation_result(self):
        for epoch,outcome in self._local_nav_job.take():
            if epoch!=self._local_nav_epoch:continue
            status=outcome[0] if outcome else 'unconfirmed'
            self._show_temp_cube_status('Трек переключён' if status=='acknowledged' else
                                       'В начало трека' if status=='restarted' else
                                       'Переход недоступен / не подтверждён')

    def _set_media_source(self, mode):
        self._invalidate_local_commands()
        self._auto_hold_app=None
        self._last_mpv_play=None
        self.cfg['active_plugin_source'] = ''
        self.media_source = mode; self.cfg['media_source'] = mode
        if mode in ('feishin','auto'):
            self.smtc.clear_selected_session()
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            self._select_local_target()
        self._persist_geometry()
        label = "⚡ Авто" if mode == 'auto' else ("🎵 Feishin" if mode == 'feishin' else "🌐 SMTC")
        if self._is_cube:
            self._show_temp_cube_status(f"🎧 {label}")
        if hasattr(self, 'tray_icon') and self.tray_icon:
            self.tray_menu = self._build_tray_menu()
            self.tray_icon.setContextMenu(self.tray_menu)
        self._sync_state()

    def _live_browser_source(self):
        mgr=getattr(self,'remote_mgr',None)
        mailbox=browser_bridge.get_mailbox()
        return bool(mgr and mgr.browser_enabled and mailbox and mailbox.snapshot() and mgr.registry.get(browser_bridge.TARGET))

    def _cycle_active_source(self, direction=1):
        """Cycle local players and an explicitly paired browser tab in both directions.
        Never connect to arbitrary discovered Cast/DLNA devices by scrolling.
        """
        sessions=self.smtc.get_available_sessions() if getattr(self,'smtc',None) else []
        ids=[x.get('app_id') for x in sessions if x.get('app_id')]
        # SMTC cannot disambiguate two sessions with identical app ids; choose neither.
        binding=self._mpv_poller.current().get('_feishin_smtc_binding')
        local={x['app_id']:x for x in sessions if x.get('app_id') and ids.count(x['app_id'])==1
               and not matches_app(x['app_id'],binding)}
        mpv=self._mpv_poller.current()
        candidates=([('feishin','feishin')] if mpv.get('_pipe_path') and mpv.get('path') and mpv.get('_pipe_server_stamp') else [])+[('smtc',aid) for aid in sorted(local,key=str.casefold)]
        if self._live_browser_source(): candidates.append(('browser',browser_bridge.TARGET))
        mgr=getattr(self,'remote_mgr',None)
        if mgr and mgr.is_remote_active:
            dev=mgr.active_device
            current=('browser',browser_bridge.TARGET) if dev and dev.stable_id==browser_bridge.TARGET else None
        elif self.media_source=='smtc' or (self.media_source=='auto' and getattr(self,'_active_source','feishin')=='smtc'):
            current=('smtc',self.smtc.selected_app_id or self.smtc.get_state().get('app_id'))
        else: current=('feishin','feishin')
        target=next_source(candidates,current,direction)
        if not target or target==current:
            self._show_temp_cube_status('🎧 1 источник' if target else 'Источник недоступен');return
        kind,aid=target
        if kind=='browser':
            self._select_remote_target(aid);label='Browser (вкладка)'
        elif kind=='smtc':
            self._select_smtc_app(aid);label=local[aid].get('app_name','Медиа')
        else:
            self.smtc.clear_selected_session();self._set_media_source('feishin');label='Feishin'
        self._show_temp_cube_status('🎧 '+label)

    def _show_sessions_menu(self, global_pos=None): __import__('hud_actions').show_sessions_menu(self, global_pos)

    def _select_smtc_app(self, app_id):
        self._invalidate_local_commands()
        self._auto_hold_app=None
        self._last_mpv_play=None
        self.media_source = 'smtc'
        self.cfg['media_source'] = 'smtc'
        self.smtc.select_session(app_id)
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            self._select_local_target()
        self._persist_geometry()
        self._sync_state()

    def _reset_to_auto_source(self):
        self.smtc.clear_selected_session()
        self._set_media_source('auto')

    def _cycle_repeat(self):
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap = self.remote_mgr.last_snapshot
            if not snap or snap.connection_state != ConnectionState.READY or snap.is_stale or Capability.REPEAT not in snap.capabilities or snap.repeat_mode is None:
                self._show_toast('🔁 Повтор не поддерживается источником')
                return
            dev = self.remote_mgr.active_device
            if dev and dev.protocol in ('vlc', 'mpv', 'foobar'):
                next_mode = {'off': 'track', 'track': 'playlist', 'playlist': 'off'}.get(snap.repeat_mode, 'off')
                cmd_args = {"enabled": next_mode != 'off', "mode": next_mode}
            else:
                cmd_args = {"enabled": (snap.repeat_mode != 'track')}
            self.remote_mgr.dispatch(Command(
                target_id=snap.target_id,
                action="set_repeat",
                args=cmd_args,
                generation=snap.generation,
                session_id=snap.session_id,
            ))
            return
        if self._command_source() == 'smtc':
            st=self.smtc.get_state()
            mode={'off':'track','track':'playlist','playlist':'off'}.get(st.get('repeat_mode'))
            if not mode or not self.smtc.change_repeat_mode(mode):
                self._show_toast('🔁 Повтор не поддерживается источником')
            return
        mode={'off':'track','track':'playlist','playlist':'off'}.get(self._repeat_mode,'off')
        self._submit_local('repeat',mode)

    def _toggle_lyrics(self):
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            dev = self.remote_mgr.active_device
            snap = self.remote_mgr.last_snapshot
            if not (dev and dev.protocol == 'browser' and snap and snap.connection_state == ConnectionState.READY and snap.title):
                return
        if self.lyrics_win.isVisible():
            self.lyrics_win.hide()
        else:
            raw_title = getattr(self, '_last_valid_title', '')
            cleaned_artist = format_artists(getattr(self, '_last_valid_artist', ''))
            dur = getattr(self, '_current_duration', 0.0)

            # If no lyrics cached yet, trigger async search (unless LRCLIB already missed recently)
            if not getattr(self, '_current_lyrics', None) and raw_title:
                key = lyrics_key(raw_title, cleaned_artist, dur)
                pending = (key not in getattr(self, '_lyrics_cache', {})) and bool(self._async_fetch_lrclib(raw_title, cleaned_artist, dur))
                self.lyrics_win.update_lyrics(raw_title, cleaned_artist, self.ui("🔍 Загрузка текста из LRCLIB...") if pending else "")

            x = self.x()
            y = self.y() + self.height() + 6
            screen = (QApplication.screenAt(self.geometry().center())
                      or self.screen()
                      or QApplication.primaryScreen())
            if screen:
                geo = screen.availableGeometry()
                if y + self.lyrics_win.height() > geo.bottom():
                    y = max(geo.top(), self.y() - self.lyrics_win.height() - 6)
                if x + self.lyrics_win.width() > geo.right():
                    x = max(geo.left(), geo.right() - self.lyrics_win.width())
                elif x < geo.left():
                    x = geo.left()
            self.lyrics_win.move(x, y)

            l_flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            if self.pinned:
                l_flags |= Qt.WindowType.WindowStaysOnTopHint
            self.lyrics_win.setWindowFlags(l_flags)

            self.lyrics_win.show()
            self.lyrics_win.raise_()
            self.lyrics_win.activateWindow()
            self._show_toast("📜 Текст песни")

    # ── Pin & Opacity Logic ───────────────────────────────────────────────────

    def _update_pin_style(self): __import__('hud_actions').update_pin_style(self)

    def _toggle_pin(self):
        self._set_window_layer_mode(self._last_non_top_mode if self.pinned else 'top')

    def _step_opacity(self, delta):
        new_val = round(self.opacity + delta, 2)
        new_val = max(0.05, min(1.00, new_val))
        self._set_opacity(new_val)

    def _cycle_opacity(self):
        presets = [1.00, 0.95, 0.80, 0.65, 0.50, 0.35, 0.20]
        for idx, p in enumerate(presets):
            if abs(self.opacity - p) < 0.04:
                self._set_opacity(presets[(idx + 1) % len(presets)])
                break
        else:
            self._set_opacity(0.95)

    def _set_opacity(self, val):
        self.opacity = max(0.05,min(1.0,round(val,2)))
        self.cfg['opacity'] = self.opacity
        self.setWindowOpacity(self.opacity)
        if hasattr(self, 'opac_lbl'):
            self.opac_lbl.setText(f"{int(self.opacity*100)}%")
        if self.isMinimized(): save_config(self.cfg)
        else: self._persist_geometry()

    def _reset_geometry(self):
        if self._taskbar_widget_active():self._deactivate_taskbar_widget()
        if self.cfg.get('custom_layout_enabled', False):
            self.cfg['custom_layout_enabled'] = False
        self._is_cube = False
        self.stack.setCurrentIndex(0)
        self.resize(340, 95)
        self._ensure_visible_if_hidden()
        self._recover_screen_position()
        self._persist_geometry()

    def _toggle_lock_position(self, checked):
        if checked: self._clear_dock(reveal=True)
        self.lock_position = bool(checked); self.cfg['lock_position'] = bool(checked); save_config(self.cfg)
        if hasattr(self, 'tray_lock_pos_act'): self.tray_lock_pos_act.setChecked(checked)
        self._show_temp_cube_status("⚓ Закреплено" if checked else "🔓 Перенос разрешен")

    def _toggle_lock_size(self, checked):
        self.lock_size = checked; self.cfg['lock_size'] = checked; save_config(self.cfg)
        if hasattr(self, 'tray_lock_sz_act'): self.tray_lock_sz_act.setChecked(checked)
        self._show_temp_cube_status("🔒 Размер зафиксирован" if checked else "🔓 Ресайз разрешен")

    def _toggle_snap_to_edges(self, checked):
        self.snap_to_edges = bool(checked)
        self.cfg['snap_to_edges'] = bool(checked)
        save_config(self.cfg)
        if hasattr(self, 'tray_snap_act'):
            self.tray_snap_act.setChecked(bool(checked))
        self._show_temp_cube_status("🧲 Прилипание: Вкл" if checked else "🧲 Прилипание: Выкл")

    def _toggle_wheel_volume(self, checked):
        self.wheel_volume = checked
        self.cfg['wheel_volume'] = checked
        save_config(self.cfg)
        if hasattr(self, 'tray_wheel_act'):
            self.tray_wheel_act.setChecked(checked)
        self._show_temp_cube_status("🔊 Колёсико: Вкл" if checked else "🔊 Колёсико: Выкл")

    # ── Tray & Window Control ─────────────────────────────────────────────────

    def _init_icon(self):
        icon_path = get_resource_path("app_icon.ico")
        if os.path.exists(icon_path):
            self.app_icon = QIcon(icon_path)
            self.setWindowIcon(self.app_icon)
            QApplication.setWindowIcon(self.app_icon)
        else:
            self.app_icon = None

        tray_icon_path = get_resource_path("tray_icon.ico")
        if os.path.exists(tray_icon_path):
            self.tray_icon_img = QIcon(tray_icon_path)
        else:
            self.tray_icon_img = self.app_icon

    def _init_tray(self):
        self.tray_menu = self._build_tray_menu()
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = None
            return
        self.tray_icon = QSystemTrayIcon(self)
        if hasattr(self, 'tray_icon_img') and self.tray_icon_img:
            self.tray_icon.setIcon(self.tray_icon_img)
        elif hasattr(self, 'app_icon') and self.app_icon:
            self.tray_icon.setIcon(self.app_icon)
        self.tray_icon.setToolTip("NatHUD — Zero Alt-Tab Music HUD")

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_visible()

    def _toggle_visible(self):
        if self.isVisible() and not self.isMinimized() and not self._explicit_hidden:
            self._manual_hide()
        else:
            self._manual_show()

    def _on_minimize_clicked(self):
        if self.cfg.get("minimize_to_tray", True):
            self._manual_hide()
        else:
            self._manual_minimize()

    def _on_close_clicked(self):
        if self.cfg.get("close_to_tray", True):
            self._manual_hide()
        else:
            self._quit_app()

    def _on_app_about_to_quit(self):
        if getattr(self, '_shutdown_started', False):
            return
        self._shutdown_started = True
        if hasattr(self,'_persist_timer'): self._persist_timer.stop()
        self._persist_geometry()
        if hasattr(self,'_status_timer'): self._status_timer.stop()
        if hasattr(self,'_dock_hide_timer'): self._dock_hide_timer.stop()
        if hasattr(self,'_dock_hover_timer'): self._dock_hover_timer.stop()
        if hasattr(self,'_desktop_timer'): self._desktop_timer.stop()
        if hasattr(self,'_taskbar_event_timer'): self._taskbar_event_timer.stop()
        native = getattr(self,'_desktop_native',None)
        if native is not None: native.stop_taskbar_watch()
        tb = getattr(self,'_taskbar_backend',None)
        if tb is not None:
            try: tb.detach(int(self.winId()), widget=self)
            except Exception: pass
        if hasattr(self,'_screen_recovery_timer'): self._screen_recovery_timer.stop()
        ws = getattr(self, '_wake_server', None)
        if ws is not None:
            try: ws.close()
            except Exception: pass
            self._wake_server = None
        browser_bridge.stop()
        bridge=getattr(self,'remote_bot_bridge',None)
        if bridge is not None:bridge.close()
        for bot_worker in getattr(self,'_retired_remote_bots',[]):bot_worker.close()
        self.remote_bot_bridge = None
        self._local_transport.close()
        __import__('hud_actions').teardown_all_extensions(self)
        _native_volume_pool.close()
        _feishin_remote_watcher.close()
        self._local_nav_epoch += 1
        for name in ('_mpv_poller','_local_nav_job','_mixer_job','_widget_job','_star_job','_cover_job','_lyrics_job','_watchdog_job'):
            job=getattr(self,name,None)
            if job is not None:job.close()
        if hasattr(self,'_watchdog_timer'):self._watchdog_timer.stop()
        if hasattr(self,'_heartbeat_timer'):self._heartbeat_timer.stop()
        logger.info('NatHUD shutdown')
        if hasattr(self,'hotkey_listener'): self.hotkey_listener.stop()
        if hasattr(self, 'smtc'):
            self.smtc.stop()
        if hasattr(self, 'timer'):
            self.timer.stop()
        if hasattr(self, 'remote_mgr'):
            self.cfg['network_devices'] = [d for d in self.remote_mgr.registry.to_config_list() if d.get('protocol') != 'browser']
            save_config(self.cfg)
            self.remote_mgr.shutdown()
        writer=globals().get('_config_writer')
        if writer is not None and not writer.close():
            logger.warning('Final config write incomplete')
        close_logging()

    def _show_network_device_dialog(self):
        from network_media.device_dialog import NetworkMediaDeviceDialog
        dlg = NetworkMediaDeviceDialog(
            parent=self,
            cfg=self.cfg,
            remote_manager=self.remote_mgr,
            on_cfg_changed=self._on_network_cfg_changed
        )
        dlg.exec()

    def _on_network_cfg_changed(self):
        save_config(self.cfg)
        w, h = self.width(), self.height()
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else 0
        if idx == 1:
            self._update_cube_responsive_layout(w, h)
        elif idx == 2:
            self._update_card_responsive_layout(w, h)
        elif idx == 3:
            self._update_strip_responsive_layout(w, h)
        elif idx == 4 and hasattr(self, 'custom_page'):
            self.custom_page.set_canvas_size(w, h)
        else:
            self._update_responsive_layout(w, h)

    def _on_remote_devices_changed(self):
        self.cfg['network_devices'] = [d for d in self.remote_mgr.registry.to_config_list() if d.get('protocol') != 'browser']
        save_config(self.cfg)

    def _restore_all_local_controls(self):
        """Restores UI interactivity and resets states when returning to Local playback."""
        for btn_name in (
            'play_btn', 'card_play_btn', 'cube_play_btn', 'strip_play_btn',
            'next_btn', 'card_next_btn', 'cube_next_btn', 'strip_next_btn',
            'prev_btn', 'card_prev_btn', 'cube_prev_btn', 'strip_prev_btn',
            'star_btn', 'card_star_btn', 'repeat_btn', 'lyrics_btn', 'cast_btn', 'card_cast_btn', 'card_repeat_btn', 'card_lyrics_btn', 'speed_btn', 'card_speed_btn', 'mute_btn', 'card_mute_btn'
        ):
            if hasattr(self, btn_name):
                getattr(self, btn_name).setEnabled(True)

        for sld_name in (
            'seek_slider', 'card_seek_slider', 'cube_seek_slider', 'strip_seek_slider',
            'vol_slider', 'card_vol_slider', 'strip_vol_slider'
        ):
            if hasattr(self, sld_name):
                getattr(self, sld_name).setEnabled(True)

        if hasattr(self, 'src_badge_btn'):
            self.src_badge_btn.setText("Local")
        if hasattr(self, 'card_src_badge'):
            self.card_src_badge.setText("Local")

        self._update_star_btn()

    def _select_local_target(self):
        self._invalidate_local_commands()
        if self._live_browser_source():
            self._was_browser_live=True
        if hasattr(self, 'remote_mgr'):
            self.remote_mgr.select_local()
        self._restore_all_local_controls()
        self._sync_state()

    def _select_remote_target(self, stable_id):
        self._invalidate_local_commands()
        if hasattr(self, 'remote_mgr'):
            self.remote_mgr.select_target(stable_id)
            self._sync_state()

    def _start_browser_bridge(self, interactive=True):
        from qt_compat.QtWidgets import QMessageBox
        try:
            browser_bridge.start(profile_scope=profile_scope(CONFIG_PATH,_PROFILE_EXE),
                                 native_host=Path(_PROFILE_EXE).resolve().parent/'nathud-nmh.exe')
        except (OSError, RuntimeError):
            if interactive: QMessageBox.warning(self, 'NatHUD Browser', self.ui('Порт 51839 занят или предыдущий мост ещё закрывается.'))
            return
        self.remote_mgr.enable_browser()
        self.cfg['browser_bridge_enabled'] = True
        save_config(self.cfg)
        self.remote_mgr.registry.add_or_update(DeviceInfo(browser_bridge.TARGET, 'Browser (точный плеер)', 'browser', '127.0.0.1', browser_bridge.get_port()))
        if not interactive: return
        self._browser_pairing_dialog()

    def _browser_pairing_dialog(self):
        """One setup action, then explicit pairing from the extension popup."""
        from qt_compat.QtWidgets import QMessageBox
        from qt_compat.QtGui import QDesktopServices
        from qt_compat.QtCore import QUrl
        extension_dir=Path(_PROFILE_EXE).resolve().parent/'browser_extension'
        host=extension_dir.parent/'nathud-nmh.exe'
        scope=profile_scope(CONFIG_PATH,_PROFILE_EXE)
        registration=None
        try:
            registration=registration_for(host,scope)
            status=registration.status() if registration else 'missing_files'
        except (OSError, ValueError, RegistrationError):
            status='conflict'
        messages={
            'ready':'Подключение без кода настроено для этого профиля.',
            'unconfigured':'Подключение без кода ещё не настроено.',
            'conflict':'Найдена другая регистрация браузерного моста. Она не изменена.',
            'missing_files':'Не найден комплект расширения и nathud-nmh.exe. Доступна ручная привязка.',
        }
        msg=QMessageBox(self)
        msg.setWindowTitle('NatHUD Browser')
        msg.setText(self.ui(messages[status]))
        info_text=self.ui('Один раз загрузите папку browser_extension в chrome://extensions или edge://extensions. На нужной вкладке откройте расширение и нажмите кнопку привязки. Код не нужен, если подключение без кода настроено.')
        active_port=browser_bridge.get_port()
        if active_port!=browser_bridge.PORT:
            info_text=f'{info_text}\n[127.0.0.1:{active_port}]'
        msg.setInformativeText(info_text)
        setup=remove=None
        if status=='unconfigured':
            setup=msg.addButton(self.ui('Настроить подключение без кода'),QMessageBox.ButtonRole.ActionRole)
        if status=='ready':
            remove=msg.addButton(self.ui('Отключить подключение без кода'),QMessageBox.ButtonRole.ActionRole)
        folder=msg.addButton(self.ui('Открыть папку расширения'),QMessageBox.ButtonRole.ActionRole)
        folder.setEnabled(extension_dir.is_dir())
        copy_btn=msg.addButton(self.ui('Копировать код привязки'), QMessageBox.ButtonRole.ActionRole)
        done=msg.addButton(QMessageBox.StandardButton.Close)
        done.setText(self.ui('Готово'))
        msg.exec()
        chosen=msg.clickedButton()
        if setup is not None and chosen is setup:
            try:
                registration.enable()
                browser_bridge.refresh_native_pairing()
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(extension_dir)))
            except (OSError, ValueError, RegistrationError) as exc:
                safe_failure('Browser host registration',exc)
                QMessageBox.warning(self,'NatHUD Browser',self.ui('Не удалось настроить браузерный мост. Другая регистрация не заменяется.'))
        elif remove is not None and chosen is remove:
            browser_bridge.refresh_native_pairing(disabled=True)
            try:
                registration.disable()
            except (OSError, ValueError, RegistrationError) as exc:
                safe_failure('Browser host removal',exc)
                QMessageBox.warning(self,'NatHUD Browser',self.ui('Не удалось отключить регистрацию браузерного моста.'))
        elif chosen is folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(extension_dir)))
        elif chosen is copy_btn:
            mailbox=browser_bridge.get_mailbox()
            token=mailbox.issue_manual_code() if mailbox else None
            if token:
                active_port=browser_bridge.get_port()
                code_str=f'{token}:{active_port}' if active_port!=browser_bridge.PORT else token
                QApplication.clipboard().setText(code_str)

    def _stop_browser_bridge(self):
        browser_bridge.stop()
        self.cfg["browser_bridge_enabled"] = False
        save_config(self.cfg)
        mgr=getattr(self, 'remote_mgr', None)
        if mgr:
            dev=mgr.active_device
            if dev and dev.stable_id == browser_bridge.TARGET:
                self._select_local_target()
            mgr.registry.remove(browser_bridge.TARGET)
            mgr.disable_browser()

    def _dispatch_browser_volume(self, cmd):
        if not hasattr(self, "_browser_volume_ids"):
            self._browser_volume_ids = set()
        if len(self._browser_volume_ids) >= 256:
            self._browser_volume_ids.clear()
        self._browser_volume_ids.add(cmd.id)
        if not hasattr(self,'_volume_scopes'):self._volume_scopes={}
        self._volume_scopes[cmd.id]=(cmd.target_id,cmd.generation,cmd.args.get('percent'))
        if len(self._volume_scopes)>256:self._volume_scopes.pop(next(iter(self._volume_scopes)))
        self.remote_mgr.dispatch(cmd)

    def _on_browser_command_result(self, result):
        ids=getattr(self, "_browser_volume_ids", set())
        is_volume=result.command_id in ids
        ids.discard(result.command_id)
        dev=self.remote_mgr.active_device
        scope=getattr(self,'_volume_scopes',{}).pop(result.command_id,None)
        if not dev or result.target_id!=dev.stable_id or (is_volume and (not scope or scope[:2]!=(dev.stable_id,self.remote_mgr.router.generation))):return
        if result.status in ('coalesced','superseded','cancelled'):return
        if result.status!='acknowledged':
            self._relative_intent.clear()
            self._show_temp_cube_status('Команда не подтверждена')
        elif is_volume:
            if ids:return
            snap=self.remote_mgr.last_snapshot
            if snap and snap.connection_state==ConnectionState.READY and snap.volume_pct is not None and (scope[2] is None or abs(snap.volume_pct-scope[2])<=1):
                label = ('Медиа вкладки' if '|html:' in (snap.session_id or '') else 'Видео (YouTube)') if dev.protocol == 'browser' else 'Плеер'
                self._last_confirmed_vol=(self._seek_drag_scope(),int(round(snap.volume_pct)),time.monotonic()); self._vol_hold=None
                if hasattr(self,'_apply_volume_widgets'): self._apply_volume_widgets(snap.volume_pct); (self._show_volume_badge(snap.volume_pct,label) if hasattr(self,'_show_volume_badge') else None)
                else: self._show_temp_cube_status(f'{label}: {snap.volume_pct}%')
            else:self._show_temp_cube_status('Громкость отправлена, ожидается состояние')

    def _open_custom_layout_wizard(self): __import__('hud_custom_layout').open_custom_layout_wizard(self)
    def _toggle_custom_layout(self, checked=None): __import__('hud_custom_layout').toggle_custom_layout(self, checked)

    def _add_browser_actions(self, menu):
        action=QAction('Браузер: настроить и привязать вкладку', self)
        action.triggered.connect(lambda _=False: self._start_browser_bridge())
        menu.addAction(action)
        if browser_bridge.get_mailbox():
            stop=QAction('Браузер: отключить мост', self)
            stop.triggered.connect(self._stop_browser_bridge)
            menu.addAction(stop)

    def _show_target_menu(self, global_pos=None): __import__('hud_actions').show_target_menu(self, global_pos)
    def _build_network_media_submenu(self, parent_menu): return __import__('hud_actions').build_network_media_submenu(self, parent_menu)

    def _quit_app(self):
        self._on_app_about_to_quit()
        if hasattr(self, 'tray_icon') and self.tray_icon:
            self.tray_icon.hide()
        QApplication.instance().quit()

    def _toggle_taskbar_visibility(self, checked):
        self.cfg['hide_from_taskbar'] = checked
        save_config(self.cfg)
        self._reapply_flags_preserving_visibility()

    def _toggle_auto_launch_feishin(self, checked):
        self.cfg['auto_launch_feishin'] = checked
        save_config(self.cfg)

    def _toggle_close_to_tray(self, checked):
        self.cfg['close_to_tray'] = checked
        save_config(self.cfg)


    
    def t(self, key):
        return tr(key, getattr(self, 'current_lang', 'ru'))

    def ui(self, text):
        return translate_text(text, getattr(self,'current_lang','ru'), I18N)

    def _localize_menu(self, menu):
        for action in menu.actions():
            code=action.property('nathud_language_option')
            if code:
                action.setChecked(code==self.current_lang)
                continue  # language names are always native, never translated
            hotkey_slot=action.property('nathud_hotkey_slot')
            if hotkey_slot and hotkey_slot in HOTKEY_LABELS:
                action.setText(f"{action.property('nathud_hotkey_shortcut')} : {self.ui(HOTKEY_LABELS[hotkey_slot])}")
                continue
            if not action.isSeparator():
                localize_property(action,'text',action.text,action.setText,self.ui,literal_ampersands=True)
            child=action.menu()
            if child is not None:
                self._localize_menu(child)

    def _set_ui_tooltip(self, widget, source):
        display=self.ui(source)
        if widget.property('_nathud_tooltip_source')==source and widget.toolTip()==display:return
        widget.setProperty('_nathud_tooltip_source',source)
        widget.setProperty('_nathud_tooltip_display',display)
        widget.setToolTip(display)

    def _refresh_control_accessibility(self):
        # Keyboard/screen reader names are semantic, not icons or current song titles.
        for name,label in control_names().items():
            widget=getattr(self,name,None)
            if widget is not None:
                widget.setAccessibleName(self.ui(label))
                if isinstance(widget,(QPushButton,QSlider)):
                    # Tab focus without stealing the foreground on a mouse click.
                    widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        # Strip extras are keyed separately; preserve user-controlled visibility.
        for key,label in (('star','Лайк в Navidrome'),('repeat','Повтор'),('lyrics','Текст песни'),('speed','Скорость'),('mixer','Микшер громкости'),('mute','Отключить / включить звук')):
            widget=getattr(self,'_strip_extras',{}).get(key)
            if widget is not None:
                widget.setAccessibleName(self.ui(label));widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def _refresh_language_ui(self):
        menu=getattr(self,'tray_menu',None)
        if menu is not None:
            self._localize_menu(menu)
        # Never rewrite track metadata or an arbitrary dynamic tooltip;
        # only tooltips explicitly marked as UI chrome.
        for widget in self.findChildren(QWidget):
            source=widget.property('_nathud_tooltip_source')
            if isinstance(source,str) and widget.toolTip()==widget.property('_nathud_tooltip_display'):
                self._set_ui_tooltip(widget,source)
        if hasattr(self,'_refresh_control_accessibility'):self._refresh_control_accessibility()
        sp = getattr(self, '_speed_popup', None)
        if sp is not None:
            sp.close(); sp.deleteLater(); self._speed_popup = None
        lw = self.__dict__.get('_lyrics_win')
        if lw is not None:
            lw.ui = self.ui
            lw.setWindowTitle(self.ui("Текст песни — NatHUD"))
            lw.close_btn.setAccessibleName(self.ui("Закрыть"))
            lw.text_edit.setAccessibleName(self.ui("Текст песни"))
        mx = getattr(self, '_audio_mixer_win', None)
        if mx is not None: mx.retranslate_ui()
        refresh=getattr(self,'_language_settings_refresh',None)
        if refresh is not None:
            refresh()
        if hasattr(self,'stack'):
            self._sync_state()

    def _set_language(self, lang_code):
        if lang_code not in dict(LANGUAGES):
            return
        self.current_lang = lang_code
        self.cfg['language'] = lang_code
        save_config(self.cfg)
        self._refresh_language_ui()
        lbl = dict(LANGUAGES)[lang_code]
        self._show_toast(f"🌐 {lbl}")

    def _init_smart_watchdog(self):
        self._hidden_by_watchdog = False
        self._last_detected_app = None
        self._watchdog_job=SingleFlight()
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.setInterval(2500)
        self._watchdog_timer.timeout.connect(self._check_watchdog_step)
        self._watchdog_timer.start()

    def _check_watchdog_step(self):
        # Desktop placement and explicit hide outrank automatic app triggers.
        if self.window_layer_mode == 'desktop' or self._explicit_hidden or QApplication.activeModalWidget():
            return
        auto_show = self.cfg.get('smart_autolaunch_enabled', True)
        auto_hide = self.cfg.get('smart_autohide_enabled', False)
        if not auto_show and not auto_hide:
            return
            
        target_exes = set(x.lower() for x in self.cfg.get('trigger_apps', ['EscapeFromTarkov.exe', 'cs2.exe', 'Feishin.exe', 'Spotify.exe']))
        for c in self.cfg.get('custom_trigger_apps', []):
            target_exes.add(os.path.basename(c).lower())
            
        if not target_exes:
            return
            
        key=frozenset(target_exes)
        result=self._watchdog_job.take()
        self._watchdog_job.submit(key,find_trigger_process,key)
        if result is None or result[0]!=key or result[1] is None:return
        found_app=result[1][0]

        if found_app:
            if found_app != self._last_detected_app:
                self._last_detected_app = found_app
                if auto_show and not self.isVisible():
                    self._desktop_wanted = True
                    self.show()
                    self._hidden_by_watchdog = False
                    self._show_toast(f"🎯 {found_app}")
        else:
            if self._last_detected_app is not None:
                self._last_detected_app = None
                if auto_hide and self.isVisible():
                    self._clear_dock(reveal=True)
                    self._desktop_wanted = False
                    self.hide()
                    self._hidden_by_watchdog = True

    def _open_support_dialog(self):
        from nat_support_dialog import NatSupportDialog
        NatSupportDialog(self, getattr(self, 'current_lang', 'ru'), self.current_theme, self.t).exec()
    def _open_about_dialog(self): __import__('hud_actions').open_about_dialog(self, get_resource_path('app_icon.png'))
    def _open_smart_launch_dialog(self): __import__('hud_actions').open_smart_launch_dialog(self, get_resource_path('app_icon.png'), save_config, is_autostart_enabled, set_autostart)
    def _open_button_config_dialog(self): __import__('hud_actions').open_button_config_dialog(self, get_resource_path('app_icon.png'), save_config)
    def _open_custom_theme_dialog(self): __import__('hud_actions').open_custom_theme_dialog(self, load_custom_theme())
    def _dialog_configure_auto_radii(self): __import__('hud_actions').dialog_configure_auto_radii(self, save_config)

    def _refresh_responsive_layout(self):
        w, h = self.width(), self.height()
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else 0
        if idx == 0:
            self._update_responsive_layout(w, h)
        elif idx == 1:
            self._update_cube_responsive_layout(w, h)
        elif idx == 2:
            self._update_card_responsive_layout(w, h)
        elif idx == 3 and hasattr(self, '_update_strip_responsive_layout'):
            self._update_strip_responsive_layout(w, h)
        elif idx == 4 and hasattr(self, 'custom_page'):
            self.custom_page.set_canvas_size(w, h)

    def _cycle_ab_loop(self): self._ab_loop_action(clear=False)
    def _clear_ab_loop(self): self._ab_loop_action(clear=True)
    def _apply_ui_preset(self, preset_key): __import__('hud_actions').apply_ui_preset(self, preset_key, save_config)
    def _toggle_audio_mixer(self): __import__('hud_actions').toggle_audio_mixer(self)
    def _cycle_audio_device(self): __import__('hud_actions').cycle_audio_device(self)
    def _set_audio_mixer_enabled(self, v): __import__('hud_actions').set_audio_mixer_enabled(self, v, save_config)

    def _toggle_button_visible(self, btn_key, is_visible):
        self.cfg[btn_key] = is_visible
        self.cfg['ui_preset'] = 'custom'
        save_config(self.cfg)
        self._refresh_responsive_layout()
        lbl = {
            'btn_visible_repeat': 'Повтор',
            'btn_visible_ab': 'Повтор A–B',
            'btn_visible_star': 'Избранное',
            'btn_visible_lyrics': 'Текст',
            'btn_visible_speed': 'Скорость',
            'btn_visible_vol': 'Звук',
            'btn_visible_mixer': 'Микшер громкости',
            'btn_visible_source': 'Бейдж источника',
            'btn_visible_cover': 'Обложка',
            'show_cube_corner_buttons': 'Кнопки углов кубика'
        }.get(btn_key, btn_key)
        self._show_toast(f"{lbl}: {'ВКЛ' if is_visible else 'ВЫКЛ'}")



    def _set_layout_lock(self,key,value):
        self.cfg[key]=bool(value);setattr(self,key,bool(value));save_config(self.cfg)

    def _change_mpv_pipe_setting(self,value):
        self._invalidate_local_commands(); self._mpv_poller.reset()
        self.mpv.configured_pipe=value; self.cfg['mpv_pipe']=value;save_config(self.cfg)

    def _set_lyrics_cache_enabled(self,value):
        self.cfg['offline_lyrics_cache']=bool(value)
        self._lyrics_disk=LyricsDiskCache(os.path.join(os.path.dirname(CONFIG_PATH),'lyrics_cache')) if value else None
        save_config(self.cfg)

    def _init_remote_bot(self):
        # Entry-id polling is opt-in with the Remote Bot, off for normal HUD use.
        self.mpv.nav_identity_enabled=bool(self.cfg.get('remote_bot_enabled',False))
        old=getattr(self,'remote_bot_bridge',None)
        retiring=[w for w in getattr(self,'_retired_remote_bots',[]) if w.thread.is_alive()]
        if old is not None:
            old.close();retiring.append(old)
        self._retired_remote_bots=retiring
        self.remote_bot_bridge=None
        if not self.cfg.get('remote_bot_enabled',False):return
        url=(self.cfg.get('remote_bot_url') or '').strip()
        if not url:return
        try:
            from remote_bot_runtime import RemoteRuntime
            from remote_credentials import unprotect
            from nathud_remote_bridge import checked_url
            dev=(self.cfg.get('remote_bot_device_id') or 'nathud_pc').strip()
            scope=checked_url(url)+'|'+dev
            credential=unprotect(self.cfg.get('remote_bot_protected',''),scope)
            self.remote_bot_bridge=RemoteRuntime(url,dev,credential,max_volume=float(self.cfg.get('remote_bot_max_volume',80)),previous=retiring)
        except Exception:
            self._show_temp_cube_status('Remote Bot: неверный URL или конфигурация')

    def _toggle_remote_bot(self, checked):
        self.cfg['remote_bot_enabled']=bool(checked);save_config(self.cfg);self._init_remote_bot()
        self._show_temp_cube_status('Remote Bot: включён' if self.remote_bot_bridge else 'Remote Bot: выключен / нет URL')

    def _request_remote_bot_pairing(self):
        bridge=getattr(self,'remote_bot_bridge',None)
        if bridge is None or not bridge.pair():self._show_temp_cube_status('Включите Remote Bot и проверьте URL / текущую привязку')

    def _revoke_remote_bot_pairing(self):
        bridge=getattr(self,'remote_bot_bridge',None)
        if bridge is None or not bridge.revoke():self._show_temp_cube_status('Нет активного секрета для отзыва')

    def _remote_bot_snapshot(self):
        from bridge_core import Snapshot
        def scoped(snap):
            # Navigation is a transition *within* the same physical source.
            # A track change must not advance the source epoch, otherwise
            # TransitionReceipt sees a new session and can never commit.
            # A route/source replacement or an offline gap still advances it.
            raw=snap.binding[:2] if snap else None
            if raw!=getattr(self,'_remote_bot_raw_binding',None):
                self._remote_bot_raw_binding=raw
                self._remote_bot_epoch=getattr(self,'_remote_bot_epoch',0)+1
            if snap is None:return None
            from dataclasses import replace
            return replace(snap,session=key((snap.session,getattr(self,'_remote_bot_epoch',0))))
        def key(value):return hashlib.sha256(repr(value).encode('utf-8')).hexdigest()
        def num(value,limit):return float(value) if finite(value) and 0<=value<=limit else None
        if self.remote_mgr.is_remote_active:
            s=self.remote_mgr.last_snapshot;dev=self.remote_mgr.active_device
            if not s or not dev or s.is_stale or s.connection_state!=ConnectionState.READY:return scoped(None)
            if dev.protocol=='browser' and dev.stable_id==browser_bridge.TARGET:
                # The router view may lag the paired tab after SPA Next/Prev.
                # Bind to the exact document session, not to the mutable video ID;
                # only the explicitly paired loopback mailbox may supply fresh
                # per-video evidence for a transition.
                mailbox=browser_bridge.get_mailbox()
                ms=mailbox.snapshot() if mailbox else None
                if not ms or not str(s.session_id or '').startswith(ms['session']+'|'):
                    return scoped(None)
                actions={'play':'play','pause':'pause','next':'next','prev':'prev',
                         'seek':'seek','adjust_seek':'seek_relative',
                         'set_volume':'set_volume','set_mute':'set_mute'}
                caps={actions[a] for a in ms['actions'] if a in actions}
                if ms.get('protocol')!=2:caps.difference_update(('next','prev'))
                dur=num(ms.get('duration'),604800);pos=num(ms.get('position'),604800)
                vol=num(ms.get('volume'),100)
                if not dur or pos is None:caps.difference_update(('seek','seek_relative'))
                if vol is None:caps.discard('set_volume')
                return scoped(Snapshot(0,'browser:'+key(dev.stable_id)[:12],
                    'session:'+key((s.generation,ms['session'])),
                    key(('browser-track',ms['session'],ms['track'])),
                    frozenset(caps),str(ms.get('title') or '')[:512],pos,dur,vol))
            from nathud_remote_bridge import map_router_capabilities
            caps=set(map_router_capabilities(s.capabilities));dur=num(s.duration_s,604800);pos=num(s.extrapolated_position(),604800);vol=num(s.volume_pct,100)
            if not dur or pos is None:caps.difference_update(('seek','seek_relative'))
            if vol is None:caps.discard('set_volume')
            if s.is_muted is None:caps.discard('set_mute')
            if s.session_id is None:
                caps.difference_update(('play','pause','seek','seek_relative','prev','next'))
                if dev.protocol in ('cast','dlna'):caps.difference_update(('set_volume','set_mute','adjust_volume'))
            return scoped(Snapshot(0,dev.protocol+':'+key(dev.stable_id)[:12],'session:'+key((s.generation,s.session_id)),key((s.session_id,s.title,s.artist,s.album,s.duration_s)),frozenset(caps),str(s.title or '')[:512],pos,dur,vol))
        target=self._local_target_key()
        if target is None:return scoped(None)
        if target[0]=='mpv':
            state=self._mpv_poller.current();caps=set();pos=num(state.get('time-pos'),604800);dur=num(state.get('duration'),604800);vol=num(state.get('volume'),100)
            if isinstance(state.get('pause'),bool):caps.update(('play','pause'))
            if dur and pos is not None:caps.update(('seek','seek_relative'))
            if vol is not None:caps.add('set_volume')
            if isinstance(state.get('mute'),bool):caps.add('set_mute')
            # Advertise only a unique owner-bound native session or a proven
            # multi-entry MPV playlist. Worker revalidates before any command.
            sessions=self.smtc.get_available_sessions()
            caps.update(cached_native_caps(state,sessions))
            entry_id=state.get('_playlist_entry_id')
            playlist_pos=state.get('_playlist_pos')
            playlist_count=state.get('_playlist_count')
            if (type(entry_id) is int and entry_id>=0 and type(playlist_pos) is int and
                    type(playlist_count) is int and 2<=playlist_count<=10000):
                if playlist_pos+1<playlist_count:caps.add('next')
                if playlist_pos>0:caps.add('prev')
                track=key(('mpv-entry',target[1],entry_id))
            else:
                track=key(target[2])
            meta=state.get('metadata') or {};title=sanitize_mpv_title(meta, state.get('media-title'), state.get('path'))[:512] if isinstance(meta,dict) else ''
            return scoped(Snapshot(0,'feishin','session:'+key((target[1],target[3],self.remote_mgr.router.generation)),track,frozenset(caps),title,pos,dur,vol))
        state=self.smtc.get_state();caps=set();pos=num(state.get('position'),604800);dur=num(state.get('duration'),604800)
        if sum(x.get('app_id')==target[1] for x in self.smtc.get_available_sessions())!=1:return scoped(None)
        if state.get('can_play') is True:caps.add('play')
        if state.get('can_pause') is True:caps.add('pause')
        for name in ('next','prev'):
            if state.get('can_'+name) is True:caps.add(name)
        if dur and pos is not None and state.get('can_seek') is True:caps.update(('seek','seek_relative'))
        # Do not claim native app volume via Windows mixer. Browser bridge can expose true volume.
        return scoped(Snapshot(0,'smtc:'+''.join(c for c in str(target[2]) if ord(c)>=32)[:64]+'#'+key(target[1])[:8],'session:'+key((target[1],self.remote_mgr.router.generation)),key((target[3:],state.get('album'))),frozenset(caps),str(state.get('title') or '')[:512],pos,dur,None))

    def _remote_bot_transition_dispatch(self,action,args,expected,receipt):
        # Only an explicitly identified MPV multi-entry playlist has a backend
        # navigation proof here. Feishin-managed queues keep their existing
        # precisely addressed SMTC path and report unknown, never false success.
        if action not in ('next','prev') or args:return 'rejected'
        actual=self._remote_bot_snapshot()
        if not actual or actual.binding!=expected.binding or not receipt.valid():return 'rejected'
        if self.remote_mgr.is_remote_active:
            dev=self.remote_mgr.active_device
            if not dev or dev.protocol!='browser' or dev.stable_id!=browser_bridge.TARGET:
                return self._remote_bot_dispatch(action,args,expected)
            mailbox=browser_bridge.get_mailbox()
            state=mailbox.snapshot() if mailbox else None
            def track_key(session,track):
                return hashlib.sha256(repr(('browser-track',session,track)).encode('utf-8')).hexdigest()
            if (not state or state.get('protocol')!=2 or action not in state.get('actions',())
                    or track_key(state['session'],state['track'])!=expected.track):
                return 'rejected'
            lock=self._remote_bot_nav_lock
            if not lock.acquire(blocking=False):return 'rejected'
            router=self.remote_mgr.router;generation=router.generation
            owner_bridge=getattr(self,'remote_bot_bridge',None)
            source_id=dev.stable_id;document=state['session'];original_track=state['track']
            def source_valid():
                active=getattr(self.remote_mgr,'active_device',None)
                fresh=mailbox.snapshot() if mailbox else None
                return (getattr(self,'remote_bot_bridge',None) is owner_bridge and
                        self.remote_mgr.is_remote_active and router.generation==generation and
                        active is not None and active.stable_id==source_id and
                        browser_bridge.get_mailbox() is mailbox and fresh is not None and
                        fresh.get('session')==document)
            def backend(alive):
                if not alive():return 'rejected',None
                if not mailbox.submit_transition(receipt.request_id,generation,action,
                        document,original_track,receipt.deadline,alive):return 'rejected',None
                try:
                    while alive() and time.monotonic()<receipt.deadline:
                        value=mailbox.take_transition_result(receipt.request_id)
                        if value:
                            status,dest=value
                            if status=='acknowledged' and isinstance(dest,str) and dest!=original_track:
                                fresh=mailbox.snapshot()
                                if fresh and fresh.get('track')==dest and fresh.get('session')==document:
                                    return 'acknowledged',track_key(document,dest)
                                return 'unconfirmed',None
                            return ('rejected' if status in ('rejected','unsupported') else 'unconfirmed'),None
                        time.sleep(.035)
                    return 'unconfirmed',None
                finally:
                    mailbox.cancel_transition(receipt.request_id)
            def worker():
                try:receipt.run(source_valid,backend)
                finally:lock.release()
            try:
                threading.Thread(target=worker,name='NatHUD remote Browser navigation',daemon=True).start()
            except Exception:
                lock.release();return 'unknown'
            return 'deferred'
        target=self._local_target_key()
        if not target or target[0]!='mpv':return self._remote_bot_dispatch(action,args,expected)
        state=self._mpv_poller.current()
        entry_id=state.get('_playlist_entry_id')
        pos=state.get('_playlist_pos');count=state.get('_playlist_count')
        if not (type(entry_id) is int and type(pos) is int and type(count) is int and
                2<=count<=10000 and 0<=pos<count):
            return self._remote_bot_dispatch(action,args,expected)
        pipe,path,stamp=target[1:]
        if not pipe or not path:return 'rejected'
        if action=='next' and pos+1>=count or action=='prev' and pos==0:return 'unsupported'
        lock=self._remote_bot_nav_lock
        if not lock.acquire(blocking=False):return 'rejected'
        generation=self.remote_mgr.router.generation
        owning_bridge=getattr(self,'remote_bot_bridge',None)
        def source_valid():
            current=self._local_target_key()
            return (getattr(self,'remote_bot_bridge',None) is owning_bridge and
                    not self.remote_mgr.is_remote_active and
                    self.remote_mgr.router.generation==generation and
                    current is not None and current[:2]==('mpv',pipe) and current[3]==stamp)
        def backend(alive):
            status,result=probe_mpv_navigation(alive,self.mpv.for_stamp(stamp),(pipe,path),action,expected_entry_id=entry_id)
            if status!='acknowledged' or not isinstance(result,dict):return status,None
            dest=result.get('entry_id')
            if type(dest) is not int or dest<0:return 'unconfirmed',None
            return 'acknowledged',hashlib.sha256(repr(('mpv-entry',pipe,dest)).encode('utf-8')).hexdigest()
        def worker():
            try:receipt.run(source_valid,backend)
            finally:lock.release()
        try:
            threading.Thread(target=worker,name='NatHUD remote MPV navigation',daemon=True).start()
        except Exception:
            lock.release();return 'unknown'
        return 'deferred'

    def _remote_bot_dispatch(self,action,args,expected,receipt=None):
        current=self._remote_bot_snapshot()
        if not current or current.binding!=expected.binding or action not in current.capabilities:return 'rejected'
        if self.remote_mgr.is_remote_active:
            # Browser has a verified second DOM snapshot; network SDK ACK alone is not proof.
            dev=self.remote_mgr.active_device
            if receipt is not None and dev and dev.protocol=='browser' and action in browser_bridge.READBACK_ACTIONS:
                from dataclasses import replace
                mailbox=browser_bridge.get_mailbox()
                state=mailbox.snapshot() if mailbox else None
                if not state or state.get('protocol')!=2:return 'unsupported'
                router=self.remote_mgr.router;generation=router.generation
                original_guard=receipt.guard
                receipt.guard=lambda: original_guard() and router.generation==generation and browser_bridge.get_mailbox() is mailbox
                if not receipt.valid():return 'rejected'
                def dispatch(cmd):
                    self.remote_mgr.dispatch(replace(cmd,deadline=receipt.deadline,receipt=receipt))
                    return 'deferred'
                return router.route_command(action,args,lambda:'rejected',dispatch)
            if receipt is not None and dev and dev.protocol in ('cast','dlna') and action in ('play','pause','seek','set_volume','set_mute'):
                from dataclasses import replace
                router=self.remote_mgr.router;generation=router.generation
                original_guard=receipt.guard
                receipt.guard=lambda:original_guard() and router.generation==generation
                if not receipt.valid() or not router.last_remote_snapshot or not router.last_remote_snapshot.session_id:return 'rejected'
                def dispatch_lan(cmd):
                    self.remote_mgr.dispatch(replace(cmd,deadline=receipt.deadline,receipt=receipt))
                    return 'deferred'
                return router.route_command(action,args,lambda:'rejected',dispatch_lan)
            self.remote_mgr.router.route_command(action,args,lambda:None,self.remote_mgr.dispatch);return 'unknown'
        target=self._local_target_key()
        if not target:return 'rejected'
        if target[0]=='mpv':
            # Only the direct, addressed MPV path has a verified readback.
            # Native Feishin volume uses its own opt-in observed-output contract.
            # Navigation remains unknown until transition-aware binding is implemented.
            if receipt is not None and action=='set_volume' and self.cfg.get('feishin_native_volume',False):
                ttl=receipt.deadline-time.monotonic()
                if ttl<=0 or not receipt.valid():return 'rejected'
                self._local_transport.select(target)
                ok=self._local_transport.submit(target,'volume',receipt.run,_remote_auto_volume_background,self.mpv.for_stamp(target[3]),target[1:3],int(self.cfg.get('feishin_remote_port',4333)),os.environ.get('NATHUD_FEISHIN_REMOTE_USER',''),os.environ.get('NATHUD_FEISHIN_REMOTE_PASSWORD',''),args['percent'],ttl=ttl)
                return 'deferred' if ok else 'rejected'
            if receipt is not None and action in ('play','pause','set_mute','set_volume','seek'):
                if action in ('play','pause'):kind,value='pause_set',action=='pause'
                elif action=='set_mute':kind,value='mute_set',args['is_muted']
                elif action=='set_volume':kind,value='volume',args['percent']
                else:kind,value='seek',args['seconds']
                ttl=receipt.deadline-time.monotonic()
                if ttl<=0 or not receipt.valid():return 'rejected'
                self._local_transport.select(target)
                ok=self._local_transport.submit(target,kind,receipt.run,remote_mpv_operation,self.mpv.for_stamp(target[3]),target[1:3],kind,value,ttl=ttl)
                return 'deferred' if ok else 'rejected'
            if action in ('play','pause'):ok=self._submit_local('pause_set',action=='pause')
            elif action=='set_mute':ok=self._submit_local('mute_set',args['is_muted'])
            elif action=='set_volume':ok=self._submit_local('volume',args['percent'])
            elif action=='seek':ok=self._submit_local('seek',args['seconds'])
            elif action in ('next','prev'):ok=self._dispatch_feishin_transport(action)
            else:return 'unsupported'
            return 'unknown' if ok else 'rejected'
        if receipt is not None and action in ('play','pause','seek'):
            transport=self._local_transport;token=transport.select(target)
            router=self.remote_mgr.router;generation=router.generation
            original_guard=receipt.guard
            receipt.guard=lambda:original_guard() and transport.valid(token,target) and router.generation==generation
            return 'deferred' if self.smtc.schedule_remote_receipt(action,args,target,expected,receipt) else 'rejected'
        method={'play':'try_play_async','pause':'try_pause_async','next':'try_skip_next_async','prev':'try_skip_previous_async','seek':'try_change_playback_position_async'}.get(action)
        if not method:return 'unsupported'
        if action=='seek':self.smtc._schedule(method,int(args['seconds']*10000000))
        else:self.smtc._schedule(method)
        return 'unknown'

    def _sync_remote_bot_tick(self):
        if self.cfg.get('fullscreen_behavior','keep')!='keep' or getattr(self,'_fs_applied','normal')!='normal':__import__('fullscreen_mode').apply_fullscreen_tick(self)
        bridge=getattr(self,'remote_bot_bridge',None)
        if bridge is None:return
        try:
            notice=bridge.exchange(self._remote_bot_snapshot(),self._remote_bot_dispatch,
                                   correlated=True,transition_dispatch=self._remote_bot_transition_dispatch)
            credential=bridge.take_credential_event()
            if credential is not None:
                from remote_credentials import protect
                if not credential:self.cfg['remote_bot_protected']=''
                else:
                    try:self.cfg['remote_bot_protected']=protect(credential,bridge.client.base_url+'|'+bridge.client.device_id)
                    except Exception:notice='Секрет только в памяти: DPAPI недоступен. Для нового сопряжения /unpair ID.'
                self.cfg['remote_bot_secret']='';save_config(self.cfg)
            if notice:
                # Visible long-lived code in settings; not a transient title toast.
                self._remote_bot_notice=notice
                lbl=getattr(self,'_remote_bot_status_label',None)
                if lbl is not None:
                    try:lbl.setText(notice)
                    except RuntimeError:self._remote_bot_status_label=None
                self._show_temp_cube_status(notice)
        except Exception as exc:safe_failure('Remote bot GUI exchange',exc)


    # ── Star / Like Logic ─────────────────────────────────────────────────────

    def _toggle_star(self):
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if (snap and snap.connection_state==ConnectionState.READY and not snap.is_stale
                    and Capability.LIKE in snap.capabilities and type(snap.liked) is bool):
                self.remote_mgr.dispatch(Command(target_id=snap.target_id, action='set_like',
                    args={'liked':not snap.liked}, generation=snap.generation, session_id=snap.session_id))
            return
        identity = self._star_identity
        if self._command_source()!='feishin' or not identity or identity[0]!='feishin' or not self._local_target_key():return
        remote_id = getattr(self, '_remote_star_song_id', None)
        if remote_id and self.cfg.get('feishin_native_volume', False):
            if self._star_job.busy: self._show_toast("☆ Запрос уже выполняется"); return
            epoch=self._local_nav_epoch; valid=lambda: self._local_nav_epoch==epoch and self._star_identity==identity
            meta, mt = getattr(self, '_feishin_remote_star_meta', (None, ''))
            self._star_job.submit(('toggle_remote', identity), feishin_remote_toggle_favorite, int(self.cfg.get('feishin_remote_port', 4333)), remote_id, not self._starred, meta, mt, valid)
            return
        client = NavidromeClient(dict(self.cfg))
        if not identity or not client.configured:
            self._show_toast("☆ Настройте Navidrome или выберите трек")
            return
        if self._star_job.busy:
            self._show_toast("☆ Запрос уже выполняется")
            return
        src, app_id, song_id, title, artist, _, _, album, duration = identity
        if src == 'feishin' and not song_id:
            self._show_toast("☆ Трек не связан с настроенным Navidrome")
            return
        epoch=self._local_nav_epoch
        valid=lambda: self._local_nav_epoch==epoch and self._star_identity==identity
        if self._star_job.submit(('toggle', identity), _toggle_confirmed_star, client, song_id, title, artist, album, duration,valid):
            self._show_toast("☆ Синхронизация Navidrome...")

    def _sync_star_state(self, identity):
        if identity != self._star_identity:
            self._star_identity = identity
            self._starred = self._star_checked = self._remote_star_tried = False
            self._remote_star_song_id = None; self._star_retry_after = 0.0
        result = self._star_job.take()
        if result is not None:
            (operation, result_identity), value = result
            if result_identity == identity:
                if operation == 'check_remote':
                    if isinstance(value, tuple) and len(value) == 2:
                        self._remote_star_song_id, self._starred = value[0], bool(value[1]); self._star_checked = True
                    else:
                        self._remote_star_song_id = None; self._remote_star_tried = True
                        if not NavidromeClient(self.cfg).configured: self._star_retry_after = time.monotonic() + 15
                elif value is not None:
                    self._starred = bool(value); self._star_checked = True
                    if operation in ('toggle', 'toggle_remote'):
                        self._show_toast("★ Добавлено в избранное" if value else "☆ Удалено из избранного")
                else:
                    self._star_retry_after = time.monotonic() + 15
                    if operation == 'toggle_remote': self._show_toast("Команда не подтверждена")
                    elif operation == 'toggle': self._show_toast("☆ Не удалось подтвердить трек или ответ Navidrome")
        live = getattr(self, '_feishin_remote_live', None)
        if live and not self._star_job.busy and identity and identity[0] == 'feishin':
            self._remote_star_song_id, self._starred, self._star_checked = live[0], bool(live[1]), True
        if identity and identity[0] == 'feishin' and not self._star_checked and time.monotonic() >= self._star_retry_after:
            if self.cfg.get('feishin_native_volume', False) and getattr(self, '_feishin_remote_star_binding', False) and not getattr(self, '_remote_star_tried', False):
                meta, mt = getattr(self, '_feishin_remote_star_meta', (None, ''))
                self._star_job.submit(('check_remote', identity), feishin_remote_favorite_state, int(self.cfg.get('feishin_remote_port', 4333)), meta, mt)
            elif identity[2]:
                client = NavidromeClient(dict(self.cfg))
                if client.configured: self._star_job.submit(('check', identity), client.starred, identity[2])
        self._update_star_btn()

    def _update_star_btn(self):
        gold = self.current_theme.get('accent_alt', '#e0af68') if hasattr(self, 'current_theme') else ACCENT_GOLD
        muted = self.current_theme.get('text_muted', '#565f89') if hasattr(self, 'current_theme') else TEXT_MUTED
        txt = "★" if self._starred else "☆"
        col = gold if self._starred else muted
        if hasattr(self, 'star_btn'):
            if self.star_btn.text()!=txt:self.star_btn.setText(txt)
            style=f'QPushButton {{ color: {col}; font-size: 13px; }}'
            if self.star_btn.styleSheet()!=style:self.star_btn.setStyleSheet(style)
        if hasattr(self, 'card_star_btn'):
            if self.card_star_btn.text()!=txt:self.card_star_btn.setText(txt)
            style=f'QPushButton {{ background: transparent; color: {col}; font-size: 14px; }}'
            if self.card_star_btn.styleSheet()!=style:self.card_star_btn.setStyleSheet(style)
        if hasattr(self, 'tray_star_act'):
            source = "★ Убрать из избранного" if self._starred else "☆ Добавить в избранное"
            if self.tray_star_act.property('_nathud_l10n_source_text') != source:
                self.tray_star_act.setText(source)
                localize_property(self.tray_star_act,'text',self.tray_star_act.text,self.tray_star_act.setText,self.ui)

    # ── Playback Controls & Synchronization ───────────────────────────────────

    def _step_seek(self,delta):
        if hasattr(self,'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if not snap or snap.connection_state != ConnectionState.READY or Capability.SEEK not in snap.capabilities:
                self._show_temp_cube_status('Перемотка недоступна'); return
            dev=self.remote_mgr.active_device
            if dev and dev.protocol=='browser':
                self.remote_mgr.router.route_command('adjust_seek',{'delta':float(delta)},lambda:None,self.remote_mgr.dispatch)
                if hasattr(self,'_preview_seek_delta'): self._preview_seek_delta(delta,current_override=snap.extrapolated_position(),dur_override=snap.duration_s)
                return
            pos,dur=snap.extrapolated_position(),snap.duration_s
            scope=(snap.target_id,snap.generation,snap.session_id)
        elif self._command_source()=='smtc':
            st=self.smtc.get_state()
            if not st.get('has_session') or st.get('can_seek') is False:
                self._show_temp_cube_status('Перемотка недоступна'); return
            pos,dur=st.get('position'),st.get('duration'); scope=self._local_target_key()
        else:
            if self._submit_local('seek_delta',float(delta)) and hasattr(self,'_preview_seek_delta'): self._preview_seek_delta(delta)
            return
        target=self._relative_intent.step(scope,'seek',pos,delta,dur)
        if target is None:self._show_temp_cube_status('Перемотка недоступна');return
        self._apply_seek(target,relative=True)

    def _apply_seek(self, target_seconds, relative=False):
        if not relative:self._relative_intent.clear()
        scope=self._seek_drag_scope()
        if scope is None or not finite(target_seconds):return
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            self.remote_mgr.router.route_seek(seconds=float(target_seconds),local_fn=lambda s:None,remote_fn=self.remote_mgr.dispatch)
        elif self._command_source() == 'smtc':
            if not self.smtc.seek(target_seconds):
                self._show_temp_cube_status('Перемотка SMTC недоступна; для YouTube привяжите вкладку');return
        elif not self._submit_local('seek',float(target_seconds)):
            return
        self._seek_hold=PendingValue.create(scope,float(target_seconds),time.monotonic())
        if hasattr(self,'_apply_seek_widgets'): self._apply_seek_widgets(float(target_seconds))

    def _seek_drag_scope(self):
        if getattr(self,'remote_mgr',None) and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            return ('remote',snap.target_id,snap.generation,snap.session_id) if snap and snap.session_id else None
        return self._local_target_key()

    def _begin_seek_drag(self):
        self._seeking=True
        self._seek_scope=self._seek_drag_scope()

    def _finish_seek_drag(self,slider):
        scope=getattr(self,'_seek_scope',None)
        active=self._seeking
        self._seeking=False
        self._seek_scope=None
        if not active or scope is None or scope!=self._seek_drag_scope():
            self._show_temp_cube_status('Перемотка: источник изменился или недоступен');return
        self._apply_seek(slider.value())

    def _on_seek_released(self): self._finish_seek_drag(self.seek_slider)
    def _on_card_seek_released(self): self._finish_seek_drag(self.card_seek_slider)
    def _on_cube_seek_released(self): self._finish_seek_drag(self.cube_seek_slider)

    def _step_volume(self, delta):
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'):
            st=__import__('hud_actions').get_plugin_source_state(self,self.cfg['active_plugin_source']); v=max(0,min(150,int(st.get('volume') or 0)+int(delta))); __import__('hud_actions').dispatch_plugin_command(self,'volume',v); return
        if hasattr(self,'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot; dev=self.remote_mgr.active_device
            if not snap or snap.connection_state!=ConnectionState.READY or Capability.VOLUME_ABSOLUTE not in snap.capabilities: self._show_temp_cube_status('Громкость недоступна');return
            if dev and dev.protocol=='browser': self.remote_mgr.router.route_command('adjust_volume',{'delta':delta},lambda:None,self._dispatch_browser_volume); (self._preview_volume_delta(delta,current_override=snap.volume_pct) if hasattr(self,'_preview_volume_delta') else None); return
            v=self._relative_intent.step((snap.target_id,snap.generation,snap.session_id),'volume',snap.volume_pct,delta,100)
            if v is None: self._show_temp_cube_status('Громкость неизвестна');return
            self._set_volume_universal(v,relative=True);return
        if self._submit_local('volume_delta',delta) and hasattr(self,'_preview_volume_delta'): self._preview_volume_delta(delta)

    def _set_volume_universal(self, vol_pct, relative=False):
        if not finite(vol_pct):return
        v=max(0,min(100,int(round(vol_pct))))
        if self.cfg.get('user_plugins_enabled') and self.cfg.get('active_plugin_source'): __import__('hud_actions').dispatch_plugin_command(self,'volume',v); return
        if not relative:self._relative_intent.clear()
        if hasattr(self,'remote_mgr') and self.remote_mgr.is_remote_active:
            snap=self.remote_mgr.last_snapshot
            if not snap or snap.connection_state!=ConnectionState.READY or Capability.VOLUME_ABSOLUTE not in snap.capabilities: self._show_temp_cube_status('Громкость недоступна');return
            self.remote_mgr.router.route_volume(percent=v,local_fn=lambda p:None,remote_fn=self._dispatch_browser_volume)
        elif not self._submit_local('volume',v): return
        self._vol_hold=PendingValue.create(self._seek_drag_scope(),v,time.monotonic())
        if hasattr(self,'_apply_volume_widgets'): self._apply_volume_widgets(v); (self._show_volume_badge(v,self._current_volume_badge_label()) if hasattr(self,'_show_volume_badge') else None)

    def _begin_volume_drag(self):
        self._volume_drag_scope=self._seek_drag_scope()

    def _on_vol_released(self):
        scope=self._volume_drag_scope
        self._volume_drag_scope=None
        if scope is None or scope!=self._seek_drag_scope():
            return
        slider=self.sender()
        custom_widgets=getattr(getattr(self,'custom_page',None),'blocks_widgets',{})
        if slider not in (self.vol_slider,self.card_vol_slider,getattr(self,'strip_vol_slider',None)) and slider not in custom_widgets.values():
            return
        self._set_volume_universal(slider.value())

    def _preview_value(self, kind, actual, observed_at=None):
        attr='_seek_hold' if kind=='seek' else '_vol_hold'
        pending=getattr(self,attr,None)
        if pending is None:return actual
        display,pending=pending.display(self._seek_drag_scope(),actual,time.monotonic(),observed_at,
                                        tolerance=1.5 if kind=='seek' else 1.)
        setattr(self,attr,pending)
        return display


    def _gui_heartbeat(self):
        now=time.monotonic()
        self._heartbeat_timings.record(max(0.,now-self._heartbeat_last-.1))
        self._heartbeat_last=now
        if now-self._heartbeat_report>=30:
            self._heartbeat_report=now
            logger.info('Latency window: GUI render [%s]; event-loop lateness [%s]; local queue [%s]; local execution [%s]',
                        self._render_timings.summary(),self._heartbeat_timings.summary(),
                        self._local_transport.queue_timings.summary(),self._local_transport.execution_timings.summary())

    def _sync_state(self):
        if getattr(self,'_shutdown_started',False) or getattr(self,'_render_in_progress',False):return
        self._render_in_progress=True
        started=time.monotonic()
        try:
            self._render_state_tick()
        except Exception as exc:
            # Report unexpected defects; next poll remains live. Never fake media state.
            if started-getattr(self,'_last_render_error_at',-1e9)>=5:
                self._last_render_error_at=started
                safe_failure('GUI state render',exc)
        finally:
            self._render_in_progress=False
            elapsed=time.monotonic()-started
            if hasattr(self,'_render_timings'):self._render_timings.record(elapsed)
            if elapsed>.05 and started-getattr(self,'_last_slow_tick_at',-1e9)>=5:
                self._last_slow_tick_at=started
                logger.warning('GUI state tick %.1f ms',elapsed*1000)


    def closeEvent(self, e):
        if self.cfg.get('close_to_tray', True) and hasattr(self, 'tray_icon') and self.tray_icon and self.tray_icon.isVisible():
            e.ignore()
            self._manual_hide()
            return
        self._on_app_about_to_quit()
        if hasattr(self, 'tray_icon') and self.tray_icon:
            self.tray_icon.hide()
        lw = self.__dict__.get('_lyrics_win')
        if lw is not None: lw.close()
        kr = self.__dict__.get('_karaoke_ribbon')
        if kr is not None: kr.close()
        if getattr(self, '_vol_badge', None) is not None: self._vol_badge.close()
        if hasattr(self, 'hotkey_listener'):
            self.hotkey_listener.stop()
        super().closeEvent(e)
        # The application deliberately disables quit-on-last-window for tray mode.
        # A real close must still end the process after stopping its workers.
        QApplication.instance().quit()


# ─── Entry Point ─────────────────────────────────────────────────────────────

if __name__ == '__main__':
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    install_fast_tooltips(app)
    # One writer/GUI per exact profile, even if the EXE is renamed or copied.
    # Do not terminate or mutate a running instance or a different profile.
    interactive = '--no-modal-errors' not in sys.argv and os.environ.get('NATHUD_NONINTERACTIVE') != '1'
    profile_lock = QLockFile(os.path.realpath(CONFIG_PATH) + '.lock')
    profile_lock.setStaleLockTime(0)
    if not profile_lock.tryLock(0):
        if try_wake_running_instance(CONFIG_PATH):
            logger.info('Existing NatHUD instance woken cleanly')
            sys.exit(0)
        logger.warning('Profile lock active; duplicate NatHUD instance exiting cleanly')
        if interactive and '--no-modal-errors' not in sys.argv:
            from qt_compat.QtWidgets import QMessageBox
            QMessageBox.information(None, 'NatHUD', 'NatHUD is already running for this profile, or the profile is not writable.')
        sys.exit(2)
    try:
        invalid=quarantine_invalid_profile(CONFIG_PATH)
    except OSError as exc:
        safe_failure('Profile recovery failed',exc)
        if interactive:
            from qt_compat.QtWidgets import QMessageBox
            QMessageBox.critical(None,'NatHUD','Profile cannot be read or safely recovered. Original file was not overwritten.')
        profile_lock.unlock();sys.exit(3)
    if invalid is not None:
        logger.warning('Invalid profile quarantined; defaults will be used')
        if interactive:
            from qt_compat.QtWidgets import QMessageBox
            QMessageBox.warning(None,'NatHUD','Invalid profile preserved in a local .invalid file. Defaults will be used. Do not share that file; it may contain private information.')
    _config_writer = ConfigWriter(CONFIG_PATH)
    player = NatHUDWindow()
    try: player._wake_server = SingleInstanceWakeServer(CONFIG_PATH, player._wake_signal.emit)
    except OSError as exc: safe_failure('Wake server init', exc)
    start_in_tray = any(arg in ('--tray', '/minimized', '-tray', '--minimized') for arg in sys.argv)
    if not start_in_tray:
        player.show()
    exit_code=app.exec()
    if getattr(player, '_wake_server', None) is not None: player._wake_server.close()
    _config_writer.close()
    profile_lock.unlock()
    sys.exit(exit_code)
