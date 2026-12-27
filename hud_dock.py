"""Edge Dock & Peek v2 controller + safe Qt animation helpers.

Pure geometry/policy helpers stay Qt-free for headless unit tests.
Supports left, right, and top screen edges, configurable reveal triggers
('hover', 'click', 'both'), pull-tab widget, track-change peek, lock_position
compatibility, and saved dock persistence across restarts.
"""
from __future__ import annotations

import os
import time
from typing import Optional

from desktop_mode import can_hide_at_edge, dock_position, dock_side
from win_backdrop import system_animations_enabled

DOCK_TRIGGERS = ('hover', 'click', 'both')
DOCK_SIDES = ('left', 'right', 'top')


def should_dock_reveal(
    trigger: str,
    *,
    hovered: bool = False,
    clicked: bool = False,
    pinned: bool = False,
    track_peeking: bool = False,
) -> bool:
    """Return True if the docked HUD should be revealed right now."""
    if pinned or track_peeking:
        return True
    mode = trigger if trigger in DOCK_TRIGGERS else 'hover'
    if mode == 'click':
        return bool(clicked)
    if mode == 'both':
        return bool(hovered or clicked)
    return bool(hovered)


def dock_tab_glyph(side: str, revealed: bool = False) -> str:
    """Return crisp directional glyph for the Dock & Peek pull-tab."""
    if side == 'left':
        return '‹' if revealed else '›'
    if side == 'right':
        return '›' if revealed else '‹'
    if side == 'top':
        return '⌃' if revealed else '⌄'
    return '›'


def dock_tab_geometry(
    hud_rect: tuple[int, int, int, int],
    workarea: tuple[int, int, int, int],
    side: str,
    revealed: bool = False,
    thickness: int = 16,
    length: int = 54,
) -> tuple[int, int, int, int]:
    """Compute physical/logical rect (x, y, w, h) for the minimal pull-tab handle."""
    hx, hy, hw, hh = (int(v) for v in hud_rect)
    sx, sy, sw, sh = (int(v) for v in workarea)
    if side == 'top':
        tw, th = min(length, max(32, hw)), thickness
        tx = max(sx, min(hx + (hw - tw) // 2, sx + max(0, sw - tw)))
        ty = (hy + hh) if revealed else sy
        ty = max(sy, min(ty, sy + max(0, sh - th)))
        return (tx, ty, tw, th)
    tw, th = thickness, min(length, max(32, hh))
    ty = max(sy, min(hy + (hh - th) // 2, sy + max(0, sh - th)))
    if side == 'left':
        tx = (hx + hw) if revealed else sx
    else:
        tx = (hx - tw) if revealed else (sx + sw - tw)
    tx = max(sx, min(tx, sx + max(0, sw - tw)))
    return (tx, ty, tw, th)


def _animations_active(enabled: bool) -> bool:
    if not enabled:
        return False
    if os.environ.get('QT_QPA_PLATFORM', '').strip().lower() == 'offscreen':
        return False
    return system_animations_enabled()


def animate_pos(widget, target_x: int, target_y: int, enabled: bool = True, duration_ms: int = 150) -> None:
    """Smoothly animate widget position using OutCubic easing, falling back to move()."""
    if widget is None:
        return
    tx, ty = int(target_x), int(target_y)
    prev = getattr(widget, '_nathud_pos_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except Exception:
            pass
        widget._nathud_pos_anim = None
    if widget.x() == tx and widget.y() == ty:
        return
    if not _animations_active(enabled):
        widget.move(tx, ty)
        return
    try:
        from qt_compat.QtCore import QEasingCurve, QPoint, QPropertyAnimation
        anim = QPropertyAnimation(widget, b'pos', widget)
        anim.setDuration(max(60, min(400, int(duration_ms))))
        anim.setStartValue(widget.pos())
        anim.setEndValue(QPoint(tx, ty))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        widget._nathud_pos_anim = anim
        anim.start()
    except Exception:
        widget.move(tx, ty)


def animate_opacity(widget, target_opacity: float, enabled: bool = True, duration_ms: int = 140) -> None:
    """Smoothly animate windowOpacity, falling back to immediate setWindowOpacity()."""
    if widget is None:
        return
    target = max(0.0, min(1.0, float(target_opacity)))
    prev = getattr(widget, '_nathud_op_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except Exception:
            pass
        widget._nathud_op_anim = None
    try:
        cur = float(widget.windowOpacity())
    except Exception:
        cur = target
    if abs(cur - target) < 0.01 or not _animations_active(enabled):
        widget.setWindowOpacity(target)
        return
    try:
        from qt_compat.QtCore import QEasingCurve, QPropertyAnimation
        anim = QPropertyAnimation(widget, b'windowOpacity', widget)
        anim.setDuration(max(60, min(400, int(duration_ms))))
        anim.setStartValue(cur)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        widget._nathud_op_anim = anim
        anim.start()
    except Exception:
        widget.setWindowOpacity(target)


class EdgeDockController:
    """Manages Edge Dock & Peek v2 (left/right/top, hover/click/both, pull-tab, track peek)."""

    def __init__(self, hud):
        from qt_compat.QtCore import QTimer
        self.hud = hud
        self.side: Optional[str] = None
        self.screen_name: Optional[str] = None
        self.hidden: bool = False
        self.pinned_out: bool = False
        self.track_peek_until: float = 0.0
        self._tab = None

        self.hide_timer = QTimer(hud)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.slide_in)

        self.hover_timer = QTimer(hud)
        self.hover_timer.setInterval(150)
        self.hover_timer.timeout.connect(self.hover_poll)

    def _trigger(self) -> str:
        t = str(self.hud.cfg.get('edge_dock_trigger', 'hover') or 'hover')
        return t if t in DOCK_TRIGGERS else 'hover'

    def _anim_enabled(self) -> bool:
        return bool(self.hud.cfg.get('enable_animations', True))

    def _save_state(self, side: str = '', screen: str = '') -> None:
        self.hud.cfg['edge_dock_saved_side'] = side if side in DOCK_SIDES else ''
        self.hud.cfg['edge_dock_saved_screen'] = screen if side in DOCK_SIDES else ''

    def dock_screen(self):
        from qt_compat.QtWidgets import QApplication
        if self.screen_name is None:
            return None
        return next((sc for sc in QApplication.screens() if sc.name() == self.screen_name), None)

    def _workarea(self, screen) -> tuple[int, int, int, int]:
        return self.hud._workarea(screen)

    def dock_allowed(self, screen, side: str) -> bool:
        from qt_compat.QtWidgets import QApplication
        def box(r): return r.x(), r.y(), r.width(), r.height()
        rect = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        others = [box(sc.geometry()) for sc in QApplication.screens() if sc != screen]
        return can_hide_at_edge(rect, self._workarea(screen), box(screen.geometry()), others, side)

    def _ensure_tab(self):
        if self._tab is not None:
            return self._tab
        from qt_compat.QtCore import Qt
        from qt_compat.QtWidgets import QPushButton
        ctrl = self

        class _DockPullTab(QPushButton):
            def __init__(self):
                super().__init__(None)
                self.setWindowFlags(
                    Qt.WindowType.Tool
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowStaysOnTopHint
                )
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self.clicked.connect(ctrl.on_tab_clicked)

            def enterEvent(self, e):
                ctrl.on_tab_hovered()
                super().enterEvent(e)

        self._tab = _DockPullTab()
        self.apply_theme()
        return self._tab

    def apply_theme(self) -> None:
        if self._tab is None:
            return
        t = getattr(self.hud, 'current_theme', {}) or {}
        bg = t.get('surface', '#171826')
        border = t.get('accent', '#7aa2f7')
        txt = t.get('text', '#eef2ff')
        self._tab.setStyleSheet(
            f"QPushButton {{ background: {bg}; color: {txt}; border: 1px solid {border}; "
            f"border-radius: 6px; font-size: 13px; font-weight: bold; padding: 0; }}"
            f"QPushButton:hover {{ background: {t.get('btn_hover', '#2d304d')}; }}"
        )

    def _sync_tab(self) -> None:
        if (
            not self.side
            or not self.hud.cfg.get('edge_dock_enabled', False)
            or not self.hud.isVisible()
            or self.hud.isMinimized()
            or getattr(self.hud, '_explicit_hidden', False)
            or getattr(self.hud, '_idle_hidden', False)
        ):
            if self._tab is not None and self._tab.isVisible():
                self._tab.hide()
            return
        screen = self.dock_screen()
        if screen is None:
            if self._tab is not None:
                self._tab.hide()
            return
        trigger = self._trigger()
        show_tab = self.hidden or trigger in ('click', 'both')
        if not show_tab:
            if self._tab is not None and self._tab.isVisible():
                self._tab.hide()
            return
        tab = self._ensure_tab()
        self.apply_theme()
        area = self._workarea(screen)
        hud_rect = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        revealed = not self.hidden
        tx, ty, tw, th = dock_tab_geometry(hud_rect, area, self.side, revealed=revealed)
        tab.setText(dock_tab_glyph(self.side, revealed=revealed))
        tab.setGeometry(tx, ty, tw, th)
        if not tab.isVisible():
            tab.show()
        tab.raise_()

    def on_tab_hovered(self) -> None:
        if not self.side or self._trigger() == 'click':
            return
        self.hide_timer.stop()
        if self.hidden:
            self.slide_out()

    def on_tab_clicked(self) -> None:
        if not self.side:
            return
        trigger = self._trigger()
        if trigger == 'click':
            if self.hidden:
                self.pinned_out = True
                self.slide_out()
            else:
                self.pinned_out = False
                self.slide_in(force=True)
        elif trigger == 'both':
            self.pinned_out = not self.pinned_out
            if self.pinned_out:
                self.slide_out()
            else:
                self.slide_in(force=True)
        else:
            if self.hidden:
                self.slide_out()
            else:
                self.slide_in(force=True)

    def clear(self, reveal: bool = False, forget_saved: bool = False) -> None:
        self.hide_timer.stop()
        self.hover_timer.stop()
        self.track_peek_until = 0.0
        self.pinned_out = False
        if reveal and self.side:
            self.slide_out()
        self.side = None
        self.screen_name = None
        self.hidden = False
        if self._tab is not None and self._tab.isVisible():
            self._tab.hide()
        if forget_saved:
            self._save_state('', '')

    def teardown(self) -> None:
        self.hide_timer.stop()
        self.hover_timer.stop()
        if self._tab is not None:
            try:
                self._tab.hide()
                self._tab.deleteLater()
            except Exception:
                pass
            self._tab = None

    def toggle_enabled(self, checked: bool) -> None:
        self.hud.cfg['edge_dock_enabled'] = bool(checked)
        if not checked:
            self.clear(reveal=True, forget_saved=True)
            self.hud._persist_geometry()
        else:
            self.clear(reveal=True)
        if hasattr(self.hud, 'tray_dock_act'):
            self.hud.tray_dock_act.setChecked(bool(checked))
        if hasattr(self.hud, '_persist_settings'):
            self.hud._persist_settings()
        self.hud._show_temp_cube_status('Док: вкл' if checked else 'Док: выкл')

    def check_arm(self, cursor, persist: bool = True) -> None:
        from qt_compat.QtWidgets import QApplication
        self.clear(forget_saved=True)
        if self.hud._taskbar_overlay_active() or not self.hud.cfg.get('edge_dock_enabled', False):
            return
        screen = QApplication.screenAt(cursor)
        if screen is None:
            return
        rect = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        side = dock_side(rect, self._workarea(screen))
        if side is None or not self.dock_allowed(screen, side):
            return
        self.side = side
        self.screen_name = screen.name()
        self.hidden = False
        self.pinned_out = False
        self._save_state(side, screen.name())
        if persist and hasattr(self.hud, '_persist_settings'):
            self.hud._persist_settings()
        self.hover_timer.start()
        self.slide_out()
        self.hide_timer.start(1500)

    def restore_saved(self) -> bool:
        if self.hud._taskbar_overlay_active() or not self.hud.cfg.get('edge_dock_enabled', False):
            return False
        saved_side = str(self.hud.cfg.get('edge_dock_saved_side', '') or '')
        saved_screen = str(self.hud.cfg.get('edge_dock_saved_screen', '') or '')
        if saved_side not in DOCK_SIDES:
            return False
        from qt_compat.QtWidgets import QApplication
        screen = next((sc for sc in QApplication.screens() if sc.name() == saved_screen), None) or self.hud.screen() or QApplication.primaryScreen()
        if screen is None or not self.dock_allowed(screen, saved_side):
            return False
        self.side = saved_side
        self.screen_name = screen.name()
        self.hover_timer.start()
        self.slide_in(force=True)
        return True

    def notify_track_change(self, peek_ms: int = 3500) -> None:
        if (
            not self.side
            or not self.hud.cfg.get('edge_dock_enabled', False)
            or not self.hud.cfg.get('edge_dock_peek_on_track', True)
            or not self.hidden
        ):
            return
        self.track_peek_until = time.monotonic() + max(1.0, float(peek_ms) / 1000.0)
        self.slide_out()
        self.hide_timer.start(int(peek_ms))

    def hover_poll(self) -> None:
        from qt_compat.QtCore import Qt
        from qt_compat.QtGui import QCursor
        from qt_compat.QtWidgets import QApplication
        if not self.side or not self.hud.cfg.get('edge_dock_enabled', False):
            self.hover_timer.stop()
            if self._tab is not None:
                self._tab.hide()
            return
        if not self.hud.isVisible() or self.hud.isMinimized() or getattr(self.hud, '_explicit_hidden', False) or getattr(self.hud, '_idle_hidden', False):
            if self._tab is not None and self._tab.isVisible():
                self._tab.hide()
            return
        if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return
        screen = self.dock_screen()
        if screen is None:
            self.clear()
            self.hud._schedule_screen_recovery()
            return
        cursor = QCursor.pos()
        inside_hud = self.hud.rect().contains(self.hud.mapFromGlobal(cursor))
        inside_tab = bool(self._tab is not None and self._tab.isVisible() and self._tab.geometry().contains(cursor))
        hovered = inside_hud or inside_tab
        peeking = time.monotonic() < self.track_peek_until
        trigger = self._trigger()
        want_reveal = should_dock_reveal(
            trigger,
            hovered=hovered,
            clicked=(not self.hidden and trigger == 'click'),
            pinned=self.pinned_out,
            track_peeking=peeking,
        )
        if want_reveal:
            self.hide_timer.stop()
            if self.hidden:
                self.slide_out()
        elif not self.hidden and trigger in ('hover', 'both') and not self.hide_timer.isActive():
            self.hide_timer.start(1500)
        self._sync_tab()

    def slide_out(self) -> None:
        if not self.side:
            return
        self.hide_timer.stop()
        screen = self.dock_screen()
        if screen is None:
            return
        rect = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        pos = dock_position(rect, self._workarea(screen), self.side, False)
        self.hidden = False
        animate_pos(self.hud, pos[0], pos[1], enabled=self._anim_enabled())
        self._sync_tab()

    def slide_in(self, force: bool = False) -> None:
        from qt_compat.QtCore import Qt
        from qt_compat.QtGui import QCursor
        from qt_compat.QtWidgets import QApplication
        if not self.hud.cfg.get('edge_dock_enabled', False) or not self.side:
            return
        if not force:
            if self.pinned_out or time.monotonic() < self.track_peek_until:
                return
            if self._trigger() == 'click':
                return
            if not self.hud.isVisible() or self.hud.isMinimized() or getattr(self.hud, '_explicit_hidden', False):
                return
            if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                self.hide_timer.start(1500)
                return
            cursor = QCursor.pos()
            if self.hud.rect().contains(self.hud.mapFromGlobal(cursor)):
                return
            if self._tab is not None and self._tab.isVisible() and self._tab.geometry().contains(cursor):
                return
        screen = self.dock_screen()
        if screen is None:
            self.clear()
            self.hud._schedule_screen_recovery()
            return
        rect = (self.hud.x(), self.hud.y(), self.hud.width(), self.hud.height())
        if not self.dock_allowed(screen, self.side):
            self.clear(reveal=True)
            return
        peek = 4 if self._trigger() in ('click', 'both') else 12
        pos = dock_position(rect, self._workarea(screen), self.side, True, peek=peek)
        self.hidden = True
        animate_pos(self.hud, pos[0], pos[1], enabled=self._anim_enabled())
        self._sync_tab()
