"""Tests for optional Volume OSD replacement & standalone mixer tray icon."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


class FakeVolumeApi:
    def __init__(self):
        self.registered = []
        self.unregistered = []
        self.queue = []

    def register(self, hid, mods, vk):
        self.registered.append((hid, mods, vk))
        return 0

    def unregister(self, hid):
        self.unregistered.append(hid)

    def take(self):
        return self.queue.pop(0) if self.queue else None


class TestVolumeOsdIsolation(unittest.TestCase):
    def test_disabled_volume_osd_never_imports_module(self):
        code = (
            "import sys\n"
            "sys.path.insert(0, r'" + str(ROOT) + "')\n"
            "import hud_actions\n"
            "class C:\n"
            "    cfg = {'replace_volume_osd': False, 'mixer_tray_icon': False, 'user_plugins_enabled': False}\n"
            "hud_actions.init_optional_extensions(C())\n"
            "print('VOL_OSD_LOADED=' + str('volume_osd_hook' in sys.modules))\n"
            "print('PLUGINS_LOADED=' + str('user_plugins' in sys.modules))\n"
        )
        out = subprocess.check_output([sys.executable, '-c', code], text=True)
        self.assertIn('VOL_OSD_LOADED=False', out)
        self.assertIn('PLUGINS_LOADED=False', out)


class TestVolumeOsdHook(unittest.TestCase):
    def test_volume_key_hook_registers_only_volume_keys_and_unregisters(self):
        import time
        from volume_osd_hook import VolumeKeyHook, VK_VOLUME_DOWN, VK_VOLUME_MUTE, VK_VOLUME_UP
        api = FakeVolumeApi()
        api.queue.append(9403)
        fired = []
        hook = VolumeKeyHook(lambda a: fired.append(a), api_factory=lambda: api)
        hook.start()
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline and not fired:
            time.sleep(0.02)
        hook.stop()
        self.assertEqual([vk for _h, _m, vk in api.registered], [VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP])
        self.assertEqual(fired, ['vol_up'])
        self.assertEqual(set(api.unregistered), {9401, 9402, 9403})

    def test_controller_handles_actions_popup_and_restore(self):
        from qt_compat.QtWidgets import QApplication, QWidget
        from types import SimpleNamespace as NS
        from volume_osd_hook import VolumeOsdController
        app = QApplication.instance() or QApplication([])
        calls = []
        state = {'vol': 40, 'muted': False}

        class FakeBackend:
            def snapshot(self, include_inactive=False):
                return NS(
                    master_volume=state['vol'],
                    master_muted=state['muted'],
                    default_device_id='dev1',
                    devices=[NS(id='dev1', name='Headphones')],
                )
            def set_master_volume(self, pct):
                state['vol'] = pct; calls.append(('vol', pct)); return True
            def set_master_mute(self, muted):
                state['muted'] = muted; calls.append(('mute', muted)); return True
            def release(self):
                calls.append(('release', None))

        host = QWidget()
        host.cfg = {'replace_volume_osd': False, 'mixer_tray_icon': False, 'volume_osd_mode': 'osd', 'volume_osd_step': 2}
        host.current_theme = {}
        host.ui = lambda s: s
        api = FakeVolumeApi()
        ctrl = VolumeOsdController(host, api_factory=lambda: api, backend_factory=FakeBackend)
        ctrl._handle_action('vol_up')
        self.assertEqual(state['vol'], 42)
        self.assertIsNotNone(ctrl._popup)
        self.assertTrue(ctrl._popup.isVisible())
        ctrl._handle_action('vol_mute')
        self.assertTrue(state['muted'])
        ctrl._handle_action('vol_up')
        self.assertFalse(state['muted'])
        self.assertEqual(state['vol'], 44)
        ctrl.restore_windows_default()
        self.assertFalse(ctrl._popup.isVisible())
        ctrl.teardown()
        host.deleteLater()
        app.processEvents()


if __name__ == '__main__':
    unittest.main()
