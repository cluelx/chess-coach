"""Observed lifetimes and single-line validation; never a tactical proof."""
from functools import lru_cache
import chess

QUIET_ROUNDS = 4
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def material(board, side):
    color = side == "white"
    return sum(v * (len(board.pieces(p, color)) - len(board.pieces(p, not color)))
               for p, v in VALUES.items())


@lru_cache(maxsize=256)
def line_positions(fen, sans):
    board = chess.Board(fen)
    rows = [{"fen": board.fen(), "capture": False, "promotion": False,
             "check": board.is_check(), "turn": chess.COLOR_NAMES[board.turn]}]
    for san in sans:
        move = board.parse_san(san)
        capture, promotion = board.is_capture(move), bool(move.promotion)
        board.push(move)
        rows.append({"fen": board.fen(), "capture": capture, "promotion": promotion,
                     "check": board.is_check(), "turn": chess.COLOR_NAMES[board.turn]})
    return tuple(rows)


def settlement(rows, start, quiet_rounds=QUIET_ROUNDS):
    """Eight consecutive non-captures after onset; promotions restart counting.

    Check does not reset the user's no-capture clock, but a checked endpoint
    cannot finish verification. Truncation/termination never supplies missing plies.
    """
    quiet = 0
    for ply in range(start + 1, len(rows)):
        row = rows[ply]
        quiet = 0 if row["capture"] or row["promotion"] else quiet + 1
        if quiet >= 2 * quiet_rounds and not row["check"]:
            return ply
    return None


def material_validation(rows, start, side, line_id, quiet_rounds=QUIET_ROUNDS):
    end = settlement(rows, start, quiet_rounds)
    baseline = max(0, start - 1)
    observed_end = end if end is not None else len(rows) - 1
    before = material(chess.Board(rows[baseline]["fen"]), side)
    after = material(chess.Board(rows[observed_end]["fen"]), side)
    return {"status": "supported" if end is not None else "inconclusive",
            "scope": "single_pv", "line_id": line_id,
            "method": "no_capture_window", "quiet_rounds": quiet_rounds,
            "baseline_ply": baseline, "verified_at_ply": end,
            "evidence_plies": [start, observed_end],
            "material_before": before, "material_after": after,
            "net_gain": after - before if end is not None else None,
            "observed_net_change": after - before,
            "reason": "quiet_window_completed" if end is not None else "pv_ended_before_settlement"}


def lifecycle(observations, rows, side, semantics, line_id, *, terminal=False):
    """Raw nulls survive; the user's effective lifetime treats null as false."""
    effective = [v is True for v in observations]
    intervals, events = [], []
    active = None
    for ply, present in enumerate(effective):
        if present:
            if active is None:
                event = "existing" if ply == 0 else "reappeared" if intervals else "appeared"
                active = {"start_ply": ply, "end_ply": ply, "onset": event}
                intervals.append(active)
            else:
                event = "continued"
            active["end_ply"] = ply
            events.append({"ply": ply, "event": event})
        elif active is not None:
            events.append({"ply": ply, "event": "disappeared", "unknown_as_false": observations[ply] is None})
            active = None

    for interval in intervals:
        start, end = interval["start_ply"], interval["end_ply"]
        interval["open_ended"] = end == len(rows) - 1 and not terminal
        interval["observed_to_end"] = end == len(rows) - 1
        base = {"scope": "single_pv", "line_id": line_id, "evidence_plies": [start, end],
                "verified_at_ply": None}
        strategy = semantics["validation_policy"]
        if strategy == "settled":
            validation = material_validation(rows, start, side, line_id)
            confirmed = validation["verified_at_ply"]
            if confirmed is not None and confirmed <= end:
                validation["claim"] = "observed_predicate_after_settlement"
            elif end < len(rows) - 1:
                validation.update(status="neutralized", reason="predicate_ceased_before_validation")
                # A later true interval must earn its own evidence.
                validation["verified_at_ply"] = None
            else:
                validation.update(status="inconclusive", reason="pv_ended_before_validation")
        elif strategy == "robustness":
            # Observe the first opponent reply; no fixed lifetime threshold.
            reply = next((p for p in range(start + 1, len(rows))
                          if rows[p - 1]["turn"] != side), None)
            if reply is not None and reply <= end:
                validation = dict(base, status="supported", reason="held_through_sampled_reply",
                                  verified_at_ply=reply, claim="single_reply_observation")
            elif end < len(rows) - 1:
                validation = dict(base, status="neutralized", reason="predicate_ceased_before_reply")
            else:
                validation = dict(base, status="inconclusive", reason="no_reply_observed")
        else:
            validation = dict(base, status="unverified", reason="immediate_rule_detection",
                              claim="detected_fact_only")
        interval["validation"] = validation
        interval["displayable"] = strategy == "immediate" or validation["status"] == "supported"

    accepted = [i for i in intervals if i["displayable"]]
    plies = [p for i in accepted for p in range(i["start_ply"], i["end_ply"] + 1)]
    return {"side": side, "present_at_root": effective[0], "observations": observations,
            "unknown_plies": [p for p, v in enumerate(observations) if v is None],
            "unknown_policy": "false_for_filtering", "intervals": intervals, "lifecycle_events": events,
            "hit": bool(accepted), "pending": any(i["validation"]["status"] == "inconclusive" for i in intervals),
            "plies": plies, "rounds": sorted({(p + 1) // 2 for p in plies if p}),
            "true_plies": [p for p, v in enumerate(effective) if v],
            "true_rounds": sorted({(p + 1) // 2 for p, v in enumerate(effective) if p and v})}
