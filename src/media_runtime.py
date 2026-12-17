"""Desktop media runtime resolved from packaged or development dependencies."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache

from . import paths

class MissingComponent(ValueError):
    pass


@lru_cache(maxsize=1)
def asset_lock():
    return json.loads(paths.resource_path("desktop", "locks", "media-assets.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class ParserEnvironment:
    root: Path
    model: Path
    model_source: str
    refine_crop: bool


def parser_root() -> Path:
    # An explicit developer override, not a search for a sibling workspace.
    external = os.environ.get("CHESS_COACH_PARSER_ROOT") if not paths.is_frozen() else None
    return Path(external).expanduser() if external else paths.resource_path("vendor", "video-parser")


def parser_environment() -> ParserEnvironment:
    from . import model_manager

    if not paths.has_video_pipeline():
        raise MissingComponent("当前环境缺少视频识谱组件。")
    parser = parser_root().resolve()
    vendored = paths.resource_path("vendor", "video-parser").resolve()
    if not (parser / "chess_video_parser" / "__main__.py").is_file():
        label = "指定的 CHESS_COACH_PARSER_ROOT" if parser != vendored else "项目内的视频解析器"
        raise MissingComponent(f"{label}不完整，找不到 chess_video_parser 入口。")
    if paths.is_frozen():
        try:
            lock = json.loads((parser / "PARSER-MANIFEST.json").read_text(encoding="utf-8"))
            sources = lock["source_sha256"]
            if "chess_video_parser/__main__.py" not in sources or not all(
                (p := (parser / rel).resolve()).is_relative_to(parser)
                and p.is_file() and _hash(p, p.stat().st_mtime_ns) == expected
                for rel, expected in sources.items()
            ):
                raise ValueError("parser file SHA-256 mismatch")
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
            raise MissingComponent("包内视频识谱组件缺失或校验失败，请重新解压。") from exc
    # CHESS_COACH_VIDEO_MODEL targets videos only. FENSHOT_MODEL is the
    # original Stage1 CLI alias. No developer venv or user weights get bundled.
    explicit = os.environ.get("CHESS_COACH_VIDEO_MODEL") or os.environ.get("FENSHOT_MODEL")
    if explicit:
        model = Path(explicit).expanduser()
        if not model.is_absolute() or (os.name == "nt" and model.drive.startswith("\\\\")):
            raise MissingComponent("请为视频识谱模型配置本机 ONNX 文件的绝对路径，不支持网络共享。")
        source = "explicit_video_model"
    elif parser != vendored:
        model = parser / "models" / "fenshot-v3" / "finetuned.onnx"
        source = "external_stage1_default"
    else:
        model = model_manager.local_model_path()
        source = "verified_app_fenshot"
    if model is None or model.suffix.lower() != ".onnx" or not model.is_file():
        hint = "请检查 CHESS_COACH_VIDEO_MODEL 指定的绝对路径。" if explicit else (
            "请检查外部 Stage1 的默认 v3 模型，或设置 CHESS_COACH_VIDEO_MODEL。" if parser != vendored
            else "未找到通过校验的 FENShot 模型，请检查应用的模型安装。")
        raise MissingComponent(hint)
    # Keep the verified desktop fallback for the in-repo parser. An explicitly
    # selected external checkout runs its original detector, not our ROI shim.
    return ParserEnvironment(parser, model.resolve(), source, parser == vendored)


def setup_parser() -> ParserEnvironment:
    """Select identical parser code and model for probe and parse workers."""
    from importlib import import_module

    selected = parser_environment()
    location = str(selected.root)
    if location not in sys.path[:1]:
        sys.path.insert(0, location)
    # These top-level modules are the original Stage1 CLI entrypoints. They are
    # loaded only inside dedicated worker processes, never via a second venv.
    recognition = import_module("recognize_tiles")
    if not Path(recognition.__file__).resolve().is_relative_to(selected.root):
        raise MissingComponent("当前进程已引入另一份视频识谱模块，请重启 worker。")
    recognition.WEIGHTS = selected.model
    if selected.refine_crop:
        from .video_geometry import install
        install(selected.model)
    else:
        os.environ["CHESS_COACH_VIDEO_GEOMETRY"] = "upstream"
    return selected


def ffmpeg_root():
    return paths.resource_path("vendor", "ffmpeg")


@lru_cache(maxsize=24)
def _hash(path, stamp):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked_file(path, expected_size, digest):
    try:
        s = path.stat()
        return (not path.is_symlink() and path.is_file() and s.st_size == expected_size
                and _hash(path, (s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_ino)) == digest)
    except OSError:
        return False


def ffmpeg():
    if not paths.is_desktop():
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, OSError, RuntimeError) as exc:
            raise MissingComponent("源代码环境找不到 FFmpeg，请安装 imageio-ffmpeg 或配置 IMAGEIO_FFMPEG_EXE。") from exc
    if not paths.has_video_pipeline() or sys.platform != "win32":
        raise MissingComponent("当前安装不支持在线视频转换，请使用 Windows 完整版。")
    root = ffmpeg_root()
    for name, spec in asset_lock()["ffmpeg"]["files"].items():
        if name.startswith("bin/") and not checked_file(root / name, spec["size"], spec["sha256"]):
            raise MissingComponent("包内 FFmpeg 缺失或校验失败，请重新解压完整的 Chess Coach ZIP。")
    return str(root / "bin" / "ffmpeg.exe")


def info():
    if not paths.has_video_pipeline():
        return {"online_video": False, "local_video": False, "ffmpeg_ready": False}
    if not paths.is_desktop():
        from importlib.util import find_spec
        missing=[name for name in ("cv2","onnxruntime","av") if find_spec(name) is None]
        if missing:
            return {"online_video":False,"local_video":False,"ffmpeg_ready":False,
                    "ffmpeg_error":"请在启动应用的 Python 中安装源码依赖："+", ".join(missing)}
    try:
        ffmpeg()
        error = None
    except MissingComponent as exc:
        error = str(exc)
    return {
        "online_video": error is None,
        "local_video": True,
        "ffmpeg_ready": error is None,
        "ffmpeg_error": error,
        "asr": "内置 Whisper tiny（CPU）",
    }


def asr_model_path(web_model):
    if not paths.is_desktop():
        return os.environ.get("CHESS_COACH_WHISPER_MODEL") or web_model
    if not paths.has_video_pipeline():
        raise MissingComponent("此版本不含语音转写。")
    root = paths.resource_path("vendor","whisper-tiny") if paths.is_frozen() else paths.app_root()/".build/assets/asr-tiny"
    for name, spec in asset_lock()["asr"]["files"].items():
        if not checked_file(root / name, spec["size"],spec["sha256"]):
            raise MissingComponent("完整包内置语音模型缺失或校验失败，请重装。")
    return str(root)
