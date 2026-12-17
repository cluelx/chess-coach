"""Evaluate root and every half-move, independently for both colors."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.concept_policy import VERSION, policy, position_key, deduplicate_concepts
from src.concept_lifecycle import lifecycle, line_positions
from binary_properties.io import load_library, position_from_dict
from binary_properties.runtime import evaluate_source


def select_fallback(candidates):
    ordered = sorted(candidates, key=lambda item: item[:3], reverse=True)
    for tier, flag in (("strict", "strict_qualified"), ("branch_gap", "gap_qualified"), ("mainline", "main_difference")):
        selected = [dict(item[3], tier=tier) for item in ordered if item[3][flag]]
        if selected:
            return tier, deduplicate_concepts(selected)
    return None, []


def analyse(data):
    groups = data["groups"]
    start_limit, followup = data["start_limit"], data["followup"]
    library = load_library(Path(__file__).parent / "binary_properties/motifs/chess/claude-opus-5.json")
    positions, unique, indexes = [], {}, {}

    def register(fen, color):
        key = position_key(fen), color
        if key not in unique:
            unique[key] = len(positions)
            positions.append(position_from_dict({"fen": fen, "color": color}, "chess"))
        return unique[key]

    pending_rows = {side: set() for side in groups}
    events = {side: [[] for _ in rows] for side, rows in groups.items()}
    if not data.get("before_fen"):
        raise ValueError("before_fen is required for root-inclusive concept analysis")
    line_rows = {}
    for side, rows in groups.items():
        line_rows[side] = [line_positions(data["before_fen"], tuple(row["san"])) for row in rows]
        indexes[side] = [{c: [register(p["fen"], c) for p in positions]
                          for c in ("white", "black")} for positions in line_rows[side]]
    observations = {}
    if data.get("before_fen"):
        observations["before"] = {c: register(data["before_fen"], c) for c in ("white", "black")}
    for side in ("positive", "negative"):
        rows = groups.get(side, [])
        if rows and rows[0].get("ply_fens"):
            observations[side] = {c: register(rows[0]["ply_fens"][0], c) for c in ("white", "black")}

    # Each rule still runs in its own filtered and deadline-bounded worker.
    # Small fan-out reduces the process-start bottleneck in the parameter grid;
    # evaluation results are assembled in the original library order.
    motifs = tuple(library.motifs) if positions else ()

    def measure(motif):
        try:
            return evaluate_source("chess", motif.source, positions, timeout=8.0).values, None
        except Exception as exc:
            return [None] * len(positions), type(exc).__name__

    with ThreadPoolExecutor(max_workers=3) as pool:
        measured = list(pool.map(measure, motifs))

    before, analyses, candidates, errors = {}, [], [], []
    for motif, (values, error) in zip(motifs, measured, strict=True):
        semantics = policy(motif.name)
        if error:
            errors.append({"name": motif.name, "error": error})
        observed = {key: {color: values[index] for color, index in sides.items()} for key, sides in observations.items()}
        mover = groups["positive"][0]["color"] if groups.get("positive") else "white"
        if "before" in observed:
            before[motif.name] = observed["before"][mover]
        verdicts = {}
        for side, lines in indexes.items():
            verdicts[side] = []
            for i, line in enumerate(lines):
                row = groups[side][i]
                both = {color: lifecycle([values[index] for index in line[color]],
                         line_rows[side][i], color, semantics, f"{side}-{i}", terminal=row["terminal"])
                        for color in ("white", "black")}
                entry = {**both[row["color"]], "sides": both}
                verdicts[side].append(entry)
                if entry["pending"]:
                    pending_rows[side].add(i)
                # Full raw traces remain in analysis; display events contain only accepted intervals.
                if entry["hit"]:
                    events[side][i].append({"name": motif.name, **semantics, **entry})

        # Transpositions count once only when temporal evidence also matches.
        def units(side):
            representatives = {}
            for i, entry in enumerate(verdicts.get(side, [])):
                row = groups[side][i]
                fens = row.get("ply_fens") or row["checkpoints"]
                endpoint = position_key(fens[-1]) if fens else tuple(row["san"])
                key = endpoint, tuple(entry["observations"]), tuple(entry["plies"]), entry["pending"]
                representatives.setdefault(key, i)
            return list(representatives.values())

        positive_units, negative_units = units("positive"), units("negative")
        hits = [i for i in positive_units if verdicts["positive"][i]["hit"]]
        negatives = [i for i in negative_units if verdicts["negative"][i]["hit"]]
        unknown = sum(verdicts["negative"][i]["pending"] and not verdicts["negative"][i]["hit"] for i in negative_units)
        strict = (bool(negative_units) and len(hits) >= 2 and len(hits) * 2 >= len(positive_units)
                  and (len(negatives) + unknown) * 4 <= len(negative_units))
        main = verdicts.get("main", [])
        main_difference = len(main) == 2 and main[0]["hit"] and not (main[1]["hit"] or main[1]["pending"])
        gap = bool(negative_units) and len(hits) - len(negatives) - unknown >= 2
        summary = {"name": motif.name, **semantics, "available": not any(e["name"] == motif.name for e in errors), "observed": observed, "lines": verdicts,
                   "positive_units": positive_units, "negative_units": negative_units,
                   "positive_indices": hits, "negative_indices": negatives,
                   "positive_total": len(positive_units), "negative_total": len(negative_units),
                   "negative_hits": len(negatives), "negative_pending": unknown, "main_difference": main_difference,
                   "before": observed.get("before", {}).get(mover),
                   "after_positive": observed.get("positive", {}).get(mover),
                   "after_negative": observed.get("negative", {}).get(mover),
                   "strict_qualified": strict, "gap_qualified": gap}
        analyses.append(summary)
        if strict or main_difference or gap:
            contrast = (len(hits) / len(positive_units) if positive_units else 0) - ((len(negatives) + unknown) / len(negative_units) if negative_units else 0)
            candidates.append((main_difference, contrast, motif.delta, summary))
    tier, selected = select_fallback(candidates)
    return {"version": VERSION, "evaluated": len(analyses) - len(errors), "expected": len(library.motifs),
            "before": before, "tier": tier, "motifs": selected, "analysis": analyses, "errors": errors,
            "events": events, "pending": {side: sorted(rows) for side, rows in pending_rows.items()}}


def main():
    print(json.dumps(analyse(json.load(sys.stdin))))


if __name__ == "__main__":
    main()
