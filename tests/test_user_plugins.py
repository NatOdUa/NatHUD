"""Tests for NatHUD opt-in user plugins manager & secret isolation."""
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from user_plugins import PluginManager, PluginSecretStore, is_valid_plugin_id, sanitize_state


class TestUserPlugins(unittest.TestCase):
    def test_plugin_id_and_sanitize_state(self):
        self.assertTrue(is_valid_plugin_id('example_http_player'))
        self.assertFalse(is_valid_plugin_id('../evil'))
        self.assertFalse(is_valid_plugin_id('Bad Name'))
        st = sanitize_state({'title': 'X' * 999, 'art_url': 'javascript:alert(1)', 'volume': 999, 'duration': float('nan')})
        self.assertEqual(len(st['title']), 512)
        self.assertEqual(st['art_url'], '')
        self.assertEqual(st['volume'], 150)
        self.assertEqual(st['duration'], 0.0)

    def test_discover_load_poll_command_and_secrets_with_example_plugin(self):
        seen_cmds = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a): pass
            def _auth(self): return self.headers.get('Authorization') == 'Bearer tok-123'
            def do_GET(self):
                if not self._auth():
                    self.send_response(401); self.end_headers(); return
                body = json.dumps({
                    'connected': True, 'title': 'Demo Song', 'artist': 'Demo Artist',
                    'position': 12.0, 'duration': 180.0, 'is_playing': True, 'volume': 77,
                }).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def do_POST(self):
                if not self._auth():
                    self.send_response(401); self.end_headers(); return
                ln = int(self.headers.get('Content-Length') or 0)
                seen_cmds.append(json.loads(self.rfile.read(ln).decode('utf-8')))
                body = json.dumps({'ok': True}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                pdir = Path(td) / 'example_http_player'
                pdir.mkdir()
                ex = ROOT / 'docs' / 'plugins_sdk' / 'example_http_player'
                (pdir / 'plugin.json').write_text((ex / 'plugin.json').read_text(encoding='utf-8'), encoding='utf-8')
                (pdir / 'main.py').write_text((ex / 'main.py').read_text(encoding='utf-8'), encoding='utf-8')
                # Invalid traversal-like folder must be ignored
                bad = Path(td) / 'BAD FOLDER'
                bad.mkdir()
                (bad / 'plugin.json').write_text('{}', encoding='utf-8')
                (bad / 'main.py').write_text('', encoding='utf-8')

                mem_store = {}
                secrets = PluginSecretStore(backend=mem_store)
                secrets.set('example_http_player', 'token', 'tok-123')
                pm = PluginManager(Path(td), secret_store=secrets, poll_interval=0.25)
                cfg = {
                    'user_plugins_active': ['example_http_player'],
                    'user_plugins_config': {'example_http_player': {'url': f'http://127.0.0.1:{port}'}},
                }
                pm.sync_from_config(cfg)
                self.assertEqual([p.id for p in pm.list_plugins()], ['example_http_player'])
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline and pm.get_source_state('example_http_player').get('title') != 'Demo Song':
                    time.sleep(0.05)
                st = pm.get_source_state('example_http_player')
                self.assertEqual(st['title'], 'Demo Song')
                self.assertEqual(st['volume'], 77)
                done = threading.Event()
                results = []
                pm.dispatch_command('example_http_player', 'play_pause', None, lambda ok, msg: (results.append((ok, msg)), done.set()))
                self.assertTrue(done.wait(2.0))
                self.assertEqual(results, [(True, '')])
                self.assertEqual(seen_cmds, [{'action': 'play_pause', 'value': None}])
                pm.unload_all()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_broken_plugin_is_isolated(self):
        with tempfile.TemporaryDirectory() as td:
            pdir = Path(td) / 'broken_one'
            pdir.mkdir()
            (pdir / 'plugin.json').write_text(json.dumps({
                'id': 'broken_one', 'name': 'Broken', 'version': '1.0.0', 'provides_source': True
            }), encoding='utf-8')
            (pdir / 'main.py').write_text('raise RuntimeError("boom")\n', encoding='utf-8')
            pm = PluginManager(Path(td), secret_store=PluginSecretStore(backend={}))
            pm.sync_from_config({'user_plugins_active': ['broken_one'], 'user_plugins_config': {}})
            info = pm.get_plugin('broken_one')
            self.assertEqual(info.status, 'error')
            self.assertIn('boom', info.last_error)
            pm.unload_all()


if __name__ == '__main__':
    unittest.main()
