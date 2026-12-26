"""Feishin/MPV navigation binding and local source arbitration.
No Qt, WinRT or OS writes. Process inspection is invoked only by background workers.
"""
import asyncio
import time
from audio_routing import audio_identity
from local_transport import finite, probe_mpv_navigation


def _process_key(proc):
    identity = audio_identity(proc.exe())
    if not identity or not identity[1] or not proc.is_running():
        return None
    return (proc.pid, proc.create_time(), *identity)


def _feishin_root(proc):
    """Walk an actual process ancestry, not an executable-name substring."""
    root = None
    seen = set()
    for _ in range(12):
        if proc is None:
            break
        if proc.pid in seen:
            return None
        seen.add(proc.pid)
        # Only require an executable identity for an actual Feishin process;
        # system parent processes can be inaccessible.
        try:
            name=proc.name().casefold()
        except Exception:
            break
        if name == 'feishin.exe':
            key = _process_key(proc)
            if not key or key[2] != 'feishin.exe':
                return None
            root = key
        try:
            proc = proc.parent()
        except Exception:
            break
    return root


def feishin_process_binding(server, processes):
    """Return immutable owner evidence and safe SMTC executable identities.

    WinRT's app_id has no PID. A generic mpv.exe is admitted only when there
    is exactly one live MPV process and it belongs to the verified pipe owner
    family. Multiple unrelated processes/sessions fail closed.
    """
    try:
        owner = _process_key(server)
        if not owner or owner[2] not in ('mpv.exe', 'feishin.exe'):
            return None
        root = _feishin_root(server)
        if not root:
            return None
        seen = {'mpv.exe': {}, 'feishin.exe': {}}
        ambiguous = set()
        for proc in processes:
            try:
                name = proc.name().casefold()
            except Exception:
                continue
            if name not in seen:
                continue
            try:
                key = _process_key(proc)
                if not key or key[2] != name:
                    ambiguous.add(name)
                    continue
                seen[name][key[:2]] = (key, _feishin_root(proc))
            except Exception:
                ambiguous.add(name)
        allowed = set()
        mpvs = list(seen['mpv.exe'].values())
        if ('mpv.exe' not in ambiguous and len(mpvs) == 1 and mpvs[0][1] == root
                and (owner[2] != 'mpv.exe' or mpvs[0][0] == owner)):
            allowed.add(('mpv.exe', mpvs[0][0][3]))
        fs = list(seen['feishin.exe'].values())
        if ('feishin.exe' not in ambiguous and fs
                and all(r == root and k[3] == root[3] for k, r in fs)):
            allowed.add(('feishin.exe', root[3]))
        if _process_key(server) != owner or _feishin_root(server) != root:
            return None
        return (owner, root, frozenset(allowed))
    except Exception:
        return None


def matches_app(app_id, binding):
    identity = audio_identity(app_id)
    return bool(identity and binding and any(identity[0] == exe and
                (identity[1] is None or identity[1] == path) for exe, path in binding[2]))


def _norm(value):
    return ' '.join(value.casefold().split()) if isinstance(value, str) else ''


def track_signature(state):
    """Only current player metadata, never a title from a different source."""
    meta = state.get('metadata')
    meta = meta if isinstance(meta, dict) else {}
    title = _norm(meta.get('title') or meta.get('Title'))
    artist = _norm(meta.get('artist') or meta.get('Artist') or meta.get('album_artist'))
    album = _norm(meta.get('album') or meta.get('Album'))
    titles = {title, _norm(state.get('media-title'))}
    if title and artist:
        titles.update((artist+' - '+title, title+' - '+artist))
    titles.discard('')
    duration = state.get('duration')
    return frozenset(titles), artist, album, duration if finite(duration) and duration > 0 else None


def matches_track(signature, title, artist='', album='', duration=None):
    titles, expected_artist, expected_album, expected_duration = signature
    if not titles or _norm(title) not in titles:
        return False
    actual_artist, actual_album = _norm(artist), _norm(album)
    if expected_artist and actual_artist and expected_artist != actual_artist:
        return False
    if expected_album and actual_album and expected_album != actual_album:
        return False
    return not (expected_duration and finite(duration) and duration > 0
                and abs(duration-expected_duration) > 3)


def cached_native_caps(state, sessions):
    """Advisory capabilities only; fresh ownership and metadata checked before write."""
    binding = state.get('_feishin_smtc_binding')
    # Count *all* known local SMTC sessions, not only those with a matching
    # title: an extra MPV/Feishin session could be a different player.
    candidates = [s for s in sessions if matches_app(s.get('app_id'), binding)]
    if len(candidates) != 1:
        return set()
    item = candidates[0]
    if not matches_track(track_signature(state), item.get('title'), item.get('artist'), item.get('album'), item.get('duration')):
        return set()
    return {a for a in ('next','prev') if item.get('can_'+a) is not False}


async def native_smtc_navigation(manager, action, binding, signature, valid, prewrite):
    """Execute exactly one WinRT operation on its own event loop.

    Only absence/disabled capability before invocation may fall back to IPC.
    A false return, exception or timeout after invocation is ambiguous.
    """
    if action not in ('next','prev') or not valid():
        return 'rejected', None
    if not binding or not binding[2]:
        return 'unavailable_before_write', None
    try:
        candidates = [s for s in manager.get_sessions() if matches_app(s.source_app_user_model_id, binding)]
        if len(candidates) != 1:
            return 'unavailable_before_write', None
        session = candidates[0]
        props = await asyncio.wait_for(session.try_get_media_properties_async(), .8)
        if not props or not matches_track(signature, props.title, props.artist, props.album_title):
            return 'unavailable_before_write', None
        controls = getattr(session.get_playback_info(), 'controls', None)
        cap = 'is_next_enabled' if action == 'next' else 'is_previous_enabled'
        method = getattr(session, 'try_skip_next_async' if action=='next' else 'try_skip_previous_async', None)
        if method is None or getattr(controls, cap, None) is False:
            return 'unavailable_before_write', None
        # Recheck actual named-pipe ownership and original track immediately
        # before the OS call, off the WinRT and Qt threads.
        fresh = [s for s in manager.get_sessions() if matches_app(s.source_app_user_model_id, binding)]
        if len(fresh) != 1:
            return 'rejected', None
        # WinRT may hand out a new wrapper for the same session on each scan.
        current = fresh[0]
        if current.source_app_user_model_id != session.source_app_user_model_id:
            return 'rejected', None
        props = await asyncio.wait_for(current.try_get_media_properties_async(), .8)
        if not props or not matches_track(signature, props.title, props.artist, props.album_title) or not valid():
            return 'rejected', None
        controls = getattr(current.get_playback_info(), 'controls', None)
        if getattr(controls, cap, None) is False:
            return 'unavailable_before_write', None
        method = getattr(current, 'try_skip_next_async' if action=='next' else 'try_skip_previous_async', None)
        if method is None:
            return 'unavailable_before_write', None
        if not valid() or not await asyncio.to_thread(prewrite) or not valid():
            return 'rejected', None
    except Exception:
        return 'rejected', None
    try:
        return ('sent', None) if await asyncio.wait_for(method(), 1.1) is True else ('unconfirmed', None)
    except Exception:
        return 'unconfirmed', None


def local_navigation(valid, mpv, target, action, smtc, *, settle=1.8, remote=None):
    """Use Feishin Remote first (when configured), then native SMTC, then real IPC playlist."""
    pipe, path = target
    stamp = mpv.pipe_server_stamp(pipe) if pipe and valid() else None
    def alive():
        return bool(stamp and valid() and mpv._pipe() == pipe and mpv.pipe_server_stamp(pipe) == stamp and valid())
    def same_track():
        return alive() and mpv.get('path', pipe_path=pipe) == path and alive()
    if action not in ('next','prev') or not pipe or not path or not same_track():
        return 'rejected', None
    initial_pos = mpv.get('time-pos', pipe_path=pipe) if action == 'prev' else None
    binding = mpv.feishin_smtc_binding(pipe)
    meta = mpv.get('metadata', pipe_path=pipe)
    mtitle = mpv.get('media-title', pipe_path=pipe)
    dur = mpv.get('duration', pipe_path=pipe)
    signature = track_signature({'metadata': meta, 'media-title': mtitle, 'duration': dur})
    if not same_track():
        return 'rejected', None
    def prewrite():
        return same_track() and mpv.feishin_smtc_binding(pipe) == binding and same_track()
    status = 'unavailable_before_write'
    if remote is not None and binding and binding[2]:
        status, _ = remote(action, valid, prewrite, meta if isinstance(meta, dict) else {}, mtitle or '')
    if status == 'unavailable_before_write':
        status, _ = smtc(action, binding, signature, valid, prewrite) if binding and binding[2] else ('unavailable_before_write', None)
    if status == 'unavailable_before_write':
        if not same_track():
            return 'rejected', None
        # A real MPV playlist, verified entry IDs and position, no wrapping.
        # Feishin often exposes just the current track; never force end-of-file.
        return probe_mpv_navigation(alive, mpv, target, action, settle=settle)
    if status != 'sent':
        return status, None
    # A remote/WinRT ACK is not sufficient. Observe a new nonempty MPV path
    # on the same actual pipe server. For 'prev', restarting the current track
    # (time-pos dropping from >2s to <min(1.5, initial_pos-1.0)) also confirms immediately.
    until = time.monotonic()+settle
    while alive() and time.monotonic()<until:
        current = mpv.get('path', pipe_path=pipe)
        if current and current != path:
            if (mpv.feishin_smtc_binding(pipe) == binding and alive()
                    and mpv.get('path', pipe_path=pipe) == current and alive()):
                return 'acknowledged', {'path':current}
            return 'unconfirmed', None
        if action == 'prev' and finite(initial_pos) and initial_pos > 2.0:
            cur_pos = mpv.get('time-pos', pipe_path=pipe)
            if finite(cur_pos) and cur_pos < min(1.5, initial_pos - 1.0) and same_track():
                return 'restarted', {'path':path}
        time.sleep(.035)
    return 'unconfirmed', None


def command_source(mode, active):
    return mode if mode in ('feishin','smtc') else (active if active in ('feishin','smtc') else 'feishin')


def choose_source(mode, previous, mpv_live, mpv_playing, smtc_has, smtc_playing,
                  hold_matches, last_mpv_play, now, grace=2.5):
    """Explicit mode never falls through. Auto uses a short transition grace
    without replaying stale track data or retaining a dead player forever."""
    if mode in ('feishin','smtc'):
        return mode
    if hold_matches:
        return 'smtc'
    if mpv_playing:
        return 'feishin'
    if previous == 'feishin' and last_mpv_play is not None and now-last_mpv_play < grace:
        return 'feishin'
    if smtc_playing:
        return 'smtc'
    if mpv_live:
        return 'feishin'
    return 'smtc' if smtc_has else 'feishin'
