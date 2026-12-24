"""Local mixer identity and single-command routing; no Windows imports."""
import ntpath
import re
from local_transport import finite

# These are exact legacy desktop SMTC identities, not substring guesses.
ALIASES = {
    'chrome': 'chrome.exe', 'msedge': 'msedge.exe', 'edge': 'msedge.exe',
    'firefox': 'firefox.exe', 'brave': 'brave.exe', 'opera': 'opera.exe',
    'opera gx': 'opera.exe', 'vivaldi': 'vivaldi.exe', 'waterfox': 'waterfox.exe',
    'yandexbrowser': 'browser.exe',
    'spotify': 'spotify.exe', 'deezer': 'deezer.exe', 'vlc': 'vlc.exe',
    'aimp': 'aimp.exe', 'foobar2000': 'foobar2000.exe', 'itunes': 'itunes.exe',
    'applemusic': 'applemusic.exe', 'yandexmusic': 'yandexmusic.exe',
    'mpv': 'mpv.exe', 'mpvnet': 'mpvnet.exe', 'mpv.net': 'mpvnet.exe',
    'feishin': 'feishin.exe', 'org.jeffvli.feishin': 'feishin.exe',
    'musicbee': 'musicbee.exe', 'winamp': 'winamp.exe', 'tidal': 'tidal.exe',
    'mediamonkey': 'mediamonkey.exe', 'audacious': 'audacious.exe',
    'potplayer': 'potplayermini64.exe', 'potplayermini64': 'potplayermini64.exe',
    'potplayermini': 'potplayermini.exe', 'mpc-hc': 'mpc-hc64.exe',
    'mpc-hc64': 'mpc-hc64.exe', 'mpc-be': 'mpc-be64.exe', 'mpc-be64': 'mpc-be64.exe',
    'kmplayer': 'kmplayer.exe', 'plexamp': 'plexamp.exe', 'plex': 'plex.exe',
    'qobuz': 'qobuz.exe', 'cider': 'cider.exe', 'kodi': 'kodi.exe',
    'strawberry': 'strawberry.exe', 'clementine': 'clementine.exe', 'dopamine': 'dopamine.exe',
    'telegram': 'telegram.exe', 'discord': 'discord.exe',
    'wmplayer': 'wmplayer.exe', 'mediaplayer': 'microsoft.media.player.exe',
}
BROWSERS = frozenset(('chrome.exe','msedge.exe','firefox.exe','brave.exe',
                     'opera.exe','vivaldi.exe','waterfox.exe','browser.exe'))
SYSTEM = frozenset(('system.exe','audiodg.exe','svchost.exe','explorer.exe',
                    'sihost.exe','runtimebroker.exe','applicationframehost.exe',
                    'searchhost.exe','startmenuexperiencehost.exe','shellhost.exe',
                    'shellexperiencehost.exe','msedgewebview2.exe','dllhost.exe','taskhostw.exe',
                    'dwm.exe','logonui.exe','winlogon.exe','textinputhost.exe'))

def audio_identity(app_id):
    """Return (exe, exact-path or None) or None. Reject PWA/package IDs.

    A real packaged app will require verified Windows package-to-process
    mapping; a display label or a partial AUMID is not such evidence.
    """
    if not isinstance(app_id,str):return None
    key=app_id.strip().casefold()
    if not key or '!' in key or key.startswith(('http:', 'https:', '\\\\')):
        return None
    if key in ALIASES:key=ALIASES[key]
    absolute=bool(re.match(r'^[a-z]:[\\/]',key))
    exe=ntpath.basename(key)
    if not re.fullmatch(r'[a-z0-9_ .()+-]+\.exe',exe) or exe in SYSTEM:
        return None
    if not absolute and key!=exe:return None
    if absolute and (':' in key[2:] or any(part in ('.','..') for part in re.split(r'[\\/]',key))):
        return None
    return exe,ntpath.normcase(ntpath.normpath(key)) if absolute else None

def is_browser(app_id):
    ident=audio_identity(app_id)
    return bool(ident and ident[0] in BROWSERS)

def matching_sessions(app_id, sessions):
    """Sessions are (pid, executable path, control). One verified installation.

    For browsers, multiple processes at the same path are intentional app
    mixer scope (never a specific tab). Other applications: reject distinct
    PIDs because the SMTC ID alone does not disambiguate them.
    """
    target=audio_identity(app_id)
    if not target:return []
    exe,path=target
    selected=[]
    for pid,full,control in sessions:
        candidate=audio_identity(full)
        if not candidate or not candidate[1] or candidate[0]!=exe:
            continue
        if path and candidate[1]!=path:continue
        if not isinstance(pid,int) or pid<=0 or control is None:return []
        selected.append((pid,candidate[1],control))
    if len({s[1] for s in selected})!=1:return []
    if exe not in BROWSERS and len({s[0] for s in selected})!=1:return []
    return [s[2] for s in selected]

def control_volume(controls):
    values=[c.GetMasterVolume() for c in controls]
    if not values or any(not finite(v) or not 0<=v<=1 for v in values):return None
    readings=[round(v*100) for v in values]
    return readings[0] if max(readings)-min(readings)<=1 else None

def control_mute(controls):
    values=[bool(c.GetMute()) for c in controls]
    return values[0] if values and all(v==values[0] for v in values) else None

def mixer_write(valid, controls, kind, value):
    """Resolve once; compute and read back on those same COM controls."""
    if not controls or not valid():return 'rejected',None
    if kind == 'mute':
        before=control_mute(controls)
        if before is None:return 'rejected',None
        for ctl in controls:
            if not valid():return 'unconfirmed',None
            ctl.SetMute(int(not before),None)
        actual=control_mute(controls)
        return ('acknowledged',actual) if valid() and actual is not before and actual is not None else ('unconfirmed',None)
    if kind not in ('volume','volume_delta'):return 'unsupported',None
    before=control_volume(controls) if kind=='volume_delta' else 0
    if not finite(before) or not finite(value):return 'rejected',None
    goal=max(0,min(100,round(before+value if kind=='volume_delta' else value)))
    for ctl in controls:
        if not valid():return 'unconfirmed',None
        ctl.SetMasterVolume(goal/100.,None)
    actual=control_volume(controls)
    return ('acknowledged',actual) if valid() and finite(actual) and abs(actual-goal)<=1 else ('unconfirmed',None)


def select_volume_route(valid, candidates):
    """Only an explicit pre-write 'unavailable' can select another route.
    Every attempted, ambiguous, rejected or exceptional write is terminal.
    """
    for backend, attempt in candidates:
        if not valid():return 'rejected',None
        try:status,value=attempt()
        except Exception:return 'unconfirmed',None
        if status=='unavailable_before_write':continue
        return status,(backend,value) if status=='acknowledged' else value
    return 'unsupported',None


def packaged_identity(app_id):
    """Syntax only. Never authorizes writes without matching process AUMID.
    PWA/browser host identities and system hosts are intentionally excluded.
    """
    if not isinstance(app_id,str):return None
    key=app_id.strip().casefold()
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,64}_[a-z0-9]{13}![a-z0-9][a-z0-9.-]{0,63}',key):
        return None
    family=key.split('!',1)[0]
    if any(x in family for x in ('browser','chrome','chromium','msedge','microsoftedge','firefox',
                                  'brave','opera','vivaldi','webview','shell','search')):
        return None
    return key,family


def mixer_identity_available(app_id):
    return bool(audio_identity(app_id) or packaged_identity(app_id))


def matching_packaged_sessions(app_id,sessions):
    """Rows: pid, exe path, OS AUMID, OS package family, control.

    Both identity values come from one opened process handle, not from a
    friendly name, guessed package path or shortcut. Shared browser/
    WebView/system hosts are never targeted through a package alias.
    """
    identity=packaged_identity(app_id)
    if not identity:return []
    selected=[]
    for pid,full,aumid,family,control in sessions:
        if not isinstance(aumid,str) or aumid.casefold()!=identity[0]:continue
        if not isinstance(family,str) or family.casefold()!=identity[1]:return []
        exe=audio_identity(full)
        if not exe or not exe[1] or exe[0] in BROWSERS or type(pid) is not int or pid<=0 or control is None:
            return []
        selected.append((pid,exe[1],control))
    # One unambiguous process/install. No partial writes across sessions.
    if len({(row[0],row[1]) for row in selected})!=1:return []
    return [row[2] for row in selected]


def windows_process_package(pid):
    """Read-only process identity from Win32; None=not packaged.

    Raises on unavailable identity rather than guessing. The process handle
    is kept open across both queries to prevent cross-PID identity pairing.
    """
    import ctypes as c
    from ctypes import wintypes as w
    k=c.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    handle=k.OpenProcess(0x1000,False,pid)
    if not handle:raise OSError('process identity unavailable')
    try:
        def read(name,absent):
            f=getattr(k,name);f.argtypes=[w.HANDLE,c.POINTER(w.UINT),w.LPWSTR];f.restype=c.c_long
            size=w.UINT();rc=f(handle,c.byref(size),None)
            if rc in absent:return None
            if rc!=122 or not 1<=size.value<=1024:raise OSError('package query failed')
            buf=c.create_unicode_buffer(size.value)
            if f(handle,c.byref(size),buf)!=0:raise OSError('package identity changed')
            return buf.value
        aumid=read('GetApplicationUserModelId',(15700,15703))
        family=read('GetPackageFamilyName',(15700,))
        if not aumid:return None  # Package helper may have no application AUMID.
        if not family:raise OSError('unpaired package identity')
        return aumid,family
    finally:k.CloseHandle(handle)


class PreflightBackoff:
    """Cache only pre-write unavailability for a few seconds, per endpoint.

    No credentials or playback state persisted. Reset on source/settings
    change. Never cache an uncertain/attempted write as a reason to fallback.
    """
    def __init__(self,clock=None):
        import time,threading
        self.clock=clock or time.monotonic
        self.lock=threading.Lock()
        self.generation=0;self.key=None;self.until=0.
    def reset(self):
        with self.lock:
            self.generation+=1;self.key=None;self.until=0.
    def run(self,key,valid,attempt):
        with self.lock:
            generation=self.generation
            if self.key==key and self.clock()<self.until:
                return 'unavailable_before_write',None
        if not valid():return 'rejected',None
        outcome=attempt()
        if outcome[0]=='unavailable_before_write' and valid():
            with self.lock:
                if self.generation==generation:
                    self.key=key;self.until=self.clock()+3.
        return outcome
