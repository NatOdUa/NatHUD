"""Per-endpoint Windows DPAPI credentials. Never put secrets in DeviceInfo/config."""
import hashlib
import json
from .adapters.android_tv import _on_windows


def _path(host, port):
    from .adapters.android_tv import default_atv_cert_dir
    root = default_atv_cert_dir().parent / 'kodi_credentials'
    return root / (hashlib.sha256(f'{host}:{port}'.encode()).hexdigest() + '.dpapi')


def save_credentials(host, port, username, password):
    from .adapters.android_tv import _dpapi_protect, _atomic_private_write
    if not _on_windows():
        raise RuntimeError('Windows DPAPI is required for persistent Kodi credentials')
    if not username or ':' in username or not isinstance(password, str):
        raise ValueError('Invalid Kodi credentials')
    path = _path(host, port)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps({'username': username, 'password': password}).encode('utf-8')
    _atomic_private_write(path, _dpapi_protect(data))


def load_credentials(host, port):
    path = _path(host, port)
    if not path.exists():
        return None, None
    if not _on_windows():
        raise RuntimeError('Windows DPAPI is required to unlock Kodi credentials')
    from .adapters.android_tv import _dpapi_unprotect
    data = json.loads(_dpapi_unprotect(path.read_bytes()))
    if not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str):
        raise ValueError('Invalid credential record')
    return data['username'], data['password']


def delete_credentials(host, port):
    path = _path(host, port)
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass
