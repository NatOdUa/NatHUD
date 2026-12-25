"""Windows named-pipe transport isolated from Qt. No GUI imports."""
import ctypes
from ctypes import wintypes
import glob, itertools, json, threading, time
from audio_routing import audio_identity
from feishin_navigation import feishin_process_binding
from recovery_state import BindingCache
from recovery_logging import safe_failure
from mpv_support import ReplyReader, BatchReplyReader, select_pipe, collect_batch_snapshot, MAX_IPC_BYTES

class _Overlapped(ctypes.Structure):
    _fields_=[('Internal',ctypes.c_size_t),('InternalHigh',ctypes.c_size_t),
              ('Offset',wintypes.DWORD),('OffsetHigh',wintypes.DWORD),('hEvent',wintypes.HANDLE)]


class MpvClient:
    def __init__(self, configured_pipe=''):
        self.configured_pipe = configured_pipe
        self._kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k = self._kernel32
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = wintypes.HANDLE
        k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.WriteFile.restype = wintypes.BOOL
        k.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
        k.PeekNamedPipe.restype = wintypes.BOOL
        k.ReadFile.argtypes = list(k.WriteFile.argtypes)
        k.ReadFile.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.GetNamedPipeServerProcessId.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.ULONG)]
        k.GetNamedPipeServerProcessId.restype=wintypes.BOOL
        k.CreateEventW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.BOOL,wintypes.LPCWSTR]
        k.CreateEventW.restype=wintypes.HANDLE
        k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        k.WaitForSingleObject.restype=wintypes.DWORD
        k.GetOverlappedResult.argtypes=[wintypes.HANDLE,ctypes.POINTER(_Overlapped),ctypes.POINTER(wintypes.DWORD),wintypes.BOOL]
        k.GetOverlappedResult.restype=wintypes.BOOL
        k.CancelIoEx.argtypes=[wintypes.HANDLE,ctypes.POINTER(_Overlapped)]
        k.CancelIoEx.restype=wintypes.BOOL
        self._pending_io=None
        self._request_ids = itertools.count(1)
        self._ipc_lock = threading.RLock()
        self._binding_cache = BindingCache()

    def _pipe(self):
        choices=glob.glob(r'\\.\pipe\mpvserver-*')
        selected=select_pipe(choices,self.configured_pipe)
        if selected or self.configured_pipe or len(set(choices))<=1:return selected
        # An explicit missing pipe stays missing. Automatic mode can choose
        # only a unique live Feishin owner among multiple candidate servers.
        owners=[pipe for pipe in set(choices) if self._owned_by_feishin(pipe)]
        return owners[0] if len(owners)==1 else None

    def feishin_pipe(self, pipe):
        """Verify a Feishin-owned MPV process before trying its native API."""
        if not pipe or self._pipe()!=pipe:return False
        return self._owned_by_feishin(pipe)

    def _owned_by_feishin(self,pipe):
        try:
            import psutil
            if not self._ipc_lock.acquire(timeout=.25):return False
            try:
                if not self._reap_pending():return False
                k=self._kernel32
                handle=k.CreateFileW(pipe,0xC0000000,0,None,3,0,None)  # identity query only; never write
                if handle in (None,0,ctypes.c_void_p(-1).value):return False
                try:
                    pid=wintypes.ULONG()
                    if not k.GetNamedPipeServerProcessId(handle,ctypes.byref(pid)):return False
                    proc=psutil.Process(pid.value)
                    # MPV may run in the Feishin process itself or as a
                    # descendant. Never infer ownership from pipe name.
                    for _ in range(5):
                        if not proc or not proc.is_running():break
                        identity=audio_identity(proc.exe())
                        if proc.name().casefold()=='feishin.exe' and identity and identity[0]=='feishin.exe' and identity[1]:
                            return True
                        proc=proc.parent()
                    return False
                finally:k.CloseHandle(handle)
            finally:self._ipc_lock.release()
        except Exception:return False

    def pipe_server_stamp(self, pipe):
        """Get actual named-pipe server PID and creation time (no writes)."""
        if not pipe or self._pipe()!=pipe:
            return None
        try:
            import psutil
            if not self._ipc_lock.acquire(timeout=.25):return None
            try:
                if not self._reap_pending():return None
                k=self._kernel32
                handle=k.CreateFileW(pipe,0xC0000000,0,None,3,0,None)
                if handle in (None,0,ctypes.c_void_p(-1).value):
                    return None
                try:
                    pid=wintypes.ULONG()
                    if not k.GetNamedPipeServerProcessId(handle,ctypes.byref(pid)):
                        return None
                    proc=psutil.Process(pid.value)
                    return (proc.pid,proc.create_time()) if proc.is_running() else None
                finally:
                    k.CloseHandle(handle)
            finally:self._ipc_lock.release()
        except Exception:
            return None

    def feishin_smtc_binding(self, pipe):
        """Resolve exact process ownership off the GUI thread; never guess PID
        from pipe name. Do not hold the IPC lock while scanning processes."""
        stamp=self.pipe_server_stamp(pipe)
        if not stamp:
            return None
        def resolve():
            try:
                import psutil
                binding=feishin_process_binding(psutil.Process(stamp[0]),psutil.process_iter(['name']))
                return binding if binding and binding[0][:2]==stamp and self.pipe_server_stamp(pipe)==stamp else None
            except Exception as exc:
                safe_failure('MPV ownership',exc)
                return None
        return self._binding_cache.get(pipe,stamp,resolve)

    def _handle_matches_stamp(self, handle, stamp):
        """Check the actual opened server before writing, not a separately opened pipe."""
        if stamp is None:
            return False
        try:
            import psutil
            pid=wintypes.ULONG()
            if not self._kernel32.GetNamedPipeServerProcessId(handle,ctypes.byref(pid)) or pid.value!=stamp[0]:
                return False
            proc=psutil.Process(pid.value)
            return proc.is_running() and proc.create_time()==stamp[1]
        except (OSError, ValueError, TypeError, IndexError):
            return False
        except Exception as exc:
            safe_failure('MPV pipe identity',exc)
            return False

    def for_stamp(self, stamp):
        return StampedMpv(self,stamp)

    def _reap_pending(self):
        # Never release an OVERLAPPED or its buffer while the kernel may use it.
        pending=getattr(self,'_pending_io',None)
        if pending is None:return True
        handle,event,overlap,buffer=pending
        k=self._kernel32
        if k.WaitForSingleObject(event,0)!=0:return False
        k.CloseHandle(event);k.CloseHandle(handle);self._pending_io=None
        return True

    def _io(self,handle,method,buffer,length,deadline):
        k=self._kernel32
        if time.monotonic()>=deadline:return None
        event=k.CreateEventW(None,True,False,None)
        if not event:return None
        ov=_Overlapped();ov.hEvent=event
        n=wintypes.DWORD()
        deferred=False
        try:
            ok=method(handle,buffer,length,None,ctypes.byref(ov))
            if ok:return n.value if k.GetOverlappedResult(handle,ctypes.byref(ov),ctypes.byref(n),False) else None
            if getattr(ctypes,'get_last_error',lambda:0)()!=997:return None  # ERROR_IO_PENDING
            remaining=deadline-time.monotonic()
            # Floor whole milliseconds; rounding upward can add a spurious
            # tick at high monotonic-clock values (e.g. 20.00000004 ms).
            wait=max(1,int(remaining*1000)) if remaining>0 else 0
            if k.WaitForSingleObject(event,wait)==0:
                return n.value if k.GetOverlappedResult(handle,ctypes.byref(ov),ctypes.byref(n),False) else None
            # Cancel only this operation. A cancellation is not a completion.
            # Retain both handles, buffer and OVERLAPPED until its event signals.
            self._pending_io=(handle,event,ov,buffer);deferred=True
            k.CancelIoEx(handle,ctypes.byref(ov))
            return None
        finally:
            if not deferred:k.CloseHandle(event)

    def _close_transaction(self,handle):
        # Outstanding cancelled I/O owns this handle until the next reap.
        pending=getattr(self,'_pending_io',None)
        if pending is None or pending[0]!=handle:self._kernel32.CloseHandle(handle)

    def send(self, command, timeout_sec=0.25, *, pipe_path=None, expected_stamp=None):
        deadline=time.monotonic()+timeout_sec
        if not self._ipc_lock.acquire(timeout=max(0.,deadline-time.monotonic())):return None
        try:
            remaining=deadline-time.monotonic()
            if remaining<=0:return None
            return self._send_locked(command,remaining,pipe_path=pipe_path,expected_stamp=expected_stamp)
        finally:self._ipc_lock.release()

    def _send_locked(self, command, timeout_sec, *, pipe_path=None, expected_stamp=None):
        request_id=next(self._request_ids)
        try:payload=(json.dumps({'command':command,'request_id':request_id},allow_nan=False)+'\n').encode('utf-8')
        except (ValueError,TypeError):return None
        parser=ReplyReader(request_id)
        result=self._exchange(payload,parser,timeout_sec,pipe_path=pipe_path,expected_stamp=expected_stamp)
        return result if isinstance(result,dict) and result.get('error')=='success' else None

    def _exchange(self,payload,parser,timeout_sec,*,pipe_path,expected_stamp):
        deadline=time.monotonic()+timeout_sec
        if not self._reap_pending():return None
        pipe_path=pipe_path or self._pipe()
        if not pipe_path or time.monotonic()>=deadline:return None
        k=self._kernel32
        handle=k.CreateFileW(pipe_path,0xC0000000,0,None,3,0x40000000,None)  # FILE_FLAG_OVERLAPPED
        if handle in (None,0,ctypes.c_void_p(-1).value):return None
        try:
            if expected_stamp is not None and not self._handle_matches_stamp(handle,expected_stamp):return None
            if self._io(handle,k.WriteFile,ctypes.create_string_buffer(payload),len(payload),deadline)!=len(payload):return None
            while time.monotonic()<deadline:
                size=min(16384,MAX_IPC_BYTES+1-parser.total)
                if size<=0:return None
                chunk=ctypes.create_string_buffer(size)
                n=self._io(handle,k.ReadFile,chunk,size,deadline)
                if not n:return None
                result=parser.feed(chunk.raw[:n])
                if result:return result
            return None
        except (OSError,ValueError,TypeError) as exc:
            safe_failure('MPV exchange',exc);return None
        finally:self._close_transaction(handle)

    def get(self, prop, *, pipe_path=None):
        r=self.send(['get_property',prop],pipe_path=pipe_path)
        return r.get('data') if r else None

    def get_many(self,props,*,pipe_path,timeout_sec=.45,expected_stamp=None):
        if not pipe_path or not 1<=len(props)<=32:return None
        deadline=time.monotonic()+timeout_sec
        if not self._ipc_lock.acquire(timeout=max(0.,deadline-time.monotonic())):return None
        try:
            ids=[next(self._request_ids) for _ in props]
            payload=''.join(json.dumps({'command':['get_property',prop],'request_id':rid})+'\n' for prop,rid in zip(props,ids)).encode('utf-8')
            parser=BatchReplyReader(ids)
            if self._exchange(payload,parser,deadline-time.monotonic(),pipe_path=pipe_path,expected_stamp=expected_stamp):
                return [parser.replies[rid] for rid in ids]
            return None
        finally:self._ipc_lock.release()

    def read_snapshot(self):
        pipe=self._pipe()
        if not pipe:return {}
        stamp=self.pipe_server_stamp(pipe)
        if not stamp:return {}
        result=collect_batch_snapshot(lambda props:self.get_many(props,pipe_path=pipe,expected_stamp=stamp),
                                      navigation_identity=bool(getattr(self,'nav_identity_enabled',False)))
        if result:
            result['_pipe_path']=pipe
            result['_pipe_server_stamp']=stamp
            result['_feishin_smtc_binding']=self.feishin_smtc_binding(pipe)
            # Extra lyrics properties are queried only once for a new track.
            # Keep failures local to lyrics rather than losing playback state.
            identity=(pipe,stamp,result['path'])
            if not result.get('lyrics'):
                cached=getattr(self,'_lyrics_probe_cache',(None,''))
                if cached[0]!=identity:
                    values=self.get_many(('path','metadata/by-key/lyrics','metadata/by-key/LYRICS','lyrics','path'),pipe_path=pipe,expected_stamp=stamp)
                    if values and values[0]==values[-1]==result['path']:
                        cached=(identity,next((v for v in values[1:-1] if isinstance(v,str) and v),''))
                        self._lyrics_probe_cache=cached
                if cached[0]==identity:result['lyrics']=cached[1]
        return result if result and self.pipe_server_stamp(pipe)==stamp else {}

    def command(self, *args):
        if len(args) == 1 and isinstance(args[0], (list, tuple)):
            return self.send(list(args[0]))
        return self.send(list(args))


class StampedMpv:
    """Read/write view of a single observed server incarnation. Never retarget.

    The stamp is checked on the handle used for each transaction. A pipe
    replacement between a separate preflight and WriteFile cannot receive an
    old command. This object has no mutable selection state.
    """
    def __init__(self, client, stamp):
        self.client=client
        self.stamp=stamp

    def _pipe(self):
        return self.client._pipe() if self.stamp else None

    def pipe_server_stamp(self, pipe):
        actual=self.client.pipe_server_stamp(pipe)
        return actual if self.stamp and actual==self.stamp else None

    def feishin_pipe(self, pipe):
        return bool(self.pipe_server_stamp(pipe) and self.client.feishin_pipe(pipe) and self.pipe_server_stamp(pipe))

    def feishin_smtc_binding(self, pipe):
        if not self.pipe_server_stamp(pipe):return None
        binding=self.client.feishin_smtc_binding(pipe)
        return binding if binding and binding[0][:2]==self.stamp and self.pipe_server_stamp(pipe) else None

    def send(self, command, timeout_sec=.25, *, pipe_path=None):
        if not self.stamp or not pipe_path:return None
        return self.client.send(command,timeout_sec,pipe_path=pipe_path,expected_stamp=self.stamp)

    def get(self, prop, *, pipe_path=None):
        result=self.send(['get_property',prop],pipe_path=pipe_path)
        return result.get('data') if result else None

    def get_many(self, props, *, pipe_path, timeout_sec=.45):
        if not self.stamp:return None
        return self.client.get_many(props,pipe_path=pipe_path,timeout_sec=timeout_sec,expected_stamp=self.stamp)
