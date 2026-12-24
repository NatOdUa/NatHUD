"""Windows-only user-scoped DPAPI storage. No plaintext fallback. No bundled secret."""
import os,ctypes,base64,hashlib
from ctypes import wintypes

class Blob(ctypes.Structure):
    _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]

def _blob(data):
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    return Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte))),buf

def _transform(data,scope,protect):
    if os.name!='nt':raise OSError('Windows DPAPI required')
    source,src_buf=_blob(data);entropy,entropy_buf=_blob(hashlib.sha256(scope.encode()).digest());result=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    fn=crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes=[ctypes.POINTER(Blob),wintypes.LPCWSTR if protect else ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL;kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not fn(ctypes.byref(source),None,ctypes.byref(entropy),None,None,1,ctypes.byref(result)):raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(result.pbData,result.cbData)
    finally:kernel.LocalFree(result.pbData)

def protect(secret,scope):
    if not isinstance(secret,str) or not 32<=len(secret)<=512:raise ValueError('invalid secret')
    return base64.b64encode(_transform(secret.encode(),scope,True)).decode('ascii')

def unprotect(value,scope):
    if not isinstance(value,str) or not value or len(value)>8192:return ''
    try:
        secret=_transform(base64.b64decode(value,validate=True),scope,False).decode()
        return secret if 32<=len(secret)<=512 else ''
    except Exception:return ''
