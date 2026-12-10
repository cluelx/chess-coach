"""Unified, versioned Stockfish service.

This is the single search boundary used by review, the shared analysis board,
real-time evaluation and the coach tools.  It deliberately does not live-search
the same position at every ply: a game review performs exactly one MultiPV-1
search per position and reuses the adjacent result for both the played move and
the recommendation.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import queue
import tempfile
import threading
import time
from contextlib import contextmanager
from functools import wraps

import chess
import chess.engine

from . import db, engine

ANALYSIS_VERSION = "engine-service-v3"
CLASSIFIER_VERSION = "winchance-v2"
DEFAULT_REVIEW_DEPTH = 20
DEFAULT_REALTIME_TARGET = 30
MAX_DEPTH = 40

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET_DIR = os.path.join(ROOT, "data", ".engine-budget")
REALTIME_FLAG = os.path.join(BUDGET_DIR, "realtime.priority")

# Win-chance loss thresholds in percentage points (Lichess-style).  The values
# are versioned: persisted results keep the classifier version they used.
THRESHOLDS = {
    "best": 0.5,
    "good": 2.0,
    "normal": 5.0,
    "inaccuracy": 10.0,
    "mistake": 20.0,
}
CLASSIFICATIONS = ("best", "good", "normal", "inaccuracy", "mistake", "blunder")


# ---------------------------------------------------------------------------
# Configuration and globally bounded resources
# ---------------------------------------------------------------------------


def _env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(os.environ.get(name, default))))
    except (TypeError, ValueError):
        return default


THREADS = _env_int("CHESS_ENGINE_THREADS", 1, 1, 32)
HASH_MB = _env_int("CHESS_ENGINE_HASH", 128, 16, 4096)
MAX_CONCURRENCY = _env_int("CHESS_ENGINE_CONCURRENCY", 1, 1, 8)


def settings():
    defaults = {"review_depth": 20, "realtime_depth": 30, "threads": THREADS,
                "hash_mb": HASH_MB, "concurrency": MAX_CONCURRENCY}
    try:
        db.execute("CREATE TABLE IF NOT EXISTS engine_settings(id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        row = db.one("SELECT payload FROM engine_settings WHERE id=1")
        if row: defaults.update(json.loads(row["payload"]))
    except Exception:
        pass
    return defaults


def _ensure_dir() -> None:
    os.makedirs(BUDGET_DIR, exist_ok=True)


def _realtime_pending():
    _ensure_dir()
    for name in os.listdir(BUDGET_DIR):
        if not name.startswith("rt-"): continue
        try:
            if time.time() - os.path.getmtime(os.path.join(BUDGET_DIR,name)) < 10: return True
        except FileNotFoundError:
            continue
    return False


@contextmanager
def _process_slot(priority="batch", token=None):
    """OS-owned locks release even when a worker is killed. Never steal live slots."""
    _ensure_dir()
    handle = None
    while handle is None:
        if token and token.cancelled:
            raise InterruptedError("cancelled")
        if priority == "batch" and _realtime_pending():
            time.sleep(.03)
            continue
        for index in range(settings()["concurrency"]):
            candidate = open(os.path.join(BUDGET_DIR, f"budget-{index}.lock"), "a+b")
            candidate.seek(0); candidate.write(b"0"); candidate.flush(); candidate.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(candidate.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(candidate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                handle = candidate
                break
            except OSError:
                candidate.close()
        if handle is None:
            time.sleep(.03)
    try:
        yield
    finally:
        handle.close()


# ---------------------------------------------------------------------------
# Scores and classification
# ---------------------------------------------------------------------------


def win_chance_white(cp: int | None, mate: int | None = None) -> float:
    """Return White's expected score in percentage points."""
    if mate is not None:
        if mate == 0:
            return 0.0 if cp is not None and cp < 0 else 100.0
        return 100.0 if mate > 0 else 0.0
    if cp is None:
        return 50.0
    value = max(-1500, min(1500, int(cp)))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * value)) - 1.0)


def win_chance_for(score: dict, color: bool) -> float:
    white = win_chance_white(score.get("cp"), score.get("mate"))
    return white if color == chess.WHITE else 100.0 - white


def classification(loss: float, best_played: bool = False) -> str:
    if best_played:
        return "best"
    if loss <= THRESHOLDS["good"]:
        return "good"
    if loss <= THRESHOLDS["normal"]:
        return "normal"
    if loss <= THRESHOLDS["inaccuracy"]:
        return "inaccuracy"
    if loss <= THRESHOLDS["mistake"]:
        return "mistake"
    return "blunder"


def _score_payload(cp: int | None, mate: int | None) -> dict:
    white = {"cp": cp, "mate": mate}
    if cp is None:
        black = {"cp": None, "mate": None}
    else:
        black = {"cp": -cp, "mate": None if mate is None else -mate}
    return {"white": white, "black": black,
            "win_chance_white": round(win_chance_white(cp, mate), 3),
            "win_chance_black": round(100.0 - win_chance_white(cp, mate), 3)}


def _eval_text(cp: int | None, mate: int | None) -> str:
    if mate is not None:
        if mate == 0:
            return "+M0" if cp is not None and cp>0 else "-M0"
        return f"+M{mate}" if mate > 0 else f"-M{abs(mate)}"
    if cp is None:
        return "—"
    if abs(cp) >= 9000:
        return "胜势" if cp > 0 else "败势"
    return f"{cp / 100.0:+.1f}"


def _pv_san(board: chess.Board, pv: list[chess.Move]) -> list[str]:
    probe = board.copy(stack=False)
    out = []
    for move in pv:
        try:
            out.append(probe.san(move))
            probe.push(move)
        except (ValueError, AssertionError):
            break
    return out


def _terminal(board: chess.Board) -> dict | None:
    """Automatic terminal states. Claim rights are returned separately, never forced."""
    if board.is_checkmate():
        # The side to move is checkmated.  UCI would report mate 0 here.
        white_cp = -10000 if board.turn == chess.WHITE else 10000
        return {"kind": "checkmate", "terminal": True, "claimable": False,
                "cp": white_cp, "mate": 0, "status": "checkmate",
                "result": "0-1" if board.turn == chess.WHITE else "1-0"}
    if board.is_stalemate():
        return {"kind": "stalemate", "terminal": True, "claimable": False,
                "cp": 0, "mate": None, "status": "draw", "result": "1/2-1/2"}
    if board.is_insufficient_material():
        return {"kind": "insufficient_material", "terminal": True, "claimable": False,
                "cp": 0, "mate": None, "status": "draw", "result": "1/2-1/2"}
    if board.is_seventyfive_moves():
        return {"kind": "seventyfive_moves", "terminal": True, "claimable": False,
                "cp": 0, "mate": None, "status": "draw", "result": "1/2-1/2"}
    if board.is_fivefold_repetition():
        return {"kind": "fivefold_repetition", "terminal": True, "claimable": False,
                "cp": 0, "mate": None, "status": "draw", "result": "1/2-1/2"}
    return None


def _terminal_result(board: chess.Board, cache_key: str) -> dict:
    state = _terminal(board)
    assert state is not None
    score = _score_payload(state["cp"], state["mate"])
    return {
        "status": "ok", "fen": board.fen(), "terminal": state["terminal"],
        "terminal_kind": state["kind"], "result": state["result"],
        "draw_claim": state["claimable"], "scores": score,
        "cp": state["cp"], "mate": state["mate"],
        "eval": _eval_text(state["cp"], state["mate"]),
        "best_uci": None, "best_san": None, "pv_uci": [], "pv_san": [],
        "candidates": [], "side_to_move": chess.COLOR_NAMES[board.turn],
        "depth": 0, "multipv": 0, "engine": None,
        "metadata": {"analysis_version": ANALYSIS_VERSION, "classifier_version": CLASSIFIER_VERSION,
                     "cache_key": cache_key, "search": "not_run_terminal", "search_attempts": 0},
    }


# ---------------------------------------------------------------------------
# Board/history handling
# ---------------------------------------------------------------------------


def replay(initial: str | None, history: list[str] | None, fen: str | None = None) -> chess.Board:
    if initial:
        board = chess.Board(initial)
        if not board.is_valid():
            raise ValueError("起始局面非法")
        for uci in history or []:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                raise ValueError(f"变化包含非法走法：{uci}")
            board.push(move)
        if fen and board.fen() != chess.Board(fen).fen():
            raise ValueError("FEN 与走法历史不一致")
        return board
    if not fen:
        raise ValueError("需要 FEN 或初始局面与走法历史")
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("局面非法")
    return board


def _cache_key(board: chess.Board, initial: str | None, history: list[str] | None,
               depth: int, multipv: int, root_moves: list[str] | None, config=None) -> str:
    config = config or settings()
    payload = {
        "version": ANALYSIS_VERSION,
        "engine_binary": [(engine.find_binary() or ""), os.path.getmtime(engine.find_binary()) if engine.find_binary() else None],
        "initial": initial or board.fen(),
        "history": list(history or []),
        "fen": board.fen(),
        "depth": depth,
        "multipv": multipv,
        "root_moves": list(root_moves or []),
        "threads": config["threads"],
        "hash": config["hash_mb"],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _cache_table() -> None:
    db.execute(
        "CREATE TABLE IF NOT EXISTS engine_analysis_cache("
        "cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at REAL NOT NULL,"
        "last_used REAL NOT NULL, hits INTEGER NOT NULL DEFAULT 0)"
    )


def _cache_get(cache_key: str, base_key=None, minimum=0) -> dict | None:
    try:
        _cache_table()
        row = db.one("SELECT payload FROM engine_analysis_cache WHERE cache_key=?", (cache_key,))
        if not row and base_key:
            row = db.one("SELECT payload FROM engine_analysis_cache WHERE json_extract(payload,'$.metadata.position_key')=? AND json_extract(payload,'$.depth')>=? ORDER BY json_extract(payload,'$.depth') DESC LIMIT 1",(base_key,minimum))
        if not row:
            return None
        db.execute("UPDATE engine_analysis_cache SET last_used=?,hits=hits+1 WHERE cache_key=?",
                   (time.time(), cache_key))
        payload = json.loads(row["payload"])
        payload["cache"] = {"hit": True, "key": cache_key}
        return payload
    except Exception:
        return None


def _cache_put(cache_key: str, payload: dict) -> None:
    try:
        _cache_table()
        clean = {key: value for key, value in payload.items() if key != "cache"}
        db.execute(
            "INSERT OR REPLACE INTO engine_analysis_cache"
            "(cache_key,payload,created_at,last_used,hits) VALUES(?,?,?,?,COALESCE("
            "(SELECT hits FROM engine_analysis_cache WHERE cache_key=?),0))",
            (cache_key, json.dumps(clean, ensure_ascii=False), time.time(), time.time(), cache_key),
        )
    except Exception:
        pass


# ---------------------------------------------------------------------------
# One position, one search
# ---------------------------------------------------------------------------


def _candidate(board: chess.Board, info: dict, rank: int) -> dict:
    score = info.get("score")
    cp = mate = None
    if score is not None:
        white = score.pov(chess.WHITE)
        mate = white.mate()
        cp = white.score()
        if mate is not None:
            # Normalise mate 0 (the side to move is already mated).
            if mate == 0:
                cp = -10000 if board.turn == chess.WHITE else 10000
            else:
                cp = (10000 - min(abs(mate), 30) * 10) * (1 if mate > 0 else -1)
        elif cp is not None:
            cp = int(cp)
    pv = list(info.get("pv") or [])
    return {
        "rank": rank,
        "uci": pv[0].uci() if pv else None,
        "san": board.san(pv[0]) if pv and pv[0] in board.legal_moves else None,
        "pv_uci": [move.uci() for move in pv],
        "pv_san": _pv_san(board, pv),
        "cp_white": cp,
        "mate_white": mate,
        "scores": _score_payload(cp, mate),
        "eval": _eval_text(cp, mate),
        "depth": info.get("depth"),
        "seldepth": info.get("seldepth"),
        "nodes": info.get("nodes"),
        "nps": info.get("nps"),
        "time_ms": (info.get("time") or 0) * 1000,
        "bound": bool(info.get("lowerbound") or info.get("upperbound")),
    }


def _priority_search(function):
    @wraps(function)
    def run(*args, **kwargs):
        if kwargs.get("priority", "realtime") != "realtime":
            return function(*args, **kwargs)
        _ensure_dir()
        flag=os.path.join(BUDGET_DIR,f"rt-{os.getpid()}-{threading.get_ident()}-{time.time_ns()}")
        done=threading.Event()
        def heartbeat():
            while not done.is_set():
                with open(flag,"w") as handle:handle.write(str(time.time()))
                done.wait(1)
        with open(flag,"w") as handle:handle.write(str(time.time()))
        worker=threading.Thread(target=heartbeat,daemon=True);worker.start()
        try:return function(*args, **kwargs)
        finally:
            done.set();worker.join(2)
            try:os.remove(flag)
            except OSError:pass
    return run


@_priority_search
def analyse_position(fen: str | None = None, *, initial: str | None = None,
                     history: list[str] | None = None, depth: int = DEFAULT_REVIEW_DEPTH,
                     multipv: int = 1, use_cache: bool = True, priority: str = "realtime",
                     token: "CancelToken | None" = None, root_moves: list[str] | None = None,
                     progress=None) -> dict:
    """Search exactly one position and return both-colour scores and PVs."""
    depth = max(1, min(MAX_DEPTH, int(depth)))
    multipv = max(1, min(5, int(multipv)))
    runtime_config = settings()
    board = replay(initial, history, fen)
    cache_key = _cache_key(board, initial, history, depth, multipv, root_moves, runtime_config)
    terminal = _terminal(board)
    if terminal:
        return _terminal_result(board, cache_key)
    if use_cache:
        cached = _cache_get(cache_key, _cache_key(board, initial, history, 0, multipv, root_moves, runtime_config), depth)
        if cached:
            cached["status"] = "ok"
            cached["fen"] = board.fen()
            return cached

    path = engine.find_binary()
    if not path:
        return {"status": "unavailable", "fen": board.fen(), "error": "Stockfish not installed"}
    token = token or CancelToken()
    started = time.time()
    raw = []
    attempts = 0
    engine_id = {}
    while not token.cancelled:
        preempted = threading.Event()
        finished = threading.Event()
        try:
            with _process_slot(priority, token):
                with chess.engine.SimpleEngine.popen_uci(path, timeout=120) as eng:
                    eng.configure({"Threads": runtime_config["threads"], "Hash": runtime_config["hash_mb"]})
                    engine_id = dict(eng.id)
                    with eng.analysis(board, chess.engine.Limit(depth=depth), multipv=multipv,
                                      root_moves=[board.parse_uci(u) for u in root_moves] if root_moves else None,
                                      info=chess.engine.INFO_ALL) as search:
                        attempts += 1
                        token.bind(search)
                        def watch():
                            while not finished.wait(.03):
                                if token.cancelled or (priority == "batch" and _realtime_pending()):
                                    if not token.cancelled:
                                        preempted.set()
                                    search.stop()
                                    break
                        watcher = threading.Thread(target=watch, daemon=True)
                        watcher.start()
                        for update in search:
                            if progress and update.get("pv") and update.get("score"):
                                accumulated = dict(search.multipv[0])
                                candidate = _candidate(board, accumulated, 1)
                                progress({"status": "ok", "fen": board.fen(), "depth": candidate["depth"],
                                          "eval": candidate["eval"], "cp": candidate["cp_white"],
                                          "mate": candidate["mate_white"], "scores": candidate["scores"],
                                          "pv_uci": candidate["pv_uci"], "pv_san": candidate["pv_san"],
                                          "best_uci": candidate["uci"], "best_san": candidate["san"], "multipv": 1})
                        raw = list(search.multipv)
                        finished.set()
                        watcher.join(timeout=1)
                        token.bind(None)
            if not preempted.is_set():
                break
        except InterruptedError:
            break
        except (chess.engine.EngineError, TimeoutError, OSError) as exc:
            return {"status": "unavailable", "fen": board.fen(), "error": str(exc)}
        finally:
            finished.set()
            token.bind(None)
    if token.cancelled and not any(info.get("pv") and info.get("score") for info in raw):
        return {"status": "cancelled", "fen": board.fen()}

    infos = raw if isinstance(raw, list) else [raw]
    candidates = [_candidate(board, info, index + 1) for index, info in enumerate(infos) if info]
    best = candidates[0] if candidates else {}
    elapsed = round((time.time() - started) * 1000)
    result = {
        "status": "ok",
        "fen": board.fen(),
        "terminal": False,
        "terminal_kind": None,
        "draw_claim": board.can_claim_draw(),
        "side_to_move": chess.COLOR_NAMES[board.turn],
        "scores": best.get("scores", {"white": {"cp": None, "mate": None},
                                       "black": {"cp": None, "mate": None},
                                       "win_chance_white": 50.0, "win_chance_black": 50.0}),
        "cp": best.get("cp_white"),
        "mate": best.get("mate_white"),
        "eval": best.get("eval", "—"),
        "best_uci": best.get("uci"),
        "best_san": best.get("san"),
        "pv_uci": best.get("pv_uci", []),
        "pv_san": best.get("pv_san", []),
        "candidates": candidates,
        "depth": best.get("depth", depth),
        "multipv": multipv,
        "engine": {
            "name": engine_id.get("name", "Stockfish"),
            "id": engine_id,
        },
        "metadata": {
            "analysis_version": ANALYSIS_VERSION,
            "classifier_version": CLASSIFIER_VERSION,
            "cache_key": cache_key,
            "threads": runtime_config["threads"],
            "hash_mb": runtime_config["hash_mb"],
            "multipv": multipv,
            "requested_depth": depth,
            "position_key": _cache_key(board, initial, history, 0, multipv, root_moves, runtime_config),
            "elapsed_ms": elapsed,
            "search_attempts": attempts,
            "interrupted": token.cancelled,
            "priority": priority,
            "score_perspective": "white",
            "history_aware": bool(initial and history),
            "root_moves": list(root_moves or []),
        },
    }
    if use_cache:
        cache_key = _cache_key(board,initial,history,result["depth"],multipv,root_moves,runtime_config)
        result["metadata"]["cache_key"]=cache_key
        _cache_put(cache_key, result)
        result["cache"] = {"hit": False, "key": cache_key}
    return result


# ---------------------------------------------------------------------------
# Whole-game review: one search per position, adjacent reuse
# ---------------------------------------------------------------------------


def _actual_line(board: chess.Board, played: chess.Move, game_moves: list[chess.Move],
                 length: int) -> list[chess.Move]:
    """Exactly played continuation, never an engine search."""
    path = [played]
    probe = board.copy(stack=False)
    probe.push(played)
    for move in game_moves:
        if len(path) >= length:
            break
        if move not in probe.legal_moves:
            break
        path.append(move)
        probe.push(move)
    return path


def _evidence_tag(board: chess.Board, recommended: dict, played: chess.Move, played_uci: str,
                  loss: float) -> str | None:
    if recommended.get("uci") == played_uci or loss < THRESHOLDS["inaccuracy"]:
        return None
    if recommended.get("mate_white") is not None and recommended["mate_white"] * (1 if board.turn else -1) > 0:
        return "missed_opportunity_mate"
    pv = recommended.get("pv_uci") or []
    if pv:
        try:
            first = chess.Move.from_uci(pv[0])
            if first in board.legal_moves and board.is_capture(first):
                return "missed_opportunity_capture"
        except ValueError:
            pass
    return None


def analyse_game(initial: str, moves: list[str], *, depth: int = DEFAULT_REVIEW_DEPTH,
                 token: "CancelToken | None" = None, priority: str = "batch",
                 use_cache: bool = True, progress=None) -> dict:
    """Analyse every position once and derive both-side move classifications."""
    board = chess.Board(initial)
    if not board.is_valid():
        raise ValueError("起始局面非法")
    boards = [board.copy()]
    game_moves: list[chess.Move] = []
    for index, uci in enumerate(moves):
        move = chess.Move.from_uci(uci)
        if move not in boards[-1].legal_moves:
            raise ValueError(f"第 {index + 1} 步非法：{uci}")
        next_board = boards[-1].copy()
        next_board.push(move)
        boards.append(next_board)
        game_moves.append(move)

    analyses = []
    for index, position in enumerate(boards):
        if token is not None and token.cancelled:
            return {"status": "cancelled", "moves": [], "positions": analyses}
        if progress is not None:
            progress({"stage": "position", "done": index, "total": len(boards)})
        analyses.append(
            analyse_position(initial=initial, history=moves[:index], depth=depth,
                             multipv=1, use_cache=use_cache, priority=priority,
                             token=token)
        )

    rows = []
    for index, move in enumerate(game_moves):
        before = analyses[index]
        after = analyses[index + 1]
        before_score = {"cp": before.get("cp"), "mate": before.get("mate")}
        after_score = {"cp": after.get("cp"), "mate": after.get("mate")}
        mover = boards[index].turn
        wc_before = win_chance_for(before_score, mover)
        wc_after = win_chance_for(after_score, mover)
        loss = max(0.0, wc_before - wc_after)
        best_played = before.get("best_uci") == move.uci()
        if best_played:
            loss = 0.0
        cls = classification(loss, best_played) if before.get("cp") is not None and after.get("cp") is not None else "unknown"
        recommended = (before.get("candidates") or [{}])[0] if before.get("candidates") else {}
        pv_len = max(2, len(recommended.get("pv_uci") or []))
        actual = [chess.Move.from_uci(u) for u in before.get("pv_uci",[])] if best_played and before.get("pv_uci") else [move, *[chess.Move.from_uci(u) for u in after.get("pv_uci", [])]]
        tag = _evidence_tag(boards[index], recommended, move, move.uci(), loss)
        importance = loss + min(10,abs((before.get("cp") or 0)-(after.get("cp") or 0))/100)
        importance += 5 if 25 <= wc_before <= 75 else 0
        importance += 8 if boards[index].is_check() or boards[index].gives_check(move) else 0
        importance += 12 if before.get("mate") != after.get("mate") and (before.get("mate") is not None or after.get("mate") is not None) else 0
        rows.append({
            "ply": index + 1,
            "uci": move.uci(),
            "san": boards[index].san(move),
            "side": chess.COLOR_NAMES[mover],
            "fen_before": boards[index].fen(),
            "fen_after": boards[index + 1].fen(),
            "move_no": boards[index].fullmove_number,
            "cp_before": before.get("cp"),
            "cp_after": after.get("cp"),
            "mate_before": before.get("mate"),
            "mate_after": after.get("mate"),
            "eval_before": before.get("eval", "—"),
            "eval_after": after.get("eval", "—"),
            "win_chance_before": round(wc_before, 3),
            "win_chance_after": round(wc_after, 3),
            "win_chance_loss": round(loss, 3),
            "importance_score":round(importance,3),
            "loss": round(max(-1200.0, min(1200.0, ((before.get("cp") or 0) - (after.get("cp") or 0)) * (1 if mover else -1))), 1),
            "loss_cp": round(max(-1200.0, min(1200.0, ((before.get("cp") or 0) - (after.get("cp") or 0)) * (1 if mover else -1))), 1),
            "classification": cls,
            "tag": {"inaccuracy": "inaccuracy", "mistake": "mistake",
                    "blunder": "blunder", "best": "best", "good": "good", "normal": "normal"}.get(cls),
            "missed_opportunity": tag,
            "best_played": best_played,
            "best": {
                "uci": recommended.get("uci"),
                "san": recommended.get("san"),
                "from": (recommended.get("uci") or "")[:2],
                "to": (recommended.get("uci") or "")[2:4],
                "pv_uci": recommended.get("pv_uci") or [],
                "pv_san": recommended.get("pv_san") or [],
            } if recommended.get("uci") else None,
            "best_is_played": best_played,
            "played_pv_uci": [item.uci() for item in actual],
            "played_pv_san": _pv_san(boards[index], actual),
            "played_pv_is_actual": False,
            "actual_game_continuation": moves[index:],
            "recommended_pv_uci": recommended.get("pv_uci") or [],
            "recommended_pv_san": recommended.get("pv_san") or [],
            "recommended_pv_is_hypothetical": True,
            "pv_after": after.get("pv_uci") or [],
            "engine_before": before,
            "engine_after": after,
        })
        rows[-1]["turning_point"] = cls in ("mistake", "blunder") or tag is not None

    return {
        "status": "ok" if analyses and all(item.get("status") == "ok" for item in analyses) else "partial",
        "initial": initial,
        "moves": rows,
        "positions": analyses,
        "metadata": {
            "analysis_version": ANALYSIS_VERSION,
            "classifier_version": CLASSIFIER_VERSION,
            "depth": depth,
            "searches": sum(0 if a.get("cache",{}).get("hit") else a.get("metadata",{}).get("search_attempts",1) for a in analyses),
            "positions": len(analyses),
            "method": "one_search_per_position_adjacent_reuse",
            "priority": priority,
        },
    }


# ---------------------------------------------------------------------------
# Cancellation, progressive real-time sessions, stale protection
# ---------------------------------------------------------------------------


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._search = None
        self._lock = threading.Lock()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def bind(self, search):
        with self._lock:
            self._search = search
            if search is not None and self.cancelled:
                search.stop()

    def cancel(self) -> None:
        self._event.set()
        with self._lock:
            if self._search is not None:
                self._search.stop()


class RealtimeSearch:
    def __init__(self, fen: str | None = None, *, initial: str | None = None,
                 history: list[str] | None = None, target: int = DEFAULT_REALTIME_TARGET,
                 multipv: int = 1) -> None:
        self.fen = fen
        self.initial = initial
        self.history = list(history or [])
        self.target = max(1, min(MAX_DEPTH, int(target)))
        self.multipv = 1  # MultiPV 1 is a hard contract for progressive work.
        self.token = CancelToken()
        self.thread: threading.Thread | None = None
        self.updates: queue.Queue = queue.Queue()
        self.latest: dict | None = None
        self.last_depth = 0
        self.state = "idle"
        self.started_at = None
        self.error = None

    def _run(self) -> None:
        self.state = "running"
        self.started_at = time.time()
        _ensure_dir()
        flag = os.path.join(BUDGET_DIR, f"rt-{os.getpid()}-{id(self)}")
        heartbeat_done = threading.Event()
        def heartbeat():
            while not heartbeat_done.is_set():
                with open(flag, "w") as handle:
                    handle.write(str(time.time()))
                heartbeat_done.wait(1)
        beat = threading.Thread(target=heartbeat, daemon=True)
        beat.start()
        def progress(result):
            if not self.token.cancelled and (result.get("depth") or 0)>=self.last_depth:
                self.latest = result
                self.last_depth = result.get("depth") or 0
        try:
            board=replay(self.initial,self.history,self.fen)
            cached=_cache_get("",_cache_key(board,self.initial,self.history,0,1,None),1)
            if cached:
                self.latest=cached;self.last_depth=cached.get("depth",0)
            result = analyse_position(self.fen, initial=self.initial, history=self.history,
                                      depth=self.target, multipv=1, priority="realtime",
                                      token=self.token, progress=progress)
            if not self.token.cancelled:
                self.latest = result
                self.last_depth = result.get("depth", 0)
                if result.get("status") != "ok":
                    self.error = result.get("error", result.get("status"))
        except Exception as exc:
            self.error = str(exc)
        finally:
            heartbeat_done.set(); beat.join(timeout=2)
            try:
                os.remove(flag)
            except OSError:
                pass
            self.state = "cancelled" if self.token.cancelled else "error" if self.error else "done"

    def start(self) -> dict:
        if self.thread and self.thread.is_alive():
            return self.snapshot()
        self.token = CancelToken()
        self.state = "queued"
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self.snapshot()

    def stop(self) -> dict:
        self.token.cancel()
        return self.snapshot()

    def resume(self, target: int | None = None) -> dict:
        if target is not None:
            self.target = max(self.last_depth + 1, min(MAX_DEPTH, int(target)))
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
        return self.start()

    def snapshot(self) -> dict:
        return {
            "state": self.state,
            "target": self.target,
            "last_depth": self.last_depth,
            "latest": self.latest,
            "error": self.error,
            "queued": self.updates.qsize(),
        }


class RealtimeManager:
    def __init__(self) -> None:
        self.sessions: dict[str, RealtimeSearch] = {}
        self.last_request: int | None = None
        self.lock = threading.Lock()

    def start(self, request_id: int | None, **kwargs) -> dict:
        with self.lock:
            client_key = kwargs.pop("client_id", "default")
            if request_id is not None and request_id <= getattr(self, "requests", {}).get(client_key, -1):
                return {"status": "stale", "latest_request": self.last_request}
            if request_id is not None:
                self.last_request = request_id
                if not hasattr(self, "requests"): self.requests = {}
                self.requests[client_key] = request_id
            session_id = kwargs.pop("session_id", None) or hashlib.sha256(
                f"{time.time()}:{request_id}".encode()).hexdigest()[:16]
            for old_key, old_session in list(self.sessions.items()):
                if getattr(old_session, "client_id", None) == client_key:
                    old_session.stop()
                    if old_key != session_id: self.sessions.pop(old_key, None)
            old = self.sessions.pop(session_id, None)
            if old:
                old.stop()
            session = RealtimeSearch(**kwargs)
            session.client_id = client_key
            self.sessions[session_id] = session
            result = session.start()
            result.update(status="started", session_id=session_id,
                          analysis_version=ANALYSIS_VERSION)
            return result

    def stop(self, session_id: str) -> dict:
        session = self.sessions.get(session_id)
        if not session:
            return {"status": "missing"}
        result = session.stop()
        result["status"] = "stopped"
        return result

    def resume(self, session_id: str, target: int | None = None) -> dict:
        session = self.sessions.get(session_id)
        if not session:
            return {"status": "missing"}
        result = session.resume(target)
        result["status"] = "resumed"
        return result

    def status(self, session_id: str) -> dict:
        session = self.sessions.get(session_id)
        if not session:
            return {"status": "missing"}
        return {"status": "ok", **session.snapshot()}


REALTIME = RealtimeManager()
