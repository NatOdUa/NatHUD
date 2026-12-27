"""Track-scoped artwork sources; no Qt or media transport writes."""
import hashlib
import asyncio
import math
import re
import time

import requests

from audio_routing import audio_identity

VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}', re.ASCII)
MAX_YOUTUBE_BYTES = 1024 * 1024
MAX_SMTC_BYTES = 4 * 1024 * 1024
MAX_FEISHIN_ART_BYTES = 4 * 1024 * 1024


def _valid_image_magic(data: bytes) -> bool:
    return bool(
        data.startswith(b'\xff\xd8\xff')
        or data.startswith(b'\x89PNG\r\n\x1a\n')
        or (len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP')
        or data.startswith(b'GIF8')
    )


def fetch_feishin_remote_art(image_url, stream_path, session_factory=requests.Session):
    """Fetch Feishin Remote cover art strictly from the same origin as the live MPV stream."""
    from urllib.parse import urljoin, urlsplit
    if not isinstance(image_url, str) or not isinstance(stream_path, str) or not image_url or not stream_path:
        return None
    try:
        su = urlsplit(stream_path)
        if image_url.startswith('/') and not image_url.startswith('//') and su.scheme in ('http', 'https') and su.netloc:
            image_url = urljoin(f'{su.scheme}://{su.netloc}/', image_url)
        iu = urlsplit(image_url)
        if iu.scheme not in ('http', 'https') or iu.scheme != su.scheme:
            return None
        if not iu.hostname or not su.hostname or iu.hostname.casefold() != su.hostname.casefold():
            return None
        default_port = 443 if iu.scheme == 'https' else 80
        if (iu.port or default_port) != (su.port or default_port):
            return None
        with session_factory() as http:
            http.trust_env = False
            with http.get(image_url, timeout=(2, 3), allow_redirects=False, stream=True,
                          headers={'Accept': 'image/*'}) as response:
                ctype = response.headers.get('Content-Type', '').split(';')[0].strip().lower()
                if response.status_code != 200 or not ctype.startswith('image/'):
                    return None
                size = response.headers.get('Content-Length')
                if size is not None and not 0 < int(size) <= MAX_FEISHIN_ART_BYTES:
                    return None
                data = bytearray()
                deadline = time.monotonic() + 5
                for chunk in response.iter_content(chunk_size=16384):
                    if time.monotonic() > deadline or len(data) + len(chunk) > MAX_FEISHIN_ART_BYTES:
                        return None
                    data.extend(chunk)
                raw = bytes(data)
                return raw if _valid_image_magic(raw) else None
    except (OSError, ValueError, TypeError, requests.RequestException):
        return None


def browser_artwork_key(snapshot, device, heartbeat):
    """Use only a fresh, paired, stable video matching the rendered snapshot."""
    if (not snapshot or not device or device.protocol != 'browser'
            or device.stable_id != 'browser:paired-tab'
            or snapshot.target_id != device.stable_id
            or snapshot.connection_state != "ready"
            or snapshot.is_stale or not heartbeat or heartbeat.get('protocol') != 2):
        return None
    video_id, session = heartbeat.get('track'), heartbeat.get('session')
    if (not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id)
            or not isinstance(session, str) or not session or len(session) > 512
            or snapshot.session_id != session + '|' + video_id
            or not snapshot.title or snapshot.title != heartbeat.get('title')):
        return None
    return ('youtube', session, video_id)



def generic_browser_artwork(snapshot, device, heartbeat):
    """Prevent images from a previous track, a different document or ad state."""
    if (not snapshot or not device or device.protocol != 'browser'
            or device.stable_id != 'browser:paired-tab' or snapshot.target_id != device.stable_id
            or snapshot.connection_state != 'ready' or snapshot.is_stale
            or not heartbeat or heartbeat.get('protocol') != 2):
        return None
    session,track=heartbeat.get('session'),heartbeat.get('track')
    image=heartbeat.get('artwork_bytes')
    if (not isinstance(session,str) or not isinstance(track,str) or not track.startswith('html:')
            or snapshot.session_id != session+'|'+track or snapshot.title != heartbeat.get('title')
            or not isinstance(image,bytes) or not 4<=len(image)<=6144):
        return None
    return ('browser-art',session,track,hashlib.sha256(image).hexdigest()),image

def fetch_youtube_thumbnail(video_id, session_factory=requests.Session):
    """Only a fixed public image origin; no tokens, cookies, proxy or redirects."""
    if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
        return None
    try:
        with session_factory() as http:
            http.trust_env = False
            with http.get('https://i.ytimg.com/vi/' + video_id + '/hqdefault.jpg',
                          timeout=(2, 3), allow_redirects=False, stream=True,
                          headers={'Accept': 'image/jpeg'}) as response:
                if (response.status_code != 200 or
                        response.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'image/jpeg'):
                    return None
                size = response.headers.get('Content-Length')
                if size is not None and not 0 < int(size) <= MAX_YOUTUBE_BYTES:
                    return None
                data = bytearray()
                deadline = time.monotonic() + 5
                for chunk in response.iter_content(chunk_size=16384):
                    if time.monotonic() > deadline or len(data) + len(chunk) > MAX_YOUTUBE_BYTES:
                        return None
                    data.extend(chunk)
                return bytes(data) if data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9') else None
    except (OSError, ValueError, TypeError, requests.RequestException):
        return None


def _norm(value):
    return ' '.join(str(value or '').split()).casefold()


def _norm_artist(value):
    return _norm(re.sub(r'\s*[;/\\]\s*', ', ', str(value or '')))


def _duration(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value > 0 else 0.0
    except (ValueError, TypeError, OverflowError):
        return 0.0


def matches_local_track(state, title, artist, album, duration):
    """Never borrow artwork just because another app has a similar title."""
    identity = audio_identity(state.get('app_id'))
    if not state.get('has_session') or not identity or identity[0] not in ('feishin.exe', 'mpv.exe'):
        return False
    if not _norm(title) or _norm(title) != _norm(state.get('title')):
        return False
    a, b = _norm_artist(artist), _norm_artist(state.get('artist'))
    c, d = _norm(album), _norm(state.get('album'))
    x, y = _duration(duration), _duration(state.get('duration'))
    if (a and b and a != b) or (c and d and c != d) or (x and y and abs(x-y) > 3):
        return False
    return bool((a and a == b) or (c and c == d and (not (x and y) or abs(x-y) <= 3)))


async def _session_metadata(session):
    props = await session.try_get_media_properties_async()
    if not props:
        return {}, None
    timeline = session.get_timeline_properties()
    duration = timeline.end_time.total_seconds() if timeline and timeline.end_time else 0
    return dict(has_session=True, app_id=session.source_app_user_model_id,
                title=props.title, artist=props.artist, album=props.album_title,
                duration=duration), props


async def read_matching_local_art(manager, read_thumbnail, title, artist, album, duration, *, binding=None):
    """Read one unambiguous SMTC match without changing the chosen SMTC source."""
    from feishin_navigation import matches_app
    matches = []
    sessions=manager.get_sessions()
    if binding is not None:
        sessions=[session for session in sessions if matches_app(session.source_app_user_model_id,binding)]
        if len(sessions)!=1:return None
    for session in sessions:
        identity = audio_identity(session.source_app_user_model_id)
        if not identity or identity[0] not in ('feishin.exe', 'mpv.exe'):
            continue
        state, props = await _session_metadata(session)
        if matches_local_track(state, title, artist, album, duration):
            matches.append((session, state, props))
    if len(matches) != 1:
        return None
    session, before, props = matches[0]
    if not props.thumbnail:
        return None
    data = await read_thumbnail(props.thumbnail)
    after, _ = await _session_metadata(session)
    if before != after or not matches_local_track(after, title, artist, album, duration):
        return None
    return data if isinstance(data, bytes) and 0 < len(data) <= MAX_SMTC_BYTES else None


def fetch_local_smtc_art(title, artist, album, duration, binding=None):
    """Called exclusively on the background artwork worker."""
    if not binding:return None
    async def fetch():
        from winsdk.windows.media import control as wmc
        from winsdk.windows.storage import streams
        manager = await wmc.GlobalSystemMediaTransportControlsSessionManager.request_async()

        async def read_thumbnail(thumbnail):
            stream = reader = None
            try:
                stream = await thumbnail.open_read_async()
                size = stream.size
                if not 0 < size <= MAX_SMTC_BYTES:
                    return None
                reader = streams.DataReader(stream)
                if await reader.load_async(size) != size:
                    return None
                buffer = bytearray(size)
                reader.read_bytes(buffer)
                return bytes(buffer)
            finally:
                for resource in (reader, stream):
                    try:
                        if resource is not None and hasattr(resource, 'close'):
                            resource.close()
                    except Exception:
                        pass

        return await read_matching_local_art(manager, read_thumbnail, title, artist, album, duration,binding=binding)

    try:
        async def bounded():
            return await asyncio.wait_for(fetch(), timeout=4)
        return asyncio.run(bounded())
    except Exception:
        return None
