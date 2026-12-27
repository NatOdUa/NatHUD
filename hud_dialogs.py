"""Secondary dialogs. Persistence/autostart are injected by the owning application."""
import os
import threading
from ui_locale import dialog_translator
from qt_compat.QtCore import Qt, QUrl, pyqtSignal
from qt_compat.QtGui import QPixmap, QFont, QColor, QDesktopServices
from qt_compat.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
    QScrollArea, QWidget, QCheckBox, QColorDialog, QSizePolicy, QFormLayout, QSpinBox)
from hud_theme import THEMES, DEFAULT_CUSTOM_THEME
from recovery_version import BUILD_ID
from ui_strings import tr

class NatAboutDialog(QDialog):
    _update_checked = pyqtSignal(object, object)

    def __init__(self, parent=None, lang='ru', icon_path=None, cfg=None):
        super().__init__(parent)
        self.setWindowTitle(tr('about_title', lang))
        self.resize(540, 340)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.lang = lang
        self.cfg = cfg if cfg is not None else {}
        self._update_checked.connect(self._on_update_checked)
        self._init_ui(icon_path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, '_drag_pos'):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def _init_ui(self, icon_path):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background: rgba(18, 20, 32, 0.97);
                border: 1.5px solid rgba(122, 162, 247, 0.45);
                border-radius: 16px;
            }
        """)

        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(24, 20, 24, 20)
        c_layout.setSpacing(13)

        # Header (Icon + Title + Close X)
        hdr = QHBoxLayout()
        hdr.setSpacing(14)

        icon_lbl = QLabel()
        if icon_path and os.path.exists(icon_path):
            pix = QPixmap(icon_path).scaled(58, 58, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            icon_lbl.setPixmap(pix)
        icon_lbl.setStyleSheet("border: none; background: transparent;")
        hdr.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(3)

        title_row = QHBoxLayout()
        title_lbl = QLabel("NatHUD")
        title_lbl.setStyleSheet("font-size: 24px; font-weight: 900; color: #00f2fe; border: none; background: transparent;")
        title_row.addWidget(title_lbl)

        ver_badge = QLabel(BUILD_ID.split()[0])
        ver_badge.setToolTip(BUILD_ID)
        ver_badge.setStyleSheet("""
            font-size: 11px; font-weight: bold; color: #bb9af7;
            background: rgba(187, 154, 247, 0.15);
            border: 1px solid rgba(187, 154, 247, 0.3);
            border-radius: 6px; padding: 2px 7px;
        """)
        title_row.addWidget(ver_badge)
        btn_upd = QPushButton(dialog_translator(self.parentWidget())("Проверить обновления"))
        btn_upd.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_upd.setStyleSheet("QPushButton{font-size:10px;padding:2px 8px;border-radius:6px;background:rgba(122,162,247,0.16);color:#7aa2f7;border:1px solid rgba(122,162,247,0.35);}QPushButton:hover{background:rgba(122,162,247,0.3);color:#fff;}")
        self._btn_upd = btn_upd
        self._btn_upd_label = dialog_translator(self.parentWidget())("Проверить обновления")
        def _check_updates():
            if not btn_upd.isEnabled():
                return
            btn_upd.setEnabled(False)
            btn_upd.setText('...')
            def _worker():
                from update_checker import fetch_latest_release
                try:
                    rel = fetch_latest_release()
                    err = None
                except Exception as exc:
                    rel, err = None, exc
                try:
                    self._update_checked.emit(rel, err)
                except RuntimeError:
                    pass
            threading.Thread(target=_worker, daemon=True).start()
        btn_upd.clicked.connect(_check_updates)
        title_row.addWidget(btn_upd)
        title_row.addStretch()
        title_box.addLayout(title_row)

        sub_lbl = QLabel(tr('about_sub', self.lang))
        sub_lbl.setStyleSheet("font-size: 11px; color: #7aa2f7; border: none; background: transparent;")
        title_box.addWidget(sub_lbl)

        hdr.addLayout(title_box)
        hdr.addStretch()

        btn_close_x = QPushButton("✕")
        btn_close_x.setAccessibleName(dialog_translator(self.parentWidget())("Закрыть"))
        btn_close_x.setFixedSize(28, 28)
        btn_close_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close_x.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #a9b1d6; border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 14px; font-size: 13px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(247, 118, 142, 0.3);
                color: #f7768e; border: 1px solid #f7768e;
            }
        """)
        btn_close_x.clicked.connect(self.close)
        hdr.addWidget(btn_close_x)

        c_layout.addLayout(hdr)

        # Description
        desc_lbl = QLabel(tr('about_desc', self.lang))
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet("font-size: 11px; color: #c0caf5; line-height: 1.4; border: none; background: transparent;")
        c_layout.addWidget(desc_lbl)

        # Dev & Contacts bar
        contacts_frame = QFrame()
        contacts_frame.setStyleSheet("""
            QFrame {
                background: rgba(26, 29, 45, 0.7);
                border: 1px solid rgba(122, 162, 247, 0.25);
                border-radius: 10px;
                padding: 4px;
            }
        """)
        c_row = QHBoxLayout(contacts_frame)
        c_row.setContentsMargins(10, 6, 10, 6)

        dev_info = QLabel(tr('about_author', self.lang))
        dev_info.setCursor(Qt.CursorShape.PointingHandCursor)
        dev_info.setToolTip('https://github.com/NatOdUa/NatHUD')
        dev_info.mousePressEvent = lambda _e: QDesktopServices.openUrl(QUrl('https://github.com/NatOdUa/NatHUD'))
        dev_info.setStyleSheet("font-size: 11px; color: #9aa5ce; border: none; background: transparent;")
        c_row.addWidget(dev_info)
        c_layout.addWidget(contacts_frame)

        # Single authoritative support window; never read legacy wallet config.
        support = QPushButton(tr('about_support', self.lang))
        support.setCursor(Qt.CursorShape.PointingHandCursor)
        support.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.14);
                color: #dce3f5;
                border: 1px solid rgba(122, 162, 247, 0.35);
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(122, 162, 247, 0.26);
                color: #ffffff;
                border-color: #7aa2f7;
            }
        """)
        support.clicked.connect(self._open_support)
        c_layout.addWidget(support)
        c_layout.addStretch()

        # Bottom Close Button
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        btn_close = QPushButton(tr('close', self.lang))
        btn_close.setFixedSize(110, 32)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.08);
                color: #c0caf5; border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 8px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(122, 162, 247, 0.25);
                color: #ffffff; border: 1px solid #7aa2f7;
            }
        """)
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(btn_close)
        c_layout.addLayout(btn_row)

        root_layout.addWidget(container)

    def _on_update_checked(self, rel, err):
        import os
        import tempfile
        from update_checker import (
            compare_versions, detect_install_mode, download_verified_asset,
            fetch_checksums, launch_safe_self_update,
        )
        if hasattr(self, '_btn_upd'):
            self._btn_upd.setEnabled(True)
            self._btn_upd.setText(self._btn_upd_label)
        t = dialog_translator(self.parentWidget())
        if err is not None or not isinstance(rel, dict):
            QMessageBox.warning(self, 'NatHUD', t('Не удалось проверить обновления'))
            return
        cmp_res = compare_versions(BUILD_ID.split()[0], rel.get('tag', ''))
        if cmp_res == 1 and rel.get('url'):
            can_auto = (
                detect_install_mode() == 'installed'
                and bool(rel.get('installer_url'))
                and bool(rel.get('checksums_url'))
                and bool(rel.get('installer_name'))
            )
            box = QMessageBox(self)
            box.setWindowTitle(f"NatHUD — {t('Доступно обновление')}")
            body_preview = (rel.get('body') or '').strip()
            if len(body_preview) > 500:
                body_preview = body_preview[:500].rstrip() + '…'
            box.setText(f"{t('Доступно обновление')}: {rel.get('tag')}\n\n{body_preview}" if body_preview else f"{t('Доступно обновление')}: {rel.get('tag')}")
            btn_auto = box.addButton(t('Обновить сейчас (1 клик)'), QMessageBox.ButtonRole.AcceptRole) if can_auto else None
            btn_web = box.addButton(t('Открыть на GitHub'), QMessageBox.ButtonRole.ActionRole)
            box.addButton(t('Закрыть'), QMessageBox.ButtonRole.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked is btn_web:
                QDesktopServices.openUrl(QUrl(rel['url']))
            elif btn_auto is not None and clicked is btn_auto:
                prog = QDialog(self)
                prog.setWindowTitle('NatHUD')
                pl = QVBoxLayout(prog)
                lbl = QLabel(t('Загрузка и проверка SHA-256…'))
                pl.addWidget(lbl)
                from qt_compat.QtWidgets import QProgressBar
                from qt_compat.QtCore import QTimer
                bar = QProgressBar()
                bar.setRange(0, 100)
                pl.addWidget(bar)
                state = {'path': '', 'err': None}
                def _run():
                    try:
                        sums = fetch_checksums(rel['checksums_url'])
                        exp = sums.get(os.path.basename(rel['installer_name']), '')
                        dest = os.path.join(tempfile.gettempdir(), os.path.basename(rel['installer_name']))
                        def _cb(done, total):
                            if total > 0:
                                pct = min(100, int(done * 100 / total))
                                QTimer.singleShot(0, lambda p=pct: bar.setValue(p))
                        download_verified_asset(rel['installer_url'], dest, exp, progress_cb=_cb)
                        state['path'] = dest
                    except Exception as exc:
                        state['err'] = exc
                    finally:
                        QTimer.singleShot(0, prog.accept)
                threading.Thread(target=_run, daemon=True).start()
                prog.exec()
                if state['err'] is not None or not state['path']:
                    QMessageBox.warning(self, 'NatHUD', f"{t('Ошибка проверки SHA-256')}: {state['err']}")
                    return
                try:
                    from qt_compat.QtWidgets import QApplication
                    launch_safe_self_update(state['path'])
                    QApplication.quit()
                except Exception as exc:
                    QMessageBox.warning(self, 'NatHUD', str(exc))
        elif cmp_res in (0, -1):
            QMessageBox.information(self, 'NatHUD', t('У вас последняя версия'))
        else:
            QMessageBox.information(self, 'NatHUD', rel.get('tag') or '—')

    def _open_support(self):
        from nat_support_dialog import NatSupportDialog
        parent = self.parentWidget()
        dialog = NatSupportDialog(self, self.lang, getattr(parent, 'current_theme', {}),
                                  lambda key: tr(key, self.lang))
        dialog.exec()

POPULAR_APPS = [
    {
        'id': 'tarkov', 'name': 'Escape from Tarkov', 'exe': 'EscapeFromTarkov.exe', 'category': 'games',
        'paths': [r'C:\Battlestate Games\EFT\EscapeFromTarkov.exe', r'D:\Battlestate Games\EFT\EscapeFromTarkov.exe']
    },
    {
        'id': 'cs2', 'name': 'Counter-Strike 2', 'exe': 'cs2.exe', 'category': 'games',
        'paths': [
            r'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe',
            r'D:\SteamLibrary\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe'
        ]
    },
    {
        'id': 'apex', 'name': 'Apex Legends', 'exe': 'r5apex.exe', 'category': 'games',
        'paths': [
            r'C:\Program Files (x86)\Steam\steamapps\common\Apex Legends\r5apex.exe',
            r'D:\SteamLibrary\steamapps\common\Apex Legends\r5apex.exe'
        ]
    },
    {
        'id': 'dota2', 'name': 'Dota 2', 'exe': 'dota2.exe', 'category': 'games',
        'paths': [
            r'C:\Program Files (x86)\Steam\steamapps\common\dota 2 beta\game\bin\win64\dota2.exe',
            r'D:\SteamLibrary\steamapps\common\dota 2 beta\game\bin\win64\dota2.exe'
        ]
    },
    {
        'id': 'rust', 'name': 'Rust', 'exe': 'RustClient.exe', 'category': 'games',
        'paths': [
            r'C:\Program Files (x86)\Steam\steamapps\common\Rust\RustClient.exe',
            r'D:\SteamLibrary\steamapps\common\Rust\RustClient.exe'
        ]
    },
    {
        'id': 'valorant', 'name': 'Valorant', 'exe': 'VALORANT-Win64-Shipping.exe', 'category': 'games',
        'paths': [r'C:\Riot Games\VALORANT\live\ShooterGame\Binaries\Win64\VALORANT-Win64-Shipping.exe']
    },
    {
        'id': 'feishin', 'name': 'Feishin (Navidrome)', 'exe': 'Feishin.exe', 'category': 'players',
        'paths': [r'C:\Program Files\Feishin\Feishin.exe', os.path.expandvars(r'%LOCALAPPDATA%\Programs\feishin\Feishin.exe')]
    },
    {
        'id': 'spotify', 'name': 'Spotify', 'exe': 'Spotify.exe', 'category': 'players',
        'paths': [os.path.expandvars(r'%APPDATA%\Spotify\Spotify.exe'), os.path.expandvars(r'%LOCALAPPDATA%\Programs\Spotify\Spotify.exe')]
    },
    {
        'id': 'deezer', 'name': 'Deezer Desktop', 'exe': 'Deezer.exe', 'category': 'players',
        'paths': [os.path.expandvars(r'%LOCALAPPDATA%\Programs\Deezer\Deezer.exe')]
    },
    {
        'id': 'aimp', 'name': 'AIMP Player', 'exe': 'AIMP.exe', 'category': 'players',
        'paths': [r'C:\Program Files\AIMP\AIMP.exe', r'C:\Program Files (x86)\AIMP\AIMP.exe']
    },
    {
        'id': 'vlc', 'name': 'VLC Media Player', 'exe': 'vlc.exe', 'category': 'players',
        'paths': [r'C:\Program Files\VideoLAN\VLC\vlc.exe', r'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe']
    },
    {
        'id': 'chrome', 'name': 'Google Chrome (YouTube Music)', 'exe': 'chrome.exe', 'category': 'players',
        'paths': [r'C:\Program Files\Google\Chrome\Application\chrome.exe']
    },
    {
        'id': 'edge', 'name': 'Microsoft Edge', 'exe': 'msedge.exe', 'category': 'players',
        'paths': [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe']
    },
    {
        'id': 'firefox', 'name': 'Mozilla Firefox', 'exe': 'firefox.exe', 'category': 'players',
        'paths': [r'C:\Program Files\Mozilla Firefox\firefox.exe']
    }
]

def is_app_installed_on_pc(app_def):
    for p in app_def.get('paths', []):
        if os.path.exists(p):
            return True
    return False

class NatSmartLaunchDialog(QDialog):
    def __init__(self, parent=None, cfg=None, icon_path=None, *, on_save, autostart_get, autostart_set):
        super().__init__(parent)
        self.ui = dialog_translator(parent)
        self.setWindowTitle("NatHUD — Smart Launch & App Triggers")
        self.setFixedSize(560, 690)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.cfg = cfg if cfg is not None else {}
        self.on_save = on_save
        self.autostart_get = autostart_get
        self.autostart_set = autostart_set
        self.trigger_exes = set(self.cfg.get('trigger_apps', ['EscapeFromTarkov.exe', 'cs2.exe', 'Feishin.exe', 'Spotify.exe']))
        self.custom_exes = list(self.cfg.get('custom_trigger_apps', []))
        self.checkboxes = {}
        self._init_ui(icon_path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, '_drag_pos'):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def _init_ui(self, icon_path):
        from qt_compat.QtWidgets import QCheckBox, QFileDialog
        root_l = QVBoxLayout(self)
        root_l.setContentsMargins(10, 10, 10, 10)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background: rgba(18, 20, 32, 0.97);
                border: 1.5px solid rgba(122, 162, 247, 0.45);
                border-radius: 16px;
            }
        """)

        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(22, 18, 22, 18)
        c_layout.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(12)

        icon_lbl = QLabel()
        if icon_path and os.path.exists(icon_path):
            pix = QPixmap(icon_path).scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            icon_lbl.setPixmap(pix)
        icon_lbl.setStyleSheet("border: none; background: transparent;")
        hdr.addWidget(icon_lbl)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)

        title_row = QHBoxLayout()
        t_lbl = QLabel(self.ui("Автозапуск и триггеры"))
        t_lbl.setStyleSheet("font-size: 20px; font-weight: 900; color: #00f2fe; border: none; background: transparent;")
        title_row.addWidget(t_lbl)

        b_smart = QLabel("Smart Watchdog")
        b_smart.setStyleSheet("""
            font-size: 10px; font-weight: bold; color: #bb9af7;
            background: rgba(187, 154, 247, 0.15);
            border: 1px solid rgba(187, 154, 247, 0.3);
            border-radius: 5px; padding: 2px 6px;
        """)
        title_row.addWidget(b_smart)
        title_row.addStretch()
        t_box.addLayout(title_row)

        sub_lbl = QLabel(self.ui("Запуск с Windows и умный показ при старте игр и плееров"))
        sub_lbl.setStyleSheet("font-size: 11px; color: #7aa2f7; border: none; background: transparent;")
        t_box.addWidget(sub_lbl)

        hdr.addLayout(t_box)
        hdr.addStretch()

        btn_close_x = QPushButton("✕")
        btn_close_x.setAccessibleName(dialog_translator(self.parentWidget())("Закрыть"))
        btn_close_x.setFixedSize(28, 28)
        btn_close_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close_x.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #a9b1d6; border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 14px; font-size: 13px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(247, 118, 142, 0.3);
                color: #f7768e; border: 1px solid #f7768e;
            }
        """)
        btn_close_x.clicked.connect(self.close)
        hdr.addWidget(btn_close_x)

        c_layout.addLayout(hdr)

        # General Autostart Card
        gen_card = QFrame()
        gen_card.setStyleSheet("""
            QFrame {
                background: rgba(26, 29, 45, 0.7);
                border: 1px solid rgba(122, 162, 247, 0.25);
                border-radius: 10px;
                padding: 4px;
            }
        """)
        gc_layout = QVBoxLayout(gen_card)
        gc_layout.setContentsMargins(12, 8, 12, 8)
        gc_layout.setSpacing(6)

        self.cb_win = QCheckBox(self.ui("🚀 Запускать NatHUD при старте Windows (в системный трей)"))
        self.cb_win.setChecked(self.autostart_get())
        self.cb_win.setStyleSheet("font-size: 12px; font-weight: bold; color: #ffffff; border: none; background: transparent;")
        gc_layout.addWidget(self.cb_win)

        self.cb_auto_show = QCheckBox(self.ui("⚡ Авто-показ: разворачивать оверлей при старте любой выбранной программы"))
        self.cb_auto_show.setChecked(self.cfg.get('smart_autolaunch_enabled', True))
        self.cb_auto_show.setStyleSheet("font-size: 11px; color: #00f2fe; border: none; background: transparent;")
        gc_layout.addWidget(self.cb_auto_show)

        self.cb_auto_hide = QCheckBox(self.ui("👁 Авто-скрытие: сворачивать обратно в трей при закрытии всех программ"))
        self.cb_auto_hide.setChecked(self.cfg.get('smart_autohide_enabled', False))
        self.cb_auto_hide.setStyleSheet("font-size: 11px; color: #a9b1d6; border: none; background: transparent;")
        gc_layout.addWidget(self.cb_auto_hide)

        c_layout.addWidget(gen_card)

        # Scroll area for Popular Apps & Custom Apps
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical {
                border: none; background: rgba(0, 0, 0, 0.2); width: 6px; border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: rgba(122, 162, 247, 0.4); border-radius: 3px;
            }
        """)

        s_content = QWidget()
        s_content.setStyleSheet("background: transparent;")
        sc_layout = QVBoxLayout(s_content)
        sc_layout.setContentsMargins(0, 0, 4, 0)
        sc_layout.setSpacing(10)

        # 1. Games Section
        g_hdr = QLabel(self.ui("🎮 Игры (Авто-оверлей в рейдах и матчах):"))
        g_hdr.setStyleSheet("font-size: 12px; font-weight: bold; color: #f7768e; border: none; background: transparent;")
        sc_layout.addWidget(g_hdr)

        games = [a for a in POPULAR_APPS if a['category'] == 'games']
        for g in games:
            card = self._create_app_row(g)
            sc_layout.addWidget(card)

        # 2. Players Section
        p_hdr = QLabel(self.ui("🎧 Музыкальные плееры и браузеры:"))
        p_hdr.setStyleSheet("font-size: 12px; font-weight: bold; color: #7aa2f7; border: none; background: transparent; margin-top: 6px;")
        sc_layout.addWidget(p_hdr)

        players = [a for a in POPULAR_APPS if a['category'] == 'players']
        for p in players:
            card = self._create_app_row(p)
            sc_layout.addWidget(card)

        # 3. Custom Apps Section
        c_hdr = QLabel(self.ui("📁 Свои программы (.exe, добавленные вручную):"))
        c_hdr.setStyleSheet("font-size: 12px; font-weight: bold; color: #e0af68; border: none; background: transparent; margin-top: 6px;")
        sc_layout.addWidget(c_hdr)

        self.custom_container = QVBoxLayout()
        self.custom_container.setSpacing(6)
        self._refresh_custom_rows()
        sc_layout.addLayout(self.custom_container)

        btn_add_exe = QPushButton(self.ui("➕ Добавить свой .exe с компьютера..."))
        btn_add_exe.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add_exe.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.12);
                color: #7aa2f7; border: 1px dashed rgba(122, 162, 247, 0.4);
                border-radius: 8px; padding: 7px; font-size: 11px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(0, 242, 254, 0.2);
                color: #00f2fe; border: 1px solid #00f2fe;
            }
        """)
        btn_add_exe.clicked.connect(self._browse_custom_exe)
        sc_layout.addWidget(btn_add_exe)

        scroll.setWidget(s_content)
        c_layout.addWidget(scroll, stretch=1)

        # Bottom Buttons
        b_row = QHBoxLayout()
        b_row.addStretch()

        btn_cancel = QPushButton(self.ui("Отмена"))
        btn_cancel.setFixedSize(90, 32)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #a9b1d6; border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 8px; font-size: 12px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.12); color: #ffffff;
            }
        """)
        btn_cancel.clicked.connect(self.close)
        b_row.addWidget(btn_cancel)

        btn_save = QPushButton(self.ui("Сохранить"))
        btn_save.setFixedSize(115, 32)
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.setStyleSheet("""
            QPushButton {
                background: rgba(0, 242, 254, 0.2);
                color: #00f2fe; border: 1px solid #00f2fe;
                border-radius: 8px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(0, 242, 254, 0.35); color: #ffffff;
            }
        """)
        btn_save.clicked.connect(self._save_settings)
        b_row.addWidget(btn_save)

        c_layout.addLayout(b_row)
        root_l.addWidget(container)

    def _create_app_row(self, app_def):
        from qt_compat.QtWidgets import QCheckBox
        f = QFrame()
        f.setStyleSheet("""
            QFrame {
                background: rgba(26, 29, 45, 0.8);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 8px;
            }
            QFrame:hover {
                border: 1px solid rgba(122, 162, 247, 0.35);
            }
        """)
        fl = QHBoxLayout(f)
        fl.setContentsMargins(10, 6, 10, 6)
        fl.setSpacing(10)

        cb = QCheckBox(app_def['name'])
        cb.setChecked(app_def['exe'].lower() in [x.lower() for x in self.trigger_exes])
        cb.setStyleSheet("font-size: 12px; font-weight: bold; color: #ffffff; border: none; background: transparent;")
        self.checkboxes[app_def['exe']] = cb
        fl.addWidget(cb, stretch=1)

        exe_lbl = QLabel(app_def['exe'])
        exe_lbl.setStyleSheet("font-size: 10px; color: #7aa2f7; font-family: Consolas, monospace; border: none; background: transparent;")
        fl.addWidget(exe_lbl)

        installed = is_app_installed_on_pc(app_def)
        badge = QLabel(self.ui("🟢 Установлено" if installed else "⚪ Не найдено"))
        b_col = "#9ece6a" if installed else "#565f89"
        badge.setStyleSheet(f"""
            font-size: 9px; font-weight: bold; color: {b_col};
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid {b_col}44;
            border-radius: 4px; padding: 2px 6px;
        """)
        fl.addWidget(badge)
        return f

    def _refresh_custom_rows(self):
        from qt_compat.QtWidgets import QCheckBox
        while self.custom_container.count():
            item = self.custom_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self.custom_exes:
            empty_lbl = QLabel(self.ui("Нет добавленных файлов (нажмите кнопку ниже, чтобы выбрать любой .exe)"))
            empty_lbl.setStyleSheet("font-size: 10px; color: #565f89; font-style: italic; border: none; background: transparent;")
            self.custom_container.addWidget(empty_lbl)
            return

        for path in self.custom_exes:
            base_name = os.path.basename(path)
            f = QFrame()
            f.setStyleSheet("""
                QFrame {
                    background: rgba(26, 29, 45, 0.8);
                    border: 1px solid rgba(224, 175, 104, 0.25);
                    border-radius: 8px;
                }
            """)
            fl = QHBoxLayout(f)
            fl.setContentsMargins(10, 6, 10, 6)
            fl.setSpacing(8)

            cb = QCheckBox(base_name)
            cb.setChecked(True)
            cb.setStyleSheet("font-size: 12px; font-weight: bold; color: #ffffff; border: none; background: transparent;")
            self.checkboxes[base_name] = cb
            fl.addWidget(cb, stretch=1)

            p_lbl = QLabel(path)
            p_lbl.setStyleSheet("font-size: 9px; color: #7aa2f7; font-family: Consolas, monospace; border: none; background: transparent;")
            fl.addWidget(p_lbl)

            btn_del = QPushButton("✕")
            btn_del.setAccessibleName(self.ui("Удалить"))
            btn_del.setAccessibleDescription(path)
            btn_del.setFixedSize(22, 22)
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.setStyleSheet("""
                QPushButton {
                    background: rgba(247, 118, 142, 0.15); color: #f7768e;
                    border: 1px solid rgba(247, 118, 142, 0.3); border-radius: 4px; font-weight: bold;
                }
                QPushButton:hover {
                    background: rgba(247, 118, 142, 0.35); color: #ffffff;
                }
            """)

            def make_del_fn(p):
                def _do_del():
                    if p in self.custom_exes:
                        self.custom_exes.remove(p)
                        self._refresh_custom_rows()
                return _do_del

            btn_del.clicked.connect(make_del_fn(path))
            fl.addWidget(btn_del)

            self.custom_container.addWidget(f)

    def _browse_custom_exe(self):
        from qt_compat.QtWidgets import QFileDialog
        fpath, _ = QFileDialog.getOpenFileName(self, self.ui("Выберите исполняемый файл игры или плеера"), "", self.ui("Исполняемые файлы (*.exe);;Все файлы (*.*)"))
        if fpath and fpath not in self.custom_exes:
            self.custom_exes.append(fpath)
            self._refresh_custom_rows()

    def _save_settings(self):
        selected = []
        for exe, cb in self.checkboxes.items():
            if cb.isChecked():
                selected.append(exe)

        self.autostart_set(self.cb_win.isChecked())
        self.cfg['autostart_with_windows'] = self.cb_win.isChecked()
        self.cfg['smart_autolaunch_enabled'] = self.cb_auto_show.isChecked()
        self.cfg['smart_autohide_enabled'] = self.cb_auto_hide.isChecked()
        self.cfg['trigger_apps'] = selected
        self.cfg['custom_trigger_apps'] = self.custom_exes
        self.on_save(self.cfg)
        self.accept()

class NatButtonConfigDialog(QDialog):
    def __init__(self, parent=None, cfg=None, icon_path=None, *, on_save):
        super().__init__(parent)
        self.ui = dialog_translator(parent)
        self.setWindowTitle(self.ui("NatHUD — Настройка кнопок"))
        self.setFixedSize(540, 660)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.cfg = cfg if cfg is not None else {}
        self.on_save = on_save
        self.parent_hud = parent
        self.checkboxes = {}
        self._updating_checks = False
        self._init_ui(icon_path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, '_drag_pos'):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def _init_ui(self, icon_path):
        from qt_compat.QtWidgets import (QCheckBox, QRadioButton, QButtonGroup,
                                     QScrollArea, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton)
        root_l = QVBoxLayout(self)
        root_l.setContentsMargins(10, 10, 10, 10)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background: rgba(18, 20, 32, 0.98);
                border: 1.5px solid rgba(122, 162, 247, 0.45);
                border-radius: 16px;
            }
        """)

        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(20, 16, 20, 16)
        c_layout.setSpacing(10)

        # 1. Header
        hdr = QHBoxLayout()
        hdr.setSpacing(12)

        icon_lbl = QLabel()
        if icon_path and os.path.exists(icon_path):
            pix = QPixmap(icon_path).scaled(46, 46, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            icon_lbl.setPixmap(pix)
        icon_lbl.setStyleSheet("border: none; background: transparent;")
        hdr.addWidget(icon_lbl)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)

        title_row = QHBoxLayout()
        t_lbl = QLabel(self.ui("Настройка кнопок"))
        t_lbl.setStyleSheet("font-size: 19px; font-weight: 900; color: #00f2fe; border: none; background: transparent;")
        title_row.addWidget(t_lbl)

        b_tag = QLabel("UI Customization")
        b_tag.setStyleSheet("""
            font-size: 10px; font-weight: bold; color: #bb9af7;
            background: rgba(187, 154, 247, 0.15);
            border: 1px solid rgba(187, 154, 247, 0.3);
            border-radius: 5px; padding: 2px 6px;
        """)
        title_row.addWidget(b_tag)
        title_row.addStretch()
        t_box.addLayout(title_row)

        sub_lbl = QLabel(self.ui("Пресеты набора кнопок и гибкое управление отображением"))
        sub_lbl.setStyleSheet("font-size: 11px; color: #7aa2f7; border: none; background: transparent;")
        t_box.addWidget(sub_lbl)

        hdr.addLayout(t_box)
        hdr.addStretch()

        btn_close_x = QPushButton("✕")
        btn_close_x.setAccessibleName(dialog_translator(self.parentWidget())("Закрыть"))
        btn_close_x.setFixedSize(28, 28)
        btn_close_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close_x.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #a9b1d6; border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 14px; font-size: 13px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(247, 118, 142, 0.3);
                color: #f7768e; border: 1px solid #f7768e;
            }
        """)
        btn_close_x.clicked.connect(self.close)
        hdr.addWidget(btn_close_x)
        c_layout.addLayout(hdr)

        # 2. Presets Card
        preset_card = QFrame()
        preset_card.setStyleSheet("""
            QFrame {
                background: rgba(26, 29, 45, 0.7);
                border: 1px solid rgba(122, 162, 247, 0.25);
                border-radius: 10px;
                padding: 4px;
            }
        """)
        p_layout = QVBoxLayout(preset_card)
        p_layout.setContentsMargins(12, 8, 12, 8)
        p_layout.setSpacing(6)

        p_title = QLabel(self.ui("Быстрые пресеты:"))
        p_title.setStyleSheet("font-size: 12px; font-weight: bold; color: #00f2fe; border: none; background: transparent;")
        p_layout.addWidget(p_title)

        self.preset_group = QButtonGroup(self)

        self.rb_must_have = QRadioButton(self.ui("⚡ Только мастхэв (Play / Стрелки / Прогресс / Звук)"))
        self.rb_must_have.setStyleSheet("font-size: 11px; font-weight: bold; color: #ffffff; border: none; background: transparent;")
        p_layout.addWidget(self.rb_must_have)
        self.preset_group.addButton(self.rb_must_have, 1)

        desc_must = QLabel(self.ui("   ↳ Максимум места названию трека. Скрывает повтор, лайк, текст, скорость и бейдж."))
        desc_must.setStyleSheet("font-size: 10px; color: #a9b1d6; border: none; background: transparent;")
        p_layout.addWidget(desc_must)

        self.rb_balanced = QRadioButton(self.ui("🎯 Адаптивный баланс (Рекомендуемый / По умолчанию)"))
        self.rb_balanced.setStyleSheet("font-size: 11px; font-weight: bold; color: #7aa2f7; border: none; background: transparent;")
        p_layout.addWidget(self.rb_balanced)
        self.preset_group.addButton(self.rb_balanced, 2)

        desc_bal = QLabel(self.ui("   ↳ Все кнопки доступны. При уменьшении окна плеер сам умно скрывает их по приоритету."))
        desc_bal.setStyleSheet("font-size: 10px; color: #a9b1d6; border: none; background: transparent;")
        p_layout.addWidget(desc_bal)

        self.rb_full = QRadioButton(self.ui("🎛️ Все кнопки (Full — показывать максимум)"))
        self.rb_full.setStyleSheet("font-size: 11px; font-weight: bold; color: #bb9af7; border: none; background: transparent;")
        self.rb_full.hide()  # legacy alias now identical to balanced; no corner overlays
        self.preset_group.addButton(self.rb_full, 3)

        self.rb_custom = QRadioButton(self.ui("🛠️ Пользовательский набор (Ручной выбор)"))
        self.rb_custom.setStyleSheet("font-size: 11px; color: #e0af68; border: none; background: transparent;")
        p_layout.addWidget(self.rb_custom)
        self.preset_group.addButton(self.rb_custom, 4)

        c_layout.addWidget(preset_card)

        # 3. Individual Button Toggles (Checkboxes Card)
        btn_card = QFrame()
        btn_card.setStyleSheet("""
            QFrame {
                background: rgba(22, 24, 38, 0.6);
                border: 1px solid rgba(122, 162, 247, 0.2);
                border-radius: 10px;
            }
        """)
        b_layout = QVBoxLayout(btn_card)
        b_layout.setContentsMargins(12, 8, 12, 8)
        b_layout.setSpacing(4)

        b_title = QLabel(self.ui("Включение конкретных элементов:"))
        b_title.setStyleSheet("font-size: 12px; font-weight: bold; color: #00f2fe; border: none; background: transparent;")
        b_layout.addWidget(b_title)

        items = [
            ("btn_visible_repeat", "🔁 Кнопка режима повтора (Repeat)", "Переключение: выкл / трек / плейлист"),
            ("btn_visible_ab", "🔁 Кнопка повтора A–B", "Цикл отрезка внутри трека или видео"),
            ("btn_visible_star", "⭐ Кнопка избранного (Лайк)", "Лайк в активном плеере или отметка трека"),
            ("btn_visible_dislike", "👎 Дизлайк / Оценка 1★", "Оценка 1★ в Feishin/Navidrome или дизлайк в YouTube / YTM / Deezer"),
            ("btn_visible_lyrics", "📜 Кнопка текста песни", "Вызов окна с текстом и субтитрами"),
            ("btn_visible_speed", "⚡ Кнопка скорости воспроизведения", "Вызов панели смены скорости 0.5x–2.0x"),
            ("btn_visible_vol", "🔊 Ползунок и процент громкости", "Горизонтальный слайдер звука"),
            ("btn_visible_mixer", "🎚 Кнопка микшера громкости", "Открывает WASAPI-микшер (если включён в Настройках)"),
            ("btn_visible_source", "🎵 Бейдж активного источника", "Пилл с логотипом активного плеера"),
            ("btn_visible_cover", "🖼 Обложка альбома", "Квадратная обложка в широком режиме и карточке"),
            ("btn_visible_help", "❓ Кнопка шпаргалки клавиш (?)", "Быстрый список актуальных жестов мыши и хоткеев"),
        ]

        for key, text, subtext in items:
            row = QVBoxLayout()
            row.setSpacing(1)
            cb = QCheckBox(self.ui(text))
            cb.setStyleSheet("font-size: 11px; color: #ffffff; border: none; background: transparent;")
            val = self.cfg.get(key, False if key in ('show_cube_corner_buttons', 'btn_visible_dislike') else True)
            cb.setChecked(val)
            cb.stateChanged.connect(self._on_checkbox_changed)
            self.checkboxes[key] = cb
            row.addWidget(cb)

            sub = QLabel("     ↳ " + self.ui(subtext))
            sub.setStyleSheet("font-size: 9px; color: #565f89; border: none; background: transparent;")
            row.addWidget(sub)
            b_layout.addLayout(row)

        c_layout.addWidget(btn_card)

        # 4. Priority Flow Banner
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background: rgba(187, 154, 247, 0.08);
                border: 1px dashed rgba(187, 154, 247, 0.35);
                border-radius: 8px;
                padding: 6px;
            }
        """)
        if_l = QVBoxLayout(info_frame)
        if_l.setContentsMargins(8, 4, 8, 4)
        if_l.setSpacing(2)

        lbl_p_title = QLabel(self.ui("📉 Умный приоритет скрытия при сжатии окна:"))
        lbl_p_title.setStyleSheet("font-size: 10px; font-weight: bold; color: #bb9af7; border: none; background: transparent;")
        if_l.addWidget(lbl_p_title)

        lbl_p_flow = QLabel(self.ui("1. Скорость ➔ 2. Звук ➔ 3. Текст ➔ 4. Бейдж ➔ 5. Повтор ➔ 6. Лайк ➔ 7. Обложка ➔ 8. Стрелки ➔ ⏯ Play (всегда)"))
        lbl_p_flow.setStyleSheet("font-size: 9px; color: #a9b1d6; border: none; background: transparent;")
        if_l.addWidget(lbl_p_flow)
        c_layout.addWidget(info_frame)

        # 5. Bottom Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        btn_reset = QPushButton(self.ui("🔄 Сброс (Баланс)"))
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06); color: #a9b1d6;
                border: 1px solid rgba(255, 255, 255, 0.15); border-radius: 8px;
                padding: 7px 14px; font-size: 11px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.12); color: #ffffff;
            }
        """)
        btn_reset.clicked.connect(self._reset_defaults)
        btn_row.addWidget(btn_reset)

        btn_row.addStretch()

        btn_cancel = QPushButton(self.ui("Отмена"))
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background: transparent; color: #7aa2f7;
                border: 1px solid rgba(122, 162, 247, 0.3); border-radius: 8px;
                padding: 7px 14px; font-size: 11px;
            }
            QPushButton:hover {
                background: rgba(122, 162, 247, 0.1); color: #ffffff;
            }
        """)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton(self.ui("✓ Применить"))
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7aa2f7, stop:1 #00f2fe);
                color: #0d0f18; border: none; border-radius: 8px;
                padding: 7px 18px; font-size: 11px; font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #89b4fa, stop:1 #38bdf8);
            }
        """)
        btn_save.clicked.connect(self._save_settings)
        btn_row.addWidget(btn_save)

        c_layout.addLayout(btn_row)
        root_l.addWidget(container)

        self.preset_group.buttonClicked.connect(self._on_preset_clicked)
        self._sync_radios_from_current()

    def _on_preset_clicked(self, btn):
        self._updating_checks = True
        try:
            if btn == self.rb_must_have:
                for k in ["btn_visible_repeat", "btn_visible_ab", "btn_visible_star", "btn_visible_lyrics", "btn_visible_speed", "btn_visible_source", "btn_visible_help", "show_cube_corner_buttons"]:
                    if k in self.checkboxes: self.checkboxes[k].setChecked(False)
                for k in ["btn_visible_vol", "btn_visible_cover"]:
                    if k in self.checkboxes: self.checkboxes[k].setChecked(True)
            elif btn == self.rb_balanced:
                for k in ["btn_visible_repeat", "btn_visible_ab", "btn_visible_star", "btn_visible_lyrics", "btn_visible_speed", "btn_visible_source", "btn_visible_vol", "btn_visible_cover", "btn_visible_help"]:
                    if k in self.checkboxes: self.checkboxes[k].setChecked(True)
                if "show_cube_corner_buttons" in self.checkboxes:
                    self.checkboxes["show_cube_corner_buttons"].setChecked(False)
            elif btn == self.rb_full:
                for k in self.checkboxes.values():
                    k.setChecked(True)
        finally:
            self._updating_checks = False

    def _on_checkbox_changed(self):
        if getattr(self, '_updating_checks', False):
            return
        self._sync_radios_from_checkboxes()

    def _sync_radios_from_checkboxes(self):
        is_must = (not self.checkboxes.get('btn_visible_repeat', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_ab', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_star', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_lyrics', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_speed', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_source', QCheckBox()).isChecked() and
                   not self.checkboxes.get('btn_visible_help', QCheckBox()).isChecked() and
                   not self.checkboxes.get('show_cube_corner_buttons', QCheckBox()).isChecked() and
                   self.checkboxes.get('btn_visible_vol', QCheckBox()).isChecked() and
                   self.checkboxes.get('btn_visible_cover', QCheckBox()).isChecked())

        is_bal = (self.checkboxes.get('btn_visible_repeat', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_ab', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_star', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_lyrics', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_speed', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_source', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_vol', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_cover', QCheckBox()).isChecked() and
                  self.checkboxes.get('btn_visible_help', QCheckBox()).isChecked() and
                  not self.checkboxes.get('show_cube_corner_buttons', QCheckBox()).isChecked())

        is_full = all(cb.isChecked() for cb in self.checkboxes.values())

        self._updating_checks = True
        try:
            if is_must:
                self.rb_must_have.setChecked(True)
            elif is_bal:
                self.rb_balanced.setChecked(True)
            elif is_full:
                self.rb_full.setChecked(True)
            else:
                self.rb_custom.setChecked(True)
        finally:
            self._updating_checks = False

    def _sync_radios_from_current(self):
        cur_preset = self.cfg.get('ui_preset', 'balanced')
        if cur_preset == 'must_have':
            self.rb_must_have.setChecked(True)
        elif cur_preset == 'full':
            self.rb_balanced.setChecked(True)
        elif cur_preset == 'custom':
            self.rb_custom.setChecked(True)
        else:
            self.rb_balanced.setChecked(True)
        self._sync_radios_from_checkboxes()

    def _reset_defaults(self):
        self.rb_balanced.setChecked(True)
        self._on_preset_clicked(self.rb_balanced)

    def _save_settings(self):
        for k, cb in self.checkboxes.items():
            self.cfg[k] = cb.isChecked()

        if self.rb_must_have.isChecked():
            self.cfg['ui_preset'] = 'must_have'
        elif self.rb_balanced.isChecked():
            self.cfg['ui_preset'] = 'balanced'
        elif self.rb_full.isChecked():
            self.cfg['ui_preset'] = 'full'
        else:
            self.cfg['ui_preset'] = 'custom'

        self.on_save(self.cfg)
        self.accept()

def color_luminance(hex_color):
    try:
        c = QColor(hex_color)
        return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    except Exception:
        return 0

CUSTOM_THEME_FIELDS = [
    ('bg', 'Фон окна (Background)'),
    ('surface', 'Карточка и списки (Surface)'),
    ('border', 'Рамка окна (Border)'),
    ('accent', 'Главный акцент / Play (Accent)'),
    ('accent_sec', 'Вторичный акцент / Прогресс (Sec Accent)'),
    ('text', 'Основной текст (Text Main)'),
    ('text_muted', 'Приглушенный текст (Muted Text)'),
    ('btn_bg', 'Кнопки: Фон (Button BG)'),
    ('btn_border', 'Кнопки: Рамка (Button Border)'),
    ('play_text', 'Символ Play (Play Text/Icon)')
]

class CustomThemeDialog(QDialog):
    def __init__(self, parent_player=None, current_custom_theme=None):
        super().__init__(parent_player)
        self.ui = dialog_translator(parent_player)
        self.player = parent_player
        self.theme_data = dict(current_custom_theme or {})
        self.setWindowTitle(self.ui("🎨 Настройка пользовательской темы"))
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
        self.setMinimumSize(460, 490)
        self.resize(480, 500)

        t = self.theme_data
        bg = t.get('bg', '#14141e')
        border = t.get('border', '#2c2e47')
        surface = t.get('surface', '#1b1c2b')
        text = t.get('text', '#e1e2ec')
        text_muted = t.get('text_muted', '#6b728d')
        accent = t.get('accent', '#64b5f6')

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {text};
                font-family: 'Segoe UI', -apple-system, sans-serif;
            }}
            QLabel {{
                color: {text};
                font-size: 11px;
            }}
            QPushButton.ActionBtn {{
                background-color: {surface};
                color: {text};
                border: 1px solid {border};
                border-radius: 5px;
                padding: 6px 10px;
                font-weight: bold;
                font-size: 11px;
            }}
            QPushButton.ActionBtn:hover {{
                border-color: {accent};
                background-color: #26283b;
            }}
            QPushButton#SaveThemeBtn {{
                background-color: {accent};
                color: #0c0d14;
                border: none;
            }}
            QPushButton#SaveThemeBtn:hover {{
                background-color: #89b4fa;
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        hdr = QLabel(self.ui("<b>Палитра цветов темы</b>"))
        hdr.setFont(QFont("Segoe UI", 10))
        layout.addWidget(hdr)

        desc = QLabel(self.ui("Нажимайте на цветные кнопки для выбора цвета с пипеткой. Изменения видны на плеере в реальном времени!"))
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {text_muted}; font-size: 10px;")
        layout.addWidget(desc)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(2, 4, 2, 4)
        c_layout.setSpacing(6)

        self.buttons = {}

        for key, title in CUSTOM_THEME_FIELDS:
            row = QHBoxLayout()
            row.setSpacing(8)

            lbl = QLabel(self.ui(title))
            lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            row.addWidget(lbl)

            cur_color = self.theme_data.get(key, '#888888')
            btn = QPushButton(cur_color)
            btn.setAccessibleName(self.ui(title))
            self._style_color_btn(btn, cur_color)
            btn.clicked.connect(lambda checked, k=key, b=btn: self._pick_color(k, b))
            self.buttons[key] = btn
            row.addWidget(btn)

            c_layout.addLayout(row)

        scroll.setWidget(container)
        layout.addWidget(scroll)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        reset_btn = QPushButton(self.ui("Сбросить"))
        reset_btn.setProperty("class", "ActionBtn")
        reset_btn.setToolTip(self.ui("Вернуть стандартную палитру Custom"))
        reset_btn.clicked.connect(self._reset_defaults)
        btn_box.addWidget(reset_btn)

        copy_code_btn = QPushButton("📋")
        copy_code_btn.setProperty("class", "ActionBtn")
        copy_code_btn.setFixedWidth(34)
        copy_code_btn.setToolTip(self.ui("📋 Скопировать код темы"))
        copy_code_btn.setAccessibleName(self.ui("📋 Скопировать код темы"))
        copy_code_btn.clicked.connect(self._copy_share_code)
        btn_box.addWidget(copy_code_btn)

        paste_code_btn = QPushButton("📥")
        paste_code_btn.setProperty("class", "ActionBtn")
        paste_code_btn.setFixedWidth(34)
        paste_code_btn.setToolTip(self.ui("📥 Вставить код темы…"))
        paste_code_btn.setAccessibleName(self.ui("📥 Вставить код темы…"))
        paste_code_btn.clicked.connect(self._paste_share_code)
        btn_box.addWidget(paste_code_btn)

        btn_box.addStretch()

        cancel_btn = QPushButton(self.ui("Отмена"))
        cancel_btn.setProperty("class", "ActionBtn")
        cancel_btn.clicked.connect(self._on_cancel)
        btn_box.addWidget(cancel_btn)

        save_btn = QPushButton(self.ui("💾 Применить и сохранить"))
        save_btn.setObjectName("SaveThemeBtn")
        save_btn.setProperty("class", "ActionBtn")
        save_btn.clicked.connect(self._save_and_apply)
        btn_box.addWidget(save_btn)

        layout.addLayout(btn_box)

    def _style_color_btn(self, btn, hex_color):
        lum = color_luminance(hex_color)
        text_color = "#000000" if lum > 130 else "#ffffff"
        btn.setText(hex_color.upper())
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {hex_color};
                color: {text_color};
                border: 1px solid rgba(255, 255, 255, 0.25);
                border-radius: 4px;
                padding: 4px 8px;
                font-family: monospace;
                font-weight: bold;
                font-size: 11px;
                min-width: 75px;
            }}
        """)

    def _pick_color(self, key, btn):
        cur_hex = self.theme_data.get(key, '#888888')
        c = QColorDialog.getColor(QColor(cur_hex), self, self.ui(f"Выбор цвета: {key}"))
        if c.isValid():
            new_hex = c.name().lower()
            self.theme_data[key] = new_hex
            self._style_color_btn(btn, new_hex)
            if self.player and hasattr(self.player, 'preview_theme_dict'):
                self.player.preview_theme_dict(self.theme_data)

    def _reset_defaults(self):
        self.theme_data = dict(DEFAULT_CUSTOM_THEME)
        for key, btn in self.buttons.items():
            self._style_color_btn(btn, self.theme_data.get(key, '#888888'))
        if self.player and hasattr(self.player, 'preview_theme_dict'):
            self.player.preview_theme_dict(self.theme_data)

    def _on_cancel(self):
        if self.player and hasattr(self.player, 'apply_theme'):
            self.player.apply_theme(self.player.current_theme_key)
        self.reject()

    def _copy_share_code(self):
        from qt_compat.QtWidgets import QApplication
        from hud_extras import encode_share_code
        payload = {'name': str(self.theme_data.get('name') or 'Custom')[:40]}
        for k, dv in DEFAULT_CUSTOM_THEME.items():
            if k == 'name':
                continue
            v = str(self.theme_data.get(k) or dv).strip()
            payload[k] = v if v.startswith('#') and len(v) == 7 else dv
        code = encode_share_code('theme', payload)
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(code)
        QMessageBox.information(self, 'NatHUD', self.ui('Код темы скопирован в буфер'))

    def _paste_share_code(self):
        from qt_compat.QtWidgets import QInputDialog
        from hud_extras import decode_share_code
        text, ok = QInputDialog.getText(self, 'NatHUD', self.ui('Вставьте код NATHUD1:...:'))
        if not ok or not (text or '').strip():
            return
        try:
            kind, data = decode_share_code(text)
            if kind != 'theme':
                raise ValueError('Not a theme code')
        except Exception:
            QMessageBox.warning(self, 'NatHUD', self.ui('Неверный код темы'))
            return
        self.theme_data = dict(data)
        for key, btn in self.buttons.items():
            self._style_color_btn(btn, self.theme_data.get(key, '#888888'))
        if self.player and hasattr(self.player, 'preview_theme_dict'):
            self.player.preview_theme_dict(self.theme_data)

    def _save_and_apply(self):
        if self.player and hasattr(self.player, 'save_custom_theme'):
            self.player.save_custom_theme(self.theme_data)
        self.accept()

class AutoRadiiDialog(QDialog):
    def __init__(self, parent_player, *, on_save):
        super().__init__(parent_player)
        self.ui = dialog_translator(parent_player)
        self.player = parent_player
        self.on_save = on_save
        self.setWindowTitle(self.ui("Настройка адаптивного скругления — NatHUD"))
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
        self.setFixedSize(360, 240)
        theme = getattr(parent_player, 'current_theme', THEMES.get('tokyo_night', {}))
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {theme.get('bg', '#1a1b26')};
                color: {theme.get('text', '#c0caf5')};
            }}
            QLabel {{
                color: {theme.get('text', '#c0caf5')};
                font-family: 'Segoe UI', -apple-system, sans-serif;
            }}
            QSpinBox {{
                background-color: {theme.get('surface', '#24283b')};
                color: {theme.get('text', '#c0caf5')};
                border: 1px solid {theme.get('border', '#26283b')};
                border-radius: 4px;
                padding: 4px;
                font-size: 12px;
            }}
            QPushButton {{
                background-color: {theme.get('surface', '#24283b')};
                color: {theme.get('text', '#c0caf5')};
                border: 1px solid {theme.get('border', '#26283b')};
                border-radius: 4px;
                padding: 6px 14px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {theme.get('btn_bg', 'rgba(255,255,255,0.08)')};
                border-color: {theme.get('accent', '#7aa2f7')};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        title = QLabel(self.ui("Радиус скругления для градаций размера (px):"))
        title.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.spin_large = QSpinBox()
        self.spin_large.setRange(0, 40)
        self.spin_large.setValue(int(parent_player.cfg.get('border_radius_large', 10)))
        form.addRow(self.ui("Большой плеер / карточка (Wide/Card):"), self.spin_large)

        self.spin_med = QSpinBox()
        self.spin_med.setRange(0, 40)
        self.spin_med.setValue(int(parent_player.cfg.get('border_radius_medium', 6)))
        form.addRow(self.ui("Полоса / средний кубик (Strip/Cube):"), self.spin_med)

        self.spin_small = QSpinBox()
        self.spin_small.setRange(0, 40)
        self.spin_small.setValue(int(parent_player.cfg.get('border_radius_small', 4)))
        form.addRow(self.ui("Микро-кубик / тонкая полоса (Nano):"), self.spin_small)

        layout.addLayout(form)

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        btn_save = QPushButton(self.ui("Сохранить"))
        btn_save.clicked.connect(self.save)
        btn_box.addWidget(btn_save)

        btn_cancel = QPushButton(self.ui("Отмена"))
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_cancel)

        layout.addLayout(btn_box)

    def save(self):
        self.player.cfg['border_radius_large'] = self.spin_large.value()
        self.player.cfg['border_radius_medium'] = self.spin_med.value()
        self.player.cfg['border_radius_small'] = self.spin_small.value()
        self.player.cfg['border_radius_mode'] = 'auto'
        self.on_save(self.player.cfg)
        self.player._refresh_card_style(force=True)
        self.accept()


class PlayerSetupGuideDialog(QDialog):
    """Built-in dark setup guide for Feishin Remote, Browser Bridge, LAN players & mouse gestures."""

    def __init__(self, parent=None, *, port=4333, initial_tab='feishin'):
        from qt_compat.QtWidgets import QTabWidget, QTextBrowser
        super().__init__(parent)
        self.ui = dialog_translator(parent)
        self.port = int(port or 4333)
        self.setWindowTitle(self.ui('Инструкция по плеерам'))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(580, 420)
        self.setStyleSheet(
            'QDialog{background:#151925;color:#dce3f5;}'
            'QTabWidget::pane{border:1px solid #2f384e;border-radius:6px;background:#1a2030;}'
            'QTabBar::tab{background:#1e2436;color:#9fb0d4;padding:6px 14px;border:1px solid #2f384e;border-bottom:none;border-top-left-radius:5px;border-top-right-radius:5px;}'
            'QTabBar::tab:selected{background:#2a3450;color:#ffffff;font-weight:bold;}'
            'QTextBrowser{background:#1a2030;color:#dce3f5;border:none;padding:10px;font-size:10pt;}'
            'QPushButton{background:#232a3b;color:#e6ecf9;border:1px solid #3b4661;border-radius:5px;padding:6px 16px;}'
            'QPushButton:hover{background:#303b54;border-color:#7aa2f7;}'
        )
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        tab_keys = []

        def _add_tab(key, title, html_body):
            tv = QTextBrowser()
            tv.setOpenExternalLinks(True)
            tv.setHtml(
                '<div style="line-height:1.5;color:#dce3f5;">' + html_body + '</div>'
            )
            tabs.addTab(tv, self.ui(title))
            tab_keys.append(key)

        feishin_html = (
            f'<h3 style="color:#7aa2f7;margin-top:0;">Feishin Remote (:{self.port})</h3>'
            f'<p>{self.ui("Без включённого Remote-сервера NatHUD управляет звуком через MPV / микшер Windows — реальный звук меняется, но ползунок внутри окна Feishin стоит на месте.")}</p>'
            '<ol>'
            f'<li><b>{self.ui("В Feishin:")}</b> {self.ui("откройте Настройки → Удалённый (Settings → Remote) и включите сервер на порту")} <b>{self.port}</b>.</li>'
            f'<li><b>{self.ui("Если пароль в Feishin пустой:")}</b> {self.ui("NatHUD подключится автоматически (при необходимости нажмите «Сбросить» в окне авторизации).")}</li>'
            f'<li><b>{self.ui("Если задали пароль:")}</b> {self.ui("откройте Настройки → Источники → «Задать логин / пароль Feishin Remote…», введите те же данные и нажмите «Проверить подключение».")}</li>'
            '</ol>'
            f'<p style="color:#9ece6a;">{self.ui("Учётные данные хранятся только в Windows Credential Manager, не в config.json.")}</p>'
        )
        browser_html = (
            '<h3 style="color:#7aa2f7;margin-top:0;">Chrome / Edge / Brave (Browser Bridge v1.0)</h3>'
            '<ol>'
            f'<li>{self.ui("Откройте Настройки → Источники → «Настроить беспарольное сопряжение».")}</li>'
            f'<li>{self.ui("Откройте chrome://extensions (или edge://extensions), включите режим разработчика и загрузите папку browser_extension/.")}</li>'
            f'<li>{self.ui("Работает с YouTube, YouTube Music, Spotify Web, Twitch, SoundCloud, Deezer и любым HTML5-видео — включая громкость отдельной вкладки.")}</li>'
            '</ol>'
        )
        players_html = (
            '<h3 style="color:#7aa2f7;margin-top:0;">VLC / MPV / foobar2000 / LAN TV</h3>'
            '<ul>'
            f'<li><b>VLC:</b> {self.ui("Настройки → Источники → «Подключить VLC автоматически» (1 клик с бэкапом конфига).")}</li>'
            f'<li><b>MPV / foobar2000 / MPC-HC:</b> {self.ui("готовые плагины и инструкции лежат в папке plugins/ рядом с NatHUD.exe.")}</li>'
            f'<li><b>LAN / TV:</b> {self.ui("включите Chromecast, DLNA, Kodi или Android TV в меню Настройки → Устройства.")}</li>'
            '</ul>'
        )
        mouse_html = (
            f'<h3 style="color:#7aa2f7;margin-top:0;">{self.ui("Управление одной мышкой")}</h3>'
            '<ul>'
            f'<li><b>{self.ui("Колесо мыши:")}</b> {self.ui("громкость")}</li>'
            f'<li><b>Shift + {self.ui("Колесо мыши:")}</b> {self.ui("перемотка")}</li>'
            f'<li><b>Ctrl + {self.ui("Колесо мыши:")}</b> {self.ui("прозрачность HUD и микшера")}</li>'
            f'<li><b>{self.ui("Средний клик:")}</b> {self.ui("переключение источника")}</li>'
            f'<li><b>Ctrl + {self.ui("Средний клик:")}</b> {self.ui("выключить звук")}</li>'
            f'<li><b>{self.ui("Двойной клик:")}</b> {self.ui("смена макета")}</li>'
            '</ul>'
        )

        _add_tab('feishin', 'Feishin', feishin_html)
        _add_tab('browser', 'Браузер', browser_html)
        _add_tab('players', 'Плееры и ТВ', players_html)
        _add_tab('mouse', 'Мышь', mouse_html)

        if initial_tab in tab_keys:
            tabs.setCurrentIndex(tab_keys.index(initial_tab))
        root.addWidget(tabs, 1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        btn_close = QPushButton(self.ui('Закрыть'))
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

