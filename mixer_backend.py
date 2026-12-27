"""Modular, zero-overhead Windows WASAPI app mixer & output device switcher.

Pure Python + comtypes/pycaw (no Qt imports). Designed for strict lazy loading:
when NatHUD's `audio_mixer_enabled` kill-switch is False, this module is never
imported. When enabled, COM objects are created only while the mixer UI is open
or during a single `cycle_device()` call, then released via `release()`.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import ntpath
import sys
from typing import Iterable, Optional

MIXER_PRESETS = ('flyout', 'console', 'gamebar', 'strip', 'compact')
DEFAULT_MIXER_PRESET = 'flyout'

_FRIENDLY_NAMES = {
    'chrome.exe': 'Chrome',
    'msedge.exe': 'Edge',
    'firefox.exe': 'Firefox',
    'brave.exe': 'Brave',
    'opera.exe': 'Opera',
    'vivaldi.exe': 'Vivaldi',
    'discord.exe': 'Discord',
    'spotify.exe': 'Spotify',
    'deezer.exe': 'Deezer',
    'feishin.exe': 'Feishin',
    'vlc.exe': 'VLC',
    'mpv.exe': 'MPV',
    'aimp.exe': 'AIMP',
    'foobar2000.exe': 'foobar2000',
    'telegram.exe': 'Telegram',
    'viber.exe': 'Viber',
    'steam.exe': 'Steam',
    'cs2.exe': 'CS2',
    'escapefromtarkov.exe': 'Escape from Tarkov',
    'applemusic.exe': 'Apple Music',
    'musicbee.exe': 'MusicBee',
    'potplayermini64.exe': 'PotPlayer',
    'mpc-hc64.exe': 'MPC-HC',
    'mpc-be64.exe': 'MPC-BE',
    'kodi.exe': 'Kodi',
    'obs64.exe': 'OBS Studio',
    '_system': 'System Sounds',
}


@dataclass(frozen=True)
class PlaybackDevice:
    id: str
    name: str
    is_default: bool = False


@dataclass(frozen=True)
class AppAudioChannel:
    key: str
    name: str
    exe_path: str
    pids: tuple[int, ...]
    volume: int
    muted: bool
    active: bool
    peak: float = 0.0
    pinned: bool = False


@dataclass(frozen=True)
class MixerSnapshot:
    devices: tuple[PlaybackDevice, ...]
    default_device_id: str
    master_volume: int
    master_muted: bool
    master_peak: float
    apps: tuple[AppAudioChannel, ...]
    mic_volume: int = 0
    mic_muted: bool = False
    mic_name: str = ''
    has_mic: bool = False


def clamp_percent(value) -> int:
    try:
        v = float(value)
        if not math.isfinite(v):
            return 0
        return max(0, min(100, int(round(v))))
    except (TypeError, ValueError, OverflowError):
        return 0


def step_meter_ballistics(
    display: float,
    target: float,
    attack: float = 0.60,
    decay: float = 0.82,
    floor_step: float = 0.004,
) -> float:
    """Smooth VU peak ballistics: snappy attack, gentle exponential decay, zero idle jitter."""
    try:
        d = float(display)
        d = max(0.0, min(1.0, d)) if math.isfinite(d) else 0.0
    except (TypeError, ValueError):
        d = 0.0
    try:
        t = float(target)
        t = max(0.0, min(1.0, t)) if math.isfinite(t) else 0.0
    except (TypeError, ValueError):
        t = 0.0
    if t > d:
        nxt = d + (t - d) * attack
    else:
        nxt = max(t, d * decay - floor_step)
    return 0.0 if nxt < 0.008 else min(1.0, nxt)


def friendly_app_name(exe_name: str, fallback: str = '') -> str:
    low = (exe_name or '').strip().casefold()
    if low in _FRIENDLY_NAMES:
        return _FRIENDLY_NAMES[low]
    if low == '_system':
        return 'System Sounds'
    stem = fallback.strip() if fallback and fallback.strip() else ntpath.splitext(ntpath.basename(exe_name or ''))[0]
    if not stem:
        return 'Audio'
    if stem.islower() and len(stem) <= 16:
        return stem.replace('_', ' ').replace('-', ' ').title()
    return stem


def group_audio_sessions(
    raw_sessions: Iterable[dict],
    *,
    include_inactive: bool = False,
    pinned: Iterable[str] = (),
    hidden: Iterable[str] = (),
) -> tuple[AppAudioChannel, ...]:
    """Collapse multi-process audio sessions (e.g. Chrome/Discord) by executable key."""
    pinned_list = []
    for item in pinned or ():
        k = str(item or '').strip().casefold()
        if k and k not in pinned_list:
            pinned_list.append(k)
    pinned_set = set(pinned_list)
    hidden_set = {str(x or '').strip().casefold() for x in (hidden or ()) if str(x or '').strip()}

    groups: dict[str, dict] = {}
    for entry in raw_sessions or ():
        try:
            pid = int(entry.get('pid') or 0)
        except (TypeError, ValueError):
            continue
        exe_path = str(entry.get('exe_path') or '').strip()
        exe_name = str(entry.get('exe_name') or '').strip()
        if pid == 0:
            key = '_system'
            name = str(entry.get('display_name') or 'System Sounds')
        else:
            base = ntpath.basename(exe_name or exe_path)
            if not base:
                base = f'pid_{pid}'
            key = base.casefold()
            name = friendly_app_name(base, str(entry.get('display_name') or ''))
        if key in hidden_set:
            continue
        vol = clamp_percent(entry.get('volume', 100))
        muted = bool(entry.get('muted', False))
        active = bool(entry.get('active', False))
        try:
            peak = float(entry.get('peak', 0.0) or 0.0)
            peak = max(0.0, min(1.0, peak)) if math.isfinite(peak) else 0.0
        except (TypeError, ValueError):
            peak = 0.0

        g = groups.get(key)
        if g is None:
            groups[key] = {
                'key': key,
                'name': name,
                'exe_path': exe_path,
                'pids': [pid],
                'vols': [vol],
                'mutes': [muted],
                'active': active,
                'peak': peak,
            }
        else:
            if pid not in g['pids']:
                g['pids'].append(pid)
            if not g['exe_path'] and exe_path:
                g['exe_path'] = exe_path
            g['vols'].append(vol)
            g['mutes'].append(muted)
            g['active'] = g['active'] or active
            g['peak'] = max(g['peak'], peak)

    channels: list[AppAudioChannel] = []
    for key, g in groups.items():
        is_pinned = key in pinned_set
        if not include_inactive and not g['active'] and not is_pinned:
            continue
        avg_vol = clamp_percent(sum(g['vols']) / len(g['vols']))
        all_muted = all(g['mutes'])
        channels.append(AppAudioChannel(
            key=key,
            name=g['name'],
            exe_path=g['exe_path'],
            pids=tuple(sorted(g['pids'])),
            volume=avg_vol,
            muted=all_muted,
            active=g['active'],
            peak=g['peak'],
            pinned=is_pinned,
        ))

    def sort_key(ch: AppAudioChannel):
        if ch.pinned:
            return (0, pinned_list.index(ch.key), ch.name.casefold())
        return (1 if ch.active else 2, 0, ch.name.casefold())

    channels.sort(key=sort_key)
    return tuple(channels)


def next_playback_device_id(
    devices: Iterable[PlaybackDevice],
    current_id: str,
    hidden_ids: Iterable[str] = (),
) -> Optional[str]:
    """Return the next playback device ID, skipping hidden devices when alternatives exist."""
    all_devs = list(devices or ())
    if len(all_devs) < 2:
        return None
    hidden_set = {str(x or '').strip() for x in (hidden_ids or ()) if str(x or '').strip()}
    visible = [d for d in all_devs if d.id not in hidden_set]
    pool = visible if len(visible) >= 2 else all_devs
    ids = [d.id for d in pool]
    if current_id in ids:
        return ids[(ids.index(current_id) + 1) % len(ids)]
    return ids[0]


def _build_policy_config_interface():
    """Define minimal undocumented IPolicyConfig COM interface for Win10/11 default endpoint switching."""
    import ctypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class IPolicyConfig(IUnknown):
        _iid_ = GUID('{F8679F50-850A-41CF-9C72-430F290290C8}')
        _methods_ = [
            COMMETHOD([], HRESULT, 'GetMixFormat', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['out'], ctypes.POINTER(ctypes.c_void_p), 'ppFormat')),
            COMMETHOD([], HRESULT, 'GetDeviceFormat', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_int, 'bDefault'), (['out'], ctypes.POINTER(ctypes.c_void_p), 'ppFormat')),
            COMMETHOD([], HRESULT, 'ResetDeviceFormat', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId')),
            COMMETHOD([], HRESULT, 'SetDeviceFormat', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_void_p, 'pEndpointFormat'), (['in'], ctypes.c_void_p, 'MixFormat')),
            COMMETHOD([], HRESULT, 'GetProcessingPeriod', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_int, 'bDefault'), (['out'], ctypes.POINTER(ctypes.c_longlong), 'pmftDefaultPeriod'), (['out'], ctypes.POINTER(ctypes.c_longlong), 'pmftMinimumPeriod')),
            COMMETHOD([], HRESULT, 'SetProcessingPeriod', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.POINTER(ctypes.c_longlong), 'pmftPeriod')),
            COMMETHOD([], HRESULT, 'GetShareMode', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['out'], ctypes.c_void_p, 'pMode')),
            COMMETHOD([], HRESULT, 'SetShareMode', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_void_p, 'mode')),
            COMMETHOD([], HRESULT, 'GetPropertyValue', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_void_p, 'key'), (['out'], ctypes.c_void_p, 'pv')),
            COMMETHOD([], HRESULT, 'SetPropertyValue', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_void_p, 'key'), (['in'], ctypes.c_void_p, 'pv')),
            COMMETHOD([], HRESULT, 'SetDefaultEndpoint', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_uint, 'role')),
            COMMETHOD([], HRESULT, 'SetEndpointVisibility', (['in'], ctypes.c_wchar_p, 'pwstrDeviceId'), (['in'], ctypes.c_int, 'bVisible')),
        ]

    class IPolicyConfigVista(IUnknown):
        _iid_ = GUID('{568B9108-44BF-40B4-9006-86AFE5B5A620}')
        _methods_ = list(IPolicyConfig._methods_)

    return (
        (GUID('{870AF99C-171D-4F9E-AF0D-E63DF40C2BC9}'), IPolicyConfig),
        (GUID('{294935CE-F637-4E7C-A41B-AB255460B862}'), IPolicyConfigVista),
    )


def _session_key(session) -> tuple[str, str, str, int]:
    """Return (group_key, exe_name, exe_path, pid) for a pycaw AudioSession."""
    try:
        pid = int(session.ProcessId or 0)
    except Exception:
        pid = 0
    if pid == 0:
        return ('_system', '', '', 0)
    exe_name = ''
    exe_path = ''
    try:
        proc = session.Process
        if proc is not None:
            exe_name = proc.name() or ''
            try:
                exe_path = proc.exe() or ''
            except Exception:
                exe_path = ''
    except Exception:
        pass
    base = ntpath.basename(exe_name or exe_path) or f'pid_{pid}'
    return (base.casefold(), base, exe_path, pid)


class WinAudioMixerBackend:
    """On-demand Windows WASAPI backend. Hold zero COM references after release()."""

    def __init__(self):
        self._com_init = False
        self._enumerator = None
        self._policy_cfg = None
        self._policy_candidates = None
        self._pkey_friendly = None
        self._master_vol_iface = None
        self._master_meter_iface = None
        self._app_vol_ifaces: dict[str, list] = {}
        self._app_meter_ifaces: dict[str, list] = {}

    def _clear_session_cache(self):
        self._master_vol_iface = None
        self._master_meter_iface = None
        self._app_vol_ifaces.clear()
        self._app_meter_ifaces.clear()

    def _ensure_com(self) -> bool:
        if sys.platform != 'win32':
            return False
        if self._enumerator is not None:
            return True
        try:
            import comtypes
            from comtypes import CLSCTX_ALL, CoCreateInstance, GUID
            from pycaw.pycaw import IMMDeviceEnumerator, PROPERTYKEY

            if not self._com_init:
                try:
                    comtypes.CoInitialize()
                    self._com_init = True
                except OSError as exc:
                    if getattr(exc, 'winerror', None) != -2147417850 and (not exc.args or exc.args[0] != -2147417850):
                        raise
            clsid_enum = GUID('{BCDE0395-E52F-467C-8E3D-C4579291692E}')
            self._enumerator = CoCreateInstance(clsid_enum, IMMDeviceEnumerator, CLSCTX_ALL)
            pk = PROPERTYKEY()
            pk.fmtid = GUID('{A45C254E-DF1C-4EFD-8020-67D146A850E0}')
            pk.pid = 14
            self._pkey_friendly = pk
            return True
        except Exception:
            self.release()
            return False

    def _read_device_name(self, dev) -> str:
        try:
            store = dev.OpenPropertyStore(0)  # STGM_READ
            val = store.GetValue(self._pkey_friendly)
            text = str(val.GetValue() or '').strip()
            if text:
                return text
        except Exception:
            pass
        return 'Audio Device'

    def _list_devices_unlocked(self) -> tuple[list[PlaybackDevice], str]:
        if not self._ensure_com():
            return [], ''
        default_id = ''
        try:
            def_dev = self._enumerator.GetDefaultAudioEndpoint(0, 1)  # eRender, eMultimedia
            if def_dev is not None:
                default_id = str(def_dev.GetId() or '')
        except Exception:
            default_id = ''
        devices: list[PlaybackDevice] = []
        try:
            col = self._enumerator.EnumAudioEndpoints(0, 1)  # eRender, DEVICE_STATE_ACTIVE
            count = int(col.GetCount())
            for i in range(count):
                try:
                    dev = col.Item(i)
                    did = str(dev.GetId() or '')
                    if not did:
                        continue
                    devices.append(PlaybackDevice(
                        id=did,
                        name=self._read_device_name(dev),
                        is_default=(did == default_id),
                    ))
                except Exception:
                    continue
        except Exception:
            pass
        devices.sort(key=lambda d: (0 if d.is_default else 1, d.name.casefold()))
        return devices, default_id

    def list_devices(self) -> tuple[tuple[PlaybackDevice, ...], str]:
        devs, def_id = self._list_devices_unlocked()
        return tuple(devs), def_id

    def _default_endpoint_volume(self):
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume

        dev = self._enumerator.GetDefaultAudioEndpoint(0, 1)
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return iface.QueryInterface(IAudioEndpointVolume), dev

    def _endpoint_peak(self, dev) -> float:
        try:
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import IAudioMeterInformation

            iface = dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
            meter = iface.QueryInterface(IAudioMeterInformation)
            p = float(meter.GetPeakValue())
            return max(0.0, min(1.0, p)) if math.isfinite(p) else 0.0
        except Exception:
            return 0.0

    def snapshot(
        self,
        *,
        include_inactive: bool = False,
        include_meters: bool = True,
        pinned: Iterable[str] = (),
        hidden: Iterable[str] = (),
    ) -> MixerSnapshot:
        if not self._ensure_com():
            return MixerSnapshot((), '', 0, False, 0.0, ())
        devices, default_id = self._list_devices_unlocked()
        master_vol, master_muted, master_peak = 0, False, 0.0
        new_master_vol = None
        new_master_meter = None
        try:
            ev, def_dev = self._default_endpoint_volume()
            new_master_vol = ev
            master_vol = clamp_percent(ev.GetMasterVolumeLevelScalar() * 100.0)
            master_muted = bool(ev.GetMute())
            if include_meters:
                try:
                    from comtypes import CLSCTX_ALL
                    from pycaw.pycaw import IAudioMeterInformation

                    iface = def_dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
                    new_master_meter = iface.QueryInterface(IAudioMeterInformation)
                    p = float(new_master_meter.GetPeakValue())
                    master_peak = max(0.0, min(1.0, p)) if math.isfinite(p) else 0.0
                except Exception:
                    new_master_meter = None
                    master_peak = 0.0
        except Exception:
            pass
        self._master_vol_iface = new_master_vol
        self._master_meter_iface = new_master_meter

        raw_sessions = []
        new_vol_ifaces: dict[str, list] = {}
        new_meter_ifaces: dict[str, list] = {}
        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

            for s in AudioUtilities.GetAllSessions() or ():
                try:
                    vol_ctrl = s.SimpleAudioVolume
                    if vol_ctrl is None:
                        continue
                    key, exe_name, exe_path, pid = _session_key(s)
                    new_vol_ifaces.setdefault(key, []).append(vol_ctrl)
                    peak = 0.0
                    if include_meters and s.State == 1:
                        try:
                            meter = s._ctl.QueryInterface(IAudioMeterInformation)
                            new_meter_ifaces.setdefault(key, []).append(meter)
                            p = float(meter.GetPeakValue())
                            peak = max(0.0, min(1.0, p)) if math.isfinite(p) else 0.0
                        except Exception:
                            peak = 0.0
                    disp = ''
                    if pid == 0:
                        disp = 'System Sounds'
                    raw_sessions.append({
                        'pid': pid,
                        'exe_name': exe_name,
                        'exe_path': exe_path,
                        'display_name': disp,
                        'volume': clamp_percent(vol_ctrl.GetMasterVolume() * 100.0),
                        'muted': bool(vol_ctrl.GetMute()),
                        'active': (s.State == 1),
                        'peak': peak,
                    })
                except Exception:
                    continue
        except Exception:
            pass
        self._app_vol_ifaces = new_vol_ifaces
        self._app_meter_ifaces = new_meter_ifaces

        apps = group_audio_sessions(
            raw_sessions,
            include_inactive=include_inactive,
            pinned=pinned,
            hidden=hidden,
        )
        mic_vol, mic_muted, mic_name, has_mic = self.get_mic_state()
        return MixerSnapshot(
            devices=tuple(devices),
            default_device_id=default_id,
            master_volume=master_vol,
            master_muted=master_muted,
            master_peak=master_peak,
            apps=apps,
            mic_volume=mic_vol,
            mic_muted=mic_muted,
            mic_name=mic_name,
            has_mic=has_mic,
        )

    def poll_peaks(self) -> tuple[float, dict[str, float]]:
        """Fast 30fps VU poll using ONLY cached IAudioMeterInformation pointers (no enumeration/psutil)."""
        master_peak = 0.0
        mm = self._master_meter_iface
        if mm is not None:
            try:
                p = float(mm.GetPeakValue())
                master_peak = max(0.0, min(1.0, p)) if math.isfinite(p) else 0.0
            except Exception:
                self._master_meter_iface = None
        app_peaks: dict[str, float] = {}
        for key, meters in list(self._app_meter_ifaces.items()):
            best = 0.0
            for meter in meters:
                try:
                    p = float(meter.GetPeakValue())
                    if math.isfinite(p) and p > best:
                        best = min(1.0, max(0.0, p))
                except Exception:
                    continue
            app_peaks[key] = best
        return master_peak, app_peaks

    def set_master_volume(self, pct: int) -> bool:
        if not self._ensure_com():
            return False
        scalar = clamp_percent(pct) / 100.0
        ev = self._master_vol_iface
        if ev is not None:
            try:
                ev.SetMasterVolumeLevelScalar(scalar, None)
                return True
            except Exception:
                self._master_vol_iface = None
        try:
            ev, _ = self._default_endpoint_volume()
            self._master_vol_iface = ev
            ev.SetMasterVolumeLevelScalar(scalar, None)
            return True
        except Exception:
            return False

    def set_master_mute(self, muted: bool) -> bool:
        if not self._ensure_com():
            return False
        flag = int(bool(muted))
        ev = self._master_vol_iface
        if ev is not None:
            try:
                ev.SetMute(flag, None)
                return True
            except Exception:
                self._master_vol_iface = None
        try:
            ev, _ = self._default_endpoint_volume()
            self._master_vol_iface = ev
            ev.SetMute(flag, None)
            return True
        except Exception:
            return False

    def set_app_volume(self, app_key: str, pct: int) -> bool:
        if not self._ensure_com():
            return False
        target = str(app_key or '').strip().casefold()
        level = clamp_percent(pct) / 100.0
        cached = self._app_vol_ifaces.get(target)
        if cached:
            hit = False
            for vol_ctrl in cached:
                try:
                    vol_ctrl.SetMasterVolume(level, None)
                    hit = True
                except Exception:
                    continue
            if hit:
                return True
        updated = False
        try:
            from pycaw.pycaw import AudioUtilities

            for s in AudioUtilities.GetAllSessions() or ():
                try:
                    key, _exe, _path, _pid = _session_key(s)
                    if key == target and s.SimpleAudioVolume is not None:
                        s.SimpleAudioVolume.SetMasterVolume(level, None)
                        updated = True
                except Exception:
                    continue
        except Exception:
            return False
        return updated

    def set_app_mute(self, app_key: str, muted: bool) -> bool:
        if not self._ensure_com():
            return False
        target = str(app_key or '').strip().casefold()
        flag = int(bool(muted))
        cached = self._app_vol_ifaces.get(target)
        if cached:
            hit = False
            for vol_ctrl in cached:
                try:
                    vol_ctrl.SetMute(flag, None)
                    hit = True
                except Exception:
                    continue
            if hit:
                return True
        updated = False
        try:
            from pycaw.pycaw import AudioUtilities

            for s in AudioUtilities.GetAllSessions() or ():
                try:
                    key, _exe, _path, _pid = _session_key(s)
                    if key == target and s.SimpleAudioVolume is not None:
                        s.SimpleAudioVolume.SetMute(flag, None)
                        updated = True
                except Exception:
                    continue
        except Exception:
            return False
        return updated

    def _get_policy_config(self):
        if self._policy_cfg is not None:
            return self._policy_cfg
        from comtypes import CLSCTX_ALL, CoCreateInstance

        if self._policy_candidates is None:
            self._policy_candidates = _build_policy_config_interface()
        for clsid, iface in self._policy_candidates:
            try:
                self._policy_cfg = CoCreateInstance(clsid, iface, CLSCTX_ALL)
                return self._policy_cfg
            except Exception:
                continue
        return None

    def set_default_device(self, device_id: str) -> bool:
        if not device_id or not self._ensure_com():
            return False
        try:
            pc = self._get_policy_config()
            if pc is None:
                return False
            for role in (0, 1, 2):  # eConsole, eMultimedia, eCommunications
                pc.SetDefaultEndpoint(str(device_id), role)
            self._clear_session_cache()
            return True
        except Exception:
            return False

    def cycle_device(self, hidden_ids: Iterable[str] = ()) -> Optional[PlaybackDevice]:
        devices, current_id = self._list_devices_unlocked()
        nxt_id = next_playback_device_id(devices, current_id, hidden_ids)
        if not nxt_id:
            return None
        if self.set_default_device(nxt_id):
            return next((d for d in devices if d.id == nxt_id), None)
        return None

    def _default_capture_volume(self):
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume

        dev = self._enumerator.GetDefaultAudioEndpoint(1, 1)  # eCapture, eMultimedia
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return iface.QueryInterface(IAudioEndpointVolume), dev

    def get_mic_state(self) -> tuple[int, bool, str, bool]:
        """Return (volume_pct, muted, device_name, has_mic) for the default capture endpoint."""
        if not self._ensure_com():
            return (0, False, '', False)
        try:
            ev, dev = self._default_capture_volume()
            vol = clamp_percent(ev.GetMasterVolumeLevelScalar() * 100.0)
            muted = bool(ev.GetMute())
            name = self._read_device_name(dev)
            return (vol, muted, name, True)
        except Exception:
            return (0, False, '', False)

    def set_mic_volume(self, percent: int) -> bool:
        if not self._ensure_com():
            return False
        try:
            ev, _dev = self._default_capture_volume()
            ev.SetMasterVolumeLevelScalar(clamp_percent(percent) / 100.0, None)
            return True
        except Exception:
            return False

    def set_mic_mute(self, muted: bool) -> bool:
        if not self._ensure_com():
            return False
        try:
            ev, _dev = self._default_capture_volume()
            ev.SetMute(int(bool(muted)), None)
            return True
        except Exception:
            return False

    def toggle_mic_mute(self) -> Optional[bool]:
        if not self._ensure_com():
            return None
        try:
            ev, _dev = self._default_capture_volume()
            nxt = not bool(ev.GetMute())
            ev.SetMute(int(nxt), None)
            return nxt
        except Exception:
            return None

    def release(self):
        self._clear_session_cache()
        self._policy_cfg = None
        self._enumerator = None
        self._pkey_friendly = None
        if self._com_init:
            try:
                import comtypes

                comtypes.CoUninitialize()
            except Exception:
                pass
            self._com_init = False
