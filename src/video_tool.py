"""Async subprocess adapter for the deterministic video intake pipeline."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path


async def acquire_video(url, progress):
    from .video_intake import canonical_url
    url = canonical_url(url)
    process = await asyncio.create_subprocess_exec(
        sys.executable, '-u', '-X', 'utf8', '-m', 'src.video_intake', url,
        cwd=str(Path(__file__).resolve().parents[1]),
        env={**os.environ, 'PYTHONIOENCODING':'utf-8'},
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        limit=64*1024*1024,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0)
    result = None
    try:
        async with asyncio.timeout(7200):
            async for line in process.stdout:
                event = json.loads(line.decode('utf-8'))
                kind = event.pop('type')
                if kind == 'intake_result':
                    transcript = event['transcript']
                    result = {k:event[k] for k in ('id','media','cached')}
                    result['transcript'] = {k:v for k,v in transcript.items() if k != 'segments'}
                    result['transcript']['segments'] = [{k:v for k,v in row.items() if k != 'words'} for row in transcript['segments']]
                    result['artifacts'] = {kind:f"/api/sdk/video-artifacts/{event['id']}/{kind}" for kind in ('media','transcript')}
                elif kind == 'error':
                    raise RuntimeError(event.get('text','视频获取失败'))
                else:
                    progress(kind, **event)
            if await process.wait() != 0 or result is None:
                raise RuntimeError('视频获取进程未返回有效结果')
            return result
    finally:
        if process.returncode is None:
            if os.name == 'nt':
                killer = await asyncio.create_subprocess_exec('taskkill','/PID',str(process.pid),'/T','/F', stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                await killer.wait()
            else:
                process.kill()
            await process.wait()
