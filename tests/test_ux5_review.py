"""Self-audit: configuration, LAN/browser independence and mathematical geometry.
No Qt pixels, no real sockets, no Windows API calls.
"""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import ast, importlib.util, math, os, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from config_support import CONFIG_SCHEMA_VERSION, migrate_config, normalize_config, restore_size
from music_support import NavidromeClient
from hud_geometry import cube_budget, layout_mode, resize_margin, PRESETS
from hud_ux import strip_budget, strip_time_width
from network_media.models import DeviceInfo

class _Signal:
    def connect(self, fn, *args): self.fn=fn
    def emit(self,*a): pass
class _Timer:
    def __init__(self,*a): self.timeout=_Signal(); self.active=False
    def setInterval(self,n): pass
    def start(self): self.active=True
    def stop(self): self.active=False
    def isActive(self): return self.active
class _Object:
    def __init__(self,*a): pass

ROOT=Path(__file__).resolve().parent.parent

class ConfigTests(unittest.TestCase):
    def test_bad_values(self):
        defaults={'w':340,'h':95,'opacity':.95,'wheel_volume':True,'navidrome_url':''}
        cfg=normalize_config({'w':False,'h':-400,'opacity':float('nan'),'wheel_volume':'false','navidrome_url':12,'wheel_seek_step':9999,'border_width':99,'x':float('inf'),'unknown':'retained'}, defaults)
        self.assertEqual(restore_size(cfg),(340,30));self.assertEqual(cfg['opacity'],.95);self.assertIs(cfg['wheel_volume'],True)
        self.assertEqual(cfg['navidrome_url'],'');self.assertEqual(cfg['wheel_seek_step'],60);self.assertEqual(cfg['border_width'],4)
        self.assertIsNone(cfg['x']);self.assertEqual(cfg['unknown'],'retained')
    def test_exact_restore_and_preset(self):
        for w,h in PRESETS:
            c=normalize_config({'w':w,'h':h,'cube_w':100,'strip_w':400,'wide_w':500},{})
            self.assertEqual(restore_size(c),(w,h))
    def test_types_and_overflow(self):
        c=normalize_config({'w':10**400,'double_click_mode':'bogus','double_click_preset':['a',None],'network_devices':{},'x':-1500,'y':250},{})
        self.assertEqual(c['w'],340);self.assertEqual(c['double_click_mode'],'off');self.assertEqual(c['double_click_preset'],[340,95]);self.assertEqual(c['network_devices'],[]);self.assertEqual((c['x'],c['y']),(-1500,250))
    def test_profile_and_autostart_roundtrip(self):
        tree=ast.parse((ROOT/'nathud.pyw').read_text())
        ns={'os':os,'sys':SimpleNamespace(frozen=False,executable='python.exe',argv=['nathud.pyw','--dev-profile','7'])}
        keep={'_dev_profile_generation','get_config_path','_is_dev_build'}
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in keep],type_ignores=[]),'profiles','exec'),ns)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'APPDATA':tmp,'NATHUD_DEV_PROFILE':'','NATHUD_CONFIG_DIR':''}):
            self.assertEqual(ns['_dev_profile_generation'](),7)
            self.assertEqual(Path(ns['get_config_path']()),Path(tmp)/'NatHUD_UX5'/'config_ux5.json')
            ns['sys'].argv.extend(['--profile-config',str(Path(tmp)/'custom'/'profile.json')])
            self.assertEqual(Path(ns['get_config_path']()),Path(tmp)/'custom'/'profile.json')
    def test_credentials_not_forwarded_to_changed_host_or_user(self):
        with patch.dict(os.environ,{'NATHUD_NAVIDROME_URL':'https://music.example.test','NATHUD_NAVIDROME_USER':'alice','NATHUD_NAVIDROME_PASSWORD':'test-secret-value'},clear=False):
            self.assertTrue(NavidromeClient({'navidrome_url':'https://music.example.test/','navidrome_user':'alice'}).configured)
            for url,user in [('https://other.example.test','alice'),('https://music.example.test','bob')]:
                self.assertFalse(NavidromeClient({'navidrome_url':url,'navidrome_user':user}).configured)
    def test_non_destructive_config_migration(self):
        defaults={'config_version':CONFIG_SCHEMA_VERSION,'w':340,'h':95,'theme':'tokyo_night','browser_bridge_enabled':True,'new_flag':True,'global_hotkey_bindings':{'play_pause':'Ctrl+Shift+Space','next':'Ctrl+Shift+Right'}}
        legacy={'w':420,'h':48,'theme':'dracula','browser_bridge_enabled':False,'global_hotkey_bindings':{'play_pause':'Ctrl+Alt+P'},'custom_user_note':'keep_me'}
        cfg,changed=migrate_config(legacy,defaults)
        self.assertTrue(changed)
        self.assertEqual(cfg['config_version'],CONFIG_SCHEMA_VERSION)
        self.assertEqual((cfg['w'],cfg['h']),(420,48))
        self.assertEqual(cfg['theme'],'dracula')
        self.assertIs(cfg['browser_bridge_enabled'],False)
        self.assertIs(cfg['new_flag'],True)
        self.assertEqual(cfg['global_hotkey_bindings']['play_pause'],'Ctrl+Alt+P')
        self.assertEqual(cfg['global_hotkey_bindings']['next'],'Ctrl+Shift+Right')
        self.assertEqual(cfg['custom_user_note'],'keep_me')
        cfg2,changed2=migrate_config(cfg,defaults)
        self.assertFalse(changed2)
        self.assertEqual(cfg2['w'],420)

class BrowserLanTests(unittest.TestCase):
    def setUp(self):
        qt=SimpleNamespace(QObject=_Object,pyqtSignal=lambda *a:_Signal(),QTimer=_Timer,Qt=SimpleNamespace(ConnectionType=SimpleNamespace(QueuedConnection=1)))
        spec=importlib.util.spec_from_file_location('manager_ux5_test',ROOT/'network_remote_manager.py');self.mod=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'PyQt6':SimpleNamespace(QtCore=qt),'PyQt6.QtCore':qt,'qt_compat.QtCore':qt}):spec.loader.exec_module(self.mod)
        self.worker=MagicMock();self.worker._thread.is_alive.return_value=False
        self.factory=patch.object(self.mod,'NetworkWorker',return_value=self.worker);self.factory.start();self.addCleanup(self.factory.stop)
        self.mgr=self.mod.NetworkRemoteManager()
        self.mgr.registry.add_or_update(DeviceInfo('browser:test','Browser','browser','127.0.0.1',51839)); self.mgr.registry.add_or_update(DeviceInfo('cast:test','TV','cast','192.168.1.10',8009))
    def test_browser_only_no_lan_scan(self):
        m=self.mgr;m.enable_browser();self.assertFalse(m.is_enabled);self.assertTrue(m.browser_enabled);m.scan();self.worker.start_scan.assert_not_called();self.assertTrue(m.select_target('browser:test'));self.assertFalse(m.select_target('cast:test'))
    def test_lan_only_cannot_select_browser(self):
        m=self.mgr;m.enable();self.assertFalse(m.select_target('browser:test'));self.assertTrue(m.select_target('cast:test'))
    def test_disable_lan_leaves_browser_selected(self):
        m=self.mgr;m.enable();m.enable_browser();m.select_target('browser:test');m.scan();m.disable();self.assertFalse(m.is_enabled);self.assertTrue(m.browser_enabled);self.assertEqual(m.active_device.stable_id,'browser:test');self.worker.cancel_scan.assert_called_once();self.worker.stop.assert_not_called()
    def test_disable_browser_leaves_lan_selected(self):
        m=self.mgr;m.enable();m.enable_browser();m.select_target('cast:test');m.disable_browser();self.assertTrue(m.is_enabled);self.assertFalse(m.browser_enabled);self.assertEqual(m.active_device.stable_id,'cast:test');self.worker.stop.assert_not_called()
    def test_last_transport_off_stops_backend(self):
        m=self.mgr;m.enable_browser();m.select_target('browser:test');m.disable_browser();self.assertFalse(m.is_remote_active);self.assertIsNone(m._worker);self.worker.stop.assert_called_once_with(blocking=False)

class GeometryTests(unittest.TestCase):
    def test_cube_budget_exhaustive_all_small_sizes_and_border(self):
        for w in range(38,161):
            for h in range(30,161):
                if layout_mode(w,h)!=1:continue
                for border in (0,.5,1,4):
                    b=cube_budget(w,h,border)
                    self.assertLessEqual(b.controls_w,b.width,(w,h,border));self.assertLessEqual(b.used_h,b.height,(w,h,border))
                    if (w,h)==(68,54):self.assertGreaterEqual(b.seek_h,8);self.assertGreater(b.side,0)
    def test_strip_budget_exhaustive(self):
        for h in range(30,75):
            for w in range(64,1025):
                if layout_mode(w,h)!=3:continue
                b=strip_budget(w,h)
                self.assertGreaterEqual(b.seek_width(w),10,(w,h));self.assertLessEqual(b.top_h+b.bottom_h+1+2*(resize_margin(w,h)+1),h,(w,h))
    def test_strip_time_width_reserves_measured_glyphs(self):
        self.assertGreaterEqual(strip_time_width(200,36,82),84)
        for h in (30,32,36,40,74):
            for w in range(200,1025):
                b=strip_budget(w,h)
                extras=int(b.show_source)+2*int(b.show_utilities)
                available=w-2*(resize_margin(w,h)+1+b.margin)-extras*b.top_h-(extras+1)*b.gap-8
                for measured in (40,82,140,1000):
                    n=strip_time_width(w,h,measured)
                    self.assertLessEqual(n,available)
                    self.assertGreaterEqual(n,min(available,measured+2))
    def test_dual_entrypoint(self):
        self.assertTrue((ROOT/'nathud.pyw').is_file())

if __name__=='__main__':unittest.main(verbosity=2)
