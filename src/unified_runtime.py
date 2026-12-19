"""Single coach endpoint, persisted application sessions and cancellable per-turn SDK workers."""
import asyncio, json, re, time, uuid
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel, ConfigDict, Field
from . import db,learning_system as store,coach_auth
from .unified_process import worker
from .unified_sdk import MODEL,EFFORT
from .unified_tools import Rejected

router=APIRouter(prefix="/api/coach")
ACTIVE={}
WORKERS=asyncio.Semaphore(2)
RUNNING=("queued","running","cancel_requested")
# A denial of network permission can only narrow the UI scope, never enable a tool.
OFFLINE=re.compile(r"(?:禁止|不许|别|不要|不得|不需|不允许|不用|不准|不)(?:再|去|要)?(?:联[网網]|上网|访问互联网|进行网[络上]搜索|使用网络|外搜)|(?:仅|只)(?:限|能|可)?(?:使用|用|搜|查|看|从|选|做|安排|给)?(?:我的)?本地|离线模式|\b(?:offline|local[ -]only|no (?:web|internet|network))\b",re.I)

def uid():return uuid.uuid4().hex

def conversation(lid,cid):
    try:store.owned_conversation(lid,cid)
    except ValueError:raise HTTPException(404,"找不到你的会话")

def owned(lid,jid,kind="unified_chat"):
    r=db.one("SELECT * FROM coach_job WHERE id=? AND learner_id=? AND kind=?",(jid,lid,kind))
    if not r:raise HTTPException(404,"找不到该任务")
    return r

def events(jid,after=0,limit=480):
    return [{"seq":r["seq"],**json.loads(r["event"])} for r in db.query(
        "SELECT seq,event FROM coach_run_event WHERE run_id=? AND seq>? ORDER BY seq LIMIT ?",(jid,after,limit))]

def finish(lid,jid,status,answer="",error=None,metrics=None):
    now=time.time()
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT input,status FROM coach_job WHERE id=? AND learner_id=? AND kind='unified_chat'",(jid,lid)).fetchone()
        if not r or r["status"] not in RUNNING:return
        if r["status"]=="cancel_requested":status,answer,error="cancelled","","已停止本轮请求"
        cid=json.loads(r["input"])["conversation_id"]
        cards=[]
        for row in c.execute("SELECT event FROM coach_run_event WHERE run_id=? AND json_extract(event,'$.type')='card' ORDER BY seq",(jid,)):
            card=json.loads(row["event"])
            ref={"kind":card["kind_name"],"id":card["id"]}
            if ref not in cards:cards.append(ref)
        meta={"run":jid,"status":status,"cards":cards,"metrics":metrics or {}}
        c.execute("UPDATE coach_job SET status=?,error=?,result=?,updated_at=? WHERE id=?",
                  (status,error,store.encode(meta),now,jid))
        c.execute("INSERT INTO coach_message VALUES(?,?,?,?,?,?)",(uid(),cid,"assistant",answer or error or "本轮没有可用的回复。",store.encode(meta),now))
        c.execute("INSERT INTO coach_conversation_meta(id,updated_at) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at",(cid,now))

def recover():
    # Only lab records from a previous lab startup. Do not execute anything.
    lid=db.local_learner_id()
    db.execute("CREATE TABLE IF NOT EXISTS unified_privacy(learner TEXT PRIMARY KEY, enabled INTEGER NOT NULL)")
    for row in db.query("""SELECT id FROM coach_job WHERE kind='unified_chat' AND learner_id=?
                        AND status IN ('queued','running','cancel_requested')""",(lid,)):
        finish(lid,row["id"],"interrupted",error="上次运行被中断，已保存的资料仍在。请重新发送。")


async def drive(lid,jid):
    try:
        async with WORKERS:
            if owned(lid,jid)["status"]!="queued":return
            db.execute("UPDATE coach_job SET status='running',updated_at=? WHERE id=? AND status='queued'",(time.time(),jid))
            async with asyncio.timeout(1200):
                async with worker("agent",jid) as proc:
                    await proc.wait()
            row=owned(lid,jid)
            if row["status"]=="completed":coach_auth.verified()
            elif row["status"]=="auth_required":coach_auth.required()
            elif row["status"] in RUNNING:
                finish(lid,jid,"failed",error="教练进程提前退出，已有成果已保留。请重试。")
    except asyncio.CancelledError:
        finish(lid,jid,"cancelled",error="本轮已停止，已保存的内容仍可查看。")
        raise
    except TimeoutError:
        finish(lid,jid,"timeout",error="本轮超过 20 分钟，已停止。可在此会话继续。")
    except Exception as e:
        finish(lid,jid,"failed",error=f"未能启动独立工作进程（{type(e).__name__}），请检查运行环境。")
    finally:ACTIVE.pop(jid,None)


async def shutdown():
    tasks=list(ACTIVE.values())
    for task in tasks:task.cancel()
    if tasks:await asyncio.gather(*tasks,return_exceptions=True)
    ACTIVE.clear()

class Message(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,str_strip_whitespace=True)
    message:str=Field(min_length=1,max_length=6000)
    conversation_id:str|None=Field(default=None,pattern="^[0-9a-f]{32}$")
    request_id:str=Field(pattern="^[a-zA-Z0-9-]{12,70}$")
    online:bool=True
    fen:str|None=Field(default=None,max_length=110)
    review_id:int|None=Field(default=None,gt=0)
    review_ply:int|None=Field(default=None,ge=1,le=2000)

@router.get("/conversations")
def conversations(limit:int=100,offset:int=0):
    return store.conversations(db.local_learner_id(),min(100,max(1,limit)),max(0,offset))

@router.get("/conversations/{cid}")
def messages(cid:str,limit:int|None=None,offset:int=0):
    lid=db.local_learner_id()
    conversation(lid,cid)
    offset=max(0,offset)
    count=db.one("SELECT count(*) AS n FROM coach_message WHERE conversation_id=?",(cid,))["n"]
    page_size=-1 if limit is None else min(200,max(1,limit))
    entries=[dict(r) for r in db.query("SELECT * FROM coach_message WHERE conversation_id=? ORDER BY created_at,id LIMIT ? OFFSET ?",(cid,page_size,offset))]
    from .unified_resources import public_citations
    for row in entries:
        row["context"]=json.loads(row["context"])
        if row["role"]=="assistant":
            row["sources"]=public_citations(lid,cid,row["content"])
    job=db.one("""SELECT id FROM coach_job WHERE learner_id=? AND kind='unified_chat'
                  AND json_extract(input,'$.conversation_id')=? AND status IN ('queued','running','cancel_requested')""",(lid,cid))
    return {"messages":entries,"active":job["id"] if job else None,"total":count,"has_more":offset+len(entries)<count}

@router.post("/messages")
async def message(body:Message):
    if coach_auth.TASK is not None and not coach_auth.TASK.done():
        raise HTTPException(409,"请先完成或取消当前 CodeBuddy 授权，再发送消息。")
    lid=db.local_learner_id()
    cid=body.conversation_id or uid()
    if body.conversation_id:conversation(lid,cid)
    if body.fen:
        import chess
        try:valid=chess.Board(body.fen).is_valid()
        except ValueError:valid=False
        if not valid:raise HTTPException(422,"无效局面")
    facts=None
    if body.review_id is not None or body.review_ply is not None:
        if body.review_id is None or body.review_ply is None:
            raise HTTPException(422,"复盘上下文须包含对应半回合")
        from .unified_personal import selected_review
        facts=selected_review(lid,body.review_id,body.review_ply,body.fen)
    online=body.online and not bool(OFFLINE.search(re.sub(r"\s+","",body.message)) or OFFLINE.search(body.message))
    now=time.time()
    jid=uid()
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT id,input FROM coach_job WHERE learner_id=? AND kind='unified_chat' AND json_extract(input,'$.request_id')=?",(lid,body.request_id)).fetchone()
        if row:return {"run":row["id"],"conversation_id":json.loads(row["input"])["conversation_id"]}
        if not body.conversation_id:
            c.execute("INSERT INTO coach_conversation VALUES(?,?,?)",(cid,lid,now))
            c.execute("INSERT INTO coach_conversation_meta VALUES(?,?,?,?)",(cid,body.message[:40],"",now))
        elif c.execute("""SELECT 1 FROM coach_job WHERE learner_id=? AND kind='unified_chat' AND json_extract(input,'$.conversation_id')=?
                       AND status IN ('queued','running','cancel_requested')""",(lid,cid)).fetchone():
            raise HTTPException(409,"该会话仍在运行，请先停止或等待本轮结束。")
        mid=uid()
        info={"conversation_id":cid,"request_id":body.request_id,"message_id":mid,"online":online}
        c.execute("INSERT INTO coach_message VALUES(?,?,?,?,?,?)",(mid,cid,"user",body.message,store.encode({"run":jid,"online":online,"fen":body.fen,"review_facts":facts}),now))
        c.execute("INSERT INTO coach_job VALUES(?,?,'unified_chat','queued',?,'[]',NULL,NULL,?,?)",(jid,lid,store.encode(info),now,now))
        c.execute("INSERT INTO coach_conversation_meta(id,updated_at) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at",(cid,now))
    ACTIVE[jid]=asyncio.create_task(drive(lid,jid))
    return {"run":jid,"conversation_id":cid,"online":online}

@router.get("/runs/{jid}")
def progress(jid:str,after:int=0):
    row=owned(db.local_learner_id(),jid)
    return {"status":row["status"],"events":events(jid,max(0,after)),"error":row["error"],
            "result":json.loads(row["result"]) if row["result"] else None}

@router.post("/runs/{jid}/cancel")
async def cancel(jid:str):
    lid=db.local_learner_id()
    row=owned(lid,jid)
    if row["status"] in RUNNING:
        db.execute("UPDATE coach_job SET status='cancel_requested' WHERE id=? AND status IN ('queued','running')",(jid,))
        task=ACTIVE.pop(jid,None)
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
        finish(lid,jid,"cancelled",error="本轮已停止。")
    return {"status":owned(lid,jid)["status"]}

@router.post("/conversations")
def new_conversation():
    cid=uuid.uuid4().hex
    with db.db() as c:c.execute("INSERT INTO coach_conversation VALUES(?,?,?)",(cid,db.local_learner_id(),time.time()))
    return {"id":cid}


class RenameIn(BaseModel):
    title:str=Field(min_length=1,max_length=100)


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id:str,body:RenameIn):
    conversation(db.local_learner_id(),conversation_id)
    with db.db() as c:c.execute("INSERT INTO coach_conversation_meta(id,title,updated_at) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,updated_at=excluded.updated_at",(conversation_id,body.title.strip(),time.time()))
    return {"renamed":True}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id:str,confirmed:bool=False):
    conversation(db.local_learner_id(),conversation_id)
    if not confirmed:raise HTTPException(409,"请确认删除会话")
    lid=db.local_learner_id()
    rows=db.query("SELECT id,input,status FROM coach_job WHERE learner_id=?",(lid,))
    subscribed={r['job_id'] for r in db.query('SELECT job_id FROM learning_job_subscription WHERE conversation_id=?',(conversation_id,))}
    linked=[r for r in rows if json.loads(r['input']).get('conversation_id')==conversation_id or r['id'] in subscribed]
    if any(r['status'] in ('queued','running','cancel_requested') for r in linked):
        raise HTTPException(409,"会话有运行任务，请先取消")
    with db.db() as c:
        for row in linked:
            if row['id'] not in subscribed:
                c.execute('DELETE FROM coach_run_event WHERE run_id=?',(row['id'],))
                c.execute('DELETE FROM coach_job WHERE id=?',(row['id'],))
        c.execute('DELETE FROM learning_job_subscription WHERE conversation_id=?',(conversation_id,))
        c.execute('DELETE FROM coach_message WHERE conversation_id=?',(conversation_id,))
        c.execute('DELETE FROM coach_conversation_meta WHERE id=?',(conversation_id,))
        c.execute('DELETE FROM coach_conversation WHERE id=?',(conversation_id,))
    return {"deleted":True,"shared_profile_preserved":True}



class Privacy(BaseModel):
    enabled: bool

def memory_enabled(lid):
    row=db.one("SELECT enabled FROM unified_privacy WHERE learner=?",(lid,))
    return row is None or bool(row[0])

@router.get("/privacy")
def privacy():
    return {"enabled":memory_enabled(db.local_learner_id())}

@router.put("/privacy")
def set_privacy(body:Privacy):
    db.execute("INSERT OR REPLACE INTO unified_privacy VALUES(?,?)",(db.local_learner_id(),int(body.enabled)))
    return privacy()
