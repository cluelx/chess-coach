"""Unit coverage for the unified engine service's deterministic pieces."""
import chess
import pytest

from src import engine_service


def test_win_chance_is_monotonic_and_bounded():
    values = [engine_service.win_chance_white(cp) for cp in (-1500, -300, 0, 300, 1500)]
    assert values == sorted(values)
    assert values[0] < 10 and values[-1] > 90
    assert engine_service.win_chance_white(None, 3) == 100
    assert engine_service.win_chance_white(None, -3) == 0


def test_classification_thresholds_are_versioned():
    assert engine_service.classification(0, True) == "best"
    assert engine_service.classification(0.4) == "good"
    assert engine_service.classification(1.5) == "good"
    assert engine_service.classification(4.0) == "normal"
    assert engine_service.classification(8.0) == "inaccuracy"
    assert engine_service.classification(15.0) == "mistake"
    assert engine_service.classification(20.1) == "blunder"
    assert engine_service.CLASSIFIER_VERSION == "winchance-v2"


def test_terminal_checkmate_reports_mate_zero():
    # Fool's mate: White is to move and checkmated.
    board = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert board.is_checkmate()
    result = engine_service.analyse_position(board.fen(), depth=20, use_cache=False)
    assert result["status"] == "ok"
    assert result["terminal"] is True
    assert result["terminal_kind"] == "checkmate"
    assert result["mate"] == 0
    assert result["scores"]["white"]["cp"] == -10000


def test_stalemate_and_claimable_draw_are_not_engine_searches():
    stalemate = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
    result = engine_service.analyse_position(stalemate, depth=20, use_cache=False)
    assert result["terminal"] is True
    assert result["cp"] == 0
    claim = "8/8/8/8/8/4k3/6P1/4K3 w - - 100 80"
    result = engine_service.analyse_position(claim, depth=20, use_cache=False)
    assert result["status"] == "ok"
    assert result["terminal"] is False
    assert result["draw_claim"] is True


def test_cache_key_changes_with_history_even_for_same_fen():
    initial = chess.STARTING_FEN
    board = engine_service.replay(initial, ["g1f3", "g8f6", "f3g1", "f6g8"])
    key_a = engine_service._cache_key(board, initial, ["g1f3", "g8f6", "f3g1", "f6g8"], 20, 1, None)
    key_b = engine_service._cache_key(board, initial, ["g1f3", "g8f6"], 20, 1, None)
    assert key_a != key_b


def test_analyse_game_reuses_adjacent_scores_and_marks_both_sides(monkeypatch):
    calls = []

    def fake(fen=None, *, initial=None, history=None, depth=20, multipv=1, **kwargs):
        calls.append(len(history or []))
        cp = 40 if len(history or []) == 0 else 10 if len(history or []) == 1 else -20
        return {
            "status": "ok", "cp": cp, "mate": None, "eval": f"{cp/100:+.1f}",
            "best_uci": "e2e4" if len(history or []) == 0 else "e7e5",
            "best_san": "e4" if len(history or []) == 0 else "e5",
            "candidates": [{"uci": "e2e4", "san": "e4", "pv_uci": ["e2e4", "e7e5"],
                            "pv_san": ["e4", "e5"], "mate_white": None}],
            "pv_uci": ["e2e4", "e7e5"], "pv_san": ["e4", "e5"],
            "scores": {"win_chance_white": engine_service.win_chance_white(cp)},
        }

    monkeypatch.setattr(engine_service, "analyse_position", fake)
    result = engine_service.analyse_game(chess.STARTING_FEN, ["e2e4", "e7e5"], depth=20,
                                         use_cache=False, priority="batch")
    assert result["status"] == "ok"
    assert calls == [0, 1, 2]  # one search per position, no re-search per ply
    assert result["moves"][0]["classification"] == "best"
    assert result["moves"][1]["played_pv_is_actual"] is False
    assert result["moves"][1]["recommended_pv_is_hypothetical"] is True
