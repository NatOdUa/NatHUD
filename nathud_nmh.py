"""Native Messaging host: one bounded request, no Qt, no command execution."""
import http.client
import json
import struct
import sys
from pathlib import Path
from native_pairing import allowed_origin, read_ticket, unpack_ticket_info, registered_scope
from native_sessions import valid_epoch, valid_token

MAX_REQUEST=4096
PORT=51839

def read_exact(stream,n):
    parts=bytearray()
    while len(parts)<n:
        data=stream.read(n-len(parts))
        if not data:raise EOFError('short frame')
        parts.extend(data)
    return bytes(parts)

def redeem_grant(grant,origin,epoch,port=PORT):
    # No proxy, redirect, credentials file, or arbitrary destination.
    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1.5)
    try:
        body=json.dumps({'epoch':epoch},separators=(',',':')).encode()
        connection.request('POST','/native/pair',body,{'Authorization':'Bearer '+grant,
                           'Origin':origin.rstrip('/'),'Content-Type':'application/json'})
        response=connection.getresponse()
        raw=response.read(4097)
        if response.status!=200 or len(raw)>4096:return None
        result=json.loads(raw)
        token=result.get('token') if isinstance(result,dict) and result.get('ok') is True else None
        return token if valid_token(token) and token!=grant else None
    except (OSError,ValueError,http.client.HTTPException):
        return None
    finally:
        connection.close()

def exchange(stream,out,origin,manifest,read=None,redeem=redeem_grant):
    try:
        n=struct.unpack('<I',read_exact(stream,4))[0]
        if not 1<=n<=MAX_REQUEST:raise ValueError('frame size')
        request=json.loads(read_exact(stream,n))
        if (not isinstance(request,dict) or set(request)!={'op','version','epoch'}
                or request['op']!='pair' or type(request['version']) is not int
                or request['version']!=2 or not valid_epoch(request['epoch'])
                or not allowed_origin(origin,manifest)):
            raise ValueError('not permitted')
        if read is None:
            scope=registered_scope(manifest)
            if scope is None:raise ValueError('profile scope missing')
            raw=read_ticket(scope)
        else:raw=read()
        grant,port=unpack_ticket_info(raw)
        if grant:
            token=redeem(grant,origin,request['epoch'],port=port) if redeem is redeem_grant else redeem(grant,origin,request['epoch'])
        else:
            token=None
        if valid_token(token) and token!=grant:
            reply={'ok':True,'token':token}
            if port!=PORT:reply['port']=port
        else:
            reply={'ok':False,'error':'bridge_not_ready'}
    except Exception:
        reply={'ok':False,'error':'not_permitted'}
    data=json.dumps(reply,separators=(',',':')).encode()
    out.write(struct.pack('<I',len(data))+data);out.flush()
    return reply['ok']

def main():
    base=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    # Inno uninstaller only: no request framing, no arbitrary registry key.
    # Remove only the stable host registration that points to this installation.
    if sys.argv[1:]==['--unregister-installed']:
        if sys.platform!='win32' or not getattr(sys,'frozen',False):return 2
        from native_registration import NativeRegistration, RegistrationError
        scope=registered_scope(base/'ua.od.nat.nathud.json')
        if scope:
            try:NativeRegistration(base/'nathud-nmh.exe',scope).disable()
            except (OSError, ValueError, RegistrationError):return 2
        return 0
    # Inno installer only: register HKCU Native Messaging for this installation when unconfigured.
    if sys.argv[1:]==['--register-installed']:
        if sys.platform!='win32' or not getattr(sys,'frozen',False):return 2
        from native_registration import NativeRegistration, RegistrationError
        from profile_scope import profile_scope
        try:
            scope=profile_scope(base/'config.json',base/'NatHUD.exe')
            reg=NativeRegistration(base/'nathud-nmh.exe',scope)
            if reg.status()=='unconfigured':
                reg.enable()
        except (OSError, ValueError, RegistrationError):
            return 0
        return 0
    if sys.platform=='win32':
        import msvcrt, os
        msvcrt.setmode(sys.stdin.fileno(),os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(),os.O_BINARY)
    origin=sys.argv[1] if len(sys.argv)>1 else ''
    exchange(sys.stdin.buffer,sys.stdout.buffer,origin,base/'ua.od.nat.nathud.json')

if __name__=='__main__':sys.exit(main())
