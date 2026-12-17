"""Compare an engine recommendation with the move played in review."""

from __future__ import annotations

import json
import copy
import logging
import os
import subprocess
import sys
from pathlib import Path

import chess
import chess.engine

from . import engine
from .concept_help import concept_descriptions
from .concept_policy import policy, VERSION
from .concept_lifecycle import line_positions, material_validation

from . import paths, runtime

_RUNNER = paths.resource_path("vendor", "binprop", "run_chess_review.py")

_CONCEPTS = {
    "material advantage for the side to move": "我方至少多一个兵的子力",
    "positional dominance without material deficit": "我方综合位置指标较好（含子力亏损扣分）",
    "permanent holes in the enemy camp": "我方控制对方阵营里的更多永久弱格",
    "superior pawn structure and passed pawn edge": "我方兵形和通路兵占优",
    "enemy king stranded without shelter": "对方王缺少掩护，容易受到攻击",
    "safe piece infiltration in enemy territory": "我方棋子更能安全进入对方阵营",
    "space-gaining pawn wedge in the centre": "我方中央兵链争得更多空间",
    "opponent starved of forcing resources": "我方有更多将军、得子等强制手段",
    "own camp free of enemy pressure": "我方阵营较少受到直接威胁",
    "opponent lags in mobilization and king shelter": "对方出子较慢，王也缺少掩护",
    "pressure on weak squares around the enemy king": "我方对敌王周围的弱格施压更大",
    "pressure on the opponent weak pawns": "我方对对方弱兵施压更大",
    "opponent saddled with a bad minor piece": "对方有活动受限的马或象",
    "winning capture with no counter-strike": "局部交换估算显示得子机会（反击未完整搜索）",
    "opponent pieces tied to passive defence": "对方更多棋子被牵制在被动防守上",
    "dangerous advanced passed pawn": "我方有更具威胁的先进通路兵",
    "opponent moves keep walking into loss of material": "对方较多走法会导致丢子",
    "checking initiative against the enemy king": "我方有更多安全的将军手段",
    "enemy pawn over-extended into our camp": "对方推进过深的兵成为攻击目标",
    "opponent burdened with two different kinds of weakness": "对方同时存在多种可攻击的弱点",
    "favorable piece imbalance without a material lead": "子力总值接近时，我方棋子组合更适合这个局面",
    "grip on the opponent weak colour complex": "我方更能控制对方阵营的一组同色弱格",
    "true material edge hidden without a visible lead": "细分子值或困子机会指标较好",
    "enemy queen harassed with tempo": "我方能安全地攻击对方的后，赢得一步先手",
    "stronger double attack threat with nothing hanging": "我方有更强的双重威胁，自己的棋子也较安全",
    "enemy camp riddled with concrete pressure points": "我方对对方被钉住或保护不足的棋子施压更多",
    "opponent pieces cornered and hanging": "对方更多棋子活动受限或缺少保护",
    "tempo-gaining threat creation dominance": "我方有更多可以安全制造新威胁的走法",
    "more active king in a simplified position": "简化后的局面里，我方王更加活跃",
    "line pressure with pins and x-rays": "我方借助钉住和穿透攻击形成更强的线控",
}


_PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
                chess.ROOK: 5, chess.QUEEN: 9}
_PIECE_NAME = {chess.PAWN: "兵", chess.KNIGHT: "马", chess.BISHOP: "象",
               chess.ROOK: "车", chess.QUEEN: "后"}


def _line_events(fen, sans, *, terminal=False):
    rows = line_positions(fen, tuple(sans))
    board, events, pending = chess.Board(fen), [], False
    covered_through = -1
    for ply, san in enumerate(sans, 1):
        move = board.parse_san(san)
        side = chess.COLOR_NAMES[board.turn]
        capture = board.is_capture(move)
        target = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        board.push(move)
        if board.is_check():
            events.append({"kind": "mate" if board.is_checkmate() else "check", "ply": ply, "side": side})
        if (capture or move.promotion) and ply > covered_through:
            validation = material_validation(rows, ply, side, "line")
            end = validation["verified_at_ply"]
            covered_through = end if end is not None else len(sans)
            pending |= end is None and not terminal
            gain = validation["net_gain"]
            events.append({"kind": "capture_gain" if gain is not None and gain > 0 else "material_exchange",
                           "ply": ply, "side": side, "target": _PIECE_NAME.get(target, "升变"),
                           "gain": gain, "validation": validation,
                           "verified_at_ply": end, "scope": "single_pv"})
    return sorted(events, key=lambda event: event["ply"]), pending


def _material_difference(preferred, reference, side):
    def gains(line):
        return (item for item in line["events"]
                if item["kind"] == "capture_gain" and item["side"] == side)

    baseline = max((item["gain"] for item in gains(reference)), default=0)
    event = max(gains(preferred), key=lambda item: (item["gain"], -item["ply"]), default=None)
    if event and event["gain"] > baseline:
        return {**event, "forced": False, "branches": [preferred["san"]]}
    return None


def _ranked_concepts(samples, before_fen=None):
    env = {
        key: os.environ[key]
        for key in ("SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL")
        if key in os.environ
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    try:
        process = subprocess.run(
            runtime.worker_command("binprop-review"),
            input=json.dumps({
                "groups": samples, "before_fen": before_fen, "start_limit": engine.CONCEPT_START_ROUNDS,
                "followup": engine.CONCEPT_FOLLOWUP_ROUNDS,
            }),
            capture_output=True,
            encoding="utf-8",
            env=env,
            cwd=_RUNNER.parent,
            timeout=270,
            check=True,
        )
        ranked = json.loads(process.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        logging.getLogger(__name__).exception("BinProp review analysis failed")
        ranked = {"evaluated": 0, "motifs": [], "errors": [{"name": "runner", "error": "unavailable"}],
                  "analysis": [{"name": name, **policy(name), "available": False} for name in _CONCEPTS]}

    return ranked


def _explain(fen: str, recommended: str, played: str, *,
            initial: str | None = None, history: list[str] | None = None,
            depth: int = engine.REVIEW_REPLY_DEPTH, reply_counts=(3, 2)) -> dict:
    groups = engine.comparison_positions(
        fen, recommended, played, initial=initial, history=history, depth=depth, reply_counts=reply_counts
    )
    if groups is None:
        return {"status": "unavailable"}
    recommended_group, played_group = groups["positive"], groups["negative"]
    positive, negative = (len(group["branches"]) for group in (recommended_group, played_group))
    result = {
        "concept_descriptions": concept_descriptions(),
        "concept_names": _CONCEPTS,
        "positive_count": positive,
        "negative_count": negative,
        "positive_example": recommended_group["main"]["san"],
        "negative_example": played_group["main"]["san"],
        "motifs": [],
    }

    samples = {side: group["branches"] for side, group in groups.items()}
    main_lines = [recommended_group["main"], played_group["main"]]
    line_groups = {**samples, "main": main_lines}
    ranked = _ranked_concepts(line_groups, before_fen=fen)
    pending = [
        line_groups[side][index]
        for side, indexes in ranked.get("pending", {}).items() for index in indexes
    ]
    for rows in line_groups.values():
        for row in rows:
            if _line_events(fen, row["san"], terminal=row["terminal"])[1]:
                pending.append(row)
    pending.extend(group["main"] for group in groups.values()
                   if group["forced_mate"] or group.get("forced_loss"))
    if engine.extend_review_lines(fen, pending, initial=initial, history=history, depth=depth):
        ranked = _ranked_concepts(line_groups, before_fen=fen)
    result["positive_example"], result["negative_example"] = (row["san"] for row in main_lines)
    result["concept_analysis"] = ranked.get("analysis", [])
    result["schema_version"] = VERSION
    result["quality"] = {"evaluated": ranked.get("evaluated", 0), "expected": ranked.get("expected", 30),
                         "errors": ranked.get("errors", []), "parameter_stability": "not_tested"}
    result["search"] = {"depth": depth, "reply_counts": list(reply_counts),
                        "quiet_rounds": 4,
                        "lifecycle": "root_and_every_ply",
                        "max_rounds": engine.CONCEPT_MAX_ROUNDS}
    result["evaluations"] = {s: g.get("evaluation_cp") for s, g in groups.items()}
    result["evaluation_bounded"] = any(g.get("evaluation_bounded") for g in groups.values())
    result["raw_engine"] = copy.deepcopy(groups)
    result["raw_concept_analysis"] = copy.deepcopy(ranked)
    concepts = ranked.get("events", {})
    result["round_events"] = {}
    for side, rows in line_groups.items():
        result["round_events"][side] = []
        for index, row in enumerate(rows):
            found = concepts[side][index] if side in concepts else []
            result["round_events"][side].append({
                "san": row["san"],
                "events": _line_events(fen, row["san"], terminal=row["terminal"])[0],
                "concepts": [
                    {**item, "text": _CONCEPTS.get(item["name"], item["name"])}
                    for item in found
                ],
            })

    # Preserve every qualifying concept before tactical outcome shortcuts.
    result["motifs"] = [{
        "name": item["name"], "text": _CONCEPTS.get(item["name"], item["name"]),
        "description": concept_descriptions()[item["name"]],
        "maintained": ranked.get("before", {}).get(item["name"]) is True,
        "positive_hits": len(item["positive_indices"]), "negative_hits": item["negative_hits"],
        "tier": item.get("tier", "strict"), "negative_pending": item.get("negative_pending", 0),
        "main_supported": bool(item.get("main_difference")),
        "kind": item.get("kind", "strategic"), "nature": item.get("nature"),
        "validation_policy": item.get("validation_policy"), "related_names": item.get("related_names", []),
        "positive_total": item.get("positive_total", positive), "negative_total": item.get("negative_total", negative),
        "branches": list({tuple(line): line for line in (
            ([main_lines[0]["san"]] if item.get("main_difference") else []) +
            [samples["positive"][i]["san"] for i in item["positive_indices"]]
        )}.values()),
    } for item in ranked.get("motifs", [])]

    best_win, played_win = (group["forced_mate"] for group in (recommended_group, played_group))
    best_loss, played_loss = (group.get("forced_loss", False) for group in (recommended_group, played_group))
    result["raw_round_events"] = copy.deepcopy(result["round_events"])
    result["status"] = "ok"
    if best_win or played_win or best_loss or played_loss:
        result["motifs"] = []
        # Confirmed mate outcomes take precedence over positional concepts.
        for rows in result.get("round_events", {}).values():
            for row in rows:
                row["concepts"] = []
    if best_win and played_win:
        result["mate_outcome"] = "both_win"
        return result
    if best_loss and played_loss:
        result["mate_outcome"] = "both_lose"
        return result

    def mate_examples(group):
        return [row["san"] for row in group["branches"] if row["checkmate"]]

    winning = mate_examples(recommended_group)
    actual = mate_examples(played_group)
    if best_win:
        result["mate"] = {
            "forced": True, "main": result["positive_example"],
            "branches": winning, "played_hits": len(actual),
        }
    if played_loss:
        result["opponent_reply"] = {
            "kind": "mate", "forced": True, "branches": [result["negative_example"]],
        }
    if played_win:
        result["mate_outcome"] = "played_win"
    elif best_loss:
        result["mate_outcome"] = "recommended_lose"
    if best_win or played_loss or played_win or best_loss:
        return result

    best_line, played_line = result["positive_example"], result["negative_example"]
    best_events, played_events = result["round_events"]["main"]
    mover = recommended_group["main"]["color"]
    opponent = "black" if mover == "white" else "white"
    reply = _material_difference(played_events, best_events, opponent)
    gain = _material_difference(best_events, played_events, mover)
    if reply or gain:
        if reply:
            result["opponent_reply"] = reply
        if gain:
            result["material_gain"] = gain
        return result

    mate_intent = (negative >= 2 and len(winning) >= 2
                   and 2 * len(winning) >= positive and 4 * len(actual) <= negative)

    def add_mate_intent():
        result["mate"] = {
            "forced": False, "main": best_line, "branches": winning,
            "played_hits": len(actual),
        }

    if min(positive, negative) < 2:
        result["status"] = "insufficient"
        return result

    stable = [item for item in ranked["motifs"] if item.get("main_difference")]
    if mate_intent and not stable:
        add_mate_intent()
        return result
    result["status"] = (
        "ok" if result["motifs"] else "no_match" if ranked["evaluated"] else "unavailable"
    )
    return result


def explain_for_stability(fen: str, recommended: str, played: str, *, initial=None, history=None,
            depth=engine.REVIEW_REPLY_DEPTH, reply_counts=(3, 2)) -> dict:
    if not 1 <= depth <= 30 or len(reply_counts) != 2 or any(type(n) is not int or not 1 <= n <= 4 for n in reply_counts):
        raise ValueError("深度须为1–30，两层候选数量须为1–4")
    # Keep history in the key: repetition and draw rights can change the search.
    board = engine._replay_history(initial, history or []) if initial else chess.Board(fen)
    if board.fen() != chess.Board(fen).fen():
        raise ValueError("棋步历史与局面不一致")
    for uci in (recommended, played):
        if chess.Move.from_uci(uci) not in board.legal_moves:
            raise ValueError("非法走法")
    from .decode_cache import get_or_compute
    request = {"pipeline": "stability-v1", "fen": board.fen(), "initial": initial, "history": list(history or []),
               "recommended": recommended, "played": played, "depth": depth, "reply_counts": list(reply_counts)}
    return get_or_compute(request, lambda: _explain_for_stability(fen, recommended, played, initial=initial,
                               history=history, depth=depth, reply_counts=reply_counts))


def _explain_for_stability(fen, recommended, played, *, initial, history, depth, reply_counts):
    from .coach_analysis import build
    result = (_same_move(fen, recommended, initial=initial, history=history, depth=depth, reply_counts=reply_counts)
              if recommended == played else _explain(fen, recommended, played, initial=initial, history=history,
                                                     depth=depth, reply_counts=reply_counts))
    if "positive_example" in result:
        result["coach"] = build(fen, recommended, played, result, _CONCEPTS)
        if result.get("same_move"):
            result["coach"]["summary"]["text"] = "候选着与推荐着相同；可查看局面与变化证据，无需判断两手优劣。"
        from .analysis_contract import comparison
        result["standard"] = comparison(fen, result, initial=initial, history=history)
    return result


def _same_move(fen, uci, *, initial=None, history=None, depth=engine.REVIEW_REPLY_DEPTH, reply_counts=(3, 2)):
    root = engine._replay_history(initial, history or []) if initial else chess.Board(fen)
    if root.fen() != fen or not root.is_valid():
        raise ValueError("局面与历史不一致")
    move = root.parse_uci(uci)
    if not move:
        raise ValueError("不能使用空着")
    eng = engine._get()
    if eng is None:
        return {"status": "unavailable"}
    start, line = engine._review_row(root, [move])
    searches=[]
    if not start.is_game_over():
        info = engine._review_main_line(eng, start, depth)
        path = [move, *engine._review_continuation(eng, start, info, engine.CONCEPT_START_ROUNDS * 2 - 1, depth,trace=searches)]
        line = engine._review_row(root, path)[1]
    groups = {"positive": [line], "negative": [line], "main": [line, line]}
    ranked = _ranked_concepts(groups, before_fen=fen)
    if ranked.get("pending", {}).get("positive") or _line_events(fen, line["san"], terminal=line["terminal"])[1]:
        if engine.extend_review_lines(fen, [line], initial=initial, history=history, depth=depth):
            ranked = _ranked_concepts(groups, before_fen=fen)
    events = _line_events(fen, line["san"], terminal=line["terminal"])[0]
    concepts = [{**c, "text": _CONCEPTS.get(c["name"], c["name"])} for c in ranked.get("events", {}).get("positive", [[]])[0]]
    return {"schema_version": VERSION, "status": "ok", "same_move": True, "motifs": [],
            "positive_example": line["san"], "negative_example": line["san"],
            "positive_count": 1, "negative_count": 1,
            "concept_descriptions": concept_descriptions(), "concept_names": _CONCEPTS,
            "concept_analysis": ranked.get("analysis", []),
            "raw_concept_analysis":copy.deepcopy(ranked),
            "raw_engine":{"shared_main":line,"searches":searches,"engine_id":dict(eng.id) if hasattr(eng,"id") else {}},
            "search": {"depth": depth, "reply_counts": list(reply_counts)},
            "quality": {"evaluated": ranked.get("evaluated", 0), "expected": 30,
                        "errors": ranked.get("errors", []), "parameter_stability": "not_tested"},
            "round_events": {side: [{"san": r["san"], "events": events, "concepts": concepts} for r in rows]
                             for side, rows in groups.items()}}


def explain_position(initial: str, history: list[str], candidate: str | None = None,
                     depth: int = engine.REVIEW_REPLY_DEPTH, reply_counts=(3, 2)) -> dict:
    """Decode one current position, comparing the best move with a candidate."""
    board = engine._replay_history(initial, history)
    if board.is_game_over(claim_draw=False):
        return {"status": "finished", "result": board.result()}
    eng = engine._get()
    if eng is None:
        return {"status": "unavailable"}
    try:
        best = engine._review_main_line(eng, board, depth)
        pv = best.get("pv") or []
        if not pv:
            return {"status": "unavailable"}
        recommended = pv[0]
        if candidate:
            try:
                played = board.parse_san(candidate.strip())
            except ValueError:
                played = board.parse_uci(candidate.strip())
            if not played:
                raise ValueError("候选着不能是空着")
        else:
            # Choose the next engine candidate when no comparison move was supplied.
            with engine._lock:
                options = eng.analyse(
                    board, chess.engine.Limit(depth=depth), multipv=2, game=object()
                )
            played = next((item["pv"][0] for item in options
                           if item.get("pv") and item["pv"][0] != recommended), recommended)

        turn = {
            "fen": board.fen(), "move_no": board.fullmove_number,
            "side": chess.COLOR_NAMES[board.turn],
            "san": board.san(played), "uci": played.uci(),
            "best": {"san": board.san(recommended), "uci": recommended.uci()},
        }
        result = explain_for_stability(board.fen(), recommended.uci(), played.uci(),
                         initial=initial, history=history, depth=depth, reply_counts=reply_counts)
        return {"status": result["status"], "turn": turn, "analysis": result}
    except (chess.engine.EngineError, TimeoutError):
        engine._reset()
        return {"status": "unavailable"}


# Production comparison boundary. Legacy research helpers above remain for the
# isolated stability experiments, never for Decode or public-board requests.
def _explain_complete(fen, recommended, played, *, initial=None, history=None, depth=20, reply_counts=(1,1)):
    from . import engine_service, decode_saved
    root = engine_service.replay(initial, history, fen)
    for uci in (recommended, played): root.parse_uci(uci)
    first = engine_service.analyse_position(initial=initial or fen,history=history or [],depth=depth)
    if first.get("status") != "ok": return first
    if first.get("best_uci") != recommended:
        first = engine_service.analyse_position(initial=initial or fen,history=history or [],depth=depth,root_moves=[recommended])
    played_result = engine_service.analyse_position(initial=initial or fen,history=[*(history or []),played],depth=depth)
    if played_result.get("status") != "ok": return played_result
    synthetic = {"moves":[{"fen":fen,"uci":played,"san":root.san(root.parse_uci(played)),
        "best":{"uci":recommended,"pv_uci":first.get("pv_uci",[])},"pv_after":played_result.get("pv_uci",[]),
        "cp_before":first.get("cp"),"cp_after":played_result.get("cp"),"engine_before":first}]}
    standard = decode_saved.decode_analysis(synthetic,1)
    return {"status":standard["status"],"standard":standard,"raw_concept_analysis":standard["raw_concept_analysis"],
            "positive_example":standard["lines"][1]["san"],"negative_example":standard["lines"][0]["san"],
            "round_events":{"main":[{"san":l["san"],"concepts":l["concept_changes"],"events":l["events"]} for l in reversed(standard["lines"])]},
            "search":{"method":"single_pv_adjacent_reuse","depth":depth},"generation":"unified_engine_pv_then_decode"}


def explain(fen, recommended, played, *, initial=None, history=None, depth=20, reply_counts=(1,1)):
    return _explain_complete(fen,recommended,played,initial=initial,history=history,depth=depth,reply_counts=reply_counts)


def explain_position(initial, history, candidate=None, depth=20, reply_counts=(1,1)):
    from .decode_saved import decode_path
    return {"status":"ok","analysis":decode_path(initial,history),"turn":chess.COLOR_NAMES[engine._replay_history(initial,history).turn]}
