"""Cooperative pauses at safe phase boundaries, never interrupts a parser mid-write."""
import asyncio
_waiters={}
def request(job):
    if job not in _waiters:_waiters[job]={'gate':asyncio.Event(),'phase':None}
def resume(job):
    x=_waiters.pop(job,None)
    if x:x['gate'].set()
def state(job):
    x=_waiters.get(job);return ('paused' if x['phase'] else 'pause_requested') if x else None
async def checkpoint(job,phase):
    x=_waiters.get(job)
    if x:
        x['phase']=phase
        await x['gate'].wait()

