"""FENShot 棋盘定位与候选筛选（原 scan.py + detect.mjs 的内置实现）。"""

from __future__ import annotations

import numpy as np
from PIL import Image

import chess

from . import detect
from .detect import GrayImage


def overlap(a, b) -> float:
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0, min(a[3], b[3]) - max(a[1], b[1])
    )
    return intersection / (area_a + area_b - intersection)


def plausible(placement: str) -> bool:
    board = chess.Board(None)
    board.set_board_fen(placement)
    for turn in (chess.WHITE, chess.BLACK):
        board.turn = turn
        if board.is_valid():
            return True
    return False


def locate_board_crops(image: Image.Image) -> list[list[int]]:
    """返回图中可能的棋盘框列表 [[x0, y0, x1, y1], ...]（原 detect.mjs 逻辑）。"""
    width, height = image.size
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    regions = ((0, width), (0, int(np.ceil(width * 0.58))), (int(np.floor(width * 0.42)), width))
    candidates: list[list[int]] = []
    for left, right in regions:
        local = GrayImage(gray[:, left:right].astype(np.float32, copy=True))
        initial = detect.find_chessboard_corners(local)
        boxes = [initial, detect.snap_corners(local, initial)] if initial else []
        boxes.extend(detect.find_blurred_board_candidates(local, boxes))
        for box in boxes:
            if detect.boardness(local, box) < 0.5:
                continue
            crop = [
                detect.js_round(box.x0 + left),
                detect.js_round(box.y0),
                detect.js_round(box.x1 + left),
                detect.js_round(box.y1),
            ]
            if crop[0] < 0 or crop[1] < 0 or crop[2] > width or crop[3] > height:
                continue
            if crop[2] - crop[0] < 80 or crop[3] - crop[1] < 80:
                continue
            if not any(existing == crop for existing in candidates):
                candidates.append(crop)
    return candidates


def locate_boards(images: list[Image.Image]) -> list[list[list[int]]]:
    return [locate_board_crops(image) for image in images]


def read_boards(image: Image.Image, crops, predict, min_confidence: float = 0.65):
    candidates = []
    for crop in crops:
        placement, minimum, mean = predict(image.crop(crop))
        if minimum >= min_confidence and plausible(placement):
            candidates.append(
                {
                    "crop": [int(v) for v in crop],
                    "placement": placement,
                    "min_confidence": round(minimum, 4),
                    "mean_confidence": round(mean, 4),
                }
            )
    kept = []
    for candidate in sorted(candidates, key=lambda row: -row["mean_confidence"]):
        if all(
            overlap(candidate["crop"], row["crop"]) < 0.4 for row in kept
        ):
            kept.append(candidate)
    return kept
