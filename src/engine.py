"""Stockfish 引擎封装（可选组件）。

这一层只做两件事：
  1) 给整盘棋的每个局面打一个分数 —— 用来画评估曲线、找真正的转折点
  2) 给每个局面一个「最优解」 —— 用来在棋盘上画“更优走法”箭头

它不是语言模型：Stockfish 是传统的 alpha-beta 搜索 + 小型局面评估函数（NNUE），
本地二进制运行，不联网、不调用任何 API。没有引擎文件时，复盘会退回到纯规则检测。
"""

from __future__ import annotations

import os
from collections import OrderedDict
import threading

import chess
import chess.engine

from . import paths

ROOT = str(paths.app_root())
SEARCH_DIRS = [str(d) for d in paths.engine_dirs()]

_lock = threading.Lock()
_engine: chess.engine.SimpleEngine | None = None
_failed = False


def find_binary() -> str | None:
    env = os.environ.get("CHESS_ENGINE")
    if env and os.path.exists(env):
        return env
    for d in paths.engine_dirs():
        if not d.is_dir():
            continue
        for name in sorted(os.listdir(d)):
            lower = name.lower()
            if not lower.startswith("stockfish"):
                continue
            full = d / name
            if not full.is_file():
                continue
            if os.name == "nt":
                if lower.endswith(".exe"):
                    return str(full)
            else:
                if lower.endswith((".exe", ".txt", ".md", ".json", ".zip")):
                    continue
                if os.access(full, os.X_OK):
                    return str(full)
    return None


def available() -> bool:
    return find_binary() is not None


def info() -> dict:
    path = find_binary()
    if not path:
        return {"available": False, "path": None, "name": None}
    try:
        shown = os.path.relpath(path, ROOT)
    except ValueError:
        shown = path
    return {"available": True, "path": shown, "name": "Stockfish"}


def _get() -> chess.engine.SimpleEngine | None:
    global _engine, _failed
    if _engine is not None:
        return _engine
    if _failed:
        return None
    path = find_binary()
    if not path:
        _failed = True
        return None
    try:
        eng = chess.engine.SimpleEngine.popen_uci(path)
        # The unified service sets the same bounds for every process.  Keeping
        # one thread and a bounded hash avoids multiplying CPU/memory across
        # review workers and subprocesses.
        try:
            threads = max(1, min(32, int(os.environ.get("CHESS_ENGINE_THREADS", "1"))))
            hash_mb = max(16, min(4096, int(os.environ.get("CHESS_ENGINE_HASH", "128"))))
        except (TypeError, ValueError):
            threads, hash_mb = 1, 128
        eng.timeout = 60
        try:
            eng.configure({"Threads": threads, "Hash": hash_mb})
        except Exception:
            pass
        _engine = eng
        return eng
    except Exception:
        _failed = True
        return None


def _reset() -> None:
    global _engine, _failed
    with _lock:
        try:
            if _engine is not None:
                _engine.quit()
        except Exception:
            try:
                _engine.close()
            except Exception:
                pass
        _engine = None
        _failed = False


def shutdown() -> None:
    global _engine
    with _lock:
        if _engine is not None:
            try:
                _engine.quit()
            except Exception:
                pass
            _engine = None


def _score_pov(info: dict, board: chess.Board) -> tuple[int, int | None]:
    """返回 (白方视角的厘兵分, 将杀步数或 None)。mate 统一折算成 ±10000。"""
    score = info.get("score")
    if score is None:
        return 0, None
    white = score.pov(chess.WHITE)
    mate = white.mate()
    if mate is not None:
        # 距离越近分越极端，避免曲线因为 mate 距离抖动
        return (10000 - abs(mate) * 10) * (1 if mate > 0 else -1), mate
    return max(-1500, min(1500, white.score() or 0)), None


def serialise_info(value):
    """Lossless JSON representation of the UCI info exposed by python-chess."""
    if isinstance(value, chess.engine.PovScore):
        return {"perspective": "white", "cp": value.white().score(), "mate": value.white().mate()}
    if isinstance(value, chess.Move):
        return value.uci()
    if isinstance(value, chess.engine.PovWdl):
        wdl = value.white()
        return {"perspective": "white", "wins": wdl.wins, "draws": wdl.draws, "losses": wdl.losses}
    if isinstance(value, dict):
        return {str(k): serialise_info(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialise_info(v) for v in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return str(value)


def analyse_positions(
    fens: list[str],
    per_move: float = 0.12,
    multipv: int = 1,
    depth: int | None = None,
) -> list[dict]:
    """逐个局部分析。返回与 fens 等长的列表。

    每项：{cp, mate, best_uci, best_san, pv_san}
    cp 为白方视角厘兵分（正=白优）。
    """
    eng = _get()
    if eng is None or not fens:
        return []

    out: list[dict] = []
    for fen in fens:
        try:
            board = chess.Board(fen)
        except ValueError:
            out.append({"cp": None, "mate": None, "best_uci": None, "best_san": None, "pv_san": []})
            continue
        if not board.is_valid():
            # 局面本身非法（比如上一手把王走到被将军的位置）：不交给引擎，避免它崩溃
            out.append({"cp": None, "mate": None, "best_uci": None, "best_san": None, "pv_san": []})
            continue
        if board.is_game_over(claim_draw=False):
            # 终局：将杀按行棋方判负
            if board.is_checkmate():
                cp = -10000 if board.turn == chess.WHITE else 10000
            else:
                cp = 0
            out.append({"cp": cp, "mate": None, "best_uci": None, "best_san": None, "pv_san": []})
            continue
        try:
            limit = chess.engine.Limit(depth=depth) if depth else chess.engine.Limit(time=per_move)
            with _lock:
                info = eng.analyse(board, limit, multipv=multipv)
        except Exception:
            out.append({"cp": None, "mate": None, "best_uci": None, "best_san": None, "pv_san": []})
            # 引擎可能已经退出：丢掉这个进程，下次重新拉起
            _reset()
            continue
        if isinstance(info, dict):
            info = [info]
        best = info[0] if info else {}
        cp, mate = _score_pov(best, board)
        pv = best.get("pv") or []
        pv_san: list[str] = []
        probe = board.copy(stack=False)
        for mv in pv:
            try:
                pv_san.append(probe.san(mv))
                probe.push(mv)
            except Exception:
                break
        best_uci = pv[0].uci() if pv else None
        best_san = pv_san[0] if pv_san else None
        out.append({"cp": cp, "mate": mate, "best_uci": best_uci, "best_san": best_san, "pv_san": pv_san, "pv_uci": [m.uci() for m in pv],
                    "candidates": serialise_info(info), "engine_id": dict(eng.id) if hasattr(eng, "id") else {},
                    "requested_depth": depth, "score_perspective": "white"})
    return out


def best_move(fen: str, per_move: float = 0.2) -> dict | None:
    rows = analyse_positions([fen], per_move=per_move)
    return rows[0] if rows else None


CONCEPT_START_ROUNDS = 7
CONCEPT_FOLLOWUP_ROUNDS = 3
CONCEPT_MAX_ROUNDS = 10


# Both review explanations and the board button use the same main-line search.
REVIEW_REPLY_DEPTH = 20


_review_cache = OrderedDict()
_review_cache_engine = None


def _review_main_line(eng, board: chess.Board, depth: int = REVIEW_REPLY_DEPTH) -> dict:
    global _review_cache_engine
    key = (depth, board.root().fen(), tuple(board.move_stack))
    with _lock:
        if _review_cache_engine is not eng:
            _review_cache.clear()
            _review_cache_engine = eng
        if key in _review_cache:
            _review_cache.move_to_end(key)
            return _review_cache[key]
        # A fresh UCI game keeps earlier searches from changing the next choice.
        info = eng.analyse(board, chess.engine.Limit(depth=depth), game=object())
        if info.get("pv"):
            _review_cache[key] = info
            if len(_review_cache) > 512:
                _review_cache.popitem(last=False)
        return info


def _review_continuation(eng, start: chess.Board, first_info: dict,
                         reply_count: int, depth: int = REVIEW_REPLY_DEPTH, trace=None) -> list[chess.Move]:
    """Re-search from each position, as the board's Engine Reply button does."""
    board = start.copy()
    moves, info = [], first_info
    for ply in range(reply_count):
        if board.is_game_over():
            break
        if ply:
            info = _review_main_line(eng, board, depth)
        if trace is not None:
            trace.append({"fen":board.fen(),"info":serialise_info(info)})
        pv = info.get("pv") or []
        if not pv:
            break
        moves.append(pv[0])
        board.push(pv[0])
    return moves


def _replay_history(initial: str, history: list[str]) -> chess.Board:
    board = chess.Board(initial)
    if not board.is_valid():
        raise ValueError("起始局面非法")
    for uci in history:
        if not board.push_uci(uci):
            raise ValueError("变化不能包含空着")
    return board


def _review_row(root, path):
    board = root.copy()
    san, checkpoints, ply_fens = [], [], []
    for ply, move in enumerate(path, 1):
        san.append(board.san(move))
        board.push(move)
        if ply % 2 == 0:
            checkpoints.append(board.fen())
        ply_fens.append(board.fen())
    return board, {
        "san": san,
        "uci": [move.uci() for move in path],
        "checkpoints": checkpoints,
        "ply_fens": ply_fens,
        "color": chess.COLOR_NAMES[root.turn],
        "checkmate": board.is_checkmate() and board.turn != root.turn,
        "mated": board.is_checkmate() and board.turn == root.turn,
        "terminal": board.is_game_over(),
    }


def comparison_positions(fen: str, recommended: str, played: str, *,
                         initial: str | None = None, history: list[str] | None = None,
                         depth: int = REVIEW_REPLY_DEPTH,
                         reply_counts: tuple[int, int] = (3, 2)) -> dict | None:
    """Branch on configurable top replies; retain a separate best-response line."""
    if not 1 <= depth <= 30 or len(reply_counts) != 2 or any(type(n) is not int or not 1 <= n <= 4 for n in reply_counts):
        raise ValueError("深度须为1–30，两层候选数量须为1–4")
    position = chess.Board(fen)
    if not position.is_valid():
        raise ValueError("局面非法")
    root = position if initial is None else _replay_history(initial, history or [])
    if root.fen() != position.fen():
        raise ValueError("棋步历史与转折点局面不一致")
    moves = [root.parse_uci(uci) for uci in (recommended, played)]
    if not all(moves) or moves[0] == moves[1]:
        raise ValueError("需要两手不同的合法走法")
    eng = _get()
    if eng is None:
        return None

    groups = {}
    try:
        for side, first in zip(("positive", "negative"), moves):
            start, main = _review_row(root, [first])
            rows = []
            groups[side] = {"main": main, "branches": rows, "forced_mate": main["checkmate"],
                            "engine_id":dict(eng.id) if hasattr(eng,"id") else {}}
            if start.is_game_over():
                rows.append(main)
                continue
            best = _review_main_line(eng, start, depth)
            score = best.get("score")
            groups[side]["evaluation_cp"] = score.pov(root.turn).score(mate_score=10000) if score else None
            groups[side]["evaluation_bounded"] = bool(best.get("lowerbound") or best.get("upperbound"))
            searches=[]
            replies = _review_continuation(eng, start, best, 2 * CONCEPT_START_ROUNDS - 1, depth, trace=searches)
            _, main = _review_row(root, [first, *replies])
            score = best.get("score")
            mate = score.pov(root.turn).mate() if score else None
            groups[side]["main"] = main
            groups[side]["root_search"] = serialise_info(best)
            groups[side]["searches"] = searches
            groups[side]["forced_mate"] = (
                mate is not None and mate > 0
                and not best.get("lowerbound") and not best.get("upperbound")
            )

            groups[side]["forced_loss"] = (
                mate is not None and mate < 0
                and not best.get("lowerbound") and not best.get("upperbound")
            )

            def opponent_choices(board, count):
                with _lock:
                    candidates = eng.analyse(
                        board, chess.engine.Limit(depth=depth),
                        multipv=count, game=object(),
                    )
                searches.append({"fen":board.fen(),"info":serialise_info(candidates)})
                return list(dict.fromkeys(
                    info["pv"][0] for info in candidates if info.get("pv")
                ))

            for opponent_move in opponent_choices(start, reply_counts[0]):
                prefix = [first, opponent_move]
                response, row = _review_row(root, prefix)
                if row["terminal"]:
                    rows.append(row)
                    continue
                own_info = _review_main_line(eng, response, depth)
                searches.append({"fen":response.fen(),"info":serialise_info(own_info)})
                own_pv = own_info.get("pv") or []
                if not own_pv:
                    rows.append(row)
                    continue
                prefix.append(own_pv[0])
                second_reply, row = _review_row(root, prefix)
                if row["terminal"]:
                    rows.append(row)
                    continue
                for second_opponent_move in opponent_choices(second_reply, reply_counts[1]):
                    path = [*prefix, second_opponent_move]
                    probe, row = _review_row(root, path)
                    if not row["terminal"]:
                        info = _review_main_line(eng, probe, depth)
                        tail = _review_continuation(
                            eng, probe, info,
                            2 * CONCEPT_START_ROUNDS - len(path), depth, trace=searches,
                        )
                        _, row = _review_row(root, [*path, *tail])
                    rows.append(row)
    except (chess.engine.EngineError, TimeoutError):
        _reset()
        return None
    for group in groups.values():
        group["raw_count"] = len(group["branches"])
        group["branches"] = list({tuple(row["san"]): row for row in group["branches"]}.values())
    return groups


def extend_review_lines(fen, rows, *, initial=None, history=None, depth=REVIEW_REPLY_DEPTH):
    """Extend only branches with an unresolved event, sharing identical prefixes."""
    if not rows:
        return False
    root = chess.Board(fen) if initial is None else _replay_history(initial, history or [])
    eng = _get()
    if eng is None:
        return False
    changed = False
    try:
        for row in {id(row): row for row in rows}.values():
            if row["terminal"] or len(row["san"]) >= 2 * CONCEPT_MAX_ROUNDS:
                continue
            board = root.copy()
            path = [board.push_san(san) for san in row["san"]]
            info = _review_main_line(eng, board, depth)
            tail = _review_continuation(eng, board, info, 2 * CONCEPT_MAX_ROUNDS - len(path), depth, trace=row.setdefault("searches",[]))
            if tail:
                row.update(_review_row(root, [*path, *tail])[1])
                changed = True
    except (chess.engine.EngineError, TimeoutError):
        _reset()
    return changed


def analyse_branch(initial: str, history: list[str], depth: int = REVIEW_REPLY_DEPTH) -> dict:
    board = _replay_history(initial, history)
    if board.is_game_over(claim_draw=False):
        return {"status": "finished", "result": board.result()}
    eng = _get()
    if eng is None:
        return {"status": "unavailable"}
    try:
        info = _review_main_line(eng, board, depth)
        cp, mate = _score_pov(info, board)
        pv = info.get("pv") or []
        if not pv:
            return {"status": "unavailable"}
        return {"status": "ok", "uci": pv[0].uci(), "san": board.san(pv[0]),
                "cp": cp, "mate": mate, "pv": [m.uci() for m in pv]}
    except (chess.engine.EngineError, TimeoutError):
        _reset()
        return {"status": "unavailable"}
