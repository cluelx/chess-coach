"""Decode a saved review using only stored engine PVs.

No search, no branch generation and no extension: this module replays the
persisted actual continuation and the persisted recommended PV, attaches stable
node ids, pieces, squares and material deltas, and reports missing PVs instead
of silently inventing them.
"""

from __future__ import annotations

from functools import lru_cache

import chess

from . import analysis_contract, db, review_features

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
_CONCEPT_CACHE: dict[str, list[dict]] = {}


def _material(board: chess.Board, color: bool) -> int:
    return sum((len(board.pieces(piece, color))-len(board.pieces(piece, not color))) * value for piece, value in VALUES.items())


def _pieces(board: chess.Board) -> dict:
    return {chess.square_name(square): piece.symbol() for square, piece in board.piece_map().items()}


def _static_concepts(fen: str) -> list[dict]:
    if fen in _CONCEPT_CACHE:
        return _CONCEPT_CACHE[fen]
    try:
        result = review_features.inspect_static(fen)
    except Exception:
        return []
    concepts = []
    for rule in result.get("rules", []):
        if rule.get("visualization_status") != "ready":
            continue
        squares = sorted({
            square
            for side in ("white", "black")
            for feature in (rule.get(side) or {}).get("features", []) or []
            for square in feature.get("squares", []) or []
        })
        concepts.append({"name": rule.get("name"), "squares": squares,
                         "status": "static_witness", "source": "existing_static_rule"})
    if len(_CONCEPT_CACHE) > 512:
        _CONCEPT_CACHE.clear()
    _CONCEPT_CACHE[fen] = concepts
    return concepts


def _replay_line(fen: str, sans: list[str], role: str, decision_id: str) -> dict:
    board = chess.Board(fen)
    root_concepts = _static_concepts(board.fen())
    nodes = [{
        "id": analysis_contract.identifier([decision_id, role, 0, board.fen()]),
        "ply": 0, "san": None, "uci": None, "fen": board.fen(),
        "pieces": _pieces(board),
        "squares": sorted({square for concept in root_concepts for square in concept["squares"]}),
        "deltas": {},
        "concepts": root_concepts, "stable": True,
    }]
    events = []
    for index, san in enumerate(sans, 1):
        try:
            move = board.parse_san(san)
        except ValueError:
            break
        mover = board.turn
        before = _material(board, mover)
        capture = board.is_capture(move)
        target = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        board.push(move)
        after = _material(board, mover)
        delta = after - before
        concepts = _static_concepts(board.fen())
        if capture or move.promotion:
            events.append({
                "kind": "capture_gain" if delta > 0 else "material_exchange",
                "ply": index, "side": chess.COLOR_NAMES[mover],
                "target": chess.piece_name(target) if target else "promotion",
                "gain": delta, "scope": "stored_pv",
            })
        if board.is_check():
            events.append({"kind": "mate" if board.is_checkmate() else "check",
                           "ply": index, "side": chess.COLOR_NAMES[mover]})
        nodes.append({
            "id": analysis_contract.identifier([decision_id, role, index, board.fen()]),
            "ply": index, "san": san, "uci": move.uci(), "fen": board.fen(),
            "pieces": _pieces(board),
            "squares": sorted({square for concept in concepts for square in concept["squares"]}),
            "deltas": {"material": delta, "capture": capture,
                       "promotion": bool(move.promotion),
                       "check": board.is_check(), "mate": board.is_checkmate()},
            "concepts": concepts, "stable": True,
        })
    from .move_explanation import _line_events
    events, pending = _line_events(fen, sans, terminal=board.is_game_over())
    return {"role": role, "san": sans, "positions": nodes, "events": events,
            "terminal": board.is_game_over(claim_draw=False),
            "end_fen": board.fen(), "generation": "stored_pv_replay",
            "key_nodes": [], "all_nodes": [], "hypothetical": True, "id": analysis_contract.identifier([decision_id, role]),
            "uci": [n["uci"] for n in nodes[1:]], "concept_changes": []}


def decode_review(review_id: int, ply: int, learner_id: str | None = None) -> dict:
    learner_id = learner_id or db.local_learner_id()
    saved = db.saved_review(learner_id, review_id)
    if not saved:
        raise ValueError("复盘不存在")
    return decode_analysis(saved["res"], ply, review_id)


def decode_analysis(analysis, ply, review_id=None):
    moves = analysis.get("moves", [])
    if not 1 <= ply <= len(moves):
        raise ValueError("棋步超出范围")
    move = moves[ply - 1]
    best = move.get("best") or {}
    recommended = list(best.get("pv_uci") or [])
    actual = list(move.get("played_pv_uci") or [move.get("uci"), *list(move.get("pv_after") or [])])
    actual = [uci for uci in actual if uci]
    initial = moves[0]["fen"]
    history = [item["uci"] for item in moves[:ply - 1]]
    decision_id = analysis_contract.identifier([review_id, ply, move.get("uci"), recommended])
    missing = []
    if not recommended:
        missing.append("recommended_pv")
    after_played=chess.Board(move["fen"])
    if actual: after_played.push_uci(actual[0])
    if len(actual) < 2 and not after_played.is_game_over(claim_draw=False):
        missing.append("actual_continuation")
    status = "partial" if missing else "ok"
    completeness = ("missing" if "recommended_pv" in missing
                    else "engine_returned" if move.get("engine_before") else "legacy_may_be_truncated")

    def sans(ucis, board):
        out, probe = [], board.copy(stack=False)
        for uci in ucis:
            try:
                token = chess.Move.from_uci(uci)
                if token not in probe.legal_moves:
                    break
                out.append(probe.san(token))
                probe.push(token)
            except ValueError:
                break
        return out

    root = chess.Board(move["fen"])
    recommended_line = _replay_line(move["fen"], sans(recommended, root),
                                    "recommended_best_response", decision_id)
    actual_line = _replay_line(move["fen"], sans(actual, root),
                               "played_best_response", decision_id)
    round_events = {"main": [
        {"san": actual_line["san"], "events": actual_line["events"], "concepts": []},
        {"san": recommended_line["san"], "events": recommended_line["events"], "concepts": []},
    ]}
    standard = analysis_contract.comparison(
        move["fen"], {"status": status, "round_events": round_events,
                      "evaluations": {"positive": move.get("cp_before"), "negative": move.get("cp_after")}},
        initial=initial, history=history,
    )
    enrich_lines(move["fen"], recommended_line, actual_line)
    standard["lines"] = [actual_line, recommended_line]
    standard["raw_concept_analysis"] = recommended_line.pop("raw_concept_analysis", {})
    standard["concept_quality"] = {k: standard["raw_concept_analysis"].get(k) for k in ("evaluated", "expected", "errors")}
    standard["actual_game_continuation"] = [m["uci"] for m in moves[ply-1:]]
    standard["status"] = "partial" if standard["concept_quality"].get("errors") else status
    standard["pv_completeness"] = completeness
    standard["missing_pv"] = missing
    standard["source"] = "saved_review_pv_only"
    standard["generation"] = "stored_pv_no_search"
    standard["decision_id"] = decision_id
    standard["review_id"] = review_id
    standard["ply"] = ply
    standard["before_fen"] = move["fen"]
    standard["move"] = {key: move.get(key) for key in
                        ("uci", "san", "loss", "loss_cp", "classification", "tag",
                         "win_chance_loss", "missed_opportunity", "best_is_played")}
    standard["limitations"] = [
        "Decode 只回放已保存的实际后续与推荐 PV，不启动搜索、不生成或延长分支。",
        "若旧复盘只保存了截断 PV，结果会明确标为 legacy_may_be_truncated；可在分析棋盘按需重新获取。",
    ]
    if missing:
        standard["limitations"].append("缺少：" + "、".join(missing) + "；未用搜索补齐。")
    return standard


@lru_cache(maxsize=64)
def _ranked_pair(fen, preferred, played):
    from .move_explanation import _ranked_concepts
    from .engine import _review_row
    root = chess.Board(fen)
    def row(sans):
        probe = root.copy()
        path = [probe.push_san(san) for san in sans]
        return _review_row(root, path)[1]
    positive, negative = row(preferred), row(played)
    return _ranked_concepts({"positive": [positive], "negative": [negative],
                             "main": [positive, negative]}, before_fen=fen)


def enrich_lines(fen, preferred, played):
    """Existing full concept library and lifecycle; no engine calls or new plies."""
    ranked = _ranked_pair(fen, tuple(preferred["san"]), tuple(played["san"]))
    preferred["raw_concept_analysis"] = ranked
    for index, line in enumerate((preferred, played)):
        changes = ranked.get("events", {}).get("main", [[], []])
        line["concept_changes"] = changes[index] if index < len(changes) else []
        for ply, node in enumerate(line["positions"]):
            observations = []
            for concept in ranked.get("analysis", []):
                traces = concept.get("lines", {}).get("main", [])
                if index >= len(traces): continue
                for side, trace in traces[index].get("sides", {}).items():
                    values = trace.get("observations", [])
                    observations.append({"name": concept["name"], "side": side,
                                         "value": values[ply] if ply < len(values) else None,
                                         "family": concept.get("family"), "available": concept.get("available"),
                                         "changes": [e for e in trace.get("lifecycle_events", []) if e["ply"] == ply]})
            node["concept_observations"] = observations
            node["concept_deltas"] = [o for o in observations if any(e["event"] in ("appeared", "disappeared", "reappeared") for e in o["changes"])]
        line["key_nodes"], line["all_nodes"] = analysis_contract.select_nodes(line, line["concept_changes"], line["events"])


def decode_path(initial, history, node_ids=None):
    from .engine_service import replay
    board = replay(initial, [])
    sans = []
    for uci in history:
        move = board.parse_uci(uci); sans.append(board.san(move)); board.push(move)
    identifier = analysis_contract.identifier([initial, history, "manual-decode-v2"])
    line = _replay_line(initial, sans, "user_variation", identifier)
    enrich_lines(initial, line, line)
    raw = line.pop("raw_concept_analysis", {})
    if node_ids and len(node_ids) == len(line["positions"]):
        for node, node_id in zip(line["positions"], node_ids): node["source_node_id"] = node_id
    result = {"status": "partial" if raw.get("errors") else "ok", "generation": "existing_variation_no_search", "searches": 0,
              "decision_id": identifier, "lines": [line], "raw_concept_analysis": raw}
    return result
