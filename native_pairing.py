"""Optional Windows Native Messaging pairing ticket. Same-logon trust boundary.
No token in files or arguments. Explicit opt-in; stable unpacked ID in R9.4, legacy DEV registration supported.
"""
import json
import os
import re
import time
from pathlib import Path

HOST_NAME='ua.od.nat.nathud'
CREDENTIAL='NatHUD/BrowserBridge/session/v1'  # legacy, never used by scoped HUD/host
SCOPE=re.compile(r'[0-9a-f]{32}',re.ASCII)

def ticket_target(scope):
    if not isinstance(scope,str) or not SCOPE.fullmatch(scope):raise ValueError('explicit profile scope required')
    return 'NatHUD/Profile/'+scope+'/BrowserBridge/session/v2'

def registered_scope(manifest):
    try:
        raw=Path(manifest).with_suffix('.scope').read_bytes()
        if len(raw)>64:return None
        scope=raw.decode('ascii').strip()
        return scope if SCOPE.fullmatch(scope) else None
    except (OSError,UnicodeError):return None
TOKEN=re.compile(r'[A-Za-z0-9_-]{43}',re.ASCII)
ORIGIN=re.compile(r'chrome-extension://[a-p]{32}/',re.ASCII)
TTL=45


def _valid_port(port):
    return type(port) is int and 1024<=port<=65535

def pack_ticket(token,now=None,port=None):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):raise ValueError('invalid ticket')
    payload={'version':1,'token':token,'expires':int(time.time() if now is None else now)+TTL}
    if port is not None:
        if not _valid_port(port):raise ValueError('invalid port')
        payload['port']=port
    return json.dumps(payload,separators=(',',':'))


def unpack_ticket_info(raw,now=None,default_port=51839):
    try:
        if not isinstance(raw,str) or len(raw)>1024:return None,None
        data=json.loads(raw);now=time.time() if now is None else now
        if (not isinstance(data,dict) or data.get('version')!=1 or type(data.get('expires')) is not int
                or not now<data['expires']<=now+TTL+2 or not isinstance(data.get('token'),str)
                or not TOKEN.fullmatch(data['token'])):return None,None
        port=data.get('port',default_port)
        if not _valid_port(port):return None,None
        return data['token'],port
    except (ValueError,TypeError):return None,None


def unpack_ticket(raw,now=None):
    token,_=unpack_ticket_info(raw,now=now)
    return token


def read_ticket(scope):
    from navidrome_credentials import read_password
    return read_password(ticket_target(scope))


def publish_ticket(token,scope,port=None):
    if os.name!='nt':raise OSError('Windows required')
    from feishin_remote import _advapi
    ctypes,wt,cred,adv=_advapi();data=pack_ticket(token,port=port).encode('utf-16-le')
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    # CRED_PERSIST_SESSION: no disk plaintext and no use by other logon sessions.
    c=cred(0,1,ticket_target(scope),None,wt.FILETIME(),len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)),1,0,None,None,'NatHUD')
    if not adv.CredWriteW(ctypes.byref(c),0):raise ctypes.WinError(ctypes.get_last_error())


def revoke_ticket(token,scope):
    if os.name!='nt':return
    from feishin_remote import _advapi
    # Do not remove a ticket from a successor bridge.
    try:
        raw=read_ticket(scope)
        data=json.loads(raw) if isinstance(raw,str) and len(raw)<=1024 else {}
        if isinstance(data,dict) and data.get('token')==token:
            _,_,_,adv=_advapi();adv.CredDeleteW(ticket_target(scope),1,0)
    except (OSError,ValueError):pass


def allowed_origin(origin,manifest):
    if not isinstance(origin,str) or not ORIGIN.fullmatch(origin):return False
    try:
        with open(manifest,'rb') as stream:raw=stream.read(16385)
        if len(raw)>16384:return False
        data=json.loads(raw)
        origins=data.get('allowed_origins',[])
        return data.get('name')==HOST_NAME and data.get('type')=='stdio' and isinstance(origins,list) and 1<=len(origins)<=8 and all(isinstance(x,str) and ORIGIN.fullmatch(x) for x in origins) and origin in origins
    except (OSError,ValueError,TypeError,AttributeError):return False
