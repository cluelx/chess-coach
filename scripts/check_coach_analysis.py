"""Semantic regression tests: temporal rules, unknowns, dedup and teaching claims."""
import copy
import importlib.util
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor/binprop"))
import chess
from src import engine, move_explanation, coach_analysis, concept_policy, concept_stability
from src.concept_lifecycle import lifecycle, line_positions

spec = importlib.util.spec_from_file_location("temporal_runner", ROOT / "vendor/binprop/run_chess_review.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
library = runner.load_library(ROOT / "vendor/binprop/binary_properties/motifs/chess/claude-opus-5.json")
NAMES = {m.source: m.name for m in library.motifs}
TACTIC = "checking initiative against the enemy king"
STRATEGY = "material advantage for the side to move"


def row(sans):
    board = chess.Board()
    probe = board.copy()
    return engine._review_row(board, [probe.push_san(san) for san in sans])[1]


POSITIVE = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "d3", "Be7", "O-O", "O-O"]
NEGATIVE = ["a3", "e5", "h3", "Nc6", "b3", "Nf6", "Bb2", "Be7", "d3", "O-O"]


def samples():
    positive, negative = row(POSITIVE), row(NEGATIVE)
    return {"positive": [positive], "negative": [negative], "main": [positive, negative]}


def classify(groups, truths=None, failing=None, before_fen=chess.STARTING_FEN):
    truths = truths or {}
    def evaluate(game, source, positions, **kw):
        name = NAMES[source]
        if name == failing:
            raise TimeoutError("test rule timeout")
        return SimpleNamespace(values=[(name, concept_policy.position_key(p.board), p.color) in truths for p in positions])
    with patch.object(runner, "evaluate_source", evaluate):
        return runner.analyse({"groups": groups, "before_fen": before_fen, "start_limit": 3, "followup": 3})


def truth(name, fens, color="white"):
    return {(name, concept_policy.position_key(fen), color) for fen in fens}


class Semantics(unittest.TestCase):
    def setUp(self):
        # These tests vary mocked rule observations for identical chess requests.
        # A production request cache would otherwise reuse another test's fixture.
        from src import decode_cache
        self.cache_patch = patch.object(decode_cache, "get_or_compute", side_effect=lambda request, compute: compute())
        self.cache_patch.start()
        self.addCleanup(self.cache_patch.stop)

    def test_all_30_policies_are_explicit(self):
        self.assertEqual(set(NAMES.values()), set(concept_policy.FAMILIES))
        self.assertEqual(len(NAMES), 30)

    def test_lifecycle_records_two_intervals_without_persistence_rule(self):
        # F T T F F T T T must yield [1,2] and [5,7], never one collapsed span.
        fen, sans = chess.STARTING_FEN, ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "d3"]
        rows = line_positions(fen, tuple(sans))
        result = lifecycle([False, True, True, False, False, True, True, True], rows, "white",
                           {"validation_policy": "immediate"}, "t")
        self.assertEqual([(i["start_ply"], i["end_ply"]) for i in result["intervals"]], [(1, 2), (5, 7)])
        self.assertEqual([i["onset"] for i in result["intervals"]], ["appeared", "reappeared"])
        self.assertTrue(result["intervals"][1]["open_ended"])
        self.assertFalse(result["intervals"][0]["open_ended"])
        self.assertIn({"ply": 3, "event": "disappeared", "unknown_as_false": False}, result["lifecycle_events"])
        self.assertFalse(result["present_at_root"])

    def test_lifecycle_unknown_keeps_gap_and_raw_observation(self):
        fen, sans = chess.STARTING_FEN, ["e4", "e5", "Nf3"]
        rows = line_positions(fen, tuple(sans))
        result = lifecycle([True, None, True], rows, "white", {"validation_policy": "immediate"}, "t")
        self.assertEqual([(i["start_ply"], i["end_ply"]) for i in result["intervals"]], [(0, 0), (2, 2)])
        self.assertEqual(result["observations"], [True, None, True])
        self.assertEqual(result["unknown_plies"], [1])
        self.assertTrue(any(e["ply"] == 1 and e["unknown_as_false"] for e in result["lifecycle_events"]))

    def test_root_presence_is_existing_not_appeared(self):
        rows = line_positions(chess.STARTING_FEN, ("e4", "e5"))
        result = lifecycle([True, True, False], rows, "white", {"validation_policy": "immediate"}, "t")
        self.assertTrue(result["present_at_root"])
        self.assertEqual(result["intervals"][0]["onset"], "existing")

    def test_single_ply_immediate_interval_is_displayed(self):
        # No fixed four-round persistence: one half-move of detection is kept.
        rows = line_positions(chess.STARTING_FEN, ("e4", "e5", "Nf3", "Nc6"))
        result = lifecycle([False, False, True, False, False], rows, "white", {"validation_policy": "immediate"}, "t")
        self.assertEqual([(i["start_ply"], i["end_ply"]) for i in result["intervals"]], [(2, 2)])
        self.assertTrue(result["hit"])
        self.assertEqual(result["intervals"][0]["validation"]["status"], "unverified")

    def test_robustness_interval_earns_single_reply_evidence(self):
        groups = samples()
        fens = groups["positive"][0]["ply_fens"][2:5]
        raw = classify(groups, truth("safe piece infiltration in enemy territory", fens))
        item = next(c for c in raw["analysis"] if c["name"] == "safe piece infiltration in enemy territory")
        interval = item["lines"]["positive"][0]["intervals"][0]
        self.assertEqual((interval["start_ply"], interval["end_ply"]), (3, 5))
        self.assertEqual(interval["validation"]["status"], "supported")
        self.assertEqual(interval["validation"]["verified_at_ply"], 4)
        self.assertTrue(interval["displayable"])

    def test_tactic_detects_odd_ply_and_disappearance(self):
        groups = samples()
        raw = classify(groups, truth(TACTIC, groups["positive"][0]["ply_fens"][:1]))
        item = next(c for c in raw["analysis"] if c["name"] == TACTIC)
        self.assertEqual(item["lines"]["positive"][0]["plies"], [1])
        self.assertFalse(item["lines"]["positive"][0]["pending"])
        self.assertTrue(item["main_difference"])

    def test_strategy_transient_is_not_confirmed(self):
        groups = samples()
        raw = classify(groups, truth(STRATEGY, groups["positive"][0]["checkpoints"][:1]))
        item = next(c for c in raw["analysis"] if c["name"] == STRATEGY)
        self.assertFalse(item["lines"]["positive"][0]["hit"])

    def test_duplicates_do_not_inflate_evidence(self):
        groups = samples(); groups["positive"] *= 3
        raw = classify(groups, truth(TACTIC, groups["positive"][0]["ply_fens"][2:3]))
        item = next(c for c in raw["analysis"] if c["name"] == TACTIC)
        self.assertEqual(item["positive_total"], 1)
        self.assertEqual(item["positive_indices"], [0])

    def test_similar_transpositions_share_one_evidence_unit(self):
        a = row(["e4", "Nf6", "Nc3", "Nc6", "Nf3", "e5"])
        b = row(["e4", "Nc6", "Nf3", "Nf6", "Nc3", "e5"])
        self.assertEqual(concept_policy.position_key(a["ply_fens"][-1]), concept_policy.position_key(b["ply_fens"][-1]))
        groups = samples(); groups["positive"] = [a, b]
        raw = classify(groups, truth(TACTIC, a["ply_fens"][-1:]))
        item = next(c for c in raw["analysis"] if c["name"] == TACTIC)
        self.assertEqual(item["positive_total"], 1)

    def test_transpositions_with_distinct_tactics_remain_separate(self):
        a = row(["e4", "Nf6", "Nc3", "Nc6", "Nf3", "e5"])
        b = row(["e4", "Nc6", "Nf3", "Nf6", "Nc3", "e5"])
        groups = samples(); groups["positive"] = [a, b]
        raw = classify(groups, truth(TACTIC, a["ply_fens"][1:2]))
        item = next(c for c in raw["analysis"] if c["name"] == TACTIC)
        self.assertEqual(item["positive_total"], 2)

    def test_rule_failure_is_unknown_not_negative(self):
        raw = classify(samples(), failing=TACTIC)
        item = next(c for c in raw["analysis"] if c["name"] == TACTIC)
        self.assertFalse(item["available"])
        self.assertEqual(raw["evaluated"], 29)
        self.assertEqual(raw["errors"][0]["name"], TACTIC)

    def test_boolean_state_is_not_a_probability(self):
        self.assertEqual(coach_analysis.concept_state({"white": False, "black": True}, "white"), "bad")
        self.assertEqual(coach_analysis.concept_state({"white": False, "black": False}, "white"), "neutral")
        self.assertEqual(coach_analysis.concept_state({"white": True, "black": True}, "white"), "unknown")
        self.assertEqual(coach_analysis.trend("bad", "neutral"), "improved")
        self.assertEqual(coach_analysis.trend("good", "good"), "maintained")

    def test_absolute_safety_can_hold_for_both_sides(self):
        for side in ("white", "black"):
            self.assertEqual(coach_analysis.concept_state({"white": True, "black": True}, side,
                             absolute=True, fen=chess.STARTING_FEN), "good")
        self.assertEqual(coach_analysis.concept_state({"white": False, "black": True}, "white",
                         absolute=True, fen="4k3/8/8/8/8/8/8/4R1K1 w - - 0 1"), "unknown")

    def test_inapplicable_future_is_not_counted_as_absence(self):
        board = chess.Board("8/5pk1/6p1/4P3/5KP1/8/8/8 w - - 0 1")
        probe = board.copy()
        path = [probe.push_san(s) for s in ["Ke4", "Kf8", "Kd4", "Ke7", "Kc5", "Kd7"]]
        line = engine._review_row(board, path)[1]
        groups = {"positive": [line], "negative": [line], "main": [line, line]}
        def evaluate(game, source, positions, **kw):
            name = NAMES[source]
            # The absolute safety rule reports unknown when its material gate fails.
            if name == "own camp free of enemy pressure":
                return SimpleNamespace(values=[None] * len(positions))
            return SimpleNamespace(values=[False] * len(positions))
        with patch.object(runner, "evaluate_source", evaluate):
            raw = runner.analyse({"groups": groups, "before_fen": board.fen(), "start_limit": 3, "followup": 3})
        concept = next(c for c in raw["analysis"] if c["name"] == "own camp free of enemy pressure")
        row = concept["lines"]["negative"][0]
        self.assertEqual(row["unknown_plies"], list(range(len(row["observations"]))))
        self.assertFalse(row["hit"])
        self.assertFalse(concept["strict_qualified"])

    def _explain(self, name=TACTIC, ply=3, fail=False):
        groups = samples()
        roots = {s: {"branches": groups[s], "main": groups[s][0], "forced_mate": False,
                     "evaluation_cp": 30 if s == "positive" else -30} for s in ("positive", "negative")}
        truths = truth(name, groups["positive"][0]["ply_fens"][ply - 1:ply])
        with patch.object(engine, "comparison_positions", return_value=roots), patch.object(engine, "extend_review_lines", return_value=False), \
             patch.object(move_explanation, "_ranked_concepts", side_effect=lambda groups, before_fen: classify(groups, truths, name if fail else None)):
            return move_explanation.explain(chess.STARTING_FEN, "e2e4", "a2a3", depth=10)

    def test_future_never_becomes_current_advantage(self):
        result = self._explain()
        concept = next(c for c in result["coach"]["concepts"] if c["name"] == TACTIC)
        self.assertEqual(concept["current_state"], "neutral")
        self.assertEqual(concept["moves"]["positive"]["trend"], "maintained")
        future = concept["moves"]["positive"]["future"]
        self.assertEqual(future["hits"], 1)
        self.assertFalse(future["is_probability"])
        ref = future["evidence"][0]
        path = next(e for e in result["coach"]["evidence"] if e["id"] == ref["line_id"])
        self.assertEqual(path["san"][ref["ply"] - 1], "Nf3")
        # Immediate-policy concepts carry detection only; no tactical proof was run.
        self.assertIsNone(ref["verified_through_ply"])

    def test_immediate_is_not_mislabeled_future(self):
        result = self._explain(ply=1)
        concept = next(c for c in result["coach"]["concepts"] if c["name"] == TACTIC)
        self.assertEqual(concept["moves"]["positive"]["trend"], "improved")
        self.assertEqual(concept["moves"]["positive"]["future"]["hits"], 0)

    def test_black_perspective_overview_is_symmetric(self):
        board = chess.Board(); board.push_san("e4")
        mirrored = board.mirror()
        first, second = coach_analysis.overview(board.fen()), coach_analysis.overview(mirrored.fen())
        for a, b in zip(first, second):
            self.assertEqual(a["sides"]["white"], b["sides"]["black"])
            self.assertEqual(a["sides"]["black"], b["sides"]["white"])

    def test_failure_propagates_to_coach(self):
        result = self._explain(fail=True)
        concept = next(c for c in result["coach"]["concepts"] if c["name"] == TACTIC)
        self.assertEqual(concept["current_state"], "unknown")
        self.assertEqual(result["quality"]["evaluated"], 29)

    def test_stability_missing_and_empty_are_not_success(self):
        result = self._explain()
        run = {"concepts": result["coach"]["concepts"], "selected": []}
        summary = concept_stability.compare_runs([run, {"status": "failed"}])
        self.assertEqual(summary["counts"]["incomplete"], 30)
        empty = concept_stability.compare_runs([{"status": "failed"}, {"status": "failed"}])
        self.assertEqual(empty["counts"]["incomplete"], 30)
        self.assertIsNone(summary["pairwise"][0]["selected_jaccard"])

    def test_parameter_sensitivity_is_detected(self):
        result = self._explain()
        run = {"concepts": result["coach"]["concepts"], "selected": []}
        altered = copy.deepcopy(run)
        c = next(c for c in altered["concepts"] if c["name"] == TACTIC)
        c["moves"]["positive"]["future"]["hits"] = 0
        summary = concept_stability.compare_runs([run, altered])
        compared = next(c for c in summary["concepts"] if c["name"] == TACTIC)
        self.assertEqual(compared["status"], "sensitive")
        self.assertEqual(compared["dimensions"], {"current": "stable", "trend": "stable", "opportunity": "sensitive"})

    def test_real_positions_in_evidence_are_legal(self):
        for line in self._explain()["coach"]["evidence"]:
            board = chess.Board(line["fens"][0])
            for san, fen in zip(line["san"], line["fens"][1:]):
                board.push_san(san)
                self.assertEqual(board.fen(), fen)

    def test_main_variations_keep_their_roles_after_dedup(self):
        lines = [e for e in self._explain()["coach"]["evidence"] if e["group"] == "main"]
        self.assertEqual([(e["index"], e["san"][0]) for e in lines], [(0, "e4"), (1, "a3")])

    def test_same_move_has_equal_states_and_no_comparison_claim(self):
        line = row(POSITIVE)
        with patch.object(engine, "_get", return_value=object()), patch.object(engine, "_review_main_line", return_value={}), \
             patch.object(engine, "_review_continuation", return_value=[chess.Move.from_uci(u) for u in ["e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8e7", "e1g1", "e8g8"]]), \
             patch.object(engine, "extend_review_lines", return_value=False), \
             patch.object(move_explanation, "_ranked_concepts", side_effect=lambda groups, before_fen: classify(groups)):
            result = move_explanation.explain(chess.STARTING_FEN, "e2e4", "e2e4", depth=10)
        self.assertTrue(result["same_move"])
        self.assertIn("无需判断两手优劣", result["coach"]["summary"]["text"])
        for item in result["coach"]["concepts"]:
            self.assertEqual(item["moves"]["positive"], item["moves"]["negative"])

    def test_distinct_temporal_evidence_is_not_folded(self):
        a = {"name": "opponent starved of forcing resources", "positive_indices": [0],
             "lines": {"positive": [{"true_plies": [1]}]}}
        b = {"name": TACTIC, "positive_indices": [0], "lines": {"positive": [{"true_plies": [3]}]}}
        self.assertEqual(len(concept_policy.deduplicate_concepts([a, b])), 2)
        b["lines"] = a["lines"]
        self.assertEqual(len(concept_policy.deduplicate_concepts([a, b])), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
