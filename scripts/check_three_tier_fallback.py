"""Tier fallback, display filtering and mate suppression under interval semantics.

The previous version replayed saved experiment evidence keyed to the removed
four-round confirmation rule; per-ply detection makes those expectations
obsolete, so this check now uses synthetic truths at ply level.
No engine, DB writes or network access.
"""
import importlib.util
import io
import contextlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor/binprop"))
from src import engine, move_explanation
import chess

spec = importlib.util.spec_from_file_location('review_runner', ROOT/'vendor/binprop/run_chess_review.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
library = runner.load_library(ROOT/'vendor/binprop/binary_properties/motifs/chess/claude-opus-5.json')
names = {m.source: m.name for m in library.motifs}
from src import concept_policy

# Truths are keyed by (rule name, position key, colour) over per-ply positions.
TACTIC = "checking initiative against the enemy king"
STRATEGY = "material advantage for the side to move"


def row(sans):
    board = chess.Board()
    probe = board.copy()
    return engine._review_row(board, [probe.push_san(s) for s in sans])[1]


POSITIVE = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "d3", "Be7", "O-O", "O-O"]


def truth(name, fens, color="white"):
    return {(name, concept_policy.position_key(fen), color) for fen in fens}


def ranked(samples, truths):
    payload = {'groups': samples, 'before_fen': chess.STARTING_FEN, 'start_limit': 7, 'followup': 3}
    def evaluate(game, source, positions, **kwargs):
        return SimpleNamespace(values=[(names[source], concept_policy.position_key(p.board), p.color) in truths for p in positions])
    output = io.StringIO()
    with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), patch.object(runner, 'evaluate_source', evaluate), contextlib.redirect_stdout(output):
        runner.main()
    return json.loads(output.getvalue())


def main():
    positive = row(POSITIVE)
    negative = row(["a3", "e5", "h3", "Nc6", "b3", "Nf6", "Bb2", "Be7", "d3", "O-O"])
    groups = {"positive": [positive], "negative": [negative], "main": [positive, negative]}
    samples = {side: groups[side] for side in groups}

    # Transient settled material interval (ply 1 only) is filtered per interval,
    # while the same concept lasting to the end of the line stays observable.
    raw = ranked(samples, truth(STRATEGY, [positive["ply_fens"][0]]) | truth(STRATEGY, positive["ply_fens"][5:]))
    item = next(c for c in raw['analysis'] if c['name'] == STRATEGY)
    spans = [(i['start_ply'], i['end_ply']) for i in item['lines']['positive'][0]['intervals']]
    assert spans == [(1, 1), (6, 10)], spans
    assert item['lines']['positive'][0]['intervals'][0]['validation']['status'] == 'neutralized'
    assert not raw['tier'], raw['tier']

    # A tactic appearing only on the positive line reaches the mainline tier
    # (strict would need at least two positive branches; see select_fallback below).
    raw = ranked(samples, truth(TACTIC, positive["ply_fens"][2:4]))
    item = next(c for c in raw['analysis'] if c['name'] == TACTIC)
    assert item['lines']['positive'][0]['hit'] and not item['lines']['negative'][0]['hit']
    assert item['main_difference'] and not item['strict_qualified'], item
    assert raw['tier'] == 'mainline' and len(raw['motifs']) == 1, raw['tier']
    print('PASS: mainline tier via interval hits; transient settled interval filtered alone')

    def candidate(name, strict=False, main=False, gap=False):
        return (main, 0, 0, dict(name=name, strict_qualified=strict, main_difference=main, gap_qualified=gap))
    tier, rows = runner.select_fallback([candidate(TACTIC, strict=True), candidate(STRATEGY, main=True), candidate(TACTIC, gap=True)])
    assert tier == 'strict' and [r['name'] for r in rows] == [TACTIC]
    tier, rows = runner.select_fallback([candidate(STRATEGY, main=True), candidate(TACTIC, gap=True)])
    assert tier == 'branch_gap' and [r['name'] for r in rows] == [TACTIC]
    tier, rows = runner.select_fallback([candidate(STRATEGY, main=True)])
    assert tier == 'mainline' and [r['name'] for r in rows] == [STRATEGY]

    # Mate outcomes suppress concept display without mutating raw detections.
    truth_set = truth(TACTIC, positive["ply_fens"][2:4])
    roots = {s: {"branches": groups[s], "main": groups[s][0], "forced_mate": True,
                 "evaluation_cp": 30 if s == "positive" else -30} for s in ("positive", "negative")}
    with patch.object(engine, 'comparison_positions', return_value=roots), \
         patch.object(engine, 'extend_review_lines', return_value=False), \
         patch.object(move_explanation, '_ranked_concepts', side_effect=lambda samples, before_fen: ranked(samples, truth_set)):
        result = move_explanation.explain(chess.STARTING_FEN, "e2e4", "a2a3", depth=10)
    assert result['mate_outcome'] == 'both_win', result.get('mate_outcome')
    assert result['motifs'] == []
    assert all(not row['concepts'] for rows in result['round_events'].values() for row in rows)
    # Raw intervals still live inside concept_analysis for inspection.
    kept = next(c for c in result['concept_analysis'] if c['name'] == TACTIC)
    assert kept['lines']['positive'][0]['intervals'], 'raw detection must survive display suppression'
    print('PASS: tier precedence, mate suppression and evidence branches under interval semantics')


if __name__ == '__main__':
    main()
