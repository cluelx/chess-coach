"""FENShot 模型版本管理（独立于软件版本）。

职责：读取本地 current/previous 版本、检查 GitHub 模型 Release、按 manifest 校验
软件/运行时/预处理兼容性、下载到临时目录、SHA256 校验、独立进程 ONNX 冒烟、
原子切换并保留旧版本，支持失败自动恢复与手动回滚。
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import shutil
import re
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit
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
_switch_lock = threading.RLock()
_TAG = re.compile(r"fenshot-v[0-9]+\.[0-9]+\.[0-9]+")
_SLOT = re.compile(r"current|previous|version-[0-9a-f]{32}")
_GITHUB_TOKEN = os.environ.pop("CHESS_COACH_GITHUB_TOKEN", "") if paths.is_desktop() else ""


# 与内置识图代码兼容的预处理/后处理版本；软件只接受自己认识的版本。
PREPROCESS_VERSION = "fenshot-tiles-1.0.0"
POSTPROCESS_VERSION = "fenshot-detect-py-1.0.0"


def _model_root() -> Path:
    return paths.models_dir() / MODEL_NAME


@contextmanager
def _writer():
    """Serialize mutators across sidecar processes as well as HTTP threads."""
    with _install_lock:
        root = _model_root()
        root.mkdir(parents=True, exist_ok=True)
        with (root / ".install.lock").open("a+b") as handle:
            if os.name == "nt":
                import msvcrt

                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Closing the descriptor always releases the kernel lock, even on crash.
            yield


def _slots() -> tuple[Path, Path]:
    root = _model_root()
    try:
        state = json.loads((root / "active.json").read_text(encoding="utf8"))
        names = (state["current"], state["previous"])
        if names[0] == names[1] or not all(isinstance(n, str) and _SLOT.fullmatch(n) for n in names):
            raise ValueError("无效的模型版本指针")
        return root / names[0], root / names[1]
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        # Legacy layout remains readable without an in-place migration.
        return root / "current", root / "previous"


def current_dir() -> Path:
    return _slots()[0]


def previous_dir() -> Path:
    return _slots()[1]


def _commit_slots(current: Path, previous: Path) -> None:
    from .fenshot.recognize import release_predictor

    root = _model_root()
    tmp = root / (".active-" + uuid.uuid4().hex)
    try:
        with tmp.open("x", encoding="utf8") as handle:
            json.dump({"current": current.name, "previous": previous.name}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        release_predictor()
        os.replace(tmp, root / "active.json")
    finally:
        tmp.unlink(missing_ok=True)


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
    if not _TAG.fullmatch(str(manifest["model_version"])) or manifest.get("release_tag") != manifest["model_version"]:
        return False, "模型版本或 release_tag 无效"
    if manifest.get("schema_version") != 1 or manifest["model_file"] != MODEL_FILE:
        return False, "不支持的文件名或清单版本"
    if type(manifest.get("size_bytes")) is not int or not 0 < manifest["size_bytes"] <= MAX_MODEL_BYTES:
        return False, "模型大小无效"
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(manifest["min_app_version"])):
        return False, "最低应用版本无效"
    if not all(re.fullmatch(r"(>=|<=|==|>|<)[0-9]+(?:\.[0-9]+){0,2}", c.strip())
               for c in str(manifest["runtime_version"]).split(",")):
        return False, "运行时版本范围无效"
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
    model_file = directory / MODEL_FILE
    present = (manifest.get("model_file") == MODEL_FILE and model_file.is_file()
               and not model_file.is_symlink() and not directory.is_symlink()
               and model_file.stat().st_size == manifest.get("size_bytes")
               and model_file.stat().st_size <= MAX_MODEL_BYTES)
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


def _usable(directory: Path) -> bool:
    info = _dir_info(directory)
    return bool(info and info["integrity"] and validate_manifest(read_manifest(directory))[0])


def ensure_seeded() -> dict:
    """Never overwrite a user's existing directory, even if its files are corrupt."""
    with _writer(), _switch_lock:
        current, previous = _slots()
        if not _usable(current):
            if _usable(previous):
                _commit_slots(previous, current)
            elif _bundled_dir().resolve() != current.resolve() and _usable(_bundled_dir()):
                _model_root().mkdir(parents=True, exist_ok=True)
                stage = _model_root() / (".seed-" + uuid.uuid4().hex)
                try:
                    shutil.copytree(_bundled_dir(), stage)
                    if not _usable(stage):
                        raise ValueError("种子模型校验失败")
                    _atomic_switch(stage)
                finally:
                    if stage.exists():
                        shutil.rmtree(stage, ignore_errors=True)
        return status()


def status() -> dict:
    with _switch_lock:
        return _status()


def _status() -> dict:
    current = _dir_info(current_dir())
    previous = _dir_info(previous_dir())
    compatible = False
    reason = "当前模型缺失或校验失败"
    manifest = read_manifest(current_dir()) if current else None
    if manifest and current["integrity"]:
        compatible, reason = validate_manifest(manifest)
    return {
        "model_name": MODEL_NAME,
        "app_version": paths.app_version(),
        "runtime": "onnxruntime",
        "runtime_version": _runtime_installed(),
        "models_dir": str(_model_root()),
        "installed": bool(current and current["integrity"]),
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


_GITHUB_HOSTS = {"github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com", "github-releases.githubusercontent.com"}


def _releases_url() -> str:
    return os.getenv("CHESS_COACH_MODEL_RELEASES_URL") or (
        f"https://api.github.com/repos/{paths.update_repo()}/releases?per_page=50"
    )


def _validate_url(url: str) -> None:
    parts = urlsplit(url)
    trusted = _GITHUB_HOSTS | {urlsplit(_releases_url()).hostname}
    if (parts.scheme != "https" or not parts.hostname or parts.hostname not in trusted
            or parts.username is not None or parts.port not in (None, 443)
            or parts.fragment or "\\" in url or any(ord(c) < 32 for c in url)):
        raise ValueError("模型下载地址不是受信任的 HTTPS 来源")


class _ModelRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_url(newurl)
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected:
            redirected.remove_header("Authorization")
        return redirected


def _open(url: str, timeout: float):
    _validate_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": f"chess-coach/{paths.app_version()}"})
    token = _GITHUB_TOKEN or os.getenv("CHESS_COACH_GITHUB_TOKEN")
    if urlsplit(url).hostname == "api.github.com":
        request.add_header("Accept", "application/vnd.github+json")
        if token:
            request.add_unredirected_header("Authorization", f"Bearer {token}")
    return urllib.request.build_opener(_ModelRedirect()).open(request, timeout=timeout)


def _fetch_json(url: str, timeout: float = 15, limit: int = 4 * 1024 * 1024) -> object:
    with _open(url, timeout) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("更新元数据超出上限")
    return json.loads(raw.decode("utf-8"))


def _releases(timeout: float):
    parts = urlsplit(_releases_url())
    params = dict(parse_qsl(parts.query))
    size = min(100, max(1, int(params.get("per_page", 50))))
    seen = set()
    for page in range(1, 21):
        params.update(page=page, per_page=size)
        url = urlunsplit(parts._replace(query=urlencode(params)))
        batch = _fetch_json(url, timeout)
        if not isinstance(batch, list):
            raise ValueError("Release 列表格式无效")
        new = False
        for release in batch:
            if not isinstance(release, dict):
                continue
            tag = str(release.get("tag_name", ""))
            if tag in seen or release.get("draft"):
                continue
            seen.add(tag)
            new = True
            if _TAG.fullmatch(tag):
                yield release
        if len(batch) < size or not new:
            break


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
        releases = sorted(_releases(timeout), reverse=True,
                          key=lambda r: _parse_version(r["tag_name"][len(TAG_PREFIX):]))
        for release in releases:
            tag = release["tag_name"]
            assets = release.get("assets") or []
            metadata = _asset(assets, "manifest.json")
            model = _asset(assets, MODEL_FILE)
            if not metadata or not model:
                result["reason"] = "模型 Release 缺少必要资产"
                continue
            manifest_url = metadata.get("browser_download_url") or ""
            model_url = model.get("browser_download_url") or ""
            _validate_url(manifest_url)
            _validate_url(model_url)
            manifest = _fetch_json(manifest_url, timeout, limit=65536)
            compatible, reason = validate_manifest(manifest)
            if not compatible or manifest["release_tag"] != tag:
                result["reason"] = reason if not compatible else "模型版本与 Release tag 不一致"
                continue
            result["latest"] = {
                "tag": tag, "release_name": release.get("name"), "published_at": release.get("published_at"),
                "manifest": manifest, "assets": {"manifest": manifest_url, "model": model_url},
            }
            break
        else:
            result["ok"] = True
            result["reason"] = result["reason"] or "没有可用的模型发布"
            return result
    except Exception as exc:
        result["reason"] = f"无法读取模型更新：{type(exc).__name__}"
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
    with _open(url, 60) as response, dest.open("xb") as handle:
        total = int(response.headers.get("Content-Length") or expected_size or 0)
        if total > MAX_MODEL_BYTES or (expected_size and expected_size != total):
            raise ValueError("下载大小与模型清单不符")
        downloaded = 0
        while True:
            chunk = response.read(64 * 1024)
            if not chunk:
                break
            downloaded += len(chunk)
            if downloaded > (expected_size or MAX_MODEL_BYTES):
                raise ValueError("模型文件超过大小限制")
            handle.write(chunk)
            if progress:
                progress(downloaded, total)
    if total and downloaded != total:
        raise ValueError(f"下载不完整：{downloaded}/{total} 字节")


def _atomic_switch(staging_dir: Path) -> str | None:
    """One file replacement commits BOTH slots. A failed replacement never
    removes either old version, including across a crash or interrupted rollback.
    """
    with _switch_lock:
        current, previous = _slots()
        version = (read_manifest(current) or {}).get("model_version")
        target = _model_root() / ("version-" + uuid.uuid4().hex)
        fallback = current if _usable(current) else previous
        staging_dir.rename(target)
        try:
            _commit_slots(target, fallback)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise
        if previous != fallback and previous.name.startswith("version-") and _usable(previous):
            shutil.rmtree(previous, ignore_errors=True)
        return version


def install_manifest(manifest: dict, model_url: str, progress=None) -> dict:
    """按 manifest 安装指定模型（独立于来源，便于测试与手动更新）。"""
    compatible, reason = validate_manifest(manifest)
    if not compatible:
        raise ValueError(reason)
    with _writer():
        current = (read_manifest(current_dir()) or {}).get("model_version", "")
        if (_usable(current_dir()) and _parse_version(str(current)[len(TAG_PREFIX):]) >=
                _parse_version(manifest["model_version"][len(TAG_PREFIX):])):
            raise ValueError("新版本必须高于当前模型版本；如需回退请使用回滚")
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


def update_from_github(progress=None, *, tag: str, sha256: str) -> dict:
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
        if tag != latest["tag"] or sha256 != manifest["sha256"]:
            raise ValueError("模型发布信息已变化，请重新检查并确认")
        result = install_manifest(manifest, url, progress=progress)
        result["check"] = info
        return result


def rollback() -> dict:
    """Switch both immutable paths at once; reject damaged rollback targets."""
    with _writer(), _switch_lock:
        current, previous = _slots()
        if not _usable(previous):
            raise ValueError("没有通过校验的上一个模型版本")
        _commit_slots(previous, current)
        return {"rolled_back": True, "status": status()}


def local_model_path() -> Path | None:
    """当前生效模型文件路径（供识图使用）。"""
    with _switch_lock:
        for directory in (*_slots(), _bundled_dir()):
            if _usable(directory):
                return directory / MODEL_FILE
        return None


def active_predictor():
    from .fenshot.recognize import get_predictor

    with _switch_lock:
        resolved = local_model_path()
        if resolved is None:
            raise FileNotFoundError("未找到通过完整性校验的 FENShot 模型")
        return get_predictor(resolved)
