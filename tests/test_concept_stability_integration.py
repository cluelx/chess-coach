"""The Lab uses its own branch sampler and works with frozen source provenance."""
import hashlib
import json

import chess

from src import concept_stability as stability, move_explanation, paths


def test_fixed_move_grid_uses_real_reply_profiles(monkeypatch):
    calls = []
    monkeypatch.setattr(stability.engine, "find_binary", lambda: None)
    monkeypatch.setattr(stability.engine, "info", lambda: {"available": False})
    # Using production Decode here would give identical PV-only searches for
    # all reply profiles and an empty coach.concepts.
    def wrong_dispatch(*args, **kwargs):
        raise AssertionError("ordinary replay/decode is not a branch experiment")

    monkeypatch.setattr(move_explanation, "explain", wrong_dispatch)
    name = next(iter(move_explanation._CONCEPTS))

    def experiment_reply(fen, recommended, played, **kwargs):
        calls.append((fen, recommended, played, kwargs["depth"], kwargs["reply_counts"]))
        side = {"state": "advantage", "trend": "stable",
                "future": {"total": 2, "pending": 0, "hits": 1}}
        return {"status": "ok", "quality": {"evaluated": 30},
                "coach": {"concepts": [{"name": name, "text": "fixture", "available": True,
                                        "current_state": "advantage",
                                        "moves": {"positive": side, "negative": side}}]},
                "motifs": [{"name": name}]}

    monkeypatch.setattr(move_explanation, "explain_for_stability", experiment_reply)
    report = stability.experiment(chess.STARTING_FEN, "e2e4", "d2d4",
                                  depths=(10,), reply_profiles=((1, 1), (2, 1)))
    assert calls == [(chess.STARTING_FEN, "e2e4", "d2d4", 10, p) for p in ((1, 1), (2, 1))]
    observations = next(x for x in report["comparison"]["concepts"] if x["name"] == name)
    assert observations["status"] == "stable" and observations["valid_runs"] == 2
    assert report["source_sha256"]["src/move_explanation.py"] == hashlib.sha256(
        paths.resource_path("src", "move_explanation.py").read_bytes()).hexdigest()


def test_frozen_provenance_does_not_need_original_modules(monkeypatch, tmp_path):
    expected = stability._source_fingerprints()
    frozen_src = tmp_path / "src"
    frozen_src.mkdir()
    (frozen_src / "concept-stability-sha256.json").write_text(json.dumps(expected), encoding="utf-8")
    monkeypatch.setattr(paths, "app_root", lambda: tmp_path)
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    assert not (frozen_src / "move_explanation.py").exists()
    assert stability._source_fingerprints() == expected
