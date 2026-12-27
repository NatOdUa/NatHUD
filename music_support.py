"""Portable, Qt-independent support for the NatHUD music layer.
All HTTP calls are synchronous by design: invoke only from a background job.
"""
import hashlib
import json
import logging
import math
import os
import secrets
import tempfile
import threading
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import requests
from recovery_version import BUILD_ID

log = logging.getLogger(__name__)


def assert_finite_json(value):
    # Walk nested unknown extension fields too, before replacing the last good file.
    if isinstance(value,float) and not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    if isinstance(value,dict):
        for child in value.values():assert_finite_json(child)
    elif isinstance(value,(list,tuple)):
        for child in value:assert_finite_json(child)


def atomic_json_write(path, value):
    """Replace within the same directory; preserve last good file on failure."""
    assert_finite_json(value)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.nathud-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def read_json_object(path, max_bytes=2 * 1024 * 1024):
    with open(path, 'rb') as file:
        data = file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError('JSON file exceeds size limit')
    def reject_constant(_):raise ValueError("non-finite JSON value")
    def finite_float(text):
        value=float(text)
        if not math.isfinite(value):raise ValueError("non-finite JSON number")
        return value
    obj = json.loads(data,parse_constant=reject_constant,parse_float=finite_float)
    if not isinstance(obj, dict):
        raise ValueError('JSON object expected')
    return obj


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC', str(text or '')).casefold().split())


def lyrics_key(title, artist, duration=0):
    try:
        secs = float(duration or 0)
        secs = int(round(secs)) if math.isfinite(secs) and secs > 0 else 0
    except (ValueError, TypeError, OverflowError):
        secs = 0
    return (normalized(title), normalized(artist), secs)


class LyricsDiskCache:
    """Only positive matches; per-profile, bounded, offline-readable.
    No credentials, no new requests; key is a hash of track metadata.
    """
    MAX_BYTES = 256 * 1024
    MAX_FILES = 256
    _lock = threading.RLock()

    def __init__(self, directory):
        self.directory = Path(directory)

    def _path(self, key):
        name = hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
        return self.directory / (name + '.json')

    def get(self, key):
        with self._lock:
            try:
                obj = read_json_object(self._path(key), self.MAX_BYTES)
                if obj.get('key') != list(key):
                    return None
                result = {k: obj.get(k, '') for k in ('synced', 'plain')}
                if not all(isinstance(v, str) for v in result.values()) or not any(result.values()):
                    return None
                # LRU by most recent successful read.
                try:
                    os.utime(self._path(key), None)
                except OSError:
                    pass
                return result
            except (OSError, ValueError, TypeError):
                return None

    def put(self, key, result):
        if not result or not key[0]:
            return False
        obj = {'key': list(key), **{k: result.get(k, '') for k in ('synced', 'plain')}}
        if not all(isinstance(obj[k], str) for k in ('synced', 'plain')) or not (obj['synced'] or obj['plain']):
            return False
        if len(json.dumps(obj, ensure_ascii=False, indent=2).encode()) > self.MAX_BYTES:
            return False
        with self._lock:
            try:
                atomic_json_write(self._path(key), obj)
                entries = sorted(self.directory.glob('*.json'), key=lambda p: p.stat().st_mtime_ns, reverse=True)
                for path in entries[self.MAX_FILES:]:
                    path.unlink(missing_ok=True)
                return True
            except (OSError, ValueError):
                return False


def fetch_lyrics(title, artist, duration=0, cache=None, *, http=requests):
    key = lyrics_key(title, artist, duration)
    if not key[0]:
        return None
    if cache is not None:
        hit = cache.get(key)
        if hit is not None:
            return hit
    params = {'track_name': title, 'artist_name': artist or ''}
    if key[2]:
        params['duration'] = key[2]
    try:
        with http.get('https://lrclib.net/api/get', params=params,
                      headers={'User-Agent': f'NatHUD/{BUILD_ID.split()[0]}'}, timeout=(3, 4),
                      allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                return None
            data = _bounded_json(response, LyricsDiskCache.MAX_BYTES)
        result = {k: data.get(src) or '' for k, src in (('synced', 'syncedLyrics'), ('plain', 'plainLyrics'))}
        if not all(isinstance(v, str) for v in result.values()) or not any(result.values()):
            return None
        if cache is not None:
            cache.put(key, result)
        return result
    except (OSError, ValueError, TypeError, requests.RequestException):
        return None


def _bounded_bytes(response, limit):
    data = bytearray()
    for chunk in response.iter_content(chunk_size=16384):
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError('response too large')
    return bytes(data)


def _bounded_json(response, limit=512 * 1024):
    value = json.loads(_bounded_bytes(response, limit))
    if not isinstance(value, dict):
        raise ValueError('JSON object expected')
    return value


class NavidromeClient:
    """Explicit configured server only; no credential forwarding on redirects."""
    def __init__(self, cfg, *, http=requests):
        self.url = str(cfg.get('navidrome_url') or '').rstrip('/')
        self.user = str(cfg.get('navidrome_user') or '')
        # Scope environment credentials to the explicitly configured server and account.
        env_url = os.environ.get('NATHUD_NAVIDROME_URL','').rstrip('/')
        env_user = os.environ.get('NATHUD_NAVIDROME_USER','')
        scoped = env_url == self.url and env_user == self.user and bool(env_url and env_user)
        self.password = str(os.environ.get('NATHUD_NAVIDROME_PASSWORD','') if scoped and 'NATHUD_NAVIDROME_PASSWORD' in os.environ else cfg.get('_navidrome_runtime_password') or cfg.get('navidrome_pass') or '')
        self.http = http

    @property
    def configured(self):
        try:
            url = urlsplit(self.url)
            return bool(self.user and self.password and url.scheme in ('https', 'http') and url.hostname
                        and not (url.username or url.password or url.query or url.fragment))
        except ValueError:
            return False

    def _params(self, **params):
        salt = secrets.token_hex(8)
        return {'u': self.user, 't': hashlib.md5((self.password + salt).encode()).hexdigest(),
                's': salt, 'v': '1.16.1', 'c': 'NatHUD', **params}

    def _api(self, endpoint, **params):
        if not self.configured:
            return None
        try:
            with self.http.get(self.url + '/rest/' + endpoint, params=self._params(f='json', **params),
                               timeout=(3, 4), allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    return None
                payload = _bounded_json(response).get('subsonic-response')
            if isinstance(payload, dict) and payload.get('status') == 'ok':
                return payload
        except (OSError, ValueError, TypeError, requests.RequestException):
            pass
        return None

    def starred(self, song_id):
        if not song_id:
            return None
        data = self._api('getSong', id=song_id)
        song = data.get('song') if data else None
        return bool(song.get('starred')) if isinstance(song, dict) and song.get('id') == song_id else None

    def set_starred(self, song_id, enable):
        return bool(song_id and self._api('star' if enable else 'unstar', id=song_id) is not None)

    def rating(self, song_id):
        if not song_id:
            return None
        data = self._api('getSong', id=song_id)
        song = data.get('song') if data else None
        if not isinstance(song, dict) or song.get('id') != song_id:
            return None
        rv = song.get('userRating')
        if rv is None:
            return 0
        if isinstance(rv, bool) or not isinstance(rv, (int, float)):
            return None
        n = int(rv)
        return n if 0 <= n <= 5 else None

    def set_rating(self, song_id, rating):
        if type(rating) is not int or not 0 <= rating <= 5:
            return False
        return bool(song_id and self._api('setRating', id=song_id, rating=rating) is not None)

    def unique_song(self, title, artist, album=None, duration=None):
        # Never mutate a first/fuzzy search result: title + artist must both match.
        if not normalized(title) or not normalized(artist):
            return None
        data = self._api('search3', query=title, songCount=50, albumCount=0, artistCount=0)
        result = data.get('searchResult3', {}) if data else {}
        songs = result.get('song', []) if isinstance(result, dict) else []
        if not isinstance(songs, list):
            return None
        # Full result page is potentially truncated; refuse even a seemingly unique hit.
        if len(songs) >= 50:
            return None
        def matches(song):
            if not isinstance(song, dict) or not isinstance(song.get('id'), str) or not song['id']:
                return False
            if normalized(song.get('title')) != normalized(title) or normalized(song.get('artist')) != normalized(artist):
                return False
            if normalized(album) and normalized(song.get('album')) != normalized(album):
                return False
            try:
                target = float(duration or 0)
                if math.isfinite(target) and target > 0:
                    actual = float(song.get('duration'))
                    if not math.isfinite(actual) or abs(actual - target) > 3:
                        return False
            except (ValueError, TypeError, OverflowError):
                return False
            return True
        ids = {song['id'] for song in songs if matches(song)}
        return next(iter(ids)) if len(ids) == 1 else None

    def cover(self, song_id):
        if not self.configured or not song_id:
            return None
        try:
            with self.http.get(self.url + '/rest/getCoverArt.view', params=self._params(id=song_id, size=600),
                               timeout=(3, 4), allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    return None
                content_type = response.headers.get('Content-Type', '').lower()
                if not content_type.startswith('image/'):
                    return None
                return _bounded_bytes(response, 4 * 1024 * 1024)
        except (OSError, ValueError, TypeError, requests.RequestException):
            return None


class SingleFlight:
    """One bounded daemon job per channel; UI consumes results from its own thread.
    No Qt object is touched by the worker. Never replaces an unread result.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._busy = False
        self._closed = False
        self._result = None

    @property
    def busy(self):
        with self._lock:
            return self._busy or self._result is not None

    def submit(self, key, fn, *args):
        with self._lock:
            if self._closed or self._busy or self._result is not None:
                return False
            self._busy = True
        def run():
            try:
                value = fn(*args)
            except Exception as exc:
                logging.getLogger('NatHUD').warning('Background job failed: %s',type(exc).__name__)
                value = None
            with self._lock:
                if not self._closed:
                    self._result = (key, value)
                self._busy = False
        try:
            threading.Thread(target=run, name='NatHUDMusicJob', daemon=True).start()
        except RuntimeError:
            with self._lock:
                self._busy = False
            return False
        return True

    def take(self):
        with self._lock:
            value, self._result = self._result, None
            return value


    def close(self):
        with self._lock:
            self._closed = True
            self._result = None


def trusted_song_id(path, configured_url):
    # Never infer a new authentication endpoint from untrusted MPV metadata.
    try:
        media = urlsplit(path)
        base = urlsplit(configured_url)
        if media.scheme not in ('http', 'https') or not media.hostname or not base.hostname:
            return None
        def origin(url):
            return (url.scheme, url.hostname, url.port or (443 if url.scheme == 'https' else 80))
        if origin(media) != origin(base) or media.username or media.password or media.fragment:
            return None
        base_path = base.path.rstrip('/')
        if media.path not in (base_path + '/rest/stream', base_path + '/rest/stream.view'):
            return None
        ids = parse_qs(media.query).get('id', [])
        return ids[0] if len(ids) == 1 and ids[0] else None
    except (TypeError, ValueError):
        return None



def artwork_identity(app_id, title, artist, album):
    return tuple(normalized(value) for value in (app_id, title, artist, album))


def toggle_confirmed_star(client, song_id, title, artist, album=None, duration=None, valid=lambda:True):
    if not valid():return None
    if not song_id:
        song_id = client.unique_song(title, artist, album, duration)
    if not song_id:
        return None
    old = client.starred(song_id)
    if old is None or not valid() or not client.set_starred(song_id, not old):
        return None
    # API status ok does not establish actual stored state. Never retry mutation blindly.
    actual = client.starred(song_id)
    return actual if actual is (not old) else None


def toggle_confirmed_dislike(client, song_id, title, artist, album=None, duration=None,
                             valid=lambda: True, unstar_on_dislike=True):
    if not valid():
        return None
    if not song_id:
        song_id = client.unique_song(title, artist, album, duration)
    if not song_id:
        return None
    old = client.rating(song_id)
    if old is None or not valid():
        return None
    desired = 0 if old == 1 else 1
    if not client.set_rating(song_id, desired):
        return None
    if desired == 1 and unstar_on_dislike and valid():
        if client.starred(song_id) is True:
            client.set_starred(song_id, False)
    actual = client.rating(song_id)
    return actual if actual == desired else None
