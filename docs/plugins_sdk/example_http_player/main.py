"""Clean example HTTP JSON player plugin for NatHUD (stdlib only)."""
from __future__ import annotations

import json
import urllib.request


class Plugin:
    def __init__(self, api):
        self.api = api

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        base = str(self.api.get_setting('url', '') or '').rstrip('/')
        if not base.startswith(('http://', 'https://')):
            raise ValueError('Invalid Server URL')
        headers = {'Accept': 'application/json'}
        token = str(self.api.get_setting('token', '') or '').strip()
        if token:
            headers['Authorization'] = f'Bearer {token}'
        data = None
        if payload is not None:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def get_state(self) -> dict:
        return self._request('GET', '/state')

    def get_actions(self) -> list[dict]:
        return [{'id': 'ping', 'label': 'Ping Server', 'group': 'Tools'}]

    def on_command(self, action: str, value=None):
        if action == 'custom:ping':
            self._request('GET', '/state')
            return True, 'OK'
        self._request('POST', '/cmd', {'action': action, 'value': value})
        return True, ''
