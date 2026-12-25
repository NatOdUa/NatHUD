"""Tests for NatHUD v2.28.0 polish features: Liquid Glass, Dynamic Pill, Smart Dodge, Audio Profiles & Safe Updater."""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config_support import migrate_config
from hud_polish import (
    apply_audio_profile_to_backend,
    pill_geometry,
    rects_overlap,
    sanitize_audio_profiles,
    should_dodge_foreground,
    snapshot_to_audio_profile,
)
from hud_theme import THEMES, adapt_glass_palette, build_app_stylesheet, get_menu_stylesheet
from mixer_backend import AppAudioChannel, MixerSnapshot, PlaybackDevice
from update_checker import (
    build_rollback_updater_script,
    detect_install_mode,
    download_verified_asset,
    is_allowed_download_url,
    parse_sha256sums,
    verify_file_sha256,
)


class _FakeBackend:
    def __init__(self):
        self.calls = []
        self._snap = MixerSnapshot(
            devices=(
                PlaybackDevice(id='dev-a', name='Speakers', is_default=True),
                PlaybackDevice(id='dev-b', name='Headphones', is_default=False),
            ),
            default_device_id='dev-a',
            master_volume=70,
            master_muted=False,
            master_peak=0.0,
            apps=(
                AppAudioChannel(key='chrome.exe', name='Chrome', exe_path='', pids=(1,), volume=80, muted=False, active=True),
                AppAudioChannel(key='discord.exe', name='Discord', exe_path='', pids=(2,), volume=50, muted=False, active=True),
            ),
        )

    def snapshot(self, include_inactive=True):
        return self._snap

    def set_default_device(self, dev_id):
        self.calls.append(('device', dev_id))
        return True

    def set_master_volume(self, pct):
        self.calls.append(('master_vol', pct))

    def set_master_mute(self, muted):
        self.calls.append(('master_mute', muted))

    def set_app_volume(self, key, pct):
        self.calls.append(('app_vol', key, pct))

    def set_app_mute(self, key, muted):
        self.calls.append(('app_mute', key, muted))


class _FakeResp(io.BytesIO):
    def __init__(self, data: bytes):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class TestV228Polish(unittest.TestCase):
    def test_liquid_glass_theme_non_mutating_and_gradient(self):
        base = dict(THEMES['liquid_glass'])
        self.assertTrue(base.get('is_glass'))
        adapted = adapt_glass_palette(THEMES['liquid_glass'], (220, 60, 120))
        self.assertEqual(THEMES['liquid_glass']['accent'], base['accent'])
        self.assertNotEqual(adapted['accent'], base['accent'])
        qss = build_app_stylesheet(THEMES['liquid_glass'], ambient_rgb=(60, 180, 255), border_radius=14, border_width=1)
        self.assertIn('qlineargradient', qss)
        self.assertIn('border-radius: 14px', qss)
        mqss = get_menu_stylesheet(THEMES['liquid_glass'])
        self.assertIn('#161b2c', mqss)

    def test_rects_overlap_and_dodge_policy(self):
        self.assertTrue(rects_overlap((0, 0, 100, 50), (80, 20, 100, 100)))
        self.assertFalse(rects_overlap((0, 0, 100, 50), (120, 0, 100, 50)))
        self.assertTrue(should_dodge_foreground((100, 100, 200, 80), (0, 0, 800, 600), 1, 2, 'Chrome_WidgetWin_1', False))
        self.assertFalse(should_dodge_foreground((100, 100, 200, 80), (0, 0, 800, 600), 1, 1, 'Chrome_WidgetWin_1', False))
        self.assertFalse(should_dodge_foreground((100, 100, 200, 80), (0, 0, 800, 600), 1, 2, 'Progman', False))
        self.assertFalse(should_dodge_foreground((100, 100, 200, 80), (0, 0, 800, 600), 1, 2, 'Shell_TrayWnd', False))
        self.assertFalse(should_dodge_foreground((100, 100, 200, 80), (0, 0, 800, 600), 1, 2, 'Chrome_WidgetWin_1', True))

    def test_pill_geometry_centered_and_clamped(self):
        cx, cy, cw, ch = pill_geometry((0, 0, 1920, 1040), expanded=False)
        self.assertEqual((cw, ch), (188, 36))
        self.assertEqual(cx, (1920 - 188) // 2)
        self.assertEqual(cy, 8)
        ex, ey, ew, eh = pill_geometry((100, 20, 300, 120), expanded=True)
        self.assertEqual(ew, 300)
        self.assertEqual(ex, 100)
        self.assertEqual(ey, 28)

    def test_audio_profiles_sanitize_serialize_and_apply(self):
        fb = _FakeBackend()
        prof = snapshot_to_audio_profile(fb.snapshot())
        self.assertEqual(prof['device_id'], 'dev-a')
        self.assertEqual(prof['master_volume'], 70)
        self.assertEqual(prof['apps']['chrome.exe'], {'vol': 80, 'muted': False})

        raw = {
            '  Game  ': {
                'device_id': 'dev-b',
                'master_volume': 140,
                'master_muted': False,
                'apps': {'chrome.exe': [15, True], 'missing.exe': {'vol': 20, 'muted': False}},
            },
            '   ': {'master_volume': 50},
            'bad': 'not-a-dict',
        }
        clean = sanitize_audio_profiles(raw)
        self.assertEqual(list(clean.keys()), ['Game'])
        self.assertEqual(clean['Game']['master_volume'], 100)
        self.assertEqual(clean['Game']['apps']['chrome.exe'], {'vol': 15, 'muted': True})

        switched, applied = apply_audio_profile_to_backend(fb, clean['Game'])
        self.assertTrue(switched)
        self.assertEqual(applied, 1)
        self.assertIn(('device', 'dev-b'), fb.calls)
        self.assertIn(('master_vol', 100), fb.calls)
        self.assertIn(('app_vol', 'chrome.exe', 15), fb.calls)
        self.assertIn(('app_mute', 'chrome.exe', True), fb.calls)

    def test_config_migration_keeps_v228_defaults_and_profiles(self):
        defaults = {
            'dynamic_pill_enabled': False,
            'smart_dodge_enabled': False,
            'mixer_audio_profiles': {},
            'w': 340, 'h': 95, 'opacity': 0.95,
        }
        cfg, changed = migrate_config({
            'dynamic_pill_enabled': True,
            'smart_dodge_enabled': 'nope',
            'mixer_audio_profiles': {'Night': {'device_id': 'd1', 'master_volume': 25, 'master_muted': False, 'apps': {}}},
        }, defaults)
        self.assertTrue(changed)
        self.assertTrue(cfg['dynamic_pill_enabled'])
        self.assertFalse(cfg['smart_dodge_enabled'])
        self.assertIn('Night', cfg['mixer_audio_profiles'])

    def test_updater_url_sha256_and_rollback_script(self):
        self.assertTrue(is_allowed_download_url('https://github.com/NatOdUa/NatHUD/releases/download/v2.28.0/NatHUD_Setup_v2.28.0.exe'))
        self.assertTrue(is_allowed_download_url('https://objects.githubusercontent.com/some/asset'))
        self.assertFalse(is_allowed_download_url('http://github.com/NatOdUa/NatHUD/releases/download/v2.28.0/a.exe'))
        self.assertFalse(is_allowed_download_url('https://evil.example/a.exe'))

        payload = b'nathud-test-installer-bytes'
        digest = hashlib.sha256(payload).hexdigest()
        sums = parse_sha256sums(f'{digest}  NatHUD_Setup_v2.28.0.exe\n')
        self.assertEqual(sums['NatHUD_Setup_v2.28.0.exe'], digest)

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / 'setup.exe'
            with patch('update_checker.urllib.request.urlopen', return_value=_FakeResp(payload)):
                out = download_verified_asset(
                    'https://github.com/NatOdUa/NatHUD/releases/download/v2.28.0/setup.exe',
                    dest,
                    digest,
                )
                self.assertEqual(out, dest)
                self.assertTrue(verify_file_sha256(dest, digest))
                self.assertFalse(verify_file_sha256(dest, '0' * 64))

            bad_dest = Path(td) / 'bad.exe'
            with patch('update_checker.urllib.request.urlopen', return_value=_FakeResp(payload)):
                with self.assertRaises(ValueError):
                    download_verified_asset(
                        'https://github.com/NatOdUa/NatHUD/releases/download/v2.28.0/bad.exe',
                        bad_dest,
                        'f' * 64,
                    )
            self.assertFalse(bad_dest.exists())

        script = build_rollback_updater_script(r'C:\tmp\s.exe', r'C:\app\NatHUD.exe', r'C:\app\NatHUD.exe.prev', 1234)
        self.assertIn('/VERYSILENT', script)
        self.assertIn('NatHUD.exe.prev', script)
        self.assertIn('Copy-Item -Force $backupExe $targetExe', script)

        self.assertEqual(detect_install_mode(None), 'source')
        self.assertEqual(detect_install_mode(os.path.join(os.environ.get('LOCALAPPDATA', r'C:\Users\x\AppData\Local'), 'Programs', 'NatHUD', 'NatHUD.exe')), 'installed')
        self.assertEqual(detect_install_mode(r'D:\Portable\NatHUD.exe'), 'portable')


if __name__ == '__main__':
    unittest.main()
