"""Candidate 60c8cc9: source-level profile contract and real local WS fixture.

No Windows GUI / real Feishin renderer / credential manager claim.
No network outside an ephemeral loopback server.
"""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import ast
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from feishin_remote import FeishinRemoteSession, native_volume, native_song_matches, auth_event

ROOT = Path(__file__).resolve().parent.parent

class ProfileContract(unittest.TestCase):
    def setUp(self):
        tree = ast.parse((ROOT / 'nathud.pyw').read_text(encoding='utf-8'))
        wanted = {'get_config_path', '_dev_profile_generation', '_is_dev_build'}
        self.ns = {'os': os, 'sys': SimpleNamespace(argv=['NatHUD_v2.24_Network_DEV_test.exe'], frozen=True,
                    executable='NatHUD_v2.24_Network_DEV_test.exe')}
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted],
                    type_ignores=[]),'profile-contract','exec'), self.ns)

    def test_old_launcher_would_read_different_profile(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'APPDATA':tmp,'NATHUD_DEV_PROFILE':'8','NATHUD_CONFIG_DIR':''}):
            appdata = Path(tmp)/'NatHUD_NetworkDEV'/'config_networkdev.json'
            portable = Path(tmp)/'releases'/'profile_network_dev'
            self.assertEqual(Path(self.ns['get_config_path']()), appdata)
            self.ns['sys'].argv += ['--config-dir', str(portable)]
            self.assertEqual(Path(self.ns['get_config_path']()), portable/'config.json')
            self.assertNotEqual(Path(self.ns['get_config_path']()), appdata)

    def test_explicit_profile_file_wins_and_preserves_existing_bytes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'APPDATA':tmp,'NATHUD_DEV_PROFILE':'8','NATHUD_CONFIG_DIR':str(Path(tmp)/'other')}):
            p = Path(tmp)/'NatHUD_NetworkDEV'/'config_networkdev.json'
            p.parent.mkdir()
            original = b'{"browser_bridge_enabled":true,"x":20,"y":1392,"w":420,"h":48}'
            p.write_bytes(original)
            self.ns['sys'].argv += ['--profile-config',str(p), '--config-dir',str(Path(tmp)/'ignored')]
            self.assertEqual(Path(self.ns['get_config_path']()),p)
            self.assertEqual(p.read_bytes(),original)
            self.assertFalse((Path(tmp)/'ignored').exists())
            self.assertFalse((Path(tmp)/'other').exists())

    def test_public_direct_start_matches_launcher_without_probe_writes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'APPDATA':tmp,'NATHUD_DEV_PROFILE':'','NATHUD_CONFIG_DIR':''}):
            base=Path(tmp)/'installed'
            base.mkdir()
            exe=base/'NatHUD.exe'
            self.ns['sys'].argv=[str(exe)]
            self.ns['sys'].executable=str(exe)
            public=Path(tmp)/'NatHUD'/'config.json'
            self.assertEqual(Path(self.ns['get_config_path']()),public)
            self.assertEqual(list(base.iterdir()),[])
            legacy=base/'config.json'
            legacy.write_bytes(b'{"language":"uk"}')
            self.assertEqual(Path(self.ns['get_config_path']()),legacy)
            public.write_bytes(b'{"language":"ru"}')
            self.assertEqual(Path(self.ns['get_config_path']()),public)
            self.assertEqual(legacy.read_bytes(),b'{"language":"uk"}')
            self.assertEqual(public.read_bytes(),b'{"language":"ru"}')

    def test_replacement_launcher_contract(self):
        s = (ROOT/'START_NATHUD.cmd').read_text(encoding='ascii')
        self.assertIn('set "PROFILE=%APPDATA%\\NatHUD\\config.json"',s)
        self.assertIn('if not exist "%PROFILE%" if exist "%ROOT%config.json"',s)
        self.assertIn('--profile-config "%PROFILE%"',s)
        self.assertNotIn('--config-dir',s)
        self.assertNotIn('copy /y',s.lower())
        self.assertNotIn('del ',s.lower())

class LocalWebSocket(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            from aiohttp import web
        except ImportError:
            self.skipTest('aiohttp unavailable')
        self.web=web
        self.events=[]
        self.state={'song':{'name':'Fixture track'},'volume':40}
        self.auth=auth_event('fixture-user','fixture-pass')
        self.runner=None
        app=web.Application()
        async def ws_handler(req):
            ws=web.WebSocketResponse()
            await ws.prepare(req)
            first=await ws.receive_json()
            self.events.append(first)
            if first!=self.auth:
                await ws.close(code=1008,message=b'authorization rejected')
                return ws
            await ws.send_json({'event':'state','data':self.state})
            async for msg in ws:
                if msg.type.name=='TEXT':
                    event=msg.json();self.events.append(event)
                    if event.get('event')=='volume':
                        self.state['volume']=event['volume']
            return ws
        app.router.add_get('/',ws_handler)
        self.runner=web.AppRunner(app)
        await self.runner.setup()
        self.site=web.TCPSite(self.runner,'127.0.0.1',0)
        await self.site.start()
        self.port=self.site._server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        if self.runner is not None:
            await self.runner.cleanup()

    def client(self,password='fixture-pass'):
        return FeishinRemoteSession(self.port,'fixture-user',password)

    async def test_actual_authenticated_websocket_volume_delta(self):
        session=self.client()
        status=await native_volume(session,lambda:True,'volume_delta',5,
            state_guard=lambda state:native_song_matches(state,{'title':'Fixture track'},''))
        self.assertEqual(status,('sent',45))
        self.assertEqual(self.events,[self.auth,{'event':'volume','volume':45}])
        self.assertEqual(self.state['volume'],45)
        self.assertIsNone(session.ws)
        self.assertIsNone(session.http)

    async def test_wrong_song_no_volume_command(self):
        session=self.client()
        status=await native_volume(session,lambda:True,'volume_delta',5,
            state_guard=lambda state:native_song_matches(state,{'title':'Other track'},''))
        self.assertEqual(status,('rejected',None))
        self.assertEqual(self.events,[self.auth])
        self.assertEqual(self.state['volume'],40)

    async def test_invalid_credentials_no_volume_command(self):
        session=self.client('wrong-pass')
        with self.assertRaises(Exception):
            await native_volume(session,lambda:True,'volume_delta',5)
        self.assertEqual(self.events,[auth_event('fixture-user','wrong-pass')])
        self.assertEqual(self.state['volume'],40)
        self.assertIsNone(session.ws)
        self.assertIsNone(session.http)

if __name__=='__main__': unittest.main(verbosity=2)
