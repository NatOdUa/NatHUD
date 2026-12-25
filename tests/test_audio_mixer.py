"""Unit and isolation tests for NatHUD optional WASAPI audio mixer."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


class MockMixerBackend:
    """In-memory mock matching WinAudioMixerBackend interface."""

    def __init__(self):
        from mixer_backend import AppAudioChannel, MixerSnapshot, PlaybackDevice
        self.devices = [
            PlaybackDevice('dev-speakers', 'Speakers (Realtek High Definition Audio)', True),
            PlaybackDevice('dev-headset', 'Headphones (G435 Wireless)', False),
            PlaybackDevice('dev-monitor', 'MSI MAG 275QF (NVIDIA High Definition Audio)', False),
        ]
        self.default_device_id = 'dev-speakers'
        self.master_volume = 80
        self.master_muted = False
        self.master_peak = 0.25
        self.apps = [
            AppAudioChannel('chrome.exe', 'Chrome', '', (100, 101), 75, False, True, 0.35, False),
            AppAudioChannel('spotify.exe', 'Spotify', '', (200,), 90, False, True, 0.68, True),
            AppAudioChannel('discord.exe', 'Discord', '', (300,), 60, True, True, 0.0, False),
            AppAudioChannel('_system', 'System Sounds', '', (0,), 50, False, False, 0.0, False),
        ]
        self.release_calls = 0
        self.snapshot_calls = 0
        self.poll_peaks_calls = 0
        self.volume_calls = []
        self.mute_calls = []
        self.device_calls = []
        self._MixerSnapshot = MixerSnapshot
        self._PlaybackDevice = PlaybackDevice

    def snapshot(self, *, include_inactive=False, include_meters=True, pinned=(), hidden=()):
        self.snapshot_calls += 1
        apps = tuple(a for a in self.apps if a.key not in set(hidden) and (include_inactive or a.active or a.key in set(pinned)))
        devs = tuple(self._PlaybackDevice(d.id, d.name, d.id == self.default_device_id) for d in self.devices)
        return self._MixerSnapshot(
            devices=devs,
            default_device_id=self.default_device_id,
            master_volume=self.master_volume,
            master_muted=self.master_muted,
            master_peak=self.master_peak,
            apps=apps,
        )

    def poll_peaks(self):
        self.poll_peaks_calls += 1
        return self.master_peak, {a.key: a.peak for a in self.apps}

    def set_master_volume(self, pct):
        self.master_volume = max(0, min(100, int(pct)))
        self.volume_calls.append(('_master', self.master_volume))
        return True

    def set_master_mute(self, muted):
        self.master_muted = bool(muted)
        self.mute_calls.append(('_master', self.master_muted))
        return True

    def set_app_volume(self, key, pct):
        self.volume_calls.append((key, int(pct)))
        return True

    def set_app_mute(self, key, muted):
        self.mute_calls.append((key, bool(muted)))
        return True

    def set_default_device(self, device_id):
        self.default_device_id = device_id
        self.device_calls.append(device_id)
        return True

    def cycle_device(self, hidden_ids=()):
        from mixer_backend import next_playback_device_id
        nxt = next_playback_device_id(self.devices, self.default_device_id, hidden_ids)
        if not nxt:
            return None
        self.default_device_id = nxt
        for d in self.devices:
            if d.id == nxt:
                return d
        return None

    def release(self):
        self.release_calls += 1


class TestMixerBackendPure(unittest.TestCase):
    def test_clamp_percent_and_friendly_names(self):
        from mixer_backend import clamp_percent, friendly_app_name
        self.assertEqual(clamp_percent(-10), 0)
        self.assertEqual(clamp_percent(142.6), 100)
        self.assertEqual(clamp_percent(float('nan')), 0)
        self.assertEqual(clamp_percent('invalid'), 0)
        self.assertEqual(friendly_app_name('chrome.exe'), 'Chrome')
        self.assertEqual(friendly_app_name('_system'), 'System Sounds')
        self.assertEqual(friendly_app_name('my_game.exe'), 'My Game')

    def test_group_audio_sessions_collapses_processes_and_respects_filters(self):
        from mixer_backend import group_audio_sessions
        raw = [
            {'pid': 10, 'exe_name': 'chrome.exe', 'volume': 60, 'muted': False, 'active': True, 'peak': 0.2},
            {'pid': 11, 'exe_name': 'chrome.exe', 'volume': 80, 'muted': False, 'active': False, 'peak': 0.4},
            {'pid': 20, 'exe_name': 'discord.exe', 'volume': 50, 'muted': True, 'active': False, 'peak': 0.0},
            {'pid': 30, 'exe_name': 'vlc.exe', 'volume': 90, 'muted': False, 'active': True, 'peak': 0.5},
            {'pid': 0, 'exe_name': '', 'display_name': 'System Sounds', 'volume': 40, 'muted': False, 'active': False, 'peak': 0.0},
        ]
        # Default: only active + pinned, respecting hidden
        grouped = group_audio_sessions(raw, include_inactive=False, pinned=['discord.exe'], hidden=['vlc.exe'])
        keys = [c.key for c in grouped]
        self.assertEqual(keys, ['discord.exe', 'chrome.exe'])
        chrome = next(c for c in grouped if c.key == 'chrome.exe')
        self.assertEqual(chrome.pids, (10, 11))
        self.assertTrue(chrome.active)
        self.assertAlmostEqual(chrome.peak, 0.4)
        # Include inactive surfaces system sounds too
        grouped_all = group_audio_sessions(raw, include_inactive=True)
        self.assertIn('_system', [c.key for c in grouped_all])

    def test_next_playback_device_id_skips_hidden_and_handles_single(self):
        from mixer_backend import PlaybackDevice, next_playback_device_id
        devs = (
            PlaybackDevice('a', 'A', True),
            PlaybackDevice('b', 'B', False),
            PlaybackDevice('c', 'C', False),
        )
        self.assertEqual(next_playback_device_id(devs, 'a'), 'b')
        self.assertEqual(next_playback_device_id(devs, 'a', hidden_ids=('b',)), 'c')
        self.assertEqual(next_playback_device_id(devs, 'c', hidden_ids=('b',)), 'a')
        # When all alternatives are hidden, falls back to all devices
        self.assertEqual(next_playback_device_id(devs, 'a', hidden_ids=('b', 'c')), 'b')
        self.assertIsNone(next_playback_device_id((devs[0],), 'a'))


class TestMixerWidgetPresets(unittest.TestCase):
    def _make_controller(self, preset='flyout'):
        persisted = {'count': 0}
        def _persist():
            persisted['count'] += 1
        ctrl = NS(
            cfg={
                'audio_mixer_enabled': True,
                'mixer_preset': preset,
                'mixer_show_inactive': False,
                'mixer_show_meters': True,
                'mixer_pinned_apps': ['spotify.exe'],
                'mixer_hidden_apps': [],
                'mixer_hidden_devices': [],
                'mixer_detached_pos': None,
                'language': 'ru',
                'vol_step': 5,
                'theme': 'tokyo_night',
            },
            _persist_settings=_persist,
            _persisted=persisted,
            geometry=lambda: __import__('qt_compat.QtCore', fromlist=['QRect']).QRect(100, 100, 340, 95),
            isVisible=lambda: True,
            screen=lambda: None,
            _taskbar_widget_active=lambda: False,
        )
        return ctrl

    def test_all_five_presets_render_switch_and_release_on_hide(self):
        from qt_compat.QtWidgets import QApplication, QPushButton
        from hud_mixer_popover import AudioMixerWidget
        from mixer_backend import MIXER_PRESETS
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        backend = MockMixerBackend()
        w = AudioMixerWidget(ctrl, backend=backend)
        w._owns_backend = True
        try:
            w.show_smart()
            app.processEvents()
            header_btns = set(w._preset_btns.values()) | {w.btn_inactive, w.btn_pin, w.btn_more, w.btn_close}
            for preset in MIXER_PRESETS:
                w.set_preset(preset)
                w.refresh_from_backend()
                app.processEvents()
                self.assertEqual(ctrl.cfg['mixer_preset'], preset)
                self.assertIn('_master', w._controls)
                self.assertIn('chrome.exe', w._controls)
                close_right = w.btn_close.mapTo(w, w.btn_close.rect().topRight()).x()
                self.assertLessEqual(close_right, w.rect().right(), f'Header clipped in preset {preset}: {close_right} > {w.rect().right()}')
                if preset == 'strip':
                    ghosts = [b for b in w._card.findChildren(QPushButton) if b not in header_btns and b.isVisible()]
                    self.assertEqual(ghosts, [], f'Leftover buttons in strip after gamebar: {[b.text() for b in ghosts]}')
            self.assertTrue(w._poll_timer.isActive())
            # Detach persists position
            w.move(240, 180)
            w._toggle_detached(True)
            self.assertTrue(w._detached)
            self.assertEqual(ctrl.cfg['mixer_detached_pos'], [w.x(), w.y()])
            self.assertGreaterEqual(ctrl._persisted['count'], 1)
            # Volume/mute calls hit backend
            w._set_volume('_master', 66)
            w._set_mute('chrome.exe', True)
            self.assertIn(('_master', 66), backend.volume_calls)
            self.assertIn(('chrome.exe', True), backend.mute_calls)
            # Hide stops poll timer and releases COM backend
            before_release = backend.release_calls
            w.hide()
            app.processEvents()
            self.assertFalse(w._poll_timer.isActive())
            self.assertGreater(backend.release_calls, before_release)
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_enable_then_disable_tears_down_mixer_window(self):
        from qt_compat.QtWidgets import QApplication
        from hud_actions import set_audio_mixer_enabled, toggle_audio_mixer, teardown_audio_mixer
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        ctrl.cfg['audio_mixer_enabled'] = False
        ctrl._audio_mixer_win = None
        saved = {'n': 0}
        ctrl._save_cfg = lambda _cfg=None: saved.__setitem__('n', saved['n'] + 1)
        ctrl._apply_layout = lambda: None
        ctrl.toast_fn = lambda _msg: None
        # When disabled, toggle_audio_mixer is a no-op
        toggle_audio_mixer(ctrl)
        self.assertIsNone(ctrl._audio_mixer_win)
        # Enable and attach a mock mixer window directly (no real WASAPI needed)
        set_audio_mixer_enabled(ctrl, True, ctrl._save_cfg)
        self.assertTrue(ctrl.cfg['audio_mixer_enabled'])
        from hud_mixer_popover import AudioMixerWidget
        backend = MockMixerBackend()
        win = AudioMixerWidget(ctrl, backend=backend)
        win._owns_backend = True
        ctrl._audio_mixer_win = win
        win.show_smart()
        app.processEvents()
        self.assertTrue(win._poll_timer.isActive())
        # Disable tears down window, stops timer, releases backend
        set_audio_mixer_enabled(ctrl, False, ctrl._save_cfg)
        app.processEvents()
        self.assertFalse(ctrl.cfg['audio_mixer_enabled'])
        self.assertIsNone(ctrl._audio_mixer_win)
        self.assertFalse(win._poll_timer.isActive())
        self.assertGreaterEqual(backend.release_calls, 1)
        teardown_audio_mixer(ctrl)  # idempotent


    def test_console_and_flyout_whole_card_wheel_and_adaptive_resize(self):
        from qt_compat.QtCore import QPoint, QPointF, Qt
        from qt_compat.QtGui import QWheelEvent
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import AudioMixerWidget, _NanoVolumeBar
        from mixer_backend import AppAudioChannel, MixerSnapshot, PlaybackDevice

        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('console')
        backend = MockMixerBackend()
        orig_snapshot = backend.snapshot
        def _rich_snapshot(**kw):
            apps = tuple(
                AppAudioChannel(
                    key=f'app{i}.exe', name=f'Application Long Name {i}',
                    exe_path=f'C:\\Apps\\app{i}.exe', pids=(100 + i,),
                    volume=40 + i, muted=False, active=True, peak=0.25, pinned=(i == 0),
                )
                for i in range(8)
            )
            return MixerSnapshot(
                devices=(PlaybackDevice('dev1', 'Speakers (Realtek)', True), PlaybackDevice('dev2', 'Headphones (USB)', False)),
                default_device_id='dev1',
                master_volume=50,
                master_muted=False,
                master_peak=0.3,
                apps=apps,
            )
        backend.snapshot = _rich_snapshot

        def _wheel(widget, dy, mods=Qt.KeyboardModifier.NoModifier):
            ev = QWheelEvent(
                QPointF(10, 10),
                QPointF(widget.mapToGlobal(QPoint(10, 10))),
                QPoint(0, 0),
                QPoint(0, dy),
                Qt.MouseButton.NoButton,
                mods,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            QApplication.sendEvent(widget, ev)

        w = AudioMixerWidget(ctrl, backend=backend)
        try:
            w.show_smart()
            app.processEvents()

            for preset in ('console', 'flyout', 'gamebar'):
                w.set_preset(preset)
                w.refresh_from_backend()
                app.processEvents()
                backend.volume_calls.clear()
                card = w._controls['app0.exe']['card']
                _wheel(card, 120)
                app.processEvents()
                self.assertIn(('app0.exe', 45), backend.volume_calls, f'Whole-card wheel failed in {preset}')

            w.set_preset('console')
            w.refresh_from_backend()
            app.processEvents()
            before_op = ctrl.cfg.get('mixer_opacity', 0.96)
            _wheel(w._controls['app0.exe']['card'], -120, Qt.KeyboardModifier.ControlModifier)
            app.processEvents()
            self.assertLess(ctrl.cfg['mixer_opacity'], before_op)

            w.resize(360, 300)
            app.processEvents()
            col_small = w._controls['_master']['card']
            fader_small = w._controls['_master']['slider']
            sw, sh, fh_small = col_small.width(), col_small.height(), fader_small.height()
            w.resize(900, 620)
            app.processEvents()
            col_big = w._controls['_master']['card']
            fader_big = w._controls['_master']['slider']
            self.assertGreater(col_big.width(), sw + 10)
            self.assertGreater(col_big.height(), sh + 150)
            self.assertGreater(fader_big.height(), fh_small + 150)

            w.set_preset('gamebar')
            w.refresh_from_backend()
            app.processEvents()
            w.resize(460, 320)
            app.processEvents()
            self.assertEqual(w._gamebar_cols, 2)
            w.resize(740, 340)
            app.processEvents()
            self.assertGreaterEqual(w._gamebar_cols, 3)

            w.set_preset('strip')
            w.refresh_from_backend()
            app.processEvents()
            pills = [x for x in w._card.findChildren(_NanoVolumeBar) if x.key.startswith('app')]
            self.assertEqual(len(pills), 8)
        finally:
            backend.snapshot = orig_snapshot
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_wheel_slider_click_and_value_changed_updates_backend(self):
        from qt_compat.QtCore import QEvent, QPointF, Qt
        from qt_compat.QtGui import QMouseEvent
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import AudioMixerWidget
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        backend = MockMixerBackend()
        w = AudioMixerWidget(ctrl, backend=backend)
        try:
            w.refresh_from_backend()
            app.processEvents()
            # Horizontal slider valueChanged (e.g. keyboard)
            msl = w._controls['_master']['slider']
            msl.resize(200, 20)
            msl.setValue(42)
            self.assertIn(('_master', 42), backend.volume_calls)
            # Horizontal click-to-jump at 75%
            backend.volume_calls.clear()
            ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(150.0, 10.0), QPointF(150.0, 10.0), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            msl.mousePressEvent(ev)
            self.assertIn(('_master', 75), backend.volume_calls)
            # Vertical console slider click-to-jump at 25% from top (= 75%)
            w.set_preset('console')
            app.processEvents()
            backend.volume_calls.clear()
            csl = w._controls['chrome.exe']['slider']
            y_q = csl.height() * 0.60
            ev_v = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10.0, y_q), QPointF(10.0, y_q), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            csl.mousePressEvent(ev_v)
            self.assertIn(('chrome.exe', 40), backend.volume_calls)
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_nano_bar_right_click_preserves_app_context_menu(self):
        from qt_compat.QtCore import QEvent, QPointF, Qt
        from qt_compat.QtGui import QMouseEvent
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import _NanoVolumeBar
        app = QApplication.instance() or QApplication([])
        mutes = []
        app_bar = _NanoVolumeBar('chrome.exe', 'Chrome', 50, False, 0.2, False, {}, lambda _k, _v: None, lambda k, m: mutes.append((k, m)), lambda: 5)
        rc = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10.0, 10.0), QPointF(10.0, 10.0), Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
        app_bar.mousePressEvent(rc)
        self.assertEqual(mutes, [], 'Right-click on app pill must not mute before context menu')
        mc = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10.0, 10.0), QPointF(10.0, 10.0), Qt.MouseButton.MiddleButton, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier)
        app_bar.mousePressEvent(mc)
        self.assertEqual(mutes, [('chrome.exe', True)])
        # Right-click on master DOES mute
        mutes.clear()
        master_bar = _NanoVolumeBar('_master', 'Master', 80, False, 0.2, True, {}, lambda _k, _v: None, lambda k, m: mutes.append((k, m)), lambda: 5)
        master_bar.mousePressEvent(rc)
        self.assertEqual(mutes, [('_master', True)])

    def test_detached_pin_persists_across_recreate_and_clears_on_unpin(self):
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import AudioMixerWidget
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        ctrl.cfg['mixer_detached_pos'] = [120, 140]
        w = AudioMixerWidget(ctrl, backend=MockMixerBackend())
        try:
            self.assertTrue(w._detached)
            self.assertTrue(w.btn_pin.isChecked())
            w._toggle_detached(False)
            self.assertFalse(w._detached)
            self.assertIsNone(ctrl.cfg['mixer_detached_pos'])
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_live_tray_menu_visibility_sync_and_close_locale(self):
        import json, tempfile
        import nathud as nh
        import ui_locale
        from qt_compat.QtWidgets import QApplication
        # Verify 'Закрыть' across all 12 languages
        self.assertEqual(ui_locale.translate_text('Закрыть', 'en', {}), 'Close')
        for code in ui_locale.LANGUAGE_CODES:
            self.assertTrue(bool(ui_locale.translate_text('Закрыть', code, {}).strip()), f'Empty translation for {code}')
        app = QApplication.instance() or QApplication([])
        old_cfg = nh.CONFIG_PATH
        old_writer = getattr(nh, '_config_writer', None)
        with tempfile.TemporaryDirectory() as td:
            cf = os.path.join(td, 'config.json')
            with open(cf, 'w', encoding='utf-8') as f:
                json.dump({'audio_mixer_enabled': False, 'browser_bridge_enabled': False, 'taskbar_overlay': False}, f)
            nh.CONFIG_PATH = cf
            nh._config_writer = nh.ConfigWriter(cf)
            win = nh.NatHUDWindow()
            try:
                self.assertFalse(win._tray_mixer_act.isVisible())
                self.assertFalse(win._tray_device_act.isVisible())
                win._set_audio_mixer_enabled(True)
                self.assertTrue(win._tray_mixer_act.isVisible())
                self.assertTrue(win._tray_device_act.isVisible())
                win._set_audio_mixer_enabled(False)
                self.assertFalse(win._tray_mixer_act.isVisible())
                self.assertFalse(win._tray_device_act.isVisible())
            finally:
                win._on_app_about_to_quit()
                nh._config_writer.close()
                nh.CONFIG_PATH = old_cfg
                nh._config_writer = old_writer

    def test_config_support_sanitizes_corrupted_mixer_fields(self):
        import config_support, nathud as nh
        bad = {
            'mixer_preset': 'nonexistent',
            'mixer_opacity': 0.05,
            'mixer_sizes': {'flyout': [50, 9999], 'bad_preset': [300, 300], 'console': 'oops', 'compact': [280, 320]},
            'mixer_detached_pos': ['bad', None],
            'mixer_pinned_apps': [123, None, '  chrome.exe  ', {}],
            'mixer_hidden_apps': [{}],
            'mixer_hidden_devices': [None, 'dev1', ''],
        }
        norm = config_support.normalize_config(bad, nh.DEFAULT_CONFIG)
        self.assertEqual(norm['mixer_preset'], 'flyout')
        self.assertAlmostEqual(norm['mixer_opacity'], 0.30)
        self.assertEqual(norm['mixer_sizes'], {'flyout': [220, 1200], 'compact': [280, 320]})
        self.assertIsNone(norm['mixer_detached_pos'])
        self.assertEqual(norm['mixer_pinned_apps'], ['chrome.exe'])
        self.assertEqual(norm['mixer_hidden_apps'], [])
        self.assertEqual(norm['mixer_hidden_devices'], ['dev1'])

    def test_meter_ballistics_and_poll_peaks_fast_path(self):
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import AudioMixerWidget
        from mixer_backend import step_meter_ballistics
        # Attack jumps quickly toward peak; decay falls gently and reaches exact 0.0 silence floor
        up = step_meter_ballistics(0.0, 1.0)
        self.assertGreater(up, 0.5)
        self.assertLess(up, 1.0)
        down = step_meter_ballistics(up, 0.0)
        self.assertGreater(down, 0.0)
        self.assertLess(down, up)
        v = 0.2
        for _ in range(40):
            v = step_meter_ballistics(v, 0.0)
        self.assertEqual(v, 0.0)

        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        backend = MockMixerBackend()
        w = AudioMixerWidget(ctrl, backend=backend)
        try:
            w.show_smart()
            app.processEvents()
            self.assertTrue(w._meter_timer.isActive())
            self.assertEqual(w._poll_timer.interval(), 700)
            self.assertEqual(w._meter_timer.interval(), 33)
            snaps_before = backend.snapshot_calls
            backend.master_peak = 0.95
            w._poll_meters()
            # Fast meter tick MUST NOT call full snapshot()
            self.assertEqual(backend.snapshot_calls, snaps_before)
            self.assertGreater(backend.poll_peaks_calls, 0)
            self.assertAlmostEqual(w._controls['_master']['meter']._target_peak, 0.95)
            # Turning off meters stops meter timer
            ctrl.cfg['mixer_show_meters'] = False
            w._sync_meter_timer()
            self.assertFalse(w._meter_timer.isActive())
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_mixer_opacity_ctrl_wheel_and_free_resize_persistence(self):
        from qt_compat.QtCore import QPoint, QPointF, Qt
        from qt_compat.QtGui import QWheelEvent
        from qt_compat.QtWidgets import QApplication
        from hud_mixer_popover import AudioMixerWidget
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        ctrl.cfg['mixer_opacity'] = 0.90
        ctrl.cfg['mixer_sizes'] = {}
        ctrl.cfg['wheel_opacity_step'] = 5
        backend = MockMixerBackend()
        w = AudioMixerWidget(ctrl, backend=backend)
        try:
            w.show_smart()
            app.processEvents()
            # Free resize (not locked with setFixedSize)
            self.assertLess(w.minimumWidth(), w.maximumWidth())
            self.assertLess(w.minimumHeight(), w.maximumHeight())
            def_w, def_h = w.width(), w.height()
            w.resize(412, 380)
            app.processEvents()
            self.assertEqual(ctrl.cfg['mixer_sizes'].get('flyout'), [412, 380])
            # Switching away and back restores saved flyout size
            w.set_preset('console')
            w.set_preset('flyout')
            app.processEvents()
            self.assertEqual((w.width(), w.height()), (412, 380))
            # Reset clears saved size and returns to default
            w.reset_current_size()
            app.processEvents()
            self.assertNotIn('flyout', ctrl.cfg['mixer_sizes'])
            self.assertEqual((w.width(), w.height()), (def_w, def_h))

            # Ctrl+Wheel is ignored by _WheelSlider and _NanoVolumeBar so AudioMixerWidget adjusts opacity
            msl = w._controls['_master']['slider']
            we_down = QWheelEvent(
                QPointF(10, 5), QPointF(10, 5), QPoint(0, 0), QPoint(0, -120),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False,
            )
            msl.wheelEvent(we_down)
            self.assertFalse(we_down.isAccepted())
            w.wheelEvent(we_down)
            self.assertAlmostEqual(ctrl.cfg['mixer_opacity'], 0.85, places=2)
            self.assertAlmostEqual(w.windowOpacity(), 0.85, places=2)

            w.set_preset('compact')
            app.processEvents()
            nb = w._controls['_master']['nano']
            we_up = QWheelEvent(
                QPointF(10, 5), QPointF(10, 5), QPoint(0, 0), QPoint(0, 120),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False,
            )
            nb.wheelEvent(we_up)
            self.assertFalse(we_up.isAccepted())
            w.wheelEvent(we_up)
            self.assertAlmostEqual(ctrl.cfg['mixer_opacity'], 0.90, places=2)
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()

    def test_one_click_disable_from_mixer_menu_helper(self):
        from qt_compat.QtWidgets import QApplication
        from hud_actions import disable_audio_mixer, set_audio_mixer_enabled
        from hud_mixer_popover import AudioMixerWidget
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('flyout')
        toasts = []
        ctrl._show_toast = toasts.append
        ctrl._set_audio_mixer_enabled = lambda v: set_audio_mixer_enabled(ctrl, v, lambda _c=None: None)
        backend = MockMixerBackend()
        w = AudioMixerWidget(ctrl, backend=backend)
        w._owns_backend = True
        ctrl._audio_mixer_win = w
        w.show_smart()
        app.processEvents()
        disable_audio_mixer(ctrl)
        app.processEvents()
        self.assertFalse(ctrl.cfg['audio_mixer_enabled'])
        self.assertIsNone(ctrl._audio_mixer_win)
        self.assertFalse(w._meter_timer.isActive())
        self.assertTrue(any('Микшер отключён' in t for t in toasts))

    def test_compact_preset_scrolls_cleanly_with_14_apps(self):
        from qt_compat.QtWidgets import QApplication, QScrollArea
        from hud_mixer_popover import AudioMixerWidget
        from mixer_backend import AppAudioChannel
        app = QApplication.instance() or QApplication([])
        ctrl = self._make_controller('compact')
        backend = MockMixerBackend()
        backend.apps = [
            AppAudioChannel(f'app{i}.exe', f'App {i}', '', (i + 1,), (i * 7) % 100, False, True, 0.2, False)
            for i in range(14)
        ]
        w = AudioMixerWidget(ctrl, backend=backend)
        try:
            w.refresh_from_backend()
            w.show()
            app.processEvents()
            self.assertLessEqual(w.height(), 390)
            sa = w._body_host.findChild(QScrollArea)
            self.assertIsNotNone(sa)
            self.assertGreater(sa.verticalScrollBar().maximum(), 0)
            for key, ctrl_map in w._controls.items():
                wd = ctrl_map.get('nano')
                self.assertIsNotNone(wd, f'missing nano bar for {key}')
                self.assertGreaterEqual(wd.height(), 24)
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()


class TestKillSwitchSubprocessIsolation(unittest.TestCase):
    def test_disabled_mixer_never_imports_mixer_modules(self):
        """Fresh Python process with audio_mixer_enabled=False must not import mixer modules."""
        code = r"""
import os, sys, json, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, %r)
from hud_ux import strip_extras
import hud_actions
import nathud as nh
from qt_compat.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory() as td:
    cfg_file = os.path.join(td, 'config.json')
    with open(cfg_file, 'w', encoding='utf-8') as f:
        json.dump({
            'audio_mixer_enabled': False,
            'btn_visible_mixer': True,
            'browser_bridge_enabled': False,
            'taskbar_overlay': False,
        }, f)
    nh.CONFIG_PATH = cfg_file
    nh._config_writer = nh.ConfigWriter(cfg_file)
    win = nh.NatHUDWindow()
    try:
        assert win.cfg.get('audio_mixer_enabled') is False
        assert win._layout_cfg().get('btn_visible_mixer') is False
        assert 'mixer' not in strip_extras(420, 48, win._layout_cfg())
        win._toggle_audio_mixer()
        win._cycle_audio_device()
        assert 'mixer_backend' not in sys.modules, 'mixer_backend was imported while disabled!'
        assert 'hud_mixer_popover' not in sys.modules, 'hud_mixer_popover was imported while disabled!'
        print('KILL_SWITCH_ISOLATION=PASS')
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
""" % (str(ROOT),)
        env = dict(os.environ)
        env['QT_QPA_PLATFORM'] = 'offscreen'
        proc = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(proc.returncode, 0, msg=f'STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}')
        self.assertIn('KILL_SWITCH_ISOLATION=PASS', proc.stdout)

    def test_default_enabled_mixer_still_lazy_until_opened(self):
        """Fresh Python process with default audio_mixer_enabled=True must NOT import mixer modules on startup."""
        code = r"""
import os, sys, json, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, %r)
import nathud as nh
from qt_compat.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory() as td:
    cfg_file = os.path.join(td, 'config.json')
    with open(cfg_file, 'w', encoding='utf-8') as f:
        json.dump({
            'browser_bridge_enabled': False,
            'taskbar_overlay': False,
        }, f)
    nh.CONFIG_PATH = cfg_file
    nh._config_writer = nh.ConfigWriter(cfg_file)
    win = nh.NatHUDWindow()
    try:
        assert nh.DEFAULT_CONFIG['audio_mixer_enabled'] is True
        assert win.cfg.get('audio_mixer_enabled') is True
        assert win._layout_cfg().get('btn_visible_mixer') is True
        assert 'mixer_backend' not in sys.modules, 'mixer_backend imported eagerly on startup!'
        assert 'hud_mixer_popover' not in sys.modules, 'hud_mixer_popover imported eagerly on startup!'
        print('DEFAULT_ON_LAZY=PASS')
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
""" % (str(ROOT),)
        env = dict(os.environ)
        env['QT_QPA_PLATFORM'] = 'offscreen'
        proc = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(proc.returncode, 0, msg=f'STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}')
        self.assertIn('DEFAULT_ON_LAZY=PASS', proc.stdout)


if __name__ == '__main__':
    unittest.main()
