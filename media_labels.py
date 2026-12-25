"""Presentation labels for SMTC, not routing identities."""

def format_app_name(app_id: str) -> str:
    if not app_id:
        return "Media"
    low = app_id.lower()
    if 'deezer' in low:
        return 'Deezer'
    elif 'spotify' in low:
        return 'Spotify'
    elif 'chrome' in low:
        return 'Chrome'
    elif 'edge' in low or 'msedge' in low:
        return 'Edge'
    elif 'firefox' in low:
        return 'Firefox'
    elif 'brave' in low:
        return 'Brave'
    elif 'opera' in low:
        return 'Opera'
    elif 'vivaldi' in low:
        return 'Vivaldi'
    elif 'yandexbrowser' in low or low == 'browser.exe':
        return 'Yandex Browser'
    elif 'youtube' in low:
        return 'YouTube Music'
    elif 'apple' in low or 'itunes' in low:
        return 'Apple Music'
    elif 'yandex' in low:
        return 'Яндекс Музыка'
    elif 'aimp' in low:
        return 'AIMP'
    elif 'foobar' in low:
        return 'Foobar2000'
    elif 'potplayer' in low:
        return 'PotPlayer'
    elif 'mpc-hc' in low:
        return 'MPC-HC'
    elif 'mpc-be' in low:
        return 'MPC-BE'
    elif 'vlc' in low:
        return 'VLC'
    elif 'plexamp' in low:
        return 'Plexamp'
    elif 'qobuz' in low:
        return 'Qobuz'
    elif 'tidal' in low:
        return 'Tidal'
    elif 'cider' in low:
        return 'Cider'
    elif 'musicbee' in low:
        return 'MusicBee'
    elif 'winamp' in low:
        return 'Winamp'
    elif 'telegram' in low:
        return 'Telegram'
    elif 'discord' in low:
        return 'Discord'
    elif 'kodi' in low:
        return 'Kodi'
    elif 'feishin' in low:
        return 'Feishin'
    elif 'mpvnet' in low or 'mpv.net' in low:
        return 'mpv.net'
    elif 'mpv' in low:
        return 'MPV'
    else:
        cleaned = app_id.split('!')[0].split('.')[-1].replace('.exe', '')
        return cleaned.capitalize() if cleaned else 'Медиа'


def get_app_icon_str(app_name: str) -> str:
    name_low = app_name.lower()
    if 'deezer' in name_low:
        return '🟣'
    elif 'spotify' in name_low:
        return '🟢'
    elif any(b in name_low for b in ('chrome', 'edge', 'firefox', 'brave', 'opera', 'vivaldi', 'yandex browser')):
        return '🌐'
    elif 'youtube' in name_low:
        return '🔴'
    elif 'twitch' in name_low:
        return '🟣'
    elif 'soundcloud' in name_low or 'vlc' in name_low:
        return '🟠'
    elif 'apple' in name_low or 'cider' in name_low:
        return '🍎'
    elif 'yandex' in name_low or 'яндекс' in name_low:
        return '🟡'
    elif any(b in name_low for b in ('potplayer', 'mpc', 'kodi', 'mpv')):
        return '🎬'
    elif 'telegram' in name_low or 'vk' in name_low:
        return '🔵'
    elif 'feishin' in name_low:
        return '🎵'
    else:
        return '🎧'
