"""Isolated, lazy-loaded Qt WASAPI Audio Mixer with 5 radically different presets.

Zero idle load: the 200ms poll timer runs ONLY while this widget is visible, and
all COM/WASAPI references are released immediately on hide/close. Supports both
transient popover mode (auto-closes on outside click/Esc) and detached floating
widget mode (pinned via 📌, draggable, works even while main HUD is hidden).
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from typing import Optional

from qt_compat.QtCore import QEvent, QFileInfo, QPoint, QRect, Qt, QTimer
from qt_compat.QtGui import QColor, QCursor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from qt_compat.QtWidgets import (
    QApplication,
    QComboBox,
    QFileIconProvider,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from hud_geometry import nchittest_edge
from hud_theme import get_menu_stylesheet
from mixer_backend import (
    AppAudioChannel,
    DEFAULT_MIXER_PRESET,
    MIXER_PRESETS,
    MixerSnapshot,
    PlaybackDevice,
    WinAudioMixerBackend,
    clamp_percent,
    step_meter_ballistics,
)
from ui_locale import dialog_translator

PRESET_LABELS = (
    ('flyout', 'Классический список (EarTrumpet)'),
    ('console', 'Студийный пульт (Фейдеры)'),
    ('gamebar', 'Игровая панель (Game Bar)'),
    ('strip', 'Горизонтальная полоса (Док)'),
    ('compact', 'Нано-пилюли (Минимализм)'),
)

_PRESET_SHORT = {
    'flyout': '☰',
    'console': '▮▯',
    'gamebar': '⊞',
    'strip': '▬',
    'compact': '▪',
}


def _short_device_label(name: str, max_len: int = 18) -> str:
    s = (name or '').strip()
    if '(' in s and len(s) > max_len:
        # Prefer the hardware name inside parentheses on Russian/English Win11 labels
        inner = s[s.find('(') + 1:s.rfind(')')].strip() if s.rfind(')') > s.find('(') else ''
        if inner and len(inner) >= 4:
            s = inner
    if len(s) > max_len:
        return s[:max_len - 1].rstrip() + '…'
    return s


def _device_glyph(name: str) -> str:
    low = (name or '').casefold()
    if any(w in low for w in ('headset', 'headphone', 'гарнитур', 'наушник', 'g435', 'airpods', 'buds')):
        return '🎧'
    if any(w in low for w in ('hdmi', 'nvidia', 'display', 'msi', 'monitor', 'tv', 'lg', 'samsung')):
        return '🖥'
    if any(w in low for w in ('bluetooth', 'bt', 'bw06', 'wireless')):
        return 'ᛒ'
    return '🔊'


class _ElideLabel(QLabel):
    """Single-line label that dynamically elides text to its actual width."""

    def __init__(self, text: str = '', parent=None):
        super().__init__('', parent)
        self._full_text = str(text or '')
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(16)

    def setText(self, text: str):
        self._full_text = str(text or '')
        self.update()

    def text(self) -> str:
        return self._full_text

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return super().sizeHint().expandedTo(QRect(0, 0, min(140, fm.horizontalAdvance(self._full_text) + 4), fm.height() + 2).size())

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        avail = max(8, self.width() - 2)
        elided = QFontMetrics(self.font()).elidedText(self._full_text, Qt.TextElideMode.ElideRight, avail)
        p.drawText(QRect(1, 0, avail, self.height()), self.alignment(), elided)
        p.end()


class _VolumeCard(QFrame):
    """Channel card that forwards mouse wheel events anywhere inside it to its slider."""

    def __init__(self, slider: QSlider, step_fn, on_mute=None, parent=None):
        super().__init__(parent)
        self._slider = slider
        self._step_fn = step_fn
        self._on_mute = on_mute

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.MiddleButton and self._on_mute is not None:
            self._on_mute()
            e.accept()
            return
        super().mousePressEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            win = self.window()
            if win is not None and win is not self:
                win.wheelEvent(e)
            else:
                e.ignore()
            return
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            e.ignore()
            return
        dy = e.angleDelta().y()
        if dy and self._slider is not None:
            delta = self._step_fn() * (1 if dy > 0 else -1)
            self._slider.setValue(clamp_percent(self._slider.value() + delta))
            e.accept()
            return
        super().wheelEvent(e)


class _LevelBar(QWidget):
    """Lightweight horizontal or vertical VU peak meter with smooth ballistics."""

    def __init__(self, vertical: bool = False, accent: str = '#7aa2f7', bg: str = '#20263a', parent=None):
        super().__init__(parent)
        self._vertical = vertical
        self._peak = 0.0
        self._target_peak = 0.0
        self._accent = QColor(accent)
        self._bg = QColor(bg)
        if vertical:
            self.setFixedWidth(8)
            self.setMinimumHeight(88)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        else:
            self.setFixedHeight(4)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_colors(self, accent: str, bg: str):
        self._accent = QColor(accent)
        self._bg = QColor(bg)
        self.update()

    def set_peak(self, value: float, instant: bool = False):
        v = max(0.0, min(1.0, float(value or 0.0)))
        self._target_peak = v
        if instant:
            if abs(v - self._peak) >= 0.004 or (v == 0.0 and self._peak != 0.0):
                self._peak = v
                self.update()

    def step_animation(self) -> bool:
        old = self._peak
        nxt = step_meter_ballistics(old, self._target_peak)
        if abs(nxt - old) >= 0.004 or (nxt == 0.0 and old != 0.0):
            self._peak = nxt
            self.update()
            return True
        return False

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._bg)
        p.drawRoundedRect(0, 0, w, h, r, r)
        if self._peak > 0.01:
            col = QColor('#f7768e') if self._peak > 0.85 else (QColor('#e0af68') if self._peak > 0.65 else self._accent)
            p.setBrush(col)
            if self._vertical:
                fh = max(2, int(round(h * self._peak)))
                p.drawRoundedRect(0, h - fh, w, fh, r, r)
            else:
                fw = max(2, int(round(w * self._peak)))
                p.drawRoundedRect(0, 0, fw, h, r, r)
        p.end()


class _NanoVolumeBar(QWidget):
    """Interactive filled progress-bar slider used by the 'compact' (Nano-Pills) and 'strip' presets."""

    def __init__(self, key: str, label: str, volume: int, muted: bool, peak: float, is_master: bool, theme: dict, on_change, on_mute, step_fn, icon: Optional[QIcon] = None, compact_pill: bool = False, parent=None):
        super().__init__(parent)
        self.key = key
        self._label = label
        self._volume = clamp_percent(volume)
        self._muted = bool(muted)
        self._peak = max(0.0, min(1.0, float(peak or 0.0)))
        self._target_peak = self._peak
        self._is_master = is_master
        self._theme = theme
        self._on_change = on_change
        self._on_mute = on_mute
        self._step_fn = step_fn
        self._icon = icon
        self._compact_pill = compact_pill
        self._dragging = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if compact_pill:
            self.setMinimumSize(112, 30)
            self.setMaximumHeight(52)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        else:
            self.setMinimumSize(186, 30)
            self.setMaximumHeight(46)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def update_state(self, label: str, volume: int, muted: bool, peak: float, theme: dict, icon: Optional[QIcon] = None):
        self._label = label
        self._theme = theme
        if icon is not None:
            self._icon = icon
        if not self._dragging:
            self._volume = clamp_percent(volume)
        self._muted = bool(muted)
        if self._muted:
            self._peak = 0.0
            self._target_peak = 0.0
        else:
            self._target_peak = max(0.0, min(1.0, float(peak or 0.0)))
        self.update()

    def set_peak_target(self, value: float):
        self._target_peak = 0.0 if self._muted else max(0.0, min(1.0, float(value or 0.0)))

    def step_animation(self) -> bool:
        old = self._peak
        nxt = step_meter_ballistics(old, 0.0 if self._muted else self._target_peak)
        if abs(nxt - old) >= 0.004 or (nxt == 0.0 and old != 0.0):
            self._peak = nxt
            self.update()
            return True
        return False

    def _set_from_x(self, x: float):
        w = max(1, self.width() - 4)
        pct = clamp_percent(((x - 2) / w) * 100.0)
        if pct != self._volume:
            self._volume = pct
            self.update()
            self._on_change(self.key, pct)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.MiddleButton:
            self._on_mute(self.key, not self._muted)
            e.accept()
            return
        if e.button() == Qt.MouseButton.RightButton and self._is_master:
            self._on_mute(self.key, not self._muted)
            e.accept()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            if self._compact_pill:
                self._on_mute(self.key, not self._muted)
            else:
                self._dragging = True
                self._set_from_x(e.position().x())
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._dragging and (e.buttons() & Qt.MouseButton.LeftButton):
            self._set_from_x(e.position().x())
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._dragging and e.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            e.ignore()
            return
        dy = e.angleDelta().y()
        if dy:
            delta = self._step_fn() * (1 if dy > 0 else -1)
            nxt = clamp_percent(self._volume + delta)
            if nxt != self._volume:
                self._volume = nxt
                self.update()
                self._on_change(self.key, nxt)
        e.accept()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        t = self._theme
        bg = QColor(t.get('btn_bg', '#24263c'))
        border = QColor(t.get('border', '#394257'))
        accent = QColor(t.get('accent', '#7aa2f7'))
        if self._muted:
            fill = QColor(t.get('text_muted', '#565f89'))
            fill.setAlpha(60)
        else:
            fill = QColor(accent)
            fill.setAlpha(125 if self._is_master else 95)

        path = QPainterPath()
        path.addRoundedRect(0.5, 0.5, w - 1, h - 1, 7, 7)
        p.fillPath(path, bg)
        p.save()
        p.setClipPath(path)
        fw = int(round((w - 1) * (self._volume / 100.0)))
        if fw > 0:
            p.fillRect(QRect(0, 0, fw, h), fill)
        if self._peak > 0.02 and not self._muted:
            pw = max(2, int(round((w - 1) * self._peak)))
            pc = QColor('#e0af68' if self._peak > 0.7 else accent.name())
            pc.setAlpha(210)
            p.fillRect(QRect(0, h - 2, pw, 2), pc)
        p.restore()
        p.setPen(QPen(accent if self._is_master and not self._muted else border, 1))
        p.drawPath(path)

        tx = 8
        if self._icon is not None and not self._icon.isNull():
            pix = self._icon.pixmap(14, 14)
            p.drawPixmap(tx, (h - 14) // 2, pix)
            tx += 19
        pct_text = '🔇' if self._muted else f'{self._volume}%'
        font = QFont('Segoe UI', 8)
        font.setBold(self._is_master)
        p.setFont(font)
        fm = QFontMetrics(font)
        pw_txt = fm.horizontalAdvance(pct_text) + 4
        text_color = QColor(t.get('text_muted', '#7f849c') if self._muted else t.get('text', '#e6ecf9'))
        p.setPen(text_color)
        avail = max(16, w - tx - pw_txt - 8)
        elided = fm.elidedText(self._label, Qt.TextElideMode.ElideRight, avail)
        p.drawText(QRect(tx, 0, avail, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        p.drawText(QRect(w - pw_txt - 6, 0, pw_txt, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, pct_text)
        p.end()


class _WheelSlider(QSlider):
    """QSlider supporting click-to-jump and wheel ±step without leaking scroll to parent QScrollArea."""

    def __init__(self, orientation, step_fn, parent=None):
        super().__init__(orientation, parent)
        self._step_fn = step_fn
        self.setRange(0, 100)

    def _set_from_mouse(self, e):
        if self.orientation() == Qt.Orientation.Horizontal:
            span = max(1, self.width())
            pos = max(0.0, min(float(span), e.position().x()))
            val = clamp_percent((pos / span) * 100.0)
        else:
            span = max(1, self.height())
            pos = max(0.0, min(float(span), e.position().y()))
            val = clamp_percent(((span - pos) / span) * 100.0)
        self.setValue(val)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.setSliderDown(True)
            self._set_from_mouse(e)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.isSliderDown() and (e.buttons() & Qt.MouseButton.LeftButton):
            self._set_from_mouse(e)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._set_from_mouse(e)
            self.setSliderDown(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            e.ignore()
            return
        dy = e.angleDelta().y()
        if dy:
            delta = self._step_fn() * (1 if dy > 0 else -1)
            self.setValue(clamp_percent(self.value() + delta))
        e.accept()


class AudioMixerWidget(QWidget):
    """Modular WASAPI Audio Mixer supporting 5 radically different visual presets."""

    def __init__(self, controller, backend=None):
        super().__init__(None)
        self.controller = controller
        self._backend = backend if backend is not None else WinAudioMixerBackend()
        self._owns_backend = backend is None
        self._icon_provider = QFileIconProvider()
        self._icon_cache: dict[str, QIcon] = {}
        self._snapshot: Optional[MixerSnapshot] = None
        self._rendered_sig = None
        self._controls: dict[str, dict] = {}
        self._drag_pos: Optional[QPoint] = None
        _saved_pos = self.controller.cfg.get('mixer_detached_pos')
        self._detached = isinstance(_saved_pos, (list, tuple)) and len(_saved_pos) == 2
        self._menu_open = False
        self._dragging_slider = False
        self._vol_write_hold: dict[str, tuple[int, float]] = {}
        self._building_ui = False
        self._last_device_sig = None
        self._last_deact_hide_ts = 0.0
        self._suppress_next_toggle_until = 0.0

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setObjectName('natMixerRoot')

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName('mixerCard')
        self._outer.addWidget(self._card)

        self._card_layout = QVBoxLayout(self._card)
        self._card_layout.setContentsMargins(8, 7, 8, 8)
        self._card_layout.setSpacing(6)

        self._header_box = QWidget(self._card)
        self._header_layout = QHBoxLayout(self._header_box)
        self._header_layout.setContentsMargins(0, 0, 0, 0)
        self._header_layout.setSpacing(2)
        self._card_layout.addWidget(self._header_box)

        self._body_host = QWidget(self._card)
        self._body_layout = QVBoxLayout(self._body_host)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(6)
        self._card_layout.addWidget(self._body_host, 1)

        self._build_header()
        self.apply_theme()
        self.apply_opacity()

        # On-demand timers ONLY: run strictly while this widget is visible.
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(700)
        self._poll_timer.timeout.connect(self._on_structural_tick)

        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(33)
        self._meter_timer.timeout.connect(self._poll_meters)

        self._save_geom_timer = QTimer(self)
        self._save_geom_timer.setSingleShot(True)
        self._save_geom_timer.setInterval(250)
        self._save_geom_timer.timeout.connect(self._flush_saved_geometry)

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _tr(self, text: str) -> str:
        return dialog_translator(self.controller)(text)

    def _theme(self) -> dict:
        t = getattr(self.controller, 'current_theme', None)
        return dict(t) if isinstance(t, dict) else {}

    def _step(self) -> int:
        try:
            return max(1, min(15, int(self.controller.cfg.get('wheel_volume_step', 5))))
        except Exception:
            return 5

    def _preset(self) -> str:
        p = str(self.controller.cfg.get('mixer_preset', DEFAULT_MIXER_PRESET))
        return p if p in MIXER_PRESETS else DEFAULT_MIXER_PRESET

    def _show_meters(self) -> bool:
        return bool(self.controller.cfg.get('mixer_show_meters', True))

    def _show_inactive(self) -> bool:
        return bool(self.controller.cfg.get('mixer_show_inactive', False))

    def _app_icon(self, ch: AppAudioChannel) -> QIcon:
        if ch.key in self._icon_cache:
            return self._icon_cache[ch.key]
        icon = QIcon()
        if ch.exe_path and os.path.exists(ch.exe_path):
            try:
                icon = self._icon_provider.icon(QFileInfo(ch.exe_path))
            except Exception:
                icon = QIcon()
        if icon.isNull():
            # Render a clean crisp monogram pixmap for System Sounds / missing exe icons
            pix = QPixmap(18, 18)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            acc = QColor(self._theme().get('accent', '#7aa2f7'))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(acc)
            p.drawRoundedRect(0, 0, 18, 18, 4, 4)
            p.setPen(QColor('#0f111a'))
            f = QFont('Segoe UI', 8, QFont.Weight.Bold)
            p.setFont(f)
            ch_txt = '⚙' if ch.key == '_system' else (ch.name[:1].upper() or '♪')
            p.drawText(QRect(0, 0, 18, 18), Qt.AlignmentFlag.AlignCenter, ch_txt)
            p.end()
            icon = QIcon(pix)
        self._icon_cache[ch.key] = icon
        return icon

    # ── Header & Theme ───────────────────────────────────────────────────────

    def _update_header_title(self):
        self.title_lbl.setText('🎚' if self._preset() == 'compact' else ('🎚 ' + self._tr('Микшер')))

    def _build_header(self):
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName('mixerTitle')
        self._update_header_title()
        self._header_layout.addWidget(self.title_lbl)
        self._header_layout.addStretch(1)

        self._preset_btns: dict[str, QPushButton] = {}
        for key, label in PRESET_LABELS:
            btn = QPushButton(_PRESET_SHORT[key])
            btn.setObjectName(f'mixerPreset_{key}')
            btn.setCheckable(True)
            btn.setFixedSize(20, 20)
            btn.setToolTip(self._tr(label))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=key: self.set_preset(k))
            self._preset_btns[key] = btn
            self._header_layout.addWidget(btn)

        self.btn_inactive = QPushButton('👁')
        self.btn_inactive.setObjectName('mixerToggleInactive')
        self.btn_inactive.setCheckable(True)
        self.btn_inactive.setChecked(self._show_inactive())
        self.btn_inactive.setFixedSize(20, 20)
        self.btn_inactive.setToolTip(self._tr('Показывать неактивные приложения'))
        self.btn_inactive.clicked.connect(self._toggle_inactive)
        self._header_layout.addWidget(self.btn_inactive)

        self.btn_pin = QPushButton('📌')
        self.btn_pin.setObjectName('mixerPinBtn')
        self.btn_pin.setCheckable(True)
        self.btn_pin.setChecked(self._detached)
        self.btn_pin.setFixedSize(20, 20)
        self.btn_pin.setToolTip(self._tr('Закрепить как отдельный виджет'))
        self.btn_pin.clicked.connect(self._toggle_detached)
        self._header_layout.addWidget(self.btn_pin)

        self.btn_more = QPushButton('⋯')
        self.btn_more.setObjectName('mixerMoreBtn')
        self.btn_more.setFixedSize(20, 20)
        self.btn_more.setToolTip(self._tr('Меню микшера'))
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.clicked.connect(lambda: self._show_mixer_menu())
        self._header_layout.addWidget(self.btn_more)

        self.btn_close = QPushButton('✕')
        self.btn_close.setObjectName('mixerCloseBtn')
        self.btn_close.setFixedSize(20, 20)
        self.btn_close.setToolTip(self._tr('Закрыть'))
        self.btn_close.clicked.connect(self.hide)
        self._header_layout.addWidget(self.btn_close)
        self._sync_preset_buttons()

    def _sync_preset_buttons(self):
        cur = self._preset()
        for k, b in self._preset_btns.items():
            b.setChecked(k == cur)

    def apply_theme(self):
        t = self._theme()
        bg = t.get('surface', '#171826')
        border = t.get('border', '#394257')
        btn_bg = t.get('btn_bg', '#24263c')
        text = t.get('text', '#e6ecf9')
        muted = t.get('text_muted', '#8b95b0')
        accent = t.get('accent', '#7aa2f7')
        self.setStyleSheet(f"""
            QWidget#natMixerRoot {{ background: {bg}; }}
            QFrame#mixerCard {{
                background: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QLabel {{ color: {text}; background: transparent; border: none; }}
            QLabel#mixerTitle {{ font-size: 11px; font-weight: bold; color: {accent}; }}
            QLabel#mixerMuted {{ color: {muted}; font-size: 9px; }}
            QLabel#mixerPct {{ color: {text}; font-size: 10px; font-weight: 600; font-family: Consolas, monospace; }}
            QFrame#mixerTile {{
                background: {btn_bg};
                border: 1px solid {border};
                border-radius: 8px;
            }}
            QFrame#mixerMasterTile {{
                background: {btn_bg};
                border: 1px solid {accent};
                border-radius: 8px;
            }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollArea > QWidget > QWidget {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
            QScrollBar::handle:vertical {{ background: {border}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::handle:vertical:hover {{ background: {accent}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; height: 0; border: none; }}
            QScrollBar:horizontal {{ background: transparent; height: 6px; margin: 0 2px; }}
            QScrollBar::handle:horizontal {{ background: {border}; border-radius: 3px; min-width: 24px; }}
            QScrollBar::handle:horizontal:hover {{ background: {accent}; }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; width: 0; border: none; }}
            QComboBox {{
                background: {btn_bg}; color: {text};
                border: 1px solid {border}; border-radius: 5px;
                padding: 3px 6px; font-size: 10px;
            }}
            QComboBox::drop-down {{ border: none; width: 16px; }}
            QComboBox QAbstractItemView {{
                background: {bg}; color: {text};
                border: 1px solid {border};
                selection-background-color: {accent};
                selection-color: #0c0d14;
            }}
            QPushButton {{
                background: {btn_bg}; color: {text};
                border: 1px solid {border}; border-radius: 5px;
                padding: 1px 4px; font-size: 10px;
            }}
            QPushButton:hover {{ border-color: {accent}; }}
            QPushButton:checked {{
                background: {accent}; color: #0c0d14;
                border-color: {accent}; font-weight: bold;
            }}
            QPushButton#mixerIconBtn {{
                background: transparent; border: 1px solid transparent; padding: 1px;
            }}
            QPushButton#mixerIconBtn:hover {{ background: {btn_bg}; border-color: {border}; }}
            QPushButton#mixerCloseBtn:hover {{ border-color: #f7768e; color: #f7768e; }}
            QSlider::groove:horizontal {{ height: 5px; background: {border}; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
            QSlider::handle:horizontal {{
                background: {text}; border: 1px solid {accent};
                width: 12px; height: 12px; margin: -4px 0; border-radius: 6px;
            }}
            QSlider::groove:vertical {{ width: 6px; background: {border}; border-radius: 3px; }}
            QSlider::add-page:vertical {{ background: {accent}; border-radius: 3px; }}
            QSlider::handle:vertical {{
                background: {text}; border: 1px solid {accent};
                width: 15px; height: 10px; margin: 0 -5px; border-radius: 5px;
            }}
        """)
        self._rendered_sig = None
        if self._snapshot is not None:
            self.apply_snapshot(self._snapshot)

    def retranslate_ui(self):
        self._update_header_title()
        for key, label in PRESET_LABELS:
            if key in self._preset_btns:
                self._preset_btns[key].setToolTip(self._tr(label))
        self.btn_inactive.setToolTip(self._tr('Показывать неактивные приложения'))
        self.btn_pin.setToolTip(self._tr('Закрепить как отдельный виджет'))
        self.btn_more.setToolTip(self._tr('Меню микшера'))
        self.btn_close.setToolTip(self._tr('Закрыть'))
        self._rendered_sig = None
        if self._snapshot is not None:
            self.apply_snapshot(self._snapshot)

    def apply_opacity(self, value: Optional[float] = None):
        raw = self.controller.cfg.get('mixer_opacity', 0.96) if value is None else value
        try:
            op = max(0.30, min(1.0, float(raw)))
        except (TypeError, ValueError):
            op = 0.96
        self.controller.cfg['mixer_opacity'] = op
        self.setWindowOpacity(op)
        return op

    def _sync_meter_timer(self):
        if self.isVisible() and self._show_meters():
            if not self._meter_timer.isActive():
                self._meter_timer.start()
        elif self._meter_timer.isActive():
            self._meter_timer.stop()

    def _flush_saved_geometry(self):
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()

    def _show_mixer_menu(self, global_pos: Optional[QPoint] = None):
        self._menu_open = True
        try:
            menu = QMenu(self)
            menu.setStyleSheet(get_menu_stylesheet(self._theme()))
            if hasattr(self.controller, '_open_organized_settings'):
                menu.addAction(self._tr('Настройки микшера…'), self.controller._open_organized_settings)
            prof_menu = menu.addMenu(self._tr('🎛 Профили звука'))
            prof_menu.setStyleSheet(menu.styleSheet())
            from hud_polish import sanitize_audio_profiles
            profiles = sanitize_audio_profiles(self.controller.cfg.get('mixer_audio_profiles'))
            if profiles:
                for pname in profiles:
                    prof_menu.addAction(pname, lambda _c=False, n=pname: self._apply_audio_profile(n))
                prof_menu.addSeparator()
            else:
                empty_act = prof_menu.addAction(self._tr('Профилей пока нет'))
                empty_act.setEnabled(False)
            prof_menu.addAction(self._tr('💾 Сохранить профиль звука…'), self._save_audio_profile_dialog)
            if profiles:
                del_menu = prof_menu.addMenu(self._tr('🗑 Удалить профиль'))
                del_menu.setStyleSheet(menu.styleSheet())
                for pname in profiles:
                    del_menu.addAction(pname, lambda _c=False, n=pname: self._delete_audio_profile(n))
            menu.addAction(self._tr('Сбросить размер'), self.reset_current_size)
            menu.addSeparator()
            menu.addAction(self._tr('Выключить микшер полностью'), self._disable_mixer_completely)
            pos = global_pos if global_pos is not None else self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height()))
            menu.exec(pos)
        finally:
            self._menu_open = False

    def _save_audio_profile_dialog(self):
        from qt_compat.QtWidgets import QInputDialog
        from hud_polish import sanitize_audio_profiles, snapshot_to_audio_profile
        name, ok = QInputDialog.getText(self, self._tr('🎛 Профили звука'), self._tr('Название профиля звука:'))
        if not ok or not (name or '').strip():
            return
        clean = name.strip()[:40]
        snap = self._snapshot or self._backend.snapshot(include_inactive=True)
        profiles = sanitize_audio_profiles(self.controller.cfg.get('mixer_audio_profiles'))
        profiles[clean] = snapshot_to_audio_profile(snap)
        self.controller.cfg['mixer_audio_profiles'] = sanitize_audio_profiles(profiles)
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        if hasattr(self.controller, '_show_toast'):
            self.controller._show_toast(f"{self._tr('Профиль звука сохранён')}: {clean}")

    def _apply_audio_profile(self, name: str):
        from hud_polish import apply_audio_profile_to_backend, sanitize_audio_profiles
        profiles = sanitize_audio_profiles(self.controller.cfg.get('mixer_audio_profiles'))
        prof = profiles.get(name)
        if not prof:
            return
        apply_audio_profile_to_backend(self._backend, prof)
        self._rendered_sig = None
        self.refresh_from_backend()
        if hasattr(self.controller, '_show_toast'):
            self.controller._show_toast(f"{self._tr('Профиль звука применён')}: {name}")

    def _delete_audio_profile(self, name: str):
        from hud_polish import sanitize_audio_profiles
        profiles = sanitize_audio_profiles(self.controller.cfg.get('mixer_audio_profiles'))
        if profiles.pop(name, None) is not None:
            self.controller.cfg['mixer_audio_profiles'] = profiles
            if hasattr(self.controller, '_persist_settings'):
                self.controller._persist_settings()

    def _disable_mixer_completely(self):
        from hud_actions import disable_audio_mixer
        disable_audio_mixer(self.controller)

    def reset_current_size(self):
        sizes = self.controller.cfg.get('mixer_sizes')
        if isinstance(sizes, dict):
            sizes.pop(self._preset(), None)
        else:
            self.controller.cfg['mixer_sizes'] = {}
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        if self._snapshot is not None:
            self.apply_snapshot(self._snapshot)
        else:
            self.refresh_from_backend()
        if not self._detached:
            self._position_near_controller()
        else:
            self._clamp_to_screen()

    # ── Actions ──────────────────────────────────────────────────────────────

    def set_preset(self, preset: str):
        if preset not in MIXER_PRESETS:
            return
        self.controller.cfg['mixer_preset'] = preset
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._sync_preset_buttons()
        self._vol_write_hold.clear()
        self._rendered_sig = None
        if self._snapshot is not None:
            self.apply_snapshot(self._snapshot)
        if not self._detached:
            self._position_near_controller()
        else:
            self._clamp_to_screen()

    def _toggle_inactive(self, checked: bool):
        self.controller.cfg['mixer_show_inactive'] = bool(checked)
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        self.refresh_from_backend()

    def _toggle_detached(self, checked: bool):
        self._detached = bool(checked)
        self.controller.cfg['mixer_detached_pos'] = [self.x(), self.y()] if checked else None
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()

    def _set_volume(self, key: str, pct: int):
        v = clamp_percent(pct)
        self._vol_write_hold[key] = (v, time.monotonic() + 0.65)
        if key == '_master':
            self._backend.set_master_volume(v)
        elif key == '_mic':
            if hasattr(self._backend, 'set_mic_volume'):
                self._backend.set_mic_volume(v)
        else:
            self._backend.set_app_volume(key, v)
        if key in self._controls and 'pct' in self._controls[key]:
            self._controls[key]['pct'].setText(f'{v}%')

    def _effective_polled_volume(self, key: str, reported: int) -> int:
        rep = clamp_percent(reported)
        hold = self._vol_write_hold.get(key)
        if hold is None:
            return rep
        target, deadline = hold
        if time.monotonic() >= deadline or abs(rep - target) <= 1:
            self._vol_write_hold.pop(key, None)
            return rep
        return target

    def _set_mute(self, key: str, muted: bool):
        if key == '_master':
            self._backend.set_master_mute(muted)
        elif key == '_mic':
            if hasattr(self._backend, 'set_mic_mute'):
                self._backend.set_mic_mute(muted)
        else:
            self._backend.set_app_mute(key, muted)
        self.refresh_from_backend()

    def _select_device(self, device_id: str):
        if not device_id:
            return
        self._backend.set_default_device(device_id)
        QTimer.singleShot(80, self.refresh_from_backend)

    def _toggle_pin_app(self, app_key: str):
        pinned = list(self.controller.cfg.get('mixer_pinned_apps', []))
        if app_key in pinned:
            pinned.remove(app_key)
        else:
            pinned.append(app_key)
        self.controller.cfg['mixer_pinned_apps'] = pinned
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        self.refresh_from_backend()

    def _hide_app(self, app_key: str):
        hidden = list(self.controller.cfg.get('mixer_hidden_apps', []))
        if app_key not in hidden:
            hidden.append(app_key)
        self.controller.cfg['mixer_hidden_apps'] = hidden
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        self.refresh_from_backend()

    def _hide_device(self, device_id: str):
        hidden = list(self.controller.cfg.get('mixer_hidden_devices', []))
        if device_id in hidden:
            hidden.remove(device_id)
        else:
            hidden.append(device_id)
        self.controller.cfg['mixer_hidden_devices'] = hidden
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        self.refresh_from_backend()

    def _reset_hidden(self):
        self.controller.cfg['mixer_hidden_apps'] = []
        self.controller.cfg['mixer_hidden_devices'] = []
        if hasattr(self.controller, '_persist_settings'):
            self.controller._persist_settings()
        self._rendered_sig = None
        self.refresh_from_backend()

    def _show_app_context_menu(self, ch: AppAudioChannel, global_pos: QPoint):
        self._menu_open = True
        try:
            menu = QMenu(self)
            menu.setStyleSheet(get_menu_stylesheet(self._theme()))
            act_mute = menu.addAction(self._tr('Включить звук' if ch.muted else 'Отключить звук'))
            act_mute.triggered.connect(lambda: self._set_mute(ch.key, not ch.muted))
            act_pin = menu.addAction(self._tr('Открепить сверху' if ch.pinned else 'Закрепить сверху'))
            act_pin.triggered.connect(lambda: self._toggle_pin_app(ch.key))
            act_hide = menu.addAction(self._tr('Скрыть из микшера'))
            act_hide.triggered.connect(lambda: self._hide_app(ch.key))
            if self.controller.cfg.get('mixer_hidden_apps') or self.controller.cfg.get('mixer_hidden_devices'):
                menu.addSeparator()
                act_rst = menu.addAction(self._tr('Показать все скрытые'))
                act_rst.triggered.connect(self._reset_hidden)
            menu.exec(global_pos)
        finally:
            self._menu_open = False

    def _show_device_context_menu(self, dev: PlaybackDevice, global_pos: QPoint):
        self._menu_open = True
        try:
            menu = QMenu(self)
            menu.setStyleSheet(get_menu_stylesheet(self._theme()))
            hidden = set(self.controller.cfg.get('mixer_hidden_devices', []))
            act_use = menu.addAction(self._tr('Выбрать по умолчанию'))
            act_use.triggered.connect(lambda: self._select_device(dev.id))
            act_hid = menu.addAction(self._tr('Показывать при переключении' if dev.id in hidden else 'Скрыть из переключения'))
            act_hid.triggered.connect(lambda: self._hide_device(dev.id))
            menu.exec(global_pos)
        finally:
            self._menu_open = False

    # ── Layout Clearing & Preset Builders ────────────────────────────────────

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            else:
                sub = item.layout()
                if sub is not None:
                    self._clear_layout(sub)
                    sub.setParent(None)

    def _clear_body(self):
        self._controls.clear()
        self._clear_layout(self._body_layout)

    def _make_device_combo(self, devices: tuple[PlaybackDevice, ...], default_id: str, width: Optional[int] = None) -> QComboBox:
        cb = QComboBox()
        cb.setObjectName('mixerDeviceCombo')
        cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(14)
        if width:
            cb.setMinimumWidth(min(120, width))
            cb.setMaximumWidth(max(220, width))
        for d in devices:
            cb.addItem(f'{_device_glyph(d.name)} {d.name}', d.id)
        idx = cb.findData(default_id)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        cb.currentIndexChanged.connect(lambda _i: self._select_device(cb.currentData()))
        return cb

    def _slider_widget(self, key: str, value: int, orientation=Qt.Orientation.Horizontal) -> _WheelSlider:
        sl = _WheelSlider(orientation, self._step)
        sl.setValue(clamp_percent(value))
        sl.sliderPressed.connect(lambda: setattr(self, '_dragging_slider', True))
        sl.sliderReleased.connect(lambda: setattr(self, '_dragging_slider', False))
        sl.valueChanged.connect(lambda v, k=key: self._set_volume(k, v))
        return sl

    def _apply_preset_size(self, preset: str, def_w: int, def_h: int, min_w: int, min_h: int):
        self.setMinimumSize(min_w, min_h)
        self.setMaximumSize(1600, 1200)
        sizes = self.controller.cfg.get('mixer_sizes')
        saved = sizes.get(preset) if isinstance(sizes, dict) else None
        if isinstance(saved, (list, tuple)) and len(saved) == 2:
            try:
                sw = max(min_w, min(1600, int(round(float(saved[0])))))
                sh = max(min_h, min(1200, int(round(float(saved[1])))))
                self.resize(sw, sh)
                return
            except (TypeError, ValueError):
                pass
        self.resize(max(min_w, int(def_w)), max(min_h, int(def_h)))

    def _build_preset_ui(self, snap: MixerSnapshot):
        self._building_ui = True
        try:
            self._build_preset_ui_inner(snap)
        finally:
            self._building_ui = False

    @staticmethod
    def _gamebar_columns(width: int) -> int:
        if width >= 860:
            return 4
        if width >= 620:
            return 3
        return 2

    def _build_preset_ui_inner(self, snap: MixerSnapshot):
        self._clear_body()
        self._update_header_title()
        preset = self._preset()
        t = self._theme()
        accent = t.get('accent', '#7aa2f7')
        bg_bar = t.get('border', '#394257')
        text_c = t.get('text', '#e6ecf9')
        muted_c = t.get('text_muted', '#8b95b0')
        show_m = self._show_meters()

        if preset == 'flyout':
            # 1. EarTrumpet / Win11 Flyout — classic vertical list (whole-card wheel)
            if snap.devices:
                self._body_layout.addWidget(self._make_device_combo(snap.devices, snap.default_device_id))
            msl = self._slider_widget('_master', snap.master_volume)
            m_toggle = lambda: self._set_mute('_master', not (self._snapshot.master_muted if self._snapshot else snap.master_muted))
            m_card = _VolumeCard(msl, self._step, on_mute=m_toggle)
            m_card.setObjectName('mixerMasterTile')
            ml = QVBoxLayout(m_card); ml.setContentsMargins(8, 6, 8, 6); ml.setSpacing(3)
            mr = QHBoxLayout(); mr.setSpacing(6)
            mb = QPushButton('🔇' if snap.master_muted else '🔊'); mb.setObjectName('mixerIconBtn'); mb.setFixedSize(24, 22)
            mb.clicked.connect(m_toggle)
            mlbl = _ElideLabel(self._tr('Общая громкость')); mlbl.setStyleSheet('font-weight:bold;font-size:10px;')
            mpct = QLabel('🔇' if snap.master_muted else f'{snap.master_volume}%'); mpct.setObjectName('mixerPct'); mpct.setFixedWidth(34); mpct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            mpct.setStyleSheet(f'color: {muted_c if snap.master_muted else text_c};')
            mr.addWidget(mb); mr.addWidget(mlbl, 1); mr.addWidget(mpct)
            ml.addLayout(mr); ml.addWidget(msl)
            mvu = _LevelBar(False, accent, bg_bar)
            if show_m:
                mvu.set_peak(snap.master_peak, instant=True); ml.addWidget(mvu)
            self._controls['_master'] = {'btn': mb, 'slider': msl, 'pct': mpct, 'meter': mvu if show_m else None, 'card': m_card}
            self._body_layout.addWidget(m_card)

            scroll = QScrollArea(); scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            holder = QWidget(); hl = QVBoxLayout(holder); hl.setContentsMargins(0, 0, 2, 0); hl.setSpacing(5)
            if not snap.apps:
                empty = QLabel(self._tr('Нет активных аудиоприложений')); empty.setObjectName('mixerMuted'); empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
                hl.addWidget(empty)
            for ch in snap.apps:
                sl = self._slider_widget(ch.key, ch.volume)
                c_toggle = lambda _c=False, k=ch.key: self._set_mute(k, not self._is_app_muted(k))
                card = _VolumeCard(sl, self._step, on_mute=lambda k=ch.key: self._set_mute(k, not self._is_app_muted(k)))
                card.setObjectName('mixerTile')
                card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                card.customContextMenuRequested.connect(lambda pos, c=ch, w=card: self._show_app_context_menu(c, w.mapToGlobal(pos)))
                cl = QVBoxLayout(card); cl.setContentsMargins(7, 5, 7, 5); cl.setSpacing(3)
                top = QHBoxLayout(); top.setSpacing(6)
                ib = QPushButton(); ib.setObjectName('mixerIconBtn'); ib.setIcon(self._app_icon(ch)); ib.setFixedSize(22, 20)
                ib.setToolTip(self._tr('Отключить звук' if not ch.muted else 'Включить звук'))
                ib.clicked.connect(c_toggle)
                nm = _ElideLabel(('★ ' if ch.pinned else '') + ch.name)
                nm.setToolTip(ch.name)
                nm.setStyleSheet(f'font-size:10px;color:{muted_c if ch.muted else text_c};')
                pct = QLabel('🔇' if ch.muted else f'{ch.volume}%'); pct.setObjectName('mixerPct'); pct.setFixedWidth(34); pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                pct.setStyleSheet(f'color: {muted_c if ch.muted else text_c};')
                top.addWidget(ib); top.addWidget(nm, 1); top.addWidget(pct)
                cl.addLayout(top); cl.addWidget(sl)
                vu = _LevelBar(False, accent, bg_bar)
                if show_m:
                    vu.set_peak(ch.peak, instant=True); cl.addWidget(vu)
                self._controls[ch.key] = {'btn': ib, 'name': nm, 'slider': sl, 'pct': pct, 'meter': vu if show_m else None, 'card': card}
                hl.addWidget(card)
            hl.addStretch(1)
            scroll.setWidget(holder)
            self._body_layout.addWidget(scroll, 1)
            h_est = min(460, 152 + max(1, len(snap.apps)) * 72)
            self._apply_preset_size('flyout', 336, h_est, 270, 220)

        elif preset == 'console':
            # 2. Studio Console — adaptive vertical faders with whole-column wheel
            if snap.devices:
                self._body_layout.addWidget(self._make_device_combo(snap.devices, snap.default_device_id))
            row_wrap = QScrollArea(); row_wrap.setWidgetResizable(True)
            row_wrap.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            strip_host = QWidget(); sl_row = QHBoxLayout(strip_host); sl_row.setContentsMargins(0, 0, 0, 2); sl_row.setSpacing(6)

            def _add_fader(key, title, vol, muted, peak, is_master, icon_obj=None, app_ch=None):
                fader = self._slider_widget(key, vol, Qt.Orientation.Vertical)
                fader.setMinimumHeight(88)
                fader.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
                toggle_fn = lambda k=key: self._set_mute(k, not (self._snapshot.master_muted if k == '_master' and self._snapshot else self._is_app_muted(k)))
                col = _VolumeCard(fader, self._step, on_mute=toggle_fn)
                col.setObjectName('mixerMasterTile' if is_master else 'mixerTile')
                col.setMinimumSize(74, 200)
                col.setMaximumWidth(156)
                col.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                if app_ch is not None:
                    col.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    col.customContextMenuRequested.connect(lambda pos, c=app_ch, w=col: self._show_app_context_menu(c, w.mapToGlobal(pos)))
                vl = QVBoxLayout(col); vl.setContentsMargins(5, 7, 5, 6); vl.setSpacing(5)
                pct = QLabel(f'{vol}%'); pct.setObjectName('mixerPct'); pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
                pct.setStyleSheet(f'color: {muted_c if muted else text_c};')
                vl.addWidget(pct)
                mid = QHBoxLayout(); mid.setSpacing(6); mid.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                mid.addWidget(fader)
                vu = _LevelBar(True, accent, bg_bar)
                if show_m:
                    vu.set_peak(peak, instant=True); mid.addWidget(vu)
                vl.addLayout(mid, 1)
                nm = _ElideLabel(title); nm.setAlignment(Qt.AlignmentFlag.AlignCenter); nm.setToolTip(title)
                nm.setStyleSheet(f'font-size:9.5px;color:{muted_c if muted else text_c};' + ('font-weight:bold;' if is_master else ''))
                vl.addWidget(nm)
                mb = QPushButton('M')
                mb.setCheckable(True); mb.setChecked(muted); mb.setFixedHeight(22)
                if icon_obj is not None:
                    mb.setIcon(icon_obj)
                mb.clicked.connect(lambda _c=False, k=key: self._set_mute(k, not (self._snapshot.master_muted if k == '_master' and self._snapshot else self._is_app_muted(k))))
                vl.addWidget(mb)
                self._controls[key] = {'pct': pct, 'slider': fader, 'meter': vu if show_m else None, 'btn': mb, 'name': nm, 'card': col}
                sl_row.addWidget(col, 1)

            _add_fader('_master', 'MASTER', snap.master_volume, snap.master_muted, snap.master_peak, True)
            for ch in snap.apps:
                _add_fader(ch.key, ch.name, ch.volume, ch.muted, ch.peak, False, self._app_icon(ch), ch)
            if 1 + len(snap.apps) < 2:
                sl_row.addStretch(1)
            row_wrap.setWidget(strip_host)
            self._body_layout.addWidget(row_wrap, 1)
            cols = max(3, min(7, 1 + len(snap.apps)))
            self._apply_preset_size('console', max(350, cols * 82 + 28), 310, 280, 260)

        elif preset == 'gamebar':
            # 3. Game Bar / Sonar — 1-click device pills + adaptive 2/3/4-column grid
            if snap.devices:
                dev_row = QHBoxLayout(); dev_row.setSpacing(4)
                hidden_d = set(self.controller.cfg.get('mixer_hidden_devices', []))
                vis_devs = [d for d in snap.devices if d.id not in hidden_d or d.is_default]
                for d in (vis_devs or snap.devices)[:5]:
                    db = QPushButton(f'{_device_glyph(d.name)} {_short_device_label(d.name, 12)}')
                    db.setCheckable(True); db.setChecked(d.is_default)
                    db.setToolTip(d.name)
                    db.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    db.customContextMenuRequested.connect(lambda pos, dev=d, w=db: self._show_device_context_menu(dev, w.mapToGlobal(pos)))
                    db.clicked.connect(lambda _c=False, did=d.id: self._select_device(did))
                    dev_row.addWidget(db)
                dev_row.addStretch(1)
                self._body_layout.addLayout(dev_row)
            items = [('_master', None)] + [(ch.key, ch) for ch in snap.apps]
            sizes = self.controller.cfg.get('mixer_sizes')
            saved_w = sizes.get('gamebar', [486, 0])[0] if isinstance(sizes, dict) and isinstance(sizes.get('gamebar'), (list, tuple)) else 486
            cols = self._gamebar_columns(max(self.width(), int(saved_w)))
            self._gamebar_cols = cols
            grid_scroll = QScrollArea(); grid_scroll.setWidgetResizable(True)
            grid_host = QWidget(); grid = QGridLayout(grid_host); grid.setContentsMargins(0, 0, 2, 0); grid.setSpacing(6)
            for idx, (k, ch) in enumerate(items):
                is_m = ch is None
                sl = self._slider_widget('_master' if is_m else ch.key, snap.master_volume if is_m else ch.volume)
                if is_m:
                    toggle_fn = lambda: self._set_mute('_master', not (self._snapshot.master_muted if self._snapshot else snap.master_muted))
                else:
                    toggle_fn = lambda kk=ch.key: self._set_mute(kk, not self._is_app_muted(kk))
                tile = _VolumeCard(sl, self._step, on_mute=toggle_fn)
                tile.setObjectName('mixerMasterTile' if is_m else 'mixerTile')
                tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                if ch is not None:
                    tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    tile.customContextMenuRequested.connect(lambda pos, c=ch, w=tile: self._show_app_context_menu(c, w.mapToGlobal(pos)))
                tl = QVBoxLayout(tile); tl.setContentsMargins(8, 6, 8, 6); tl.setSpacing(3)
                top = QHBoxLayout(); top.setSpacing(5)
                if is_m:
                    mb = QPushButton('🔇' if snap.master_muted else '🔊'); mb.setObjectName('mixerIconBtn'); mb.setFixedSize(22, 20)
                    mb.clicked.connect(toggle_fn)
                    lbl = _ElideLabel('MASTER'); lbl.setStyleSheet('font-weight:bold;font-size:10px;')
                    pct = QLabel('🔇' if snap.master_muted else f'{snap.master_volume}%'); pct.setObjectName('mixerPct')
                    pct.setStyleSheet(f'color: {muted_c if snap.master_muted else text_c};')
                    vu = _LevelBar(False, accent, bg_bar)
                    if show_m: vu.set_peak(snap.master_peak, instant=True)
                else:
                    mb = QPushButton(); mb.setObjectName('mixerIconBtn'); mb.setIcon(self._app_icon(ch)); mb.setFixedSize(22, 20)
                    mb.clicked.connect(lambda _c=False, kk=ch.key: self._set_mute(kk, not self._is_app_muted(kk)))
                    lbl = _ElideLabel(('★ ' if ch.pinned else '') + ch.name); lbl.setToolTip(ch.name)
                    lbl.setStyleSheet(f'font-size:10px;color:{muted_c if ch.muted else text_c};')
                    pct = QLabel('🔇' if ch.muted else f'{ch.volume}%'); pct.setObjectName('mixerPct')
                    pct.setStyleSheet(f'color: {muted_c if ch.muted else text_c};')
                    vu = _LevelBar(False, accent, bg_bar)
                    if show_m: vu.set_peak(ch.peak, instant=True)
                top.addWidget(mb); top.addWidget(lbl, 1); top.addWidget(pct)
                tl.addLayout(top); tl.addWidget(sl)
                if show_m: tl.addWidget(vu)
                self._controls[k] = {'btn': mb, 'pct': pct, 'slider': sl, 'meter': vu if show_m else None, 'name': lbl, 'card': tile}
                grid.addWidget(tile, idx // cols, idx % cols)
            rows = max(1, (len(items) + cols - 1) // cols)
            grid.setRowStretch(rows, 1)
            grid_scroll.setWidget(grid_host)
            self._body_layout.addWidget(grid_scroll, 1)
            self._apply_preset_size('gamebar', 486, min(360, 108 + rows * 62), 360, 200)

        elif preset == 'strip':
            # 4. Dock Strip — scrollable horizontal ribbon with expanding wheel/click pills
            s_wrap = QScrollArea(); s_wrap.setWidgetResizable(True)
            s_wrap.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            s_wrap.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            s_host = QWidget(); bar = QHBoxLayout(s_host); bar.setContentsMargins(0, 0, 0, 0); bar.setSpacing(5)
            if snap.devices:
                bar.addWidget(self._make_device_combo(snap.devices, snap.default_device_id, width=140))
            m_pill = _NanoVolumeBar(
                '_master', 'Master', snap.master_volume, snap.master_muted, snap.master_peak if show_m else 0.0, True, t,
                self._set_volume, self._set_mute, self._step, compact_pill=True,
            )
            bar.addWidget(m_pill, 1)
            self._controls['_master'] = {'nano': m_pill}
            for ch in snap.apps:
                ap = _NanoVolumeBar(
                    ch.key, ch.name, ch.volume, ch.muted, ch.peak if show_m else 0.0, False, t,
                    self._set_volume, self._set_mute, self._step, icon=self._app_icon(ch), compact_pill=True,
                )
                ap.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                ap.customContextMenuRequested.connect(lambda pos, c=ch, w=ap: self._show_app_context_menu(c, w.mapToGlobal(pos)))
                bar.addWidget(ap, 1)
                self._controls[ch.key] = {'nano': ap}
            if not snap.apps:
                bar.addStretch(1)
            s_wrap.setWidget(s_host)
            self._body_layout.addWidget(s_wrap, 1)
            count = 1 + min(5, len(snap.apps))
            self._apply_preset_size('strip', max(390, (148 if snap.devices else 0) + count * 121 + 26), 86, 340, 76)

        else:
            # 5. Nano-Pills ('compact') — minimal interactive progress-bar sliders
            if snap.devices:
                self._body_layout.addWidget(self._make_device_combo(snap.devices, snap.default_device_id))
            m_bar = _NanoVolumeBar(
                '_master', 'Master', snap.master_volume, snap.master_muted, snap.master_peak if show_m else 0.0, True, t,
                self._set_volume, self._set_mute, self._step,
            )
            self._body_layout.addWidget(m_bar)
            self._controls['_master'] = {'nano': m_bar}
            c_scroll = QScrollArea()
            c_scroll.setWidgetResizable(True)
            c_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            holder = QWidget()
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(0, 0, 2, 0)
            hl.setSpacing(5)
            for ch in snap.apps:
                ab = _NanoVolumeBar(
                    ch.key, ('★ ' if ch.pinned else '') + ch.name, ch.volume, ch.muted, ch.peak if show_m else 0.0, False, t,
                    self._set_volume, self._set_mute, self._step, icon=self._app_icon(ch),
                )
                ab.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                ab.customContextMenuRequested.connect(lambda pos, c=ch, w=ab: self._show_app_context_menu(c, w.mapToGlobal(pos)))
                hl.addWidget(ab)
                self._controls[ch.key] = {'nano': ab}
            hl.addStretch(1)
            c_scroll.setWidget(holder)
            self._body_layout.addWidget(c_scroll, 1)
            self._apply_preset_size('compact', 268, min(390, 122 + max(1, len(snap.apps)) * 34), 238, 160)

        if getattr(snap, 'has_mic', False):
            mic_sl = self._slider_widget('_mic', snap.mic_volume)
            mic_toggle = lambda: self._set_mute('_mic', not (self._snapshot.mic_muted if self._snapshot else snap.mic_muted))
            mic_bar = _VolumeCard(mic_sl, self._step, on_mute=mic_toggle)
            mic_bar.setObjectName('mixerTile')
            mic_bar.setToolTip(f"{self._tr('Микрофон')}: {snap.mic_name or ''}".strip(': '))
            mbl = QHBoxLayout(mic_bar)
            mbl.setContentsMargins(7, 4, 7, 4)
            mbl.setSpacing(6)
            mic_btn = QPushButton('🔇' if snap.mic_muted else '🎙')
            mic_btn.setObjectName('mixerIconBtn')
            mic_btn.setFixedSize(22, 20)
            mic_btn.setToolTip(self._tr('Отключить / включить микрофон'))
            mic_btn.clicked.connect(mic_toggle)
            mic_pct = QLabel('🔇' if snap.mic_muted else f'{snap.mic_volume}%')
            mic_pct.setObjectName('mixerPct')
            mic_pct.setFixedWidth(34)
            mic_pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            mic_pct.setStyleSheet(f'color: {muted_c if snap.mic_muted else text_c};')
            mbl.addWidget(mic_btn)
            mbl.addWidget(mic_sl, 1)
            mbl.addWidget(mic_pct)
            self._controls['_mic'] = {'btn': mic_btn, 'slider': mic_sl, 'pct': mic_pct, 'card': mic_bar}
            self._body_layout.addWidget(mic_bar)

    def _is_app_muted(self, key: str) -> bool:
        if self._snapshot:
            for ch in self._snapshot.apps:
                if ch.key == key:
                    return ch.muted
        return False

    def _update_in_place(self, snap: MixerSnapshot):
        t = self._theme()
        text_c = t.get('text', '#e6ecf9')
        muted_c = t.get('text_muted', '#8b95b0')
        if '_master' in self._controls:
            c = self._controls['_master']
            m_vol = self._effective_polled_volume('_master', snap.master_volume)
            if 'nano' in c:
                c['nano'].update_state('Master', m_vol, snap.master_muted, snap.master_peak if self._show_meters() else 0.0, t)
            else:
                if 'slider' in c and not self._dragging_slider and c['slider'].value() != m_vol:
                    prev = c['slider'].blockSignals(True)
                    c['slider'].setValue(m_vol)
                    c['slider'].blockSignals(prev)
                if 'pct' in c:
                    c['pct'].setText('🔇' if snap.master_muted and self._preset() != 'console' else f'{m_vol}%')
                    c['pct'].setStyleSheet(f'color: {muted_c if snap.master_muted else text_c};')
                if 'btn' in c:
                    if self._preset() == 'console':
                        c['btn'].setChecked(snap.master_muted)
                    else:
                        c['btn'].setText('🔇' if snap.master_muted else '🔊')
                if c.get('meter') is not None:
                    c['meter'].set_peak(snap.master_peak)
        for ch in snap.apps:
            c = self._controls.get(ch.key)
            if not c:
                continue
            ch_vol = self._effective_polled_volume(ch.key, ch.volume)
            if 'nano' in c:
                c['nano'].update_state(('★ ' if ch.pinned else '') + ch.name, ch_vol, ch.muted, ch.peak if self._show_meters() else 0.0, t, self._app_icon(ch))
            else:
                if 'slider' in c and not self._dragging_slider and c['slider'].value() != ch_vol:
                    prev = c['slider'].blockSignals(True)
                    c['slider'].setValue(ch_vol)
                    c['slider'].blockSignals(prev)
                if 'pct' in c:
                    c['pct'].setText('🔇' if ch.muted and self._preset() != 'console' else f'{ch_vol}%')
                    c['pct'].setStyleSheet(f'color: {muted_c if ch.muted else text_c};')
                if 'name' in c:
                    is_bold = self._preset() == 'console'
                    c['name'].setStyleSheet(f'font-size:{"9.5" if is_bold else "10"}px;color:{muted_c if ch.muted else text_c};')
                if 'btn' in c and self._preset() == 'console':
                    c['btn'].setChecked(ch.muted)
                elif 'btn' in c:
                    c['btn'].setToolTip(self._tr('Включить звук' if ch.muted else 'Отключить звук'))
                if c.get('meter') is not None:
                    c['meter'].set_peak(ch.peak)
        if '_mic' in self._controls and getattr(snap, 'has_mic', False):
            mc = self._controls['_mic']
            mic_v = self._effective_polled_volume('_mic', snap.mic_volume)
            if 'slider' in mc and not self._dragging_slider and mc['slider'].value() != mic_v:
                prev = mc['slider'].blockSignals(True)
                mc['slider'].setValue(mic_v)
                mc['slider'].blockSignals(prev)
            if 'pct' in mc:
                mc['pct'].setText('🔇' if snap.mic_muted else f'{mic_v}%')
                mc['pct'].setStyleSheet(f'color: {muted_c if snap.mic_muted else text_c};')
            if 'btn' in mc:
                mc['btn'].setText('🔇' if snap.mic_muted else '🎙')

    def apply_snapshot(self, snap: MixerSnapshot):
        self._snapshot = snap
        sig = (
            self._preset(),
            self._show_meters(),
            bool(getattr(snap, 'has_mic', False)),
            tuple((d.id, d.name, d.is_default) for d in snap.devices),
            tuple((c.key, c.pinned) for c in snap.apps),
            tuple(self.controller.cfg.get('mixer_hidden_devices', [])),
        )
        if sig != self._rendered_sig:
            self._rendered_sig = sig
            self._build_preset_ui(snap)
            if not self._detached and self.isVisible():
                self._position_near_controller()
        else:
            self._update_in_place(snap)

    def _on_structural_tick(self):
        if self._dragging_slider:
            return
        self.refresh_from_backend()

    def _poll_meters(self):
        if not self.isVisible() or not self._show_meters():
            if self._meter_timer.isActive():
                self._meter_timer.stop()
            return
        if not hasattr(self._backend, 'poll_peaks'):
            return
        master_peak, app_peaks = self._backend.poll_peaks()
        mc = self._controls.get('_master')
        if mc:
            if 'nano' in mc:
                mc['nano'].set_peak_target(master_peak)
                mc['nano'].step_animation()
            elif mc.get('meter') is not None:
                mc['meter'].set_peak(master_peak)
                mc['meter'].step_animation()
        for key, c in self._controls.items():
            if key == '_master':
                continue
            pk = float(app_peaks.get(key, 0.0) or 0.0)
            if 'nano' in c:
                c['nano'].set_peak_target(pk)
                c['nano'].step_animation()
            elif c.get('meter') is not None:
                c['meter'].set_peak(pk)
                c['meter'].step_animation()

    def refresh_from_backend(self):
        snap = self._backend.snapshot(
            include_inactive=self._show_inactive(),
            include_meters=self._show_meters(),
            pinned=self.controller.cfg.get('mixer_pinned_apps', []),
            hidden=self.controller.cfg.get('mixer_hidden_apps', []),
        )
        self.apply_snapshot(snap)

    # ── Positioning & Lifecycle (0% Idle CPU) ────────────────────────────────

    def _clamp_to_screen(self):
        scr = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if not scr:
            return
        area = scr.availableGeometry()
        x = max(area.left() + 4, min(self.x(), area.right() - self.width() - 4))
        y = max(area.top() + 4, min(self.y(), area.bottom() - self.height() - 4))
        self.move(x, y)

    def _position_near_controller(self, anchor: str = None):
        if anchor is None:
            anchor = getattr(self, '_last_anchor', 'hud')
        else:
            self._last_anchor = anchor
        saved = self.controller.cfg.get('mixer_detached_pos')
        if self._detached and isinstance(saved, (list, tuple)) and len(saved) == 2:
            self.move(int(saved[0]), int(saved[1]))
            self._clamp_to_screen()
            return
        if anchor == 'tray':
            cur = QCursor.pos()
            scr = QApplication.screenAt(cur) or QApplication.primaryScreen()
            if not scr:
                return
            area = scr.availableGeometry()
            x = min(area.right() - self.width() - 8, max(area.left() + 8, cur.x() - self.width() // 2))
            y = area.top() + 8 if cur.y() < area.center().y() else area.bottom() - self.height() - 8
            self.move(x, y)
            return
        hud = self.controller
        scr = (hud.screen() if hud and hud.isVisible() else None) or QApplication.primaryScreen()
        if not scr:
            return
        area = scr.availableGeometry()
        if hud and hud.isVisible():
            g = hud.geometry()
            x = g.left()
            y = g.top() - self.height() - 8
            if y < area.top() + 4:
                y = g.bottom() + 8
        else:
            x = area.right() - self.width() - 12
            y = area.bottom() - self.height() - 12
        x = max(area.left() + 4, min(x, area.right() - self.width() - 4))
        y = max(area.top() + 4, min(y, area.bottom() - self.height() - 4))
        self.move(x, y)

    def _cursor_over_controller_mixer_btn(self) -> bool:
        ctrl = self.controller
        if ctrl is None:
            return False
        pos = QCursor.pos()
        strip_extras = getattr(ctrl, '_strip_extras', None) or {}
        candidates = (
            getattr(ctrl, 'mixer_btn', None),
            getattr(ctrl, 'card_mixer_btn', None),
            strip_extras.get('mixer') if isinstance(strip_extras, dict) else None,
        )
        for btn in candidates:
            if btn is None:
                continue
            try:
                if btn.isVisible():
                    tl = btn.mapToGlobal(QPoint(0, 0))
                    if QRect(tl.x(), tl.y(), btn.width(), btn.height()).contains(pos):
                        return True
            except Exception:
                continue
        return False

    def show_smart(self, anchor: str = 'hud'):
        self._last_deact_hide_ts = 0.0
        self._suppress_next_toggle_until = 0.0
        self.apply_opacity()
        self.refresh_from_backend()
        self._position_near_controller(anchor=anchor)
        self.show()
        self.raise_()
        if not self._detached:
            self.activateWindow()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._poll_timer.isActive():
            self._poll_timer.start()
        self._sync_meter_timer()

    def hideEvent(self, event):
        if self._poll_timer.isActive():
            self._poll_timer.stop()
        if self._meter_timer.isActive():
            self._meter_timer.stop()
        if self._save_geom_timer.isActive():
            self._save_geom_timer.stop()
            self._flush_saved_geometry()
        if self._owns_backend:
            self._backend.release()
        super().hideEvent(event)

    def closeEvent(self, event):
        if self._poll_timer.isActive():
            self._poll_timer.stop()
        if self._meter_timer.isActive():
            self._meter_timer.stop()
        if self._save_geom_timer.isActive():
            self._save_geom_timer.stop()
            self._flush_saved_geometry()
        if self._owns_backend:
            self._backend.release()
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not getattr(self, '_building_ui', False) and self.isVisible():
            sizes = self.controller.cfg.get('mixer_sizes')
            if not isinstance(sizes, dict):
                sizes = {}
                self.controller.cfg['mixer_sizes'] = sizes
            sizes[self._preset()] = [self.width(), self.height()]
            self._save_geom_timer.start()
            if (self._preset() == 'gamebar' and self._snapshot is not None
                    and self._gamebar_columns(self.width()) != getattr(self, '_gamebar_cols', 2)):
                cur_w, cur_h = self.width(), self.height()
                self._rendered_sig = None
                self.apply_snapshot(self._snapshot)
                self.resize(cur_w, cur_h)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            dy = event.angleDelta().y()
            if dy:
                try:
                    step = max(1, min(15, int(self.controller.cfg.get('wheel_opacity_step', 5)))) / 100.0
                except Exception:
                    step = 0.05
                cur = float(self.controller.cfg.get('mixer_opacity', 0.96))
                op = self.apply_opacity(cur + (step if dy > 0 else -step))
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"{self._tr('Непрозрачность')}: {int(round(op * 100))}%",
                    self,
                    QRect(),
                    1200,
                )
                self._save_geom_timer.start()
            event.accept()
            return
        super().wheelEvent(event)

    def nativeEvent(self, eventType, message):
        if sys.platform == 'win32' and eventType == b'windows_generic_MSG':
            try:
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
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

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange:
            if not self.isActiveWindow() and not self._detached and not self._menu_open:
                active_pop = QApplication.activePopupWidget()
                if active_pop is None:
                    now = time.monotonic()
                    self._last_deact_hide_ts = now
                    if self._cursor_over_controller_mixer_btn():
                        self._suppress_next_toggle_until = now + 1.0
                    self.hide()
        super().changeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self._drag_pos = None
            if self._detached:
                self.controller.cfg['mixer_detached_pos'] = [self.x(), self.y()]
                if hasattr(self.controller, '_persist_settings'):
                    self.controller._persist_settings()
            event.accept()
            return
        super().mouseReleaseEvent(event)
