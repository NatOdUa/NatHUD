import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import ast
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import Mock
from desktop_mode import WindowsDesktop, clamp_position, recover_position, snap_position, taskbar_slot, taskbar_foreground_allowed

class Geometry(TestCase):
    def test_taskbar_saved_position(self):
        hud=(25,1392,320,48)
        self.assertIsNone(recover_position(hud,[(0,0,2560,1440)]))
        self.assertIsNotNone(recover_position(hud,[(0,0,2560,1392)]))
        self.assertEqual(snap_position((25,1387,320,48),(0,0,2560,1440),True),(25,1392))
        self.assertEqual(clamp_position(hud,(0,0,2560,1392)),(25,1344))
    def test_negative_secondary_and_vertical_bar(self):
        hud=(-1920,500,250,40)
        self.assertIsNone(recover_position(hud,[(-1920,0,1920,1080),(0,0,2560,1440)]))
        self.assertEqual(clamp_position(hud,(-1870,0,1870,1080)),(-1870,500))
    def test_removed_monitor_recovers(self):
        self.assertIsNotNone(recover_position((-1600,1030,300,40),[(0,0,2560,1440)]))
    def test_actual_workarea_policy(self):
        tree=ast.parse((Path(__file__).resolve().parent.parent / 'nathud.pyw').read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        nodes=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in ('_taskbar_overlay_active','_workarea')]
        env={'sys':NS(platform='win32')};exec(compile(ast.Module(body=nodes,type_ignores=[]),'policy','exec'),env)
        class HUD: pass
        HUD._taskbar_overlay_active=env['_taskbar_overlay_active'];HUD._workarea=env['_workarea'];h=HUD();h.window_layer_mode='top';h.cfg={'taskbar_overlay':True}
        def r(height): return NS(x=lambda:0,y=lambda:0,width=lambda:2560,height=lambda:height)
        screen=NS(geometry=lambda:r(1440),availableGeometry=lambda:r(1392))
        self.assertEqual(h._workarea(screen),(0,0,2560,1440));h.window_layer_mode='normal';self.assertEqual(h._workarea(screen),(0,0,2560,1392))
        h.window_layer_mode='top';h.cfg['taskbar_overlay']=False;self.assertEqual(h._workarea(screen),(0,0,2560,1392))
        h.cfg['taskbar_overlay']=True;env['sys'].platform='linux';self.assertEqual(h._workarea(screen),(0,0,2560,1392))

class Native(TestCase):
    def setUp(self):
        n=WindowsDesktop.__new__(WindowsDesktop);self.n=n;n.c=c;n.w=NS(RECT=w.RECT,HWND=lambda x:x);n.u=Mock();n._owns=Mock(return_value=True);n._cloaked=Mock(return_value=False);n._pid=lambda hwnd:{1:10,2:20,3:30,4:20}.get(hwnd,0);n._class=lambda hwnd:'Shell_TrayWnd' if hwnd==4 else 'other';n.u.GetShellWindow.return_value=2;n.u.GetForegroundWindow.return_value=3;n.u.IsWindowVisible.return_value=True;n.u.IsIconic.return_value=False;n.u.GetWindow.side_effect=lambda hwnd, _: {1:4,4:0}.get(hwnd,0);n.u.SetWindowPos.return_value=True
        n._notification_state=Mock(return_value=5);n._foreground_interaction_active=Mock(return_value=False);n._foreground_popup_process=Mock(return_value=False);n._foreground_fullscreen=Mock(return_value=False)
        self.rects={1:(20,1392,340,1440),4:(0,1392,2560,1440)}
        def rect(hwnd, ref):
            if hwnd not in self.rects:return False
            ref._obj.left,ref._obj.top,ref._obj.right,ref._obj.bottom=self.rects[hwnd];return True
        n.u.GetWindowRect.side_effect=rect
    def test_raise_only_own_window_without_activation(self):
        self.assertTrue(self.n.keep_above_taskbar(1));args=self.n.u.SetWindowPos.call_args.args;self.assertEqual(args[:2],(1,-1));self.assertTrue(args[-1]&0x10)
    def test_already_above_no_reorder(self):
        self.n.u.GetWindow.side_effect=None;self.n.u.GetWindow.return_value=0;self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_unrelated_taskbar_no_reorder(self):
        self.rects[4]=(-1920,1030,0,1080);self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_taskbar_foreground_repair(self):
        self.n.u.GetForegroundWindow.return_value=4;self.assertTrue(self.n.keep_above_taskbar(1))
    def test_active_other_shell_no_reorder(self):
        self.n.u.GetForegroundWindow.return_value=2;self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_system_popup_even_outside_explorer_no_reorder(self):
        self.n._class=lambda hwnd:'Windows.UI.Core.CoreWindow' if hwnd==3 else 'Shell_TrayWnd'
        self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_system_notification_states(self):
        for blocked in (None,1,2,3,4):
            self.n._notification_state.return_value=blocked
            self.assertFalse(self.n.keep_above_taskbar(1))
        self.n.u.SetWindowPos.assert_not_called()
        for allowed in (5,6,7):
            self.n._notification_state.return_value=allowed
            self.assertTrue(self.n.keep_above_taskbar(1))
    def test_menu_capture_no_reorder(self):
        self.n._foreground_interaction_active.return_value=True
        self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_foreground_changes_before_raise(self):
        self.n.u.GetForegroundWindow.side_effect=[3,2]
        self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()
    def test_hidden_cloaked_foreign_no_reorder(self):
        self.n._cloaked.return_value=True;self.assertFalse(self.n.keep_above_taskbar(1));self.n._cloaked.return_value=False;self.n.u.IsWindowVisible.return_value=False;self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.IsWindowVisible.return_value=True;self.n._owns.return_value=False;self.assertFalse(self.n.keep_above_taskbar(1));self.n.u.SetWindowPos.assert_not_called()

if __name__=='__main__':main()
