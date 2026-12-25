"""Clickable mini-popover for unpaired browser tab actions (instead of ephemeral toast)."""
from __future__ import annotations

import os

from qt_compat.QtCore import Qt, QRect, QTimer
from qt_compat.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ui_locale import dialog_translator


class BrowserActionPopover(QWidget):
    """Non-modal action popover shown beside HUD when Chrome SMTC lacks tab controls."""

    def __init__(self, controller, message: str):
        super().__init__(None)
        self.controller = controller
        t = dialog_translator(controller)
        self.setWindowFlags(
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(
            'QWidget#popRoot{background:#181d2b;border:1px solid #4c6aa3;border-radius:8px;}'
            'QLabel{color:#e6ecf9;font-size:9pt;background:transparent;}'
            'QPushButton{background:#252e42;color:#dce3f5;border:1px solid #3c4a6b;border-radius:4px;padding:4px 9px;font-size:8.5pt;}'
            'QPushButton:hover{background:#32415e;border-color:#7aa2f7;}'
            'QPushButton#primaryPop{background:#3464c2;border-color:#4c7ee0;color:#ffffff;font-weight:bold;}'
        )
        self.setObjectName('popRoot')
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)
        lbl = QLabel(t(message))
        lbl.setWordWrap(True)
        root.addWidget(lbl)
        row = QHBoxLayout()
        row.setSpacing(6)
        b_pair = QPushButton(t('Подключить браузер'))
        b_pair.setObjectName('primaryPop')
        b_pair.clicked.connect(self._on_pair)
        row.addWidget(b_pair)
        b_mix = QPushButton(t('Громкость всего Chrome'))
        b_mix.clicked.connect(self._on_mixer)
        row.addWidget(b_mix)
        b_x = QPushButton('✕')
        b_x.setFixedWidth(24)
        b_x.clicked.connect(self.close)
        row.addWidget(b_x)
        root.addLayout(row)
        self.adjustSize()
        self._position_near_hud()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.close)
        self._timer.start(7000)

    def _position_near_hud(self):
        c = self.controller
        scr = QApplication.screenAt(c.frameGeometry().center()) or QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else QRect(0, 0, 1280, 720)
        x = max(avail.left() + 6, min(avail.right() - self.width() - 6, c.x()))
        above = c.y() - self.height() - 6
        below = c.y() + c.height() + 6
        y = above if above >= avail.top() else below
        self.move(x, y)

    def _on_pair(self):
        self.close()
        if hasattr(self.controller, '_start_browser_bridge'):
            self.controller._start_browser_bridge()

    def _on_mixer(self):
        self.close()
        self.controller.cfg['browser_mixer_fallback'] = True
        if hasattr(self.controller, '_invalidate_local_commands'):
            self.controller._invalidate_local_commands()
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()


def show_browser_hint_popover(controller, message: str):
    """Display clickable action popover safely (suppressed in non-interactive test runs)."""
    if os.environ.get('NATHUD_NONINTERACTIVE') == '1':
        if hasattr(controller, '_show_toast'):
            controller._show_toast(message)
        return None
    old = getattr(controller, '_browser_popover', None)
    if old is not None:
        old.close()
    pop = BrowserActionPopover(controller, message)
    controller._browser_popover = pop
    pop.show()
    return pop
