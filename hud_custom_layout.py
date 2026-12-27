"""2-step WYSIWYG custom block HUD layout constructor (page index 4).

Step 1: position and resize the HUD window itself (unlocked automatically).
Step 2: drag, resize, align, add/remove blocks directly on the locked HUD canvas.
"""
from __future__ import annotations

import copy
import json
import math
import uuid
from pathlib import Path

from qt_compat.QtCore import Qt, QPoint, QRect, QSize, QTimer
from qt_compat.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from qt_compat.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QMenu,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from custom_layout_model import (
    BLOCK_CATALOG, ELASTIC_KINDS, MAX_BLOCKS, clamp_rect, default_layout_for_size,
    distribute_blocks_horizontally, find_overlaps, resize_canvas_blocks,
    resolve_elastic_blocks, snap_rect, validate_layout,
)
from hud_geometry import resize_margin
from hud_render import make_media_icon
from hud_widgets import ClickSlider
from ui_locale import dialog_translator

HANDLE_SIZE = 7
_ALIGN_MAP = {
    'left': Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    'center': Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
    'right': Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
}


def _fmt_time(seconds) -> str:
    if seconds is None or isinstance(seconds, bool):
        return '--:--'
    try:
        val = max(0, int(round(float(seconds))))
    except (TypeError, ValueError, OverflowError):
        return '--:--'
    h, rem = divmod(val, 3600)
    m, s = divmod(rem, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


def _font_px_for_block(blk: dict, default_px: int = 9) -> int:
    fp = int(blk.get('font_px') or 0)
    if fp > 0:
        return fp
    return max(7, min(18, int(blk.get('h', 18)) - 6)) if default_px <= 0 else default_px


class CustomHudPage(QWidget):
    """Fifth page (stack index 4) rendering a user-assembled block layout."""

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.layout_data: dict = default_layout_for_size(380, 92, 'wide')
        self.blocks_widgets: dict[str, QWidget] = {}
        self.block_specs: dict[str, dict] = {}
        self._last_state: dict = {}
        self._last_cover_key = None
        self._editor_overlay: CustomEditorOverlay | None = None
        self.setMinimumSize(0, 0)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.rebuild_widgets()

    def minimumSizeHint(self):
        return QSize(38, 28)

    def canvas_size(self) -> tuple[int, int]:
        """Return actual inner widget dimensions (falling back to outer minus margin)."""
        if self.width() >= 80 and self.height() >= 28:
            return self.width(), self.height()
        return max(80, self.controller.width() - 4), max(28, self.controller.height() - 4)

    def resizeEvent(self, e):
        if self._editor_overlay is not None:
            self._editor_overlay.setGeometry(self.rect())
        super().resizeEvent(e)

    def set_layout_data(self, data: dict):
        validated = validate_layout(data)
        if validated is None:
            return
        self.layout_data = validated
        self.rebuild_widgets()
        if self._last_state:
            self.apply_state(self._last_state)
        if self._editor_overlay is not None:
            self._editor_overlay.setGeometry(self.rect())
            self._editor_overlay.update()

    def set_canvas_size(self, w: int, h: int):
        """Clamp rendered block geometries (and expand elastic blocks) on resize."""
        if not self.layout_data or not self.blocks_widgets:
            return
        cw_eff, ch_eff = self.canvas_size()
        cw = max(80, cw_eff if w <= 0 else min(w, cw_eff) if self.width() >= 80 else w)
        ch = max(28, ch_eff if h <= 0 else min(h, ch_eff) if self.height() >= 28 else h)
        base_w = int(self.layout_data.get('canvas_w', cw))
        base_h = int(self.layout_data.get('canvas_h', ch))
        src_layout = resize_canvas_blocks(self.layout_data, cw, ch, 'scale') if (cw < base_w or ch < base_h) else self.layout_data
        resolved = {b['id']: b for b in resolve_elastic_blocks(src_layout, cw)}
        for bid, widget in self.blocks_widgets.items():
            blk = resolved.get(bid) or self.block_specs.get(bid)
            if not blk:
                continue
            spec = BLOCK_CATALOG.get(blk['type'])
            if not spec:
                continue
            x, y, bw, bh = clamp_rect(
                blk['x'], blk['y'], blk['w'], blk['h'],
                cw, ch, spec.min_w, spec.min_h, pad=2,
            )
            widget.setGeometry(x, y, bw, bh)
            if blk['type'] in ('prev', 'play', 'next', 'mute', 'like', 'repeat', 'lyrics', 'cast', 'pin', 'close'):
                isz = max(10, min(bw, bh) - 8)
                widget.setIconSize(QSize(isz, isz))
        if self._editor_overlay is not None:
            self._editor_overlay.setGeometry(self.rect())
            self._editor_overlay.update()

    def _theme_colors(self) -> dict:
        t = getattr(self.controller, 'current_theme', None) or {}
        return {
            'text': t.get('text', '#dce3f5'),
            'muted': t.get('text_muted', '#8d98b5'),
            'accent': t.get('accent', '#7aa2f7'),
            'accent_sec': t.get('accent_sec', '#bb9af7'),
            'btn_bg': t.get('btn_bg', 'rgba(255,255,255,0.08)'),
            'border': t.get('btn_border', t.get('border', 'rgba(255,255,255,0.16)')),
            'danger': t.get('accent_alt', '#f7768e'),
            'play_text': t.get('play_text', '#0f121a'),
        }

    def _clear_widgets(self):
        for w in self.blocks_widgets.values():
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.blocks_widgets.clear()
        self.block_specs.clear()
        self._last_cover_key = None

    def _on_seek_preview(self, value: int):
        dur = self._last_state.get('dur')
        if not isinstance(dur, (int, float)) or dur <= 0 or not math.isfinite(dur):
            return
        cur = dur * (value / 1000.0)
        cur_txt = _fmt_time(cur)
        pair_txt = f'{cur_txt} / {_fmt_time(dur)}'
        for bid, w in self.blocks_widgets.items():
            kind = self.block_specs.get(bid, {}).get('type')
            if kind == 'time_cur':
                w.setText(cur_txt)
            elif kind == 'time_pair':
                w.setText(pair_txt)

    def _on_vol_preview(self, value: int, slider: ClickSlider):
        slider.setToolTip(f'{value}%')
        txt = f'{value}%'
        for bid, w in self.blocks_widgets.items():
            if self.block_specs.get(bid, {}).get('type') == 'vol_pct':
                w.setText(txt)

    def _on_seek_released(self, slider: ClickSlider):
        dur = self._last_state.get('dur')
        if not isinstance(dur, (int, float)) or dur <= 0 or not math.isfinite(dur):
            self.controller._seeking = False
            self.controller._seek_scope = None
            return
        secs = dur * (slider.value() / 1000.0)
        class _SeekVal:
            def value(self_inner):
                return secs
        self.controller._finish_seek_drag(_SeekVal())

    def _format_seek_hover_time(self, value: int, minimum: int, maximum: int):
        if self._editor_overlay is not None and not self._editor_overlay.isHidden():
            return None
        dur = self._last_state.get('dur')
        if not isinstance(dur, (int, float)) or dur <= 0 or not math.isfinite(dur) or maximum <= minimum:
            return None
        secs = dur * ((value - minimum) / float(maximum - minimum))
        return _fmt_time(max(0.0, min(dur, secs)))

    def _bind_seek_slider(self, slider: ClickSlider):
        ctrl = self.controller
        slider.set_hover_formatter(self._format_seek_hover_time)
        slider.sliderPressed.connect(ctrl._begin_seek_drag)
        slider.sliderMoved.connect(self._on_seek_preview)
        slider.sliderReleased.connect(lambda s=slider: self._on_seek_released(s))

    def _bind_vol_slider(self, slider: ClickSlider):
        ctrl = self.controller
        slider.sliderPressed.connect(ctrl._begin_volume_drag)
        slider.sliderMoved.connect(lambda v, s=slider: self._on_vol_preview(v, s))
        slider.sliderReleased.connect(ctrl._on_vol_released)

    def _make_btn(self, text: str, handler, style: str, tip: str = '') -> QPushButton:
        b = QPushButton(text, self)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(style)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _=False, fn=handler: fn())
        if tip and hasattr(self.controller, '_set_ui_tooltip'):
            self.controller._set_ui_tooltip(b, tip)
        elif tip:
            b.setToolTip(tip)
        return b

    def _make_icon_btn(self, icon_kind: str, handler, style: str, tip: str, color: str, hover: str = '#ffffff', size: tuple[int, int] = (24, 24)) -> QPushButton:
        b = self._make_btn('', handler, style, tip)
        b.setIcon(make_media_icon(icon_kind, color, hover, 32))
        isz = max(10, min(size[0], size[1]) - 8)
        b.setIconSize(QSize(isz, isz))
        b.setProperty('nathud_icon_kind', icon_kind)
        return b

    def _set_btn_icon(self, b: QPushButton, icon_kind: str, color: str, hover: str = '#ffffff'):
        if b.property('nathud_icon_kind') == icon_kind and b.property('nathud_icon_color') == color:
            return
        b.setIcon(make_media_icon(icon_kind, color, hover, 32))
        b.setProperty('nathud_icon_kind', icon_kind)
        b.setProperty('nathud_icon_color', color)

    def rebuild_widgets(self):
        self._clear_widgets()
        c = self._theme_colors()
        self._cached_colors = c
        ctrl = self.controller
        btn_css = (
            f"QPushButton{{background:{c['btn_bg']};color:{c['text']};border:1px solid {c['border']};"
            f"border-radius:4px;padding:0px;}}"
            f"QPushButton:hover{{border-color:{c['accent']};color:#ffffff;}}"
            f"QPushButton:disabled{{color:{c['muted']};}}"
        )
        play_css = (
            f"QPushButton{{background:{c['accent']};color:{c['play_text']};border:none;"
            f"border-radius:5px;font-weight:bold;padding:0px;}}"
            f"QPushButton:hover{{background:{c['accent_sec']};color:{c['play_text']};}}"
            f"QPushButton:disabled{{background:{c['btn_bg']};color:{c['muted']};}}"
        )
        close_css = (
            f"QPushButton{{background:rgba(247,118,142,0.14);color:{c['danger']};"
            f"border:1px solid rgba(247,118,142,0.32);border-radius:4px;padding:0px;}}"
            f"QPushButton:hover{{background:{c['danger']};color:#ffffff;}}"
        )
        slider_css = (
            f"QSlider::groove:horizontal{{height:4px;background:rgba(255,255,255,0.16);border-radius:2px;}}"
            f"QSlider::sub-page:horizontal{{background:{c['accent']};border-radius:2px;}}"
            f"QSlider::handle:horizontal{{background:#ffffff;width:10px;height:10px;margin:-3px 0;border-radius:5px;}}"
        )
        badge_css = (
            f"QPushButton{{background:rgba(122,162,247,0.16);color:{c['accent']};"
            f"border:none;border-radius:6px;padding:1px 6px;font-weight:bold;}}"
            f"QPushButton:hover{{background:rgba(122,162,247,0.30);color:#ffffff;}}"
        )

        for blk in self.layout_data.get('blocks', []):
            kind = blk['type']
            bid = blk['id']
            fp = _font_px_for_block(blk, BLOCK_CATALOG[kind].default_font)
            bsz = (int(blk['w']), int(blk['h']))
            align_flag = _ALIGN_MAP.get(blk.get('align', 'left'), _ALIGN_MAP['left'])
            w: QWidget
            if kind == 'cover':
                lbl = QLabel(self)
                lbl.setScaledContents(False)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(f"QLabel {{ background:rgba(255,255,255,0.05);color:{c['muted']};border-radius:4px; }}")
                w = lbl
            elif kind in ('title', 'artist', 'title_artist', 'time_cur', 'time_total', 'time_pair', 'vol_pct'):
                lbl = QLabel(self)
                lbl.setMinimumWidth(0)
                lbl.setAlignment(align_flag)
                color = c['text'] if kind in ('title', 'title_artist') else c['muted']
                bold = 'font-weight:600;' if kind in ('title', 'title_artist') else ''
                lbl.setStyleSheet(f'QLabel {{ color:{color};font-size:{fp}pt;{bold}background:transparent; }}')
                lbl.setText({
                    'title': 'NatHUD', 'artist': '', 'title_artist': 'NatHUD',
                    'time_cur': '00:00', 'time_total': '--:--', 'time_pair': '00:00 / --:--', 'vol_pct': '—',
                }[kind])
                w = lbl
            elif kind == 'prev':
                w = self._make_icon_btn('prev', ctrl._on_prev_clicked, btn_css, 'Предыдущий трек', c['text'], '#ffffff', bsz)
            elif kind == 'play':
                w = self._make_icon_btn('play', ctrl._toggle_play_pause, play_css, 'Воспроизведение / Пауза', c['play_text'], c['play_text'], bsz)
            elif kind == 'next':
                w = self._make_icon_btn('next', ctrl._on_next_clicked, btn_css, 'Следующий трек', c['text'], '#ffffff', bsz)
            elif kind == 'seek':
                s = ClickSlider(Qt.Orientation.Horizontal, self)
                s.setRange(0, 1000)
                s.setStyleSheet(slider_css)
                self._bind_seek_slider(s)
                w = s
            elif kind == 'mute':
                w = self._make_icon_btn('unmute', ctrl._toggle_mute, btn_css, 'Выключить звук', c['muted'], '#ffffff', bsz)
            elif kind == 'vol_slider':
                s = ClickSlider(Qt.Orientation.Horizontal, self)
                s.setRange(0, 100)
                s.setStyleSheet(slider_css)
                self._bind_vol_slider(s)
                w = s
            elif kind == 'like':
                w = self._make_icon_btn('like', ctrl._toggle_star, btn_css, 'Избранное', c['muted'], c['accent_sec'], bsz)
            elif kind == 'dislike':
                w = self._make_btn('👎', getattr(ctrl, '_toggle_dislike', lambda: None), btn_css + f'QPushButton{{font-size:{fp}pt;color:{c["muted"]};}}', 'Оценка 1★ / Дизлайк')
            elif kind == 'repeat':
                w = self._make_icon_btn('repeat', ctrl._cycle_repeat, btn_css, 'Повтор', c['muted'], c['accent'], bsz)
            elif kind == 'ab_loop':
                ab_click = getattr(ctrl, '_cycle_ab_loop', lambda: None)
                ab_clear = getattr(ctrl, '_clear_ab_loop', lambda: None)
                w = self._make_btn('A·B', ab_click, btn_css + f'QPushButton{{font-size:{fp}pt;}}', 'Повтор A–B: Выкл')
                w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                w.customContextMenuRequested.connect(lambda _p, fn=ab_clear: fn())
            elif kind == 'speed':
                w = self._make_btn('1x', ctrl._open_speed_popup, btn_css + f'QPushButton{{font-size:{fp}pt;}}', 'Скорость воспроизведения')
            elif kind == 'lyrics':
                w = self._make_icon_btn('lyrics', ctrl._toggle_lyrics, btn_css, 'Текст песни', c['muted'], '#ffffff', bsz)
            elif kind == 'source_badge':
                w = self._make_btn('NatHUD', lambda: ctrl._cycle_active_source(1), badge_css + f'QPushButton{{font-size:{fp}pt;}}', 'Переключить источник')
            elif kind == 'cast':
                w = self._make_icon_btn('cast', ctrl._show_target_menu, btn_css, 'Устройства', c['muted'], c['accent'], bsz)
            elif kind == 'pin':
                w = self._make_icon_btn('pin' if getattr(ctrl, 'pinned', True) else 'unpin', ctrl._toggle_pin, btn_css, 'Поверх всех окон', c['accent'] if getattr(ctrl, 'pinned', True) else c['muted'], '#ffffff', bsz)
            elif kind == 'close':
                w = self._make_icon_btn('close', ctrl._on_close_clicked, close_css, 'Закрыть', c['danger'], '#ffffff', bsz)
            else:
                continue

            w.setGeometry(blk['x'], blk['y'], blk['w'], blk['h'])
            w.show()
            self.blocks_widgets[bid] = w
            self.block_specs[bid] = dict(blk)

        if self._editor_overlay is not None:
            self._editor_overlay.setGeometry(self.rect())
            self._editor_overlay.raise_()
        if self._last_state:
            self.apply_state(self._last_state)

    def _set_elided(self, lbl: QLabel, text: str):
        fm = QFontMetrics(lbl.font())
        elided = fm.elidedText(str(text or ''), Qt.TextElideMode.ElideRight, max(4, lbl.width()))
        if lbl.text() != elided:
            lbl.setText(elided)

    def _apply_cap(self, widget: QWidget, allowed: bool, policy: str):
        if policy == 'hide':
            widget.setVisible(allowed)
            widget.setEnabled(allowed)
        else:
            widget.setVisible(True)
            widget.setEnabled(allowed)

    def apply_state(self, state: dict):
        """Render normalized state snapshot across all placed blocks."""
        self._last_state = state
        policy = self.layout_data.get('unsupported_policy', 'dim')
        editing = self._editor_overlay is not None and not self._editor_overlay.isHidden()
        title = str(state.get('title') or '—')
        artist = str(state.get('artist') or '')
        combined = f'{title} — {artist}' if artist else title
        pos = state.get('pos')
        dur = state.get('dur')
        playing = bool(state.get('playing'))
        vol = state.get('vol')
        muted = bool(state.get('muted'))
        liked = bool(state.get('liked'))
        disliked = bool(state.get('disliked'))
        repeat_mode = state.get('repeat_mode') or 'off'
        ab_state = state.get('ab_state') or 'off'
        ab_markers = state.get('ab_markers') or (None, None)
        speed = state.get('speed')
        src_text = f"{state.get('source_icon', '🎵')} {state.get('source_label', 'NatHUD')}"
        caps = state.get('caps') or {}
        cover_pm = state.get('cover_pixmap')

        for bid, w in self.blocks_widgets.items():
            blk = self.block_specs.get(bid)
            if not blk:
                continue
            kind = blk['type']
            if kind == 'cover':
                if isinstance(cover_pm, QPixmap) and not cover_pm.isNull():
                    key = (cover_pm.cacheKey(), w.width(), w.height())
                    if key != self._last_cover_key:
                        self._last_cover_key = key
                        w.setPixmap(cover_pm.scaled(
                            max(1, w.width()), max(1, w.height()),
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation,
                        ))
                elif not w.text():
                    w.setText('♪')
            elif kind == 'title':
                self._set_elided(w, title)
            elif kind == 'artist':
                self._set_elided(w, artist)
            elif kind == 'title_artist':
                self._set_elided(w, combined)
            elif kind == 'time_cur':
                w.setText(_fmt_time(pos))
            elif kind == 'time_total':
                w.setText(_fmt_time(dur))
            elif kind == 'time_pair':
                w.setText(f'{_fmt_time(pos)} / {_fmt_time(dur)}')
            elif kind == 'play':
                c = getattr(self, '_cached_colors', self._theme_colors())
                self._set_btn_icon(w, 'pause' if playing else 'play', c['play_text'], c['play_text'])
                if not editing:
                    w.setEnabled(bool(caps.get('play', True)))
            elif kind == 'prev':
                if not editing:
                    self._apply_cap(w, bool(caps.get('prev', True)), policy)
            elif kind == 'next':
                if not editing:
                    self._apply_cap(w, bool(caps.get('next', True)), policy)
            elif kind == 'seek':
                seek_ok = bool(caps.get('seek', dur is not None and dur > 0))
                if not editing:
                    self._apply_cap(w, seek_ok, policy)
                if not getattr(w, 'isSliderDown', lambda: False)() and isinstance(pos, (int, float)) and isinstance(dur, (int, float)) and dur > 0 and math.isfinite(dur):
                    w.blockSignals(True)
                    w.setValue(max(0, min(1000, int(round(1000 * pos / dur)))))
                    w.blockSignals(False)
                if hasattr(w, 'set_ab_markers'):
                    c = getattr(self, '_cached_colors', self._theme_colors())
                    w.set_ab_markers(ab_markers[0], ab_markers[1], c['accent_sec'] if ab_state == 'active' else c['accent'])
            elif kind == 'vol_slider':
                vol_ok = bool(caps.get('vol', vol is not None))
                if not editing:
                    self._apply_cap(w, vol_ok, policy)
                if not getattr(w, 'isSliderDown', lambda: False)() and isinstance(vol, (int, float)) and math.isfinite(vol):
                    w.blockSignals(True)
                    w.setValue(max(0, min(100, int(round(vol)))))
                    w.blockSignals(False)
            elif kind == 'vol_pct':
                w.setText(f'{int(round(vol))}%' if isinstance(vol, (int, float)) and math.isfinite(vol) else '—')
            elif kind == 'mute':
                c = getattr(self, '_cached_colors', self._theme_colors())
                self._set_btn_icon(w, 'mute' if muted else 'unmute', c['danger'] if muted else c['muted'])
                if not editing:
                    self._apply_cap(w, bool(caps.get('mute', False)), policy)
            elif kind == 'like':
                c = getattr(self, '_cached_colors', self._theme_colors())
                self._set_btn_icon(w, 'liked' if liked else 'like', c['accent_sec'] if liked else c['muted'], c['accent_sec'])
                if not editing:
                    self._apply_cap(w, bool(caps.get('like', False)), policy)
            elif kind == 'dislike':
                c = getattr(self, '_cached_colors', self._theme_colors())
                col = c['danger'] if disliked else c['muted']
                w.setStyleSheet(f'QPushButton{{background:{"rgba(247,118,142,0.18)" if disliked else "transparent"};border:none;border-radius:4px;color:{col};font-size:{_font_px_for_block(blk,10)}pt;}}QPushButton:hover{{background:rgba(255,255,255,0.12);}}')
                if not editing:
                    self._apply_cap(w, bool(caps.get('dislike', False)), policy)
            elif kind == 'repeat':
                c = getattr(self, '_cached_colors', self._theme_colors())
                col = c['accent_sec'] if repeat_mode == 'track' else (c['accent'] if repeat_mode == 'playlist' else c['muted'])
                self._set_btn_icon(w, 'repeat_one' if repeat_mode == 'track' else 'repeat', col, c['accent'])
                if not editing:
                    self._apply_cap(w, bool(caps.get('repeat', False)), policy)
            elif kind == 'ab_loop':
                w.setText({'off': 'A·B', 'a_set': 'A…', 'active': 'A-B'}.get(ab_state, 'A·B'))
                if not editing:
                    self._apply_cap(w, bool(caps.get('ab_loop', False)), policy)
            elif kind == 'speed':
                w.setText(f"{float(speed):.2f}".rstrip('0').rstrip('.') + 'x' if isinstance(speed, (int, float)) and speed > 0 else '—')
                if not editing:
                    self._apply_cap(w, bool(caps.get('speed', False)), policy)
            elif kind == 'lyrics':
                if not editing:
                    self._apply_cap(w, bool(caps.get('lyrics', True)), policy)
            elif kind == 'source_badge':
                self._set_elided(w, src_text)
            elif kind == 'pin':
                c = getattr(self, '_cached_colors', self._theme_colors())
                pinned = getattr(self.controller, 'pinned', True)
                self._set_btn_icon(w, 'pin' if pinned else 'unpin', c['accent'] if pinned else c['muted'])
            if editing:
                w.setVisible(True)
                w.setEnabled(True)

    def show_editor_overlay(self, step: int, on_change=None, on_select=None, on_before_change=None):
        if self._editor_overlay is None:
            self._editor_overlay = CustomEditorOverlay(self, on_change=on_change, on_select=on_select, on_before_change=on_before_change)
        else:
            self._editor_overlay.on_change = on_change
            self._editor_overlay.on_select = on_select
            self._editor_overlay.on_before_change = on_before_change
        self._editor_overlay.set_step(step)
        self._editor_overlay.setGeometry(self.rect())
        self._editor_overlay.show()
        self._editor_overlay.raise_()
        if self._last_state:
            self.apply_state(self._last_state)

    def hide_editor_overlay(self):
        if self._editor_overlay is not None:
            self._editor_overlay.hide()
        if self._last_state:
            self.apply_state(self._last_state)


class CustomEditorOverlay(QWidget):
    """Transparent interactive overlay painted on top of CustomHudPage during editing."""

    def __init__(self, page: CustomHudPage, on_change=None, on_select=None, on_before_change=None):
        super().__init__(page)
        self.page = page
        self.on_change = on_change
        self.on_select = on_select
        self.on_before_change = on_before_change
        self.step = 1
        self.selected_id: str | None = None
        self._drag_mode: str | None = None
        self._drag_start = QPoint()
        self._orig_rect = (0, 0, 0, 0)
        self._guides: list[tuple[str, int]] = []
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    def set_step(self, step: int):
        self.step = int(step)
        self._guides = []
        self._drag_mode = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, self.step != 2)
        self.update()

    def _handles_for(self, blk: dict) -> dict[str, QRect]:
        x, y, w, h = int(blk['x']), int(blk['y']), int(blk['w']), int(blk['h'])
        hs = HANDLE_SIZE
        half = hs // 2
        mx, my = x + w // 2, y + h // 2
        return {
            'nw': QRect(x - half, y - half, hs, hs),
            'n':  QRect(mx - half, y - half, hs, hs),
            'ne': QRect(x + w - half, y - half, hs, hs),
            'e':  QRect(x + w - half, my - half, hs, hs),
            'se': QRect(x + w - half, y + h - half, hs, hs),
            's':  QRect(mx - half, y + h - half, hs, hs),
            'sw': QRect(x - half, y + h - half, hs, hs),
            'w':  QRect(x - half, my - half, hs, hs),
        }

    def _hit_test(self, pos: QPoint):
        blocks = self.page.layout_data.get('blocks', [])
        if self.selected_id:
            sel = next((b for b in blocks if b['id'] == self.selected_id), None)
            if sel:
                for edge, r in self._handles_for(sel).items():
                    if r.adjusted(-2, -2, 2, 2).contains(pos):
                        return sel['id'], edge
        for blk in reversed(blocks):
            if QRect(blk['x'], blk['y'], blk['w'], blk['h']).contains(pos):
                return blk['id'], 'move'
        return None, None

    def _find_block(self, bid: str | None) -> dict | None:
        if not bid:
            return None
        return next((b for b in self.page.layout_data.get('blocks', []) if b['id'] == bid), None)

    def mousePressEvent(self, e):
        if self.step != 2:
            e.ignore()
            return
        pos = e.position().toPoint() if hasattr(e, 'position') else e.pos()
        bid, mode = self._hit_test(pos)
        if e.button() == Qt.MouseButton.RightButton:
            if bid:
                self.selected_id = bid
                if self.on_select:
                    self.on_select(bid)
                gpos = e.globalPosition().toPoint() if hasattr(e, 'globalPosition') else e.globalPos()
                self._show_block_menu(bid, gpos)
                self.update()
            e.accept()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.selected_id = bid
            if self.on_select:
                self.on_select(bid)
            blk = self._find_block(bid)
            if blk and mode:
                if self.on_before_change:
                    self.on_before_change()
                self._drag_mode = mode
                self._drag_start = pos
                self._orig_rect = (blk['x'], blk['y'], blk['w'], blk['h'])
            else:
                self._drag_mode = None
            self.setFocus()
            self.update()
            e.accept()

    def mouseMoveEvent(self, e):
        if self.step != 2:
            e.ignore()
            return
        pos = e.position().toPoint() if hasattr(e, 'position') else e.pos()
        if not self._drag_mode or not self.selected_id:
            _, mode = self._hit_test(pos)
            cursor_map = {
                'move': Qt.CursorShape.SizeAllCursor,
                'n': Qt.CursorShape.SizeVerCursor, 's': Qt.CursorShape.SizeVerCursor,
                'e': Qt.CursorShape.SizeHorCursor, 'w': Qt.CursorShape.SizeHorCursor,
                'nw': Qt.CursorShape.SizeFDiagCursor, 'se': Qt.CursorShape.SizeFDiagCursor,
                'ne': Qt.CursorShape.SizeBDiagCursor, 'sw': Qt.CursorShape.SizeBDiagCursor,
            }
            self.setCursor(cursor_map.get(mode, Qt.CursorShape.ArrowCursor))
            return
        blk = self._find_block(self.selected_id)
        if not blk:
            return
        spec = BLOCK_CATALOG[blk['type']]
        dx = pos.x() - self._drag_start.x()
        dy = pos.y() - self._drag_start.y()
        ox, oy, ow, oh = self._orig_rect
        cw, ch = max(80, self.width()), max(28, self.height())
        if self._drag_mode == 'move':
            nx, ny, nw, nh = ox + dx, oy + dy, ow, oh
        else:
            nx, ny, nw, nh = ox, oy, ow, oh
            if 'e' in self._drag_mode:
                nw = max(spec.min_w, ow + dx)
            if 's' in self._drag_mode:
                nh = max(spec.min_h, oh + dy)
            if 'w' in self._drag_mode:
                nw = max(spec.min_w, ow - dx)
                nx = ox + (ow - nw)
            if 'n' in self._drag_mode:
                nh = max(spec.min_h, oh - dy)
                ny = oy + (oh - nh)
        bypass_snap = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
        grid = 0 if bypass_snap else int(self.page.layout_data.get('grid_step', 4))
        siblings = [b for b in self.page.layout_data.get('blocks', []) if b['id'] != blk['id']]
        if self._drag_mode == 'move' and not bypass_snap:
            (nx, ny, nw, nh), guides = snap_rect(
                (nx, ny, nw, nh), siblings, cw, ch, grid=grid, guide_tol=5,
                min_w=spec.min_w, min_h=spec.min_h, pad=2,
            )
            self._guides = guides
        else:
            if grid in (4, 8):
                nw = max(spec.min_w, round(nw / grid) * grid)
                nh = max(spec.min_h, round(nh / grid) * grid)
            nx, ny, nw, nh = clamp_rect(nx, ny, nw, nh, cw, ch, spec.min_w, spec.min_h, pad=2)
            self._guides = []
        blk['x'], blk['y'], blk['w'], blk['h'] = nx, ny, nw, nh
        self.page.block_specs[blk['id']] = dict(blk)
        wgt = self.page.blocks_widgets.get(blk['id'])
        if wgt is not None:
            wgt.setGeometry(nx, ny, nw, nh)
        if self.on_change:
            self.on_change(blk['id'])
        self.update()
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._drag_mode:
            self._drag_mode = None
            self._guides = []
            self.update()
            e.accept()
            return
        e.ignore()

    def keyPressEvent(self, e):
        if self.step == 2 and self.selected_id and e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._delete_block(self.selected_id)
            e.accept()
            return
        super().keyPressEvent(e)

    def _delete_block(self, bid: str):
        if self.on_before_change:
            self.on_before_change()
        blocks = self.page.layout_data.get('blocks', [])
        self.page.layout_data['blocks'] = [b for b in blocks if b['id'] != bid]
        if self.selected_id == bid:
            self.selected_id = None
        self.page.rebuild_widgets()
        if self.on_select:
            self.on_select(None)
        if self.on_change:
            self.on_change(None)
        self.update()

    def _show_block_menu(self, bid: str, gpos: QPoint):
        blk = self._find_block(bid)
        if not blk:
            return
        tr = dialog_translator(self.page.controller)
        menu = QMenu(self)
        act_cy = menu.addAction(tr('Выровнять по центру (Y)'))
        act_cx = menu.addAction(tr('Выровнять по центру (X)'))
        menu.addSeparator()
        act_del = menu.addAction(tr('Удалить блок'))
        chosen = menu.exec(gpos)
        if chosen == act_cy:
            if self.on_before_change:
                self.on_before_change()
            blk['y'] = max(2, (self.height() - blk['h']) // 2)
        elif chosen == act_cx:
            if self.on_before_change:
                self.on_before_change()
            blk['x'] = max(2, (self.width() - blk['w']) // 2)
        elif chosen == act_del:
            self._delete_block(bid)
            return
        else:
            return
        self.page.block_specs[bid] = dict(blk)
        wgt = self.page.blocks_widgets.get(bid)
        if wgt is not None:
            wgt.setGeometry(blk['x'], blk['y'], blk['w'], blk['h'])
        if self.on_change:
            self.on_change(bid)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        cw, ch = self.width(), self.height()
        if self.step == 1:
            p.setPen(QPen(QColor('#7aa2f7'), 2, Qt.PenStyle.DashLine))
            p.drawRect(1, 1, max(1, cw - 3), max(1, ch - 3))
            label = f' {self.page.controller.width()} × {self.page.controller.height()} px '
            p.setFont(QFont('Segoe UI', 8, QFont.Weight.Bold))
            fm = QFontMetrics(p.font())
            tw = fm.horizontalAdvance(label) + 8
            rx = max(4, (cw - tw) // 2)
            ry = max(4, (ch - 18) // 2)
            p.fillRect(rx, ry, tw, 18, QColor(18, 22, 34, 220))
            p.setPen(QColor('#dce3f5'))
            p.drawText(rx, ry, tw, 18, Qt.AlignmentFlag.AlignCenter, label)
            return

        grid = int(self.page.layout_data.get('grid_step', 4))
        if grid in (4, 8):
            p.setPen(QPen(QColor(255, 255, 255, 24), 1))
            for gx in range(grid, cw, grid):
                p.drawLine(gx, 0, gx, ch)
            for gy in range(grid, ch, grid):
                p.drawLine(0, gy, cw, gy)

        blocks = self.page.layout_data.get('blocks', [])
        overlaps = find_overlaps(blocks)
        for blk in blocks:
            bid = blk['id']
            sel = bid == self.selected_id
            bad = bid in overlaps
            color = QColor('#f7768e') if bad else (QColor('#7aa2f7') if sel else QColor(150, 170, 210, 140))
            p.setPen(QPen(color, 2 if sel else 1, Qt.PenStyle.SolidLine if sel else Qt.PenStyle.DotLine))
            p.setBrush(QColor(122, 162, 247, 28) if sel else Qt.BrushStyle.NoBrush)
            p.drawRect(blk['x'], blk['y'], max(1, blk['w'] - 1), max(1, blk['h'] - 1))
            if sel:
                p.setBrush(QColor('#ffffff'))
                p.setPen(QPen(QColor('#3b5277'), 1))
                for hr in self._handles_for(blk).values():
                    p.drawRect(hr)

        if self._guides:
            p.setPen(QPen(QColor('#bb9af7'), 1, Qt.PenStyle.DashLine))
            for axis, coord in self._guides:
                if axis == 'v':
                    p.drawLine(coord, 0, coord, ch)
                else:
                    p.drawLine(0, coord, cw, coord)


class CustomLayoutWizard(QDialog):
    """Floating 2-step constructor palette positioned beside the live HUD."""

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self._t = dialog_translator(controller)
        self.setWindowTitle(self._t('Конструктор макета HUD'))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.resize(430, 490)
        self.setStyleSheet(
            'QDialog,QScrollArea,QScrollArea>QWidget>QWidget{background:#151925;color:#dce3f5;}'
            'QLabel,QCheckBox{color:#dce3f5;}'
            'QComboBox QAbstractItemView{background:#232a3b;color:#e6ecf9;selection-background-color:#3464c2;}'
            'QGroupBox{border:1px solid #30394f;border-radius:6px;margin-top:8px;padding:6px;font-weight:bold;color:#a9b8db;}'
            'QGroupBox::title{subcontrol-origin:margin;left:8px;padding:0 4px;}'
            'QPushButton,QComboBox,QSpinBox{background:#232a3b;color:#e6ecf9;border:1px solid #3b4661;border-radius:4px;padding:4px 7px;}'
            'QPushButton:hover{background:#303b54;border-color:#7aa2f7;}'
            'QPushButton#primaryBtn{background:#3464c2;border-color:#4c7ee0;font-weight:bold;color:#ffffff;}'
            'QPushButton#dangerBtn{background:#462530;border-color:#f7768e;color:#ffd0d8;}'
        )
        self._orig_taskbar_side = controller.cfg.get('taskbar_widget_side', 'off')
        self._orig_taskbar_mon = controller.cfg.get('taskbar_widget_monitor', '')
        if hasattr(controller, '_taskbar_widget_active') and controller._taskbar_widget_active():
            controller._deactivate_taskbar_widget()
        self._orig_geom = (controller.x(), controller.y(), controller.width(), controller.height())
        self._orig_lock_pos = bool(getattr(controller, 'lock_position', False))
        self._orig_lock_size = bool(getattr(controller, 'lock_size', False))
        self._orig_enabled = bool(controller.cfg.get('custom_layout_enabled', False))
        self._orig_active = controller.cfg.get('custom_layout_active', 'default')
        self._orig_layouts = copy.deepcopy(controller.cfg.get('custom_layouts', {}))
        self._orig_stack_idx = controller.stack.currentIndex()
        self._working_name = self._orig_active if isinstance(self._orig_active, str) and self._orig_active else 'default'
        cw, ch = controller.custom_page.canvas_size()
        existing = validate_layout(self._orig_layouts.get(self._working_name))
        self._working_layout = existing or default_layout_for_size(cw, ch, 'auto')
        self._step = 1
        self._syncing_inspector = False
        self._undo_stack: list[list[dict]] = []
        self._build_ui()
        QShortcut(QKeySequence('Ctrl+Z'), self, activated=self._undo)
        self._enter_step(1)
        self._position_near_hud()

    def _build_ui(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setSpacing(8)
        self.header_lbl = QLabel()
        self.header_lbl.setStyleSheet('font-size:10.5pt;font-weight:bold;color:#ffffff;')
        root.addWidget(self.header_lbl)

        self.step1_box = QWidget()
        s1 = QVBoxLayout(self.step1_box)
        s1.setContentsMargins(0, 0, 0, 0)
        hint1 = QLabel(t('Перетащите HUD в нужное место и растяните окно до нужного размера.'))
        hint1.setWordWrap(True)
        hint1.setStyleSheet('color:#9fb0d4;')
        s1.addWidget(hint1)
        self.size_readout = QLabel()
        self.size_readout.setStyleSheet('font-size:12pt;font-weight:bold;color:#7aa2f7;padding:4px 0;')
        s1.addWidget(self.size_readout)
        form1 = QFormLayout()
        self.tpl_combo = QComboBox()
        for label, key in (
            ('По текущему размеру', 'auto'),
            ('Полоса (Strip)', 'strip'),
            ('Широкий (Wide)', 'wide'),
            ('Карточка (Card)', 'card'),
            ('Пустой холст', 'empty'),
        ):
            self.tpl_combo.addItem(t(label), key)
        form1.addRow(t('Стартовый шаблон:'), self.tpl_combo)
        self.resize_mode_combo = QComboBox()
        self.resize_mode_combo.addItem(t('Оставить блоки и поджать к краям'), 'clamp')
        self.resize_mode_combo.addItem(t('Масштабировать пропорционально'), 'scale')
        form1.addRow(t('При смене размера:'), self.resize_mode_combo)
        s1.addLayout(form1)
        self.chk_lock_pos = QCheckBox(t('Зафиксировать позицию после сохранения'))
        self.chk_lock_pos.setChecked(True)
        self.chk_lock_size = QCheckBox(t('Зафиксировать размер после сохранения'))
        self.chk_lock_size.setChecked(True)
        s1.addWidget(self.chk_lock_pos)
        s1.addWidget(self.chk_lock_size)
        btn_apply_tpl = QPushButton(t('Применить шаблон к окну'))
        btn_apply_tpl.clicked.connect(self._apply_template)
        s1.addWidget(btn_apply_tpl)
        s1.addStretch(1)
        root.addWidget(self.step1_box, 1)

        self.step2_box = QWidget()
        s2 = QVBoxLayout(self.step2_box)
        s2.setContentsMargins(0, 0, 0, 0)
        preset_row = QHBoxLayout()
        self.preset_combo = QComboBox()
        self._refresh_preset_combo()
        self.preset_combo.currentIndexChanged.connect(self._load_selected_preset)
        preset_row.addWidget(QLabel(t('Макет:')))
        preset_row.addWidget(self.preset_combo, 1)
        btn_new_p = QPushButton(t('Сохранить как…'))
        btn_new_p.clicked.connect(self._save_preset_as)
        preset_row.addWidget(btn_new_p)
        btn_del_p = QPushButton('')
        btn_del_p.setIcon(make_media_icon('close', '#f7768e', '#ffffff', 24))
        btn_del_p.setIconSize(QSize(14, 14))
        btn_del_p.setFixedWidth(28)
        btn_del_p.setToolTip(t('Удалить макет'))
        btn_del_p.clicked.connect(self._delete_preset)
        preset_row.addWidget(btn_del_p)
        s2.addLayout(preset_row)

        opts_row = QHBoxLayout()
        self.grid_combo = QComboBox()
        self.grid_combo.addItem(t('Сетка 4 px'), 4)
        self.grid_combo.addItem(t('Сетка 8 px'), 8)
        self.grid_combo.addItem(t('Без сетки'), 0)
        self.grid_combo.setCurrentIndex(max(0, self.grid_combo.findData(self._working_layout.get('grid_step', 4))))
        self.grid_combo.currentIndexChanged.connect(self._on_grid_changed)
        opts_row.addWidget(self.grid_combo)
        self.policy_combo = QComboBox()
        self.policy_combo.addItem(t('Недоступные: приглушать'), 'dim')
        self.policy_combo.addItem(t('Недоступные: скрывать'), 'hide')
        self.policy_combo.setCurrentIndex(max(0, self.policy_combo.findData(self._working_layout.get('unsupported_policy', 'dim'))))
        self.policy_combo.currentIndexChanged.connect(self._on_policy_changed)
        opts_row.addWidget(self.policy_combo)
        s2.addLayout(opts_row)

        pal_group = QGroupBox(t('Добавить блок'))
        pal_scroll = QScrollArea()
        pal_scroll.setWidgetResizable(True)
        pal_inner = QWidget()
        pal_grid = QGridLayout(pal_inner)
        pal_grid.setSpacing(4)
        for idx, (kind, spec) in enumerate(BLOCK_CATALOG.items()):
            b = QPushButton(f'+ {t(spec.label_ru)}')
            b.clicked.connect(lambda _=False, k=kind: self._add_block(k))
            pal_grid.addWidget(b, idx // 2, idx % 2)
        pal_scroll.setWidget(pal_inner)
        pg_lay = QVBoxLayout(pal_group)
        pg_lay.setContentsMargins(4, 4, 4, 4)
        pg_lay.addWidget(pal_scroll)
        s2.addWidget(pal_group, 1)

        insp = QGroupBox(t('Выбранный блок'))
        ig = QGridLayout(insp)
        self.sp_x, self.sp_y = QSpinBox(), QSpinBox()
        self.sp_w, self.sp_h = QSpinBox(), QSpinBox()
        self.sp_font = QSpinBox()
        self.sp_x.setRange(0, 2400); self.sp_y.setRange(0, 1200)
        self.sp_w.setRange(10, 2400); self.sp_h.setRange(10, 1200)
        self.sp_font.setRange(0, 36)
        self.sp_font.setSpecialValueText(t('Авто'))
        for sp in (self.sp_x, self.sp_y, self.sp_w, self.sp_h, self.sp_font):
            sp.valueChanged.connect(self._on_inspector_changed)
        ig.addWidget(QLabel('X'), 0, 0); ig.addWidget(self.sp_x, 0, 1)
        ig.addWidget(QLabel('Y'), 0, 2); ig.addWidget(self.sp_y, 0, 3)
        ig.addWidget(QLabel('W'), 1, 0); ig.addWidget(self.sp_w, 1, 1)
        ig.addWidget(QLabel('H'), 1, 2); ig.addWidget(self.sp_h, 1, 3)
        ig.addWidget(QLabel(t('Шрифт')), 2, 0); ig.addWidget(self.sp_font, 2, 1)
        btn_cy = QPushButton(t('Центр Y'))
        btn_cy.clicked.connect(self._center_selected_y)
        ig.addWidget(btn_cy, 2, 2)
        btn_del_b = QPushButton(t('Удалить'))
        btn_del_b.setObjectName('dangerBtn')
        btn_del_b.clicked.connect(self._delete_selected_block)
        ig.addWidget(btn_del_b, 2, 3)
        self.chk_elastic = QCheckBox(t('Растягивать по ширине'))
        self.chk_elastic.setEnabled(False)
        self.chk_elastic.toggled.connect(self._on_elastic_toggled)
        ig.addWidget(self.chk_elastic, 3, 0, 1, 4)
        s2.addWidget(insp)

        tools_row = QHBoxLayout()
        btn_undo = QPushButton(t('Отменить (Ctrl+Z)'))
        btn_undo.clicked.connect(self._undo)
        tools_row.addWidget(btn_undo)
        btn_dist = QPushButton(t('Распределить ровно'))
        btn_dist.clicked.connect(self._distribute_even)
        tools_row.addWidget(btn_dist)
        s2.addLayout(tools_row)

        io_row = QHBoxLayout()
        btn_exp = QPushButton(t('Экспорт JSON…'))
        btn_exp.clicked.connect(self._export_json)
        btn_imp = QPushButton(t('Импорт JSON…'))
        btn_imp.clicked.connect(self._import_json)
        io_row.addWidget(btn_exp)
        io_row.addWidget(btn_imp)
        s2.addLayout(io_row)
        root.addWidget(self.step2_box, 1)

        nav = QHBoxLayout()
        self.btn_back = QPushButton(t('← Размер окна'))
        self.btn_back.clicked.connect(lambda: self._enter_step(1))
        nav.addWidget(self.btn_back)
        nav.addStretch(1)
        btn_cancel = QPushButton(t('Отмена'))
        btn_cancel.clicked.connect(self.reject)
        nav.addWidget(btn_cancel)
        self.btn_next = QPushButton(t('Зафиксировать → к блокам'))
        self.btn_next.setObjectName('primaryBtn')
        self.btn_next.clicked.connect(self._on_primary_clicked)
        nav.addWidget(self.btn_next)
        root.addLayout(nav)

    def _position_near_hud(self):
        c = self.controller
        scr = QApplication.screenAt(c.frameGeometry().center()) or QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else QRect(0, 0, 1280, 720)
        x = max(avail.left() + 8, min(avail.right() - self.width() - 8, c.x()))
        below = c.y() + c.height() + 10
        above = c.y() - self.height() - 10
        y = below if below + self.height() <= avail.bottom() else (above if above >= avail.top() else avail.top() + 24)
        self.move(x, y)

    def update_live_size(self, w: int, h: int):
        if hasattr(self, 'size_readout'):
            self.size_readout.setText(f"{self._t('Текущее окно')}: {w} × {h} px")

    def _enter_step(self, step: int):
        self._step = step
        ctrl = self.controller
        ctrl._custom_editor_step = step
        if step == 1:
            # Always allow dragging & resizing the outer HUD window in Step 1.
            ctrl.lock_position = False
            ctrl.lock_size = False
            self.header_lbl.setText(self._t('Шаг 1 из 2 — Позиция и размер окна'))
            self.step1_box.show()
            self.step2_box.hide()
            self.btn_back.hide()
            self.btn_next.setText(self._t('Зафиксировать → к блокам'))
            self.update_live_size(ctrl.width(), ctrl.height())
        else:
            # Freeze outer window while arranging inner blocks.
            ctrl.lock_position = True
            ctrl.lock_size = True
            cw, ch = ctrl.custom_page.canvas_size()
            mode = self.resize_mode_combo.currentData() or 'clamp'
            self._working_layout = resize_canvas_blocks(self._working_layout, cw, ch, mode=mode)
            self.header_lbl.setText(self._t('Шаг 2 из 2 — Расстановка блоков'))
            self.step1_box.hide()
            self.step2_box.show()
            self.btn_back.show()
            self.btn_next.setText(self._t('Сохранить и включить'))
        ctrl.custom_page.set_layout_data(self._working_layout)
        ctrl.stack.setCurrentIndex(4)
        ctrl.custom_page.show_editor_overlay(step, on_change=self._on_overlay_change, on_select=self._on_overlay_select, on_before_change=self._push_undo)
        self._on_overlay_select(ctrl.custom_page._editor_overlay.selected_id if ctrl.custom_page._editor_overlay else None)

    def _push_undo(self):
        snap = copy.deepcopy(self._working_layout.get('blocks', []))
        if self._undo_stack and self._undo_stack[-1] == snap:
            return
        self._undo_stack.append(snap)
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)

    def _undo(self):
        if not self._undo_stack:
            return
        self._working_layout['blocks'] = self._undo_stack.pop()
        self.controller.custom_page.set_layout_data(self._working_layout)
        self._on_overlay_select(None)

    def _distribute_even(self):
        self._push_undo()
        cw, _ = self.controller.custom_page.canvas_size()
        self._working_layout['blocks'] = distribute_blocks_horizontally(self._working_layout.get('blocks', []), cw)
        self.controller.custom_page.set_layout_data(self._working_layout)

    def _on_elastic_toggled(self, checked: bool):
        if self._syncing_inspector:
            return
        blk = self._selected_block()
        if not blk or blk['type'] not in ELASTIC_KINDS:
            return
        self._push_undo()
        blk['elastic'] = bool(checked)
        self.controller.custom_page.set_layout_data(self._working_layout)

    def _apply_template(self):
        self._push_undo()
        tpl = self.tpl_combo.currentData() or 'auto'
        cw, ch = self.controller.custom_page.canvas_size()
        self._working_layout = default_layout_for_size(cw, ch, tpl)
        self.controller.custom_page.set_layout_data(self._working_layout)

    def _refresh_preset_combo(self):
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for n in sorted(set(self._orig_layouts.keys()) | {self._working_name}):
            self.preset_combo.addItem(n, n)
        self.preset_combo.setCurrentIndex(max(0, self.preset_combo.findData(self._working_name)))
        self.preset_combo.blockSignals(False)

    def _load_selected_preset(self):
        name = self.preset_combo.currentData()
        if not name:
            return
        self._orig_layouts[self._working_name] = copy.deepcopy(self._working_layout)
        self._working_name = name
        loaded = validate_layout(self._orig_layouts.get(name))
        if loaded is not None:
            cw, ch = self.controller.custom_page.canvas_size()
            self._working_layout = resize_canvas_blocks(loaded, cw, ch, 'clamp')
            self.grid_combo.blockSignals(True)
            self.grid_combo.setCurrentIndex(max(0, self.grid_combo.findData(self._working_layout.get('grid_step', 4))))
            self.grid_combo.blockSignals(False)
            self.policy_combo.blockSignals(True)
            self.policy_combo.setCurrentIndex(max(0, self.policy_combo.findData(self._working_layout.get('unsupported_policy', 'dim'))))
            self.policy_combo.blockSignals(False)
            self.controller.custom_page.set_layout_data(self._working_layout)
            self._on_overlay_select(None)

    def _save_preset_as(self):
        name, ok = QInputDialog.getText(self, self._t('Новый макет'), self._t('Название макета:'))
        name = name.strip()
        if not ok or not name:
            return
        self._working_name = name[:40]
        self._orig_layouts[self._working_name] = copy.deepcopy(self._working_layout)
        self._refresh_preset_combo()

    def _delete_preset(self):
        if self._working_name in self._orig_layouts and len(self._orig_layouts) > 1:
            self._orig_layouts.pop(self._working_name, None)
            self._working_name = next(iter(self._orig_layouts.keys()))
            self._refresh_preset_combo()
            self._load_selected_preset()

    def _on_grid_changed(self):
        self._working_layout['grid_step'] = int(self.grid_combo.currentData() or 0)
        if self.controller.custom_page._editor_overlay:
            self.controller.custom_page._editor_overlay.update()

    def _on_policy_changed(self):
        self._working_layout['unsupported_policy'] = self.policy_combo.currentData() or 'dim'
        self.controller.custom_page.layout_data['unsupported_policy'] = self._working_layout['unsupported_policy']

    def _add_block(self, kind: str):
        blocks = self._working_layout.setdefault('blocks', [])
        if len(blocks) >= MAX_BLOCKS:
            QMessageBox.information(self, self._t('Лимит блоков'), f'{MAX_BLOCKS}')
            return
        self._push_undo()
        spec = BLOCK_CATALOG[kind]
        cw, ch = self.controller.custom_page.canvas_size()
        x, y, w, h = clamp_rect((cw - spec.default_w) // 2, (ch - spec.default_h) // 2, spec.default_w, spec.default_h, cw, ch, spec.min_w, spec.min_h, pad=2)
        bid = f'{kind}_{uuid.uuid4().hex[:6]}'
        blocks.append({'id': bid, 'type': kind, 'x': x, 'y': y, 'w': w, 'h': h, 'font_px': spec.default_font, 'align': 'left', 'elastic': kind in ELASTIC_KINDS})
        self.controller.custom_page.set_layout_data(self._working_layout)
        ov = self.controller.custom_page._editor_overlay
        if ov is not None:
            ov.selected_id = bid
            ov.update()
        self._on_overlay_select(bid)

    def _selected_block(self) -> dict | None:
        ov = self.controller.custom_page._editor_overlay
        bid = ov.selected_id if ov else None
        return next((b for b in self._working_layout.get('blocks', []) if b['id'] == bid), None)

    def _on_overlay_change(self, bid: str | None):
        self._working_layout['blocks'] = list(self.controller.custom_page.layout_data.get('blocks', []))
        self._on_overlay_select(bid)

    def _on_overlay_select(self, bid: str | None):
        blk = next((b for b in self._working_layout.get('blocks', []) if b['id'] == bid), None)
        self._syncing_inspector = True
        enabled = blk is not None
        for sp in (self.sp_x, self.sp_y, self.sp_w, self.sp_h, self.sp_font):
            sp.setEnabled(enabled)
        if hasattr(self, 'chk_elastic'):
            can_el = bool(blk and blk['type'] in ELASTIC_KINDS)
            self.chk_elastic.setEnabled(can_el)
            self.chk_elastic.setChecked(bool(blk and blk.get('elastic', False) and can_el))
        if blk:
            self.sp_x.setValue(int(blk['x']))
            self.sp_y.setValue(int(blk['y']))
            self.sp_w.setValue(int(blk['w']))
            self.sp_h.setValue(int(blk['h']))
            self.sp_font.setValue(int(blk.get('font_px', 0)))
        self._syncing_inspector = False

    def _on_inspector_changed(self):
        if self._syncing_inspector:
            return
        blk = self._selected_block()
        if not blk:
            return
        self._push_undo()
        spec = BLOCK_CATALOG[blk['type']]
        cw, ch = self.controller.custom_page.canvas_size()
        x, y, w, h = clamp_rect(
            self.sp_x.value(), self.sp_y.value(), self.sp_w.value(), self.sp_h.value(),
            cw, ch, spec.min_w, spec.min_h, pad=2,
        )
        blk['x'], blk['y'], blk['w'], blk['h'] = x, y, w, h
        blk['font_px'] = self.sp_font.value()
        self.controller.custom_page.set_layout_data(self._working_layout)
        if self.controller.custom_page._editor_overlay:
            self.controller.custom_page._editor_overlay.update()

    def _center_selected_y(self):
        blk = self._selected_block()
        if not blk:
            return
        self._push_undo()
        _, ch = self.controller.custom_page.canvas_size()
        self.sp_y.setValue(max(2, (ch - blk['h']) // 2))

    def _delete_selected_block(self):
        ov = self.controller.custom_page._editor_overlay
        if ov and ov.selected_id:
            ov._delete_block(ov.selected_id)
            self._working_layout['blocks'] = list(self.controller.custom_page.layout_data.get('blocks', []))

    def _export_json(self):
        path, _ = QFileDialog.getSaveFileName(self, self._t('Экспорт макета'), f'nathud_layout_{self._working_name}.json', 'JSON (*.json)')
        if not path:
            return
        Path(path).write_text(json.dumps(self._working_layout, ensure_ascii=False, indent=2), encoding='utf-8')

    def _import_json(self):
        path, _ = QFileDialog.getOpenFileName(self, self._t('Импорт макета'), '', 'JSON (*.json)')
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            QMessageBox.warning(self, self._t('Ошибка импорта'), self._t('Не удалось прочитать JSON-файл макета.'))
            return
        validated = validate_layout(raw)
        if validated is None:
            QMessageBox.warning(self, self._t('Ошибка импорта'), self._t('Файл не соответствует формату макета NatHUD.'))
            return
        cw, ch = self.controller.custom_page.canvas_size()
        self._working_layout = resize_canvas_blocks(validated, cw, ch, 'scale')
        self.controller.custom_page.set_layout_data(self._working_layout)

    def _on_primary_clicked(self):
        if self._step == 1:
            self._enter_step(2)
        else:
            self._save_and_finish()

    def _save_and_finish(self):
        ctrl = self.controller
        cw, ch = ctrl.custom_page.canvas_size()
        self._working_layout['canvas_w'] = cw
        self._working_layout['canvas_h'] = ch
        self._working_layout['window_w'] = ctrl.width()
        self._working_layout['window_h'] = ctrl.height()
        validated = validate_layout(self._working_layout) or default_layout_for_size(cw, ch, 'auto')
        validated['window_w'] = ctrl.width()
        validated['window_h'] = ctrl.height()
        self._orig_layouts[self._working_name] = validated
        ctrl.cfg['custom_layouts'] = self._orig_layouts
        ctrl.cfg['custom_layout_active'] = self._working_name
        ctrl.cfg['custom_layout_enabled'] = True
        if hasattr(ctrl, '_toggle_lock_position'):
            ctrl._toggle_lock_position(self.chk_lock_pos.isChecked())
        else:
            ctrl.lock_position = self.chk_lock_pos.isChecked()
            ctrl.cfg['lock_position'] = ctrl.lock_position
        if hasattr(ctrl, '_toggle_lock_size'):
            ctrl._toggle_lock_size(self.chk_lock_size.isChecked())
        else:
            ctrl.lock_size = self.chk_lock_size.isChecked()
            ctrl.cfg['lock_size'] = ctrl.lock_size
        ctrl._persist_settings()
        ctrl._custom_editor_step = 0
        ctrl.custom_page.set_layout_data(validated)
        ctrl.custom_page.hide_editor_overlay()
        ctrl.stack.setCurrentIndex(4)
        self.accept()

    def reject(self):
        ctrl = self.controller
        ctrl._custom_editor_step = 0
        ctrl.custom_page.hide_editor_overlay()
        ctrl.lock_position = self._orig_lock_pos
        ctrl.lock_size = self._orig_lock_size
        ctrl.cfg['custom_layout_enabled'] = self._orig_enabled
        ctrl.cfg['custom_layout_active'] = self._orig_active
        ctrl.cfg['custom_layouts'] = self._orig_layouts
        ox, oy, ow, oh = self._orig_geom
        ctrl.setGeometry(ox, oy, ow, oh)
        if self._orig_enabled and self._orig_active in self._orig_layouts:
            ctrl.custom_page.set_layout_data(self._orig_layouts[self._orig_active])
            ctrl.stack.setCurrentIndex(4)
        else:
            ctrl.stack.setCurrentIndex(min(3, self._orig_stack_idx))
        if getattr(self, '_orig_taskbar_side', 'off') in ('left', 'right') and hasattr(ctrl, '_set_taskbar_widget'):
            ctrl._set_taskbar_widget(self._orig_taskbar_side, self._orig_taskbar_mon or None)
        super().reject()


def handle_custom_resize(ctrl, w: int, h: int) -> bool:
    """Handle custom-layout resize/editor Step 1-2 geometry without bloating nathud.pyw."""
    step = getattr(ctrl, '_custom_editor_step', 0)
    if step == 1:
        if hasattr(ctrl, 'main_layout'):
            rm = resize_margin(w, h)
            ctrl.main_layout.setContentsMargins(rm, rm, rm, rm)
        wiz = getattr(ctrl, '_custom_layout_wizard', None)
        if wiz is not None and wiz.isVisible():
            wiz.update_live_size(w, h)
        if hasattr(ctrl, 'custom_page'):
            ctrl.custom_page.set_canvas_size(w, h)
        ctrl._refresh_card_style(w, h)
        return True
    active = ctrl.cfg.get('custom_layout_active', 'default')
    if step == 2 or (ctrl.cfg.get('custom_layout_enabled', False) and hasattr(ctrl, 'custom_page') and ctrl.cfg.get('custom_layouts', {}).get(active)):
        if hasattr(ctrl, 'main_layout'):
            rm = resize_margin(w, h)
            ctrl.main_layout.setContentsMargins(rm, rm, rm, rm)
        ctrl._is_cube = False
        ctrl.stack.setCurrentIndex(4)
        ctrl.custom_page.set_canvas_size(w, h)
        if not getattr(ctrl, '_live_resize', False):
            if not hasattr(ctrl, '_persist_timer'):
                ctrl._persist_timer = QTimer(ctrl)
                ctrl._persist_timer.setSingleShot(True)
                ctrl._persist_timer.timeout.connect(ctrl._persist_geometry)
            ctrl._persist_timer.start(350)
            ctrl._refresh_card_style(w, h)
        return True
    return False


def open_custom_layout_wizard(ctrl):
    existing = getattr(ctrl, '_custom_layout_wizard', None)
    if existing is not None and existing.isVisible():
        existing.raise_()
        existing.activateWindow()
        return
    ctrl._custom_layout_wizard = CustomLayoutWizard(ctrl)
    ctrl._custom_layout_wizard.finished.connect(lambda _r: setattr(ctrl, '_custom_layout_wizard', None))
    ctrl._custom_layout_wizard.show()


def toggle_custom_layout(ctrl, checked=None):
    target = (not ctrl.cfg.get('custom_layout_enabled', False)) if checked is None else bool(checked)
    if target and not ctrl.cfg.get('custom_layouts'):
        open_custom_layout_wizard(ctrl)
        return
    ctrl.cfg['custom_layout_enabled'] = target
    ctrl._persist_settings()
    if target:
        active = ctrl.cfg.get('custom_layout_active', 'default')
        data = ctrl.cfg.get('custom_layouts', {}).get(active)
        if data and hasattr(ctrl, 'custom_page'):
            ctrl.custom_page.set_layout_data(data)
            tw = int(data.get('window_w') or data.get('canvas_w') or ctrl.width())
            th = int(data.get('window_h') or data.get('canvas_h') or ctrl.height())
            ctrl.resize(tw, th)
            ctrl.stack.setCurrentIndex(4)
            return
    ctrl.cfg['custom_layout_enabled'] = False
    ctrl._apply_window_geometry()
