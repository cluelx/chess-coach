"""Pure Python/NumPy port of fenshot `detect.ts`

Source: https://github.com/scoriiu/fenshot (MIT License, Copyright (c) 2026
SORTINO LABS S.R.L.). The TypeScript implementation itself is a port of
chessboard_finder.py from Elucidation/tensorflow_chessbot (MIT).

Semantics intentionally mirror the TypeScript version, including
JavaScript `Math.round` (half towards +infinity) and the exact peak / sequence
routine, so results can be checked against the original Node implementation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

PEAK_KEEP_RATIO = 0.2
MIN_SEQ_LEN = 7
ERR_PX = 5
MAX_CANDIDATE_SEQS = 5

BLUR_RADII = (1, 2, 3, 4)
HALF_RES_ABOVE = 1000
HALF_RES_BLUR_RADII = (0, 1, 2)
MAX_ASPECT_ERROR = 0.08
MIN_BOARDNESS = 0.5

BACKGROUND_SAMPLES = ((0.16, 0.16), (0.84, 0.16), (0.16, 0.84), (0.84, 0.84))


def js_round(value: float) -> int:
    """JavaScript Math.round: ties go towards +infinity."""
    return int(math.floor(value + 0.5))


@dataclass(frozen=True)
class BoardCorners:
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class GrayImage:
    """Grayscale image, data is float32/float64 (height, width), values 0-255."""

    data: np.ndarray

    @classmethod
    def from_array(cls, data: np.ndarray) -> "GrayImage":
        return cls(np.asarray(data, dtype=np.float32))

    @classmethod
    def from_l_image(cls, image) -> "GrayImage":
        return cls(np.asarray(image.convert("L"), dtype=np.float32))

    @classmethod
    def from_gray_bytes(cls, width: int, height: int, gray: bytes) -> "GrayImage":
        data = np.frombuffer(gray, dtype=np.uint8).astype(np.float32).reshape(height, width)
        return cls(data)

    @property
    def width(self) -> int:
        return int(self.data.shape[1])

    @property
    def height(self) -> int:
        return int(self.data.shape[0])

    def crop(self, left: int, right: int) -> "GrayImage":
        return GrayImage(self.data[:, left:right])


def _gradient_rows(img: GrayImage) -> np.ndarray:
    data = img.data.astype(np.float32, copy=False)
    h, w = data.shape
    out = np.empty((h, w), dtype=np.float32)
    if h < 2:
        out.fill(0)
        return out
    out[0] = data[1] - data[0]
    out[-1] = data[-1] - data[-2]
    if h > 2:
        out[1:-1] = (data[2:] - data[:-2]) / np.float32(2)
    return out


def _gradient_cols(img: GrayImage) -> np.ndarray:
    data = img.data.astype(np.float32, copy=False)
    h, w = data.shape
    out = np.empty((h, w), dtype=np.float32)
    if w < 2:
        out.fill(0)
        return out
    out[:, 0] = data[:, 1] - data[:, 0]
    out[:, -1] = data[:, -1] - data[:, -2]
    if w > 2:
        out[:, 1:-1] = (data[:, 2:] - data[:, :-2]) / np.float32(2)
    return out


def _hough_response(grad: np.ndarray, axis: str) -> np.ndarray:
    if axis == "rows":
        pos = np.where(grad > 0, grad, 0).sum(axis=1, dtype=np.float64)
        neg = np.where(grad < 0, -grad, 0).sum(axis=1, dtype=np.float64)
    else:
        pos = np.where(grad > 0, grad, 0).sum(axis=0, dtype=np.float64)
        neg = np.where(grad < 0, -grad, 0).sum(axis=0, dtype=np.float64)
    return pos * neg


def _nonmax_suppress(arr: np.ndarray, winsize: int = 5) -> np.ndarray:
    values = arr.tolist()
    out = list(values)
    n = len(values)
    for i in range(n):
        if i == 0:
            left = 0.0
        else:
            left = max(values[max(0, i - winsize):i])
        if i >= n - 2:
            right = 0.0
        else:
            right = max(values[i + 1:min(n - 1, i + winsize)])
        if values[i] < left or values[i] <= right:
            out[i] = 0.0
    return np.asarray(out, dtype=np.float64)


def _get_all_sequences(seq: list[int]) -> list[list[int]]:
    if len(seq) < MIN_SEQ_LEN:
        return []
    sequences: list[list[int]] = []
    for i in range(len(seq) - 1):
        for j in range(i + 1, len(seq)):
            duplicate = False
            for prev in sequences:
                for k in range(len(prev) - 1):
                    if seq[i] == prev[k] and seq[j] == prev[k + 1]:
                        duplicate = True
            if duplicate:
                continue
            d = seq[j] - seq[i]
            if d < ERR_PX:
                continue
            s = [seq[i], seq[j]]
            nxt = s[-1] + d
            while len(s) < 512:
                best_idx = 0
                best_dist = float("inf")
                for k in range(len(seq)):
                    dist = abs(seq[k] - nxt)
                    if dist < best_dist:
                        best_dist = dist
                        best_idx = k
                if best_dist >= ERR_PX:
                    break
                nxt = seq[best_idx]
                s.append(nxt)
                nxt = s[-1] + d
            if len(s) >= MIN_SEQ_LEN:
                sequences.append(s)
    return sequences


def _trim_sequence(seq: list[int], vals: list[float]) -> tuple[list[int], list[float]]:
    s = list(seq)
    v = list(vals)
    if len(s) > 9:
        while len(s) > 7:
            if v[0] > v[-1]:
                s = s[:-1]
                v = v[:-1]
            else:
                s = s[1:]
                v = v[1:]
    return s, v


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


_TY = np.arange(64, dtype=np.float64)
_TX = np.arange(64, dtype=np.float64)
_PARITY = np.where(
    (np.floor(_TY / 8)[:, None] + np.floor(_TX / 8)[None, :]) % 2 == 0, 1.0, -1.0
)


def _checkerboard_score(img: GrayImage, x0: float, y0: float, x1: float, y1: float) -> float:
    w = x1 - x0
    h = y1 - y0
    if w <= 0 or h <= 0:
        return 0.0
    sy = y0 + np.floor(_TY * h / 64.0)
    sx = x0 + np.floor(_TX * w / 64.0)
    iy = sy.astype(np.int64)
    ix = sx.astype(np.int64)
    height, width = img.height, img.width
    valid = (
        ((ix >= 0) & (ix < width))[None, :]
        & ((iy >= 0) & (iy < height))[:, None]
    )
    cy = np.clip(iy, 0, height - 1)
    cx = np.clip(ix, 0, width - 1)
    sampled = img.data[cy[:, None], cx[None, :]]
    total = float(np.sum(_PARITY * sampled * valid, dtype=np.float64))
    return total / 64.0


@dataclass
class CandidateSequence:
    trimmed: list[int]
    full: list[int]


def _ranked_peak_sequences(hough: np.ndarray) -> list[CandidateSequence]:
    suppressed = _nonmax_suppress(hough)
    peak = float(suppressed.max()) if suppressed.size else float("-inf")
    if peak <= 0:
        return []
    positions: list[int] = []
    values: list[float] = []
    for i, value in enumerate(suppressed.tolist()):
        ratio = value / peak
        if ratio >= PEAK_KEEP_RATIO:
            positions.append(i)
            values.append(ratio)
    sequences = _get_all_sequences(positions)
    if not sequences:
        return []
    value_at = dict(zip(positions, values))
    scored = []
    for sequence in sequences:
        vals = [value_at.get(p, 0.0) for p in sequence]
        trimmed_seq, trimmed_vals = _trim_sequence(sequence, vals)
        score = sum(trimmed_vals) / len(trimmed_vals)
        scored.append((CandidateSequence(trimmed=trimmed_seq, full=sequence), score))
    scored.sort(key=lambda item: -item[1])
    unique: list[CandidateSequence] = []
    for candidate, _score in scored:
        if not any(
            len(u.full) == len(candidate.full)
            and all(a == b for a, b in zip(u.full, candidate.full))
            for u in unique
        ):
            unique.append(candidate)
        if len(unique) >= MAX_CANDIDATE_SEQS:
            break
    return unique


def snap_corners(img: GrayImage, box: BoardCorners) -> BoardCorners:
    tile = (box.x1 - box.x0) / 8
    radius = max(2, js_round(tile / 3))
    best_dx = 0
    best_dy = 0
    best_score = float("-inf")

    def evaluate(dx: int, dy: int) -> None:
        nonlocal best_dx, best_dy, best_score
        score = _checkerboard_score(
            img, box.x0 + dx, box.y0 + dy, box.x1 + dx, box.y1 + dy
        )
        if score > best_score:
            best_score = score
            best_dx = dx
            best_dy = dy

    for dy in range(-radius, radius + 1, 2):
        for dx in range(-radius, radius + 1, 2):
            evaluate(dx, dy)
    cx, cy = best_dx, best_dy
    for dy in range(cy - 2, cy + 3):
        for dx in range(cx - 2, cx + 3):
            evaluate(dx, dy)
    return BoardCorners(
        box.x0 + best_dx, box.y0 + best_dy, box.x1 + best_dx, box.y1 + best_dy
    )


def _reconstruct_square_board(
    img: GrayImage, good: list[int], axis: str
) -> tuple[BoardCorners, float] | None:
    tile = _median([good[i + 1] - good[i] for i in range(len(good) - 1)])
    if not (tile > 0):
        return None
    g_a = js_round(good[0])
    g_b = js_round(good[-1])
    if g_b - g_a <= 0:
        return None
    pad = js_round(tile)
    extents: list[tuple[int, int]] = [(g_a, g_b)]
    for k in range(0, len(good) - 7 + 1):
        e = (js_round(good[k]) - pad, js_round(good[k + 6]) + pad)
        if not any(abs(a - e[0]) <= 2 and abs(b - e[1]) <= 2 for a, b in extents):
            extents.append(e)
    limit = img.height if axis == "x" else img.width

    best: BoardCorners | None = None
    best_score = float("-inf")
    for e_a, e_b in extents:
        span = e_b - e_a
        step = max(2, js_round(tile / 8))
        start = -span
        while start <= limit:
            w_a = start
            w_b = start + span
            if axis == "x":
                box = BoardCorners(e_a, w_a, e_b, w_b)
            else:
                box = BoardCorners(w_a, e_a, w_b, e_b)
            score = _checkerboard_score(img, box.x0, box.y0, box.x1, box.y1)
            if score > best_score:
                best_score = score
                best = box
            start += step
    if best is None:
        return None
    return best, best_score


def _reconstruct_from_candidates(
    img: GrayImage, candidates: list[CandidateSequence], axis: str
) -> BoardCorners | None:
    best: BoardCorners | None = None
    best_score = float("-inf")
    for candidate in candidates:
        result = _reconstruct_square_board(img, candidate.full, axis)
        if result and result[1] > best_score:
            best_score = result[1]
            best = result[0]
    return best


def _repair_parity(img: GrayImage, box: BoardCorners) -> BoardCorners:
    score = _checkerboard_score(img, box.x0, box.y0, box.x1, box.y1)
    if score >= 0:
        return box
    tile = js_round((box.x1 - box.x0) / 8)
    best = box
    best_score = score
    shifts = ((tile, 0), (-tile, 0), (0, tile), (0, -tile))
    for sx, sy in shifts:
        candidate = BoardCorners(
            box.x0 + sx, box.y0 + sy, box.x1 + sx, box.y1 + sy
        )
        value = _checkerboard_score(
            img, candidate.x0, candidate.y0, candidate.x1, candidate.y1
        )
        if value > best_score:
            best_score = value
            best = candidate
    return best


def _box_blur(img: GrayImage, radius: int) -> GrayImage:
    data = img.data.astype(np.float32, copy=False)
    if radius <= 0:
        return img
    span = 2 * radius + 1
    padded = np.pad(data.astype(np.float64), ((0, 0), (radius, radius)), mode="edge")
    cs = np.concatenate(
        [np.zeros((padded.shape[0], 1)), np.cumsum(padded, axis=1)], axis=1
    )
    tmp = ((cs[:, span:] - cs[:, :-span]) / span).astype(np.float32)

    padded = np.pad(tmp.astype(np.float64), ((radius, radius), (0, 0)), mode="edge")
    cs = np.concatenate(
        [np.zeros((1, padded.shape[1])), np.cumsum(padded, axis=0)], axis=0
    )
    out = ((cs[span:, :] - cs[:-span, :]) / span).astype(np.float32)
    return GrayImage(out)


def _halve(img: GrayImage) -> GrayImage:
    h = img.height >> 1
    w = img.width >> 1
    data = img.data[: h * 2, : w * 2].astype(np.float32, copy=False)
    out = (
        data[0::2, 0::2]
        + data[0::2, 1::2]
        + data[1::2, 0::2]
        + data[1::2, 1::2]
    ) / np.float32(4)
    return GrayImage(out.astype(np.float32))


def _integral(data: np.ndarray) -> np.ndarray:
    cs = np.zeros((data.shape[0] + 1, data.shape[1] + 1), dtype=np.float64)
    cs[1:, 1:] = np.cumsum(np.cumsum(data.astype(np.float64), axis=0), axis=1)
    return cs


def _region_mean(cs: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> float:
    total = cs[y1 + 1, x1 + 1] - cs[y0, x1 + 1] - cs[y1 + 1, x0] + cs[y0, x0]
    return float(total) / ((x1 - x0 + 1) * (y1 - y0 + 1))


def _tile_background(
    img: GrayImage, cs: np.ndarray, x: float, y: float, tw: float, th: float, patch: int
) -> float | None:
    vals: list[float] = []
    for fx, fy in BACKGROUND_SAMPLES:
        cx = js_round(x + fx * tw)
        cy = js_round(y + fy * th)
        px0 = max(0, cx - patch)
        px1 = min(img.width - 1, cx + patch)
        py0 = max(0, cy - patch)
        py1 = min(img.height - 1, cy + patch)
        if px0 <= px1 and py0 <= py1:
            vals.append(_region_mean(cs, px0, py0, px1, py1))
    if len(vals) < 2:
        return None
    return _median(vals)


def boardness(img: GrayImage, box: BoardCorners) -> float:
    tw = (box.x1 - box.x0) / 8
    th = (box.y1 - box.y0) / 8
    if tw < 6 or th < 6:
        return -1.0
    patch = max(1, js_round(tw / 10))
    cs = _integral(img.data)
    backgrounds: list[float] = []
    colours: list[int] = []
    for r in range(8):
        for c in range(8):
            bg = _tile_background(
                img, cs, box.x0 + c * tw, box.y0 + r * th, tw, th, patch
            )
            if bg is None:
                continue
            backgrounds.append(bg)
            colours.append(1 if (r + c) % 2 == 0 else -1)
    if len(backgrounds) < 48:
        return -1.0
    bg = np.asarray(backgrounds, dtype=np.float64)
    col = np.asarray(colours, dtype=np.float64)
    mean_bg = bg.mean()
    mean_col = col.mean()
    cov = float(np.sum((bg - mean_bg) * (col - mean_col)))
    var_bg = float(np.sum((bg - mean_bg) ** 2))
    var_col = float(np.sum((col - mean_col) ** 2))
    if var_bg > 0 and var_col > 0:
        return cov / math.sqrt(var_bg * var_col)
    return 0.0


def _same_box(a: BoardCorners, b: BoardCorners) -> bool:
    return (
        abs(a.x0 - b.x0) <= 1
        and abs(a.y0 - b.y0) <= 1
        and abs(a.x1 - b.x1) <= 1
        and abs(a.y1 - b.y1) <= 1
    )


def find_blurred_board_candidates(
    img: GrayImage, known: list[BoardCorners] | None = None
) -> list[BoardCorners]:
    known = known or []
    found: list[BoardCorners] = []

    def consider(box: BoardCorners) -> None:
        w = box.x1 - box.x0
        h = box.y1 - box.y0
        if w <= 0 or abs(w - h) / w > MAX_ASPECT_ERROR:
            return
        if any(_same_box(k, box) for k in known) or any(
            _same_box(f, box) for f in found
        ):
            return
        if boardness(img, box) < MIN_BOARDNESS:
            return
        found.append(box)

    half = max(img.width, img.height) > HALF_RES_ABOVE
    base = _halve(img) if half else img
    scale = 2 if half else 1

    def up(box: BoardCorners) -> BoardCorners:
        return BoardCorners(
            box.x0 * scale, box.y0 * scale, box.x1 * scale, box.y1 * scale
        )

    radii = HALF_RES_BLUR_RADII if half else BLUR_RADII
    for radius in radii:
        blurred = _box_blur(base, radius) if radius > 0 else base
        box = find_chessboard_corners(blurred)
        if box is None:
            continue
        consider(up(box))
        consider(up(snap_corners(blurred, box)))
    return found


def find_chessboard_corners(img: GrayImage) -> BoardCorners | None:
    grad_y = _gradient_rows(img)
    grad_x = _gradient_cols(img)
    hough_rows = _hough_response(grad_y, "rows")
    hough_cols = _hough_response(grad_x, "cols")

    candidates_y = _ranked_peak_sequences(hough_rows)
    candidates_x = _ranked_peak_sequences(hough_cols)
    lines_y = candidates_y[0].trimmed if candidates_y else None
    lines_x = candidates_x[0].trimmed if candidates_x else None

    if lines_x and not lines_y:
        result = _reconstruct_from_candidates(img, candidates_x, "x")
        return _repair_parity(img, result) if result else None
    if lines_y and not lines_x:
        result = _reconstruct_from_candidates(img, candidates_y, "y")
        return _repair_parity(img, result) if result else None
    if not lines_x or not lines_y:
        return None

    dx = _median([lines_x[i + 1] - lines_x[i] for i in range(len(lines_x) - 1)])
    dy = _median([lines_y[i + 1] - lines_y[i] for i in range(len(lines_y) - 1)])

    sub_x = [lines_x[k:k + 7] for k in range(0, len(lines_x) - 6)]
    sub_y = [lines_y[k:k + 7] for k in range(0, len(lines_y) - 6)]

    best: BoardCorners | None = None
    best_score = float("-inf")
    for sx in sub_x:
        for sy in sub_y:
            x0 = js_round(sx[0] - dx)
            x1 = js_round(sx[6] + dx)
            y0 = js_round(sy[0] - dy)
            y1 = js_round(sy[6] + dy)
            score = _checkerboard_score(img, x0, y0, x1, y1)
            if score > best_score:
                best_score = score
                best = BoardCorners(x0, y0, x1, y1)
    return _repair_parity(img, best) if best else None
