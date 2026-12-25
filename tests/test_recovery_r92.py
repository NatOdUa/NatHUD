"""R9.2 targeted regression tests: snap distance, browser repeat/speed, and button capabilities."""
import asyncio
from types import SimpleNamespace
import unittest

import browser_bridge
from desktop_mode import snap_position
from hud_layouts import HudLayouts
from hud_state_view import HudStateView
from network_media.adapters.browser import BrowserAdapter
from network_media.models import Capability, Command, DeviceInfo, MediaSnapshot, validate_command_args


class DummyView(HudLayouts, HudStateView):
    def __init__(self, width=340, height=95, index=0):
        self._w = width
        self._h = height
        self.cfg = {
            'btn_visible_star': True,
            'btn_visible_repeat': True,
            'btn_visible_lyrics': True,
            'btn_visible_speed': True,
        }
        self._cap_vis = (True, True, True)
        self.stack = SimpleNamespace(currentIndex=lambda: index)
        self.calls = []

    def width(self):
        return self._w

    def height(self):
        return self._h

    def _update_responsive_layout(self, w, h):
        self.calls.append(('wide', w, h, self._cap_vis))

    def _update_card_responsive_layout(self, w, h):
        self.calls.append(('card', w, h, self._cap_vis))

    def _update_strip_responsive_layout(self, w, h):
        self.calls.append(('strip', w, h, self._cap_vis))


class R92BehaviorTests(unittest.TestCase):
    def test_snap_position_uses_ergonomic_threshold(self):
        # 12 px inside workarea edge now snaps with default 16 px threshold
        self.assertEqual(snap_position((12, 50, 320, 48), (0, 0, 2560, 1440), True), (0, 50))
        self.assertEqual(snap_position((25, 1380, 320, 48), (0, 0, 2560, 1440), True), (25, 1392))
        # Outside threshold stays put
        self.assertEqual(snap_position((25, 25, 320, 48), (0, 0, 2560, 1440), True), (25, 25))
        # Disabled never snaps
        self.assertEqual(snap_position((5, 5, 320, 48), (0, 0, 2560, 1440), False), (5, 5))

    def test_command_validation_and_browser_repeat_speed_roundtrip(self):
        self.assertIsNone(validate_command_args('set_repeat', {'enabled': True}))
        self.assertIsNotNone(validate_command_args('set_repeat', {'enabled': 'track'}))
        self.assertIsNone(validate_command_args('set_speed', {'speed': 1.5}))
        self.assertIsNotNone(validate_command_args('set_speed', {'speed': 0.1}))
        self.assertIsNotNone(validate_command_args('set_speed', {'speed': float('nan')}))

        now = [100.0]
        box = browser_bridge.Mailbox(clock=lambda: now[0])
        old_box = browser_bridge._instance
        browser_bridge._instance = box
        try:
            state = {
                'session': 's1:1',
                'track': 'yt:abc',
                'title': 'Demo',
                'playing': True,
                'muted': False,
                'volume': 70,
                'position': 10.0,
                'duration': 120.0,
                'actions': ['play', 'pause', 'set_repeat', 'set_speed'],
                'loop': False,
                'speed': 1.0,
                'protocol': 2,
                'seeking': False,
            }
            self.assertIsNone(box.exchange({'state': state}))
            dev = DeviceInfo(stable_id=browser_bridge.TARGET, friendly_name='Browser', protocol='browser', address='127.0.0.1', port=browser_bridge.PORT)
            adapter = BrowserAdapter(dev, generation=1)
            adapter.mailbox = box

            snap = asyncio.run(adapter.poll_status())
            self.assertIn(Capability.REPEAT, snap.capabilities)
            self.assertIn(Capability.SPEED, snap.capabilities)
            self.assertEqual(snap.repeat_mode, 'off')
            self.assertEqual(snap.playback_rate, 1.0)

            cmd = Command(target_id=dev.stable_id, action='set_repeat', args={'enabled': True}, session_id=snap.session_id)
            async def drive_repeat():
                task = asyncio.create_task(adapter.execute_command(cmd))
                await asyncio.sleep(0.02)
                pending = box.exchange({'state': state})
                self.assertEqual(pending['action'], 'set_repeat')
                self.assertEqual(pending['args'], {'enabled': True})
                updated = dict(state, loop=True)
                self.assertIsNone(box.exchange({'state': updated, 'ack': {'id': pending['id'], 'status': 'acknowledged', 'readback': 2}}))
                return await task

            res = asyncio.run(drive_repeat())
            self.assertEqual(res.status, 'acknowledged')
            snap2 = asyncio.run(adapter.poll_status())
            self.assertEqual(snap2.repeat_mode, 'track')

            cmd_spd = Command(target_id=dev.stable_id, action='set_speed', args={'speed': 1.5}, session_id=snap2.session_id)
            async def drive_speed():
                task = asyncio.create_task(adapter.execute_command(cmd_spd))
                await asyncio.sleep(0.02)
                pending = box.exchange({'state': dict(state, loop=True)})
                self.assertEqual(pending['action'], 'set_speed')
                updated = dict(state, loop=True, speed=1.5)
                self.assertIsNone(box.exchange({'state': updated, 'ack': {'id': pending['id'], 'status': 'acknowledged', 'readback': 2}}))
                return await task

            res_spd = asyncio.run(drive_speed())
            self.assertEqual(res_spd.status, 'acknowledged')
            snap3 = asyncio.run(adapter.poll_status())
            self.assertEqual(snap3.playback_rate, 1.5)
        finally:
            browser_bridge._instance = old_box

    def test_capability_visibility_hides_unsupported_buttons_and_preserves_user_prefs(self):
        v = DummyView(index=2)
        self.assertTrue(v._layout_cfg()['btn_visible_star'])
        self.assertTrue(v._layout_cfg()['btn_visible_repeat'])
        self.assertTrue(v._layout_cfg()['btn_visible_speed'])

        v._apply_capability_visibility(False, False, False)
        self.assertEqual(len(v.calls), 1)
        self.assertEqual(v.calls[0][0], 'card')
        lcfg = v._layout_cfg()
        self.assertFalse(lcfg['btn_visible_star'])
        self.assertFalse(lcfg['btn_visible_repeat'])
        self.assertFalse(lcfg['btn_visible_speed'])
        # User config itself must remain untouched
        self.assertTrue(v.cfg['btn_visible_star'])
        self.assertTrue(v.cfg['btn_visible_repeat'])
        self.assertTrue(v.cfg['btn_visible_speed'])

        # Restoring capability restores visibility
        v._apply_capability_visibility(False, True, True)
        lcfg2 = v._layout_cfg()
        self.assertFalse(lcfg2['btn_visible_star'])
        self.assertTrue(lcfg2['btn_visible_repeat'])
        self.assertTrue(lcfg2['btn_visible_speed'])
        self.assertTrue(lcfg2['btn_visible_vol'])
        self.assertTrue(lcfg2['btn_visible_mute'])
        self.assertTrue(lcfg2['btn_visible_lyrics'])

        # Hiding volume, mute and lyrics also leaves user config intact
        v._apply_capability_visibility(True, True, True, vol_ok=False, mute_ok=False, lyrics_ok=False)
        lcfg3 = v._layout_cfg()
        self.assertFalse(lcfg3['btn_visible_vol'])
        self.assertFalse(lcfg3['btn_visible_mute'])
        self.assertFalse(lcfg3['btn_visible_lyrics'])
        self.assertTrue(lcfg3['btn_visible_star'])


if __name__ == '__main__':
    unittest.main()
