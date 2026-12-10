"""Run subtitle acquisition and parser concurrently once the shared media is ready."""
import asyncio,time,uuid
from .video_tool import acquire_video
from .parser_tool import parse_video

async def acquire_materials(url,record,progress):
    parser_task=None;ready=None
    async def parse(artifact):
        call=uuid.uuid4().hex;start=time.monotonic();name='parse_chess_video'
        record('tool_started',call_id=call,tool=name,arguments={'artifact_id':artifact},execution='parallel_branch')
        try:
            result=await parse_video(artifact,lambda kind,**data:record('tool_progress',call_id=call,tool=name,event_type=kind,**data))
            record('tool_completed',call_id=call,tool=name,result=result,duration_s=round(time.monotonic()-start,3))
            return {'status':'completed','result':result}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call,tool=name);raise
        except Exception as exc:
            record('tool_failed',call_id=call,tool=name,error=str(exc),duration_s=round(time.monotonic()-start,3))
            return {'status':'failed','error':str(exc)}
    def on_progress(kind,**data):
        nonlocal parser_task,ready
        if kind=='media_ready' and parser_task is None:
            ready=data
            parser_task=asyncio.create_task(parse(data['id']))
        progress(kind,**data)
    try:
        try:result=await acquire_video(url,on_progress)
        except asyncio.CancelledError:raise
        except Exception as exc:
            if ready is None:raise
            result={**ready,'cached':False,'transcript_error':str(exc)}
        if parser_task is None:
            parser_task=asyncio.create_task(parse(result['id']))
        result['chess']=await parser_task
        result['status']='partial' if result.get('transcript_error') or result['chess']['status']=='failed' else 'completed'
        return result
    finally:
        if parser_task and not parser_task.done():
            parser_task.cancel();await asyncio.gather(parser_task,return_exceptions=True)
