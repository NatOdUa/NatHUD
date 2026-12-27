"""Independent Qt view widgets. No transport or profile ownership."""
import ctypes
from ctypes import wintypes
import math
import time
from ui_locale import dialog_translator
from hud_accessibility import keyboard_slider_target
from qt_compat.QtCore import QEvent, Qt, QSize, QPoint, QRect, QTimer
from qt_compat.QtGui import QFont, QFontMetrics, QPainter, QColor, QCursor
from hud_geometry import hit_resize_margin, nchittest_edge
from qt_compat.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QSizeGrip, QSizePolicy, QTextEdit, QToolTip, QVBoxLayout, QWidget)

class KaraokeRibbon(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 3)
        layout.setSpacing(0)

        self.label = QLabel("")
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self.label.setStyleSheet("""
            QLabel {
                background: rgba(15, 17, 26, 0.90);
                color: #ffffff;
                border: 1px solid rgba(122, 162, 247, 0.5);
                border-radius: 11px;
                padding: 3px 12px;
            }
        """)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.label)
        self._current_text = ""

    def set_line(self, text, ambient_col=None):
        if not text:
            if self.isVisible():
                self.hide()
            self._current_text = ""
            return
        if text != self._current_text:
            self._current_text = text
            self.label.setText(f"🎤 {text}")
            if ambient_col:
                r, g, b = ambient_col
                self.label.setStyleSheet(f"""
                    QLabel {{
                        background: rgba(15, 17, 26, 0.92);
                        color: #ffffff;
                        border: 1px solid rgba({r}, {g}, {b}, 0.70);
                        border-radius: 11px;
                        padding: 3px 12px;
                    }}
                """)
            self.adjustSize()
        if not self.isVisible():
            self.show()

class ClickSlider(QSlider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._hover_formatter = None
        self._hover_tip_active = False
        self._last_hover_tip = None
        self._value_tip_until = 0.0
        self._ab_range = (None, None)
        self._ab_color = None

    def set_ab_markers(self, a_ratio, b_ratio, color_hex=None):
        new_range = (a_ratio, b_ratio)
        if (self._ab_range, self._ab_color) != (new_range, color_hex):
            self._ab_range = new_range
            self._ab_color = color_hex
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        a_r, b_r = self._ab_range
        if a_r is None:
            return
        painter = QPainter(self)
        try:
            w = max(1, self.width())
            h = max(1, self.height())
            cy = h // 2
            ax = max(0, min(w - 2, int(round(float(a_r) * (w - 1)))))
            base = QColor(self._ab_color or '#bb9af7')
            if b_r is not None:
                bx = max(ax + 1, min(w - 1, int(round(float(b_r) * (w - 1)))))
                band = QColor(base)
                band.setAlpha(105)
                painter.fillRect(QRect(ax, max(0, cy - 3), max(2, bx - ax), min(h, 6)), band)
                tick = QColor(base)
                tick.setAlpha(235)
                painter.fillRect(QRect(max(0, bx - 1), max(0, cy - 5), 2, min(h, 10)), tick)
            tick = QColor(base)
            tick.setAlpha(235)
            painter.fillRect(QRect(ax, max(0, cy - 5), 2, min(h, 10)), tick)
        finally:
            painter.end()

    def set_hover_formatter(self, formatter):
        self._hover_formatter = formatter
        self.setMouseTracking(formatter is not None)
        if formatter is None:
            self._hide_hover_tooltip()

    def _value_from_x(self, x: float) -> int:
        w = max(1, self.width())
        clamped = max(0.0, min(float(w), float(x)))
        return round(self.minimum() + clamped / w * (self.maximum() - self.minimum()))

    def _set_from_mouse(self, e):
        value = self._value_from_x(e.position().x())
        self.setSliderPosition(value)
        if self.hasTracking():
            self.setValue(value)

    def _hover_text_at(self, x: float):
        if self._hover_formatter is None or not self.isEnabled() or self.width() <= 0 or self.maximum() <= self.minimum():
            return None
        text = self._hover_formatter(self._value_from_x(x), self.minimum(), self.maximum())
        return str(text) if text else None

    def _place_tooltip_at_x(self, ix: int, text: str, duration_ms: int = 4000, *, rect_x: int | None = None, rect_w: int = 1):
        fm = QFontMetrics(QToolTip.font())
        tip_w = fm.horizontalAdvance(text) + 14
        tip_h = fm.height() + 12
        top_left = self.mapToGlobal(QPoint(ix, 0))
        bottom_y = self.mapToGlobal(QPoint(ix, self.height())).y()
        screen = QApplication.screenAt(top_left) or self.screen() or QApplication.primaryScreen()
        ag = (screen.availableGeometry() if hasattr(screen, 'availableGeometry') else screen.geometry()) if screen is not None else None
        qx = top_left.x() - tip_w // 2 - 2
        qy = top_left.y() - tip_h - 20
        if ag is not None:
            avail_bottom = ag.y() + ag.height()
            if qy + 16 + tip_h > avail_bottom:
                qy = top_left.y()
            elif qy + 16 < ag.top():
                qy = bottom_y - 12
            qx = max(ag.left(), min(ag.x() + ag.width() - tip_w, qx))
        rx = ix if rect_x is None else int(rect_x)
        QToolTip.showText(QPoint(qx, qy), text, self, QRect(rx, 0, max(1, rect_w), max(1, self.height())), max(1, int(duration_ms)))
        self._hover_tip_active = True
        self._last_hover_tip = (ix, text)

    def show_value_tooltip(self, value, text=None, duration_ms=1500):
        if not self.isEnabled() or self.width() <= 0 or self.maximum() <= self.minimum():
            return False
        clamped = max(float(self.minimum()), min(float(self.maximum()), float(value)))
        ratio = (clamped - self.minimum()) / float(self.maximum() - self.minimum())
        ix = int(round(max(0.0, min(float(self.width()), ratio * float(self.width())))))
        label = str(text) if text else (str(self._hover_formatter(clamped, self.minimum(), self.maximum())) if self._hover_formatter else f'{int(round(clamped))}')
        if not label:
            return False
        self._value_tip_until = time.monotonic() + max(0.4, min(3.0, float(duration_ms) / 1000.0))
        self._place_tooltip_at_x(ix, label, duration_ms=duration_ms, rect_x=0, rect_w=max(1, self.width()))
        return True

    def _show_hover_tooltip(self, x: float, force: bool = False):
        if self._hover_formatter is None:
            return
        if getattr(self.window(), '_live_resize', False):
            return
        text = self._hover_text_at(x)
        if not text:
            self._hide_hover_tooltip()
            return
        ix = int(round(max(0.0, min(float(max(1, self.width())), float(x)))))
        if not force and self._hover_tip_active and self._last_hover_tip == (ix, text) and QToolTip.isVisible():
            return
        self._place_tooltip_at_x(ix, text, duration_ms=4000)

    def _hide_hover_tooltip(self):
        if self._hover_tip_active:
            QToolTip.hideText()
            self._hover_tip_active = False
            self._last_hover_tip = None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._value_tip_until = 0.0
            self.setSliderDown(True)
            self._set_from_mouse(e)
            self._show_hover_tooltip(e.position().x(), force=True)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self._value_tip_until = 0.0
        if self.isSliderDown() and e.buttons() & Qt.MouseButton.LeftButton:
            self._set_from_mouse(e)
            self._show_hover_tooltip(e.position().x())
            e.accept()
            return
        if self._hover_formatter is not None and self.isEnabled():
            self._show_hover_tooltip(e.position().x())
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._hide_hover_tooltip()
        super().leaveEvent(e)

    def hideEvent(self, e):
        self._hide_hover_tooltip()
        super().hideEvent(e)

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip and self._hover_formatter is not None:
            if time.monotonic() < getattr(self, '_value_tip_until', 0.0):
                e.accept()
                return True
            if self.isEnabled():
                self._show_hover_tooltip(e.pos().x(), force=True)
            else:
                self._hide_hover_tooltip()
            e.accept()
            return True
        return super().event(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._set_from_mouse(e)
            self.setValue(self.sliderPosition())
            self.setSliderDown(False)  # Qt emits sliderReleased exactly once
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        keys = {Qt.Key.Key_Left:'left', Qt.Key.Key_Right:'right',
                Qt.Key.Key_Up:'up', Qt.Key.Key_Down:'down', Qt.Key.Key_Home:'home',
                Qt.Key.Key_End:'end', Qt.Key.Key_PageUp:'pageup', Qt.Key.Key_PageDown:'pagedown'}
        key=keys.get(e.key())
        if key is not None and self.isEnabled():
            # Prevent a flood of queued writes from held keys and never mix a drag with keys.
            if e.isAutoRepeat() or self.isSliderDown():
                e.accept()
                return
            target=keyboard_slider_target(key,self.value(),self.minimum(),self.maximum(),
                                          self.singleStep(),self.pageStep(),self.invertedControls())
            if target!=self.value():
                # The same scoped press/release contract as pointer input.
                self.setSliderDown(True)
                self.setSliderPosition(target)
                self.setValue(target)
                self.setSliderDown(False)
            e.accept()
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e):
        # Ignore slider wheel event and forward directly to main window for volume control
        e.ignore()
        p = self.window()
        if p and hasattr(p, 'wheelEvent') and p is not self:
            p.wheelEvent(e)

class StripTitleLabel(QLabel):
    """Paint elided text or opt-in smooth marquee (0% CPU when disabled, paused, or fits)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._marquee_enabled = False
        self._marquee_playing = False
        self._marquee_offset = 0
        self._marquee_pause_ticks = 54
        self._marquee_last_text = None
        self._marquee_timer = QTimer(self)
        self._marquee_timer.setInterval(33)
        self._marquee_timer.timeout.connect(self._marquee_step)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self):
        return QSize(0, super().sizeHint().height())

    def setText(self, text):
        s = str(text or '')
        if s != self._marquee_last_text:
            self._marquee_last_text = s
            self._marquee_offset = 0
            self._marquee_pause_ticks = 54
        super().setText(s)
        self._sync_marquee_timer()

    def set_marquee_enabled(self, enabled: bool):
        val = bool(enabled)
        if val != self._marquee_enabled:
            self._marquee_enabled = val
            self._marquee_offset = 0
            self._marquee_pause_ticks = 54
            self._sync_marquee_timer()
            self.update()

    def set_marquee_playing(self, playing: bool):
        val = bool(playing)
        if val != self._marquee_playing:
            self._marquee_playing = val
            if not val:
                self._marquee_offset = 0
                self._marquee_pause_ticks = 54
            self._sync_marquee_timer()
            self.update()

    def _marquee_overflows(self) -> bool:
        txt = self.text()
        if not txt or self.width() <= 0:
            return False
        return self.fontMetrics().horizontalAdvance(txt) > self.width() + 2

    def _sync_marquee_timer(self):
        should_run = (
            self._marquee_enabled
            and self._marquee_playing
            and self.isVisible()
            and self._marquee_overflows()
        )
        if should_run:
            if not self._marquee_timer.isActive():
                self._marquee_timer.start()
        else:
            if self._marquee_timer.isActive():
                self._marquee_timer.stop()

    def _marquee_step(self):
        if not (self._marquee_enabled and self._marquee_playing and self.isVisible() and self._marquee_overflows()):
            self._marquee_timer.stop()
            self._marquee_offset = 0
            self.update()
            return
        if self._marquee_pause_ticks > 0:
            self._marquee_pause_ticks -= 1
            return
        txt = self.text()
        gap = '   •   '
        cycle = max(1, self.fontMetrics().horizontalAdvance(txt + gap))
        self._marquee_offset = (self._marquee_offset + 1) % cycle
        if self._marquee_offset == 0:
            self._marquee_pause_ticks = 54
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_marquee_timer()

    def hideEvent(self, event):
        if self._marquee_timer.isActive():
            self._marquee_timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_marquee_timer()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        avail = max(0, self.width())
        txt = self.text()
        if self._marquee_enabled and self._marquee_playing and self._marquee_overflows():
            gap = '   •   '
            full = txt + gap
            cycle = max(1, self.fontMetrics().horizontalAdvance(full))
            x = -int(self._marquee_offset)
            h = self.height()
            painter.drawText(x, 0, cycle + avail, h, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), full)
            painter.drawText(x + cycle, 0, cycle + avail, h, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), full)
        else:
            elided = self.fontMetrics().elidedText(txt, Qt.TextElideMode.ElideRight, avail)
            painter.drawText(self.rect(), int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), elided)

class LyricsWindow(QWidget):
    def __init__(self, parent_player=None):
        super().__init__()
        self.ui = dialog_translator(parent_player)
        self.player = parent_player
        self.setWindowTitle(self.ui("Текст песни — NatHUD"))
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(380, 420)
        self.setMinimumSize(260, 180)
        self._drag_pos = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.card = QFrame(self)
        self.card.setObjectName("LyricsCard")
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(6)

        self.icon_lbl = QLabel("📜")
        self.icon_lbl.setStyleSheet("QLabel { font-size: 13px; }")
        hdr.addWidget(self.icon_lbl)

        self.title_lbl = QLabel(self.ui("Текст песни"))
        self.title_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.title_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.title_lbl.setMinimumWidth(0)
        self.title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._full_title = self.title_lbl.text()
        hdr.addWidget(self.title_lbl, 1)

        self.close_btn = QPushButton("✕")
        self.close_btn.setAccessibleName(self.ui("Закрыть"))
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.clicked.connect(self.hide)
        hdr.addWidget(self.close_btn)
        cl.addLayout(hdr)

        # Scrollable Text Area
        self.text_edit = QTextEdit()
        self.text_edit.setAccessibleName(self.ui("Текст песни"))
        self.text_edit.setReadOnly(True)
        self.text_edit.setFont(QFont("Segoe UI", 10))
        cl.addWidget(self.text_edit)

        # Micro Grip in bottom-right corner
        grip_box = QHBoxLayout()
        grip_box.addStretch()
        grip = QSizeGrip(self)
        grip.setStyleSheet("background: transparent; width: 10px; height: 10px;")
        grip_box.addWidget(grip)
        cl.addLayout(grip_box)

        layout.addWidget(self.card)

        self.card.mousePressEvent = self.mousePressEvent
        self.card.mouseMoveEvent = self.mouseMoveEvent
        self.card.mouseReleaseEvent = self.mouseReleaseEvent

        if self.player and hasattr(self.player, 'current_theme'):
            self.apply_theme(self.player.current_theme)

    def apply_theme(self, t):
        self.card.setStyleSheet(f"""
            QFrame#LyricsCard {{
                background-color: {t['bg']};
                border: 1px solid {t['border']};
                border-radius: 10px;
            }}
        """)
        self.icon_lbl.setStyleSheet(f"QLabel {{ font-size: 13px; color: {t['accent_sec']}; }}")
        self.title_lbl.setStyleSheet(f"QLabel {{ color: {t['text']}; }}")
        self.close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {t['text_muted']};
                border: none;
                border-radius: 4px;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background: {t['btn_bg']};
                color: {t['text']};
            }}
        """)
        self.text_edit.setStyleSheet(f"""
            QTextEdit {{
                background-color: {t['surface']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 6px;
                padding: 10px;
                line-height: 1.45;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t['btn_border']};
                min-height: 20px;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {t['accent']};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

    def nativeEvent(self, eventType, message):
        if eventType == b"windows_generic_MSG":
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == 0x0024: # WM_GETMINMAXINFO — explicit tiny native tracking floor
                    class MinMaxInfo(ctypes.Structure):
                        _fields_=[(name,wintypes.POINT) for name in ('reserved','maxSize','maxPosition','minTrack','maxTrack')]
                    info=MinMaxInfo.from_address(int(msg.lParam))
                    dpr=max(1.,self.devicePixelRatioF())
                    info.minTrack.x=math.ceil(self.minimumWidth()*dpr)
                    info.minTrack.y=math.ceil(self.minimumHeight()*dpr)
                    return True,0
                if msg.message == 0x0084: # WM_NCHITTEST
                    x = ctypes.c_short(msg.lParam & 0xFFFF).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                    p = self.mapFromGlobal(QPoint(x, y))
                    lx, ly = p.x(), p.y()
                    w, h = self.width(), self.height()
                    m = 8

                    if ly < m and lx < m: return True, 13
                    if ly < m and lx >= w - m: return True, 14
                    if ly >= h - m and lx < m: return True, 16
                    if ly >= h - m and lx >= w - m: return True, 17
                    if lx < m: return True, 10
                    if lx >= w - m: return True, 11
                    if ly < m: return True, 12
                    if ly >= h - m: return True, 15
            except Exception:
                pass
        return False, 0

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos and (e.buttons() & Qt.MouseButton.LeftButton):
            new_pos = e.globalPosition().toPoint() - self._drag_pos
            screen = QApplication.screenAt(e.globalPosition().toPoint()) or QApplication.primaryScreen()
            if screen:
                geom = screen.availableGeometry()
                snap = 12
                x, y = new_pos.x(), new_pos.y()
                w, h = self.width(), self.height()
                if abs((geom.bottom() - h + 1) - y) < snap:
                    y = geom.bottom() - h + 1
                if abs((geom.right() - w + 1) - x) < snap:
                    x = geom.right() - w + 1
                if abs(geom.left() - x) < snap:
                    x = geom.left()
                if abs(geom.top() - y) < snap:
                    y = geom.top()
                new_pos = QPoint(x, y)
            self.move(new_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    def _update_elided_title(self):
        full = getattr(self, '_full_title', '')
        avail = max(40, self.title_lbl.width() or (self.width() - 68))
        elided = QFontMetrics(self.title_lbl.font()).elidedText(full, Qt.TextElideMode.ElideRight, avail)
        self.title_lbl.setText(elided)
        self.title_lbl.setToolTip(full)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_elided_title()

    def update_lyrics(self, title, artist, lyrics_text):
        if title:
            self._full_title = f"{title} — {artist}" if artist else title
        else:
            self._full_title = self.ui("Текст песни")
        self._update_elided_title()

        if lyrics_text and lyrics_text.strip():
            self.text_edit.setPlainText(lyrics_text.strip())
        else:
            self.text_edit.setPlainText(self.ui("Текст для этого трека отсутствует в тегах аудиофайла."))

class SpeedPopupWidget(QWidget):
    """Sleek modern flyout widget for real-time playback speed control with presets and slider."""
    def __init__(self, parent_player=None):
        super().__init__(parent_player, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.ui = dialog_translator(parent_player)
        self.player = parent_player
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(245)
        self._init_ui()

    def _init_ui(self):
        theme = getattr(self.player, 'current_theme', {}) if self.player else {}
        bg = theme.get('bg', '#10111a')
        border = theme.get('border', '#26283b')
        accent = theme.get('accent', '#7aa2f7')
        accent_hover = theme.get('accent_sec', '#bb9af7')
        text = theme.get('text', '#c0caf5')
        muted = theme.get('text_muted', '#565f89')
        btn_bg = theme.get('btn_bg', '#24263c')

        self.setStyleSheet(f"""
            QWidget#SpeedCard {{
                background-color: rgba(16, 17, 26, 0.97);
                border: 1.5px solid {accent};
                border-radius: 12px;
            }}
            QLabel {{
                color: {text};
                border: none;
                background: transparent;
            }}
            QPushButton {{
                background: {btn_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 6px;
                font-family: 'Segoe UI';
                font-size: 8pt;
                padding: 3px 6px;
            }}
            QPushButton:hover {{
                background: rgba(122, 162, 247, 0.25);
                border-color: {accent};
                color: #ffffff;
            }}
            QPushButton:pressed {{
                background: rgba(122, 162, 247, 0.45);
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: {btn_bg};
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {accent};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #ffffff;
                border: 1.5px solid {accent};
                width: 14px;
                margin-top: -5px;
                margin-bottom: -5px;
                border-radius: 7px;
            }}
            QSlider::handle:horizontal:hover {{
                background: {accent_hover};
                border-color: #ffffff;
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("SpeedCard")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(12, 10, 12, 10)
        c_layout.setSpacing(7)

        # Header Row: Title + Speed Display + Close
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        title_lbl = QLabel(self.ui("⚡ Скорость"))
        title_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"QLabel {{ color: {accent}; }}")
        hdr.addWidget(title_lbl)

        hdr.addStretch()

        self.val_lbl = QLabel("1.00x")
        self.val_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.val_lbl.setStyleSheet("QLabel { color: #ffffff; }")
        hdr.addWidget(self.val_lbl)

        cls_btn = QPushButton("✕")
        cls_btn.setAccessibleName(self.ui("Закрыть"))
        cls_btn.setFixedSize(18, 18)
        cls_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none; color: {muted}; font-size: 8pt; font-weight: bold;
            }}
            QPushButton:hover {{ color: #f7768e; }}
        """)
        cls_btn.clicked.connect(self.close)
        hdr.addWidget(cls_btn)
        c_layout.addLayout(hdr)

        # Stepper Buttons Row: [-0.05x] [1.0x] [+0.05x]
        step_row = QHBoxLayout()
        step_row.setSpacing(5)

        self.btn_minus = QPushButton("-0.05x")
        self.btn_minus.setToolTip(self.ui("Уменьшить скорость на 0.05"))
        self.btn_minus.clicked.connect(lambda: self._step_speed(-0.05))
        step_row.addWidget(self.btn_minus)

        self.btn_reset = QPushButton(self.ui("1.0x Сброс"))
        self.btn_reset.setToolTip(self.ui("Сбросить скорость на нормальную (1.0x)"))
        self.btn_reset.clicked.connect(lambda: self._set_speed(1.0))
        step_row.addWidget(self.btn_reset)

        self.btn_plus = QPushButton("+0.05x")
        self.btn_plus.setToolTip(self.ui("Увеличить скорость на 0.05"))
        self.btn_plus.clicked.connect(lambda: self._step_speed(0.05))
        step_row.addWidget(self.btn_plus)
        c_layout.addLayout(step_row)

        # Quick Preset Chips Row 1 & 2
        presets = [0.75, 0.85, 0.9, 1.0, 1.1, 1.25, 1.5, 2.0]
        chips_grid = QGridLayout()
        chips_grid.setSpacing(4)
        self.chip_btns = {}
        for idx, sp in enumerate(presets):
            btn = QPushButton(f"{sp:.2f}".rstrip('0').rstrip('.') + 'x')
            btn.setFixedHeight(22)
            btn.clicked.connect(lambda _, s=sp: self._set_speed(s))
            r = idx // 4
            c = idx % 4
            chips_grid.addWidget(btn, r, c)
            self.chip_btns[round(sp, 2)] = btn
        c_layout.addLayout(chips_grid)

        # Slider (50..200 -> 0.50x..2.00x)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(self.ui("Скорость"))
        self.slider.setRange(50, 200)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setFixedHeight(18)
        self.slider.valueChanged.connect(self._on_slider_changed)
        c_layout.addWidget(self.slider)

        # Slider Foot Labels (0.5x ... 1.0x ... 2.0x)
        foot = QHBoxLayout()
        l_min = QLabel("0.5x")
        l_min.setFont(QFont("Segoe UI", 6))
        l_min.setStyleSheet(f"QLabel {{ color: {muted}; }}")
        foot.addWidget(l_min)
        foot.addStretch(1)
        l_mid = QLabel("1.0x")
        l_mid.setFont(QFont("Segoe UI", 6))
        l_mid.setStyleSheet(f"QLabel {{ color: {muted}; }}")
        foot.addWidget(l_mid)
        foot.addStretch(2)
        l_max = QLabel("2.0x")
        l_max.setFont(QFont("Segoe UI", 6))
        l_max.setStyleSheet(f"QLabel {{ color: {muted}; }}")
        foot.addWidget(l_max)
        c_layout.addLayout(foot)

        self.pitch_cb = QCheckBox(self.ui('Сохранять тон (Pitch)'))
        self.pitch_cb.setToolTip(self.ui('Выключите для чистого ускорения музыки без артефактов (как TikTok sped up / винил)'))
        self.pitch_cb.setStyleSheet(f"QCheckBox {{ color: {text}; font-size: 8pt; spacing: 6px; }}")
        self.pitch_cb.toggled.connect(self._on_pitch_toggled)
        c_layout.addWidget(self.pitch_cb)

        layout.addWidget(card)

    def _on_pitch_toggled(self, checked):
        if self.player and hasattr(self.player, 'set_pitch_correction'):
            self.player.set_pitch_correction(bool(checked))

    def update_from_player(self):
        if not self.player:
            return
        speed = self.player.get_playback_speed()
        self._sync_ui_speed(speed)
        can_pitch = bool(hasattr(self.player, 'supports_pitch_correction') and self.player.supports_pitch_correction())
        self.pitch_cb.setVisible(can_pitch)
        if can_pitch and hasattr(self.player, 'get_pitch_correction'):
            prev = self.pitch_cb.blockSignals(True)
            self.pitch_cb.setChecked(bool(self.player.get_pitch_correction()))
            self.pitch_cb.blockSignals(prev)

    def _sync_ui_speed(self, speed):
        speed = round(max(0.25, min(3.0, speed)), 2)
        self.val_lbl.setText(f"{speed:.2f}x")
        slider_val = int(round(speed * 100))
        self.slider.blockSignals(True)
        self.slider.setValue(slider_val)
        self.slider.blockSignals(False)

        accent = getattr(self.player, 'current_theme', {}).get('accent', '#7aa2f7') if self.player else '#7aa2f7'
        border = getattr(self.player, 'current_theme', {}).get('border', '#26283b') if self.player else '#26283b'
        btn_bg = getattr(self.player, 'current_theme', {}).get('btn_bg', '#24263c') if self.player else '#24263c'
        text_c = getattr(self.player, 'current_theme', {}).get('text', '#c0caf5') if self.player else '#c0caf5'

        for sp, btn in self.chip_btns.items():
            if abs(sp - speed) < 0.02:
                btn.setStyleSheet(f"QPushButton {{ background: {accent}; color: #0c0d14; font-weight: bold; border: 1px solid {accent}; }}")
            else:
                btn.setStyleSheet(f"QPushButton {{ background: {btn_bg}; color: {text_c}; border: 1px solid {border}; }}")

    def _on_slider_changed(self, val):
        speed = round(val / 100.0, 2)
        self._set_speed(speed)

    def _step_speed(self, delta):
        cur = self.player.get_playback_speed() if self.player else 1.0
        self._set_speed(cur + delta)

    def _set_speed(self, speed):
        speed = round(max(0.25, min(3.0, speed)), 2)
        if self.player:
            self.player.set_playback_speed(speed)
        self._sync_ui_speed(speed)

    def popup_near(self, anchor_widget, hud_widget):
        self.update_from_player()
        self.ensurePolished()
        self.adjustSize()
        sh = self.sizeHint()
        pw = max(self.width(), sh.width(), 245)
        ph = max(self.height(), sh.height())
        self.resize(pw, ph)
        if anchor_widget is not None and isinstance(anchor_widget, QWidget) and anchor_widget.isVisible():
            a_top = anchor_widget.mapToGlobal(QPoint(0, 0))
            ax, top_y, bot_y = a_top.x(), a_top.y(), a_top.y() + anchor_widget.height()
        else:
            h_top = hud_widget.mapToGlobal(QPoint(0, 0))
            ax = h_top.x() + max(0, (hud_widget.width() - pw) // 2)
            top_y, bot_y = h_top.y(), h_top.y() + hud_widget.height()
        screen = QApplication.screenAt(QPoint(ax, top_y)) or hud_widget.screen() or QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x = max(geo.left() + 5, min(ax, geo.right() - pw - 5))
            y = bot_y + 4
            if y + ph > geo.bottom() - 5:
                hud_top = min(top_y, hud_widget.frameGeometry().top())
                y = hud_top - ph - 6
            y = max(geo.top() + 5, min(y, geo.bottom() - ph - 5))
            if self.pos() != QPoint(x, y):
                self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()


def paint_resize_overlay(widget, painter):
    """Paint the nearly invisible resize gutter, taskbar 3-dot grip, and hover accent edge."""
    w, h = widget.width(), widget.height()
    c = QColor(0, 0, 0, 1)
    if widget._taskbar_widget_active():
        if widget.cfg.get('taskbar_widget_backend', 'owned') == 'appbar':
            return
        side = widget.cfg.get('taskbar_widget_side', 'left')
        both_x = int(widget.cfg.get('taskbar_widget_offset_x', 0) or 0) > 0
        hovered = getattr(widget, '_hover_resize_edge', None)
        grip_c = QColor(widget.current_theme.get('accent', '#7aa2f7') if hovered else widget.current_theme.get('text_muted', '#8b95b0'))
        grip_c.setAlpha(215 if hovered else 115)
        if both_x or side == 'right':
            painter.fillRect(QRect(0, 0, 8, h), c)
            for dy in (-6, -1, 4):
                painter.fillRect(QRect(2, h // 2 + dy, 2, 2), grip_c)
        if both_x or side == 'left':
            painter.fillRect(QRect(w - 8, 0, 8, h), c)
            for dy in (-6, -1, 4):
                painter.fillRect(QRect(w - 4, h // 2 + dy, 2, 2), grip_c)
    else:
        em, _cm = hit_resize_margin(w, h)
        for rect in (QRect(0, 0, w, em), QRect(0, h - em, w, em), QRect(0, em, em, h - 2 * em), QRect(w - em, em, em, h - 2 * em)):
            painter.fillRect(rect, c)
    edge = getattr(widget, '_hover_resize_edge', None)
    if edge:
        acc = QColor(widget.current_theme.get('accent', '#7aa2f7'))
        acc.setAlpha(155)
        cs = min(16, w, h)
        if edge == 'left': painter.fillRect(QRect(0, 0, 2, h), acc)
        elif edge == 'right': painter.fillRect(QRect(w - 2, 0, 2, h), acc)
        elif edge == 'top': painter.fillRect(QRect(0, 0, w, 2), acc)
        elif edge == 'bottom': painter.fillRect(QRect(0, h - 2, w, 2), acc)
        elif edge == 'tl':
            painter.fillRect(QRect(0, 0, 2, cs), acc); painter.fillRect(QRect(0, 0, cs, 2), acc)
        elif edge == 'tr':
            painter.fillRect(QRect(w - 2, 0, 2, cs), acc); painter.fillRect(QRect(w - cs, 0, cs, 2), acc)
        elif edge == 'bl':
            painter.fillRect(QRect(0, h - cs, 2, cs), acc); painter.fillRect(QRect(0, h - 2, cs, 2), acc)
        elif edge == 'br':
            painter.fillRect(QRect(w - 2, h - cs, 2, cs), acc); painter.fillRect(QRect(w - cs, h - 2, cs, 2), acc)


def sync_hover_resize_edge(widget, edge):
    """Update hover resize highlight and poll cursor exit because WM_NCHITTEST skips leaveEvent."""
    if getattr(widget, '_hover_resize_edge', None) != edge:
        widget._hover_resize_edge = edge
        widget.update()
    timer = getattr(widget, '_hover_resize_timer', None)
    if edge:
        if timer is None:
            timer = QTimer(widget)
            timer.setInterval(100)
            def _poll_hover_clear():
                if getattr(widget, '_live_resize', False):
                    return
                if not getattr(widget, '_hover_resize_edge', None):
                    timer.stop()
                    return
                p = widget.mapFromGlobal(QCursor.pos())
                w, h = widget.width(), widget.height()
                if not widget.rect().contains(p):
                    sync_hover_resize_edge(widget, None)
                    return
                tb_active = widget._taskbar_widget_active() if hasattr(widget, '_taskbar_widget_active') else False
                tb_side = (None if widget.cfg.get('taskbar_widget_backend', 'owned') == 'appbar' else widget.cfg.get('taskbar_widget_side', 'left')) if tb_active else None
                both_x = bool(tb_side and int(widget.cfg.get('taskbar_widget_offset_x', 0) or 0) > 0)
                if (tb_active and tb_side is None) or nchittest_edge(p.x(), p.y(), w, h, taskbar_side=tb_side, allow_both_x=both_x)[1] is None:
                    sync_hover_resize_edge(widget, None)
            timer.timeout.connect(_poll_hover_clear)
            widget._hover_resize_timer = timer
        if not timer.isActive():
            timer.start()
    elif timer is not None and timer.isActive():
        timer.stop()


class VolumeHudBadge(QWidget):
    """Click-through floating volume pill rendered with QPainter (zero flicker/reflow)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedSize(168, 36)
        self._vol = 0
        self._subtitle = ''
        self._theme = {}
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_volume(self, anchor_widget, vol_pct, subtitle='', theme=None, duration_ms=1500):
        self._vol = max(0, min(100, int(round(vol_pct))))
        self._subtitle = str(subtitle or '')
        if isinstance(theme, dict):
            self._theme = dict(theme)
        if anchor_widget is not None:
            aw = max(1, anchor_widget.width())
            ah = max(1, anchor_widget.height())
            top_left = anchor_widget.mapToGlobal(QPoint(0, 0))
            x = top_left.x() + (aw - self.width()) // 2
            y = top_left.y() - self.height() - 6
            scr = QApplication.screenAt(QPoint(top_left.x() + aw // 2, top_left.y() + ah // 2)) or anchor_widget.screen() or QApplication.primaryScreen()
            if scr is not None:
                sg = scr.geometry()
                if y < sg.top() + 4:
                    y = top_left.y() + ah + 6
                x = max(sg.left() + 4, min(sg.left() + sg.width() - self.width() - 4, x))
                y = max(sg.top() + 4, min(sg.top() + sg.height() - self.height() - 4, y))
            if self.pos() != QPoint(x, y):
                self.move(x, y)
        if not self.isVisible():
            self.show()
            self.raise_()
        self.update()
        self._hide_timer.start(max(400, int(duration_ms)))

    def paintEvent(self, _event):
        t = self._theme or {}
        bg = QColor(t.get('surface', '#171826'))
        bg.setAlpha(242)
        accent = QColor(t.get('accent', '#7aa2f7'))
        border = QColor(accent)
        border.setAlpha(165)
        text_col = QColor(t.get('text', '#c0caf5'))
        muted_col = QColor(t.get('text_muted', '#565f89'))
        track_col = QColor(t.get('btn_border', '#282a3e'))

        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setBrush(bg)
            p.setPen(border)
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 9, 9)

            icon = '🔇' if self._vol <= 0 else '🔊'
            val_text = f'{icon} {self._vol}%'
            val_font = QFont('Segoe UI', 10, QFont.Weight.Bold)
            p.setFont(val_font)
            p.setPen(text_col)
            p.drawText(QRect(10, 4, 72, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, val_text)

            if self._subtitle:
                sub_font = QFont('Segoe UI', 8)
                p.setFont(sub_font)
                p.setPen(muted_col)
                avail = 74
                elided = QFontMetrics(sub_font).elidedText(self._subtitle, Qt.TextElideMode.ElideRight, avail)
                p.drawText(QRect(self.width() - 10 - avail, 4, avail, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, elided)

            bar_x, bar_y, bar_w, bar_h = 10, 26, self.width() - 20, 4
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(track_col)
            p.drawRoundedRect(QRect(bar_x, bar_y, bar_w, bar_h), 2, 2)
            fill_w = int(round(bar_w * (self._vol / 100.0)))
            if fill_w > 0:
                p.setBrush(accent)
                p.drawRoundedRect(QRect(bar_x, bar_y, max(4, fill_w), bar_h), 2, 2)
        finally:
            p.end()
