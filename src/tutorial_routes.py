"""Tutorial page routes: deterministic subtitle/graph alignment rendered as HTML.

These endpoints never ask a model for markup. The page template lives in
web/tutorial/ and the dataset is built by src/tutorial_page.py.
"""
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter()

INTAKE_RE = re.compile(r"[a-f0-9]{24}")
SHA_RE = re.compile(r"[a-f0-9]{64}")


def media_path(intake_id):
    """Resolve the archive's safe media basename only; never serve arbitrary paths."""
    import json
    from pathlib import Path
    from . import paths
    if not INTAKE_RE.fullmatch(intake_id):
        return None
    root=paths.data_root()/"video-intake"
    directory=root/intake_id
    metadata=directory/"media.json"
    try:
        if directory.is_symlink() or directory.resolve().parent!=root.resolve() or metadata.is_symlink():
            return None
        with metadata.open("rb") as f:
            media=json.loads(f.read(256*1024+1))
        name=media.get("file","")
        if not isinstance(name,str) or Path(name).name!=name or Path(name).suffix.lower() not in {
                ".mp4",".webm",".mkv",".flv",".mov",".avi",".m4v"}:
            return None
        p=directory/name
        return p if p.is_file() and not p.is_symlink() and p.resolve().parent==directory.resolve() else None
    except (OSError,ValueError,AttributeError):
        return None


@router.get("/tutorial/{intake_id}/media")
def serve_media(intake_id:str):
    p=media_path(intake_id)
    if not p:
        raise HTTPException(404,"本地视频未保留。")
    from . import db
    if db.one("SELECT source_id FROM learning_deleted_tutorial WHERE source_id=?",(intake_id,)):
        raise HTTPException(404)
    from mimetypes import guess_type
    return FileResponse(p,media_type=guess_type(p.name)[0] or "application/octet-stream",
                        headers={"Cache-Control":"private, no-store"})


@router.get("/tutorial/{intake_id}", response_class=HTMLResponse)
def tutorial_page(intake_id: str):
    if not INTAKE_RE.fullmatch(intake_id):
        raise HTTPException(404)
    from . import db
    if db.one('SELECT source_id FROM learning_deleted_tutorial WHERE source_id=?',(intake_id,)):
        raise HTTPException(404,'教程已删除；原始下载与识谱产物保留，可确认后重新生成。')
    from .tutorial_page import PAGES, ensure_page, render_page
    if not (PAGES / intake_id / "meta.json").is_file():
        # Building is deterministic and sub-second, so a direct visit composes the page too.
        try:
            ensure_page(intake_id)
        except FileNotFoundError as exc:
            raise HTTPException(404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(409, detail=str(exc))
    html = render_page(intake_id)
    if html is None:
        raise HTTPException(404)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@router.get("/api/sdk/video-parses/{media_sha256}/review")
def parse_review(media_sha256: str):
    """Expose the parser's own review.html, which was previously a bare filesystem path."""
    if not SHA_RE.fullmatch(media_sha256):
        raise HTTPException(404)
    from .tutorial_align import PARSE_DIR
    path = PARSE_DIR / media_sha256 / "result" / "review.html"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="text/html")
