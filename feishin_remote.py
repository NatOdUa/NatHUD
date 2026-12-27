"""DEV native Feishin Remote API probe. Explicit localhost only; no global keys.
The installed Feishin version must be verified before routing HUD through it.
Standalone API transport, not automatically enabled or wired to local controls.
"""
import asyncio, base64, math, os, sys
from profile_scope import profile_credential


def credential_target(executable, argv, env):
    for i,arg in enumerate(argv):
        if arg=='--profile-config' and i+1<len(argv):return profile_credential(argv[i+1],executable)
        if arg=='--config-dir' and i+1<len(argv):return profile_credential(os.path.join(argv[i+1],'config.json'),executable)
        if arg.startswith('--config-dir='):return profile_credential(os.path.join(arg.split('=',1)[1],'config.json'),executable)
    if env.get('NATHUD_CONFIG_DIR'):return profile_credential(os.path.join(env['NATHUD_CONFIG_DIR'],'config.json'),executable)
    # Never write/delete the production credential from the P0 test UI.
    cli9=any(arg=='--dev-profile' and argv[i+1]=='9' for i,arg in enumerate(argv[:-1]))
    isolated=('_v225_p0_dev_test' in os.path.basename(executable).casefold()
              or cli9 or env.get('NATHUD_DEV_PROFILE')=='9')
    return 'NatHUD/V225P0DEV/FeishinRemote/v1' if isolated else 'NatHUD/FeishinRemote/v1'

FEISHIN_CRED_TARGET = credential_target(sys.executable if getattr(sys,'frozen',False) else sys.argv[0], sys.argv, os.environ)


def bind_feishin_profile(path, executable):
    global FEISHIN_CRED_TARGET
    FEISHIN_CRED_TARGET=profile_credential(path,executable)


def _advapi():
    import ctypes
    from ctypes import wintypes
    class CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ('Flags', wintypes.DWORD), ('Type', wintypes.DWORD),
            ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
            ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
            ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)), ('Persist', wintypes.DWORD),
            ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
            ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR),
        ]
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
    adv.CredWriteW.restype = wintypes.BOOL
    adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
    adv.CredReadW.restype = wintypes.BOOL
    adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    adv.CredDeleteW.restype = wintypes.BOOL
    adv.CredFree.argtypes = [ctypes.c_void_p]
    return ctypes, wintypes, CREDENTIALW, adv


def load_remote_credentials(target=None):
    """Return (username, password, source) from env override or Windows Credential Manager."""
    target = target or FEISHIN_CRED_TARGET
    eu = os.environ.get('NATHUD_FEISHIN_REMOTE_USER', '')
    ep = os.environ.get('NATHUD_FEISHIN_REMOTE_PASSWORD', '')
    if eu or ep:
        return eu, ep, 'env'
    if os.name != 'nt':
        return '', '', 'none'
    try:
        ctypes, wintypes, CREDENTIALW, adv = _advapi()
        ptr = ctypes.POINTER(CREDENTIALW)()
        if not adv.CredReadW(target, 1, 0, ctypes.byref(ptr)):
            return '', '', 'none'
        try:
            user = ptr.contents.UserName or ''
            size = int(ptr.contents.CredentialBlobSize or 0)
            pw = ctypes.string_at(ptr.contents.CredentialBlob, size).decode('utf-16-le') if size else ''
            return user, pw, 'wincred'
        finally:
            adv.CredFree(ptr)
    except Exception:
        return '', '', 'none'


def save_remote_credentials(username, password, target=None):
    """Store Feishin Remote credentials in Windows Credential Manager (never plaintext config)."""
    target = target or FEISHIN_CRED_TARGET
    if not isinstance(username, str) or not isinstance(password, str) or ':' in username or ':' in password:
        raise ValueError('invalid credentials for Feishin protocol')
    if os.name != 'nt':
        raise OSError('Windows Credential Manager required')
    ctypes, wintypes, CREDENTIALW, adv = _advapi()
    blob_bytes = password.encode('utf-16-le')
    buf = (ctypes.c_ubyte * max(1, len(blob_bytes))).from_buffer_copy(blob_bytes or b'\x00')
    blob_ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)) if blob_bytes else None
    cred = CREDENTIALW(0, 1, target, None, wintypes.FILETIME(), len(blob_bytes), blob_ptr, 2, 0, None, None, username)
    if not adv.CredWriteW(ctypes.byref(cred), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def clear_remote_credentials(target=None):
    target = target or FEISHIN_CRED_TARGET
    if os.name != 'nt':
        return False
    try:
        _, _, _, adv = _advapi()
        return bool(adv.CredDeleteW(target, 1, 0))
    except Exception:
        return False


def payload(action, value=None):
    if action in ('play','pause','next','repeat','shuffle'):
        return {'event':action}
    if action=='prev': return {'event':'previous'}
    if action in ('volume','position'):
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value): raise ValueError('finite number required')
        if action=='volume' and not 0<=value<=100 or action=='position' and not 0<=value<=864000: raise ValueError('out of range')
        return {'event':action,action:value}
    raise ValueError('unsupported event')


def auth_event(username,password):
    if not isinstance(username,str) or not isinstance(password,str) or ':' in username or ':' in password: raise ValueError('invalid credentials for Feishin protocol')
    return {'event':'authenticate','header':'Basic '+base64.b64encode(f'{username}:{password}'.encode()).decode()}


class FeishinRemoteSession:
    """Lifecycle owned by caller's background asyncio loop. Commands return SENT,
    not ACK: some API events optimistically broadcast before renderer applies them.
    Confirm with real MPV/renderer state; never silently retry non-idempotent events.
    """
    def __init__(self, port, username='', password='', *, connect_timeout=1.2, use_saved_credentials=True):
        if isinstance(port,bool) or not isinstance(port,int) or not 1<=port<=65535: raise ValueError('explicit local port required')
        if use_saved_credentials and not username and not password:
            username, password, _ = load_remote_credentials()
        self.port=port;self.username=username;self.password=password
        self.connect_timeout=float(connect_timeout)
        self.http=None;self.ws=None;self.state={}
    async def connect(self):
        import aiohttp
        if self.ws: raise RuntimeError('already connected')
        try:
            # Feishin's server may listen on all interfaces; configure firewall separately.
            # No proxy and no redirects: aiohttp ws_connect can follow redirects, so preflight
            # isn't sufficient. Use a trace hook guarding every redirect before proceeding.
            trace=aiohttp.TraceConfig()
            async def reject_redirect(*args): raise RuntimeError('redirect refused')
            trace.on_request_redirect.append(reject_redirect)
            self.http=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=max(1.5,self.connect_timeout+0.5)),trust_env=False,trace_configs=[trace])
            async with asyncio.timeout(self.connect_timeout):
                self.ws=await self.http.ws_connect(f'ws://127.0.0.1:{self.port}/',max_msg_size=1024*1024,heartbeat=5)
                if self.username or self.password: await self.ws.send_json(auth_event(self.username,self.password))
                while not self.state:
                    await self.receive()
            return dict(self.state)
        except BaseException:
            await self.close();raise
    async def receive(self):
        if not self.ws: raise RuntimeError('not connected')
        data=await self.ws.receive_json()
        if not isinstance(data,dict): return {}
        event=data.get('event'); value=data.get('data')
        if event=='state' and isinstance(value,dict): self.state=dict(value)
        elif event=='favorite' and isinstance(value,dict) and self.state:
            song=self.state.get('song')
            if isinstance(song,dict) and value.get('id')==song.get('id') and isinstance(value.get('favorite'),bool):
                song=dict(song); song['userFavorite']=value['favorite']; self.state['song']=song
        elif event=='rating' and isinstance(value,dict) and self.state:
            song=self.state.get('song')
            rv=value.get('rating')
            if isinstance(song,dict) and value.get('id')==song.get('id') and not isinstance(rv,bool) and isinstance(rv,(int,float)):
                song=dict(song); song['userRating']=int(rv); self.state['song']=song
        elif event in ('volume','position','song','playback','repeat','shuffle') and self.state:
            self.state['status' if event=='playback' else event]=value
        return data
    async def send(self,action,value=None):
        if not self.ws or self.ws.closed or not self.state: raise RuntimeError('not ready')
        await self.ws.send_json(payload(action,value));return 'sent'
    async def send_favorite(self,song_id,favorite):
        if not self.ws or self.ws.closed or not self.state: raise RuntimeError('not ready')
        if not isinstance(song_id,str) or not song_id.strip() or not isinstance(favorite,bool):
            raise ValueError('invalid favorite payload')
        await self.ws.send_json({'event':'favorite','id':song_id,'favorite':favorite});return 'sent'
    async def send_rating(self,song_id,rating):
        if not self.ws or self.ws.closed or not self.state: raise RuntimeError('not ready')
        if not isinstance(song_id,str) or not song_id.strip() or type(rating) is not int or not 0<=rating<=5:
            raise ValueError('invalid rating payload')
        await self.ws.send_json({'event':'rating','id':song_id,'rating':rating});return 'sent'
    async def close(self):
        self.state={}
        ws,self.ws=self.ws,None
        http,self.http=self.http,None
        try:
            if ws: await asyncio.wait_for(ws.close(),.7)
        except Exception: pass
        finally:
            if http: await http.close()


def native_song_matches(state, metadata, media_title):
    # Prevent an unrelated standalone MPV track from controlling Feishin when
    # both players provide a title. Do not guess by substring or URL.
    import re
    song=state.get('song') if isinstance(state,dict) else None
    remote=(song.get('name') or song.get('title')) if isinstance(song,dict) else None
    local=(metadata.get('title') or metadata.get('Title')) if isinstance(metadata,dict) else None
    local=local or media_title
    artist=metadata.get('artist') or metadata.get('Artist') if isinstance(metadata,dict) else None
    remote_artist=(song.get('artist') or song.get('artistName')) if isinstance(song,dict) else None
    def _na(v): return ' '.join(re.sub(r'\s*[;/\\]\s*', ', ', str(v or '')).split()).casefold()
    if isinstance(artist,str) and artist.strip() and isinstance(remote_artist,str) and remote_artist.strip() and _na(artist)!=_na(remote_artist):
        return False
    return bool(isinstance(remote,str) and remote.strip() and isinstance(local,str) and
                local.strip() and remote.strip().casefold()==local.strip().casefold())


async def native_volume(session, valid, kind, value, *, state_guard=None):
    """An explicit opt-in native route. Server echo is NOT renderer confirmation.
    No retries and no silent fallback to the OS mixer or raw MPV.
    """
    try:
        state=await session.connect()
        if not valid() or (state_guard is not None and not state_guard(state)):return 'rejected',None
        current=state.get('volume') if kind=='volume_delta' else 0
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (current,value)):
            return 'rejected',None
        goal=max(0,min(100,round(current+value if kind=='volume_delta' else value)))
        if not valid():return 'rejected',None
        await session.send('volume',goal)
        # A broadcast may precede the actual update in the renderer.
        return 'sent',goal
    finally:
        await session.close()


async def local_native_volume_attempt(session, valid, kind, value, *, state_guard, current_volume=None, reuse=False):
    """Local automatic mode: preflight failure may fall back; write failure never can."""
    try:
        try:
            state=dict(session.state) if reuse else await session.connect()
        except Exception:
            return 'unavailable_before_write',None
        if not valid():return 'rejected',None
        if not isinstance(state,dict) or not state_guard(state):
            return 'unavailable_before_write',None
        # MPV is the observed playback engine; API state may be stale after
        # a previous IPC fallback. Use live output for relative commands.
        current=current_volume() if current_volume is not None else state.get('volume')
        if (isinstance(current,bool) or not isinstance(current,(int,float))
                or not math.isfinite(current) or not 0<=current<=100):
            return 'unavailable_before_write',None
        if kind not in ('volume','volume_delta') or isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
            return 'rejected',None
        goal=max(0,min(100,round(current+value if kind=='volume_delta' else value)))
        if not valid():return 'rejected',None
        try:
            sent=await session.send('volume',goal)
        except Exception:
            return 'unconfirmed',None
        return ('sent',goal) if sent=='sent' else ('unconfirmed',None)
    finally:
        if not reuse:
            try:await session.close()
            except Exception:pass


def remote_native_volume(valid, mpv, target, port, username, password, value, *, session_factory=FeishinRemoteSession, settle=.9):
    """Opt-in Remote Bot native Feishin volume, confirmed only by MPV output.

    The server broadcasts optimistically; a matching echo is not proof. Reject
    changed targets before send, and require observed output change afterwards.
    This is not a guarantee that the renderer slider has updated. No fallback.
    """
    import time
    from local_transport import finite
    pipe,path=target
    if not finite(value) or not 0<=value<=100 or not pipe or not path:return 'rejected',None
    def same_target():
        return valid() and mpv._pipe()==pipe and mpv.get('path',pipe_path=pipe)==path and valid()
    if not same_target():return 'rejected',None
    before=mpv.get('volume',pipe_path=pipe)
    if not finite(before) or not 0<=before<=100:return 'rejected',None
    async def invoke():
        nonlocal before
        session=session_factory(port,username,password)
        try:
            state=await session.connect()
            if not isinstance(state,dict) or not state or not same_target():return 'rejected'
            before=mpv.get('volume',pipe_path=pipe)
            if not finite(before) or not 0<=before<=100 or not same_target():return 'rejected'
            # A no-op on the observed output cannot prove that the renderer handled the API request.
            if abs(before-round(value))<=1:return 'unconfirmed'
            if not same_target():return 'rejected'
            return await session.send('volume',round(value))
        finally:
            await session.close()
    try:
        status=asyncio.run(invoke())
    except Exception:
        return 'unconfirmed',None
    if status!='sent':return (status if status in ('rejected','unconfirmed') else 'unconfirmed'),None
    until=time.monotonic()+settle
    while time.monotonic()<until and same_target():
        actual=mpv.get('volume',pipe_path=pipe)
        if finite(actual) and abs(actual-round(value))<=1 and abs(actual-before)>1 and same_target():
            return 'acknowledged',round(actual)
        time.sleep(.035)
    return 'unconfirmed',None


def confirm_local_native_volume(valid, same_target, mpv, pipe, before, goal, *, settle=1.0, zero_sync_delay=0.15):
    """Confirm local Feishin Remote API volume against live MPV output.

    Feishin's Remote API accepts volume=0 in its UI slider but its Electron->MPV
    bridge drops falsy 0, leaving MPV at the previous level. After a short grace
    period, sync volume=0 directly to MPV and read it back.
    """
    import time
    from local_transport import finite
    if not valid() or not same_target():
        return 'unconfirmed', None
    # Boundary scroll (0->0, 100->100): already at goal unless MPV is still >0.5 at goal=0
    if round(before) == goal and not (goal == 0 and before > 0.5):
        actual = mpv.get('volume', pipe_path=pipe)
        if finite(actual) and abs(actual - goal) <= 0.5 and same_target():
            return 'acknowledged', round(actual)
        return 'unconfirmed', None
    tol = 0.5 if abs(before - goal) <= 1 else 1.0
    now = time.monotonic()
    until = now + settle
    zero_sync_at = now + zero_sync_delay
    zero_synced = False
    while valid() and time.monotonic() < until:
        if not same_target():
            return 'unconfirmed', None
        actual = mpv.get('volume', pipe_path=pipe)
        if finite(actual) and abs(actual - goal) <= tol and same_target():
            return 'acknowledged', round(actual)
        if goal == 0 and not zero_synced and time.monotonic() >= zero_sync_at and same_target():
            zero_synced = True
            mpv.send(['set_property', 'volume', 0], pipe_path=pipe)
            actual = mpv.get('volume', pipe_path=pipe)
            if finite(actual) and actual <= 0.5 and same_target():
                return 'acknowledged', 0
        time.sleep(0.05)
    return 'unconfirmed', None


def feishin_remote_favorite_state(port, metadata, media_title, *, username='', password='', session_factory=FeishinRemoteSession):
    """Read (song_id, userFavorite) from localhost Feishin Remote when track matches."""
    import socket
    port_num = int(port or 4333)
    if isinstance(port, bool) or not 1 <= port_num <= 65535:
        return None
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.05):
            pass
    except OSError:
        return None

    async def _read():
        session = session_factory(port_num, username, password)
        try:
            state = await session.connect()
            if not isinstance(state, dict):
                return None
            song = state.get('song')
            if not isinstance(song, dict):
                return None
            song_id = song.get('id')
            fav = song.get('userFavorite')
            if not isinstance(song_id, str) or not song_id.strip() or not isinstance(fav, bool):
                return None
            if not native_song_matches(state, metadata, media_title):
                return None
            return song_id, bool(fav)
        finally:
            await session.close()

    try:
        return asyncio.run(_read())
    except Exception:
        return None


def feishin_remote_toggle_favorite(port, expected_song_id, desired_favorite, metadata, media_title,
                                   valid=lambda: True, *, username='', password='',
                                   confirm_timeout=2.5, session_factory=FeishinRemoteSession):
    """Toggle favorite via Feishin Remote and wait for matching broadcast confirmation."""
    import socket
    port_num = int(port or 4333)
    if (isinstance(port, bool) or not 1 <= port_num <= 65535
            or not isinstance(expected_song_id, str) or not expected_song_id.strip()
            or not isinstance(desired_favorite, bool) or not valid()):
        return None
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.05):
            pass
    except OSError:
        return None

    async def _toggle():
        session = session_factory(port_num, username, password)
        try:
            state = await session.connect()
            if not valid() or not isinstance(state, dict):
                return None
            song = state.get('song')
            if not isinstance(song, dict) or song.get('id') != expected_song_id:
                return None
            if not native_song_matches(state, metadata, media_title):
                return None
            await session.send_favorite(expected_song_id, desired_favorite)
            async with asyncio.timeout(confirm_timeout):
                while valid():
                    msg = await session.receive()
                    if not isinstance(msg, dict):
                        continue
                    ev = msg.get('event')
                    data = msg.get('data')
                    if ev == 'favorite' and isinstance(data, dict):
                        if data.get('id') == expected_song_id and data.get('favorite') is desired_favorite:
                            return desired_favorite
                    elif ev == 'state' and isinstance(data, dict):
                        s2 = data.get('song')
                        if isinstance(s2, dict) and s2.get('id') == expected_song_id and s2.get('userFavorite') is desired_favorite:
                            return desired_favorite
            return None
        finally:
            await session.close()

    try:
        return asyncio.run(_toggle())
    except Exception:
        return None


def _normalize_rating(val):
    if val is None:
        return 0
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    n = int(val)
    return n if 0 <= n <= 5 else None


def feishin_remote_rating_state(port, metadata, media_title, *, username='', password='', session_factory=FeishinRemoteSession):
    """Read (song_id, userRating) from localhost Feishin Remote when track matches."""
    import socket
    port_num = int(port or 4333)
    if isinstance(port, bool) or not 1 <= port_num <= 65535:
        return None
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.05):
            pass
    except OSError:
        return None

    async def _read():
        session = session_factory(port_num, username, password)
        try:
            state = await session.connect()
            if not isinstance(state, dict):
                return None
            song = state.get('song')
            if not isinstance(song, dict):
                return None
            song_id = song.get('id')
            rating = _normalize_rating(song.get('userRating'))
            if not isinstance(song_id, str) or not song_id.strip() or rating is None:
                return None
            if not native_song_matches(state, metadata, media_title):
                return None
            return song_id, rating
        finally:
            await session.close()

    try:
        return asyncio.run(_read())
    except Exception:
        return None


def feishin_remote_toggle_dislike(port, expected_song_id, desired_rating, metadata, media_title,
                                  valid=lambda: True, *, clear_favorite=False, username='', password='',
                                  confirm_timeout=2.5, session_factory=FeishinRemoteSession):
    """Set rating (0 or 1) via Feishin Remote and wait for matching broadcast confirmation."""
    import socket
    port_num = int(port or 4333)
    if (isinstance(port, bool) or not 1 <= port_num <= 65535
            or not isinstance(expected_song_id, str) or not expected_song_id.strip()
            or type(desired_rating) is not int or desired_rating not in (0, 1) or not valid()):
        return None
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.05):
            pass
    except OSError:
        return None

    async def _toggle():
        session = session_factory(port_num, username, password)
        try:
            state = await session.connect()
            if not valid() or not isinstance(state, dict):
                return None
            song = state.get('song')
            if not isinstance(song, dict) or song.get('id') != expected_song_id:
                return None
            if not native_song_matches(state, metadata, media_title):
                return None
            await session.send_rating(expected_song_id, desired_rating)
            if clear_favorite and desired_rating == 1 and song.get('userFavorite') is True:
                await session.send_favorite(expected_song_id, False)
            async with asyncio.timeout(confirm_timeout):
                while valid():
                    msg = await session.receive()
                    if not isinstance(msg, dict):
                        continue
                    ev = msg.get('event')
                    data = msg.get('data')
                    if ev == 'rating' and isinstance(data, dict):
                        rv = _normalize_rating(data.get('rating'))
                        if data.get('id') == expected_song_id and rv == desired_rating:
                            return desired_rating
                    elif ev == 'state' and isinstance(data, dict):
                        s2 = data.get('song')
                        if isinstance(s2, dict) and s2.get('id') == expected_song_id and _normalize_rating(s2.get('userRating')) == desired_rating:
                            return desired_rating
            return None
        finally:
            await session.close()

    try:
        return asyncio.run(_toggle())
    except Exception:
        return None


def feishin_remote_navigation(valid, same_target, port, action, metadata, media_title, *,
                              username='', password='', session_factory=FeishinRemoteSession):
    """Send next/prev via localhost Feishin Remote WebSocket API with track guard.

    Pre-write failures return 'unavailable_before_write' so local_navigation can
    safely fall back to SMTC or MPV playlist IPC. Post-send failures return
    'unconfirmed' so no duplicate skip is ever emitted.
    """
    import socket
    if action not in ('next', 'prev') or not valid() or not same_target():
        return 'rejected', None
    port_num = int(port or 4333)
    if isinstance(port, bool) or not 1 <= port_num <= 65535:
        return 'rejected', None
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.05):
            pass
    except OSError:
        return 'unavailable_before_write', None

    async def _invoke():
        session = session_factory(port_num, username, password)
        try:
            try:
                state = await session.connect()
            except Exception:
                return 'unavailable_before_write', None
            if not valid():
                return 'rejected', None
            if not same_target() or not isinstance(state, dict) or not native_song_matches(state, metadata, media_title):
                return 'unavailable_before_write', None
            try:
                sent = await session.send(action)
            except Exception:
                return 'unconfirmed', None
            return ('sent', None) if sent == 'sent' else ('unconfirmed', None)
        finally:
            await session.close()

    try:
        return asyncio.run(_invoke())
    except Exception:
        return 'unavailable_before_write', None


def probe_feishin_remote_sync(port, username='', password='', *, session_factory=FeishinRemoteSession):
    """Probe localhost Feishin Remote WebSocket server.

    Returns (status, detail) where status is one of:
      'ok' | 'port_closed' | 'auth_failed' | 'error'
    """
    import socket
    port_num = int(port or 4333)
    if isinstance(port, bool) or not 1 <= port_num <= 65535:
        return 'error', 'invalid port'
    try:
        with socket.create_connection(('127.0.0.1', port_num), timeout=0.6):
            pass
    except OSError:
        return 'port_closed', f'127.0.0.1:{port_num}'

    async def _probe():
        if session_factory is FeishinRemoteSession:
            session = session_factory(port_num, username, password, use_saved_credentials=False)
        else:
            session = session_factory(port_num, username, password)
        try:
            state = await session.connect()
            vol = state.get('volume', '') if isinstance(state, dict) else ''
            return 'ok', str(vol)
        finally:
            await session.close()

    try:
        return asyncio.run(_probe())
    except Exception as exc:
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
            return 'auth_failed', 'auth timeout'
        msg = str(exc)
        low = msg.casefold()
        if any(tok in low for tok in ('4001', '4002', '4003', '4004', 'auth', 'unauthorized', 'forbidden')):
            return 'auth_failed', msg
        # Check aiohttp WSServerHandshakeError / closed frame code if present
        code = getattr(exc, 'code', None) or getattr(exc, 'status', None)
        if code in (401, 403, 4001, 4002, 4003, 4004):
            return 'auth_failed', msg
        return 'error', msg

