"""Bounded, serial SMTC local intents. No WinRT imports or GUI-thread I/O.
Resolve fresh unique sessions at execution, not stale COM wrappers. A failed
or ambiguous invocation is never retried or routed to another application.
"""
import asyncio
from collections import deque
from dataclasses import dataclass
import threading
import time


@dataclass(frozen=True)
class Intent:
    generation: int
    identity: tuple
    method: str
    args: tuple
    deadline: float


class LocalSmtcQueue:
    def __init__(self, resolve, feedback, *, capacity=16, clock=time.monotonic):
        self.resolve, self.feedback, self.capacity, self.clock = resolve, feedback, capacity, clock
        self.lock = threading.Lock()
        self.jobs = deque()
        self.generation = 0
        self.running = False

    def invalidate(self):
        with self.lock:
            self.generation += 1
            self.jobs.clear()

    def submit(self, loop, identity, method, args, ttl=3.):
        with self.lock:
            job = Intent(self.generation, identity, method, args, self.clock()+ttl)
            # Absolute seek and rate commands supersede adjacent pending writes only.
            if (method in ('try_change_playback_position_async', 'try_change_playback_rate_async', 'try_change_auto_repeat_mode_async')
                    and self.jobs and self.jobs[-1].identity == identity and self.jobs[-1].method == method):
                self.jobs[-1] = job
            elif len(self.jobs) >= self.capacity:
                return False
            else:
                self.jobs.append(job)
            if self.running:
                return True
            self.running = True
            coro = self._drain()
            try:
                asyncio.run_coroutine_threadsafe(coro, loop)
            except RuntimeError:
                coro.close()
                self.running = False
                self.jobs.clear()
                return False
            return True

    def valid(self, job):
        with self.lock:
            return job.generation == self.generation and self.clock() < job.deadline

    async def _drain(self):
        try:
            while True:
                with self.lock:
                    if not self.jobs:
                        self.running = False
                        return
                    job = self.jobs.popleft()
                if not self.valid(job):
                    continue
                status = 'rejected'
                try:
                    session = self.resolve(job.identity)
                    if session is not None:
                        props = await asyncio.wait_for(session.try_get_media_properties_async(), max(.001, min(.7,job.deadline-self.clock())))
                        actual = tuple(str(getattr(props, k, '') or '') for k in ('title','artist','album_title'))
                        # Recheck selected identity after await. The OS may replace
                        # the wrapper, but dispatch only to the previously resolved
                        # unique session with matching live metadata.
                        if actual == job.identity[1:] and self.valid(job) and self.resolve(job.identity) is not None:
                            fn = getattr(session,job.method,None)
                            flag={'try_change_auto_repeat_mode_async':'is_repeat_enabled',
                                  'try_change_playback_rate_async':'is_playback_rate_enabled'}.get(job.method)
                            if flag and getattr(getattr(session.get_playback_info(),'controls',None),flag,None) is not True:
                                fn=None
                            if fn is None:
                                status = 'unsupported'
                            elif self.valid(job) and self.resolve(job.identity) is not None:
                                status = 'unconfirmed'
                                result = await asyncio.wait_for(fn(*job.args),max(.001,min(1.2,job.deadline-self.clock())))
                                # 'sent' means accepted by OS, NOT proof of playback.
                                status = 'sent' if result is True else 'unconfirmed'
                except Exception:
                    status = 'unconfirmed'
                if self.valid(job):
                    self.feedback(job.identity,job.method,status)
        except BaseException:
            with self.lock:
                self.running=False
                self.jobs.clear()
            raise
