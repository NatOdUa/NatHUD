"""Bounded, source-pinned navigation lane; results never gate new input."""
from collections import deque
import threading
import time
from recovery_logging import safe_failure


class NavigationLane:
    def __init__(self, capacity=4, ttl=3., clock=time.monotonic):
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        self.cv = threading.Condition()
        self.jobs, self.results = deque(), deque(maxlen=capacity*2)
        self.thread, self.closed, self.sequence = None, False, 0

    def submit(self, epoch, target, action, execute):
        with self.cv:
            if self.closed or len(self.jobs)>=self.capacity:return False
            self.jobs.append((self.sequence,epoch,target,action,execute,self.clock()+self.ttl))
            if self.thread is None:
                self.thread=threading.Thread(target=self._run,daemon=True,name='NatHUD navigation')
                self.thread.start()
            self.cv.notify()
            return True

    def invalidate(self):
        with self.cv:
            self.sequence+=1
            self.jobs.clear();self.results.clear();self.cv.notify_all()

    def close(self):
        with self.cv:
            self.closed=True
            self.invalidate()

    def take(self):
        with self.cv:
            out=list(self.results);self.results.clear();return out

    def _run(self):
        continuation=None
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.jobs)
                if self.closed:return
                seq,epoch,target,action,execute,deadline=self.jobs.popleft()
            route=(seq,epoch,target[0],target[1],target[3])
            anchor=target[2]
            def valid():
                with self.cv:return not self.closed and self.sequence==seq and self.clock()<deadline
            expected=anchor
            # Only continue a confirmed navigation on the same pipe incarnation.
            # A backend rechecks the expected path before any write.
            if continuation and continuation[0]==route and continuation[3]>self.clock():
                if anchor in (continuation[1],continuation[2]):
                    expected=continuation[2]
            try:
                outcome=execute(valid,(target[0],target[1],expected,target[3]),action) if valid() else ('timeout',None)
            except Exception as exc:
                safe_failure('Navigation lane',exc);outcome=('unconfirmed',None)
            status,value=outcome
            dest=value.get('path') if isinstance(value,dict) else None
            with self.cv:
                if not self.closed and self.sequence==seq:
                    if status in ('acknowledged','restarted') and isinstance(dest,str) and dest:
                        continuation=route,anchor,dest,self.clock()+self.ttl
                    else:
                        continuation=None
                        # Do not execute dependent clicks after an ambiguous operation.
                        remaining=deque()
                        for job in self.jobs:
                            if (job[1],job[2][0],job[2][1],job[2][3])==route[1:]:
                                self.results.append((job[1],('cancelled',None)))
                            else:remaining.append(job)
                        self.jobs=remaining
                    self.results.append((epoch,outcome))
