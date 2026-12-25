"""Unit and contract tests for multi-backend Win11 taskbar integration."""
import ctypes as c
from ctypes import wintypes as w
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config_support import migrate_config
from taskbar_backends import (
    ABE_BOTTOM, ABE_TOP, ABM_NEW, ABM_QUERYPOS, ABM_REMOVE, ABM_SETPOS,
    APPBAR_EDGES, DEFAULT_TASKBAR_BACKEND, GWL_EXSTYLE, GWL_STYLE, GWLP_HWNDPARENT,
    HWND_NOTOPMOST, HWND_TOP, HWND_TOPMOST, TASKBAR_BACKENDS, TASKBAR_WIDTH_MODES,
    WS_CHILD, WS_CLIPSIBLINGS, WS_EX_TOPMOST, WS_POPUP,
    TaskbarBackendController, compute_appbar_phys_rect, compute_embed_relative_rect,
)
from taskbar_widget import Bar, logical_slot


def make_fake_api():
    state = {
        'style': {101: WS_POPUP},
        'exstyle': {101: WS_EX_TOPMOST},
        'parent': {101: 0},
        'owner': {101: 0},
        'alive': {101, 200, 201},
        'appbar_msgs': [],
        'set_window_pos': [],
        'redraw': 0,
    }

    class APPBARDATA(c.Structure):
        _fields_ = [
            ('cbSize', w.DWORD),
            ('hWnd', w.HWND),
            ('uCallbackMessage', w.UINT),
            ('uEdge', w.UINT),
            ('rc', w.RECT),
            ('lParam', w.LPARAM),
        ]

    u = Mock()
    u.IsWindow.side_effect = lambda h: int(h or 0) in state['alive']
    u.GetParent.side_effect = lambda h: state['parent'].get(int(h or 0), 0)
    def set_parent(h, p):
        old = state['parent'].get(int(h or 0), 0)
        pv = p.value if hasattr(p, 'value') else p
        state['parent'][int(h or 0)] = int(pv or 0)
        return old
    u.SetParent.side_effect = set_parent
    u.GetWindowLongW.side_effect = lambda h, idx: state['style'].get(int(h), 0) if idx == GWL_STYLE else state['exstyle'].get(int(h), 0)
    def set_long_w(h, idx, val):
        bucket = state['style'] if idx == GWL_STYLE else state['exstyle']
        old = bucket.get(int(h), 0)
        bucket[int(h)] = int(val)
        return old
    u.SetWindowLongW.side_effect = set_long_w
    def swp(h, after, x, y, ww, hh, flags):
        av = after.value if hasattr(after, 'value') else after
        if isinstance(av, int) and av >= (1 << 63):
            av -= (1 << 64)
        state['set_window_pos'].append((int(h), av or 0, x, y, ww, hh, flags))
        return 1
    u.SetWindowPos.side_effect = swp
    u.RedrawWindow.side_effect = lambda *a: (state.__setitem__('redraw', state['redraw'] + 1), 1)[1]

    def get_long_ptr(h, idx):
        return state['owner'].get(int(h), 0) if idx == GWLP_HWNDPARENT else 0
    def set_long_ptr(h, idx, val):
        old = state['owner'].get(int(h), 0)
        if idx == GWLP_HWNDPARENT:
            state['owner'][int(h)] = int(val or 0)
        return old

    sh = Mock()
    def shm(msg, ref):
        abd = ref._obj
        state['appbar_msgs'].append((msg, int(abd.hWnd or 0), int(abd.uEdge), (abd.rc.left, abd.rc.top, abd.rc.right, abd.rc.bottom)))
        return 1
    sh.SHAppBarMessage.side_effect = shm

    api = {
        'c': c,
        'w': NS(HWND=lambda v: c.c_void_p(int(v or 0))),
        'u': u,
        'sh': sh,
        'APPBARDATA': APPBARDATA,
        'get_long_ptr': get_long_ptr,
        'set_long_ptr': set_long_ptr,
    }
    return api, state


class FakeWidget:
    def __init__(self, geom=(100, 100, 340, 48)):
        self._geom = geom
    def x(self): return self._geom[0]
    def y(self): return self._geom[1]
    def width(self): return self._geom[2]
    def height(self): return self._geom[3]
    def setGeometry(self, x, y, w_, h_): self._geom = (x, y, w_, h_)
    def resize(self, w_, h_): self._geom = (self._geom[0], self._geom[1], w_, h_)


class TaskbarBackendTests(unittest.TestCase):
    def setUp(self):
        self.api, self.st = make_fake_api()
        self.ctrl = TaskbarBackendController(api=self.api)
        self.bar = Bar(200, 999, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        self.bar2 = Bar(201, 1000, r'\\.\DISPLAY1', (0, 1392, 2560, 48), (0, 0, 2560, 1440))
        self.widget = FakeWidget()

    def tearDown(self):
        self.ctrl.detach(101, widget=self.widget)

    def test_embed_attach_coords_reattach_and_restore(self):
        ok = self.ctrl.apply_slot('embed', self.widget, 101, self.bar, (0, 1392, 1050, 48), (0, 0, 2560, 1440), 1.0)
        self.assertTrue(ok)
        self.assertEqual(self.st['parent'][101], 200)
        self.assertTrue(self.st['style'][101] & WS_CHILD)
        self.assertTrue(self.st['style'][101] & WS_CLIPSIBLINGS)
        self.assertFalse(self.st['style'][101] & WS_POPUP)
        self.assertFalse(self.st['exstyle'][101] & WS_EX_TOPMOST)
        self.assertEqual(self.st['set_window_pos'][-1][2:6], (0, 0, 1050, 48))
        self.assertEqual((self.widget.width(), self.widget.height()), (1050, 48))
        self.assertGreaterEqual(self.st['redraw'], 1)

        # Simulate Explorer restart: bar HWND changed to 201 and parent reset to 0.
        self.st['parent'][101] = 0
        self.ctrl.apply_slot('embed', self.widget, 101, self.bar2, (0, 1392, 800, 48), (0, 0, 2560, 1440), 1.0)
        self.assertEqual(self.st['parent'][101], 201)
        self.assertEqual(self.st['set_window_pos'][-1][2:6], (0, 0, 800, 48))

        # Detach restores parent=0 and original styles.
        self.ctrl.detach(101, widget=self.widget)
        self.assertEqual(self.st['parent'][101], 0)
        self.assertEqual(self.st['style'][101], WS_POPUP)
        self.assertEqual(self.st['exstyle'][101], WS_EX_TOPMOST)
        self.assertIsNone(self.ctrl.active_backend)
        self.assertTrue(self.ctrl.embed_opaque_fallback)
        self.assertGreaterEqual(self.st['redraw'], 2)

    def test_embed_falls_back_to_owned_when_xaml_bridge_present(self):
        self.api['u'].FindWindowExW = Mock(return_value=9999)
        self.api['u'].IsWindowVisible = Mock(return_value=True)
        def gwr(h, ref):
            ref._obj.left, ref._obj.top, ref._obj.right, ref._obj.bottom = (0, 1392, 2560, 1440)
            return 1
        self.api['u'].GetWindowRect = Mock(side_effect=gwr)
        self.api['w'].RECT = w.RECT
        ok = self.ctrl.apply_slot('embed', self.widget, 101, self.bar, (0, 1392, 1050, 48), (0, 0, 2560, 1440), 1.0, allowed=True)
        self.assertTrue(ok)
        self.assertTrue(getattr(self.ctrl, 'embed_xaml_fallback_active', False))
        self.assertEqual(self.ctrl.active_backend, 'owned')
        self.assertEqual(self.st['parent'][101], 0)
        self.assertEqual(self.st['owner'][101], 200)

    def test_owned_attach_suspend_and_detach(self):
        self.assertTrue(self.ctrl.apply_slot('owned', self.widget, 101, self.bar, (0, 1392, 600, 48), (0, 0, 2560, 1440), 1.0, allowed=True))
        self.assertEqual(self.st['owner'][101], 200)
        self.assertEqual(self.st['parent'][101], 0)
        self.assertEqual(self.st['style'][101], WS_POPUP)
        self.assertEqual(self.st['set_window_pos'][-1][1], HWND_TOPMOST)

        self.ctrl.suspend(101, widget=self.widget)
        self.assertEqual(self.st['owner'][101], 0)
        self.assertEqual(self.st['set_window_pos'][-1][1], HWND_NOTOPMOST)

        # Re-apply when allowed restores ownership.
        self.ctrl.apply_slot('owned', self.widget, 101, self.bar, (0, 1392, 600, 48), (0, 0, 2560, 1440), 1.0, allowed=True)
        self.assertEqual(self.st['owner'][101], 200)

        self.ctrl.detach(101, widget=self.widget)
        self.assertEqual(self.st['owner'][101], 0)
        self.assertIsNone(self.ctrl.active_backend)

    def test_overlay_detaches_prior_embed_and_uses_native(self):
        self.ctrl.apply_slot('embed', self.widget, 101, self.bar, (0, 1392, 420, 48), (0, 0, 2560, 1440), 1.0)
        native = NS(yield_topmost=Mock(), keep_above_taskbar=Mock())
        self.ctrl.apply_slot('overlay', self.widget, 101, self.bar, (0, 1392, 900, 48), (0, 0, 2560, 1440), 1.0, native=native, allowed=True)
        self.assertEqual(self.st['parent'][101], 0)
        self.assertEqual(self.widget._geom, (0, 1392, 900, 48))
        native.yield_topmost.assert_called_once_with(101, True)
        native.keep_above_taskbar.assert_called_once_with(101)

    def test_appbar_bottom_top_and_idempotent_detach(self):
        screen = NS(name=lambda: r'\\.\DISPLAY1', devicePixelRatio=lambda: 1.0, geometry=lambda: NS(x=lambda: 0, y=lambda: 0, width=lambda: 2560, height=lambda: 1440))
        self.assertTrue(self.ctrl.tick_appbar(self.widget, 101, screen, edge='bottom', allowed=True, height_logical=48))
        msgs = [m[0] for m in self.st['appbar_msgs']]
        self.assertEqual(msgs, [ABM_NEW, ABM_QUERYPOS, ABM_SETPOS])
        self.assertEqual(self.st['appbar_msgs'][-1][2], ABE_BOTTOM)
        self.assertEqual(self.widget._geom, (0, 1392, 2560, 48))

        self.assertTrue(self.ctrl.tick_appbar(self.widget, 101, screen, edge='top', allowed=True, height_logical=44))
        self.assertEqual(self.st['appbar_msgs'][-1][2], ABE_TOP)
        self.assertEqual(self.widget._geom, (0, 0, 2560, 44))

        self.ctrl.detach(101, widget=self.widget)
        self.assertEqual(self.st['appbar_msgs'][-1][0], ABM_REMOVE)
        before = len(self.st['appbar_msgs'])
        self.ctrl.detach(101, widget=self.widget)
        self.assertEqual(len(self.st['appbar_msgs']), before)

    def test_fill_width_mode_and_dpi_geometry(self):
        for scale in (1.0, 1.25, 1.5, 2.0):
            mw, mh = int(round(1920 * scale)), int(round(1080 * scale))
            bh = int(round(48 * scale))
            bar = Bar(1, 2, r'\\.\DISPLAY1', (0, mh - bh, mw, bh), (0, 0, mw, mh))
            occ = ((int(round(820 * scale)), mh - bh, int(round(280 * scale)), bh),
                   (int(round(1700 * scale)), mh - bh, int(round(220 * scale)), bh))
            slot = logical_slot(bar, occ, (0, 0, 1920, 1080), scale, 'left', desired=1920)
            self.assertIsNotNone(slot)
            self.assertGreater(slot[2], 800)
            self.assertLessEqual(slot[0] + slot[2], 820 - 5)
            rel = compute_embed_relative_rect(slot, (0, 0, 1920, 1080), bar.monitor, bar.rect, scale)
            self.assertGreaterEqual(rel[0], 0)
            self.assertLessEqual(rel[0] + rel[2], mw)
            self.assertLessEqual(rel[1] + rel[3], bh)

    def test_compute_appbar_phys_rect(self):
        self.assertEqual(compute_appbar_phys_rect((0, 0, 2560, 1440), 'bottom', 48), (0, 1392, 2560, 1440))
        self.assertEqual(compute_appbar_phys_rect((0, 0, 2560, 1440), 'top', 48), (0, 0, 2560, 48))

    def test_config_migration_preserves_width_clamp_and_validates_enums(self):
        defaults = {
            'config_version': 2,
            'taskbar_widget_side': 'off',
            'taskbar_widget_width': 420,
            'taskbar_widget_backend': DEFAULT_TASKBAR_BACKEND,
            'taskbar_widget_width_mode': 'fill',
            'taskbar_appbar_edge': 'bottom',
        }
        raw = {
            'taskbar_widget_width': 9999,
            'taskbar_widget_backend': 'bogus',
            'taskbar_widget_width_mode': 'giant',
            'taskbar_appbar_edge': 'middle',
        }
        cfg, _ = migrate_config(raw, defaults)
        self.assertEqual(cfg['taskbar_widget_width'], 1600)
        self.assertEqual(cfg['taskbar_widget_backend'], DEFAULT_TASKBAR_BACKEND)
        self.assertEqual(cfg['taskbar_widget_width_mode'], 'fill')
        self.assertEqual(cfg['taskbar_appbar_edge'], 'bottom')
        for b in TASKBAR_BACKENDS:
            cfg2, _ = migrate_config({'taskbar_widget_backend': b}, defaults)
            self.assertEqual(cfg2['taskbar_widget_backend'], b)
        for m in TASKBAR_WIDTH_MODES:
            cfg2, _ = migrate_config({'taskbar_widget_width_mode': m}, defaults)
            self.assertEqual(cfg2['taskbar_widget_width_mode'], m)
        for e in APPBAR_EDGES:
            cfg2, _ = migrate_config({'taskbar_appbar_edge': e}, defaults)
            self.assertEqual(cfg2['taskbar_appbar_edge'], e)


if __name__ == '__main__':
    unittest.main()
