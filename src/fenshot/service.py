"""FENShot 识图服务入口：从图片字节返回候选棋盘列表。"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

from PIL import Image, ImageOps

from .recognize import get_predictor
from .scan import locate_boards, read_boards

ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}
MAX_PIXELS = 16_000_000


def model_path() -> Path | None:
    """按优先级解析当前可用模型：显式 env > 模型管理器 current/previous/bundled。"""
    explicit = os.environ.get("CHESS_COACH_MODEL_PATH")
    if explicit and Path(explicit).is_file():
        return Path(explicit)
    from .. import model_manager

    return model_manager.local_model_path()


def recognize_image(data: bytes, model_file: str | os.PathLike | None = None) -> list[dict]:
    """识别图片中的棋盘；输入格式/尺寸与原实现保持完全一致。"""
    image = Image.open(io.BytesIO(data))
    if image.format not in ALLOWED_FORMATS or image.width * image.height > MAX_PIXELS:
        raise ValueError("Unsupported image")
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((1600, 1600))
    resolved = Path(model_file) if model_file else model_path()
    if resolved is None or not Path(resolved).is_file():
        raise FileNotFoundError("未找到 FENShot 模型，请先安装模型或运行模型更新")
    predict = get_predictor(resolved).predict
    padded = ImageOps.expand(image, border=24, fill="black")
    located = locate_boards([image, padded])
    results = read_boards(image, located[0], predict) or read_boards(
        padded, located[1], predict
    )
    # 与原实现一样返回 JSON 可序列化的纯数据
    return json.loads(json.dumps(results))
