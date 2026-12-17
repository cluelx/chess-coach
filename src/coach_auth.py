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

from . import paths, runtime

router = APIRouter(prefix="/api/coach-v1/auth")
TIMEOUT = 300
_AUTH_HOSTS = {
    "cn": frozenset({"copilot.tencent.com", "codebuddy.cn", "www.codebuddy.cn", "workbuddy.cn",
                      "www.workbuddy.cn", "wb.tencentbuddy.com", "cloud.tencent.com",
                      "console.cloud.tencent.com", "login.cloud.tencent.com"}),
    "intl": frozenset({"codebuddy.ai", "www.codebuddy.ai", "workbuddy.ai", "www.workbuddy.ai",
                        "www.tencentcloud.com", "console.tencentcloud.com"}),
}
TASK = None
STATE = {"status": "unknown", "message": "授权状态将在真实请求时确认。"}


def _reported():
    if paths.is_desktop():
        from . import desktop_sdk
        return {**STATE, "region": desktop_sdk.selected_region()}
    return dict(STATE)


def changing_sdk_allowed():
    from .coach_agent import ACTIVE
    from .sdk_chat import ACTIVE_RUNS
    return not (TASK is not None and not TASK.done() or ACTIVE or ACTIVE_RUNS)


def reset_state():
    STATE.clear()
    STATE.update(status="unknown", message="授权状态将在真实请求时确认。")


def valid_auth_url(url, region=None):
    try:
        u = urlsplit(url)
        if u.scheme != "https" or not u.hostname or u.username is not None or u.password is not None:
            return False
        return region is None or u.port in (None, 443) and u.hostname in _AUTH_HOSTS.get(region, ())
    except ValueError:
        return False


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
    if paths.is_desktop():
        from . import desktop_sdk
        if not (await asyncio.to_thread(desktop_sdk.status))["ready"]:
            return {"status": "sdk_required", "message": "请在设置中获取或选择 CodeBuddy SDK。",
                    "region": desktop_sdk.selected_region()}
    return _reported()


class Start(BaseModel):
    confirmed: bool = False
    reset: bool = False


def check_origin(request):
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "请从本机应用页面启动授权")


@router.post("/start")
async def start(body: Start, request: Request):
    global TASK
    check_origin(request)
    if paths.is_desktop():
        from . import desktop_sdk
        if not (await asyncio.to_thread(desktop_sdk.status))["ready"]:
            raise HTTPException(503, "请先在设置中获取 CodeBuddy SDK。")
    if not body.confirmed:
        raise HTTPException(400, "重新授权会更新本机 SDK/CLI 登录，需要用户确认")
    if TASK is not None and not TASK.done():
        return _reported()
    if not changing_sdk_allowed():
        raise HTTPException(409, "请先停止正在运行的 Agent，再重新授权")
    STATE.clear()
    STATE.update(status="starting", message="正在启动授权…")
    region = desktop_sdk.selected_region() if paths.is_desktop() else None
    TASK = asyncio.create_task(_authorize(body.reset, region) if region else _authorize())
    return _reported()


async def _authorize(reset=False, region=None):
    process = None
    try:
        # Isolate the CLI tree: SDK 0.3.303 does not close its transport on
        # cancellation during authenticate() before it has returned an AuthFlow.
        process = await asyncio.create_subprocess_exec(
            *runtime.worker_command("coach-auth", *(["--reset"] if reset else []),
                                    *([f"--region={region}"] if region else [])),
            cwd=str(paths.app_root()),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0)
        async with asyncio.timeout(TIMEOUT):
            completed = False
            while line := await process.stdout.readline():
                item = json.loads(line)
                if item["type"] == "url":
                    url = item["url"]
                    if not valid_auth_url(url, region):
                        raise ValueError("返回的授权网址与所选 CodeBuddy 登录地区不一致。")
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
        message = "授权超时，请重新授权。" if isinstance(exc, TimeoutError) else (
            "返回的授权网址与所选地区不一致。请检查设置后重试。" if isinstance(exc, ValueError)
            else "授权未完成，请检查网络后重试。")
        STATE.update(status="failed", message=message)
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
    return _reported()
