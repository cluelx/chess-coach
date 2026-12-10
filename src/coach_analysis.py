"""Evidence-bound teaching structure. All prose is deterministic and qualified."""
from __future__ import annotations

import chess

from .concept_policy import VERSION
from .concept_policy import applicable

STATES = {"good": "好", "neutral": "中性", "bad": "差", "unknown": "未知"}
TRENDS = {"improved": "改善", "worsened": "恶化", "maintained": "维持", "unknown": "未知"}
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)


def _passed(board, color, square):
    rank = chess.square_rank(square)
    return not any(abs(chess.square_file(p) - chess.square_file(square)) <= 1
                   and (chess.square_rank(p) - rank) * (1 if color else -1) > 0
                   for p in board.pieces(chess.PAWN, not color))


def _measure(board, color):
    pawns = list(board.pieces(chess.PAWN, color))
    files = [chess.square_file(p) for p in pawns]
    isolated = [p for p in pawns if not any(abs(chess.square_file(p) - f) == 1 for f in files)]
    doubled = len(files) - len(set(files))
    passed = [p for p in pawns if _passed(board, color, p)]
    minors = list(board.pieces(chess.KNIGHT, color) | board.pieces(chess.BISHOP, color))
    home_rank = 0 if color else 7
    undeveloped = [p for p in minors if chess.square_rank(p) == home_rank]
    mobility = sum(len([s for s in board.attacks(p)
                        if not board.piece_at(s) or board.color_at(s) != color])
                   for p in board.piece_map() if board.color_at(p) == color
                   and board.piece_type_at(p) not in (chess.PAWN, chess.KING))
    king = board.king(color)
    ring = list(board.attacks(king)) + [king] if king is not None else []
    attacked = [s for s in ring if board.is_attacked_by(not color, s)]
    shelter = [p for p in pawns if king is not None and chess.square_distance(p, king) <= 1]
    central = sum(len(board.attackers(color, s)) for s in CENTRE)
    material = sum(v * len(board.pieces(p, color)) for p, v in VALUES.items())
    danger = len(attacked) + (3 if king is not None and board.is_attacked_by(not color, king) else 0)
    # No claim of safety from pawn cover alone. Endgames can have active kings.
    return {"material": material, "activity": mobility, "center": central,
            "development": -len(undeveloped), "pawns": -len(isolated) - doubled,
            "passed": len(passed), "king": -danger,
            "details": {"attacked_king_zone": [chess.square_name(s) for s in attacked],
                        "shelter_pawns": [chess.square_name(s) for s in shelter],
                        "undeveloped_minors": [chess.square_name(s) for s in undeveloped],
                        "isolated_pawns": [chess.square_name(s) for s in isolated],
                        "doubled_extra": doubled, "passed_pawns": [chess.square_name(s) for s in passed]}}


def overview(fen):
    board = chess.Board(fen)
    measured = {chess.COLOR_NAMES[c]: _measure(board, c) for c in (chess.WHITE, chess.BLACK)}
    rows = []
    specs = [("king", "王安全", 2), ("activity", "子力活跃度", 4), ("center", "中心控制", 2),
             ("development", "子力发展", 1), ("pawns", "兵型", 1),
             ("passed", "通路兵", 1), ("material", "账面子力", 1)]
    for key, label, threshold in specs:
        row = {"id": key, "label": label, "fen": fen, "sides": {}}
        for side, other in (("white", "black"), ("black", "white")):
            own, enemy = measured[side], measured[other]
            value = own[key]
            relative = value - enemy[key]
            # King's status is an absolute attack-zone warning, not a comparison.
            if key == "king":
                state = "bad" if value <= -3 else "neutral" if value < 0 else "good"
                reason = f"王区受攻格 {len(own['details']['attacked_king_zone'])} 个；邻近己兵 {len(own['details']['shelter_pawns'])} 枚"
            elif key == "development":
                has_minors = any(board.pieces(piece, side == "white") for piece in (chess.KNIGHT, chess.BISHOP))
                state = "neutral" if not has_minors else "bad" if value <= -2 else "neutral" if value == -1 else "good"
                reason = f"仍在底线的现存轻子 {-value} 枚（不等于完整出子历史）"
                if not has_minors:
                    reason = "当前无轻子，出子指标不适用，不能从零枚未出动推断发展良好。"
            else:
                state = "good" if relative >= threshold else "bad" if relative <= -threshold else "neutral"
                reason = {"activity": f"非兵非王棋子的几何可达格累计 {value}，对方 {enemy[key]}（含重复控制）",
                          "center": f"对 d4/e4/d5/e5 的攻击关系 {value} 条，对方 {enemy[key]} 条",
                          "pawns": f"孤兵 {len(own['details']['isolated_pawns'])} 枚；同线额外兵 {own['details']['doubled_extra']} 枚；结构指标 {value}，对方 {enemy[key]}",
                          "passed": f"通路兵 {value} 枚，对方 {enemy[key]} 枚；尚未计入升变路线安全",
                          "material": f"规则子力总值 {value}，对方 {enemy[key]}；兵1/马象3/车5/后9；仅为账面值，尚未验证交换净收益"}[key]
            row["sides"][side] = {"state": state, "label": STATES[state], "value": value,
                                   "comparison_value": value if key in ("king", "development") else relative,
                                   "reason": reason}
        rows.append(row)
    return rows


def concept_state(values, side, *, absolute=False, fen=None):
    other = "black" if side == "white" else "white"
    own, enemy = values.get(side), values.get(other)
    if absolute:
        # Rule 9 requires at least six points of opposing non-pawn material.
        # Below that gate, False is inapplicability, not evidence of pressure.
        if own is None or not fen or not applicable("own camp free of enemy pressure", fen, side):
            return "unknown"
        return "good" if own else "bad"
    if own is None or enemy is None or (own and enemy):
        return "unknown"
    return "good" if own else "bad" if enemy else "neutral"


def trend(before, after):
    rank = {"bad": -1, "neutral": 0, "good": 1}
    if before not in rank or after not in rank:
        return "unknown"
    return "improved" if rank[after] > rank[before] else "worsened" if rank[after] < rank[before] else "maintained"


def build(fen, recommended, played, result, names):
    board = chess.Board(fen)
    side = chess.COLOR_NAMES[board.turn]
    initial = overview(fen)
    immediate, impacts = {}, []
    for group, uci in (("positive", recommended), ("negative", played)):
        probe = board.copy()
        probe.push_uci(uci)
        immediate[group] = {"fen": probe.fen(), "overview": overview(probe.fen()), "uci": uci, "san": board.san(chess.Move.from_uci(uci))}
    for index, row in enumerate(initial):
        impact = {"id": row["id"], "label": row["label"], "before": row["sides"][side]}
        for group in ("positive", "negative"):
            after = immediate[group]["overview"][index]["sides"][side]
            delta = after["comparison_value"] - row["sides"][side]["comparison_value"]
            change = "improved" if delta > 0 else "worsened" if delta < 0 else "maintained"
            impact[group] = {"state": after["state"], "state_label": after["label"],
                             "trend": change, "trend_label": ("账面增加" if delta > 0 else "账面减少" if delta < 0 else "账面不变") if row["id"] == "material" else TRENDS[change],
                             "reason": after["reason"], "fen": immediate[group]["fen"]}
        impacts.append(impact)

    evidence, seen = [], {}
    for group in ("main", "positive", "negative"):
        rows = result.get("round_events", {}).get(group, [])
        for index, row in enumerate(rows):
            key = tuple(row["san"])
            if key in seen:
                continue
            probe, fens = board.copy(), [fen]
            for san in row["san"]:
                probe.push_san(san)
                fens.append(probe.fen())
            identifier = f"{group}-{index}"
            seen[key] = identifier
            evidence.append({"id": identifier, "group": group, "index": index, "san": row["san"],
                             "fens": fens, "events": row.get("events", []), "concepts": row.get("concepts", [])})

    concepts = []
    for item in result.get("concept_analysis", []):
        observed = item.get("observed", {})
        absolute = item.get("comparison") == "absolute"
        before = concept_state(observed.get("before", {}), side, absolute=absolute, fen=fen)
        entry = {"name": item["name"], "text": names.get(item["name"], item["name"]),
                 "kind": item["kind"], "nature": item.get("nature"), "validation_policy": item.get("validation_policy"), "family": item["family"], "comparison": item.get("comparison", "relative"),
                 "available": item["available"], "current_state": before,
                 "current_label": STATES[before], "moves": {}}
        for group in ("positive", "negative"):
            after = concept_state(observed.get(group, {}), side, absolute=absolute, fen=immediate[group]["fen"])
            change = trend(before, after)
            rows = item.get("lines", {}).get(group, [])
            units = item.get(group + "_units", [])
            # Ply 1 is the immediate position already described above.
            # The future section starts with the opponent's reply at ply 2.
            hits = sum(any(ply > 1 for ply in rows[i]["plies"]) for i in units)
            pending = sum(rows[i]["pending"] and not rows[i]["hit"] for i in units)
            refs = []
            source_rows = result.get("round_events", {}).get(group, [])
            for i in units:
                later = [ply for ply in rows[i]["plies"] if ply > 1]
                if later and i < len(source_rows):
                    ply = later[0]
                    refs.append({"line_id": seen[tuple(source_rows[i]["san"])], "ply": ply,
                                 "verified_through_ply": next((v["validation"].get("verified_at_ply") for v in rows[i].get("intervals", []) if v["displayable"] and v["start_ply"] <= ply <= v["end_ply"]), None)})
            entry["moves"][group] = {"state": after, "state_label": STATES[after],
                                     "trend": change, "trend_label": TRENDS[change],
                                     "future": {"scope": "sampled_continuations", "hits": hits,
                                                "total": len(units), "pending": pending,
                                                "frequency": hits / len(units) if units else None,
                                                "is_probability": False, "evidence": refs}}
        entry["displayable"] = any(row.get("hit") for rows in item.get("lines", {}).values() for row in rows)
        entry["lines"] = item.get("lines", {})
        concepts.append(entry)

    plans = []
    for color in ("white", "black"):
        lookup = {r["id"]: r["sides"][color] for r in initial}
        suggestions = []
        for key, advice in (("king", "优先检查将军、吃子和王区威胁，寻找补强或安全转移的走法。"),
                            ("development", "考虑调动尚在底线的轻子，并检查是否适合连接双车或易位。"),
                            ("center", "比较争夺中心格、换掉中心控制子或中央兵推进的候选着。"),
                            ("pawns", "检查孤兵、叠兵的防守负担，并寻找合适的兵突破。")):
            if lookup[key]["state"] == "bad":
                suggestions.append({"concept": key, "basis": lookup[key]["reason"], "suggestion": advice})
        if not suggestions:
            suggestions.append({"concept": "activity", "basis": lookup["activity"]["reason"],
                                "suggestion": "比较改善棋子活动与限制对手活动的候选着，并先核对战术安全。"})
        plans.append({"side": color, "type": "suggested_plan", "label": "基于当前特征的候选计划", "items": suggestions[:3]})

    score = result.get("evaluations", {})
    best_cp, actual_cp = score.get("positive"), score.get("negative")
    bounded = result.get("evaluation_bounded", False)
    if best_cp is not None and actual_cp is not None and not bounded and max(abs(best_cp), abs(actual_cp)) < 9000:
        gap = best_cp - actual_cp
        verdict = (f"在本次搜索深度下，推荐着的评分高 {gap / 100:.2f} 个兵值。" if gap > 0 else
                   "本次搜索没有确认输入的推荐着评分更高；请结合变化证据，必要时增加深度。")
    else:
        gap = None
        verdict = "当前没有可比较的完整引擎评分，不能确认推荐着更好。"
    if result.get("mate_outcome"):
        verdict = {"both_win": "引擎判断两手都有将杀，仍需比较速度与具体路线。",
                   "both_lose": "引擎判断两手都会被将死，仍需比较抵抗长度。",
                   "played_win": "引擎判断实战着有强制将杀，应先核对将杀路线。",
                   "recommended_lose": "引擎判断输入的推荐着会被将死，不能据推荐标签认定它更好。"}[result["mate_outcome"]]
    elif result.get("mate", {}).get("forced"):
        verdict = "在本次搜索深度下，引擎判断推荐着存在强制将杀；请核对变化证据。"
    elif result.get("opponent_reply", {}).get("kind") == "mate":
        verdict = "在本次搜索深度下，引擎判断实战着会遭到强制将杀；请核对防守主变化。"
    changes = [r["label"] for r in impacts if r["id"] != "material" and r["positive"]["trend"] == "improved" and r["negative"]["trend"] != "improved"]
    if changes:
        verdict += " 推荐着的直接改善包括：" + "、".join(changes) + "（按列出的启发式指标）。"
    return {"schema_version": VERSION, "perspective": side, "before_fen": fen,
            "overview": initial, "plans": plans, "immediate": immediate, "impacts": impacts,
            "concepts": concepts, "evidence": evidence,
            "summary": {"text": verdict, "score_gap_cp": gap,
                        "lessons": ["先判断当前状态，再比较走后的变化；状态保持中性也可能有指标改善。",
                                    "战术资源出现不等于已经得子；用具体棋步核对执行和对手反击。",
                                    "后续分支命中表示采样中存在机会，不能当作当前优势或真实发生概率。"]},
            "limitations": ["概览使用可核对的启发式指标，不是完整局面评价。",
                            "双方计划是基于当前特征的教学建议，不代表已经证明的意图或强制路线。",
                            "BinProp 的中性表示双方规则均未触发，不代表双方必然均势。",
                            "本次结果尚未经过跨参数稳定性验证。"]}
