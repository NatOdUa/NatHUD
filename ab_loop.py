"""Pure Python A-B loop state machine for NatHUD (zero Qt/OS dependencies)."""
from __future__ import annotations

import math


def _is_finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class ABLoopController:
    """Tracks an optional A-B repeat segment scoped strictly to one track/session."""

    def __init__(self, min_span: float = 0.5, cooldown_s: float = 0.85):
        self.state: str = 'off'  # 'off' | 'a_set' | 'active'
        self.point_a: float | None = None
        self.point_b: float | None = None
        self.track_key: object | None = None
        self.last_jump_at: float = 0.0
        self.min_span: float = float(min_span)
        self.cooldown_s: float = float(cooldown_s)

    def clear(self) -> bool:
        was_set = self.state != 'off'
        self.state = 'off'
        self.point_a = None
        self.point_b = None
        self.last_jump_at = 0.0
        return was_set

    def sync_track(self, track_key: object | None) -> bool:
        if track_key != self.track_key:
            self.track_key = track_key
            return self.clear()
        return False

    def step(self, pos: float, duration: float, track_key: object | None) -> tuple[str, float | None, float | None]:
        if not _is_finite(duration) or float(duration) < 2.0 or not _is_finite(pos) or float(pos) < 0.0:
            return ('unsupported', None, None)
        p = max(0.0, min(float(duration), float(pos)))
        self.sync_track(track_key)
        if self.state == 'off':
            self.point_a = p
            self.point_b = None
            self.state = 'a_set'
            return ('a_set', p, None)
        if self.state == 'a_set':
            a = self.point_a if self.point_a is not None else 0.0
            if abs(p - a) < self.min_span:
                return ('too_short', a, None)
            lo, hi = (a, p) if a < p else (p, a)
            self.point_a = lo
            self.point_b = hi
            self.state = 'active'
            self.last_jump_at = 0.0
            return ('active', lo, hi)
        self.clear()
        return ('cleared', None, None)

    def should_jump(self, pos: float, is_playing: bool, now_mono: float) -> float | None:
        if self.state != 'active' or not is_playing or self.point_a is None or self.point_b is None:
            return None
        if not _is_finite(pos) or float(pos) < self.point_b:
            return None
        if not _is_finite(now_mono) or (float(now_mono) - self.last_jump_at) < self.cooldown_s:
            return None
        self.last_jump_at = float(now_mono)
        return self.point_a

    def markers_for(self, duration: float) -> tuple[float | None, float | None]:
        if self.state == 'off' or not _is_finite(duration) or float(duration) <= 0.0:
            return (None, None)
        dur = float(duration)
        a_r = max(0.0, min(1.0, self.point_a / dur)) if self.point_a is not None else None
        b_r = max(0.0, min(1.0, self.point_b / dur)) if self.point_b is not None else None
        return (a_r, b_r)
