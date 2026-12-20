"""Verified materials, explicit adoption and immutable task receipts. No model calls."""
from __future__ import annotations
import hashlib,json,time,uuid
from datetime import date
from typing import Annotated,Literal
from urllib.parse import quote, urlsplit, urlunsplit
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from . import db,unified_resources as resources,unified_personal as personal
from .unified_tools import expose,Rejected
from .learning_system import encode

router=APIRouter(prefix="/api/coach")
def init():
    with db.db() as c:c.executescript("""
    CREATE TABLE IF NOT EXISTS unified_draft(id TEXT PRIMARY KEY,lid TEXT NOT NULL,base INTEGER NOT NULL,body TEXT NOT NULL,created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS unified_schedule(lid TEXT,rev INTEGER,draft TEXT,body TEXT,created REAL,PRIMARY KEY(lid,rev),UNIQUE(lid,draft));
    CREATE TABLE IF NOT EXISTS unified_replaced_draft(lid TEXT, id TEXT, successor TEXT NOT NULL, PRIMARY KEY(lid,id));
    CREATE TABLE IF NOT EXISTS unified_opened(lid TEXT,task TEXT,at REAL,PRIMARY KEY(lid,task));
    CREATE TABLE IF NOT EXISTS unified_completion(lid TEXT,task TEXT,at REAL,receipt TEXT,PRIMARY KEY(lid,task));
    """)

class Strict(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid",str_strip_whitespace=True)

class Task(Strict):
    kind:Literal["reading","video","puzzle"]
    material:str=Field(min_length=1,max_length=128,description="已核验的网页/视频 resource_id，或本地裸题号 puzzle_id")
    goal:str=Field(min_length=2,max_length=220)
    minutes:int=Field(ge=1,le=720)
    section_id:str|None=None
    part:int|None=Field(default=None,ge=1)
    start_s:int|None=Field(default=None,ge=0)
    end_s:int|None=Field(default=None,gt=0)
    chapter_id:str|None=None

class Day(Strict):
    date:str=Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    budget:int=Field(ge=0,le=720,description="本日分钟预算，休息日为 0")
    mode:Literal["exact","max","about"]
    tasks:list[Task]=Field(max_length=48)

def active(lid):
    r=db.one("SELECT rev,body,created FROM unified_schedule WHERE lid=? ORDER BY rev DESC LIMIT 1",(lid,))
    return (r[0],json.loads(r[1]),r[2]) if r else (0,{},0)

def done(lid):
    return {r[0]:r[1] for r in db.query("SELECT task,at FROM unified_completion WHERE lid=?",(lid,))}

def section_url(url, section):
    parts = urlsplit(url)
    # First-party anchors take priority. For articles without an id, use actual
    # verified text, not a generated anchor; Chromium can select the excerpt.
    anchor = section.get("anchor")
    visible = section.get("fragment_text") or section["text"]
    excerpt = " ".join(visible.split()[:12]).strip()
    if len(excerpt)>80:
        prefix=excerpt[:80]
        boundary=max(prefix.rfind(" "),prefix.rfind("。"),prefix.rfind("，"),prefix.rfind("；"))
        excerpt=prefix[:boundary] if boundary>=24 else prefix
    fragment = quote(anchor, safe="") if anchor else ":~:text=" + quote(excerpt, safe="").replace("-", "%2D")
    return urlunsplit(parts._replace(fragment=fragment))

def material(lid,t,live=False):
    if t.kind=="puzzle":
        if any(getattr(t,x) is not None for x in ('part','start_s','end_s','section_id','chapter_id')):raise Rejected("PUZZLE_FIELDS","练习题不接受视频或网页参数")
        p=personal.puzzle(lid,t.material)
        return {"label":"战术题 "+p["puzzle_id"],"key":"lichess:"+p["puzzle_id"],"url":"#/training?puzzle="+quote(t.material)}
    r=resources.resolve(lid,t.material)
    if not r.get("checked") or r["tier"] not in ("read","metadata"):raise Rejected("EVIDENCE","资源缺少已读正文或已核验真实分集")
    if live:r=resources.check(lid,r)
    if t.kind=="reading":
        if r["tier"]!="read" or any(getattr(t,x) is not None for x in ('part','start_s','end_s','chapter_id')):raise Rejected("SECTION","阅读需要已核验网页具体小节")
        s=next((s for s in r.get("sections",[]) if s["section_id"]==t.section_id and s["text"]),None)
        if not s:raise Rejected("SECTION","没有该正文小节，请重新核实 section_id",field="section_id")
        return {"label":r["title"]+" · "+s["heading"],"excerpt":s["text"][:180],"url":section_url(r["final_url"],s)}
    if t.section_id is not None or t.part is None:raise Rejected("EPISODE","视频任务必须指定真实分集")
    e=resources.part_info(r,t.part)
    if t.start_s is None and t.end_s is None:t.start_s,t.end_s=0,e["duration_s"]
    if t.start_s is None or t.end_s is None or not 0<=t.start_s<t.end_s<=e["duration_s"] or t.end_s-t.start_s>t.minutes*60:
        raise Rejected("VIDEO_TIME","视频片段超出实际时长或学习分钟",duration_s=e["duration_s"],minutes=t.minutes)
    url=resources.watch_url(r,t.part,t.start_s)
    evidence=any(s["start_s"]<t.end_s and s["end_s"]>t.start_s for s in e.get("segments",[]))
    if t.chapter_id:
        from .unified_media import local_entry
        ch=local_entry(lid,e["evidence_id"])
        if ch.get("chapter")!=t.chapter_id:raise Rejected("CHAPTER","本地课程与实际分集不一致")
        if ch.get("plan_ready") is not True:raise Rejected("CHAPTER_REVIEW","本地棋谱仍待复核，请按原视频安排；仍可打开棋谱核对",field="chapter_id")
    return {"label":r["title"]+" · P"+str(t.part)+" "+e["title"],"url":url,"original_url":url,
            "duration_s":e["duration_s"],"evidence_id":e["evidence_id"],
            "evidence":"已读取相交的字幕片段，未核实完整画面" if evidence else "按目录和时长安排，未核实片段内容"}

def compile_day(lid,day,prior,finished,live=False):
    date.fromisoformat(day.date)
    total=sum(t.minutes for t in day.tasks)
    # 'about' tolerance is explicit and shown in UI; never exceed a hard max.
    ok=(total==day.budget if day.mode=="exact" else total<=day.budget if day.mode=="max" else abs(total-day.budget)*10<=day.budget)
    if not ok or (day.budget and not day.tasks):raise Rejected("DAY_BUDGET","每日预算不匹配",date=day.date,budget=day.budget,mode=day.mode,actual=total)
    result=day.model_dump(); result["total"]=total; result["tasks"]=[]
    ids=set()
    for n,t in enumerate(day.tasks):
        try:ref=material(lid,t,live)
        except Rejected as exc:raise Rejected(exc.detail["code"],exc.detail["message"],date=day.date,index=n,field_details=exc.detail)
        raw=t.model_dump(exclude_none=True,exclude={"chapter_id"})
        ident=hashlib.sha256(encode([lid,day.date,sorted(raw.items())]).encode()).hexdigest()[:24]
        if ident in ids:raise Rejected("DUPLICATE_TASK","同日重复任务",date=day.date,index=n)
        ids.add(ident);result["tasks"].append({"id":ident,"input":raw,**ref})
    if any(t["id"] in finished and t["id"] not in ids for t in prior.get("tasks",[])):
        raise Rejected("COMPLETED_IMMUTABLE","已完成任务不能删除或修改",date=day.date)
    return result

@expose
def get_study_materials(ctx,limit:Annotated[int,Field(ge=1,le=50)]=15):
    """列出已查实正文或核验视频的材料和本地转课。网页用 section_id；视频可仅按已核实的目录、分集和时长安排，需说明未核实片段内容。另用 search_puzzles 检索题库。"""
    rows=db.query("""SELECT DISTINCT r.id FROM learning_resource r JOIN unified_origin o ON o.learner=r.learner_id AND o.rid=r.id WHERE o.learner=? AND json_extract(r.payload,'$.tier') IN ('read','metadata') ORDER BY json_extract(r.payload,'$.checked') DESC LIMIT ?""",(ctx.lid,limit))
    from .unified_media import chapters
    return {"materials":[resources.details(resources.resolve(ctx.lid,r[0]),3) for r in rows],"courses":chapters(ctx.lid)}

@expose
def get_study_plan(ctx):
    """读取已采用版本、当前每日安排与学员已完成的任务。没有计划时 revision 为零。"""
    return get_plan(ctx.lid)

def get_plan(lid):
    rev,days,created=active(lid)
    return {"revision":rev,"days":days,"completed":done(lid),"created":created}

@expose
def draft_study_plan(ctx,revision:Annotated[int,Field(ge=0)],days:Annotated[list[Day],Field(min_length=1,max_length=62)],
                    reason:Annotated[str,Field(min_length=2,max_length=1100)],previous_draft_id:str|None=None):
    """提交学习草稿。revision 来自 get_study_plan。仅传需新建/修改的日期，其他日期保留。每天 date、budget、mode、tasks；每项 kind、material、goal、minutes；网页再传 section_id；视频必填 part，整集可省略起止秒，片段必须传 start_s/end_s，不能虚构片段主题。kind 仅 reading、video、puzzle。修订尚未采用的草稿时传 previous_draft_id，只传变动日期，保留其余日期；先 get_plan_draft。用户自己点击采用。"""
    rev,old,_=active(ctx.lid)
    if rev!=revision:raise Rejected("REVISION_CONFLICT","请重读当前计划",actual=rev)
    if len({d.date for d in days})!=len(days):raise Rejected("DUPLICATE_DATE","日期重复")
    # No external requests in local-only turns. Adoption revalidates outside this turn.
    if not ctx.online and any(t.kind!="puzzle" for d in days for t in d.tasks):raise Rejected("OFFLINE","当前学员限制为本地资料，请选择实际本地练习，在线视频的采用需要联网核验")
    refreshed=set()
    def refresh(tasks):
        for t in tasks:
            if t.kind=="puzzle" or t.material in refreshed:continue
            if not ctx.online:raise Rejected("OFFLINE","本轮禁止联网核验资料")
            resources.check(ctx.lid,resources.resolve(ctx.lid,t.material))
            refreshed.add(t.material)
    for day in days:refresh(day.tasks)
    patch={d.date:compile_day(ctx.lid,d,old.get(d.date,{}),done(ctx.lid)) for d in days}
    if previous_draft_id:
        prior=get_plan_draft(ctx,previous_draft_id,0,1)
        if prior["revision"]!=rev:raise Rejected("REVISION_CONFLICT","草稿基准已过期")
        original=draft(ctx.lid,previous_draft_id)
        kept={}
        for k,v in original["days"].items():
            if k not in patch:
                typed=Day(date=k,budget=v["budget"],mode=v["mode"],tasks=[Task(**t["input"]) for t in v["tasks"]])
                refresh(typed.tasks)
                kept[k]=compile_day(ctx.lid,typed,old.get(k,{}),done(ctx.lid))
        patch={**kept,**patch}
    body={"days":patch,"reason":reason}
    ident=hashlib.sha256(encode([ctx.lid,rev,body,previous_draft_id]).encode()).hexdigest()[:32]
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT OR IGNORE INTO unified_draft VALUES(?,?,?,?,?)',(ident,ctx.lid,revision,encode(body),time.time()))
        if previous_draft_id and previous_draft_id!=ident:
            if c.execute('SELECT 1 FROM unified_replaced_draft WHERE lid=? AND id=?',(ctx.lid,previous_draft_id)).fetchone():raise Rejected('DRAFT_SUPERSEDED','已有更新的草稿，请重读对话')
            c.execute('INSERT INTO unified_replaced_draft VALUES(?,?,?)',(ctx.lid,previous_draft_id,ident))
    ctx.card("plan",ident)
    return {"id":ident,"revision":rev,"totals":{k:v["total"] for k,v in patch.items()},"status":"draft","needs_click":True}

def draft(lid,id):
    r=db.one("SELECT * FROM unified_draft WHERE id=? AND lid=?",(id,lid))
    if not r:raise HTTPException(404,"找不到该草稿")
    replaced=db.one('SELECT successor FROM unified_replaced_draft WHERE lid=? AND id=?',(lid,id))
    adopted=db.one('SELECT rev FROM unified_schedule WHERE lid=? AND draft=?',(lid,id))
    return {"id":id,"revision":r["base"],"adopted_revision":adopted[0] if adopted else None,
            "superseded_by":replaced[0] if replaced else None,**json.loads(r["body"])}

@expose
def get_plan_draft(ctx,draft_id:str,offset:Annotated[int,Field(ge=0,le=61)]=0,limit:Annotated[int,Field(ge=1,le=14)]=4):
    """读取本对话已给出的、尚未或已经采用的草稿。返回日期概要、资源引用和该页任务原始输入，便于只改用户指定日期。"""
    row=db.one("""SELECT 1 FROM coach_run_event e JOIN coach_job j ON j.id=e.run_id WHERE j.learner_id=?
        AND json_extract(j.input,'$.conversation_id')=? AND json_extract(e.event,'$.type')='card' AND json_extract(e.event,'$.kind_name')='plan'
        AND json_extract(e.event,'$.id')=? LIMIT 1""",(ctx.lid,ctx.cid,draft_id))
    if not row:raise Rejected("DRAFT_SCOPE","找不到本学员当前会话中该草稿")
    d=draft(ctx.lid,draft_id); ordered=sorted(d["days"])
    summary={k:{"total":d["days"][k]["total"],"parts":[t["input"].get("part") for t in d["days"][k]["tasks"] if t["input"]["kind"]=="video"]} for k in ordered}
    return {"id":draft_id,"revision":d["revision"],"summary":summary,"days":[{"date":k,"budget":d["days"][k]["budget"],"mode":d["days"][k]["mode"],"tasks":[t["input"] for t in d["days"][k]["tasks"]]} for k in ordered[offset:offset+limit]]}

@router.get("/plan")
def current(version:int|None=None):
    from .unified_media import local_entry, episode_id
    from .training import today
    lid=db.local_learner_id()
    plan=get_plan(lid)
    if version:
        row=db.one("SELECT body FROM unified_schedule WHERE lid=? AND rev=?",(lid,version))
        if not row:raise HTTPException(404,"历史版本不可用")
        plan.update(days=json.loads(row[0]),revision=version)
    plan["today"]=today()
    plan["versions"]=[r[0] for r in db.query("SELECT rev FROM unified_schedule WHERE lid=? ORDER BY rev DESC",(lid,))]
    plan["drafts"]=[r[0] for r in db.query("""SELECT id FROM unified_draft d WHERE d.lid=? AND base=?
        AND NOT EXISTS(SELECT 1 FROM unified_replaced_draft WHERE lid=d.lid AND id=d.id)
        AND NOT EXISTS(SELECT 1 FROM unified_schedule WHERE lid=d.lid AND draft=d.id) ORDER BY created DESC""",(lid,plan["revision"]))]
    opened={r[0] for r in db.query("SELECT task FROM unified_opened WHERE lid=?",(lid,))}
    for d in plan["days"].values():
        for t in d["tasks"]:
            t["opened"]=t["id"] in opened
            if t.get("evidence_id"):
                t.update(local_entry(lid,t["evidence_id"],t["input"]["start_s"]))
                job=db.one("SELECT id,status,stage FROM unified_episode WHERE lid=? AND id=?",
                           (lid,episode_id(lid,t)))
                if job:
                    t["conversion"]=dict(job)
    return plan

@router.post("/drafts/{id}/discard")
def discard(id:str):
    lid=db.local_learner_id();draft(lid,id)
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM unified_schedule WHERE lid=? AND draft=?",(lid,id)).fetchone():raise HTTPException(409,"已采用")
        c.execute("INSERT OR IGNORE INTO unified_replaced_draft VALUES(?,?,?)",(lid,id,"discarded"))
    return {"discarded":True}

@router.get("/drafts/{id}")
def show(id:str):return draft(db.local_learner_id(),id)

@router.post("/drafts/{id}/adopt")
def adopt(id:str):
    lid=db.local_learner_id();d=draft(lid,id)
    previous=db.one("SELECT rev FROM unified_schedule WHERE lid=? AND draft=?",(lid,id))
    if previous:return {"revision":previous[0],"reused":True}
    if d.get('superseded_by'):raise Rejected('DRAFT_SUPERSEDED','此草稿已被明确修订，请采用对话中的新草稿')
    rev,old,_=active(lid)
    if rev!=d["revision"]:raise Rejected("REVISION_CONFLICT","草稿已过期，请重新生成",actual=rev)
    rebuilt={}; refreshed=set()
    for k,v in d["days"].items():
        day=Day(date=k,budget=v["budget"],mode=v["mode"],tasks=[Task(**t["input"]) for t in v["tasks"]])
        for task in day.tasks:
            if task.kind!="puzzle" and task.material not in refreshed:
                resources.check(lid,resources.resolve(lid,task.material));refreshed.add(task.material)
        rebuilt[k]=compile_day(lid,day,old.get(k,{}),done(lid))
        for before,after in zip(v["tasks"],rebuilt[k]["tasks"]):
            if before.get("evidence_id")!=after.get("evidence_id") or before["label"]!=after["label"]:
                raise Rejected("SOURCE_CHANGED","来源身份或标题已变化，请重新确认",date=k,field="material")
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        existing=c.execute("SELECT rev FROM unified_schedule WHERE lid=? AND draft=?",(lid,id)).fetchone()
        if existing:return {"revision":existing[0],"reused":True}
        now=c.execute("SELECT COALESCE(MAX(rev),0) FROM unified_schedule WHERE lid=?",(lid,)).fetchone()[0]
        if c.execute('SELECT 1 FROM unified_replaced_draft WHERE lid=? AND id=?',(lid,id)).fetchone():raise Rejected('DRAFT_SUPERSEDED','此草稿已被修订')
        if now!=rev:raise Rejected("REVISION_CONFLICT","计划已变更")
        protected={r[0] for r in c.execute("SELECT task FROM unified_completion WHERE lid=?",(lid,))}
        for k,v in rebuilt.items():
            present={t["id"] for t in v["tasks"]}
            if any(t["id"] in protected and t["id"] not in present for t in old.get(k,{}).get("tasks",[])):raise Rejected("COMPLETED_IMMUTABLE","该日已有新完成记录，请重新生成")
        c.execute("INSERT INTO unified_schedule VALUES(?,?,?,?,?)",(lid,rev+1,id,encode({**old,**rebuilt}),time.time()))
    return {"revision":rev+1}

def locate(lid,tid):
    rev,days,created=active(lid)
    for d in days.values():
        for t in d["tasks"]:
            if t["id"]==tid:return t,created
    raise HTTPException(404,"不属于当前学员已采用的计划")

@router.post("/tasks/{tid}/open")
def open_task(tid:str,local:bool=False):
    lid=db.local_learner_id();t,_=locate(lid,tid)
    if local:
        if t["input"]["kind"]!="video":raise Rejected("CHAPTER","仅视频任务可打开本地棋谱")
        from .unified_media import local_entry
        ref=local_entry(lid,t.get("evidence_id",""),t["input"].get("start_s",0))
        if not ref:raise Rejected("CHAPTER","本地章节不可用，请使用原视频")
        ref["url"]=ref["local_url"]
    else:
        ref=material(lid,Task(**t["input"]),True)
        if t.get("evidence_id")!=ref.get("evidence_id"):raise Rejected("SOURCE_CHANGED","原站分集已变化，请复核")
    db.execute("INSERT OR IGNORE INTO unified_opened VALUES(?,?,?)",(lid,tid,time.time()))
    return ref

@router.post("/tasks/{tid}/complete")
def complete(tid:str,session_id:str=""):
    lid=db.local_learner_id()
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        t,_=locate(lid,tid)
        if tid in done(lid):return {"done":True,"reused":True}
        opened=c.execute("SELECT at FROM unified_opened WHERE lid=? AND task=?",(lid,tid)).fetchone()
        if not opened:raise Rejected("NOT_OPENED","请先打开这项材料")
        receipt="self_report"
        if t["input"]["kind"]=="puzzle":
            row=c.execute("""SELECT id FROM training_session s WHERE id=? AND learner_id=? AND puzzle_key=?
                       AND status='completed' AND started_at>=? AND EXISTS(SELECT 1 FROM training_answer a WHERE a.session_id=s.id AND a.kind='move')
                       AND NOT EXISTS(SELECT 1 FROM unified_completion lc WHERE lc.lid=s.learner_id AND lc.receipt=s.id)""",
                       (session_id,lid,t["key"],opened[0])).fetchone()
            if not row:raise Rejected("NO_ATTEMPT","请在对应练习中实际走子完成")
            receipt=row[0]
        c.execute("INSERT INTO unified_completion VALUES(?,?,?,?)",(lid,tid,time.time(),receipt))
    return {"done":True}
