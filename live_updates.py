"""Bounded, cancellable live card updates. No Telegram or network dependencies."""
import asyncio
import time


async def live_loop(read_card, edit_card, *, interval=2.0, lifetime=900.0, initial=None,
                    clock=time.monotonic, sleep=asyncio.sleep):
    """Read (fingerprint, content) or None to stop; edit only changed content.

    edit_card returns True on successful delivery; False defers/retries on next tick.
    Caller's per-chat cooldown and retry-after handling cover manual edits too.
    The first read follows an interval; no catch-up after sleep or disconnect.
    """
    if interval < 1.5 or lifetime <= 0:
        raise ValueError('invalid live interval/lifetime')
    deadline = clock() + lifetime
    previous = initial
    while clock() < deadline:
        await sleep(min(interval, max(0., deadline-clock())))
        if clock() >= deadline:
            break
        data = read_card()
        if data is None:
            break
        fingerprint, content = data
        if fingerprint != previous and await edit_card(content):
            previous = fingerprint
