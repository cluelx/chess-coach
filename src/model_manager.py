"""FENShot 模型版本管理（独立于软件版本）。

职责：读取本地 current/previous 版本、检查 GitHub 模型 Release、按 manifest 校验
软件/运行时/预处理兼容性、下载到临时目录、SHA256 校验、独立进程 ONNX 冒烟、
原子切换并保留旧版本，支持失败自动恢复与手动回滚。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import paths, runtime

MODEL_NAME = "fenshot"
MODEL_FILE = "chess-tiles-v2.onnx"
TAG_PREFIX = "fenshot-v"
MAX_MODEL_BYTES = 256 * 1024 * 1024
REQUIRED_MANIFEST_KEYS = (
    "model_name",
    "model_version",
    "model_file",
    "sha256",
    "runtime",
    "runtime_version",
    "preprocess_version",
    "postprocess_version",
    "min_app_version",
)

_install_lock = threading.RLock()

# 与内置识图代码兼容的预处理/后处理版本；软件只接受自己认识的版本。
PREPROCESS_VERSION = "fenshot-tiles-1.0.0"
POSTPROCESS_VERSION = "fenshot-detect-py-1.0.0"


def _model_root() -> Path:
    return paths.models_dir() / MODEL_NAME


def current_dir() -> Path:
    return _model_root() / "current"


def previous_dir() -> Path:
    return _model_root() / "previous"


def _bundled_dir() -> Path:
    return paths.bundled_models_dir() / MODEL_NAME / "current"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_version(value: str) -> tuple[int, ...]:
    text = str(value or "").strip().lstrip("vV")
    core = text.split("-", 1)[0]
    parts: list[int] = []
    for piece in core.split(".")[:3]:
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def _runtime_installed() -> str | None:
    try:
        from importlib.metadata import version

        return version("onnxruntime")
    except Exception:
        try:
            import onnxruntime as ort

            return getattr(ort, "__version__", None)
        except Exception:
            return None


def _spec_allows(spec: str, current: str | None) -> bool:
    """支持 >= <= > < == 逗号组合的最小版本约束检查。"""
    if not current:
        return False
    current_tuple = _parse_version(current)
    for clause in str(spec or "").split(","):
        clause = clause.strip()
        if not clause:
            continue
        for operator in (">=", "<=", "==", ">", "<"):
            if clause.startswith(operator):
                bound = _parse_version(clause[len(operator):].strip())
                if operator == ">=" and not current_tuple >= bound:
                    return False
                if operator == "<=" and not current_tuple <= bound:
                    return False
                if operator == ">" and not current_tuple > bound:
                    return False
                if operator == "<" and not current_tuple < bound:
                    return False
                if operator == "==" and not current_tuple == bound:
                    return False
                break
        else:
            return False
    return True


def validate_manifest(manifest: dict, app_version: str | None = None) -> tuple[bool, str]:
    if not isinstance(manifest, dict):
        return False, "manifest 格式无效"
    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in manifest]
    if missing:
        return False, "manifest 缺少字段：" + ", ".join(missing)
    if manifest["model_name"] != MODEL_NAME:
        return False, f"模型名称不匹配：{manifest['model_name']}"
    if not isinstance(manifest["model_version"], str) or not manifest["model_version"]:
        return False, "model_version 无效"
    model_file = str(manifest["model_file"])
    if model_file != Path(model_file).name or not model_file:
        return False, "model_file 必须是文件名"
    sha = str(manifest["sha256"]).strip().lower()
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        return False, "sha256 格式无效"
    if manifest["runtime"] != "onnxruntime":
        return False, f"不支持的推理运行时：{manifest['runtime']}"
    if not _spec_allows(str(manifest["runtime_version"]), _runtime_installed()):
        return False, (
            f"模型需要 onnxruntime {manifest['runtime_version']}，"
            f"当前为 {_runtime_installed() or '未安装'}"
        )
    if manifest.get("preprocess_version") != PREPROCESS_VERSION:
        return False, f"预处理版本不兼容：{manifest.get('preprocess_version')}"
    if manifest.get("postprocess_version") != POSTPROCESS_VERSION:
        return False, f"后处理版本不兼容：{manifest.get('postprocess_version')}"
    current_app = app_version or paths.app_version()
    min_app = str(manifest.get("min_app_version") or "0.0.0")
    if paths.is_semver_newer(min_app, current_app):
        return False, f"模型需要软件版本 >= {min_app}，当前为 {current_app}"
    return True, "ok"


def read_manifest(directory: Path) -> dict | None:
    manifest_path = Path(directory) / "manifest.json"
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _dir_info(directory: Path) -> dict | None:
    manifest = read_manifest(directory)
    if not manifest:
        return None
    model_file = directory / str(manifest.get("model_file") or MODEL_FILE)
    present = model_file.is_file()
    return {
        "dir": str(directory),
        "model_version": manifest.get("model_version"),
        "model_file": str(manifest.get("model_file") or MODEL_FILE),
        "sha256": manifest.get("sha256"),
        "min_app_version": manifest.get("min_app_version"),
        "preprocess_version": manifest.get("preprocess_version"),
        "postprocess_version": manifest.get("postprocess_version"),
        "runtime_version": manifest.get("runtime_version"),
        "integrity": present and _sha256(model_file) == str(manifest.get("sha256", "")).lower(),
        "path": str(model_file) if present else None,
    }


def ensure_seeded() -> dict:
    """首次启动把随包模型复制到用户数据目录（已有模型永不覆盖）。"""
    with _install_lock:
        if (current_dir() / MODEL_FILE).is_file() and read_manifest(current_dir()):
            return status()
        bundled = _bundled_dir()
        if bundled.is_dir() and bundled.resolve() != current_dir().resolve():
            _model_root().mkdir(parents=True, exist_ok=True)
            staging = _model_root() / f".seed-{uuid.uuid4().hex[:8]}"
            try:
                shutil.copytree(bundled, staging)
                if current_dir().exists():
                    shutil.rmtree(current_dir())
                staging.rename(current_dir())
            finally:
                if staging.exists():
                    shutil.rmtree(staging, ignore_errors=True)
        return status()


def status() -> dict:
    current = _dir_info(current_dir())
    previous = _dir_info(previous_dir())
    compatible = True
    reason = "ok"
    manifest = read_manifest(current_dir()) if current else None
    if manifest:
        compatible, reason = validate_manifest(manifest)
    return {
        "model_name": MODEL_NAME,
        "app_version": paths.app_version(),
        "runtime": "onnxruntime",
        "runtime_version": _runtime_installed(),
        "models_dir": str(_model_root()),
        "installed": bool(current and current.get("path")),
        "current": current,
        "previous": previous,
        "compatible": compatible,
        "reason": reason,
    }


def smoke_test(model_file: str | os.PathLike) -> tuple[bool, str]:
    """最小 ONNX 加载 + 推理冒烟；独立进程调用，坏模型不影响主服务。"""
    try:
        import numpy as np
        import onnxruntime as ort

        path = Path(model_file)
        if not path.is_file():
            return False, "模型文件不存在"
        session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        inputs = session.get_inputs()
        if not inputs:
            return False, "模型没有输入"
        name = inputs[0].name
        outputs = session.run(None, {name: np.full((64, 1024), 0.5, dtype=np.float32)})
        probabilities = np.asarray(outputs[0])
        if probabilities.shape != (64, 13):
            return False, f"输出形状异常：{probabilities.shape}"
        if not np.isfinite(probabilities).all():
            return False, "输出包含非有限值"
        labels = np.array(list("1KQRBNPkqrbnp"))
        pred = labels[probabilities.argmax(axis=1)]
        if not set(pred.tolist()) <= set("1KQRBNPkqrbnp"):
            return False, "输出标签异常"
        return True, f"ok shape={probabilities.shape} empty_ratio={(pred == '1').mean():.2f}"
    except Exception as exc:  # noqa: BLE001 - report any load/runtime error
        return False, f"{type(exc).__name__}: {exc}"


def _api_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"chess-coach/{paths.app_version()}",
    }
    token = os.environ.get("CHESS_COACH_GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _releases_url() -> str:
    override = os.environ.get("CHESS_COACH_MODEL_RELEASES_URL")
    if override:
        return override
    return f"https://api.github.com/repos/{paths.update_repo()}/releases?per_page=50"


def _fetch_json(url: str, timeout: float = 15) -> object:
    request = urllib.request.Request(url, headers=_api_headers())
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(4 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


def _pick_latest(releases: list[dict]) -> dict | None:
    best: tuple[tuple[int, ...], dict] | None = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = str(release.get("tag_name") or "")
        if not tag.startswith(TAG_PREFIX):
            continue
        key = _parse_version(tag[len(TAG_PREFIX):])
        if best is None or key > best[0]:
            best = (key, release)
    return best[1] if best else None


def _asset(assets: list[dict], name: str) -> dict | None:
    for asset in assets:
        if isinstance(asset, dict) and asset.get("name") == name:
            return asset
    return None


def check_latest(timeout: float = 15) -> dict:
    """检查模型 Release 是否有兼容的新版本。网络异常返回 ok=False，不影响本地模型。"""
    result: dict = {
        "ok": False,
        "update_available": False,
        "current_version": (read_manifest(current_dir()) or {}).get("model_version"),
        "latest": None,
        "reason": "",
        "checked_at": time.time(),
        "repository": paths.update_repo(),
    }
    try:
        releases = _fetch_json(_releases_url(), timeout=timeout)
        if not isinstance(releases, list):
            raise ValueError("Release 列表格式无效")
    except Exception as exc:  # noqa: BLE001 - offline is a normal state
        result["reason"] = f"无法连接更新服务：{type(exc).__name__}: {exc}"
        return result
    release = _pick_latest(releases)
    if release is None:
        result["ok"] = True
        result["reason"] = "没有可用的模型发布"
        return result
    tag = str(release.get("tag_name"))
    assets = release.get("assets") or []
    manifest_asset = _asset(assets, "manifest.json")
    checksums_asset = _asset(assets, "SHA256SUMS")
    latest = {
        "tag": tag,
        "release_name": release.get("name"),
        "published_at": release.get("published_at"),
        "manifest": None,
        "assets": {},
    }
    result["latest"] = latest
    if not manifest_asset or not manifest_asset.get("browser_download_url"):
        result["reason"] = "模型 Release 缺少 manifest.json"
        return result
    try:
        manifest = _fetch_json(str(manifest_asset["browser_download_url"]), timeout=timeout)
        if not isinstance(manifest, dict):
            raise ValueError("manifest 格式无效")
    except Exception as exc:  # noqa: BLE001
        result["reason"] = f"读取模型 manifest 失败：{exc}"
        return result
    latest["manifest"] = manifest
    model_asset = _asset(assets, str(manifest.get("model_file") or ""))
    latest["assets"] = {
        "manifest": manifest_asset.get("browser_download_url"),
        "model": model_asset.get("browser_download_url") if model_asset else None,
        "checksums": checksums_asset.get("browser_download_url") if checksums_asset else None,
    }
    if not latest["assets"]["model"]:
        result["reason"] = "模型 Release 缺少权重文件"
        return result
    compatible, reason = validate_manifest(manifest)
    if not compatible:
        result["ok"] = True
        result["reason"] = reason
        return result
    current_version = result["current_version"]
    available = str(tag[len(TAG_PREFIX):])
    current_suffix = (
        str(current_version)[len(TAG_PREFIX):]
        if str(current_version).startswith(TAG_PREFIX)
        else str(current_version or "0.0.0")
    )
    if current_version and not paths.is_semver_newer(available, current_suffix):
        result["ok"] = True
        result["reason"] = "已是最新模型"
        return result
    result["ok"] = True
    result["update_available"] = True
    result["reason"] = "ok"
    return result


def _download(url: str, dest: Path, progress=None, expected_size: int | None = None) -> None:
    request = urllib.request.Request(url, headers=_api_headers())
    with urllib.request.urlopen(request, timeout=60) as response, dest.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or expected_size or 0)
        downloaded = 0
        while True:
            chunk = response.read(64 * 1024)
            if not chunk:
                break
            downloaded += len(chunk)
            if downloaded > MAX_MODEL_BYTES:
                raise ValueError("模型文件超过大小限制")
            handle.write(chunk)
            if progress:
                progress(downloaded, total)
    if total and downloaded != total:
        raise ValueError(f"下载不完整：{downloaded}/{total} 字节")


def _atomic_switch(staging_dir: Path) -> str | None:
    """staging → current，保留 current → previous；失败自动恢复。"""
    from .fenshot.recognize import release_predictor

    current = current_dir()
    previous = previous_dir()
    _model_root().mkdir(parents=True, exist_ok=True)
    previous_version = (read_manifest(current) or {}).get("model_version")
    release_predictor()
    if previous.exists():
        shutil.rmtree(previous)
    moved = False
    try:
        if current.exists():
            current.rename(previous)
            moved = True
        staging_dir.rename(current)
    except Exception:
        if moved and not current.exists() and previous.exists():
            previous.rename(current)
        raise
    release_predictor()
    return previous_version


def install_manifest(manifest: dict, model_url: str, progress=None) -> dict:
    """按 manifest 安装指定模型（独立于来源，便于测试与手动更新）。"""
    compatible, reason = validate_manifest(manifest)
    if not compatible:
        raise ValueError(reason)
    with _install_lock:
        _model_root().mkdir(parents=True, exist_ok=True)
        staging = _model_root() / f".staging-{uuid.uuid4().hex[:10]}"
        staging.mkdir(parents=True, exist_ok=True)
        try:
            model_file = staging / str(manifest["model_file"])
            _download(model_url, model_file, progress=progress, expected_size=manifest.get("size_bytes"))
            expected = str(manifest["sha256"]).strip().lower()
            actual = _sha256(model_file)
            if actual != expected:
                raise ValueError(f"SHA256 校验失败：期望 {expected}，实际 {actual}")
            (staging / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            # 独立短进程冒烟，避免坏模型/坏运行时拖垮主服务
            try:
                completed = subprocess.run(
                    runtime.worker_command("model-smoke", str(model_file)),
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                )
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"模型冒烟启动失败：{exc}") from exc
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "").strip()[-400:]
                raise ValueError(f"模型冒烟测试失败：{detail or '退出码 ' + str(completed.returncode)}")
            size_bytes = model_file.stat().st_size
            previous_version = _atomic_switch(staging)
            return {
                "updated": True,
                "model_name": MODEL_NAME,
                "model_version": manifest["model_version"],
                "sha256": expected,
                "size_bytes": size_bytes,
                "previous_version": previous_version,
                "status": status(),
            }
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)


def update_from_github(progress=None) -> dict:
    with _install_lock:
        info = check_latest()
        if not info["ok"]:
            raise RuntimeError(info["reason"] or "检查模型更新失败")
        if not info["update_available"]:
            return {"updated": False, "check": info, "status": status()}
        latest = info["latest"] or {}
        manifest = latest.get("manifest")
        url = (latest.get("assets") or {}).get("model")
        if not manifest or not url:
            raise RuntimeError(info["reason"] or "模型发布信息不完整")
        result = install_manifest(manifest, url, progress=progress)
        result["check"] = info
        return result


def rollback() -> dict:
    """切回上一个模型版本；旧的 current 保留为 previous，可再次回滚。"""
    from .fenshot.recognize import release_predictor

    with _install_lock:
        current = current_dir()
        previous = previous_dir()
        if not (previous / MODEL_FILE).is_file() or not read_manifest(previous):
            raise ValueError("没有可回滚的上一个模型版本")
        release_predictor()
        failed = _model_root() / f".rollback-{uuid.uuid4().hex[:10]}"
        try:
            if current.exists():
                current.rename(failed)
            previous.rename(current)
        except Exception:
            if not current.exists() and failed.exists():
                failed.rename(current)
            raise
        failed.rename(previous)
        release_predictor()
        return {"rolled_back": True, "status": status()}


def local_model_path() -> Path | None:
    """当前生效模型文件路径（供识图使用）。"""
    for directory in (current_dir(), previous_dir(), _bundled_dir()):
        manifest = read_manifest(directory)
        name = str((manifest or {}).get("model_file") or MODEL_FILE)
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None
