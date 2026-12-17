"""Deterministic subtitle-to-graph alignment (no LLM).

Promoted from design-experiments/tutorial-prototype/align.py: the logic is unchanged,
only the file locations became explicit arguments instead of this-folder-relative
constants. Reads a real intake (media.json + transcript.json) and the parser graph for
the same media sha256, and returns one alignment document.

Every board occurrence owns exactly one subtitle segment (the one covering its frame
time), which is what the tutorial page shows as "one position, one passage". Text
evidence only grades confidence, it never invents a match.

CLI (debug only): python -m src.tutorial_align --intake <artifact-id> [--out path]
"""
import argparse
import bisect
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import chess

from . import paths

ROOT = paths.app_root()
INTAKE_DIR = paths.data_root() / "video-intake"
PARSE_DIR = paths.data_root() / "video-parses"

MIN_TREE_NODES = 3          # user decision: only trees with >= 3 nodes take part
GAP_TOLERANCE_S = 2.5       # occurrence outside every subtitle segment: attach to the nearest edge
LEAD_IN_S = 2.5             # previous segment may name the move before the board updates
BRANCH_BACKTRACK_LIMIT = 8  # plies back to the common ancestor still count as a variation jump

PARAMS = {"min_tree_nodes": MIN_TREE_NODES, "gap_tolerance_s": GAP_TOLERANCE_S,
          "lead_in_s": LEAD_IN_S, "branch_backtrack_limit": BRANCH_BACKTRACK_LIMIT}
METHOD = "deterministic: occurrence->owning subtitle segment + per-tree path consistency + move text evidence (no LLM)"
SCHEMA = "alignment-v1"

PIECE_ZH = {"N": ["马", "馬"], "B": ["象", "主教"], "R": ["车", "車"],
            "Q": ["后", "皇后"], "K": ["王"], "": ["兵"]}
CASTLE_ZH = {"O-O": ["短易位", "王车易位", "王車易位", "0-0"],
             "O-O-O": ["长易位", "長易位", "0-0-0"]}
SAN_RE = re.compile(r"^([PNBRQK]?)(x?)([a-h][1-8])(=([QRBN]))?$")
FLIP_RULE = "mean rank of white pieces minus mean rank of black pieces >= 3 (heuristic, not a proof)"


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inputs(intake_id):
    intake = INTAKE_DIR / intake_id
    media = json.loads((intake / "media.json").read_text(encoding="utf-8"))
    transcript = json.loads((intake / "transcript.json").read_text(encoding="utf-8"))
    corrected = INTAKE_DIR.parent / "term-fixes" / intake_id / "transcript.corrected.json"
    if transcript.get('source')=='faster-whisper' and corrected.is_file():
        try:
            reviewed=json.loads(corrected.read_text(encoding='utf-8'))
            old=transcript['segments']
            new=reviewed['segments']
            if (transcript.get('media_sha256')==media['sha256']==reviewed.get('media_sha256')
                    and len(old)==len(new) and all(a['id']==b['id'] and a['text']==b.get('text_original',b['text'])
                    and isinstance(b['text'],str) for a,b in zip(old,new))):
                for a,b in zip(old,new):a['text']=b['text']
                transcript['term_review']=True
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            pass
    graph_path = PARSE_DIR / media["sha256"] / "result" / "graph.json"
    if not graph_path.is_file():
        raise FileNotFoundError(
            f"缺少该视频的棋谱识别结果：{graph_path}；请先调用 parse_chess_video 或 acquire_video_transcript(include_pgn=true)")
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    meta = {k: transcript.get(k) for k in ("source", "model", "language", "language_probability")}
    if transcript.get('term_review'):meta['term_review']=True
    return media, transcript["segments"], graph["nodes"], sha256_file(graph_path), graph_path, meta


def select_trees(nodes):
    sizes = Counter(n["tree"] for n in nodes)
    keep = sorted(t for t, c in sizes.items() if c >= MIN_TREE_NODES)
    excluded = [{"tree": t, "node_count": c} for t, c in sorted(sizes.items()) if c < MIN_TREE_NODES]
    return keep, excluded


def abs_ply(fen):
    """Absolute half-move number straight from the FEN counters.

    Trees may root at a mid-game position, so the tree-relative ply would number those
    moves from 1 again. None when the counters are unusable.
    """
    try:
        parts = fen.split()
        return (int(parts[5]) - 1) * 2 + (0 if parts[1] == "w" else 1)
    except (IndexError, ValueError):
        return None


def suspected_flipped(fen):
    """Board read upside down puts one side's whole army on the far ranks.
    Heuristic only: it flags suspicion for human review, it never rewrites data."""
    try:
        board = chess.Board(fen)
    except ValueError:
        return False
    ranks = {color: [chess.square_rank(sq) for sq in chess.SQUARES
                     if board.piece_at(sq) and board.piece_at(sq).color == color]
             for color in (chess.WHITE, chess.BLACK)}
    white = sum(ranks[chess.WHITE]) / len(ranks[chess.WHITE]) if ranks[chess.WHITE] else None
    black = sum(ranks[chess.BLACK]) / len(ranks[chess.BLACK]) if ranks[chess.BLACK] else None
    if white is None or black is None:
        return False
    return white - black >= 3


def node_issues(n, sizes):
    """Verifiable signals that this position probably needs human review.

    Every tag is computed from parser output, never guessed: they describe why a
    position is suspicious, not whether it is wrong.
    """
    issues = []
    size = sizes[n["tree"]]
    if size < MIN_TREE_NODES:
        issues.append("isolated_tree")
    if size == 1:
        issues.append("single_node_tree")
    if suspected_flipped(n["fen"]):
        issues.append("suspected_flip")
    if n.get("bridge_assumption"):
        issues.append("inferred_move")
    if n["parent"] is None and n["fen"].split(" ")[0] != chess.STARTING_FEN.split(" ")[0]:
        issues.append("root_not_at_start")
    try:
        if not chess.Board(n["fen"]).is_valid():
            issues.append("invalid_fen")
    except ValueError:
        issues.append("invalid_fen")
    return issues


def annotate(nodes):
    """Attach san / ply / root path / issue tags to every node; returns lookup helpers."""
    by_id = {n["id"]: n for n in nodes}
    sizes = Counter(n["tree"] for n in nodes)
    for n in nodes:
        san, uci = "", n.get("move_uci")
        if uci and n["parent"] is not None:
            try:
                san = chess.Board(by_id[n["parent"]]["fen"]).san(chess.Move.from_uci(uci))
            except (ValueError, KeyError):
                san = uci          # keep the raw move rather than dropping the node
        n["_san"] = san
        n["_issues"] = node_issues(n, sizes)
        n["_tree_size"] = sizes[n["tree"]]
    for n in nodes:
        path, cur = [], n
        while cur is not None:
            path.append(cur["id"])
            cur = by_id.get(cur["parent"])
        path.reverse()
        n["_path"] = path
        n["_ply"] = len(path) - 1
        n["_abs_ply"] = abs_ply(n["fen"])
        n["_san_path"] = [by_id[i]["_san"] for i in path if by_id[i]["_san"]]
    return by_id


def relationship(current_id, cand_id, by_id):
    """How a candidate continues the tracked position inside its own tree."""
    if current_id is None:
        return "initial"
    if current_id == cand_id:
        return "repeat"
    cur, cand = by_id[current_id], by_id[cand_id]
    if current_id in cand["_path"]:
        return "forward"
    if cand_id in cur["_path"]:
        return "backtrack"
    if cur["parent"] == cand["parent"]:
        return "variation"
    shared = set(cur["_path"]) & set(cand["_path"])
    lca = max(shared, key=lambda i: by_id[i]["_ply"]) if shared else None
    if lca is not None and cur["_ply"] - by_id[lca]["_ply"] <= BRANCH_BACKTRACK_LIMIT:
        return "branch_switch"
    return "distant_jump"


def square_pattern(square):
    return r"(?<![A-Za-z0-9])" + square[0].upper() + r"\s*" + square[1] + r"(?![0-9])"


def text_evidence(node, texts):
    """Literal subtitle fragments naming this move; graded, never inferred."""
    san = node["_san"]
    if not san:
        return []
    core = re.sub(r"[+#?!]+$", "", san)
    hits = []
    for source, text in texts:
        if not text:
            continue
        if re.search(r"(?<![A-Za-z])" + re.escape(core) + r"(?![A-Za-z0-9])", text, re.I):
            hits.append({"kind": "san", "fragment": core, "source": source})
        for variant in CASTLE_ZH.get(core, ()):
            if variant in text:
                hits.append({"kind": "castle", "fragment": variant, "source": source})
        m = SAN_RE.match(core)
        if m and not core.startswith("O-O"):
            piece, _capture, dest, _eq, promo = m.groups()
            names = PIECE_ZH.get(promo or piece or "", ["兵"])
            for name in names:
                if re.search(re.escape(name) + r"\s*" + square_pattern(dest), text, re.I):
                    hits.append({"kind": "piece_square", "fragment": name + dest, "source": source})
            if not any(h["kind"] in ("san", "piece_square") and h["source"] == source for h in hits):
                if re.search(square_pattern(dest), text, re.I):
                    hits.append({"kind": "square", "fragment": dest, "source": source})
    return hits


def collect_occurrences(nodes, keep, by_id):
    """Every tree takes part now; excluded ones are aligned too but marked unselected."""
    occ = []
    for n in nodes:
        for k, source in enumerate(n.get("sources", [])):
            if source.get("time_s") is None:
                continue
            occ.append({"node_id": n["id"], "occurrence_id": k, "time_s": source["time_s"],
                        "tree": n["tree"], "group": source.get("group"), "step": source.get("step"),
                        "selected": n["tree"] in keep})
    # Same timestamp happens for multi-ply bridges: order parents before children.
    occ.sort(key=lambda o: (o["time_s"], by_id[o["node_id"]]["_ply"]))
    return occ


def owning_segment(index, time_s):
    """Segment covering the frame time, else the nearest edge within tolerance."""
    i = bisect.bisect_right(index["starts"], time_s) - 1
    if i >= 0 and index["segments"][i]["end_s"] >= time_s:
        return i, 0.0
    best, best_gap = None, GAP_TOLERANCE_S
    for j in (i, i + 1):
        if j is None or not 0 <= j < len(index["segments"]):
            continue
        seg = index["segments"][j]
        gap = seg["start_s"] - time_s if time_s < seg["start_s"] else time_s - seg["end_s"]
        if gap <= best_gap:
            best, best_gap = j, gap
    return best, best_gap


def align_entries(segments, occ, by_id):
    index = {"segments": segments, "starts": [s["start_s"] for s in segments]}
    current_by_tree, last_tree = {}, None
    entries = []
    for cand in occ:
        node = by_id[cand["node_id"]]
        seg_i, gap = owning_segment(index, cand["time_s"])
        rel = relationship(current_by_tree.get(cand["tree"]), cand["node_id"], by_id)
        entry = {**cand, "relationship": rel, "san": node["_san"], "ply": node["_ply"],
                 "abs_ply": node["_abs_ply"], "issues": node["_issues"],
                 "san_path": node["_san_path"], "inferred": bool(node.get("bridge_assumption")),
                 "segment_index": seg_i, "attach_gap_s": round(gap, 2)}
        if seg_i is None:
            entry.update(status="unattached", reason="no_subtitle_segment_within_tolerance",
                         confidence=None, evidence=[])
            entries.append(entry)
            continue
        seg = segments[seg_i]
        prev = segments[seg_i - 1] if seg_i > 0 else None
        texts = [("segment", seg["text"])]
        if prev is not None and cand["time_s"] - prev["end_s"] <= LEAD_IN_S:
            texts.append(("lead_in", prev["text"]))
        evidence = text_evidence(node, texts)
        entry["segment_id"] = seg["id"]
        entry["segment_text"] = seg["text"]
        entry["segment_start_s"] = seg["start_s"]
        entry["segment_end_s"] = seg["end_s"]
        entry["lead_in_text"] = prev["text"] if prev is not None and len(texts) > 1 else None
        entry["evidence"] = evidence
        if rel == "distant_jump":
            entry.update(status="flagged", reason="same_tree_jump_beyond_branch_limit", confidence=None)
            entries.append(entry)
            continue
        entry.update(status="accepted", reason=None,
                     tree_switch=last_tree is not None and cand["tree"] != last_tree,
                     confidence=("text+time" if evidence else "time"),
                     evidence_kinds=sorted({h["kind"] for h in evidence}))
        current_by_tree[cand["tree"]] = cand["node_id"]
        last_tree = cand["tree"]
        entries.append(entry)
    return entries


def segment_rows(segments, entries):
    accepted = Counter(e["segment_index"] for e in entries if e["status"] == "accepted")
    flagged = Counter(e["segment_index"] for e in entries if e["status"] == "flagged")
    return [{"index": i, "id": s["id"], "start_s": s["start_s"], "end_s": s["end_s"], "text": s["text"],
             "accepted_positions": accepted[i], "flagged_positions": flagged[i]}
            for i, s in enumerate(segments)]


def summarize(entries, segments, occ):
    accepted = [e for e in entries if e["status"] == "accepted"]
    per_segment = Counter(e["segment_index"] for e in accepted)
    return {
        "occurrences_total": len(occ),
        "accepted": len(accepted),
        "flagged_distant_jump": sum(e["status"] == "flagged" for e in entries),
        "unattached": sum(e["status"] == "unattached" for e in entries),
        "confidence_counts": dict(Counter(e["confidence"] for e in accepted)),
        "evidence_kind_counts": dict(Counter(k for e in accepted for k in e["evidence_kinds"])),
        "relationship_counts": dict(Counter(e["relationship"] for e in accepted)),
        "tree_switch_count": sum(e.get("tree_switch") for e in accepted),
        "inferred_move_count": sum(e["inferred"] for e in accepted),
        "segments_total": len(segments),
        "segments_narrating_a_position": len(per_segment),
        "segments_narration_only": len(segments) - len(per_segment),
        "max_positions_per_segment": max(per_segment.values()) if per_segment else 0,
        "distinct_nodes_referenced": len({e["node_id"] for e in accepted}),
        "occurrences_referenced": len({(e["node_id"], e["occurrence_id"]) for e in accepted}),
        "node_reference_counts": dict(sorted(Counter(e["node_id"] for e in accepted).items(),
                                             key=lambda kv: -kv[1])),
        # Real hits only: the page quotes these instead of hardcoded examples from one sample.
        "text_evidence_examples": [{"time_s": e["time_s"], "tree": e["tree"], "san": e["san"],
                                    "hits": [{k: h.get(k) for k in ("kind", "fragment", "source")}
                                             for h in e["evidence"]]}
                                   for e in accepted if e["confidence"] == "text+time"][:8],
    }


def flip_sanity(nodes, keep):
    per_tree = defaultdict(list)
    for n in nodes:
        if n["tree"] in keep:
            per_tree[n["tree"]].append(suspected_flipped(n["fen"]))
    trees = sorted(t for t, flags in per_tree.items()
                   if flags and sum(flags) * 2 >= len(flags))
    return {"rule": FLIP_RULE,
            "suspected_flipped_trees": trees,
            "suspected_flipped_nodes": sum(f for flags in per_tree.values() for f in flags),
            "checked_nodes": sum(len(f) for f in per_tree.values())}


def root_sanity(nodes, keep):
    """Parser trees may root at a mid-game position; then no move leads into the root.
    Report it instead of labelling every root as the starting position."""
    start_board = chess.STARTING_FEN.split(" ")[0]
    roots = [n for n in nodes if n["tree"] in keep and n["parent"] is None]
    off_start = [n for n in roots if n["fen"].split(" ")[0] != start_board]
    illegal = []
    for n in roots:
        try:
            if not chess.Board(n["fen"]).is_valid():
                illegal.append(n["id"])
        except ValueError:
            illegal.append(n["id"])
    return {"roots": len(roots), "roots_not_at_start": len(off_start),
            "root_ids_not_at_start": [n["id"] for n in off_start], "invalid_root_fens": illegal}


def build_alignment(intake_id):
    """Full alignment document for one intake artifact id."""
    if not re.fullmatch(r"[a-f0-9]{24}", str(intake_id)):
        raise ValueError("无效媒体产物ID")
    media, segments, nodes, graph_revision, graph_path, transcript_meta = load_inputs(intake_id)
    intake = INTAKE_DIR / intake_id
    keep, excluded = select_trees(nodes)
    by_id = annotate(nodes)
    all_trees = {n["tree"] for n in nodes}
    occ = collect_occurrences(nodes, keep, by_id)
    entries = align_entries(segments, occ, by_id)
    stats = summarize(entries, segments, occ)
    stats["root_sanity"] = root_sanity(nodes, all_trees)
    stats["flip_sanity"] = flip_sanity(nodes, all_trees)
    stats["scope"] = {
        "trees_total": len(all_trees), "trees_selected": len(keep), "trees_excluded": len(excluded),
        "nodes_total": len(nodes),
        "nodes_selected": sum(1 for n in nodes if n["tree"] in keep),
        "nodes_excluded": sum(1 for n in nodes if n["tree"] not in keep),
        "occurrences_selected": sum(1 for o in occ if o["selected"]),
        "occurrences_excluded": sum(1 for o in occ if not o["selected"]),
    }
    stats["issue_counts"] = dict(Counter(i for n in nodes for i in n["_issues"]).most_common())
    stats["nodes_with_issues"] = sum(1 for n in nodes if n["_issues"])

    node_records = {str(n["id"]): {"tree": n["tree"], "parent": n["parent"], "fen": n["fen"],
                                   "san": n["_san"], "ply": n["_ply"], "abs_ply": n["_abs_ply"],
                                   "san_path": n["_san_path"], "move_uci": n.get("move_uci"),
                                   "state_status": n.get("state_status"),
                                   "selected": n["tree"] in keep, "tree_size": n["_tree_size"],
                                   "issues": n["_issues"],
                                   "inferred": bool(n.get("bridge_assumption")),
                                   "occurrence_times": [s.get("time_s") for s in n.get("sources", [])]}
                    for n in nodes}
    out = {
        "schema": SCHEMA,
        "method": METHOD,
        "graph_revision": graph_revision,
        "inputs": {
            "intake_artifact_id": intake_id,
            "media": {k: media.get(k) for k in ("platform", "video_id", "title", "source_url",
                                                "duration_s", "sha256", "board_verified")},
            "transcript": {"path": str(intake / "transcript.json"), "segments": len(segments),
                           **transcript_meta},
            "graph": {"path": str(graph_path), "nodes": len(nodes)},
        },
        "params": PARAMS,
        "selected_trees": keep,
        "excluded_trees": excluded,
        "nodes": node_records,
        "entries": entries,
        "segments": segment_rows(segments, entries),
        "stats": stats,
    }

    # Self-checks: these invariants are what the page can rely on.
    assert len(entries) == len(occ)
    for e in entries:
        node = by_id[e["node_id"]]
        assert e["selected"] == (node["tree"] in keep), e
        assert 0 <= e["occurrence_id"] < len(node.get("sources", [])), e
        assert e["status"] in ("accepted", "flagged", "unattached"), e
        if e["status"] == "accepted":
            assert e["confidence"] in ("time", "text+time"), e
            assert e["relationship"] != "distant_jump", e
    assert sum(1 for e in entries if e["status"] == "accepted") == stats["accepted"]
    assert set(node_records) == {str(n["id"]) for n in nodes}
    return out


def main():
    cli = argparse.ArgumentParser(description="Deterministic subtitle-to-graph alignment.")
    cli.add_argument("--intake", required=True, help="video-intake artifact id (24 hex)")
    cli.add_argument("--out", default=None, help="optional output path for the alignment JSON")
    args = cli.parse_args()
    alignment = build_alignment(args.intake)
    if args.out:
        Path(args.out).write_text(json.dumps(alignment, ensure_ascii=False, indent=1), encoding="utf-8")
    stats = alignment["stats"]
    print(json.dumps({"intake": args.intake, "output": args.out,
                      "selected_trees": alignment["selected_trees"],
                      "excluded_trees": len(alignment["excluded_trees"]),
                      "occurrences_total": stats["occurrences_total"],
                      "accepted": stats["accepted"], "unattached": stats["unattached"],
                      "segments_total": stats["segments_total"],
                      "segments_narrating_a_position": stats["segments_narrating_a_position"]},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
