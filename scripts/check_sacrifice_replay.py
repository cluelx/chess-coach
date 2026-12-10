"""Replay classic sacrifice lines to sanity-check material claims.

Position: Morphy - Duke of Brunswick & Count Isouard, Paris 1858 (Opera Game),
right before 10.Nxb5. The whole combination ends in mate, so no net-gain claim
may be derived from the temporary bookkeeping leads along the way.

Part 1 replays the historical line directly (no engine). Part 2 runs the full
review pipeline with Stockfish on the same position.
"""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import chess

from src.move_explanation import explain, _line_events

GAME = ["e4", "e5", "Nf3", "d6", "d4", "Bg4", "dxe5", "Bxf3", "Qxf3", "dxe5",
        "Bc4", "Nf6", "Qb3", "Qe7", "Nc3", "c6", "Bg5", "b5"]

# 10.Nxb5! cxb5 11.Bxb5+ Nbd7 12.O-O-O Rd8 13.Rxd7 Rxd7 14.Rd1 Qe6
# 15.Bxd7+ Nxd7 16.Qb8+! Nxb8 17.Rd8#
COMBINATION = ["Nxb5", "cxb5", "Bxb5+", "Nbd7", "O-O-O", "Rd8", "Rxd7", "Rxd7",
               "Rd1", "Qe6", "Bxd7+", "Nxd7", "Qb8+", "Nxb8", "Rd8#"]


def main():
    board = chess.Board()
    for san in GAME:
        board.push_san(san)
    fen = board.fen()
    print(f"root fen: {fen}")

    events, pending = _line_events(fen, COMBINATION, terminal=True)
    assert not pending, "terminal mate must not stay pending"
    captures = [e for e in events if e["kind"] in ("capture_gain", "material_exchange")]
    # The whole combination is one unresolved exchange episode: the first capture
    # covers every later capture until the line ends (mate), so exactly one event.
    assert len(captures) == 1 and captures[0]["ply"] == 1, captures
    episode = captures[0]
    assert episode["kind"] == "material_exchange", "a mate line must never claim a settled net gain"
    assert episode["gain"] is None and episode["validation"]["status"] == "inconclusive"
    assert episode["validation"]["evidence_plies"] == [1, 15]
    # White ends down material even though the attack succeeded: bookkeeping only.
    assert episode["validation"]["observed_net_change"] == -10
    assert any(e["kind"] == "mate" for e in events)
    print("PASS opera combination: one unresolved exchange episode, mate ends the line")

    started = time.perf_counter()
    result = explain(fen, "c3b5", "g5f6", depth=12)
    elapsed = time.perf_counter() - started
    assert result["status"] in ("ok", "insufficient", "no_match"), result["status"]

    rows = [r for rows in result["round_events"].values() for r in rows]
    gains = [e for r in rows for e in r["events"] if e["kind"] == "capture_gain"]
    for event in gains:
        assert event["gain"] > 0, event
        assert event["validation"]["status"] == "supported", event
    for r in rows:
        for event in r["events"]:
            if event["kind"] == "material_exchange":
                assert event["gain"] is None or event["gain"] <= 0, event
    if result.get("material_gain"):
        claim = result["material_gain"]
        assert claim["gain"] > 0 and claim["validation"]["status"] == "supported", claim
    print(f"PASS engine pipeline: {len(gains)} confirmed net gains, "
          f"no unconfirmed gain claims, {elapsed:.1f}s at depth 12")

    # Coach prose must label the material row as bookkeeping, not net result.
    for impact in result["coach"]["impacts"]:
        if impact["id"] == "material":
            assert impact["positive"]["trend_label"].startswith("账面"), impact
            assert impact["negative"]["trend_label"].startswith("账面"), impact
    material_row = next(o for o in result["coach"]["overview"] if o["id"] == "material")
    assert "尚未验证交换净收益" in material_row["sides"]["white"]["reason"]
    print("PASS coach wording: material stays 'bookkeeping', overview is qualified")


if __name__ == "__main__":
    main()
