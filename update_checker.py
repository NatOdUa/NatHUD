"""Opt-in GitHub Releases update checker (no background polling, no auto-download)."""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Optional

RELEASES_API_URL = 'https://api.github.com/repos/NatOdUa/NatHUD/releases/latest'
_SEMVER_RE = re.compile(r'^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?\s*$')


def parse_version(text: str) -> Optional[tuple[int, int, int]]:
    if not isinstance(text, str):
        return None
    m = _SEMVER_RE.match(text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def compare_versions(local: str, remote: str) -> Optional[int]:
    """Return 1 if remote > local, 0 if equal, -1 if local > remote, None if invalid."""
    lv = parse_version(local)
    rv = parse_version(remote)
    if lv is None or rv is None:
        return None
    if rv > lv:
        return 1
    if rv < lv:
        return -1
    return 0


def fetch_latest_release(url: str = RELEASES_API_URL, timeout: float = 4.0) -> dict:
    """Perform a single bounded HTTPS GET for latest release metadata."""
    req = urllib.request.Request(url, headers={'User-Agent': 'NatHUD-UpdateCheck/1.0', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(65536)
    data = json.loads(raw.decode('utf-8'))
    tag = str(data.get('tag_name') or '').strip()
    html_url = str(data.get('html_url') or '').strip()
    if not html_url.startswith('https://github.com/'):
        html_url = ''
    return {'tag': tag, 'url': html_url, 'name': str(data.get('name') or tag).strip()}
