"""Tests for v3.0 polish features: VLC 1-click autoconnect, onboarding wizard, browser popover."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vlc_autoconnect import configure_vlc_http, connect_vlc_one_click


class VlcAutoconnectTests(unittest.TestCase):
    def test_configure_vlc_http_creates_and_updates_with_backup(self):
        with tempfile.TemporaryDirectory() as td:
            rc = Path(td) / 'vlcrc'
            res1 = configure_vlc_http(vlcrc_path=rc, port=8123, password='secret1')
            self.assertIsNone(res1['backup'])
            txt1 = rc.read_text(encoding='utf-8')
            self.assertIn('extraintf=http', txt1)
            self.assertIn('http-host=127.0.0.1', txt1)
            self.assertIn('http-port=8123', txt1)
            self.assertIn('http-password=secret1', txt1)

            rc.write_text('#extraintf=\n#http-port=8080\nfoo=bar\n', encoding='utf-8')
            res2 = configure_vlc_http(vlcrc_path=rc, port=8124, password='secret2')
            self.assertIsNotNone(res2['backup'])
            self.assertTrue(Path(res2['backup']).exists())
            txt2 = rc.read_text(encoding='utf-8')
            self.assertIn('foo=bar', txt2)
            self.assertIn('extraintf=http', txt2)
            self.assertIn('http-port=8124', txt2)
            self.assertIn('http-password=secret2', txt2)

    def test_configure_vlc_http_rejects_bad_port(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                configure_vlc_http(vlcrc_path=Path(td) / 'vlcrc', port=80)

    def test_connect_vlc_one_click_registers_and_persists_device(self):
        class FakeRegistry:
            def __init__(self):
                self.items = {}
            def add_or_update(self, dev):
                self.items[dev.stable_id] = dev

        class FakeMgr:
            def __init__(self):
                self.registry = FakeRegistry()

        class FakeCtrl:
            def __init__(self):
                self.cfg = {}
                self.remote_mgr = FakeMgr()
                self.devices_saved = 0
                self.cfg_changed = 0
            def _on_remote_devices_changed(self):
                self.devices_saved += 1
            def _on_network_cfg_changed(self):
                self.cfg_changed += 1

        ctrl = FakeCtrl()
        with patch('vlc_autoconnect.configure_vlc_http', return_value={'password': 'pw', 'port': 8080}) as m_cfg, \
             patch('network_media.local_players.save_player_secret') as m_sec:
            ok, msg = connect_vlc_one_click(ctrl, port=8080)
        self.assertTrue(ok)
        self.assertIn('127.0.0.1:8080', msg)
        m_cfg.assert_called_once()
        m_sec.assert_called_once_with('vlc', '127.0.0.1', 8080, 'pw')
        self.assertTrue(ctrl.cfg['network_media_enabled'])
        self.assertIn('vlc:127.0.0.1:8080', ctrl.remote_mgr.registry.items)
        dev = ctrl.remote_mgr.registry.items['vlc:127.0.0.1:8080']
        self.assertEqual(dev.protocol, 'vlc')
        self.assertTrue(dev.is_saved)
        self.assertEqual(ctrl.devices_saved, 1)
        self.assertEqual(ctrl.cfg_changed, 1)


class V3QtSmokeTests(unittest.TestCase):
    def _make_ctrl(self, lang='en'):
        from qt_compat.QtWidgets import QWidget

        class StubCtrl(QWidget):
            def __init__(self):
                super().__init__()
                self.cfg = {}
                self.current_lang = lang
                self.current_theme_key = 'tokyo_night'
                self.autostart_calls = []
                self.persisted = 0
                self.invalidated = 0
                self.toasts = []
                self.bridge_calls = 0
            def _set_autostart(self, v): self.autostart_calls.append(bool(v))
            def _is_autostart_enabled(self): return False
            def _persist_settings(self): self.persisted += 1
            def _invalidate_local_commands(self): self.invalidated += 1
            def _show_toast(self, m): self.toasts.append(m)
            def _start_browser_bridge(self): self.bridge_calls += 1
            def apply_theme(self, key): self.current_theme_key = key
            def _set_language(self, code): self.current_lang = code
            def _set_preset_size(self, w, h, mode=None): pass

        return StubCtrl()

    def test_first_run_wizard_smoke_en_and_ru(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_onboarding import FirstRunWizard

        app = QApplication.instance() or QApplication([])
        for lang, expected_sub in (('en', 'Setup wizard'), ('ru', 'Мастер настройки')):
            ctrl = self._make_ctrl(lang)
            wiz = FirstRunWizard(ctrl)
            self.assertIn(expected_sub, wiz.windowTitle())
            wiz._on_next()
            self.assertEqual(wiz._step, 2)
            wiz._on_next()
            self.assertEqual(wiz._step, 3)
            wiz.chk_auto.setChecked(True)
            wiz._on_next()
            self.assertTrue(ctrl.cfg.get('first_run_completed'))
            self.assertEqual(ctrl.autostart_calls, [True])
            self.assertGreaterEqual(ctrl.persisted, 1)
            app.processEvents()
            ctrl.close()

    def test_first_run_wizard_skip_does_not_change_autostart(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_onboarding import FirstRunWizard

        app = QApplication.instance() or QApplication([])
        ctrl = self._make_ctrl('en')
        wiz = FirstRunWizard(ctrl)
        wiz.chk_auto.setChecked(True)
        wiz.btn_skip.click()
        self.assertTrue(ctrl.cfg.get('first_run_completed'))
        self.assertEqual(ctrl.autostart_calls, [])
        app.processEvents()
        ctrl.close()

    def test_browser_action_popover_smoke(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_action_popover import BrowserActionPopover, show_browser_hint_popover

        app = QApplication.instance() or QApplication([])
        ctrl = self._make_ctrl('ru')
        ctrl.resize(360, 60)
        ctrl.show()
        with patch.dict(os.environ, {'NATHUD_NONINTERACTIVE': '0'}):
            pop = show_browser_hint_popover(ctrl, 'Подключить браузер')
            self.assertIsInstance(pop, BrowserActionPopover)
            pop._on_mixer()
            self.assertTrue(ctrl.cfg.get('browser_mixer_fallback'))
            self.assertEqual(ctrl.invalidated, 1)
            self.assertEqual(ctrl.persisted, 1)
        with patch.dict(os.environ, {'NATHUD_NONINTERACTIVE': '1'}):
            self.assertIsNone(show_browser_hint_popover(ctrl, 'msg'))
            self.assertEqual(ctrl.toasts, ['msg'])
        app.processEvents()
        ctrl.close()


if __name__ == '__main__':
    unittest.main()
