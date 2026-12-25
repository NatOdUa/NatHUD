"""Conservative correlated SMTC commands. No WinRT or GUI imports here.
All calls are made on the controller's existing asyncio/WinRT thread.
Never infer PAUSED from not-PLAYING, nor seek completion from extrapolation.
"""
import asyncio
import math
import time

ACTIONS = {'play':'try_play_async','pause':'try_pause_async','seek':'try_change_playback_position_async'}


def _seconds(value):
    try:
        n = value.total_seconds()
        return n if math.isfinite(n) else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def _identity(props):
    if props is None or not props.title:
        return None
    return (props.title, props.artist or '', props.album_title or '')


async def confirm_smtc(receipt, session, expected, action, args, valid, statuses,
                       *, settle=.65, clock=time.monotonic):
    """True SDK ACK AND fresh same-session state. A stale/ambiguous target fails closed.
    The caller's valid() must pin the selected object, app, and generation.
    A seek must have a changed timeline timestamp if the old position differed.
    """
    if action not in ACTIONS:
        return 'unsupported', None
    if not receipt.begin(valid):
        return 'rejected', None
    def alive(): return valid() and receipt.valid()
    async def bounded(fn, *a):
        if not alive(): raise asyncio.TimeoutError()
        return await asyncio.wait_for(fn(*a), timeout=max(.001, receipt.deadline-clock()))
    async def same_track():
        return alive() and _identity(await bounded(session.try_get_media_properties_async)) == expected and alive()
    async def operation():
        if not expected or not await same_track():return 'rejected',None
        info=session.get_playback_info()
        controls=getattr(info,'controls',None)
        cap={'play':'is_play_enabled','pause':'is_pause_enabled','seek':'is_playback_position_enabled'}[action]
        if getattr(controls,cap,None) is not True:return 'unsupported',None
        old_pos=old_stamp=None
        if action=='seek':
            goal=args.get('seconds')
            if type(goal) not in (int,float) or not math.isfinite(goal):return 'rejected',None
            timeline=session.get_timeline_properties()
            start=_seconds(getattr(timeline,'start_time',None));end=_seconds(getattr(timeline,'end_time',None))
            old_pos=_seconds(getattr(timeline,'position',None));old_stamp=getattr(timeline,'last_updated_time',None)
            if start is None or end is None or old_pos is None or not 0<=start<=goal<=end or end<=start:return 'rejected',None
            payload=(round(goal*10000000),)
        else:
            goal=statuses[action];payload=()
        if not await same_track():return 'rejected',None
        method=getattr(session,ACTIONS[action],None)
        if method is None:return 'unsupported',None
        if await bounded(method,*payload) is not True:return 'unconfirmed',None
        until=min(receipt.deadline,clock()+settle)
        while alive() and clock()<until:
            if not await same_track():return 'unconfirmed',None
            if action=='seek':
                tl=session.get_timeline_properties();actual=_seconds(getattr(tl,'position',None));stamp=getattr(tl,'last_updated_time',None)
                fresh=(abs(old_pos-goal)<=1.5 or (old_stamp is not None and stamp is not None and stamp>old_stamp))
                match=actual is not None and abs(actual-goal)<=1.5 and fresh
            else:
                info=session.get_playback_info();actual=getattr(info,'playback_status',None);match=actual==goal
            if match and await same_track() and clock()<until:
                return 'acknowledged',actual
            await asyncio.sleep(.035)
        return 'unconfirmed',None
    try:
        result=await operation()
    except asyncio.CancelledError:
        receipt.finish(valid,('unconfirmed',None));raise
    except Exception:
        result=('unconfirmed',None)
    return receipt.finish(valid,result)
