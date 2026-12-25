"""1-click Diagnostics & Local Players Hub dialog."""
from __future__ import annotations

import os
import shutil
import socket
import sys
from pathlib import Path

from qt_compat.QtCore import Qt, QUrl
from qt_compat.QtGui import QDesktopServices
from qt_compat.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

import browser_bridge
from native_registration import NativeRegistration, RegistrationError
from profile_scope import profile_scope
from taskbar_widget import win11_supported
from ui_locale import dialog_translator


def detect_local_players() -> list[dict]:
    """Detect common local media players installed or available on PATH (no network calls)."""
    candidates = [
        ('Feishin', ('feishin.exe',), [Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'feishin' / 'Feishin.exe']),
        ('VLC', ('vlc.exe',), [Path(r'C:\Program Files\VideoLAN\VLC\vlc.exe'), Path(r'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe')]),
        ('MPC-HC', ('mpc-hc64.exe', 'mpc-hc.exe'), [Path(r'C:\Program Files\MPC-HC\mpc-hc64.exe')]),
        ('MPC-BE', ('mpc-be64.exe', 'mpc-be.exe'), [Path(r'C:\Program Files\MPC-BE x64\mpc-be64.exe')]),
        ('MPV', ('mpv.exe', 'mpvnet.exe'), [Path(r'C:\Program Files\mpv\mpv.exe')]),
        ('Foobar2000', ('foobar2000.exe',), [Path(r'C:\Program Files\foobar2000\foobar2000.exe'), Path(r'C:\Program Files (x86)\foobar2000\foobar2000.exe')]),
        ('Spotify', ('spotify.exe',), [Path(os.environ.get('APPDATA', '')) / 'Spotify' / 'Spotify.exe']),
        ('AIMP', ('aimp.exe',), [Path(r'C:\Program Files\AIMP\AIMP.exe'), Path(r'C:\Program Files (x86)\AIMP\AIMP.exe')]),
    ]
    found = []
    for name, exes, paths in candidates:
        exe_path = next((shutil.which(e) for e in exes if shutil.which(e)), None)
        if not exe_path:
            exe_path = next((str(p) for p in paths if str(p) and p.is_file()), None)
        found.append({'name': name, 'installed': bool(exe_path), 'path': exe_path or ''})
    return found


def _port_open(port: int, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection(('127.0.0.1', int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def collect_diagnostics(controller) -> list[dict]:
    """Return structured health rows for the Diagnostics dialog."""
    t = dialog_translator(controller)
    rows: list[dict] = []
    smtc = getattr(controller, 'smtc', None)
    sessions = smtc.get_available_sessions() if smtc and hasattr(smtc, 'get_available_sessions') else []
    rows.append({
        'key': 'smtc',
        'name': 'Windows SMTC',
        'status': 'ok' if sessions else 'warn',
        'detail': f"{t('Активных сессий')}: {len(sessions)}" if sessions else t('Нет активных медиа-сессий'),
        'action': None,
    })

    feishin_port = int(controller.cfg.get('feishin_remote_port', 4333) or 4333)
    feishin_ok = _port_open(feishin_port)
    rows.append({
        'key': 'feishin',
        'name': f'Feishin Remote (:{feishin_port})',
        'status': 'ok' if feishin_ok else 'off',
        'detail': t('Подключено') if feishin_ok else t('Не отвечает — включите Настройки → Удалённый в Feishin'),
        'action': None if feishin_ok else 'feishin_guide',
    })

    mailbox = browser_bridge.get_mailbox()
    port = browser_bridge.active_port() if hasattr(browser_bridge, 'active_port') else 51839
    rows.append({
        'key': 'bridge',
        'name': f'Browser Bridge (127.0.0.1:{port})',
        'status': 'ok' if mailbox else 'warn',
        'detail': t('Мост активен') if mailbox else t('Мост остановлен'),
        'action': 'start_bridge' if not mailbox else None,
    })

    nmh_status = 'unsupported'
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        base = Path(sys.executable).resolve().parent
        try:
            scope = profile_scope(controller._settings_profile_path(), sys.executable)
            nmh_status = NativeRegistration(base / 'nathud-nmh.exe', scope).status()
        except Exception:
            nmh_status = 'conflict'
    rows.append({
        'key': 'nmh',
        'name': 'Native Messaging Host',
        'status': 'ok' if nmh_status == 'ready' else 'warn',
        'detail': nmh_status,
        'action': 'register_nmh' if nmh_status == 'unconfigured' else None,
    })

    snap = mailbox.snapshot() if mailbox else None
    rows.append({
        'key': 'extension',
        'name': t('Вкладка браузера (Расширение)'),
        'status': 'ok' if snap else 'off',
        'detail': f"{snap.get('site', 'browser')}: {snap.get('title', '')[:40]}" if snap else t('Не привязана'),
        'action': 'open_ext_dir',
    })

    players = detect_local_players()
    installed = [p['name'] for p in players if p['installed']]
    has_bridge_player = any(n in installed for n in ('VLC', 'MPC-HC', 'MPC-BE', 'MPV', 'Foobar2000'))
    rows.append({
        'key': 'local_players',
        'name': t('Локальные плееры ПК'),
        'status': 'ok' if installed else 'off',
        'detail': ', '.join(installed) if installed else t('Не обнаружены'),
        'action': 'connect_vlc' if 'VLC' in installed else ('open_plugins_dir' if has_bridge_player else 'open_devices'),
        'secondary_action': 'open_plugins_dir' if 'VLC' in installed else ('open_devices' if has_bridge_player else None),
    })

    w11_ok = bool(win11_supported())
    w11_detail = t('Доступен') if w11_ok else t('Не поддерживается')
    side = controller.cfg.get('taskbar_widget_side', 'off')
    if w11_ok and side in ('left', 'right'):
        backend = controller.cfg.get('taskbar_widget_backend', 'owned')
        width_mode = controller.cfg.get('taskbar_widget_width_mode', 'fill')
        w11_detail = f"{w11_detail} ({side} · {backend} · {width_mode})"
    rows.append({
        'key': 'taskbar_win11',
        'name': t('Виджет панели задач Win11'),
        'status': 'ok' if w11_ok else 'off',
        'detail': w11_detail,
        'action': None,
    })
    return rows


class DiagnosticsDialog(QDialog):
    """Compact dark diagnostics & 1-click local player hub."""

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self._t = dialog_translator(controller)
        self.setWindowTitle(f"NatHUD — {self._t('Диагностика подключений')}")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(620, 520)
        self.setStyleSheet(
            'QDialog,QScrollArea,QScrollArea>QWidget>QWidget{background:#151925;color:#dce3f5;}'
            'QPushButton{background:#232a3b;color:#e6ecf9;border:1px solid #3b4661;border-radius:4px;padding:5px 10px;}'
            'QPushButton:hover{background:#303b54;border-color:#7aa2f7;}'
        )
        root = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._body = QWidget()
        self._list = QVBoxLayout(self._body)
        self._list.setSpacing(6)
        scroll.setWidget(self._body)
        root.addWidget(scroll, 1)

        bottom = QHBoxLayout()
        btn_refresh = QPushButton(self._t('Обновить'))
        btn_refresh.clicked.connect(self.refresh)
        bottom.addWidget(btn_refresh)
        bottom.addStretch(1)
        btn_close = QPushButton(self._t('Закрыть'))
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)
        self.refresh()

    def refresh(self):
        t = self._t
        while self._list.count():
            item = self._list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        colors = {'ok': '#9ece6a', 'warn': '#e0af68', 'off': '#7884a4'}
        icons = {'ok': '●', 'warn': '▲', 'off': '○'}
        action_labels = {
            'start_bridge': t('Включить мост'),
            'register_nmh': t('Зарегистрировать'),
            'open_ext_dir': t('Папка расширения'),
            'open_plugins_dir': t('Папка плагинов'),
            'open_devices': t('Настроить плееры…'),
            'connect_vlc': t('Подключить VLC автоматически'),
            'feishin_guide': t('Инструкция…'),
        }
        for row in collect_diagnostics(self.controller):
            card = QWidget()
            card.setStyleSheet('background:#1d2333;border:1px solid #2f384e;border-radius:6px;')
            hl = QHBoxLayout(card)
            hl.setContentsMargins(10, 8, 10, 8)
            dot = QLabel(icons.get(row['status'], '○'))
            dot.setStyleSheet(f"color:{colors.get(row['status'], '#7884a4')};font-size:12pt;border:none;")
            hl.addWidget(dot)
            txt = QVBoxLayout()
            title = QLabel(row['name'])
            title.setStyleSheet('font-weight:bold;color:#ffffff;border:none;')
            det = QLabel(row['detail'])
            det.setStyleSheet('color:#9fb0d4;font-size:8.5pt;border:none;')
            det.setWordWrap(True)
            txt.addWidget(title)
            txt.addWidget(det)
            hl.addLayout(txt, 1)
            for key in ('action', 'secondary_action'):
                act = row.get(key)
                if act:
                    b = QPushButton(action_labels[act])
                    b.clicked.connect(lambda _=False, a=act: self._run_action(a))
                    hl.addWidget(b)
            self._list.addWidget(card)
        self._list.addStretch(1)

    def _run_action(self, action: str):
        ctrl = self.controller
        base = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
        if action == 'start_bridge':
            ctrl._start_browser_bridge()
        elif action == 'register_nmh' and sys.platform == 'win32' and getattr(sys, 'frozen', False):
            try:
                scope = profile_scope(ctrl._settings_profile_path(), sys.executable)
                NativeRegistration(base / 'nathud-nmh.exe', scope).enable()
            except (OSError, ValueError, RegistrationError):
                pass
        elif action == 'open_ext_dir':
            ext_dir = base / 'browser_extension'
            if ext_dir.is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(ext_dir)))
        elif action == 'open_plugins_dir':
            plug_dir = base / 'plugins'
            if plug_dir.is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(plug_dir)))
        elif action == 'connect_vlc':
            from vlc_autoconnect import connect_vlc_one_click
            ok, msg = connect_vlc_one_click(ctrl)
            if hasattr(ctrl, '_show_toast'):
                ctrl._show_toast(msg if ok else f'VLC: {msg}')
        elif action == 'open_devices':
            ctrl.cfg['network_media_enabled'] = True
            ctrl._persist_settings()
            ctrl._show_network_device_dialog()
        elif action == 'feishin_guide':
            from hud_dialogs import PlayerSetupGuideDialog
            PlayerSetupGuideDialog(ctrl, port=int(ctrl.cfg.get('feishin_remote_port', 4333) or 4333), initial_tab='feishin').exec()
        self.refresh()


def open_diagnostics_dialog(ctrl):
    dlg = DiagnosticsDialog(ctrl)
    dlg.exec()
