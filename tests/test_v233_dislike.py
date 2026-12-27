"""Unit tests for NatHUD v2.33.0: Dislike / 1-star rating across Feishin, Navidrome, Browser, and UI."""
from __future__ import annotations

import ast
import asyncio
import pathlib
import unittest
from unittest.mock import patch

import browser_bridge
from feishin_remote import FeishinRemoteSession, feishin_remote_toggle_dislike
from hotkey_support import DEFAULT_BINDINGS, LABELS
from hud_ux import strip_extras
from music_support import NavidromeClient, toggle_confirmed_dislike
from native_volume_pool import FeishinRemoteWatcher
from network_media.models import Capability, validate_command_args

ROOT = pathlib.Path(__file__).resolve().parent.parent


class _FakeWs:
    def __init__(self, messages=None):
        self.messages = list(messages or [])
        self.sent = []
        self.closed = False

    async def receive_json(self):
        return self.messages.pop(0)

    async def send_json(self, payload):
        self.sent.append(payload)

    async def close(self):
        self.closed = True


class _FakeSession:
    last_instance = None

    def __init__(self, port, username='', password=''):
        self.port = port
        self.state = {
            'song': {
                'id': 'song-1',
                'name': 'Track A',
                'artistName': 'Artist X',
                'userFavorite': True,
                'userRating': 0,
            }
        }
        self.sent = []
        self._queue = []
        _FakeSession.last_instance = self

    async def connect(self):
        return dict(self.state)

    async def send_rating(self, song_id, rating):
        self.sent.append(('rating', song_id, rating))
        self._queue.append({'event': 'rating', 'data': {'id': song_id, 'rating': rating}})
        return 'sent'

    async def send_favorite(self, song_id, favorite):
        self.sent.append(('favorite', song_id, favorite))
        self._queue.append({'event': 'favorite', 'data': {'id': song_id, 'favorite': favorite}})
        return 'sent'

    async def receive(self):
        return self._queue.pop(0)

    async def close(self):
        pass


class _DummyCtx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeNavidrome:
    def __init__(self, rating=0, starred=True):
        self._rating = rating
        self._starred = starred
        self.calls = []

    def rating(self, song_id):
        return self._rating

    def set_rating(self, song_id, value):
        self.calls.append(('set_rating', song_id, value))
        self._rating = value
        return True

    def starred(self, song_id):
        return self._starred

    def set_starred(self, song_id, value):
        self.calls.append(('set_starred', song_id, value))
        self._starred = value
        return True

    def unique_song(self, *args):
        return 'nav-1'


class TestV233Dislike(unittest.TestCase):
    def test_feishin_session_rating_receive_and_send(self):
        sess = FeishinRemoteSession(4333)
        sess.state = {'song': {'id': 's1', 'userRating': 0}}
        sess.ws = _FakeWs([{'event': 'rating', 'data': {'id': 's1', 'rating': 1}}])

        async def run():
            await sess.receive()
            self.assertEqual(sess.state['song']['userRating'], 1)
            await sess.send_rating('s1', 1)
            await sess.send_rating('s1', 0)

        asyncio.run(run())
        self.assertEqual(
            sess.ws.sent,
            [
                {'event': 'rating', 'id': 's1', 'rating': 1},
                {'event': 'rating', 'id': 's1', 'rating': 0},
            ],
        )

    def test_feishin_toggle_dislike_clears_favorite(self):
        with patch('socket.create_connection', return_value=_DummyCtx()):
            res = feishin_remote_toggle_dislike(
                4333, 'song-1', 1, {'title': 'Track A', 'artist': 'Artist X'}, 'Track A',
                clear_favorite=True, session_factory=_FakeSession,
            )
        self.assertEqual(res, 1)
        self.assertEqual(
            _FakeSession.last_instance.sent,
            [('rating', 'song-1', 1), ('favorite', 'song-1', False)],
        )

    def test_feishin_watcher_rating_snapshot_keeps_fav_snapshot_intact(self):
        w = FeishinRemoteWatcher()
        w._target = (4333, 0)
        w._state = {
            'song': {
                'id': 's9', 'name': 'Song', 'artistName': 'Band',
                'userFavorite': True, 'userRating': 1, 'imageUrl': 'http://x/c.png',
            }
        }
        self.assertEqual(w.snapshot(4333, {'title': 'Song', 'artist': 'Band'}, 'Song'), ('s9', True, 'http://x/c.png'))
        self.assertEqual(w.rating_snapshot(4333, {'title': 'Song', 'artist': 'Band'}, 'Song'), ('s9', 1))

    def test_navidrome_toggle_confirmed_dislike_unstars_and_toggles_off(self):
        client = _FakeNavidrome(rating=0, starred=True)
        self.assertEqual(toggle_confirmed_dislike(client, 'nav-1', 'T', 'A'), 1)
        self.assertEqual(client.calls, [('set_rating', 'nav-1', 1), ('set_starred', 'nav-1', False)])
        self.assertEqual(toggle_confirmed_dislike(client, 'nav-1', 'T', 'A'), 0)

    def test_navidrome_set_rating_rejects_invalid_values(self):
        nc = NavidromeClient({'navidrome_url': 'http://127.0.0.1:4533', 'navidrome_user': 'u', 'navidrome_pass': 'p'})
        self.assertFalse(nc.set_rating('s1', 6))
        self.assertFalse(nc.set_rating('s1', -1))
        self.assertFalse(nc.set_rating('s1', True))

    def test_browser_bridge_set_dislike_contract(self):
        self.assertIn('set_dislike', browser_bridge.ACTIONS)
        self.assertEqual(Capability.DISLIKE, 'dislike')
        self.assertIsNone(validate_command_args('set_dislike', {'disliked': True}))
        self.assertIsNotNone(validate_command_args('set_dislike', {'disliked': 1}))
        mb = browser_bridge.Mailbox(clock=lambda: 10.0)
        state = {
            'session': 's:1', 'track': 'vid1', 'title': 'Demo', 'playing': True,
            'muted': False, 'volume': 50, 'position': 5, 'duration': 120,
            'actions': ['play', 'pause', 'set_dislike'], 'protocol': 2,
            'seeking': False, 'disliked': False,
        }
        mb.exchange({'state': state})
        self.assertTrue(mb.submit('c1', 1, 'set_dislike', {'disliked': True}, 's:1', 15.0))
        self.assertFalse(mb.submit('c2', 1, 'set_dislike', {'disliked': 'yes'}, 's:1', 15.0))

    def test_defaults_hotkeys_and_strip_extras(self):
        self.assertIn('toggle_dislike', DEFAULT_BINDINGS)
        self.assertEqual(DEFAULT_BINDINGS['toggle_dislike'], '')
        self.assertIn('toggle_dislike', LABELS)
        self.assertNotIn('dislike', strip_extras(480, 48, {}))
        self.assertIn('dislike', strip_extras(480, 48, {'btn_visible_dislike': True}))

    def test_hud_actions_toggle_and_sync_dislike_with_singleflight(self):
        import time
        import hud_actions
        from music_support import SingleFlight

        toasts = []
        star_updates = []
        captured = {}

        class _DummyHud:
            def __init__(self):
                self.cfg = {'feishin_native_volume': True, 'feishin_remote_port': 4333, 'dislike_auto_skip': False}
                self._dislike_identity = ('feishin', 'feishin', '', 'Song', 'Artist', '', '', 'Album', 120)
                self._star_identity = self._dislike_identity
                self._remote_dislike_song_id = 's-remote-1'
                self._remote_star_song_id = 's-remote-1'
                self._feishin_remote_star_meta = ({'title': 'Song'}, 'Song')
                self._feishin_remote_star_binding = True
                self._local_nav_epoch = 1
                self._starred = True
                self._disliked = False
                self._dislike_rating = 0
                self._dislike_checked = True
                self._dislike_job = SingleFlight()
            def _command_source(self): return 'feishin'
            def _local_target_key(self): return ('mpv', '\\\\.\\pipe\\mpv', 'http://x', 1)
            def _show_toast(self, msg): toasts.append(msg)
            def _update_star_btn(self): star_updates.append(self._starred)

        def _fake_remote_toggle(port, song_id, desired, meta, mt, valid, *, clear_favorite=False):
            captured.update(port=port, song_id=song_id, desired=desired, clear_favorite=clear_favorite)
            return desired

        hud = _DummyHud()
        with patch('feishin_remote.feishin_remote_toggle_dislike', side_effect=_fake_remote_toggle):
            hud_actions.toggle_dislike(hud)
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                hud_actions.sync_dislike_state(hud, hud._dislike_identity)
                if hud._disliked:
                    break
                time.sleep(0.02)
        self.assertEqual(captured, {'port': 4333, 'song_id': 's-remote-1', 'desired': 1, 'clear_favorite': True})
        self.assertTrue(hud._disliked)
        self.assertFalse(hud._starred)
        self.assertEqual(star_updates, [False])
        self.assertTrue(any('1★' in t for t in toasts))

    def test_invariants_lines_hud_settings_and_no_ru_flag(self):
        main_src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        self.assertLess(len(main_src.splitlines()), 4100)
        settings_tree = ast.parse((ROOT / 'hud_settings.py').read_text(encoding='utf-8'))
        cls = next(n for n in settings_tree.body if isinstance(n, ast.ClassDef) and n.name == 'HudSettings')
        methods = [n.name for n in cls.body if isinstance(n, ast.FunctionDef)]
        self.assertEqual(len(methods), 4, f'HudSettings methods: {methods}')
        for rel in ('nathud.pyw', 'hud_settings.py', 'hud_actions.py', 'ui_locale.py', 'browser_extension/worker.js'):
            self.assertNotIn('\U0001f1f7\U0001f1fa', (ROOT / rel).read_text(encoding='utf-8'), rel)


if __name__ == '__main__':
    unittest.main()
