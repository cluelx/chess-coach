"""Identity matching must be alias-only and explicit about ambiguity."""
import pytest

from src import db, identity


@pytest.fixture()
def local_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "identity.db"))
    db.init_db()
    db.ensure_learner("test")
    return "test"


def test_aliases_match_case_insensitively(local_db):
    identity.add_identity(local_db, "lichess", "Alice")
    result = identity.match_game({"White": "aLiCe", "Black": "Other"}, local_db, "lichess")
    assert result["status"] == "matched"
    assert result["color"] == "white"
    assert result["white_match"] is True


def test_both_sides_ambiguous_and_no_match_are_not_guessed(local_db):
    identity.add_identity(local_db, "lichess", "Alice")
    identity.add_identity(local_db, "lichess", "Bob")
    both = identity.match_game({"White": "Alice", "Black": "bob"}, local_db, "lichess")
    assert both["status"] == "ambiguous"
    assert both["color"] is None
    none = identity.match_game({"White": "Carol", "Black": "Dave"}, local_db, "lichess")
    assert none["status"] == "unmatched"
    assert none["color"] is None


def test_elo_headers_never_change_colour(local_db):
    identity.add_identity(local_db, "lichess", "Alice")
    headers = {"White": "Alice", "Black": "Rival", "WhiteElo": "900", "BlackElo": "2400"}
    result = identity.match_game(headers, local_db, "lichess")
    assert result["color"] == "white"


def test_explicit_and_manual_resolution(local_db):
    explicit = identity.resolve_player({"White": "A", "Black": "B"}, "black", local_db)
    assert explicit["status"] == "matched" and explicit["color"] == "black"
    identity.record_resolution(local_db, "g1", "lichess", "A", "B", "white", "manual", "user")
    saved = identity.get_resolution(local_db, "g1")
    assert saved["color"] == "white" and saved["resolved_by"] == "user"
