"""Bounded, aggregate-only latency samples; no track names, URLs or credentials."""
from collections import deque
import math
import threading


class TimingWindow:
    def __init__(self, capacity=2048):
        if capacity<1:raise ValueError('capacity')
        self.samples=deque(maxlen=capacity)
        self.lock=threading.Lock()

    def record(self, seconds):
        if not isinstance(seconds,(float,int)) or isinstance(seconds,bool):
            return
        try:
            if not math.isfinite(seconds) or not 0<=seconds<=86400:return
        except OverflowError:
            return
        with self.lock:self.samples.append(seconds*1000)

    def summary(self):
        with self.lock:values=sorted(self.samples)
        if not values:return 'n=0'
        def percentile(p):return values[max(0,math.ceil(p*len(values))-1)]
        return (f'n={len(values)} p50={percentile(.50):.1f}ms '
                f'p95={percentile(.95):.1f}ms p99={percentile(.99):.1f}ms max={values[-1]:.1f}ms')
