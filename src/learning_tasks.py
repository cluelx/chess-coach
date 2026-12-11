"""Confirmed video jobs reuse existing subprocess pipelines and the shared job queue."""
import asyncio
import json
import time
import uuid
from urllib.parse import urlsplit
from . import db, learning_system as store
VIDEO_SLOT=asyncio.Semaphore(1)


def job(lid,jid):
    row=db.one("SELECT * FROM coach_job WHERE id=? AND learner_id=? AND kind='video_tutorial'",(jid,lid))
    if not row:raise ValueError('视频任务不存在')
    return {**dict(row),'input':json.loads(row['input']),'progress':json.loads(row['progress']),
            'result':json.loads(row['result']) if row['result'] else None}


async def start(lid,cid,rid):
    from .coach_api import JOBS
    from .video_intake import canonical_url
    store.owned_conversation(lid,cid)
    resource=store.get_resource(lid,rid)
    url=canonical_url(resource.get('url') or '')
    if urlsplit(url).hostname!='www.bilibili.com':raise ValueError('本阶段仅接入已有 B站教程生成；其他平台可直接观看。')
    for row in db.query("SELECT id,input,status FROM coach_job WHERE learner_id=? AND kind='video_tutorial' ORDER BY created_at DESC",(lid,)):
        data=json.loads(row['input'])
        if data.get('url')==url and row['status'] in ('queued','running','completed'):
            current=job(lid,row['id'])
            if current['status']=='completed':
                try:store.get_resource(lid,current['result']['resource']['id'])
                except (ValueError,KeyError,TypeError):continue
            with db.db() as c:
                added=c.execute('INSERT OR IGNORE INTO learning_job_subscription VALUES(?,?)',(row['id'],cid)).rowcount
            if added and current['status']=='completed':
                from .coach_agent import message
                message(cid,'assistant','已复用现有视频教程。',{'resources':[current['result']['resource']],'task_id':row['id']})
            return {**job(lid,row['id']),'reused':True}
    from .coach_extensions import extensions
    existing=await asyncio.to_thread(extensions.tutorials.find_by_url,url) if extensions.tutorials else None
    if existing:
        from .coach_agent import message
        jid=uuid.uuid4().hex;now=time.time()
        r=store.resource(lid,'tutorial',existing.get('title') or '已有交互教程',source_id=existing['tutorial_id'],
            local_url=existing['local_url'],source_url=url,warnings=existing.get('warnings') or [],quality=existing.get('quality_status'))
        result={'resource':r,'cache':'existing_generated_tutorial'}
        with db.db() as c:
            c.execute('INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)',(jid,lid,'video_tutorial','completed',store.encode({'url':url,'conversation_id':cid,'resource_id':rid}),store.encode({'stage':'复用已生成教程'}),store.encode(result),None,now,now))
            c.execute('INSERT INTO learning_job_subscription VALUES(?,?)',(jid,cid))
        message(cid,'assistant','已复用已有交互教程，没有重新下载或识谱。',{'resources':[r],'task_id':jid})
        return {**job(lid,jid),'reused':True}
    jid=uuid.uuid4().hex;now=time.time()
    with db.db() as c:c.execute('INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)',
        (jid,lid,'video_tutorial','queued',store.encode({'url':url,'conversation_id':cid,'resource_id':rid}),'{}',None,None,now,now))
    with db.db() as c:c.execute('INSERT INTO learning_job_subscription VALUES(?,?)',(jid,cid))
    task=asyncio.create_task(execute(lid,jid));JOBS[jid]=task
    def finished(t):
        JOBS.pop(jid,None)
        if t.cancelled():
            from .coach_api import job_update
            current=job(lid,jid)
            if current['status'] in ('queued','running','cancel_requested'):job_update(jid,status='cancelled')
    task.add_done_callback(finished)
    return job(lid,jid)


async def execute(lid,jid):
    async with VIDEO_SLOT:
        await _execute(lid,jid)


async def _execute(lid,jid):
    from .coach_api import job_update
    from .coach_agent import message,public_error
    data=job(lid,jid)['input'];cid=data['conversation_id']
    def progress(kind,**values):
        # Full transcripts/graphs stay in pipeline artifacts; progress stays compact.
        job_update(jid,progress={'stage':kind,'updated_at':time.time(),
            'detail':{k:v for k,v in values.items() if k in ('text','done','total','id','status')}})
    try:
        job_update(jid,status='running');progress('兼容性检测')
        # Reuse the same detector used by the original video tools, in a cancellable process.
        import sys,os
        from pathlib import Path
        process=await asyncio.create_subprocess_exec(sys.executable,'-X','utf8','-m','src.probe_chess_video',data['url'],
            cwd=str(Path(__file__).resolve().parents[1]),env={**os.environ,'PYTHONIOENCODING':'utf-8'},
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        try:
            async with asyncio.timeout(180):raw,_=await process.communicate()
            probe=json.loads(raw.decode('utf-8'))
            if process.returncode or probe.get('decision')!='compatible':
                raise ValueError('识谱兼容性未通过；可以观看原视频，未启动下载和完整识谱。')
        finally:
            if process.returncode is None:process.kill();await process.wait()
        progress('下载与字幕、识谱')
        from .material_tools import acquire_materials
        result=await acquire_materials(data['url'],lambda kind,**kw:progress(kind,**{k:v for k,v in kw.items() if k!='event_type'}),progress)
        if result.get('status')=='partial':raise ValueError('处理仅部分成功，产物保留在原流水线缓存，可显式重试。')
        from .tutorial_page import ensure_page
        progress('生成交互教程')
        tutorial=await asyncio.to_thread(ensure_page,result['id'])
        with db.db() as c:c.execute('DELETE FROM learning_deleted_tutorial WHERE source_id=?',(result['id'],))
        from .coach_extensions import extensions
        if extensions.tutorials:await asyncio.to_thread(extensions.tutorials.rebuild)
        r=store.resource(lid,'tutorial','已生成的交互教程',source_id=result['id'],local_url='/tutorial/'+result['id'],
                         warnings=tutorial.get('warnings',[]),source_url=data['url'])
        store.append_event(jid,{'type':'resource','resource':r})
        job_update(jid,status='completed',result={'resource':r,'tutorial':tutorial},progress={'stage':'完成'})
        for sub in db.query('SELECT conversation_id FROM learning_job_subscription WHERE job_id=?',(jid,)):
            message(sub['conversation_id'],'assistant','视频教程生成完成。请查看资源卡片；识谱质量与待复核说明以教程警告为准。',{'resources':[r],'task_id':jid})
    except asyncio.CancelledError:
        job_update(jid,status='cancelled');raise
    except Exception as exc:
        error=public_error(exc)
        job_update(jid,status='failed',error=store.encode(error),progress={'stage':'失败','message':str(exc)[:500]})
        for sub in db.query('SELECT conversation_id FROM learning_job_subscription WHERE job_id=?',(jid,)):
            message(sub['conversation_id'],'assistant','视频教程任务未完成：'+str(exc)[:500],{'task_id':jid})
