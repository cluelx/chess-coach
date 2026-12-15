"""FENShot 棋子分类器：ONNX Runtime CPU 推理（输入 64 个 32x32 灰度格）。"""

from __future__ import annotations

import threading
from pathlib import Path

import chess
import numpy as np
from PIL import Image

LABELS = np.array(list("1KQRBNPkqrbnp"))

_cache: dict[str, object] = {}
_lock = threading.Lock()


class FenshotModel:
    def __init__(self, model_path: str | Path):
        import onnxruntime as ort

        self.model_path = str(model_path)
        self.session = ort.InferenceSession(
            self.model_path, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name

    def predict(self, image: Image.Image) -> tuple[str, float, float]:
        gray = image.convert("L").resize((256, 256), Image.Resampling.BILINEAR)
        pixels = np.asarray(gray, dtype=np.float32) / 255.0
        tiles = pixels.reshape(8, 32, 8, 32).transpose(0, 2, 1, 3)[::-1]
        probabilities = self.session.run(
            None, {self.input_name: tiles.reshape(64, 1024)}
        )[0]
        rows = LABELS[probabilities.argmax(axis=1)].reshape(8, 8)[::-1]
        board = chess.Board(None)
        for index, piece in enumerate(rows.flatten()):
            if piece != "1":
                square = chess.square(index % 8, 7 - index // 8)
                board.set_piece_at(square, chess.Piece.from_symbol(piece))
        confidence = probabilities.max(axis=1)
        return board.board_fen(), float(confidence.min()), float(confidence.mean())


def get_predictor(model_path: str | Path) -> FenshotModel:
    path = Path(model_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"找不到 FENShot 模型：{path}")
    stamp = f"{path}:{path.stat().st_mtime_ns}:{path.stat().st_size}"
    with _lock:
        cached = _cache.get(stamp)
        if cached is None:
            cached = FenshotModel(path)
            _cache.clear()
            _cache[stamp] = cached
        return cached  # type: ignore[return-value]


def release_predictor() -> None:
    """释放缓存的 ONNX Session（模型切换/回滚前调用）。"""
    with _lock:
        _cache.clear()
