"""Long-running parser adapter. Source and packaged runs use the same parser worker."""
import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

from . import paths, runtime
from .video_intake import CACHE, digest
from .video_diagnostics import VideoFailure, report

async def run_parser(video, output, progress=lambda *a, **k: None):
    video, output = Path(video).resolve(), Path(output).resolve()
    if not paths.has_video_pipeline():
        raise RuntimeError("当前环境缺少视频识谱组件。")
    # The same Python (or frozen sidecar) owns both probe and parse. The
    # external developer root is selected by setup_parser, not a second venv.
    command = runtime.worker_command("video-parser", "parse", "--source", str(video), "--json")
    cwd = paths.app_root()
    command+=['--resume-run',str(output)] if (output/'manifest.json').is_file() else ['--output',str(output)]
    output.parent.mkdir(parents=True,exist_ok=True)
    progress('status',text='正在识别画面并构建棋谱树')
    proc=await asyncio.create_subprocess_exec(*command,cwd=str(cwd),env={**os.environ,'PYTHONIOENCODING':'utf-8'},
        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    try:
        async with asyncio.timeout(5400):
            raw,err=await proc.communicate()
        if proc.returncode:
            lines=raw.decode('utf8',errors='replace').strip().splitlines()
            try:
                error = json.loads(lines[-1])
                detail = error.get("failure", {})
                exc = VideoFailure(detail.get("code", "parse_failed"), detail.get("diagnostic") or error.get("error", ""))
            except (IndexError, ValueError, AttributeError):
                exc = VideoFailure("parse_failed")
            report(exc, worker="video-parser", exit_code=proc.returncode,
                   stderr=err.decode("utf-8", errors="replace"))
            raise exc
        result=json.loads(raw.decode('utf8').strip().splitlines()[-1])
        if result.get('status') not in ('completed','completed_with_pending'):
            exc = VideoFailure("parse_failed", result.get("error") or "Parser did not produce an exportable result")
            report(exc, worker="video-parser", exit_code=proc.returncode)
            raise exc
        graph=json.loads((output/'result'/'graph.json').read_text(encoding='utf8'))
        return result,graph
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def parse_video(artifact_id,progress):
    if not re.fullmatch('[a-f0-9]{24}',artifact_id):raise ValueError('无效媒体产物ID')
    folder=CACHE/artifact_id
    media=json.loads((folder/'media.json').read_text(encoding='utf8'))
    if media.get('media_completeness',{}).get('status')!='duration_verified':
        raise ValueError('媒体完整性未通过')
    filename=media.get('file','')
    if not isinstance(filename,str) or filename!=Path(filename).name or Path(filename).suffix.lower() not in ('.mp4','.mkv','.webm','.flv'):
        raise ValueError('媒体文件名无效')
    video=folder/filename
    if video.is_symlink() or not video.is_file() or await asyncio.to_thread(digest,video)!=media['sha256']:
        raise ValueError('媒体指纹不一致')
    output=paths.data_root()/'video-parses'/media['sha256']
    result,graph=await run_parser(video,output,progress)
    return {'artifact_id':artifact_id,'source_url':media['source_url'],'video_id':media['video_id'],'part':media['part'],
            'media_sha256':media['sha256'],'status':result['status'],'summary':graph['summary'],
            'pending_reviews':result.get('pending_reviews',[]),'preview_nodes':graph['nodes'][:8],
            'preview_moves':[n for n in graph['nodes'] if n.get('parent') is not None][:8],
            'artifacts':{k:str(output/'result'/v) for k,v in {'graph':'graph.json','pgn':'all.pgn','review':'review.html'}.items()},
            'note':'保留孤立子树和推断来源；completed_with_pending需要审核，不代表识谱全部正确'}
