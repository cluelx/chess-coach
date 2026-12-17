"""Loopback-only browser file selection for the shared video workbench.

Browsers cannot provide a native absolute source path. Accept bounded binary
uploads into a private job cache, and pass only server-owned paths to the
same workflow as the Electron native picker.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import tempfile
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import desktop_media as media, paths


def local_request(request: Request):
    # Guard against DNS rebinding and cross-site posts. No browsers need CORS.
    host=request.url.hostname
    if host not in {"localhost","127.0.0.1","::1"}:
        raise HTTPException(403,"视频工作台仅通过本机回环地址访问。")
    origin=request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(403,"不接受跨网页的视频工作台请求。")


router=APIRouter(prefix="/api/video-workbench",dependencies=[Depends(local_request)])
_ALLOWED={
    "video":(media.MEDIA,media.MAX_SIZE),
    "subtitle":(media.SUBTITLES,16*1024**2),
    "knowledge":({".jsonl"},512*1024**2),
    "meta":({".json"},1024**2),
    "lesson":({".json"},64*1024**2),
}
_SAFENAME=re.compile(r'^[^\\/:*?"<>|\x00-\x1f]{1,180}$')


def _root():
    return paths.data_root()/"video-workbench-uploads"


def _owned(slot):
    root=_root().resolve()
    return (bool(media.JOB_ID.fullmatch(slot.name)) and slot.parent.resolve()==root
            and slot.exists() and not slot.is_symlink() and slot.resolve().parent==root)


def _clean(*slots):
    # Only remove uploads this app assigned IDs to. Original selected files
    # (and the source user's previous data) are never written or removed.
    for slot in slots:
        if slot and _owned(slot):
            shutil.rmtree(slot,ignore_errors=True)


@router.post("/uploads")
async def upload(request:Request,kind:str=Query(max_length=24),name:str=Query(max_length=180)):
    if kind not in _ALLOWED or not _SAFENAME.fullmatch(name) or name.endswith((".", " ")) or PureWindowsPath(name).is_reserved():
        raise HTTPException(400,"文件名或用途无效。")
    if request.headers.get("content-type","").split(";")[0]!="application/octet-stream":
        raise HTTPException(415,"请使用文件选择器上传二进制文件。")
    suffixes,maximum=_ALLOWED[kind]
    if Path(name).suffix.lower() not in suffixes:
        raise HTTPException(400,"文件格式不受支持。")
    try:length=int(request.headers.get("content-length","0"))
    except ValueError:raise HTTPException(400,"无效文件大小。") from None
    if length<0 or length>maximum:raise HTTPException(413,"文件超出工作台大小限制。")
    upload_id=uuid.uuid4().hex
    slot=_root()/upload_id
    slot.mkdir(parents=True,exist_ok=False)
    complete=False
    try:
        total=0
        digest=hashlib.sha256()
        async with asyncio.timeout(600):
            with (slot/("payload"+Path(name).suffix.lower())).open("xb") as stream:
                async for chunk in request.stream():
                    total+=len(chunk)
                    if total>maximum:
                        raise HTTPException(413,"文件超出工作台大小限制。")
                    stream.write(chunk)
                    digest.update(chunk)
        if not total or (length and total!=length):
            raise HTTPException(400,"没有收到完整文件，请重新选择。")
        media.write(slot/"upload.json",{"kind":kind,"name":name,"sha256":digest.hexdigest()})
        complete=True
        return {"id":upload_id,"name":name,"size":total}
    except TimeoutError:
        raise HTTPException(408,"文件上传超时，请重新选择。") from None
    finally:
        if not complete:
            _clean(slot)


def _file(upload_id,kind):
    if not media.JOB_ID.fullmatch(upload_id):
        raise HTTPException(400,"本地上传标识不合法。")
    slot=_root()/upload_id
    if not _owned(slot):
        raise HTTPException(404,"临时文件已失效，请重新选择。")
    try:
        row=json.loads((slot/"upload.json").read_text(encoding="utf-8"))
        assert row["kind"]==kind and _SAFENAME.fullmatch(row["name"])
        suffix=Path(row["name"]).suffix.lower()
        assert suffix in _ALLOWED[kind][0]
        original=slot/("payload"+suffix)
        if not original.is_file() or original.is_symlink():
            raise ValueError()
        return slot,original,row
    except (ValueError,KeyError,TypeError,OSError,AssertionError):
        raise HTTPException(400,"上传文件不完整，请重新选择。") from None


class BrowserJob(BaseModel):
    video:str=Field(max_length=32)
    subtitle:str|None=Field(None,max_length=32)
    tutorial:bool=False


@router.post("/jobs")
async def start(body:BrowserJob):
    vs,video,v=_file(body.video,"video")
    ss,sub,s=_file(body.subtitle,"subtitle") if body.subtitle else (None,None,{})
    # Rename the app-owned upload after validation to recover its user-facing
    # title. Never take paths from a browser-supplied string.
    chosen=vs/v["name"]
    fingerprint=hashlib.sha256(f'{v["sha256"]}:{s.get("sha256","")}:{body.tutorial}'.encode()).hexdigest()
    try:
        if chosen!=video:video.rename(chosen)
        return media.start_local(chosen,sub,body.tutorial,fingerprint=fingerprint,cleanup=lambda:_clean(vs,ss))
    except BaseException:
        _clean(vs,ss)
        raise


class Archive(BaseModel):
    meta:str=Field(max_length=32)
    lesson:str=Field(max_length=32)
    video:str|None=Field(None,max_length=32)


@router.post("/tutorial")
async def import_archive(body:Archive):
    ms,m,_=_file(body.meta,"meta")
    ls,l,_=_file(body.lesson,"lesson")
    vs,v,_=_file(body.video,"video") if body.video else (None,None,{})
    try:
        with tempfile.TemporaryDirectory(dir=_root(),prefix=".tutorial-") as work:
            directory=Path(work)
            shutil.copyfile(m,directory/"meta.json")
            shutil.copyfile(l,directory/"tutorial-data.json")
            if v:
                if v.suffix not in (".mp4",".webm"):
                    raise HTTPException(400,"仅接受已解析教程的 MP4/WebM 播放副本。")
                v.rename(directory/("video"+v.suffix))
            return await asyncio.to_thread(media._import_tutorial,directory)
    except (OSError,ValueError) as exc:
        raise HTTPException(400,str(exc)[:250]) from None
    finally:
        _clean(ms,ls,vs)


class ImportedFile(BaseModel):
    id:str=Field(max_length=32)


@router.post("/knowledge")
async def import_knowledge(body:ImportedFile):
    slot,file,_=_file(body.id,"knowledge")
    from .knowledge_store import import_jsonl
    try:
        return await asyncio.to_thread(import_jsonl,file)
    except (OSError,ValueError) as exc:
        raise HTTPException(400,str(exc)[:250]) from None
    finally:
        _clean(slot)


# These operation handlers contain no native file paths or authenticated
# desktop control; keep a single implementation for both frontends.
for url,handler,methods in (
    ("/status",media.status,["GET"]),("/jobs",media.jobs,["GET"]),
    ("/jobs/{jid}/pause",media.pause,["POST"]),("/jobs/{jid}/resume",media.resume_job,["POST"]),
    ("/jobs/{jid}",media.status_job,["GET"]),("/jobs/{jid}/cancel",media.cancel,["POST"]),
    ("/jobs/{jid}/pgn",media.pgn,["GET"]),("/jobs/{jid}/subtitles",media.subtitles,["GET"]),
    ("/online",media.start_online,["POST"]),("/online/{jid}",media.online_status,["GET"]),
):
    router.add_api_route(url,handler,methods=methods)
