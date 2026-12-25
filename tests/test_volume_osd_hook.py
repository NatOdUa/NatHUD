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

    def test_hud_and_off_modes_never_import_volume_osd_hook(self):
        code = (
            "import sys\n"
            "sys.path.insert(0, r'" + str(ROOT) + "')\n"
            "import hud_actions\n"
            "class C:\n"
            "    cfg = {'audio_mixer_enabled': True, 'replace_volume_osd': False, 'mixer_tray_icon': False}\n"
            "    def _persist_settings(self): pass\n"
            "c = C()\n"
            "assert hud_actions.get_audio_mixer_mode(c.cfg) == 'hud'\n"
            "hud_actions.set_audio_mixer_mode(c, 'off', lambda _c: None)\n"
            "assert hud_actions.get_audio_mixer_mode(c.cfg) == 'off'\n"
            "hud_actions.set_audio_mixer_mode(c, 'hud', lambda _c: None)\n"
            "print('VOL_OSD_LOADED=' + str('volume_osd_hook' in sys.modules))\n"
        )
        out = subprocess.check_output([sys.executable, '-c', code], text=True)
        self.assertIn('VOL_OSD_LOADED=False', out)


class TestMixerModes(unittest.TestCase):
    def test_get_and_set_four_mixer_modes_and_disable(self):
        import hud_actions

        saved = []

        class Host:
            def __init__(self):
                self.cfg = {'audio_mixer_enabled': True, 'mixer_tray_icon': False, 'replace_volume_osd': False}

            def _persist_settings(self):
                saved.append(dict(self.cfg))

        host = Host()
        with patch.object(hud_actions, 'sync_volume_osd') as sync_mock:
            self.assertEqual(hud_actions.get_audio_mixer_mode(host.cfg), 'hud')

            self.assertEqual(hud_actions.set_audio_mixer_mode(host, 'tray', lambda _c: None), 'tray')
            self.assertEqual(host.cfg['audio_mixer_enabled'], True)
            self.assertEqual(host.cfg['mixer_tray_icon'], True)
            self.assertEqual(host.cfg['replace_volume_osd'], False)
            self.assertEqual(hud_actions.get_audio_mixer_mode(host.cfg), 'tray')

            self.assertEqual(hud_actions.set_audio_mixer_mode(host, 'replace', lambda _c: None), 'replace')
            self.assertEqual(host.cfg['audio_mixer_enabled'], True)
            self.assertEqual(host.cfg['mixer_tray_icon'], True)
            self.assertEqual(host.cfg['replace_volume_osd'], True)
            self.assertEqual(hud_actions.get_audio_mixer_mode(host.cfg), 'replace')

            self.assertEqual(hud_actions.set_audio_mixer_mode(host, 'unknown_mode', lambda _c: None), 'hud')
            self.assertEqual(host.cfg['audio_mixer_enabled'], True)
            self.assertEqual(host.cfg['mixer_tray_icon'], False)
            self.assertEqual(host.cfg['replace_volume_osd'], False)

            host.cfg['mixer_tray_icon'] = True
            host.cfg['replace_volume_osd'] = True
            hud_actions.disable_audio_mixer(host, save_config_fn=lambda _c: None)
            self.assertEqual(host.cfg['audio_mixer_enabled'], False)
            self.assertEqual(host.cfg['mixer_tray_icon'], False)
            self.assertEqual(host.cfg['replace_volume_osd'], False)
            self.assertEqual(hud_actions.get_audio_mixer_mode(host.cfg), 'off')
            self.assertGreaterEqual(sync_mock.call_count, 4)

    def test_build_mixer_mode_submenu_marks_active_mode(self):
        from qt_compat.QtWidgets import QApplication, QMenu
        import hud_actions

        app = QApplication.instance() or QApplication([])

        class Host:
            cfg = {'audio_mixer_enabled': True, 'mixer_tray_icon': True, 'replace_volume_osd': False}
            ui = staticmethod(lambda s: s)

        menu = QMenu()
        sub = hud_actions.build_mixer_mode_submenu(Host(), menu)
        acts = sub.actions()
        self.assertEqual([a.data() for a in acts], ['off', 'hud', 'tray', 'replace'])
        self.assertEqual([a.data() for a in acts if a.isChecked()], ['tray'])
        menu.deleteLater()
        app.processEvents()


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

    def test_tray_wheel_hit_and_icon_rendering(self):
        from qt_compat.QtWidgets import QApplication
        from volume_osd_hook import make_mixer_tray_icon, tray_wheel_hit

        _app = QApplication.instance() or QApplication([])
        rect = (100, 1000, 128, 1028)
        up_data = (120 & 0xFFFF) << 16
        dn_data = ((-120) & 0xFFFF) << 16
        self.assertEqual(tray_wheel_hit(rect, 0x020A, 110, 1010, up_data), 1)
        self.assertEqual(tray_wheel_hit(rect, 0x020A, 110, 1010, dn_data), -1)
        self.assertEqual(tray_wheel_hit(rect, 0x020A, 50, 1010, up_data), 0)
        self.assertEqual(tray_wheel_hit(rect, 0x0200, 110, 1010, up_data), 0)
        self.assertEqual(tray_wheel_hit(rect, 0x020A, 110, 1010, 0), 0)
        self.assertEqual(tray_wheel_hit(None, 0x020A, 110, 1010, up_data), 0)

        for muted, lvl in ((True, 50), (False, 0), (False, 10), (False, 50), (False, 90)):
            icon = make_mixer_tray_icon(muted=muted, level_pct=lvl)
            self.assertFalse(icon.isNull())

    def test_controller_tray_wheel_and_middle_mute(self):
        from qt_compat.QtWidgets import QApplication, QWidget
        from types import SimpleNamespace as NS
        from volume_osd_hook import VolumeOsdController

        app = QApplication.instance() or QApplication([])
        state = {'vol': 50, 'muted': False}
        hooks = []

        class FakeWheelHook:
            def __init__(self, on_wheel):
                self.on_wheel = on_wheel
                self.started = False
                self.stopped = False
                self.rect = None
                hooks.append(self)

            def set_rect(self, r):
                self.rect = r

            def start(self):
                self.started = True

            def stop(self):
                self.stopped = True

        class FakeBackend:
            def snapshot(self, include_inactive=False):
                return NS(
                    master_volume=state['vol'],
                    master_muted=state['muted'],
                    default_device_id='dev1',
                    devices=[NS(id='dev1', name='Speakers')],
                )

            def set_master_volume(self, pct):
                state['vol'] = pct
                return True

            def set_master_mute(self, muted):
                state['muted'] = muted
                return True

            def release(self):
                pass

        host = QWidget()
        host.cfg = {
            'audio_mixer_enabled': True,
            'replace_volume_osd': False,
            'mixer_tray_icon': True,
            'volume_osd_mode': 'osd',
            'volume_osd_step': 2,
            'wheel_volume_step': 5,
        }
        host.current_theme = {}
        host.ui = lambda s: s
        ctrl = VolumeOsdController(
            host,
            api_factory=lambda: FakeVolumeApi(),
            backend_factory=FakeBackend,
            wheel_hook_factory=FakeWheelHook,
        )
        ctrl.apply_config()
        self.assertEqual(len(hooks), 1)
        self.assertTrue(hooks[0].started)

        near_tray_calls = []
        orig_show = ctrl._ensure_popup().show_level

        def _spy_show(pct, muted, dev='', near_tray=False):
            near_tray_calls.append(near_tray)
            return orig_show(pct, muted, dev, near_tray=near_tray)

        with patch.object(ctrl._popup, 'show_level', side_effect=_spy_show):
            ctrl._handle_action('tray_down')
            self.assertEqual(state['vol'], 45)
            ctrl._handle_action('tray_mute')
            self.assertTrue(state['muted'])
            ctrl._handle_action('tray_mute')
            self.assertFalse(state['muted'])
            self.assertEqual(state['vol'], 45)
            ctrl._handle_action('tray_mute')
            self.assertTrue(state['muted'])
            ctrl._handle_action('tray_up')
            self.assertFalse(state['muted'])
            self.assertEqual(state['vol'], 50)
        self.assertEqual(near_tray_calls, [True, True, True, True, True])
        if ctrl._tray._tray is not None:
            self.assertIn('50%', ctrl._tray._tray.toolTip())

        host.cfg['mixer_tray_icon'] = False
        ctrl.apply_config()
        self.assertTrue(hooks[0].stopped)

        ctrl.teardown()
        host.deleteLater()
        app.processEvents()


if __name__ == '__main__':
    unittest.main()
