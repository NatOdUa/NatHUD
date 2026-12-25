"""Canonical, non-secret per-profile namespace. No legacy credential adoption."""
import hashlib
import os

def profile_scope(path, executable):
    parts=[os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(p)))) for p in (path,executable)]
    return hashlib.sha256(('\0'.join(parts)).encode('utf-8')).hexdigest()[:32]

def profile_credential(path, executable):
    return 'NatHUD/Profile/'+profile_scope(path,executable)+'/FeishinRemote/v2'

def profile_autostart(path, executable):
    return 'NatHUD_Profile_'+profile_scope(path,executable)
