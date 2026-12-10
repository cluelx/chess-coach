"""Controlled parameter sensitivity experiments; keep the compared moves fixed."""
from __future__ import annotations

import hashlib
import itertools
from pathlib import Path
import time

from . import engine, move_explanation
from .concept_policy import VERSION


def _future_signature(future):
    if not future["total"] or future["pending"]:
        return "unknown"
    return "absent" if not future["hits"] else "all_sampled" if future["hits"] == future["total"] else "some_sampled"


def signature(concept):
    return (concept["current_state"], *(
        (concept["moves"][side]["state"], concept["moves"][side]["trend"],
         _future_signature(concept["moves"][side]["future"])) for side in ("positive", "negative")))


def compare_runs(runs):
    all_names = sorted(set(move_explanation._CONCEPTS) | {c["name"] for r in runs for c in r.get("concepts", [])})
    comparisons = []
    for name in all_names:
        observations = [next((c for c in r.get("concepts", []) if c["name"] == name), None) for r in runs]
        valid = [c for c in observations if c and c["available"] and c["current_state"] != "unknown"
                 and all(c["moves"][s]["state"] != "unknown" and _future_signature(c["moves"][s]["future"]) != "unknown"
                         for s in ("positive", "negative"))]
        complete = len(valid) == len(runs) and len(runs) >= 2
        same = complete and len({signature(c) for c in valid}) == 1
        signal = any(c["current_state"] != "neutral" or any(c["moves"][s]["state"] != "neutral" or c["moves"][s]["future"]["hits"]
                     for s in ("positive", "negative")) for c in valid)
        status = "incomplete" if not complete else "sensitive" if not same else "stable" if signal else "no_signal"
        # Keep the three claims separate: a volatile continuation sample must
        # not erase agreement on the directly observed board state.
        dimensions = {}
        for dimension in ("current", "trend", "opportunity"):
            measured = []
            for c in observations:
                if not c or not c["available"]:
                    continue
                value = (c["current_state"] if dimension == "current" else
                         tuple(c["moves"][s]["trend"] for s in ("positive", "negative")) if dimension == "trend" else
                         tuple(_future_signature(c["moves"][s]["future"]) for s in ("positive", "negative")))
                if value == "unknown" or (isinstance(value, tuple) and "unknown" in value):
                    continue
                measured.append(value)
            dimensions[dimension] = ("incomplete" if len(measured) != len(runs) or len(runs) < 2 else
                                     "stable" if len(set(measured)) == 1 else "sensitive")
        comparisons.append({"name": name, "text": next((c["text"] for c in observations if c), move_explanation._CONCEPTS.get(name, name)),
                            "status": status, "dimensions": dimensions, "valid_runs": len(valid), "total_runs": len(runs),
                            "signatures": [signature(c) if c and c["available"] else None for c in observations]})
    sets = [set(r.get("selected", [])) for r in runs]
    pairwise = []
    for i, j in itertools.combinations(range(len(runs)), 2):
        union = sets[i] | sets[j]
        pairwise.append({"runs": [i, j], "selected_jaccard": len(sets[i] & sets[j]) / len(union) if union else None,
                         "both_empty": not union})
    return {"concepts": comparisons, "pairwise": pairwise,
            "dimensions": {d: {s: sum(c["dimensions"][d] == s for c in comparisons)
                               for s in ("stable", "sensitive", "incomplete")} for d in ("current", "trend", "opportunity")},
            "counts": {s: sum(c["status"] == s for c in comparisons)
                       for s in ("stable", "sensitive", "incomplete", "no_signal")}}


def experiment(fen, recommended, played, *, depths=(10, 12), reply_profiles=((1, 1), (3, 2)),
               initial=None, history=None, on_run=None):
    profiles = list(dict.fromkeys((d, tuple(p)) for d in depths for p in reply_profiles))
    if not 2 <= len(profiles) <= 8:
        raise ValueError("稳定性实验需要2–8组不同参数")
    if any(type(d) is not int or not 10 <= d <= 19 or len(p) != 2 or any(type(n) is not int or not 1 <= n <= 4 for n in p) for d, p in profiles):
        raise ValueError("深度须为10–19，两层候选数量须为1–4")
    root = engine._replay_history(initial, history or []) if initial else __import__("chess").Board(fen)
    if root.fen() != fen or not root.is_valid():
        raise ValueError("局面与历史不一致")
    if root.parse_uci(recommended) == root.parse_uci(played):
        raise ValueError("需要两手不同的合法走法")
    binary = engine.find_binary()
    report = {"version": VERSION, "fen": fen, "recommended": recommended, "played": played,
              "engine": engine.info(), "engine_sha256": hashlib.sha256(Path(binary).read_bytes()).hexdigest() if binary else None,
              "source_sha256": {str(p.relative_to(Path(__file__).resolve().parents[1])): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in [Path(__file__), Path(__file__).with_name("engine.py"), Path(__file__).with_name("move_explanation.py"),
                                          Path(__file__).with_name("coach_analysis.py"), Path(__file__).with_name("concept_policy.py"),
                                          Path(__file__).resolve().parents[1] / "vendor/binprop/run_chess_review.py",
                                          Path(__file__).resolve().parents[1] / "vendor/binprop/binary_properties/motifs/chess/claude-opus-5.json"]},
              "method": "Fixed root moves; fresh UCI game for each uncached search; one thread. Compare states, immediate trends and continuation support categories.",
              "limitations": "稳定只针对本次有限参数网格；采样频次不是概率，也不证明概念规则符合所有棋理。",
              "runs": []}
    for depth, replies in profiles:
        started = time.perf_counter()
        try:
            result = move_explanation.explain(fen, recommended, played, initial=initial, history=history,
                                              depth=depth, reply_counts=replies)
            row = {"depth": depth, "reply_counts": list(replies), "status": result["status"],
                   "quality": result.get("quality", {}), "concepts": result.get("coach", {}).get("concepts", []),
                   "selected": [m["name"] for m in result.get("motifs", [])],
                   "evaluations": result.get("evaluations", {})}
        except (OSError, TimeoutError, RuntimeError) as exc:
            row = {"depth": depth, "reply_counts": list(replies), "status": "failed", "error": type(exc).__name__}
        row["seconds"] = round(time.perf_counter() - started, 3)
        report["runs"].append(row)
        report["comparison"] = compare_runs(report["runs"])
        if on_run:
            on_run(report)
    return report
