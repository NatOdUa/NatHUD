"""User-scoped Windows Credential Manager. Target bound to profile/server/account."""
import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from feishin_remote import _advapi


def target_for(profile, url, user):
    try:
        parsed=urlsplit(url)
        if (parsed.scheme not in ('http','https') or not parsed.hostname or not user
                or parsed.username or parsed.password or parsed.query or parsed.fragment):
            return None
        key='\0'.join((os.path.normcase(str(Path(profile).resolve())),url.rstrip('/'),user))
        return 'NatHUD/Navidrome/v1/'+hashlib.sha256(key.encode()).hexdigest()
    except (ValueError, TypeError, OSError):
        return None


def read_password(target):
    if os.name!='nt' or not target:return ''
    ctypes, _, cred, adv = _advapi()
    ptr=ctypes.POINTER(cred)()
    if not adv.CredReadW(target,1,0,ctypes.byref(ptr)):return ''
    try:
        size=ptr.contents.CredentialBlobSize
        return ctypes.string_at(ptr.contents.CredentialBlob,size).decode('utf-16-le') if size else ''
    finally:adv.CredFree(ptr)


def write_password(target, user, password):
    if os.name!='nt' or not target:raise OSError('Windows Credential Manager required')
    if not isinstance(password,str) or not password or len(password.encode('utf-16-le'))>2560:
        raise ValueError('invalid password length')
    ctypes, wt, cred, adv = _advapi()
    data=password.encode('utf-16-le')
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    c=cred(0,1,target,None,wt.FILETIME(),len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)),2,0,None,None,user)
    if not adv.CredWriteW(ctypes.byref(c),0):raise ctypes.WinError(ctypes.get_last_error())
    if read_password(target)!=password:raise OSError('credential readback failed')


def load_for_profile(cfg, profile, read=read_password, write=write_password):
    """Migrate only after verified storage. Failure keeps legacy disk value intact."""
    cfg.pop('_navidrome_runtime_password',None)
    target=target_for(profile,cfg.get('navidrome_url',''),cfg.get('navidrome_user',''))
    legacy=cfg.get('navidrome_pass') or ''
    if not target:return False
    if legacy:
        write(target,cfg['navidrome_user'],legacy)
        if read(target)!=legacy:raise OSError('credential readback failed')
        cfg['_navidrome_runtime_password']=legacy
        cfg['navidrome_pass']=''
        return True
    cfg['_navidrome_runtime_password']=read(target)
    return False


def disk_config(cfg):
    return {k:v for k,v in cfg.items() if k!='_navidrome_runtime_password'}
