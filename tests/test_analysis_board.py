"""Analysis-board source tree, move validation and puzzle reveal gate."""
import chess
import pytest
from fastapi import HTTPException

from src import analysis_board


def test_pgn_tree_keeps_comments_nags_and_variations():
    pgn = '[Event "Test"]\n\n1. e4 {main comment} e5 (1... c5 $1 {sicilian}) 2. Nf3 *'
    session = analysis_board.create_session(analysis_board.SessionIn(type="pgn", pgn=pgn))
    nodes = session["nodes"]
    assert session["immutable"] is True
    assert nodes["root"]["children"]
    e4 = nodes[nodes["root"]["children"][0]]
    assert e4["san"] == "e4" and e4["comments"] == ["main comment"]
    assert len(e4["children"]) == 2
    c5 = next(nodes[node_id] for node_id in e4["children"] if nodes[node_id]["san"] == "c5")
    assert 1 in c5["nags"]
    assert c5["origin"] == "source"


def test_move_endpoint_validates_every_move():
    good = analysis_board.make_move(analysis_board.MoveIn(
        fen=chess.STARTING_FEN, uci="e2e4", initial=chess.STARTING_FEN, history=[]))
    assert good["status"] == "ok" and good["node"]["san"] == "e4"
    with pytest.raises(HTTPException) as error:
        analysis_board.make_move(analysis_board.MoveIn(
            fen=chess.STARTING_FEN, uci="e2e5", initial=chess.STARTING_FEN, history=[]))
    assert error.value.status_code == 400


def test_puzzle_solution_is_hidden_without_confirmation(monkeypatch):
    puzzle = {"id": "p1", "fen": chess.STARTING_FEN, "pre": "", "solution": ["e2e4", "e7e5"]}
    monkeypatch.setattr(analysis_board.puzzles, "by_id", lambda puzzle_id: puzzle)
    hidden = analysis_board.create_session(analysis_board.SessionIn(
        type="puzzle", puzzle_id="p1", reveal=False))
    assert hidden["solution"] is None
    assert "未揭示" in hidden["solution_message"]
    with pytest.raises(HTTPException) as error:
        analysis_board.create_session(analysis_board.SessionIn(
            type="puzzle", puzzle_id="p1", reveal=True, confirmed=False))
    assert error.value.status_code == 403
    revealed = analysis_board.create_session(analysis_board.SessionIn(
        type="puzzle", puzzle_id="p1", reveal=True, confirmed=True))
    assert revealed["solution"] == ["e2e4", "e7e5"]


def test_invalid_fen_is_rejected():
    with pytest.raises(HTTPException) as error:
        analysis_board.create_session(analysis_board.SessionIn(type="fen", fen="not a fen"))
    assert error.value.status_code == 400
