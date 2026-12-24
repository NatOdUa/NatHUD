"""Small platform-neutral state primitives for NatHUD."""
from dataclasses import dataclass
import math
import threading
import time

class BindingCache:
    """One typed representation, immutable evidence, no lock across I/O."""
    def __init__(self, clock=time.monotonic, ttl=1.0):
        self._clock, self._ttl = clock, ttl
        self._lock = threading.Lock()
        self._entry = None
        self._generation = 0
    def get(self, pipe, stamp, resolve):
        if not pipe or not stamp:
            return None
        with self._lock:
            entry = self._entry
            if entry and entry[:2] == (pipe, stamp) and self._clock() < entry[3]:
                return entry[2]
            self._generation += 1
            generation=self._generation
        value = resolve()
        with self._lock:
            if generation!=self._generation:
                # An older scan cannot overwrite a newer PID/pipe binding.
                entry=self._entry
                return entry[2] if entry and entry[:2]==(pipe,stamp) and self._clock()<entry[3] else None
            self._entry = (pipe, stamp, value, self._clock()+self._ttl)
        return value

@dataclass(frozen=True)
class PendingValue:
    scope: object
    goal: float
    deadline: float
    started: float

    @classmethod
    def create(cls, scope, goal, now, timeout=2.5):
        return cls(scope, goal, now+timeout, now)

    def display(self, scope, actual, now, observed_at=None, tolerance=1.0):
        """Retain preview until a fresh matching read or bounded expiry.
        Never treat preview as a backend receipt. Never cross a source/track.
        """
        if scope != self.scope or now >= self.deadline:
            return actual, None
        if (observed_at is not None and observed_at >= self.started and
            isinstance(actual, (int,float)) and not isinstance(actual,bool) and math.isfinite(actual)
            and abs(actual-self.goal) <= tolerance):
            return actual, None
        return self.goal, self


def slider_update(slider, maximum, value):
    """No writes during drag, no redundant Qt setters."""
    if slider is None or slider.isSliderDown():
        return
    if slider.minimum()!=0 or slider.maximum()!=maximum:
        slider.setRange(0,maximum)
    value=max(0,min(maximum,int(value)))
    if slider.value()!=value:
        slider.setValue(value)


def find_trigger_process(names):
    import psutil
    for proc in psutil.process_iter(['name']):
        name=proc.info.get('name')
        if name and name.casefold() in names:return (name,)
    return (None,)


def write_if_changed(widget, getter, setter, value):
    """Avoid expensive identical text/style writes in high-frequency view updates."""
    if getattr(widget,getter)()!=value:
        getattr(widget,setter)(value)
