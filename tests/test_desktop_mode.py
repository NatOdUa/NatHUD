import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import ast, os, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from desktop_mode import DesktopPolicy, Observation, WindowsDesktop, classify_foreground, mode_from_config, recover_position

class DesktopTests(unittest.TestCase):
    def setUp(self): self.p=DesktopPolicy()
    def step(self, kind='desktop', t=0, wanted=True, mode='desktop', **flags):
        return self.p.decide(mode,wanted,Observation(kind,**flags),t)
    def settle(self, kind='desktop', t=0, **flags):
        self.step(kind,t,**flags); return self.step(kind,t+.35,**flags)
    def test_migration_top(self): self.assertEqual(mode_from_config({}),'top')
    def test_migration_normal(self): self.assertEqual(mode_from_config({'always_on_top':False,'free_desktop_mode':True}),'normal')
    def test_desktop_explicit(self): self.assertEqual(mode_from_config({'window_layer_mode':'desktop','always_on_top':True}),'desktop')
    def test_invalid_modes(self): self.assertEqual(mode_from_config({'window_layer_mode':['desk'],'always_on_top':False}),'normal')
    def test_debounce(self):
        self.assertIsNone(self.step()); self.assertEqual(self.step(t=.35),'desktop')
    def test_win_d_minimized(self):
        self.assertEqual(self.settle(minimized=True),'desktop')
    def test_win_d_hidden(self): self.assertEqual(self.settle(visible=False),'desktop')
    def test_do_not_restore_when_app_foreground(self):
        self.assertIsNone(self.settle('app',minimized=True)); self.assertIsNone(self.step('app',3,minimized=True))
    def test_user_hide(self):
        self.assertEqual(self.settle(),'desktop'); self.p.applied_result('desktop',True)
        self.assertIsNone(self.step(t=3,wanted=False)); self.assertIsNone(self.step(t=4,wanted=False,visible=False))
    def test_top_normal_unchanged(self):
        for mode in ('top','normal'):
            self.assertIsNone(self.step(mode=mode));self.assertIsNone(self.step(t=4,mode=mode))
    def test_no_periodic_reorder(self):
        self.assertEqual(self.settle(),'desktop'); self.p.applied_result('desktop',True)
        for i in range(50):self.assertIsNone(self.step(t=10+i))
    def test_win_d_toggle_back(self):
        self.assertEqual(self.settle(),'desktop');self.p.applied_result('desktop',True)
        self.assertEqual(self.settle('app',1),'park');self.p.applied_result('park',True)
        self.assertEqual(self.settle('desktop',2,minimized=True),'desktop')
    def test_retry_after_failed_native(self):
        self.assertEqual(self.settle(),'desktop');self.p.applied_result('desktop',False)
        self.assertIsNone(self.step(t=1));self.assertEqual(self.step(t=3),'desktop')
    def test_cloak_other_virtual_desktop(self):
        self.assertIsNone(self.settle(cloaked=True)); self.assertEqual(self.settle(t=3),'desktop')
    def test_own_popup_preserves_focus(self):
        self.assertEqual(self.settle('app'),'park');self.p.applied_result('park',True)
        self.assertIsNone(self.step('own',1));self.assertIsNone(self.step('own',2));self.assertEqual(self.settle('app',3),'park')
    def test_unknown_never_recovers(self): self.assertIsNone(self.settle('unknown',visible=False))
    def test_invalid_handle(self): self.assertIsNone(self.settle(valid=False))
    def test_explorer_restart(self):
        self.assertEqual(self.settle(shell=1),'desktop');self.p.applied_result('desktop',True)
        self.assertEqual(self.settle(t=5,shell=2),'desktop')
    def test_shell_classification(self):
        for name in ('WorkerW','Progman','SHELLDLL_DefView'):
            self.assertEqual(classify_foreground(100,3,name,3,4),'desktop')
            self.assertEqual(classify_foreground(100,5,name,3,4),'unknown')
        self.assertEqual(classify_foreground(100,3,'CabinetWClass',3,4),'app')
        self.assertEqual(classify_foreground(100,3,'Shell_TrayWnd',3,4),'unknown')
        self.assertEqual(classify_foreground(100,4,'QWidget',3,4),'own')
        self.assertEqual(classify_foreground(0,0,'',3,4),'unknown')

class NativeContract(unittest.TestCase):
    def setUp(self):
        self.n=WindowsDesktop.__new__(WindowsDesktop);self.n.w=NS(HWND=lambda n:n);self.n.u=Mock();self.n.u.SetWindowPos.return_value=1;self.n.u.IsWindowVisible.return_value=1;self.n.u.IsIconic.return_value=0;self.n._owns=Mock(return_value=True);self.n.observe=Mock(return_value=Observation('desktop',minimized=True));self.n._above_desktop=Mock(return_value=123)
    def test_only_own_window(self):
        self.n._owns.return_value=False;self.assertFalse(self.n.apply(99,'desktop'));self.n.u.SetWindowPos.assert_not_called()
    def test_restore_noactivate(self):
        self.assertTrue(self.n.apply(99,'desktop'));self.n.u.ShowWindow.assert_called_once_with(99,4)
        calls=self.n.u.SetWindowPos.call_args_list;self.assertEqual([c.args[1] for c in calls],[-2,123]);self.assertTrue(all(c.args[0]==99 and c.args[-1]&0x10 for c in calls))
    def test_stale_foreground_no_restore(self):
        self.n.observe.return_value=Observation('app',minimized=True);self.assertFalse(self.n.apply(99,'desktop'));self.n.u.ShowWindow.assert_not_called();self.n.u.SetWindowPos.assert_not_called()
    def test_park_no_activation(self):
        self.n.observe.return_value=Observation('app');self.assertTrue(self.n.apply(99,'park'));self.n.u.ShowWindow.assert_not_called();self.assertEqual(self.n.u.SetWindowPos.call_args.args[1],123)
    def test_fallback_bottom(self):
        self.n.observe.return_value=Observation('app');self.n._above_desktop.return_value=None;self.assertTrue(self.n.apply(99,'park'));self.assertEqual(self.n.u.SetWindowPos.call_args.args[1],1)
    def test_cloak_no_native_call(self):
        self.n.observe.return_value=Observation('desktop',cloaked=True);self.assertFalse(self.n.apply(99,'desktop'));self.n.u.SetWindowPos.assert_not_called()
    def test_no_false_success_if_minimized(self):
        self.n.u.IsIconic.return_value=1;self.assertFalse(self.n.apply(99,'desktop'))

class SourceContract(unittest.TestCase):
    def test_ux3_isolated_profiles(self):
        tree=ast.parse((Path(__file__).resolve().parent.parent / 'nathud.pyw').read_text());names={'_dev_profile_generation','_is_dev_build','get_config_path'}
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names];env={'os':os,'sys':NS(frozen=True,executable='NatHUD_v2.24_UX3_test.exe',argv=[])}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'profile','exec'),env)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'APPDATA':tmp,'NATHUD_DEV_PROFILE':'','NATHUD_CONFIG_DIR':''}):
            self.assertEqual(Path(env['get_config_path']()),Path(tmp)/'NatHUD_UX3'/'config_ux3.json')
            env['sys'].executable='NatHUD_v2.24_UX2_test.exe';self.assertEqual(Path(env['get_config_path']()),Path(tmp)/'NatHUD_UX2'/'config_ux2.json')
    def test_synced_source(self):
        root=Path(__file__).resolve().parent.parent;self.assertTrue((root/'nathud.pyw').is_file())
class ScreenRecovery(unittest.TestCase):
    def test_negative_coordinates_valid(self): self.assertIsNone(recover_position((-1500,100,68,54),[(-1920,0,1920,1080),(0,0,1920,1080)]))
    def test_disconnected_screen_recover(self): self.assertEqual(recover_position((-1500,100,68,54),[(0,0,1920,1080)]),(926,513))
    def test_docking_preserved(self): self.assertIsNone(recover_position((-62,100,68,54),[(0,0,1920,1080)],visible_min=6))
    def test_tiny_visible_sliver_recover(self): self.assertEqual(recover_position((-67,100,68,54),[(0,0,1920,1080)]),(926,513))
    def test_primary_monitor_preferred(self): self.assertEqual(recover_position((9000,9000,100,30),[(-1920,0,1920,1080),(0,0,2560,1440)],(0,0,2560,1440)),(1230,705))
    def test_no_screens(self): self.assertIsNone(recover_position((0,0,60,50),[]))
    def test_larger_than_screen(self): self.assertEqual(recover_position((2000,2000,2000,1000),[(0,0,1000,700)]),(0,0))

if __name__=='__main__':unittest.main()
