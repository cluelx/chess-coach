"""Versioned, deterministic teaching projections. Raw analysis is never mutated."""
from __future__ import annotations

import hashlib
import json
import chess
from .coach_analysis import overview
from .concept_policy import VERSION as RULE_VERSION

VERSION = "coach-analysis-v1"
IMPORTANCE = {"king": 4, "material": 4, "forcing": 4, "capture": 4, "threats": 3,
              "pawns": 3, "development": 3, "activity": 2, "position": 2}


def identifier(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def replay(fen, sans):
    board = chess.Board(fen)
    rows = [{"ply": 0, "fen": board.fen(), "uci": None, "san": None}]
    for ply, san in enumerate(sans, 1):
        move = board.parse_san(san)
        token = board.san(move)
        board.push(move)
        rows.append({"ply": ply, "fen": board.fen(), "uci": move.uci(), "san": token})
    return rows


def select_nodes(line, concepts, events, weaknesses=(), limit=3):
    candidates = []
    weakness_set = set(weaknesses)
    for concept in concepts:
        family = concept.get("family", "other")
        for interval in concept.get("intervals", []):
            if not interval.get("displayable"):
                continue
            validation = interval.get("validation", {})
            ply = validation.get("verified_at_ply")
            if ply is None:
                ply = interval["start_ply"]
            if not 0 <= ply < len(line["positions"]):
                continue
            changed = interval["start_ply"] > 0
            tactical = sum(e.get("kind") in ("mate", "capture_gain") and abs(e.get("ply", 0)-ply) <= 1 for e in events)
            components = {"importance": IMPORTANCE.get(family, 1), "change": 3 if changed else 0,
                          "verified": 2 if validation.get("status") == "supported" else 0,
                          "engine_consequence": min(4, 2*tactical),
                          "user_relevance": 3 if family in weakness_set or concept["name"] in weakness_set else 0}
            gap=line.get("comparison_score_gap_cp")
            components["engine_score_gap"]=2 if changed and ply<=2 and gap is not None and gap>=120 else 0
            candidates.append({"id": identifier([line["id"], concept["name"], ply]), "ply": ply,
                               "name": concept["name"], "text": concept.get("text", concept["name"]),
                               "family": family, "fen": line["positions"][ply]["fen"],
                               "change": interval.get("onset", "existing"), "validation": validation,
                               "score": sum(components.values()), "score_components": components,
                               "evidence_scope": "single_pv", "squares": [],
                               "highlight_status": "available_on_request"})
    # Engine events remain useful when no concept has passed its validation gate.
    for event in events:
        if event.get("kind") not in ("mate", "capture_gain"):
            continue
        ply = event["ply"]
        if 0 <= ply < len(line["positions"]):
            candidates.append({"id": identifier([line["id"], event]), "ply": ply,
                               "name": event["kind"], "text": "将杀" if event["kind"] == "mate" else "本条变化得子证据",
                               "family": "forcing", "fen": line["positions"][ply]["fen"],
                               "score": 12, "score_components": {"engine_consequence": 12},
                               "validation": {"scope": "single_pv", "status": "supported"},
                               "squares": [], "event": event})
    candidates.sort(key=lambda n: (-n["score"], n["ply"], n["id"]))
    chosen, families = [], set()
    for node in candidates:
        if node["family"] in families:
            continue
        chosen.append(node); families.add(node["family"])
        if len(chosen) == limit:
            break
    return sorted(chosen, key=lambda n: (n["ply"], n["id"])), candidates


def comparison(fen, result, *, initial=None, history=None, weaknesses=()):
    root = chess.Board(fen)
    raw_rows = result.get("raw_round_events", result.get("round_events", {})).get("main", [])
    lines = []
    for index, role in ((1, "played_best_response"), (0, "recommended_best_response")):
        if index >= len(raw_rows):
            continue
        raw = raw_rows[index]
        positions = replay(fen, raw["san"])
        line = {"role": role, "id": identifier([initial or fen, history or [], role, [p["uci"] for p in positions]]),
                "positions": positions, "san": raw["san"], "uci": [p["uci"] for p in positions[1:]],
                "hypothetical": True, "generation": "best_response_research_each_position",
                "events": raw.get("events", []), "concept_changes": raw.get("concepts", [])}
        evaluations=result.get("evaluations",{})
        best,played=evaluations.get("positive"),evaluations.get("negative")
        line["evaluation_cp"]=played if index==1 else best
        line["comparison_score_gap_cp"]=best-played if best is not None and played is not None and not result.get("evaluation_bounded") and max(abs(best),abs(played))<9000 else None
        line["key_nodes"], line["all_nodes"] = select_nodes(line, line["concept_changes"], line["events"], weaknesses)
        end = chess.Board(positions[-1]["fen"])
        line["termination"] = "game_over" if end.is_game_over() else "analysis_horizon"
        lines.append(line)
    return {"schema_version": VERSION, "decision_id": identifier([initial or fen, history or [], fen, result.get("positive_example"), result.get("negative_example")]),
            "status": result.get("status", "unavailable"), "before_fen": root.fen(),
            "initial": initial or fen, "history": list(history or []),
            "perspective": chess.COLOR_NAMES[root.turn], "score_perspective": "root_side_to_move",
            "features": overview(fen), "lines": lines, "same_move": bool(result.get("same_move")),
            "evaluations": result.get("evaluations", {}), "search": result.get("search", {}),
            "quality": result.get("quality", {}), "rule_version": RULE_VERSION,
            "engine_identity":result.get("raw_engine",{}).get("positive",{}).get("engine_id",{}),
            "evidence": [e for line in lines for e in line["events"]],
            "limitations": ["最佳应对为当前搜索深度下的结果，后续为假设变化，非实战真实后续。",
                            "概念支持仅限记录的变化；未提供逐节点评分时不推断评价变化。"]}


def review_decision(analysis, ply):
    """Read a saved review without starting an engine; explicitly mark old PVs."""
    moves = analysis.get("moves", [])
    if not 1 <= ply <= len(moves):
        raise ValueError("棋步超出棋局范围")
    move = moves[ply-1]
    best = move.get("best") or {}
    paths = []
    for ucis in (best.get("pv_uci", []), [move["uci"], *move.get("pv_after", [])]):
        board, sans = chess.Board(move["fen"]), []
        for uci in ucis:
            mv = board.parse_uci(uci); sans.append(board.san(mv)); board.push(mv)
        paths.append({"san": sans, "concepts": [], "events": []})
    result = comparison(move["fen"], {"status": "ok", "round_events": {"main": paths}},
                        initial=moves[0]["fen"], history=[m["uci"] for m in moves[:ply-1]])
    result.update(actual_game_continuation=[m["uci"] for m in moves[ply-1:]],
                  mistake_evidence=[f for f in analysis.get("findings", []) if f.get("ply") == ply],
                  loss_cp=move.get("loss"), tag=move.get("tag"), source="saved_review",
                  pv_completeness="engine_returned" if move.get("engine_before") else "legacy_may_be_truncated")
    for line in result["lines"]:
        line["generation"]="saved_position_pv"
        line["pv_completeness"]=result["pv_completeness"]
    if not best.get("pv_uci"):
        result["status"]="partial"
        result["limitations"].append("该复盘未保存推荐PV，不能提供完整引擎比较。")
    return result


def highlights(fen, concept_name):
    from .review_features import inspect_static
    result = inspect_static(fen)
    rule = next((r for r in result["rules"] if r["name"] == concept_name), None)
    if not rule or rule["visualization_status"] != "ready":
        return {"squares": [], "status": "deferred", "fen": fen}
    squares = sorted({sq for side in ("white", "black") for feature in rule[side]["features"] for sq in feature["squares"]})
    return {"squares": squares, "status": "static_witnesses", "fen": fen, "rule": rule}
