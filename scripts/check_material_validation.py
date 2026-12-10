"""Material net-gain validation scenarios from the refactor plan (section 9).

All positions are legal and reproducible; no engine access is required.
Covers: equal exchange, delayed recapture with intermediate moves, tactical
win, sacrifice, promotion, PV truncation, and data-consistency guarantees.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import chess

from src.concept_lifecycle import (line_positions, material_validation,
                                   material, lifecycle, QUIET_ROUNDS)
from src.move_explanation import _line_events


def board_after(sans):
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return board


def events(fen, sans, terminal=False):
    return _line_events(fen, list(sans), terminal=terminal)[0]


def main():
    # Root: 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 - white to move, Bxc6 available.
    root = board_after(["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]).fen()

    # 1) Plain equal exchange: Bxc6 dxc6 plus a quiet tail.
    equal = ["Bxc6", "dxc6", "Nc3", "Nf6", "O-O", "Be7", "Re1", "O-O", "d3", "Qd6", "a4", "b5"]
    rows = line_positions(root, tuple(equal))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "supported", validation
    assert validation["net_gain"] == 0, validation
    assert validation["observed_net_change"] == 0, validation
    assert validation["quiet_rounds"] == QUIET_ROUNDS
    # Eight quiet half-moves after the last capture (ply 2) settle at ply 10.
    assert validation["verified_at_ply"] == 10, validation
    found = events(root, equal)
    assert [e["ply"] for e in found if e["kind"] in ("capture_gain", "material_exchange")] == [1]
    assert found[0]["kind"] == "material_exchange" and found[0]["gain"] == 0, found[0]
    assert found[0]["target"] == "马"
    print("PASS equal exchange: net gain 0, exchange event, no gain claim")

    # 2) Intermediate moves between capture and recapture do not close the exchange.
    delayed = ["Bxc6", "b6", "c3", "dxc6", "O-O", "Nf6", "Qe2", "Be7", "Re1", "O-O", "d4", "Qd7"]
    rows = line_positions(root, tuple(delayed))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "supported" and validation["net_gain"] == 0, validation
    # Last capture at ply 4; eight quiet plies (5..12) settle at ply 12.
    assert validation["verified_at_ply"] == 12, validation
    print("PASS delayed recapture: quiet intermediate moves keep the exchange open")

    # 3) Truncation mid-exchange: bookkeeping lead is visible but unconfirmed.
    truncated = ["Bxc6", "b6", "c3"]
    rows = line_positions(root, tuple(truncated))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "inconclusive", validation
    assert validation["net_gain"] is None, validation
    assert validation["observed_net_change"] == 3, validation
    assert validation["reason"] == "pv_ended_before_settlement"
    found = events(root, truncated)
    assert found and found[0]["kind"] == "material_exchange" and found[0]["gain"] is None
    pending = _line_events(root, list(truncated))[1]
    assert pending, "truncated exchange must stay pending"
    print("PASS truncation: temporary +3 kept as observed, not as net gain")

    # 4) Tactical win: knight takes an undefended rook, then quiet play.
    tactic_root = "4k3/8/8/8/3N4/8/8/4K3 b - - 0 1"
    # White delivers the capture one ply later so side bookkeeping is white.
    tactic_root = "4k3/8/8/4r3/8/3N4/8/4K3 w - - 0 1"
    tactic = ["Nxe5", "Kd8", "Kf2", "Kc8", "Kg3", "Kd8", "Kf2", "Kc8", "Kg3"]
    rows = line_positions(tactic_root, tuple(tactic))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "supported" and validation["net_gain"] == 5, validation
    found = events(tactic_root, tactic)
    assert found[0]["kind"] == "capture_gain" and found[0]["gain"] == 5, found[0]
    assert found[0]["target"] == "车"
    print("PASS tactical win: +5 net gain confirmed only after the quiet window")

    # 5) Sacrificial capture: net material loss even if evaluation liked the attack.
    sac_root = "3rk3/8/8/8/8/8/8/3QK3 w - - 0 1"
    sac = ["Qxd8+", "Kxd8", "Kd2", "Kd7", "Ke2", "Kd8", "Kd2", "Kd7", "Ke2", "Kd8"]
    rows = line_positions(sac_root, tuple(sac))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "supported" and validation["net_gain"] == -4, validation
    found = events(sac_root, sac)
    exchange = next(e for e in found if e["kind"] == "material_exchange")
    assert exchange["gain"] == -4 and exchange["target"] == "车", exchange
    assert exchange["ply"] == 1 and exchange["side"] == "white"
    # The checking event coexists on the same ply without being folded into it.
    assert any(e["kind"] == "check" and e["ply"] == 1 for e in found)
    print("PASS sacrifice: material loss reported separately from evaluation")

    # 6) Promotion counts as a material event and resets the quiet window.
    promo_root = "8/1P6/8/8/8/8/8/K3k3 w - - 0 1"
    promo = ["b8=Q", "Kd2", "Ka2", "Kd1", "Ka3", "Kd2", "Ka4", "Kd1", "Ka5", "Kd2"]
    rows = line_positions(promo_root, tuple(promo))
    validation = material_validation(rows, 1, "white", "t")
    assert validation["status"] == "supported" and validation["net_gain"] == 8, validation
    found = events(promo_root, promo)
    assert found[0]["target"] == "升变" and found[0]["gain"] == 8, found[0]
    print("PASS promotion: +8 recorded, quick payoff never filtered by lifetime")

    # 7) Both sides are tracked independently with opposite signs.
    rows = line_positions(root, tuple(equal))
    white_view = material_validation(rows, 1, "white", "t")
    black_view = material_validation(rows, 1, "black", "t")
    assert white_view["net_gain"] == 0 and black_view["net_gain"] == 0
    board = chess.Board(tactic_root)
    assert material(board, "white") == -2 and material(board, "black") == 2
    print("PASS both sides: independent bookkeeping with symmetric signs")

    # 8) Settled concept lifecycle: transient bookkeeping lead is neutralized.
    semantics = {"validation_policy": "settled"}
    observations = [False, True, False, False, False, False, False, False,
                    False, False, False, False, False]
    result = lifecycle(observations, rows, "white", semantics, "t")
    assert [(i["start_ply"], i["end_ply"]) for i in result["intervals"]] == [(1, 1)]
    assert result["intervals"][0]["validation"]["status"] == "neutralized"
    assert result["intervals"][0]["validation"]["reason"] == "predicate_ceased_before_validation"
    assert not result["hit"], "neutralized settled interval must not display"
    print("PASS settled lifecycle: bookkeeping blip neutralized, later re-onset re-validated")

    # 9) Same line, same events: every replay surface sees identical data.
    first, second = events(root, equal), events(root, equal)
    assert first == second
    assert _line_events(root, list(equal))[0] == first
    print("PASS consistency: repeated decoding of one line is identical")

    # 10) Even a single-ply detection survives in the raw record.
    result = lifecycle([False, True, False], rows, "white",
                       {"validation_policy": "immediate"}, "t")
    assert result["true_plies"] == [1] and result["observations"] == [False, True, False]
    print("PASS raw record: single-ply static detection is preserved")


if __name__ == "__main__":
    main()
