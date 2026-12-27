"""Bounded worker-owned command batches.

Only locally issued, adjacent intents may merge. Never merge receipts, opposite
relative directions, different sessions/generations or intervening actions.
Every accepted ID receives a terminal result; superseded writes are not ACKs.
"""
from collections import deque
from dataclasses import dataclass, replace
import math
import time


@dataclass
class Batch:
    command: object
    ready_at: float
    count: int = 1


class CommandQueue:
    def __init__(self, clock=time.monotonic, capacity=24, window=.055):
        self.clock, self.capacity, self.window = clock, capacity, window
        self.pending = deque()

    @staticmethod
    def scope(c):
        return (c.target_id, c.generation, c.session_id, c.action)

    @staticmethod
    def relative(c):
        if c.action not in ('adjust_volume', 'adjust_seek') or set(c.args) != {'delta'}:
            return None
        v = c.args['delta']
        limit = 100 if c.action == 'adjust_volume' else 864000
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not -limit <= v <= limit or not math.isfinite(v):
            return None
        return v

    def admit(self, cmd):
        """Return (accepted, retired_command, status). Only newest ID owns result."""
        now = self.clock()
        local = cmd.receipt is None
        adjustable = cmd.action in ('adjust_volume', 'adjust_seek')
        absolute = cmd.action in ('set_volume', 'seek', 'set_speed', 'set_repeat', 'set_like', 'set_dislike')
        # Locally initiated gestures have a shorter queue lifetime than the
        # general remote SDK deadline. Preserve stricter caller deadlines.
        if local and (adjustable or absolute):
            cmd = replace(cmd, deadline=min(cmd.deadline, cmd.created_at + 2.5))
        if now >= cmd.deadline:
            return False, None, 'timeout'
        if adjustable and self.relative(cmd) is None:
            return False, None, 'rejected'
        if self.pending and local:
            tail = self.pending[-1]
            prev = tail.command
            if prev.receipt is None and self.scope(prev) == self.scope(cmd) and prev.deadline > now:
                if absolute:
                    self.pending[-1] = Batch(cmd, tail.ready_at)
                    return True, prev, 'superseded'
                if adjustable:
                    old, new = self.relative(prev), self.relative(cmd)
                    if old is not None and new is not None and old * new > 0:
                        limit = 100 if cmd.action == 'adjust_volume' else 864000
                        value = max(-limit, min(limit, old + new))
                        merged = replace(cmd, args={'delta': value},
                                         created_at=prev.created_at,
                                         deadline=min(prev.deadline, cmd.deadline))
                        self.pending[-1] = Batch(merged, tail.ready_at, tail.count + 1)
                        return True, prev, 'coalesced'
        if len(self.pending) >= self.capacity:
            return False, None, 'rejected'
        self.pending.append(Batch(cmd, now + self.window if local and (adjustable or absolute) else now))
        return True, None, None

    def cancel_except(self, generation):
        cancelled = [b.command for b in self.pending if b.command.generation != generation]
        self.pending = deque(b for b in self.pending if b.command.generation == generation)
        return cancelled
