"""Confirmed video jobs reuse existing subprocess pipelines and the shared job queue."""
import asyncio
import json
import time
import uuid
from weakref import WeakKeyDictionary
from urllib.parse import urlsplit
from . import db, learning_system as store
VIDEO_SLOT=asyncio.Semaphore(1)
_START_LOCKS=WeakKeyDictionary()


def job(lid,jid):
    row=db.one("SELECT * FROM coach_job WHERE id=? AND learner_id=? AND kind='video_tutorial'",(jid,lid))
    if not row:raise ValueError('视频任务不存在')
    return {**dict(row),'input':json.loads(row['input']),'progress':json.loads(row['progress']),
            'result':json.loads(row['result']) if row['result'] else None}


async def start(lid,cid,rid,keep_video=False,review_subtitles=False):
    loop=asyncio.get_running_loop()
    lock=_START_LOCKS.setdefault(loop,asyncio.Lock())
    async with lock:
        return await _start(lid,cid,rid,keep_video,review_subtitles)


def cached_playback(completed):
    # Never refetch, delete or rewrite a legacy artifact while describing a cache hit.
    from .tutorial_routes import media_path
    resource=(completed.get('result') or {}).get('resource') or {}
    ref=resource.get('source_id')
    return bool(isinstance(ref,str) and media_path(ref)) if completed.get('status')=='completed' else None


async def _start(lid,cid,rid,keep_video=False,review_subtitles=False):
    from .coach_api import JOBS
    from .video_intake import canonical_url
    store.owned_conversation(lid,cid)
    resource=store.get_resource(lid,rid)
    url=canonical_url(resource.get('url') or resource.get('source_url') or '')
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
            return {**job(lid,row['id']),'reused':True,'local_playback':cached_playback(current)}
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
        current=job(lid,jid)
        return {**current,'reused':True,'local_playback':cached_playback(current)}
    jid=uuid.uuid4().hex;now=time.time()
    with db.db() as c:c.execute('INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)',
        (jid,lid,'video_tutorial','queued',store.encode({'url':url,'conversation_id':cid,'resource_id':rid,'keep_video':keep_video,'review_subtitles':review_subtitles}),'{}',None,None,now,now))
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
    from . import media_pause
    try:
        async with VIDEO_SLOT:
            await media_pause.checkpoint(jid,'进入探测前')
            await _execute(lid,jid)
    finally:media_pause.resume(jid)


async def probe_video(url, *, require_compatible=False, reference=""):
    from .video_probe_worker import run_probe, rejection
    from .video_diagnostics import report
    result = await run_probe(url, reference=reference)
    decision = result.get("decision", "uncertain")
    if decision != "compatible":
        exc = rejection(result)
        report(exc, worker="probe-video", reference=reference, exit_code=0)
        if require_compatible:
            raise exc
    return decision

def release_download(result,tutorial):
    """Only a newly downloaded, digest-verified cache copy after a durable tutorial."""
    import re,sqlite3
    from contextlib import closing
    from .video_intake import CACHE,digest
    from .tutorial_page import PAGES
    key=result.get('id','')
    media=result.get('media') or {}
    if (result.get('cached') is not False or not media.get('fresh_download')
            or result.get('status')!='completed' or not re.fullmatch('[a-f0-9]{24}',key)
            or tutorial.get('artifact_id')!=key or media.get('media_completeness',{}).get('status')!='duration_verified'):
        return False
    folder=CACHE/key
    if folder.resolve()!=CACHE.resolve()/key or not re.fullmatch(r'video\.(mp4|webm|mkv|flv)',media.get('file','')):
        return False
    video=folder/media['file']
    if not video.is_file() or video.is_symlink() or video.resolve().parent!=folder.resolve():return False
    page=PAGES/key
    if not all((page/name).is_file() for name in ('alignment.json','meta.json','tutorial-data.json')):return False
    if not (folder/'lock.sqlite').is_file():return False
    with closing(sqlite3.connect(folder/'lock.sqlite',timeout=1)) as conn:
        conn.execute('BEGIN EXCLUSIVE')
        saved=json.loads((folder/'media.json').read_text(encoding='utf8'))
        meta=json.loads((page/'meta.json').read_text(encoding='utf8'))
        if (saved!=media or meta.get('media_sha256')!=media.get('sha256') or
                not (folder/'transcript.json').is_file() or digest(video)!=media['sha256']):return False
        video.unlink()
        return True



def register_tutorial(lid,tutorial,source_url=None):
    import re
    source_id=tutorial["artifact_id"]
    if not re.fullmatch("[a-f0-9]{24}",source_id):
        raise ValueError("教程ID不合法")
    return store.resource(lid,"tutorial",tutorial.get("title") or "已生成的交互教程",
                          source_id=source_id,local_url="/tutorial/"+source_id,source_url=source_url,
                          warnings=tutorial.get("warnings",[]),quality=tutorial.get("quality_status"))


async def _execute(lid,jid):
    from .coach_api import job_update
    from .coach_agent import message,public_error
    data=job(lid,jid)['input'];cid=data['conversation_id']
    branches={}
    parse_hash=None
    def progress(kind,**values):
        # The event names are transport details. Present only real work which
        # has started/completed, without implying a fictitious percentage.
        nonlocal parse_hash
        import re
        text=values.get("text")
        parser=values.get("tool")=="parse_chess_video"
        if kind=="media_ready":
            value=(values.get("media") or {}).get("sha256")
            if isinstance(value,str) and re.fullmatch("[a-f0-9]{64}",value):parse_hash=value
            branches["媒体"]="已下载并通过时长校验"
        if parser and kind=="tool_started":
            branches["棋谱"]="正在识别棋盘"
        if parser and kind=="tool_completed":
            branches["棋谱"]="已重建棋谱"
        if parser and kind=="tool_failed":
            branches["棋谱"]="识谱失败"
        if text and "转写" in str(text):
            branches["字幕"]="正在转写完整音轨"
        label={"stage":"处理视频资料","status":"处理视频资料","media_ready":"媒体已校验",
               "tool_started":"正在识别棋盘","tool_progress":"正在识别棋盘、重建棋谱",
               "tool_completed":"棋谱已重建","tool_failed":"棋谱分支失败"}.get(kind,kind)
        job_update(jid,progress={"stage":label,"updated_at":time.time(),"parse_hash":parse_hash,
            "branches":dict(branches),"detail":{k:v for k,v in values.items() if k in ("text","done","total","id","status")}})
    try:
        job_update(jid,status='running');progress('兼容性检测')
        await probe_video(data['url'], require_compatible=True, reference=jid)
        from . import media_pause
        await media_pause.checkpoint(jid,'探测完成')
        progress('下载与字幕、识谱')
        from .material_tools import acquire_materials
        result=await acquire_materials(data['url'],lambda kind,**kw:progress(kind,**{k:v for k,v in kw.items() if k!='event_type'}),progress)
        if result.get('status')=='partial':raise ValueError('处理仅部分成功，产物保留在原流水线缓存，可显式重试。')
        summary=((result.get("chess") or {}).get("result") or {}).get("summary")
        if summary is not None and summary.get("nodes",0)<=summary.get("trees",0):
            raise ValueError("没有重建出可用的连续走法，未生成教程；请试试棋盘更清晰的视频。")
        branches["字幕"]="已保存完整字幕轨"
        correction=None
        if result.get('transcript',{}).get('source')=='faster-whisper':
            progress('校正棋类字幕术语')
            from .term_fix import fix_terms
            try:
                def report(fixes,batches):
                    progress('校正棋类字幕术语',text=f'已处理 {batches} 批，已接受 {fixes} 处候选修正')
                from . import paths
                # Desktop teacher always uses CodeBuddy SDK. A separate user
                # opt-in is required before sending subtitle text to the model.
                # The deterministic dictionary runs without credentials.
                correction=(await asyncio.to_thread(fix_terms,result['id'],bool(data.get('review_subtitles')),progress=report))['stats']
            except Exception:
                correction={'unavailable':True}
        from .tutorial_page import ensure_page
        await media_pause.checkpoint(jid,'字幕和识谱已完成')
        progress('生成交互教程')
        tutorial=await asyncio.to_thread(ensure_page,result['id'])
        with db.db() as c:c.execute('DELETE FROM learning_deleted_tutorial WHERE source_id=?',(result['id'],))
        from .coach_extensions import extensions
        if extensions.tutorials:await asyncio.to_thread(extensions.tutorials.rebuild)
        if correction and (correction.get('unavailable') or correction.get('llm_errors')):
            tutorial.setdefault('warnings',[]).append('字幕术语复核未全部完成，请核对原始字幕。')
        progress("保存交互教程")
        r=register_tutorial(lid,{"artifact_id":result['id'],**tutorial},data['url'])
        store.append_event(jid,{'type':'resource','resource':r})
        job_update(jid,status='completed',result={'resource':r,'tutorial':tutorial,'term_review':correction},progress={'stage':'完成'})
        for sub in db.query('SELECT conversation_id FROM learning_job_subscription WHERE job_id=?',(jid,)):
            message(sub['conversation_id'],'assistant','视频教程生成完成。请查看资源卡片；识谱质量与待复核说明以教程警告为准。',{'resources':[r],'task_id':jid})
        try:
            if not data.get('keep_video') and await asyncio.to_thread(release_download,result,tutorial):
                store.append_event(jid,{'type':'media_cache_released'})
        except Exception:
            progress('教程已生成，下载副本清理未确认')
    except asyncio.CancelledError:
        job_update(jid,status='cancelled');raise
    except Exception as exc:
        from .video_diagnostics import VideoFailure, safe_detail
        reason = safe_detail(str(exc), 420) or "视频教程任务未完成，请查看本地诊断。"
        if isinstance(exc, VideoFailure):
            error = exc.public_record()
        else:
            error = public_error(ValueError(reason))
        job_update(jid,status='failed',error=store.encode(error),progress={'stage':'失败','message':reason})
        for sub in db.query('SELECT conversation_id FROM learning_job_subscription WHERE job_id=?',(jid,)):
            message(sub['conversation_id'],'assistant','视频教程任务未完成：'+reason,{'task_id':jid})
