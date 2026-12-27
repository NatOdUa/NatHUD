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
    """Instantiate a themed frameless, resizable, draggable, scalable ShortcutsCheatsheetPopup."""
    import ctypes
    import math
    import sys

    from qt_compat.QtCore import QEvent, QPoint, QRect, Qt, QTimer
    from qt_compat.QtWidgets import (
        QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
        QScrollArea, QScrollBar, QSizeGrip, QToolTip, QVBoxLayout, QWidget,
    )
    from hud_geometry import nchittest_edge
    from hud_theme import get_menu_stylesheet

    DEFAULT_W = 440
    MIN_W = 320
    MAX_W = 960
    MIN_H = 220
    MAX_H = 900
    AUTO_MIN_H = 300
    AUTO_MAX_H = 540
    OPACITY_PRESETS = (100, 90, 80, 70, 55, 40)
    SCALE_PRESETS = (85, 100, 115, 130, 150)

    class ShortcutsCheatsheetPopup(QWidget):
        def __init__(self, ctrl):
            super().__init__(None)
            self.controller = ctrl
            self._last_deactivated_at = 0.0
            self._last_anchor_btn = None
            self._menu_open = False
            self._applying_geometry = False
            self._drag_pos = None
            self._drag_origin = None
            self._drag_moved = False

            self._save_geom_timer = QTimer(self)
            self._save_geom_timer.setSingleShot(True)
            self._save_geom_timer.setInterval(250)
            self._save_geom_timer.timeout.connect(self._flush_saved_geometry)

            self.setWindowFlags(
                Qt.WindowType.Tool
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setMinimumSize(MIN_W, MIN_H)
            self.setMaximumSize(MAX_W, MAX_H)

            # Outer margin must be 0 so Win32 WM_NCHITTEST receives events on all 8 borders.
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
            self.card = QFrame(self)
            self.card.setObjectName('ShortcutsCard')
            outer.addWidget(self.card)

            self._root = QVBoxLayout(self.card)
            self._root.setContentsMargins(14, 12, 14, 10)
            self._root.setSpacing(8)

            hdr = QHBoxLayout()
            hdr.setSpacing(4)
            self.title_lbl = QLabel()
            self.title_lbl.setObjectName('ShortcutsTitle')
            hdr.addWidget(self.title_lbl, 1)

            self.btn_scale_down = QPushButton('A−')
            self.btn_scale_down.setObjectName('ShortcutsHdrBtn')
            self.btn_scale_down.setFixedSize(24, 24)
            self.btn_scale_down.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_scale_down.clicked.connect(lambda: self.apply_scale(self._scale() - 10, show_tip=True))
            hdr.addWidget(self.btn_scale_down)

            self.btn_scale_up = QPushButton('A+')
            self.btn_scale_up.setObjectName('ShortcutsHdrBtn')
            self.btn_scale_up.setFixedSize(24, 24)
            self.btn_scale_up.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_scale_up.clicked.connect(lambda: self.apply_scale(self._scale() + 10, show_tip=True))
            hdr.addWidget(self.btn_scale_up)

            self.btn_pin = QPushButton('📌')
            self.btn_pin.setObjectName('ShortcutsPinBtn')
            self.btn_pin.setCheckable(True)
            self.btn_pin.setFixedSize(24, 24)
            self.btn_pin.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_pin.setChecked(self._is_pinned())
            self.btn_pin.clicked.connect(lambda checked: self._toggle_pinned(checked))
            hdr.addWidget(self.btn_pin)

            self.btn_more = QPushButton('⋯')
            self.btn_more.setObjectName('ShortcutsHdrBtn')
            self.btn_more.setFixedSize(24, 24)
            self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_more.clicked.connect(lambda: self._show_popup_menu())
            hdr.addWidget(self.btn_more)

            self.close_btn = QPushButton('✕')
            self.close_btn.setObjectName('ShortcutsClose')
            self.close_btn.setFixedSize(24, 24)
            self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.close_btn.clicked.connect(self.hide)
            hdr.addWidget(self.close_btn)
            self._root.addLayout(hdr)

            self.scroll = QScrollArea(self.card)
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self._content = QWidget()
            self._content.setObjectName('ShortcutsContent')
            self._content_lay = QVBoxLayout(self._content)
            self._content_lay.setContentsMargins(0, 0, 4, 0)
            self._content_lay.setSpacing(6)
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
            self.size_grip = QSizeGrip(self.card)
            self.size_grip.setObjectName('ShortcutsGrip')
            self.size_grip.setFixedSize(14, 14)
            self.size_grip.setStyleSheet('background: transparent;')
            footer.addWidget(self.size_grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
            self._root.addLayout(footer)

            self.card.installEventFilter(self)
            self.scroll.viewport().installEventFilter(self)

            self.apply_opacity()
            self.refresh()

        def _cfg(self) -> dict:
            cfg = getattr(self.controller, 'cfg', None)
            if isinstance(cfg, dict):
                return cfg
            return {}

        def _tr(self, text: str) -> str:
            return _tr_fn(getattr(self.controller, 'ui', None))(text)

        def _scale(self) -> int:
            raw = self._cfg().get('shortcuts_scale', 100)
            try:
                return max(80, min(150, int(round(float(raw)))))
            except (TypeError, ValueError):
                return 100

        def _is_pinned(self) -> bool:
            return bool(self._cfg().get('shortcuts_pinned', False))

        def _flush_saved_geometry(self):
            fn = getattr(self.controller, '_persist_settings', None)
            if callable(fn):
                fn()

        def apply_opacity(self, value=None) -> float:
            raw = self._cfg().get('shortcuts_opacity', 0.96) if value is None else value
            try:
                op = round(max(0.30, min(1.0, float(raw))), 2)
            except (TypeError, ValueError):
                op = 0.96
            if isinstance(getattr(self.controller, 'cfg', None), dict):
                self.controller.cfg['shortcuts_opacity'] = op
            self.setWindowOpacity(op)
            return op

        def apply_scale(self, value=None, show_tip: bool = False) -> int:
            raw = self._scale() if value is None else value
            try:
                sc = max(80, min(150, int(round(float(raw)))))
            except (TypeError, ValueError):
                sc = 100
            if isinstance(getattr(self.controller, 'cfg', None), dict):
                self.controller.cfg['shortcuts_scale'] = sc
            self.refresh()
            if self._cfg().get('shortcuts_size') is None:
                self._applying_geometry = True
                try:
                    pw, ph = self._compute_auto_size()
                    self.resize(pw, ph)
                    nx, ny = self._clamp_pos_to_screen(self.x(), self.y(), pw, ph)
                    self.move(nx, ny)
                finally:
                    self._applying_geometry = False
            if show_tip and self.isVisible():
                QToolTip.showText(
                    self.mapToGlobal(QPoint(self.width() // 2, 24)),
                    f"{self._tr('Масштаб текста')}: {sc}%",
                    self,
                    QRect(),
                    1200,
                )
            self._save_geom_timer.start()
            return sc

        def _toggle_pinned(self, checked=None):
            new_val = (not self._is_pinned()) if checked is None else bool(checked)
            if isinstance(getattr(self.controller, 'cfg', None), dict):
                self.controller.cfg['shortcuts_pinned'] = new_val
            prev = self.btn_pin.blockSignals(True)
            try:
                self.btn_pin.setChecked(new_val)
            finally:
                self.btn_pin.blockSignals(prev)
            self._flush_saved_geometry()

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
            scale = self._scale() / 100.0
            row = QHBoxLayout()
            row.setContentsMargins(0, 1, 0, 1)
            row.setSpacing(10)
            k = QLabel(key_text)
            k.setObjectName('ShortcutsKeyConflict' if conflict else 'ShortcutsKey')
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            k.setMinimumWidth(max(104, int(round(136 * scale))))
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
            scale = self._scale() / 100.0

            title_px = max(10, round(13 * scale))
            section_px = max(9, round(11 * scale))
            key_px = max(9, round(11 * scale))
            desc_px = max(9, round(11.5 * scale))
            muted_px = max(9, round(11 * scale))
            link_px = max(9, round(11 * scale))
            self._last_title_px = title_px
            self._last_key_px = key_px
            self._last_key_min_w = max(104, int(round(136 * scale)))

            self.setStyleSheet(f'''
                QFrame#ShortcutsCard {{
                    background: {bg};
                    border: 1px solid {accent};
                    border-radius: 10px;
                }}
                QWidget#ShortcutsContent {{
                    background: transparent;
                }}
                QLabel#ShortcutsTitle {{
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {title_px}px;
                    font-weight: 700;
                }}
                QLabel#ShortcutsSection {{
                    color: {accent};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {section_px}px;
                    font-weight: 700;
                    padding-top: 6px;
                }}
                QLabel#ShortcutsKey {{
                    background: {btn_bg};
                    border: 1px solid {border};
                    border-radius: 5px;
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {key_px}px;
                    font-weight: 600;
                    padding: 3px 8px;
                }}
                QLabel#ShortcutsKeyConflict {{
                    background: rgba(247, 118, 142, 0.16);
                    border: 1px solid #f7768e;
                    border-radius: 5px;
                    color: #f7768e;
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {key_px}px;
                    font-weight: 600;
                    padding: 3px 8px;
                }}
                QLabel#ShortcutsDesc {{
                    color: {text};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {desc_px}px;
                }}
                QLabel#ShortcutsDescConflict {{
                    color: #f7768e;
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {desc_px}px;
                }}
                QLabel#ShortcutsMuted {{
                    color: {muted};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {muted_px}px;
                }}
                QPushButton#ShortcutsHdrBtn, QPushButton#ShortcutsPinBtn {{
                    background: transparent;
                    border: 1px solid transparent;
                    color: {muted};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 11px;
                    font-weight: 600;
                    border-radius: 5px;
                    padding: 0;
                }}
                QPushButton#ShortcutsHdrBtn:hover, QPushButton#ShortcutsPinBtn:hover {{
                    background: {btn_bg};
                    border-color: {border};
                    color: {text};
                }}
                QPushButton#ShortcutsPinBtn:checked {{
                    background: {btn_bg};
                    border-color: {accent};
                    color: {accent};
                }}
                QPushButton#ShortcutsClose {{
                    background: transparent;
                    border: 1px solid transparent;
                    color: {muted};
                    font-size: 12px;
                    border-radius: 5px;
                    padding: 0;
                }}
                QPushButton#ShortcutsClose:hover {{
                    background: {btn_bg};
                    border-color: #f7768e;
                    color: #f7768e;
                }}
                QPushButton#ShortcutsLink {{
                    background: {btn_bg};
                    border: 1px solid {border};
                    border-radius: 5px;
                    color: {accent};
                    font-family: 'Segoe UI', sans-serif;
                    font-size: {link_px}px;
                    font-weight: 600;
                    padding: 4px 10px;
                }}
                QPushButton#ShortcutsLink:hover {{
                    border-color: {accent};
                    color: {text};
                }}
                QScrollArea {{
                    background: transparent;
                    border: none;
                }}
                QScrollBar:vertical {{
                    background: transparent;
                    width: 6px;
                    margin: 2px 0;
                }}
                QScrollBar::handle:vertical {{
                    background: {border};
                    border-radius: 3px;
                    min-height: 24px;
                }}
                QScrollBar::handle:vertical:hover {{
                    background: {accent};
                }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                    height: 0;
                }}
                QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                    background: transparent;
                }}
                QSizeGrip#ShortcutsGrip {{
                    background: transparent;
                }}
            ''')

        def refresh(self):
            tr = _tr_fn(getattr(self.controller, 'ui', None))
            self._apply_theme()
            self.title_lbl.setText('⌨ ' + tr('Управление NatHUD'))
            self.btn_mouse.setText(tr('Мышь'))
            self.btn_hotkeys.setText(tr('Хоткеи'))
            self.btn_buttons.setText(tr('Кнопки'))
            self.btn_scale_down.setToolTip(tr('Уменьшить текст (Ctrl+−)'))
            self.btn_scale_up.setToolTip(tr('Увеличить текст (Ctrl++)'))
            self.btn_pin.setToolTip(tr('Закрепить поверх (не скрывать)'))
            self.btn_more.setToolTip(tr('Меню шпаргалки'))
            self.close_btn.setToolTip(tr('Закрыть'))

            prev = self.btn_pin.blockSignals(True)
            try:
                self.btn_pin.setChecked(self._is_pinned())
            finally:
                self.btn_pin.blockSignals(prev)

            listener = getattr(self.controller, 'hotkey_listener', None)
            hk_status = {}
            if listener is not None and hasattr(listener, 'status'):
                try:
                    _en, hk_status = listener.status()
                except Exception:
                    hk_status = {}

            data = collect_active_shortcuts(self._cfg(), hk_status, tr)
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

        def _compute_auto_size(self) -> tuple[int, int]:
            sc = self._scale() / 100.0
            pw = min(MAX_W, max(MIN_W, int(round(DEFAULT_W * max(1.0, sc)))))
            self._content.adjustSize()
            content_h = self._content.sizeHint().height()
            if content_h <= 0:
                content_h = self._content_lay.sizeHint().height()
            chrome_h = 24 + 28 + 30 + 26  # root margins + header + footer + spacing
            ph = min(AUTO_MAX_H, max(AUTO_MIN_H, content_h + chrome_h))
            return pw, ph

        def _clamp_pos_to_screen(self, x: int, y: int, pw: int, ph: int, scr=None) -> tuple[int, int]:
            if scr is None:
                scr = QApplication.screenAt(QPoint(x + pw // 2, y + ph // 2)) or QApplication.primaryScreen()
            if scr is not None:
                sg = scr.availableGeometry()
                x = max(sg.left() + 6, min(sg.right() - pw - 5, x))
                y = max(sg.top() + 6, min(sg.bottom() - ph - 5, y))
            return int(x), int(y)

        def _position_window(self, anchor_btn=None):
            pw = max(MIN_W, self.width())
            ph = max(MIN_H, self.height())
            saved = self._cfg().get('shortcuts_pos')
            if isinstance(saved, (list, tuple)) and len(saved) == 2:
                try:
                    sx, sy = int(saved[0]), int(saved[1])
                    nx, ny = self._clamp_pos_to_screen(sx, sy, pw, ph)
                    self.move(nx, ny)
                    return
                except (TypeError, ValueError):
                    pass

            ref = anchor_btn if anchor_btn is not None else (
                self._last_anchor_btn if self._last_anchor_btn is not None else self.controller
            )
            top_left = ref.mapToGlobal(QPoint(0, 0)) if ref is not None and hasattr(ref, 'mapToGlobal') else QPoint(200, 200)
            rw = max(1, ref.width()) if ref is not None and hasattr(ref, 'width') else 1
            rh = max(1, ref.height()) if ref is not None and hasattr(ref, 'height') else 1
            x = top_left.x() + rw - pw
            y = top_left.y() - ph - 6
            scr = (
                QApplication.screenAt(QPoint(top_left.x() + rw // 2, top_left.y() + rh // 2))
                or (ref.screen() if ref is not None and hasattr(ref, 'screen') else None)
                or QApplication.primaryScreen()
            )
            if scr is not None:
                sg = scr.availableGeometry()
                if y < sg.top() + 6:
                    y = top_left.y() + rh + 6
                x, y = self._clamp_pos_to_screen(x, y, pw, ph, scr=scr)
            self.move(int(x), int(y))

        def reset_position(self):
            if isinstance(getattr(self.controller, 'cfg', None), dict):
                self.controller.cfg['shortcuts_pos'] = None
            self._flush_saved_geometry()
            self._position_window(self._last_anchor_btn)

        def reset_window(self):
            if isinstance(getattr(self.controller, 'cfg', None), dict):
                self.controller.cfg['shortcuts_pos'] = None
                self.controller.cfg['shortcuts_size'] = None
                self.controller.cfg['shortcuts_opacity'] = 0.96
                self.controller.cfg['shortcuts_scale'] = 100
                self.controller.cfg['shortcuts_pinned'] = False
            self._flush_saved_geometry()
            self.apply_opacity(0.96)
            self.refresh()
            self._applying_geometry = True
            try:
                pw, ph = self._compute_auto_size()
                self.resize(pw, ph)
                self._position_window(self._last_anchor_btn)
            finally:
                self._applying_geometry = False

        def show_near(self, anchor_btn=None):
            self._last_anchor_btn = anchor_btn
            self.apply_opacity()
            prev = self.btn_pin.blockSignals(True)
            try:
                self.btn_pin.setChecked(self._is_pinned())
            finally:
                self.btn_pin.blockSignals(prev)
            self.refresh()

            self._applying_geometry = True
            try:
                saved_size = self._cfg().get('shortcuts_size')
                if isinstance(saved_size, (list, tuple)) and len(saved_size) == 2:
                    try:
                        pw = max(MIN_W, min(MAX_W, int(round(float(saved_size[0])))))
                        ph = max(MIN_H, min(MAX_H, int(round(float(saved_size[1])))))
                    except (TypeError, ValueError):
                        pw, ph = self._compute_auto_size()
                else:
                    pw, ph = self._compute_auto_size()
                self.resize(pw, ph)
                self._position_window(anchor_btn)
                self.show()
                self.raise_()
                self.activateWindow()
            finally:
                self._applying_geometry = False

        def _show_popup_menu(self, global_pos=None):
            tr = self._tr
            self._menu_open = True
            try:
                menu = QMenu(self)
                menu.setStyleSheet(get_menu_stylesheet(getattr(self.controller, 'current_theme', {}) or {}))

                cur_op_pct = int(round(float(self._cfg().get('shortcuts_opacity', 0.96)) * 100))
                closest_op = min(OPACITY_PRESETS, key=lambda p: abs(p - cur_op_pct))
                op_menu = menu.addMenu(tr('Непрозрачность'))
                op_menu.setStyleSheet(menu.styleSheet())
                for pct in OPACITY_PRESETS:
                    act = op_menu.addAction(f'{pct}%')
                    act.setCheckable(True)
                    act.setChecked(pct == closest_op)
                    act.triggered.connect(lambda _c=False, v=pct / 100.0: (self.apply_opacity(v), self._flush_saved_geometry()))

                cur_sc = self._scale()
                closest_sc = min(SCALE_PRESETS, key=lambda p: abs(p - cur_sc))
                sc_menu = menu.addMenu(tr('Масштаб текста'))
                sc_menu.setStyleSheet(menu.styleSheet())
                for pct in SCALE_PRESETS:
                    act = sc_menu.addAction(f'{pct}%')
                    act.setCheckable(True)
                    act.setChecked(pct == closest_sc)
                    act.triggered.connect(lambda _c=False, v=pct: (self.apply_scale(v), self._flush_saved_geometry()))

                pin_act = menu.addAction(tr('Закрепить поверх (не скрывать)'))
                pin_act.setCheckable(True)
                pin_act.setChecked(self._is_pinned())
                pin_act.triggered.connect(lambda checked: self._toggle_pinned(checked))

                menu.addSeparator()
                menu.addAction(tr('Привязать к HUD (сбросить позицию)'), self.reset_position)
                menu.addAction(tr('Сбросить размер и вид шпаргалки'), self.reset_window)
                menu.addSeparator()
                menu.addAction(tr('Закрыть'), self.hide)

                pos = global_pos if global_pos is not None else self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height()))
                menu.exec(pos)
                menu.deleteLater()
            finally:
                self._menu_open = False

        def _handle_wheel_opacity(self, event) -> bool:
            if not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                return False
            dy = event.angleDelta().y()
            if not dy:
                return False
            try:
                step = max(1, min(15, int(self._cfg().get('wheel_opacity_step', 5)))) / 100.0
            except (TypeError, ValueError):
                step = 0.05
            cur = float(self._cfg().get('shortcuts_opacity', 0.96))
            op = self.apply_opacity(cur + (step if dy > 0 else -step))
            try:
                gp = event.globalPosition().toPoint()
            except Exception:
                gp = self.mapToGlobal(QPoint(self.width() // 2, self.height() // 2))
            QToolTip.showText(
                gp,
                f"{self._tr('Непрозрачность')}: {int(round(op * 100))}%",
                self,
                QRect(),
                1200,
            )
            self._save_geom_timer.start()
            event.accept()
            return True

        def _is_interactive_child(self, obj) -> bool:
            w = obj if isinstance(obj, QWidget) else None
            while w is not None and w is not self:
                if isinstance(w, (QPushButton, QSizeGrip, QScrollBar)):
                    return True
                w = w.parentWidget()
            return False

        def _begin_drag(self, event, local_in_self: QPoint) -> bool:
            if event.button() != Qt.MouseButton.LeftButton:
                return False
            if sys.platform == 'win32':
                code, _edge = nchittest_edge(local_in_self.x(), local_in_self.y(), self.width(), self.height())
                if code != 1:
                    return False
            gp = event.globalPosition().toPoint()
            self._drag_pos = gp - self.pos()
            self._drag_origin = gp
            self._drag_moved = False
            event.accept()
            return True

        def _update_drag(self, event) -> bool:
            if self._drag_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
                return False
            gp = event.globalPosition().toPoint()
            if not self._drag_moved and self._drag_origin is not None:
                if (gp - self._drag_origin).manhattanLength() >= 3:
                    self._drag_moved = True
            if self._drag_moved:
                self.move(gp - self._drag_pos)
            event.accept()
            return True

        def _end_drag(self, event) -> bool:
            if event.button() != Qt.MouseButton.LeftButton or self._drag_pos is None:
                return False
            moved = self._drag_moved
            self._drag_pos = None
            self._drag_origin = None
            self._drag_moved = False
            if moved:
                nx, ny = self._clamp_pos_to_screen(self.x(), self.y(), max(MIN_W, self.width()), max(MIN_H, self.height()))
                self.move(nx, ny)
                if isinstance(getattr(self.controller, 'cfg', None), dict):
                    self.controller.cfg['shortcuts_pos'] = [int(nx), int(ny)]
                self._flush_saved_geometry()
            event.accept()
            return True

        def eventFilter(self, obj, event):
            etype = event.type()
            if etype == QEvent.Type.Wheel:
                if self._handle_wheel_opacity(event):
                    return True
            elif obj in (self.card, self.scroll.viewport()):
                if etype == QEvent.Type.MouseButtonPress and not self._is_interactive_child(obj):
                    lp = self.mapFromGlobal(event.globalPosition().toPoint())
                    if self._begin_drag(event, lp):
                        return True
                elif etype == QEvent.Type.MouseMove and self._drag_pos is not None:
                    if self._update_drag(event):
                        return True
                elif etype == QEvent.Type.MouseButtonRelease and self._drag_pos is not None:
                    if self._end_drag(event):
                        return True
            return super().eventFilter(obj, event)

        def wheelEvent(self, event):
            if self._handle_wheel_opacity(event):
                return
            super().wheelEvent(event)

        def mousePressEvent(self, event):
            if not self._is_interactive_child(self.childAt(event.position().toPoint())):
                if self._begin_drag(event, event.position().toPoint()):
                    return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if self._update_drag(event):
                return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            if self._end_drag(event):
                return
            super().mouseReleaseEvent(event)

        def contextMenuEvent(self, event):
            self._show_popup_menu(event.globalPos())
            event.accept()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if not self._applying_geometry and self.isVisible():
                if isinstance(getattr(self.controller, 'cfg', None), dict):
                    self.controller.cfg['shortcuts_size'] = [
                        max(MIN_W, min(MAX_W, int(self.width()))),
                        max(MIN_H, min(MAX_H, int(self.height()))),
                    ]
                self._save_geom_timer.start()

        def hideEvent(self, event):
            if self._save_geom_timer.isActive():
                self._save_geom_timer.stop()
                self._flush_saved_geometry()
            super().hideEvent(event)

        def closeEvent(self, event):
            if self._save_geom_timer.isActive():
                self._save_geom_timer.stop()
                self._flush_saved_geometry()
            super().closeEvent(event)

        def nativeEvent(self, eventType, message):
            if sys.platform == 'win32' and eventType == b'windows_generic_MSG':
                try:
                    from ctypes import wintypes
                    msg = wintypes.MSG.from_address(int(message))
                    if msg.message == 0x0024:  # WM_GETMINMAXINFO
                        class _MinMaxInfo(ctypes.Structure):
                            _fields_ = [(n, wintypes.POINT) for n in ('reserved', 'maxSize', 'maxPosition', 'minTrack', 'maxTrack')]
                        info = _MinMaxInfo.from_address(int(msg.lParam))
                        dpr = max(1.0, float(self.devicePixelRatioF()))
                        info.minTrack.x = math.ceil(self.minimumWidth() * dpr)
                        info.minTrack.y = math.ceil(self.minimumHeight() * dpr)
                        return True, 0
                    if msg.message == 0x0084:  # WM_NCHITTEST
                        x = ctypes.c_short(msg.lParam & 0xFFFF).value
                        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                        w, h = self.width(), self.height()
                        rect = wintypes.RECT()
                        if ctypes.windll.user32.GetWindowRect(wintypes.HWND(getattr(msg, 'hWnd', getattr(msg, 'hwnd', None))), ctypes.byref(rect)):
                            lx = (x - rect.left) * w / max(1, rect.right - rect.left)
                            ly = (y - rect.top) * h / max(1, rect.bottom - rect.top)
                        else:
                            p = self.mapFromGlobal(QPoint(x, y))
                            lx, ly = p.x(), p.y()
                        code, _edge = nchittest_edge(lx, ly, w, h)
                        if code != 1:
                            return True, code
                except Exception:
                    pass
            return False, 0

        def keyPressEvent(self, e):
            mods = e.modifiers()
            key = e.key()
            if key == Qt.Key.Key_Escape:
                self.hide()
                e.accept()
                return
            if mods & Qt.KeyboardModifier.ControlModifier:
                if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                    self.apply_scale(self._scale() + 10, show_tip=True)
                    e.accept()
                    return
                if key == Qt.Key.Key_Minus:
                    self.apply_scale(self._scale() - 10, show_tip=True)
                    e.accept()
                    return
                if key == Qt.Key.Key_0:
                    self.apply_scale(100, show_tip=True)
                    e.accept()
                    return
            super().keyPressEvent(e)

        def changeEvent(self, e):
            if e.type() == QEvent.Type.WindowDeactivate and self.isVisible():
                if not self._menu_open and not self._is_pinned() and QApplication.activePopupWidget() is None:
                    self._last_deactivated_at = time.monotonic()
                    self.hide()
            super().changeEvent(e)

    return ShortcutsCheatsheetPopup(controller)
