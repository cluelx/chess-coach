"""桌面模式控制接口：版本信息、凭据更新、模型独立更新/回滚。

由 Electron 主进程在带本机 token 的情况下调用；开发环境也可直接访问。
"""
from __future__ import annotations

import sys

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import learning, model_manager, paths

router = APIRouter(prefix="/api/desktop")


class SecretsIn(BaseModel):
    api_key: str | None = Field(default=None, max_length=500)
    brave_key: str | None = Field(default=None, max_length=500)


@router.get("/info")
def info():
    return {
        "app": "chess-coach",
        "version": paths.app_version(),
        "desktop": paths.is_desktop(),
        "platform": sys.platform,
        "model": model_manager.status(),
        "data_dir": str(paths.data_root()),
        "models_dir": str(paths.models_dir()),
        "knowledge_dir": str(paths.knowledge_dir()),
        "database": str(paths.database_path()),
        "update_repo": paths.update_repo(),
    }


@router.post("/secrets")
def update_secrets(body: SecretsIn):
    """更新内存中的密钥；持久化由 Electron safeStorage 负责，绝不写入 SQLite。"""
    if body.api_key is not None:
        learning.set_runtime_secret("api_key", body.api_key)
    if body.brave_key is not None:
        learning.set_runtime_secret("brave_key", body.brave_key)
    view = learning.settings_view()
    return {
        "ok": True,
        "has_api_key": view["has_api_key"],
        "has_brave_key": view["has_brave_key"],
    }


@router.get("/model/status")
def model_status():
    return model_manager.status()


@router.post("/model/check")
def model_check():
    return model_manager.check_latest()


@router.post("/model/update")
def model_update():
    try:
        return model_manager.update_from_github()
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
