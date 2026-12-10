"""User-initiated SDK authorization. Never probes a model or exposes credentials."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

router = APIRouter(prefix="/api/coach-v1/auth")
TIMEOUT = 300
TASK = None
STATE = {"status": "unknown", "message": "授权状态将在真实请求时确认。"}


def required():
    if TASK is None or TASK.done():
        STATE.clear()
        STATE.update(status="auth_required", message="CodeBuddy 登录已失效，请点击重新授权。")


def verified():
    if TASK is None or TASK.done():
        STATE.clear()
        STATE.update(status="verified", message="最近一次模型请求授权有效。")


@router.get("")
async def status(response: Response):
    # Presence of cached credentials is deliberately not a remote auth check.
    response.headers["Cache-Control"] = "no-store"
    return dict(STATE)


class Start(BaseModel):
    confirmed: bool = False


def check_origin(request):
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "请从本机应用页面启动授权")


@router.post("/start")
async def start(body: Start, request: Request):
    global TASK
    check_origin(request)
    if not body.confirmed:
        raise HTTPException(400, "重新授权会更新本机 SDK/CLI 登录，需要用户确认")
    if TASK is not None and not TASK.done():
        return dict(STATE)
    from .coach_agent import ACTIVE
    from .sdk_chat import ACTIVE_RUNS
    if ACTIVE or ACTIVE_RUNS:
        raise HTTPException(409, "请先停止正在运行的 Agent，再重新授权")
    STATE.clear()
    STATE.update(status="starting", message="正在启动授权…")
    TASK = asyncio.create_task(_authorize())
    return dict(STATE)


async def _authorize():
    process = None
    try:
        # Isolate the CLI tree: SDK 0.3.303 does not close its transport on
        # cancellation during authenticate() before it has returned an AuthFlow.
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-B", "-X", "utf8", "-m", "src.coach_auth_worker",
            cwd=str(Path(__file__).resolve().parents[1]),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
        async with asyncio.timeout(TIMEOUT):
            completed = False
            while line := await process.stdout.readline():
                item = json.loads(line)
                if item["type"] == "url":
                    url = item["url"]
                    if urlsplit(url).scheme != "https" or not urlsplit(url).netloc:
                        raise RuntimeError("Invalid authorization URL")
                    STATE.update(status="waiting", message="请打开授权页面并完成登录。", auth_url=url)
                elif item["type"] == "done":
                    completed = True
                else:
                    raise RuntimeError("Authorization failed")
            if await process.wait() or not completed:
                raise RuntimeError("Authorization ended unexpectedly")
        STATE.clear()
        STATE.update(status="authorized", message="授权已完成。请重新发送问题；尚未调用模型验证。")
    except asyncio.CancelledError:
        STATE.clear()
        STATE.update(status="cancelled", message="授权已取消，可再次点击重新授权。")
        raise
    except Exception as exc:
        STATE.clear()
        STATE.update(status="failed", message="授权超时，请重新授权。" if isinstance(exc, TimeoutError) else "授权未完成，请重试或在终端登录。")
    finally:
        if process is not None and process.returncode is None:
            if os.name == "nt":
                killer = await asyncio.create_subprocess_exec("taskkill", "/PID", str(process.pid), "/T", "/F",
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                await killer.wait()
            else:
                process.kill()
            await process.wait()


async def shutdown():
    global TASK
    if TASK is not None:
        if not TASK.done():
            TASK.cancel()
        await asyncio.gather(TASK, return_exceptions=True)
        TASK = None


@router.post("/cancel")
async def cancel(request: Request):
    check_origin(request)
    await shutdown()
    return dict(STATE)
