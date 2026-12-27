"""Regression and unit tests for NatHUD v2.32.0 ideal upgrade."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import config_support
import desktop_mode
import hotkey_support
import hud_actions
import hud_dock
import hud_polish
import hud_theme
import mixer_backend
import smtc_controller
import win_backdrop


class DockGeometryTests(unittest.TestCase):
    def test_left_right_top_dock_side_and_position(self):
        area = (0, 0, 1920, 1040)
        self.assertEqual(desktop_mode.dock_side((6, 200, 340, 95), area), 'left')
        self.assertEqual(desktop_mode.dock_side((1574, 200, 340, 95), area), 'right')
        self.assertEqual(desktop_mode.dock_side((800, 5, 340, 95), area), 'top')
        self.assertIsNone(desktop_mode.dock_side((800, 300, 340, 95), area))

        self.assertEqual(desktop_mode.dock_position((800, 0, 340, 95), area, 'top', True, peek=12), (800, -83))
        self.assertEqual(desktop_mode.dock_position((800, -83, 340, 95), area, 'top', False, peek=12), (800, 0))
        self.assertEqual(desktop_mode.dock_position((0, 200, 340, 95), area, 'left', True, peek=12), (-328, 200))
        self.assertEqual(desktop_mode.dock_position((1580, 200, 340, 95), area, 'right', True, peek=12), (1908, 200))

    def test_can_hide_top_respects_adjacent_monitor_and_top_bar(self):
        screen = (0, 0, 1920, 1080)
        area = (0, 0, 1920, 1040)
        # Adjacent monitor above blocks top dock
        self.assertFalse(desktop_mode.can_hide_at_edge((800, 0, 340, 95), area, screen, [(0, -1080, 1920, 1080)], 'top'))
        # Top taskbar (ay != sy) blocks top dock
        self.assertFalse(desktop_mode.can_hide_at_edge((800, 40, 340, 95), (0, 40, 1920, 1040), screen, [], 'top'))
        # Clean top edge allows top dock
        self.assertTrue(desktop_mode.can_hide_at_edge((800, 0, 340, 95), area, screen, [], 'top'))

    def test_dock_reveal_policy_and_tab_glyphs(self):
        self.assertTrue(hud_dock.should_dock_reveal('hover', hovered=True))
        self.assertFalse(hud_dock.should_dock_reveal('click', hovered=True))
        self.assertTrue(hud_dock.should_dock_reveal('click', clicked=True))
        self.assertTrue(hud_dock.should_dock_reveal('both', hovered=True))
        self.assertTrue(hud_dock.should_dock_reveal('hover', track_peeking=True))
        self.assertTrue(hud_dock.should_dock_reveal('click', pinned=True))
        self.assertEqual(hud_dock.dock_tab_glyph('left', False), '›')
        self.assertEqual(hud_dock.dock_tab_glyph('right', False), '‹')
        self.assertEqual(hud_dock.dock_tab_glyph('top', False), '⌄')
        self.assertEqual(hud_dock.dock_tab_glyph('top', True), '⌃')
        tx, ty, tw, th = hud_dock.dock_tab_geometry((800, -83, 340, 95), (0, 0, 1920, 1040), 'top', revealed=False)
        self.assertEqual((ty, th), (0, 16))


class ThemeAndIconTests(unittest.TestCase):
    def test_light_themes_and_auto_resolver(self):
        self.assertTrue(hud_theme.THEMES['fluent_light'].get('is_light'))
        self.assertTrue(hud_theme.THEMES['catppuccin_latte'].get('is_light'))
        cfg = {'auto_windows_theme': True, 'auto_theme_dark': 'tokyo_night', 'auto_theme_light': 'catppuccin_latte', 'theme': 'dracula'}
        self.assertEqual(hud_theme.resolve_effective_theme_key(cfg, {'app_light': True, 'system_light': True}), 'catppuccin_latte')
        self.assertEqual(hud_theme.resolve_effective_theme_key(cfg, {'app_light': False, 'system_light': False}), 'tokyo_night')
        cfg['auto_windows_theme'] = False
        self.assertEqual(hud_theme.resolve_effective_theme_key(cfg, {'app_light': True, 'system_light': True}), 'dracula')
        mqss = hud_theme.get_menu_stylesheet(hud_theme.THEMES['fluent_light'])
        self.assertIn('#182033', mqss)

    def test_adaptive_tray_icon_renders_in_light_and_dark(self):
        from qt_compat.QtWidgets import QApplication
        import volume_osd_hook
        _app = QApplication.instance() or QApplication([])
        dark_ico = volume_osd_hook.make_mixer_tray_icon(False, 70, '#7aa2f7', light_taskbar=False)
        light_ico = volume_osd_hook.make_mixer_tray_icon(False, 70, '#2563eb', light_taskbar=True)
        self.assertFalse(dark_ico.isNull())
        self.assertFalse(light_ico.isNull())


class SmtcAndCoverClickTests(unittest.TestCase):
    def test_smtc_blacklist_matching(self):
        ignored = ['Discord', 'telegram.exe', 'whatsapp']
        self.assertTrue(smtc_controller.is_smtc_app_ignored('com.squirrel.Discord.Discord', 'Discord', ignored))
        self.assertTrue(smtc_controller.is_smtc_app_ignored('Telegram.exe', 'Telegram', ignored))
        self.assertTrue(smtc_controller.is_smtc_app_ignored('5319275A.WhatsAppDesktop!App', 'WhatsApp', ignored))
        self.assertFalse(smtc_controller.is_smtc_app_ignored('SpotifyAB.SpotifyMusic!Spotify', 'Spotify', ignored))

    def test_cover_click_actions(self):
        calls = []
        hud = types.SimpleNamespace(
            cfg={'cover_click_action': 'off'},
            _toggle_show_cover=lambda: calls.append('toggle'),
            _active_app_name='Spotify',
        )
        hud_actions.handle_cover_click(hud)
        self.assertEqual(calls, [])

        hud.cfg['cover_click_action'] = 'toggle_cover'
        hud_actions.handle_cover_click(hud)
        self.assertEqual(calls, ['toggle'])

        hud.cfg['cover_click_action'] = 'focus'
        with patch.object(win_backdrop, 'focus_window_for_app', return_value=True) as mock_focus:
            hud_actions.handle_cover_click(hud)
            mock_focus.assert_called_once_with('Spotify')

        with patch.object(win_backdrop, 'focus_window_for_app', return_value=False), \
                patch.object(hud_actions, 'toggle_cover_preview') as mock_prev:
            hud_actions.handle_cover_click(hud)
            mock_prev.assert_called_once_with(hud)


class IdleAndMarqueeAndMicTests(unittest.TestCase):
    def test_idle_autohide_policy(self):
        self.assertFalse(hud_polish.should_idle_autohide(False, 10.0, 100.0, 0))
        self.assertFalse(hud_polish.should_idle_autohide(True, 10.0, 100.0, 30))
        self.assertFalse(hud_polish.should_idle_autohide(False, 80.0, 100.0, 30))
        self.assertTrue(hud_polish.should_idle_autohide(False, 69.0, 100.0, 30))

    def test_marquee_timer_idle_when_disabled_or_paused(self):
        from qt_compat.QtWidgets import QApplication
        from hud_widgets import StripTitleLabel
        _app = QApplication.instance() or QApplication([])
        lbl = StripTitleLabel('Very Long Song Title That Definitely Overflows Narrow Width')
        lbl.resize(80, 20)
        lbl.show()
        self.assertFalse(lbl._marquee_timer.isActive())
        lbl.set_marquee_enabled(True)
        self.assertFalse(lbl._marquee_timer.isActive())  # paused
        lbl.set_marquee_playing(True)
        self.assertTrue(lbl._marquee_timer.isActive())
        lbl.set_marquee_playing(False)
        self.assertFalse(lbl._marquee_timer.isActive())
        lbl.close()

    def test_mic_snapshot_defaults_and_hotkey_slot(self):
        snap = mixer_backend.MixerSnapshot((), '', 50, False, 0.0, ())
        self.assertFalse(snap.has_mic)
        self.assertEqual(snap.mic_volume, 0)
        self.assertIn('toggle_mic_mute', hotkey_support.DEFAULT_BINDINGS)
        self.assertEqual(hotkey_support.DEFAULT_BINDINGS['toggle_mic_mute'], '')
        self.assertIn('toggle_mic_mute', hotkey_support.LABELS)


class ConfigAndInvariantsTests(unittest.TestCase):
    def test_config_normalization_for_v232_keys(self):
        defaults = {
            'w': 340, 'h': 95,
            'edge_dock_trigger': 'hover',
            'edge_dock_saved_side': '',
            'edge_dock_saved_screen': '',
            'edge_dock_peek_on_track': True,
            'idle_autohide_sec': 0,
            'cover_click_action': 'focus',
            'enable_animations': True,
            'enable_title_marquee': False,
            'enable_acrylic_blur': True,
            'auto_windows_theme': False,
            'auto_theme_dark': 'tokyo_night',
            'auto_theme_light': 'fluent_light',
            'smtc_ignored_apps': [],
            'osd_external_volume': True,
        }
        bad = {
            'edge_dock_trigger': 'bogus',
            'edge_dock_saved_side': 'bottom',
            'idle_autohide_sec': 9999,
            'cover_click_action': 'invalid',
            'smtc_ignored_apps': ['Discord', '', 123, '  Telegram  '],
        }
        cfg = config_support.normalize_config(bad, defaults)
        self.assertEqual(cfg['edge_dock_trigger'], 'hover')
        self.assertEqual(cfg['edge_dock_saved_side'], '')
        self.assertEqual(cfg['idle_autohide_sec'], 600)
        self.assertEqual(cfg['cover_click_action'], 'focus')
        self.assertEqual(cfg['smtc_ignored_apps'], ['Discord', 'Telegram'])

    def test_nathud_line_limit_and_hud_settings_boundary(self):
        lines = (ROOT / 'nathud.pyw').read_text(encoding='utf-8').splitlines()
        self.assertLess(len(lines), 4100, f'nathud.pyw has {len(lines)} lines')
        src = (ROOT / 'hud_settings.py').read_text(encoding='utf-8')
        cls = next(x for x in ast.parse(src).body if isinstance(x, ast.ClassDef) and x.name == 'HudSettings')
        methods = {x.name for x in cls.body if isinstance(x, ast.FunctionDef)}
        self.assertEqual(methods, {'_build_tray_menu', '_build_full_settings_menu', '_open_organized_settings', 'contextMenuEvent'})


if __name__ == '__main__':
    unittest.main()
