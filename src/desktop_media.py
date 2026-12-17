"""Desktop video workbench. Explicit native selection; isolated, cancellable jobs."""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import paths,media_pause
from .codebuddy_discovery import local_path
from .media_runtime import info, MissingComponent
from .video_intake import CACHE, digest, parse_subtitles, write
from .parser_tool import run_parser
from .learning_tasks import VIDEO_SLOT

router = APIRouter(prefix="/api/desktop/media")
RUNNING = {}
MEDIA = {".mp4",".m4v",".mov",".mkv",".webm",".avi"}
SUBTITLES = {".srt",".vtt"}
MAX_SIZE = 4 * 1024 ** 3
JOB_ID = re.compile(r"[0-9a-f]{32}")
SHA = re.compile(r"[0-9a-f]{64}")


def root():
    return paths.data_root() / "local-video-jobs"


def verify_file(value, suffixes, maximum):
    p = local_path(value)
    if not p or p.suffix.lower() not in suffixes or not p.is_file() or p.stat().st_size not in range(1,maximum+1):
        raise HTTPException(400, "请选择受支持、大小合适的本机文件。")
    return p


def job_folder(jid):
    if not JOB_ID.fullmatch(jid):
        raise HTTPException(404,"任务不存在。")
    path = root()/jid
    if not path.is_dir() or path.is_symlink() or path.resolve().parent != root().resolve():
        raise HTTPException(404,"任务不存在。")
    return path


def update(folder, **changes):
    file=folder/"job.json"
    data=json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    data.update(changes)
    write(file,data)
    return data


def _job(jid):
    folder=job_folder(jid)
    data=json.loads((folder/"job.json").read_text(encoding="utf-8"))
    if data.get("status") in ("queued","running") and jid not in RUNNING:
        data.update(status="interrupted",message="应用上次退出；原视频没有改动。请重新选择文件重试。")
    if data.get("status")=="running" and not data.get("tutorial_id"):
        manifest=folder/"output"/"manifest.json"
        parse_hash=data.get("parse_hash")
        if parse_hash and SHA.fullmatch(parse_hash):manifest=paths.data_root()/"video-parses"/parse_hash/"manifest.json"
        try:
            stages=json.loads(manifest.read_text(encoding="utf-8")).get("stages",{})
            data["stages"]={k:v.get("status") for k,v in stages.items()}
        except (OSError,ValueError,AttributeError): pass
    if jid in RUNNING and media_pause.state(jid):data.update(status=media_pause.state(jid),message="已在阶段边界暂停" if media_pause.state(jid)=="paused" else "已请求暂停，当前阶段结束后停止")
    return data


@router.get("/status")
def status():
    return info()


class SelectedFile(BaseModel):
    source: str | None = Field(default=None, max_length=4096)


class LocalVideo(BaseModel):
    source: str = Field(min_length=1,max_length=4096)
    subtitle: str | None = Field(default=None,max_length=4096)
    tutorial: bool = False


def describe(video, audio=False):
    import av
    with av.open(str(video)) as f:
        if not f.streams.video:
            raise ValueError("没有找到视频轨。")
        v=f.streams.video[0]
        seconds=float(f.duration/av.time_base) if f.duration else 0.0
        if not 0 < seconds <= 4*3600 or not 0 < v.width <= 4096 or not 0 < v.height <= 4096:
            raise ValueError("仅处理可读、有时长的视频，最长 4 小时、最大分辨率 4096 × 4096。")
        if audio and not f.streams.audio:
            raise ValueError("没有音轨可转写；可另选 SRT/VTT 字幕。")
        return seconds


async def process(folder, source, subtitle, tutorial, cleanup=None):
    try:
        async with VIDEO_SLOT:
            update(folder,status="running",message="核对视频与格式…")
            await media_pause.checkpoint(folder.name,"检查文件")
            duration=await asyncio.to_thread(describe,source,tutorial and subtitle is None)
            sh=await asyncio.to_thread(digest,source) if tutorial else None
            output=(paths.data_root()/"video-parses"/sh) if sh else (folder/"output")
            update(folder,message="正在识别视频、重建棋谱树…",parse_hash=sh)
            await media_pause.checkpoint(folder.name,"解析棋谱前")
            result,graph=await run_parser(source,output)
            await media_pause.checkpoint(folder.name,"棋谱已解析")
            pending=result.get("pending_reviews",[])
            extra={}
            pgn=output/"result"/"all.pgn"
            summary=graph.get("summary",{})
            if (not pgn.is_file() or not pgn.stat().st_size or
                    summary.get("nodes",0) <= summary.get("trees",0)):
                raise ValueError("没识别出可导出的连续走法；请确认视频为固定、无遮挡的二维棋盘。")
            if tutorial:
                update(folder,message="正在处理字幕…")
                extra=await asyncio.to_thread(build_local_tutorial,source,subtitle,sh,duration,folder)
            update(folder,status="completed",message=("交互教程已保存，可直接打开或收藏。" if tutorial
                                                      else "已生成 PGN；请核对待复核提示。"),summary=summary,
                   pending=len(pending) if isinstance(pending,list) else None,**extra)
    except asyncio.CancelledError:
        update(folder,status="cancelled",message="已取消，原视频没有改动。")
        raise
    except Exception as exc:
        from .video_diagnostics import safe_detail
        update(folder,status="failed",message=safe_detail(str(exc).replace(str(source),source.name),420))
    finally:
        media_pause.resume(folder.name)
        if cleanup is not None:
            await asyncio.to_thread(cleanup)


def build_local_tutorial(source, subtitle, sh, duration, job=None):
    import hashlib
    from .tutorial_page import ensure_page
    from .video_intake import transcribe
    from .coach_extensions import extensions
    sid=digest(subtitle) if subtitle else "local-tiny"
    key=hashlib.sha256((sh+":"+sid).encode()).hexdigest()[:24]
    folder=CACHE/key
    folder.mkdir(parents=True,exist_ok=True)
    if any(p.is_symlink() for p in (folder,folder/"media.json",folder/"transcript.json")):
        raise ValueError('缓存路径包含链接，已拒绝。')
    ext=".mp4" if source.suffix.lower()==".m4v" else source.suffix.lower()
    video=folder/("video"+ext)
    # Copy only for tutorials (offline playback); conversion-only jobs never copy
    # or modify the original video. Atomic replace prevents half-copied playback.
    if not video.is_file() or video.is_symlink() or digest(video)!=sh:
        with tempfile.TemporaryDirectory(dir=folder,prefix=".playback-") as tmp:
            candidate=Path(tmp)/video.name
            shutil.copyfile(source,candidate)
            if digest(candidate)!=sh:raise ValueError("源视频在处理中发生变化。")
            candidate.replace(video)
    verified={"status":"duration_verified","expected_duration_s":duration,"observed_duration_s":duration}
    media={"schema_version":2,"platform":"local","video_id":key,"source_url":None,"part":1,
           "title":source.stem[:140],"duration_s":duration,"file":video.name,"sha256":sh,
           "media_completeness":verified,"board_verified":False,"access":{"source":"explicit_local_selection"},
           "time_offset_s":0,"board_requirement":"flat_2d"}
    if subtitle:
        segments=parse_subtitles(subtitle.read_text(encoding="utf-8-sig"),subtitle.suffix[1:].lower())
        transcript={"source":"local-subtitle","segments":segments,"language":None,"raw_file":None}
    else:
        transcript=transcribe(video,folder,duration,model="tiny")
    if any(x["end_s"]>duration+3 for x in transcript["segments"]):
        raise ValueError("字幕时间超过视频时长。")
    transcript.update(schema_version=2,media_completeness=verified,media_sha256=sh,
        completeness="local_subtitle" if subtitle else "full_audio_processed",
        full_track_saved=True,timestamp_basis="original_video_seconds",duration_s=duration,warnings=[])
    write(folder/"media.json",media)
    write(folder/"transcript.json",transcript)
    if job is not None:update(job,message="正在生成交互教程…")
    page=ensure_page(key)
    if job is not None:update(job,message="正在保存教程和学习资料…")
    from . import db, learning_tasks
    saved=learning_tasks.register_tutorial(db.local_learner_id(),{"artifact_id":key,**page})
    if extensions.tutorials:extensions.tutorials.rebuild()
    return {"tutorial_id":key,"tutorial_url":page["url"],"resource_id":saved["id"],
            "warnings":page.get("warnings",[])}


def start_local(p,sub,tutorial, *, fingerprint=None,cleanup=None):
    if not paths.has_video_pipeline():
        raise HTTPException(501,"当前环境未安装视频识谱组件。")
    if not fingerprint:
        def stamp(path):
            if not path:return ""
            stat=path.stat()
            return f"{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"
        fingerprint=hashlib.sha256(f"{stamp(p)}:{stamp(sub)}:{tutorial}".encode()).hexdigest()
    for jid in RUNNING:
        cached=_job(jid)
        if cached.get("fingerprint")==fingerprint:
            if cleanup is not None:cleanup()
            return {**cached,"reused":True}
    if len(RUNNING)>=3:raise HTTPException(409,"已有视频任务等待，请稍后再试。")
    jid=uuid.uuid4().hex
    folder=root()/jid
    folder.mkdir(parents=True,exist_ok=False)
    queued=update(folder,id=jid,status="queued",name=p.name,tutorial=tutorial,
                  message="等待执行…",fingerprint=fingerprint,created_at=time.time())
    task=asyncio.create_task(process(folder,p,sub,tutorial,cleanup))
    RUNNING[jid]=task
    task.add_done_callback(lambda _: RUNNING.pop(jid,None))
    return queued


@router.post("/jobs")
async def start(body: LocalVideo):
    p=verify_file(body.source,MEDIA,MAX_SIZE)
    sub=verify_file(body.subtitle,SUBTITLES,16*1024**2) if body.subtitle else None
    return start_local(p,sub,body.tutorial)


@router.get("/jobs/{jid}")
def status_job(jid:str):
    return _job(jid)


@router.get("/jobs")
def jobs():
    from . import db
    items=[]
    if root().is_dir():
        folders=sorted((p for p in root().iterdir() if JOB_ID.fullmatch(p.name) and p.is_dir() and not p.is_symlink()),
                       key=lambda p:p.stat().st_mtime,reverse=True)
        for p in folders[:25]:
            try:items.append({**_job(p.name),"updated_at":p.stat().st_mtime})
            except (OSError,ValueError,HTTPException):pass
    for row in db.query("""SELECT id FROM coach_job WHERE learner_id=? AND kind='video_tutorial'
                           ORDER BY updated_at DESC LIMIT 25""",(db.local_learner_id(),)):
        try:items.append(online_status(row["id"]))
        except (OSError,ValueError,HTTPException):pass
    items.sort(key=lambda data:data.get("updated_at",0),reverse=True)
    return {"items":items[:35]}


@router.post("/jobs/{jid}/pause")
async def pause(jid:str):
    if jid not in RUNNING:
        from .learning_tasks import job
        from .coach_api import JOBS
        from . import db
        if jid not in JOBS or job(db.local_learner_id(),jid).get('kind')!='video_tutorial':raise HTTPException(409,"当前任务不在执行")
    media_pause.request(jid)
    return {"status":media_pause.state(jid)}

@router.post("/jobs/{jid}/resume")
async def resume_job(jid:str):
    if not media_pause.state(jid):raise HTTPException(409,"没有正在暂停的任务")
    media_pause.resume(jid)
    return {"status":"running"}

@router.post("/jobs/{jid}/cancel")
async def cancel(jid:str):
    folder=job_folder(jid)
    t=RUNNING.get(jid)
    if t:
        t.cancel()
        await asyncio.gather(t,return_exceptions=True)
        update(folder,status="cancelled",message="已取消，原视频没有改动。")
    return _job(jid)


@router.get("/jobs/{jid}/pgn")
def pgn(jid:str):
    data=_job(jid)
    if data.get("status")!="completed":raise HTTPException(409,"未生成棋谱。")
    sha=data.get("parse_hash") or ""
    out=(paths.data_root()/"video-parses"/sha) if SHA.fullmatch(sha) else (job_folder(jid)/"output")
    p=out/"result"/"all.pgn"
    if not p.is_file() or p.is_symlink() or p.resolve().parent != out.resolve()/"result":
        raise HTTPException(404,"棋谱文件已移走。")
    return FileResponse(p,media_type="application/x-chess-pgn",filename="all.pgn")


@router.post("/knowledge")
async def import_knowledge(body:SelectedFile):
    p=verify_file(body.source,{".jsonl"},512*1024**2)
    from .knowledge_store import import_jsonl
    return await asyncio.to_thread(import_jsonl,p)


class OnlineVideo(BaseModel):
    url: str = Field(min_length=1,max_length=2000)
    mode: str = Field(pattern="^(probe|subtitles|tutorial)$")
    review_subtitles:bool=False
    confirmed:bool=True


async def online_job(folder,url,mode):
    from .video_tool import acquire_video
    from .learning_tasks import probe_video
    try:
        async with VIDEO_SLOT:
            update(folder,status="running",message="正在读取公开视频…")
            if mode=="probe":
                verdict=await probe_video(url)
                update(folder,status="completed",decision=verdict,message="抽帧检测："+verdict)
                return
            def progress(kind,**event):
                update(folder,message=str(event.get("text") or event.get("name") or "获取字幕与必要媒体…")[:180])
            result=await acquire_video(url,progress)
            update(folder,status="completed",message="原始字幕已保存。",artifact=result["id"],
                   transcript_source=result.get("transcript",{}).get("source"))
    except asyncio.CancelledError:
        update(folder,status="cancelled",message="已取消。")
        raise
    except Exception as exc:
        update(folder,status="failed",message=str(exc)[:350])


@router.post("/online")
async def start_online(body:OnlineVideo):
    from .media_runtime import ffmpeg
    from .video_intake import canonical_url
    from urllib.parse import urlsplit
    if not body.confirmed:
        raise HTTPException(409,"请确认处理此公开视频。")
    try:
        url=canonical_url(body.url)
        if urlsplit(url).hostname!="www.bilibili.com":
            raise ValueError("完整工作台目前支持公开 B 站 BV 分集。")
        ffmpeg()
    except (ValueError,MissingComponent) as exc:
        raise HTTPException(409,str(exc)) from exc
    if body.mode=="tutorial":
        from . import db, coach_agent, learning_system, learning_tasks
        lid=db.local_learner_id()
        resource=learning_system.resource(lid,"video","工作台提交的 B 站视频",url,source="desktop-workbench")
        existing=db.one("""SELECT c.id FROM coach_conversation c
                         JOIN coach_conversation_meta m ON m.id=c.id
                         WHERE c.learner_id=? AND m.title='视频工作台' LIMIT 1""",(lid,))
        if existing:cid=existing["id"]
        else:
            cid=coach_agent.new_conversation()["id"]
            with db.db() as conn:
                conn.execute("INSERT INTO coach_conversation_meta(id,title,updated_at) VALUES(?,?,?)",
                             (cid,"视频工作台",time.time()))
        try:
            launched=await learning_tasks.start(lid,cid,resource["id"],keep_video=True,review_subtitles=body.review_subtitles)
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc
        return {**online_status(launched["id"]),"reused":launched.get("reused",False)}
    for jid in RUNNING:
        active=_job(jid)
        if active.get("source_url")==url and active.get("mode")==body.mode:
            return {**active,"reused":True}
    if len(RUNNING)>=3:raise HTTPException(409,"已有视频任务，请等待。")
    jid=uuid.uuid4().hex
    folder=root()/jid
    folder.mkdir(parents=True,exist_ok=False)
    queued=update(folder,id=jid,status="queued",name="B 站公开分集",mode=body.mode,
                  source_url=url,message="等待执行…",created_at=time.time())
    task=asyncio.create_task(online_job(folder,url,body.mode))
    RUNNING[jid]=task
    task.add_done_callback(lambda _:RUNNING.pop(jid,None))
    return queued


@router.get("/online/{jid}")
def online_status(jid:str):
    from . import db, learning_tasks
    if not JOB_ID.fullmatch(jid):raise HTTPException(404)
    try:
        j=learning_tasks.job(db.local_learner_id(),jid)
    except ValueError as exc:
        raise HTTPException(404,"找不到在线教程任务。") from exc
    stage=j["progress"] or {}
    tut=(j["result"] or {}).get("resource") or {}
    from . import learning_system
    if tut.get("id"):
        try:tut=learning_system.get_resource(db.local_learner_id(),tut["id"])
        except ValueError:tut={}
    msg=stage.get("message") or (stage.get("detail") or {}).get("text") or stage.get("stage")
    state=j["status"]
    if state=="interrupted":msg="应用已重启，原任务中断；可重试。"
    if state=="completed":msg="交互教程已保存，可直接打开或收藏。" if tut else "任务已结束，教程已经从资料库删除。"
    if state=="cancelled":msg="任务已取消。"
    stages={}
    sh=stage.get("parse_hash")
    if isinstance(sh,str) and SHA.fullmatch(sh) and state=="running":
        manifest=paths.data_root()/"video-parses"/sh/"manifest.json"
        try:
            stages={k:v.get("status") for k,v in json.loads(manifest.read_text(encoding="utf8")).get("stages",{}).items()}
        except (OSError,ValueError,AttributeError):pass
    if media_pause.state(jid):state=media_pause.state(jid);msg="已暂停" if state=="paused" else "当前阶段结束后暂停"
    return {"id":jid,"status":state,"message":msg,"updated_at":j["updated_at"],"online_tutorial":True,
            "source_url":j["input"].get("url"),"stages":stages,"branches":stage.get("branches",{}),
            "tutorial_url":tut.get("local_url"),"resource_id":tut.get("id"),"name":tut.get("title") or "B 站教程"}


@router.get("/jobs/{jid}/subtitles")
def subtitles(jid:str):
    data=_job(jid)
    key=data.get("artifact","")
    if data.get("status")!="completed" or not re.fullmatch(r"[a-f0-9]{24}",key):
        raise HTTPException(409,"尚无完整字幕。")
    p=CACHE/key/"transcript.json"
    if not p.is_file() or p.is_symlink() or p.resolve().parent!=CACHE.resolve()/key:
        raise HTTPException(404)
    return FileResponse(p,media_type="application/json",filename="transcript.json")


@router.post("/tutorial")
async def import_tutorial(body:SelectedFile):
    if not body.source: raise HTTPException(400,"请选择已有教程文件夹。")
    directory=local_path(body.source)
    if not directory or not directory.is_dir():
        raise HTTPException(400,"请选择本机教程文件夹。")
    try:
        return await asyncio.to_thread(_import_tutorial,directory)
    except (ValueError, OSError) as exc:
        raise HTTPException(400,str(exc)[:250]) from exc


def _import_tutorial(directory):
    from .tutorial_page import PAGES
    from .coach_extensions import extensions
    from urllib.parse import urlsplit
    def read_object(p,limit):
        if p.is_symlink():raise ValueError("不导入链接文件。")
        with p.open("rb") as f:
            raw=f.read(limit+1)
        if len(raw)>limit:raise ValueError("教程文件超出大小限制。")
        obj=json.loads(raw)
        if not isinstance(obj,dict):raise ValueError("教程 JSON 需要对象。")
        return obj
    meta=read_object(directory/"meta.json",1024*1024)
    dataset=read_object(directory/"tutorial-data.json",64*1024*1024)
    key=meta.get("intake_id","")
    if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{24}",key):
        raise ValueError("缺少有效的教程产物 ID。")
    if not isinstance(dataset.get("trees"),dict) or not isinstance(dataset.get("segments"),list):
        raise ValueError("此目录不是可读取的棋课教程。")
    media=dataset.get("video",{})
    if not isinstance(media,dict):raise ValueError("教程视频元数据无效。")
    source=media.get("source_url")
    if source:
        u=urlsplit(source)
        if u.scheme!="https" or not u.hostname or u.username or u.password:
            raise ValueError("只接受 HTTPS 原视频链接。")
    page=PAGES/key
    if page.exists() or (CACHE/key).exists():
        raise ValueError("已存在同 ID 的教程或媒体，不覆盖。")
    PAGES.mkdir(parents=True,exist_ok=True)
    # View-only import: the trusted JSON template handles data, never old HTML.
    # Optional media has to be in the explicitly selected folder.
    with tempfile.TemporaryDirectory(dir=PAGES,prefix=".import-") as tmp:
        stage=Path(tmp)/key;stage.mkdir()
        write(stage/"meta.json",meta)
        write(stage/"tutorial-data.json",dataset)
        for ext in ("mp4","webm"):
            p=directory/f"video.{ext}"
            if p.is_file():
                p=verify_file(str(p),{".mp4",".webm"},MAX_SIZE)
                if p.parent!=directory:raise ValueError("视频必须位于所选文件夹内。")
                dest=CACHE/key;dest.mkdir(parents=True,exist_ok=False)
                with tempfile.TemporaryDirectory(dir=dest,prefix=".media-") as mt:
                    out=Path(mt)/p.name;shutil.copyfile(p,out);out.replace(dest/p.name)
                write(dest/"media.json",{**media,"file":p.name})
                break
        stage.replace(page)
    if extensions.tutorials:extensions.tutorials.rebuild()
    from . import db, learning_tasks
    saved=learning_tasks.register_tutorial(db.local_learner_id(),
        {"artifact_id":key,"title":meta.get("title") or media.get("title") or "导入的交互教程",
         "warnings":meta.get("warnings",[])},source)
    return {"tutorial_url":"/tutorial/"+key,"resource_id":saved["id"]}


async def shutdown():
    tasks=list(RUNNING.values())
    for task in tasks:task.cancel()
    if tasks:await asyncio.gather(*tasks,return_exceptions=True)
