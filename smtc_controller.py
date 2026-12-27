"""Windows SMTC controller, independent of Qt views and application config."""
import asyncio, threading, time, hashlib
from datetime import datetime, timezone
from media_labels import format_app_name, get_app_icon_str
from recovery_logging import safe_failure
from local_transport import finite
from music_support import artwork_identity
from feishin_navigation import native_smtc_navigation
from smtc_local import LocalSmtcQueue
try:
    from winsdk.windows.media import MediaPlaybackAutoRepeatMode
    import winsdk.windows.media.control as wmc
    import winsdk.windows.storage.streams as streams
    HAS_WINSDK = True
except Exception:
    HAS_WINSDK = False
    wmc=streams=MediaPlaybackAutoRepeatMode=None

def smtc_live_position(position, duration, is_playing, last_updated_utc, playback_rate=1.0, start_time=0.0, now_utc=None):
    """Extrapolate active Windows SMTC playback position from its UTC anchor."""
    if not finite(position):
        return 0.0
    pos = float(position)
    lo = float(start_time) if finite(start_time) and float(start_time) >= 0.0 else 0.0
    hi = float(duration) if finite(duration) and float(duration) > 0.0 else 864000.0
    if hi < lo:
        hi = lo
    if not is_playing or not isinstance(last_updated_utc, datetime) or last_updated_utc.year < 2000:
        return max(lo, min(hi, pos))
    lu = last_updated_utc if last_updated_utc.tzinfo is not None else last_updated_utc.replace(tzinfo=timezone.utc)
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    elapsed = (now - lu).total_seconds()
    if not finite(elapsed) or elapsed <= 0.0 or elapsed > 86400.0:
        return max(lo, min(hi, pos))
    rate = float(playback_rate) if finite(playback_rate) and 0.1 <= float(playback_rate) <= 16.0 else 1.0
    return max(lo, min(hi, pos + elapsed * rate))


def playback_options(info):
    """Snapshot optional WinRT controls together with their observed values."""
    controls=getattr(info,'controls',None)
    mode=getattr(info,'auto_repeat_mode',None)
    name=getattr(mode,'name','').upper()
    repeat={'NONE':'off','TRACK':'track','LIST':'playlist'}.get(name)
    if repeat is None and type(mode) is int:
        repeat={0:'off',1:'track',2:'playlist'}.get(mode)
    rate=getattr(info,'playback_rate',None)
    return dict(can_rate=getattr(controls,'is_playback_rate_enabled',None) is True,
                can_repeat=getattr(controls,'is_repeat_enabled',None) is True and repeat is not None,
                repeat_mode=repeat,playback_rate=float(rate) if finite(rate) and rate>0 else None)


def is_smtc_app_ignored(app_id: str, app_name: str, ignored) -> bool:
    """Return True if an SMTC session matches any entry in the user ignore list."""
    if not ignored:
        return False
    aid = str(app_id or '').strip().casefold()
    aname = str(app_name or '').strip().casefold()
    stem = aid.split('!')[0].rsplit('.', 1)[0] if aid else ''
    for raw in ignored:
        tok = str(raw or '').strip().casefold()
        if not tok:
            continue
        if tok == aname or tok == aid or tok == stem:
            return True
        if len(tok) >= 3 and (tok in aid or tok in aname):
            return True
    return False


class SmtcController:
    """Universal Windows System Media Transport Controls (SMTC) bridge.
    Controls Deezer, Spotify, Chrome/Edge, YouTube Music, Apple Music, etc.
    """
    def __init__(self):
        self.state = {
            'app_id': '',
            'app_name': 'Media',
            'app_icon': '🎵',
            'title': '',
            'artist': '',
            'album': '',
            'position': 0.0,
            'duration': 0.0,
            'timeline_start': 0.0,
            'timeline_updated_utc': None,
            'is_playing': False,
            'has_session': False,
            'thumb_bytes': None
        }
        self.loop = None
        self.thread = None
        self.manager = None
        self.available_sessions = []
        self.selected_app_id = None
        self.current_session = None
        self._ignored_apps = set()
        self._lock = threading.Lock()
        self._running = False
        self._command_feedback = []
        self._last_state_at = None
        self._sessions_at = None
        self._local_commands = LocalSmtcQueue(self._resolve_local_intent, self._local_feedback)

    def set_ignored_apps(self, apps):
        with self._lock:
            self._ignored_apps = {str(x).strip().casefold() for x in (apps or ()) if str(x or '').strip()}

    def start(self):
        if not HAS_WINSDK or (self.thread and self.thread.is_alive()):
            return
        self._running = True
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def _run_loop(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._worker())
        finally:
            pending = asyncio.all_tasks(self.loop)
            for task in pending:
                task.cancel()
            if pending:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.close()

    def stop(self):
        self.invalidate_local()
        self._running = False
        with self._lock:
            self.current_session = None
            self.available_sessions = []
            self._sessions_at = self._last_state_at = None
            self.state.update(has_session=False, is_playing=False, app_id='', app_name='', title='', artist='', album='', position=0., duration=0., timeline_start=0., timeline_updated_utc=None, thumb_bytes=None, thumb_digest=None)

    def _fresh_locked(self):
        return (self._running and self._last_state_at is not None and
                time.monotonic()-self._last_state_at <= 5.)

    def _sessions_fresh_locked(self):
        return (self._running and self._sessions_at is not None and
                time.monotonic()-self._sessions_at <= 5.)

    async def _worker(self):
        retry_delay=.5
        last_artwork_identity = None
        last_thumb_digest = None
        prev_track_thumb_digest = None
        artwork_retry_at = 0.0
        artwork_settle_until = 0.0
        artwork_miss_count = 0
        while self._running:
            try:
                if self.manager is None:
                    async with asyncio.timeout(3):
                        self.manager = await wmc.GlobalSystemMediaTransportControlsSessionManager.request_async()
                raw_sessions = self.manager.get_sessions()
                # WinRT metadata waits from different applications are
                # independent. Do not multiply one slow neighbour's timeout by
                # every media session or starve the selected player's cache.
                raw_sessions=list(raw_sessions)
                if len(raw_sessions)>64:raise RuntimeError('Too many SMTC sessions')
                async def inspect_session(s):
                    app_id=''
                    try:
                        app_id=s.source_app_user_model_id or ''
                        info=s.get_playback_info()
                        async with asyncio.timeout(1.25):
                            props=await s.try_get_media_properties_async()
                        name=format_app_name(app_id)
                        return app_id, {
                            'app_id':app_id,'app_name':name,'app_icon':get_app_icon_str(name),
                            'title':props.title if props else '',
                            'artist':props.artist if props else '',
                            'album':props.album_title if props else '',
                            'can_next':getattr(getattr(info,'controls',None),'is_next_enabled',None),
                            'can_prev':getattr(getattr(info,'controls',None),'is_previous_enabled',None),
                            **playback_options(info),
                            'is_playing':bool(info and info.playback_status == wmc.GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING),
                            'session':s
                        },props
                    except Exception as exc:
                        safe_failure('SMTC session metadata',exc)
                        return app_id,None,None
                observations=await asyncio.gather(*(inspect_session(s) for s in raw_sessions))
                parsed_list=[item for _,item,_ in observations if item is not None]
                failed_ids={aid for aid,item,_ in observations if aid and item is None}
                metadata={id(item['session']):props for _,item,props in observations if item is not None}
                # A failed duplicate can make even a healthy same-ID session ambiguous.
                parsed_list=[item for item in parsed_list if item['app_id'] not in failed_ids]
                with self._lock:
                    ignored_snapshot = tuple(self._ignored_apps)
                if ignored_snapshot:
                    parsed_list = [item for item in parsed_list if not is_smtc_app_ignored(item['app_id'], item['app_name'], ignored_snapshot)]
                # Determine chosen session
                chosen = None
                with self._lock:
                    target_id = self.selected_app_id

                if target_id:
                    matches=[item['session'] for item in parsed_list if item['app_id']==target_id]
                    if len(matches)==1:chosen=matches[0]

                if not chosen and not target_id:
                    for item in parsed_list:
                        if item['is_playing']:
                            chosen = item['session']
                            break

                if not chosen and not target_id:
                    cur = self.manager.get_current_session()
                    current_id=getattr(cur,'source_app_user_model_id',None)
                    choices=[item['session'] for item in parsed_list if item['app_id']==current_id]
                    if len(choices)==1:chosen=choices[0]
                    elif parsed_list:chosen=parsed_list[0]['session']

                with self._lock:
                    if not self._running: break
                    self.available_sessions = parsed_list
                    self._sessions_at = time.monotonic()

                if chosen:
                    try:
                        app_id = chosen.source_app_user_model_id or ""
                        app_name = format_app_name(app_id)
                        app_icon = get_app_icon_str(app_name)
                        info = chosen.get_playback_info()
                        is_playing = (info.playback_status == wmc.GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING) if info else False

                        props = metadata.get(id(chosen))
                        title = props.title if props else ""
                        artist = props.artist if props else ""
                        album = props.album_title if props else ""

                        timeline = chosen.get_timeline_properties()
                        timeline_observed_at = time.monotonic()
                        pos = timeline.position.total_seconds() if timeline and timeline.position else 0.0
                        dur = timeline.end_time.total_seconds() if timeline and timeline.end_time else 0.0
                        start_t = timeline.start_time.total_seconds() if timeline and getattr(timeline, 'start_time', None) else 0.0
                        raw_lu = getattr(timeline, 'last_updated_time', None) if timeline else None
                        timeline_updated_utc = raw_lu if isinstance(raw_lu, datetime) and raw_lu.year >= 2000 else None

                        thumb_bytes = None
                        new_digest = None
                        now_m = time.monotonic()
                        identity = artwork_identity(app_id, title, artist, album)
                        changed = identity != last_artwork_identity
                        if changed:
                            prev_track_thumb_digest = last_thumb_digest
                            artwork_retry_at = 0.0
                            artwork_settle_until = now_m + 6.0
                            artwork_miss_count = 0
                        cur_st = self.get_state()
                        has_thumb = bool(cur_st.get('thumb_bytes'))
                        cur_digest = cur_st.get('thumb_digest')
                        need_settle_recheck = (
                            artwork_settle_until > now_m
                            and prev_track_thumb_digest is not None
                            and cur_digest == prev_track_thumb_digest
                        )
                        if (changed or not has_thumb or need_settle_recheck) and now_m >= artwork_retry_at and props and props.thumbnail:
                            stream = reader = None
                            try:
                                async with asyncio.timeout(2):
                                    stream = await props.thumbnail.open_read_async()
                                size = stream.size
                                if 0 < size <= 4 * 1024 * 1024:
                                    reader = streams.DataReader(stream)
                                    async with asyncio.timeout(2):
                                        loaded = await reader.load_async(size)
                                    if loaded == size:
                                        buf = bytearray(size)
                                        reader.read_bytes(buf)
                                        thumb_bytes = bytes(buf)
                            except Exception:
                                pass
                            finally:
                                for resource in (reader, stream):
                                    try:
                                        if resource is not None and hasattr(resource, 'close'):
                                            resource.close()
                                    except Exception:
                                        pass
                            if thumb_bytes:
                                async with asyncio.timeout(2):
                                    latest_props = await chosen.try_get_media_properties_async()
                                if not latest_props or artwork_identity(app_id, latest_props.title, latest_props.artist, latest_props.album_title) != identity:
                                    # Do not publish old art/metadata from a track that changed during I/O.
                                    last_artwork_identity = None
                                    last_thumb_digest = None
                                    prev_track_thumb_digest = None
                                    artwork_settle_until = 0.0
                                    artwork_miss_count = 0
                                    artwork_retry_at = 0.0
                                    with self._lock:
                                        if self.selected_app_id == target_id:
                                            self.state.update(thumb_bytes=None, thumb_digest=None)
                                    continue
                                new_digest = hashlib.sha256(thumb_bytes).hexdigest()
                                artwork_miss_count = 0
                                last_thumb_digest = new_digest
                                if prev_track_thumb_digest is not None and new_digest == prev_track_thumb_digest and now_m < artwork_settle_until:
                                    # Chrome/Electron may temporarily keep the previous track's art while loading the new one.
                                    artwork_retry_at = now_m + 0.8
                                else:
                                    artwork_settle_until = 0.0
                                    prev_track_thumb_digest = None
                                    artwork_retry_at = now_m + 30.0
                            else:
                                artwork_miss_count += 1
                                backoff = (0.7, 1.2, 2.0, 4.0)[artwork_miss_count - 1] if artwork_miss_count <= 4 else 15.0
                                artwork_retry_at = now_m + backoff
                        last_artwork_identity = identity

                        # WinRT properties and thumbnail hashing may be slow. Complete
                        # them on the worker before taking the GUI-facing snapshot lock.
                        latest_info=chosen.get_playback_info()
                        if latest_info is not None:
                            info=latest_info
                            is_playing=(info.playback_status == wmc.GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING)
                        controls=getattr(info,'controls',None)
                        updates=dict(app_id=app_id,app_name=app_name,app_icon=app_icon,title=title,artist=artist,album=album,
                                     position=pos,_position_observed_at=timeline_observed_at,duration=dur,
                                     timeline_start=start_t,timeline_updated_utc=timeline_updated_utc,is_playing=is_playing,has_session=True,
                                     can_play=getattr(controls,'is_play_enabled',None),can_pause=getattr(controls,'is_pause_enabled',None),
                                     can_next=getattr(controls,'is_next_enabled',None),can_prev=getattr(controls,'is_previous_enabled',None),
                                     can_seek=getattr(controls,'is_playback_position_enabled',None),**playback_options(info))
                        if changed or (thumb_bytes and new_digest != cur_digest):
                            updates.update(thumb_bytes=thumb_bytes,thumb_digest=new_digest)
                        with self._lock:
                            if not self._running or self.selected_app_id != target_id:
                                continue
                            if self.state.get('app_id')!=app_id:self.invalidate_local()
                            self.current_session=chosen
                            self.state.update(updates)
                            self._last_state_at=time.monotonic()
                    except Exception as exc:
                        safe_failure('SMTC selected session',exc)
                        last_artwork_identity=None
                        last_thumb_digest=None
                        prev_track_thumb_digest=None
                        artwork_settle_until=0.0
                        artwork_miss_count=0
                        self.invalidate_local()
                        with self._lock:
                            if self.selected_app_id==target_id:
                                self.current_session=None
                                self._last_state_at=None
                                self.state.update(has_session=False,is_playing=False,app_id='',app_name='',title='',artist='',album='',
                                                  position=0.,duration=0.,timeline_start=0.,timeline_updated_utc=None,thumb_bytes=None,thumb_digest=None)
                else:
                    last_artwork_identity = None
                    last_thumb_digest = None
                    prev_track_thumb_digest = None
                    artwork_settle_until = 0.0
                    artwork_miss_count = 0
                    with self._lock:
                        if not self._running or self.selected_app_id != target_id:
                            continue
                        self.current_session = None
                        self.state.update(has_session=False, is_playing=False, app_id='', app_name='', title='', artist='', album='',
                                          position=0.0, duration=0.0, timeline_start=0.0, timeline_updated_utc=None, thumb_bytes=None)

                retry_delay=.5
            except Exception as exc:
                last_artwork_identity = None
                last_thumb_digest = None
                prev_track_thumb_digest = None
                artwork_settle_until = 0.0
                artwork_miss_count = 0
                safe_failure('SMTC poll / reconnect',exc)
                self.invalidate_local()
                with self._lock:
                    self.manager=None
                    self.current_session = None
                    self.available_sessions=[]
                    self._sessions_at = self._last_state_at = None
                    self.state.update(has_session=False, is_playing=False, app_id='', app_name='', title='', artist='', album='',
                                      position=0.0, duration=0.0, timeline_start=0.0, timeline_updated_utc=None, thumb_bytes=None,thumb_digest=None)
                await asyncio.sleep(retry_delay)
                retry_delay=min(10.,retry_delay*2)
                continue

            await asyncio.sleep(0.3)

    def get_state(self):
        with self._lock:
            state=dict(self.state)
            if not self._fresh_locked():
                state.update(has_session=False,is_playing=False,app_id='',app_name='',title='',artist='',album='',position=0.,duration=0.,timeline_start=0.,timeline_updated_utc=None,thumb_bytes=None,thumb_digest=None,can_repeat=False,can_rate=False,repeat_mode=None,playback_rate=None)
                return state
            if state.get('has_session'):
                state['raw_position']=state.get('position',0.0)
                state['position']=smtc_live_position(
                    state.get('position',0.0),
                    state.get('duration',0.0),
                    state.get('is_playing',False),
                    state.get('timeline_updated_utc'),
                    state.get('playback_rate'),
                    state.get('timeline_start',0.0),
                )
            return state

    def get_available_sessions(self):
        with self._lock:
            return [dict(x) for x in self.available_sessions] if self._sessions_fresh_locked() else []

    def select_session(self, app_id):
        self.invalidate_local()
        with self._lock:
            self.selected_app_id = app_id
            self._command_feedback.clear()
            self.current_session = None
            matches = [x for x in self.available_sessions if app_id and x.get('app_id') == app_id] if self._sessions_fresh_locked() else []
            if len(matches) == 1:
                m = matches[0]
                self.current_session = m.get('session')
                self._last_state_at = self._sessions_at
                self.state.update(has_session=True, is_playing=bool(m.get('is_playing')), app_id=app_id,
                                  app_name=m.get('app_name', ''), app_icon=m.get('app_icon', '🎧'),
                                  title=m.get('title', ''), artist=m.get('artist', ''),
                                  album=m.get('album',''), thumb_bytes=None, thumb_digest=None, position=0.0, duration=0.0,
                                  timeline_start=0.0, timeline_updated_utc=None,
                                  _position_observed_at=None,can_next=m.get('can_next'), can_prev=m.get('can_prev'),can_play=None,can_pause=None,can_seek=None,
                                  **{k:m.get(k) for k in ('can_rate','can_repeat','repeat_mode','playback_rate')})
            else:
                self.state.update(has_session=False, is_playing=False, app_id='', app_name='', title='', artist='', album='', thumb_bytes=None, position=0.0, duration=0.0, timeline_start=0.0, timeline_updated_utc=None)

    def clear_selected_session(self):
        self.select_session(None)

    def cycle_session(self):
        self.invalidate_local()
        with self._lock:
            if not self._sessions_fresh_locked() or not self.available_sessions:
                return None
            ids = [s['app_id'] for s in self.available_sessions]
            if self.selected_app_id in ids:
                cur_i = ids.index(self.selected_app_id)
                next_i = (cur_i + 1) % len(ids)
            else:
                next_i = 0
            self.selected_app_id = ids[next_i]
            self.current_session = None
            self.state.update(has_session=False, is_playing=False, app_id='', app_name='', title='', artist='', album='', thumb_bytes=None, position=0.0, duration=0.0, timeline_start=0.0, timeline_updated_utc=None)
            for s in self.available_sessions:
                if s['app_id'] == self.selected_app_id:
                    return dict(s)
            return None

    def invalidate_local(self):
        self._local_commands.invalidate()

    def _identity_locked(self):
        if not self._fresh_locked() or not self._sessions_fresh_locked() or not self.state.get('has_session'):
            return None
        aid=self.state.get('app_id')
        if not aid or not self.state.get('title'):
            return None
        return (aid, *(str(self.state.get(k) or '') for k in ('title','artist','album')))

    def _resolve_local_intent(self, identity):
        with self._lock:
            if self._identity_locked()!=identity:return None
            rows=[x.get('session') for x in self.available_sessions if x.get('app_id')==identity[0]]
            if len(rows)!=1:return None
            manager=self.manager
            candidate=rows[0]
        # This function runs on the WinRT event loop, never on the GUI thread.
        # Resolve the currently registered application before invoking it.
        if manager is not None:
            try:
                rows=[s for s in manager.get_sessions() if s.source_app_user_model_id==identity[0]]
                return rows[0] if len(rows)==1 else None
            except Exception:return None
        return candidate

    def _local_feedback(self, identity, method, status):
        if status=='sent':return  # no success toast without actual readback
        with self._lock:
            if self._identity_locked()==identity:
                self._command_feedback.append((method,status))
                self._command_feedback=self._command_feedback[-16:]

    def _schedule(self, method, *args):
        with self._lock:
            identity=self._identity_locked();loop=self.loop
            if not identity or not loop or not loop.is_running():return False
            if sum(x.get('app_id')==identity[0] for x in self.available_sessions)!=1:return False
        return self._local_commands.submit(loop,identity,method,args)

    def schedule_remote_receipt(self, action, args, target, expected_snapshot, receipt):
        # Capture the exact current WinRT object on the GUI thread. No WinRT calls here.
        from smtc_receipt import confirm_smtc, ACTIONS
        if not HAS_WINSDK or action not in ACTIONS:return False
        with self._lock:
            session=self.current_session;selected=self.selected_app_id;loop=self.loop
            state=dict(self.state)
            expected=(state.get('title'),state.get('artist') or '',state.get('album') or '')
            aid=state.get('app_id')
            if (not self._fresh_locked() or not session or not loop or not loop.is_running()
                    or not expected[0] or target[1]!=aid or tuple(target[3:])!=expected[:2]):return False
            key=lambda value:hashlib.sha256(repr(value).encode('utf-8')).hexdigest()
            expected_target='smtc:'+''.join(c for c in str(target[2]) if ord(c)>=32)[:64]+'#'+key(aid)[:8]
            if (expected_snapshot.target!=expected_target or
                    expected_snapshot.track!=key((target[3:],state.get('album')))):return False
        def valid():
            with self._lock:
                return (self._fresh_locked() and self._sessions_fresh_locked() and session is self.current_session and selected==self.selected_app_id
                        and self.state.get('has_session') and self.state.get('app_id')==aid
                        and (self.state.get('title'),self.state.get('artist') or '',self.state.get('album') or '')==expected
                        and sum(x.get('app_id')==aid for x in self.available_sessions)==1)
        if not valid() or not receipt.valid():return False
        statuses=wmc.GlobalSystemMediaTransportControlsSessionPlaybackStatus
        coro=confirm_smtc(receipt,session,expected,action,args,valid,{'play':statuses.PLAYING,'pause':statuses.PAUSED})
        try:asyncio.run_coroutine_threadsafe(coro,loop)
        except RuntimeError:coro.close();return False
        return True

    def feishin_transport(self, action, binding, signature, valid, prewrite):
        """Worker-only: WinRT calls run on the existing SMTC event loop."""
        with self._lock:
            loop=self.loop
            manager=self.manager
        if not manager or not loop or not loop.is_running():
            return 'unavailable_before_write',None
        coro=native_smtc_navigation(manager,action,binding,signature,valid,prewrite)
        try:
            future=asyncio.run_coroutine_threadsafe(coro,loop)
        except RuntimeError:
            coro.close()
            return 'unavailable_before_write',None
        try:
            return future.result(timeout=4.5)
        except Exception:
            future.cancel()
            # The OS operation could have been submitted before the timeout.
            return 'unconfirmed',None

    def take_command_feedback(self):
        with self._lock:
            result = self._command_feedback[:]
            self._command_feedback.clear()
            return result

    def toggle_play_pause(self):
        return self._schedule('try_toggle_play_pause_async')

    def next_track(self):
        return self._schedule('try_skip_next_async')

    def prev_track(self):
        return self._schedule('try_skip_previous_async')

    def seek(self, pos_sec):
        if not finite(pos_sec) or not 0<=pos_sec<=864000:return False
        with self._lock:
            st=dict(self.state)
            if st.get('can_seek') is False:return False
            duration=st.get('duration')
            if finite(duration) and duration>0 and pos_sec>duration:return False
        return self._schedule('try_change_playback_position_async',round(pos_sec*10_000_000))

    def change_playback_rate(self, rate: float):
        if not finite(rate) or not .25<=rate<=3 or self.get_state().get('can_rate') is not True:return False
        return self._schedule('try_change_playback_rate_async', rate)

    def change_repeat_mode(self, mode):
        if self.get_state().get('can_repeat') is not True or MediaPlaybackAutoRepeatMode is None:return False
        values={'off':MediaPlaybackAutoRepeatMode.NONE,'track':MediaPlaybackAutoRepeatMode.TRACK,'playlist':MediaPlaybackAutoRepeatMode.LIST}
        return self._schedule('try_change_auto_repeat_mode_async',values[mode]) if mode in values else False
