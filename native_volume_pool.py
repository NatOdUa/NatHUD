"""One short-lived, reusable Feishin Remote socket, owned by a background event loop.

The route key includes the verified pipe incarnation and credentials. The live
MPV guard still runs before every write. A failure after dispatch is never a
reason to write again via MPV. Nothing is persisted or logged from this socket.
"""
import asyncio
import threading
from feishin_remote import FeishinRemoteSession, local_native_volume_attempt, load_remote_credentials, native_song_matches


class NativeVolumePool:
    def __init__(self, factory=FeishinRemoteSession, idle=10.):
        self.factory, self.idle=factory,idle
        self.lock=threading.Lock()
        self.loop=None;self.thread=None;self.closed=False
        self.session=None;self.key=None;self.reader=None;self.timer=None;self.serial=None;self.idle_epoch=0

    def _ensure_loop(self):
        with self.lock:
            if self.closed:return None
            if self.loop is None:
                self.loop=asyncio.new_event_loop()
                self.thread=threading.Thread(target=self._run,name='NatHUD native volume',daemon=True)
                self.thread.start()
            return self.loop

    def _run(self):
        loop=self.loop
        asyncio.set_event_loop(loop)
        try:loop.run_forever()
        finally:
            tasks=asyncio.all_tasks(loop)
            for task in tasks:task.cancel()
            if tasks:loop.run_until_complete(asyncio.gather(*tasks,return_exceptions=True))
            loop.close()

    async def _drop(self):
        self.idle_epoch+=1
        if self.timer:
            self.timer.cancel();self.timer=None
        reader,self.reader=self.reader,None
        if reader:
            reader.cancel()
            await asyncio.gather(reader,return_exceptions=True)
        session,self.session=self.session,None
        self.key=None
        if session:await session.close()

    async def _receive(self,session):
        try:
            while True:await session.receive()
        except Exception:
            # A dead/unreadable socket must never supply a stale state.
            session.state={}

    async def _expire(self, epoch):
        async with self.serial:
            # An expiry callback may already be waiting for the lock when a
            # new request cancels its TimerHandle. Never close the renewed socket.
            if epoch == self.idle_epoch:await self._drop()

    async def _request(self,key,valid,kind,value,guard,current):
        if self.serial is None:self.serial=asyncio.Lock()
        async with self.serial:
            self.idle_epoch+=1
            if self.timer:self.timer.cancel();self.timer=None
            if not valid():return 'rejected',None
            if (self.key!=key or not self.session or not self.session.state or
                    not self.reader or self.reader.done() or self.session.ws.closed):
                await self._drop()
                if not valid():return 'rejected',None
                self.session=self.factory(key[2],key[3],key[4])
                try:await self.session.connect()
                except Exception:
                    await self._drop()
                    return 'unavailable_before_write',None
                self.key=key
                self.reader=asyncio.create_task(self._receive(self.session))
            try:
                session=self.session
                outcome=await local_native_volume_attempt(session,valid,kind,value,
                            state_guard=guard,current_volume=current,reuse=True)
                if outcome[0] in ('unconfirmed','unavailable_before_write'):
                    await self._drop()
                return outcome
            except BaseException:
                await self._drop()
                raise
            finally:
                if self.session:
                    epoch=self.idle_epoch
                    self.timer=asyncio.get_running_loop().call_later(self.idle,lambda:asyncio.create_task(self._expire(epoch)))

    def attempt(self,route,port,user,password,valid,kind,value,*,state_guard,current_volume):
        if not valid() or not route[1]:return 'rejected',None
        if not user and not password:user,password,_=load_remote_credentials()
        loop=self._ensure_loop()
        if loop is None:return 'rejected',None
        # route is the exact pipe + server creation stamp (not a title).
        key=(*route,port,user,password)
        alive=threading.Event();alive.set()
        def bounded():return alive.is_set() and not self.closed and valid()
        coro=self._request(key,bounded,kind,value,state_guard,current_volume)
        try:future=asyncio.run_coroutine_threadsafe(coro,loop)
        except RuntimeError:
            coro.close();return 'rejected',None
        try:return future.result(timeout=2.2)
        except Exception:
            alive.clear();future.cancel()
            return 'unconfirmed',None

    def close(self):
        with self.lock:
            self.closed=True
            loop=self.loop
        if loop and not loop.is_closed():
            async def shutdown():
                if self.serial is None:await self._drop()
                else:
                    async with self.serial:await self._drop()
            coro=shutdown()
            try:
                future=asyncio.run_coroutine_threadsafe(coro,loop)
                future.add_done_callback(lambda _:loop.call_soon_threadsafe(loop.stop))
            except RuntimeError:coro.close()


class FeishinRemoteWatcher:
    """Lazy, passive WebSocket subscriber for Feishin Remote push events.

    Stays completely idle (no thread, no socket) unless the active source is a
    verified Feishin process with native Remote enabled. Switching to any other
    player immediately drops the socket (0% idle overhead).
    """
    def __init__(self, factory=FeishinRemoteSession, retry_delay=15.0):
        self.factory = factory
        self.retry_delay = float(retry_delay)
        self.lock = threading.Lock()
        self.loop = None
        self.thread = None
        self.closed = False
        self._target = None
        self._state = None
        self._cred_epoch = 0
        self._wake = None
        self._task = None

    def _run_loop(self, loop):
        asyncio.set_event_loop(loop)
        try:
            self._wake = asyncio.Event()
            self._task = loop.create_task(self._watch_loop())
            loop.run_forever()
        finally:
            tasks = asyncio.all_tasks(loop)
            for t in tasks:
                t.cancel()
            if tasks:
                loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
            loop.close()

    def _wake_loop(self):
        loop = self.loop
        if loop and not loop.is_closed():
            def _trigger():
                if self._wake is not None:
                    self._wake.set()
            try:
                loop.call_soon_threadsafe(_trigger)
            except RuntimeError:
                pass

    def _ensure_loop(self):
        with self.lock:
            if self.closed:
                return False
            if self.loop is None:
                loop = asyncio.new_event_loop()
                self.loop = loop
                self.thread = threading.Thread(
                    target=self._run_loop, args=(loop,), name='NatHUD feishin watcher', daemon=True
                )
                self.thread.start()
            return True

    def sync_target(self, port):
        norm = int(port) if port else None
        if norm is not None and not 1 <= norm <= 65535:
            norm = None
        need_start = False
        changed = False
        with self.lock:
            if self.closed:
                return
            target = (norm, self._cred_epoch) if norm is not None else None
            if target == self._target:
                return
            self._target = target
            if target is None:
                self._state = None
            changed = True
            need_start = target is not None and self.loop is None
        if need_start:
            self._ensure_loop()
        if changed:
            self._wake_loop()

    def reset(self):
        with self.lock:
            self._cred_epoch += 1
            self._state = None
            if self._target is not None:
                self._target = (self._target[0], self._cred_epoch)
        self._wake_loop()

    def snapshot(self, port, metadata, media_title):
        if not port:
            return None
        with self.lock:
            target = self._target
            state = dict(self._state) if isinstance(self._state, dict) else None
        if target is None or target[0] != int(port) or state is None:
            return None
        if not native_song_matches(state, metadata, media_title):
            return None
        song = state.get('song')
        if not isinstance(song, dict):
            return None
        sid = song.get('id')
        fav = song.get('userFavorite')
        if not isinstance(sid, str) or not sid.strip() or not isinstance(fav, bool):
            return None
        img = song.get('imageUrl') if isinstance(song.get('imageUrl'), str) else ''
        return sid, bool(fav), img

    def rating_snapshot(self, port, metadata, media_title):
        if not port:
            return None
        with self.lock:
            target = self._target
            state = dict(self._state) if isinstance(self._state, dict) else None
        if target is None or target[0] != int(port) or state is None:
            return None
        if not native_song_matches(state, metadata, media_title):
            return None
        song = state.get('song')
        if not isinstance(song, dict):
            return None
        sid = song.get('id')
        if not isinstance(sid, str) or not sid.strip():
            return None
        rv = song.get('userRating')
        if rv is None:
            rating = 0
        elif isinstance(rv, bool) or not isinstance(rv, (int, float)):
            return None
        else:
            rating = int(rv)
            if not 0 <= rating <= 5:
                return None
        return sid, rating

    async def _sleep_or_wake(self, delay):
        if self._wake.is_set():
            return
        try:
            await asyncio.wait_for(self._wake.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass

    async def _watch_loop(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                target = self._target
            if target is None:
                await self._wake.wait()
                self._wake.clear()
                continue
            self._wake.clear()
            port = target[0]
            try:
                _reader, writer = await asyncio.wait_for(
                    asyncio.open_connection('127.0.0.1', port), timeout=0.05
                )
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
            except Exception:
                with self.lock:
                    if self._target == target:
                        self._state = None
                await self._sleep_or_wake(self.retry_delay)
                continue

            session = self.factory(port)
            try:
                await session.connect()
                with self.lock:
                    if self.closed or self._target != target:
                        continue
                    self._state = dict(session.state)
                while True:
                    with self.lock:
                        if self.closed or self._target != target:
                            break
                    recv_task = asyncio.create_task(session.receive())
                    wake_task = asyncio.create_task(self._wake.wait())
                    done, pending = await asyncio.wait(
                        (recv_task, wake_task), return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in pending:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                    if wake_task in done:
                        self._wake.clear()
                        with self.lock:
                            if self.closed or self._target != target:
                                break
                        continue
                    try:
                        recv_task.result()
                    except Exception:
                        with self.lock:
                            if self._target == target:
                                self._state = None
                        await self._sleep_or_wake(self.retry_delay)
                        break
                    with self.lock:
                        if self._target == target and isinstance(session.state, dict) and session.state:
                            self._state = dict(session.state)
            except Exception:
                with self.lock:
                    if self._target == target:
                        self._state = None
                await self._sleep_or_wake(self.retry_delay)
            finally:
                try:
                    await session.close()
                except Exception:
                    pass

    def close(self):
        with self.lock:
            self.closed = True
            self._target = None
            self._state = None
            loop = self.loop
        if loop and not loop.is_closed():
            def _stop():
                if self._wake is not None:
                    self._wake.set()
                if self._task is not None:
                    self._task.cancel()
                loop.stop()
            try:
                loop.call_soon_threadsafe(_stop)
            except RuntimeError:
                pass

