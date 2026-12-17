"""User-installed, pinned CodeBuddy Agent SDK runtime for the desktop test build.

Keep the upstream wheel intact. CPython imports only from the checked wheel;
only its one platform executable is materialized. Neither is redistributed.
"""
from __future__ import annotations

import asyncio
from contextlib import aclosing
from dataclasses import dataclass
from itertools import islice
from time import monotonic
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile

from . import codebuddy_discovery as discovery, paths
from .codebuddy_manifest import PY_FILES

VERSION = "0.3.303"
BASE = "https://files.pythonhosted.org/packages/"
# Source: https://pypi.org/pypi/codebuddy-agent-sdk/0.3.303/json .
# Runtime binary digests computed from these hash-verified upstream wheels.
ARTIFACTS = {
    ("win32", "amd64"): (
        "71/71/612016c8dd805e8a1abe265bb96e7b39920e224c18299623bb54e93f26e9/"
        "codebuddy_agent_sdk-0.3.303-py3-none-win_amd64.whl",
        74688976, "d979837aeecbc431c3bdd3298e25a05486de986ebda20f468f56dc65c5389fa7",
        "codebuddy-headless.exe", "74e4241e582b669e75b455f9f6db664f30d44d55364bfdf7e7e2919d91b892c9"),
    ("darwin", "arm64"): (
        "1d/01/4b027ed06ac2cb384ad728bb855161f2282add16e6d3b4ec4e37a25e08d4/"
        "codebuddy_agent_sdk-0.3.303-py3-none-macosx_11_0_arm64.whl",
        60890813, "647be5f00e8333c6077f2a0a1b597fe8086f2262db78c0b9d68039efca801ff9",
        "codebuddy-headless", "444475df6c4deefb9bf4a945240f5c5c2dd1c5ca4185d5ec0dcea4fdf00c5234"),
}
_LOCK = threading.Lock()
_LOAD = threading.RLock()
_SCAN = threading.Lock()
_verified = _sources_verified = _discovery = None
_progress = 0


class Unavailable(ValueError):
    pass


def scrub_environment():
    # The SDK merges os.environ into the server's headless process. Never pick up
    # developer credentials, alternate endpoints, custom headers or CLI paths.
    for key in list(os.environ):
        if key.upper().startswith(("CODEBUDDY_", "ANTHROPIC_", "OPENAI_", "DEEPSEEK_",
                                   "CHESS_COACH_API_", "CHESS_COACH_BRAVE_", "CHESS_COACH_CODEBUDDY_",
                                   "CHESS_COACH_WORKBUDDY_", "CHESS_COACH_DEFAULT_PROVIDER")):
            os.environ.pop(key, None)


def _spec():
    return ARTIFACTS.get((sys.platform, platform.machine().lower()))


def _root():
    return paths.data_root() / "codebuddy-runtime" / VERSION


def _files():
    spec = _spec()
    if not spec:
        raise Unavailable("此平台没有经过校验的 CodeBuddy SDK。")
    return _root() / "sdk.whl", _root() / spec[3]


def _hash(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@dataclass(frozen=True)
class Runtime:
    source: str
    directory: Path
    exe: Path
    archive: Path | None = None


def _prefs_path():
    return paths.data_root() / "codebuddy-preferences.json"


def preferences():
    try:
        with _prefs_path().open("rb") as f:
            loaded = json.loads(f.read(8193))
        return loaded if isinstance(loaded, dict) else {}
    except (ValueError, OSError):
        return {}


def selected_region(config=None):
    cfg = preferences() if config is None else config
    # Old previews did not have a region preference. Never read or move their
    # credential files to guess the user's choice.
    return "intl" if cfg.get("region") == "intl" else "cn"


def _save_preferences(prefs):
    p = _prefs_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=p.parent, prefix=".codebuddy-", delete=False) as f:
        n = Path(f.name)
        json.dump(prefs, f, ensure_ascii=False)
    try:
        os.replace(n, p)
    finally:
        n.unlink(missing_ok=True)


def _local_runtime(candidate):
    spec = _spec()
    if not spec:
        raise Unavailable("此平台没有经过校验的 CodeBuddy SDK。")
    try:
        exe = discovery.verify_package(candidate, VERSION, spec[3], spec[4])
        return Runtime("local", candidate, exe)
    except ValueError as exc:
        raise Unavailable(str(exc)) from exc


def _detected(refresh=False):
    global _discovery
    spec = _spec()
    if not spec:
        return [], []
    with _SCAN:
        if not refresh and _discovery is not None and monotonic() - _discovery[0] < 12:
            return _discovery[1:]
        runtimes, notices = [], []
        for p in discovery.packages(paths.app_root()):
            try:
                runtimes.append(_local_runtime(p))
            except Unavailable as exc:
                if len(notices) < 4:
                    notices.append({"kind": "sdk", "path": str(p), "message": str(exc)})
            if len(runtimes) >= 2:
                break
        for p in islice(discovery.cli_paths(spec[3]), 2):
            notices.append({"kind": "cli", "path": str(p), "message": "仅检测到 CLI；作为 SDK 不兼容，不会执行。"})
        _discovery = monotonic(), runtimes, notices
        return runtimes, notices


def _verify_managed():
    global _verified
    wheel, exe = _files()
    _, size, sha, _, exe_sha = _spec()
    try:
        stamp = tuple((p, *discovery.stamp(p)) for p in (wheel, exe))
        if _verified != stamp:
            if (any(p.is_symlink() or not p.is_file() for p in (wheel, exe))
                    or stamp[0][1] != size or _hash(wheel) != sha or _hash(exe) != exe_sha):
                raise Unavailable("应用内 CodeBuddy SDK 校验失败，请重新获取。")
            _verified = stamp
        return Runtime("managed", wheel.parent, exe, wheel)
    except OSError as exc:
        raise Unavailable("尚未安装应用内 CodeBuddy SDK。") from exc


def _resolve(refresh=False):
    prefs = preferences()
    choice = prefs.get("source")
    if choice == "local":
        p = prefs.get("local_path")
        if not isinstance(p, str) or len(p) > 4096:
            raise Unavailable("选定的 SDK 路径不可用，请重新选择。")
        try:
            return _local_runtime(Path(p))
        except Unavailable as exc:
            raise Unavailable("选定的本机 SDK 不可用。请重新选择文件夹或恢复自动检测。") from exc
    if choice == "managed":
        return _verify_managed()

    # A previously obtained, intact component stays usable even when a
    # separate environment is changed or removed. Fresh installs reuse first.
    try:
        return _verify_managed()
    except Unavailable:
        pass
    found, _ = _detected(refresh)
    for candidate in found:
        try:
            return _local_runtime(candidate.directory)
        except Unavailable:
            continue
    raise Unavailable("未检测到可复用的 CodeBuddy SDK。")


def status(refresh=False):
    spec = _spec()
    prefs = preferences()
    found, notices = _detected(refresh) if refresh else ([], [])
    try:
        runtime, message = _resolve(), "已安装并通过校验"
        if runtime.source == "local":
            message = "已找到并复用本机 SDK，通过官方校验"
    except Unavailable as exc:
        runtime, message = None, str(exc)
        if not refresh and spec:
            found, notices = _detected()
    return {"version": VERSION, "ready": runtime is not None, "message": message,
            "source": runtime.source if runtime else None, "selection": prefs.get("source") or "auto",
            "install_dir": str(runtime.directory) if runtime else None,
            "executable": str(runtime.exe) if runtime else None,
            "download_dir": str(_root()), "region": selected_region(prefs),
            "detected": ([{"kind": "verified", "path": str(r.directory),
                           "message": "官方校验通过，可手动选择复用。"} for r in found
                          if not runtime or runtime.directory != r.directory] + notices),
            "installing": _LOCK.locked(), "received": _progress, "bytes": spec[1] if spec else 0,
            "url": BASE + spec[0] if spec else "", "sha256": spec[2] if spec else ""}


def _use_managed():
    prefs = preferences()
    prefs.update(source="managed")
    prefs.pop("local_path", None)
    _save_preferences(prefs)


def configure(region=None, directory=None, auto=False):
    with _LOAD:
        if _LOCK.locked():
            raise Unavailable("请等 CodeBuddy 安装完成。")
        prefs = preferences()
        if region is not None:
            if region not in ("cn", "intl"):
                raise Unavailable("仅支持 CodeBuddy 国内版或国际版。")
            prefs["region"] = region
        elif directory is not None:
            if not discovery.local_path(directory):
                raise Unavailable("请选择本机 Python SDK 文件夹，不支持网络位置。")
            last_error = "未找到 SDK。请选择含 codebuddy_agent_sdk 的 site-packages 或对应 Python 环境文件夹。"
            for p in discovery.selected_packages(directory):
                try:
                    runtime = _local_runtime(p)
                except Unavailable as exc:
                    last_error = str(exc)
                    continue
                prefs.update(source="local", local_path=str(runtime.directory))
                break
            else:
                raise Unavailable(last_error)
        elif auto:
            prefs.pop("source", None)
            prefs.pop("local_path", None)
        _save_preferences(prefs)
        return status(refresh=bool(auto))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Unavailable("官方 SDK 地址发生重定向，已取消下载。")


def install(source: Path | None = None):
    global _progress, _verified
    if not _LOCK.acquire(blocking=False):
        raise Unavailable("CodeBuddy SDK 正在安装。")
    try:
        _progress = 0
        wheel, exe = _files()
        url, size, sha, name, exe_sha = _spec()
        if not source:
            try:
                _verify_managed()
            except Unavailable:
                pass
            else:
                _use_managed()
                options()
                return
        wheel.parent.mkdir(parents=True, exist_ok=True)
        if source:
            if not source.is_absolute() or str(source).startswith(("//", "\\\\")) or source.suffix.lower() != ".whl":
                raise Unavailable("请在本机选择官方 .whl 文件。")
            if not source.is_file() or source.stat().st_size != size:
                raise Unavailable("文件大小与当前系统的官方 SDK 不符。")
        with tempfile.TemporaryDirectory(dir=wheel.parent, prefix=".stage-") as td:
            blob, binary = Path(td) / "sdk.whl", Path(td) / name
            with (source.open("rb") if source else
                  urllib.request.build_opener(_NoRedirect()).open(BASE + url, timeout=45)) as stream, blob.open("xb") as out:
                while chunk := stream.read(256 * 1024):
                    _progress += len(chunk)
                    if _progress > size:
                        raise Unavailable("SDK 超过预期大小，已拒绝。")
                    out.write(chunk)
            if _progress != size or _hash(blob) != sha:
                raise Unavailable("SDK 的大小或 SHA256 不匹配，未安装。")
            with zipfile.ZipFile(blob) as z:
                member = z.getinfo("codebuddy_agent_sdk/bin/" + name)
                if member.file_size > 256 * 1024**2:
                    raise Unavailable("SDK 组件超出大小限制。")
                with z.open(member) as stream, binary.open("xb") as out:
                    shutil.copyfileobj(stream, out)
            if _hash(binary) != exe_sha:
                raise Unavailable("CodeBuddy 二进制 SHA256 校验失败。")
            binary.chmod(0o700)
            with _LOAD:
                # Both files must match the immutable pins before any import or
                # launch. A crash between renames is repaired by retrying.
                os.replace(binary, exe)
                os.replace(blob, wheel)
                _verified = None
                _use_managed()
                options()
    finally:
        _LOCK.release()


def _read_sources(runtime):
    if runtime.archive:
        with zipfile.ZipFile(runtime.archive) as z:
            def read(name, size):
                entry = z.getinfo(discovery.PACKAGE + "/" + name)
                return z.read(entry) if entry.file_size == size else b""
            return discovery.checked_py(read)
    return discovery.checked_py(lambda name, size: discovery.read_package(runtime.directory, name, size))


def _verify_zip(blob):
    global _sources_verified
    try:
        stamp = discovery.stamp(blob)
        if _sources_verified == (blob, stamp):
            return True
        if stamp[0] > 1024 * 1024 or blob.is_symlink():
            return False
        with zipfile.ZipFile(blob) as z:
            names = z.namelist()
            if len(names) != len(PY_FILES) or set(names) != {discovery.PACKAGE + "/" + p for p in PY_FILES}:
                return False
            def read(name, size):
                entry = z.getinfo(discovery.PACKAGE + "/" + name)
                return z.read(entry) if entry.file_size == size else b""
            discovery.checked_py(read)
        _sources_verified = blob, stamp
        return True
    except (OSError, ValueError, zipfile.BadZipFile):
        return False


def _import_sdk(runtime):
    # Reuse validated bytes only, not the external interpreter/site-packages.
    # No .pth files, plugins, .pyc, or extra files survive this boundary.
    # Using one internal source-only archive also makes switching between two
    # verified installations safe without unloading an in-flight SDK module.
    archive = _root() / "sdk-python.zip"
    if not _verify_zip(archive):
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=archive.parent, prefix=".sources-") as td:
            tmp = Path(td) / archive.name
            with zipfile.ZipFile(tmp, "x", compression=zipfile.ZIP_DEFLATED) as z:
                for name, contents in _read_sources(runtime).items():
                    z.writestr(name, contents)
            os.replace(tmp, archive)
        if not _verify_zip(archive):
            raise Unavailable("CodeBuddy SDK 安全加载失败，请重启应用。")
    if str(archive) not in sys.path:
        sys.path.insert(0, str(archive))
        importlib.invalidate_caches()
    sdk = importlib.import_module(discovery.PACKAGE)
    if not Path(sdk.__file__).is_relative_to(archive) or sdk.__version__ != VERSION:
        raise Unavailable("未加载已校验的 SDK，请重启应用。")


def options(region=None):
    """Select only hash-verified SDK code and configure the account realm."""
    if not paths.is_desktop():
        return {}
    with _LOAD:
        runtime = _resolve()
        _import_sdk(runtime)
        region = selected_region() if region is None else region
        if region not in ("cn", "intl"):
            raise Unavailable("仅支持 CodeBuddy 国内版或国际版。")
        # Legacy profiles were created with the SDK's external default. Keep
        # them usable if the user explicitly switches back to international;
        # the China default never sees an old international session.
        profile = paths.data_root() / ("codebuddy-profile-cn" if region == "cn" else "codebuddy-profile")
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        env = {"CODEBUDDY_CONFIG_DIR": str(profile), "HOME": str(profile), "USERPROFILE": str(profile),
               "CODEBUDDY_DISABLE_AUTO_MEMORY": "1"}
        if region == "cn":
            env["CODEBUDDY_INTERNET_ENVIRONMENT"] = "internal"
        return {"codebuddy_code_path": str(runtime.exe), "env": env}


def auth_options(region=None):
    if not paths.is_desktop():
        return {}
    region = selected_region() if region is None else region
    return {**options(region), "environment": "internal" if region == "cn" else "external"}


async def request(messages, *, model, effort, tools, mcp, max_turns, timeout, meta):
    """Route the earlier JSON-based coach features through the same SDK."""
    from . import codebuddy
    opts = options()
    from codebuddy_agent_sdk import (query, CodeBuddyAgentOptions, AssistantMessage, TextBlock,
                                     ResultMessage, ErrorMessage, tool, create_sdk_mcp_server)
    native = [t for t in (tools or ()) if t in ("WebSearch", "WebFetch")]
    allowed = list(native)
    servers = {}
    if mcp:
        from .mcp_server import TOOLS, call_tool
        registered = []
        def expose(t):
            @tool(t["name"], t["description"], t["inputSchema"])
            async def dispatch(args):
                value, error = await asyncio.to_thread(call_tool, t["name"], args)
                return {"isError": bool(error), "content": [{"type": "text", "text": json.dumps(
                    error or value, ensure_ascii=False)}]}
            return dispatch
        for t in TOOLS:
            if t["name"] in codebuddy.MCP_TOOLS:
                registered.append(expose(t))
                allowed.append("mcp__chess-coach__" + t["name"])
        servers["chess-coach"] = create_sdk_mcp_server(name="chess-coach", version="1.0.0", tools=registered)
    settings = CodeBuddyAgentOptions(
        **opts, model=model, effort=effort if effort in {"low", "medium", "high", "max"} else None,
        tools=native, allowed_tools=allowed, mcp_servers=servers,
        setting_sources=[], permission_mode="dontAsk", persist_session=False, max_turns=max_turns,
        request_timeout_ms=int(timeout*1000), system_prompt=messages[0]["content"])
    text = ""
    async with asyncio.timeout(timeout), aclosing(query(prompt=messages[1]["content"], options=settings)) as events:
        async for event in events:
            if isinstance(event, ErrorMessage):
                raise RuntimeError(str(event.error))
            if isinstance(event, AssistantMessage):
                if event.model and event.model != model:
                    raise ValueError("模型与配置不符")
                text = "".join(b.text for b in event.content if isinstance(b, TextBlock)) or text
            if isinstance(event, ResultMessage):
                if event.is_error:
                    raise RuntimeError(str(event.result or event.subtype))
                if meta is not None:
                    meta.update(model=model, turns=getattr(event, "num_turns", None))
                return codebuddy._decode(getattr(event, "structured_output", None) or event.result or text)
    raise RuntimeError("模型未返回结果")
