"""Tests for VLC, MPC, MPV IPC, Foobar2000 adapters, loop-safe validation, site badges, and SMTC aliases."""
import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

from audio_routing import audio_identity, is_browser
from browser_bridge import Mailbox, VALID_SITES
from media_labels import format_app_name, get_app_icon_str
from network_media.adapters.foobar_beefweb import FoobarBeefwebClient, FoobarDeviceAdapter
from network_media.adapters.mpc import MpcDeviceAdapter, MpcWebClient
from network_media.adapters.mpv_ipc import MpvIpcDeviceAdapter
from network_media.adapters.vlc import VlcDeviceAdapter, VlcHttpClient
from network_media.discovery import is_safe_lan_location
from network_media.local_players import is_safe_local_or_lan_host, is_valid_mpv_pipe
from network_media.models import Capability, Command, ConnectionState, DeviceInfo, PlaybackState


class LocalSafetyTests(unittest.TestCase):
    def test_loopback_and_lan_policy_isolation(self):
        # Strictly preserve LAN-only default for discovery.is_safe_lan_location
        self.assertFalse(is_safe_lan_location('http://127.0.0.1:8080/'))
        self.assertTrue(is_safe_local_or_lan_host('127.0.0.1', 8080))
        self.assertTrue(is_safe_local_or_lan_host('192.168.1.50', 13579))
        self.assertFalse(is_safe_local_or_lan_host('8.8.8.8', 8080))
        self.assertFalse(is_safe_local_or_lan_host('localhost', 8080))
        self.assertFalse(is_safe_local_or_lan_host('127.0.0.1', 0))

    def test_mpv_pipe_validation(self):
        self.assertTrue(is_valid_mpv_pipe(r'\\.\pipe\mpvsocket'))
        self.assertTrue(is_valid_mpv_pipe(r'\\.\pipe\my_mpv-1'))
        self.assertFalse(is_valid_mpv_pipe(r'C:\temp\sock'))
        self.assertFalse(is_valid_mpv_pipe(r'\\server\pipe\mpvsocket'))
        self.assertFalse(is_valid_mpv_pipe(''))


class BrowserBridgeSitesAndLabelsTests(unittest.TestCase):
    def test_extended_valid_sites_and_rejection_of_unknown(self):
        box = Mailbox()
        base = {'session': 's1:d1', 'track': 't1', 'title': 'Song', 'playing': True, 'muted': False, 'volume': 50, 'position': 5, 'duration': 100, 'actions': ['play', 'pause']}
        for site in ('youtube', 'ytm', 'spotify', 'deezer', 'soundcloud', 'yandex', 'apple', 'twitch', 'tidal', 'vk', 'generic'):
            self.assertIn(site, VALID_SITES)
            box.exchange({'state': {**base, 'site': site}})
            self.assertEqual(box.snapshot().get('site'), site)
        box.exchange({'state': {**base, 'site': 'evil-site'}})
        self.assertIsNone(box.snapshot().get('site'))

    def test_expanded_smtc_aliases_and_labels(self):
        self.assertEqual(audio_identity('PotPlayerMini64'), ('potplayermini64.exe', None))
        self.assertEqual(audio_identity('mpc-hc64'), ('mpc-hc64.exe', None))
        self.assertEqual(audio_identity('yandexbrowser'), ('browser.exe', None))
        self.assertTrue(is_browser('yandexbrowser'))
        self.assertEqual(format_app_name('PotPlayerMini64.exe'), 'PotPlayer')
        self.assertEqual(format_app_name('mpc-hc64.exe'), 'MPC-HC')
        self.assertEqual(format_app_name('Plexamp.exe'), 'Plexamp')
        self.assertEqual(get_app_icon_str('PotPlayer'), '🎬')


class DirectDesktopAdaptersTests(unittest.TestCase):
    def test_vlc_adapter_with_mock_http_server(self):
        state = {
            'state': 'playing', 'time': 42, 'length': 180, 'volume': 128, 'rate': 1.25,
            'repeat': False, 'loop': True,
            'information': {'category': {'meta': {'title': 'VLC Song', 'artist': 'Artist', 'album': 'Album'}}},
        }
        seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                seen.append(self.path)
                if 'command=pl_pause' in self.path:
                    state['state'] = 'paused'
                elif 'command=volume&val=' in self.path:
                    state['volume'] = int(self.path.split('val=')[-1].split('&')[0])
                elif 'command=seek&val=' in self.path:
                    state['time'] = int(self.path.split('val=')[-1].split('&')[0])
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(state).encode('utf-8'))

        srv = HTTPServer(('127.0.0.1', 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            dev = DeviceInfo(stable_id=f'vlc:127.0.0.1:{port}', friendly_name='VLC', protocol='vlc', address='127.0.0.1', port=port)
            adapter = VlcDeviceAdapter(dev, 1, client=VlcHttpClient('127.0.0.1', port, password='secret'))
            self.assertTrue(asyncio.run(adapter.connect()))
            snap = asyncio.run(adapter.poll_status())
            self.assertEqual(snap.connection_state, ConnectionState.READY)
            self.assertEqual(snap.playback_state, PlaybackState.PLAYING)
            self.assertEqual(snap.title, 'VLC Song')
            self.assertEqual(snap.volume_pct, 50)
            self.assertEqual(snap.repeat_mode, 'playlist')
            self.assertEqual(snap.playback_rate, 1.25)

            res = asyncio.run(adapter.execute_command(Command(target_id=dev.stable_id, action='set_volume', args={'percent': 75}, generation=1)))
            self.assertEqual(res.status, 'acknowledged')
            res2 = asyncio.run(adapter.execute_command(Command(target_id=dev.stable_id, action='pause', args={}, generation=1)))
            self.assertEqual(res2.status, 'acknowledged')
            self.assertTrue(any('command=volume' in p for p in seen))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_mpc_adapter_with_mock_http_server(self):
        html_vars = '<p id="file">C:\\Videos\\Movie.mkv</p><p id="state">2</p><p id="position">10000</p><p id="duration">120000</p><p id="volumelevel">60</p><p id="muted">0</p>'
        cmds = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith('/command.html'):
                    cmds.append(self.path)
                    self.send_response(200); self.end_headers(); self.wfile.write(b'OK')
                else:
                    self.send_response(200); self.end_headers(); self.wfile.write(html_vars.encode('utf-8'))

        srv = HTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            dev = DeviceInfo(stable_id=f'mpc:127.0.0.1:{port}', friendly_name='MPC', protocol='mpc', address='127.0.0.1', port=port)
            adapter = MpcDeviceAdapter(dev, 1, client=MpcWebClient('127.0.0.1', port))
            self.assertTrue(asyncio.run(adapter.connect()))
            snap = asyncio.run(adapter.poll_status())
            self.assertEqual(snap.title, 'Movie.mkv')
            self.assertEqual(snap.playback_state, PlaybackState.PLAYING)
            self.assertEqual(snap.position_s, 10.0)
            self.assertEqual(snap.duration_s, 120.0)
            self.assertEqual(snap.volume_pct, 60)
            res = asyncio.run(adapter.execute_command(Command(target_id=dev.stable_id, action='seek', args={'seconds': 65}, generation=1)))
            self.assertEqual(res.status, 'acknowledged')
            self.assertTrue(any('wm_command=-1' in c and '00%3A01%3A05' in c for c in cmds))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_foobar_beefweb_adapter_with_mock_http_server(self):
        posts = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                payload = {
                    'player': {
                        'playbackState': 'playing',
                        'playbackMode': 'repeat-track',
                        'activeItem': {'position': 12.5, 'duration': 200.0, 'columns': ['Track A', 'Artist B', 'Album C']},
                        'volume': {'type': 'db', 'min': -100.0, 'max': 0.0, 'value': -6.0, 'isMuted': False},
                    }
                }
                self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps(payload).encode('utf-8'))
            def do_POST(self):
                length = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(length).decode('utf-8') if length else ''
                posts.append((self.path, body))
                self.send_response(204); self.end_headers()

        srv = HTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            dev = DeviceInfo(stable_id=f'foobar:127.0.0.1:{port}', friendly_name='Foobar', protocol='foobar', address='127.0.0.1', port=port)
            adapter = FoobarDeviceAdapter(dev, 1, client=FoobarBeefwebClient('127.0.0.1', port))
            self.assertTrue(asyncio.run(adapter.connect()))
            snap = asyncio.run(adapter.poll_status())
            self.assertEqual(snap.title, 'Track A')
            self.assertEqual(snap.repeat_mode, 'track')
            self.assertIn(Capability.VOLUME_ABSOLUTE, snap.capabilities)
            res = asyncio.run(adapter.execute_command(Command(target_id=dev.stable_id, action='next', args={}, generation=1)))
            self.assertEqual(res.status, 'acknowledged')
            self.assertEqual(posts[0][0], '/api/player/next')
        finally:
            srv.shutdown()
            srv.server_close()

    def test_mpv_ipc_adapter_with_mock_client(self):
        client = MagicMock()
        client.read_snapshot.return_value = {
            'pause': False, 'media-title': 'MPV Film', 'time-pos': 30.0, 'duration': 600.0,
            'volume': 80.0, 'mute': False, 'speed': 1.5, 'loop-file': 'inf',
        }
        client.command.return_value = {'error': 'success'}
        dev = DeviceInfo(stable_id=r'mpv_ipc:\\.\pipe\mpvsocket', friendly_name='MPV', protocol='mpv_ipc', address='127.0.0.1', port=0, location_url=r'\\.\pipe\mpvsocket')
        adapter = MpvIpcDeviceAdapter(dev, 1, client=client)
        self.assertTrue(asyncio.run(adapter.connect()))
        snap = asyncio.run(adapter.poll_status())
        self.assertEqual(snap.title, 'MPV Film')
        self.assertEqual(snap.repeat_mode, 'track')
        self.assertEqual(snap.playback_rate, 1.5)
        res = asyncio.run(adapter.execute_command(Command(target_id=dev.stable_id, action='set_speed', args={'speed': 2.0}, generation=1)))
        self.assertEqual(res.status, 'acknowledged')
        client.command.assert_called_with(['set_property', 'speed', 2.0])


if __name__ == '__main__':
    unittest.main()
