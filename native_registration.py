"""Explicit per-user registration of the bundled Chromium Native Messaging host.

No browser profile edits, admin, store policies, tokens, or arbitrary origins.
A stable public unpacked-extension key gives the same ID in Chrome and Edge.
Registration is not proof that the extension is installed.
"""
import base64
import hashlib
import json
import os
from pathlib import Path

from native_pairing import HOST_NAME, SCOPE

EXTENSION_ID = 'hhclkfblgkieegmacnpcekkmoencaaka'
EXTENSION_ORIGIN = f'chrome-extension://{EXTENSION_ID}/'
EXTRA_EXTENSION_IDS = ()
ALLOWED_ORIGINS = [EXTENSION_ORIGIN] + [f'chrome-extension://{eid}/' for eid in EXTRA_EXTENSION_IDS]
BROWSERS = (r'Software\Google\Chrome\NativeMessagingHosts'+'\\'+HOST_NAME,
            r'Software\Microsoft\Edge\NativeMessagingHosts'+'\\'+HOST_NAME)
EXTRA_CHROMIUM_BASES = (
    r'Software\BraveSoftware\Brave-Browser',
    r'Software\Vivaldi',
    r'Software\Opera Software\Opera Stable',
    r'Software\Chromium',
    r'Software\Yandex\YandexBrowser',
)


class RegistrationError(RuntimeError):
    pass


def extension_id(path):
    """Derive Chromium's unpacked extension ID from its public DER key."""
    try:
        with Path(path).open('rb') as f:
            raw = f.read(65537)
        if len(raw) > 65536:
            return None
        key = json.loads(raw).get('key')
        der = base64.b64decode(key, validate=True)
        if not 1 <= len(der) <= 4096:
            return None
        return hashlib.sha256(der).hexdigest()[:32].translate(
            str.maketrans('0123456789abcdef', 'abcdefghijklmnop'))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def same_path(left, right):
    if not isinstance(left, str) or not left or not Path(left).is_absolute():
        return False
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


class WindowsRegistry:
    """Query both WOW64 views and machine roots before writing only HKCU."""
    def __init__(self):
        import winreg
        self.w = winreg
        self.slots = tuple((root, view, key) for root in ('user', 'machine')
                           for view in (32, 64) for key in BROWSERS)
        self.preferred = tuple(('user', 32, key) for key in BROWSERS)

    def _args(self, slot):
        root, view, key = slot
        w = self.w
        return (w.HKEY_CURRENT_USER if root == 'user' else w.HKEY_LOCAL_MACHINE,
                key, w.KEY_WOW64_32KEY if view == 32 else w.KEY_WOW64_64KEY)

    def read(self, slot):
        root, key, view = self._args(slot)
        try:
            with self.w.OpenKey(root, key, 0, self.w.KEY_QUERY_VALUE | view) as handle:
                value, kind = self.w.QueryValueEx(handle, '')
                # An unexpected type is a conflict, not an absent registration.
                return value if kind == self.w.REG_SZ else False
        except FileNotFoundError:
            return None

    def create(self, slot, value):
        if slot[0] != 'user':
            raise RegistrationError('machine registration is read only')
        root, key, view = self._args(slot)
        with self.w.CreateKeyEx(root, key, 0, self.w.KEY_QUERY_VALUE | self.w.KEY_SET_VALUE | view) as handle:
            try:
                self.w.QueryValueEx(handle, '')
            except FileNotFoundError:
                self.w.SetValueEx(handle, '', 0, self.w.REG_SZ, value)
            else:
                raise RegistrationError('registry changed during registration')

    def remove(self, slot, expected):
        if slot[0] != 'user':
            return
        root, key, view = self._args(slot)
        try:
            with self.w.OpenKey(root, key, 0, self.w.KEY_QUERY_VALUE | self.w.KEY_SET_VALUE | view) as handle:
                value, kind = self.w.QueryValueEx(handle, '')
                if kind == self.w.REG_SZ and same_path(value, expected):
                    # Preserve any other values/subkeys.
                    self.w.DeleteValue(handle, '')
        except FileNotFoundError:
            pass


class NativeRegistration:
    def __init__(self, host, scope, registry=None):
        self.host = Path(host).resolve()
        if self.host.name.casefold() != 'nathud-nmh.exe' or not isinstance(scope, str) or not SCOPE.fullmatch(scope):
            raise ValueError('exact host and profile scope required')
        self.scope = scope
        self.manifest = self.host.with_name(HOST_NAME+'.json')
        self.scope_file = self.manifest.with_suffix('.scope')
        self.extension = self.host.parent/'browser_extension'/'manifest.json'
        self.registry = registry if registry is not None else WindowsRegistry()
        self.payload = dict(name=HOST_NAME, description='NatHUD explicit local pairing',
                            path=str(self.host), type='stdio', allowed_origins=list(ALLOWED_ORIGINS))

    def _files_exist(self):
        return any(p.exists() or p.is_symlink() for p in (self.manifest, self.scope_file))

    def _owned(self):
        try:
            if self.manifest.is_symlink() or self.scope_file.is_symlink():
                return False
            with self.manifest.open('rb') as f:
                raw = f.read(16385)
            with self.scope_file.open('rb') as f:
                scope = f.read(65)
            data = json.loads(raw)
            return (len(raw) <= 16384 and len(scope) <= 64 and scope.decode('ascii').strip() == self.scope
                    and isinstance(data, dict) and data.get('name') == HOST_NAME and data.get('type') == 'stdio'
                    and same_path(data.get('path'), str(self.host)) and data.get('allowed_origins') == list(ALLOWED_ORIGINS))
        except (OSError, ValueError, UnicodeError, TypeError):
            return False

    def _entries(self):
        return {slot: value for slot in self.registry.slots
                if (value := self.registry.read(slot)) is not None}

    def status(self):
        entries = self._entries()
        # Never change an existing registration for another installation or
        # scope; even a machine entry with our path is outside this wizard.
        if any(slot[0] != 'user' or not same_path(value, str(self.manifest))
               for slot, value in entries.items()):
            return 'conflict'
        owned = self._owned()
        if (entries or self._files_exist()) and not owned:
            return 'conflict'
        if not self.host.is_file() or extension_id(self.extension) != EXTENSION_ID:
            return 'missing_files'
        installed = {slot[2] for slot in entries}
        return 'ready' if owned and installed == set(BROWSERS) else 'unconfigured'

    def enable(self):
        status = self.status()
        if status == 'ready':
            return
        if status != 'unconfigured':
            raise RegistrationError(status)
        files, entries = [], []
        try:
            if not self._owned():
                for path, data in ((self.manifest, json.dumps(self.payload, ensure_ascii=False).encode('utf-8')),
                                   (self.scope_file, self.scope.encode('ascii'))):
                    with path.open('xb') as out:
                        files.append(path)
                        out.write(data)
            if not self._owned():
                raise RegistrationError('registration files changed')
            present = self._entries()
            if any(slot[0] != 'user' or not same_path(value, str(self.manifest)) for slot, value in present.items()):
                raise RegistrationError('conflict')
            for slot in self.registry.preferred:
                if not any(key[2] == slot[2] for key in present):
                    self.registry.create(slot, str(self.manifest))
                    entries.append(slot)
            if self.status() != 'ready':
                raise RegistrationError('incomplete registration')
            self._sync_extra_browsers(enable=True)
        except Exception:
            for slot in reversed(entries):
                self.registry.remove(slot, str(self.manifest))
            # Never remove files still referenced by a registration.
            if not any(same_path(v, str(self.manifest)) for v in self._entries().values()):
                for path in reversed(files):
                    path.unlink(missing_ok=True)
            raise

    def disable(self):
        # Even when a different registration exists, never delete that value.
        if not self._owned():
            raise RegistrationError('not owned by current profile')
        for slot, value in self._entries().items():
            if slot[0] == 'user' and same_path(value, str(self.manifest)):
                self.registry.remove(slot, str(self.manifest))
        self._sync_extra_browsers(enable=False)
        if not any(same_path(v, str(self.manifest)) for v in self._entries().values()) and self._owned():
            self.scope_file.unlink()
            self.manifest.unlink()

    def _sync_extra_browsers(self, enable=True):
        """Register or remove HKCU manifest for installed extra Chromium browsers."""
        w = getattr(self.registry, 'w', None)
        if w is None:
            return
        for base in EXTRA_CHROMIUM_BASES:
            nmh_key = base + r'\NativeMessagingHosts\\' + HOST_NAME
            for view in (w.KEY_WOW64_32KEY, w.KEY_WOW64_64KEY):
                try:
                    if enable:
                        try:
                            with w.OpenKey(w.HKEY_CURRENT_USER, base, 0, w.KEY_QUERY_VALUE | view):
                                pass
                        except OSError:
                            continue
                        with w.CreateKeyEx(w.HKEY_CURRENT_USER, nmh_key, 0, w.KEY_QUERY_VALUE | w.KEY_SET_VALUE | view) as h:
                            try:
                                existing, kind = w.QueryValueEx(h, '')
                                if kind == w.REG_SZ and existing and not same_path(existing, str(self.manifest)):
                                    continue
                            except FileNotFoundError:
                                pass
                            w.SetValueEx(h, '', 0, w.REG_SZ, str(self.manifest))
                    else:
                        try:
                            with w.OpenKey(w.HKEY_CURRENT_USER, nmh_key, 0, w.KEY_QUERY_VALUE | w.KEY_SET_VALUE | view) as h:
                                existing, kind = w.QueryValueEx(h, '')
                                if kind == w.REG_SZ and same_path(existing, str(self.manifest)):
                                    w.DeleteValue(h, '')
                        except FileNotFoundError:
                            pass
                except OSError:
                    continue


def registration_for(host, scope):
    if os.name != 'nt':
        return None
    return NativeRegistration(host, scope)


def registration_ready(host, scope):
    try:
        registration = registration_for(host, scope)
        return registration is not None and registration.status() == 'ready'
    except (OSError, ValueError, RegistrationError):
        return False
