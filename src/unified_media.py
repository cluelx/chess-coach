"""Multi-episode confirmation and queue. Extraction/alignment stay in the original pipeline."""
from __future__ import annotations
import asyncio,hashlib,io,json,os,re,shutil,time,uuid
from typing import Annotated
import chess,chess.pgn
from fastapi import APIRouter,HTTPException
from fastapi.responses import Response
from pydantic import BaseModel,Field
from . import unified_env, media_lease, paths
from . import db,unified_resources as r
from .unified_tools import expose,Rejected
from .unified_process import worker
from .learning_system import encode
router=APIRouter(prefix="/api/coach")
ACTIVE={}; SLOT=asyncio.Semaphore(1)

def init():
    media_lease.init()
    with db.db() as c:c.executescript("""
    CREATE TABLE IF NOT EXISTS unified_conversion(id TEXT PRIMARY KEY,lid TEXT,cid TEXT,rid TEXT,parts TEXT,follow_up TEXT,confirmed INTEGER DEFAULT 0,created REAL);
    CREATE TABLE IF NOT EXISTS unified_episode(id TEXT PRIMARY KEY,lid TEXT,rid TEXT,part INTEGER,status TEXT,artifact TEXT,stage TEXT,error TEXT,attempt INTEGER,updated REAL);
    CREATE TABLE IF NOT EXISTS unified_conversion_part(proposal TEXT,ep TEXT,PRIMARY KEY(proposal,ep));
    """)
    db.execute("UPDATE unified_episode SET status='interrupted',stage='上次运行中断，请点击重试' WHERE status IN ('queued','running')")

def key(*v):return hashlib.sha256(encode(v).encode()).hexdigest()[:32]

def episode_id(lid,info):
    # evidence_id covers platform, BV, CID, part and content version, independent of the link's default P.
    return key(lid,info["evidence_id"],"pipeline-v2")

def local_entry(lid,identity,start=0):
    try:
        ch=chapter(lid,episode_id(lid,{"evidence_id":identity}))
        artifact=ch["artifact"]
        if not unified_env.local("data","tutorial-pages",artifact,"tutorial-data.json").is_file():return {}
        if db.one("SELECT 1 FROM learning_deleted_tutorial WHERE source_id=?",(artifact,)):return {}
        return {"chapter":ch["id"],"local_url":f"/tutorial/{artifact}?t={start}",**quality(artifact)}
    except (Rejected,OSError,ValueError,TypeError):
        return {}

def lookup(lid,id):
    row=db.one("SELECT * FROM unified_conversion WHERE id=? AND lid=?",(id,lid))
    if not row:raise Rejected("PROPOSAL","没有本学员的提案")
    data=dict(row);data["parts"]=json.loads(data["parts"]);res=r.resolve(lid,data["rid"])
    data.update(title=res["title"],url=res["url"],episodes=[])
    for p in data["parts"]:
        ep=db.one("SELECT * FROM unified_episode WHERE lid=? AND id=?",(lid,episode_id(lid,p)))
        data["episodes"].append({**p,**local_entry(lid,p["evidence_id"]),**({k:ep[k] for k in ("id","status","stage","error","attempt")} if ep else {"status":"pending_confirmation"})})
    return data

@expose
def propose_video_conversion(ctx,resource_id:Annotated[str,Field(min_length=1,max_length=500)],
                             parts:Annotated[list[int],Field(min_length=1,max_length=20)],
                             follow_up:Annotated[str,Field(max_length=480)]=""):
    """只创建确认卡，不启动。指定原推荐的 resource_id 和已验证的分集号数组。follow_up 仅记录学员明确提出的后续目标。"""
    if not ctx.online:raise Rejected("OFFLINE","本轮不允许在线转换")
    res=r.resolve(ctx.lid,resource_id)
    if not res.get("convertible"):raise Rejected("UNSUPPORTED","尚无可转分集；请先验证兼容的公开 B 站视频。")
    if len(set(parts))!=len(parts):raise Rejected("DUPLICATE_PART","请勿重复分集")
    specs=[{k:e[k] for k in ("part","title","duration_s","evidence_id")} for e in (r.part_info(res,n) for n in parts)]
    id=key(ctx.lid,ctx.cid,res["id"],specs,follow_up)
    db.execute("INSERT OR IGNORE INTO unified_conversion VALUES(?,?,?,?,?,?,0,?)",(id,ctx.lid,ctx.cid,res["id"],encode(specs),follow_up,time.time()))
    ctx.card("conversion",id)
    return {"id":id,"status":"proposal","items":lookup(ctx.lid,id)["episodes"]}

@expose
def get_job_status(ctx,proposal_id:str):
    """查询之前本学员已保存的转换确认卡和真实分集状态；失败不会变成课程。"""
    return lookup(ctx.lid,proposal_id)

def chapters(lid):
    result=[]
    for row in db.query("""SELECT e.*,r.title,r.payload FROM unified_episode e JOIN learning_resource r ON r.id=e.rid
        AND r.learner_id=e.lid WHERE e.lid=? AND e.status='completed' ORDER BY e.updated DESC""",(lid,)):
        try:
            artifact=row["artifact"]
            info=quality(artifact)
            if not unified_env.local("data","tutorial-pages",artifact,"tutorial-data.json").is_file():continue
            if db.one("SELECT 1 FROM learning_deleted_tutorial WHERE source_id=?",(artifact,)):continue
            result.append({**{k:row[k] for k in ("id","rid","title","part","stage","updated")},**info,
                           "local_url":"/tutorial/"+artifact,"url":r.watch_url(json.loads(row["payload"]),row["part"])})
        except (OSError,ValueError):continue
    return result

@expose
def list_courses(ctx):
    """列出已经转换成功、可操作的真实本地课程分集。"""
    return {"items":chapters(ctx.lid)}

def chapter(lid,id):
    e=db.one("SELECT * FROM unified_episode WHERE lid=? AND id=? AND status='completed'",(lid,id))
    if not e or not re.fullmatch(r"[a-f0-9]{24}",e["artifact"] or ""):raise Rejected("CHAPTER","没有该学员已完成的本地课程")
    if db.one("SELECT 1 FROM learning_deleted_tutorial WHERE source_id=?",(e["artifact"],)):
        raise Rejected("CHAPTER","该本地课程已删除；请查看原站")
    return dict(e)

def data_for(artifact):
    if not re.fullmatch(r"[a-f0-9]{24}",artifact):raise Rejected("ARTIFACT","无有效产物")
    return json.loads(unified_env.local("data","tutorial-pages",artifact,"tutorial-data.json").read_text("utf8"))

def quality(artifact):
    if not re.fullmatch(r"[a-f0-9]{24}",artifact or ""):return {"plan_ready":False,"warnings":["没有经过校验的产物"]}
    meta=json.loads(unified_env.local("data","tutorial-pages",artifact,"meta.json").read_text("utf8"))
    ws=meta.get("warnings",[])
    suspects=meta.get("stats",{}).get("suspected_flipped_trees")
    return {"plan_ready":suspects==0,"warnings":ws,"orientation_review_trees":suspects}

def chapter_data(ch):return data_for(ch["artifact"])

@expose
def get_course(ctx,chapter_id:str):
    """查真实章节、原视频 P 号、字幕来源与起始若干条时间段。"""
    ch=chapter(ctx.lid,chapter_id);d=chapter_data(ch)
    return {"id":ch["id"],"resource_id":ch["rid"],"part":ch["part"],**quality(ch["artifact"]),"trees":len(d["tree_order"]),
            "source":d["video"]["source_url"],"segments":[{k:s[k] for k in ("start_s","end_s","text")} for s in d["segments"][:8]],
            "note":"画面识别和字幕对齐可能有误，请核对原视频。"}

def pgn(data):
    def text(v):return str(v).replace("{","(").replace("}",")").replace("\x00"," ")
    comments={}
    for s in data["segments"]:
        for pos in s["positions"]:
            if pos.get("status") not in ("unattached","flagged_distant_jump"):
                comments.setdefault((pos["tree"],pos["node_id"]),[]).append(f'{s["start_s"]:.1f}s · '+text(s["text"]))
    stream=io.StringIO();total=0;exported=[]
    source_trees=len(data["tree_order"])
    source_edges=sum(len(n.get("children") or ()) for tid in data["tree_order"] for n in data["trees"][tid]["nodes"].values())
    for tid in data["tree_order"]:
        tr=data["trees"][tid];nodes=tr["nodes"];root=tr["root"]
        if root is None or not nodes[root]["children"]:continue
        b=chess.Board(nodes[root]["fen"])
        if not b.is_valid():continue
        g=chess.pgn.Game();g.setup(b);g.headers.update(Event=text(data["video"].get("title","视频转换")),Site=data["video"].get("source_url","?"),Annotator="Chess Coach · 识别及时间对齐，待复核")
        provenance=data["video"].get("transcript",{}).get("source","unavailable")
        g.headers["CommentSource"]=str(provenance)
        g.headers["Alignment"]="timestamp_association_not_proof"
        g.headers["Recognition"]="orientation_uncertain_not_for_study" if tr.get("suspected_flip") else "machine_reconstructed_review_required"
        queue=[(root,g,b)];count=0
        while queue:
            nid,parent,board=queue.pop();n=nodes[nid]
            cm=list(dict.fromkeys(comments.get((tid,nid),[])))
            flags=n.get("issues") or []
            parent.comment=" / ".join(cm+[text(x) for x in flags]+(["推断走法，待复核"] if n.get("inferred") else []))
            for cid in n["children"]:
                cn=nodes[cid]
                try:
                    move=chess.Move.from_uci(cn["move_uci"])
                    if move not in board.legal_moves:continue
                    after=board.copy(stack=False);after.push(move)
                    if after.fen().split()[:4]!=chess.Board(cn["fen"]).fen().split()[:4]:continue
                except (ValueError,TypeError):continue
                child=parent.add_variation(move);count+=1;queue.append((cid,child,after))
        if count:
            total+=count
            g.headers["SourceTree"]=text(tid)
            exported.append(g)
    if not total:raise Rejected("NO_LEGAL_LINE","没有能逐步验证且局面相符的棋谱")
    games=len(exported)
    for g in exported:
        g.headers["Coverage"]=f"{games}/{source_trees} trees; {total}/{source_edges} edges; invalid/isolated fragments omitted"
        print(g,file=stream,end="\n\n")
    buf=io.StringIO(stream.getvalue());got=0;gcount=0
    while (g:=chess.pgn.read_game(buf)) is not None:
        if g.errors:raise Rejected("PGN_INVALID","导出后回读失败")
        got+=sum(1 for _ in walk(g))
        gcount+=1
    if (got,gcount)!=(total,games):raise Rejected("PGN_INVALID","回读节点数不符")
    return stream.getvalue(),total

def walk(node):
    todo=list(node.variations)
    while todo:
        node=todo.pop();yield node;todo.extend(node.variations)

@expose
def export_course_pgn(ctx,chapter_id:str):
    """生成并回读已完成分集的带注释 PGN，返回本地导出入口及合法节点数。"""
    ch=chapter(ctx.lid,chapter_id);_,n=pgn(chapter_data(ch))
    return {"id":ch["id"],"nodes":n,"url":"/api/coach/chapters/"+ch["id"]+"/pgn"}

def mark(id,status,stage,error=None,artifact=None):
    db.execute("UPDATE unified_episode SET status=?,stage=?,error=?,artifact=COALESCE(?,artifact),updated=? WHERE id=? AND status NOT IN ('cancelled','completed')",
               (status,stage,error,artifact,time.time(),id))

def child(id,token):
    media_lease.owned(token,id)
    with media_lease.lock(token):
        _child(id,token)


def _child(id,token):
    destination=paths.data_root()/"tutorial-pages"
    scratch=media_lease.enter(token,id)
    from .material_tools import acquire_materials
    from .learning_tasks import probe_video
    from .tutorial_page import ensure_page
    from .video_diagnostics import safe_detail
    lid=db.local_learner_id();ep=db.one("SELECT * FROM unified_episode WHERE id=? AND lid=? AND status='running'",(id,lid))
    if not ep:return
    async def convert():
        res=r.resolve(lid,ep["rid"]);source=r.watch_url(res,ep["part"])
        from .video_intake import canonical_url
        source=canonical_url(source)
        current=r.check(lid,res);info=r.part_info(current,ep["part"])
        if episode_id(lid,info)!=id:raise Rejected("EPISODE_CHANGED","原站分集身份已变更，请重新确认")
        # Preserve ample headroom on a nearly-full drive; never delete user data.
        if shutil.disk_usage(unified_env.HOME).free<800*1024**2:raise ValueError("磁盘不足 800 MiB，请释放空间")
        mark(id,"running","兼容性探测");await probe_video(source,require_compatible=True,reference=id)
        mark(id,"running","正在下载、提取讲解及识谱")
        def progress(kind,**kw):
            if kind in ("media_ready","tool_started","tool_completed"):mark(id,"running",{"media_ready":"媒体已完整校验","tool_started":"识别画面并重建变化","tool_completed":"识谱完成，等待字幕"}[kind])
        result=await acquire_materials(source,progress,progress)
        if result["status"]!="completed":raise ValueError("视频/字幕或棋谱只部分完成："+str((result.get("chess") or {}).get("error") or result.get("transcript_error",""))[:260])
        a=result["id"];meta=ensure_page(a);d=data_for(a);_,n=pgn(d)
        if not d["segments"]:raise ValueError("缺少真实讲解时间段")
        if result["media"]["part"]!=ep["part"] or result["media"]["source_url"]!=source:
            raise Rejected("MISMATCH","下载的分集与确认信息不一致")
        page=scratch/"tutorial-pages"/a
        pgn_text,_=pgn(d)
        (page/"annotated.pgn").write_text(pgn_text,encoding="utf8")
        (page/"provenance.json").write_text(encode({"part":ep["part"],"episode":info["evidence_id"],"url":source,
            "sha256":result["media"]["sha256"],"nodes":n}),encoding="utf8")
        if os.environ.get("COACH_TEST_PROFILE"):
            from .media_sample import sample
            sample(scratch,result,d,page)
        destination.mkdir(parents=True,exist_ok=True)
        # Unique per attempt. Do not overwrite any historical chapter or shared cache.
        a=key(id,token)[:24]
        meta_file=page/"meta.json"
        meta_file.write_text(encode({**json.loads(meta_file.read_text("utf8")),"intake_id":a}),encoding="utf8")
        page.rename(unified_env.private(destination,destination/a))
        saved=json.loads((destination/a/"tutorial-data.json").read_text("utf8"))
        if pgn(saved)[0]!=(destination/a/"annotated.pgn").read_text("utf8"):raise ValueError("保存后回读不一致")
        mark(id,"completed",f"已导出并回读 {n} 个节点；识别与字幕对齐待复核",artifact=a)
    try:asyncio.run(convert())
    except Exception as e:mark(id,"failed","该分集处理失败",safe_detail(str(e),350) or type(e).__name__)

async def drive(id):
    try:
        async with SLOT:
            with db.db() as c:
                claimed=c.execute("UPDATE unified_episode SET status='running',stage='正在启动',updated=? WHERE id=? AND status='queued'",(time.time(),id)).rowcount
            if claimed!=1:return
            token=media_lease.create(id)
            try:
                async with asyncio.timeout(9000):
                    async with worker("media",id,token) as proc:await proc.wait()
            finally:
                media_lease.clean(token)
            if db.one("SELECT status FROM unified_episode WHERE id=?",(id,))[0]=="running":mark(id,"failed","媒体进程异常退出")
    except asyncio.CancelledError:raise
    except Exception as e:mark(id,"failed","工作进程中断",type(e).__name__)
    finally:ACTIVE.pop(id,None)

def schedule(id):
    if id not in ACTIVE:ACTIVE[id]=asyncio.create_task(drive(id))

async def shutdown():
    tasks=list(ACTIVE.values())
    for t in tasks:t.cancel()
    if tasks:await asyncio.gather(*tasks,return_exceptions=True)

@router.get("/conversions")
def all_jobs():
    lid=db.local_learner_id()
    blocked=[dict(row) for row in db.query("SELECT token,ep FROM unified_scratch WHERE lid=? AND status='blocked'",(lid,))]
    return {"cleanup":blocked,"items":[lookup(lid,p[0]) for p in db.query("SELECT id FROM unified_conversion WHERE lid=? ORDER BY created DESC",(lid,))],"courses":chapters(lid)}

@router.get("/conversions/{id}")
def proposal(id:str):return lookup(db.local_learner_id(),id)

@router.post("/conversions/{id}/confirm")
async def confirm(id:str):
    lid=db.local_learner_id();prop=lookup(lid,id);start=[]
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        for e in prop["parts"]:
            ep=episode_id(lid,e)
            if c.execute("INSERT OR IGNORE INTO unified_episode VALUES(?,?,?,?,'queued',NULL,'等待处理',NULL,1,?)",(ep,lid,prop["rid"],e["part"],time.time())).rowcount:start.append(ep)
            c.execute("INSERT OR IGNORE INTO unified_conversion_part VALUES(?,?)",(id,ep))
        c.execute("UPDATE unified_conversion SET confirmed=1 WHERE lid=? AND id=?",(lid,id))
    for ep in start:schedule(ep)
    return lookup(lid,id)

@router.post("/episodes/{id}/{operation}")
async def change(id:str,operation:str):
    lid=db.local_learner_id()
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        e=c.execute("SELECT status FROM unified_episode WHERE id=? AND lid=?",(id,lid)).fetchone()
        if not e:raise HTTPException(404,"没有该分集任务")
        if operation=="retry" and e[0] in ("failed","interrupted","cancelled"):c.execute("UPDATE unified_episode SET status='queued',stage='等待重试',error=NULL,attempt=attempt+1 WHERE id=?",(id,))
        elif operation=="cancel" and e[0] in ("running","queued"):c.execute("UPDATE unified_episode SET status='cancelled',stage='已取消' WHERE id=?",(id,))
        else:raise HTTPException(409,"当前任务不能执行此操作")
    if operation=="retry":schedule(id)
    elif id in ACTIVE:
        task=ACTIVE[id];task.cancel();await asyncio.gather(task,return_exceptions=True)
    return {"id":id,"operation":operation}

@router.get("/chapters/{id}")
def show_chapter(id:str):
    ch=chapter(db.local_learner_id(),id);data=chapter_data(ch)
    video={k:data["video"].get(k) for k in ("title","source_url","duration_s","board_verified")}
    video["transcript"]={k:data["video"].get("transcript",{}).get(k) for k in ("source","language")}
    return {"id":id,"rid":ch["rid"],"part":ch["part"],**quality(ch["artifact"]),"data":{"video":video,**{k:data[k] for k in ("trees","tree_order","segments","stats")}}}

@router.get("/chapters/{id}/pgn")
def download(id:str):
    ch=chapter(db.local_learner_id(),id);out,_=pgn(chapter_data(ch))
    return Response(out,media_type="application/x-chess-pgn; charset=utf-8",headers={"Content-Disposition":'attachment; filename="chess-course-'+id+'.pgn"'})

@router.post("/cleanup/{token}")
def cleanup(token:str):
    row=db.one("SELECT ep,status FROM unified_scratch WHERE lid=? AND token=?",(db.local_learner_id(),token))
    if not row or row[1]!="blocked" or row[0] in ACTIVE:raise HTTPException(409,"任务正在使用或不属于当前学员")
    return {"status":media_lease.clean(token)}

class Choice(BaseModel):
    parts:list[int]=Field(min_length=1,max_length=20)

def direct(lid,rid,parts,origin="library"):
    from types import SimpleNamespace
    ctx=SimpleNamespace(lid=lid,cid=origin,online=True,run=uuid.uuid4().hex,card=lambda *x:None)
    return propose_video_conversion(ctx,rid,parts)

@router.post("/resources/{rid}/propose")
def propose(rid:str,body:Choice):
    return direct(db.local_learner_id(),rid,body.parts)

async def from_url(url):
    from types import SimpleNamespace
    lid=db.local_learner_id()
    ctx=SimpleNamespace(lid=lid,cid="workbench",online=True,run=uuid.uuid4().hex)
    link=r.coach_media.video_link(url)
    if not link or not link["supported"]:raise HTTPException(422,"仅支持公开 BV 分集")
    records=r.remember(ctx,[{"url":url}],"learner")
    if not records:raise HTTPException(422,"无法识别来源")
    res=await asyncio.to_thread(r.check,lid,r.resolve(lid,records[0]["id"]))
    prop=direct(lid,res["id"],[link["part"]],"workbench")
    item=(await confirm(prop["id"]))["episodes"][0]
    if item["status"] in ("failed","cancelled","interrupted"):await change(item["id"],"retry")
    return workbench(lid,item["id"])

@router.get("/episodes/{id}")
def episode_progress(id:str):
    return workbench(db.local_learner_id(),id)

def workbench(lid,ep):
    row=db.one("SELECT * FROM unified_episode WHERE lid=? AND id=?",(lid,ep))
    if not row:raise HTTPException(404)
    res=r.resolve(lid,row["rid"])
    batch=db.one("""SELECT COUNT(*) total, SUM(e.status='completed') done
        FROM unified_conversion_part p JOIN unified_episode e ON e.id=p.ep
        WHERE e.lid=? AND p.proposal=(SELECT c.id FROM unified_conversion c
          JOIN unified_conversion_part cp ON c.id=cp.proposal
          WHERE c.lid=? AND cp.ep=? AND c.confirmed=1 ORDER BY c.created DESC LIMIT 1)""",(lid,lid,ep))
    return {"batch":dict(batch),"stage":row["stage"],"id":ep,"unified":True,"online_tutorial":True,"status":row["status"],"name":res["title"]+" · P"+str(row["part"]),
            "updated_at":row["updated"],"message":row["error"] or row["stage"],"source_url":r.watch_url(res,row["part"]),
            "tutorial_url":"/tutorial/"+row["artifact"] if row["status"]=="completed" else None}
