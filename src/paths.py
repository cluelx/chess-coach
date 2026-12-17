"""运行时路径解析：只读资源根（安装目录/仓库）与可写数据根分离。

桌面版由 Electron 通过环境变量注入：
- CHESS_COACH_DESKTOP=1           标识桌面桌面模式（默认 provider、密钥策略不同）
- CHESS_COACH_DATA_DIR            运行数据/缓存目录（userData/data）
- CHESS_COACH_DB_PATH             主 SQLite（userData/database/chess_coach.db）
- CHESS_COACH_KNOWLEDGE_DIR       知识库与教程索引（userData/knowledge）
- CHESS_COACH_MODELS_DIR          FENShot 模型目录（userData/models）
- CHESS_COACH_LOG_DIR             日志目录（userData/logs）
- CHESS_COACH_ENGINE_DIR          可选引擎目录（userData/engine）
开发环境下全部默认指向仓库内原目录，行为与改造前一致。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def is_desktop() -> bool:
    return os.environ.get("CHESS_COACH_DESKTOP") == "1"


def app_root() -> Path:
    """只读资源根：源码模式为仓库根目录，PyInstaller 冻结后为 _MEIPASS。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def resource_path(*parts: str) -> Path:
    return app_root().joinpath(*parts)


def data_root() -> Path:
    """可写运行数据根：桌面版为 userData/data，开发版为 <repo>/data。"""
    env = os.environ.get("CHESS_COACH_DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return app_root() / "data"


def database_path() -> Path:
    env = os.environ.get("CHESS_COACH_DB_PATH")
    if env:
        return Path(env).expanduser().resolve()
    return data_root() / "chess_coach.db"


def logs_dir() -> Path:
    env = os.environ.get("CHESS_COACH_LOG_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return data_root() / "logs"


def _user_root() -> Path:
    env = os.environ.get("CHESS_COACH_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return data_root().parent


def models_dir() -> Path:
    env = os.environ.get("CHESS_COACH_MODELS_DIR")
    if env:
        return Path(env).expanduser().resolve()
    # 开发环境：仓库根目录下 models/；桌面版默认 userData/models
    return _user_root() / "models"


def bundled_models_dir() -> Path:
    env = os.environ.get("CHESS_COACH_BUNDLED_MODELS_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return app_root() / "models"


def knowledge_dir() -> Path:
    env = os.environ.get("CHESS_COACH_KNOWLEDGE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return _user_root() / "knowledge"


def tutorial_index_path() -> Path:
    env = os.environ.get("CHESS_COACH_TUTORIAL_INDEX")
    if env:
        return Path(env).expanduser().resolve()
    if is_desktop():
        return knowledge_dir() / "tutorial-index-v1.sqlite3"
    return database_path().parent / "tutorial-index-v1.sqlite3"


def kb_archive() -> Path | None:
    candidates: list[Path] = []
    env = os.environ.get("CHESS_COACH_KB_ARCHIVE")
    if env:
        candidates.append(Path(env).expanduser().resolve())
    candidates.extend(
        [
            knowledge_dir() / "chess_kb_collection.zip",
            data_root() / "chess_kb_collection.zip",
            app_root() / "chess_kb_collection.zip",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def engine_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("CHESS_COACH_ENGINE_DIR")
    if env:
        dirs.append(Path(env).expanduser().resolve())
    dirs.extend([data_root() / "engine", data_root() / "engine" / "stockfish"])
    if not is_desktop():
        # 开发/非桌面模式沿用仓库内 engine/；桌面版引擎只来自 userData/engine（由 Electron 播种），
        # 避免开发机仓库里的 Stockfish 掩盖"桌面包未携带引擎"的问题。
        dirs.extend([app_root() / "engine", app_root() / "engine" / "stockfish"])
    dirs.append(Path(sys.executable).resolve().parent / "engine")
    seen: list[Path] = []
    for path in dirs:
        if path not in seen:
            seen.append(path)
    return seen


def edition() -> str:
    if not is_desktop():
        return "web"
    selected = os.environ.get("CHESS_COACH_EDITION", "lite")
    return "full" if selected == "full" else "lite"


def has_video_pipeline() -> bool:
    if is_desktop() and edition() != "full":
        return False
    if not is_frozen() and os.environ.get("CHESS_COACH_PARSER_ROOT"):
        return True  # The worker reports an actionable error if the explicit root is invalid.
    return resource_path("vendor", "video-parser", "chess_video_parser", "__main__.py").is_file()


def app_version() -> str:
    env = os.environ.get("CHESS_COACH_VERSION")
    if env:
        return env.strip()
    for path in (app_root() / "VERSION", app_root() / "desktop" / "package.json"):
        try:
            if path.name == "package.json":
                import json

                version = json.loads(path.read_text(encoding="utf-8")).get("version")
                if version:
                    return str(version)
            elif path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except Exception:
            continue
    return "1.0.0"


def update_repo() -> str:
    return os.environ.get("CHESS_COACH_UPDATE_REPO", "cluelx/chess-coach").strip()


def is_semver_newer(candidate: str, current: str) -> bool:
    def parse(value: str) -> tuple[int, ...]:
        text = str(value or "").strip().lstrip("vV")
        core = text.split("-", 1)[0]
        parts = []
        for piece in core.split(".")[:3]:
            try:
                parts.append(int(piece))
            except ValueError:
                parts.append(0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts)

    return parse(candidate) > parse(current)
