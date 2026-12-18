"""Application-owned phase-five actions; model tools can only propose changes."""
import asyncio
import json
import time
import uuid
from fastapi import APIRouter,HTTPException,Query
from fastapi.responses import HTMLResponse
import html
from pydantic import BaseModel,Field
from . import db,paths,learning_system as store
from .coach_extensions import extensions

router=APIRouter(prefix='/api/learning-v5')


def call(fn,*args,**kw):
    try:return fn(db.local_learner_id(),*args,**kw)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.get('/capabilities')
def capabilities():return extensions.capabilities()


@router.get('/summary')
def summary():
    from . import personal
    lid=db.local_learner_id()
    return {**personal.agent_summary(lid),'preferences':store.preferences(lid),'categories':store.category_stats(lid),
            'resource_tasks':store.tasks(lid),'extensions':extensions.capabilities()}


@router.get('/openings')
def openings(color:str|None=Query(None,pattern='^(white|black)$'),opening:str|None=None,eco:str|None=None,since:str|None=None,until:str|None=None,time_control:str|None=None,limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0),group_by:str=Query('system',pattern='^(system|variation|eco)$'),opponent_rating_min:int|None=Query(None,ge=0,le=4000),opponent_rating_max:int|None=Query(None,ge=0,le=4000)):
    return call(store.opening_summary,color=color,opening=opening,eco=eco,since=since,until=until,time_control=time_control,limit=limit,offset=offset,group_by=group_by,opponent_rating_min=opponent_rating_min,opponent_rating_max=opponent_rating_max)


@router.get('/evidence')
def evidence(phase:str|None=Query(None,pattern='^(opening|middlegame|endgame)$'),game_id:str|None=None,limit:int=Query(10,ge=1,le=30),offset:int=Query(0,ge=0)):
    return call(store.evidence,phase=phase,game_id=game_id,limit=limit,offset=offset)


@router.post('/openings/backfill')
def backfill_openings(after:str='',limit:int=Query(100,ge=1,le=100),confirmed:bool=False):
    if not confirmed:raise HTTPException(409,'请确认补充历史开局信息；不会重新运行引擎')
    return call(store.backfill_openings,after,limit)


class PreferencesIn(BaseModel):
    level:str=Field(default='',max_length=100)
    ratings:str=Field(default='',max_length=300)
    goal:str=Field(default='',max_length=500)
    target_rating:str=Field(default='',max_length=100)
    weaknesses:str=Field(default='',max_length=300)
    minutes_per_day:int|None=Field(default=None,ge=1,le=480)
    methods:list[str]=Field(default_factory=list,max_length=8)
    white_openings:str=Field(default='',max_length=300)
    black_openings:str=Field(default='',max_length=300)
    time_control:str=Field(default='',max_length=100)
    explanation:str=Field(default='',max_length=100)
    notes:str=Field(default='',max_length=1000)
    revision:int=Field(default=0,ge=0)
    skipped:bool=False


@router.get('/preferences')
def preferences():return call(store.preferences)


@router.put('/preferences')
def save_preferences(body:PreferencesIn):
    answers=body.model_dump(exclude={'revision','skipped'})
    if any(len(x)>100 for x in body.methods):raise HTTPException(400,'偏好选项过长')
    result=call(store.save_preferences,answers,body.revision,'skipped' if body.skipped else 'completed')
    return {**result,'plan_action':'填写已保存为用户自述；学习计划须预览并确认后启用。'}


class ResourceTaskIn(BaseModel):
    resource_id:str=Field(max_length=64)
    goal:str=Field(min_length=1,max_length=500)
    reason:str=Field(min_length=1,max_length=1000)
    minutes:int=Field(default=15,ge=1,le=480)
    confirmed:bool=False


@router.get('/tasks')
def tasks():return call(store.tasks)


@router.post('/tasks')
def add_task(body:ResourceTaskIn):
    if not body.confirmed:raise HTTPException(409,'请确认学习任务后加入计划')
    return call(store.add_task,body.resource_id,body.goal,body.reason,body.minutes)


class TaskUpdate(BaseModel):
    status:str=Field(pattern='^(pending|completed|archived)$')
    feedback:str=Field(default='',max_length=1000)
    confirmed:bool=False


@router.put('/tasks/{task_id}')
def update_task(task_id:str,body:TaskUpdate):
    if not body.confirmed:raise HTTPException(409,'请确认任务状态')
    with db.db() as c:
        count=c.execute('UPDATE learning_task SET status=?,feedback=?,updated_at=? WHERE id=? AND learner_id=?',
            (body.status,body.feedback,time.time(),task_id,db.local_learner_id())).rowcount
    if not count:raise HTTPException(404,'任务不存在')
    return {'updated':True}


class ResourceState(BaseModel):
    event:str=Field(pattern='^(favorite|unfavorite|unseen|later|learning|learned|review|understood|unclear)$')


@router.post('/resources/{rid}/state')
def resource_state(rid:str,body:ResourceState):
    lid=db.local_learner_id()
    event=body.event
    kinds=("favorite","unfavorite") if event in ("favorite","unfavorite") else (
        "unseen","later","learning","learned","review","understood","unclear")
    placeholders=",".join("?" for _ in kinds)
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM learning_resource WHERE id=? AND learner_id=?",(rid,lid)).fetchone():
            raise HTTPException(404,"资源不存在或已失效")
        previous=c.execute(f"""SELECT event FROM learning_activity WHERE learner_id=? AND resource_id=?
                AND event IN ({placeholders}) ORDER BY created_at DESC,rowid DESC LIMIT 1""",
                (lid,rid,*kinds)).fetchone()
        changed=not previous or previous["event"]!=event
        if changed:
            c.execute('INSERT INTO learning_activity VALUES(?,?,?,?,?)',
                      (uuid.uuid4().hex,lid,rid,event,time.time()))
    return {"event":event,"changed":changed}


@router.get('/library')
def library(limit:int=100,offset:int=0):
    lid=db.local_learner_id()
    states={}
    for row in db.query("""SELECT a.resource_id,a.event FROM learning_activity a
            JOIN learning_resource r ON r.id=a.resource_id AND r.learner_id=a.learner_id
            WHERE a.learner_id=? ORDER BY a.created_at,a.rowid""",(lid,)):
        event=row['event']
        if event in ('favorite','unfavorite'):
            states.setdefault(row['resource_id'],{})['favorite']=event=='favorite'
        elif event in ('unseen','later','learning','learned','review','understood','unclear'):
            states.setdefault(row['resource_id'],{})['state']=event
    items=[]
    for row in db.query("""SELECT id,title,kind,created_at,CASE WHEN kind='course' AND json_valid(payload)
                AND coalesce(json_extract(payload,'$.work_route'),'')='' THEN 'collection' ELSE kind END AS display_kind
                FROM learning_resource WHERE learner_id=?
                           ORDER BY created_at DESC,id DESC""",(lid,)):
        if row["kind"] in ("research","course","tutorial") or states.get(row["id"],{}).get("favorite"):
            items.append(dict(row))
    offset=max(0,offset)
    limit=min(100,max(1,limit))
    value=store.page(items[offset:offset+limit],len(items),limit,offset)
    return {"states":states,**value}

class SaveResearch(BaseModel):
    message_id:str=Field(min_length=1,max_length=64)
    title:str|None=Field(default=None,max_length=200)
    course:bool=False
    confirmed:bool=False
    ordered_ids:list[str]=Field(default_factory=list)
    lesson_numbers:list[int]=Field(default_factory=list)


@router.post('/library')
def save_research(body:SaveResearch):
    lid=db.local_learner_id()
    title=body.title.strip() if body.title is not None else None
    if body.title is not None and not title:
        raise HTTPException(400,"请输入标题")
    row=db.one("""SELECT m.content,m.context FROM coach_message m JOIN coach_conversation c
        ON c.id=m.conversation_id WHERE c.learner_id=? AND m.id=? AND m.role='assistant'""",(lid,body.message_id))
    if not row:raise HTTPException(404,'找不到这份教练回答')
    context=json.loads(row['context']);items=[r for r in context.get('resources',[]) if r.get('tier')!='candidate']
    if body.course:
        if not body.confirmed:raise HTTPException(409,'请确认学习顺序')
        by_id={r['id']:r for r in items}
        if not body.ordered_ids or any(i not in by_id for i in body.ordered_ids):
            raise HTTPException(400,'请从本次研究选择课程资料')
        numbers=body.lesson_numbers or list(range(1,len(body.ordered_ids)+1))
        if len(numbers)!=len(body.ordered_ids) or any(n<1 or n>10000 for n in numbers):
            raise HTTPException(400,'每项资料需指定有效课次')
        order={}
        for n,rid in zip(numbers,body.ordered_ids):order.setdefault(rid,n)
        items=[dict(by_id[rid],lesson=order[rid]) for rid in sorted(order,key=order.get)]
        for r in items:call(store.get_resource,r['id'])
    kind='course' if body.course else 'research'
    item=store.resource(lid,kind,title or context.get('auto_title') or row['content'].splitlines()[0][:55],source_id=body.message_id,content=row['content'],materials=items,artifact_type='material_collection' if body.course else 'answer',persist=False)
    old=db.one('SELECT id FROM learning_resource WHERE id=? AND learner_id=?',(item['id'],lid))
    saved=store.get_resource(lid,item['id']) if old and body.title is None else store.save_resource(lid,item)
    return {'id':saved['id'],'count':len(items)}


class LibraryTitle(BaseModel):
    title:str=Field(min_length=1,max_length=160)


@router.patch('/library/{rid}')
def rename_library(rid:str,body:LibraryTitle):
    r=call(store.get_resource,rid)
    if r['kind'] not in ('research','course') or not body.title.strip():raise HTTPException(422,'仅可为已收藏的回答和课程设置非空标题')
    return store.save_resource(db.local_learner_id(),{**r,'title':body.title.strip()})


class VideoIn(BaseModel):
    resource_id:str=Field(max_length=64)
    conversation_id:str=Field(default='',max_length=64)
    confirmed:bool=False
    keep_video:bool=False
    review_subtitles:bool=False


@router.post('/resources/{rid}/conversion-preflight')
async def conversion_preflight(rid:str):
    from .coach_media import conversion_preflight as inspect
    r=call(store.get_resource,rid)
    from .coach_media import video_link
    media=video_link(r.get('url') or r.get('source_url') or '')
    url=media['url'] if media else ''
    return await asyncio.to_thread(inspect,url,check=True)


class LinkIn(BaseModel):
    url:str=Field(min_length=1,max_length=2500)


@router.post('/video-resources')
def video_resource(body:LinkIn):
    from .coach_media import video_link
    p=video_link(body.url)
    if not p:raise HTTPException(422,'请提供所支持的 B 站或 YouTube 单视频链接；短链可在原站展开。')
    return store.resource(db.local_learner_id(),'video',p['platform']+' · '+p['native_id'],p['url'],
        source='user_input',accessibility='not_verified',compatibility='unknown')


@router.post('/resources/{rid}/probe')
async def probe_resource(rid:str,confirmed:bool=False):
    if not paths.has_video_pipeline():
        raise HTTPException(501, "精简版不含抽帧检测。")
    if paths.is_desktop():
        from .media_runtime import ffmpeg, MissingComponent
        try: ffmpeg()
        except MissingComponent as exc: raise HTTPException(409,str(exc)) from exc
    if not confirmed:raise HTTPException(409,'请确认抽帧检测')
    from .learning_tasks import VIDEO_SLOT,probe_video
    from .video_intake import canonical_url
    from urllib.parse import urlsplit
    r=call(store.get_resource,rid)
    try:
        from .coach_media import video_link
        media=video_link(r.get('url') or r.get('source_url') or '')
        if not media:raise ValueError('需要可识别的单视频链接')
        url=canonical_url(media['url'])
        if urlsplit(url).hostname!='www.bilibili.com':raise ValueError('目前仅支持 B 站检测')
        async with VIDEO_SLOT:
            decision=await probe_video(url)
        return {'decision':decision}
    except ValueError as exc:
        raise HTTPException(504 if getattr(exc,"code",None)=="worker_timeout" else 400,str(exc)) from exc


@router.post('/video-jobs')
async def video(body:VideoIn):
    if not paths.has_video_pipeline():
        raise HTTPException(501, "精简版不包含新增视频教程；请使用完整版本。")
    if paths.is_desktop():
        from .media_runtime import ffmpeg, MissingComponent
        try: ffmpeg()
        except MissingComponent as exc: raise HTTPException(409,str(exc)) from exc
    if not body.confirmed:raise HTTPException(409,'需确认后才能下载并生成教程')
    from .learning_tasks import start
    from .coach_media import video_link
    r=call(store.get_resource,body.resource_id)
    link=video_link(r.get('url') or r.get('source_url') or '')
    if not link or not link['supported']:
        raise HTTPException(422,'当前只能转换 B 站 BV 分集；其他视频可在原站观看。')
    cid=body.conversation_id
    if not cid:
        from .coach_agent import new_conversation
        cid=new_conversation()['id']
    try:return await start(db.local_learner_id(),cid,body.resource_id,body.keep_video,body.review_subtitles)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.get('/resources/{rid}')
def resource(rid:str):return call(store.get_resource,rid)


@router.post('/resources/{rid}/board')
def resource_board(rid:str):
    from .analysis_board import source_session,SessionIn,create_session
    r=call(store.get_resource,rid)
    with db.db() as c:c.execute('INSERT INTO learning_activity VALUES(?,?,?,?,?)',(uuid.uuid4().hex,db.local_learner_id(),rid,'analysis_board_opened',time.time()))
    if r['kind']=='engine':return create_session(SessionIn(type='pgn',pgn=r['pgn'],return_context={'source_id':r['source_id'],'label':'引擎变化起点'}))
    if r['kind']=='opening':return create_session(SessionIn(type='pgn',pgn=r['pgn'],selected_ply=0 if r.get('merged') else 800,return_context={'source_id':r['source_id'],'label':'标准开局变例树' if r.get('merged') else '开局样例来源'}))
    if r['kind']=='game':return source_session('history',r['source_id'],r.get('ply',0))
    if r['kind']=='tutorial':
        position=next((p for p in r.get('positions',[]) if p.get('node_id') and p.get('tree_id')),None)
        session=source_session('video',r['source_id'],tree_id=position.get('tree_id') if position else None)
        if position and str(position['node_id']) in session['nodes']:session['selected_id']=str(position['node_id'])
        return session
    if r['kind']=='puzzle':
        if r.get('training_key','').startswith('personal:'):
            from .training import exercise
            p=call(exercise,r['training_key'])
            import chess
            b=chess.Board(p['fen'])
            if p.get('pre'):b.push_uci(p['pre'])
            return create_session(SessionIn(type='fen',fen=b.fen()))
        return create_session(SessionIn(type='puzzle',puzzle_id=r['source_id']))
    if r['kind']=='article':
        row=db.one('SELECT payload FROM kb_structured WHERE document_id=?',(r['source_id'],))
        data=json.loads(row['payload']) if row else {}
        context={'route':'/api/learning-v5/knowledge/'+r['source_id'],'source_id':r['source_id'],'label':'返回知识来源'}
        if data.get('pgn'):return create_session(SessionIn(type='pgn',pgn=data['pgn'],return_context=context))
        if data.get('fen'):return create_session(SessionIn(type='fen',fen=data['fen'],return_context=context))
    raise HTTPException(400,'该资源没有可验证的棋谱或局面')


@router.get('/resources/{rid}/exercise')
def resource_exercise(rid:str):
    from .training import exercise
    r=call(store.get_resource,rid)
    if r['kind']!='puzzle':raise HTTPException(400,'资源不是练习')
    return call(exercise,r['training_key'])


@router.post('/resources/{rid}/opened')
def resource_opened(rid:str):
    call(store.get_resource,rid)
    with db.db() as c:c.execute('INSERT INTO learning_activity VALUES(?,?,?,?,?)',(uuid.uuid4().hex,db.local_learner_id(),rid,'opened_not_completed',time.time()))
    return {'recorded':True,'completed':False}


@router.delete('/resources/{rid}')
def delete_resource(rid:str,confirmed:bool=False):
    if not confirmed:raise HTTPException(409,'请确认删除')
    lid=db.local_learner_id();r=call(store.get_resource,rid)
    archive_path=None
    if r['kind']=='tutorial':
        from .tutorial_page import PAGES
        import re
        source_id=r.get('source_id','')
        if not re.fullmatch('[a-f0-9]{24}',source_id):raise HTTPException(400,'教程ID不合法')
        source=(PAGES/source_id).resolve();archive_root=(PAGES.parent/'deleted-tutorials').resolve()
        if not source.is_relative_to(PAGES.resolve()) or not archive_root.is_relative_to(PAGES.parent.resolve()):raise HTTPException(400,'教程路径超出允许范围')
        if source.exists():
            archive_root.mkdir(parents=True,exist_ok=True)
            destination=archive_root/(source_id+'-'+uuid.uuid4().hex[:8])
            source.rename(destination);archive_path=str(destination)
    # Remove references atomically; source pipeline artifacts remain reusable.
    with db.db() as c:
        if r['kind']=='tutorial':c.execute('INSERT OR REPLACE INTO learning_deleted_tutorial VALUES(?,?,?)',(r['source_id'],time.time(),archive_path))
        c.execute("UPDATE learning_task SET status='archived',updated_at=? WHERE learner_id=? AND resource_id=?",(time.time(),lid,rid))
        c.execute('DELETE FROM learning_resource WHERE id=? AND learner_id=?',(rid,lid))
        if r['kind']=='tutorial':
            for linked in c.execute("SELECT id,payload FROM learning_resource WHERE learner_id=? AND kind='tutorial'",(lid,)).fetchall():
                if json.loads(linked['payload']).get('source_id')==r['source_id']:
                    c.execute("UPDATE learning_task SET status='archived',updated_at=? WHERE resource_id=?",(time.time(),linked['id']))
                    c.execute('DELETE FROM learning_resource WHERE id=?',(linked['id'],))
    if r['kind']=='tutorial' and extensions.tutorials:extensions.tutorials.remove(r['source_id'])
    return {'deleted':True,'artifacts_retained':True,'generated_page_archived':archive_path is not None}


def _tutorial_entry(tid):
    import re
    from .tutorial_page import PAGES
    lid=db.local_learner_id()
    if not re.fullmatch("[a-f0-9]{24}",tid) or db.one(
        "SELECT source_id FROM learning_deleted_tutorial WHERE source_id=?",(tid,)):
        raise HTTPException(404,"教程不存在或已删除")
    meta=PAGES/tid/"meta.json"
    if meta.is_symlink() or not meta.is_file() or not meta.resolve().is_relative_to(PAGES.resolve()):
        raise HTTPException(404,"找不到已保存的教程")
    data=json.loads(meta.read_text(encoding="utf-8"))
    r=store.resource(lid,"tutorial",data.get("title") or "交互教程",
                     source_id=tid,local_url="/tutorial/"+tid,persist=False)
    saved=db.one("SELECT id FROM learning_resource WHERE id=? AND learner_id=?",(r["id"],lid))
    row=db.one("""SELECT event FROM learning_activity WHERE learner_id=? AND resource_id=?
                   AND event IN ('favorite','unfavorite') ORDER BY created_at DESC,rowid DESC LIMIT 1""",(lid,r["id"]))
    return r,bool(saved and row and row["event"]=="favorite")


@router.get('/tutorials/{tid}/favorite')
def tutorial_favorite(tid:str):
    resource,favorite=_tutorial_entry(tid)
    return {"id":resource["id"],"favorite":favorite}


@router.post('/tutorials/{tid}/favorite')
def update_tutorial_favorite(tid:str,body:ResourceState):
    if body.event not in ("favorite","unfavorite"):
        raise HTTPException(400,"请选择收藏或取消收藏")
    resource,_=_tutorial_entry(tid)
    lid=db.local_learner_id()
    if not db.one("SELECT id FROM learning_resource WHERE id=? AND learner_id=?",(resource["id"],lid)):
        if body.event=="unfavorite":return {"id":resource["id"],"favorite":False}
        store.save_resource(lid,resource)
    resource_state(resource["id"],body)
    return {"id":resource["id"],"favorite":body.event=="favorite"}


@router.get('/video-candidates')
def video_candidates(query:str=Query("",max_length=120)):
    catalog=paths.resource_path("src","coach_video_catalog.json")
    try:data=json.loads(catalog.read_text(encoding="utf-8"))
    except (OSError,ValueError):raise HTTPException(503,"本地视频候选索引暂不可读") from None
    key=query.strip().casefold()
    from .video_intake import canonical_url
    items=[{"title":title,"url":canonical_url("https://www.bilibili.com/video/"+bv)}
           for bv,title in data["items"] if key in title.casefold()][:20]
    return {"items":items,"basis":"项目已登记的公开视频候选，不等于实时全站搜索；转化前仍须重新检查访问和兼容性。"}


@router.get('/knowledge')
def knowledge(query:str=Query('',max_length=500),limit:int=Query(5,ge=1,le=20),offset:int=Query(0,ge=0)):
    return store.kb_search(query,limit,offset,extensions.terms.expand_query(query) if extensions.terms else None)


@router.get('/tutorials')
def tutorials(query:str=Query('',max_length=500),limit:int=Query(10,ge=1,le=30),offset:int=Query(0,ge=0),fen:str|None=None):
    if extensions.tutorials is None:raise HTTPException(503,'教程索引不可用')
    return extensions.tutorials.search(query,limit=limit,offset=offset,fen=fen)


@router.post('/tutorials/reindex')
async def reindex_tutorials(confirmed:bool=False):
    if not confirmed:raise HTTPException(409,'请确认重建派生教程索引')
    if extensions.tutorials is None:raise HTTPException(503,'教程索引不可用')
    import asyncio
    return await asyncio.to_thread(extensions.tutorials.rebuild)


@router.get('/knowledge/{document_id}',response_class=HTMLResponse)
def knowledge_detail(document_id:str):
    row=db.one('SELECT * FROM kb_document WHERE id=?',(document_id,))
    if not row:raise HTTPException(404,'知识记录不存在')
    meta=json.loads(row['metadata']);quality={'community_opinion_not_verified':'社区问答观点，未经独立棋理验证','machine_generated_evidence_not_human_annotation':'机器生成的引擎证据，未经人工教学审校'}.get(meta.get('quality'),'来源状态以原始资料为准')
    source=html.escape(row['source'],quote=True)
    source_html='<a href="'+source+'" rel="noopener noreferrer">查看原始来源</a>' if row['source'].startswith(('https://','http://')) else source
    return '<!doctype html><meta charset="utf-8"><title>'+html.escape(row['title'])+'</title><main style="max-width:800px;margin:40px auto;line-height:1.9;padding:16px"><h1>'+html.escape(row['title'])+'</h1><p>'+source_html+'</p><p>署名：'+html.escape(str(meta.get('attribution') or '待补充'))+' · 许可：'+html.escape(str(meta.get('license') or '待审查'))+'</p><p>'+quality+'</p><pre style="white-space:pre-wrap">'+html.escape(row['body'])+'</pre><details><summary>来源与处理记录</summary><pre style="white-space:pre-wrap">'+html.escape(row['metadata'])+'</pre></details></main>'


@router.get('/diagnostics')
def diagnostics():
    tutorial_counts=None
    if extensions.tutorials and extensions.tutorials.path.exists():
        import sqlite3
        with sqlite3.connect(extensions.tutorials.path.resolve().as_uri()+'?mode=ro',uri=True) as c:
            tutorial_counts={name:c.execute('SELECT COUNT(*) FROM '+name).fetchone()[0] for name in ('tutorials','segments','nodes','segment_nodes','failures')}
    return {'extensions':extensions.capabilities(),'tutorial_index':tutorial_counts,'project_original_knowledge':'excluded_by_user','knowledge_documents':db.one('SELECT COUNT(*) n FROM kb_document')['n'],
            'imports':[dict(r) for r in db.query('SELECT * FROM kb_import ORDER BY updated_at DESC LIMIT 20')],
            'token_usage':'Only SDK-reported usage is recorded; no estimates are presented as actual usage.'}
