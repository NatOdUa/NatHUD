"""Verified readback for explicitly selected LAN devices. Never infer ACK from cache."""
import asyncio
import hashlib
import math
import time
from ..models import CommandResult, validate_command_args

ACTIONS = frozenset(('play','pause','seek','set_volume','set_mute'))

def identity(*parts):
    if any(x is None or x == '' for x in parts): return None
    return hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def matches(action,args,observed):
    if action in ('play','pause'): return observed == ('PLAYING' if action=='play' else 'PAUSED')
    if action=='set_mute':return type(observed) is bool and observed is args['is_muted']
    if action=='set_volume':return finite(observed) and 0<=observed<=100 and abs(observed-args['percent'])<=1
    if action=='seek':return finite(observed) and observed>=0 and abs(observed-args['seconds'])<=1.5
    return False

async def run_receipt(adapter,cmd,scope,read,write):
    receipt=cmd.receipt
    def result(status): return CommandResult(cmd.id,cmd.target_id,status)
    def valid():return scope() and not cmd.is_expired and receipt.valid()
    if cmd.action not in ACTIONS:return result('unsupported')
    if validate_command_args(cmd.action,cmd.args) or not cmd.session_id or cmd.target_id!=adapter.device.stable_id or cmd.generation!=adapter.generation:return result('rejected')
    if not receipt.begin(scope):return result('rejected')
    status='unconfirmed'; sent=False
    async def bounded(func,*args):
        if not valid():raise asyncio.TimeoutError()
        remaining=min(cmd.deadline,receipt.deadline)-time.monotonic()
        if remaining<=0:raise asyncio.TimeoutError()
        return await asyncio.wait_for(func(*args),min(remaining,2.0))
    try:
        before=await bounded(read,cmd.action)
        if not before or before[0]!=cmd.session_id or not valid():status='rejected';return result(status)
        # Missing value, no trustworthy current media or duration: no write.
        if before[1] is None or (cmd.action=='seek' and (not finite(before[2]) or not 0<=cmd.args['seconds']<=before[2])):
            status='unsupported';return result(status)
        sent=True
        if not await bounded(write,cmd.action,cmd.args,before,valid):return result(status)
        for _ in range(4):
            after=await bounded(read,cmd.action)
            if not after or after[0]!=cmd.session_id or not valid():return result(status)
            if matches(cmd.action,cmd.args,after[1]):
                status=receipt.finish(scope,('acknowledged',None))[0]
                return result(status)
            await asyncio.sleep(.08)
        return result(status)
    except Exception:
        status='unconfirmed' if sent else 'rejected';return result(status)
    finally:
        receipt.finish(scope,(status,None))
