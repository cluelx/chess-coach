"""Decode must replay persisted PVs only and report missing data."""
import chess
import pytest

from src import db
from src import decode_saved


@pytest.fixture()
def saved(monkeypatch):
    analysis = {
        "moves": [{
            "fen": chess.STARTING_FEN, "uci": "e2e4", "san": "e4", "cp_before": 30,
            "cp_after": 20, "loss": 10, "classification": "best",
            "best": {"uci": "e2e4", "san": "e4", "pv_uci": ["e2e4", "e7e5"],
                     "pv_san": ["e4", "e5"]},
            "pv_after": ["e7e5"],
        }],
        "findings": [],
    }
    monkeypatch.setattr(db, "saved_review", lambda learner_id, review_id: {
        "pgn": "", "color": "white", "depth": 20, "ply": 0,
        "res": {"id": review_id, **analysis},
    })
    monkeypatch.setattr(decode_saved, "_static_concepts", lambda fen: [])
    return analysis


def test_decode_replays_stored_pv_without_search(saved):
    result = decode_saved.decode_review(1, 1, learner_id="test")
    assert result["source"] == "saved_review_pv_only"
    assert result["generation"] == "stored_pv_no_search"
    assert result["status"] == "ok"
    assert result["pv_completeness"] == "legacy_may_be_truncated"
    assert len(result["lines"]) == 2
    assert result["lines"][0]["san"] == ["e4", "e5"]
    assert result["lines"][1]["san"] == ["e4", "e5"]
    assert result["lines"][0]["positions"][1]["uci"] == "e2e4"
    assert result["lines"][0]["positions"][1]["stable"] is True


def test_decode_reports_missing_pv_instead_of_searching(saved, monkeypatch):
    saved["moves"][0]["best"] = None
    saved["moves"][0]["pv_after"] = []
    result = decode_saved.decode_review(1, 1, learner_id="test")
    assert result["status"] == "partial"
    assert "recommended_pv" in result["missing_pv"]
    assert "actual_continuation" in result["missing_pv"]
    assert any("未用搜索补齐" in item for item in result["limitations"])
