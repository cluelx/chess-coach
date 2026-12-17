"""桌面模式控制接口：版本信息、CodeBuddy SDK 安装、模型独立更新/回滚。

由 Electron 主进程在带本机 token 的情况下调用；非桌面模式不注册此路由。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import desktop_sdk, model_manager, paths

router = APIRouter(prefix="/api/desktop")


@router.get("/info")
def info():
    return {
        "app": "chess-coach",
        "version": paths.app_version(),
        "desktop": paths.is_desktop(),
        "platform": sys.platform,
        "edition": paths.edition(),
        "capabilities": {"chat": "codebuddy_sdk", "agent_tools": True,
                         "new_video_tutorial": paths.has_video_pipeline(), "local_video_to_pgn": paths.has_video_pipeline(),
                         "local_board_recognition": True, "tutorial_playback": True},
        "model": model_manager.status(),
        "data_dir": str(paths.data_root()),
        "models_dir": str(paths.models_dir()),
        "knowledge_dir": str(paths.knowledge_dir()),
        "database": str(paths.database_path()),
        "update_repo": paths.update_repo(),
    }


@router.get("/codebuddy/status")
def sdk_status(refresh: bool = False):
    return desktop_sdk.status(refresh=refresh)


class CodeBuddyConfig(BaseModel):
    region: Literal["cn", "intl"] | None = None
    directory: str | None = Field(default=None, min_length=1, max_length=4096)
    auto: bool = False


@router.post("/codebuddy/config")
async def configure_codebuddy(body: CodeBuddyConfig):
    import asyncio
    from . import coach_auth
    if sum((body.region is not None, body.directory is not None, body.auto)) != 1:
        raise HTTPException(400, "每次只能更改一项 SDK 设置。")
    if not coach_auth.changing_sdk_allowed():
        raise HTTPException(409, "请等待教练或授权完成后再更改 CodeBuddy 设置。")
    try:
        previous = desktop_sdk.selected_region()
        result = await asyncio.to_thread(desktop_sdk.configure, body.region, body.directory, body.auto)
        if previous != result["region"]:
            coach_auth.reset_state()
        return result
    except desktop_sdk.Unavailable as exc:
        raise HTTPException(400, str(exc)) from exc


class InstallIn(BaseModel):
    source: str | None = Field(default=None, min_length=1, max_length=4096)


@router.post("/codebuddy/install")
def install_codebuddy(body: InstallIn):
    """Renderer cannot choose a local path or a URL; only the main process may POST."""
    try:
        desktop_sdk.install(Path(body.source) if body.source else None)
        return desktop_sdk.status()
    except desktop_sdk.Unavailable as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "未能安装，请检查网络或从官方 PyPI 下载指定版本后选择本地文件。") from exc


@router.get("/model/status")
def model_status():
    return model_manager.status()


@router.post("/model/check")
def model_check():
    return model_manager.check_latest()


class ConfirmedUpdate(BaseModel):
    tag: str = Field(pattern=r"^fenshot-v[0-9]+\.[0-9]+\.[0-9]+$")
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


@router.post("/model/update")
def model_update(body: ConfirmedUpdate):
    try:
        return model_manager.update_from_github(tag=body.tag, sha256=body.sha256)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surface download/network failures to desktop UI
        raise HTTPException(502, str(exc)) from exc


@router.post("/model/rollback")
def model_rollback():
    try:
        return model_manager.rollback()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, str(exc)) from exc
