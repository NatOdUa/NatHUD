"""Lazy-loaded shortcuts & mouse gestures cheatsheet popup (zero Qt imports at module load)."""
from __future__ import annotations

import time


def _tr_fn(ui=None):
    return ui if callable(ui) else (lambda s: s)


def collect_active_shortcuts(cfg, hotkey_status=None, ui=None) -> dict:
    """Build live mouse gestures and global hotkey rows directly from current cfg."""
    from hotkey_support import LABELS as HOTKEY_LABELS, normalize_bindings
    from hud_actions import resolve_double_click_action, resolve_left_click_action, resolve_middle_click_action

    c = cfg if isinstance(cfg, dict) else {}
    tr = _tr_fn(ui)
    mouse: list[tuple[str, str]] = []

    if c.get('wheel_volume', True):
        vstep = max(1, min(10, int(c.get('wheel_volume_step', 5))))
        mouse.append((tr('Колесо'), f"{tr('Громкость')} (±{vstep}%)"))
    if c.get('shift_wheel_seek', True):
        sstep = max(1, min(60, int(c.get('wheel_seek_step', 5))))
        arrows = '↑+ / ↓−' if c.get('invert_wheel_seek', False) else '↓+ / ↑−'
        mouse.append((tr('Shift + Колесо'), f"{tr('Перемотка')} (±{sstep} {tr('сек')}: {arrows})"))
    if c.get('ctrl_wheel_opacity', True):
        ostep = max(1, min(10, int(c.get('wheel_opacity_step', 5))))
        mouse.append((tr('Ctrl + Колесо'), f"{tr('Прозрачность')} (±{ostep}%)"))
    if c.get('ctrl_alt_wheel_source', True):
        mouse.append((tr('Ctrl + Alt + Колесо'), tr('Сменить источник')))

    lmb_labels = {
        'prev': 'Предыдущий трек',
        'next': 'Следующий трек',
        'play_pause': 'Пауза / воспроизведение',
    }
    lmb = resolve_left_click_action(c)
    if lmb in lmb_labels:
        mouse.append((tr('ЛКМ'), tr(lmb_labels[lmb])))

    if c.get('right_click_action', 'menu') == 'next':
        mouse.append((tr('ПКМ'), tr('Следующий трек')))
        mouse.append((tr('Shift + ПКМ'), tr('Меню настроек')))
    else:
        mouse.append((tr('ПКМ'), tr('Меню настроек')))

    mid_labels = {
        'source': 'Сменить источник',
        'next': 'Следующий трек',
        'play_pause': 'Пауза / воспроизведение',
        'mute': 'Отключить / включить звук',
    }
    mid = resolve_middle_click_action(c)
    if mid in mid_labels:
        mouse.append((tr('СКМ'), tr(mid_labels[mid])))

    if c.get('middle_drag_move', True) and not c.get('lock_position', False):
        mouse.append((tr('СКМ (удержать)'), tr('Перенос HUD')))

    if c.get('ctrl_mouse_nav', True):
        mouse.append((tr('Ctrl + ЛКМ / ПКМ'), tr('Пред. / След. трек')))
    if c.get('ctrl_middle_mute', True):
        mouse.append((tr('Ctrl + СКМ'), tr('Отключить / включить звук')))
    if c.get('mouse_xbtn_nav', True):
        mouse.append((tr('Боковые кнопки'), tr('Пред. / След. трек')))

    dbl_labels = {
        'larger': 'Следующий больший',
        'smaller': 'Следующий меньший',
        'fixed': 'Выбранный размер',
        'toggle': 'Между двумя',
    }
    dbl = c.get('double_click_mode', 'off')
    if dbl in dbl_labels and c.get('taskbar_widget_side', 'off') == 'off':
        mouse.append((tr('Двойной клик'), tr(dbl_labels[dbl])))
    else:
        dbl_act_labels = {
            'play_pause': 'Пауза / воспроизведение',
            'mute': 'Отключить / включить звук',
            'next': 'Следующий трек',
            'prev': 'Предыдущий трек',
            'source': 'Сменить источник',
        }
        dbl_act = resolve_double_click_action(c)
        if dbl_act in dbl_act_labels:
            mouse.append((tr('Двойной клик'), tr(dbl_act_labels[dbl_act])))

    tray = None
    if c.get('mixer_tray_icon', False) or c.get('replace_volume_osd', False):
        tray = f"{tr('Трей')}: {tr('ЛКМ')} / {tr('Колесо')} / {tr('СКМ')} ({tr('Отключить / включить звук')})"

    hotkeys_enabled = bool(c.get('enable_global_hotkeys', False))
    hotkeys: list[tuple[str, str, bool]] = []
    if hotkeys_enabled:
        bindings = normalize_bindings(c.get('global_hotkey_bindings'))
        status = hotkey_status if isinstance(hotkey_status, dict) else {}
        for slot, combo in bindings.items():
            if not combo:
                continue
            label = tr(HOTKEY_LABELS.get(slot, slot))
            conflict = str(status.get(slot, '')).startswith('error:')
            hotkeys.append((combo, label, conflict))

    return {
        'mouse': mouse,
        'hotkeys_enabled': hotkeys_enabled,
        'hotkeys': hotkeys,
        'tray': tray,
    }


def build_shortcuts_popup(controller):
    """Instantiate a themed frameless ShortcutsCheatsheetPopup (imports Qt lazily)."""
    from qt_compat.QtCore import QEvent, QPoint, Qt
    from qt_compat.QtWidgets import (
        QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
        QScrollArea, QVBoxLayout, QWidget,
    )

    class ShortcutsCheatsheetPopup(QWidget):
        def __init__(self, ctrl):
            super().__init__(None)
            self.controller = ctrl
            self._last_deactivated_at = 0.0
            self.setWindowFlags(
                Qt.WindowType.Tool
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setFixedWidth(332)

            outer = QVBoxLayout(self)
            outer.setContentsMargins(6, 6, 6, 6)
            self.card = QFrame(self)
            self.card.setObjectName('ShortcutsCard')
            outer.addWidget(self.card)

            self._root = QVBoxLayout(self.card)
            self._root.setContentsMargins(12, 10, 12, 10)
            self._root.setSpacing(6)

            hdr = QHBoxLayout()
            hdr.setSpacing(6)
            self.title_lbl = QLabel()
            self.title_lbl.setObjectName('ShortcutsTitle')
            hdr.addWidget(self.title_lbl, 1)
            self.close_btn = QPushButton('✕')
            self.close_btn.setObjectName('ShortcutsClose')
            self.close_btn.setFixedSize(20, 20)
            self.close_btn.clicked.connect(self.hide)
            hdr.addWidget(self.close_btn)
            self._root.addLayout(hdr)

            self.scroll = QScrollArea(self.card)
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll.setMaximumHeight(340)
            self._content = QWidget()
            self._content_lay = QVBoxLayout(self._content)
            self._content_lay.setContentsMargins(0, 0, 2, 0)
            self._content_lay.setSpacing(4)
            self.scroll.setWidget(self._content)
            self._root.addWidget(self.scroll, 1)

            footer = QHBoxLayout()
            footer.setContentsMargins(0, 4, 0, 0)
            footer.setSpacing(6)
            self.btn_mouse = QPushButton()
            self.btn_hotkeys = QPushButton()
            self.btn_buttons = QPushButton()
            for btn, tab in (
                (self.btn_mouse, 'Мышь'),
                (self.btn_hotkeys, 'Хоткеи'),
                (self.btn_buttons, 'Кнопки'),
            ):
                btn.setObjectName('ShortcutsLink')
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _c=False, t=tab: self._open_settings_tab(t))
                footer.addWidget(btn)
            footer.addStretch(1)
            self._root.addLayout(footer)

            self.refresh()

        def _open_settings_tab(self, tab_name: str):
            self.hide()
            fn = getattr(self.controller, '_open_organized_settings', None)
            if callable(fn):
                fn(tab_name)

        def _clear_rows(self):
            while self._content_lay.count():
                item = self._content_lay.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
                elif item.layout() is not None:
                    sub = item.layout()
                    while sub.count():
                        si = sub.takeAt(0)
                        if si.widget() is not None:
                            si.widget().deleteLater()

        def _add_section(self, title: str):
            lbl = QLabel(title)
            lbl.setObjectName('ShortcutsSection')
            self._content_lay.addWidget(lbl)

        def _add_row(self, key_text: str, desc_text: str, conflict: bool = False):
            row = QHBoxLayout()
            row.setContentsMargins(0, 1, 0, 1)
            row.setSpacing(8)
            k = QLabel(key_text)
            k.setObjectName('ShortcutsKeyConflict' if conflict else 'ShortcutsKey')
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            k.setMinimumWidth(98)
            d = QLabel(desc_text + (' (1409)' if conflict else ''))
            d.setObjectName('ShortcutsDescConflict' if conflict else 'ShortcutsDesc')
            d.setWordWrap(True)
            row.addWidget(k, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(d, 1)
            self._content_lay.addLayout(row)

        def _apply_theme(self):
            t = getattr(self.controller, 'current_theme', {}) or {}
            bg = t.get('surface', '#1a1b26')
            accent = t.get('accent', '#7aa2f7')
            text = t.get('text', '#c0caf5')
            muted = t.get('text_muted', '#7880a4')
            btn_bg = t.get('btn_bg', 'rgba(255,255,255,0.07)')
            border = t.get('btn_border', 'rgba(255,255,255,0.14)')
            self.setStyleSheet(f'''
                QFrame#ShortcutsCard {{
                    background: {bg};
                    border: 1px solid {accent};
                    border-radius: 10px;
                }}
                QLabel#ShortcutsTitle {{
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 11px;
                    font-weight: 700;
                }}
                QLabel#ShortcutsSection {{
                    color: {accent};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9.5px;
                    font-weight: 700;
                    padding-top: 4px;
                }}
                QLabel#ShortcutsKey {{
                    background: {btn_bg};
                    border: 1px solid {border};
                    border-radius: 4px;
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9px;
                    font-weight: 600;
                    padding: 1px 5px;
                }}
                QLabel#ShortcutsKeyConflict {{
                    background: rgba(247, 118, 142, 0.16);
                    border: 1px solid #f7768e;
                    border-radius: 4px;
                    color: #f7768e;
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9px;
                    font-weight: 600;
                    padding: 1px 5px;
                }}
                QLabel#ShortcutsDesc {{
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9.5px;
                }}
                QLabel#ShortcutsDescConflict {{
                    color: #f7768e;
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9.5px;
                }}
                QLabel#ShortcutsMuted {{
                    color: {muted};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9.5px;
                }}
                QPushButton#ShortcutsClose {{
                    background: transparent;
                    border: none;
                    color: {muted};
                    font-size: 11px;
                    border-radius: 4px;
                }}
                QPushButton#ShortcutsClose:hover {{
                    background: {btn_bg};
                    color: {text};
                }}
                QPushButton#ShortcutsLink {{
                    background: {btn_bg};
                    border: 1px solid {border};
                    border-radius: 5px;
                    color: {accent};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 9.5px;
                    font-weight: 600;
                    padding: 3px 9px;
                }}
                QPushButton#ShortcutsLink:hover {{
                    border-color: {accent};
                    color: {text};
                }}
                QScrollArea {{ background: transparent; }}
            ''')

        def refresh(self):
            tr = _tr_fn(getattr(self.controller, 'ui', None))
            self._apply_theme()
            self.title_lbl.setText('⌨ ' + tr('Управление NatHUD'))
            self.btn_mouse.setText(tr('Мышь'))
            self.btn_hotkeys.setText(tr('Хоткеи'))
            self.btn_buttons.setText(tr('Кнопки'))

            listener = getattr(self.controller, 'hotkey_listener', None)
            hk_status = {}
            if listener is not None and hasattr(listener, 'status'):
                try:
                    _en, hk_status = listener.status()
                except Exception:
                    hk_status = {}

            data = collect_active_shortcuts(getattr(self.controller, 'cfg', {}), hk_status, tr)
            self._clear_rows()
            self._add_section(tr('Мышь над HUD'))
            for k, d in data['mouse']:
                self._add_row(k, d)
            if data['tray']:
                tl = QLabel(data['tray'])
                tl.setObjectName('ShortcutsMuted')
                tl.setWordWrap(True)
                self._content_lay.addWidget(tl)

            self._add_section(tr('Глобальные клавиши'))
            if not data['hotkeys_enabled']:
                ml = QLabel(tr('Глобальные хоткеи выключены.'))
                ml.setObjectName('ShortcutsMuted')
                ml.setWordWrap(True)
                self._content_lay.addWidget(ml)
            elif not data['hotkeys']:
                ml = QLabel(tr('Отключено'))
                ml.setObjectName('ShortcutsMuted')
                ml.setWordWrap(True)
                self._content_lay.addWidget(ml)
            else:
                for combo, desc, conflict in data['hotkeys']:
                    self._add_row(combo, desc, conflict=conflict)

            self._content_lay.addStretch(1)
            self.adjustSize()

        def show_near(self, anchor_btn=None):
            self.refresh()
            self.adjustSize()
            pw = max(260, self.width())
            ph = max(120, self.height())
            ref = anchor_btn if anchor_btn is not None else self.controller
            top_left = ref.mapToGlobal(QPoint(0, 0)) if ref is not None else QPoint(200, 200)
            rw = max(1, ref.width()) if ref is not None else 1
            rh = max(1, ref.height()) if ref is not None else 1
            x = top_left.x() + rw - pw
            y = top_left.y() - ph - 6
            scr = (
                QApplication.screenAt(QPoint(top_left.x() + rw // 2, top_left.y() + rh // 2))
                or (ref.screen() if ref is not None and hasattr(ref, 'screen') else None)
                or QApplication.primaryScreen()
            )
            if scr is not None:
                sg = scr.geometry()
                if y < sg.top() + 6:
                    y = top_left.y() + rh + 6
                x = max(sg.left() + 6, min(sg.left() + sg.width() - pw - 6, x))
                y = max(sg.top() + 6, min(sg.top() + sg.height() - ph - 6, y))
            self.move(int(x), int(y))
            self.show()
            self.raise_()
            self.activateWindow()

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                self.hide()
                e.accept()
                return
            super().keyPressEvent(e)

        def changeEvent(self, e):
            if e.type() == QEvent.Type.WindowDeactivate and self.isVisible():
                self._last_deactivated_at = time.monotonic()
                self.hide()
            super().changeEvent(e)

    return ShortcutsCheatsheetPopup(controller)
