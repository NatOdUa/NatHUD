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
        w._update_card_responsive_layout(240, 440)
        self.assertTrue(w.strip_menu_btn.isHidden())
        self.assertTrue(w.wide_menu_btn.isHidden())
        self.assertTrue(w.card_menu_btn.isHidden())

        w.cfg['right_click_action'] = 'next'
        w._update_strip_responsive_layout(340, 48)
        w._update_responsive_layout(340, 95)
        w._update_card_responsive_layout(240, 440)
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

    def test_shortcuts_popup_dynamic_content_visibility_lazy_and_seek_direction(self):
        import subprocess
        import sys
        from qt_compat.QtCore import QPoint, Qt
        from qt_compat.QtWidgets import QApplication, QWidget
        import hud_shortcuts_popup
        import hud_theme
        import mpv_support
        import nathud

        # 1. stream.view / URL / token sanitization
        self.assertEqual(mpv_support.sanitize_mpv_title({'title': 'Real Song'}, 'stream.view?id=abc&u=bob&t=tok'), 'Real Song')
        self.assertEqual(mpv_support.sanitize_mpv_title({}, 'stream.view?id=6ztoMYVa5q9UvSitIofH4f&v=1.13.0&c=Feishin'), '')
        self.assertEqual(mpv_support.sanitize_mpv_title({}, 'https://music.nat.od.ua/rest/stream.view?id=abc&u=nertyog&s=1&t=2'), '')
        self.assertEqual(
            mpv_support.sanitize_mpv_title({}, '', 'https://music.nat.od.ua/rest/stream.view?id=abc&u=nertyog&s=1&t=2'),
            '',
        )
        self.assertEqual(mpv_support.sanitize_mpv_title({}, '', r'C:\Music\01 - Demo Track.flac'), '01 - Demo Track')
        self.assertEqual(mpv_support.sanitize_mpv_title({}, 'Live Set'), 'Live Set')

        # 2. collect_active_shortcuts reflects live mouse/hotkey/seek changes and conflicts
        cfg = {
            'wheel_volume': True, 'wheel_volume_step': 7,
            'shift_wheel_seek': True, 'wheel_seek_step': 10, 'invert_wheel_seek': False,
            'ctrl_wheel_opacity': False, 'ctrl_alt_wheel_source': False,
            'left_click_action': 'prev', 'right_click_action': 'next',
            'middle_click_action': 'mute', 'middle_drag_move': True, 'lock_position': False,
            'ctrl_mouse_nav': True, 'ctrl_middle_mute': False, 'mouse_xbtn_nav': True,
            'double_click_mode': 'toggle', 'mixer_tray_icon': True,
            'enable_global_hotkeys': True,
            'global_hotkey_bindings': {'play_pause': 'Ctrl+Alt+P', 'next': 'Ctrl+Alt+N', 'prev': ''},
        }
        data = hud_shortcuts_popup.collect_active_shortcuts(cfg, hotkey_status={'next': 'error:1409'})
        mouse_dict = dict(data['mouse'])
        self.assertIn('±7%', mouse_dict['Колесо'])
        self.assertIn('±10', mouse_dict['Shift + Колесо'])
        self.assertIn('↓+ / ↑−', mouse_dict['Shift + Колесо'])
        self.assertEqual(mouse_dict['ЛКМ'], 'Предыдущий трек')
        self.assertEqual(mouse_dict['ПКМ'], 'Следующий трек')
        self.assertIn('Shift + ПКМ', mouse_dict)
        self.assertEqual(mouse_dict['СКМ'], 'Отключить / включить звук')
        self.assertNotIn('Ctrl + Колесо', mouse_dict)
        self.assertTrue(data['tray'])
        self.assertTrue(data['hotkeys_enabled'])
        hk_map = {c: (l, bad) for c, l, bad in data['hotkeys']}
        self.assertEqual(hk_map['Ctrl+Alt+P'][1], False)
        self.assertEqual(hk_map['Ctrl+Alt+N'][1], True)

        cfg['invert_wheel_seek'] = True
        cfg['enable_global_hotkeys'] = False
        data2 = hud_shortcuts_popup.collect_active_shortcuts(cfg)
        self.assertIn('↑+ / ↓−', dict(data2['mouse'])['Shift + Колесо'])
        self.assertFalse(data2['hotkeys_enabled'])
        self.assertEqual(data2['hotkeys'], [])

        # 3. Wheel seek direction: default Down = +step, Up = -step; inverted flips it
        class _WheelEv:
            def __init__(self, dy, mods=Qt.KeyboardModifier.ShiftModifier):
                self._dy = dy
                self._mods = mods
                self.accepted = False
            def angleDelta(self): return QPoint(0, self._dy)
            def pixelDelta(self): return QPoint(0, 0)
            def modifiers(self): return self._mods
            def accept(self): self.accepted = True

        hw = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
        QWidget.__init__(hw)
        hw.cfg = {'shift_wheel_seek': True, 'wheel_seek_step': 5, 'invert_wheel_seek': False, 'ctrl_alt_wheel_source': True, 'ctrl_wheel_opacity': True}
        hw.wheel_volume = True
        hw._wheel_steps = nathud.WheelSteps()
        seeks = []
        hw._step_seek = lambda s: seeks.append(s)
        hw.wheelEvent(_WheelEv(-120))  # down -> forward +5
        hw.wheelEvent(_WheelEv(120))   # up -> back -5
        self.assertEqual(seeks, [5, -5])
        hw.cfg['invert_wheel_seek'] = True
        hw.wheelEvent(_WheelEv(-120))  # inverted down -> -5
        hw.wheelEvent(_WheelEv(120))   # inverted up -> +5
        self.assertEqual(seeks, [5, -5, -5, 5])
        hw.deleteLater()

        # 4. Popup renders in offscreen Qt, footer buttons open target settings tab, and btn_visible_help toggles ? button
        app = QApplication.instance() or QApplication([])
        opened_tabs = []
        ctrl = NS(
            cfg=dict(cfg, btn_visible_help=True),
            current_theme=dict(hud_theme.THEMES['tokyo_night']),
            ui=lambda s: s,
            hotkey_listener=NS(status=lambda: (False, {})),
            _open_organized_settings=lambda tab=None: opened_tabs.append(tab),
        )
        pop = hud_shortcuts_popup.build_shortcuts_popup(ctrl)
        pop.btn_mouse.click()
        pop.btn_hotkeys.click()
        pop.btn_buttons.click()
        self.assertEqual(opened_tabs, ['Мышь', 'Хоткеи', 'Кнопки'])
        pop.deleteLater()

        w = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
        QWidget.__init__(w)
        w.cfg = {'right_click_action': 'menu', 'taskbar_widget_side': 'off', 'btn_visible_source': True, 'show_cover_art': False, 'btn_visible_cover': True, 'btn_visible_help': True}
        w.pinned = True; w.lock_size = False
        w.current_theme = dict(hud_theme.THEMES['tokyo_night'])
        w.ui = lambda s: s; w._set_ui_tooltip = lambda _w, _t: None
        for nm in ('_on_prev_clicked', '_toggle_play_pause', '_on_next_clicked', '_toggle_pin', '_on_close_clicked', '_toggle_cube_mode', '_toggle_audio_mixer', '_toggle_star', '_cycle_repeat', '_cycle_ab_loop', '_clear_ab_loop', '_toggle_lyrics', '_open_speed_popup', '_toggle_mute', '_begin_seek_drag', '_on_strip_seek_released', '_begin_volume_drag', '_on_vol_released', '_cycle_active_source', '_show_sessions_menu', '_show_target_menu', '_toggle_show_cover', '_update_pin_style', '_open_support_dialog'):
            setattr(w, nm, Mock())
        w._format_seek_hover_time = lambda _v: '0:00'
        w._taskbar_widget_active = lambda: False
        w.get_effective_border_width = lambda _w, _h: 1.0
        w._default_cover_pixmap = nathud.create_default_cover_pixmap(44, 6)
        w.icon_prev = nathud.QIcon(); w.icon_play = nathud.QIcon(); w.icon_next = nathud.QIcon()
        w.icon_mute = nathud.QIcon(); w.icon_unmute = nathud.QIcon()
        w._build_ui()
        w._refresh_card_style = lambda force=False: None
        w._update_strip_responsive_layout(340, 48)
        w._update_responsive_layout(340, 95)
        w._update_card_responsive_layout(240, 440)
        self.assertFalse(w.strip_help_btn.isHidden())
        self.assertFalse(w.wide_help_btn.isHidden())
        self.assertFalse(w.card_help_btn.isHidden())
        w.cfg['btn_visible_help'] = False
        w._update_strip_responsive_layout(340, 48)
        w._update_responsive_layout(340, 95)
        w._update_card_responsive_layout(240, 440)
        self.assertTrue(w.strip_help_btn.isHidden())
        self.assertTrue(w.wide_help_btn.isHidden())
        self.assertTrue(w.card_help_btn.isHidden())
        w.deleteLater()
        app.processEvents()

        # 5. Subprocess lazy-load check: importing nathud must not import hud_shortcuts_popup
        from pathlib import Path
        out = subprocess.check_output(
            [sys.executable, '-c', 'import sys, nathud; print("LOADED=" + str("hud_shortcuts_popup" in sys.modules))'],
            text=True,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        self.assertIn('LOADED=False', out)

    def test_double_click_action_defaults_to_play_pause_and_respects_size_preset(self):
        import config_support
        from qt_compat.QtCore import Qt
        import hud_shortcuts_popup

        self.assertEqual(config_support.normalize_config({}, {})['double_click_action'], 'play_pause')
        self.assertEqual(config_support.normalize_config({'double_click_action': 'bad'}, {})['double_click_action'], 'play_pause')
        for val in ('play_pause', 'mute', 'next', 'prev', 'source', 'off'):
            self.assertEqual(config_support.normalize_config({'double_click_action': val}, {})['double_click_action'], val)

        class _Ev:
            def __init__(self, mods=Qt.KeyboardModifier.NoModifier):
                self._mods = mods
                self.accepted = False
            def modifiers(self): return self._mods
            def accept(self): self.accepted = True

        def _ctrl(act='play_pause', mode='off', taskbar=False, step=0):
            return NS(
                cfg={'double_click_action': act, 'double_click_mode': mode, 'double_click_preset': [340, 95], 'double_click_alternate': [68, 54]},
                lock_size=False,
                _custom_editor_step=step,
                _left_click_armed=True,
                _taskbar_widget_active=lambda: taskbar,
                width=lambda: 340,
                height=lambda: 95,
                _set_preset_size=Mock(),
                _toggle_play_pause=Mock(),
                _toggle_mute=Mock(),
                _on_next_clicked=Mock(),
                _on_prev_clicked=Mock(),
                _cycle_active_source=Mock(),
            )

        # Default double-click triggers play/pause in both normal & taskbar mode
        for tb in (False, True):
            c = _ctrl(act='play_pause', mode='off', taskbar=tb)
            ev = _Ev()
            self.assertTrue(hud_actions.handle_left_double_click(c, ev))
            self.assertTrue(ev.accepted)
            self.assertFalse(c._left_click_armed)
            c._toggle_play_pause.assert_called_once()

        # Configurable actions dispatch properly; 'off' does nothing
        for act, attr in (('mute', '_toggle_mute'), ('next', '_on_next_clicked'), ('prev', '_on_prev_clicked'), ('source', '_cycle_active_source')):
            c = _ctrl(act=act)
            hud_actions.handle_left_double_click(c, _Ev())
            getattr(c, attr).assert_called_once()
        c_off = _ctrl(act='off')
        hud_actions.handle_left_double_click(c_off, _Ev())
        c_off._toggle_play_pause.assert_not_called()

        # Size preset mode takes priority outside taskbar, while taskbar still triggers double_click_action
        c_sz = _ctrl(act='play_pause', mode='toggle', taskbar=False)
        hud_actions.handle_left_double_click(c_sz, _Ev())
        c_sz._set_preset_size.assert_called_once_with(68, 54)
        c_sz._toggle_play_pause.assert_not_called()
        c_tb = _ctrl(act='play_pause', mode='toggle', taskbar=True)
        hud_actions.handle_left_double_click(c_tb, _Ev())
        c_tb._set_preset_size.assert_not_called()
        c_tb._toggle_play_pause.assert_called_once()

        # Custom editor step 2 & modifiers suppress double-click action
        c_ed = _ctrl(act='play_pause', step=2)
        hud_actions.handle_left_double_click(c_ed, _Ev())
        c_ed._toggle_play_pause.assert_not_called()
        c_mod = _ctrl(act='play_pause')
        hud_actions.handle_left_double_click(c_mod, _Ev(Qt.KeyboardModifier.ShiftModifier))
        c_mod._toggle_play_pause.assert_not_called()

        # Cheatsheet shows Pause / Play by default
        sc = hud_shortcuts_popup.collect_active_shortcuts({'double_click_mode': 'off'})
        self.assertEqual(dict(sc['mouse'])['Двойной клик'], 'Пауза / воспроизведение')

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
            'Двойной клик по HUD',
            'Левая кнопка по HUD (короткий клик)',
            'Стандарт (перенос окна)',
            'Меню настроек (стандарт)',
            'Следующий трек (меню: Shift+ПКМ / трей)',
            'Меню и настройки (Shift+ПКМ)',
            'Загрузка трека…',
            'Подсказка клавиш (?)',
            '❓ Подсказка клавиш (?)',
            '❓ Кнопка шпаргалки клавиш (?)',
            'Быстрый список актуальных жестов мыши и хоткеев',
            'Шпаргалка клавиш и мыши (ПКМ: скрыть)',
            'Шпаргалка управления',
            'Настройки кнопок и мыши…',
            'Скрыть кнопку «?»',
            'Управление NatHUD',
            'Мышь над HUD',
            'Глобальные клавиши',
            'Колесо',
            'Shift + Колесо',
            'Ctrl + Колесо',
            'Ctrl + Alt + Колесо',
            'ЛКМ',
            'ПКМ',
            'Shift + ПКМ',
            'СКМ',
            'СКМ (удержать)',
            'Ctrl + ЛКМ / ПКМ',
            'Ctrl + СКМ',
            'Боковые кнопки',
            'Меню настроек',
            'Перенос HUD',
            'Пред. / След. трек',
            'Инвертировать Shift + колесо (перемотка)',
            'сек',
            'Трей',
            'Прозрачность',
            'Сменить источник',
            'Тайминги и всплывающие подсказки',
            'Сообщения и тосты (мс)',
            'Плашка громкости у HUD (мс)',
            'Системный Volume OSD (мс)',
            'Задержка подсказок (мс)',
            'Сворачивание Dynamic Pill (мс)',
            'Сбросить тайминги по умолчанию',
            'Тайминги сброшены',
            'Масштаб текста',
            'Закрепить поверх (не скрывать)',
            'Уменьшить текст (Ctrl+−)',
            'Увеличить текст (Ctrl++)',
            'Меню шпаргалки',
            'Привязать к HUD (сбросить позицию)',
            'Сбросить размер и вид шпаргалки',
            'Сбросить окно шпаргалки',
            'Прозрачность шпаргалки (%)',
            'Масштаб шпаргалки (%)',
            'Окно шпаргалки сброшено',
            'Набор: по умолчанию (стандартные сочетания)',
            'Набор: свои сочетания (отличаются от стандартных)',
            'При включении сразу активируются стандартные сочетания (Ctrl+Shift+Space / стрелки / M / X). Системные медиа-клавиши клавиатуры работают независимо от этой опции.',
            'Вернуть стандартные (1 клик)',
            'Стандартные сочетания восстановлены и применены.',
            'Есть несохранённые изменения — нажмите «Применить».',
        )
        for key in keys:
            for lang in LANGUAGE_CODES:
                val = translate_text(key, lang, I18N)
                self.assertTrue(val and isinstance(val, str), f'Missing {key!r} for {lang}')
                if lang != 'ru' and not (lang == 'uk' and key in ('Колесо', 'Shift + Колесо', 'Ctrl + Колесо', 'Ctrl + Alt + Колесо', 'ЛКМ', 'ПКМ', 'Shift + ПКМ', 'СКМ', 'Ctrl + ЛКМ / ПКМ', 'Ctrl + СКМ', 'Трей', 'Меню шпаргалки', 'Масштаб шпаргалки (%)')):
                    self.assertNotEqual(val, key, f'Untranslated {key!r} for {lang}')

    def test_shortcuts_popup_resizable_draggable_opacity_scale_pin_and_reset(self):
        import subprocess
        import sys
        from pathlib import Path
        from qt_compat.QtCore import QEvent, QPoint, Qt
        from qt_compat.QtWidgets import QApplication
        import config_support
        import hud_shortcuts_popup
        import hud_theme

        # 1. Config normalization defaults & clamping
        sc_defaults = {
            'shortcuts_opacity': 0.96,
            'shortcuts_scale': 100,
            'shortcuts_size': None,
            'shortcuts_pos': None,
            'shortcuts_pinned': False,
        }
        d = config_support.normalize_config({}, sc_defaults)
        self.assertAlmostEqual(d['shortcuts_opacity'], 0.96)
        self.assertEqual(d['shortcuts_scale'], 100)
        self.assertIsNone(d['shortcuts_size'])
        self.assertIsNone(d['shortcuts_pos'])
        self.assertFalse(d['shortcuts_pinned'])

        c = config_support.normalize_config({
            'shortcuts_opacity': 0.05,
            'shortcuts_scale': 260,
            'shortcuts_size': [100, 1200],
            'shortcuts_pos': [999999, 10],
            'shortcuts_pinned': 'yes',
        }, sc_defaults)
        self.assertAlmostEqual(c['shortcuts_opacity'], 0.30)
        self.assertEqual(c['shortcuts_scale'], 150)
        self.assertEqual(c['shortcuts_size'], [320, 900])
        self.assertIsNone(c['shortcuts_pos'])
        self.assertFalse(c['shortcuts_pinned'])

        c2 = config_support.normalize_config({
            'shortcuts_opacity': 1.5,
            'shortcuts_scale': 50,
            'shortcuts_size': [520, 480],
            'shortcuts_pos': [120, 140],
            'shortcuts_pinned': True,
        }, sc_defaults)
        self.assertAlmostEqual(c2['shortcuts_opacity'], 1.0)
        self.assertEqual(c2['shortcuts_scale'], 80)
        self.assertEqual(c2['shortcuts_size'], [520, 480])
        self.assertEqual(c2['shortcuts_pos'], [120, 140])
        self.assertTrue(c2['shortcuts_pinned'])

        # 2. Popup geometry, opacity, scale, pin, resize/drag persistence, and reset
        app = QApplication.instance() or QApplication([])
        persists = []
        cfg = {
            'shortcuts_opacity': 0.96,
            'shortcuts_scale': 100,
            'shortcuts_size': None,
            'shortcuts_pos': None,
            'shortcuts_pinned': False,
            'wheel_opacity_step': 5,
            'wheel_volume': True,
            'shift_wheel_seek': True,
            'ctrl_wheel_opacity': True,
            'ctrl_alt_wheel_source': True,
        }
        ctrl = NS(
            cfg=cfg,
            current_theme=dict(hud_theme.THEMES['tokyo_night']),
            ui=lambda s: s,
            hotkey_listener=NS(status=lambda: (False, {})),
            _open_organized_settings=Mock(),
            _persist_settings=lambda: persists.append(dict(cfg)),
        )
        pop = hud_shortcuts_popup.build_shortcuts_popup(ctrl)
        pop.show_near()
        app.processEvents()

        # Wider, readable, resizable
        self.assertGreaterEqual(pop.width(), 420)
        self.assertEqual(pop.minimumWidth(), 320)
        self.assertGreaterEqual(pop.maximumWidth(), 900)

        # Opacity control + clamp
        self.assertAlmostEqual(pop.apply_opacity(0.65), 0.65, places=2)
        self.assertAlmostEqual(cfg['shortcuts_opacity'], 0.65, places=2)
        self.assertAlmostEqual(pop.apply_opacity(0.10), 0.30, places=2)
        self.assertAlmostEqual(pop.apply_opacity(1.50), 1.00, places=2)
        pop.apply_opacity(0.80)

        # Ctrl+Wheel adjusts opacity
        class _WheelEv:
            def __init__(self, dy, mods):
                self._dy = dy
                self._mods = mods
                self.accepted = False
            def modifiers(self): return self._mods
            def angleDelta(self): return QPoint(0, self._dy)
            def globalPosition(self): return NS(toPoint=lambda: QPoint(100, 100))
            def accept(self): self.accepted = True

        w_ev = _WheelEv(-120, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(pop._handle_wheel_opacity(w_ev))
        self.assertTrue(w_ev.accepted)
        self.assertAlmostEqual(cfg['shortcuts_opacity'], 0.75, places=2)

        # Plain wheel without Ctrl is ignored by opacity handler (so scroll works)
        w_plain = _WheelEv(-120, Qt.KeyboardModifier.NoModifier)
        self.assertFalse(pop._handle_wheel_opacity(w_plain))

        # Scale control + header buttons
        base_title_px = pop._last_title_px
        base_key_min_w = pop._last_key_min_w
        pop.apply_scale(130)
        self.assertEqual(cfg['shortcuts_scale'], 130)
        self.assertGreater(pop._last_title_px, base_title_px)
        self.assertGreater(pop._last_key_min_w, base_key_min_w)
        pop.btn_scale_down.click()
        self.assertEqual(cfg['shortcuts_scale'], 120)
        pop.btn_scale_up.click()
        self.assertEqual(cfg['shortcuts_scale'], 130)

        # Pinning prevents WindowDeactivate hide; _menu_open also prevents hide
        pop.btn_pin.click()
        self.assertTrue(cfg['shortcuts_pinned'])
        pop.changeEvent(QEvent(QEvent.Type.WindowDeactivate))
        self.assertTrue(pop.isVisible())
        pop.btn_pin.click()
        self.assertFalse(cfg['shortcuts_pinned'])
        pop._menu_open = True
        pop.changeEvent(QEvent(QEvent.Type.WindowDeactivate))
        self.assertTrue(pop.isVisible())
        pop._menu_open = False
        pop.changeEvent(QEvent(QEvent.Type.WindowDeactivate))
        self.assertFalse(pop.isVisible())

        # Resize persists shortcuts_size; drag persists shortcuts_pos; show_near restores both
        pop.show_near()
        pop.resize(540, 420)
        app.processEvents()
        self.assertEqual(cfg['shortcuts_size'], [540, 420])

        class _MouseEv:
            def __init__(self, x, y, btn=Qt.MouseButton.LeftButton, btns=Qt.MouseButton.LeftButton):
                self._pt = QPoint(x, y)
                self._btn = btn
                self._btns = btns
                self.accepted = False
            def button(self): return self._btn
            def buttons(self): return self._btns
            def globalPosition(self): return NS(toPoint=lambda: self._pt)
            def accept(self): self.accepted = True

        ox, oy = pop.x(), pop.y()
        self.assertTrue(pop._begin_drag(_MouseEv(ox + 100, oy + 40), QPoint(100, 40)))
        self.assertTrue(pop._update_drag(_MouseEv(ox + 140, oy + 70)))
        self.assertTrue(pop._end_drag(_MouseEv(ox + 140, oy + 70, btns=Qt.MouseButton.NoButton)))
        self.assertIsInstance(cfg['shortcuts_pos'], list)
        saved_pos = list(cfg['shortcuts_pos'])

        pop.hide()
        pop.show_near()
        app.processEvents()
        self.assertEqual([pop.width(), pop.height()], [540, 420])
        self.assertEqual([pop.x(), pop.y()], saved_pos)

        # reset_position clears only pos
        pop.reset_position()
        self.assertIsNone(cfg['shortcuts_pos'])
        self.assertEqual(cfg['shortcuts_size'], [540, 420])

        # reset_window restores all 5 keys
        pop.reset_window()
        self.assertIsNone(cfg['shortcuts_pos'])
        self.assertIsNone(cfg['shortcuts_size'])
        self.assertAlmostEqual(cfg['shortcuts_opacity'], 0.96, places=2)
        self.assertEqual(cfg['shortcuts_scale'], 100)
        self.assertFalse(cfg['shortcuts_pinned'])
        self.assertGreater(len(persists), 0)

        pop.deleteLater()
        app.processEvents()

        # 3. Subprocess lazy-load invariant
        out = subprocess.check_output(
            [sys.executable, '-c', 'import sys, nathud; print("LOADED=" + str("hud_shortcuts_popup" in sys.modules))'],
            text=True,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        self.assertIn('LOADED=False', out)

    def test_hotkeys_tab_explicit_default_indicator_and_one_click_reset(self):
        from unittest.mock import patch
        from qt_compat.QtWidgets import QApplication, QDialog, QLabel, QLineEdit, QPushButton
        from hotkey_support import DEFAULT_BINDINGS
        import hud_settings
        import hud_theme
        import nathud

        app = QApplication.instance() or QApplication([])

        def _make_win(enabled, bindings):
            w = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
            nathud.QWidget.__init__(w)
            w.cfg = {
                'language': 'ru',
                'enable_global_hotkeys': enabled,
                'global_hotkey_bindings': dict(bindings),
                'settings_show_all_tabs': False,
                'window_layer_mode': 'normal',
                'taskbar_widget_side': 'off',
            }
            w.current_lang = 'ru'
            w.window_layer_mode = 'normal'
            w.current_theme = dict(hud_theme.THEMES['tokyo_night'])
            w.ui = lambda s: s
            w._set_ui_tooltip = lambda _w, _t: None
            w._persist_settings = Mock()
            w._refresh_card_style = Mock()
            w._invalidate_local_commands = Mock()
            w._build_full_settings_menu = lambda: nathud.QMenu()
            w._localize_menu = lambda _m: None
            w._show_toast = Mock()
            w._taskbar_widget_active = lambda: False
            w._toggle_global_hotkeys = lambda: w.cfg.__setitem__('enable_global_hotkeys', not w.cfg.get('enable_global_hotkeys', False))
            w.hotkey_listener = NS(status=lambda: (bool(w.cfg['enable_global_hotkeys']), {}), configure=Mock(), start=Mock(), stop=Mock())
            w._shortcuts_popup = NS(isVisible=lambda: True, refresh=Mock())
            return w

        # Case 1: OFF + default bindings shows explicit default preset badge & OFF explanation
        w_off = _make_win(False, DEFAULT_BINDINGS)
        captured = {}
        def _fake_exec_off(dlg):
            captured['badge'] = dlg.findChild(QLabel, 'hotkeyPresetBadge').text()
            captured['off_note_hidden'] = dlg.findChild(QLabel, 'hotkeyOffNote').isHidden()
            captured['reset_enabled'] = dlg.findChild(QPushButton, 'resetGlobalHotkeys').isEnabled()
            return 0
        with patch.object(QDialog, 'exec', _fake_exec_off):
            hud_settings.HudSettings._open_organized_settings(w_off, initial_tab='Хоткеи')
        self.assertEqual(captured['badge'], 'Набор: по умолчанию (стандартные сочетания)')
        self.assertFalse(captured['off_note_hidden'])
        self.assertFalse(captured['reset_enabled'])
        w_off.deleteLater()

        # Case 2: ON + custom binding shows custom preset badge and 1-click reset restores & applies defaults immediately
        custom = dict(DEFAULT_BINDINGS)
        custom['play_pause'] = 'Ctrl+Alt+P'
        w_on = _make_win(True, custom)
        res = {}
        def _fake_exec_on(dlg):
            badge = dlg.findChild(QLabel, 'hotkeyPresetBadge')
            reset_btn = dlg.findChild(QPushButton, 'resetGlobalHotkeys')
            pp_edit = dlg.findChild(QLineEdit, 'hotkey_play_pause')
            res['before_badge'] = badge.text()
            res['before_reset_enabled'] = reset_btn.isEnabled()
            res['off_note_hidden'] = dlg.findChild(QLabel, 'hotkeyOffNote').isHidden()
            reset_btn.click()
            res['after_badge'] = badge.text()
            res['after_edit'] = pp_edit.text()
            res['after_reset_enabled'] = reset_btn.isEnabled()
            return 0
        with patch.object(QDialog, 'exec', _fake_exec_on):
            hud_settings.HudSettings._open_organized_settings(w_on, initial_tab='Хоткеи')
        self.assertEqual(res['before_badge'], 'Набор: свои сочетания (отличаются от стандартных)')
        self.assertTrue(res['before_reset_enabled'])
        self.assertTrue(res['off_note_hidden'])
        self.assertEqual(res['after_badge'], 'Набор: по умолчанию (стандартные сочетания)')
        self.assertEqual(res['after_edit'], 'Ctrl+Shift+Space')
        self.assertFalse(res['after_reset_enabled'])
        self.assertEqual(w_on.cfg['global_hotkey_bindings'], DEFAULT_BINDINGS)
        w_on.hotkey_listener.configure.assert_called_once_with(DEFAULT_BINDINGS)
        w_on._persist_settings.assert_called()
        w_on._shortcuts_popup.refresh.assert_called()
        w_on.deleteLater()
        app.processEvents()

    def test_fast_button_double_click_not_swallowed_and_shortcuts_polish(self):
        from qt_compat.QtCore import QEvent, QPoint, QPointF, Qt
        from qt_compat.QtGui import QMouseEvent
        from qt_compat.QtWidgets import QApplication, QLabel, QPushButton, QWidget
        import config_support
        import hud_shortcuts_popup
        import hud_theme
        import nathud

        app = QApplication.instance() or QApplication([])

        # 1. Fast double-click on QPushButton fires clicked without triggering window dblclick;
        #    cover_lbl swallows dblclick; title/empty label triggers window dblclick.
        hw = nathud.NatHUDWindow.__new__(nathud.NatHUDWindow)
        QWidget.__init__(hw)
        hw.resize(240, 80)
        hw._custom_editor_step = 0
        hw.cover_lbl = QLabel('Cover', hw)
        hw.card_cover_lbl = QLabel('CardCover', hw)
        hw.title_lbl = QLabel('Title', hw)
        btn = QPushButton('Next', hw)
        btn.resize(48, 28)
        for child in (hw.cover_lbl, hw.card_cover_lbl, hw.title_lbl, btn):
            child.installEventFilter(hw)
        btn_clicks = []
        win_dbl = []
        btn.clicked.connect(lambda: btn_clicks.append(1))
        hw.mouseDoubleClickEvent = lambda e: (win_dbl.append(1), e.accept())

        pt = QPointF(10, 10)
        for target in (btn, hw.cover_lbl, hw.card_cover_lbl, hw.title_lbl):
            ev1 = QMouseEvent(QEvent.Type.MouseButtonDblClick, pt, pt, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            ev2 = QMouseEvent(QEvent.Type.MouseButtonRelease, pt, pt, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(target, ev1)
            QApplication.sendEvent(target, ev2)
        self.assertEqual(len(btn_clicks), 1)
        self.assertEqual(len(win_dbl), 1)
        hw.deleteLater()

        # 2. Clean 2-decimal rounding for shortcuts_opacity (no float drift like 0.8099999999999998)
        sc_norm = config_support.normalize_config({'shortcuts_opacity': 0.8099999999999998}, {'shortcuts_opacity': 0.96})
        self.assertEqual(sc_norm['shortcuts_opacity'], 0.81)

        cfg = {
            'shortcuts_opacity': 0.96,
            'shortcuts_scale': 100,
            'shortcuts_size': None,
            'shortcuts_pos': None,
            'shortcuts_pinned': False,
            'wheel_opacity_step': 5,
            'wheel_volume': True,
            'shift_wheel_seek': True,
        }
        ctrl = NS(cfg=cfg, current_theme=dict(hud_theme.THEMES['tokyo_night']), ui=lambda s: s, hotkey_listener=NS(status=lambda: (False, {})))
        pop = hud_shortcuts_popup.build_shortcuts_popup(ctrl)
        pop.show_near()
        app.processEvents()

        # show_near must not persist shortcuts_size on initial show
        self.assertIsNone(cfg['shortcuts_size'])
        base_w = pop.width()

        # Repeated Ctrl+Wheel steps stay cleanly rounded to 2 decimals
        class _WheelEv:
            def __init__(self, dy):
                self._dy = dy
                self.accepted = False
            def modifiers(self): return Qt.KeyboardModifier.ControlModifier
            def angleDelta(self): return QPoint(0, self._dy)
            def globalPosition(self): return NS(toPoint=lambda: QPoint(100, 100))
            def accept(self): self.accepted = True

        for _ in range(3):
            pop._handle_wheel_opacity(_WheelEv(-120))
        self.assertEqual(cfg['shortcuts_opacity'], 0.81)
        self.assertEqual(str(cfg['shortcuts_opacity']), '0.81')

        # apply_scale auto-widens when shortcuts_size is None without saving shortcuts_size
        pop.apply_scale(130, show_tip=True)
        app.processEvents()
        self.assertGreater(pop.width(), base_w)
        self.assertIsNone(cfg['shortcuts_size'])

        pop.deleteLater()
        app.processEvents()


if __name__ == '__main__':
    unittest.main()
