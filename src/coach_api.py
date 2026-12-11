"""Versioned analysis, personal history and explicitly confirmed local jobs."""
from __future__ import annotations
import asyncio
import json
import time
import uuid
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from . import db, personal, analysis_contract
from .coach_compute import compute

router=APIRouter(prefix="/api/coach-v1")
JOBS={}


def require_confirm(confirmed):
    if not confirmed:
        raise HTTPException(409,"此操作需要用户明确确认")


def owned_review(review_id):
    result=db.saved_review(db.local_learner_id(),review_id)
    if not result:raise HTTPException(404,"复盘不存在")
    return result


def save_comparison(review_id,ply,request,result):
    lid=db.local_learner_id(); key=analysis_contract.identifier([lid,review_id,ply,request])
    with db.db() as c:
        c.execute("INSERT OR REPLACE INTO coach_analysis_record VALUES(?,?,?,?,?,?,?)",
                  (key,lid,review_id,ply,json.dumps(request),json.dumps(result,ensure_ascii=False),time.time()))
    personal.attach_comparison(lid,review_id,ply,key,result)
    return key


@router.get("/reviews/{review_id}/decisions/{ply}")
def decision(review_id:int,ply:int,cached_only:bool=False):
    saved=owned_review(review_id)
    if not 1<=ply<=len(saved["res"]["moves"]):raise HTTPException(400,"棋步超出范围")
    # Opening a review only reads saved Decode; explicit tool/button calls may compute.
    row=db.one("SELECT payload FROM coach_analysis_record WHERE learner_id=? AND review_id=? AND ply=? ORDER BY created_at DESC LIMIT 1",
        (db.local_learner_id(),review_id,ply))
    if row:
        raw=json.loads(row["payload"])
        standard=raw.get("standard",raw)
        move=saved["res"]["moves"][ply-1]
        current_pv=(move.get("best") or {}).get("pv_uci")
        cached_pv=next((line.get("uci") for line in standard.get("lines",[]) if line.get("role")=="recommended_best_response"),None)
        current_played=move.get("played_pv_uci") or [move["uci"],*(move.get("pv_after") or [])]
        cached_played=next((line.get("uci") for line in standard.get("lines",[]) if line.get("role")=="played_best_response"),None)
        compatible=not current_pv or (cached_pv==current_pv and cached_played==current_played)
        if compatible and standard.get("generation")=="stored_pv_no_search" and standard.get("lines"):
            return {**standard,"review_id":review_id,"ply":ply}
    stored=next((t.get("decode") for t in saved["res"].get("turning_points",[]) if t.get("ply")==ply and t.get("decode")),None)
    if stored:return {**stored,"review_id":review_id,"ply":ply}
    if cached_only:return {"status":"not_decoded","review_id":review_id,"ply":ply}
    try:
        from .decode_saved import decode_review
        return {**decode_review(review_id, ply),
                "mistake_evidence": [f for f in saved["res"].get("findings", []) if f.get("ply") == ply],
                "review_id": review_id, "ply": ply}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/reviews/{review_id}/decisions/{ply}/raw")
def raw_decision(review_id:int,ply:int):
    saved=owned_review(review_id)
    if not 1<=ply<=len(saved["res"]["moves"]):raise HTTPException(400,"棋步超出范围")
    rows=db.query("SELECT id,request,payload,created_at FROM coach_analysis_record WHERE learner_id=? AND review_id=? AND ply=? ORDER BY created_at DESC",(db.local_learner_id(),review_id,ply))
    return {"review_move":saved["res"]["moves"][ply-1],"analyses":[{**dict(r),"request":json.loads(r["request"]),"payload":json.loads(r["payload"])} for r in rows]}


@router.get("/profile")
def get_profile():return personal.profile(db.local_learner_id())


class HighlightIn(BaseModel):
    fen:str=Field(max_length=120)
    name:str=Field(max_length=200)


@router.post("/highlights")
def highlights(body:HighlightIn):
    try:return analysis_contract.highlights(body.fen,body.name)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


class ConfirmIn(BaseModel):
    confirmed:bool=False


class LearningEventIn(BaseModel):
    kind:str=Field(pattern="^(concept_view|lesson_read|video_view)$")
    source_key:str=Field(min_length=1,max_length=100)
    payload:dict=Field(default_factory=dict)


@router.post("/learning-events")
def learning_event(body:LearningEventIn):
    if len(json.dumps(body.payload,ensure_ascii=False))>4000:raise HTTPException(400,"学习事件过大")
    personal.event(db.local_learner_id(),body.kind,body.source_key,body.payload)
    return {"recorded":True}


@router.post("/history/sync")
def sync_history(body:ConfirmIn):
    require_confirm(body.confirmed)
    lid=db.local_learner_id();results=[]
    for row in db.query("SELECT r.id,d.pgn,d.analysis FROM review_log r JOIN review_detail d ON d.review_id=r.id WHERE r.learner_id=?",(lid,)):
        result=json.loads(row["analysis"])
        results.append(personal.import_games(lid,row["pgn"],result["player"],review_id=row["id"],analysis=result))
    from . import training
    training.reconcile(lid,'saved_reviews_synced')
    return {"reviews":len(results),"imported":sum(r["imported"] for r in results),"duplicates":sum(r["duplicates"] for r in results),"errors":[e for r in results for e in r["errors"]]}


class MemoryIn(BaseModel):
    kind:str
    text:str=Field(min_length=1,max_length=4000)
    confirmed:bool=False


@router.get("/memories")
def get_memories(query:str=""):return {"items":personal.memories(db.local_learner_id(),query)}


@router.post("/memories")
def add_memory(body:MemoryIn):
    require_confirm(body.confirmed)
    try:return personal.save_memory(db.local_learner_id(),body.kind,body.text)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.put("/memories/{memory_id}")
def edit_memory(memory_id:str,body:MemoryIn):
    require_confirm(body.confirmed)
    try:return personal.save_memory(db.local_learner_id(),body.kind,body.text,memory_id)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.delete("/memories/{memory_id}")
def delete_memory(memory_id:str,confirmed:bool=False):
    require_confirm(confirmed)
    try:return personal.delete_memory(db.local_learner_id(),memory_id)
    except ValueError as exc:raise HTTPException(404,str(exc)) from exc


class ImportIn(BaseModel):
    pgn:str=Field(min_length=1,max_length=2_000_000)
    player:str="white"
    confirmed:bool=False


@router.post("/history/preview")
def preview(body:ImportIn):
    try:
        games,errors=personal.parse_batch(body.pgn,body.player)
        existing={r["fingerprint"] for r in db.query("SELECT fingerprint FROM personal_game WHERE learner_id=?",(db.local_learner_id(),))}
        unique={g["fingerprint"] for g in games}
        return {"parsed":len(games),"new":len(unique-existing),"duplicates":len(games)-len(unique-existing),"errors":errors,"analysis_started":False}
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.post("/history/import")
def import_history(body:ImportIn):
    require_confirm(body.confirmed)
    try:return personal.import_games(db.local_learner_id(),body.pgn,body.player)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


class SearchIn(BaseModel):
    fen:str|None=Field(default=None,max_length=120)
    query:str=Field(default="",max_length=500)
    phase:str|None=None
    opening:str|None=None
    mistake:str|None=None
    limit:int=Field(default=5,ge=1,le=20)


@router.post("/history/search")
def search(body:SearchIn):
    try:return personal.search_positions(db.local_learner_id(),**body.model_dump())
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


class AnalyseIn(BaseModel):
    game_ids:list[str]=Field(min_length=1,max_length=20)
    depth:int=Field(default=20,ge=1,le=40)
    confirmed:bool=False
    force:bool=False


def job_update(job_id,**changes):
    allowed={"status","progress","result","error"}
    if not changes.keys()<=allowed:raise ValueError("不支持的任务字段")
    values={k:json.dumps(v,ensure_ascii=False) if k in ("progress","result") else v for k,v in changes.items()}
    with db.db() as c:
        c.execute("UPDATE coach_job SET "+",".join(k+"=?" for k in values)+",updated_at=? WHERE id=?",(*values.values(),time.time(),job_id))


async def analyse_games(job_id,lid,body):
    try:
        job_update(job_id,status="running")
        completed=[];skipped=[]
        for index,game_id in enumerate(dict.fromkeys(body.game_ids)):
            row=db.one("SELECT * FROM personal_game WHERE id=? AND learner_id=?",(game_id,lid))
            if not row:raise ValueError("棋局不存在或不属于当前用户")
            if row["analysis"] and not body.force:
                skipped.append(game_id);continue
            job_update(job_id,progress={"done":index,"total":len(body.game_ids),"game_id":game_id})
            result=await compute({"operation":"game","pgn":row["pgn"],"player":row["player"],"learner_id":lid,"depth":body.depth},timeout=1800)
            if not result.get("engine",{}).get("used") or any(m.get("cp_before") is None for m in result.get("moves",[])):
                raise RuntimeError("引擎分析不完整，未覆盖已有分析；可重试")
            personal.store_analysis(lid,game_id,result,body.depth);completed.append(game_id)
        job_update(job_id,status="completed",result={"analysed":completed,"skipped":skipped},progress={"done":len(body.game_ids),"total":len(body.game_ids)})
    except asyncio.CancelledError:
        job_update(job_id,status="cancelled");raise
    except Exception as exc:
        job_update(job_id,status="failed",error=f"{type(exc).__name__}: {exc}")
    finally:JOBS.pop(job_id,None)


@router.post("/history/analyse")
async def start_analysis(body:AnalyseIn):
    require_confirm(body.confirmed)
    lid=db.local_learner_id()
    if JOBS:raise HTTPException(409,"已有历史分析任务，请等待或取消")
    if any(not db.one("SELECT id FROM personal_game WHERE id=? AND learner_id=?",(g,lid)) for g in body.game_ids):raise HTTPException(404,"棋局不存在")
    job_id=uuid.uuid4().hex;now=time.time()
    with db.db() as c:c.execute("INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)",(job_id,lid,"history_analysis","queued",body.model_dump_json(),"{}",None,None,now,now))
    JOBS[job_id]=asyncio.create_task(analyse_games(job_id,lid,body))
    return {"id":job_id,"status":"queued"}


@router.get("/jobs")
def jobs():
    return {"items":[{**dict(r),"progress":json.loads(r["progress"]),"result":json.loads(r["result"]) if r["result"] else None} for r in db.query("SELECT * FROM coach_job WHERE learner_id=? ORDER BY created_at DESC LIMIT 30",(db.local_learner_id(),))]}


@router.post("/jobs/{job_id}/cancel")
async def cancel(job_id:str):
    if not db.one("SELECT id FROM coach_job WHERE id=? AND learner_id=?",(job_id,db.local_learner_id())):raise HTTPException(404,"任务不存在")
    task=JOBS.get(job_id)
    if task:
        job_update(job_id,status="cancel_requested");task.cancel();await asyncio.gather(task,return_exceptions=True)
        JOBS.pop(job_id,None)
        if db.one("SELECT status FROM coach_job WHERE id=?",(job_id,))["status"] in ("queued","cancel_requested"):
            job_update(job_id,status="cancelled")
    return {"status":db.one("SELECT status FROM coach_job WHERE id=?",(job_id,))["status"]}
