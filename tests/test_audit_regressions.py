"""Regression tests for NatHUD full UI/UX, layout, fullscreen, and taskbar audit."""
import ast
from pathlib import Path
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent


class AuditRegressions(unittest.TestCase):
    def test_hud_state_view_has_no_capability_rate_or_glyph_play_check(self):
        src = (ROOT / 'hud_state_view.py').read_text(encoding='utf-8')
        self.assertNotIn('Capability.RATE', src)
        self.assertNotIn("self.play_btn.text() == '⏸'", src)
        self.assertEqual(sum(1 for l in src.splitlines() if 'import' in l and 'matches_app' in l), 1)

    def test_border_width_and_feedback_handle_custom_layout_index_4(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        tree = ast.parse(src)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in ('get_effective_border_width', '_render_feedback')]
        tooltip = Mock()
        ns = {
            'layout_mode': lambda w, h: 3 if h < 75 else 0,
            'border_budget': lambda w, h, v: float(v),
            're': __import__('re'),
            'QToolTip': tooltip,
            'QPoint': lambda x, y: (x, y),
            'QRect': lambda: None,
        }
        exec(compile(ast.Module(body=methods, type_ignores=[]), 'audit_methods', 'exec'), ns)
        gui = NS(
            stack=NS(currentIndex=lambda: 4),
            cfg={'border_width_mode': 'auto', 'border_width_strip': 0.5, 'border_color_mode': 'adaptive'},
            width=lambda: 400,
            height=lambda: 48,
            _temp_status='Test toast',
            ui=lambda s: s,
            cube_meta_lbl=NS(isVisible=lambda: False),
            mapToGlobal=lambda p: p,
            _status_timer=NS(remainingTime=lambda: 1000),
            _feedback_tooltip_key=None,
        )
        self.assertEqual(ns['get_effective_border_width'](gui), 0.5)
        ns['_render_feedback'](gui)
        tooltip.showText.assert_called_once()

    def test_custom_layout_seek_converts_permille_to_seconds(self):
        from hud_custom_layout import CustomHudPage
        fake_ctrl = NS(_finish_seek_drag=Mock(), _seeking=True, _seek_scope=('x',))
        fake_page = NS(controller=fake_ctrl, _last_state={'dur': 200.0})
        slider = NS(value=lambda: 250)
        CustomHudPage._on_seek_released(fake_page, slider)
        fake_ctrl._finish_seek_drag.assert_called_once()
        arg = fake_ctrl._finish_seek_drag.call_args[0][0]
        self.assertAlmostEqual(arg.value(), 50.0)
        # Missing duration cancels seeking cleanly
        fake_page._last_state = {'dur': 0}
        fake_ctrl._finish_seek_drag.reset_mock()
        CustomHudPage._on_seek_released(fake_page, slider)
        fake_ctrl._finish_seek_drag.assert_not_called()
        self.assertFalse(fake_ctrl._seeking)
        self.assertIsNone(fake_ctrl._seek_scope)

    def test_fullscreen_respects_explicit_hidden_and_restores_on_keep(self):
        import fullscreen_mode
        ctrl = NS(
            _fs_applied='hide',
            _fs_was_visible=True,
            _explicit_hidden=True,
            _manual_hidden=False,
            cfg={'fullscreen_behavior': 'keep'},
            winId=lambda: 0,
            show=Mock(),
            hide=Mock(),
            isVisible=lambda: False,
        )
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')):
            fullscreen_mode.apply_fullscreen_tick(ctrl)
        self.assertEqual(ctrl._fs_applied, 'normal')
        ctrl.show.assert_not_called()
        # Visible before fullscreen and not explicitly hidden -> restores
        ctrl._fs_applied = 'hide'
        ctrl._fs_was_visible = True
        ctrl._explicit_hidden = False
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')):
            fullscreen_mode.apply_fullscreen_tick(ctrl)
        ctrl.show.assert_called_once()

    def test_remote_bot_tick_calls_fullscreen_when_applied_not_normal(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        self.assertIn("getattr(self,'_fs_applied','normal')!='normal'", src)

    def test_update_layer_actions_skips_submenu_and_handles_widget_mode(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        tree = ast.parse(src)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_update_layer_actions')
        ns = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'layer_act', 'exec'), ns)
        sub_act = NS(menu=lambda: object(), data=lambda: None, setChecked=Mock())
        ov_act = NS(menu=lambda: None, data=lambda: None, setChecked=Mock())
        top_act = NS(menu=lambda: None, data=lambda: 'top', setChecked=Mock())
        gui = NS(
            pinned=True,
            window_layer_mode='top',
            _taskbar_overlay_active=lambda: True,
            _taskbar_widget_active=lambda: True,
            _tray_layer_actions=[sub_act, ov_act, top_act],
        )
        ns['_update_layer_actions'](gui)
        sub_act.setChecked.assert_not_called()
        ov_act.setChecked.assert_called_once_with(False)
        top_act.setChecked.assert_called_once_with(True)

    def test_all_builtin_sizes_zero_overlap_and_all_buttons_localized_tooltips(self):
        import importlib.util, os, tempfile
        from qt_compat.QtCore import QRect
        from qt_compat.QtWidgets import QApplication, QPushButton, QLabel, QSlider, QWidget

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        old_env = os.environ.get('NATHUD_CONFIG_DIR')
        old_ni = os.environ.get('NATHUD_NONINTERACTIVE')
        os.environ['NATHUD_NONINTERACTIVE'] = '1'
        tmp = tempfile.mkdtemp(prefix='nathud_reg_sizes_')
        os.environ['NATHUD_CONFIG_DIR'] = tmp
        try:
            spec = importlib.util.spec_from_file_location('nathud_reg_mod', ROOT / 'nathud.pyw')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            app = QApplication.instance() or QApplication([])
            w = mod.NatHUDWindow()
            try:
                w.cfg['taskbar_widget_side'] = 'off'
                w.cfg['taskbar_overlay'] = False
                w.cfg['network_media_enabled'] = True
                w._cap_vis = (True, True, True, True, True, True)
                w.show()
                app.processEvents()

                sizes = (
                    (42, 40), (64, 30), (86, 86), (160, 75), (200, 36), (260, 38),
                    (340, 95), (420, 48), (838, 48), (1077, 48), (180, 240), (210, 350), (240, 440),
                )
                for sw, sh in sizes:
                    w.cfg['custom_layout_enabled'] = False
                    w.resize(sw, sh)
                    w._apply_window_geometry()
                    app.processEvents()
                    page = w.stack.currentWidget()
                    pr = page.rect()
                    leaves = []
                    for child in page.findChildren(QWidget):
                        if isinstance(child, (QPushButton, QLabel, QSlider)) and child.isVisible():
                            r = QRect(child.mapTo(page, child.rect().topLeft()), child.size())
                            self.assertGreater(r.width(), 0, f'{sw}x{sh} zero width {child}')
                            self.assertGreater(r.height(), 0, f'{sw}x{sh} zero height {child}')
                            self.assertGreaterEqual(r.left(), -1, f'{sw}x{sh} clip left {child}')
                            self.assertGreaterEqual(r.top(), -1, f'{sw}x{sh} clip top {child}')
                            self.assertLessEqual(r.right(), pr.right() + 1, f'{sw}x{sh} clip right {child}')
                            self.assertLessEqual(r.bottom(), pr.bottom() + 1, f'{sw}x{sh} clip bottom {child}')
                            leaves.append((r, child))
                    for i in range(len(leaves)):
                        for j in range(i + 1, len(leaves)):
                            r1, o1 = leaves[i]
                            r2, o2 = leaves[j]
                            if o1.isAncestorOf(o2) or o2.isAncestorOf(o1):
                                continue
                            inter = r1.intersected(r2)
                            self.assertFalse(
                                inter.width() > 1 and inter.height() > 1,
                                f'{sw}x{sh} overlap {o1.objectName()} vs {o2.objectName()} inter={inter.getRect()}',
                            )

                for pi in range(4):
                    p = w.stack.widget(pi)
                    for b in p.findChildren(QPushButton):
                        src = b.property('_nathud_tooltip_source')
                        self.assertTrue(isinstance(src, str) and src.strip(), f'page={pi} btn={b.objectName() or b.text()!r} missing _nathud_tooltip_source')
                        self.assertTrue(b.toolTip().strip(), f'page={pi} btn={b.objectName() or b.text()!r} empty toolTip')
            finally:
                w._shutdown_started = True
                if hasattr(w, 'timer'): w.timer.stop()
                if hasattr(w, 'smtc'): w.smtc.stop()
                if hasattr(w, 'hotkey_listener'): w.hotkey_listener.stop()
                w.close()
        finally:
            if old_env is None: os.environ.pop('NATHUD_CONFIG_DIR', None)
            else: os.environ['NATHUD_CONFIG_DIR'] = old_env
            if old_ni is None: os.environ.pop('NATHUD_NONINTERACTIVE', None)
            else: os.environ['NATHUD_NONINTERACTIVE'] = old_ni

    def test_custom_layout_nominal_sizes_zero_overlap(self):
        import os
        from qt_compat.QtCore import QRect
        from qt_compat.QtWidgets import QApplication, QStackedLayout, QWidget
        from custom_layout_model import default_layout_for_size
        from hud_custom_layout import CustomHudPage

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        noop = lambda *a, **k: None

        class StubCtrl(QWidget):
            def __init__(self):
                super().__init__()
                self.current_lang = 'ru'
                self.current_theme = {}
                self.pinned = True
                self.cfg = {'custom_layout_enabled': True, 'custom_layout_active': 'default', 'custom_layouts': {}}
                self.stack = QStackedLayout(self)
                for _ in range(4):
                    self.stack.addWidget(QWidget())
            def _refresh_card_style(self, *a, **k): pass
            _on_prev_clicked = _toggle_play_pause = _on_next_clicked = staticmethod(noop)
            _begin_seek_drag = _finish_seek_drag = staticmethod(noop)
            _begin_volume_drag = _on_vol_released = staticmethod(noop)
            _toggle_mute = _toggle_star = _cycle_repeat = _open_speed_popup = staticmethod(noop)
            _toggle_lyrics = _cycle_active_source = _show_target_menu = staticmethod(noop)
            _toggle_pin = _on_close_clicked = staticmethod(noop)

        ctrl = StubCtrl()
        page = CustomHudPage(ctrl)
        ctrl.stack.addWidget(page)
        ctrl.stack.setCurrentIndex(4)
        ctrl.show()
        for tpl, bw, bh in (('strip', 420, 48), ('wide', 380, 92), ('card', 240, 340)):
            page.set_layout_data(default_layout_for_size(bw, bh, tpl))
            ctrl.resize(bw, bh)
            page.set_canvas_size(bw, bh)
            app.processEvents()
            pr = page.rect()
            items = [(QRect(wd.mapTo(page, wd.rect().topLeft()), wd.size()), bid) for bid, wd in page.blocks_widgets.items() if wd.isVisible()]
            for r, bid in items:
                self.assertGreaterEqual(r.left(), -1, f'{tpl} {bid} clip left')
                self.assertGreaterEqual(r.top(), -1, f'{tpl} {bid} clip top')
                self.assertLessEqual(r.right(), pr.right() + 1, f'{tpl} {bid} clip right {r.getRect()} vs {pr.getRect()}')
                self.assertLessEqual(r.bottom(), pr.bottom() + 1, f'{tpl} {bid} clip bottom {r.getRect()} vs {pr.getRect()}')
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    r1, b1 = items[i]
                    r2, b2 = items[j]
                    inter = r1.intersected(r2)
                    self.assertFalse(
                        inter.width() > 1 and inter.height() > 1,
                        f'{tpl} {bw}x{bh} overlap {b1}({r1.getRect()}) vs {b2}({r2.getRect()}) inter={inter.getRect()}',
                    )
        ctrl.close()

    def test_settings_smart_enable_sync_and_no_legacy_duplicates(self):
        import importlib.util, os, tempfile
        from qt_compat.QtWidgets import QApplication, QDialog, QTabWidget, QFormLayout, QCheckBox, QComboBox, QSpinBox, QDoubleSpinBox, QToolButton

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        old_env = os.environ.get('NATHUD_CONFIG_DIR')
        old_ni = os.environ.get('NATHUD_NONINTERACTIVE')
        os.environ['NATHUD_NONINTERACTIVE'] = '1'
        tmp = tempfile.mkdtemp(prefix='nathud_reg_settings_')
        os.environ['NATHUD_CONFIG_DIR'] = tmp
        orig_exec = QDialog.exec
        try:
            spec = importlib.util.spec_from_file_location('nathud_reg_set', ROOT / 'nathud.pyw')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            app = QApplication.instance() or QApplication([])
            w = mod.NatHUDWindow()
            try:
                w.cfg['snap_to_edges'] = False
                w.cfg['double_click_mode'] = 'off'
                w.cfg['border_color_mode'] = 'none'
                w.cfg['border_radius_mode'] = 'auto'
                w.cfg['border_width_mode'] = 'fixed'
                captured = {}

                def fake_exec(dlg):
                    tw = dlg.findChild(QTabWidget)
                    for i in range(tw.count()):
                        fl = tw.widget(i).findChild(QFormLayout)
                        rows = {}
                        btns = []
                        if fl:
                            for r in range(fl.rowCount()):
                                lbl_it = fl.itemAt(r, QFormLayout.ItemRole.LabelRole)
                                fld_it = fl.itemAt(r, QFormLayout.ItemRole.FieldRole)
                                spn_it = fl.itemAt(r, QFormLayout.ItemRole.SpanningRole)
                                if lbl_it and fld_it and lbl_it.widget() and fld_it.widget():
                                    lbl_txt = getattr(lbl_it.widget(), 'text', lambda: '')()
                                    rows[lbl_txt] = fld_it.widget()
                                if spn_it and isinstance(spn_it.widget(), QToolButton):
                                    btns.append(spn_it.widget().text())
                        captured[tw.tabText(i)] = (rows, btns)
                    return 0

                QDialog.exec = fake_exec
                w._open_organized_settings()
                QDialog.exec = orig_exec

                # Snap spinbox disabled when snap_to_edges is False
                sz_rows, _ = captured['Размеры']
                self.assertFalse(sz_rows['Сила магнита (px)'].isEnabled())
                sz_rows['Магнит к краям (без скрытия)'].setChecked(True)
                self.assertTrue(sz_rows['Сила магнита (px)'].isEnabled())

                # Double-click presets disabled when mode is off
                self.assertFalse(sz_rows['Размер A'].isEnabled())
                self.assertFalse(sz_rows['Размер B'].isEnabled())
                dbl_cb = sz_rows['Двойной клик']
                dbl_cb.setCurrentIndex(dbl_cb.findData('toggle'))
                self.assertTrue(sz_rows['Размер A'].isEnabled())
                self.assertTrue(sz_rows['Размер B'].isEnabled())

                # Border controls disabled when border_color_mode == 'none'
                ap_rows, ap_btns = captured['Оформление']
                self.assertFalse(ap_rows['Непрозрачность рамки, %'].isEnabled())
                self.assertFalse(ap_rows['Толщина'].isEnabled())
                self.assertFalse(ap_rows['Скругление — фиксированное'].isEnabled())
                self.assertTrue(ap_rows['Скругление — большое'].isEnabled())
                # No duplicate legacy buttons in Appearance or Mouse
                self.assertFalse(any('Рамка и скругление' in b for b in ap_btns), ap_btns)
                _, m_btns = captured['Мышь']
                self.assertFalse(any('Управление мышью' in b for b in m_btns), m_btns)

                # Tray mode action dynamically updates label
                menu = w._build_tray_menu()
                w._is_cube = True
                menu.aboutToShow.emit()
                self.assertIn('Обычный режим', w.tray_mode_act.text())
                w._is_cube = False
                menu.aboutToShow.emit()
                self.assertIn('Режим кубика', w.tray_mode_act.text())

                # SpeedPopup resets on theme & language switch; LyricsWindow title updates
                w._speed_popup = NS(close=Mock(), deleteLater=Mock())
                w.apply_theme('nord')
                self.assertIsNone(w._speed_popup)

                w._speed_popup = NS(close=Mock(), deleteLater=Mock())
                w._set_language('en')
                self.assertIsNone(w._speed_popup)
                self.assertIn('Lyrics', w.lyrics_win.windowTitle())
            finally:
                QDialog.exec = orig_exec
                w._shutdown_started = True
                if hasattr(w, 'timer'): w.timer.stop()
                if hasattr(w, 'smtc'): w.smtc.stop()
                if hasattr(w, 'hotkey_listener'): w.hotkey_listener.stop()
                w.close()
        finally:
            QDialog.exec = orig_exec
            if old_env is None: os.environ.pop('NATHUD_CONFIG_DIR', None)
            else: os.environ['NATHUD_CONFIG_DIR'] = old_env
            if old_ni is None: os.environ.pop('NATHUD_NONINTERACTIVE', None)
            else: os.environ['NATHUD_NONINTERACTIVE'] = old_ni

    def test_custom_wizard_inspector_undo_and_preset_sync(self):
        import os
        from qt_compat.QtWidgets import QApplication, QComboBox, QSpinBox
        from custom_layout_model import default_layout_for_size
        from hud_custom_layout import CustomLayoutWizard

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        lay_a = default_layout_for_size(380, 92, 'wide')
        lay_a['grid_step'] = 4
        lay_a['unsupported_policy'] = 'dim'
        lay_b = default_layout_for_size(420, 48, 'strip')
        lay_b['grid_step'] = 8
        lay_b['unsupported_policy'] = 'hide'

        blk = dict(lay_a['blocks'][0])
        wiz = CustomLayoutWizard.__new__(CustomLayoutWizard)
        wiz._syncing_inspector = False
        wiz._undo_stack = []
        wiz._working_name = 'a'
        wiz._working_layout = lay_a
        wiz._orig_layouts = {'a': lay_a, 'b': lay_b}
        wiz.controller = NS(custom_page=NS(canvas_size=lambda: (420, 92), set_layout_data=Mock(), _editor_overlay=None))
        wiz._selected_block = lambda: blk
        wiz.sp_x = QSpinBox(); wiz.sp_x.setRange(0, 2400); wiz.sp_x.setValue(20)
        wiz.sp_y = QSpinBox(); wiz.sp_y.setRange(0, 1200); wiz.sp_y.setValue(16)
        wiz.sp_w = QSpinBox(); wiz.sp_w.setRange(10, 2400); wiz.sp_w.setValue(50)
        wiz.sp_h = QSpinBox(); wiz.sp_h.setRange(10, 1200); wiz.sp_h.setValue(50)
        wiz.sp_font = QSpinBox(); wiz.sp_font.setRange(0, 36); wiz.sp_font.setValue(10)
        wiz._on_inspector_changed()
        self.assertEqual(len(wiz._undo_stack), 1)

        wiz.preset_combo = QComboBox()
        wiz.preset_combo.addItem('a', 'a')
        wiz.preset_combo.addItem('b', 'b')
        wiz.preset_combo.setCurrentIndex(1)
        wiz.grid_combo = QComboBox()
        for v in (4, 8, 0): wiz.grid_combo.addItem(str(v), v)
        wiz.policy_combo = QComboBox()
        for v in ('dim', 'hide'): wiz.policy_combo.addItem(v, v)
        wiz._on_overlay_select = Mock()
        wiz._load_selected_preset()
        self.assertEqual(wiz.grid_combo.currentData(), 8)
        self.assertEqual(wiz.policy_combo.currentData(), 'hide')

    def test_foreground_interaction_ignores_ordinary_app_capture_but_blocks_shell_and_menu(self):
        import ctypes
        from desktop_mode import WindowsDesktop
        class FakeInfo(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('flags', ctypes.c_uint), ('hwndMenuOwner', ctypes.c_void_p), ('hwndCapture', ctypes.c_void_p)]
        state = {'flags': 0, 'menu': None, 'capture': None}
        def fake_get_gui(_tid, ptr):
            obj = ptr._obj
            obj.flags = state['flags']
            obj.hwndMenuOwner = state['menu']
            obj.hwndCapture = state['capture']
            return True
        nd = WindowsDesktop.__new__(WindowsDesktop)
        nd.c = ctypes
        nd._gui_info_type = FakeInfo
        nd.u = NS(GetGUIThreadInfo=fake_get_gui)
        nd._pid = lambda h: 20 if h in (2, 4, 5, 6) else 30
        cls_map = {2: 'NotifyIconOverflowWindow', 4: 'Shell_TrayWnd', 5: 'CabinetWClass', 6: 'Progman'}
        nd._class = lambda h: cls_map.get(h, '')
        # Ordinary app with mouse capture or move/size flag must NOT block
        state.update(flags=0x02, menu=None, capture=999)
        self.assertFalse(nd._foreground_interaction_active(foreground=3, shell_pid=20))
        # Ordinary app with active popup/system menu MUST block
        state.update(flags=0x04, menu=None, capture=None)
        self.assertTrue(nd._foreground_interaction_active(foreground=3, shell_pid=20))
        state.update(flags=0, menu=888, capture=None)
        self.assertTrue(nd._foreground_interaction_active(foreground=3, shell_pid=20))
        # Allowed shell surfaces (taskbar, Explorer, Desktop) ignore capture/movesize, block real menus
        state.update(flags=0x02, menu=None, capture=999)
        for hwnd in (4, 5, 6):
            self.assertFalse(nd._foreground_interaction_active(foreground=hwnd, shell_pid=20))
        state.update(flags=0x04, menu=None, capture=None)
        self.assertTrue(nd._foreground_interaction_active(foreground=4, shell_pid=20))
        state.update(flags=0, menu=888, capture=None)
        self.assertTrue(nd._foreground_interaction_active(foreground=4, shell_pid=20))
        # Unknown shell popup foreground with capture or move/size MUST block
        state.update(flags=0, menu=None, capture=999)
        self.assertTrue(nd._foreground_interaction_active(foreground=2, shell_pid=20))

    def test_taskbar_widget_keeps_slot_on_width_change_and_supports_manual_non_uia_mode(self):
        from taskbar_widget import Bar, SlotPolicy
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        tree = ast.parse(src)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_taskbar_widget_tick')
        bar = Bar(11, 22, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        mon = NS(name=lambda: bar.device, geometry=lambda: bar.monitor, devicePixelRatio=lambda: 1.0)
        clock = [20.0]
        state = {'geom': (0, 1392, 420, 48), 'slot': (0, 1392, 600, 48)}
        ns = {
            'time': NS(monotonic=lambda: clock[0]),
            'QApplication': NS(screens=lambda: [mon]),
            'select_bar': lambda bars, n, r, d: bar,
            'logical_slot': lambda b, occ, sr, d, s, w: state['slot'],
            'read_occupancy': Mock(),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'tick_stability', 'exec'), ns)
        native = NS(taskbars=lambda: [bar], taskbar_repair_allowed=lambda h: True, yield_topmost=Mock(), keep_above_taskbar=Mock())
        tb = NS(active_backend='owned', apply_slot=Mock(return_value=True), detach=Mock(), suspend=Mock())
        obj = NS(
            cfg={'taskbar_widget_monitor': bar.device, 'taskbar_widget_side': 'left', 'taskbar_widget_width': 420, 'taskbar_widget_backend': 'owned', 'taskbar_widget_auto_uia': True},
            _desktop_native=native, _taskbar_backend=tb,
            _widget_job=NS(take=lambda: ((1, bar, bar.monitor, 1.0, 'left', 420), (19.9, ((1100, 1392, 400, 48),))), submit=Mock(return_value=True)),
            _widget_policy=SlotPolicy(), _widget_epoch=1, _widget_next_scan=0., _widget_suspended=False, _widget_in_slot=True,
            _widget_last_slot=((bar, bar.monitor, 1.0, 'left', 420), (0, 1392, 420, 48)), _widget_grace_until=0.,
            _rect_tuple=lambda g: tuple(g), geometry=lambda: state['geom'],
            setGeometry=Mock(side_effect=lambda *g: state.__setitem__('geom', g)), _widget_restore_fallback=Mock(),
        )
        # 1. Substantial new candidate (600px vs 420px) stays in slot awaiting confirmation without fallback jump
        ns['_taskbar_widget_tick'](obj, 123)
        obj._widget_restore_fallback.assert_not_called()
        self.assertIsNotNone(obj._widget_last_slot)
        # 2. Manual non-UIA mode places directly without calling read_occupancy/submit
        obj.cfg['taskbar_widget_auto_uia'] = False
        obj.cfg['taskbar_widget_width'] = 500
        obj._widget_job.submit.reset_mock()
        ns['_taskbar_widget_tick'](obj, 123)
        obj._widget_job.submit.assert_not_called()
        tb.apply_slot.assert_called()
        self.assertEqual(tb.apply_slot.call_args.args[4], (0, 1392, 500, 48))

    def test_strip_hides_close_and_pin_buttons_in_taskbar_widget_mode(self):
        import os
        from qt_compat.QtWidgets import QApplication
        from hud_layouts import HudLayouts
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        src = (ROOT / 'hud_layouts.py').read_text(encoding='utf-8')
        self.assertIn('self.strip_pin_btn.setVisible(budget.show_utilities and not in_tb_widget)', src)
        self.assertIn('self.strip_cls_btn.setVisible(budget.show_utilities and not in_tb_widget)', src)

    def test_single_instance_wake_server_roundtrip_and_token_rejection(self):
        import socket, tempfile
        from recovery_persistence import SingleInstanceWakeServer, try_wake_running_instance, wake_file_path
        woken = []
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / 'config.json'
            srv = SingleInstanceWakeServer(cfg_path, lambda: woken.append(1))
            try:
                # Wrong token rejected
                with socket.create_connection(('127.0.0.1', srv.port), timeout=0.5) as s:
                    s.sendall(b'WAKE badtoken\n')
                self.assertEqual(woken, [])
                # Valid wake succeeds
                self.assertTrue(try_wake_running_instance(cfg_path, timeout=0.5))
                self.assertEqual(woken, [1])
            finally:
                srv.close()
            self.assertFalse(Path(wake_file_path(cfg_path)).exists())
            self.assertFalse(try_wake_running_instance(cfg_path, timeout=0.2))

    def test_hit_resize_margin_layout_mode_name_and_toggle_hud_hotkey(self):
        from hud_geometry import hit_resize_margin, layout_mode_name
        from hotkey_support import DEFAULT_BINDINGS, LABELS, ACTIONS
        self.assertEqual(hit_resize_margin(200, 48), (5, 8))
        self.assertEqual(hit_resize_margin(340, 95), (8, 12))
        self.assertEqual(layout_mode_name(340, 95), 'Плеер')
        self.assertEqual(layout_mode_name(86, 86), 'Кубик')
        self.assertEqual(layout_mode_name(240, 440), 'Карточка')
        self.assertEqual(layout_mode_name(420, 48), 'Полоса')
        self.assertIn('toggle_hud', DEFAULT_BINDINGS)
        self.assertEqual(DEFAULT_BINDINGS['toggle_hud'], '')
        self.assertEqual(LABELS['toggle_hud'], 'Показать / скрыть HUD')
        self.assertEqual(ACTIONS['toggle_hud'], 'toggle_hud')
        self.assertLess(len((ROOT / 'nathud.pyw').read_text(encoding='utf-8').splitlines()), 4100)

    def test_clamp_taskbar_sizing_rect_prevents_icon_overlap_and_locks_height(self):
        from taskbar_backends import clamp_taskbar_sizing_rect
        bar = (0, 1392, 2560, 48)
        # Left side: extreme right drag clamped to max_w (800) and locked to bar vertical bounds
        self.assertEqual(clamp_taskbar_sizing_rect((50, 1350, 2200, 1460), 'left', bar, 1055, 200, 800), (0, 1392, 800, 1440))
        # Left side: clamped to free slot width (650 < 800)
        self.assertEqual(clamp_taskbar_sizing_rect((0, 1392, 900, 1440), 'left', bar, 650, 200, 800), (0, 1392, 650, 1440))
        # Left side: min width enforced (200)
        self.assertEqual(clamp_taskbar_sizing_rect((0, 1392, 80, 1440), 'left', bar, 1055, 200, 800), (0, 1392, 200, 1440))
        # Right side: anchors right edge at 2560 and clamps width to min/max
        self.assertEqual(clamp_taskbar_sizing_rect((1000, 1380, 2500, 1450), 'right', bar, 600, 200, 800), (1960, 1392, 2560, 1440))
        self.assertEqual(clamp_taskbar_sizing_rect((2500, 1392, 2560, 1440), 'right', bar, 600, 200, 800), (2360, 1392, 2560, 1440))

    def test_nchittest_edge_taskbar_and_free_mode(self):
        from hud_geometry import nchittest_edge
        # Taskbar left: only inner right edge resizes
        self.assertEqual(nchittest_edge(415, 24, 420, 48, taskbar_side='left'), (11, 'right'))
        self.assertEqual(nchittest_edge(2, 24, 420, 48, taskbar_side='left'), (1, None))
        # Taskbar right: only inner left edge resizes
        self.assertEqual(nchittest_edge(3, 24, 420, 48, taskbar_side='right'), (10, 'left'))
        self.assertEqual(nchittest_edge(418, 24, 420, 48, taskbar_side='right'), (1, None))
        # Free mode: corners, edges, interior
        self.assertEqual(nchittest_edge(2, 2, 340, 95), (13, 'tl'))
        self.assertEqual(nchittest_edge(335, 90, 340, 95), (17, 'br'))
        self.assertEqual(nchittest_edge(170, 2, 340, 95), (12, 'top'))
        self.assertEqual(nchittest_edge(170, 48, 340, 95), (1, None))

    def test_wake_server_wired_via_queued_signal_not_worker_qtimer(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        self.assertIn('_wake_signal = pyqtSignal()', src)
        self.assertIn('self._wake_signal.connect(self._manual_show, Qt.ConnectionType.QueuedConnection)', src)
        self.assertIn('SingleInstanceWakeServer(CONFIG_PATH, player._wake_signal.emit)', src)
        self.assertNotIn('SingleInstanceWakeServer(CONFIG_PATH, lambda: QTimer.singleShot', src)

    def test_settings_sizes_tab_has_direct_width_height_and_preset_buttons(self):
        src = (ROOT / 'hud_settings.py').read_text(encoding='utf-8')
        for token in (
            "win_w_spin.setObjectName('directWinWidth')",
            "win_h_spin.setObjectName('directWinHeight')",
            "btn_apply_sz.setObjectName('applyDirectSize')",
            "'Полоса (260×38)'", "'Плеер (340×95)'", "'Кубик (86×86)'", "'Карточка (240×440)'",
            'refresh_size_ui()',
        ):
            self.assertIn(token, src)

    def test_explorer_and_desktop_foreground_allowed_on_taskbar(self):
        from desktop_mode import taskbar_foreground_allowed, SHELL_POPUP_CLASSES
        for cls in ('CabinetWClass', 'Progman', 'WorkerW', 'SHELLDLL_DefView', 'Shell_TrayWnd'):
            self.assertTrue(taskbar_foreground_allowed(cls, True, 5), f'Expected allowed for {cls}')
        self.assertFalse(taskbar_foreground_allowed('other', True, 5))
        for cls in SHELL_POPUP_CLASSES:
            self.assertFalse(taskbar_foreground_allowed(cls, False, 5), f'Expected blocked for {cls}')

    def test_owned_backend_skips_redundant_setwindowpos_in_steady_state(self):
        from taskbar_backends import TaskbarBackendController, GWL_EXSTYLE, GWLP_HWNDPARENT, WS_EX_TOPMOST
        from taskbar_widget import Bar
        from unittest.mock import Mock
        swp_calls = []
        state = {'owner': 0, 'exstyle': WS_EX_TOPMOST}
        u = Mock()
        u.IsWindow.return_value = True
        u.GetWindowLongW.side_effect = lambda h, idx: state['exstyle'] if idx == GWL_EXSTYLE else 0
        u.GetWindow.return_value = 0
        u.SetWindowPos.side_effect = lambda *a: (swp_calls.append(a), 1)[1]
        api = {
            'c': __import__('ctypes'),
            'w': NS(HWND=lambda v: v),
            'u': u,
            'sh': Mock(),
            'APPBARDATA': object,
            'get_long_ptr': lambda h, idx: state['owner'] if idx == GWLP_HWNDPARENT else 0,
            'set_long_ptr': lambda h, idx, v: state.__setitem__('owner', int(v or 0)) if idx == GWLP_HWNDPARENT else 0,
        }
        ctrl = TaskbarBackendController(api=api)
        bar = Bar(200, 999, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        geom = (0, 1392, 500, 48)
        widget = NS(x=lambda: geom[0], y=lambda: geom[1], width=lambda: geom[2], height=lambda: geom[3], setGeometry=Mock())
        ctrl.apply_slot('owned', widget, 101, bar, geom, (0, 0, 2560, 1440), 1.0, allowed=True)
        self.assertEqual(len(swp_calls), 1)
        # Steady state: same owner, topmost, same geometry, bar not above -> no redundant SetWindowPos
        ctrl.apply_slot('owned', widget, 101, bar, geom, (0, 0, 2560, 1440), 1.0, allowed=True)
        self.assertEqual(len(swp_calls), 1)
        # Simulate taskbar rising above HUD -> re-asserts topmost
        u.GetWindow.side_effect = [200]
        ctrl.apply_slot('owned', widget, 101, bar, geom, (0, 0, 2560, 1440), 1.0, allowed=True)
        self.assertEqual(len(swp_calls), 2)

    def test_taskbar_width_change_never_jumps_to_desktop_fallback(self):
        import ast
        from taskbar_widget import Bar, SlotPolicy
        tree = ast.parse((ROOT / 'nathud.pyw').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_taskbar_widget_tick')
        bar = Bar(200, 999, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        mon = NS(name=lambda: bar.device, geometry=lambda: bar.monitor, devicePixelRatio=lambda: 1.0)
        slot = (0, 1392, 500, 48)
        clock = [100.0]
        ns = {
            'time': NS(monotonic=lambda: clock[0]),
            'QApplication': NS(screens=lambda: [mon]),
            'select_bar': lambda bars, n, r, d: bar,
            'logical_slot': lambda b, occ, sr, d, s, w: (0, 1392, 650, 48),
            'read_occupancy': Mock(),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'tick_width_test', 'exec'), ns)
        native = NS(taskbars=lambda: [bar], taskbar_repair_allowed=lambda h: True, yield_topmost=Mock(), keep_above_taskbar=Mock())
        obj = NS(
            cfg={'taskbar_widget_monitor': bar.device, 'taskbar_widget_side': 'left', 'taskbar_widget_width': 650, 'taskbar_widget_width_mode': 'fixed'},
            _desktop_native=native,
            _widget_job=NS(take=lambda: None, submit=Mock(return_value=True)),
            _widget_policy=SlotPolicy(),
            _widget_epoch=2, _widget_next_scan=0., _widget_suspended=False, _widget_in_slot=True,
            _widget_last_slot=((bar, bar.monitor, 1.0, 'left', 500), slot),
            _widget_grace_until=102.5,
            _rect_tuple=lambda g: tuple(g),
            geometry=lambda: slot,
            setGeometry=Mock(),
            _widget_restore_fallback=Mock(),
        )
        ns['_taskbar_widget_tick'](obj, 123)
        obj._widget_restore_fallback.assert_not_called()

    def test_taskbar_tick_tracks_max_avail_width_and_extends_grace(self):
        import ast
        from taskbar_widget import Bar, SlotPolicy
        tree = ast.parse((ROOT / 'nathud.pyw').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_taskbar_widget_tick')
        bar = Bar(200, 999, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        mon = NS(name=lambda: bar.device, geometry=lambda: bar.monitor, devicePixelRatio=lambda: 1.0)
        slot = (0, 1392, 341, 48)
        clock = [100.0]
        ns = {
            'time': NS(monotonic=lambda: clock[0]),
            'QApplication': NS(screens=lambda: [mon]),
            'select_bar': lambda bars, n, r, d: bar,
            'logical_slot': lambda b, occ, sr, d, s, w: (0, 1392, min(w, 1033), 48),
            'read_occupancy': Mock(),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'tick_avail_test', 'exec'), ns)
        native = NS(taskbars=lambda: [bar], taskbar_repair_allowed=lambda h: True, yield_topmost=Mock(), keep_above_taskbar=Mock())
        tb = NS(active_backend='owned', apply_slot=Mock(return_value=True), detach=Mock(), suspend=Mock())
        meta = (bar, bar.monitor, 1.0, 'left', 341)
        obj = NS(
            cfg={'taskbar_widget_monitor': bar.device, 'taskbar_widget_side': 'left', 'taskbar_widget_width': 341, 'taskbar_widget_width_mode': 'fixed', 'taskbar_widget_backend': 'owned'},
            _desktop_native=native, _taskbar_backend=tb,
            _widget_job=NS(take=lambda: ((1, *meta), (99.9, ((1038, 1392, 45, 48),))), submit=Mock(return_value=True)),
            _widget_policy=SlotPolicy(),
            _widget_epoch=1, _widget_next_scan=0., _widget_suspended=False, _widget_in_slot=True,
            _widget_last_slot=(meta, slot), _widget_max_avail_w=None, _widget_grace_until=0.,
            _rect_tuple=lambda g: tuple(g), geometry=lambda: slot, setGeometry=Mock(), _widget_restore_fallback=Mock(),
        )
        ns['_taskbar_widget_tick'](obj, 123)
        self.assertEqual(obj._widget_max_avail_w, 1033)
        # Transient scan=None must extend an already active shorter grace to now+12.0
        obj._widget_grace_until = 102.5
        obj._widget_job = NS(take=lambda: ((1, *meta), None), submit=Mock(return_value=True))
        ns['_taskbar_widget_tick'](obj, 123)
        self.assertGreaterEqual(obj._widget_grace_until, 112.0)
        obj._widget_restore_fallback.assert_not_called()

    def test_paint_resize_overlay_exact_edges_and_hover_auto_clear(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from unittest.mock import patch
        from qt_compat.QtCore import QPoint, QRect
        from qt_compat.QtWidgets import QApplication, QWidget
        from hud_widgets import paint_resize_overlay, sync_hover_resize_edge
        _app = QApplication.instance() or QApplication([])
        class RecPainter:
            def __init__(self): self.rects = []
            def fillRect(self, rect, _color): self.rects.append((rect.x(), rect.y(), rect.width(), rect.height()))
        w, h = 340, 48
        def painted(edge, tb=False):
            p = RecPainter()
            fake = NS(width=lambda: w, height=lambda: h, _taskbar_widget_active=lambda: tb, cfg={'taskbar_widget_backend': 'owned', 'taskbar_widget_side': 'left'}, current_theme={'accent': '#7aa2f7'}, _hover_resize_edge=edge)
            paint_resize_overlay(fake, p)
            return p.rects
        # 'right' must NOT trigger top-left stripe from substring 't' in 'right'
        right_rects = painted('right', tb=True)
        self.assertIn((w - 2, 0, 2, h), right_rects)
        self.assertFalse(any(rx == 0 and ry == 0 and rw == 16 for rx, ry, rw, _ in right_rects))
        self.assertFalse(any(rx == 0 and ry == 0 and rh == 16 for rx, ry, _, rh in right_rects))
        left_rects = painted('left', tb=False)
        self.assertIn((0, 0, 2, h), left_rects)
        self.assertFalse(any(rx == w - 2 and ry == 0 and rw == 2 for rx, ry, rw, _ in left_rects))
        bottom_rects = painted('bottom', tb=False)
        self.assertIn((0, h - 2, w, 2), bottom_rects)
        self.assertFalse(any(ry == 0 and rw == 16 for _, ry, rw, _ in bottom_rects))
        br_rects = painted('br', tb=False)
        self.assertIn((w - 2, h - 16, 2, 16), br_rects)
        self.assertIn((w - 16, h - 2, 16, 2), br_rects)
        # Hover timer starts on edge, clears when cursor exits rect, and stops timer
        win = QWidget()
        win.resize(340, 48)
        win._taskbar_widget_active = lambda: True
        win.cfg = {'taskbar_widget_backend': 'owned', 'taskbar_widget_side': 'left'}
        sync_hover_resize_edge(win, 'right')
        self.assertEqual(win._hover_resize_edge, 'right')
        self.assertTrue(win._hover_resize_timer.isActive())
        with patch('hud_widgets.QCursor.pos', return_value=win.mapToGlobal(QPoint(500, 24))):
            win._hover_resize_timer.timeout.emit()
        self.assertIsNone(win._hover_resize_edge)
        self.assertFalse(win._hover_resize_timer.isActive())
        win.deleteLater()

    def test_about_branding_async_update_and_version_info(self):
        from ui_strings import I18N, LANGUAGES
        for code, _name in LANGUAGES:
            self.assertIn('NAT (nertyog)', I18N[code]['about_author'])
        ms_src = (ROOT / 'music_support.py').read_text(encoding='utf-8')
        self.assertIn('BUILD_ID', ms_src)
        self.assertNotIn("'NatHUD/2.24'", ms_src)
        spec_src = (ROOT / 'NatHUD.spec').read_text(encoding='utf-8')
        self.assertIn("version='packaging/version_info.txt'", spec_src)
        vi_src = (ROOT / 'packaging' / 'version_info.txt').read_text(encoding='utf-8')
        self.assertIn('NAT (nertyog)', vi_src)
        from recovery_version import BUILD_ID
        self.assertIn(BUILD_ID, vi_src)
        dlg_src = (ROOT / 'hud_dialogs.py').read_text(encoding='utf-8')
        self.assertIn('_update_checked = pyqtSignal(object, object)', dlg_src)
        self.assertIn('threading.Thread(target=_worker, daemon=True).start()', dlg_src)
        self.assertIn('elif cmp_res in (0, -1):', dlg_src)

    def test_settings_all_11_tabs_zero_hscroll_across_locales(self):
        import os, json, tempfile
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        import nathud as nh
        from qt_compat.QtWidgets import QApplication, QDialog, QScrollArea, QTabWidget
        from qt_compat.QtCore import QTimer
        app = QApplication.instance() or QApplication([])
        overflows = []
        with tempfile.TemporaryDirectory() as td:
            cfg_file = os.path.join(td, 'config.json')
            with open(cfg_file, 'w', encoding='utf-8') as f:
                json.dump({'language': 'ru', 'taskbar_widget_side': 'left', 'taskbar_overlay': True, 'browser_bridge_enabled': False}, f)
            old_cfg_path = nh.CONFIG_PATH
            old_writer = getattr(nh, '_config_writer', None)
            nh.CONFIG_PATH = cfg_file
            nh._config_writer = nh.ConfigWriter(cfg_file)
            player = nh.NatHUDWindow()
            try:
                for code in ('ru', 'en', 'de', 'fr', 'es', 'tr'):
                    player.current_lang = code
                    def check_dlg():
                        dlg = next((w for w in app.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()), None)
                        if dlg is None: return
                        tabs = dlg.findChild(QTabWidget)
                        for i in range(tabs.count()):
                            tabs.setCurrentIndex(i)
                            app.processEvents()
                            sc = tabs.widget(i)
                            if isinstance(sc, QScrollArea) and sc.horizontalScrollBar().maximum() > 0:
                                overflows.append((code, i, tabs.tabText(i), sc.horizontalScrollBar().maximum()))
                        dlg.accept()
                    QTimer.singleShot(20, check_dlg)
                    player._open_organized_settings()
            finally:
                player._on_app_about_to_quit()
                nh._config_writer.close()
                nh.CONFIG_PATH = old_cfg_path
                nh._config_writer = old_writer
        self.assertEqual(overflows, [])


class TimelineHoverTooltipTests(unittest.TestCase):
    def _ensure_app(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        self._qt_app = app
        return app

    def test_click_slider_hover_formatting_tooltip_event_and_hide(self):
        from unittest.mock import patch
        from qt_compat.QtCore import QEvent, QPoint, QPointF, Qt
        from qt_compat.QtGui import QHelpEvent, QHideEvent, QMouseEvent
        from hud_widgets import ClickSlider
        from hud_state_view import fmt_time

        self._ensure_app()
        s = ClickSlider(Qt.Orientation.Horizontal)
        s.resize(200, 14)
        s.setRange(0, 4000)
        s.set_hover_formatter(lambda v, mn, mx: fmt_time(v))
        self.assertTrue(s.hasMouseTracking())
        self.assertEqual(s._value_from_x(0.0), 0)
        self.assertEqual(s._value_from_x(100.0), 2000)
        self.assertEqual(s._value_from_x(200.0), 4000)

        shown = []
        hidden = []
        with patch('hud_widgets.QToolTip.showText', side_effect=lambda pt, txt, *_a: shown.append((pt, txt))), \
             patch('hud_widgets.QToolTip.hideText', side_effect=lambda: hidden.append(True)):
            mv0 = QMouseEvent(QEvent.Type.MouseMove, QPointF(0.0, 7.0), QPointF(0.0, 7.0), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            mv_mid = QMouseEvent(QEvent.Type.MouseMove, QPointF(100.0, 7.0), QPointF(100.0, 7.0), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            mv_end = QMouseEvent(QEvent.Type.MouseMove, QPointF(200.0, 7.0), QPointF(200.0, 7.0), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            s.mouseMoveEvent(mv0)
            s.mouseMoveEvent(mv_mid)
            s.mouseMoveEvent(mv_end)
            self.assertEqual([t for _, t in shown], ['0:00', '33:20', '1:06:40'])

            shown.clear()
            help_ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(100, 7), QPoint(100, 7))
            self.assertTrue(s.event(help_ev))
            self.assertEqual(len(shown), 1)
            self.assertEqual(shown[0][1], '33:20')

            s.leaveEvent(QEvent(QEvent.Type.Leave))
            self.assertEqual(len(hidden), 1)
            self.assertFalse(s._hover_tip_active)

            # Re-show then verify hideEvent hides it
            s.mouseMoveEvent(mv_mid)
            s.hideEvent(QHideEvent())
            self.assertEqual(len(hidden), 2)

            # Slider without formatter (e.g. volume slider) never calls QToolTip.hideText
            vol = ClickSlider(Qt.Orientation.Horizontal)
            vol.resize(100, 14)
            vol.leaveEvent(QEvent(QEvent.Type.Leave))
            vol.hideEvent(QHideEvent())
            self.assertEqual(len(hidden), 2)
            vol.deleteLater()
        s.deleteLater()

    def test_click_slider_tooltip_flips_at_top_and_stays_above_at_bottom(self):
        from unittest.mock import patch
        from qt_compat.QtCore import QPoint, QRect, Qt
        from qt_compat.QtWidgets import QWidget
        from hud_widgets import ClickSlider

        self._ensure_app()
        screen_mock = NS(
            geometry=lambda: QRect(0, 0, 1920, 1080),
            availableGeometry=lambda: QRect(0, 0, 1920, 1032),
        )

        # Top of screen -> flips below slider
        top_win = QWidget()
        top_win.setGeometry(100, 0, 300, 40)
        s_top = ClickSlider(Qt.Orientation.Horizontal, top_win)
        s_top.setGeometry(10, 4, 200, 14)
        s_top.setRange(0, 100)
        s_top.set_hover_formatter(lambda v, mn, mx: f'{v}s')
        pts_top = []
        with patch('hud_widgets.QApplication.screenAt', return_value=screen_mock), \
             patch('hud_widgets.QToolTip.showText', side_effect=lambda pt, txt, *_a: pts_top.append((pt, txt))):
            s_top._show_hover_tooltip(100.0, force=True)
        self.assertEqual(len(pts_top), 1)
        self.assertGreaterEqual(pts_top[0][0].y(), s_top.mapToGlobal(QPoint(0, 0)).y())

        # Floating middle of screen -> sits cleanly above slider
        mid_win = QWidget()
        mid_win.setGeometry(100, 500, 300, 48)
        s_mid = ClickSlider(Qt.Orientation.Horizontal, mid_win)
        s_mid.setGeometry(10, 20, 200, 14)
        s_mid.setRange(0, 100)
        s_mid.set_hover_formatter(lambda v, mn, mx: f'{v}s')
        pts_mid = []
        with patch('hud_widgets.QApplication.screenAt', return_value=screen_mock), \
             patch('hud_widgets.QToolTip.showText', side_effect=lambda pt, txt, *_a: pts_mid.append((pt, txt))):
            s_mid._show_hover_tooltip(100.0, force=True)
        self.assertEqual(len(pts_mid), 1)
        self.assertLess(pts_mid[0][0].y(), s_mid.mapToGlobal(QPoint(0, 0)).y())

        # Bottom taskbar coordinates -> passes slider top Y so Qt clamps flush above taskbar (no double-flip)
        bot_win = QWidget()
        bot_win.setGeometry(100, 1032, 300, 48)
        s_bot = ClickSlider(Qt.Orientation.Horizontal, bot_win)
        s_bot.setGeometry(10, 20, 200, 14)
        s_bot.setRange(0, 100)
        s_bot.set_hover_formatter(lambda v, mn, mx: f'{v}s')
        pts_bot = []
        with patch('hud_widgets.QApplication.screenAt', return_value=screen_mock), \
             patch('hud_widgets.QToolTip.showText', side_effect=lambda pt, txt, *_a: pts_bot.append((pt, txt))):
            s_bot._show_hover_tooltip(100.0, force=True)
        self.assertEqual(len(pts_bot), 1)
        self.assertEqual(pts_bot[0][0].y(), s_bot.mapToGlobal(QPoint(0, 0)).y())
        top_win.deleteLater()
        mid_win.deleteLater()
        bot_win.deleteLater()

    def test_format_seek_hover_time_hud_and_custom_layout(self):
        from hud_state_view import HudStateView
        from hud_custom_layout import CustomHudPage

        self._ensure_app()
        fake_hud = NS(_timeline_duration=0.0)
        self.assertIsNone(HudStateView._format_seek_hover_time(fake_hud, 10, 0, 100))
        fake_hud._timeline_duration = 125.0
        self.assertEqual(HudStateView._format_seek_hover_time(fake_hud, 75, 0, 125), '1:15')
        self.assertEqual(HudStateView._format_seek_hover_time(fake_hud, 500, 0, 125), '2:05')
        self.assertIsNone(HudStateView._format_seek_hover_time(fake_hud, 0, 10, 10))

        fake_canvas = NS(_editor_overlay=None, _last_state={'dur': 200.0})
        self.assertEqual(CustomHudPage._format_seek_hover_time(fake_canvas, 0, 0, 1000), '00:00')
        self.assertEqual(CustomHudPage._format_seek_hover_time(fake_canvas, 500, 0, 1000), '01:40')
        self.assertEqual(CustomHudPage._format_seek_hover_time(fake_canvas, 1000, 0, 1000), '03:20')
        fake_canvas._editor_overlay = NS(isHidden=lambda: False)
        self.assertIsNone(CustomHudPage._format_seek_hover_time(fake_canvas, 500, 0, 1000))
        fake_canvas._editor_overlay = NS(isHidden=lambda: True)
        self.assertEqual(CustomHudPage._format_seek_hover_time(fake_canvas, 500, 0, 1000), '01:40')
        fake_canvas._editor_overlay = None
        fake_canvas._last_state = {'dur': 0.0}
        self.assertIsNone(CustomHudPage._format_seek_hover_time(fake_canvas, 500, 0, 1000))


class ABLoopAndRemoteRepeatTests(unittest.TestCase):
    def _ensure_app(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        self._qt_app = app
        return app

    def test_ab_loop_state_machine_and_markers(self):
        from ab_loop import ABLoopController

        ab = ABLoopController(min_span=0.5, cooldown_s=0.85)
        self.assertEqual(ab.state, 'off')
        self.assertEqual(ab.markers_for(100.0), (None, None))
        # Short / invalid duration unsupported
        self.assertEqual(ab.step(0.5, 1.5, ('t1',))[0], 'unsupported')
        # Set A, then too short B
        self.assertEqual(ab.step(20.0, 100.0, ('t1',)), ('a_set', 20.0, None))
        self.assertEqual(ab.step(20.2, 100.0, ('t1',)), ('too_short', 20.0, None))
        self.assertEqual(ab.state, 'a_set')
        # Reverse order B < A swaps cleanly
        self.assertEqual(ab.step(10.0, 100.0, ('t1',)), ('active', 10.0, 20.0))
        self.assertEqual(ab.markers_for(100.0), (0.1, 0.2))
        # Never jumps while paused or before B
        self.assertIsNone(ab.should_jump(21.0, False, 10.0))
        self.assertIsNone(ab.should_jump(19.9, True, 10.0))
        # Jumps at >= B with cooldown
        self.assertEqual(ab.should_jump(20.1, True, 10.0), 10.0)
        self.assertIsNone(ab.should_jump(20.5, True, 10.4))
        self.assertEqual(ab.should_jump(20.5, True, 11.0), 10.0)
        # Third step clears
        self.assertEqual(ab.step(15.0, 100.0, ('t1',)), ('cleared', None, None))
        self.assertEqual(ab.state, 'off')
        # Track change auto-clears
        self.assertEqual(ab.step(5.0, 100.0, ('t1',)), ('a_set', 5.0, None))
        self.assertEqual(ab.step(25.0, 100.0, ('t1',)), ('active', 5.0, 25.0))
        self.assertTrue(ab.sync_track(('t2',)))
        self.assertEqual(ab.state, 'off')

    def test_click_slider_ab_markers_paint_and_capability_gating(self):
        from qt_compat.QtCore import Qt
        from hud_widgets import ClickSlider
        from hud_layouts import HudLayouts
        from hud_ux import strip_extras

        self._ensure_app()
        s = ClickSlider(Qt.Orientation.Horizontal)
        s.resize(200, 14)
        s.set_ab_markers(0.2, 0.7, '#bb9af7')
        self.assertEqual(s._ab_range, (0.2, 0.7))
        pm = s.grab()
        self.assertFalse(pm.isNull())
        s.set_ab_markers(0.2, None, '#7aa2f7')
        self.assertFalse(s.grab().isNull())
        s.set_ab_markers(None, None)
        s.deleteLater()

        # Backward compatibility: strip_extras without btn_visible_ab omits 'ab'
        self.assertEqual(strip_extras(1000, 48, {}), ('vol', 'star', 'repeat', 'lyrics', 'speed', 'mute'))
        self.assertIn('ab', strip_extras(1000, 48, {'btn_visible_ab': True}))

        # _layout_cfg respects 7-tuple ab_ok without mutating user cfg
        class Dummy(HudLayouts):
            pass
        d = Dummy()
        d.cfg = {'btn_visible_ab': True, 'btn_visible_star': True, 'btn_visible_repeat': True, 'btn_visible_speed': True}
        d._cap_vis = (True, True, True, True, True, True, False)
        self.assertFalse(d._layout_cfg()['btn_visible_ab'])
        self.assertTrue(d.cfg['btn_visible_ab'])
        d._cap_vis = (True, True, True, True, True, True, True)
        self.assertTrue(d._layout_cfg()['btn_visible_ab'])

    def test_remote_repeat_validation_and_3state_adapters(self):
        import asyncio
        from unittest.mock import Mock
        from network_media.models import Command, DeviceInfo, validate_command_args
        from network_media.adapters.vlc import VlcDeviceAdapter
        from network_media.adapters.mpv_ipc import MpvIpcDeviceAdapter
        from network_media.adapters.foobar_beefweb import FoobarDeviceAdapter

        self.assertIsNone(validate_command_args('set_repeat', {'enabled': True}))
        self.assertIsNone(validate_command_args('set_repeat', {'enabled': True, 'mode': 'playlist'}))
        self.assertIsNone(validate_command_args('set_repeat', {'enabled': False, 'mode': 'off'}))
        self.assertIsNotNone(validate_command_args('set_repeat', {'enabled': 'track'}))
        self.assertIsNotNone(validate_command_args('set_repeat', {'enabled': True, 'mode': 'bogus'}))

        # VLC: off -> track -> playlist -> off
        vlc_dev = DeviceInfo('vlc:1', 'VLC', 'vlc', '127.0.0.1', 8080)
        vlc = VlcDeviceAdapter(vlc_dev, generation=1)
        vlc_state = {'state': 'playing', 'repeat': False, 'loop': False, 'time': 10, 'length': 120, 'volume': 128}
        def vlc_status(cmd=None, params=None):
            if cmd == 'pl_repeat': vlc_state['repeat'] = not vlc_state['repeat']
            elif cmd == 'pl_loop': vlc_state['loop'] = not vlc_state['loop']
            return dict(vlc_state)
        vlc._client = Mock(status=vlc_status)
        vlc._last_repeat_flags = (False, False)
        asyncio.run(vlc.execute_command(Command(vlc_dev.stable_id, 'set_repeat', {'enabled': True, 'mode': 'track'})))
        self.assertEqual((vlc_state['repeat'], vlc_state['loop']), (True, False))
        asyncio.run(vlc.execute_command(Command(vlc_dev.stable_id, 'set_repeat', {'enabled': True, 'mode': 'playlist'})))
        self.assertEqual((vlc_state['repeat'], vlc_state['loop']), (False, True))
        asyncio.run(vlc.execute_command(Command(vlc_dev.stable_id, 'set_repeat', {'enabled': False, 'mode': 'off'})))
        self.assertEqual((vlc_state['repeat'], vlc_state['loop']), (False, False))

        # MPV IPC: sets both loop-file and loop-playlist
        mpv_dev = DeviceInfo('mpv:1', 'MPV', 'mpv', '127.0.0.1', 0)
        mpv = MpvIpcDeviceAdapter(mpv_dev, generation=1)
        mpv_cmds = []
        mpv._client = Mock(
            command=lambda c: (mpv_cmds.append(c) or {'error': 'success'}),
            read_snapshot=lambda: {'pause': False, 'time-pos': 5, 'duration': 60, 'volume': 50, 'mute': False, 'loop-file': 'no', 'loop-playlist': 'inf'},
        )
        asyncio.run(mpv.execute_command(Command(mpv_dev.stable_id, 'set_repeat', {'enabled': True, 'mode': 'playlist'})))
        self.assertIn(['set_property', 'loop-file', 'no'], mpv_cmds)
        self.assertIn(['set_property', 'loop-playlist', 'inf'], mpv_cmds)

        # Foobar2000 Beefweb: off=0, playlist=1, track=2
        fb_dev = DeviceInfo('fb:1', 'Foobar', 'foobar', '127.0.0.1', 8880)
        fb = FoobarDeviceAdapter(fb_dev, generation=1)
        fb_posts = []
        fb._client = Mock(
            post=lambda path, body: fb_posts.append((path, body)),
            get=lambda _path: {'player': {'playbackState': 'playing', 'playbackMode': 1, 'activeItem': {'duration': 180, 'position': 12}, 'volume': {'value': 0, 'min': -100, 'max': 0, 'isMuted': False}}},
        )
        for m, expected in (('track', 2), ('playlist', 1), ('off', 0)):
            fb_posts.clear()
            asyncio.run(fb.execute_command(Command(fb_dev.stable_id, 'set_repeat', {'enabled': m != 'off', 'mode': m})))
            self.assertEqual(fb_posts[0][1], {'playbackMode': expected})

    def test_strip_full_height_square_cover_layout_and_fallback(self):
        import importlib.util, os, tempfile
        from qt_compat.QtCore import QRect
        from hud_ux import strip_cover_size, strip_extras

        self.assertEqual(strip_cover_size(320, 36, {}), 0)
        self.assertEqual(strip_cover_size(200, 48, {}), 0)
        self.assertEqual(strip_cover_size(429, 48, {'show_cover_art': False}), 0)
        self.assertEqual(strip_cover_size(429, 48, {'btn_visible_cover': False}), 0)
        self.assertEqual(strip_cover_size(429, 48, {}), 38)
        self.assertEqual(strip_cover_size(280, 44, {}), 34)
        self.assertEqual(
            strip_extras(420, 48, {'btn_visible_ab': True}, reserved_w=38 + 5),
            ('vol', 'star', 'repeat', 'ab', 'lyrics', 'speed', 'mute'),
        )

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        old_env = os.environ.get('NATHUD_CONFIG_DIR')
        old_ni = os.environ.get('NATHUD_NONINTERACTIVE')
        os.environ['NATHUD_NONINTERACTIVE'] = '1'
        tmp = tempfile.mkdtemp(prefix='nathud_strip_cover_')
        os.environ['NATHUD_CONFIG_DIR'] = tmp
        try:
            spec = importlib.util.spec_from_file_location('nathud_strip_cover_mod', ROOT / 'nathud.pyw')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            app = self._ensure_app()
            w = mod.NatHUDWindow()
            try:
                w.cfg['show_cover_art'] = True
                w.cfg['btn_visible_cover'] = True
                w.resize(429, 48)
                w._apply_window_geometry()
                w.show()
                app.processEvents()
                self.assertTrue(w.strip_cover_lbl.isVisible())
                self.assertEqual((w.strip_cover_lbl.width(), w.strip_cover_lbl.height()), (38, 38))
                self.assertFalse(w.strip_icon_lbl.isVisible())
                cov_r = QRect(w.strip_cover_lbl.mapTo(w, w.strip_cover_lbl.rect().topLeft()), w.strip_cover_lbl.size())
                self.assertTrue(w.rect().contains(cov_r))
                for other in (w.strip_title_lbl, w.strip_prev_btn, w.strip_seek_slider):
                    other_r = QRect(other.mapTo(w, other.rect().topLeft()), other.size())
                    self.assertFalse(cov_r.intersects(other_r), (cov_r, other_r))
                # Disabling cover hides large square cover and restores tiny source icon
                w.cfg['btn_visible_cover'] = False
                w._update_strip_responsive_layout(429, 48)
                app.processEvents()
                self.assertFalse(w.strip_cover_lbl.isVisible())
                self.assertTrue(w.strip_icon_lbl.isVisible())
            finally:
                w._shutdown_started = True
                if hasattr(w, 'timer'): w.timer.stop()
                if hasattr(w, 'smtc'): w.smtc.stop()
                if hasattr(w, 'hotkey_listener'): w.hotkey_listener.stop()
                w.close()
        finally:
            if old_env is None: os.environ.pop('NATHUD_CONFIG_DIR', None)
            else: os.environ['NATHUD_CONFIG_DIR'] = old_env
            if old_ni is None: os.environ.pop('NATHUD_NONINTERACTIVE', None)
            else: os.environ['NATHUD_NONINTERACTIVE'] = old_ni

    def test_install_fast_tooltips_sets_180ms_wakeup_delay(self):
        from qt_compat.QtWidgets import QStyle
        from hud_theme import install_fast_tooltips
        app = self._ensure_app()
        prev = app.style()
        try:
            style = install_fast_tooltips(app, wake_ms=180, sleep_ms=450)
            self.assertEqual(style.styleHint(QStyle.StyleHint.SH_ToolTip_WakeUpDelay), 180)
            self.assertEqual(style.styleHint(QStyle.StyleHint.SH_ToolTip_FallAsleepDelay), 450)
        finally:
            if prev is not None and prev is not app.style():
                app.setStyle('Fusion')

    def test_probe_feishin_remote_sync_states(self):
        import socket
        from unittest import mock
        from feishin_remote import probe_feishin_remote_sync

        # 1. Closed port returns port_closed quickly
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('127.0.0.1', 0))
            closed_port = s.getsockname()[1]
        st, _detail = probe_feishin_remote_sync(closed_port)
        self.assertEqual(st, 'port_closed')

        # 2. Mock open port with successful WebSocket state
        class _DummyConn:
            def __enter__(self): return self
            def __exit__(self, *args): return False

        class _OkSession:
            def __init__(self, port, user, pw): pass
            async def connect(self): return {'volume': 65}
            async def close(self): pass

        class _AuthFailSession:
            def __init__(self, port, user, pw): pass
            async def connect(self): raise RuntimeError('4002 unauthorized')
            async def close(self): pass

        class _Close4004Session:
            def __init__(self, port, user, pw): pass
            async def connect(self): raise RuntimeError('Received message 8:4004 is not WSMsgType.TEXT')
            async def close(self): pass

        class _TimeoutSession:
            def __init__(self, port, user, pw): pass
            async def connect(self): raise TimeoutError()
            async def close(self): pass

        with mock.patch('socket.create_connection', return_value=_DummyConn()):
            self.assertEqual(probe_feishin_remote_sync(4333, 'u', 'p', session_factory=_OkSession), ('ok', '65'))
            st_a, _ = probe_feishin_remote_sync(4333, 'u', 'bad', session_factory=_AuthFailSession)
            self.assertEqual(st_a, 'auth_failed')
            st_4004, _ = probe_feishin_remote_sync(4333, 'u', 'bad', session_factory=_Close4004Session)
            self.assertEqual(st_4004, 'auth_failed')
            st_to, _ = probe_feishin_remote_sync(4333, '', '', session_factory=_TimeoutSession)
            self.assertEqual(st_to, 'auth_failed')

        from feishin_remote import FeishinRemoteSession
        with mock.patch('feishin_remote.load_remote_credentials', side_effect=AssertionError('must not load saved creds')):
            sess = FeishinRemoteSession(4333, '', '', use_saved_credentials=False)
            self.assertEqual((sess.username, sess.password), ('', ''))

    def test_feishin_silent_auth_timeout_falls_back_to_mpv_within_ttl(self):
        import asyncio, time
        from aiohttp import web
        from audio_routing import PreflightBackoff, select_volume_route
        from feishin_remote import FeishinRemoteSession
        from native_volume_pool import NativeVolumePool

        async def _run():
            async def silent_handler(req):
                ws = web.WebSocketResponse()
                await ws.prepare(req)
                await asyncio.sleep(5)
                return ws

            app = web.Application()
            app.router.add_get('/', silent_handler)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]

            pool = NativeVolumePool(
                factory=lambda p, u, pw: FeishinRemoteSession(p, u, pw, use_saved_credentials=False),
                idle=1.0,
            )
            backoff = PreflightBackoff()
            mpv_calls = []

            def run_route():
                deadline = time.monotonic() + 3.0
                valid = lambda: time.monotonic() < deadline
                def native():
                    return backoff.run(
                        ('pipe', (1, 1), port),
                        valid,
                        lambda: pool.attempt(
                            ('pipe', (1, 1)), port, '', '', valid, 'volume_delta', 2,
                            state_guard=lambda s: True, current_volume=lambda: 50,
                        ),
                    )
                def fallback():
                    mpv_calls.append(1)
                    return 'acknowledged', 52
                return select_volume_route(valid, (('Feishin API', native), ('MPV', fallback)))

            try:
                t0 = time.monotonic()
                res1 = await asyncio.to_thread(run_route)
                dt1 = time.monotonic() - t0
                self.assertEqual(res1, ('acknowledged', ('MPV', 52)))
                self.assertLess(dt1, 2.5)

                t1 = time.monotonic()
                res2 = await asyncio.to_thread(run_route)
                dt2 = time.monotonic() - t1
                self.assertEqual(res2, ('acknowledged', ('MPV', 52)))
                self.assertLess(dt2, 0.1)
                self.assertEqual(len(mpv_calls), 2)
            finally:
                pool.close()
                if pool.thread:
                    await asyncio.to_thread(pool.thread.join, 2)
                await runner.cleanup()

        asyncio.run(_run())

    def test_confirm_local_native_volume_zero_sync_and_small_steps(self):
        from feishin_remote import confirm_local_native_volume

        class _FakeMpv:
            def __init__(self, vol):
                self.vol = float(vol)
                self.cmds = []
            def get(self, prop, pipe_path=None):
                return self.vol if prop == 'volume' else None
            def send(self, cmd, pipe_path=None):
                self.cmds.append((cmd, pipe_path))
                if cmd[:2] == ['set_property', 'volume']:
                    self.vol = float(cmd[2])
                    return {'error': 'success'}
                return None

        # 1. Feishin drops volume=0 on MPV -> helper syncs ['set_property', 'volume', 0]
        m0 = _FakeMpv(2.0)
        res = confirm_local_native_volume(
            lambda: True, lambda: True, m0, 'p', 2.0, 0, settle=0.4, zero_sync_delay=0.05
        )
        self.assertEqual(res, ('acknowledged', 0))
        self.assertEqual(m0.vol, 0.0)
        self.assertEqual(m0.cmds, [(['set_property', 'volume', 0], 'p')])

        # 2. 1%-step changes confirm when MPV actually moves, reject if stuck
        m_low = _FakeMpv(1.0)
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, m_low, 'p', 2.0, 1, settle=0.2),
            ('acknowledged', 1),
        )
        m_low_stuck = _FakeMpv(2.0)
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, m_low_stuck, 'p', 2.0, 1, settle=0.12),
            ('unconfirmed', None),
        )
        m_high = _FakeMpv(100.0)
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, m_high, 'p', 99.0, 100, settle=0.2),
            ('acknowledged', 100),
        )
        m_high_stuck = _FakeMpv(99.0)
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, m_high_stuck, 'p', 99.0, 100, settle=0.12),
            ('unconfirmed', None),
        )

        # 3. Boundary no-op scrolls (0->0, 100->100) confirm cleanly
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, _FakeMpv(0.0), 'p', 0.0, 0, settle=0.2),
            ('acknowledged', 0),
        )
        self.assertEqual(
            confirm_local_native_volume(lambda: True, lambda: True, _FakeMpv(100.0), 'p', 100.0, 100, settle=0.2),
            ('acknowledged', 100),
        )

    def test_feishin_remote_favorite_read_and_toggle_confirmation(self):
        import asyncio, socket, time
        from aiohttp import web
        from feishin_remote import feishin_remote_favorite_state, feishin_remote_toggle_favorite

        # Closed port returns None quickly
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('127.0.0.1', 0))
            closed_port = s.getsockname()[1]
        t0 = time.monotonic()
        self.assertIsNone(feishin_remote_favorite_state(closed_port, {'title': 'T'}, 'T'))
        self.assertLess(time.monotonic() - t0, 0.5)

        async def _run():
            received = []
            async def handler(req):
                ws = web.WebSocketResponse()
                await ws.prepare(req)
                await ws.send_json({
                    'event': 'state',
                    'data': {
                        'song': {'id': 'song-42', 'name': 'Test Track', 'userFavorite': False},
                        'volume': 50,
                    },
                })
                async for msg in ws:
                    if msg.type.name == 'TEXT':
                        ev = msg.json()
                        received.append(ev)
                        if ev.get('event') == 'favorite':
                            # Simulate Feishin's duplicate broadcast from an earlier click
                            if ev.get('favorite') is False:
                                await ws.send_json({
                                    'event': 'favorite',
                                    'data': {'id': ev.get('id'), 'favorite': True},
                                })
                            await ws.send_json({
                                'event': 'favorite',
                                'data': {'id': ev.get('id'), 'favorite': ev.get('favorite')},
                            })
                return ws

            app = web.Application()
            app.router.add_get('/', handler)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]
            try:
                st = await asyncio.to_thread(feishin_remote_favorite_state, port, {'title': 'Test Track'}, 'Test Track')
                self.assertEqual(st, ('song-42', False))
                wrong = await asyncio.to_thread(feishin_remote_favorite_state, port, {'title': 'Other'}, 'Other')
                self.assertIsNone(wrong)
                toggled = await asyncio.to_thread(
                    feishin_remote_toggle_favorite, port, 'song-42', True, {'title': 'Test Track'}, 'Test Track'
                )
                self.assertIs(toggled, True)
                untoggled = await asyncio.to_thread(
                    feishin_remote_toggle_favorite, port, 'song-42', False, {'title': 'Test Track'}, 'Test Track'
                )
                self.assertIs(untoggled, False)
                self.assertEqual(received, [
                    {'event': 'favorite', 'id': 'song-42', 'favorite': True},
                    {'event': 'favorite', 'id': 'song-42', 'favorite': False},
                ])
            finally:
                await runner.cleanup()

        asyncio.run(_run())

    def test_speed_popup_fits_completely_above_taskbar_on_first_open(self):
        from qt_compat.QtCore import Qt
        from qt_compat.QtWidgets import QApplication, QPushButton, QWidget
        from hud_widgets import SpeedPopupWidget

        app = self._ensure_app()
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry()

        hud = QWidget(None, Qt.WindowType.FramelessWindowHint)
        hud.current_theme = {}
        hud.get_playback_speed = lambda: 1.0
        hud.set_playback_speed = lambda s: None
        hud.setGeometry(avail.left() + 100, avail.bottom() - 40, 420, 48)
        btn = QPushButton('1x', hud)
        btn.setGeometry(320, 10, 36, 26)
        hud.show()
        app.processEvents()

        popup = SpeedPopupWidget(hud)
        try:
            popup.popup_near(btn, hud)
            app.processEvents()
            self.assertGreaterEqual(popup.height(), popup.sizeHint().height())
            self.assertGreaterEqual(popup.height(), 140)
            self.assertGreaterEqual(popup.y(), avail.top())
            self.assertLessEqual(popup.y() + popup.height(), min(avail.bottom(), hud.frameGeometry().top()))
        finally:
            popup.close()
            popup.deleteLater()
            hud.close()
            hud.deleteLater()
            app.processEvents()

    def test_feishin_remote_watcher_live_favorite_push_and_cleanup(self):
        import asyncio, time
        from aiohttp import web
        from native_volume_pool import FeishinRemoteWatcher

        async def _run():
            push_ev = asyncio.Event()
            disconnected = asyncio.Event()

            async def handler(req):
                ws = web.WebSocketResponse()
                await ws.prepare(req)
                await ws.send_json({
                    'event': 'state',
                    'data': {
                        'song': {
                            'id': 's1', 'name': 'Track', 'userFavorite': False,
                            'imageUrl': 'http://127.0.0.1/art',
                        },
                        'volume': 40,
                    },
                })
                pusher = asyncio.create_task(push_ev.wait())
                recv_t = asyncio.create_task(ws.receive())
                try:
                    while True:
                        done, _pending = await asyncio.wait(
                            (recv_t, pusher), return_when=asyncio.FIRST_COMPLETED
                        )
                        if pusher in done:
                            if not ws.closed:
                                await ws.send_json({'event': 'favorite', 'data': {'id': 's1', 'favorite': True}})
                            pusher = asyncio.create_task(asyncio.Event().wait())
                        if recv_t in done:
                            msg = recv_t.result()
                            if msg.type.name in ('CLOSE', 'CLOSED', 'ERROR'):
                                break
                            recv_t = asyncio.create_task(ws.receive())
                finally:
                    for t in (pusher, recv_t):
                        t.cancel()
                    disconnected.set()
                return ws

            app = web.Application()
            app.router.add_get('/', handler)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]

            watcher = FeishinRemoteWatcher(retry_delay=0.2)
            try:
                # Strictly lazy before first Feishin target
                self.assertIsNone(watcher.thread)

                watcher.sync_target(port)
                deadline = time.monotonic() + 1.5
                snap = None
                while time.monotonic() < deadline:
                    snap = watcher.snapshot(port, {'title': 'Track'}, 'Track')
                    if snap is not None:
                        break
                    await asyncio.sleep(0.03)
                self.assertEqual(snap, ('s1', False, 'http://127.0.0.1/art'))

                push_ev.set()
                deadline = time.monotonic() + 1.2
                while time.monotonic() < deadline:
                    snap = watcher.snapshot(port, {'title': 'Track'}, 'Track')
                    if snap and snap[1] is True:
                        break
                    await asyncio.sleep(0.03)
                self.assertEqual(snap, ('s1', True, 'http://127.0.0.1/art'))

                watcher.sync_target(None)
                self.assertIsNone(watcher.snapshot(port, {'title': 'Track'}, 'Track'))
                await asyncio.wait_for(disconnected.wait(), timeout=1.5)
            finally:
                watcher.close()
                if watcher.thread:
                    await asyncio.to_thread(watcher.thread.join, 2)
                await runner.cleanup()

        asyncio.run(_run())

    def test_fetch_feishin_remote_art_same_origin_and_ssrf_guard(self):
        from unittest import mock
        from artwork_support import fetch_feishin_remote_art

        png_bytes = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32

        class _FakeResp:
            def __init__(self, status=200, ctype='image/png', body=png_bytes):
                self.status_code = status
                self.headers = {'Content-Type': ctype, 'Content-Length': str(len(body))}
                self._body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def iter_content(self, chunk_size=16384):
                yield self._body

        http = mock.Mock()
        http.__enter__ = lambda s: http
        http.__exit__ = lambda s, *a: False
        http.get.return_value = _FakeResp()
        factory = lambda: http

        # Same origin + valid PNG -> OK
        got = fetch_feishin_remote_art(
            'https://music.example.com/rest/getCoverArt.view?id=1',
            'https://music.example.com/rest/stream.view?id=1',
            session_factory=factory,
        )
        self.assertEqual(got, png_bytes)
        self.assertEqual(http.get.call_count, 1)

        # Cross-origin host / scheme / port -> rejected WITHOUT making HTTP request
        http.get.reset_mock()
        for bad in (
            'https://evil.example.com/rest/getCoverArt.view?id=1',
            'http://music.example.com/rest/getCoverArt.view?id=1',
            'https://music.example.com:8443/rest/getCoverArt.view?id=1',
            'file:///C:/Windows/win.ini',
        ):
            self.assertIsNone(fetch_feishin_remote_art(bad, 'https://music.example.com/rest/stream.view?id=1', session_factory=factory))
        http.get.assert_not_called()

        # Non-image Content-Type and bad magic bytes -> rejected
        http.get.return_value = _FakeResp(ctype='text/html', body=b'<html>nope</html>')
        self.assertIsNone(fetch_feishin_remote_art(
            'https://music.example.com/rest/getCoverArt.view?id=1',
            'https://music.example.com/rest/stream.view?id=1',
            session_factory=factory,
        ))
        http.get.return_value = _FakeResp(ctype='image/png', body=b'NOT_AN_IMAGE')
        self.assertIsNone(fetch_feishin_remote_art(
            'https://music.example.com/rest/getCoverArt.view?id=1',
            'https://music.example.com/rest/stream.view?id=1',
            session_factory=factory,
        ))

    def test_mpv_pitch_correction_operation_and_speed_popup_checkbox(self):
        from local_transport import mpv_operation
        from qt_compat.QtWidgets import QWidget
        from hud_widgets import SpeedPopupWidget

        class _FakeMpv:
            def __init__(self):
                self.pitch = True
                self.sent = []
            def _pipe(self): return 'p'
            def get(self, prop, pipe_path=None):
                if prop == 'path': return 'song'
                if prop == 'audio-pitch-correction': return self.pitch
                return None
            def send(self, cmd, pipe_path=None):
                self.sent.append(cmd)
                if cmd[:2] == ['set_property', 'audio-pitch-correction']:
                    self.pitch = cmd[2]
                    return {'error': 'success'}
                return None

        fm = _FakeMpv()
        self.assertEqual(mpv_operation(lambda: True, fm, ('p', 'song'), 'pitch_correction', False), ('acknowledged', False))
        self.assertEqual(fm.sent, [['set_property', 'audio-pitch-correction', False]])
        self.assertEqual(mpv_operation(lambda: True, fm, ('p', 'song'), 'pitch_correction', 'bad'), ('rejected', None))

        app = self._ensure_app()
        p = QWidget()
        p.current_theme = {}
        p.get_playback_speed = lambda: 1.1
        p.set_playback_speed = lambda s: None
        calls = []
        p.supports_pitch_correction = lambda: True
        p.get_pitch_correction = lambda: False
        p.set_pitch_correction = lambda v: calls.append(v)

        pop = SpeedPopupWidget(p)
        try:
            pop.update_from_player()
            self.assertFalse(pop.pitch_cb.isHidden())
            self.assertFalse(pop.pitch_cb.isChecked())
            pop.pitch_cb.setChecked(True)
            self.assertEqual(calls, [True])

            p.supports_pitch_correction = lambda: False
            pop.update_from_player()
            self.assertTrue(pop.pitch_cb.isHidden())
        finally:
            pop.close()
            pop.deleteLater()
            p.deleteLater()
            app.processEvents()

    def test_taskbar_mini_width_64px_and_horizontal_drag_offset(self):
        from taskbar_backends import clamp_taskbar_sizing_rect, clamp_taskbar_drag_x, compute_taskbar_offset_x
        from hud_geometry import nchittest_edge
        from config_support import migrate_config

        bar = (0, 1392, 2560, 48)
        # Shrink down to 64 px when pinned to left
        self.assertEqual(clamp_taskbar_sizing_rect((0, 1392, 40, 1440), 'left', bar, 1000, 64, 1600), (0, 1392, 64, 1440))
        # Offset inside slot [100, 900]: drag right edge
        self.assertEqual(
            clamp_taskbar_sizing_rect((300, 1392, 950, 1440), 'left', bar, 800, 64, 1600, slot_bounds_phys=(100, 900), orig_lr=(300, 500)),
            (300, 1392, 900, 1440),
        )
        # Offset inside slot [100, 900]: drag left edge
        self.assertEqual(
            clamp_taskbar_sizing_rect((50, 1392, 500, 1440), 'left', bar, 800, 64, 1600, slot_bounds_phys=(100, 900), orig_lr=(300, 500)),
            (100, 1392, 500, 1440),
        )
        # Horizontal drag clamped strictly inside free gap (100..900, width 200)
        self.assertEqual(clamp_taskbar_drag_x(20, 200, (100, 1392, 800, 48)), 100)
        self.assertEqual(clamp_taskbar_drag_x(820, 200, (100, 1392, 800, 48)), 700)
        self.assertEqual(compute_taskbar_offset_x(340, 200, (100, 1392, 800, 48), 'left'), 240)
        self.assertEqual(compute_taskbar_offset_x(340, 200, (100, 1392, 800, 48), 'right'), 360)
        # Both X resize handles enabled when offset > 0
        self.assertEqual(nchittest_edge(3, 24, 200, 48, taskbar_side='left', allow_both_x=True), (10, 'left'))
        self.assertEqual(nchittest_edge(195, 24, 200, 48, taskbar_side='left', allow_both_x=True), (11, 'right'))
        # Config migration preserves 64 px and offset_x
        cfg, _ = migrate_config(
            {'taskbar_widget_width': 64, 'taskbar_widget_offset_x': 240},
            {'config_version': 2, 'taskbar_widget_width': 420, 'taskbar_widget_offset_x': 0},
        )
        self.assertEqual((cfg['taskbar_widget_width'], cfg['taskbar_widget_offset_x']), (64, 240))

    def test_taskbar_tick_rolling_grace_prevents_fallback_on_slow_uia_and_resume(self):
        import ast
        from taskbar_widget import Bar, SlotPolicy
        tree = ast.parse((ROOT / 'nathud.pyw').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NatHUDWindow')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_taskbar_widget_tick')
        bar = Bar(200, 999, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        mon = NS(name=lambda: bar.device, geometry=lambda: bar.monitor, devicePixelRatio=lambda: 1.0)
        slot = (0, 1392, 730, 48)
        clock = [100.0]
        allowed_flag = [True]
        slot_result = [slot]
        ns = {
            'time': NS(monotonic=lambda: clock[0]),
            'QApplication': NS(screens=lambda: [mon]),
            'select_bar': lambda bars, n, r, d: bar,
            'logical_slot': lambda b, occ, sr, d, s, w: slot_result[0],
            'read_occupancy': Mock(),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'tick_rolling_grace_test', 'exec'), ns)
        native = NS(taskbars=lambda: [bar], taskbar_repair_allowed=lambda h: allowed_flag[0], yield_topmost=Mock(), keep_above_taskbar=Mock())
        tb = NS(active_backend='owned', apply_slot=Mock(return_value=True), detach=Mock(), suspend=Mock())
        meta = (bar, bar.monitor, 1.0, 'left', 730)
        obj = NS(
            cfg={'taskbar_widget_monitor': bar.device, 'taskbar_widget_side': 'left', 'taskbar_widget_width': 730, 'taskbar_widget_width_mode': 'fixed', 'taskbar_widget_backend': 'owned'},
            _desktop_native=native, _taskbar_backend=tb,
            _widget_job=NS(take=lambda: ((1, *meta), (99.0, ((1082, 1392, 45, 48),))), submit=Mock(return_value=True)),
            _widget_policy=SlotPolicy(),
            _widget_epoch=1, _widget_next_scan=0., _widget_suspended=False, _widget_in_slot=True,
            _widget_last_slot=(meta, slot), _widget_max_avail_w=None, _widget_grace_until=0.,
            _rect_tuple=lambda g: tuple(g), geometry=lambda: slot, setGeometry=Mock(), _widget_restore_fallback=Mock(),
        )
        # First valid scan confirms slot and sets rolling grace to now+10.0 (110.0)
        obj._widget_policy.observe((1, *meta), slot, 98.0, 99.0)
        ns['_taskbar_widget_tick'](obj, 123)
        self.assertGreaterEqual(obj._widget_grace_until, 110.0)
        # Advance beyond SlotPolicy.max_age (4.5s) while slow UIA scan is in flight
        clock[0] = 106.0
        obj._widget_job = NS(take=lambda: None, submit=Mock(return_value=True))
        ns['_taskbar_widget_tick'](obj, 123)
        obj._widget_restore_fallback.assert_not_called()
        tb.apply_slot.assert_called()
        # Brief suspend/resume must extend rolling grace and stay in slot
        clock[0] = 106.5
        allowed_flag[0] = False
        ns['_taskbar_widget_tick'](obj, 123)
        clock[0] = 107.0
        allowed_flag[0] = True
        ns['_taskbar_widget_tick'](obj, 123)
        self.assertGreaterEqual(obj._widget_grace_until, 117.0)
        obj._widget_restore_fallback.assert_not_called()
        # Real scan proving no space must still fail closed and restore fallback
        slot_result[0] = None
        clock[0] = 108.0
        obj._widget_job = NS(take=lambda: ((obj._widget_epoch, *meta), (107.9, ((0, 1392, 2560, 48),))), submit=Mock(return_value=True))
        ns['_taskbar_widget_tick'](obj, 123)
        obj._widget_restore_fallback.assert_called_once()

    def test_auto_mode_releases_stale_smtc_hold_for_youtube_chrome(self):
        import ast
        from feishin_navigation import choose_source, matches_app
        src_text = (ROOT / 'hud_state_view.py').read_text(encoding='utf-8')
        tree = ast.parse(src_text)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'HudStateView')
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_render_state_tick')
        # Extract the exact hold-release block from _render_state_tick
        start_idx = next(i for i, s in enumerate(fn.body) if isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'hold' for t in s.targets))
        end_idx = next(i for i, s in enumerate(fn.body) if isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'src' for t in s.targets))
        snippet = ast.Module(body=fn.body[start_idx:end_idx + 1], type_ignores=[])
        code = compile(snippet, 'auto_hold_test', 'exec')

        # Case 1: Chrome is actively playing while stale hold points to paused Feishin
        cleared = []
        smtc_state = {'has_session': False, 'title': '', 'app_id': '', 'is_playing': False}
        def clear_fn():
            cleared.append(True)
            smtc.selected_app_id = None
            smtc_state.update(has_session=True, title='Video', app_id='Chrome', is_playing=True)
        smtc = NS(
            selected_app_id='Feishin',
            get_available_sessions=lambda: [
                {'app_id': 'Feishin', 'is_playing': False, 'title': 'Song'},
                {'app_id': 'Chrome', 'is_playing': True, 'title': 'Video'},
            ],
            clear_selected_session=clear_fn,
            get_state=lambda: dict(smtc_state),
        )
        self_obj = NS(_auto_hold_app='Feishin', smtc=smtc)
        env = dict(
            self=self_obj, mode='auto', mpv_state={}, matches_app=matches_app,
            f_playing=False, smtc_st=dict(smtc_state), s_app='', smtc_has=False, smtc_playing=False,
            choose_source=choose_source, previous='feishin', mpv_live=False, last_play=None, now=100.0,
        )
        exec(code, env)
        self.assertTrue(cleared)
        self.assertIsNone(self_obj._auto_hold_app)
        self.assertEqual(env['src'], 'smtc')
        self.assertEqual(env['smtc_st']['app_id'], 'Chrome')

        # Case 2: Held app is paused and NO other app is playing -> preserve hold
        cleared2 = []
        smtc2_state = {'has_session': True, 'title': 'Song', 'app_id': 'Feishin', 'is_playing': False}
        smtc2 = NS(
            selected_app_id='Feishin',
            get_available_sessions=lambda: [{'app_id': 'Feishin', 'is_playing': False, 'title': 'Song'}],
            clear_selected_session=lambda: cleared2.append(True),
            get_state=lambda: dict(smtc2_state),
        )
        self_obj2 = NS(_auto_hold_app='Feishin', smtc=smtc2)
        env2 = dict(
            self=self_obj2, mode='auto', mpv_state={}, matches_app=matches_app,
            f_playing=False, smtc_st=dict(smtc2_state), s_app='Feishin', smtc_has=True, smtc_playing=False,
            choose_source=choose_source, previous='smtc', mpv_live=False, last_play=None, now=100.0,
        )
        exec(code, env2)
        self.assertFalse(cleared2)
        self.assertEqual(self_obj2._auto_hold_app, 'Feishin')
        self.assertTrue(env2['hold_matches'])

    def test_player_setup_guide_dialog_smoke_ru_en(self):
        from qt_compat.QtWidgets import QWidget, QTabWidget
        from hud_dialogs import PlayerSetupGuideDialog
        app = self._ensure_app()
        for lang in ('ru', 'en'):
            parent = QWidget()
            parent.current_lang = lang
            parent.cfg = {'language': lang, 'feishin_remote_port': 4333}
            dlg = PlayerSetupGuideDialog(parent, port=4333, initial_tab='feishin')
            tabs = dlg.findChild(QTabWidget)
            self.assertIsNotNone(tabs)
            self.assertEqual(tabs.count(), 4)
            self.assertEqual(tabs.currentIndex(), 0)
            dlg.close()
            dlg.deleteLater()
            parent.deleteLater()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
