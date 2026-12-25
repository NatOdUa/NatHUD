"""Tests for NatHUD v2.29.0 extras: Share Codes, Sleep Timer Fade, Auto-Ducking & Lazy Isolation."""
from __future__ import annotations

import base64
from pathlib import Path
import subprocess
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config_support import migrate_config
from hud_extras import (
    DEFAULT_VOICE_APPS,
    SHARE_PREFIX,
    decode_share_code,
    ducked_volume,
    encode_share_code,
    evaluate_ducking_state,
    fade_volume_level,
)
from hud_theme import DEFAULT_CUSTOM_THEME
from mixer_backend import AppAudioChannel


class TestV229Extras(unittest.TestCase):
    def test_share_code_theme_roundtrip_and_security(self):
        code = encode_share_code('theme', DEFAULT_CUSTOM_THEME)
        self.assertTrue(code.startswith(SHARE_PREFIX))
        kind, data = decode_share_code(code)
        self.assertEqual(kind, 'theme')
        self.assertEqual(data['accent'], DEFAULT_CUSTOM_THEME['accent'].lower())

        # Reject invalid prefix / base64
        with self.assertRaises(ValueError):
            decode_share_code('OTHER:abc')
        with self.assertRaises(ValueError):
            decode_share_code('NATHUD1:!!!notbase64!!!')

        # Reject QSS-injection color value
        evil = dict(DEFAULT_CUSTOM_THEME)
        evil['accent'] = 'red; background:url(http://x)'
        with self.assertRaises(ValueError):
            encode_share_code('theme', evil)

        # Reject oversized payload / forged evil hex on decode
        raw = b'{"v":1,"k":"theme","d":{"name":"x","bg":"nothex"}}'
        forged = SHARE_PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode('ascii').rstrip('=')
        with self.assertRaises(ValueError):
            decode_share_code(forged)

        # Layout roundtrip
        lcode = encode_share_code('layout', {'blocks': ['cover', 'title', 'controls'], 'w': 320, 'h': 90})
        lk, ld = decode_share_code(lcode)
        self.assertEqual(lk, 'layout')
        self.assertEqual(ld['w'], 320)

    def test_sleep_timer_fade_volume(self):
        self.assertEqual(fade_volume_level(80, 60.0, 30.0), 80)
        self.assertEqual(fade_volume_level(80, 30.0, 30.0), 80)
        self.assertEqual(fade_volume_level(80, 15.0, 30.0), 40)
        self.assertEqual(fade_volume_level(80, 0.0, 30.0), 0)
        self.assertEqual(fade_volume_level(80, -5.0, 30.0), 0)

    def test_auto_ducking_policy_and_volume(self):
        def ch(key, active=True, muted=False, peak=0.1, vol=80):
            return AppAudioChannel(key=key, name=key, exe_path='', pids=(1,), volume=vol, muted=muted, active=active, peak=peak)

        self.assertTrue(evaluate_ducking_state([ch('Discord.exe', peak=0.08)], DEFAULT_VOICE_APPS, 0.03))
        self.assertFalse(evaluate_ducking_state([ch('Discord.exe', muted=True, peak=0.2)], DEFAULT_VOICE_APPS, 0.03))
        self.assertFalse(evaluate_ducking_state([ch('Discord.exe', active=False, peak=0.2)], DEFAULT_VOICE_APPS, 0.03))
        self.assertFalse(evaluate_ducking_state([ch('Discord.exe', peak=0.01)], DEFAULT_VOICE_APPS, 0.03))
        self.assertFalse(evaluate_ducking_state([ch('chrome.exe', peak=0.9)], DEFAULT_VOICE_APPS, 0.03))

        self.assertEqual(ducked_volume(80, 50), 40)
        self.assertEqual(ducked_volume(80, 99), 12)  # clamped to 85% reduction
        self.assertEqual(ducked_volume(10, 80), 5)   # minimum floor 5%
        self.assertEqual(ducked_volume(0, 50), 0)

    def test_config_migration_auto_ducking(self):
        defaults = {'auto_ducking_enabled': False, 'auto_ducking_percent': 50, 'w': 340, 'h': 95, 'opacity': 0.95}
        cfg, changed = migrate_config({'auto_ducking_enabled': True, 'auto_ducking_percent': 200}, defaults)
        self.assertTrue(changed)
        self.assertTrue(cfg['auto_ducking_enabled'])
        self.assertEqual(cfg['auto_ducking_percent'], 85)

    def test_hud_extras_does_not_import_mixer_backend(self):
        code = "import sys; sys.path.insert(0, r'%s'); import hud_extras; assert 'mixer_backend' not in sys.modules" % str(ROOT)
        proc = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

    def test_sleep_timer_dedup_and_dynamic_submenu(self):
        import time
        from qt_compat.QtWidgets import QApplication, QMenu, QWidget
        from hud_actions import build_sleep_timer_submenu
        from hud_extras import SleepTimerController

        app = QApplication.instance() or QApplication([])
        _ = app

        class _FakeSlider:
            def value(self):
                return 80

        class _FakeHud(QWidget):
            def __init__(self):
                super().__init__()
                self.vol_slider = _FakeSlider()
                self.vols = []
                self.toasts = []
                self.paused = 0
                self.current_theme = {}
                self.ui = lambda s: s

            def _set_volume_universal(self, v):
                self.vols.append(v)

            def _show_toast(self, msg):
                self.toasts.append(msg)

            def _toggle_play_pause(self):
                self.paused += 1

        hud = _FakeHud()
        ctrl = SleepTimerController(hud)
        hud._sleep_timer_ctrl = ctrl

        parent = QMenu()
        sub = build_sleep_timer_submenu(hud, parent)
        self.assertEqual(len([a for a in sub.actions() if not a.isSeparator()]), 4)

        ctrl.start(15, fade_sec=30)
        self.assertTrue(ctrl.is_active())
        self.assertTrue(any('15' in t for t in hud.toasts))

        # Trigger aboutToShow to verify Cancel action appears dynamically
        sub.aboutToShow.emit()
        texts = [a.text() for a in sub.actions() if not a.isSeparator()]
        self.assertEqual(len(texts), 5)
        self.assertTrue(any('Отменить таймер' in t for t in texts))

        # Verify fade deduplicates repeated rounded volume writes
        ctrl._end_ts = time.monotonic() + 15.0
        ctrl._start_vol = None
        ctrl._last_sent_vol = None
        ctrl._tick()
        first_len = len(hud.vols)
        self.assertEqual(first_len, 1)
        # Immediate second tick yields same rounded integer -> no redundant write
        ctrl._tick()
        self.assertEqual(len(hud.vols), first_len)

        ctrl.cancel(restore_volume=True)
        self.assertFalse(ctrl.is_active())
        self.assertEqual(hud.vols[-1], 80)

        sub.aboutToShow.emit()
        self.assertEqual(len([a for a in sub.actions() if not a.isSeparator()]), 4)
        hud.deleteLater()


if __name__ == '__main__':
    unittest.main()
