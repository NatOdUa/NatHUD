"""3-step First-Run Onboarding Wizard for NatHUD."""
from __future__ import annotations

import sys
from pathlib import Path

from qt_compat.QtCore import Qt, QUrl
from qt_compat.QtGui import QDesktopServices
from qt_compat.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from hud_diagnostics import detect_local_players
from hud_theme import THEMES
from ui_locale import dialog_translator
from ui_strings import LANGUAGES
from vlc_autoconnect import connect_vlc_one_click


class FirstRunWizard(QDialog):
    """Quick 3-step onboarding dialog: style, player/browser setup, autostart."""

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self._t = dialog_translator(controller)
        self.setWindowTitle(f"NatHUD — {self._t('Мастер настройки')}")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(500, 390)
        self.setStyleSheet(
            'QDialog{background:#151925;color:#dce3f5;}'
            'QLabel,QCheckBox{color:#dce3f5;}'
            'QPushButton,QComboBox{background:#232a3b;color:#e6ecf9;border:1px solid #3b4661;border-radius:4px;padding:6px 10px;}'
            'QPushButton:hover{background:#303b54;border-color:#7aa2f7;}'
            'QPushButton#primaryBtn{background:#3464c2;border-color:#4c7ee0;font-weight:bold;color:#fff;}'
        )
        self._step = 1
        self._build_ui()
        self._show_step(1)

    def _build_ui(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setSpacing(10)
        self.hdr = QLabel()
        self.hdr.setStyleSheet('font-size:12pt;font-weight:bold;color:#ffffff;')
        root.addWidget(self.hdr)

        # Step 1: Language, Theme, Style
        self.s1 = QWidget()
        f1 = QFormLayout(self.s1)
        self.lang_cb = QComboBox()
        for code, name in LANGUAGES:
            self.lang_cb.addItem(name, code)
        self.lang_cb.setCurrentIndex(max(0, self.lang_cb.findData(getattr(self.controller, 'current_lang', 'ru'))))
        self.lang_cb.currentIndexChanged.connect(lambda _: self._apply_lang())
        self.lbl_lang = QLabel(t('Язык интерфейса'))
        f1.addRow(self.lbl_lang, self.lang_cb)

        self.theme_cb = QComboBox()
        for key, info in THEMES.items():
            self.theme_cb.addItem(info.get('name', key), key)
        self.theme_cb.setCurrentIndex(max(0, self.theme_cb.findData(getattr(self.controller, 'current_theme_key', 'tokyo_night'))))
        self.theme_cb.currentIndexChanged.connect(lambda _: self.controller.apply_theme(self.theme_cb.currentData()) if hasattr(self.controller, 'apply_theme') else None)
        self.lbl_theme = QLabel(t('Тема оформления'))
        f1.addRow(self.lbl_theme, self.theme_cb)

        self.style_cb = QComboBox()
        self._style_items = (('Полоса (Strip)', 'strip'), ('Широкий (Wide)', 'wide'), ('Карточка (Card)', 'card'))
        for label, key in self._style_items:
            self.style_cb.addItem(t(label), key)
        self.lbl_style = QLabel(t('Стартовый шаблон:'))
        f1.addRow(self.lbl_style, self.style_cb)
        self.btn_builder = QPushButton(t('Конструктор макета…'))
        self.btn_builder.clicked.connect(lambda: (self.accept(), self.controller._open_custom_layout_wizard()))
        f1.addRow(self.btn_builder)
        root.addWidget(self.s1, 1)

        # Step 2: Browsers & Local players scan
        self.s2 = QWidget()
        l2 = QVBoxLayout(self.s2)
        players = detect_local_players()
        self._installed_players = [p['name'] for p in players if p['installed']]
        self.scan_lbl = QLabel(f"{t('Локальные плееры ПК')}: {', '.join(self._installed_players) if self._installed_players else t('Не обнаружены')}")
        self.scan_lbl.setWordWrap(True)
        l2.addWidget(self.scan_lbl)
        self.btn_br = QPushButton(t('Подключить браузер'))
        self.btn_br.clicked.connect(lambda: self.controller._start_browser_bridge() if hasattr(self.controller, '_start_browser_bridge') else None)
        l2.addWidget(self.btn_br)
        self.btn_ext = QPushButton(t('Папка расширения'))
        self.btn_ext.clicked.connect(self._open_ext_dir)
        l2.addWidget(self.btn_ext)
        self.btn_vlc = None
        if 'VLC' in self._installed_players:
            self.btn_vlc = QPushButton(t('Подключить VLC автоматически'))
            self.btn_vlc.clicked.connect(self._connect_vlc)
            l2.addWidget(self.btn_vlc)
        l2.addStretch(1)
        root.addWidget(self.s2, 1)

        # Step 3: Done & Autostart
        self.s3 = QWidget()
        l3 = QVBoxLayout(self.s3)
        self.chk_auto = QCheckBox(t('Запускать вместе с Windows'))
        auto_on = False
        if hasattr(self.controller, '_is_autostart_enabled'):
            try:
                auto_on = bool(self.controller._is_autostart_enabled())
            except Exception:
                auto_on = False
        self._init_autostart = auto_on
        self.chk_auto.setChecked(auto_on)
        l3.addWidget(self.chk_auto)
        self.done_lbl = QLabel(t('Всё готово к работе.'))
        self.done_lbl.setWordWrap(True)
        self.done_lbl.setStyleSheet('color:#9ece6a;font-size:10.5pt;padding-top:10px;')
        l3.addWidget(self.done_lbl)
        l3.addStretch(1)
        root.addWidget(self.s3, 1)

        nav = QHBoxLayout()
        self.btn_back = QPushButton(t('← Назад'))
        self.btn_back.clicked.connect(lambda: self._show_step(max(1, self._step - 1)))
        nav.addWidget(self.btn_back)
        nav.addStretch(1)
        self.btn_skip = QPushButton(t('Пропустить'))
        self.btn_skip.clicked.connect(lambda: self._finish(apply_autostart=False))
        nav.addWidget(self.btn_skip)
        self.btn_next = QPushButton(t('Далее →'))
        self.btn_next.setObjectName('primaryBtn')
        self.btn_next.clicked.connect(self._on_next)
        nav.addWidget(self.btn_next)
        root.addLayout(nav)

    def _apply_lang(self):
        code = self.lang_cb.currentData()
        if code and hasattr(self.controller, '_set_language'):
            self.controller._set_language(code)
            self._t = dialog_translator(self.controller)
            self._retranslate()

    def _retranslate(self):
        t = self._t
        self.setWindowTitle(f"NatHUD — {t('Мастер настройки')}")
        self.lbl_lang.setText(t('Язык интерфейса'))
        self.lbl_theme.setText(t('Тема оформления'))
        self.lbl_style.setText(t('Стартовый шаблон:'))
        for i, (label, _key) in enumerate(self._style_items):
            self.style_cb.setItemText(i, t(label))
        self.btn_builder.setText(t('Конструктор макета…'))
        self.scan_lbl.setText(f"{t('Локальные плееры ПК')}: {', '.join(self._installed_players) if self._installed_players else t('Не обнаружены')}")
        self.btn_br.setText(t('Подключить браузер'))
        self.btn_ext.setText(t('Папка расширения'))
        if self.btn_vlc is not None:
            self.btn_vlc.setText(t('Подключить VLC автоматически'))
        self.chk_auto.setText(t('Запускать вместе с Windows'))
        self.done_lbl.setText(t('Всё готово к работе.'))
        self.btn_back.setText(t('← Назад'))
        self.btn_skip.setText(t('Пропустить'))
        self._show_step(self._step)

    def _open_ext_dir(self):
        base = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
        ext = base / 'browser_extension'
        if ext.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ext)))

    def _connect_vlc(self):
        ok, msg = connect_vlc_one_click(self.controller)
        if ok:
            QMessageBox.information(self, 'NatHUD', f"{self._t('Подключено')}: {msg}")
        else:
            QMessageBox.warning(self, 'NatHUD', msg)

    def _show_step(self, step: int):
        self._step = step
        titles = {
            1: f"1/3 — {self._t('Оформление')}",
            2: f"2/3 — {self._t('Источники')}",
            3: f"3/3 — {self._t('Готово')}",
        }
        self.hdr.setText(titles[step])
        self.s1.setVisible(step == 1)
        self.s2.setVisible(step == 2)
        self.s3.setVisible(step == 3)
        self.btn_back.setVisible(step > 1)
        self.btn_next.setText(self._t('Готово') if step == 3 else self._t('Далее →'))

    def _on_next(self):
        if self._step == 1:
            preset = self.style_cb.currentData()
            sizes = {'strip': (380, 46, 'strip'), 'wide': (360, 96, 'wide'), 'card': (240, 320, 'card')}
            if preset in sizes and hasattr(self.controller, '_set_preset_size'):
                w, h, m = sizes[preset]
                self.controller._set_preset_size(w, h, mode=m)
            self._show_step(2)
        elif self._step == 2:
            self._show_step(3)
        else:
            self._finish()

    def _finish(self, apply_autostart: bool = True):
        self.controller.cfg['first_run_completed'] = True
        if apply_autostart and hasattr(self.controller, '_set_autostart'):
            want = self.chk_auto.isChecked()
            if want != getattr(self, '_init_autostart', False):
                try:
                    self.controller._set_autostart(want)
                except Exception:
                    pass
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self.accept()


def open_onboarding_wizard(controller):
    dlg = FirstRunWizard(controller)
    dlg.exec()
