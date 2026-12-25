"""Unit and Qt smoke tests for NatHUD's 2-step custom block HUD layout constructor."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from custom_layout_model import (
    BLOCK_CATALOG, ELASTIC_KINDS, MAX_BLOCKS, clamp_rect, default_layout_for_size,
    distribute_blocks_horizontally, find_overlaps, resize_canvas_blocks,
    resolve_elastic_blocks, snap_rect, validate_layout,
)


class CustomLayoutModelTests(unittest.TestCase):
    def test_starter_templates_valid_and_within_bounds(self):
        for tpl, size in (('strip', (460, 46)), ('wide', (380, 96)), ('card', (240, 320)), ('empty', (300, 80)), ('auto', (500, 44))):
            lay = default_layout_for_size(size[0], size[1], tpl)
            validated = validate_layout(lay)
            self.assertIsNotNone(validated, tpl)
            self.assertEqual(validated['canvas_w'], size[0])
            self.assertEqual(validated['canvas_h'], size[1])
            for blk in validated['blocks']:
                self.assertGreaterEqual(blk['x'], 0)
                self.assertGreaterEqual(blk['y'], 0)
                self.assertLessEqual(blk['x'] + blk['w'], size[0])
                self.assertLessEqual(blk['y'] + blk['h'], size[1])

    def test_clamp_and_snap_with_smart_guides(self):
        r = clamp_rect(-50, 999, 500, 100, 320, 80, min_w=20, min_h=16, pad=4)
        self.assertEqual(r, (4, 4, 312, 72))

        siblings = [{'id': 'a', 'x': 20, 'y': 10, 'w': 40, 'h': 24}]
        snapped, guides = snap_rect((21, 12, 30, 24), siblings, 400, 100, grid=4, guide_tol=5)
        self.assertEqual(snapped[0], 20)
        self.assertEqual(snapped[1], 10)
        self.assertIn(('v', 20), guides)
        self.assertIn(('h', 10), guides)

    def test_find_overlaps(self):
        blocks = [
            {'id': 'a', 'x': 10, 'y': 10, 'w': 40, 'h': 20},
            {'id': 'b', 'x': 30, 'y': 15, 'w': 40, 'h': 20},
            {'id': 'c', 'x': 100, 'y': 10, 'w': 40, 'h': 20},
        ]
        self.assertEqual(find_overlaps(blocks), {'a', 'b'})

    def test_resize_canvas_clamp_and_scale(self):
        lay = default_layout_for_size(400, 80, 'strip')
        clamped = resize_canvas_blocks(lay, 260, 48, mode='clamp')
        self.assertEqual((clamped['canvas_w'], clamped['canvas_h']), (260, 48))
        for b in clamped['blocks']:
            self.assertLessEqual(b['x'] + b['w'], 260)
            self.assertLessEqual(b['y'] + b['h'], 48)
        scaled = resize_canvas_blocks(lay, 800, 160, mode='scale')
        self.assertEqual((scaled['canvas_w'], scaled['canvas_h']), (800, 160))
        self.assertGreater(scaled['blocks'][0]['w'], lay['blocks'][0]['w'])

    def test_validate_layout_rejects_bad_input(self):
        self.assertIsNone(validate_layout(None))
        self.assertIsNone(validate_layout({'version': 99, 'canvas_w': 300, 'canvas_h': 80, 'blocks': []}))
        self.assertIsNone(validate_layout({'version': 1, 'canvas_w': 300, 'canvas_h': 80, 'blocks': [{'type': 'evil'}]}))
        too_many = [{'type': 'play', 'x': 4, 'y': 4, 'w': 24, 'h': 24} for _ in range(MAX_BLOCKS + 1)]
        self.assertIsNone(validate_layout({'version': 1, 'canvas_w': 300, 'canvas_h': 80, 'blocks': too_many}))

    def test_catalog_has_all_core_blocks(self):
        for k in ('cover', 'title', 'artist', 'seek', 'prev', 'play', 'next', 'vol_slider', 'mute', 'like', 'repeat', 'speed', 'lyrics'):
            self.assertIn(k, BLOCK_CATALOG)

    def test_elastic_and_distribute_and_window_dims(self):
        lay = default_layout_for_size(380, 46, 'strip')
        lay['window_w'] = 420
        lay['window_h'] = 52
        for b in lay['blocks']:
            if b['type'] in ELASTIC_KINDS:
                b['elastic'] = True
        validated = validate_layout(lay)
        self.assertIsNotNone(validated)
        self.assertEqual((validated['window_w'], validated['window_h']), (420, 52))
        resolved = resolve_elastic_blocks(validated, 640)
        self.assertEqual(len(resolved), len(validated['blocks']))
        self.assertEqual(find_overlaps(resolved), set())
        for b in resolved:
            self.assertLessEqual(b['x'] + b['w'], 640)

        blocks = [
            {'id': 'b1', 'type': 'prev', 'x': 4, 'y': 10, 'w': 24, 'h': 24},
            {'id': 'b2', 'type': 'play', 'x': 40, 'y': 10, 'w': 28, 'h': 24},
            {'id': 'b3', 'type': 'next', 'x': 80, 'y': 10, 'w': 24, 'h': 24},
        ]
        dist = distribute_blocks_horizontally(blocks, 220, pad=6)
        self.assertEqual(len(dist), 3)
        for b in dist:
            self.assertGreaterEqual(b['x'], 0)
            self.assertLessEqual(b['x'] + b['w'], 220)
        self.assertEqual(find_overlaps(dist), set())
        self.assertLess(dist[0]['x'], dist[1]['x'])
        self.assertLess(dist[1]['x'], dist[2]['x'])


class CustomLayoutQtSmokeTests(unittest.TestCase):
    def _make_stub(self, lang='en'):
        from qt_compat.QtWidgets import QStackedLayout, QWidget
        noop = lambda *a, **k: None

        class StubCtrl(QWidget):
            def __init__(self):
                super().__init__()
                self.current_lang = lang
                self.current_theme = {'text': '#eceff4', 'text_muted': '#7b88a1', 'accent': '#88c0d0', 'accent_sec': '#81a1c1', 'accent_alt': '#bf616a', 'btn_bg': '#384052', 'btn_border': '#434c5e', 'play_text': '#1d212a'}
                self.pinned = True
                self.lock_position = True
                self.lock_size = True
                self.cfg = {'custom_layout_enabled': False, 'custom_layout_active': 'default', 'custom_layouts': {}}
                self.stack = QStackedLayout(self)
                for _ in range(4):
                    self.stack.addWidget(QWidget())
                self._custom_editor_step = 0
                self._persisted = 0
            def _persist_settings(self): self._persisted += 1
            def _refresh_card_style(self, *a, **k): pass
            def _toggle_lock_position(self, v): self.lock_position = bool(v); self.cfg['lock_position'] = bool(v)
            def _toggle_lock_size(self, v): self.lock_size = bool(v); self.cfg['lock_size'] = bool(v)
            _on_prev_clicked = _toggle_play_pause = _on_next_clicked = staticmethod(noop)
            _begin_seek_drag = _finish_seek_drag = staticmethod(noop)
            _begin_volume_drag = _on_vol_released = staticmethod(noop)
            _toggle_mute = _toggle_star = _cycle_repeat = _open_speed_popup = staticmethod(noop)
            _toggle_lyrics = _cycle_active_source = _show_target_menu = staticmethod(noop)
            _toggle_pin = _on_close_clicked = staticmethod(noop)

        return StubCtrl()

    def test_custom_hud_page_theme_keys_and_overlay(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_custom_layout import CustomHudPage

        app = QApplication.instance() or QApplication([])
        ctrl = self._make_stub('en')
        ctrl.resize(420, 60)
        ctrl.show()
        page = CustomHudPage(ctrl)
        ctrl.stack.addWidget(page)
        ctrl.custom_page = page
        colors = page._theme_colors()
        self.assertEqual(colors['text'], '#eceff4')
        self.assertEqual(colors['danger'], '#bf616a')
        self.assertEqual(colors['play_text'], '#1d212a')
        page.set_layout_data(default_layout_for_size(420, 60, 'strip'))
        page.apply_state({
            'title': 'Test Song', 'artist': 'Artist', 'pos': 30, 'dur': 120,
            'playing': True, 'vol': 65, 'muted': False, 'liked': True,
            'repeat_mode': 'track', 'speed': 1.25, 'source_label': 'YouTube', 'source_icon': '▶',
            'caps': {'play': True, 'prev': True, 'next': False, 'seek': True, 'vol': True, 'mute': True, 'like': True, 'repeat': True, 'speed': True, 'lyrics': True},
        })
        ctrl.stack.setCurrentIndex(4)
        page.show_editor_overlay(2)
        app.processEvents()
        self.assertTrue(page._editor_overlay.isVisible())
        self.assertFalse(page.grab().isNull())
        page.hide_editor_overlay()
        ctrl.close()

    def test_wizard_unlocks_step1_locks_step2_restores_on_cancel_and_localizes(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_custom_layout import CustomHudPage, CustomLayoutWizard

        app = QApplication.instance() or QApplication([])
        for lang, expected_title in (('en', 'HUD Layout Builder'), ('uk', 'Конструктор макета HUD')):
            ctrl = self._make_stub(lang)
            ctrl.resize(420, 60)
            ctrl.custom_page = CustomHudPage(ctrl)
            ctrl.stack.addWidget(ctrl.custom_page)
            ctrl.show()
            wiz = CustomLayoutWizard(ctrl)
            self.assertEqual(wiz.windowTitle(), expected_title)
            # Step 1 unlocks outer HUD window even if it started locked.
            self.assertFalse(ctrl.lock_position)
            self.assertFalse(ctrl.lock_size)
            # Step 2 locks outer HUD window while editing inner blocks.
            wiz._enter_step(2)
            self.assertTrue(ctrl.lock_position)
            self.assertTrue(ctrl.lock_size)
            # Cancel restores original lock state.
            ctrl.lock_position = False
            ctrl.lock_size = False
            wiz.reject()
            self.assertTrue(ctrl.lock_position)
            self.assertTrue(ctrl.lock_size)
            app.processEvents()
            ctrl.close()

    def test_nathud_on_vol_released_accepts_custom_vol_slider(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        self.assertIn("custom_widgets=getattr(getattr(self,'custom_page',None),'blocks_widgets',{})", src)
        self.assertIn("self.custom_page.rebuild_widgets()", src)

    def test_vector_icons_all_kinds_and_wizard_undo_window_dims(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_compat.QtWidgets import QApplication
        from hud_render import make_media_icon
        from hud_custom_layout import CustomHudPage, CustomLayoutWizard, toggle_custom_layout

        app = QApplication.instance() or QApplication([])
        for kind in ('prev', 'play', 'pause', 'next', 'mute', 'unmute', 'like', 'liked', 'repeat', 'repeat_one', 'lyrics', 'cast', 'pin', 'unpin', 'close'):
            ico = make_media_icon(kind, '#dce3f5', '#ffffff', 32)
            self.assertFalse(ico.isNull(), f'icon null for {kind}')

        ctrl = self._make_stub('ru')
        ctrl.resize(460, 64)
        ctrl.custom_page = CustomHudPage(ctrl)
        ctrl.stack.addWidget(ctrl.custom_page)
        ctrl.show()
        wiz = CustomLayoutWizard(ctrl)
        wiz._enter_step(2)
        orig_count = len(wiz._working_layout['blocks'])
        wiz._add_block('like')
        self.assertEqual(len(wiz._working_layout['blocks']), orig_count + 1)
        wiz._undo()
        self.assertEqual(len(wiz._working_layout['blocks']), orig_count)

        # Verify on_before_change pushes undo snapshot before overlay deletion/move
        ov = ctrl.custom_page._editor_overlay
        self.assertIsNotNone(ov.on_before_change)
        victim_id = wiz._working_layout['blocks'][0]['id']
        ov._delete_block(victim_id)
        self.assertEqual(len(wiz._working_layout['blocks']), orig_count - 1)
        wiz._undo()
        self.assertEqual(len(wiz._working_layout['blocks']), orig_count)

        wiz._save_and_finish()
        saved = ctrl.cfg['custom_layouts'][ctrl.cfg['custom_layout_active']]
        self.assertEqual(saved['window_w'], ctrl.width())
        self.assertEqual(saved['window_h'], ctrl.height())

        ctrl.resize(300, 90)
        ctrl._apply_window_geometry = lambda: None
        toggle_custom_layout(ctrl, False)
        toggle_custom_layout(ctrl, True)
        self.assertEqual((ctrl.width(), ctrl.height()), (saved['window_w'], saved['window_h']))
        app.processEvents()
        ctrl.close()


if __name__ == '__main__':
    unittest.main()
