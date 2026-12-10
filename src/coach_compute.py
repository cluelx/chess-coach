"""Bounded subprocess execution; cancellation stops the entire computation tree."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

COMPUTE_LIMIT=asyncio.Semaphore(1)


async def compute(payload,timeout=90):
    limiter=COMPUTE_LIMIT if payload.get("operation")=="game" else asyncio.Semaphore(1)
    async with limiter:
        process=await asyncio.create_subprocess_exec(sys.executable,"-B","-X","utf8","-m","src.coach_worker",
            cwd=str(Path(__file__).resolve().parents[1]),env={**os.environ,"PYTHONIOENCODING":"utf-8"},
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=="nt" else 0)
        try:
            async with asyncio.timeout(timeout):
                out,err=await process.communicate(json.dumps(payload).encode())
            if process.returncode:
                raise RuntimeError(err.decode("utf8",errors="replace")[-1000:])
            result=json.loads(out.decode("utf8"))
            if not result["ok"]:
                raise ValueError(result["error"])
            return result["result"]
        finally:
            if process.returncode is None:
                if os.name=="nt":
                    killer=await asyncio.create_subprocess_exec("taskkill","/PID",str(process.pid),"/T","/F",
                        stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                    await killer.wait()
                else:
                    process.kill()
                await process.wait()
