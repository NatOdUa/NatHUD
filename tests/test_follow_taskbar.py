"""Tests for the opt-in follow_taskbar visibility mode."""
from __future__ import annotations

import pathlib
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config_support
import fullscreen_mode
import hud_actions
from ui_locale import LANGUAGE_CODES, translate_text
from ui_strings import I18N


class TestFollowTaskbarPureLogic(unittest.TestCase):
    def test_valid_behaviors_includes_follow_taskbar(self):
        self.assertIn('follow_taskbar', fullscreen_mode.VALID_BEHAVIORS)

    def test_decide_taskbar_follow_state_truth_table(self):
        self.assertEqual(fullscreen_mode.decide_taskbar_follow_state(True, False), 'normal')
        self.assertEqual(fullscreen_mode.decide_taskbar_follow_state(False, False), 'hide')
        self.assertEqual(fullscreen_mode.decide_taskbar_follow_state(True, True), 'hide')
        self.assertEqual(fullscreen_mode.decide_taskbar_follow_state(False, True), 'hide')

    def test_decide_fullscreen_state_maps_follow_taskbar_to_hide(self):
        self.assertEqual(fullscreen_mode.decide_fullscreen_state(False, 'follow_taskbar'), 'normal')
        self.assertEqual(fullscreen_mode.decide_fullscreen_state(True, 'follow_taskbar'), 'hide')

    def test_is_bar_rect_visible_on_monitor(self):
        mon = (0, 0, 2560, 1440)
        # Normal bottom taskbar
        self.assertTrue(fullscreen_mode.is_bar_rect_visible_on_monitor((0, 1392, 2560, 1440), mon))
        # Normal top / side taskbar
        self.assertTrue(fullscreen_mode.is_bar_rect_visible_on_monitor((0, 0, 2560, 48), mon))
        self.assertTrue(fullscreen_mode.is_bar_rect_visible_on_monitor((0, 0, 48, 1440), mon))
        # Auto-hide collapsed 2 px sliver
        self.assertFalse(fullscreen_mode.is_bar_rect_visible_on_monitor((0, 1438, 2560, 1440), mon))
        # Completely offscreen bar
        self.assertFalse(fullscreen_mode.is_bar_rect_visible_on_monitor((0, 1440, 2560, 1488), mon))

    def test_is_bar_covered_by_window(self):
        mon = (0, 0, 2560, 1440)
        bar = (0, 1392, 2560, 1440)
        # Borderless fullscreen game covering monitor
        self.assertTrue(fullscreen_mode.is_bar_covered_by_window(bar, mon, (0, 0, 2560, 1440)))
        # Maximized normal app above taskbar
        self.assertFalse(fullscreen_mode.is_bar_covered_by_window(bar, mon, (0, 0, 2560, 1392)))
        # Window covering taskbar strip directly
        self.assertTrue(fullscreen_mode.is_bar_covered_by_window(bar, mon, (0, 1392, 2560, 1440)))
        # Small floating window overlapping only a tiny corner
        self.assertFalse(fullscreen_mode.is_bar_covered_by_window(bar, mon, (100, 1200, 400, 1440)))


class TestFollowTaskbarControllerAndConfig(unittest.TestCase):
    def _make_ctrl(self, behavior='follow_taskbar', visible=True, explicit_hidden=False):
        tb = NS(active_backend='owned', suspend=Mock())
        state = {'visible': visible}
        ctrl = NS(
            cfg={'fullscreen_behavior': behavior},
            _fs_applied='normal',
            _fs_was_visible=False,
            _explicit_hidden=explicit_hidden,
            _taskbar_backend=tb,
            winId=lambda: 12345,
            isVisible=lambda: state['visible'],
            hide=Mock(side_effect=lambda: state.__setitem__('visible', False)),
            show=Mock(side_effect=lambda: state.__setitem__('visible', True)),
            _queue_taskbar_check=Mock(),
        )
        return ctrl, state, tb

    def test_hides_and_suspends_then_restores_and_queues_check(self):
        ctrl, _state, tb = self._make_ctrl('follow_taskbar', visible=True)
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')), \
             patch.object(fullscreen_mode, 'is_taskbar_visible_on_monitor', return_value=False):
            fullscreen_mode.apply_fullscreen_tick(ctrl)
        self.assertEqual(ctrl._fs_applied, 'hide')
        ctrl.hide.assert_called_once()
        tb.suspend.assert_called_once_with(12345, widget=ctrl)
        # While hidden, desktop_tick_guard returns True to prevent fallback reposition.
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')), \
             patch.object(fullscreen_mode, 'is_taskbar_visible_on_monitor', return_value=False):
            self.assertTrue(fullscreen_mode.desktop_tick_guard(ctrl))
        # When taskbar returns, restores HUD and re-queues taskbar placement check.
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')), \
             patch.object(fullscreen_mode, 'is_taskbar_visible_on_monitor', return_value=True):
            self.assertFalse(fullscreen_mode.desktop_tick_guard(ctrl))
        self.assertEqual(ctrl._fs_applied, 'normal')
        ctrl.show.assert_called_once()
        ctrl._queue_taskbar_check.assert_called_once()

    def test_never_unhides_when_explicitly_hidden(self):
        ctrl, _state, _tb = self._make_ctrl('follow_taskbar', visible=False, explicit_hidden=True)
        ctrl._fs_applied = 'hide'
        ctrl._fs_was_visible = True
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')), \
             patch.object(fullscreen_mode, 'is_taskbar_visible_on_monitor', return_value=True):
            fullscreen_mode.apply_fullscreen_tick(ctrl)
        self.assertEqual(ctrl._fs_applied, 'normal')
        ctrl.show.assert_not_called()

    def test_switching_back_to_keep_restores_hud(self):
        ctrl, _state, _tb = self._make_ctrl('keep', visible=False, explicit_hidden=False)
        ctrl._fs_applied = 'hide'
        ctrl._fs_was_visible = True
        with patch.object(fullscreen_mode, 'sys', NS(platform='linux')):
            fullscreen_mode.apply_fullscreen_tick(ctrl)
        self.assertEqual(ctrl._fs_applied, 'normal')
        ctrl.show.assert_called_once()
        ctrl._queue_taskbar_check.assert_called_once()

    def test_config_normalization_accepts_follow_taskbar_and_rejects_invalid(self):
        defaults = {'fullscreen_behavior': 'keep'}
        self.assertEqual(
            config_support.normalize_config({'fullscreen_behavior': 'follow_taskbar'}, defaults)['fullscreen_behavior'],
            'follow_taskbar',
        )
        self.assertEqual(
            config_support.normalize_config({'fullscreen_behavior': 'invalid_mode'}, defaults)['fullscreen_behavior'],
            'keep',
        )

    def test_toggle_follow_taskbar_updates_saves_and_applies(self):
        ctrl, _state, _tb = self._make_ctrl('keep', visible=True)
        ctrl.ui = lambda s: s
        ctrl._show_toast = Mock()
        saved = Mock()
        with patch.object(fullscreen_mode, 'apply_fullscreen_tick') as apply_mock:
            hud_actions.toggle_follow_taskbar(ctrl, True, saved)
            self.assertEqual(ctrl.cfg['fullscreen_behavior'], 'follow_taskbar')
            saved.assert_called_once_with(ctrl.cfg)
            apply_mock.assert_called_once_with(ctrl)
            ctrl._show_toast.assert_called_once()
            hud_actions.toggle_follow_taskbar(ctrl, False, saved)
            self.assertEqual(ctrl.cfg['fullscreen_behavior'], 'keep')

    def test_new_i18n_keys_present_across_all_12_languages(self):
        keys = (
            'Только с панелью задач',
            'Скрывать без панели задач (игры / фуллскрин)',
            'Скрытие без панели задач: выкл',
        )
        for key in keys:
            for lang in LANGUAGE_CODES:
                val = translate_text(key, lang, I18N)
                self.assertTrue(val and isinstance(val, str), f'Missing {key!r} for {lang}')
                if lang != 'ru':
                    self.assertNotEqual(val, key, f'Untranslated {key!r} for {lang}')


if __name__ == '__main__':
    unittest.main()
