"""Tests for NatHUD v2.31.0 Compact Context Menu and Context Menu Builder."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hud_context_menu import (
    CANONICAL_ORDER,
    LOCKED_ITEMS,
    PRESET_PLACEMENTS,
    build_hud_context_menu,
    open_context_menu_builder_dialog,
    resolve_menu_layout,
    sanitize_context_menu_config,
)
from ui_locale import localize_property, translate_text
from ui_strings import I18N


def _make_fake_ctrl(cfg=None, lang='ru', mixer_on=True, lock_pos=False, lock_sz=False, sleep_active=False):
    from qt_compat.QtWidgets import QWidget, QMenu
    from hud_theme import THEMES

    class _FakeMenuCtrl(QWidget):
        """Minimal headless Qt controller stub compatible with build_hud_context_menu."""

        def __init__(self):
            super().__init__()
            self._host = self
            self.cfg = dict(cfg or {})
            sanitize_context_menu_config(self.cfg)
            self.cfg.setdefault('audio_mixer_enabled', mixer_on)
            self.current_lang = lang
            self.current_theme = THEMES['tokyo_night']
            self.snap_to_edges = True
            self.lock_position = lock_pos
            self.lock_size = lock_sz
            self._sleep_timer_ctrl = Mock()
            self._sleep_timer_ctrl.is_active.return_value = sleep_active
            self._sleep_timer_ctrl.remaining_seconds.return_value = 900 if sleep_active else 0
            self.saved = 0
            self.toasts = []
            self._QMenu = QMenu

        def ui(self, text):
            return translate_text(text, self.current_lang, I18N)

        def _localize_menu(self, menu):
            for act in menu.actions():
                if act.isSeparator():
                    continue
                code = act.property('nathud_language_option')
                if code:
                    act.setChecked(code == self.current_lang)
                    continue
                localize_property(act, 'text', act.text, act.setText, self.ui, literal_ampersands=True)
                if act.menu() is not None:
                    self._localize_menu(act.menu())

        def _persist_settings(self):
            self.saved += 1

        def _show_toast(self, msg):
            self.toasts.append(msg)

        def _build_full_settings_menu(self):
            m = self._QMenu(self)
            sub_sizes = m.addMenu('📐 Пресеты размера')
            sub_sizes.addAction('▭ Горизонтальный плеер (340×95)')
            sub_th = m.addMenu('🎨 Темы оформления')
            sub_th.addAction('Tokyo Night')
            sub_sp = m.addMenu('⏱ Скорость воспроизведения')
            sub_sp.addAction('1.0x')
            sub_op = m.addMenu('🎚 Прозрачность')
            sub_op.addAction('95%')
            a_pin = m.addAction('📌 Поверх всех окон')
            a_pin.setCheckable(True)
            a_lp = m.addAction('⚓ Зафиксировать положение (без переноса)')
            a_lp.setCheckable(True)
            a_ls = m.addAction('🔒 Зафиксировать размер (без ресайза)')
            a_ls.setCheckable(True)
            a_star = m.addAction('☆ Добавить в избранное')
            a_star.setVisible(True)
            a_rep = m.addAction('🔁 Повтор: Выкл')
            a_rep.setVisible(True)
            m.addAction('📜 Текст песни')
            return m

        def _add_window_layer_menu(self, menu):
            sub = menu.addMenu('Режим окна')
            sub.addAction('Поверх всех окон')
            sub.addAction('Обычное окно')
            return sub

        def _add_browser_actions(self, menu):
            menu.addAction('Браузер: настроить и привязать вкладку')

        def _build_network_media_submenu(self, menu):
            sub = menu.addMenu('📡 Сетевые устройства')
            sub.addAction('Управление сетевыми устройствами…')
            return sub

        def _show_sessions_menu(self, _pos): pass
        def _on_prev_clicked(self): pass
        def _toggle_play_pause(self): pass
        def _on_next_clicked(self): pass
        def _step_seek(self, _s): pass
        def _toggle_mute(self): pass
        def _toggle_snap_to_edges(self): pass
        def _toggle_edge_dock(self): pass
        def _open_custom_layout_wizard(self): pass
        def _toggle_custom_layout(self): pass
        def _set_opacity(self, _v): pass
        def _set_language(self, _c): pass
        def _open_support_dialog(self): pass
        def _open_about_dialog(self): pass
        def _open_organized_settings(self): pass
        def _manual_hide(self): pass
        def _quit_app(self): pass

    return _FakeMenuCtrl()


_FakeMenuCtrl = _make_fake_ctrl


class TestContextMenuModel(unittest.TestCase):
    def test_compact_preset_bounds_and_groups(self):
        layout = resolve_menu_layout({'context_menu_preset': 'compact'})
        self.assertEqual(layout['preset'], 'compact')
        self.assertLessEqual(len(layout['root']) + len(layout['groups']), 10)
        self.assertEqual(list(layout['groups'].keys()), ['playback', 'appearance', 'tools'])
        all_ids = layout['root'] + [i for ids in layout['groups'].values() for i in ids] + layout['hidden']
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual(set(all_ids), set(CANONICAL_ORDER))

    def test_minimal_preset_has_five_or_fewer_and_no_submenus(self):
        layout = resolve_menu_layout({'context_menu_preset': 'minimal'}, active_locks=True, active_sleep=True)
        self.assertLessEqual(len(layout['root']), 5)
        self.assertEqual(layout['groups'], {})
        self.assertEqual(layout['elevated'], set())

    def test_classic_and_custom_presets(self):
        classic = resolve_menu_layout({'context_menu_preset': 'classic'})
        self.assertIn('themes', classic['root'])
        self.assertIn('size_presets', classic['root'])
        self.assertIn('screen_edges', classic['groups'].get('appearance', []))
        custom = resolve_menu_layout({
            'context_menu_preset': 'custom',
            'context_menu_items': {'themes': 'root', 'lyrics': 'hidden', 'settings': 'hidden', 'exit': 'sub'},
        })
        self.assertIn('themes', custom['root'])
        self.assertIn('lyrics', custom['hidden'])
        for lid in LOCKED_ITEMS:
            self.assertIn(lid, custom['root'])

    def test_smart_active_elevation_without_duplicates(self):
        off = resolve_menu_layout({'context_menu_preset': 'compact', 'context_menu_smart_active': False}, active_locks=True, active_sleep=True)
        self.assertNotIn('locks', off['root'])
        self.assertNotIn('sleep_timer', off['root'])
        on = resolve_menu_layout({'context_menu_preset': 'compact', 'context_menu_smart_active': True}, active_locks=True, active_sleep=True)
        self.assertIn('locks', on['root'])
        self.assertIn('sleep_timer', on['root'])
        self.assertNotIn('locks', on['groups'].get('appearance', []))
        self.assertNotIn('sleep_timer', on['groups'].get('playback', []))
        self.assertEqual(on['elevated'], {'locks', 'sleep_timer'})
        all_ids = on['root'] + [i for ids in on['groups'].values() for i in ids] + on['hidden']
        self.assertEqual(len(all_ids), len(set(all_ids)))

    def test_sanitize_and_order_deduplication(self):
        cfg = {
            'context_menu_preset': 'invalid_preset',
            'context_menu_items': {'settings': 'hidden', 'exit': 'hidden', 'bogus': 'root', 'themes': 'bad', 'speed': 'root', 'source': 'sub'},
            'context_menu_order': ['exit', 'speed', 'exit', 'bogus', 'source'],
            'context_menu_smart_active': 'yes',
        }
        sanitize_context_menu_config(cfg)
        self.assertEqual(cfg['context_menu_preset'], 'compact')
        self.assertEqual(cfg['context_menu_items'], {'speed': 'root', 'source': 'root'})
        self.assertEqual(cfg['context_menu_order'], ['exit', 'speed', 'source'])
        self.assertTrue(cfg['context_menu_smart_active'])
        layout = resolve_menu_layout(cfg)
        self.assertEqual(layout['order'][:3], ['exit', 'speed', 'source'])
        self.assertEqual(len(layout['order']), len(CANONICAL_ORDER))

    def test_config_support_remains_qt_lazy(self):
        code = (
            "import sys; sys.path.insert(0, " + repr(str(ROOT)) + "); "
            "from config_support import normalize_config; "
            "c = normalize_config({'context_menu_preset':'minimal','context_menu_items':{'settings':'hidden'}}, "
            "{'context_menu_preset':'compact','context_menu_items':{},'context_menu_order':[],'context_menu_smart_active':True}); "
            "assert c['context_menu_preset']=='minimal' and c['context_menu_items']=={}; "
            "bad = [m for m in sys.modules if m.startswith(('PySide6','PyQt6','qt_compat'))]; "
            "assert not bad, bad; print('MENU_LAZY_OK')"
        )
        res = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True)
        self.assertIn('MENU_LAZY_OK', res.stdout)


class TestContextMenuQt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _check_menu_clean(self, menu):
        acts = [a for a in menu.actions() if a.isVisible()]
        if acts:
            self.assertFalse(acts[0].isSeparator(), 'leading separator')
            self.assertFalse(acts[-1].isSeparator(), 'trailing separator')
        for i in range(len(acts) - 1):
            self.assertFalse(acts[i].isSeparator() and acts[i + 1].isSeparator(), 'double separator')
        for a in acts:
            sub = a.menu()
            if sub is not None:
                sub_vis = [sa for sa in sub.actions() if not sa.isSeparator() and sa.isVisible()]
                self.assertTrue(sub_vis, f'empty submenu: {a.text()}')
                self._check_menu_clean(sub)

    def test_real_qt_compact_minimal_and_classic(self):
        for preset in ('compact', 'minimal', 'classic'):
            ctrl = _FakeMenuCtrl({'context_menu_preset': preset}, mixer_on=(preset != 'minimal'))
            menu = build_hud_context_menu(ctrl)
            try:
                self._check_menu_clean(menu)
                non_sep = [a for a in menu.actions() if not a.isSeparator() and a.isVisible()]
                if preset == 'compact':
                    self.assertLessEqual(len(non_sep), 10)
                    subs = [a for a in non_sep if a.menu() is not None]
                    self.assertEqual(len(subs), 3)
                    # Playback group must NOT contain a nested Playback submenu
                    play_sub = next(a.menu() for a in subs if 'Воспроизведение' in a.text())
                    nested_play = [sa for sa in play_sub.actions() if sa.menu() is not None and 'Воспроизведение' in sa.text()]
                    self.assertEqual(nested_play, [], 'duplicate nested Playback submenu found')
                    self.assertTrue(any('Play / Pause' in sa.text() for sa in play_sub.actions()))
                elif preset == 'minimal':
                    self.assertLessEqual(len(non_sep), 5)
                    self.assertEqual([a for a in non_sep if a.menu() is not None], [])
            finally:
                menu.deleteLater()
                ctrl._host.deleteLater()

    def test_no_cyrillic_leak_in_en_de_ja(self):
        cyr = re.compile(r'[А-Яа-яЁёІіЇїЄєҐґ]')
        def _walk(menu, lang):
            for a in menu.actions():
                if a.isSeparator() or a.property('nathud_language_option'):
                    continue
                self.assertIsNone(cyr.search(a.text()), f'Cyrillic leak in {lang}: {a.text()}')
                if a.menu() is not None:
                    _walk(a.menu(), lang)

        for lang in ('en', 'de', 'ja'):
            ctrl = _FakeMenuCtrl({'context_menu_preset': 'compact'}, lang=lang)
            menu = build_hud_context_menu(ctrl)
            try:
                _walk(menu, lang)
            finally:
                menu.deleteLater()
                ctrl._host.deleteLater()

    def test_builder_dialog_switch_lock_reorder_save_reset(self):
        from qt_compat.QtWidgets import QComboBox, QDialog, QLabel, QPushButton
        ctrl = _FakeMenuCtrl({'context_menu_preset': 'compact'})
        orig_exec = QDialog.exec

        def _drive(dlg):
            preset_cb = dlg.findChild(QComboBox, 'contextMenuPresetCombo')
            self.assertIsNotNone(preset_cb)
            # Truthful preview counter for default compact: 5 root items + 3 group submenus = 8 root rows
            preview_lbl = dlg.findChild(QLabel, 'contextMenuPreviewLabel')
            self.assertIsNotNone(preview_lbl)
            self.assertIn('В корне: 8', preview_lbl.text())
            # Root-only items (group=None) must NOT offer 'sub'
            for gid in ('source', 'mixer', 'hide_tray'):
                gcb = dlg.findChild(QComboBox, f'menuBuilderPlace_{gid}')
                self.assertIsNotNone(gcb)
                opts = [gcb.itemData(i) for i in range(gcb.count())]
                self.assertEqual(opts, ['root', 'hidden'], f'unexpected submenu option for {gid}: {opts}')
            # Footer boundary: top footer item ('settings') cannot move up above content
            self.assertFalse(dlg.findChild(QPushButton, 'menuBuilderUp_settings').isEnabled())
            # Locked items must show badges, not placement combos
            for lid in LOCKED_ITEMS:
                self.assertIsNotNone(dlg.findChild(QLabel, f'menuBuilderLocked_{lid}'))
                self.assertIsNone(dlg.findChild(QComboBox, f'menuBuilderPlace_{lid}'))
            # Switch preset -> minimal
            preset_cb.setCurrentIndex(preset_cb.findData('minimal'))
            self.assertEqual(dlg.state['preset'], 'minimal')
            self.assertEqual(dlg.state['placements']['themes'], 'hidden')
            # Move themes to root -> automatically switches preset to custom
            th_cb = dlg.findChild(QComboBox, 'menuBuilderPlace_themes')
            th_cb.setCurrentIndex(th_cb.findData('root'))
            self.assertEqual(dlg.state['preset'], 'custom')
            # Reorder themes up
            before_idx = dlg.state['order'].index('themes')
            up_btn = dlg.findChild(QPushButton, 'menuBuilderUp_themes')
            up_btn.click()
            self.assertEqual(dlg.state['order'].index('themes'), before_idx - 1)
            # Save
            dlg.findChild(QPushButton, 'contextMenuSaveBtn').click()
            self.assertEqual(ctrl.cfg['context_menu_preset'], 'custom')
            self.assertEqual(ctrl.cfg['context_menu_items'].get('themes'), 'root')
            self.assertEqual(ctrl.saved, 1)
            self.assertTrue(ctrl.toasts)
            # Reset check
            dlg.findChild(QPushButton, 'contextMenuResetBtn').click()
            self.assertEqual(dlg.state['preset'], 'compact')
            self.assertEqual(dlg.state['order'], list(CANONICAL_ORDER))
            self.assertEqual(dlg.state['placements'], PRESET_PLACEMENTS['compact'])
            return 1

        QDialog.exec = _drive
        try:
            open_context_menu_builder_dialog(ctrl)
        finally:
            QDialog.exec = orig_exec
            ctrl._host.deleteLater()


if __name__ == '__main__':
    unittest.main()
