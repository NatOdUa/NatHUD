"""Unit & headless Qt tests for NatHUD v2.30.0 polish improvements."""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hud_actions
from ui_locale import LANGUAGE_CODES, translate_text
from ui_strings import I18N


class TestMixerSecondClickToggle(unittest.TestCase):
    def test_deactivation_suppresses_immediate_reopen_then_next_click_opens(self):
        state = {'vis': False}
        fake_win = NS(
            _last_deact_hide_ts=0.0,
            _suppress_next_toggle_until=0.0,
            isVisible=lambda: state['vis'],
            hide=Mock(side_effect=lambda: state.__setitem__('vis', False)),
            show_smart=Mock(side_effect=lambda anchor='hud': state.__setitem__('vis', True)),
        )
        ctrl = NS(cfg={'audio_mixer_enabled': True, 'audio_mixer_mode': 'hud'}, _audio_mixer_win=fake_win)
        # Simulate mousePress on HUD mixer button hiding popover via ActivationChange
        now = time.monotonic()
        fake_win._last_deact_hide_ts = now
        fake_win._suppress_next_toggle_until = now + 1.0
        # Corresponding mouseRelease calls toggle_audio_mixer -> must stay closed!
        hud_actions.toggle_audio_mixer(ctrl, anchor='hud')
        self.assertFalse(state['vis'])
        fake_win.show_smart.assert_not_called()
        # Next deliberate click must open immediately!
        hud_actions.toggle_audio_mixer(ctrl, anchor='hud')
        self.assertTrue(state['vis'])
        fake_win.show_smart.assert_called_once()
        # Clicking again while visible hides cleanly
        hud_actions.toggle_audio_mixer(ctrl, anchor='hud')
        self.assertFalse(state['vis'])
        fake_win.hide.assert_called_once()

    def test_force_open_bypasses_deactivation_suppression(self):
        state = {'vis': False}
        fake_win = NS(
            _last_deact_hide_ts=time.monotonic(),
            _suppress_next_toggle_until=time.monotonic() + 1.0,
            isVisible=lambda: state['vis'],
            hide=Mock(),
            show_smart=Mock(side_effect=lambda anchor='hud': state.__setitem__('vis', True)),
        )
        ctrl = NS(cfg={'audio_mixer_enabled': True, 'audio_mixer_mode': 'hud'}, _audio_mixer_win=fake_win)
        hud_actions.toggle_audio_mixer(ctrl, anchor='hud', force_open=True)
        self.assertTrue(state['vis'])
        fake_win.show_smart.assert_called_once()


class TestV230LazyLoadAndCleanup(unittest.TestCase):
    def test_subprocess_import_stays_lazy(self):
        code = (
            "import importlib.util, sys; "
            f"sys.path.insert(0, {str(ROOT)!r}); "
            f"spec = importlib.util.spec_from_file_location('nathud_lazy_chk', {str(ROOT / 'nathud.pyw')!r}); "
            "mod = importlib.util.module_from_spec(spec); "
            "spec.loader.exec_module(mod); "
            "bad = [m for m in ('hud_dialogs','hud_custom_layout','mixer_backend','hud_mixer_popover','volume_osd_hook','user_plugins') if m in sys.modules]; "
            "assert not bad, bad; print('LAZY_OK')"
        )
        res = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn('LAZY_OK', res.stdout)

    def test_all_tabs_label_translated_in_12_languages(self):
        for lang in LANGUAGE_CODES:
            val = translate_text('Все разделы', lang, I18N)
            self.assertTrue(val and isinstance(val, str))
            if lang != 'ru':
                self.assertNotEqual(val, 'Все разделы', f'Untranslated for {lang}')

    def test_nathud_line_count_under_budget(self):
        lines = (ROOT / 'nathud.pyw').read_text(encoding='utf-8').splitlines()
        self.assertLess(len(lines), 4100)


class TestV230ProgressiveSettingsAndDevFlag(unittest.TestCase):
    def test_dev_mock_button_hidden_by_default(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from network_media.device_dialog import NetworkMediaDeviceDialog
        app = QApplication.instance() or QApplication([])
        mgr = NS(
            is_enabled=False,
            devices=[],
            last_error='',
            active_device=None,
            last_snapshot=None,
            is_remote_active=False,
            router=NS(is_remote=False, active_device_id=None),
            devices_changed=NS(connect=lambda *a: None, disconnect=lambda *a: None),
            scan_status=NS(connect=lambda *a: None, disconnect=lambda *a: None),
            snapshot_changed=NS(connect=lambda *a: None, disconnect=lambda *a: None),
            registry=NS(all_devices=lambda: [], get=lambda _i: None, list_devices=lambda: [], list_all=lambda: [], get_all=lambda: []),
        )
        old = os.environ.pop('NATHUD_DEV', None)
        try:
            d1 = NetworkMediaDeviceDialog(parent=None, cfg={}, remote_manager=mgr)
            self.assertTrue(d1.btn_add_mock.isHidden())
            d1.close()
            d1.deleteLater()
            os.environ['NATHUD_DEV'] = '1'
            d2 = NetworkMediaDeviceDialog(parent=None, cfg={}, remote_manager=mgr)
            self.assertFalse(d2.btn_add_mock.isHidden())
            d2.close()
            d2.deleteLater()
        finally:
            if old is None:
                os.environ.pop('NATHUD_DEV', None)
            else:
                os.environ['NATHUD_DEV'] = old
            app.processEvents()

    def test_progressive_disclosure_hides_disabled_rows_and_tabs_and_search_reveals(self):
        import importlib.util
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        old_cfg = os.environ.get('NATHUD_CONFIG_DIR')
        old_ni = os.environ.get('NATHUD_NONINTERACTIVE')
        os.environ['NATHUD_NONINTERACTIVE'] = '1'
        from qt_compat.QtWidgets import QApplication, QCheckBox, QDialog, QFormLayout, QLineEdit, QListWidget, QTabWidget
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            os.environ['NATHUD_CONFIG_DIR'] = td
            orig_exec = QDialog.exec
            try:
                spec = importlib.util.spec_from_file_location('nathud_v230_set', ROOT / 'nathud.pyw')
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                app = QApplication.instance() or QApplication([])
                w = mod.NatHUDWindow()
                try:
                    w.cfg['snap_to_edges'] = False
                    w.cfg['border_color_mode'] = 'none'
                    w.cfg['settings_show_all_tabs'] = False
                    w.cfg['enable_global_hotkeys'] = False
                    w.cfg['user_plugins_enabled'] = False
                    w.cfg['remote_bot_enabled'] = False
                    w.cfg['remote_bot_url'] = ''
                    w.cfg['navidrome_url'] = ''
                    w.cfg['network_media_enabled'] = False
                    w.cfg['network_devices'] = []
                    captured = {}

                    def fake_exec(dlg):
                        nav = dlg.findChild(QListWidget, 'settingsNavigation')
                        tw = dlg.findChild(QTabWidget)
                        search = dlg.findChild(QLineEdit)
                        all_cb = next(c for c in dlg.findChildren(QCheckBox) if c.text() == 'Все разделы')
                        captured['nav_hidden_simple'] = {nav.item(i).text(): nav.item(i).isHidden() for i in range(nav.count())}
                        # Disabled sub-rows must be hidden when parent is off
                        sz_form = tw.widget(1).findChild(QFormLayout)
                        for r in range(sz_form.rowCount()):
                            li = sz_form.itemAt(r, QFormLayout.ItemRole.LabelRole)
                            fi = sz_form.itemAt(r, QFormLayout.ItemRole.FieldRole)
                            if li and fi and li.widget() and fi.widget() and li.widget().text() == 'Сила магнита (px)':
                                captured['snap_hidden'] = fi.widget().isHidden()
                                captured['snap_enabled'] = fi.widget().isEnabled()
                        # Toggle All Tabs reveals Telegram/Плагины
                        all_cb.setChecked(True)
                        app.processEvents()
                        captured['nav_hidden_all'] = {nav.item(i).text(): nav.item(i).isHidden() for i in range(nav.count())}
                        all_cb.setChecked(False)
                        app.processEvents()
                        # Search finds hidden tab row
                        search.setText('плагин')
                        app.processEvents()
                        captured['plugins_visible_on_search'] = not nav.item(11).isHidden()
                        return 0

                    QDialog.exec = fake_exec
                    w._open_organized_settings()
                    QDialog.exec = orig_exec
                    self.assertTrue(captured['nav_hidden_simple']['Telegram'])
                    self.assertTrue(captured['nav_hidden_simple']['Плагины'])
                    self.assertFalse(captured['nav_hidden_simple']['Общие'])
                    self.assertFalse(captured['nav_hidden_simple']['Микшер'])
                    self.assertTrue(captured['snap_hidden'])
                    self.assertFalse(captured['snap_enabled'])
                    self.assertFalse(captured['nav_hidden_all']['Telegram'])
                    self.assertFalse(captured['nav_hidden_all']['Плагины'])
                    self.assertTrue(captured['plugins_visible_on_search'])
                finally:
                    QDialog.exec = orig_exec
                    w._shutdown_started = True
                    for tname in ('timer', '_watchdog_timer', '_heartbeat_timer', '_desktop_timer'):
                        if hasattr(w, tname):
                            getattr(w, tname).stop()
                    if hasattr(w, 'smtc'):
                        w.smtc.stop()
                    if hasattr(w, 'hotkey_listener'):
                        w.hotkey_listener.stop()
                    w.close()
            finally:
                QDialog.exec = orig_exec
                if old_cfg is None:
                    os.environ.pop('NATHUD_CONFIG_DIR', None)
                else:
                    os.environ['NATHUD_CONFIG_DIR'] = old_cfg
                if old_ni is None:
                    os.environ.pop('NATHUD_NONINTERACTIVE', None)
                else:
                    os.environ['NATHUD_NONINTERACTIVE'] = old_ni


class TestV230MouseAndTimings(unittest.TestCase):
    def test_xbutton_navigation(self):
        from qt_compat.QtCore import Qt
        ctrl = NS(cfg={'mouse_xbtn_nav': True}, _on_prev_clicked=Mock(), _on_next_clicked=Mock())
        self.assertTrue(hud_actions.handle_xbutton_press(ctrl, Qt.MouseButton.BackButton))
        ctrl._on_prev_clicked.assert_called_once()
        self.assertTrue(hud_actions.handle_xbutton_press(ctrl, Qt.MouseButton.ForwardButton))
        ctrl._on_next_clicked.assert_called_once()
        ctrl.cfg['mouse_xbtn_nav'] = False
        self.assertFalse(hud_actions.handle_xbutton_press(ctrl, Qt.MouseButton.BackButton))
        self.assertEqual(ctrl._on_prev_clicked.call_count, 1)

    def test_middle_click_action_and_legacy_migration(self):
        import config_support
        defaults = {'middle_click_source': True, 'middle_click_action': 'source'}
        self.assertEqual(config_support.normalize_config({'middle_click_source': False}, defaults)['middle_click_action'], 'off')
        self.assertEqual(config_support.normalize_config({'middle_click_action': 'bad'}, defaults)['middle_click_action'], 'source')
        ctrl = NS(
            cfg={'middle_click_action': 'source'},
            _cycle_active_source=Mock(),
            _on_next_clicked=Mock(),
            _toggle_play_pause=Mock(),
            _toggle_mute=Mock(),
        )
        for act, attr in (('source', '_cycle_active_source'), ('next', '_on_next_clicked'), ('play_pause', '_toggle_play_pause'), ('mute', '_toggle_mute')):
            ctrl.cfg['middle_click_action'] = act
            self.assertTrue(hud_actions.run_middle_click_action(ctrl))
            getattr(ctrl, attr).assert_called_once()
        ctrl.cfg['middle_click_action'] = 'off'
        self.assertFalse(hud_actions.run_middle_click_action(ctrl))

    def test_right_click_action_preserves_shift_menu(self):
        from qt_compat.QtCore import Qt
        ctrl = NS(cfg={'right_click_action': 'menu'})
        self.assertFalse(hud_actions.should_right_click_next(ctrl, Qt.KeyboardModifier.NoModifier))
        ctrl.cfg['right_click_action'] = 'next'
        self.assertTrue(hud_actions.should_right_click_next(ctrl, Qt.KeyboardModifier.NoModifier))
        self.assertFalse(hud_actions.should_right_click_next(ctrl, Qt.KeyboardModifier.ShiftModifier))
        self.assertFalse(hud_actions.should_right_click_next(ctrl, Qt.KeyboardModifier.ControlModifier))

    def test_left_click_action_short_click_drag_taskbar_and_modifiers(self):
        import config_support
        from qt_compat.QtCore import QPoint, Qt
        from qt_compat.QtWidgets import QApplication

        defaults = {'left_click_action': 'off'}
        for val in ('off', 'prev', 'next', 'play_pause'):
            self.assertEqual(config_support.normalize_config({'left_click_action': val}, defaults)['left_click_action'], val)
        self.assertEqual(config_support.normalize_config({'left_click_action': 'bad'}, defaults)['left_click_action'], 'off')

        class _Ev:
            def __init__(self, x, y, mods=Qt.KeyboardModifier.NoModifier, buttons=Qt.MouseButton.LeftButton):
                self._pt = QPoint(x, y)
                self._mods = mods
                self._buttons = buttons
                self.accepted = False
            def modifiers(self): return self._mods
            def buttons(self): return self._buttons
            def globalPosition(self):
                pt = self._pt
                return NS(toPoint=lambda: pt)
            def accept(self): self.accepted = True

        def _make_ctrl(action='prev', locked=False, taskbar=False, step=0):
            return NS(
                cfg={'left_click_action': action},
                lock_position=locked,
                _custom_editor_step=step,
                _docked_side=None,
                _drag_pos=None,
                _left_drag_moved=False,
                _left_press_origin=None,
                _left_click_armed=False,
                _taskbar_widget_active=lambda: taskbar,
                pos=lambda: QPoint(100, 100),
                _clear_dock=Mock(),
                _snap_drag_position=lambda p, _c: p,
                move=Mock(),
                _check_edge_dock=Mock(),
                _persist_geometry=Mock(),
                _persist_timer=NS(stop=Mock()),
                _on_prev_clicked=Mock(),
                _on_next_clicked=Mock(),
                _toggle_play_pause=Mock(),
            )

        # Direct dispatch
        for act, attr in (('prev', '_on_prev_clicked'), ('next', '_on_next_clicked'), ('play_pause', '_toggle_play_pause')):
            c = _make_ctrl(action=act)
            self.assertTrue(hud_actions.run_left_click_action(c))
            getattr(c, attr).assert_called_once()
        self.assertFalse(hud_actions.run_left_click_action(_make_ctrl(action='off')))

        # Short click triggers in normal mode and taskbar/locked mode
        for locked, taskbar in ((False, False), (True, False), (False, True)):
            c = _make_ctrl(action='prev', locked=locked, taskbar=taskbar)
            ep = _Ev(200, 200)
            self.assertTrue(hud_actions.handle_left_press(c, ep))
            self.assertTrue(ep.accepted)
            self.assertTrue(c._left_click_armed)
            er = _Ev(201, 200, buttons=Qt.MouseButton.NoButton)
            self.assertTrue(hud_actions.handle_left_release(c, er))
            self.assertTrue(er.accepted)
            c._on_prev_clicked.assert_called_once()

        # Drag past startDragDistance cancels left_click_action and moves window
        dist = max(12, QApplication.startDragDistance() + 2)
        c = _make_ctrl(action='prev')
        self.assertTrue(hud_actions.handle_left_press(c, _Ev(200, 200)))
        self.assertTrue(hud_actions.handle_left_move(c, _Ev(200 + dist, 200)))
        self.assertFalse(c._left_click_armed)
        c.move.assert_called_once()
        self.assertFalse(hud_actions.handle_left_release(c, _Ev(200 + dist, 200, buttons=Qt.MouseButton.NoButton)))
        c._on_prev_clicked.assert_not_called()
        c._persist_geometry.assert_called_once()

        # Off mode leaves press unhandled (normal drag still works)
        c = _make_ctrl(action='off')
        self.assertFalse(hud_actions.handle_left_press(c, _Ev(200, 200)))
        self.assertFalse(c._left_click_armed)
        self.assertIsNotNone(c._drag_pos)

        # Modifiers & custom editor step 2 do not trigger action
        for mod in (Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier):
            c = _make_ctrl(action='prev')
            self.assertFalse(hud_actions.handle_left_press(c, _Ev(200, 200, mods=mod)))
            self.assertFalse(hud_actions.handle_left_release(c, _Ev(200, 200, mods=mod, buttons=Qt.MouseButton.NoButton)))
            c._on_prev_clicked.assert_not_called()

        c = _make_ctrl(action='prev', step=2)
        hud_actions.handle_left_press(c, _Ev(200, 200))
        self.assertFalse(hud_actions.handle_left_release(c, _Ev(200, 200, buttons=Qt.MouseButton.NoButton)))
        c._on_prev_clicked.assert_not_called()

        # Cursor jump on release without move event also suppresses action
        c = _make_ctrl(action='prev')
        hud_actions.handle_left_press(c, _Ev(200, 200))
        self.assertFalse(hud_actions.handle_left_release(c, _Ev(200 + dist, 200, buttons=Qt.MouseButton.NoButton)))
        c._on_prev_clicked.assert_not_called()

    def test_shift_right_click_opens_context_menu_and_gear_button_tracks_mode(self):
        from unittest.mock import patch
        from qt_compat.QtCore import QEvent, QPoint, QPointF, Qt
        from qt_compat.QtGui import QContextMenuEvent, QMouseEvent
        from qt_compat.QtWidgets import QApplication, QPushButton
        import hud_layouts
        import hud_theme
        import nathud

        app = QApplication.instance() or QApplication([])

        # 1. Verify eventFilter lets Shift+RMB open ContextMenu while plain RMB and Ctrl+RMB skip track
        def _fake_hud(rmb_action='next'):
            from qt_compat.QtWidgets import QWidget
            obj = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
            QWidget.__init__(obj)
            obj.cfg = {'right_click_action': rmb_action, 'ctrl_mouse_nav': True, 'ctrl_middle_mute': True, 'middle_drag_move': True}
            obj._suppress_next_context_menu = False
            obj._gesture_button = None
            obj._on_next_clicked = Mock()
            obj._on_prev_clicked = Mock()
            obj._toggle_mute = Mock()
            return obj

        target = QPushButton()
        # Shift+RMB -> must NOT skip track, must NOT suppress ContextMenu
        h = _fake_hud('next')
        ev_shift = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(50, 50), Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(h.eventFilter(target, ev_shift))
        self.assertFalse(h._suppress_next_context_menu)
        h._on_next_clicked.assert_not_called()
        ev_ctx = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(50, 50), Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(h.eventFilter(target, ev_ctx))

        # Plain RMB when right_click_action == 'next' -> skips track & suppresses ContextMenu
        h2 = _fake_hud('next')
        ev_plain = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(50, 50), Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
        self.assertTrue(h2.eventFilter(target, ev_plain))
        self.assertTrue(h2._suppress_next_context_menu)
        h2._on_next_clicked.assert_called_once()
        ev_ctx2 = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(50, 50), Qt.KeyboardModifier.NoModifier)
        self.assertTrue(h2.eventFilter(target, ev_ctx2))
        self.assertFalse(h2._suppress_next_context_menu)

        # Ctrl+RMB -> skips track & suppresses ContextMenu
        h3 = _fake_hud('next')
        ev_ctrl = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(50, 50), Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(h3.eventFilter(target, ev_ctrl))
        self.assertTrue(h3._suppress_next_context_menu)
        h3._on_next_clicked.assert_called_once()

        # 2. Verify open_hud_menu_from_button builds and execs context menu below button
        fake_menu = NS(exec=Mock(), deleteLater=Mock())
        btn = QPushButton()
        btn.resize(16, 16)
        fake_owner = NS(_open_support_dialog=Mock())
        with patch('hud_context_menu.build_hud_context_menu', return_value=fake_menu) as m_build:
            hud_actions.open_hud_menu_from_button(fake_owner, btn)
        m_build.assert_called_once()
        fake_menu.exec.assert_called_once()
        fake_menu.deleteLater.assert_called_once()

        # 3. Verify gear button visibility in Strip, Wide, Card
        w = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
        w.cfg = {'right_click_action': 'menu', 'taskbar_widget_side': 'off', 'btn_visible_source': True, 'show_cover_art': False, 'btn_visible_cover': True}
        w.pinned = True
        w.lock_size = False
        w.current_theme = dict(hud_theme.THEMES['tokyo_night'])
        w.ui = lambda s: s
        w._set_ui_tooltip = lambda _w, _t: None
        w._on_prev_clicked = Mock()
        w._toggle_play_pause = Mock()
        w._on_next_clicked = Mock()
        w._toggle_pin = Mock()
        w._on_close_clicked = Mock()
        w._toggle_cube_mode = Mock()
        w._toggle_audio_mixer = Mock()
        w._toggle_star = Mock()
        w._cycle_repeat = Mock()
        w._cycle_ab_loop = Mock()
        w._clear_ab_loop = Mock()
        w._toggle_lyrics = Mock()
        w._open_speed_popup = Mock()
        w._toggle_mute = Mock()
        w._begin_seek_drag = Mock()
        w._on_strip_seek_released = Mock()
        w._begin_volume_drag = Mock()
        w._on_vol_released = Mock()
        w._format_seek_hover_time = lambda _v: '0:00'
        w._cycle_active_source = Mock()
        w._show_sessions_menu = Mock()
        w._show_target_menu = Mock()
        w._toggle_show_cover = Mock()
        w._update_pin_style = Mock()
        w._taskbar_widget_active = lambda: False
        w.get_effective_border_width = lambda _w, _h: 1.0
        w._open_support_dialog = Mock()
        w._default_cover_pixmap = nathud.create_default_cover_pixmap(44, 6)
        w.icon_prev = nathud.QIcon()
        w.icon_play = nathud.QIcon()
        w.icon_next = nathud.QIcon()
        w.icon_mute = nathud.QIcon()
        w.icon_unmute = nathud.QIcon()
        from qt_compat.QtWidgets import QWidget
        QWidget.__init__(w)
        w._build_ui()
        w._refresh_card_style = lambda force=False: None
        w.resize(340, 95)
        w._update_strip_responsive_layout(340, 48)
        w._update_responsive_layout(340, 95)
        w._update_card_responsive_layout(210, 350)
        self.assertTrue(w.strip_menu_btn.isHidden())
        self.assertTrue(w.wide_menu_btn.isHidden())
        self.assertTrue(w.card_menu_btn.isHidden())

        w.cfg['right_click_action'] = 'next'
        w._update_strip_responsive_layout(340, 48)
        w._update_responsive_layout(340, 95)
        w._update_card_responsive_layout(210, 350)
        self.assertFalse(w.strip_menu_btn.isHidden())
        self.assertFalse(w.wide_menu_btn.isHidden())
        self.assertFalse(w.card_menu_btn.isHidden())
        # Also visible in Taskbar mode even when pin/close are hidden
        w._taskbar_widget_active = lambda: True
        w._update_strip_responsive_layout(340, 48)
        self.assertFalse(w.strip_menu_btn.isHidden())
        self.assertTrue(w.strip_pin_btn.isHidden())
        self.assertTrue(w.strip_cls_btn.isHidden())
        w.deleteLater()
        app.processEvents()

    def test_timings_clamping_and_live_tooltip_update(self):
        import config_support
        import hud_geometry
        import hud_theme
        from hud_polish import HudPolishController

        self.assertEqual(hud_geometry.status_ms({'feedback_ms': 600}), 600)
        self.assertEqual(hud_geometry.status_ms({'feedback_ms': 100}), 400)
        self.assertEqual(hud_geometry.status_ms({'feedback_ms': 99999}), 8000)

        norm = config_support.normalize_config(
            {'feedback_ms': 200, 'vol_badge_ms': 99999, 'volume_osd_ms': 100, 'tooltip_delay_ms': -5, 'pill_collapse_ms': 50},
            {'feedback_ms': 2500, 'vol_badge_ms': 1500, 'volume_osd_ms': 1800, 'tooltip_delay_ms': 180, 'pill_collapse_ms': 1200},
        )
        self.assertEqual(norm['feedback_ms'], 400)
        self.assertEqual(norm['vol_badge_ms'], 5000)
        self.assertEqual(norm['volume_osd_ms'], 400)
        self.assertEqual(norm['tooltip_delay_ms'], 0)
        self.assertEqual(norm['pill_collapse_ms'], 300)

        fake_app = NS(_nathud_fast_tooltip_style=NS(_wake_ms=180))
        hud_theme.set_tooltip_delay(fake_app, 750)
        self.assertEqual(fake_app._nathud_fast_tooltip_style._wake_ms, 750)
        hud_theme.set_tooltip_delay(fake_app, 9999)
        self.assertEqual(fake_app._nathud_fast_tooltip_style._wake_ms, 1500)

        fake_polish = NS(hud=NS(cfg={'pill_collapse_ms': 2400}))
        self.assertEqual(HudPolishController._pill_collapse_ms(fake_polish), 2400)
        fake_polish.hud.cfg['pill_collapse_ms'] = 50
        self.assertEqual(HudPolishController._pill_collapse_ms(fake_polish), 300)

    def test_new_mouse_and_timing_i18n_keys_complete(self):
        keys = (
            'Боковые кнопки мыши — пред./след. трек',
            'Средняя кнопка (короткий клик)',
            'Выключено',
            'Правая кнопка по HUD',
            'Левая кнопка по HUD (короткий клик)',
            'Стандарт (перенос окна)',
            'Меню настроек (стандарт)',
            'Следующий трек (меню: Shift+ПКМ / трей)',
            'Меню и настройки (Shift+ПКМ)',
            'Тайминги и всплывающие подсказки',
            'Сообщения и тосты (мс)',
            'Плашка громкости у HUD (мс)',
            'Системный Volume OSD (мс)',
            'Задержка подсказок (мс)',
            'Сворачивание Dynamic Pill (мс)',
            'Сбросить тайминги по умолчанию',
            'Тайминги сброшены',
        )
        for key in keys:
            for lang in LANGUAGE_CODES:
                val = translate_text(key, lang, I18N)
                self.assertTrue(val and isinstance(val, str), f'Missing {key!r} for {lang}')
                if lang != 'ru':
                    self.assertNotEqual(val, key, f'Untranslated {key!r} for {lang}')


if __name__ == '__main__':
    unittest.main()
